# Energy Sector Briefer: Research & Monitoring Agent

A daily or weekly briefer for the energy value chain (exploration → crude → gas & LNG → refining → base oils & lubricants → power & renewables), with an India lens. **Built on publicly available data only.**

- `AGENT.md`: agent instructions, quality bar and brief template
- `tools/fetch_public_data.py`: pulls Brent, WTI, NYH ULSD and gasoline, USGC jet, Henry Hub, USD/INR, LNG Japan, EU gas and coal from FRED (no API key)
- `data/base_oil_public.csv`: public base oil assessments, each row with its source URL
- `data/news.json`: curated article list by section
- `tools/build_dashboard.py` + `tools/templates/dashboard.html`: morning dashboard with key numbers (w/w, YoY, percentile since 2014), charts, live TradingView markets, live Google News headlines and curated articles
- `config/watchlist.yaml`: competitors, signals and sources

## Run
```bash
python3 -m venv .venv && .venv/bin/pip install pandas certifi
cp config/highlights.example.json config/highlights.json   # optional: TL;DR, watch list, your name
.venv/bin/python tools/fetch_public_data.py
.venv/bin/python tools/build_dashboard.py && open dashboard.html
```
