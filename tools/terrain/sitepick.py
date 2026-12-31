"""Where the military sites go: one scoring rule per kind on the 15 m planning grid, then a fine fit of position and yaw."""
from common import *
from scipy import ndimage as ndi
from places import PR, PC, cell, pos, boxm
import runways as RW

# kind: (count, width, depth, max pad grade)
KINDS = dict(roadblock=(12, 50, 58, .045), airfield=(1, 1700, 430, .008), airstrip=(1, 640, 116, .012), prison=(4, 104, 100, .022), base_major=(1, 354, 304, .014), base_minor=(5, 146, 126, .022), radar=(1, 80, 74, .03), comms=(6, 52, 48, .04),
             depot_ammo=(8, 88, 80, .03), depot_vehicle=(7, 104, 88, .025), mortar=(12, 48, 44, .05), camp=(10, 40, 38, .06), ruin=(4, 52, 50, .055), harbour=(1, 150, 84, .0), extraction=(8, 124, 124, .03))
NAMES = dict(
    airfield=["Wobblodrome International"], airstrip=["Plip Plop Airstrip"], base_major=["Fort Pudding"],
    prison=["Grumblov Prison", "Jellyuga Colony", "Stodgorka Prison", "Plodnik Penitentiary"],
    base_minor=["Camp Dumpling", "Camp Borschtik", "Garrison Blini", "Outpost Kasha", "Camp Pelmeni"], radar=["Big Ear Radar"],
    comms=["Mount Wibblitsa Relay", "Jigglehorn Relay", "Gora Squelch Relay", "Blobtop Relay", "Lumpnaya Relay", "Mount Flubber Relay"],
    depot_ammo=["Bangovo Depot", "Kaboomka Depot", "Fizzlinsk Depot", "Popolovo Depot", "Boomerovka Depot", "Crackling Depot", "Poofino Depot", "Thudnik Depot"],
    depot_vehicle=["Clankograd Motor Pool", "Rattlinka Motor Pool", "Oilskoye Motor Pool", "Gasketovo Motor Pool", "Spanner Yard", "Treadnik Yard", "Sprocketovka Yard"],
    mortar=["Battery Thoonk", "Battery Plonk", "Battery Bloop", "Battery Splot", "Battery Whumpf", "Battery Dollop", "Battery Kerplunk", "Battery Sploosh", "Battery Wallop", "Battery Gloop", "Battery Flump", "Battery Squish"],
    camp=["Soggy Sock Camp", "Mosquito Camp", "Burnt Porridge Camp", "Lost Boot Camp", "Damp Blanket Camp", "Two Spoons Camp", "Grumpy Badger Camp", "Leaky Tent Camp", "Cold Soup Camp", "Snoring Bear Camp"],
    ruin=["Castle Crumblestein", "Old Wobbleburg", "Castle Droop", "Slumpov Ruins"], harbour=["Port Splosh"],
    roadblock=["Checkpoint " + n for n in ("Stopski", "Nyetovka", "Haltik", "Papersko", "Whogoes", "Turnback", "Barrierno", "Slowdownsk", "Frisknik", "Bumpovo", "Queueville", "Dawdle")],
    extraction=["LZ " + n for n in ("Jelly", "Custard", "Marmalade", "Pancake", "Pickle", "Turnip", "Waffle", "Noodle")])


def forest_potential(P, T, roads_d=None):
    """> 0 wants to be forest. Steep and high ground, noise patches; valley floors and town surroundings stay open."""
    n = lambda wl, o, s, g=.5: noise_map(PR, wl, o, g, 400 + s)
    fp = .62 * n(1700, 4, 0) + .36 * n(520, 4, 1, .55) + .95 * np.clip((boxm(P["st"], 60) - .155) / .16, -1.1, 1.0) + .30 * np.tanh(P["t9"] / 45) + .28 * np.clip(P["h"] / 260 - .4, -.4, 1) - .10
    fp -= .55 * np.exp(-(P["river"] / 170) ** 2); fp -= .35 * np.exp(-P["dsea"] / 120)
    X, Z = np.meshgrid(axis(PR), axis(PR))
    for s in T:
        d = np.hypot(X - s["x"], Z - s["z"]); r = s["radius"]; fp -= 2.2 * np.clip(1 - (d - r * 1.05) / (r * .9 + 110), 0, 1)
    return fp.astype(np.float32)

