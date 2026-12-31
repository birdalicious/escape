"""Natural terrain of gloopnarus: painted uplift + stream-power erosion (real drainage), then valley floors, coast, lakes, detail."""
from common import *
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

EXT = 9120.0                      # simulated half size: the map plus 1440 m, so nothing odd happens at the map edge
MAXH = 560.0

# ---- design sketch, in km (x east, z south) ----
COAST = [(-12, 5.2), (-7.7, 5.35), (-6.6, 5.2), (-5.6, 5.35), (-4.9, 5.0), (-4.5, 4.75), (-4.1, 5.0), (-3.6, 5.6), (-3.0, 5.75), (-2.5, 6.15), (-2.2, 6.6),
         (-1.7, 6.5), (-1.5, 5.9), (-1.2, 5.35), (-0.6, 4.95), (0.1, 5.0), (0.6, 5.3), (1.2, 5.35), (1.9, 5.7), (2.4, 6.2), (3.0, 6.1), (3.2, 5.4), (3.35, 4.75),
         (3.6, 5.3), (4.1, 5.6), (4.9, 5.35), (5.3, 5.8), (5.9, 5.7), (5.95, 5.0), (5.5, 4.4), (5.6, 3.5), (5.9, 2.6), (6.5, 2.1), (6.7, 1.5), (6.3, 1.1),
         (5.6, 0.9), (5.1, 0.35), (5.15, -0.3), (5.6, -0.8), (5.9, -1.6), (6.45, -2.2), (6.5, -3.0), (5.95, -3.5), (5.7, -4.1), (6.2, -4.7), (6.3, -5.6),
         (6.8, -6.3), (6.7, -7.7), (6.9, -12)]
ISLETS = [(-3.9, 6.55, .24, .13), (0.75, 6.55, .15, .10), (4.35, 6.75, .30, .17), (6.75, 3.75, .15, .25), (6.6, -0.35, .12, .19), (7.15, -4.3, .16, .24)]
# main rivers, source -> mouth
RIVERS = [
    [(-6.9, -7.3), (-5.4, -5.9), (-4.4, -4.6), (-3.1, -3.9), (-2.1, -2.7), (-2.5, -1.1), (-1.5, 0.4), (-1.9, 2.1), (-0.8, 3.4), (-0.5, 4.95)],
    [(-0.7, -7.0), (0.7, -5.7), (1.4, -4.2), (2.8, -3.4), (3.3, -2.0), (4.3, -1.1), (5.1, 0.0)],
    [(-7.6, -3.7), (-6.1, -2.5), (-5.3, -0.9), (-5.7, 0.8), (-4.9, 2.2), (-5.1, 3.5), (-4.5, 4.75)],
    [(0.5, -1.0), (1.1, 0.4), (2.4, 1.1), (2.5, 2.5), (3.5, 3.4), (3.35, 4.75)],
    [(2.9, -7.4), (3.8, -6.1), (4.8, -5.2), (5.7, -4.1)],
    [(-0.1, -3.7), (-1.0, -2.7), (-2.1, -2.2)], [(-4.0, -1.7), (-3.5, -0.2), (-2.3, 0.6), (-1.6, 1.2)], [(1.0, 2.0), (0.2, 2.9), (-0.7, 3.8)],
    [(-7.9, 1.6), (-6.9, 2.8), (-6.6, 4.1), (-6.7, 5.2)], [(4.6, 1.5), (3.5, 2.2), (2.6, 2.6)], [(-3.4, -7.4), (-3.7, -5.8), (-4.1, -4.8)]]
