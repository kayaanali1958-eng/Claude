#!/usr/bin/env python3
"""Daily SAM.gov pull for small-business set-asides in PSC groups 75/79/85/89.

Usage: python3 daily.py [--hours 24] [--out bids] [--csv path-to-existing-csv]

Steps (no API keys needed):
  1. Download SAM.gov's public daily Contract Opportunities extract.
  2. Keep solicitations posted in the window, small-business set-aside, PSC 75/79/85/89,
     not AbilityOne, not brand-name-only (both by text match; flagged, not silently dropped).
  3. For each: download public attachments, extract text from spreadsheets/PDFs,
     look up prior awards for the same buyer + PSC on USAspending.
  4. Write bids/<date>/<notice>/opportunity.json + attachments + summary.csv for the tracker.
The dollar filter ($15k-$350k) uses the prior-award history, because SAM.gov
solicitations don't carry an estimated value. Unknown values are kept and flagged.
"""
import argparse, csv, datetime as dt, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

CSV_URL = "https://falextracts.s3.amazonaws.com/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv"
SAM_RES = "https://sam.gov/api/prod/opps/v3/opportunities/{}/resources?excludeDeleted=false&withScanResult=false"
SAM_FILE = "https://sam.gov/api/prod/opps/v3/opportunities/resources/files/{}/download"
USAS = "https://api.usaspending.gov/api/v2/search/spending_by_award/"

# 75 office, 79 cleaning, 85 toiletries, 89 food (backtest: ~3 non-food bids/month on their own), plus
# product groups a reseller can source without manufacturer approval: 71 furniture, 72 furnishings,
# 73 food-service equipment, 80 paints/adhesives/brushes, 81 containers/packaging.
PSC_GROUPS = ("75", "79", "85", "89", "71", "72", "73", "80", "81")
SOL_TYPES = {"Combined Synopsis/Solicitation", "Solicitation"}
# Total and partial small-business set-asides. Certification-only set-asides (8(a), HUBZone,
# SDVOSB, WOSB...) are listed separately in CERT_SETASIDES and only kept if you hold that status.
SB_SETASIDES = {"SBA", "SBP", '["SBA"]'}
CERT_SETASIDES = {"8A", "8AN", "HZC", "HZS", "SDVOSBC", "SDVOSBS", "WOSB", "WOSBSS", "EDWOSB", "EDWOSBSS", "VSA", "VSS"}
MIN_VALUE, MAX_VALUE = 15000, 350000

ABILITYONE = re.compile(r"abilityone|ability one|javits|\bjwod\b|sourceamerica|national industries for the blind|\bNIB\b|\bNISH\b|procurement list", re.I)
LOCAL_OR_SERVICE = re.compile(r"refrigerated|lift[- ]gate|prime vendor|\bEDI\b|install(ation)?\b|removal|on[- ]site|repair|cater(ed|ing)|prepared (breakfast|lunch|dinner|meals)|non-personal services", re.I)
APPROVED_SOURCE = re.compile(r"approved source|qualified products list|\bQPL\b", re.I)
BRAND_ONLY = re.compile(r"brand[- ]name[- ]only|brand name,? no substitut|no substitut|no equals?\b|only (the )?brand|sole[- ]brand|brand[- ]name justification", re.I)

csv.field_size_limit(10**9)


def http(url, data=None, timeout=120, tries=4):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "govbid/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            err = e
            time.sleep(3 * (i + 1))
    raise err


def download_csv(path):
    subprocess.run(["curl", "-sfL", "--retry", "3", "-m", "900", "-o", path, CSV_URL], check=True)


def load_seen(path):
    try:
        return set(json.load(open(path)))
    except Exception:
        return set()


