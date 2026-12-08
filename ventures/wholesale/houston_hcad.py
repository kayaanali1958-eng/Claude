#!/usr/bin/env python3
"""Houston (Harris County) wholesale lead finder from free HCAD public data.

Download (free, ~450 MB): https://download.hcad.org/data/CAMA/<year>/Real_acct_owner.zip and Real_building_land.zip
Unzip into one folder, then:
  python3 houston_hcad.py /path/to/hcad --out out/ [--min-val 120000 --max-val 320000] [--zips 77016,77028,...]

Writes:
  out/seller_leads.csv   single-family homes ranked by motivation signals, with a rough max offer
  out/cash_buyers.csv    companies that bought the most single-family homes in the last 12 months
  out/buyers_by_zip.csv  which investors buy in which zip codes

Signals (all from public records): out-of-state / absentee owner, owned 15+ years, estate / heirs in the
owner name, older or low-quality building, building worth little next to its land.
Values are HCAD appraisal values, not sale prices (Texas does not publish sale prices). Use them only to
rank leads; confirm ARV with recent sold comps (PropStream or an agent's MLS data) before any offer.
"""
import argparse, csv, os, re, sys
from collections import Counter, defaultdict
from datetime import date, datetime

csv.field_size_limit(10**9)
COMPANY = re.compile(r"\b(LLC|L L C|INC|CORP|CO\b|LP\b|LTD|HOLDINGS|PROPERTIES|INVEST|CAPITAL|HOMES|REALTY|VENTURES|GROUP|PARTNERS|FUND|ASSETS|ACQUISITION|REI\b)", re.I)
GOVT_OR_BIG = re.compile(r"CITY OF|COUNTY|STATE OF|HOUSING AUTH|ISD|SCHOOL|CHURCH|HABITAT|UNITED STATES|SECRETARY OF|FANNIE|FREDDIE|FEDERAL NATIONAL|HUD\b|BANK|MORTGAGE|TRUSTEE OF THE|AMERICAN HOMES 4 RENT|INVITATION HOMES|PROGRESS RESIDENTIAL|TRICON|FIRSTKEY|MAIN STREET RENEWAL", re.I)
NOT_A_WHOLESALE_BUYER = re.compile(r"BORROWER|\bSFR\b|SERVICING|\bLOAN\b|MORTGAGE|BUILDER|BUILDING|PERRY HOMES|LENNAR|HORTON|KB HOME|MERITAGE|TAYLOR MORRISON|CENTURY COMMUNITIES|PULTE|CLAY RESIDENTIAL|\bBT |OPEN HOUSE TEXAS|OPENDOOR|OFFERPAD|FKH|TENAX|STAR BORROWER|FC GRAND|ASSOCIATION|\bHOA\b", re.I)
ESTATE = re.compile(r"\bEST(ATE)? OF\b|\bESTATE\b|\bHEIRS?\b|\bDECEASED\b|\bDEC'?D\b", re.I)


def rows(path):
    with open(path, encoding="latin-1", newline="") as f:
        r = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        hdr = [h.strip() for h in next(r)]
        for row in r:
            if len(row) >= len(hdr):
                yield {h: row[i].strip() for i, h in enumerate(hdr)}


