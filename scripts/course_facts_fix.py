#!/usr/bin/env python3
"""Course facts, 15 Dec 2026 (confirmed by the academy): every course is live only, no recordings; core programme 28 to 35 classes.
Safe to run again. Saves each page once, after all its changes; reports any recording promise left behind."""
import json, re, sys
from publish_investor_pages import API, call
ROOT = API[:-5]
RANGE = [("30 to 35", "28 to 35")]
BETA = [
 ("RECORDINGS</b>Revise every class", "100% LIVE</b>Ask your doubts in class"),
 ("Live classes + recordings", "100% live classes"), ("Recordings</dd>", "Live support</dd>"), ("to revise any class</dt>", "when you get stuck</dt>"),
 ("Classes are live, every session is recorded for revision, and mentors review your work throughout.", "Every class is live, and mentors review your work throughout."),
 ("especially in derivatives and company analysis, and adds recordings so you can revise at your own pace.", "especially in derivatives and company analysis."),
 ("Live + recorded", "Live"), ("Live classes in Delhi or online, with recordings to revise", "Live classes in Delhi or online, never recorded videos"),
 ("Recorded sessions</h3>", "Live, not recorded</h3>"),
 ("Every class is recorded, so you can revise a lesson or catch up if you miss one.", "Every class is taught live, so you can stop the teacher and ask your doubt on the spot."),
 ("Recordings of every session", "Every session taught live by a mentor"),
 ("implied volatility), a longer fundamental analysis module and recordings of every class.", "implied volatility) and a longer fundamental analysis module."),
 (" Recordings are available either way.", " Every class is live. We do not provide recordings."),
 ("Every session is recorded, so you can watch what you missed and bring your questions to the next live class.", "Tell your mentor. We offer a backup session if you miss a class. Classes are live only, so there are no recordings."),
 ("Live classes with recordings, in Delhi and online", "100% live classes, in Delhi and online")]
COURSES = [
 ("Live + recorded", "Live"), ("Classes are live, and recordings let you revisit any lesson whenever you need to.", "Every class is live, so you can ask questions as you learn."),
 ("Working professionals who need recordings to revise around their schedule", "Working professionals who want live classes on alternate days"),
 ("Recordings of every live class mean you can revise any lesson, any time.", "Every class is live, with a mentor answering your doubts."),
 ("Live and recorded classes in English and Hindi", "Live classes in English and Hindi"), ("A 1.5-month live and recorded fundamental", "A 1.5-month live fundamental"),
 ("Live classes, recordings to revise, and a backup session if you miss a class.", "Live classes in Delhi or online, and a backup session if you miss a class."),
 ("Recordings are available in selected courses so you can revise at your own pace. ", "We do not provide recordings. ")]
FUND = [
 ("with live classes and recorded sessions for revision.", "with every class taught live."), ("in English or Hindi, and recorded sessions help you revise.", "in English or Hindi. There are no recordings."),
 ("Live + recorded", "Live"), ("1.5 months, live + recorded", "1.5 months, 100% live"), ("Live and recorded</h3>", "100% live</h3>"),
 ("Attend live and rewatch recordings when you want to revisit a valuation or a statement.", "Attend live and ask your doubts while the valuation or statement is on screen.")]
ONLINE = [(", with class recordings to revise.", "."), (" The 6-month Beta course also gives you recordings to revise.", " No course includes recordings.")]
HOME = [("28 core classes", "28 to 35 core classes"), ("28 two-hour classes, about 56 hours", "28 to 35 two-hour classes, about 56 to 70 hours"), ("about 56 hours", "about 56 to 70 hours")]
JOBS = [("pages", 716, BETA), ("pages", 702, COURSES), ("pages", 743, FUND), ("pages", 900141, ONLINE + RANGE), ("pages", 8, HOME), ("pages", 900350, RANGE)]
JOBS += [("pages", i, RANGE) for i in range(900000, 900029)]
LEFT = re.compile(r"(?i)live (?:\+|and) recorded|with recordings|recordings (?:of|are available|let|to revise)|(?:every|session is|class is) recorded|recorded sessions|rewatch|30 to 35|RECORDINGS</b>")
bad = 0
for kind, i, pairs in JOBS:
    try:
        p = call("GET", f"{ROOT}{kind}/{i}?context=edit"); m = p.get("meta") or {}; el = bool(m.get("_elementor_edit_mode"))
        raw = p["content"]["raw"]; data = m.get("_elementor_data") if el else None; n = 0; unused = []
        for a, b in pairs:
            t = data if el else raw; k = t.count(a); n += k
            if not k: unused.append(a[:40])
            raw = raw.replace(a, b)
            if el:
                aj, bj = (json.dumps(x, ensure_ascii=True)[1:-1].replace("/", "\\/") for x in (a, b))
                data = data.replace(a, b).replace(aj, bj) if a != aj else data.replace(a, b)
        left = [re.sub(r"\s+", " ", (data if el else raw)[max(0, x.start()-40):x.end()+40]) for x in LEFT.finditer(data if el else raw)]
        if n:
            body = {"content": raw}
            if el: json.loads(data); body["meta"] = {"_elementor_data": data}
            call("POST", f"{ROOT}{kind}/{i}", body)
        print("FACTS", p["slug"][:48], n, "changes", "| left:" if left else "", left or "", "| not found:" if unused and n else "", unused if n else "")
    except (RuntimeError, ValueError) as e:
        bad = 1; print("FACTS FAILED", i, str(e)[:200])
try: call("DELETE", ROOT.replace("wp/v2/", "elementor/v1/cache")); print("FACTS cache cleared")
except RuntimeError as e: bad = 1; print("FACTS cache", str(e)[:150])
sys.exit(bad)
