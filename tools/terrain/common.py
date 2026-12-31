"""Shared helpers of the terrain baker: grids, noise, sampling, yaw maths, oriented boxes, footprints.

World: metres, +X east, +Z south (-Z north), y up. Arrays are indexed [row, col] = [z, x], row 0 = north, texel centres.
Yaw follows Godot: degrees about +Y, positive = counter-clockwise seen from above, 0 = model front towards -Z (north).
"""
import os
for _v in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import math, time
import numpy as np
try:
    from numba import njit, prange
except ImportError as e:
    raise SystemExit("The terrain baker needs numba:  bpython -m pip install numba") from e

SIZE = 15360.0
HALF = SIZE / 2
SEED = 7411

_T0 = time.time()
def log(*a):
    print(f"[{time.time() - _T0:6.1f}s]", *a, flush=True)


# ---------------------------------------------------------------- yaw
def fwd(yaw):
    """(x, z) of the model's front for a Godot yaw in degrees."""
    r = math.radians(yaw)
    return -math.sin(r), -math.cos(r)

def right(yaw):
    r = math.radians(yaw)
    return math.cos(r), -math.sin(r)

def yaw_of(dx, dz):
    """Yaw whose front points along (dx, dz)."""
    return math.degrees(math.atan2(-dx, -dz))

def norm_yaw(y):
    return (y + 180.0) % 360.0 - 180.0

def to_world(cx, cz, yaw, u, v):
    """Local (u right, v forward) -> world (x, z)."""
    fx, fz = fwd(yaw); rx, rz = right(yaw)
    return cx + u * rx + v * fx, cz + u * rz + v * fz

def to_local(cx, cz, yaw, x, z):
    fx, fz = fwd(yaw); rx, rz = right(yaw)
    dx, dz = x - cx, z - cz
    return dx * rx + dz * rz, dx * fx + dz * fz


# ---------------------------------------------------------------- noise (gradient noise, hashed lattice)
@njit(cache=True, inline='always')
def _hash(ix, iz, seed):
    h = (ix * 374761393 + iz * 668265263 + seed * 974634777) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 2246822519) & 0xFFFFFFFF
    return h ^ (h >> 13)

@njit(cache=True, inline='always')
def hash01(ix, iz, seed):
    return _hash(ix, iz, seed) / 4294967296.0

@njit(cache=True, inline='always')
def _grad(ix, iz, seed, fx, fz):
    a = _hash(ix, iz, seed) * (2.0 * math.pi / 4294967296.0)
    return math.cos(a) * fx + math.sin(a) * fz

@njit(cache=True)
def gnoise(x, z, seed):
    """Gradient noise, about -0.7..0.7, unit wavelength."""
    ix = math.floor(x); iz = math.floor(z)
    fx = x - ix; fz = z - iz
    ix = int(ix); iz = int(iz)
    u = fx * fx * fx * (fx * (fx * 6 - 15) + 10); v = fz * fz * fz * (fz * (fz * 6 - 15) + 10)
    a = _grad(ix, iz, seed, fx, fz); b = _grad(ix + 1, iz, seed, fx - 1, fz)
    c = _grad(ix, iz + 1, seed, fx, fz - 1); d = _grad(ix + 1, iz + 1, seed, fx - 1, fz - 1)
    return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v

@njit(cache=True)
def fbm(x, z, octaves, gain, seed):
    s = 0.0; amp = 1.0; tot = 0.0
    for o in range(octaves):
        s += amp * gnoise(x, z, seed + o * 131); tot += amp
        x = x * 2.03 + 17.3; z = z * 2.03 - 9.1; amp *= gain
    return s / tot * 1.55

@njit(cache=True, parallel=True)
def fbm_grid(res, x0, z0, cell, wavelength, octaves, gain, seed):
    """fBm sampled at texel centres, roughly -1..1."""
    out = np.empty((res, res), np.float32)
    for j in prange(res):
        z = (z0 + (j + 0.5) * cell) / wavelength
        for i in range(res):
            out[j, i] = fbm((x0 + (i + 0.5) * cell) / wavelength, z, octaves, gain, seed)
    return out

def noise_map(res, wavelength, octaves=4, gain=0.5, seed=0, half=HALF):
    return fbm_grid(res, -half, -half, 2 * half / res, float(wavelength), octaves, gain, SEED * 7 + seed)


