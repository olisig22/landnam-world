"""Five songs of their own for Landnám, beside the main theme. Each has its own melody, metre, tempo and bass;
what they share is the sound: the old sound-chip voices, the bell, and the tuning of 7 equal steps to the octave.
Melodies are written in degrees of that tuning (7 = an octave up). Steps are sixteenth notes."""
import os
import sys

import numpy as np
from scipy.signal import butter, lfilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chip import SR, Track, pitch, save  # noqa: E402

T = "7"
p = lambda d: pitch(d, T)  # noqa: E731


def wind(t, start, steps, vol=0.05, seed=3):
    n = int(steps * t.step * SR)
    x = np.random.default_rng(seed).standard_normal(n)
    b, a = butter(2, 600 / (SR / 2))
    x = lfilter(b, a, x) * (0.5 + 0.5 * np.sin(np.linspace(0, 7, n)) ** 2)
    t.add("wind", start, x / np.abs(x).max(), vol)


# ------------------------------------------------------------------ Nazen (Beings): one life. A lone flute wanders;
# another voice joins it for a while (a meeting, a child); then the first goes on alone, a little higher.
def nazen(t, s, loop=False):
    roots = [0, -1, -3, -2, 0, -1, 2, 0]
    A = [(0, 6, 4), (6, 2, 5), (8, 4, 7), (12, 8, 6), (20, 4, 4), (24, 4, 2), (28, 4, 3), (32, 4, 4), (36, 12, 1),
         (48, 6, 4), (54, 2, 5), (56, 4, 8), (60, 8, 7), (68, 4, 5), (72, 4, 4), (76, 4, 2), (80, 4, 1), (84, 12, 0)]
    B = [(0, 12, 9), (12, 6, 8), (18, 6, 7), (24, 12, 6), (36, 6, 5), (42, 6, 4), (48, 12, 7), (60, 6, 9), (66, 6, 10),
         (72, 12, 8), (84, 12, 7)]
    C = [(0, 8, 2), (8, 4, 4), (12, 12, 5), (24, 6, 4), (30, 6, 2), (36, 12, 1), (48, 8, 2), (56, 4, 4), (60, 12, 7),
         (72, 6, 6), (78, 6, 5), (84, 12, 4)]

    def bars(s0, n, lead=None, shift=0, tick=False, duet=False, echo=False):
        for b in range(n):
            r = roots[b % 8]
            t.bass(s0 + b * 12, 3.6, p(r - 14), 0.26)
            t.bass(s0 + b * 12 + 4, 3.6, p(r - 10), 0.2)
            t.bass(s0 + b * 12 + 8, 3.6, p(r - 12), 0.2)
            if tick:
                t.drum(s0 + b * 12, "kick", 0.1)
        for st, du, d in lead or []:
            t.lead("p1", s0 + st, du, p(d + shift), 0.26, 0.5)
            if duet:  # the second being: a third below, a softer voice
                t.lead("p2", s0 + st, du, p(d + shift - 2), 0.14, 0.25)
            elif echo:
                t.bell("p2", s0 + st, min(du, 2), p(d + shift + 7), 0.05, 0.125, 2)
    plan = [(A, 0, 0, 0, 0), (B, 0, 1, 0, 0), (A, 0, 0, 0, 1)] if loop else [
        (A, 0, 0, 0, 0), (A, 0, 0, 0, 1), (B, 0, 0, 0, 1), (B, 0, 1, 0, 1),
        (C, 0, 0, 1, 0), (C, 0, 1, 1, 0), (A, 0, 1, 1, 0), (B, 0, 1, 1, 0),
        "alone", (A, 7, 0, 0, 1), (B, 0, 1, 0, 1), (A, 0, 0, 0, 0)]
    if not loop:
        bars(s, 4)
        for b in range(4):
            t.bell("p2", s + b * 12 + 6, 2, p(roots[b] + 9), 0.1, 0.125, 4)
        s += 48
    for part in plan:
        if part == "alone":  # the other voice is gone: four bars of bass and a few notes
            bars(s, 4, [(6, 6, 4), (30, 6, 2)])
            s += 48
            continue
        mel, sh, tk, du, ec = part
        bars(s, 8, mel, shift=sh, tick=tk, duet=du, echo=ec)
        s += 96
    if not loop:
        bars(s, 6, [(0, 36, 0)])
        s += 72
    return s


