"""Quality gate run before publishing. Exit 1 on hard errors (the workflow then skips the publish and opens an issue).

  python tools/qa.py            data and page checks
  python tools/qa.py --links    also check every source link (slow; warnings only)
Writes data/qa_report.md.
"""
import json, csv, re, sys, ssl, pathlib, datetime as dt, urllib.request, certifi
R = pathlib.Path(__file__).resolve().parent.parent
E, W = [], []  # hard errors, warnings
def err(m): E.append(m)
def warn(m): W.append(m)
today = dt.date.today()

def load(p):
    try: return json.load(open(R/p))
    except Exception as e: err(f"{p}: does not parse ({e})"); return None

L = load("data/lube_market.json"); N = load("data/news.json"); Dm = load("data/demand.json"); G = load("data/glossary.json")
WT = load("data/watch.json"); LV = load("data/live_news.json"); LP = load("data/live_prices.json"); BN = load("data/base_oil_note.json")

# Lube scoreboard
if L:
    for r in L["scoreboard"]:
        for f in ("co", "move", "src"):
            if not r.get(f): err(f"scoreboard '{r.get('co')}': missing {f}")
        if r.get("listed"):
            for f in ("q", "sales", "sales_py", "opm", "opm_py", "pat", "pat_py", "ttm", "mcap"):
                if r.get(f) is None: err(f"{r['co']}: listed but missing {f}")
            if r.get("sales") and not (0 < r["sales"] < 50000): err(f"{r['co']}: implausible quarterly sales {r['sales']} cr")
            if r.get("opm") is not None and not (-20 <= r["opm"] <= 60): err(f"{r['co']}: implausible OPM {r['opm']}%")
            if r.get("sales") and r.get("sales_py") and abs(r["sales"] / r["sales_py"] - 1) > 1.5: warn(f"{r['co']}: sales growth over 150% — double-check")
    qs = {r["q"] for r in L["scoreboard"] if r.get("listed")}
    if len(qs) > 1: err(f"listed scoreboard mixes quarters: {sorted(qs)}")
    names = [r["co"] for r in L["scoreboard"]]
    if len(names) != len(set(names)): err("duplicate company in scoreboard")
    if names and names[0] != "IndianOil SERVO": warn("playbook order: SERVO is no longer first")
    for a in L["articles"]:
        if not re.match(r"\d{4}(-\d{2}){0,2}$", a.get("d", "")): warn(f"lube article has odd date '{a.get('d')}': {a['t'][:50]}")
    P = L.get("psu")
    if P:
        for r in P["rows"]:
            if not (0 < r["vol"] < P["market_mmt"] * 1000): err(f"PSU {r['co']}: volume {r['vol']} TMT out of range")

# Base oil
rows = list(csv.DictReader(open(R/"data/base_oil_public.csv")))
seen = set()
for r in rows:
    k = (r["date"], r["grade"])
    if k in seen: err(f"base oil duplicate row {k}")
    seen.add(k)
    lo, hi = float(r["low"]), float(r["high"])
    if not (300 <= lo < hi <= 8000): err(f"base oil {k}: implausible range {lo}-{hi}")
    if hi - lo > 200: warn(f"base oil {k}: wide range {lo}-{hi}")
    if not r["source"].startswith("http"): err(f"base oil {k}: no source URL")
by = {}
for r in rows: by.setdefault(r["grade"], []).append(r)
for g, rs in by.items():
    rs.sort(key=lambda r: r["date"])
    for a, b in zip(rs, rs[1:]):
        ma, mb = (float(a["low"]) + float(a["high"])) / 2, (float(b["low"]) + float(b["high"])) / 2
        if abs(mb / ma - 1) > 0.12: warn(f"base oil {g}: {a['date']}→{b['date']} moved {100*(mb/ma-1):+.0f}% in one step — check for a typo")
last_bo = max(dt.date.fromisoformat(r["date"]) for r in rows)
if (today - last_bo).days > 21: warn(f"base oil data is {(today-last_bo).days} days old")
if BN and BN.get("date") != str(last_bo): warn(f"base_oil_note.json is for {BN.get('date')}, latest prices are {last_bo}")

# Demand
if Dm:
    tot = sum(r["units"] for r in Dm["rows"])
    if abs(tot - Dm["total"]) > Dm["total"] * 0.01: err(f"demand rows sum to {tot}, total says {Dm['total']}")

# Market data freshness
import pandas as pd
m = pd.read_csv(R/"data/market.csv", parse_dates=["date"])
age = (pd.Timestamp(today) - m["date"].max()).days
if age > 7: err(f"FRED daily data is {age} days old (fetch probably failing)")
if LP:
    pa = (today - dt.date.fromisoformat(LP[0]["date"])).days
    if pa > 5: warn(f"Yahoo closes are {pa} days old")
if LV:
    empty = [k for k, v in LV.items() if not v]
    if empty: warn(f"no live headlines for: {', '.join(empty)}")
