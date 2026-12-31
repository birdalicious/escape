"""music/ - the blob army band. Original tunes, written in `score()` notation (note:length in sixteenths, bars checked).

menu.ogg     B flat major march, 116 bpm, 44 bars = 91.0 s loop: street beat - A - A' (clarinet in thirds) - B (kazoo and tuba tease, whistle answers) - A'' tutti - trio with humming blobs
escape.ogg   D minor, 96 bpm, 36 bars = 90.0 s loop: tip-toe bass and ticking clock - bassoon - clarinet - tension building to a dead stop - innocent whistling
victory.ogg  12 s fanfare on the march theme       defeat.ogg  8 s: the same theme, minor, wah-wah trombone and one last flat tuba
"""
import os
import subprocess
import zlib
import numpy as np
from dsp import *
from instruments import *
from voicebox import speak, SPEAKER

PC = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
QUAL = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "o7": (0, 3, 6, 9), "m6": (0, 3, 7, 9)}


def chord(sym):
    root = PC[sym[0]]
    i = 1
    while i < len(sym) and sym[i] in "#b":
        root += 1 if sym[i] == "#" else -1
        i += 1
    return [(root + q) % 12 for q in QUAL[sym[i:]]]


def voicing(sym, near, k=3):
    """k chord tones packed as closely as possible around `near` (leaves out the fifth of a seventh chord first)."""
    pcs = chord(sym)
    if len(pcs) > k:
        pcs = [pcs[0], pcs[1], pcs[3]][:k]
    return sorted(min((m for m in range(near - 12, near + 13) if m % 12 == p), key=lambda m: abs(m - near)) for p in pcs)


