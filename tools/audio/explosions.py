"""explosions/ - blast waves with a turbulent fireball behind them, air-filtered copies for distance, falling debris."""
import numpy as np
from dsp import *
from weapons import aim, outdoor_ir, rolling, MID_EQ, FAR_EQ

FC = np.array([32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 14000.0])
#            blast ms, scale, body peak Hz, skirts lo / hi (dB/oct), whoomp f0 f1, centroid, crest
KIND = {"frag": dict(tau=1.6, S=.62, fpk=520, lo=2.2, hi=3.0, w=(150, 62), cen=1150, crest=7.6, zing=.5),
        "he_med": dict(tau=3.6, S=1.5, fpk=240, lo=1.4, hi=3.0, w=(105, 40), cen=560, crest=6.6, zing=.2),
        "he_big": dict(tau=9.0, S=2.9, fpk=130, lo=.9, hi=2.8, w=(72, 28), cen=310, crest=6.0, zing=0)}


def fireball(n, r, p, S=1.0, attack=.0006):
    """Turbulent combustion noise: every band has a fast and a slow stage, churned by random amplitude modulation."""
    o = np.log2(FC / p["fpk"])
    g = np.where(o > 0, -p["hi"] * o, p["lo"] * o)
    k = p["S"] * S
    tau = .052 * k * (FC / 250.0) ** -.40
    y = bands(n, r, FC, g, attack, tau, tail_db=-6.5, tail_tau=tau * 2.7)
    return y * (1 + .38 * lfo(n, r, 28, periodic=False)) * (1 + .20 * lfo(n, r, 9, periodic=False))


def zings(n, r, count, t0, t1):
    """Fragments leaving: short falling hiss-whistles."""
    y = np.zeros(n)
    for t in r.uniform(t0, t1, count):
        m = ns(r.uniform(.09, .22))
        u = np.arange(m) / m
        f = r.uniform(3200, 7500) * (1 - r.uniform(.25, .6) * u)
        x = svf_bp(white(m, r), f, 14) * 9 + .12 * sweep(f)
        add(y, x * np.exp(-4 * u) * np.minimum(1, u * 12), t, r.uniform(.4, 1.0))
    return y / (np.abs(y).max() + 1e-9)


def source(r, kind, n, stretch=1.0, S=1.0):
    p = KIND[kind]
    j = lambda s: 1 + s * r.uniform(-1, 1)
    tau = p["tau"] * 1e-3 * stretch * j(.12)
    y = blast(n, tau, .001, rise=.00006 * stretch)
    for _ in range(3):
        y += r.uniform(.2, .5) * blast(n, tau * r.uniform(.5, 1.0), .001 + tau * r.uniform(1.0, 5.0), rise=.0001 * stretch)
    fb = fireball(n, r, p, S * j(.1), .0006 * stretch)
    y += .50 * fb / (np.std(fb[:ns(.035 * p["S"])]) + 1e-9)
    f0, f1 = p["w"]
    y += .85 * thump(n, f0 * j(.1), f1 * j(.08), .05 * p["S"] ** .5, 2.4 / f1, .002 * stretch, .001)
    return y


def close(kind, v, dur):
    p = KIND[kind]
    r = rng("explosions/%s_close_%d" % (kind, v))
    n = ns(dur * r.uniform(.95, 1.0))
    y = source(r, kind, n)
    y = y / np.abs(y).max()
    y += .55 * tick(n, r, 1800, 11000, .006 * p["S"] ** .5, .001)                       # tearing crack on top
    if p["zing"]:
        y += .10 * p["zing"] * zings(n, r, int(9 * p["zing"]) + 2, .02, .25)
    y = aim(y, p["cen"] * r.uniform(.94, 1.06), p["crest"], .08, fout=.45 * dur)
    if kind != "frag":                                                                # first clods already coming down
        d = rain_of_dirt(n, r, 26 if kind == "he_med" else 60, .25, .7, .55)
        y = y / np.abs(y).max() + .05 * d * env_pts(n, [(0, 0), (.25, 0), (.6, 1), (dur, .6)])
    return finish(y, fout=.35 * dur)


def mid(kind, v, dur, cen, t60=1.6, tail=.36):
    p = KIND[kind]
    r = rng("explosions/%s_mid_%d" % (kind, v))
    n = ns(dur)
    y = source(r, kind, n, 1.6, 1.1)
    y = air_filter(y, 280, MID_EQ)
    y /= np.abs(y).max()
    w = conv(filt(y[:ns(.6)], hp(40)), outdoor_ir(n, r, t60))[:n]
    y = y + tail * w / np.abs(w).max()
    return aim(y, cen, p["crest"] + 1.2, .1, fout=.45 * dur)


