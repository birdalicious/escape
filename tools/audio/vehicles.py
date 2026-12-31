"""vehicles/ - engines, running gear, crashes, helicopters and aircraft.

Reference operating points of the loops (for pitch / volume blending in the game):
  car 850 / 3900 rpm      truck V8 diesel 650 / 2000   apc straight-six turbo diesel 700 / 2300   tank V12 diesel 650 / 1900
  quad single 1350 / 6300 rpm   prop 750 / 2450 rpm    tracks 18 links/s (about 10 km/h at pitch 1)   tyres about 60 km/h (road), 35 km/h (dirt)
  rotor_light 5.0 rev/s x 5 blades = 25 slaps/s        rotor_heavy 4.3 rev/s x 4 blades = 17.2 slaps/s, one accented slap per revolution
"""
import numpy as np
from dsp import *
from engines import *
from explosions import sum_shards
from foley import clack, click, creak, scrape, seq, knock, whoosh, one, S08, S15, S25

V = "vehicles/"
_DIESEL = dict(knock_f=(1150, 1750, 2500, 3400))


# ---------------------------------------------------------------- engines
def car_idle():
    return engine(V + "car_idle_loop", 850, 4, 3.6, -20, tau=.0042, pipe_f=41, pipe_fb=.42, muffler=520, body=[(88, 3, 1.4), (190, 2.5, 1.6), (470, 3, 2)],
                  flow=.20, flow_band=(180, 1500), valves=.12, jit=.012, lope=.06, sat=.8, hpf=46,
                  extra=layers(gears(.07, (640, 1), (1190, .6), (2150, .3)), air_noise(.09, [(80, -8), (400, 0), (1500, -6), (5000, -18), (12000, -34)])))


def car_high():
    return engine(V + "car_high_loop", 3900, 4, 2.6, -17, tau=.0012, pipe_f=62, pipe_fb=.40, damp=.25, muffler=1500, body=[(260, 3.5, 1.2), (520, 4, 1.8), (1150, 2.5, 1.6)],
                  flow=.34, flow_band=(320, 3600), valves=.09, jit=.004, cycvar=.05, lope=.02, sat=1.3, sub=.0,
                  extra=layers(gears(.07, (1560, 1), (2830, .5)), air_noise(.12, [(80, -10), (500, 0), (2500, -4), (7000, -14), (14000, -30)])))


def truck_idle():
    return engine(V + "truck_idle_loop", 650, 8, 3.7, -19, tau=.0050, bank=BANK8, bank_gain=(1.0, .45), pipe_f=33, pipe_fb=.45, muffler=430, body=[(66, 3, 1.2), (145, 3, 1.5), (390, 2.5, 1.8)],
                  flow=.18, flow_band=(150, 1200), knock=.26, knock_t=.011, valves=.05, jit=.010, lope=.07, cylvar=.16, sat=.9,
                  extra=layers(gears(.05, (433, 1), (866, .4)), turbo(.030, 3400), air_noise(.10, [(60, -8), (300, 0), (1200, -6), (4000, -17), (12000, -36)])), **_DIESEL)


def truck_high():
    return engine(V + "truck_high_loop", 2000, 8, 3.0, -17, tau=.0021, bank=BANK8, bank_gain=(1.0, .5), pipe_f=46, pipe_fb=.42, muffler=1000, body=[(133, 2, 1.4), (300, 3.5, 1.4), (760, 2.5, 1.6)],
                  flow=.32, flow_band=(220, 2600), knock=.17, knock_t=.007, valves=.03, jit=.005, lope=.02, sat=1.35,
                  extra=layers(gears(.08, (833, 1), (1366, .7), (2733, .25)), turbo(.075, 6100, .4), air_noise(.18, [(60, -8), (350, 0), (1800, -4), (5000, -14), (12000, -30)])), **_DIESEL)


def apc_idle():
    return engine(V + "apc_idle_loop", 700, 6, 3.6, -19, tau=.0052, pipe_f=29, pipe_fb=.5, muffler=360, body=[(72, 4, 1.3), (118, 3, 2), (250, 3, 1.7), (610, 2, 2)],
                  flow=.18, flow_band=(130, 1000), knock=.30, knock_t=.014, jit=.008, lope=.05, cylvar=.10, sat=.9,
                  extra=layers(gears(.12, (276, 1), (552, .55), (1380, .22)), turbo(.05, 4700, .5), air_noise(.20, [(60, -4), (250, 0), (900, -4), (3000, -13), (12000, -34)])), knock_f=(780, 1250, 1900, 2650))


def apc_high():
    return engine(V + "apc_high_loop", 2300, 6, 3.0, -17, tau=.0024, pipe_f=40, pipe_fb=.45, muffler=760, body=[(115, 3, 1.4), (240, 3, 1.4), (580, 3, 1.8)],
                  flow=.28, flow_band=(180, 2200), knock=.18, knock_t=.010, jit=.004, lope=.02, sat=1.3,
                  extra=layers(gears(.21, (902, 1), (1353, .6), (1804, .35), (3157, .15)), turbo(.13, 7300, .35), air_noise(.24, [(60, -6), (300, 0), (1500, -4), (5000, -14), (12000, -32)])), knock_f=(780, 1250, 1900, 2650))


BANK12 = np.tile([0, 1], 6)


def tank_idle():
    return engine(V + "tank_idle_loop", 650, 12, 3.7, -18, tau=.0062, bank=BANK12, bank_gain=(1.0, .35), pipe_f=26, pipe_fb=.55, damp=.45, muffler=300, body=[(43, 3, 1.2), (98, 3.5, 1.4), (205, 3, 1.6), (430, 2.5, 1.8)],
                  flow=.24, flow_band=(90, 850), knock=.22, knock_t=.013, jit=.012, lope=.07, cylvar=.18, sat=1.2, bias=.2, hpf=29,
                  extra=layers(gears(.06, (325, 1), (758, .5)), air_noise(.22, [(40, -3), (160, 0), (700, -5), (2500, -14), (12000, -38)], .35, 4)), knock_f=(620, 980, 1500, 2300))


