"""Strict 8-bit style: the sound chips of 80s/90s game consoles, rebuilt from their rules, not from any game.
Envelopes move in 1/60 s frames with 16 volume steps, the triangle bass has 32 steps, noise comes from a
15-bit shift register, and chords are played as fast arpeggios, as those chips had only a few voices.
The melody is our own, written in degrees of a Lydian scale, so it can be played in ordinary tuning or in
7 equal steps to the octave (a tuning no Earth music uses)."""
import subprocess

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, butter, resample_poly

SR = 44100
FRAME = SR // 60
LYD = [0, 2, 4, 6, 7, 9, 11]
D4 = 293.66


def pitch(deg, tuning="12"):
    if tuning == "7":
        return D4 * 2 ** (deg / 7)
    o, k = divmod(deg, 7)
    return D4 * 2 ** ((LYD[k] + 12 * o) / 12)


def frames_env(n, start=15, decay_every=2, sustain=0, hold_frames=None):
    """NES-style volume: starts at `start` (0-15) and drops one step every `decay_every` frames to `sustain`;
    after hold_frames (note off) it falls to 0 quickly."""
    nf = n // FRAME + 1
    lv = np.empty(nf)
    v = float(start)
    for i in range(nf):
        if hold_frames is not None and i >= hold_frames:
            v = max(0, v - 3)
        elif decay_every and i % decay_every == decay_every - 1:
            v = max(sustain, v - 1)
        lv[i] = v
    return np.repeat(np.round(lv) / 15.0, FRAME)[:n]


def pulse(f, n, duty=0.125, vib_after=None, vib=0.0):
    t = np.arange(n) / SR
    fm = f * (1 + (vib * np.sin(2 * np.pi * 6 * t) * (t > vib_after) if vib_after is not None else 0))
    ph = np.cumsum(fm / SR) % 1
    return np.where(ph < duty, 1.0, -1.0)


def tri32(f, n):
    ph = np.cumsum(np.full(n, f / SR)) % 1
    tri = 1 - 2 * np.abs(2 * ph - 1)
    return np.round(tri * 7.5) / 7.5  # 4-bit stepped, like the NES triangle


def wave(table, f, n):
    ph = (np.cumsum(np.full(n, f / SR)) % 1 * len(table)).astype(int)
    return table[ph]


def lfsr(n, period=8, seed=1, short=False):
    reg, out = seed, np.empty(n // period + 1)
    tap = 6 if short else 1
    for i in range(len(out)):
        bit = (reg ^ (reg >> tap)) & 1
        reg = (reg >> 1) | (bit << 14)
        out[i] = 1.0 if reg & 1 else -1.0
    return np.repeat(out, period)[:n]


class Track:
    def __init__(self, bpm, steps, tail=1.5):
        self.step = 60 / bpm / 4
        self.n = int((steps * self.step + tail) * SR)
        self.ch = {}

    def add(self, ch, step, sig, vol):
        i0 = int(round(step * self.step * SR))
        b = self.ch.setdefault(ch, np.zeros(self.n))
        n = min(len(sig), self.n - i0)
        if n > 0:
            b[i0:i0 + n] += sig[:n] * vol

    def bell(self, ch, step, dur, f, vol=0.25, duty=0.125, decay=3, vib=0.0):
        n = int((dur * self.step + 0.6) * SR)
        hold = int(dur * self.step * 60)
        e = frames_env(n, 15, decay, 2, hold + 20)
        self.add(ch, step, pulse(f, n, duty, vib_after=0.18, vib=vib) * e, vol)

    def lead(self, ch, step, dur, f, vol=0.22, duty=0.25):
        n = int((dur * self.step + 0.1) * SR)
        e = frames_env(n, 13, 6, 8, int(dur * self.step * 60))
        self.add(ch, step, pulse(f, n, duty, vib_after=0.25, vib=0.008) * e, vol)

    def bass(self, step, dur, f, vol=0.45):
        n = int(dur * self.step * SR)
        e = np.ones(n)
        e[-int(0.01 * SR):] = 0  # the triangle has no volume: it is on or off
        self.add("tri", step, tri32(f, n) * e, vol)

    def arp(self, ch, step, dur, freqs, vol=0.12, duty=0.5, rate=2):
        """A chord as a fast arpeggio: one note per `rate` frames."""
        n = int(dur * self.step * SR)
        seg = FRAME * rate
        sig = np.zeros(n)
        for i in range(0, n, seg):
            f = freqs[(i // seg) % len(freqs)]
            m = min(seg, n - i)
            sig[i:i + m] = pulse(f, m, duty)
        e = frames_env(n, 11, 4, 4, int(dur * self.step * 60))
        self.add(ch, step, sig * e, vol)

    def drum(self, step, kind, vol=0.3, seed=1):
        if kind == "kick":  # triangle dropping in pitch, as on the NES
            n = int(0.12 * SR)
            t = np.arange(n) / SR
            f = 180 * np.exp(-t * 30) + 45
            sig = (1 - 2 * np.abs(2 * (np.cumsum(f / SR) % 1) - 1))
            self.add("noise", step, np.round(sig * 7.5) / 7.5 * np.exp(-t * 14), vol * 1.4)
            return
        n = int({"hat": 0.05, "snare": 0.16}[kind] * SR)
        e = frames_env(n, 15, {"hat": 1, "snare": 2}[kind], 0)
        self.add("noise", step, lfsr(n, 4 if kind == "hat" else 12, seed) * e, vol)

    def mix(self, hp=30, lp=14000, crush=None, echo=None, fade=True):
        out = sum(self.ch.values())
        if echo:  # (delay seconds, feedback) with a darkened return, like a 16-bit console's echo unit
            d, fb = int(echo[0] * SR), echo[1]
            bl, al = butter(1, 3000 / (SR / 2))
            y = out.copy()
            tap = out.copy()
            for k in range(1, 6):
                tap = lfilter(bl, al, tap) * fb
                if d * k < len(y):
                    y[d * k:] += tap[:-d * k]
            out = y
        if crush:  # fewer samples per second and fewer bits, as an old sound chip would give
            rate, bits = crush
            src = (np.floor(np.arange(len(out)) * rate / SR) * SR / rate).astype(int)
            q = 2 ** (bits - 1)
            out = np.round(out[src] / np.abs(out).max() * q) / q
        b, a = butter(2, [hp / (SR / 2), lp / (SR / 2)], btype="band")
        out = lfilter(b, a, out)
        if fade:
            k = int(1.0 * SR)
            out[-k:] *= np.linspace(1, 0, k)
        return out / np.abs(out).max() * 0.9


def save(path, x, loop=False):
    wavfile.write(path + ".wav", SR, (x * 32767).astype(np.int16))
    if loop:  # no loudness processing that could change the edges; mono and light, for the page
        cmd = ["-ac", "1", "-b:a", "96k"]
    else:
        cmd = ["-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "192k"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path + ".wav"] + cmd + [path + ".mp3"], check=True)
