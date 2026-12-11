"""Fetch latest headlines from Google News RSS into data/live_news.json (run daily).

General energy sections get one query each. The lube market gets three feeds built from many queries:
  Lube: Companies          one query per brand (top 3 each, last 14 days)
  Lube: Strategy & share   campaigns, launches, pricing, dealers/mechanics, market share, results
  Lube: Trade press        Lubes'n'Greases, Lube Report, F+L, Lube Media, Lubricants World, ET Auto, Autocar Pro, ET EnergyWorld
"""
import json, ssl, re, time, urllib.request, urllib.parse, pathlib, email.utils, certifi, xml.etree.ElementTree as ET
CTX = ssl.create_default_context(cafile=certifi.where())
R = pathlib.Path(__file__).resolve().parent.parent
Q = {"Crude & OPEC": 'crude oil OR Brent OR OPEC', "Gas & LNG": 'LNG OR "natural gas" prices',
     "Refining & products": 'refinery OR "refining margins" OR diesel', "Upstream & exploration": 'oil discovery OR exploration OR upstream FID',
     "India energy": 'ONGC OR IOCL OR BPCL OR HPCL OR "petroleum ministry"', "Power & renewables": 'India solar OR renewable OR power demand',
     "Base oils & lubricants": '"base oil" OR lubricants'}
LUBE = {
 "Lube: Companies": [("Castrol", '"Castrol India" OR "Castrol" engine oil India'), ("Gulf", '"Gulf Oil Lubricants"'), ("Motul", 'Motul India'),
   ("Shell", '"Shell Lubricants" OR "Shell Helix" India'), ("Mobil", 'ExxonMobil lubricants India OR "Mobil 1" India'),
   ("Veedol", '"Tide Water Oil" OR Veedol'), ("Valvoline", '"Valvoline Cummins" OR Valvoline India'), ("Savita", '"Savita Oil"'),
   ("SERVO", 'IndianOil SERVO lubricants OR "SERVO engine oil"'), ("MAK", 'BPCL MAK lubricants OR "Bharat Petroleum" lube'),
   ("HP Lubes", 'HPCL lubricants OR "HP Lubricants"'), ("TotalEnergies", 'TotalEnergies lubricants India OR "Elf" engine oil India'),
   ("Repsol", 'Repsol lubricants India'), ("Liqui Moly", '"Liqui Moly" India lubricants')],
 "Lube: Strategy & share": [("Market share", 'lubricant "market share" India'), ("Results", 'lubricant revenue OR profit quarterly results India'),
   ("Launch", 'engine oil launch India'), ("Pricing", 'lubricant price hike OR price cut India'),
   ("Campaign", 'engine oil campaign OR brand ambassador India'), ("Channel", 'lubricant distributor OR dealer OR mechanic India'),
   ("EV fluids", 'EV fluids OR "e-fluids" lubricant'), ("Industry", 'India lubricants market demand')],
 "Lube: Trade press": [("Lubes'n'Greases", 'site:lubesngreases.com'), ("F+L", 'site:fuelsandlubes.com OR "F+L Daily"'),
   ("Lube Media", 'site:lube-media.com OR "LUBE Magazine"'), ("Lubricants World", 'site:lubricantsworld.com'),
   ("ET Auto", 'site:auto.economictimes.indiatimes.com lubricant OR "engine oil"'), ("ET Energy", 'site:energy.economictimes.indiatimes.com lubricant OR "base oil"'),
   ("Autocar Pro", 'site:autocarpro.in lubricant OR "engine oil"'), ("Motorindia", 'site:motorindiaonline.in lubricant OR "engine oil"')],
}
LUBEWORD = r"lubric|lube|engine oil|motor oil|base oil|grease|gear oil|coolant|fluid|tribolog|oil change|castrol|gulf oil|motul|shell|mobil|veedol|tide water|valvoline|savita|servo|liqui moly|repsol|totalenergies|acea|api s[np]"
BRAND = {"Castrol": "castrol", "Gulf": "gulf oil", "Motul": "motul", "Shell": "shell", "Mobil": "mobil|exxon", "Veedol": "veedol|tide water",
         "Valvoline": "valvoline", "Savita": "savita|sotl", "SERVO": "servo", "MAK": "\\bmak\\b|bpcl|bharat petroleum", "HP Lubes": "hp lub|hpcl",
         "TotalEnergies": "totalenergies|elf", "Repsol": "repsol", "Liqui Moly": "liqui moly"}
TRUSTED = {"Lubes'n'Greases", "F+L", "Lube Media", "Lubricants World"}
def relevant(group, tag, t):
    t = t.lower()
    if "archives" in t or t.startswith(("contact", "membership")) or len(t.split()) < 4: return False
    if re.search(r"price prediction|technical momentum|macd|rated (buy|sell|hold)|upgrades .* to (buy|hold|sell)|stocks? to (buy|watch)|\brta\b", t): return False
    if group == "Lube: Companies": return re.search(BRAND[tag], t) and re.search(LUBEWORD, t)
    if group == "Lube: Trade press" and tag in TRUSTED: return True
    return re.search(LUBEWORD, t)
NOISE = re.compile(r"hockey|tournament|handball|cricket score|\bservo motor|servos?\b(?! lubricant)|camera|phoronix", re.I)

def fetch(q, when, n, keep=lambda t: True):
    time.sleep(1.2)
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": f"{q} when:{when}", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (energy-briefer)"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=30, context=CTX).read())
    items = []
    for it in root.iter("item"):
        t = it.findtext("title") or ""; src = it.findtext("source") or ""
        if src and t.endswith(" - " + src): t = t[: -len(src) - 3]
        if NOISE.search(t) or not keep(t): continue
        d = it.findtext("pubDate"); d = email.utils.parsedate_to_datetime(d).strftime("%Y-%m-%d") if d else ""
        items.append({"t": t, "s": src, "d": d, "u": it.findtext("link")})
        if len(items) >= n: break
    return items

out = {}
for k, q in Q.items():
    try: out[k] = fetch(q, "3d", 12)
    except Exception as e: print("skip", k, e)
for k, qs in LUBE.items():
    seen, items = set(), []
    for tag, q in qs:
        got = []
        for attempt in range(2):
            try: got = fetch(q, "14d" if k != "Lube: Trade press" else "21d", 3 if k == "Lube: Companies" else 4,
                             keep=lambda t, k=k, tag=tag: relevant(k, tag, t)); break
            except Exception as e: print("retry" if attempt == 0 else "skip", k, tag, e); time.sleep(8)
        for x in got:
            key = re.sub(r"\W+", "", x["t"].lower())[:60]
            if key in seen: continue
            seen.add(key); x["g"] = tag; items.append(x)
    if items: out[k] = sorted(items, key=lambda x: x["d"], reverse=True)[:30]
out["Lube market"] = out.get("Lube: Companies", [])[:12]  # back-compat for older pages
prev = json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}
for k in list(Q) + list(LUBE) + ["Lube market"]: out.setdefault(k, prev.get(k, []))
json.dump(out, open(R/"data/live_news.json", "w"), ensure_ascii=False, indent=1)
print({k: len(v) for k, v in out.items()})