# highlands: x, z, radius along, radius across, direction deg (0 = east), strength (1 = the northern massif)
HILLS = [(-1.9, -6.1, 1.5, .95, 20, 1.0), (-4.9, -7.4, 1.3, .8, -10, .78), (1.9, -6.7, 1.3, .8, 50, .74), (0.0, -4.9, .7, .6, 0, .5), (-7.3, -5.6, 1.0, .9, 0, .72),
         (-6.9, -1.3, 1.5, .8, 70, .64), (-4.0, -2.9, .9, .55, 35, .50), (0.5, -2.6, 1.3, .75, -55, .62), (2.0, -1.4, .8, .6, 20, .40), (-3.7, 1.6, 1.4, .75, 75, .47),
         (-3.0, 4.2, 1.2, .7, -70, .42), (0.5, 1.2, 1.0, .7, -80, .40), (1.2, 4.0, 1.4, .8, 60, .46), (4.6, 0.5, .6, .5, 0, .26), (4.6, 3.5, 1.3, .7, 80, .44),
         (5.4, -2.6, .9, .6, 70, .36), (3.6, -4.6, .9, .6, -40, .42), (5.6, -6.6, 1.0, .7, 60, .40), (-7.2, 3.5, .9, .6, 80, .34), (-5.8, 4.3, .6, .5, 0, .26), (2.5, -5.2, .8, .5, 60, .5)]
# broad farm basins: x, z, rx, rz, factor on uplift
BASINS = [(-5.4, 0.7, .95, 1.5, .28), (-1.8, 0.5, 1.15, 1.3, .25), (-4.6, -4.9, 1.3, .8, .32), (3.4, -2.2, 1.0, 1.1, .33), (2.6, 2.1, .9, .9, .35),
          (-1.0, 3.9, .9, .8, .35), (4.5, -0.7, .8, .7, .4), (-5.0, 3.6, .7, .9, .42), (4.9, -5.0, .8, .6, .5)]


def _curve(pts, step=.05):
    from scipy.interpolate import splprep, splev
    p = np.asarray(pts, float); tck, _ = splprep(p.T, s=0, k=3); u = np.linspace(0, 1, 400)
    return resample_line(np.stack(splev(u, tck), 1), step)

def _dist_to(pts, X, Z):
    """Distance grid (km) to a polyline, plus the arc parameter 0..1 of the closest vertex."""
    from scipy.spatial import cKDTree
    p = _curve(pts) if len(pts) > 3 else resample_line(np.asarray(pts, float), .05)
    d, i = cKDTree(p).query(np.stack([X.ravel(), Z.ravel()], 1), workers=2)
    return d.reshape(X.shape).astype(np.float32), (i / (len(p) - 1)).reshape(X.shape).astype(np.float32)

def land_mask(res):
    """Land mask on the extended domain (coast sketch bent by noise)."""
    P = 2048; im = Image.new("L", (P, P), 0); d = ImageDraw.Draw(im)
    k = lambda p: ((p[0] * 1000 + 12000) / 24000 * P, (p[1] * 1000 + 12000) / 24000 * P)
    c = _curve(COAST, .04); d.polygon([k(q) for q in c] + [k((-12, -12))], fill=255)
    sd = ndi.distance_transform_edt(np.array(im) > 0) - ndi.distance_transform_edt(np.array(im) == 0)
    sd = ndi.gaussian_filter(sd.astype(np.float32), 2) * (24000 / P)
    a = axis(res, EXT); X, Z = np.meshgrid(a, a); c = 2 * EXT / res
    n = lambda wl, o, s, g=.5: fbm_grid(res, -EXT, -EXT, c, wl, o, g, SEED + s)
    wx = 330 * n(2300, 3, 11) + 170 * n(760, 4, 12, .6); wz = 330 * n(2300, 3, 13) + 170 * n(760, 4, 14, .6)
    f = ndi.map_coordinates(sd, [(Z + wz + 12000) / 24000 * P - .5, (X + wx + 12000) / 24000 * P - .5], order=1, mode="nearest")
    f += 115 * n(430, 4, 15, .6)
    for x, z, rx, rz in ISLETS:
        e = 1 - np.hypot((X + wx * .3 - x * 1000) / (rx * 1000), (Z + wz * .3 - z * 1000) / (rz * 1000))
        f = np.maximum(f, e * min(rx, rz) * 1000 + 25 * n(260, 3, 16))
    land = f > 0
    lab, k = ndi.label(land); size = np.bincount(lab.ravel()); keep = size * c * c > 9000; keep[0] = False      # drop crumbs
    land = keep[lab]; lab, k = ndi.label(~land); size = np.bincount(lab.ravel()); main = size.argmax() if k else 0
    return land | (lab != lab[-1, -1])                                                                            # no enclosed sea


