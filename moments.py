#!/usr/bin/env python3
"""Moment of the day (19 Dec 2026): three moments from the world's last day, for readers of landnam.world to vote on.

Once a day (UTC) this picks three things that happened in the last day of the world (one world year is one day),
from its own record: a first in the world, a birth or a death, a gift or a lesson between two kinds, a group
founded, a place raised, something found out, a blow struck. Each moment is the event's own text, word for word,
with the being it is about. No two moments are about the same being or the same kind, so no model is shown more
than another. Yesterday's three are kept beside today's, so landnam.world can show which one readers chose.
Voting happens on landnam.world (src/moments.js); this only reads the database and writes moments.json.

  python moments.py --db data/landnam.db --state <dir>/state.json [--out <dir>/moments.json] [--world "..."]
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from landnam.pubfilter import clean  # noqa: E402
except ImportError:  # a frozen engine from before 29 Dec has no filter yet
    clean = lambda t: t  # noqa: E731

# how much a kind of event tells a reader who was not there; a first in the world tells the most
WEIGHT = {"milestone": 10, "death": 5, "birth": 4, "tribe": 6, "invent": 5, "build": 4, "teach": 4, "give": 3,
          "attack": 4, "adopt": 3, "promise": 4, "extinct": 9, "assemble": 7, "make": 2, "steal": 2, "discover": 3}
BETWEEN_KINDS = 5      # added when a gift, lesson, blow or theft passes between two kinds


def pick(con, since, now):
    models = json.loads(dict(con.execute("SELECT k,v FROM meta")).get("models") or "{}")
    cross = {(t, a, k) for t, a, k in con.execute(
        "SELECT tick,actor,kind FROM acts WHERE tick>? AND same_kind=0", (since,))}
    rows = []
    for eid, t, k, actor, text in con.execute(
            "SELECT id,tick,kind,actor,text FROM events WHERE tick>? AND tick<=? AND actor>0", (since, now)):
        w = WEIGHT.get(k)
        if not w or not text:
            continue
        if k == "death" and "old age" in text:
            w = 2
        if (t, actor, k) in cross:
            w += BETWEEN_KINDS
        if clean(text) != text:  # 29 Dec: a moment is never one the publication filter would withhold or change
            continue
        rows.append((w, -eid, eid, t, k, actor, text))
    out, beings, kinds, whats = [], set(), set(), {}
    while len(out) < 3:   # the best left, each kind of event counting less once it is already in
        best = None
        for row in rows:
            w, neid, eid, t, k, actor, text = row
            if actor in beings:
                continue
            r = con.execute("SELECT data FROM agents WHERE id=?", (actor,)).fetchone()
            if not r:
                continue
            a = json.loads(r[0])
            if a.get("model") in kinds:
                continue
            score = (w - 3 * whats.get(k, 0), neid)
            if best is None or score > best[0]:
                best = (score, row, a)
        if not best:
            break
        _, (w, _, eid, t, k, actor, text), a = best
        beings.add(actor)
        kinds.add(a.get("model"))
        whats[k] = whats.get(k, 0) + 1
        m = models.get(a.get("model"), {})
        out.append({"cid": f"e{eid}", "turn": t, "what": k, "text": re.sub(r"\s+", " ", text).strip(),
                    "being": {"id": actor, "name": a.get("name"), "kind": m.get("people") or a.get("kind"),
                              "model": a.get("mind") or m.get("model"), "look": a.get("look") or {},
                              "alive": bool(a.get("alive"))}})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--world", default=os.environ.get("LANDNAM_WORLD_LABEL", "the test world"))
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.state)), "moments.json")
    day = int(time.time() // 86400)
    old = {}
    if os.path.exists(out):
        try:
            old = json.load(open(out, encoding="utf-8"))
        except ValueError:
            old = {}
        if old.get("day") == day:
            return
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    meta = dict(con.execute("SELECT k,v FROM meta"))
    now = int(meta.get("tick", 0))
    Y = int(meta.get("year_length", 120))
    since = max(0, now - Y, int(old.get("until", 0)))  # since the last pick, at most one world year back
    cands = pick(con, since, now)
    con.close()
    if not cands:
        return
    for c in cands:
        c["year"] = max(0, c["turn"] - 1) // Y + 1  # turns 1-120 are year 1, as in the engine
    f = {"day": day, "date": time.strftime("%Y-%m-%d", time.gmtime()), "world": a.world, "until": now,
         "candidates": cands,
         "prev": {k: old[k] for k in ("day", "date", "world", "candidates") if k in old} if old.get("candidates") else None}
    tmp = out + ".tmp"
    json.dump(f, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, out)


if __name__ == "__main__":
    main()
