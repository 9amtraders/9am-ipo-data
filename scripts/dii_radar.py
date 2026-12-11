#!/usr/bin/env python3
"""
DII Radar — daily builder (stdlib only, BSE part uses curl_cffi if installed)
-----------------------------------------------------------------------------
Two layers, both written to smartmoney/dii/:

1) Daily flows   NSE provisional FII/DII cash figures (www.nseindia.com/api/fiidiiTradeReact)
                 -> flows.json: one row per trading day, streaks, month-to-date
2) Daily moves   every NSE/BSE bulk or block deal where a named mutual fund house, insurer
                 or pension fund is the client -> ledger.csv.gz (10-year history, grows daily)
                 Each house is graded Tier 1-5 on its record:
                   a buy is "right" if the stock beat the Nifty 500 from the deal date until the
                   house sold it in a later bulk/block deal (or until today if it hasn't).
                 Prices are put in today's share terms using NSE split/bonus records.

Run modes
  python scripts/dii_radar.py            daily run (after build_smart_money.py)
  python scripts/dii_radar.py --seed     one-off: pull 10 years of NSE bulk/block deals into the ledger
  python scripts/dii_radar.py --offline  no network: rebuild radar.json from files already here

Output read by the page: smartmoney/dii/radar.json
Educational data only. Not a buy/sell recommendation.
"""
import bisect, csv, gzip, http.cookiejar, io, json, re, sys, time, urllib.request, datetime as dt
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hni_radar as H  # shared helpers: fetch, latest_bhav, bse_deals, bse_bhav, clean

ROOT = Path(__file__).resolve().parent.parent
DD = ROOT / "smartmoney" / "dii"
LEDGER, STATE, FLOWS, OUT = DD / "ledger.csv.gz", DD / "state.json", DD / "flows.json", DD / "radar.json"
DEALS = ROOT / "smartmoney" / "deals.json"
IDX = ROOT / "smartmoney" / "hni" / "nifty500.csv"   # kept up to date by hni_radar.py
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
CR = 1e7
RECENT_DAYS = 45
SEED_FROM = dt.date(2016, 12, 1)
NSE_HOME = "https://www.nseindia.com/reports/fii-dii"
FLOW_API = "https://www.nseindia.com/api/fiidiiTradeReact"
HIST_APIS = ["https://www.nseindia.com/api/historicalOR/bulk-block-short-deals?optionType={opt}&from={f:%d-%m-%Y}&to={t:%d-%m-%Y}",
             "https://www.nseindia.com/api/historical/{kind}?from={f:%d-%m-%Y}&to={t:%d-%m-%Y}"]
DEALS_HOME = "https://www.nseindia.com/report-detail/display-bulk-and-block-deals"
CA_API = "https://www.nseindia.com/api/corporates-corporateActions?index=equities&symbol={s}"
CA_PER_RUN = 250            # split/bonus look-ups per evening (all of them on --seed)
CA_MAX_AGE = 30             # days before a stock's split/bonus record is looked up again