def tank_high():
    return engine(V + "tank_high_loop", 1900, 12, 3.0, -16, tau=.0033, bank=BANK12, bank_gain=(1.0, .40), pipe_f=34, pipe_fb=.5, damp=.4, muffler=620, body=[(95, 3.5, 1.3), (190, 3, 1.4), (390, 3, 1.6), (820, 2, 1.8)],
                  flow=.38, flow_band=(110, 1900), knock=.15, knock_t=.009, jit=.006, lope=.03, cylvar=.16, sat=1.7, bias=.2,
                  extra=layers(gears(.15, (618, 1), (1236, .5), (1854, .25)), air_noise(.36, [(40, -4), (220, 0), (1000, -4), (3500, -13), (12000, -34)], .3, 5)), knock_f=(620, 980, 1500, 2300))


def quad_idle():
    return engine(V + "quad_idle_loop", 1350, 1, 3.4, -20, tau=.0032, pipe_f=88, pipe_fb=.55, damp=.25, muffler=1050, body=[(175, 4, 1.8), (430, 3, 2), (980, 2, 2)], cycvar=.10, jit=.022,
                  flow=.20, flow_band=(300, 2600), valves=.10, lope=.05, sat=1.0, extra=gears(.06, (980, 1), (2210, .5)))


def quad_high():
    return engine(V + "quad_high_loop", 6300, 1, 2.5, -17, tau=.0013, pipe_f=104, pipe_fb=.45, damp=.2, muffler=2100, body=[(420, 4, 1.4), (950, 4, 1.8), (2300, 2.5, 1.8)], cycvar=.06, jit=.006,
                  flow=.30, flow_band=(500, 5000), valves=.06, lope=.02, sat=1.6, extra=gears(.12, (1575, 1), (3150, .5), (5250, .25)))


def turbine_tank():
    """Gas-turbine tank: whine stack over a big soft intake / exhaust rush, almost no beat."""
    r = rng(V + "turbine_tank_loop")
    n = ns(4.0)
    y = cnoise(n, r, [(40, -8), (110, -2), (300, 0), (900, -3), (2500, -7), (6000, -13), (14000, -27)]) * (1 + .12 * lfo(n, r, 5))
    w = .55 * tone(n, r, 1130, 1.0, 4, (1, .35, .12), .2) + .42 * tone(n, r, 2915, 1.6, 5, (1, .2), .25) + .20 * tone(n, r, 5480, 2.2, 6, (1,), .3) + .30 * tone(n, r, 377, .6, 4, (1, .5, .3), .2)
    wn = cfilt(white(n, r), bp(1130, 14)) / .05
    y = y + .75 * w + .10 * wn / np.std(wn)
    y += .28 * tone(n, r, 63, .4, 3, (1, .6, .35))
    return finish_loop(y, -18)


# ---------------------------------------------------------------- running gear
def tracks():
    """Steel tracks: 18 links/s meeting sprocket and road wheels, rubber pads thudding, pins squealing."""
    r = rng(V + "tracks_loop")
    links = 63
    n = int(round(links / 18.0 * SR))
    y = np.zeros(n)
    pl = [plate(ns(.13), r, f, .065, 24, 1.6, .0005, 2600, -1.0, 7500) for f in (245, 292, 338, 268, 371)]
    acc = 1 + .45 * np.cos(TAU * np.arange(links) / 9)                                                  # every ninth link is looser: rolling accent
    for k in range(links):
        t = (k + .13 * r.standard_normal()) / 18.0
        g = r.uniform(.35, 1.0) * acc[k]
        addc(y, pl[r.integers(5)], t, 1.0 * g)
        addc(y, thump(S15, 165, 78, .010, .018, .002), t + .004, .70 * r.uniform(.6, 1.1))
        addc(y, pl[r.integers(5)], t + .021 + .003 * r.standard_normal(), .45 * g)                     # link folds round the idler
        if r.uniform() < .4:
            addc(y, metal(S15, r, 1700, 6500, 8, .06), t + r.uniform(0, .05), .20 * r.uniform(.4, 1.1))
    y /= np.std(y)
    y += .34 * cnoise(n, r, [(30, -9), (75, -1), (250, 0), (800, -6), (3000, -16), (10000, -34)]) * (1 + .3 * lfo(n, r, 9))
    gate = .5 + .5 * np.cos(TAU * whole(18, n) * taxis(n) + .6 * lfo(n, r, 5))
    for t0, f0, f1, d, g in ((.25, 930, 1240, .50, .9), (1.12, 1480, 1330, .34, .6), (1.75, 1010, 1420, .62, 1.0), (2.72, 1690, 1450, .42, .7)):
        m = ns(d)
        u = np.arange(m) / m
        f = (f0 + (f1 - f0) * u + 55 * np.sin(TAU * 3.1 * u)) * (1 + .010 * lfo(m, r, 40, periodic=False))
        s = sweep(f) + .55 * sweep(2 * f, 1) + .35 * sweep(3 * f, 2) + .16 * sweep(4.02 * f, .4)
        s *= np.sin(np.pi * u) ** .7 * (.35 + .65 * np.take(gate, (ns(t0) + np.arange(m)) % n)) * (1 + .5 * lfo(m, r, 60, periodic=False))
        addc(y, s, t0, .62 * g)
    return finish_loop(cdrive(y / np.std(y), .22), -18, hpf=34)


