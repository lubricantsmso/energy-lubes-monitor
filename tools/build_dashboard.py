"""Build the Energy Sector Briefer page from public data.
  .venv/bin/python tools/fetch_public_data.py
  .venv/bin/python tools/build_dashboard.py            -> dashboard.html (personal: name, jobs, your TL;DR)
  .venv/bin/python tools/build_dashboard.py --public   -> docs/index.html (shareable: no personal data, auto TL;DR)"""
import json, csv, sys, pathlib, datetime as dt, pandas as pd
R = pathlib.Path(__file__).resolve().parent.parent
PUBLIC = "--public" in sys.argv
d = pd.read_csv(R/"data/market.csv", parse_dates=["date"]).set_index("date").sort_index()
m = pd.read_csv(R/"data/monthly.csv", parse_dates=["date"]).set_index("date").sort_index()
d["diesel_crack"] = d["ulsd_nyh"]*42 - d["brent"]; d["gasoline_crack"] = d["gasoline_nyh"]*42 - d["brent"]
d["jet_crack"] = d["jet_gulf"]*42 - d["brent"]; d["brent_wti"] = d["brent"] - d["wti"]
d["brent_inr_bbl"] = d["brent"] * d["usdinr"].ffill()

def kpi(key, s, label, unit, dp=2, src="FRED", monthly=False):
    s = s.dropna(); last = s.index[-1]; v = float(s.iloc[-1])
    def back(days):
        p = s[s.index <= last - pd.Timedelta(days=days)]
        return None if p.empty else round(v - float(p.iloc[-1]), dp)
    y = s[s.index > last - pd.Timedelta(days=365)]
    spark = s.iloc[-(24 if monthly else 130):]
    return dict(key=key, label=label, unit=unit, dp=dp, v=round(v, dp), date=str(last.date()), monthly=monthly,
                chg=round(v - float(s.iloc[-2]), dp) if monthly else back(7), y1=back(365),
                hi=round(float(y.max()), dp), lo=round(float(y.min()), dp),
                pct=int(round((s < v).mean()*100)), src=src, spark=[round(float(x), dp) for x in spark])

K = [kpi("brent", d.brent,"Brent","$/bbl"), kpi("wti", d.wti,"WTI","$/bbl"), kpi("spread", d.brent_wti,"Brent–WTI spread","$/bbl"),
     kpi("diesel", d.diesel_crack,"Diesel crack","$/bbl"), kpi("gasoline", d.gasoline_crack,"Gasoline crack","$/bbl"),
     kpi("jet", d.jet_crack,"Jet crack","$/bbl"), kpi("hh", d.henry_hub,"Henry Hub","$/MMBtu"),
     kpi("lng", m.lng_japan,"LNG Japan","$/MMBtu",2,"World Bank via FRED",True), kpi("eu", m.gas_eu,"EU gas","$/MMBtu",2,"World Bank via FRED",True),
     kpi("coal", m.coal_aus,"Coal, Australia","$/t",1,"World Bank via FRED",True), kpi("inr", d.usdinr,"USD/INR","₹",2), kpi("brentinr", d.brent_inr_bbl,"Brent in rupees","₹/bbl",0)]
k = {x["key"]: x for x in K}

w = d["2024-01-01":]
def ser(df, cols): return {"dates":[x.strftime("%Y-%m-%d") for x in df.index], **{c:[None if pd.isna(v) else round(float(v),2) for v in df[c]] for c in cols}}
crude = ser(w[["brent","wti"]].dropna(how="all"), ["brent","wti"])
cracks = ser(w[["diesel_crack","gasoline_crack","jet_crack"]].dropna(how="all"), ["diesel_crack","gasoline_crack","jet_crack"])
gas = ser(m["2022-01-01":][["lng_japan","gas_eu"]], ["lng_japan","gas_eu"])
hh = d["henry_hub"].dropna().resample("MS").mean()
gas["henry_hub"] = [round(float(hh[pd.Timestamp(x)]),2) if pd.Timestamp(x) in hh.index else None for x in gas["dates"]]
bo = list(csv.DictReader(open(R/"data/base_oil_public.csv")))

