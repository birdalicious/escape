"""Vegetation: forest stands, hedgerows, tree rows, orchards, bushes; and the natural clutter that goes into objects.json."""
from common import *
from cover import GR, GC, RES, HC, sd_boxes, _warp
from occupancy import _hit, _roadgap, BUILD, FENCE, PROP, PARK, SITE, POINT, KEEP
from stamp import tri
from models import BUILDINGS, FENCES, VEHICLE, reach
import runways

SPECIES = ["tree_spruce_a", "tree_spruce_b", "tree_pine", "tree_oak", "tree_beech", "tree_birch", "tree_poplar", "tree_apple", "tree_dead", "bush_a", "bush_b", "bush_c", "reeds"]
SP = {n: k for k, n in enumerate(SPECIES)}; SA, SB, PI, OA, BE, BI, PO, AP, DE, BA, BB, BC, RE = range(13)
CELL = 128.0; NCELL = int(SIZE / CELL); MAXN = 1400000

@njit(cache=True)
def _free(x, z, H, dp, dd, st, B, head, nxt, gap_road):
    """Rules every plant obeys: 4 m from roads, 6 m from buildings, outside sites, dry."""
    if abs(x) > HALF - 3 or abs(z) > HALF - 3: return False
    if bil(dp, x, z) < gap_road or bil(dd, x, z) < gap_road or bil(st, x, z) < 1.5: return False
    if tri(H, x, z) < .55: return False
    if _hit(B, head, nxt, x, z, .05, .05, 0., 6.3, (1 << BUILD)) >= 0: return False
    return _hit(B, head, nxt, x, z, .05, .05, 0., 1.1, (1 << FENCE) | (1 << PROP) | (1 << PARK) | (1 << POINT)) < 0

@njit(cache=True)
def scatter(H, R, Bf, rq, slope, dwat, noise1, noise2, noise3, lakeh, dp, dd, st, B, head, nxt, seed, step, out, per):
    """Jittered grid over the whole map. Rows of out: x, z, species."""
    n = int(SIZE / step); k = 0
    for j in range(n):
        for i in range(n):
            x = (i + .08 + .84 * hash01(i, j, seed)) * step - HALF; z = (j + .08 + .84 * hash01(i, j, seed + 1)) * step - HALF; r = bil(R, x, z); r1 = hash01(i, j, seed + 2); r2 = hash01(i, j, seed + 3); y = bil(H, x, z)
            if y < .5: continue
            a = bil(noise1, x, z); b = bil(noise2, x, z); c = bil(noise3, x, z); sl = bil(slope, x, z); sp = -1; rv = bil(rq, x, z); cone = (y - 235) / 130 + a * 1.15; dry = b + sl * .5 - (.35 if rv < 60 else 0)
            if r > .10:
                dens = (1.0 + .55 * c) * min(1., (r - .06) * 1.5)
                if cone > .55: dens *= 1.12
                p = step * step / per * dens
                if r1 < p:                                                    # a tree of the stand
                    if r < .55 and r2 < .34: sp = BI if r2 < .24 else (BC if r2 < .30 else OA)
                    elif cone > .55: sp = SA if r2 < .60 else SB if r2 < .88 else PI if r2 < .94 else BI if r2 < .985 else DE
                    elif cone > .30: sp = SA if r2 < .30 else BE if r2 < .62 else SB if r2 < .80 else OA if r2 < .90 else BI
                    elif dry > .42: sp = PI if r2 < .70 else BI if r2 < .86 else SB if r2 < .93 else OA
                    elif a + c * .4 < -.32: sp = BI if r2 < .62 else OA if r2 < .82 else BE if r2 < .97 else DE
                    else: sp = BE if r2 < .46 else OA if r2 < .76 else BI if r2 < .92 else SB if r2 < .985 else DE
                elif r1 < p + step * step / 780.: sp = BA if r2 < .5 else BB if r2 < .75 else BC            # undergrowth
                if sp < 0 and r < .75 and r1 > .90 and hash01(i, j, seed + 4) < .55: sp = BA if r2 < .42 else BC if r2 < .72 else BB  # fringe
            elif bil(Bf, x, z) < .12:
                q = noise3[min(GR - 1, int((z + HALF) / GC)), min(GR - 1, int((x + HALF) / GC))]
                if 5.0 < rv < 13.0 and y > 1.5 and a + .5 * c > -.05 and r1 < .20: sp = BI if r2 < .30 else BC if r2 < .58 else OA if r2 < .74 else BA if r2 < .92 else PO      # stream banks
                elif sl < .9 and r1 < step * step / 2600. * max(0., .35 + 1.7 * (b * .6 + q * .8)): sp = BA if r2 < .34 else BC if r2 < .52 else BB if r2 < .66 else OA if r2 < .80 else BI if r2 < .93 else SB if y > 200 else DE
                elif sl > .5 and r1 < step * step / 800. * max(0., q + .3): sp = BA if r2 < .5 else BC if r2 < .8 else BI
            if sp < 0: continue
            if sl > 1.15 or (rv < 4.2) or y - bil(lakeh, x, z) < .6: continue
            if not _free(x, z, H, dp, dd, st, B, head, nxt, 4.35 if sp < BA else 4.1): continue
            out[k, 0] = x; out[k, 1] = z; out[k, 2] = sp; k += 1
    return k