# ---------- who counts as a DII: (display name, kind, pattern) — first match wins ----------
MFX = r"(MUTUAL FUND|\bMF\b|TRUSTEE|ASSET MANAGEMENT|\bAMC\b)"
HOUSES = [
    # insurers first, so "SBI LIFE" is not read as SBI Mutual Fund
    ("LIC", "Insurer", r"^LIFE INSURANCE CORPORATION OF INDIA|^LIC OF INDIA|^LIFE INSURANCE CORP"),
    ("SBI Life", "Insurer", r"SBI LIFE INSURANCE"),
    ("HDFC Life", "Insurer", r"HDFC (STANDARD )?LIFE INSURANCE"),
    ("ICICI Prudential Life", "Insurer", r"ICICI PRUDENTIAL LIFE INSURANCE"),
    ("ICICI Lombard", "Insurer", r"ICICI LOMBARD"),
    ("Bajaj Life", "Insurer", r"BAJAJ (ALLIANZ )?LIFE INSURANCE"),
    ("Bajaj General", "Insurer", r"BAJAJ (ALLIANZ )?GENERAL INSURANCE"),
    ("Axis Max Life", "Insurer", r"(AXIS )?MAX LIFE INSURANCE"),
    ("Kotak Life", "Insurer", r"KOTAK MAHINDRA LIFE INSURANCE|KOTAK LIFE INSURANCE"),
    ("Tata AIA Life", "Insurer", r"TATA AIA LIFE"),
    ("Aditya Birla SL Insurance", "Insurer", r"ADITYA BIRLA SUN LIFE INSURANCE"),
    ("Canara HSBC Life", "Insurer", r"CANARA HSBC (ORIENTAL BANK OF COMMERCE )?LIFE"),
    ("PNB MetLife", "Insurer", r"PNB METLIFE"),
    ("GIC Re", "Insurer", r"GENERAL INSURANCE CORPORATION OF INDIA"),
    ("New India Assurance", "Insurer", r"NEW INDIA ASSURANCE"),
    ("NPS Trust", "Pension", r"NATIONAL PENSION SYSTEM|\bNPS TRUST"),
    # mutual funds (old names folded into today's house)
    ("LIC MF", "Mutual fund", r"LIC MUTUAL FUND|LIC MF"),
    ("SBI MF", "Mutual fund", r"^SBI .*" + MFX + r"|^SBI FUNDS MANAGEMENT"),
    ("HDFC MF", "Mutual fund", r"^HDFC .*" + MFX),
    ("ICICI Prudential MF", "Mutual fund", r"ICICI PRUDENTIAL .*" + MFX),
    ("Nippon India MF", "Mutual fund", r"NIPPON (INDIA|LIFE INDIA)|RELIANCE (MUTUAL FUND|CAPITAL TRUSTEE)"),
    ("Kotak MF", "Mutual fund", r"KOTAK MAHINDRA .*" + MFX + r"|^KOTAK .*MUTUAL FUND"),
    ("Aditya Birla SL MF", "Mutual fund", r"ADITYA BIRLA SUN LIFE .*" + MFX + r"|BIRLA SUN LIFE (MUTUAL|TRUSTEE)"),
    ("Axis MF", "Mutual fund", r"^AXIS .*" + MFX),
    ("UTI MF", "Mutual fund", r"^UTI .*" + MFX),
    ("Mirae Asset MF", "Mutual fund", r"MIRAE ASSET .*" + MFX),
    ("DSP MF", "Mutual fund", r"^DSP .*" + MFX),
    ("Tata MF", "Mutual fund", r"^TATA .*" + MFX),
    ("Motilal Oswal MF", "Mutual fund", r"MOTILAL OSWAL .*" + MFX),
    ("Franklin Templeton MF", "Mutual fund", r"FRANKLIN (TEMPLETON|INDIA) .*" + MFX + r"|FRANKLIN TEMPLETON MUTUAL"),
    ("Bandhan MF", "Mutual fund", r"BANDHAN .*" + MFX + r"|^IDFC .*MUTUAL FUND"),
    ("Sundaram MF", "Mutual fund", r"SUNDARAM .*" + MFX),
    ("Invesco MF", "Mutual fund", r"INVESCO .*" + MFX),
    ("Quant MF", "Mutual fund", r"^QUANT .*" + MFX),
    ("PPFAS MF", "Mutual fund", r"PPFAS|PARAG PARIKH .*" + MFX),
    ("Edelweiss MF", "Mutual fund", r"EDELWEISS .*" + MFX),
    ("Canara Robeco MF", "Mutual fund", r"CANARA ROBECO"),
    ("HSBC MF", "Mutual fund", r"^HSBC .*MUTUAL FUND|^L ?& ?T MUTUAL FUND"),
    ("WhiteOak Capital MF", "Mutual fund", r"WHITEOAK"),
    ("Baroda BNP Paribas MF", "Mutual fund", r"BARODA BNP|^BNP PARIBAS MUTUAL FUND|^BARODA MUTUAL"),
    ("Union MF", "Mutual fund", r"^UNION .*" + MFX),
    ("Mahindra Manulife MF", "Mutual fund", r"MAHINDRA (MANULIFE )?MUTUAL FUND"),
    ("Bajaj Finserv MF", "Mutual fund", r"BAJAJ FINSERV .*" + MFX),
    ("Helios MF", "Mutual fund", r"^HELIOS .*" + MFX),
    ("Old Bridge MF", "Mutual fund", r"OLD BRIDGE .*" + MFX),
    ("ITI MF", "Mutual fund", r"^ITI .*" + MFX),
    ("360 ONE MF", "Mutual fund", r"360 ONE .*" + MFX + r"|^IIFL MUTUAL FUND"),
    ("JM Financial MF", "Mutual fund", r"JM FINANCIAL .*" + MFX),
    ("PGIM India MF", "Mutual fund", r"PGIM INDIA .*" + MFX),
    ("Samco MF", "Mutual fund", r"^SAMCO .*" + MFX),
    ("Groww MF", "Mutual fund", r"^GROWW .*" + MFX + r"|^INDIABULLS MUTUAL FUND"),
    ("Navi MF", "Mutual fund", r"^NAVI .*" + MFX),
    ("Quantum MF", "Mutual fund", r"^QUANTUM .*" + MFX),
    ("Shriram MF", "Mutual fund", r"^SHRIRAM .*" + MFX),
    ("Bank of India MF", "Mutual fund", r"BANK OF INDIA .*" + MFX),
    ("Trust MF", "Mutual fund", r"^TRUST .*MUTUAL FUND"),
    ("NJ MF", "Mutual fund", r"^NJ .*MUTUAL FUND"),
    ("Sun Life (ex-Principal) MF", "Mutual fund", r"^PRINCIPAL .*MUTUAL FUND"),
]
HOUSES = [(n, k, re.compile(p)) for n, k, p in HOUSES]
NOT_DII = re.compile(r"NORGES|GOVERNMENT PENSION FUND GLOBAL|AMERICAN FUNDS|FACTORY MUTUAL|VARIABLE INSURANCE|SUPERANNUATION|"
                     r"MAURITIUS|SINGAPORE|CAYMAN|\bFPI\b|\bLLC\b|\bPTE\b|\bINC\b|\bPLC\b|PORTFOLIO$")