def far(kind, v, dur, cen, t60, roll=.5, lumps=2.6, f=(600, 130), S=1.3, fo=.35):
    p = KIND[kind]
    r = rng("explosions/%s_far_%d" % (kind, v))
    n = ns(dur)
    y = source(r, kind, ns(1.6), 2.8, S)
    ir = np.zeros(ns(.25 * p["S"] ** .5))
    ir[0] = .7
    for u in r.gamma(1.8, .016 * p["S"] ** .5, 16):
        if u < len(ir) / SR - .001:
            ir[int(u * SR)] += r.uniform(.15, .6)
    y = fit(conv(y, ir), n)
    y /= np.abs(y).max()
    ro = rolling(filt(y[:ns(.5)], hp(30, 1)), n, r, t60, .08, f[0], f[1], lumps, 6.0)
    y = air_filter(y + roll * ro / np.abs(ro).max(), 1300, FAR_EQ)
    y = fades(filt(y, hp(26), lp(700, 4)), .008, 0)
    return aim(y, cen, 9.0, .2, lim=6, fin=.008, fout=fo * dur, hpf=24)


# ---------------------------------------------------------------- debris
def rain_of_dirt(n, r, count, peak_t=.3, clods=.6, grit=.5):
    """Dirt and gravel coming down: clod thuds, pebble ticks (each a tiny damped mode) and a hiss of sand."""
    dur = n / SR
    y = np.zeros(n)
    a = max(peak_t / dur, .05)
    dens = lambda u: (u / a) * np.exp(1 - u / a) * (1 - u) ** .7
    for t in events(r, int(count * clods), dur * .93, dens):
        m = ns(.09)
        s = r.pareto(2.2) * .35 + .25
        f = r.uniform(90, 260)
        c = thump(m, f * 1.7, f, .008, r.uniform(.010, .024), .0015) + .5 * bands(m, r, [200, 500, 1200, 3000], [0, -2, -6, -11], .001, [.018, .013, .008, .004])
        add(y, c, t, min(s, 1.2))
    for t in events(r, int(count * 7 * grit), dur * .95, dens):
        m = ns(.025)
        f = np.exp(r.uniform(np.log(1100), np.log(6500)))
        c = modes(m, [f, f * r.uniform(1.4, 1.9)], [.012, .008], [1, .5], r, .00012)
        add(y, c, t, .33 * min(r.pareto(2.0) * .4 + .15, 1.4))
        if r.uniform() < .25:                                                          # it bounces
            add(y, c, t + r.uniform(.03, .09), .13)
    u = np.linspace(0, 1, n)
    y += .10 * bnoise(n, r, 2600, 9000, 9) * dens(u) * (1 + .5 * lfo(n, r, 18, periodic=False))
    return y / np.abs(y).max()


def debris(v):
    r = rng("explosions/debris_%d" % v)
    dur, count, pk, cl, gr = {1: (2.2, 70, .32, .9, .30), 2: (2.0, 60, .26, .25, 1.0), 3: (2.6, 85, .5, .6, .6)}[v]
    n = ns(dur)
    y = rain_of_dirt(n, r, count, pk, cl, gr)
    if v == 3:                                                                       # one bigger stone bounces off
        for t, g in ((.52, 1.0), (.83, .55), (1.03, .32), (1.16, .18)):
            s = thump(ns(.15), 210, 130, .006, .016) + .7 * modes(ns(.15), [610, 1130, 1870, 2950], [.05, .04, .03, .02], [1, .7, .5, .4], r, .0004)
            add(y, s, t, .8 * g)
    return finish(drive(y, 1.6), fin=.01, fout=.5)


# ---------------------------------------------------------------- composites
def vehicle(v):
    r = rng("explosions/vehicle_explode_%d" % v)
    n = ns(3.1)
    y = source(r, "he_med", n, 1.0, 1.15)
    y /= np.abs(y).max()
    y += .4 * tick(n, r, 1500, 9000, .008, .001)
    t2 = r.uniform(.24, .36)                                                          # fuel goes up: slow, round whoomp
    fu = bands(ns(1.9), r, FC, [-1, 0, 0, -2, -6, -11, -17, -24, -32, -42], .035, [.5, .48, .42, .34, .24, .16, .1, .06, .04, .03])
    fu *= 1 + .5 * lfo(len(fu), r, 16, periodic=False)
    add(y, fu / np.abs(fu).max(), t2, .85)
    y = aim(y, 430, 6.6, .1, fout=1.0)
    y /= np.abs(y).max()
    # torn sheet metal, then parts landing
    y += .30 * metal(n, r, 140, 4200, 34, 1.3, .55, .0010, -2.2, pair=.008) * env_ad(n, .003, .5) / 3.0
    for t, lo, d, g in zip(np.sort(r.uniform(.75, 2.3, 6)), r.uniform(260, 900, 6), r.uniform(.25, .7, 6), r.uniform(.35, 1, 6)):
        c = metal(ns(.8), r, lo, lo * 12, 14, d, .6, .0005, -2.0, pair=.01)
        add(y, c / np.abs(c).max(), t, .13 * g)
        add(y, c / np.abs(c).max(), t + r.uniform(.09, .17), .06 * g)
    gl = sum_shards(ns(.9), r, 60)
    add(y, gl, .14, .07)
    y += .035 * rain_of_dirt(n, r, 60, .8, .6, .5)
    return finish(y, fout=.9)


