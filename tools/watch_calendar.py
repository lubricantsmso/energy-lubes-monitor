"""Build data/watch.json ('Watch this week') from config/calendar.json for the next 7 days (IST). Run daily."""
import json, pathlib, datetime as dt, urllib.parse
R = pathlib.Path(__file__).resolve().parent.parent
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
C = json.load(open(R/"config/calendar.json"))
today = dt.datetime.now(IST).date(); end = today + dt.timedelta(days=6)

def link(e):
    if e.get("u"): return e["u"]
    return "https://news.google.com/search?" + urllib.parse.urlencode({"q": e["q"] + " when:7d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})

def when(e):
    """First date in [today, end] on which the event falls, or None."""
    d = today
    while d <= end:
        r = e["rule"]
        if r == "weekly" and d.weekday() == e["weekday"]: return d, d
        if r == "monthly" and e["days"][0] <= d.day <= e["days"][1]:
            return d, d.replace(day=min(e["days"][1], 28 if d.month == 2 else 30))
        if r == "dated":
            f, t = dt.date.fromisoformat(e["from"]), dt.date.fromisoformat(e["to"])
            if f <= d <= t: return max(f, d), t
        d += dt.timedelta(days=1)
    return None

def fmt(a, b):
    s = a.strftime("%a %d %b").replace(" 0", " ")
    return s if a == b else s + " – " + b.strftime("%d %b").lstrip("0")

items = []
for e in C["events"]:
    w = when(e)
    if w: items.append((w[0], {"t": e["t"], "u": link(e), "s": f"{fmt(*w)} · {e['why']}"}))
items.sort(key=lambda x: x[0])
out = [x[1] for x in items] + [{"t": e["t"], "u": link(e), "s": f"Ongoing · {e['why']}"} for e in C["always"]]
json.dump(out, open(R/"data/watch.json", "w"), ensure_ascii=False, indent=1)
print(f"watch: {len(out)} items for {today}–{end}")
for x in out: print(" -", x["t"], "|", x["s"])
