"""weapons/ - every firearm as layered physics: Friedlander muzzle blast + ballistic N-wave + multi-band gas noise
(highs die first) + chest thump + action clatter, saturated to a chosen punch. mid = ~250 m, far = > 800 m."""
import numpy as np
from dsp import *
from analysis import centroid

GUNS = {
    # tau  blast positive phase (ms)      crack  level of the N-wave (nw ms)      gas/fpk/lo/hi  noise level, spectral peak, skirts dB/oct
    # S    decay scale                    th     thump (f0, f1, sweep s, tau s, level)       cen    spectral centroid the close layer is tuned to
    # res  body resonances (Hz, dB, q)    mech   (time s, kind, level)                       crest  peak vs loudest 60 ms (dB): lower = denser
    "pistol": dict(tau=.30, nw=.16, crack=.30, gas=.40, fpk=1500, lo=5, hi=3.0, S=.60, th=(270, 140, .018, .024, .50), cen=2450, len=.34, crest=9.5,
                   res=[(1150, 4, 1.4), (3300, 3, 1.6)], mech=[(.014, "slide", .10), (.046, "slide", .15)]),
    "smg": dict(tau=.34, nw=.16, crack=.22, gas=.36, fpk=1250, lo=5, hi=3.4, S=.64, th=(240, 125, .020, .028, .55), cen=2100, len=.36, crest=9.5,
                res=[(880, 4, 1.4), (2500, 2.5, 1.5)], mech=[(.019, "bolt", .13), (.056, "bolt", .20)]),
    "rifle_545": dict(tau=.38, nw=.19, crack=.70, gas=.46, fpk=1500, lo=4, hi=3.0, S=.78, th=(215, 108, .022, .034, .60), cen=1950, len=.42, crest=9.0,
                      res=[(1450, 3, 1.3), (3700, 6, 5)], mech=[(.027, "bolt", .10), (.074, "bolt", .15)]),
    "rifle_556": dict(tau=.42, nw=.20, crack=.65, gas=.46, fpk=1250, lo=3.6, hi=3.2, S=.84, th=(200, 100, .024, .038, .68), cen=1750, len=.44, crest=9.0,
                      res=[(1000, 3, 1.2), (2350, 3.5, 2)], mech=[(.023, "buffer", .11), (.064, "bolt", .13)]),
    "rifle_762s": dict(tau=.55, nw=.24, crack=.45, gas=.46, fpk=850, lo=3.2, hi=3.4, S=.92, th=(175, 88, .028, .046, .78), cen=1400, len=.48, crest=8.8,
                       res=[(520, 4.5, 1.4), (1350, 2.5, 1.6)], mech=[(.031, "loose", .15), (.086, "loose", .20)]),
    "rifle_762": dict(tau=.68, nw=.26, crack=.60, gas=.50, fpk=750, lo=2.8, hi=3.4, S=1.08, th=(158, 78, .032, .056, .85), cen=1180, len=.54, crest=8.6,
                      res=[(400, 3, 1.2), (1750, 3.5, 1.8)], mech=[(.030, "bolt", .11), (.082, "heavy", .12)]),
    "sniper_338": dict(tau=.90, nw=.32, crack=.75, gas=.52, fpk=560, lo=2.4, hi=3.5, S=1.36, th=(142, 66, .038, .072, .95), cen=960, len=.62, crest=8.6,
                       res=[(290, 3, 1.1), (1500, 3, 1.6)], mech=[]),
    "shotgun": dict(tau=1.0, nw=.30, crack=.08, gas=.55, fpk=420, lo=2.4, hi=3.9, S=1.10, th=(135, 62, .036, .066, 1.0), cen=790, len=.56, crest=8.2,
                    res=[(240, 3.5, 1.2), (720, 3.5, 1.5)], mech=[]),
    "hmg_50": dict(tau=1.35, nw=.42, crack=.60, gas=.54, fpk=390, lo=2.0, hi=3.7, S=1.42, th=(120, 54, .040, .078, 1.05), cen=690, len=.62, crest=8.2,
                   res=[(180, 3, 1.1), (900, 3.5, 1.8)], mech=[(.042, "heavy", .14), (.104, "heavy", .16)]),
    "autocannon_23": dict(tau=1.8, nw=.55, crack=.62, gas=.56, fpk=330, lo=1.7, hi=3.8, S=1.55, th=(112, 50, .040, .082, 1.1), cen=590, len=.64, crest=8.0,
                          res=[(330, 4, 2.2), (1100, 3, 2)], mech=[(.034, "heavy", .12), (.066, "heavy", .10)], ring=(410, .16)),
    "autocannon_30": dict(tau=2.4, nw=.65, crack=.55, gas=.58, fpk=260, lo=1.5, hi=3.8, S=1.75, th=(98, 45, .046, .098, 1.2), cen=480, len=.70, crest=7.8,
                          res=[(150, 3, 1.2), (640, 3.5, 2)], mech=[(.044, "clank", .13), (.108, "clank", .11)], ring=(290, .18)),
    "cannon_120": dict(tau=5.5, nw=1.1, crack=.45, gas=.62, fpk=140, lo=.8, hi=3.7, S=2.45, th=(80, 36, .075, .150, 1.5), cen=300, len=.70, crest=6.8,
                       res=[(95, 3, 1), (420, 2.5, 1.4)], mech=[], ring=(170, .16)),
    "howitzer_155": dict(tau=8.0, nw=1.2, crack=.22, gas=.62, fpk=95, lo=.4, hi=3.6, S=2.9, th=(66, 30, .095, .180, 1.7), cen=215, len=.70, crest=6.3,
                         res=[(70, 3, 1), (260, 2.5, 1.3)], mech=[], ring=(120, .10)),
}
FC = np.array([45, 90, 180, 360, 720, 1440, 2880, 5760, 11500.0])


