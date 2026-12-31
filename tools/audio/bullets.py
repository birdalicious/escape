"""bullets/ - what a round does near the listener: ballistic crack, whiz, ricochet and hits on materials."""
import numpy as np
from dsp import *
from explosions import sum_shards


def crack(v):
    """Supersonic snap: N-wave at the ear, its ground reflection and a few ms of torn air."""
    r = rng("bullets/crack_%d" % v)
    #    N-wave ms, ground bounce s, air tail s, noise lo..hi, slap f0 f1, zip from..to, zip level, length
    T, d, tail, lo, hi, s0, s1, z0, z1, zl, dur = [
        (.20, .0031, .009, 1700, 12000, 900, 380, 0, 0, 0, .080), (.34, .0058, .012, 1300, 9000, 700, 300, 5600, 1500, .20, .095),
        (.26, .0100, .010, 2300, 13000, 1050, 450, 0, 0, 0, .100), (.46, .0044, .016, 850, 6500, 520, 210, 3600, 800, .24, .115),
        (.16, .0023, .005, 3000, 15000, 1500, 700, 0, 0, 0, .065), (.38, .0072, .024, 1200, 11000, 620, 260, 7200, 2600, .26, .120)][v - 1]
    n = ns(dur)
    y = nwave(n, T * 1e-3, .0008)
    y += (.75 if v == 3 else .45) * filt(nwave(n, T * 1.15e-3, .0008 + d), lp(5200, 1))              # ground bounce
    y += .18 * filt(nwave(n, T * 1.4e-3, .0008 + d * r.uniform(1.9, 3.2)), lp(3000, 1))
    y += .5 * tick(n, r, lo, hi, .0030, .0008)
    y += .20 * tick(n, r, lo * .6, hi * .5, tail, .0012, .0006)
    y += .45 * thump(n, s0, s1, .0016, .0032, .0002, .0008)                                         # the slap you feel
    if zl:                                                                                          # falling zip of torn air
        u = np.arange(n) / n
        z = svf_bp(white(n, r), z0 * (z1 / z0) ** (u * 1.4).clip(0, 1), 4)
        y += zl * z / np.std(z) * env_ad(n, .002, .018, delay=.002)
    return finish(drive(y, 2.0), fout=.025)


def passby(n, r, f0, t0, w, q, up=1.75, down=.55, buzz=0.0, flutter=0.0):
    """Doppler glide around t0 (width w s) with a bell-shaped level."""
    t = taxis(n)
    s = 1 / (1 + np.exp((t - t0) / w * 1.7))
    f = f0 * down * (up / down) ** s
    x = svf_bp(white(n, r), f, q)
    x = x / np.std(x)
    if buzz:
        g = sweep(f * .5) + .6 * sweep(f, 1.0) + .35 * sweep(f * 1.5, 2.0)
        x = x + buzz * g
    if flutter:
        x = x * (1 + flutter * lfo(n, r, 70, periodic=False))
    lev = 1 / (1 + ((t - t0) / (w * np.where(t < t0, 1.15, 1.9))) ** 2)
    return x * lev ** 1.15


def whiz(v):
    r = rng("bullets/whiz_%d" % v)
    f0, dur, t0, w, q, bz = [(2600, .34, .12, .024, 5, .25), (3300, .26, .08, .016, 4, .10), (2000, .44, .16, .036, 6, .45), (2900, .38, .13, .028, 9, .15)][v - 1]
    n = ns(dur)
    y = passby(n, r, f0, t0, w, q, 1.8, .5, bz, .5)
    y += .22 * passby(n, r, f0 * 2.6, t0, w * .8, 2, 1.4, .6)
    y += .5 * passby(n, r, 420, t0 + .01, w * 1.3, 1.2, 1.3, .7)                                    # push of air
    return finish(drive(y / np.abs(y).max(), 1.4), fin=.012, fout=.12)


