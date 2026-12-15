#!/usr/bin/env python3
"""Read-only probe of NSE report feeds: shape and reach of each."""
import json, re, time
from curl_cffi import requests as c
s = c.Session(impersonate="chrome124"); H = {"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"}
s.get(H["Referer"], timeout=30)
for j in ("components/corporate-filing/csps/insider-trading-csp.js", "sections/corporate-filings.js"):
    t = s.get("https://www.nseindia.com/dist/js/" + j, timeout=40).text; print("PROBE js", j, len(t), sorted(set(re.findall(r"[\"'`](/?api/[^\"'`]{3,120})", t)))[:60])
    for m in re.finditer(r"(?i)pit", t):
        x = t[max(0, m.start()-60):m.end()+90]
        if "api" in x: print("PROBE ctx", x.replace("\n", " "))
def g(u, show=2):
    try:
        r = s.get("https://www.nseindia.com/api/" + u, timeout=60, headers=H); j = r.json(); d = j.get("data", j) if isinstance(j, dict) else j
        print("PROBE", u, r.status_code, len(d), json.dumps(d[:show] if isinstance(d, list) else d)[:1700])
    except Exception as e: print("PROBE", u, "ERR", str(e)[:80], r.status_code)
for u in ("corporates-pit-gg?index=equities&from_date=01-12-2026&to_date=14-12-2026", "corporate-insider-trading?index=equities&from_date=01-12-2026&to_date=14-12-2026", "corporates-pit-annexure?index=equities&from_date=01-12-2026&to_date=14-12-2026", "corporates-pit-sysdriven?index=equities&from_date=01-12-2026&to_date=14-12-2026"): g(u); time.sleep(1)
t = s.get("https://www.fpi.nsdl.co.in/web/StaticReports/Fortnightly_Sector_wise_FII_Investment_Data/FIIInvestSector_Nov302026.html", timeout=60).text
rows = [[re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", c)).strip() for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", t)]
print("PROBE sector", len(rows)); [print("PROBE sec", len(r), r[:48]) for r in rows[:9]]
