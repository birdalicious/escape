"""foley/ - weapon handling, gear, medical, doors. Everything is built from a few gestures:
click (damped modes), scrape (friction noise), cloth (crackling band noise), creak (stick-slip pulses through modes)."""
import numpy as np
from dsp import *
from weapons import clack as _clack


def clack(n, r, kind):
    return _clack(ns(.3), r, kind, 1.7)                                                      # handled, not fired: longer ring


def click(n, r, f=2600, t60=.014, body=0.0, bf=420, bright=.5):
    """Small latch / switch: a few damped partials plus a contact tick; body adds a dull housing knock."""
    y = modes(n, f * np.array([1, 1.57, 2.26, 3.18, 4.4]) * r.uniform(.96, 1.04, 5), t60 * np.array([1, .9, .7, .55, .4]), [1, .8, .6, .4, .3], r, .00015)
    y += bright * tick(n, r, 2500, 13000, .0009)
    if body:
        y += body * modes(n, bf * np.array([1, 1.7, 2.5]), [.045, .03, .02], [1, .6, .35], r, .0012)
    return y / np.abs(y).max()


def scrape(dur, r, lo, hi, grain=140, rough=.8, shape=(.25, .6), slope=12):
    """Something sliding: band noise with stick-slip roughness. shape = (attack share, release start share)."""
    n = ns(dur)
    x = bnoise(n, r, lo, hi, slope)
    x *= np.maximum(0, 1 + rough * lfo(n, r, grain, 1.0, periodic=False))
    return x * env_pts(n, [(0, 0), (shape[0] * dur, 1), (shape[1] * dur, .8), (dur, 0)], shape="cos") / 3


def cloth(dur, r, lo=700, hi=6500, swell=.4, crackle=60, soft=.6):
    """Fabric: dull friction swell with many tiny crinkles in it."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    e = np.sin(np.pi * u ** (np.log(.5) / np.log(swell))) ** 1.3
    k = np.maximum(0, lfo(n, r, crackle, 1.0, periodic=False)) ** 1.6
    x = cnoise(n, r, [(60, -26), (200, -9), (500, -3), (lo, 0), (hi * .5, -4), (hi, -12), (16000, -34)])
    b = cnoise(n, r, [(40, -8), (120, 0), (400, -4), (1200, -16), (4000, -40)])
    return e * (x * (soft * .35 + k) + .45 * b * (1 + .6 * lfo(n, r, 12, periodic=False))) / 3


def rip(dur, r, rate0, rate1, lo=1800, hi=9000):
    """Tearing / velcro: thousands of fibres letting go at a gliding rate."""
    n = ns(dur)
    f = np.linspace(rate0, rate1, n) * (1 + .25 * lfo(n, r, 14, periodic=False))
    ph = np.cumsum(f) / SR
    i = np.flatnonzero(np.diff(np.floor(ph)) > 0)
    y = np.zeros(n)
    y[i] = r.gamma(1.2, 1, len(i)) * r.choice([1, -1], len(i))
    h = bnoise(1024, r, lo, hi, 12) * np.exp(-np.arange(1024) / SR / .0011)
    y = conv(y, h)[:n]
    y /= np.std(y)
    return y * env_pts(n, [(0, 0), (.06 * dur, 1), (.8 * dur, .9), (dur, 0)], shape="cos") / 4


def creak(dur, r, pts, res, t60=.035, jitter=.10, hit=.0003, swell=True):
    """Stick-slip: pulses at a gliding rate `pts` [(share, Hz)] ringing the resonances `res`. The level follows the
    rate, sags and surges, and the resonances drift a little with the load."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    f = np.interp(u, [p[0] for p in pts], [p[1] for p in pts]) * (1 + .10 * lfo(n, r, 7, periodic=False))
    ph = np.cumsum(np.maximum(f, 1)) / SR
    i = np.flatnonzero(np.diff(np.floor(ph + jitter * lfo(n, r, 90, periodic=False))) > 0)
    x = np.zeros(n)
    x[i] = r.uniform(.35, 1, len(i)) * (f[i] / f.max()) ** .7
    a, b = (modes(ns(1.4 * t60), np.asarray(res, float) * k, t60, np.linspace(1, .45, len(res)), r, hit) for k in (.93, 1.09))
    m = .5 + .5 * lfo(n, r, 3, periodic=False).clip(-1, 1)
    y = conv(x, a)[:n] * m + conv(x, b)[:n] * (1 - m)
    if swell:
        y *= np.sin(np.pi * u ** .8) ** .8 * undb(5.0 * lfo(n, r, 5, periodic=False))
    return y / (np.abs(y).max() + 1e-9)


