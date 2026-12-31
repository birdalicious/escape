"""ui/ - menus, map, tasks and the player's own body. Cues share the key (B flat) and the instruments of the menu march."""
import numpy as np
from dsp import *
from instruments import *
from foley import whoosh

U = "ui/"


def place(dur, *items):
    y = np.zeros(ns(dur))
    for t, x, g in items:
        add(y, x, t, g)
    return y


def button(r, f, t60=.018, body=260, g=.5):
    """Tactile rubber key: tick, small plastic resonance, soft bottoming-out."""
    n = ns(.12)
    return tick(n, r, 1500, 9000, .0009) + .8 * modes(n, np.array([f, f * 1.61, f * 2.7]), np.array([t60, t60 * .6, t60 * .35]), np.array([1, .6, .35]), r, .0002) + g * thump(n, body * 1.4, body, .004, .010, .0008)


def click():
    r = rng(U + "click")
    return finish(place(.09, (.001, button(r, 1450), 1), (.034, button(r, 1900, .010, 380, .2), .35)), fout=.03)


def hover():
    r = rng(U + "hover")
    n = ns(.05)
    return finish(modes(n, np.array([2350, 3600]), np.array([.016, .010]), np.array([1, .4]), r, .0004) + .25 * tick(n, r, 2500, 9000, .0008), fout=.02)


def back():
    r = rng(U + "back")
    return finish(place(.13, (.001, button(r, 1150, .020), 1), (.052, button(r, 760, .024, 210), .8)), fout=.04)


def error():
    """Two flat notes from a sulking muted trombone."""
    r = rng(U + "error")
    y = np.zeros(ns(.42))
    for t, m in ((.004, 53), (.155, 52)):
        for d in (0, 1):
            add(y, brass("muted", m + d, .10, .9, r, True), t, 1)
            add(y, brass("trombone", m + d - 12, .10, .9, r, True), t, .8)
        add(y, woodblock(False, .8, r), t, .5)
    return punch(y, 9, .06, fout=.08)


def wheel_open():
    r = rng(U + "wheel_open")
    y = place(.36, (0, whoosh(.24, r, 500, 2400, 1500, 1.1, .55), .40))
    for i, m in enumerate((70, 74, 77)):
        add(y, marimba(m, .8, r), .045 + i * .028, .55 + .15 * i)
    add(y, button(r, 1700, .012, 300, .3), .003, .35)
    return finish(y, fout=.12)


def wheel_tick():
    r = rng(U + "wheel_tick")
    n = ns(.06)
    y = tick(n, r, 2000, 10000, .0007) + .9 * modes(n, np.array([1870, 2930, 4410]), np.array([.018, .012, .007]), np.array([1, .7, .4]), r, .0002) + .30 * thump(n, 520, 380, .003, .005, .0005)
    return finish(y, fout=.025)


def wheel_select():
    r = rng(U + "wheel_select")
    return finish(place(.42, (.002, button(r, 1500), .8), (.018, marimba(77, .9, r), .7), (.085, marimba(82, 1.0, r), 1.0), (.085, glock(82, .5, r), .16)), fout=.14)


# ---------------------------------------------------------------- paper
def paper(dur, r, folds, density=260, air_=.30):
    """Map sheet: crackling fibres (many tiny buckling clicks) whose rate follows the hands, plus fold snaps."""
    n = ns(dur)
    u = np.arange(n) / n
    act = np.zeros(n)
    for t, w, g in folds:
        act += g * np.exp(-np.abs((u * dur - t) / w) ** 1.7)
    act = act / act.max()
    k = np.zeros(n)
    m = int(density * dur)
    i = r.choice(n, m, p=(act + .02) / (act + .02).sum())
    np.add.at(k, i, np.minimum(r.pareto(1.5, m) * .4 + .05, 5) * r.choice([1, -1], m))
    y = conv(k, tick(ns(.008), r, 1200, 9500, .0012) + .55 * modes(ns(.008), np.array([1650, 2900, 5200]), .006, None, r, .0001))[:n]
    y += air_ * bnoise(n, r, 900, 7500, 6) * act ** 1.4
    y += .35 * bnoise(n, r, 160, 700, 9) * act ** 2                                              # the sheet booms softly
    for t, w, g in folds:
        s = ns(.05)
        add(y, 1.5 * tick(s, r, 900, 8000, .0025) + .9 * thump(s, 330, 170, .008, .010, .001), t, g * 1.6)
    return y


def map_open():
    r = rng(U + "map_open")
    return punch(paper(.85, r, [(.08, .05, .5), (.27, .07, .9), (.47, .07, 1.0), (.66, .06, .6)]), 14, .06, fin=.004, fout=.16, hpf=60)