RIGHTS = re.compile(r"-RE\d*$")


def house_of(client):
    c = H.clean(client)
    if not c or NOT_DII.search(c): return None
    for n, k, p in HOUSES:
        if p.search(c): return n
    return None


KIND = {n: k for n, k, _ in HOUSES}
def hid(n): return re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")


# ---------- NSE session (cookie from a normal page first) ----------
_OP = None
_SHOWN = set()
def nse(url, tries=3, home=NSE_HOME):
    global _OP
    if _OP is None:
        _OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        H.fetch(home, tries=2, opener=_OP)
    raw = H.fetch(url, tries=tries, opener=_OP)
    if raw is None: return None
    try: return json.loads(raw.decode("utf-8-sig", "replace"))
    except ValueError:
        key = url.split("?")[0]
        if key not in _SHOWN:
            _SHOWN.add(key); print(f"  not JSON from {key}: {raw[:160]!r}")
        _OP = None   # cookie went stale: start a fresh session next call
        return None


def num(x):
    try: return float(str(x).replace(",", "").strip())
    except Exception: return None


def pdate(s):
    s = (s or "").strip()
    for f in ("%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y"):
        try: return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError: pass
    return None


# ---------- 1) daily FII/DII flows ----------
def update_flows(offline):
    rows = json.loads(FLOWS.read_text()).get("days", []) if FLOWS.exists() else []
    have = {r["d"]: r for r in rows}
    js = None if offline else nse(FLOW_API)
    if isinstance(js, dict): js = js.get("data") or []
    got = {}
    for x in js or []:
        cat = str(x.get("category", "")).upper(); d = pdate(x.get("date"))
        if not d: continue
        side = "dii" if cat.startswith("DII") else "fii" if cat.startswith("FII") or "FPI" in cat else None
        if not side: continue
        got.setdefault(d, {})[side] = [num(x.get("buyValue")), num(x.get("sellValue")), num(x.get("netValue"))]
    for d, v in got.items():
        if "dii" in v and "fii" in v:
            have[d] = {"d": d, "dii": v["dii"], "fii": v["fii"]}
            print(f"flows: {d}  DII net {v['dii'][2]:+,.0f} cr  FII net {v['fii'][2]:+,.0f} cr")
    if not got and not offline: print("flows: NSE gave no FII/DII figures today (kept the stored days)")
    rows = sorted(have.values(), key=lambda r: r["d"])
    FLOWS.write_text(json.dumps({"source": "NSE provisional FII/DII cash market figures (₹ crore)", "days": rows},
                                separators=(",", ":")))
    return rows


