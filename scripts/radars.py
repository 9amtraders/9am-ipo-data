#!/usr/bin/env python3
"""
Builds four radars from public filings into smartmoney/radars/*.json
  flows       FII vs DII: NSE provisional daily totals, NSDL confirmed foreign flows and sector data, named funds in bulk/block deals
  promoter    promoters' open-market buying and selling (SEBI insider-trading disclosures on NSE) and pledged shares
  government  stake changes by the Government of India and LIC (SEBI takeover-rule filings), government orders, PSU dividends
  consensus   which groups are net buyers or sellers of the same stock in the last 30 days
Run:  python scripts/radars.py          daily, after hni_radar.py and dii_radar.py
      python scripts/radars.py --seed   once: 10 years of filings
Nothing is estimated: a figure missing from the filings is left out. Educational data only.
"""
import bisect, csv, gzip, html, io, json, re, sys, time, zipfile, datetime as dt
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hni_radar as H, dii_radar as D
from curl_cffi import requests as cffi

ROOT = Path(__file__).resolve().parent.parent; SM = ROOT / "smartmoney"; RD = SM / "radars"; RD.mkdir(parents=True, exist_ok=True)
IST = D.IST; NOW = dt.datetime.now(IST); TODAY = NOW.date(); CR = 1e7; SEED = "--seed" in sys.argv; FROM = dt.date(2017, 1, 1)
iso = lambda x: x.isoformat(); P = dt.date.fromisoformat
S = None
def sess():
    global S
    S = cffi.Session(impersonate="chrome124"); S.get("https://www.nseindia.com/companies-listing/corporate-filings-insider-trading", timeout=30)
def nse(u):
    for i in range(4):
        try:
            if S is None or i: sess()
            r = S.get("https://www.nseindia.com/api/" + u, timeout=90, headers={"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"})
            j = r.json(); return j.get("data", []) if isinstance(j, dict) else j
        except Exception as e: err = e; time.sleep(5 + 5 * i)
    print("  NSE refused", u[:90], str(err)[:80]); return None
num = lambda x: D.num(re.sub(r"[^\d.\-]", "", str(x or "")) or None)
def day(s):
    m = re.match(r"\s*(\d{1,2})[- ]([A-Za-z]{3})[a-z]*[- ](\d{4})", str(s or "")); return D.pdate(f"{m[1]}-{m[2].title()}-{m[3]}") if m else D.pdate(str(s or "")[:10])
def load(n, default):
    f = RD / n
    if not f.exists(): return default
    return json.load(gzip.open(f, "rt")) if n.endswith(".gz") else json.loads(f.read_text())
def save(n, x):
    t = json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if n.endswith(".gz"):
        with gzip.GzipFile(RD / n, "wb", mtime=0) as g: g.write(t.encode())
    else: (RD / n).write_text(t)
def months(a, b):
    a = a.replace(day=1)
    while a <= b:
        n = (a + dt.timedelta(days=32)).replace(day=1); yield a, min(n - dt.timedelta(days=1), b); a = n
f_ = "{:%d-%m-%Y}".format
st = load("state.json.gz", {"mc": {}, "ca": {}, "apps": [], "pledge": {}, "flows": {}, "sect": {}})

# ------------------------------------------------ splits and bonuses (whole market, by year)
for y in (range(FROM.year, TODAY.year + 1) if SEED else [TODAY.year]):
    for a, b in ((1, 6), (7, 12)):
        d = nse(f"corporates-corporateActions?index=equities&from_date=01-{a:02d}-{y}&to_date={30 if b == 6 else 31}-{b:02d}-{y}")
        for x in d or []:
            sub = str(x.get("subject", "")).upper().replace(",", ""); ex = day(x.get("exDate")); s = x.get("symbol"); k = None
            m = D.SPLIT.search(sub)
            if m and float(m[1]) > 0 and float(m[2]) > 0 and m[1] != m[2]: k = float(m[2]) / float(m[1])
            else:
                m = D.BONUS.search(sub)
                if m and int(m[1]): k = int(m[2]) / (int(m[1]) + int(m[2]))
            if k and ex and [ex, k] not in st["ca"].setdefault(s, []): st["ca"][s].append([ex, k])
        if y == TODAY.year: st["div"] = [[day(x["exDate"]), x["symbol"], x["comp"], x["subject"].strip()] for x in (d or []) if "DIVIDEND" in x.get("subject", "").upper()] + (st.get("div", []) if b == 12 else [])
