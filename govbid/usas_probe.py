import json, urllib.request
def post(path, body):
    req = urllib.request.Request("https://api.usaspending.gov"+path, data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))
filters = {
  "time_period":[{"start_date":"2025-12-01","end_date":"2026-11-30","date_type":"action_date"}],
  "award_type_codes":["A","B","C","D"],
  "psc_codes":{"require":[["Product","75"],["Product","79"],["Product","85"],["Product","89"]]},
  "set_aside_type_codes":["SBA","SBP"],
  "award_amounts":[{"lower_bound":15000,"upper_bound":350000}],
}
r = post("/api/v2/search/spending_by_award_count/", {"filters":filters})
print("counts", r)
r = post("/api/v2/search/spending_by_category/awarding_subagency/", {"filters":filters,"limit":10})
for x in r["results"]: print(f"  {x['name'][:45]:45s} ${x['amount']:,.0f}")
r = post("/api/v2/search/spending_by_category/psc/", {"filters":filters,"limit":15})
for x in r["results"]: print(f"  {x['code']} {x['name'][:40]:40s} ${x['amount']:,.0f}")