def rows_along(p, step, jitter, rng, offs=(0.0,)):
    """Points along a polyline with jitter, at the given sideways offsets."""
    L = line_len(p)
    if L < step: return np.zeros((0, 2))
    n = int(L / step); s = (np.arange(n) + .5) * step; d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; q = np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], 1); t = tangents(np.vstack([q, q[-1:] + (p[-1] - p[-2]) * .01])) [:n] if n > 1 else np.array([p[-1] - p[0]]) / L
    return np.concatenate([q + np.stack([-t[:, 1], t[:, 0]], 1) * o + rng.normal(0, jitter, (n, 2)) for o in offs])

def hedges(C, rng):
    """Growth on the field boundaries: hedges, tree lines or nothing, from the splits of the field pattern."""
    F = C["F"]; out = []; B = C["B"]; near = np.maximum.reduce([np.roll(B, s, a) for s in (-2, -1, 1, 2) for a in (0, 1)] + [B]); cl = C["cleared"][C["leaf"]]
    for j, i, u0, v0, u1, v1 in F.splits:
        r = rng.random(); L = math.hypot(u1 - u0, v1 - v0); kind = 0 if r < .085 else 1 if r < .175 else 2 if r < .235 else 3 if r < .30 else -1
        if kind < 0: continue
        st = (2.6, 10.0, 3.8, 8.0)[kind]; n = int(L / st)
        if n < 4: continue
        t = (np.arange(n) + .5) / n; r = math.radians(F.yaw[j, i]); u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t; x = F.px[j, i] + u * math.cos(r) - v * math.sin(r); z = F.pz[j, i] - u * math.sin(r) - v * math.cos(r); ok = (np.abs(x) < HALF - 20) & (np.abs(z) < HALF - 20); x, z = x[ok], z[ok]
        if len(x) < 4: continue
        w = np.array([_warp(a, b, SEED) for a, b in zip(x[::6], z[::6])]); k = np.arange(len(x)); x = x - np.interp(k, k[::6], w[:, 0]) + rng.normal(0, .5, len(x)); z = z - np.interp(k, k[::6], w[:, 1]) + rng.normal(0, .5, len(z)); a, b = ((z + HALF) / GC).astype(int), ((x + HALF) / GC).astype(int); ok = (near[a, b] > .3) & (B[a, b] < .5) & (C["lsd"][a, b] < 7.5)
        gap = .5 + .5 * np.sin(k * st / 27 + rng.uniform(0, 6)) + rng.random(len(k)) * .6; ok &= gap > (.22 if kind != 1 else .1); x, z = x[ok], z[ok]; q = rng.random(len(x)); m = len(x)
        if kind == 0: s = np.where(q < .60, BA, np.where(q < .80, BC, np.where(q < .93, BB, np.where(q < .97, OA, BI))))                  # hedge with the odd tree
        elif kind == 1: s = np.full(m, rng.choice([PO, OA, BI], p=[.45, .3, .25])); s = np.where(q < .10, BA, s)                          # one species in a row
        elif kind == 2: s = np.where(q < .34, BC, np.where(q < .62, BA, np.where(q < .80, BI, np.where(q < .92, OA, AP))))                # overgrown
        else: s = np.where(q < .5, BI, np.where(q < .8, BC, OA))
        out.append(np.stack([x, z, s], 1))
    return np.concatenate(out)

