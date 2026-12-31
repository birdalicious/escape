"""Measurements and spectrogram contact sheets (the "ears" of this toolchain).

    bpython tools/audio/analysis.py out.png weapons/rifle_556_close_1 'vehicles/car_*' ...     # contact sheet
"""
import glob, os, sys
import numpy as np
from scipy.fft import rfft, rfftfreq
from dsp import SR, db, loud, ns, read_wav

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "audio"))


def power(x):
    X = np.abs(rfft(x * 1.0, max(len(x), 4096))) ** 2
    return rfftfreq(max(len(x), 4096), 1 / SR), X


def centroid(x):
    f, p = power(x)
    return float((f * p).sum() / (p.sum() + 1e-30))


def rolloff(x, share=0.9):
    f, p = power(x)
    c = np.cumsum(p)
    return float(f[np.searchsorted(c, share * c[-1])])


def above(x, fc):
    """Energy above fc relative to the total, in dB."""
    f, p = power(x)
    return float(10 * np.log10(p[f >= fc].sum() / (p.sum() + 1e-30) + 1e-12))


def envelope(x, win=0.005):
    k = max(1, ns(win))
    m = len(x) // k
    return np.sqrt(np.mean(x[:m * k].reshape(m, k) ** 2, 1) + 1e-20), k / SR


def decay(x, drop=30.0):
    """Time from the energy maximum until 1 - 10^(-drop/10) of the remaining energy has passed (Schroeder)."""
    e, dt = envelope(x, 0.002)
    i = int(np.argmax(e))
    s = np.cumsum((e[i:] ** 2)[::-1])[::-1]
    s = 10 * np.log10(s / s[0] + 1e-15)
    j = np.argmax(s < -drop)
    return float((j if s[j] < -drop else len(s)) * dt)


def crest(x, win=None):
    p = np.abs(x).max()
    if win:
        c = np.cumsum(np.r_[0, x * x])
        k = min(ns(win), len(x) - 1)
        return float(db(p) - 10 * np.log10(((c[k:] - c[:-k]) / k).max() + 1e-15))
    return float(db(p) - 10 * np.log10(np.mean(x * x) + 1e-15))


