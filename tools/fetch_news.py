"""Fetch latest headlines from Google News RSS into data/live_news.json (run daily).

General energy sections get one query each. The lube market gets three feeds built from many queries:
  Lube: Companies          one query per brand (top 3 each, last 14 days)
  Lube: Strategy & share   campaigns, launches, pricing, dealers/mechanics, market share, results
  Lube: Trade press        Lubes'n'Greases, Lube Report, F+L, Lube Media, Lubricants World, Tribology & Lubrication, ET Auto,
                           Autocar Pro, ET EnergyWorld, Motorindia, BusinessLine, Moneycontrol, Business Standard, Mint,
                           and public base-oil headlines from Argus/ICIS (headlines only)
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
   ("Repsol", 'Repsol lubricants India OR "GP Petroleums"'), ("Liqui Moly", '"Liqui Moly" India lubricants'),
   ("Idemitsu", '"Idemitsu Lube India" OR Idemitsu lubricants India'), ("PETRONAS", 'PETRONAS Lubricants India OR "PETRONAS Sprinta"'),
   ("FUCHS", '"FUCHS Lubricants India" OR FUCHS lubricants India'), ("APAR", 'APAR Industries lubricants OR "APAR" specialty oils'),
   ("Chevron", 'Caltex lubricants India OR "Havoline" India OR Chevron lubricants'), ("ADNOC", '"ADNOC Distribution" lubricants OR "ADNOC Voyager"'),
   ("Pennzoil", 'Pennzoil India OR "Quaker State" India OR "Shell Advance"'), ("Eni", '"Eni" lubricants India OR "Eni i-Ride"'),
   ("Lukoil", 'Lukoil lubricants India'), ("Gulf Oil Intl", '"Gulf Oil International" OR "Hinduja" lubricants')],
 "Lube: Strategy & share": [("Market share", 'lubricant "market share" India'), ("Results", 'lubricant revenue OR profit quarterly results India'),
   ("Launch", 'engine oil launch India'), ("Pricing", 'lubricant price hike OR price cut India'),
   ("Campaign", 'engine oil campaign OR brand ambassador India'), ("Channel", 'lubricant distributor OR dealer OR mechanic India'),
   ("EV fluids", 'EV fluids OR "e-fluids" lubricant'), ("Industry", 'India lubricants market demand'),
   ("Deals", 'lubricants acquisition OR "lubricants business" sale OR stake OR merger'), ("Capacity", 'lube blending plant OR "lubricant plant" OR "base oil plant"'),
   ("OEM ties", 'engine oil OEM partnership OR "genuine oil" OR "factory fill"'), ("Base oil", '"base oil" prices OR "Group II" OR "Group III" base oil'),
   ("Standards", 'API SQ OR "ILSAC GF-7" OR BIS lubricant standard OR "BS-VI" engine oil'), ("Data centres", '"immersion cooling" fluid OR "data centre cooling" lubricant'),
   ("Rural & 2W", 'two-wheeler engine oil OR tractor oil OR "rural" lubricant demand India')],
 "Lube: Trade press": [("Lubes'n'Greases", 'site:lubesngreases.com'), ("F+L", 'site:fuelsandlubes.com OR "F+L Daily"'),
   ("Lube Media", 'site:lube-media.com OR "LUBE Magazine"'), ("Lubricants World", 'site:lubricantsworld.com'),
   ("ET Auto", 'site:auto.economictimes.indiatimes.com lubricant OR "engine oil"'), ("ET Energy", 'site:energy.economictimes.indiatimes.com lubricant OR "base oil"'),
   ("Autocar Pro", 'site:autocarpro.in lubricant OR "engine oil"'), ("Motorindia", 'site:motorindiaonline.in lubricant OR "engine oil"'),
   ("Lube Report", '"Lube Report" OR site:lubesngreases.com/lubereport'), ("BusinessLine", 'site:thehindubusinessline.com lubricant OR "engine oil" OR "base oil"'),
   ("Moneycontrol", 'site:moneycontrol.com lubricant OR "engine oil" -"target price"'), ("Business Standard", 'site:business-standard.com lubricant OR "engine oil"'),
   ("Mint", 'site:livemint.com lubricant OR "engine oil"'), ("Tribology & Lube", 'site:tribologyandlubricants.com OR "Tribology & Lubrication Technology"'),
   ("Argus/ICIS public", '(Argus OR ICIS) "base oil" OR lubricants news')],
}
LUBEWORD = r"caltex|havoline|adnoc|pennzoil|immersion cool|blending|lubric|lube|engine oil|motor oil|base oil|grease|gear oil|coolant|fluid|tribolog|oil change|castrol|gulf oil|motul|shell|mobil|veedol|tide water|valvoline|savita|servo|liqui moly|repsol|totalenergies|acea|api s[np]"
BRAND = {"Castrol": "castrol", "Gulf": "gulf oil", "Motul": "motul", "Shell": "shell", "Mobil": "mobil|exxon", "Veedol": "veedol|tide water",
         "Valvoline": "valvoline", "Savita": "savita|sotl", "SERVO": "servo", "MAK": "\\bmak\\b|bpcl|bharat petroleum", "HP Lubes": "hp lub|hpcl",
         "TotalEnergies": "totalenergies|elf", "Repsol": "repsol|gp petroleums", "Liqui Moly": "liqui moly",
         "Idemitsu": "idemitsu", "PETRONAS": "petronas", "FUCHS": "fuchs", "APAR": "apar",
         "Chevron": "chevron|caltex|havoline", "ADNOC": "adnoc", "Pennzoil": "pennzoil|quaker state|shell advance", "Eni": "\\beni\\b",
         "Lukoil": "lukoil", "Gulf Oil Intl": "gulf oil|hinduja"}
TRUSTED = {"Lubes'n'Greases", "F+L", "Lube Media", "Lubricants World", "Lube Report", "Tribology & Lube"}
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
# "Top stories": rank every lube item by how much it matters to a lubricant business (no LLM; transparent rules)
import datetime as dt
W = [(r"market share|top (position|five)|leader", 5), (r"results|revenue|profit|quarter|q[1-4]\b|turnover|margin", 4),
     (r"price (hike|increase|cut)|pricing", 4), (r"plant|capacity|acquisit|stake|open offer|merger|jv|joint venture", 4),
     (r"launch|unveil|introduc|new range|series", 3), (r"campaign|ambassador|sponsor|scheme|loyalty|mechanic|garage|dealer|distributor", 3),
     (r"ev |e-fluid|data cent(re|er) cooling|immersion", 2), (r"base oil", 2), (r"india", 1)]
TRUST = {"Argus Media", "ICIS", "Reuters", "Bloomberg", "Financial Times", "F+L Daily", "Lube Report", "ET Auto", "Autocar Professional", "Lubes'N'Greases", "BusinessLine", "Moneycontrol.com", "Business Standard", "The Economic Times",
         "Mint", "The Hindu", "ET EnergyWorld", "Lube Media", "Manufacturing Today India", "Motorindia", "exchange4media"}
today = dt.date.today(); pool, seen = [], set()
for k in ("Lube: Companies", "Lube: Strategy & share", "Lube: Trade press"):
    for x in out.get(k, []):
        key = re.sub(r"\W+", "", x["t"].lower())[:60]
        if key in seen: continue
        seen.add(key); t = x["t"].lower()
        sc = sum(w for pat, w in W if re.search(pat, t)) + (2 if x["s"] in TRUST else 0)
        try: age = (today - dt.date.fromisoformat(x["d"])).days
        except ValueError: age = 30
        sc += 4 if age <= 2 else 3 if age <= 4 else 1 if age <= 7 else -2 if age <= 10 else -5  # a big story fades after a week
        if re.search(r"stockiq|share price|analyst review|target of rs|trader analysis|buy .* target|stock (pick|tip)|iepf|transfer of shares|board meeting|record date|trading window|postal ballot|analyst meet|investor meet", t) or x["s"] in {"Univest", "TipRanks"}:
            continue  # stock tips and routine exchange filings are not market news
        if re.search(r"awareness|charity|recogni[sz]ed as|most responsible|award|felicitat|csr\b|donat", t): sc -= 4  # PR, not market news
        pool.append(dict(x, score=sc))
STOP = {"the", "a", "an", "in", "of", "for", "to", "and", "its", "with", "on", "at", "india", "india's", "indian", "lubricants", "lubricant", "oil", "oils"}
def toks(t): return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP}
def brand(t):
    t = t.lower(); return next((b for b, rx in BRAND.items() if re.search(rx, t)), None)
top, per = [], {}
for x in sorted(pool, key=lambda x: (x["score"], x["d"]), reverse=True):
    if x["score"] < 3: break  # fewer, stronger stories beat filler
    tk = toks(x["t"]); b = brand(x["t"])
    if any(len(tk & toks(y["t"])) / max(1, len(tk | toks(y["t"]))) >= 0.3 for y in top): continue  # same story, another outlet
    if b and per.get(b, 0) >= 2: continue  # keep the list varied
    top.append(x); per[b] = per.get(b, 0) + 1
    if len(top) == 12: break
out["Lube: Top"] = sorted(top, key=lambda x: x["d"], reverse=True)  # rules pick the 12 stories; the list reads newest first
out["Lube market"] = out.get("Lube: Companies", [])[:12]  # back-compat for older pages
prev = json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}
for k in list(Q) + list(LUBE) + ["Lube market", "Lube: Top"]: out.setdefault(k, prev.get(k, []))
json.dump(out, open(R/"data/live_news.json", "w"), ensure_ascii=False, indent=1)
print({k: len(v) for k, v in out.items()})