# ---------------------------------------------------------------- erosion
@njit(cache=True)
def _flood(h, sea, eps, order, rcv, hf, jit, dx, step=0):
    """Priority flood from the sea; fills pits, returns receivers (steepest descent) and a downstream-to-upstream order."""
    n = h.shape[0]; N = n * n; h1 = h.ravel(); s1 = sea.ravel()
    hh = np.empty(N + 8, np.float32); hi = np.empty(N + 8, np.int32); m = 0
    seen = np.zeros(N, np.uint8)
    ox = (1, -1, 0, 0, 1, 1, -1, -1); oz = (0, 0, 1, -1, 1, -1, 1, -1)
    for c in range(N):
        if s1[c]:
            seen[c] = 1; rcv[c] = c; hf[c] = h1[c]; j = c // n; i = c - j * n; edge = False
            for k in range(8):
                a, b = i + ox[k], j + oz[k]
                if 0 <= a < n and 0 <= b < n and not s1[b * n + a]: edge = True; break
            if edge:
                p = m; m += 1; v = h1[c]
                while p > 0:
                    q = (p - 1) >> 1
                    if hh[q] <= v: break
                    hh[p] = hh[q]; hi[p] = hi[q]; p = q
                hh[p] = v; hi[p] = c
    cnt = 0
    while m > 0:
        c = hi[0]; v0 = hh[0]; m -= 1; v = hh[m]; w = hi[m]; p = 0
        while True:
            q = 2 * p + 1
            if q >= m: break
            if q + 1 < m and hh[q + 1] < hh[q]: q += 1
            if hh[q] >= v: break
            hh[p] = hh[q]; hi[p] = hi[q]; p = q
        hh[p] = v; hi[p] = w
        if not s1[c]: order[cnt] = c; cnt += 1
        j = c // n; i = c - j * n
        for k in range(8):
            a, b = i + ox[k], j + oz[k]
            if a < 0 or b < 0 or a >= n or b >= n: continue
            d = b * n + a
            if seen[d]: continue
            seen[d] = 1; v = max(h1[d], v0 + eps); hf[d] = v; p = m; m += 1
            while p > 0:
                q = (p - 1) >> 1
                if hh[q] <= v: break
                hh[p] = hh[q]; hi[p] = hi[q]; p = q
            hh[p] = v; hi[p] = d
    for t in range(cnt):
        c = order[t]; j = c // n; i = c - j * n; best = 0.0; r = c
        for k in range(8):
            a, b = i + ox[k], j + oz[k]
            if a < 0 or b < 0 or a >= n or b >= n: continue
            d = b * n + a; s = (hf[c] - hf[d]) / (1.0 if k < 4 else 1.41421356)
            if s > 0:
                s *= 1.0 + jit * hash01(c, k, step)      # a little randomness hides the 8 grid directions
                if s > best: best = s; r = d
        rcv[c] = r
    return cnt

@njit(cache=True)
def _spl(h, hf, U, K, order, rcv, cnt, A, m, dt, dx, n):
    N = n * n; h1 = h.ravel(); U1 = U.ravel(); K1 = K.ravel()
    for c in range(N): A[c] = dx * dx
    for t in range(cnt - 1, -1, -1):
        c = order[t]; A[rcv[c]] += A[c]
    for t in range(cnt):
        c = order[t]; r = rcv[c]
        d = dx if (abs(c - r) == 1 or abs(c - r) == n) else dx * 1.41421356
        F = K1[c] * dt * A[c] ** m / d
        h1[c] = (max(h1[c], hf[c]) + dt * U1[c] + F * h1[r]) / (1 + F)

@njit(cache=True, parallel=True)
def _diffuse(h, sea, k):
    n = h.shape[0]; out = h.copy()
    for j in prange(1, n - 1):
        for i in range(1, n - 1):
            if not sea[j, i]:
                out[j, i] = h[j, i] + k * (h[j, i - 1] + h[j, i + 1] + h[j - 1, i] + h[j + 1, i] - 4 * h[j, i])
    out[0, 1:n - 1] = np.where(sea[0, 1:n - 1], h[0, 1:n - 1], out[1, 1:n - 1]); out[1:n - 1, 0] = np.where(sea[1:n - 1, 0], h[1:n - 1, 0], out[1:n - 1, 1])
    out[n - 1, 1:n - 1] = np.where(sea[n - 1, 1:n - 1], h[n - 1, 1:n - 1], out[n - 2, 1:n - 1]); out[1:n - 1, n - 1] = np.where(sea[1:n - 1, n - 1], h[1:n - 1, n - 1], out[1:n - 1, n - 2])
    return out