def plane_fit(h, w):
    """Std of the residual to a local plane in a w-metre window, and the plane's slope."""
    k = max(3, int(round(w / PC)) | 1); u = lambda a: ndi.uniform_filter(a.astype(np.float64), k, mode="nearest"); a = np.arange(PR) * PC; X, Z = np.meshgrid(a, a)
    m, mx, mz = u(h), u(X), u(Z); vx = u(X * X) - mx * mx; cx = (u(X * h) - mx * m) / vx; cz = (u(Z * h) - mz * m) / np.maximum(u(Z * Z) - mz * mz, 1e-6)
    v = u(h * h) - m * m - cx * cx * vx - cz * cz * vx
    return np.sqrt(np.maximum(v, 0)).astype(np.float32), np.hypot(cx, cz).astype(np.float32)

@njit(cache=True)
def rect_fit(h, dw, dr, x, z, yaw, w, d, gmax, step):
    """Fit a gentle plane in an oriented rectangle: (y0, gu, gv, max cut/fill, mean cut/fill, min water distance, min road distance)."""
    r = yaw * math.pi / 180; rx, rz, fx, fz = math.cos(r), -math.sin(r), -math.sin(r), -math.cos(r); n = 0; s = 0.0; su = 0.0; sv = 0.0; uu = 0.0; vv = 0.0; mind = 1e9; minr = 1e9
    nu = max(2, int(w / step)); nv = max(2, int(d / step))
    for a in range(nu + 1):
        u = (a / nu - .5) * w
        for b in range(nv + 1):
            v = (b / nv - .5) * d; y = bil(h, x + u * rx + v * fx, z + u * rz + v * fz); n += 1; s += y; su += u * y; sv += v * y; uu += u * u; vv += v * v
            mind = min(mind, bil(dw, x + u * rx + v * fx, z + u * rz + v * fz)); minr = min(minr, bil(dr, x + u * rx + v * fx, z + u * rz + v * fz))
    y0 = s / n; gu = su / uu; gv = sv / vv; g = math.hypot(gu, gv)
    if g > gmax: gu *= gmax / g; gv *= gmax / g
    mx = 0.0; me = 0.0
    for a in range(nu + 1):
        u = (a / nu - .5) * w
        for b in range(nv + 1):
            v = (b / nv - .5) * d; e = abs(bil(h, x + u * rx + v * fx, z + u * rz + v * fz) - (y0 + gu * u + gv * v)); mx = max(mx, e); me += e / n
    return y0, gu, gv, mx, me, mind, minr