def clack(n, r, kind, ring=1.0):
    """Moving gun parts: bright damped steel modes + dull housing knock + contact tick. Peak 1. ring scales the decay."""
    lo, hi, t60, body, knock, hit = {
        "slide": (2600, 9500, .030, 520, .35, .00018), "bolt": (1900, 8200, .036, 340, .55, .00022),
        "buffer": (900, 4200, .030, 210, .90, .0006), "loose": (1500, 7500, .050, 300, .70, .00025),
        "heavy": (700, 5200, .070, 170, .85, .0005), "clank": (420, 4600, .120, 120, .80, .0007)}[kind]
    y = metal(n, r, lo * r.uniform(.92, 1.08), hi, 13, t60 * ring, .55, hit, -1.2, pair=.012 if kind in ("clank", "loose") else 0)
    y /= np.abs(y).max() + 1e-9
    y += knock * modes(n, body * np.array([1, 1.63, 2.41]) * r.uniform(.94, 1.06), np.array([.06, .04, .03]) * ring, [1, .6, .4], r, .0016)
    y += .45 * tick(n, r, 3000, 13000, .0011)
    if kind == "loose":                                            # AK rattle: a second lighter contact
        add(y, metal(n, r, 2100, 8800, 9, .03, .5, .0002) * .12, r.uniform(.006, .011))
    if kind == "buffer":                                           # recoil spring twang
        y += .10 * modes(n, np.array([1480, 1730, 2060, 2590]) * r.uniform(.97, 1.03), .11, [1, .7, .6, .3], r)
    return y / np.abs(y).max()


def tilt(x, s, pivot=500.0):
    """Tilt the spectrum by s dB/oct around the pivot (minimum phase)."""
    return eq(x, [(f, s * np.clip(np.log2(f / pivot), -3.0, 4.6)) for f in (20, 40, 62, pivot, 12000, 20000)])


def aim(x, cen, crest, win=.06, lim=5.0, **kw):
    """Saturate to a chosen crest while tilting the spectrum so that the centroid lands on `cen`:
    this keeps the calibre ladder in order whatever the random layers do."""
    lo, hi = -lim, lim
    for _ in range(8):
        m = .5 * (lo + hi)
        y = punch(tilt(x, m), crest, win, **kw)
        lo, hi = (m, hi) if centroid(y) < cen else (lo, m)
    return y


def gas_noise(n, r, p, S, attack=.0003, slow=1.0):
    o = np.log2(FC / p["fpk"])
    g = np.where(o > 0, -p["hi"] * o, p["lo"] * o)
    fast = .0165 * S * (FC / 700.0) ** -.42
    return bands(n, r, FC, g, attack, fast, tail_db=-13.0 + 2.0 * np.log2(slow), tail_tau=fast * 2.7 * slow)


