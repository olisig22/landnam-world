#!/usr/bin/env python3
"""Writes history.json beside state.json: how the known world grew, turn by turn, for the map on landnam.world.

Everything comes from the world's own record and nothing is filled in: when each piece of land was first seen
(tiles.seen), where every being stood (the snapshots the engine keeps every 30 turns), how many of each kind were alive
(stats), where places were raised and the firsts (events). It only reads the database.

  python history.py --db <data>/landnam.db --state <dir>/state.json [--out <dir>/history.json] [--every 1800]
"""
import argparse
import json
import os
import re
import sqlite3
import time

BIOMES = ["water", "plains", "forest", "hills", "mountain", "ruins", "saltflat"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--world", default=os.environ.get("LANDNAM_WORLD_LABEL", "the test world"))
    ap.add_argument("--every", type=int, default=1800, help="do nothing if the file is younger than this (seconds)")
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(a.state), "history.json")
    if os.path.exists(out) and time.time() - os.path.getmtime(out) < a.every:
        return
    S = json.load(open(a.state, encoding="utf-8"))
    kinds = list((S.get("models") or {}).keys())
    ki = {k: i for i, k in enumerate(kinds)}
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)

    tiles = [[x, y, BIOMES.index(b) if b in BIOMES else 0, seen or 0]
             for x, y, b, seen in db.execute("SELECT x,y,biome,seen FROM tiles")]
    tiles.sort(key=lambda t: t[3])

    snaps = []
    for tick, data in db.execute("SELECT tick,data FROM snapshots ORDER BY tick"):
        d = json.loads(data)
        snaps.append([tick, [[i, x, y, ki.get(m, -1)] for i, x, y, m in d.get("a", [])]])

    pop = []
    for tick, data in db.execute("SELECT tick,data FROM stats ORDER BY tick"):
        if tick % 5 == 0:
            p = json.loads(data).get("pop", {})
            pop.append([tick, [p.get(k, 0) for k in kinds]])

    model_of = {}
    for i, data in db.execute("SELECT id,data FROM agents"):
        model_of[i] = json.loads(data).get("model")
    places = []
    for tick, actor, x, y, text in db.execute("SELECT tick,actor,x,y,text FROM events WHERE kind='build' ORDER BY id"):
        m = re.search(r'raised "([^"]+)"', text or "")
        if m:
            places.append([tick, x, y, m.group(1), ki.get(model_of.get(actor), -1)])
    firsts = [[tick, x, y, ki.get(model_of.get(actor), -1), re.sub(r"^FIRST:\s*", "", text)]
              for tick, actor, x, y, text in db.execute(
                  "SELECT tick,actor,x,y,text FROM events WHERE kind='milestone' ORDER BY id")]
    db.close()

    M = S.get("models") or {}
    h = {"world": a.world, "made": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "tick": S.get("tick"),
         "engine": S.get("version"), "year_length": S.get("year_length"),
         "kinds": [{"key": k, "kind": M[k].get("people"), "model": M[k].get("model"), "look": M[k].get("look"),
                    "home": M[k].get("home")} for k in kinds],
         "biomes": BIOMES, "tiles": tiles, "snaps": snaps, "pop": pop, "places": places, "firsts": firsts}
    tmp = out + ".tmp"
    json.dump(h, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, out)


if __name__ == "__main__":
    main()