st["ca"] = {k: v for k, v in st["ca"].items() if v}
def fac(s, d):
    f = 1.0
    for ex, k in st["ca"].get(s, []):
        if d < ex <= iso(TODAY): f *= k
    return f

# ------------------------------------------------ prices
PD, bh = H.latest_bhav(TODAY); now = {s: c for s, (c, _) in bh.items()}
for _ in range(4):
    if len(now) > 1000: break
    time.sleep(45); PD, bh = H.latest_bhav(TODAY); now = {s: c for s, (c, _) in bh.items()}
print("prices", PD, len(now))
if len(now) <= 1000: sys.exit("NSE's price file could not be read; nothing was changed, the pages keep their last good numbers")
idx = [(r["d"], float(r["c"])) for r in csv.DictReader(open(SM / "hni" / "nifty500.csv"))]; ID = [d for d, _ in idx]
iat = lambda d: idx[max(0, bisect.bisect_right(ID, d) - 1)][1]
def closes_on(d):
    """All NSE closes on d or the last trading day before it (old and new file formats)."""
    for k in range(8):
        x = d - dt.timedelta(days=k)
        if x.weekday() > 4: continue
        for u in ([H.BHAV_URL.format(d=x)] if x >= dt.date(2024, 1, 15) else [f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{x:%Y}/{x:%b}/cm{x:%d%b%Y}bhav.csv.zip".replace(f"{x:%b}", f"{x:%b}".upper())]):
            raw = H.fetch(u, tries=2 if k else 1)
            if not raw: continue
            try: z = zipfile.ZipFile(io.BytesIO(raw)); rows = csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode("utf-8", "ignore")))
            except Exception: continue
            o = {}
            for r in rows:
                s = (r.get("TckrSymb") or r.get("SYMBOL") or "").strip(); e = (r.get("SctySrs") or r.get("SERIES") or "").strip(); c = D.num(r.get("ClsPric") or r.get("CLOSE"))
                if s and c and e in ("EQ", "BE", "BZ", "SM", "ST", "SZ") and s not in o: o[s] = c
            if o: return iso(x), o
    return None, {}

# ------------------------------------------------ promoter trades
PL = load("promoter_ledger.json.gz", []); seen = {(r[0], r[1], r[3], r[4], r[5]) for r in PL}; n0 = len(PL)
def addp(d, s, n, w, buy, q, v, post):
    w = re.sub(r"\s+", " ", html.unescape(str(w or ""))).strip(); k = (d, s, w, int(buy), int(q or 0)); n = html.unescape(n or s or "")
    if d and d >= "2016-06" and s and q and q > 0 and k not in seen and d <= iso(TODAY): seen.add(k); PL.append([d, s, n, w, int(buy), int(q), round((v or 0) / CR, 4), post])
MARKET = re.compile(r"(?i)market (purchase|sale)|block|bulk|open market|offer for sale|\bofs\b"); MODES = Counter()
isprom = lambda c: str(c or "").lower().startswith("promoter")
if SEED:
    for a, b in months(FROM, dt.date(2026, 5, 31)):
        for x in nse(f"corporates-pit?index=equities&from_date={f_(a)}&to_date={f_(b)}") or []:
            if isprom(x["personCategory"]): MODES[x["acqMode"], x["tdpTransactionType"]] += 1
            if isprom(x["personCategory"]) and x["secType"] == "Equity Shares" and MARKET.search(x["acqMode"] or "") and x["tdpTransactionType"] in ("Buy", "Sell"):
                a_ = day(x["acqtoDt"]); f0 = day(x["date"]); a_ = a_ if a_ and f0 and abs((P(a_) - P(f0)).days) < 400 else f0
                addp(a_, x["symbol"], x["company"], x["acqName"], x["tdpTransactionType"] == "Buy", num(x["secAcq"]), num(x["secVal"]), num(x["afterAcqSharesPer"]))
        time.sleep(.8)
    print("promoter trades from the old feed", len(PL))
