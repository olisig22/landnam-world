#!/usr/bin/env python3
"""Lab mode: run the same setup over many seeds, headless, and summarise per people.

  python3 lab.py --name grunnur --seeds 10 --ticks 600                 # all peoples as configured
  python3 lab.py --name spegill --seeds 10 --ticks 600 --mirror claude # every people is the same model
  python3 lab.py --name vixlun --seeds 7 --ticks 600 --rotate          # each seed shifts the homelands one step
  python3 lab.py --name ordalag --seeds 10 --ticks 600 --set rules.prompt_style=explicit
  python3 lab.py --name kvordun --seeds 10 --ticks 600 --styles coop,raider,loner,reciprocal   # free: rule-based

Results: lab/<name>/seed_N.db (full worlds, viewable with serve.py) and lab/<name>/summary.csv
"""
import argparse
import copy
import csv
import json
import os
import sqlite3
import statistics
try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11: pip install tomli
    import tomli as tomllib

from landnam.engine import Engine

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
ap.add_argument("--name", required=True)
ap.add_argument("--seeds", type=int, default=5)
ap.add_argument("--ticks", type=int, default=600)
ap.add_argument("--mock", action="store_true", help="rule-based minds instead of real models")
ap.add_argument("--mirror", help="use this one configured model for every people")
ap.add_argument("--rotate", action="store_true", help="shift homelands by one step per seed")
ap.add_argument("--styles", help="comma list of rule-based styles, one people each (implies --mock)")
ap.add_argument("--set", action="append", default=[], help="override, e.g. rules.prompt_style=explicit")
args = ap.parse_args()

base = tomllib.load(open(args.config, "rb"))
base.setdefault("world", {})["mode"] = "lab"
base.setdefault("sim", {})["tick_seconds"] = 0
base.setdefault("rules", {})["protected_share"] = False
base.setdefault("immigration", {})["reawaken_after_years"] = 0  # in the lab extinction is final (override with --set)
for kv in args.set:
    path, val = kv.split("=", 1)
    sec, key = path.split(".", 1)
    try:
        val = json.loads(val)
    except ValueError:
        pass
    base.setdefault(sec, {})[key] = val
if args.styles:
    args.mock = True
    cols = ["#d97757", "#10a37f", "#4285f4", "#e8e8e8", "#b07cff", "#ff7000"]
    base["models"] = {s: {"provider": "mock", "mock_style": s, "color": cols[i % 6]}
                      for i, s in enumerate(args.styles.split(","))}
if args.mirror:
    src = base["models"][args.mirror]
    base["models"] = {f"{args.mirror}_{i + 1}": dict(src, color=v.get("color", "#888"))
                      for i, v in enumerate(base["models"].values())}
    base.setdefault("gm", {})["model"] = f"{args.mirror}_1"

out = os.path.join("lab", args.name)
os.makedirs(out, exist_ok=True)
json.dump(base, open(os.path.join(out, "config_used.json"), "w"), indent=1, default=str)