def erode(h, sea, U, K, dx, steps, dt, kd, m=.5, jit=.35):
    n = h.shape[0]; N = n * n; h = h.astype(np.float32); order = np.empty(N, np.int32); rcv = np.empty(N, np.int32); hf = np.empty(N, np.float32); A = np.empty(N, np.float64)
    for it in range(steps):
        cnt = _flood(h, sea, 1e-3, order, rcv, hf, jit, dx, it); _spl(h, hf, U, K, order, rcv, cnt, A, m, dt, dx, n)
        if kd: h = _diffuse(h, sea, kd)
    cnt = _flood(h, sea, 1e-3, order, rcv, hf, 0.0, dx)
    return h, A.reshape(n, n).astype(np.float32), rcv.copy(), order[:cnt].copy()


def uplift(res):
    """Painted uplift 0..1 and the initial surface."""
    a = axis(res, EXT) / 1000; X, Z = np.meshgrid(a, a); c = 2 * EXT / res
    n = lambda wl, o, s, g=.5: fbm_grid(res, -EXT, -EXT, c, wl, o, g, SEED + s)
    X = X + .38 * n(2600, 3, 21) + .12 * n(700, 2, 22); Z = Z + .38 * n(2600, 3, 23) + .12 * n(700, 2, 24)
    U = np.full((res, res), .20, np.float32) + .06 * np.clip(-Z / 7, -1, 1) + .13 * n(1300, 3, 28)
    acc = np.zeros_like(U)
    for x, z, ra, rb, ang, s in HILLS:
        r = math.radians(ang); a_, b_ = (X - x) * math.cos(r) - (Z - z) * math.sin(r), (X - x) * math.sin(r) + (Z - z) * math.cos(r)
        g = s * np.exp(-((a_ / ra) ** 2 + (b_ / rb) ** 2) ** 1.5 * .45); acc = np.maximum(acc, g) + .3 * np.minimum(acc, g)
    U = U + acc * (.82 + .75 * n(1150, 4, 27))
    for x, z, rx, rz, f in BASINS:
        e = np.exp(-(((X - x) / rx) ** 2 + ((Z - z) / rz) ** 2) ** 1.5 * .7); U *= 1 - (1 - f) * e
    U *= 1 + .3 * n(2100, 3, 25)
    riv = np.full_like(U, 1e9)
    for r in RIVERS:
        d, t = _dist_to(r, X, Z); riv = np.minimum(riv, d + .15 * (1 - t))
    h0 = 520 * U * (1 - .85 * np.exp(-(riv / .55) ** 2)) + 60 * n(900, 5, 26, .55) * np.clip(riv, .15, 1)
    return np.clip(U, .03, 1.4), np.maximum(h0, 1.0), riv


def run_erosion():
    r0 = 608; land = land_mask(1216); U, h, riv = uplift(r0); l0 = land.reshape(r0, 2, r0, 2).mean((1, 3)) > .5
    dx = 2 * EXT / r0; K0 = 1.0; n = lambda res, wl, o, s: fbm_grid(res, -EXT, -EXT, 2 * EXT / res, wl, o, .5, SEED + s)
    K = K0 * np.exp(.55 * n(r0, 1100, 3, 31)); Us = 92.0
    h[~l0] = 0
    h, A, _, _ = erode(h, ~l0, U * Us, K, dx, 70, .03, .10); log("erosion 30 m done, max", h.max())
    r1 = 1216; dx = 2 * EXT / r1
    up = lambda a, r: np.maximum(resample(a.astype(np.float32), EXT, r, EXT), 0)
    h = up(h, r1); h[~land] = 0; U1 = np.maximum(up(U, r1), .02); K1 = up(K, r1) * np.exp(.35 * n(r1, 260, 3, 32))
    h, A, rcv, order = erode(h, ~land, U1 * Us, K1, dx, 26, .02, .12); log("erosion 15 m done, max", h.max())
    return dict(h=h, A=A, rcv=rcv, order=order, land=land, U=U1)


