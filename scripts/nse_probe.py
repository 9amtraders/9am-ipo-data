#!/usr/bin/env python3
"""Read-only probe of NSE report feeds: shape and reach of each."""
import json, os, sys, time, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from curl_cffi import requests as c
s = c.Session(impersonate="chrome124")
def warm(u):
    try: r = s.get(u, timeout=30); print("PROBE warm", r.status_code, u)
    except Exception as e: print("PROBE warm fail", e)
warm("https://www.nseindia.com/companies-listing/corporate-filings-insider-trading")
B = "https://www.nseindia.com/api/"
U = {"pit-now": "corporates-pit?index=equities&from_date=01-12-2026&to_date=15-12-2026",
 "pit-2024": "corporates-pit?index=equities&from_date=01-03-2024&to_date=31-03-2024", "pit-2019": "corporates-pit?index=equities&from_date=01-03-2019&to_date=31-03-2019",
 "pledge": "corporate-pledgedata?index=equities", "fiidii": "fiidiiTradeReact",
 "actions": "corporates-corporateActions?index=equities&from_date=01-12-2026&to_date=31-12-2026",
 "actions-old": "corporates-corporateActions?index=equities&from_date=01-08-2020&to_date=31-08-2020",
 "shp": "corporate-share-holdings-master?index=equities", "sast": "corporate-sast-reg29?index=equities&from_date=01-12-2026&to_date=15-12-2026",
 "ofs": "ofs-all", "psu": "equity-stockIndices?index=NIFTY%20PSE", "psubank": "equity-stockIndices?index=NIFTY%20PSU%20BANK", "cpse": "equity-stockIndices?index=NIFTY%20CPSE"}
for k, u in U.items():
    try:
        r = s.get(B + u, timeout=60, headers={"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"})
        try: j = r.json()
        except Exception: print("PROBE", k, r.status_code, r.text[:120].replace("\n", " ")); continue
        d = j.get("data", j) if isinstance(j, dict) else j
        print("PROBE", k, r.status_code, type(d).__name__, len(d) if hasattr(d, "__len__") else "", json.dumps(d[:2] if isinstance(d, list) else d)[:1500])
    except Exception as e: print("PROBE", k, "ERR", str(e)[:150])
    time.sleep(2)
for n in ("ind_niftypselist", "ind_niftypsubanklist", "ind_niftycpselist", "ind_nifty500list", "ind_niftytotalmarket_list"):
    r = s.get(f"https://nsearchives.nseindia.com/content/indices/{n}.csv", timeout=30); print("PROBE list", n, r.status_code, len(r.text.splitlines()), r.text[:120].replace("\n", " "))
for u in ("https://www.fpi.nsdl.co.in/web/Reports/Latest.aspx", "https://www.fpi.nsdl.co.in/web/Reports/Yearwise.aspx?RptType=5", "https://www.fpi.nsdl.co.in/Reports/Monthly.aspx"):
    try: r = s.get(u, timeout=40); print("PROBE nsdl", r.status_code, len(r.text), u)
    except Exception as e: print("PROBE nsdl ERR", str(e)[:100])
