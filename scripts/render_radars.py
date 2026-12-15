#!/usr/bin/env python3
"""
Writes the four radar pages as finished HTML (all numbers already in the page: no loading step for visitors or Google),
and with --publish puts them on the site. Only the content of the four existing pages is replaced.
"""
import datetime as dt, html, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; RD = ROOT / "smartmoney/radars"; OUT = ROOT / "build/radars"; SITE = "https://9amtraders.com"
E = lambda x: html.escape(str(x if x is not None else ""), quote=True)
D = lambda s, y=False: (lambda d: f"{d.day} {d:%b}" + (f" {d:%Y}" if y else ""))(dt.date.fromisoformat(s))
def ind(n, dec=0):
    s = f"{abs(n):.{dec}f}"; i, _, f = s.partition("."); h, t = i[:-3], i[-3:]
    while len(h) > 2: h, t = h[:-2], h[-2:] + "," + t
    return (h + "," if h else "") + t + ("." + f if f else "")
def cr(v, sign=False):
    a = abs(v); s = f"₹{ind(a)} cr" if a >= 10 else f"₹{a:.1f} cr" if a >= 1 else f"₹{a * 100:.0f} lakh"
    return (("+" if v > 0 else "−" if v < 0 else "") if sign else "") + s
pc = lambda v: "–" if v is None else f"{'+' if v > 0 else '−' if v < 0 else ''}{ind(abs(v), 1)}%"
cl = lambda v: "" if v is None or not v else "up" if v > 0 else "dn"
rs = lambda v: "–" if v is None else "₹" + ind(v, 2)
TC = {1: "#19c37d", 2: "#8be04e", 3: "#f5b301", 4: "#ff5d6c", 5: "#8fa3cf"}
CSS = """#n9r{--c:#0f2350;--c2:#16305f;--ln:rgba(255,255,255,.1);--tx:#eef3ff;--mu:#a9bae0;--g:#3ddc9c;--r:#ff8089;max-width:760px;margin:0 auto;padding:16px 14px 26px;border-radius:20px;background:linear-gradient(180deg,#081634,#0a1a3f 40%,#081430);color:var(--tx);font:500 15px/1.5 Inter,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
#n9r *{box-sizing:border-box}#n9r h1,#n9r h2,#n9r h3{color:#fff;line-height:1.2;margin:0;font-family:inherit}#n9r h1{font-size:34px;font-weight:900;letter-spacing:-.02em;margin:10px 0 8px}#n9r h1 i{font-style:normal;color:var(--g)}
#n9r h2{font-size:19px;font-weight:800;margin:26px 2px 4px}#n9r p{margin:0 0 10px;color:var(--mu)}#n9r p b,#n9r li b{color:var(--tx)}#n9r a{color:#ffd27a}
#n9r .bx{background:linear-gradient(180deg,var(--c),#0a1a3f);border:1px solid var(--ln);border-radius:16px;padding:14px 15px;margin-top:11px}
#n9r .lv{display:inline-block;background:rgba(30,201,138,.16);color:#7af0c5;border-radius:99px;font-size:12px;font-weight:800;padding:4px 11px}
#n9r .k{display:grid;grid-template-columns:repeat(2,1fr);gap:9px;margin-top:12px}#n9r .k div{background:#0a1a3f;border:1px solid var(--ln);border-radius:12px;padding:11px 12px}#n9r .k small,#n9r small{color:var(--mu);font-size:12.5px;display:block;font-weight:500}#n9r .k b{font-size:20px;font-weight:900;display:block}
#n9r .up{color:var(--g)}#n9r .dn{color:var(--r)}#n9r .rw{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}#n9r .rw>:last-child{text-align:right;flex:none;max-width:48%}#n9r .nm{font-weight:800;font-size:16px}
#n9r .tg{display:inline-block;font-size:12px;font-weight:800;border-radius:8px;padding:3px 9px;background:var(--c2);color:var(--tx);margin:6px 5px 0 0}#n9r .tg.b{background:rgba(30,201,138,.18);color:#7af0c5}#n9r .tg.s{background:rgba(226,55,68,.2);color:#ff9aa2}#n9r .tr{color:#06121a}
#n9r details summary{cursor:pointer;color:var(--mu);font-size:13px;font-weight:700;margin-top:9px;min-height:26px}#n9r details[open] summary{margin-bottom:6px}#n9r .ln{display:flex;justify-content:space-between;gap:10px;padding:7px 0;border-top:1px solid var(--ln);font-size:13.5px}#n9r .ln>:last-child{text-align:right;flex:none}
#n9r input{width:100%;background:#0a1a3f;border:1px solid var(--ln);border-radius:12px;padding:13px 14px;color:#fff;font-size:16px;margin-top:14px;font-family:inherit}#n9r input::placeholder{color:var(--mu)}
#n9r .bar{display:flex;height:16px;border-radius:99px;overflow:hidden;margin:10px 0 6px;background:var(--c2)}#n9r .bar i{display:block}#n9r .tw{overflow-x:auto;margin-top:10px}#n9r table{width:100%;border-collapse:collapse;font-size:13.5px;margin:0}#n9r th,#n9r td{padding:8px 7px;border:0;border-bottom:1px solid var(--ln);text-align:right;background:none;color:var(--tx);white-space:nowrap}#n9r th{color:var(--mu);font-weight:700;white-space:normal}#n9r td:first-child,#n9r th:first-child{text-align:left;white-space:normal}#n9r td.up{color:var(--g)}#n9r td.dn{color:var(--r)}
#n9r .nt{font-size:13px;color:var(--mu);border-top:1px solid var(--ln);padding-top:12px;margin-top:18px}#n9r .lk{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}#n9r .lk a{background:var(--c2);border-radius:10px;padding:9px 12px;text-decoration:none;color:#fff;font-weight:700;font-size:13.5px}#n9r .em{padding:16px;text-align:center;color:var(--mu)}"""
LINKS = [("fii-vs-dii-today", "FII vs DII"), ("promoter-radar", "Promoter Radar"), ("government-radar", "Government Radar"), ("consensus-radar", "Consensus Radar"), ("dii-radar", "DII Radar"), ("hni-radar", "HNI Radar"), ("nse-bulk-and-block-deals-tracker", "Bulk & block deals")]
SJS = """<script>(function(){var q=document.getElementById("n9r-q");if(!q)return;var c=[].slice.call(document.querySelectorAll("#n9r [data-q]"));q.addEventListener("input",function(){var t=q.value.trim().toLowerCase();c.forEach(function(x){x.style.display=x.getAttribute("data-q").indexOf(t)<0?"none":""})})})();</script>"""
def page(slug, h1, up, price, lead, body, faq, search="Search a stock"):
    qs = "".join(f'<details class="bx"><summary>{E(q)}</summary><p>{a}</p></details>' for q, a in faq)
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub("<[^>]+>", "", a)}} for q, a in faq]}, ensure_ascii=False)
    return f"""<!-- 9AM Traders Academy: written by scripts/render_radars.py after market close. Edits made here are replaced the next evening. -->
<div id="n9r"><style>{CSS}</style>
<span class="lv">Real data</span> <small style="display:inline">Updated {D(up[:10], 1)}, {up[11:16]} · prices of {D(price)}</small>
<h1>{h1}</h1><p>{lead}</p>
{f'<input id="n9r-q" type="search" placeholder="{search}" aria-label="{search}">' if search else ''}
{body}
<h2>Questions</h2>{qs}
<h2>More smart-money tools</h2><div class="lk">{''.join(f'<a href="{SITE}/{s}/">{E(n)}</a>' for s, n in LINKS if s != slug)}</div>
<p class="nt">Built from public NSE, BSE and NSDL filings, which can be late or contain mistakes. For education only. This is not advice to buy or sell any stock. Want to learn to read these yourself? <a href="{SITE}/contact-9am-traders-academy/">Book a free demo class</a>.</p>
{SJS if search else ''}<script type="application/ld+json">{ld}</script></div>"""
kp = lambda *a: '<div class="k">' + "".join(f'<div><small>{l}</small><b class="{c}">{v}</b><small>{s}</small></div>' for l, v, c, s in a) + "</div>"
sq = lambda *a: E(" ".join(str(x) for x in a).lower())
empty = lambda t: f'<div class="bx em">{t}</div>'

