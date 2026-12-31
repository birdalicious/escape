"""footsteps/ - heel strike, toe roll 60-110 ms later, surface texture, and a subtle rubbery squish (blobs in boots)."""
import numpy as np
from dsp import *
from foley import cloth


def boot(n, r, weight=1.0, f=95):
    """The leg behind the boot: a short low thud."""
    return weight * thump(n, f * 1.9 * r.uniform(.93, 1.07), f * r.uniform(.94, 1.06), .008, .020, .0022)


def rubber(n, r, t, level, up=False):
    a, b = (420, 780) if up else (760, 430)
    return level * squish(n, r, a * r.uniform(.9, 1.1), b * r.uniform(.9, 1.1), r.uniform(.055, .085), 2.4, t, .35, .3)


def crumbs(n, r, count, t0, dur, lo, hi, tau, shape=1.0):
    """Dense small contacts under the sole (gravel, soil): Poisson grains with pareto sizes."""
    y = np.zeros(n)
    for t in t0 + dur * r.beta(1.4, 2.2 * shape, count):
        f = np.exp(r.uniform(np.log(lo), np.log(hi)))
        d = tau * r.uniform(.5, 1.6) * (lo / f) ** .4 * 4
        c = modes(ns(.03), [f, f * r.uniform(1.3, 2.1)], [d, d * .7], [1, .6], r, .00012)
        add(y, c, t, min(r.pareto(2.4) * .5 + .12, 1.5) * (1 - .75 * (t - t0) / dur))
    return y


def step(surface, v):
    r = rng("footsteps/%s_%d" % (surface, v))
    n = ns(.40)
    toe = r.uniform(.070, .115)                                              # heel-to-toe time and balance differ per variant
    ht = r.uniform(.45, .8)
    j = lambda s=.12: r.uniform(1 - s, 1 + s)
    y = np.zeros(n)
    if surface == "grass":
        for t, g in ((0, 1.0), (toe, ht)):
            m = n - ns(t)
            c = .55 * boot(m, r, 1, 82) + .55 * bands(m, r, [150, 400, 1000, 2500, 5500, 10000], [-2, -4, -5, -2, 0, -5], [.004, .005, .008, .012, .014, .014],
                                                     [.018, .016, .018, .024, .026, .022]) * (1 + .7 * lfo(m, r, 70, periodic=False))
            add(y, c, t, g)
        y += .35 * fit(cloth(.24, r, 1800 * j(), 8500, .35, 130), n)
        y += rubber(n, r, .012, .16)
    elif surface == "dirt":
        for t, g in ((0, 1.0), (toe, ht)):
            m = n - ns(t)
            c = 1.0 * boot(m, r, 1, 88) + .65 * bands(m, r, [140, 320, 750, 1700, 4000, 9000], [0, 0, -3, -7, -11, -18], [.002, .002, .003, .003, .003, .003],
                                                     [.022, .019, .016, .013, .011, .008])
            add(y, c, t, g)
        y += .13 * crumbs(n, r, 45, .004, .19, 900, 5200, .0016)
        y += rubber(n, r, .010, .20)
    elif surface == "gravel":
        for t, g in ((0, 1.0), (toe, ht)):
            add(y, .55 * boot(n - ns(t), r, 1, 92), t, g)
            add(y, .62 * crumbs(n - ns(t), r, int(120 * j(.25)), .002, .15 * j(), 1100, 7500, .0015), t, g)
            add(y, .30 * crumbs(n - ns(t), r, int(34 * j(.25)), .001, .12, 420, 1400, .0032), t, g)
        y += .10 * bnoise(n, r, 2500, 9000, 9) * env_ad(n, .02, .05)
        y += rubber(n, r, .012, .13)
    elif surface == "concrete":
        for t, g, b in ((0, 1.0, 1.0), (toe, ht * .8, .7)):
            m = n - ns(t)
            c = .85 * boot(m, r, 1, 104) + .62 * bands(m, r, [220, 480, 1000, 2200, 5000, 10000], [-2, 0, -2, -5, -9, -15], .0007, np.array([.013, .011, .009, .007, .005, .004]) * b)
            c += .28 * modes(m, np.array([640, 1130, 1780, 2650]) * j(), [.030, .024, .018, .012], [1, .8, .5, .3], r, .0006)
            add(y, c, t, g)
        y += .06 * fit(cloth(.16, r, 2500, 9000, .3, 160), n)                   # scuff
        y += rubber(n, r, .020, .22)
    elif surface == "wood":
        b = [138, 156, 124, 170][v - 1]
        for t, g in ((0, 1.0), (toe, ht * .85)):
            m = n - ns(t)
            c = .65 * boot(m, r, 1, 100) + .85 * modes(m, b * np.array([1, 1.71, 2.55, 3.72, 5.3, 7.9]) * r.uniform(.98, 1.02, 6), [.120, .095, .070, .050, .032, .020],
                                                       [1, .9, .7, .45, .28, .15], r, .0016)
            c += .22 * bands(m, r, [500, 1200, 3000, 7000], [0, -2, -6, -12], .0008, [.009, .007, .005, .003])
            add(y, c, t, g)
        if v in (2, 4):                                                       # a loose board answers
            y += .10 * modes(n, np.array([510, 930, 1480]), .03, [1, .7, .4], r) * (np.sin(TAU * 74 * taxis(n)) > .75) * env_ad(n, .02, .05, delay=.05)
        y += rubber(n, r, .014, .17)
    elif surface == "metal":
        f0 = [148, 172, 131, 160][v - 1]
        pl = plate(n, r, f0, .34, 34, 1.7, .0009, 900, -2.0, 7000, .006)
        add(y, .70 * pl, 0)
        add(y, .70 * pl[:n - ns(toe)], toe, ht * .7)
        for t, g in ((0, 1.0), (toe, ht * .8)):
            add(y, .55 * boot(n - ns(t), r, 1, 108) + .28 * tick(n - ns(t), r, 700, 6000, .004), t, g)
        for t in r.uniform(.03, .17, 3):                                       # grating rattle
            add(y, metal(ns(.1), r, 1900, 6500, 6, .05), t, .02 * r.uniform(.4, 1))
        y += rubber(n, r, .016, .16)
    return y