# ---------------------------------------------------------------- valley floors, rivers
def valley_floors(e):
    """Compress the summits to MAXH, widen the valley floors with the size of their river, return the river polylines."""
    h, A, land = e["h"], e["A"], e["land"]; n = h.shape[0]; dx = 2 * EXT / n
    H = 780.0; h = H * (1 - np.exp(-h / H)); h *= min(1.0, MAXH / h.max()); h[~land] = 0
    out = h.copy()
    for lo, hi in ((1.2e6, 4e6), (4e6, 14e6), (14e6, 40e6), (40e6, 1e12)):
        riv = land & (A > lo) & (A <= hi * 1.5)
        if not riv.any(): continue
        d, (jj, ii) = ndi.distance_transform_edt(~riv, return_indices=True); d = d * dx
        W = ndi.gaussian_filter(np.clip(75 * (A[jj, ii] / 1e6) ** .42, 60, 430), 5); t = d / W; base = ndi.gaussian_filter(h[jj, ii], 5)
        fl = base + .010 * d + 26 * np.maximum(t - .55, 0) ** 2 + 60 * np.maximum(t - 1.2, 0) ** 2
        k = 9.0; m = np.where(t < 3, -k * np.logaddexp(-out / k, -fl / k), out)             # soft minimum
        out = np.where(land, np.minimum(out, m + k * np.log(2) * np.exp(-np.abs(out - fl) / (2 * k))), 0).astype(np.float32)
    s = ndi.gaussian_filter(out, 1.2); out[land] = (.45 * out + .55 * s)[land]
    e["h"] = out
    return e

def river_lines(e, amin=1.6e6):
    """Trace rivers downstream as smooth polylines [(x, z, bed, half width)] in metres."""
    h, A, rcv, land = e["h"].ravel(), e["A"].ravel(), e["rcv"], e["land"].ravel(); n = e["h"].shape[0]; dx = 2 * EXT / n
    riv = np.flatnonzero((A > amin) & land); isr = np.zeros(n * n, bool); isr[riv] = True
    ups = np.zeros(n * n, np.int32); np.add.at(ups, rcv[riv], 1); heads = riv[ups[riv] == 0]
    done = np.zeros(n * n, bool); lines = []
    for c in heads[np.argsort(-A[heads])]:
        path = [c]
        while not done[c] and land[c]:
            done[c] = True; c = rcv[c]; path.append(c)
        if len(path) < 8: continue
        p = np.array(path); xz = np.stack([(p % n + .5) * dx - EXT, (p // n + .5) * dx - EXT], 1)
        lines.append((xz, np.maximum(h[p], 0), A[p]))
    return lines

def warp_off(x, z):
    """The noise warp used when going from the erosion grid to the final grid."""
    return 42 * fbm(x / 380, z / 380, 3, .5, SEED + 41), 42 * fbm(x / 380 + 71.7, z / 380 - 33.1, 3, .5, SEED + 50)

def rivers_to_map(lines):
    out = []
    for xz, b, A in lines:
        q = xz.copy()
        for _ in range(4):
            w = np.array([warp_off(*p) for p in q]); q = xz - w
        L = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; p = smooth_line(q, 34, 7.5); s = np.linspace(0, L[-1], len(p))
        a = np.interp(s, L, A); bed = np.interp(s, L, b); bed = np.minimum.accumulate(bed)
        t = tangents(p); w = 1.6 + 2.2 * np.sqrt(a / 1e7)                                     # half width of the bed
        me = np.array([gnoise(si / 95.0, len(xz) * .37, SEED + 60) for si in s]) * np.clip(w * 5, 6, 26)
        me = me + np.array([gnoise(si / 330.0, len(xz) * .37 + 5, SEED + 61) for si in s]) * np.clip(a / 1e6 * 7, 0, 130)
        fade = np.clip(np.minimum(s, s[-1] - s) / 160, 0, 1); p = p + np.stack([-t[:, 1], t[:, 0]], 1) * (me * fade)[:, None]; p = smooth_line(p, 12, 7.5)
        bed = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(bed)), bed); w = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(w)), w); a = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(a)), a)
        out.append(np.column_stack([p, bed, w, a / 1e6]).astype(np.float32))
    return out