def flows():
    j = json.loads((RD / "flows.json").read_text()); s = j["sum"]; f, d = s["fii"][2], s["dii"][2]; w = 100 * abs(f) / ((abs(f) + abs(d)) or 1); g = lambda v: "#1ec98a" if v > 0 else "#e23744"
    say = ("Both bought" if f > 0 and d > 0 else "Both sold" if f < 0 and d < 0 else "Foreigners bought while Indian funds sold" if f > 0 else "Foreigners sold while Indian funds bought")
    st = lambda k: f"{s['streak'][k]['days']}{'' if s['streak'][k]['full'] else '+'} day{'s' if s['streak'][k]['days'] != 1 else ''} of {'buying' if s['streak'][k]['side'] == 'buy' else 'selling'}"
    b = kp(("FII net, " + D(s["d"]), cr(f, 1), cl(f), st("fii")), ("DII net, " + D(s["d"]), cr(d, 1), cl(d), st("dii")), ("FII this month", cr(s["mtd"]["fii"], 1), cl(s["mtd"]["fii"]), f"{s['mtd']['days']} day(s), from {D(s['mtd']['from'])}"), ("DII this month", cr(s["mtd"]["dii"], 1), cl(s["mtd"]["dii"]), f"{s['mtd']['days']} day(s), from {D(s['mtd']['from'])}"))
    b += f'<div class="bx"><div class="rw"><b>FII {cr(f, 1)}</b><b>DII {cr(d, 1)}</b></div><div class="bar"><i style="width:{w:.0f}%;background:{g(f)}"></i><i style="width:{100 - w:.0f}%;background:{g(d)};opacity:.65"></i></div><p style="margin:0">{say} on {D(s["d"], 1)}. Combined: <b>{cr(f + d, 1)}</b>.</p></div>'
    b += '<h2>Day by day</h2><p>NSE provisional cash-market totals, in ₹ crore. We started saving these on ' + D(j["days"][0]["d"], 1) + ', so this table grows every day.</p><div class="tw"><table><tr><th>Day</th><th>FII net</th><th>DII net</th><th>Together</th></tr>' + "".join(f'<tr><td>{D(x["d"])}</td><td class="{cl(x["fii"][2])}">{cr(x["fii"][2], 1)}</td><td class="{cl(x["dii"][2])}">{cr(x["dii"][2], 1)}</td><td class="{cl(x["fii"][2] + x["dii"][2])}">{cr(x["fii"][2] + x["dii"][2], 1)}</td></tr>' for x in j["days"][::-1][:20]) + "</table></div>"
    if j["fpi"]: b += '<h2>Foreign flows confirmed by NSDL</h2><p>Final stock-exchange figures. NSDL reports them a trading day later, so dates and amounts differ a little from NSE\'s quick count.</p><div class="tw"><table><tr><th>Reported on</th><th>Foreign net, shares</th></tr>' + "".join(f'<tr><td>{D(k, 1)}</td><td class="{cl(v)}">{cr(v, 1)}</td></tr>' for k, v in j["fpi"][::-1][:15]) + "</table></div>"
    x = j["score"]; t = x["FII"] + x["DII"]
    b += f'<h2>Where they fought over the same stock</h2><p>Stocks where named foreign funds and named Indian funds took opposite sides (company owners are left out) in bulk and block deals, {D(j["from"])} to {D(j["to"])}.' + (f" Of {t} such stocks at least a week old, the price has since gone the foreigners' way in <b>{x['FII']}</b> and the Indian funds' way in <b>{x['DII']}</b>." if t >= 10 else "") + "</p>"
    def tile(x): return f'<div class="bx" data-q="{sq(x["s"], x["n"])}"><div class="rw"><div><div class="nm">{E(x["n"])}</div><small>{E(x["s"])} · last deal {D(x["d"])}</small></div><div><b class="{cl(x["ch"])}">{pc(x["ch"])}</b><small>since their average price</small></div></div><span class="tg {"b" if x["f"] > 0 else "s"}">FII {cr(x["f"], 1)}</span><span class="tg {"b" if x["di"] > 0 else "s"}">DII {cr(x["di"], 1)}</span><details><summary>Who traded</summary>' + "".join(f'<div class="ln"><span>{E(c)}<small>{"Foreign fund" if k == "FII" else "Indian fund"}</small></span><b class="{cl(v)}">{cr(v, 1)}</b></div>' for k, c, v in x["who"]) + "</details></div>"
    b += "".join(map(tile, j["clash"])) or empty("No direct clash in this period.")
    for k, t, a in (("fb", "Foreign funds bought most", "f"), ("fs", "Foreign funds sold most", "f"), ("db", "Indian funds bought most", "di"), ("ds", "Indian funds sold most", "di")):
        b += f'<h2>{t}</h2><div class="bx">' + "".join(f'<div class="ln" data-q="{sq(x["s"], x["n"])}"><span><b>{E(x["n"])}</b><small>{E(x["s"])} · price {pc(x["ch"])} since</small></span><b class="{cl(x[a])}">{cr(x[a], 1)}</b></div>' for x in j[k][:10]) + "</div>"
    if j["sect"]:
        K = j["sect"]["k"]; b += f'<h2>Which sectors foreigners are moving into</h2><p>Net foreign money into shares by sector, each half-month, ₹ crore (NSDL).</p><div class="tw"><table><tr><th>Sector</th>' + "".join(f"<th>{D(k)}</th>" for k in K[::-1][:4]) + "</tr>" + "".join(f"<tr><td>{E(n)}</td>" + "".join(f'<td class="{cl(v)}">{"–" if v is None else ("+" if v > 0 else "−" if v < 0 else "") + ind(abs(v))}</td>' for v in r[::-1][:4]) + "</tr>" for n, r, _ in j["sect"]["r"]) + "</table></div>"
    if j["yr"]: b += '<h2>Foreign money by financial year</h2><div class="bx">' + "".join(f'<div class="ln"><span>{E(y)}</span><b class="{cl(v)}">{cr(v, 1)}</b></div>' for y, v in j["yr"][::-1] if v is not None) + "</div>"
    return page("fii-vs-dii-today", "FII vs DII <i>today</i>", j["updated"], j["price"], f"Who is moving the market: foreign investors (FII) or Indian institutions (DII)? On <b>{D(s['d'], 1)}</b>, FIIs were net {'buyers' if f > 0 else 'sellers'} of <b>{cr(abs(f))}</b> and DIIs net {'buyers' if d > 0 else 'sellers'} of <b>{cr(abs(d))}</b>.", b,
        [("What is FII and DII?", "FIIs (also called FPIs) are foreign funds that invest in Indian shares. DIIs are Indian institutions: mutual funds, insurers, banks and pension funds."), ("When is FII DII data released?", "NSE publishes provisional totals after the market closes each trading day. NSDL's confirmed foreign figures come a day later. This page updates every weekday evening."), ("Can I see which stocks FIIs bought today?", "Only for large trades. NSE and BSE name the buyer when a deal is big enough to be a bulk or block deal. Smaller daily buying is published only as one total for all funds."), ("Does FII selling mean the market will fall?", "Not always. Indian funds often buy what foreigners sell, so look at both numbers together.")])

