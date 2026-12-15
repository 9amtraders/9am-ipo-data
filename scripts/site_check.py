#!/usr/bin/env python3
"""Read-only: reads the public pages the way a visitor does and reports dates, labels and robots tags."""
import os, re, urllib.request
URL = os.environ["WP_URL"].rstrip("/")
LOOK = {
 "stock-market-courses-2026": [r">\s*1[02] classes<"], "ipo-analyzer-india": [r"SEBI registration status", r"sell any security\.[^<]{0,60}", r'id="is-h1"'],
 "ipo-calendar": [r'n9ipc-upd">[^<]*', r'<article class="card'], "9-am-gold-price-silver-price-today-sasta-ya-mahanga": [r"Gold price on [^<]*"],
 "dii-radar": [r"Sample data", r'id="dii9"'], "hni-radar": [r'id="hr9"'], "consensus-radar": [r'id="n9cr"', r"Sample data"],
 "promoter-radar": [r"Design preview:"], "government-radar": [r"Design preview:"], "fii-vs-dii-today": [r"Design preview:"],
 "why-the-market-moved-today-daily-nifty-sensex-analysis-9am-traders": [], "9-am-alpha-course-3-month-stock-market-course": [r"Fee: ₹[\d,]+"],
 "nse-bulk-and-block-deals-tracker": [r"1\d Dec(?:ember)? 2026"], "bse-order-wins-tracker-companies-that-bagged-new-orders-this-week": [r"Last updated[^<]*", r"<small[^>]*>[^<]*SEBI Circular[^<]*"]}
for s, pats in LOOK.items():
    for q in ("", f"?chk={os.environ.get('GITHUB_RUN_ID', '1')}"):
        try:
            r = urllib.request.urlopen(urllib.request.Request(f"{URL}/{s}/{q}", headers={"User-Agent": "Mozilla/5.0 9am-site-check"}), timeout=40)
            h = r.read().decode("utf-8", "replace")
            hits = {p[:22]: (len(m), m[0][:90]) for p in pats if (m := re.findall(p, h))}
            print("CHECK", s[:34], "fresh" if q else "cached", r.headers.get("x-litespeed-cache"), re.findall(r"<meta[^>]*name=['\"]robots['\"][^>]*content=['\"]([^'\"]*)", h), hits)
        except Exception as e:
            print("CHECK", s[:34], "could not read:", e)
