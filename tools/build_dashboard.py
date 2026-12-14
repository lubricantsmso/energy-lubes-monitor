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

# ---------- cost & margin index ----------
CM = json.load(open(R/"config/cost_model.json")); DENS = CM["density_kg_per_l"]
fx = d["usdinr"].dropna()
def fx_at(day): 
    s_ = fx[fx.index <= pd.Timestamp(day)]; return float(s_.iloc[-1]) if len(s_) else float(fx.iloc[0])
piv = bdf.pivot_table(index="date", columns="grade", values="mid").sort_index().ffill()
cdates = [x for x in piv.index if all(g in piv.columns and not pd.isna(piv.loc[x, g]) for t in CM["tiers"] for g in t["blend"])]
def tier_cost(t, day):
    """₹ per litre of finished oil: base oil + additives (USD-priced) + packaging (₹, constant)."""
    r, f_ = piv.loc[day], fx_at(day)
    bo_usd = sum(sh * r[g] / 1000 for g, sh in t["blend"].items()) * DENS          # $/L from base oil
    add_usd = t["additive_share"] * t["additive_usd_kg"] * DENS                     # $/L from additives
    return dict(bo=bo_usd * f_, add=add_usd * f_, pack=t["pack_inr_l"], fx=f_, bo_usd=bo_usd, add_usd=add_usd)
def back_date(days):
    last = cdates[-1]; c_ = [x for x in cdates if x <= last - pd.Timedelta(days=days)]
    return c_[-1] if c_ else cdates[0]