# ---------------------------------------------------------------- sampling
@njit(cache=True)
def _bil(a, fx, fz):
    n = a.shape[0]
    fx = min(max(fx, 0.0), n - 1.0); fz = min(max(fz, 0.0), n - 1.0)
    i = min(int(fx), n - 2); j = min(int(fz), n - 2)
    u = fx - i; v = fz - j
    return (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v

@njit(cache=True)
def bil(a, x, z, half=HALF):
    """Bilinear sample of a square grid covering +-half at world (x, z)."""
    c = 2 * half / a.shape[0]
    return _bil(a, (x + half) / c - 0.5, (z + half) / c - 0.5)

@njit(cache=True, parallel=True)
def bil_many(a, xs, zs, half=HALF):
    out = np.empty(xs.shape[0], np.float32)
    for k in prange(xs.shape[0]):
        out[k] = bil(a, xs[k], zs[k], half)
    return out

@njit(cache=True, inline='always')
def _cub(a, b, c, d, t):
    return b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))

@njit(cache=True)
def bicubic(a, x, z, half=HALF):
    n = a.shape[0]; c = 2 * half / n
    fx = (x + half) / c - 0.5; fz = (z + half) / c - 0.5
    i = int(math.floor(fx)); j = int(math.floor(fz)); u = fx - i; v = fz - j
    r0 = 0.0; r1 = 0.0; r2 = 0.0; r3 = 0.0
    i0 = min(max(i - 1, 0), n - 1); i1 = min(max(i, 0), n - 1); i2 = min(max(i + 1, 0), n - 1); i3 = min(max(i + 2, 0), n - 1)
    j0 = min(max(j - 1, 0), n - 1); j1 = min(max(j, 0), n - 1); j2 = min(max(j + 1, 0), n - 1); j3 = min(max(j + 2, 0), n - 1)
    r0 = _cub(a[j0, i0], a[j0, i1], a[j0, i2], a[j0, i3], u); r1 = _cub(a[j1, i0], a[j1, i1], a[j1, i2], a[j1, i3], u)
    r2 = _cub(a[j2, i0], a[j2, i1], a[j2, i2], a[j2, i3], u); r3 = _cub(a[j3, i0], a[j3, i1], a[j3, i2], a[j3, i3], u)
    return _cub(r0, r1, r2, r3, v)

@njit(cache=True, parallel=True)
def resample(a, half_in, res, half_out, warp=0.0, wl=300.0, seed=0):
    """Bicubic resample to res^2 over +-half_out, optionally with a noise warp (metres) that hides grid alignment."""
    out = np.empty((res, res), np.float32); c = 2 * half_out / res
    for j in prange(res):
        z = -half_out + (j + 0.5) * c
        for i in range(res):
            x = -half_out + (i + 0.5) * c; xx = x; zz = z
            if warp > 0:
                xx += warp * fbm(x / wl, z / wl, 3, 0.5, seed); zz += warp * fbm(x / wl + 71.7, z / wl - 33.1, 3, 0.5, seed + 9)
            out[j, i] = bicubic(a, xx, zz, half_in)
    return out

def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def axis(res, half=HALF):
    c = 2 * half / res
    return -half + (np.arange(res) + 0.5) * c

def mesh(res, half=HALF):
    a = axis(res, half).astype(np.float32)
    return np.meshgrid(a, a)          # X, Z  indexed [row, col]


# ---------------------------------------------------------------- polylines
def resample_line(p, step, keep_ends=True):
    p = np.asarray(p, float); d = np.hypot(*np.diff(p, axis=0).T); s = np.r_[0, np.cumsum(d)]
    if s[-1] < 1e-6: return p[:1].copy()
    n = max(1, int(round(s[-1] / step))); t = np.linspace(0, s[-1], n + 1)
    return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], 1)

def line_len(p):
    p = np.asarray(p, float); return float(np.hypot(*np.diff(p, axis=0).T).sum())

