"""Land cover: field pattern, forest, rock, sand; writes the masks of ground.bin and roads.bin."""
from common import *
from scipy import ndimage as ndi
from places import PR, PC, boxm, lake_mask
from models import FOOT, BUILDINGS
from stamp import tri
import runways

GR = 2048; GC = SIZE / GR; RES = 4096; HC = SIZE / RES
CROP = dict(soil=0, wheat=1, green=2, stubble=3, corn=4, meadow=5)                 # the game derives them as (id * 7 + 3) % 6

# ---------------------------------------------------------------- distance rasters
@njit(cache=True, parallel=True)
def _fill(n, v): 
    a = np.empty((n, n), np.float32)
    for j in prange(n): a[j] = v
    return a

@njit(cache=True)
def sd_lines(out, S, reach):
    """out = min(out, distance to segment - half width). S rows: x0, z0, x1, z1, half width."""
    n = out.shape[0]; c = SIZE / n
    for k in range(S.shape[0]):
        x0, z0, x1, z1, hw = S[k, 0], S[k, 1], S[k, 2], S[k, 3], S[k, 4]; r = hw + reach; ex, ez = x1 - x0, z1 - z0; LL = max(ex * ex + ez * ez, 1e-9)
        i0 = max(0, int((min(x0, x1) - r + HALF) / c)); i1 = min(n, int((max(x0, x1) + r + HALF) / c) + 1); j0 = max(0, int((min(z0, z1) - r + HALF) / c)); j1 = min(n, int((max(z0, z1) + r + HALF) / c) + 1)
        for j in range(j0, j1):
            pz = (j + .5) * c - HALF
            for i in range(i0, i1):
                px = (i + .5) * c - HALF; t = min(max(((px - x0) * ex + (pz - z0) * ez) / LL, 0.), 1.); d = math.hypot(x0 + t * ex - px, z0 + t * ez - pz) - hw
                if d < out[j, i]: out[j, i] = d

@njit(cache=True)
def sd_boxes(out, B, reach):
    """out = min(out, signed distance to box). B rows: x, z, w, d, yaw."""
    n = out.shape[0]; c = SIZE / n
    for k in range(B.shape[0]):
        x, z, w, d, yaw = B[k, 0], B[k, 1], B[k, 2], B[k, 3], B[k, 4]; r = yaw * math.pi / 180; ex = abs(math.cos(r)) * w / 2 + abs(math.sin(r)) * d / 2 + reach; ez = abs(math.sin(r)) * w / 2 + abs(math.cos(r)) * d / 2 + reach
        i0 = max(0, int((x - ex + HALF) / c)); i1 = min(n, int((x + ex + HALF) / c) + 1); j0 = max(0, int((z - ez + HALF) / c)); j1 = min(n, int((z + ez + HALF) / c) + 1)
        for j in range(j0, j1):
            for i in range(i0, i1):
                q = pt_box((i + .5) * c - HALF, (j + .5) * c - HALF, x, z, w / 2, d / 2, yaw)
                if q < out[j, i]: out[j, i] = q

@njit(cache=True)
def soft_boxes(out, B, soft, seed):
    """Trodden ground: out = max(out, strength * soft edge), the edge wobbling with noise. B rows: x, z, w, d, yaw, strength."""
    n = out.shape[0]; c = SIZE / n
    for k in range(B.shape[0]):
        x, z, w, d, yaw, st = B[k]; r = yaw * math.pi / 180; reach = soft + 2; ex = abs(math.cos(r)) * w / 2 + abs(math.sin(r)) * d / 2 + reach; ez = abs(math.sin(r)) * w / 2 + abs(math.cos(r)) * d / 2 + reach
        for j in range(max(0, int((z - ez + HALF) / c)), min(n, int((z + ez + HALF) / c) + 1)):
            for i in range(max(0, int((x - ex + HALF) / c)), min(n, int((x + ex + HALF) / c) + 1)):
                px, pz = (i + .5) * c - HALF, (j + .5) * c - HALF; q = pt_box(px, pz, x, z, w / 2, d / 2, yaw) + 2.2 * fbm(px / 17, pz / 17, 2, .5, seed); t = min(max((soft * .5 - q) / soft, 0.), 1.); v = st * t * t * (3 - 2 * t)
                if v > out[j, i]: out[j, i] = v

