"""Streets, houses, yards, farms and street furniture of the civil settlements."""
from common import *
from places import PR, PC, cell, boxm
from layout import Site
from models import FOOT, FENCES, BUILDINGS, VEHICLE, reach
from occupancy import *
from sitepick import rect_fit

CFG = dict(city=dict(step=(62, 96), length=(230, 430), depth=3, gap=(4, 11), width=6.0), town=dict(step=(78, 125), length=(130, 270), depth=2, gap=(7, 16), width=5.4),
           village=dict(step=(110, 190), length=(70, 150), depth=1, gap=(10, 21), width=4.4), hamlet=dict(step=(170, 260), length=(45, 90), depth=1, gap=(14, 30), width=3.8))

class Town:
    def __init__(self, s, P, N, occ, block, seed):
        self.s, self.P, self.N, self.occ, self.block = s, P, N, occ, block; self.rng = np.random.default_rng(SEED * 13 + seed); self.R = s["radius"]; self.x, self.z = s["x"], s["z"]; self.cfg = CFG[s["size"]]
        self.items = []; self.trees = []; self.pads = []; self.yard = []; self.slots = dict(park=[], static=[], guard=[], patrol=[], loot=[], spawn=[], gate=None); self.streets = []; self.sites = []
        self.ph = self.rng.uniform(0, 100)

    def inside(self, x, z, k=1.0):
        """Irregular outline of the built-up area; also refuses water and steep ground."""
        dx, dz = x - self.x, z - self.z; r = math.hypot(dx, dz); a = math.atan2(dz, dx)
        if r > self.R * k * (.93 + .30 * fbm(math.cos(a) * 1.4 + self.ph, math.sin(a) * 1.4, 2, .5, SEED)): return False
        j, i = cell(x, z); return self.P["dwr"][j, i] > 17 and self.P["st"][j, i] < .185 and not self.block[j, i]

    # ---------------------------------------------------------------- streets
    def grow(self):
        """Side streets branch off the through roads; dead ends are carried on through the settlement. Repeats until there is enough street front."""
        N, c, rng = self.N, self.cfg, self.rng; size = self.s["size"]; queue = []; want = dict(city=7600, town=2700, village=900, hamlet=370)[size]; made = 0
        near = lambda p, k=1.05: np.hypot(p[:, 0] - self.x, p[:, 1] - self.z) < self.R * k
        ok = lambda e: not e.get("site") and (e["type"] != "track" or size in ("hamlet", "village"))
        def length(): return sum(line_len(e["pts"][near(e["pts"])]) for e in N.edges if ok(e) and near(e["pts"]).sum() > 1)
        def seeds(pts, depth, step):
            s = rng.uniform(.25, .75) * step[0]; L = line_len(pts); q = resample_line(pts, 5.0); t = tangents(q)
            while s < L - 14:
                k = min(len(q) - 1, int(s / 5))
                for side in rng.permutation([-1, 1]): queue.append((q[k][0], q[k][1], -t[k][1] * side, t[k][0] * side, depth))
                s += rng.uniform(*step)
        for n, (x, z) in enumerate(list(N.nodes)):                                   # dead ends inside
            es = [e for e in N.edges if n in (e["a"], e["b"])]
            if len(es) == 1 and ok(es[0]) and math.hypot(x - self.x, z - self.z) < self.R * .7:
                p = es[0]["pts"] if es[0]["b"] == n else es[0]["pts"][::-1]; h = p[-1] - p[max(0, len(p) - 4)]; h /= max(np.hypot(*h), 1e-6); queue.append((x, z, h[0], h[1], 0))
        L_ = length(); paved = size not in ("hamlet", "village") or any(e["type"] != "track" and near(e["pts"], .9).sum() > 3 for e in N.edges); typ, wid = ("side", c["width"]) if paved else ("track", 3.6)
        for rnd in range(7):
            if rnd > 0 or not queue:
                k = .8 ** max(0, rnd - 1)
                for e in list(N.edges):
                    p = e["pts"]; m = near(p)
                    if m.sum() > 2 and ok(e): i = np.flatnonzero(m); seeds(p[i[0]:i[-1] + 1], 1, (c["step"][0] * k, c["step"][1] * k))
                queue.sort(key=lambda q: q[4] * 1e4 + math.hypot(q[0] - self.x, q[1] - self.z)) if size in ("village", "hamlet") else None
            q = 0
            while q < len(queue):
                x, z, hx, hz, depth = queue[q]; q += 1
                if not self.inside(x, z, .95) or (size in ("village", "hamlet") and L_ > want): continue
                p = self._march(x, z, hx, hz, rng.uniform(*c["length"]) * (1.35 if depth == 0 else 1), dead=depth == 0)
                if p is None: continue
                pts, closed = p; a = N.attach(*pts[0]); b = N.attach(*pts[-1]) if closed else None
                if a == b: continue
                k = N.add(pts, typ, a, b, sigma=11.0, width=wid, tag="street", town=self.s["name"]); made += 1; L_ += line_len(pts)
                if depth < c["depth"]: seeds(N.edges[k]["pts"], depth + 1, c["step"])
            queue = []
            if L_ > want: break
        self.streetlen = L_; return made

    def _march(self, x, z, hx, hz, length, dead=False):
        N, P, rng = self.N, self.P, self.rng; ref = N.cat()[0]; near = ref[(np.abs(ref[:, 0] - x) < length + 90) & (np.abs(ref[:, 1] - z) < length + 90)]; own = np.hypot(near[:, 0] - x, near[:, 1] - z)
        along = np.abs((near[:, 0] - x) * -hz + (near[:, 1] - z) * hx) / np.maximum(own, 1e-6); parent = (along > .80) & (own < 135)          # the road we branch off
        a = math.atan2(hz, hx) + rng.normal(0, .07); pts = [(x, z)]; h0 = bil(P["hs"], x, z); L = 0.0; closed = False; par = 47.0 if self.s["size"] == "city" else 54.0
        # no second junction right next to an existing one on the same side
        for nx, nz in N.nodes:
            d = math.hypot(nx - x, nz - z)
            if .5 < d < par * .95 and not dead: return None
        while L < length:
            best = None
            for da in (0, -.1, .1, -.2, .2):
                b = a + da; qx, qz = x + math.cos(b) * 10, z + math.sin(b) * 10; g = abs(bil(P["hs"], qx, qz) - h0) / 10; c = abs(da) * .5 + max(0, g - .035) * 9
                if best is None or c < best[0]: best = (c, b, qx, qz, g)
            c, a, qx, qz, g = best
            if g > .13 or not self.inside(qx, qz): break
            L += 10; d = np.hypot(near[:, 0] - qx, near[:, 1] - qz)
            if L >= 30:
                m = d + np.where((own < L * .72 + 8) | parent, 1e6, 0); k = m.argmin()
                if m[k] < 17: pts.append((qx, qz)); pts.append(tuple(near[k])); closed = True; break
                if m[k] < par:
                    to = math.atan2(near[k][1] - qz, near[k][0] - qx); off = abs((to - a + math.pi) % (2 * math.pi) - math.pi)
                    if off > .85: L -= 10; break
                    if off < .5 and m[k] < 34: a += .35 * ((to - a + math.pi) % (2 * math.pi) - math.pi)
            x, z = qx, qz; h0 = bil(P["hs"], x, z); pts.append((x, z))
        if not closed and len(pts) > 4 and L < length: pts = pts[:-1]; L -= 10
        if L < (58 if not closed else 40): return None
        return np.array(pts), closed

    # ---------------------------------------------------------------- placing
    def ok(self, x, z, w, d, yaw, gap=1.2, road=2.0, rise=2.6):
        if self.occ.hit(x, z, w, d, yaw, gap) or self.occ.road_gap(x, z, w, d, yaw, road + 1) < road: return False
        hs = [bil(self.P["hs"], *to_world(x, z, yaw, a * w / 2, b * d / 2)) for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1), (0, 0))]
        if max(hs) - min(hs) > rise: return False
        return min(bil(self.P["dwr"], *to_world(x, z, yaw, a * w / 2, b * d / 2)) for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1), (0, 0))) > 13

    def put(self, name, x, z, yaw, cls=None, pad=True, **kw):
        w, d, h = FOOT[name]; cls = cls if cls is not None else BUILD if name in BUILDINGS else FENCE if name in FENCES else PROP
        cu, cv, rw, rd = reach(name); rx, rz = to_world(x, z, yaw, cu, cv)
        if kw and (not self.ok(x, z, w, d, yaw, **kw) or self.occ.hit(rx, rz, rw, rd, yaw, min(kw.get("gap", 1.2), .3))): return False
        self.items.append((name, float(x), float(z), norm_yaw(yaw))); self.occ.add(rx, rz, rw, rd, yaw, cls)
        if cls == BUILD and pad and name not in ("bus_stop", "radio_mast"): self.pads.append((float(x), float(z), w, d, norm_yaw(yaw)))
        return True

    def rows(self):
        """(polyline, arc table, half width, edge) of every road stretch inside the settlement."""
        out = []
        for e in self.N.edges:
            p = resample_line(e["pts"], 4.0); m = np.hypot(p[:, 0] - self.x, p[:, 1] - self.z) < self.R * 1.12
            if e.get("site") or (e["type"] == "track" and self.s["size"] not in ("hamlet", "village")): continue
            k = np.flatnonzero(m)
            if len(k) < 8: continue
            for run in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1):
                if len(run) > 7: out.append((p[run], tangents(p[run]), e["width"] / 2, e))
        return out

    # ---------------------------------------------------------------- compounds: little sites with their own layout
    def compound(self, tpl, w, d, rows, zone=(0, 1.1), setback=2.0, tries=400, rise=3.4, kind="civil", main_only=False, back=0.0):
        """Find a free rectangle along a street for a hand-made layout; its gate side faces the street."""
        best = None; rng = self.rng; rows = [r for r in rows if not main_only or r[3]["type"] == "main"] or rows
        for _ in range(tries):
            p, t, hw, e = rows[rng.integers(len(rows))]; k = rng.integers(3, len(p) - 3); side = rng.choice([-1, 1]); nx, nz = -t[k][1] * side, t[k][0] * side
            o = hw + setback + d / 2 + back; x, z = p[k][0] + nx * o, p[k][1] + nz * o; f = math.hypot(x - self.x, z - self.z) / self.R
            if not zone[0] <= f <= zone[1]: continue
            j, i = cell(x, z)
            if self.block[j, i] or abs(x) > HALF - 120 or abs(z) > HALF - 120: continue
            yaw = yaw_of(-nx, -nz)
            if self.occ.hit(x, z, w, d, yaw, 2.5) or self.occ.road_gap(x, z, w, d, yaw, 4) < min(setback - .3, 3): continue
            y0, gu, gv, mx, me, mind, _ = rect_fit(self.P["hs"], self.P["dwr"], self.P["dwr"], float(x), float(z), float(yaw), float(w), float(d), .035, max(6.0, min(w, d) / 5))
            if mind < 16 or mx > rise: continue
            c = mx + me * 2 + rng.uniform(0, 1.2)
            if best is None or c < best[0]: best = (c, x, z, yaw, (y0, gu, gv))
        if best is None: return None
        c, x, z, yaw, plane = best; s = dict(kind=kind, tpl=tpl.__name__, id=f"{self.s['name']}_{len(self.sites)}", name="", x=float(x), z=float(z), yaw=norm_yaw(yaw), w=w, d=d, plane=plane, size="", var=int(rng.integers(100)))
        L = Site(s, int(rng.integers(1 << 30))); L.lead = 6; tpl(L); s["layout"] = L; self.sites.append(s); self.occ.add(x, z, w, d, yaw, SITE)
        if L.bad: print("compound clash", tpl.__name__, s["var"], L.bad)
        return s

    # ---------------------------------------------------------------- houses
    def houses(self, rows, target):
        rng, size = self.rng, self.s["size"]; c = self.cfg; n = 0; order = sorted(range(len(rows)), key=lambda k: np.hypot(*(rows[k][0].mean(0) - (self.x, self.z))))
        ftype = {"city": ["wall_brick", "fence_chainlink", "wall_concrete", "fence_wood"], "town": ["wall_brick", "fence_wood", "fence_wood", "wall_stone", "fence_chainlink"], "village": ["fence_wood", "fence_wood", "fence_rail", "wall_stone"], "hamlet": ["fence_rail", "fence_wood", "wall_stone"]}[size]
        for r in order:
            p, t, hw, e = rows[r]; L = (len(p) - 1) * line_len(p[:2]) if len(p) > 1 else 0; ft = ftype[rng.integers(len(ftype))]
            for side in (-1, 1):
                s = rng.uniform(3, 10)
                while s < L - 6 and n < target:
                    k = min(len(p) - 1, int(s / 4)); f = np.hypot(*(p[k] - (self.x, self.z))) / self.R
                    if rng.random() < (.06 if size == "city" else .10) + .35 * max(0, f - .75): s += rng.uniform(14, 30); continue          # empty plot
                    name = self._choose(f); w, d, _ = FOOT[name]; done = False
                    for tr in range(3):
                        sc = s + w / 2 + tr * 4; k = int(sc / 4)
                        if k >= len(p) - 1: break
                        q = p[k] + t[k] * (sc - k * 4); nx, nz = -t[k][1] * side, t[k][0] * side; sb = rng.uniform(4.2, 5.6) if size == "city" else rng.uniform(4.5, 8.5); o = hw + sb + d / 2; x, z = q[0] + nx * o, q[1] + nz * o
                        if not self.inside(x, z, 1.12): continue
                        yaw = yaw_of(-nx, -nz) + rng.normal(0, .8)
                        if self.put(name, x, z, yaw, gap=3.2, road=3.9, rise=2.7 if w < 20 else 3.4):
                            done = True; n += 1; self._yard(name, x, z, yaw, w, d, sb, ft, f); s = sc + w / 2 + rng.uniform(*c["gap"]) * (1.5 if name == "apartment" else 1); break
                    if not done: s += 7
        return n

    def _choose(self, f):
        r = self.rng.random(); size = self.s["size"]
        def pick(t):
            a = 0
            for n, w in t:
                a += w
                if r < a: return n
            return t[-1][0]
        if size == "city":
            if f < .38: return pick([("apartment", .30), ("shop", .20), ("house_d", .26), ("house_c", .24)])
            if f < .72: return pick([("apartment", .13), ("shop", .06), ("house_d", .24), ("house_c", .27), ("house_a", .16), ("house_b", .14)])
            return pick([("house_c", .22), ("house_d", .13), ("house_a", .33), ("house_b", .32)])
        if size == "town":
            if f < .4: return pick([("shop", .15), ("house_d", .27), ("house_c", .30), ("apartment", .06), ("house_a", .22)])
            return pick([("house_c", .19), ("house_d", .10), ("house_a", .32), ("house_b", .29), ("cottage", .10)])
        if size == "village": return pick([("house_a", .30), ("house_b", .28), ("cottage", .25), ("house_c", .13), ("house_d", .04)])
        return pick([("cottage", .55), ("house_b", .28), ("house_a", .17)])

    def _yard(self, name, x, z, yaw, w, d, sb, ft, f):
        """Fence, shed, garage and clutter around one house (local frame: v towards the street)."""
        rng = self.rng; size = self.s["size"]; P = lambda u, v: to_world(x, z, yaw, u, v)
        def add(nm, u, v, a=0, gap=.5, road=1.0, rise=1.9, pad=True):
            q = P(u, v); return self.put(nm, q[0], q[1], yaw + a, gap=gap, road=road, rise=rise, pad=pad)
        def tree(u, v, sp): self.trees.append((*P(u, v), sp))
        if name in ("shop", "apartment"):
            if rng.random() < .6: add("trash_bin", w / 2 + 1, d / 2 - .6)
            if rng.random() < .5: add("bench", -w / 4, d / 2 + 1.4)
            if name == "apartment":
                for u in (-8, 0, 8):
                    if rng.random() < .5: tree(u + rng.normal(0, 1), -d / 2 - rng.uniform(7.5, 11), "birch" if rng.random() < .6 else "oak")
                if rng.random() < .55: add("dumpster", w / 2 + 2.2, -d / 2 + 2, 90)
                if rng.random() < .6: self.parkslot(*P(rng.uniform(-8, 8), -d / 2 - 5), yaw + 90, "car")
            return
        side = 1 if rng.random() < .5 else -1; front = d / 2 + sb - 1.5; lw = w / 2 + rng.uniform(3.4, 6.5); rw = w / 2 + rng.uniform(3.4, 6.5); back = -d / 2 - rng.uniform(11, 21) * (.75 if size == "city" else 1.0 if size == "town" else 1.25)
        L = FOOT[ft][0]
        def run(u0, v0, u1, v1, gap=None):
            D = math.hypot(u1 - u0, v1 - v0); n = int(round(D / L)); a = math.degrees(math.atan2(v1 - v0, u1 - u0))
            for k in range(n):
                t = (k + .5) * L / D; u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
                if gap and abs(u - gap[0]) < gap[1] / 2 + L / 2 - .3: continue
                if t * D + L / 2 > D + .8 or rng.random() < .03: continue
                q = P(u, v); fw = FOOT[ft]
                if self.occ.hit(q[0], q[1], fw[0], fw[1], yaw + a, .25, SOLID & ~(1 << FENCE)) or self.occ.hit(q[0], q[1], fw[0] * .5, .1, yaw + a, .3, 1 << FENCE) or self.occ.road_gap(q[0], q[1], fw[0], fw[1], yaw + a, 2) < .9: continue
                self.put(ft, q[0], q[1], yaw + a)
        if rng.random() < .66:
            gu = side * (w / 2 + 1.9); run(-lw, front, rw, front, (gu, 4.2)); run(-lw, front, -lw, back); run(rw, front, rw, back)
            if rng.random() < .55: run(-lw, back, rw, back)
            if rng.random() < .3 and size in ("village", "hamlet"): add("gate_farm", gu, front, 0, gap=.05, road=.9)
        if rng.random() < .40: add("garage", side * (w / 2 + 4.0), rng.uniform(-3, 0), 0)
        if rng.random() < .55: add("shed", rng.choice([-1, 1]) * rng.uniform(1, w / 2 + 1), back + rng.uniform(2.2, 5), rng.choice([0, 90, -90]))
        if rng.random() < .55: add("wood_pile", rng.uniform(-w / 2, w / 2), -d / 2 - rng.uniform(.9, 1.4), 0, gap=.12)
        if rng.random() < .22: self.parkslot(*P(side * (w / 2 + 2.4), d / 2 + sb - 5.4), yaw, "car")
        for nm, pr in (("bench", .25), ("barrel", .25), ("wheelbarrow", .15), ("trash_bin", .3 if size in ("city", "town") else .08), ("table", .12), ("well", .10 if size in ("village", "hamlet") else 0), ("hay_square", .2 if size in ("village", "hamlet") else 0), ("wreck_car", .035), ("cinder_stack", .08)):
            if rng.random() < pr:
                for _ in range(4):
                    if add(nm, rng.uniform(-lw + 1.5, rw - 1.5), rng.uniform(back + 1.5, -d / 2 - 1.5) if nm != "bench" else d / 2 + 1.2, rng.choice([0, 90, 180, -90]) if nm != "bench" else 0, pad=False): break
        for _ in range(rng.integers(0, 5 if size != "city" else 3)): tree(rng.uniform(-lw + 1, rw - 1), rng.uniform(back + 1, -d / 2 - 7), "apple" if rng.random() < .72 else rng.choice(["birch", "oak", "bush_a"]))
        if rng.random() < .3: tree(rng.choice([-1, 1]) * (w / 2 + 2.2), d / 2 + sb * .5, "bush_b")

    def parkslot(self, x, z, yaw, cls):
        w, d = VEHICLE[cls]
        if self.occ.hit(x, z, w, d, yaw, .35) or self.occ.road_gap(x, z, w, d, yaw, 2) < .3: return False
        hs = [bil(self.P["hs"], *to_world(x, z, yaw, a * w / 2, b * d / 2)) for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
        if max(hs) - min(hs) > .7: return False
        self.occ.add(x, z, w, d, yaw, PARK); self.slots["park"].append((float(x), float(z), norm_yaw(yaw), cls)); self.pads.append((float(x), float(z), w, d, norm_yaw(yaw))); return True

    def prune(self):
        """Remove streets that nobody lives on: dead ends first, then loops the network can do without."""
        N = self.N; b = np.array([(x, z) for n, x, z, y in self.items if n in BUILDINGS] + [L.world(u, v) for s in self.sites for L in [s["layout"]] for n, u, v, a, dy in L.items if n in BUILDINGS]).reshape(-1, 2); gone = 0
        fronts = np.array([to_world(s["x"], s["z"], s["yaw"], 0, s["d"] / 2) for s in self.sites]).reshape(-1, 2)              # compounds need the street in front of their gate
        def lived(e):
            if "used" not in e:
                p = resample_line(e["pts"], 6.0); near = lambda q, r: (np.hypot(p[:, None, 0] - q[None, :, 0], p[:, None, 1] - q[None, :, 1]).min(0) < r).sum() if len(q) else 0
                e["used"] = bool(near(fronts, 13) > 0 or near(b, 34) >= max(1, line_len(p) / 90))
            return e["used"]
        def joined(k):
            """Are the ends of edge k still connected without it?"""
            adj = {}
            for q, e in enumerate(N.edges):
                if q != k: adj.setdefault(e["a"], []).append(e["b"]); adj.setdefault(e["b"], []).append(e["a"])
            seen = {N.edges[k]["a"]}; todo = [N.edges[k]["a"]]
            while todo:
                for v in adj.get(todo.pop(), ()):
                    if v == N.edges[k]["b"]: return True
                    if v not in seen: seen.add(v); todo.append(v)
            return False
        while True:
            deg = np.bincount([n for e in N.edges for n in (e["a"], e["b"])], minlength=len(N.nodes)); idle = [k for k, e in enumerate(N.edges) if e.get("tag") == "street" and e.get("town") == self.s["name"] and not lived(e)]
            hit = next((k for k in idle if min(deg[N.edges[k]["a"]], deg[N.edges[k]["b"]]) == 1), None)
            if hit is None: hit = next((k for k in sorted(idle, key=lambda k: -line_len(N.edges[k]["pts"])) if joined(k)), None)
            if hit is None: break
            del N.edges[hit]; N._cat = None; gone += 1
        for e in N.edges: e.pop("used", None)
        self.pruned = gone; return gone

    # ---------------------------------------------------------------- street furniture
    def furniture(self, rows):
        rng, size = self.rng, self.s["size"]
        for p, t, hw, e in rows:
            L = (len(p) - 1) * line_len(p[:2]); f = np.hypot(*(p[len(p) // 2] - (self.x, self.z))) / self.R
            if size in ("city", "town") or (size == "village" and e["type"] == "main"):
                s = rng.uniform(8, 20); side = 1 if rng.random() < .5 else -1
                while s < L - 5:
                    k = int(s / 4); nx, nz = -t[k][1] * side, t[k][0] * side; o = hw + 1.15; x, z = p[k][0] + nx * o, p[k][1] + nz * o; self.put("lamp_post", x, z, yaw_of(-nx, -nz), gap=.35, road=.7, rise=9); s += rng.uniform(33, 41) if size == "city" else rng.uniform(42, 56)
            if e["type"] == "main" and size != "hamlet" and rng.random() < .8:
                k = int(rng.uniform(.3, .7) * len(p)); side = rng.choice([-1, 1]); nx, nz = -t[k][1] * side, t[k][0] * side; o = hw + 2.0; self.put("bus_stop", p[k][0] + nx * o, p[k][1] + nz * o, yaw_of(-nx, -nz), gap=.6, road=.9, rise=1.2)
            if size == "city" and rng.random() < .5:
                for _ in range(2):
                    k = int(rng.uniform(.1, .9) * len(p)); side = rng.choice([-1, 1]); nx, nz = -t[k][1] * side, t[k][0] * side; o = hw + 1.9; a = yaw_of(t[k][0], t[k][1]); self.parkslot(p[k][0] + nx * o, p[k][1] + nz * o, a, "car")

    def finish_slots(self, rows):
        """Patrol loops along the streets, spawn points, a few guards and crates, the gate on the biggest road."""
        rng, S, size = self.rng, self.slots, self.s["size"]; n = dict(city=4, town=3, village=2, hamlet=1)[size]
        for _ in range(60):
            if len(S["patrol"]) >= n: break
            a0 = rng.uniform(0, 2 * math.pi); k = int(rng.integers(5, 9)); r = self.R * rng.uniform(.25, .8); loop = []
            for q in range(k):
                a = a0 + 2 * math.pi * q / k; x, z = self.x + math.cos(a) * r, self.z + math.sin(a) * r; e, v, dd = self.N.nearest(x, z); p = self.N.edges[e]["pts"][v]
                if math.hypot(p[0] - self.x, p[1] - self.z) < self.R * 1.1 and (not loop or min(math.hypot(p[0] - b[0], p[1] - b[1]) for b in loop) > 18): loop.append((float(p[0]), float(p[1])))
            if len(loop) >= 4: S["patrol"].append(loop)
        want = dict(city=12, town=8, village=5, hamlet=3)[size]
        for _ in range(900):
            if len(S["spawn"]) >= want: break
            p, t, hw, e = rows[rng.integers(len(rows))]; k = rng.integers(len(p)); side = rng.choice([-1, 1]); o = hw + rng.uniform(1.6, 14); x, z = p[k][0] - t[k][1] * side * o, p[k][1] + t[k][0] * side * o
            if self.occ.hit(x, z, 1, 1, 0, .5) or self.occ.road_gap(x, z) < .8 or min([math.hypot(x - a, z - b) for a, b in S["spawn"]] or [99]) < 30: continue
            S["spawn"].append((float(x), float(z)))
        gw = dict(city=10, town=6, village=3, hamlet=1)[size]
        for _ in range(900):
            if len(S["guard"]) >= gw: break
            p, t, hw, e = rows[rng.integers(len(rows))]; k = rng.integers(len(p)); side = rng.choice([-1, 1]); o = hw + rng.uniform(1.0, 2.2); x, z = p[k][0] - t[k][1] * side * o, p[k][1] + t[k][0] * side * o
            if self.occ.hit(x, z, .7, .7, 0, .3) or min([math.hypot(x - g[0], z - g[1]) for g in S["guard"]] or [99]) < 40: continue
            S["guard"].append((float(x), float(z), 0.0, norm_yaw(yaw_of(t[k][0], t[k][1]) + (180 if rng.random() < .5 else 0)), "ground"))
        lt = dict(city=["crate_medical", "crate_supply", "crate_medical", "crate_ammo"], town=["crate_medical", "crate_supply"], village=["crate_medical"], hamlet=["crate_supply"])[size]
        shops = [i for i in self.items if i[0] in ("shop", "office", "church", "house_a", "house_b", "cottage", "barn")]; rng.shuffle(shops)
        for typ in lt:
            for nm, x, z, yaw in shops:
                w, d, _ = FOOT[nm]; f = FOOT[typ]; q = to_world(x, z, float(yaw), w / 2 + .75, float(rng.uniform(-d / 3, 0)))
                if self.occ.hit(q[0], q[1], f[0], f[1], float(yaw) + 90, .06) or self.occ.road_gap(q[0], q[1]) < 1.5: continue
                self.occ.add(q[0], q[1], f[0], f[1], float(yaw) + 90, PROP); S["loot"].append((float(q[0]), float(q[1]), norm_yaw(float(yaw) + 90), typ)); break
        best = None
        for p, t, hw, e in rows:
            for q in (p[0], p[-1]):
                r = np.hypot(*(q - (self.x, self.z))); c = r + (400 if e["type"] == "main" else 150 if e.get("tag") != "street" else 0)
                if best is None or c > best[0]: best = (c, q)
        S["gate"] = (float(best[1][0]), float(best[1][1]))


# ---------------------------------------------------------------- hand-made civil compounds (local frame as in sites.py)
def c_church(L):
    L.put("church", 0, -4, 0); L.fence("wall_stone", [(-15, -20), (-15, 17), (15, 17), (15, -20), (-15, -20)], [(0, 17, 4)])
    for u in (-11.6, -9.2, 9.2, 11.6):
        for v in (-15, -10.6, -6.2, -1.8, 2.6): L.put("grave", u + L.rng.normal(0, .12), v + L.rng.normal(0, .15), L.rng.normal(0, 4), must=False) if L.rng.random() < .8 else None
    L.many("bench", [(-8.5, 12.4, -90), (8.5, 12.4, 90)], must=False); L.tr = [(-12.4, 9, "oak"), (12.4, 9.4, "birch"), (12.6, 14, "birch")]; L.yard = [(0, 12, 6, 12, 0)]

def c_office(L):
    L.put("office", 0, -5, 0); L.many("flagpole", [(-4, 6), (4, 6)]); L.many("bench", [(-8, 6, 0), (8, 6, 0)]); L.lamps((-10, 9, 0), (10, 9, 0)); L.park(12.4, -2, 0, "car"); L.park(15.8, -2, 0, "car"); L.put("trash_bin", 6, 7); L.tr = [(-13, 0, "birch"), (-13.4, 8, "birch"), (-13, -9, "oak")]; L.yard = [(0, 5, 24, 9, 0), (14, -3, 9, 8, 0)]

def c_estate(L):
    """Three panel blocks round a play yard."""
    L.put("apartment", -16, -17, 0); L.put("apartment", 16, -17, 0); L.put("apartment", -26, 7, -90); L.many("bench", [(-10, 4, 90), (-10, 9, 90), (4, 12, 180), (0, -2, 0)]); L.many("trash_bin", [(-10, 1), (8, 12)]); L.put("dumpster", 30, 8, 90); L.put("dumpster", 30, 11, 90)
    for k in range(4): L.park(12 + 3.4 * k, 14, 0, "car", must=False) if L.rng.random() < .55 else None
    L.lamps((-6, 14, 0), (26, 0, 90), (0, -8, 0)); L.put("table", 0, 5, 20); L.tr = [(-2, 8, "birch"), (4, 1, "oak"), (14, 2, "birch"), (-6, -4, "birch"), (22, 4, "birch")]; L.yard = [(0, 4, 26, 20, 0), (20, 13, 20, 9, 0)]

def c_factory(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.ring_fence("wall_concrete", -36, -34, 36, 33, [(0, 33, 7)]); L.put("factory_hall", -21 * m, -13, 0); L.put("chimney", -4 * m, -28); L.put("warehouse", 24 * m, -18, 0); L.put("silo", 3.0 * m, -25.4); L.put("silo", 10.2 * m, -25.4); L.put("water_tower", 28 * m, 4) if V % 3 == 0 else L.put("shed", 30 * m, 2, 90 * m)
    L.put("container", -8 * m, 22, 88); L.put("container_open", -8 * m, 25.4, 91); L.put("checkpoint_booth", 5.6 * m, 28, 90 * m); L.scatter(["pallet_stack", "pallet", "barrel", "cable_reel", "concrete_pipe", "cinder_stack", "crate_supply", "tyre_stack"], -34, 8, 34, 26, 16); L.scatter(["pallet_stack", "barrel", "concrete_pipe", "cinder_stack"], -4, -22, 14, 2, 7)
    L.park(17 * m, 24, 180, "truck", must=False); L.park(25 * m, 25, 180, "car", must=False); L.put("wreck_truck", -29 * m, 14, 25, must=False); L.lamps((-3, 30, 180), (0, 4, 0)); L.drive = [((0, 36), (0, 2)), ((0, 10), (24 * m, 4), (24 * m, -4))]; L.yard = [(0, 4, 66, 50, 0)]; L.tr = []

def c_depot(L):
    """Small trade yard: warehouses, containers, a yard to fight through."""
    V = L.s["var"]; m = 1 if V % 2 else -1; L.ring_fence("fence_chainlink", -24, -26, 24, 25, [(0, 25, 7)]); L.put("warehouse", -14 * m, -11, 0); L.put("warehouse", 6 * m, -11, 0) if V % 3 else L.put("garage", 8 * m, -20, 0); L.put("container", 19.4 * m, -16, 3); L.put("container", 19.4 * m, -8, -2)
    L.scatter(["pallet_stack", "pallet", "barrel", "crate_supply", "cable_reel", "cinder_stack"], -21, 5, 21, 20, 9); L.park(14 * m, 17, 180, "truck", must=False); L.drive = [((0, 28), (0, 6))]; L.yard = [(0, 8, 44, 30, 0)]; L.tr = []

def c_farm(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.put("barn", -14 * m, -10, -90 * m); L.put(("house_b", "cottage", "house_a")[V % 3], 11 * m, 7, 0); L.put("shed", 20 * m, -4, 90 * m); L.put("shed", 20 * m, -8.4, 90 * m, must=False)
    if V % 3 != 1: L.put("silo", -15 * m, 4)
    if V % 4 == 0: L.put("barn", 8 * m, -14.6, 0)
    else: L.many("hay_bale", [(6 * m, -18), (7.7 * m, -18), (9.4 * m, -18), (6.8 * m, -16.4), (8.5 * m, -16.4)])
    L.put("well", 2 * m, 6); L.put("wood_pile", 11 * m, 1.6, 0, must=False); L.many("hay_square", [(-3 * m, -16), (-3 * m, -15.2), (-1.8 * m, -15.6)], must=False); L.scatter(["barrel", "wheelbarrow", "pallet", "hay_square", "tyre_stack"], -6, -8, 6, 2, 5); L.park(1.5 * m, 12.55, 0, "truck" if V % 2 else "car", must=False)
    L.fence("fence_rail", [(-24, -24), (-24, 18), (24, 18), (24, -24), (-24, -24)], [(0, 18, 5.5)]); L.tr = [(18 * m, 13, "apple"), (20 * m, 9, "apple"), (18 * m, -15, "apple"), (20 * m, -19, "apple"), (15 * m, -20, "apple"), (-20 * m, 14, "oak")]; L.drive = [((0, 21), (0, -6))]; L.yard = [(0, -1, 26, 30, 0)]

def c_fuel(L):
    L.put("fuel_station", 0, -4, 0); L.put("shed", -10, -7, 0, must=False); L.many("barrel_red", [(9.6, -6), (9.6, -7)]); L.put("fuel_tank", 12.4, -4, 0); L.put("trash_bin", -8.4, 2); L.put("tyre_stack", -9.4, -2.6); L.park(-3, 6, 90, "car", must=False); L.lamps((-10, 7, 0), (10, 7, 0)); L.tr = []; L.paved = [(0, 5, 24, 8, 0)]; L.yard = [(0, 0, 26, 18, 0)]

def c_orchard(L):
    L.fence("fence_wood", [(-22, -18), (-22, 15), (22, 15), (22, -18), (-22, -18)], [(0, 15, 4)]); L.tr = [(u + L.rng.normal(0, .5), v + L.rng.normal(0, .5), "apple") for u in range(-18, 19, 6) for v in range(-15, 13, 6) if L.rng.random() < .93]; L.yard = []

def c_park(L):
    L.many("bench", [(-6, 0, -90), (6, 0, 90), (0, -6, 0), (0, 6, 180)]); L.put("flagpole", 0, 0); L.many("trash_bin", [(-6, 2), (6, -2)]); L.lamps((-9, -9, 45), (9, 9, 225)); L.tr = [(u, v, ("birch", "oak", "beech")[int(L.rng.integers(3))]) for u, v in ((-14, -10), (-14, 4), (-10, 11), (12, -12), (15, 0), (10, 12), (0, -13), (-15, -3))]; L.yard = [(0, 0, 11, 11, 0)]

def c_ruins(L):
    L.put("ruin_house", -7, 0, L.rng.normal(0, 6)); L.put("rubble_small", 6, -3, L.rng.normal(0, 14)); L.put("wreck_car", 3, 7, 60, must=False); L.tr = [(-13, -6, "bush_c"), (0, -8, "birch"), (12, 5, "bush_a")]


def build_town(s, P, N, occ, block, seed):
    """Streets first (they change the road graph); buildings follow once all roads are fixed."""
    T = Town(s, P, N, occ, block, seed); T.made = T.grow(); return T

def fill_town(T):
    rng, size = T.rng, T.s["size"]; rows = T.rows()
    if not rows: return T
    q = T.compound
    if size == "city":
        q(c_church, 32, 42, rows, (0, .42)); q(c_office, 36, 30, rows, (0, .35)); q(c_office, 36, 30, rows, (.1, .6)); q(c_park, 38, 30, rows, (0, .5))
        for _ in range(3): q(c_estate, 68, 48, rows, (.15, .95), rise=3.8)
        for _ in range(3): q(c_factory, 76, 72, rows, (.55, 1.15), rise=3.8, tries=700)
        for _ in range(3): q(c_depot, 52, 56, rows, (.5, 1.15), tries=500)
        for _ in range(2): q(c_fuel, 30, 20, rows, (.3, 1.1), main_only=True)
        for _ in range(2): q(c_ruins, 28, 20, rows, (.3, 1.1))
        q(c_orchard, 48, 38, rows, (.7, 1.1)); target = 250
    elif size == "town":
        q(c_church, 32, 42, rows, (0, .7)); q(c_office, 36, 30, rows, (0, .55)); q(c_park, 38, 30, rows, (0, .7)); 
        if rng.random() < .75: q(c_estate, 68, 48, rows, (.2, 1.0), rise=3.8)
        q(c_factory if rng.random() < .6 else c_depot, 76, 72, rows, (.5, 1.3), rise=3.8, tries=700); q(c_depot, 52, 56, rows, (.5, 1.2)); q(c_fuel, 30, 20, rows, (.3, 1.2), main_only=True); q(c_farm, 52, 48, rows, (.6, 1.3)); q(c_orchard, 48, 38, rows, (.5, 1.2)); q(c_ruins, 28, 20, rows, (.3, 1.2)); target = 64
    elif size == "village":
        if rng.random() < .5: q(c_church, 32, 42, rows, (0, 1.0))
        for _ in range(int(rng.integers(1, 4))): q(c_farm, 52, 48, rows, (.4, 1.3), rise=3.8)
        q(c_orchard, 48, 38, rows, (.3, 1.2))
        if rng.random() < .5: q(c_ruins, 28, 20, rows, (.3, 1.2))
        if rng.random() < .35: q(c_depot, 52, 56, rows, (.5, 1.2))
        target = int(rng.integers(15, 24))
        for p, t, hw, e in rows[:1]:                              # one village shop
            for _ in range(40):
                k = rng.integers(2, len(p) - 2); sd = rng.choice([-1, 1]); nx, nz = -t[k][1] * sd, t[k][0] * sd; o = hw + 5.5 + 5
                if T.put("shop", p[k][0] + nx * o, p[k][1] + nz * o, yaw_of(-nx, -nz), gap=3, road=4, rise=2.4): break
    else:
        q(c_farm, 52, 48, rows, (0, 1.6), rise=4.2); target = int(rng.integers(4, 8))
        if rng.random() < .5: q(c_orchard, 48, 38, rows, (0, 1.5))
    T.count = T.houses(rows, target); T.prune(); return T

def furnish_town(T):
    rows = T.rows()
    if rows: T.furniture([r for r in rows if r[3]["type"] == "main"] if T.s["size"] == "village" else rows); T.finish_slots(rows)
    return T
