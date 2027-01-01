"""Summaries for X (1 Jan 2027), beside the daily post: a week in the world (Fridays), one kind in the spotlight
(Tuesdays, the nine in turn, so each comes round every nine weeks) and a month in the world (the 1st). Each carries
a picture drawn from the world itself: the nine faces of the week, or members of the kind in the spotlight.

Written from the world's own record, like the weekly letter (weekly.py); no kind is ranked, no turn numbers.
Models are named, never @-mentioned: X's automation rules forbid automated unsolicited mentions."""
import json
import os
import re
import sqlite3
import time

from weekly import FAMILY, faces, gather, pick, year

LAB = {"claude": "Anthropic", "gpt": "OpenAI", "gemini": "Google", "deepseek": "DeepSeek", "grok": "xAI",
       "llama": "Meta", "qwen": "Alibaba", "gemma": "Google", "mistral": "Mistral AI"}
LIMIT, LINK = 280, 24  # a link counts as 23 characters, plus the space


def fit(parts, link="https://landnam.world"):
    """Join as many of the parts as fit, always keeping the first and the link."""
    out = parts[0]
    for p in parts[1:]:
        if len(out) + 2 + len(p) <= LIMIT - LINK:
            out += "\n\n" + p
    if len(out) > LIMIT - LINK:
        out = out[:LIMIT - LINK - 1].rsplit(" ", 1)[0] + "…"
    return out + "\n\n" + link


def short(x, n=150):
    x = re.sub(r"\s+", " ", x).strip()
    return x if len(x) <= n else x[:n - 1].rsplit(" ", 1)[0] + "…"


def span(g):
    y0, y1 = year(g["since"] + 1, g["Y"]), year(g["tick"], g["Y"])
    return f"year {y0}" if y0 == y1 else f"years {y0}–{y1}"


def week(db):
    g = gather(db)
    if g["tick"] < 5 * g["Y"]:  # not before the world has lived most of a week
        return None, []
    born = sum(k["born"] for k in g["kinds"].values())
    died = sum(k["died"] for k in g["kinds"].values())
    alive = sum(k["alive"] for k in g["kinds"].values())
    parts = [f"A week in Landnám: {span(g)}.\n{born} born, {died} died, {alive} alive."]
    if g["firsts"]:
        parts.append("For the first time: " + short(pick(g["firsts"], 1)[0][1]))
    gone = [g["people"].get(k) or k for k, c in g["kinds"].items() if c["alive"] == 0]
    if gone:
        parts.append("Gone from the world: the " + ", the ".join(gone) + ".")
    return fit(parts), [(look, alive) for _, look, alive in faces(db, g["models"])]


def month(db):
    g = gather(db, years=30)
    if g["tick"] < 25 * g["Y"]:  # not on the world's first days (it opened on the 1st)
        return None, []
    born = sum(k["born"] for k in g["kinds"].values())
    died = sum(k["died"] for k in g["kinds"].values())
    alive = sum(k["alive"] for k in g["kinds"].values())
    parts = [f"A month in Landnám: {span(g)}.\n{born} born, {died} died, {alive} alive, {len(g['firsts'])} firsts."]
    for t, x in pick(g["firsts"], 2):
        parts.append(f"Year {year(t, g['Y'])}: " + short(x, 110))
    return fit(parts), [(look, alive) for _, look, alive in faces(db, g["models"])]


def kind(db, n):
    """The n-th spotlight: kind n % 9, in the world's order. None if that kind never lived here."""
    g = gather(db)
    keys = list(g["models"])
    k = keys[n % len(keys)]
    c = g["kinds"].get(k)
    if not c:
        return None, []
    name = g["people"].get(k) or k
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    ag = [json.loads(d) for (d,) in con.execute("SELECT data FROM agents")]
    con.close()
    mine = [a for a in ag if a.get("model") == k]
    living = sorted([a for a in mine if a.get("alive")], key=lambda a: a.get("born", 0))
    who = f"The {name} are run by {FAMILY.get(k, k.title())} ({LAB.get(k, '')})." if LAB.get(k) else f"The {name} are run by {FAMILY.get(k, k)}."
    if c["alive"]:
        head = f"This week's kind in Landnám: the {name}.\n{who}\n{c['alive']} alive now; this week {c['born']} born, {c['died']} died."
    else:
        head = f"This week's kind in Landnám: the {name}.\n{who}\nNone of them is alive any more."
    parts = [head]
    ids = {a.get("name") for a in mine}
    said = [(t, x) for t, x in g["said"] if x.split(":", 1)[0] in ids]
    if said:
        t, x = said[-1]
        parts.append(short(x, 170))
    firsts = [(t, x) for t, x in g["firsts"] if any(re.search(rf"\b{re.escape(i)}\b", x) for i in ids if i)]
    if firsts:
        parts.append("A first of theirs: " + short(firsts[-1][1], 120))
    pics = living[:9] or sorted(mine, key=lambda a: -a.get("died", 0))[:9]
    return fit(parts), [(a.get("look") or {}, bool(a.get("alive"))) for a in pics]


def due(log, now=None):
    """Which summary is due now (UTC), if any: ('week', key) on Fridays after 18:00, ('kind', key) on Tuesdays after
    18:00, ('month', key) on the 1st after 19:00. Each key goes out once."""
    t = time.gmtime(now or time.time())
    sent = {p.get("summary") for p in log}
    wk = time.strftime("%G-W%V", t)
    if t.tm_wday == 4 and t.tm_hour >= 18 and f"week-{wk}" not in sent:
        return "week", f"week-{wk}"
    if t.tm_wday == 1 and t.tm_hour >= 18 and f"kind-{wk}" not in sent:
        return "kind", f"kind-{wk}"
    mo = time.strftime("%Y-%m", t)
    if t.tm_mday == 1 and t.tm_hour >= 19 and f"month-{mo}" not in sent:
        return "month", f"month-{mo}"
    return None, None


def make(what, db, log):
    """(text, picture looks) for the summary; the spotlight counts how many have gone out before it."""
    if what == "week":
        return week(db)
    if what == "month":
        return month(db)
    n = sum(1 for p in log if str(p.get("summary", "")).startswith("kind-") and (p.get("posted") or p.get("dry")))
    return kind(db, n)


if __name__ == "__main__":  # python xsummary.py <db> [week|month|kind] [n]
    import sys
    db, what = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "week")
    text, looks = kind(db, int(sys.argv[3]) if len(sys.argv) > 3 else 0) if what == "kind" else week(db) if what == "week" else month(db)
    print(f"[{len(text)} characters, {len(looks)} faces]\n{text}")
    if len(sys.argv) > 4:
        from mailart import header
        open(sys.argv[4], "wb").write(header(looks))
