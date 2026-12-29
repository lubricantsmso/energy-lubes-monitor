Data the daily job cannot refresh by itself. The weekly Claude task works through this list (AGENT.md → *Weekly maintenance*) and closes the issue when it is empty.

_Checked 2026-12-29._

- [ ] **Base oil prices (Asia, weekly)** — latest row 2026-12-21; report for 2026-12-21 expected; 2 newer report(s) seen in news  
  How: Fill in the base oil form (https://github.com/lubricantsmso/energy-lubes-monitor/issues/new?template=base-oil.yml), or let the weekly Claude task do it. Manual route: read each newer https://www.lubesngreases.com/bor-asia/weekly-asia-base-oil-price-report-NNN/ (NNN increments weekly; 132 = 7 Dec 2026). Append FOB Asia rows for Gr I SN150, Gr II 150N, Gr II 500N, Gr III 4cSt, Gr III 6cSt to data/base_oil_public.csv with the URL; update data/base_oil_note.json (date, one-line driver in your own words, URL).
- [ ] **Curated energy reading list** — last curated 2026-12-21  
  How: Refresh data/news.json: 5–6 best articles per section from the last 7 days (title, outlet, date, URL); set 'updated'.
- [ ] **Lube market: curated stories, playbook moves, analyst notes** — last updated 2026-12-21  
  How: Review the last 7 days of lube news (the page's Companies / Strategy & share / Trade press feeds are a good start). Add 3–6 dated articles to data/lube_market.json 'articles', update affected 'move' texts, review the two 'themes'. Mark single-source or undated claims with ⚠️. Set 'updated'.