def pdate(s):
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    return None


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hcad_dir")
    ap.add_argument("--out", default="out")
    ap.add_argument("--min-val", type=float, default=120000)
    ap.add_argument("--max-val", type=float, default=320000)
    ap.add_argument("--zips", default="", help="comma list to limit seller leads")
    ap.add_argument("--fee", type=float, default=10000)
    ap.add_argument("--top", type=int, default=500)
    a = ap.parse_args()
    zips = set(filter(None, a.zips.split(",")))
    os.makedirs(a.out, exist_ok=True)
    today = date.today()

    # Building facts for single-family residences (first building per account)
    bld = {}
    for r in rows(os.path.join(a.hcad_dir, "building_res.txt")):
        acct = r["acct"]
        if acct in bld or r.get("property_use_cd") not in ("A1", "A2"):
            continue
        bld[acct] = (int(num(r.get("date_erected"))), int(num(r.get("heat_ar") or r.get("im_sq_ft"))), r.get("dscr", ""), num(r.get("accrued_depr_pct")))

    leads, buys = [], defaultdict(list)
    for r in rows(os.path.join(a.hcad_dir, "real_acct.txt")):
        if r["state_class"] != "A1":  # single-family residential
            continue
        owner = r["mailto"]
        site_zip = r["site_addr_3"][:5]
        val, land, bv = num(r["tot_mkt_val"]), num(r["land_val"]), num(r["bld_val"])
        own_dt = pdate(r["new_own_dt"])
        site = r["site_addr_1"]
        # Investor buyers: companies that took ownership in the last 12 months
        yb_b = bld.get(r["acct"], (0,))[0]
        if (own_dt and (today - own_dt).days <= 365 and COMPANY.search(owner) and not GOVT_OR_BIG.search(owner)
                and not NOT_A_WHOLESALE_BUYER.search(owner) and yb_b and yb_b < today.year - 3):  # resale homes, not new builds
            buys[owner].append((site_zip, val, r["mail_addr_1"], r["mail_city"], r["mail_state"], r["mail_zip"]))
        if not (a.min_val <= val <= a.max_val) or (zips and site_zip not in zips) or GOVT_OR_BIG.search(owner):
            continue
        yb, sqft, quality, depr = bld.get(r["acct"], (0, 0, "", 0))
        pts, why = 0, []
        mail_state = r["mail_state"].upper()
        absentee = r["mail_addr_1"].split()[:2] != site.split()[:2]
        if mail_state and mail_state != "TX":
            pts += 25; why.append(f"out-of-state owner ({mail_state})")
        elif absentee:
            pts += 15; why.append("absentee owner")
        if ESTATE.search(owner):
            pts += 25; why.append("estate/heirs")
        if own_dt and (today - own_dt).days >= 15 * 365:
            pts += 15; why.append(f"owned since {own_dt.year}")
        if r.get("undeliverable", "N") == "Y":
            pts += 5; why.append("mail undeliverable (vacant?)")
        if val and bv / val < 0.35:
            pts += 10; why.append("building worth little vs land")
        if quality.lower() in ("low", "poor", "fair", "very low"):
            pts += 10; why.append(f"{quality.lower()} quality")
        if yb and yb < 1970:
            pts += 5; why.append(f"built {yb}")
        if COMPANY.search(owner):
            pts -= 15; why.append("company-owned (investor already)")
        if pts < 25:
            continue
        rehab = (sqft or 1400) * (40 if (yb and yb < 1970) or quality.lower() in ("low", "poor", "fair") else 25)
        mao = round(val * 0.70 - rehab - a.fee, -2)  # HCAD value as a stand-in for ARV: verify with comps
        leads.append({"score": pts, "address": f"{site}, {r['site_addr_2']} TX {site_zip}", "owner": owner,
                      "mail_to": f"{r['mail_addr_1']}, {r['mail_city']} {r['mail_state']} {r['mail_zip']}",
                      "hcad_value": int(val), "sqft": sqft or "", "year_built": yb or "", "quality": quality,
                      "owned_since": own_dt.isoformat() if own_dt else "", "reasons": ", ".join(why),
                      "rough_max_offer": int(mao) if mao > 0 else "", "hcad_account": r["acct"],
                      "next": "confirm ARV with sold comps; skip trace if top 30"})
    leads.sort(key=lambda x: (-x["score"], -x["hcad_value"]))
    with open(os.path.join(a.out, "seller_leads.csv"), "w", newline="") as f:
        if leads:
            w = csv.DictWriter(f, fieldnames=list(leads[0])); w.writeheader(); w.writerows(leads[: a.top])

    buyers = []
    for owner, lst in buys.items():
        if len(lst) < 3:
            continue
        zc = Counter(z for z, *_ in lst)
        vals = sorted(v for _, v, *_ in lst if v)
        m = lst[0]
        buyers.append({"buyer": owner, "homes_bought_12mo": len(lst), "top_zips": " ".join(z for z, _ in zc.most_common(5)),
                       "median_hcad_value": int(vals[len(vals) // 2]) if vals else "",
                       "value_range": f"{int(vals[0])}-{int(vals[-1])}" if vals else "",
                       "mailing_address": f"{m[2]}, {m[3]} {m[4]} {m[5]}",
                       "fit": "local investor - best fit" if m[4].upper() == "TX" and len(lst) <= 60 else "large/out-of-state - harder to reach"})
    buyers.sort(key=lambda b: -b["homes_bought_12mo"])
    with open(os.path.join(a.out, "cash_buyers.csv"), "w", newline="") as f:
        if buyers:
            w = csv.DictWriter(f, fieldnames=list(buyers[0])); w.writeheader(); w.writerows(buyers)
    byzip = defaultdict(Counter)
    for owner, lst in buys.items():
        if len(lst) >= 3:
            for z, *_ in lst:
                byzip[z][owner] += 1
    with open(os.path.join(a.out, "buyers_by_zip.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["zip", "investor_purchases_12mo", "top_buyers"])
        for z, c in sorted(byzip.items(), key=lambda kv: -sum(kv[1].values())):
            w.writerow([z, sum(c.values()), "; ".join(f"{o} ({n})" for o, n in c.most_common(5))])
    print(f"seller leads: {len(leads)} (top {min(a.top, len(leads))} saved) | active company buyers (3+ homes/12mo): {len(buyers)} | zips: {len(byzip)}")


if __name__ == "__main__":
    sys.exit(main())
