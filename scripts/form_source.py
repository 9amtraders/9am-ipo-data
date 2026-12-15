#!/usr/bin/env python3
"""Read-only: prints the contact form's markup and submit code from the public page. Never submits."""
import re, subprocess
def get(u): return subprocess.run(["curl", "-4", "-sL", "-m", "40", "--retry", "3", "--retry-all-errors", "--compressed", "-A", "Mozilla/5.0 (iPhone) 9am-site-check", "-w", "\nCODE %{http_code} %{time_total}", u], capture_output=True, text=True).stdout
h = get("https://9amtraders.com/contact-9am-traders-academy/"); print("SRC page", len(h), h[-20:].strip())
for f in re.findall(r"<form.*?</form>", h, re.S): print("SRC form", re.sub(r"\s+", " ", re.sub(r"<svg.*?</svg>", "", f, flags=re.S))[:3500])
for m in re.finditer(r"<script(?![^>]*src=)([^>]*)>(.*?)</script>", h, re.S):
    s = m[2]
    if re.search(r"fetch\(|XMLHttp|\.ajax\(|sendBeacon", s):
        print("SRC js", m[1][:80], len(s))
        if re.search("submit", s): print("SRC code", re.sub(r"[ \t]+", " ", s).replace("\n", " ")[-7000:])
src = re.findall(r'<script[^>]*src="([^"]+)"', h); print("SRC files", len(src), [x.split("9amtraders.com")[-1][:110] for x in src])
j = get("https://9amtraders.com/wp-json/"); print("SRC rest", j[:900])
