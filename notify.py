#!/usr/bin/env python3
"""Sends the day's news about followed beings to landnam.world, which mails each follower one letter (19 Dec 2026).

landnam.world keeps who follows which being (readers sign up on a being's page, double opt-in). This script asks it
which beings in the running world are followed, gathers what the world recorded about each since the last letter
(what it made, built, gave, taught, found, its children, its death; not every word it said), and sends that back.
It reads the world database read-only and changes nothing in the world. Needs NOTIFY_SECRET in the environment.

  python notify.py --db data/landnam.db --world "third test world" [--url https://landnam.world/api/notify] [--dry]
"""
import argparse
import json
import os
import re
import sqlite3
import time
import urllib.request

KINDS = ("make", "tribe", "adopt", "work", "build", "store", "give", "teach", "mate", "birth", "death", "attack", "kill", "steal", "raid",
         "milestone", "invent", "promise", "found", "extinct", "settle", "take_place", "release", "assemble")
SKIP = ("say", "whisper", "goal", "rest", "move")


def slug(s):
    return re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9-]+", "-", str(s or "").lower()))[:40]


def call(url, secret, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"x-notify": secret, "content-type": "application/json",
                                          "user-agent": "landnam-notify"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def gather(db, ids, since):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tick = int(dict(con.execute("SELECT k,v FROM meta")).get("tick", 0))
    items = []
    for i in ids:
        row = con.execute("SELECT data FROM agents WHERE id=?", (i,)).fetchone()
        if not row:
            continue
        a = json.loads(row[0])
        lines = []
        for t, k, text in con.execute("SELECT tick,kind,text FROM events WHERE actor=? AND tick>? ORDER BY id", (i, since)):
            if k in SKIP or (k not in KINDS and "FIRST" not in (text or "")):
                continue
            text = re.sub(r"\s+", " ", str(text or "")).strip()
            if text and text not in lines:
                lines.append(text)
        died = (not a.get("alive")) and (a.get("died") or 0) > since
        if died:
            lines.append(f"{a.get('name')} died in turn {a.get('died')}" + (f" ({a.get('cause')})." if a.get("cause") else "."))
        kids = []
        for c in a.get("children") or []:
            r = con.execute("SELECT data FROM agents WHERE id=?", (c,)).fetchone()
            if r:
                kids.append({"id": c, "name": json.loads(r[0]).get("name")})
        if lines:
            items.append({"id": i, "name": a.get("name"), "lines": lines[-10:], "died": died, "children": kids})
    con.close()
    return tick, items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--world", required=True)
    ap.add_argument("--url", default="https://landnam.world/api/notify")
    ap.add_argument("--memo", default="")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--check", action="store_true", help="only ask landnam.world whether the secret is accepted")
    a = ap.parse_args()
    secret = os.environ.get("NOTIFY_SECRET", "")
    world = slug(a.world)
    memo = a.memo or os.path.join(os.path.dirname(os.path.abspath(a.db)), "notify-state.json")
    seen = json.load(open(memo)) if os.path.exists(memo) else {}
    since = int(seen.get(world, 0))
    if a.check:   # 19 Dec: proves the server's NOTIFY_SECRET matches the Worker's, without showing it
        if not secret:
            print(time.strftime("%FT%TZ", time.gmtime()), "check: NOTIFY_SECRET is missing from .env")
            return
        try:
            n = len(call(f"{a.url}?world={world}", secret).get("ids", []))
            print(time.strftime("%FT%TZ", time.gmtime()), f"check: secret accepted by landnam.world; {n} beings followed in {world}")
        except Exception as e:
            print(time.strftime("%FT%TZ", time.gmtime()), f"check: refused or failed ({str(e)[:80]})")
        return
    if a.dry:
        ids = [int(x) for x in os.environ.get("NOTIFY_IDS", "").split(",") if x]
    else:
        if not secret:
            print("notify: NOTIFY_SECRET is not set; nothing sent")
            return
        ids = call(f"{a.url}?world={world}", secret).get("ids", [])
    tick, items = gather(a.db, ids, since)
    if a.dry:
        print(json.dumps({"world": world, "since": since, "tick": tick, "items": items}, ensure_ascii=False, indent=1)[:4000])
        return
    msg = f"{time.strftime('%FT%TZ', time.gmtime())} notify: {len(ids)} followed, {len(items)} with news"
    if ids or items:   # also with no news: letters that failed last time are sent again by landnam.world
        r = call(a.url, secret, {"world": world, "items": items})
        msg += f", {r}"
    print(msg)
    with open(os.path.join(os.path.dirname(memo), "notify-last.txt"), "w") as f:   # no addresses in it
        f.write(msg + "\n")
    seen[world] = tick
    json.dump(seen, open(memo, "w"))


if __name__ == "__main__":
    main()