def select(rows, since, seen, cert_ok):
    keep, flagged = [], []
    by_sol = {}
    for r in rows:
        if r["Type"] not in SOL_TYPES or r["ClassificationCode"][:2] not in PSC_GROUPS:
            continue
        if r["PostedDate"][:19] < since:
            continue
        sa = r["SetASideCode"]
        if sa not in SB_SETASIDES and sa not in (CERT_SETASIDES & cert_ok):
            continue
        key = r["Sol#"] or r["NoticeId"]
        if key not in by_sol or r["PostedDate"] > by_sol[key]["PostedDate"]:
            by_sol[key] = r  # latest amendment wins
    for r in by_sol.values():
        if r["NoticeId"] in seen:
            continue
        text = r["Title"] + " " + r["Description"]
        reason = ("AbilityOne" if ABILITYONE.search(text) else "brand-name only" if BRAND_ONLY.search(text)
                  else "approved-source/QPL part" if APPROVED_SOURCE.search(text)
                  else "needs local fleet or on-site work" if LOCAL_OR_SERVICE.search(text) else None)
        try:
            days_left = (dt.datetime.fromisoformat(r["ResponseDeadLine"][:19]) - dt.datetime.fromisoformat(r["PostedDate"][:19])).days
        except ValueError:
            days_left = None
        if reason is None and days_left is not None:
            if days_left < 3:
                reason = "under 3 days to bid"
            elif r["ClassificationCode"].startswith("89") and days_left < 5:
                reason = "food, under 5 days to bid"
            elif days_left > 200:
                reason = "due date looks wrong on SAM (likely year typo) - read the documents"
        (flagged if reason else keep).append((r, reason))
    return keep, flagged


def attachments(notice_id, folder):
    out = []
    try:
        d = json.loads(http(SAM_RES.format(notice_id)))
    except Exception as e:
        return [{"error": f"attachment list failed: {e}"}]
    for lst in d.get("_embedded", {}).get("opportunityAttachmentList", []):
        for a in lst.get("attachments", []):
            if a.get("accessLevel") != "public" or a.get("deletedFlag") == "1" or a.get("type") != "file":
                continue
            name = re.sub(r"[^\w.\- ]", "_", a["name"])[:120]
            path = os.path.join(folder, name)
            try:
                open(path, "wb").write(http(SAM_FILE.format(a["resourceId"]), timeout=180))
                out.append({"name": name, "text": extract_text(path)})
            except Exception as e:
                out.append({"name": name, "error": str(e)})
    return out


def extract_text(path, limit=60000):
    low = path.lower()
    try:
        if low.endswith((".xlsx", ".xlsm")):
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            lines = []
            for ws in wb.worksheets:
                lines.append(f"## sheet: {ws.title}")
                for row in ws.iter_rows(values_only=True):
                    vals = ["" if v is None else str(v) for v in row]
                    if any(vals):
                        lines.append(" | ".join(vals).rstrip(" |"))
            return "\n".join(lines)[:limit]
        if low.endswith(".pdf"):
            return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=120).stdout[:limit]
        if low.endswith((".txt", ".csv")):
            return open(path, encoding="utf-8", errors="replace").read()[:limit]
        if low.endswith(".docx"):
            import zipfile
            xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8", "replace")
            return re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))[:limit]
    except Exception as e:
        return f"[could not extract: {e}]"
    return ""