apps = set(st["apps"]); start = dt.date(2026, 4, 15) if SEED else TODAY - dt.timedelta(days=10); todo = []
for a, b in months(start, TODAY) if SEED else [(start, TODAY)]:
    todo += [x for x in nse(f"corporates-pit-gg?index=equities&from_date={f_(max(a, start))}&to_date={f_(b)}") or [] if (SEED or x["appId"] + x["xmlFileName"][-12:] not in apps) and "7 (2)" in x["regulation"]]
def xml(x):
    for i in range(3):
        try: r = cffi.get(x["xmlFileName"], impersonate="chrome124", timeout=30); assert r.status_code == 200; return x, r.text
        except Exception: time.sleep(2 + 2 * i)
    return x, None
bad = 0
with ThreadPoolExecutor(5) as ex:
    for x, t in ex.map(xml, todo):
        if not t: bad += 1; print("  unreadable", x["symbol"], x["broadcastDateTime"], x["xmlFileName"][-70:]) if bad < 6 else None; continue
        apps.add(x["appId"] + x["xmlFileName"][-12:]); by = defaultdict(dict)
        for tag, ctx, val in re.findall(r"<in-bse-co:(\w+) contextRef=\"(Disclosure\d+)\"[^>]*>([^<]*)<", t): by[ctx][tag] = val.strip()
        for v in by.values():
            m = v.get("ModeOfAcquisitionOrDisposal")
            ty = v.get("SecuritiesAcquiredOrDisposedTransactionType")
            if isprom(v.get("CategoryOfPerson")): MODES["new", m, ty] += 1
            if isprom(v.get("CategoryOfPerson")) and v.get("TypeOfInstrument", "").startswith("Equity") and MARKET.search(m or "") and ty in ("Buy", "Sell"):
                po = num(v.get("SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding"))
                addp(v.get("DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate"), x["symbol"], x["companyName"], v.get("NameOfThePerson"), ty == "Buy",
                     num(v.get("SecuritiesAcquiredOrDisposedNumberOfSecurity")), num(v.get("SecuritiesAcquiredOrDisposedValueOfSecurity")), round(po * 100, 2) if po is not None else None)
st["apps"] = sorted(apps)[-9000:]; PL = [[r[0], r[1], html.unescape(r[2] or r[1]), html.unescape(r[3] or "")] + r[4:] for r in PL if r[0] >= "2016-06"]; PL.sort(key=lambda r: (r[0], r[1])); print("modes", MODES.most_common(26)); save("promoter_ledger.json.gz", PL); save("state.json.gz", st); print("promoter ledger", len(PL), "new", len(PL) - n0, "filings read", len(todo), "unreadable", bad)

# ------------------------------------------------ government and LIC stake changes
GL = load("government_ledger.json.gz", []); gs = {tuple(r[:2] + r[3:5] + [r[6]]) for r in GL}; g0 = len(GL)
for a, b in (months(FROM, TODAY) if SEED else [(TODAY - dt.timedelta(days=20), TODAY)]):
    for x in nse(f"corporate-sast-reg29?index=equities&from_date={f_(a)}&to_date={f_(b)}") or []:
        w = re.sub(r"\s+", " ", x.get("acquirerName") or ""); who = "Government of India" if re.search(r"president of india", w, re.I) else "LIC" if re.search(r"life insurance corporation", w, re.I) else None
        t = x.get("acqSaleType"); d = day((x.get("acquirerDate") or "").split(" to ")[-1]) or day(x["timestamp"])
        if not who or t not in ("Sale", "Acquisition") or not d: continue
        if d > iso(TODAY) or d < "2016": d = day(x["timestamp"])
        post = num(x.get("totAftShare")); r = [d, x["symbol"], html.unescape(x.get("company") or x["symbol"]), who, int(t == "Acquisition"), num(x.get("totAcqShare") if t == "Acquisition" else x.get("totSaleShare")), post, x.get("acquisitionMode") or "", x.get("attachement") or ""]
        k = tuple(r[:2] + r[3:5] + [r[6]])
        if k not in gs: gs.add(k); GL.append(r)
    if SEED: time.sleep(.6)
GL.sort(key=lambda r: (r[0], r[1])); print("government ledger", len(GL), "new", len(GL) - g0)

