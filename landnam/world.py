"""Procedural, unbounded world. Tiles only exist once some being has seen them."""
import json
import math

BIOMES = ("water", "plains", "forest", "hills", "mountain", "ruins", "saltflat")
DIRS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}
EXTRA_MOVE_COST = {"plains": 0, "forest": 1, "hills": 1, "mountain": 2, "ruins": 0, "water": 2, "saltflat": 0}


def _h(seed, x, y):
    n = (x * 374761393 + y * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _noise(seed, x, y, scale):
    fx, fy = x / scale, y / scale
    x0, y0 = math.floor(fx), math.floor(fy)
    tx, ty = fx - x0, fy - y0
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a, b = _h(seed, x0, y0), _h(seed, x0 + 1, y0)
    c, d = _h(seed, x0, y0 + 1), _h(seed, x0 + 1, y0 + 1)
    return (a + (b - a) * tx) * (1 - ty) + (c + (d - c) * tx) * ty


class Tile:
    __slots__ = ("x", "y", "biome", "food", "wood", "stone", "ore", "relic",
                 "structure", "owner", "text", "cap", "stock")

    def to_row(self):
        return (self.x, self.y, self.biome, self.food, self.wood, self.stone, self.ore,
                int(self.relic), self.structure, self.owner, self.text, self.cap,
                json.dumps(self.stock))

    @classmethod
    def from_row(cls, r):
        t = cls()
        (t.x, t.y, t.biome, t.food, t.wood, t.stone, t.ore, relic,
         t.structure, t.owner, t.text, t.cap, stock) = r
        t.relic = bool(relic)
        t.stock = json.loads(stock or "{}")
        return t


SEA = [20, 9]
RICH = [20.0]   # 19 Dec: the land is 1 + dist/RICH[0] times as rich (max 4); set per world by [world] richer_every


def sea(seed, x, y, seas):
    """Open sea between the lands: broad shapes with a ragged shore. seas is the share of the world it takes (0 = none)."""
    if seas <= 0:
        return False
    c = 0.55 * _noise(seed + 31, x, y, SEA[0]) + 0.33 * _noise(seed + 37, x, y, SEA[1]) + 0.12 * _noise(seed + 41, x, y, 4)
    return c < 0.5 + (seas - 0.5) * 0.42


def gen_tile(seed, x, y, homes=(), salt=None, seas=0.0):
    """Deterministic terrain. Lands get richer (and stranger) the further from the origin."""
    t = Tile()
    t.x, t.y = x, y
    t.structure, t.owner, t.text = "", 0, ""
    t.food = t.wood = t.stone = t.ore = 0
    t.relic = False
    t.stock = {}
    dist = min([math.hypot(x - hx, y - hy) for hx, hy in homes], default=math.hypot(x, y))
    rich = min(4.0, 1.0 + dist / RICH[0])
    elev = 0.6 * _noise(seed, x, y, 9) + 0.4 * _noise(seed + 7, x, y, 3)
    moist = _noise(seed + 13, x, y, 6)
    r = _h(seed + 99, x, y)
    if dist <= 1.5 + 1.8 * _h(seed + 5, x, y):  # open ground where a people wakes, ragged at the edges
        biome = "plains"
    elif sea(seed, x, y, seas) or elev < (0.27 if seas > 0 else 0.33):  # with seas, fewer lakes inland
        biome = "water"
    elif elev > 0.74:
        biome = "mountain"
    elif elev > 0.62:
        biome = "hills"
    elif moist > 0.55:
        biome = "forest"
    else:
        biome = "plains"
    if biome not in ("water", "mountain") and dist > 6 and r < 0.012:
        biome = "ruins"
    if salt and biome not in ("water", "mountain") and math.hypot(x - salt[0], y - salt[1]) <= 3.5:
        biome = "saltflat"  # the one place in the world where salt is found
    t.biome = biome
    if biome == "plains":
        t.cap = int(round(3 * rich))
        t.food = t.cap if r > 0.3 else t.cap // 2
    elif biome == "forest":
        t.cap = int(round(2 * rich))
        t.food = t.cap
        t.wood = int(round(5 * rich))
    elif biome == "hills":
        t.cap = 1
        t.food = 1 if r > 0.5 else 0
        t.stone = int(round(5 * rich))
        t.ore = int(round(rich)) if r > 0.6 else 0
    elif biome == "mountain":
        t.cap = 0
        t.stone = int(round(8 * rich))
        t.ore = int(round(3 * rich)) if r > 0.4 else 0
    elif biome == "saltflat":
        t.cap = 0
        t.ore = 6  # on salt flats this slot holds salt
    elif biome == "ruins":
        t.cap = 0
        t.relic = True
    else:
        t.cap = 0
    return t
