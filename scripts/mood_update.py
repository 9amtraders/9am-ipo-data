#!/usr/bin/env python3
"""
Adds the missing trading days to the Market Mood Meter page (page 1029).
The page keeps its Nifty history in one packed string: per day 1 char gap in days, 4 chars close x10, 2 chars P/E x10, base 32.
New days come from NSE's end-of-day index file (Nifty 50 close and P/E). Nothing else on the page changes.
"""
import csv, datetime as dt, io, re, sys, time, urllib.error, urllib.request
URL = "https://nsearchives.nseindia.com/content/indices/ind_close_all_{:%d%m%Y}.csv"
D = "0123456789abcdefghijklmnopqrstuv"
def b32(n, w):
    s = ""
    while n: s = D[n % 32] + s; n //= 32
    if len(s) > w: raise RuntimeError("number too big for the page's format")
    return s.rjust(w, "0")
def day(d):
    for i in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(URL.format(d), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36", "Referer": "https://www.nseindia.com/"}), timeout=30)
            for x in csv.DictReader(io.StringIO(r.read().decode("utf-8-sig"))):
                x = {k.strip(): (v or "").strip() for k, v in x.items() if k}
                if x.get("Index Name", "").lower() == "nifty 50":
                    if x.get("Index Date") != f"{d:%d-%m-%Y}": return None
                    return float(x["Closing Index Value"].replace(",", "")), float(x["P/E"])
            return None
        except urllib.error.HTTPError as e:
            if e.code == 404: return None      # holiday, or today's file is not out yet
        except (OSError, ValueError, KeyError): pass
        time.sleep(4)
    raise RuntimeError(f"NSE file for {d} could not be read")
def update(raw_page, today):
    m = re.search(r"var RAW = '([0-9a-v]+)';\s*var START = '(\d{4}-\d\d-\d\d)';", raw_page)
    if not m or len(m[1]) % 7: raise RuntimeError("mood data not found in the page; left untouched")
    s = m[1]; last = dt.date.fromisoformat(m[2]) + dt.timedelta(days=sum(int(s[i], 32) for i in range(0, len(s), 7)))
    prev = int(s[-6:-2], 32) / 10; print("MOOD last day on page", last, prev, int(s[-2:], 32) / 10); d = last; add = []
    while d < today:
        d += dt.timedelta(days=1)
        if d.weekday() > 4 and d < today and not day(d): continue      # weekends only count if NSE held a session
        got = day(d)
        if not got: continue
        c, pe = got
        if not (abs(c / prev - 1) < .15 and 8 < pe < 60): raise RuntimeError(f"odd Nifty figures for {d}: {got}")
        add.append(b32((d - last).days, 1) + b32(round(c * 10), 4) + b32(round(pe * 10), 2)); print("MOOD add", d, c, pe); last, prev = d, c; time.sleep(.4)
    return (raw_page[:m.end(1)] + "".join(add) + raw_page[m.end(1):]) if add else None
if __name__ == "__main__":
    from publish_investor_pages import API, call
    root = API[:-5]; today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    try:
        p = call("GET", f"{root}pages/1029?context=edit")
        new = update(p["content"]["raw"], today)
        if new: call("POST", f"{root}pages/1029", {"content": new}); print("MOOD page updated")
        else: print("MOOD already current")
    except RuntimeError as e: print("MOOD FAILED", e, file=sys.stderr); sys.exit(1)