if N and (today - dt.date.fromisoformat(N["updated"])).days > 14: warn(f"curated news last updated {N['updated']}")
if G:
    ks = [k for e in G for k in e["k"]]
    dup = {k for k in ks if ks.count(k) > 1}
    if dup: err(f"glossary duplicate keys: {sorted(dup)}")
if WT is not None and len(WT) < 3: warn("watch list has fewer than 3 items")

# Cost model and margins
CMd = load("config/cost_model.json")
if CMd:
    grades = {r["grade"] for r in rows}
    for t in CMd["tiers"]:
        tot = sum(t["blend"].values()) + t["additive_share"]
        if abs(tot - 1) > 0.02: err(f"cost model '{t['name']}': blend + additives = {tot:.2f}, should be 1.00")
        miss = [g for g in t["blend"] if g not in grades]
        if miss: err(f"cost model '{t['name']}': no base oil prices for {miss}")
MGd = load("data/margins.json")
if MGd:
    for co, qs in MGd["data"].items():
        for q, v in qs.items():
            if not (0 < v < 80): err(f"gross margin {co} {q}: {v}% is implausible")

# FADA history
FHd = load("data/fada_history.json") if (R/"data/fada_history.json").exists() else None
if FHd:
    for mk, mv in FHd["months"].items():
        sg_ = mv.get("seg", {}); tot = sg_.get("TOTAL", {}).get("units")
        parts = [sg_.get(k, {}).get("units") for k in ("2W", "3W", "PV", "TR", "CE", "CV")]
        if tot and all(p_ is not None for p_ in parts) and abs(sum(parts) - tot) > tot * 0.01: err(f"FADA {mk}: segments add up to {sum(parts):,}, total {tot:,}")
    if Dm and dt.datetime.strptime(Dm["month"], "%b %Y").strftime("%Y-%m") not in FHd["months"]:
        warn(f"FADA history has no entry for {Dm['month']} (page summary and trends differ)")

# Job openings
JPd = load("data/jobs_public.json") if (R/"data/jobs_public.json").exists() else None
if JPd:
    if (today - dt.date.fromisoformat(JPd["updated"])).days > 3: warn(f"job openings last refreshed {JPd['updated']}")
    if JPd.get("errors"): warn(f"job feeds: {len(JPd['errors'])} error(s), e.g. {JPd['errors'][0][:80]}")

# State map
STd = load("data/states.json") if (R/"data/states.json").exists() else None
if STd:
    cur = STd["history"].get(STd["month"], {})
    if len(cur) < 25: err(f"states.json {STd['month']}: only {len(cur)} states")
    for sid, x in cur.items():
        if any(v < 0 for v in x.values()): err(f"states.json: negative units for {sid}")

# Built page
for page in ("docs/index.html",):
    h = (R/page).read_text()
    if "/*__DATA__*/null" in h: err(f"{page}: data not injected")
    for bad in ("amitesh", "profile.yaml", "GATE AIR", "matched to your profile"):
        if bad.lower() in h.lower(): err(f"{page}: contains private marker '{bad}'")
    if '"jobs": []' not in h: err(f"{page}: public page carries jobs data")
    mD = re.search(r"var D=(\{.*?\});\n", h, re.S)
    try: PD = json.loads(mD.group(1)) if mD else {}
    except Exception: PD = {}; err(f"{page}: embedded data does not parse")
    if PD.get("private") is not None or re.search(r"OneDrive|private_sources|privtpl", h, re.I):
        err(f"{page}: private data must never be on the public page")
    if len(h) < 50000: err(f"{page}: suspiciously small ({len(h)} bytes)")

# Links (optional)
if "--links" in sys.argv:
    ctx = ssl.create_default_context(cafile=certifi.where()); urls = set()
    if L:
        for r in L["scoreboard"]: urls |= {u for u in (r.get("src"), r.get("share_src")) if u}
        urls |= {a["u"] for a in L["articles"]} | {r["src"] for r in L.get("psu", {}).get("rows", [])}
    if N: urls |= {a["u"] for v in N["sections"].values() for a in v}
    urls |= {r["source"] for r in rows}
    for u in sorted(urls):
        try:
            code = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "energy-briefer-linkcheck/1.0"}), timeout=20, context=ctx).status
        except urllib.error.HTTPError as e: code = e.code
        except Exception as e: code = type(e).__name__
        if code in (404, 410): warn(f"link gone ({code}): {u}")
        elif code not in (200, 401, 403, 429): warn(f"link problem ({code}): {u}")

rep = [f"# QA report {today}", "", f"**{len(E)} error(s), {len(W)} warning(s)**", ""] + [f"- ❌ {x}" for x in E] + [f"- ⚠️ {x}" for x in W]
(R/"data/qa_report.md").write_text("\n".join(rep) + "\n")
print("\n".join(rep))
sys.exit(1 if E else 0)
