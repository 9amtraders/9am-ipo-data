# 9am-ipo-data

Data behind the free IPO Analyzer on [9amtraders.com](https://9amtraders.com/ipo-analyzer-india/).

- `ipos.json` — current Indian IPOs, loaded by the page
- `reports/` — one scored report per IPO
- `raw/` — the research each report is built from
- `scripts/checklist.json` — the 33 checks and their rules
- `scripts/build.py` — computes every score from the checks
- `TASK.md` — what the daily update does
- `widget/allotment-page.html` + `scripts/render_allotment.py` — the IPO Allotment Status page; `.github/workflows/allotment-page.yml` publishes it to WordPress after each update

Reports are built from public sources and may contain errors. They are educational and not a recommendation to apply for, buy or sell any security.
- `gold/` — the Gold Thermometer (`update.py` fetches prices, `render.py` builds the English and Hindi pages); `.github/workflows/gold-thermometer.yml` runs it daily and refreshes the two WordPress pages
- `gmp.json` + `widget/gmp-page.html` + `scripts/render_gmp.py` — the IPO GMP Today page with the GMP Reality Check (GMP before listing vs actual listing); `.github/workflows/gmp-page.yml` publishes it to WordPress (needs the `WP_GMP_PAGE_ID` secret)
- `smartmoney/investors/*.json` + `scripts/investor_profiles.py` + `scripts/publish_investor_pages.py` — the Big-Investor profile pages (/smart-money/ and 15 child pages such as /smart-money/vijay-kedia-portfolio/). Every weekday, right after the Smart Money Tracker run, new NSE bulk/block deals by these investors are added (matched on whole names listed under `aliases`), the prices behind "on paper" gains are refreshed, and the pages are published to WordPress. New pages are created as drafts. Holdings are edited by hand once a quarter in each investor's JSON file.
- `policy-radar/policies.json` + `widget/policy-radar-page.html` — Policy Radar (government policies that move Indian stocks). The page on 9amtraders.com loads `policies.json` from this repo; a daily Claude scheduled task adds new policies, follows pipeline items (Draft/Probe/Recommended/Proposed) and records reported stock reactions, then commits the file here.
- `smartmoney/dii/` + `scripts/dii_radar.py` — DII Radar. Every weekday (inside smart-money.yml) it stores NSE's provisional FII/DII figures (`flows.json`), adds every NSE/BSE bulk/block deal made by a named mutual fund house, insurer or pension fund to `ledger.csv.gz`, and grades each house Tier 1–5 on whether its buys beat the Nifty 500 (`radar.json`, read by the page — `widget/dii-radar-page.html` is the version for 9amtraders.com). `.github/workflows/dii-radar-seed.yml` is the one-off 10-year backfill.
- `race/` + `scripts/price_race.py` — Race to ₹100: small NSE shares closing above a price line for the first time in 5 years (or since listing). `.github/workflows/price-race.yml` runs it every Saturday morning (weekly points, 180 sessions); `race/checks.json` lists every split/bonus correction for review.