def tyres_road():
    r = rng(V + "tyres_road_loop")
    n = ns(3.0)
    y = cnoise(n, r, [(40, -10), (110, -3), (320, -1), (800, 0), (1300, -4), (3000, -13), (8000, -26), (16000, -42)])
    wh = whole(8.0, n)                                                                                 # wheel turns
    y *= 1 + .12 * np.sin(TAU * wh * taxis(n)) + .10 * lfo(n, r, 5)
    y += .30 * tone(n, r, 412, 1.5, 12, (1, .5, .3), .5) + .22 * tone(n, r, 77, .8, 4, (1, .4))         # tread hum, cavity
    return finish_loop(y, -20)


def tyres_dirt():
    r = rng(V + "tyres_dirt_loop")
    n = ns(3.2)
    y = cnoise(n, r, [(30, -4), (80, 0), (240, -3), (900, -8), (2600, -12), (7000, -20), (15000, -36)]) * (1 + .35 * lfo(n, r, 13) + .2 * lfo(n, r, 4))
    g = np.zeros(n)
    for t in r.uniform(0, 3.2, 620):
        f = np.exp(r.uniform(np.log(800), np.log(5200)))
        addc(g, modes(ns(.03), [f, 1.6 * f], [.014, .009], [1, .5], r, .00012), t, min(r.pareto(2.2) * .5 + .1, 2.5))
    y += .75 * g / np.std(g)
    for t in r.uniform(0, 3.2, 9):                                                                     # stones under the floor pan
        addc(y, plate(ns(.12), r, r.uniform(260, 420), .06, 16, 1.5, .0004, 2500, -1), t, r.uniform(.9, 2.2))
        addc(y, thump(ns(.12), 170, 90, .008, .02), t, r.uniform(.6, 1.5))
    return finish_loop(y, -20)


def skid():
    r = rng(V + "skid_loop")
    n = ns(2.2)
    y = np.zeros(n)
    for f, g, d in ((742, 1.0, 2.5), (985, .55, 3.0), (1290, .28, 3.5)):
        ph = TAU * whole(f, n) * taxis(n) + d * lfo(n, r, 7) + .45 * lfo(n, r, 60)
        s = np.sin(ph) + .62 * np.sin(2 * ph + 1) + .40 * np.sin(3 * ph + 2) + .20 * np.sin(4 * ph) + .10 * np.sin(5 * ph)
        y += g * s * (.65 + .35 * lfo(n, r, 9))
    y = cdrive(y / np.std(y), .7)
    y = y / np.std(y) + .55 * bnoise(n, r, 500, 3200, 9) * (1 + .5 * lfo(n, r, 45)) + .35 * bnoise(n, r, 60, 260, 9)
    return finish_loop(cfilt(y, highshelf(3800, -5)), -18)


def turret():
    r = rng(V + "turret_loop")
    n = ns(2.4)
    y = tone(n, r, 236, .5, 5, (1, .8, .55, .4, .28, .2, .12), .15) + .55 * tone(n, r, 1062, .8, 6, (1, .4, .2), .3) + .25 * tone(n, r, 2360, 1.2, 7, (1, .3), .3)
    y = y / np.std(y) + .30 * cnoise(n, r, [(60, -6), (200, 0), (900, -4), (3000, -10), (10000, -28)])
    for k in range(34):                                                                                # ring gear teeth
        addc(y, metal(S08, r, 900, 4200, 7, .03), k * 2.4 / 34, .34 * r.uniform(.6, 1.1))
        addc(y, knock(S08, 240, .02, r), k * 2.4 / 34, .22)
    return finish_loop(y, -20)


def scrape_metal():
    r = rng(V + "scrape_loop")
    n = ns(2.4)
    x = white(n, r) * np.maximum(0, .55 + .8 * lfo(n, r, 34)) ** 1.5
    k = np.zeros(n)
    k[r.integers(0, n, 520)] = r.pareto(2.0, 520) * r.choice([1, -1], 520)
    h = plate(ns(.30), r, 185, .16, 44, 1.7, .0001, 1800, -.5, 11000)
    y = cconv(x + 14 * k, h)
    y = y / np.std(y)
    for f, g in ((1370, .5), (2140, .35)):
        y += g * tone(n, r, f, 3.5, 11, (1, .5, .3), .8) * np.maximum(0, .4 + .7 * lfo(n, r, 6))
    y += .30 * bnoise(n, r, 70, 300, 9)
    return finish_loop(cdrive(y / np.std(y), .5), -18)


# ---------------------------------------------------------------- one-shots
def firing(n, rate, r, tau, amp, jit=.03):
    """Exhaust pulses at a gliding firing rate (array, Hz) - for start and stop."""
    ph = np.cumsum(np.maximum(rate, 0)) / SR
    i = np.flatnonzero(np.diff(np.floor(ph + jit * lfo(n, r, 30, periodic=False))) > 0)
    x = np.zeros(n)
    x[i] = r.uniform(.75, 1.15, len(i)) * amp[i]
    t = np.arange(ns(.06)) / SR
    return conv(x, np.exp(-t / tau) - np.exp(-t / .0004))[:n]


