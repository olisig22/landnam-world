"""The material world of Landnám v3: a hidden, fixed, seeded physics that beings must find out.

Every material has six perceivable natures (0..1). Two materials can be worked together in one of four
ways. Whether that yields anything, what the result is like and what it is good for all follow from the
natures of what went in. The rules are the same for everyone and nobody is told them. There is no list
of inventions: what exists in a world is whatever its beings have managed to make.
"""
import hashlib

NATURES = ("hard", "burns", "sticky", "wet", "light", "nourishing")
PROCESSES = ("mix", "heat", "shape", "soak")
# What a material can be good for. Shaped things are tools that work while carried; the rest are used up
# or kept. Some uses only become possible with materials several steps removed from what lies on the ground.
USES = {
    "gather_food": "gather more food per turn", "gather_wood": "gather more wood per turn",
    "gather_stone": "gather more stone, ore and salt per turn", "force": "strike harder",
    "defense": "take less harm when struck", "carry": "carry more", "travel": "rough ground costs less energy",
    "cross_water": "cross water", "dig": "reach what lies deep under hills and mountains",
    "ration": "it can be eaten, and feeds better than raw food", "preserve": "kept in a holding place, it keeps the food there from rotting",
    "warmth": "use less energy per turn", "healing": "recover health faster",
    "record": "set knowledge down on a sign for others to read",
    "signal": "be heard much further away",
}
BASE = {  # what lies on the ground everywhere
    "food": dict(hard=.1, burns=.2, sticky=.2, wet=.5, light=.5, nourishing=.9),
    "wood": dict(hard=.6, burns=.9, sticky=.1, wet=.2, light=.7, nourishing=0),
    "stone": dict(hard=.95, burns=0, sticky=0, wet=0, light=.05, nourishing=0),
    "ore": dict(hard=.8, burns=.1, sticky=0, wet=0, light=.1, nourishing=0),
    "salt": dict(hard=.3, burns=0, sticky=.1, wet=.05, light=.3, nourishing=.1),
}
SYL = ["vel", "thu", "ka", "ro", "mi", "sha", "un", "or", "ix", "na", "ly", "du", "ae", "zen", "qo", "ul", "be", "gra"]
# Other raw materials: (where, nature archetype). Their names are made up per world.
RAW = [("plains", dict(hard=.2, burns=.7, sticky=.2, wet=.2, light=.85, nourishing=.1)),   # a fibre
       ("forest", dict(hard=.2, burns=.6, sticky=.9, wet=.4, light=.4, nourishing=.1)),    # a resin
       ("shore", dict(hard=.3, burns=0, sticky=.7, wet=.8, light=.2, nourishing=0)),       # a clay
       ("hills", dict(hard=.5, burns=.95, sticky=.1, wet=0, light=.3, nourishing=0)),      # something that burns hot
       ("far", None), ("far", None), ("deep", None), ("deep", None), ("beyond", None)]     # strange, seeded


def hf(*parts):
    """Deterministic number in 0..1 from any parts."""
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:10], 16) / 16 ** 10


def words(nat):
    return ", ".join(k for k in NATURES if nat.get(k, 0) >= 0.6) or "plain"