def promoter():
    j = json.loads((RD / "promoter.json").read_text()); L = j["les"]; buy = [x for x in j["moves"] if x["b"]]; sell = [x for x in j["moves"] if not x["b"]]
    b = kp(("Companies, promoters buying", len(buy), "up", "last 45 days"), ("Companies, promoters selling", len(sell), "dn", "last 45 days"), ("Bought in the open market", cr(sum(x["v"] for x in buy)), "up", "last 45 days"), ("Sold in the open market", cr(sum(x["v"] for x in sell)), "dn", "last 45 days"))
    if L["buy"]: b += f'<div class="bx"><h3>Is promoter buying a good sign?</h3><p style="margin:8px 0 0">We checked <b>{ind(L["buy"]["n"])}</b> months of promoter buying since {j["since"][:4]}. Measured from the end of that month until now, the stock beat the Nifty 500 in <b>{L["buy"]["beat"]}%</b> of cases. The typical stock is <b>{pc(L["buy"]["med"])}</b>.' + (f' After promoter selling, {L["sell"]["beat"]}% beat the index.' if L["sell"] else "") + " So check each company's own record below.</p></div>"
    def tile(x):
        who = ", ".join(x["who"][:2]) + (f" and {x['np'] - 2} more" if x["np"] > 2 else "")
        rec = f"Past buying beat the Nifty 500 {x['hit']}% of the time ({x['nb']} months)" if x["hit"] is not None else "Too few past buys to grade"
        hs = "".join(f'<div class="ln"><span>{dt.date.fromisoformat(m + "-01"):%b %Y} · {"bought" if q else "sold"} {cr(v)}</span><b class="{cl(r)}">{pc(r)}{"" if r is None else " ✓" if w else " ✗"}</b></div>' for m, q, v, r, w in x["h"])
        return f'<div class="bx" data-q="{sq(x["s"], x["n"], *x["who"])}"><div class="rw"><div><div class="nm">{E(x["n"])}</div><small>{E(x["s"])} · {D(x["d0"]) + " to " if x["d0"] != x["d"] else ""}{D(x["d"])}</small></div><div><b>{cr(x["v"])}</b><small>avg {rs(x["p"])}, now {rs(x["now"])} <span class="{cl(x["ch"])}">{pc(x["ch"])}</span></small></div></div><span class="tg {"b" if x["b"] else "s"}">{"Promoter bought" if x["b"] else "Promoter sold"}</span><span class="tg tr" style="background:{TC[x["tr"]]}">Tier {x["tr"]}</span><p style="margin:8px 0 0;font-size:13.5px">{E(who)}</p><small>{rec}</small>' + (f"<details><summary>Past promoter trades here</summary>{hs}<small>Return from the end of that month until now. ✓ beat the Nifty 500.</small></details>" if hs else "") + "</div>"
    b += f"<h2>Promoters buying now</h2><p>Purchases on the stock exchange only, biggest first. Gifts, transfers and allotments are left out.</p>" + ("".join(map(tile, buy[:40])) or empty("No promoter buying was reported in the last 45 days."))
    b += "<h2>Promoters selling now</h2>" + ("".join(map(tile, sell[:25])) or empty("No promoter selling was reported in the last 45 days."))
    if j["pledge"]: b += f'<h2>Red flag: pledged shares</h2><p>Promoters who have pledged at least a quarter of their own shares, usually against loans ({j["np"]} companies in the Nifty Total Market). If the price falls hard, lenders can sell these shares.</p><div class="bx">' + "".join(f'<div class="ln" data-q="{sq(x["s"], x["n"])}"><span><b>{E(x["n"])}</b><small>{E(x["s"])} · quarter ended {D(x["q"], 1)}</small></span><b class="dn">{x["pc"]}%</b></div>' for x in j["pledge"]) + "</div>"
    b += '<h2>How the tiers work</h2><div class="bx">' + "".join(f'<div class="ln"><span><span class="tg tr" style="background:{TC[int(k)]};margin:0 8px 0 0">Tier {k}</span>{v[0]}</span><b>{ind(v[1])}</b></div>' for k, v in j["tiers"].items()) + "</div><p style='margin-top:10px'>Tier 1: past buying beat the Nifty 500 at least 60% of the time. Tier 2: 40 to 59%. Tier 3: under 40%, but the stock still made money. Tier 4: the buying has lost money. Tier 5: fewer than 3 past buying months, or under ₹1 crore. Companies no longer trading on NSE are not counted, which makes past results look a little better than they were.</p>"
    if j["best"]: b += '<h2>Promoters with the best buying record</h2><p>At least 8 past buying months.</p><div class="bx">' + "".join(f'<div class="ln" data-q="{sq(x["s"], x["n"])}"><span><b>{E(x["n"])}</b><small>{E(x["s"])} · {x["nb"]} buying months</small></span><b class="up">{x["hit"]}%</b></div>' for x in j["best"]) + "</div>"
    return page("promoter-radar", "Promoter <i>Radar</i>", j["updated"], j["price"], f"Company owners know their business best. See whose promoters are <b>buying or selling their own shares</b>, and whether their past buying paid off. From {ind(j['n'])} promoter trades since {j['since'][:4]}.", b,
        [("What is promoter buying?", "Promoters are the founders or controlling owners of a company. When they buy more shares in the open market with their own money, it can mean they think the price is low."), ("Is promoter selling always bad?", "No. Promoters also sell to repay loans, meet SEBI's minimum public holding rule or for family needs. Repeated heavy selling deserves a closer look."), ("What does a share pledge mean?", "The promoter has used shares as security for a loan. A high pledge is risky: if the price falls, the lender may sell those shares."), ("Where does this data come from?", "From insider-trading disclosures that companies must file with NSE under SEBI rules, usually within a few days of the trade.")], "Search a company or promoter")