def prior_awards(r, limit=5):
    """Most recent awards from the same buying office for the same PSC (USAspending)."""
    office = (r["Office"] or "").strip()
    words = [w for w in re.findall(r"[A-Za-z]{3,}", office) if w.upper() not in {"DEPT", "THE", "AND", "FOR", "FIELD", "OFFICES"}]
    body = {
        "filters": {
            "time_period": [{"start_date": (dt.date.today() - dt.timedelta(days=730)).isoformat(), "end_date": dt.date.today().isoformat()}],
            "award_type_codes": ["A", "B", "C", "D"],
            "psc_codes": [r["ClassificationCode"]] if len(r["ClassificationCode"]) == 4 else {"require": [["Product", r["ClassificationCode"][:2]]]},
        },
        "fields": ["Award ID", "Recipient Name", "Award Amount", "Start Date", "Description", "Awarding Sub Agency"],
        "limit": limit, "sort": "Start Date", "order": "desc",
    }
    if words:
        body["filters"]["keywords"] = [" ".join(words[:3])]
    try:
        res = json.loads(http(USAS, json.dumps(body).encode()))["results"]
    except Exception as e:
        return {"error": str(e), "awards": []}
    return {"query": body["filters"].get("keywords"), "awards": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--out", default="bids")
    ap.add_argument("--csv", help="use an already-downloaded extract")
    ap.add_argument("--certs", default="", help="comma list of certification set-asides you hold, e.g. WOSB,HZC")
    ap.add_argument("--no-attachments", action="store_true")
    ap.add_argument("--ids", default="", help="comma list of notice IDs to (re)process regardless of date or seen list")
    a = ap.parse_args()

    csv_path = a.csv or os.path.join(a.out, "_cache", "sam_full.csv")
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    if not a.csv:
        download_csv(csv_path)
    rows = csv.DictReader(open(csv_path, encoding="latin-1", newline=""))
    # SAM posted dates are US Eastern; compare in a fixed UTC-5 offset (close enough for a 24h+ window).
    now_et = dt.datetime.utcnow() - dt.timedelta(hours=5)
    since = (now_et - dt.timedelta(hours=a.hours)).strftime("%Y-%m-%d %H:%M:%S")
    seen_path = os.path.join(a.out, "seen.json")
    seen = load_seen(seen_path)
    if a.ids:
        want = set(a.ids.split(","))
        keep, flagged = [(r, None) for r in rows if r["NoticeId"] in want], []
    else:
        keep, flagged = select(rows, since, seen, set(filter(None, a.certs.upper().split(","))))

    day = now_et.strftime("%Y-%m-%d")
    day_dir = os.path.join(a.out, day)
    os.makedirs(day_dir, exist_ok=True)
    summary = []
    for r, _ in keep:
        folder = os.path.join(day_dir, r["NoticeId"])
        os.makedirs(folder, exist_ok=True)
        prior = prior_awards(r)
        amts = [p["Award Amount"] for p in prior["awards"] if p.get("Award Amount")]
        last = amts[0] if amts else None
        if last is None:
            value_check = "unknown (no prior award found) - check the schedule"
        elif MIN_VALUE <= last <= MAX_VALUE:
            value_check = "in range"
        else:
            value_check = f"out of range (last award ${last:,.0f})"
        att = [] if a.no_attachments else attachments(r["NoticeId"], folder)
        opp = {
            "notice_id": r["NoticeId"], "solicitation": r["Sol#"], "title": r["Title"], "type": r["Type"],
            "agency": r["Department/Ind.Agency"], "sub_tier": r["Sub-Tier"], "office": r["Office"],
            "psc": r["ClassificationCode"], "naics": r["NaicsCode"], "set_aside": r["SetASideCode"],
            "posted": r["PostedDate"], "due": r["ResponseDeadLine"],
            "delivery": {k: r[k] for k in ("PopStreetAddress", "PopCity", "PopState", "PopZip", "PopCountry")},
            "office_address": {"city": r["City"], "state": r["State"], "zip": r["ZipCode"]},
            "contact": {"name": r["PrimaryContactFullname"], "email": r["PrimaryContactEmail"], "phone": r["PrimaryContactPhone"]},
            "link": r["Link"], "description": r["Description"],
            "prior_awards": prior, "last_award_amount": last, "value_check": value_check,
            "attachments": att,
        }
        json.dump(opp, open(os.path.join(folder, "opportunity.json"), "w"), indent=2)
        summary.append({
            "notice_id": r["NoticeId"], "solicitation": r["Sol#"], "title": r["Title"], "buyer": r["Office"] or r["Sub-Tier"],
            "psc": r["ClassificationCode"], "set_aside": r["SetASideCode"], "posted": r["PostedDate"][:10],
            "due": r["ResponseDeadLine"][:16], "deliver_to": " ".join(filter(None, [r["PopCity"] or r["City"], r["PopState"] or r["State"], r["PopZip"] or r["ZipCode"]])),
            "last_award": last or "", "last_winner": prior["awards"][0]["Recipient Name"] if prior["awards"] else "",
            "value_check": value_check, "attachments": len([x for x in att if "text" in x]), "link": r["Link"],
        })
        seen.add(r["NoticeId"])
    with open(os.path.join(day_dir, "flagged.json"), "w") as f:
        json.dump([{"notice_id": r["NoticeId"], "title": r["Title"], "reason": why, "link": r["Link"]} for r, why in flagged], f, indent=2)
    if summary:
        with open(os.path.join(day_dir, "summary.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(summary[0]))
            w.writeheader()
            w.writerows(summary)
    json.dump(sorted(seen), open(seen_path, "w"))
    print(json.dumps({"day": day, "since_et": since, "kept": len(summary), "flagged": len(flagged),
                      "in_range": sum(1 for s in summary if s["value_check"] == "in range"), "folder": day_dir}))


if __name__ == "__main__":
    sys.exit(main())
