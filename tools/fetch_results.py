"""Listed lube companies from Yahoo Finance (no key): market cap daily; a new quarter's results once ALL four have it.

Rolls the scoreboard to a new quarter only when every listed company has revenue, EBITDA and net profit for that
quarter AND the same quarter a year earlier AND four consecutive quarters for TTM. Otherwise it changes nothing and
the update tracker keeps 'results' on the to-do list (form-free fallback: the weekly Claude task or a manual edit).
Operating margin = normalised EBITDA / revenue, which can differ by about a point from Screener.in's OPM.
"""
import json, ssl, pathlib, datetime as dt, urllib.request, certifi
R = pathlib.Path(__file__).resolve().parent.parent
CTX = ssl.create_default_context(cafile=certifi.where())
SYM = {"Castrol India": "CASTROLIND.NS", "Gulf Oil Lubricants": "GULFOILLUB.NS", "Savita Oil Technologies": "SOTL.NS", "Veedol (Tide Water)": "VEEDOL.NS"}
TYPES = "quarterlyOperatingRevenue,quarterlyNormalizedEBITDA,quarterlyNetIncome,quarterlyOrdinarySharesNumber,quarterlyGrossProfit"

def get(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30, context=CTX).read())

def series(sym):
    j = get(f"https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{sym}?type={TYPES}&period1=1640995200&period2={int(dt.datetime.now().timestamp()) + 86400}")
    out = {}
    for r in j["timeseries"]["result"]:
        k = r["meta"]["type"][0]
        out[k] = {x["asOfDate"]: x["reportedValue"]["raw"] for x in r.get(k, []) if x}
    return out

def qlabel(d): return dt.date.fromisoformat(d).strftime("%b %Y")
def back(d, months):
    y, m = int(d[:4]), int(d[5:7]) - months
    while m <= 0: m += 12; y -= 1
    last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    return str(last)

p = R/"data/lube_market.json"; L = json.load(open(p))
hp = R/"data/results_history.json"; HIST = json.load(open(hp)) if hp.exists() else {"data": {}}
rows = {r["co"]: r for r in L["scoreboard"] if r["co"] in SYM}
data, changed = {}, []
for co, sym in SYM.items():
    try:
        s = series(sym); price = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d")["chart"]["result"][0]["meta"]["regularMarketPrice"]
        data[co] = s
        sh = s.get("quarterlyOrdinarySharesNumber", {})
        if sh and price:
            mcap = round(price * sh[max(sh)] / 1e7)
            if rows[co].get("mcap") != mcap: rows[co]["mcap"] = mcap; changed.append(f"{co} mcap {mcap}")
            rows[co]["mcap_date"] = str(dt.date.today())
    except Exception as e:
        print("skip", co, e)

# Gross margin history (revenue minus cost of materials) for the cost & margin index; keeps earlier quarters if Yahoo drops them
mp = R/"data/margins.json"; M = json.load(open(mp)) if mp.exists() else {"_help": "Quarterly gross margin % = gross profit / revenue, Yahoo Finance. Written by tools/fetch_results.py.", "data": {}}
for co, d in data.items():
    rev, gp = d.get("quarterlyOperatingRevenue", {}), d.get("quarterlyGrossProfit", {})
    for q in rev:
        if q in gp and rev[q] > 0:
            M["data"].setdefault(co, {})[q] = round(gp[q] / rev[q] * 100, 1)
json.dump(M, open(mp, "w"), ensure_ascii=False, indent=1)

# Quarter roll (atomic across all four)
q0 = dt.datetime.strptime(next(iter(rows.values()))["q"], "%b %Y").date()
cur = (q0.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)  # "Sep 2026" -> 2026-09-30, the quarter-end Yahoo uses
if len(data) == len(SYM):
    common = set.intersection(*[set(d.get("quarterlyOperatingRevenue", {})) & set(d.get("quarterlyNetIncome", {})) & set(d.get("quarterlyNormalizedEBITDA", {})) for d in data.values()])
    newer = sorted(q for q in common if dt.date.fromisoformat(q) > cur)
    if newer:
        Q = newer[-1]; Qpy = back(Q, 12); upd = {}
        for co, d in data.items():
            rev, eb, ni = d["quarterlyOperatingRevenue"], d["quarterlyNormalizedEBITDA"], d["quarterlyNetIncome"]
            h = HIST["data"].get(co, {})
            def val(kind, q):  # ₹ crore (rev, ni) or % (opm): Yahoo first, then history
                if q in rev and q in ni and q in eb:
                    return {"rev": rev[q] / 1e7, "ni": ni[q] / 1e7, "opm": eb[q] / rev[q] * 100}[kind]
                return h.get(q, {}).get(kind)
            last4 = [back(Q, 3 * i) for i in range(4)]
            need = [val(k, q) for k in ("rev", "ni", "opm") for q in (Q, Qpy)] + [val("rev", q) for q in last4]
            if any(v is None for v in need):
                print(f"roll to {Q} blocked: {co} lacks year-ago or TTM quarters"); upd = None; break
            upd[co] = dict(q=qlabel(Q), sales=round(val("rev", Q)), sales_py=round(val("rev", Qpy)), opm=round(val("opm", Q)), opm_py=round(val("opm", Qpy)),
                           pat=round(val("ni", Q)), pat_py=round(val("ni", Qpy)), ttm=round(sum(val("rev", q) for q in last4)), data_src="Yahoo Finance")
            HIST["data"].setdefault(co, {})[Q] = {"rev": upd[co]["sales"], "opm": upd[co]["opm"], "ni": upd[co]["pat"], "src": "Yahoo Finance"}
        if upd:
            for co, u in upd.items(): rows[co].update(u)
            L["note"] = (f"Listed-company figures: Yahoo Finance quarterly data, {qlabel(Q)} quarter vs {qlabel(Qpy)} (₹ crore); operating margin = EBITDA ÷ revenue. "
                         "Unlisted players: latest public disclosures. Market share figures in India are not officially published; treat estimates as indicative.")
            changed.append(f"results rolled to {qlabel(Q)}")
json.dump(L, open(p, "w"), ensure_ascii=False, indent=1)
json.dump(HIST, open(hp, "w"), ensure_ascii=False, indent=1)
print("results:", "; ".join(changed) or "no change")