def close(cls, v):
    p = GUNS[cls]
    r = rng("weapons/%s_close_%d" % (cls, v))
    n = ns(p["len"])
    j = lambda s: 1 + s * r.uniform(-1, 1)
    tau = p["tau"] * 1e-3 * j(.12)
    y = blast(n, tau, .001)
    for k in range(2):                                             # muzzle-flash re-ignition / brake side jets
        y += r.uniform(.22, .48) * blast(n, tau * r.uniform(.55, .95), .001 + tau * (k + 1) * r.uniform(1.1, 2.6))
    y += p["crack"] * nwave(n, p["nw"] * 1e-3 * j(.15), .001 + r.uniform(.00015, .0009))
    gn = gas_noise(n, r, p, p["S"] * j(.10))
    y += p["gas"] * j(.10) * gn / (np.std(gn[:ns(.006)]) + 1e-9) * .62
    f0, f1, ts, td, tl = p["th"]
    y += tl * .62 * thump(n, f0 * j(.09), f1 * j(.07), ts, td * j(.12), .0012, .001, phase=r.uniform(-.2, .5))
    for f, g, q in p["res"]:
        y = filt(y, peak(f * j(.09), g + r.uniform(-1.2, 1.2), q))
    if "ring" in p:                                                # barrel ringing like a bell under the boom
        fr, lv = p["ring"]
        y += lv * metal(n, r, fr * j(.05), fr * 9, 9, .42, .5, .0006, -2.5, pair=.006)
    y = aim(y, p["cen"] * j(.05), p["crest"], fout=.4 * p["len"])
    for t, kind, lv in p["mech"]:
        add(y, clack(ns(.25), r, kind), t * j(.07), lv * j(.2))
    return finish(y, fout=.45 * p["len"])


def size_of(p):
    """0 = 9 mm ... 1 = 155 mm, from the blast duration."""
    return .5 if p is None else float(np.clip(np.log(p["tau"] / .3) / np.log(8 / .3), 0, 1))


def distant_source(r, p, stretch, n):
    """What leaves the gun towards a far listener: (blast stretched by propagation + dull gas noise, thump)."""
    j = lambda s: 1 + s * r.uniform(-1, 1)
    tau = p["tau"] * 1e-3 * stretch * j(.1)
    y = blast(n, tau, .002, rise=.0003 * stretch)
    for _ in range(3):                                             # turbulence breaks the front into a few arrivals
        y += r.uniform(.2, .5) * blast(n, tau * r.uniform(.7, 1.1), .002 + tau * r.uniform(1.0, 4.5), rise=.0003 * stretch)
    gn = gas_noise(n, r, p, p["S"] * 1.15, .0010 * stretch)
    y += p["gas"] * gn / (np.std(gn[:ns(.012)]) + 1e-9) * .45
    f0, f1, ts, td, tl = p["th"]
    return y, .55 * tl * thump(n, f0 * .92 * j(.08), f1 * j(.07), ts, td, .003 * stretch, .002)


def outdoor_ir(n, r, t60, gap=.012):
    """Diffuse outdoor response (grass, trees, walls): a few audible reflections, then a dense tail; highs fade first."""
    fc = np.array([80, 160, 320, 640, 1280, 2560, 5120.0])
    y = bands(n, r, fc, -3.0 * np.maximum(np.log2(fc / 400), 0), .025, t60 / 6.9 * (fc / 200.0) ** -.30, delay=gap)
    y /= np.std(y[ns(gap):ns(gap) + ns(.1)])
    t = taxis(n)
    m = r.integers(5, 9)
    for u in r.uniform(gap, .32, m):
        y[int(u * SR)] += r.uniform(12, 30) * r.choice([1, 1, -1]) * np.exp(-6.9 * u / t60)
    return y * (t > gap)


MID_EQ = [(500, 0), (1500, -3), (3000, -7), (8000, -16)]


