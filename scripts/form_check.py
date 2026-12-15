#!/usr/bin/env python3
"""Read-only: how the contact page loads and what its form would do. Never submits anything."""
import re, time, json
from playwright.sync_api import sync_playwright
U = "https://9amtraders.com/contact-9am-traders-academy/"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 390, "height": 850}); er = []; rq = []
    pg.on("pageerror", lambda x: er.append(str(x)[:140]))
    pg.on("requestfinished", lambda r: rq.append((round(r.timing.get("responseEnd", 0)), r.method, r.url[:130])))
    t = time.time(); pg.goto(U, wait_until="domcontentloaded", timeout=90000); d = time.time() - t
    try: pg.wait_for_load_state("load", timeout=60000)
    except Exception: pass
    print("FORM dom", round(d, 1), "load", round(time.time() - t, 1), "timing", pg.evaluate("(()=>{const n=performance.getEntriesByType('navigation')[0];return [n.responseStart,n.domInteractive,n.loadEventEnd,n.transferSize].map(Math.round)})()"))
    pg.mouse.move(100, 300); pg.wait_for_timeout(8000)
    print("FORM errors", er[:6]); print("FORM requests", len(rq)); [print("FORM slow", x) for x in sorted(rq, reverse=True)[:12]]
    for f in pg.evaluate("[...document.querySelectorAll('form')].map(f=>[f.id,f.className,f.action,f.method,f.outerHTML.length,[...f.querySelectorAll('input,select,textarea,button')].map(i=>[i.tagName,i.type,i.name,i.required,i.offsetHeight>0])])"): print("FORM form", json.dumps(f)[:1500])
    h = pg.content()
    for m in re.finditer(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", h, re.S):
        s = m[1]
        if re.search(r"submit", s) and re.search(r"fetch\(|XMLHttp|ajax|sendBeacon", s): print("FORM js", len(s)); [print("FORM ctx", re.sub(r"\s+", " ", s[max(0, x.start()-900):x.end()+1300])) for x in list(re.finditer(r"fetch\(|XMLHttp|\.ajax|sendBeacon", s))[:3]]
    print("FORM scripts", [x[:120] for x in re.findall(r'<script[^>]*src="([^"]+)"', h) if re.search("form|lead|app|contact|recaptcha|turnstile", x)][:15])
    b.close()