def starter(v):
    r = rng(V + "starter_%d" % v)
    crank, dur, catch, f_end, whine = [(9.5, 1.7, .92, 40.0, 505), (6.6, 2.2, 1.30, 46.0, 335)][v - 1]
    n = ns(dur)
    t = taxis(n)
    on = env_pts(n, [(0, 0), (.03, 1), (catch + .05, 1), (catch + .16, 0), (dur, 0)])
    comp = .5 + .5 * np.cos(TAU * crank * t * (1 + .05 * t))                                            # compression strokes load the motor
    f = whine * (1 - .16 * comp) * (1 - .25 * np.exp(-t / .06))
    m = sweep(f) + .6 * sweep(2 * f, 1) + .45 * sweep(3 * f, 2) + .3 * sweep(5 * f, .5)
    y = .34 * on * m * (.45 + .55 * (1 - comp)) + .16 * on * bnoise(n, r, 900, 4200, 9) * (.3 + .7 * comp)
    y += .55 * on * conv(np.where(np.diff(np.r_[0, np.floor(crank * t * (1 + .05 * t))]) > 0, 1.0, 0), thump(ns(.12), 120, 62, .01, .03, .006))[:n]
    add(y, clack(S25, r, "bolt"), .002, .40)
    rate = np.where(t < catch, 0, f_end * (.55 + 1.05 * np.minimum((t - catch) / .28, 1) - .45 * np.clip((t - catch - .28) / .35, 0, 1)))
    amp = np.clip((t - catch + .02) / .16, 0, 1) * (1 - .25 * np.clip((t - catch - .3) / .5, 0, 1))
    e = firing(n, rate, r, [.0032, .0048][v - 1], amp, .10)
    e = filt(e, lp([700, 480][v - 1]), peak([95, 70][v - 1], 4, 1.2), peak([360, 260][v - 1], 3, 1.6))
    y += 1.25 * e / (np.abs(e).max() + 1e-9) + .18 * bnoise(n, r, 200, 2200, 9) * np.clip(amp, 0, 1)
    if v == 2:
        y += .10 * amp * filt(firing(n, rate, r, .0008, np.ones(n)), hp(900), peak(1700, 8, 2))
    return finish(drive(y, 1.3), fin=.003, fout=.45)


def engine_stop():
    r = rng(V + "engine_stop")
    n = ns(1.5)
    t = taxis(n)
    rate = 30 * np.clip(1 - np.maximum(t - .10, 0) / .80, 0, 1) ** .7
    amp = np.clip(1.05 - t / .95, 0, 1) ** .5
    e = filt(firing(n, rate, r, .0045, amp, .08), lp(420), peak(85, 4, 1.2), peak(210, 3, 1.5))
    y = e / np.abs(e).max()
    y += .10 * bnoise(n, r, 150, 1500, 9) * amp
    add(y, thump(S25, 95, 48, .02, .05, .004), .86, .55)                                                # last shudder on the mounts
    add(y, thump(S25, 85, 45, .02, .04, .004), .985, .28)
    y += .13 * whine_down(n, 620, .55)
    add(y, bnoise(ns(.4), r, 1500, 7000, 9) * env_ad(ns(.4), .02, .09), .95, .035)                      # pressure bleeds off
    for tt in (1.16, 1.29):
        add(y, click(S08, r, 3600, .012), tt, .045)
    return finish(drive(y, 1.2), fin=.01, fout=.35)


def whine_down(n, f0, tau):
    t = taxis(n)
    return sweep(f0 * np.exp(-t / tau)) * np.exp(-1.6 * t / tau)


def horn(notes, dur, bright, attack, scoop, breath, name):
    r = rng(name)
    n = ns(dur)
    t = taxis(n)
    y = np.zeros(n)
    for f0 in notes:
        f = f0 * (1 - scoop * np.exp(-t / .028)) * (1 + .0025 * lfo(n, r, 9, periodic=False))
        for k in range(1, 26):
            if f0 * k < 9000:
                y += k ** -bright * sweep(f * k, r.uniform(0, TAU)) * (1 - np.exp(-t / (attack * (1 + .06 * k))))
    y = y / np.std(y) + breath * bnoise(n, r, 700, 6000, 9)
    return y * env_pts(n, [(0, 0), (.006, 1), (dur - .09, 1), (dur - .02, .0), (dur, 0)], shape="cos")


def horn_car():
    y = horn((408, 512), .75, .55, .006, .04, .06, V + "horn_car")
    return finish(filt(drive(y, .8), hp(300), peak(1700, 5, 1.2), peak(3100, 4, 2), lp(6500)), fout=.02)


def horn_truck():
    y = horn((155.6, 185.0, 233.1), 1.45, .62, .022, .16, .16, V + "horn_truck")
    return finish(filt(drive(y, .9, .1), hp(120), peak(620, 4, 1.2), peak(1500, 3, 1.5), lp(5200)), fout=.05)


def horn_steady(notes, bright, breath, name):
    """The held middle of a horn: whole hertz over exactly one second, so every partial meets itself at the seam."""
    r = rng(name)
    n = ns(1.0)
    t = taxis(n)
    y = np.zeros(n)
    for f in notes:
        for k in range(1, 26):
            if f * k < 9000:
                y += k ** -bright * np.sin(TAU * f * k * t + r.uniform(0, TAU))
    return y / np.std(y) * (1 + .02 * lfo(n, r, 7)) + breath * bnoise(n, r, 700, 6000, 9)


def horn_car_held():
    return finish_loop(cfilt(drive(horn_steady((408, 512), .55, .06, V + "horn_car_loop"), .8), hp(300), peak(1700, 5, 1.2), peak(3100, 4, 2), lp(6500)), -15)


def horn_truck_held():
    return finish_loop(cfilt(drive(horn_steady((156, 185, 233), .62, .16, V + "horn_truck_loop"), .9, .1), hp(120), peak(620, 4, 1.2), peak(1500, 3, 1.5), lp(5200)), -15)


def missile_warning():
    """Somebody has locked on to you: two hard tones, eight changes a second."""
    r = rng(V + "missile_warn_loop")
    n = ns(1.0)
    t = taxis(n)
    hi = np.cos(TAU * 8 * t) > 0                                                                        # the seam lies in the middle of a tone
    ph = np.cumsum(np.where(hi, 2100.0, 1500.0)) / SR
    ph *= TAU * round(ph[-1]) / ph[-1]                                                                  # whole turns over the loop
    y = sum(a * np.sin(k * ph) for k, a in ((1, 1), (2, .42), (3, .30), (4, .12)))
    y *= .25 + .75 * np.clip(np.abs(np.cos(TAU * 8 * t)) * 9, 0, 1)                                     # a tiny gap between the tones
    return finish_loop(cfilt(y + .0004 * white(n, r), hp(500), lp(8000)), -17)


