"""Work out which hand-curated data is due for a refresh; write data/updates_due.json and a markdown checklist.

Signals: new source publications seen in Google News RSS, plus calendar rules (SEBI results deadlines,
monthly FADA cycle, curated-news age). The daily workflow turns the checklist into a GitHub issue that the
weekly Claude task works through (see AGENT.md, "Weekly maintenance").
"""
import json, csv, os, ssl, time, pathlib, datetime as dt, urllib.request, urllib.parse, email.utils, certifi, xml.etree.ElementTree as ET
R = pathlib.Path(__file__).resolve().parent.parent
CTX = ssl.create_default_context(cafile=certifi.where())
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
today = dt.date.fromisoformat(os.environ["BRIEF_TODAY"]) if os.environ.get("BRIEF_TODAY") else dt.datetime.now(IST).date()  # override for testing
OFFLINE = bool(os.environ.get("BRIEF_OFFLINE"))

def rss(q, when="21d"):
    if OFFLINE: return []
    time.sleep(1.2)
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": f"{q} when:{when}", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    try:
        root = ET.fromstring(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (energy-briefer)"}), timeout=30, context=CTX).read())
    except Exception as e:
        print("rss skip", q, e); return []
    out = []
    for it in root.iter("item"):
        d = it.findtext("pubDate"); d = email.utils.parsedate_to_datetime(d).astimezone(IST).date() if d else None
        out.append({"t": it.findtext("title") or "", "d": d, "u": it.findtext("link")})
    return out

FORM = "https://github.com/lubricantsmso/energy-lubes-monitor/issues/new?template="
due = []
# 1. Base oil: a newer Lubes'n'Greases Asia report than our latest row
rows = list(csv.DictReader(open(R/"data/base_oil_public.csv"))); last_bo = max(dt.date.fromisoformat(r["date"]) for r in rows)
# Reports are dated Mondays and usually online within ~2 days; Google News indexes them late, so the calendar is the main trigger.
lag = today - dt.timedelta(days=2); expected = lag - dt.timedelta(days=lag.weekday())
newer = [x for x in rss('site:lubesngreases.com "Weekly Asia Base Oil Price Report"') if x["d"] and x["d"] > last_bo]
if expected > last_bo or newer:
    due.append({"key": "base_oil", "what": "Base oil prices (Asia, weekly)",
                "why": f"latest row {last_bo}; report for {expected} expected" + (f"; {len(newer)} newer report(s) seen in news" if newer else ""),
                "how": f"Fill in the base oil form ({FORM}base-oil.yml), or let the weekly Claude task do it. Manual route: read each newer https://www.lubesngreases.com/bor-asia/weekly-asia-base-oil-price-report-NNN/ (NNN increments weekly; 132 = 7 Dec 2026). Append FOB Asia rows for Gr I SN150, Gr II 150N, Gr II 500N, Gr III 4cSt, Gr III 6cSt to data/base_oil_public.csv with the URL; update data/base_oil_note.json (date, one-line driver in your own words, URL)."})
# 2. Vehicle demand: FADA releases around the 4th–9th for the previous month
D = json.load(open(R/"data/demand.json")); have = dt.datetime.strptime(D["month"], "%b %Y").date()
want = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)  # previous calendar month
if want > have and today.day >= 6:
    hits = [x for x in rss("FADA vehicle retail sales", "10d") if x["d"] and x["d"] >= today.replace(day=1)]
    due.append({"key": "demand", "what": f"FADA vehicle retail data for {want:%b %Y}",
                "why": f"page has {D['month']}; " + (f"{len(hits)} FADA headline(s) this month" if hits else "release window open"),
                "how": f"Paste the link to FADA's monthly press-release PDF into the FADA form ({FORM}fada.yml); everything (segments, last year, YTD, EV share) is read from it. Or let the weekly Claude task do it. Manual route: from FADA's release (fada.in) or reliable coverage of it: units and YoY for 2W, 3W, PV, CV, tractor, CE and total; EV units/YoY and YTD share; rural vs urban 2W growth; PV inventory days; 2–3 notes. Update data/demand.json (month, released, src, rows, notes). Keep the 'lube' mapping text."})
