"""Fetch free public energy series from FRED (no API key).
daily  -> data/market.csv   (Brent, WTI, NYH ULSD, NYH gasoline, Gulf jet, Henry Hub, USD/INR)
monthly-> data/monthly.csv  (Japan LNG, EU gas, Australian coal; World Bank/IMF via FRED)

Resilient by design: each series is fetched separately with retries; if FRED refuses or times out, that series keeps
the values already in the CSV and the script still exits 0, so the rest of the daily refresh carries on. tools/qa.py
flags the data as stale if FRED keeps failing for more than a week."""
import csv, io, ssl, time, urllib.request, pathlib, certifi
CTX = ssl.create_default_context(cafile=certifi.where())
R = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (compatible; energy-briefer/1.0; daily public-data digest)", "Accept": "text/csv,*/*"}
DAILY = {"brent":"DCOILBRENTEU","wti":"DCOILWTICO","ulsd_nyh":"DDFUELNYH","gasoline_nyh":"DGASNYH",
         "jet_gulf":"DJFUELUSGULF","henry_hub":"DHHNGSP","usdinr":"DEXINUS"}
MONTHLY = {"lng_japan":"PNGASJPUSDM","gas_eu":"PNGASEUUSDM","coal_aus":"PCOALAUUSDM"}
FAILED = []

def get(url):
    for attempt in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40, context=CTX).read().decode()
        except Exception as e:
            last = e; time.sleep(5 * (attempt + 1))
    raise last

def read_existing(path, series):
    cols = {}
    if path.exists():
        for row in csv.DictReader(open(path)):
            for k in series:
                if row.get(k) not in (None, ""): cols.setdefault(row["date"], {})[k] = float(row[k])
    return cols

def pull(path, series, start):
    cols = read_existing(path, series)
    for name, sid in series.items():
        try:
            txt = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}")
            fresh = {}
            for row in csv.DictReader(io.StringIO(txt)):
                d = row.get("observation_date") or row.get("DATE"); v = row.get(sid)
                if v and v != ".": fresh[d] = float(v)
            if not fresh: raise ValueError("empty response")
            for d in list(cols):  # replace this series wholesale with the fresh copy
                cols[d].pop(name, None)
            for d, v in fresh.items(): cols.setdefault(d, {})[name] = v
        except Exception as e:
            FAILED.append(f"{sid}: {e}")
        time.sleep(1)
    return {d: v for d, v in cols.items() if v}

def write(path, series, cols):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", *series])
        for d in sorted(cols): w.writerow([d, *[cols[d].get(k, "") for k in series]])
    print(path.name, len(cols), "rows, last", max(cols))

write(R/"data/market.csv", DAILY, pull(R/"data/market.csv", DAILY, "2014-01-01"))
write(R/"data/monthly.csv", MONTHLY, pull(R/"data/monthly.csv", MONTHLY, "2014-01-01"))
if FAILED:
    print(f"WARNING: {len(FAILED)} FRED series not refreshed (kept previous values):")
    for f in FAILED: print("  ", f)
