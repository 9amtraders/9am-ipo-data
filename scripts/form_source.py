#!/usr/bin/env python3
"""Fills the live contact form in a real browser but stops the enquiry before it leaves, so no lead or email is made. Shows what would be sent."""
import re
from playwright.sync_api import sync_playwright
U = "https://9amtraders.com/contact-9am-traders-academy/"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--disable-ipv6"])
    for dev in ("iPhone 13", "Desktop Chrome"):
        d = {k: v for k, v in pw.devices[dev].items() if k != "default_browser_type"}
        c = b.new_context(**d); p = c.new_page(); n = {"pass": 0}
        p.on("pageerror", lambda x: print("CAP pageerror", str(x)[:200]))
        p.on("console", lambda m: print("CAP console", m.text[:200]) if m.type == "error" else None)
        def wa(r):
            q = r.request.post_data or ""
            print("CAP to-app", q[:700])
            if re.search(r"(^|&)(name|phone)=", q): r.fulfill(json={"ok": True})
            else: r.continue_()
        def cf(r):
            if r.request.method == "POST":
                print("CAP cf7", r.request.url[:140], "BLOCKED"); r.fulfill(json={"contact_form_id": 894, "status": "mail_sent", "message": "x", "invalid_fields": [], "into": "#wpcf7-f894-p332-o1"})
            else: r.continue_()
        p.route(re.compile("n9a/v1/wa"), wa); p.route(re.compile("contact-form-7/v1|wp-json.*feedback"), cf)
        c.route(re.compile(r"wa\.me|whatsapp\.com"), lambda r: r.fulfill(body="WA"))
        p.route(re.compile(r"contact-9am-traders-academy"), lambda r: (print("CAP page POST BLOCKED"), r.abort()) if r.request.method == "POST" else r.continue_())
        for i in range(4):
            try: p.goto(U, wait_until="domcontentloaded", timeout=60000); break
            except Exception as e: print("CAP retry", str(e)[:80]); p.wait_for_timeout(8000)
        p.wait_for_timeout(4000)
        if dev == "iPhone 13":
            s = p.evaluate("[...document.scripts].map(x=>x.textContent).filter(x=>x.includes('Continue to WhatsApp'))[0]||''")
            print("CAP code", re.sub(r"\s+", " ", s[6800:]))
        print("CAP forms", p.evaluate("[...document.forms].map(f=>f.className+'|'+[...f.elements].map(e=>e.tagName+':'+e.type+':'+e.name+':vis'+!!e.offsetParent+':'+((e.labels&&e.labels[0]||{}).textContent||'').trim().slice(0,40)).join(', '))"))
        f = p.locator("form.wpcf7-form").first; f.scroll_into_view_if_needed()
        f.locator("[name=your-name]").fill("Ravi Sharma"); f.locator("[name=your-email]").fill("ravi@example.com")
        f.locator("[name=your-phone]").fill("9812345670"); f.locator("[name=your-city]").fill("Delhi")
        for nm in ("your-mode", "your-course"):
            e = f.locator(f"[name^={nm}]")
            if e.first.evaluate("e=>e.tagName") == "SELECT": e.first.select_option(index=1)
            else: e.first.evaluate("e=>(e.labels&&e.labels[0]||e).click()")
        p.wait_for_timeout(5000); print("CAP submitting", dev)
        f.locator("[type=submit]").first.click(); p.wait_for_timeout(9000)
        print("CAP end", p.url, "|", (p.locator(".wpcf7-response-output").first.text_content() or "")[:120]); c.close()
