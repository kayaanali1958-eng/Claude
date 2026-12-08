# Sample awards and fetch number of offers received + competition from the award detail endpoint.
import json, urllib.request, sys, random, time, concurrent.futures as cf
aw = json.load(open(sys.argv[1]))
random.seed(7)
def grp(a):
    p = a.get("PSC") or {}
    c = (p.get("code") if isinstance(p, dict) else str(p)) or ""
    return "food" if c.startswith("89") else "nonfood"
food = [a for a in aw if grp(a)=="food"]; non = [a for a in aw if grp(a)=="nonfood"]
sample = random.sample(food, min(250,len(food))) + random.sample(non, min(250,len(non)))
def get(a):
    for i in range(3):
        try:
            d = json.load(urllib.request.urlopen("https://api.usaspending.gov/api/v2/awards/%s/" % a["generated_internal_id"], timeout=90))
            c = d.get("latest_transaction_contract_data") or {}
            return {"id":a["Award ID"],"grp":grp(a),"amt":a["Award Amount"],"agency":a["Awarding Sub Agency"],
                    "recipient":a["Recipient Name"],"offers":c.get("number_of_offers_received"),
                    "competed":c.get("extent_competed_description"),"solicitation":c.get("solicitation_identifier"),
                    "commercial":c.get("commercial_item_acquisitio_description"),"proc":c.get("solicitation_procedures_description"),
                    "psc":(d.get("psc_hierarchy") or {}).get("base_code",{}).get("code")}
        except Exception as e:
            time.sleep(2*(i+1))
    return None
with cf.ThreadPoolExecutor(8) as ex:
    res = [r for r in ex.map(get, sample) if r]
json.dump(res, open(sys.argv[2],"w"))
print(len(res),"details saved")
