#!/usr/bin/env python3
"""
Race to 100: which low-priced NSE shares closed above a price line for the first time?
Writes race/race.json (read by the page), race/state.json (share counts) and race/checks.json (every price correction made, for review).

  prices        NSE bhavcopies, 5 years, kept in the Actions cache (.cache/race_history.csv.gz), not in the repo
  splits/bonus  corporate actions collected by radars.py, applied only when the price really moved by that much
  market cap    BSE, through hni_radar.py; surveillance: NSE ASM/GSM lists
"First time" means the highest close since the history starts (5 years, or since listing). Facts only; not a recommendation.
Run:  python scripts/price_race.py
"""
import csv, gzip, io, json, math, re, sys, threading, time, urllib.error, urllib.request, zipfile, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT / "race"; HIST = ROOT / ".cache" / "race_history.csv.gz"
LINES = [2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200]
YEARS, WIN, STEP = 5, 180, 5        # years of history kept; sessions shown on the page, one point per STEP sessions (a week)
LO, HI = 2, 200                    # price range of the race
MIN_TV = 0.25                      # Rs crore traded on a typical (median) day of the last 20
MAX_CAP = 30000                    # Rs crore; above this a company is not small
MCAP_PER_RUN, MCAP_DAYS = 900, 45
FACT = [1/2, 1/3, 1/4, 1/5, 1/6, 1/10, 1/20, 2/5, 2/3]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30)); iso = lambda d: d.isoformat()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Accept": "*/*", "Referer": "https://www.nseindia.com/"}

# ---------------------------------------------------------------- prices
def url(d):
    if d >= dt.date(2024, 1, 15): return f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
    m = f"{d:%b}".upper(); return f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{d.year}/{m}/cm{d:%d}{m}{d.year}bhav.csv.zip"
def day_file(d):
    """(status, rows): 'ok', 'none' (holiday or not out yet) or 'fail'."""
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url(d), headers=UA), timeout=40) as r: raw = r.read()
            z = zipfile.ZipFile(io.BytesIO(raw)); out = []
            for r in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode("utf-8", "ignore"))):
                g = lambda a, b: (r.get(a) or r.get(b) or "").strip()
                isin = g("ISIN", "isin")
                if g("SctySrs", "SERIES") in ("EQ", "BE", "BZ") and isin.startswith("IN") and not isin.startswith("INF"):   # INF = ETFs and fund units
                    out.append((iso(d), g("TckrSymb", "SYMBOL"), isin, float(g("ClsPric", "CLOSE")), round(float(g("TtlTrfVal", "TOTTRDVAL") or 0) / 1e7, 3), g("FinInstrmNm", "")))
            time.sleep(.25); return d, ("ok" if out else "none"), out
        except urllib.error.HTTPError as e:
            if e.code == 404: time.sleep(.15); return d, "none", []
        except Exception: pass
        time.sleep(4 * (i + 1))
    return d, "fail", []
def history(today):
    start = today - dt.timedelta(days=round(365.25 * YEARS) + 5); cols = ["date", "sym", "isin", "close", "tv"]; names = {}
    h = pd.read_csv(HIST) if HIST.exists() else pd.DataFrame(columns=cols); have = set(h["date"])
    last = max(have) if have else None
    todo = [start + dt.timedelta(days=i) for i in range((today - start).days + 1)]
    if last: todo = [d for d in todo if iso(d) not in have and iso(d) > iso(dt.date.fromisoformat(last) - dt.timedelta(days=12))]
    if today not in todo and iso(today) not in have: todo.append(today)
    print(f"price files to read: {len(todo)}"); new, bad = [], []
    with ThreadPoolExecutor(4) as ex:
        for n, (d, s, rows) in enumerate(ex.map(day_file, todo), 1):
            if s == "fail": bad.append(iso(d))
            for r in rows: new.append(r[:5]); names[r[1]] = r[5] or names.get(r[1], "")
            if n % 250 == 0: print(f"  {n} read")
    if bad: print("could not read:", bad[:20], len(bad))
    # weekends and today's unpublished file may be refused instead of "not found"; a missing trading day may not
    real = [b for b in bad if b != iso(today) and dt.date.fromisoformat(b).weekday() < 5]
    if len(real) > 3 or any(b > iso(today - dt.timedelta(days=8)) for b in real): sys.exit(f"Price files for trading days failed: {real[:10]}. Nothing was written.")
    if new: h = pd.concat([h, pd.DataFrame(new, columns=cols)] if len(h) else [pd.DataFrame(new, columns=cols)], ignore_index=True)
    h = h[h["date"] >= iso(start)].drop_duplicates(["date", "sym"], keep="last"); HIST.parent.mkdir(exist_ok=True); h.to_csv(HIST, index=False, compression="gzip")
    return h, names

# ---------------------------------------------------------------- one company = all symbols and ISINs that belong together
def group(h):
    up = {}
    def f(x):
        while up.setdefault(x, x) != x: up[x] = up[up[x]]; x = up[x]
        return x
    for s, i in h[["sym", "isin"]].drop_duplicates().itertuples(index=False): up[f("S" + s)] = f("I" + i)
    return h["sym"].map(lambda s: f("S" + s))

def adjust(ds, c, events, log, name="", isin=None):
    """Returns (adjusted closes, later-factor per day, first usable index, applied events). events: [[ex date, factor], ...]
    A fall that is not a listed action is corrected only if the ISIN changed too (a face-value split). Without that it may be a demerger or a crash,
    so it is left alone: the old high then stays too high, which can hide a crossing but never invent one."""
    n = len(c); f = np.ones(n); start = 0; used = []; by = {}
    for ex, k in events: by.setdefault(ex, []).append(k)
    done = set()
    for ex, ks in sorted(by.items()):
        i = int(np.searchsorted(ds, ex))
        if i == 0 or i >= n: continue
        r = c[i] / c[i-1]; opts = sorted(set(ks) | {math.prod(ks)}, key=lambda k: abs(math.log(r / k))); k = opts[0]
        if abs(math.log(r / k)) < .25 and abs(math.log(r / k)) < abs(math.log(r)): f[:i] *= k; done.add(i); used.append([ex, round(k, 4)])
        else: log.append([name, ex, "listed action did not match the price, ignored", round(k, 3), round(r, 3)])
    for i in range(1, n):
        if i in done: continue
        r = c[i] / c[i-1]
        if r < .7:
            k = min(FACT, key=lambda k: abs(math.log(r / k)))
            if isin is not None and abs(math.log(r / k)) < .12 and len(set(isin[max(0, i-3):i+4])) > 1: f[:i] *= k; used.append([str(ds[i]), round(k, 4)]); log.append([name, str(ds[i]), "split found: new ISIN and matching price", round(k, 3), round(r, 3)])
            else: log.append([name, str(ds[i]), "big fall, not corrected", None, round(r, 3)])
        elif r > 1.6: start = i; log.append([name, str(ds[i]), "big jump, history restarted here", None, round(r, 3)])
    return c * f, f, start, used

def crossings(p, lines=LINES):
    """[[line, index]] each time a close goes above a line for the first time after day 0."""
    out, h = [], p[0]
    for i in range(1, len(p)):
        if p[i] > h:
            out += [[l, i] for l in lines if h <= l < p[i]]; h = p[i]
    return out

def odds(series):
    """Of shares closing above a line for the first time in at least a year, how many doubled within 250 sessions, and how many were back below the line after 250?
    Prices are put in the share terms of the crossing day, so a later split cannot turn a 200-rupee share into a 20-rupee one."""
    t = {l: [0, 0, 0] for l in LINES if 5 <= l <= 100}
    for adj, f, *_ in series:
        n = len(adj); mx = np.maximum.accumulate(adj)
        for i in range(250, n - 250):
            if adj[i] <= mx[i-1]: continue
            a, b = mx[i-1] / f[i], adj[i] / f[i]
            for l in t:
                if a <= l < b: fut = adj[i+1:i+251] / f[i]; t[l][0] += 1; t[l][1] += bool(fut.max() >= 2 * l); t[l][2] += bool(fut[-1] < l)
    return [[l, *v] for l, v in t.items()]

def after(series, days):
    """What came next for shares priced 2 to 200 on the day they first stood 10%, 20%, 50%, 100% or 200% above their close WIN sessions earlier?
    Each share counts again only after WIN sessions without that gain. 'any' = every such share on every 20th session, for comparison.
    A share that stopped trading keeps its last price. -> {group: {horizon: [cases, median %, % up, % down 20%+, % up 50%+]}}"""
    got = {g: {h: [] for h in (90, 180, 250)} for g in ("10", "20", "50", "100", "200", "any")}; last = len(days) - 1; at = {d: i for i, d in enumerate(days)}
    for adj, f, ds, tv, _ in series:
        n = len(adj); raw = adj / f
        if n < WIN + 21: continue
        mtv = pd.Series(tv).rolling(20).median().to_numpy(); g = np.full(n, -1.); g[WIN:] = adj[WIN:] / adj[:-WIN] - 1; where = np.array([at[d] for d in ds])
        def add(k, i):
            if not (LO <= raw[i] < HI and mtv[i] >= MIN_TV): return
            for h in got[k]:
                if where[i] + h > last: continue
                j = min(int(np.searchsorted(where, where[i] + h, "right")) - 1, n - 1); got[k][h].append(adj[j] / adj[i] - 1)
        for k in ("10", "20", "50", "100", "200"):
            seen = -999
            for i in range(WIN, n):
                if g[i] >= int(k) / 100:
                    if i - seen > WIN: add(k, i)
                    seen = i
        for i in range(WIN, n):
            if where[i] % 20 == 0: add("any", i)
    q = lambda v: [len(v), round(100 * float(np.median(v)), 1), round(100 * float((v > 0).mean())), round(100 * float((v <= -.2).mean())), round(100 * float((v >= .5).mean()))] if len(v) else [0, 0, 0, 0, 0]
    return {k: {str(h): q(np.array(v)) for h, v in x.items()} for k, x in got.items()}

def by_sector(series, days, sector):
    """Does the sector matter? For shares first up 20% in WIN sessions: [cases, doubled within 250 sessions, fell 20%+ by session 250, median %] per sector,
    for all years and for the older and newer half apart, so one can see whether a good sector stayed good. Shares without a sector (often delisted) are left out."""
    last = len(days) - 1; at = {d: i for i, d in enumerate(days)}; mid = (WIN + last - 250) // 2; rec = []
    for adj, f, ds, tv, sym in series:
        n = len(adj); sec = sector(sym)
        if n < WIN + 21 or not sec: continue
        raw = adj / f; mtv = pd.Series(tv).rolling(20).median().to_numpy(); seen = -999
        for i in range(WIN, n):
            if adj[i] / adj[i - WIN] - 1 < .2: continue
            w = at[ds[i]]
            if i - seen > WIN and LO <= raw[i] < HI and mtv[i] >= MIN_TV and w + 250 <= last:
                fut = adj[i+1:i+251]
                if len(fut): rec.append((sec, int(w > mid), fut.max() >= 2 * adj[i], fut[-1] / adj[i] - 1))
            seen = i
    q = lambda v: [len(v), int(sum(x[2] for x in v)), int(sum(x[3] <= -.2 for x in v)), round(100 * float(np.median([x[3] for x in v])), 1)] if v else [0, 0, 0, 0]
    return {"split": str(days[mid]), "sectors": {s: {"all": q([x for x in rec if s in ("All", x[0])]), "old": q([x for x in rec if s in ("All", x[0]) and not x[1]]), "new": q([x for x in rec if s in ("All", x[0]) and x[1]])} for s in ["All"] + sorted({x[0] for x in rec})}}

# ---------------------------------------------------------------- build
def build(h, names, ca, surv, caps, small, log, sector=lambda s: ""):
    h = h.copy(); h["g"] = group(h); h = h.sort_values(["g", "date"]).drop_duplicates(["g", "date"], keep="last")
    days = np.array(sorted(h["date"].unique())); last, win = days[-1], days[-WIN:]; pos = {d: i for i, d in enumerate(days)}; series, stocks = [], []
    for g, x in h.groupby("g", sort=False):
        ds, c = x["date"].to_numpy(str), x["close"].to_numpy(float); syms = list(dict.fromkeys(x["sym"])); sym = x["sym"].iloc[-1]; ok = c > 0; ds, c, tv = ds[ok], c[ok], x["tv"].to_numpy(float)[ok]
        if len(c) < 30: continue
        sub = []; adj, f, st, used = adjust(ds, c, [e for s in syms for e in ca.get(s, [])], sub, sym, x["isin"].to_numpy(str)[ok])
        series.append((adj[st:], f[st:], ds[st:], tv[st:], sym))
        if ds[-1] != last or not LO <= adj[-1] < HI: continue
        log += sub; ds, adj, tv = ds[st:], adj[st:], tv[st:]
        if len(adj) < WIN + 10 or ds[0] >= win[0]: continue
        tv20 = float(np.median(tv[-20:]))
        if tv20 < MIN_TV or not small(sym): continue
        before = ds < win[0]; hi = float(adj[before].max()); p, cur = [], float(adj[before][-1]); m = dict(zip(ds, adj))
        for d in win: cur = float(m.get(d, cur)); p.append(cur)
        wk = lambda i: -(-(i + 1) // STEP)                  # session of the window -> weekly point that first includes it
        hits = [[l, wk(i - 1), str(win[i - 1])] for l, i in crossings([hi] + p)]
        # the same against the previous 250 sessions only ("first time in a year")
        full = np.concatenate([adj[before], p]); k = len(full) - WIN; h1 = []
        for i in range(WIN): m1 = full[max(0, k + i - 250):k + i].max(); h1 += [[l, wk(i), str(win[i])] for l in LINES if m1 <= l < p[i]]
        hi1 = float(full[max(0, len(full) - 250):k].max())
        # listed inside the 5 years (or history restarted): say since when
        late = pos[ds[0]] > 15
        stocks.append({"s": sym, "k": sector(sym), "n": names.get(sym) or sym, "p": [round(v, 2) for v in ([float(adj[before][-1])] + p)[::STEP]], "hi": round(hi, 2), "h": hits, "hi1": round(hi1, 2), "h1": h1, "v": round(float(tv[-1]), 2), "tv": round(tv20, 2), "a": surv.get(sym, ""), "c": [e for e in used if e[0] >= win[0]], "since": str(ds[0]) if late else "", "y1": bool(pos[ds[0]] > len(days) - 250), "_raw": float(c[-1])})
    cap = caps([(s["s"], s["_raw"]) for s in stocks])
    for s in stocks: s["mc"] = cap.get(s["s"]); s.pop("_raw")
    stocks = [s for s in stocks if not (s["mc"] and s["mc"] > MAX_CAP)]
    stocks.sort(key=lambda s: -s["tv"])
    return {"date": str(last), "from": str(days[0]), "win": WIN, "days": [str(d) for d in days[-WIN - 1:][::STEP]], "lines": LINES, "minTv": MIN_TV, "maxCap": MAX_CAP, "odds": odds(series), "after": after(series, days), "sec": by_sector(series, days, sector), "stocks": stocks}

def backers(hni, promoter, shown):
    """Recent deals from the HNI and Promoter Radars: symbol -> [[H or P, side, who, Rs crore, last date, tier], ...]. side: 1 bought, 0 sold, 2 both in similar size."""
    by, out = {}, {}
    for x in hni.get("recent", []):
        if x["s"] in shown: g = by.setdefault((x["s"], x["nm"]), [0, 0, "", x.get("tr")]); g[0 if x["b"] else 1] += x["v"] or 0; g[2] = max(g[2], x["d"])
    for (s, nm), (b, v, d, tr) in by.items():
        side = 2 if min(b, v) > .7 * max(b, v) else int(b > v); out.setdefault(s, []).append(["H", side, nm, round(max(b, v) if side == 2 else abs(b - v), 2), d, tr])
    for x in promoter.get("moves", []):
        if x["s"] in shown: who = x["who"][0] if x.get("who") else "Promoter"; n = (x.get("np") or 1) - 1; out.setdefault(x["s"], []).append(["P", int(x["b"]), who + (f" and {n} more" if n > 0 else ""), x["v"], x["d"], x.get("tr")])
    return {s: sorted(v, key=lambda z: (z[0] != "P", -z[3]))[:6] for s, v in out.items()}

def main():
    import hni_radar as H
    today = dt.datetime.now(IST).date(); OUT.mkdir(exist_ok=True); h, names = history(today)
    ca = json.load(gzip.open(ROOT / "smartmoney/radars/state.json.gz", "rt"))["ca"]
    surv = H.surveillance(); print("surveillance", len(surv))
    old = json.loads((OUT / "race.json").read_text()) if (OUT / "race.json").exists() else {}
    if not surv and old: surv = {s["s"]: s["a"] for s in old["stocks"] if s["a"]}; print("surveillance list not available: kept yesterday's")
    sec = {r["nse_symbol"]: r for r in csv.DictReader(open(ROOT / "smartmoney/hni/secmaster.csv")) if r["nse_symbol"]}
    sf = OUT / "state.json"; sh = json.loads(sf.read_text())["shares"] if sf.exists() else {}
    for s, v in json.loads((ROOT / "smartmoney/hni/state.json").read_text()).get("shares", {}).items():
        if s not in sh or sh[s][1] < v[1]: sh[s] = v
    def caps(want):
        stale = iso(today - dt.timedelta(days=MCAP_DAYS)); todo = []
        for s, _ in want:
            if s in sh:
                for ex, k in ca.get(s, []):
                    if sh[s][1] < ex <= iso(today): sh[s] = [round(sh[s][0] / k), ex]
            if (s not in sh or sh[s][1] < stale) and s in sec and sec[s]["bse_scrip_code"]: todo.append(s)
        px = dict(want); got = miss = 0
        for s in todo[:MCAP_PER_RUN]:
            mc = H.bse_mcap(sec[s]["bse_scrip_code"])
            if mc: sh[s] = [round(mc * 1e7 / px[s]), iso(today)]; got += 1
            else:
                miss += 1
                if miss > 25 and not got: print("BSE is refusing market caps"); break
            time.sleep(.35)
        sf.write_text(json.dumps({"shares": {s: sh[s] for s, _ in want if s in sh}}, separators=(",", ":")))
        r = {s: round(sh[s][0] * p / 1e7, 1) for s, p in want if s in sh}; print(f"market cap: {len(r)} of {len(want)} ({got} looked up, {miss} refused)"); return r
    nm = {s: re.sub(r"(?i)\s*\b(limited|ltd\.?)\s*$", "", r["security"]).strip() for s, r in sec.items()}
    for s, n in names.items(): nm.setdefault(s, re.sub(r"(?i)\s*\b(limited|ltd\.?)\s*$", "", n).strip().title())
    for s in old.get("stocks", []): nm.setdefault(s["s"], s["n"])
    log = []; r = build(h, nm, ca, surv, caps, lambda s: sec.get(s, {}).get("mcap_category") not in ("Large Cap", "Mid Cap"), log, lambda s: sec.get(s, {}).get("sector") or "")
    if len(r["stocks"]) < 100: sys.exit(f"Only {len(r['stocks'])} shares came out. Nothing was written.")
    j = lambda p: json.loads((ROOT / p).read_text()) if (ROOT / p).exists() else {}
    bk = backers(j("smartmoney/hni/radar.json"), j("smartmoney/radars/promoter.json"), {s["s"] for s in r["stocks"]})
    for s in r["stocks"]: s["d"] = bk.get(s["s"], [])
    r["updated"] = f"{dt.datetime.now(IST):%Y-%m-%d %H:%M} IST"
    (OUT / "race.json").write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":"))); shown = {s["s"] for s in r["stocks"]}
    (OUT / "checks.json").write_text(json.dumps([x for x in log if x[0] in shown], indent=0))
    print(f"{r['date']}: {len(shown)} shares, {sum(any(x[2] == r['date'] for x in s['h']) for s in r['stocks'])} first-time-in-5-years and {sum(any(x[2] == r['date'] for x in s['h1']) for s in r['stocks'])} first-time-in-a-year crossings today, {len(log)} corrections to review"); print("odds", r["odds"]); print("after", r["after"])
if __name__ == "__main__": main()
