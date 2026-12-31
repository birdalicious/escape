"""A pocket military band: every player takes (midi note, seconds, velocity 0..1) and returns a mono array starting at the attack.
`line()` plays a whole phrase on one breath (portamento, vibrato), which whistle, clarinet, bassoon, kazoo ... need to sound alive."""
import re
import numpy as np
from dsp import *

STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def midi(name):
    m = re.match(r"^([A-G])([#b]*)(-?\d)$", name)
    return 12 * (int(m[3]) + 1) + STEP[m[1]] + m[2].count("#") - m[2].count("b")


def hz(m):
    return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def score(text, bar=16):
    """'D6:3 C#6:1 r:4 | ...' -> [(start, length, midi, accent, staccato, slurred)] in sixteenths. Bars are checked. ' short, > accent, _ slur."""
    out, t = [], 0
    for i, b in enumerate(text.split("|")):
        t0 = t
        for tok in b.split():
            m = re.match(r"^(r|[A-G][#b]*-?\d(?:\+[A-G][#b]*-?\d)*):(\d+(?:\.\d+)?)(['>_]*)$", tok)
            if not m:
                raise ValueError("bad note %r" % tok)
            d = float(m[2])
            if m[1] != "r":
                for nm in m[1].split("+"):
                    out.append((t, d, midi(nm), ">" in m[3], "'" in m[3], "_" in m[3]))
            t += d
        if b.strip() and bar and abs(t - t0 - bar) > 1e-6:
            raise ValueError("bar %d of %r has %g sixteenths" % (i + 1, text[:40], t - t0))
    return out


# ---------------------------------------------------------------- blown instruments: harmonics under a fixed formant curve
BODY = {  # Hz, dB
    "tuba": [(40, -7), (90, -2), (190, 0), (330, -3), (600, -11), (1100, -24), (2200, -42)],
    "trombone": [(80, -8), (220, -2), (520, 0), (900, -4), (1700, -14), (3400, -31), (7000, -52)],
    "horn": [(120, -5), (340, 0), (600, -5), (1100, -16), (2400, -36), (5000, -60)],
    "trumpet": [(230, -9), (500, -3), (1100, 0), (1600, -1), (2600, -7), (4500, -19), (9000, -38)],
    "muted": [(200, -24), (600, -14), (1300, -4), (2100, 0), (3000, -2), (5000, -11), (9000, -26)],
    "bassoon": [(70, -12), (220, -4), (460, 0), (700, -7), (1100, -9), (1900, -23), (4000, -44)],
    "clarinet": [(140, -2), (400, 0), (1200, -4), (2400, -13), (5000, -30), (9000, -50)],
    "kazoo": [(150, -9), (480, 0), (900, -4), (1500, -2), (2600, -5), (4500, -14), (9000, -30)],
    "strings": [(180, -5), (300, 0), (520, -3), (1100, -6), (2400, -10), (4200, -18), (9000, -38)],
}


def harmonics(f, env, body, r, bright=.30, even=1.0, kmax=40, phase=None, top=11000):
    """Sum of partials of the track f (Hz) with loudness env (0..1); partials bloom with loudness (brass)."""
    ph = TAU * np.cumsum(f) / SR
    fm = float(np.median(f))
    y = np.zeros(len(f))
    e = np.maximum(env, 1e-5)
    le = np.log(e)
    for k in range(1, min(kmax, int(top / fm)) + 1):
        a = curve(np.array([k * fm]), body)[0] * (even if k % 2 == 0 else 1)
        if a < 6e-4:
            continue
        y += a * np.exp(le * (1 + bright * (k - 1) ** .75)) * np.sin(k * ph + (0 if phase is None else phase[k % len(phase)]))
    return y


def brass(kind, m, dur, vel=.8, r=None, short=False):
    f0 = float(hz(m))
    rel = .07 if kind == "tuba" else .05
    n = ns(dur + rel)
    t = taxis(n)
    att = {"tuba": .032, "trombone": .026, "horn": .030, "trumpet": .018, "muted": .014}[kind]
    e = np.minimum(1, t / att) ** 1.4 * (.72 + .28 * np.exp(-np.maximum(t - att, 0) / .09))
    if short:
        e *= np.exp(-np.maximum(t - .06, 0) / (.16 if kind == "tuba" else .11))
    elif dur > .5:
        e *= 1 + .12 * np.sin(np.pi * np.clip(t / dur, 0, 1))
    e *= np.clip((dur + rel - t) / rel, 0, 1) ** 1.3 * (.45 + .55 * vel)
    c = -35 * np.exp(-t / .020) + r.uniform(-3, 3)
    if dur > .45:
        c = c + 9 * np.clip((t - .25) / .3, 0, 1) * np.sin(TAU * 5.3 * t)
    y = harmonics(f0 * 2 ** (c / 1200), e, BODY[kind], r, {"tuba": .16, "trombone": .30, "horn": .22, "trumpet": .26, "muted": .12}[kind], kmax=36)
    chiff = bnoise(max(n, 2048), r, 1.5 * f0, 9 * f0, 9)[:n] * env_ad(n, .003, .014) * .05
    return y + chiff * e.max()


