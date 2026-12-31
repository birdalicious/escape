"""Cut and fill: site pads, a slope-limited height profile over the whole road graph, road beds and building pads."""
from common import *
from scipy import ndimage as ndi
from models import FOOT, BUILDINGS, VEHICLE

RES = 4096; HC = SIZE / RES
GMAX = dict(main=.092, side=.096, track=.152)

@njit(cache=True)
def tri(H, x, z):
    """Height with the triangle split used by the game's physics (diagonal between the east and the south neighbour)."""
    n = H.shape[0]; fx = (x + HALF) / HC - .5; fz = (z + HALF) / HC - .5; i = min(max(int(math.floor(fx)), 0), n - 2); j = min(max(int(math.floor(fz)), 0), n - 2); u = min(max(fx - i, 0.), 1.); v = min(max(fz - j, 0.), 1.); b = H[j, i + 1]; c = H[j + 1, i]
    if u + v <= 1: a = H[j, i]; return a + (b - a) * u + (c - a) * v
    d = H[j + 1, i + 1]; return d + (c - d) * (1 - u) + (b - d) * (1 - v)

@njit(cache=True)
def _box_cells(x, z, hw, hd, yaw, reach):
    r = yaw * math.pi / 180; ex = abs(math.cos(r)) * hw + abs(math.sin(r)) * hd + reach; ez = abs(math.sin(r)) * hw + abs(math.cos(r)) * hd + reach; f = lambda q: min(max(int((q + HALF) / HC), 0), RES)
    return f(z - ez), min(RES, f(z + ez) + 1), f(x - ex), min(RES, f(x + ex) + 1)

@njit(cache=True)
def stamp_plane(H, x, z, w, d, yaw, y0, gu, gv, inner, blend):
    """Plane inside the box (grown by inner), eased into the ground over `blend` metres (more where the step is high)."""
    j0, j1, i0, i1 = _box_cells(x, z, w / 2, d / 2, yaw, inner + blend * 2.2); r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r)
    for j in range(j0, j1):
        pz = (j + .5) * HC - HALF - z
        for i in range(i0, i1):
            px = (i + .5) * HC - HALF - x; u = px * c - pz * s; v = -px * s - pz * c; e = max(abs(u) - w / 2, 0.); f = max(abs(v) - d / 2, 0.); q = math.hypot(e, f) - inner
            uu = min(max(u, -w / 2 - inner), w / 2 + inner); vv = min(max(v, -d / 2 - inner), d / 2 + inner); y = y0 + gu * uu + gv * vv
            if q <= 0: H[j, i] = y; continue
            b = blend * min(max(abs(H[j, i] - y) / 3.0, .8), 2.2); t = q / b
            if t < 1: t = 1 - t * t * (3 - 2 * t); H[j, i] += (y - H[j, i]) * t

# ---------------------------------------------------------------- road profile
@njit(cache=True)
def _solve(z0, pin, A, B, L, G, nit, smooth_it):
    """Slope-limited profile on a graph: mean of the two Lipschitz envelopes, kept inside the cones of the pinned vertices, then smoothed."""
    n = len(z0); m = len(A); up = z0.copy(); lo = z0.copy(); hb = np.full(n, 1e9); lb = np.full(n, -1e9)
    for i in range(n):
        if pin[i] > -1e8: up[i] = lo[i] = hb[i] = lb[i] = pin[i]
    def relax(up, lo, hb, lb):
        for it in range(nit):
            ch = 0.0
            for q in range(2 * m):
                k = q if q < m else 2 * m - 1 - q; a, b, s = A[k], B[k], G[k] * L[k]
                for t in range(2):
                    v = up[a] - s
                    if v > up[b] + 1e-6: ch = max(ch, v - up[b]); up[b] = v
                    v = lo[a] + s
                    if v < lo[b] - 1e-6: ch = max(ch, lo[b] - v); lo[b] = v
                    if hb[a] + s < hb[b]: hb[b] = hb[a] + s; ch = max(ch, 1.)
                    if lb[a] - s > lb[b]: lb[b] = lb[a] - s; ch = max(ch, 1.)
                    a, b = b, a
            if ch < 1e-4: break
    relax(up, lo, hb, lb); z = np.empty(n)
    for i in range(n): z[i] = min(max(.5 * (up[i] + lo[i]), lb[i]), hb[i])
    sw = np.empty(n); sz = np.empty(n)
    for it in range(smooth_it):
        sw[:] = 0; sz[:] = 0
        for k in range(m):
            w = 1 / max(L[k], 2.); a, b = A[k], B[k]; sw[a] += w; sz[a] += w * z[b]; sw[b] += w; sz[b] += w * z[a]
        for i in range(n):
            if pin[i] < -1e8 and sw[i] > 0: z[i] = min(max(.5 * z[i] + .5 * sz[i] / sw[i], lb[i]), hb[i])
    up2 = z.copy(); lo2 = z.copy(); relax(up2, lo2, hb, lb)
    for i in range(n): z[i] = min(max(.5 * (up2[i] + lo2[i]), lb[i]), hb[i])
    bad = 0
    for i in range(n): bad += lb[i] > hb[i] + .02
    return z, bad