def mid(cls, v, dur=None, tail=.30, t60=None, src=None, name=None, cen=None):
    p = GUNS.get(cls)
    r = rng(name or "weapons/%s_mid_%d" % (cls, v))
    big = size_of(p)
    dur = dur or lerp(.85, 1.18, big)
    n = ns(dur)
    y, th = distant_source(r, p, 1.6, n) if src is None else (fit(src, n), 0.0)
    y = air_filter(y, 250, MID_EQ)
    th = air_filter(th, 250, MID_EQ) if src is None else 0.0
    d = r.uniform(.0016, .0042)                                    # ground reflection: soft comb
    y = y + .4 * np.concatenate([np.zeros(ns(d)), filt(y, lp(1100, 1))])[:n]
    k = 1 / np.abs(y).max()
    y, th = y * k, th * k
    w = conv(filt(y, hp(lerp(190, 48, big), 2)), outdoor_ir(n, r, t60 or lerp(.9, 1.3, big)))[:n]
    y = y + th + tail * w / (np.abs(w).max() + 1e-9)
    cen = cen or p["cen"] * lerp(.40, .52, big)
    return aim(y, cen * r.uniform(.95, 1.05), 9.8 - 2.0 * big, .09, fout=.42 * dur)


def rolling(src, n, r, t60, start, f0, f1, lumps=3.2, depth=4.5, rate=110):
    """Terrain roll: a few hundred late copies of the blast (hills, tree lines) whose level swells and sags;
    later arrivals travelled further and are duller (low-pass sweeping f0 -> f1)."""
    t = taxis(n)
    dur = n / SR
    ir = np.zeros(n)
    tt = r.uniform(start, dur, int(rate * dur))
    lump = undb(depth * lfo(n, r, lumps, periodic=False))
    e = np.exp(-6.9 * t / t60) * np.clip((t - start) / .12, 0, 1) * lump
    for u in tt:
        i = int(u * SR)
        if i < n:
            ir[i] += .5 * r.gamma(2.0) * r.choice([1, 1, -1]) * e[i]
    y = conv(src, ir)[:n]
    return lp_sweep(y, f1 + (f0 - f1) * np.exp(-3.0 * t / dur), 2)


FAR_EQ = [(220, 0), (450, -3), (900, -14), (1800, -40), (3500, -65)]


def far(cls, v, dur=None, src=None, name=None, t60=None, roll=None, dist=1200, cen=None, big=None):
    p = GUNS.get(cls)
    r = rng(name or "weapons/%s_far_%d" % (cls, v))
    big = size_of(p) if big is None else big
    dur = dur or lerp(1.62, 2.95, big) * r.uniform(.96, 1.0)
    n = ns(dur)
    if src is None:
        s, th = distant_source(r, p, 2.6, ns(.9))
        s = s + .7 * th
    else:
        s = src
    k = lerp(.007, .022, big)                                      # multipath smears the onset
    ir = np.zeros(ns(12 * k))
    ir[0] = .8
    for u in r.gamma(1.7, k, 12):
        if u < 12 * k - .001:
            ir[int(u * SR)] += r.uniform(.15, .6)
    y = fit(conv(s, ir), n)
    y /= np.abs(y).max()
    ro = rolling(filt(y[:ns(.35)], hp(lerp(120, 34, big), 1)), n, r, t60 or lerp(2.0, 3.6, big), lerp(.05, .10, big),
                 lerp(900, 520, big), lerp(260, 130, big), lerp(4.5, 2.6, big))
    roll = roll or lerp(.24, .46, big)                             # small arms keep their rhythm readable, big guns roll
    y = air_filter(y + roll * ro / (np.abs(ro).max() + 1e-9), dist, FAR_EQ)
    y = fades(filt(y, hp(lerp(125, 26, big ** .7), 2), lp(820, 4)), .004, 0)
    cen = cen or lerp(300, 86, big ** .8)
    return aim(y, cen * r.uniform(.95, 1.05), 10.5 - 2.0 * big, .15, lim=6, fin=.004, fout=.38 * dur, hpf=24)


