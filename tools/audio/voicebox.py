"""Blob voice: a small Klatt-style formant synthesiser that speaks invented syllables.

Glottal pulses (KLGLOTT88 shape, jitter / shimmer / roughness, breath noise in the open phase) run through a cascade of
eight moving formants plus a nasal pole-zero pair; bursts and fricatives are added in parallel.

Notation of a phrase (see voices.py):   'dag-ga 'gwa-ba 'duu:/0>5 , mm
  '      stressed syllable            - or space   next syllable (space = tiny gap)       ,  ..   short / long pause
  :  ::  lengthen the nucleus         /3  /0>5     pitch of this syllable in semitones, or a glide
  vowels a A E e i I o O u U y @ (doubling = long or diphthong), M Q = hummed m / n, H = whispered sigh, B = lip-trill raspberry
  consonants b d g p t k m n N(ng) l r w j h z s S(sh) Z f v x(throat) C(ch) J(dj) ?(glottal stop)
"""
import re
import numpy as np
from scipy import signal
from dsp import *

#        F1   F2    F3    of an average adult, scaled per speaker
VOWEL = {"i": (290, 2250, 2950), "I": (400, 1950, 2600), "e": (510, 1850, 2520), "E": (670, 1700, 2420), "a": (760, 1320, 2480), "A": (710, 1080, 2450),
         "O": (590, 890, 2450), "o": (460, 830, 2400), "U": (440, 1040, 2260), "u": (320, 790, 2250), "y": (300, 1780, 2250), "@": (510, 1420, 2450),
         "H": (560, 1500, 2500)}
HI = (3500, 4350, 5300, 6300, 7300)                                    # F4..F8 keep the top octave alive
LOCUS = {"lab": (240, 880, 2250), "alv": (290, 1760, 2680), "pal": (270, 2080, 2850), "vel": (270, None, 2350)}
#        place  class   duration
CONS = {"b": ("lab", "stop", .062), "d": ("alv", "stop", .055), "g": ("vel", "stop", .062), "p": ("lab", "vless", .066), "t": ("alv", "vless", .060), "k": ("vel", "vless", .062),
        "m": ("lab", "nas", .070), "n": ("alv", "nas", .062), "N": ("vel", "nas", .070), "l": ((340, 1130, 2700), "app", .060), "r": ((330, 1130, 1580), "app", .066),
        "w": ((300, 640, 2250), "app", .064), "j": ((270, 2230, 3050), "app", .058), "h": (None, "asp", .068), "?": (None, "glot", .052),
        "s": ("alv", "fric", .098), "S": ("pal", "fric", .104), "z": ("alv", "vfric", .074), "Z": ("pal", "vfric", .078), "f": ("lab", "fric", .090), "v": ("lab", "vfric", .062),
        "x": ("vel", "fric", .090)}
FRIC = {"s": ([(1500, -34), (3500, -12), (5600, 0), (8500, -1), (12000, -9), (17000, -24)], .50), "S": ([(900, -30), (1900, -8), (2900, 0), (4600, -3), (8000, -13), (15000, -30)], .55),
        "f": ([(400, -14), (1500, -6), (5000, -2), (8000, 0), (12000, -8), (17000, -20)], .20), "x": ([(500, -16), (1100, -2), (1700, 0), (3000, -8), (6000, -18), (12000, -32)], .42)}
FRIC["z"], FRIC["Z"], FRIC["v"] = (FRIC["s"][0], .28), (FRIC["S"][0], .32), (FRIC["f"][0], .12)
BURST = {"lab": [(150, -4), (500, 0), (1300, -5), (3000, -14), (9000, -26)], "alv": [(700, -20), (2200, -8), (3800, 0), (5500, -2), (9000, -10), (15000, -24)],
         "vel": [(500, -16), (1100, -3), (1900, 0), (2800, -5), (5000, -15), (11000, -28)]}

SYL = re.compile(r"^(')?([bdgptkmnNlrwjhzsSZfvxCJ?]*)([aAEeiIoOuUy@MQHB]+)(:*)([bdgptkmnNlrwjzsSZfvxCJ?]*)(?:/(-?\d+(?:\.\d+)?)(?:>(-?\d+(?:\.\d+)?))?)?$")

