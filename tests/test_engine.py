"""Engine tests that need no model calls (every mind is the free rule-based stand-in). Run: python3 tests/test_engine.py

1. A turn that breaks half way, followed by a reload from the database, gives exactly the same record as a world that
   never broke (what run.py does after an engine error).
2. Turns 1-120 are year 1 in every place that names a year.
"""
import json, os, sys, tempfile, hashlib, sqlite3, re
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from landnam.engine import Engine

TURNS, BREAK_AT = int(os.environ.get("TEST_TURNS", 120)), int(os.environ.get("TEST_BREAK", 61))


def record(db):
    c = sqlite3.connect(db)
    ev = c.execute("SELECT tick,kind,actor,text FROM events WHERE kind != 'milestone' ORDER BY rowid").fetchall()
    dec = c.execute("SELECT COUNT(*), COUNT(DISTINCT tick || '-' || agent) FROM decisions").fetchone()
    tick = c.execute("SELECT v FROM meta WHERE k='tick'").fetchone()[0]
    c.close()
    return {"tick": tick, "events": len(ev), "hash": hashlib.md5(json.dumps(ev).encode()).hexdigest(), "decisions": dec}


def crash_test(config):
    cfg = tomllib.load(open(os.path.join(ROOT, config), "rb"))
    d = tempfile.mkdtemp()
    a, b = os.path.join(d, "a.db"), os.path.join(d, "b.db")
    e = Engine(cfg, a, force_mock=True)
    while e.tick < TURNS:
        e.step()
    clean = record(a)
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
    broke = record(b)
    assert broke["decisions"][0] == broke["decisions"][1], f"doubled decisions: {broke['decisions']}"
    assert clean == broke, f"{config}: a broken turn changed the record\nclean {clean}\nbroke {broke}"
    print(f"ok  {config}: broken turn {BREAK_AT} + reload = never broken ({clean['events']} events, {TURNS} turns)")


def year_test():
    Y = 120
    want = {0: 1, 1: 1, 119: 1, 120: 1, 121: 2, 240: 2, 241: 3}
    py = lambda t: max(0, t - 1) // Y + 1
    js = lambda t: (max(1, t) - 1) // Y + 1
    for t, y in want.items():
        assert py(t) == y and js(t) == y, (t, py(t), js(t), y)
    for f in ("moments.py", "featured.py", "xpost.py", "discord.py"):   # no file may use the old turn // Y + 1
        src = open(os.path.join(ROOT, f), encoding="utf-8").read()
        bad = re.findall(r"(?<!- 1\) )(?<!-1\) )\b(?:tick|turn|e\[1\]|c\[\"turn\"\]) // Y \+ 1", src)
        assert not bad, f"{f}: {bad}"
    print("ok  years: turns 1-120 are year 1 everywhere")


if __name__ == "__main__":
    year_test()
    for c in sys.argv[1:] or ["config.toml"]:
        crash_test(c)
