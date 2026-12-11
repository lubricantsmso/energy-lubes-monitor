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
def sgn(x, dp=1): return f"{x:+,.{dp}f}".replace("-", "−")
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

# ---------- lubricant business layer ----------
LUBE = json.load(open(R/"data/lube_market.json")); DEM = json.load(open(R/"data/demand.json")) if (R/"data/demand.json").exists() else None
BON = json.load(open(R/"data/base_oil_note.json")) if (R/"data/base_oil_note.json").exists() else {}
INR = next((x["v"] for x in LP if x["sym"] == "INR=X"), k["inr"]["v"])
bdf = pd.DataFrame(bo); bdf["date"] = pd.to_datetime(bdf["date"]); bdf["mid"] = (bdf.low.astype(float) + bdf.high.astype(float)) / 2
GRADES = ["Gr I SN150", "Gr II 150N", "Gr II 500N", "Gr III 4cSt", "Gr III 6cSt"]
def at(g, days):
    s = bdf[bdf.grade == g].set_index("date").mid.sort_index(); last = s.index[-1]
    p = s[s.index <= last - pd.Timedelta(days=days)]
    return float(s.iloc[-1]), (float(p.iloc[-1]) if len(p) else float(s.iloc[0])), s
cost = []
for g in GRADES:
    if g not in set(bdf.grade): continue
    v, p4, s = at(g, 28); _, p13, _ = at(g, 84); r = bdf[bdf.grade == g].sort_values("date").iloc[-1]
    cost.append(dict(grade=g, low=int(r.low), high=int(r.high), mid=v, rs_kg=round(v*INR/1000, 1), rs_l=round(v*INR/1000*0.86, 1),
                     c4=round((v/p4-1)*100, 1), c13=round((v/p13-1)*100, 1), date=str(r.date.date()), src=r.source))
cg = {c["grade"]: c for c in cost}
bo_series = {"dates": sorted({str(x.date()) for x in bdf.date})}
for g in ["Gr I SN150", "Gr II 150N", "Gr III 4cSt"]:
    s = bdf[bdf.grade == g].set_index("date").mid; bo_series[g] = [float(s[pd.Timestamp(x)]) if pd.Timestamp(x) in s.index else None for x in bo_series["dates"]]
listed = [r for r in LUBE["scoreboard"] if r.get("listed")]
for r in listed: r["g"] = round((r["sales"]/r["sales_py"]-1)*100, 1); r["pg"] = round((r["pat"]/r["pat_py"]-1)*100, 1); r["dopm"] = round(r["opm"]-r["opm_py"], 1)
peer_g = round((sum(r["sales"] for r in listed)/sum(r["sales_py"] for r in listed)-1)*100, 1)
peer_pg = round((sum(r["pat"] for r in listed)/sum(r["pat_py"] for r in listed)-1)*100, 1)
best = max(listed, key=lambda r: r["dopm"]); worst = min(listed, key=lambda r: r["dopm"])
def short(n): return n.split(" (")[0].replace(" Lubricants", "").replace(" Oil Technologies", "").replace(" India", "")
g2, g3 = cg.get("Gr II 150N"), cg.get("Gr III 4cSt")
D2 = {r["seg"]: r for r in DEM["rows"]} if DEM else {}
def pp(x, dp=1): return f"{x:+.{dp}f}%".replace("-", "−")
def pts(x): return f"{x:+.0f} pts".replace("-", "−")
insights = [
  dict(e="Base oil · Group II 150N", big=f"${g2['mid']:,.0f}", u="/t", d=g2["c13"], dl="vs 3 months",
       t=f"≈ ₹{g2['rs_kg']:,.0f}/kg FOB Asia at ₹{INR:.2f}/$. Group I SN150 moved {pp(cg['Gr I SN150']['c13'])} over the same period."),
  dict(e="Base oil · Group III 4cSt", big=f"${g3['mid']:,.0f}", u="/t", d=g3["c13"], dl="vs 3 months",
       t=f"{g3['mid']/g2['mid']:.1f}× the price of Group II. Synthetic grades carry the cost pressure."),
  dict(e="Listed peers · Sep quarter", big=f"{peer_g:+.1f}%", u=" sales", d=peer_pg, dl="net profit YoY",
       t=f"Castrol, Gulf, Savita, Veedol combined. Operating margin: {short(worst['co'])} {pts(worst['dopm'])}, {short(best['co'])} {pts(best['dopm'])}."),
]
if DEM:
    tw = D2["Two-wheeler"]
    ev = f" EVs {DEM['ev_pen_ytd']}% of retail YTD." if DEM.get("ev_pen_ytd") is not None else ""
    insights.append(dict(e=f"Demand · {DEM['month']} retail", big=f"{tw['yoy']:+.0f}%", u=" 2W", d=D2["Passenger vehicle"]["yoy"], dl="passenger vehicles",
       t=f"{tw['units']/1e5:.1f} lakh two-wheelers retailed. Tractors {pp(D2['Tractor']['yoy'],0)}.{ev}"))