def jingle(n, r, count, dur, lo=2800, hi=9500, t60=.22):
    """Keys, links, casings: many small bright rings."""
    y = np.zeros(n)
    for t in r.uniform(0, dur, count):
        f = np.exp(r.uniform(np.log(lo), np.log(hi)))
        m = ns(min(t60 * 1.3, .5))
        add(y, modes(m, f * np.array([1, 1.62, 2.35]) * r.uniform(.98, 1.02, 3), t60 * r.uniform(.4, 1.1) * np.array([1, .7, .5]), [1, .7, .4], r, .0001), t, r.uniform(.2, 1))
    return y / (np.abs(y).max() + 1e-9)


def seq(dur, *items):
    """Timeline: items = (time, signal, level); every signal is peak-normalised first."""
    y = np.zeros(ns(dur))
    for t, x, g in items:
        add(y, x / (np.abs(x).max() + 1e-9), t, g)
    return y


def knock(n, f, t60=.05, r=None, hit=.0012):
    return modes(n, f * np.array([1, 1.58, 2.31, 3.4]), t60 * np.array([1, .8, .6, .4]), [1, .7, .4, .25], r, hit)


S15, S08, S25 = ns(.15), ns(.08), ns(.25)


def mag_out():
    r = rng("foley/mag_out")
    return seq(.46, (0.004, click(S08, r, 2300, .016, .5, 520), .75), (.022, scrape(.10, r, 900, 5200, 190), .50), (.105, knock(S15, 330, .05, r), .55),
               (.108, click(S08, r, 3100, .012), .28), (.12, scrape(.14, r, 500, 2600, 90), .16), (.16, cloth(.24, r), .14))


def mag_in():
    r = rng("foley/mag_in")
    return seq(.50, (.0, scrape(.09, r, 1000, 5600, 210, shape=(.5, .9)), .34), (.088, clack(S25, r, "bolt"), 1.0), (.088, knock(S15, 205, .07, r), .75),
               (.094, click(S08, r, 2700, .02), .4), (.255, knock(S15, 260, .05, r, .002), .50), (.256, cloth(.10, r), .16))


def bolt(v):
    r = rng("foley/bolt_%d" % v)
    a, b, k1, k2 = [(.10, .27, "buffer", "bolt"), (.085, .235, "loose", "loose")][v - 1]
    return seq(.52, (.0, scrape(a, r, 1300, 6500, 260, shape=(.2, .8)), .40), (a - .004, clack(S25, r, k1), .72), (a + .012, scrape(.05, r, 1500, 5000, 200), .12),
               (b - .045, scrape(.05, r, 1600, 7500, 260, shape=(.6, .95)), .34), (b, clack(S25, r, k2), 1.0), (b, knock(S15, 240, .06, r), .55),
               (b + .02, metal(S15, r, 2600, 7800, 8, .06), .14))


def slide():
    r = rng("foley/slide")
    return seq(.38, (.0, scrape(.055, r, 2200, 9000, 320), .36), (.052, clack(S15, r, "slide"), .75), (.13, scrape(.035, r, 2400, 9500, 320, shape=(.6, .95)), .30),
               (.162, clack(S25, r, "slide"), 1.0), (.162, knock(S15, 430, .04, r), .5))


def bolt_action():
    r = rng("foley/bolt_action")
    return seq(1.02, (.004, clack(S25, r, "slide"), .55), (.03, scrape(.05, r, 900, 4200, 160), .16), (.13, scrape(.15, r, 1100, 6200, 240, shape=(.3, .85)), .42), (.272, clack(S25, r, "bolt"), .85),
               (.30, jingle(S25, r, 2, .02, 3600, 7000, .16), .16), (.46, scrape(.16, r, 1000, 5600, 220, shape=(.3, .9)), .40), (.615, clack(S25, r, "bolt"), .60),
               (.74, clack(S25, r, "heavy"), .95), (.742, knock(S15, 230, .06, r), .5))


def pump():
    r = rng("foley/pump")
    return seq(.56, (.0, scrape(.10, r, 700, 5200, 170, shape=(.25, .8)), .52), (.094, clack(S25, r, "heavy"), .85), (.095, knock(S15, 390, .06, r), .6),
               (.215, scrape(.10, r, 800, 6000, 190, shape=(.4, .9)), .55), (.31, clack(S25, r, "heavy"), 1.0), (.311, knock(S15, 300, .07, r), .7), (.315, clack(S15, r, "bolt"), .35))