def flyby_big(v):
    r = rng("bullets/flyby_big_%d" % v)
    f0, dur, t0, w = [(620, 1.5, .62, .13), (430, 1.8, .78, .18)][v - 1]
    n = ns(dur)
    y = passby(n, r, f0, t0, w, 1.6, 1.7, .5, .18, .7)
    y += .55 * passby(n, r, f0 * 3.4, t0, w * .8, 1.4, 1.5, .5, 0, .8)
    y += 1.1 * passby(n, r, 110, t0 + .03, w * 1.4, .9, 1.25, .75, 0, .5)
    t = taxis(n)
    y *= 1 + .25 * np.sin(TAU * (21 if v == 1 else 15) * t)                                         # slow spin wobble
    return finish(drive(y / np.abs(y).max(), 1.6), fin=.08, fout=.5)


def ricochet(v):
    r = rng("bullets/ricochet_%d" % v)
    #   f0    f1   tau  flutter0 flutter1  len  metal?  bend
    f0, f1, tf, w0, w1, dur, met, bend = [
        (3300, 950, .30, 95, 38, .95, 0, 0), (4300, 1500, .20, 120, 60, .70, 0, 0), (2400, 1250, .34, 70, 26, 1.05, 0, .28),
        (3700, 1900, .26, 140, 80, .80, 1, 0), (5000, 1100, .17, 110, 45, .65, 1, 0), (2900, 700, .42, 60, 22, 1.10, 0, .12)][v - 1]
    n = ns(dur)
    t = taxis(n)
    f = f1 + (f0 - f1) * np.exp(-t / tf)
    f *= 1 + bend * np.sin(np.pi * np.clip(t / .32, 0, 1))                                          # some climb first
    fr = w1 + (w0 - w1) * np.exp(-t / .25)                                                          # tumbling slows down
    ph = TAU * np.cumsum(fr) / SR
    tum = .5 + .5 * np.sin(ph)
    f *= 1 + .035 * np.sin(ph + .8) + .010 * lfo(n, r, 20, periodic=False)
    y = sweep(f) + .42 * sweep(2 * f, .7) + .20 * sweep(3 * f, 1.9)
    nz = svf_bp(white(n, r), f * 1.05, 7)
    y = y * .8 + .55 * nz / np.std(nz)
    y *= (.35 + .65 * tum ** 1.5) * env_ad(n, .010, dur * .26, delay=.006)
    y = drive(y, .9)
    if met:
        k = plate(n, r, 700 * r.uniform(.9, 1.2), .22, 26, 1.7, .00015, 2500)
        k = .85 * k + .6 * tick(n, r, 2500, 12000, .0015)
    else:
        k = tick(n, r, 1200, 9000, .0045) * .33 + .8 * thump(n, 620, 260, .002, .006, .0003) + .10 * tick(n, r, 2500, 9000, .035, .01, .01)
    return finish(y * .62 + k, fout=.3 * dur)


# ---------------------------------------------------------------- impacts
def grit(n, r, count, t0, spread, lo, hi, level=1.0, tau=(.003, .010)):
    """Crumbs / chips: tiny damped modes scattered in time, later ones weaker."""
    y = np.zeros(n)
    for t in r.exponential(spread, count):
        if t0 + t > n / SR - .02:
            continue
        f = np.exp(r.uniform(np.log(lo), np.log(hi)))
        d = r.uniform(*tau) * 4
        c = modes(ns(.05), [f, f * r.uniform(1.35, 1.9)], [d, d * .6], [1, .5], r, .0001)
        add(y, c, t0 + t, level * r.uniform(.15, 1) ** 1.6 * np.exp(-t / (2.5 * spread)))
    return y


def hit_dirt(v):
    r = rng("bullets/hit_dirt_%d" % v)
    n = ns(.42)
    y = 1.0 * thump(n, r.uniform(190, 250), r.uniform(72, 98), .010, .022, .0008)
    y += .85 * bands(n, r, [180, 360, 720, 1440, 2880, 5760], [-1, 0, -2, -5, -9, -15], .0007, [.026, .022, .016, .011, .008, .005], -16, .05)
    y += grit(n, r, 34, .02, .075, 900, 5200, .20)
    y += .05 * bnoise(n, r, 1600, 7000, 9) * env_ad(n, .02, .06, delay=.012)
    return finish(punch(y, 9.5, .03), fout=.14)


