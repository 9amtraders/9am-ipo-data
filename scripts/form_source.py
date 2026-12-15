#!/usr/bin/env python3
"""Times the contact form with a BLANK submission, which Contact Form 7 rejects before any email or lead. Also lists the form's email setup."""
import json, re, subprocess, time, os
F = "https://9amtraders.com/wp-json/contact-form-7/v1/contact-forms/894/feedback"
for i in range(4):
    a = ["curl", "-4", "-s", "-m", "60", "-A", "Mozilla/5.0 (iPhone) 9am-site-check", "-w", "\nFORMT code=%{http_code} connect=%{time_connect} total=%{time_total}"]
    for k, v in {"_wpcf7": "894", "_wpcf7_version": "6.2.6", "_wpcf7_locale": "en_US", "_wpcf7_unit_tag": "wpcf7-f894-p332-o1", "_wpcf7_container_post": "332", "your-name": "", "your-email": "", "your-phone": "", "your-city": "", "your-course": ""}.items(): a += ["-F", f"{k}={v}"]
    print("FORMT", re.sub(r"\s+", " ", subprocess.run(a + [F], capture_output=True, text=True).stdout)[-110:]); time.sleep(5)
o = subprocess.run(a[:-0 or None] + [F], capture_output=True, text=True).stdout
print("FORMT required", re.findall(r'"field":"([^"]+)"', o), "status", re.findall(r'"status":"([^"]+)"', o))
h = subprocess.run(["curl", "-4", "-sL", "-m", "40", "--retry", "3", "--retry-all-errors", "--compressed", "-A", "Mozilla/5.0 (iPhone) 9am-site-check", "-w", "\nCODE %{http_code}", "https://9amtraders.com/contact-9am-traders-academy/?chk=" + str(int(time.time()))], capture_output=True, text=True).stdout
print("FORMT page", h[-9:].strip(), "form present", 'name="_wpcf7" value="894"' in h, "php error", bool(re.search("critical error|Fatal error|Parse error|Warning:", h)), "snippet text leaked", "n9_fast" in h)
from publish_investor_pages import API, call
R = API.split("/wp/v2/")[0]
try:
    f = call("GET", R + "/contact-form-7/v1/contact-forms/894"); p = f["properties"]
    hide = lambda s: re.sub(r"[\w.+-]+@(?!9amtraders)[\w.-]+", "<email>", str(s))
    for k in ("mail", "mail_2"): print("FORMT", k, {a: (hide(p[k].get(a))[:160] if a != "body" else len(p[k].get("body") or "")) for a in ("active", "subject", "sender", "recipient", "additional_headers", "attachments", "body")})
    print("FORMT settings", hide(p.get("additional_settings"))[:300])
except Exception as e: print("FORMT form props", str(e)[:200])
try: print("FORMT plugins", [(x["plugin"], x["version"]) for x in call("GET", R + "/wp/v2/plugins") if x["status"] == "active"])
except Exception as e: print("FORMT plugins", str(e)[:200])