def shell_insert(v):
    r = rng("foley/shell_insert_%d" % v)
    p = [1, 1.13][v - 1]
    return seq(.36, (.0, knock(S15, 520 * p, .035, r, .0016), .45), (.018, scrape(.10, r, 600 * p, 3400, 260, shape=(.4, .85)), .36), (.118, clack(S15, r, ["bolt", "slide"][v - 1]), .85),
               (.118, knock(S15, 300 * p, .05, r), .6), (.135, modes(S15, np.array([870, 1310, 1940]) * p, .10, [1, .6, .4], r), .16))


def belt(r, dur, links):
    """Ammunition belt dragged over metal: clustered brass clinks."""
    n = ns(dur + .2)
    y = np.zeros(n)
    for t in np.sort(r.uniform(0, dur, links)):
        add(y, metal(S15, r, r.uniform(1900, 3400), 9000, 6, r.uniform(.03, .09), .4, .0002, -1), t, r.uniform(.25, 1))
        add(y, knock(S08, r.uniform(500, 900), .02, r), t, .3 * r.uniform(.3, 1))
    return y


def belt_reload():
    r = rng("foley/belt_reload")
    return seq(2.5, (.01, click(S15, r, 1900, .03, .6, 380), .55), (.05, creak(.13, r, [(0, 90), (1, 160)], [900, 1700, 2900, 4300], .03), .12), (.20, clack(S25, r, "heavy"), .50),
               (.42, belt(r, .62, 34), .55), (1.10, belt(r, .22, 9), .40), (1.36, clack(S25, r, "loose"), .35),
               (1.55, clack(S25, r, "clank"), .95), (1.55, knock(S25, 190, .09, r), .8), (1.92, scrape(.11, r, 900, 5200, 220, shape=(.3, .85)), .40), (2.02, clack(S25, r, "heavy"), .75),
               (2.16, scrape(.06, r, 1100, 6000, 220, shape=(.6, .95)), .3), (2.22, clack(S25, r, "clank"), .85))


def launcher_reload():
    r = rng("foley/launcher_reload")
    tube = lambda f, d: modes(ns(.4), f * np.array([1, 3, 5, 7.1]), d * np.array([1, .7, .5, .35]), [1, .6, .35, .2], r, .0015)
    return seq(1.95, (.0, cloth(.30, r), .22), (.30, knock(S15, 410, .05, r), .42), (.33, scrape(.42, r, 380, 3000, 130, shape=(.2, .9), slope=9), .50), (.40, tube(118, .25), .16),
               (.75, tube(142, .30), .70), (.75, clack(S25, r, "heavy"), .75), (1.05, creak(.16, r, [(0, 70), (.6, 130), (1, 60)], [700, 1350, 2300, 3700], .03), .30),
               (1.24, clack(S25, r, "clank"), .90), (1.24, knock(S25, 215, .08, r), .6), (1.42, cloth(.36, r), .20), (1.62, click(S08, r, 2100, .02, .4), .40))


def dryfire():
    r = rng("foley/dryfire")
    return seq(.13, (.001, click(S08, r, 3300, .016, .30, 700, .6), 1.0), (.001, knock(S08, 640, .022, r, .0006), .45), (.021, click(S08, r, 4600, .008), .14))


def firemode():
    r = rng("foley/firemode")
    return seq(.10, (.001, click(S08, r, 4200, .009, .20, 900), .55), (.024, click(S08, r, 3500, .012, .30, 760), 1.0))


def ads(v):
    r = rng("foley/ads_%s" % v)
    n = ns(.24)
    up = v == "in"
    u = np.linspace(0, 1, n)
    f = (380 + 520 * u) if up else (850 - 480 * u)
    w = svf_bp(white(n, r), f, 1.1)
    y = .5 * w / np.std(w) / 3 * np.sin(np.pi * u ** (.8 if up else .6)) ** 1.6
    add(y, cloth(.20, r, 900, 5200, .5 if up else .3), .01, .75)
    add(y, click(S08, r, 2900 if up else 2300, .010, .3, 600), .150 if up else .035, .10)
    add(y, metal(S08, r, 3100, 7400, 5, .03), .165 if up else .055, .035)
    return y