SPEAKER = {"a": dict(f0=292.0, scale=1.40, range=.80, jit=.008, shim=.05, rough=.0, oq=.56, breath=.030, wet=.20),
           "b": dict(f0=178.0, scale=1.15, range=1.0, jit=.009, shim=.06, rough=.04, oq=.56, breath=.024, wet=.16),
           "c": dict(f0=94.0, scale=.90, range=1.05, jit=.012, shim=.08, rough=.12, oq=.44, breath=.022, wet=.13)}


def parse(text):
    """-> list of ('pause', seconds) and syllable dicts."""
    out = []
    for word in text.split():
        if word == ",":
            out.append(("pause", .11))
        elif word == "..":
            out.append(("pause", .24))
        else:
            for i, s in enumerate(re.split(r"(?<![/>])-", word)):
                m = SYL.match(s.replace("?'", "'?"))
                if not m:
                    raise ValueError("bad syllable %r in %r" % (s, text))
                st, on, nu, ln, co, p0, p1 = m.groups()
                exp = lambda c: c.replace("C", "tS").replace("J", "dZ")
                out.append(dict(stress=bool(st), onset=exp(on), nuc=nu, long=len(ln), coda=exp(co), word=i == 0,
                                pitch=None if p0 is None else (float(p0), float(p1 if p1 is not None else p0))))
    return out


