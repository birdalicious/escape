"""Everything between the settlements: lone farms, power lines, signs, wrecks, hay, walls, piers, boulders and dead wood."""
from common import *
from places import PR, PC, cell
from models import FOOT, BUILDINGS, FENCES, reach
from occupancy import *
from towns import Town, c_farm, c_ruins
from layout import Site
from stamp import tri, stamp_plane
from scipy import ndimage as ndi
import runways

def c_barn(L):
    m = 1 if L.s["var"] % 2 else -1; L.put("barn", -4 * m, -4, 0); L.many("hay_bale", [(7 * m, -9), (8.7 * m, -9), (7 * m, -7.3), (8.6 * m, -7.2)]); L.many("hay_square", [(5.4 * m, 1), (5.4 * m, 1.8)], must=False); L.put("wood_pile", 8.6 * m, 4, 90, must=False); L.scatter(["pallet", "barrel", "wheelbarrow", "tyre_stack"], 3 * m if m > 0 else -11, -3, 11 if m > 0 else -3, 7, 3)
    L.fence("fence_rail", [(-14, -15), (-14, 11)]); L.fence("fence_rail", [(14, 11), (14, -15)]); L.tr = [(-11 * m, 7, "oak")]; L.drive = [((0, 15), (-3 * m, 7))]; L.yard = [(0, 0, 17, 18, 0)]

def plan_rural(P, T, N, occ, sites, fp):
    """Farmsteads, field barns, ruined cottages and the overland power line: whatever needs level ground or a clearing."""
    X, Z = np.meshgrid(axis(PR), axis(PR)); block = np.zeros((PR, PR), bool)
    for s in T: block |= np.hypot(X - s["x"], Z - s["z"]) < s["radius"] * 1.25 + 130
    for s in sites: block |= np.hypot(X - s["x"], Z - s["z"]) < .5 * math.hypot(s["w"], s["d"]) + 190
    block |= runways.zone_dist(X, Z, sites) < 45
    C = Town(dict(name="Countryside", size="hamlet", x=0.0, z=0.0, radius=HALF * 1.42), P, N, occ, block, 990); rows = []
    for e in N.edges:
        if e.get("tag") == "street" or line_len(e["pts"]) < 120: continue
        p = resample_line(e["pts"], 4.0); rows.append((p, tangents(p), e["width"] / 2, e))
    w = np.array([line_len(r[0]) for r in rows]); pick = lambda: [rows[k] for k in C.rng.choice(len(rows), 60, p=w / w.sum())]; woods = fp > .25; n = {}
    for tpl, cnt, sp, wd, dp, sb in ((c_farm, 26, 650, 52, 48, 3), (c_barn, 18, 520, 30, 30, 3), (c_ruins, 14, 700, 28, 20, 4)):
        C.block = block | (woods if tpl is not c_ruins else ~woods); got = 0
        for _ in range(cnt * 4):
            if got >= cnt: break
            s = C.compound(tpl, wd, dp, pick(), (0, 9), setback=sb, tries=70, rise=2.6)
            if s: got += 1; d = np.hypot(X - s["x"], Z - s["z"]) < sp; block |= d; C.block |= d
        n[tpl.__name__] = got
    # high-voltage line from the eastern city across the middle valleys to the western edge
    at = {s["name"]: s for s in T}; way = [(at["Squishinsk"]["x"] - 900, at["Squishinsk"]["z"] - 560), (2500, -120), (900, 260), (-700, 1500), (-2900, 1350), (-4500, 1450), (-6100, 700), (-HALF + 40, 420)]; line = resample_line(np.array(way, float), 232.0); C.pylons = []
    for k, (x, z) in enumerate(line):
        t = tangents(line)[k]; best = None
        for a in np.linspace(-60, 60, 7):
            for b in np.linspace(-90, 90, 7):
                q = x + t[0] * a - t[1] * b, z + t[1] * a + t[0] * b
                if max(abs(q[0]), abs(q[1])) > HALF - 20: continue
                j, i = cell(*q); c = P["st"][j, i] * 8 + abs(b) / 90 + abs(a) / 90 + (60 if P["dwr"][j, i] < 25 or occ.hit(q[0], q[1], 6, 6, 0, 14) or occ.road_gap(q[0], q[1], 6, 6, 0, 16) < 12 else 0)
                if best is None or c < best[0]: best = (c, *q)
        if best and best[0] < 50: C.pylons.append(best[1:])
    pl = np.array(C.pylons); t = tangents(pl)
    for (x, z), d in zip(pl, t): yaw = norm_yaw(yaw_of(*d)); C.items.append(("pylon", float(x), float(z), yaw)); occ.add(x, z, 5, 5, yaw, BUILD); C.pads.append((float(x), float(z), 5, 5, yaw))
    C.powerline = pl; log("countryside:", n, "pylons", len(pl)); return C