# month-end closes for every month with a filing
need = defaultdict(set)
for r in PL: need[r[0][:7]].add(r[1])
for r in GL: need[r[0][:7]].add(r[1])
for m in sorted(need):
    e = (P(m + "-01") + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    if e >= TODAY: continue
    have = st["mc"].get(m)
    if have and not (need[m] - set(have["c"]) - set(have.get("x", []))): continue
    d, c = closes_on(e)
    if c: st["mc"][m] = {"d": d, "c": {s: c[s] for s in need[m] if s in c}, "x": sorted(s for s in need[m] if s not in c)}
print("months priced", len(st["mc"]))
def since(s, m):
    """Return since the end of month m, and the same for the Nifty 500; only for months that ended 30+ days ago."""
    x = st["mc"].get(m)
    if not x or s not in x["c"] or s not in now or (TODAY - P(x["d"])).days < 30: return None
    a = x["c"][s] * fac(s, x["d"]); r = now[s] / a - 1
    return (r, idx[-1][1] / iat(x["d"]) - 1) if -0.995 < r < 100 else None
def fixv(s, m, q, v):
    """Filed values are sometimes typed in the wrong unit: if the implied price is far from the market price, use the market price."""
    x = st["mc"].get(m); ref = (x["c"].get(s) if x else None) or now.get(s)
    return v if not ref or (v and .5 < v * CR / q / ref < 2) else q * ref / CR

# ------------------------------------------------ promoter radar
g = defaultdict(lambda: [0.0, 0, set(), ""])
for d, s, n, w, b, q, v, po in PL:
    if s not in now: continue
    x = g[(s, d[:7], b)]; x[0] += fixv(s, d[:7], q, v); x[1] += q; x[2].add(w.upper()); x[3] = n
co = defaultdict(list)
for (s, m, b), (v, q, w, n) in g.items(): r = since(s, m); co[s].append([m, b, round(v, 2), r and round(r[0] * 100, 1), r and r[0] > r[1], len(w)])
def grade(L):
    B = [x for x in L if x[1] and x[3] is not None]; inv = sum(x[2] for x in B)
    if len(B) < 3 or inv < 1: return 5, None, len(B), None
    hit = round(100 * sum(x[4] for x in B) / len(B)); ret = sum(x[2] * x[3] for x in B) / inv
    return (1 if hit >= 60 else 2 if hit >= 40 else 3 if ret > 0 else 4), hit, len(B), round(ret, 1)
GR = {s: grade(L) for s, L in co.items()}
allb = [(x[3], x[4]) for L in co.values() for x in L if x[1] and x[3] is not None and x[2] >= .1]; alls = [(x[3], x[4]) for L in co.values() for x in L if not x[1] and x[3] is not None and x[2] >= .1]
les = lambda L: {"n": len(L), "beat": round(100 * sum(b for _, b in L) / len(L)), "med": round(median(r for r, _ in L), 1)} if L else None
cut = iso(TODAY - dt.timedelta(days=45)); R = defaultdict(list)
for r in PL:
    if r[0] >= cut and r[1] in now: R[(r[1], r[4])].append(r)
def nice(n): return re.sub(r"(?i)\s*\b(limited|ltd\.?)\s*$", "", n).strip().title() if n.isupper() or n.islower() else re.sub(r"(?i)\s*\b(limited|ltd\.?)\s*$", "", n).strip()
mv = []
for (s, b), L in R.items():
    q = sum(r[5] for r in L); v = sum(fixv(s, r[0][:7], r[5], r[6]) for r in L); pr = defaultdict(float)
    for r in L: pr[H.nice(r[3])] += r[5]
    avg = v * CR / q * fac(s, min(r[0] for r in L)); t, hit, nb, ret = GR[s]
    mv.append({"s": s, "n": nice(L[0][2]), "b": b, "d": max(r[0] for r in L), "d0": min(r[0] for r in L), "v": round(v, 2), "q": q, "p": round(avg, 2), "now": now[s], "ch": (lambda z: z if abs(z) < 100 else None)(round(100 * (now[s] / avg - 1), 1)),
               "who": [k for k, _ in sorted(pr.items(), key=lambda z: -z[1])][:5], "np": len(pr), "tr": t, "hit": hit, "nb": nb, "ret": ret, "days": len({r[0] for r in L}),
               "h": [x[:5] for x in sorted(co[s], reverse=True)[:14]]})
mv.sort(key=lambda x: -x["v"])
pl = nse("corporate-pledgedata?index=equities") or []; norm = lambda n: re.sub(r"[^a-z0-9]", "", re.sub(r"(?i)\b(limited|ltd|the|india)\b", "", n).lower())
names = {}
for n in ("ind_niftytotalmarket_list",):
    raw = H.fetch(f"https://nsearchives.nseindia.com/content/indices/{n}.csv")
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))) if raw else []: names[norm(r["Company Name"])] = (r["Symbol"], r["Company Name"])
pled = []
for x in pl:
    k = names.get(norm(x["comName"])); pc = num(x["percPromoterShares"]); q = day(x["shp"])
    if not k or pc is None or not q or (TODAY - P(q)).days > 200: continue
    h = st["pledge"].setdefault(k[0], [])
    if not h or h[-1][0] != q: h.append([q, pc])
    else: h[-1][1] = pc
    if pc >= 25: pled.append({"s": k[0], "n": nice(k[1]), "pc": round(pc, 1), "tot": num(x["percTotShares"]), "hold": num(x["percPromoterHolding"]), "q": q, "prev": h[-2][1] if len(h) > 1 else None})
