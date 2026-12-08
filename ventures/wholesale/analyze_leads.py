#!/usr/bin/env python3
"""Score PropStream / XLeads CSV exports and compute a maximum allowable offer (MAO).

Usage:
  python3 analyze_leads.py export.csv [more.csv ...] --out ranked.csv
        [--arv-pct 0.70] [--fee 10000] [--rehab-per-sqft 25] [--min-equity 0.35]

Column names differ between exports and versions, so columns are matched loosely
(e.g. "Est. Value", "Estimated Value", "AVM" all map to value). Run with --show-columns
to see how your file's headers were mapped.

MAO = ARV x arv_pct - repairs - assignment fee.
ARV here is the export's automated estimate. ALWAYS confirm it with 3+ sold comps
(similar size, within ~0.5 mile, sold in the last 6 months) before making an offer.
"""
import argparse, csv, re, sys
from datetime import date

FIELDS = {  # canonical -> header patterns (lowercased, punctuation stripped)
    "address": [r"^(property )?address$", r"^street( address)?$", r"^site address$"],
    "city": [r"^(property )?city$"], "state": [r"^(property )?state$"], "zip": [r"^(property )?zip( code)?$"],
    "owner": [r"owner.*name", r"^owner 1", r"^owner$"],
    "mail_address": [r"^mail(ing)? address$", r"owner mailing address"],
    "mail_state": [r"^mail(ing)? state$"],
    "value": [r"est(imated)? (market )?value", r"^avm$", r"^est value$", r"^value$"],
    "equity_amt": [r"est(imated)? equity$", r"^equity( amount)?$"],
    "equity_pct": [r"equity (%|percent|pct)", r"^equity%$"],
    "loan_balance": [r"(open|total|est(imated)?) (loan|mortgage) balance", r"^loan balance$", r"^mortgage balance$"],
    "sqft": [r"(living|building) (area|sq ?ft|square feet)", r"^sq ?ft$", r"^square feet$"],
    "beds": [r"^bed(room)?s?$"], "baths": [r"^bath(room)?s?$"],
    "year_built": [r"year built"],
    "last_sale_date": [r"last sale (recording )?date", r"^sale date$"],
    "last_sale_price": [r"last sale (amount|price)", r"^sale price$"],
    "vacant": [r"vacan"], "absentee": [r"absentee"], "owner_occupied": [r"owner occupied"],
    "preforeclosure": [r"pre ?foreclosure", r"foreclosure", r"\bnod\b", r"lis pendens"],
    "tax_delinquent": [r"tax delinquen", r"delinquent tax"],
    "probate": [r"probate", r"inherit"], "tired_landlord": [r"tired landlord"],
    "phone": [r"^phone ?1?$", r"mobile ?1?$", r"^wireless"], "email": [r"^email ?1?$"],
}


def norm(h):
    return re.sub(r"[^a-z0-9% ]", " ", h.lower()).strip().replace("  ", " ")


def map_columns(headers):
    mapping = {}
    for canon, pats in FIELDS.items():
        for h in headers:
            if any(re.search(p, norm(h)) for p in pats):
                mapping[canon] = h
                break
    return mapping


def num(v):
    if v is None:
        return None
    s = re.sub(r"[^0-9.\-]", "", str(v))
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def truthy(v):
    return str(v or "").strip().lower() in {"y", "yes", "true", "1", "x"}


