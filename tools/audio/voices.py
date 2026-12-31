"""voices/ - blob gibberish. Phrases are invented syllables only (notation: voicebox.py); three speakers a / b / c."""
import zlib
import numpy as np
from dsp import *
from voicebox import speak, raspberry, SPEAKER

# Emotion = how the synthesiser performs: pitch shift and contour (semitones), effort, tempo ...
STYLE = {
    "alert": dict(rate=1.12, effort=.52, shift=2.5, contour=((0, -1), (.5, 1), (1, 3)), accent=2.0, final=1.25, breath=1.3),
    "contact": dict(rate=1.16, effort=.98, shift=7.0, contour=((0, 0), (.45, 2.5), (.8, 4.5), (1, 5.0)), accent=3.0, final=1.25, rough=.26, breath=1.5),
    "hurt": dict(rate=1.15, effort=.92, shift=6.0, contour=((0, 0), (1, 0)), accent=1.0, final=1.0, rough=.30, breath=2.0),
    "death": dict(rate=.95, effort=.80, shift=5.0, contour=((0, 2), (.3, 1), (1, -5)), accent=1.0, final=1.2, rough=.12, vib=(6.2, 1.9, .25), breath=2.0, wob=.05),
    "suppressed": dict(rate=1.50, effort=.55, shift=5.5, contour=((0, 1), (.5, 2.5), (1, 1)), accent=1.5, final=1.15, breath=5.0, tremor=(9.5, .75, .40), jump=1.3, whisper=.12),
    "reload": dict(rate=1.22, effort=.72, shift=3.5, contour=((0, 2), (.4, 3), (1, -2)), accent=3.0, final=1.1, rough=.06),
    "grenade": dict(rate=1.18, effort=1.0, shift=8.0, contour=((0, 1), (.35, 4), (.55, 4), (1, -5)), accent=2.5, final=1.0, rough=.30, vib=(7.0, .8, .4), breath=1.6),
    "move": dict(rate=1.25, effort=.78, shift=4.0, contour=((0, 0), (.6, 2), (1, 0)), accent=3.5, final=.95, rough=.08),
    "idle": dict(rate=.86, effort=.24, shift=-2.0, contour=((0, 1.5), (.4, 0), (1, -4)), accent=1.8, final=1.5, nasal=.30, closed=.45, creak=.5, breath=1.2),
    "laugh": dict(rate=1.35, effort=.55, shift=4.0, contour=((0, 0), (1, 0)), accent=.8, final=1.0, breath=3.0),
    "yes": dict(rate=1.15, effort=.50, shift=1.5, contour=((0, -1), (1, 1)), accent=2.0, final=1.05),
    "no": dict(rate=1.0, effort=.46, shift=0.5, contour=((0, 2), (1, -2)), accent=1.5, final=1.25, nasal=.15),
    "celebrate": dict(rate=1.05, effort=.92, shift=5.5, contour=((0, 0), (1, 1)), accent=2.0, final=1.0, vib=(6.5, 1.0, .6), breath=1.6, wob=.04),
    "radio": dict(rate=1.22, effort=.58, shift=1.5, contour=((0, 2), (.5, .5), (1, -3)), accent=2.4, final=1.15),
}
# crest target (dB, peak vs loudest 60 ms): evens out the loudness of the variants
CREST = dict(alert=8.5, contact=7, hurt=7, death=7.5, suppressed=8.5, reload=8, grenade=7, move=8, idle=9.5, laugh=8.5, yes=8.5, no=9, celebrate=7.5)

# energy above 1 kHz relative to the whole (dB): dark vowels get a presence shelf so that every line survives gunfire and small speakers
BRIGHT = dict(alert=-11, contact=-7, hurt=-8, death=-8, suppressed=-10, reload=-10, grenade=-7.5, move=-9, idle=-17, laugh=-9, yes=-11, no=-13, celebrate=-9)

