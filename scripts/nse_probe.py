#!/usr/bin/env python3
"""Read-only probe of NSE report feeds: shape and reach of each."""
import json, re, time, collections
from curl_cffi import requests as c
s = c.Session(impersonate="chrome124"); H = {"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"}
s.get(H["Referer"], timeout=30)
def g(u): r = s.get("https://www.nseindia.com/api/" + u, timeout=90, headers=H); j = r.json(); return j.get("data", j) if isinstance(j, dict) else j
d = g("corporates-pit-gg?index=equities&from_date=01-12-2026&to_date=14-12-2026"); print("PROBE reg", collections.Counter(x["regulation"] for x in d), collections.Counter(x["typeOfSubmission"] for x in d))
n = 0
for x in d[:60]:
    t = s.get(x["xmlFileName"], timeout=30).text
    if "romoter" in t:
        n += 1; print("PROBE xml", x["symbol"], len(t), re.sub(r"\s+", " ", re.sub(r"(?s)^.*?</xbrli:unit>|^.*?</unit>", "", t, count=1))[:4200])
        if n == 2: break
for f, t in (("01-04-2026", "30-04-2026"), ("01-05-2026", "31-05-2026"), ("01-11-2026", "30-11-2026")): print("PROBE gg", f, len(g(f"corporates-pit-gg?index=equities&from_date={f}&to_date={t}")), "old", len(g(f"corporates-pit?index=equities&from_date={f}&to_date={t}")))
m = g("corporates-pit?index=equities&from_date=01-03-2019&to_date=31-03-2019"); print("PROBE cats", collections.Counter((x["personCategory"], x["acqMode"], x["tdpTransactionType"]) for x in m).most_common(14))
for f, t in (("01-01-2017", "31-01-2017"), ("01-01-2016", "31-01-2016")): print("PROBE pit", f, len(g(f"corporates-pit?index=equities&from_date={f}&to_date={t}")))
print("PROBE ca", [(y, len(g(f"corporates-corporateActions?index=equities&from_date=01-01-{y}&to_date=31-12-{y}"))) for y in (2017, 2021, 2026)])
p = g("corporate-pledgedata?index=equities"); p.sort(key=lambda x: -float(x["percPromoterShares"] or 0)); print("PROBE pl", [(x["comName"], x["percPromoterHolding"], x["percPromoterShares"], x["percSharesPledged"], x["percTotShares"], x["shp"], x["broadcastDt"], x["totPromoterShares"], x["numSharesPledged"]) for x in p[:8]])
for u in ("content/historical/EQUITIES/2018/JAN/cm31JAN2018bhav.csv.zip", "content/cm/BhavCopy_NSE_CM_0_0_0_20240131_F_0000.csv.zip", "content/cm/BhavCopy_NSE_CM_0_0_0_20240731_F_0000.csv.zip", "products/content/sec_bhavdata_full_31012018.csv", "products/content/sec_bhavdata_full_31012020.csv"):
    r = s.get("https://nsearchives.nseindia.com/" + u, timeout=40); print("PROBE bh", u[-44:], r.status_code, len(r.content))
def rows(u):
    t = s.get(u, timeout=60).text; return [[re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", c)).strip() for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", t)]
for x in rows("https://www.fpi.nsdl.co.in/web/Reports/Yearwise.aspx?RptType=5")[:60]: 
    if len(x) > 4: print("PROBE yw", x[:14])
for x in rows("https://www.fpi.nsdl.co.in/Reports/Monthly.aspx")[:40]:
    if len(x) > 5 and ("Equity" in x or "Stock Exchange" in x): print("PROBE mo", x[:9])