def map_close():
    r = rng(U + "map_close")
    y = paper(.62, r, [(.07, .05, .8), (.22, .05, .9), (.36, .04, .7)], 300)
    add(y, 1.3 * thump(ns(.14), 230, 120, .012, .022, .002) + .8 * bnoise(8192, r, 500, 3500, 9)[:ns(.14)] * env_ad(ns(.14), .002, .012), .455, 1.5)       # pat, back into the pocket
    return punch(y, 13, .06, fin=.004, fout=.09, hpf=60)


def marker():
    """Grease pencil: two quick strokes, a cross on the map."""
    r = rng(U + "marker")
    y = np.zeros(ns(.34))
    for t, d, g, f in ((.006, .085, 1.0, 1.0), (.135, .105, .9, .88)):
        n = ns(d)
        u = np.arange(n) / n
        grain = np.sort(r.uniform(0, d, int(d * 900)))
        k = np.zeros(n)
        np.add.at(k, (grain * SR).astype(int).clip(0, n - 1), r.uniform(.3, 1, len(grain)))
        s = conv(k, tick(ns(.004), r, 1400 * f, 7000 * f, .0008))[:n] + .5 * bnoise(8192, r, 1800 * f, 6500 * f, 9)[:n] * .6
        sk = svf_bp(white(n, r), (2100 + 900 * np.sin(np.pi * u)) * f, 7)
        add(y, (s / np.std(s) + .6 * sk / np.std(sk)) * np.sin(np.pi * u) ** .6, t, .22 * g)
        add(y, thump(ns(.05), 260 * f, 170 * f, .008, .010, .001) + .5 * tick(ns(.05), r, 800, 6000, .002), t, .55 * g)   # pencil lands on the board
    add(y, marimba(82, .8, r), .238, .55)
    return finish(y, fout=.08)


# ---------------------------------------------------------------- task cues
def tune(dur, unit, r, *parts):
    """parts = (kind, notation, transpose, gain, line kwargs)."""
    y = np.zeros(ns(dur))
    for kind, text, sh, g, kw in parts:
        nt = [(a, d, m + sh, x, s, l) for a, d, m, x, s, l in score(text, 0)]
        x, t0 = line(kind, nt, r, unit, **kw)
        add(y, x, t0 + .004, g)
    return y


def task_new():
    r = rng(U + "task_new")
    y = tune(1.25, .068, r, ("trumpet", "F4:2' F4:1' Bb4:6>", 0, .8, {}), ("trumpet", "D4:2' D4:1' F4:6>", 0, .5, {}))
    for t, v in ((.0, .7), (.136, .5), (.204, 1.0)):
        add(y, snare(v, r), .004 + t, .55)
    add(y, snare(.35, r), .178, .4)
    add(y, glock(82, .8, r), .208, .30)
    add(y, bassdrum(.8, r), .208, .5)
    return punch(y, 11, .06, fout=.45, hpf=40)


def task_done():
    r = rng(U + "task_done")
    y = tune(2.1, .072, r, ("trumpet", "D5:3' C#5:1' D5:2' F5:2' Bb5:9>", 0, .75, dict(vib=(5.5, .2))), ("trumpet", "Bb4:3' A4:1' Bb4:2' D5:2' F5:9>", 0, .5, {}),
             ("trombone", "F4:3' F4:1' F4:2' Bb4:2' D4:9>", 0, .5, {}))
    for i, v in enumerate((.9, 0, 0, .4, .7, .3, .6, .4)):
        if v:
            add(y, snare(v, r), .004 + i * .072, .45)
    add(y, roll(.50, .4, .9, r), .58, .40)
    add(y, snare(1.0, r), .58, .6)
    add(y, bassdrum(1.0, r), .58, .7)
    add(y, crash(.7, r, 1.6), .58, .35)
    for i, m in enumerate((82, 86, 89, 94)):
        add(y, glock(m, .8, r), .58 + i * .045, .26)
    add(y, brass("tuba", 34, .5, .9, r), .58, .6)
    return punch(y, 10.5, .06, fout=.6, hpf=40)


def task_fail():
    """Wah - wah - waaah."""
    r = rng(U + "task_fail")
    nt = score("Db4:3 C4:3 B3:9", 0)
    x, _ = line("trombone", nt, r, .105, glide=.05, vib=(5.6, .55), scoop=1.6)
    t = taxis(len(x)) / .105
    op = np.zeros(len(x))
    for a, d, *_r in nt:
        w = (t - a) / d
        op += np.where((w >= 0) & (w < 1), np.sin(np.pi * np.clip(w, 0, 1)) ** .7 * (1 + .25 * np.sin(TAU * 5.6 * .105 * (t - a)) * (d > 5) * w), 0)
    y = .30 * filt(x, lp(900, 1)) + 1.2 * svf_bp(x, 430 + 1200 * smooth_box(op, .03).clip(0, 1.3), 2.4)
    y = np.r_[y, np.zeros(ns(.30))]
    add(y, brass("tuba", 35, .22, .9, r, True), .632, .7)
    add(y, bassdrum(.8, r), .632, .5)
    return punch(y, 10, .06, fout=.25, hpf=40)


