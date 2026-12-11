"""Read a state-wise vehicle registration table copied from the Vahan dashboard (or any CSV/TSV with states as rows).

Tolerant by design: tab-, comma- or multi-space-separated; header row anywhere in the first lines; Vahan's RTO counts
in brackets after state names ("UTTAR PRADESH(77)") are ignored; thousands separators are fine. Columns are mapped to
lubricant pools by keywords in config/states.json; unmapped columns are reported, never guessed.
"""
import re, json, pathlib
R = pathlib.Path(__file__).resolve().parent.parent
CFG = json.load(open(R/"config/states.json"))
ALIAS = {}
for s in CFG["states"]:
    for a in s["alias"] + [s["name"].upper()]:
        ALIAS[re.sub(r"[^A-Z]", "", a.upper())] = s["id"]

def norm_state(x):
    x = re.sub(r"\(.*?\)", "", x).upper()
    return ALIAS.get(re.sub(r"[^A-Z]", "", x))

def pool_of(h):
    h = h.upper()
    if re.search(r"\bTOTAL\b", h): return "TOTAL"
    for k, p in CFG["pools"].items():  # order matters: 2W before 3W keys can't collide; PV before CV
        if any(key in h for key in p["keys"]): return k
    return None

def split(line):
    if "\t" in line: return [c.strip() for c in line.split("\t")]
    if line.count(",") >= 2 and not re.search(r"\d,\d{3}", line): return [c.strip() for c in line.split(",")]
    return [c.strip() for c in re.split(r"\s{2,}", line.strip())]

def num(c):
    c = c.replace(",", "").strip()
    return float(c) if re.fullmatch(r"-?\d+(\.\d+)?", c) else None

def parse(text):
    """Returns (data {state_id: {pool: units}}, report lines, errors)."""
    lines = [l for l in text.replace("```text", "").replace("```", "").splitlines() if l.strip()]
    rows = [split(l) for l in lines]
    # header = first row with at least two cells that map to pools
    hi = next((i for i, r in enumerate(rows[:15]) if sum(1 for c in r if pool_of(c)) >= 2), None)
    if hi is None: return {}, [], ["could not find a header row with vehicle categories (e.g. TWO WHEELER, LIGHT MOTOR VEHICLE, GOODS, TRACTOR)"]
    head = rows[hi]; cols = {}; unmapped = []
    for j, h in enumerate(head):
        p = pool_of(h)
        if p: cols[j] = p
        elif h and not re.search(r"S\.?\s*NO|STATE|^#$", h.upper()): unmapped.append(h)
    data, unknown, rep = {}, [], []
    for r in rows[hi + 1:]:
        name = next((c for c in r if c and num(c) is None), None)
        if not name or re.search(r"\bTOTAL\b", name.upper()): continue
        sid = norm_state(name)
        if not sid: unknown.append(name); continue
        # Data cells may be offset if the pasted row has a serial number; align from the right with the header
        vals = r[-len(head):] if len(r) >= len(head) else r + [""] * (len(head) - len(r))
        d = data.setdefault(sid, {})
        for j, p in cols.items():
            v = num(vals[j]) if j < len(vals) else None
            if v is not None and p != "TOTAL": d[p] = d.get(p, 0) + int(v)
    errs = []
    if len(data) < 25: errs.append(f"only {len(data)} states recognised (need 25+); unrecognised names: {', '.join(unknown[:8]) or 'none'}")
    mapped = {}
    for j, p in cols.items(): mapped.setdefault(p, []).append(head[j])
    rep.append("Column mapping: " + "; ".join(f"{CFG['pools'][p]['label'] if p in CFG['pools'] else 'Total'} ← {', '.join(h)}" for p, h in mapped.items()))
    if unmapped: rep.append("Ignored columns: " + ", ".join(unmapped))
    if unknown: rep.append("Ignored rows: " + ", ".join(unknown[:12]))
    return data, rep, errs