def place_piers(H, T, occ, sites, R):
    """Wooden piers (deck 2.35 m above the sea) at settlements by the water, each with a small bank up to deck height and a footpath to the road."""
    R.piers = []; R.paths = []; k = 2; h = H[::k, ::k]; n = h.shape[0]; lab, m = ndi.label(h < 0); sea = lab == np.bincount(lab.ravel())[1:].argmax() + 1; rim = sea & ~ndi.binary_erosion(sea, border_value=1); c = SIZE / n; j, i = np.nonzero(rim); cx, cz = (i + .5) * c - HALF, (j + .5) * c - HALF; hs = ndi.gaussian_filter(h, 2.5)
    for s in sorted(T, key=lambda s: -s["radius"]):
        d = np.hypot(cx - s["x"], cz - s["z"]); best = []
        for q in np.flatnonzero(d < s["radius"] + 340)[::3]:
            x, z = float(cx[q]), float(cz[q]); g = np.array([bil(hs, x + 12, z) - bil(hs, x - 12, z), bil(hs, x, z + 12) - bil(hs, x, z - 12)]); L = np.hypot(*g)
            if L < .15 or max(abs(x), abs(z)) > HALF - 90 or any(math.hypot(x - a["x"], z - a["z"]) < 280 for a in sites): continue
            o = -g / L; at = lambda t: tri(H, x + o[0] * t, z + o[1] * t); far = [at(t) for t in (18, 26, 33)]; back = [at(t) for t in (-10, -16)]
            if max(far) > -.9 or min(far) < -5.6 or min(back) < .5 or max(back) > 4.2: continue
            yaw = norm_yaw(yaw_of(-o[0], -o[1])); px, pz = x + o[0] * 14, z + o[1] * 14
            if occ.hit(px, pz, 9, 46, yaw, 1.0) or occ.road_gap(px, pz, 9, 46, yaw, 12) < 9: continue
            best.append((d[q] / 260 + abs(max(back) - 2.2) * .5 + abs(far[2] + 3) * .15, px, pz, yaw))
        got = 0
        for w, px, pz, yaw in sorted(best):
            if got >= (2 if s["size"] == "city" else 1): break
            if any(math.hypot(px - a, pz - b) < 240 for a, b, _ in R.piers): continue
            ex, ez = to_world(px, pz, yaw, 0, 22.6); stamp_plane(H, ex, ez, 5.0, 5.2, yaw, 2.32, 0.0, 0.0, .3, 7.0); R.piers.append((float(px), float(pz), yaw)); occ.add(px, pz, 4.2, 40, yaw, PROP); occ.add(ex, ez, 6, 6, yaw, KEEP); got += 1
            e, v, dd = R.N.nearest(ex, ez); q = R.N.edges[e]["pts"][v]; p = resample_line(np.array([to_world(px, pz, yaw, 0, 20.4), (ex, ez), q]), 5.0)
            if dd < 330 and not any(occ.hit(a, b, 1.6, 1.6, 0, .2) for a, b in p[2:-1]): R.paths.append(smooth_line(p, 9.0, 4.0))
    log("piers", len(R.piers), "paths", len(R.paths))

