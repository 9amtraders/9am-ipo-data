#!/usr/bin/env python3
"""Read-only backup of published pages (public content only) into build/site-backup/, plus search-visibility settings."""
import json, os, re, urllib.parse
from pathlib import Path
from publish_investor_pages import call, API
ROOT = API[:-5]
out = Path("build/site-backup"); out.mkdir(parents=True, exist_ok=True)
try:
    st = call("GET", ROOT.replace("wp/v2/", "wp/v2/settings"))
    print("front page id", st.get("page_on_front"))
    front = st.get("page_on_front")
except RuntimeError as e:
    print("settings:", str(e)[:150]); front = None
try:
    print("types", {k: v.get("rest_base") for k, v in call("GET", ROOT + "types?context=edit").items()})
except RuntimeError as e:
    print("types:", str(e)[:150])
def save(p, kind):
    meta = p.get("meta") or {}
    d = {"id": p["id"], "kind": kind, "slug": p["slug"], "modified": p["modified"], "raw": p["content"]["raw"],
         "elementor_data": meta.get("_elementor_data"), "elementor_mode": meta.get("_elementor_edit_mode"),
         "robots": {k: v for k, v in meta.items() if "robots" in k or "exclude" in k}}
    (out / f"{p['slug'][:60]}.json").write_text(json.dumps(d, ensure_ascii=False))
    print("saved", p["slug"], p["id"], "elementor" if meta.get("_elementor_edit_mode") else "block", d["robots"])
for s in filter(None, (x.strip() for x in os.environ["SLUGS"].split(","))):
    q = urllib.parse.urlencode({"slug": s, "status": "publish", "context": "edit"})
    for kind in ("pages", "posts"):
        got = call("GET", f"{ROOT}{kind}?{q}") or []
        if got: save(got[0], kind); break
    else: print("not found", s)
if front: save(call("GET", f"{ROOT}pages/{front}?context=edit"), "pages")
for word in ("radar", "fii"):
    for p in call("GET", f"{ROOT}pages?" + urllib.parse.urlencode({"search": word, "status": "publish", "per_page": 50, "_fields": "id,slug"})) or []:
        if "radar" in p["slug"] or "fii" in p["slug"]: print("radar page:", p["id"], p["slug"])
