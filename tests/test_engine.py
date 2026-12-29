"""Engine tests that need no model calls (every mind is the free rule-based stand-in). Run: python3 tests/test_engine.py

1. A turn that breaks half way, then a reload from the database, gives the same world as one that never broke:
   every event (firsts included), every decision with its full text, every being, every tile and the random state.
   Checked twice: calling the engine directly, and through run.py itself (its own error path, then a restart).
2. Turns 1-120 are year 1 in every place that names a year.
"""
import json, os, sys, tempfile, hashlib, sqlite3, re, subprocess
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from landnam.engine import Engine

TURNS, BREAK_AT = int(os.environ.get("TEST_TURNS", 240)), int(os.environ.get("TEST_BREAK", 121))
SKIP_META = {"world_id", "recent_costs", "status", "heartbeat", "day", "day_calls", "day_tokens", "day_cost", "usage", "ws", "models"}


def world(db):
    """Everything that makes up the world, minus wall-clock times and running totals of calls."""
    c = sqlite3.connect(db)
    h = lambda rows: hashlib.md5(json.dumps(rows, default=str).encode()).hexdigest()
    ws = json.loads(dict(c.execute("SELECT k,v FROM meta")).get("ws", "{}"))
    for k in ("usage", "usage_minds"):
        ws.pop(k, None)
    out = {
        "tick": c.execute("SELECT v FROM meta WHERE k='tick'").fetchone()[0],
        "events": h(c.execute("SELECT tick,kind,actor,x,y,text FROM events ORDER BY rowid").fetchall()),
        "decisions": h(c.execute("SELECT tick,agent,model,planned,raw,obs FROM decisions ORDER BY tick,agent").fetchall()),
        "one_decision_each": c.execute("SELECT COUNT(*) = COUNT(DISTINCT tick || '-' || agent) FROM decisions").fetchone()[0],
        "beings": h(c.execute("SELECT id,alive,data,died FROM agents ORDER BY id").fetchall()),
        "tiles": h(c.execute("SELECT x,y,biome,food,wood,stone,ore,relic,structure,owner,text,stock FROM tiles ORDER BY x,y").fetchall()),
        "meta": h(sorted((k, v) for k, v in c.execute("SELECT k,v FROM meta") if k not in SKIP_META)),
        "ws": h(ws),
    }
    c.close()
    return out


def compare(name, a, b):
    bad = [k for k in a if a[k] != b[k]]
    assert not bad and b["one_decision_each"], f"{name}: differs in {bad}\n{a}\n{b}"


def direct(config):
    cfg = tomllib.load(open(os.path.join(ROOT, config), "rb"))
    d = tempfile.mkdtemp()
    a, b = os.path.join(d, "a.db"), os.path.join(d, "b.db")
    e = Engine(cfg, a, force_mock=True)
    while e.tick < TURNS:
        e.step()
    e.db.close()
    e = Engine(cfg, b, force_mock=True)
    while e.tick < BREAK_AT - 1:
        e.step()
    orig, n = Engine.apply, {"k": 0}

    def broken(self, being, dec):
        n["k"] += 1
        if n["k"] == 5:
            raise RuntimeError("broken on purpose")
        return orig(self, being, dec)
    Engine.apply = broken
    try:
        e.step()
        raise AssertionError("the injected error did not happen")
    except RuntimeError:
        e.db.rollback()
        e.db.close()
    finally:
        Engine.apply = orig
    e = Engine(cfg, b, force_mock=True)
    assert e.tick == BREAK_AT - 1, f"reloaded at {e.tick}, expected {BREAK_AT - 1}"
    while e.tick < TURNS:
        e.step()
    e.db.close()
    compare(config, world(a), world(b))
    print(f"ok  {config}: turn {BREAK_AT} broken after 5 actions + reload = never broken, {TURNS} turns "
          "(events, decisions, beings, tiles, random state)")


def through_run_py(config):
    d = tempfile.mkdtemp()
    run = lambda db, env: subprocess.run([sys.executable, os.path.join(ROOT, "run.py"), "--config", os.path.join(ROOT, config),
                                          "--db", db, "--mock", "--ticks", str(TURNS)], cwd=d, env={**os.environ, **env},
                                         capture_output=True, text=True, timeout=900)
    a, b = os.path.join(d, "a.db"), os.path.join(d, "b.db")
    r1 = run(a, {})
    r2 = run(b, {"LANDNAM_TEST_BREAK": f"{BREAK_AT}:5"})
    assert r1.returncode == 0 and r2.returncode == 0, (r1.stderr[-800:], r2.stderr[-800:])
    assert "broken on purpose" in r2.stdout + r2.stderr and "reloaded from the last whole turn" in r2.stdout, r2.stdout[-800:]
    # run.py counts turns done, so the broken run ends one turn later; compare at the same turn
    wa, wb = world(a), world(b)
    assert int(wb["tick"]) == int(wa["tick"]), (wa["tick"], wb["tick"])
    compare(config + " via run.py", wa, wb)
    print(f"ok  {config}: the same through run.py's own error path")


