"""DSP toolbox shared by all sound modules (numpy / scipy only).

Conventions
* mono float64 arrays, SR = 44100 Hz, times in seconds, frequencies in Hz.
* everything random takes a Generator from `rng(name)`, so a file only depends on its name (and SEED).
* one-shots are filtered causally (no pre-echo in front of transients); loops are built *periodic*:
  noise, filters and events live on a circle of n samples, so the seam is exact and needs no crossfade.
"""
import os, struct, zlib
import numpy as np
from scipy import signal
from scipy.fft import rfft, irfft, rfftfreq, next_fast_len

SR = 44100
SEED = 1944
TAU = 2 * np.pi


def rng(name, salt=0):
    return np.random.default_rng([SEED, zlib.crc32(str(name).encode()), salt])


def ns(sec):
    return max(1, int(round(sec * SR)))


def taxis(n):
    return np.arange(n) / SR


def undb(d):
    return 10.0 ** (np.asarray(d, float) / 20)


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def lerp(a, b, x):
    return a + (b - a) * x


def add(dst, src, t, gain=1.0):
    """Mix src into dst starting at t seconds (clipped to dst)."""
    i = int(round(t * SR))
    s0 = max(0, -i)
    n = min(len(src) - s0, len(dst) - max(i, 0))
    if n > 0:
        dst[max(i, 0):max(i, 0) + n] += gain * src[s0:s0 + n]
    return dst


def addc(dst, src, t, gain=1.0):
    """Mix src into the periodic buffer dst at t seconds, wrapping round the end."""
    n = len(dst)
    i = int(round(t * SR)) % n
    k = 0
    while k < len(src):
        m = min(len(src) - k, n - i)
        dst[i:i + m] += gain * src[k:k + m]
        k += m
        i = 0
    return dst


def fit(x, n):
    return x[:n].copy() if len(x) >= n else np.concatenate([x, np.zeros(n - len(x))])


def mix(*parts):
    n = max(len(p) for p in parts)
    y = np.zeros(n)
    for p in parts:
        y[:len(p)] += p
    return y


# ---------------------------------------------------------------- envelopes
def env_ad(n, attack, tau, hold=0.0, delay=0.0):
    """Raised-cosine attack, optional hold, exponential decay (time constant tau)."""
    t = taxis(n) - delay
    a = np.clip(t / max(attack, 1e-6), 0, 1)
    e = 0.5 - 0.5 * np.cos(np.pi * a)
    return e * np.exp(-np.maximum(t - attack - hold, 0) / tau)


def env_pts(n, pts, smooth=0.0, shape="lin"):
    """Piecewise envelope through (time, value) points. shape: lin | exp (dB-linear) | cos."""
    t = taxis(n)
    x = np.array([p[0] for p in pts], float)
    v = np.array([p[1] for p in pts], float)
    if shape == "exp":
        e = np.exp(np.interp(t, x, np.log(np.maximum(v, 1e-4))))
        e = np.where(e <= 1.05e-4, 0, e)
    elif shape == "cos":
        i = np.clip(np.searchsorted(x, t, side="right") - 1, 0, len(x) - 2)
        u = np.clip((t - x[i]) / np.maximum(x[i + 1] - x[i], 1e-9), 0, 1)
        e = lerp(v[i], v[i + 1], 0.5 - 0.5 * np.cos(np.pi * u))
    else:
        e = np.interp(t, x, v)
    return smooth_box(e, smooth) if smooth else e


