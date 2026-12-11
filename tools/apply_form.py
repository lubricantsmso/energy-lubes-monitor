"""Apply a submitted GitHub issue form (base-oil or fada) to the data files. Run by .github/workflows/data-entry.yml.

Reads ISSUE_BODY and ISSUE_LABELS from the environment (never from the shell command line), validates every value,
and writes data/form_result.md with what was done or why it was rejected. Exit 1 = rejected, nothing changed.
"""
import os, re, csv, json, sys, pathlib, datetime as dt
R = pathlib.Path(__file__).resolve().parent.parent
body = os.environ.get("ISSUE_BODY", ""); labels = os.environ.get("ISSUE_LABELS", "")
OUT = R/"data/form_result.md"

def done(ok, lines):
    OUT.write_text(("✅ **Applied.** " if ok else "❌ **Not applied.** ") + "\n\n" + "\n".join(f"- {l}" for l in lines) + "\n")
    print(OUT.read_text()); sys.exit(0 if ok else 1)

def fields(md):
    """Issue forms render as '### Label\\n\\nvalue'. Returns {label: value or ''}."""
    out = {}
    for part in re.split(r"^### ", md, flags=re.M)[1:]:
        label, _, val = part.partition("\n")
        val = val.strip()
        out[label.strip()] = "" if val in ("_No response_", "") else val
    return out

def date(s):
    s = s.strip()
    for f in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    raise ValueError(f"can't read the date '{s}' (use YYYY-MM-DD)")

TODAY = dt.date.fromisoformat(os.environ["BRIEF_TODAY"]) if os.environ.get("BRIEF_TODAY") else dt.date.today()

def two(v):
    """'1,500,000, -5.2' -> (1500000.0, -5.2): the LAST comma separates the two values; earlier commas are thousands separators."""
    a, _, b = v.rpartition(",")
    if not a: raise ValueError(v)
    return num(a), num(b)

def num(s):
    return float(s.replace(",", "").replace("%", "").replace("−", "-").strip())

F = fields(body); errs = []
if "base-oil" in labels:
    try: d = date(F.get("Report date", ""))
    except ValueError as e: done(False, [str(e)])
    url = F.get("Report URL", "")
    if not re.match(r"https://(www\.)?lubesngreases\.com/", url): errs.append("Report URL must be a lubesngreases.com link")
    if d > TODAY + dt.timedelta(days=1): errs.append(f"report date {d} is in the future")
    grades = {"Gr I SN150": "Gr I SN150", "Gr II 150N": "Gr II 150N", "Gr II 500N": "Gr II 500N", "Gr III 4cSt": "Gr III 4cSt", "Gr III 6cSt": "Gr III 6cSt"}
    path = R/"data/base_oil_public.csv"; rows = list(csv.DictReader(open(path)))
    if any(r["date"] == str(d) for r in rows): errs.append(f"prices for {d} are already on the page (edit data/base_oil_public.csv to correct them)")
    big_ok = "- [X] I have double-checked" in body or "- [x] I have double-checked" in body
    new = []
    for label, g in grades.items():
        v = F.get(label, "")
        if not v: continue
        m = re.match(r"^\s*\$?([\d,]+)\s*(?:/t)?\s*[-–—to ]+\s*\$?([\d,]+)\s*(?:/t)?\s*$", v)
        if not m: errs.append(f"{g}: write the range as low-high, e.g. 1440-1480 (got '{v}')"); continue
        lo, hi = num(m.group(1)), num(m.group(2))
        if not (300 <= lo < hi <= 8000): errs.append(f"{g}: {lo:.0f}-{hi:.0f} is not a plausible USD/t range"); continue
        prev = sorted((r for r in rows if r["grade"] == g), key=lambda r: r["date"])
        if prev:
            pm = (float(prev[-1]["low"]) + float(prev[-1]["high"])) / 2; mid = (lo + hi) / 2; ch = mid / pm - 1
            if abs(ch) > 0.12 and not big_ok:
                errs.append(f"{g}: midpoint moved {ch:+.0%} since {prev[-1]['date']} ({pm:.0f} → {mid:.0f}). If that is right, tick the double-check box and edit the issue to resubmit.")
        new.append({"date": str(d), "grade": g, "basis": "FOB Asia", "low": f"{lo:.0f}", "high": f"{hi:.0f}", "source": url})
    if not F.get("Gr II 150N") or not F.get("Gr III 4cSt"): errs.append("Gr II 150N and Gr III 4cSt are required")
    if errs: done(False, errs)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "grade", "basis", "low", "high", "source"]); [w.writerow(r) for r in new]
    note = {"date": str(d), "note": F.get("Market driver (one line, your own words)", "").replace("\n", " ").strip(), "src": url}
    if not note["note"]:
        old = json.load(open(R/"data/base_oil_note.json")) if (R/"data/base_oil_note.json").exists() else {}
        note["note"] = "Latest weekly assessment; see the report for drivers."
    json.dump(note, open(R/"data/base_oil_note.json", "w"), ensure_ascii=False, indent=1)
    done(True, [f"Added {len(new)} base oil prices for {d}: " + ", ".join(f"{r['grade']} {r['low']}-{r['high']}" for r in new), f"Source: {url}"])