def line(kind, notes, r, unit, glide=.030, vib=(5.4, .22), scoop=1.0, gap=.10):
    """One monophonic phrase. notes = score() tuples; unit = seconds per sixteenth. Returns (array, start offset in seconds = 0 at beat 0)."""
    t0 = notes[0][0] * unit
    t1 = (notes[-1][0] + notes[-1][1]) * unit + .25
    CR = 2000
    nc = int((t1 - t0) * CR) + 1
    tc = np.arange(nc) / CR
    p = np.full(nc, float(notes[0][2]))
    a = np.zeros(nc)
    prev = None
    for i, (st, d, m, acc, stac, slur) in enumerate(notes):
        s = st * unit - t0 + (r.normal(0, .004) if i else 0)
        L = d * unit * (.48 if stac else 1.0 if slur else 1 - gap)
        nxt = notes[i + 1] if i + 1 < len(notes) else None
        joined = slur and nxt is not None and abs(nxt[0] - st - d) < 1e-6
        att = .022 if kind != "whistle" else .034
        rel = .045 if kind != "whistle" else .060
        i0 = max(0, int(s * CR))
        w = tc[i0:] - s
        if prev is None or s - prev[1] > .12:                                    # fresh breath: slide into the note from below
            p[i0:] = m - scoop * np.exp(-np.maximum(w, 0) / .028)
        else:
            q = np.clip((w + .4 * glide) / glide, 0, 1)
            p[i0:] = prev[0] + (m - prev[0]) * (.5 - .5 * np.cos(np.pi * q))
        g = (1.0 if acc else .80) * r.uniform(.94, 1.04)
        e = np.clip(w / att, 0, 1) ** 1.2 * (1 - .22 * np.clip(w / .5, 0, 1)) * g
        e *= np.clip((L + (.03 if joined else 0) - w) / rel, 0, 1)
        if vib[1] and L > .28:
            p[i0:] += vib[1] * np.clip((w - .16) / .22, 0, 1) * np.sin(TAU * vib[0] * w) * (w < L + .1)
        a[i0:] = np.maximum(a[i0:] * (np.arange(nc - i0) < .02 * CR), e)
        prev = (m, s + L)
    n = ns(t1 - t0)
    tt = np.arange(n) / SR
    k = np.hanning(int(.010 * CR) | 1)
    a = np.convolve(a, k / k.sum(), "same")
    p = np.interp(tt, tc, p) + .05 * lfo(n, r, 2.5, periodic=False)
    a = np.interp(tt, tc, a)
    f = hz(p)
    if kind == "whistle":
        ph = TAU * np.cumsum(f) / SR
        a2 = a * (1 + .05 * lfo(n, r, 9, periodic=False))
        nz = svf_bp(white(n, r), np.clip(f, 60, 9000), 9)
        air_ = filt(white(n, r), hp(1800), lp(9000))
        y = a2 * (np.sin(ph) + .035 * np.sin(2 * ph + .4) + .010 * np.sin(3 * ph)) + a ** .7 * (.050 * nz / np.std(nz) + .010 * air_ / np.std(air_))
    elif kind == "flute":
        ph = TAU * np.cumsum(f) / SR
        nz = svf_bp(white(n, r), np.clip(f, 60, 9000), 4)
        y = a * (np.sin(ph) + .28 * a * np.sin(2 * ph) + .10 * a * np.sin(3 * ph) + .03 * np.sin(4 * ph)) + a * .06 * nz / np.std(nz)
    elif kind == "clarinet":
        y = harmonics(f, a, BODY["clarinet"], r, .16, even=.10, kmax=24)
        y += a * .010 * bnoise(n, r, 1500, 6000, 9)
    elif kind == "bassoon":
        y = harmonics(f, a, BODY["bassoon"], r, .10, kmax=30)
        y += a * .012 * bnoise(n, r, 600, 3000, 9)
    elif kind == "kazoo":
        y = harmonics(f * 2 ** (.12 * lfo(n, r, 6, periodic=False) / 12), a, BODY["kazoo"], r, .06, kmax=36)
        y = drive(y / (np.abs(y).max() + 1e-9), 2.2, .2) * a ** .4
        ph = (np.cumsum(f) / SR) % 1
        y += .10 * a * bnoise(n, r, 1800, 6500, 9) * (ph < .35)
    else:
        y = harmonics(f, a, BODY[kind], r, .28 if kind in ("trumpet", "trombone") else .14, kmax=36)
        y += a * .008 * bnoise(n, r, 800, 5000, 9)
    return y, t0