def profile(N, H, pins, smooth_it=26, quiet=False, pre=False):
    """Heights for every road vertex; stored as e["y"]. pins: function (x, z) -> height or None."""
    V = [np.array(n, float) for n in N.nodes]; idx = []; nv = len(V); ex = []
    for e in N.edges:
        m = len(e["pts"]); k = np.empty(m, int); k[0], k[-1] = e["a"], e["b"]; k[1:-1] = np.arange(nv, nv + m - 2); nv += m - 2; ex.append(e["pts"][1:-1]); idx.append(k)
    P = np.concatenate([np.array(V)] + ex); Hs = H if pre else ndi.gaussian_filter(H, 1.8); z0 = np.maximum(bil_many(Hs, P[:, 0], P[:, 1]).astype(np.float64), 1.9)
    A = np.concatenate([k[:-1] for k in idx]); B = np.concatenate([k[1:] for k in idx]); L = np.hypot(*(P[A] - P[B]).T); G = np.concatenate([np.full(len(k) - 1, GMAX[e["type"]]) for k, e in zip(idx, N.edges)])
    pin = np.array([-1e9 if (q := pins(x, z)) is None else q for x, z in P]); z, bad = _solve(z0, pin, A, B, L, G, 400, smooth_it)
    for k, e in zip(idx, N.edges): e["y"] = z[k]
    N.ny = z[:len(V)]; g = np.abs(z[A] - z[B]) / np.maximum(L, .5)
    if not quiet: log("road profile: max cut/fill %.1f m, mean %.2f, steepest %.3f, pin conflicts %d" % (np.abs(z - z0).max(), np.abs(z - z0).mean(), g.max(), bad)); return z

def segments(N, flat):
    s = [np.column_stack([e["pts"][:-1], e["pts"][1:], e["y"][:-1], e["y"][1:], np.full(len(e["pts"]) - 1, e["width"] / 2 + flat)]) for e in N.edges]; return np.concatenate(s)

@njit(cache=True)
def stamp_roads(H, S, shoulder, tau=.8):
    n = H.shape[0]; dm = np.full((n, n), 1e9, np.float32); sw = np.zeros((n, n), np.float32); sy = np.zeros((n, n), np.float32); R = shoulder * 1.9
    for ps in range(2):
        for k in range(S.shape[0]):
            x0, z0, x1, z1, y0, y1, hw = S[k]; r = hw + R; ex, ez = x1 - x0, z1 - z0; LL = max(ex * ex + ez * ez, 1e-9)
            i0 = max(0, int((min(x0, x1) - r + HALF) / HC)); i1 = min(n, int((max(x0, x1) + r + HALF) / HC) + 1); j0 = max(0, int((min(z0, z1) - r + HALF) / HC)); j1 = min(n, int((max(z0, z1) + r + HALF) / HC) + 1)
            for j in range(j0, j1):
                pz = (j + .5) * HC - HALF
                for i in range(i0, i1):
                    px = (i + .5) * HC - HALF; t = min(max(((px - x0) * ex + (pz - z0) * ez) / LL, 0.), 1.); d = math.hypot(x0 + t * ex - px, z0 + t * ez - pz) - hw
                    if d > R: continue
                    if ps == 0:
                        if d < dm[j, i]: dm[j, i] = d
                    else: w = math.exp(-(max(d, -1.) - max(dm[j, i], -1.)) / tau); sw[j, i] += w; sy[j, i] += w * (y0 + (y1 - y0) * t)
    for j in range(n):
        for i in range(n):
            if sw[j, i] <= 0: continue
            y = sy[j, i] / sw[j, i]; d = dm[j, i]
            if d <= 0: H[j, i] = y; continue
            t = d / (shoulder * min(max(abs(H[j, i] - y) / 2.6, .8), 1.9))
            if t < 1: H[j, i] += (y - H[j, i]) * (1 - t * t * (3 - 2 * t))