def word(p): return "unusually high" if p >= 90 else "high" if p >= 70 else "unusually low" if p <= 10 else "low" if p <= 30 else "around normal"
def sgn(x, dp=1): return f"{x:+,.{dp}f}"
def usd(x, dp=2): return f"−${abs(x):,.{dp}f}" if x < 0 else f"${x:,.{dp}f}"
LP = json.load(open(R/"data/live_prices.json")) if (R/"data/live_prices.json").exists() else []
def fut_note():
    f = {x["sym"]: x for x in LP}
    if "BZ=F" not in f: return ""
    bz = f["BZ=F"]; d = dt.date.fromisoformat(bz["date"]).strftime("%d %b")
    return f" Latest Brent futures {usd(bz['v'])} ({sgn(bz['pct'],1)}% on the day, {d})."
def auto_tldr():
    b, sp, di, ga, lng, eu, hhk, inr, bi = (k[x] for x in ["brent","spread","diesel","gasoline","lng","eu","hh","inr","brentinr"])
    g3 = [r for r in bo if r["grade"].startswith("Gr III 4")][-1]; g2 = [r for r in bo if r["grade"] == "Gr II 150N"][-1]
    return [
     f"Crude: Brent spot ${b['v']:,.2f}/bbl (EIA, {dt.date.fromisoformat(b['date']).strftime('%d %b')}; {sgn(b['chg'],2)} w/w, {sgn(b['y1'],2)} YoY), {word(b['pct'])} vs history ({b['pct']}th percentile). Brent–WTI spread {usd(sp['v'])} ({sp['pct']}th percentile)." + fut_note(),
     f"Refining: diesel crack {usd(di['v'])}/bbl ({sgn(di['chg'],2)} w/w, {word(di['pct'])}); gasoline crack {usd(ga['v'])} ({word(ga['pct'])}).",
     f"Gas: LNG Japan ${lng['v']:,.2f} and EU gas ${eu['v']:,.2f}/MMBtu ({lng['date'][:7]} averages) vs Henry Hub ${hhk['v']:,.2f}, a {lng['v']/hhk['v']:.0f}× gap.",
     f"Base oils (latest public, {g3['date']}): Group III 4cSt ${int(g3['low']):,}–{int(g3['high']):,}/t vs Group II 150N ${int(g2['low']):,}–{int(g2['high']):,}/t FOB Asia.",
     f"India: rupee at {inr['v']:,.2f}/$ ({sgn(inr['y1'],2)} YoY), so Brent costs ₹{bi['v']:,.0f}/bbl ({sgn(bi['y1'],0)} YoY)."]

hl = json.load(open(R/"config/highlights.json")) if (R/"config/highlights.json").exists() and not PUBLIC else {}
TITLES = ["Energy Warrior","Barrel Boss","Crack Spread Captain","Base Oil Baron","Lube Legend","Hydrocarbon Hero","OPEC Oracle","Viscosity Virtuoso"]
data = dict(kpis=K, crude=crude, cracks=cracks, gas=gas, baseoil=bo, public=PUBLIC,
            built=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            news=json.load(open(R/"data/news.json")), lube=json.load(open(R/"data/lube_market.json")),
            prices=LP, live=json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}, glossary=json.load(open(R/"data/glossary.json")),
            name=hl.get("name", TITLES), tldr=hl.get("tldr") or auto_tldr(),
            watch=hl.get("watch") or json.load(open(R/"data/watch.json")),
            jobs=[] if PUBLIC else (json.load(open(R/"config/jobs.json")) if (R/"config/jobs.json").exists() else []))
html = open(R/"tools/templates/dashboard.html").read().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
out = R/"docs/index.html" if PUBLIC else R/"dashboard.html"
out.parent.mkdir(exist_ok=True); out.write_text(html)
print("wrote", out.relative_to(R)); print("\n".join(data["tldr"]))
