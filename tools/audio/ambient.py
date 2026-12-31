"""ambient/ - weather, animals, sirens, machines and the war behind the hills. Loops are periodic by construction."""
import numpy as np
from dsp import *
from engines import engine, tone, whole, gears, layers, air_noise
from weapons import GUNS, distant_source, rolling
from explosions import source as boom_source

A = "ambient/"


def gusty(n, r, bandsets, gust):
    """Noise bands whose levels follow one gust curve; `sens` = dB of level change per unit of gust."""
    y = np.zeros(n)
    for lo, hi, g, sens in bandsets:
        x = bnoise(n, r, lo, hi, 9)
        y += undb(g + sens * gust) * x
    return y


def wind():
    r = rng(A + "wind_loop")
    n = ns(16.0)
    g = lfo(n, r, .45) + .45 * lfo(n, r, 1.6)
    y = gusty(n, r, [(40, 90, -3, 3), (90, 220, 0, 4), (220, 520, -3, 5.5), (520, 1300, -10, 7), (1300, 3600, -21, 8.5), (3600, 9000, -33, 10)], g)
    for f, k in ((318, .55), (437, .45), (604, .28)):                                                  # hollow howl drifting between resonances
        h = cfilt(white(n, r), bp(f, 16), bp(f, 9))
        y += k * h / np.std(h) * undb(7 * lfo(n, r, .5) + 3 * g - 4)
    return finish_loop(y, -22)


def wind_trees():
    r = rng(A + "wind_trees_loop")
    n = ns(16.0)
    g = lfo(n, r, .40) + .4 * lfo(n, r, 1.3)
    y = .55 * gusty(n, r, [(50, 130, -4, 3), (130, 400, -4, 4), (400, 1100, -7, 5)], g)
    y += gusty(n, r, [(1100, 2600, -5, 5.5), (2600, 6000, -5, 6.5), (6000, 12000, -14, 7.5)], g + .25 * lfo(n, r, 5)) * (1 + .28 * lfo(n, r, 26))
    k = np.zeros(n)                                                                                    # single leaves ticking
    rate = np.maximum(.1, undb(8 * g))
    i = r.choice(n, 5200, p=rate / rate.sum())
    np.add.at(k, i, np.minimum(r.pareto(2.6, 5200), 3.0) * r.choice([1, -1], 5200))
    k = cconv(k, tick(ns(.006), r, 1800, 9000, .0011))
    y += .16 * k / np.std(k) * undb(3 * g)
    return finish_loop(y, -22)