def sum_shards(n, r, count, lo=2500, hi=12000, spread=.25):
    """Glass splinters: many short high pings."""
    y = np.zeros(n)
    for t in r.exponential(spread, count):
        if t < n / SR - .05:
            f = np.exp(r.uniform(np.log(lo), np.log(hi)))
            add(y, modes(ns(.16), [f, f * 1.51, f * 2.33], [.14, .09, .05], [1, .6, .3], r, .0001), t, r.uniform(.1, 1) ** 2)
    return y / (np.abs(y).max() + 1e-9)


def cookoff(v):
    """Burning ammunition: roaring jet of flame with cartridges popping, a few bigger rounds letting go."""
    r = rng("explosions/cookoff_%d" % v)
    dur = 3.4
    n = ns(dur)
    env = env_pts(n, [(0, .15), (.35, 1), (2.2, .8), (dur, 0)], .15)
    jet = cnoise(n, r, [(20, -20), (60, -2), (160, 0), (500, -5), (1500, -10), (5000, -18), (16000, -32)])
    y = .06 * env * jet * (1 + .6 * lfo(n, r, 13, periodic=False))
    y += .016 * env * bnoise(n, r, 1500, 6000, 9) * (1 + .5 * lfo(n, r, 7, periodic=False))
    dens = lambda u: (.25 + u) * (1 - u) ** .8
    for t in events(r, 58 if v == 1 else 40, dur * .92, dens):
        m = ns(.12)
        S = r.uniform(.6, 1.3)
        c = .8 * blast(m, .0005 * S, .001) + .8 * bands(m, r, [200, 500, 1200, 3000, 8000], [-3, 0, 0, -4, -9], .0004, np.array([.020, .017, .012, .007, .003]) * S)
        add(y, c / np.abs(c).max(), t, r.uniform(.25, 1.0) ** 1.2)
        if r.uniform() < .22:
            add(y, zings(ns(.25), r, 1, 0, .001), t + .004, .10)
    for t in ((.55, 1.75) if v == 1 else (.32, 1.15, 2.05)):
        c = source(r, "frag", ns(.7), 1.2, 1.1)
        c = punch(c, 8.0)
        add(y, c, t * r.uniform(.95, 1.05), 1.15)
    return finish(drive(y, 1.25, .06), fin=.03, fout=.8)


def flashbang():
    r = rng("explosions/flashbang")
    n = ns(.85)
    y = blast(n, .0009, .001, rise=.00004) + .6 * blast(n, .0006, .0022) + .5 * nwave(n, .0003, .0011)
    y += .8 * bands(n, r, FC, [-22, -14, -8, -4, -1, 0, 0, -1, -4, -9], .0002, [.03, .03, .03, .028, .026, .024, .020, .016, .012, .008],
                    tail_db=-14, tail_tau=[.09, .09, .09, .09, .085, .08, .075, .07, .06, .05])
    y += .7 * thump(n, 210, 85, .02, .03, .001, .001)
    y = aim(y, 2300, 6.8, .05, fout=.4)
    y += .035 * bnoise(n, r, 3000, 12000, 12) * env_ad(n, .02, .13, delay=.03) * (1 + .6 * lfo(n, r, 45, periodic=False))    # magnesium sizzle
    return finish(y, fout=.4)


SOUNDS = {"frag_close_1": lambda: close("frag", 1, 1.0), "frag_close_2": lambda: close("frag", 2, 1.0),
          "frag_far": lambda: far("frag", 1, 2.3, 210, 2.6, .30, 3.2, (800, 190)),
          "he_med_mid": lambda: mid("he_med", 1, 1.9, 260), "he_med_far": lambda: far("he_med", 1, 3.2, 150, 4.4, .45, fo=.28),
          "he_big_mid": lambda: mid("he_big", 1, 3.3, 135, 2.4, .42), "he_big_far": lambda: far("he_big", 1, 4.7, 105, 8.0, .62, 2.0, (420, 120), 1.25, .22),
          "flashbang": flashbang}
for _v in (1, 2, 3):
    SOUNDS["he_med_close_%d" % _v] = lambda v=_v: close("he_med", v, 1.55)
    SOUNDS["debris_%d" % _v] = lambda v=_v: debris(v)
for _v in (1, 2):
    SOUNDS["he_big_close_%d" % _v] = lambda v=_v: close("he_big", v, 2.7)
    SOUNDS["vehicle_explode_%d" % _v] = lambda v=_v: vehicle(v)
    SOUNDS["cookoff_%d" % _v] = lambda v=_v: cookoff(v)
