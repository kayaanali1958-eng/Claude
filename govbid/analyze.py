import json, sys, collections, statistics as st
aw = json.load(open(sys.argv[1])); det = json.load(open(sys.argv[2]))
def grp(a):
    p=a.get("PSC") or {}; c=(p.get("code") if isinstance(p,dict) else str(p)) or ""
    return "food" if c.startswith("89") else "nonfood"
for g in ("food","nonfood"):
    A=[a for a in aw if grp(a)==g]; amts=sorted(a["Award Amount"] for a in A)
    rec=collections.Counter(a["Recipient Name"] for a in A)
    top10=sum(n for _,n in rec.most_common(10))
    print(f"\n== {g}: {len(A)} awards, ${sum(amts):,.0f}, median ${st.median(amts):,.0f}, p25 ${amts[len(amts)//4]:,.0f}, p75 ${amts[3*len(amts)//4]:,.0f}")
    print(f"   distinct winners {len(rec)}; top-10 winners hold {top10/len(A):.0%} of awards")
    for n,c in rec.most_common(8): print(f"     {c:4d}  {n[:55]}")
    print("   top agencies:", collections.Counter(a["Awarding Sub Agency"] for a in A).most_common(6))
    D=[d for d in det if d["grp"]==g]
    offers=[int(d["offers"]) for d in D if str(d["offers"] or "").isdigit()]
    if offers:
        oc=collections.Counter(min(o,10) for o in offers)
        print(f"   offers received (sample n={len(offers)}): median {st.median(offers)}, mean {st.mean(offers):.1f}; dist (10=10+):", sorted(oc.items()))
        print(f"   single-offer awards: {sum(1 for o in offers if o==1)/len(offers):.0%}; <=3 offers: {sum(1 for o in offers if o<=3)/len(offers):.0%}")
    print("   competition:", collections.Counter(d["competed"] for d in D).most_common(4))
    print("   procedure:", collections.Counter(d["proc"] for d in D).most_common(4))
