# Energy & Lubricants Research and Monitoring Agent

Weekly research and monitoring for the energy value chain, from exploration to finished lubricants, with a focus on base oils and lubricants.

- `AGENT.md`: agent instructions, quality bar and brief template
- `config/watchlist.yaml`: competitors, signals and sources
- `tools/price_analytics.py`: percentiles, spreads, import parity and charts from a weekly price history
- `tools/build_dashboard.py` + `tools/templates/dashboard.html`: morning dashboard

## Setup
```bash
python3 -m venv .venv && .venv/bin/pip install pandas openpyxl matplotlib pyyaml
cp config/landed_cost.example.yaml config/landed_cost.yaml
cp config/profile.example.yaml config/profile.yaml
# put your licensed price history at inputs/icis_history.xlsx (not committed)
.venv/bin/python tools/price_analytics.py inputs/icis_history.xlsx config/landed_cost.yaml reports/
.venv/bin/python tools/build_dashboard.py
```
Licensed price data, reports and the generated dashboard are git-ignored on purpose.