def line_segs(lines):
    """[(pts, half width)] -> rows for sd_lines."""
    s = [np.column_stack([p[:-1], p[1:], np.full(len(p) - 1, hw)]) for p, hw in lines if len(p) > 1]; return np.concatenate(s) if s else np.zeros((0, 5))

def road_layers(N, sites, towns):
    """Signed distances to paved and dirt surfaces plus the yard mask, 4096^2."""
    paved = [(e["pts"], e["width"] / 2) for e in N.edges if e["type"] != "track"]; dirt = [(e["pts"], e["width"] / 2) for e in N.edges if e["type"] == "track"]; pb, yb = [], []
    for s in list(sites) + [c for t in towns for c in t.sites]:
        L = s["layout"]
        for u, v, w, d, a in L.paved: pb.append((*L.world(u, v), w, d, L.wyaw(a)))
        for u, v, w, d, a in L.yard: yb.append((*L.world(u, v), w, d, L.wyaw(a), .55 if s["tpl"] in ("airstrip", "extraction") else .95 if s["kind"] != "civil" else .85))
        for q in L.drive:
            p = np.array([L.world(*uv) for uv in q]); p = smooth_line(p, 3.0, 2.5) if len(p) > 2 else resample_line(p, 5.0); dirt.append((p, 2.1))
    for t in towns:
        dirt += [(p, 1.0) for p in getattr(t, "paths", ())]
        for n, x, z, yaw in t.items:
            if n not in BUILDINGS or n in ("bus_stop",): continue
            w, d, _ = FOOT[n]; k = dict(city=.8, town=.72, village=.66, hamlet=.62)[t.s["size"]]; q = to_world(x, z, yaw, 0, d / 2 + 3); yb.append((*q, 4.6, 8.5, yaw, k)); yb.append((x, z, w + 3, d + 3, yaw, k))
            if w * d > 60: q = to_world(x, z, yaw, 0, -d / 2 - 4); yb.append((*q, w * .8, 6.5, yaw, k * .85))
        for x, z, yaw, c in t.slots["park"]: yb.append((x, z, 3.4, 6.5, yaw, .8))
    dp = _fill(RES, 60.); dd = _fill(RES, 60.); sd_lines(dp, line_segs(paved), 17.); sd_boxes(dp, np.array(pb, float).reshape(-1, 5), 17.); sd_lines(dd, line_segs(dirt), 17.); yard = _fill(RES, 0.); soft_boxes(yard, np.array(yb, float).reshape(-1, 6), 5.0, 77); return dp, dd, yard

def enc(d): return np.clip(128.0 - d * 8.0, 0, 255).round().astype(np.uint8)
def down(a, op="mean"): k = a.shape[0] // GR; return getattr(a.reshape(GR, k, GR, k), op)((1, 3))


