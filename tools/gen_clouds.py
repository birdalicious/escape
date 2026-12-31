"""Bakes assets/textures/clouds.png, a tileable 1024 px field for the sky shader.
R large masses, G puffs (inverted cell noise, 3 octaves), B fine puffs, A thin high-altitude streaks."""
import sys, os, numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter
from PIL import Image
N = 1024; rng = np.random.default_rng(77)
yy, xx = np.mgrid[0:N, 0:N]; P = np.stack([(xx.ravel() + .5) / N, (yy.ravel() + .5) / N], 1)
def norm(a, lo=0.5, hi=99.5):
    p, q = np.percentile(a, [lo, hi]); return np.clip((a - p) / (q - p), 0, 1)
def cells(k):                                   # round heaps: 1 in the middle of a cell, 0 at its rim
    g = (np.stack(np.meshgrid(np.arange(k), np.arange(k)), -1).reshape(-1, 2) + rng.uniform(.08, .92, (k * k, 2))) / k
    d, _ = cKDTree(g % 1.0, boxsize=1.0).query(P, k=1); d = d.reshape(N, N) * k; return np.clip(1 - d * d * 1.15, 0, 1)
def field(lo, hi, slope, ax=1.0, ay=1.0):       # tileable band-limited noise
    f = np.fft.fftfreq(N) * N; fx, fy = np.meshgrid(f / ax, f / ay); r = np.hypot(fx, fy); a = np.where((r >= lo) & (r <= hi), np.maximum(r, 1e-6) ** -slope, 0)
    return norm(np.real(np.fft.ifft2(a * np.exp(2j * np.pi * rng.random((N, N))))))
R = field(1.5, 9, 0.9)
G = norm(cells(11) * 0.55 + cells(23) * 0.28 + cells(47) * 0.17)
B = norm(cells(61) * 0.55 + cells(113) * 0.30 + cells(211) * 0.15)
A = norm(field(2, 90, 1.25, 1.0, 5.0) * field(1.5, 6, 0.8))
im = Image.fromarray((np.stack([R, G, B, A], -1) * 255 + .5).astype(np.uint8), 'RGBA')
out = os.path.join(os.path.dirname(__file__), '..', 'assets', 'textures', 'clouds.png'); im.save(out); print(out, im.size)
if len(sys.argv) > 1: Image.fromarray(np.hstack([np.hstack([(c[:512, :512] * 255).astype(np.uint8)]) for c in (R, G, B, A)])).save(sys.argv[1])