@njit(cache=True)
def nearest_on_lines(res, half, P, starts, reach, dist, val, wid):
    """Rasterise distance to polylines (x, z, value, width) within reach metres; keeps the closest."""
    c = 2 * half / res
    for l in range(len(starts) - 1):
        for k in range(starts[l], starts[l + 1] - 1):
            ax, az, bx, bz = P[k, 0], P[k, 1], P[k + 1, 0], P[k + 1, 1]
            i0 = max(0, int((min(ax, bx) - reach + half) / c - .5)); i1 = min(res - 1, int((max(ax, bx) + reach + half) / c + .5))
            j0 = max(0, int((min(az, bz) - reach + half) / c - .5)); j1 = min(res - 1, int((max(az, bz) + reach + half) / c + .5))
            ex, ez = bx - ax, bz - az; L = max(ex * ex + ez * ez, 1e-9)
            for j in range(j0, j1 + 1):
                pz = -half + (j + .5) * c
                for i in range(i0, i1 + 1):
                    px = -half + (i + .5) * c; t = min(max(((px - ax) * ex + (pz - az) * ez) / L, 0.0), 1.0)
                    d = math.hypot(ax + t * ex - px, az + t * ez - pz)
                    if d < dist[j, i]:
                        dist[j, i] = d; val[j, i] = P[k, 2] + t * (P[k + 1, 2] - P[k, 2]); wid[j, i] = P[k, 3] + t * (P[k + 1, 3] - P[k, 3])


# ---------------------------------------------------------------- final grid
@njit(cache=True)
def _gully(x, z, dx, dz, seed):
    """One octave of spurs and gullies running along the slope ((dx, dz) = unit vector across it); value and derivative."""
    ix = int(math.floor(x)); iz = int(math.floor(z)); fx = x - ix; fz = z - iz; v = 0.0; dv = 0.0; wt = 1e-6
    for b in range(-1, 2):
        for a in range(-1, 2):
            px = fx - a - .25 - .5 * hash01(ix + a, iz + b, seed); pz = fz - b - .25 - .5 * hash01(ix + a, iz + b, seed + 7)
            w = 1 - (px * px + pz * pz) / 1.5625
            if w > 0:
                w *= w; m = 2 * math.pi * (px * dx + pz * dz); wt += w; v += w * math.cos(m); dv -= w * math.sin(m)
    return v / wt, dv / wt * 2 * math.pi

@njit(cache=True)
def gullies(x, z, gx, gz, seed):
    """Three octaves of slope-aligned gullies (170, 78, 36 m) for a base gradient (gx, gz)."""
    h = 0.0; st = math.hypot(gx, gz); lam = 170.0; k = min(max((st - .05) / .28, 0.0), 1.2)
    if k <= 0: return 0.0
    for o in range(3):
        s = math.hypot(gx, gz) + 1e-6; dx = -gz / s; dz = gx / s; v, dv = _gully(x / lam, z / lam, dx, dz, seed + o * 31); a = lam * .017 * k
        h += a * v; gx += a / lam * dv * dx; gz += a / lam * dv * dz; lam *= .46
    return h

