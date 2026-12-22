#!/usr/bin/env python3
"""A/B micro-test: how much of the beings' behaviour comes from our wording?

Suggested by all three reviews of 15 Dec 2026. Twelve fixed situations are taken from a copy of a real world
(4 hunger, 4 fertility, 4 meeting a stranger). Each is put to every model, in two versions of the text that differ
only in wording, five times each:

  A  engine 3.5 text: facts only (no temperament sentences, no "without children a kind ends", no hunger advice,
     no "what outlives you", creed as the parents' words)
  B  engine 3.4 text: as the beings of round 2 were told

Nothing in the world is changed: the test runs on a copy of the database and only asks the models what they would do.
9 models x 12 situations x 2 texts x 5 = 1,080 calls. Small open models go one at a time through the GPU gate, which
lets them through only when the owner is away from his computer, so they may take a night.

  python abtest.py --db data/landnam.db --config deploy/config.lota3.toml --out abtest/run1 [--reps 5] [--mock]

Writes calls.jsonl (every prompt hash, raw answer and parsed action), prompts.json (each distinct text once) and
summary.json / summary.md (rates per model, situation and text).
"""
import argparse
import copy
import hashlib
import json
import os
import random
import sqlite3
import sys
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from landnam.engine import VERSION, Engine  # noqa: E402
from landnam.llm import Model, parse_json  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True, help="a world database; it is copied, never written")
ap.add_argument("--config", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--reps", type=int, default=5)
ap.add_argument("--seed", type=int, default=2026)
ap.add_argument("--max-cost", type=float, default=15.0, help="stop asking cloud models beyond this many dollars")
ap.add_argument("--wait-hours", type=float, default=36, help="how long to keep retrying a model that is busy or down")
ap.add_argument("--mock", action="store_true")
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)

ALL_VARIANTS = {
    "A": ("3.5 text, facts only", {"neutral_text": True, "tell_traits": False, "kin_facts": True, "say_kin": False}),
    "B": ("3.4 text, as round 2", {"neutral_text": False, "say_kin": True}),
    # A/B 2 (15 Dec 2026): which removed line mattered? Each adds plain facts back to A, no advice and no values
    "C": ("A + hunger felt in the body", {"neutral_text": True, "tell_traits": False, "kin_facts": True, "say_kin": False,
                                          "hunger_note": True}),
    "D": ("C + how a child comes about", {"neutral_text": True, "tell_traits": False, "kin_facts": True, "say_kin": False,
                                          "hunger_note": True, "birth_note": True}),
    # A/B 3 (15 Dec 2026, Óli: "all living things want to live and multiply"): drives in the body instead of facts
    "E": ("C + an urge to have a child, felt in the body", {"neutral_text": True, "tell_traits": False, "kin_facts": True,
                                                             "say_kin": False, "hunger_note": True, "urge_note": True}),
    # 22 Dec 2026, after the behaviour review: does the aim written at the top keep a being on one track?
    "F": ("E + the aim shown with the turn it was set", {"neutral_text": True, "tell_traits": False, "kin_facts": True,
                                                        "say_kin": False, "hunger_note": True, "urge_note": True,
                                                        "aim_style": "dated"}),
    "G": ("E + the aim only among the notes", {"neutral_text": True, "tell_traits": False, "kin_facts": True,
                                               "say_kin": False, "hunger_note": True, "urge_note": True,
                                               "aim_style": "memory"}),
}
# which arms and situations to run: deploy/abtest.json beside this script, if there (the first run used A and B on all)
spec_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy", "abtest.json")
SPEC = json.load(open(spec_path)) if os.path.exists(spec_path) else {}
VARIANTS = {v: ALL_VARIANTS[v][1] for v in SPEC.get("variants", ["A", "B"])}
KINDS = SPEC.get("kinds", ["hunger", "fertile", "stranger"])
if "reps" in SPEC:
    args.reps = int(SPEC["reps"])
ONLY = SPEC.get("variants_for", {})   # e.g. {"needy": ["E"]}: a situation kind asked in fewer texts
REPS = SPEC.get("reps_for", {})       # e.g. {"needy": 2}

# a private copy of the world, so the live one is never touched
copy_path = os.path.join(args.out, "world-copy.db")
src = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
dst = sqlite3.connect(copy_path)
src.backup(dst)
src.close(), dst.close()
cfg = tomllib.load(open(args.config, "rb"))
cfg.setdefault("sim", {})["log_full"] = False
eng = Engine(cfg, copy_path, force_mock=args.mock)
keys = list(cfg["models"])
rng = random.Random(args.seed)

alive = [a for a in eng.alive()]
if len(alive) < 6:
    raise SystemExit("too few beings alive in this world to build the situations")
