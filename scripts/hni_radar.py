#!/usr/bin/env python3
"""
HNI Radar — daily builder (stdlib only)
---------------------------------------
Keeps a 10-year ledger of every NSE bulk/block deal made by an individual (HNI),
adds the newest deals from smartmoney/deals.json, grades every HNI into Tier 1-5
on their past record, and writes the small JSON files the HNI Radar page reads.

Inputs
  smartmoney/hni/ledger.csv.gz   all HNI deals since Dec 2017 (seeded once, grows daily)
  smartmoney/hni/state.json      last close per stock + splits/bonuses seen since the seed
  smartmoney/hni/nifty500.csv    Nifty 500 daily closes (benchmark)
  smartmoney/deals.json          rolling NSE bulk/block deals (built by build_smart_money.py)
Outputs
  smartmoney/hni/radar.json              recent deals, spotlights, most-held stocks
  smartmoney/hni/people/<x>.json         full history per HNI (sharded by first letter)
  smartmoney/hni/stocks/<x>.json         HNI holders and deals per stock (sharded)

Tiers (HNIs with 3+ different stocks and Rs 5 crore+ put in, priced positions only)
  1 Consistent winners  beat the Nifty 500 and made money on >= 60% of their stocks
  2 Big hits, many misses  beat the Nifty 500, but lost on more than 40% of their stocks
  3 Made money, lagged the index
  4 Lost money
  5 Not enough history yet (fewer than 3 stocks or under Rs 5 crore)
Educational data only. Not a buy/sell recommendation.
"""
import bisect, csv, gzip, io, json, os, re, sys, time, zipfile, datetime as dt
import urllib.request, http.cookiejar
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HD = ROOT / "smartmoney" / "hni"
LEDGER, STATE, IDX = HD / "ledger.csv.gz", HD / "state.json", HD / "nifty500.csv"
DEALS = ROOT / "smartmoney" / "deals.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
RECENT_DAYS = 30
CR = 1e7
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
           "Accept": "*/*", "Referer": "https://www.nseindia.com/"}
BHAV_URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
INDEX_URL = "https://nsearchives.nseindia.com/content/indices/ind_close_all_{d:%d%m%Y}.csv"
BSE_DEALS = "https://api.bseindia.com/BseIndiaAPI/api/BulkDealData_ng/w?DealType={t}&sc_code=&FDate={a:%d/%m/%Y}&TDate={b:%d/%m/%Y}"
BSE_BHAV = "https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{d:%Y%m%d}_F_0000.CSV"
NSE_HOME = "https://www.nseindia.com/reports/asm"
NSE_SURV = {"ASM": "https://www.nseindia.com/api/reportASM", "GSM": "https://www.nseindia.com/api/reportGSM"}
TRACK = HD / "track.json"
HIST_RAW = HD / "hist_raw.json.gz"  # weekly closes per stock for charts (raw, in the share terms of the day they were stored)
STUDY = HD / "study.csv.gz"         # 10-year study: every priced HNI buy 2017-2026 with its 1- and 3-year result
SECMASTER = HD / "secmaster.csv"    # NSE symbol <-> BSE code, sector (Value Research export, Sep 2026)
MCAP_URL = "https://api.bseindia.com/BseIndiaAPI/api/StockTrading/w?flag=&quotetype=EQ&scripcode={code}"
MCAP_PER_RUN = 300                  # BSE look-ups per evening; shares are cached for 60 days
LAUNCH = "2026-12-04"      # the radar went live; its own track record counts picks from this day
WK52_URL = "https://nsearchives.nseindia.com/content/CM_52_wk_High_low_{d:%d%m%Y}.csv"

# ---------- who counts as an HNI (same rules as the "Chasing HNIs" book) ----------
ENT = (r"\b(LIMITED|LTD|LLP|PVT|PRIVATE|FUND|FUNDS|CAPITAL|SECURITIES|SECURITY|BROKING|BROKERS|TRUST|BANK|INSURANCE|ASSET|ASSETS|"
       r"MANAGEMENT|INVESTMENT|INVESTMENTS|INVESTORS|FINANCE|FINANCIAL|FINVEST|FINSERV|FINCAP|VENTURES|VENTURE|PARTNERS|ADVISORS|"
       r"ADVISERS|HOLDINGS|HOLDING|ENTERPRISES|ENTERPRISE|CORPORATION|CORP|COMPANY|CO|INC|PLC|SA|AG|GMBH|PTE|MUTUAL|SCHEME|MASTER|"
       r"OPPORTUNITIES|OPPORTUNITY|EQUITY|EQUITIES|TRADING|TRADERS|TRADE|SHARES|SHARE|STOCK|STOCKS|INTERNATIONAL|GLOBAL|INDUSTRIES|"
       r"INFRA|SERVICES|SOLUTIONS|TECHNOLOGIES|TECHNOLOGY|TECH|AIF|ICAV|LP|FOUNDATION|SOCIETY|ASSOCIATES|CONSULTANTS|CONSULTANCY|"
       r"COMMODITIES|MARKETS|MARKET|FIRM|GROUP|PORTFOLIO|WEALTH|ADVISORY|RESEARCH|INVESTCORP|GROWTH|VALUE|STRATEGIES|STRATEGY|"
       r"OFFSHORE|MAURITIUS|SINGAPORE|LIFE|GENERAL|MERCANTILE|EXPORTS|IMPORTS|ESTATE|REALTY|INFRASTRUCTURE|PROJECTS|TRADELINK|"
       r"DEALERS|DEALCOMM|COMMERCIAL|AGENCIES|SYNDICATE|TRADEX|IMPEX|OVERSEAS|SYSTEMS|CREDIT|LEASING|INVEST|FINLEASE|MONEY|SPV|"
       r"DESIGNATED|FPI|BHD|NV|BV|PARTNERSHIP|ALPHA|HEDGE|SICAV|UCITS|DAC|LIMITE|SOCIEDAD|ORGANISATION|ORGANIZATION|INDIA|BHARAT|"
       r"TRADEWING|TRADECORP|TOSCA|NOMURA|GEMASIA|OKOWORLD|MF|EQUIBIZ|RECOVERY|DRT|CMDB|TRADEWINGS|FINSTOCK|EQUIFIN|MERCHANTS|"
       r"CORPORATE|MULTITRADE|COMTRADE|FINCORP|INFOTECH|TRADECOM|FISCAL|DEVELOPERS|BUILDERS|PROPERTIES|EXIM|AGRO|TEXTILES|CHEMICALS|"
       r"PHARMA|MOTORS|STEEL|POWER|ENERGY|LOGISTICS|MEDIA|ENTERTAINMENT|HOSPITALITY|HOTELS|FARMS|EDUCATION|WORLD|UNIVERSE|NEXT|PRO|"
       r"PLUS|GENERALE|PARIBAS|ARBITRAGE|ODI|SUPER|ASIENFOND|SE|ETF|PRIVATELIMITED|PVTLTD|GEMS|NOMINEES|NOMINEE|CUSTODIAN|SMALLCAP|"
       r"MIDCAP|ACCOUNT|A C|AC|CLIENT|POOL|INVESTMENTFUND|PENSION|ENDOWMENT|UNIVERSITY|COLLEGE|GOVERNMENT|GOVT|AUTHORITY|BOARD|"
       r"COUNCIL|FONDS|FONDEN|KAPITAL|AKTIEN|ASIA|EMERGING|PACIFIC|ASSURANCE|REINSURANCE|DMCC|FZE|FZC|LLC|PJSC|QIA|ADIA|GIC|NORGES|"
       r"ABU|DHABI|LVF|VALUEQUEST|CONVICTION|ARBITRAGEUR|NA|KG|SPA|AB|ASA|OY|AS|SAS|MORGAN|STANLEY|FRANCE|DES|BUNDES|RETIREMENT|"
       r"STICHTING|NORDEA|VANGUARD|ISHARES|BLACKROCK|FIDELITY|GOLDMAN|SACHS|CITIGROUP|JPMORGAN|UBS|HSBC|BARCLAYS|MACQUARIE|CLSA|"
       r"JANE|STREET|OPTIVER|CITADEL|TOWER|VIRTU|IMC|COMMODITY|JALIYAN|COMMOSALES)\b")