PHRASES = {
    "a": {
        "alert": ["'wi:-nu/3>10", "?'I-bli , 'mu/2>10", "'pwi-da-'lii/3>10", "?'E: 'gwi-no/2>9"],
        "contact": ["'zi-bli 'zi-bli-'daa:", "'pEk-nu 'wi-du-'gii:", "'bwi-ta 'bwi-ta 'gloi:", "?'i-ga 'lEm-bi-'doo:"],
        "hurt": ["?'ii:p/9>1", "'bwii:-gu/6>-4", "?'E:-kli/8>1", "'gjii:/9>-5"],
        "suppressed": ["wi-wi-wi 'bi-da 'bi-da-lu", "?i-'bi-bi-bi , 'nu-li 'nu-li", "'mi-mi mu-mu 'dwi:-du"],
        "reload": ["'plI-ka 'bli-du", "'tI-kli-'mo-wi"],
        "grenade": ["'gli-bo 'bwii::-daa/4>-9", "'zwi-zwi 'pwuu::m/5>-8"],
        "move": ["'hwi-pa 'hwi-pa-lo", "'li-gu 'li-gu-'wi", "'mi-do 'bla-ni-'do"],
        "idle": ["mi-lu 'ni-no .. 'mwi-mu-lu", "M:/0 M/4 M/7 M::/5>4 , M/2 M:/0", "'hH:: , 'mwu-li-nu", "'blu-mi-na 'nu-mi , 'bwi-ni", "?a::-wuu::/7>-6 .. 'mja-mja"],
        "laugh": ["'hi/6 'hi/5 'hi/4 hi/2 hi/1 hi/-1", "'bwi:/2>6 .. 'hi/8 'hi/6 hi/4 'hi/7 hi/3 hi/0"],
        "yes": ["'mi-ba/2>7", "'ji-bu/6>2", "'pwI-da/3>6"],
        "no": ["'nwu-nwu/2>-5", "'mi:-bO/0>-6"],
        "celebrate": ["'wi:-'juu::/1>11", "'bli-bla-'blii::/3>10"]},
    "b": {
        "alert": ["'hM , 'wub-lo/3>9", "?'u:-gwi/2>9", "'do-bu , 'na-wii/3>9", "'gwO-nu 'bI/3>8"],
        "contact": ["'dag-nu 'gwa-ba-'duu:", "'bOr-ga 'bOr-ga-'zii:", "'gra-du 'lEn-ga-'taa:", "'wag-na 'wag-na-'moi:"],
        "hurt": ["?'aa:g/8>-5", "?'uu:f/5>-6", "'gnaa:/8>-4", "'bO:-wo/6>-5"],
        "suppressed": ["wu-wu-wa 'bE-du 'bE-du-na", "?o-blo-blo-'blo 'lu-mi-ni", "'na-na mu-mu , 'gwE:-bu"],
        "reload": ["'klO-ga 'num-du-lo", "'rE-glo 'pli-mo-du"],
        "grenade": ["'gra-bo-'daa::/4>-9", "'blE-bi 'gwoo::m/5>-9"],
        "move": ["'hwa-nu 'hwa-nu-'bu", "'gO-nu 'gO-nu-da", "'lE-gu 'na-bo-'lu"],
        "idle": ["mwu-lo 'na-nu .. 'mwo-mu-lo", "M:/0 M:/3 M/5 M:/3 M::/-2>-3", "'hH:: , 'bwo-lu-mu", "'blo-mu-na 'lu-mo-na , 'gwu", "?a::-wOO::/6>-8 .. 'mjo-mjo-mu"],
        "laugh": ["'hE/6 'hE/5 'hE/3 hE/1 hE/0 hE/-2", "'bwa:/2>5 .. 'ha/6 'ha/4 ha/2 'ha/4 ha/0"],
        "yes": ["'mO-ba/2>6", "'wE-lu/5>1", "'dwa-bo/3>6"],
        "no": ["'nwO-bo/2>-5", "'mu:-wu/0>-7"],
        "celebrate": ["'bwi-da-'bwuu::/2>10", "'jO-blu 'lo-lo-'luu::/2>9"]},
    "c": {
        "alert": ["'hM: 'bOl-du/2>8", "?'o: , 'gru-ma/3>8", "'mub-du 'woo/2>9", "'dwO-ga-'nuu/2>8"],
        "contact": ["'grO-ba 'dum-ga-'raa:", "'bOd-ga , 'bOd-ga 'huu:", "'vrO-nu 'gal-da-'boo:", "'dwa-gu 'rOn-ba-'gaa:"],
        "hurt": ["'gOO:/6>-7", "?'uu:mf/4>-6", "'baa:/8>-5", "?'o:-wa/5>-6"],
        "suppressed": ["hu-hu 'bO-du 'bO-du-mo", "?u-blu-blu-'blu 'gra-mo-na", "'mo-mo mu-mu , 'dwO:-bu"],
        "reload": ["'grO-ga 'nUm-do-lu", "'mOg-da 'klu-mo"],
        "grenade": ["'grO-bu-'doo::/4>-9", "'mO-ga 'braa::m/5>-9"],
        "move": ["'dwO-lu 'dwO-lu-'gu", "'dO-mu 'dO-mu-ga", "'brO-ga 'lu-bo-'da"],
        "idle": ["mo-lu 'nO-gu .. 'mwo-gu-lo", "M:/0 M/2 M:/3 M/2 M::/0>-5", "'hH:: , 'gwo-lo-mu", "'blo-gu-na 'mu-do-na , 'wuu", "?a::-woo::/6>-9 .. 'mjo-mjo-mu"],
        "laugh": ["'ho/4 'ho/3 'ho/2 ho/1 ho/0 ho/-2", "'hu/0 hu/2 .. 'hO/6 'hO/4 hO/2 hO/0"],
        "yes": ["'gO-bu/2>6", "'mUm-ba/5>0", "'bwO-do/3>6"],
        "no": ["'gnO-wu/2>-5", "'bu:-nu/0>-6"],
        "celebrate": ["'bO-lu-'woo::/1>9", "'hOb-nu 'gla-ga-'duu::/2>8"]}}