# ---------------------------------------------------------------- birds
def note(f, dur, r, harm=.05, att=.18, rel=.35, flutter=0.0, breath=.02):
    """One bird syllable; f = list of (share, Hz)."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    fr = np.interp(u, [p[0] for p in f], [p[1] for p in f])
    fr = smooth_box(fr, min(.012, dur / 5))
    if flutter:
        fr = fr * (1 + flutter * np.sin(TAU * r.uniform(28, 44) * u * dur))
    e = np.minimum(1, u / att) ** 1.2 * np.minimum(1, (1 - u) / rel) ** 1.4
    nz = svf_bp(white(n, r), fr, 18)
    return e * (sweep(fr) + harm * sweep(2 * fr, 1) + breath * nz / np.std(nz))


def far_bird(x, dist):
    """Distance: level, air, and a little diffuse tail from the trees."""
    r = rng("ambient/bird_space")
    h = bnoise(4096 * 4, r, 1200, 8000, 9) * np.exp(-np.arange(4096 * 4) / SR / .07)
    w = conv(np.r_[x, np.zeros(ns(.35))], h)[:len(x) + ns(.35)]
    y = np.r_[x, np.zeros(ns(.35))] + .16 * w / (np.std(h) * np.sqrt(len(h)) * .33)
    return air_filter(y, dist) * min(1.0, 14.0 / dist)


def tit(r):
    y = np.zeros(ns(2.4))
    a, b = 4150 * r.uniform(.95, 1.05), 3080 * r.uniform(.95, 1.05)
    for k in range(int(r.integers(4, 6))):
        add(y, note([(0, a * .98), (.5, a), (1, a * .97)], .11, r), .03 + k * .40, 1)
        add(y, note([(0, b), (1, b * .99)], .17, r), .03 + k * .40 + .155, .8)
    return y


def chaffinch(r):
    y = np.zeros(ns(2.6))
    t = .02
    while t < 1.35:
        d = .125 - .055 * t / 1.35
        f = 4700 - 1750 * t / 1.35
        add(y, note([(0, f * 1.18), (.4, f), (1, f * .86)], d * .8, r, flutter=.01), t, .55 + .4 * t / 1.35)
        t += d
    add(y, note([(0, 3100), (.35, 4700), (.7, 2500), (1, 2300)], .22, r, flutter=.03), t + .02, 1)
    add(y, note([(0, 2500), (.6, 5200), (1, 4300)], .13, r), t + .25, .8)
    return y


def blackbird(r):
    y = np.zeros(ns(3.2))
    t = .03
    for _ in range(int(r.integers(4, 6))):
        f = r.choice([1760, 1980, 2230, 2640, 2960]) * r.uniform(.98, 1.02)
        d = r.uniform(.14, .34)
        add(y, note([(0, f * r.uniform(.88, 1.06)), (.3, f), (.75, f * r.uniform(.95, 1.10)), (1, f * r.uniform(.8, 1.0))], d, r, .07, flutter=r.choice([0, 0, .012])), t, r.uniform(.7, 1))
        t += d + r.uniform(.02, .10)
    for _ in range(5):                                                                                 # squeaky ending
        f = r.uniform(4200, 7200)
        add(y, note([(0, f), (.5, f * r.uniform(.7, 1.3)), (1, f * .8)], .055, r), t, .32)
        t += r.uniform(.05, .09)
    return y


def sparrow(r):
    y = np.zeros(ns(2.0))
    t = .02
    for _ in range(int(r.integers(3, 6))):
        f = r.uniform(3300, 4300)
        add(y, note([(0, f * .8), (.25, f * 1.25), (.6, f), (1, f * .72)], r.uniform(.07, .11), r, .18), t, r.uniform(.6, 1))
        t += r.uniform(.17, .42)
    return y


def pigeon(r):
    y = np.zeros(ns(3.4))
    for t, d, f, g in ((.02, .30, 455, .6), (.40, .55, 505, 1), (1.05, .42, 480, .8), (1.70, .26, 470, .7), (2.02, .34, 462, .65)):
        add(y, note([(0, f * .93), (.3, f), (1, f * .95)], d, r, .16, .25, .4, .02, .15), t, g)
    return y


def cuckoo(r):
    y = np.zeros(ns(3.6))
    for k in range(3):
        add(y, note([(0, 655), (.3, 672), (1, 660)], .19, r, .06, .15, .3), .02 + k * 1.15, 1)
        add(y, note([(0, 560), (.2, 542), (1, 530)], .30, r, .06, .12, .5), .02 + k * 1.15 + .33, .85)
    return y


def birds():
    r = rng(A + "birds_loop")
    dur = 26.0
    n = ns(dur)
    y = np.zeros(n)
    plan = [(0.6, tit, 14), (3.9, blackbird, 22), (5.2, sparrow, 18), (7.6, chaffinch, 20), (9.4, pigeon, 40), (11.0, sparrow, 26), (12.6, blackbird, 16), (14.2, tit, 34), (16.3, chaffinch, 46),
            (17.4, cuckoo, 85), (19.0, sparrow, 15), (20.2, blackbird, 30), (22.4, tit, 20), (23.3, pigeon, 55), (24.9, sparrow, 30), (1.9, chaffinch, 60), (13.3, sparrow, 44), (21.4, sparrow, 38)]
    for t, f, d in plan:
        addc(y, far_bird(f(r), d), t, 1.0)
    y /= np.abs(y).max()
    g = lfo(n, r, .3)
    y += .020 * gusty(n, r, [(80, 300, 0, 3), (300, 1200, -5, 4), (1200, 5000, -11, 5), (5000, 11000, -20, 6)], g)      # open air under it
    return finish_loop(y, -26)


def crickets():
    r = rng(A + "crickets_loop")
    dur = 10.0
    n = ns(dur)
    y = np.zeros(n)
    for f, per, pulses, g in ((4380, 22, 4, 1.0), (4710, 27, 3, .62), (4120, 19, 4, .50), (5080, 31, 3, .36), (4520, 24, 5, .28), (3890, 17, 4, .22)):
        ph0 = r.uniform(0, 1)
        for k in range(per):                                                                           # whole number of chirps per loop
            t = (k + ph0 + .02 * r.standard_normal()) * dur / per
            c = np.zeros(ns(.034 * pulses + .02))
            for p in range(pulses):
                m = ns(.019)
                u = np.arange(m) / m
                s = sweep(f * (1.012 - .03 * u)) + .10 * sweep(2 * f * (1.012 - .03 * u))
                add(c, s * np.sin(np.pi * u ** .7) ** 1.3, .002 + p * .032, .55 + .45 * (p + 1) / pulses)
            addc(y, c, t, g * r.uniform(.8, 1.05))
    t = taxis(n)
    tr = np.sin(TAU * whole(3120, n) * t + .6 * lfo(n, r, 3)) * np.maximum(0, np.sin(TAU * whole(47, n) * t)) ** .7      # tree crickets, far trill
    y += .10 * tr * (1 + .5 * lfo(n, r, .4))
    y += .05 * np.sin(TAU * whole(7350, n) * t) * np.maximum(0, np.sin(TAU * whole(61, n) * t)) * (1 + .7 * lfo(n, r, .5))
    y += .012 * cnoise(n, r, [(60, -4), (250, 0), (1500, -8), (6000, -16), (14000, -26)])
    return finish_loop(y, -25)


def owl():
    r = rng(A + "owl")
    y = np.zeros(ns(3.9))
    for t, d, f, g in ((.03, .34, 352, .75), (.56, .15, 360, .55), (.80, .52, 372, 1.0), (1.86, .40, 356, .85), (2.62, .62, 348, .80)):
        n = ns(d)
        u = np.linspace(0, 1, n)
        fr = f * (1 + .05 * np.sin(np.pi * u) - .06 * u ** 3) * (1 + .006 * np.sin(TAU * 6.5 * u * d))
        e = np.sin(np.pi * u ** .75) ** .8
        nz = svf_bp(white(n, r), fr, 9)
        s = sweep(fr) + .16 * sweep(2 * fr, .5) + .07 * sweep(3 * fr, 1) + .10 * nz / np.std(nz)
        add(y, e * s, t, g)
    h = bnoise(ns(.5), r, 200, 1500, 9) * np.exp(-taxis(ns(.5)) / .10)                                # woods answer faintly
    w = conv(y, h)[:len(y)]
    return finish(y + .10 * w / np.std(w) * np.std(y), fout=.5)


def sea():
    r = rng(A + "sea_loop")
    dur = 24.0
    n = ns(dur)
    t = taxis(n)
    y = .30 * cnoise(n, r, [(30, -4), (80, 0), (250, -3), (800, -8), (2500, -15), (8000, -28)]) * (1 + .3 * lfo(n, r, .5))
    lows, mids, highs = bnoise(n, r, 40, 220, 9), bnoise(n, r, 250, 1500, 6), bnoise(n, r, 1800, 9000, 6)
    for t0, g, s in ((1.0, 1.0, 1.0), (7.4, .72, 1.15), (12.9, .95, .9), (18.6, .80, 1.1)):
        u = (t - t0) % dur
        rise = lambda a, b, c: np.clip((u - a) / b, 0, 1) ** 1.6 * np.exp(-np.maximum(u - a - b, 0) / c)
        y += g * (1.1 * rise(0, 2.2 * s, .9) * lows + .95 * rise(1.3 * s, 1.1 * s, 1.1 * s) * mids + .50 * rise(1.7 * s, .9 * s, 1.9 * s) * highs)
    y += .10 * highs * (1 + .6 * lfo(n, r, .7)) * (1 + .3 * lfo(n, r, 20))
    return finish_loop(y, -21)


def fire():
    r = rng(A + "fire_loop")
    dur = 9.0
    n = ns(dur)
    y = .55 * cnoise(n, r, [(25, -4), (60, 0), (180, -2), (600, -9), (2000, -18), (8000, -32)]) * (1 + .5 * lfo(n, r, 7) + .25 * lfo(n, r, 1.5))
    y += .10 * bnoise(n, r, 1500, 7000, 6) * (1 + .6 * lfo(n, r, 4))
    k = np.zeros(n)
    act = undb(9 * lfo(n, r, 1.2))                                                                     # crackle comes in flurries
    i = r.choice(n, 430, p=act / act.sum())
    np.add.at(k, i, np.minimum(r.pareto(1.6, 430) * .5 + .1, 6) * r.choice([1, -1], 430))
    kr = tick(ns(.012), r, 900, 9000, .0016) + .5 * modes(ns(.012), [1450, 2600, 4100], .008, None, r, .0001)
    y += 1.1 * cconv(k, kr)
    for t in r.uniform(0, dur, 9):                                                                     # sap pops
        c = 1.6 * thump(ns(.05), 520, 260, .003, .007, .0004) + 2.2 * tick(ns(.05), r, 700, 6000, .003)
        addc(y, c, t, r.uniform(.7, 1.6))
        for q in range(int(r.integers(1, 5))):
            addc(y, tick(ns(.01), r, 2000, 9000, .001), t + r.uniform(.01, .12), r.uniform(.3, 1))
    return finish_loop(y, -21)


def rain():
    r = rng(A + "rain_loop")
    dur = 8.0
    n = ns(dur)
    y = cnoise(n, r, [(80, -18), (300, -9), (900, -3), (2500, 0), (6000, -2), (11000, -7), (18000, -16)]) * (1 + .10 * lfo(n, r, 1.2) + .06 * lfo(n, r, 6))
    k = np.zeros(n)
    m = 5200
    np.add.at(k, r.integers(0, n, m), np.minimum(r.pareto(2.2, m) * .5 + .1, 2.2) * r.choice([1, -1], m))
    y += .55 * (lambda z: z / np.std(z))(cconv(k, tick(ns(.006), r, 1500, 9000, .0009)))
    b = np.zeros(n)
    for t in r.uniform(0, dur, 420):                                                                   # drops in puddles
        addc(b, bubble(ns(.045), r, np.exp(r.uniform(np.log(700), np.log(3400))), r.uniform(.004, .012), .4), t, r.uniform(.15, 1) ** 2)
    y += .30 * b / np.std(b)
    y += .16 * bnoise(n, r, 150, 600, 9)
    return finish_loop(y, -22)


def distant_war(v):
    """Front line beyond the hills: far booms rolling into each other, once with a machine gun tapping away."""
    r = rng(A + "distant_war_%d" % v)
    dur = [6.0, 6.5, 8.0, 7.0][v - 1]
    n = ns(dur)
    y = np.zeros(n)

    def boom(t, g, kind="he_med", smear=.022):
        s = boom_source(r, kind, ns(1.2), 3.0, 1.2)
        ir = np.zeros(ns(.4))
        ir[(r.gamma(1.8, smear, 14) * SR).astype(int).clip(0, len(ir) - 1)] += r.uniform(.2, 1, 14)
        c = conv(s, ir)
        add(y, c / np.abs(c).max(), t, g)
    if v == 1:                                                                                        # battery salvo
        for t, g in ((.10, .8), (.62, 1.0), (1.02, .7), (1.75, .9)):
            boom(t, g)
    elif v == 2:                                                                                      # machine gun bursts, one thump
        for t0, k in ((.12, 9), (1.35, 6), (2.45, 12)):
            for i in range(k):
                s, th = distant_source(r, GUNS["rifle_762"], 3.0, ns(.25))
                c = filt(s + .6 * th, lp(700, 2))
                add(y, c / np.abs(c).max(), t0 + i * .094 + r.uniform(-.004, .004), .62 * r.uniform(.8, 1.05))
        boom(1.9, .8)
        boom(3.4, .35)
    elif v == 3:                                                                                      # barrage
        for t in np.sort(r.uniform(.05, 4.6, 15)):
            boom(t, r.uniform(.3, 1.0), r.choice(["he_med", "he_big"]), .035)
    else:                                                                                             # one very big one
        boom(.10, 1.0, "he_big", .05)
        boom(.95, .45, "he_big", .06)
        boom(2.6, .22)
    y /= np.abs(y).max()
    ro = rolling(y[:ns(min(dur - .5, 4.8))], n, r, 4.5, .15, 420, 120, 1.8, 6.0, 60)
    y = y + .30 * ro / np.abs(ro).max()
    y = air_filter(y, 2500, [(250, 0), (500, -5), (900, -16), (1800, -38), (3500, -60)])
    y = fades(filt(y, hp(48), lp(800, 3)), .03, 0)
    return finish(drive(y / np.abs(y).max(), 1.3), fin=.03, fout=.35 * dur, hpf=30)


def alarm():
    """Prison siren: mechanical rotor siren winding up and down through a horn, exactly one wail per loop."""
    r = rng(A + "alarm_loop")
    dur = 6.0
    n = ns(dur)
    u = np.arange(n) / n
    f = 330 + 430 * (.5 - .5 * np.cos(TAU * u)) ** .75
    f *= np.round(f.sum() / SR) / (f.sum() / SR)                                                        # whole number of cycles
    ph = TAU * np.cumsum(f) / SR
    y = sum(a * np.sin(k * ph + p) for k, a, p in ((1, 1, 0), (2, .62, .8), (3, .48, 1.7), (4, .30, .4), (5, .22, 2.2), (6, .14, 1), (7, .10, 0), (8, .07, 2), (10, .04, 1)))
    y = cdrive(y / np.std(y), .7, .15)
    y = cfilt(y, hp(260), peak(900, 5, 1.3), peak(1900, 4, 1.6), lp(4800))
    y = y / np.std(y) + .05 * bnoise(n, r, 700, 4000, 6)
    y *= .80 + .20 * (.5 - .5 * np.cos(TAU * u)) + .02 * lfo(n, r, 9)
    return finish_loop(y, -17)


def radio_static():
    r = rng(A + "radio_static_loop")
    n = ns(6.0)
    y = cnoise(n, r, [(120, -26), (350, -4), (900, 0), (2400, -1), (3400, -8), (5000, -30), (12000, -50)]) * undb(3.5 * lfo(n, r, 2.5) + 2 * lfo(n, r, 14))
    k = np.zeros(n)
    m = 260
    np.add.at(k, r.integers(0, n, m), r.pareto(1.8, m) * r.choice([1, -1], m))
    k = cfilt(k, hp(400), lp(3200))
    y += .45 * k / np.std(k)
    y += .10 * np.sin(TAU * whole(1220, n) * taxis(n) + 9 * lfo(n, r, .8)) * np.maximum(0, .3 + lfo(n, r, .6))     # heterodyne whistle drifting by
    y += .10 * tone(n, r, 100, .2, 2, (1, .6, .4, .3))
    return finish_loop(cdrive(y / np.std(y), .4), -21)


def generator():
    return engine(A + "generator_loop", 1500, 2, 3.2, -20, tau=.0030, pipe_f=64, pipe_fb=.4, muffler=560, body=[(100, 4, 2), (300, 3, 2), (720, 3, 2)], flow=.22, flow_band=(250, 1900),
                  knock=.20, knock_t=.008, valves=.08, jit=.004, lope=.03, cylvar=.2, hpf=38,
                  extra=layers(gears(.22, (100, 1), (200, .7), (1250, .30), (2500, .14)), air_noise(.26, [(80, -8), (350, 0), (1400, -4), (5000, -16), (12000, -32)], .1, 5)))


def flies():
    r = rng(A + "flies_loop")
    n = ns(9.0)
    y = np.zeros(n)
    for f, g, sp in ((186, 1.0, .55), (221, .7, .8), (158, .55, .4), (247, .4, 1.1)):
        d = lfo(n, r, sp)                                                                             # distance: near when negative
        near = undb(-9 * d - 4)
        fr = whole(f, n)
        ph = TAU * fr * taxis(n) + TAU * 1.6 * lfo(n, r, 1.4) + .9 * lfo(n, r, 9)
        w = sum(a * np.sin(k * ph + k * k) for k, a in enumerate((1, .85, .55, .42, .25, .18, .11, .07, .04), 1))
        w *= (1 + .25 * lfo(n, r, 24)) * near
        gate = np.clip(1.6 + 2.6 * lfo(n, r, .45), 0, 1)                                               # lands now and then
        y += g * w * smooth_periodic(gate, .05)
    y = cfilt(y, hp(130), peak(640, 4, 1), lp(5200))
    return finish_loop(y, -24)


def smooth_periodic(x, sec):
    k = max(3, int(sec * SR))
    w = np.hanning(k + 2)[1:-1]
    return np.roll(cconv(x, w / w.sum()), -(k // 2))


SOUNDS = dict(wind_loop=wind, wind_trees_loop=wind_trees, birds_loop=birds, crickets_loop=crickets, owl=owl, sea_loop=sea, fire_loop=fire, rain_loop=rain, alarm_loop=alarm,
              radio_static_loop=radio_static, generator_loop=generator, flies_loop=flies, **{"distant_war_%d" % v: (lambda v=v: distant_war(v)) for v in (1, 2, 3, 4)})