def heat_up():
    """They send more: timpani roll and strings creep up a semitone, muted brass stings."""
    r = rng(U + "heat_up")
    dur = 2.3
    y = np.zeros(ns(dur))
    k = 26
    for i in range(k):
        u = i / k
        add(y, timpani(41 if u < .5 else 42, .35 + .5 * u, r), .004 + 1.15 * u, .35 + .5 * u)
    add(y, tremolo((53, 56, 59), .58, r, .15, .5, 12), 0, 1.0)
    add(y, tremolo((54, 57, 60), .60, r, .5, 1.0, 13), .575, 1.0)
    for m in (54, 60, 65):
        add(y, brass("muted", m, .42, 1.0, r), 1.165, .50)
        add(y, brass("trombone", m - 12, .42, 1.0, r), 1.165, .45)
    add(y, bassdrum(1.0, r), 1.165, .9)
    add(y, timpani(42, 1.0, r), 1.165, 1.0)
    add(y, snare(1.0, r, .8), 1.165, .5)
    return punch(y, 10.5, .06, fin=.004, fout=.7, hpf=36)


def radio_beep():
    r = rng(U + "radio_beep")
    n = ns(.26)
    t = taxis(n)
    y = np.sin(TAU * 1180 * t) * env_pts(n, [(0, 0), (.012, 0), (.016, 1), (.082, 1), (.088, 0)]) + np.sin(TAU * 1570 * t) * env_pts(n, [(0, 0), (.098, 0), (.102, 1), (.180, 1), (.188, 0)])
    y = filt(drive(y, 1.6, .1), hp(500), lp(3400, 3))
    nz = filt(white(n, r), hp(600), lp(3200, 3))
    y += .06 * nz / np.std(nz) * env_pts(n, [(0, 0), (.004, 1), (.20, 1), (.25, 0)])
    for a in (.004, .205):
        add(y, tick(ns(.02), r, 1000, 4500, .0012), a, .25)
    return finish(y, fout=.03)


# ---------------------------------------------------------------- the player's body
def heartbeat():
    r = rng(U + "heartbeat_loop")
    beat = 31500                                                                                # 84 bpm, four beats
    y = np.zeros(4 * beat)
    for i in range(4):
        g = r.uniform(.94, 1.04)
        for dt, f0, f1, tau, a in ((.030, 82, 44, .055, 1.0), (.052, 118, 70, .025, .35), (.318, 104, 62, .036, .62), (.334, 150, 96, .018, .22)):
            addc(y, thump(ns(.4), f0 * r.uniform(.98, 1.02), f1, .025, tau, .006), i * beat / SR + dt, a * g)
        m = ns(.45)
        addc(y, bnoise(ns(1.0), r, 60, 260, 12)[:m] * env_pts(m, [(0, 0), (.06, 1), (.20, .5), (.44, 0)], .02), i * beat / SR + .05, .07)     # blood rushing by
    y = cdrive(y / np.abs(y).max(), 2.2, .18)
    return finish_loop(cfilt(y, lp(520, 2), peak(190, 5, .9)), -17, hpf=28)


def tinnitus():
    r = rng(U + "tinnitus")
    n = ns(6.0)
    t = taxis(n)
    y = np.zeros(n)
    for f, a, tau in ((3790, 1.0, 1.9), (3803, .55, 1.9), (5230, .42, 1.3), (6680, .28, 1.0), (2520, .16, .8)):
        y += a * np.sin(TAU * f * t * (1 + 0 * t) + .5 * lfo(n, r, .8, periodic=False) + r.uniform(0, 6)) * np.exp(-t / tau)
    nz = bnoise(n, r, 3300, 4500, 24)
    y += .16 * nz * np.exp(-t / 1.4)
    y += .9 * bnoise(n, r, 35, 170, 12) * np.exp(-t / .35)                                       # stunned ears, pressure still in the head
    y *= np.minimum(1, t / .030) * np.cos(.5 * np.pi * np.clip(t / 6.0, 0, 1)) ** 1.2
    return finish(y, fin=.02, fout=1.0)


