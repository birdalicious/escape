"""Hard check of a baked map against docs/TERRAIN_SPEC.md. Works from the files alone (plus the spec footprints).

    bpython validate.py [folder]         exit code 1 when anything fails
"""
import json, os, re, sys
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from models import FOOT, BUILDINGS, FENCES, VEHICLE, STATIC, NATURE, glb
from sitepick import KINDS
from cover import _label_same as label_same           # connected pieces of equal ids

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", "..")); DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "terrain", "gloopnarus"); FAIL = []; WARN = []
P = lambda f: os.path.join(DIR, f)

def check(ok, what, detail="", warn=False):
    ok = bool(ok); (None if ok else (WARN if warn else FAIL).append(what)); print(("  ok   " if ok else "  WARN " if warn else "  FAIL ") + what + (f"  [{detail}]" if detail != "" else "")); return ok

def head(t): print("\n" + t)

# ---------------------------------------------------------------- independent geometry (Godot yaw: degrees about +Y, counter-clockwise from above, 0 = front to -Z)
def axes(yaw): r = np.radians(np.asarray(yaw, float)); return np.stack([np.cos(r), -np.sin(r)], -1), np.stack([-np.sin(r), -np.cos(r)], -1)             # right, front as (x, z)

def godot_front(yaw):
    """Basis(Vector3.UP, yaw) * Vector3(0, 0, -1), written out from the rotation matrix."""
    r = np.radians(yaw); M = np.array([[np.cos(r), 0, np.sin(r)], [0, 1, 0], [-np.sin(r), 0, np.cos(r)]]); return M @ np.array([0, 0, -1.0])

def corners(x, z, w, d, yaw):
    a, f = axes(yaw); c = np.array([x, z]); return np.array([c + a * u * w / 2 + f * v * d / 2 for u, v in ((-1, -1), (-1, 1), (1, 1), (1, -1))])

def gap(A, B):
    """Separation of two boxes (x, z, w, d, yaw) by the separating axis theorem: > 0 apart, < 0 overlapping."""
    p, q = corners(*A), corners(*B); best = -1e9
    for yaw in (A[4], B[4]):
        for n in axes(yaw): s, t = p @ n, q @ n; best = max(best, t.min() - s.max(), s.min() - t.max())
    return best

def gaps(A, B):
    """gap() for whole arrays of box pairs, rows x, z, w, d, yaw."""
    def cor(Q): a, f = axes(Q[:, 4]); c = Q[:, None, :2]; s = np.array([(-1, -1), (-1, 1), (1, 1), (1, -1)]) / 2; return c + a[:, None] * (s[None, :, 0, None] * Q[:, None, 2, None]) + f[:, None] * (s[None, :, 1, None] * Q[:, None, 3, None])
    p, q = cor(A), cor(B); best = np.full(len(A), -1e9)
    for Q in (A, B):
        for n in axes(Q[:, 4]): s, t = (p * n[:, None]).sum(-1), (q * n[:, None]).sum(-1); best = np.maximum(best, np.maximum(t.min(1) - s.max(1), s.min(1) - t.max(1)))
    return best

def pairs(P, Q, r):
    """Index pairs (i, j) with |P_i - Q_j| < r_i (r: one radius per row of P), as two arrays."""
    l = cKDTree(Q).query_ball_point(P, r); n = np.array([len(v) for v in l]); return np.repeat(np.arange(len(P)), n), np.fromiter((v for w in l for v in w), int, n.sum())

def pt_gap(px, pz, B):
    """Distance of points from a box (negative inside); also row by row when the box entries are arrays."""
    x, z, w, d, yaw = B; a, f = axes(yaw); q = np.stack([np.asarray(px) - x, np.asarray(pz) - z], -1); u, v = np.abs((q * a).sum(-1)) - w / 2, np.abs((q * f).sum(-1)) - d / 2; return np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0)

def inside_grid(B, step=1.0):
    x, z, w, d, yaw = B; a, f = axes(yaw); u, v = np.meshgrid(np.linspace(-w / 2, w / 2, max(3, int(w / step) + 1)), np.linspace(-d / 2, d / 2, max(3, int(d / step) + 1))); u, v = u.ravel(), v.ravel(); return x + a[0] * u + f[0] * v, z + a[1] * u + f[1] * v