# ---------------------------------------------------------------- plucked, struck
def string(m, vel, r, t60, beta, k0=30, damp=.32, body=()):
    f0 = float(hz(m))
    n = ns(min(2.2, 1.15 * t60 + .05))
    t = taxis(n)
    y = np.zeros(n)
    for k in range(1, k0 + 1):
        f = f0 * k * np.sqrt(1 + 6e-5 * k * k)
        if f > 9000:
            break
        a = np.sin(np.pi * k * beta) / k ** 1.15 * np.exp(-(k - 1) * (.16 - .10 * vel))
        y += a * np.exp(-6.91 * t * (1 + damp * (k - 1)) / t60) * np.sin(TAU * f * t)
    y *= np.minimum(1, t / .0012)
    y += .16 * vel * tick(n, r, 250, 2600, .004)
    return filt(y, *body) if body else y


def pizz(m, vel=.8, r=None, players=3):
    low = m < 50
    t60 = float(np.interp(m, [28, 40, 55, 67, 79, 91], [1.5, 1.15, .75, .52, .34, .24]))
    body = (peak(105, 4, 1.4), peak(210, 3, 1.4), peak(700, 2, 1)) if low else (peak(285, 4, 1.6), peak(480, 3, 1.6), peak(1150, 3, 1.0), highshelf(4500, -6))
    y = np.zeros(ns(t60 * 1.15 + .10))
    for i in range(1 if low else players):
        s = string(m + r.normal(0, .035), vel, r, t60 * r.uniform(.9, 1.1), r.uniform(.12, .19), body=body)
        add(y, s, 0 if i == 0 else r.uniform(.001, .011), 1.0 if i == 0 else .75)
    return y * (.4 + .6 * vel)


def bar_(m, vel, r, ratios, amps, t60s, click=.12, lo=2000, hi=9000):
    f0 = float(hz(m))
    n = ns(min(2.4, 1.2 * max(t60s)))
    t = taxis(n)
    y = sum(a * vel ** (.3 * i) * np.exp(-6.91 * t / d) * np.sin(TAU * f0 * q * t) for i, (q, a, d) in enumerate(zip(ratios, amps, t60s)) if f0 * q < 16000)
    return (y * np.minimum(1, t / .0005) + click * vel * tick(n, r, lo, hi, .0015)) * (.35 + .65 * vel)


def glock(m, vel=.7, r=None):
    return bar_(m, vel, r, (1, 2.756, 5.404, 8.933), (1, .30, .12, .05), (1.5, .75, .30, .14))


def marimba(m, vel=.7, r=None):
    return bar_(m, vel, r, (1, 3.93, 9.24), (1, .28, .07), (float(np.interp(m, [48, 72, 90], [.75, .38, .20])), .10, .035), .10, 700, 4000)


def woodblock(high=True, vel=.8, r=None):
    n = ns(.12)
    f = 1180 if high else 860
    y = modes(n, np.array([f, f * 1.52, f * 2.47]) * r.uniform(.995, 1.005), np.array([.060, .035, .018]), np.array([1, .5, .25]), r, .0002)
    return (y + .3 * tick(n, r, 1500, 7000, .0012)) * (.3 + .7 * vel)


def triangle(vel=.7, r=None):
    n = ns(1.6)
    return modes(n, np.array([1480, 3190, 4730, 5820, 7450, 9280, 11600]), np.array([.5, 1.3, 1.5, 1.2, 1.0, .8, .5]), np.array([.12, .6, .9, 1, .7, .5, .3]), r, .0001) * (.3 + .7 * vel)


# ---------------------------------------------------------------- drums
def snare(vel=.8, r=None, tone=1.0):
    """Marching snare: tight head modes, wires buzzing after the stick."""
    n = ns(.26)
    v = .25 + .75 * vel
    head = modes(n, np.array([228, 372, 421, 560, 705]) * tone, np.array([.11, .075, .070, .050, .040]), np.array([1, .6, .55, .35, .25]), r, .0005)
    wires = bnoise(max(n, 8192), r, 1500, 9500, 6)[:n] * (env_ad(n, .0015, .030, .004) + .35 * env_ad(n, .003, .060))
    return v * (.60 * head / (np.abs(head).max() + 1e-9) + (.30 + .16 * vel) * wires + .55 * vel * tick(n, r, 1800, 8000, .0013))


