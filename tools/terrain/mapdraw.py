"""The paper map for the in-game map screen: 4096 x 4096, north up, no text, no military sites."""
from common import *
from scipy import ndimage as ndi
from PIL import Image
from cover import sd_lines, sd_boxes, line_segs
from models import FOOT, CIVIL_ON_MAP

N_ = 4096; PX = SIZE / N_             # metres per pixel

def _over(im, col, a):
    """Blend a colour over the picture with coverage a (0..1)."""
    a = a[..., None].astype(np.float32); im += (np.array(col, np.float32) - im) * a

def _sd(lines, reach):
    d = np.full((N_, N_), 1e3, np.float32); s = line_segs(lines)
    if len(s): sd_lines(d, s, reach)
    return d

def _cov(d): return np.clip(.5 - d / PX, 0, 1)

@njit(cache=True, parallel=True)
def _contours(h, step, bold, land, w0, w1):
    """Coverage of the contour lines: distance to the next level divided by the slope, in pixels."""
    n = h.shape[0]; out = np.zeros((n, n), np.float32)
    for j in prange(1, n - 1):
        for i in range(1, n - 1):
            if not land[j, i]: continue
            y = h[j, i]; g = math.hypot(h[j, i + 1] - h[j, i - 1], h[j + 1, i] - h[j - 1, i]) * .5; k = round(y / step)
            if k <= 0: continue
            b = k % bold == 0; d = abs(y - k * step) / max(g, .012); w = (w1 if b else w0) * .5; a = min(max(w + .5 - d, 0.), 1.)
            out[j, i] = a * (1. if b else .62) * (1. if b or g < 2.6 else max(.25, 1 - (g - 2.6) * .4))
    return out

def _dashes(p, on, off):
    """Cut a polyline into dashes."""
    q = resample_line(p, 4.0); s = line_len(q) / max(len(q) - 1, 1); a, b = max(1, int(round(on / s))), max(1, int(round(off / s))); return [q[k:k + a + 1] for k in range(0, len(q) - 1, a + b) if len(q[k:k + a + 1]) > 1]