def flow_summary(rows):
    if not rows: return None
    last = rows[-1]
    def streak(side):
        sign = 1 if last[side][2] >= 0 else -1; n = 0
        for r in reversed(rows):
            if (r[side][2] >= 0) == (sign > 0): n += 1
            else: break
        return {"side": "buy" if sign > 0 else "sell", "days": n, "full": n < len(rows)}
    m = last["d"][:7]; month = [r for r in rows if r["d"][:7] == m]
    return {"d": last["d"], "dii": last["dii"], "fii": last["fii"],
            "streak": {"dii": streak("dii"), "fii": streak("fii")},
            "mtd": {"month": m, "from": month[0]["d"], "days": len(month),
                    "dii": round(sum(r["dii"][2] for r in month), 2), "fii": round(sum(r["fii"][2] for r in month), 2)},
            "trend": [[r["d"], r["dii"][2], r["fii"][2]] for r in rows[-20:]],
            "tracked": len(rows)}


# ---------- 2) ledger of named fund-house deals ----------
COLS = ["d", "s", "n", "c", "h", "b", "q", "p", "t"]


def load_ledger():
    rows = []
    if LEDGER.exists():
        with gzip.open(LEDGER, "rt") as f:
            for r in csv.DictReader(f):
                rows.append(dict(d=r["d"], s=r["s"], n=r["n"], c=r["c"], h=r["h"], b=int(r["b"]), q=float(r["q"]), p=float(r["p"]), t=r["t"]))
    return rows


def save_ledger(rows):
    rows.sort(key=lambda r: (r["d"], r["s"], r["h"], r["c"], r["b"]))
    with gzip.GzipFile(LEDGER, "wb", mtime=0) as g, io.TextIOWrapper(g, encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS); w.writeheader()
        for r in rows: w.writerow({k: (int(r[k]) if k == "q" else r[k]) for k in COLS})


def add(rows, seen, x):
    c = H.clean(x.get("c", "")); s = (x.get("s") or "").upper()
    if not c or not s or RIGHTS.search(s): return False
    h = house_of(c)
    if not h: return False
    k = (x["d"], s, c, int(x["b"]), int(float(x["q"])))
    if k in seen: return False
    seen.add(k)
    rows.append(dict(d=x["d"], s=s, n=x.get("n") or s, c=c, h=h, b=int(x["b"]), q=float(x["q"]), p=float(x["p"]), t=x.get("t", "BULK").upper()))
    return True


def hist_csv(opt, f, t):
    """NSE's bulk/block history as its CSV download (the JSON form stops at 70 rows)."""
    global _OP
    if _OP is None: nse(NSE_HOME, home=DEALS_HOME)
    raw = H.fetch(HIST_APIS[0].format(opt=opt, f=f, t=t) + "&csv=true", tries=3, opener=_OP)
    if not raw: return None
    txt = raw.decode("utf-8-sig", "replace")
    if "<html" in txt[:300].lower() or "," not in txt[:200]: return None
    out = []
    for r in csv.DictReader(io.StringIO(txt)):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        g = lambda *w: next((v for k, v in r.items() if all(x in k for x in w)), "")
        out.append(dict(d=pdate(g("date")), s=g("symbol"), n=g("security"), c=g("client"), side=g("buy").upper(),
                        q=num(g("quantity")), p=num(g("price"))))
    return out


def seed(rows, seen):
    """Walk NSE's bulk/block history month by month back to SEED_FROM."""
    global _OP
    end = dt.datetime.now(IST).date(); n = 0; total = 0
    for opt, label in (("bulk_deals", "BULK"), ("block_deals", "BLOCK")):
        t = end; fails = 0
        while t >= SEED_FROM:
            f = max(SEED_FROM, t - dt.timedelta(days=29))
            got = hist_csv(opt, f, t)
            if got is None:
                fails += 1; _OP = None; time.sleep(8)
                print(f"  seed {label} {f}..{t}: NSE refused (try {fails})")
                if fails >= 6: print("  NSE keeps refusing: stopping the seed here (re-run later)"); break
                continue
            fails = 0; total += len(got)
            for x in got:
                if not (x["d"] and x["side"][:1] in "BS" and x["q"] and x["p"]): continue
                n += add(rows, seen, dict(d=x["d"], s=x["s"], n=x["n"], c=x["c"], b=1 if x["side"].startswith("B") else 0, q=x["q"], p=x["p"], t=label))
            print(f"  seed {label} {f}..{t}: {len(got)} deals, {len({x['d'] for x in got})} days")
            t = f - dt.timedelta(days=1); time.sleep(1.2)
    print(f"seed: {total} deals read, {n} fund-house deals added")