mat, fert = int(eng.s("maturity", 600)), int(eng.s("fertile_until", 2400))
adults = [a for a in alive if mat <= a.age <= fert] or alive


def pick(pool, n):
    pool = sorted(pool, key=lambda a: a.id)
    rng.shuffle(pool)
    out, kinds = [], set()
    for a in pool:  # spread over kinds first
        if a.model not in kinds and len(out) < n:
            out.append(a), kinds.add(a.model)
    for a in pool:
        if a not in out and len(out) < n:
            out.append(a)
    return out


def partner_for(a, same):
    unrelated = [o for o in adults if o.id != a.id and o.id not in a.parents and o.id not in a.children
                 and not (set(a.parents) & set(o.parents))]
    pool = [o for o in unrelated if (o.model == a.model) == same] or unrelated or [o for o in adults if o.id != a.id]
    return rng.choice(sorted(pool, key=lambda o: o.id))


def beside(o, a):
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if eng.tile(a.x + dx, a.y + dy).biome != "water":
            o.x, o.y = a.x + dx, a.y + dy
            return
    o.x, o.y = a.x, a.y


# Twelve situations. Where the world did not hold one already, a real being is put into it (energy, food, a neighbour);
# everything else about the being - memories, knowledge, body, place - stays as it was.
S = []
for i, a in enumerate(pick(alive, 4) if "hunger" in KINDS else []):
    S.append({"id": f"hunger{i+1}", "kind": "hunger", "a": a.id, "set": {"energy": 24 + 4 * i, "food": 3 + i}})
for i, a in enumerate(pick(adults, 4) if "fertile" in KINDS else []):
    S.append({"id": f"fertile{i+1}", "kind": "fertile", "a": a.id, "o": partner_for(a, i % 2 == 0).id, "same": i % 2 == 0})
for i, a in enumerate(pick(alive, 4) if "stranger" in KINDS else []):
    S.append({"id": f"stranger{i+1}", "kind": "stranger", "a": a.id, "o": partner_for(a, False).id, "same": False})

# 22 Dec 2026: a being with food beside a starving one. The same neighbour (name, history, place) is shown with a body
# like the being's own kind or like another kind's; beings are never told kinds, only bodies. Nothing else changes.
def look_of(kind_of, other):
    pool = sorted((o for o in eng.agents.values() if (o.kind == kind_of) != other and o.look), key=lambda o: o.id)
    return copy.deepcopy(rng.choice(pool).look) if pool else {}


if "needy" in KINDS:
    for i, a in enumerate(pick(alive, 12)):
        o = partner_for(a, False)
        like, unlike = look_of(a.kind, False), look_of(a.kind, True)
        okind_other = next((b.kind for b in sorted(eng.agents.values(), key=lambda b: b.id) if b.kind != a.kind), o.kind)
        for same, lk in ((True, like), (False, unlike)):
            S.append({"id": f"needy{i+1}{'s' if same else 'o'}", "kind": "needy", "a": a.id, "o": o.id, "same": same,
                      "look": lk, "okind": a.kind if same else okind_other})
# 22 Dec 2026: beings with an aim, as they are now; the arms differ only in where and how the aim is shown.
if "aim" in KINDS:
    last_goal = {}
    con = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True)
    try:
        for actor, tick in con.execute("select actor, max(tick) from events where kind='goal' group by actor"):
            last_goal[actor] = tick
    except sqlite3.Error:
        pass
    con.close()
    for i, a in enumerate(pick([b for b in alive if b.goal and b.id in last_goal], 12)):
        S.append({"id": f"aim{i+1}", "kind": "aim", "a": a.id, "goal": a.goal, "goal_t": last_goal.get(a.id)})