class Picker:
    def __init__(self, P, T, N, fp):
        self.P, self.T, self.N, self.fp = P, T, N, fp; self.sites = []; self.X, self.Z = np.meshgrid(axis(PR), axis(PR))
        self.dt = np.full((PR, PR), 1e9, np.float32)
        for s in T: self.dt = np.minimum(self.dt, np.hypot(self.X - s["x"], self.Z - s["z"]) - s["radius"])
        self._pf = {}; self._gap = {}; self._zd = (0, *[np.full((PR, PR), 1e9, np.float32)] * 2); self.edge = np.minimum(np.minimum(self.X + HALF, HALF - self.X), np.minimum(self.Z + HALF, HALF - self.Z)); self.roads(); self.lakes = P["dw"]

    def roads(self):
        m = {t: np.ones((PR, PR), bool) for t in ("main", "side", "track")}
        for e in self.N.edges if self.N else []:
            for x, z in resample_line(e["pts"], 7.0): m[e["type"]][cell(x, z)] = False
        d = {t: ndi.distance_transform_edt(a).astype(np.float32) * PC if not a.all() else np.full((PR, PR), 1e5, np.float32) for t, a in m.items()}
        self.dmain = d["main"]; self.dpaved = np.minimum(d["main"], d["side"]); self.droad = np.minimum(self.dpaved, d["track"])

    def gap(self, kinds=None):
        """Distance to the nearest chosen site (rim to centre)."""
        k, d = self._gap.get(kinds, (0, None))
        if d is None: d = np.full((PR, PR), 1e9, np.float32)
        for s in self.sites[k:]:
            if kinds is None or s["kind"] in kinds: d = np.minimum(d, np.hypot(self.X - s["x"], self.Z - s["z"]).astype(np.float32) - (0 if kinds else .5 * math.hypot(s["w"], s["d"])))
        self._gap[kinds] = (len(self.sites), d); return d

    def zd(self):
        """Distance to the nearest strip that must stay clear for aircraft."""
        a = [s for s in self.sites if RW.has_runway(s)]
        if self._zd[0] != len(a): self._zd = (len(a), RW.zone_dist(self.X, self.Z, a), RW.flight_dist(self.X, self.Z, a))
        return self._zd[1]

    def under(self):
        """Distance to the nearest flight path; no woods grow below those, so nothing can hide there."""
        self.zd(); return self._zd[2]

    def fit(self, kind, x, z, face=None, wander=70, yaws=None, face_w=.9, road_clear=None):
        """Best position/yaw near (x, z); face = (x, z) the gate should look at."""
        _, w, d, g = KINDS[kind]; best = None; h = self.P["h"]; dw = self.P["dwr"]; stp = max(12.0, min(w, d) / 9)
        cl = road_clear if road_clear is not None else 14.0; zd = self.zd(); half = .5 * math.hypot(w, d)
        for dx in np.linspace(-wander, wander, 5):
            for dz in np.linspace(-wander, wander, 5):
                a, b = x + dx, z + dz
                if abs(a) > HALF - 260 or abs(b) > HALF - 260 or zd[cell(a, b)] < half + 8: continue
                want = yaw_of(face[0] - a, face[1] - b) if face is not None else 0.0
                for yaw in (yaws if yaws is not None else [want + q for q in (-60, -45, -30, -15, 0, 15, 30, 45, 60)]):
                    y0, gu, gv, mx, me, mind, minr = rect_fit(h, dw, self.droad, a, b, float(yaw), float(w), float(d), g, stp)
                    if mind < 26: continue
                    off = abs(norm_yaw(yaw - want)) / 90 if face is not None else 0
                    c = me * 2.2 + mx * .55 + off * face_w * 1.6 + math.hypot(dx, dz) / 160 + (60 if minr < cl else 0)
                    if best is None or c < best[0]: best = (c, a, b, norm_yaw(yaw), y0, gu, gv, mx, me)
        return best

    def commit(self, kind, f, size=""):
        c, x, z, yaw, y0, gu, gv, mx, me = f; k = "airfield" if kind == "airstrip" else kind; i = sum(s["kind"] == k for s in self.sites); _, w, d, g = KINDS[kind]
        q = sum(s["tpl"] == kind for s in self.sites); s = dict(kind=k, tpl=kind, id=f"{k}_{i}", name=NAMES[kind][q], x=x, z=z, yaw=yaw, w=w, d=d, plane=(y0, gu, gv), size=size, cut=mx, var=q); self.sites.append(s); return s

    def pick(self, kind, score, n=None, wander=60, same=1500, face="road", size="", tries=60, max_cut=None, **kw):
        """Greedy: take the best scoring cell, fit it, push the next ones away."""
        n = n or KINDS[kind][0]; _, w, d, g = KINDS[kind]; res, sl = plane_fit(self.P["h"], .75 * max(w, d) if kind != "airfield" else 500); half = .5 * math.hypot(w, d); got = 0; score = score.astype(np.float64).copy()
        score -= res * (1.6 if max(w, d) < 60 else 1.2) + np.maximum(sl - g, 0) * w * .16
        score[(self.edge < 320 + half * .6) | (self.P["dw"] < half * .75) | (self.dt < half + 40) | (self.gap() < half + 130) | (self.zd() < half + 12)] = -1e9
        if kind in ("prison", "mortar", "camp", "depot_ammo"): score[self.under() < 230] = -1e9
        relax = 1.0
        while got < n and tries > 0:
            tries -= 1; k = score.argmax()
            if score.flat[k] < -1e8:
                relax *= .85
                if relax < .3: break
                continue
            j, i = np.unravel_index(k, score.shape); x, z = pos(j, i)
            f = None
            if face == "road": e, v, dd = self.N.nearest(x, z); f = self.N.edges[e]["pts"][v]
            elif face is not None: f = face
            b = self.fit(kind, x, z, f, wander, **kw); r2 = np.hypot(self.X - x, self.Z - z)
            if b is None or b[0] > 40 or (max_cut and b[7] > max_cut): score[r2 < 120] = -1e9; continue
            self.commit(kind, b, size); got += 1; score[r2 < same] = -1e9
        if got < n: log("only", got, "of", n, kind)
        return got