TWEAK = {  # (emotion, variant) -> style overrides
    ("idle", 2): dict(rate=.95, contour=((0, 0), (1, 0)), accent=0, creak=0, final=1.2, vib=(5.2, .35, .3), closed=.2, shift=0),        # hums a tune
    ("idle", 3): dict(rate=.80, breath=2.0),                                                                                            # sighs
    ("idle", 5): dict(rate=.72, effort=.42, closed=.0, nasal=.1, creak=.7, breath=3.0, accent=0, contour=((0, 0), (.6, 0), (1, -2))),   # yawns, smacks its lips
    ("contact", 2): dict(rate=1.28, contour=((0, 1), (.5, 1), (1, 6))), ("contact", 3): dict(contour=((0, 3), (.4, 0), (1, 5.5)), shift=6),
    ("contact", 4): dict(rate=1.10, contour=((0, 0), (.3, 4), (.7, 2), (1, 4))),
    ("alert", 3): dict(rate=1.0), ("alert", 4): dict(effort=.62, shift=3.5), ("hurt", 2): dict(effort=.8, shift=5), ("hurt", 4): dict(shift=7, rough=.15),
    ("suppressed", 2): dict(tremor=(11.5, .9, .5), shift=7), ("suppressed", 3): dict(tremor=(8.0, .7, .35), shift=4.5, rate=1.4),
    ("move", 2): dict(rate=1.35), ("move", 3): dict(contour=((0, 3), (1, -1)))}


def say(sp, emo, v, text=None, **over):
    st = dict(STYLE[emo], **TWEAK.get((emo, v), {}))
    st.update(over)
    name = "voices/%s_%s_%d" % (sp, emo, v)
    return speak(text or PHRASES[sp][emo][v - 1], sp, zlib.crc32(name.encode()), **st)[0]