# ------------------------------------------------------------------ Aekagra (Society): talk. One voice calls, another
# answers; then many speak at once in a round; then the call again.
def aekagra(t, s, loop=False):
    CALL = [[(0, 2, 0), (2, 2, 2), (4, 4, 4), (8, 2, 5), (10, 2, 4), (12, 4, 2)],
            [(0, 2, 2), (2, 2, 4), (4, 4, 5), (8, 2, 7), (10, 2, 5), (12, 4, 4)]]
    ANS = [[(0, 2, 4), (2, 2, 5), (4, 4, 7), (8, 2, 5), (10, 2, 4), (12, 4, 5)],
           [(0, 2, 5), (2, 2, 4), (4, 2, 2), (6, 2, 1), (8, 8, 0)]]
    TOGETHER = [(0, 4, 7), (4, 4, 9), (8, 8, 8), (16, 4, 7), (20, 4, 5), (24, 8, 4),
                (32, 4, 5), (36, 4, 7), (40, 8, 9), (48, 6, 8), (54, 2, 7), (56, 8, 5)]
    rootsA, rootsB = [0, 0, 3, 3, 4, 4, 0, 0], [2, 2, 5, 5, 3, 3, 4, 4]

    def bed(s0, roots, drums=1):
        for b, r in enumerate(roots):
            for i in range(8):
                t.bass(s0 + b * 16 + 2 * i, 1.7, p(r - 14 + (7 if i % 2 else 0)), 0.24)
            if drums:
                for i, k in ((0, "kick"), (8, "kick"), (4, "snare"), (12, "snare")):
                    t.drum(s0 + b * 16 + i, k, 0.18 if k == "kick" else 0.09, seed=b * 16 + i)
                t.drum(s0 + b * 16 + 14, "hat", 0.03, seed=b)
                if drums > 1:
                    t.drum(s0 + b * 16 + 10, "kick", 0.12)

    def callres(s0, up=0):
        for k in range(2):
            for half in range(2):
                for st, du, d in CALL[k]:
                    t.lead("p1", s0 + k * 64 + half * 32 + st, du, p(d + half + up), 0.24, 0.25)
                for st, du, d in ANS[k]:
                    t.bell("p2", s0 + k * 64 + half * 32 + 16 + st, du, p(d + 7 + half + up), 0.2, 0.125, 4)

    def together(s0):
        for st, du, d in TOTAL_TWICE(TOGETHER):
            t.lead("p1", s0 + st, du, p(d), 0.24, 0.25)
            t.lead("p2", s0 + st, du, p(d - 2), 0.14, 0.5)

    def round_(s0):  # everyone at once: the same call starting at three different moments
        for v, (ch, lag, up, vol) in enumerate([("p1", 0, 0, 0.22), ("p2", 16, 2, 0.14), ("p2", 32, 4, 0.1)]):
            for rep in range(4):
                for st, du, d in CALL[rep % 2] + [(16 + a, b, c) for a, b, c in ANS[rep % 2]]:
                    if lag + rep * 32 + st < 128:
                        (t.lead if ch == "p1" else t.bell)(ch, s0 + lag + rep * 32 + st, du, p(d + up + 7 * (v == 2)), vol, 0.25)
    plan = ["A", "B", "A"] if loop else ["A", "B", "A", "R", "B2", "A2", "brk", "R", "B", "A2", "B2", "A"]
    if not loop:
        bed(s, [0, 0], drums=0)
        s += 32
    for part in plan:
        if part == "brk":
            bed(s, [0, 0, 3, 4], drums=1)
            s += 64
            continue
        if part in ("A", "A2"):
            bed(s, rootsA, 2 if part == "A2" else 1); callres(s, 1 if part == "A2" else 0)
        elif part in ("B", "B2"):
            bed(s, rootsB, 2 if part == "B2" else 1); together(s)
        else:
            bed(s, rootsA, 2); round_(s)
        s += 128
    if not loop:
        bed(s, [0], drums=0)
        t.bell("p1", s, 14, p(0), 0.22, 0.25, 6)
        s += 16
    return s


def TOTAL_TWICE(m):
    return m + [(st + 64, du, d) for st, du, d in m]