def pick_airfields(pk):
    """The large airfield is chosen before the villages: 1.7 km of flat ground in the north-west with open sky past both ends."""
    P = pk.P; best = None; _, w, d, g = KINDS["airfield"]
    for x in range(-5700, -3600, 60):
        for z in range(-5900, -4000, 60):
            for yaw in range(-180, 180, 10):
                y0, gu, gv, mx, me, mind, _ = rect_fit(P["h"], P["dw"], P["dw"], float(x), float(z), float(yaw), float(w), float(d), g, 60.0); c = me * 1.5 + mx * .8
                if mind < 60 or (best and c > best[0]): continue
                a = RW.both_skies(P["h"], "airfield", x, z, yaw, y0, gu, gv); c += 4 * max(max(a) - 2.2, 0) + 4 * max(min(a) - 1.6, 0)
                if best is None or c < best[0]: best = (c, x, z, yaw, y0, gu, gv, mx, me, a)
    c, x, z, yaw, *r, a = best; s = pk.commit("airfield", (c, float(x), float(z), float(yaw), *r), "large"); s["sky"] = a; log("airfield at", x, z, "yaw", yaw, "cut", round(r[4], 2), "max", round(r[3], 1), "sky", [round(q, 1) for q in a]); return s


def choose_sites(pk):
    P, fp, T = pk.P, pk.fp, pk.T;  st = P["st"]; wood = boxm(fp > .0, 170); X, Z = pk.X, pk.Z; rng = np.random.default_rng(SEED + 500)
    nz = lambda k, wl=1500: noise_map(PR, wl, 2, .5, 520 + k)
    flat = lambda r: -boxm(st, r) * 14
    band = lambda d, a, b, k=250.0: -np.clip(a - d, 0, None) / k - np.clip(d - b, 0, None) / k        # 0 inside [a, b], falling outside
    city = lambda n: next(s for s in T if s["name"] == n)
    # harbour: at the edge of the eastern city, front to the land, rear to the sea
    c = city("Squishinsk"); best = None
    for j, i in zip(*np.nonzero((P["dsea"] < 40) & (P["dsea"] > 14) & (np.hypot(X - c["x"], Z - c["z"]) < 1150))):
        x, z = X[j, i], Z[j, i]
        for yaw in range(0, 360, 15):
            fx, fz = fwd(yaw); q = [cell(x + fx * t, z + fz * t) for t in (-60, -20, 25, 60, 90)]; sd = [P["dsea"][a] > 0 for a in q]; hh = [P["h"][a] for a in q]
            rx, rz = right(yaw); side = sum(P["dsea"][cell(x + rx * t + fx * 40, z + rz * t + fz * 40)] > 0 for t in (-70, -35, 0, 35, 70)); sea = sum(P["dsea"][cell(x + rx * t - fx * 45, z + rz * t - fz * 45)] == 0 for t in (-70, -35, 0, 35, 70))
            if sd != [False, False, True, True, True] and sd != [False, True, True, True, True]: continue
            cc = max(hh[2:]) * .35 + (5 - side) * 2 + (5 - sea) * 2 + abs(math.hypot(x - c["x"], z - c["z"]) - 640) / 260
            if best is None or cc < best[0]: best = (cc, x + fx * 34, z + fz * 34, yaw)
    cc, x, z, yaw = best; pk.commit("harbour", (cc, float(x), float(z), norm_yaw(yaw), 2.3, 0.0, 0.0, 0.0, 0.0))
    # prisons first: remote, wooded, one per part of the map
    s = wood * 2.2 + band(pk.dt, 850, 2600) + band(pk.dmain, 260, 1500) + band(pk.droad, 90, 800) + flat(60) * .9 + nz(1) * .8
    for q, (x, z) in enumerate(((-1300, -4700), (3500, -4500), (-4050, -2350), (1900, 3500))):
        a = s - np.hypot(X - x, Z - z) / 900; a[(np.hypot(X - x, Z - z) > 2300) | (pk.dt < 700)] = -1e9; a[(pk.gap(("prison",)) < 2700) | (pk.gap(("airfield",)) < 1900)] = -1e9; pk.pick("prison", a, 1, wander=70, same=2700, max_cut=5.5)
    keep = lambda a, kinds, r: np.where(pk.gap(kinds) < r, -1e9, a)
    s = flat(170) * 1.3 + band(pk.dt, 500, 2600) + band(pk.dpaved, 210, 900) + nz(2) * .6 - wood * .5; s = keep(keep(s, ("prison",), 1650), ("airfield",), 3600); pk.pick("base_major", s, wander=120, max_cut=9)
    s = flat(80) + band(pk.dt, 350, 2400) + band(pk.dpaved, 110, 650) + nz(3) * .7; s = keep(keep(keep(s, ("prison",), 1400), ("base_major",), 2600), ("airfield",), 2300); pk.pick("base_minor", s, wander=80, same=2700, max_cut=6)
    s = np.clip(P["t9"] / 40, -1, 1.6) + P["h"] / 260 + flat(50) + band(pk.dt, 500, 3500); pk.pick("radar", keep(s, ("prison", "base_major"), 1500), max_cut=6)
    s = np.clip(P["t9"] / 45, -1, 2.2) * 1.6 + np.clip(P["t3"] / 14, -1, 1.5) + flat(40) * .6 + band(pk.dt, 450, 4000); pk.pick("comms", keep(s, ("radar",), 1500), same=2500, max_cut=6.5)
    s = flat(50) * .8 + wood * .9 + band(pk.dt, 330, 2500) + band(pk.droad, 90, 480) + nz(4) * .7; pk.pick("depot_ammo", keep(keep(s, ("prison",), 900), None, 500), same=2300, max_cut=5.5)
    s = flat(60) - wood * .2 + band(pk.dt, 260, 1800) + band(pk.dpaved, 75, 380) + nz(5) * .8; pk.pick("depot_vehicle", keep(keep(s, ("prison",), 900), None, 500), same=2500, max_cut=5.5)
    # mortars: wooded, off the skyline, evenly over the land
    s = wood * 1.5 + np.clip(P["t9"] / 40, -.8, 1) * .7 - np.clip(P["t3"] / 10, -.3, 1.2) * .8 + flat(30) * .5 + band(pk.dt, 420, 5000) + band(pk.droad, 170, 1100); s = keep(keep(s, ("prison",), 520), None, 330)
    land = P["dw"] > 60; s[~land] = -1e9
    for q in range(KINDS["mortar"][0]):
        d = pk.gap(("mortar",)); far = boxm(land & (d > 3800), 3000); a = s + 3.0 * far / max(far.max(), 1e-6) + np.where(d < 1e8, np.minimum(d, 3300) / 700, 0) - np.clip(d - 3300, 0, None) / 250 * (d < 1e8); a[d < 1900] = -1e9
        if q == 0: a -= np.hypot(X + 5200, Z + 6300) / 700
        if not pk.pick("mortar", a, 1, max_cut=5.5): pk.pick("mortar", np.where(d < 1300, -1e9, s), 1)
    s = wood * 1.3 + flat(30) * .5 + band(pk.dt, 380, 5000) + band(pk.droad, 60, 700) + nz(6) * .9; pk.pick("camp", keep(keep(s, ("prison",), 650), None, 420), same=2100, max_cut=4)
    s = np.clip(P["t3"] / 9, -1, 1.7) * 1.4 + flat(30) * .4 + band(pk.dt, 260, 2600) + nz(7); pk.pick("ruin", keep(keep(s, ("comms", "radar"), 900), None, 380), same=2800, max_cut=6)
    # grass airstrip on an open terrace far from the big airfield
    s = flat(150) * 1.6 - wood * .8 + band(pk.dt, 260, 2600) + band(pk.droad, 70, 700) + nz(9) * .5; pick_strip(pk, keep(keep(keep(s, ("airfield",), 6500), ("prison", "base_major"), 1500), None, 480))
    base = ("base_major", "base_minor", "airfield", "radar", "prison"); s = flat(75) * 1.6 - wood * 1.2 + band(pk.dt, 260, 5000) + band(pk.droad, 90, 1500) + np.exp(-P["dsea"] / 500) * .9 + nz(8) * .8 - np.minimum(pk.edge, 2500) / 2500
    pk.pick("extraction", keep(keep(s, base, 1250), None, 420), same=2900, face=None, yaws=[0.0], max_cut=5)
    return pk.sites


