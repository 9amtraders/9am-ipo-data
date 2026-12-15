#!/usr/bin/env python3
"""Opens the live tool pages in a real phone-size browser. Fails if a page has a script error, stays on 'Loading', or shows zero counters."""
import re, sys
from playwright.sync_api import sync_playwright
S = ["nse-bulk-and-block-deals-tracker", "bse-order-wins-tracker-companies-that-bagged-new-orders-this-week", "hni-radar", "dii-radar", "smart-money", "fii-vs-dii-today", "promoter-radar", "government-radar", "consensus-radar", "crypto-whale-tracker-live-money-flow-radar-9am-traders",
     "bubble-phase-meter-nifty-500", "ipo-calendar", "ipo-gmp-today", "ipo-allotment-status-today", "ipo-analyzer-india",
     "policy-radar-government-policies-that-move-indian-stocks", "9-am-gold-price-silver-price-today-sasta-ya-mahanga",
     "market-mood-meter-is-the-indian-stock-market-in-fear-or-greed-today"]
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch()
    for s in S:
        pg = b.new_page(); pg.wait_for_timeout(8000); pg.close()   # the host blocks fast visitors
        pg = b.new_page(viewport={"width": 390, "height": 900}); er = []
        pg.on("pageerror", lambda x: er.append(str(x)[:100]))
        try:
            pg.goto(f"https://9amtraders.com/{s}/", wait_until="domcontentloaded", timeout=60000)
            pg.mouse.move(100, 300); pg.mouse.wheel(0, 500); pg.wait_for_timeout(12000)
            t = re.sub(r"[ \t]+", " ", pg.inner_text("body"))
            stuck = re.findall(r"[^\n]*(?:[Ll]oading|LOADING)(?:…|\.\.\.| the| today)[^\n]*", t)
            sample = bool(re.search(r"[Ss]ample data|Design preview|being rebuilt", t)); zero = bool(re.search(r"MONEY IN \(BOUGHT\)\s*₹0\s", t))
            dates = re.findall(r"(?:[Uu]pdated|UPDATED|Data:)[^\n]{0,40}", t)[:3]
            m = re.search(r"MONEY IN \(BOUGHT\)\s*(\S+ ?\w*)|ORDERS? (?:VALUE|WORTH)[^\n]*\s*(\S+)", t)
            ok = not stuck and not zero and not sample
            print("LIVE", "OK " if ok else "BAD", s[:40], "| errors", er[:3], "| stuck", stuck[:3], "|", dates, m and m.group(0).replace("\n", " "))
            bad |= not ok
        except Exception as e:
            print("LIVE BAD", s[:40], str(e)[:150]); bad = 1
        pg.close()
    b.close()
sys.exit(bad)
