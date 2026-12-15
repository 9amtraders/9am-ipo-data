#!/usr/bin/env python3
"""Read-only: finds phrases in the saved text of every published page and post."""
import os, re
from publish_investor_pages import API, call
rx = re.compile(os.environ["PATTERN"])
for kind in ("pages", "posts"):
    n = 1
    while True:
        try: got = call("GET", f"{API[:-5]}{kind}?status=publish&context=edit&per_page=20&page={n}&_fields=id,slug,content,meta")
        except RuntimeError as e:
            if "invalid_page_number" not in str(e): print("SEARCH stopped", str(e)[:200])
            break
        for p in got or []:
            m = p.get("meta") or {}; el = bool(m.get("_elementor_edit_mode"))
            t = m.get("_elementor_data") if el else p["content"]["raw"]
            for h in rx.finditer(t or ""):
                print("HIT", kind, p["id"], p["slug"][:50], "EL" if el else "BL", "::", re.sub(r"\s+", " ", t[max(0, h.start()-130):h.end()+130]))
        if not got or len(got) < 20: break
        n += 1
print("SEARCH done")