pled.sort(key=lambda x: -x["pc"])
T = {1: "Their buying has beaten the market", 2: "Hit-and-miss buyers", 3: "Stock rose, but mostly lagged", 4: "Buying that lost money", 5: "Too few past buys to grade"}
stamp = NOW.strftime("%Y-%m-%d %H:%M IST")
save("promoter.json", {"updated": stamp, "price": PD, "last": max(r[0] for r in PL), "since": PL[0][0], "n": len(PL), "cos": len(co), "tiers": {k: [v, sum(1 for x in GR.values() if x[0] == k)] for k, v in T.items()},
     "les": {"buy": les(allb), "sell": les(alls)}, "moves": mv, "pledge": pled[:25], "np": len(pled),
     "best": sorted(({"s": s, "n": nice(next(r[2] for r in reversed(PL) if r[1] == s)), "hit": x[1], "nb": x[2], "ret": x[3]} for s, x in GR.items() if x[0] == 1 and x[2] >= 8), key=lambda z: (-z["hit"], -z["nb"]))[:12]})

# ------------------------------------------------ flows
fl = json.loads((SM / "dii/flows.json").read_text())["days"]
def rows(u):
    try: t = cffi.get(u, impersonate="chrome124", timeout=60).text
    except Exception as e: print("  NSDL", u[-40:], str(e)[:60]); return []
    return [[re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", c)).strip() for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", t)]
neg = lambda x: (lambda v: -abs(v) if "(" in x and v is not None else v)(num(x.replace("(", "").replace(")", "")))
for x in rows("https://www.fpi.nsdl.co.in/Reports/Monthly.aspx"):
    if len(x) >= 7 and x[1:3] == ["Equity", "Stock Exchange"] and day(x[0]) and neg(x[5]) is not None: st["flows"][day(x[0])] = neg(x[5])
yr = [[x[0].replace("*", "").strip(), num(x[1])] for x in rows("https://www.fpi.nsdl.co.in/web/Reports/Yearwise.aspx?RptType=5") if x and re.match(r"\d{4}-\d\d", x[0])][-8:] or st.get("yr", []); st["yr"] = yr
sel = cffi.get("https://www.fpi.nsdl.co.in/web/Reports/FPI_Fortnightly_Selection.aspx", impersonate="chrome124", timeout=60).text
for u in re.findall(r'value="~?(/StaticReports/[^"]+\.html?)"', sel)[:24 if SEED else 2]:
    m = re.search(r"_([A-Za-z]{3})[a-z]*(\d\d)(\d{4})", u); k = day(f"{m[2]}-{m[1].title()}-{m[3]}") if m else None
    if not k or k in st["sect"]: continue
    o = {html.unescape(x[1]): [num(x[50]), num(x[74])] for x in rows("https://www.fpi.nsdl.co.in/web" + u) if len(x) == 98 and x[0].isdigit() and num(x[50]) is not None}
    if len(o) > 15: st["sect"][k] = o