# ---------- prices in today's share terms ----------
SPLIT = re.compile(r"SPLIT.*?(?:RS|RE)\.?\s*([\d.]+).*?(?:RS|RE)\.?\s*([\d.]+)")
BONUS = re.compile(r"BONUS\s*(\d+)\s*:\s*(\d+)")


def corp_factors(sym):
    js = nse(CA_API.format(s=urllib.request.quote(sym)), tries=2)
    if js is None: return None
    out = []
    for x in js if isinstance(js, list) else js.get("data", []):
        sub = str(x.get("subject", "")).upper().replace(",", ""); ex = pdate(x.get("exDate"))
        if not ex: continue
        m = SPLIT.search(sub)
        if m and float(m.group(1)) > 0 and float(m.group(2)) > 0 and m.group(1) != m.group(2):
            out.append([ex, float(m.group(2)) / float(m.group(1))]); continue
        m = BONUS.search(sub)
        if m and int(m.group(1)) > 0:
            a, b = int(m.group(1)), int(m.group(2)); out.append([ex, b / (a + b)])
    return sorted(out)


def refresh_factors(state, syms, today, all_=False):
    ca = state.setdefault("ca", {})
    due = sorted((s for s in syms if s not in ca or (today - dt.date.fromisoformat(ca[s][0])).days > CA_MAX_AGE),
                 key=lambda s: ca.get(s, ["0"])[0])
    if not all_: due = due[:CA_PER_RUN]
    ok = 0
    for s in due:
        f = corp_factors(s)
        if f is None: continue
        ca[s] = [today.isoformat(), f]; ok += 1; time.sleep(0.4)
    if due: print(f"splits/bonuses: {ok} of {len(due)} stocks looked up")


def factor_after(state, sym, d):
    f = 1.0
    for ex, x in state.get("ca", {}).get(sym, [None, []])[1]:
        if ex > d: f *= x
    return f


# ---------- grading ----------
TIERS = {
    1: ["Tier 1", "Calls that beat the index", "Their buys beat the Nifty 500 at least 60% of the time, and overall"],
    2: ["Tier 2", "Beat the index, hit-and-miss", "Beat the Nifty 500 overall, but under 60% of their buys did"],
    3: ["Tier 3", "Made money, lagged the index", "Their buys are up, but less than the same money in a Nifty 500 fund"],
    4: ["Tier 4", "Calls that lost money", "The shares they bought are worth less than they paid"],
    5: ["Tier 5", "Not enough history", "Fewer than 3 priced buys or under ₹25 crore put in — not graded yet"],
}


def probe():
    """Print what NSE's history API returns, to see its row cap and paging."""
    end = dt.datetime.now(IST).date()
    for days in (0, 3, 29):
        u = HIST_APIS[0].format(opt="bulk_deals", f=end - dt.timedelta(days=days + 3), t=end - dt.timedelta(days=3))
        js = nse(u, home=DEALS_HOME)
        if isinstance(js, dict):
            print(days, "keys:", list(js.keys()), {k: (len(v) if isinstance(v, list) else v) for k, v in js.items() if k != "data" or True and not isinstance(v, list)},
                  "rows:", len(js.get("data", [])), "dates:", sorted({x.get("BD_DT_DATE") for x in js.get("data", [])})[:6])
            if js.get("data"): print("   sample:", json.dumps(js["data"][0])[:300])
        else: print(days, type(js), str(js)[:200])
    for extra in ("&page=2", "&pageNo=2", "&csv=true"):
        raw = H.fetch(HIST_APIS[0].format(opt="bulk_deals", f=end - dt.timedelta(days=32), t=end - dt.timedelta(days=3)) + extra, tries=1, opener=_OP)
        print(extra, raw[:200] if raw else raw)