def road_rows(N, C, rng, pole_side):
    """Avenues and bushy verges along the roads outside the settlements."""
    out = []; tn = C["tn"]
    for k, e in enumerate(N.edges):
        if e.get("tag") == "street" or line_len(e["pts"]) < 160: continue
        p = e["pts"]; L = line_len(p); s = 0.0; d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; hw = e["width"] / 2
        while s < L - 60:
            ln = rng.uniform(130, 420); q = rng.random(); a, b = np.searchsorted(d, [s, min(L, s + ln)]); seg = p[max(0, a - 1):b + 1]; s += ln * rng.uniform(.9, 1.5)
            if len(seg) < 4: continue
            sp = rng.choice([PO, BI, OA, AP], p=[.36, .27, .25, .12]); side = pole_side.get(k, 1)
            if e["type"] == "main": 
                if q < .42: pts = rows_along(seg, rng.choice([9., 11., 13.]), .25, rng, (-side * (hw + 6.2),) if q < .27 else (-side * (hw + 6.2), side * (hw + 7.4)))
                elif q < .62: pts = rows_along(seg, 3.6, .9, rng, (-side * (hw + 7.0),)); sp = -1
                else: continue
            elif e["type"] == "side":
                if q < .34: pts = rows_along(seg, rng.choice([9., 11.]), .35, rng, (-side * (hw + 5.6),))
                elif q < .60: pts = rows_along(seg, 3.2, .8, rng, (-side * (hw + 6.0),)); sp = -1
                else: continue
            else:
                if q < .20: pts = rows_along(seg, 10., .8, rng, (rng.choice([-1, 1]) * (hw + 5.0),))
                elif q < .52: pts = rows_along(seg, 3.0, .7, rng, (rng.choice([-1, 1]) * (hw + 5.0),)); sp = -1
                else: continue
            r = rng.random(len(pts)); sps = np.full(len(pts), sp) if sp >= 0 else np.where(r < .45, BA, np.where(r < .72, BC, np.where(r < .86, BB, np.where(r < .95, BI, OA)))); keep = rng.random(len(pts)) > (.06 if sp >= 0 else .22); out.append(np.column_stack([pts, sps])[keep])
    return np.concatenate(out)

def lake_plants(lakes, C, rng):
    from landform import lake_rho
    out = []
    for l in lakes:
        for a in np.arange(0, 2 * math.pi, 1.5 / l["R"]):
            if fbm(math.cos(a) * 3, math.sin(a) * 3, 2, .5, l["seed"]) < -.05: continue
            r = lake_rho(math.cos(a) * l["R"], math.sin(a) * l["R"], l["R"], l["seed"]); q = r + rng.normal(-1.5, 2.2); out.append((l["x"] + math.cos(a) * q, l["z"] + math.sin(a) * q, RE))
    return np.array(out, float).reshape(-1, 3)

@njit(cache=True)
def keep_free(T, H, dp, dd, st, B, head, nxt, gap):
    ok = np.zeros(T.shape[0], np.bool_)
    for k in range(T.shape[0]): ok[k] = _free(T[k, 0], T[k, 1], H, dp, dd, st, B, head, nxt, gap)
    return ok

