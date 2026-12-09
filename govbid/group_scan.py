#!/usr/bin/env python3
"""Which product groups (PSC 2-digit) give the most small-business set-aside solicitations
with enough time to bid (>=7 days) and no local-fleet requirement. Last N days."""
import csv, sys, collections, datetime as dt, re
sys.path.insert(0, '.')
from daily import SOL_TYPES, SB_SETASIDES, ABILITYONE, BRAND_ONLY
csv.field_size_limit(10**9)
path, days = sys.argv[1], int(sys.argv[2])
since = (dt.datetime(2026, 12, 9) - dt.timedelta(days=days)).strftime('%Y-%m-%d')
LOCAL = re.compile(r"warehouse|refrigerated|lift[- ]gate|prime vendor|\bEDI\b|install|on[- ]site|repair|maintenance|calibrat", re.I)
by = {}
for r in csv.DictReader(open(path, encoding='latin-1')):
    c = r['ClassificationCode']
    if r['Type'] not in SOL_TYPES or not c[:2].isdigit(): continue  # product PSCs are numeric
    if r['PostedDate'][:10] < since or r['SetASideCode'] not in SB_SETASIDES: continue
    k = r['Sol#'] or r['NoticeId']
    if k not in by or r['PostedDate'] > by[k]['PostedDate']: by[k] = r
tot, good = collections.Counter(), collections.Counter()
for r in by.values():
    g = r['ClassificationCode'][:2]; tot[g] += 1
    t = r['Title'] + ' ' + r['Description']
    try: lead = (dt.datetime.fromisoformat(r['ResponseDeadLine'][:19]) - dt.datetime.fromisoformat(r['PostedDate'][:19])).days
    except Exception: continue
    if lead >= 7 and not (ABILITYONE.search(t) or BRAND_ONLY.search(t) or LOCAL.search(t)): good[g] += 1
m = days / 30.4
print(f"{'PSC':4} {'all/mo':>7} {'biddable/mo':>12}")
for g, n in good.most_common(25): print(f"{g:4} {tot[g]/m:7.1f} {n/m:12.1f}")
