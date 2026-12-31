"""Runways: where they lie in the airfield templates, how open the sky past their ends is, the strips that stay clear of obstacles,
and the streams that are led round the large field."""
from common import *
from scipy import ndimage as ndi

RUNWAY = dict(airfield=(-120.0, 750.0), airstrip=(-32.0, 290.0))      # template: v of the centre line, half length along u
INSET = 20.0                                                          # the ends handed to the game lie this far inside the strip
BESIDE = 25.0                                                         # nothing solid this close to the centre line
APPROACH, WIDE, NEAR = 400.0, 60.0, 200.0                             # clear length and half width past each end; no tree at all up to NEAR, low ones after that
SPARE = 3.0

def has_runway(s): return s["tpl"] in RUNWAY

def ends(s):
    """The centre line as ((x, z), (x, z)). The end with the more open sky comes second: taking off from the first to the second is the easy way."""
    v, half = RUNWAY[s["tpl"]]; a, b = to_world(s["x"], s["z"], s["yaw"], -half + INSET, v), to_world(s["x"], s["z"], s["yaw"], half - INSET, v); lo, hi = s.get("sky", (0.0, 0.0)); return (a, b) if hi <= lo else (b, a)

def zones(s):
    """Boxes to keep clear: (x, z, w, d, yaw, part). Part 0 the runway, 1 the ground right past the ends, 2 the rest of the approaches (low trees allowed)."""
    v, half = RUNWAY[s["tpl"]]; out = [(0.0, 2 * half, BESIDE + SPARE, 0)]
    for g in (-1, 1): out += [(g * (half + (NEAR - INSET) / 2), NEAR + INSET, WIDE + SPARE, 1), (g * (half + (NEAR + APPROACH + SPARE) / 2), APPROACH + SPARE - NEAR, WIDE + SPARE, 2)]
    return [(*to_world(s["x"], s["z"], s["yaw"], u, v), w, 2 * h, s["yaw"], part) for u, w, h, part in out]

def zone_dist(X, Z, sites, parts=(0, 1, 2)):
    """Distance from every point to the nearest clear zone (0 inside)."""
    d = np.full(np.shape(X), 1e9, np.float32)
    for s in sites:
        if not has_runway(s): continue
        for x, z, w, h, yaw, part in zones(s):
            if part in parts: u, v = to_local(x, z, yaw, X, Z); d = np.minimum(d, np.hypot(np.maximum(np.abs(u) - w / 2, 0), np.maximum(np.abs(v) - h / 2, 0)))
    return d

def corridors(s, past=900.0):
    """The strip under the flight path as a pad: settlements and hidden sites keep away from it, and woods stop there."""
    v, half = RUNWAY[s["tpl"]]; x, z = to_world(s["x"], s["z"], s["yaw"], 0, v); return [dict(x=x, z=z, yaw=s["yaw"], w=2 * (half + past), d=2 * WIDE)]

def flight_dist(X, Z, sites, past=900.0):
    """Distance from every point to the nearest flight path (0 underneath)."""
    d = np.full(np.shape(X), 1e9, np.float32)
    for s in sites:
        for c in corridors(s, past) if has_runway(s) else (): u, v = to_local(c["x"], c["z"], c["yaw"], X, Z); d = np.minimum(d, np.hypot(np.maximum(np.abs(u) - c["w"] / 2, 0), np.maximum(np.abs(v) - c["d"] / 2, 0)))
    return d

@njit(cache=True)
def sky(h, x, z, yaw, v, half, y, reach):
    """Steepest angle (degrees) at which the ground stands above the runway end at +half (or -half), along the extended centre line and 75 m either side."""
    r = yaw * math.pi / 180; rx, rz, fx, fz = math.cos(r), -math.sin(r), -math.sin(r), -math.cos(r); g = 1.0 if half > 0 else -1.0; best = -9.0; t = 60.0
    while t < reach:
        for o in (-75.0, 0.0, 75.0):
            u = half + g * t; a = x + u * rx + (v + o) * fx; b = z + u * rz + (v + o) * fz
            if abs(a) < HALF - 20 and abs(b) < HALF - 20: best = max(best, math.degrees(math.atan2(max(0.0, bil(h, a, b)) - y, t)))
        t += 30.0
    return best

def both_skies(h, tpl, x, z, yaw, y0, gu, gv, reach=4000.0):
    """Obstacle angles past the -u and the +u end of a runway on a pad with this plane."""
    v, half = RUNWAY[tpl]; return tuple(float(sky(h, float(x), float(z), float(yaw), v, g * half, float(y0 + gu * g * half + gv * v), reach)) for g in (-1, 1))


# ---------------------------------------------------------------- streams round the large field
@njit(cache=True)
def _carve(H, rd, rb, rw):
    """Stream bed with soft banks, as in landform._finish."""
    for j in range(H.shape[0]):
        for i in range(H.shape[1]):
            d = rd[j, i]
            if d >= 60: continue
            h = H[j, i]; w = rw[j, i]; u = min(max((d - w) / 7.0, 0.0), 1.0); u = u * u * (3 - 2 * u); b = rb[j, i] - (.9 + .16 * w) + .02 * d; near = min(max((d - 24) / 36, 0.0), 1.0); fl = min(h, rb[j, i] + .25 + .04 * d)
            h = fl + (h - fl) * near; H[j, i] = min(h, b + (h - b) * u)