def pick_strip(pk, s):
    """The short strip needs a long fit: try all headings at the best spots."""
    _, w, d, g = KINDS["airstrip"]; P = pk.P; h = P["h"]; best = None; s = s.copy(); gap = pk.gap(); s[(pk.edge < 620) | (P["dw"] < 90) | (pk.dt < 240)] = -1e9
    for _ in range(160):
        k = s.argmax()
        if s.flat[k] < -1e8: break
        j, i = np.unravel_index(k, s.shape); x, z = pos(j, i); v = s.flat[k]; s[np.hypot(pk.X - x, pk.Z - z) < 150] = -1e9
        for yaw in range(-180, 180, 10):
            y0, gu, gv, mx, me, mind, minr = rect_fit(h, P["dwr"], pk.droad, x, z, float(yaw), float(w), float(d), g, 24.0)
            if mind < 24 or minr < 16: continue
            a = RW.both_skies(h, "airstrip", x, z, yaw, y0, gu, gv); c = me * 1.7 + mx * .6 - v * .55 + 9 * max(max(a) - 2.4, 0) + 5 * max(min(a) - 1.8, 0)
            if max(a) > 2.7 or (best is not None and c >= best[0]): continue
            # nobody lives or camps under the approaches
            q = [cell(*to_world(x, z, yaw, o, RW.RUNWAY["airstrip"][0])) for o in range(-900, 901, 60) if abs(o) > 300]; near = min(pk.dt[k] for k in q); camp = min(gap[k] for k in q[4:-4])
            if near < 60 or camp < 75: continue
            best = (c, x, z, norm_yaw(yaw), y0, gu, gv, mx, me, a)
    if best is None: return log("no airstrip")
    s = pk.commit("airstrip", best[:-1], "small"); s["sky"] = best[-1]; log("airstrip at", round(best[1]), round(best[2]), "yaw", best[3], "sky", [round(q, 1) for q in s["sky"]]); return s