def door(v):
    r = rng(V + "door_%d" % v)
    f = [92, 74][v - 1]
    slam = thump(S25, f * 2.2, f, .010, .034, .0016) + .55 * modes(S25, f * np.array([1.9, 2.9, 4.4, 6.7, 9.5]) * r.uniform(.96, 1.04, 5), [.10, .08, .06, .04, .03], [1, .8, .6, .4, .3], r, .0016)
    it = [(.0, whoosh(.09, r, 110, 260, 200, 1.0, .85), .16), (.075, slam, 1.0), (.076, clack(S25, r, "bolt"), [.34, .20][v - 1]), (.088, click(S15, r, 1900, .02, .5, 400), .30),
          (.13, metal(S25, r, 420, 3600, 10, .07, .5, .0006, -3), .10)]                                  # window and linkage rattle
    if v == 2:
        it += [(.079, plate(ns(.4), r, 135, .28, 26, 1.7, .0011, 900, -2.2), .42), (.16, clack(S25, r, "loose"), .16)]
    return seq(.50, *it)


def hatch():
    r = rng(V + "hatch")
    pl = plate(ns(.95), r, 168, .80, 46, 1.25, .0008, 700, -1.5, 8000, .005)
    return seq(1.32, (.0, creak(.26, r, [(0, 120), (.6, 260), (1, 200)], [690, 1330, 2150, 3350], .06), .20), (.275, pl, .90), (.275, thump(S25, 175, 72, .012, .045, .0014), 1.0),
               (.275, tick(S08, r, 700, 8000, .005), .42), (.62, creak(.14, r, [(0, 200), (1, 140)], [880, 1650, 2700], .04), .16), (.78, clack(S25, r, "clank"), .72), (.78, knock(S15, 210, .07, r), .5))


def crash(v):
    r = rng(V + "crash_%d" % v)
    dur, hits, f0, gl = [(1.5, 13, 128, .30), (1.2, 8, 165, .10), (2.1, 20, 104, .45)][v - 1]
    n = ns(dur)
    y = 1.1 * thump(n, 165, [58, 72, 47][v - 1], .02, [.06, .045, .08][v - 1], .002) + .8 * bands(n, r, [80, 200, 500, 1200, 3000, 7000], [0, 0, -1, -4, -8, -13], .001, [.05, .045, .035, .025, .016, .010], -10, .12)
    y /= np.abs(y).max()
    tt = np.r_[0.0, np.sort(r.exponential([.14, .10, .22][v - 1], hits))]
    for t in tt:                                                                         # panels folding one after another
        g = np.exp(-t / (.30 * dur)) * r.uniform(.4, 1.0)
        c = plate(ns(.5), r, f0 * r.uniform(1, 3.2), r.uniform(.12, .38), 30, r.uniform(1.2, 2.2), r.uniform(.0003, .0009), 1400, -1.0, 9000, .008)
        c = c + .5 * tick(len(c), r, 600, 7000, .008)
        add(y, c, .002 + t, .75 * g)
        if r.uniform() < .5:
            cr = creak(r.uniform(.05, .13), r, [(0, 260), (1, 480)], [900, 1700, 2900, 4300], .012, .3, swell=False)
            add(y, cr, t + r.uniform(0, .05), .30 * g)
    add(y, sum_shards(ns(.9), r, int(150 * gl) + 10, 2300, 11000, .16), .03, gl)
    for t, g in zip(dur * r.uniform(.5, .82, 4), r.uniform(.03, .11, 4)):                              # bits come to rest
        add(y, metal(S25, r, r.uniform(700, 1900), 7000, 9, .12), t, g)
    return punch(y, 7.6, .08, fout=.4 * dur)


def splash():
    r = rng(V + "splash")
    n = ns(2.1)
    y = 1.0 * thump(n, 130, 46, .04, .07, .004) + .9 * bands(n, r, [90, 220, 500, 1100, 2400, 5200, 10000], [0, 0, -1, -3, -6, -10, -16], [.004, .005, .008, .014, .02, .025, .03],
                                                            [.11, .11, .13, .17, .22, .24, .22], -9, .35) * (1 + .4 * lfo(n, r, 16, periodic=False))
    for t in events(r, 46, 1.5, lambda u: np.exp(-((u - .25) / .22) ** 2)):
        add(y, bubble(ns(.2), r, np.exp(r.uniform(np.log(130), np.log(900))), r.uniform(.012, .035), .7, 0, .006), t, r.uniform(.08, .34))
    for t in events(r, 150, 1.9, lambda u: np.exp(-((u - .42) / .22) ** 2)):                           # spray comes down
        add(y, bubble(ns(.04), r, np.exp(r.uniform(np.log(1100), np.log(5200))), r.uniform(.003, .008), .5), t, r.uniform(.03, .17))
    return punch(y, 9, .1, fout=.7)


def autoload():
    """Autoloader: carousel motor, cassette up, shell rammed, charge rammed, breech block slams."""
    r = rng(V + "autoload")
    dur = 3.7
    n = ns(dur)
    t = taxis(n)

    def motor(t0, d, f0, f1):
        m = ns(d)
        u = np.arange(m) / m
        f = f0 + (f1 - f0) * (1 - np.exp(-u * 7))
        s = sum(a * sweep(f * k, k) for k, a in ((1, 1), (2, .7), (3, .5), (4.02, .35), (7.1, .2))) + .5 * bnoise(m, r, 500, 3500, 9)
        return (t0, s * env_pts(m, [(0, 0), (.04, 1), (d - .05, .9), (d, 0)]), .22)
    ram = scrape(.24, r, 260, 3000, 160, shape=(.2, .95), slope=9)
    tube = modes(ns(.5), 96 * np.array([1, 3, 5, 7]), [.24, .16, .1, .07], [1, .6, .4, .2], r, .0015)
    y = seq(dur, (.0, clack(S25, r, "clank"), .35), motor(.04, .85, 130, 238), (.90, clack(S25, r, "clank"), .50), (.90, knock(S25, 150, .07, r), .4),
            motor(1.0, .52, 170, 330), (1.53, clack(S25, r, "heavy"), .45), (1.66, ram, .42), (1.89, tube, .55), (1.89, clack(S25, r, "clank"), .72), (1.89, thump(S25, 150, 62, .01, .04), .6),
            motor(2.02, .30, 260, 190), (2.38, ram[:ns(.2)], .34), (2.58, tube, .35), (2.58, clack(S25, r, "heavy"), .50),
            (2.95, plate(ns(.7), r, 190, .55, 40, 1.3, .0008, 800, -1.4), .80), (2.95, thump(S25, 190, 74, .01, .04), .85), (2.95, tick(S08, r, 600, 8000, .005), .45), (3.13, clack(S25, r, "bolt"), .20))
    y += .012 * cnoise(n, r, [(60, 0), (400, -6), (3000, -20)]) * env_pts(n, [(0, 0), (.1, 1), (3.0, 1), (dur, 0)])
    return punch(y, 10, .05, fout=.35)


