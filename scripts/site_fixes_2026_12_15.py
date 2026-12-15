#!/usr/bin/env python3
"""One-time page corrections of 15 Dec 2026. Safe to run again: each change is skipped if already made.
Originals are kept on the site-backup-20261215-1244 branch."""
import json, re, sys
from publish_investor_pages import API, call, wrap

ROOT = API[:-5]
NOTE = ('<p id="n9-sample-note" style="margin:0 0 14px;padding:12px 16px;border-radius:10px;background:#fff4dc;color:#5c3b00;'
        'font-size:15px;line-height:1.5;font-weight:600">Design preview: the names, trades and figures on this page are sample data, '
        'not real market activity. Live data: <a style="color:#14275a" href="https://9amtraders.com/hni-radar/">HNI Radar</a> · '
        '<a style="color:#14275a" href="https://9amtraders.com/dii-radar/">DII Radar</a></p>\n')
CONSENSUS = """<meta name="robots" content="noindex, follow">
<div id="n9cr" style="max-width:760px;margin:30px auto;padding:34px 26px;border-radius:18px;background:#0a1a3f;color:#eef1fa;line-height:1.6">
<h1 style="color:#fff;font-size:34px;line-height:1.15;margin:0 0 12px">Consensus Radar</h1>
<p style="margin:0 0 18px">This page will show the stocks that several groups of big investors are buying at the same time. It is being rebuilt on live data and is not ready yet.</p>
<p style="margin:0 0 10px;font-weight:700">Live today:</p>
<ul style="margin:0;padding-left:20px">
<li><a style="color:#ffd27a" href="https://9amtraders.com/hni-radar/">HNI Radar: what big individual investors are buying</a></li>
<li><a style="color:#ffd27a" href="https://9amtraders.com/dii-radar/">DII Radar: what fund houses and insurers are buying</a></li>
<li><a style="color:#ffd27a" href="https://9amtraders.com/nse-bulk-and-block-deals-tracker/">Bulk and block deals tracker</a></li>
</ul></div>"""
NOINDEX = PLUGIN_DEFAULT = {"_thinkrank_robots_meta_enabled": 0, "_thinkrank_robots_meta": "[]"}   # the tag in the page does the work
bad = 0


def step(name, fn):
    global bad
    try:
        print(name, "->", fn())
    except RuntimeError as e:
        bad = 1; print(name, "-> FAILED", e, file=sys.stderr)


def get(kind, i):
    return call("GET", f"{ROOT}{kind}/{i}?context=edit")


def sample(i):
    def go():
        raw = get("pages", i)["content"]["raw"]
        if "ample data" not in raw:
            return "no sample data any more, skipped"
        new = raw.replace('<meta name="robots" content="index, follow">', '<meta name="robots" content="noindex, follow">')
        if "n9-sample-note" not in new:
            if new.count('<header class="head card">') != 1:
                raise RuntimeError("page layout changed")
            new = new.replace('<header class="head card">', NOTE + '<header class="head card">')
        r = call("POST", f"{ROOT}pages/{i}", {"content": new, "meta": NOINDEX})
        return f"labelled, noindex {r['meta'].get('_thinkrank_robots_meta')}"
    return go


def consensus():
    raw = get("pages", 900997)["content"]["raw"]
    if 'id="n9cr"' in raw:
        return "already done"
    if 'Government <span class="r">Radar</span>' not in raw:
        raise RuntimeError("page no longer holds the Government Radar; left alone")
    call("POST", f"{ROOT}pages/900997", {"content": wrap(CONSENSUS), "meta": NOINDEX}); return "replaced"


def moved():
    # ThinkRank ignores the setting sent through the API, so the tag goes in the page itself (Google obeys the stricter tag)
    raw = get("posts", 1031)["content"]["raw"]
    tag = '<meta name="robots" content="noindex, follow">'
    if tag not in raw:
        if raw.count("<!-- wp:html -->") != 1:
            raise RuntimeError("page layout changed")
        raw = raw.replace("<!-- wp:html -->", "<!-- wp:html -->\n" + tag)
    call("POST", f"{ROOT}posts/1031", {"content": raw, "meta": PLUGIN_DEFAULT}); return "noindex tag added"


def elementor_cache():
    """Same as Elementor > Tools > Clear Files & Data: pages are rebuilt from their saved content on the next visit."""
    call("DELETE", ROOT.replace("wp/v2/", "elementor/v1/cache")); return "cleared"


def plugin_default():
    for i in (901006, 901009, 901000, 900997):
        call("POST", f"{ROOT}pages/{i}", {"meta": PLUGIN_DEFAULT})
    return "reset"


def swap(i, pairs):
    def go():
        p = get("pages", i); el = p["meta"]["_elementor_data"]; raw = p["content"]["raw"]; n = 0
        new = el
        for a, b in pairs:
            n += new.count(a); new = new.replace(a, b); raw = raw.replace(a, b)
        if not n:
            return "already done"
        json.loads(new)
        call("POST", f"{ROOT}pages/{i}", {"content": raw, "meta": {"_elementor_data": new}})
        if get("pages", i)["meta"]["_elementor_data"] != new:
            raise RuntimeError("saved text differs from what was sent")
        return f"{n} changes"
    return go


step("promoter radar", sample(901006)); step("government radar", sample(901009)); step("fii vs dii", sample(901000))
step("consensus radar", consensus)
step("why the market moved", moved)
step("ipo analyzer disclaimer", swap(1119, [("[SEBI registration status and number]. ", "")]))
step("courses page: Scout classes", swap(702, [(">10 classes<", ">12 classes<"), (" 10 classes<", " 12 classes<"),
                                               ("A 10-class live", "A 12-class live"), ("10 live classes", "12 live classes")]))
step("seo plugin fields", plugin_default); step("elementor cache", elementor_cache)
sys.exit(bad)