def dress(H, C, N, T, occ, sites, towns, R, lakes, cover):
    """Small things placed on the finished ground. Adds to R.items; returns the side of each road that carries the poles."""
    rng = np.random.default_rng(SEED + 1700); side = {}; items = R.items; cnt = {}
    tn = np.array([(s["x"], s["z"], s["radius"]) for s in T])
    def put(n, x, z, yaw, cls=PROP, gap=.3, road=1.2, wet=.6):
        w, d, _ = FOOT[n]
        if max(abs(x), abs(z)) > HALF - 8 or occ.hit(x, z, w, d, yaw, gap) or occ.road_gap(x, z, w, d, yaw, road + 1) < road or tri(H, x, z) < wet: return False
        items.append((n, float(x), float(z), norm_yaw(yaw))); occ.add(x, z, w, d, yaw, cls); cnt[n] = cnt.get(n, 0) + 1; return True
    slope = lambda x, z: math.hypot(tri(H, x + 3, z) - tri(H, x - 3, z), tri(H, x, z + 3) - tri(H, x, z - 3)) / 6
    # power poles every 45 m, always on the same side of a road
    for k, e in enumerate(N.edges):
        if e.get("tag") == "street" or e["type"] == "track" or line_len(e["pts"]) < 100: continue
        p = resample_line(e["pts"], 5.0); t = tangents(p); sd = 1 if hash01(int(p[0][0]), int(p[-1][1]), 9) < .5 else -1; side[k] = sd; o = e["width"] / 2 + 3.1
        for v in range(4, len(p) - 3, 9):
            for q in (0, 1, -1, 2, -2):
                a = min(max(v + q, 0), len(p) - 1)
                if put("power_pole", p[a][0] - t[a][1] * sd * o, p[a][1] + t[a][0] * sd * o, yaw_of(*t[a]), gap=.25, road=2.4): break
    # signs where a road enters a settlement and at junctions
    for e in N.edges:
        if e.get("tag") == "street" or e["type"] == "track": continue
        p = resample_line(e["pts"], 5.0); t = tangents(p); ins = np.zeros(len(p), bool)
        for x, z, r in tn: ins |= np.hypot(p[:, 0] - x, p[:, 1] - z) < r * 1.02
        for v in np.flatnonzero(np.diff(ins.astype(int)) != 0):
            d = 1 if ins[v + 1] else -1; h = t[v] * d; o = e["width"] / 2 + 1.5; put("road_sign", p[v][0] - h[1] * o, p[v][1] + h[0] * o, yaw_of(-h[0], -h[1]), road=.9)
        for v, d in ((5, 1), (len(p) - 6, -1)):
            if len(p) > 24 and rng.random() < .30: h = -t[v] * d; o = e["width"] / 2 + 1.5; put("road_sign", p[v][0] - h[1] * o, p[v][1] + h[0] * o, yaw_of(-h[0], -h[1]), road=.9)
    # wrecks and dumped junk on the verges
    main = [e for e in N.edges if e.get("tag") != "street"]; w = np.array([line_len(e["pts"]) for e in main])
    for q in range(230):
        e = main[rng.choice(len(main), p=w / w.sum())]; p = e["pts"]; v = rng.integers(1, len(p) - 1); t = tangents(p)[v]; s = rng.choice([-1, 1]); o = e["width"] / 2 + rng.uniform(1.9, 4.5); x, z = p[v][0] - t[1] * s * o, p[v][1] + t[0] * s * o; n = rng.choice(["wreck_car", "wreck_truck", "tyre_stack", "concrete_pipe", "cinder_stack", "log", "barrel", "pallet_stack"], p=[.25, .07, .16, .14, .08, .15, .09, .06]); f = FOOT[n]; put(n, x, z, yaw_of(*t) + rng.normal(0, 25), road=.6 if n != "wreck_truck" else 1.0) if slope(x, z) < .3 else None
    # hay on mown meadows and stubble
    F = cover["F"]; ids = cover["ids"]; B = cover["B"]; leaf = cover["leaf"]; GR = B.shape[0]
    for k in np.flatnonzero(cover["acc"]):
        crop = (int(ids[k]) * 7 + 3) % 6
        if crop not in (3, 5) or rng.random() > .30 or cnt.get("hay_bale", 0) > 760: continue
        u0, u1, v0, v1, j, i = F.leaves[k]; yaw = F.yaw[int(j), int(i)]; r = math.radians(yaw); du, dv = rng.uniform(26, 38), rng.uniform(19, 27)
        for u in np.arange(u0 + 14, u1 - 12, du):
            for v in np.arange(v0 + 11, v1 - 10, dv):
                a, b = u + rng.normal(0, 4), v + rng.normal(0, 1.5); x = F.px[int(j), int(i)] + a * math.cos(r) - b * math.sin(r); z = F.pz[int(j), int(i)] - a * math.sin(r) - b * math.cos(r)
                if max(abs(x), abs(z)) < HALF - 20 and rng.random() < .7 and leaf[(g := (int((z + HALF) / SIZE * GR), int((x + HALF) / SIZE * GR)))] == k and B[g] > .8: put("hay_bale", x, z, yaw + rng.normal(0, 12), gap=1.5, road=5)
    # dry stone walls and rail fences on pastures around the settlements: cover in open country
    sp = F.splits; order = rng.permutation(len(sp)); made = 0
    for q in order:
        if made > 850: break
        j, i, u0, v0, u1, v1 = sp[q]; r = math.radians(F.yaw[j, i]); W = lambda u, v: (F.px[j, i] + u * math.cos(r) - v * math.sin(r), F.pz[j, i] - u * math.sin(r) - v * math.cos(r)); L = math.hypot(u1 - u0, v1 - v0); mx, mz = W((u0 + u1) / 2, (v0 + v1) / 2)
        if max(abs(mx), abs(mz)) > HALF - 60 or L < 40 or (np.hypot(tn[:, 0] - mx, tn[:, 1] - mz) - tn[:, 2]).min() > 520 or rng.random() > .45: continue
        typ = "wall_stone" if rng.random() < .62 else "fence_rail"; a0 = rng.uniform(0, .4) * L; a1 = min(L, a0 + rng.uniform(24, 90)); du, dv = (u1 - u0) / L, (v1 - v0) / L; a = F.yaw[j, i] + math.degrees(math.atan2(dv, du))
        for s in np.arange(a0 + 2, a1 - 2, 4.0):
            x, z = W(u0 + du * s, v0 + dv * s); g = (int((z + HALF) / SIZE * GR), int((x + HALF) / SIZE * GR))
            if occ.hit(x, z, 4, .5, a, .5, SOLID & ~(1 << FENCE)) or rng.random() < .10 or cover["R"][g] > .3 or B[g] > .6 or cover["rq"][g] < 9 or slope(x, z) > .32: continue
            made += put(typ, x, z, a, cls=FENCE, gap=-.2, road=2.0)
    # rowing boats beside the piers
    for px, pz, yaw in R.piers:
        for b in range(4):
            u, v = rng.uniform(5, 26) * rng.choice([-1, 1]), rng.uniform(19, 25); x, z = to_world(px, pz, yaw, u, v); put("boat_row", x, z, yaw + rng.normal(0, 30), wet=.35)
    # boulders: steep woods, ridges, stream sides; clusters round one big stone
    k = 0; Rm = cover["R"]; sl = cover["slope"]; rq = cover["rq"]; st = cover["st"]; nz = noise_map(GR, 700, 3, .5, 950); cand = (sl * 1.1 + .55 * nz + .35 * (rq < 24) * (sl > .12) + .2 * (Rm > .4)) * (st > 14) * (B < .05) * (cover["dwat"] > 6) * (cover["DP"] > 6) * (sl < 1.25); p = np.clip(cand - .42, 0, 1).ravel() ** 1.6; p /= p.sum(); pick = rng.choice(p.size, 1500, replace=False, p=p)
    for q in pick:
        j, i = divmod(int(q), GR); x, z = (i + rng.random()) * SIZE / GR - HALF, (j + rng.random()) * SIZE / GR - HALF; s = sl[j, i]; r = rng.random()
        if s > .85 and r < .22: put("rock_cliff", x, z, yaw_of(-(tri(H, x + 6, z) - tri(H, x - 6, z)), -(tri(H, x, z + 6) - tri(H, x, z - 6))) + rng.normal(0, 14), gap=.2, road=2.5); continue
        if r < .62: put("rock_large", x, z, rng.uniform(-180, 180), gap=.2, road=2.0)
        for _ in range(rng.integers(1, 4)): a, d = rng.uniform(0, 2 * math.pi), rng.uniform(2.8, 8); put("rock_medium", x + math.cos(a) * d, z + math.sin(a) * d, rng.uniform(-180, 180), gap=.1, road=1.6)
    # dead wood
    f = np.flatnonzero((Rm > .8).ravel())
    for q in rng.choice(f, 1050, replace=False):
        j, i = divmod(int(q), GR); x, z = (i + rng.random()) * SIZE / GR - HALF, (j + rng.random()) * SIZE / GR - HALF; put("log" if rng.random() < .58 else "stump", x, z, rng.uniform(-180, 180), gap=.4, road=1.6) if slope(x, z) < .45 else None
    # abandoned camp fires
    for q in rng.choice(f, 900, replace=False):
        j, i = divmod(int(q), GR); x, z = (i + .5) * SIZE / GR - HALF, (j + .5) * SIZE / GR - HALF
        if cnt.get("campfire", 0) < 44 and slope(x, z) < .24 and put("campfire", x, z, 0, gap=2, road=6): [put("log_seat", x + 2.1 * math.cos(a), z + 2.1 * math.sin(a), 90 - math.degrees(a)) for a in rng.uniform(0, 6.28, 2)]
    log("countryside objects:", {str(k): v for k, v in cnt.items()}, "piers", len(R.piers)); return side
