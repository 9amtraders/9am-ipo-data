#!/usr/bin/env python3
"""Sets the site's clock to India time, then reads it back."""
import json, os, subprocess, time
a = os.environ["WP_USER"] + ":" + os.environ["WP_APP_PASSWORD"]; u = os.environ["WP_URL"].rstrip("/")
def call(p, *x): return subprocess.run(["curl", "-4", "-s", "-m", "25", "--connect-timeout", "10", "--retry", "2", "--retry-max-time", "60", "--retry-all-errors", "-u", a, *x, u + p], capture_output=True, text=True).stdout
def tz():
    r = call(f"/wp-json/wp/v2/settings?c={time.time()}")
    try: return json.loads(r).get("timezone")
    except Exception: return "ERR " + r[:200]
print("CAP before", repr(tz()))
r = call("/wp-json/wp/v2/settings", "-X", "POST", "-H", "Content-Type: application/json", "-d", '{"timezone":"Asia/Kolkata"}')
print("CAP save", r[:200] if '"timezone"' not in r else "ok")
print("CAP after", repr(tz()))
print("CAP root", call(f"/wp-json/?_fields=gmt_offset,timezone_string&c={time.time()}")[:200])
for p in ("/", "/contact-9am-traders-academy/", "/bulk-deals/", "/free-stock-market-tools/"):
    print("CAP page", p, call(p, "-L", "-o", "/dev/null", "-w", "%{http_code}")); time.sleep(2)