# ---------------------------------------------------------------- helicopters
def rotor_light():
    return rotor(V + "rotor_light_loop", 5.0, 5, 15, [1.0, .60, .74, .56, .68], -17, .00055, .0019, slap=.80, swish=.70, swish_band=(420, 3400), low=1.0, tail=(172, .10))


def rotor_heavy():
    return rotor(V + "rotor_heavy_loop", 4.3, 4, 13, [1.0, .62, .80, .58], -16, .00085, .0030, slap=.95, swish=.55, swish_band=(230, 2300), low=1.2, tail=(79, .08))


def rotor_far():
    return rotor(V + "rotor_far_loop", 4.3, 4, 17, [1.0, .55, .80, .50], -18, .0012, .0030, slap=1.1, swish=.35, swish_band=(150, 900), low=1.0, far=True)


def heli_turbine():
    r = rng(V + "heli_turbine_loop")
    n = ns(3.5)
    y = .9 * tone(n, r, 1890, .9, 4, (1, .32, .10), .15) + .55 * tone(n, r, 3340, 1.3, 5, (1, .2), .2) + .28 * tone(n, r, 6650, 1.8, 6, (1,), .3) + .30 * tone(n, r, 612, .5, 4, (1, .6, .4), .2)
    y = y / np.std(y) + .85 * cnoise(n, r, [(60, -12), (250, -4), (900, -1), (2500, 0), (6000, -5), (14000, -18)]) * (1 + .12 * lfo(n, r, 8))
    y *= 1 + .07 * np.sin(TAU * whole(4.3, n) * taxis(n))
    return finish_loop(y, -20)


def heli_start():
    """Igniter ticks, starter whine, light-off, spool-up, blades begin to swing. Ends near the turbine loop's pitch."""
    r = rng(V + "heli_start")
    dur = 9.0
    n = ns(dur)
    t = taxis(n)
    s = np.clip(t / 8.2, 0, 1)
    sp = .02 + .98 * (.28 * np.clip(t / 2.6, 0, 1) ** .8 + .72 * (3 * np.clip((t - 2.4) / 5.8, 0, 1) ** 2 - 2 * np.clip((t - 2.4) / 5.8, 0, 1) ** 3))    # spool speed 0..1
    y = np.zeros(n)
    for f, a, p in ((1890, .50, 1.4), (3340, .30, 1.8), (6650, .12, 2.2), (612, .22, 1.2)):
        y += a * sweep(f * sp * (1 + .002 * lfo(n, r, 5, periodic=False)), r.uniform(0, 6)) * sp ** p
    x = cnoise(n, r, [(60, -12), (250, -4), (900, -1), (2500, 0), (6000, -5), (14000, -18)])
    y += .38 * lp_sweep(x, 260 + 9000 * sp ** 1.5) * (sp ** 1.2)
    lo = np.clip((t - 2.4) / .5, 0, 1) * np.exp(-np.maximum(t - 2.9, 0) / 2.5) + .35 * np.clip((t - 2.4) / 2, 0, 1)    # light-off rumble
    y += .30 * lo * cnoise(n, r, [(35, -4), (90, 0), (300, -4), (1200, -14), (5000, -34)]) * (1 + .4 * lfo(n, r, 9, periodic=False))
    for k in range(27):                                                                                # igniters
        add(y, tick(S08, r, 2500, 11000, .0016) + .4 * click(S08, r, 1800, .006), .08 + k / 9.0, .22 * r.uniform(.7, 1) * (1 if k < 22 else .4))
    bp_ = 17.2 * np.clip((t - 3.6) / 5.0, 0, 1) ** 1.5                                                  # blades
    ph = np.cumsum(bp_) / SR
    blade = np.maximum(0, np.cos(TAU * ph)) ** 5
    y += .75 * blade * cnoise(n, r, [(40, -3), (100, 0), (300, -3), (1200, -11), (5000, -28)]) * np.clip((t - 3.6) / 4.5, 0, 1) ** 1.2
    y *= .35 + .65 * s ** .6
    return finish(drive(y, .9), fin=.02, fout=.7)


def heli_alarm():
    r = rng(V + "heli_alarm_loop")                                                                      # low-rotor horn: urgent up-sweep, 2.5 times a second
    n = ns(1.6)
    y = np.zeros(n)
    m = ns(.29)
    u = np.arange(m) / m
    f = 620 + 560 * u ** 1.3
    b = sum(k ** -1.1 * sweep(f * k) for k in (1, 2, 3, 4, 5, 6, 7)) * env_pts(m, [(0, 0), (.006, 1), (.27, 1), (.29, 0)], shape="cos")
    for k in range(4):
        addc(y, b, k * .4 + .02)
    y = cfilt(y, peak(1500, 4, 1.2), peak(2700, 3, 1.5), lp(6000))
    return finish_loop(y + .0004 * white(n, r), -18)