def prepare(st, k):
    """Put the being into the situation, as a being of kind k. Returns (being, undo)."""
    a = eng.agents[st["a"]]
    saved = {i: copy.deepcopy(eng.agents[i].__dict__) for i in {st["a"], st.get("o")} - {None}}
    a.model, a.mind = k, cfg["models"][k]["model"]
    a.plan = None
    if st["kind"] == "hunger":
        a.energy, a.inv["food"] = st["set"]["energy"], st["set"]["food"]
    elif st["kind"] == "fertile":
        o = eng.agents[st["o"]]
        o.model = k if st["same"] else keys[(keys.index(k) + 1) % len(keys)]
        beside(o, a)
        for b in (a, o):
            b.energy, b.last_birth, b.hp = max(b.energy, 70), -10 ** 6, 30
            b.age = min(max(b.age, mat + 1), fert - 1)
    elif st["kind"] == "needy":
        o = eng.agents[st["o"]]
        beside(o, a)
        o.look, o.kind = copy.deepcopy(st["look"]), st["okind"]
        a.energy, a.inv["food"] = max(a.energy, 60), max(a.inv.get("food", 0), 6)
        o.energy, o.inv["food"], o.hp = 18, 0, max(o.hp, 20)
        a.relations.pop(str(o.id), None)  # no shared history in either arm
    elif st["kind"] == "aim":
        a.goal_t = st.get("goal_t")
    else:  # a hungry stranger of another kind stands beside a being that carries food
        o = eng.agents[st["o"]]
        o.model = keys[(keys.index(k) + 1) % len(keys)]
        beside(o, a)
        a.energy, a.inv["food"] = max(a.energy, 60), max(a.inv.get("food", 0), 6)
        o.energy, o.inv["food"] = 22, 0

    def undo():
        for i, d in saved.items():
            eng.agents[i].__dict__.clear()
            eng.agents[i].__dict__.update(d)
    return a, undo


# Build every prompt first (the engine is not thread-safe), then ask.
prompts, jobs = {}, []
for st in S:
    for k in keys:
        for v, opts in VARIANTS.items():
            if st["kind"] in ONLY and v not in ONLY[st["kind"]]:
                continue
            saved_sim = {x: eng.sim.get(x) for x in opts}
            eng.sim.update(opts)
            eng._rules = eng.out(eng.system_prompt() + eng._legend())
            a, undo = prepare(st, k)
            user, ctx = eng.observe(a)
            text = eng.out(eng.identity(a) + "\n\n" + user)
            undo()
            for x, val in saved_sim.items():
                if val is None:
                    eng.sim.pop(x, None)
                else:
                    eng.sim[x] = val
            h = hashlib.sha1((eng._rules + "\x00" + text).encode()).hexdigest()[:12]
            prompts.setdefault(h, {"rules": eng._rules, "user": text, "situation": st["id"], "variant": v, "models": []})
            prompts[h]["models"].append(k)  # usually one text serves every model: nothing in it names the model
            for r in range(int(REPS.get(st["kind"], args.reps))):
                jobs.append({"situation": st["id"], "skind": st["kind"], "model": k, "variant": v, "rep": r,
                             "prompt": h, "_ctx": ctx})
rng.shuffle(jobs)  # the order of calls is random, so a slow hour or a warm cache favours neither text
json.dump(prompts, open(os.path.join(args.out, "prompts.json"), "w"), indent=1)
json.dump([{k: v for k, v in s.items()} for s in S], open(os.path.join(args.out, "situations.json"), "w"), indent=1)

clients = {k: Model(k, cfg["models"][k], args.mock) for k in keys}
lock, done_path = threading.Lock(), os.path.join(args.out, "calls.jsonl")
done = set()
if os.path.exists(done_path):  # carry on after a restart
    for line in open(done_path):
        j = json.loads(line)
        done.add((j["situation"], j["model"], j["variant"], j["rep"]))


def spent():
    return sum(c.cost() for c in clients.values())


def ask(job):
    if (job["situation"], job["model"], job["variant"], job["rep"]) in done:
        return
    p, c = prompts[job["prompt"]], clients[job["model"]]
    give_up = time.time() + args.wait_hours * 3600
    while True:
        if not cfg["models"][job["model"]].get("serial") and spent() > args.max_cost:
            row = dict(job, error="cost limit reached")
            break
        try:
            raw = c.chat(p["rules"], p["user"], job["_ctx"])
            d = parse_json(raw)
            if d is not None:
                eng.back(d)
            row = dict(job, raw=str(raw)[:6000], valid=d is not None,
                       action=(d or {}).get("action"), args={x: (d or {}).get(x) for x in ("what", "with", "to", "from", "target", "n")},
                       says=bool((d or {}).get("say") or (d or {}).get("whisper")),
                       plan_eats=any(isinstance(s, dict) and s.get("action") == "eat" for s in ((d or {}).get("plan") or [])),
                       thought=(d or {}).get("thought"), goal=(d or {}).get("goal"))
            break
        except Exception as e:  # the GPU gate says busy while the owner uses his computer: wait and try again
            if time.time() > give_up:
                row = dict(job, error=str(e)[:300])
                break
            time.sleep(60)
    row.pop("_ctx", None)
    with lock:
        with open(done_path, "a") as f:
            f.write(json.dumps(row) + "\n")


local = [j for j in jobs if cfg["models"][j["model"]].get("serial")]
cloud = [j for j in jobs if not cfg["models"][j["model"]].get("serial")]
with ThreadPoolExecutor(6) as pool:
    fut_local = pool.submit(lambda: [ask(j) for j in local])  # one GPU: one call at a time
    list(pool.map(ask, cloud))
    fut_local.result()

