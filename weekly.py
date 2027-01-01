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


def gather(db, years=WEEK):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    meta = dict(con.execute("SELECT k,v FROM meta"))
    tick = int(meta.get("tick", 0))
    Y = int(meta.get("year_length", 120) or 120)
    since = max(0, tick - years * Y)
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


def faces(db, models):
    """One being of each kind for the header: its oldest living member, or the last to die if the kind is gone."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    ag = [json.loads(d) for (d,) in con.execute("SELECT data FROM agents")]
    con.close()
    out = []
    for k in models:
        mine = [a for a in ag if a.get("model") == k]
        if not mine:
            continue
        alive = [a for a in mine if a.get("alive")]
        a = min(alive, key=lambda a: a.get("born", 0)) if alive else max(mine, key=lambda a: a.get("died", 0))
        out.append((k, a.get("look") or {}, bool(alive)))
    return out


def letter(g, number=1, header_url="https://landnam.world/mail/header.png", looks=None):
    colors = {}
    try:
        from mailart import hcol
        colors = {k: "#%02x%02x%02x" % hcol(look, 56) for k, look, _ in (looks or [])}
    except Exception:  # noqa: BLE001
        pass
    e = html.escape
    Y, y0, y1 = g["Y"], year(g["since"] + 1, g["Y"]), year(g["tick"], g["Y"])
    first_week = y0 == 1
    span = f"year {y0}" if y0 == y1 else f"years {y0} to {y1}"
    subject = "Landnám: the first week" if first_week else f"Landnám: years {y0}–{y1}"
    born = sum(k["born"] for k in g["kinds"].values())
    died = sum(k["died"] for k in g["kinds"].values())
    alive = sum(k["alive"] for k in g["kinds"].values())
    intro = (f"The world's first week: {span}." if first_week else f"This week the world lived through {span}.")
    kicker = f"WEEKLY LETTER NO. {number} · {span.upper()}"
    td = lambda style, inner: f'<tr><td style="{style}">{inner}</td></tr>'  # noqa: E731
    P = f"font-family:{SANS};font-size:15px;line-height:1.6;color:#d6dbe3;"
    parts, textparts = [], []

    def heading(h):
        parts.append(td(f"padding:30px 28px 8px;font-family:{SERIF};font-size:21px;color:{GOLD};", e(h)))
        textparts.append("\n" + h.upper())

    def item(when, x, mark="&#9670;", muted=False):
        col = "#aab2be" if muted else "#d6dbe3"
        parts.append(td("padding:5px 28px 0;", f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
                        f'<td valign="top" style="width:22px;font-family:{SANS};font-size:12px;line-height:24px;color:{GOLD};">{mark}</td>'
                        f'<td style="font-family:{SANS};font-size:15px;line-height:1.6;color:{col};">'
                        f'<span style="color:#7d8796;font-size:12px;letter-spacing:.06em;">YEAR {when}</span>&nbsp; {e(x)}</td></tr></table>'))
        textparts.append(f"- Year {when}: {x}")

    # the numbers of the week, as four tiles
    tiles = [(born, "born"), (died, "died"), (alive, "alive now"), (len(g["firsts"]), "firsts")]
    cells = "".join(f'<td align="center" style="width:25%;padding:14px 4px;background:#12161d;border:1px solid #232b36;border-radius:10px;">'
                    f'<div style="font-family:{SERIF};font-size:30px;line-height:1.1;color:{INK};">{n}</div>'
                    f'<div style="font-family:{SANS};font-size:11px;letter-spacing:.1em;color:#8f99a8;text-transform:uppercase;">{e(w)}</div></td>'
                    + ('<td style="width:8px;"></td>' if i < 3 else "") for i, (n, w) in enumerate(tiles))
    parts.append(td("padding:22px 28px 0;", f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>{cells}</tr></table>'))
    textparts.append(" · ".join(f"{n} {w}" for n, w in tiles))
    if g["firsts"]:
        heading("For the first time")
        for t, x in pick(g["firsts"], 8):
            item(year(t, Y), x)
    if g["said"]:
        heading("In their own words")
        for t, x in pick(g["said"], 3):
            m = re.match(r'^([^:"]{1,40}):\s*"(.+)"\s*$', x)
            who, words = (m.group(1), m.group(2)) if m else ("", x)
            parts.append(td("padding:8px 28px 6px;", f'<div style="border-left:3px solid {GOLD};padding:4px 0 4px 16px;">'
                            f'<div style="font-family:{SERIF};font-size:17px;line-height:1.5;font-style:italic;color:{INK};">&ldquo;{e(words)}&rdquo;</div>'
                            f'<div style="padding-top:6px;font-family:{SANS};font-size:12px;letter-spacing:.06em;color:#8f99a8;">'
                            f'{e(who.upper())}{" · " if who else ""}YEAR {year(t, Y)}</div></div>'))
            textparts.append(f'- "{words}" ({who + ", " if who else ""}year {year(t, Y)})')
    if g["made"]:
        heading("Made, built and found")
        for t, k, x in pick(g["made"], 6):
            item(year(t, Y), x, "&#9650;")
    if g["deaths"]:
        heading("Deaths")
        for t, k, x in pick(g["deaths"], 6):
            item(year(t, Y), x, "&#10013;", muted=True)
    heading("The nine kinds this week")
    rows = ""
    for k, m in g["models"].items():
        c = g["kinds"].get(k, {"alive": 0, "born": 0, "died": 0})
        name = g["people"].get(k) or m.get("people") or k
        gone = c["alive"] == 0
        dot = "#4a505a" if gone else (colors.get(k) or m.get("color") or GOLD)
        op = "color:#6b7380;" if gone else "color:#d6dbe3;"
        num = lambda v, w: f'<td align="right" style="padding:7px 0 7px 10px;font-family:{SANS};font-size:14px;{op}white-space:nowrap;">{v} <span style="color:#6b7380;font-size:11px;">{w}</span></td>'  # noqa: E731
        rows += (f'<tr><td style="padding:7px 0;border-top:1px solid #1c222b;font-family:{SANS};font-size:15px;{op}">'
                 f'<span style="display:inline-block;width:10px;height:10px;border-radius:5px;background:{dot};margin-right:10px;"></span>'
                 f'The {e(name)} <span style="color:#7d8796;">({e(FAMILY.get(k, k.title()))})</span>{" · gone" if gone else ""}</td>'
                 + num(c["alive"], "alive").replace("padding:7px", "border-top:1px solid #1c222b;padding:7px")
                 + num(c["born"], "born").replace("padding:7px", "border-top:1px solid #1c222b;padding:7px")
                 + num(c["died"], "died").replace("padding:7px", "border-top:1px solid #1c222b;padding:7px") + "</tr>")
        textparts.append(f"- The {name} ({FAMILY.get(k, k.title())}): {c['alive']} alive, {c['born']} born, {c['died']} died"
                         + (" — gone from the world" if gone else ""))
    parts.append(td("padding:0 28px;", f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>'))
    button = (f'<a href="https://landnam.world/world/" style="display:inline-block;background:{GOLD};color:#14100a;font-family:{SANS};'
              f'font-size:15px;font-weight:bold;text-decoration:none;padding:13px 26px;border-radius:999px;">Watch the world live &rarr;</a>')
    parts.append(td("padding:34px 28px 0;", button))
    parts.append(td(f"padding:14px 28px 0;{P}color:{DIM};font-size:14px;",
                    "To hear about one kind or one being only, open it in the world and press Follow."))
    html_out = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>{e(subject)}</title></head>
<body style="margin:0;padding:0;background:{BG};">
<div style="display:none;max-height:0;overflow:hidden;color:{BG};">{e(intro)} {born} born, {died} died, {alive} alive.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{BG};"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background:#0e1117;border:1px solid #1c222b;border-radius:16px;">
<tr><td><img src="{e(header_url)}" width="600" alt="LANDNÁM: one being of each of the nine kinds, as they are this week" style="display:block;width:100%;max-width:600px;height:auto;border:0;border-radius:16px 16px 0 0;"></td></tr>
{td(f"padding:26px 28px 0;font-family:{SANS};font-size:11px;letter-spacing:.14em;color:#8f99a8;", e(kicker))}
{td(f"padding:10px 28px 0;font-family:{SERIF};font-size:26px;line-height:1.35;color:{INK};", e(intro))}
{"".join(parts)}
{td("padding:34px 28px 0;", f'<div style="border-top:1px solid {LINE};font-size:0;line-height:0;">&nbsp;</div>')}
{td(f"padding:14px 28px 28px;font-family:{SANS};font-size:12px;line-height:1.6;color:#5f6876;",
    "Every line above is something the world recorded; the beings' own words are theirs. You get this because you asked "
    f'for the weekly letter. <a href="{{{{{{RESEND_UNSUBSCRIBE_URL}}}}}}" style="color:{DIM};">Unsubscribe</a><br>'
    f'<a href="https://landnam.world" style="color:{GOLD};text-decoration:none;">landnam.world</a> · A world without a script.')}
</table></td></tr></table></body></html>"""
    text = (subject + "\n" + kicker + "\n\n" + intro + "\n" + "\n".join(textparts)
            + "\n\nWatch it live: https://landnam.world/world/\nUnsubscribe: {{{RESEND_UNSUBSCRIBE_URL}}}\nlandnam.world")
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
    ap.add_argument("--img-dir", default="", help="where this week's header picture goes (served at --img-url)")
    ap.add_argument("--img-url", default="https://landnam.world/mail/weekly", help="used when the picture cannot be handed over")
    ap.add_argument("--count", action="store_true", help="print how many are on the list (numbers only)")
    ap.add_argument("--migrate-only", action="store_true", help="only put earlier sign-ups into the segment")
    ap.add_argument("--migrate-since", default="2026-12-14", help="sign-ups from before the segment existed")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(a.db))
    if a.count:
        secret = os.environ.get("NOTIFY_SECRET", "")
        print(time.strftime("%FT%TZ", time.gmtime()), json.dumps(post(a.url + "/count", secret, {})) if secret else "no secret")
        return
    memo = os.path.join(here, "weekly-state.json")
    st = json.load(open(memo)) if os.path.exists(memo) else {}
    if a.migrate_only:
        g = None
    else:
        g = gather(a.db)
        url = "https://landnam.world/mail/header.png"
        looks = faces(a.db, g["models"])
        if a.img_dir:
            try:   # this week's faces; the plain header if drawing fails
                from mailart import header
                os.makedirs(a.img_dir, exist_ok=True)
                name = f"header-{time.strftime('%G-W%V', time.gmtime())}.png"
                png = header([(look, alive) for _, look, alive in looks])
                open(os.path.join(a.img_dir, name + ".tmp"), "wb").write(png)
                os.replace(os.path.join(a.img_dir, name + ".tmp"), os.path.join(a.img_dir, name))
                secret = os.environ.get("NOTIFY_SECRET", "")
                if secret and not a.dry:   # handed to landnam.world, where mail clients can fetch it
                    req = urllib.request.Request(a.url + "/header?name=" + name, data=png, method="POST",
                                                 headers={"x-notify": secret, "content-type": "image/png",
                                                          "user-agent": "landnam-weekly"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        url = json.loads(r.read().decode()).get("url") or url
                    # the store behind landnam.world takes up to a minute to show a new picture everywhere, and mail
                    # apps fetch pictures the moment a letter lands (1 Jan 2027: the first letter showed a broken one)
                    time.sleep(90)
                    for _ in range(5):
                        try:
                            chk = urllib.request.Request(url, headers={"user-agent": "landnam-weekly"})
                            if urllib.request.urlopen(chk, timeout=30).status == 200:
                                break
                        except Exception:  # noqa: BLE001
                            pass
                        time.sleep(30)
                    else:
                        url = "https://landnam.world/mail/header.png"
                else:   # the preview sits beside the picture's folder on the server
                    url = "weekly/" + name if a.dry else a.img_url.rstrip("/") + "/" + name
            except Exception as ex:  # noqa: BLE001
                print("weekly: header not drawn:", ex, file=sys.stderr)
        subject, html_out, text = letter(g, st.get("n", 0) + 1, url, looks)
    if a.dry and g:
        open(os.path.join(here, "weekly-preview.html"), "w").write(html_out)
        print(text)
        return
    secret = os.environ.get("NOTIFY_SECRET", "")
    if not secret:
        print("weekly: NOTIFY_SECRET is not set; nothing sent")
        return
    if not a.test and not st.get("migrated"):
        r = post(a.url + "/migrate", secret, {"since": a.migrate_since})
        print("weekly: migrate", json.dumps(r))
        if r.get("ok"):
            st["migrated"] = time.strftime("%FT%TZ", time.gmtime())
    if a.migrate_only:
        json.dump(st, open(memo, "w"))
        return
    if not a.test and g["tick"] < 5 * g["Y"]:   # no letter to the list before the world has lived most of a week
        print("weekly: the world is younger than five years; no letter this week")
        return
    r = post(a.url, secret, {"subject": subject, "html": html_out, "text": text, **({"test": a.test} if a.test else {})})
    msg = f"{time.strftime('%FT%TZ', time.gmtime())} weekly: {subject!r} {'preview' if a.test else 'broadcast'} {json.dumps(r)}"
    print(msg)
    if not a.test and r.get("ok"):
        st["last"] = time.strftime("%G-W%V", time.gmtime())
        st["n"] = st.get("n", 0) + 1
    json.dump(st, open(memo, "w"))
    open(os.path.join(here, "weekly-last.txt"), "w").write(msg + "\n")   # no addresses in it


if __name__ == "__main__":
    main()
