"""Periodic sound sources for loops: event trains on the loop circle, piston engines, whines, rotors.

Every engine loop holds a whole number of 4-stroke cycles, every rotor loop a whole number of revolutions, and all tones
are snapped to whole periods, so the files repeat without a seam."""
import numpy as np
from dsp import *

OS = 8


def train(n, t, a, kern):
    """Events at times t (s, wrapping, sub-sample exact) with weights a, each shaped by the spectrum kern(f)."""
    i = np.round(np.asarray(t) * SR * OS).astype(np.int64) % (n * OS)
    x = np.bincount(i, weights=np.broadcast_to(a, i.shape), minlength=n * OS)
    X = rfft(x)[:n // 2 + 1]
    f = rfftfreq(n, 1 / SR)
    return irfft(X * kern(f), n)


def k_decay(tau, rise):
    """Kernel of a pressure pulse exp(-t/tau) - exp(-t/rise), peak about 1."""
    def k(f):
        w = 1j * TAU * f
        g = 1.0 / (tau / rise) ** (-rise / (tau - rise))            # peak normalisation
        return SR * (1 / (1 / tau + w) - 1 / (1 / rise + w)) / max(1e-9, (1 - rise / tau) * g ** -1 if g > 0 else 1)
    return k


def k_gauss(width, order=0):
    """Gaussian pulse (order 0) or its first / second derivative, `width` = sigma in s, peak about 1."""
    def k(f):
        w = TAU * f * width
        g = np.exp(-.5 * w * w) * width * np.sqrt(TAU) * SR
        return g * (1j * w) ** order * {0: 1, 1: 1.65, 2: -1}[order]
    return k


def whole(f, n):
    """Nearest frequency with a whole number of periods in n samples."""
    return max(1, round(f * n / SR)) * SR / n


def tone(n, r, f, depth=0.0, rate=6.0, harm=(1.0,), am=0.0):
    """Periodic whine at about f Hz with slow random phase wander (depth in radians) and optional level flutter."""
    t = taxis(n)
    ph = TAU * whole(f, n) * t + r.uniform(0, TAU) + (depth * lfo(n, r, rate) if depth else 0)
    y = sum(h * np.sin((k + 1) * ph + r.uniform(0, TAU)) for k, h in enumerate(harm))
    return y * (1 + am * lfo(n, r, rate)) if am else y


def pipe(x, f1, fb, damp=.35):
    """Exhaust pipe closed at the engine end: resonances at f1, 3 f1, 5 f1 ... (periodic steady state)."""
    n = len(x)
    w = TAU * rfftfreq(n, 1.0)
    per = SR / (2 * f1)
    lp1 = (1 - damp) / (1 - damp * np.exp(-1j * w))
    return irfft(rfft(x) * (1 - fb) / (1 + fb * lp1 * np.exp(-1j * w * per)), n)


V8 = np.array([0, 90, 180, 270, 360, 450, 540, 630.0]) / 720
BANK8 = np.array([0, 1, 0, 0, 1, 0, 1, 1])                              # which bank fires: gives the V8 burble


def engine(name, rpm, cyl, sec, lufs=-18, tau=.003, rise=.00035, bank=None, bank_gain=(1.0, .55), cylvar=.12, cycvar=.06, jit=.006, lope=.05,
           pipe_f=38, pipe_fb=.5, damp=.35, muffler=900, morder=2, body=(), sat=1.0, bias=.12, flow=.25, flow_band=(250, 2500), knock=0.0,
           knock_f=(1250, 1900, 2700, 3700), knock_t=.010, valves=0.0, extra=None, sub=0.0, hpf=34):
    """Four-stroke engine as a train of exhaust pulses through pipe, muffler and body, plus gas flow noise that follows the
    pulses, diesel knock, valve ticks and whatever `extra(n, r, t, a)` returns. Levels are relative to the exhaust."""
    r = rng(name)
    cyc = rpm / 120.0
    k = max(2, int(round(sec * cyc)))
    n = int(round(k * SR / cyc))
    T = n / SR / k                                                       # exact cycle length
    base = np.arange(cyl) / cyl
    cg = 1 + cylvar * r.uniform(-1, 1, cyl)
    if bank is not None:
        cg = cg * np.where(np.asarray(bank) == 0, bank_gain[0], bank_gain[1])
    c = np.repeat(np.arange(k), cyl)
    slow = 1 + lope * lfo(k * cyl, r, SR * 6.0 / (k * cyl))               # idle hunting, periodic over the loop
    t = (c + np.tile(base, k)) * T + jit * T / cyl * r.standard_normal(k * cyl)
    a = np.tile(cg, k) * (1 + cycvar * r.standard_normal(k * cyl)) * slow
    x = train(n, t, a, k_decay(tau, rise))
    if sub:                                                              # crank shudder once per revolution
        x += sub * train(n, np.arange(2 * k) * T / 2, 1.0, k_gauss(.18 * T))
    x -= x.mean()
    x /= np.std(x)
    y = pipe(x, pipe_f, pipe_fb, damp)
    y = cfilt(y / np.std(y), lp(muffler, morder))
    env = train(n, t + .2 * tau, a, k_decay(max(2.2 * tau, .25 * T / cyl), .001))
    env = env / env.mean()
    fl = bnoise(n, r, *flow_band, 9) * np.maximum(env, 0) ** .8
    y = y / np.std(y) + flow * fl / np.std(fl)
    y = cdrive(y, .55 * sat, bias)
    for b in body:
        y = cfilt(y, peak(*b))
    y /= np.std(y)
    if knock:
        h = modes(ns(.03), np.array(knock_f) * r.uniform(.97, 1.03, len(knock_f)), knock_t, [1, .9, .7, .5][:len(knock_f)], r, .00012)
        h2 = tick(ns(.03), r, knock_f[0] * .7, knock_f[-1] * 1.6, .0022)
        kn = np.zeros(n)
        g = r.gamma(5.0, .2, len(t)) * a
        i = np.round(t * SR).astype(int) % n
        np.add.at(kn, i, g)
        kn = cconv(kn, h / np.abs(h).max() + .8 * h2)
        y += knock * kn / np.std(kn)
    if valves:
        vt = np.concatenate([t + .31 * T / cyl, t + .74 * T / cyl])
        vk = np.zeros(n)
        np.add.at(vk, np.round(vt * SR).astype(int) % n, np.tile(r.uniform(.4, 1, cyl), 2 * k) * r.uniform(.6, 1.2, len(vt)))
        vk = cconv(vk, modes(ns(.02), np.array([3100, 4700, 6900, 9200]) * r.uniform(.95, 1.05), .006, [1, .8, .6, .3], r, .0001))
        y += valves * vk / np.std(vk)
    if extra:
        y += extra(n, r, t, a)
    return finish_loop(y, lufs, hpf=hpf)


def turbo(level, f, hiss=.5):
    """Turbocharger: thin gliding whistle over intake hiss."""
    def e(n, r, t, a):
        y = tone(n, r, f, 2.5, 5, (1, .22), .3) + .45 * tone(n, r, f * 1.503, 3.0, 6, (1,), .4)
        return level * (.7 * y / np.std(y) + hiss * bnoise(n, r, .55 * f, 1.8 * f, 9))
    return e


def gears(level, *freqs):
    """Transmission / fan tones."""
    def e(n, r, t, a):
        y = sum(g * tone(n, r, f, .8, 5, (1, .35, .15), .35) for f, g in freqs)
        return level * y / np.std(y)
    return e


def layers(*fs):
    return lambda n, r, t, a: sum(f(n, r, t, a) for f in fs)


def air_noise(level, pts, flutter=.3, rate=6):
    def e(n, r, t, a):
        x = cnoise(n, r, pts) * (1 + flutter * lfo(n, r, rate))
        return level * x / np.std(x)
    return e


# ---------------------------------------------------------------- rotors
def rotor(name, rev_hz, blades, revs, pattern, lufs, slap_w, low_w, slap=1.0, swish=.5, swish_band=(260, 2600), low=1.0, tail=None, far=False):
    """Main rotor: per blade pass a slow pressure wave, a short vortex slap and a swish of broadband noise.
    `pattern` = relative strength per blade, so the once-per-revolution beat at rev_hz stays audible."""
    r = rng(name)
    n = int(round(revs * SR / rev_hz))
    T = n / SR / revs
    k = revs * blades
    t = np.arange(k) * T / blades
    a = np.tile(np.asarray(pattern, float), revs) * (1 + .05 * r.standard_normal(k))
    t = t + .004 * T * r.standard_normal(k) + np.tile(.006 * T * r.uniform(-1, 1, blades), revs)
    lo = train(n, t, a, k_gauss(low_w, 1))
    sl = train(n, t, a ** 1.4, k_gauss(slap_w, 1)) + .5 * train(n, t + 2.6 * slap_w, a ** 1.4, k_gauss(slap_w * .7, 1))
    y = low * lo / np.std(lo) + slap * sl / np.std(sl)
    y = cdrive(y, .5, .1)
    y /= np.std(y)
    if swish:
        e1 = np.maximum(train(n, t - .10 * T / blades, a, k_gauss(.11 * T / blades)), 0)              # bright rush before the pass,
        e2 = np.maximum(train(n, t + .16 * T / blades, a, k_gauss(.17 * T / blades)), 0)              # dull wash after it
        lo_f, hi_f = swish_band
        s = bnoise(n, r, lo_f * 1.6, hi_f, 9) * e1 / e1.max() + .9 * bnoise(n, r, lo_f * .6, hi_f * .45, 9) * e2 / e2.max()
        y += swish * s / np.std(s)
    if tail:                                                                                           # tail rotor buzz
        f, g = tail
        y += g * tone(n, r, f, .5, 5, (1, .7, .5, .35, .2), .25)
    y *= 1 + .08 * lfo(n, r, 1.5)
    if far:
        X = rfft(y)
        f = rfftfreq(n, 1 / SR)
        y = irfft(X * air(f, 900) * curve(f, [(200, 0), (500, -5), (1000, -16), (2000, -34), (4000, -60)]), n) * (1 + .30 * lfo(n, r, .9) + .12 * lfo(n, r, 3))
        y = cdrive(y / np.std(y), .45)
    return finish_loop(y, lufs, hpf=42 if far else 30)