def _ring(w, d, r, step=7.5):
    """Closed rectangle with round corners, counter-clockwise, evenly spaced."""
    p = []
    for cu, cv, a0 in ((w - r, d - r, 0), (r - w, d - r, 90), (r - w, r - d, 180), (w - r, r - d, 270)): p += [(cu + r * math.cos(math.radians(a0 + a)), cv + r * math.sin(math.radians(a0 + a))) for a in range(0, 91, 10)]
    return resample_line(np.array(p + p[:1], float), step)[:-1]

def divert(H, rd, riv, s, gap=60.0):
    """Streams that would run under the pad of a site go round it in a ditch. Changes H and rd, returns the new stream lines."""
    from landform import nearest_on_lines
    W, D = s["w"] / 2 + gap, s["d"] / 2 + gap; loc = lambda p: np.stack(to_local(s["x"], s["z"], s["yaw"], p[:, 0].astype(float), p[:, 1].astype(float)), 1); ring = _ring(W, D, 70.0); n = len(ring); RW = np.stack(to_world(s["x"], s["z"], s["yaw"], ring[:, 0], ring[:, 1]), 1)
    at = lambda q: int(np.hypot(ring[:, 0] - q[0], ring[:, 1] - q[1]).argmin()); c = SIZE / H.shape[0]; info = []
    for k, r in enumerate(riv):
        q = loc(r); m = (np.abs(q[:, 0]) < W) & (np.abs(q[:, 1]) < D)
        if m.any(): a = int(m.argmax()); b = len(m) - 1 - int(m[::-1].argmax()); info.append((k, r, q, a if a > 0 else None, b + 1 if b < len(m) - 1 else None))
    out = [r for k, r in enumerate(riv) if k not in {i[0] for i in info}]; new = []
    leave = [(r[b, 4], at(q[b]), float(r[b, 2])) for k, r, q, a, b in info if b is not None]
    if not info or not leave: return riv
    main = max(leave)
    for k, r, q, a, b in info:
        if a is None:                                                  # springs from under the pad: starts at its edge
            if b is not None: out.append(r[b:])
            continue
        i0 = at(q[a - 1]); i1, y1 = (at(q[b]), float(r[b, 2])) if b is not None else main[1:]; y0 = float(r[a - 1, 2]); y1 = min(y1, y0 - .02); best = None
        for g in (1, -1):
            ix = (i0 + g * np.arange(((i1 - i0) * g) % n + 1)) % n; bed = np.linspace(y0, y1, len(ix)); cut = np.array([bil(H, *RW[i]) for i in ix]) - bed; cost = np.maximum(cut, 0).sum() + 3 * np.maximum(-cut - .3, 0).sum() + .35 * len(ix)
            if best is None or cost < best[0]: best = (cost, ix, bed)
        cost, ix, bed = best; p = RW[ix]; wd = np.linspace(r[a - 1, 3], r[b, 3] if b is not None else r[a - 1, 3], len(ix)); A = np.full(len(ix), r[a - 1, 4]); mid = np.column_stack([p, bed, wd, A]); full = np.vstack([r[:a], mid] + ([r[b:]] if b is not None else []))
        # soften the joints and let the ditch wander a little
        xz = full[:, :2].copy(); w = np.zeros(len(full)); lo, hi = max(a - 4, 1), min(a + len(ix) + 4, len(full) - 1); w[lo:hi] = 1; wob = np.array([gnoise(t * 7.5 / 120, k + .37, SEED + 63) for t in range(len(full))]) * 5; t = tangents(xz); xz += np.stack([-t[:, 1], t[:, 0]], 1) * (wob * w)[:, None]
        for _ in range(6): xz[lo:hi] = .25 * xz[lo - 1:hi - 1] + .5 * xz[lo:hi] + .25 * xz[lo + 1:hi + 1]
        full[:, :2] = xz; full[:, 2] = np.minimum.accumulate(full[:, 2]); full = full.astype(np.float32); out.append(full); new.append(full[max(0, a - 8):a + len(ix) + 8])
    # fill the old bed inside the ring, then dig the new one
    R = math.hypot(W, D) + 90; i0, i1 = (int(np.clip((s["x"] + g * R + HALF) / c, 0, H.shape[1])) for g in (-1, 1)); j0, j1 = (int(np.clip((s["z"] + g * R + HALF) / c, 0, H.shape[0])) for g in (-1, 1)); win = np.s_[j0:j1, i0:i1]
    ax = axis(H.shape[0]); X, Z = np.meshgrid(ax[i0:i1], ax[j0:j1]); u, v = to_local(s["x"], s["z"], s["yaw"], X, Z); bed = (rd[win] < 15) & (np.abs(u) < W + 6) & (np.abs(v) < D + 6); h = H[win]; keep = (~bed).astype(np.float32); f = ndi.gaussian_filter(h * keep, 6) / np.maximum(ndi.gaussian_filter(keep, 6), 1e-3); h = np.where(bed, np.maximum(h, f), h).astype(np.float32)
    N = H.shape[0]; dist = lambda lines: (lambda a, b, w: (nearest_on_lines(N, HALF, np.concatenate(lines).astype(np.float32), np.r_[0, np.cumsum([len(q) for q in lines])], 62.0, a, b, w), (a, b, w))[1])(np.full((N, N), 1e4, np.float32), np.zeros((N, N), np.float32), np.zeros((N, N), np.float32))
    if new: a, b, w = dist(new); h = np.ascontiguousarray(h); _carve(h, np.ascontiguousarray(a[win]), np.ascontiguousarray(b[win]), np.ascontiguousarray(w[win]))
    H[win] = h; rd[:] = dist(out)[0]; log("streams led round", s["name"], ":", len(info), "touched,", round(sum(line_len(q[:, :2]) for q in new) / 1000, 2), "km dug"); return out