def government():
    j = json.loads((RD / "government.json").read_text())
    b = kp(("Govt stake changes", len(j["gov"]), "", "last 12 months"), ("LIC stake changes", len(j["lic"]), "", "last 6 months"), ("Govt orders won", j["no"], "up", "last 30 days, ₹10 cr+"), ("Value of those orders", cr(j["ov"]), "up", "last 30 days"))
    b += '<h2>What happened after past moves</h2><p>From the end of the month of each filing until now.</p><div class="tw"><table><tr><th>Move</th><th>Cases</th><th>Beat Nifty 500</th><th>Typical return</th></tr>' + "".join(f'<tr><td>{k}</td><td>{v["n"]}</td><td>{v["beat"]}%</td><td class="{cl(v["med"])}">{pc(v["med"])}</td></tr>' for k, v in j["rec"].items() if v) + "</table></div>"
    def tile(x):
        a = ("raised" if x["b"] else "cut") + (f" by {x['pct']}%" if x["pct"] else "")
        return f'<div class="bx" data-q="{sq(x["s"], x["n"])}"><div class="rw"><div><div class="nm">{E(x["n"])}</div><small>{E(x["s"])} · {D(x["d"], 1)}{" · PSU" if x["psu"] else ""}</small></div><div><b class="{cl(x["ch"])}">{pc(x["ch"])}</b><small>{"since that month" if x["ch"] is not None else "too recent"}</small></div></div><span class="tg {"b" if x["b"] else "s"}">{"Govt" if x["who"] != "LIC" else "LIC"} stake {a}</span>' + (f'<span class="tg">now holds {x["post"]}%</span>' if x["post"] is not None else "") + (f'<details><summary>Earlier changes here</summary>' + "".join(f'<div class="ln"><span>{D(d, 1)} · {"LIC" if w == "LIC" else "Govt"} {"raised" if q else "cut"}{f" by {p}%" if p else ""}</span><b>{"" if h is None else str(h) + "%"}</b></div>' for d, w, q, p, h in x["h"]) + "</details>" if len(x["h"]) > 1 else "") + "</div>"
    b += "<h2>Government stake sales and purchases</h2><p>Filed by the President of India, through the ministry that owns the shares.</p>" + ("".join(map(tile, j["gov"])) or empty("No government stake change was filed in the last 12 months."))
    b += "<h2>What LIC is buying and selling</h2><p>LIC is majority-owned by the government. It must file once its holding moves by about 2%, or crosses 5%.</p>" + ("".join(map(tile, j["lic"][:30])) or empty("No LIC filing in the last 6 months."))
    b += '<h2>Biggest government orders won</h2><p>Orders from ministries, PSUs, railways and state bodies in the last 30 days.</p><div class="bx">' + ("".join(f'<div class="ln" data-q="{sq(x["s"], x["n"])}"><span><b>{E(x["n"])}</b><small>{D(x["d"])}{" · from " + E(x["cl"]) if x["cl"] else ""}{f" · {x["mc"]}% of market value" if x["mc"] else ""}</small></span><b class="up">{cr(x["v"])}</b></div>' for x in j["orders"][:25]) or "No large order was reported.") + "</div>"
    if j["div"]: b += '<h2>PSU dividends</h2><p>Ex-dates from the last 45 days and those already announced.</p><div class="bx">' + "".join(f'<div class="ln" data-q="{sq(x[1], x[2])}"><span><b>{E(x[2])}</b><small>{E(x[3])}</small></span><b>{D(x[0])}</b></div>' for x in j["div"]) + "</div>"
    return page("government-radar", "Government <i>Radar</i>", j["updated"], j["price"], "Follow the government's money in the stock market: <b>stake sales, LIC's buying and selling, big government orders and PSU dividends</b>, with what happened after past moves.", b,
        [("What is disinvestment?", "The government selling part of its holding in a public sector company, often through an offer for sale (OFS) on the stock exchange."), ("Does LIC buying mean a stock is safe?", "No. LIC holds hundreds of stocks and is often early or wrong. The table above shows how its past moves turned out."), ("Do PSU stocks fall after a government stake sale?", "They often dip around the sale, because shares are usually offered at a discount. The table above shows how they did afterwards."), ("Where does this data come from?", "From takeover-rule filings on NSE, order announcements on BSE and NSE's corporate actions list.")], "Search a stock")