class Craft:
    def __init__(self, seed):
        self.seed = seed
        self.base = {k: {"id": k, "name": k, "tier": 0, "nat": dict(v), "use": "preserve" if k == "salt" else "",
                         "shaped": False} for k, v in BASE.items()}
        self.raw = []  # (id, where)
        used = set(self.base)
        for i, (where, nat) in enumerate(RAW):
            name = ""
            j = 0
            while not name or name in used:
                name = SYL[int(hf(seed, "rawname", i, j, 0) * len(SYL))] + SYL[int(hf(seed, "rawname", i, j, 1) * len(SYL))]
                j += 1
            used.add(name)
            if nat is None:  # strange materials: strong, unusual natures
                nat = {k: round(hf(seed, "rawnat", i, k) ** (0.5 if hf(seed, "rawpeak", i, k) > .5 else 2), 2) for k in NATURES}
            self.base[name] = {"id": name, "name": name, "tier": 0, "nat": dict(nat), "use": "", "shaped": False}
            self.raw.append((name, where))

        # Nothing in this world goes by a name from any other. The raw things and the kinds of land get made-up
        # words, different in every world; beings only ever meet those words and what their senses tell them.
        self.words = {}
        for i, k in enumerate(("food", "wood", "stone", "ore", "salt", "plains", "forest", "hills", "mountain", "saltflat", "water")):
            name, j = "", 0
            while not name or name in used:
                name = "".join(SYL[int(hf(seed, "word", i, j, n) * len(SYL))] for n in range(2 + (i + j) % 2))
                j += 1
            used.add(name)
            self.words[k] = name

    def raw_at(self, x, y, biome, dist, near_water):
        """Which extra raw materials lie on a tile (surface) and under it (deep, needs digging)."""
        out, deep = {}, {}
        for i, (name, where) in enumerate(self.raw):
            r = hf(self.seed, "rawtile", i, x, y)
            if where == biome and r < 0.35:
                out[name] = 2 + int(r * 10)
            elif where == "shore" and near_water and biome in ("plains", "forest") and r < 0.6:
                out[name] = 3
            elif where == "far" and dist > 28 + 12 * (i % 2) and biome != "water" and r < 0.08:
                out[name] = 4
            elif where == "beyond" and dist > 60 and biome != "water" and r < 0.1:
                out[name] = 5
            elif where == "deep" and biome in ("hills", "mountain") and r < 0.3:
                deep[name] = 4
        return out, deep

    @staticmethod
    def fits(a, b, process):
        """Whether this way of working can do anything at all with these two (a regular, learnable condition)."""
        hi = {k: max(a["nat"].get(k, 0), b["nat"].get(k, 0)) for k in NATURES}
        return {"heat": hi["burns"] >= .6, "mix": hi["sticky"] >= .6 or hi["wet"] >= .6,
                "soak": hi["wet"] >= .6, "shape": hi["hard"] >= .55}.get(process, False)

    def outcome(self, a, b, process):
        """Work two materials together. Returns (None, reason) or (new material dict, "")."""
        if process not in PROCESSES:
            return None, "That is not a way of working things. The ways are: " + ", ".join(PROCESSES) + "."
        ins = sorted([a, b], key=lambda s: s["id"])
        if ins[0]["id"] == ins[1]["id"]:
            return None, "Working a thing with itself changes nothing."
        hi = {k: max(s["nat"].get(k, 0) for s in ins) for k in NATURES}
        need = {"heat": hi["burns"] >= .6, "mix": hi["sticky"] >= .6 or hi["wet"] >= .6,
                "soak": hi["wet"] >= .6, "shape": hi["hard"] >= .55}[process]
        key = f"{self.seed}|{process}|{ins[0]['id']}+{ins[1]['id']}"
        tier = max(s["tier"] for s in ins) + 1
        if not need or hf(key, "luck") > (0.55 if tier == 1 else 0.42 if tier == 2 else 0.36):
            return None, "Nothing comes of it."
        m = {k: (ins[0]["nat"].get(k, 0) + ins[1]["nat"].get(k, 0)) / 2 for k in NATURES}
        if process == "heat":
            m.update(hard=m["hard"] + .3, wet=m["wet"] * .2, burns=m["burns"] * .5, sticky=m["sticky"] * .6)
        elif process == "soak":
            m.update(wet=m["wet"] + .3, sticky=m["sticky"] + .2, hard=m["hard"] * .7, burns=m["burns"] * .4)
        elif process == "shape":
            m.update(hard=max(m["hard"], hi["hard"] * .85), light=max(m["light"], hi["light"] * .8))
        elif process == "mix":
            m.update(sticky=max(m["sticky"], hi["sticky"] * .8), nourishing=max(m["nourishing"], hi["nourishing"] * .85))
        nat = {k: round(min(1, max(0, v + (hf(key, k) - .5) * .25)), 2) for k, v in m.items()}
        shaped = process == "shape"
        return {"id": "x" + hashlib.sha1(key.encode()).hexdigest()[:8], "tier": tier, "nat": nat, "shaped": shaped,
                "use": self.use(nat, tier, shaped, key), "from": [ins[0]["id"], ins[1]["id"]], "how": process}, ""

    @staticmethod
    def use(n, tier, shaped, key):
        r, opts = hf(key, "use"), []
        if shaped:
            if n["hard"] >= .65:
                opts += ["gather_wood", "gather_stone", "gather_food", "force"] + (["dig"] if tier >= 3 else [])
            if n["light"] >= .6:
                opts += ["carry"] + (["travel"] if tier >= 2 else []) + (["cross_water"] * 2 if tier >= 3 else [])
            if n["sticky"] >= .5:
                opts += ["defense"]
            return opts[int(r * len(opts))] if opts else ""
        if n["nourishing"] >= .6:
            opts.append("ration")
        if n["wet"] <= .25 and n["burns"] <= .4 and n["hard"] < .7 and tier >= 1:
            opts.append("preserve")
        if n["burns"] >= .65 and tier >= 2:
            opts.append("warmth")
        if n["sticky"] >= .55 and n["wet"] >= .45 and tier >= 2:
            opts.append("record")
        if n["nourishing"] >= .4 and n["sticky"] >= .4 and tier >= 2:
            opts.append("healing")
        if n["burns"] >= .6 and n["light"] >= .55 and tier >= 3:
            opts.append("signal")
        if not opts or r < 0.3:
            return ""  # many things are only stuff to make other things from
        return opts[int((r - .3) / .7 * len(opts))]