# ---------------------------------------------------------------- tubes: mortar, grenade launcher
def mortar_close(r, n):
    y = .55 * blast(n, .0028, .001, rise=.0002)
    u = taxis(n)
    # closed-open steel tube (1.2 m): odd quarter-wave modes, pitch settles as the hot gas cools
    glide = 1 + .22 * np.exp(-u / .035)
    f0 = 78 * r.uniform(.95, 1.06)
    for k, (a, d) in enumerate([(1.25, .095), (.95, .070), (.55, .045), (.30, .030)]):
        y += .75 * a * sweep(f0 * (2 * k + 1) * glide, r.uniform(0, .6)) * env_ad(n, .0022, d, delay=.001)
    y += .35 * bands(n, r, FC, [-14, -4, 0, 0, -4, -10, -17, -24, -32], .002, [.05, .05, .05, .045, .035, .02, .012, .008, .005])
    y = drive(y, 1.1, .1)
    y += .15 * metal(n, r, 760 * r.uniform(.95, 1.05), 5200, 12, .34, .55, .0004, -3.0, pair=.004)   # tube rings
    return y


def ugl_close(r, n):
    u = taxis(n)
    y = .38 * blast(n, .0013, .001, rise=.00015)
    f = 262 * r.uniform(.94, 1.07) * (1 + .60 * np.exp(-u / .016))                                      # "bloop"
    y += 1.0 * sweep(f, .3) * env_ad(n, .0025, .046, delay=.001)
    y += .30 * sweep(f * 3.02, .9) * env_ad(n, .002, .020, delay=.001)
    y += .55 * thump(n, 150, 92, .03, .045, .003, .001)
    y += .26 * bands(n, r, FC, [-22, -9, -3, 0, -1, -5, -11, -18, -26], .0012, [.03, .03, .03, .028, .022, .015, .01, .006, .004])
    y = drive(y, 1.0, .12)
    add(y, clack(ns(.2), r, "slide"), .075 * r.uniform(.9, 1.1), .045)
    return y


# ---------------------------------------------------------------- rockets
def motor_noise(n, r, lo, hi, crackle=.5, periodic=True, rate=900):
    """Rocket exhaust: broadband jet mixing noise with skewed 'crackle' spikes."""
    x = bnoise(n, r, lo, hi, 9)
    k = np.zeros(n)
    m = r.poisson(rate * n / SR)
    k[r.integers(0, n, m)] = r.gamma(1.2, 1.0, m)
    c = cshape(k - k.mean(), bandpts(lo * 1.5, hi * 1.6, 9))
    x = x + crackle * c / (np.std(c) + 1e-9)
    x *= 1 + .22 * lfo(n, r, 14) + .12 * lfo(n, r, 3)
    return x / np.std(x)


def rocket_close(r, n):
    y = blast(n, .0017, .001) + .5 * blast(n, .0013, .004)
    y += .9 * thump(n, 125, 58, .04, .06, .0015, .001)
    y += .62 * bands(n, r, FC, [-10, -5, -2, 0, 0, -3, -7, -12, -20], .0004, [.05, .05, .05, .045, .036, .026, .017, .010, .006])
    y = drive(y, 1.5, .08)
    m = motor_noise(n, r, 420, 3800, .7)
    u = taxis(n)
    w = lp_sweep(m, 1100 + 7500 * np.exp(-np.maximum(u - .07, 0) / .16))                                # it leaves: gets duller
    e = env_pts(n, [(0, 0), (.035, .05), (.085, .75), (.16, .85), (.36, .38), (.7, .10)], .01)
    y += .55 * e * w
    y += .16 * e * sweep(1500 * (1 + .5 * np.exp(-u / .1)) * (1 - .55 * u)) * (1 + .5 * lfo(n, r, 40))
    return y


def missile_close(r, n):
    u = taxis(n)
    y = .75 * blast(n, .0022, .001, rise=.0002) + .85 * thump(n, 150, 70, .03, .045, .002, .001)       # ejection charge
    y += .33 * bands(n, r, FC, [-14, -4, 0, 0, -3, -8, -13, -18, -26], .001, [.04, .04, .04, .035, .03, .02, .014, .01, .006])
    y += .35 * sweep(205 * r.uniform(.95, 1.05) * (1 + .3 * np.exp(-u / .03))) * env_ad(n, .003, .04, delay=.001)
    ti = .155 * r.uniform(.92, 1.08)                                                                    # sustainer lights up
    m = motor_noise(n, r, 160, 2600, 1.0)
    e = np.where(u < ti, 0, (1 - np.exp(-(u - ti) / .012)) * (1 + 1.1 * np.exp(-(u - ti) / .05))) * np.exp(-np.maximum(u - ti - .16, 0) / .16)
    y += .42 * e * m
    y += .7 * thump(n, 92, 52, .05, .10, .008, ti)
    return drive(y, 1.15, .06)


