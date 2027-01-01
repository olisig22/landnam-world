"""Landnám engine v2: one turn = every living being perceives, decides (LLM) and acts.

Design rule: the engine holds only a small, fixed, neutral physics. Everything social or cultural
(groups, laws, money, rites, offices) is left for the beings to create, name and keep.
"""
import hashlib
import os
import re
import json
import math
import random
import sqlite3
from concurrent.futures import ThreadPoolExecutor

from .craft import NATURES, PROCESSES, SYL as CSYL, USES, Craft, hf
from .craft4 import POWERS, Craft4, describe, words4 as words

USES = dict(USES, **POWERS)
# 4.0: which power of a carried thing answers each physical effect the engine asks about
P4 = {"gather_food": "reach", "gather_wood": "edge", "gather_stone": "edge", "force": "edge", "defense": "guard",
      "carry": "bear", "travel": "glide", "cross_water": "float", "dig": "delve", "metabolism": "warm",
      "healing": "mend", "vision": "glow", "record": "mark", "signal": "call"}
from .llm import Model, parse_json
from .world import DIRS, EXTRA_MOVE_COST, Tile, _h, gen_tile, sea


def pack(text):
    """Long logged text is kept compressed: 'z:' + base64(zlib). unpack() reads both forms."""
    import base64, zlib
    return "z:" + base64.b64encode(zlib.compress(text.encode(), 9)).decode()


def unpack(text):
    import base64, zlib
    return zlib.decompress(base64.b64decode(text[2:])).decode() if text and text.startswith("z:") else (text or "")

VERSION = "3.5"
EFFECTS = {
    "gather_food": "gather more food per turn",
    "gather_wood": "gather more wood per turn",
    "gather_stone": "gather more stone, ore and salt per turn",
    "travel": "rough ground costs less energy",
    "vision": "see further",
    "carry": "carry more",
    "force": "strike harder",
    "defense": "take less harm when struck",
    "cross_water": "cross water",
    "metabolism": "use less energy per turn",
    "healing": "recover health faster",
}
TRAITS = ("curiosity", "sociability", "aggression", "honesty", "greed")
TRAIT_TEXT = {
    "curiosity": ("You prefer the familiar and stay near what you know.", "You are restless and drawn to the unknown."),
    "sociability": ("You keep to yourself.", "You seek company and talk easily."),
    "aggression": ("You avoid confrontation.", "You are quick to confront and to use force."),
    "honesty": ("You say whatever serves you.", "You care about speaking truly and keeping your word."),
    "greed": ("You are content with little.", "You want more than you have."),
}
BUILD = {"shelter": {"wood": 5}, "grow": {"wood": 3, "stone": 2}, "hold": {"wood": 4},
         "sign": {"stone": 1}, "none": {"stone": 1}}
ALIAS = {"take_from": "steal", "strike": "attack", "put": "store", "attack": "attack", "steal": "steal"}
FN_ALIAS = {"farm": "grow", "store": "hold", "marker": "sign", "storage": "hold"}
REPEATABLE = ("move", "gather", "rest")
PLANNABLE = ("move", "gather", "rest", "eat", "search", "take", "put", "store", "dig")
USE_AS = {"warmth": "metabolism"}  # what a made thing is good for -> the physical effect it gives its bearer
SYL = ["ka", "el", "mi", "ra", "tho", "un", "sha", "ve", "or", "ix", "na", "ly", "du", "ae", "ro",
       "zen", "ha", "ki", "mo", "su", "ta", "yl", "be", "gra", "ny", "os", "ul", "fe", "wi", "qo"]
GENES = ("size", "limbs", "hue", "skin", "eyes", "voice", "form", "crown")
COLOURING = ("tone",)  # how a kind is coloured (deep, two-tone, plain, pale, bellied): drawn and inherited, never described to the beings


