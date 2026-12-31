"""Road network: cost-based routing on the terrain, a splittable graph, junction clean-up and vertical grading."""
from common import *
from scipy import ndimage as ndi
from places import PR, PC, cell, pos

RR = 768; RC = SIZE / RR              # routing grid, 20 m
WIDTH = dict(main=8.0, side=5.6, track=3.6)
SMOOTH = dict(main=32.0, side=22.0, track=14.0)
# (comfortable grade, limit) used while routing
GRADE = dict(main=(.050, .074), side=(.058, .084), track=(.080, .125))

def rcell(x, z):
    return min(RR - 1, max(0, int((z + HALF) / RC))), min(RR - 1, max(0, int((x + HALF) / RC)))

_OFF = [(a, b) for a in range(-3, 4) for b in range(-3, 4) if (a or b) and math.gcd(abs(a), abs(b)) == 1]
_OX = np.array([o[0] for o in _OFF], np.int32); _OZ = np.array([o[1] for o in _OFF], np.int32)

@njit(cache=True)
def _route(h, mul, block, road, sj, si, goal, g0, gmax, cross, disc, ox, oz):
    """Dijkstra from one cell to the nearest goal cell. Returns the flat cell path (start..goal) or an empty array."""
    n = h.shape[0]; N = n * n; dist = np.full(N, 1e18, np.float32); par = np.full(N, -1, np.int32); done = np.zeros(N, np.uint8)
    hk = np.empty(N * 6, np.float32); hi = np.empty(N * 6, np.int32); m = 1; s = sj * n + si; hk[0] = 0; hi[0] = s; dist[s] = 0; end = -1
    while m > 0:
        c = hi[0]; m -= 1; v = hk[m]; w = hi[m]; p = 0
        while True:
            q = 2 * p + 1
            if q >= m: break
            if q + 1 < m and hk[q + 1] < hk[q]: q += 1
            if hk[q] >= v: break
            hk[p] = hk[q]; hi[p] = hi[q]; p = q
        hk[p] = v; hi[p] = w
        if done[c]: continue
        done[c] = 1; j = c // n; i = c - j * n
        if goal[j, i]: end = c; break
        h0 = h[j, i]
        for k in range(len(ox)):
            a = i + ox[k]; b = j + oz[k]
            if a < 0 or b < 0 or a >= n or b >= n or block[b, a]: continue
            e = b * n + a
            if done[e]: continue
            L = math.hypot(ox[k], oz[k]) * 20.0
            am = i + ox[k] // 2; bm = j + oz[k] // 2
            if block[bm, am]: continue
            if road[j, i] and road[b, a] and L < 45: co = L * disc
            else:
                g = abs(h[b, a] - h0) / L; hm = h[bm, am] - (h[b, a] + h0) * .5
                # side slope -> cut and fill
                gx = (h[b, min(a + 1, n - 1)] - h[b, max(a - 1, 0)]) / 40.0; gz = (h[min(b + 1, n - 1), a] - h[max(b - 1, 0), a]) / 40.0; sl = abs(gx * oz[k] - gz * ox[k]) * 20.0 / L
                co = L * (1 + .9 * (g / g0) ** 2 + (40 * (g - gmax) / gmax if g > gmax else 0.0) + cross * (sl / .30) ** 2) * mul[b, a] + abs(hm) * 6
                if road[b, a]: co = min(co, L * 1.3 + abs(h[b, a] - h0) * 6)
            nd = dist[c] + co
            if nd < dist[e] and m < N * 6 - 1:
                dist[e] = nd; par[e] = c; p = m; m += 1
                while p > 0:
                    q = (p - 1) >> 1
                    if hk[q] <= nd: break
                    hk[p] = hk[q]; hi[p] = hi[q]; p = q
                hk[p] = nd; hi[p] = e
    if end < 0: return np.empty(0, np.int32)
    k = 0; c = end
    while c >= 0: k += 1; c = par[c]
    out = np.empty(k, np.int32); c = end
    for t in range(k - 1, -1, -1): out[t] = c; c = par[c]
    return out