# builder, length, centroids of the close / mid / far layers, crest
SPECIAL = {"mortar_82": (mortar_close, .52, (400, 260, 170), 8.0), "ugl_40": (ugl_close, .36, (560, 390, 270), 8.6),
           "rocket_launch": (rocket_close, .70, (900, 480, 190), 7.4), "missile_launch": (missile_close, .70, (760, 420, 175), 7.4)}


def special_close(cls, v):
    fn, dur, cen, cr = SPECIAL[cls]
    r = rng("weapons/%s_close_%d" % (cls, v))
    n = ns(dur * r.uniform(.96, 1.0))
    up = (50, 53, 47)[v - 1]                                        # no two rounds sit in the tube alike: pitch, colour, timing
    y = fit(signal.resample_poly(fn(r, ns(dur * 1.1)), 50, up), n)
    y = filt(y, peak((420, 900, 1700)[v - 1], 3.5, .9), peak((1700, 420, 900)[v - 1], -3.0, .9))
    return aim(y, cen[0] * (1.0, 1.09, .92)[v - 1], cr, lim=4, fout=.42 * dur)


def special_mid(cls, v):
    fn, _, cen, _ = SPECIAL[cls]
    name = "weapons/%s_mid_%d" % (cls, v)
    r = rng(name, 1)
    if "launch" in cls:
        n = ns(1.2)
        s = fn(r, n)
        u = taxis(n)
        t0 = .06 if cls == "rocket_launch" else .16
        m = lp_sweep(motor_noise(n, r, 150, 1700, .5), 300 + 2300 * np.exp(-np.maximum(u - t0, 0) / .4))
        s = s + .5 * m * env_pts(n, [(0, 0), (t0, 0), (t0 + .08, 1), (.45, .7), (1.2, .06)], .02)
    else:
        s = fn(r, ns(.6))
    return mid(cls, v, dur=1.2 if "launch" in cls else .95, src=s, name=name, tail=.24, t60=.9, cen=cen[1])


def special_far(cls, v):
    fn, _, cen, _ = SPECIAL[cls]
    name = "weapons/%s_far_%d" % (cls, v)
    r = rng(name, 1)
    s = fn(r, ns(.6))
    if "launch" in cls:
        n = ns(2.8)
        m = motor_noise(n, r, 70, 650, .3) * env_pts(n, [(0, 0), (.1, .5), (.35, 1), (1.0, .55), (2.8, 0)], .05)
        y = far(cls, v, 2.8, s, name, 2.2, .35, cen=cen[2], big=.6) + (.16 if cls == "rocket_launch" else .24) * air_filter(m, 1200, FAR_EQ)
        return finish(y, fin=.004, fout=1.2, hpf=24)
    return far(cls, v, 1.7 if cls == "ugl_40" else 2.1, s, name, 2.2, .38, cen=cen[2], big=.25 if cls == "ugl_40" else .5)


# ---------------------------------------------------------------- the rest
def suppressed(v):
    r = rng("weapons/suppressed_close_%d" % v)
    n = ns(.36)
    y = .5 * blast(n, .0011, .001, rise=.0006)                                                          # baffles eat the shock front
    y += .55 * bands(n, r, FC, [-40, -22, -12, -5, 0, 0, -3, -8, -15], .0016, [.03, .03, .03, .024, .019, .015, .011, .008, .005],
                     tail_db=-16, tail_tau=.045)
    y += .75 * thump(n, 185 * r.uniform(.9, 1.1), 105, .015, .020, .002, .001)
    y += .18 * sweep(np.full(n, 640 * r.uniform(.9, 1.1))) * env_ad(n, .001, .012, delay=.001)          # can resonance
    y = drive(y, .9, .05)
    y /= np.abs(y).max()
    add(y, clack(ns(.2), r, "buffer"), .022 * r.uniform(.9, 1.1), .28)
    add(y, clack(ns(.2), r, "bolt"), .061 * r.uniform(.93, 1.07), .36)
    return finish(y, fout=.15)


