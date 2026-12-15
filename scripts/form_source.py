#!/usr/bin/env python3
"""Reads the WhatsApp enquiry popup's code and asks its server address for a pass only (no name or phone is sent, so no lead is made)."""
import json, re, subprocess, time
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
def curl(*a): return subprocess.run(["curl", "-4", "-sL", "-m", "40", "--retry", "3", "--retry-all-errors", "--compressed", "-A", UA, *a], capture_output=True, text=True).stdout
h = curl("https://9amtraders.com/contact-9am-traders-academy/"); H2 = curl(f"https://9amtraders.com/contact-9am-traders-academy/?chk={int(time.time())}")
for name, x in (("cached", h), ("fresh", H2)):
    for m in re.finditer(r"<script(?![^>]*src=)([^>]*)>(.*?)</script>", x, re.S):
        s = m[2]
        if "Continue to WhatsApp" in s or "joinin" in s:
            print("POP", name, "attrs", m[1][:150], "len", len(s))
            if name == "cached": print("POP code", re.sub(r"\s+", " ", re.sub(r"data:image[^\"']+", "DATA", s))[:6500])
            urls = set(re.findall(r"https?:(?:\\?/){2}9amtraders\.com[^\"'\s]*", s)) ; print("POP urls", list(urls)[:10])
            for u in {u.replace("\\/", "/") for u in urls if "wp-json" in u or "admin-ajax" in u or "rest_route" in u}:
                for ev in ("pass",): print("POP reply", u, ev, curl("-i", "-X", "POST", "-H", "Content-Type: application/json", "-H", "Origin: https://9amtraders.com", "-H", "Referer: https://9amtraders.com/contact-9am-traders-academy/", "-d", json.dumps({"ev": ev}), u).replace("\r", "")[:1500].replace("\n", " ; "))