st["sect"] = {k: {html.unescape(n): v for n, v in o.items()} for k, o in st["sect"].items()}; sk = sorted(st["sect"]); dj = json.loads((SM / "deals.json").read_text())
js = (ROOT / "widget/smart-money.js").read_text(); rx = {k: re.compile(re.search(r"\n " + k + r":/(.*?)/,?\n", js)[1]) for k in ("fii", "hft", "star")}
def side(c):
    c = c.upper()
    if D.house_of(c): return "DII"
    if rx["hft"].search(c) or rx["star"].search(c): return None
    return "FII" if rx["fii"].search(c) else None
OWN = defaultdict(set)
for r in PL: OWN[r[1]].add(H.clean(r[3]))
ORGW = set("INVESTMENT INVESTMENTS HOLDING HOLDINGS CAPITAL MAURITIUS SINGAPORE FUND FUNDS TRUST PRIVATE PARTNERS GLOBAL ASIA INTERNATIONAL COMPANY LLP GROUP VENTURES FINANCE SERVICES ENTERPRISE INDUSTRIAL SECURITIES EQUITY OPPORTUNITIES MASTER MARKETS MARKET EMERGING FINANCIAL SMALLCAP WORLD BANK CORPORATION TECHNOLOGIES STEEL POWER CEMENT HEALTHCARE PHARMA HOTELS FOODS ENERGY GENERAL NATIONAL FIRST STAR ROYAL".split())
ww = lambda c: {w for w in H.words(c) if w not in ORGW}
def owner(s, n, c):
    """True if this client is the company's own promoter (or a family member or group firm), so it is not counted as an outside investor."""
    c = H.clean(c); w = ww(c)
    return c in OWN[s] or bool(w & {z for z in ww(n) if len(z) >= 5}) or any(len(w & ww(o)) >= (1 if len(ww(o)) == 1 or len(w) == 1 else 2) for o in OWN[s]) or bool(re.search(r"\bBCP\b.*\bTOPCO\b", c))
ND = [(x["d"], x["s"], x.get("n") or x["s"], k, x["c"], x["b"], x["q"] * x["p"] / CR, x["p"]) for x in dj["deals"] for k in [side(x["c"])] if k and (k == "DII" or not owner(x["s"], x.get("n") or "", x["c"]))]
bt = defaultdict(lambda: {"FII": 0.0, "DII": 0.0, "n": "", "d": "", "f": defaultdict(float), "pv": 0.0, "v": 0.0})
for d, s, n, k, c, b, v, p in ND:
    x = bt[s]; x[k] += v if b else -v; x["n"] = n; x["d"] = max(x["d"], d); x["f"][(k, H.nice(H.clean(c)))] += v if b else -v; x["pv"] += v * p * fac(s, d); x["v"] += v
B = []
for s, x in bt.items():
    p = x["pv"] / x["v"] if x["v"] else None
    B.append({"s": s, "n": nice(x["n"]), "f": round(x["FII"], 1), "di": round(x["DII"], 1), "d": x["d"], "p": p and round(p, 2), "now": now.get(s), "ch": round(100 * (now[s] / p - 1), 1) if p and s in now else None,
              "who": [[k, c, round(v, 1)] for (k, c), v in sorted(x["f"].items(), key=lambda z: -abs(z[1]))[:8] if abs(v) >= .05]})
clash = sorted((x for x in B if x["f"] * x["di"] < 0 and min(abs(x["f"]), abs(x["di"])) >= 5), key=lambda x: -min(abs(x["f"]), abs(x["di"])))
score = {"FII": 0, "DII": 0}
for x in clash:
    if x["ch"] is not None and (TODAY - P(x["d"])).days >= 7: score["FII" if (x["f"] > 0) == (x["ch"] > 0) else "DII"] += 1
save("flows.json", {"updated": stamp, "price": PD, "sum": D.flow_summary(fl), "days": fl[-60:], "fpi": sorted(st["flows"].items())[-60:], "yr": yr, "from": min(dj["dates"]), "to": max(dj["dates"]),
     "clash": clash[:20], "score": score, "fb": sorted((x for x in B if x["f"] > 0), key=lambda x: -x["f"])[:12], "fs": sorted((x for x in B if x["f"] < 0), key=lambda x: x["f"])[:12],
     "db": sorted((x for x in B if x["di"] > 0), key=lambda x: -x["di"])[:12], "ds": sorted((x for x in B if x["di"] < 0), key=lambda x: x["di"])[:12],
     "sect": {"k": sk[-6:], "r": sorted(([n, [st["sect"][k].get(n, [None])[0] for k in sk[-6:]], st["sect"][sk[-1]][n][1]] for n in st["sect"][sk[-1]]), key=lambda z: -(z[1][-1] or 0))} if sk else None})