impl = []
if g2 and g3:
    g1 = cg.get("Gr I SN150")
    impl.append(f"Base oil costs are moving in different directions. Over three months Group II 150N is {pp(g2['c13'])}, Group I SN150 {pp(g1['c13'])} and Group III 4cSt {pp(g3['c13'])}. "
                + ("Blends that can move from Group I to Group II gain cost room; full synthetics need firm pricing." if g2["c13"] < g1["c13"] else "Watch the spread between grades for pricing room by tier."))
spread = best["dopm"] - worst["dopm"]
impl.append((f"Pass-through is uneven. Listed peers' combined sales were {pp(peer_g)} year on year, but {short(worst['co'])}'s operating margin moved {pts(worst['dopm'])} to {worst['opm']}% "
             f"while {short(best['co'])}'s moved {pts(best['dopm'])}. Expect the squeezed players to lean on price action and channel schemes.") if spread >= 4 else
            (f"Margins moved together. Listed peers' combined sales were {pp(peer_g)} year on year, with operating margins within {spread:.0f} pts of each other's change."))
if DEM:
    y2 = D2["Two-wheeler"]["yoy"]; yt = D2["Tractor"]["yoy"]
    lead = "Two-wheelers are running hot" if y2 > 10 else "Two-wheeler demand is growing" if y2 >= 0 else "Two-wheeler demand is falling"
    rural = f", rural {pp(DEM['rural_2w_yoy'])}" if DEM.get("rural_2w_yoy") is not None else ""
    act = "Prioritise MCO availability and mechanic programmes outside the metros" if y2 >= 0 else "Expect slower MCO offtake; protect share with retail and mechanic schemes"
    impl.append(f"{lead}: {pp(y2)} in {DEM['month']}{rural}. {act}; tractors at {pp(yt)} {'soften' if yt < 0 else 'support'} tractor-oil (TOU/UTTO) demand.")
    if DEM.get("ev_pen_ytd") is not None:
        was = f" (was {DEM['ev_pen_ytd_py']}%)" if DEM.get("ev_pen_ytd_py") is not None else ""
        impl.append(f"EVs are {DEM['ev_pen_ytd']}% of retail so far this year{was}. E-fluids, coolants and greases are the hedge as the engine-oil pool shifts.")
impl += LUBE.get("themes", [])

hl = json.load(open(R/"config/highlights.json")) if (R/"config/highlights.json").exists() and not PUBLIC else {}
TITLES = ["Energy Warrior","Barrel Boss","Crack Spread Captain","Base Oil Baron","Lube Legend","Hydrocarbon Hero","OPEC Oracle","Viscosity Virtuoso"]
data = dict(kpis=K, crude=crude, cracks=cracks, gas=gas, baseoil=bo, public=PUBLIC,
            built=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            news=json.load(open(R/"data/news.json")), lube=LUBE, demand=DEM, cost=cost, bo_series=bo_series, bo_note=BON, insights=insights, impl=impl, inr=INR, peer=dict(g=peer_g, pg=peer_pg),
            prices=LP, live=json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}, glossary=json.load(open(R/"data/glossary.json")),
            name=hl.get("name", TITLES), tldr=hl.get("tldr") or auto_tldr(),
            watch=json.load(open(R/"data/watch.json")),
            jobs=[] if PUBLIC else (json.load(open(R/"config/jobs.json")) if (R/"config/jobs.json").exists() else []))
html = open(R/"tools/templates/dashboard.html").read().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
out = R/"docs/index.html" if PUBLIC else R/"dashboard.html"
out.parent.mkdir(exist_ok=True); out.write_text(html)
print("wrote", out.relative_to(R)); print("\n".join(data["tldr"]))
