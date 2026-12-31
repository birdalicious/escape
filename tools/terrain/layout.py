"""A site under construction: local frame u = right, v = towards the gate, angle a = counter-clockwise (0 = facing the gate side).

Heights in slots are either a number (metres above the ground right there) or (u0, v0, h): h above the ground under a building's origin (u0, v0)."""
from common import *
from models import FOOT, VEHICLE, STATIC, BUILDINGS, FENCES, marker, reach

OVERHEAD = {"camo_net"}                       # things may stand underneath
FLAT = {"helipad"}
FLOOR = {"hangar": .05, "aircraft_shelter": .05, "garage": .05, "warehouse": .08, "barn": .06, "helipad": .12}      # slab heights of the finished models
OPEN = {"hangar", "aircraft_shelter", "garage", "warehouse", "barn"}      # vehicles may stand inside
HOLDS = {"sandbag_ring", "sandbag_nest", "bunker_small", "bunker_large"}  # statics stand inside

class Site:
    def __init__(self, s, seed=0):
        self.s = s; self.kind = s["kind"]; self.x, self.z, self.yaw = s["x"], s["z"], s["yaw"]; self.w, self.d = s["w"], s["d"]
        self.rng = np.random.default_rng(SEED * 31 + seed); self.items = []; self.boxes = []; self.bad = []
        self.slots = dict(park=[], static=[], guard=[], patrol=[], loot=[], spawn=[], gate=None)
        self.paved = []; self.yard = []; self.drive = []           # local boxes (u, v, w, d, a): concrete, trodden ground, drive centre lines
        self.gate_uv = (0.0, self.d / 2)

    # -- occupancy
    def clash(self, u, v, hw, hd, a, name, cls, pad=.08):
        """First thing already there that this box would cut into."""
        for q in self.boxes:
            if abs(q[0] - u) + abs(q[1] - v) > hw + hd + q[2] + q[3] + 1: continue
            n, c = q[5], q[6]
            if n in OVERHEAD or name in OVERHEAD:
                if not (n in BUILDINGS or name in BUILDINGS) or {n, name} & {"tent_small"}: continue
            if n in FLAT or name in FLAT:
                if name == "heli" or n == "heli" or cls == "point" or name == "lamp_post": continue
            if c == "fence" and cls == "fence": continue
            if (c == "static" and name in HOLDS) or (cls == "static" and n in HOLDS): continue
            if (c == "park" and name in OPEN) or (cls == "park" and n in OPEN): continue
            if (c == "point" and cls == "point"): continue
            if box_sep(u, v, hw, hd, float(a), q[0], q[1], q[2], q[3], float(q[4])) < pad - (.45 if c == "fence" or cls == "fence" else 0): return n
        return None

    def _box(self, u, v, w, d, a, name, cls, must=True):
        # box yaw: in the (u, v) plane v points up while box maths uses z down, hence the sign flip
        hw, hd = w / 2, d / 2; c = self.clash(u, -v, hw, hd, a, name, cls)
        if c is not None:
            if must: self.bad.append((name, round(u, 1), round(v, 1), c))
            return False
        self.boxes.append((u, -v, hw, hd, float(a), name, cls)); return True

    # -- objects
    def put(self, name, u, v, a=0.0, must=True, dy=0.0):
        cu, cv, w, d = reach(name); cls = "fence" if name in FENCES else "obj"; r = math.radians(a)
        if not self._box(u + cu * math.cos(r) - cv * math.sin(r), v + cu * math.sin(r) + cv * math.cos(r), w, d, a, name, cls, must): return False
        self.items.append((name, u, v, a, dy)); return True

    def many(self, name, pts, a=0.0, must=True):
        for p in pts: self.put(name, p[0], p[1], p[2] if len(p) > 2 else a, must)

    def scatter(self, names, u0, v0, u1, v1, n, quarter=True):
        """Random clutter inside a rectangle; silently skips what does not fit."""
        for _ in range(n):
            nm = names[self.rng.integers(len(names))]; a = float(self.rng.integers(4) * 90 + self.rng.normal(0, 7)) if quarter else float(self.rng.uniform(0, 360))
            for _ in range(6):
                if self.put(nm, float(self.rng.uniform(u0, u1)), float(self.rng.uniform(v0, v1)), a, must=False): break

    def fence(self, name, pts, gaps=()):
        """Segments along a polyline; front side = left of the direction of travel. gaps: (u, v, width)."""
        L = FOOT[name][0]
        for (u0, v0), (u1, v1) in zip(pts[:-1], pts[1:]):
            D = math.hypot(u1 - u0, v1 - v0); du, dv = (u1 - u0) / D, (v1 - v0) / D; cuts = []
            for gu, gv, gw in gaps:
                t = (gu - u0) * du + (gv - v0) * dv; off = abs(-(gu - u0) * dv + (gv - v0) * du)
                if off < 1.0 and -gw < t < D + gw: cuts.append((max(0, t - gw / 2), min(D, t + gw / 2)))
            cuts.sort(); t = 0.0; runs = []
            for c0, c1 in cuts + [(D, D)]:
                if c0 - t > .8: runs.append((t, c0))
                t = max(t, c1)
            a = math.degrees(math.atan2(dv, du))
            for t0, t1 in runs:
                n = max(1, int(math.ceil((t1 - t0) / L - .12))); st = (t1 - t0) / n
                for k in range(n):
                    t = t0 + (k + .5) * st; self.put(name, u0 + du * t, v0 + dv * t, a)

    def ring_fence(self, name, u0, v0, u1, v1, gaps=()):
        """Closed rectangle, clockwise so that fronts face outwards."""
        self.fence(name, [(u0, v0), (u0, v1), (u1, v1), (u1, v0), (u0, v0)], gaps)

    # -- slots
    def park(self, u, v, a, cls, must=True):
        w, d = VEHICLE[cls]
        if self._box(u, v, w, d, a, cls, "park", must): self.slots["park"].append((u, v, self.floor(u, v), a, cls)); return True
        return False

    def floor(self, u, v):
        """Height entry for a vehicle: on the slab of the hangar or helipad it stands on, else on the ground."""
        for n, bu, bv, ba, dy in self.items:
            if n not in FLOOR: continue
            r = math.radians(ba); x, y = (u - bu) * math.cos(r) + (v - bv) * math.sin(r), -(u - bu) * math.sin(r) + (v - bv) * math.cos(r)
            if abs(x) < FOOT[n][0] / 2 and abs(y) < FOOT[n][1] / 2: return (bu, bv, FLOOR[n])
        return 0.0

    def static(self, u, v, a, typ, must=True):
        r = STATIC[typ]
        if self._box(u, v, r, r, a, typ, "static", must): self.slots["static"].append((u, v, 0.0, a, typ))

    def loot(self, u, v, a, typ, must=True):
        f = FOOT[typ]
        if self._box(u, v, f[0], f[1], a, typ, "loot", must): self.slots["loot"].append((u, v, 0.0, a, typ)); return True
        return False

    def guard(self, u, v, a, post="ground", dy=0.0, check=True):
        if check and post == "ground": self._box(u, v, .6, .6, 0, "guard", "point")
        self.slots["guard"].append((u, v, dy, a, post))

    def spawn(self, *pts):
        for u, v in pts:                                     # nudged when clutter is in the way
            for r in range(28):
                a = r * 2.4; q = u + .33 * r * math.cos(a), v + .33 * r * math.sin(a)
                if self.clash(q[0], -q[1], .4, .4, 0, "spawn", "point") is None: break
            self._box(*q, .8, .8, 0, "spawn", "point"); self.slots["spawn"].append(q)

    def at(self, name, u, v, a, node, default):
        """Marker of a placed model in site coordinates: (u, v, (origin u, origin v, height), angle)."""
        mu, mv, mh, ma = marker(name, node, default); r = math.radians(a); c, s = math.cos(r), math.sin(r)
        return u + mu * c - mv * s, v + mu * s + mv * c, (u, v, mh), a + ma

    def tower(self, u, v, a, name="guard_tower"):
        """Watch tower looking towards a. The timber tower has its ladder at the front and looks out over its back; the prison tower looks over its door."""
        m = a if name == "prison_tower" else a + 180; self.put(name, u, v, m); gu, gv, gh, ga = self.at(name, u, v, m, "pos_1", (.6, 1.0, 6.5, 0) if name == "prison_tower" else (.1, -1.05, 5.0, 180)); self.guard(gu, gv, a, "tower", gh)

    def inside(self, name, u, v, a, node, default, face=None):
        gu, gv, gh, ga = self.at(name, u, v, a, node, default); self.guard(gu, gv, ga if face is None else a + face, "inside", gh)

    def bunker(self, name, u, v, out, typ="static_hmg"):
        """Bunkers have their door in front and the embrasures at the back: they stand with the back to the enemy, a gun behind the slit."""
        a = out + 180; self.put(name, u, v, a); gun, man = ("pos_2", "pos_1") if name == "bunker_large" else ("pos_1", "pos_2")
        gu, gv, gh, ga = self.at(name, u, v, a, gun, (2.1, -1.5, .05, 180) if name == "bunker_large" else (0, -.75, .05, 180)); r = STATIC[typ]
        if self._box(gu, gv, r, r, out, typ, "static"): self.slots["static"].append((gu, gv, gh, out, typ))
        self.inside(name, u, v, a, man, (-2.1, -1.5, .05, 180) if name == "bunker_large" else (-1.0, -.3, .05, 90))

    def nest(self, u, v, a, typ="static_hmg", man=True):
        """Sandbag half ring with a gun, and its gunner standing by."""
        self.put("sandbag_nest", u, v, a); self.static(u, v, a, typ)
        r = math.radians(a)
        if man: self.guard(u + 3.0 * math.sin(r), v - 3.0 * math.cos(r), a)

    def pit(self, u, v, a, typ, side="hbarrier_5"):
        """Gun pit: low sandbags in front, big barriers left and right, open at the back."""
        r = math.radians(a); c, s = math.cos(r), math.sin(r); q = lambda x, y: (u + x * c - y * s, v + x * s + y * c)
        for x in (-2.7, 0, 2.7): self.put("sandbag_wall", *q(x, 5.2), a)
        self.put(side, *q(-5.6, .6), a + 90); self.put(side, *q(5.6, .6), a - 90); self.static(u, v, a, typ)

    def lamps(self, *pts):
        for p in pts: self.put("lamp_post", p[0], p[1], p[2] if len(p) > 2 else 0.0, must=False)

    # -- export
    def world(self, u, v):
        return to_world(self.x, self.z, self.yaw, u, v)

    def wyaw(self, a):
        return norm_yaw(self.yaw + a)