# ------------------------------------------------ government radar
PSU = set("HUDCO IRFC IREDA RVNL IRCON RITES NBCC NLCINDIA SJVN NHPC MAZDOCK COCHINSHIP GRSE BDL BEML MIDHANI RAILTEL IRCTC CONCOR HINDCOPPER NATIONALUM MOIL KIOCL ENGINERSIN OIL MRPL CHENNPETRO LICI GICRE NIACL HAL BEL BHEL NTPC ONGC COALINDIA POWERGRID IOC BPCL HINDPETRO GAIL SAIL NMDC PFC RECLTD SBIN PNB CANBK BANKBARODA UNIONBANK INDIANB BANKINDIA".split())
for n in ("ind_niftypselist", "ind_niftypsubanklist", "ind_niftycpselist"):
    raw = H.fetch(f"https://nsearchives.nseindia.com/content/indices/{n}.csv")
    if raw: PSU |= {r["Symbol"] for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))}
rec = {}
for who, b, lab in (("Government of India", 0, "Government sold a stake"), ("Government of India", 1, "Government raised its stake"), ("LIC", 1, "LIC raised its stake"), ("LIC", 0, "LIC cut its stake")):
    L, sn = [], set()
    for r in GL:
        if r[3] == who and r[4] == b and (r[1], r[0][:7]) not in sn:
            sn.add((r[1], r[0][:7])); z = since(r[1], r[0][:7])
            if z: L.append((round(z[0] * 100, 1), z[0] > z[1]))
    rec[lab] = les(L)
prev = {}
for r in GL:
    k = (r[1], r[3])
    if r[5] is None and r[6] is not None and prev.get(k) is not None and (prev[k] - r[6] > 0) == (r[4] == 0): r[5] = round(abs(prev[k] - r[6]), 2)
    if r[6] is not None: prev[k] = r[6]
def gm(r):
    s = r[1]; m = r[0][:7]; x = st["mc"].get(m); p0 = x["c"].get(s) if x else None
    return {"d": r[0], "s": s, "n": nice(r[2]), "who": r[3], "b": r[4], "pct": r[5], "post": r[6], "now": now.get(s), "ch": round(100 * (now[s] / (p0 * fac(s, x["d"])) - 1), 1) if p0 and s in now else None, "psu": s in PSU,
            "h": [[q[0], q[3], q[4], q[5], q[6]] for q in reversed(GL) if q[1] == s][:10]}
gcut = iso(TODAY - dt.timedelta(days=365)); gv = [gm(r) for r in reversed(GL) if r[3] == "Government of India" and r[0] >= gcut]; lic = [gm(r) for r in reversed(GL) if r[3] == "LIC" and r[0] >= iso(TODAY - dt.timedelta(days=180))]
od = json.loads((ROOT / "orders/orders.json").read_text()); oc = iso(TODAY - dt.timedelta(days=30))
go = [{"d": o["d"], "s": o.get("s") or o["n"], "n": nice(o["n"]), "v": o["v"], "mc": round(100 * o["v"] / od["mcap"][o["c"]], 1) if od["mcap"].get(o["c"]) else None, "cl": o.get("cl") or "", "psu": (o.get("s") or "") in PSU, "u": o.get("u", "")} for o in od["orders"] if o["d"] >= oc and o["ct"] == "govt" and o["v"] >= 10]
go.sort(key=lambda x: -x["v"])
dv = sorted({tuple(x) for x in st.get("div", []) if x[1] in PSU and x[0] and iso(TODAY - dt.timedelta(days=45)) <= x[0]}, reverse=True)
save("government.json", {"updated": stamp, "price": PD, "last": GL[-1][0] if GL else None, "since": GL[0][0] if GL else None, "n": len(GL), "rec": rec, "gov": gv[:40], "lic": lic[:60], "orders": go[:30], "no": len(go), "ov": round(sum(x["v"] for x in go)), "div": dv[:20], "psu": len(PSU)})