# ---------------------------------------------------------------- field pattern
class Fields:
    """Jittered parishes, each cut into a grid of strips by recursive splitting along its own direction (multiples of 22.5 degrees)."""
    G = 17; CELL = SIZE / 17

    def __init__(self, P, N, T, seed=0):
        rng = np.random.default_rng(SEED * 5 + seed); G, C = self.G, self.CELL; gx, gz = boxm(P["gx"], 170), boxm(P["gz"], 170); flat = boxm(P["st"], 260); self.px = np.zeros((G + 2, G + 2)); self.pz = np.zeros((G + 2, G + 2)); self.yaw = np.zeros((G + 2, G + 2)); self.root = np.zeros((G + 2, G + 2), np.int32)
        nd, lv, sp = [], [], []; from places import cell
        for j in range(G + 2):
            for i in range(G + 2):
                x = -HALF + (i - .5 + rng.uniform(-.33, .33)) * C; z = -HALF + (j - .5 + rng.uniform(-.33, .33)) * C; q = cell(x, z); g = np.array([gx[q], gz[q]]); s = np.hypot(*g); e, v, d = N.nearest(x, z)
                if d < 420 and s < .07: t = tangents(N.edges[e]["pts"])[v]; a = yaw_of(-t[1], t[0])                       # strips along the road
                else: a = yaw_of(g[0], g[1]) if s > 1e-4 else rng.uniform(0, 180)                                          # strips along the contour
                a = round(a / 22.5) * 22.5 % 360; near = min(math.hypot(x - t["x"], z - t["z"]) / t["radius"] for t in T); big = np.clip(1.25 - flat[q] * 7, .55, 1.25) * np.clip(.62 + near * .10, .6, 1.12)
                self.px[j, i], self.pz[j, i], self.yaw[j, i] = x, z, a; self.root[j, i] = self._cut(nd, lv, sp, rng, -1250., 1250., -1250., 1250., float(np.clip(320 * big, 140, 380)), float(np.clip(138 * big, 70, 170)), (j, i))
        self.nodes = np.array(nd, float); self.leaves = np.array(lv, float); self.splits = sp; self.n = len(lv)

    def _cut(self, nd, lv, sp, rng, u0, u1, v0, v1, L, W, par):
        """Node rows: axis (0 u, 1 v, -1 leaf), position or leaf number, left, right."""
        k = len(nd); nd.append(None); a, b = (u1 - u0) / (L * rng.uniform(.8, 1.3)), (v1 - v0) / (W * rng.uniform(.8, 1.3))
        if a <= 1.25 and b <= 1.25: nd[k] = (-1, len(lv), 0, 0); lv.append((u0, u1, v0, v1, *par)); return k
        if a > b: p = u0 + (u1 - u0) * rng.uniform(.36, .64); sp.append((*par, p, v0, p, v1)); l = self._cut(nd, lv, sp, rng, u0, p, v0, v1, L, W, par); r = self._cut(nd, lv, sp, rng, p, u1, v0, v1, L, W, par); nd[k] = (0, p, l, r)
        else: p = v0 + (v1 - v0) * rng.uniform(.36, .64); sp.append((*par, u0, p, u1, p)); l = self._cut(nd, lv, sp, rng, u0, u1, v0, p, L, W, par); r = self._cut(nd, lv, sp, rng, u0, u1, p, v1, L, W, par); nd[k] = (1, p, l, r)
        return k

    def raster(self, res): return _field_raster(res, self.px, self.pz, self.yaw, self.root, self.nodes, self.leaves, self.CELL, SEED)

@njit(cache=True)
def _warp(x, z, seed): return 9 * fbm(x / 330, z / 330, 2, .5, seed + 61), 9 * fbm(x / 330 + 40, z / 330 - 70, 2, .5, seed + 62)

@njit(cache=True, parallel=True)
def _field_raster(res, px, pz, yaw, root, nodes, leaves, C, seed):
    leaf = np.empty((res, res), np.int32); sd = np.empty((res, res), np.float32); c = SIZE / res; G = px.shape[0]
    for j in prange(res):
        for i in range(res):
            x0, z0 = (i + .5) * c - HALF, (j + .5) * c - HALF; wx, wz = _warp(x0, z0, seed); x, z = x0 + wx, z0 + wz; gi = int((x + HALF) / C + 1); gj = int((z + HALF) / C + 1); d1 = 1e18; d2 = 1e18; bj = 0; bi = 0
            for b in range(max(0, gj - 1), min(G, gj + 2)):
                for a in range(max(0, gi - 1), min(G, gi + 2)):
                    d = math.hypot(px[b, a] - x, pz[b, a] - z)
                    if d < d1: d2 = d1; d1 = d; bj = b; bi = a
                    elif d < d2: d2 = d
            r = yaw[bj, bi] * math.pi / 180; dx, dz = x - px[bj, bi], z - pz[bj, bi]; u = dx * math.cos(r) - dz * math.sin(r); v = -dx * math.sin(r) - dz * math.cos(r); k = root[bj, bi]
            while nodes[k, 0] >= 0: k = int(nodes[k, 2]) if (u if nodes[k, 0] == 0 else v) < nodes[k, 1] else int(nodes[k, 3])
            q = int(nodes[k, 1]); leaf[j, i] = q; sd[j, i] = min(min(u - leaves[q, 0], leaves[q, 1] - u), min(v - leaves[q, 2], leaves[q, 3] - v), (d2 - d1) * .5)
    return leaf, sd