@njit(cache=True)
def thin(T, dmin):
    """Drop plants standing closer than dmin to an earlier one (dmin by class: tree-tree; half for bushes)."""
    cs = 4.0; n = int(SIZE / cs); head = np.full((n, n), -1, np.int32); nxt = np.full(T.shape[0], -1, np.int32); ok = np.ones(T.shape[0], np.bool_)
    for k in range(T.shape[0]):
        x, z = T[k, 0], T[k, 1]; j = min(n - 1, max(0, int((z + HALF) / cs))); i = min(n - 1, max(0, int((x + HALF) / cs))); b0 = T[k, 2] >= BA
        for b in range(max(0, j - 1), min(n, j + 2)):
            for a in range(max(0, i - 1), min(n, i + 2)):
                q = head[b, a]
                while q >= 0:
                    d = dmin * (.45 if b0 or T[q, 2] >= BA else 1.0)
                    if math.hypot(T[q, 0] - x, T[q, 1] - z) < d: ok[k] = False; break
                    q = nxt[q]
                if not ok[k]: break
            if not ok[k]: break
        if ok[k]: nxt[k] = head[j, i]; head[j, i] = k
    return ok

def grow(H, C, layers, N, occ, sites, towns, lakes, pole_side, per=92.0):
    """All plants as rows x, z, species."""
    rng = np.random.default_rng(SEED + 1300); dp, dd, _ = layers; st = np.full((RES, RES), 200., np.float32); pads = list(sites) + [c for t in towns for c in t.sites]; sd_boxes(st, np.array([(s["x"], s["z"], s["w"], s["d"], s["yaw"]) for s in pads], float), 20.)
    for s in pads:                                                                                          # what stands inside the pads keeps plants away as well
        L = s["layout"]
        for n, u, v, a, dy in L.items:
            cu, cv, w, d = reach(n); q = L.world(u, v); x, z = to_world(*q, L.wyaw(a), cu, cv); occ.add(x, z, w, d, L.wyaw(a), BUILD if n in BUILDINGS else FENCE if n in FENCES else PROP)
        for u, v, dy, a, c in L.slots["park"]: occ.add(*L.world(u, v), *VEHICLE[c], L.wyaw(a), PARK)
    n1, n2, n3 = noise_map(GR, 900, 3, .5, 901), noise_map(GR, 620, 3, .5, 902), noise_map(GR, 130, 3, .55, 903); lakeh = np.full((GR, GR), -1e3, np.float32)
    from cover import _win
    for l in lakes: X_, Z_, sl = _win(l["x"], l["z"], l["r"]); lakeh[sl] = np.where(np.hypot(X_ - l["x"], Z_ - l["z"]) < l["r"], l["y"], lakeh[sl])
    a = (H, dp, dd, st, occ.B, occ.head, occ.nxt); rq = C["rq"].astype(np.float32)
    lines = np.concatenate([hedges(C, rng), road_rows(N, C, rng, pole_side)]); lines = lines[keep_free(lines, *a, 4.2)]
    yard = [(x, z, SP["tree_" + s if not s.startswith("bush") else s]) for t in towns for x, z, s in t.trees]; own = []
    for t in towns:
        for c in t.sites:
            for u, v, s in getattr(c["layout"], "tr", []): own.append((*c["layout"].world(u, v), SP["tree_" + s if not s.startswith("bush") else s]))
    # trees inside compounds and yards ignore the site mask but not buildings and roads
    inner = np.array(yard + own, float); free = np.full_like(st, 200.); inner = inner[keep_free(inner, H, dp, dd, free, *a[4:], 4.1)]
    buf = np.empty((MAXN, 3), np.float64); k = scatter(H, C["R"].astype(np.float32), C["B"].astype(np.float32), rq, C["slope"].astype(np.float32), C["dwat"], n1, n2, n3, lakeh, dp, dd, st, *a[4:], SEED + 77, 6.4, buf, per)
    reeds = lake_plants(lakes, C, rng); reeds = reeds[keep_free(reeds, H, dp, dd, st, *a[4:], 4.1)] if len(reeds) else reeds; T = np.concatenate([inner, lines, buf[:k], reeds]); T = T[thin(T, 2.6)]
    # clear approaches: nothing grows along the runways and up to 200 m past their ends, only low plants after that
    d = lambda p: runways.zone_dist(T[:, 0], T[:, 1], sites, p) < 1; cut = d((0, 1)) | d((2,)) & np.isin(T[:, 2], [SA, SB, PI, OA, BE, BI, PO, DE]); T = T[~cut]; log("plants cleared from the approaches:", int(cut.sum())); log("plants:", len(T), "forest and scatter", k, "lines", len(lines), "yards", len(inner), "reeds", len(reeds)); return T