# ------------------------------------------------ consensus
W = 30; wc = iso(TODAY - dt.timedelta(days=W)); C = defaultdict(lambda: {"n": "", "g": defaultdict(float), "t": defaultdict(set)})
def hit(s, n, k, v, who): x = C[s]; x["n"] = x["n"] or n; x["g"][k] += v; x["t"][k].add(who)
for d, s, n, k, c, b, v, p in ND:
    if d >= wc and k == "FII": hit(s, n, k, v if b else -v, H.nice(H.clean(c)))
for r in json.loads((SM / "dii/radar.json").read_text())["recent"]:
    if r["d"] >= wc: hit(r["s"], r["n"], "DII", r["v"] if r["b"] else -r["v"], r["nm"])
for r in json.loads((SM / "hni/radar.json").read_text())["recent"]:
    if r["d"] >= wc and not r.get("tx") and not r.get("i") and "nrsgvcc" not in r["nm"].lower() and not owner(r["s"], r["n"], r["nm"]): hit(r["s"], r["n"], "HNI", r["v"] if r["b"] else -r["v"], r["nm"])
for r in PL:
    if r[0] >= wc and r[1] in now and "PRESIDENT OF INDIA" not in r[3].upper(): hit(r[1], r[2], "Promoter", (1 if r[4] else -1) * fixv(r[1], r[0][:7], r[5], r[6]), H.nice(r[3]))
# owners' bulk/block deals whose insider filing is missing or unreadable
filed = {(r[1], r[4]) for r in PL if r[0] >= wc}
for x in dj["deals"]:
    if x["d"] >= wc and (x["s"], int(x["b"])) not in filed and side(x["c"]) != "DII" and owner(x["s"], x.get("n") or "", x["c"]):
        hit(x["s"], x.get("n") or x["s"], "Promoter", (1 if x["b"] else -1) * x["q"] * x["p"] / CR, H.nice(H.clean(x["c"]))); print("owner deal without a filing", x["d"], x["s"], x["c"], x["b"])
gset = {}
for r in gv:
    if r["d"] >= wc: gset[r["s"]] = (r["n"], 1 if r["b"] else -1, f"stake {'up' if r['b'] else 'down'} to {r['post']}%")
for o in go:
    if o["d"] >= wc and (o["mc"] or 0) >= 5 and o["s"] not in gset: gset[o["s"]] = (o["n"], 1, f"order worth {o['mc']}% of its market value")
for s, (n, b, w) in gset.items(): C[s]["n"] = C[s]["n"] or n; C[s]["g"]["Government"] = b * 999; C[s]["t"]["Government"].add(w)
out = []
for s, x in C.items():
    gg = {k: (1 if v > 0 else -1) for k, v in x["g"].items() if k == "Government" or abs(v) >= 1}; up = sum(v > 0 for v in gg.values()); dn = len(gg) - up
    if s not in now or len(gg) < 2: continue
    w = iso(TODAY - dt.timedelta(days=W)); out.append({"s": s, "n": nice(x["n"]), "up": up, "dn": dn, "g": {k: [v, None if k == "Government" else round(x["g"][k], 1), sorted(x["t"][k])[:4], len(x["t"][k])] for k, v in gg.items()}, "now": now[s], "net": round(sum(v for k, v in x["g"].items() if k != "Government"), 1)})
key = lambda x: (-max(x["up"], x["dn"]), -abs(x["net"]))
save("consensus.json", {"updated": stamp, "price": PD, "from": wc, "buy": sorted((x for x in out if x["up"] >= 2 and not x["dn"]), key=key)[:30], "sell": sorted((x for x in out if x["dn"] >= 2 and not x["up"]), key=key)[:30],
     "mix": sorted((x for x in out if x["up"] and x["dn"]), key=key)[:30], "seen": len(C)})
save("promoter_ledger.json.gz", PL); save("government_ledger.json.gz", GL); save("state.json.gz", st)
print("RADARS promoter moves", len(mv), "tiers", {k: sum(1 for x in GR.values() if x[0] == k) for k in T}, "lessons", les(allb), les(alls), "| pledges", len(pled), "| clash", len(clash), score, "| gov", len(gv), len(lic), len(go), len(dv), rec, "| consensus", [len([x for x in out if x['up']>=2 and not x['dn']]), len([x for x in out if x['dn']>=2 and not x['up']]), len([x for x in out if x['up'] and x['dn']])], "| fpi days", len(st["flows"]), "sect", sk[-2:])
