#!/usr/bin/env python3
"""Opens every tool linked from /free-stock-market-tools/ in a phone-size browser and reports problems. Read-only."""
import os, re, time
from playwright.sync_api import sync_playwright
HUB = "https://9amtraders.com/free-stock-market-tools/"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 390, "height": 900}); pg.goto(HUB, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(5000)
    links = pg.evaluate("""()=>{const bad='header,footer,nav,[class*=n9v],[class*=prefooter],[data-elementor-type=header],[data-elementor-type=footer]';
      const h=[...document.querySelectorAll('h1')].pop();let r=h;while(r&&r.parentElement&&r.parentElement.tagName!='BODY'&&r.querySelectorAll('a[href*="9amtraders.com/"]').length<12)r=r.parentElement;
      return [...(r||document).querySelectorAll('a')].filter(a=>!a.closest(bad)).map(a=>[a.href.split('#')[0],a.innerText.trim().replace(/\\s+/g,' ').slice(0,60)])}""")
    seen = {}
    for u, t in links:
        if "9amtraders.com/" in u and "course-in-" not in u and u.rstrip("/") not in (HUB.rstrip("/"), "https://9amtraders.com"): seen.setdefault(u, t)
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    if only: seen = {"https://9amtraders.com/" + x + "/": x for x in only}
    print("HUB links", len(seen)); pg.close()
    for u, name in seen.items():
        time.sleep(15)   # the host blocks fast visitors (HTTP 429)
        pg = b.new_page(viewport={"width": 390, "height": 900}); er = []; fail = []
        pg.on("pageerror", lambda x: er.append(str(x)[:90]))
        pg.on("response", lambda r: fail.append(f"{r.status} {r.url[:80]}") if r.status >= 400 and not re.search("google|facebook|doubleclick", r.url) else None)
        try:
            r = pg.goto(u, wait_until="domcontentloaded", timeout=60000); pg.mouse.move(100, 300); pg.mouse.wheel(0, 600); pg.wait_for_timeout(9000)
            t = pg.inner_text("body"); h1 = [x.strip().replace("\n", " ")[:70] for x in pg.locator("h1").all_inner_texts()]
            flags = re.findall(r"[^\n]*(?:[Ll]oading[^\n]{0,20}…|[Ss]ample data|Demo preview|\bNaN\b|undefined|Design preview|not available|could ?n.t load|[Ff]ailed to|upload)[^\n]*", t)
            dates = re.findall(r"[^\n]{0,30}\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* ?(?:20\d\d|\d\d)?[^\n]{0,15}|[^\n]{0,20}20\d\d-\d\d-\d\d[^\n]{0,10}", t)
            print("TOOL", u[23:75], "|", r.status, "|", h1, "| err", er[:3], "| http", fail[:3], "| flags", [x.strip()[:110] for x in flags][:4], "| dates", [x.strip() for x in dates][:4], "| frames", [re.sub(r"\s+", " ", (f.evaluate("document.body?document.body.innerText:''") or ""))[:60] for f in pg.frames[1:] if "tradingview" in f.url][:4])
        except Exception as e:
            print("TOOL", u[23:75], "FAILED", str(e)[:120])
        pg.close()
    b.close()