# ---------------------------------------------------------------- dying comically
def deflate(r, dur, f0, f1, scale):
    """A balloon with a loose neck: rubber reed squealing down, air hissing, stuttering towards the end."""
    n = ns(dur)
    u = np.linspace(0, 1, n)
    f = f0 * (f1 / f0) ** (u ** 1.25) * (1 + .045 * np.sin(TAU * np.cumsum(9.5 - 4 * u) / SR) * (.3 + u)) * (1 + .03 * lfo(n, r, 18, periodic=False))
    ph = TAU * np.cumsum(f) / SR
    y = np.tanh(2.2 * np.sin(ph) + .7 * np.sin(2 * ph + .5)) + .25 * np.sin(3 * ph)
    y = filt(y, peak(1300 * scale, 6, 1.6), lp(4800, 2))
    chop = np.clip(1.2 - u * 1.1 + .9 * np.sin(TAU * np.cumsum(15 - 7 * u) / SR) * u, 0, 1)
    air_ = bnoise(n, r, 900, 5200, 9) * .16
    return (y * .5 + air_) * chop * np.minimum(1, u * 30) * (1 - u) ** .35


def blubs(r, times, f, scale):
    y = np.zeros(ns(max(times) + .2))
    for k, t in enumerate(times):
        add(y, bubble(ns(.12), r, f * scale * r.uniform(.8, 1.25), .020 * r.uniform(.8, 1.3), 1.1, 0, .003), t, .9 ** k)
    return y


def rasp(r, sp, dur, slow=.45):
    n = ns(dur)
    s, _ = raspberry(n, r, {"a": 30, "b": 25, "c": 19}[sp], SPEAKER[sp]["scale"], slow)
    return s / (np.abs(s).max() + 1e-9)


def death(sp, v):
    r = rng("voices/%s_death_%d" % (sp, v))
    sc = SPEAKER[sp]["scale"]
    vow = {"a": ("wii", "wE", "ji"), "b": ("waa", "wO", "bwa"), "c": ("wOO", "wo", "grO")}[sp]
    if v == 1:                                                                  # long falling wail that ends in the mud
        y = say(sp, "death", 1, "'%s::-uu::" % vow[0], rate=.92, contour=((0, 1), (.14, 11), (.34, 9), (.62, 1), (1, -13)))
        y = np.r_[y, np.zeros(ns(.30))]
        add(y, blubs(r, (0, .085, .20), 520, sc), len(y) / SR - .36, .30)
    elif v == 2:                                                                # wail breaks into a raspberry
        y = say(sp, "death", 2, "'%s:/6>9 ?'%s::/6>-8" % (vow[1], vow[0]), rate=1.05, vib=(7.0, 1.5, .4))
        q = rasp(r, sp, .72)
        z = np.zeros(len(y) + len(q) - ns(.07))
        add(z, y, 0)
        y = add(z, q, len(y) / SR - .07, .75)
    elif v == 3:                                                                # yelp, then the air goes out
        a = say(sp, "death", 3, "'%s:/8>3" % vow[2], rate=1.2, vib=(0, 0, 0), effort=.95)
        b = deflate(r, 1.25, 1150 * sc ** .8, 230 * sc ** .8, sc)
        q = rasp(r, sp, .34, .3)
        y = np.zeros(len(a) + len(b) + len(q))
        add(y, a, 0)
        add(y, b / np.abs(b).max(), len(a) / SR - .05, .72)
        add(y, q, (len(a) + len(b)) / SR - .10, .50)
        y = y[:-ns(.10)]
    else:                                                                       # theatrical: gasp, last words, flop
        t = {"a": "'hE/6 .. 'bli:-no/3>-1 .. 'mwii::/2>-12", "b": "'hE/6 .. 'blO:-na/3>-1 .. 'mwaa::/2>-12", "c": "'hO/5 .. 'gro:-ma/3>-1 .. 'mwoo::/2>-11"}[sp]
        y = say(sp, "death", 4, t, rate=1.0, shift=2, effort=.55, breath=4.0, vib=(5.0, 1.2, .5), creak=.6)
        n = len(y)
        y = np.r_[y, np.zeros(ns(.22))]
        add(y, squish(ns(.25), r, 620, 260, .15, 2.0, 0, .5) + .8 * thump(ns(.25), 150, 70, .012, .03, .002), n / SR - .03, .5)
    return y


