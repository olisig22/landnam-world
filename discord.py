#!/usr/bin/env python3
"""Posts the world's news to the Landnám Discord server's #moments channel through a webhook (19 Dec 2026).

Two things, both taken word for word from the world's record, nothing written by a model:
- each new first in the world ("FIRST: ...") as it happens, at most 6 per run;
- Labs results (20 Dec 2026), to #labs through DISCORD_LABS_WEBHOOK: only the item in deploy/LABS_DISCORD.json
  ({"id": ..., "text": ...}), which the keeper puts there after approving it; each id goes out once.
- once a day, the moment of the day: the three candidates from moments.json, with a link to vote on landnam.world.
  It goes out at 13:00 UTC or later (morning in America, afternoon in Europe), not when moments.json is made at 00:05.
It reads the database read-only and keeps its place in data/discord-state.json. Needs DISCORD_WEBHOOK in .env;
without it, it does nothing.

  python discord.py --db data/landnam.db --moments <export dir>/moments.json [--dry]
"""
import argparse
import json
import os
import re
import sqlite3
import time
import urllib.request

KIND = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini", "deepseek": "DeepSeek", "grok": "Grok",
        "llama": "Llama", "qwen": "Qwen", "gemma": "Gemma", "mistral": "Mistral", "ministral": "Mistral"}


def send(url, text, dry):
    if dry:
        print("---\n" + text)
        return
    body = json.dumps({"content": text[:1990], "username": "Landnám", "allowed_mentions": {"parse": []}}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"content-type": "application/json", "user-agent": "landnam-discord"})
    with urllib.request.urlopen(req, timeout=30):
        pass
    SENT[0] += 1
    time.sleep(1.5)  # stay well inside Discord's webhook rate limit


def main():
    try:
        n = run()
        status = f"ok: {n} posted" if n else "ok: nothing new"
    except Exception as e:  # the webhook address and its token never appear here
        msg = str(getattr(e, "code", "") or type(e).__name__)
        status = f"error: {msg}"
    url = os.environ.get("DISCORD_WEBHOOK", "")
    if url and not re.match(r"^https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$", url):
        status = "error: DISCORD_WEBHOOK in .env is not a whole webhook address (https://discord.com/api/webhooks/<id>/<token>)"
    status += " · labs: " + labs()
    out = os.environ.get("DISCORD_STATUS", "")
    if out:
        open(out, "w").write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + status + "\n")


SENT = [0]
HOOK = r"^https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$"


def labs():
    """Checks the #labs webhook (a GET reads its name and channel and posts nothing) and sends an approved Labs item."""
    url = os.environ.get("DISCORD_LABS_WEBHOOK", "").strip()
    if not url:
        return "no DISCORD_LABS_WEBHOOK in .env"
    if not re.match(HOOK, url):
        return "error: DISCORD_LABS_WEBHOOK is not a whole webhook address"
    try:
        req = urllib.request.Request(url, headers={"user-agent": "landnam-discord"})
        info = json.load(urllib.request.urlopen(req, timeout=30))
        ok = f"ok (webhook \"{info.get('name', '')}\", channel {info.get('channel_id', '?')})"
    except Exception as e:  # the address and its token never appear here
        return f"error: {getattr(e, 'code', '') or type(e).__name__}"
    item_path = os.environ.get("LABS_DISCORD_ITEM", "")
    if not item_path or not os.path.exists(item_path):
        return ok + ", no item file"
    try:
        item = json.load(open(item_path, encoding="utf-8"))
        st_path = os.environ.get("LABS_DISCORD_STATE", "")
        st = json.load(open(st_path)) if st_path and os.path.exists(st_path) else {"sent": []}
        if item.get("id") and item.get("text") and item["id"] not in st["sent"]:
            send(url, item["text"], False)
            st["sent"].append(item["id"])
            if st_path:
                json.dump(st, open(st_path, "w"))
            return ok + f", posted {item['id']}"
        return ok + f", item {item.get('id')} already sent"
    except Exception as e:
        return ok + f", post error: {getattr(e, 'code', '') or type(e).__name__}"
    return ok


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--moments", default="")
    ap.add_argument("--state", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    url = os.environ.get("DISCORD_WEBHOOK", "")
    if not url and not a.dry:
        return 0
    if url and not re.match(r"^https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$", url):
        return 0
    st_path = a.state or os.path.join(os.path.dirname(os.path.abspath(a.db)), "discord-state.json")
    st = json.load(open(st_path)) if os.path.exists(st_path) else {}
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    meta = dict(con.execute("SELECT k,v FROM meta"))
    Y = int(meta.get("year_length", 120))
    world = meta.get("world_label") or os.environ.get("LANDNAM_WORLD_LABEL", "the world")
    epoch = meta.get("prompt_hash", "")
    if st.get("epoch") != epoch:          # a new world: start from its current end, do not replay its whole past
        last = con.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
        st = {"epoch": epoch, "last_event": last, "moments_day": st.get("moments_day")}
    rows = con.execute("SELECT id,tick,text FROM events WHERE id>? AND kind='milestone' ORDER BY id LIMIT 6",
                       (int(st.get("last_event", 0)),)).fetchall()
    for eid, tick, text in rows:
        t = re.sub(r"^FIRST:\s*", "", str(text or "")).strip()
        send(url, f"**A first in {world}** · year {max(0, tick - 1) // Y + 1}, turn {tick}\n{t[:1].upper() + t[1:]}", a.dry)
        st["last_event"] = eid
    if not rows:
        st["last_event"] = max(int(st.get("last_event", 0)),
                               con.execute("SELECT COALESCE(MAX(id),0) FROM events WHERE kind='milestone'").fetchone()[0])
    con.close()
    if a.moments and os.path.exists(a.moments):
        try:
            m = json.load(open(a.moments, encoding="utf-8"))
        except ValueError:
            m = {}
        post_at = int(os.environ.get("DISCORD_MOMENT_HOUR", "13"))
        if m.get("candidates") and m.get("day") != st.get("moments_day") and time.gmtime().tm_hour >= post_at:
            lines = [f"**Moment of the day** · {m.get('date')} · {m.get('world')}", "Three things from the world's last day, "
                     "word for word from its record. Vote for one on <https://landnam.world/#moment>"]
            for i, c in enumerate(m["candidates"], 1):
                b = c.get("being") or {}
                mm = str(b.get("model", "")).lower()
                model = next((v for k, v in KIND.items() if k in mm), b.get("model", ""))
                lines.append(f"{i}. {c.get('text')} *({b.get('name')}, {b.get('kind')}, {model}; year {c.get('year')}, turn {c.get('turn')})*")
            send(url, "\n".join(lines), a.dry)
            st["moments_day"] = m.get("day")
    tmp = st_path + ".tmp"
    json.dump(st, open(tmp, "w"))
    os.replace(tmp, st_path)
    return SENT[0]


if __name__ == "__main__":
    main()