def breath(dur, r, inn, f=1.0, g=1.0, shape=(.35, .55)):
    """Air through an open mouth: turbulent noise in moving resonances; inhaling sits higher and hisses more."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    x = filt(white(n, r), hp(250, 1))
    tr = (.92 + .22 * u) if inn else (1.12 - .30 * u)
    form = ((640, 5, 1.0), (1720, 7, .85), (3000, 8, .50), (4600, 5, .30)) if inn else ((560, 4, 1.0), (1280, 6, .75), (2550, 7, .38), (3900, 5, .16))
    y = sum(a * (lambda z: z / np.std(z))(svf_bp(x, fr * f * tr, q)) for fr, q, a in form)
    y += (.35 if inn else .14) * bnoise(max(n, 4096), r, 2500, 9000, 6)[:n]
    e = np.clip(u / shape[0], 0, 1) ** 1.3 * np.clip((1 - u) / shape[1], 0, 1) ** (1.1 if inn else 1.5)
    return y * e * g * (1 + .16 * lfo(n, r, 14, periodic=False)) / 2


def breath_loop():
    r = rng(U + "breath_loop")
    period = ns(1.12)
    y = np.zeros(4 * period)
    for i in range(4):
        t = i * period / SR
        addc(y, breath(.46, r, True, r.uniform(.97, 1.04), r.uniform(.60, .72)), t + .02 + r.uniform(-.015, .015))
        addc(y, breath(.60, r, False, r.uniform(.95, 1.03), r.uniform(.92, 1.05), (.16, .75)), t + .50 + r.uniform(-.015, .015))
        m = ns(.42)                                                                                # a tired little "huh" in the voice
        f0 = np.linspace(158, 118, m) * r.uniform(.95, 1.05)
        v = harmonics(f0, env_pts(m, [(0, 0), (.05, 1), (.16, .6), (.40, 0)], .02), BODY["horn"], r, .3)
        addc(y, filt(v, peak(560, 8, 2), lp(1500, 2)), t + .52, .16)
    return finish_loop(y, -21, hpf=60)


def breath_hold():
    r = rng(U + "breath_hold")
    y = place(.62, (.004, breath(.50, r, True, 1.06, 1.0, (.55, .12)), 1.0))
    n = ns(.05)
    add(y, .8 * tick(n, r, 500, 3500, .003) + .7 * thump(n, 240, 150, .008, .010, .001), .488, .55)     # mouth shuts
    return finish(y, fin=.01, fout=.06, hpf=60)


def breath_release():
    r = rng(U + "breath_release")
    n = ns(1.15)
    y = place(1.15, (.010, breath(1.10, r, False, 1.05, 1.0, (.05, .92)), 1.0))
    ph = bnoise(n, r, 700, 6500, 6) * env_ad(n, .010, .10)                                          # "pff" off the lips
    fl = (1 + .7 * np.sin(TAU * np.cumsum(np.linspace(46, 20, n)) / SR)) * np.exp(-taxis(n) / .16)
    return finish(y + .30 * ph * (.5 + .5 * fl), fin=.004, fout=.30, hpf=60)


def low_ammo():
    """Hollow magazine: two thin spring-metal ticks."""
    r = rng(U + "low_ammo")
    y = np.zeros(ns(.36))
    for t, f, g in ((.002, 1.0, 1.0), (.105, .89, .8)):
        n = ns(.22)
        s = modes(n, np.array([2280, 3420, 5130, 7350]) * f, np.array([.11, .080, .05, .03]), np.array([1, .8, .5, .3]), r, .0002) + .8 * tick(n, r, 2500, 10000, .0008) + .35 * thump(n, 620 * f, 520 * f, .005, .014, .001)
        add(y, s, t, g)
    return finish(y, fout=.10)


def spawn():
    """Plop - a blob arrives."""
    r = rng(U + "spawn")
    y = .55 * place(.9, (0, whoosh(.34, r, 300, 1800, 900, 1.2, .8), 1))
    add(y, bubble(ns(.25), r, 330, .040, 1.6, 0, .004), .28, 1.5)
    add(y, squish(ns(.3), r, 480, 1150, .14, 2.2, 0, .5), .285, .9)
    add(y, thump(ns(.3), 170, 85, .02, .035, .003), .285, .9)
    for i, m in enumerate((77, 82, 86)):
        add(y, marimba(m, .8, r), .37 + i * .062, .45)
        add(y, glock(m + 12, .5, r), .37 + i * .062, .08)
    return punch(y, 12, .06, fin=.004, fout=.22, hpf=40)


SOUNDS = dict(click=click, hover=hover, back=back, error=error, wheel_open=wheel_open, wheel_tick=wheel_tick, wheel_select=wheel_select, map_open=map_open, map_close=map_close, marker=marker,
              task_new=task_new, task_done=task_done, task_fail=task_fail, heat_up=heat_up, radio_beep=radio_beep, heartbeat_loop=heartbeat, tinnitus=tinnitus, breath_loop=breath_loop,
              breath_hold=breath_hold, breath_release=breath_release, low_ammo=low_ammo, spawn=spawn)