@njit(cache=True, parallel=True)
def _finish(res, h15, s15, c15, st15, gx15, gz15, rd, rb, rw, seed):
    """Per texel: warp + upsample, coast profile, stream beds, micro relief."""
    H = np.empty((res, res), np.float32); S = np.empty((res, res), np.float32); c = 2 * HALF / res
    for j in prange(res):
        z = -HALF + (j + .5) * c
        for i in range(res):
            x = -HALF + (i + .5) * c
            wx = 42 * fbm(x / 380, z / 380, 3, .5, SEED + 41); wz = 42 * fbm(x / 380 + 71.7, z / 380 - 33.1, 3, .5, SEED + 50)
            xx = x + wx; zz = z + wz
            s = bicubic(s15, xx, zz, EXT) + 17 * fbm(x / 105, z / 105, 3, .6, SEED + 43)
            cl = min(max(bil(c15, xx, zz, EXT), 0.0), 1.0); s -= 85 * cl
            if s > -1e-3:
                h = max(bicubic(h15, xx, zz, EXT), 0.0); st = bil(st15, xx, zz, EXT)
                # gullies along the slope, rock ribs on steep ground, soft folds elsewhere
                h += gullies(xx, zz, bil(gx15, xx, zz, EXT), bil(gz15, xx, zz, EXT), SEED + 51)
                r = 1 - abs(fbm(x / 60, z / 60, 3, .55, SEED + 44)) * 2.2
                h += min(max((st - .34) / .35, 0.0), 1.0) * r * 2.2
                h += (.9 * fbm(x / 130, z / 130, 2, .5, SEED + 45) + .45 * fbm(x / 34, z / 34, 3, .55, SEED + 46)) * min(1.0, .35 + 3 * st)
                t = min(max((s - 25) / 190, 0.0), 1.0); t = t * t * (3 - 2 * t); hb = .30 + .034 * min(s, 130.0)
                beach = hb + (max(h, .8 + .006 * min(s, 400.0)) - hb) * t
                t = min(max((s - 1) / 13, 0.0), 1.0); t = t * t * (3 - 2 * t); cliff = .25 + (max(h, .5) - .25) * t
                h = beach + (cliff - beach) * cl
                if rd[j, i] < 60:                                          # stream bed: 1-2 m deep, soft banks
                    dep = .9 + .16 * rw[j, i]; u = min(max((rd[j, i] - rw[j, i]) / 7.0, 0.0), 1.0); u = u * u * (3 - 2 * u)
                    b = rb[j, i] - dep + .02 * rd[j, i]
                    if s < 260: b = min(b, -1.3 + (s / 260) * 3.0)
                    near = min(max((rd[j, i] - 24) / 36, 0.0), 1.0)
                    fl = min(h, rb[j, i] + .25 + .04 * rd[j, i]); h = fl + (h - fl) * near
                    h = min(h, b + (h - b) * u)
            else:
                d = -s
                b = 41 * (1 - math.exp(-(d / 900) ** 1.25)); k = 41 * (1 - math.exp(-(d / 620) ** .85))
                h = -(b + (k - b) * cl) - .02 + .8 * fbm(x / 150, z / 150, 2, .5, SEED + 47) * min(d / 200, 1.0)
            H[j, i] = h; S[j, i] = s
    return H, S

LAKES = [(-3950, -1350, 270), (520, -420, 215), (2700, 1500, 300)]                 # wanted x, z, radius; snapped to flat ground nearby

@njit(cache=True, parallel=True)
def _lake(H, cx, cz, R, L, cover, seed):
    res = H.shape[0]; c = 2 * HALF / res; reach = cover + 170
    j0 = max(0, int((cz - reach + HALF) / c)); j1 = min(res, int((cz + reach + HALF) / c) + 1); i0 = max(0, int((cx - reach + HALF) / c)); i1 = min(res, int((cx + reach + HALF) / c) + 1)
    for j in prange(j0, j1):
        for i in range(i0, i1):
            x = -HALF + (i + .5) * c - cx; z = -HALF + (j + .5) * c - cz; r = math.hypot(x, z)
            if r > reach: continue
            o = r - lake_rho(x, z, R, seed)
            h = H[j, i]
            if o <= 0: h = L - .12 - 5.2 * (1 - math.exp(o / 62)); 
            else:
                t = min(o / 130, 1.0); t = t * t * (3 - 2 * t); near = L + .22 + .055 * o; h = near + (h - near) * t
                if r < cover + 7: h = max(h, L + .22 + .012 * min(o, 40.0))
                else: h = max(h, L + .5 - .11 * (r - cover - 7))
            H[j, i] = h

@njit(cache=True)
def lake_rho(x, z, R, seed):
    """Shore radius of a lake in the direction (x, z)."""
    r = math.hypot(x, z) + 1e-6; return R * (.80 + .27 * fbm(x / r * 1.3 + 9, z / r * 1.3 - 4, 3, .5, seed))

