#!/usr/bin/env python3
"""Sends ONE clearly labelled test enquiry through the live contact form (asked for by the owner)."""
import base64, json, os, re, sys, time, urllib.request
from playwright.sync_api import sync_playwright
U = "https://9amtraders.com/contact-9am-traders-academy/"
import subprocess
for i in range(6):
    q = subprocess.run(["curl", "-4", "-sS", "-m", "30", "-w", "\n%{http_code}", "-u", os.environ["WP_USER"] + ":" + os.environ["WP_APP_PASSWORD"], os.environ["WP_URL"].rstrip("/") + "/wp-json/wp/v2/plugins/9am-app/9am-app"], capture_output=True, text=True)
    o, _, code = q.stdout.rpartition("\n"); print("CAP try", i, code, q.stderr[:150].strip())
    if code == "200": break
    time.sleep(15)
print("CAP home", subprocess.run(["curl", "-4", "-sSL", "-m", "30", "-o", "/dev/null", "-w", "%{http_code}", "https://9amtraders.com/"], capture_output=True, text=True).stdout)
try: v = json.loads(o); print("CAP app version", v.get("version"), v.get("status"))
except Exception: sys.exit("CAP version unreadable " + o[:200])
if v.get("version") != "4.6.1" or v.get("status") != "active": sys.exit("CAP not installed, nothing sent")
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--disable-ipv6"]); d = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    p = b.new_context(**d).new_page()
    def res(r):
        if r.request.method == "POST" and re.search("n9a/v1/wa|contact-form-7", r.url):
            try: t = r.text()[:400]
            except Exception as e: t = str(e)[:80]
            q = r.request.post_data or "" if "n9a" in r.url else ""
            print("CAP reply", r.url[-60:], r.status, t, "| sent:", q[:500])
    p.on("response", res)
    for i in range(4):
        try: p.goto(U, wait_until="domcontentloaded", timeout=45000); break
        except Exception as e: print("CAP retry", str(e)[:80]); p.wait_for_timeout(6000)
    p.wait_for_timeout(4000); f = p.locator("form.wpcf7-form").first
    print("CAP codes", f.locator("[name=your-code] option").all_text_contents()[:40])
    f.locator("[name=your-name]").fill("Claude Test Two"); f.locator("[name=your-email]").fill("info@9amtraders.com")
    c = f.locator("[name=your-code]"); o = [x for x in c.locator("option").evaluate_all("a=>a.map(e=>e.value)") if "+44" in x]
    if o: c.select_option(o[0]); ph = "7700900456"
    else: ph = "+447700900456"
    f.locator("[name=your-phone]").fill(ph); f.locator("[name=your-city]").fill("Delhi")
    f.locator("[name=your-course]").select_option(index=1)
    f.locator("[name=your-mode]").first.evaluate("e=>e.click()")
    k = f.locator("[name=your-consent]")
    if not k.is_checked(): k.evaluate("e=>e.click()")
    p.wait_for_timeout(6000); s = f.locator("[type=submit]").first
    print("CAP button enabled", s.is_enabled(), "valid", f.evaluate("e=>e.checkValidity()"), "phone", ph, "code", o)
    t = time.time(); print("CAP sent at UTC", time.strftime("%H:%M:%S", time.gmtime()))
    try: s.click(timeout=10000)
    except Exception as e: print("CAP click blocked", str(e)[:900]); s.evaluate("e=>e.click()")
    try:
        p.wait_for_function("['sent','failed','invalid','spam','aborted'].some(c=>document.querySelector('form.wpcf7-form').classList.contains(c))", timeout=60000); print("CAP form took %.1fs" % (time.time() - t))
    except Exception as e: print("CAP no final state", str(e)[:100], p.url)
    p.wait_for_timeout(5000)
    try: print("CAP end", f.get_attribute("class"), "|", f.locator(".wpcf7-response-output").text_content()[:200])
    except Exception as e: print("CAP end", p.url, str(e)[:100])
