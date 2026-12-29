#!/usr/bin/env python3
"""A plain-text report on a side world (a short engine test beside the running world). Reads the database only.

  python3 sidereport.py --db side.db > report.md
"""
import argparse
import collections
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from landnam.llm import parse_json  # noqa: E402  the engine's own reader, so "unreadable" means what it means there

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
args = ap.parse_args()
db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
meta = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('tick','version','usage','ws','status','day_cost','prompt_hash')"))
ws = json.loads(meta.get("ws", "{}"))
usage = json.loads(meta.get("usage", "{}"))
print(f"# Side world: engine {meta.get('version')}, turn {meta.get('tick')}\n")
print(f"Status: {meta.get('status') or 'running'}\n")
try:
    man = dict(db.execute("SELECT k,v FROM manifest"))
    print(f"World {man.get('world_id')}, engine {man.get('engine')}, code {man.get('code')}, rules {meta.get('prompt_hash', '')}\n")
except sqlite3.Error:
    pass
alive = collections.Counter(json.loads(d)["model"] for (d,) in db.execute("SELECT data FROM agents WHERE alive=1"))
print("## Per kind\n")
print("| kind | alive | calls | cost $ | unparsed | invalid | failed | habit | planned |")
print("|---|---|---|---|---|---|---|---|---|")
tot = 0
for k, u in usage.items():
    tot += u.get("cost", 0)
    print(f"| {k} | {alive.get(k, 0)} | {u.get('calls', 0)} | {u.get('cost', 0):.2f} | {u.get('unparsed', 0)} | {u.get('invalid', 0)} | "
          f"{u.get('failed', 0)} | {u.get('habit', 0)} | {u.get('planned', 0)} |")
if ws.get("longest_wait"):
    print("\nLongest wait for a fresh answer, per kind (turns): " + ", ".join(f"{k} {v}" for k, v in ws["longest_wait"].items()))
print(f"\nTotal cost so far: ${tot:.2f}. Causes of death: {json.dumps(ws.get('causes', {}))}\n")
ref = {}
for t, _, k, _ in ws.get("refusals", []):
    ref[k] = ref.get(k, 0) + 1
if ws.get("refusals"):
    print("## Prompts the provider's filter refused (latest 50; the being acted by stand-in)\n")
    for k, n in sorted(ref.items(), key=lambda kv: -kv[1]):
        print(f"- {k}: {n}, last at turn {max(t for t, _, m, _ in ws['refusals'] if m == k)}")
    print()
print("## Why actions failed (opening words, count)\n")
for k, n in sorted(ws.get("fails", {}).items(), key=lambda kv: -kv[1])[:25]:
    print(f"- {n}: {k}")
print()
if ws.get("origin"):
    print("## How actions came about (fresh answer / own plan / habit / stand-in), per kind\n")
    for k, o in ws["origin"].items():
        t = sum(o.values()) or 1
        print(f"- {k}: " + ", ".join(f"{n} {o.get(n, 0)} ({100 * o.get(n, 0) / t:.0f}%)" for n in ("fresh", "plan", "habit", "standin")))
    print()
if ws.get("fails_by"):
    print("## Top failures per kind, by how the action came about\n")
    for k, by in ws["fails_by"].items():
        for origin, f in by.items():
            top = sorted(f.items(), key=lambda kv: -kv[1])[:5]
            print(f"- {k} / {origin}: " + "; ".join(f"{n}x {w}" for w, n in top))
    print()
acts = collections.defaultdict(collections.Counter)
samples = collections.defaultdict(list)
for tick, model, raw in db.execute("SELECT tick, model, raw FROM decisions WHERE planned=0"):
    d = parse_json(raw)
    if d is None:
        acts[model]["(unreadable)"] += 1
        if len(samples["(unreadable)"]) < 8:  # the end shows whether it was cut off
            r = " ".join(str(raw).split())
            samples["(unreadable)"].append(f"t{tick} {model} ({len(r)} chars): ..." + r[-260:])
        continue
    a = str(d.get("action", "?"))[:14]
    acts[model][a] += 1
    if a in ("assemble", "release", "work", "dig") and len(samples[a]) < 14:
        samples[a].append(f"t{tick} {model}: " + json.dumps({k: v for k, v in d.items() if k != "plan"})[:330])
print("## What they chose (fresh decisions only)\n")
names = sorted({a for c in acts.values() for a in c}, key=lambda a: -sum(c[a] for c in acts.values()))
print("| mind | " + " | ".join(names) + " |")
print("|---|" + "---|" * len(names))
for m, c in acts.items():
    print(f"| {m} | " + " | ".join(str(c[a]) for a in names) + " |")
for a, rows in samples.items():
    print(f"\n### Samples: {a}\n")
    for r in rows:
        print("- " + r.replace("|", "/"))
made = ws.get("made", {})
print(f"\n## Made things: {len(made)} ({sum(1 for m in made.values() if m.get('parts'))} put together from parts)\n")
for m in sorted(made.values(), key=lambda m: m.get("tick", 0))[:60]:
    print(f"- t{m.get('tick')} {m['name']} (tier {m['tier']}, {m.get('how')}, by {m.get('people')}): {json.dumps(m.get('pw', {}))}")
tries = db.execute("SELECT model, outcome, COUNT(*) FROM attempts GROUP BY model, outcome").fetchall()
print("\n## Attempts to work things together\n")
for m, o, n in tries:
    print(f"- {m}: {o} {n}")
if not tries:
    print("- none")
land = ws.get("land", {})
print(f"\n## Land changed: {len(land)} tiles; " + json.dumps(collections.Counter(k for v in land.values() for k in v)))
print("\n## Firsts\n")
for tick, text in db.execute("SELECT tick, text FROM events WHERE kind='milestone' ORDER BY id"):
    print(f"- t{tick} {text[:220]}")
print("\n## Work, loosing and harm (latest 60)\n")
for tick, kind, text in reversed(db.execute("SELECT tick, kind, text FROM events WHERE kind IN ('work','invent','attack','climate') "
                                             "ORDER BY id DESC LIMIT 60").fetchall()):
    print(f"- t{tick} [{kind}] {text[:260]}")