def add_lakes(H, S):
    """Snap the wanted lakes to flat ground, dig them and return [{x, z, y, r}]."""
    out = []; res = H.shape[0]; k = res // 256; h = H.reshape(256, k, 256, k).mean((1, 3)); a = axis(256); X, Z = np.meshgrid(a, a)
    sm = S.reshape(256, k, 256, k).min((1, 3))
    for q, (x, z, R) in enumerate(LAKES):
        best = None
        for j, i in zip(*np.nonzero(np.hypot(X - x, Z - z) < 520)):
            m = np.hypot(X - X[j, i], Z - Z[j, i]) < R * 1.05
            if sm[m].min() < 60: continue
            c = h[m].std() + .15 * np.abs(h[m] - np.median(h[m])).max() + .004 * math.hypot(X[j, i] - x, Z[j, i] - z)
            if best is None or c < best[0]: best = (c, X[j, i], Z[j, i], np.percentile(h[m], 14))
        _, cx, cz, L = best; th = np.linspace(0, 2 * np.pi, 720); L = round(float(L) + .2, 2)
        cover = max(lake_rho(math.cos(t), math.sin(t), float(R), SEED + 70 + q) for t in th) + 3
        _lake(H, float(cx), float(cz), float(R), L, float(cover), SEED + 70 + q); out.append(dict(x=float(cx), z=float(cz), y=L, r=round(float(cover), 1), R=float(R), seed=SEED + 70 + q))
    return out

def finish(e, res=4096):
    h, land = e["h"], e["land"]; n = h.shape[0]; dx = 2 * EXT / n
    sd = (ndi.distance_transform_edt(land) - ndi.distance_transform_edt(~land)).astype(np.float32) * dx; sd -= np.sign(sd) * dx / 2
    sd = ndi.gaussian_filter(sd, 1.0)
    # cliffs where high ground meets the sea and away from river mouths
    hb = ndi.gaussian_filter(h, 7); jj, ii = ndi.distance_transform_edt(np.abs(sd - 170) > 22, return_distances=False, return_indices=True)
    back = ndi.gaussian_filter(hb[jj, ii], 12)
    cl = smoothstep(27, 47, back + 22 * fbm_grid(n, -EXT, -EXT, dx, 1100, 2, .5, SEED + 48)).astype(np.float32)
    e["cliff"] = cl
    gz, gx = [g.astype(np.float32) for g in np.gradient(ndi.gaussian_filter(h, 2.0), dx)]; st = np.hypot(gx, gz).astype(np.float32)
    riv = rivers_to_map(river_lines(e)); P = np.concatenate(riv); starts = np.r_[0, np.cumsum([len(r) for r in riv])]
    rd = np.full((res, res), 1e4, np.float32); rb = np.zeros((res, res), np.float32); rw = np.zeros((res, res), np.float32)
    nearest_on_lines(res, HALF, P, starts, 62.0, rd, rb, rw)
    H, S = _finish(res, h, sd, cl, st, gx, gz, rd, rb, rw, SEED)
    lakes = add_lakes(H, S)
    return H, S, riv, rd, lakes

if __name__ == "__main__":                       # bpython landform.py DIR [resolution]      shapes the land alone and leaves pictures in DIR (which keeps the slow erosion as ero.npz: delete that after changing it)
    import os, sys
    P = os.path.join(sys.argv[1], ""); R = int(sys.argv[2]) if len(sys.argv) > 2 else 2048
    if not os.path.exists(P + "ero.npz"): os.makedirs(P, exist_ok=True); np.savez(P + "ero.npz", **run_erosion())
    e = dict(np.load(P + "ero.npz")); e = valley_floors(e); log("valley floors")
    H, S, riv, rd, lakes = finish(e, R); print(lakes); log("finished", H.min(), H.max(), "rivers", len(riv), sum(line_len(r[:, :2]) for r in riv) / 1000, "km")
    np.savez(P + "land.npz", H=H, S=S, rd=rd)
    g = np.hypot(*np.gradient(H, SIZE / R)); L = S > 0; print("land km2", L.mean() * 236, "slope deg pct 25/50/75/90/99:", np.degrees(np.arctan(np.percentile(g[L], [25, 50, 75, 90, 99]))))
    print("height pct", np.percentile(H[L], [5, 25, 50, 75, 95]))
    from debugview import relief, grid
    im = Image.fromarray(relief(H, SIZE / R)); grid(im.resize((1536, 1536), Image.LANCZOS)).save(P + "land.png"); im.save(P + "land_full.png")