def roll(dur, v0, v1, r, rate=25.0):
    """Closed roll: alternating double strokes with bounce, swelling from v0 to v1."""
    y = np.zeros(ns(dur + .3))
    t, i = 0.0, 0
    while t < dur - .012:
        u = t / dur
        v = lerp(v0, v1, u ** 1.3) * r.uniform(.85, 1.05)
        add(y, snare(v * .8, r, 1 + .012 * (i % 2)), t, .75 * v ** .5)
        t += (1 / rate) * r.uniform(.92, 1.08)
        i += 1
    return y


def bassdrum(vel=.8, r=None):
    n = ns(.75)
    v = .3 + .7 * vel
    y = thump(n, 105, 54, .030, .165, .0025) + .35 * thump(n, 190, 118, .02, .06, .002) + .10 * tick(n, r, 250, 2200, .006)
    return v * fades(y, 0, .2)


def timpani(m, vel=.8, r=None):
    f = float(hz(m))
    n = ns(1.8)
    y = modes(n, f * np.array([1, 1.504, 1.742, 2.0, 2.245, 2.494]), np.array([1.5, 1.2, .5, .9, .5, .6]), np.array([1, .7, .25, .45, .15, .25]), r, .003, chirp=.012)
    return (y / np.abs(y).max() + .10 * tick(n, r, 200, 1800, .008)) * (.3 + .7 * vel)


def crash(vel=.8, r=None, dur=2.4):
    n = ns(dur)
    f = np.exp(r.uniform(np.log(380), np.log(11500), 90))
    shim = modes(n, f, .9 * (3000 / (f + 1800)) ** .5 * dur / 2.4, r.uniform(.3, 1, 90) * (f / 3000) ** .2, r, .0004)
    nz = bnoise(n, r, 2200, 13000, 6) * (env_ad(n, .003, .10) + .28 * env_ad(n, .02, .42 * dur / 2.4)) + .30 * bnoise(n, r, 500, 2200, 9) * env_ad(n, .002, .12)
    return (.45 * shim / np.std(shim) * .18 + .42 * nz) * (.25 + .75 * vel)


def shaker(vel=.5, r=None):
    n = ns(.11)
    return bnoise(8192, r, 3500, 11000, 6)[:n] * env_pts(n, [(0, 0), (.018, 1), (.040, .35), (.10, 0)], .004) * (.3 + .7 * vel)


def tremolo(notes, dur, r, a0, a1, rate=10.5, players=4):
    """Section of bowed strings, tremolo, swelling from a0 to a1."""
    n = ns(dur + .25)
    t = taxis(n)
    y = np.zeros(n)
    for m in notes:
        for p in range(players):
            f = hz(m + r.normal(0, .06) + .07 * lfo(n, r, 3, periodic=False))
            bow = .62 + .38 * np.abs(np.sin(np.pi * rate * r.uniform(.94, 1.06) * t + r.uniform(0, 3)))
            y += harmonics(f, bow * .8, BODY["strings"], r, .05, kmax=22, top=8000, phase=r.uniform(0, TAU, 23)) / players
    e = np.interp(t, [0, .12, dur, dur + .22], [0, a0, a1, 0])
    return y * e / max(1, len(notes)) ** .5


def pan(x, p):
    """Constant power pan, p = -1 .. 1 -> (n, 2)."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1)


def hall(r, t60=1.15, n=None):
    """Small parade hall: a few early reflections and a dense, darkening tail; stereo impulse response."""
    n = n or ns(t60 * 1.3)
    t = taxis(n)
    ir = np.zeros((n, 2))
    for c in range(2):
        for d in np.sort(r.uniform(.009, .062, 9)):
            ir[ns(d), c] += r.choice([-1, 1]) * r.uniform(.25, .6) * np.exp(-d / .05)
        for lo, hi, k, g in ((120, 500, 1.15, .8), (500, 2000, 1.0, 1.0), (2000, 5000, .72, .8), (5000, 11000, .42, .5)):
            ir[:, c] += g * bnoise(n, r, lo, hi, 12) * np.exp(-6.91 * t / (t60 * k)) * np.clip((t - .012) / .03, 0, 1) * .030
    return ir
