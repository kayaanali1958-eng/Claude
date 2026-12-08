import csv, sys, collections, re
csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(sys.argv[1], encoding="latin-1", newline="")))
SB = {"SBA","SBP",'["SBA"]'}
SOL = {"Combined Synopsis/Solicitation","Solicitation"}
ab = re.compile(r"abilityone|ability one|javits|jwod|sourceamerica|national industries for the blind|\bNIB\b|\bNISH\b|procurement list", re.I)
bn = re.compile(r"brand[- ]name[- ]only|brand name, no substitut|no substitut|no equals?\b|only (the )?brand|sole[- ]brand|brand[- ]name justification", re.I)
cand = [r for r in rows if r["ClassificationCode"][:2] in ("75","79","85","89") and r["Type"] in SOL and r["PostedDate"][:10] >= "2026-11-08"]
print("solicitations posted 2026-11-08..12-07 in PSC groups:", len(cand))
sb = [r for r in cand if r["SetASideCode"] in SB]
print("  total/partial SB set-aside:", len(sb))
flag_ab = [r for r in sb if ab.search(r["Title"]+" "+r["Description"])]
flag_bn = [r for r in sb if bn.search(r["Title"]+" "+r["Description"])]
keep = [r for r in sb if r not in flag_ab and r not in flag_bn]
print("  AbilityOne-flagged:", len(flag_ab), " brand-name-only-flagged:", len(flag_bn), " kept:", len(keep))
days = collections.Counter(r["PostedDate"][:10] for r in keep)
print("  per posting day:", sorted(days.items()))
print("  agencies:", collections.Counter(r["Department/Ind.Agency"] for r in keep).most_common(8))
print("  sub-tiers:", collections.Counter(r["Sub-Tier"] for r in keep).most_common(8))
print("  PSC:", collections.Counter(r["ClassificationCode"] for r in keep).most_common(15))
for r in keep[:25]:
    print(" -", r["PostedDate"][:10], r["ClassificationCode"], r["Sub-Tier"][:30], "|", r["Title"][:70], "| due", r["ResponseDeadLine"][:10], "|", r["PopState"] or r["State"])