def id_table():
    """Field ids by (crop, row direction bin) for the game's own derivation."""
    n = np.arange(1, 256); s = np.sin(np.float32(n) * np.float32(12.9898)).astype(np.float32) * np.float32(43758.5453); h = s - np.floor(s); b = np.floor(h * 8).astype(int) % 8; t = {}
    for i, k in zip(n, b): t.setdefault(((i * 7 + 3) % 6, int(k)), []).append(int(i))
    return t


# ---------------------------------------------------------------- everything together
def land_cover(H, S, P, T, N, fp, sites, towns, riv, rd, lakes, layers, lines=(), tree_goal=520000):
    rng = np.random.default_rng(SEED + 900); dp, dd, yard = layers; Hq = down(H); gz, gx = np.gradient(ndi.gaussian_filter(Hq, .8), GC); slope = np.hypot(gx, gz); lk = lake_mask(GR, lakes); sea = down(S, "min") <= 0; water = (Hq < .2) & (ndi.binary_dilation(sea, iterations=2) | (down(S) < 40)) | lk
    dwat = ndi.distance_transform_edt(~water).astype(np.float32) * GC; dsea = ndi.distance_transform_edt(~((Hq < 0) & ndi.binary_dilation(sea, iterations=2))).astype(np.float32) * GC; DP, DD, rq = down(dp), down(dd), down(rd)
    cut = _fill(GR, 400.); sd_lines(cut, line_segs([(p, 1.0) for p in lines]), 40.); sd_boxes(cut, np.array([(c["x"], c["z"], c["w"], c["d"], c["yaw"]) for s in sites if runways.has_runway(s) for c in runways.corridors(s, 800.0)], float), 40.)      # no woods under the power line and the flight paths
    # built-up ground: distance to pads and town plots
    st = _fill(GR, 400.); sd_boxes(st, np.array([(s["x"], s["z"], s["w"], s["d"], s["yaw"]) for s in sites], float), 90.); tn = _fill(GR, 400.)
    tb = [(x, z, FOOT[n][0] + 6, FOOT[n][1] + 10, yaw) for t in towns for n, x, z, yaw in t.items if n in BUILDINGS] + [(c["x"], c["z"], c["w"], c["d"], c["yaw"]) for t in towns for c in t.sites]; sd_boxes(tn, np.array(tb, float), 60.)
    tn_close = ndi.binary_closing(np.pad(tn < 9, 4), iterations=3)[4:-4, 4:-4]                                       # gaps between plots count as town
    # forest
    f = ndi.zoom(fp, GR / PR, order=3, grid_mode=True, mode="nearest") + .34 * noise_map(GR, 270, 3, .55, 801) + .13 * noise_map(GR, 75, 2, .5, 802); cp = noise_map(GR, 430, 2, .45, 808); f += 1.15 * smoothstep(.50, .72, cp) * np.clip(1.2 - np.maximum(f, 0), 0, 1); clear = noise_map(GR, 380, 2, .5, 803) + .25 * noise_map(GR, 90, 2, .5, 804)
    for s in sites:                                                                                                   # woods around prisons, mortars and camps, open ground round the big sites
        k = dict(prison=(.55, 330), mortar=(.45, 150), camp=(.4, 130), depot_ammo=(.25, 170)).get(s["kind"])
        if k: X_, Z_, sl = _win(s["x"], s["z"], k[1] * 1.4); q = np.hypot(X_ - s["x"], Z_ - s["z"]); f[sl] += k[0] * (1 - smoothstep(k[1] * .6, k[1] * 1.4, q))
        if s["kind"] in ("extraction", "airfield", "base_major"): R = .5 * math.hypot(s["w"], s["d"]); X_, Z_, sl = _win(s["x"], s["z"], R + 160); u, v = to_local(s["x"], s["z"], s["yaw"], X_, Z_); q = np.hypot(np.maximum(np.abs(u) - s["w"] / 2, 0), np.maximum(np.abs(v) - s["d"] / 2, 0)); f[sl] -= 1.6 * (1 - smoothstep(25, 130, q))
    keep = np.minimum.reduce([DP - 7.5, DD - 4.0, st - 13.0, tn - 12.0, dwat - 16.0, (Hq - 1.6) * 6, cut - 13.0]); allowed = (keep > 0) & ~tn_close & (slope < 1.05) & (Hq < 500 + 40 * noise_map(GR, 500, 2, .5, 805))
    # fields
    F = Fields(P, N, T); leaf, lsd = F.raster(GR); n = F.n; cnt = np.bincount(leaf.ravel(), minlength=n); mean = lambda a: np.bincount(leaf.ravel(), a.ravel().astype(np.float64), n) / np.maximum(cnt, 1)
    fk = np.minimum.reduce([DP - 8.5, DD - 3.2, rq - 11.0, st - 15.0, tn - 9.0, dwat - 26.0]); fopen = (fk > 0) & (slope < .19) & ~tn_close; h_ = mean(Hq); s_ = mean(np.where(water, 1, slope)); wet_ = mean(water)
    thr = _threshold(f, allowed & (clear < .47), tree_goal); wood = (f > thr) & (clear < .47); w_ = mean(wood); o_ = mean(fopen)
    d_t = np.min([np.hypot(*(np.stack([_leaf_xz(F, 0), _leaf_xz(F, 1)]) - np.array([[t["x"]], [t["z"]]]))) / t["radius"] for t in T], 0); want = (o_ > .42) & (s_ < .125) & (w_ < .42) & (h_ < 330) & (wet_ < .3) & (rng.random(n) < np.clip(1.32 - s_ * 5.2 - np.maximum(h_ - 200, 0) / 260, .1, .95))
    pasture = rng.random(n) < .13 + .10 * (s_ > .07); acc = want & ~pasture; cleared = want | (pasture & (o_ > .5) & (w_ < .35) & (s_ < .13)); wood &= ~(cleared[leaf] & (lsd > -1)); thr = _threshold(f, allowed & (clear < .47) & ~(cleared[leaf]), tree_goal); wood = (f > thr) & (clear < .47) & ~cleared[leaf] & allowed
    cop = noise_map(GR, 150, 2, .5, 811)                                                                           # mortars and camps always hide in a wood, however small
    def oval(x, z, r, long, wide):
        """Window and mask of an irregular oval wood lying at a random angle."""
        X_, Z_, sl = _win(x, z, r * 2.3); a = rng.uniform(0, math.pi); c, s_ = math.cos(a), math.sin(a); dx, dz = X_ - x, Z_ - z; return sl, np.hypot((dx * c + dz * s_) / long, (dz * c - dx * s_) / wide) < r * (1 + .85 * cop[sl])
    for s in sites:
        if s["kind"] in ("mortar", "camp"): sl, m_ = oval(s["x"], s["z"], 108 if s["kind"] == "mortar" else 86, 1.25, .95); wood[sl] |= m_ & allowed[sl]
        nc = dict(depot_ammo=2, depot_vehicle=2, base_minor=2, base_major=4, radar=1, comms=1, prison=0, harbour=1).get(s["kind"], 0); a0 = rng.uniform(0, 360)                       # copses near the fence, never on the gate side: a way in for sneaky people
        for q_ in range(nc):
            ra = math.radians(75 + (a0 + 210 * q_ / nc) % 210); far = min(s["w"] / 2 / max(abs(math.sin(ra)), 1e-6), s["d"] / 2 / max(abs(math.cos(ra)), 1e-6)); r = rng.uniform(46, 74); x, z = to_world(s["x"], s["z"], s["yaw"], -math.sin(ra) * (far + r * .8 + 30), math.cos(ra) * (far + r * .8 + 30))
            if max(abs(x), abs(z)) < HALF - 170: sl, m_ = oval(x, z, r, 1.5, .8); wood[sl] |= m_ & allowed[sl] & (st[sl] > 26)
    wood = _despeckle(wood, 90, 60); dw = ndi.distance_transform_edt(~wood).astype(np.float32) * GC - GC / 2; sdf = np.minimum.reduce([lsd - 4.0, fk, dw - 5.0, (.20 - ndi.uniform_filter(slope, 3)) * 220]); sdf[~acc[leaf]] = -50
    area = np.bincount(leaf.ravel(), (sdf > 0).ravel(), n) * GC * GC; acc &= area > 4200; sdf[~acc[leaf]] = -50; B = np.clip(.5 + sdf / 7.0, 0, 1); B = _drop_small(B, leaf, 3600)
    # rock, sand
    n1, n2 = noise_map(GR, 120, 3, .55, 806), noise_map(GR, 420, 3, .5, 807); rock = smoothstep(.62, .92, slope + .12 * n1); rock = np.maximum(rock, smoothstep(.25, .75, (Hq - 455) / 75 + n1 * .9 + n2 * .5) * (Hq > 380)); rock = np.maximum(rock, smoothstep(.50, .80, slope + .15 * n1) * (rq < 14) * .9)
    lakey = np.full_like(Hq, -1e3)
    for l in lakes: X_, Z_, sl = _win(l["x"], l["z"], l["r"] + 60); q = np.hypot(X_ - l["x"], Z_ - l["z"]) < l["r"] + 45; lakey[sl] = np.where(q, l["y"], lakey[sl])
    sand = (1 - smoothstep(1.1, 3.0, Hq + 1.1 * n1)) * (dsea < 170) * (1 - smoothstep(.30, .55, slope)); sand = np.maximum(sand, (1 - smoothstep(.3, 1.5, Hq - lakey + .7 * n1)) * (lakey > -500)); sand = np.maximum(sand, .62 * (1 - smoothstep(1.5, 5.8, rq + 1.6 * n1)) * (slope < .4)); sand *= (st > 2) * (1 - rock * .7)
    R = ndi.gaussian_filter(wood.astype(np.float32), .75); R *= np.clip(keep / 5.0 + .35, 0, 1) * (st > 4); G_ = rock * (st > 1) * (DP > 0); B *= (R < .5); sand *= (B < .5) * 1.0; land = ~water
    log("cover: forest %.1f %% of land, fields %.1f %%, %d fields" % (100 * R[land].mean(), 100 * B[land].mean(), acc.sum()))
    ids = field_ids(F, leaf, B, acc, rng); return dict(R=R, G=G_, B=B, A=sand, leaf=leaf, lsd=lsd, sdf=sdf, F=F, acc=acc, cleared=cleared, ids=ids, slope=slope, Hq=Hq, water=water, dwat=dwat, dsea=dsea, DP=DP, DD=DD, rq=rq, st=st, tn=tn, wood=wood, keep=keep)

