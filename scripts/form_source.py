#!/usr/bin/env python3
"""Read-only: the site's clock settings."""
import base64, json, os, subprocess, time
a = os.environ["WP_USER"] + ":" + os.environ["WP_APP_PASSWORD"]; u = os.environ["WP_URL"].rstrip("/")
def get(p, auth=True): return subprocess.run(["curl", "-4", "-si", "-m", "40", "--retry", "3", "--retry-all-errors", *(["-u", a] if auth else []), u + p], capture_output=True, text=True).stdout
r = get("/wp-json/wp/v2/settings"); j = json.loads(r[r.index("{"):])
print("CAP settings", {k: j.get(k) for k in ("timezone", "date_format", "time_format")})
r = get("/wp-json/?_fields=gmt_offset,timezone_string", False); print("CAP root", r[r.index("{"):][:300])
print("CAP server date", [l for l in r.splitlines() if l.lower().startswith("date")], "runner", time.strftime("%H:%M:%S UTC", time.gmtime()))
