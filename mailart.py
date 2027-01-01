"""Pictures for the letters (1 Jan 2027), with no libraries: the beings' pixel portraits (the same drawing as the page's,
ported from marketing/tools/portrait.js) and the weekly letter's header, written as PNG with zlib alone, so the
server needs nothing installed. Email clients do not show SVG, hence PNG."""
import colorsys
import math
import struct
import zlib

GOLD = (0xe8, 0xb4, 0x5a)
BG = (0x0b, 0x0d, 0x11)


def jround(x):  # JavaScript's Math.round
    return math.floor(x + 0.5)


def hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l / 100, s / 100)
    return (round(r * 255), round(g * 255), round(b * 255))


def ttone(L):
    return min(4, math.floor(L["tone"] * 5)) if L and L.get("tone") is not None else 2


def hcol(L, l=56, dh=0):
    t = ttone(L)
    s = 80 if t == 0 else 36 if t == 3 else 62
    d = -7 if t == 0 else 12 if t == 3 else 0
    hue = (L or {}).get("hue")
    hue = .5 if hue is None else hue
    return hsl((jround(300 * hue) + dh) % 360, s, max(8, min(92, l + d)))


def portrait(L):
    """A 16 x 19 grid of colours (None = empty) for a being's look, exactly as the page draws it."""
    L = L or {}
    def b(k, n):
        v = L.get(k)
        return min(n - 1, math.floor((.5 if v is None else v) * n))
    form, limbs, eyes, skin = b("form", 4), b("limbs", 3), b("eyes", 3), b("skin", 3)
    crown, size, voice = b("crown", 4), b("size", 3), b("voice", 3)
    hue = L.get("hue")
    hue = .5 if hue is None else hue
    sty = min(11, math.floor(hue * 12))
    ls, es, cs = sty % 3, (sty // 3) % 2, (sty // 6) % 2
    seed = [(1 + form * 7 + limbs * 31 + eyes * 131 + skin * 17 + crown * 977 + size * 53 + voice * 5 + sty * 3001) % 2147483647 or 7]

    def R():
        seed[0] = seed[0] * 16807 % 2147483647
        return seed[0] / 2147483647
    W = H = 16
    g = [[0] * W for _ in range(H)]

    def put(x, y, v):
        if 0 <= x < 8 and 0 <= y < H:
            g[y][x] = v
            g[y][W - 1 - x] = v
    sc = [.68, .84, 1][size]
    cy = 8.5
    rx, ry = [v * sc for v in [[4.6, 4.6], [3.2, 6.2], [6.6, 3.6], [3.6, 6]][form]]
    for y in range(H):
        for x in range(8):
            dx, dy = 7.5 - x, y - cy
            if form == 3:
                d1 = (dx / (rx * .85)) ** 2 + ((dy + ry * .5) / (ry * .5)) ** 2
                d2 = (dx / rx) ** 2 + ((dy - ry * .45) / (ry * .55)) ** 2
                inside = d1 < 1 or d2 < 1
            elif form == 1:
                inside = abs(dx) < rx - (1 if abs(dy) > ry - 1.5 else 0) and abs(dy) < ry
            else:
                inside = (dx / rx) ** 2 + (dy / ry) ** 2 < 1 + (R() - .5) * .12
            if inside:
                put(x, y, 1)
    top = next(i for i, r in enumerate(g) if any(r))
    bot = H - 1 - next(i for i, r in enumerate(reversed(g)) if any(r))

    def edgeX(y):
        for x in range(8):
            if g[y][x]:
                return x
        return 7
    tone = ttone(L)
    A = 9 if tone == 1 else 1
    if crown == 1 and not cs:
        x = edgeX(top + 1) + 1; put(x, top - 1, A); put(x - 1, top - 2, A)
    if crown == 1 and cs:
        x = edgeX(top + 1) + 1; put(x, top - 1, A); put(x, top - 2, A); put(x, top - 3, 3)
    if crown == 2 and not cs:
        put(7, top - 1, A); put(7, top - 2, A); put(6, top - 1, A)
    if crown == 2 and cs:
        put(5, top - 1, A); put(6, top - 1, A); put(6, top - 2, A); put(7, top - 1, A); put(4, top - 2, A)
    if crown == 3 and not cs:
        x = 6; put(x, top - 1, A); put(x - 1, top - 2, A); put(x - 1, top - 3, 3)
    if crown == 3 and cs:
        put(7, top - 1, A); put(7, top - 2, A); put(7, top - 3, A); put(7, top - 4, 3)
    if limbs == 0:
        y = jround(cy); x = edgeX(y) - 1
        if ls == 0:
            put(5, bot + 1, A); put(5, bot + 2, A); put(4, bot + 2, A); put(x, y, A); put(x - 1, y + 1, A)
        if ls == 1:
            put(5, bot + 1, A); put(5, bot + 2, A); put(5, bot + 3, A); put(x, y, A); put(x - 1, y - 1, A); put(x - 1, y - 2, A)
        if ls == 2:
            for px, py in ((4, bot + 1), (5, bot + 1), (3, bot + 2), (4, bot + 2), (5, bot + 2), (x, y), (x - 1, y), (x - 2, y)):
                put(px, py, A)
    if limbs == 1:
        for y in (jround(cy - 2 * sc), jround(cy), jround(cy + 2 * sc)):
            x = edgeX(y) - 1
            if ls == 0:
                put(x, y, A); put(x - 1, y + 1, A)
            elif ls == 1:
                put(x, y, A); put(x - 1, y, A)
            else:
                put(x, y, A); put(x - 1, y + 1, A); put(x - 2, y + 2, A)
    if limbs == 2:
        for x in range(7, 7 - jround(rx), -1):
            ln = 2 if ls == 1 else 1 + ((x * 3 + form) % 3)
            for k in range(1, ln + 1):
                if x % 2 == 1 or k == 1:
                    put(x - 1 if (ls == 2 and k == ln and ln > 1) else x, bot + k, A)
    eyeRows = top + 2 if form == 3 else jround(cy - ry * .35)
    ex = [5] if eyes == 0 else [4, 6] if eyes == 1 else [3, 5, 7]
    ec = 6 if es else 4
    for x in ex:
        put(x, eyeRows, ec)
        if eyes == 0:
            if es:
                put(x + 1, eyeRows, 5)
            else:
                put(x + 1, eyeRows, 4); put(x, eyeRows + 1, 4); put(x + 1, eyeRows + 1, 5)
    if eyes == 2:
        put(6, eyeRows + 2, ec)
    my = min(bot - 1, eyeRows + 3 + (1 if eyes == 2 else 0))
    if voice == 0:
        put(7, my, 5); put(6, my, 5)
    elif voice == 1:
        put(7, my, 5)
    else:
        put(7, my, 6)
    C = {1: hcol(L, 52), 2: hcol(L, 34), 3: hcol(L, 78), 4: (0xf4, 0xf1, 0xe8), 5: (0x0b, 0x0d, 0x10), 6: (0xf0, 0xc0, 0x40),
         7: hcol(L, 66), 8: hcol(L, 42), 9: hcol(L, 54, 140), 10: hcol(L, 70, 40)}
    out = [r[:] for r in g]
    for y in range(H):
        for x in range(W):
            if g[y][x] == 1:
                nb = lambda xx, yy: yy < 0 or yy >= H or xx < 0 or xx >= W or not g[yy][xx]  # noqa: E731
                if nb(x + 1, y) or nb(x, y + 1):
                    out[y][x] = 8
                elif nb(x - 1, y) or nb(x, y - 1):
                    out[y][x] = 7
                elif tone == 4 and y > cy + 1:
                    out[y][x] = 10
                elif skin == 1 and (x + y) % 2 == 0:
                    out[y][x] = 8
                elif skin == 2 and (x * 7 + y * 13) % 5 == 0:
                    out[y][x] = 7
    grid = [[None] * W for _ in range(3)] + [[C[v] if v else None for v in r] for r in out]
    return grid[1:] + [[None] * W]  # the page draws row y at y+2 of 19


GLYPH = {
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "M": ["10001", "11011", "10101", "10001", "10001", "10001", "10001"],
}


def wordmark():
    rows = [[] for _ in range(9)]
    for i, ch in enumerate("LANDNÁM"):
        g = (["00010", "00100"] + GLYPH["A"]) if ch == "Á" else (["00000"] * 2 + GLYPH[ch])
        for y in range(9):
            rows[y] += [c == "1" for c in g[y]] + ([False] if i < 6 else [])
    return rows


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray()
        for y in range(h):  # a dark sky, a touch lighter in the middle
            for x in range(w):
                d = min(1, math.hypot((x - w / 2) / (w * .6), (y - h * .35) / (h * .9)))
                self.px += bytes(mix((0x1a, 0x1e, 0x2b), BG, d))

    def rect(self, x0, y0, w, h, c, alpha=1.0):
        for y in range(max(0, y0), min(self.h, y0 + h)):
            for x in range(max(0, x0), min(self.w, x0 + w)):
                i = (y * self.w + x) * 3
                if alpha >= 1:
                    self.px[i:i + 3] = bytes(c)
                else:
                    self.px[i:i + 3] = bytes(mix(tuple(self.px[i:i + 3]), c, alpha))

    def glow(self, cx, cy, r, c, strength):
        for y in range(max(0, cy - r), min(self.h, cy + r)):
            for x in range(max(0, cx - r), min(self.w, cx + r)):
                d = math.hypot(x - cx, y - cy) / r
                if d < 1:
                    i = (y * self.w + x) * 3
                    self.px[i:i + 3] = bytes(mix(tuple(self.px[i:i + 3]), c, strength * (1 - d) ** 2))

    def png(self):
        raw = b"".join(b"\x00" + bytes(self.px[y * self.w * 3:(y + 1) * self.w * 3]) for y in range(self.h))
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)  # noqa: E731
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def header(looks, w=1200, h=440):
    """The letter's header: the wordmark, and one being of each kind as it is this week (faded if the kind is gone).
    looks: [(look, alive)] in the world's order of kinds."""
    c = Canvas(w, h)
    wm, u = wordmark(), 14
    x0 = (w - len(wm[0]) * u) // 2
    for y, row in enumerate(wm):
        for x, on in enumerate(row):
            if on:
                c.rect(x0 + x * u, 46 + y * u, u, u, GOLD)
    n = max(1, len(looks))
    tile, gap = min(112, (w - 80 - (n - 1) * 14) // n), 14
    tx0, ty = (w - (n * tile + (n - 1) * gap)) // 2, 230
    for i, (look, alive) in enumerate(looks):
        tx = tx0 + i * (tile + gap)
        c.rect(tx, ty, tile, tile + 16, (0x12, 0x15, 0x1c))
        c.glow(tx + tile // 2, ty + tile // 2 + 6, tile // 2 + 4, hcol(look, 30), .9 if alive else .25)
        for e in ((tx, ty, tile, 1), (tx, ty + tile + 15, tile, 1), (tx, ty, 1, tile + 16), (tx + tile - 1, ty, 1, tile + 16)):
            c.rect(e[0], e[1], e[2], e[3], (0x23, 0x2b, 0x36))
        grid, p = portrait(look), max(1, (tile - 8) // 16)
        ox, oy = tx + (tile - 16 * p) // 2, ty + 8 + (tile + 8 - 19 * p) // 2
        for y, row in enumerate(grid):
            for x, col in enumerate(row):
                if col:
                    c.rect(ox + x * p, oy + y * p, p, p, col if alive else mix(col, (0x30, 0x34, 0x3c), .75))
    return c.png()
