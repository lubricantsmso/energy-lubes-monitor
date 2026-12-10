"""Fetch latest headlines per section from Google News RSS into data/live_news.json (run daily)."""
import json, ssl, urllib.request, urllib.parse, pathlib, email.utils, certifi, xml.etree.ElementTree as ET
CTX = ssl.create_default_context(cafile=certifi.where())
R = pathlib.Path(__file__).resolve().parent.parent
Q = {"Crude & OPEC":'crude oil OR Brent OR OPEC', "Gas & LNG":'LNG OR "natural gas" prices',
     "Refining & products":'refinery OR "refining margins" OR diesel', "Upstream & exploration":'oil discovery OR exploration OR upstream FID',
     "India energy":'ONGC OR IOCL OR BPCL OR HPCL OR "petroleum ministry"', "Power & renewables":'India solar OR renewable OR power demand',
     "Base oils & lubricants":'"base oil" OR lubricants',
     "Lube market":'Castrol OR "Gulf Oil" OR Motul OR "Shell Helix" OR "Mobil 1" OR Veedol OR SERVO lubricant OR "engine oil" India'}
out = {}
for k, q in Q.items():
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q + " when:3d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (energy-briefer)"})
    try:
        root = ET.fromstring(urllib.request.urlopen(req, timeout=30, context=CTX).read())
    except Exception as e:
        print("skip", k, e); continue
    items = []
    for it in root.iter("item"):
        t = it.findtext("title") or ""; src = it.findtext("source") or ""
        if src and t.endswith(" - " + src): t = t[: -len(src) - 3]
        d = it.findtext("pubDate"); d = email.utils.parsedate_to_datetime(d).strftime("%Y-%m-%d") if d else ""
        items.append({"t": t, "s": src, "d": d, "u": it.findtext("link")})
        if len(items) >= 12: break
    out[k] = items
prev = json.load(open(R/"data/live_news.json")) if (R/"data/live_news.json").exists() else {}
for k in Q: out.setdefault(k, prev.get(k, []))
json.dump(out, open(R/"data/live_news.json", "w"), ensure_ascii=False, indent=1)
print({k: len(v) for k, v in out.items()})