def main():
    global H, size, half
    head("files"); meta = json.load(open(P("meta.json"))); size = meta["size"]; half = size / 2; hr, gr, rr = meta["height_res"], meta["ground_res"], meta["roads_res"]
    check((size, hr, gr, rr, meta["tree_cell"]) == (15360.0, 4096, 2048, 4096, 128.0), "meta sizes")
    for f, n in (("height.bin", hr * hr * 2), ("ground.bin", gr * gr * 4), ("roads.bin", rr * rr * 4)): check(os.path.getsize(P(f)) == n, f + " size", os.path.getsize(P(f)))
    n_idx, n_tr = os.path.getsize(P("trees_index.bin")), os.path.getsize(P("trees.bin")); check(n_idx % 20 == 0 and n_tr % 48 == 0, "tree files are whole rows", f"{n_idx // 20} rows, {n_tr // 48} trees")
    raw = np.fromfile(P("height.bin"), "<u2").reshape(hr, hr); H = meta["height_min"] + raw / 65535.0 * (meta["height_max"] - meta["height_min"]); G = np.fromfile(P("ground.bin"), np.uint8).reshape(gr, gr, 4); R = np.fromfile(P("roads.bin"), np.uint8).reshape(rr, rr, 4); c = size / hr
    objs = json.load(open(P("objects.json"))); roads = json.load(open(P("roads.json"))); locs = json.load(open(P("locations.json"))); types = objs["types"]
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None; mp = Image.open(P("map.png")); check(mp.size == (4096, 4096), "map.png is 4096 x 4096", f"{os.path.getsize(P('map.png')) / 1e6:.1f} MB")
    spec = open(os.path.join(ROOT, "docs", "ASSET_SPEC.md")).read(); names = set(re.findall(r"[a-z]+(?:_[a-z0-9]+)*", spec)); check(set(meta["species"]) <= names and all(s.startswith(("tree_", "bush_", "reeds")) for s in meta["species"]), "species are nature models", len(meta["species"])); check(set(types) <= names, "object types exist in ASSET_SPEC", sorted(set(types) - names) or len(types))

    def y_at(x, z):
        """Surface height with the game's triangle split."""
        x, z = np.asarray(x, float), np.asarray(z, float); fx, fz = (x + half) / c - .5, (z + half) / c - .5; i, j = np.clip(np.floor(fx).astype(int), 0, hr - 2), np.clip(np.floor(fz).astype(int), 0, hr - 2); u, v = np.clip(fx - i, 0, 1), np.clip(fz - j, 0, 1); a, b, cc, d = H[j, i], H[j, i + 1], H[j + 1, i], H[j + 1, i + 1]; return np.where(u + v <= 1, a + (b - a) * u + (cc - a) * v, d + (cc - d) * (1 - u) + (b - d) * (1 - v))
    def tex(img, x, z):
        """Bilinear texture value like the shader sees it."""
        n = img.shape[0]; s = size / n; fx, fz = (np.asarray(x, float) + half) / s - .5, (np.asarray(z, float) + half) / s - .5; i, j = np.clip(np.floor(fx).astype(int), 0, n - 2), np.clip(np.floor(fz).astype(int), 0, n - 2); u, v = np.clip(fx - i, 0, 1), np.clip(fz - j, 0, 1); f = img.astype(float); return (f[j, i] * (1 - u) + f[j, i + 1] * u) * (1 - v) + (f[j + 1, i] * (1 - u) + f[j + 1, i + 1] * u) * v

    ax_ = -half + (np.arange(hr) + .5) * c
    def win(x, z, r, n=hr):
        """Index window of an n x n raster around a point, with the coordinates of its cells."""
        a = ax_ if n == hr else -half + (np.arange(n) + .5) * size / n; i0, i1 = np.searchsorted(a, [x - r, x + r]); j0, j1 = np.searchsorted(a, [z - r, z + r]); X_, Z_ = np.meshgrid(a[i0:i1], a[j0:j1]); return (slice(j0, j1), slice(i0, i1)), X_, Z_

    head("terrain"); lab, k = ndi.label(H < 0); sizes = np.bincount(lab.ravel()); sea = lab == sizes[1:].argmax() + 1; land = ~sea
    check(-46 < H.min() < -34, "sea floor goes down to about -40 m", f"{H.min():.1f}"); check(470 < H.max() < 620, "highest summit near 560 m", f"{H.max():.1f}"); check(k == 1, "no dry hollow below sea level outside the sea", k - 1)
    far = ndi.distance_transform_edt(sea[::4, ::4]) * c * 4; sg = np.hypot(*np.gradient(H[::4, ::4], c * 4)); check(sg[(far > 40)].max() < .6, "sea floor is smooth", f"steepest {sg[far > 40].max():.2f}"); check(np.median(H[::4, ::4][far > 1500]) < -30 if (far > 1500).any() else True, "deep water offshore")
    check(.55 < land.mean() < .85, "land share", f"{land.mean():.2f}"); south = sea[-300:].mean(); east = sea[:, -300:].mean(); check(south > .85 and east > .8 and sea[:200].mean() < .2, "sea along south and east, land in the north", f"south {south:.2f} east {east:.2f}")
    check(len(meta.get("lakes", [])) >= 2, "lakes listed", len(meta.get("lakes", []))); lakem = np.zeros_like(land)
    for q, l in enumerate(meta["lakes"]):
        w_, X, Z = win(l["x"], l["z"], l["r"] + 60); h_ = H[w_]; q_ = np.hypot(X - l["x"], Z - l["z"]); low = (q_ < l["r"]) & (h_ < l["y"]); lb, n = ndi.label(low); mid = lb[low.shape[0] // 2, low.shape[1] // 2]; main_ = lb == mid if mid else np.zeros_like(low); lakem[w_] |= main_; dep = l["y"] - h_[main_].min() if main_.any() else 0
        gx, gz = np.gradient(h_, c); sh = (np.abs(h_ - l["y"]) < .5) & ndi.binary_dilation(main_, iterations=3)
        check(n == 1 and mid > 0 and 2.5 < dep < 7 and not (main_ & (q_ > l["r"] - c)).any(), f"lake {q}: one basin inside its circle, nothing else lower", f"parts {n} depth {dep:.1f} m area {main_.sum() * c * c / 1e4:.1f} ha shore slope {np.hypot(gx, gz)[sh].mean():.2f}")

    head("ground and road masks"); lg = land[::2, ::2] & land[1::2, 1::2]; sh = [(G[..., k_][lg] > 127).mean() for k_ in range(4)]; check(.22 < sh[0] < .42 and .10 < sh[2] < .35, "land cover shares", "forest %.2f rock %.3f fields %.2f sand %.3f" % tuple(sh))
    for k_, n in enumerate(("forest", "rock", "field", "sand")):
        a = G[..., k_]; soft = ((a > 12) & (a < 243)).sum() / max(1, ((a[:, 1:] > 127) != (a[:, :-1] > 127)).sum() + ((a[1:] > 127) != (a[:-1] > 127)).sum()); check(soft > .5, f"{n} mask is antialiased", f"{soft:.2f} grey texels per edge step", warn=True)
    ov = ((G[..., 0] > 127) & (G[..., 2] > 127)).mean(); check(ov < 1e-4, "forest and fields do not overlap", f"{ov:.1e}")
    fm = np.repeat(np.repeat(G[..., 2] > 127, 2, 0), 2, 1); check((R[..., 3][fm] > 0).mean() > .999, "every field pixel has an id", f"{(R[..., 3][fm] > 0).mean():.5f}")
    ids = np.where(fm, R[..., 3], 0).astype(np.int32); lb = label_same(ids)
    big = np.bincount(lb.ravel()) > 60; clash = set()
    for s in (2, 3, 4, 5, 6):
        for a, b in ((lb[:, s:], lb[:, :-s]), (lb[s:], lb[:-s])):
            m = (a > 0) & (b > 0) & (a != b); u, v = a[m], b[m]; ia = ids[:, s:][m] if a.shape[1] != hr else ids[s:][m]; ib = ids[:, :-s][m] if a.shape[1] != hr else ids[:-s][m]; m2 = (ia == ib) & big[u] & big[v]; clash |= {(min(p, q), max(p, q)) for p, q in zip(u[m2].tolist(), v[m2].tolist())}
    nf = int(big[1:].sum()); check(len(clash) < .03 * nf, "neighbouring fields have different ids", f"{nf} fields, {len(clash)} equal pairs (pieces of one field cut by a road or ditch included)")

    head("roads"); N = np.array(roads["nodes"], float); E = roads["edges"]; km = {}
    for e in E: e["p"] = np.array(e["pts"], float); e["L"] = np.hypot(*np.diff(e["p"], axis=0).T); km[e["type"]] = km.get(e["type"], 0) + e["L"].sum() / 1000
    check(set(km) <= {"main", "side", "track"}, "road types", {k_: round(v, 1) for k_, v in km.items()}); check(all(np.allclose(e["p"][0], N[e["a"]], atol=.02) and np.allclose(e["p"][-1], N[e["b"]], atol=.02) for e in E), "edges start and end on their nodes"); sp = np.concatenate([e["L"] for e in E]); check(sp.min() >= 7.9 and sp.max() <= 25, "point spacing 8-25 m", f"{sp.min():.1f}..{sp.max():.1f}")
    comp = np.arange(len(N))
    def root(a):
        while comp[a] != a: comp[a] = comp[comp[a]]; a = comp[a]
        return a
    for e in E: comp[root(e["a"])] = root(e["b"])
    nc = len({root(k_) for k_ in range(len(N))}); check(nc == 1, "one connected road graph", f"{nc} part(s), {len(N)} nodes, {len(E)} edges"); loops = sum(e["a"] == e["b"] for e in E); par = len(E) - len({(min(e["a"], e["b"]), max(e["a"], e["b"])) for e in E}); check(loops == 0, "no edge returns to its own node", loops, warn=True); check(par <= 6, "parallel edges between the same nodes", par, warn=True)
    lim = dict(main=.105, side=.105, track=.165); worst = {}
    for e in E:
        p = e["p"]; y = y_at(p[:, 0], p[:, 1]); g = np.abs(np.diff(y)) / e["L"]; w = worst.setdefault(e["type"], [0, None, []]); w[2].append(g)
        if g.max() > w[0]: w[0] = g.max(); w[1] = p[g.argmax()].round().tolist()
    for t, (g, at, al) in worst.items(): al = np.concatenate(al); check(g <= lim[t], f"{t} roads: slope", f"max {g:.3f} at {at}, 99 % below {np.percentile(al, 99):.3f}")
    cr = []; ups = []
    for e in E:
        p = e["p"]; t = np.gradient(p, axis=0); t /= np.hypot(*t.T)[:, None]; n = np.stack([-t[:, 1], t[:, 0]], 1); w = e["width"] / 2; cr.append(np.abs(y_at(*(p + n * w).T) - y_at(*(p - n * w).T)) / (2 * w))
    cr = np.concatenate(cr); check(np.percentile(cr, 99) < .08, "flat across the road", f"cross slope mean {cr.mean():.3f}, 99 % {np.percentile(cr, 99):.3f}, max {cr.max():.2f}"); y0 = np.concatenate([y_at(*e["p"].T) for e in E]); check(y0.min() > .8, "roads stay dry", f"lowest {y0.min():.1f} m")
    # raster against polylines: distances recomputed from roads.json
    S = [(np.concatenate([e["p"][:-1] for e in E if (e["type"] == "track") == tr]), np.concatenate([e["p"][1:] for e in E if (e["type"] == "track") == tr]), np.concatenate([np.full(len(e["L"]), e["width"] / 2) for e in E if (e["type"] == "track") == tr])) for tr in (False, True)]; rng = np.random.default_rng(1)
    for ch, (a, b, hw) in enumerate(S):
        k_ = rng.integers(len(a), size=40000); t = rng.random(40000)[:, None]; q = a[k_] + (b[k_] - a[k_]) * t + rng.uniform(-14, 14, (40000, 2)); i, j = ((q[:, 0] + half) / size * rr).astype(int), ((q[:, 1] + half) / size * rr).astype(int); ok = (i >= 0) & (j >= 0) & (i < rr) & (j < rr); i, j = i[ok], j[ok]; x, z = (i + .5) * size / rr - half, (j + .5) * size / rr - half
        kd = cKDTree((a + b) / 2); _, nb = kd.query(np.stack([x, z], 1), k=12); A, B = a[nb], b[nb]; ex = B - A; t = np.clip(((np.stack([x, z], 1)[:, None] - A) * ex).sum(-1) / (ex ** 2).sum(-1), 0, 1); d = (np.hypot(*np.moveaxis(A + ex * t[..., None] - np.stack([x, z], 1)[:, None], -1, 0)) - hw[nb]).min(1); want = np.clip(128 - d * 8, 0, 255); have = R[j, i, ch].astype(float)
        check((have >= want - 1.5).all(), ("paved" if ch == 0 else "dirt") + " distance field never misses a road", int((have < want - 1.5).sum())); check((np.abs(have - want) < 1.5).mean() > .9, ("paved" if ch == 0 else "dirt") + " distance field matches the polylines", f"{(np.abs(have - want) < 1.5).mean():.3f} exact (rest: yards, drives)")

    head("trees"); I = np.fromfile(P("trees_index.bin"), "<i4").reshape(-1, 5); T = np.fromfile(P("trees.bin"), "<f4").reshape(-1, 12); n = len(T); o = np.argsort(I[:, 3]); check((I[o, 3] == np.r_[0, np.cumsum(I[o, 4])[:-1]]).all() and I[:, 4].sum() == n and (I[:, 4] > 0).all(), "index covers every instance exactly once"); check(I[:, :2].min() >= 0 and I[:, :2].max() < size / 128 and I[:, 2].min() >= 0 and I[:, 2].max() < len(meta["species"]), "cells and species in range")
    key = I[:, 0] * 1000 + I[:, 1]; u, cn = np.unique(key, return_counts=True); check(cn.max() <= 5 and len(np.unique(I[:, :3], axis=0)) == len(I), "at most 5 species per cell", f"max {cn.max()} in {len(u)} cells"); check(550000 <= n <= 750000, "550-750k instances", n)
    row = np.repeat(np.arange(len(I)), I[:, 4])[np.argsort(np.argsort(np.concatenate([np.arange(a, a + b) for a, b in I[:, 3:5]])))] if not (I[:, 3] == np.r_[0, np.cumsum(I[:, 4])[:-1]]).all() else np.repeat(np.arange(len(I)), I[:, 4]); tx = T[:, 3] + (-half + (I[row, 0] + .5) * 128); tz = T[:, 11] + (-half + (I[row, 1] + .5) * 128); ts = I[row, 2]
    check(np.abs(T[:, [3, 11]]).max() <= 64.01, "offsets stay in their cell"); s = np.hypot(T[:, 0], T[:, 8]); st = (s - .75) / .05; check(np.abs(st - st.round()).max() < 1e-3 and s.min() > .749 and s.max() < 1.301 and len(np.unique(st.round())) <= 12, "scale in 12 steps 0.75-1.3"); ya = np.arctan2(-T[:, 8], T[:, 0]) / (2 * np.pi / 32); check(np.abs(ya - ya.round()).max() < 1e-3, "yaw in 32 steps"); check(np.abs(T[:, 0] - T[:, 10]).max() < 1e-5 and np.abs(T[:, 2] + T[:, 8]).max() < 1e-5 and np.abs(T[:, 5] - s).max() < 1e-5 and not T[:, [1, 4, 6, 9]].any(), "rows are rotation about Y times scale")
    dy = np.abs(T[:, 7] - y_at(tx, tz)); check(dy.max() < .03, "trees stand on the ground", f"max error {dy.max():.3f} m"); zs = []
    for a, b in I[I[:, 4] > 60][:, 3:5]: q = T[a:a + b, 3]; m = b // 5; zs.append((q[:m].mean() - q.mean()) / (q.std() / np.sqrt(m)))
    check(np.std(zs) < 1.35, "random order inside cells", f"z spread {np.std(zs):.2f} (1 = random)")
    d = (128 - np.maximum(tex(R[..., 0], tx, tz), tex(R[..., 1], tx, tz))) / 8; check(d.min() >= 3.7, "no plant within 4 m of a road", f"closest {d.min():.2f} m"); yt = y_at(tx, tz); reeds = ts == meta["species"].index("reeds") if "reeds" in meta["species"] else np.zeros(n, bool); check(yt[~reeds].min() > .3, "no plant in the sea", f"lowest {yt[~reeds].min():.2f}"); lw = lakem[((tz + half) / c).astype(int), ((tx + half) / c).astype(int)]; check((lw & ~reeds).sum() == 0, "no tree in a lake", int((lw & ~reeds).sum()))
    fr = tex(G[..., 0], tx, tz) / 255; istree = np.array([q.startswith("tree") for q in meta["species"]])[ts]; fa = (G[..., 0] / 255.0 > .6).sum() * (size / gr) ** 2; dens = fa / max(1, (istree & (fr > .6)).sum()); check(70 < dens < 115, "forest density about 1 tree per 90 m2", f"{dens:.0f}"); hi = yt > 300; sprc = np.isin(ts, [meta["species"].index(q) for q in ("tree_spruce_a", "tree_spruce_b")]); check(sprc[hi & istree].mean() > .5 and sprc[(yt < 120) & istree].mean() < .25, "spruce high up, broadleaf below", f"{sprc[hi & istree].mean():.2f} above 300 m, {sprc[(yt < 120) & istree].mean():.2f} below 120 m")
    KT = cKDTree(np.stack([tx, tz], 1))
    j, i = np.nonzero(G[2::4, 2::4, 0] > 200); q = np.stack([(i * 4 + 2.5) * size / gr - half, (j * 4 + 2.5) * size / gr - half], 1); near = KT.query(q)[0]; check((near < 16).mean() > .97, "where the mask says forest there are trees", f"{(near < 16).mean():.3f}")

    head("objects"); it = np.array([[r[0], r[1], r[2], r[3], r[4]] for r in objs["items"]], float); nm = np.array(types)[it[:, 0].astype(int)]; ox, oy, oz, oa = it[:, 1:].T; cnt = dict(zip(*np.unique(nm, return_counts=True))); check((np.abs(it[:, [1, 3]]) < half - 3).all(), "inside the map", len(it)); foot = np.array([FOOT[n_][:2] for n_ in nm]); g = np.abs(oy - y_at(ox, oz)); pier = nm == "pier"; check(g[~pier].max() < .03, "origins on the ground", f"max error {g[~pier].max():.3f}"); check((oy[pier] == 0).all(), "piers at sea level", int(pier.sum()))
    B = np.column_stack([ox, oz, foot, oa]); isb = np.isin(nm, list(BUILDINGS)); solidb = isb & ~np.isin(nm, ["bus_stop"]); rad = np.hypot(foot[:, 0], foot[:, 1]) / 2; bi = np.flatnonzero(isb); kb = cKDTree(B[bi, :2]); bad = []
    ia, ib = pairs(B[bi, :2], B[bi, :2], rad[bi] + 21); m = ia < ib; ia, ib = bi[ia[m]], bi[ib[m]]; g = gaps(B[ia], B[ib]); bad = [(str(nm[ia[k_]]), str(nm[ib[k_]]), *B[ia[k_], :2].round().tolist()) for k_ in np.flatnonzero(g < .02)]
    check(not bad, "buildings do not overlap", f"{len(bi)} buildings" if not bad else bad[:5])
    under = []; wetb = []
    for k_ in bi: gx, gz = inside_grid(B[k_], 1.2); y = y_at(gx, gz); under.append(np.ptp(y)); wetb.append(y.min())
    under = np.array(under); check(under.max() < 1.0, "height change under footprints < 1 m", f"max {under.max():.2f}, 95 % {np.percentile(under, 95):.2f}" + (f" {nm[bi[under.argmax()]]} {B[bi[under.argmax()], :2].round().tolist()}" if under.max() >= 1 else "")); check(min(wetb) > .3, "buildings are dry", f"lowest corner {min(wetb):.1f} m")
    segs = np.concatenate([np.column_stack([e["p"][:-1], e["p"][1:], np.full(len(e["L"]), e["width"] / 2)]) for e in E]); ks = cKDTree((segs[:, :2] + segs[:, 2:4]) / 2)
    def road_gap(b):
        r = np.hypot(b[2], b[3]) / 2 + 16; best = 99.0; t = np.linspace(0, 1, 9)[:, None]
        for s_ in ks.query_ball_point(b[:2], r + 8): a_ = segs[s_]; q_ = a_[:2] + (a_[2:4] - a_[:2]) * t; best = min(best, float(pt_gap(q_[:, 0], q_[:, 1], b).min()) - a_[4])
        return best
    rg = np.array([road_gap(B[k_]) for k_ in bi]); worst_ = rg.argmin(); check(rg.min() > .6, "buildings keep off the roads", f"closest {rg.min():.2f} m ({nm[bi[worst_]]} at {B[bi[worst_], :2].round().tolist()})")
    house = np.isin(nm[bi], ["house_a", "house_b", "house_c", "house_d", "cottage", "shop", "apartment"]); a_, f_ = axes(oa[bi]); face = []; setb = []
    for q, k_ in enumerate(bi):
        if not house[q]: continue
        r = 60; s_ = ks.query_ball_point(B[k_, :2], r)
        if not s_: continue
        t = np.linspace(0, 1, 5)[:, None]; pts = np.concatenate([segs[v][:2] + (segs[v][2:4] - segs[v][:2]) * t for v in s_]) - B[k_, :2]; m = pts[np.hypot(*pts.T).argmin()]; face.append(np.degrees(np.arccos(np.clip(m @ f_[q] / np.hypot(*m), -1, 1)))); setb.append(rg[q])
    face = np.array(face); check((face < 50).mean() > .88, "houses face their road", f"{(face < 50).mean():.3f} of {len(face)}; behind them {(face > 130).mean():.3f}"); setb = np.array(setb); check(np.percentile(setb, 5) > 3.5 and np.percentile(setb, 90) < 14, "set back 4-9 m", f"5 % {np.percentile(setb, 5):.1f}, median {np.median(setb):.1f}, 90 % {np.percentile(setb, 90):.1f}")
    ia, it_ = pairs(B[bi, :2], np.stack([tx, tz], 1), rad[bi] + 6.2); d_ = pt_gap(tx[it_], tz[it_], B[bi[ia]].T); bad = int((d_ < 5.95).sum()); check(bad == 0, "no plant within 6 m of a building", f"{bad} bad, closest {d_.min():.2f} m")
    kf = np.flatnonzero(~isb & ~np.isin(nm, ["camo_net", "helipad", "pier"])); ia, ib = pairs(B[kf, :2], B[bi, :2], rad[kf] + 21); ia, ib = kf[ia], bi[ib]; g = gaps(B[ia], B[ib]); hit = [(str(nm[ia[k_]]), str(nm[ib[k_]]), *B[ia[k_], :2].round(1).tolist()) for k_ in np.flatnonzero(g < -.12)]
    check(len(hit) == 0, "nothing sticks into a building", f"{len(kf)} props and fences" if not hit else f"{len(hit)}: {hit[:4]}"); pp = np.flatnonzero(nm == "power_pole"); dn = cKDTree(B[pp, :2]).query(B[pp, :2], k=2)[0][:, 1]; check(40 < np.median(dn) < 50, "power poles every 45 m", f"{len(pp)}, median {np.median(dn):.1f} m")

    head("locations"); by = {}
    for l in locs: by.setdefault(l["kind"], []).append(l)
    want = dict(town=39, airfield=2, base_major=1, base_minor=5, prison=4, mortar=12, comms=6, depot_ammo=8, depot_vehicle=7, roadblock=12, camp=10, radar=1, ruin=4, harbour=1, extraction=8); check(all(len(by.get(k_, [])) >= v for k_, v in want.items()), "counts per kind", " ".join(f"{k_} {len(by[k_])}" for k_ in by)); sz = {s_: sum(l["size"] == s_ for l in by["town"]) for s_ in ("city", "town", "village", "hamlet")}; check(sz["city"] >= 2 and sz["town"] >= 7 and sz["village"] >= 16 and sz["hamlet"] >= 14, "settlement sizes", sz); check(len({l["id"] for l in locs}) == len(locs) and len({l["name"] for l in locs}) == len(locs), "unique ids and names")
    check(all(abs(l["y"] - y_at(l["x"], l["z"])) < .05 for l in locs), "centres on the ground"); KN = cKDTree(np.concatenate([e["p"] for e in E])); own = np.concatenate([np.full(len(e["p"]), e["a"]) for e in E]); far = [(l["id"], round(float(KN.query(l["slots"]["gate"])[0]), 1)) for l in locs if KN.query(l["slots"]["gate"])[0] > (9 if l["kind"] in ("farm", "roadblock") else 1.5)]; check(not far, "every gate is on the road graph", far[:6] or len(locs)); main_root = root(E[0]["a"]); check(all(root(int(own[KN.query(l["slots"]["gate"])[1]])) == main_root for l in locs), "every location is reachable")
    pos = lambda l: np.array([l["x"], l["z"]]); dist = lambda a, b: float(np.hypot(*(pos(a) - pos(b)))); pr = by["prison"]; check(min(dist(a, b) for k_, a in enumerate(pr) for b in pr[:k_]) >= 2500, "prisons at least 2.5 km apart", round(min(dist(a, b) for k_, a in enumerate(pr) for b in pr[:k_]))); bases = by["base_major"] + by["base_minor"] + by["airfield"]; check(min(dist(a, b) for a in pr for b in bases) >= 1200, "prisons at least 1.2 km from bases", round(min(dist(a, b) for a in pr for b in bases)))
    a = -half + (np.arange(gr) + .5) * size / gr; wood = [float((G[..., 0][w_] > 127)[np.hypot(X - l["x"], Z - l["z"]) < 400].mean()) for l in pr for w_, X, Z in [win(l["x"], l["z"], 400, gr)]]; check(min(wood) > .3, "forest around every prison", [round(w, 2) for w in wood]); hid = {l["id"]: float((G[..., 0][w_] > 127)[np.hypot(X - l["x"], Z - l["z"]) < 120].mean()) for k_ in ("mortar", "camp") for l in by[k_] for w_, X, Z in [win(l["x"], l["z"], 120, gr)]}; bare = {k_: round(v, 2) for k_, v in hid.items() if v < (.5 if k_.startswith("mortar") else .3)}; check(not bare, "mortars and camps are hidden in woods", bare or f"wood within 120 m: {min(hid.values()):.2f} to {max(hid.values()):.2f}"); mo = by["mortar"]; dm = [min(dist(a_, b_) for b_ in mo if b_ is not a_) for a_ in mo]; check(max(dm) <= 3500, "each mortar within 3.5 km of another", round(max(dm)))
    GX, GZ = np.meshgrid(a, a); cov = np.min([np.hypot(GX[::16, ::16] - l["x"], GZ[::16, ::16] - l["z"]) for l in mo], 0)[lg[::16, ::16]]; check((cov < 4000).mean() > .95, "mortars reach the whole country (4 km)", f"{(cov < 4000).mean():.3f}", warn=True); tw = by["town"]; mp_ = np.concatenate([e["p"] for e in E if e["type"] == "main"]); km_ = cKDTree(mp_); check(max(km_.query(pos(l))[0] for l in by["roadblock"]) < 8, "roadblocks sit on main roads"); check(min(dist(l, t_) - t_["radius"] for l in by["roadblock"] for t_ in tw) > 350, "roadblocks away from towns", round(min(dist(l, t_) - t_["radius"] for l in by["roadblock"] for t_ in tw)))
    all_ko = cKDTree(B[:, :2])
    zs_ = []
    for l in by["extraction"]:
        w_, X, Z = win(l["x"], l["z"], 75); s_ = float(np.hypot(*np.gradient(H[w_], c))[np.hypot(X - l["x"], Z - l["z"]) < 60].max()); zs_.append(s_); no = len(all_ko.query_ball_point(pos(l), 60)); nt = len(KT.query_ball_point(pos(l), 60)); db = min(dist(l, b) for b in bases + pr); lo = min(dist(l, b) for b in bases)
        if not (no == 0 and nt == 0 and s_ < .09 and lo > 1200): check(False, f"{l['id']} clear and flat", f"objects {no} trees {nt} slope {s_:.3f} base at {lo:.0f}")
    check(not any("extraction" in f and "clear" in f for f in FAIL), "extraction zones: 60 m free of objects and plants, flat, far from bases", f"steepest {max(zs_):.3f}")
    # runway: read back from the paved mask around the large airfield
    af = next(l for l in by["airfield"] if l["size"] == "large"); ax, fx = axes(af["yaw"]); u = np.linspace(-746, 746, 400); v = np.linspace(-20.5, 20.5, 12); U, V = np.meshgrid(u, v); rx, rz = af["x"] + ax[0] * U + fx[0] * (V - 120), af["z"] + ax[1] * U + fx[1] * (V - 120); y = y_at(rx, rz); A = np.column_stack([U.ravel(), V.ravel(), np.ones(U.size)]); co, *_ = np.linalg.lstsq(A, y.ravel(), rcond=None); res = np.abs(y.ravel() - A @ co).max(); check(res < .3 and abs(co[0]) < .012, "runway 1500 m flat", f"residual {res:.3f} m, grade {100 * co[0]:.2f} %"); check((tex(R[..., 0], rx, rz) > 127).all(), "runway is paved in roads.bin")
    # runway slots: measured from the slot alone, with every object, parked vehicle, gun and plant on the map
    HIGH = dict(tree_spruce_a=17, tree_spruce_b=12, tree_pine=16, tree_oak=13, tree_beech=15, tree_birch=12, tree_poplar=18, tree_apple=5, tree_dead=9); tall = np.array([HIGH.get(q, 0) for q in meta["species"]], float)[ts] * T[:, 5]; tree_ = np.array([q in HIGH for q in meta["species"]])[ts]
    more = [(p["x"], p["z"], *VEHICLE[p["cls"]], p["yaw"], p["cls"]) for l in locs for p in l["slots"]["park"]] + [(p["x"], p["z"], STATIC[p["type"]], STATIC[p["type"]], p["yaw"], p["type"]) for l in locs for p in l["slots"]["static"]]; S_ = np.vstack([B, np.array([q[:5] for q in more], float)]); sn = np.concatenate([nm, [q[5] for q in more]])
    for l in by["airfield"]:
        r_ = l["slots"].get("runway", []); shape = len(r_) == 2 and all(len(q) == 3 for q in r_); check(shape, f"{l['id']}: runway slot has two points")
        if not shape: continue
        e0, e1 = np.array(r_[0], float), np.array(r_[1], float); d_ = (e1 - e0)[[0, 2]]; L_ = np.hypot(*d_); d_ /= L_; n_ = np.array([-d_[1], d_[0]]); yw = float(np.degrees(np.arctan2(-n_[0], -n_[1]))); at = lambda u, v: (e0[0] + d_[0] * u + n_[0] * v, e0[2] + d_[1] * u + n_[1] * v); big_ = l["size"] == "large"
        U, V = np.meshgrid(np.linspace(0, L_, 300), np.linspace(-10, 10, 7)); y = y_at(*at(U, V)); A = np.column_stack([U.ravel(), V.ravel(), np.ones(U.size)]); co, *_ = np.linalg.lstsq(A, y.ravel(), rcond=None); res = np.abs(y.ravel() - A @ co).max(); check(max(abs(q[1] - y_at(q[0], q[2])) for q in r_) < .02 and res < .3 and np.hypot(co[0], co[1]) < .015, f"{l['id']}: runway on the ground and flat", f"{L_:.0f} m, residual {res:.3f} m, grade {100 * co[0]:.2f} %, across {100 * co[1]:.2f} %")
        if big_: check((tex(R[..., 0], *at(np.array([-19.0, L_ + 19]), np.zeros(2))) > 127).all() and (tex(R[..., 0], *at(np.array([-24.0, L_ + 24]), np.zeros(2))) < 127).all(), f"{l['id']}: ends lie 20 m inside the paving")
        bx = lambda u, w, d: np.tile([*at(u, 0.0), w, d, yw], (len(S_), 1)); hit = [(str(sn[k_]), *S_[k_, :2].round().tolist()) for Q in (bx(L_ / 2, L_, 50.0), bx(-210.0, 420.0, 120.0), bx(L_ + 210, 420.0, 120.0)) for k_ in np.flatnonzero(gaps(S_, Q) < 0)]; check(not hit, f"{l['id']}: nothing solid beside the runway (25 m) or in the approaches (60 x 400 m)", hit[:5] or "")
        rel = np.stack([tx - e0[0], tz - e0[2]], 1); u, v = rel @ d_, np.abs(rel @ n_); past = np.maximum(-u, u - L_); t1 = (past < 0) & (v < 25); t2 = (past >= 0) & (past < 220) & (v < 60) & tree_; t3 = (past >= 220) & (past < 420) & (v < 60) & (tall >= 12); check(not (t1 | t2 | t3).any(), f"{l['id']}: no plant on the runway, no tree within 200 m of its ends, none above 12 m within 400 m", [int(q.sum()) for q in (t1, t2, t3)] if (t1 | t2 | t3).any() else f"{int(((past >= 0) & (past < 420) & (v < 60)).sum())} low plants")
        sky = []
        for o_, g_ in ((0.0, -1), (L_, 1)): t = np.arange(60.0, 4000, 15); q = [at(o_ + g_ * t, np.full(len(t), w_)) for w_ in (-75.0, 0.0, 75.0)]; sky.append(max(float(np.degrees(np.arctan2(np.maximum(y_at(x, z), 0) - y_at(*at(o_, 0.0)), t))[(np.abs(x) < half) & (np.abs(z) < half)].max()) for x, z in q))
        check(max(sky) < 3.0, f"{l['id']}: open sky past both ends (4 km)", "ground at most %.1f and %.1f degrees above the runway" % tuple(sky))

    head("slots"); CR = {"crate_ammo", "crate_weapons", "crate_launchers", "crate_medical", "crate_supply"}; PO = {"ground", "tower", "inside"}; keys = ("park", "static", "guard", "patrol", "loot", "spawn", "gate"); tot = {k_: sum(len(l["slots"][k_]) for l in locs) for k_ in keys[:-1]}; check(all(all(k_ in l["slots"] for k_ in keys) for l in locs), "all slot keys present", tot); check(all(p["cls"] in VEHICLE for l in locs for p in l["slots"]["park"]) and all(p["type"] in STATIC for l in locs for p in l["slots"]["static"]) and all(p["type"] in CR for l in locs for p in l["slots"]["loot"]) and all(p["post"] in PO for l in locs for p in l["slots"]["guard"]), "slot values are legal")
    pk = [(l["id"], p) for l in locs for p in l["slots"]["park"]]; PB = [(p["x"], p["z"], *VEHICLE[p["cls"]], p["yaw"]) for _, p in pk]; kp = cKDTree(np.array([b[:2] for b in PB])); bad = [(pk[a][0], pk[a][1]["cls"], pk[b][1]["cls"]) for a in range(len(PB)) for b in kp.query_ball_point(PB[a][:2], 30) if b > a and gap(PB[a], PB[b]) < .05]; check(not bad, "parking spots do not overlap", bad[:5] or len(PB)); room = {"hangar", "aircraft_shelter", "garage", "warehouse", "barn", "camo_net", "helipad"}; bad = []; tilt = []
    ok_oh = {"heli": {"lamp_post"}}
    for (id_, p), b in zip(pk, PB):
        for q in all_ko.query_ball_point(b[:2], np.hypot(b[2], b[3]) / 2 + 21):
            if nm[q] in room or nm[q] in ok_oh.get(p["cls"], ()): continue
            if gap(b, B[q]) < .0: bad.append((id_, p["cls"], nm[q], round(p["x"]), round(p["z"])))
        gx, gz = inside_grid(b, 2.0); y = y_at(gx, gz); A = np.column_stack([gx - b[0], gz - b[1], np.ones(len(gx))]); co, *_ = np.linalg.lstsq(A, y, rcond=None); tilt.append((np.hypot(co[0], co[1]), np.abs(y - A @ co).max(), id_, p["cls"]))
    check(not bad, "nothing stands on a parking spot", bad[:5] or ""); t1, t2 = max(tilt), max(tilt, key=lambda t: t[1]); check(t1[0] < .075 and t2[1] < .3, "parking spots are flat", f"steepest {t1[0]:.3f} ({t1[2]} {t1[3]}), roughest {t2[1]:.2f} m ({t2[2]} {t2[3]})")
    mount = dict(static_mortar={"sandbag_ring"}, static_howitzer={"hbarrier_5"}, static_aa={"hbarrier_5"}, static_hmg={"sandbag_nest", "bunker_small", "bunker_large"}, static_hmg_east={"sandbag_nest", "bunker_small", "bunker_large"}, static_gmg={"sandbag_nest", "bunker_small", "bunker_large"}, static_at={"sandbag_nest", "bunker_small", "bunker_large"}); bad = []; ns = {}
    for l in locs:
        for p in l["slots"]["static"]:
            ns[p["type"]] = ns.get(p["type"], 0) + 1
            if p["type"] in mount and not any(nm[q] in mount[p["type"]] for q in all_ko.query_ball_point((p["x"], p["z"]), 7.5)): bad.append((l["id"], p["type"]))
    check(not bad, "guns stand in matching fortifications", bad[:5] or ns); hard = [k_ for k_ in range(len(nm)) if nm[k_] not in ("camo_net", "helipad", "hangar", "aircraft_shelter", "campfire", "pier", "sandbag_ring", "sandbag_nest")]; kh = cKDTree(B[hard, :2]); bad = []
    for l in locs:
        for p in l["slots"]["guard"]:
            if p["post"] != "ground": continue
            for q in kh.query_ball_point((p["x"], p["z"]), 22):
                if pt_gap(p["x"], p["z"], B[hard[q]]) < .22: bad.append((l["id"], nm[hard[q]], round(p["x"], 1), round(p["z"], 1)))
        for sx, sz_ in l["slots"]["spawn"]:
            for q in kh.query_ball_point((sx, sz_), 22):
                if pt_gap(sx, sz_, B[hard[q]]) < .25: bad.append((l["id"], "spawn", nm[hard[q]]))
    check(not bad, "guards and spawn points stand free", bad[:5] or ""); dg = [abs(p["y"] - y_at(p["x"], p["z"])) for l in locs for k_ in ("guard", "loot", "static", "park") for p in l["slots"][k_] if p.get("post", "ground") == "ground"]; check(max(dg) < .5, "slot heights on ground or floor", f"max {max(dg):.2f}"); tower = [p["y"] - y_at(p["x"], p["z"]) for l in locs for p in l["slots"]["guard"] if p["post"] == "tower"]; check(min(tower) > 4.5, "tower guards are up in their towers", f"{min(tower):.1f}..{max(tower):.1f} m, {len(tower)}")
    np_, off, blocked = [], [], []; bk = np.flatnonzero(isb); kbb = cKDTree(B[bk, :2])
    for l in locs:
        tpl = "airstrip" if l["kind"] == "airfield" and l["size"] == "small" else l["kind"]
        for lp in l["slots"]["patrol"]:
            q = np.array(lp); np_.append(len(q)); w, d_ = KINDS[tpl][1:3] if tpl in KINDS else (2 * l["radius"], 2 * l["radius"]); pd = np.maximum(pt_gap(q[:, 0], q[:, 1], (l["x"], l["z"], w, d_, l["yaw"])), 0); cd = np.hypot(q[:, 0] - l["x"], q[:, 1] - l["z"]); off.append((cd.min() if l["kind"] != "town" else 99, pd.max(), l["id"]))
            for a_, b_ in zip(q, np.roll(q, -1, 0)):
                L = np.hypot(*(b_ - a_)); s_ = a_ + (b_ - a_) * np.linspace(0, 1, max(3, int(L / 3)))[:, None]; ys = y_at(*s_.T); ds = L / (len(s_) - 1)
                if ys.min() < .5 or np.abs(np.diff(ys)).max() / ds > .95 or lakem[((s_[:, 1] + half) / c).astype(int), ((s_[:, 0] + half) / c).astype(int)].any(): blocked.append((l["id"], "terrain"))
                if l["kind"] != "town":
                    for k_ in set(sum(kbb.query_ball_point(s_, 14), [])):
                        if pt_gap(s_[:, 0], s_[:, 1], B[bk[k_]]).min() < .1: blocked.append((l["id"], nm[bk[k_]]))
    need = [l["id"] for l in locs if l["kind"] not in ("farm", "extraction") and not l["slots"]["patrol"]]; check(min(np_) >= 4 and max(np_) <= 10 and not need, "patrol loops of 4-10 points", f"{len(np_)} loops" if not need else need); near_ = min(off); far_ = max(off, key=lambda t: t[1]); check(near_[0] >= 79 or near_[2].startswith(("airfield", "base", "harbour")), "patrols keep 80 m from the centre", near_[::2], warn=True); check(far_[1] <= 400, "patrols within 400 m of the perimeter", f"{far_[1]:.0f} {far_[2]}"); check(not blocked, "patrol legs are walkable", blocked[:6] or "")
    blk = [k_ for k_ in range(len(nm)) if nm[k_] == "prison_block"]; bad = []
    for l in pr:
        s_ = l["slots"]; b = min(blk, key=lambda k_: np.hypot(ox[k_] - l["x"], oz[k_] - l["z"])); cg = [float(pt_gap(p["x"], p["z"], B[b])) for p in s_["cells"]]; walls = [k_ for k_ in all_ko.query_ball_point(pos(l), 60) if nm[k_] in ("prison_wall", "prison_gate")]; tw_ = sum(p["post"] == "tower" for p in s_["guard"]); ty = [p["type"] for p in s_["loot"]]; pol = B[walls, :2]; a_, f_ = axes(l["yaw"]); uu, vv = (pol - pos(l)) @ a_, (pol - pos(l)) @ f_; yu, yv = (np.array(s_["yard"]) - pos(l)) @ a_, (np.array(s_["yard"]) - pos(l)) @ f_
        if not (len(cg) == 6 and max(cg) < -.9 and len(walls) == 30 and tw_ == 2 and 6 <= len(s_["guard"]) <= 9 and ty == ["crate_weapons"] and 2 <= len(s_["park"]) <= 3 and uu.min() < yu < uu.max() and vv.min() < yv < vv.max() and all(abs(p["y"] - oy[b] - .1) < .06 for p in s_["cells"])): bad.append((l["id"], len(cg), max(cg), len(walls), tw_, len(s_["guard"]), ty, len(s_["park"])))
    check(not bad, "prisons complete: 6 cells inside the block, closed wall with gate, 2 towers, 6-9 guards, weapons crate, 2-3 vehicles", bad or [len(l["slots"]["guard"]) for l in pr]); bm = by["base_major"][0]["slots"]; cc = {k_: sum(p["cls"] == k_ for p in bm["park"]) for k_ in VEHICLE}; st_ = {k_: sum(p["type"] == k_ for p in bm["static"]) for k_ in STATIC}; check(cc["truck"] + cc["mrap"] >= 6 and cc["apc"] >= 4 and cc["tank"] >= 3 and cc["spg"] >= 2 and cc["heli"] >= 4 and st_["static_howitzer"] >= 3 and st_["static_aa"] >= 2, "main base is fully equipped", {**{k_: v for k_, v in cc.items() if v}, **{k_: v for k_, v in st_.items() if v}})
    bad = [l["id"] for l in by["base_minor"] if not (sum(p["cls"] == "truck" for p in l["slots"]["park"]) >= 2 and sum(p["cls"] in ("mrap", "apc") for p in l["slots"]["park"]) >= 2 and any(p["cls"] in ("tank", "aa") for p in l["slots"]["park"]) and any(p["cls"] == "heli" for p in l["slots"]["park"]) and l["slots"]["static"])]; check(not bad, "minor bases are fully equipped", bad or ""); bad = [l["id"] for l in mo if not (sum(p["type"] == "static_mortar" for p in l["slots"]["static"]) == 2 and 4 <= len(l["slots"]["guard"]) <= 6 and any(p["type"] == "crate_ammo" for p in l["slots"]["loot"]) and len(l["slots"]["park"]) == 1)]; check(not bad, "mortar sites complete", bad or "")

    head("orientation"); check(np.allclose(godot_front(90), [-1, 0, 0], atol=1e-9) and np.allclose([axes(q)[1] for q in (0, 90, 37.5)], [godot_front(q)[[0, 2]] for q in (0, 90, 37.5)]), "yaw helpers agree with Godot's rotation matrix"); check(all(y_at(l["x"], l["z"]) > .5 for l in locs) and (tex(R[..., 0], rx, rz) > 127).all(), "rows are z and columns are x (sites dry, runway under its paint)"); gp = [(tex(R[..., 0], *l["slots"]["gate"]), tex(R[..., 1], *l["slots"]["gate"])) for l in locs if l["kind"] != "farm"]; check(min(max(a_) for a_ in gp) > 118, "gates lie on painted road", f"furthest {(128 - min(max(a_) for a_ in gp)) / 8:.1f} m from the edge")
    M = np.asarray(mp.convert("RGB"))[8::16, 8::16].astype(int); sb = sea[8::16, 8::16] & ndi.binary_erosion(sea[8::16, 8::16], iterations=2); lb_ = ndi.binary_erosion(~sea[8::16, 8::16], iterations=2); check((M[..., 2] > M[..., 0] + 15)[sb].mean() > .98 and (M[..., 2] > M[..., 0] + 15)[lb_].mean() < .06, "map.png shows sea and land in the right places"); shown = [l["id"] for l in locs if l["kind"] in ("prison", "mortar", "base_minor", "base_major") for p_ in [np.asarray(mp.crop((int((l["x"] + half) / size * 4096) - 9, int((l["z"] + half) / size * 4096) - 9, int((l["x"] + half) / size * 4096) + 9, int((l["z"] + half) / size * 4096) + 9)).convert("RGB")).astype(int)] if ((p_[..., 0] - p_[..., 2] > 120).any() or (p_.max(-1) < 110).sum() > 6)]; check(not shown, "military sites are not on the map", shown or "", warn=True)
    head("models reaching further out of their spec footprint than 1.3 m on one side (steps, eaves, masts)"); off_ = []
    for n_ in sorted(set(types) | set(STATIC)):
        g_ = glb(n_)
        if g_ and n_ in FOOT: w, d_ = FOOT[n_][:2]; e_ = max(max(-g_[1][0], g_[2][0]) - w / 2, max(-g_[1][2], g_[2][2]) - d_ / 2); off_ += [f"{n_} +{e_:.1f}"] if e_ > 1.3 else []
    print("  info   " + (", ".join(off_) or "all close"))
    print(f"\n{'FAILED: ' + '; '.join(FAIL) if FAIL else 'ALL CHECKS PASSED'}" + (f"   (warnings: {'; '.join(WARN)})" if WARN else "")); return 1 if FAIL else 0

if __name__ == "__main__": sys.exit(main())