def score(r, m, a):
    g = lambda k: r.get(m[k]) if k in m else None
    value = num(g("value"))
    loan = num(g("loan_balance"))
    eq_amt = num(g("equity_amt"))
    eq_pct = num(g("equity_pct"))
    if eq_pct is not None and eq_pct > 1.5:
        eq_pct /= 100
    if eq_pct is None and value:
        if eq_amt is not None:
            eq_pct = eq_amt / value
        elif loan is not None:
            eq_pct = (value - loan) / value
    sqft = num(g("sqft"))
    yb = num(g("year_built"))
    pts, why = 0, []
    if eq_pct is not None:
        if eq_pct >= 0.7: pts += 30; why.append("high equity")
        elif eq_pct >= a.min_equity: pts += 15; why.append("ok equity")
        else: pts -= 20; why.append("low equity")
    absentee = truthy(g("absentee")) or (g("owner_occupied") is not None and str(g("owner_occupied")).strip().lower() in {"n", "no", "false", "0"})
    ms, st = (g("mail_state") or "").strip().upper(), (g("state") or "").strip().upper()
    if ms and st and ms != st:
        absentee = True; why.append("out-of-state owner"); pts += 10
    for k, p, label in [("vacant", 20, "vacant"), ("preforeclosure", 20, "pre-foreclosure"), ("tax_delinquent", 15, "tax delinquent"),
                        ("probate", 15, "probate/inherited"), ("tired_landlord", 10, "tired landlord")]:
        if truthy(g(k)): pts += p; why.append(label)
    if absentee: pts += 10; why.append("absentee")
    lsd = g("last_sale_date") or ""
    m_year = re.search(r"(19|20)\d\d", lsd)
    if m_year and date.today().year - int(m_year.group()) >= 15: pts += 10; why.append("owned 15+ yrs")
    if yb and yb < 1970: why.append("older home: budget more repairs")
    rehab_rate = a.rehab_per_sqft * (1.5 if (yb and yb < 1970) else 1.0)
    repairs = round(sqft * rehab_rate, -2) if sqft else None
    mao = round(value * a.arv_pct - (repairs or 0) - a.fee, -2) if value else None
    owes_too_much = bool(mao and loan and mao < loan)
    if owes_too_much:
        why.append("owes more than your max offer")
    contact = "yes" if (g("phone") or g("email")) else "no (skip trace)"
    return {
        "score": pts, "reasons": ", ".join(why),
        "address": " ".join(filter(None, [g("address"), g("city"), g("state"), g("zip")])),
        "owner": g("owner") or "", "est_value_arv": value or "", "equity_pct": round(eq_pct, 2) if eq_pct is not None else "",
        "sqft": sqft or "", "year_built": int(yb) if yb else "", "est_repairs": repairs or "",
        "max_offer_mao": mao if mao and mao > 0 and not owes_too_much else "", "contact_info": contact,
        "next_step": "pull 3 sold comps to confirm ARV" if mao and mao > 0 and not owes_too_much else "skip: numbers don't work",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="ranked_leads.csv")
    ap.add_argument("--arv-pct", type=float, default=0.70)
    ap.add_argument("--fee", type=float, default=10000, help="your assignment fee")
    ap.add_argument("--rehab-per-sqft", type=float, default=25, help="light-to-medium rehab guess; adjust for your market")
    ap.add_argument("--min-equity", type=float, default=0.35)
    ap.add_argument("--show-columns", action="store_true")
    a = ap.parse_args()
    out = []
    for f in a.files:
        rows = list(csv.DictReader(open(f, encoding="utf-8-sig", errors="replace", newline="")))
        if not rows:
            continue
        m = map_columns(rows[0].keys())
        if a.show_columns:
            print(f, "->", m, file=sys.stderr)
        missing = [k for k in ("address", "value") if k not in m]
        if missing:
            sys.exit(f"{f}: couldn't find column(s) {missing}. Headers: {list(rows[0].keys())}")
        out += [score(r, m, a) for r in rows]
    out.sort(key=lambda x: x["score"], reverse=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    good = [o for o in out if o["max_offer_mao"]]
    print(f"{len(out)} leads scored, {len(good)} with workable numbers -> {a.out}")
    for o in out[:10]:
        print(f"  {o['score']:>3}  {o['address'][:45]:45s}  ARV ${o['est_value_arv'] or 0:>9,.0f}  MAO ${o['max_offer_mao'] or 0:>9,.0f}  {o['reasons']}")


if __name__ == "__main__":
    main()
