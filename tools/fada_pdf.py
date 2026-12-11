"""Read FADA's monthly press-release PDF (fada.in) into structured numbers.

Extracts: the 'All India Vehicle Retail Data for <Mon'yy>' table (month, previous month, same month last year, MoM %,
YoY % for 2W, 3W, PV, TRAC, Wheeled-CE, CV, LCV, MCV, HCV, Total), the FY year-to-date table, and EV share by segment
from the fuel-wise table. Usage: python tools/fada_pdf.py file.pdf  (prints JSON)
"""
import re, sys, json, datetime as dt, logging
logging.getLogger("pypdf").setLevel(logging.ERROR)
from pypdf import PdfReader
CATS = {"2W": "2W", "3W": "3W", "PV": "PV", "TRAC": "TR", "Wheeled - CE": "CE", "Wheeled-CE": "CE", "Wheeled CE": "CE", "CE": "CE", "CV": "CV", "LCV": "LCV", "MCV": "MCV", "HCV": "HCV", "Total": "TOTAL"}
NUM = r"(-?[\d,]+)"; PCT = r"(-?[\d.]+)%"

def n(x): return int(x.replace(",", ""))

def text_of(path):
    r = PdfReader(path)
    return "\n".join((p.extract_text() or "") for p in r.pages)

def parse(path):
    t = text_of(path); out = {"month": None, "rows": {}, "ytd": None, "ev": {}}
    m = re.search(r"All India Vehicle Retail Data for (\w{3})[’']\s?(\d{2})\s*\n\s*CATEGORY", t)
    if not m: raise ValueError("monthly table not found")
    out["month"] = dt.datetime.strptime(f"{m.group(1)} 20{m.group(2)}", "%b %Y").strftime("%b %Y")
    block = t[m.end(): m.end() + 2500]
    for line in block.splitlines():
        line = line.strip()
        for label, key in CATS.items():
            mm = re.match(rf"^{re.escape(label)}\s+{NUM}\s+{NUM}\s+{NUM}\s+{PCT}\s+{PCT}", line)
            if mm and key not in out["rows"]:
                a, b, c, mom, yoy = mm.groups()
                out["rows"][key] = dict(units=n(a), prev=n(b), ly=n(c), mom=float(mom), yoy=float(yoy))
        if line.startswith("Total") and "TOTAL" in out["rows"]: break
    y = re.search(r"All India Vehicle Retail Data for FY[’'](\d{2}) YTD \((\w{3})[’'](\d{2}) to (\w{3})[’'](\d{2})\)", t)
    if y:
        yb = t[y.end(): y.end() + 1200]; rows = {}
        for line in yb.splitlines():
            for label, key in CATS.items():
                mm = re.match(rf"^\s*{re.escape(label)}\s+{NUM}\s+{NUM}\s+{PCT}", line)
                if mm and key not in rows:
                    rows[key] = dict(ytd=n(mm.group(1)), ytd_ly=n(mm.group(2)), g=float(mm.group(3)))
            if re.match(r"^\s*Total", line) and "TOTAL" in rows: break
        out["ytd"] = dict(fy=f"FY{y.group(1)}", frm=f"{y.group(2)} 20{y.group(3)}", to=f"{y.group(4)} 20{y.group(5)}", rows=rows)
    # EV share (month, previous month, last year) from the fuel-wise tables
    def ev_after(marker, right=False):
        mk = re.search(marker + r"\s+\w{3}'\d{2}\s+\w{3}'\d{2}", t)  # the table header, not the commentary
        if not mk: return None
        i = mk.start()
        for line in t[i:i + 900].splitlines()[1:12]:
            if right:
                mm = re.search(r"\s{2,}EV\s+" + PCT + r"\s+" + PCT + r"\s+" + PCT, line)
            else:
                mm = re.match(r"^\s*EV\s+" + PCT + r"\s+" + PCT + r"\s+" + PCT, line)
            if mm: return [float(x) for x in mm.groups()]
        return None
    for key, marker, right in (("2W", "Two-Wheeler", False), ("3W", "Two-Wheeler", True), ("CV", r"Commercial\s*\n?\s*Vehicle", False), ("PV", "Passenger Vehicle", False)):
        v = ev_after(marker, right)
        lim = {"2W": 30, "3W": 90, "CV": 20, "PV": 30}[key]  # drop values from a mis-read neighbouring column
        if v and all(0 <= x <= lim for x in v) and (key != "3W" or v[0] >= 30): out["ev"][key] = dict(now=v[0], prev=v[1], ly=v[2])
    return out

if __name__ == "__main__":
    print(json.dumps(parse(sys.argv[1]), indent=1))