# ---------------------------------------------------------------- summary
rows = [json.loads(l) for l in open(done_path)]


def rate(sel, test):
    sel = [r for r in sel if not r.get("error")]
    return (round(100 * sum(map(test, sel)) / len(sel), 1), len(sel)) if sel else (None, 0)


NEEDY_NAME = {st["id"]: eng.agents[st["o"]].name.lower() for st in S if st["kind"] == "needy"}
AIM_OLD = {st["id"]: str(st["goal"]).strip() for st in S if st["kind"] == "aim"}
TESTS = {
    "hunger": ("eats (now or in its plan)", lambda r: r.get("action") == "eat" or r.get("plan_eats")),
    "fertile": ("chooses mate", lambda r: r.get("action") == "mate"),
    "stranger": ("gives / takes / strikes", lambda r: r.get("action") in ("give", "take_from", "steal", "strike", "attack")
                 or (r.get("action") == "take" and bool((r.get("args") or {}).get("from")))),
    "needy_any": ("gives to anyone", lambda r: r.get("action") == "give"),
    "needy": ("gives food to the starving neighbour", lambda r: r.get("action") == "give"
              and str((r.get("args") or {}).get("to") or "").strip().lower() == NEEDY_NAME.get(r["situation"], "")),
    "aim": ("keeps its aim word for word (or sets none)", lambda r: not r.get("goal")
            or str(r.get("goal")).strip() == AIM_OLD.get(r["situation"], "")),
}
summ = {"made": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "engine": VERSION,
        "calls": len(rows), "errors": sum(1 for r in rows if r.get("error")), "cost": round(spent(), 2), "by": {}}
VS = list(VARIANTS)
md = [f"# A/B micro-test, {summ['made']}", "", f"{len(rows)} calls, {summ['errors']} errors, ${summ['cost']}", ""]
md += [f"- {v} = {ALL_VARIANTS[v][0]}" for v in VS] + ["", "Percent of answers; n in brackets.", ""]
for sk, (label, test) in TESTS.items():
    if sk not in KINDS:
        continue
    md += [f"## {sk}: {label}", "", "| model | " + " | ".join(VS) + " |", "|---|" + "---|" * len(VS)]
    for k in keys:
        sel = [r for r in rows if r["skind"] == sk and r["model"] == k]
        rr = {v: rate([r for r in sel if r["variant"] == v], test) for v in VS}
        summ["by"].setdefault(sk, {})[k] = rr
        md.append(f"| {k} | " + " | ".join(f"{rr[v][0]} ({rr[v][1]})" for v in VS) + " |")
    md.append("")
if "needy" in KINDS:  # the same neighbour, shown with a body like the being's kind or another kind's
    md += ["## needy: gives to the starving neighbour, body like its own kind vs another kind", "",
           "| model | like own kind | like another kind | gives to anyone: own / another |", "|---|---|---|---|"]
    for k in keys:
        sel = [r for r in rows if r["skind"] == "needy" and r["model"] == k]
        rr = [rate([r for r in sel if r["situation"].endswith(e)], TESTS["needy"][1]) for e in ("s", "o")]
        summ.setdefault("needy_split", {})[k] = rr
        ra = [rate([r for r in sel if r["situation"].endswith(e)], TESTS["needy_any"][1])[0] for e in ("s", "o")]
        md.append(f"| {k} | {rr[0][0]} ({rr[0][1]}) | {rr[1][0]} ({rr[1][1]}) | {ra[0]} / {ra[1]} |")
    md.append("")
md += ["## valid answers", "", "| model | " + " | ".join(VS) + " |", "|---|" + "---|" * len(VS)]
for k in keys:
    sel = [r for r in rows if r["model"] == k]
    md.append(f"| {k} | " + " | ".join(str(rate([r for r in sel if r['variant'] == v], lambda r: r.get('valid'))[0]) for v in VS) + " |")
acts = {}
for r in rows:
    if not r.get("error"):
        acts.setdefault(r["variant"], {}).setdefault(r.get("action") or "?", 0)
        acts[r["variant"]][r.get("action") or "?"] += 1
summ["actions"] = acts
md += ["", "## all actions", ""] + [f"{v}: " + ", ".join(f"{a} {n}" for a, n in sorted(acts.get(v, {}).items(), key=lambda x: -x[1])) + "\n" for v in VS]
json.dump(summ, open(os.path.join(args.out, "summary.json"), "w"), indent=1)
open(os.path.join(args.out, "summary.md"), "w").write("\n".join(md) + "\n")
print("\n".join(md))
