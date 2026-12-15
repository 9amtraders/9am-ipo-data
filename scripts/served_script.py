#!/usr/bin/env python3
"""Read-only: finds inline scripts that are valid in WordPress but broken in the page visitors get."""
import difflib, os, re, subprocess, tempfile, time, urllib.parse, urllib.request
from publish_investor_pages import API, URL, call
rx = re.compile(r"<script(?![^>]*(?:ld\+json|src=))[^>]*>(.*?)</script>", re.S)
def ok(s):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f: f.write(s)
    return subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
for s in os.environ["SLUGS"].split(","):
    s = s.strip(); p = call("GET", f"{API}?" + urllib.parse.urlencode({"slug": s, "context": "edit"})) or call("GET", f"{API[:-5]}posts?" + urllib.parse.urlencode({"slug": s, "context": "edit"}))
    raw = rx.findall(p[0]["content"]["raw"]); time.sleep(8)
    h = urllib.request.urlopen(urllib.request.Request(f"{URL.rstrip('/')}/{s}/?chk={os.environ.get('GITHUB_RUN_ID')}", headers={"User-Agent": "Mozilla/5.0 9am-site-check"}), timeout=40).read().decode("utf-8", "replace")
    pub = rx.findall(h)
    for a in raw:
        b = max(pub, key=lambda x: difflib.SequenceMatcher(None, x[:400], a[:400]).ratio() if abs(len(x)-len(a)) < 3000 else 0, default="")
        c = ok(b); print("SERVED", s[:40], "saved", len(a), "served", len(b), "valid" if not c.returncode else "BROKEN " + c.stderr[:400].replace("\n", " | "))
        for l in list(x for x in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0) if x[:1] in "+-" and x[:3] not in ("+++", "---"))[:14]: print("SERVED   ", l[:260])
