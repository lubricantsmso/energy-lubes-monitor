"""Builds dashboard.html from ICIS history + price_metrics.json + highlights/jobs.
Usage: .venv/bin/python tools/build_dashboard.py   (run after price_analytics.py)"""
import json, pandas as pd, pathlib
R = pathlib.Path(__file__).resolve().parent.parent
m = json.load(open(R/"reports/price_metrics.json"))
df = pd.read_excel(R/"inputs/icis_history.xlsx", header=1)
df = df[pd.to_datetime(df["Date"], errors="coerce").notna()].copy()
df["Date"] = pd.to_datetime(df["Date"]); df = df.set_index("Date").sort_index()
df["G3"] = (df["Lower Limit 4 cSt"] + df["Upper Limit 4 cSt"]) / 2
cols = {"SN 150":"Gr I SN150","SN 500":"Gr I SN500","H 150":"Gr II 150N","H500":"Gr II 500N","G3":"Gr III 4cSt"}
w = df["2024-01-01":][list(cols)].apply(pd.to_numeric, errors="coerce")
series = {"dates":[d.strftime("%Y-%m-%d") for d in w.index],
          "lines":{cols[c]:[None if pd.isna(v) else float(v) for v in w[c]] for c in cols}}
p = (df["G3"] - pd.to_numeric(df["SN 150"], errors="coerce")).dropna()
prem = {"dates":[d.strftime("%Y-%m-%d") for d in p.index], "v":[float(x) for x in p]}
data = dict(metrics=m, series=series, premium=prem,
            jobs=json.load(open(R/"config/jobs.json")), hl=json.load(open(R/"config/highlights.json")))
html = open(R/"tools/templates/dashboard.html").read().replace("/*__DATA__*/null", json.dumps(data))
open(R/"dashboard.html","w").write(html); print("wrote", R/"dashboard.html")