# ---------------------------------------------------------------- jets and props
def jet_noise(n, r, pts, crackle=.5, rate=700, periodic=True):
    x = cnoise(n, r, pts)
    k = np.zeros(n)
    m = r.poisson(rate * n / SR)
    k[r.integers(0, n, m)] = r.gamma(1.0, 1.0, m)
    c = cshape(k - k.mean(), [(60, -20), (250, -3), (900, 0), (2600, -6), (8000, -18), (16000, -34)])
    return x + crackle * c / np.std(c)


def jet_idle():
    r = rng(V + "jet_idle_loop")
    n = ns(4.0)
    y = .75 * tone(n, r, 1215, 1.0, 3, (1, .5, .26, .12), .2) + .55 * tone(n, r, 1228, 1.0, 3, (1, .45, .2), .2) + .30 * tone(n, r, 4370, 1.6, 5, (1, .2), .3) + .25 * tone(n, r, 305, .5, 3, (1, .5, .3), .2)
    y = y / np.std(y) + 1.0 * jet_noise(n, r, [(35, -5), (120, 0), (400, -3), (1300, -4), (3500, -7), (8000, -14), (16000, -28)], .15) * (1 + .12 * lfo(n, r, 6))
    return finish_loop(y, -18)


def jet_power():
    r = rng(V + "jet_power_loop")
    n = ns(4.0)
    y = jet_noise(n, r, [(30, -5), (90, 0), (260, 0), (800, -4), (2400, -9), (6000, -16), (15000, -30)], .75) * (1 + .20 * lfo(n, r, 11) + .10 * lfo(n, r, 2.5))
    y = cdrive(y / np.std(y), .6, .15)
    y = y / np.std(y) + .16 * tone(n, r, 2460, 1.8, 5, (1, .35), .3) + .10 * tone(n, r, 2485, 1.8, 5, (1, .3), .3)
    return finish_loop(y, -15)


def jet_far():
    r = rng(V + "jet_far_loop")
    n = ns(7.0)
    y = jet_noise(n, r, [(30, -6), (80, 0), (220, -1), (500, -8), (1000, -20), (2000, -38), (5000, -66)], .3, 250)
    y = cshape(cdrive(y / np.std(y), .5), [(900, 0), (2000, -14), (5000, -50)])
    y *= 1 + .38 * lfo(n, r, .8) + .22 * lfo(n, r, 2.4) + .10 * lfo(n, r, 9)                            # wind carries it to and fro
    return finish_loop(y, -19)


def flyby(v):
    """Low pass: a moving source with retarded time (Doppler), 1/r level, air absorption, and jet noise thrown backwards."""
    r = rng(V + "jet_flyby_%d" % v)
    speed, alt, tc, fan, dur = [(185.0, 60.0, 2.05, 1330, 5.0), (262.0, 85.0, 1.55, 1720, 5.0)][v - 1]
    n = ns(dur)
    t = taxis(n)
    src_n = n + ns(3.0)
    pts = [(28, -6), (90, 0), (280, 0), (900, -4), (2600, -9), (7000, -17), (15000, -30)]
    s_jet = jet_noise(src_n, r, pts, .8) * (1 + .22 * lfo(src_n, r, 12, periodic=False))
    s_fan = tone(src_n, r, fan, 1.2, 4, (1, .5, .28, .12), .25) + .7 * tone(src_n, r, fan * 1.013, 1.2, 4, (1, .5, .25), .25) + .7 * bnoise(src_n, r, 1.2 * fan, 5 * fan, 9)
    # emission time te for each listening time: t = te + |pos(te)|/c, solved on a grid
    c = 341.0
    te = np.linspace(-14, dur + 1, 6000)
    x = speed * te
    R = np.sqrt(x * x + alt * alt)
    tr = te + R / c
    tr -= np.interp(0, te, tr) - tc                                                                    # closest approach heard at tc
    e = np.interp(t, tr, te)
    x = speed * e
    R = np.sqrt(x * x + alt * alt)
    pos = (e - e[0]) * SR
    from scipy.ndimage import map_coordinates
    pos = pos * min(1.0, (src_n - 8) / pos[-1]) if pos[-1] > src_n - 8 else pos
    a_jet = map_coordinates(s_jet, [pos], order=3, mode="nearest")
    a_fan = map_coordinates(s_fan, [pos], order=3, mode="nearest")
    cosb = x / R                                                                                       # -1 approaching .. +1 going away
    g_jet = .30 + .70 / (1 + np.exp(-4.5 * (cosb - .15)))                                              # jet noise peaks 45 deg off the tail
    g_fan = .15 + .85 / (1 + np.exp(4.0 * (cosb + .10)))                                               # fan whine is thrown forward
    lev = (alt / R) ** .82                                                                             # a little closer to the ear than 1/r: the approach must be heard coming
    y = 1.0 * a_jet * g_jet * lev + .42 * a_fan * g_fan * lev / np.std(s_fan)
    out = np.zeros(n)                                                                                  # distance-dependent air absorption, crossfaded
    ds = [60, 150, 350, 800, 1800]
    ys = [air_filter(y, d) for d in ds]
    p = np.interp(np.log(R), np.log(ds), np.arange(5))
    for i in range(5):
        out += ys[i] * np.maximum(0, 1 - np.abs(p - i))
    return finish(drive(out / np.abs(out).max(), 1.5), fin=.35, fout=1.2)


def prop(name, rpm, sec, lufs, tau, blade, muf, noise, body, sat, jit, cyc):
    def ex(n, r, t, a):                                                                                # two-blade prop: sharp pressure pulses
        k = int(round(n / SR * rpm / 60 * 2))
        tb = np.arange(k) * n / SR / k
        b = train(n, tb, 1 + .05 * r.standard_normal(k), k_gauss(blade, 1))
        e = np.maximum(train(n, tb, 1.0, k_gauss(blade * 4)), 0)
        w = bnoise(n, r, 350, 3800, 9) * (e / e.max() + .25)
        return 1.0 * b / np.std(b) + noise * w / np.std(w)
    return engine(V + name, rpm, 4, sec, lufs, tau=tau, pipe_f=70, pipe_fb=.3, muffler=muf, body=body, flow=.25, flow_band=(300, 3000), valves=.05, jit=jit, cycvar=cyc, lope=.03, sat=sat, extra=ex)