def smooth_box(x, sec):
    """Zero-phase smoothing with a Hann kernel `sec` long (edges held)."""
    k = max(3, int(sec * SR) | 1)
    w = np.hanning(k + 2)[1:-1]
    p = np.pad(x, k // 2, mode="edge")
    return signal.fftconvolve(p, w / w.sum(), mode="valid")


def fades(x, fin=0.0, fout=0.0):
    y = x.copy()
    a, b = int(fin * SR), int(fout * SR)
    if a > 1:
        y[:a] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    if b > 1:
        y[-b:] *= 0.5 + 0.5 * np.cos(np.pi * (np.arange(b) + 1) / b)
    return y


# ---------------------------------------------------------------- noise
def white(n, r):
    return r.standard_normal(n)


def curve(f, pts):
    """dB curve through (Hz, dB) points, interpolated over log frequency -> linear gain."""
    lf = np.log2(np.maximum(f, 1.0))
    return undb(np.interp(lf, np.log2([p[0] for p in pts]), [p[1] for p in pts]))


def cnoise(n, r, pts):
    """Periodic coloured noise: exact power spectrum `pts` [(Hz, dB)], random phase. rms = 1."""
    f = rfftfreq(n, 1 / SR)
    m = curve(f, pts) * np.sqrt(0.5 * r.standard_normal(len(f)) ** 2 + 0.5 * r.standard_normal(len(f)) ** 2)
    ph = r.uniform(0, TAU, len(f))
    m[0] = 0
    x = irfft(m * np.exp(1j * ph), n)
    return x / (np.sqrt(np.mean(x * x)) + 1e-15)


def bandpts(lo, hi, slope=24.0):
    """Curve points of a band lo..hi with `slope` dB/oct skirts (use with cnoise / shape)."""
    return [(lo / 16, -4 * slope), (lo, 0), (hi, 0), (hi * 16, -4 * slope)]


def bnoise(n, r, lo, hi, slope=24.0):
    return cnoise(n, r, bandpts(lo, hi, slope))


def lfo(n, r, rate, depth=1.0, periodic=True, order=1.0):
    """Smooth random modulation in about -depth..depth with energy up to `rate` Hz (periodic over n)."""
    m = n if periodic else n + ns(2.0 / max(rate, 0.05))
    k = max(2, int(np.ceil(rate * m / SR)))
    spec = np.zeros(m // 2 + 1, complex)
    idx = np.arange(1, k + 1)
    idx = idx[idx < len(spec)]
    spec[idx] = (r.standard_normal(len(idx)) + 1j * r.standard_normal(len(idx))) / idx ** (0.5 * (order - 1))
    x = irfft(spec, m)[:n]
    x = x - np.mean(x)
    return depth * x / (2.0 * np.std(x) + 1e-12)


def bands(n, r, fc, gain_db, attack, tau, tail_db=None, tail_tau=None, delay=None):
    """Noise burst split in log-spaced bands, each band with its own attack / decay, so highs can die first.
    fc: centre frequencies (rising). gain_db/attack/tau: per band or scalar. Optional slower second decay stage.
    The energy of every band is calibrated, so different seeds give the same tone and loudness."""
    fc = np.asarray(fc, float)
    k = len(fc)
    g, a, d = (np.broadcast_to(np.asarray(v, float), k) for v in (gain_db, attack, tau))
    dl = np.zeros(k) if delay is None else np.broadcast_to(np.asarray(delay, float), k)
    m = next_fast_len(n + 256, real=True)
    X = rfft(white(m, r))
    lf = np.log2(np.maximum(rfftfreq(m, 1 / SR), 1.0))
    c = np.log2(fc)
    t = taxis(n)
    y = np.zeros(n)
    for i in range(k):
        w = np.interp(lf, c, np.eye(k)[i])                       # triangular partition of unity
        w = np.sin(0.5 * np.pi * w) ** 2
        if i == 0:
            w = np.where(lf < c[0], np.maximum(0, 1 - (c[0] - lf)), w)
        if i == k - 1:
            w = np.where(lf > c[-1], np.maximum(0, 1 - 1.5 * (lf - c[-1])), w)
        b = irfft(X * w, m)[:n]
        tt = np.maximum(t - dl[i], 0)
        e = np.exp(-np.maximum(tt - a[i], 0) / d[i])
        if tail_db is not None:
            tg = undb(np.broadcast_to(np.asarray(tail_db, float), k)[i])
            td = np.broadcast_to(np.asarray(tail_tau, float), k)[i]
            e = (e + tg * np.exp(-tt / td)) / (1 + tg)
        e *= np.where(t < dl[i], 0, 0.5 - 0.5 * np.cos(np.pi * np.clip(tt / max(a[i], 1e-6), 0, 1)))
        b = e * b
        y += undb(g[i]) * b * np.sqrt(np.sum(e * e) / (np.sum(b * b) + 1e-15))
    return y


# ---------------------------------------------------------------- filters
def _rbj(kind, f0, q, gain_db=0.0):
    A = 10 ** (gain_db / 40)
    w = TAU * min(f0, 0.48 * SR) / SR
    c, s = np.cos(w), np.sin(w)
    al = s / (2 * q)
    if kind == "peak":
        b, a = [1 + al * A, -2 * c, 1 - al * A], [1 + al / A, -2 * c, 1 - al / A]
    elif kind == "lows":
        r = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) - (A - 1) * c + r), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - r)]
        a = [(A + 1) + (A - 1) * c + r, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - r]
    elif kind == "highs":
        r = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) + (A - 1) * c + r), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - r)]
        a = [(A + 1) - (A - 1) * c + r, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - r]
    elif kind == "bp":
        b, a = [al, 0, -al], [1 + al, -2 * c, 1 - al]
    elif kind == "notch":
        b, a = [1, -2 * c, 1], [1 + al, -2 * c, 1 - al]
    b, a = np.array(b) / a[0], np.array(a) / a[0]
    return np.r_[b, a][None, :]


