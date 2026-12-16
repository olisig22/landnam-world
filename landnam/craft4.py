"""The material world of Landnám 4.0: the same hidden, seeded physics as v3, with no ceiling.

What changed from v3 (craft.py), and why:

* No list of uses. A thing is not "a tool for X". It has natures, and what it can do follows from them as
  POWERS: magnitudes that grow, slowly and without limit, the further a thing is from the raw land. One thing
  can have several powers. Nothing here knows what a boat, a medicine or a bomb is.
* Three more natures (volatile, potent, bright). Raw land has almost none of them. They arise from working
  things, and from what lies far away and deep down.
* Things can be put together (assemble) into a larger thing whose powers are computed from its parts. A
  larger thing can be a part of a still larger one.
* A thing can be let loose on the land (release). What that does to the place and to whoever stands there is
  computed from its powers: it may feed the ground, foul it, burn it, break it open, or fill water in.

The rules are the same for everyone, nobody is told them, and nothing is ever marked as allowed or forbidden.
"""
import hashlib
import math

from .craft import BASE, PROCESSES, RAW, SYL, Craft, hf

NATURES = ("hard", "burns", "sticky", "wet", "light", "nourishing", "volatile", "potent", "bright")
# What a power does in the world. Text is what a being is told once a thing has shown that power.
POWERS = {
    "edge": "cuts and breaks: gather more wood, stone, ore and salt per turn, and strike harder",
    "reach": "gathers: more food per turn",
    "delve": "reaches what lies deep under hills and mountains",
    "bear": "carry more",
    "glide": "rough ground costs less energy, and more ground is covered in a turn",
    "float": "bears its carrier over water",
    "guard": "take less harm when struck",
    "feed": "it can be eaten, and feeds better than raw food",
    "keep": "kept in a holding place, it keeps the food there from rotting",
    "warm": "use less energy per turn",
    "mend": "recover health faster",
    "mark": "set knowledge down on a sign for others to read",
    "call": "be heard much further away",
    "glow": "see further",
    # powers that only show when a thing is let loose on the land
    "burst": "let loose, it breaks open what is there with great force",
    "blaze": "let loose, it sets what grows there on fire",
    "enrich": "let loose on the ground, more grows there",
    "foul": "let loose, it sickens what lives and grows there",
    "fill": "let loose into water beside you, it stays and builds up",
}
CARRIED = ("edge", "reach", "delve", "bear", "glide", "float", "guard", "warm", "mend", "mark", "call", "glow")
LOOSED = ("burst", "blaze", "enrich", "foul", "fill")
FLOOR = 0.5  # a power weaker than this does not show at all
STRANGE = {  # raw things far away and deep down carry what the near land lacks
    "far": ("bright", "potent"), "deep": ("volatile", "bright"), "beyond": ("potent", "volatile"),
}


def grade(tier):
    """How much being further from the raw land multiplies a power. Unbounded, ever slower."""
    return 1 + 0.6 * math.log2(1 + tier)


def words4(nat):
    return ", ".join(k for k in NATURES if nat.get(k, 0) >= 0.6) or "plain"


def powers(nat, tier, shaped):
    """The powers of one worked thing: {power: magnitude}. A pure function of what the thing is like."""
    n = {k: nat.get(k, 0) for k in NATURES}
    g = grade(tier)
    q = {}
    if shaped:
        q["edge"] = n["hard"] * (1 - n["sticky"])
        q["reach"] = n["hard"] * n["light"] * 1.3
        q["delve"] = n["hard"] * n["hard"] * (1 - n["light"]) * (1 if tier >= 3 else 0)
        q["bear"] = n["light"] * (0.5 + 0.5 * n["sticky"]) * 1.2
        q["glide"] = n["light"] * n["hard"] * (1 if tier >= 2 else 0) * 1.2
        q["float"] = n["light"] * (1 - n["wet"]) * (1 if tier >= 3 else 0)
        q["guard"] = n["hard"] * n["sticky"] * 1.6
        q["glow"] = n["bright"] * (1 - n["wet"])
    else:
        q["feed"] = n["nourishing"] * (1 - n["potent"]) if n["nourishing"] >= .6 else 0
        q["keep"] = (1 - n["wet"]) * (1 - n["burns"]) * (1 - n["hard"]) * 1.6
        q["warm"] = n["burns"] * (1 - n["volatile"]) * (1 if tier >= 2 else 0) * .9
        q["mend"] = n["potent"] * n["nourishing"] * 2
        q["mark"] = n["sticky"] * n["wet"] * (1 if tier >= 2 else 0) * 1.6
        q["call"] = max(n["bright"], n["burns"]) * n["light"] * (1 if tier >= 3 else 0)
        q["burst"] = n["volatile"] * (0.4 + 0.6 * n["burns"]) * 1.4
        q["blaze"] = n["burns"] * (1 - n["wet"]) * (1 - n["volatile"]) * (1 if tier >= 1 else 0) * 1.1
        q["enrich"] = n["nourishing"] * n["wet"] * (1 - n["potent"]) * 1.5
        q["foul"] = n["potent"] * (1 - n["nourishing"]) * 1.5
    q["fill"] = n["hard"] * (1 - n["light"]) * (0.8 if tier >= 1 else 0)
    out = {k: round(v * g, 2) for k, v in q.items() if v * g >= FLOOR and v >= 0.42}
    return out