def grenade_pin():
    r = rng("foley/grenade_pin")
    ring = lambda f, d: modes(ns(.45), f * np.array([1, 1.48, 2.18, 2.9]), d * np.array([1, .8, .6, .4]), [1, .7, .5, .3], r, .0001)
    return seq(.72, (.002, ring(3150, .10), .30), (.03, scrape(.075, r, 2600, 9500, 420, shape=(.3, .9)), .46), (.105, ring(4250, .30), .85), (.105, click(S08, r, 3600, .01), .5),
               (.33, clack(S15, r, "slide"), .60), (.332, ring(2250, .24), .55), (.42, ring(5200, .15), .14))


def whoosh(dur, r, f0, f1, f2, q=1.2, peak_at=.5, sharp=2.0):
    """Air displaced by a fast swing: noise band gliding f0 -> f1 -> f2."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    f = np.exp(np.interp(u, [0, peak_at, 1], np.log([f0, f1, f2])))
    x = svf_bp(white(n, r), f, q)
    e = np.where(u < peak_at, u / peak_at, (1 - u) / (1 - peak_at))
    return x / np.std(x) * (e ** sharp) / 3


def throw():
    r = rng("foley/throw")
    return seq(.46, (.0, cloth(.26, r, swell=.35), .38), (.06, whoosh(.34, r, 260, 950, 330, 1.3, .42), 1.0), (.10, whoosh(.24, r, 900, 2600, 1100, 1.0, .4), .30))


def grenade_bounce(v):
    r = rng("foley/grenade_bounce_%d" % v)
    f = [1180, 940][v - 1]
    hit = lambda k: modes(S15, f * k * np.array([1, 1.83, 2.71, 3.9]), [.055, .04, .03, .02], [1, .7, .45, .3], r, .0004) + .9 * thump(S15, 260, 120, .006, .016, .0008) + \
        .25 * bands(S15, r, [400, 1000, 2500, 6000], [0, -2, -5, -9], .0004, [.008, .006, .004, .003])
    t2 = [.165, .120][v - 1]
    return seq(.40, (.001, hit(1), 1.0), (t2, hit(1.04), .38), (t2 + .085, hit(1.07), .15), (.01, bands(ns(.25), r, [1500, 3500, 7000], [0, -2, -5], .01, .04), .06))


def smoke_loop():
    r = rng("foley/smoke_loop")
    n = ns(4.0)
    x = cnoise(n, r, [(100, -30), (400, -12), (1200, -2), (2600, 0), (5200, -4), (9000, -10), (16000, -23)])
    spit = np.maximum(0, lfo(n, r, 32)) ** 2
    y = x * (1 + .16 * lfo(n, r, 5) + .55 * spit)
    y += .22 * bnoise(n, r, 180, 700, 9) * (1 + .8 * lfo(n, r, 9))
    return finish_loop(y, -20)


def knife():
    r = rng("foley/knife")
    return seq(.42, (.0, whoosh(.24, r, 700, 3400, 1300, 1.6, .45, 2.4), 1.0), (.02, whoosh(.20, r, 300, 900, 400, 1.2, .5), .45),
               (.055, modes(ns(.35), np.array([3850, 6120, 8240, 10900]), [.30, .22, .15, .08], [1, .7, .5, .3], r, .003), .24), (.0, cloth(.2, r), .12))


def rustle(v):
    r = rng("foley/rustle_%d" % v)
    d, lo, hi, sw = [(.42, 700, 5200, .35), (.55, 500, 3600, .5), (.36, 1100, 7500, .3), (.62, 600, 4600, .6)][v - 1]
    it = [(.0, cloth(d, r, lo, hi, sw, [55, 38, 80, 46][v - 1]), 1.0)]
    if v in (2, 4):
        it += [(d * .45, cloth(d * .5, r, lo * 1.2, hi, .4), .6)]
    if v in (1, 4):
        it += [(d * .4, click(S08, r, 2700, .012, .4, 480), .16), (d * .62, metal(S08, r, 2900, 7500, 6, .04), .07)]
    return seq(d + .04, *it)


def drop_item():
    r = rng("foley/drop_item")
    th = lambda f: thump(S15, f * 1.8, f, .007, .022, .001) + .4 * knock(S15, f * 3.1, .04, r)
    return seq(.46, (.001, th(118), 1.0), (.002, clack(S25, r, "loose"), .40), (.0, cloth(.16, r, swell=.15), .35), (.115, th(150), .30), (.118, clack(S15, r, "bolt"), .16), (.19, clack(S15, r, "slide"), .07))


def pickup():
    r = rng("foley/pickup")
    return seq(.36, (.0, cloth(.20, r, 900, 6500, .5), .60), (.045, scrape(.07, r, 900, 4200, 180), .22), (.125, knock(S15, 480, .04, r), .55), (.127, click(S15, r, 2500, .02, .3), .60),
               (.16, whoosh(.16, r, 500, 1300, 1900, 1.4, .4), .20))


def zip_():
    r = rng("foley/zip")
    n = ns(.52)
    u = np.linspace(0, 1, n)
    f = 210 + 640 * np.sin(np.pi * np.clip(u * 1.02, 0, 1) ** .8) ** 1.2
    ph = np.cumsum(f * (1 + .05 * lfo(n, r, 40, periodic=False))) / SR
    i = np.flatnonzero(np.diff(np.floor(ph)) > 0)
    x = np.zeros(n)
    x[i] = r.uniform(.6, 1, len(i))
    h = modes(400, [2450, 3900, 5600, 7800], [.006, .005, .004, .003], [1, .9, .7, .5], r, .0001) + .3 * bnoise(2048, r, 1500, 9000)[:400] * np.exp(-np.arange(400) / 50)
    y = conv(x, h)[:n]
    y = y / np.std(y) + .30 * bnoise(n, r, 1800, 8500)
    y *= env_pts(n, [(0, 0), (.03, .7), (.30, 1), (.46, .8), (.50, .0), (.52, 0)], .01)
    add(y, click(S08, r, 3000, .015, .3), .46, 3.0)
    return y


def bandage():
    r = rng("foley/bandage")
    return seq(1.95, (.0, cloth(.2, r, 1500, 9000, .5, 120), .30), (.17, rip(.26, r, 900, 1500, 2200, 11000), .80), (.52, cloth(.34, r, 800, 4500, .4), .50), (.88, cloth(.30, r, 700, 4000, .4), .55),
               (1.20, cloth(.28, r, 700, 4200, .4), .50), (1.50, rip(.09, r, 1300, 1900, 2500, 9000), .35), (1.62, squish(ns(.2), r, 480, 300, .13, 2.2, 0, .3), .28), (1.62, cloth(.26, r, 500, 2600, .3), .40))


def tourniquet():
    r = rng("foley/tourniquet")
    it = [(.0, rip(.24, r, 700, 1200, 1700, 9500), .85), (.26, cloth(.24, r, 700, 4200, .4), .42), (.50, scrape(.13, r, 1200, 5200, 330), .35)]
    for k, t in enumerate((.70, .90, 1.09)):
        it += [(t, creak(.15, r, [(0, 60 + 15 * k), (.7, 120 + 25 * k), (1, 100)], [420, 760, 1240, 1900], .025), .32 + .06 * k), (t + .13, click(S15, r, 1900 + 150 * k, .02, .6, 420), .45)]
    return seq(1.42, *it, (1.30, click(S08, r, 2600, .016, .5), .7))


def injection():
    r = rng("foley/injection")
    n = ns(.2)
    hiss = bnoise(n, r, 2600, 11000, 9) * env_ad(n, .004, .045)
    return seq(.86, (.002, click(S08, r, 1500, .02, .7, 640), .50), (.004, bubble(ns(.06), r, 820, .009, .5), .30), (.22, cloth(.16, r), .20), (.42, click(S15, r, 2850, .018, .5, 560), 1.0), (.424, hiss, .38),
               (.45, squish(ns(.2), r, 520, 330, .11, 2.4, 0, .4), .26), (.70, click(S08, r, 2300, .014, .5), .35))


def wobble(n, r, f, rate, tau, depth=.5):
    """Jelly: low tone whose pitch and level wobble while it settles."""
    t = taxis(n)
    d = np.exp(-t / tau)
    w = np.sin(TAU * rate * t * (1 + .25 * t))
    return sweep(f * (1 + .22 * w * d) + 60 * np.exp(-t / .012)) * d * (1 - depth + depth * (.5 + .5 * np.cos(TAU * rate * t))) * env_ad(n, .002, 9)


def bodyfall(v):
    r = rng("foley/bodyfall_%d" % v)
    f = [84, 68][v - 1]
    return seq([.85, .98][v - 1], (.001, wobble(ns(.6), r, f, [11, 8.5][v - 1], .13), 1.0), (.001, thump(S25, 190, f * .8, .012, .035, .002), .85),
               (.001, bands(S25, r, [200, 500, 1000, 2000, 4500], [-3, 0, -3, -9, -16], .001, [.03, .026, .018, .012, .007]), .72),
               (.012, squish(ns(.3), r, 760, 300, .19, 2.0, 0, .40), .95), (.08, clack(S25, r, "loose"), .13), (.0, cloth(.34, r, swell=.12), .30),
               ([.26, .33][v - 1], wobble(ns(.4), r, f * 1.25, 13, .08), .36), ([.27, .34][v - 1], squish(ns(.2), r, 420, 800, .12, 2.2, 0, .5), .42), ([.33, .43][v - 1], metal(S25, r, 1900, 7000, 9, .08), .06))


def vault():
    r = rng("foley/vault")
    return seq(.72, (.0, cloth(.36, r, 700, 5200, .5), .42), (.07, thump(S15, 260, 150, .006, .016, .001), .50), (.071, tick(S08, r, 700, 5000, .006), .30), (.12, whoosh(.32, r, 240, 700, 300, 1.2, .5), .40),
               (.47, thump(S25, 160, 72, .010, .032, .0018), 1.0), (.471, tick(S08, r, 500, 4200, .010), .42), (.48, squish(ns(.2), r, 480, 300, .09, 2.2, 0, .3), .18), (.50, clack(S15, r, "loose"), .14), (.45, cloth(.22, r, swell=.2), .25))


def ladder(v):
    r = rng("foley/ladder_%d" % v)
    f = [392, 466][v - 1]
    rung = modes(ns(.4), f * np.array([1, 2.76, 5.40, 8.93, 13.3]), [.20, .16, .11, .07, .05], [1, .8, .5, .3, .2], r, .0006)
    return seq(.44, (.001, rung, .75), (.001, thump(S15, 230, 105, .007, .02, .0012), .80), (.002, tick(S08, r, 900, 6000, .005), .30), (.055, rung * .5, .18), (.02, cloth(.2, r), .14))


W_RES = [310, 520, 840, 1270, 1850, 2600]
M_RES = [420, 790, 1360, 2180, 3240, 4700]


def door_wood_open():
    r = rng("foley/door_wood_open")
    return seq(1.12, (.004, click(S15, r, 1450, .025, .8, 330), .75), (.06, knock(S15, 170, .06, r), .35), (.12, creak(.78, r, [(0, 38), (.25, 85), (.55, 150), (.8, 105), (1, 40)], W_RES, .028, .16), .55),
               (.10, scrape(.8, r, 180, 900, 30, .7, slope=9), .16), (.93, knock(S15, 140, .07, r), .22))


def door_wood_close():
    r = rng("foley/door_wood_close")
    slam = thump(S25, 170, 78, .010, .038, .0015) + .8 * modes(S25, np.array([118, 214, 338, 512, 790, 1180]), [.16, .13, .10, .07, .05, .03], [1, .9, .7, .5, .3, .2], r, .0018)
    return seq(.74, (.0, creak(.17, r, [(0, 70), (1, 120)], W_RES, .025, .16), .14), (.0, whoosh(.18, r, 90, 240, 200, 1.0, .85), .20), (.178, slam, 1.0), (.178, tick(S08, r, 500, 5500, .007), .35),
               (.196, click(S15, r, 1550, .022, .7, 360), .50), (.235, modes(S25, [225, 360], .08, None, r, .002), .12))


def door_metal_open():
    r = rng("foley/door_metal_open")
    pl = plate(ns(.7), r, 96, .55, 34, 2.0, .0012, 700, -2.2)
    return seq(1.25, (.004, clack(S25, r, "clank"), .85), (.006, pl, .35), (.14, clack(S25, r, "heavy"), .45), (.20, creak(.80, r, [(0, 60), (.3, 190), (.5, 240), (.75, 170), (1, 70)], M_RES, .07, .10), .30),
               (.20, scrape(.85, r, 140, 800, 26, .7, slope=9), .18), (1.02, knock(S15, 150, .08, r), .20))


def door_metal_close():
    r = rng("foley/door_metal_close")
    pl = plate(ns(1.1), r, 82, .95, 48, 2.0, .0010, 600, -1.7)
    return seq(1.18, (.0, creak(.15, r, [(0, 130), (1, 210)], M_RES, .05), .10), (.155, pl, .85), (.155, thump(S25, 180, 66, .012, .045, .0015), .95), (.155, tick(S08, r, 600, 7000, .006), .45),
               (.19, clack(S25, r, "clank"), .60), (.31, clack(S25, r, "heavy"), .22))


def bars(n, r, f=215, t60=1.2):
    """Steel bar grille: several free bars slightly out of tune with each other."""
    y = np.zeros(n)
    for k in range(5):
        g = f * r.uniform(.93, 1.09)
        y += modes(n, g * np.array([1, 2.756, 5.404, 8.933, 13.34, 18.6]), t60 * np.array([1, .8, .5, .3, .18, .1]) * r.uniform(.7, 1.1), [1, .85, .6, .4, .25, .15], r, .0004)
    return y


def cell_door():
    """Sliding barred door: rumble along the rail, wheels over joints, then the big clang and the lock bolt."""
    r = rng("foley/cell_door")
    n = ns(.95)
    u = np.linspace(0, 1, n)
    roll = cnoise(n, r, [(30, -14), (80, 0), (240, -2), (700, -8), (2000, -15), (6000, -28)]) * (1 + .6 * lfo(n, r, 22, periodic=False)) * np.sin(np.pi * np.clip(u * .92, 0, 1)) ** .6
    it = [(.02, clack(S25, r, "clank"), .45), (.08, roll, .55), (.10, creak(.80, r, [(0, 90), (.4, 260), (1, 330)], [980, 1740, 2650, 3900], .05, .1), .09)]
    it += [(t, bars(ns(.5), r, 330, .25), .10) for t in (.22, .39, .53, .66, .78, .89)]
    it += [(1.02, bars(ns(1.4), r, 205, 1.25), .80), (1.02, thump(S25, 150, 58, .012, .05, .0015), .90), (1.02, tick(S08, r, 700, 9000, .006), .55), (1.055, bars(ns(.8), r, 290, .5), .22),
           (1.42, clack(S25, r, "clank"), .60), (1.42, knock(S15, 180, .08, r), .4)]
    return seq(2.35, *it)


def gate_loop():
    """Motorised rolling gate: hum, chain and wheel joints on a fixed 3 s circle."""
    r = rng("foley/gate_loop")
    n = ns(3.0)
    t = taxis(n)
    y = .40 * cnoise(n, r, [(30, -10), (70, 0), (200, -2), (600, -9), (2000, -20), (7000, -38)]) * (1 + .35 * lfo(n, r, 11))
    for f, a in ((100, .55), (200, .34), (300, .20), (50, .3), (1210, .05), (2420, .03)):
        y += a * np.sin(TAU * whole_(f, n) * t + r.uniform(0, TAU) + .25 * lfo(n, r, 7))
    for k in range(6):                                                                      # rail joints
        c = plate(ns(.45), r, 175, .30, 26, 1.8, .0010, 900, -2)
        addc(y, c, k * .5 + r.uniform(-.02, .02), 2.4 * r.uniform(.7, 1.1))
        addc(y, thump(S15, 140, 70, .01, .03), k * .5, 1.8)
    for k in range(42):                                                                     # chain
        addc(y, metal(S08, r, 2100, 7200, 6, .035), (k + r.uniform(-.15, .15)) / 14, .16 * r.uniform(.4, 1))
    sq = creak(.55, r, [(0, 240), (.5, 420), (1, 300)], [1250, 2300, 3600], .05, .05)
    addc(y, sq, .85, .32)
    addc(y, creak(.40, r, [(0, 300), (1, 390)], [1350, 2500, 3900], .05, .05), 2.2, .22)
    return finish_loop(y, -19)


def whole_(f, n):
    return max(1, round(f * n / SR)) * SR / n


def crate_open():
    r = rng("foley/crate_open")
    lid = modes(S25, np.array([142, 236, 371, 560, 880]), [.13, .10, .07, .05, .03], [1, .8, .6, .4, .2], r, .0018)
    return seq(1.02, (.004, clack(S15, r, "slide"), .60), (.005, knock(S15, 420, .04, r), .3), (.17, clack(S15, r, "slide"), .66), (.171, knock(S15, 380, .04, r), .3),
               (.30, creak(.40, r, [(0, 45), (.5, 120), (1, 80)], W_RES, .026, .18), .45), (.74, lid, 1.0), (.74, thump(S15, 150, 85, .008, .022, .0015), .6), (.745, clack(S25, r, "loose"), .16), (.80, lid * .5, .22))


def fence_cut():
    r = rng("foley/fence_cut")
    tw = modes(ns(.4), np.array([612, 1690, 3310, 5480, 8180]), [.26, .20, .14, .09, .05], [.8, 1, .7, .5, .3], r, .0002, chirp=.04)
    return seq(.52, (.0, creak(.05, r, [(0, 160), (1, 320)], [1500, 2700, 4200], .02), .14), (.052, click(S15, r, 2350, .022, .6, 620, .9), 1.0), (.053, tw, .46), (.075, jingle(ns(.4), r, 16, .20, 1900, 6500, .14), .22))


def keys():
    r = rng("foley/keys")
    n = ns(.95)
    y = np.zeros(n)
    for t, g in ((.01, .8), (.17, .55), (.30, 1.0), (.47, .6), (.60, .45)):
        add(y, jingle(ns(.5), r, 9, .07, 3100, 9800, .26), t, g)
    y += .05 * fit(cloth(.7, r), n)
    return y


def parachute_open():
    r = rng("foley/parachute_open")
    n = ns(.55)
    u = np.linspace(0, 1, n)
    f = 14 + 26 * u                                                                        # flutter speeds up
    fl = cnoise(n, r, [(60, -10), (200, 0), (900, -3), (3000, -8), (9000, -20)]) * np.maximum(0, np.sin(TAU * np.cumsum(f) / SR)) ** 2 * u ** 1.2
    wh = thump(ns(.5), 125, 44, .03, .085, .006) + .9 * bands(ns(.5), r, [60, 125, 250, 500, 1000, 2200, 5000], [-2, 0, 0, -3, -7, -12, -18], .006, [.08, .075, .06, .045, .03, .02, .012])
    af = ns(.95)
    v = np.linspace(0, 1, af)
    flap = cnoise(af, r, [(60, -8), (180, 0), (700, -5), (2500, -12), (8000, -26)]) * (.4 + np.maximum(0, np.sin(TAU * np.cumsum(17 - 9 * v) / SR))) * (1 - v) ** 1.6
    return seq(1.62, (.0, rip(.16, r, 700, 1100, 1500, 7000), .25), (.02, fl, .45), (.55, wh, 1.0), (.555, tick(S08, r, 600, 5000, .012), .45), (.62, flap, .32), (.60, creak(.25, r, [(0, 120), (1, 70)], [500, 900, 1500], .03), .12))


def one(fn, *a, crest=None, hpf=30, fout=None):
    """crest: glue mechanical sequences together (peak vs loudest 30 ms) so clacks have weight, not just a spike."""
    y = fn(*a)
    return punch(y, crest, .03, fout=fout, hpf=hpf) if crest else finish(y, hpf=hpf, fout=fout)


#             function, crest
_PLAIN = dict(mag_out=(mag_out, 12), mag_in=(mag_in, 11), slide=(slide, 13), bolt_action=(bolt_action, 13), pump=(pump, 11), belt_reload=(belt_reload, 12),
              launcher_reload=(launcher_reload, 12), dryfire=(dryfire, 15), firemode=(firemode, 15), grenade_pin=(grenade_pin, 11), throw=(throw, None), knife=(knife, 11),
              drop_item=(drop_item, 10), pickup=(pickup, 12), bandage=(bandage, 12), tourniquet=(tourniquet, 13), injection=(injection, 13), vault=(vault, 9),
              door_wood_open=(door_wood_open, None), door_wood_close=(door_wood_close, 9), door_metal_open=(door_metal_open, 11), door_metal_close=(door_metal_close, 8.5),
              cell_door=(cell_door, 9), crate_open=(crate_open, 10), fence_cut=(fence_cut, 12), keys=(keys, None), parachute_open=(parachute_open, 9), zip=(zip_, None))
SOUNDS = {k: (lambda f=f, c=c: one(f, crest=c)) for k, (f, c) in _PLAIN.items()}
SOUNDS["ads_in"] = lambda: one(ads, "in")
SOUNDS["ads_out"] = lambda: one(ads, "out")
SOUNDS["smoke_loop"], SOUNDS["gate_loop"] = smoke_loop, gate_loop
for _f, _k, _c in ((bolt, 2, 12), (shell_insert, 2, 12), (grenade_bounce, 2, 11), (rustle, 4, None), (bodyfall, 2, 7.5), (ladder, 2, 10)):
    for _v in range(1, _k + 1):
        SOUNDS["%s_%d" % (_f.__name__, _v)] = lambda f=_f, v=_v, c=_c: one(f, v, crest=c)
