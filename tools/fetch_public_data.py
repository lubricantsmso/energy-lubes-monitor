"""Fetch free public energy series from FRED (no API key).
daily  -> data/market.csv   (Brent, WTI, NYH ULSD, NYH gasoline, Gulf jet, Henry Hub, USD/INR)
monthly-> data/monthly.csv  (Japan LNG, EU gas, Australian coal; World Bank/IMF via FRED)"""
import csv, io, ssl, urllib.request, pathlib, certifi
CTX = ssl.create_default_context(cafile=certifi.where())
R = pathlib.Path(__file__).resolve().parent.parent
DAILY = {"brent":"DCOILBRENTEU","wti":"DCOILWTICO","ulsd_nyh":"DDFUELNYH","gasoline_nyh":"DGASNYH",
         "jet_gulf":"DJFUELUSGULF","henry_hub":"DHHNGSP","usdinr":"DEXINUS"}
MONTHLY = {"lng_japan":"PNGASJPUSDM","gas_eu":"PNGASEUUSDM","coal_aus":"PCOALAUUSDM"}
def pull(series, start):
    cols = {}
    for name, sid in series.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}"
        txt = urllib.request.urlopen(url, timeout=30, context=CTX).read().decode()
        for row in csv.DictReader(io.StringIO(txt)):
            d = row.get("observation_date") or row.get("DATE"); v = row.get(sid)
            if v and v != ".": cols.setdefault(d, {})[name] = float(v)
    return cols
def write(path, series, cols):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", *series])
        for d in sorted(cols): w.writerow([d, *[cols[d].get(k, "") for k in series]])
    print(path.name, len(cols), "rows, last", max(cols))
write(R/"data/market.csv", DAILY, pull(DAILY, "2014-01-01"))
write(R/"data/monthly.csv", MONTHLY, pull(MONTHLY, "2014-01-01"))