@njit(cache=True)
def stamp_pads(H, Q, inner, blend):
    """Many small level pads at once: overlapping ones are averaged by weight. Q rows: x, z, w, d, yaw."""
    n = H.shape[0]; sw = np.zeros((n, n), np.float32); sy = np.zeros((n, n), np.float32); mw = np.zeros((n, n), np.float32)
    for k in range(Q.shape[0]):
        x, z, w, d, yaw = Q[k]; r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r); y = 0.
        for a in range(5):
            for b in range(5): u, v = (a / 4 - .5) * w, (b / 4 - .5) * d; y += tri(H, x + u * c - v * s, z - u * s - v * c) / 25
        j0, j1, i0, i1 = _box_cells(x, z, w / 2, d / 2, yaw, inner + blend)
        for j in range(j0, j1):
            for i in range(i0, i1):
                q = pt_box((i + .5) * HC - HALF, (j + .5) * HC - HALF, x, z, w / 2, d / 2, yaw) - inner
                if q >= blend: continue
                t = 1. if q <= 0 else 1 - (q / blend) ** 2 * (3 - 2 * q / blend); f = t ** 4 + 1e-4; sw[j, i] += f; sy[j, i] += f * y; mw[j, i] = max(mw[j, i], t)
    for j in range(n):
        for i in range(n):
            if mw[j, i] > 0: H[j, i] += (sy[j, i] / sw[j, i] - H[j, i]) * mw[j, i]

@njit(cache=True)
def ranges(H, Q):
    """Height change under each footprint."""
    out = np.empty(Q.shape[0])
    for k in range(Q.shape[0]):
        x, z, w, d, yaw = Q[k]; r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r); lo, hi = 1e9, -1e9; nu = max(2, int(w / 1.5)); nv = max(2, int(d / 1.5))
        for a in range(nu + 1):
            for b in range(nv + 1): u, v = (a / nu - .5) * w, (b / nv - .5) * d; y = tri(H, x + u * c - v * s, z - u * s - v * c); lo = min(lo, y); hi = max(hi, y)
        out[k] = hi - lo
    return out

@njit(cache=True)
def refit(H, x, z, w, d, yaw, gmax):
    r = yaw * math.pi / 180; c, s = math.cos(r), math.sin(r); n = 0; S = su = sv = uu = vv = 0.
    for a in range(9):
        for b in range(9): u, v = (a / 8 - .5) * w, (b / 8 - .5) * d; y = tri(H, x + u * c - v * s, z - u * s - v * c); n += 1; S += y; su += u * y; sv += v * y; uu += u * u; vv += v * v
    gu, gv = su / uu, sv / vv; g = math.hypot(gu, gv)
    if g > gmax: gu *= gmax / g; gv *= gmax / g
    return S / n, gu, gv


def tilt(H, x, z, w, d, yaw):
    """Steepness of the plane through a footprint."""
    y, gu, gv = refit(H, float(x), float(z), float(w), float(d), float(yaw), 9.0); return math.hypot(gu, gv)

def prune_parking(H, sites, towns, limit=.062):
    """Take away parking spots on ground that turned out too steep for a car to be left on."""
    n = 0
    for t in towns:
        keep = [p for p in t.slots["park"] if tilt(H, p[0], p[1], *VEHICLE[p[3]], p[2]) <= limit and ranges(H, np.array([(p[0], p[1], *VEHICLE[p[3]], p[2])], float))[0] < .55]; n += len(t.slots["park"]) - len(keep); t.slots["park"] = keep
    for s in list(sites) + [c for t in towns for c in t.sites]:
        L = s["layout"]; keep = [p for p in L.slots["park"] if tilt(H, *L.world(p[0], p[1]), *VEHICLE[p[4]], L.wyaw(p[3])) <= limit]; n += len(L.slots["park"]) - len(keep)
        if len(keep) < len(L.slots["park"]) and s["kind"] != "civil": log("steep parking dropped at", s["id"], len(L.slots["park"]) - len(keep))
        L.slots["park"] = keep
    log("steep parking spots dropped:", n)

def harbour_pad(H, s):
    """Quay at 2.3 m with a bank behind which the sea is dredged for the piers."""
    a = axis(RES); R = 190; i0, i1 = np.searchsorted(a, [s["x"] - R, s["x"] + R]); j0, j1 = np.searchsorted(a, [s["z"] - R, s["z"] + R]); X, Z = np.meshgrid(a[i0:i1], a[j0:j1]); u, v = to_local(s["x"], s["z"], s["yaw"], X, Z); h = H[j0:j1, i0:i1]
    # basin first, then the platform
    q = np.hypot(np.maximum(np.abs(u) - 72, 0), np.maximum(np.maximum(v + 45, -v - 92), 0)); t = 1 - smoothstep(0, 34, q); h[:] = np.where(v < -44.5, h + (np.minimum(h, -4.6) - h) * t, h)
    q = np.hypot(np.maximum(np.abs(u) - 77, 0), np.maximum(np.maximum(v - 44, -43.5 - v), 0)); t = np.where(v < -43.5, (q < 1.0) * 1.0, 1 - smoothstep(0, 24, q)); h[:] = h + (2.3 - h) * t