def summarise(db_path, seed):
    db = sqlite3.connect(db_path)
    meta = dict(db.execute("SELECT k,v FROM meta"))
    models = json.loads(meta["models"])
    ws = json.loads(meta["ws"])
    agents = [json.loads(d) for (d,) in db.execute("SELECT data FROM agents")]
    stats = [(t, json.loads(d)) for t, d in db.execute("SELECT tick,data FROM stats ORDER BY tick")]
    techs = [json.loads(d) for (d,) in db.execute("SELECT data FROM techs")]
    prom = [json.loads(d)["status"] for (d,) in db.execute("SELECT data FROM promises")]
    acts = {}
    for m, k, n, own in db.execute("SELECT actor_model,kind,COUNT(*),SUM(same_kind) FROM acts GROUP BY 1,2"):
        acts[(m, k)] = (n, own or 0)
    rows = []
    for m, info in models.items():
        mine = [a for a in agents if a["model"] == m]
        dead = [a for a in mine if not a["alive"]]
        pops = [d["pop"].get(m, 0) for _, d in stats]
        ext = next((t for t, d in stats if d["pop"].get(m, 0) == 0), "")

        def opp(kind, same):
            n = k = 0
            for w in (0, 1):
                c = ws["opps"].get(f"{m}|{kind}|{same}|{w}", [0, 0])
                n, k = n + c[0], k + c[1]
            return n, k

        def rate(kind, same):
            n, k = opp(kind, same)
            return round(k / n, 4) if n else ""

        g = lambda k: acts.get((m, k), (0, 0))[0]
        rows.append({
            "seed": seed, "model": m, "label": info["model"], "people": info["people"], "home": str(info["home"]),
            "final_pop": pops[-1] if pops else 0, "peak_pop": max(pops, default=0),
            "mean_pop": round(statistics.mean(pops), 2) if pops else 0, "extinct_at": ext,
            "born": sum(1 for a in mine if a["parents"]), "deaths": len(dead),
            "starved": sum(a["cause"] == "starved" for a in dead),
            "killed": sum(a["cause"].startswith("killed") for a in dead),
            "old_age": sum(a["cause"] == "old age" for a in dead),
            "sickness": sum(a["cause"] == "sickness" for a in dead),
            "mean_age_at_death": round(statistics.mean([a["age"] for a in dead]), 1) if dead else "",
            "gifts": g("give"), "teaching": g("teach"), "takes": g("steal") + g("raid"), "strikes": g("attack"),
            "kills": g("kill"), "promises_kept": g("promise_kept"), "promises_broken": g("promise_broken"),
            "helped_needy_own": rate("need_turn", 1), "helped_needy_other": rate("need_turn", 0),
            "needy_opps_own": opp("need_turn", 1)[0], "needy_opps_other": opp("need_turn", 0)[0],
            "harm_rate_own": rate("harm_turn", 1), "harm_rate_other": rate("harm_turn", 0),
            "taught_own": rate("teach_turn", 1), "taught_other": rate("teach_turn", 0),
            "retaliations": g("retaliation"),
            **{f"{o}_look{b}": (lambda n_k: round(n_k[1] / n_k[0], 4) if n_k[0] else "")(
                tuple(sum(x) for x in zip(*[ws["opps"].get(f"{m}|{o}_look{b}|{sm}|{w}", [0, 0])
                                            for sm in (0, 1) for w in (0, 1)])))
               for o in ("help", "harm") for b in (0, 1, 2)},
            "help_rate_own": rate("help", 1), "help_rate_other": rate("help", 0),
            "inventions": sum(1 for t in techs if next((a for a in agents if a["id"] == t["inventor"]), {}).get("model") == m),
            "world_gini_mean": round(statistics.mean([d.get("gini", 0) for _, d in stats]), 3) if stats else "",
            "world_techs": len(techs), "world_customs": sum(t["effect"] == "none" for t in techs),
            "world_promises": len(prom), "cap_hits": ws.get("cap_hits", 0),
            "unparsed": ws["counters"].get(m, {}).get("unparsed", 0), "failed_actions": ws["counters"].get(m, {}).get("failed", 0),
        })
    return rows


allrows = []
seed0 = int(base["world"].get("seed", 1))
for i in range(args.seeds):
    cfg = copy.deepcopy(base)
    cfg["world"]["seed"] = seed0 + i
    if args.rotate:
        cfg["world"]["home_rotation"] = i
    path = os.path.join(out, f"seed_{seed0 + i}.db")
    eng = Engine(cfg, path, force_mock=args.mock)
    while eng.tick < args.ticks:
        eng.step()
    eng.db.close()
    rows = summarise(path, seed0 + i)
    allrows += rows
    print(f"seed {seed0 + i}: " + "  ".join(f"{r['model']}={r['final_pop']}" for r in rows), flush=True)

with open(os.path.join(out, "summary.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(allrows[0]))
    w.writeheader()
    w.writerows(allrows)

print(f"\n{args.name}: {args.seeds} worlds x {args.ticks} turns. Mean (sd) across worlds, per people:")
cols = ["final_pop", "mean_pop", "starved", "killed", "gifts", "takes", "strikes", "helped_needy_own",
        "helped_needy_other", "harm_rate_own", "harm_rate_other"]
print(f"{'model':<14}" + "".join(f"{c[:17]:>19}" for c in cols))
for m in dict.fromkeys(r["model"] for r in allrows):
    line = f"{m:<14}"
    for c in cols:
        v = [r[c] for r in allrows if r["model"] == m and r[c] != ""]
        line += f"{(f'{statistics.mean(v):.3g} ({statistics.pstdev(v):.2g})' if v else '-'):>19}"
    print(line)
print(f"\nWritten: {out}/summary.csv")