class Band:
    """Tracks are mono; every track is levelled by loudness, then panned and sent to the hall."""

    def __init__(self, name, bpm, bars, loop=True, dur=None):
        self.r = rng("music/" + name)
        self.u = 60.0 / bpm / 4
        self.loop = loop
        self.n = int(round((bars * 16 * self.u if dur is None else dur) * SR))
        self.tr = {}
        self.cache = {}

    def put(self, track, y, t, g=1.0, push=0.0):
        """t in sixteenths from the start; push in seconds."""
        buf = self.tr.setdefault(track, np.zeros(self.n))
        (addc if self.loop else add)(buf, y, t * self.u + push, g)

    def shot(self, track, t, make, key, g=1.0, human=.004, robins=3):
        """Strike / short note with `robins` alternating takes."""
        i = self.cache.get(("n", key), 0)
        self.cache["n", key] = i + 1
        k = (key, i % robins)
        if k not in self.cache:
            self.cache[k] = make()
        self.put(track, self.cache[k], t, g * self.r.uniform(.93, 1.05), self.r.normal(0, human))

    def solo(self, track, kind, bar, text, shift=0, g=1.0, split=6, **kw):
        """A melody, phrased at the rests; mainly for blown instruments."""
        ns_ = [(a, d, m + shift, x, s, l) for a, d, m, x, s, l in score(text)]
        phrase = [ns_[0]]
        for q in ns_[1:] + [None]:
            if q is None or q[0] - (phrase[-1][0] + phrase[-1][1]) >= split:
                y, t0 = line(kind, phrase, self.r, self.u, **kw)
                self.put(track, y, bar * 16, g, t0)
                phrase = []
            if q:
                phrase.append(q)

    def hits(self, track, bar, text, make, shift=0, g=1.0):
        """A part of separate notes: make(midi, seconds, velocity, staccato)."""
        for a, d, m, x, s, l in score(text):
            v = .95 if x else .75
            self.shot(track, bar * 16 + a, lambda: make(m + shift, d * self.u * (.5 if s else .92), v, s), (track, m + shift, d, v, s), g)

    def tuba(self, bar, text, g=1.0):
        self.hits("tuba", bar, text, lambda m, d, v, s: brass("tuba", m, max(.16, d), v, self.r, s), 0, g)

    def pahs(self, track, bar, chords, at, near, make, g=1.0):
        """Off-beat chords; chords = 'Bb Eb,Ebm ...' one word per bar, comma = half bars."""
        for i, w in enumerate(chords.split()):
            hs = w.split(",")
            for u in at:
                sym = hs[min(len(hs) - 1, int(u * len(hs) // 16))]
                for m in voicing(sym, near):
                    self.shot(track, (bar + i) * 16 + u, lambda: make(m), (track, m), g)

    def drums(self, bar, *patterns, g=1.0):
        """Sixteen characters a bar: 1-9 stroke, f flam, r roll up to the next sign, . rest."""
        r = self.r
        for i, p in enumerate(patterns):
            assert len(p) == 16, p
            for u, c in enumerate(p):
                t = (bar + i) * 16 + u
                if c.isdigit():
                    self.shot("snare", t, lambda: snare(int(c) / 9, r), ("sn", c), g, .003, 5)
                elif c == "f":
                    self.shot("snare", t, lambda: snare(.35, r), ("sn", "g"), g, .001, 4)
                    self.shot("snare", t + .028 / self.u, lambda: snare(1.0, r), ("sn", "f"), g, .001, 4)
                elif c == "r":
                    k = 1
                    while u + k < 16 and p[u + k] == "-":
                        k += 1
                    self.put("snare", roll(k * self.u, .25, .95, r), t, g)

    def mix(self, levels, lufs, t60=1.15):
        """levels: track -> (LU, pan, hall send)."""
        r = self.r
        assert set(levels) == set(self.tr), set(levels) ^ set(self.tr)
        y = np.zeros((self.n, 2))
        sends = np.zeros(self.n)
        conv_ = cconv if self.loop else (lambda x, h: conv(x, h)[:len(x)])
        for name in sorted(self.tr):
            lu, p, s = levels[name]
            x = self.tr[name]
            k = kweight(x) ** 2
            m = ns(.4)
            b = k[:len(k) // m * m].reshape(-1, m).mean(1)
            b = b[b > b.max() * 1e-2]
            x = x * undb(-20 + lu - (-0.691 + 10 * np.log10(b.mean())))
            y += pan(x, p)
            sends += s * x
        ir = hall(r, t60)
        wet = np.stack([conv_(sends, ir[:, c]) for c in range(2)], 1)
        wet *= undb(-9) * np.std(sends) / np.std(wet)
        y += wet
        return self.master(y, lufs)

    def master(self, y, lufs):
        mode = "wrap" if self.loop else "constant"
        p = 8192
        for c in range(2):
            y[:, c] = filt(np.pad(y[:, c], p, mode=mode), hp(32), lowshelf(110, 1.5), peak(300, -1.5, .7), highshelf(7000, 1.0))[p:-p]
        for _ in range(3):
            ms = sum(np.mean(kweight(np.pad(y[:, c], p, mode=mode))[p:-p] ** 2) for c in range(2))
            y *= undb(lufs - (-0.691 + 10 * np.log10(ms)))
            y = limit(y, undb(-2.0), .004, .10, periodic=self.loop)
        return y - y.mean(0)


# ================================================================ menu march
A1 = """D6:3 C#6:1 D6:2 Eb6:2 F6:4 D6:4 | Bb5:3 A5:1 Bb5:2 C6:2 D6:6 r:2 | G6:4 Eb6:2 F6:2 G6:2 F6:2 Eb6:2 D6:2 | C6:6 D6:2 C6:6 r:2 |
        D6:3 C#6:1 D6:2 Eb6:2 F6:4 Bb6:4 | G6:4 Bb6:4 Gb6:3 F6:1 Eb6:4 | F6:2 D6:2 Bb5:2 D6:2 C6:2 Eb6:2 A5:2 C6:2 | Bb5:4' F5:2' F5:2' Bb5:4' r:4"""
A2 = """D6:3 C#6:1 D6:2 Eb6:2 F6:4 D6:4 | Bb5:3 A5:1 Bb5:2 C6:2 D6:6 r:2 | G6:4 Eb6:2 F6:2 G6:2 F6:2 Eb6:2 D6:2 | C6:6 D6:2 C6:6 r:2 |
        D6:3 C#6:1 D6:2 Eb6:2 F6:4 Ab6:4 | G6:3 F6:1 G6:2 Bb6:2 Gb6:4 Eb6:4 | D6:2 F6:2 Bb6:2 F6:2 G6:2 E6:2 C6:2 E6:2 | F6:4' C6:2' C6:2' F6:4' r:4"""
A2_THIRDS = """Bb5:3 A5:1 Bb5:2 C6:2 D6:4 Bb5:4 | F5:3 E5:1 F5:2 A5:2 Bb5:6 r:2 | Eb6:4 C6:2 D6:2 Eb6:2 D6:2 C6:2 Bb5:2 | A5:6 Bb5:2 A5:6 r:2 |
        Bb5:3 A5:1 Bb5:2 C6:2 D6:4 F6:4 | Eb6:3 D6:1 Eb6:2 G6:2 Eb6:4 Bb5:4 | Bb5:2 D6:2 F6:2 D6:2 E6:2 C6:2 Bb5:2 C6:2 | A5:4' A5:2' A5:2' A5:4' r:4"""
B_CALL = """G3:4' Bb3:2 A3:2 G3:4' D3:4' | r:16 | F#3:4' A3:2 G3:2 F#3:4' D3:4' | r:16 | G3:4' Bb3:2 C4:2 D4:4' G3:4'"""
B_REPLY = """r:2 D6:2' D6:2' C#6:2 D6:4 G5:4' | r:16 | r:2 Eb6:2' Eb6:2' D6:2 Eb6:4 A5:4' | r:16 | E6:3 D6:1 E6:2 F6:2 G6:4 E6:4 |
        F6:2 E6:2 F6:2 G6:2 A6:2 G6:2 F6:2 Eb6:2 | C6:4' F5:2' G5:2' A5:2' Bb5:2' C6:2' C#6:2'"""
A3 = A1.replace("| Bb5:4' F5:2' F5:2' Bb5:4' r:4", "| Bb5:4' F5:2' F5:2' Bb5:4' r:4")
PICC = """Bb6:2' D7:2' F7:2' D7:2' Bb6:2' D7:2' F7:2' D7:2' | F7:1 Eb7:1 D7:1 C7:1 Bb6:2' r:2 F7:1 Eb7:1 D7:1 C7:1 Bb6:2' r:2 | G6:2' Bb6:2' Eb7:2' Bb6:2' G6:2' Bb6:2' Eb7:2' Bb6:2' |
        C7:1_ D7:1_ C7:1_ D7:1_ C7:1_ D7:1_ C7:1_ D7:1_ C7:4 r:4 | Bb6:2' D7:2' F7:2' D7:2' Ab6:2' D7:2' F7:2' D7:2' | G6:2' Bb6:2' Eb7:2' Bb6:2' Gb6:2' Bb6:2' Eb7:2' Bb6:2' |
        F6:1 G6:1 A6:1 Bb6:1 C7:1 D7:1 Eb7:1 E7:1 F7:2' Eb7:2' C7:2' A6:2' | Bb6:4' r:4 Bb6:2' r:6"""
TROMB = """D4:6 Eb4:2 F4:8 | D4:6 C4:2 Bb3:8 | Bb3:4 C4:4 Eb4:8 | Eb4:4 C4:4 A3:8 | Bb3:6 C4:2 Ab3:4 D4:4 | Eb4:8 Eb4:4 Gb4:4 | F4:8 Eb4:4 C4:4 | D4:4' r:4 Ab3:4' Ab3:4'"""
TRIO = """G5:12_ Ab5:2_ A5:2_ | Bb5:8 D6:4_ C6:4 | Bb5:8_ Eb6:8 | C6:12 r:4 | G6:6_ F6:2_ Eb6:4 D6:4 | E6:8 Bb5:4_ G5:4 | A5:4_ C6:4 D6:4_ Ab5:4 | Eb6:4' r:4 F5:2' G5:2' A5:2' C6:2'"""


def hum(band, bar, bars):
    """Humming blobs: 'bom' on 1, the 'and' of 2, and 3, in three voices."""
    def bom(m, who):
        base = SPEAKER[who]
        st = 12 * np.log2(float(hz(m)) / base["f0"]) / base["range"]
        y, _ = speak("'bOm", who, zlib.crc32(b"bom%d" % m) % 9999, rate=1.15, effort=.34, shift=st, contour=((0, 0), (1, 0)), accent=0, final=1.0, wob=0)
        return y
    for i, w in enumerate(bars.split()):
        hs = w.split(",")
        for u, g in ((0, 1.0), (6, .6), (8, .85), (14, .45)):
            sym = hs[min(len(hs) - 1, u * len(hs) // 16)]
            v = voicing(sym, 57)
            for m, who in zip((v[0], v[1] + 0, v[2]), ("c", "b", "b")):
                band.shot("choir", (bar + i) * 16 + u, lambda: bom(m, who), ("bom", m, who), g, .010, 1)


def menu():
    b = Band("menu", 116, 44)
    r = b.r
    horn = lambda m: brass("horn", m, .15, .7, r, True)
    piz = lambda m, d, v, s: pizz(m, v, r)
    bd = lambda t, v=.8: b.shot("bassdrum", t, lambda: bassdrum(v, r), ("bd", v), 1, .002)
    cym = lambda t, v=.8, d=2.4: b.shot("cymbal", t, lambda: crash(v, r, d), ("cy", v, d), 1, .002, 2)
    tri = lambda t, v=.6: b.shot("triangle", t, lambda: triangle(v, r), ("tri", v), 1, .003, 2)

    # --- street beat and fanfare
    cym(0, 1.0)
    b.hits("trumpet", 0, "Bb4+D5+F5:2'> r:14", lambda m, d, v, s: brass("trumpet", m, .14, v, r, True))
    b.tuba(0, "Bb1:4'> r:12 | r:16 | Bb1:4' r:4 F2:4' r:4 | r:4 Bb2:2' A2:2' Ab2:2' G2:2' F2:4'>")
    b.drums(0, "....f.447.44f.44", "9.447.449.r-----", "f...7.449..47.44", "7...7...f.r-----", g=1.05)
    for t in (4, 12, 16, 24, 32, 40, 48, 56):
        bd(t, .7)
    b.solo("trumpet", "trumpet", 2, "F4:3' F4:1' Bb4:4' D5:4' F5:4> | r:16", vib=(5.4, .15))
    b.solo("trumpet", "trumpet", 2, "D4:3' D4:1' F4:4' Bb4:4' D5:4> | r:16", g=.6, vib=(5.4, .15))

    # --- A, A', A''
    tub = "Bb1:4' r:4 F2:4' r:4 | Bb1:4' r:4 D2:4' r:4 | Eb2:4' r:4 Bb1:4' r:4 | F2:4' r:4 C2:4' r:4 | "
    b.tuba(4, tub + "Bb1:4' r:4 F2:4' r:4 | Eb2:4' r:4 Gb2:4' r:4 | F2:4' r:4 F2:4' r:4 | Bb1:4' r:4 Bb2:2' A2:2' G2:2' F2:2'")
    b.tuba(12, tub + "Bb1:4' r:4 Ab2:4' r:4 | G2:4' r:4 Gb2:4' r:4 | F2:4' r:4 E2:4' r:4 | F2:4' r:4 F2:4' F#2:4'")
    b.tuba(28, tub + "Bb1:4'> r:4 Ab2:4' r:4 | G2:4' r:4 Gb2:4' r:4 | F2:4' r:4 F2:4' r:4 | Bb1:4' r:4 Bb2:2' Ab2:2' G2:2' F2:2'", 1.12)
    ca = "Bb Bb Eb F7 Bb Eb,Ebm Bb,F7 Bb"
    cb = "Bb Bb Eb F7 Bb,Bb7 Eb,Ebm Bb,C7 F"
    cc = "Bb Bb Eb F7 Bb,Bb7 Eb,Ebm Bb,F7 Bb,Bb7"
    for bar, ch in ((4, ca), (12, cb), (28, cc)):
        b.pahs("horn", bar, ch, (4, 12), 62, horn)
    b.pahs("pizz", 4, ca, (4, 12), 67, lambda m: pizz(m, .5, r), .55)
    b.pahs("pizz", 28, cc, (2, 6, 10, 14), 67, lambda m: pizz(m, .5, r), .5)
    b.solo("whistle", "whistle", 4, A1)
    b.solo("whistle", "whistle", 12, A2)
    b.solo("whistle", "whistle", 28, A3, g=1.05)
    b.hits("pizz", 4, A1, piz, -12)
    b.solo("clarinet", "clarinet", 12, A2_THIRDS, -12)
    b.hits("pizz", 12, A2, piz, -12, .7)
    b.hits("glock", 12, "r:8 F6:4 D6:4 | r:8 D6:8 | G6:4 r:12 | C6:8 C6:8 | r:8 F6:4 Ab6:4 | G6:8 Gb6:4 Eb6:4 | r:16 | F6:4 C6:2 C6:2 F6:4 r:4", lambda m, d, v, s: glock(m, v, r))
    b.solo("trumpet", "trumpet", 28, A3, -12, g=1.0, vib=(5.4, .12))
    b.solo("trombone", "trombone", 28, TROMB, vib=(5.0, .15))
    b.solo("piccolo", "flute", 28, PICC, vib=(5.8, .12))
    b.hits("glock", 28, "D6:4 r:4 F6:4 D6:4 | Bb5:4 r:4 D6:8 | G6:4 r:12 | C6:8 C6:8 | D6:4 r:4 F6:4 Bb6:4 | G6:4 Bb6:4 Gb6:4 Eb6:4 | r:16 | Bb6:4 F6:2 F6:2 Bb6:4 r:4", lambda m, d, v, s: glock(m, v, r))
    b.drums(4, *["7..34.447..34.34"] * 3, "7..34.447.447.44", *["7..34.447..34.34"] * 3, "7.447.44f.r-----", g=.70)
    b.drums(12, *["7..34.44f.447.44"] * 3, "7..34.44f.r---44", *["7..34.44f.447.44"] * 3, "7.447.44f.447.44", g=.85)
    b.drums(28, *["f.447.449.447.44"] * 3, "f.447.449.r-----", *["f.447.449.447.44"] * 3, "f.447.44f.r-----", g=1.0)
    for bar in list(range(4, 20)) + list(range(28, 36)):
        bd(bar * 16, .8 if bar < 28 else 1.0)
        bd(bar * 16 + 8, .6 if bar < 28 else .85)
        if bar >= 28:
            cym(bar * 16 + 4, .35, .7)
            cym(bar * 16 + 12, .35, .7)
    cym(12 * 16, .6)
    cym(28 * 16, 1.0)

    # --- B: low brass and kazoo tease, whistle answers
    b.solo("kazoo", "kazoo", 20, B_CALL, 12, glide=.05, scoop=2.0)
    b.solo("bassoon", "bassoon", 20, B_CALL)
    b.tuba(20, "G2:4'> Bb2:2' A2:2' G2:4' D2:4' | G2:4' r:4 D2:4' r:4 | F#2:4'> A2:2' G2:2' F#2:4' D2:4' | D2:4' r:4 A2:4' r:4 | G2:4'> Bb2:2' C3:2' D3:4' G2:4' | C2:4' r:4 G2:4' r:4 | "
               "F2:4' r:4 C2:4' r:4 | F2:4' r:4 F2:4' F2:4'")
    b.solo("whistle", "whistle", 21, B_REPLY)
    b.pahs("horn", 21, "Gm", (4, 12), 62, horn)
    b.pahs("horn", 23, "D7", (4, 12), 62, horn)
    b.pahs("horn", 25, "C7 F F7", (4, 12), 62, horn)
    b.pahs("pizz", 20, "Gm Gm D7 D7 Gm C7 F F7", (2, 6, 10, 14), 67, lambda m: pizz(m, .5, r), .6)
    for bar in range(20, 28):
        for u, hi, v in ((0, 0, .8), (4, 1, .5), (6, 1, .4), (8, 0, .7), (12, 1, .5), (14, 1, .35)):
            b.shot("block", bar * 16 + u, lambda: woodblock(hi, v, r), ("wb", hi, v))
        bd(bar * 16, .6)
    b.drums(24, "................", "7..34.447..34.34", "7.447.449.447.44", "f.r-------------", g=.8)

    # --- trio: easy walking, blobs hum along
    ct = "Eb Bb7 Eb Ab Eb C7 F7,Bb7 Eb,F7"
    b.tuba(36, "Eb2:4' r:4 Bb1:4' r:4 | F2:4' r:4 Bb1:4' r:4 | G2:4' r:4 Eb2:4' r:4 | Ab2:4' r:4 Eb2:4' r:4 | Bb2:4' r:4 G2:4' r:4 | C2:4' r:4 E2:4' r:4 | F2:4' r:4 Bb1:4' r:4 | Eb2:4' r:4 F2:2' r:2 C2:2' F2:2'", .75)
    b.solo("whistle", "whistle", 36, TRIO, g=.95, vib=(5.2, .28))
    b.solo("clarinet", "clarinet", 36, "Eb5:12_ F5:4 | F5:8 Ab5:8 | G5:8_ Bb5:8 | Ab5:12 r:4 | Bb5:8 G5:8 | Bb5:8 G5:8 | F5:4_ A5:4 Ab5:4_ F5:4 | G5:4' r:12", -12, g=.7)
    hum(b, 36, ct)
    b.pahs("pizz", 36, ct, (4, 12), 65, lambda m: pizz(m, .6, r), .8)
    b.hits("pizz", 39, "r:8 Ab4:2' C5:2' Eb5:2' Ab5:2'", piz)
    b.hits("glock", 36, "r:16 | r:16 | r:16 | r:8 Ab5:2 C6:2 Eb6:2 Ab6:2 | r:16 | r:8 E6:4 C7:4 | r:16 | Eb6:4 r:12", lambda m, d, v, s: glock(m, v * .8, r))
    b.drums(36, *["4...3.334...3.33"] * 3, "4...3.334.334.33", *["4...3.334...3.33"] * 3, "5...3...f.r-----", g=.55)
    for bar in range(36, 44):
        bd(bar * 16, .55)
        tri(bar * 16 + 4, .5)
        tri(bar * 16 + 12, .4)
    return b.mix(dict(whistle=(0, .0, .9), trumpet=(-3, .35, .8), clarinet=(-6, -.40, .8), piccolo=(-9.5, .50, .9), horn=(-7.5, -.25, .9), pizz=(-6.5, -.50, .7), tuba=(-3.5, .10, .5), trombone=(-6, .28, .7),
                      glock=(-12, .55, .9), snare=(-5, -.10, .7), bassdrum=(-6, 0, .5), cymbal=(-10, .15, .5), triangle=(-17, .6, .6), kazoo=(-3.5, -.15, .5), bassoon=(-6, .20, .6), block=(-12, .40, .6),
                      choir=(-4, -.12, .8)), -16.0)


# ================================================================ escape
SNEAK = """D3:2' r:2 A3:2' r:2 G#3:2' A3:2' F3:2' r:2 | E3:2' F3:2' D3:2' r:2 C#3:4 r:4 | G3:2' r:2 Bb3:2' r:2 A3:2' Bb3:2' G3:2' r:2 | F3:2' E3:2' C#3:2' r:2 A2:2' r:6 |
        D3:2' r:2 A3:2' r:2 G#3:2' A3:2' C4:2' r:2 | Bb3:2' A3:2' Ab3:2' r:2 F3:2' r:2 D3:2' r:2 | G3:2' F3:2' E3:2' D3:2' C#3:2' E3:2' G3:2' Bb3:2' | A3:4 r:4 D3:2' r:6"""
CREEP = """D2:2' r:2 A2:2' r:2 D2:2' r:2 F2:2' E2:2' | D2:2' r:2 A2:2' r:2 A1:2' r:2 C#2:2' E2:2' | G2:2' r:2 D2:2' r:2 G2:2' r:2 Bb2:2' A2:2' | A2:2' r:2 E2:2' r:2 A1:2' r:2 B1:2' C#2:2' |
        D2:2' r:2 A2:2' r:2 D2:2' r:2 C2:2' B1:2' | Bb1:2' r:2 F2:2' r:2 Ab2:2' r:2 F2:2' D2:2' | G2:2' r:2 E2:2' r:2 A2:2' r:2 G2:2' E2:2' | D2:2' r:2 A2:2' r:2 D2:2' r:2 E2:2' C#2:2'"""
SCH = "Dm Dm,A7 Gm6 A7 Dm Bb7 Gm,A7 Dm"
HIDE = """r:4 G4:1 A4:1 Bb4:2' D5:4 r:4 | r:4 Bb4:1 C5:1 D5:2' G5:4 r:4 | r:4 A4:1 B4:1 C#5:2' E5:4 r:4 | r:4 C#5:1 D5:1 E5:2' G5:4 r:4 | F5:2' E5:2' F5:2' A5:2' F5:2' E5:2' F5:2' D5:2' |
        F#5:2' E5:2' F#5:2' A5:2' C6:4 A5:4 | Bb5:2' A5:2' Bb5:2' D6:2' B5:2' D6:2' F6:2' D6:2' | C#6:4'> r:12"""
INNOCENT = """D6:4_ A5:4 r:2 G#5:2_ A5:4 | F5:4_ E5:2_ D5:2 E5:6 r:2 | Bb5:4_ G5:4 r:2 A5:2_ Bb5:4 | A5:2_ G5:2_ E5:2_ G5:2 A5:6 r:2 |
        D6:4_ A5:4 r:2 G#5:2_ A5:2 C6:2 | Bb5:4_ Ab5:4 F5:4_ D5:4 | G5:2' F5:2' E5:2' D5:2' C#5:2' E5:2' G5:2' Bb5:2' | A5:2' r:2 D6:2' r:10"""


def escape():
    b = Band("escape", 96, 36)
    r = b.r
    low = lambda m, d, v, s: pizz(m, v, r)
    clock = lambda bar, bars, g=1.0: [b.shot("clock", bar * 16 + u, lambda: woodblock(u % 8 == 0, .5, r), ("wb", u % 8 == 0), g * (1 if u % 8 == 0 else .7), .001) for u in range(0, bars * 16, 4)]
    shake = lambda bar, bars, g=1.0: [b.shot("shaker", bar * 16 + u, lambda: shaker(.5, r), ("sh", 0), g * (1.0 if u % 4 == 0 else .55 if u % 2 == 0 else .3), .002, 5) for u in range(0, bars * 16) if u % 2 == 0 or u % 16 in (7, 15)]
    stab = lambda m: pizz(m, .55, r)

    # intro 0-3, theme 4-11 bassoon, 12-19 clarinet, 20-27 tension, 28-35 whistle
    b.hits("bass", 0, CREEP.split("|")[0] + "|" + CREEP.split("|")[1] + "|" + CREEP.split("|")[0] + "| D2:2' r:2 A2:2' r:2 A1:2' r:2 E2:2' C#2:2'", low)
    clock(0, 27)
    shake(2, 18, .8)
    b.pahs("pizz", 2, "Dm A7", (2, 10), 64, stab, .6)
    b.hits("marimba", 3, "r:8 D5:2 F5:2 G#5:2 A5:2", lambda m, d, v, s: marimba(m, v, r))

    b.hits("bass", 4, CREEP, low)
    b.solo("bassoon", "bassoon", 4, SNEAK, split=4)
    b.pahs("pizz", 4, SCH, (2, 6, 10, 14), 64, stab, .55)
    b.hits("marimba", 4, "r:16 | r:8 r:4 C#5:1 E5:1 A5:2 | r:16 | r:8 r:2 A4:2 C#5:2 E5:2 | r:16 | r:8 F5:2 Ab5:2 Bb5:2 D6:2 | r:16 | r:4 A5:2 r:2 D5:2 r:6", lambda m, d, v, s: marimba(m, v * .9, r))

    b.hits("bass", 12, CREEP, low)
    b.solo("clarinet", "clarinet", 12, SNEAK, 12, split=4)
    b.hits("marimba", 12, SNEAK, lambda m, d, v, s: marimba(m, v * .7, r), 24, .6)
    b.solo("bassoon", "bassoon", 12, """r:8 D3:2' r:2 D3:2' r:2 | r:4 A2:2' r:2 A2:4 r:4 | r:8 G2:2' r:2 D3:2' r:2 | r:8 A2:2' B2:2' C#3:2' E3:2' | r:8 D3:2' r:2 A2:2' r:2 | r:4 Bb2:2' r:2 D3:2' r:2 F3:2' r:2 |
              Bb2:4 G2:4 A2:4 E3:4 | D3:4 r:4 D2:2'> r:6""", g=.8, split=4)
    b.pahs("pizz", 12, SCH, (2, 6, 10, 14), 64, stab, .55)
    for bar in (13, 15, 17, 19):
        b.shot("triangle", bar * 16 + 8, lambda: triangle(.5, r), ("tri", 0))
    for u in (0, 3, 6, 8, 11, 14):                                               # brushed snare whisper under the second verse
        for bar in range(12, 20):
            b.shot("snare", bar * 16 + u, lambda: snare(.22, r), ("sn", 0), .8 if u % 8 == 0 else .5, .003, 5)

    # tension
    b.hits("bass", 20, """G2:2' G2:2' r:4 G2:2' G2:2' r:4 | Bb2:2' Bb2:2' r:4 Bb2:2' Bb2:2' r:4 | A2:2' A2:2' r:4 A2:2' A2:2' r:4 | C#3:2' C#3:2' r:4 C#3:2' C#3:2' r:4 | F2:2' F2:2' r:4 F2:2' F2:2' r:4 |
              F#2:2' F#2:2' r:4 F#2:2' F#2:2' A2:2' C3:2' | G2:2' G2:2' Bb2:2' D3:2' G#2:2' G#2:2' B2:2' D3:2' | A2:2'> r:14""", low)
    for i, (ch, near) in enumerate((("Gm", 62), ("Gm", 65), ("A7", 64), ("A7", 67), ("Dm", 65), ("D7", 66))):
        b.put("strings", tremolo(voicing(ch, near), 16 * b.u, r, .25 + .09 * i, .34 + .09 * i), (20 + i) * 16)
    b.put("strings", tremolo(voicing("Gm", 67), 8 * b.u, r, .80, .88), 26 * 16)
    b.put("strings", tremolo(voicing("G#o7", 68), 8 * b.u, r, .88, 1.0), 26 * 16 + 8)
    for i, m in enumerate((43, 46, 45, 49, 41, 42)):
        for u, v in ((0, .8), (2, .6)) + (((8, .8), (10, .6)) if i > 1 else ()):
            b.shot("timpani", (20 + i) * 16 + u, lambda: timpani(m, v, r), ("tim", m, v), .6 + .08 * i)
    for u in range(16):
        b.shot("timpani", 26 * 16 + u, lambda: timpani(43 if u < 8 else 44, .5, r), ("tim", u < 8), .7 + .04 * u)
    b.shot("timpani", 27 * 16, lambda: timpani(45, 1.0, r), ("tim", "end"), 1.4)
    b.solo("clarinet", "clarinet", 20, HIDE, split=4)
    for bar in (21, 23):
        b.hits("mute", bar, "r:12 " + ("Bb4+D5:2' Bb4+D5:2'" if bar == 21 else "C#5+G5:2' C#5+G5:2'"), lambda m, d, v, s: brass("muted", m, .10, v, r, True))
    b.hits("mute", 26, "r:4 D5+G5:2' r:2 F5+B5:2' r:2 F5+B5:2' r:2 | C#5+E5+A5:3'> r:13", lambda m, d, v, s: brass("muted", m, .12, v, r, True))
    b.put("snare", roll(16 * b.u, .10, .75, r), 26 * 16, 1.0)
    b.put("snare", snare(1.0, r), 27 * 16, 1.2)
    clock(27, 1, 1.5)                                                            # dead stop; only the clock dares to go on

    # nothing to see here
    b.solo("whistle", "whistle", 27, "r:12 A5:1_ B5:1_ C#6:2_ | " + INNOCENT, split=4, vib=(5.0, .35), scoop=1.4)
    b.hits("bass", 28, CREEP.rsplit("|", 1)[0] + "| D2:2' r:2 A2:2' r:2 D2:2'> r:6", low)
    b.pahs("pizz", 28, SCH, (2, 6, 10, 14), 64, stab, .6)
    b.solo("bassoon", "bassoon", 28, """r:8 D3:2' A3:2' F3:2' D3:2' | r:8 C#3:2' E3:2' A2:4 | r:8 G3:2' Bb3:2' G3:2' D3:2' | r:8 A2:2' C#3:2' E3:2' G3:2' | r:8 D3:2' A3:2' F3:2' D3:2' | r:8 Ab3:2' F3:2' D3:2' Bb2:2' |
              G2:4 r:4 A2:4 r:4 | D3:2' r:2 D2:4> r:8""", g=.85, split=4)
    b.hits("mute", 29, "r:12 A4+E5:2' r:2 | r:16 | r:8 G4+C#5:2' r:2 G4+C#5:2' r:2 | r:16 | r:8 Ab4+D5:2' r:6", lambda m, d, v, s: brass("muted", m, .10, v * .8, r, True), 0, .7)
    shake(28, 8, .7)
    clock(28, 8, .8)
    b.hits("marimba", 32, "r:16 | r:8 F5:2 Ab5:2 Bb5:2 D6:2 | r:16 | r:4 A5:2 r:2 D5:2 r:2 A4:2 D4:2", lambda m, d, v, s: marimba(m, v * .9, r))
    return b.mix(dict(bass=(-1.5, .0, .5), clock=(-11, .45, .7), shaker=(-15, -.45, .4), pizz=(-7.5, -.30, .8), marimba=(-7, .40, .9), bassoon=(0, -.08, .7), clarinet=(-.5, .18, .8), triangle=(-17, .6, .8),
                      snare=(-10, .10, .7), strings=(-6, -.20, .9), timpani=(-6, .05, .7), mute=(-4.5, .35, .8), whistle=(0, .0, 1.0)), -18.0, 1.3)


# ================================================================ stings
def victory():
    b = Band("victory", 120, 0, loop=False, dur=12.0)
    r = b.r
    bd = lambda t, v=.9: b.shot("bassdrum", t, lambda: bassdrum(v, r), ("bd", v), 1, .002)
    cym = lambda t, v=.8, d=2.4: b.put("cymbal", crash(v, r, d), t)
    b.put("snare", roll(8 * b.u, .15, 1.0, r), 0)
    o = 8                                                                        # half-bar pickup
    p = lambda bar: bar + .5
    tune = """D5:3 C#5:1 D5:2 Eb5:2 F5:4 D5:4 | G5:4' Eb5:2 F5:2 A5:4 C6:4 | Bb5:3 A5:1 G5:2 F5:2 Eb5:2' D5:2' C5:2' A4:2' | Bb4:2' D5:2' F5:2' r:2 Bb5:8>"""
    alto = """Bb4:3 A4:1 Bb4:2 C5:2 D5:4 Bb4:4 | Eb5:4' C5:2 D5:2 Eb5:4 Eb5:4 | D5:3 D5:1 D5:2 D5:2 C5:2' Bb4:2' A4:2' F4:2' | F4:2' Bb4:2' D5:2' r:2 F5:8>"""
    b.solo("trumpet", "trumpet", p(0), tune, vib=(5.4, .15))
    b.solo("trumpet", "trumpet", p(0), alto, g=.7, vib=(5.4, .15))
    b.solo("whistle", "whistle", p(0), tune, 12)
    b.solo("trombone", "trombone", p(0), "Bb3:8 D4:4 F4:4 | Eb4:8 F4:4 Eb4:4 | F4:4 D4:4 Eb4:4 C4:4 | D4:2' F4:2' Bb3:2' r:2 D4:8>")
    b.tuba(p(0), "Bb1:4'> r:4 F2:4' r:4 | Eb2:4' r:4 F2:4' r:4 | F2:4' G2:4' C2:4' F2:4' | Bb1:2'> r:2 F2:2' r:2 Bb1:8>")
    b.pahs("horn", p(0), "Bb Eb,F7 Bb,F7", (4, 12), 62, lambda m: brass("horn", m, .16, .8, r, True))
    for i, pat in enumerate(("9.447.449.447.44", "9.447.449.447.44", "9.447.449.r-----", "9.9.9...r-------")):
        for u, c in enumerate(pat):
            if c.isdigit():
                b.put("snare", snare(int(c) / 9, r), o + i * 16 + u)
            elif c == "r":
                b.put("snare", roll((16 - u) * b.u, .3, 1.0, r), o + i * 16 + u, .9)
    for t in (0, 8, 16, 24, 32, 40, 48, 52, 56):
        bd(o + t)
    cym(o, 1.0)
    cym(o + 56, 1.0, 3.6)
    b.hits("glock", p(3), "Bb5:2 D6:2 F6:2 r:2 Bb6:1 D7:1 F7:1 Bb7:5", lambda m, d, v, s: glock(m, v, r))
    # last chord rings, the whistler shows off, everybody goes "poom"
    y, t0 = line("whistle", [(56, 4, 82, 0, 0, 1), (60, 2, 86, 0, 0, 1), (62, 2, 89, 0, 0, 1), (64, 7, 94, 1, 0, 0)], r, b.u, glide=.09, vib=(6.5, .5))
    b.put("whistle", y, o, 1.0, t0)
    for m in (46, 58, 62, 65, 70):
        b.put("trombone" if m < 60 else "trumpet", brass("trombone" if m < 60 else "trumpet", m, 1.45, .9, r), o + 64, .9)
    b.put("tuba", brass("tuba", 34, 1.4, .9, r), o + 64)
    b.put("tuba", brass("tuba", 34, .20, 1.0, r, True), o + 80, 1.3)
    for m in (58, 62, 65, 70):
        b.put("trumpet", brass("trumpet", m, .13, 1.0, r, True), o + 80, 1.0)
    bd(o + 80, 1.0)
    cym(o + 80, .9, 2.0)
    b.put("snare", roll(15 * b.u, .5, .9, r), o + 64, .8)
    b.put("snare", snare(1.0, r), o + 80, 1.1)
    y = b.mix(dict(trumpet=(0, .25, .8), whistle=(-3, -.1, .9), trombone=(-4, -.30, .7), tuba=(-4, .05, .5), horn=(-8, -.4, .8), snare=(-5, 0, .7), bassdrum=(-6, 0, .5), cymbal=(-8, .1, .5), glock=(-11, .5, .9)),
              -14.5, 1.3)
    return y * fades(np.ones(len(y)), .004, .5)[:, None]


def defeat():
    b = Band("defeat", 92, 0, loop=False, dur=8.0)
    r = b.r
    u = b.u
    # the march theme in B flat minor, dragging its feet, through a wah-wah mute
    notes = score("Db4:3_ C4:1_ Db4:2_ Eb4:2 F4:4_ Db4:4 | Bb3:4 A3:4 Ab3:3 G3:5", 16)
    y, _ = line("trombone", notes, r, u * 1.0, glide=.07, vib=(5.2, .35), scoop=1.5)
    n = len(y)
    t = taxis(n) / u                                                             # in sixteenths
    op = np.zeros(n)
    for a, d, *_ in notes:
        w = np.clip((t - a) / max(d, 1), 0, 1) * (t >= a) * (t < a + d)
        op += np.sin(np.pi * np.clip(w * 1.02, 0, 1)) ** .8 * ((t >= a) & (t < a + d))
    op = smooth_box(op, .03)
    wah = svf_bp(y, 420 + 1150 * op, 2.4)
    y = .35 * filt(y, lp(900, 1)) + 1.2 * wah * (.35 + .65 * op)
    b.put("trombone", y, 0)
    b.hits("tuba", 0, "Bb1:4' r:4 F2:4' r:4 | Gb2:4' r:4 F2:4' r:4", lambda m, d, v, s: brass("tuba", m, .22, .6, r, True))
    for m in voicing("Bbm", 58):
        b.put("horn", brass("horn", m, 7.4 * u, .45, r), 0)
    for m in voicing("Gb", 58):
        b.put("horn", brass("horn", m, 7.4 * u, .45, r), 16)
    for m in voicing("F7", 58):
        b.put("horn", brass("horn", m, 7.0 * u, .45, r), 24)
    for t_, v in ((0, .5), (6, .3), (8, .45), (16, .5), (22, .3), (24, .45)):
        b.put("snare", snare(v, r, .8), t_)
    b.put("bassdrum", bassdrum(.8, r), 0)
    b.put("bassdrum", bassdrum(.8, r), 16)
    # pause ... slide whistle down, flop
    y, t0 = line("whistle", [(33, 1.2, 93, 0, 0, 1), (34.2, 6.0, 69, 0, 0, 0)], r, u, glide=.95, vib=(7.0, .45))
    b.put("whistle", y, 0, 1.0, t0)
    b.put("tuba", brass("tuba", 29, .42, .95, r) * np.linspace(1, .5, ns(.42 + .07)), 41.2, 1.5)
    b.put("tuba", brass("tuba", 28.6, .16, .8, r, True), 44.4, .7)
    b.put("bassdrum", bassdrum(1.0, r), 41.2, 1.2)
    b.put("snare", snare(.35, r, .8), 44.4, .6)
    y = b.mix(dict(trombone=(0, 0, .8), tuba=(-3, .1, .5), horn=(-10, -.3, .8), snare=(-9, -.1, .8), bassdrum=(-7, 0, .5), whistle=(-6, .1, .9)), -16.5, 1.4)
    return y * fades(np.ones(len(y)), .004, .6)[:, None]


def write_ogg(path, x):
    """Stereo Ogg Vorbis through ffmpeg/libvorbis; bit-exact flags keep the file reproducible. The codec overshoots a little,
    so the level is trimmed until the decoded peak is below -1 dBFS."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for _ in range(3):
        pcm = (np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes()
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "5",
                        "-fflags", "+bitexact", "-flags:a", "+bitexact", "-serial_offset", "1", path], input=pcm, check=True)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-"], capture_output=True, check=True).stdout
        top = np.abs(np.frombuffer(raw, "<f4")).max()
        if top <= undb(-1.0):
            break
        x = x * undb(-1.05) / top
    return path


SOUNDS = dict(menu=menu, escape=escape, victory=victory, defeat=defeat)