def hit_sand(v):
    r = rng("bullets/hit_sand_%d" % v)
    n = ns(.36)
    y = .8 * thump(n, r.uniform(150, 190), 78, .012, .018, .0022)
    y += .9 * bands(n, r, [180, 360, 720, 1440, 2880, 5760, 11000], [-3, 0, 0, -3, -7, -9, -13], .003, [.022, .022, .019, .015, .016, .022, .02])
    y += .11 * bnoise(n, r, 3500, 12000, 9) * env_ad(n, .012, .065, delay=.01) * (1 + .5 * lfo(n, r, 40, periodic=False))
    return finish(punch(y, 10, .03), fout=.14)


def hit_concrete(v):
    r = rng("bullets/hit_concrete_%d" % v)
    n = ns(.50)
    y = 1.0 * bands(n, r, [350, 700, 1400, 2800, 5600, 11200], [-7, -2, 0, 0, -2, -6], .00015, [.010, .009, .007, .0055, .004, .0028], -17, .03)
    y += .55 * modes(n, np.array([430, 780, 1260, 1900, 2750]) * r.uniform(.88, 1.14), [.05, .04, .03, .025, .02], [1, .9, .7, .5, .4], r, .0002)
    y += .30 * nwave(n, .0003, .0005)
    y += grit(n, r, 46, .015, .10, 1800, 8500, .24, (.002, .007))
    y += .035 * bnoise(n, r, 2500, 9000, 9) * env_ad(n, .02, .09, delay=.01)
    return finish(punch(y, 10, .02), fout=.16)


def hit_wood(v):
    r = rng("bullets/hit_wood_%d" % v)
    n = ns(.34)
    b = [265, 345, 215][v - 1]
    y = modes(n, b * np.array([1, 1.92, 3.02, 4.4, 6.3, 8.8]) * r.uniform(.97, 1.03, 6), [.115, .085, .060, .042, .028, .018], [1, .85, .6, .45, .3, .2], r, .0005)
    y += .50 * bands(n, r, [400, 900, 2000, 4500, 9000], [0, 0, -2, -5, -10], .0002, [.007, .006, .005, .0035, .002])
    y += .35 * thump(n, 180, 105, .008, .016, .001)
    for t in r.uniform(.006, .075, 7):                                                              # splinters
        add(y, tick(ns(.02), r, 1500, 7000, .0010) * r.uniform(.03, .14), t)
    return finish(punch(y, 10.5, .03), fout=.12)


def hit_metal(v):
    r = rng("bullets/hit_metal_%d" % v)
    n = ns([.50, .42, .62][v - 1])
    f0 = [330, 470, 235][v - 1]
    y = plate(n, r, f0 * r.uniform(.96, 1.04), [.34, .24, .46][v - 1], 44, [1.5, 1.25, 1.9][v - 1], .00016, 2600, -.6, pair=.006)
    y += .55 * tick(n, r, 1800, 12000, .0018)
    y += .35 * thump(n, 320, 160, .006, .012, .0004)
    if v == 3:                                                                                     # loose panel buzz
        y += .10 * bnoise(n, r, 700, 3600, 12) * env_ad(n, .003, .05) * (np.sin(TAU * 118 * taxis(n)) > .3)
    return finish(drive(y, 1.3), fout=.2)


def hit_armor(v):
    r = rng("bullets/hit_armor_%d" % v)
    n = ns([1.15, .95, 1.3][v - 1])
    f0 = [172, 226, 138][v - 1]
    y = plate(n, r, f0, [1.25, 1.0, 1.5][v - 1], 60, [1.35, 1.6, 1.2][v - 1], .00045, 750, -1.3, 9000, .0035, (.27 + .05 * v, .19 + .04 * v))
    y += .8 * tick(n, r, 900, 9000, .0035)
    y += .9 * thump(n, 210, 82, .010, .030, .0008)
    y += .12 * modes(n, f0 * np.array([7.3, 11.9, 16.1]), [.55, .42, .30], [1, .8, .6], r)             # the singing "...ing"
    return finish(drive(y, 1.5), fout=.4)


