# Energy Sector Briefer: Research & Monitoring Agent

A daily or weekly briefer for the energy value chain (exploration → crude → gas & LNG → refining → base oils & lubricants → power & renewables), with an India lens. **Built on publicly available data only.**

- `AGENT.md`: agent instructions, quality bar and brief template
- `tools/fetch_public_data.py`: pulls Brent, WTI, NYH ULSD and gasoline, USGC jet, Henry Hub, USD/INR, LNG Japan, EU gas and coal from FRED (no API key). EIA spot prices arrive 2–4 days late.
- `tools/fetch_prices.py`: latest closes for Brent/WTI/ULSD/RBOB/Henry Hub futures, USD/INR, NIFTY 50 and Sensex (Yahoo Finance, no key)
- `tools/fetch_news.py`: daily headlines per section from Google News RSS, plus three lube feeds: 14 brands, strategy & market share, and trade press
- `data/base_oil_public.csv`: public base oil assessments, each row with its source URL
- `data/news.json`: curated article list by section
- `tools/build_dashboard.py` + `tools/templates/dashboard.html`: morning dashboard with key numbers (w/w, YoY, percentile since 2014), charts, live TradingView markets, live Google News headlines and curated articles
- `config/watchlist.yaml`: competitors, signals and sources

## Run
```bash
python3 -m venv .venv && .venv/bin/pip install pandas certifi
cp config/highlights.example.json config/highlights.json   # optional: TL;DR, watch list, your name
.venv/bin/python tools/fetch_public_data.py
.venv/bin/python tools/fetch_prices.py
.venv/bin/python tools/fetch_news.py
.venv/bin/python tools/build_dashboard.py && open dashboard.html
```

## Live page and daily refresh
- Shareable page: https://lubricantsmso.github.io/energy-lubes-monitor/ (built from `docs/index.html`)
- `.github/workflows/daily-refresh.yml` runs every day at 06:00 IST: it fetches FRED data, rebuilds the page and pushes. Use **Actions → Daily refresh → Run workflow** to refresh on demand.
- The numbers, charts and auto-written summary refresh daily. Curated articles (`data/news.json`, `data/lube_market.json`) and base oil prices change when the agent or you update them. Live headlines and the ticker update in the visitor's browser.

## Executive edition (what the shareable page shows)
- **Hero:** four headline numbers (Group II and Group III base oil, listed-peer results, vehicle demand).
- **The brief:** implications for a lubricant business. The first four are generated from the data; the last two come from `themes` in `data/lube_market.json`.
- **Costs:** base oil by grade in $/t, ₹/kg and ₹/L, 4-week and 3-month change. Data: `data/base_oil_public.csv` and `data/base_oil_note.json`.
- **Competition:** growth-vs-margin bubble chart, margin shift, scoreboard and a marketing playbook per brand. Data: `data/lube_market.json`.
- **Demand:** FADA retail by vehicle type mapped to lubricant pools. Data: `data/demand.json`, updated monthly after FADA's release.
- **▶ Present:** full-screen slides; ← → to move, Esc to exit. Add `#present` to the link to open straight into slides.

## Automation (runs without Claude)
- **Daily, 06:00 IST (GitHub Actions):** prices, FRED data, headlines, listed-company market caps, the watch list from `config/calendar.json`, the page, then `tools/qa.py`. If QA finds an error, nothing is published and a **qa-failed** issue is opened. On Mondays QA also checks every source link.
- **Company results:** `tools/fetch_results.py` rolls the scoreboard to a new quarter by itself once Yahoo Finance has complete data for Castrol, Gulf, Savita and Veedol. Operating margin = EBITDA ÷ revenue, within about two points of Screener.in. `data/results_history.json` fills quarters Yahoo lacks.
- **Cost & margin index:** cost per litre for three illustrative product tiers (`config/cost_model.json`: blends, additive $/kg, packaging ₹/L; edit to match your formulations) from weekly base oil prices and the daily rupee. It shows the 3-month change split into base oil and rupee effects, and the price move needed to hold gross margin at the listed peers' median gross margin (Yahoo Finance, `data/margins.json`). No selling prices are used.
- **Top stories:** `tools/fetch_news.py` ranks the day's lube headlines with fixed rules: market share, results, pricing, capacity, launches, campaigns and schemes score highest; trusted outlets and recent stories get a boost; same-story duplicates are merged and each brand is capped at two. Each brand card shows its latest India headline.
- **Forms for the two things no free feed provides** (Issues → New issue):
  - *Base oil prices (weekly)*: five ranges from the Monday Lubes'n'Greases Asia report.
  - *Vehicle demand (FADA, monthly)*: just paste the link to FADA's press-release PDF. `tools/fada_pdf.py` reads the month, previous month, same month last year, MoM/YoY, FY year-to-date and EV share; `data/fada_history.json` keeps the series behind the month / last-year / YTD table and the 12-month chart.

  - *State-wise registrations (Vahan, monthly)*: paste Vahan's State × Vehicle Category table; `tools/vahan.py` maps categories to lubricant pools and reports the mapping back. The state demand map (tile map: two-wheelers, cars, CVs, 3W, tractors; units, share, YoY) appears once the first month is in.

  `.github/workflows/data-entry.yml` validates the entry (plausible ranges, moves over 12% need a tick, segments must add up to the total), publishes and closes the issue. If something is wrong it explains why; edit the issue to retry. Only organisation members can submit.
- **Update tracker:** `tools/check_updates.py` keeps one **data-update** issue listing what is due, with links to the forms.
- **Optional weekly Claude task:** does the form work and the news curation for you (AGENT.md → *Weekly maintenance*).
- **Test the rules offline:** `BRIEF_TODAY=2027-01-25 BRIEF_OFFLINE=1 python tools/check_updates.py`.