def gatling(name, rate, seconds, shot, whir, lufs, jitter=.035, body=()):
    """Rotary gun: whole number of shots on the loop circle, each with its own small timing / level error."""
    r = rng(name)
    k = int(round(rate * seconds))
    n = int(round(k * SR / rate))
    y = np.zeros(n)
    pool = [shot(r) for _ in range(6)]                              # one per barrel: the pattern repeats every turn
    for i in range(k):
        addc(y, pool[i % 6], (i + jitter * r.standard_normal()) / rate, 1 + .10 * r.standard_normal())
    y /= np.std(y)
    y = cdrive(y, 1.05, .06)
    if body:
        y = cfilt(y, *body)
    y = y / np.std(y) + whir(r, n)
    return finish_loop(y, lufs)


def minigun_shot(r):
    n = ns(.085)
    y = blast(n, .00055, .0006) + .55 * nwave(n, .00026, .0010) + .6 * thump(n, 190, 100, .010, .012, .001, .0006)
    y += .6 * bands(n, r, FC, [-20, -9, -5, -1, 0, -2, -5, -9, -16], .0003, [.012, .012, .012, .011, .009, .007, .005, .0035, .002])
    return y


def whole(freq, n):
    """Nearest frequency with a whole number of periods in n samples."""
    return max(1, round(freq * n / SR)) * SR / n


def minigun_whir(r, n):
    t = taxis(n)
    y = np.zeros(n)
    for f, a in ((415, .5), (830, .35), (1245, .30), (2490, .16), (3735, .08)):
        y += a * np.sin(TAU * whole(f, n) * t + r.uniform(0, TAU) + .5 * lfo(n, r, 6))
    return .11 * y + .05 * bnoise(n, r, 1800, 7000, 9)


def gau_shot(r):
    n = ns(.16)
    y = blast(n, .0021, .0006) + .45 * nwave(n, .0007, .0014) + 1.1 * thump(n, 120, 56, .018, .022, .0012, .0006)
    y += .62 * bands(n, r, FC, [-5, -2, 0, 0, -3, -6, -10, -15, -22], .0004, [.028, .026, .024, .020, .015, .011, .008, .005, .003])
    return y


def gau_whir(r, n):
    t = taxis(n)
    y = np.zeros(n)
    for f, a in ((260, .5), (520, .35), (1040, .2), (1560, .1)):
        y += a * np.sin(TAU * whole(f, n) * t + r.uniform(0, TAU) + .6 * lfo(n, r, 5))
    return .06 * y


def minigun_loop():
    return gatling("weapons/minigun_loop", 50, 2.0, minigun_shot, minigun_whir, -14, .03, (peak(900, 2.5, 1.2), peak(2600, 2, 1.5)))


def gau_loop():
    return gatling("weapons/gau_loop", 65, 2.0, gau_shot, gau_whir, -13, .03, (peak(130, 3, 1.2), peak(520, 3, 1.5), highshelf(3000, -3)))


def gau_far():
    """The delayed BRRRRT of a one-second burst rolling in from the valley."""
    r = rng("weapons/gau_far")
    n = ns(3.4)
    y = np.zeros(n)
    k = 72
    for i in range(k):
        add(y, gau_shot(r), .03 + (i + .05 * r.standard_normal()) / 65, (1 + .12 * r.standard_normal()) * min(1, (i + 3) / 9))
    y = drive(y / np.std(y[:ns(1)]), .8)
    y = air_filter(y, 1300, [(180, 0), (450, -2), (900, -9), (1800, -27), (3500, -50)])
    ir = np.zeros(ns(.05))
    ir[0] = 1
    ir[(r.gamma(1.5, .010, 10) * SR).astype(int) % len(ir)] += r.uniform(.15, .5, 10)
    y = conv(y, ir)[:n]
    y /= np.abs(y).max()
    ro = rolling(y[:ns(1.25)], n, r, 3.4, .30, 700, 170, 3.0)
    y = y + .40 * air_filter(ro, 600, FAR_EQ) / np.abs(ro).max()
    y *= 1 + .2 * lfo(n, r, 4, periodic=False)
    return finish(punch(y, 8.5, win=.3, fout=1.2, hpf=24), fin=.01, fout=1.3, hpf=24)


