"""Bakes the shared tiling noise texture used by surface shaders, terrain and effects."""
import numpy as np, os, sys
from PIL import Image
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures"); os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(11); N = 1024
fx = np.fft.fftfreq(N)*N; F = np.hypot(*np.meshgrid(fx, fx))
def band(lo, hi, slope):
    s = np.fft.fft2(rng.standard_normal((N, N))); w = np.where((F >= lo) & (F <= hi), 1/np.maximum(F, 1)**slope, 0); a = np.fft.ifft2(s*w).real
    r = a.argsort(axis=None).argsort().reshape(N, N)/(N*N-1.0); return r   # rank-equalised: threshold t covers exactly (1-t)
R = band(2, 60, 1.8); G = band(3, 26, 1.2); B = band(5, 90, 1.5); A = band(60, 480, 0.2)
Image.fromarray((np.stack([R, G, B, A], -1)*255).astype(np.uint8), "RGBA").save(os.path.join(out, "noise.png")); print("noise.png ok")