def draw_map(H, G, ids, N, sites, towns, R, riv, lakes, plants, path):
    """H heights 4096^2, G ground masks 2048^2 (uint8), ids field ids 4096^2, plants rows x, z, species."""
    up = lambda a: ndi.zoom(a.astype(np.float32) / 255, 2, order=1, grid_mode=True, mode="nearest"); im = np.empty((N_, N_, 3), np.float32); im[:] = (244, 238, 219)
    hs = ndi.gaussian_filter(H.astype(np.float32), 1.5); wet = np.zeros((N_, N_), bool); from cover import lake_mask
    lk = lake_mask(N_, lakes) & (H < np.max([l["y"] for l in lakes])); lab, n = ndi.label(H < 0); sea = lab == np.bincount(lab.ravel())[1:].argmax() + 1; land = ~(sea | lk)
    # fields, woods, rock, sand
    b = up(G[..., 2]); f = np.clip((b - .35) / .3, 0, 1) * (ids > 0); tone = ((ids.astype(np.int32) * 37) % 5 / 4.0)[..., None]; col = np.array([249, 232, 178], np.float32) * (1 - tone) + np.array([240, 226, 160], np.float32) * tone; im += (col - im) * (f * .85)[..., None]; del col, tone
    ring = np.clip(1 - np.abs(b - .5) * 5, 0, 1) * (ids > 0); _over(im, (206, 186, 128), ring * .5); del ring, f
    r = up(G[..., 0]); w = np.clip((r - .30) / .25, 0, 1); _over(im, (187, 214, 157), w * .95); _over(im, (126, 168, 104), np.clip(1 - np.abs(r - .42) * 6, 0, 1) * .55)
    _over(im, (206, 201, 192), np.clip((up(G[..., 1]) - .3) / .4, 0, 1) * .8); _over(im, (246, 226, 170), np.clip((up(G[..., 3]) - .45) / .3, 0, 1) * .8 * (H < 4))
    # hedges and single trees as small dots
    wood = r > .25; t = plants[plants[:, 2] < 9]; j, i = ((t[:, 1] + HALF) / PX).astype(int).clip(0, N_ - 1), ((t[:, 0] + HALF) / PX).astype(int).clip(0, N_ - 1); m = ~wood[j, i]; dots = np.zeros((N_, N_), np.float32); dots[j[m], i[m]] = 1; dots = np.minimum(1, dots + .5 * (np.roll(dots, 1, 0) + np.roll(dots, 1, 1))); _over(im, (136, 176, 112), dots * .8)
    bu = plants[plants[:, 2] >= 9]; j, i = ((bu[:, 1] + HALF) / PX).astype(int).clip(0, N_ - 1), ((bu[:, 0] + HALF) / PX).astype(int).clip(0, N_ - 1); m = ~wood[j, i]; dots[:] = 0; dots[j[m], i[m]] = 1; _over(im, (160, 192, 134), dots * .7); del dots, wood, r, b
    # light relief from the north-west
    gz, gx = np.gradient(ndi.gaussian_filter(hs, 2.0), PX); s = np.clip((gx + gz) * .5 / np.sqrt(1 + gx * gx + gz * gz), -.5, .5); im *= (1 + np.where(land, np.clip(s, -.24, .16) * .55, 0))[..., None]; del gx, gz, s
    # contours
    c = _contours(hs, 10.0, 5, land, 1.0, 1.9); _over(im, (178, 124, 82), c * .85); del c
    # water: depth tints with soft steps, shore line, streams
    dep = np.clip(-H, 0, 40); k = sum(smoothstep(a - .4, a + .4, dep) for a in (2, 5, 10, 20, 30)) / 5; wcol = np.array([199, 226, 238], np.float32) + (np.array([134, 178, 208], np.float32) - np.array([199, 226, 238], np.float32)) * k[..., None]; im[sea] = wcol[sea]; im[lk] = (186, 217, 234); del wcol, k, dep
    out = ndi.distance_transform_edt(~(sea | lk)).astype(np.float32); ins = ndi.distance_transform_edt(sea | lk).astype(np.float32); _over(im, (74, 122, 160), np.clip(1.5 - np.minimum(np.where(out > 0, out - .5, 99), np.where(ins > 0, ins - .5, 99)), 0, 1) * .9); del out, ins
    big = [(v[:, :2], float(np.clip(.9 + (np.log10(max(v[:, 4].max(), 1)) - 5) * 1.4, .9, 3.2)) * PX / 2) for v in riv if len(v) > 2]; _over(im, (108, 160, 198), _cov(_sd(big, 9)) * land * .95)
    # power line
    if len(getattr(R, "powerline", ())) > 1: _over(im, (110, 110, 118), _cov(_sd([(np.asarray(R.powerline), 1.5)], 8)) * .75); bx = np.full((N_, N_), 1e3, np.float32); sd_boxes(bx, np.array([(x, z, 13, 13, 45) for x, z in R.powerline], float), 8); _over(im, (110, 110, 118), _cov(bx) * .9)
    # roads; access roads fade out before the military sites
    hide = np.array([(s["x"], s["z"], .5 * math.hypot(s["w"], s["d"]) + 150, 0) for s in sites if s["kind"] not in ("roadblock", "extraction", "ruin")])
    def shown(e):
        p = resample_line(e["pts"], 5.0)
        if not e.get("site") or not any(s["id"] == e["site"] and s["kind"] not in ("extraction", "ruin") for s in sites): return [p]
        s = next(s for s in sites if s["id"] == e["site"]); R_ = .5 * math.hypot(s["w"], s["d"]) + 150 if s["tpl"] != "airfield" else 640.0; m = np.hypot(p[:, 0] - s["x"], p[:, 1] - s["z"]) > R_; k = np.flatnonzero(m); return [q for q in (p[v] for v in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1)) if len(q) > 3] if len(k) else []
    by = {t: [] for t in ("main", "side", "street", "track")}
    for e in N.edges: by["street" if e.get("tag") == "street" and e["type"] != "track" else e["type"]] += shown(e)
    tr = _sd([(d, 2.4) for p in by["track"] for d in _dashes(p, 30, 17)], 10); _over(im, (146, 98, 58), _cov(tr)); del tr
    st = _sd([(p, 4.6) for p in by["street"]], 12); sd = _sd([(p, 6.2) for p in by["side"]], 16); mn = _sd([(p, 10.0) for p in by["main"]], 24)
    _over(im, (120, 104, 84), _cov(np.minimum(st - 2.6, sd - 3.0))); _over(im, (120, 96, 74), _cov(mn - 7.6)); _over(im, (255, 253, 246), _cov(np.minimum(st, sd)) * 1.0); _over(im, (253, 230, 122), _cov(sd)); _over(im, (255, 255, 252), _cov(mn - 4.6)); _over(im, (240, 146, 58), _cov(mn)); del st, sd, mn
    # footprints
    bx = []
    for t in towns:
        for n, x, z, yaw in t.items:
            if n in CIVIL_ON_MAP and n != "shed": bx.append((x, z, max(FOOT[n][0], 10) + 1.5, max(FOOT[n][1], 10) + 1.5, yaw))
        for c in t.sites:
            for n, u, v, a, dy in c["layout"].items:
                if n in CIVIL_ON_MAP and n != "shed": x, z = c["layout"].world(u, v); bx.append((x, z, max(FOOT[n][0], 10) + 1.5, max(FOOT[n][1], 10) + 1.5, c["layout"].wyaw(a)))
    for x, z, yaw in R.piers: bx.append((x, z, 6, 40, yaw))
    d = np.full((N_, N_), 1e3, np.float32); sd_boxes(d, np.array(bx, float), 8); _over(im, (82, 66, 58), _cov(d) * .95); Image.fromarray(np.clip(im, 0, 255).round().astype(np.uint8)).save(path, compress_level=9); return im