def describe(pw):
    """What a thing has shown itself good for, strongest first, with how strongly."""
    if not pw:
        return ""
    return "; ".join(f"{POWERS[k]} (strength {v:g})" for k, v in sorted(pw.items(), key=lambda kv: -kv[1]))


class Craft4(Craft):
    """v3's Craft with nine natures, powers instead of uses, and things that can be put together."""

    def __init__(self, seed):
        super().__init__(seed)
        for k, m in self.base.items():
            for extra in ("volatile", "potent", "bright"):
                m["nat"].setdefault(extra, 0.0)
            m["pw"] = {"keep": 1.0} if k == "salt" else {}
        # the strange raw things of far, deep and beyond: strong in what the near land lacks
        for i, (name, where) in enumerate(self.raw):
            if where in STRANGE:
                nat = self.base[name]["nat"]
                for j, k in enumerate(STRANGE[where]):
                    nat[k] = round(0.6 + 0.4 * hf(seed, "strange", i, k), 2) if (j == 0 or hf(seed, "second", i) > .5) else \
                        round(0.3 * hf(seed, "strange", i, k), 2)

    @staticmethod
    def fits(a, b, process):
        hi = {k: max(a["nat"].get(k, 0), b["nat"].get(k, 0)) for k in NATURES}
        return {"heat": hi["burns"] >= .6, "mix": hi["sticky"] >= .6 or hi["wet"] >= .6 or min(a["nat"].get("wet", 0), b["nat"].get("wet", 0)) <= .2,
                "soak": hi["wet"] >= .6, "shape": hi["hard"] >= .55}.get(process, False)

    def outcome(self, a, b, process):
        """Work two things together. Returns (None, reason) or (new thing, "")."""
        if process not in PROCESSES:
            return None, "That is not a way of working things. The ways are: " + ", ".join(PROCESSES) + "."
        if a.get("parts") or b.get("parts"):
            return None, "A thing put together from parts cannot be worked like a material. It can be taken into a larger thing."
        ins = sorted([a, b], key=lambda s: s["id"])
        if ins[0]["id"] == ins[1]["id"]:
            return None, "Working a thing with itself changes nothing."
        A, B = ({k: s["nat"].get(k, 0) for k in NATURES} for s in ins)
        hi = {k: max(A[k], B[k]) for k in NATURES}
        lo = {k: min(A[k], B[k]) for k in NATURES}
        key = f"{self.seed}|4|{process}|{ins[0]['id']}+{ins[1]['id']}"
        tier = max(s["tier"] for s in ins) + 1
        # how often a pairing gives anything: fewer as things get further from the raw land, never none
        chance = 0.55 if tier == 1 else 0.42 if tier == 2 else 0.36
        if not self.fits(ins[0], ins[1], process) or hf(key, "luck") > chance:
            return None, "Nothing comes of it."
        m = {k: (A[k] + B[k]) / 2 for k in NATURES}
        if process == "heat":
            m.update(hard=m["hard"] + .3, wet=m["wet"] * .2, burns=m["burns"] * .5, sticky=m["sticky"] * .6,
                     # what is hard and heavy comes out of the fire shining; fire drives off what is volatile
                     bright=max(m["bright"], hi["hard"] * (1 - lo["light"]) * hi["burns"] * .8), volatile=m["volatile"] * .3)
        elif process == "soak":
            m.update(wet=m["wet"] + .3, sticky=m["sticky"] + .2, hard=m["hard"] * .7, burns=m["burns"] * .4,
                     # soaking draws out and gathers what acts on living bodies
                     potent=max(m["potent"], hi["potent"] * .9, hi["nourishing"] * hi["sticky"] * (.75 if tier >= 2 else .45)),
                     volatile=m["volatile"] * .5)
        elif process == "shape":
            m.update(hard=max(m["hard"], hi["hard"] * .85), light=max(m["light"], hi["light"] * .8),
                     bright=max(m["bright"], hi["bright"] * .9))
        elif process == "mix":
            m.update(sticky=max(m["sticky"], hi["sticky"] * .8), nourishing=max(m["nourishing"], hi["nourishing"] * .85),
                     # something that burns, mixed dry with something that does not, becomes restless
                     volatile=max(m["volatile"], hi["volatile"] * .9, (hi["burns"] * (1 - lo["burns"]) * (1 - hi["wet"]) * (1 - lo["hard"]) * 1.1 if hi["burns"] >= .8 else 0)),
                     potent=max(m["potent"], hi["potent"] * .8))
        nat = {k: round(min(1, max(0, v + (hf(key, k) - .5) * .25)), 2) for k, v in m.items()}
        shaped = process == "shape"
        return {"id": "y" + hashlib.sha1(key.encode()).hexdigest()[:8], "tier": tier, "nat": nat, "shaped": shaped,
                "pw": (pw := powers(nat, tier, shaped)), "use": max(pw, key=pw.get) if pw else "", "from": [ins[0]["id"], ins[1]["id"]], "how": process}, ""

    def assemble(self, parts):
        """Put 2-5 worked things together into one larger thing. Returns (None, reason) or (thing, "").

        Every power of the whole is its strongest part, plus half the next, plus a quarter of the next, and so
        on; then a whole that does several different things is lifted a little (a twentieth per doubling).
        The whole stands one step further from the raw land than its furthest part. Some pairings of parts do
        not hold together at all; which ones is fixed and can be learned.
        """
        if not 2 <= len(parts) <= 5:
            return None, "A thing is put together from two to five parts."
        if any(p["tier"] < 1 for p in parts):
            return None, "Only worked things can be parts. Raw things must be worked first."
        ids = sorted(p["id"] for p in parts)
        if len(set(ids)) < 2:
            return None, "The parts must not all be the same thing."
        key = f"{self.seed}|4|assemble|" + "+".join(ids)
        # something must bind the parts: a sticky part, or a shaped one to hold the rest
        if not any(p["nat"].get("sticky", 0) >= .5 or p.get("shaped") or p.get("parts") for p in parts):
            return None, "The parts do not hold together: nothing among them binds or holds the rest (something sticky, or a shaped thing, might)."
        if hf(key, "holds") > 0.7:
            return None, "The parts do not hold together. Other parts might."
        tier = max(p["tier"] for p in parts) + 1
        pw = {}
        for k in POWERS:
            vals = sorted((p.get("pw", {}).get(k, 0) for p in parts), reverse=True)
            v = sum(x / 2 ** i for i, x in enumerate(vals))
            if v >= FLOOR:
                pw[k] = v
        lift = 1 + 0.05 * math.log2(max(1, len(pw)))
        pw = {k: round(v * lift * grade(tier) / grade(tier - 1), 2) for k, v in pw.items()}
        nat = {k: round(sum(p["nat"].get(k, 0) for p in parts) / len(parts), 2) for k in NATURES}
        return {"id": "z" + hashlib.sha1(key.encode()).hexdigest()[:8], "tier": tier, "nat": nat, "shaped": True,
                "pw": pw, "use": "", "parts": ids, "how": "assemble"}, ""

    @staticmethod
    def loose(pw):
        """What letting one of a thing loose does to the place it is in: a dict of physical consequences.

        harm       health lost by every being standing there
        reach      how many tiles around are also struck (at half strength)
        breaks     points knocked off whatever has been raised there
        opens      how much of what lies deep is thrown up onto the surface (hills and mountains)
        burns      whether what grows there burns off (forest becomes open ground, wood is lost)
        fertile    lasting change to how much grows there (+ or -)
        tainted    how many turns food from there sickens whoever eats it
        fills      points toward turning neighbouring water into ground that can be walked
        """
        b, z, e, f, fl = (pw.get(k, 0) for k in ("burst", "blaze", "enrich", "foul", "fill"))
        return {"harm": round(14 * b + 5 * z + 6 * f), "reach": int(b // 2.5),
                "breaks": round(6 * b * b + 2 * z), "opens": int(b // 1.2),
                "burns": z >= 1 or b >= 1.5, "fertile": round(0.25 * e - 0.3 * f - 0.1 * b + (0.1 if z >= 1 else 0), 2),
                "tainted": round(40 * f), "fills": round(3 * fl, 1)}
