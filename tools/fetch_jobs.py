"""Daily job openings for the 'Industry openings' section, from official company feeds only.

Reads config/job_sources.json: Greenhouse public boards API, careers-site RSS feeds, robots-listed job sitemaps (Workday, Chevron) and
the public Phenom search page (ADNOC), keeps India and GCC roles,
scores titles for relevance to lubricants / energy technical-commercial and quality roles, and adds PSU recruitment
notices from Google News. Writes data/jobs_public.json. No personal data: the scoring rules are generic.
"""
import json, re, ssl, time, pathlib, urllib.request, urllib.parse, email.utils, datetime as dt, certifi, xml.etree.ElementTree as ET
R = pathlib.Path(__file__).resolve().parent.parent
CTX = ssl.create_default_context(cafile=certifi.where())
C = json.load(open(R/"config/job_sources.json"))
UA = {"User-Agent": "Mozilla/5.0 (compatible; energy-briefer/1.0; jobs digest)"}
CC = C["countries"]; today = dt.date.today()

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40, context=CTX).read()

def score(title):
    t = title.lower(); return sum(w for pat, w in C["keywords"].items() if re.search(pat, t))

def country_of(loc):
    m = re.search(r",\s*([A-Z]{2})\s*(?:,|\)|$)", loc)
    if m and m.group(1) in CC: return CC[m.group(1)]
    for k, v in CC.items():
        if re.search(rf"\b{re.escape(v)}\b|\bDubai\b|\bAbu Dhabi\b|\bRiyadh\b|\bDoha\b|\bMuscat\b", loc, re.I):
            return v if re.search(rf"\b{re.escape(v)}\b", loc, re.I) else ("UAE" if re.search("Dubai|Abu Dhabi", loc) else "Saudi Arabia" if "Riyadh" in loc else "Qatar" if "Doha" in loc else "Oman")
    return None

jobs, seen, errs = [], set(), []
for g in C["greenhouse"]:
    try:
        for j in json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{g['board']}/jobs"))["jobs"]:
            locs = [l.strip() for l in j["location"]["name"].split(";")]
            ctry = next((c for c in (country_of(l) for l in locs) if c), None)
            if not ctry or j["absolute_url"] in seen: continue
            seen.add(j["absolute_url"])
            loc = "; ".join(l.split(" - ", 1)[-1] for l in locs if country_of(l))
            jobs.append(dict(t=j["title"].strip(), co=g["company"], loc=loc, ctry=ctry, d=j["updated_at"][:10], u=j["absolute_url"]))
    except Exception as e: errs.append(f"{g['company']}: {e}")
for s in C["rss"]:
    for kw in C["rss_keywords"]:
        time.sleep(0.6)
        try:
            root = ET.fromstring(get(f"https://{s['host']}/services/rss/job/?locale=en_US&keywords={urllib.parse.quote(kw)}"))
        except Exception as e: errs.append(f"{s['company']} {kw}: {e}"); continue
        for it in root.iter("item"):
            title, link = it.findtext("title") or "", (it.findtext("link") or "").split("?")[0]
            m = re.match(r"^(.*)\(([^()]*)\)\s*$", title)
            if not m or link in seen: continue
            name, loc = m.group(1).strip(), m.group(2)
            parts = [x.strip() for x in loc.split(",")]
            # SuccessFactors format is "City, State, CC, Zip": the country code is the third part ("IN" in second place is Indiana)
            ctry = CC.get(parts[2]) if len(parts) >= 3 else country_of("(" + loc + ")")
            if not ctry: continue
            seen.add(link); pd = it.findtext("pubDate")
            try: d = email.utils.parsedate_to_datetime(pd).date().isoformat()
            except Exception: d = ""
            jobs.append(dict(t=name, co=s["company"], loc=", ".join(loc.split(",")[:2]), ctry=ctry, d=d, u=link))
# Workday sites: the public job sitemap (listed in the site's robots.txt); title and location come from the job URL
for w in C.get("workday_sitemap", []):
    try:
        xml = get(w["url"]).decode("utf-8", "replace")
        for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
            loc_url = re.search(r"<loc>([^<]+)</loc>", block).group(1)
            m = re.search(w.get("pattern", r"/job/([^/]+)/([^/]+)$"), loc_url)
            if not m or loc_url in seen: continue
            place = m.group(1).replace("---", " – ").replace("-", " ")
            ctry = next((k for k, rx in C["city_country"].items() if re.search(rx, m.group(1), re.I)), None)
            if not ctry: continue
            title = re.sub(r"_R?\d+(-\d+)?$", "", m.group(2)).replace("---", " – ").replace("-", " ").strip()
            if title.islower():  # slug titles: restore capitals and common acronyms
                title = " ".join(x.upper() if x in ("ai","it","hr","hse","hes","lng","gsat","sap","oem","qa","qc","r&d","us","uk") else x.capitalize() for x in title.split())
            lm = None if w.get("no_dates") else re.search(r"<lastmod>([^<]+)</lastmod>", block)  # some sitemaps stamp every URL with the crawl time
            seen.add(loc_url); jobs.append(dict(t=title, co=w["company"], loc=place, ctry=ctry, d=lm.group(1)[:10] if lm else "", u=loc_url))
    except Exception as e: errs.append(f"{w['company']}: {e}")