def main():
    if "--probe" in sys.argv: return probe()
    today = dt.datetime.now(IST).date()
    offline, seeding = "--offline" in sys.argv, "--seed" in sys.argv
    DD.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}

    flows = update_flows(offline)

    rows = load_ledger(); seen = {(r["d"], r["s"], r["c"], r["b"], int(r["q"])) for r in rows}
    before = len(rows)
    if seeding and not offline: seed(rows, seen)
    if DEALS.exists():
        for x in json.loads(DEALS.read_text()).get("deals", []): add(rows, seen, x)
    bse_px = {}
    if not offline:
        _, bse_px = H.bse_bhav(today)
        for x in H.bse_deals(today):
            sym = (bse_px.get(x["code"]) or ("",))[0]
            if sym: x["s"] = sym; add(rows, seen, x)
    print(f"ledger: {len(rows)} fund-house deals ({len(rows) - before} new)")
    save_ledger(rows)

    # prices
    pdate_, bhav = (None, {}) if offline else H.latest_bhav(today)
    closes = state.setdefault("closes", {})
    if bhav:
        for s in {r["s"] for r in rows}:
            if s in bhav: closes[s] = [pdate_, round(bhav[s][0], 2)]
    elif DEALS.exists():
        dj = json.loads(DEALS.read_text())
        for s, c in (dj.get("close") or {}).items():
            if s in {r["s"] for r in rows} and (s not in closes or closes[s][0] <= dj.get("closeDate", "")): closes[s] = [dj.get("closeDate"), c]
    if not offline: refresh_factors(state, {r["s"] for r in rows}, today, all_=seeding)
    price_date = max((v[0] for v in closes.values() if v[0]), default=None)

    idx = []
    with open(IDX) as f:
        for r in csv.DictReader(f): idx.append((r["d"], float(r["c"])))
    idx_d = [d for d, _ in idx]
    def iat(d):
        i = bisect.bisect_right(idx_d, d) - 1
        return idx[i][1] if i >= 0 else None
    idx_now = idx[-1][1]

    def adj(r):  # deal price in today's share terms
        return r["p"] * factor_after(state, r["s"], r["d"])
    def now(s):
        c = closes.get(s); return c[1] if c else None

    # outcome of each buy: until the house's next sell of that stock (bulk/block), else today
    by_hs = defaultdict(list)
    for r in rows: by_hs[(r["h"], r["s"])].append(r)
    calls = defaultdict(list)   # house -> list of call dicts
    for (h, s), L in by_hs.items():
        L.sort(key=lambda r: r["d"])
        for i, r in enumerate(L):
            p0 = adj(r); i0 = iat(r["d"])
            if r["b"] == 1:
                ex = next((x for x in L[i + 1:] if x["b"] == 0 and x["d"] > r["d"]), None)
                p1, i1, how = (adj(ex), iat(ex["d"]), "sold " + ex["d"]) if ex else (now(s), idx_now, "held")
            else:
                p1, i1, how = now(s), idx_now, "since exit"
            if not (p0 and p1 and i0 and i1): ret = exc = None
            else:
                ret = p1 / p0 - 1; exc = ret - (i1 / i0 - 1)
            calls[h].append(dict(d=r["d"], s=s, n=r["n"], b=r["b"], v=r["q"] * r["p"] / CR, ret=ret, exc=exc, how=how, t=r["t"]))

    houses = []
    for h, C in calls.items():
        buys = [c for c in C if c["b"] == 1 and c["ret"] is not None]
        inv = sum(c["v"] for c in buys)
        stocks = {c["s"] for c in buys}
        hit = round(100 * sum(c["exc"] > 0 for c in buys) / len(buys)) if buys else None
        wret = sum(c["ret"] * c["v"] for c in buys) / inv if inv else None
        wexc = sum(c["exc"] * c["v"] for c in buys) / inv if inv else None
        if len(stocks) < 3 or inv < 25: tier = 5
        elif wexc > 0: tier = 1 if hit >= 60 else 2
        elif wret > 0: tier = 3
        else: tier = 4
        C.sort(key=lambda c: c["d"], reverse=True)
        merged = {}   # several schemes of one house, same stock, same day, same side -> one line
        for c in C:
            k = (c["d"], c["s"], c["b"])
            if k in merged: merged[k][3] += c["v"]
            elif len(merged) < 12:
                merged[k] = [c["d"], c["s"], c["b"], c["v"], None if c["ret"] is None else round(100 * c["ret"], 1),
                             None if c["exc"] is None else (c["exc"] > 0 if c["b"] else c["exc"] < 0), c["how"]]
        hist = [x[:3] + [round(x[3], 1)] + x[4:] for x in merged.values()]
        houses.append(dict(id=hid(h), nm=h, k=KIND.get(h, ""), tr=tier, hit=hit, n=len(buys), st=len(stocks), inv=round(inv),
                           ret=None if wret is None else round(100 * wret, 1), exc=None if wexc is None else round(100 * wexc, 1),
                           deals=len(C), first=min(c["d"] for c in C), h=hist))
    houses.sort(key=lambda x: (x["tr"], -(x["hit"] or 0), -x["inv"]))
    HT = {x["nm"]: x for x in houses}

    # recent moves feed
    last = max((r["d"] for r in rows), default=today.isoformat())
    cut = (dt.date.fromisoformat(last) - dt.timedelta(days=RECENT_DAYS)).isoformat()
    recent = []
    agg = defaultdict(lambda: dict(v=0.0, sell=0.0, hs=set(), n=""))
    rk = {}
    for r in sorted((r for r in rows if r["d"] >= cut), key=lambda r: (r["d"], r["q"] * r["p"]), reverse=True):
        x = HT.get(r["h"], {}); c = now(r["s"]); p = adj(r); v = r["q"] * r["p"] / CR
        k = (r["d"], r["s"], r["h"], r["b"])
        if k in rk:   # merge schemes of one house: add value, keep value-weighted price
            m = rk[k]; m["p"] = round((m["p"] * m["_v"] + r["p"] * v) / (m["_v"] + v), 2); m["_v"] += v; m["v"] = round(m["_v"], 1)
            if "BLOCK" in r["t"]: m["t"] = r["t"]
        else:
            rk[k] = dict(d=r["d"], s=r["s"], n=r["n"], id=hid(r["h"]), nm=r["h"], tr=x.get("tr", 5), hit=x.get("hit"),
                         b=r["b"], v=round(v, 1), _v=v, p=round(r["p"], 2), now=c, _f=p / r["p"] if r["p"] else 1, t=r["t"])
            recent.append(rk[k])
        a = agg[r["s"]]; a["n"] = r["n"]
        if r["b"]: a["v"] += r["q"] * r["p"] / CR; a["hs"].add(r["h"])
        else: a["sell"] += r["q"] * r["p"] / CR
    for m in recent:
        f = m.pop("_f"); m.pop("_v")
        m["ch"] = None if not m["now"] else round(100 * (m["now"] / (m["p"] * f) - 1), 1)
    crowd = sorted(([s, a["n"], len(a["hs"]), round(a["v"], 1), round(a["v"] - a["sell"], 1), sorted(a["hs"])]
                    for s, a in agg.items() if a["hs"]), key=lambda z: (-z[2], -z[3]))[:12]
    top = next((m for m in recent if m["b"] == 1 and m["tr"] == 1), None) or next((m for m in recent if m["b"] == 1 and m["tr"] == 2), None)

    tiers = {str(k): v + [sum(1 for x in houses if x["tr"] == k)] for k, v in TIERS.items()}
    out = dict(updated=dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"), lastDeal=last, priceDate=price_date,
               since=min((r["d"] for r in rows), default=None), deals=len(rows), tiers=tiers,
               flows=flow_summary(flows), houses=houses, recent=recent[:150], crowd=crowd,
               spot=dict(top=top, crowd=crowd[0] if crowd else None),
               sources={"daily": "NSE & BSE bulk/block deals with the client named; NSE provisional FII/DII figures",
                        "grading": "Each buy vs the Nifty 500 from the deal date until the house's next bulk/block sale of that stock, else today"})
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    STATE.write_text(json.dumps(state, separators=(",", ":"), sort_keys=True))
    g = {k: v[-1] for k, v in tiers.items()}
    print(f"radar: {len(houses)} houses graded {g}, {len(recent)} moves in the last {RECENT_DAYS} days -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
