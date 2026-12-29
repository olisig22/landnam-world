#!/usr/bin/env python3
"""Copy a world at its current turn so the copy can continue under different settings (Landnám Labs, 19 Dec 2026).

The copy is exact: land, beings, their memories and relations, places, knowledge, the world's random state and its
whole record. It is made with SQLite's backup, so a world that is running can be copied safely. The copy remembers
where it came from (meta: fork_parent, fork_tick, fork_time, fork_note, fork_change) and its record says so, as an
intervention at the turn of the copy, so nobody can mistake it for the original.

  python3 fork.py landnam.db copy.db                                   # an unchanged copy
  python3 fork.py landnam.db copy.db --parent "third test world" --config deploy/config.fork-x.toml --note "arm B"
  python3 run.py --db copy.db --config deploy/config.fork-x.toml       # the copy goes on from the same turn

With --config, the settings that differ from the ones the parent last ran with are listed in fork_change, so what the
copy changed is on record before it takes a single turn.

--reset-memory (Ship of Theseus, arms C and D) empties what a being remembers of its own life and of others: its life
story, notes, relations (who helped or harmed it, what it saw and heard), recent happenings, stated
intents, goal and plans. Kept: its body, age, kin, belongings, skills (practice) and know-how (techs), and its creed.
What others remember of it, and the marks it left on the land, stay as they are. Selector: "all", "kind:<model key>"
(e.g. kind:claude) or ids "12,15,40". The beings reset are listed in meta fork_reset.

  python3 fork.py landnam.db armC.db --reset-memory kind:claude --note "Labs identity pilot, arm C"
"""
import argparse
import json
import sqlite3
import time

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib


# what "memory" means for --reset-memory: the being's own record of its life and of others (see the docstring)
MEMORY = {"life": [], "notes": [], "relations": {}, "recent": [], "thoughts": [], "goal": "",
          "plan": None, "proposal": None, "last": ""}


def flat(d, pre=""):
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, dict):
            out.update(flat(v, f"{pre}{k}."))
        else:
            out[f"{pre}{k}"] = v
    return out


def diff(old, new):
    a, b = flat(old), flat(new)
    return {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--parent", default="", help="what the source world is called (e.g. 'third test world')")
    ap.add_argument("--config", default="", help="the config the copy will run with; its differences are recorded")
    ap.add_argument("--note", default="", help="why the copy exists (e.g. 'Labs: arm A, unchanged')")
    ap.add_argument("--reset-memory", default="", help='"all", "kind:<model key>" or "12,15,40" (living beings only)')
    a = ap.parse_args()
    src = sqlite3.connect(f"file:{a.src}?mode=ro", uri=True)
    dst = sqlite3.connect(a.dst)
    src.backup(dst)
    src.close()
    meta = dict(dst.execute("SELECT k,v FROM meta"))
    tick = int(meta.get("tick", 0))
    change = {}
    if a.config:
        with open(a.config, "rb") as f:
            new = tomllib.load(f)
        old = json.loads(meta.get("config") or "{}")
        change = diff(old, new)
    reset = []
    if a.reset_memory:
        sel = a.reset_memory.strip()
        ids = {int(x) for x in sel.split(",") if x.strip().isdigit()} if sel[:1].isdigit() else None
        for i, raw in dst.execute("SELECT id,data FROM agents WHERE alive=1").fetchall():
            b = json.loads(raw)
            if not (sel == "all" or (ids is not None and i in ids) or (sel.startswith("kind:") and b.get("model") == sel[5:])):
                continue
            for k, empty in MEMORY.items():
                if k in b:
                    b[k] = type(empty)(empty) if isinstance(empty, (list, dict)) else empty
            dst.execute("UPDATE agents SET data=? WHERE id=?", (json.dumps(b), i))
            reset.append(i)
        change["memory_reset"] = [None, f"{len(reset)} beings ({sel})"]
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rec = {"fork_parent": a.parent or a.src, "fork_tick": tick, "fork_time": when, "fork_note": a.note,
           "fork_change": json.dumps(change, default=str), "fork_config": a.config,
           "fork_reset": json.dumps(reset)}
    dst.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)", [(k, str(v)) for k, v in rec.items()])
    # A copy has a budget of its own: what the parent spent today does not count against it.
    dst.execute("DELETE FROM meta WHERE k IN ('day','day_calls','day_tokens','day_cost','recent_costs')")
    # 30 Dec (verification): a copy is a new world. It gets its own id, linked to its parent's, so it can never pass
    # for the world it came from.
    if dst.execute("SELECT name FROM sqlite_master WHERE name='manifest'").fetchone():
        import uuid
        old = dst.execute("SELECT v FROM manifest WHERE k='world_id'").fetchone()
        dst.execute("INSERT OR REPLACE INTO manifest VALUES('parent_world_id', ?)", (old[0] if old else "",))
        dst.execute("INSERT OR REPLACE INTO manifest VALUES('parent_tick', ?)", (str(tick),))
        dst.execute("INSERT OR REPLACE INTO manifest VALUES('world_id', ?)", (uuid.uuid4().hex[:16],))
        dst.execute("DELETE FROM meta WHERE k='world_id'")
    what = "; ".join(f"{k}: {v[0]!r} -> {v[1]!r}" for k, v in change.items()) or "nothing"
    text = (f"INTERVENTION: this world is a copy of {rec['fork_parent']} at turn {tick}, made {when}"
            + (f" ({a.note})" if a.note else "") + f". Settings changed: {what}.")
    cols = [r[1] for r in dst.execute("PRAGMA table_info(events)")]
    if "imp" in cols:
        dst.execute("INSERT INTO events(tick,kind,actor,x,y,text,imp) VALUES(?,?,?,?,?,?,?)",
                    (tick, "intervention", 0, None, None, text[:4000], 3))
    else:
        dst.execute("INSERT INTO events(tick,kind,actor,x,y,text) VALUES(?,?,?,?,?,?)",
                    (tick, "intervention", 0, None, None, text[:4000]))
    dst.commit()
    dst.close()
    print(f"Copied {a.src} -> {a.dst} at turn {tick}. Changed: {what}")


if __name__ == "__main__":
    main()