def melspec(x, frames=24, bandsn=24, fmin=50, fmax=16000):
    """Coarse log spectrogram on a fixed grid (dB, floor -60 re max) to compare two sounds."""
    n = len(x)
    w = 1024
    pad = np.pad(x, (w // 2, w // 2))
    pos = np.linspace(0, n - 1, frames * 4).astype(int)
    S = np.abs(rfft(pad[pos[:, None] + np.arange(w)] * np.hanning(w), axis=1)) ** 2
    f = rfftfreq(w, 1 / SR)
    edges = np.geomspace(fmin, fmax, bandsn + 1)
    B = np.stack([S[:, (f >= a) & (f < b)].sum(1) if ((f >= a) & (f < b)).any() else S[:, np.argmin(np.abs(f - np.sqrt(a * b)))]
                  for a, b in zip(edges[:-1], edges[1:])], 1)
    B = B.reshape(frames, 4, bandsn).mean(1)
    L = 10 * np.log10(B + 1e-12)
    return np.maximum(L - L.max(), -60)


def distance(x, y):
    """Mean absolute log-spectrogram difference in dB (level independent). 0 = identical."""
    a, b = melspec(x), melspec(y)
    w = np.maximum(a, b) > -50
    return float(np.abs(a - b)[w].mean())


def pitch(x, fmin=60, fmax=900, win=0.04, hop=0.01):
    """f0 track by normalised autocorrelation -> (times, f0 or nan, clarity)."""
    w = ns(win)
    h = ns(hop)
    out = []
    for i in range(0, max(1, len(x) - w), h):
        s = x[i:i + w] - x[i:i + w].mean()
        e = np.sqrt(np.mean(s * s))
        S = np.abs(rfft(s * np.hanning(w), 4 * w)) ** 2
        a = np.fft.irfft(S)[:w]
        ww = np.fft.irfft(np.abs(rfft(np.hanning(w), 4 * w)) ** 2)[:w]
        a = a / (a[0] + 1e-20) / np.maximum(ww / ww[0], 1e-3)
        lo, hi = int(SR / fmax), min(int(SR / fmin), int(0.75 * w))
        seg = a[lo:hi]
        k = int(np.argmax(seg * (1 - 0.0002 * np.arange(len(seg)))))
        out.append(((i + w / 2) / SR, SR / (lo + k) if seg[k] > 0.45 and e > 0.01 else np.nan, float(seg[k])))
    return tuple(np.array(c) for c in zip(*out))


# ---------------------------------------------------------------- pictures
_CM = np.array([[0, 0, 4], [28, 16, 68], [79, 18, 123], [129, 37, 129], [181, 54, 122], [229, 80, 100], [251, 135, 97],
                [254, 194, 135], [252, 253, 191]], float)


def colormap(v):
    v = np.clip(v, 0, 1) * (len(_CM) - 1)
    i = np.minimum(v.astype(int), len(_CM) - 2)
    return (_CM[i] + (_CM[i + 1] - _CM[i]) * (v - i)[..., None]).astype(np.uint8)


def spectrogram(x, cols, rows, fmin=30.0, fmax=20000.0, rng_db=70.0):
    """Log-frequency, three window sizes: long for the lows, short for the highs."""
    n = len(x)
    fr = np.geomspace(fmin, fmax, rows)
    out = np.zeros((rows, cols))
    pos = ((np.arange(cols) + 0.5) * n / cols).astype(int)
    for w, lo, hi in ((4096, 0, 260), (1024, 260, 2600), (256, 2600, 1e9)):
        pad = np.pad(x, (w, w))
        S = np.abs(rfft(pad[pos[:, None] + w // 2 + np.arange(w)] * np.hanning(w), axis=1)) / (w / 4)
        f = rfftfreq(w, 1 / SR)
        sel = np.where((fr >= lo) & (fr < hi))[0]
        for i in sel:
            out[i] = np.interp(fr[i], f, np.arange(len(f))) * 0
            k = fr[i] / (SR / w)
            a = int(k)
            out[i] = S[:, a] * (1 - (k - a)) + S[:, min(a + 1, len(f) - 1)] * (k - a)
    d = db(out * np.sqrt(fr / 300.0)[:, None])                      # +3 dB/oct so pink noise looks flat
    d -= d.max()
    return np.clip(1 + d / rng_db, 0, 1)[::-1]


def sheet(paths, out, cols=5, cw=300, sh=150, wh=46, seconds=None):
    from PIL import Image, ImageDraw, ImageFont
    f1 = ImageFont.load_default(12)
    f2 = ImageFont.load_default(10)
    th = 30
    ch = sh + wh + th + 6
    rows = (len(paths) + cols - 1) // cols
    im = Image.new("RGB", (cols * cw, rows * ch), (18, 18, 22))
    dr = ImageDraw.Draw(im)
    for i, p in enumerate(paths):
        x, _ = load(p)
        if x.ndim > 1:
            x = x.mean(1)
        ox, oy = (i % cols) * cw + 3, (i // cols) * ch
        w = cw - 6
        dur = len(x) / SR
        full = int(w * min(1, dur / seconds)) if seconds else w
        full = max(full, 8)
        im.paste(Image.fromarray(colormap(spectrogram(x, full, sh))), (ox, oy + th + wh))
        for f, lab in ((100, "100"), (1000, "1k"), (10000, "10k")):
            y = oy + th + wh + int(sh * (1 - np.log(f / 30) / np.log(20000 / 30)))
            dr.line((ox, y, ox + full, y), fill=(90, 120, 120))
            dr.text((ox + 2, y - 11), lab, font=f2, fill=(150, 190, 190))
        ed = np.linspace(0, len(x), full + 1).astype(int)
        mid = oy + th + wh // 2
        for k in range(full):
            s = x[ed[k]:max(ed[k + 1], ed[k] + 1)]
            dr.line((ox + k, mid - s.max() * wh / 2, ox + k, mid - s.min() * wh / 2), fill=(120, 200, 140))
        dr.text((ox, oy + 2), os.path.splitext(os.path.basename(p))[0], font=f1, fill=(240, 240, 240))
        dr.text((ox, oy + 16), "%.2fs c%.0f r90 %.0f d30 %.0fms cr %.1f L%.1f" % (
            dur, centroid(x), rolloff(x), decay(x) * 1000, crest(x), loud(x)), font=f2, fill=(180, 180, 190))
    im.save(out)
    print("sheet", out, im.size)


def load(p):
    if p.endswith(".ogg"):
        import subprocess
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        return np.frombuffer(raw, "<f4").astype(float).reshape(-1, 2), {"channels": 2, "sr": SR}
    return read_wav(p)


def expand(args):
    out = []
    for a in args:
        c = a if os.path.isabs(a) else os.path.join(ROOT, a)
        hits = sorted(glob.glob(c + ".wav") + glob.glob(c + ".ogg") + (glob.glob(c) if c[-4:] in (".wav", ".ogg") else []))
        out += hits
    return out


if __name__ == "__main__":
    kw = {}
    a = sys.argv[1:]
    for o in [v for v in a if v.startswith("--")]:
        k, v = o[2:].split("=")
        kw[k] = float(v) if k == "seconds" else int(v)
        a.remove(o)
    sheet(expand(a[1:]), a[0], **kw)