# Peer gross margin (latest quarter, simple average of the four listed companies) for "price rise needed"
MG = json.load(open(R/"data/margins.json"))["data"] if (R/"data/margins.json").exists() else {}
gm_last = {co: (max(v), v[max(v)]) for co, v in MG.items() if v}
_g = sorted(x[1] for x in gm_last.values()); gm_avg = (_g[(len(_g)-1)//2] + _g[len(_g)//2]) / 2 if _g else 40.0  # median of the listed peers
cost_tiers, cost_series = [], {"dates": [str(x.date()) for x in cdates]}
for t in CM["tiers"]:
    now, d4, d13 = tier_cost(t, cdates[-1]), tier_cost(t, back_date(28)), tier_cost(t, back_date(84))
    tot = lambda c: c["bo"] + c["add"] + c["pack"]
    base = tot(tier_cost(t, cdates[0]))
    cost_series[t["name"]] = [round(tot(tier_cost(t, x)) / base * 100, 1) for x in cdates]
    ch13 = tot(now) / tot(d13) - 1
    # Split the 3-month change: base oil price effect at old FX, then currency effect
    price_eff = (now["bo_usd"] - d13["bo_usd"]) * d13["fx"]
    fx_eff = (now["bo_usd"] + now["add_usd"]) * (now["fx"] - d13["fx"])
    # Raw materials ≈ (1 − gross margin) of sales: a ch13 rise in RM needs ≈ (1−GM)·ch13 price rise to hold GM %
    need = (1 - gm_avg / 100) * ch13 * 100
    cost_tiers.append(dict(name=t["name"], example=t["example"], inr_l=round(tot(now), 1), bo_l=round(now["bo"], 1), add_l=round(now["add"], 1), pack_l=t["pack_inr_l"],
                           c4=round((tot(now) / tot(d4) - 1) * 100, 1), c13=round(ch13 * 100, 1), price_eff=round(price_eff, 1), fx_eff=round(fx_eff, 1),
                           need=round(need, 1), blend=t["blend"], add_share=t["additive_share"]))
margin = dict(avg=round(gm_avg, 1), basis="median", quarters=sorted({q for v in MG.values() for q in v}), by={co: MG[co] for co in MG},
              last={co: dict(q=q, gm=g, py=MG[co].get(str((pd.Timestamp(q) - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)).date()))) for co, (q, g) in gm_last.items()})
CI = dict(tiers=cost_tiers, series=cost_series, margin=margin, asof=str(cdates[-1].date()), since=str(back_date(84).date()), fx=round(fx_at(cdates[-1]), 2))
mi, fs = cost_tiers[0], cost_tiers[-1]
fxm = (CI["fx"] / fx_at(back_date(84)) - 1) * 100
def need_txt(x): return f"about {abs(x):.1f}% of price {'increase' if x > 0 else 'headroom'}"
impl.insert(1, f"Raw-material cost per litre is {'rising' if mi['c13'] > 0 else 'easing'}: {pp(mi['c13'])} for mineral and {pp(fs['c13'])} for full-synthetic grades over three months"
               + (f", helped by a {abs(fxm):.1f}% stronger rupee" if fxm < -1 else f", hurt by a {fxm:.1f}% weaker rupee" if fxm > 1 else "") + ". "
               f"With raw materials at about {100 - gm_avg:.0f}% of a typical peer's sales, that means {need_txt(mi['need'])} on mineral and {need_txt(fs['need'])} on synthetics to hold gross margin, before schemes and discounts.")

# ---------- state demand map (Vahan, pasted monthly via the form) ----------
def _state_map():
    sc = json.load(open(R/"config/states.json")); sd = None
    if (R/"data/states.json").exists():
        st_all = json.load(open(R/"data/states.json")); mon = st_all["month"]; cur = st_all["history"].get(mon, {})
        pym = dt.datetime.strptime(mon, "%b %Y").replace(year=int(mon[-4:]) - 1).strftime("%b %Y"); py = st_all["history"].get(pym)
        pools = {}
        for pk in sc["pools"]:
            tot = sum(x.get(pk, 0) for x in cur.values()); tpy = sum(x.get(pk, 0) for x in py.values()) if py else 0
            st = {}
            for sid, x in cur.items():
                u = x.get(pk, 0); pu = (py or {}).get(sid, {}).get(pk)
                st[sid] = dict(u=u, sh=round(u / tot * 100, 2) if tot else 0, g=round((u / pu - 1) * 100, 1) if pu else None)
            pools[pk] = dict(total=tot, g=round((tot / tpy - 1) * 100, 1) if tpy else None, states=st)
        sd = dict(month=mon, py=pym if py else None, src=st_all.get("src"), updated=st_all.get("updated"), basis=st_all.get("basis"), pools=pools)
    return dict(layout=[{f_: s_[f_] for f_ in ("id", "name", "c", "r")} for s_ in sc["states"]],
                pools={pk: {f_: v_[f_] for f_ in ("label", "lube")} for pk, v_ in sc["pools"].items()}, data=sd)
STATES = _state_map()

# ---------- FADA trends: month, last year, YTD ----------
def _fada_trends():
    fp = R/"data/fada_history.json"
    if not fp.exists(): return None
    FH = json.load(open(fp)); M = FH["months"]; keys = sorted(M)
    last = keys[-1]; ly_ = lambda k: f"{int(k[:4]) - 1}{k[4:]}"
    SEGS = [("2W", "Two-wheelers"), ("PV", "Passenger vehicles"), ("CV", "Commercial vehicles"), ("LCV", "  Light CV"), ("MCV", "  Medium CV"), ("HCV", "  Heavy CV"),
            ("3W", "Three-wheelers"), ("TR", "Tractors"), ("CE", "Construction equipment"), ("TOTAL", "Total")]
    yr = last[:4]; cy = [k for k in keys if k.startswith(yr)]
    fy_rows = FH.get("fy_ytd", {}).get("rows", {})
    rows = []
    for sk, lab in SEGS:
        cur = M[last]["seg"].get(sk)
        if not cur: continue
        cy_u = [M[k]["seg"].get(sk, {}).get("units") for k in cy]; cy_l = [M[k]["seg"].get(sk, {}).get("ly") for k in cy]
        cy_ok = all(v is not None for v in cy_u + cy_l)
        trend = [M[k]["seg"].get(sk, {}).get("units") for k in keys[-12:]]
        rows.append(dict(k=sk, label=lab, units=cur["units"], ly=cur.get("ly"), yoy=cur.get("yoy"), mom=cur.get("mom"),
                         fy=fy_rows.get(sk, {}).get("ytd"), fy_ly=fy_rows.get(sk, {}).get("ytd_ly"), fy_g=fy_rows.get(sk, {}).get("g"),
                         cy=sum(cy_u) if cy_ok else None, cy_ly=sum(cy_l) if cy_ok else None,
                         cy_g=round((sum(cy_u) / sum(cy_l) - 1) * 100, 2) if cy_ok and sum(cy_l) else None, trend=trend))
    series = {"months": keys[-12:], "seg": {sk: {"units": [M[k]["seg"].get(sk, {}).get("units") for k in keys[-12:]],
                                                 "ly": [M[k]["seg"].get(sk, {}).get("ly") for k in keys[-12:]]} for sk, _ in SEGS},
              "ev": {sk: [M[k].get("ev", {}).get(sk, {}).get("now") for k in keys[-12:]] for sk in ("2W", "3W", "PV", "CV")},
              "derived": [k for k in keys[-12:] if M[k].get("note")]}
    fy = FH.get("fy_ytd", {})
    return dict(month=dt.datetime.strptime(last, "%Y-%m").strftime("%b %Y"), cy_label=f"Jan–{dt.datetime.strptime(last, '%Y-%m'):%b %Y}",
                fy_label=f"{fy.get('frm', '')[:3]}–{fy.get('to', '')} ({fy.get('fy', '')})" if fy else None, rows=rows, series=series,
                src=M[last].get("src"), fy_src=fy.get("src"))
FT = _fada_trends()

# ---------- Optional private add-ons (gitignored tools/private/; personal dashboard only, never in docs/) ----------
PRIV = None
if not PUBLIC and (R/"tools/private/hook.py").exists():
    sys.path.insert(0, str(R/"tools/private")); import hook as _priv_hook
    PRIV = _priv_hook.load()

hl = json.load(open(R/"config/highlights.json")) if (R/"config/highlights.json").exists() and not PUBLIC else {}
TITLES = ["Energy Warrior","Barrel Boss","Crack Spread Captain","Base Oil Baron","Lube Legend","Hydrocarbon Hero","OPEC Oracle","Viscosity Virtuoso"]
data = dict(kpis=K, crude=crude, cracks=cracks, gas=gas, baseoil=bo, public=PUBLIC,
            built=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            news=json.load(open(R/"data/news.json")), lube=LUBE, demand=DEM, cost=cost, bo_series=bo_series, bo_note=BON, insights=insights, impl=impl, ci=CI, states=STATES, fada=FT, openings=json.load(open(R/"data/jobs_public.json")) if (R/"data/jobs_public.json").exists() else None, private=None if PUBLIC or not PRIV else PRIV["data"], inr=INR, peer=dict(g=peer_g, pg=peer_pg),
            prices=LP, live=json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}, glossary=json.load(open(R/"data/glossary.json")),
            name=hl.get("name", TITLES), tldr=hl.get("tldr") or auto_tldr(),
            watch=json.load(open(R/"data/watch.json")),
            jobs=[] if PUBLIC else (json.load(open(R/"config/jobs.json")) if (R/"config/jobs.json").exists() else []))
if PUBLIC and data.get("private"): raise SystemExit("refusing to put private data on the public page")
html = open(R/"tools/templates/dashboard.html").read().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
if PRIV and not PUBLIC: html = html.replace("</body>", PRIV["html"] + "</body>")
out = R/"docs/index.html" if PUBLIC else R/"dashboard.html"
out.parent.mkdir(exist_ok=True); out.write_text(html)
print("wrote", out.relative_to(R)); print("\n".join(data["tldr"]))