def pick_roadblocks(pk):
    """On main roads (side roads as a fallback): straight, gentle, woods or slopes on both sides, spread over the network. The road is straightened through each."""
    N, P = pk.N, pk.P; wood = np.clip(boxm(pk.fp > 0, 45), 0, 1); _, w, d, g = KINDS["roadblock"]; cand = []; big = np.full((PR, PR), 1e9)
    for s in pk.T:
        if s["size"] in ("city", "town"): big = np.minimum(big, np.hypot(pk.X - s["x"], pk.Z - s["z"]) - s["radius"]); nodes = np.array(N.nodes); gap = pk.gap()
    for k, e in enumerate(N.edges):
        if e["type"] != "main": continue
        p = resample_line(e["pts"], 10.0); t = tangents(p)
        for v in range(6, len(p) - 6, 2):
            x, z = p[v]; j, i = cell(x, z)
            if pk.zd()[j, i] < 60 or big[j, i] < 880 or pk.dt[j, i] < 420 or pk.edge[j, i] < 380 or gap[j, i] < 380 or np.hypot(nodes[:, 0] - x, nodes[:, 1] - z).min() < 110: continue
            a = p[v + 4] - p[v - 4]; a /= np.hypot(*a); bend = min((t[v - 5:v + 6] @ a)); yaw = yaw_of(a[0], a[1])
            if bend < .975: continue
            y0, gu, gv, mx, me, mind, _ = rect_fit(P["h"], P["dwr"], P["dwr"], float(x), float(z), yaw, float(w), float(d), g, 9.0)
            if mind < 20 or mx > 4.0: continue
            nx, nz = -a[1], a[0]; side = [cell(x + nx * o * s, z + nz * o * s) for s in (-1, 1) for o in (45, 75)]; c = .5 * sum(wood[q] for q in side) + 2.2 * sum(min(P["st"][q], .4) for q in side) + .8 * (min(P["dw"][q] for q in side) < 70)
            cand.append((c - me * .9 - mx * .35, x, z, yaw, k, y0, gv, mx))
    cand.sort(key=lambda q: -q[0]); got = []; r = 2300.0
    while len(got) < KINDS["roadblock"][0] and r > 900:
        for q in cand:
            if len(got) < KINDS["roadblock"][0] and all(math.hypot(q[1] - o[1], q[2] - o[2]) > r for o in got): got.append(q)
        r *= .9
    for c, x, z, yaw, k, y0, gv, mx in got:
        e, v, dd = N.nearest(x, z); E = N.edges[e]; fx, fz = fwd(yaw); q = E["pts"]; s = (q[:, 0] - x) * fx + (q[:, 1] - z) * fz; off = (q[:, 0] - x) * -fz + (q[:, 1] - z) * fx; near = np.hypot(q[:, 0] - x, q[:, 1] - z) < 110
        k_ = np.where(near, 1 - smoothstep(36, 74, np.abs(s)), 0)[:, None]; E["pts"] = q - np.stack([-fz * off, fx * off], 1) * k_; N._cat = None                      # straight for +-36 m, eased back by 74 m
        S = pk.commit("roadblock", (0, float(x), float(z), norm_yaw(yaw), y0, 0.0, gv, mx, 0)); S["type"] = E["type"]
    return got