def smooth_line(p, sigma, step=8.0):
    """Gaussian smoothing with fixed end points (sigma in metres); returns points `step` apart."""
    from scipy.ndimage import gaussian_filter1d
    q = resample_line(p, step)
    if len(q) < 5: return q
    s = sigma / step; n = int(4 * s) + 2
    ext = np.concatenate([2 * q[0] - q[1:n + 1][::-1], q, 2 * q[-1] - q[-n - 1:-1][::-1]]) if len(q) > n + 1 else None
    if ext is None:
        n = len(q) - 1
        ext = np.concatenate([2 * q[0] - q[1:][::-1], q, 2 * q[-1] - q[:-1][::-1]])
    r = gaussian_filter1d(ext, s, axis=0, mode="nearest")[n:n + len(q)]
    r[0], r[-1] = q[0], q[-1]
    return r

def tangents(p):
    p = np.asarray(p, float); t = np.gradient(p, axis=0); return t / np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]


# ---------------------------------------------------------------- oriented boxes: (cx, cz, half_width, half_depth, yaw_deg)
@njit(cache=True)
def box_sep(ax, az, aw, ad, ayaw, bx, bz, bw, bd, byaw):
    """Largest separating-axis gap of two boxes; > 0 = apart by at least that much, < 0 = overlap depth."""
    dx = bx - ax; dz = bz - az; best = -1e9
    r = math.pi / 180
    ca, sa, cb, sb = math.cos(ayaw * r), math.sin(ayaw * r), math.cos(byaw * r), math.sin(byaw * r)
    arx, arz, afx, afz = ca, -sa, -sa, -ca
    brx, brz, bfx, bfz = cb, -sb, -sb, -cb
    for k in range(4):
        if k == 0: ux, uz = arx, arz
        elif k == 1: ux, uz = afx, afz
        elif k == 2: ux, uz = brx, brz
        else: ux, uz = bfx, bfz
        d = abs(dx * ux + dz * uz) - (aw * abs(arx * ux + arz * uz) + ad * abs(afx * ux + afz * uz)
                                      + bw * abs(brx * ux + brz * uz) + bd * abs(bfx * ux + bfz * uz))
        if d > best: best = d
    return best

@njit(cache=True)
def pt_box(px, pz, cx, cz, hw, hd, yaw):
    """Signed distance of a point to a box."""
    r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r); dx, dz = px - cx, pz - cz
    qx = abs(dx * c - dz * s) - hw; qz = abs(-dx * s - dz * c) - hd
    return math.hypot(max(qx, 0.0), max(qz, 0.0)) + min(max(qx, qz), 0.0)

@njit(cache=True)
def seg_box(x0, z0, x1, z1, cx, cz, hw, hd, yaw):
    """Distance from a segment to a box (0 when they touch)."""
    r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r)
    dx, dz = x0 - cx, z0 - cz; ax, ay = dx * c - dz * s, -dx * s - dz * c
    dx, dz = x1 - cx, z1 - cz; bx, by = dx * c - dz * s, -dx * s - dz * c
    # clip test
    t0, t1 = 0.0, 1.0; hit = True; ex, ey = bx - ax, by - ay
    for k in range(2):
        a, e, h = (ax, ex, hw) if k == 0 else (ay, ey, hd)
        if abs(e) < 1e-9:
            if abs(a) > h: hit = False
        else:
            u, v = (-h - a) / e, (h - a) / e
            if u > v: u, v = v, u
            t0 = max(t0, u); t1 = min(t1, v)
    if hit and t0 <= t1: return 0.0
    best = 1e18; L = ex * ex + ey * ey
    for k in range(4):                                     # box corners to segment
        px = hw if k & 1 else -hw; py = hd if k & 2 else -hd
        t = 0.0 if L < 1e-12 else min(max(((px - ax) * ex + (py - ay) * ey) / L, 0.0), 1.0)
        best = min(best, math.hypot(ax + t * ex - px, ay + t * ey - py))
    for k in range(2):                                     # segment ends to box
        px, py = (ax, ay) if k == 0 else (bx, by)
        best = min(best, math.hypot(max(abs(px) - hw, 0.0), max(abs(py) - hd, 0.0)))
    return best

@njit(cache=True)
def pt_seg(px, pz, ax, az, bx, bz):
    ex, ez = bx - ax, bz - az; L = ex * ex + ez * ez
    t = 0.0 if L < 1e-12 else min(max(((px - ax) * ex + (pz - az) * ez) / L, 0.0), 1.0)
    return math.hypot(ax + t * ex - px, az + t * ez - pz)