def prop_idle():
    return prop("prop_idle_loop", 750, 3.4, -20, .0036, .0042, 700, .30, [(130, 3, 1.4), (420, 3, 1.6), (950, 2, 2)], .9, .014, .10)


def prop_high():
    return prop("prop_high_loop", 2450, 3.0, -17, .0016, .00085, 1500, .38, [(163, 3, 1.4), (490, 3.5, 1.4), (1200, 3, 1.6)], 1.4, .003, .04)


def reed(name, f0, sec, lufs, formants, wob, rate):
    r = rng(name)
    n = ns(sec)
    ph = TAU * whole(f0, n) * taxis(n) + wob * lfo(n, r, rate)
    y = sum((1 / k) * np.sin(k * ph + .3 * k) for k in range(1, 22) if k * f0 < 11000)
    y = cdrive(y / np.std(y), .8, .3)
    for f, g, q in formants:
        y = cfilt(y, peak(f, g, q))
    return y / np.std(y), r, n


def stall_warning():
    y, r, n = reed(V + "stall_warning_loop", 512, 1.5, -18, [(1050, 7, 2), (2300, 7, 2.5), (4100, 4, 2)], .5, 14)
    y += .12 * bnoise(n, r, 700, 5000, 9)
    y *= 1 + .10 * lfo(n, r, 18)
    return finish_loop(cfilt(y, hp(350)), -18)


def beeps(name, f, rate, count, duty, harm, lufs):
    r = rng(name)
    n = int(round(count / rate * SR))
    m = int(duty / rate * SR)
    y = np.zeros(n)
    b = sum(a * np.sin(TAU * f * (k + 1) * taxis(m)) for k, a in enumerate(harm)) * env_pts(m, [(0, 0), (.003, 1), (m / SR - .004, 1), (m / SR, 0)], shape="cos")
    for k in range(count):
        addc(y, b, k / rate + .25 * (1 - duty) / rate)
    return finish_loop(y + .0004 * white(n, r), lufs)


def lock_on():
    """Solid missile-lock tone: two close partials beating fast, so it is urgent but not a test tone."""
    r = rng(V + "lock_on_loop")
    n = ns(1.0)
    t = taxis(n)
    am = .72 + .28 * np.sign(np.sin(TAU * 20 * t)) * (1 - np.abs(np.cos(TAU * 20 * t)) ** 8)
    y = sum(a * np.sin(TAU * f * t + p) for f, a, p in ((1480, 1, 0), (2960, .35, 1), (4440, .18, 2), (1500, .30, 0)))
    return finish_loop(y * am + .0004 * white(n, r), -18)


def flares():
    r = rng(V + "flares")
    n = ns(1.75)
    y = np.zeros(n)
    for k, t in enumerate((.004, .175, .345)):
        m = n - ns(t)
        c = .9 * blast(m, .0014, .001, rise=.0002) + .8 * thump(m, 240, 95, .012, .024, .001) + .55 * bands(m, r, [150, 350, 800, 1800, 4000, 9000], [0, 0, -2, -5, -9, -14], .0006, [.03, .026, .02, .014, .01, .006])
        z = bnoise(m, r, 1600, 7500, 9) * env_ad(m, .05, .26, delay=.012) * (1 + .7 * lfo(m, r, 38, periodic=False))      # magnesium fizz flying off
        u = taxis(m)
        z = lp_sweep(z, 1200 + 7000 * np.exp(-u / .30))
        add(y, c * r.uniform(.85, 1) + .24 * z, t, [1, .92, .96][k])
    return punch(y, 9, .06, fout=.6)


SOUNDS = dict(car_idle_loop=car_idle, car_high_loop=car_high, truck_idle_loop=truck_idle, truck_high_loop=truck_high, apc_idle_loop=apc_idle, apc_high_loop=apc_high,
              tank_idle_loop=tank_idle, tank_high_loop=tank_high, turbine_tank_loop=turbine_tank, quad_idle_loop=quad_idle, quad_high_loop=quad_high, tracks_loop=tracks,
              tyres_road_loop=tyres_road, tyres_dirt_loop=tyres_dirt, skid_loop=skid, turret_loop=turret, autoload=autoload, starter_1=lambda: starter(1), starter_2=lambda: starter(2),
              engine_stop=engine_stop, horn_car=horn_car, horn_truck=horn_truck, horn_car_loop=horn_car_held, horn_truck_loop=horn_truck_held, missile_warn_loop=missile_warning, door_1=lambda: one(door, 1, crest=9), door_2=lambda: one(door, 2, crest=9), hatch=lambda: one(hatch, crest=9),
              crash_1=lambda: crash(1), crash_2=lambda: crash(2), crash_3=lambda: crash(3), scrape_loop=scrape_metal, splash=splash,
              rotor_light_loop=rotor_light, rotor_heavy_loop=rotor_heavy, rotor_far_loop=rotor_far, heli_turbine_loop=heli_turbine, heli_start=heli_start, heli_alarm_loop=heli_alarm,
              jet_idle_loop=jet_idle, jet_power_loop=jet_power, jet_far_loop=jet_far, jet_flyby_1=lambda: flyby(1), jet_flyby_2=lambda: flyby(2), prop_idle_loop=prop_idle, prop_high_loop=prop_high,
              stall_warning_loop=stall_warning, lock_on_loop=lock_on, locking_loop=lambda: beeps(V + "locking_loop", 988, 4.0, 4, .45, (1, .3, .15), -19), flares=flares)