def water(v):
    r = rng("footsteps/water_%d" % v)
    n = ns(.52)
    y = .7 * boot(n, r, 1, 84)
    y += .60 * bands(n, r, [250, 600, 1300, 2800, 6000, 11000], [-4, 0, 0, -2, -6, -12], .002, [.022, .022, .024, .026, .022, .016], -9, .06)
    y += .70 * bubble(n, r, [255, 310, 215][v - 1], .034, .8, .040, .007)
    y += .45 * bubble(n, r, [470, 380, 560][v - 1], .024, .9, .105 + .01 * v, .005)
    for t in events(r, 32, .46, lambda u: np.exp(-((u - .32) / .22) ** 2)):
        add(y, bubble(ns(.05), r, np.exp(r.uniform(np.log(700), np.log(4200))), r.uniform(.004, .012), .5), t, r.uniform(.05, .30))
    y += .30 * bnoise(n, r, 700, 5200, 9) * env_pts(n, [(0, 0), (.10, .1), (.17, 1), (.24, .3), (.5, 0)], .02) * (1 + .7 * lfo(n, r, 45, periodic=False)) / 3   # leg pulls out
    y += rubber(n, r, .13, .20, True)
    return y


def crawl(v):
    r = rng("footsteps/crawl_%d" % v)
    d = [.52, .62, .46][v - 1]
    n = ns(d + .06)
    y = fit(cloth(d, r, 600, [3800, 2900, 5200][v - 1], [.4, .55, .35][v - 1], 60), n) / 1.2
    y += .5 * fit(cloth(d * .9, r, 1700, 8000, .45, 150), n)
    t1 = r.uniform(.07, .13)
    y += .40 * add(np.zeros(n), thump(ns(.12), 170, 92, .008, .020, .004), t1)
    y += .25 * add(np.zeros(n), thump(ns(.12), 190, 105, .008, .016, .004), t1 + r.uniform(.16, .24))
    y += .05 * crumbs(n, r, 40, .05, d * .8, 900, 4500, .0015)
    y += .30 * squish(n, r, 420, 260, .20, 2.0, d * .35, .35, .4)              # belly
    return y


def land(v):
    r = rng("footsteps/land_%d" % v)
    n = ns(.55)
    y = 1.15 * thump(n, 185, [70, 62][v - 1], .012, .036, .002)
    for t, g in ((0, 1.0), (r.uniform(.016, .034), .8)):                       # two boots, not quite together
        add(y, .62 * bands(n, r, [160, 400, 950, 2200, 5000], [0, -1, -4, -9, -15], .0012, [.026, .020, .015, .010, .007]), t, g)
    y += .12 * crumbs(n, r, 50, .01, .24, 900, 5000, .0016)
    y += .42 * squish(n, r, 640, 290, .15, 2.0, .018, .40, .25)                # the jelly compresses...
    y += .24 * squish(n, r, 300, 560, .12, 2.2, .165, .50, .4)                 # ...and springs back
    y += .22 * fit(cloth(.26, r, swell=.25), n)
    y += .06 * add(np.zeros(n), metal(ns(.2), r, 2100, 7800, 9, .07), .03)     # kit rattles
    return y


SOUNDS = {}
for _s, _c in (("grass", None), ("dirt", 8.5), ("gravel", 10), ("concrete", 9.5), ("wood", 9), ("metal", 9)):
    for _v in range(1, 5):
        SOUNDS["%s_%d" % (_s, _v)] = lambda s=_s, v=_v, c=_c: punch(step(s, v), c or 10, .05, fout=.14, hpf=35)
for _v in (1, 2, 3):
    SOUNDS["water_%d" % _v] = lambda v=_v: punch(water(v), 10, .05, fout=.16, hpf=35)
    SOUNDS["crawl_%d" % _v] = lambda v=_v: punch(crawl(v), 11, .05, fout=.14, hpf=35)
for _v in (1, 2):
    SOUNDS["land_%d" % _v] = lambda v=_v: punch(land(v), 8, .05, fout=.2, hpf=30)