@njit(cache=True)
def _crossing(S, nodes):
    """First pair of segments that cross away from any node: (i, j, x, z)."""
    n = S.shape[0]
    for i in range(n):
        ax, az, bx, bz = S[i, 0], S[i, 1], S[i, 2], S[i, 3]
        for j in range(i + 1, n):
            if S[j, 4] == S[i, 4] and S[j, 5] - S[i, 5] < 2: continue
            cx, cz, dx, dz = S[j, 0], S[j, 1], S[j, 2], S[j, 3]
            if min(ax, bx) > max(cx, dx) or max(ax, bx) < min(cx, dx) or min(az, bz) > max(cz, dz) or max(az, bz) < min(cz, dz): continue
            ex, ez, fx, fz = bx - ax, bz - az, dx - cx, dz - cz; de = ex * fz - ez * fx
            if abs(de) < 1e-9: continue
            t = ((cx - ax) * fz - (cz - az) * fx) / de; u = ((cx - ax) * ez - (cz - az) * ex) / de
            if t < 0 or t > 1 or u < 0 or u > 1: continue
            x, z = ax + t * ex, az + t * ez; ok = True
            for k in range(nodes.shape[0]):
                if math.hypot(nodes[k, 0] - x, nodes[k, 1] - z) < 1.0: ok = False; break
            if ok: return np.array([float(i), float(j), x, z])
    return np.array([-1., -1., 0., 0.])