@njit(cache=True)
def _limit_species(cell, sp, ncell, counts, group):
    """Five species per cell: plants of rarer species become the most common allowed one of their own group."""
    for c in range(ncell):
        row = counts[c]
        order = np.argsort(-row, kind="mergesort"); allowed = np.zeros(row.shape[0], np.bool_); n = 0
        for s in order:
            if row[s] > 0 and n < 5: allowed[s] = True; n += 1
        row[~allowed] = 0; counts[c] = row
    moved = 0
    for k in range(len(sp)):
        row = counts[cell[k]]; s = sp[k]
        if row[s] > 0: continue
        best = -1
        for q in range(row.shape[0]):
            if row[q] > 0 and group[q] == group[s] and (best < 0 or row[q] > row[best]): best = q
        sp[k] = best; moved += 1
    return moved

def write_trees(T, H, folder):
    """trees_index.bin and trees.bin; plants in random order inside each cell and species."""
    rng = np.random.default_rng(SEED + 1400); T = T[rng.permutation(len(T))]; ci = np.clip(((T[:, 0] + HALF) / CELL).astype(int), 0, NCELL - 1); cj = np.clip(((T[:, 1] + HALF) / CELL).astype(int), 0, NCELL - 1); cell = cj * NCELL + ci; sp = T[:, 2].astype(np.int64)
    group = np.array([0, 0, 0, 1, 1, 1, 1, 2, 1, 3, 3, 3, 4]); counts = np.zeros((NCELL * NCELL, len(SPECIES)), np.int64); np.add.at(counts, (cell, sp), 1); m = _limit_species(cell, sp, NCELL * NCELL, counts, group)
    # orphans whose whole group lost out: take any tree (or vanish when only bushes are left)
    bad = sp < 0; T, cell, sp, ci, cj = T[~bad], cell[~bad], sp[~bad], ci[~bad], cj[~bad]; o = np.lexsort((np.arange(len(sp)), sp, cell)); T, cell, sp, ci, cj = T[o], cell[o], sp[o], ci[o], cj[o]; n = len(sp)
    key = cell * 100 + sp; first = np.r_[0, np.flatnonzero(np.diff(key)) + 1]; cnt = np.diff(np.r_[first, n]); idx = np.stack([ci[first], cj[first], sp[first], first, cnt], 1).astype("<i4")
    yaw = rng.integers(0, 32, n) * (2 * math.pi / 32); big = np.clip(rng.normal(5.2, 2.6, n), 0, 11).round(); s = .75 + big * .05; c_, s_ = np.cos(yaw) * s, np.sin(yaw) * s; b = np.zeros((n, 12), "<f4"); b[:, 0] = c_; b[:, 2] = s_; b[:, 5] = s; b[:, 8] = -s_; b[:, 10] = c_
    b[:, 3] = T[:, 0] - (-HALF + (ci + .5) * CELL); b[:, 11] = T[:, 1] - (-HALF + (cj + .5) * CELL); b[:, 7] = heights(H, T[:, 0], T[:, 1]); idx.tofile(folder + "/trees_index.bin"); b.tofile(folder + "/trees.bin")
    log("trees written:", n, "in", len(np.unique(cell)), "cells; merged", m, "dropped", int(bad.sum()), {SPECIES[k]: int((sp == k).sum()) for k in range(len(SPECIES))}); return n, {SPECIES[k]: int((sp == k).sum()) for k in range(len(SPECIES))}

@njit(cache=True, parallel=True)
def heights(H, x, z):
    out = np.empty(len(x))
    for k in prange(len(x)): out[k] = tri(H, x[k], z[k])
    return out