def speak(text, speaker, seed, rate=1.0, effort=.5, shift=0.0, contour=((0, 0), (1, 0)), accent=2.5, breath=1.0, rough=0.0, nasal=0.0, tremor=(0, 0, 0),
          vib=(0, 0, 0), final=1.45, creak=0.0, closed=0.0, tail=.05, level=None, whisper=0.0, jump=0.0, wob=.012):
    """Synthesise a phrase. effort 0 mumble .. 1 shout; shift / contour / accent in semitones; tremor = (Hz, semitones, level share);
    vib = (Hz, semitones, onset share): vibrato growing after `onset`; closed = half-shut mouth 0..1; level = [(share, gain)];
    jump = random pitch jumps per syllable; wob = jelly wobble of the formants."""
    sp = SPEAKER[speaker]
    r = np.random.default_rng([SEED, seed])
    syl = parse(text)
    k = 1.0 / rate
    seg = []                                                            # (kind, symbol, duration, syllable index, stressed)
    last = max(i for i, s in enumerate(syl) if isinstance(s, dict))
    prev = None
    for i, s in enumerate(syl):
        if isinstance(s, tuple):
            seg.append(("pause", "_", s[1] * k ** .5, i, False))
            prev = None
            continue
        if s["word"] and prev is not None and i:
            seg.append(("gap", "_", .012 * k, i, False))
        for c in s["onset"]:
            seg.append(("c", c, CONS[c][2] * k ** .8 * r.uniform(.88, 1.12) * (.8 if len(s["onset"]) > 1 else 1), i, s["stress"]))
        d = (.135 if s["stress"] else .088) * k * r.uniform(.92, 1.08) * (1 + .95 * s["long"]) * (1.25 if len(s["nuc"]) > 1 else 1)
        if i == last:
            d *= final
        if s["nuc"][0] in "MQHB":
            d = max(d, .15 * k * (1 + .8 * s["long"]))
        seg.append(("v", s["nuc"], d, i, s["stress"]))
        for c in s["coda"]:
            seg.append(("c", c, CONS[c][2] * k ** .8 * r.uniform(.9, 1.1), i, s["stress"]))
        prev = s
    lead = .012
    total = lead + sum(g[2] for g in seg) + tail
    FR = 44                                                             # one control frame = 44 samples = 1 ms
    nf = int(np.ceil(total * SR / FR)) + 1
    n = nf * FR
    tf = np.arange(nf) * FR / SR
    kn = {q: [] for q in ("f1", "f2", "f3", "av", "ah", "nas", "b1")}
    fr_parts, bursts, trills = [], [], []
    vow = {}
    for i, s in enumerate(syl):
        if isinstance(s, dict):
            nu = [c for c in s["nuc"] if c in VOWEL]
            vow[i] = (VOWEL[nu[0]], VOWEL[nu[-1]]) if nu else (VOWEL["U"], VOWEL["U"])

    def cons_target(c, i, at_start=False):
        pl = CONS[c][0]
        v = vow[i][1 if at_start else 0]
        if pl is None:
            return v
        if isinstance(pl, tuple):
            return pl
        L = LOCUS[pl]
        f2 = L[1] if L[1] else .72 * v[1] + 560
        # partial coarticulation: the locus leans towards the vowel
        return (L[0], .72 * f2 + .28 * v[1], .75 * L[2] + .25 * v[2])
    t = lead
    put = lambda q, tt, v: kn[q].append((tt, v))
    for q, v in (("av", 0), ("ah", 0), ("nas", nasal), ("b1", 1.0)):
        put(q, 0, v)
    first_v = vow[min(vow)][0]
    for q, v in zip(("f1", "f2", "f3"), first_v):
        put(q, 0, v)
    nuc_t = {}
    for j, (kind, c, d, i, st) in enumerate(seg):
        e = t + d
        nxt = seg[j + 1] if j + 1 < len(seg) else ("pause", "_", .05, i, False)
        if kind in ("pause", "gap"):
            if kind == "pause":
                put("av", t + .012, 0)
                put("av", e - .010, 0)
                put("ah", t + .02, .10 * breath)
                put("ah", e - .02, 0)
        elif kind == "v":
            nuc_t[i] = (t, e)
            a = 1.0 if st else .66
            if c[0] in "MQ":
                L = LOCUS["lab" if c[0] == "M" else "alv"]
                for q, v in zip(("f1", "f2", "f3"), (270, .5 * L[1] + 500, L[2])):
                    put(q, t + .03, v)
                    put(q, e - .02, v)
                put("av", t + .03, .62 * a)
                put("av", e - .035, .55 * a)
                put("nas", t + .01, 1)
                put("nas", e - .005, 1)
            elif c[0] == "H":
                for q, v in zip(("f1", "f2", "f3"), VOWEL["H"]):
                    put(q, t + .02, v)
                    put(q, e - .03, .85 * v)
                put("av", t + .01, .0)
                put("av", e - .01, .0)
                put("ah", t + .30 * d, 1.5)
                put("ah", e, 0)
            elif c[0] == "B":
                put("av", t + .02, .35 * a)
                put("av", e - .02, .16 * a)
                put("f1", t + .03, 260)
                put("f2", t + .03, 900)
                put("f1", e - .02, 250)
                put("f2", e - .02, 850)
                trills.append((t, d, a))
            else:
                v0, v1 = vow[i]
                tr = min(.052 if not (j and seg[j - 1][0] == "c" and CONS[seg[j - 1][1]][1] == "app") else .070, .42 * d)
                open_ = 1 - .45 * closed
                for q, m0, m1 in zip(("f1", "f2", "f3"), v0, v1):
                    w0, w1 = (m0 * open_, m1 * open_) if q == "f1" else (m0 * (1 - .12 * closed), m1 * (1 - .12 * closed))
                    put(q, t + tr, w0)
                    if len(c) > 1 and v0 != v1:
                        put(q, t + max(tr, .42 * d), lerp(w0, w1, .15))
                        put(q, e - min(.045, .25 * d), w1)
                    else:
                        put(q, e - min(.045, .35 * d), w1)
                put("av", t + min(.022, .25 * d), a)
                put("av", t + .55 * d, a * .97)
                end = nxt[0] == "pause" or (nxt[0] == "c" and CONS[nxt[1]][1] in ("vless", "fric", "glot"))
                put("av", e - (min(.075, .4 * d) if nxt[0] == "pause" else .016), a * (.72 if end else .88))
                if nxt[0] == "pause":
                    put("av", e + .01, 0)
                    put("ah", e - .03, .16 * breath)
                    put("ah", e + .04, 0)
                put("nas", t + .04, nasal)
                put("nas", e - .035, max(nasal, .55 if nxt[0] == "c" and CONS[nxt[1]][1] == "nas" else 0))
        else:
            pl, cl, _ = CONS[c]
            coda = j > 0 and seg[j - 1][0] == "v" and seg[j - 1][3] == i
            tg = cons_target(c, i, coda)
            for q, v in zip(("f1", "f2", "f3"), tg):
                put(q, t + .006, v)
                put(q, e - .004, v)
            g = 1.0 if st else .75
            if cl in ("stop", "vless"):
                bar = .16 if cl == "stop" else 0
                put("av", t + .010, bar * g)
                put("av", e - .004, bar * .7 * g)
                vot = 0.0 if cl == "stop" else (.030 if st else .020)
                bursts.append((e, pl, (.40 if cl == "stop" else .62) * g, st))
                if cl == "vless" and nxt[0] == "v":
                    put("ah", e - .002, 0)
                    put("ah", e + .006, .75 * g)
                    put("ah", e + vot + .01, .10)
                    put("av", e + vot, 0)
                elif cl == "vless":
                    put("ah", e + .004, .4 * g)
                    put("ah", e + .05, 0)
            elif cl == "nas":
                put("av", t + .012, .58 * g)
                put("av", e - .006, .60 * g)
                put("nas", t + .004, 1)
                put("nas", e - .002, 1)
            elif cl == "app":
                put("av", t + .020, .62 * g)
                put("av", e - .012, .66 * g)
            elif cl == "asp":
                put("av", t + .006, .06)
                put("av", e - .012, .12)
                put("ah", t + .014, .85 * g)
                put("ah", e - .012, .75 * g)
                put("ah", e + .025, .08)
            elif cl == "glot":
                put("av", t + .010, 0)
                put("av", e - .003, 0)
                put("ah", t + .010, 0)
            else:
                pts, lv = FRIC[c]
                put("av", t + .014, 0 if cl == "fric" else .34 * g)
                put("av", e - .012, 0 if cl == "fric" else .36 * g)
                fr_parts.append((t, d, pts, lv * g))
        t = e
    put("av", total - .5 * tail, 0)
    put("av", total, 0)
    put("ah", total, 0)

    def track(q, win):
        p = sorted(kn[q], key=lambda z: z[0])
        y = np.interp(tf, [z[0] for z in p], [z[1] for z in p])
        w = max(3, int(win * 1000) | 1)
        h = np.hanning(w + 2)[1:-1]
        return np.convolve(np.pad(y, w // 2, mode="edge"), h / h.sum(), mode="valid")
    F1, F2, F3 = (track(q, .022) for q in ("f1", "f2", "f3"))
    AV, AH, NAS = track("av", .012), track("ah", .012), np.clip(track("nas", .024), 0, 1)

    # ---- pitch
    u = np.clip((tf - lead) / max(total - lead - tail, 1e-3), 0, 1)
    st_ = shift * sp["range"] + sp["range"] * np.interp(u, [p[0] for p in contour], [p[1] for p in contour])
    st_ = smooth_box_f(st_, 25)
    for i, (a, b) in nuc_t.items():
        s = syl[i]
        c = .5 * (a + b)
        w = max(.05, .55 * (b - a))
        if s["stress"]:
            st_ += accent * sp["range"] * np.exp(-((tf - c + .01) / w) ** 2)
        if jump:
            st_ += jump * r.standard_normal() * np.exp(-((tf - c) / w) ** 2)
    kp = []                                                              # sung / glided syllables; pitch travels through the consonants
    for i, (a, b) in sorted(nuc_t.items()):
        p0, p1 = syl[i]["pitch"] or (0.0, 0.0)
        kp += [(a + (b - a) * q, p0 + (p1 - p0) * (.5 - .5 * np.cos(np.pi * q))) for q in np.linspace(0, 1, 9)]
    st_ += smooth_box_f(np.interp(tf, [q[0] for q in kp], [q[1] for q in kp]), 35)
    for (bt, pl, lv, _) in bursts:
        st_ -= .7 * np.exp(-((tf - bt + .02) / .03) ** 2)                 # obstruents pull the pitch down a little
    st_ += .35 * lfo(nf, r, 3.0 * SR / 1000, 1.0, periodic=False)
    if tremor[1]:
        st_ += tremor[1] * np.sin(TAU * tremor[0] * tf + r.uniform(0, 6))
    if vib[1]:
        g = np.clip((u - vib[2]) / max(1 - vib[2], .05), 0, 1)
        st_ += vib[1] * g * np.sin(TAU * np.cumsum(vib[0] * (1 + .3 * (1 - g))) / 1000)
    f0 = sp["f0"] * 2 ** (st_ / 12)

    # ---- glottal source, 4x oversampled
    eff = np.clip(effort + .22 * (AV - .7), .02, 1.0)
    oq = np.clip(sp["oq"] + .20 - .30 * effort, .36, .80)
    OSF = 4
    src = np.zeros(n * OSF)
    gate = np.zeros(n)
    tt = lead * .5
    ro = min(.9, sp["rough"] + rough)
    kk = 0
    while tt < total:
        fi = min(int(tt * 1000), nf - 1)
        T0 = 1.0 / f0[fi]
        cre = creak * max(0.0, (u[fi] - .62) / .38) if creak else 0.0
        T0 *= 1 + sp["jit"] * (1 + 2.5 * ro) * r.standard_normal() + (.035 * ro + .5 * cre) * (1 if kk % 2 else -1) * r.uniform(.5, 1)
        a = AV[fi] * (1 + sp["shim"] * r.standard_normal()) * (1 - (.42 * ro + .5 * cre) * (kk % 2) * r.uniform(.6, 1))
        if a > 1e-4:
            Te = oq * T0
            i0 = int(tt * SR * OSF) + 1
            m = int(Te * SR * OSF)
            if i0 + m < len(src) and m > 3:
                x = (np.arange(m) + i0 - tt * SR * OSF) / (Te * SR * OSF)
                x = x[x < 1]
                src[i0:i0 + len(x)] += a * (2 * x - 3 * x * x) * (x * 4).clip(0, 1) ** .3
                g0 = int(tt * SR)
                gate[g0:min(n, g0 + int(Te * SR))] = 1
        tt += T0
        kk += 1
    src = signal.resample_poly(src, 1, OSF)[:n]
    up = lambda z: np.interp(np.arange(n), np.arange(nf) * FR, z)
    lo_ = filt(src, lp(700 + 1500 * effort ** 1.5, 1))                     # closure softness: mumbling is dull, shouting is bright
    src = lo_ + (src - lo_) * up(np.clip(.20 + .95 * eff ** 1.25, 0, 1.15))
    if tremor[2]:
        src *= 1 - tremor[2] * (.5 + .5 * np.sin(TAU * tremor[0] * np.arange(n) / SR + 1))
    asp = filt(white(n, r), hp(350, 1), lp(7500, 1)) * .16
    noise_g = up(AH) * 1.0 + sp["breath"] * 6 * breath * up(AV) * (.45 + .55 * gate)
    x = src * (1 - whisper) + asp * (noise_g + whisper * 2.4 * up(AV))
    if trills:                                                             # lips flap: chop the voice, add pops
        for (a, d, g) in trills:
            i0, m = ns(a), ns(d)
            m = min(m, n - i0)
            pop, chop = raspberry(m, r, 25 if speaker == "b" else (31 if speaker == "a" else 20), sp["scale"])
            x[i0:i0 + m] *= chop
            fr_parts.append((a, d, None, pop * .9 * g))

    # ---- vocal tract
    sc = sp["scale"]
    wb = 1 + wob * np.sin(TAU * 7.5 * tf + 1) if wob else 1.0
    Fm = [F1 * sc ** .8 * wb, F2 * sc * (1 + .5 * (wb - 1)), F3 * sc] + [np.full(nf, f * sc) for f in HI]
    Fm[0] = np.maximum(Fm[0], .92 * f0)                                      # singers' trick: never let F1 fall below the pitch
    bwk = 1.0 + .35 * (sc > 1.2) + .8 * NAS
    Bm = [(62 + .035 * Fm[0] + 40 * np.clip(AH, 0, 1)) * bwk, 95 + .022 * Fm[1], 130 + .025 * Fm[2]] + [np.full(nf, b) for b in (240, 320, 480, 650, 850)]
    fz = (270 + (np.interp(F2, [900, 1700, 2300], [560, 1050, 1600]) - 270) * NAS) * sc ** .7
    y = cascade(x, Fm, Bm, fz, np.full(nf, 270.0) * sc ** .7, FR)
    y /= np.abs(y).max() + 1e-9

    # ---- frication, bursts, wet lips
    for (a, d, pts, lv) in fr_parts:
        i0 = ns(a)
        if pts is None:
            y[i0:i0 + len(lv)] += lv[:max(0, n - i0)]
            continue
        m = ns(d + .02)
        nz = cnoise(max(m, 2048), r, [(f * sc ** .7, g) for f, g in pts])[:m]
        e = np.minimum(1, np.arange(m) / (.018 * SR)) * np.minimum(1, (m - np.arange(m)) / (.028 * SR))
        add(y, nz * e * .30 * lv * (.55 + .6 * effort), a - .008)
    for (bt, pl, lv, st) in bursts:
        m = ns(.03)
        nz = cnoise(2048, r, [(f * sc ** .7, g) for f, g in BURST[pl]])[:m] * env_ad(m, .0005, .0028 if pl == "lab" else .0040)
        add(y, nz * .30 * lv * (.4 + .7 * effort), bt - .001)
        if pl == "lab":
            add(y, thump(m, 260 * sc, 130 * sc, .006, .009, .0012), bt - .001, .22 * lv)
        if r.uniform() < sp["wet"] * 2 * (1 - .5 * effort):                   # moist little pop
            add(y, bubble(m, r, r.uniform(900, 1900) * sc, .005, .8), bt + r.uniform(0, .008), .10)
    if level:
        y *= np.interp(np.arange(n) / n, [q[0] for q in level], [q[1] for q in level])
    y = filt(y, hp(65 * sc, 2), peak(2900 * sc ** .5, 2.0 + 3.0 * effort, .9), highshelf(9500, -4))    # presence: must cut through gunfire
    if closed:
        y = filt(y, lp(lerp(9000, 2600, closed) * sc, 1))
    y = drive(y / np.abs(y).max(), .45 + 1.5 * effort ** 2, .06)
    return y, dict(f0=f0, tf=tf, AV=AV, F=(F1 * sc ** .8, F2 * sc, F3 * sc), syl=len(nuc_t))


def smooth_box_f(x, w):
    w |= 1
    h = np.hanning(w + 2)[1:-1]
    return np.convolve(np.pad(x, w // 2, mode="edge"), h / h.sum(), mode="valid")


def cascade(x, F, B, fz, fp, FR, hop=4):
    """Time-varying Klatt cascade: resonators F/B (lists of frame tracks), one nasal zero fz and pole fp.
    The source is cut into Hann grains (hop = 4 frames) and each grain rings through its own fixed filter, i.e. the
    impulse response is interpolated: formants glide without any coefficient zipper noise."""
    H = hop * FR
    idx = np.arange(0, len(F[0]), hop)
    k = len(F)
    sos = np.zeros((len(idx), k + 2, 6))

    def res(f, b):
        c = -np.exp(-TAU * b / SR)
        bb = 2 * np.exp(-np.pi * b / SR) * np.cos(TAU * np.minimum(f, .45 * SR) / SR)
        return 1 - bb - c, bb, c
    for i in range(k):
        a, b, c = res(F[i][idx], B[i][idx])
        sos[:, i, 0], sos[:, i, 3], sos[:, i, 4], sos[:, i, 5] = a, 1, -b, -c
    a, b, c = res(fp[idx], 110.0)
    sos[:, k, 0], sos[:, k, 3], sos[:, k, 4], sos[:, k, 5] = a, 1, -b, -c
    a, b, c = res(fz[idx], 110.0)
    sos[:, k + 1, 0], sos[:, k + 1, 1], sos[:, k + 1, 2], sos[:, k + 1, 3] = 1 / a, -b / a, -c / a, 1
    w = .5 - .5 * np.cos(np.pi * (np.arange(2 * H) + .5) / H)
    ring = ns(.045)
    n = len(x)
    xx = np.pad(x, (H, 2 * H + ring))
    y = np.zeros(len(xx))
    g = np.zeros(2 * H + ring)
    for j in range(len(idx)):
        i0 = j * H                                                      # grain centred on frame idx[j] (xx is shifted by H)
        g[:2 * H] = xx[i0:i0 + 2 * H] * w
        if np.any(g[:2 * H]):
            y[i0:i0 + len(g)] += signal.sosfilt(sos[j], g)
    return y[H:H + n]


def raspberry(m, r, rate, scale, slow=0.0):
    """Lip trill: noisy flaps at `rate` Hz (optionally slowing down). Returns (sound, chopping envelope for the voice)."""
    u = np.arange(m) / max(m, 1)
    f = rate * (1 - slow * u) * (1 + .10 * lfo(m, r, 6, periodic=False))
    ph = (np.cumsum(f) / SR) % 1.0
    flap = np.exp(-ph * 4.2) * np.minimum(1, ph * 26)
    nz = cnoise(max(m, 4096), r, [(90, -8), (260 * scale, 0), (800 * scale, -3), (2200 * scale, -11), (6000, -24), (14000, -40)])[:m]
    lowt = np.sin(TAU * np.cumsum(np.full(m, 92.0 * scale)) / SR + 3 * flap)
    e = np.minimum(1, u * m / (.02 * SR)) * np.minimum(1, (1 - u) * m / (.05 * SR)) ** .8
    return e * flap * (.30 * nz + .32 * lowt), .25 + .75 * flap
