#!/usr/bin/env python3
"""Second-pass audit of houston_hcad.py output: re-ranks seller leads by whether a deal can
actually close (real investor demand in that zip, an offer the seller could accept, deal type).
Usage: python3 audit_leads.py <dir with seller_leads.csv and buyers_by_zip.csv> [top_n]"""
import csv, re, sys, json, math
d = sys.argv[1]; top = int(sys.argv[2]) if len(sys.argv) > 2 else 30
zips = {}
for r in csv.DictReader(open(f"{d}/buyers_by_zip.csv")):
    counts = [int(x) for x in re.findall(r"\((\d+)\)", r["top_buyers"])]
    n = int(r["investor_purchases_12mo"])
    # demand not counting the single biggest buyer: one bulk buyer is a fragile exit
    zips[r["zip"]] = {"n": n, "broad": n - (max(counts) if counts else 0), "top": r["top_buyers"]}
out = []
for r in csv.DictReader(open(f"{d}/seller_leads.csv")):
    z = r["address"][-5:]; val = float(r["hcad_value"] or 0); mao = float(r["rough_max_offer"] or 0)
    zd = zips.get(z, {"n": 0, "broad": 0, "top": ""})
    flags, adj = [], 0
    if mao <= 0: continue
    ratio = mao / val if val else 0
    if zd["broad"] < 3: flags.append("few investor buyers in this zip"); adj -= 25
    else: adj += min(20, 6 * math.log(zd["broad"]))
    if ratio < 0.35: flags.append(f"offer only {ratio:.0%} of county value - needs heavy distress"); adj -= 15
    if "building worth little" in r["reasons"]:
        kind = "lot/teardown - price on land, pitch to builders"
    elif int(r["year_built"] or 0) < 1970 or r["quality"] in ("Low", "Very Low", "Poor"):
        kind = "heavy rehab flip"
    else:
        kind = "light rehab / rental"
    if re.search(r"\bLLC|INC|TRUST\b", r["owner"]) and "ESTATE" not in r["owner"]: flags.append("entity owner - harder to reach decision maker"); adj -= 5
    out.append({**r, "zip": z, "investor_buys_zip": zd["n"], "broad_demand": zd["broad"], "offer_pct_of_value": round(ratio * 100),
                "deal_type": kind, "audit_flags": "; ".join(flags) or "ok", "priority": round(float(r["score"]) + adj, 1),
                "zip_buyers": zd["top"]})
out.sort(key=lambda x: -x["priority"])
ok = [x for x in out if x["audit_flags"] == "ok"]
print(json.dumps({"leads": len(out), "passed_audit": len(ok),
                  "flag_counts": {f: sum(f in x["audit_flags"] for x in out) for f in ["few investor", "needs heavy", "entity owner"]}}))
w = csv.DictWriter(open(f"{d}/call_first.csv", "w", newline=""), fieldnames=list(out[0]))
w.writeheader(); w.writerows(ok[:top])