def level_sites(H, sites):
    for s in sites:
        y0, gu, gv = s["plane"]; k = s["tpl"]
        if k == "harbour": harbour_pad(H, s); continue
        inner, blend = dict(airfield=(8, 42), base_major=(8, 30), airstrip=(6, 26), extraction=(2, 24), roadblock=(1, 15)).get(k, (3, 17)); stamp_plane(H, s["x"], s["z"], s["w"], s["d"], s["yaw"], y0, gu, gv, float(inner), float(blend))

def pin_function(sites):
    """Road vertices on a pad take the pad's height."""
    B = [(s["x"], s["z"], s["w"] / 2 + 3, s["d"] / 2 + 3, s["yaw"], *s["plane"]) for s in sites]
    def f(x, z):
        for bx, bz, hw, hd, yaw, y0, gu, gv in B:
            if abs(x - bx) > hw + hd or abs(z - bz) > hw + hd: continue
            u, v = to_local(bx, bz, yaw, x, z)
            if abs(u) <= hw and abs(v) <= hd: return y0 + gu * u + gv * v
        return None
    return f

def building_boxes(sites, towns, extra=()):
    """All (x, z, w, d, yaw, name) that need level ground."""
    out = []
    for s in list(sites) + [c for t in towns for c in t.sites]:
        L = s["layout"]
        for n, u, v, a, dy in L.items:
            if n in BUILDINGS and dy == 0.0: x, z = L.world(u, v); out.append((x, z, FOOT[n][0], FOOT[n][1], L.wyaw(a), n))
    for t in towns: out += [(x, z, FOOT[n][0], FOOT[n][1], yaw, n) for n, x, z, yaw in t.items if n in BUILDINGS]
    return out + list(extra)

def level_pairs(H, BB, limit):
    """Last resort for awkward neighbours: bring each remaining tilted footprint and whatever stands right next to it to one level."""
    Q = np.array([b[:5] for b in BB], float)
    for it in range(6):
        r = ranges(H, Q); bad = np.flatnonzero(r > limit)
        if not len(bad): return
        for k in bad:
            x, z, w, d, yaw = Q[k]; near = [q for q in np.flatnonzero(np.hypot(Q[:, 0] - x, Q[:, 1] - z) < 40) if q != k and box_sep(x, z, w / 2, d / 2, yaw, Q[q, 0], Q[q, 1], Q[q, 2] / 2, Q[q, 3] / 2, Q[q, 4]) < 4.5]
            grp = [k] + near; ys = [refit(H, *Q[q], 0.0)[0] for q in grp]; ar = [Q[q, 2] * Q[q, 3] for q in grp]; y = float(np.average(ys, weights=ar))
            for q in grp: stamp_plane(H, Q[q, 0], Q[q, 1], Q[q, 2], Q[q, 3], Q[q, 4], y, 0.0, 0.0, 2.7, 4.5)

def build_terrain(H, N, sites, towns):
    """Everything that shapes the ground, in the right order. Returns the finished heights."""
    H = H.copy(); level_sites(H, sites); profile(N, H, pin_function(sites)); stamp_roads(H, segments(N, 2.7), 8.0); log("sites and roads graded")
    for t in towns:
        for s in t.sites: s["plane"] = refit(H, s["x"], s["z"], float(s["w"]), float(s["d"]), float(s["yaw"]), .024 if max(s["w"], s["d"]) > 60 else .034); stamp_plane(H, s["x"], s["z"], float(s["w"]), float(s["d"]), float(s["yaw"]), *s["plane"], 1.0, 9.0)
    pads = [p for t in towns for p in t.pads]
    if pads: stamp_pads(H, np.array(pads, float), 2.2, 5.0)
    core = segments(N, 1.2); stamp_roads(H, core, 4.6); BB = building_boxes(sites, towns); Q = np.array([b[:5] for b in BB], float)
    for it in range(4):
        r = ranges(H, Q); bad = r > (.72 if it < 3 else .9)
        if not bad.any(): break
        log("  footprints to level:", int(bad.sum()), "worst %.2f" % r.max()); stamp_pads(H, Q[bad], 3.0, 5.0)
        if it < 2: stamp_roads(H, core, 3.0)
    level_pairs(H, BB, .8); bed = segments(N, .4)                      # the pads may have nudged the road surface: put the beds back, then look once more at the footprints
    stamp_roads(H, bed, 1.5); level_pairs(H, BB, .86); stamp_roads(H, bed, 1.2)
    # hollows below sea level that are cut off from the sea would show water: fill them
    lab, n = ndi.label(H < .25); size = np.bincount(lab.ravel()); big = lab == (size[1:].argmax() + 1); m = (H < .25) & ~big; H[m] = .4 + .1 * (H[m] < 0); log("building pads done, worst footprint %.2f m, filled hollows %d cells" % (ranges(H, Q).max(), m.sum())); return H