elif "fada" in labels and F.get("FADA press-release PDF link", "").startswith("http"):
    import ssl, urllib.request, tempfile, certifi
    sys.path.insert(0, str(R/"tools")); import fada_pdf
    url = F["FADA press-release PDF link"].strip()
    if not re.match(r"https://(www\.)?fada\.in/", url): done(False, ["The PDF link must be on fada.in"])
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "energy-briefer/1.0"}), timeout=90,
                                     context=ssl.create_default_context(cafile=certifi.where())).read()
        if not raw.startswith(b"%PDF"): raise ValueError("the link did not return a PDF")
        with tempfile.NamedTemporaryFile(suffix=".pdf") as tf:
            tf.write(raw); tf.flush(); o = fada_pdf.parse(tf.name)
    except Exception as e:
        done(False, [f"Could not read the PDF: {e}"])
    r = o["rows"]; need = ["2W", "3W", "PV", "TR", "CE", "CV", "TOTAL"]
    miss = [k for k in need if k not in r]
    if miss: done(False, [f"PDF read, but these rows were not found: {', '.join(miss)}"])
    ssum = sum(r[k]["units"] for k in need[:-1])
    if abs(ssum - r["TOTAL"]["units"]) > r["TOTAL"]["units"] * 0.01: done(False, [f"segments add up to {ssum:,} but the PDF total is {r['TOTAL']['units']:,}"])
    mk = dt.datetime.strptime(o["month"], "%b %Y").strftime("%Y-%m")
    hp = R/"data/fada_history.json"; FH = json.load(open(hp)) if hp.exists() else {"months": {}}
    if mk in FH["months"] and FH["months"][mk].get("seg", {}).get("TOTAL", {}).get("ly") is not None and FH["months"][mk].get("src") == url:
        done(False, [f"{o['month']} from this PDF is already on the page"])
    FH["months"][mk] = {"seg": {k: {"units": v["units"], "ly": v["ly"], "yoy": v["yoy"], "mom": v["mom"]} for k, v in r.items()}, "src": url, "ev": o["ev"]}
    y, m_ = map(int, mk.split("-")); pk = f"{y - (m_ == 1)}-{(m_ - 2) % 12 + 1:02d}"
    FH["months"].setdefault(pk, {"seg": {}, "src": url})
    for k, v in r.items(): FH["months"][pk]["seg"].setdefault(k, {}).update(units=v["prev"])  # revised previous month
    if o.get("ytd"): FH["fy_ytd"] = dict(o["ytd"], src=url)
    json.dump(FH, open(hp, "w"), ensure_ascii=False, indent=1)
    path = R/"data/demand.json"; D = json.load(open(path)); lube = {x["seg"]: x["lube"] for x in D["rows"]}
    MAP = {"Two-wheeler": "2W", "Passenger vehicle": "PV", "Commercial vehicle": "CV", "Three-wheeler": "3W", "Tractor": "TR", "Construction equipment": "CE"}
    D.update(month=o["month"], released=str(TODAY), src=url, source="FADA vehicle retail data (press release)", total=r["TOTAL"]["units"], total_yoy=r["TOTAL"]["yoy"],
             rows=[{"seg": sname, "units": r[k]["units"], "yoy": r[k]["yoy"], "lube": lube.get(sname, "")} for sname, k in MAP.items()])
    def pair(label):
        v = F.get(label, "")
        try: return two(v)
        except Exception: return None, None
    es, esp = pair("EV share of retail, year to date: this year %, last year %"); ru, ur = pair("Two-wheeler growth: rural %, urban %")
    for k_, v_ in (("ev_pen_ytd", es), ("ev_pen_ytd_py", esp), ("rural_2w_yoy", ru), ("urban_2w_yoy", ur)): D[k_] = v_
    D["ev_units"] = D["ev_yoy"] = None
    D["pv_inventory_days"] = F.get("Passenger vehicle inventory (days)") or None
    D["notes"] = [l.strip("-• ").strip() for l in F.get("Notes (optional, one per line)", "").splitlines() if l.strip()]
    json.dump(D, open(path, "w"), ensure_ascii=False, indent=1)
    done(True, [f"FADA {o['month']} read from the PDF: total {r['TOTAL']['units']:,} ({r['TOTAL']['yoy']:+.2f}% YoY); "
                + ", ".join(f"{k} {r[k]['units']:,} ({r[k]['yoy']:+.1f}%)" for k in need[:-1]),
                (f"FY year-to-date ({o['ytd']['frm']} – {o['ytd']['to']}) updated." if o.get("ytd") else "No FY year-to-date table found in this PDF."),
                "EV share by segment: " + (", ".join(f"{k} {v['now']}%" for k, v in o["ev"].items()) or "not found"), f"Source: {url}"])

