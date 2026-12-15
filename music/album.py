"""Landnám, the soundtrack: one theme, arranged for each part of the page, plus the kinds' calls.
All composed here; tuning: 7 equal steps to the octave. Album versions have an intro and an ending;
loop versions are cut to a whole number of bars with the echo tail folded back to the start, so they repeat
without a seam on the site."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chip import SR, Track, pitch, save  # noqa: E402

T = "7"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out") + "/"
MOTIF = [(0, 3, 4), (3, 3, 5), (6, 2, 7), (8, 6, 6), (14, 2, 4), (16, 3, 2), (19, 3, 4), (22, 2, 5), (24, 8, 4)]
ANSWER = [(0, 3, 4), (3, 3, 5), (6, 2, 7), (8, 4, 9), (12, 4, 8), (16, 6, 7), (22, 2, 5), (24, 8, 6)]
ENDING = [(0, 3, 4), (3, 3, 5), (6, 2, 7), (8, 6, 6), (14, 2, 5), (16, 3, 4), (19, 3, 2), (22, 2, 1), (24, 8, 0)]
HIGH = [(0, 8, 9), (8, 4, 10), (12, 4, 9), (16, 12, 7), (28, 4, 8), (32, 8, 9), (40, 4, 11), (44, 4, 10), (48, 16, 9)]
COUNTER = [(0, 8, 2), (8, 8, 1), (16, 8, 0), (24, 8, -1)]  # a slow second voice, for Society
ROOTS_A = [0, -2, 0, 3, 0, -2, 1, 0]
ROOTS_B = [3, 2, -2, 1]

TRACKS = {
    # name: (tab, bpm, settings)
    "Landnam":  ("news", 100, dict(drums=2, lead_duty=0.25, echo=0.3, bass="walk")),
    "Nazen":    ("beings", 84, dict(drums=0, lead_duty=0.125, echo=0.4, bass="long", oct=0, sparse=True)),
    "Aekagra":  ("society", 104, dict(drums=2, lead_duty=0.25, echo=0.25, bass="walk", counter=True, arp=True)),
    "Ormi":     ("annals", 72, dict(drums=0, lead_duty=0.5, echo=0.5, bass="drone", oct=-7, sparse=True)),
    "Aenaun":   ("inventions", 132, dict(drums=3, lead_duty=0.125, echo=0.2, bass="walk", arp=True, quick=True)),
    "Thulyae":  ("winter", 80, dict(drums=1, lead_duty=0.5, echo=0.45, bass="drone", oct=-7, cold=True)),
}


def beds(t, s, r, o, busy):
    if o["bass"] == "walk":
        for st, k, du in [(0, 0, 5), (6, 0, 2), (8, 4, 5), (14, 7, 2)]:
            t.bass(s + st, du, pitch(r + k - 14, T), 0.3)
    elif o["bass"] == "long":
        t.bass(s, 7, pitch(r - 14, T), 0.26)
        t.bass(s + 8, 7, pitch(r + 4 - 14, T), 0.22)
    else:  # drone: the root held under the whole bar
        t.bass(s, 15.5, pitch(r - 14, T), 0.28)
    d = o["drums"]
    if d >= 1:
        t.drum(s, "kick", 0.18)
    if d >= 2 and busy:
        t.drum(s + 10, "kick", 0.14)
        t.drum(s + 8, "snare", 0.1, seed=s)
    if d >= 3 and busy:
        for i in (2, 6, 11, 14):
            t.drum(s + i, "hat", 0.035, seed=s + i)
        t.drum(s + 12, "snare", 0.06, seed=s + 12)
    if o.get("arp") and busy:
        t.arp("p2", s, 16, [pitch(r + k, T) for k in (0, 2, 4, 7)], 0.045, 0.5, 2 if o.get("quick") else 4)


def phrase(t, s, notes, o, vol=0.3, shift=0):
    for st, du, deg in notes:
        if o.get("sparse") and du < 3 and st % 4:
            continue  # the quiet versions leave out the small passing notes
        f = pitch(deg + o.get("oct", 0) + shift, T)
        t.bell("p1", s + st, du, f, vol, o["lead_duty"], 6 if o.get("cold") else 5, vib=0.006)
        t.bell("p2", s + st + 3, du, f, 0.07, o["lead_duty"], 5)
        if o.get("quick") and du >= 6:  # Inventions: long notes break into a quick figure
            for k, dd in enumerate((2, 1, 2)):
                t.bell("p1", s + st + 2 + 2 * k, 1.5, pitch(deg + dd + o.get("oct", 0) + shift, T), 0.18, 0.125, 3)


def body(t, s, o, variation=0):
    for i, ph in enumerate([MOTIF, ANSWER, MOTIF, ENDING if variation == 2 else ANSWER]):
        phrase(t, s + i * 32, ph, o, shift=7 if variation == 1 and not o.get("oct") else 0)
    if o.get("counter"):
        for i in range(4):
            for st, du, deg in COUNTER:
                t.bell("p2", s + i * 32 + st, du, pitch(deg + 7, T), 0.1, 0.5, 8)
    for bar, r in enumerate(ROOTS_A):
        beds(t, s + bar * 16, r, o, bar >= 2 or variation > 0)
    s += 128
    phrase(t, s, HIGH, o, 0.26)
    for bar, r in enumerate(ROOTS_B):
        if not o.get("arp"):
            t.arp("p2", s + bar * 16, 16, [pitch(r + k, T) for k in (0, 2, 4, 2)], 0.045, 0.5, 6)
        beds(t, s + bar * 16, r, o, False)
    return s + 64


def album_version(name, bpm, o):
    bodies = 3 if bpm < 110 else 4
    t = Track(bpm, steps=32 + 192 * bodies + 64)
    for bar in range(2):
        t.bell("p1", bar * 16, 6, pitch(0 + o.get("oct", 0), T), 0.24, o["lead_duty"], 5)
        t.bell("p1", bar * 16 + 8, 6, pitch(-3 + bar + o.get("oct", 0), T), 0.2, o["lead_duty"], 5)
        t.bass(bar * 16, 14, pitch(-14, T), 0.28)
    s = 32
    for v in range(bodies):
        s = body(t, s, o, variation=[0, 1, 0, 1][v])
    phrase(t, s, ENDING, o)
    for bar, r in enumerate([0, 0]):
        beds(t, s + bar * 16, r, o, False)
    t.bell("p1", s + 32, 12, pitch(o.get("oct", 0), T), 0.22, o["lead_duty"], 7)
    t.bass(s + 32, 12, pitch(-14, T), 0.28)
    return t.mix(hp=40, lp=11000, echo=(t.step * 4, o["echo"]))


def main_long():
    """The main theme (News), about five minutes: the theme, its variations, the nine kinds calling in turn and the
    bell answering each, a calmer bridge, and the theme to close."""
    o = TRACKS["Landnam"][2]
    bpm = 100
    plan = [("body", dict(o), 0), ("body", dict(o), 1), ("calls", None, 0), ("body", dict(o, counter=True), 0),
            ("bridge", None, 0), ("body", dict(o, drums=0, bass="long", sparse=True), 0), ("body", dict(o, arp=True), 1),
            ("calls", None, 1), ("body", dict(o, counter=True, drums=3), 1), ("body", dict(o), 2)]
    t = Track(bpm, steps=32 + 192 * 8 + 2 * 9 * 32 + 128 + 64)
    for bar in range(2):
        t.bell("p1", bar * 16, 6, pitch(0, T), 0.24, o["lead_duty"], 5)
        t.bell("p1", bar * 16 + 8, 6, pitch(-3 + bar, T), 0.2, o["lead_duty"], 5)
        t.bass(bar * 16, 14, pitch(-14, T), 0.28)
    s = 32
    for kind, oo, v in plan:
        if kind == "body":
            s = body(t, s, oo, variation=v)
        elif kind == "calls":  # every kind's call, and the bell answering with the theme's first notes
            for i, look in enumerate(LOOKS.values()):
                if v and i % 2:
                    continue
                notes, duty = call(look)
                r = ROOTS_A[i % 8]
                t.bass(s, 30, pitch(r - 14, T), 0.22)
                for st, du, f in notes:
                    t.bell("p1", s + st, du, f, 0.3, duty, 5)
                for st, du, deg in MOTIF[:4]:
                    t.bell("p2", s + 16 + st, du, pitch(deg + r, T), 0.14, 0.25, 6)
                t.drum(s, "kick", 0.14)
                s += 32
        elif kind == "bridge":
            for bar, r in enumerate(ROOTS_B + ROOTS_B):
                t.arp("p2", s + bar * 16, 16, [pitch(r + k, T) for k in (0, 2, 4, 7)], 0.05, 0.5, 4)
                beds(t, s + bar * 16, r, dict(o, drums=1), False)
            for st, du, deg in HIGH + [(64 + a, b, c - 2) for a, b, c in HIGH]:
                t.lead("p1", s + st, du, pitch(deg, T), 0.22, 0.5)
            s += 128
    t.bell("p1", s, 12, pitch(0, T), 0.22, o["lead_duty"], 7)
    t.bass(s, 12, pitch(-14, T), 0.28)
    t.n = min(t.n, int((s + 24) * t.step * SR))
    for k in t.ch:
        t.ch[k] = t.ch[k][:t.n]
    return t.mix(hp=40, lp=11000, echo=(t.step * 4, o["echo"]))


def loop_version(bpm, o):
    """One body, exactly 12 bars, its tail folded back onto its start: it repeats with no seam."""
    t = Track(bpm, steps=192, tail=3.0)
    body(t, 0, o)
    x = t.mix(hp=40, lp=11000, echo=(t.step * 4, o["echo"]), fade=False)
    n = int(round(192 * t.step * SR))
    y = x[:n].copy()
    tail = x[n:]
    y[:len(tail)] += tail
    return y / np.abs(y).max() * 0.9


def call(look, tuning=T):
    """A kind's call: three notes drawn from its body (the same rule runs on the page, in the browser).
    It follows from the look alone, which was drawn at random, never from the model."""
    n1 = int(look["hue"] * 7) % 7
    step = (1 + int(look["limbs"] * 3)) * (1 if look["eyes"] > 0.5 else -1)
    n2 = n1 + step
    n3 = n1 + int(look["crown"] * 5) - 1
    octave = -7 if look["size"] > 0.66 else (7 if look["size"] < 0.2 else 0)
    duty = [0.125, 0.25, 0.5][min(2, int(look["voice"] * 3))]
    rhythm = [(0, 2), (2, 2), (4, 6)] if look["form"] < 0.5 else [(0, 3), (3, 1), (4, 6)]
    return [(st, du, pitch(n + octave, tuning)) for (st, du), n in zip(rhythm, (n1, n2, n3))], duty


LOOKS = {
    "Suromiin": {"size": 0.98, "limbs": 0.6, "hue": 0.32, "skin": 0.96, "eyes": 0.13, "voice": 0.56, "form": 0.79, "crown": 0.67},
    "Wifeir": {"size": 0.28, "limbs": 0.72, "hue": 0.99, "skin": 0.89, "eyes": 0.37, "voice": 0.62, "form": 0.77, "crown": 0.63},
    "Kasuun": {"size": 0.68, "limbs": 0.31, "hue": 0.64, "skin": 0.22, "eyes": 0.37, "voice": 0.54, "form": 0.33, "crown": 0.02},
    "Taixbein": {"size": 0.48, "limbs": 0.05, "hue": 0.0, "skin": 0.05, "eyes": 0.77, "voice": 0.19, "form": 0.36, "crown": 0.38},
    "Kilyar": {"size": 0.14, "limbs": 0.55, "hue": 0.86, "skin": 0.11, "eyes": 0.98, "voice": 0.05, "form": 0.03, "crown": 0.21},
    "Motamoin": {"size": 0.14, "limbs": 0.17, "hue": 0.76, "skin": 0.99, "eyes": 0.78, "voice": 0.84, "form": 0.84, "crown": 0.94},
    "Hakiir": {"size": 0.54, "limbs": 0.9, "hue": 0.15, "skin": 0.7, "eyes": 1.0, "voice": 0.7, "form": 0.23, "crown": 0.67},
    "Ranair": {"size": 0.3, "limbs": 0.04, "hue": 0.49, "skin": 0.68, "eyes": 0.46, "voice": 0.61, "form": 0.04, "crown": 0.95},
    "Zenzenin": {"size": 0.12, "limbs": 0.81, "hue": 0.36, "skin": 0.02, "eyes": 0.7, "voice": 0.1, "form": 0.08, "crown": 0.96},
}


def nine_voices():
    """Each kind's call, then the bell answers it with the theme's first figure: a slow round of all nine."""
    bpm = 92
    t = Track(bpm, steps=16 * (2 + 2 * 9 + 2))
    s = 32
    for i, (kind, look) in enumerate(LOOKS.items()):
        notes, duty = call(look)
        r = ROOTS_A[i % 8]
        t.bass(s, 30, pitch(r - 14, T), 0.22)
        for st, du, f in notes:
            t.bell("p1", s + st, du, f, 0.3, duty, 5)
        for st, du, deg in MOTIF[:4]:
            t.bell("p2", s + 16 + st, du, pitch(deg + r, T), 0.14, 0.25, 6)
        if i >= 2:
            t.drum(s, "kick", 0.15)
            t.drum(s + 16, "kick", 0.12)
        s += 32
    t.bell("p1", s, 14, pitch(0, T), 0.22, 0.25, 7)
    t.bass(s, 14, pitch(-14, T), 0.26)
    return t.mix(hp=40, lp=11000, echo=(t.step * 4, 0.4))


if __name__ == "__main__":
    os.makedirs(OUT + "loops", exist_ok=True)
    x = main_long()
    save(f"{OUT}01 Landnam", x)
    save(f"{OUT}loops/news", loop_version(100, TRACKS["Landnam"][2]) * 0.6, loop=True)
    print("Landnam", f"{int(len(x) / SR // 60)}:{int(len(x) / SR % 60):02d}")