def consensus():
    j = json.loads((RD / "consensus.json").read_text()); G = ["FII", "DII", "HNI", "Promoter", "Government"]
    def tile(x):
        t = "".join(f'<span class="tg {"b" if x["g"][k][0] > 0 else "s"}">{k} {"▲" if x["g"][k][0] > 0 else "▼"}</span>' for k in G if k in x["g"])
        w = "".join(f'<div class="ln"><span><b>{k}</b><small>{E(", ".join(v[2]))}{f" and {v[3] - len(v[2])} more" if v[3] > len(v[2]) else ""}</small></span><b class="{cl(v[0])}">{"" if v[1] is None else cr(v[1], 1)}</b></div>' for k in G if k in x["g"] for v in [x["g"][k]])
        n = x["up"] or x["dn"]; lab = f'{x["up"]} buying, {x["dn"]} selling' if x["up"] and x["dn"] else f"{n} of 5 {'buying' if x['up'] else 'selling'}"
        return f'<div class="bx" data-q="{sq(x["s"], x["n"])}"><div class="rw"><div><div class="nm">{E(x["n"])}</div><small>{E(x["s"])} · {rs(x["now"])}</small></div><div><b class="{"up" if x["up"] and not x["dn"] else "dn" if x["dn"] and not x["up"] else ""}">{lab}</b></div></div>{t}<details><summary>Who exactly</summary>{w}</details></div>'
    b = kp(("Bought by 2 or more groups", len(j["buy"]), "up", "none selling"), ("Sold by 2 or more groups", len(j["sell"]), "dn", "none buying"), ("Groups disagree", len(j["mix"]), "", "some buy, some sell"), ("Stocks scanned", ind(j["seen"]), "", f"since {D(j['from'])}"))
    for k, t, p, e in (("buy", "Consensus buys", "Two or more groups were net buyers and no group was a net seller.", "No stock qualifies right now."), ("sell", "Consensus sells", "Two or more groups were net sellers and no group was a net buyer.", "No stock qualifies right now."), ("mix", "Smart money disagrees", "At least one group is buying while another is selling.", "No disagreement right now.")):
        b += f"<h2>{t}</h2><p>{p}</p>" + ("".join(map(tile, j[k])) or empty(e))
    return page("consensus-radar", "Consensus <i>Radar</i>", j["updated"], j["price"], f"Which stocks are <b>several kinds of big investors</b> buying at the same time? We compare five groups over the last 30 days: foreign funds, Indian funds, big individual investors, promoters and the government.", b,
        [("How is the score worked out?", "For each stock we add up each group's reported buying and selling in the last 30 days. A group counts only if its net figure is at least ₹1 crore."), ("What counts for the government?", "A stake change filed by the President of India, or a government order worth at least 5% of the company's market value."), ("Does a high score mean I should buy?", "No. It shows where large reported trades point the same way. It does not cover small daily trades, and big investors can be wrong together."), ("Why is a popular stock missing?", "Only trades that must be disclosed are visible: bulk and block deals, promoter trades and stake filings. Most daily buying is never named.")])

PAGES = {"fii-vs-dii-today": flows, "promoter-radar": promoter, "government-radar": government, "consensus-radar": consensus}
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True); bad = 0
    for s, f in PAGES.items():
        (OUT / f"{s}.html").write_text(f(), encoding="utf-8"); print("rendered", s, (OUT / f"{s}.html").stat().st_size)
    if "--publish" in sys.argv:
        sys.path.insert(0, str(ROOT / "scripts")); from publish_investor_pages import API, call, wrap
        for s, i in {"fii-vs-dii-today": 901000, "promoter-radar": 901006, "government-radar": 901009, "consensus-radar": 900997}.items():
            try:
                p = call("GET", f"{API}/{i}?context=edit")
                if p["slug"] != s: raise RuntimeError(f"page {i} is now {p['slug']}")
                call("POST", f"{API}/{i}", {"content": wrap((OUT / f"{s}.html").read_text(encoding="utf-8"))}); print("RADAR page updated", s)
            except RuntimeError as e: bad = 1; print("RADAR FAILED", s, str(e)[:200], file=sys.stderr)
    sys.exit(bad)