# ------------------------------------------------------------------ Ormi (Annals): time. The bass only falls, as years go;
# the same long tune comes back an octave higher each time, with one more voice: a generation more.
def ormi(t, s, loop=False):
    L = [(0, 12, 4), (12, 4, 3), (16, 16, 2), (32, 8, 4), (40, 8, 5), (48, 16, 4), (64, 12, 7), (76, 4, 6), (80, 16, 5),
         (96, 8, 4), (104, 8, 2), (112, 16, 1), (128, 12, 4), (140, 4, 5), (144, 16, 7), (160, 8, 8), (168, 8, 7),
         (176, 16, 5), (192, 12, 4), (204, 4, 2), (208, 16, 1), (224, 32, 0)]
    fall = [0, -1, -2, -3]

    def bed(s0, bars, kick, arp=True):
        for b in range(bars):
            r = fall[(b // 2) % 4]
            t.bass(s0 + b * 16, 7.6, p(r - 14), 0.3)
            t.bass(s0 + b * 16 + 8, 7.6, p(r - 14 + 4), 0.22)
            if arp:
                t.arp("p2", s0 + b * 16, 16, [p(r + k - 7) for k in (0, 2, 4, 2)], 0.035, 0.5, 8)
            if kick:
                t.drum(s0 + b * 16, "kick", 0.16)
    gens = [(-7, 0.3, 0.5, False, False), (0, 0.24, 0.25, True, False), "count", (7, 0.2, 0.125, True, True)]
    if loop:
        gens = [(-7, 0.3, 0.5, False, False), (0, 0.24, 0.25, True, False)]
    if not loop:
        bed(s, 2, False, arp=False)
        wind(t, s, 32, 0.04)
        s += 32
    for g in gens:
        if g == "count":  # the annals counting: a bell for each year, a little higher each time
            bed(s, 16, True)
            for i in range(32):
                t.bell("p1", s + i * 8, 4, p(i % 7 + (i // 7)), 0.12, 0.25, 4)
            s += 256
            continue
        oct_, vol, duty, kick, under = g
        bed(s, 16, kick)
        for st, du, d in L:
            t.lead("p1", s + st, du, p(d + oct_), vol, duty)
            if under:  # the earlier generations still sound beneath
                t.lead("p2", s + st, du, p(d + oct_ - 7), 0.1, 0.5)
        s += 256
    if not loop:
        wind(t, s, 32, 0.05, seed=4)
        t.bass(s, 30, p(-14), 0.28)
        s += 32
    return s


# ------------------------------------------------------------------ Aenaun (Inventions): trying. The tune starts, breaks off,
# starts again (most work comes to nothing), until it runs all the way; then the workshop hammers on.
def aenaun(t, s, loop=False):
    roots = [0, -2, 3, 1]
    RUN = [0, 2, 4, 7, 4, 2, 0, 2, 0, 2, 4, 7, 9, 7, 4, 2]
    LEAD = [(0, 3, 7), (3, 3, 6), (6, 2, 4), (8, 2, 5), (10, 6, 7), (16, 3, 9), (19, 3, 8), (22, 2, 7), (24, 8, 5),
            (32, 3, 7), (35, 3, 6), (38, 2, 4), (40, 2, 5), (42, 6, 4), (48, 3, 2), (51, 3, 1), (54, 2, 2), (56, 8, 0)]

    def bed(s0, bars, run=True, drums=True, hammer=False):
        for b in range(bars):
            r = roots[(b // 2) % 4]
            for st in (0, 3, 6, 8, 11, 14):
                t.bass(s0 + b * 16 + st, 1.6, p(r - 14 + (4 if st in (6, 14) else 0)), 0.26)
            if run:
                for i, k in enumerate(RUN):
                    t.bell("p2", s0 + b * 16 + i, 1, p(r + k), 0.07, 0.125, 1)
            if drums:
                for i in (0, 4, 8, 12):
                    t.drum(s0 + b * 16 + i, "kick", 0.16)
                for i in (4, 12):
                    t.drum(s0 + b * 16 + i, "snare", 0.08, seed=b + i)
            if hammer:
                for i in (2, 7, 10, 15):
                    t.bell("p1", s0 + b * 16 + i, 0.5, p(r + 14), 0.08, 0.5, 1)

    def tries(s0, up=0):  # 8 bars: the first notes again and again, cut short, each time a little further
        for k, n in enumerate((3, 4, 5, 7)):
            for st, du, d in LEAD[:n]:
                t.lead("p1", s0 + k * 32 + st, du, p(d + up), 0.22, 0.25)
        bed(s0, 8)

    def whole(s0, up=0):
        bed(s0, 16)
        for rep in range(4):
            for st, du, d in LEAD:
                t.lead("p1", s0 + rep * 64 + st, du, p(d + up + (7 if rep == 3 else 0)), 0.22, 0.25)
    plan = ["tries", "whole"] if loop else ["intro", "tries", "whole", "break", "run", "tries1", "whole1", "work",
                                              "break", "run", "whole7", "outro"]
    for part in plan:
        if part == "intro":
            bed(s, 4, drums=False); s += 64
        elif part.startswith("tries"):
            tries(s, int(part[5:] or 0)); s += 128
        elif part.startswith("whole"):
            whole(s, int(part[5:] or 0)); s += 256
        elif part == "break":
            bed(s, 2, run=False); s += 32
        elif part == "run":
            bed(s, 8); s += 128
        elif part == "work":  # the workshop: the tune in long notes over the hammering
            bed(s, 16, hammer=True)
            for st, du, d in LEAD[::2]:
                for rep in range(4):
                    t.lead("p1", s + rep * 64 + st * 1, du * 2, p(d - 7 + rep % 2), 0.2, 0.5)
            s += 256
        elif part == "outro":
            bed(s, 4, drums=False)
            t.bell("p1", s + 48, 14, p(7), 0.22, 0.125, 6)
            s += 64
    return s


# ------------------------------------------------------------------ Thulyae (Winter): the cold. A clear five-note figure over a
# drone; it thins out as food stops growing, the slow tune holds on, and at the end the figure comes back warmer: spring.
def thulyae(t, s, loop=False):
    FIG = [7, 9, 11, 9, 8]
    roots = [0, 0, -2, -2, -1, -1, -3, -3]
    SLOW = [(0, 20, 4), (20, 10, 2), (30, 10, 3), (40, 20, 1), (60, 20, 0),
            (80, 20, 4), (100, 10, 5), (110, 10, 7), (120, 20, 6), (140, 20, 4)]

    def bed(s0, bars, fig=FIG, warm=False):
        for b in range(bars):
            r = roots[b % 8] + (2 if warm else 0)
            t.bass(s0 + b * 20, 19.5, p(r - 14), 0.24)
            if warm:
                t.bass(s0 + b * 20 + 10, 9.5, p(r - 10), 0.16)
            for i, k in enumerate(fig):
                if k is not None:
                    t.bell("p2", s0 + b * 20 + 4 * i, 3, p(r + k), 0.09, 0.125, 3)

    def slow(s0, up, vol, duty):
        for st, du, d in SLOW:
            t.lead("p1", s0 + st, du, p(d + up), vol, duty)
    plan = ["fig", "low", "high"] if loop else ["intro", "fig", "low", "high", "thin", "thinner", "alone", "spring", "outro"]
    for part in plan:
        if part == "intro":
            wind(t, s, 40, 0.05); bed(s, 2, fig=[]); s += 40
        elif part == "fig":
            bed(s, 8); s += 160
        elif part == "low":
            bed(s, 8); slow(s, -7, 0.26, 0.5); s += 160
        elif part == "high":
            bed(s, 8); slow(s, 0, 0.2, 0.25); wind(t, s, 160, 0.03, seed=9); s += 160
        elif part == "thin":
            bed(s, 8, fig=[7, None, 11, None, 8]); slow(s, -7, 0.22, 0.5); s += 160
        elif part == "thinner":
            bed(s, 8, fig=[7, None, None, None, 8]); wind(t, s, 160, 0.04, seed=5); s += 160
        elif part == "alone":
            bed(s, 4, fig=[]); slow(s, -7, 0.2, 0.5); s += 80
        elif part == "spring":
            bed(s, 8, fig=[7, 9, 11, 12, 11], warm=True); slow(s, 2, 0.2, 0.25); s += 160
        elif part == "outro":
            t.bass(s, 30, p(-12), 0.24); t.bell("p1", s, 20, p(9), 0.12, 0.125, 8); s += 40
    return s


# ------------------------------------------------------------------ Qoly (good years): warmth and plenty. A dance in 6/8.
# It starts from one small figure, like a seed; every few bars another voice grows in, until the whole field is
# dancing; then it is gathered in.
def qoly(t, s, loop=False):
    SEED = [(0, 2, 0), (6, 2, 4), (9, 2, 2)]
    M = [(0, 3, 4), (3, 3, 5), (6, 3, 7), (9, 3, 5), (12, 6, 4), (18, 3, 2), (21, 3, 4), (24, 3, 5), (27, 3, 7),
         (30, 6, 9), (36, 6, 7), (42, 3, 5), (45, 3, 4), (48, 3, 2), (51, 3, 4), (54, 6, 5), (60, 3, 4), (63, 3, 2),
         (66, 6, 1), (72, 3, 2), (75, 3, 4), (78, 3, 5), (81, 3, 7), (84, 12, 4)]
    N = [(0, 6, 9), (6, 3, 8), (9, 3, 7), (12, 6, 8), (18, 6, 9), (24, 3, 11), (27, 3, 9), (30, 6, 8), (36, 12, 7),
         (48, 6, 9), (54, 3, 8), (57, 3, 7), (60, 6, 5), (66, 6, 4), (72, 6, 5), (78, 6, 7), (84, 12, 7)]
    rootsA, rootsB = [0, 0, 3, 3, 4, 4, 0, 0], [2, 2, 5, 4, 3, 3, 0, 0]

    def bed(s0, roots, seed=True, drums=0):
        for b, r in enumerate(roots):
            t.bass(s0 + b * 12, 4.6, p(r - 14), 0.26)
            t.bass(s0 + b * 12 + 6, 2.6, p(r - 10), 0.2)
            t.bass(s0 + b * 12 + 9, 2.6, p(r - 12), 0.18)
            if seed:
                for st, du, d in SEED:
                    t.bell("p2", s0 + b * 12 + st, du, p(r + d + 7), 0.08, 0.125, 2)
            if drums:
                t.drum(s0 + b * 12, "kick", 0.16)
                t.drum(s0 + b * 12 + 3, "hat", 0.025, seed=b)
                if drums > 1:
                    t.drum(s0 + b * 12 + 6, "snare", 0.08, seed=b + 6)
                    t.drum(s0 + b * 12 + 9, "kick", 0.1)

    def mel(s0, m, up=0, vol=0.24, duty=0.5, harm=False, round_=False):
        for st, du, d in m:
            t.lead("p1", s0 + st, du, p(d + up), vol, duty)
            if harm:
                t.bell("p2", s0 + st, du, p(d + up + 2), 0.1, 0.25, 4)
        if round_:  # the field full: the tune again, a bar behind, in the bell
            for st, du, d in m:
                if st + 12 < 96:
                    t.bell("p2", s0 + st + 12, du, p(d + up + 7), 0.09, 0.125, 4)
    plan = ["M", "N", "M+"] if loop else ["seed", "M", "M+", "N", "Mfull", "round", "break", "N", "M7", "round",
                                           "N", "Mfull", "gather"]
    for part in plan:
        if part == "seed":
            bed(s, rootsA); s += 96
        elif part == "M":
            bed(s, rootsA, drums=1); mel(s, M); s += 96
        elif part == "M+":
            bed(s, rootsA, drums=1); mel(s, M, harm=True); s += 96
        elif part == "N":
            bed(s, rootsB, drums=2); mel(s, N, vol=0.22, duty=0.25); s += 96
        elif part == "Mfull":
            bed(s, rootsA, drums=2); mel(s, M, harm=True); s += 96
        elif part == "M7":
            bed(s, rootsA, drums=2); mel(s, M, up=7, vol=0.2, duty=0.25); s += 96
        elif part == "round":
            bed(s, rootsA, drums=2); mel(s, M, round_=True); s += 96
        elif part == "break":
            bed(s, rootsA[:4], drums=0); s += 48
        elif part == "gather":  # brought in: the last phrase slowly, then rest
            bed(s, [0, 4, 0, 0], drums=0, seed=False)
            for st, du, d in [(0, 6, 4), (6, 6, 2), (12, 12, 1), (24, 24, 0)]:
                t.lead("p1", s + st, du, p(d), 0.22, 0.5)
            s += 48
    return s


SONGS = {  # file name, page tab, tempo, echo, function
    "02 Nazen": ("beings", 76, 0.35, nazen),
    "03 Aekagra": ("society", 116, 0.25, aekagra),
    "04 Ormi": ("annals", 64, 0.45, ormi),
    "05 Aenaun": ("inventions", 140, 0.2, aenaun),
    "06 Thulyae": ("winter", 70, 0.5, thulyae),
    "07 Qoly": ("plenty", 92, 0.3, qoly),
}


def render(fn, bpm, echo, loop):
    probe = Track(bpm, steps=4000)
    steps = fn(probe, 0, loop)
    t = Track(bpm, steps=steps, tail=3.0 if loop else 1.5)
    fn(t, 0, loop)
    x = t.mix(hp=40, lp=11000, echo=(t.step * 3, echo), fade=not loop)
    if loop:
        n = int(round(steps * t.step * SR))
        y = x[:n].copy()
        y[:len(x) - n] += x[n:]
        x = y / np.abs(y).max() * 0.55
    return x


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out + "/loops", exist_ok=True)
    for name, (tab, bpm, echo, fn) in SONGS.items():
        x = render(fn, bpm, echo, False)
        save(f"{out}/{name}", x)
        save(f"{out}/loops/{tab}", render(fn, bpm, echo, True), loop=True)
        print(name, f"{int(len(x) / SR // 60)}:{int(len(x) / SR % 60):02d}")