# Avature sites: RSS feed filtered by country (the feed itself carries no location)
for a in C.get("avature_rss", []):
    for ctry, cid in a["countries"].items():
        time.sleep(0.6)
        try:
            root = ET.fromstring(get(f"{a['base']}?{a['country_field']}={cid}&listFilterMode=1&jobRecordsPerPage=50"))
        except Exception as e: errs.append(f"{a['company']} {ctry}: {e}"); continue
        for it in root.iter("item"):
            link = it.findtext("link") or ""
            if link in seen: continue
            pd = it.findtext("pubDate")
            try: d = email.utils.parsedate_to_datetime(pd).date().isoformat()
            except Exception: d = ""
            seen.add(link); jobs.append(dict(t=(it.findtext("title") or "").strip(), co=a["company"], loc=ctry, ctry=ctry, d=d, u=link))
# Phenom career sites: the public search-results page embeds the job list as JSON (10 per page)
for ph in C.get("phenom", []):
    frm, total = 0, 1
    while frm < min(total, 300):
        time.sleep(0.6)
        try:
            h = get(f"{ph['base']}/search-results?from={frm}&s=1").decode("utf-8", "replace")
            res = json.loads(re.search(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", h, re.S).group(1))["eagerLoadRefineSearch"]
        except Exception as e: errs.append(f"{ph['company']} page {frm}: {e}"); break
        total, batch = res.get("totalHits", 0), res["data"]["jobs"]
        if not batch: break
        for j in batch:
            ctry = country_of(j.get("location") or j.get("country") or "") or CC.get(j.get("country", ""))
            if not ctry and j.get("country") in CC.values(): ctry = j["country"]
            if not ctry and j.get("country") == "United Arab Emirates": ctry = "UAE"
            u = f"{ph['base']}/job/{j['jobId']}/{re.sub(r'[^A-Za-z0-9]+', '-', j['title']).strip('-')}"
            if not ctry or u in seen: continue
            sub = j.get("companyName", "")
            seen.add(u); jobs.append(dict(t=j["title"].strip(), co=ph["company"], loc=(j.get("city") or ctry) + (f" · {sub}" if sub and sub != ph["company"] else ""), ctry=ctry, d=(j.get("postedDate") or "")[:10], u=u))
        frm += len(batch)
for j in jobs: j["score"] = score(j["t"])
keep = sorted([j for j in jobs if j["score"] >= 3], key=lambda j: (j["score"], j["d"]), reverse=True)[:30]
# PSU recruitment notices (news), last 30 days
notices = []
try:
    q = C["notices_query"] + " when:30d"
    root = ET.fromstring(get("https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})))
    for it in root.iter("item"):
        t = it.findtext("title") or ""; src = it.findtext("source") or ""
        if src and t.endswith(" - " + src): t = t[: -len(src) - 3]
        if re.search(r"apprentice|trainee|graduate engineer trainee|\bGET\b|admit card|result|answer key|syllabus|salary|cut ?off|fraud|scam|alleg|arrest|court|\bBCI\b|placement|exam date|admit|discriminat", t, re.I): continue
        if not re.search(C.get("notices_must", "."), t, re.I) or not re.search(r"recruit|vacanc|posts?\b|hiring|apply|notification|openings", t, re.I): continue
        d = email.utils.parsedate_to_datetime(it.findtext("pubDate")).date().isoformat() if it.findtext("pubDate") else ""
        notices.append(dict(t=t, s=src, d=d, u=it.findtext("link")))
        if len(notices) >= 8: break
except Exception as e: errs.append(f"notices: {e}")
out = dict(updated=str(today), sources=[g["company"] for g in C["greenhouse"]] + [s["company"] for s in C["rss"]] + [w["company"] for w in C.get("workday_sitemap", [])] + [a["company"] for a in C.get("avature_rss", [])] + [ph["company"] for ph in C.get("phenom", [])], scanned=len(jobs), jobs=keep, notices=notices, errors=errs)
prev = R/"data/jobs_public.json"
if not keep and prev.exists():  # keep yesterday's list if every feed failed
    out = json.load(open(prev)); out["errors"] = errs
json.dump(out, open(prev, "w"), ensure_ascii=False, indent=1)
print(f"jobs: scanned {len(jobs)}, kept {len(keep)}, notices {len(notices)}, errors {len(errs)}")
for j in keep[:15]: print(f"  {j['score']:>2} {j['d']} {j['co']:<10} {j['t'][:60]:<60} {j['loc']}")
