import csv, sys, collections, re
csv.field_size_limit(10**9)
path = sys.argv[1]
rows = list(csv.DictReader(open(path, encoding="latin-1", newline="")))
print("total rows", len(rows))
print("types", collections.Counter(r["Type"] for r in rows).most_common(12))
print("set-aside codes", collections.Counter(r["SetASideCode"] for r in rows).most_common(25))
psc = [r for r in rows if r["ClassificationCode"][:2] in ("75","79","85","89")]
print("PSC 75/79/85/89 rows", len(psc), collections.Counter(r["ClassificationCode"][:2] for r in psc))
print("  by type", collections.Counter(r["Type"] for r in psc).most_common())
print("  by setaside", collections.Counter(r["SetASideCode"] for r in psc).most_common())
dates = sorted(r["PostedDate"][:10] for r in psc)
print("  posted range", dates[0], dates[-1])
print("  by month", sorted(collections.Counter(d[:7] for d in dates).items())[-14:])