# 2b. State-wise registrations (Vahan), monthly; usable from about the 5th once the previous month has settled
sp = R/"data/states.json"; have_s = dt.datetime.strptime(json.load(open(sp))["month"], "%b %Y").date() if sp.exists() else None
if today.day >= 5 and (have_s is None or want > have_s):
    due.append({"key": "vahan", "what": f"State-wise registrations (Vahan) for {want:%b %Y}",
                "why": f"map shows {have_s:%b %Y}" if have_s else "the state demand map has no data yet",
                "how": f"Fill in the Vahan form ({FORM}vahan.yml): on vahan.parivahan.gov.in/vahan4dashboard choose State (rows) × Vehicle Category Group (columns) for {want:%b %Y}, copy the table and paste it; add the same month last year for the growth view. If Vahan is down, try again later."})

# 3. Listed-company results: SEBI allows 45 days after quarter end (60 for the March quarter)
L = json.load(open(R/"data/lube_market.json"))
q = next((r["q"] for r in L["scoreboard"] if r.get("listed")), None)
if q:
    qe = dt.datetime.strptime(q, "%b %Y").date(); nxt_m = qe.month % 12 + 3; nxt_y = qe.year + (1 if qe.month + 3 > 12 else 0)
    nxt = dt.date(nxt_y, nxt_m if nxt_m <= 12 else nxt_m - 12, 1); nxt_end = (nxt.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    deadline = nxt_end + dt.timedelta(days=60 if nxt_end.month == 3 else 45)
    if today > nxt_end + dt.timedelta(days=20):
        due.append({"key": "results", "what": f"Quarterly results for the {nxt_end:%b %Y} quarter",
                    "why": f"scoreboard shows {q}; filing deadline {deadline}" + (" (passed)" if today > deadline else ""),
                    "how": "Usually automatic: the daily job rolls the table forward once Yahoo Finance has the quarter for all four companies. If it stays due past the deadline, do it by hand: for Castrol India, Gulf Oil Lubricants (consolidated), Savita (consolidated) and Veedol (consolidated) take sales, OPM %, net profit for the new quarter and the same quarter last year, plus TTM sales and market cap, from Screener.in or the BSE filing. Update scoreboard fields q, sales, sales_py, opm, opm_py, pat, pat_py, ttm, mcap. Castrol reports Jan–Dec; the rest Apr–Mar."})
# 4. Curated news and analyst notes age
nu = dt.date.fromisoformat(json.load(open(R/"data/news.json"))["updated"]); lu = dt.date.fromisoformat(L["updated"])
if (today - nu).days >= 7:
    due.append({"key": "news", "what": "Curated energy reading list", "why": f"last curated {nu}",
                "how": "Refresh data/news.json: 5–6 best articles per section from the last 7 days (title, outlet, date, URL); set 'updated'."})
if (today - lu).days >= 7:
    due.append({"key": "lube", "what": "Lube market: curated stories, playbook moves, analyst notes", "why": f"last updated {lu}",
                "how": "Review the last 7 days of lube news (the page's Companies / Strategy & share / Trade press feeds are a good start). Add 3–6 dated articles to data/lube_market.json 'articles', update affected 'move' texts, review the two 'themes'. Mark single-source or undated claims with ⚠️. Set 'updated'."})
# 5. PSU annual reports (published around August each year)
fy = L.get("psu", {}).get("fy", "")
if today.month >= 9 and fy.split("-")[-1].strip()[-2:] != str(today.year)[-2:]:  # FYxx-yy reports land ~Aug of 20yy
    due.append({"key": "psu", "what": "PSU annual reports (SERVO, HP Lubricants, MAK)", "why": f"table shows {fy}",
                "how": "Read the new IndianOil, HPCL and BPCL annual reports' lubricants sections; update lube_market.json 'psu' rows and the PSU playbook cards with page references."})

json.dump({"checked": str(today), "due": due}, open(R/"data/updates_due.json", "w"), ensure_ascii=False, indent=1)
md = ["Data the daily job cannot refresh by itself. The weekly Claude task works through this list (AGENT.md → *Weekly maintenance*) and closes the issue when it is empty.", "",
      f"_Checked {today}._", ""] + [f"- [ ] **{d['what']}** — {d['why']}  \n  How: {d['how']}" for d in due]
(R/"data/updates_due.md").write_text("\n".join(md) + "\n")
print(f"{len(due)} update(s) due:", ", ".join(d["key"] for d in due) or "none")