class Net:
    """Road graph. Edges keep dense point lists (about 10 m) and can be split anywhere."""
    def __init__(self, P):
        self.nodes = []; self.edges = []; self.P = P
        z = lambda a: ndi.zoom(a.astype(np.float32), RR / PR, order=1, grid_mode=True, mode="nearest")
        self.h = z(ndi.gaussian_filter(np.where(P["water"], np.minimum(P["h"], 0), P["h"]), 1.4)); self.block = z((P["dw"] < 24).astype(np.float32)) > .5
        self.wander = np.exp(.38 * noise_map(RR, 900, 3, .5, 300)).astype(np.float32)
        self.wet = np.where(z(P["dw"]) < 45, 1.6, 1.0).astype(np.float32); self.reserved = np.ones((RR, RR), np.float32); self.road = np.zeros((RR, RR), bool); self.near = np.ones((RR, RR), np.float32)
        self._cat = None; self.gates = []; self.gatezone = np.zeros((RR, RR), bool)

    def add_gate(self, x, z):
        """Gate nodes are never merged away or used as a junction by other roads."""
        self.gates.append((float(x), float(z))); a = axis(RR); X, Z = np.meshgrid(a, a); self.gatezone |= np.hypot(X - x, Z - z) < 45

    def is_gate(self, n):
        x, z = self.nodes[n]; return any(abs(x - a) + abs(z - b) < .6 for a, b in self.gates)

    def reserve(self, s, margin=16.0):
        """Keep roads out of a site's pad."""
        a = axis(RR); X, Z = np.meshgrid(a, a); u, v = to_local(s["x"], s["z"], s["yaw"], X, Z)
        self.block |= (np.abs(u) < s["w"] / 2 + margin) & (np.abs(v) < s["d"] / 2 + margin)

    # -- geometry queries
    def cat(self):
        if self._cat is None:
            if not self.edges: return np.zeros((0, 2)), np.zeros(0, int), np.zeros(0, int)
            self._cat = (np.concatenate([e["pts"] for e in self.edges]), np.concatenate([np.full(len(e["pts"]), k) for k, e in enumerate(self.edges)]),
                         np.concatenate([np.arange(len(e["pts"])) for e in self.edges]))
        return self._cat

    def nearest(self, x, z, types=None):
        """(edge, vertex, distance) of the closest road vertex."""
        p, e, v = self.cat()
        if not len(p): return None, None, 1e9
        d = np.hypot(p[:, 0] - x, p[:, 1] - z)
        if types is not None: d = np.where(np.array([self.edges[k]["type"] in types for k in range(len(self.edges))])[e], d, 1e9)
        k = d.argmin(); return int(e[k]), int(v[k]), float(d[k])

    def node(self, x, z):
        self.nodes.append([float(x), float(z)]); return len(self.nodes) - 1

    def split(self, e, v, snap=26.0):
        """Node at vertex v of edge e (an existing end node when close to it)."""
        E = self.edges[e]; p = E["pts"]
        la, lb = line_len(p[:v + 1]), line_len(p[v:])
        if la < snap and not self.is_gate(E["a"]): return E["a"]
        if lb < snap and not self.is_gate(E["b"]): return E["b"]
        if len(p) < 4: return E["b"] if self.is_gate(E["a"]) else E["a"]
        v = min(max(v, 1 if la > 9 else 2), len(p) - 2 if lb > 9 else len(p) - 3)
        n = self.node(*p[v]); F = dict(E, a=n, pts=p[v:].copy()); E["b"] = n; E["pts"] = p[:v + 1].copy(); self.edges.append(F); self._cat = None
        return n

    def attach(self, x, z, reach=1e9):
        e, v, d = self.nearest(x, z)
        return None if d > reach else self.split(e, v)

    def add(self, pts, typ, a=None, b=None, sigma=None, **kw):
        """Add an edge along pts; ends are nodes a/b (created if None)."""
        pts = np.asarray(pts, float).copy()
        if a is None: a = self.node(*pts[0])
        if b is None: b = self.node(*pts[-1])
        pts[0] = self.nodes[a]; pts[-1] = self.nodes[b]; q = smooth_line(pts, SMOOTH[typ] if sigma is None else sigma, 6.0); q = resample_line(q, 10.0)
        self.edges.append(dict(a=a, b=b, type=typ, width=kw.pop("width", WIDTH[typ]), pts=q, **kw)); self._cat = None
        self._paint(q); return len(self.edges) - 1

    def _paint(self, q):
        for x, z in resample_line(q, 8.0):
            j, i = rcell(x, z); self.road[j, i] = True
        a = ndi.distance_transform_edt(~self.road) * RC; self.near = np.where((a > 0) & (a < 70), 1.7, 1.0).astype(np.float32)

    # -- routing
    def route(self, src, dst, typ, reuse=.33, cross=.9, wander=1.0, **kw):
        """Route from src (x, z) to dst (x, z) or, with dst None, to the nearest road. Adds the new stretches as edges."""
        goal = np.zeros((RR, RR), bool)
        if dst is None: goal[:] = self.road & ~self.gatezone
        else: goal[rcell(*dst)] = True
        sj, si = rcell(*src); g0, gm = GRADE[typ]
        path = _route(self.h, (self.wander ** wander * self.wet * self.near * self.reserved).astype(np.float32), self.block, self.road, sj, si, goal, g0, gm, cross, reuse, _OX, _OZ)
        if len(path) == 0: return None
        xy = np.stack([(path % RR + .5) * RC - HALF, (path // RR + .5) * RC - HALF], 1); on = self.road[path // RR, path % RR].copy(); xy[0] = src
        if dst is not None: xy[-1] = dst
        # maximal off-road runs, each hooked to the road at both ends
        added = []; k = 0; n = len(path)
        while k < n:
            if on[k]: k += 1; continue
            s = k
            while k < n and not on[k]: k += 1
            run = xy[s:k]
            if len(run) < 2 and s > 0 and k < n: continue
            added.append((run, s > 0, k < n))
        out = []
        for run, ha, hb in added:
            r = self.link(run, typ, ha, hb, **kw)
            if r is not None: out.append(r)
        return out

    def link(self, run, typ, hook_a, hook_b, trim=None, **kw):
        """Add one new stretch; hooked ends are trimmed back so that they meet the existing road at a decent angle."""
        trim = trim or dict(main=44, side=34, track=26)[typ]; p = resample_line(run, 8.0) if len(run) > 1 else np.asarray(run, float)
        ref = self.cat()[0]; na = nb = None
        if len(ref):
            from scipy.spatial import cKDTree
            d = cKDTree(ref).query(p)[0]; lo, hi = 0, len(p)
            if hook_a:
                while lo < hi - 1 and d[lo] < trim: lo += 1
            if hook_b:
                while hi > lo + 1 and d[hi - 1] < trim: hi -= 1
            if lo >= hi - 1 and hook_a and hook_b: return None
            p = p[lo:hi]
        if hook_a: na = self.attach(*p[0]); p = np.vstack([self.nodes[na], p])
        elif len(self.nodes):
            d = np.hypot(*(np.array(self.nodes) - p[0]).T); k = d.argmin(); na = int(k) if d[k] < 22 else None
        if hook_b: nb = self.attach(*p[-1]); p = np.vstack([p, self.nodes[nb]])
        elif len(self.nodes):
            d = np.hypot(*(np.array(self.nodes) - p[-1]).T); k = d.argmin(); nb = int(k) if d[k] < 22 else None
        if len(p) < 2 or line_len(p) < 25 or (na is not None and na == nb and line_len(p) < 300): return None
        return self.add(p, typ, na, nb, **kw)

    # -- graph measures
    def dist_from(self, n):
        import heapq
        adj = {}
        for e in self.edges:
            L = line_len(e["pts"]); adj.setdefault(e["a"], []).append((e["b"], L)); adj.setdefault(e["b"], []).append((e["a"], L))
        D = {n: 0.0}; q = [(0.0, n)]
        while q:
            d, u = heapq.heappop(q)
            if d > D[u]: continue
            for v, L in adj.get(u, []):
                if d + L < D.get(v, 1e18): D[v] = d + L; heapq.heappush(q, (d + L, v))
        return D

    def drop_stubs(self, shortest=48.0):
        """Remove little dead ends left over from routing to a town centre."""
        while True:
            deg = np.bincount([n for e in self.edges for n in (e["a"], e["b"])], minlength=len(self.nodes))
            hit = [k for k, e in enumerate(self.edges) if not e.get("site") and min(deg[e["a"]], deg[e["b"]]) == 1 and max(deg[e["a"]], deg[e["b"]]) > 1 and line_len(e["pts"]) < shortest and np.abs(e["pts"]).max() < HALF - 60]
            if not hit: break
            del self.edges[hit[0]]
        self._cat = None; self.tidy()

    def relax(self, H, rounds=6):
        """Shift the lines sideways to where the ground meets the graded profile, so that roads hug the slopes instead of cutting through them.
        Stretches that still need deep cuts are routed again with stricter grades (hairpins)."""
        from stamp import profile
        Hs = ndi.gaussian_filter(H, 2.4); S = dict(main=17.0, side=13.0, track=9.0); free = np.zeros((RR, RR), bool); none = lambda x, z: None
        def pull(n, only=None):
            for it in range(n):
                profile(self, Hs, none, quiet=True, pre=True)
                for q, e in enumerate(self.edges):
                    p = e["pts"]; n_ = len(p)
                    if n_ < 7 or (only is not None and q not in only): continue
                    x, z = p[:, 0], p[:, 1]; g = np.stack([bil_many(Hs, x + 8, z) - bil_many(Hs, x - 8, z), bil_many(Hs, x, z + 8) - bil_many(Hs, x, z - 8)], 1) / 16.0; g2 = (g ** 2).sum(1); dev = e["y"] - bil_many(Hs, x, z)
                    m = g / np.maximum(g2, .0025)[:, None] * dev[:, None] * .7; q_ = np.hypot(m[:, 0], m[:, 1]); m *= (np.minimum(q_, 8.0) / np.maximum(q_, 1e-6))[:, None]; t = tangents(p); m -= (m * t).sum(1)[:, None] * t
                    k = np.minimum(np.arange(n_), np.arange(n_)[::-1]); m *= np.clip((k - 1) / 5, 0, 1)[:, None]; w = p + m
                    ok = np.array([not self.block[rcell(*a)] and abs(a[0]) < HALF and abs(a[1]) < HALF for a in w]); w = np.where(ok[:, None], w, p); w[0], w[-1] = p[0], p[-1]; e["pts"] = resample_line(smooth_line(w, S[e["type"]], 6.0), 10.0)
        def worst(e): return np.abs(e["y"] - bil_many(Hs, e["pts"][:, 0], e["pts"][:, 1])).max()
        pull(rounds); redo = set()
        for strict in (.72, .55):
            profile(self, Hs, none, quiet=True, pre=True); hit = [k for k, e in enumerate(self.edges) if worst(e) > 7.5 and line_len(e["pts"]) > 150]
            for k in hit:
                e = self.edges[k]; old = e["pts"]; s = np.r_[0, np.cumsum(np.hypot(*np.diff(old, axis=0).T))]; i0 = int(np.searchsorted(s, 27)) if self.is_gate(e["a"]) else 0; i1 = len(old) - 1 - (int(np.searchsorted(s[-1] - s[::-1], 27)) if self.is_gate(e["b"]) else 0)      # the straight lead out of a gate stays
                if i1 - i0 < 6: continue
                a, b = old[i0], old[i1]; goal = np.zeros((RR, RR), bool); goal[rcell(*b)] = True; g0, gm = GRADE[e["type"]]; bl = self.block.copy()
                for q in (a, b): bl[rcell(*q)] = False
                f = _route(self.h, (self.wet * self.near ** .3).astype(np.float32), bl, free, *rcell(*a), goal, g0 * strict, gm * strict, 1.4, 1.0, _OX, _OZ)
                if len(f) < 4: continue
                xy = np.stack([(f % RR + .5) * RC - HALF, (f // RR + .5) * RC - HALF], 1); xy[0], xy[-1] = a, b
                if line_len(xy) > 2.6 * line_len(old) + 150: continue
                e["pts"] = resample_line(smooth_line(np.vstack([old[:i0], xy, old[i1 + 1:]]), SMOOTH[e["type"]] * .55, 6.0), 10.0); redo.add(k)
            if hit: pull(5, set(hit) | redo)
        self._cat = None; profile(self, Hs, none, quiet=False, pre=True)

    def planarize(self):
        """Give every crossing of two roads a junction node."""
        made = 0
        while made < 60:
            S = np.concatenate([np.column_stack([e["pts"][:-1], e["pts"][1:], np.full(len(e["pts"]) - 1, k), np.arange(len(e["pts"]) - 1)]) for k, e in enumerate(self.edges)]); nd = np.array(self.nodes); q = _crossing(S, nd)
            if q[0] < 0: break
            a, b = S[int(q[0])], S[int(q[1])]; x, z = q[2], q[3]; n = self.node(x, z); made += 1; ka, va, kb, vb = int(a[4]), int(a[5]), int(b[4]), int(b[5])
            for k, v in sorted(((ka, va), (kb, vb)), reverse=True):
                E = self.edges[k]; p = E["pts"]; F = dict(E, a=n, pts=np.vstack([[x, z], p[v + 1:]])); E["b"] = n; E["pts"] = np.vstack([p[:v + 1], [x, z]]); self.edges.append(F)
            # points right next to the new node are dropped to keep the spacing sane
            for E in self.edges:
                p = E["pts"]
                if len(p) > 3 and n in (E["a"], E["b"]):
                    i = 1 if E["a"] == n else len(p) - 2
                    if np.hypot(*(p[i] - (x, z))) < 5: E["pts"] = np.delete(p, i, 0)
        self._cat = None; return made

    def unhug(self, reach=19.0, run=55.0):
        """Tracks and side roads that leave a junction almost parallel to another road are hooked up further along instead."""
        from scipy.spatial import cKDTree
        made = 0
        for k in range(len(self.edges)):
            if self.edges[k]["type"] == "main" or self.edges[k].get("tag") == "street": continue
            for end in ("a", "b"):
                e = self.edges[k]; p = e["pts"] if end == "a" else e["pts"][::-1]
                if self.is_gate(e[end]) or len(p) < 8: continue
                oth = [q for q in range(len(self.edges)) if q != k]; ref = np.concatenate([resample_line(self.edges[q]["pts"], 3.0) for q in oth]); own = np.concatenate([np.full(len(resample_line(self.edges[q]["pts"], 3.0)), q) for q in oth])
                d, w = cKDTree(ref).query(p); far = np.flatnonzero(d > reach)
                if not len(far) or line_len(p[:far[0] + 1]) < run: continue
                i = far[0]; q = int(own[w[i]]); E = self.edges[q]; v = int(np.hypot(*(E["pts"] - ref[w[i]]).T).argmin()); n = self.split(q, v, snap=14.0); e = self.edges[k]; x = np.array(self.nodes[n]); j = i
                while j < len(p) - 4 and np.hypot(*(p[j] - x)) < 26: j += 1
                new = np.vstack([x, p[j:]]); s = resample_line(new, 5.0); m = min(len(s), 16); s[:m] = smooth_line(s[:m], 9.0, 5.0)[:m] if len(smooth_line(s[:m], 9.0, 5.0)) == m else s[:m]; s = resample_line(s, 10.0); e["pts"] = s if end == "a" else s[::-1]; e[end] = n; made += 1; self._cat = None
        self.tidy(); return made

    def collapse(self, shortest=14.0):
        """Junctions right next to each other become one."""
        made = 0
        while True:
            hit = next((k for k, e in enumerate(self.edges) if line_len(e["pts"]) < shortest and not (self.is_gate(e["a"]) and self.is_gate(e["b"]))), None)
            if hit is None: break
            e = self.edges.pop(hit); a, b = (e["b"], e["a"]) if self.is_gate(e["b"]) else (e["a"], e["b"]); made += 1
            if a == b: continue
            for E in self.edges:
                for end, i in (("a", 0), ("b", -1)):
                    if E[end] == b: p = E["pts"].copy(); p[i] = self.nodes[a]; E[end] = a; E["pts"] = resample_line(p, 10.0)
            self.edges = [E for E in self.edges if E["a"] != E["b"] or line_len(E["pts"]) > 120]
        self._cat = None; self.tidy(); return made

    def respace(self, lo=8.2, hi=14.0):
        """Even vertex spacing after all the splitting and joining (the contract wants 8 to 25 m)."""
        n = 0
        for e in self.edges:
            d = np.hypot(*np.diff(e["pts"], axis=0).T)
            if d.min() < lo or d.max() > hi: e["pts"] = resample_line(e["pts"], 10.0); n += 1
        self._cat = None; return n

    def round_corners(self, limit=36.0, sigma=10.0):
        """Streets get a decent curve where two of them were joined end to end."""
        n = 0
        for e in self.edges:
            p = e["pts"]
            if e.get("tag") != "street" or len(p) < 6: continue
            v = np.diff(p, axis=0); a = np.arctan2(v[:, 1], v[:, 0]); t = np.degrees(np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi)); hit = [i + 1 for i in np.flatnonzero(t > limit) if 2 <= i + 1 <= len(p) - 3]
            if not hit: continue
            s = np.r_[0, np.cumsum(np.hypot(*v.T))]; q = resample_line(p, 2.0); g = smooth_line(p, sigma, 2.0); u = np.linspace(0, s[-1], len(q)); w = np.max([1 - smoothstep(24, 44, np.abs(u - s[i])) for i in hit], axis=0)[:, None]; e["pts"] = resample_line(q + (g[:len(q)] - q) * w, 10.0); n += len(hit)
        self._cat = None; return n

    def tidy(self):
        """Drop unused nodes, merge pass-through nodes of equal type."""
        while True:
            deg = {}
            for k, e in enumerate(self.edges): deg.setdefault(e["a"], []).append(k); deg.setdefault(e["b"], []).append(k)
            hit = None
            for n, l in deg.items():
                if len(l) == 2 and l[0] != l[1] and n not in getattr(self, "keep", ()) and not self.is_gate(n):
                    A, B = self.edges[l[0]], self.edges[l[1]]
                    if A["type"] == B["type"] and A["width"] == B["width"] and A.get("tag") == B.get("tag"): hit = (n, l); break
            if not hit: break
            n, (x, y) = hit; A, B = self.edges[x], self.edges[y]
            pa = A["pts"] if A["b"] == n else A["pts"][::-1]; a = A["a"] if A["b"] == n else A["b"]; pb = B["pts"] if B["a"] == n else B["pts"][::-1]; b = B["b"] if B["a"] == n else B["a"]
            if a == b: 
                self.keep = set(getattr(self, "keep", set())) | {n}; continue
            q = np.vstack([pa, pb[1:]])
            A.update(a=a, b=b, pts=q); del self.edges[y]
        used = sorted({e["a"] for e in self.edges} | {e["b"] for e in self.edges}); m = {o: k for k, o in enumerate(used)}; self.nodes = [self.nodes[o] for o in used]
        for e in self.edges: e["a"], e["b"] = m[e["a"]], m[e["b"]]
        self.keep = set(); self._cat = None


def trunk_roads(P, T, avoid=()):
    """Main roads through the cities and towns, then side roads to villages and hamlets, then links that close loops."""
    N = Net(P)
    for a in avoid: N.reserve(a)
    at = {s["name"]: (s["x"], s["z"]) for s in T}; h = P["h"]
    def edge_pt(x, z, span=1300):
        """Best place to leave the map near (x, z)."""
        best = None
        for t in np.arange(-span, span + 1, 60):
            a, b = (x, z + t) if abs(x) > HALF - 50 else (x + t, z)
            if abs(a) > HALF or abs(b) > HALF: continue
            j, i = cell(a, b)
            c = P["st"][j, i] * 900 + h[j, i] * 1.2 + abs(t) * .15 + (P["dw"][j, i] < 60) * 900
            if best is None or c < best[0]: best = (c, a, b)
        a, b = best[1:]; return (max(-HALF + 12, min(HALF - 12, a)), max(-HALF + 12, min(HALF - 12, b)))
    W, Nn = -HALF, -HALF
    ex = dict(west_valley=edge_pt(W, 1700, 700), west=edge_pt(W, -3500), northwest=edge_pt(W, -7100, 500), north=edge_pt(-100, Nn), northeast=edge_pt(5000, Nn))
    routes = [("Gloopograd", (-1500, 5230), (-1980, 5700), (-2850, 5480), (-3700, 5080), "Wobblovka"), ("Wobblovka", (-6600, 4500), (-6650, 3300), "Bloopsk", ex["west_valley"]), ("Gloopograd", (1600, 2200), "Bulbino"),
              ("Gloopograd", "Blobensk"), ("Bulbino", "Squishinsk"), ("Blobensk", "Zhelegorsk"), ("Squishinsk", "Pudgorod"), ("Pudgorod", ex["north"]), ("Squishinsk", "Splodnaya"),
              ("Splodnaya", ex["northeast"]), ("Wobblovka", "Plopovo"), ("Plopovo", ex["west"]), ("Zhelegorsk", ex["northwest"]), ("Blobensk", "Squishinsk"), ("Plopovo", "Blobensk")]
    g = lambda q: at[q] if isinstance(q, str) else q
    for r in routes:
        for a, b in zip(r[:-1], r[1:]):
            lateral = r in (("Blobensk", "Squishinsk"), ("Plopovo", "Blobensk"))
            if N.route(g(a), g(b), "main", cross=.25 if (r[0] == "Gloopograd" and len(r) > 3) else .9, reuse=.72 if lateral else .33) is None: log("no main route", a, b)
    for a, b in (("Gloopograd", (2350, 5480)), ((2350, 5480), (3180, 4520)), ((3180, 4520), "Bulbino")):          # old coast road round the southern cape
        if N.route(g(a), g(b), "side", cross=.25, reuse=.95) is None: log("no cape road", a, b)
    # short main stubs into a town centre become ordinary streets
    deg = np.bincount([n for e in N.edges for n in (e["a"], e["b"])], minlength=len(N.nodes))
    for e in N.edges:
        if e["type"] == "main" and line_len(e["pts"]) < 420 and (deg[e["a"]] == 1 or deg[e["b"]] == 1) and max(np.abs(e["pts"]).max(0)) < HALF - 80: e.update(type="side", width=6.4)
    N.exits = {k: v for k, v in ex.items()}
    order = [s for s in T if s["size"] == "village"] + [s for s in T if s["size"] == "hamlet"]
    for s in order:
        if N.nearest(s["x"], s["z"])[2] > 45: N.route((s["x"], s["z"]), None, "side" if s["size"] == "village" or hash01(int(s["x"]), int(s["z"]), 5) < .45 else "track")
    # loops
    for ratio, reach in ((2.1, 3900), (1.9, 3000)):
        for q, s in enumerate(T):
            n0 = N.attach(s["x"], s["z"]); D = N.dist_from(n0)
            for t in T[q + 1:]:
                d = math.hypot(s["x"] - t["x"], s["z"] - t["z"])
                if d > reach: continue
                e, v, dd = N.nearest(t["x"], t["z"]); E = N.edges[e]; L = min(D.get(E["a"], 1e9) + line_len(E["pts"][:v + 1]), D.get(E["b"], 1e9) + line_len(E["pts"][v:]))
                if L > ratio * d + 500:
                    N.route((s["x"], s["z"]), (t["x"], t["z"]), "side" if {s["size"], t["size"]} & {"town", "city"} or d < 2000 else "track", reuse=.5); D = N.dist_from(N.attach(s["x"], s["z"]))
    return N
