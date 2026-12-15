#!/usr/bin/env python3
"""Read-only. For each published page slug: how it is stored, and a few markers. Prints no secrets and no drafts."""
import os, re
from publish_investor_pages import call, API, URL
import urllib.parse, urllib.request
for s in os.environ["SLUGS"].split(","):
    s = s.strip()
    q = urllib.parse.urlencode({"slug": s, "status": "publish", "context": "edit", "per_page": 5})
    got = []
    for kind in ("pages", "posts"):
        got = call("GET", f"{API[:-5]}{kind}?{q}") or []
        if got: break
    if not got:
        print(f"## {s}: not found"); continue
    p = got[0]; raw = (p.get("content") or {}).get("raw", "")
    ren = (p.get("content") or {}).get("rendered", "")
    print(f"## {s} kind={kind} id={p['id']} modified={p['modified']} template={p.get('template')} raw={len(raw)} "
          f"rawblocks={sorted(set(re.findall(r'<!-- wp:([a-z/-]+)', raw)))} elementor={'data-elementor-type' in ren} "
          f"metakeys={sorted((p.get('meta') or {}).keys()) if isinstance(p.get('meta'), dict) else '-'}")
    for m in ("Sample data", "SEBI registration status", "n9ipc-list", "IPO list updated", "23 Nov 2026", "30 to 35", "28 classes", "Live + recorded", "Fees on enquiry", "42,500", "9am-ipo-data", "10 classes", "12 classes", "Elementor"):
        for where, t in (("raw", raw), ("rendered", ren)):
            i = t.find(m)
            if i >= 0:
                print(f"   {where} {t.count(m)}x '{m}': ...{re.sub(chr(10), ' ', t[max(0, i-160):i+200])}...")