NOTPERSON = re.compile(r"FONDS|FUND|COMMOSALES|TRADING|VENTURES|^NRSGVCC$|ENTERPRISE|INVEST|CAPITAL|HOLDING|FINVEST|SECURITIES|IMPEX|EXPORTS|INFRA")
ALIAS = [("Rakesh & Rekha Jhunjhunwala", r"JHUNJHUNWALA"),
         ("Radhakishan & Gopikishan Damani", r"DAMANI RADHAKISHAN|DAMANI GOPIKISHAN|RADHAKISHAN SHIVKISHAN DAMANI|RADHAKISHAN DAMANI|GOPIKISHAN|SHRIKANTADEVI"),
         ("Ashish Kacholia", r"KACHOLIA"), ("Madhuri & Madhusudan Kela", r"MADHURI.*KELA|MADHUSUDAN KELA|KELA MADHU"),
         ("Vijay Kedia", r"KEDIA VIJAY|VIJAY KEDIA"), ("Mukul Agrawal", r"MUKUL.*AGRAWAL|AGRAWAL MUKUL"),
         ("Dolly Khanna", r"DOLLY KHANNA"), ("Ashish Dhawan", r"ASHISH DHAWAN"), ("Porinju Veliyath", r"PORINJU"),
         ("Anirudh Damani", r"ANIRUDH DAMANI|DAMANI ANIRUDH")]
ALIAS = [(n, re.compile(p)) for n, p in ALIAS]
TRANSFERS = [(re.compile(r"SIDDHARTHA YOG"), "TRENT")]   # own-firm moves, not bets
SMALL = {"OF", "AND", "&"}
RIGHTS = re.compile(r"-RE\d*$")


def clean(c): return re.sub(r"\s+", " ", str(c)).strip().upper()


def is_hni(c, sym):
    u = re.sub(r"[^A-Z0-9 .&]", " ", c)
    if any(p.search(c) and sym == s for p, s in TRANSFERS): return False
    if re.search(r"\bHUF\b|\bH U F\b|HINDU UNDIVIDED", u): return True
    if re.search(ENT, u): return False
    return 1 <= len(u.split()) <= 5


def alias(c):
    for n, p in ALIAS:
        if p.search(c): return n
    return None


def pkey(c):
    a = alias(c)
    return a if a else " ".join(sorted(c.replace(".", " ").split()))


def nice(c):
    if not c.isupper(): return c
    out = []
    for w in c.split():
        out.append(w if w in ("HUF",) or (len(w) <= 2 and "." not in w and w not in SMALL and not w.isalpha()) else w.capitalize())
    return " ".join(out).replace("Huf", "HUF")


def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:80] or "x"


def shard(s): c = re.sub(r"[^a-z0-9]", "", s.lower())[:2]; return c if len(c) == 2 else (c + "_")[:2] or "__"