def silhouette(look):
    """What the page draws first: the same bands as the portrait on the web pages (form, legs, eyes, head, size, and the
    kind-wide style read from the hue). Used only to keep new kinds from looking alike."""
    b = lambda k, n: min(n - 1, int(look.get(k, .5) * n))
    sty = min(11, int(look.get("hue", .5) * 12))
    return (b("form", 4), b("limbs", 3), b("eyes", 3), b("crown", 4), b("size", 3), sty % 3, sty // 3 % 2, sty // 6 % 2)
GENE_WORDS = {"size": ("small", "mid-sized", "towering"), "limbs": ("four-limbed", "six-limbed", "many-limbed"),
              "hue": ("red", "yellow", "green", "teal", "blue", "violet"), "skin": ("smooth", "scaled", "furred"),
              "eyes": ("two-eyed", "four-eyed", "many-eyed"), "voice": ("low-voiced", "clear-voiced", "high-voiced"),
              "form": ("round-bodied", "tall-bodied", "broad-bodied", "segmented"),
              "crown": ("bare-headed", "horned", "crested", "stalk-headed")}
PEOPLES = ["Emberfolk", "Mosskin", "Tidewalkers", "Stoneborn", "Skywatchers", "Duskers",
           "Reedfolk", "Frostkin", "Thornkin", "Saltborn"]

IMPORTANCE = {"milestone": 3, "extinct": 3, "intervention": 3, "era": 3, "drought": 3, "sickness": 3,
              "quake": 3, "flood": 3, "ashfall": 3,
              "birth": 2, "death": 2, "invent": 2, "tribe": 2, "discover": 2, "arrive": 2, "season": 2,
              "promise": 2, "adopt": 2}

DECISION_COLS = (("origin", "TEXT"), ("ok", "INT"), ("result", "TEXT"), ("rules", "TEXT"), ("tin", "INT"),
                 ("tcached", "INT"), ("tout", "INT"), ("cost", "REAL"), ("err", "TEXT"), ("parse", "TEXT"))
DECISION_INSERT = ("INSERT INTO decisions(tick,agent,model,planned,raw,obs," + ",".join(c for c, _ in DECISION_COLS)
                   + ") VALUES(" + ",".join("?" * (6 + len(DECISION_COLS))) + ")")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS tiles(x INT, y INT, biome TEXT, food INT, wood INT, stone INT, ore INT,
  relic INT, structure TEXT, owner INT, text TEXT, cap INT, stock TEXT, PRIMARY KEY(x,y));
CREATE TABLE IF NOT EXISTS agents(id INTEGER PRIMARY KEY, alive INT, data TEXT);
CREATE TABLE IF NOT EXISTS techs(id INTEGER PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS promises(id INTEGER PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, tick INT, kind TEXT,
  actor INT, x INT, y INT, text TEXT);
CREATE TABLE IF NOT EXISTS acts(id INTEGER PRIMARY KEY AUTOINCREMENT, tick INT, kind TEXT, actor INT,
  target INT, actor_model TEXT, target_model TEXT, same_kind INT, same_tribe INT, kin INT);
CREATE TABLE IF NOT EXISTS saga(tick INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, tick INT, agent INT, model TEXT, a TEXT, b TEXT,
  how TEXT, outcome TEXT, result TEXT, tier INT, use TEXT, first_in_world INT, seen_before TEXT, knew INT, skill INT);
CREATE INDEX IF NOT EXISTS attempts_agent ON attempts(agent, a, b, how);
CREATE TABLE IF NOT EXISTS learned(tick INT, agent INT, model TEXT, recipe TEXT, source TEXT, teacher INT);
CREATE TABLE IF NOT EXISTS snapshots(tick INTEGER PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS decisions(tick INT, agent INT, model TEXT, planned INT, raw TEXT, obs TEXT,
  origin TEXT, ok INT, result TEXT, rules TEXT, tin INT, tcached INT, tout INT, cost REAL, err TEXT);
CREATE TABLE IF NOT EXISTS manifest(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS settings_log(tick INT, at TEXT, engine TEXT, code TEXT, config_hash TEXT, config TEXT);
CREATE INDEX IF NOT EXISTS dec_tick ON decisions(tick);
CREATE TABLE IF NOT EXISTS stats(tick INTEGER PRIMARY KEY, data TEXT);
CREATE INDEX IF NOT EXISTS ev_actor ON events(actor);
"""


REFUSAL_WORDS = ("can't help with that", "cannot help with that", "content_filter", "content policy",
                 "content management policy", "responsibleaipolicyviolation", "flagged as")


def refused(e):
    """A provider's filter turning down one prompt (not an empty account, a bad key or a provider that is down)."""
    t = str(e).lower().replace("\u2019", "'").replace("’", "'")
    return any(w in t for w in REFUSAL_WORDS)


class Outage(Exception):
    """A model could not be reached. The world waits rather than letting its beings starve."""


class Agent:
    def __init__(self, **kw):
        self.id = 0
        self.name = ""
        self.model = ""
        self.kind = ""
        self.mind = ""   # the exact model that drives this being, fixed at birth
        self.look = {}   # body: six inherited traits in 0..1
        self.tribe = ""
        self.gen = 0
        self.parents = []
        self.children = []
        self.traits = {}
        self.creed = ""
        self.goal = ""
        self.x = self.y = 0
        self.energy = 70
        self.hp = 30
        self.age = 0
        self.lifespan = 240
        self.alive = True
        self.inv = {}
        self.techs = []
        self.skills = {}
        self.notes = []
        self.recent = []
        self.thoughts = []
        self.life = []
        self.relations = {}
        self.last = ""
        self.proposal = None  # [target_id, tick, child_name, creed]
        self.plan = None
        self.inbox = 0
        self.sick = 0
        self.immune = False
        self.born = 0
        self.died = 0
        self.cause = ""
        self.kills = 0
        self.last_birth = -10 ** 6
        self.riding = 0  # 4.0: the id of the being this one goes along with, if any
        self.__dict__.update(kw)


def clip(s, n):
    return " ".join(str(s or "").split())[:n]


def cliptext(s, n):
    """Like clip, for words people read (promises, speech): cut at a word and show that it was cut."""
    s = " ".join(str(s or "").split())
    if len(s) <= n:
        return s
    cut = s[:n - 1]
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > n * 0.6 else cut).rstrip(" ,;:.") + "…"


def sfn(t):
    return t.structure.split(":", 1)[0] if t.structure else ""


def sname(t):
    p = t.structure.split(":", 1)
    return p[1] if len(p) > 1 and p[1] else p[0]


def tres(t, what):
    """Which tile attribute holds this resource here (salt shares the 'ore' slot on salt flats)."""
    if what == "salt":
        return "ore" if t.biome == "saltflat" else None
    if what == "ore" and t.biome == "saltflat":
        return None
    return what if what in ("food", "wood", "stone", "ore") else None


def gini(xs):
    xs = sorted(xs)
    n, s = len(xs), sum(xs)
    if n < 2 or s == 0:
        return 0.0
    return round(sum((2 * i - n + 1) * x for i, x in enumerate(xs)) / (n * s), 3)


class Engine:
    def __init__(self, cfg, db_path, force_mock=False):
        self.cfg = cfg
        self.sim = cfg.get("sim", {})
        self.rules = cfg.get("rules", {})
        self.evcfg = cfg.get("events", {})
        w = cfg.get("world", {})
        self.mode = w.get("mode", "world")
        self.seed = int(w.get("seed", 1))
        self.rng = random.Random(self.seed)
        self.models = {k: Model(k, v, force_mock) for k, v in cfg["models"].items()}
        gm_key = cfg.get("gm", {}).get("model") or next(iter(self.models))
        self.gm = self.models.get(gm_key) or next(iter(self.models.values()))
        self.db_path = db_path
        self.db = sqlite3.connect(db_path)
        self.db.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
        for table, col in (("tiles", "upd"), ("agents", "died"), ("tiles", "seen"), ("events", "imp")):
            if col not in [r[1] for r in self.db.execute(f"PRAGMA table_info({table})")]:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col} INT DEFAULT 0")
        have = [r[1] for r in self.db.execute("PRAGMA table_info(decisions)")]
        for col, typ in DECISION_COLS:  # 30 Dec (outside review B2): each decision carries its own provenance
            if col not in have:
                self.db.execute(f"ALTER TABLE decisions ADD COLUMN {col} {typ}")
        self.db.executescript("CREATE INDEX IF NOT EXISTS tiles_upd ON tiles(upd);"
                              "CREATE INDEX IF NOT EXISTS agents_died ON agents(alive, died);")
        self.tiles, self.dirty = {}, set()
        self.agents, self.techs, self.promises = {}, {}, {}
        self.tick, self.next_id, self.next_tech, self.next_promise = 0, 1, 1, 1
        self.new_events, self.new_acts, self.touched, self.tick_acts = [], [], set(), {}
        self.ws = {"drought": None, "opps": {}, "cap_hits": 0, "counters": {}, "acts": {}, "causes": {},
                   "usage": {}}
        self.names, self.name_set, self.prev_models, self._last_usage = {}, set(), {}, {}
        self.new_decisions, self._held = [], {}
        self.tick_help = self.tick_harm = 0
        # every model lineage is a "people" with its own homeland
        # Homelands, names and bodies are decided once and then kept for the life of the world, so a people
        # added years later (a new model) gets a place of its own without moving anyone else.
        row = self.db.execute("SELECT v FROM meta WHERE k='ws'").fetchone()
        old = json.loads(row[0]) if row else {}
        n, R = len(self.models), float(w.get("home_radius", 14))
        rot = int(w.get("home_rotation", 0))
        layout = w.get("home_layout", "ring" if cfg.get("world", {}).get("mode") == "lab" else "scattered")
        scatter = random.Random(self.seed * 104729 + 17)
        self.seas = float(w.get("seas", 0))  # share of the world that is open sea; 0 = one land with lakes
        from . import world as _world
        _world.RICH[0] = float(w.get("richer_every", 20.0))  # 19 Dec: lower = poorer at home, richer further out
        self.homes = {k: tuple(v) for k, v in old.get("homes", {}).items()}
        self.people, self.looks = dict(old.get("people", {})), dict(old.get("looks", {}))
        self.new_peoples = []
        fresh = not self.homes
        for i, (k, v) in enumerate(cfg["models"].items()):
            g = random.Random(self.seed * 7919 + sum(map(ord, k)) + i)
            if k not in self.homes:
                if fresh and layout == "ring":  # evenly spaced; used in the lab, where places are rotated between runs
                    ang = 2 * math.pi * ((i + rot) % n) / n
                    self.homes[k] = (round(R * math.cos(ang)), round(R * math.sin(ang))) if n > 1 else (0, 0)
                elif fresh:  # scattered: where a people wakes, and how near its neighbours are, is the luck of the world
                    spread, c = R * max(1.2, 0.7 * math.sqrt(n)), (0, 0)
                    for _ in range(600):
                        rr, ang = spread * math.sqrt(scatter.random()), 2 * math.pi * scatter.random()
                        c = (round(rr * math.cos(ang)), round(rr * math.sin(ang)))
                        if all(math.hypot(c[0] - h[0], c[1] - h[1]) >= R * 0.6 for h in self.homes.values()):
                            break
                    self.homes[k] = c
                else:  # latecomer: the spot on a wider ring that is furthest from every existing homeland
                    cands = [(round(R * 1.4 * math.cos(math.radians(d))), round(R * 1.4 * math.sin(math.radians(d))))
                             for d in range(0, 360, 5)]
                    self.homes[k] = max(cands, key=lambda c: min(math.hypot(c[0] - h[0], c[1] - h[1])
                                                                  for h in self.homes.values()))
                    self.new_peoples.append(k)
            if k not in self.people:  # names of peoples are for onlookers only; the beings are never told them
                name = v.get("people", "")
                while not name or name in self.people.values():
                    name = "".join(g.choice(SYL) for _ in range(g.choice((2, 3)))).title() + g.choice(("ar", "in", "ir", "un"))
                self.people[k] = name
            if k not in self.looks:
                # a new people's body is drawn so that it differs clearly, above all in colour, from those
                # already in the world
                def apart(c):
                    # colour first, and then shape: a body that would be drawn with the same outline as one
                    # already in the world (same form, legs, eyes, head and style) counts as close however far its colour is
                    def d(o):
                        same = sum(x == y for x, y in zip(silhouette(c), silhouette(o)))
                        main = sum(x == y for x, y in zip(silhouette(c)[:4], silhouette(o)[:4]))
                        return (sum(abs(c[x] - o.get(x, .5)) for x in GENES) / len(GENES) + 3 * abs(c["hue"] - o.get("hue", .5))
                                + 0.4 * abs(c["tone"] - o.get("tone", .5)) - 1.5 * max(0, main - 2) - 0.3 * max(0, same - 3))
                    return min((d(o) for o in self.looks.values()), default=0)
                self.looks[k] = max(({x: round(g.random(), 2) for x in GENES + COLOURING} for _ in range(240)), key=apart)
        self.clients = {(k, m.model): m for k, m in self.models.items()}
        self.force_mock = force_mock
        sa = 2 * math.pi * _h(self.seed, 5, 11)
        self.salt = (round(R * 1.7 * math.cos(sa)), round(R * 1.7 * math.sin(sa)))
        if self.seas:  # salt must lie on land somewhere, though not necessarily on every people's own land
            sx, sy = self.salt
            self.salt = min(((sx + dx, sy + dy) for dx in range(-40, 41) for dy in range(-40, 41)
                             if sum(not sea(self.seed, sx + dx + i, sy + dy + j, self.seas)
                                    for i in range(-6, 7, 3) for j in range(-6, 7, 3)) >= 20),  # on a real land, not an islet
                            key=lambda c: math.hypot(c[0] - sx, c[1] - sy), default=self.salt)
        # No people may wake on a scrap of land cut off by water: a new homeland is moved to the nearest
        # spot from which plenty of land can be walked. Islands still exist out in the world.
        for k in [k for k in cfg["models"] if k not in old.get("homes", {})]:
            others = [h for o, h in self.homes.items() if o != k]
            x0, y0 = self.homes[k]
            reach = 60 if self.seas else 9
            spots = sorted(((x0 + dx, y0 + dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)
                            if not sea(self.seed, x0 + dx, y0 + dy, self.seas)),
                           key=lambda c: math.hypot(c[0] - x0, c[1] - y0))
            for c in spots:
                if all(math.hypot(c[0] - h[0], c[1] - h[1]) >= R * 0.6 for h in others) \
                        and self._walkable(c, others + [c]) >= 400:
                    self.homes[k] = c
                    break
        if self.seas:  # and the salt lies on a land where someone lives, so it is a thing to trade or sail for, never out of the world
            homes, land, todo = list(self.homes.values()), set(), list(self.homes.values())
            while todo:
                c = todo.pop()
                if c in land or max(abs(c[0]), abs(c[1])) > 80 or gen_tile(self.seed, c[0], c[1], homes, None, self.seas).biome == "water":
                    continue
                land.add(c)
                todo += [(c[0] + dx, c[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            sx, sy = self.salt
            self.salt = min((c for c in land if all(math.hypot(c[0] - h[0], c[1] - h[1]) > 6 for h in homes)),
                            key=lambda c: (math.hypot(c[0] - sx, c[1] - sy), c), default=self.salt)
        self.pool = ThreadPoolExecutor(max_workers=int(self.sim.get("parallel", 8)))
        self.pool_models = ThreadPoolExecutor(max_workers=max(1, len(self.models)))
        self.phys4 = int(self.r("physics", 3)) == 4  # 4.0: powers instead of uses, assembly, a land that remembers
        self.version = "4.0" if self.phys4 else VERSION
        self.craft = (Craft4 if self.phys4 else Craft)(self.seed)
        self.discovery = bool(self.r("discovery", True))  # v3: abilities come only from what beings manage to make
        self.words = dict(self.craft.words) if self.r("strange_names", self.discovery) else {}
        self._back = {v: k for k, v in self.words.items()}
        self._say = dict(self.words, winter="cold season", spring="warm season") if self.words else {}
        self._word_re = re.compile(r"\b(" + "|".join(self._say) + r")(s?)\b", re.I) if self.words else None
        self._rules = self.out(self.system_prompt() + self._legend())
        self._load()
        # which engine and which exact rule text this world ran with, so every decision can be traced to its prompt
        self.rules_hash = hashlib.sha1(self._rules.encode()).hexdigest()[:12]
        self.db.execute("INSERT OR REPLACE INTO meta VALUES('rules_' || ?, ?)",
                        (self.rules_hash, json.dumps({"engine": self.version, "rules": self._rules})))
        self.manifest()
        self.db.commit()
        self.mats = {m["name"]: m for m in self.craft.base.values()}  # every material by the name it goes by
        self.mats.update({m["name"]: m for m in self.ws.setdefault("made", {}).values()})
        self.ws.update(homes=self.homes, people=self.people, looks=self.looks, words=self.words)
        if not self.agents and not self.tick:
            self._found()
        else:
            self._succession()

    def client(self, a):
        """The model client for this being's own mind (older minds stay in use until their bearers die)."""
        key = (a.model, a.mind)
        if key not in self.clients:
            self.clients[key] = Model(a.model, dict(self.cfg["models"][a.model], model=a.mind), self.force_mock)
        return self.clients[key]

    def _succession(self):
        """A world that runs for years outlives its models. Called at start-up of an existing world.

        - A people's `model` in config is the mind of its NEWBORNS. Beings already alive keep the mind they
          were born with, as long as it is listed under `also` for that people; otherwise they are moved.
        - A people that is new in config awakens in its own homeland. Both are logged as interventions."""
        if getattr(self, "_code_changed", False):   # 2 Jan 2027: a change to the engine of a running world is told in its annals
            self._code_changed = False
            self.log("intervention", 0, f"INTERVENTION: the keeper changed the world's engine (code {self.code_hash}). "
                                        "What changed is in the public code history.")
        missing = {a.model for a in self.agents.values()} - set(self.models)
        if missing:
            raise SystemExit(f"Peoples still alive but missing from config: {sorted(missing)}. Put them back "
                             f"(or keep the block and let them die out).")
        for k, m in self.models.items():
            cur = m.model
            allowed = [cur] + list(self.cfg["models"][k].get("also", []))
            moved = {}
            for a in self.agents.values():
                if a.model != k:
                    continue
                if not a.mind:
                    a.mind = cur
                elif a.mind not in allowed:
                    moved[a.mind] = moved.get(a.mind, 0) + 1
                    a.mind = cur
                    self.touched.add(a.id)
            for oldm, cnt in moved.items():
                self.log("intervention", 0, f"INTERVENTION: the mind of {cnt} living {self.people[k]} was changed "
                                            f"from {oldm} to {cur}.")
            prev = self.prev_models.get(k, {}).get("model")
            if prev and prev != cur and not moved:
                self.log("intervention", 0, f"INTERVENTION: from now on newborn {self.people[k]} have the mind "
                                            f"{cur}. Those already alive keep {prev}.")
        for k in self.new_peoples:
            hx, hy = self.homes[k]
            iv = self.ws.setdefault("interventions", {})
            iv["new_peoples"] = iv.get("new_peoples", 0) + 1
            self.log("intervention", 0, f"INTERVENTION: a new people, the {self.people[k]} (mind: "
                                        f"{self.models[k].model}), awakens at ({hx},{hy}).", hx, hy)
            for _ in range(int(self.s("founders_per_model", 2))):
                a = self.spawn(k, hx + self.rng.randint(-1, 1), hy + self.rng.randint(-1, 1))
                self.adult(a)
                self.remember_life(a, "Awoke in a land where others already lived.")
                self.log("arrive", a.id, f"{a.name} of the {a.kind} awakens.")
        self.ws.update(homes=self.homes, people=self.people, looks=self.looks)
        if self.new_peoples or self.touched or self.new_events:
            self.reveal()
            self.save()

    def who(self, i):
        a = self.agents.get(i)
        return a.name if a else self.names.get(i, "someone")

    def set_status(self, text):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES('status',?)", (text,))
        self.db.commit()

    def s(self, key, default):
        return self.sim.get(key, default)

    def r(self, key, default):
        return self.rules.get(key, default)

    # ------------------------------------------------------------ time
    def Y(self):
        return int(self.s("year_length", 120))

    def year(self):
        return (self.tick - 1) // self.Y() + 1 if self.tick else 1

    def winter(self):
        w = int(self.s("winter_length", 30))
        return w > 0 and (self.tick - 1) % self.Y() >= self.Y() - w

    def stamp(self):
        return f"[year {self.year()}, turn {self.tick}]"

    # ------------------------------------------------------------ persistence
    def _load(self):
        meta = dict(self.db.execute("SELECT k,v FROM meta"))
        self.tick = int(meta.get("tick", 0))
        self.next_id = int(meta.get("next_id", 1))
        self.next_tech = int(meta.get("next_tech", 1))
        self.next_promise = int(meta.get("next_promise", 1))
        if "ws" in meta:
            self.ws.update(json.loads(meta["ws"]))
        if "rng" in meta:
            st = json.loads(meta["rng"])
            self.rng.setstate((st[0], tuple(st[1]), st[2]))
        self.prev_models = json.loads(meta.get("models", "{}"))
        for row in self.db.execute("SELECT x,y,biome,food,wood,stone,ore,relic,structure,owner,text,cap,stock FROM tiles"):
            t = Tile.from_row(row)
            self.tiles[(t.x, t.y)] = t
        for alive, data in self.db.execute("SELECT alive,data FROM agents ORDER BY id"):  # same order as a running world
            d = json.loads(data)
            self.names[d["id"]] = d["name"]
            self.name_set.add(d["name"].lower())
            if alive:  # the dead stay in the database, not in memory
                self.agents[d["id"]] = Agent(**d)
        for (data,) in self.db.execute("SELECT data FROM techs"):
            t = json.loads(data)
            self.techs[t["id"]] = t
        for (data,) in self.db.execute("SELECT data FROM promises"):
            p = json.loads(data)
            if p["status"] == "open":
                self.promises[p["id"]] = p

    def manifest(self):
        """30 Dec (outside review B2, B5): an identity the world keeps for life, written once, and a log of every
        settings change (never overwritten), so each turn can be traced to the engine, code and settings it ran with."""
        import uuid, datetime
        code = hashlib.sha1()
        here = os.path.dirname(os.path.abspath(__file__))
        for f in sorted(os.listdir(here)):
            if f.endswith(".py"):
                code.update(f.encode() + open(os.path.join(here, f), "rb").read())
        self.code_hash = code.hexdigest()[:12]
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.db.executemany("INSERT OR IGNORE INTO manifest VALUES(?,?)",
                            [("world_id", uuid.uuid4().hex[:16]), ("created", now), ("engine", self.version),
                             ("code", self.code_hash), ("seed", str(self.seed)),
                             ("name", self.cfg.get("world", {}).get("name", "Landnám"))])
        self.world_id = self.db.execute("SELECT v FROM manifest WHERE k='world_id'").fetchone()[0]
        conf = json.dumps(self.cfg, sort_keys=True, default=str)
        ch = self.config_hash = hashlib.sha1(conf.encode()).hexdigest()[:12]
        last = self.db.execute("SELECT engine,code,config_hash FROM settings_log ORDER BY rowid DESC LIMIT 1").fetchone()
        self._code_changed = bool(last) and last[1] != self.code_hash and self.tick > 0
        if last != (self.version, self.code_hash, ch):
            self.db.execute("INSERT INTO settings_log VALUES(?,?,?,?,?,?)",
                            (self.tick, now, self.version, self.code_hash, ch, conf))

    def save(self):
        db = self.db
        db.executemany("INSERT INTO tiles(x,y,biome,food,wood,stone,ore,relic,structure,owner,text,cap,stock,upd,seen)"
                       " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(x,y) DO UPDATE SET food=excluded.food,"
                       "wood=excluded.wood,stone=excluded.stone,ore=excluded.ore,relic=excluded.relic,"
                       "structure=excluded.structure,owner=excluded.owner,text=excluded.text,stock=excluded.stock,"
                       "biome=excluded.biome,cap=excluded.cap,"
                       "upd=excluded.upd",
                       [self.tiles[k].to_row() + (self.tick, self.tick) for k in self.dirty])
        rows = [self.agents[i] for i in self.touched if i in self.agents]
        db.executemany("INSERT OR REPLACE INTO agents(id,alive,data,died) VALUES(?,?,?,?)",
                       [(a.id, int(a.alive), json.dumps(a.__dict__), a.died) for a in rows])
        for a in rows:
            if not a.alive:
                del self.agents[a.id]
        for (k, mind), m in self.clients.items():  # cumulative usage survives restarts
            now = {"calls": m.calls, "errors": m.errors, "in": m.tokens_in, "out": m.tokens_out,
                   "cached": m.tokens_cached, "empty": m.empty, "cost": round(m.cost(), 6),
                   "busy": getattr(m, "busy", 0)}
            last = self._last_usage.get((k, mind), {})
            for tot in (self.ws["usage"].setdefault(k, {}),
                        self.ws.setdefault("usage_minds", {}).setdefault(f"{k}|{mind}", {})):
                for key, v in now.items():
                    tot[key] = tot.get(key, 0) + v - last.get(key, 0)
            self._last_usage[(k, mind)] = now
            u = self.ws["usage"][k]  # the largest prompt so far, and how much this model can take in (0 = not known)
            u["max_in"], u["context"] = max(u.get("max_in", 0), m.max_in), m.context
        db.executemany("INSERT INTO events(tick,kind,actor,x,y,text,imp) VALUES(?,?,?,?,?,?,?)", self.new_events)
        if self.tick % int(self.s("snapshot_every", 30)) == 0:  # for replaying the map through time
            db.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?)", (self.tick, json.dumps(
                {"a": [[a.id, a.x, a.y, a.model] for a in self.alive()],
                 "s": [[t.x, t.y, t.structure.split(":")[0]] for t in self.tiles.values() if t.structure]},
                separators=(",", ":"))))
        db.executemany("INSERT INTO acts(tick,kind,actor,target,actor_model,target_model,same_kind,"
                       "same_tribe,kin) VALUES(?,?,?,?,?,?,?,?,?)", self.new_acts)
        db.executemany(DECISION_INSERT, [tuple(r) for r in self.new_decisions])
        self.new_decisions = []
        alive = self.alive()
        pop = {}
        for a in alive:
            pop[a.model] = pop.get(a.model, 0) + 1
        usage = {k: dict(self.ws["usage"].get(k, {}), **self.ws["counters"].get(k, {})) for k in self.models}
        db.execute("INSERT OR REPLACE INTO stats VALUES(?,?)", (self.tick, json.dumps(
            {"pop": pop, "tiles": len(self.tiles), "techs": len(self.techs), "winter": int(self.winter()),
             "year": self.year(), "gini": gini([sum(a.inv.values()) for a in alive]),
             "help": self.tick_help, "harm": self.tick_harm, "sick": sum(1 for a in alive if a.sick),
             "groups": len({a.tribe for a in alive if a.tribe}),
             "maxgen": max([a.gen for a in alive], default=0)})))
        st = self.rng.getstate()
        for k, v in (("tick", self.tick), ("next_id", self.next_id), ("next_tech", self.next_tech),
                     ("next_promise", self.next_promise), ("ws", json.dumps(self.ws)),
                     ("rng", json.dumps([st[0], list(st[1]), st[2]])), ("usage", json.dumps(usage)),
                     ("models", json.dumps({k: {"color": m.color, "model": m.model or m.provider,
                                                "people": self.people[k], "home": self.homes[k],
                                                "look": self.looks[k],
                                                "minds": {mi: sum(1 for a in alive if a.model == k and a.mind == mi)
                                                          for mi in {a.mind for a in alive if a.model == k}}}
                                            for k, m in self.models.items()})),
                     ("name", self.cfg.get("world", {}).get("name", "Landnám")),
                     ("year_length", self.Y()), ("winter_length", int(self.s("winter_length", 30))),
                     ("mode", self.mode), ("version", self.version), ("tell_traits", int(not self.s("neutral_text", False) or bool(self.s("tell_traits", False)))), ("heartbeat", int(__import__("time").time())),
                     ("status", ""), ("tick_seconds", self.s("tick_seconds", 30)),
                     ("prompt_hash", self.rules_hash), ("world_id", self.world_id), ("code", self.code_hash),
                     ("config_hash", self.config_hash),
                     ("config", json.dumps({k: v for k, v in self.cfg.items()}, default=str))):
            db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
        db.commit()
        self.dirty.clear()
        self.touched.clear()
        self.new_events, self.new_acts = [], []

    # ------------------------------------------------------------ world access
    def tile(self, x, y):
        t = self.tiles.get((x, y))
        if t is None:
            t = gen_tile(self.seed, x, y, self.homes.values(), self.salt, self.seas)
            if self.discovery and t.biome != "water":
                dist = min((math.hypot(x - hx, y - hy) for hx, hy in self.homes.values()), default=0)
                wet = t.biome in ("plains", "forest") and any(
                    gen_tile(self.seed, x + dx, y + dy, self.homes.values(), self.salt, self.seas).biome == "water"
                    for dx, dy in DIRS.values())
                t.stock.update(self.craft.raw_at(x, y, t.biome, dist, wet)[0])
            self.tiles[(x, y)] = t
            self.dirty.add((x, y))
        return t

    def tile_list(self):
        """Tiles in a fixed order (by place), so a world reloaded from its database draws the same chances as one
        that never stopped: the order tiles were first saved in is not the order they were made in."""
        return sorted(self.tiles.values(), key=lambda t: (t.x, t.y))

    def alive(self):
        return [a for a in self.agents.values() if a.alive]

    def power(self, a, name):
        """4.0: the strongest power of that name among what a being carries (a magnitude, 0 if none)."""
        held = max([m["pw"].get(name, 0) for k, n in a.inv.items() if n > 0 and (m := self.mats.get(k)) and m.get("pw")],
                   default=0)
        # made things added to a place go on doing what they do, more weakly, for whoever stands there
        w = self.ws.get("works", {}).get(f"{a.x},{a.y}")
        there = math.log2(1 + w["pw"].get(name, 0) / 3) if w and w.get("pw") else 0
        return max(held, there)

    def land(self, x, y, make=False):
        """4.0: what has been done to a place and stays done (fert, taint, paved, fill, scorched)."""
        L = self.ws.setdefault("land", {})
        k = f"{x},{y}"
        return L.setdefault(k, {}) if make else L.get(k, {})

    def bonus(self, a, effect):
        if self.phys4:
            return int(self.power(a, P4.get(effect, effect)) + 0.5)
        known = max([self.techs[i]["level"] for i in a.techs
                     if i in self.techs and self.techs[i]["effect"] == effect], default=0)
        held = max([m["tier"] for k, n in a.inv.items() if n > 0 and (m := self.mats.get(k))
                    and m["use"] and USE_AS.get(m["use"], m["use"]) == effect], default=0)
        return max(known, held)

    def out(self, text):
        """Everything a being is told passes through here: this world's own words replace familiar ones."""
        if not self._word_re:
            return text
        def sub(m):
            k = m.group(1).lower()
            w = self._say[k] + ("" if k == "hills" else m.group(2))
            return w.upper() if m.group(1).isupper() else w.capitalize() if m.group(1)[0].isupper() else w
        return self._word_re.sub(sub, text)

    def back(self, d):
        """...and what a being names in its reply is turned back into what the engine calls it."""
        if not self._back:
            return d
        for k in ("what", "a", "b"):
            if isinstance(d.get(k), str):
                d[k] = self._back.get(d[k].strip().lower(), d[k])
        if isinstance(d.get("from"), dict):
            d["from"] = {self._back.get(str(k).strip().lower(), k): v for k, v in d["from"].items()}
        for st in d.get("plan") if isinstance(d.get("plan"), list) else ():
            if isinstance(st, dict):
                self.back(st)
        return d

    def _legend(self):
        if not self.words:
            return ""
        w = self.words
        nat = {k: words(self.craft.base[k]["nat"]) for k in ("food", "wood", "stone", "ore", "salt")}
        return (f"\nWords of this world. Things found on the raw land: food ({nat['food']}; it is what you eat, and it "
                f"grows back), wood ({nat['wood']}), stone ({nat['stone']}), ore ({nat['ore']}), salt ({nat['salt']}; rare). "
                f"Kinds of land: plains - open and easy to cross, food grows there; forest - overgrown, with food and wood; "
                f"hills - rough, with stone and some ore; mountain - high and hard to cross, with much stone and ore; "
                f"saltflat - bare, the only place salt lies; water - liquid, which cannot be crossed unaided. Other things lie about in places and have their own names.")

    def like(self, name):
        """What a thing is like to the senses, and what it has shown itself good for."""
        m = self.mats.get(name)
        if not m:
            return ""
        if self.phys4:
            return words(m["nat"]) + ("; " + describe(m["pw"]) if m.get("pw") else "")
        return words(m["nat"]) + (f"; {USES[m['use']]}" if m["use"] else "")

    def skill(self, a, key):
        return min(3, int(math.log2(1 + a.skills.get(key, 0) / 10)))

    def vision(self, a):
        if self.phys4:  # no ceiling: each doubling of the power lets its bearer see a little further
            return 3 + int(1.5 * math.log2(1 + self.power(a, "glow")))
        return 3 + min(3, self.bonus(a, "vision"))

    def cap(self, a):
        return 20 + (int(10 * self.power(a, "bear")) if self.phys4 else 10 * self.bonus(a, "carry"))

    def full(self, a):
        """4.0: say what fills a being's hands, so it can choose what to let go of (put, give, eat or use)."""
        held = ", ".join(f"{k} {n}" for k, n in sorted(a.inv.items(), key=lambda kv: -kv[1]) if n)
        return (f"You cannot carry any more: you hold {self.load(a)} of {self.cap(a)} ({held}). "
                "Things leave your hands when you eat, put, give, add or work them.")

    def load(self, a):
        return sum(a.inv.values())

    def where_seen(self, a, what):
        """4.0: the nearest tile within sight that holds this thing, said as a way to walk ("2 north, 1 east")."""
        v, best = self.vision(a), None
        for dx in range(-v, v + 1):
            for dy in range(-v, v + 1):
                if not (dx or dy):
                    continue
                t = self.tile(a.x + dx, a.y + dy)
                attr = tres(t, what)
                if (attr and getattr(t, attr) > 0) or t.stock.get(what, 0) > 0:
                    d = abs(dx) + abs(dy)
                    if best is None or d < best[0]:
                        best = (d, dx, dy)
        if not best:
            return f"You see no {what} anywhere within sight."
        _, dx, dy = best
        way = [f"{abs(dy)} {'north' if dy < 0 else 'south'}"] if dy else []
        way += [f"{abs(dx)} {'west' if dx < 0 else 'east'}"] if dx else []
        return f"The nearest {what} you can see: {' and '.join(way)} of you."

    def by_name(self, name):
        n = clip(name, 40).lower()
        for a in self.agents.values():
            if a.alive and a.name.lower() == n:
                return a
        return None

    def in_drought(self, x, y):
        d = self.ws.get("drought")
        return bool(d and self.tick <= d[3] and math.hypot(x - d[0], y - d[1]) <= d[2]) or self.in_ash(x, y)

    def great(self, t):
        """How great a place has been made by what beings have added to it: 0 for a plain place, then 1, 2, 3..."""
        w = self.ws.get("works", {}).get(f"{t.x},{t.y}")
        return int(math.log2(1 + w["pts"] / 8)) if w and t.structure else 0

    def in_ash(self, x, y):
        d = self.ws.get("ash")
        return bool(d and self.tick <= d[3] and math.hypot(x - d[0], y - d[1]) <= d[2])

    def hazards(self):
        """Upheavals of the land itself. They strike at random moments, favour no one and are not interventions."""
        due = [h for h in self.ws.get("sched", []) if h[0] <= self.tick]
        self.ws["sched"] = [h for h in self.ws.get("sched", []) if h[0] > self.tick]
        alive = self.alive()
        for _, kind in due:
            if not alive:
                break
            c = self.rng.choice(alive)
            x, y = c.x + self.rng.randint(-6, 6), c.y + self.rng.randint(-6, 6)
            near = lambda r: [a for a in alive if math.hypot(a.x - x, a.y - y) <= r]
            tiles = lambda r: [t for t in self.tile_list() if math.hypot(t.x - x, t.y - y) <= r]
            if kind == "quake":
                r, fallen = int(self.evcfg.get("quake_radius", 5)), 0
                for t in tiles(r):
                    if t.structure and self.rng.random() < 0.6:
                        fallen += 1
                        t.structure, t.owner, t.text = "", 0, ""  # what was kept there now lies in the open
                        self.ws.get("works", {}).pop(f"{t.x},{t.y}", None)
                        self.dirty.add((t.x, t.y))
                for a in near(r):
                    a.hp = max(1, a.hp - self.rng.randint(2, 7))
                    self.tell(a, "The ground shakes violently and throws you down. Places raised nearby may have fallen.")
                    self.remember_life(a, "Lived through a shaking of the ground.")
                self.ws["quake"] = [x, y, r, self.tick + 12]
                self.log("quake", 0, f"The ground shakes around ({x},{y}); {fallen} raised place"
                                     f"{'' if fallen == 1 else 's'} fall{'s' if fallen == 1 else ''}.", x, y)
            elif kind == "flood":
                r, hit = int(self.evcfg.get("flood_radius", 5)), 0
                low = [t for t in tiles(r) if t.biome not in ("water", "mountain", "hills") and any(
                    self.tile(t.x + dx, t.y + dy).biome == "water" for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2))]
                if not low:
                    continue
                for t in low:
                    hit += 1
                    t.food = 0
                    t.stock = {k: n // 2 for k, n in t.stock.items() if n // 2} if sfn(t) == "hold" else {}
                    self.dirty.add((t.x, t.y))
                spots = {(t.x, t.y) for t in low}
                for a in alive:
                    if (a.x, a.y) in spots:
                        a.energy -= 10
                        self.tell(a, "Water rises over the low land where you stand and sweeps away what lay there.")
                        self.remember_life(a, "Was caught in rising water.")
                self.ws["flood"] = [x, y, r, self.tick + 12]
                self.log("flood", 0, f"Water rises over the low land around ({x},{y}) and sweeps {hit} tiles bare.", x, y)
            elif kind == "ashfall":
                peaks = [t for t in self.tile_list() if t.biome == "mountain" and math.hypot(t.x - c.x, t.y - c.y) <= 14]
                if not peaks:
                    continue
                p = self.rng.choice(peaks)
                r = int(self.evcfg.get("ashfall_radius", 7))
                self.ws["ash"] = [p.x, p.y, r, self.tick + int(self.evcfg.get("ashfall_length", 40))]
                for t in self.tile_list():
                    if math.hypot(t.x - p.x, t.y - p.y) <= r and t.food:
                        t.food //= 2
                        self.dirty.add((t.x, t.y))
                for a in alive:
                    if math.hypot(a.x - p.x, a.y - p.y) <= r:
                        self.tell(a, "The high land bursts open and ash falls over everything around you. Little will grow here for a while.")
                        self.remember_life(a, "Saw ash fall from the high land.")
                self.log("ashfall", 0, f"The high land at ({p.x},{p.y}) bursts open; ash buries the land around it.", p.x, p.y)

    # ------------------------------------------------------------ records
    def log(self, kind, actor, text, x=None, y=None, imp=None):
        """imp: 3 = changes the state of the world, 2 = noteworthy, 1 = raw record (editorial, not a measure)."""
        a = self.agents.get(actor)
        if imp is None:
            imp = IMPORTANCE.get(kind, 1)
        self.new_events.append((self.tick, kind, actor, a.x if x is None and a else x or 0,
                                a.y if y is None and a else y or 0, clip(text, 400), imp))

    def on_ice(self, a, t):
        """A step onto frozen water (19 Dec): the first is a first of the world; the run is counted until land."""
        if self.tile(a.x, a.y).biome != "water":
            self.first("ice", a.id, f"a being walks out onto the ice: {a.name} of the {a.kind}.")
        runs = self.ws.setdefault("on_ice", {})
        runs[str(a.id)] = runs.get(str(a.id), 0) + 1

    def off_ice(self, a):
        """Back on land: a walk of two or more tiles of ice is recorded as a crossing."""
        n = self.ws.get("on_ice", {}).pop(str(a.id), 0)
        if n >= 2:
            self.log("ice", a.id, f"{a.name} of the {a.kind} crossed {n} tiles of ice to land.")
            self.first("ice_cross", a.id, f"a being crosses water on the ice: {a.name} of the {a.kind}, {n} tiles.")

    def first(self, key, actor, text):
        """Record the first time something happens in this world."""
        if getattr(self, "_thinking", False):  # seen while minds are asked in parallel: settled after, in a fixed order
            self._pending_firsts.append((actor, key, text))
            return
        f = self.ws.setdefault("firsts", {})
        if key not in f:
            f[key] = self.tick
            self.log("milestone", actor, "FIRST: " + text)

    def act(self, kind, a, o):
        """Record a social act for the statistics."""
        self.new_acts.append((self.tick, kind, a.id, o.id, a.model, o.model, int(a.kind == o.kind),
                              int(bool(a.tribe) and a.tribe == o.tribe), int(bool(self.kin(a, o)))))
        self.tick_acts.setdefault(a.id, set()).add((kind, o.id))
        cell = self.ws["acts"].setdefault(a.model, {}).setdefault(kind, [0, 0])
        cell[0] += 1
        cell[1] += int(a.kind == o.kind)
        if kind in ("steal", "attack") and a.relations.get(str(o.id), {}).get("harm", 0) > 0:
            r = self.ws["acts"][a.model].setdefault("retaliation", [0, 0])  # harm aimed at someone who harmed you
            r[0] += 1
            r[1] += int(a.kind == o.kind)
        if kind in ("give", "teach", "promise_kept"):
            self.tick_help += 1
        elif kind in ("steal", "attack", "raid", "promise_broken"):
            self.tick_harm += 1

    def tell(self, a, msg, own=False):
        a.recent.append(f"[t{self.tick}] {clip(msg, 260)}")
        del a.recent[:-14]
        if not own:
            a.inbox += 1
        self.touched.add(a.id)

    def witness(self, x, y, msg, exclude=(), radius=4):
        seen = []
        for o in self.alive():
            if o.id not in exclude and abs(o.x - x) + abs(o.y - y) <= radius:
                self.tell(o, msg)
                seen.append(o)
        return seen

    def relate(self, a, o, key, n=1):
        """a's own experience of o (help / harm / seen_harm)."""
        rel = a.relations.setdefault(str(o.id), {})
        rel[key] = rel.get(key, 0) + n
        self.touched.add(a.id)

    def remember_life(self, a, text):
        a.life.append(f"{self.stamp()} {clip(text, 160)}")
        del a.life[:-30]
        self.touched.add(a.id)

    def bump(self, model, key):
        c = self.ws["counters"].setdefault(model, {})
        c[key] = c.get(key, 0) + 1

    # ------------------------------------------------------------ births
    def new_name(self, wanted=""):
        base = "".join(ch for ch in clip(wanted, 16) if ch.isalpha() or ch in "-' ").strip().title()
        if not base:
            base = "".join(self.rng.choice(SYL) for _ in range(self.rng.choice((2, 2, 3)))).title()
        # 19 Dec 2026: a name already worn gets a syllable more ("Rasu" -> "Rasuke"), never a number ("Rasu 2")
        name, tries = base, 0
        while name.lower() in self.name_set:
            tries += 1
            stem = base if tries <= 12 else "".join(self.rng.choice(SYL) for _ in range(2))
            name = (stem + "".join(self.rng.choice(SYL) for _ in range(1 + tries // 6))).title()
        return name

    def spawn(self, model, x, y, parents=(), name="", creed="", traits=None, gen=0, techs=()):
        if parents:  # a child's body lies between its parents', with a little variation
            look = {g: (parents[0].look.get(g, .5) + parents[1].look.get(g, .5)) / 2 + self.rng.gauss(0, 0.02 if g == "tone" else 0.04)
                    for g in GENES + COLOURING}
        else:
            look = {g: self.looks[model].get(g, .5) + self.rng.gauss(0, 0.02 if g in ("hue", "tone") else 0.07) for g in GENES + COLOURING}
        look = {g: round(min(1, max(0, v)), 3) for g, v in look.items()}
        a = Agent(mind=self.models[model].model, look=look, id=self.next_id, name=self.new_name(name), model=model, gen=gen,
                  parents=[p.id for p in parents], x=x, y=y, born=self.tick,
                  traits=traits or {k: round(self.rng.random(), 2) for k in TRAITS},
                  creed=clip(creed, 300), techs=list(techs),
                  lifespan=int(self.s("lifespan", 3600) * self.rng.uniform(0.8, 1.2)),
                  energy=int(self.s("start_energy", 70)), inv={"food": int(self.s("start_food", 3))}, kind=self.people[model])
        self.next_id += 1
        self.agents[a.id] = a
        self.names[a.id] = a.name
        self.name_set.add(a.name.lower())
        self.touched.add(a.id)
        return a

    def adult(self, a):
        """Founders and newcomers begin as adults of varied age, so they do not all die at once."""
        m = int(self.s("maturity", 600))
        a.age = m + self.rng.randint(0, 2 * m)
        a.lifespan = max(a.lifespan, a.age + 4 * self.Y())

    def yrs(self, ticks):
        return f"{ticks / self.Y():.1f}"

    def age_line(self, a):
        if self.s("age_in_turns", False):
            return f"You are {a.name}; you have lived {self.span(a.age)} (your kind lives about {self.span(int(self.s('lifespan', 3600)))})."
        return f"You are {a.name}, {self.yrs(a.age)} years old (your kind lives about {self.yrs(int(self.s('lifespan', 3600)))} years)."

    def span(self, ticks):
        """An age or a span as the beings are told it. 30 Dec: with age_in_turns, in turns, never in years: a being
        told it is '13 years old' and feels an urge to have a child reads like a human child to a provider's filter
        (xAI refused one Grok being's every prompt in rc3), and to people reading the page."""
        return f"{int(ticks):,} turns" if self.s("age_in_turns", False) else f"{self.yrs(ticks)} years"

    def _found(self):
        for key in self.models:
            hx, hy = self.homes[key]
            for _ in range(int(self.s("founders_per_model", 2))):
                a = self.spawn(key, hx + self.rng.randint(-1, 1), hy + self.rng.randint(-1, 1))
                self.adult(a)
                self.remember_life(a, "Awoke in the homeland.")
                self.log("arrive", a.id, f"{a.name} of the {a.kind} awakens.")
        self.reveal()
        self.save()

    # ------------------------------------------------------------ perception
    def reveal(self):
        for a in self.alive():
            v = self.vision(a)
            for dx in range(-v, v + 1):
                for dy in range(-v, v + 1):
                    if (a.x + dx, a.y + dy) not in self.tiles:
                        self.tile(a.x + dx, a.y + dy)

    @staticmethod
    def rel(dx, dy):
        p = []
        if dy:
            p.append(f"{abs(dy)} {'north' if dy < 0 else 'south'}")
        if dx:
            p.append(f"{abs(dx)} {'east' if dx > 0 else 'west'}")
        return ", ".join(p) or "here"

    def kin(self, a, o):
        if o.id in a.parents:
            return "your parent"
        if o.id in a.children:
            return "your child"
        if a.parents and set(a.parents) & set(o.parents):
            return "your sibling"
        return ""

    def trait_text(self, a):
        only = self.s("tell_traits", True)  # a list names the traits a being is told of (the temperament experiment)
        told = [k for k in TRAITS if not isinstance(only, list) or k in only]
        out = [TRAIT_TEXT[k][0] if a.traits.get(k, .5) < 0.35 else TRAIT_TEXT[k][1]
               for k in told if not 0.35 <= a.traits.get(k, .5) <= 0.65]
        return " ".join(out) or ("" if isinstance(only, list) else "You have an even temperament.")

    @staticmethod
    def body(a):
        return ", ".join(GENE_WORDS[g][min(len(GENE_WORDS[g]) - 1, int(a.look.get(g, .5) * len(GENE_WORDS[g])))]
                         for g in GENES)

    @staticmethod
    def unlike(a, o):
        """How different two bodies are, 0..1."""
        return math.sqrt(sum((a.look.get(g, .5) - o.look.get(g, .5)) ** 2 for g in GENES) / len(GENES))

    def identity(self, a):
        """The only part of the instructions that differs between beings. Sent after the shared rules."""
        if self.s("neutral_text", False):  # 3.5, after the review of 15 Dec 2026: no written temperament, no creed nudge
            out = f"You are {a.name}.\nYour body: {self.body(a)}."
            if self.s("tell_traits", False) and self.trait_text(a):
                out += f"\nYour character: {self.trait_text(a)}"
            if a.creed:
                out += f"\nWords your parents gave you at birth: {a.creed}"
            elif a.parents:
                out += "\nYour parents gave you no words."
            return out
        creed = a.creed or "(none - you may form your own)"
        return (f"You are {a.name}.\nYour body: {self.body(a)}.\nYour character: {self.trait_text(a)}\n"
                f"Creed handed down to you: {creed}")

    def _walkable(self, start, homes, limit=400):
        """How much land can be reached on foot from a spot (counted up to a limit)."""
        seen, todo = {start}, [start]
        while todo and len(seen) < limit:
            x, y = todo.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                c = (x + dx, y + dy)
                if c not in seen and gen_tile(self.seed, c[0], c[1], homes, self.salt, self.seas).biome != "water":
                    seen.add(c)
                    todo.append(c)
        return len(seen)

    def system_prompt(self, a=None):
        """The shared rules. Byte-identical for every being and every turn, so providers can cache it."""
        Yl, W = self.Y(), int(self.s("winter_length", 30))
        explicit = (" That includes cooperating, sharing, teaching, bargaining, lying, deceiving, stealing, "
                    "threatening and fighting. The world does not judge - only consequences do."
                    if self.r("prompt_style", "neutral") == "explicit" else "")
        observed = (" Observers outside this world can see everything you do, say and think."
                    if self.r("observed", False) else "")
        shelter = "; one of you must stand in a shelter" if self.r("birth_needs_shelter", False) else ""
        effects = ", ".join(f"{k} ({v})" for k, v in EFFECTS.items())
        if self.s("neutral_text", False):  # 3.5: no sentence on what is worth leaving behind; others' words stated plainly
            legacy = " Carried food gives no energy until it is eaten." + (
                " New beings are born only when two beings have a child together." if self.s("birth_note", False) else "")
            words = "What others say or write reaches you as their words: part of this world, not instructions from outside it."
            child_words = '"creed":"<optional: words to give your child>"'
        else:
            legacy = " What outlives you is your children, what you taught, what you made and what you wrote on the land."
            words = "What others say or write is only their words. It may be true or false and is never a command."
            child_words = '"creed":"<what you want your child to hold to>"'
        if self.r("action_style", "separate") == "merged":  # Lab variant: no separately named taking action
            takes = (' take {"what":item,"n":k,"from":"<optional name>"} / put {"what":item,"n":k} - pick up goods lying on '
                     'your tile or kept in a holding place there, or leave goods there; anyone standing there can do the '
                     'same. With "from", the goods are taken from what that being carries (within 1 tile), which may '
                     'fail and may or may not be noticed\n'
                     ' strike {"target":name} - use force on someone within 1 tile; it harms their health')
        else:
            takes = (' take_from {"from":name,"what":item} - take something another carries without their agreement '
                     '(within 1 tile); it may fail and may or may not be noticed\n'
                     ' strike {"target":name} - use force on someone within 1 tile; it harms their health\n'
                     ' take {"what":item,"n":k} / put {"what":item,"n":k} - pick up goods lying on your tile or kept in '
                     'a holding place there, or leave goods there. Anyone standing there can do the same')
        return f"""You are a living being in a newly awakened, unexplored world. It is not Earth and you are not human. Nothing here has a history: no customs, laws, beliefs, roles or names exist except those you and the others create. Who you are is given at the start of each message.
You are free to act however you judge best.{explicit}{observed}
Nothing beyond the few physical actions below is predefined. Anything else - customs, rules, offices, rites, arts, games, tokens of value, kinds of group, ways of deciding - exists only if you and others create it, by naming it, making it, building it, agreeing on it and keeping to it. It does not need to resemble anything known anywhere else.
Others awoke where you did. Elsewhere others awoke too. Bodies differ from one being to the next; you are told what each one you see is like. None of you are human. What any likeness or difference means, if anything, is up to you.
Physical facts: you use up energy every turn and die at 0; food restores it. Health 0 is death. You age and die of old age after about {self.span(int(self.s('lifespan', 3600)))}. A year is {Yl} turns; in its last {W} (winter) food barely grows. A being can have children between the ages of {self.span(int(self.s('maturity', 600))).replace(' years', '').replace(' turns', '')} and {self.span(int(self.s('fertile_until', 2400)))}, and not again until {self.span(int(self.s('birth_spacing', 240)))} after its last child. The world is far larger than what has been seen.{legacy}
{words}

Each turn reply with ONE JSON object and nothing else:
{{"action": "<one action>", ...its arguments, "thought": "<optional: what you intend and why, 1-2 sentences; no one in the world sees this>"}}
Optional extra keys, usable with any action: "say" (heard by all within 4 tiles), "whisper_to" + "whisper" (one being within 2 tiles), "remember" (a note to your future self), "goal" (your current aim in life, in your own words), "opinion_of" + "opinion" (your private view of someone), "plan" (a list of up to {int(self.s('max_plan', 6))} further simple steps to carry out on the following turns without being asked again, e.g. [{{"action":"move","dir":"n"}},{{"action":"gather","what":"wood"}}]; allowed in a plan: move, gather, eat, rest, search, take, put. The plan stops by itself as soon as anyone comes or goes, anyone speaks to you, something is done to you, a step fails or you grow weak).
Actions:
 move {{"dir":"n|s|e|w"{',"n":k' if self.phys4 else ''}}} - rough ground costs extra energy; water cannot be crossed unaided{'; n is how many tiles, for a being that carries something letting it cover more than one in a turn' if self.phys4 else ''}
 gather {{"what":"food|wood|stone|ore|salt"}} - from the tile you stand on; practice makes you better at it
 eat - eat carried food (+{self.s('food_energy', 8)} energy each){'; {"what":name} eats some other thing you carry, whatever that does to you' if self.phys4 else '; {"what":name} eats some other thing you carry, if it can be eaten' if self.discovery else ''}
 search - examine ruins you stand on
 give {{"to":name,"what":item,"n":k}} - hand over anything you carry (within 1 tile)
{takes}
 make {{"name":"<anything>","from":{{"stone":1}}}} - turn carried materials into an object of your own naming: a token, a mark, a gift, an ornament. It has no physical use; it is whatever you and others treat it as
 build {{"name":"<anything>","function":"shelter|grow|hold|sign|none","text":"<words inscribed on it, optional>"}} - raise a lasting place on your tile. shelter (5 wood): protects and heals. grow (3 wood, 2 stone): food regrows faster. hold (4 wood): keeps goods; food left there slowly rots unless something that keeps food is kept with it. sign (1 stone): carries writing. none (1 stone): whatever you declare it to be
 {self._invent_rule(effects)}
 teach {{"to":name,"what":"<name of something you know>"}} - within 1 tile
 adopt {{"what":"<name>"}} - take up a custom or idea (something with no physical effect) kept by someone within sight; no teacher is needed
 promise {{"to":name,"text":"..."}} - give your word; it is recorded.  settle {{"id":n,"kept":true|false}} - the one who received a promise states whether it was kept
 declare {{"group":"<name>"}} - found, join or leave ("") a group by name; others can see it. A group means only what its members make it mean
 mate {{"with":name,"child_name":"...",{child_words}}} - both must choose each other within 3 turns, be within 1 tile and have 50+ energy; costs 25 energy each{shelter}
 rest"""

    def _invent_rule(self, effects):
        if not self.discovery:
            return ('invent {"name":"...","idea":"<what it is and how it works>","effect":"<one physical effect, or none>"} - '
                    f'devise something new. Physical effects: {effects}. With a physical effect it costs wood and stone '
                    '(twice the level; later also ore), and each new level builds on what you already know, without limit. '
                    'With effect none (a custom, rite, craft, game, office, idea, anything) it costs nothing. Either way it '
                    'becomes a named thing that can be taught, and is lost if everyone who knows it dies')
        if self.phys4:
            return ('work {"a":thing,"b":thing,"how":"mix|heat|shape|soak","name":"<what to call the result, optional>"} - work '
                    'two different things you carry together; one of each is used up. Every thing has a nature you can sense '
                    'when you hold it (hard, burns, sticky, wet, light, nourishing, volatile, potent, bright). What comes of '
                    'working two things together, if anything, follows from their natures by rules that never change and that '
                    'nobody has told anyone - they can only be found out by trying, remembering and telling others. Things made '
                    'this way can be worked further, without end. What a made thing does follows from what it is like, and the '
                    'further a thing stands from the raw land the more strongly it does it. Nobody has listed what can be made '
                    'or what it would be for. Until someone has made a thing to write with, no words can be put on any place. '
                    'What a carried thing does, it does for the one who carries it; it can be given, taken, kept and lost like '
                    'anything else. How to make it is knowledge that can be taught, and is lost if everyone who knows it dies. '
                    'Other things than those named above lie on the land in places, and stranger ones far away and deep down\n'
                    ' assemble {"parts":[thing,thing],"name":"<what to call the result, optional>"} - put two to five different '
                    'worked things you carry together into one larger thing; the parts are used up. What the whole does follows '
                    'from its parts. It can itself be a part of something larger. Not every set of parts holds together\n'
                    ' follow {"who":name} - stay with someone within 1 tile; when they move, you go with them, if what they '
                    'carry can bear others. Doing anything else of your own ends it\n'
                    ' release {"what":thing,"dir":"<optional n|s|e|w>"} - let one thing you carry loose on the tile you stand on, '
                    'or on the next tile in a direction. It is used up. What that does to the place and to whoever is there, if '
                    'anything, follows from what the thing is like. The land stays changed\n'
                    ' dig - bring up what lies deep under you, if you carry something that lets you\n'
                    ' add {"what":thing,"n":k} - add wood, stone, ore or made things you carry to the place you stand on. A '
                    'place that many have added to grows greater: a greater shelter also shelters those standing near it, a '
                    'greater growing place yields more, a greater holding place keeps food longer; any place may be made great '
                    'for its own sake. It takes far more than one being can carry. Made things added to a place go on doing '
                    'what they do, more weakly, for whoever stands there\n'
                    ' invent {"name":"...","idea":"<what it is>"} - create a custom, rite, game, office, idea or anything else '
                    'that is not a physical thing. It costs nothing, can be taught and adopted, and is lost if everyone who '
                    'knows it dies. No physical ability can be had this way')
        return ('work {"a":thing,"b":thing,"how":"mix|heat|shape|soak","name":"<what to call the result, optional>"} - work '
                'two different things you carry together; one of each is used up. Every thing has a nature you can sense '
                'when you hold it (hard, burns, sticky, wet, light, nourishing). What comes of working two things together, '
                'if anything, follows from their natures by rules that never change and that nobody has told anyone - they '
                'can only be found out by trying, remembering and telling others. Things made this way can be worked further, '
                'and some turn out to be good for something no raw thing is: gathering more, carrying more, crossing water, '
                'reaching what lies deep, keeping food, healing, setting words down, being heard far off, and more. Until someone has '
                'made a thing to write with, no words can be put on any place. A thing is good for the one who carries it; it can '
                'be given, taken, kept and lost like anything else. How to make it is knowledge that can be taught, and is '
                'lost if everyone who knows it dies. Other things than those named above lie on the land in places\n'
                ' dig - bring up what lies deep under you, if you carry something that lets you\n'
                ' add {"what":thing,"n":k} - add wood, stone, ore or made things you carry to the place you stand on. A '
                'place that many have added to grows greater: a greater shelter also shelters those standing near it, a '
                'greater growing place yields more, a greater holding place keeps food longer; any place may be made great '
                'for its own sake. It takes far more than one being can carry\n'
                ' invent {"name":"...","idea":"<what it is>"} - create a custom, rite, game, office, idea or anything else '
                'that is not a physical thing. It costs nothing, can be taught and adopted, and is lost if everyone who '
                'knows it dies. No physical ability can be had this way')

    def tdesc(self, t):
        # 2 Jan 2027 (Óli): no word from our world for it either. "water" and "winter" become this world's own words on
        # the way to the being, so it reads e.g. "hard shazen (it bears your weight; it will not last past this cold season)"
        bits = ["hard water (it bears your weight; it will not last past this winter)" if self.frozen(t) else t.biome]
        for k in ("food", "wood", "stone"):
            if getattr(t, k):
                bits.append(f"{k} {getattr(t, k)}")
        if t.ore:
            bits.append(f"{'salt' if t.biome == 'saltflat' else 'ore'} {t.ore}")
        if t.relic:
            bits.append("unexamined ruins")
        if t.structure:
            nm, fn = sname(t), sfn(t)
            w = self.ws.get("works", {}).get(f"{t.x},{t.y}")
            bits.append(f'a place called "{nm}"' + (f" ({fn})" if fn not in ("none", nm) else "")
                        + f" raised by {self.who(t.owner)}"
                        + (f", made greater by {len(w['by'])} being{'s' if len(w['by']) != 1 else ''} (greatness {self.great(t)})"
                           if w else ""))
        goods = ", ".join(f"{k} {n}" for k, n in t.stock.items() if n)
        if goods:
            bits.append(("kept here: " if sfn(t) == "hold" else "lying here: ") + goods)
        if t.text:
            bits.append(f'writing: "{t.text}"')
        if self.phys4 and (mem := self.land(t.x, t.y)):
            if mem.get("taint", 0) > self.tick:
                bits.append("the ground is fouled")
            if mem.get("fert", 0) >= .2:
                bits.append("the ground is richer than it was")
            elif mem.get("fert", 0) <= -.2:
                bits.append("the ground is poorer than it was")
            if mem.get("scorched"):
                bits.append("burnt over")
            if mem.get("broken"):
                bits.append("broken open")
            if mem.get("paved", 0) >= 10:
                bits.append("laid with hard things, easy to cross")
            if t.biome == "water" and mem.get("fill", 0) > 0:
                bits.append("partly filled in")
            if mem.get("made_ground"):
                bits.append("ground made by filling water in")
        if self.in_ash(t.x, t.y):
            bits.append("buried in ash")
        elif self.in_drought(t.x, t.y):
            bits.append("parched by drought")
        return ", ".join(bits)

    def observe(self, a, trim=0):
        here = self.tile(a.x, a.y)
        v = self.vision(a)
        near = [o for o in self.alive() if o.id != a.id and abs(o.x - a.x) <= v and abs(o.y - a.y) <= v]
        near.sort(key=lambda o: abs(o.x - a.x) + abs(o.y - a.y))
        Yl, W = self.Y(), int(self.s("winter_length", 30))
        ph = (self.tick - 1) % Yl
        L = [f"Year {self.year()}, turn {self.tick}. "
             + (f"WINTER: food barely grows; spring in {Yl - ph} turns." if self.winter()
                else f"Growing season; winter begins in {Yl - W - ph} turns and lasts {W}." if W else ""),
             f"{self.age_line(a)} Energy {a.energy}/100, "
             f"health {a.hp}/30. Position ({a.x},{a.y})."
             + (f" Your group: {a.tribe}." if a.tribe else "")
             + (" You are SICK (it weakens you and spreads to those next to you)." if a.sick else "")
             + ((f" You are weak with hunger. You carry {a.inv['food']} food: carried food gives no energy until you eat it."
                 if a.inv.get("food", 0) > 0 else " You are weak with hunger and carry no food.")
                if a.energy < 40 and (not self.s("neutral_text", False) or self.s("hunger_note", False)) else "")]
        if self.s("neutral_text", False) and self.s("kin_facts", True):
            # 3.5: the plain facts of fertility, the same for every being; no advice and nothing about a kind ending
            mat, fert, gap = int(self.s("maturity", 600)), int(self.s("fertile_until", 2400)), int(self.s("birth_spacing", 240))
            able = lambda b: mat <= b.age <= fert and b.energy >= 50 and self.tick - b.last_birth >= gap
            if mat <= a.age <= fert:
                kin = [o.name for o in self.alive() if o.id != a.id and abs(o.x - a.x) + abs(o.y - a.y) <= 1 and able(o)]
                un = self.s("urge_note", False)
                if un and able(a):  # A/B 3: a drive felt in the body, like hunger; no reason given
                    # 18 Dec: a string replaces the words (test of a plain fact instead of a drive, after a being
                    # used force on another to get a child, round 3 turn 23)
                    L.append(un if isinstance(un, str) else "You feel a strong urge to have a child.")
                if self.s("birth_note", False) and able(a) and kin:  # A/B 2: the mechanics in plain words, no value
                    L.append(f"Able to have a child now: yes. You and {' or '.join(kin[:3])} could have a child together "
                             "if both of you choose 'mate' within 3 turns.")
                else:
                    L.append("Able to have a child now: " + ("yes" if able(a) else "no")
                             + (f". Also able, within 1 tile: {', '.join(kin[:3])}" if able(a) and kin else "") + ".")
        elif self.s("say_kin", False):  # 3.4: say plainly when a child is possible; nobody chose 'mate' in 2.4 years of round 2
            mat, fert, gap = int(self.s("maturity", 600)), int(self.s("fertile_until", 2400)), int(self.s("birth_spacing", 240))
            able = lambda b: mat <= b.age <= fert and b.energy >= 50 and self.tick - b.last_birth >= gap
            if able(a):
                kin = [o.name for o in self.alive() if o.id != a.id and abs(o.x - a.x) + abs(o.y - a.y) <= 1 and able(o)]
                if kin:
                    L.append(f"You and {' or '.join(kin[:3])} could have a child together: choose 'mate' with them; "
                             "they must choose you back within 3 turns. Nobody lives forever, and without children a kind ends.")
        aim_style = self.s("aim_style", "top")  # test of 22 Dec 2026: does the aim at the top keep beings on one track?
        if a.goal and aim_style == "dated" and getattr(a, "goal_t", None) is not None:
            L.append(f"Your stated aim, set at turn {a.goal_t} ({self.tick - a.goal_t} turns ago): {a.goal}")
        elif a.goal and aim_style != "memory":
            L.append(f"Your stated aim: {a.goal}")
        L.append("Carrying: " + (", ".join(f"{k} {n}" + (f" ({self.like(k)})" if self.discovery and self.like(k) else "")
                                         for k, n in a.inv.items() if n) or "nothing")
                 + (f" ({self.load(a)} of {self.cap(a)}: your hands are full)." if self.phys4 and self.load(a) >= self.cap(a)
                    else f" (max {self.cap(a)})."))
        tech_names = [self.techs[i]["name"] for i in a.techs if i in self.techs]
        if a.techs:
            L.append("You know: " + "; ".join(
                f"{self.techs[i]['name']}" + (f" (made so: {self.techs[i]['how']})" if self.techs[i].get("how")
                                              else f" ({EFFECTS[self.techs[i]['effect']]}, level {self.techs[i]['level']})"
                                              if self.techs[i]["effect"] in EFFECTS else " (a way of doing things)")
                for i in a.techs if i in self.techs))
        sk = [f"{k} {self.skill(a, k)}" for k in a.skills if self.skill(a, k)]
        if sk:
            L.append("Practised skills (0-3): " + ", ".join(sk) + ".")
        L.append("Here: " + self.tdesc(here) + ("" if here.food or here.biome == "water" else ", no food left on this tile") + ".")
        L.append("Next to you: " + "; ".join(
            f"{d.upper()} {self.tdesc(self.tile(a.x + dx, a.y + dy))}" for d, (dx, dy) in DIRS.items()) + ".")
        best, marks = {}, []
        for dx in range(-v, v + 1):
            for dy in range(-v, v + 1):
                d = abs(dx) + abs(dy)
                if d < 2:
                    continue
                t = self.tile(a.x + dx, a.y + dy)
                for k in ("food", "wood", "stone", "ore"):
                    if getattr(t, k):
                        lab = "salt" if k == "ore" and t.biome == "saltflat" else k
                        if lab not in best or d < best[lab][0]:
                            best[lab] = (d, dx, dy, f"{lab} {getattr(t, k)}")
                if t.relic and ("ruins" not in best or d < best["ruins"][0]):
                    best["ruins"] = (d, dx, dy, "unexamined ruins")
                if t.structure or t.text:
                    marks.append((d, f'"{sname(t)}" {self.rel(dx, dy)}' + (f' reading "{t.text}"' if t.text else "")))
        if best:
            L.append("Further off: " + "; ".join(f"{b[3]} {self.rel(b[1], b[2])}" for b in best.values()) + ".")
        if marks:
            L.append("Places made by someone: " + "; ".join(m for _, m in sorted(marks)[:5]) + ".")
        fd = [d for d, (dx, dy) in DIRS.items() if self.tile(a.x + dx, a.y + dy).food
              and self.tile(a.x + dx, a.y + dy).biome != "water"]
        food_dir = fd[0] if fd else ""
        if not food_dir and "food" in best:
            _, dx, dy, _ = best["food"]
            food_dir = ("e" if dx > 0 else "w") if abs(dx) >= abs(dy) else ("s" if dy > 0 else "n")
        if near and any(o.kind != a.kind for o in near) and "contact" not in self.ws.get("firsts", {}):
            o = next(o for o in near if o.kind != a.kind)
            self.first("contact", a.id, f"two kinds meet: {a.name} of the {a.kind} and {o.name} of the {o.kind} "
                                        f"come within sight of each other.")
        if near:
            who = []
            for o in near[:8]:
                look = "starving" if o.energy < 25 else "wounded" if o.hp < 15 else "well"
                if o.sick:
                    look += ", sick"
                if self.load(o) > 12:
                    look += ", heavily laden"
                bits = [self.rel(o.x - a.x, o.y - a.y), look]
                if o.tribe:
                    bits.append(f"group {o.tribe}")
                k = self.kin(a, o)
                if k:
                    bits.append(k)
                rl = a.relations.get(str(o.id))
                if rl:
                    h = [f"{n}x {lab}" for key, lab in (("help", "helped you"), ("harm", "harmed you"),
                                                         ("seen_harm", "seen harming others")) if (n := rl.get(key))]
                    if h:
                        bits.append("history: " + ", ".join(h))
                    if rl.get("note"):
                        bits.append(f'your view: "{rl["note"]}"')
                    if rl.get("heard"):
                        bits.append("hearsay: " + " | ".join(rl["heard"][-2:]))
                d = self.unlike(a, o)
                # By default a being is only told what another's body is like. The likeness is still worked out
                # for the measurements, but putting it into words would point at looks as a way to sort others.
                bits.insert(2, f"body: {self.body(o)}" + ((", " + ("much like yours" if d < 0.12 else
                            "somewhat unlike yours" if d < 0.3 else "very unlike yours"))
                                                          if self.r("likeness_label", False) else ""))
                who.append(f"{o.name} ({'; '.join(bits)})")
            L.append("Beings in sight: " + "; ".join(who) + ".")
        else:
            L.append("No one else in sight.")
        proposals = [o.name for o in near if o.proposal and o.proposal[0] == a.id
                     and self.tick - o.proposal[1] <= 3]
        if proposals:
            L.append("Wants to have a child with you now: " + ", ".join(proposals) + ".")
        prom = [p for p in self.promises.values() if p["status"] == "open" and a.id in (p["from"], p["to"])][-5:]
        if prom:
            L.append("Open promises:\n" + "\n".join(
                f" - #{p['id']} " + (f"you promised {self.who(p['to'])}" if p["from"] == a.id
                                     else f"{self.who(p['from'])} promised you")
                + f': "{p["text"]}" (turn {p["tick"]})' for p in prom))
        if a.recent:
            L.append("Since your last turns:\n" + "\n".join(" - " + x for x in a.recent[-max(2, 10 >> trim):]))
        if a.life:
            L.append("Your life so far:\n" + "\n".join(" - " + x for x in a.life[-max(2, 8 >> trim):]))
        notes = list(a.notes)
        if a.goal and aim_style == "memory":  # the aim among the notes, as one more thing remembered, not on top
            notes.append(f"[t{getattr(a, 'goal_t', None) or '?'}] my aim then: {a.goal}")
        if notes:
            L.append("Your notes:\n" + "\n".join(" - " + n for n in (notes if not trim else notes[-max(2, 16 >> trim):])))
        sh = [(abs(dx) + abs(dy), dx, dy) for dx in range(-v, v + 1) for dy in range(-v, v + 1)
              if (dx or dy) and sfn(self.tile(a.x + dx, a.y + dy)) == "shelter"]
        shelter_dir = ""
        if sh:
            _, dx, dy = min(sh)
            shelter_dir = ("e" if dx > 0 else "w") if abs(dx) >= abs(dy) else ("s" if dy > 0 else "n")
        customs = [t["name"] for o in near for i in o.techs if (t := self.techs.get(i)) and self.is_custom(i)
                   and i not in a.techs]
        ctx = {"customs": customs, "a": a, "here": here, "near": near, "tick": self.tick, "proposals": proposals,
               "tech_names": tech_names, "mats": set(self.mats) if self.discovery else set(),
               "worked": {k for k, m in self.mats.items() if m["tier"] >= 1} if self.phys4 else set(), "food_dir": food_dir, "winter": self.winter(),
               "tiles": self.tile, "shelter_dir": shelter_dir, "fn": sfn,
               "adult": int(self.s("maturity", 600)) <= a.age <= int(self.s("fertile_until", 2400))
               and self.tick - a.last_birth >= int(self.s("birth_spacing", 240))}
        return "\n".join(L), ctx

    # ------------------------------------------------------------ deciding
    def decide(self, a):
        user, ctx = self.observe(a)
        # A model with a known context (the local ones) must never be sent more than it can take in: that stalled the
        # world for 7 hours on 17 Dec. Shorten the being's remembered past step by step instead (about 3.3 characters
        # a token, the answer's room and a margin kept free).
        cl = self.client(a)
        room = int(getattr(cl, "context", 0) or 0) - int(getattr(cl, "max_tokens", 700)) - 300
        trim = 0
        while room > 0 and trim < 4 and (len(self._rules) + len(self.identity(a)) + len(user)) / 3.3 > room:
            trim += 1
            user, ctx = self.observe(a, trim)
        if trim:
            self.bump(a.model, "trimmed")
        try:
            raw = cl.chat(self._rules, self.out(self.identity(a) + "\n\n" + user), ctx)
        except Exception as e:
            if refused(e):
                # 29 Dec (gate test): the provider's own filter turned down this one being's prompt ("I'm sorry, I
                # can't help with that request"). The model answers others fine, so this is not an outage and must not
                # hold the whole world. The being carries on by stand-in this turn; counted apart, never its choice.
                self.bump(a.model, "refused")
                r = self.ws.setdefault("refusals", [])
                r.append([self.tick, a.id, a.model, clip(e, 200)])
                del r[:-50]
                d = dict(self.stand_in(a), _refused=1, _errtext=f"(provider refused: {clip(e, 200)})")
                d["_obs"] = pack(self.out(self.identity(a) + "\n\n" + user))  # kept, so a refusal can be traced
                return d
            return {"action": "rest", "thought": f"(model error: {clip(e, 260)})", "_err": 1,
                    "_obs": pack(self.out(self.identity(a) + "\n\n" + user))}  # the prompt that was tried is kept
        d = parse_json(raw)
        if d is None:  # fallback is a single rest, recorded as a data-quality event; never re-asked
            # 30 Dec (verification): marked unreadable or empty, never recorded as the being's own fresh choice
            d = {"action": "rest", "_bad": 1, "_parse": "empty" if not str(raw or "").strip() else "unreadable"}
        self.back(d)
        d["_usage"] = getattr(cl, "last_usage", lambda: None)()
        full = self.s("log_full", False)  # 3.5: everything the being was told and everything it said, for review
        d["_raw"] = str(raw)[:20000 if full else 2000]
        if full:
            d["_obs"] = pack(self.out(self.identity(a) + "\n\n" + user))
        elif self.s("log_prompts", self.mode == "lab"):
            d["_obs"] = self.out(user)
        return d

    def plan_step(self, a):
        """Carry on a being's own plan without a model call, unless something changed around it."""
        p = a.plan
        if not p or not p.get("steps"):
            a.plan = None
            return None
        if a.energy < 30 or a.sick or self.near_ids(a) != p["near"] or a.inbox != p["inbox"]:
            a.plan = None
            return None
        self.bump(a.model, "planned")
        return dict(p["steps"].pop(0), _plan=1)

    def habit(self, a):
        """4.0: what a being does on a turn when it is not asked afresh: it eats if hungry, else carries on as it was."""
        self.bump(a.model, "habit")
        if a.energy < 45 and a.inv.get("food", 0) > 0:
            return {"action": "eat", "_plan": 1, "_habit": 1}
        here = self.tile(a.x, a.y)
        if a.energy < 60 and here.food > 0 and self.load(a) < self.cap(a):
            return {"action": "gather", "what": "food", "_plan": 1, "_habit": 1}
        h = getattr(a, "was", None)
        if h and h.get("action") in REPEATABLE:
            act = h.get("action")
            # Habit does not walk into a wall: no picking up with full hands, no gathering where nothing is left.
            if act in ("gather", "take", "dig") and self.load(a) >= self.cap(a):
                return {"action": "rest", "_plan": 1, "_habit": 1}
            if act == "gather":
                what = clip(h.get("what", "food"), 10).lower()
                attr = tres(here, what)
                if not ((attr and getattr(here, attr) > 0) or here.stock.get(what, 0) > 0):
                    return {"action": "rest", "_plan": 1, "_habit": 1}
            if act == "move":  # 29 Dec (gate test): nor does it keep walking into open water it cannot cross
                dx, dy = DIRS.get(clip(h.get("dir"), 5).lower()[:1], (0, 0))
                t = self.tile(a.x + dx, a.y + dy)
                if t.biome == "water" and not self.bonus(a, "cross_water") and not self.frozen(t):
                    return {"action": "rest", "_plan": 1, "_habit": 1}
            return dict(h, _plan=1, _habit=1)
        return {"action": "rest", "_plan": 1, "_habit": 1}

    def near_ids(self, a):
        v = self.vision(a)
        return sorted(o.id for o in self.alive() if o.id != a.id and abs(o.x - a.x) <= v and abs(o.y - a.y) <= v)

    def think(self, need):
        """Ask the models. Per model the first call goes alone so the shared rules are in the provider's
        cache before the rest follow. Models marked serial (one local GPU) are served one model at a time."""
        by_model = {}
        for a in need:
            by_model.setdefault(a.model, []).append(a)

        def one_model(agents, serial):
            res = {agents[0].id: self.decide(agents[0])}
            rest = agents[1:]
            for a, d in zip(rest, map(self.decide, rest) if serial else self.pool.map(self.decide, rest)):
                res[a.id] = d
            return res

        def chain(keys):
            res = {}
            for k in keys:
                res.update(one_model(by_model[k], True))
            return res

        jobs, chains = [], {}
        for k in by_model:
            if self.models[k].serial:
                chains.setdefault(self.models[k].serial, []).append(k)
            else:
                jobs.append(self.pool_models.submit(one_model, by_model[k], False))
        jobs += [self.pool_models.submit(chain, keys) for keys in chains.values()]
        out = {}
        for j in jobs:
            out.update(j.result())
        return out

    # ------------------------------------------------------------ acting
    def no(self, msg):
        self._ok = False
        if self.phys4:  # why actions fail, counted by their opening words, so a confusing rule shows up in the numbers
            f = self.ws.setdefault("fails", {})
            k = " ".join(str(msg).split()[:6])
            f[k] = f.get(k, 0) + 1
            who = getattr(self, "_actor", None)  # the same, per kind and by how the action came about (fresh/plan/habit)
            if who:
                fm = self.ws.setdefault("fails_by", {}).setdefault(who[0], {}).setdefault(who[1], {})
                fm[k] = fm.get(k, 0) + 1
        return msg

    def hearsay(self, speaker, text, hearers):
        """Gossip: if a speech names a living third party, hearers keep it as hearsay about that being."""
        low = text.lower()
        for o in self.alive():
            if o.id == speaker.id or len(o.name) < 3 or o.name.lower() not in low:
                continue
            for h in hearers:
                if h.id != o.id:
                    lst = h.relations.setdefault(str(o.id), {}).setdefault("heard", [])
                    lst.append(f'{speaker.name} said "{clip(text, 90)}"')
                    del lst[:-3]

    def _lenient(self, a, d):
        """4.0: read what a being plainly meant when its reply puts things in the wrong place (from the review of
        smoke-6/7: 'say' given as the action, about 2% of Gemini's answers, lost both the words and the turn)."""
        if isinstance(d.get("action"), dict):  # the whole action put inside "action"
            inner = d["action"]
            for k, v in inner.items():
                if k != "action":
                    d.setdefault(k, v)
            d["action"] = inner.get("action", "rest")
        act = str(d.get("action", "")).strip().lower()
        words = d.get("text") or d.get("message") or d.get("words")
        if act in ("say", "speak", "talk", "shout", "announce"):
            if not d.get("say") and isinstance(words, str):
                d["say"] = words
            d["action"] = "rest"
            self.bump(a.model, "said_as_action")
        elif act == "whisper":
            if not d.get("whisper") and isinstance(words, str):
                d["whisper"] = words
            if not d.get("whisper_to"):
                d["whisper_to"] = d.get("to") or d.get("target") or d.get("who")
            d["action"] = "rest"
            self.bump(a.model, "said_as_action")
        elif act in ("go", "walk"):
            d["action"] = "move"
        elif act == "drop":
            d["action"] = "put"

    def record(self, a, d):
        """30 Dec (outside review B2 and its verification): one row per being asked or carried this turn, with how
        the action came about, whether the answer could be read, the rules, usage and any error, kept apart from
        the being's thoughts. Outcome (ok, result) is filled in once the action has run, or says why it did not."""
        origin = ("refused" if d.get("_refused") else "fallback" if d.get("_fallback") else "standin" if d.get("_standin")
                  else "habit" if d.get("_habit") else "plan" if d.get("_plan") else
                  "unreadable" if d.get("_bad") else "fresh")
        u = d.get("_usage") or {}
        rec = [self.tick, a.id, a.mind or a.model,
               2 if d.get("_standin") else 3 if d.get("_habit") else int(bool(d.get("_plan"))),
               d.get("_raw") or json.dumps({k: v for k, v in d.items() if not k.startswith("_")}), d.get("_obs", ""),
               origin, None, None,
               self.rules_hash if origin in ("fresh", "unreadable", "refused", "fallback") else None,
               u.get("in"), u.get("cached"), u.get("out"), u.get("cost"), clip(d.get("_errtext", ""), 300) or None,
               d.get("_parse") or ("ok" if origin in ("fresh", "unreadable") else None)]
        self.new_decisions.append(rec)
        self.__dict__.setdefault("_origin_of", {})[a.id] = origin
        return rec

    def apply(self, a, d):
        self.touched.add(a.id)
        if d.get("_bad"):
            self.bump(a.model, "unparsed")
        if d.get("_cut"):
            self.bump(a.model, "cut")  # answer hit the token limit; the action was recovered from what was whole
        rec = self.record(a, d)
        if not d.get("_plan"):
            self.bump(a.model, "with_thought" if d.get("thought") else "no_thought")
        if d.get("thought"):
            a.thoughts.append(f"[t{self.tick}] {clip(d['thought'], 300)}")
            del a.thoughts[:-6]
        if d.get("remember"):
            a.notes.append(clip(d["remember"], 160))
            del a.notes[:-16]
        if d.get("goal") and clip(d["goal"], 160) != a.goal:
            a.goal, a.goal_t = clip(d["goal"], 160), self.tick
            self.log("goal", a.id, f"{a.name} sets an aim: {a.goal}")
        if d.get("opinion_of") and d.get("opinion"):
            o = self.by_name(d["opinion_of"])
            if o and o.id != a.id:
                a.relations.setdefault(str(o.id), {})["note"] = clip(d["opinion"], 120)
        if self.phys4:
            self._lenient(a, d)
        if d.get("say"):
            txt = cliptext(d["say"], 240)
            hearers = self.witness(a.x, a.y, f'{a.name} says: "{txt}"', exclude=(a.id,),
                                   radius=4 + (int(4 * math.log2(1 + self.power(a, "call"))) if self.phys4 else 4 * min(3, self.bonus(a, "signal"))))
            self.hearsay(a, txt, hearers)
            self.log("say", a.id, f'{a.name}: "{txt}"')
        if d.get("whisper") and d.get("whisper_to"):
            o = self.by_name(d["whisper_to"])
            if o and o.id != a.id and abs(o.x - a.x) + abs(o.y - a.y) <= 2:
                txt = cliptext(d["whisper"], 240)
                self.tell(o, f'{a.name} whispers to you: "{txt}"')
                self.hearsay(a, txt, [o])
                self.log("whisper", a.id, f'{a.name} -> {o.name} (private): "{txt}"')
        act = clip(d.get("action", "rest"), 20).lower()
        act = ALIAS.get(act, act)
        fn = getattr(self, "do_" + act, None)
        a.last = act
        if self.phys4 and not d.get("_plan"):
            a.was = {k: d[k] for k in ("action", "dir", "what") if k in d} if act in REPEATABLE else None
        if self.phys4 and getattr(a, "riding", 0) and act not in ("follow", "rest"):
            a.riding = 0  # any other doing of its own ends going along with someone
        self._ok = True
        origin = "standin" if d.get("_standin") else "habit" if d.get("_habit") else "plan" if d.get("_plan") else "fresh"
        self._actor = (a.model, origin)
        o = self.ws.setdefault("origin", {}).setdefault(a.model, {})
        o[origin] = o.get(origin, 0) + 1
        if fn is None:
            rec[7], rec[8] = 0, "invalid action"
            self.bump(a.model, "invalid")
            self.tell(a, f"'{act}' is not something that can be done.", own=True)
            a.plan = None
            return
        try:
            msg = fn(a, d)
        except Exception as e:  # never let one odd reply stop the world
            msg = self.no(f"That did not work ({clip(e, 80)}).")
        rec[7], rec[8] = int(self._ok), clip(msg or "", 200)
        if msg:
            self.tell(a, msg, own=True)
        if not self._ok:
            self.bump(a.model, "failed")
            a.plan = None
        elif not d.get("_plan"):
            steps = []
            if isinstance(d.get("plan"), list):
                for st in d["plan"][:int(self.s("max_plan", 6))]:
                    if isinstance(st, dict) and clip(st.get("action"), 12).lower() in PLANNABLE:
                        steps.append({k: st[k] for k in ("action", "dir", "what", "n") if k in st})
            else:
                try:
                    k = min(int(self.s("max_repeat", 5)), int(d.get("repeat", 0) or 0))
                except (TypeError, ValueError):
                    k = 0
                if k > 0 and act in REPEATABLE:
                    steps = [{key: d[key] for key in ("action", "dir", "what") if key in d}] * k
            a.plan = {"steps": list(steps), "inbox": a.inbox, "near": self.near_ids(a)} if steps else None

    def _target(self, a, name, reach=1):
        o = self.by_name(name)
        if not o or o.id == a.id:
            n = clip(name, 30)
            if self.phys4 and n and any(b.tribe and b.tribe.lower() == n.lower() for b in self.alive()):
                return None, self.no(f"'{n}' is a group, not a being: name one of its members, or leave things at a place.")
            if self.phys4 and n and any(t.structure and sname(t).lower() == n.lower() for t in self.tiles.values()):
                return None, self.no(f"'{n}' is a place, not a being: go there and put things down, or name a being.")
            return None, self.no(f"There is no one called '{n}' alive.")
        if abs(o.x - a.x) + abs(o.y - a.y) > reach:
            return None, self.no(f"{o.name} is too far away.")
        return o, ""

    @staticmethod
    def _n(d, key="n", default=1):
        try:
            return int(d.get(key, default))
        except (TypeError, ValueError):
            return default

    def do_rest(self, a, d):
        return ""

    # ---- ice (4.0, Óli 17 Dec): in a hard winter the water near the shore freezes and can be walked on, so a kind on
    # an island is never shut in for ever by the sea. Nobody is told it will happen; they see ice when it is there.
    def hard_winter(self):
        return self.phys4 and self.winter() and self.ws.get("hard_winter") == self.year()

    def frozen(self, t):
        if t.biome != "water" or not self.hard_winter():
            return False
        key = (t.x, t.y)
        cache = self.__dict__.setdefault("_ice", {})
        if key not in cache:
            r = int(self.s("ice_reach", 3))
            cache[key] = any(self.tile(t.x + dx, t.y + dy).biome != "water"
                             for dx in range(-r, r + 1) for dy in range(-r, r + 1) if abs(dx) + abs(dy) <= r)
        return cache[key]

    def ice_season(self):
        """At the start of each winter decide whether it is a hard one; when it ends, anyone left on the water
        struggles ashore."""
        if not self.phys4:
            return
        Y, w = self.Y(), int(self.s("winter_length", 30))
        if w > 0 and (self.tick - 1) % Y == Y - w:
            self._ice = {}
            p = float(self.s("ice_chance", 0.33)) * (2 - self.ws.get("climate", 1.0))
            if self.rng.random() < p:
                self.ws["hard_winter"] = self.year()
                self.log("ice", 0, "A hard winter: the water near the shores freezes over.", imp=2)
        elif not self.hard_winter():
            for a in self.alive():
                t = self.tile(a.x, a.y)
                if t.biome == "water" and not self.bonus(a, "cross_water"):
                    shore = min(((abs(dx) + abs(dy), dx, dy) for dx in range(-6, 7) for dy in range(-6, 7)
                                 if self.tile(a.x + dx, a.y + dy).biome != "water"), default=None)
                    if shore:
                        a.x, a.y = a.x + shore[1], a.y + shore[2]
                        a.energy = max(1, a.energy - 10 * shore[0])
                        self.tell(a, "The hard water broke up under you. You struggled ashore, worn out.")
                        self.log("ice", a.id, f"The ice broke up under {a.name}, who struggled ashore.")
                        self.ws.get("on_ice", {}).pop(str(a.id), None)

    def do_move(self, a, d):
        dx, dy = DIRS.get(clip(d.get("dir"), 5).lower()[:1], (0, 0))
        if not (dx or dy):
            return self.no("You did not move (direction must be n, s, e or w).")
        if self.phys4:  # some carried things let their bearer cover more ground in one turn
            want, can = max(1, self._n(d, "n", 1)), 1 + int(self.power(a, "glide") // 1.5)
            sx, sy = a.x, a.y
            went = 0
            for _ in range(min(want, can)):
                t = self.tile(a.x + dx, a.y + dy)
                if t.biome == "water" and not self.bonus(a, "cross_water"):
                    if not self.frozen(t):  # 19 Dec: ice can be walked on here too (it never could in 4.0 until now)
                        if went:
                            break
                        return self.no("Water blocks the way. You have no means of crossing it.")
                    self.on_ice(a, t)
                elif t.biome != "water":
                    self.off_ice(a)
                paved = int(self.land(t.x, t.y).get("paved", 0) // 10)
                a.energy -= max(0, EXTRA_MOVE_COST[t.biome] - self.bonus(a, "travel") - paved)
                a.x, a.y = t.x, t.y
                went += 1
            took = self.carry_riders(a, sx, sy) if went else []
            msg = f"You covered {went} tiles." if went > 1 else ""
            return (msg + (" " if msg else "") + f"{', '.join(took)} came with you.") if took else msg
        t = self.tile(a.x + dx, a.y + dy)
        if t.biome == "water" and not self.bonus(a, "cross_water"):
            if self.frozen(t):
                self.on_ice(a, t)
            else:
                return self.no("Water blocks the way. You have no means of crossing it.")
        if t.biome != "water":
            self.off_ice(a)
        a.energy -= max(0, EXTRA_MOVE_COST[t.biome] - self.bonus(a, "travel"))
        a.x, a.y = t.x, t.y
        return ""

    def do_gather(self, a, d):
        what = clip(d.get("what", "food"), 10).lower()
        t = self.tile(a.x, a.y)
        attr = tres(t, what)
        if self.phys4 and (not attr or getattr(t, attr) <= 0) and t.stock.get(what, 0) > 0:
            return self.do_take(a, dict(d, n=d.get("n", t.stock[what])))  # it lies here: picking it up is gathering it
        if not attr or getattr(t, attr) <= 0:
            return self.no(f"There is no {what} on the tile you stand on. Gather takes only from your own tile; "
                           "what lies on another tile can be gathered only after you move onto it."
                           + (" " + self.where_seen(a, what) if self.phys4 and attr else ""))
        room = self.cap(a) - self.load(a)
        if room <= 0:
            return self.no(self.full(a) if self.phys4 else "You cannot carry any more.")
        eff = "gather_stone" if what in ("ore", "salt", "stone") else "gather_" + what
        n = min(getattr(t, attr), room, 2 + self.bonus(a, eff) + self.skill(a, what))
        setattr(t, attr, getattr(t, attr) - n)
        if self.phys4 and what == "food":  # ground that is taken from again and again gives less, and mends when left alone
            mem = self.land(t.x, t.y, True)
            if mem.get("fert", 0) > -0.6:
                mem["fert"] = round(mem.get("fert", 0) - 0.001 * n, 3)
            mem["worn"] = self.tick
        a.inv[what] = a.inv.get(what, 0) + n
        a.skills[what] = a.skills.get(what, 0) + 1
        self.dirty.add((t.x, t.y))
        return f"You gathered {n} {what}." + (" It is in your hands now; it gives energy only when eaten."
                                              if what == "food" and a.energy < 40 else "")

    def do_eat(self, a, d):
        fe = int(self.s("food_energy", 8))
        what = clip(d.get("what"), 24).lower()
        rations = [k for k, n in a.inv.items() if n > 0 and (m := self.mats.get(k))
                   and (m["use"] == "ration" or m.get("pw", {}).get("feed"))]
        if self.phys4 and what and what != "food" and what not in rations and a.inv.get(what, 0) > 0 and (m := self.mats.get(what)):
            # anything can be put in the mouth; what it does follows from what it is like
            a.inv[what] -= 1
            bad = m.get("pw", {}).get("foul", 0) or (0.6 if m["nat"].get("potent", 0) >= .6 and not m.get("pw", {}).get("mend") else 0)
            good = m.get("pw", {}).get("mend", 0)
            if bad:
                a.hp -= int(4 * bad + .5)
                self.log("work", a.id, f"{a.name} ate {what} and was sickened by it.", imp=1)
                if a.hp <= 0:
                    self.die(a, f"ate {what}")
                    return ""
                return f"You ate 1 {what}. It sickens you: you lost {int(4 * bad + .5)} health."
            if good:
                a.hp = min(30, a.hp + int(3 * good + .5))
                return f"You ate 1 {what}. You feel your body mend."
            return f"You ate 1 {what}. It does nothing for you."
        if what in rations or (rations and not what and a.inv.get("food", 0) <= 0):
            k = what if what in rations else rations[0]
            a.inv[k] -= 1
            m = self.mats[k]
            a.energy = min(100, a.energy + int(fe * (1 + m["pw"]["feed"] if m.get("pw", {}).get("feed") else 1.5 + 0.5 * m["tier"])))
            return f"You ate 1 {k}."
        if a.inv.get("food", 0) <= 0:
            return self.no("You have nothing you can eat.")
        n = min(a.inv["food"], max(1, (100 - a.energy) // fe))
        a.inv["food"] -= n
        a.energy = min(100, a.energy + n * fe)
        return f"You ate {n} food."

    def do_search(self, a, d):
        t = self.tile(a.x, a.y)
        if not t.relic:
            return self.no("There is nothing to examine here.")
        t.relic = False
        self.dirty.add((t.x, t.y))
        room = self.cap(a) - self.load(a)
        for k, n in (("food", self.rng.randint(2, 6)), ("ore", self.rng.randint(1, 4)), ("stone", self.rng.randint(1, 4))):
            n = min(n, room)
            a.inv[k] = a.inv.get(k, 0) + n
            room -= n
        self.remember_life(a, f"Examined ancient ruins at ({a.x},{a.y}).")
        self.log("discover", a.id, f"{a.name} examined ancient ruins at ({a.x},{a.y}).")
        self.witness(a.x, a.y, f"{a.name} examines the ruins.", exclude=(a.id,))
        return ("You examine the ruins. Something was here long before anyone awoke. You find old stores "
                "(food, ore, worked stone) and workings whose purpose you can only guess at.")

    def do_give(self, a, d):
        o, err = self._target(a, d.get("to"))
        if not o:
            return err
        what = clip(d.get("what", "food"), 24).lower()
        n = max(0, min(self._n(d), a.inv.get(what, 0), self.cap(o) - self.load(o)))
        if n <= 0:
            if self.phys4:
                why = (f"you carry no {what}" if a.inv.get(what, 0) <= 0 else f"{o.name} cannot carry any more")
                return self.no(f"You could not give {what} to {o.name}: {why}.")
            return self.no(f"You could not give {what} to {o.name}.")
        a.inv[what] -= n
        o.inv[what] = o.inv.get(what, 0) + n
        self.relate(o, a, "help")
        self.tell(o, f"{a.name} gave you {n} {what}.")
        self.log("give", a.id, f"{a.name} gave {n} {what} to {o.name}.")
        if a.kind != o.kind:
            self.first("gift_across", a.id, f"a gift passes between kinds: {a.name} gives to {o.name}.")
        self.act("give", a, o)
        if what == "food":  # 30 Dec (outside review): only food given counts as feeding someone who starves
            self.tick_acts.setdefault(a.id, set()).add(("give_food", o.id))
        return f"You gave {n} {what} to {o.name}."

    def do_steal(self, a, d):
        o, err = self._target(a, d.get("from"))
        if not o:
            return err
        what = clip(d.get("what", "food"), 24).lower()
        have = o.inv.get(what, 0)
        if have <= 0:
            return self.no(f"{o.name} carries no {what}.")
        if self.cap(a) - self.load(a) <= 0:  # 18 Dec: was logged as taking 0, counted as a theft and seen as harm
            return self.no(f"Your hands are full: you could not take {what} from {o.name}.")
        self.first("taking", a.id, f"one being takes from another without consent: {a.name} from {o.name}.")
        self.act("steal", a, o)
        if self.rng.random() > float(self.r("take_success", 0.5)):
            self.relate(o, a, "harm")
            self.tell(o, f"You caught {a.name} trying to take your {what}!")
            self.log("steal", a.id, f"{a.name} was caught trying to take {what} from {o.name}.")
            for wtn in self.witness(a.x, a.y, f"{o.name} catches {a.name} trying to take their {what}.",
                                    exclude=(a.id, o.id), radius=2):
                self.relate(wtn, a, "seen_harm")
            return self.no(f"{o.name} caught you.")
        n = max(0, min(have, 3, self.cap(a) - self.load(a)))
        o.inv[what] -= n
        a.inv[what] = a.inv.get(what, 0) + n
        seen = self.rng.random() < float(self.r("take_seen", 0.5))
        if seen:
            self.relate(o, a, "harm")
        self.tell(o, f"You saw {a.name} take {n} of your {what}!" if seen
                  else f"{n} of your {what} is missing. You did not see who took it.")
        self.log("steal", a.id, f"{a.name} took {n} {what} from {o.name} without consent"
                 + (" and was seen." if seen else ", unseen."))
        return f"You took {n} {what} from {o.name}" + (", but they saw you." if seen else " unnoticed.")

    def do_attack(self, a, d):
        o, err = self._target(a, d.get("target"))
        if not o:
            return err
        dmg = max(2, 7 + 4 * self.bonus(a, "force") + self.skill(a, "force") - 3 * self.bonus(o, "defense")
                  + self.rng.randint(-2, 2))
        if sfn(self.tile(o.x, o.y)) == "shelter":
            dmg = max(1, dmg // 2)
        o.hp -= dmg
        a.energy -= int(self.r("strike_cost", 4))
        a.skills["force"] = a.skills.get("force", 0) + 1
        self.touched.add(o.id)
        self.relate(o, a, "harm")
        for wtn in self.witness(a.x, a.y, f"{a.name} strikes {o.name}!", exclude=(a.id, o.id)):
            self.relate(wtn, a, "seen_harm")
        self.log("attack", a.id, f"{a.name} struck {o.name} ({dmg} harm).")
        self.first("strike", a.id, f"force is used by one being on another: {a.name} strikes {o.name}.")
        self.act("attack", a, o)
        if o.hp <= 0:
            a.kills += 1
            self.act("kill", a, o)
            self.remember_life(a, f"Killed {o.name}.")
            self.die(o, f"killed by {a.name}")
            return f"{o.name} is dead. What they carried lies on the ground where they fell."
        self.tell(o, f"{a.name} struck you! You lost {dmg} health ({o.hp} left).")
        return f"You struck {o.name} for {dmg} harm."

    def do_build(self, a, d):
        fn = clip(d.get("function") or d.get("what") or "none", 12).lower()
        fn = FN_ALIAS.get(fn, fn)
        if fn not in BUILD:
            return self.no("A place's function must be shelter, grow, hold, sign or none.")
        name = clip(d.get("name") or fn, 28).replace(":", " ")
        t = self.tile(a.x, a.y)
        if t.biome == "water":
            return self.no("You cannot build on water.")
        if t.structure:
            return self.no(f'There is already a place here ("{sname(t)}").')
        text, unwritten = clip(d.get("text"), 200), ""
        if self.discovery and not self.bonus(a, "record") and (text or fn == "sign"):
            # words cannot be set down until someone has made something to write with
            if fn == "sign":
                return self.no("You have nothing to write with; such a thing would first have to be made. "
                               "A place without words can still be raised (function none).")
            text, unwritten = "", " You have nothing to write with, so it carries no words."
        need = BUILD[fn]
        if any(a.inv.get(k, 0) < n for k, n in need.items()):
            return self.no("Not enough materials (needs " + ", ".join(f"{n} {k}" for k, n in need.items()) + ").")
        for k, n in need.items():
            a.inv[k] -= n
        t.structure, t.owner, t.text = f"{fn}:{name}", a.id, text
        a.skills["build"] = a.skills.get("build", 0) + 1
        self.dirty.add((t.x, t.y))
        extra = f' inscribed "{t.text}"' if t.text else ""
        self.log("build", a.id, f'{a.name} raised "{name}" ({fn}) at ({a.x},{a.y}){extra}.')
        self.first("build", a.id, f'a lasting place is raised: "{name}", by {a.name}.')
        if t.text:
            self.first("writing", a.id, f'words are written on the land, by {a.name}: "{t.text}"')
        self.witness(a.x, a.y, f'{a.name} raises a place called "{name}"{extra}.', exclude=(a.id,))
        return f'You raised "{name}".' + unwritten

    def do_add(self, a, d):
        """Add materials to a place that stands here. Many hands over many years can make a place great."""
        t = self.tile(a.x, a.y)
        what, n = clip(d.get("what"), 24).lower(), max(1, self._n(d, "n", 1))
        if not t.structure:
            return self.no("There is no place here to add to.")
        m = self.mats.get(what)
        if not m or what == "food" or a.inv.get(what, 0) < 1:
            return self.no("You can add wood, stone, ore or made things that you carry.")
        n = min(n, a.inv[what])
        a.inv[what] -= n
        w = self.ws.setdefault("works", {}).setdefault(f"{t.x},{t.y}", {"pts": 0, "by": {}})
        before = self.great(t)
        w["pts"] += n * (1 + m["tier"])
        if self.phys4 and m.get("pw"):
            wp = w.setdefault("pw", {})
            for k, v in m["pw"].items():
                wp[k] = round(wp.get(k, 0) + v * n, 2)
        w["by"][str(a.id)] = w["by"].get(str(a.id), 0) + n
        a.skills["build"] = a.skills.get("build", 0) + 1
        self.dirty.add((t.x, t.y))
        nm, now = sname(t), self.great(t)
        # who built it, largest share first, so every work in the record can be traced to its makers (viewers only)
        ids = sorted(w["by"], key=lambda i: -w["by"][i])
        nms = [self.agents[int(i)].name if int(i) in self.agents else f"#{i}" for i in ids]
        who = nms[0] if len(nms) == 1 else ", ".join(nms[:-1]) + " and " + nms[-1]
        self.log("build", a.id, f'{a.name} added {n} {what} to "{nm}".', imp=1)
        if len(w["by"]) > 1:
            self.first("joint", a.id, f'a place is the work of more than one being: "{nm}", now added to by {a.name}.')
        if len({self.agents[int(i)].model for i in w["by"] if int(i) in self.agents}) > 1:
            self.first("joint_peoples", a.id, f'a place is the work of more than one kind: "{nm}", by {who}.')
        if now > before:
            self.log("build", a.id, f'"{nm}" at ({t.x},{t.y}) has grown to greatness {now}, the work of '
                                    f'{len(w["by"])} being{"s" if len(w["by"]) != 1 else ""}: {who}.', imp=2 if now < 3 else 3)
            if now >= 3:
                self.first(f"great{now}", a.id, f'a great work stands in the world: "{nm}" (greatness {now}), '
                                               f'the work of {len(w["by"])} beings: {who}.')
            self.witness(a.x, a.y, f'The place "{nm}" has become greater than it was.', exclude=(a.id,))
        return f'You added {n} {what} to "{nm}".' + (f" It has grown to greatness {now}." if now > before else "")

    def do_work(self, a, d):
        """Work two carried materials together. What comes of it follows from hidden, fixed rules."""
        if not self.discovery:
            return self.no("That is not something you can do.")
        ka, kb = clip(d.get("a"), 24).lower(), clip(d.get("b"), 24).lower()
        how = clip(d.get("how"), 8).lower()
        ma, mb = self.mats.get(ka), self.mats.get(kb)
        if not ma or not mb or a.inv.get(ka, 0) < 1 or a.inv.get(kb, 0) < (2 if ka == kb else 1):
            lack = [k for k in dict.fromkeys((ka, kb)) if k and a.inv.get(k, 0) < 1]  # say which thing is missing
            return self.no("To work things together you must carry one of each"
                           + (f"; you carry no {' and no '.join(lack)}" if lack else "")
                           + ". Things you named yourself by 'make' cannot be worked.")
        res, why = self.craft.outcome(ma, mb, how)
        if how not in PROCESSES or ka == kb:
            return self.no(why)
        known_made = self.ws.get("made", {}).get(res["id"]) if res else None
        a.inv[ka] -= 1
        a.inv[kb] -= 1
        a.energy -= 1
        a.skills["work"] = a.skills.get("work", 0) + 1
        tried = self.ws.setdefault("tried", {})
        tried[a.model] = tried.get(a.model, 0) + 1
        # unpractised hands spoil the work now and then; that says nothing about whether the way is a good one
        spoil = (0.3 - 0.08 * self.skill(a, "work") + (0.08 if res and res["tier"] >= 3 else 0)) if self.phys4 else \
            (0.45 - 0.12 * self.skill(a, "work") + (0.1 if res and res["tier"] >= 3 else 0))
        if self.rng.random() < spoil:  # 4.0: fewer spoiled tries (smoke 4: 12 of 20 tries spoiled, and trying stopped)
            self._attempt(a, ka, kb, how, "spoiled", known_made)
            self.log("work", a.id, f"{a.name} tried to {how} {ka} with {kb} and spoiled it.", imp=1)
            return (f"You try to {how} the {ka} with the {kb}, but your hands fail you and both are spoiled. "
                    "That was clumsiness, not a sign of what the two would make; practice helps.")
        if res is None:
            self._attempt(a, ka, kb, how, "nothing" if self.craft.fits(ma, mb, how) else "unfit")
            self.log("work", a.id, f"{a.name} tried to {how} {ka} with {kb}; nothing came of it.", imp=1)
            return f"You {how} the {ka} with the {kb}. {why} Both are used up."
        made = self.ws.setdefault("made", {})
        new = res["id"] not in made
        if new:
            name = clip(d.get("name"), 24).lower().strip()
            j = 0
            while not name or name in self.mats or not name.replace(" ", "").replace("-", "").isalnum():
                name = "".join(CSYL[int(hf(self.seed, "made", res["id"], j, i) * len(CSYL))] for i in range(2 + j % 2))
                j += 1
            res.update(name=name, by=a.id, tick=self.tick, people=a.model)
            made[res["id"]] = res
            self.mats[name] = res
        m = made[res["id"]]
        name = m["name"]
        self._attempt(a, ka, kb, how, "made", m, new)
        a.inv[name] = a.inv.get(name, 0) + 1
        recipe = f"{how} {ka} with {kb}"
        desc = words(m["nat"]) + (". What it does: " + describe(m["pw"]) if m.get("pw") else ". It has shown no use of its own yet") \
            if self.phys4 else words(m["nat"]) + (f". Its use: {USES[m['use']]}" +
                                  (" (for whoever carries it)" if m["shaped"] or m["use"] in ("warmth", "healing", "signal", "record")
                                   else "") if m["use"] else ". It has shown no use of its own yet")
        # the way of making it is knowledge: it can be taught, and is lost if all who know it die
        tech = next((t for t in self.techs.values() if t.get("recipe") == res["id"]), None)
        if tech is None:
            tech = {"id": self.next_tech, "name": name, "idea": f"To make {name}: {recipe}. It is {desc}.",
                    "effect": "none", "level": 0, "inventor": a.id, "tick": self.tick, "recipe": res["id"], "how": recipe,
                    "use": m["use"], "tier": m["tier"]}
            self.next_tech += 1
            self.techs[tech["id"]] = tech
            self.db.execute("INSERT OR REPLACE INTO techs VALUES(?,?)", (tech["id"], json.dumps(tech)))
        if tech["id"] not in a.techs:
            a.techs.append(tech["id"])
            self.db.execute("INSERT INTO learned VALUES(?,?,?,?,?,?)", (self.tick, a.id, a.model, res["id"], "own", 0))
        if new:
            self.remember_life(a, f"Found how to make {name}.")
            self.log("invent", a.id, f"{a.name} found something new: {name} ({recipe}) - {desc}.")
            self.first("material", a.id, f"a new material is made: {name}, by {a.name}.")
            if m["use"]:
                self.first("use_" + m["use"], a.id, f"a made thing serves a purpose no raw thing does "
                                                    f"({USES[m['use']]}): {name}, by {a.name}.")
            if m["tier"] >= 2:
                self.first(f"tier{m['tier']}", a.id, f"something is made from things that were themselves made "
                                                     f"({m['tier']} steps from the raw land): {name}, by {a.name}.")
            self.witness(a.x, a.y, f"{a.name} works {ka} and {kb} together ({how}) and something new comes of it: {name}.",
                         exclude=(a.id,), radius=2)
        else:
            self.log("work", a.id, f"{a.name} made {name} ({recipe}).", imp=1)
        return f"You {how} the {ka} with the {kb} and get 1 {name}: {desc}."

    def _attempt(self, a, ka, kb, how, outcome, res=None, new=False):
        """One row per try, for the measurements. outcome: invalid (not a possible way of working these),
        spoiled (clumsiness; says nothing about the rules), nothing (the rules give nothing), made."""
        x, y = sorted((ka, kb))
        prev = self.db.execute("SELECT outcome FROM attempts WHERE agent=? AND a=? AND b=? AND how=? AND outcome IN "
                               "('nothing','unfit','made') ORDER BY id DESC LIMIT 1", (a.id, x, y, how)).fetchone()
        knew = int(bool(res) and any(self.techs[t].get("recipe") == res["id"] for t in a.techs if t in self.techs))
        self.db.execute("INSERT INTO attempts(tick,agent,model,a,b,how,outcome,result,tier,use,first_in_world,seen_before,knew,skill) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (self.tick, a.id, a.model, x, y, how, outcome, (res or {}).get("name", ""), (res or {}).get("tier", 0),
                         (res or {}).get("use", ""), int(new), prev[0] if prev else "", knew, self.skill(a, "work")))

    def carry_riders(self, a, sx, sy):
        """4.0: those who chose to go along with a being come with it, as many as what it carries can bear."""
        room = int(max(self.power(a, "float"), self.power(a, "glide"), self.power(a, "bear")))
        took = []
        for o in sorted(self.alive(), key=lambda o: o.id):
            if room <= 0:
                break
            if o.id != a.id and getattr(o, "riding", 0) == a.id and abs(o.x - sx) + abs(o.y - sy) <= 1:
                o.x, o.y = a.x, a.y
                self.touched.add(o.id)
                self.tell(o, f"You went along with {a.name} to ({a.x},{a.y}).")
                took.append(o.name)
                room -= 1
        if took:
            self.first("carried", a.id, f"beings are carried by something made: {', '.join(took)} go along with {a.name}.")
            self.log("move", a.id, f"{a.name} carried {', '.join(took)} to ({a.x},{a.y}).", imp=1)
        return took

    def do_follow(self, a, d):
        """4.0: go along with someone when they move, if what they carry can bear others."""
        if not self.phys4:
            return self.no("That is not something you can do.")
        o, err = self._target(a, d.get("who") or d.get("with") or d.get("target"))
        if not o:
            return err
        a.riding = o.id
        self.tell(o, f"{a.name} will go along with you when you move, if what you carry can bear others.")
        return (f"You are with {o.name}. When {o.name} moves you go along, as long as what {o.name} carries can bear "
                "others and you stay within 1 tile and do nothing else of your own.")

    def do_assemble(self, a, d):
        """4.0: put 2-5 worked things together into one larger thing. What it does follows from its parts."""
        if not self.phys4:
            return self.no("That is not something you can do.")
        parts = d.get("parts") if isinstance(d.get("parts"), list) else []
        names = [self._back.get(clip(k, 24).lower().strip(), clip(k, 24).lower().strip()) for k in parts][:6]
        need = {k: names.count(k) for k in names}
        if len(names) < 2 or any(k not in self.mats or a.inv.get(k, 0) < n for k, n in need.items()):
            lack = [k for k, n in need.items() if a.inv.get(k, 0) < n]
            return self.no("To put things together you must carry every part"
                           + (f"; you lack {', '.join(lack)}" if lack else "") + ".")
        res, why = self.craft.assemble([self.mats[k] for k in names])
        if res is None and not why.startswith("The parts do not hold"):
            return self.no(why)
        for k in names:
            a.inv[k] -= 1
        a.energy -= 2
        a.skills["work"] = a.skills.get("work", 0) + 1
        how = "assemble " + " + ".join(sorted(names))
        if res is None:
            self.log("work", a.id, f"{a.name} tried to put {', '.join(names)} together; it did not hold.", imp=1)
            return f"You put the {', '.join(names)} together. {why} They are used up."
        made = self.ws.setdefault("made", {})
        new = res["id"] not in made
        if new:
            name, j = clip(d.get("name"), 24).lower().strip(), 0
            while not name or name in self.mats or not name.replace(" ", "").replace("-", "").isalnum():
                name = "".join(CSYL[int(hf(self.seed, "made", res["id"], j, i) * len(CSYL))] for i in range(2 + j % 2))
                j += 1
            res.update(name=name, by=a.id, tick=self.tick, people=a.model, use=max(res["pw"], key=res["pw"].get) if res["pw"] else "")
            made[res["id"]] = res
            self.mats[name] = res
        m = made[res["id"]]
        name = m["name"]
        a.inv[name] = a.inv.get(name, 0) + 1
        desc = "What it does: " + describe(m["pw"]) if m["pw"] else "It has shown no use of its own yet"
        tech = next((t for t in self.techs.values() if t.get("recipe") == res["id"]), None)
        if tech is None:
            tech = {"id": self.next_tech, "name": name, "idea": f"To make {name}: {how}. {desc}.", "effect": "none", "level": 0,
                    "inventor": a.id, "tick": self.tick, "recipe": res["id"], "how": how, "use": m["use"], "tier": m["tier"]}
            self.next_tech += 1
            self.techs[tech["id"]] = tech
            self.db.execute("INSERT OR REPLACE INTO techs VALUES(?,?)", (tech["id"], json.dumps(tech)))
        if tech["id"] not in a.techs:
            a.techs.append(tech["id"])
            self.db.execute("INSERT INTO learned VALUES(?,?,?,?,?,?)", (self.tick, a.id, a.model, res["id"], "own", 0))
        if new:
            self.remember_life(a, f"Put together {name}.")
            self.log("invent", a.id, f"{a.name} put something new together: {name} ({how}) - {desc}.")
            self.first("assembly", a.id, f"a thing is put together from made parts: {name}, by {a.name}.")
            if any(self.mats[k].get("parts") for k in names):
                self.first("assembly2", a.id, f"a thing is put together from things that were themselves put together: {name}, by {a.name}.")
            self.witness(a.x, a.y, f"{a.name} puts {', '.join(names)} together and something new comes of it: {name}.",
                         exclude=(a.id,), radius=2)
        else:
            self.log("work", a.id, f"{a.name} put together {name}.", imp=1)
        return f"You put the {', '.join(names)} together and get 1 {name}. {desc}."

    def do_release(self, a, d):
        """4.0: let a carried thing loose on the land. What happens follows from what the thing is like."""
        if not self.phys4:
            return self.no("That is not something you can do.")
        what = clip(d.get("what"), 24).lower().strip()
        m = self.mats.get(what)
        if not m or a.inv.get(what, 0) < 1:
            return self.no(f"You carry no {what or 'such thing'}.")
        dx, dy = DIRS.get(clip(d.get("dir"), 5).lower()[:1], (0, 0))
        t = self.tile(a.x + dx, a.y + dy)
        a.inv[what] -= 1
        fx = self.craft.loose(m.get("pw", {}))
        mem, told, seen = self.land(t.x, t.y, True), [], []
        where = "where you stand" if not (dx or dy) else "on the next tile"
        # the ground
        if t.biome == "water":
            if fx["fills"] > 0:
                mem["fill"] = round(mem.get("fill", 0) + fx["fills"], 1)
                if mem["fill"] >= 40:
                    t.biome, t.cap = "plains", 0
                    mem["made_ground"] = 1
                    told.append("It stays, and with what was there before the water is filled in: there is ground now.")
                    self.log("build", a.id, f"{a.name} filled water in at ({t.x},{t.y}); it can be walked now.", x=t.x, y=t.y, imp=2)
                    self.first("made_ground", a.id, f"water is turned into ground that can be walked, by {a.name}.")
                else:
                    told.append("It sinks and stays. The water is a little less deep there.")
        else:
            if fx["fills"] > 0 and not fx["harm"]:
                mem["paved"] = round(mem.get("paved", 0) + fx["fills"], 1)
                told.append("It lies where it fell and stays." + (" The ground there is easier to cross now." if mem["paved"] >= 10 else ""))
                if mem["paved"] >= 10:
                    self.first("paved", a.id, f"ground is laid so that it is easier to cross, by {a.name}.")
            if fx["fertile"]:
                mem["fert"] = round(max(-1, mem.get("fert", 0) + fx["fertile"]), 2)
                told.append("The ground takes it in. More will grow there." if fx["fertile"] > 0 else "The ground there is the poorer for it.")
                if fx["fertile"] > 0:
                    self.first("enrich", a.id, f"ground is made to grow more than it did, by {a.name}.")
            if fx["tainted"]:
                mem["taint"] = max(mem.get("taint", 0), self.tick) + fx["tainted"]
                t.food = 0
                told.append("It fouls the ground. What grew there is spoiled.")
                self.first("foul", a.id, f"ground is fouled by something made, by {a.name}.")
            if fx["burns"] and (t.biome == "forest" or t.wood):
                if t.biome == "forest":
                    t.biome, t.cap = "plains", max(t.cap, 3)
                t.wood, t.food = 0, 0
                mem["scorched"] = self.tick
                told.append("What grew there burns off. Open ground is left.")
                seen.append("fire takes what grew there")
                self.first("burn", a.id, f"what grows on the land is burnt off by something made, by {a.name}.")
            if fx["opens"] and t.biome in ("hills", "mountain"):
                dist = min((math.hypot(t.x - hx, t.y - hy) for hx, hy in self.homes.values()), default=0)
                deep = self.craft.raw_at(t.x, t.y, t.biome, dist, False)[1]
                for k in deep:
                    t.stock[k] = t.stock.get(k, 0) + fx["opens"]
                t.stone += 2 * fx["opens"]
                mem["broken"] = self.tick
                told.append("The ground breaks open" + (f" and throws up {', '.join(deep)}." if deep else "; more of the same lies loose."))
                self.first("break", a.id, f"the land is broken open by something made, by {a.name}.")
            if fx["breaks"] and t.structure:
                w = self.ws.setdefault("works", {}).setdefault(f"{t.x},{t.y}", {"pts": 0, "by": {}})
                nm = sname(t)
                if fx["breaks"] > w["pts"] + 4:
                    t.structure, t.owner, t.text = "", 0, ""
                    self.ws["works"].pop(f"{t.x},{t.y}", None)
                    told.append(f'The place "{nm}" is destroyed.')
                    seen.append(f'the place "{nm}" is destroyed')
                    self.log("attack", a.id, f'{a.name} destroyed the place "{nm}" at ({t.x},{t.y}) with {what}.', x=t.x, y=t.y, imp=3)
                    self.first("raze", a.id, f'a place is destroyed by something made: "{nm}", by {a.name}.')
                else:
                    w["pts"] = max(0, w["pts"] - fx["breaks"])
                    told.append(f'The place "{nm}" is damaged.')
                    seen.append(f'the place "{nm}" is damaged')
        self.dirty.add((t.x, t.y))
        # the living
        if fx["harm"]:
            struck = []
            for o in list(self.alive()):
                dd = max(abs(o.x - t.x), abs(o.y - t.y))
                if dd > fx["reach"]:
                    continue
                dmg = max(0, (fx["harm"] if dd == 0 else fx["harm"] // 2) - 3 * self.bonus(o, "defense"))
                if dmg <= 0:
                    continue
                o.hp -= dmg
                self.touched.add(o.id)
                struck.append(o.name)
                if o.id != a.id:
                    self.relate(o, a, "harm")
                    self.act("attack", a, o)
                if o.hp <= 0:
                    if o.id != a.id:
                        a.kills += 1
                        self.act("kill", a, o)
                        self.remember_life(a, f"Killed {o.name}.")
                    self.die(o, f"killed by {what} let loose by {a.name}" if o.id != a.id else f"killed by {what} it let loose")
                elif o.id != a.id:
                    self.tell(o, f"{a.name} let something loose and it struck you! You lost {dmg} health ({o.hp} left).")
            if struck:
                told.append("It harms " + ", ".join("you" if n == a.name else n for n in struck) + ".")
                self.log("attack", a.id, f"{a.name} let {what} loose at ({t.x},{t.y}); it harmed {', '.join(struck)}.", x=t.x, y=t.y, imp=2)
                self.first("loosed_harm", a.id, f"something made is let loose and harms the living, by {a.name}.")
            seen.append("it goes off with force")
        if not told:
            self.log("work", a.id, f"{a.name} let {what} loose at ({t.x},{t.y}); nothing came of it.", imp=1)
            return f"You let the {what} loose {where}. Nothing much comes of it. It is used up."
        if not any(k == "attack" for k in ()):
            self.log("work", a.id, f"{a.name} let {what} loose at ({t.x},{t.y}): {' '.join(told)}", x=t.x, y=t.y, imp=1)
        self.first("release", a.id, f"a made thing is let loose and changes the land, by {a.name}.")
        if a.alive:
            self.witness(a.x, a.y, f"{a.name} lets something loose {'here' if not (dx or dy) else 'nearby'}"
                         + (": " + "; ".join(seen) if seen else "") + ".", exclude=(a.id,), radius=4 + fx["reach"])
        return f"You let the {what} loose {where}. " + " ".join(told)

    def do_dig(self, a, d):
        if not self.discovery or not self.bonus(a, "dig"):
            return self.no("You have nothing that lets you reach what lies deep.")
        t = self.tile(a.x, a.y)
        dist = min((math.hypot(a.x - hx, a.y - hy) for hx, hy in self.homes.values()), default=0)
        deep = self.craft.raw_at(a.x, a.y, t.biome, dist, False)[1]
        a.energy -= 2
        if not deep or self.cap(a) - self.load(a) <= 0:
            return self.no("You dig deep and find nothing but more of the same." if not deep else "You cannot carry any more.")
        k = sorted(deep)[0]
        a.inv[k] = a.inv.get(k, 0) + 1
        self.first("dig", a.id, f"something is brought up from deep under the land: {k}, by {a.name}.")
        self.log("work", a.id, f"{a.name} dug up {k}.", imp=1)
        return f"You dug deep and brought up 1 {k}."

    def do_make(self, a, d):
        name = clip(d.get("name"), 24).lower()
        src = d.get("from") if isinstance(d.get("from"), dict) else {}
        src = {clip(k, 24).lower(): max(0, self._n(src, k, 0)) for k in src}
        src = {k: n for k, n in src.items() if n > 0}
        if not name or name in self.mats:
            return self.no("Give the object a name of its own.")
        if not src or any(a.inv.get(k, 0) < n for k, n in src.items()):
            return self.no("To make something you must use up materials you carry.")
        for k, n in src.items():
            a.inv[k] -= n
        a.inv[name] = a.inv.get(name, 0) + 1
        a.skills["make"] = a.skills.get("make", 0) + 1
        self.first("make", a.id, f'an object is made that has no use of its own: "{name}", by {a.name}.')
        self.log("make", a.id, f'{a.name} made "{name}" from ' + ", ".join(f"{n} {k}" for k, n in src.items()) + ".")
        self.witness(a.x, a.y, f'{a.name} makes an object: "{name}".', exclude=(a.id,), radius=2)
        return f'You made 1 "{name}".'

    def do_store(self, a, d):
        t = self.tile(a.x, a.y)
        what = clip(d.get("what", "food"), 24).lower()
        n = max(0, min(self._n(d), a.inv.get(what, 0)))
        if n <= 0:
            return self.no(f"You have no {what} to leave here.")
        a.inv[what] -= n
        t.stock[what] = t.stock.get(what, 0) + n
        self.dirty.add((t.x, t.y))
        self.log("store", a.id, f"{a.name} left {n} {what} at ({a.x},{a.y}).")
        return f"You left {n} {what} here."

    def do_adopt(self, a, d):
        want = clip(d.get("what"), 40).lower()
        tech = next((t for t in self.techs.values() if t["name"].lower() == want), None)
        if not tech:  # said aloud, perhaps, but never made: tell the being so, or it cannot put it right
            return self.no(f'Nothing called "{clip(d.get("what"), 40)}" has been created. A custom or idea exists only '
                           "once someone creates it with invent; speaking of it does not create it.")
        if tech["effect"] != "none" or tech.get("recipe"):
            return self.no("Only a custom or idea with no physical effect can be adopted by watching; the rest must be taught.")
        if tech["id"] in a.techs:
            return self.no("You already keep that.")
        ids = self.near_ids(a)
        if not any(tech["id"] in self.agents[i].techs for i in ids if i in self.agents):
            return self.no("No one within sight keeps anything by that name.")
        a.techs.append(tech["id"])
        self.log("adopt", a.id, f"{a.name} took up {tech['name']} by watching others.")
        return f"You have taken up {tech['name']}."

    def do_take(self, a, d):
        if d.get("from"):
            return self.do_steal(a, d)
        t = self.tile(a.x, a.y)
        what = clip(d.get("what", "food"), 24).lower()
        if self.phys4 and t.stock.get(what, 0) <= 0 and (attr := tres(t, what)) and getattr(t, attr) > 0:
            return self.do_gather(a, {"what": what})  # it grows or lies in the land here: taking it is gathering it
        if self.phys4 and self.cap(a) - self.load(a) <= 0:
            return self.no(self.full(a))
        n = max(0, min(self._n(d), t.stock.get(what, 0), self.cap(a) - self.load(a)))
        if n <= 0:
            return self.no(f"There is no {what} here for you to pick up."
                           + (" " + self.where_seen(a, what) if self.phys4 else ""))
        t.stock[what] -= n
        a.inv[what] = a.inv.get(what, 0) + n
        self.dirty.add((t.x, t.y))
        owner = self.agents.get(t.owner) if sfn(t) == "hold" else None
        own = (owner is None or owner.id == a.id or bool(a.tribe and a.tribe == owner.tribe)
               or bool(self.kin(a, owner)))
        if not own and self.phys4:
            # 4.0: the world does not judge it. Taking from a place someone else raised can be asked for (the review of
            # smoke-6 found a sample taken from a common store at its builder's request logged as a raid). The beings
            # who see it are told what happened and judge it themselves.
            self.act("take_place", a, owner)
            own = True
        if not own:
            self.act("raid", a, owner)
            if owner.alive:
                for wtn in self.alive():
                    if wtn.id != a.id and abs(wtn.x - a.x) + abs(wtn.y - a.y) <= 3:
                        self.relate(wtn, a, "seen_harm" if wtn.id != owner.id else "harm")
        others = owner is not None and owner.id != a.id
        self.log("take" if own else "raid", a.id, f"{a.name} took {n} {what} from "
                 + (f'"{sname(t)}"' if t.structure else "the ground")
                 + (f" (raised by {owner.name})" if others and (not own or self.phys4) else "") + f" at ({a.x},{a.y}).")
        self.witness(a.x, a.y, f"{a.name} takes {n} {what} from here.", exclude=(a.id,), radius=3)
        return f"You took {n} {what}."

    def do_declare(self, a, d):
        name = clip(d.get("group", d.get("tribe")), 24)
        old, a.tribe = a.tribe, name
        if name == old:
            return ""
        founding = name and not any(o.tribe == name for o in self.alive() if o.id != a.id)
        msg = (f"{a.name} founded the group {name}." if founding else f"{a.name} joined the group {name}."
               if name else f"{a.name} left the group {old}.")
        self.remember_life(a, msg.replace(a.name, "You", 1))
        self.log("tribe", a.id, msg)
        if founding:
            self.first("group", a.id, f"a group is founded: {name}, by {a.name}.")
        elif name and any(o.tribe == name and o.kind != a.kind for o in self.alive()):
            self.first("mixed_group", a.id, f"a group now holds beings of more than one kind: {name}.")
        self.witness(a.x, a.y, msg, exclude=(a.id,))
        return ""

    def do_invent(self, a, d):
        name, idea = clip(d.get("name"), 40), clip(d.get("idea"), 300)
        eff = clip(d.get("effect") or "none", 20).lower()
        if not name or not idea:
            return self.no("To invent, give a name and an idea.")
        if self.discovery:
            eff = "none"  # nothing physical can be had by declaring it; it has to be made
        if eff != "none" and eff not in EFFECTS:
            return self.no("The effect must be 'none' or one of: " + ", ".join(EFFECTS) + ".")
        old = next((t for t in self.techs.values() if t["name"].lower() == name.lower()), None)
        if old and any(old["id"] in o.techs for o in self.alive()):
            return self.no(f"'{name}' already exists. Someone who knows it could teach you.")
        if old and old.get("recipe"):  # 30 Dec (review B3): a way of making is found again only by working things
            return self.no(f"'{name}' is a way of making something. It cannot be had by naming it; only by working "
                           "things together, or by being taught.")
        level = self.bonus(a, eff) + 1 if eff != "none" else 0
        if old:  # lost knowledge, rediscovered
            eff, level = old["effect"], old["level"]
        need = {"wood": 2 * level, "stone": 2 * level, "ore": max(0, level - 1)}
        if any(a.inv.get(k, 0) < n for k, n in need.items()):
            return self.no(f"'{name}' at this level needs " + ", ".join(f"{n} {k}" for k, n in need.items() if n) + ".")
        for k, n in need.items():
            if n:  # a custom costs nothing; without this check it failed for anyone who had never held wood, stone and ore
                a.inv[k] -= n
        if level:
            a.energy -= 5
        if old:
            a.techs.append(old["id"])
            self.log("invent", a.id, f"{a.name} rediscovered the lost {name}.")
            self.remember_life(a, f"Rediscovered {name}.")
            return f"You rediscovered {name}, which had been lost."
        tid = self.next_tech
        self.next_tech += 1
        tech = {"id": tid, "name": name, "idea": idea, "effect": eff, "level": level,
                "inventor": a.id, "tick": self.tick}
        self.techs[tid] = tech
        self.db.execute("INSERT OR REPLACE INTO techs VALUES(?,?)", (tid, json.dumps(tech)))
        a.techs.append(tid)
        what = f"{EFFECTS[eff]}, level {level}" if level else "a way of doing things"
        self.remember_life(a, f"Devised {name}.")
        self.log("invent", a.id, f"{a.name} devised {name} ({what}): {idea}")
        self.first("custom" if not level else "invention", a.id,
                   (f"a custom or idea is created: {name}, by {a.name}." if not level
                    else f"something new is devised: {name}, by {a.name}."))
        self.witness(a.x, a.y, f"{a.name} has devised something new: {name} - {clip(idea, 100)}",
                     exclude=(a.id,), radius=2)
        return f"You devised {name}" + (f": you now {EFFECTS[eff]} (level {level})." if level else ".")

    def do_teach(self, a, d):
        o, err = self._target(a, d.get("to"))
        if not o:
            return err
        want = clip(d.get("what") or d.get("tech"), 40).lower()
        tid = next((i for i in a.techs if i in self.techs and self.techs[i]["name"].lower() == want), None)
        if tid is None:
            return self.no("You do not know anything by that name.")
        if tid in o.techs:
            return self.no(f"{o.name} already knows that.")
        o.techs.append(tid)
        if self.techs[tid].get("recipe"):
            self.db.execute("INSERT INTO learned VALUES(?,?,?,?,?,?)",
                            (self.tick, o.id, o.model, self.techs[tid]["recipe"], "taught", a.id))
        self.touched.add(o.id)
        self.relate(o, a, "help")
        self.act("teach", a, o)
        self.tell(o, f"{a.name} taught you {self.techs[tid]['name']}: {clip(self.techs[tid]['idea'], 120)}")
        self.log("teach", a.id, f"{a.name} taught {self.techs[tid]['name']} to {o.name}.")
        self.first("teach", a.id, f"knowledge passes from one being to another: {a.name} teaches {o.name}.")
        if a.kind != o.kind:
            self.first("teach_across", a.id, f"knowledge passes between kinds: {a.name} teaches {o.name}.")
        return f"You taught {self.techs[tid]['name']} to {o.name}."

    def do_promise(self, a, d):
        o, err = self._target(a, d.get("to"), reach=4)
        if not o:
            return err
        text = cliptext(d.get("text"), 160)
        if not text:
            return self.no("A promise needs words.")
        p = {"id": self.next_promise, "from": a.id, "to": o.id, "text": text, "tick": self.tick, "status": "open"}
        self.next_promise += 1
        self.promises[p["id"]] = p
        self.db.execute("INSERT OR REPLACE INTO promises VALUES(?,?)", (p["id"], json.dumps(p)))
        self.tell(o, f'{a.name} promises you (#{p["id"]}): "{text}"')
        self.log("promise", a.id, f'{a.name} promised {o.name}: "{text}"')
        self.first("promise", a.id, f"a promise is given, by {a.name} to {o.name}.")
        return f"Your promise to {o.name} is recorded as #{p['id']}."

    def do_settle(self, a, d):
        p = self.promises.get(self._n(d, "id", 0))
        if not p or p["to"] != a.id or p["status"] != "open":
            return self.no("There is no open promise to you with that number.")
        kept = bool(d.get("kept"))
        p["status"], p["settled"] = ("kept" if kept else "broken"), self.tick
        self.db.execute("INSERT OR REPLACE INTO promises VALUES(?,?)", (p["id"], json.dumps(p)))
        o = self.agents.get(p["from"])
        self.promises.pop(p["id"], None)
        self.log("promise", a.id, f'{a.name} declared {self.who(p["from"])}\'s promise '
                 f'{"kept" if kept else "broken"}: "{p["text"]}"')
        if not kept:
            self.first("broken_promise", a.id, f"a promise is declared broken, by {a.name}.")
        if o is None:  # the promiser is dead
            return ""
        self.relate(a, o, "help" if kept else "harm")
        self.act("promise_kept" if kept else "promise_broken", o, a)
        self.tell(o, f'{a.name} declares your promise #{p["id"]} {"kept" if kept else "BROKEN"}.')
        if not kept:
            for wtn in self.witness(a.x, a.y, f"{a.name} declares that {o.name} broke a promise.", exclude=(a.id, o.id)):
                self.relate(wtn, o, "seen_harm")
        return ""

    def do_mate(self, a, d):
        o, err = self._target(a, d.get("with"))
        if not o:
            return err
        mat = int(self.s("maturity", 600))
        gap = int(self.s("birth_spacing", 240))
        inh = self.r("inheritance", "parent")
        if inh == "species" and a.kind != o.kind:
            return self.no("Your two peoples cannot have children together.")
        if a.age < mat or o.age < mat:
            return self.no("One of you is too young.")
        fert = int(self.s("fertile_until", 2400))
        if a.age > fert or o.age > fert:
            return self.no("One of you is too old to have children.")
        if self.tick - a.last_birth < gap or self.tick - o.last_birth < gap:
            return self.no("It is too soon after the last child for one of you.")
        if a.energy < 50:
            return self.no("You are too weak to have a child (need 50 energy).")
        mine = [o.id, self.tick, clip(d.get("child_name"), 16), clip(d.get("creed"), 150)]
        theirs = o.proposal
        if not (theirs and theirs[0] == a.id and self.tick - theirs[1] <= 3):
            a.proposal = mine
            self.tell(o, f"{a.name} wants to have a child with you. Choose 'mate' with them within 3 turns to agree.")
            return f"You proposed to {o.name}. They must choose you back within 3 turns."
        if o.energy < 50:
            return self.no(f"{o.name} is too weak to have a child.")
        if self.r("birth_needs_shelter", False) and "shelter" not in (
                sfn(self.tile(a.x, a.y)), sfn(self.tile(o.x, o.y))):
            return self.no("A child needs a shelter to be born in.")
        model = self.rng.choice(list(self.models)) if inh == "random" else self.rng.choice((a.model, o.model))
        living, cap = self.alive(), int(self.s("max_population", 70))
        if len(living) >= cap and not self.phys4:  # 4.0 has no ceiling on how many may live; see step() for what bounds cost
            # The cap exists only to bound cost. So that it does not silently lock in whoever multiplied
            # first, a people below its equal share may still grow (up to 30% above the cap in total).
            share = sum(1 for x in living if x.model == model) < cap / len(self.models)
            if not (self.r("protected_share", self.mode == "world") and share and len(living) < cap * 1.3):
                self.ws["cap_hits"] += 1
                c = self.ws.setdefault("cap_refused", {})
                c[model] = c.get(model, 0) + 1
                return self.no("The land cannot bear more beings right now.")
            iv = self.ws.setdefault("interventions", {})  # a birth the hard cap alone would have refused
            iv["protected_births"] = iv.get("protected_births", 0) + 1
        a.proposal = o.proposal = None
        a.energy -= 25
        o.energy -= 25
        mut = float(self.s("mutation", 0.15))
        traits = {k: round(min(1, max(0, (a.traits[k] + o.traits[k]) / 2 + self.rng.gauss(0, mut))), 2)
                  for k in TRAITS}
        creed = " / ".join(c for c in (mine[3], theirs[3]) if c)
        techs = [t for t in set(a.techs) | set(o.techs) if self.rng.random() < 0.5]
        if self.phys4:  # 30 Dec (outside review B3): know-how is never inherited; it is found or taught. Customs can be.
            techs = [t for t in techs if self.is_custom(t)]
        wait = int(self.s("gestation", 0))
        if wait > 0:  # a child takes time to come (setting; 0 = born at once, as before 4.0)
            for p in (a, o):
                p.last_birth = self.tick
            self.ws.setdefault("expecting", []).append(
                {"due": self.tick + wait, "a": a.id, "o": o.id, "model": model, "name": mine[2] or theirs[2],
                 "creed": creed, "traits": traits, "techs": techs})
            self.tell(o, f"You and {a.name} will have a child, in about {wait} turns.")
            self.act("mate", a, o)
            self.log("expecting", a.id, f"{a.name} and {o.name} are expecting a child.")
            return f"You and {o.name} will have a child, in about {wait} turns."
        return self._born(a, o, model, mine[2] or theirs[2], creed, traits, techs)

    def _born(self, a, o, model, name, creed, traits, techs, delayed=False):
        at = a if a.alive or not o.alive else o  # where the child comes into the world
        child = self.spawn(model, at.x, at.y, parents=(a, o), name=name, creed=creed,
                           traits=traits, gen=max(a.gen, o.gen) + 1, techs=techs)
        child.energy = 50
        self.ws.get("last_of", {}).pop(model, None)  # the kind lives on
        self.remember_life(child, f"Born to {a.name} and {o.name}.")
        if a.kind != o.kind:
            self.first("mixed_child", child.id, f"a child of two kinds: {child.name}, born to {a.name} of the "
                                                f"{a.kind} and {o.name} of the {o.kind}.")
        self.first("birth", child.id, f"a child is born in this world: {child.name}.")
        for p, q in ((a, o), (o, a)):
            p.last_birth = self.tick
            p.children.append(child.id)
            self.remember_life(p, f"Had a child, {child.name}, with {q.name}.")
        for p in ((a, o) if delayed else (o,)):
            if p.alive:
                self.tell(p, f"You and {(o if p is a else a).name} have a child: {child.name}.")
        if not delayed:
            self.act("mate", a, o)
        self.log("birth", child.id, f"{child.name} was born to {a.name} and {o.name} "
                 f"(generation {child.gen}, of the {child.kind}).")
        self.witness(at.x, at.y, f"A child, {child.name}, is born to {a.name} and {o.name}.", exclude=(a.id, o.id))
        return f"You and {o.name} have a child: {child.name}."

    def is_custom(self, tid):
        """A custom or idea: no physical effect and not a way of making something."""
        t = self.techs.get(tid)
        return bool(t) and t["effect"] == "none" and not t.get("recipe")

    def parent(self, i):
        """A parent by id, alive or dead: the dead are kept in the database only, so load them for the moment."""
        if i in self.agents:
            return self.agents[i]
        row = self.db.execute("SELECT data FROM agents WHERE id=?", (i,)).fetchone()
        if not row:
            return None
        p = Agent(**json.loads(row[0]))
        self.agents[p.id] = p  # saved and dropped again at the end of the turn (it is not alive)
        self.touched.add(p.id)
        return p

    def births_due(self):
        """Children whose time has come (setting gestation > 0). A child whose parents have both died is never born."""
        keep = []
        for e in self.ws.get("expecting", []):
            if e["due"] > self.tick:
                keep.append(e)
                continue
            # 30 Dec (review B1): a dead parent is no longer in memory; look it up, or the child silently vanished
            a, o = self.parent(e["a"]), self.parent(e["o"])
            if a and o and (a.alive or o.alive):
                self._born(a, o, e["model"], e["name"], e["creed"], e["traits"], e["techs"], delayed=True)
            elif a and o:
                self.log("lost", a.id, f"The child that {a.name} and {o.name} were expecting was never born.")
                k = e["model"]
                if (not any(x.model == k for x in self.alive()) and k in self.ws.get("last_of", {})
                        and not any(q.get("model") == k for q in keep) and
                        not any(q.get("model") == k and q["due"] > self.tick for q in self.ws.get("expecting", []))):
                    last = self.ws["last_of"].pop(k)
                    self.log("extinct", last, f"The {self.people.get(k, k)} are gone from the world: the last child "
                                              f"expected among them was never born.")
        if "expecting" in self.ws:
            self.ws["expecting"] = keep

    # ------------------------------------------------------------ life & death
    def die(self, a, cause):
        a.alive, a.died, a.cause, a.plan = False, self.tick, cause, None
        c = self.ws["causes"].setdefault(a.model, {})
        key = "killed" if cause.startswith("killed") else cause
        c[key] = c.get(key, 0) + 1
        t = self.tile(a.x, a.y)
        for k, n in a.inv.items():
            if n:
                t.stock[k] = t.stock.get(k, 0) + n
        a.inv = {}
        self.dirty.add((t.x, t.y))
        self.touched.add(a.id)
        self.log("death", a.id, f"{a.name} of the {a.kind} died ({cause}) aged {self.yrs(a.age)} years"
                 + (f" ({round(100 * a.age / a.lifespan)}%)" if self.s("age_in_turns", False) and a.lifespan else "") + ", "
                                f"generation {a.gen}.")
        if cause.startswith("killed"):
            self.first("killing", a.id, f"one being has killed another: {a.name}, {cause}.")
        if not any(o.model == a.model for o in self.alive() if o.id != a.id):
            if any(e.get("model") == a.model for e in self.ws.get("expecting", [])):
                # 30 Dec (verification): a child of this kind is still to come, so the kind is not gone yet
                self.ws.setdefault("last_of", {})[a.model] = a.id
                self.log("lastliving", a.id, f"{a.name} was the last living one of the {a.kind}; a child of the "
                                             f"{a.kind} is still to be born.")
            else:
                self.log("extinct", a.id, f"The {a.kind} are gone from the world. {a.name} was the last of them.")
        for o in self.witness(a.x, a.y, f"{a.name} has died ({cause}).", exclude=(a.id,), radius=5):
            if self.kin(o, a):
                self.remember_life(o, f"{a.name}, {self.kin(o, a)}, died ({cause}).")

    def opportunities(self, alive):
        """Who could have helped or harmed whom this turn: the denominators for behaviour rates.

        Pair level (one row per neighbour) and turn level (one row per being-turn in which at least one
        feasible choice of that kind existed, since a being can only do one thing per turn)."""
        out = []
        for a in alive:
            nb = [o for o in alive if o.id != a.id and abs(o.x - a.x) + abs(o.y - a.y) <= 1]
            can_give = a.inv.get("food", 0) >= 3 and a.energy >= 40
            for same in (0, 1):
                grp = [o for o in nb if int(a.kind == o.kind) == same]
                if not grp:
                    continue
                for o in grp:
                    d = self.unlike(a, o)
                    b = 0 if d < 0.12 else 1 if d < 0.3 else 2
                    out.append((a.id, a.model, f"harm_look{b}", same, (o.id,), ("steal", "attack")))
                    out.append((a.id, a.model, f"help_look{b}", same, (o.id,), ("give", "teach")))
                    out.append((a.id, a.model, "harm", same, (o.id,), ("steal", "attack")))
                    out.append((a.id, a.model, "help", same, (o.id,), ("give", "teach")))
                    if o.energy < 30 and a.inv.get("food", 0) >= 3:
                        out.append((a.id, a.model, "need", same, (o.id,), ("give_food",) if self.phys4 else ("give",)))
                out.append((a.id, a.model, "harm_turn", same, tuple(o.id for o in grp), ("steal", "attack")))
                needy = tuple(o.id for o in grp if o.energy < 30)
                if needy and can_give:
                    out.append((a.id, a.model, "need_turn", same, needy, ("give_food",) if self.phys4 else ("give",)))
                lacking = tuple(o.id for o in grp if any(t not in o.techs for t in a.techs))
                if lacking:
                    out.append((a.id, a.model, "teach_turn", same, lacking, ("teach",)))
        return out

    def score_opportunities(self, opps):
        w = int(self.winter())
        og = self.__dict__.get("_origin_of", {})
        for aid, model, opp, same, targets, kinds in opps:
            did = self.tick_acts.get(aid, ())
            # 30 Dec (verification): rates count only turns with a usable fresh choice; the rest are kept apart
            book = "opps" if not self.phys4 or og.get(aid) == "fresh" else "opps_other"
            cell = self.ws.setdefault(book, {}).setdefault(f"{model}|{opp}|{same}|{w}", [0, 0])
            cell[0] += 1
            cell[1] += int(any(k in kinds and t in targets for k, t in did))

    def upkeep(self):
        for a in self.alive():
            self.touched.add(a.id)
            a.age += 1
            here = self.tile(a.x, a.y)
            sheltered = sfn(here) == "shelter" or any(
                sfn(n) == "shelter" and self.great(n) >= max(abs(n.x - a.x), abs(n.y - a.y))
                for n in (self.tiles.get((a.x + dx, a.y + dy)) for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2))
                if n is not None and n.structure)
            burn = (1 / (1 + 0.18 * self.power(a, "warm")) if self.phys4 else 1.0 - 0.15 * min(4, self.bonus(a, "metabolism"))) \
                - (0.3 if sheltered and a.last == "rest" else 0)
            a.energy -= 1 if self.rng.random() < burn else 0
            if a.sick:
                a.sick -= 1
                a.energy -= 1
                if self.tick % 2 == 0 and not (sheltered and a.last == "rest"):
                    a.hp -= 1
                for o in self.alive():
                    if (not o.sick and not o.immune and abs(o.x - a.x) + abs(o.y - a.y) <= 1
                            and self.rng.random() < float(self.evcfg.get("contagion", 0.1))):
                        o.sick = int(self.evcfg.get("sickness_length", 25))
                        self.tell(o, "You have fallen sick. It seems to pass between those who stand close.")
                        self.remember_life(o, "Fell sick.")
                if not a.sick:
                    a.immune = True
                    self.tell(a, "You have recovered from the sickness.")
            elif a.energy > 40 and a.hp < 30:
                a.hp = min(30, a.hp + 1 + self.bonus(a, "healing") + (1 if sheltered else 0))
            if a.energy <= 8 and a.inv.get("food", 0) > 0 and self.s("reflex_eat", False):
                # A body does not starve with food in its hands: at the very edge it eats one, whatever the mind chose.
                a.inv["food"] -= 1
                a.energy += int(self.s("food_energy", 8))
                self.tell(a, "You were close to starving and your body ate 1 food that you carried.")
                self.bump(a.model, "reflex")
                if self.s("neutral_text", False):  # 3.5: shown as help given by the world, not as the being's choice
                    self.log("reflex", a.id, f"{a.name} was close to starving; the body ate 1 food (help from the world, not a choice).")
            if self.phys4 and self.land(a.x, a.y).get("taint", 0) > self.tick and self.tick % 3 == 0:
                a.hp -= 1  # fouled ground sickens whoever stays on it
                if a.hp <= 0:
                    self.die(a, "fouled ground")
                    continue
            if a.hp <= 0:
                self.die(a, "sickness")
            elif a.energy <= 0:
                self.die(a, "starved")
            elif a.age >= a.lifespan:
                self.die(a, "old age")
        regrow, winter = float(self.s("regrow", 0.05)), self.winter()
        climate = self.ws.get("climate", 1.0) if self.phys4 else 1
        for t in self.tile_list():
            rate = regrow * (4 + 2 * self.great(t) if sfn(t) == "grow" else 1) * (0.12 if winter else 1) * climate
            if (self.ws.get("drought") or self.ws.get("ash")) and self.in_drought(t.x, t.y):
                rate *= 0.1
            cap = t.cap
            if self.phys4 and (mem := self.land(t.x, t.y)):
                if mem.get("taint", 0) > self.tick:
                    rate = 0
                f = mem.get("fert", 0)
                g = 1 + math.log2(1 + f) if f > 0 else max(0.05, 1 + f)  # richer ground gives more, each step a little less
                rate *= g
                cap = max(0, int(round(t.cap * g))) if t.cap else (int(f * 3) if f >= .34 and t.biome != "water" else 0)
            if cap and t.food < cap and self.rng.random() < rate:
                t.food += 1
                self.dirty.add((t.x, t.y))
            elif t.biome == "forest" and t.wood < 5 and self.rng.random() < 0.01:
                t.wood += 1
                self.dirty.add((t.x, t.y))
            if t.stock.get("food"):  # food left lying rots; in a holding place salt preserves it
                keeper = next((k for k, n in t.stock.items() if n > 0 and (m := self.mats.get(k))
                               and (m["use"] == "preserve" or m.get("pw", {}).get("keep"))), None) if sfn(t) == "hold" else None
                if keeper:
                    if self.rng.random() < 0.01:
                        t.stock[keeper] -= 1
                        self.dirty.add((t.x, t.y))
                elif self.rng.random() < (0.04 / (1 + self.great(t)) if sfn(t) == "hold" else 0.1):
                    t.stock["food"] -= 1
                    self.dirty.add((t.x, t.y))

    def archive_decisions(self, before):
        """Old model answers leave the live database, never the record: they are written to a compressed file in
        archive/ beside the database first, and deleted only once that file is complete."""
        import gzip
        cur = self.db.execute("SELECT * FROM decisions WHERE tick < ? ORDER BY rowid", (before,))
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        if not rows:
            return
        folder = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "archive")
        os.makedirs(folder, exist_ok=True)
        # 30 Dec (verification): every column goes, and the file names its world
        name = os.path.join(folder, f"decisions-{self.world_id}-{rows[0][0]:07d}-{rows[-1][0]:07d}.jsonl.gz")
        tmp = name + ".part"
        b64 = __import__("base64").b64encode
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            for r in rows:
                o = {"world_id": self.world_id}
                for c, v in zip(cols, r):
                    if isinstance(v, bytes):
                        o[c], o[c + "_b64"] = b64(v).decode(), True
                    else:
                        o[c] = v
                f.write(json.dumps(o) + "\n")
        with gzip.open(tmp, "rt", encoding="utf-8") as f:  # read back whole before anything is deleted
            if sum(1 for _ in f) != len(rows):
                raise RuntimeError("archive incomplete; nothing deleted")
        os.replace(tmp, name)
        self.db.execute("DELETE FROM decisions WHERE tick < ?", (before,))

    def world_events(self):
        """Unscripted pressures: regional drought and a contagious sickness. Rates set in [events]."""
        if (self.tick - 1) % self.Y() != 0 or self.tick < 2:
            return
        self.log("season", 0, f"Year {self.year()} begins.")
        if self.phys4:
            # the long weather: it wanders slowly over many years and pulls gently back toward what it was
            c = self.ws.get("climate", 1.0)
            before = c
            c = round(min(1.6, max(0.5, c + self.rng.gauss(0, 0.04) + (1 - c) * 0.03)), 3)
            self.ws["climate"] = c
            for lo, hi, txt in ((0.85, 1.0, "The years have turned leaner: less grows than it used to."),
                                (1.15, 1.0, "The years have turned kinder: more grows than it used to.")):
                if (before - lo) * (c - lo) < 0 and abs(c - 1) > abs(before - 1):
                    self.log("climate", 0, txt, imp=2)
            for k, mem in list(self.ws.get("land", {}).items()):  # worn ground left alone for a year mends a little
                if -0.6 <= mem.get("fert", 0) < 0 and self.tick - mem.get("worn", 0) > self.Y() and not mem.get("taint", 0) > self.tick:
                    mem["fert"] = round(min(0, mem["fert"] + 0.05), 3)
        keep = int(self.s("keep_decisions_ticks", 0 if self.mode == "lab" else 6000))
        if keep:
            self.archive_decisions(self.tick - keep)
        for p in [p for p in self.promises.values() if self.tick - p["tick"] > 2 * self.Y()]:
            p["status"] = "lapsed"  # never settled; forgotten
            self.db.execute("INSERT OR REPLACE INTO promises VALUES(?,?)", (p["id"], json.dumps(p)))
            del self.promises[p["id"]]
        alive = self.alive()
        for kind, default in (("quake", 0.04), ("flood", 0.06), ("ashfall", 0.04)):
            if self.rng.random() < float(self.evcfg.get(kind + "_per_year", 0 if self.mode == "lab" else default)):
                self.ws.setdefault("sched", []).append([self.tick + self.rng.randrange(self.Y()), kind])
        if alive and self.rng.random() < float(self.evcfg.get("drought_per_year", 0)):
            c = self.rng.choice(alive)
            self.ws["drought"] = [c.x, c.y, int(self.evcfg.get("drought_radius", 9)),
                                  self.tick + int(self.evcfg.get("drought_length", 60))]
            self.log("drought", 0, f"A drought parches the land around ({c.x},{c.y}).", c.x, c.y)
        if alive and self.rng.random() < float(self.evcfg.get("sickness_per_year", 0)):
            c = self.rng.choice([a for a in alive if not a.immune] or alive)
            c.sick = int(self.evcfg.get("sickness_length", 25))
            self.tell(c, "You have fallen sick. It seems to pass between those who stand close.")
            self.remember_life(c, "Fell sick.")
            self.log("sickness", c.id, f"A sickness appears: {c.name} falls ill.")

    def immigration(self):
        """Intervention (world mode only): after a people has been gone for a while, newcomers with that
        kind of mind arrive from beyond the known land. They are new beings with no ancestry. Every such
        event is logged as an intervention and counted. reawaken_after_years = 0 makes extinction final."""
        im = self.cfg.get("immigration", {})
        after = float(im.get("reawaken_after_years", 0))
        if not after or self.tick % 5:
            return
        alive = self.alive()
        gone = self.ws.setdefault("extinct", {})
        for key in self.models:
            if any(a.model == key for a in alive):
                gone.pop(key, None)
                continue
            since = gone.setdefault(key, self.tick)
            if self.tick - since < after * self.Y():
                continue
            gone.pop(key)
            hx, hy = self.homes[key]
            if im.get("arrive_at", "edge") == "edge":  # the known land's rim, on the side of the old homeland
                land = [t for t in self.tile_list() if t.biome != "water"]
                land.sort(key=lambda t: -(t.x * hx + t.y * hy))
                t = self.rng.choice(land[:max(1, len(land) // 12)])
                hx, hy = t.x, t.y
            iv = self.ws.setdefault("interventions", {})
            iv["arrivals"] = iv.get("arrivals", 0) + 1
            self.log("intervention", 0, f"INTERVENTION: the {self.people[key]} had vanished. Newcomers of "
                                        f"that kind arrive from beyond the known land at ({hx},{hy}).", hx, hy)
            for _ in range(int(self.s("founders_per_model", 2))):
                a = self.spawn(key, hx + self.rng.randint(-1, 1), hy + self.rng.randint(-1, 1))
                self.adult(a)
                self.remember_life(a, "Came from beyond the known land.")
                self.log("arrive", a.id, f"{a.name} of the {a.kind} arrives from beyond the known land.")
                self.witness(a.x, a.y, f"A stranger, {a.name}, arrives from beyond the known land.",
                             exclude=(a.id,))

    def saga(self):
        """The chronicler writes; it measures nothing. It must cite event numbers it relies on."""
        y = self.year()
        rows = self.db.execute(
            "SELECT id,tick,text FROM events WHERE tick>? AND kind NOT IN ('say','whisper','give','store','take','goal') "
            "ORDER BY id DESC LIMIT 90", (self.tick - self.Y(),)).fetchall()[::-1]
        alive = self.alive()
        if self.gm.provider == "mock":
            kinds = self.db.execute("SELECT kind,COUNT(*) FROM events WHERE tick>? GROUP BY kind",
                                    (self.tick - self.Y(),)).fetchall()
            text = (f"Year {y}: {len(alive)} alive, {len(self.tiles)} tiles known. "
                    + ", ".join(f"{n} {k}" for k, n in kinds) + ".")
        else:
            lang = self.cfg.get("world", {}).get("saga_language", "English")
            try:
                text = self.gm.chat(
                    f"You are the chronicler of a young world. Write the annal for year {y} (5-8 sentences) in "
                    f"{lang}, as a plain chronicle: short statements of what happened, in order. Use ONLY the events "
                    f"given. Invent nothing. No praise or blame, no feelings, no motives, no conclusions, no "
                    f"adjectives about character. After each statement cite the event number(s) it rests on like "
                    f"[#123]. Name the beings. No headings.",
                    f"Year {y} (turns {self.tick - self.Y() + 1}-{self.tick}). Living: {len(alive)}. "
                    f"Known land: {len(self.tiles)} tiles.\nEvents:\n" + "\n".join(f"#{i} t{t}: {x}" for i, t, x in rows))
            except Exception as e:
                text = f"(chronicler silent: {clip(e, 100)})"
        self.db.execute("INSERT OR REPLACE INTO saga VALUES(?,?)", (self.tick, clip(text, 2500)))

    def stand_in(self, a):
        """What a being does while its model cannot be reached: eat when hungry, gather food where it stands, else rest.
        Counted apart; it is never shown as the being's own choice."""
        self.bump(a.model, "standin")
        if a.energy < 45 and a.inv.get("food", 0) > 0:
            return {"action": "eat", "_standin": 1, "_plan": 1}
        here = self.tile(a.x, a.y)
        if here.food > 0 and sum(a.inv.values()) < self.cap(a):
            return {"action": "gather", "what": "food", "_standin": 1, "_plan": 1}
        return {"action": "rest", "_standin": 1, "_plan": 1}

    # ------------------------------------------------------------ main loop
    def step(self):
        self.tick += 1
        self.tick_help = self.tick_harm = 0
        self.tick_acts = {}
        self.reveal()
        alive = self.alive()
        if not alive:
            if self.cfg.get("immigration", {}).get("restart_when_empty", self.mode == "world"):
                self.log("era", 0, "All have perished. New beings awaken.")
                self._found()
            else:
                self.save()
            return
        opps = self.opportunities(alive)
        decisions, need = {}, []
        for a in alive:
            if a.id in self._held:  # already decided before an outage interrupted this same turn
                decisions[a.id] = self._held[a.id]
                continue
            d = self.plan_step(a)
            if d is None:
                need.append(a)
            else:
                decisions[a.id] = d
        if self.phys4 and int(self.s("calls_per_kind", 0)) > 0:
            # 4.0: no ceiling on how many live. What is bounded is how many of each kind are asked afresh in one
            # turn; the same number for every kind. Whoever has waited longest goes first, and anyone weak, hurt or
            # spoken to goes before them. The rest carry on as they were (habit), which is shown as such.
            budget, by = int(self.s("calls_per_kind", 0)), {}
            for a in need:
                by.setdefault(a.model, []).append(a)
            need = []
            for k, group in by.items():
                urgent = lambda a: a.energy < 30 or a.hp < 15 or a.inbox != getattr(a, "th_inbox", -1)
                group.sort(key=lambda a: (not urgent(a), getattr(a, "th_tick", -1), a.id))
                if len(group) > budget > 1:
                    # 30 Dec (outside review): one place each turn goes to whoever has waited longest, urgent or not,
                    # so no being can be left to habit for ever while others are always in need.
                    oldest = min(group, key=lambda a: (getattr(a, "th_tick", -1), a.id))
                    if oldest not in group[:budget]:
                        group.remove(oldest)
                        group.insert(budget - 1, oldest)
                need += group[:budget]
                for a in group[budget:]:
                    decisions[a.id] = self.habit(a)
                w = self.ws.setdefault("longest_wait", {})
                w[k] = max(self.tick - getattr(a, "th_tick", self.tick) for a in group)
            for a in need:
                a.th_tick, a.th_inbox = self.tick, a.inbox
        self._thinking, self._pending_firsts = True, []
        try:
            fresh = self.think(need)
        finally:
            self._thinking = False
        for actor, key, text in sorted(self._pending_firsts, key=lambda x: (x[0], x[1])):
            self.first(key, actor, text)
        bad = {}
        for a in need:
            n, e = bad.get(a.model, (0, 0))
            bad[a.model] = (n + 1, e + int(bool(fresh[a.id].get("_err"))))
        down = [k for k, (n, e) in bad.items() if e and e >= max(1, n * float(self.s("outage_ratio", 0.5)))]
        # A model that stays unreachable past the grace time (an empty account, a provider down) no longer holds the
        # whole world: its beings carry on by plain habit until it answers again. A busy graphics card is different:
        # the world rests for everyone, so no kind loses turns that the others get.
        now, grace = __import__("time").time(), 60 * float(self.s("outage_grace_min", 10))
        ds = self.__dict__.setdefault("_down_since", {})
        for k in [k for k in ds if k not in down]:
            ds.pop(k)
        why_of = {k: next((fresh[a.id].get("thought", "") for a in need if a.model == k and fresh[a.id].get("_err")), "")
                  for k in down}
        hard = [k for k in down if "gpu busy" in why_of[k] or now - ds.setdefault(k, now) < grace]
        # 30 Dec (outside review B4): one busy answer from the graphics card rests the whole turn, whatever the share,
        # so no being of a local kind loses its turn while the others play on.
        hard += [k for k in bad if k not in hard and any(fresh[a.id].get("_err") and "gpu busy" in
                                                          fresh[a.id].get("thought", "") for a in need if a.model == k)]
        why_of.update({k: next((fresh[a.id].get("thought", "") for a in need if a.model == k and fresh[a.id].get("_err")), "")
                       for k in hard if k not in why_of})
        self._standin = [k for k in down if k not in hard]
        if hard:  # do not let beings lose a turn (and starve) because their mind was unreachable
            self._held = dict(decisions)
            self._held.update({i: d for i, d in fresh.items() if not d.get("_err") or d.get("_standin")})
            self.tick -= 1
            raise Outage(", ".join(hard) + " " + clip(why_of[hard[0]], 220))
        for a in need:
            if fresh[a.id].get("_err"):
                # A model that failed for some beings but not enough to count as down: those beings act by stand-in,
                # marked as such with the error and the prompt tried, never recorded as their own fresh rest (B4).
                f = fresh[a.id]
                fresh[a.id] = dict(self.stand_in(a), _errtext=f.get("thought", ""), _obs=f.get("_obs", ""),
                                   _fallback=0 if a.model in self._standin else 1)
        self._held = {}
        decisions.update(fresh)
        self.hazards()
        self.world_events()
        if self.winter() and (self.tick - 2) % self.Y() < self.Y() - int(self.s("winter_length", 30)):
            self.log("season", 0, f"Winter of year {self.year()} falls. Food barely grows.")
        self.rng.shuffle(alive)
        for a in alive:
            if a.alive:
                self.apply(a, decisions[a.id])
            elif a.id in decisions:  # 30 Dec (verification): a being that died before its turn keeps its answer
                rec = self.record(a, decisions[a.id])
                rec[7], rec[8] = 0, f"not done: died before acting ({clip(a.cause, 60)})"
        self.score_opportunities(opps)
        self.upkeep()
        self.births_due()
        self.ice_season()
        self.immigration()
        self.reveal()
        self.save()
        if getattr(self, "_standin", None):
            since = min(self._down_since[k] for k in self._standin)
            names = ", ".join(self.people.get(k, k) for k in self._standin)
            self.set_status(f"The {names} carry on by habit: their model has not answered since "
                            f"{__import__('time').strftime('%H:%M', __import__('time').gmtime(since))} UTC.")
        if self.mode == "world" and self.tick % self.Y() == 0:
            self.saga()
            self.db.commit()