# ---------------------------------------------------------------- radio
RADIO = ["'bOr-nu 'lE-mu , 'na-gwi-lo 'dE-bu", "'gwE-lo , 'gwE-lo .. 'pru-ga 'ni-mo-ba", "'dub-nu 'wi-ga-na 'mO-ru", "'klo-ma-du , 'zi-bu 'zi-bu-ra", "'wO-du .. 'blE-ga 'nu-li-mo , 'dwi",
         "'mE-gla 'bO-nu-da .. 'gwi", "'ra-bo-li 'du-ga , 'lu-ga-'mi-no-ba", "'hwE-lu 'gO-bri , 'gO-bri 'ti-mo"]


def radio(v):
    """Hand-held radio: squelch opens, narrow distorted speech over hiss, roger pip on some, squelch tail."""
    r = rng("voices/radio_%d" % v)
    y, _ = speak(RADIO[v - 1], "b", zlib.crc32(b"radio%d" % v), **dict(STYLE["radio"], rate=[1.22, 1.3, 1.1, 1.4, 1.2, 1.15, 1.45, 1.25][v - 1], shift=[1, 3, -2, 5, 0, -3, 2, 4][v - 1],
                                                                             effort=[.55, .7, .45, .85, .6, .4, .65, .75][v - 1]))
    pre, post = .13, [.24, .20, .30, .20, .26, .32, .20, .24][v - 1]
    n = ns(pre) + len(y) + ns(post)
    x = add(np.zeros(n), y, pre)
    x = filt(x, hp(420, 3), lp(2900, 4), peak(1500, 7, .8))
    g = np.sqrt(filt(np.r_[x ** 2, np.zeros(ns(.02))], lp(12, 1))[ns(.012):][:n].clip(0) + 1e-9)     # the set's automatic gain
    x = x / (g + .12 * g.max())
    x = drive(x / np.percentile(np.abs(x), 99.5), 1.8, .10)
    drop = np.clip(1.25 + 1.0 * lfo(n, r, 5, periodic=False), 0, 1)                # fading reception
    nz = filt(white(n, r), hp(500, 2), lp(3400, 3))
    nz /= np.std(nz)
    t = taxis(n)
    end = pre + len(y) / SR
    hiss = np.where(t < pre * .55, .15, .012) + .045 * (1 - drop)
    hiss = np.where(t > end + .03, .15 * np.clip((n / SR - t) / .05, 0, 1), hiss)
    x = x * (.55 + .45 * drop) * .80 + nz * smooth_box(hiss, .006)
    for tt in (.002, pre * .55, end + .03):
        add(x, tick(ns(.02), r, 900, 5000, .0015), tt, .30)
    if v in (2, 5, 7):                                                             # roger pip
        m = ns(.075)
        add(x, np.sin(TAU * [0, 0, 1420, 0, 0, 1760, 0, 1180][v] * taxis(m)) * env_pts(m, [(0, 0), (.004, 1), (.07, 1), (.075, 0)]), end - .055, .38)
    x = filt(x, hp(380, 2), lp(3600, 3))
    return punch(x, 9.5, .06, fin=.001, fout=.03, hpf=120)


def brighten(y, want):
    s = np.abs(np.fft.rfft(y)) ** 2
    have = 10 * np.log10(s[int(1000 * len(y) / SR):].sum() / s.sum())
    return filt(y, lowshelf(170, -3), highshelf(1050, min(12.0, want - have))) if have < want else y


def one(sp, emo, v):
    y = brighten(death(sp, v) if emo == "death" else say(sp, emo, v), BRIGHT[emo])
    return punch(y, CREST[emo], .06, fin=.003, fout=.03, hpf=60)


COUNT = dict(alert=4, contact=4, hurt=4, death=4, suppressed=3, reload=2, grenade=2, move=3, idle=5, laugh=2, yes=3, no=2, celebrate=2)
SOUNDS = {}
for _s in "abc":
    for _e, _k in COUNT.items():
        for _v in range(1, _k + 1):
            SOUNDS["%s_%s_%d" % (_s, _e, _v)] = lambda s=_s, e=_e, v=_v: one(s, e, v)
for _v in range(1, 9):
    SOUNDS["radio_%d" % _v] = lambda v=_v: radio(v)