def peak(f, gain_db, q=1.0):
    return _rbj("peak", f, q, gain_db)


def lowshelf(f, gain_db, q=0.707):
    return _rbj("lows", f, q, gain_db)


def highshelf(f, gain_db, q=0.707):
    return _rbj("highs", f, q, gain_db)


def bp(f, q=1.0):
    return _rbj("bp", f, q)


def notch(f, q=1.0):
    return _rbj("notch", f, q)


def lp(f, order=2):
    return signal.butter(order, min(f, 0.49 * SR), "low", fs=SR, output="sos")


def hp(f, order=2):
    return signal.butter(order, f, "high", fs=SR, output="sos")


def filt(x, *sos):
    """Causal filter chain (one-shots)."""
    return signal.sosfilt(np.vstack(sos), x)


def cfilt(x, *sos):
    """Same filters in periodic steady state (loops): exact circular response, no start-up transient."""
    n = len(x)
    w = TAU * rfftfreq(n, 1.0)
    H = signal.sosfreqz(np.vstack(sos), worN=w)[1]
    return irfft(rfft(x) * H, n)


def cconv(x, h):
    """Circular convolution of loop x with impulse response h (h may be longer than x)."""
    n = len(x)
    m = int(np.ceil(len(h) / n)) * n
    hh = np.concatenate([h, np.zeros(m - len(h))]).reshape(-1, n).sum(0)
    return irfft(rfft(x) * rfft(hh), n)


def conv(x, h):
    return signal.fftconvolve(x, h)


def cshape(x, pts):
    """Zero-phase magnitude shaping on a loop (or on stationary noise)."""
    return irfft(rfft(x) * curve(rfftfreq(len(x), 1 / SR), pts), len(x))