def rocket_motor_loop():
    r = rng("weapons/rocket_motor_loop")
    n = ns(2.2)
    y = motor_noise(n, r, 380, 5200, .9)
    y = cfilt(y, peak(1350, 4, 1.6), peak(3600, 3, 1.4))
    t = taxis(n)
    y += .28 * np.sin(TAU * whole(1480, n) * t + 2.2 * lfo(n, r, 9)) * (1 + .4 * lfo(n, r, 12))         # nozzle whistle
    y += .5 * bnoise(n, r, 90, 260, 12)
    return finish_loop(y, -16)


def missile_motor_loop():
    r = rng("weapons/missile_motor_loop")
    n = ns(2.6)
    y = motor_noise(n, r, 110, 2300, 1.5, rate=500)
    y = cdrive(y, .55, .15)
    y = cfilt(y / np.std(y), peak(170, 4, 1), peak(900, 2.5, 1.2))
    return finish_loop(y, -15)


def shell_incoming(v):
    """2.5 s: whistle / roar that swells and drops in pitch, cut off where the explosion takes over."""
    r = rng("weapons/shell_incoming_%d" % v)
    n = ns(2.5)
    u = taxis(n) / 2.5
    t = taxis(n)
    lev = .035 + .965 * u ** 3.2
    if v == 1:                                                      # mortar bomb: pure falling whistle
        f = 2350 * (560 / 2350) ** (u ** 1.35)
        vib = 1 + .006 * np.sin(TAU * 11 * t) + .008 * lfo(n, r, 16, periodic=False)
        w = sweep(f * vib) + .22 * sweep(2 * f * vib, 1) + .10 * sweep(3.01 * f * vib, 2)
        nz = svf_bp(white(n, r), f * 1.02, 5.0)
        y = w * (1 + .25 * lfo(n, r, 13, periodic=False)) + 1.6 * nz / np.std(nz) * .45
        rum = lp_sweep(white(n, r), 250 + 500 * u, 2)
        y = y + .9 * u ** 2 * rum / np.std(rum)
    else:                                                           # 155 mm: tearing roar with a hollow howl inside
        f = 980 * (300 / 980) ** (u ** 1.2)
        nz = svf_bp(white(n, r), f * 1.6, 1.1)
        fl = 1 + .55 * lfo(n, r, 26, periodic=False)
        y = 1.0 * nz / np.std(nz) * fl
        y += .55 * (sweep(f * (1 + .012 * lfo(n, r, 14, periodic=False))) + .4 * sweep(f * 2.01, 1.0) + .25 * sweep(f * 2.97, 2.0)) * (1 + .4 * np.sin(TAU * 17 * t))
        rum = filt(white(n, r), lp(220, 2))
        y += 1.1 * u ** 1.5 * rum / np.std(rum)
    y = drive(y * lev, 1.1)
    return finish(y, fin=.12, fout=.045)


SOUNDS = {}
for _c in GUNS:
    for _v in (1, 2, 3):
        SOUNDS["%s_close_%d" % (_c, _v)] = lambda c=_c, v=_v: close(c, v)
    for _v in (1, 2):
        SOUNDS["%s_mid_%d" % (_c, _v)] = lambda c=_c, v=_v: mid(c, v)
        SOUNDS["%s_far_%d" % (_c, _v)] = lambda c=_c, v=_v: far(c, v)
for _c in SPECIAL:
    for _v in (1, 2, 3):
        SOUNDS["%s_close_%d" % (_c, _v)] = lambda c=_c, v=_v: special_close(c, v)
    for _v in (1, 2):
        SOUNDS["%s_mid_%d" % (_c, _v)] = lambda c=_c, v=_v: special_mid(c, v)
        SOUNDS["%s_far_%d" % (_c, _v)] = lambda c=_c, v=_v: special_far(c, v)
for _v in (1, 2, 3):
    SOUNDS["suppressed_close_%d" % _v] = lambda v=_v: suppressed(v)
SOUNDS.update(minigun_loop=minigun_loop, gau_loop=gau_loop, gau_far=gau_far, rocket_motor_loop=rocket_motor_loop,
              missile_motor_loop=missile_motor_loop, shell_incoming_1=lambda: shell_incoming(1), shell_incoming_2=lambda: shell_incoming(2))
