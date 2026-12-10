"""Build dashboard.html (energy-sector briefer) from public data.
Run: .venv/bin/python tools/fetch_public_data.py && .venv/bin/python tools/build_dashboard.py"""
import json, csv, sys, pathlib, pandas as pd
PUBLIC = "--public" in sys.argv  # shareable build: no jobs, generic greeting -> docs/index.html
R = pathlib.Path(__file__).resolve().parent.parent
d = pd.read_csv(R/"data/market.csv", parse_dates=["date"]).set_index("date").sort_index()
m = pd.read_csv(R/"data/monthly.csv", parse_dates=["date"]).set_index("date").sort_index()
d["ulsd_bbl"] = d["ulsd_nyh"]*42; d["gas_bbl"] = d["gasoline_nyh"]*42; d["jet_bbl"] = d["jet_gulf"]*42
d["diesel_crack"] = d["ulsd_bbl"] - d["brent"]; d["gasoline_crack"] = d["gas_bbl"] - d["brent"]
d["jet_crack"] = d["jet_bbl"] - d["brent"]; d["brent_wti"] = d["brent"] - d["wti"]
d["brent_inr_bbl"] = d["brent"] * d["usdinr"].ffill()

def kpi(s, label, unit, dp=2, src="FRED"):
    s = s.dropna(); last = s.index[-1]; v = s.iloc[-1]
    def chg(days):
        p = s[s.index <= last - pd.Timedelta(days=days)]
        return None if p.empty else round(v - p.iloc[-1], dp)
    y = s[s.index > last - pd.Timedelta(days=365)]
    return dict(label=label, unit=unit, v=round(v, dp), date=str(last.date()), d1=chg(1), p1=round(v - s.iloc[-2], dp), w1=chg(7), y1=chg(365),
                hi=round(y.max(), dp), lo=round(y.min(), dp), pct=int(round((s < v).mean()*100)), since=s.index[0].year, src=src)

K = [kpi(d.brent,"Brent (spot)","$/bbl"), kpi(d.wti,"WTI (spot)","$/bbl"), kpi(d.brent_wti,"Brent–WTI spread","$/bbl"),
     kpi(d.diesel_crack,"Diesel crack (NYH ULSD − Brent)","$/bbl"), kpi(d.gasoline_crack,"Gasoline crack (NYH − Brent)","$/bbl"),
     kpi(d.jet_crack,"Jet crack (USGC − Brent)","$/bbl"), kpi(d.henry_hub,"Henry Hub gas","$/MMBtu"),
     kpi(m.lng_japan,"LNG Japan (monthly avg)","$/MMBtu",2,"World Bank via FRED"), kpi(m.gas_eu,"EU gas (monthly avg)","$/MMBtu",2,"World Bank via FRED"),
     kpi(m.coal_aus,"Coal, Australia (monthly)","$/t",1,"World Bank via FRED"), kpi(d.usdinr,"USD/INR","₹",2), kpi(d.brent_inr_bbl,"Brent in rupees","₹/bbl",0)]

w = d["2024-01-01":]
def ser(df, cols): return {"dates":[x.strftime("%Y-%m-%d") for x in df.index], **{c:[None if pd.isna(v) else round(float(v),2) for v in df[c]] for c in cols}}
crude = ser(w[["brent","wti"]].dropna(how="all"), ["brent","wti"])
cracks = ser(w[["diesel_crack","gasoline_crack","jet_crack"]].dropna(how="all"), ["diesel_crack","gasoline_crack","jet_crack"])
gas = ser(m["2022-01-01":][["lng_japan","gas_eu"]], ["lng_japan","gas_eu"])
hh = d["henry_hub"].dropna().resample("MS").mean()["2022-01-01":]
gas["henry_hub"] = [round(float(hh.get(pd.Timestamp(x), float("nan"))),2) if pd.Timestamp(x) in hh.index else None for x in gas["dates"]]
bo = list(csv.DictReader(open(R/"data/base_oil_public.csv")))
data = dict(kpis=K, crude=crude, cracks=cracks, gas=gas, baseoil=bo,
            news=json.load(open(R/"data/news.json")), hl=json.load(open(R/"config/highlights.json")),
            glossary=json.load(open(R/"data/glossary.json")),
            jobs=[] if PUBLIC else (json.load(open(R/"config/jobs.json")) if (R/"config/jobs.json").exists() else []))
if PUBLIC: data["hl"] = {**data["hl"], "name": ["Energy Warrior","Barrel Boss","Crack Spread Captain","Base Oil Baron","Lube Legend","Hydrocarbon Hero","OPEC Oracle","Viscosity Virtuoso"]}
html = open(R/"tools/templates/dashboard.html").read().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
out = R/"docs/index.html" if PUBLIC else R/"dashboard.html"
out.parent.mkdir(exist_ok=True); open(out,"w").write(html)
print(json.dumps(K, indent=0, ensure_ascii=False))
