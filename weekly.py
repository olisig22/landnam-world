#!/usr/bin/env python3
"""The weekly letter (1 Jan 2027): what happened in the world in the last seven world years, from its own record.

Reads the world database read-only, writes one letter (HTML and text) and hands it to landnam.world, which sends it
to everyone on the mailing list as one Resend broadcast with its own unsubscribe link. Run once a week by the
supervisor (Fridays after 17:00 UTC). Needs NOTIFY_SECRET in the environment.

  python weekly.py --db data/landnam.db [--url https://landnam.world/api/weekly] [--dry] [--test you@example.com]

Honest by construction: every line is an event the world recorded (births, deaths, firsts, makings, places built,
promises), told in world years, never turn numbers; the words of beings pass the same publication filter as the page.
"""
import argparse
import html
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify import natures, wordy  # noqa: E402
try:
    from landnam.pubfilter import clean  # noqa: E402
except ImportError:
    clean = lambda t: t  # noqa: E731

FAMILY = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini", "deepseek": "DeepSeek", "grok": "Grok",
          "llama": "Llama", "qwen": "Qwen", "gemma": "Gemma", "mistral": "Mistral"}
WEEK = 7  # world years in a week (one a day)
GOLD, INK, DIM, BG, LINE = "#e8b45a", "#e8ebf0", "#8f99a8", "#0b0d11", "#27303c"
SERIF, SANS = "Georgia,'Times New Roman',serif", "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"


def year(t, Y):
    return (max(1, t) - 1) // Y + 1


