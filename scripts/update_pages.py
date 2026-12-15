#!/usr/bin/env python3
"""
Keeps the plain-HTML (Google-readable) part of some 9amtraders.com pages fresh.

  calendar  /ipo-calendar/   the IPO cards + "updated" date, from ipos.json
  gold      the merged gold & silver page: daily log, snapshot numbers, from gold/data/latest.json
  dii       /dii-radar/      the whole page, from widget/dii-radar-page.html

It only replaces known parts of pages that already exist. If a part is not found exactly once, that page is
left untouched and the job fails, so a hand edit in WordPress is never silently overwritten.
Usage: update_pages.py calendar gold dii      (add --dry DIR to read page backups from DIR and write DIR/new-*.html)
"""
import html, json, re, sys, urllib.parse
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NOW = dt.datetime.now(IST)
TODAY = NOW.date()
SITE = "https://9amtraders.com"
GOLD = "9-am-gold-price-silver-price-today-sasta-ya-mahanga"


def once(pattern, repl, text, what):
    new, n = re.subn(pattern, lambda m: repl, text, flags=re.S)
    if n != 1:
        raise RuntimeError(f"{what}: expected 1 match, found {n}; page left untouched")
    return new


# ---------------------------------------------------------------- IPO calendar
def d(s):
    return dt.date.fromisoformat(s) if isinstance(s, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", s) else None


def wd(x, n):
    while n:
        x += dt.timedelta(days=1)
        n -= x.weekday() < 5
    return x


def f(x):
    return f"{x.day} {x:%b}"


def card(i):
    e = lambda v: html.escape(str(v or ""), quote=True)
    o, c = d(i.get("open")), d(i.get("close"))
    if not o or not c:
        return None
    a, l = d(i.get("allotment")), d(i.get("listing"))
    ae, le = not a, not l
    a, l = a or wd(c, 1), l or wd(c, 3)
    if (TODAY - l).days > 8 or (o - TODAY).days > 45:
        return None
    if TODAY < o:
        st, cls, stage, pill = "upcoming", "upcoming", 0, f"Opens {f(o)}"
    elif TODAY <= c:
        st, cls, stage, pill = "open", "open", 1, f"Open — bid till {f(c)}"
    elif TODAY < a or (TODAY == a and NOW.hour < 18):
        st, cls, stage, pill = "wait", "wait", 2, f"Allotment {'expected' if ae else 'on'} {f(a)}"
    elif TODAY < l:
        st, cls, stage, pill = "wait", "out", 2, "Allotment status is out"
    else:
        st, cls, stage, pill = "listed", "listed", 3, f"Listed on {f(l)}"
    tl = "".join(f'<div class="{"now" if k == stage else ""}"><b>{f(x)}{"*" if est else ""}</b>{n}</div>'
                 for k, (n, x, est) in enumerate((("Opens", o, 0), ("Closes", c, 0), ("Allotment", a, ae), ("Listing", l, le))))
    sub = i.get("sub") or {}
    chance = (f'<p class="chance">Retail subscription: <b>{e(sub["retail"])}x</b>{"" if sub.get("final") else " when last checked"}</p>'
              if sub.get("retail") else "")
    A = lambda cl, path, t: f'<a class="{cl}" href="{SITE}/{path}/" target="_blank" rel="noopener">{t}</a>'
    btn = (A("join alt", "ipo-analyzer-india", "See analysis") if st == "listed" else
           A("join", "ipo-allotment-status-today", "Check allotment") if st == "wait" else
           A("join", "ipo-analyzer-india", "Analyse this IPO") + A("join alt", "ipo-allotment-status-today", "Check allotment"))
    key = e(" ".join([i["name"], *(i.get("aka") or [])]).lower())
    return (("open", "upcoming", "wait", "listed").index(st), o,
            f'  <article class="card{" " + st if st in ("open", "upcoming") else ""}" data-status="{st}" data-n="{key}"><h3>{e(i["name"])} IPO</h3>'
            f'<div class="tags"><span class="status {cls}">{pill}</span><span class="tag">{e(i.get("board"))}</span>'
            f'{"<span class=" + chr(34) + "tag" + chr(34) + ">" + e(i["band"]) + "</span>" if i.get("band") else ""}</div>'
            f'<div class="tl">{tl}</div>{chance}<div class="btns">{btn}</div></article>')


def calendar(raw):
    j = json.loads((ROOT / "ipos.json").read_text(encoding="utf-8"))
    cards = sorted(filter(None, (card(i) for i in j["ipos"] if not i.get("archived"))), key=lambda x: x[:2])
    if not cards:
        raise RuntimeError("calendar: no current IPOs in ipos.json; page left untouched")
    raw = once(r'(?<=<div class="grid" id="n9ipc-list">).*?(?=</div>\s*<div class="loading" id="n9ipc-loading">)',
               "\n" + "\n".join(c[2] for c in cards) + "\n", raw, "calendar list")
    raw = once(r'(?<=<span id="n9ipc-upd">)[^<]*', f"IPO list updated {f(d(j['updated']))} · * = expected date", raw, "calendar date")
    return once(r'(?<=<span id="n9ipc-yr">)\d{4}', str(TODAY.year), raw, "calendar year")


# ---------------------------------------------------------------- gold & silver
def inr(n):
    s = str(int(round(n)))
    h, t = s[:-3], s[-3:]
    while len(h) > 2:
        h, t = h[:-2], h[-2:] + "," + t
    return "₹" + (h + "," + t if h else t)


def gold(raw):
    j = json.loads((ROOT / "gold/data/latest.json").read_text(encoding="utf-8"))
    days = j["daily30"]
    last = days[-1]
    if last["date"] != j["date"] or j["band"] not in ("cheap", "fair", "expensive", "very_expensive"):
        raise RuntimeError("gold: data looks incomplete; page left untouched")
    nice = lambda s: f"{d(s).day} {d(s):%b %Y}"
    day = nice(j["date"])
    rows = "".join(f'<tr class=""><td class="">{nice(x["date"])}</td><td class="n">{inr(x["india_24"])}</td>'
                   f'<td class="n">{inr(x["inr_10g"])}</td></tr>' for x in reversed(days))
    raw = once(r'(?<=<tbody id="n9dlog">).*?(?=</tbody>)', rows, raw, "gold daily log")
    raw = once(r'var G_DAILY=\[\[.*?\]\];', "var G_DAILY=" + json.dumps([[x["date"], round(x["india_24"])] for x in days]) + ";", raw, "gold series")
    color = {"cheap": "#1f8a52", "fair": "#c9a227", "expensive": "#e07b28", "very_expensive": "#c1272d"}[j["band"]]
    snap = (f'var G_SNAP={{date:"{day}",k24:{round(last["india_24"])},zone:"{j["band"].replace("_", " ").capitalize()}",'
            f'reading:{round(j["percentile"])},gap:{j["stretch"] * 100:.1f},avg12:{round(j["avg12"])},color:"{color}"}};')
    raw = once(r'var G_SNAP=\{.*?\};', snap, raw, "gold snapshot")
    raw = once(r'(?<=snapshot from gold/render\.py \()[^)]*', day, raw, "gold comment")
    raw = once(r'(?<=World Bank Pink Sheet\. )(?:Snapshot|Updated) \d+ \w+ \d{4}\.', f"Updated {day}.", raw, "gold note")
    line = (f'<p class="n9-note" id="n9-static"><b>Gold price on {day}:</b> estimated India 24K rate {inr(last["india_24"])} per 10 g '
            f'({inr(last["india_24"] / 10)} per gram), before GST and making charges. International price {inr(last["inr_10g"])} per 10 g.</p>\n')
    raw = re.sub(r'<p class="n9-note" id="n9-static">.*?</p>\n', "", raw, flags=re.S)
    return once(r'(?=<p class="n9-note">History: international)', line, raw, "gold price line")


# ---------------------------------------------------------------- DII radar
def dii(_raw):
    t = (ROOT / "widget/dii-radar-page.html").read_text(encoding="utf-8")
    body = re.search(r"<body[^>]*>(.*)</body>", t, re.S).group(1)
    head = t[:t.index("<body")]
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", head, re.S))
    # keep the tool's styles inside its own box, so they cannot change the site's header, footer or fonts
    css = css.replace("html,body{margin:0}", "")
    css, n = re.subn(r"(?m)^body\{", "#dii9{", css)
    css = re.sub(r"(?m)^\*\{", "#dii9 *{", css)
    css = re.sub(r"(?m)^h1,h2,h3\{", "#dii9 h1,#dii9 h2,#dii9 h3{", css)
    css = re.sub(r"(?m)^button\{", "#dii9 button{", css)
    if n != 1:
        raise RuntimeError("dii: page styles changed shape; page left untouched")
    return f'<div id="dii9">\n<style>{css}</style>\n{body.strip()}\n</div>'


JOBS = {"calendar": ("ipo-calendar", calendar), "gold": (GOLD, gold), "dii": ("dii-radar", dii)}


def unwrap(raw):
    return re.sub(r"\n?<!-- /wp:html -->\s*$", "", re.sub(r"^\s*<!-- wp:html -->\n?", "", raw))


def main():
    args = sys.argv[1:]
    dry = Path(args[args.index("--dry") + 1]) if "--dry" in args else None
    bad = 0
    for k in [a for a in args if a in JOBS]:
        slug, fn = JOBS[k]
        try:
            if dry:
                new = fn(unwrap(json.loads((dry / f"{slug[:60]}.json").read_text())["raw"]))
                (dry / f"new-{k}.html").write_text(new, encoding="utf-8")
                print("dry", k, len(new)); continue
            from publish_investor_pages import API, call, wrap
            page = None
            for kind in ("pages", "posts"):
                base = f"{API[:-5]}{kind}"
                got = call("GET", base + "?" + urllib.parse.urlencode({"slug": slug, "status": "publish", "context": "edit"}))
                if got:
                    page = got[0]; break
            if not page:
                raise RuntimeError(f"{slug}: no published page")
            raw = page["content"]["raw"]
            if raw.count("<!-- wp:") != 1 or not raw.lstrip().startswith("<!-- wp:html -->"):
                raise RuntimeError(f"{slug}: page is no longer a single HTML block; left untouched")
            new = wrap(fn(unwrap(raw)))
            if new.strip() == raw.strip():
                print("unchanged", slug); continue
            call("POST", f"{base}/{page['id']}", {"content": new})
            print("updated", slug, page["id"])
        except (RuntimeError, KeyError, ValueError) as ex:
            print(f"FAILED {k}: {ex}", file=sys.stderr); bad = 1
    sys.exit(bad)


if __name__ == "__main__":
    main()
