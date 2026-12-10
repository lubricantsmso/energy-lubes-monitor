"""Price analytics on the ICIS weekly history: trends, percentiles, spreads, import parity, charts.
Usage: .venv/bin/python tools/price_analytics.py inputs/icis_history.xlsx config/landed_cost.yaml reports/
"""
import sys, json, yaml, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt

xlsx, cfg_path, out = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/")
cfg = yaml.safe_load(open(cfg_path))
df = pd.read_excel(xlsx, header=1)
df = df.rename(columns={"SN 150":"SN150","SN 500":"SN500","BS 150":"BS150","H 150":"H150","H500":"H500","H70":"H70",
                        "US $ Exchange rate":"FX"})
df = df[pd.to_datetime(df["Date"], errors="coerce").notna()].copy()
df["Date"] = pd.to_datetime(df["Date"]); df = df.set_index("Date").sort_index()
df["G3_4cSt"] = (df["Lower Limit 4 cSt"] + df["Upper Limit 4 cSt"]) / 2
df["G3_6cSt"] = (df["Lower Limit 6 cSt"] + df["Upper Limit 6 cSt"]) / 2
df["G3_8cSt"] = df["8 cSt Mid"]
grades = ["SN150","SN500","BS150","H70","H150","H500","G3_4cSt","G3_6cSt","G3_8cSt"]
df = df[grades + ["FX"]].apply(pd.to_numeric, errors="coerce").dropna(how="all")
last = df.index.max()

def at(s, d):  # last valid value on/before d
    s = s.dropna(); s = s[s.index <= d]; return s.iloc[-1] if len(s) else None

rows = []
for g in grades:
    s = df[g].dropna()
    if s.empty: continue
    v = s.iloc[-1]; hist = s
    y52 = s[s.index > last - pd.Timedelta(days=365)]
    rows.append(dict(grade=g, last=v,
        wow=v - at(s, last - pd.Timedelta(days=7)),
        mom=v - at(s, last - pd.Timedelta(days=28)),
        ytd=v - at(s, pd.Timestamp(last.year - 1, 12, 31)),
        yoy=v - at(s, last - pd.Timedelta(days=364)) if at(s, last - pd.Timedelta(days=364)) else None,
        hi52=y52.max(), lo52=y52.min(),
        pctile_since=s.index.min().year, pctile=round((hist < v).mean()*100),
        inr_t=round(v * df["FX"].dropna().iloc[-1])))
stats = pd.DataFrame(rows).set_index("grade")

# Spreads
sp = pd.DataFrame(index=df.index)
sp["G3_4cSt_minus_H150"] = df["G3_4cSt"] - df["H150"]
sp["G3_4cSt_minus_SN150"] = df["G3_4cSt"] - df["SN150"]
sp["H150_minus_SN150"]   = df["H150"] - df["SN150"]
sp["BS150_minus_SN500"]  = df["BS150"] - df["SN500"]
spread_rows = {}
for c in sp:
    s = sp[c].dropna()
    if s.empty: continue
    spread_rows[c] = dict(last=s.iloc[-1], baseline_avg=s[:"2026-02-28"].mean(), baseline_from=str(s.index.min().date()),
                          pctile=round((s < s.iloc[-1]).mean()*100))

# Import parity vs India posted
L = cfg["latest"]; fx = df["FX"].dropna().iloc[-1]
bcd = cfg["basic_customs_duty_pct"]/100 * (1 + cfg["social_welfare_surcharge_pct"]/100)
parity = {}
for g, cfr in L["cfr_india_usd_t"].items():
    inr_t = cfr * (1 + cfg["insurance_pct"]/100) * fx * (1 + bcd) + cfg["port_and_handling_inr_per_t"]
    inr_l = inr_t / (1000 / cfg["density_kg_per_l"][g])
    posted = L["india_posted_inr_l"].get(g)
    parity[g] = dict(cfr_usd_t=cfr, landed_inr_l=round(inr_l, 1), posted_inr_l=posted,
                     gap_inr_l=round(posted - inr_l, 1) if posted else None)
gasoil_spread = L["cfr_india_usd_t"]["H150"] - L["gasoil_sg_usd_t"]

json.dump(dict(as_of=str(last.date()), fx=fx, stats=stats.round(1).to_dict("index"),
               spreads={k:{kk:(round(vv,1) if isinstance(vv,float) else vv) for kk,vv in v.items()} for k,v in spread_rows.items()},
               parity=parity, h150_cfr_india_minus_gasoil=gasoil_spread),
          open(f"{out}/price_metrics.json","w"), indent=1, default=float)

# Charts
plt.rcParams.update({"figure.dpi":130,"axes.spines.top":False,"axes.spines.right":False,"font.size":9})
fig, ax = plt.subplots(figsize=(8,3.6))
w = df["2024-01-01":]
for g, lab in [("SN150","Gr I SN150"),("SN500","Gr I SN500"),("H150","Gr II 150N"),("H500","Gr II 500N"),("G3_4cSt","Gr III 4cSt (mid)")]:
    ax.plot(w.index, w[g], label=lab, lw=1.6)
ax.set_ylabel("USD/t FOB Asia"); ax.set_title("Asia base oil prices, weekly (ICIS)", loc="left"); ax.legend(frameon=False, ncol=3, fontsize=8)
fig.tight_layout(); fig.savefig(f"{out}/charts/prices_2024_2026.png")

fig, ax = plt.subplots(figsize=(8,3.2))
s = sp["G3_4cSt_minus_SN150"].dropna()
ax.fill_between(s.index, s, color="#4c78a8", alpha=.35); ax.plot(s.index, s, color="#4c78a8", lw=1)
ax.axhline(spread_rows["G3_4cSt_minus_SN150"]["baseline_avg"], ls="--", color="grey", lw=1)
ax.set_title("Group III 4cSt premium over Group I SN150 (USD/t), 2014-2026; dashed = pre-war average (Dec 2014 to Feb 2026)", loc="left")
fig.tight_layout(); fig.savefig(f"{out}/charts/g3_premium.png")

fig, ax = plt.subplots(figsize=(8,3.2))
gs = list(parity); x = range(len(gs))
ax.bar([i-.2 for i in x], [parity[g]["landed_inr_l"] for g in gs], .4, label="Import parity (landed, pre-GST)")
ax.bar([i+.2 for i in x], [parity[g]["posted_inr_l"] for g in gs], .4, label="India posted ex-works")
ax.set_xticks(list(x), gs); ax.set_ylabel("INR / litre"); ax.legend(frameon=False, fontsize=8)
ax.set_title(f"Import parity vs domestic posted price ({L['date']})", loc="left")
fig.tight_layout(); fig.savefig(f"{out}/charts/import_parity.png")
print(json.dumps(json.load(open(f"{out}/price_metrics.json")), indent=1))