def _win(x, z, r):
    a = axis(GR); i0, i1 = np.searchsorted(a, [x - r, x + r]); j0, j1 = np.searchsorted(a, [z - r, z + r]); X, Z = np.meshgrid(a[i0:i1], a[j0:j1]); return X, Z, (slice(j0, j1), slice(i0, i1))

def _leaf_xz(F, k):
    l = F.leaves; j, i = l[:, 4].astype(int), l[:, 5].astype(int); u, v = (l[:, 0] + l[:, 1]) / 2, (l[:, 2] + l[:, 3]) / 2; r = np.radians(F.yaw[j, i]); x = F.px[j, i] + u * np.cos(r) - v * np.sin(r); z = F.pz[j, i] - u * np.sin(r) - v * np.cos(r); return (x, z)[k]

def _threshold(f, allowed, goal):
    """Forest potential level that gives the wanted number of trees at one per 90 m2."""
    v = np.sort(f[allowed])[::-1]; k = min(len(v) - 1, int(goal * 90 / GC ** 2)); return v[k]

def _despeckle(m, lo, hole):
    """Remove woods smaller than lo cells and holes smaller than `hole` cells."""
    l, n = ndi.label(m); s = np.bincount(l.ravel()); m = m & (s[l] >= lo); l, n = ndi.label(~m); s = np.bincount(l.ravel()); return m | ((s[l] < hole) & ~m)

