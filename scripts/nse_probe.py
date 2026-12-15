#!/usr/bin/env python3
"""Read-only probe of NSE/BSE report feeds: shape and reach of each."""
import collections, json, re, time
from curl_cffi import requests as c
s = c.Session(impersonate="chrome124"); H = {"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"}
p = s.get(H["Referer"], timeout=30).text
print("PROBE page apis", sorted(set(re.findall(r"/api/[\w\-/]+(?:\?[^\"' <]{0,80})?", p)))[:30])
print("PROBE page js", [x for x in re.findall(r'src="([^"]+\.js[^"]*)"', p) if "insider" in x.lower() or "pit" in x.lower() or "corporate" in x.lower()][:10])
def g(u, show=0):
    try:
        r = s.get("https://www.nseindia.com/api/" + u, timeout=60, headers=H); j = r.json(); d = j.get("data", j) if isinstance(j, dict) else j
        print("PROBE", u[:110], r.status_code, len(d), json.dumps(d[:show])[:900] if show and isinstance(d, list) else ""); return d
    except Exception as e: print("PROBE", u[:110], "ERR", str(e)[:120], getattr(locals().get("r"), "status_code", "")); return []
for f, t in (("01-06-2025", "30-06-2025"), ("01-12-2025", "31-12-2025"), ("01-03-2026", "31-03-2026"), ("01-06-2026", "30-06-2026"), ("01-09-2026", "30-09-2026"), ("01-11-2026", "30-11-2026"), ("08-12-2026", "14-12-2026")):
    g(f"corporates-pit?index=equities&from_date={f}&to_date={t}"); time.sleep(1.5)
for u in ("corporates-pit?index=equities", "corporates-pit?", "corporates-pit?index=sme", "corporate-pit-xbrl?index=equities", "corporates-pit-new?index=equities", "corporates-insider-trading?index=equities", "corporates-pit?index=equities&symbol=RELIANCE", "corporates-pit?index=equities&symbol=JSWSTEEL"): g(u, 1); time.sleep(1.5)
d = g("corporate-sast-reg29?index=equities&from_date=01-11-2026&to_date=30-11-2026", 1)
print("PROBE sast types", collections.Counter((x["promoterType"], x["acqSaleType"], x["acquisitionMode"]) for x in d).most_common(25))
for f, t in (("01-03-2017", "31-03-2017"), ("01-03-2020", "31-03-2020"), ("01-03-2023", "31-03-2023"), ("01-01-2025", "31-12-2025")): g(f"corporate-sast-reg29?index=equities&from_date={f}&to_date={t}"); time.sleep(2)
d = [x for x in g("corporate-sast-reg29?index=equities&from_date=01-01-2026&to_date=15-12-2026") if re.search("president of india|government|ministry|life insurance corp", x["acquirerName"] or "", re.I)]
print("PROBE gov sast", len(d)); [print("PROBE gov", x["timestamp"], x["symbol"], x["acquirerName"][:60], x["acqSaleType"], x["acquisitionMode"], x["totAcqShare"], x["totSaleShare"], x["totAftShare"]) for x in d[:25]]
b = c.Session(impersonate="chrome124"); b.get("https://www.bseindia.com/corporates/Insider_Trading_new.aspx", timeout=30); BH = {"Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com"}
for u in ("InsiderTrade15/w?fromdt=20261201&todt=20261214&scripcode=", "InsiderTrade15New/w?fromdt=20261201&todt=20261214&scripcode=", "CorporatesInsiderTrading/w?fromdt=20261201&todt=20261214&scripcode=", "InsiderTrading/w?fromdt=20261201&todt=20261214&scripcode="):
    try: r = b.get("https://api.bseindia.com/BseIndiaAPI/api/" + u, headers=BH, timeout=40); print("PROBE bse", u[:30], r.status_code, len(r.text), r.text[:700].replace("\n", " "))
    except Exception as e: print("PROBE bse ERR", str(e)[:100])
for u in ("https://www.fpi.nsdl.co.in/web/Reports/Latest.aspx", "https://www.fpi.nsdl.co.in/Reports/Monthly.aspx", "https://www.fpi.nsdl.co.in/web/Reports/FPI_Fortnightly_Selection.aspx"):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", "", s.get(u, timeout=40).text))); print("PROBE nsdl", u[-35:], t[:1300])
x = s.get("https://www.fpi.nsdl.co.in/web/Reports/FPI_Fortnightly_Selection.aspx", timeout=40).text; print("PROBE fort", re.findall(r'value="([^"]*Fortnight[^"]*|~?/?[^"]*\.html?)"', x)[:6])