def min_phase(mag, n):
    """Minimum-phase impulse response (n samples) of a magnitude response sampled on rfftfreq(m)."""
    m = 2 * (len(mag) - 1)
    c = irfft(np.log(np.maximum(mag, 1e-6)), m)
    c[1:m // 2] *= 2
    c[m // 2 + 1:] = 0
    return irfft(np.exp(rfft(c)), m)[:n]


def eq(x, pts, n=8192):
    """Arbitrary dB curve applied with a minimum-phase FIR, keeps len(x) and does not smear forward in time."""
    h = min_phase(curve(rfftfreq(n, 1 / SR), pts), n // 2)
    return signal.fftconvolve(x, h)[:len(x)]


def air(f, dist, temp=15.0, rh=65.0):
    """ISO 9613-1 atmospheric absorption over `dist` metres -> linear gain at the frequencies f."""
    T = temp + 273.15
    T0, T01 = 293.15, 273.16
    h = rh * 10 ** (-6.8346 * (T01 / T) ** 1.261 + 4.6151)
    fo = 24 + 4.04e4 * h * (0.02 + h) / (0.391 + h)
    fn = (T / T0) ** -0.5 * (9 + 280 * h * np.exp(-4.170 * ((T / T0) ** (-1 / 3) - 1)))
    f2 = np.maximum(f, 1e-3) ** 2
    al = 8.686 * f2 * (1.84e-11 * (T / T0) ** 0.5 + (T / T0) ** -2.5 *
                       (0.01275 * np.exp(-2239.1 / T) / (fo + f2 / fo) + 0.1068 * np.exp(-3352.0 / T) / (fn + f2 / fn)))
    return undb(-np.minimum(al * dist, 200))


def air_filter(x, dist, extra=(), n=8192):
    """Distance colouring: air absorption plus an optional extra dB curve (vegetation, terrain diffraction)."""
    f = rfftfreq(n, 1 / SR)
    mag = air(f, dist) * (curve(f, extra) if len(extra) else 1.0)
    return signal.fftconvolve(x, min_phase(np.maximum(mag, 1e-5), n // 2))[:len(x)]


def comb(n, f0, fb, damp=0.3):
    """Impulse response (n samples) of a pipe: feedback comb at f0 with one-pole damping in the loop."""
    per = SR / f0
    m = next_fast_len(n * 2, real=True)
    w = TAU * rfftfreq(m, 1.0)
    loop = fb * np.exp(-1j * w * per) * (1 - damp) / (1 - damp * np.exp(-1j * w))
    return irfft(1 / (1 - loop), m)[:n]


# ---------------------------------------------------------------- nonlinear
def drive(x, k, bias=0.0, os_=4):
    """Oversampled tanh saturation; k = input gain. bias adds even harmonics."""
    if k <= 0:
        return x
    p = 64
    u = signal.resample_poly(np.pad(x, p), os_, 1)
    y = np.tanh(k * u + bias) - np.tanh(bias)
    return signal.resample_poly(y, 1, os_)[p:p + len(x)]


def cdrive(x, k, bias=0.0):
    """Saturation of a loop (wrap padding keeps it periodic)."""
    p = 256
    y = drive(np.pad(x, p, mode="wrap"), k, bias)
    return y[p:-p]


def limit(x, ceil=0.89, look=0.003, rel=0.06, periodic=False):
    """Transparent look-ahead peak limiter; x mono or (n, channels) with linked gain."""
    a = np.abs(x) if x.ndim == 1 else np.abs(x).max(1)
    if a.max() <= ceil:
        return x
    n = len(x)
    if periodic:
        p = min(n, ns(0.5))
        a = np.pad(a, p, mode="wrap")
    need = np.minimum(1.0, ceil / np.maximum(a, 1e-9))
    k = max(1, ns(look))
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(need, 2 * k + 1)
    c = np.exp(-1.0 / (rel * SR))
    red = 1 - g                                                   # release: decaying maximum of the reduction
    # running decaying max, vectorised in blocks of 16 samples
    b = 16
    m = int(np.ceil(len(red) / b)) * b
    rb = np.pad(red, (0, m - len(red))).reshape(-1, b).max(1)
    cb = c ** b
    out = np.empty_like(rb)
    s = 0.0
    for i, v in enumerate(rb):
        s = v if v > s * cb else s * cb
        out[i] = s
    env = np.interp(np.arange(len(red)), np.arange(len(out)) * b + b / 2, out)
    env = np.maximum(env, red)
    w = np.hanning(2 * k + 3)[1:-1]
    env = signal.fftconvolve(np.pad(env, k, mode="edge"), w / w.sum(), mode="valid")
    env = np.maximum(env, 0)
    if periodic:
        env = env[p:p + n]
    y = x * (1 - env if x.ndim == 1 else (1 - env)[:, None])
    m = np.abs(y).max()
    return y * min(1.0, ceil / m)


# ---------------------------------------------------------------- building blocks
def blast(n, tau, t0=0.0005, b=1.0, rise=0.00008, os_=8):
    """Friedlander blast wave: shock front (rise s), positive phase tau s, then suction phase."""
    t = np.arange(n * os_) / (SR * os_) - t0
    p = np.where(t > 0, np.minimum(t / rise, 1.0) * (1 - t / tau) * np.exp(-b * np.maximum(t, 0) / tau), 0.0)
    return signal.resample_poly(p, 1, os_)[:n]


def nwave(n, dur, t0=0.0005, rise=0.00003, os_=8):
    """Ballistic shock (N-wave) of a supersonic projectile, `dur` seconds long."""
    t = np.arange(n * os_) / (SR * os_) - t0
    p = np.where((t > 0) & (t < dur), 1 - 2 * t / dur, 0.0)
    p *= np.clip(t / rise, 0, 1) * np.clip((dur - t) / rise, 0, 1)
    return signal.resample_poly(p, 1, os_)[:n]


def sweep(f, phase=0.0):
    """Sine whose instantaneous frequency is the array f."""
    return np.sin(phase + TAU * np.cumsum(f) / SR)


def thump(n, f0, f1, tsweep, tau, attack=0.002, t0=0.0005, phase=0.0):
    """Chest thump: sine dropping from f0 to f1 with exponential amplitude decay."""
    t = np.maximum(taxis(n) - t0, 0)
    f = f1 + (f0 - f1) * np.exp(-t / tsweep)
    return sweep(f, phase) * env_ad(n, attack, tau, delay=t0)


def modes(n, f, t60, amp=None, r=None, hit=0.0, t0=0.0, chirp=0.0):
    """Struck object: sum of decaying sines. hit = contact time (s): longer = softer mallet. chirp: pitch drop share."""
    f = np.atleast_1d(np.asarray(f, float))
    t60 = np.broadcast_to(np.asarray(t60, float), f.shape)
    amp = np.ones(len(f)) if amp is None else np.broadcast_to(np.asarray(amp, float), f.shape)
    ph = r.uniform(0, TAU, len(f)) if r is not None else np.zeros(len(f))
    t = taxis(n)
    y = np.zeros(n)
    for fi, d, a, p in zip(f, t60, amp, ph):
        if fi >= 0.47 * SR or a == 0:
            continue
        m = min(n, ns(1.25 * d))
        tt = t[:m]
        arg = TAU * fi * tt if not chirp else TAU * fi * (tt + chirp * 0.02 * (1 - np.exp(-tt / 0.02)))
        y[:m] += a * np.exp(-6.9078 * tt / d) * np.sin(arg + p)
    y[:32] *= np.linspace(0, 1, 32) ** 0.5 if hit <= 0 else 1.0
    if hit > 0:
        k = max(3, ns(hit))
        w = np.sin(np.pi * (np.arange(k) + 0.5) / k)
        y = signal.fftconvolve(y, w / w.sum())[:n]
    if t0 > 0:
        y = np.concatenate([np.zeros(ns(t0)), y])[:n]
    return y


def metal(n, r, lo, hi, count, t60, slope=0.6, hit=0.0002, tilt=-3.0, pair=0.0):
    """Metallic hit with `count` inharmonic modes lo..hi. t60 at `lo`, falling with f^-slope; tilt dB/oct."""
    f = lo * (hi / lo) ** np.sort(r.uniform(0, 1, count))
    f[0] = lo * r.uniform(0.98, 1.04)
    d = t60 * (f / lo) ** -slope * r.uniform(0.7, 1.3, count)
    a = undb(tilt * np.log2(f / lo)) * r.uniform(0.35, 1.0, count)
    if pair > 0:                                                    # near-degenerate pairs -> beating
        f = np.r_[f, f * (1 + pair * r.uniform(0.4, 1.6, count))]
        d = np.r_[d, d * r.uniform(0.8, 1.1, count)]
        a = np.r_[a, a * r.uniform(0.4, 0.9, count)]
    return modes(n, f, d, a, r, hit)


def plate(n, r, f0, t60, count=40, ratio=1.45, hit=0.0003, damp=900.0, tilt=-1.5, fmax=14000.0, pair=0.004, at=(0.31, 0.23)):
    """Struck steel plate: mode grid f ~ m^2 + n^2 / ratio^2 (constant density in Hz, unlike a bell), mode levels from
    the strike position `at`, damping rising with frequency (half the t60 at `damp` Hz). Peak 1."""
    m, k = np.meshgrid(np.arange(1, 24), np.arange(1, 24))
    g = (m ** 2 + (k / ratio) ** 2).ravel() / (1 + 1 / ratio ** 2)
    a = np.abs(np.sin(np.pi * m * at[0]) * np.sin(np.pi * k * at[1])).ravel()
    o = np.argsort(g)
    f = f0 * g[o] * r.uniform(0.985, 1.015, len(o))
    a = a[o] * undb(tilt * np.log2(np.maximum(f / f0, 1))) * r.uniform(0.5, 1.0, len(o))
    s = f < fmax
    f, a = f[s], a[s]
    if len(f) > count:                                             # keep the lows complete, thin out the dense highs
        keep = np.unique(np.concatenate([np.arange(count // 3), np.geomspace(max(count // 3, 1), len(f) - 1, count).astype(int)]))
        f, a = f[keep], a[keep]
    d = t60 / (1 + f / damp) * r.uniform(0.75, 1.25, len(f))
    f2 = f * (1 + pair * r.uniform(0.5, 1.5, len(f)))
    y = modes(n, np.r_[f, f2], np.r_[d, d * 0.9], np.r_[a, a * 0.55], r, hit)
    return y / (np.abs(y).max() + 1e-12)


def tick(n, r, lo, hi, tau, t0=0.0, attack=0.0002):
    """Tiny band-limited noise click."""
    x = bnoise(max(n, 2048), r, lo, hi, 18)[:n]
    return x * env_ad(n, attack, tau, delay=t0)


def bubble(n, r, f0, tau, rise=0.4, t0=0.0, attack=0.002):
    """Minnaert bubble: damped sine whose pitch rises (by the share `rise`) as the bubble nears the surface."""
    t = np.maximum(taxis(n) - t0, 0)
    f = f0 * (1 + 1.25 * rise * (1 - np.exp(-t / (1.6 * tau))))
    return sweep(np.minimum(f, 0.4 * SR), r.uniform(0, 1)) * env_ad(n, attack, tau, delay=t0)


def squish(n, r, f_a, f_b, dur, q=2.0, t0=0.0, wet=0.4, attack=0.15):
    """Rubbery blob squish: noise through a sweeping low-Q resonance plus a soft pitched 'bwop' partial."""
    m = ns(dur)
    u = np.arange(m) / m
    f = f_a * (f_b / f_a) ** (0.5 - 0.5 * np.cos(np.pi * u))
    e = np.sin(np.pi * u ** (np.log(0.5) / np.log(max(attack, 0.05)))) ** 1.4
    x = svf_bp(white(m, r), f, q) * (1 + 0.8 * lfo(m, r, 60, 1.0, periodic=False))
    x /= np.std(x) + 1e-12
    tone = sweep(f * 0.5, r.uniform(0, TAU))
    y = np.zeros(n)
    return add(y, e * ((1 - wet) * 0.5 * x + wet * tone), t0)


def svf_bp(x, f, q, block=32):
    """Band-pass with a time-varying centre frequency (array f): blockwise biquad with carried state."""
    y = np.empty_like(x)
    z = np.zeros((1, 2))
    q = np.broadcast_to(q, len(x)) if np.ndim(q) == 0 else q
    for i in range(0, len(x), block):
        y[i:i + block], z = signal.sosfilt(_rbj("bp", max(20.0, f[i]), q[i]), x[i:i + block], zi=z)
    return y


def lp_sweep(x, f, order=2, block=64):
    """Low-pass with a time-varying cutoff (array f)."""
    y = np.empty_like(x)
    sos = lp(max(f[0], 20), order)
    z = np.zeros((len(sos), 2))
    for i in range(0, len(x), block):
        y[i:i + block], z = signal.sosfilt(lp(max(f[i], 20), order), x[i:i + block], zi=z)
    return y


def poisson(r, rate, dur):
    """Sorted random event times with constant rate (1/s)."""
    k = r.poisson(rate * dur)
    return np.sort(r.uniform(0, dur, k))


def events(r, count, dur, density):
    """`count` event times in 0..dur drawn from the density function density(u), u in 0..1."""
    u = np.linspace(0, 1, 512)
    c = np.cumsum(np.maximum(density(u), 0) + 1e-9)
    return np.sort(np.interp(r.uniform(0, 1, count), c / c[-1], u) * dur)


# ---------------------------------------------------------------- measuring
_K = None


def kweight(x):
    """ITU-R BS.1770 K weighting (44.1 kHz)."""
    global _K
    if _K is None:
        _K = np.vstack([highshelf(1681.97, 4.0, 0.7072), hp(38.13, 2)])
    return signal.sosfilt(_K, x)


def loud(x, win=None):
    """K-weighted level in dB (LUFS-like, ungated). win: loudest window of that many seconds instead of the mean."""
    y = kweight(np.concatenate([x, np.zeros(256)])) ** 2
    if win and len(y) > ns(win):
        c = np.cumsum(np.r_[0, y])
        k = ns(win)
        p = ((c[k:] - c[:-k]) / k).max()
    else:
        p = y.mean()
    return -0.691 + 10 * np.log10(p + 1e-15)


def cloud(x):
    """Loudness of a loop (periodic)."""
    n = len(x)
    p = min(n, 8192)
    return -0.691 + 10 * np.log10(np.mean(kweight(np.pad(x, (p, 0), mode="wrap"))[p:] ** 2) + 1e-15)


# ---------------------------------------------------------------- finishing and files
PEAK = undb(-1.0)


def finish(x, peak_db=-1.0, fin=0.0004, fout=None, hpf=18.0, dur=None):
    """One-shot: remove DC / infrasound, clean fades, normalise the peak."""
    if dur:
        x = fit(x, ns(dur))
    if hpf:
        x = filt(x, hp(hpf, 2))
    if fout is None:
        fout = min(0.12, 0.25 * len(x) / SR)
    w = fades(np.ones(len(x)), max(fin, 0.0001), fout)
    x = x * w
    w2 = w * w
    x = x - w2 * (x.sum() / w2.sum())                              # exact zero mean without moving the ends
    x[0] = 0.0
    x[-1] = 0.0
    return x * (undb(peak_db) / (np.abs(x).max() + 1e-15))


def trim(x, shortest=0.0, lead=0.006, head_db=-40.0, tail_db=-66.0):
    """Cut dead air before and after a one-shot (level re its loudest 5 ms), never below `shortest` seconds, with fresh short fades."""
    k = ns(0.005)
    e = np.sqrt(np.mean(np.pad(x, (0, -len(x) % k)).reshape(-1, k) ** 2, 1))
    on = np.nonzero(e > e.max() * undb(head_db))[0]
    i = max(0, on[0] * k - ns(lead))
    j = min(len(x), max((np.nonzero(e > e.max() * undb(tail_db))[0][-1] + 4) * k, i + ns(shortest + 0.002)))
    i = max(0, min(i, j - ns(shortest + 0.002)))
    if i < ns(0.004) and j > len(x) - ns(0.02):
        return x
    y = fades(x[i:j].copy(), 0.002 if i else 0.0, 0.012 if j < len(x) else 0.0)
    y[0] = y[-1] = 0.0
    return y * (np.abs(x).max() / np.abs(y).max())


def punch(x, crest_db, win=0.06, **kw):
    """Finish a transient with a chosen crest (peak vs rms of its loudest `win` s) by saturating just enough.
    Keeps variants of one weapon equally loud at the same -1 dBFS peak."""
    x = finish(x, 0.0, **kw)

    def crest(y):
        c = np.cumsum(np.r_[0, y * y])
        k = min(ns(win), len(y) - 1)
        return db(np.abs(y).max()) - 10 * np.log10(((c[k:] - c[:-k]) / k).max() + 1e-15)
    if crest(x) <= crest_db:
        return finish(x, **kw)
    lo, hi = 0.02, 60.0
    for _ in range(14):
        m = np.sqrt(lo * hi)
        if crest(drive(x, m, os_=2)) > crest_db:
            lo = m
        else:
            hi = m
    return finish(drive(x, hi, 0.08), **kw)


def finish_loop(x, lufs=-18.0, peak_db=-1.0, hpf=18.0):
    """Loop: zero DC, common loudness, peaks limited below -1 dBFS; stays exactly periodic."""
    n = len(x)
    X = rfft(x)
    f = rfftfreq(n, 1 / SR)
    X *= 1 / np.sqrt(1 + (hpf / np.maximum(f, 1e-6)) ** 8)
    X[0] = 0
    x = irfft(X, n)
    for _ in range(3):
        x = x * undb(lufs - cloud(x))
        x = limit(x, undb(peak_db), periodic=True)
        x = x - x.mean()
    m = np.abs(x).max()
    return x * min(1.0, undb(peak_db) / m)


def write_wav(path, x, loop=False):
    """16-bit PCM. Loops get a `smpl` chunk (forward loop over the whole file): Godot's default import
    ("Detect From WAV") then loops them sample-exactly; its loop_end is exclusive, hence n and not n-1."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    x = np.asarray(x, float)
    ch = 1 if x.ndim == 1 else x.shape[1]
    d = np.clip(np.round(x * 32767.0), -32767, 32767).astype("<i2").tobytes()
    body = b"fmt " + struct.pack("<IHHIIHH", 16, 1, ch, SR, SR * 2 * ch, 2 * ch, 16)
    body += b"data" + struct.pack("<I", len(d)) + d
    if loop:
        s = struct.pack("<9I", 0, 0, int(round(1e9 / SR)), 60, 0, 0, 0, 1, 0) + struct.pack("<6I", 0, 0, 0, len(x), 0, 0)
        body += b"smpl" + struct.pack("<I", len(s)) + s
    with open(path, "wb") as fh:
        fh.write(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)


def read_wav(path):
    """-> (float array, info dict with sr, channels, bits, loop=(start, end) or None)."""
    raw = open(path, "rb").read()
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE", path
    i, info, data = 12, {"loop": None}, b""
    while i + 8 <= len(raw):
        cid, size = raw[i:i + 4], struct.unpack("<I", raw[i + 4:i + 8])[0]
        c = raw[i + 8:i + 8 + size]
        if cid == b"fmt ":
            fmt, info["channels"], info["sr"], _, _, info["bits"] = struct.unpack("<HHIIHH", c[:16])
            info["pcm"] = fmt == 1
        elif cid == b"data":
            data = c
        elif cid == b"smpl" and len(c) >= 60:
            info["loop"] = struct.unpack("<II", c[44:52])
        i += 8 + size + (size & 1)
    x = np.frombuffer(data, "<i2").astype(float) / 32767.0
    return (x.reshape(-1, info["channels"]) if info["channels"] > 1 else x), info
