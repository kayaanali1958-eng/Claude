#!/usr/bin/env python3
"""Turn supplier quotes into a bid-price worksheet and a draft quote letter for review.

Usage: python3 quote.py bids/<day>/<notice>/ --markup 15
Reads  <folder>/opportunity.json and <folder>/quotes.json:
  {"lines":[{"clin":"0001","desc":"BC-1328 window envelopes","qty":1300000,"unit":"EA"}, ...],
   "quotes":[{"supplier":"X","prices":{"0001":0.021,"0002":0.019},"freight":850,
              "net60":true,"origin":"USA","lead_days":21,"valid_until":"2027-01-15"}, ...]}
Writes <folder>/bid_draft.md (never submits anything).
"""
import argparse, json, os

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--markup", type=float, required=True, help="percent added on top of supplier cost incl. freight")
    ap.add_argument("--company", default="{YOUR COMPANY}")
    a = ap.parse_args()
    opp = json.load(open(os.path.join(a.folder, "opportunity.json")))
    q = json.load(open(os.path.join(a.folder, "quotes.json")))
    lines = q["lines"]
    usable = [s for s in q["quotes"] if all(l["clin"] in s["prices"] for l in lines)]
    if not usable:
        raise SystemExit("No supplier quoted every line yet.")
    def landed(s):
        return sum(s["prices"][l["clin"]] * l["qty"] for l in lines) + s.get("freight", 0)
    ranked = sorted(usable, key=landed)
    best = ranked[0]
    cost = landed(best)
    m = 1 + a.markup / 100
    # Spread freight across lines by value so every CLIN price is all-inclusive (most RFQs require this).
    goods = cost - best.get("freight", 0)
    rows, total = [], 0
    for l in lines:
        line_goods = best["prices"][l["clin"]] * l["qty"]
        share = line_goods / goods if goods else 1 / len(lines)
        line_cost = line_goods + share * best.get("freight", 0)
        unit = round(line_cost * m / l["qty"], 4)
        ext = round(unit * l["qty"], 2)
        total += ext
        rows.append((l, unit, ext))
    last = opp.get("last_award_amount")
    out = [f"# DRAFT quote – {opp['title']}", "",
           f"Solicitation **{opp['solicitation']}** · {opp['sub_tier']} · due **{opp['due']}** · submit to {opp['contact']['email']}", "",
           "> Draft for your review. Nothing has been sent. Check every term against the solicitation before submitting.", "",
           "## Price schedule", "", "| CLIN | Description | Qty | Unit | Unit price | Extended |", "|---|---|---:|---|---:|---:|"]
    out += [f"| {l['clin']} | {l['desc']} | {l['qty']:,} | {l['unit']} | ${u:,.4f} | ${e:,.2f} |" for l, u, e in rows]
    out += [f"| | **Total (delivered)** | | | | **${total:,.2f}** |", "",
            "## Behind the numbers (internal – do not send)", "",
            f"- Supplier: **{best['supplier']}** · origin {best.get('origin','?')} · lead time {best.get('lead_days','?')} days · net-60: {best.get('net60','?')} · valid until {best.get('valid_until','?')}",
            f"- Landed cost incl. freight: ${cost:,.2f} · markup {a.markup:g}% · gross profit ${total-cost:,.2f}",
            f"- Last award for this buyer/PSC: {'$%s' % format(last, ',.2f') if last else 'not found'}" + (f" · this bid is {total/last-1:+.0%} vs last award" if last else ""),
            "- Other quotes: " + "; ".join(f"{s['supplier']} ${landed(s):,.2f}" for s in ranked[1:6]) if len(ranked) > 1 else "- Only one complete quote.", "",
            "## Cover letter", "",
            f"{a.company} is pleased to submit this quotation in response to solicitation {opp['solicitation']}, {opp['title']}. "
            f"Prices are firm-fixed and include delivery to the destination stated in the solicitation. "
            f"We acknowledge all amendments issued to date. Delivery: within {best.get('lead_days','[X]')} calendar days after receipt of order. "
            "This quotation is valid for [30] days. Payment: per the solicitation (EFT via SAM).", "",
            "Attach: signed SF-1449 / RFQ form, amendment acknowledgements, any required representations (SAM registration covers most).", ""]
    path = os.path.join(a.folder, "bid_draft.md")
    open(path, "w").write("\n".join(out))
    print(path, f"total ${total:,.2f}", f"cost ${cost:,.2f}")

if __name__ == "__main__":
    main()