elif "fada" in labels:
    path = R/"data/demand.json"; D = json.load(open(path)); lube = {r["seg"]: r["lube"] for r in D["rows"]}
    try:
        month = dt.datetime.strptime(F.get("Month", "").strip(), "%b %Y").strftime("%b %Y")
    except ValueError:
        done(False, [f"Month must look like 'Dec 2026' (got '{F.get('Month','')}')"])
    try: released = date(F.get("Release date", ""))
    except ValueError as e: done(False, [str(e)])
    src = F.get("Source URL", "")
    if not src.startswith("http"): errs.append("Source URL must be a link")
    rows = []
    for line in F.get("Units and YoY % by segment", "").splitlines():
        if ":" not in line: continue
        seg, _, v = line.partition(":"); seg = seg.strip()
        if seg not in lube: errs.append(f"unknown segment '{seg}' (keep the six names as given)"); continue
        try:
            u, y = two(v)
            rows.append({"seg": seg, "units": int(u), "yoy": y, "lube": lube[seg]})
        except Exception: errs.append(f"{seg}: write 'units, YoY%', e.g. 3385408, 28.03 (got '{v.strip()}')")
    if len(rows) != len(lube) and not errs: errs.append(f"need all {len(lube)} segments, got {len(rows)}")
    try: tu, ty = two(F.get("Total: units, YoY%", ""))
    except Exception: errs.append("Total must be 'units, YoY%'"); tu = ty = None
    if rows and tu and abs(sum(r["units"] for r in rows) - tu) > tu * 0.01:
        errs.append(f"segments add up to {sum(r['units'] for r in rows):,}, but total says {int(tu):,}")
    for r in rows:
        if not (-90 < r["yoy"] < 300): errs.append(f"{r['seg']}: YoY {r['yoy']}% looks wrong")
    if dt.datetime.strptime(month, "%b %Y").date() <= dt.datetime.strptime(D["month"], "%b %Y").date():
        errs.append(f"the page already has {D['month']}; this form is for a newer month")
    if errs: done(False, errs)
    def pair(label):
        v = F.get(label, "")
        try: return two(v)
        except Exception: return None, None
    evu, evy = pair("EV retail: units, YoY%"); es, esp = pair("EV share of retail, year to date: this year %, last year %"); ru, ur = pair("Two-wheeler growth: rural %, urban %")
    D.update(month=month, released=str(released), src=src, source="FADA vehicle retail data", rows=rows, total=int(tu), total_yoy=ty,
             notes=[l.strip("-• ").strip() for l in F.get("Notes (optional, one per line)", "").splitlines() if l.strip()])
    for k, v in (("ev_units", evu), ("ev_yoy", evy), ("ev_pen_ytd", es), ("ev_pen_ytd_py", esp), ("rural_2w_yoy", ru), ("urban_2w_yoy", ur)):
        D[k] = None if v is None else (int(v) if k == "ev_units" else v)  # blank clears last month's value
    D["pv_inventory_days"] = F.get("Passenger vehicle inventory (days)") or None
    json.dump(D, open(path, "w"), ensure_ascii=False, indent=1)
    done(True, [f"FADA {month}: total {int(tu):,} ({ty:+.2f}% YoY); two-wheelers " + next(f"{r['units']:,} ({r['yoy']:+.2f}%)" for r in rows if r["seg"] == "Two-wheeler"), f"Source: {src}"])
elif "vahan" in labels:
    sys.path.insert(0, str(R/"tools")); import vahan
    try: month = dt.datetime.strptime(F.get("Month", "").strip(), "%b %Y").strftime("%b %Y")
    except ValueError: done(False, [f"Month must look like 'Nov 2026' (got '{F.get('Month','')}')"])
    cur, rep, e1 = vahan.parse(F.get("This month's table", ""))
    py, rep2, e2 = vahan.parse(F["Same month last year (optional)"]) if F.get("Same month last year (optional)") else ({}, [], [])
    errs += e1 + [f"last-year table: {x}" for x in e2]
    for sid, d in cur.items():
        for p, v in d.items():
            if v < 0: errs.append(f"{sid} {p}: negative units")
    if errs: done(False, errs + rep)
    path = R/"data/states.json"; S = json.load(open(path)) if path.exists() else {"history": {}}
    S["history"][month] = cur
    pym = dt.datetime.strptime(month, "%b %Y").replace(year=int(month[-4:]) - 1).strftime("%b %Y")
    if py: S["history"][pym] = py
    S.update(month=month, src=F.get("Source URL") or "https://vahan.parivahan.gov.in/vahan4dashboard/", updated=str(TODAY))
    json.dump(S, open(path, "w"), ensure_ascii=False, indent=1)
    tot = {p: sum(d.get(p, 0) for d in cur.values()) for p in vahan.CFG["pools"]}
    done(True, [f"Vahan {month}: {len(cur)} states. India totals: " + ", ".join(f"{vahan.CFG['pools'][p]['label']} {v:,}" for p, v in tot.items())]
              + (["Growth view on: last year's table for " + pym + " saved."] if py else (["Growth view on: " + pym + " was already saved."] if pym in S["history"] else ["Tip: paste the same month last year to turn on the growth view."])) + rep)
else:
    done(False, ["This issue has no base-oil, fada or vahan label."])