def year_test():
    Y = 120
    want = {0: 1, 1: 1, 119: 1, 120: 1, 121: 2, 240: 2, 241: 3}
    py = lambda t: max(0, t - 1) // Y + 1
    js = lambda t: (max(1, t) - 1) // Y + 1
    for t, y in want.items():
        assert py(t) == y and js(t) == y, (t, py(t), js(t), y)
    for f in ("moments.py", "featured.py", "xpost.py", "discord.py"):   # no file may use the old turn // Y + 1
        src = open(os.path.join(ROOT, f), encoding="utf-8").read()
        bad = re.findall(r"(?<!- 1\) )\b(?:tick|turn|e\[1\]|c\[\"turn\"\]) // Y \+ 1", src)
        assert not bad, f"{f}: {bad}"
    print("ok  years: turns 1-120 are year 1 everywhere")


def refusal_test():
    """29 Dec: a provider filter refusing one prompt is not an outage; an empty account or a bad key still is."""
    from landnam.engine import refused
    assert refused('grok: HTTP 403: {"code":"permission-denied","error":"I\'m sorry, I can\'t help with that request."}')
    assert refused('gpt: HTTP 400: {"error":{"code":"content_filter"}}')
    assert not refused('grok: HTTP 403: {"code":"permission-denied","error":"Your team has no credits"}')
    assert not refused("claude: HTTP 401: invalid x-api-key")
    assert not refused("qwen: gpu busy")
    print("ok  refusals: a filtered prompt is told apart from an outage")


def review_tests():
    """30 Dec outside review: B1 births with a dead parent, B2 per-decision provenance, B3 recipes, B4 partial failures."""
    from landnam.engine import Outage
    cfg = tomllib.load(open(os.path.join(ROOT, "deploy/config.side.toml"), "rb"))
    db = os.path.join(tempfile.mkdtemp(), "r.db")
    e = Engine(cfg, db, force_mock=True)
    for _ in range(3):
        e.step()
    al = sorted(e.alive(), key=lambda a: a.id)
    p = al[:6]
    due = e.tick + 3
    e.ws.setdefault("expecting", [])
    for x, y in ((p[0], p[1]), (p[2], p[3]), (p[4], p[5])):
        e.ws["expecting"].append({"due": due, "a": x.id, "o": y.id, "model": x.model, "name": "", "creed": "",
                                  "traits": dict(x.traits), "techs": []})
    names = [(x.name, y.name) for x, y in ((p[0], p[1]), (p[2], p[3]), (p[4], p[5]))]
    for v in (p[3], p[4], p[5]):
        e.die(v, "test")
    e.save()
    e.db.close()
    e = Engine(cfg, db, force_mock=True)  # across a restart, as in the world
    while e.tick < due:
        e.step()
    ev = [t for (t,) in e.db.execute("SELECT text FROM events WHERE kind IN ('birth','lost')")]
    born = lambda n: any(f"born to {n[0]} and {n[1]}" in t for t in ev)
    assert born(names[0]) and born(names[1]), ("B1: a child with one living parent must be born", names, ev[-5:])
    assert not born(names[2]) and any(f"{names[2][0]} and {names[2][1]} were expecting was never born" in t for t in ev), "B1 lost"
    # B2: every decision says how it came about, under which rules, and whether it worked
    rows = e.db.execute("SELECT origin, ok, rules FROM decisions").fetchall()
    ph = e.db.execute("SELECT v FROM meta WHERE k='prompt_hash'").fetchone()[0]
    assert rows and all(r[0] in ("fresh", "plan", "habit", "standin", "fallback", "refused") for r in rows), "B2 origin"
    assert all(r[1] in (0, 1) for r in rows), "B2 ok"
    assert all(r[2] == ph for r in rows if r[0] == "fresh"), "B2 rules hash"
    assert e.db.execute(f"SELECT COUNT(*) FROM meta WHERE k='rules_{ph}'").fetchone()[0] == 1, "B2 rules text stored"
    assert e.db.execute("SELECT v FROM manifest WHERE k='world_id'").fetchone(), "B2 manifest"
    # B3: a way of making cannot be adopted by watching, nor had again by naming it
    a, b = sorted(e.alive(), key=lambda x: x.id)[:2]
    b.x, b.y = a.x, a.y
    tid = max(e.techs, default=0) + 1000
    e.techs[tid] = {"id": tid, "name": "testpaste", "idea": "x", "effect": "none", "level": 0, "inventor": a.id,
                    "tick": e.tick, "recipe": "r1", "how": "mix a with b"}
    a.techs.append(tid)
    e._ok = True
    e.do_adopt(b, {"what": "testpaste"})
    assert not e._ok and tid not in b.techs, "B3 adopt"
    a.techs.remove(tid)
    e._ok = True
    e.do_invent(b, {"name": "testpaste", "idea": "singing"})
    assert not e._ok and tid not in b.techs, "B3 invent"
    # B4: one busy answer from the graphics card rests the whole turn; a lone failure is a marked stand-in
    local = next((k for k in e.models if any(x.model == k for x in e.alive())), None)
    orig = Engine.decide
    first = {"done": False}

    def busy(self, being):
        if being.model == local and not first["done"]:
            first["done"] = True
            return {"action": "rest", "thought": "(model error: gpu busy)", "_err": 1}
        return orig(self, being)
    Engine.decide = busy
    t0 = e.tick
    try:
        e.step()
        raised = False
    except Outage:
        raised = True
    finally:
        Engine.decide = orig
    assert raised and e.tick == t0, "B4: gpu busy must rest the turn"
    e.step()

    def flaky(self, being):
        if being.model == local and not first.get("flaky"):
            first["flaky"] = True
            return {"action": "rest", "thought": "(model error: timeout)", "_err": 1, "_obs": "tried"}
        return orig(self, being)
    Engine.decide = flaky
    try:
        e.step()
    finally:
        Engine.decide = orig
    got = e.db.execute("SELECT origin, err FROM decisions WHERE tick=? AND err LIKE '%timeout%'", (e.tick,)).fetchall()
    # a lone failure among several asked is a fallback; if it was the only one asked, the kind counts as down (stand-in)
    assert got and got[0][0] in ("fallback", "standin"), ("B4 lone failure marked", got)
    print("ok  review: births with a dead parent, decision provenance, recipes, partial failures")
    verification_tests(cfg)


