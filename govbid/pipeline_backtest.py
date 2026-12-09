#!/usr/bin/env python3
"""Backtest the daily filter over past SAM.gov data: how many opportunities a month it
finds, how much time each gives to bid, and how many are realistically worth chasing."""
import csv, sys, collections, datetime as dt, re
sys.path.insert(0, '.')
from daily import PSC_GROUPS, SOL_TYPES, SB_SETASIDES, ABILITYONE, BRAND_ONLY
csv.field_size_limit(10**9)
path, days = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 90
since = (dt.datetime(2026, 12, 9) - dt.timedelta(days=days)).strftime('%Y-%m-%d')
LOCAL = re.compile(r"warehouse|refrigerated|lift[- ]gate|prime vendor|\bEDI\b|daily deliver|weekly deliver|on[- ]site", re.I)
by_sol = {}
for r in csv.DictReader(open(path, encoding='latin-1')):
    if r['Type'] not in SOL_TYPES or r['ClassificationCode'][:2] not in PSC_GROUPS: continue
    if r['PostedDate'][:10] < since or r['SetASideCode'] not in SB_SETASIDES: continue
    k = r['Sol#'] or r['NoticeId']
    if k not in by_sol or r['PostedDate'] > by_sol[k]['PostedDate']: by_sol[k] = r
def d(s):
    try: return dt.datetime.fromisoformat(s[:19])
    except Exception: return None
stats = collections.Counter(); rows = []
for r in by_sol.values():
    text = r['Title'] + ' ' + r['Description']
    g = r['ClassificationCode'][:2]
    food = g == '89'
    p, due = d(r['PostedDate']), d(r['ResponseDeadLine'])
    lead = (due - p).days if p and due else None
    reason = None
    if ABILITYONE.search(text): reason = 'AbilityOne'
    elif BRAND_ONLY.search(text): reason = 'brand-name only'
    elif lead is None: reason = 'no due date'
    elif lead < 3: reason = 'under 3 days to bid'
    elif food and lead < 5: reason = 'food, under 5 days'
    elif LOCAL.search(text): reason = 'needs local warehouse/fleet/EDI'
    stats['total'] += 1; stats['food' if food else 'non-food'] += 1
    stats['skip: ' + reason if reason else 'WORTH A LOOK' + (' (food)' if food else ' (non-food)')] += 1
    rows.append((g, lead, reason, r['Title'][:60], r['Office'][:35], r['PostedDate'][:10], r['ResponseDeadLine'][:10]))
months = days / 30.4
print(f"Window: last {days} days ({len(by_sol)} unique solicitations)")
for k, v in sorted(stats.items(), key=lambda x: -x[1]):
    print(f"  {k:40s} {v:5d}   ({v/months:.1f}/month)")
leads = sorted(l for _, l, *_ in rows if l is not None)
if leads: print(f"Median days to bid: {leads[len(leads)//2]}")
print("\nNon-food worth a look:")
for x in sorted(rows, key=lambda x: x[5], reverse=True):
    if x[2] is None and x[0] != '89': print('  ', x[5], 'due', x[6], f'{x[1]}d', x[0], '|', x[3], '|', x[4])
