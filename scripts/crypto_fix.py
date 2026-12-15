#!/usr/bin/env python3
"""One-time: the site's image SEO feature adds alt/title text to anything that looks like an <img> tag, even inside scripts,
which broke the Crypto Whale Tracker. Writes the tag in a form it does not recognise. Safe to run again."""
from publish_investor_pages import API, call
raw = call("GET", f"{API}/900917?context=edit")["content"]["raw"]
a, b = '<img src="${esc(c.image)}"', '<${"img"} src="${esc(c.image)}"'
if raw.count(a) == 1:
    call("POST", f"{API}/900917", {"content": raw.replace(a, b)}); print("CRYPTO fixed")
else: print("CRYPTO nothing to change", raw.count(a), raw.count(b))
