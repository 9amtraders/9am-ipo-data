#!/usr/bin/env python3
"""Read-only: looks for a phrase on the public pages, as visitors get them."""
import os, re, urllib.request
rx = re.compile(os.environ["PATTERN"])
for s in os.environ["SLUGS"].split(","):
    s = s.strip()
    try: h = urllib.request.urlopen(urllib.request.Request(f"https://9amtraders.com/{s + '/' if s else ''}", headers={"User-Agent": "Mozilla/5.0 9am-site-check"}), timeout=40).read().decode("utf-8", "replace")
    except Exception as e: print("PUB", s or "home", "could not read", e); continue
    h = re.sub(r"<style.*?</style>", "", h, flags=re.S)
    print("PUB", s[:45] or "home", [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h[max(0, m.start()-70):m.end()+60])) for m in rx.finditer(h)][:14])