# ---------- network ----------
def write_shards(folder, data):
    """Write one JSON per shard, and only touch files whose content changed (keeps git history small)."""
    keep = set()
    for sh, D in data.items():
        f = folder / f"{sh}.json"; keep.add(f.name)
        txt = json.dumps(D, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        if not f.exists() or f.read_text() != txt: f.write_text(txt)
    for f in folder.glob("*.json"):
        if f.name not in keep: f.unlink()


def fetch(url, tries=3, opener=None, headers=None):
    op = opener.open if opener else urllib.request.urlopen
    for i in range(tries):
        try:
            with op(urllib.request.Request(url, headers=headers or HEADERS), timeout=40) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1: print("  fetch failed:", url, e)
            time.sleep(2 + 3 * i)
    return None


def latest_bhav(today):
    for k in range(0, 8):
        d = today - dt.timedelta(days=k)
        if d.weekday() >= 5: continue
        raw = fetch(BHAV_URL.format(d=d), tries=2)
        if not raw: continue
        try:
            z = zipfile.ZipFile(io.BytesIO(raw)); txt = z.read(z.namelist()[0]).decode("utf-8", "ignore")
        except Exception:
            continue
        out, pref = {}, {"EQ": 0, "BE": 1, "BZ": 2, "SM": 3, "ST": 4, "SZ": 5}
        for r in csv.DictReader(io.StringIO(txt)):
            s, sr = (r.get("TckrSymb") or "").strip(), (r.get("SctySrs") or "").strip()
            if not s or sr not in pref: continue
            try: c, tv = float(r["ClsPric"]), float(r.get("TtlTrfVal") or 0)
            except Exception: continue
            if s not in out or pref[sr] < out[s][2]: out[s] = (c, tv, pref[sr])
        if out: return d.isoformat(), {s: (c, tv) for s, (c, tv, _) in out.items()}
    return None, {}


_BH, _WK = {}, {}


def bhav_on(d, back=6):
    """Closes on trading day d (or the nearest earlier one), cached for this run."""
    for k in range(back):
        x = d - dt.timedelta(days=k)
        if x.weekday() >= 5: continue
        if x in _BH:
            if _BH[x]: return _BH[x]
            continue
        raw = fetch(BHAV_URL.format(d=x), tries=1); out = {}
        if raw:
            try:
                z = zipfile.ZipFile(io.BytesIO(raw)); txt = z.read(z.namelist()[0]).decode("utf-8", "ignore")
                for r in csv.DictReader(io.StringIO(txt)):
                    sy, sr = (r.get("TckrSymb") or "").strip(), (r.get("SctySrs") or "").strip()
                    if sy and sr in ("EQ", "BE", "BZ", "SM", "ST", "SZ") and sy not in out:
                        try: out[sy] = float(r["ClsPric"])
                        except Exception: pass
            except Exception: out = {}
        _BH[x] = out
        if out: return out
    return {}


def wk52_on(d, back=6):
    """52-week highs (NSE file, adjusted for corporate actions) on day d or the nearest earlier one."""
    for k in range(back):
        x = d - dt.timedelta(days=k)
        if x.weekday() >= 5: continue
        if x in _WK:
            if _WK[x]: return _WK[x]
            continue
        raw = fetch(WK52_URL.format(d=x), tries=1); out = {}
        if raw:
            lines = raw.decode("utf-8", "ignore").splitlines()
            h = next((i for i, l in enumerate(lines) if "SYMBOL" in l.upper()), None)
            if h is not None:
                for r in csv.DictReader(io.StringIO("\n".join(lines[h:]))):
                    r = {kk.strip().upper(): (vv or "").strip() for kk, vv in r.items() if kk}
                    hi = next((r[c] for c in r if "52" in c and "HIGH" in c and "DATE" not in c), None)
                    try: out[r["SYMBOL"]] = float(hi)
                    except Exception: pass
        _WK[x] = out
        if out: return out
    return {}


COMMON = set("""KUMAR BHAI BHAIYA BEN BEHEN DEVI HUF SHAH PATEL MEHTA JAIN GUPTA AGARWAL AGGARWAL AGRAWAL SHARMA SINGH VERMA
 KHANNA KAPOOR DOSHI DESAI PAREKH PARIKH SHETH GANDHI MODI JOSHI REDDY RAO NAIR IYER MITTAL GOYAL GOEL BANSAL JINDAL
 LIMITED INDIA INDUSTRIES ENTERPRISES""".split())
KNOWN_PAIRS = [(r"SIDDHARTHA YOG", r"DODONA"), (r"JHUNJHUNWALA", r"RARE "), (r"DAMANI", r"DERIVE"), (r"GEHLAUT", r"GEHLAUT")]


def words(x): return {w for w in re.sub(r"[^A-Z ]", " ", x.upper()).split() if len(w) >= 4 and w not in COMMON}


def related(a, b):
    """Same family or own firm on both sides of a deal (a guess from names)."""
    if any(re.search(p, a) and re.search(q, b) or re.search(p, b) and re.search(q, a) for p, q in KNOWN_PAIRS): return True
    return bool(words(a) & words(b))


# ---------- BSE (bulk/block deals and closing prices) ----------
_BSE = None


def bse_get(url):
    """BSE answers only browser-like clients that visited bseindia.com first (curl_cffi, as in build_order_wins.py)."""
    global _BSE
    try:
        from curl_cffi import requests as cffi
    except ImportError:
        print("  curl_cffi not installed: BSE skipped"); return None
    if _BSE is None:
        _BSE = cffi.Session(impersonate="chrome")
        try: _BSE.get("https://www.bseindia.com/", headers={"Referer": "https://www.google.com/"}, timeout=30)
        except Exception as e: print("  BSE warm-up failed:", e)
    for i in range(3):
        try:
            r = _BSE.get(url, headers={"Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com"}, timeout=40)
            if r.status_code == 200: return r.content
            if r.status_code in (401, 403, 429): print("  BSE refused:", r.status_code); return None
        except Exception as e:
            print("  BSE error:", e)
        time.sleep(3 + 3 * i)
    return None


def bse_bhav(today):
    """BSE closes and traded value, keyed by BSE scrip code: code -> (symbol, name, close, traded value Rs)."""
    for k in range(8):
        d = today - dt.timedelta(days=k)
        if d.weekday() >= 5: continue
        raw = bse_get(BSE_BHAV.format(d=d))
        if not raw or b"," not in raw[:200]: continue
        out = {}
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8", "ignore"))):
            try:
                out[(r.get("FinInstrmId") or "").strip()] = ((r.get("TckrSymb") or "").strip(), (r.get("FinInstrmNm") or "").strip(),
                                                              float(r["ClsPric"]), float(r.get("TtlTrfVal") or 0))
            except Exception: pass
        if out: return d.isoformat(), out
    return None, {}


def bse_deals(today, days=10):
    """BSE bulk + block deals of the last `days` days, in the radar's row shape (symbol filled in later)."""
    a, b, out = today - dt.timedelta(days=days), today, []
    for t, kind in (("1", "BULK"), ("2", "BLOCK")):
        raw = bse_get(BSE_DEALS.format(t=t, a=a, b=b))
        if not raw: continue
        try: js = json.loads(raw)
        except Exception: continue
        rows = js.get("Table") if isinstance(js, dict) else js
        for r in rows or []:
            g = lambda *ks: next((str(r[k]).strip() for k in ks if r.get(k) not in (None, "")), "")
            ds = g("DEAL_DATE", "DealDate")
            try: d = dt.date.fromisoformat(ds[:10]) if "-" in ds[:10] else dt.datetime.strptime(ds[:10], "%d/%m/%Y").date()
            except Exception: continue
            side = g("TRANSACTION_TYPE", "TransactionType").upper()[:1]
            try: q = float(g("QUANTITY", "Qty").replace(",", "")); p = float(g("PRICE", "Price").replace(",", ""))
            except Exception: continue
            out.append(dict(d=d.isoformat(), code=g("SCRIP_CODE", "ScripCode"), n=g("ScripName", "scripname", "SCRIP_NAME"),
                            c=clean(g("CLIENT_NAME", "ClientName")), b=1 if side in ("B", "P") else 0, q=q, p=p, t="BSE-" + kind))
    return out


def bse_mcap(code):
    raw = bse_get(MCAP_URL.format(code=code))
    try: js = json.loads(raw.decode("utf-8-sig", "replace")) if raw else None
    except Exception: js = None
    if not isinstance(js, dict): return None
    for k in ("MktCapFull", "MktCapFF", "mktcap", "MarketCap"):
        try:
            v = float(str(js.get(k)).replace(",", ""))
            if v > 0: return v          # Rs crore
        except Exception: pass
    return None


PRICE_B = [(0, 10, "Under ₹10"), (10, 50, "₹10–50"), (50, 100, "₹50–100"), (100, 250, "₹100–250"), (250, 1000, "₹250–1,000"), (1000, 1e12, "Above ₹1,000")]
SIZE_B = [(0, 100, "Under ₹100 Cr"), (100, 500, "₹100–500 Cr"), (500, 2000, "₹500–2,000 Cr"), (2000, 10000, "₹2,000–10,000 Cr"), (10000, 1e12, "Above ₹10,000 Cr")]
LIQ_B = [(0, 10, "Under ₹10 L a day"), (10, 100, "₹10 L – ₹1 Cr a day"), (100, 1000, "₹1–10 Cr a day"), (1000, 1e12, "Over ₹10 Cr a day")]
RUN_B = [(-1e9, -20, "After a 20%+ fall"), (-20, 20, "Flat (within ±20%)"), (20, 50, "After a 20–50% rise"), (50, 1e9, "After a 50%+ rise")]


def band(v, B):
    if v is None: return None
    for lo, hi, lab in B:
        if lo <= v < hi: return lab
    return None


# ---------- NSE surveillance lists (ASM / GSM) ----------
def surveillance():
    """symbol -> short label such as 'GSM Stage II' or 'ASM LT Stage I' (empty if NSE refuses)."""
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    if fetch(NSE_HOME, tries=2, opener=op) is None: return {}
    hdr = dict(HEADERS, Accept="application/json, text/plain, */*", Referer=NSE_HOME)
    out = {}
    roman = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI"}

    def walk(o, kind, where=""):
        if isinstance(o, dict):
            sym = o.get("symbol") or o.get("Symbol")
            if sym:
                st_ = ""
                for kk, v in o.items():   # only a real stage value: 1-6 or I-VI, possibly written "Stage II"
                    m = re.fullmatch(r"(?i)\s*(?:stage\s*)?([1-6]|i{1,3}|iv|vi?|v)\s*", str(v or ""))
                    if m and re.search(r"stage|survind|asmsurv", kk, re.I):
                        st_ = m.group(1).upper(); break
                lab = kind + (" LT" if "long" in where.lower() else " ST" if "short" in where.lower() else "")
                lab += (" Stage " + roman.get(st_, st_)) if st_ else ""
                out.setdefault(str(sym).strip(), lab)
            for k, v in o.items(): walk(v, kind, where + "/" + str(k))
        elif isinstance(o, list):
            for v in o: walk(v, kind, where)
    for kind, url in NSE_SURV.items():
        raw = fetch(url, tries=2, opener=op, headers=hdr)
        if raw:
            try: walk(json.loads(raw), kind)
            except Exception as e: print("  surveillance parse failed:", kind, e)
    return out


def backfill_index(idx, today):
    have = {d for d, _ in idx}
    added = 0
    for k in range(0, 35):
        d = today - dt.timedelta(days=k)
        if d.weekday() >= 5 or d.isoformat() in have: continue
        raw = fetch(INDEX_URL.format(d=d), tries=1)
        if not raw: continue
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8", "ignore"))):
            if (r.get("Index Name") or "").strip().lower() == "nifty 500":
                try: idx.append((d.isoformat(), float(r["Closing Index Value"]))); added += 1
                except Exception: pass
    idx.sort()
    return added


FACT = [1/2, 1/3, 1/4, 1/5, 1/6, 1/10, 2/3, 4/5, 1/1.5, 1/2.5, 1/20]


# ---------- main ----------
def main():
    today = dt.datetime.now(IST).date()
    offline = "--offline" in sys.argv
    state = json.loads(STATE.read_text()) if STATE.exists() else {"closes": {}, "factors": {}}
    closes, factors = state["closes"], state.setdefault("factors", {})
    turnover = state.get("turnover", {})
    tvh = state.setdefault("tvh", {})        # last 20 days of traded value per stock (Rs lakh)
    ctx = state.setdefault("ctx", {})        # price context of each recent deal, worked out once
    shares = state.setdefault("shares", {})  # symbol -> [shares outstanding, date looked up]
    SEC, BSECODE = {}, {}
    if SECMASTER.exists():
        with open(SECMASTER) as f:
            for r in csv.DictReader(f):
                if r.get("nse_symbol"):
                    SEC[r["nse_symbol"]] = r.get("sector") or ""
                    if r.get("bse_scrip_code"): BSECODE[r["nse_symbol"]] = r["bse_scrip_code"]

    # 1) ledger
    rows = []
    with gzip.open(LEDGER, "rt") as f:
        for r in csv.DictReader(f):
            rows.append(dict(d=r["d"], s=r["s"], n=r["n"], c=r["c"], b=int(r["b"]), q=float(r["q"]), p=float(r["p"]), t=r["t"], f=float(r["f"])))
    seen = {(r["d"], r["s"], r["c"], r["b"], int(r["q"])) for r in rows}
    added = 0
    if DEALS.exists():
        dj = json.loads(DEALS.read_text())
        for x in dj.get("deals", []):
            c = clean(x.get("c", ""))
            if not c or RIGHTS.search(x["s"]) or not is_hni(c, x["s"]): continue
            k = (x["d"], x["s"], c, int(x["b"]), int(x["q"]))
            if k in seen: continue
            seen.add(k); added += 1
            rows.append(dict(d=x["d"], s=x["s"], n=x.get("n", x["s"]), c=c, b=int(x["b"]), q=float(x["q"]), p=float(x["p"]), t=x.get("t", "BULK").upper(), f=1.0))
    # BSE deals: symbol = BSE ticker (same as NSE for dual-listed companies, so histories join up)
    bse_date, bse_px = (None, {}) if offline else bse_bhav(today)
    bse_new = 0
    bse_all = [] if offline else bse_deals(today)
    for x in bse_all:
        sym = (bse_px.get(x["code"]) or ("", "", 0, 0))[0] or ("BSE" + x["code"])
        x["s"] = sym
        if not x["c"] or not is_hni(x["c"], sym): continue
        k = (x["d"], sym, x["c"], x["b"], int(x["q"]))
        if k in seen: continue
        seen.add(k); bse_new += 1
        rows.append(dict(d=x["d"], s=sym, n=x["n"] or sym, c=x["c"], b=x["b"], q=x["q"], p=x["p"], t=x["t"], f=1.0))
    if bse_all: print(f"BSE: {len(bse_all)} deals read, {bse_new} new HNI deals")
    for code, v in bse_px.items():
        BSECODE.setdefault(v[0] or ("BSE" + code), code)
    BSECODE.update({("BSE" + c): c for c in bse_px})
    rows = [r for r in rows if not RIGHTS.search(r["s"])]
    rows.sort(key=lambda r: (r["d"], r["s"], r["c"]))
    print(f"ledger: {len(rows)} HNI deals ({added} new)")

    # 2) prices: latest bhavcopy, detect splits/bonuses since the last close we stored
    bdate, bhav = (None, {}) if offline else latest_bhav(today)
    if not bhav and DEALS.exists():
        dj = json.loads(DEALS.read_text()); bdate = dj.get("closeDate")
        bhav = {s: (c, None) for s, c in (dj.get("close") or {}).items()}
    if bhav:
        syms = {r["s"] for r in rows}
        for s, (c, tv) in bhav.items():
            if s not in syms:
                if tv is not None:   # keep traded value for every stock, so new names get a liquidity reading
                    h = [x for x in tvh.get(s, []) if x[0] != bdate] + [[bdate, round(tv / 1e5, 1)]]
                    tvh[s] = h[-20:]
                continue
            if s in closes and closes[s][0] < bdate and closes[s][1] > 0:
                ratio = c / closes[s][1]
                gap = (dt.date.fromisoformat(bdate) - dt.date.fromisoformat(closes[s][0])).days
                if ratio < 0.75:
                    f = min(FACT, key=lambda f: abs(ratio / f - 1))
                    tol = 0.06 if gap <= 4 else 0.03
                    if abs(ratio / f - 1) < tol and (gap <= 4 or f <= 0.5):
                        factors.setdefault(s, []).append([bdate, f]); print(f"  split/bonus detected: {s} x{f:.3f}")
            if not closes.get(s) or closes[s][0] <= bdate:
                closes[s] = [bdate, round(c, 2)]
            if tv is not None:
                turnover[s] = round(tv / 1e5, 1)   # Rs lakh traded that day
                h = [x for x in tvh.get(s, []) if x[0] != bdate] + [[bdate, turnover[s]]]
                tvh[s] = h[-20:]
        print(f"prices: {bdate}, {sum(1 for s in syms if s in bhav)} ledger stocks priced")
    bse_only = set(state.get("bseOnly", []))
    if bse_px and bse_date:
        syms = {r["s"] for r in rows}; nb = 0
        for code, (sym, nm, c, tv) in bse_px.items():
            key = sym if sym in syms else ("BSE" + code if ("BSE" + code) in syms else None)
            if not key or key in bhav: continue          # NSE price wins for dual-listed stocks
            bse_only.add(key)
            if not closes.get(key) or closes[key][0] <= bse_date:
                closes[key] = [bse_date, round(c, 2)]; nb += 1
            h = [x for x in tvh.get(key, []) if x[0] != bse_date] + [[bse_date, round(tv / 1e5, 1)]]
            tvh[key] = h[-20:]; turnover[key] = round(tv / 1e5, 1)
        print(f"prices: {nb} BSE-only stocks priced from BSE")
    surv = {} if offline else surveillance()
    if surv: print(f"surveillance: {len(surv)} stocks in ASM/GSM")
    if not surv: surv = state.get("surv", {})          # keep yesterday's list if NSE refused today
    state["surv"] = surv
    state["bseOnly"] = sorted(bse_only)

    # 3) benchmark
    idx = []
    with open(IDX) as f:
        for r in csv.DictReader(f): idx.append((r["d"], float(r["c"])))
    if not offline and backfill_index(idx, today):
        with open(IDX, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["d", "c"]); w.writerows(idx)
    idates = [d for d, _ in idx]; ival = [v for _, v in idx]; INOW = ival[-1]

    def iat(d):
        i = bisect.bisect_right(idates, d) - 1
        return ival[i] if i >= 0 else None

    def eff(r):  # deal price/qty in today's share terms
        f = r["f"]
        for d, x in factors.get(r["s"], []):
            if d > r["d"]: f *= x
        return f

    # 4) who is who, intraday trades
    for r in rows:
        r["k"] = pkey(r["c"])
    both = defaultdict(set)
    for r in rows: both[(r["k"], r["s"], r["d"])].add(r["b"])
    for r in rows:
        r["i"] = 1 if len(both[(r["k"], r["s"], r["d"])]) > 1 else 0
        r["v"] = r["q"] * r["p"]
        ef = eff(r); r["ap"] = r["p"] * ef; r["aq"] = r["q"] / ef if ef else r["q"]
    disp = defaultdict(lambda: defaultdict(int))
    for r in rows: disp[r["k"]][r["c"]] += 1
    name_of = {k: (k if not k.isupper() else nice(max(v.items(), key=lambda x: x[1])[0])) for k, v in disp.items()}
    stockname = {}
    for r in rows: stockname[r["s"]] = r["n"]

    # 5) positions per person per stock (investment deals only)
    byks = defaultdict(list)
    for r in rows:
        if not r["i"]: byks[(r["k"], r["s"])].append(r)
    pos = defaultdict(list)          # k -> list of positions
    for (k, s), L in byks.items():
        B = [r for r in L if r["b"]]; S = [r for r in L if not r["b"]]
        bv = sum(r["v"] for r in B); sv = sum(r["v"] for r in S)
        bq = sum(r["aq"] for r in B); sq = sum(r["aq"] for r in S)
        bavg = bv / bq if bq else None; savg = sv / sq if sq else None
        now = closes.get(s, [None, None])[1]
        P = dict(s=s, bv=bv, sv=sv, bq=bq, sq=sq, bavg=bavg, savg=savg, now=now,
                 first=min(r["d"] for r in L), last=max(r["d"] for r in L), rem=max(bq - sq, 0))
        P["holding"] = bool(bq and P["rem"] > 0.05 * bq)
        realized = min(bq, sq) * (savg - bavg) if (bq and sq) else 0
        sold_cost = min(bq, sq) * bavg if (bq and sq) else 0
        if bq:
            if P["holding"]:
                if now:
                    P["gain"] = realized + P["rem"] * now - P["rem"] * bavg; P["cost"] = sold_cost + P["rem"] * bavg
            elif sq:
                P["gain"] = realized; P["cost"] = sold_cost
        if P.get("cost"):
            P["ret"] = P["gain"] / P["cost"] * 100
            ix = [b["v"] * (INOW / iat(b["d"]) - 1) for b in B if iat(b["d"])]
            P["ixr"] = sum(ix) / bv * 100 if bv and ix else None
        pos[k].append(P)

    # 6) grade
    people = {}
    for k in disp:
        L = pos.get(k, [])
        priced = [p for p in L if p.get("cost")]
        inv = sum(p["cost"] for p in priced); gain = sum(p["gain"] for p in priced)
        bvp = sum(p["bv"] for p in priced)
        ixr = sum(p["bv"] * p["ixr"] / 100 for p in priced if p.get("ixr") is not None) / bvp * 100 if bvp else None
        stocks_bought = len({p["s"] for p in L if p["bq"]})
        st = dict(stocks=stocks_bought, priced=len(priced), invested=round(inv / CR, 2),
                  ret=round(gain / inv * 100, 1) if inv else None, idx=round(ixr, 1) if ixr is not None else None,
                  hit=round(sum(1 for p in priced if p["gain"] > 0) / len(priced) * 100) if priced else None)
        graded = len(priced) >= 3 and inv >= 5 * CR and not NOTPERSON.search(k)
        if not graded: tier = 5
        elif st["ret"] > (st["idx"] or 0) and st["hit"] >= 60: tier = 1
        elif st["ret"] > (st["idx"] or 0): tier = 2
        elif st["ret"] > 0: tier = 3
        else: tier = 4
        st["tier"] = tier
        people[k] = st

    ids, used = {}, set()
    for k in sorted(people, key=lambda k: (-people[k]["invested"], k)):
        sid = slug(name_of[k]); base = sid; i = 2
        while sid in used: sid = f"{base}-{i}"; i += 1
        used.add(sid); ids[k] = sid

    # 6b) shares outstanding (from BSE market cap), for market cap now and at the time of each buy
    last_day0 = max(r["d"] for r in rows)
    cut0 = (dt.date.fromisoformat(last_day0) - dt.timedelta(days=RECENT_DAYS)).isoformat()
    want = [r["s"] for r in sorted(rows, key=lambda r: r["d"], reverse=True) if r["d"] > cut0]
    want += [p["s"] for L in pos.values() for p in L if p["holding"]]
    want += [r["s"] for r in rows]
    stale = (dt.date.fromisoformat(last_day0) - dt.timedelta(days=60)).isoformat()
    todo, seen_s = [], set()
    for sy in want:
        if sy in seen_s: continue
        seen_s.add(sy)
        if sy in BSECODE and closes.get(sy) and (sy not in shares or shares[sy][1] < stale): todo.append(sy)
    got = 0
    if not offline:
        for sy in todo[:MCAP_PER_RUN]:
            mc = bse_mcap(BSECODE[sy])
            bclose = (bse_px.get(BSECODE[sy]) or (None, None, None))[2] or closes[sy][1]
            if mc and bclose:
                n_sh = mc * 1e7 / bclose
                if n_sh > 1e4: shares[sy] = [round(n_sh), last_day0]; got += 1
            time.sleep(0.4)
        print(f"market caps: {got} looked up, {sum(1 for x in todo[MCAP_PER_RUN:])} still waiting, {len(shares)} known")

    # 7) recent deals and spotlights
    last_day = max(r["d"] for r in rows)
    cutoff = (dt.date.fromisoformat(last_day) - dt.timedelta(days=RECENT_DAYS)).isoformat()
    rec = [r for r in rows if r["d"] > cutoff]
    def chg(s, p):
        n = closes.get(s, [None, None])[1]
        return round((n / p - 1) * 100, 1) if n and p else None

    def liqm(s):
        h = sorted(x[1] for x in tvh.get(s, []))
        return h[len(h) // 2] if h else turnover.get(s)

    # every deal on the same day and stock (all kinds of clients), to show who was on the other side
    allday = defaultdict(list)
    if DEALS.exists():
        for x in json.loads(DEALS.read_text()).get("deals", []):
            allday[(x["d"], x["s"])].append((clean(x.get("c", "")), int(x["b"]), float(x["q"])))
    for x in bse_all:
        allday[(x["d"], x["s"])].append((x["c"], x["b"], x["q"]))
    # each person's earlier investment buys per stock, for "nth buy" and "their record in this stock"
    buys_ks = defaultdict(list)
    for r in rows:
        if r["b"] and not r["i"]: buys_ks[(r["k"], r["s"])].append(r)

    def context(r):
        key = r["d"] + "|" + r["s"]
        if key in ctx or offline: return ctx.get(key)
        d = dt.date.fromisoformat(r["d"])
        c0 = bhav_on(d).get(r["s"]); c3 = bhav_on(d - dt.timedelta(days=91)).get(r["s"]); hi = wk52_on(d).get(r["s"])
        r3 = round((c0 / c3 - 1) * 100, 1) if (c0 and c3) else None
        if r3 is not None and r3 < -40 and any(abs((c0 / c3) / f - 1) < 0.04 for f in FACT): r3 = None   # split in between
        h52 = round((c0 / hi - 1) * 100, 1) if (c0 and hi and hi >= c0 * 0.98) else None
        ctx[key] = [r3, h52] if (c0 and (r3 is not None or h52 is not None)) else None
        return ctx[key]

    def card(r):
        k = r["k"]; P = people[k]
        o = dict(d=r["d"], s=r["s"], n=r["n"], id=ids[k], nm=name_of[k], tr=P["tier"], hit=P["hit"], b=r["b"], q=int(r["q"]),
                 p=r["p"], v=round(r["v"] / CR, 2), t=r["t"], i=r["i"], now=closes.get(r["s"], [None, None])[1],
                 ch=chg(r["s"], r["ap"]), liq=liqm(r["s"]))
        other = sorted((x for x in allday.get((r["d"], r["s"]), []) if x[1] != r["b"] and pkey(x[0]) != k), key=lambda x: -x[2])
        if other:
            o["cp"] = [[nice(c) if c.isupper() else c, int(q), 1 if related(r["c"], c) else 0] for c, _, q in other[:2]]
            o["tx"] = 1 if any(x[2] for x in o["cp"]) else 0
        if words(r["c"]) & words(r["n"]): o["pr"] = 1          # name matches the company: possibly the promoter family
        prev = [b for b in buys_ks.get((k, r["s"]), []) if b["d"] < r["d"]]
        if r["b"] and not r["i"]: o["nth"] = len(prev) + 1
        if prev:
            q = sum(b["aq"] for b in prev); avg = sum(b["v"] for b in prev) / q if q else None
            o["prev"] = [len(prev), prev[0]["d"][:4], round(avg, 2) if avg else None, chg(r["s"], avg) if avg else None]
        c = context(r)
        if c: o["ctx"] = c
        if surv.get(r["s"]): o["sv"] = surv[r["s"]]
        if SEC.get(r["s"]): o["sec"] = SEC[r["s"]]
        sh = shares.get(r["s"], [None])[0]
        if sh:
            nowp = closes.get(r["s"], [None, None])[1]
            if nowp: o["mc"] = round(sh * nowp / 1e7, 1)
            o["mcb"] = round(sh * r["ap"] / 1e7, 1)
        if r["t"].startswith("BSE"): o["x"] = "BSE"
        return o
    recent = [card(r) for r in sorted(rec, key=lambda r: (r["d"], r["v"]), reverse=True)]

    # 10-year lessons, side by side with what HNIs are buying this month
    lessons = {}
    if STUDY.exists():
        study = []
        with gzip.open(STUDY, "rt") as f:
            for r in csv.DictReader(f):
                g = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
                sh = shares.get(r["s"], [None])[0]
                study.append(dict(p=g("p"), y1=g("y1"), dd=g("dd1y"), y3=g("y3"), ix3=g("ix3"), tv=g("tv"), pre=g("pre3m"), rep=r["rep"] == "1",
                                  sec=r["sec"], mcb=(sh * g("ap") / 1e7) if (sh and g("ap")) else None))
        mine = [c for c in recent if c["b"] and not c["i"] and not c.get("tx")]

        def table(key, B=None, label=None):
            rowsL, groups = [], defaultdict(list)
            for x in study:
                v = x[key] if B is None else band(x[key], B)
                if v is not None and x["y3"] is not None: groups[v].append(x)
            nowc = defaultdict(int)
            for c in mine:
                v = label(c)
                if v: nowc[v] += 1
            order = [b[2] for b in B] if B else sorted(groups, key=lambda k: -len(groups[k]))
            tot = sum(nowc.values()) or 1
            for k in order:
                G = groups.get(k, [])
                if len(G) < 15 and not nowc.get(k): continue
                ys = sorted(x["y3"] for x in G)
                rowsL.append([k, len(G), ys[len(ys) // 2] if ys else None, round(sum(1 for y in ys if y > 0) / len(ys) * 100) if ys else None,
                              round(sum(1 for x in G if x["ix3"] is not None and x["y3"] > x["ix3"]) / len(G) * 100) if G else None,
                              round(nowc.get(k, 0) / tot * 100)])
            return rowsL
        lessons = dict(
            price=table("p", PRICE_B, lambda c: band(c["p"], PRICE_B)),
            size=table("mcb", SIZE_B, lambda c: band(c.get("mcb"), SIZE_B)),
            sector=table("sec", None, lambda c: c.get("sec")),
            liq=table("tv", LIQ_B, lambda c: band(c.get("liq"), LIQ_B)),
            run=table("pre", RUN_B, lambda c: band((c.get("ctx") or [None])[0], RUN_B)),
            rep=[[k, len(G), sorted(x["y3"] for x in G)[len(G) // 2], round(sum(1 for x in G if x["y3"] > 0) / len(G) * 100),
                  round(sum(1 for x in G if x["ix3"] is not None and x["y3"] > x["ix3"]) / len(G) * 100),
                  round(sum(1 for c in mine if (c.get("nth", 1) > 1) == rp) / (len(mine) or 1) * 100)]
                 for k, rp in (("Bought once", False), ("Bought again", True))
                 for G in [[x for x in study if x["rep"] == rp and x["y3"] is not None]] if G],
            time=[[lab, len(v), v[len(v) // 2], round(sum(1 for y in v if y > 0) / len(v) * 100)] for lab, v in (
                ("Worst dip within the first year", sorted(x["dd"] for x in study if x["dd"] is not None)),
                ("After 1 year", sorted(x["y1"] for x in study if x["y1"] is not None)),
                ("After 3 years", sorted(x["y3"] for x in study if x["y3"] is not None))) if v],
            n=sum(1 for x in study if x["y3"] is not None), sized=sum(1 for x in study if x["mcb"] and x["y3"] is not None), month=len(mine))

    holders = defaultdict(list)
    active = (dt.date.fromisoformat(last_day) - dt.timedelta(days=730)).isoformat()   # still-held = bought in the last 2 years, no sale seen
    for k, L in pos.items():
        for p in L:
            if p["holding"] and p["last"] >= active and not NOTPERSON.search(k): holders[p["s"]].append((k, p))
    tier_of = lambda k: people[k]["tier"]

    def stock_brief(s):
        H = holders.get(s, [])
        rq = sum(p["rem"] for _, p in H); cost = sum(p["rem"] * p["bavg"] for _, p in H)
        avg = cost / rq if rq else None; now = closes.get(s, [None, None])[1]
        return dict(s=s, n=stockname.get(s, s), holders=len(H), t1=sum(1 for k, _ in H if tier_of(k) == 1),
                    t12=sum(1 for k, _ in H if tier_of(k) in (1, 2)), avg=round(avg, 2) if avg else None, now=now,
                    hch=round((now / avg - 1) * 100, 1) if (now and avg) else None, liq=turnover.get(s),
                    top=[dict(id=ids[k], nm=name_of[k], tr=tier_of(k)) for k, _ in sorted(H, key=lambda x: (tier_of(x[0]), -x[1]["rem"] * x[1]["bavg"]))[:4]])

    rb = [r for r in rec if r["b"] and not r["i"]]
    crowd = defaultdict(set); crowdv = defaultdict(float); crowdl = {}
    for r in rb:
        crowd[r["s"]].add(r["k"]); crowdv[r["s"]] += r["v"]; crowdl[r["s"]] = max(crowdl.get(r["s"], ""), r["d"])
    crowd_list = sorted((s for s in crowd if len(crowd[s]) >= 2), key=lambda s: (-len(crowd[s]), -crowdv[s]))
    crowd_out = []
    for s in crowd_list[:20]:
        b = stock_brief(s); b.update(buyers=len(crowd[s]), val=round(crowdv[s] / CR, 2), last=crowdl[s],
                                    who=[dict(id=ids[k], nm=name_of[k], tr=tier_of(k)) for k in sorted(crowd[s], key=tier_of)[:5]])
        crowd_out.append(b)
    held = sorted((s for s in holders if closes.get(s) and len(holders[s]) >= 2),
                  key=lambda s: (-sum(1 for k, _ in holders[s] if tier_of(k) in (1, 2)), -len(holders[s])))
    held_out = [stock_brief(s) for s in held[:30]]

    def best_tier_pick():
        for tiers in ((1,), (2,)):
            c = sorted((r for r in rb if tier_of(r["k"]) in tiers), key=lambda r: (r["d"], r["v"]), reverse=True)
            for r in c:
                o = card(r)
                if o.get("tx"): continue          # skip family / own-firm transfers
                b_ = stock_brief(r["s"]); b_.pop("liq", None); o.update(b_); o["n"] = r["n"]; return o
        return None
    spot = dict(tier=best_tier_pick(),
                crowd=crowd_out[0] if crowd_out else None,
                held=held_out[0] if held_out else None)

    # the radar's own track record: every Tier 1-2 investment buy it showed since launch, followed to today
    track = json.loads(TRACK.read_text()) if TRACK.exists() else {"since": LAUNCH, "picks": []}
    have = {(t["d"], t["s"], t["id"]) for t in track["picks"]}
    for c in recent:
        if c["d"] >= LAUNCH and c["b"] and not c["i"] and not c.get("tx") and c["tr"] <= 2 and (c["d"], c["s"], c["id"]) not in have:
            track["picks"].append(dict(d=c["d"], s=c["s"], n=c["n"], id=c["id"], nm=c["nm"], tr=c["tr"], p=c["p"], ix=iat(c["d"])))
            have.add((c["d"], c["s"], c["id"]))
    for t in track["picks"]:
        f = 1.0
        for d, x in factors.get(t["s"], []):
            if d > t["d"]: f *= x
        now = closes.get(t["s"], [None, None])[1]
        t["ch"] = round((now / (t["p"] * f) - 1) * 100, 1) if now else None
        t["ixch"] = round((INOW / t["ix"] - 1) * 100, 1) if t.get("ix") else None
        age = (dt.date.fromisoformat(last_day) - dt.date.fromisoformat(t["d"])).days
        for m, days in (("m1", 30), ("m3", 91), ("m6", 182)):
            if age >= days and m not in t and t["ch"] is not None: t[m] = [t["ch"], t["ixch"]]   # frozen when reached
    TRACK.write_text(json.dumps(track, ensure_ascii=False, separators=(",", ":")))
    done = [t for t in track["picks"] if t.get("ch") is not None]
    srt = sorted(t["ch"] for t in done)
    trk = dict(since=track["since"], n=len(track["picks"]), up=sum(1 for t in done if t["ch"] > 0),
               med=srt[len(srt) // 2] if srt else None,
               beat=sum(1 for t in done if t["ixch"] is not None and t["ch"] > t["ixch"]),
               picks=sorted(track["picks"], key=lambda t: t["d"], reverse=True)[:40])

    tcount = defaultdict(int)
    for k, P in people.items():
        if not NOTPERSON.search(k): tcount[P["tier"]] += 1
    TIERS = {1: ["Tier 1", "Consistent winners", "Beat the Nifty 500 and made money on at least 60% of their stocks"],
             2: ["Tier 2", "Big hits, many misses", "Beat the Nifty 500, but lost money on more than 40% of their stocks"],
             3: ["Tier 3", "Made money, lagged the index", "In profit, but less than the same money in a Nifty 500 fund"],
             4: ["Tier 4", "Lost money", "The shares they bought are worth less than they paid"],
             5: ["Tier 5", "Not enough history", "Fewer than 3 priced stocks or under ₹5 crore put in — not graded yet"]}
    need = {c["id"] for c in recent} | {x["id"] for b in held_out + crowd_out for x in b["top"] + b.get("who", [])}
    radar = dict(updated=dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"), lastDeal=last_day, priceDate=bdate or "",
                 since="2017-12-01", deals=len(rows), hnis=len(people), tiers={t: TIERS[t] + [tcount[t]] for t in TIERS},
                 recent=recent, spot=spot, held=held_out, crowd=crowd_out, track=trk, lessons=lessons,
                 people={ids[k]: dict(nm=name_of[k], **people[k]) for k in people if ids[k] in need})

    # 7b) weekly price history for the stock charts: add every Friday close we have not stored yet
    hist = json.loads(gzip.decompress(HIST_RAW.read_bytes())) if HIST_RAW.exists() else {}
    if not offline and bdate:
        lastd = max((v[-1][0] for v in hist.values() if v), default="2024-11-01")
        f0 = dt.date.fromisoformat(lastd) + dt.timedelta(days=7)
        f0 -= dt.timedelta(days=(f0.weekday() - 4) % 7)      # that week's Friday
        added = 0
        while f0 <= dt.date.fromisoformat(bdate):
            px = bhav_on(f0)
            if px:
                for sy in stockname:
                    if sy in px: hist.setdefault(sy, []).append([f0.isoformat(), round(px[sy], 2)])
                added += 1
            f0 += dt.timedelta(days=7)
        if added:
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g: g.write(json.dumps(hist, separators=(",", ":")).encode())
            HIST_RAW.write_bytes(buf.getvalue())
            print(f"charts: {added} weekly closes added")
    hsh = defaultdict(dict)
    for sy, pts in hist.items():
        if len(pts) < 4: continue
        fl = factors.get(sy, [])
        out = []
        for d, c in pts[-110:]:
            f = 1.0
            for fd, x in fl:
                if fd > d: f *= x
            out.append([d, round(c * f, 2)])
        hsh[shard(sy)][sy] = out
    (HD / "hist").mkdir(exist_ok=True)
    write_shards(HD / "hist", hsh)

    # 8) per-person and per-stock shards
    pdir, sdir = HD / "people", HD / "stocks"
    pdir.mkdir(exist_ok=True); sdir.mkdir(exist_ok=True)
    byk = defaultdict(list)
    for r in rows: byk[r["k"]].append(r)
    psh = defaultdict(dict)
    for k, L in byk.items():
        sid = ids[k]
        psh[shard(sid)][sid] = dict(nm=name_of[k], first=L[0]["d"], last=L[-1]["d"], n=len(L), intra=sum(r["i"] for r in L),
            deals=[[r["d"], r["s"], r["b"], int(r["q"]), r["p"], r["t"][0], r["i"], round(r["ap"], 4)] for r in reversed(L)],
            pos=[dict(s=p["s"], n=stockname.get(p["s"], p["s"]), bv=round(p["bv"] / CR, 3), sv=round(p["sv"] / CR, 3),
                      bq=round(p["bq"]), sq=round(p["sq"]), bavg=round(p["bavg"], 4) if p["bavg"] else None,
                      savg=round(p["savg"], 4) if p["savg"] else None, hold=p["holding"], first=p["first"], last=p["last"])
                 for p in sorted(pos.get(k, []), key=lambda p: -p["bv"])])
    write_shards(pdir, psh)
    bys = defaultdict(list)
    for r in rows: bys[r["s"]].append(r)
    ssh = defaultdict(dict)
    for s, L in bys.items():
        H = holders.get(s, [])
        ssh[shard(s)][s] = dict(n=stockname.get(s, s),
            buyers=len({r["k"] for r in L if r["b"] and not r["i"]}), sellers=len({r["k"] for r in L if not r["b"] and not r["i"]}),
            holders=[dict(id=ids[k], nm=name_of[k], tr=tier_of(k), sh=int(p["rem"]), avg=round(p["bavg"], 2) if p["bavg"] else None,
                          since=p["first"]) for k, p in sorted(H, key=lambda x: (tier_of(x[0]), -x[1]["rem"] * (x[1]["bavg"] or 0)))],
            deals=[[r["d"], ids[r["k"]], name_of[r["k"]], tier_of(r["k"]), r["b"], int(r["q"]), r["p"], r["t"][0], r["i"]] for r in reversed(L[-60:])])
    write_shards(sdir, ssh)

    # names.json carries every person's grade (changes daily with prices); shards above only change when deals do
    names = sorted(([ids[k], name_of[k], P["tier"], P["hit"], P["ret"], P["idx"], P["invested"], P["stocks"], P["priced"]]
                    for k, P in people.items() if not NOTPERSON.search(k)), key=lambda x: (x[2], x[1]))
    prices = {s: [closes[s][1], liqm(s), surv.get(s), "BSE" if s in bse_only else "NSE", shares.get(s, [None])[0], SEC.get(s, "")]
              for s in stockname if s in closes}
    (HD / "prices.json").write_text(json.dumps(dict(date=bdate or "", p=prices), separators=(",", ":")))
    (HD / "names.json").write_text(json.dumps(names, ensure_ascii=False, separators=(",", ":")))
    (HD / "radar.json").write_text(json.dumps(radar, ensure_ascii=False, separators=(",", ":")))
    with open(LEDGER, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, io.TextIOWrapper(gz, newline="") as f:
        w = csv.writer(f); w.writerow(["d", "s", "n", "c", "b", "q", "p", "t", "f"])
        for r in rows: w.writerow([r["d"], r["s"], r["n"], r["c"], r["b"], int(r["q"]), r["p"], r["t"], r["f"]])
    keep = {c["d"] + "|" + c["s"] for c in recent}
    state["ctx"] = {k: v for k, v in ctx.items() if k in keep}
    state["closes"], state["factors"], state["turnover"], state["tvh"] = closes, factors, turnover, tvh
    STATE.write_text(json.dumps(state, separators=(",", ":")))
    print(f"radar: {len(recent)} recent deals, tiers {dict(tcount)}, {len(psh)} people shards, {len(ssh)} stock shards")


if __name__ == "__main__":
    main()
