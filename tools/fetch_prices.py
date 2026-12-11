"""Latest daily closes for futures, FX and Indian indices (Yahoo Finance chart API, no key) into data/live_prices.json.

EIA spot benchmarks on FRED are published 2-4 days late; these closes fill the gap up to the last trading day.
"""
import json, ssl, urllib.request, urllib.parse, pathlib, datetime as dt, certifi
CTX = ssl.create_default_context(cafile=certifi.where())
R = pathlib.Path(__file__).resolve().parent.parent
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SYMS = [  # (yahoo symbol, label, unit, decimals, multiplier)
    ("BZ=F", "Brent futures", "$/bbl", 2, 1), ("CL=F", "WTI futures", "$/bbl", 2, 1),
    ("HO=F", "ULSD (diesel) futures", "$/bbl", 2, 42), ("RB=F", "RBOB gasoline futures", "$/bbl", 2, 42),
    ("NG=F", "Henry Hub futures", "$/MMBtu", 2, 1), ("INR=X", "USD/INR", "₹", 2, 1),
    ("^NSEI", "NIFTY 50", "", 0, 1), ("^BSESN", "Sensex", "", 0, 1),
]
out, prev = [], {}
p = R / "data/live_prices.json"
if p.exists():
    prev = {x["sym"]: x for x in json.load(open(p))}
for sym, label, unit, dp, mult in SYMS:
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(sym) + "?range=10d&interval=1d"
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20, context=CTX).read())["chart"]["result"][0]
        rows = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is not None]
        (t1, c1), (_, c0) = rows[-1], rows[-2]
        v, pv = c1 * mult, c0 * mult
        out.append(dict(sym=sym, label=label, unit=unit, dp=dp, v=round(v, 4), chg=round(v - pv, 4), pct=round((v / pv - 1) * 100, 2),
                        date=dt.datetime.fromtimestamp(t1, IST).strftime("%Y-%m-%d")))
    except Exception as e:
        print("skip", sym, e)
        if sym in prev:
            out.append(prev[sym])
json.dump(out, open(p, "w"), ensure_ascii=False, indent=1)
print([(x["label"], round(x["v"], 2), x["date"]) for x in out])