def gather(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    meta = dict(con.execute("SELECT k,v FROM meta"))
    tick = int(meta.get("tick", 0))
    Y = int(meta.get("year_length", 120) or 120)
    since = max(0, tick - WEEK * Y)
    ws = json.loads(meta.get("ws") or "{}") or {}
    words = ws.get("words") or {}
    feel = natures(meta)
    models = json.loads(meta.get("models") or "{}") or {}
    people = ws.get("people") or {}
    kinds = {}
    for (d,) in con.execute("SELECT data FROM agents"):
        a = json.loads(d)
        k = kinds.setdefault(a.get("model"), {"alive": 0, "born": 0, "died": 0})
        k["alive"] += int(bool(a.get("alive")))
        k["born"] += int((a.get("born") or 0) > since and (a.get("parents") or []) != [])
        k["died"] += int(not a.get("alive") and (a.get("died") or 0) > since)
    ev = lambda *kinds_: [(t, k, wordy(clean(re.sub(r"\s+", " ", x or "").strip()), words, feel))
                          for t, k, x in con.execute(f"SELECT tick,kind,text FROM events WHERE tick>? AND kind IN "
                                                     f"({','.join('?' * len(kinds_))}) ORDER BY id", (since, *kinds_))]
    firsts = [(t, re.sub(r"^FIRST:\s*", "", x)) for t, k, x in ev("milestone") if x.startswith("FIRST")]
    deaths = ev("death", "extinct")
    made = ev("make", "assemble", "build", "invent", "discover", "tribe", "found")
    said = [(t, x) for t, k, x in ev("say") if 60 < len(x) < 260 and "[withheld" not in x]
    con.close()
    return dict(tick=tick, Y=Y, since=since, kinds=kinds, models=models, people=people, firsts=firsts,
                deaths=deaths, made=made, said=said[-40:])


def pick(rows, n):
    """Spread over the week rather than the last few turns."""
    if len(rows) <= n:
        return rows
    step = len(rows) / n
    return [rows[int(i * step)] for i in range(n)]


def letter(g):
    Y, y0, y1 = g["Y"], year(g["since"] + 1, g["Y"]), year(g["tick"], g["Y"])
    first_week = y0 == 1
    subject = "Landnám: the first week" if first_week else f"Landnám: years {y0}–{y1}"
    born = sum(k["born"] for k in g["kinds"].values())
    died = sum(k["died"] for k in g["kinds"].values())
    alive = sum(k["alive"] for k in g["kinds"].values())
    span = f"year {y0}" if y0 == y1 else f"years {y0} to {y1}"
    intro = ((f"The world's first week: {span}. " if first_week else f"This week the world lived through {span}. ")
             + f"{born} {'being was' if born == 1 else 'beings were'} born and {died} died; {alive} are alive now.")
    sections = []
    if g["firsts"]:
        sections.append(("For the first time", [f"Year {year(t, Y)}: {x}" for t, x in pick(g["firsts"], 8)]))
    if g["made"]:
        sections.append(("Made, built and found", [f"Year {year(t, Y)}: {x}" for t, k, x in pick(g["made"], 6)]))
    if g["deaths"]:
        sections.append(("Deaths", [f"Year {year(t, Y)}: {x}" for t, k, x in pick(g["deaths"], 6)]))
    if g["said"]:
        sections.append(("In their own words", [f"Year {year(t, Y)}: {x}" for t, x in pick(g["said"], 3)]))
    rows = []
    for k, m in g["models"].items():
        c = g["kinds"].get(k, {"alive": 0, "born": 0, "died": 0})
        name = g["people"].get(k) or m.get("people") or k
        rows.append(f"The {name} ({FAMILY.get(k, k.title())}): {c['alive']} alive, {c['born']} born, {c['died']} died"
                    + (" — gone from the world" if c["alive"] == 0 else ""))
    sections.append(("The nine kinds this week", rows))
    e = html.escape
    body = "".join(
        f'<tr><td style="padding:22px 28px 0;font-family:{SERIF};font-size:20px;color:{GOLD};">{e(h)}</td></tr>'
        + "".join(f'<tr><td style="padding:6px 28px 0;font-family:{SANS};font-size:15px;line-height:1.55;color:#d6dbe3;">'
                  f'{e(l)}</td></tr>' for l in lines)
        for h, lines in sections)
    html_out = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>{e(subject)}</title></head><body style="margin:0;padding:0;background:{BG};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{BG};"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;">
<tr><td><img src="https://landnam.world/mail/header.png" width="600" alt="LANDNÁM · A world without a script" style="display:block;width:100%;max-width:600px;height:auto;border:0;border-radius:14px;"></td></tr>
<tr><td style="padding:28px 28px 0;font-family:{SERIF};font-size:22px;line-height:1.45;color:{INK};">{e(intro)}</td></tr>
{body}
<tr><td style="padding:26px 28px 0;font-family:{SANS};font-size:15px;line-height:1.6;color:{DIM};">Watch it live at <a href="https://dataservice.is/landnam/" style="color:{GOLD};">the world</a>. To hear about one kind or one being only, open it there and press Follow.</td></tr>
<tr><td style="padding:30px 28px 0;"><div style="border-top:1px solid {LINE};font-size:0;line-height:0;">&nbsp;</div></td></tr>
<tr><td style="padding:14px 28px 28px;font-family:{SANS};font-size:12px;line-height:1.6;color:#5f6876;">Every line above is something the world recorded; the beings' own words are theirs. You get this because you asked for the weekly letter. <a href="{{{{{{RESEND_UNSUBSCRIBE_URL}}}}}}" style="color:{DIM};">Unsubscribe</a><br>
<a href="https://landnam.world" style="color:{GOLD};text-decoration:none;">landnam.world</a> · A world without a script.</td></tr>
</table></td></tr></table></body></html>"""
    text = subject + "\n\n" + intro + "\n\n" + "\n\n".join(h.upper() + "\n" + "\n".join("- " + l for l in lines)
                                                         for h, lines in sections)
    text += ("\n\nWatch it live: https://dataservice.is/landnam/\nUnsubscribe: {{{RESEND_UNSUBSCRIBE_URL}}}\n"
             "landnam.world")
    return subject, html_out, text


def post(url, secret, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"x-notify": secret, "content-type": "application/json",
                                          "user-agent": "landnam-weekly"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--url", default="https://landnam.world/api/weekly")
    ap.add_argument("--dry", action="store_true", help="write the letter to weekly-preview.html and send nothing")
    ap.add_argument("--test", default="", help="send the letter to this address only")
    ap.add_argument("--migrate-only", action="store_true", help="only put earlier sign-ups into the segment")
    ap.add_argument("--migrate-since", default="2026-12-14", help="sign-ups from before the segment existed")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(a.db))
    if a.migrate_only:
        g = None
    else:
        g = gather(a.db)
        subject, html_out, text = letter(g)
    if a.dry and g:
        open(os.path.join(here, "weekly-preview.html"), "w").write(html_out)
        print(text)
        return
    secret = os.environ.get("NOTIFY_SECRET", "")
    if not secret:
        print("weekly: NOTIFY_SECRET is not set; nothing sent")
        return
    memo = os.path.join(here, "weekly-state.json")
    st = json.load(open(memo)) if os.path.exists(memo) else {}
    if not a.test and not st.get("migrated"):
        r = post(a.url + "/migrate", secret, {"since": a.migrate_since})
        print("weekly: migrate", json.dumps(r))
        if r.get("ok"):
            st["migrated"] = time.strftime("%FT%TZ", time.gmtime())
    if a.migrate_only:
        json.dump(st, open(memo, "w"))
        return
    r = post(a.url, secret, {"subject": subject, "html": html_out, "text": text, **({"test": a.test} if a.test else {})})
    msg = f"{time.strftime('%FT%TZ', time.gmtime())} weekly: {subject!r} {'preview' if a.test else 'broadcast'} {json.dumps(r)}"
    print(msg)
    if not a.test and r.get("ok"):
        st["last"] = time.strftime("%G-W%V", time.gmtime())
    json.dump(st, open(memo, "w"))
    open(os.path.join(here, "weekly-last.txt"), "w").write(msg + "\n")   # no addresses in it


if __name__ == "__main__":
    main()