def hit_glass(v):
    r = rng("bullets/hit_glass_%d" % v)
    n = ns([.85, .70][v - 1])
    y = .9 * tick(n, r, 2600, 14000, .0045)
    y += .5 * plate(n, r, [980, 1350][v - 1], .10, 30, 1.4, .0001, 6000, -.3, 15000)
    y += .35 * thump(n, 420, 240, .004, .010, .0004)
    y += .75 * sum_shards(n, r, 95 if v == 1 else 60, 2300, 12500, .16)
    y += .12 * tick(n, r, 3500, 14000, .06, .008, .006) * (1 + lfo(n, r, 60, periodic=False))
    return finish(drive(y, 1.2), fout=.25)


def hit_blob(v):
    """Rubbery comedy: dull thud, a squelch that opens and closes, a bubble or two."""
    r = rng("bullets/hit_blob_%d" % v)
    n = ns([.34, .30, .40, .36][v - 1])
    y = 1.0 * thump(n, [210, 260, 170, 230][v - 1], [82, 105, 68, 92][v - 1], .014, .030, .0018)
    a, b, d = [(420, 1250, .11), (1500, 480, .10), (300, 950, .15), (700, 1500, .07)][v - 1]
    y += .62 * squish(n, r, a, b, d, 2.6, .006, .45, .30)
    y += .42 * squish(n, r, b * .9, a * .8, d * .9, 2.2, .006 + d * .8, .40, .35)
    y += .40 * bubble(n, r, [310, 520, 240, 400][v - 1], .032, .9, .03 + .5 * d, .004)
    if v in (2, 3):
        y += .30 * bubble(n, r, 610, .022, 1.1, .11 + .3 * d, .003)
    y += .22 * bands(n, r, [250, 600, 1400, 3200], [0, -2, -6, -13], .001, [.012, .010, .007, .004])
    return finish(filt(drive(y, 1.4, .1), lp(3000, 2)), fout=.10)


def hit_water(v):
    r = rng("bullets/hit_water_%d" % v)
    n = ns([.60, .72][v - 1])
    y = .75 * bands(n, r, [300, 700, 1500, 3300, 7000], [-4, 0, 0, -3, -7], .0005, [.018, .015, .012, .010, .008], -14, .06)
    y += .55 * thump(n, 240, 110, .008, .016, .001)
    y += .85 * bubble(n, r, [330, 240][v - 1], .040, .8, .045, .008)                                  # cavity closes: ploop
    y += .45 * bubble(n, r, [560, 420][v - 1], .026, 1.0, .10, .005)
    for t in events(r, 26 + 10 * v, n / SR * .85, lambda u: np.exp(-((u - .25) / .22) ** 2)):         # droplets
        add(y, bubble(ns(.05), r, np.exp(r.uniform(np.log(900), np.log(4200))), r.uniform(.004, .010), .5), t, r.uniform(.05, .28))
    y += .07 * bnoise(n, r, 1800, 9000, 9) * env_ad(n, .03, .09, delay=.01)
    return finish(drive(y, 1.2), fout=.2)


SOUNDS = {}
for _f, _k in ((crack, 6), (whiz, 4), (flyby_big, 2), (ricochet, 6), (hit_dirt, 3), (hit_concrete, 3), (hit_wood, 3), (hit_metal, 3),
               (hit_armor, 3), (hit_glass, 2), (hit_blob, 4), (hit_water, 2), (hit_sand, 2)):
    for _v in range(1, _k + 1):
        SOUNDS["%s_%d" % (_f.__name__, _v)] = lambda f=_f, v=_v: f(v)
