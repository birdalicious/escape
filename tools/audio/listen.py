#!/usr/bin/env python3
"""Measures and draws recordings of the running game (tests/test_audio.gd).
usage: listen.py DIR [sheet.png]"""
import glob, os, sys, wave
import numpy as np
from PIL import Image, ImageDraw

W, H = 620, 190


def load(p):
    w = wave.open(p)
    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float).reshape(-1, w.getnchannels()) / 32768
    return x, w.getframerate()


def db(v):
    return 20 * np.log10(max(v, 1e-6))


def onsets(m, sr):
    """Times at which the level jumps by 12 dB within 20 ms."""
    n = int(sr * .01)
    e = np.sqrt((m[: len(m) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-6
    l = 20 * np.log10(e)
    r = []
    for i in range(2, len(l)):
        if l[i] - l[max(0, i - 6):i].max() > 9 and l[i] > -55 and (not r or i - r[-1] > 8):
            r.append(i)
    return [round(i * .01, 2) for i in r]


def picture(m, sr, title):
    n = 1024
    hop = max(1, (len(m) - n) // W)
    win = np.hanning(n)
    cols = np.stack([np.abs(np.fft.rfft(m[i * hop:i * hop + n] * win)) / (n / 4) for i in range(min(W, (len(m) - n) // hop))], 1)
    f = np.geomspace(40, min(16000, sr / 2 * .95), H)
    idx = np.clip((f * n / sr).astype(int), 0, n // 2)
    s = 20 * np.log10(cols[idx][::-1] + 1e-6)
    v = np.clip((s + 95) / 85, 0, 1)
    rgb = np.stack([np.clip(v * 2.2, 0, 1), np.clip(v * 2.2 - .7, 0, 1), np.clip(.25 * np.sin(v * np.pi) + np.clip(v * 3 - 2, 0, 1), 0, 1)], -1)
    im = Image.fromarray((rgb * 255).astype("u1")).resize((W, H))
    d = ImageDraw.Draw(im)
    d.text((5, 3), title, fill="white")
    for t in range(0, int(len(m) / sr) + 1, 2):
        d.line((t * sr / hop, H - 6, t * sr / hop, H), fill="white")
    for q in (100, 1000, 5000):
        y = H - np.searchsorted(f, q)
        d.text((W - 32, y - 5), "%g k" % (q / 1000), fill=(150, 200, 255))
    return im


ims = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], "*.wav")), key=os.path.getmtime):
    x, sr = load(p)
    m = x.mean(1)
    n = os.path.basename(p)[:-4]
    k = int(sr * .05)
    fr = np.sqrt((m[: len(m) // k * k].reshape(-1, k) ** 2).mean(1)) + 1e-7
    fd = 20 * np.log10(fr)
    clip = (np.abs(x) > .985).mean() * 100
    spec = np.abs(np.fft.rfft(m * np.hanning(len(m)))) ** 2
    fq = np.fft.rfftfreq(len(m), 1 / sr)
    cen = (spec * fq).sum() / max(spec.sum(), 1e-12)
    print("%-20s %5.1f s  peak %6.1f  rms %6.1f  quiet %6.1f  loud %6.1f dB  clip %.2f %%  centre %5.0f Hz  left-right %+5.1f dB  onsets %s" % (
        n, len(m) / sr, db(np.abs(x).max()), db(np.sqrt((m ** 2).mean())), np.percentile(fd, 10), np.percentile(fd, 98), clip, cen,
        db(np.sqrt((x[:, 0] ** 2).mean())) - db(np.sqrt((x[:, -1] ** 2).mean())), onsets(m, sr)[:14]))
    ims.append(picture(m, sr, "%s  %.0f s  peak %.0f dB" % (n, len(m) / sr, db(np.abs(x).max()))))
if len(sys.argv) > 2 and ims:
    c = 2
    r = (len(ims) + c - 1) // c
    sh = Image.new("RGB", (c * (W + 4), r * (H + 4)))
    for i, im in enumerate(ims):
        sh.paste(im, (i % c * (W + 4), i // c * (H + 4)))
    sh.save(sys.argv[2])