def _drop_small(B, leaf, amin):
    """Field pieces cut off by roads or streams that are too small or too narrow (under some 20 m) to plough."""
    m = B > .5; key = np.where(m, leaf + 1, 0); l = np.zeros_like(leaf); n = 0; same_r = (key[:, 1:] == key[:, :-1]) & m[:, 1:]; same_d = (key[1:] == key[:-1]) & m[1:]
    l = _label_same(key); s = np.bincount(l.ravel()); s[0] = 0; wide = np.zeros(len(s)); np.maximum.at(wide, l[m], ndi.distance_transform_edt(m)[m] * GC); bad = m & ((s[l] * GC * GC < amin) | (wide[l] < 11)); g = ndi.binary_dilation(bad, iterations=2) & ~(m & ~bad); return np.where(g, 0, B)

@njit(cache=True)
def _label_same(key):
    """Connected components of equal keys (4-neighbours), 0 = background."""
    n, m = key.shape; par = np.arange(n * m)
    def find(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for j in range(n):
        for i in range(m):
            if key[j, i] == 0: continue
            q = j * m + i
            if i > 0 and key[j, i - 1] == key[j, i]: par[find(q)] = find(q - 1)
            if j > 0 and key[j - 1, i] == key[j, i]: par[find(q)] = find(q - m)
    out = np.zeros((n, m), np.int32); ids = np.zeros(n * m, np.int32); c = 0
    for j in range(n):
        for i in range(m):
            if key[j, i] == 0: continue
            r = find(j * m + i)
            if ids[r] == 0: c += 1; ids[r] = c
            out[j, i] = ids[r]
    return out

def field_ids(F, leaf, B, acc, rng):
    """One id per field: crop by chance, rows along the long side, different from every neighbour."""
    tab = id_table(); nb = {}; m = acc[leaf]
    for s in (1, 3, 5):
        for a, b, x in ((leaf[:, s:], leaf[:, :-s], m[:, s:] & m[:, :-s]), (leaf[s:], leaf[:-s], m[s:] & m[:-s])):
            d = x & (a != b); q = np.unique(np.stack([a[d], b[d]], 1), axis=0)
            for u, v in q: nb.setdefault(int(u), set()).add(int(v)); nb.setdefault(int(v), set()).add(int(u))
    ids = np.zeros(F.n, np.uint8); crops = ["wheat", "stubble", "green", "soil", "corn", "meadow"]; w = np.array([.28, .19, .18, .13, .09, .13])
    for k in np.flatnonzero(acc):
        l = F.leaves[k]; yaw = F.yaw[int(l[4]), int(l[5])]; long_u = l[1] - l[0] >= l[3] - l[2]; an = (-yaw - 90 + (0 if long_u else 90)) % 180; b = int(round(an / 22.5)) % 8; used = {ids[q] for q in nb.get(int(k), ())}; got = 0
        for c in rng.choice(6, 6, replace=False, p=w):
            t = tab.get((CROP[crops[c]], b), []); t = [i for i in t if i not in used]
            if t: got = t[rng.integers(len(t))]; break
        if not got: t = [i for i in range(1, 256) if i not in used]; got = t[rng.integers(len(t))]
        ids[k] = got
    return ids

def write_ground(C, path):
    a = np.stack([C["R"], C["G"], C["B"], C["A"]], -1); a = (np.clip(a, 0, 1) * 255).round().astype(np.uint8); a.tofile(path); return a

def write_roads(C, layers, path):
    """Field ids reach about 7 m past the field edge so that texture filtering never mixes ids inside a visible field."""
    dp, dd, yard = layers; leaf, sd = C["F"].raster(RES); m = ndi.zoom((ndi.maximum_filter(C["B"], 3) > .02).astype(np.uint8), 2, order=0, grid_mode=True, mode="nearest") > 0; a = np.where(m & (sd > -.01), C["ids"][leaf], 0).astype(np.uint8)
    o = np.stack([enc(dp), enc(dd), (np.clip(yard, 0, 1) * 255).round().astype(np.uint8), a], -1); o.tofile(path); return o