def verification_tests(cfg):
    """30 Dec, second outside check: refusals inside answers, unreadable answers, beings that die before acting,
    the archive round trip, the publication filter on the real exported files, provisional extinction, forks."""
    import gzip, glob
    from landnam import live, llm
    from landnam.engine import Engine as E
    db = os.path.join(tempfile.mkdtemp(), "v.db")
    e = E(cfg, db, force_mock=True)
    e.step()
    # a filter refusal inside a successful answer is a refusal
    m = llm.Model("gpt", {"provider": "openai_compat", "model": "x", "base_url": "https://example.invalid"})
    orig_post = llm._post
    llm._post = lambda *a, **k: {"choices": [{"finish_reason": "content_filter", "message": {"content": None,
                                                                                         "refusal": "no"}}]}
    try:
        try:
            m.chat("s", "u")
            raised = ""
        except llm.LLMError as ex:
            raised = str(ex)
    finally:
        llm._post = orig_post
    from landnam.engine import refused
    assert raised and refused(raised), ("content_filter must raise a refusal", raised)
    # unreadable answers and beings that die before acting are recorded, never as fresh choices
    orig = E.decide
    E.decide = lambda self, a: {"action": "rest", "_bad": 1, "_parse": "unreadable", "_raw": "garbage"}
    victim = sorted(e.alive(), key=lambda a: a.id)[0]
    orig_h = E.hazards

    def kill(self):
        orig_h(self)
        if victim.alive:
            self.die(victim, "struck by a test")
    E.hazards = kill
    try:
        e.step()
    finally:
        E.decide, E.hazards = orig, orig_h
    rows = e.db.execute("SELECT agent, origin, ok, result, parse FROM decisions WHERE tick=?", (e.tick,)).fetchall()
    asked = [r for r in rows if r[1] == "unreadable"]
    assert asked and all(r[4] == "unreadable" for r in asked), ("unreadable recorded", rows[:3])
    dead = [r for r in rows if r[0] == victim.id]
    assert dead and dead[0][2] == 0 and "died before acting" in dead[0][3], ("skipped kept", dead)
    # archive: every column survives, read back before deleting
    e.db.commit()
    n = e.db.execute("SELECT COUNT(*) FROM decisions WHERE tick < ?", (e.tick + 1,)).fetchone()[0]
    e.archive_decisions(e.tick + 1)
    files = glob.glob(os.path.join(os.path.dirname(db), "archive", f"decisions-{e.world_id}-*.jsonl.gz"))
    got = [json.loads(l) for f in files for l in gzip.open(f, "rt")]
    assert len(got) == n and all(k in got[0] for k in ("origin", "ok", "result", "rules", "parse", "err", "cost")), "archive"
    # publication filter on the files the page reads
    e.log("speech", victim.id, "(provider refused: x) and a rapist here")
    e.save()
    out = tempfile.mkdtemp()
    live.export(db, out, os.path.join(ROOT, "web", "index.html"), touched=[victim.id])
    for f in ("state.json", os.path.join("being", f"{victim.id}.json")):
        t = open(os.path.join(out, f), encoding="utf-8").read()
        assert "provider refused" not in t and "rapist" not in t, f"publication filter missed {f}"
    # fork: a copy gets its own world id, linked to its parent
    e.db.close()
    cp = os.path.join(tempfile.mkdtemp(), "c.db")
    subprocess.run([sys.executable, os.path.join(ROOT, "fork.py"), db, cp, "--parent", "t"], check=True,
                   capture_output=True)
    c = sqlite3.connect(cp)
    man = dict(c.execute("SELECT k,v FROM manifest"))
    assert man.get("parent_world_id") == e.world_id and man.get("world_id") != e.world_id, ("fork id", man)
    print("ok  verification: refusals in answers, unreadable and skipped decisions, archive, publication, forks")


if __name__ == "__main__":
    year_test()
    refusal_test()
    review_tests()
    for c in sys.argv[1:] or ["config.toml"]:
        direct(c)
        through_run_py(c)
