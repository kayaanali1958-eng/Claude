import json, urllib.request, sys, time
def post(path, body):
    for i in range(4):
        try:
            req = urllib.request.Request("https://api.usaspending.gov"+path, data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
            return json.load(urllib.request.urlopen(req, timeout=180))
        except Exception as e:
            time.sleep(3*(i+1)); err=e
    raise err
filters = {
  "time_period":[{"start_date":"2025-12-01","end_date":"2026-11-30","date_type":"action_date"}],
  "award_type_codes":["A","B","C","D"],
  "psc_codes":{"require":[["Product","75"],["Product","79"],["Product","85"],["Product","89"]]},
  "set_aside_type_codes":["SBA","SBP"],
  "award_amounts":[{"lower_bound":15000,"upper_bound":350000}],
}
fields = ["Award ID","Recipient Name","Recipient UEI","Award Amount","Start Date","Awarding Agency","Awarding Sub Agency","Description","Place of Performance State Code","generated_internal_id","PSC"]
out=[]; page=1
while True:
    r = post("/api/v2/search/spending_by_award/", {"filters":filters,"fields":fields,"limit":100,"page":page,"sort":"Award Amount","order":"desc"})
    out += r["results"]
    if not r["page_metadata"].get("hasNext"): break
    page += 1
json.dump(out, open(sys.argv[1],"w"))
print(len(out), "awards saved")
