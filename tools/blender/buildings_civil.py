"""Civil buildings for Armoured Assault (docs/ASSET_SPEC.md section 6, "Civil").

    bpython tools/blender/buildings_civil.py house_a church        # build some (no args = all)
    bpython tools/blender/buildings_civil.py house_a --cut=2.4 --out=/tmp/x   # debugging: slice everything above z off

Blender axes: +X right, +Y front (main entrance), +Z up, metres, z = 0 is the ground.
`Bld` collects geometry in plain lists (fast) and keeps visuals, collision per class, doors, glass panes, markers and the
AI walk graph apart. Walls/floors are recorded first and emitted in `finish()`, when all junctions are known, so that the
vertex AO gets grid lines where rooms have corners. `finish()` also proves the walk graph (see `verify`).
"""
import sys, os, math, random, contextlib, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
import kit as k
from mathutils import Vector as V, Matrix
from mathutils.geometry import delaunay_2d_cdt
from mathutils.bvhtree import BVHTree

R = math.radians
V2 = lambda p: V((p[0], p[1]))
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "structures"))
OPT = {"cut": None, "out": None, "fast": False}

T = 0.30        # exterior wall thickness
TI = 0.13       # interior wall thickness
FL = 0.36       # ground floor level of ordinary houses (two 0.18 m risers)
DF = 0.06       # door frame thickness
DW = 1.20       # clear door width
DH = 2.20       # clear door height
DEEP = -1.2     # foundations go down to here

# ------------------------------------------------------------------ AO with per-plank / per-tile tint
_bake = k.bake_ao
def _bake_tinted(obs, **kw):
    _bake(obs, **kw)
    for o in obs:
        a = o.data.attributes.get("tint"); c = o.data.color_attributes.get("Color")
        if not a or not c: continue
        for i, d in enumerate(a.data):
            q = c.data[i].color; c.data[i].color = (max(0.0, min(1.0, q[0]*d.value)), q[1], q[2], 1.0)
        o.data.attributes.remove(o.data.attributes.get("tint"))
k.bake_ao = _bake_tinted

# ------------------------------------------------------------------ mesh accumulator
class Geo:
    """verts / faces / material name per face / tint per vert"""
    def __init__(s): s.v = []; s.f = []; s.m = []; s.t = []
    def add(s, vs, fs, mats, M, tint=1.0):
        b = len(s.v); flip = M.to_3x3().determinant() < 0
        s.v.extend([M @ V(p) for p in vs]); s.t.extend(tint if isinstance(tint, (list, tuple)) else [tint]*len(vs))
        one = mats is None or isinstance(mats, str)
        for i, f in enumerate(fs):
            q = [b+j for j in f]
            if flip: q.reverse()
            s.f.append(q); s.m.append(mats if one else mats[i])
    def tris(s): return sum(len(f)-2 for f in s.f)
    def obj(s, name, origin=(0, 0, 0), parent=None):
        me = bpy.data.meshes.new(name); o = V(origin); me.from_pydata([p-o for p in s.v], [], s.f)
        names = list(dict.fromkeys(m for m in s.m if m))
        for n in names: me.materials.append(k.mat(n))
        if names: me.polygons.foreach_set("material_index", [names.index(m) for m in s.m])
        if names:
            a = me.attributes.new("tint", 'FLOAT', 'POINT'); a.data.foreach_set("value", s.t)
        if me.validate(): print("[civil] warning: degenerate faces removed in", name)
        me.update(); ob = bpy.data.objects.new(name, me); ob.location = o
        bpy.context.scene.collection.objects.link(ob)
        if parent: k.attach(ob, parent)
        return ob

def orient(vs, fs, c=None):
    """Make the faces of a convex solid point outwards."""
    c = V(c) if c is not None else sum((V(p) for p in vs), V())/len(vs); out = []
    for f in fs:
        p = [V(vs[i]) for i in f]; n = V()
        for i in range(1, len(p)-1): n += (p[i]-p[0]).cross(p[i+1]-p[0])
        out.append(list(f) if n.dot(sum(p, V())/len(p)-c) >= 0 else list(reversed(f)))
    return out

BOX_F = {"l": (0, 3, 7, 4), "r": (1, 5, 6, 2), "b": (0, 4, 5, 1), "f": (2, 6, 7, 3), "d": (0, 1, 2, 3), "u": (4, 7, 6, 5)}
BOX_F = {a: tuple(reversed(f)) for a, f in BOX_F.items()}
def corners(x0, x1, y0, y1, z0, z1):
    return [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]

def rects(u0, u1, w0, w1, holes):
    """Cover the rectangle minus the holes with few rectangles."""
    us = sorted({u0, u1} | {min(max(h[i], u0), u1) for h in holes for i in (0, 1)}); ws = sorted({w0, w1} | {min(max(h[i], w0), w1) for h in holes for i in (2, 3)})
    live = {}; out = []
    for j in range(len(ws)-1):
        wm = (ws[j]+ws[j+1])/2; runs = []; i = 0
        while i < len(us)-1:
            um = (us[i]+us[i+1])/2
            if any(h[0] < um < h[1] and h[2] < wm < h[3] for h in holes): i += 1; continue
            a = us[i]
            while i < len(us)-1 and not any(h[0] < (us[i]+us[i+1])/2 < h[1] and h[2] < wm < h[3] for h in holes): i += 1
            runs.append((a, us[i]))
        for r in list(live):
            if r not in runs: out.append((*r, live.pop(r), ws[j]))
        for r in runs: live.setdefault(r, ws[j])
    return out+[(*r, w, w1) for r, w in live.items()]

def divide(marks, step):
    """Split the intervals between marks into roughly `step` long pieces."""
    m = sorted(set(round(x, 4) for x in marks)); out = [m[0]]
    for a, b in zip(m, m[1:]):
        n = max(1, round((b-a)/step)); out += [a+(b-a)*i/n for i in range(1, n+1)]
    return out

def minus(a, b, holes):
    """Interval a..b minus [(c, d), ...]."""
    out = [(a, b)]
    for c, d in holes: out = [q for x, y in out for q in ((x, min(y, c)), (max(x, d), y)) if q[1]-q[0] > 1e-4]
    return out

# ------------------------------------------------------------------ openings
def win(c, w=1.0, h=1.36, sill=0.9, style="village", **kw): return dict(kind="win", c=c, w=w, z0=sill, z1=sill+h, style=style, **kw)
def blind(c, w=1.0, h=1.36, sill=0.9, style="plain", **kw): return dict(kind="blind", c=c, w=w, z0=sill, z1=sill+h, style=style, **kw)
def door(c, id=None, style="plank", swing="in", w=DW, h=DH, **kw): return dict(kind="door", c=c, id=id, w=w+2*DF, z0=-0.02, z1=h+DF, cw=w, ch=h, style=style, swing=swing, **kw)
def gap(c, w, h, z0=-0.02, id=None, **kw): return dict(kind="gap", c=c, w=w, z0=z0, z1=h, id=id, **kw)

SIDE = {"F": (0, 1), "B": (180, -1), "R": (-90, -1), "L": (90, 1)}   # side: (yaw of the outward normal, sign of the wall axis)
AX = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # (u, n, w) -> (x, y, z) for slabs: n is up

class Bld:
    def __init__(s, name, ao=1.2, seed=3, g=0.35):
        k.reset(); s.name = name; s.ao = ao; s.rnd = random.Random(seed); s.g_line = g
        s.root = k.empty(name); s.body = Geo(); s.geo = s.body; s.col = {}; s.M = Matrix.Identity(4); s.tint = 1.0
        s.parts = []; s.marks = []; s.count = {}; s.nodes = {}; s.links = []; s.doors = []; s.jobs = []; s.slabs = []; s.panels = []; s.tally = {}; s.wave = 0.25; s.tile = 1.5; s.rib = 0.62; s.tol = 0.09; s.lite = False     # roof detail sizes, AO tolerance, lite = furniture without handles and legs

    # --- frames
    @contextlib.contextmanager
    def at(s, x=0.0, y=0.0, z=0.0, yaw=0.0, pitch=0.0, roll=0.0, flipx=False):
        old = s.M; m = old @ Matrix.Translation((x, y, z))
        if yaw: m = m @ Matrix.Rotation(R(yaw), 4, 'Z')
        if pitch: m = m @ Matrix.Rotation(R(pitch), 4, 'X')
        if roll: m = m @ Matrix.Rotation(R(roll), 4, 'Y')
        if flipx: m = m @ Matrix.Diagonal((-1, 1, 1, 1))
        s.M = m
        try: yield s
        finally: s.M = old
    @contextlib.contextmanager
    def side(s, side, pos):
        """Wall frame: x along the wall (left to right seen from outside is -x), y = outward normal, z up."""
        yaw, _ = SIDE[side]
        with s.at(*((0, pos) if side in "FB" else (pos, 0)), 0, yaw): yield s
    @contextlib.contextmanager
    def into(s, geo):
        old = s.geo; s.geo = geo
        try: yield geo
        finally: s.geo = old
    @contextlib.contextmanager
    def shade(s, t):
        old = s.tint; s.tint = t
        try: yield
        finally: s.tint = old
    def rt(s, a=0.7, b=1.0): return s.rnd.uniform(a, b)

    # --- raw geometry
    def raw(s, vs, fs, mat, cls=None, tint=None):
        if mat: s.geo.add(vs, fs, mat, s.M, s.tint if tint is None else tint)
        if cls: s.col.setdefault(cls, Geo()).add(vs, fs, None, s.M)
    def quad(s, pts, mat, n, cls=None, tint=None):
        """Polygon facing the hint direction n."""
        p = [V(q) for q in pts]; m = V()
        for i in range(1, len(p)-1): m += (p[i]-p[0]).cross(p[i+1]-p[0])
        f = list(range(len(p)))
        s.raw(p, [f if m.dot(V(n)) >= 0 else f[::-1]], mat, cls, tint)
    def hexa(s, c, mat, cls=None, skip="", tint=None):
        fs = orient(c, [BOX_F[a] for a in "lrbfdu" if a not in skip], sum((V(p) for p in c), V())/8)
        if mat: s.raw(c, fs, mat, None, tint)
        if cls: s.raw(c, orient(c, list(BOX_F.values())), None, cls)
    def box(s, x0, x1, y0, y1, z0, z1, mat, cls=None, bev=0.0, skip="", tint=None):
        """Axis-aligned box. skip = hidden sides: l r (x) b f (y: back, front) d u (z)."""
        if x1 < x0: x0, x1 = x1, x0
        if y1 < y0: y0, y1 = y1, y0
        bev = min(bev, 0.45*min(x1-x0, y1-y0, z1-z0)); c = corners(x0, x1, y0, y1, z0, z1)
        if cls: s.raw(c, [BOX_F[a] for a in "lrbfdu"], None, cls)
        if not mat: return
        if bev <= 0: s.raw(c, [BOX_F[a] for a in "lrbfdu" if a not in skip], mat, None, tint); return
        X, Y, Z = (x0, x1), (y0, y1), (z0, z1); vs = []; I = {}
        for i, j, l in itertools.product((0, 1), repeat=3):
            a, b, d = X[i]+(1-2*i)*bev, Y[j]+(1-2*j)*bev, Z[l]+(1-2*l)*bev
            for ax, p in (("x", (X[i], b, d)), ("y", (a, Y[j], d)), ("z", (a, b, Z[l]))): I[i, j, l, ax] = len(vs); vs.append(p)
        ring = ((0, 0), (1, 0), (1, 1), (0, 1)); fs = []
        for a, ax, i in (("l", "x", 0), ("r", "x", 1), ("b", "y", 0), ("f", "y", 1), ("d", "z", 0), ("u", "z", 1)):
            if a in skip: continue
            fs.append([I[(i, p, q, ax) if ax == "x" else (p, i, q, ax) if ax == "y" else (p, q, i, ax)] for p, q in ring])
        gone = {("x", 0): "l", ("x", 1): "r", ("y", 0): "b", ("y", 1): "f", ("z", 0): "d", ("z", 1): "u"}; out = lambda ax, i: gone[ax, i] in skip
        for p, q in ring:
            if not (out("y", p) or out("z", q)): fs.append([I[0, p, q, "y"], I[1, p, q, "y"], I[1, p, q, "z"], I[0, p, q, "z"]])
            if not (out("x", p) or out("z", q)): fs.append([I[p, 0, q, "x"], I[p, 1, q, "x"], I[p, 1, q, "z"], I[p, 0, q, "z"]])
            if not (out("x", p) or out("y", q)): fs.append([I[p, q, 0, "x"], I[p, q, 1, "x"], I[p, q, 1, "y"], I[p, q, 0, "y"]])
        for i, j, l in itertools.product((0, 1), repeat=3):
            if not (out("x", i) or out("y", j) or out("z", l)): fs.append([I[i, j, l, "x"], I[i, j, l, "y"], I[i, j, l, "z"]])
        s.raw(vs, orient(vs, fs, ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)), mat, None, tint)
    def cbox(s, c, size, mat, cls=None, bev=0.0, skip="", tint=None):
        s.box(c[0]-size[0]/2, c[0]+size[0]/2, c[1]-size[1]/2, c[1]+size[1]/2, c[2]-size[2]/2, c[2]+size[2]/2, mat, cls, bev, skip, tint)
    def beam(s, p0, p1, w, h, mat, up=(0, 0, 1), cls=None, skip="", tint=None, w1=None, h1=None):
        """Box from p0 to p1; w across, h along `up`. skip letters: b/f = ends, l/r = sides, d/u = bottom/top."""
        p0, p1 = V(p0), V(p1); t = (p1-p0).normalized(); up = V(up)
        if abs(t.dot(up)) > 0.98: up = V((0, 1, 0)) if abs(t.y) < 0.9 else V((1, 0, 0))
        a = t.cross(up).normalized(); u = a.cross(t).normalized(); w1 = w if w1 is None else w1; h1 = h if h1 is None else h1
        c = [p+a*x*ww/2+u*z*hh/2 for z in (-1, 1) for p, x, ww, hh in ((p0, -1, w, h), (p0, 1, w, h), (p1, 1, w1, h1), (p1, -1, w1, h1))]
        s.hexa(c, mat, cls, skip, tint)
    def prism(s, pts, a0, a1, plane, mat, cls=None, caps="01", tint=None, sides=True):
        """Extrude polygon pts along the plane normal from a0 to a1. plane 'yz' (along x), 'xz' (along y), 'xy' (along z)."""
        to = {'yz': lambda p, q: (q, p[0], p[1]), 'xz': lambda p, q: (p[0], q, p[1]), 'xy': lambda p, q: (p[0], p[1], q)}[plane]
        area = sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(pts, pts[1:]+pts[:1])); pts = pts if area > 0 else pts[::-1]
        n = len(pts); vs = [to(p, a0) for p in pts]+[to(p, a1) for p in pts]; pos = plane != 'xz'   # ccw faces +normal for yz and xy, -y for xz
        lo = list(range(n)); hi = [n+i for i in range(n)]; full = [lo[::-1], hi] if pos else [lo, hi[::-1]]
        sd = [[i, (i+1) % n, n+(i+1) % n, n+i] if pos else [i, n+i, n+(i+1) % n, (i+1) % n] for i in range(n)]
        if cls: s.raw(vs, full+sd, None, cls)
        if mat: s.raw(vs, [full[int(c)] for c in caps]+(sd if sides else []), mat, None, tint)
    def ob(s, o, cls=None, tint=None):
        """Absorb a kit object into the current geometry."""
        bpy.context.view_layer.update(); W = o.matrix_world; me = o.data; ms = [m.name for m in me.materials] or [None]
        vs = [W @ v.co for v in me.vertices]; fs = [list(p.vertices) for p in me.polygons]
        s.raw(vs, fs, [ms[p.material_index] for p in me.polygons]); 
        if cls: s.raw(vs, fs, None, cls)
        bpy.data.objects.remove(o, do_unlink=True)
    def cyl(s, x, y, z0, z1, r, mat, seg=10, r2=None, cls=None, cap="u", cseg=None, tint=None, phase=0.5):
        r2 = r if r2 is None else r2
        def ring(n, rr, z): return [(x+rr*math.cos(2*math.pi*(i+phase)/n), y+rr*math.sin(2*math.pi*(i+phase)/n), z) for i in range(n)]
        def full(n, caps): return [[i, (i+1) % n, n+(i+1) % n, n+i] for i in range(n)]+([list(range(n))[::-1]] if "d" in caps else [])+([[n+i for i in range(n)]] if "u" in caps else [])
        if mat: s.raw(ring(seg, r, z0)+ring(seg, r2, z1), full(seg, cap), mat, None, tint)
        if cls: n = cseg or min(seg, 8); s.raw(ring(n, r, z0)+ring(n, r2, z1), full(n, "ud"), None, cls)
    def lathe(s, prof, x, y, z, mat, seg=12, a0=0.0, a1=360.0, tint=None, cls=None):
        """Revolve [(r, z), ...] (listed bottom to top on the outside) about a vertical axis."""
        full = abs(a1-a0-360) < 1e-3; n = seg if full else seg+1; vs = []; fs = []; ids = []
        for r, h in prof:
            if r < 1e-6: ids.append([len(vs)]*n); vs.append((x, y, z+h))
            else: ids.append(list(range(len(vs), len(vs)+n))); vs += [(x+r*math.cos(R(a0+(a1-a0)*i/seg)), y+r*math.sin(R(a0+(a1-a0)*i/seg)), z+h) for i in range(n)]
        for a, b in zip(ids, ids[1:]):
            for i in range(seg):
                j = (i+1) % n; q = [a[i], a[j], b[j], b[i]]; q = [p for e, p in enumerate(q) if p not in q[:e]]
                if len(q) > 2: fs.append(q)
        s.raw(vs, fs, mat, cls, tint)
    def mark(s, name, x, y, z, yaw=0.0):
        p = s.M @ V((x, y, z)); d = s.M.to_3x3() @ V((-math.sin(R(yaw)), math.cos(R(yaw)), 0)); s.marks.append((name, p, math.degrees(math.atan2(-d.x, d.y))))
    def num(s, kind): s.count[kind] = s.count.get(kind, 0)+1; return f"{kind}_{s.count[kind]}"
    def pos(s, x, y, z=FL, yaw=0.0, to=None):
        if to: yaw = math.degrees(math.atan2(-(to[0]-x), to[1]-y))
        s.mark(s.num("pos"), x, y, z, yaw)
    def loot(s, x, y, z, yaw=0.0): s.mark(s.num("loot"), x, y, z, yaw)
    def nav(s, id, x, y, z=FL, out=False):
        assert id not in s.nodes, id
        s.nodes[id] = (s.M @ V((x, y, z)), out); return id
    def path(s, *ids):
        """Links consecutive node ids."""
        for a, b in zip(ids, ids[1:]): s.links.append((a, b))

    # --- walls, floors
    def wall(s, side, pos, a0, a1, z0, z1, ops=(), mo="plaster", mi="plaster", t=T, fl=FL, cls="brick", ends=None, me=None, lines=True, skin=0.0):
        """Wall whose outer face lies at `pos`, spanning a0..a1 (world coordinate along the wall). ops = win()/door()/gap()/blind().
        Heights in ops are relative to the floor level fl; skin = thickness of cladding that will be put on the outer face. Returns the job (its holes and frame are useful for cladding)."""
        yaw, sg = SIDE[side]; u0, u1 = sorted((sg*a0, sg*a1)); ends = ("lr" if side in "FB" else "") if ends is None else ends
        with s.side(side, pos):
            holes = []; bl = []
            for o in ops:
                c = sg*o["c"]; h = (c-o["w"]/2, c+o["w"]/2, fl+o["z0"], fl+o["z1"])
                (bl if o["kind"] == "blind" else holes).append(h)
                if skin and o["kind"] != "gap": s._reveal(*h, 0, skin, (-1e9, 1e9, -1e9, 1e9), o.get("casing") or o.get("frame") or "wood_dark")   # hides the cut ends of the cladding
                with s.at(c, skin, fl):
                    if o["kind"] in ("win", "blind"): s.window(o, t+skin)
                    elif o["kind"] == "door": s.doorway(o, t+skin)
                    elif o.get("id"): s.nav(o["id"], 0, -t/2, 0)
            j = dict(M=s.M.copy(), u0=u0, u1=u1, z0=z0, z1=z1, t=t, holes=holes, blind=bl, mo=mo, mi=mi, me=me or mo or mi, cls=cls, ends=ends, lines=lines)
        s.jobs.append(j); return j
    def iwall(s, side, pos, a0, a1, z0, z1, ops=(), m="plaster", t=TI, **kw):
        """Interior wall centred on pos."""
        kw.setdefault("ends", ""); return s.wall(side, pos+(t/2 if side in "FR" else -t/2), a0, a1, z0, z1, ops, m, m, t, **kw)
    def slab(s, x0, x1, y0, y1, z0, z1, mt="wood_light", mb="plaster", cls="wood", holes=(), edge=None, sides="", lines=True, planks=None, step=0.34, joint="wood_dark"):
        """Floor / ceiling plate from z0 to z1. holes = (x0, x1, y0, y1). sides = visible outer edges (l r b f).
        planks = "x" / "y" / "xy": dark joints along that direction (xy = tiles)."""
        for ax in planks or "":
            a, c, e, f = (y0, y1, x0, x1) if ax == "x" else (x0, x1, y0, y1)
            for q in divide([a, c], step)[1:-1]:
                for i, j in minus(e, f, [(h[0], h[1]) if ax == "x" else (h[2], h[3]) for h in holes if (h[2] if ax == "x" else h[0]) < q < (h[3] if ax == "x" else h[1])]):
                    z = z1+0.003; w = 0.006; P = [(i, q-w, z), (j, q-w, z), (j, q+w, z), (i, q+w, z)]; s.quad(P if ax == "x" else [(b, a, c) for a, b, c in P], joint, (0, 0, 1), tint=0.5)
        s.slabs.append(dict(M=s.M.copy(), x0=x0, x1=x1, y0=y0, y1=y1, z0=z0, z1=z1, mt=mt, mb=mb, cls=cls, holes=list(holes), edge=edge or mb or mt, sides=sides, lines=lines))
    def _face(s, u0, u1, w0, w1, holes, ul, wl, n, sign, mat, gap=0.1):
        """Grid face in the (u, n, w) frame with extra lines."""
        def lines(a, b, hs, extra):
            must = sorted({a, b} | {min(max(x, a), b) for x in hs}); out = list(must)
            for e in sorted(extra):
                if a+0.10 < e < b-0.10 and all(abs(e-m) > gap for m in out): out.append(e)
            return sorted(out)
        us = lines(u0, u1, [x for h in holes for x in h[:2]], ul); ws = lines(w0, w1, [x for h in holes for x in h[2:4]], wl)
        hs = [(max(h[0], u0), min(h[1], u1), max(h[2], w0), min(h[3], w1)) for h in holes if h[0] < u1-1e-4 and h[1] > u0+1e-4 and h[2] < w1-1e-4 and h[3] > w0+1e-4]
        s.panels.append((s.M.copy(), us, ws, hs, n, sign, mat))
    def _refine(s):
        """Triangulates the wall and floor faces recorded by _face with as few vertices as the vertex AO needs: starts from the outline
        and adds the grid point with the largest AO error until the interpolation is good everywhere."""
        vs = list(s.body.v); fs = [list(f) for f in s.body.f]; keep = s.M
        for _, g, _ in s.parts: o = len(vs); vs += g.v; fs += [[o+i for i in f] for f in g.f]
        for M, us, ws, hs, n, sign, mat in s.panels:
            for a, b, c, d in rects(us[0], us[-1], ws[0], ws[-1], hs): o = len(vs); vs += [M @ V(p) for p in ((a, n, c), (b, n, c), (b, n, d), (a, n, d))]; fs.append([o, o+1, o+2, o+3])
        if not s.panels: return
        tree = BVHTree.FromPolygons(vs, fs); rnd = random.Random(3); dirs = []
        while len(dirs) < 24:
            d = V((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
            if 0.05 < d.length < 1: dirs.append(d.normalized())
        for M, us, ws, hs, n, sign, mat in s.panels:
            N = (M.to_3x3() @ V((0, sign, 0))).normalized(); D = [(d if d.dot(N) >= 0 else -d, abs(d.dot(N))) for d in dirs]; tot = sum(q for _, q in D)
            def ao(u, w):
                p = M @ V((u, n, w))+N*0.004; hit = 0.0
                for d, q in D:
                    h = tree.ray_cast(p, d, s.ao)
                    if h[0] is not None: hit += q*(1-h[3]/s.ao)
                    elif d.z < 0 and -p.z/d.z < s.ao: hit += q*0.6
                return 1-0.75*hit/tot
            inh = lambda u, w: any(h[0]+1e-4 < u < h[1]-1e-4 and h[2]+1e-4 < w < h[3]-1e-4 for h in hs)
            pts = []; ix = {}; A = []; con = []
            def pid(u, w):
                key = (round(u, 4), round(w, 4))
                if key not in ix: ix[key] = len(pts); pts.append((u, w)); A.append(ao(u, w))
                return ix[key]
            for a, b, c, d in [(us[0], us[-1], ws[0], ws[-1])]+hs:
                q = [pid(a, c), pid(b, c), pid(b, d), pid(a, d)]; con += [(q[i], q[(i+1) % 4]) for i in range(4)]
            cand = [(u, w) for u in us for w in ws if not inh(u, w) and (round(u, 4), round(w, 4)) not in ix]; CA = np.array([ao(*c) for c in cand]); CP = np.array(cand).reshape(-1, 2)
            while True:
                vo, _, fo, *_r = delaunay_2d_cdt([V2(p) for p in pts], con, [], 0, 1e-5)
                T = [f for f in fo if not inh(sum(vo[i].x for i in f)/3, sum(vo[i].y for i in f)/3)]
                if not len(cand) or not T: break
                vals = {(round(p[0], 4), round(p[1], 4)): v for p, v in zip(pts, A)}; av = np.array([vals.get((round(p.x, 4), round(p.y, 4)), 0.8) for p in vo])
                P = np.array([(p.x, p.y) for p in vo]); t = np.array(T); a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]; v0, v1 = b-a, c-a; den = v0[:, 0]*v1[:, 1]-v1[:, 0]*v0[:, 1]; den[np.abs(den) < 1e-9] = 1e9
                r = CP[:, None, :]-a[None]; w1 = (r[..., 0]*v1[:, 1]-v1[:, 0]*r[..., 1])/den; w2 = (v0[:, 0]*r[..., 1]-r[..., 0]*v0[:, 1])/den; w0 = 1-w1-w2
                m = np.minimum(np.minimum(w0, w1), w2); j = np.argmax(m, 1); i = np.arange(len(cand)); est = w0[i, j]*av[t[j, 0]]+w1[i, j]*av[t[j, 1]]+w2[i, j]*av[t[j, 2]]; e = np.abs(est-CA); q = int(np.argmax(e))
                if e[q] < (s.tol if n < 0 else min(s.tol, 0.12)): break
                ix[round(cand[q][0], 4), round(cand[q][1], 4)] = len(pts); pts.append(cand[q]); A.append(CA[q]); cand.pop(q); CA = np.delete(CA, q); CP = np.delete(CP, q, 0)
            s.M = M; s.raw([(p.x, n, p.y) for p in vo], [f[::-1] if sign > 0 else list(f) for f in T], mat)
        s.M = keep; s.panels = []
    def _shell(s, u0, u1, w0, w1, n0, n1, holes, cls):
        """Closed collision surface of a plate with holes (few triangles)."""
        for a, b, c, d in rects(u0, u1, w0, w1, holes):
            s.raw([(a, n1, c), (a, n1, d), (b, n1, d), (b, n1, c)], [(0, 1, 2, 3)], None, cls); s.raw([(a, n0, c), (b, n0, c), (b, n0, d), (a, n0, d)], [(0, 1, 2, 3)], None, cls)
        for a, b, c, d in holes: s._reveal(max(a, u0), min(b, u1), max(c, w0), min(d, w1), n0, n1, (u0, u1, w0, w1), None, cls)
        for e, spans in (("l", minus(w0, w1, [h[2:4] for h in holes if h[0] <= u0+1e-4])), ("r", minus(w0, w1, [h[2:4] for h in holes if h[1] >= u1-1e-4])),
                         ("d", minus(u0, u1, [h[:2] for h in holes if h[2] <= w0+1e-4])), ("u", minus(u0, u1, [h[:2] for h in holes if h[3] >= w1-1e-4]))):
            for a, b in spans:
                if e in "lr": u = u0 if e == "l" else u1; s.quad([(u, n0, a), (u, n1, a), (u, n1, b), (u, n0, b)], None, (-1 if e == "l" else 1, 0, 0), cls)
                else: w = w0 if e == "d" else w1; s.quad([(a, n0, w), (b, n0, w), (b, n1, w), (a, n1, w)], None, (0, 0, -1 if e == "d" else 1), cls)
    def _reveal(s, a, b, c, d, n0, n1, lim, mat, cls=None):
        u0, u1, w0, w1 = lim; a0, b0, c0, d0 = a, b, c, d; a, b, c, d = max(a, u0), min(b, u1), max(c, w0), min(d, w1)
        if a > u0+1e-4: s.quad([(a, n0, c), (a, n1, c), (a, n1, d), (a, n0, d)], mat, (1, 0, 0), cls)
        if b < u1-1e-4: s.quad([(b, n0, c), (b, n1, c), (b, n1, d), (b, n0, d)], mat, (-1, 0, 0), cls)
        if c > w0+1e-4: s.quad([(a, n0, c), (b, n0, c), (b, n1, c), (a, n1, c)], mat, (0, 0, 1), cls)
        if d < w1-1e-4: s.quad([(a, n0, d), (b, n0, d), (b, n1, d), (a, n1, d)], mat, (0, 0, -1), cls)
    def _local(s, a, b):
        """Bounds of job b in the frame of job/slab a."""
        P = [a["M"].inverted() @ (b["M"] @ V((u, n, w))) for u in (b["u0"], b["u1"]) for n in (-b["t"], 0) for w in (b["z0"], b["z1"])]
        return [(min(p[i] for p in P), max(p[i] for p in P)) for i in range(3)]
    def _emit(s):
        g = s.g_line; keep = s.M
        for a in s.jobs:
            s.M = a["M"]; bu = [a["u0"]+g, a["u1"]-g]; fu = list(bu) if a["t"] < 0.2 else []; wl = ([] if any(h[2] > a["z0"]+0.1 for h in a["holes"]) else [a["z0"]+g])+([] if a["holes"] else [a["z1"]-g]); t = a["t"]; lim = (a["u0"], a["u1"], a["z0"], a["z1"])
            for b in s.jobs:
                if b is a: continue
                (p0, p1), (n0, n1), (w0, w1) = s._local(a, b)
                if min(w1, a["z1"])-max(w0, a["z0"]) < 0.5 or p1 < a["u0"]-0.02 or p0 > a["u1"]+0.02: continue
                if abs(n0) < 0.05 and n1 > 0.3: fu += [p0-g, p0, p1, p1+g]
                if abs(n1+t) < 0.05 and n0 < -t-0.3: bu += [p0-g, p0, p1, p1+g]
            if not a["lines"]: fu = bu = wl = []
            hs = a["holes"]
            if a["mo"]: s._face(*lim, hs+a["blind"], fu, wl if a["mo"] == a["mi"] else [a["z1"]-g], 0.0, 1, a["mo"], 0.22)
            if a["mi"]: s._face(*lim, hs, bu, wl, -t, -1, a["mi"], 0.22)
            for h in hs:
                if a["mi"] and a["mo"] and a["mi"] != a["mo"] and a["me"] == a["mo"]: s._reveal(*h, -0.14, 0, lim, a["me"]); s._reveal(*h, -t, -0.14, lim, a["mi"])
                else: s._reveal(*h, -t, 0, lim, a["me"])
            for h in a["blind"]: s._reveal(*h, -0.13, 0, lim, a["me"])
            for e in a["ends"]:
                if e in "lr": u = a["u0"] if e == "l" else a["u1"]; s.quad([(u, -t, a["z0"]), (u, 0, a["z0"]), (u, 0, a["z1"]), (u, -t, a["z1"])], a["mo"] or a["me"], (-1 if e == "l" else 1, 0, 0))
                else:
                    w = a["z0"] if e == "d" else a["z1"]
                    for p, q in minus(a["u0"], a["u1"], [h[:2] for h in hs if (h[2] <= w+1e-4 if e == "d" else h[3] >= w-1e-4)]): s.quad([(p, -t, w), (q, -t, w), (q, 0, w), (p, 0, w)], a["me"], (0, 0, -1 if e == "d" else 1))
            if a["cls"]: s._shell(*lim, -t, 0, hs, a["cls"])
        for a in s.slabs:
            tx, ty, bx, by = [], [], [], []
            for b in s.jobs:
                (x0, x1), (y0, y1), (z0, z1) = s._local(a, b); on = abs(z0-a["z1"]) < 0.2; under = abs(z1-a["z0"]) < 0.2
                if x1 < a["x0"]-0.05 or x0 > a["x1"]+0.05 or y1 < a["y0"]-0.05 or y0 > a["y1"]+0.05 or not (on or under): continue
                if x1-x0 < y1-y0:
                    if on: tx += [x0-g, x0, x1, x1+g]
                    if under: bx += [x0, x1]
                else:
                    if on: ty += [y0-g, y0, y1, y1+g]
                    if under: by += [y0, y1]
            if not a["lines"]: tx = ty = bx = by = []
            s.M = a["M"] @ AX; lim = (a["x0"], a["x1"], a["y0"], a["y1"])
            if a["mt"]: s._face(*lim, a["holes"], tx, ty, a["z1"], 1, a["mt"])
            if a["mb"]: s._face(*lim, a["holes"], bx, by, a["z0"], -1, a["mb"])
            for h in a["holes"]: s._reveal(*h, a["z0"], a["z1"], lim, a["edge"])
            for e in a["sides"]:
                u = {"l": lim[0], "r": lim[1], "b": lim[2], "f": lim[3]}[e]
                if e in "lr": s.quad([(u, a["z0"], lim[2]), (u, a["z1"], lim[2]), (u, a["z1"], lim[3]), (u, a["z0"], lim[3])], a["edge"], (-1 if e == "l" else 1, 0, 0))
                else: s.quad([(lim[0], a["z0"], u), (lim[0], a["z1"], u), (lim[1], a["z1"], u), (lim[1], a["z0"], u)], a["edge"], (0, 0, -1 if e == "b" else 1))
            if a["cls"]: s._shell(*lim, a["z0"], a["z1"], a["holes"], a["cls"])
        s.M = keep; s.jobs_done = s.jobs; s.jobs = []; s.slabs = []
        s._refine()

    # --- joinery (frame: opening centre at x = 0, y = 0 outer wall face, z = 0 floor, +y outwards)
    def ring(s, x0, x1, z0, z1, f, y0, y1, mat, bottom=True, outer=False, fb=None):
        """Rectangular frame of member width f between y0 (inside) and y1 (outside). outer=True also draws its outer sides."""
        fb = f if fb is None else fb; zi = z0+fb if bottom else z0; a, b, c, d = x0+f, x1-f, zi, z1-f
        O = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]; N = [(a, c), (b, c), (b, d), (a, d)]; vs = []; fs = []
        for y in (y1, y0): vs += [(x, y, z) for x, z in O]+[(x, y, z) for x, z in N]
        for i in range(4):
            j = (i+1) % 4
            if i == 0 and not bottom: continue
            fs += [[i, 4+i, 4+j, j], [8+i, 8+j, 12+j, 12+i], [4+i, 12+i, 12+j, 4+j]]
            if outer: fs.append([i, j, 8+j, 8+i])
        s.raw(vs, fs, mat)
    def window(s, o, t):
        w, z0, z1, st = o["w"], o["z0"], o["z1"], o["style"]; x0, x1 = -w/2, w/2; h = z1-z0; real = o["kind"] == "win"
        fm = o.get("frame", "white"); cs = o.get("casing", "white"); yo = -0.10 if real else -0.05; f = o.get("f", 0.06 if st != "shop" else 0.05); d = 0.06
        if real: s.ring(x0, x1, z0, z1, f, yo-d, yo, fm)
        else:
            for i, q in enumerate(((x0, x1, z0, z0+f), (x0, x1, z1-f, z1), (x0, x0+f, z0+f, z1-f), (x1-f, x1, z0+f, z1-f))): s.quad([(q[0], yo, q[2]), (q[1], yo, q[2]), (q[1], yo, q[3]), (q[0], yo, q[3])], fm, (0, 1, 0))
        bars = {"village": [("v", 0.0), ("h", 0.66)], "plain": [("v", 0.0)], "wide": [("v", -0.18*w), ("v", 0.18*w)], "shop": [], "bath": [], "tall": [("v", 0.0), ("h", 0.72), ("h", 0.36)],
                "grid": [("v", -w/6), ("v", w/6), ("h", 0.34), ("h", 0.67)], "ind": [("v", x) for x in divide((x0, x1), 0.6)[1:-1]]+[("h", z) for z in (0.25, 0.5, 0.75)]}[st]
        for a, q in bars:
            b = 0.022 if st in ("village", "grid", "ind", "tall") else 0.032
            if not real: P = (q-b, q+b, z0+f, z1-f) if a == "v" else (x0+f, x1-f, z0+h*q-b, z0+h*q+b); s.quad([(P[0], yo-0.01, P[2]), (P[1], yo-0.01, P[2]), (P[1], yo-0.01, P[3]), (P[0], yo-0.01, P[3])], fm, (0, 1, 0))
            elif a == "v": s.box(q-b, q+b, yo-d+0.01, yo-0.008, z0+f, z1-f, fm, skip="du")
            else: zz = z0+h*q; s.box(x0+f, x1-f, yo-d+0.012, yo-0.012, zz-b, zz+b, fm, skip="lr")
        if real:
            g = Geo()
            with s.into(g): s.box(x0+f*0.6, x1-f*0.6, yo-d/2-0.007, yo-d/2+0.007, z0+f*0.6, z1-f*0.6, "glass", skip="lrud")
            s.parts.append((s.num("glass"), g, s.M @ V((0, yo-d/2, (z0+z1)/2))))
            if o.get("board", True): s.box(x0-0.05, x1+0.05, -t-0.13, -t+0.12, z0-0.035, z0+0.012, o.get("sillin", "white"), skip="f")
            if o.get("fire", True): s.mark(s.num("win"), 0, -t-0.6, 0, 0)
        else:
            s.quad([(x0, -0.128, z0), (x1, -0.128, z0), (x1, -0.128, z1), (x0, -0.128, z1)], o.get("back", "black"), (0, 1, 0))
            s.quad([(x0+f, yo-d/2, z0+f), (x1-f, yo-d/2, z0+f), (x1-f, yo-d/2, z1-f), (x0+f, yo-d/2, z1-f)], "glass", (0, 1, 0))
            cu = o.get("curtain")
            if cu:
                for sx in (-1, 1): s.quad([(sx*x1, -0.122, z0), (sx*(x1-w*0.30), -0.122, z0), (sx*(x1-w*0.18), -0.122, z1), (sx*x1, -0.122, z1)], cu, (0, 1, 0))
        # sill, casing, shutters
        sm = o.get("sillout", "white" if st == "village" else "concrete")
        if sm: s.hexa([(x0-0.09, yo-0.01, z0-0.05), (x1+0.09, yo-0.01, z0-0.05), (x1+0.09, 0.10, z0-0.06), (x0-0.09, 0.10, z0-0.06), (x0-0.09, yo-0.01, z0+0.02), (x1+0.09, yo-0.01, z0+0.02), (x1+0.09, 0.10, z0-0.012), (x0-0.09, 0.10, z0-0.012)], sm, skip="b")
        if st == "village" and cs:
            c = 0.11; s.ring(x0-c, x1+c, z0-0.06, z1+c, c, 0.0, 0.035, cs, bottom=False, outer=True)
            s.box(x0-c-0.05, x1+c+0.05, 0.0, 0.09, z1+c, z1+c+0.055, cs, skip="b"); o.get("ped", True) and s.prism([(x0-c-0.01, z1+c+0.055), (x1+c+0.01, z1+c+0.055), (0, z1+c+0.055+0.17)], 0.0, 0.045, 'xz', cs, caps="1")
            s.box(x0-c, x1+c, 0.0, 0.03, z0-0.06-0.13, z0-0.06, cs, skip="bu")
        sh = o.get("shutter")
        if sh:
            c = 0.11 if (st == "village" and cs) else 0.02
            for sx in (-1, 1):
                sw = w/2+0.02; a = sx*(x1+c+0.01); b = a+sx*sw; y = 0.03; tl = 0.05
                P = [(a, y, z0-0.02), (b, y+tl, z0-0.02), (b, y+tl+0.035, z0-0.02), (a, y+0.035, z0-0.02)]; P += [(p[0], p[1], z1+0.02) for p in P]; s.hexa(P, sh, tint=s.rt(0.85, 1))
                X = lambda q: a+(b-a)*q; Y = lambda q: y+0.035+tl*q+0.005
                for q0, q1 in ((0.07, 0.40), (0.48, 0.93)): za, zb = z0+h*q0, z0+h*q1; s.quad([(X(0.14), Y(0.14), za), (X(0.86), Y(0.86), za), (X(0.86), Y(0.86), zb), (X(0.14), Y(0.14), zb)], sh, (0, 1, 0), tint=0.45)
        if o.get("flowers"): s.flowerbox(0, 0.10, z0-0.10, w*0.95)
    def flowerbox(s, x, y, z, w):
        s.box(x-w/2, x+w/2, y-0.02, y+0.20, z-0.16, z+0.04, "wood", skip="b", bev=0.012)
        for i in range(5):
            q = x-w/2+w*(i+0.5)/5+s.rnd.uniform(-.02, .02); r = s.rnd.uniform(0.09, 0.13); s.lathe([(r*0.7, -0.04), (r, r*0.3), (0, r*0.9)], q, y+0.09, z+0.05, "leaf", 5, tint=s.rt(0.7, 1))
            for _ in range(2): s.cbox((q+s.rnd.uniform(-r, r)*0.7, y+0.09+s.rnd.uniform(0.0, r)*0.9, z+0.08+s.rnd.uniform(0.3, 0.8)*r), (0.055, 0.055, 0.055), s.rnd.choice(("red", "yellow", "white")), skip="d")
    def leaf(s, w, h, style, mat, th=0.05):
        """Door leaf in the frame: hinge edge x = 0, extends +x by w, y from -th (0 = side it opens to), z from 0."""
        s.box(0, w, -th, 0, 0.012, h, mat if style != "glazed" else mat, bev=0.006 if style == "metal" else 0.0) if style != "glazed" else None
        both = ((0.0, 1), (-th, -1))
        if style == "plank":
            for y, q in both:
                for i in range(6):
                    a, b = w*i/6+0.006, w*(i+1)/6-0.006; s.quad([(a, y+q*0.008, 0.03), (b, y+q*0.008, 0.03), (b, y+q*0.008, h-0.02), (a, y+q*0.008, h-0.02)], mat, (0, q, 0), tint=s.rt(0.75, 1))
            for z in (0.28, 1.05, h-0.30): s.box(0.04, w-0.04, 0.006, 0.036, z-0.07, z+0.07, mat, skip="b", tint=0.8)
            s.beam((0.12, 0.02, 0.36), (w-0.12, 0.02, 0.98), 0.03, 0.12, mat, tint=0.8); s.beam((0.12, 0.02, 1.13), (w-0.12, 0.02, h-0.38), 0.03, 0.12, mat, tint=0.8)
            for z in (0.28, h-0.30): s.box(0.0, w*0.55, -th-0.02, -th, z-0.03, z+0.03, "metal_dark", skip="f")
        elif style in ("panel", "flush"):
            for y, q in both:
                for a, b, c, d in (((0.13, 0.47, 0.16, 0.88), (0.53, 0.87, 0.16, 0.88), (0.13, 0.47, 1.04, 2.0), (0.53, 0.87, 1.04, 2.0)) if style == "panel" else ()):
                    for e, g, t in ((0.0, 0.003, 0.35), (0.028, 0.007, 1.0)): s.quad([(w*a+e, y+q*g, c+e), (w*b-e, y+q*g, c+e), (w*b-e, y+q*g, d-e), (w*a+e, y+q*g, d-e)], mat, (0, q, 0), tint=t)
        elif style == "metal":
            for y, q in both:
                for z in (0.35, 1.05, h-0.35): s.box(0.05, w-0.05, *sorted((y, y+q*0.018)), z-0.035, z+0.035, mat, skip="b" if q > 0 else "f")
        elif style == "glazed":
            for a, b, c, d in ((0, 0.14, 0.012, h), (w-0.14, w, 0.012, h), (0.14, w-0.14, 0.012, 0.75), (0.14, w-0.14, h-0.16, h), (0.14, w-0.14, 1.30, 1.38)): s.box(a, b, -th, 0, c, d, mat)
            s.box(0.12, w-0.12, -th/2-0.006, -th/2+0.006, 0.72, h-0.14, "glass", skip="lrud")
        for y, q in both:   # plate + lever
            s.quad([(w-0.13, y+q*0.009, 0.92), (w-0.06, y+q*0.009, 0.92), (w-0.06, y+q*0.009, 1.16), (w-0.13, y+q*0.009, 1.16)], "metal_worn", (0, q, 0)); s.box(w-0.21, w-0.08, *sorted((y+q*0.012, y+q*0.06)), 1.03, 1.065, "metal", skip="b" if q > 0 else "f")
    def doorway(s, o, t):
        w, h = o["cw"], o["ch"]; fm = o.get("frame", "white"); X = w/2+DF
        # lining and architraves
        s.ring(-X, X, -0.02, h+DF, DF, -t-0.012, 0.012, fm, bottom=False)
        c = 0.10; hz = h+DF-0.02
        for y, q in ((0.0, 1), (-t, -1)):
            if not o.get("arch", True): break
            d = y+q*0.022
            for sx in (-1, 1): i, u = sx*(X-0.02), sx*(X-0.02+c); s.raw([(i, d, 0), (u, d, 0), (u, d, hz), (i, d, hz), (u, y, 0), (u, y, hz)], [f if q*sx < 0 else f[::-1] for f in ((0, 1, 2, 3), (1, 4, 5, 2))], fm)
            d = y+q*0.03; s.raw([(-X-c, d, hz), (X+c, d, hz), (X+c, d, hz+c+0.02), (-X-c, d, hz+c+0.02), (-X-c, y, hz), (X+c, y, hz), (X+c, y, hz+c+0.02), (-X-c, y, hz+c+0.02)], [f if q < 0 else f[::-1] for f in ((0, 1, 2, 3), (1, 0, 4, 5), (3, 2, 6, 7))], fm)
        s.box(-X, X, -t-0.01, 0.01, -0.03, 0.012, o.get("thresh", "wood_dark"), skip="lrd")
        if o.get("id"):
            s.nav(o["id"], 0, -t/2, 0)
            if o.get("ext"):
                d = o.get("reach", 1.5); s.nav("out_"+o["id"], 0, d, -o.get("drop", FL), out=True); s.path("out_"+o["id"], o["id"])
        if o.get("leaf", True):
            C = s.M.copy(); sw = 1 if o["swing"] == "out" else -1; n = (C.to_3x3() @ V((0, sw, 0))).normalized(); v = V((n.y, -n.x, 0))    # leaf direction so that +95 deg about +Z opens towards n
            pivot = C @ V((0, 0.0 if sw > 0 else -t, 0))-v*(w/2-0.004)+n*0.0; F = Matrix(((v.x, n.x, 0, pivot.x), (v.y, n.y, 0, pivot.y), (0, 0, 1, pivot.z), (0, 0, 0, 1)))
            g = Geo(); keep = s.M; s.M = F
            with s.into(g): s.leaf(w-0.008, h-0.008, o["style"], o.get("mat", "wood"))
            s.M = keep; name = s.num("door"); s.parts.append((name, g, pivot)); s.doors.append((name, pivot, v, n, w))
    def stoop(s, w, depth, fl=FL, mat="concrete", rise=0.18, going=0.30, x=0.0, rails=None, cls="concrete", sides=False):
        """Landing + steps in front of a door (door frame, z = 0 is the floor). Steps continue below ground for sloping terrain."""
        s.box(x-w/2, x+w/2, 0, depth, DEEP-fl, 0, mat, cls, 0.02, "db"); n = int(math.ceil(fl/rise))+2; y = depth
        for i in range(1, n+1): s.box(x-w/2, x+w/2, y, y+going, -i*rise-0.35, -i*rise, mat, None, 0.015 if i < 3 else 0, "db"); y += going
        s.prism([(depth, 0), (y, -n*rise), (y, -n*rise-0.6), (depth, -n*rise-0.6)], x-w/2, x+w/2, 'yz', None, cls)
        if rails:
            for sx in (-1, 1): s.rail([(x+sx*(w/2-0.05), 0.05, 0), (x+sx*(w/2-0.05), depth-0.05, 0), (x+sx*(w/2-0.05), depth+going*(fl/rise), -fl)], mat=rails)
    def rail(s, pts, h=0.95, mat="wood", post=0.07, step=1.2, mid=True, cls="wood", bal=False, top=None):
        """Railing along floor points: posts, handrail, mid rail (all solid; thin so bullets mostly pass)."""
        pts = [V(p) for p in pts]; done = set()
        for a, b in zip(pts, pts[1:]):
            L = (b-a).length; n = max(1, round(L/step))
            for i in range(n+1):
                p = a.lerp(b, i/n); key = tuple(round(c, 2) for c in p)
                if key in done: continue
                done.add(key); s.box(p.x-post/2, p.x+post/2, p.y-post/2, p.y+post/2, p.z-0.05, p.z+h, mat, cls, skip="d")
            u = V((0, 0, 1)); s.beam(a+u*h, b+u*h, 0.09 if top is None else top, 0.055, mat, cls=cls)
            if mid: s.beam(a+u*h*0.5, b+u*h*0.5, 0.035, 0.08, mat, cls=cls)
            if bal:
                n = max(1, round(L/(0.16 if bal is True else bal)))
                for i in range(1, n): p = a.lerp(b, i/n); s.beam(p+u*0.06, p+u*h, 0.03, 0.03, mat, skip="bf")
    def flight(s, x, y, z0, z1, yaw, w, n, going=0.28, mat="wood", cls="wood", style="solid", side=None, ids=None, under=None, rails="", rmat=None, rstep=1.2):
        """Straight stairs: n risers from z0 to z1 climbing towards local +y; (x, y) = centre of the first riser. Collision is a ramp
        through the nosings. ids = (bottom, top) creates and links the walk nodes 0.45 m before / after. Returns the run length."""
        r = (z1-z0)/n; run = (n-1)*going; side = side or mat; slope = r/going
        assert r <= 0.2001 and going >= 0.2599, (r, going)
        with s.at(x, y, z0, yaw):
            H = z1-z0
            if style == "solid":
                vs = []; fs = []; ms = []
                for i in range(n):
                    y0, z = i*going, i*r; yy = y0+going
                    s.quad([(-w/2, y0, z), (w/2, y0, z), (w/2, y0, z+r), (-w/2, y0, z+r)], mat, (0, -1, 0), tint=0.85)
                    if i < n-1:
                        s.quad([(-w/2, y0-0.02, z+r), (w/2, y0-0.02, z+r), (w/2, yy, z+r), (-w/2, yy, z+r)], mat, (0, 0, 1), tint=s.rt(0.85, 1))
                        lo = lambda q: max(0.0, q*slope-0.22) if under is None else 0.0
                        for sx in (-1, 1): s.quad([(sx*w/2, y0, lo(y0)), (sx*w/2, yy, lo(yy)), (sx*w/2, yy, z+r), (sx*w/2, y0, z+r)], side, (sx, 0, 0))
                if under is None:
                    y0 = 0.22/slope; s.quad([(-w/2, y0, 0), (w/2, y0, 0), (w/2, run, H-0.22-r), (-w/2, run, H-0.22-r)], side, (0, 1, -1))
            else:
                for sx in (-1, 1): s.beam((sx*(w/2-0.03), -0.02, r*0.2), (sx*(w/2-0.03), run+0.02, H-r*0.8), 0.06, 0.26, side)
                for i in range(n-1): s.box(-w/2+0.05, w/2-0.05, i*going-0.03, (i+1)*going+0.01, (i+1)*r-0.05, (i+1)*r, mat, tint=s.rt(0.8, 1))
            low = [(run, H-0.24), (0.24/slope-going, 0)] if under is None else [(run, 0)]
            s.prism([(-going, 0), (run, H)]+low, -w/2, w/2, 'yz', None, cls)
            for e in rails: q = (-1 if e == "l" else 1)*(w/2-0.04); s.rail([(q, 0.04, r), (q, run, H)], mat=rmat or side, cls="wood", step=rstep)
            if ids: s.nav(ids[0], 0, -going-0.40, 0); s.nav(ids[1], 0, run+0.40, H); s.path(*ids)
        return run

    # --- cladding (use inside `with b.side(...)`: x along the wall, y outwards)
    def boards(s, u0, u1, w0, w1, holes=(), w=0.22, mat="wood", d=0.025, top=None, jit=0.014, tint=(0.62, 1.0), lip=False, marks=()):
        """Vertical planks. top(u) replaces w1 for gables."""
        us = divide([u0, u1]+[min(max(x, u0), u1) for h in holes for x in h[:2]]+list(marks), w); f = top or (lambda u: w1)
        for a, b in zip(us, us[1:]):
            if b-a < 0.02: continue
            y = d+s.rnd.uniform(0, jit); t = s.rt(*tint); a2, b2 = a+0.006, b-0.006; m = (a+b)/2; cuts = [h[2:4] for h in holes if h[0] < m < h[1]]
            for c, e in minus(w0, max(f(a2), f(b2), w0+0.001), cuts):
                za, zb = (min(e, f(a2)), min(e, f(b2)))
                if max(za, zb)-c < 0.02: continue
                za, zb = max(za, c), max(zb, c); s.raw([(a2, y, c), (a2, y, za), (b2, y, zb), (b2, y, c)]+([(a2, 0, c), (b2, 0, c)] if lip else []), [(0, 1, 2, 3)]+([(0, 3, 5, 4)] if lip else []), mat, None, t)
    def siding(s, u0, u1, w0, w1, holes=(), h=0.2, mat="wood", d=0.03, tint=(0.72, 1.0), piece=3.0):
        """Horizontal lap boards."""
        ws = divide([w0, w1]+[min(max(x, w0), w1) for q in holes for x in q[2:4]], h)
        for a, b in zip(ws, ws[1:]):
            m = (a+b)/2
            for c, e in minus(u0, u1, [q[:2] for q in holes if q[2] < m < q[3]]):
                n = max(1, round((e-c)/piece)); x = [c]+sorted(c+(e-c)*(i+s.rnd.uniform(-.25, .25))/n for i in range(1, n))+[e]
                for p, q in zip(x, x[1:]): t = s.rt(*tint); s.raw([(p, d, a), (p, 0.006, b), (q, 0.006, b), (q, d, a), (p, 0, a), (q, 0, a)], [(0, 1, 2, 3), (0, 3, 5, 4)], mat, None, t)
    def stones(s, u0, u1, w0, w1, holes=(), size=(0.7, 0.36), mat="stone", d=0.05, tint=(0.6, 1.0), gap=0.014, skipf=0.0):
        """Chamfered blocks set into a wall face."""
        ws = divide([w0, w1], size[1])
        for a, b in zip(ws, ws[1:]):
            for c, e in minus(u0, u1, [h[:2] for h in holes if h[2] < (a+b)/2 < h[3]]):
                n = max(1, round((e-c)/size[0])); cut = [s.rnd.uniform(-.22, .22) if 0 < i < n else 0 for i in range(n+1)]
                for i in range(n):
                    if s.rnd.random() < skipf: continue
                    p, q = c+(e-c)*(i+cut[i])/n+gap, c+(e-c)*(i+1+cut[i+1])/n-gap; y = d+s.rnd.uniform(-.012, .012); g = min(0.035, (q-p)*0.2); za, zb = a+gap, b-gap
                    vs = [(p, 0, za), (q, 0, za), (q, 0, zb), (p, 0, zb), (p+g, y, za+g), (q-g, y, za+g), (q-g, y, zb-g), (p+g, y, zb-g)]
                    s.raw(vs, [(4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], mat, None, s.rt(*tint))
    def bricks(s, u0, u1, w0, w1, n=20, mat="brick", holes=(), size=(0.26, 0.085), d=0.014, tint=(0.55, 1.0)):
        """Scattered proud bricks: reads as brickwork without a texture."""
        for _ in range(n):
            u = s.rnd.uniform(u0, u1-size[0]); r = int(s.rnd.uniform(0, (w1-w0)/size[1])); w = w0+r*size[1]; u = round(u/(size[0]/2))*(size[0]/2)
            if u < u0 or u+size[0] > u1 or w+size[1] > w1 or any(h[0]-0.02 < u+size[0] and u < h[1]+0.02 and h[2]-0.02 < w+size[1] and w < h[3]+0.02 for h in holes): continue
            s.raw([(u+0.006, d, w+0.006), (u+0.006, d, w+size[1]-0.006), (u+size[0]-0.006, d, w+size[1]-0.006), (u+size[0]-0.006, d, w+0.006)], [(0, 1, 2, 3)], mat, None, s.rt(*tint))
    def bare(s, u, w, su, sw, mat="brick", bed="concrete"):
        """Patch where the plaster has come off."""
        m = 12; ph = s.rnd.uniform(0, 6); f = lambda a: 0.86+0.13*math.sin(2*a+ph)+0.10*math.sin(5*a+2*ph); P = lambda q: [(u+su/2*q*f(2*math.pi*i/m)*math.cos(2*math.pi*i/m), w+sw/2*q*f(2*math.pi*i/m)*math.sin(2*math.pi*i/m)) for i in range(m)]
        s.quad([(x, 0.006, z) for x, z in P(1.0)], bed, (0, 1, 0), tint=0.55); bh, bw = 0.085, 0.27; j = 0; z = math.ceil((w-sw/2)/bh)*bh
        inside = lambda x, z: math.hypot((x-u)/(su/2), (z-w)/(sw/2)) < f(math.atan2((z-w)/sw, (x-u)/su))-0.04
        while z+bh < w+sw/2*1.1:
            x = u-su/2-bw*(0.5 if j % 2 else 0.0)
            while x < u+su/2:
                a, b = x+0.007, x+bw-0.007; mz = z+bh/2
                while a < b-0.05 and not inside(a, mz): a += 0.03
                while b > a+0.05 and not inside(b, mz): b -= 0.03
                if b-a > 0.07: s.raw([(a, 0.014, z+0.006), (a, 0.014, z+bh-0.006), (b, 0.014, z+bh-0.006), (b, 0.014, z+0.006)], [(0, 1, 2, 3)], mat, None, s.rt(0.55, 1.0))
                x += bw
            z += bh; j += 1

    # --- roofs
    def slope(s, P, lo, hi, L, n, style, mat, th=0.10, under="wood_dark", cls="wood", rows=None, inner=True):
        """One roof plane. P(u, t) = point on the rafter plane (t: 0 eave .. 1 ridge), lo(t)/hi(t) = u range, L = slope length, n = normal."""
        n = V(n).normalized(); rnd = s.rnd.uniform; A, B, C, D = P(lo(0), 0), P(hi(0), 0), P(hi(1), 1), P(lo(1), 1); tri = (C-D).length < 1e-3
        H = lambda u, t, h: P(u, t)+n*h
        if under: s.quad([A, B, C] if tri else [A, B, C, D], under, -n)
        c = [A, B, C, D]; q = n*(th+0.02)
        if cls:
            if tri: vs = [A, B, C, A+q, B+q, C+q]; s.raw(vs, orient(vs, [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]), None, cls)
            else: s.hexa(c+[p+q for p in c], None, cls)
        along = (B-A).normalized()
        if style == "tile":
            N = rows or max(2, round(L/0.36))
            for i in range(N):
                t0, t1 = i/N, min(1.0, (i+1.12)/N); m = max(1, round((hi(t0)-lo(t0))/s.tile)); vs = []; tn = []
                for j in range(m+1):
                    f = j/m; e = 0 if j in (0, m) else 1; q0 = lo(t0)+(hi(t0)-lo(t0))*f+e*rnd(-.12, .12); q1 = lo(t1)+(hi(t1)-lo(t1))*f; h = th+0.05+e*rnd(-.008, .010); tt = max(0.0, t0+e*rnd(-.02, .02)/N)
                    vs += [H(q0, tt, th-0.005), H(q0, tt, h), H(q1, t1, th+0.008)]; x = rnd(0.78, 1.0); tn += [0.55, x, x*0.92]
                fs = [f for j in range(m) for f in ((3*j+1, 3*j+4, 3*j+5, 3*j+2), (3*j, 3*j+3, 3*j+4, 3*j+1))]; s._facing(vs, fs, n, mat, tn, along)
        elif style == "shingle":
            N = rows or max(2, round(L/0.30)); q = n*(th-0.006); s.quad([p+q for p in ([A, B, C] if tri else c)], mat, n, tint=0.4)      # closed deck below the gaps
            for i in range(N):
                t0, t1 = i/N, min(1.0, (i+1.2)/N); us = divide([lo(t0), hi(t0)], 0.55); sc = (hi(t1)-lo(t1))/max(hi(t0)-lo(t0), 1e-6)
                us = [us[0]]+[u+rnd(-.12, .12) for u in us[1:-1]]+[us[-1]]
                for a, b in zip(us, us[1:]):
                    h = th+0.045+rnd(-.012, .014); tt = max(-0.02, t0+rnd(-.10, .06)/N); g = 0.008; x = rnd(0.6, 1.0); u = lambda q: lo(t1)+(q-lo(t0))*sc
                    vs = [H(a+g, tt, th-0.005), H(b-g, tt, th-0.005), H(b-g, tt, h), H(a+g, tt, h), H(u(b)-g, t1, th+0.006), H(u(a)+g, t1, th+0.006)]; s._facing(vs, [(0, 1, 2, 3), (3, 2, 4, 5)], n, mat, [x*0.6, x*0.6, x, x, x*0.9, x*0.9], along)
        elif style == "seam":
            N = rows or max(1, round(L/2.4))
            for i in range(N):
                t0, t1 = i/N, min(1.0, (i+1.03)/N); m = max(1, round((hi(t0)-lo(t0))/2.5)); vs = []; tn = []
                for j in range(m+1): f = j/m; h = th+0.03; vs += [H(lo(t0)+(hi(t0)-lo(t0))*f, t0, th-0.01), H(lo(t0)+(hi(t0)-lo(t0))*f, t0, h), H(lo(t1)+(hi(t1)-lo(t1))*f, t1, th+0.012)]; x = rnd(0.86, 1.0); tn += [0.6, x, x]
                s._facing(vs, [f for j in range(m) for f in ((3*j+1, 3*j+4, 3*j+5, 3*j+2), (3*j, 3*j+3, 3*j+4, 3*j+1))], n, mat, tn, along)
            for u in divide([lo(0), hi(0)], s.rib)[1:-1]:
                tm = 1.0
                if u < lo(1): tm = (u-lo(0))/(lo(1)-lo(0))
                if u > hi(1): tm = min(tm, (hi(0)-u)/(hi(0)-hi(1)))
                if tm < 0.08: continue
                a, b = H(u, -0.004, th+0.045), H(u, tm, th+0.045); s.beam(a, b, 0.045, 0.06, mat, up=n, skip="df")
        elif style == "shifer":
            N = rows or max(1, round(L/1.75)); per = s.wave; am = 0.034*per/0.25
            for i in range(N):
                t0, t1 = i/N, min(1.0, (i+1.06)/N); m = 2*max(1, round((hi(0)-lo(0))/(2*per))); vs = []; tn = []; x = 1
                for j in range(m+1):
                    u = lo(0)+(hi(0)-lo(0))*j/m; w = am if j % 2 else -am*0.2; x = rnd(0.72, 1.0) if j % 6 == 0 else x; vs += [H(u, t0, th-0.012), H(u, t0, th+0.045+w), H(u, t1, th+0.008+w)]; tn += [0.5, x*(1 if j % 2 else 0.72), x*(0.95 if j % 2 else 0.68)]
                s._facing(vs, [f for j in range(m) for f in ((3*j+1, 3*j+4, 3*j+5, 3*j+2), (3*j, 3*j+3, 3*j+4, 3*j+1))], n, mat, tn, along)
        else:
            q = n*(th+0.02); s.quad([p+q for p in ([A, B, C] if tri else c)], mat, n)
    def _facing(s, vs, fs, n, mat, tint, along):
        """Strip faces: first kind faces the roof normal, lips face down the slope; both have n.z-ish or outward normals."""
        down = V(n).cross(along); down = down if down.z < 0 else -down; out = []
        for f in fs:
            p = [vs[i] for i in f]; m = (p[1]-p[0]).cross(p[2]-p[0])+(p[2]-p[0]).cross(p[3]-p[0]); hint = n+down*0.8
            out.append(f if m.dot(hint) >= 0 else f[::-1])
        s.raw(vs, out, mat, None, tint)
    def cap(s, p0, p1, mat, r=0.13, seg=0.55, up=(0, 0, 1)):
        """Half-round ridge tiles from p0 to p1."""
        p0, p1 = V(p0), V(p1); t = (p1-p0).normalized(); a = t.cross(V(up)).normalized(); u = a.cross(t); n = max(1, round((p1-p0).length/seg)) if seg else 1; A = (-1.0, -0.55, 0.0, 0.55, 1.0)
        for i in range(n):
            q0, q1 = p0.lerp(p1, i/n), p0.lerp(p1, min(1.0, (i+1.04)/n)); vs = []
            for q, rr in ((q0, r*1.08), (q1, r*0.94)): vs += [q+a*rr*x+u*(rr*(math.sqrt(max(0, 1-x*x))-0.25)-(0.07 if abs(x) == 1 else 0)) for x in A]
            fs = [(j, j+1, 6+j, 5+j) for j in range(4)]; fs = [f if ((vs[f[1]]-vs[f[0]]).cross(vs[f[2]]-vs[f[0]])).dot(u+a*(1 if f[0] > 1 else -1)*0.4) > 0 else f[::-1] for f in fs]
            s.raw(vs, fs, mat, None, s.rt(0.75, 1)); s.quad(vs[:5], mat, -t, tint=0.6)
            if i == n-1: s.quad(vs[5:], mat, t, tint=0.6)
    def gable(s, x0, x1, y0, y1, zw, pitch=38, axis="x", oe=0.55, og=0.45, style="tile", mat="roof_tile", th=0.10, barge="white", under="wood_dark", tails=True, cls="wood", gutter=None, ridge=True, pipes="", skip="", rr=None, front=None):
        """Gable roof over the wall rectangle; zw = height of the rafter plane at the outer wall face; ridge along `axis`.
        Eaves overhang oe, gables overhang og. Returns the ridge height (rafter plane).
        front = [(u0, u1, oe), ...] splits the +y slope (notches for bays and dormers)."""
        a = axis == "x"; (u0, u1), (v0, v1) = ((x0, x1), (y0, y1)) if a else ((y0, y1), (-x1, -x0)); hs = (v1-v0)/2; tp = math.tan(R(pitch)); zr = zw+hs*tp; ze = zw-oe*tp; S = hs+oe; L = S/math.cos(R(pitch))
        with (s.at(0, (v0+v1)/2, 0) if a else s.at(-(v0+v1)/2, 0, 0, 90)):
            a0, a1 = u0-og, u1+og
            for sg in (-1, 1):
                if ("f" if sg > 0 else "b") in skip: continue
                n = V((0, sg*math.sin(R(pitch)), math.cos(R(pitch))))
                for b0, b1, o in (front if front and sg > 0 else [(a0, a1, oe)]):
                    S = hs+o; ze = zw-o*tp; L = S/math.cos(R(pitch)); P = lambda u, t, sg=sg, S=S, ze=ze: V((u, sg*S*(1-t), ze+(zr-ze)*t))
                    s.slope(P, lambda t: b0, lambda t: b1, L, n, style, mat, th, under, cls)
                    if o < 0.05: continue
                    s.quad([P(b0, 0), P(b1, 0), P(b1, 0)+n*th, P(b0, 0)+n*th], barge, (0, sg, -0.3))    # fascia
                    if tails:
                        q0, q1 = max(b0, u0)+0.05, min(b1, u1)-0.05; m = max(1, round((q1-q0)/0.95))
                        for i in range(m+1): u = q0+(q1-q0)*i/m; s.beam(P(u, 0.015)-n*0.055, P(u, min(0.5, (o+0.02)/S))-n*0.055, 0.075, 0.11, under, up=n, skip="uf")
                    if gutter: s.gutter(b0+0.02, b1-0.02, sg*(S+0.055), ze+0.01, sg, gutter)
                S = hs+oe; ze = zw-oe*tp; P = lambda u, t, sg=sg: V((u, sg*S*(1-t), ze+(zr-ze)*t))
                for u, q in ((a0, -1), (a1, 1)):     # barge boards
                    p, r = P(u, 0)+V((q*0.02, 0, 0))+n*(th*0.5-0.02), P(u, 1)+V((q*0.02, 0, 0))+n*(th*0.5-0.02); s.beam(p-(r-p).normalized()*0.03, r, 0.045, th+0.19, barge, up=n)
                for w in pipes:       # downpipes: letters l r (ends of the eave)
                    u = (u0+0.12 if w == "l" else u1-0.12); y = sg*(S+0.055); s.ob(k.pipe("dp", [(u, y, ze-0.05), (u, y-sg*0.05, ze-0.16), (u, sg*(hs+0.10), ze-0.45), (u, sg*(hs+0.10), 0.35), (u, sg*(hs+0.24), 0.18)], 0.045, gutter or "roof_metal", 6))
            if ridge: rc = zr+th/math.cos(R(pitch))-(rr or 0.14)*0.72*tp+0.06; s.cap((a0-0.02, 0, rc), (a1+0.02, 0, rc), mat if mat != "roof_slate" else "roof_metal", rr or (0.14 if style != "seam" else 0.10), s.tile/3 if style in ("tile",) and u1-u0 > 4 else 1.8)
        return zr
    def gutter(s, a0, a1, y, z, sg, mat="roof_metal", r=0.065):
        pr = [(-1, 0.0), (-0.75, -0.75), (0.75, -0.75), (1, 0.0)]; out = [(sg*a*r, b*r) for a, b in pr]; vs = [(x, y+p, z+q) for x in (a0, a1) for p, q in out]+[(x, y+p*0.86, z+q*0.86) for x in (a0, a1) for p, q in out]
        fs = [(i, i+1, 5+i, 4+i) for i in range(3)]; c = V((0, y, z-0.02)); F = []
        for f in fs:
            p = [V(vs[i]) for i in f]; n = (p[1]-p[0]).cross(p[2]-p[0]); m = sum(p, V())/4-c; m.x = 0; F.append(f if n.dot(m) > 0 else f[::-1])
        F += [tuple(8+i for i in f[::-1]) for f in F]; s.raw(vs, F, mat)
        for x, q in ((a0, -1), (a1, 1)): s.quad([(x, y+p, z+w) for p, w in out], mat, (q, 0, 0))
    def gable_end(s, side, pos, a0, a1, zw, pitch=38, t=0.16, mat="wood", style="boards", cls="wood", inner=None, base="wood_dark", vent=True, w=0.24, holes=(), z0=None):
        """Triangular wall above zw between a0 and a1 (world coordinate along the wall)."""
        _, sg = SIDE[side]; u0, u1 = sorted((sg*a0, sg*a1)); tp = math.tan(R(pitch)); c = (u0+u1)/2; hs = (u1-u0)/2; zr = zw+hs*tp; z0 = zw if z0 is None else z0
        top = lambda u: zw+(hs-abs(u-c))*tp
        with s.side(side, pos):
            tri = [(u0, zw), (u1, zw), (c, zr)]; s.prism(tri, -t, 0, 'xz', None, cls)
            s.quad([(p, 0, q) for p, q in tri], base if style != "plain" else mat, (0, 1, 0))
            if inner: s.quad([(p, -t, q) for p, q in tri], inner, (0, -1, 0))
            if style == "boards": s.boards(u0, u1, zw-0.12, zr, holes, w, mat, top=top, marks=[c])
            elif style == "siding":
                ws = divide([zw-0.05, zr], 0.22)
                for a, b in zip(ws, ws[1:]):
                    e0, e1 = hs-(max(a, zw)-zw)/tp, hs-(b-zw)/tp; e1 = max(e1, 0.0); t_ = s.rt(0.72, 1); s.raw([(c-e0, 0.03, a), (c-e1, 0.006, b), (c+e1, 0.006, b), (c+e0, 0.03, a), (c-e0, 0, a), (c+e0, 0, a)], [(0, 1, 2, 3), (0, 3, 5, 4)], mat, None, t_)
            if vent:       # little attic window
                h = min(0.8, (zr-zw)*0.32); w2 = h*0.36; z = zw+(zr-zw)*0.26
                with s.at(c, 0.035, 0): s.quad([(-w2, 0.006, z), (w2, 0.006, z), (w2, 0.006, z+h), (-w2, 0.006, z+h)], "glass", (0, 1, 0)); s.ring(-w2-0.09, w2+0.09, z-0.09, z+h+0.09, 0.09, 0, 0.05, "white", outer=True); s.box(-0.02, 0.02, 0, 0.03, z, z+h, "white", skip="bud"); s.box(-w2, w2, 0, 0.03, z+h*0.5-0.02, z+h*0.5+0.02, "white", skip="blr")
        return zr
    def gable_wall(s, side, pos, a0, a1, z0, zw, pitch, t, ops=(), mo="wood_dark", mi="wood_dark", cls="wood", boards=None, bw=0.26, fl=0.0, skin=0.0, me=None):
        """Whole end wall z0 .. roof line with rectangular openings (ops, heights relative to fl) and optional vertical boarding."""
        _, sg = SIDE[side]; u0, u1 = sorted((sg*a0, sg*a1)); tp = math.tan(R(pitch)); c = (u0+u1)/2; hs = (u1-u0)/2; top = lambda u: zw+(hs-abs(u-c))*tp; holes = []
        with s.side(side, pos):
            for o in ops:
                x = sg*o["c"]; h = (x-o["w"]/2, x+o["w"]/2, fl+o["z0"], fl+o["z1"]); holes.append(h)
                if skin and o["kind"] != "gap": s._reveal(*h, 0, skin, (-1e9, 1e9, -1e9, 1e9), o.get("casing") or o.get("frame") or mo)
                with s.at(x, skin, fl):
                    if o["kind"] == "win": s.window(o, t+skin)
                    elif o["kind"] == "door": s.doorway(o, t+skin)
                    elif o.get("id"): s.nav(o["id"], 0, -t/2, 0)
            us = sorted({u0, c, u1} | {x for h in holes for x in h[:2]})
            for a, b in zip(us, us[1:]):
                m = (a+b)/2
                for lo, hi in minus(z0, 1e3, [h[2:4] for h in holes if h[0] < m < h[1]]):
                    if hi > 100: P = [(a, lo), (b, lo), (b, top(b)), (a, top(a))]
                    else: P = [(a, lo), (b, lo), (b, hi), (a, hi)]
                    P = [p for i, p in enumerate(P) if p not in P[:i]]
                    if len(P) < 3: continue
                    s.prism(P, -t, 0, 'xz', None, cls)
                    if mo: s.quad([(x, 0, z) for x, z in P], mo, (0, 1, 0))
                    if mi: s.quad([(x, -t, z) for x, z in P], mi, (0, -1, 0))
            for h in holes: s._reveal(*h, -t, 0, (u0, u1, z0, 1e9), me or mo)
            if boards: s.boards(u0, u1, z0, zw+hs*tp, holes, bw, boards, top=top, marks=[c])
        return zw+hs*tp
    def hip(s, x0, x1, y0, y1, zw, pitch=32, o=0.6, style="seam", mat="roof_metal", th=0.10, fascia="white", under="wood_dark", cls="sheet", gutter=None, flat=0.0, pipes=True):
        """Hip roof. Returns ridge height. flat > 0 cuts the top off at that height above the eave (mansard)."""
        tp = math.tan(R(pitch)); ze = zw-o*tp; cx, cy = (x0+x1)/2, (y0+y1)/2; A, B = (x1-x0)/2+o, (y1-y0)/2+o; q = min(A, B); H = q*tp; rx, ry = A-q, B-q
        with s.at(cx, cy, 0):
            for sg in (-1, 1):
                for ax in "xy":
                    a, b, r, e = (A, B, rx, ry) if ax == "x" else (B, A, ry, rx)     # eave half length a at distance b, top half length r at distance e
                    P = (lambda u, t, sg=sg, b=b, e=e: V((u, sg*(b+(e-b)*t), ze+H*t))) if ax == "x" else (lambda u, t, sg=sg, b=b, e=e: V((sg*(b+(e-b)*t), u, ze+H*t)))
                    n = V((0, sg*math.sin(R(pitch)), math.cos(R(pitch)))) if ax == "x" else V((sg*math.sin(R(pitch)), 0, math.cos(R(pitch))))
                    s.slope(P, lambda t, a=a, r=r: -(a+(r-a)*t), lambda t, a=a, r=r: a+(r-a)*t, (b-e)/math.cos(R(pitch)), n, style, mat, th, under, cls)
                    s.quad([P(-a, 0), P(a, 0), P(a, 0)+n*th, P(-a, 0)+n*th], fascia, (0, sg, -0.2) if ax == "x" else (sg, 0, -0.2))
                    if gutter:
                        if ax == "x": s.gutter(-a, a, sg*(b+0.055), ze+0.01, sg, gutter)
                        else:
                            with s.at(0, 0, 0, -90 if sg > 0 else 90): s.gutter(-a, a, b+0.055, ze+0.01, 1, gutter)
            zr = ze+H; m2 = mat if style != "shifer" else "roof_metal"; u = th*1.15
            for sx in (-1, 1):
                for sy in (-1, 1): s.cap((sx*A, sy*B, ze+u), (sx*rx, sy*ry, zr+u), m2, 0.12, 0.5 if style == "tile" else 0)
            if max(rx, ry) > 0.05: s.cap((-rx-0.05, -ry, zr+u), (rx+0.05, ry, zr+u), m2, 0.13, 0.5 if style == "tile" else 0)
            if gutter and pipes:
                for sx, sy in ((-1, 1), (1, -1)):
                    X, Y = sx*(A-o-0.12), sy*(B+0.055); s.ob(k.pipe("dp", [(X, Y, ze-0.05), (X, Y-sy*0.05, ze-0.16), (X, sy*(B-o+0.10), ze-0.45), (X, sy*(B-o+0.10), 0.35), (X, sy*(B-o+0.24), 0.18)], 0.045, gutter, 6))
        return zr
    def chimney(s, x, y, z0, z1, w=0.62, d=0.5, mat="brick", pots=1, cls="brick"):
        s.box(x-w/2, x+w/2, y-d/2, y+d/2, z0, z1-0.28, mat, cls, skip="du")
        s.box(x-w/2-0.045, x+w/2+0.045, y-d/2-0.045, y+d/2+0.045, z1-0.28, z1-0.18, mat, tint=0.9); s.box(x-w/2-0.09, x+w/2+0.09, y-d/2-0.09, y+d/2+0.09, z1-0.18, z1-0.08, mat); s.box(x-w/2-0.05, x+w/2+0.05, y-d/2-0.05, y+d/2+0.05, z1-0.08, z1, "concrete", bev=0.02, skip="d")
        for i in range(pots): px = x+(i-(pots-1)/2)*0.3; s.lathe([(0.10, 0), (0.085, 0.22), (0.12, 0.25), (0.07, 0.29), (0, 0.16)], px, y, z1, "roof_tile", 7)
        zb = max(z0, z1-1.6)
        for yaw, ww, dd in ((0, w, d), (180, w, d), (90, d, w), (-90, d, w)):
            with s.at(x, y, 0, yaw):
                with s.at(0, dd/2, 0): s.bricks(-ww/2, ww/2, zb, z1-0.3, 7, mat)

    # --- bases
    def base(s, x0, x1, y0, y1, top=FL, mat="stone", cls="stone", style="stones", proud=0.05, holes=None, size=(0.75, 0.40), floor=True):
        """Foundation block (solid) with a plinth face."""
        s.box(x0, x1, y0, y1, DEEP, top-0.005, None, cls)
        for side, pos, a, b in (("F", y1, x0, x1), ("B", y0, x0, x1), ("R", x1, y0, y1), ("L", x0, y0, y1)):
            _, sg = SIDE[side]; u0, u1 = sorted((sg*a, sg*b))
            with s.side(side, pos):
                p = proud*0.55 if style == "stones" else proud
                s.box(u0-p, u1+p, 0, p, DEEP, top-0.005, mat, skip="bd", tint=0.6 if style == "stones" else 1.0)
                if style == "stones":
                    with s.at(0, p, 0): s.stones(u0-p, u1+p, -0.06, top+0.005, (), size, mat, proud*0.7)
    def quoins(s, x0, x1, y0, y1, z0, z1, mat="stone", h=0.34, a=0.46, b=0.28, d=0.03):
        """Alternating corner stones."""
        n = max(2, round((z1-z0)/h))
        for sx, x in ((-1, x0), (1, x1)):
            for sy, y in ((-1, y0), (1, y1)):
                for i in range(n):
                    la, lb = (a, b) if i % 2 else (b, a); z = z0+(z1-z0)*i/n; q = 0.012; t = s.rt(0.7, 1); xs = sorted((x+sx*d, x-sx*la)); ys = sorted((y+sy*d, y-sy*lb))
                    s.box(*xs, *ys, z+q, z+(z1-z0)/n-q, mat, skip=("r" if sx < 0 else "l")+("f" if sy < 0 else "b"), tint=t)
    def cornice(s, x0, x1, y0, y1, z, mat="white", h=0.16, d=0.10):
        """Moulded band all round."""
        for side, pos, a, b in (("F", y1, x0, x1), ("B", y0, x0, x1), ("R", x1, y0, y1), ("L", x0, y0, y1)):
            _, sg = SIDE[side]; u0, u1 = sorted((sg*a, sg*b))
            with s.side(side, pos): s.hexa([(u0-d*0.5, 0, z), (u1+d*0.5, 0, z), (u1+d*0.5, d*0.5, z), (u0-d*0.5, d*0.5, z), (u0-d, 0, z+h), (u1+d, 0, z+h), (u1+d, d, z+h), (u0-d, d, z+h)], mat, skip="blr")

    # ------------------------------------------------------------------ finishing
    def _push_out(s):
        """The game blocks the bounding box of every building that has doors in its walking grid, so the outdoor nodes have to lie beyond it (eaves, porches, steps and aprons included)."""
        vs = [v for g in s.col.values() for v in g.v]
        if not s.doors or not vs: return
        lo = [min(v[i] for v in vs)-0.6 for i in (0, 1)]; hi = [max(v[i] for v in vs)+0.6 for i in (0, 1)]
        for n, (p, out) in list(s.nodes.items()):
            if not out or not all(lo[i] < p[i] < hi[i] for i in (0, 1)): continue
            q = next(s.nodes[a if c == n else c][0] for a, c in s.links if n in (a, c)); d = p-q; i = 0 if abs(d.x) > abs(d.y) else 1; w = p.copy(); w[i] = hi[i] if d[i] > 0 else lo[i]
            if OPT.get("stats"): print(f"[civil] navo '{n}' moved {(w-p).length:.2f} m out")
            s.nodes[n] = (w, out)
    def finish(s, budget=9000, **kw):
        s._emit(); s._push_out(); path = os.path.join(OPT["out"] or OUT, s.name+".glb"); cut = OPT["cut"]
        s.body.obj("body", parent=s.root)
        for c, g in s.col.items():
            o = g.obj("col_"+c, parent=s.root); bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4); bm.to_mesh(o.data); bm.free()
        for n, g, p in s.parts: g.obj(n, p, s.root)
        for n, p, yaw in s.marks: k.empty(n, p, (0, 0, yaw), s.root)
        ids = {n: i for i, n in enumerate(s.nodes)}; adj = {n: [] for n in s.nodes}
        for a, b in s.links:
            if b not in adj[a]: adj[a].append(b); adj[b].append(a)
        for n, (p, out) in s.nodes.items(): k.empty(("navo_" if out else "nav_")+str(ids[n])+"__"+"_".join(str(ids[m]) for m in adj[n]), p, (0, 0, 0), s.root)
        if cut is None: verify(s, adj)
        else:
            for o in list(bpy.data.objects):
                if o.type == 'MESH' and (o.name == "body" or o.name.startswith(("door_", "glass_"))):
                    bm = bmesh.new(); bm.from_mesh(o.data); z = cut-o.matrix_world.translation.z; bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces), plane_co=(0, 0, z), plane_no=(0, 0, 1), clear_outer=True); bm.to_mesh(o.data); bm.free()
        if OPT.get("stats"):
            import collections; c = collections.Counter()
            for f, m in zip(s.body.f, s.body.m): c[m] += len(f)-2
            print("[civil]", dict(c.most_common()), "parts", sum(g.tris() for _, g, _ in s.parts)); print("[civil]", dict(s.tally))
        vis = s.body.tris()+sum(g.tris() for _, g, _ in s.parts); col = sum(g.tris() for g in s.col.values())
        k.check(pivots=[d[0] for d in s.doors]); 
        if budget and vis > budget:
            if OPT["out"]: print(f"[civil] {s.name}: {vis} tris > {budget} BUDGET")
            else: raise SystemExit(f"[civil] {s.name}: {vis} tris > {budget}")
        k.export_structure(path, ao=not OPT["fast"], ao_dist=s.ao, ground=0.0, **kw)
        STATS[s.name] = (vis, col); print(f"[civil] {s.name}: {vis} tris visible, {col} collision, {len(s.doors)} doors, {s.count.get('glass', 0)} glass, {s.count.get('pos', 0)} pos, {s.count.get('win', 0)} win, {s.count.get('loot', 0)} loot, {len(s.nodes)} nav nodes")
STATS = {}

# ------------------------------------------------------------------ automatic checks
def verify(b, adj):
    """Proves the AI data against the collision geometry: sweeps every walk link, looks for floors, head room, blocked
    firing spots, unreachable markers and doors that cannot swing. Raises SystemExit with the list of problems."""
    vs, fs = [], []
    for g in b.col.values(): o = len(vs); vs += g.v; fs += [[o+i for i in f] for f in g.f]
    bad = []; up = V((0, 0, 1))
    if fs:
        tree = BVHTree.FromPolygons(vs, fs)
        def hit(p, q):
            d = q-p; L = d.length
            if L < 1e-6: return None
            h = tree.ray_cast(p, d/L, L); return h[0]
        def sweep(p, q, hs=(0.5, 0.75, 1.0, 1.6), half=0.33):
            d = q-p; f = V((d.x, d.y, 0)); side = f.normalized().cross(up) if f.length > 1e-6 else V((1, 0, 0))
            for h in hs:
                for o in (-half, 0, half):
                    x = hit(p+side*o+up*h, q+side*o+up*h)
                    if x is not None: return h, o, x
            return None
        def floor(p, below=0.6, above=0.45):
            h = tree.ray_cast(p+up*above, -up, above+below); op = getattr(b, "open", False) and abs(p.z) < below; return (max(h[0].z, 0.0) if op else h[0].z) if h[0] is not None else 0.0 if op else None
        f3 = lambda p: "(%.2f, %.2f, %.2f)" % tuple(p)
        for n, (p, out) in b.nodes.items():
            z = floor(p)
            if not out and (z is None or abs(z-p.z) > 0.06): bad.append(f"nav '{n}' {f3(p)}: floor is at {z}")
            if out and z is not None and z > p.z+0.1: bad.append(f"navo '{n}' {f3(p)} is inside a floor/step at {z:.2f}")
            if not adj[n]: bad.append(f"nav '{n}' has no links")
        for a, c in {tuple(sorted(l)) for l in b.links}:
            p, q = b.nodes[a][0], b.nodes[c][0]; x = sweep(p, q)
            if x: bad.append(f"link {a} - {c} blocked at h {x[0]} side {x[1]} near {f3(x[2])}")
            L = (q-p).length; m = max(2, int(L/0.2))
            for i in range(m+1):
                r = p.lerp(q, i/m); z = floor(r, 0.75, 0.95)
                if z is None:
                    if not (b.nodes[a][1] or b.nodes[c][1]): bad.append(f"link {a} - {c}: no floor under {f3(r)}"); break
                    z = 0.0
                h = tree.ray_cast(V((r.x, r.y, z+0.4)), up, 1.5)
                if h[0] is not None: bad.append(f"link {a} - {c}: head room only {h[0].z-z:.2f} m at {f3(r)}"); break
        if b.nodes:
            seen = {next(iter(b.nodes))}; todo = list(seen)
            while todo:
                for m in adj[todo.pop()]:
                    if m not in seen: seen.add(m); todo.append(m)
            if len(seen) != len(b.nodes): bad.append(f"walk graph not connected: {sorted(set(b.nodes)-seen)}")
            if not any(o for _, o in b.nodes.values()): bad.append("no navo_ node")
        for n, p, yaw in b.marks:
            kind = n.split("_")[0]
            if kind not in ("pos", "win"): continue
            z = floor(p)
            if z is None or abs(z-p.z) > 0.06: bad.append(f"{n} {f3(p)}: floor is at {z}")
            for i in range(12):
                a = 2*math.pi*i/12; d = V((math.cos(a), math.sin(a), 0))
                x = next((h for h in (0.5, 0.75, 1.0, 1.6) if hit(p+up*h, p+up*h+d*0.33) is not None), None)
                if x: bad.append(f"{n} {f3(p)}: no standing room (h {x}, dir {math.degrees(a):.0f})"); break
            f = V((-math.sin(R(yaw)), math.cos(R(yaw)), 0))
            if kind == "win":
                x = hit(p+up*1.35, p+up*1.35+f*2.5)
                if x is not None: bad.append(f"{n} {f3(p)}: view blocked at {f3(x)}")
            if b.nodes and not any(abs(q.z-p.z) < 0.5 and (q-p).length < 12 and sweep(p, q, half=0.2) is None for q, _ in b.nodes.values()): bad.append(f"{n} {f3(p)}: not reachable from any nav node")
        for n, piv, v, o, w in b.doors:
            for deg in range(8, 96, 8):
                d = v*math.cos(R(deg))+o*math.sin(R(deg)); x = next((h for h in (0.35, 0.8, 1.3, 2.0) if hit(piv+up*h+d*0.10+o*0.02, piv+up*h+d*(w-0.03)+o*0.02) is not None), None)
                if x: bad.append(f"{n} at {f3(piv)}: swing blocked at {deg} deg, h {x}"); break
    if bad:
        msg = f"[civil] {b.name}: WALK/ROOM CHECK FAILED\n  - "+"\n  - ".join(bad)
        if OPT["out"]: print(msg)
        else: raise SystemExit(msg)

# ------------------------------------------------------------------ furniture (frame: back edge centre on the floor, +y into the room)
def f_table(b, w=1.3, d=0.75, h=0.76, mat="wood_light", loot=True, items=True):
    b.box(-w/2, w/2, -d/2, d/2, h-0.05, h, mat, "wood", 0.012)
    for x in (-1, 1):
        for y in (-1, 1): b.box(x*(w/2-0.06)-0.035, x*(w/2-0.06)+0.035, y*(d/2-0.06)-0.035, y*(d/2-0.06)+0.035, 0, h-0.05, mat, "wood", skip="du", tint=0.8)
    if items: b.cyl(-w*0.28, 0.08, h, h+0.10, 0.045, "white", 8); b.cyl(w*0.10, -d*0.2, h, h+0.012, 0.12, "white", 10, r2=0.14); b.cyl(-w*0.10, d*0.25, h, h+0.24, 0.04, "green", 7, r2=0.02)
    if loot: b.loot(w*0.25, 0, h)
def f_chair(b, mat="wood"):
    b.box(-0.21, 0.21, -0.21, 0.21, 0.42, 0.47, mat, "wood"); b.box(-0.21, 0.21, -0.21, -0.17, 0.62, 0.95, mat, "wood", tint=0.85)
    for x in (-0.18, 0.18): b.box(x-0.022, x+0.022, 0.15, 0.194, 0, 0.42, mat, skip="du", tint=0.8); b.box(x-0.022, x+0.022, -0.21, -0.166, 0, 0.62, mat, skip="du", tint=0.8)
def f_bed(b, w=1.0, l=2.0, mat="wood", cover="blue", loot=False):
    """Head at the back edge, along +y."""
    b.box(-w/2, w/2, 0, l, 0.12, 0.34, mat, "wood", skip="u"); b.box(-w/2, w/2, 0, 0.05, 0.34, 0.95, mat, "wood", skip="d"); b.box(-w/2, w/2, l-0.05, l, 0.34, 0.58, mat, None, skip="d")
    b.box(-w/2+0.03, w/2-0.03, 0.05, l-0.05, 0.30, 0.50, "white", "wood", 0, "dbf"); b.box(-w/2+0.015, w/2-0.015, 0.62, l-0.05, 0.36, 0.53, cover, None, 0.04, "d"); b.box(-w/2+0.12, w/2-0.12, 0.10, 0.48, 0.48, 0.60, "white", None, 0.045, "d", tint=0.95)
    for x in () if b.lite else (-1, 1):
        for y in (0.03, l-0.09): b.box(x*(w/2-0.05)-0.03, x*(w/2-0.05)+0.03, y, y+0.06, 0, 0.12, mat, skip="du")
    if loot: b.loot(0, l*0.6, 0.53)
def f_wardrobe(b, w=1.1, d=0.55, h=2.0, mat="wood"):
    b.box(-w/2, w/2, 0, d, 0.06, h, mat, "wood", skip="bd"); b.box(-w/2-0.03, w/2+0.03, 0, d+0.04, h, h+0.06, mat, None, 0, "b", tint=0.85); b.box(-w/2+0.03, w/2-0.03, 0, d-0.03, 0, 0.06, "wood_dark", skip="bdu")
    for x in (-1, 1): b.box(x*0.012, x*(w/2-0.03), d, d+0.022, 0.12, h-0.05, mat, None, 0, "b", tint=0.9); b.box(x*0.05-0.012, x*0.05+0.012, d+0.02, d+0.045, 0.95, 1.10, "brass", skip="b")
def f_shelf(b, w=1.0, d=0.32, h=1.8, mat="wood", n=3, loot=1, items=True):
    """Open shelves with stuff."""
    b.box(-w/2, w/2, 0, d, 0, h, None, "wood")
    for x in (-1, 1): b.box(x*(w/2)-0.02*(x > 0)*2+0.0, x*(w/2)+0.02*(x < 0)*2, 0, d, 0, h, mat, skip="d")
    b.quad([(-w/2, 0.012, 0), (w/2, 0.012, 0), (w/2, 0.012, h), (-w/2, 0.012, h)], mat, (0, 1, 0), tint=0.6)
    for i in range(n+1): z = 0.06+(h-0.08)*i/n; b.box(-w/2+0.03, w/2-0.03, 0.01, d-0.01, z-0.025, z, mat, skip="blr")
    if items:
        for i in range(n):
            z = 0.06+(h-0.08)*i/n; x = -w/2+0.07
            while x < w/2-0.16:
                q = b.rnd.random()*(0.6 if b.lite else 1); ww = b.rnd.uniform(0.05, 0.16)*(2.2 if b.lite else 1); hh = b.rnd.uniform(0.14, min(0.32, (h-0.08)/n-0.08))
                if q < 0.62: b.box(x, x+ww, d*0.25, d*0.8, z, z+hh, b.rnd.choice(("red", "blue", "wood_light", "green", "white", "canvas", "leather", "yellow")), skip="db", tint=b.rt(0.6, 1))
                elif q < 0.8: b.cyl(x+0.07, d*0.5, z, z+hh*0.8, 0.055, b.rnd.choice(("white", "metal", "brass", "green")), 7); ww = 0.14
                x += ww+b.rnd.uniform(0.02, 0.16)
    if loot: z = 0.06+(h-0.08)*2/n; b.loot(0, d*0.5, z)
def f_cabinet(b, w=1.0, d=0.45, h=0.85, mat="wood", doors=2, top=None, loot=True):
    b.box(-w/2, w/2, 0, d, 0.05, h, mat, "wood", skip="bd"); b.box(-w/2-0.02, w/2+0.02, 0, d+0.03, h, h+0.04, top or mat, "wood", 0.0 if b.lite else 0.01, "b", tint=0.95); b.box(-w/2+0.02, w/2-0.02, 0, d-0.04, 0, 0.05, "wood_dark", skip="bdu")
    for i in range(doors): a, c = -w/2+w*i/doors+0.015, -w/2+w*(i+1)/doors-0.015; b.box(a, c, d, d+0.018, 0.09, h-0.03, mat, None, 0, "b", tint=0.88); b.lite or b.box((a+c)/2-0.05, (a+c)/2+0.05, d+0.017, d+0.04, h-0.12, h-0.10, "metal", skip="b")
    if loot: b.loot(w*0.2, d*0.5, h+0.04)
def f_sofa(b, w=1.8, d=0.85, mat="red"):
    b.box(-w/2, w/2, 0, d, 0.08, 0.42, mat, "wood", 0.04, "d"); b.box(-w/2, w/2, 0, 0.24, 0.40, 0.88, mat, "wood", 0.06, "d")
    for x in (-1, 1): b.box(x*w/2, x*(w/2-0.2), 0, d, 0.40, 0.62, mat, "wood", 0.05, "d"); b.box(x*0.01, x*(w/2-0.21), 0.24, d+0.02, 0.40, 0.52, mat, None, 0, "db", tint=0.88)
def f_stove(b, w=1.35, d=1.1, h=1.35, top=None, mat="plaster", seat=True):
    """Whitewashed brick oven ("pechka"); top = height the flue column runs up to."""
    b.box(-w/2, w/2, 0, d, 0, h, mat, "brick", 0.03, "d"); b.box(-w/2-0.04, w/2+0.04, 0, d+0.04, h, h+0.08, mat, "brick", 0.02)
    b.box(-0.27, 0.27, d-0.0, d+0.02, 0.55, 1.05, "brick", None, 0.0, "b"); b.box(-0.21, 0.21, d+0.018, d+0.045, 0.60, 0.97, "metal_dark", None, 0.01, "b"); b.box(0.10, 0.16, d+0.04, d+0.07, 0.72, 0.84, "metal", skip="b")
    b.box(-0.17, 0.17, d+0.0, d+0.03, 0.12, 0.34, "metal_dark", None, 0.0, "b"); b.box(-0.34, 0.34, d, d+0.16, 0.44, 0.50, "stone", None, 0.01, "b")
    if top: b.box(-w/2+0.12, -w/2+0.62, 0.10, 0.52, h+0.08, top, mat, "brick", skip="du")
    b.cyl(w*0.22, d*0.45, h+0.08, h+0.25, 0.11, "metal", 7); b.loot(w*0.05, d*0.5, h+0.08)
def f_kitchen(b, w=1.8, sink=True, mat="white", top="wood_light"):
    b.box(-w/2, w/2, 0, 0.58, 0.08, 0.86, mat, "wood", skip="bd"); b.box(-w/2-0.02, w/2+0.02, 0, 0.62, 0.86, 0.90, top, "wood", 0.008, "b"); n = max(2, round(w/(0.7 if b.lite else 0.5)))
    for i in range(n): a, c = -w/2+w*i/n+0.012, -w/2+w*(i+1)/n-0.012; b.box(a, c, 0.58, 0.60, 0.12, 0.83, mat, None, 0, "b", tint=0.88); b.lite or b.box((a+c)/2-0.05, (a+c)/2+0.05, 0.598, 0.62, 0.76, 0.78, "metal", skip="b")
    if sink: b.box(-w*0.36, -w*0.08, 0.12, 0.50, 0.90, 0.912, "metal", skip="d"); b.quad([(-w*0.34, 0.15, 0.914), (-w*0.10, 0.15, 0.914), (-w*0.10, 0.47, 0.914), (-w*0.34, 0.47, 0.914)], "metal_dark", (0, 0, 1)); b.box(-w*0.23, -w*0.21, 0.07, 0.09, 0.90, 1.14, "chrome"); b.box(-w*0.23, -w*0.21, 0.09, 0.26, 1.12, 1.14, "chrome")
    b.loot(w*0.28, 0.3, 0.90)
def f_fridge(b, mat="white"):
    b.box(-0.31, 0.31, 0.02, 0.60, 0.04, 1.62, mat, "metal", 0.035); b.box(-0.30, 0.30, 0.598, 0.606, 1.10, 1.115, "metal_dark", skip="b"); b.box(-0.26, -0.23, 0.60, 0.65, 1.18, 1.46, "metal"); b.box(-0.26, -0.23, 0.60, 0.65, 0.72, 1.04, "metal")
def f_rug(b, w=2.0, d=1.4, mat="red", trim="yellow"):
    b.box(-w/2, w/2, -d/2, d/2, 0, 0.012, mat, skip="d")
    for q in (0.82, 0.55): b.raw([(x*w/2*q, y*d/2*q, 0.014) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]+[(x*(w/2*q-0.06), y*(d/2*q-0.06), 0.014) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], trim)
def f_tv(b):
    b.box(-0.45, 0.45, 0, 0.42, 0, 0.55, "wood", "wood", 0.01, "bd"); b.box(-0.33, 0.33, 0.06, 0.40, 0.55, 1.08, "wood_dark", "wood", 0.03, "d"); b.box(-0.27, 0.13, 0.398, 0.415, 0.62, 1.01, "lens", None, 0.02, "b")
    for z in (0.92, 0.80): b.cyl(0, 0, 0, 0, 0, None) if False else b.box(0.19, 0.26, 0.40, 0.42, z-0.03, z+0.03, "metal", skip="b")
    for x in (-0.16, 0.16): b.beam((x*0.2, 0.22, 1.08), (x*1.5, 0.22, 1.52), 0.012, 0.012, "metal")
def f_picture(b, x, z, w=0.5, h=0.4, mat="blue"):
    b.box(x-w/2, x+w/2, 0, 0.03, z-h/2, z+h/2, "wood_dark", None, 0.0, "b"); b.quad([(x-w/2+0.05, 0.034, z-h/2+0.05), (x+w/2-0.05, 0.034, z-h/2+0.05), (x+w/2-0.05, 0.034, z+h/2-0.05), (x-w/2+0.05, 0.034, z+h/2-0.05)], mat, (0, 1, 0))
def f_lamp(b, x, y, z, mat="white"):
    b.box(x-0.008, x+0.008, y-0.008, y+0.008, z-0.35, z, "black", skip="du"); b.lathe([(0.17, 0), (0.04, 0.16)], x, y, z-0.50, mat, 7); b.lathe([(0, -0.03), (0.07, 0.02), (0, 0.05)], x, y, z-0.50, "light_white", 5)
def f_crate(b, w=0.6, d=0.45, h=0.4, mat="wood_light"):
    b.box(-w/2, w/2, -d/2, d/2, 0, h, mat, "wood", tint=b.rt(0.75, 1))
    for y, q in ((d/2, "b"), (-d/2, "f")):
        for x in (-1, 1): b.box(x*w/2, x*(w/2-0.06), *sorted((y, y+(0.015 if y > 0 else -0.015))), 0, h, mat, skip=q, tint=0.75)
# outdoor bits
def o_bench(b, w=1.5, mat="wood"):
    for x in (-1, 1): b.box(x*(w/2-0.2)-0.04, x*(w/2-0.2)+0.04, 0.04, 0.38, 0, 0.42, mat, skip="du", tint=0.7); b.box(x*(w/2-0.2)-0.03, x*(w/2-0.2)+0.03, 0.02, 0.07, 0.42, 0.86, mat, skip="d", tint=0.7)
    for y in (0.06, 0.24): b.box(-w/2, w/2, y, y+0.16, 0.42, 0.465, mat, "wood", tint=b.rt(0.8, 1))
    b.box(-w/2, w/2, 0.07, 0.105, 0.62, 0.80, mat, "wood")
def o_barrel(b, x, y, mat="blue", r=0.29, h=0.88, water=True):
    b.lathe([(r, 0), (r, h*0.31), (r*1.06, h*0.35), (r, h*0.39), (r, h*0.63), (r*1.06, h*0.67), (r, h*0.71), (r, h), (r*0.9, h-0.07), (0, h-0.07)], x, y, 0, mat, 9); b.cyl(x, y, 0, h, r, None, cls="metal")
def o_woodpile(b, w=1.6, h=0.9, d=0.42):
    """Stacked split logs against a wall, with a tiny lean-to roof."""
    r = 0.095; n = int(w/(2*r)); m = int(h/(1.75*r)); b.box(-w/2, w/2, 0.05, d, 0, m*1.75*r, "wood_dark", "wood", skip="bdf")
    for j in range(m):
        for i in range(n-(j % 2)):
            x = -w/2+r*(2*i+1+(j % 2)); z = r+j*1.75*r; q = b.rnd.uniform(0.86, 1.0); y = d+b.rnd.uniform(0.005, 0.03); a = b.rnd.uniform(0, 1); m2 = b.rnd.choice((4, 5, 5, 6)); vs = [(x+r*q*math.cos(2*math.pi*(e+a)/m2), y, z+r*q*math.sin(2*math.pi*(e+a)/m2)) for e in range(m2)]
            b.quad(vs, "wood_light", (0, 1, 0), tint=b.rt(0.5, 1))
def o_antenna(b, x, y, z, h=1.6):
    b.box(x-0.02, x+0.02, y-0.02, y+0.02, z, z+h, "metal_worn", skip="d"); b.box(x-0.012, x+0.012, y-0.5, y+0.5, z+h-0.15, z+h-0.125, "metal")
    for i in range(5): q = -0.45+0.225*i; L = 0.42-0.05*i; b.box(x-L, x+L, y+q-0.01, y+q+0.01, z+h-0.12, z+h-0.10, "metal")
def o_dish(b, r=0.42):
    """On a wall frame: y outwards."""
    b.beam((0, 0, 0), (0, 0.28, 0.05), 0.05, 0.05, "metal_worn", skip="b"); b.ob(k.lathe("dish", [(0, 0.0), (r*0.5, 0.035), (r, 0.14), (r*0.98, 0.15), (r*0.5, 0.055), (0, 0.02)], (0, 0.30, 0.10), 'y', "white", 10, (28, 0, 20), close=False)); b.beam((0, 0.30, -0.12), (-0.12, 0.68, 0.26), 0.02, 0.02, "metal_worn"); b.cbox((-0.12, 0.70, 0.28), (0.07, 0.10, 0.07), "white")
def o_lantern(b, z=2.35):
    b.box(-0.05, 0.05, 0, 0.02, z-0.08, z+0.08, "metal_dark", skip="b"); b.beam((0, 0.01, z), (0, 0.17, z+0.05), 0.025, 0.025, "metal_dark"); b.lathe([(0.045, -0.13), (0.07, 0.0)], 0, 0.17, z+0.02, "light_white", 6); b.lathe([(0, -0.14), (0.05, -0.13)], 0, 0.17, z+0.02, "metal_dark", 6); b.lathe([(0.10, 0.0), (0.02, 0.07), (0, 0.075)], 0, 0.17, z+0.02, "metal_dark", 6)
def o_meter(b, x, z=1.5):
    b.box(x-0.17, x+0.17, 0, 0.14, z-0.22, z+0.22, "metal", None, 0.015, "b"); b.box(x-0.08, x+0.08, 0.139, 0.146, z+0.02, z+0.14, "glass", skip="b"); b.box(x-0.018, x+0.018, 0.0, 0.035, z+0.22, z+1.3, "metal_dark", skip="bd")
def o_canopy(b, w=1.9, d=1.0, z=2.55, mat="roof_tile", style="tile", frame="wood", drop=0.42):
    """Little pent roof on two brackets above a door (wall frame, x = 0 door centre)."""
    P = lambda u, t: V((u, d*(1-t), z+drop*t)); n = V((0, drop, d)).normalized(); b.slope(P, lambda t: -w/2, lambda t: w/2, math.hypot(d, drop), n, style, mat, 0.05, "wood_dark", None, rows=3)
    for x in (-1, 1): b.beam((x*(w/2-0.10), 0, z-0.06), (x*(w/2-0.10), d-0.04, z-0.06), 0.08, 0.09, frame, skip="b"); b.beam((x*(w/2-0.10), 0.02, z-0.72), (x*(w/2-0.10), d*0.78, z-0.08), 0.07, 0.07, frame); b.beam((x*(w/2-0.10), 0.04, z-0.85), (x*(w/2-0.10), 0.04, z+0.30), 0.08, 0.07, frame, up=(0, 1, 0)); b.quad([(x*w/2, 0, z), (x*w/2, d, z), (x*w/2, 0, z+drop)], frame, (x, 0, 0))
    b.beam((-w/2, d-0.03, z-0.02), (w/2, d-0.03, z-0.02), 0.05, 0.12, frame)

def o_porch(b, w, d, z, fl=FL, pitch=36, mat="roof_tile", style="tile", frame="wood", barge="white", back=0.10, posts=True, front="boards", fmat="wood"):
    """Gabled entrance roof on two posts (wall frame, x = 0 door centre, z = wall plate height)."""
    b.gable(-w/2, w/2, -back, d, z, pitch, "y", 0.20, 0.18, style, mat, 0.06, barge, tails=False, rr=0.09); b.gable_end("F", d, -w/2, w/2, z, pitch, 0.06, fmat, front, None, vent=False, w=0.18)
    for x in (-1, 1):
        q = x*(w/2-0.07); b.beam((q, 0, z-0.06), (q, d, z-0.06), 0.12, 0.13, frame, cls="wood", skip="b")
        if posts: b.box(q-0.06, q+0.06, d-0.14, d-0.02, fl, z-0.10, frame, "wood", 0.012, "du"); b.beam((q, d-0.08, z-0.55), (q-x*0.42, d-0.08, z-0.12), 0.07, 0.07, frame)
        else: b.beam((q, 0.02, z-0.85), (q, d*0.8, z-0.12), 0.08, 0.08, frame)
    b.beam((-w/2, d-0.07, z-0.06), (w/2, d-0.07, z-0.06), 0.12, 0.13, frame)
def f_portrait(b, x, z, w=0.42, h=0.54, skin="red", hat=None):
    """Framed blob, the pride of the family."""
    b.box(x-w/2, x+w/2, 0, 0.03, z-h/2, z+h/2, "brass", None, 0.0, "b"); b.quad([(x+a*(w/2-0.04), 0.033, z+c*(h/2-0.04)) for a, c in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "wood_light", (0, 1, 0), tint=0.7); r = w*0.24
    b.quad([(x+r*c, 0.036, z-h/2+0.04+q) for c, q in ((-1, 0), (1, 0), (1.02, h*0.42), (0.75, h*0.60), (0.3, h*0.68), (-0.3, h*0.68), (-0.75, h*0.60), (-1.02, h*0.42))], skin, (0, 1, 0))
    for sx in (-1, 1): b.quad([(x+sx*r*0.42+0.028*math.cos(a), 0.039, z+h*0.03+0.034*math.sin(a)) for a in [2*math.pi*i/7 for i in range(7)]], "white", (0, 1, 0)); b.quad([(x+sx*r*0.42+0.010*c, 0.042, z+h*0.03+0.012*q) for c, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "black", (0, 1, 0))
    if hat: b.quad([(x+r*c, 0.043, z-h/2+0.04+q) for c, q in ((-1.1, h*0.50), (1.1, h*0.50), (0.8, h*0.66), (-0.8, h*0.66))], hat, (0, 1, 0))

# ------------------------------------------------------------------ houses
def house_a():
    """One storey, cream plaster, tiled gable roof, green shutters. Hall, kitchen, living room, two bedrooms, back door."""
    b = Bld("house_a", 1.2, 5); W, D = 9.0, 8.0; x0, x1, y0, y1 = -W/2, W/2, -D/2, D/2; H = 3.10; C = FL+2.62
    b.base(x0, x1, y0, y1); b.slab(x0+T, x1-T, y0+T, y1-T, FL-0.12, FL, "wood_light", None, "wood", planks="x"); b.slab(x0+T, x1-T, y0+T, y1-T, C, C+0.12, None, "white", "wood")
    vw = dict(casing="white", shutter="green")
    b.wall("F", y1, x0, x1, FL-0.02, H, [win(-2.95, 1.05, **vw), door(-0.25, "front", "panel", mat="green", ext=True), win(2.35, 1.05, flowers=True, **vw)])
    b.wall("B", y0, x0, x1, FL-0.02, H, [door(-2.75, "back", "plank", mat="wood", ext=True), win(-0.35, 1.05, **vw), win(2.65, 1.0, **vw)])
    b.wall("L", x0, y0+T, y1-T, FL-0.02, H, [win(-1.6, 1.0, **vw), win(2.75, 0.9, fire=False, **vw)])
    b.wall("R", x1, y0+T, y1-T, FL-0.02, H, [win(-1.75, 1.0, fire=False, **vw), win(2.1, 1.0, **vw)])
    # inside
    b.iwall("F", 0.45, x0+T, x1-T, FL, C, [door(-0.25, "to_living", leaf=False)])
    b.iwall("R", -1.35, 0.45+TI/2, y1-T, FL, C, [door(2.05, "to_kitchen", leaf=False)]); b.iwall("R", 0.85, 0.45+TI/2, y1-T, FL, C, [door(2.05, "to_bed1", "panel", "out", mat="white")])
    b.iwall("R", 1.05, y0+T, 0.45-TI/2, FL, C, [door(-0.75, "to_bed2", "panel", "out", mat="white")])
    b.nav("hall", -0.25, 2.05); b.nav("kitchen", -2.6, 2.05); b.nav("bed1", 2.1, 2.05); b.nav("living", -0.25, -0.75); b.nav("lback", -2.75, -2.6); b.nav("bed2", 2.35, -0.75)
    b.path("front", "hall", "to_living", "living", "lback", "back"); b.path("hall", "to_kitchen", "kitchen"); b.path("hall", "to_bed1", "bed1"); b.path("living", "to_bed2", "bed2")
    b.gable(x0, x1, y0, y1, H, 38, style="tile", mat="roof_tile", gutter="roof_metal", pipes="l", barge="white")
    b.gable_end("R", x1, y0, y1, H, 38, mat="wood"); b.gable_end("L", x0, y0, y1, H, 38, mat="wood")
    b.chimney(-3.0, 0.9, 5.0, 7.35)
    with b.side("F", y1):
        with b.at(-0.25, 0, FL): b.stoop(2.3, 1.05)
        with b.at(-0.25, 0, 0): o_porch(b, 2.15, 1.05, 2.80, pitch=30, barge="white")
        with b.at(0.80, 0, 0): o_lantern(b, 2.1)
        b.bare(4.0, 0.85, 0.9, 0.9)
        with b.at(-2.95, 0.10, 0): o_bench(b)
    with b.side("B", y0):
        with b.at(2.75, 0, FL): b.stoop(1.7, 0.9)
        b.bare(0.95, 0.75, 1.0, 0.6); o_meter(b, 4.0)
    with b.side("L", x0): b.bare(1.0, 2.45, 1.1, 0.8); o_barrel(b, 3.55, 0.45)
    with b.side("R", x1):
        with b.at(0.1, 0.02, 0): o_woodpile(b, 1.9, 1.15)
    # furniture
    with b.at(-3.35, 0.45+TI/2, FL): f_stove(b, 1.35, 0.95, 1.3, C-FL)
    with b.at(x0+T, 2.55, FL, -90): f_kitchen(b, 1.5)
    with b.at(-1.95, y1-T-0.55, FL): f_table(b, 0.7, 0.7)
    with b.at(x1-T, 1.04, FL, 90): f_bed(b, 1.05, 2.0, cover="blue", loot=True)
    with b.at(x1-T, 3.2, FL, 90): f_wardrobe(b, 0.95)
    with b.at(1.5, 0.45+TI/2, FL): f_cabinet(b, 0.8)
    with b.at(-1.9, -1.5, FL): f_rug(b, 2.6, 1.7)
    with b.at(-2.6, -0.95, FL): f_table(b, 1.4, 0.8, items=False)
    for x, y, a in ((-2.9, -1.55, 0), (-1.65, -0.95, 90)):
        with b.at(x, y, FL, a): f_chair(b)
    with b.at(0.99, -2.75, FL, 90): f_sofa(b, 1.6, 0.8, "red")
    with b.at(-1.4, y0+T, FL): f_tv(b)
    with b.at(0.6, 0.45-TI/2, FL, 180): f_shelf(b, 0.6, 0.3)
    with b.at(3.65, 0.45-TI/2, FL, 180): f_bed(b, 1.0, 2.0, cover="green")
    with b.at(1.05+TI/2, -2.75, FL, -90): f_cabinet(b, 0.9, 0.42)
    with b.at(x1-T, -3.2, FL, 90): f_wardrobe(b, 0.9)
    for x, y in ((-0.25, 2.2), (-2.6, 2.05), (2.5, 2.1), (-1.6, -1.5), (2.6, -1.7)): f_lamp(b, x, y, C)
    with b.at(0, 0.45-TI/2, FL, 180): f_portrait(b, 1.75, 1.7)
    b.pos(-0.25, 1.2, to=(-0.25, 4)); b.pos(-2.3, 1.5, to=(-0.3, 2.05)); b.pos(1.55, 2.9, to=(-0.2, 2.0)); b.pos(-0.4, -2.6, to=(-0.25, 0.45)); b.pos(-3.6, -2.6, to=(0.5, -0.8)); b.pos(2.0, -0.2, to=(1.1, -0.75))
    b.finish(9000)
def house_b():
    """One storey, pale blue plaster, corrugated slate roof whose front slope covers a deep wooden porch. Living room, two bedrooms, kitchen with back door."""
    b = Bld("house_b", 1.2, 9); x0, x1, y0, y1 = -5.0, 5.0, -3.5, 3.5; H = 3.05; C = FL+2.60; yp = 1.9; xw = 1.3; ye = "plaster_c"
    b.base(x0, x1, y0, y1, size=(0.7, 0.36)); b.slab(x0+T, xw+T, y0+T, yp-T, FL-0.12, FL, "wood", None, "wood", planks="x", step=0.4); b.slab(xw+T, x1-T, y0+T, y1-T, FL-0.12, FL, "wood", None, "wood", planks="x", step=0.4)
    b.slab(x0-0.06, xw, yp-0.02, y1+0.11, FL-0.10, FL+0.004, "wood_light", None, "wood", planks="y", step=0.24, sides="f"); b.slab(x0+T, x1-T, y0+T, y1-T, C, C+0.12, None, "wood_light", "wood")
    vw = dict(casing="white", shutter="blue"); wb = dict(mo=ye, mi="plaster")
    b.wall("F", y1, xw, x1, FL-0.02, H, [win(3.15, 1.5, 1.3, 0.85, casing="white", flowers=True)], **wb); b.wall("F", yp, x0, xw, FL-0.02, C+0.1, [win(-3.9, 1.05, **vw), door(-1.3, "front", "glazed", mat="white", reach=0.9), ], ends="l", **wb)
    b.wall("L", xw, yp-T, y1-T, FL-0.02, H, [], ends="", **wb); b.wall("L", x0, y0+T, yp-T, FL-0.02, H, [win(-0.55, 1.05, **vw)], **wb)
    b.wall("R", x1, y0+T, y1-T, FL-0.02, H, [win(1.75, 1.05, **vw), win(-1.9, 1.05, **vw)], **wb); b.wall("B", y0, x0, x1, FL-0.02, H, [win(-3.55, 1.05, **vw), win(-0.45, 1.05, **vw), door(3.55, "back", "plank", mat="blue", ext=True)], **wb)
    b.iwall("R", -2.3, y0+T, yp-T, FL, C, [door(-1.35, "to_bed1", "panel", "in", mat="white")]); b.iwall("R", 1.45, y0+T, yp-T, FL, C, [door(-2.05, "to_kitchen", leaf=False), door(0.85, "to_bed2", "panel", "out", mat="white")])
    b.iwall("F", 0.0, 1.45+TI/2, x1-T, FL, C)
    b.nav("porch", -1.3, 2.75); b.nav("steps", -1.3, 5.0, 0, out=True); b.nav("living", -1.3, 0.6); b.nav("lmid", 0.0, 0.5); b.nav("lback", 0.0, -2.05); b.nav("lbed", -1.4, -1.35); b.nav("bed1", -3.3, -1.35); b.nav("kitchen", 2.7, -2.05); b.nav("kback", 3.55, -2.4); b.nav("bed2", 2.4, 1.6)
    b.path("steps", "porch", "front", "living", "lmid", "lback", "to_kitchen", "kitchen", "kback", "back"); b.path("living", "lbed", "to_bed1", "bed1"); b.path("lbed", "lback"); b.path("lmid", "to_bed2", "bed2")
    b.gable(x0, x1, y0, y1, H, 35, style="shifer", mat="roof_slate", barge="blue", oe=0.5, gutter="roof_metal", pipes="r")
    for sd, x in (("R", x1), ("L", x0)): b.gable_end(sd, x, y0, y1, H, 35, mat="wood_light", style="siding")
    b.chimney(1.9, -1.2, 4.0, 6.7, 0.7, 0.5, pots=2)
    # porch
    with b.side("F", y1):
        with b.at(-1.3, 0.09, FL): b.stoop(1.9, 0.03, mat="wood_light", cls="wood")
    for x in (x0+0.10, -2.35, -0.25, xw-0.12):
        b.box(x-0.07, x+0.07, 3.33, 3.47, FL, 2.86, "white", "wood", 0.015, "du"); b.box(x-0.11, x+0.11, 3.29, 3.51, 2.72, 2.80, "white")
        for q in (-1, 1):
            if x+q*0.6 > x0 and x+q*0.6 < xw: b.beam((x+q*0.05, 3.40, 2.42), (x+q*0.48, 3.40, 2.84), 0.06, 0.09, "white")
    b.box(x0, xw, 3.32, 3.48, 2.84, 3.02, "white", "wood")
    for p in ([(x0+0.10, 3.4), (-2.35, 3.4)], [(-0.25, 3.4), (xw-0.12, 3.4)], [(x0+0.10, 3.4), (x0+0.10, yp+0.05)]): b.rail([(x, y, FL) for x, y in p], 0.9, "white", step=9, bal=True, mid=False)
    with b.at(-4.35, yp, FL): o_bench(b, 1.0, "wood_light")
    with b.side("F", yp):
        with b.at(-2.2, 0, 0): o_lantern(b, 2.2)
    with b.side("L", x0): o_dish_at(b, 1.0, 2.35)
    with b.side("R", x1):
        with b.at(-0.15, 0.02, 0): o_woodpile(b, 1.5, 0.95)
        b.bare(2.9, 0.9, 1.0, 0.8)
    with b.side("B", y0):
        with b.at(-3.55, 0, FL): b.stoop(1.7, 0.9)
        b.bare(1.9, 1.0, 1.1, 0.9); b.bare(-1.6, 2.6, 0.9, 0.6); o_barrel(b, -4.75, 0.42, "rust")
    # furniture
    with b.at(1.45-TI/2, -0.75, FL, 90): f_stove(b, 1.2, 0.8, 1.25, C-FL)
    with b.at(-0.6, -0.55, FL): f_rug(b, 2.0, 1.5, "blue", "white")
    with b.at(-2.3+TI/2, 0.95, FL, -90): f_shelf(b, 0.9, 0.32)
    with b.at(-1.55, y0+T, FL): f_tv(b)
    with b.at(-2.3+TI/2, -2.75, FL, -90): f_cabinet(b, 0.7, 0.4)
    with b.at(-2.3-TI/2-0.5, yp-T, FL, 180): f_bed(b, 1.0, 1.9, cover="red", loot=True)
    with b.at(x0+T, -2.7, FL, -90): f_wardrobe(b, 0.9)
    with b.at(-2.3-TI/2, -2.8, FL, 90): f_cabinet(b, 0.7, 0.4)
    with b.at(3.9, -TI/2, FL, 180): f_kitchen(b, 1.5)
    with b.at(2.55, -TI/2, FL, 180): f_fridge(b)
    with b.at(2.2, y0+T+0.42, FL): f_table(b, 1.1, 0.7)
    with b.at(x1-T, 0.62, FL, 90): f_bed(b, 1.0, 2.0, cover="yellow")
    with b.at(xw+T, 2.7, FL, -90): f_wardrobe(b, 0.9)
    with b.at(x1-T, 2.9, FL, 90): f_cabinet(b, 0.5, 0.4)
    for x, y in ((-0.4, -0.4), (-3.5, -0.9), (3.0, -1.6), (3.0, 1.7), (-1.8, 2.7)): f_lamp(b, x, y, C)
    b.pos(-3.3, 2.65, to=(-3.3, 9)); b.pos(0.55, 2.7, to=(0.5, 9)); b.pos(-1.5, -0.2, to=(1.4, -2)); b.pos(0.8, 1.15, to=(-1.3, 1.9)); b.pos(-3.75, 0.15, to=(-2.3, -1.35)); b.pos(2.0, -1.25, to=(3.5, -3.5)); b.pos(2.6, 2.1, to=(1.4, 0.85))
    b.finish(9000)

def o_dish_at(b, x, z):
    with b.at(x, 0, z): o_dish(b)

def house_c():
    """Two storeys: brick below, cream plaster above, seamed metal hip roof, balcony over the entrance. Central stair hall with four rooms per floor."""
    b = Bld("house_c", 1.2, 4); x0, x1, y0, y1 = -4.5, 4.5, -4.5, 4.5; F1 = FL+3.0; H = F1+2.85; C0 = F1-0.2; C1 = F1+2.62; X = 1.415; g = TI/2
    b.base(x0, x1, y0, y1, mat="concrete", cls="concrete", style="plain"); b.slab(x0+T, x1-T, y0+T, y1-T, FL-0.12, FL, "wood_light", None, "wood", planks="y")
    b.slab(x0+T, x1-T, y0+T, y1-T, C0, F1, "wood_light", "white", "wood", holes=[(-1.35, -0.2, -1.85, 1.55)], edge="white", planks="y"); b.slab(x0+T, x1-T, y0+T, y1-T, C1, C1+0.12, None, "white", "wood")
    lo = dict(mo="brick", mi="plaster", me="plaster"); w0 = dict(style="plain", sillout="concrete"); w1 = dict(casing="white")
    wl = [b.wall("F", y1, x0, x1, FL-0.02, F1, [win(-2.85, 1.3, **w0), door(0.58, "front", "panel", mat="wood", ext=True), win(2.9, 1.3, **w0)], **lo), b.wall("B", y0, x0, x1, FL-0.02, F1, [win(-2.85, 1.2, **w0), door(-0.55, "back", "metal", mat="metal_worn", ext=True), win(2.85, 1.2, **w0)], **lo),
          b.wall("L", x0, y0+T, y1-T, FL-0.02, F1, [win(2.2, 1.2, **w0), win(-2.2, 1.2, **w0)], **lo), b.wall("R", x1, y0+T, y1-T, FL-0.02, F1, [win(2.5, 1.2, **w0), win(-2.4, 1.2, fire=False, **w0)], **lo)]
    b.wall("F", y1, x0, x1, F1, H, [win(-2.85, 1.05, **w1), door(0.58, "balcony", "glazed", mat="white"), win(2.9, 1.05, **w1)], fl=F1); b.wall("B", y0, x0, x1, F1, H, [win(-2.85, 1.05, **w1), win(0.0, 0.9, **w1), win(2.85, 1.05, **w1)], fl=F1)
    b.wall("L", x0, y0+T, y1-T, F1, H, [win(2.2, 1.05, **w1), win(-2.2, 1.05, fire=False, **w1)], fl=F1); b.wall("R", x1, y0+T, y1-T, F1, H, [win(2.5, 1.05, fire=False, **w1), win(-2.4, 1.05, **w1)], fl=F1)
    for j, sd, ps in zip(wl, "FBLR", (y1, y0, x0, x1)):
        with b.side(sd, ps):
            b.bricks(j["u0"], j["u1"], FL, F1-0.05, 42 if sd in "FB" else 30, holes=j["holes"], tint=(0.45, 1.0))
            for h in j["holes"]:       # soldier course over the openings
                n = max(3, round((h[1]-h[0]+0.3)/0.13))
                for i in range(n): u = h[0]-0.15+(h[1]-h[0]+0.3)*i/n; w = (h[1]-h[0]+0.3)/n; b.quad([(u+0.008, 0.02, h[3]+0.02), (u+w-0.008, 0.02, h[3]+0.02), (u+w-0.008, 0.02, h[3]+0.28), (u+0.008, 0.02, h[3]+0.28)], "brick", (0, 1, 0), tint=b.rt(0.7, 1))
    b.cornice(x0, x1, y0, y1, F1-0.10, "white", 0.16, 0.07)
    # inside
    b.iwall("R", -X, y0+T, y1-T, FL, C0, [door(3.35, "a1", "panel", "in", mat="white"), door(-3.0, "a2", leaf=False)]); b.iwall("R", X, y0+T, y1-T, FL, C0, [door(2.3, "a3", leaf=False), door(-2.3, "a4", "panel", "out", mat="white")])
    b.iwall("F", 0.4, x0+T, -X-g, FL, C0); b.iwall("F", -0.4, X+g, x1-T, FL, C0)
    b.iwall("R", -X, y0+T, y1-T, F1, C1, [door(3.05, "u1", "panel", "in", mat="white", fl=F1), door(-3.0, "u2", "panel", "in", mat="white")], fl=F1); b.iwall("R", X, y0+T, y1-T, F1, C1, [door(2.3, "u3", "panel", "out", mat="white"), door(-2.3, "u4", leaf=False)], fl=F1)
    b.iwall("F", 0.4, x0+T, -X-g, F1, C1, fl=F1); b.iwall("F", -0.4, X+g, x1-T, F1, C1, fl=F1)
    b.flight(-0.775, 2.35, FL, F1, 180, 1.15, 16, 0.28, "wood", ids=("s0", "s1"), under="fill", rails="l", side="white")
    b.rail([(-0.16, -1.85, F1), (-0.16, 1.59, F1), (-1.33, 1.59, F1)], 0.95, "wood")
    b.nav("h0", 0.58, 3.05); b.nav("h1", 0.58, 2.3); b.nav("h2", 0.58, -2.3); b.nav("h3", -0.55, -3.0); b.nav("h4", 0.5, -3.0)
    b.path("front", "h0", "h1", "h2", "h4", "h3", "back"); b.path("h0", "s0"); b.path("h1", "a3"); b.path("h2", "a4"); b.path("h3", "a2"); b.path("s0", "a1")
    b.nav("r1", -2.6, 3.0); b.nav("r2", -2.75, -2.0); b.nav("r3", 2.75, 2.0); b.nav("r4", 2.6, -2.3); b.path("a1", "r1"); b.path("a2", "r2"); b.path("a3", "r3"); b.path("a4", "r4")
    b.nav("t1", 0.58, -2.3, F1); b.nav("t2", 0.62, 2.3, F1); b.nav("t3", 0.58, 3.05, F1); b.nav("t4", -0.6, 3.05, F1); b.nav("t0", -0.6, -3.0, F1); b.path("s1", "t1", "t2", "t3", "t4", "u1"); b.path("s1", "t0", "u2"); b.path("t2", "u3"); b.path("t1", "u4"); b.path("t3", "balcony")
    b.nav("q1", -2.6, 2.6, F1); b.nav("q2", -2.75, -2.6, F1); b.nav("q3", 2.75, 2.0, F1); b.nav("q4", 2.7, -2.3, F1); b.path("u1", "q1"); b.path("u2", "q2"); b.path("u3", "q3"); b.path("u4", "q4")
    # balcony
    b.box(-0.95, 2.1, y1, y1+1.25, F1-0.16, F1, "concrete", "concrete", 0.02, "b"); b.nav("bal", 0.58, y1+0.62, F1); b.path("balcony", "bal")
    for (ax, ay), (bx, by), yw in (((2.03, y1+1.20), (-0.88, y1+1.20), 0), ((-0.91, y1), (-0.91, y1+1.2), 90), ((2.06, y1+1.2), (2.06, y1), -90)):       # planked parapet
        L = math.hypot(bx-ax, by-ay)
        with b.at((ax+bx)/2, (ay+by)/2, F1, yw): b.box(-L/2, L/2, -0.03, 0.01, -0.10, 0.94, "wood", "wood", skip="d"); b.box(-L/2-0.04, L/2+0.04, -0.06, 0.06, 0.94, 1.0, "white", "wood"); b.boards(-L/2, L/2, -0.14, 0.90, w=0.17, mat="wood", d=0.022); b.beam((-L/2, 0.045, 0.62), (L/2, 0.045, 0.62), 0.04, 0.09, "white"); b.beam((-L/2, 0.045, 0.08), (L/2, 0.045, 0.08), 0.04, 0.09, "white")
    for x in (-0.82, 1.97): b.box(x-0.09, x+0.09, y1+0.98, y1+1.16, DEEP, F1-0.16, "concrete", "concrete", 0.02, "du")
    with b.side("F", y1):
        with b.at(0.58, 0, FL): b.stoop(2.6, 1.0)
        with b.at(1.75, 0, 0): o_lantern(b, 2.2)
        b.bare(-4.0, F1+0.75, 0.8, 0.9, bed="concrete_dark")
    with b.side("B", y0):
        with b.at(0.55, 0, FL): b.stoop(1.7, 0.9)
        with b.at(0.55, 0, 0): o_canopy(b, 1.8, 0.9, 2.72, "roof_metal", "seam")
        o_meter(b, 1.6)
    with b.side("L", x0): b.bare(3.2, F1+0.6, 1.1, 0.8)
    with b.side("R", x1):
        with b.at(-0.1, 0.02, 0): o_woodpile(b, 1.7, 1.0)
    b.hip(x0, x1, y0, y1, H, 33, 0.6, "seam", "roof_metal", gutter="roof_metal"); b.chimney(2.4, -0.9, H-0.5, 9.75, 0.6, 0.6); o_antenna(b, -1.0, -1.6, 8.0, 2.0)
    # furniture: ground floor
    with b.at(x0+T, 1.05, FL, -90): f_sofa(b, 1.2, 0.8, "green")
    with b.at(-2.2, 0.4+g, FL): f_tv(b)
    with b.at(-2.9, 2.0, FL): f_rug(b, 1.4, 1.4, "red")
    with b.at(-2.9, 0.4-g, FL, 180): f_kitchen(b, 1.7)
    with b.at(-1.85, 0.4-g, FL, 180): f_fridge(b)
    with b.at(-3.7, -3.6, FL): f_table(b, 0.8, 0.8)
    with b.at(2.6, -0.4+g, FL): f_shelf(b, 1.2, 0.34)
    with b.at(x1-T, 0.75, FL, 90): f_cabinet(b, 0.9)
    with b.at(3.5, -1.0, FL, 25): f_crate(b, 0.7, 0.5, 0.45)
    with b.at(x1-T, -3.6, FL, 90): f_wardrobe(b, 1.0)
    with b.at(1.9, y0+T, FL): f_crate(b)
    # upper floor
    with b.at(x0+T, 1.02, F1, -90): f_bed(b, 1.0, 1.9, cover="blue", loot=True)
    with b.at(-1.9, 0.4+g, F1): f_wardrobe(b, 0.8)
    with b.at(x0+T, -1.25, F1, -90): f_wardrobe(b, 1.0)
    with b.at(-2.2, 0.4-g, F1, 180): f_cabinet(b, 1.0)
    with b.at(3.65, -0.4+g, F1): f_bed(b, 1.0, 2.0, cover="green")
    with b.at(x1-T, -0.95, F1, 90): f_shelf(b, 0.9, 0.32)
    with b.at(X-g, 0.3, F1, 90): f_portrait(b, 0, 1.6, skin="blue", hat="black")
    for x, y, z in ((0.6, 1.4, C0), (-2.9, 2.3, C0), (-2.9, -2.0, C0), (2.8, 1.9, C0), (0.6, 0.6, C1), (2.8, 1.9, C1)): f_lamp(b, x, y, z)
    for x, y, z, to in ((0.95, 1.2, FL, (0.58, 4.5)), (-2.0, 1.65, FL, (-1.4, 3.3)), (-2.1, -3.7, FL, (-1.4, -3)), (3.5, 3.2, FL, (1.4, 2.3)), (2.0, -1.0, FL, (1.4, -2.3)), (0.9, 0.3, F1, (-0.7, 2)), (0.3, -3.6, F1, (-0.77, -1.8)), (-2.3, 3.75, F1, (-1.4, 3)), (-3.4, -3.65, F1, (-1.4, -3)), (3.6, 3.4, F1, (1.4, 2.3)), (2.0, -1.0, F1, (1.4, -2.3))): b.pos(x, y, z, to=to)
    b.pos(1.5, y1+0.65, F1, 0); b.pos(-0.35, y1+0.65, F1, 0)
    b.finish(9000)

def cottage():
    """Log cabin with a steep shingle roof, carved blue window frames and a tiny porch. One big room with a stove, one bedroom."""
    b = Bld("cottage", 1.0, 8); x0, x1, y0, y1 = -3.5, 3.5, -3.0, 3.0; t = 0.24; H = 2.92; C = FL+2.5; xr = 1.15
    b.base(x0-0.02, x1+0.02, y0-0.02, y1+0.02, size=(0.55, 0.40), proud=0.07); b.slab(x0+t, x1-t, y0+t, y1-t, FL-0.12, FL, "wood_light", None, "wood", planks="x"); b.slab(x0+t, x1-t, y0+t, y1-t, C, C+0.12, None, "white", "wood")
    vw = dict(casing="blue", frame="white", sillout="blue"); kw = dict(mo="wood_dark", mi="wood_light", t=t, cls="wood", skin=0.085)
    js = [("F", y1, b.wall("F", y1, x0, x1, FL-0.02, H, [door(-1.9, "front", "plank", mat="wood_light", frame="blue", ext=True), win(0.35, 0.95, 1.2, 0.95, shutter="white", **vw), win(2.5, 0.9, 1.2, 0.95, shutter="white", **vw)], **kw)), ("B", y0, b.wall("B", y0, x0, x1, FL-0.02, H, [win(-1.2, 0.95, 1.2, 0.95, **vw), win(2.35, 0.9, 1.2, 0.95, **vw)], **kw)),
          ("L", x0, b.wall("L", x0, y0+t, y1-t, FL-0.02, H, [win(-0.6, 0.95, 1.2, 0.95, **vw)], **kw)), ("R", x1, b.wall("R", x1, y0+t, y1-t, FL-0.02, H, [win(0.9, 0.95, 1.2, 0.95, **vw)], **kw))]
    n = 10; dia = (H-FL)/n
    for sd, ps, j in js:
        with b.side(sd, ps):
            half = 0.0 if sd in "FB" else 0.5; e = 0.0 if sd in "FB" else t; u0, u1 = j["u0"]-e, j["u1"]+e
            for i in range(-1 if half else 0, n):
                za = FL+(i+half)*dia; zb = za+dia; zm = (za+zb)/2; za2, zb2 = max(za, FL-0.02), min(zb, H)
                if zb2-za2 < 0.05: continue
                tn = b.rt(0.62, 1.0); d = 0.085; prof = [(0.0, za2), (d*0.8, za2+(zb2-za2)*0.18), (d, zm if za2 == za and zb2 == zb else (za2+zb2)/2), (d*0.8, zb2-(zb2-za2)*0.18), (0.0, zb2)]
                for a, c in minus(u0, u1, [h[:2] for h in [(q[0]-0.02, q[1]+0.02, q[2], q[3]) for q in j["holes"]] if h[2]-0.03 < zm < h[3]+0.03]):
                    vs = [(u, y, z) for u in (a, c) for y, z in prof]; b.raw(vs, [(q, q+1, 6+q, 5+q) for q in range(4)], "wood", None, [tn*0.6, tn, tn, tn, tn*0.6]*2)
                if 0 <= i+half and zb <= H+0.01:         # crossed log ends
                    for sx, u in ((-1, u0), (1, u1)):
                        L = 0.24+b.rnd.uniform(-0.03, 0.05); r = dia*0.5; ring = [(-t*0.5+r*math.cos(2*math.pi*(q+0.5)/6), zm+r*math.sin(2*math.pi*(q+0.5)/6)) for q in range(6)]
                        vs = [(uu, y, z) for uu in (u, u+sx*L) for y, z in ring]; fs = [(q, (q+1) % 6, 6+(q+1) % 6, 6+q) for q in range(6)]; b.raw(vs, [f if sx > 0 else f[::-1] for f in fs], "wood", None, tn); b.quad(vs[6:], "wood_light", (sx, 0, 0), tint=b.rt(0.7, 1))
    # inside: planked partition
    b.iwall("R", xr, y0+t, y1-t, FL, C, [door(-1.15, "to_bed", "plank", "out", mat="wood", frame="wood")], m="plaster", cls="wood")
    b.nav("in", -1.9, 1.75); b.nav("mid", -0.3, -0.7); b.nav("mid2", 0.2, -1.15); b.nav("bed", 2.2, -1.15); b.path("front", "in", "mid", "mid2", "to_bed", "bed")
    b.gable(x0, x1, y0, y1, H, 45, "y", 0.5, 0.55, "shingle", "wood_dark", barge="blue", under="wood")
    b.gable_end("F", y1, x0, x1, H, 45, 0.14, "wood", w=0.2); b.gable_end("B", y0, x0, x1, H, 45, 0.14, "wood", w=0.2)
    for sd, ps in (("F", y1), ("B", y0)):      # carved trim: row of points under the gable
        with b.side(sd, ps):
            b.box(x0-0.1, x1+0.1, 0.0, 0.11, H-0.10, H+0.03, "blue", skip="b")
            for i in range(26): u = x0+0.02+(x1-x0-0.04)*i/26; w = (x1-x0-0.04)/26; b.quad([(u, 0.085, H-0.10), (u+w, 0.085, H-0.10), (u+w/2, 0.085, H-0.24)], "white", (0, 1, 0))
    b.chimney(-2.35, -1.7, 3.6, 6.9, 0.62, 0.55, "stone", cls="stone")
    with b.side("F", y1):
        with b.at(-1.9, 0, FL): b.stoop(1.75, 1.05, mat="wood_light", cls="wood")
        with b.at(-1.9, 0, 0): o_porch(b, 1.8, 1.1, 2.74, pitch=40, mat="wood_dark", style="shingle", barge="blue", frame="wood_light", back=-0.16, front="siding", fmat="wood_light")
        with b.at(1.35, 0.1, 0): o_bench(b, 1.3, "wood_light")
    with b.side("R", x1):
        with b.at(1.4, 0.10, 0): o_woodpile(b, 1.8, 1.3)
    with b.side("L", x0): o_barrel(b, 2.0, 0.5, "wood"); b.beam((1.0, 0.62, 0), (1.0, 0.12, 2.3), 0.05, 0.05, "wood_light"); b.beam((0.55, 0.62, 0), (0.55, 0.12, 2.3), 0.05, 0.05, "wood_light"); [b.beam((0.55, 0.62-0.5*q, 2.3*q), (1.0, 0.62-0.5*q, 2.3*q), 0.035, 0.035, "wood_light") for q in (0.12, 0.27, 0.42, 0.57, 0.72, 0.87)]
    # furniture
    with b.at(-2.35, y0+t, FL): f_stove(b, 1.5, 1.05, 1.35, C-FL)
    with b.at(0.35, 1.25, FL): f_table(b, 1.1, 0.75, loot=True)
    with b.at(0.35, 0.6, FL, 0): f_chair(b)
    with b.at(xr-TI/2, 0.05, FL, 90): f_shelf(b, 0.8, 0.3)
    with b.at(-1.1, 0.5, FL): f_rug(b, 1.5, 1.1, "green", "yellow")
    with b.at(x1-t, -0.45, FL, 90): f_wardrobe(b, 0.9)
    with b.at(x1-t, -2.35, FL, 90): f_cabinet(b, 0.7, 0.4)
    with b.at(xr+TI/2+0.46, 2.3, FL, 180): f_bed(b, 0.9, 1.9, cover="red")
    with b.at(xr-TI/2, -2.2, FL, 90): f_portrait(b, 0, 1.55, skin="green", hat="red")
    for x, y in ((-0.9, 0.4), (2.3, -0.5)): f_lamp(b, x, y, C)
    b.pos(-0.75, 1.4, to=(-1.9, 3)); b.pos(0.3, -2.2, to=(-1.9, 3)); b.pos(2.3, -1.9, to=(1.2, -1.15))
    b.finish(9000)

def house_d():
    """Large two-storey farmhouse: ochre plaster, stone quoins, tiled cross-gable roof, two-storey bay, balcony over the entrance, winder stair with a landing."""
    b = Bld("house_d", 1.3, 12); b.tile = 2.4; b.lite = True; x0, x1, y0, yf, y1 = -6.0, 6.0, -4.5, 3.3, 4.5; bx0, bx1 = 1.6, 5.4; F1 = FL+3.0; H = F1+2.85; C0 = F1-0.2; C1 = F1+2.62; g = TI/2; hx0, hx1 = -1.6, 0.9; ZL = FL+1.5; ys = -1.05; yl = ys-7*0.28
    b.base(x0, x1, y0, yf, size=(1.3, 0.4)); b.base(-2.2, bx1, yf, y1, size=(1.3, 0.4))
    b.slab(x0+T, x1-T, y0+T, yf-T, FL-0.12, FL, "wood_light", None, "wood", planks="x", step=0.4); b.slab(bx0+T, bx1-T, yf-T, y1-T, FL-0.12, FL, "wood_light", None, "wood", planks="x", step=0.4, lines=False); b.slab(-2.2, bx0+0.02, yf-0.02, y1+0.03, FL-0.1, FL+0.004, "stone", None, "stone")
    b.slab(x0+T, x1-T, y0+T, yf-T, C0, F1, "wood_light", "white", "wood", holes=[(hx0, hx1, y0+T, ys)], edge="white", planks="x", step=0.4); b.slab(bx0+T, bx1-T, yf-T, y1-T, C0, F1, "wood_light", "white", "wood", lines=False, planks="x", step=0.4)
    b.slab(x0+T, x1-T, y0+T, yf-T, C1, C1+0.12, None, "white", "wood"); b.slab(bx0+T, bx1-T, yf-T, y1-T, C1, C1+0.12, None, "white", "wood", lines=False)
    pl = "plaster_b"; vw = dict(casing="white", shutter="wood_dark"); vn = dict(casing="white"); kw = dict(mo=pl, mi="plaster"); ku = dict(mo=pl, mi="plaster", fl=F1)
    b.wall("F", yf, x0, bx0, FL-0.02, F1, [win(-4.0, 1.1, **vw), door(-0.35, "front", "panel", mat="wood")], **kw); b.wall("F", yf, bx1, x1, FL-0.02, F1, **kw); b.wall("F", y1, bx0, bx1, FL-0.02, F1, [win(3.5, 1.9, flowers=True, **vn)], **kw)
    b.wall("L", bx0, yf-T, y1-T, FL-0.02, F1, **kw); b.wall("R", bx1, yf-T, y1-T, FL-0.02, F1, **kw)
    b.wall("L", x0, y0+T, yf-T, FL-0.02, F1, [win(2.0, 1.0, **vw), win(-2.6, 1.0, fire=False, **vn)], **kw); b.wall("R", x1, y0+T, yf-T, FL-0.02, F1, [win(1.0, 1.0, **vw), win(-2.6, 1.0, **vn)], **kw)
    b.wall("B", y0, x0, x1, FL-0.02, F1, [door(-4.4, "back", "plank", mat="wood", ext=True), win(-2.95, 1.0, **vn), win(3.4, 1.0, **vn)], **kw)
    b.wall("F", yf, x0, bx0, F1, H, [win(-4.0, 1.1, **vw), door(-0.35, "balcony", "glazed", mat="white")], **ku); b.wall("F", yf, bx1, x1, F1, H, **ku); b.wall("F", y1, bx0, bx1, F1, H, [win(3.5, 1.5, **vw)], **ku)
    b.wall("L", bx0, yf-T, y1-T, F1, H, **ku); b.wall("R", bx1, yf-T, y1-T, F1, H, **ku)
    b.wall("L", x0, y0+T, yf-T, F1, H, [win(2.0, 1.0, **vw), win(-2.2, 1.0, fire=False, **vn)], **ku); b.wall("R", x1, y0+T, yf-T, F1, H, [win(1.0, 1.0, fire=False, **vw), win(-2.6, 1.0, **vn)], **ku)
    b.wall("B", y0, x0, x1, F1, H, [win(-3.7, 1.0, **vn), win(-0.35, 1.0, 1.36, 0.35, fire=False, **vn), win(3.4, 1.0, **vn)], **ku)
    # partitions
    b.iwall("R", hx0-g, y0+T, yf-T, FL, C0, [door(0.95, "to_living", leaf=False)]); b.iwall("R", hx1+g, y0+T, yf-T, FL, C0, [door(0.95, "to_dining", leaf=False)])
    b.iwall("F", -0.6, x0+T, hx0-TI, FL, C0, [door(-3.4, "to_kitchen", leaf=False)]); b.iwall("F", -0.95, hx1+TI, x1-T, FL, C0, [door(2.4, "to_study", "panel", "in", mat="white")])
    dw = dict(style="panel", mat="white"); b.iwall("R", hx0-g, y0+T, yf-T, F1, C1, [door(1.65, "to_u1", swing="in", **dw), door(-0.34, "to_u2", leaf=False)], fl=F1); b.iwall("R", hx1+g, y0+T, yf-T, F1, C1, [door(1.65, "to_u3", swing="out", **dw), door(-0.34, "to_u4", swing="out", **dw)], fl=F1)
    b.iwall("F", 0.45, x0+T, hx0-TI, F1, C1, fl=F1); b.iwall("F", 0.45, hx1+TI, x1-T, F1, C1, fl=F1)
    # stairs: two flights with a landing at the back
    xa, xb = hx1-0.56, hx0+0.56; b.flight(xa, ys, FL, ZL, 180, 1.12, 8, 0.28, "wood", ids=("s0", "s1"), under="fill", rails="r", side="white", rmat="wood"); b.box(hx0, hx1, y0+T, yl, FL, ZL, "white", "wood", skip="lrbdu"); b.box(hx0, hx1, y0+T, yl, ZL-0.02, ZL, "wood", None, skip="lrbd")
    b.box(hx0, hx0+1.12, yl, ys, FL, ZL, "white", "wood", skip="lbdu"); b.flight(xb, yl, ZL, F1, 0, 1.12, 8, 0.28, "wood", ids=("s2", "s3"), under="fill", rails="r", side="white", rmat="wood"); b.rail([(hx0+1.20, ys+0.05, F1), (hx1-0.03, ys+0.05, F1)], 0.95)
    b.nav("hall", -0.35, 1.9); b.nav("hall2", -0.2, 0.95); b.nav("porch", -0.35, 3.95); b.nav("steps", -0.35, 6.1, 0, out=True); b.path("steps", "porch", "front", "hall", "hall2", "s0"); b.path("s1", "s2")
    b.nav("living", -3.4, 0.95); b.nav("kitchen", -3.4, -2.2); b.nav("kback", -4.4, -3.1); b.path("hall2", "to_living", "living", "to_kitchen", "kitchen", "kback", "back")
    b.nav("dining", 2.4, 0.95); b.nav("bay", 3.5, 2.6); b.nav("study", 2.4, -2.4); b.path("hall2", "to_dining", "dining", "bay"); b.path("dining", "to_study", "study")
    b.nav("up", -0.45, 0.2, F1); b.nav("up2", -0.35, 1.65, F1); b.nav("bal", -0.35, 3.9, F1); b.path("s3", "up", "up2", "balcony", "bal"); b.path("s3", "to_u2"); b.path("up", "to_u4"); b.path("up2", "to_u1"); b.path("up2", "to_u3")
    b.nav("u1", -3.2, 1.65, F1); b.nav("u2", -3.4, -1.2, F1); b.nav("u3", 2.5, 1.9, F1); b.nav("u3b", 3.5, 2.9, F1); b.nav("u4", 2.7, -1.2, F1); b.path("to_u1", "u1"); b.path("to_u2", "u2"); b.path("to_u3", "u3", "u3b"); b.path("to_u4", "u4")
    # balcony and entrance
    b.box(-2.2, bx0, yf, y1, F1-0.16, F1, "wood_light", "wood", skip="br"); b.box(-2.2, bx0, y1-0.16, y1, F1-0.34, F1-0.16, "wood_dark", "wood", skip="ru")
    for x in (-2.08, 1.50): b.box(x-0.09, x+0.09, y1-0.2, y1-0.02, FL, F1-0.34, "wood_dark", "wood", 0.02, "du"); b.beam((x, y1-0.11, F1-0.95), (x+(0.5 if x < 0 else -0.5), y1-0.11, F1-0.36), 0.09, 0.09, "wood_dark")
    b.rail([(-2.13, yf+0.04, F1), (-2.13, y1-0.07, F1), (bx0-0.05, y1-0.07, F1)], 0.95, "wood_dark", 0.08, 9, bal=0.24, mid=False)
    with b.side("F", y1):
        with b.at(-0.35, 0.05, FL): b.stoop(2.0, 0.06, mat="stone", cls="stone")
    with b.side("F", yf):
        with b.at(0.75, 0, 0): o_lantern(b, 2.2)
        b.bare(-5.35, 0.95, 0.8, 0.9)
    with b.side("B", y0):
        with b.at(4.4, 0, FL): b.stoop(1.8, 0.95)
        with b.at(4.4, 0, 0): o_canopy(b, 1.9, 0.95, 2.74, "roof_tile", "tile", "wood_dark")
        b.bare(1.0, 1.0, 1.2, 0.9); o_meter(b, 5.5)
    with b.side("R", x1):
        with b.at(0.9, 0.05, 0): o_woodpile(b, 1.2, 0.9)
    with b.side("L", x0): o_barrel(b, 2.7, 0.45, "green")
    # roofs
    b.quoins(x0, x1, y0, yf, FL, H-0.1, h=0.5, a=0.55, b=0.34); b.gable(x0, x1, y0, yf, H, 38, style="tile", mat="roof_tile", gutter="roof_metal", barge="wood_dark", front=[(x0-0.45, bx0-0.02, 0.55), (bx0-0.02, bx1+0.02, 0.0), (bx1+0.02, x1+0.45, 0.55)], pipes="l")
    b.gable(bx0, bx1, 1.2, y1, H, 38, "y", 0.4, 0.45, "tile", "roof_tile", barge="wood_dark"); b.gable_end("F", y1, bx0, bx1, H, 38, style="siding", mat="wood"); b.gable_end("R", x1, y0, yf, H, 38, mat="wood", style="siding"); b.gable_end("L", x0, y0, yf, H, 38, mat="wood", style="siding")
    b.chimney(-3.6, -1.1, H, 10.0, 0.75, 0.5, pots=2); o_antenna(b, 4.6, -1.6, 7.9, 2.0)
    # furniture
    with b.at(x0+T, 0.35, FL, -90): f_sofa(b, 1.6, 0.8, "green")
    with b.at(hx0-TI, 2.35, FL, 90): f_tv(b)
    with b.at(-4.1, 1.4, FL): f_rug(b, 1.9, 1.5, "red")
    with b.at(x0+T, -1.65, FL, -90): f_kitchen(b, 1.7)
    with b.at(hx0-TI, -3.5, FL, 90): f_fridge(b)
    with b.at(-2.45, -1.7, FL): f_table(b, 0.8, 1.2)
    with b.at(4.6, 0.0, FL): f_table(b, 1.0, 0.8, items=False)
    with b.at(5.35, 0.0, FL, 90): f_chair(b)
    with b.at(3.9, -0.95-g, FL, 180): f_shelf(b, 1.2, 0.34)
    with b.at(1.5, y0+T, FL): f_cabinet(b, 0.9)
    with b.at(5.1, -0.95-g, FL, 180): f_wardrobe(b, 1.0)
    with b.at(x0+T, 1.02, F1, -90): f_bed(b, 1.0, 1.8, cover="blue")
    with b.at(-3.2, 0.45+g, F1): f_cabinet(b, 0.8)
    with b.at(-4.6, 0.45-g, F1, 180): f_bed(b, 1.4, 1.95, cover="red", loot=True)
    with b.at(hx0-TI, -2.6, F1, 90): f_wardrobe(b, 1.1)
    with b.at(5.1, 0.45+g, F1): f_bed(b, 1.0, 1.9, cover="green")
    with b.at(4.9, 0.45-g, F1, 180): f_wardrobe(b, 1.0)
    with b.at(hx0, 0.6, F1, -90): f_portrait(b, 0, 1.6, skin="yellow")
    for x, y, z in ((-0.35, 1.2, C0), (-3.6, 1.0, C0), (-3.8, -2.4, C0), (3.4, 1.6, C0), (-0.35, 1.2, C1), (3.2, 2.0, C1)): f_lamp(b, x, y, z)
    for x, y, z, to in ((-1.2, 0.2, FL, (-0.35, 3)), (-2.3, 0.0, FL, (-1.6, 0.95)), (-3.35, -3.1, FL, (-4.4, -4.5)), (2.45, 3.4, FL, (0.9, 0.95)), (3.4, -3.0, FL, (2.4, -1)), (0.3, 2.4, F1, (-1.0, -1)), (-2.3, 2.5, F1, (-1.6, 1.6)), (-5.0, -3.3, F1, (-1.6, -0.3)), (4.6, 3.4, F1, (0.9, 1.65)), (1.7, -2.9, F1, (0.9, -0.3)), (-1.6, 3.95, F1, (-1.6, 9)), (0.9, 3.95, F1, (0.9, 9))): b.pos(x, y, z, to=to)
    b.finish(11500)

def shed():
    """Plank tool shed with a rusty lean-to roof."""
    b = Bld("shed", 0.6, 21); x0, x1, y0, y1 = -1.75, 1.75, -1.5, 1.5; fl = 0.14; t = 0.08; zf, zb = 2.78, 2.22
    b.box(x0-0.03, x1+0.03, y0-0.03, y1+0.03, DEEP, fl-0.01, "stone", "stone", skip="d"); b.slab(x0+t, x1-t, y0+t, y1-t, fl-0.05, fl, "wood_light", None, "wood", planks="x", step=0.3)
    kw = dict(mo="wood_dark", mi="wood_light", t=t, cls="wood", fl=fl, skin=0.03)
    f = b.wall("F", y1, x0, x1, fl-0.02, zf, [door(-0.55, "front", "plank", mat="wood", frame="wood_light", arch=False)], **kw); k_ = b.wall("B", y0, x0, x1, fl-0.02, zb, [win(0.3, 0.9, 0.7, 1.05, "plain", casing=None, sillout="wood_light", frame="wood_light", board=False)], **kw)
    l = b.wall("L", x0, y0+t, y1-t, fl-0.02, zb, **kw); r = b.wall("R", x1, y0+t, y1-t, fl-0.02, zb, **kw)
    top = lambda y: zb+(zf-zb)*(y-y0)/(y1-y0)
    for sd, x, j in (("L", x0, l), ("R", x1, r)):
        sg = SIDE[sd][1]; tri = [(y0, zb), (y1, zb), (y1, zf)]; xs = sorted((x, x+(t if sd == "L" else -t))); b.prism(tri, *xs, 'yz', "wood_dark", "wood")
        with b.side(sd, x): b.boards(*sorted((sg*y0, sg*y1)), fl-0.10, 9, (), 0.19, "wood", top=lambda u, sg=sg: top(sg*u), tint=(0.5, 1), d=0.03)
    with b.side("F", y1): b.boards(x0-0.03, x1+0.03, fl-0.10, zf, f["holes"], 0.19, "wood", tint=(0.5, 1), d=0.03)
    with b.side("B", y0): b.boards(x0-0.03, x1+0.03, fl-0.10, zb, k_["holes"], 0.19, "wood", tint=(0.5, 1), d=0.03)
    n = V((0, -(zf-zb), y1-y0)).normalized(); s0, s1 = y0-0.35, y1+0.45; P = lambda u, q: V((u, s0+(s1-s0)*q, top(s0)+(top(s1)-top(s0))*q)); b.slope(P, lambda q: x0-0.3, lambda q: x1+0.3, 3.9, n, "shifer", "rust", 0.05, "wood_dark", "sheet", rows=2)
    for u, sg in ((x0-0.3, -1), (x1+0.3, 1)): b.beam(P(u, 0)+n*0.02, P(u, 1)+n*0.02, 0.035, 0.15, "wood_light", up=n)
    b.beam(P(x0-0.3, 1)+n*0.02, P(x1+0.3, 1)+n*0.02, 0.035, 0.15, "wood_light", up=n)
    for i in range(5): u = x0+0.1+(x1-x0-0.2)*i/4; b.beam(P(u, 0.01)-n*0.05, P(u, 0.99)-n*0.05, 0.06, 0.10, "wood_light", up=n, skip="u")
    with b.side("F", y1):
        with b.at(-0.55, 0.04, fl): b.stoop(1.6, 0.5, fl, "stone", cls="stone")
        for i, (x, c) in enumerate(((0.62, "metal_worn"), (0.95, "rust"), (1.28, "metal_worn"))):       # tools leaning on the wall
            b.beam((x, 0.30, 0.10), (x+0.05, 0.05, 1.75), 0.035, 0.035, "wood_light"); b.box(x-0.09, x+0.09, 0.27, 0.31, 0.02, 0.30 if i else 0.16, c, skip="d")
    b.nav("in", -0.5, 0.0, fl); b.path("front", "in"); b.nav("out_front", -0.55, y1+1.5, 0, out=True); b.path("out_front", "front")
    with b.at(x1-t, -0.1, fl, 90): f_shelf(b, 1.4, 0.4, 1.8, "wood_light")
    with b.at(-1.2, y0+t+0.35, fl): f_table(b, 0.8, 0.6, 0.85, "wood", items=False)
    with b.at(x0+t+0.25, 1.05, fl, 8): f_crate(b, 0.4, 0.5, 0.45)
    b.pos(0.35, 0.3, fl, to=(-0.55, 1.5)); b.finish(3500)

def garage():
    """Brick garage, open front with the door swung up under the ceiling, side door, workbench, tyres."""
    b = Bld("garage", 0.9, 31); x0, x1, y0, y1 = -2.5, 2.5, -3.5, 3.5; fl = 0.05; t = 0.25; H = 3.05; oh = 2.62
    b.box(x0-0.04, x1+0.04, y0-0.04, y1+0.02, DEEP, fl, "concrete", "concrete", skip="d"); b.prism([(y1, fl), (y1+0.9, -0.22), (y1+0.9, DEEP), (y1, DEEP)], x0+0.4, x1-0.4, 'yz', "concrete", "concrete")
    kw = dict(mo="brick", mi="plaster", t=t, fl=fl, me="plaster")
    j = [("F", y1, b.wall("F", y1, x0, x1, fl-0.02, H, [gap(0, 3.9, oh, id="mouth")], **dict(kw, me="concrete"))), ("B", y0, b.wall("B", y0, x0, x1, fl-0.02, H, [win(0.9, 1.2, 0.8, 1.3, "plain", sillout="concrete")], **kw)), ("L", x0, b.wall("L", x0, y0+t, y1-t, fl-0.02, H, **kw)), ("R", x1, b.wall("R", x1, y0+t, y1-t, fl-0.02, H, [door(-1.9, "side", "metal", "in", mat="green", frame="metal_worn", ext=True, drop=fl)], **kw))]
    for sd, ps, w in j:
        with b.side(sd, ps): b.bricks(w["u0"], w["u1"], 0.1, H-0.1, 60 if sd in "LR" else 34, holes=w["holes"], tint=(0.45, 1))
    with b.side("F", y1): b.box(-2.1, 2.1, 0, 0.06, fl+oh, fl+oh+0.26, "concrete", skip="b")
    b.prism([(y0-0.25, H), (y1+0.35, H+0.10), (y1+0.35, H+0.27), (y0-0.25, H+0.17)], x0-0.25, x1+0.25, 'yz', "concrete", "concrete"); b.quad([(x0-0.18, y0-0.18, H+0.185), (x1+0.18, y0-0.18, H+0.185), (x1+0.18, y1+0.28, H+0.283), (x0-0.18, y1+0.28, H+0.283)], "roof_slate", (0, 0, 1))
    b.box(x0+t, x1-t, y0+t, y1-t, H-0.03, H, "plaster", None, skip="lrbfu")
    for x in (-1.6, 0, 1.6): b.box(x-0.06, x+0.06, y0+t, y1-t, H-0.16, H-0.03, "wood_dark", skip="bfu")
    b.box(-1.93, 1.93, 0.75, 3.1, 2.74, 2.79, "metal_worn", "sheet"); [b.box(-1.93+0.386*i+0.02, -1.93+0.386*(i+1)-0.02, 0.8, 3.05, 2.715, 2.74, "metal_worn", skip="u", tint=b.rt(0.6, 0.9)) for i in range(10)]
    for x in (-2.02, 2.02): b.box(x-0.03, x+0.03, 0.5, 3.24, 2.66, 2.72, "metal")
    b.nav("mid", 0, 1.2, fl); b.nav("rear", 0.7, -1.9, fl); b.nav("out", 0, y1+1.5, 0, out=True); b.path("out", "mouth", "mid", "rear", "side")
    with b.at(-1.0, y0+t, fl): b.box(-1.0, 0.75, 0, 0.62, 0.80, 0.88, "wood_light", "wood"); b.box(-0.95, 0.7, 0.05, 0.55, 0, 0.80, "wood", "wood", skip="bdu", tint=0.7); b.loot(0.1, 0.35, 0.88); b.box(-0.75, -0.6, 0.3, 0.5, 0.88, 1.04, "metal_dark"); b.box(-0.72, -0.63, 0.42, 0.62, 0.98, 1.06, "metal_worn"); f_crate(b, 0.01, 0.01, 0.01) if False else None
    with b.at(-0.9, y0+t, fl): b.box(-0.9, 0.7, 0, 0.03, 1.25, 1.95, "wood", skip="b"); [b.box(-0.8+0.24*i, -0.76+0.24*i, 0.03, 0.05, 1.38, 1.62+0.05*(i % 3), b.rnd.choice(("metal", "metal_worn", "red")), skip="b") for i in range(6)]
    with b.at(x0+t, -0.6, fl, -90): f_shelf(b, 1.5, 0.4, 1.9, "metal_worn")
    for i in range(3): b.lathe([(0.17, 0), (0.32, 0.02), (0.34, 0.10), (0.32, 0.19), (0.17, 0.21), (0.17, 0.0)], 1.85, -3.0+0.0*i, fl+0.21*i, "rubber", 10)
    b.cyl(1.85, -3.0, fl, fl+0.63, 0.33, None, cls="wood"); o_barrel_at(b, -1.95, 1.6, fl, "red")
    with b.side("F", y1): o_lantern_at(b, 2.25, 2.35)
    b.pos(-1.3, 2.3, fl, to=(-1.0, 9)); b.pos(1.3, 2.3, fl, to=(1.0, 9)); b.pos(-0.5, -1.6, fl, to=(0, 3.5)); b.finish(4500)

def o_barrel_at(b, x, y, z, mat="blue"):
    with b.at(x, y, z): o_barrel(b, 0, 0, mat)

def o_lantern_at(b, x, z):
    with b.at(x, 0, 0): o_lantern(b, z)

def barn():
    """Timber barn: stone footing, big sliding doors (open) at both ends, posts and trusses, hay loft with stairs and firing holes."""
    b = Bld("barn", 1.5, 41); b.wave = 0.42; x0, x1, y0, y1 = -5.0, 5.0, -8.0, 8.0; fl = 0.06; zw = 4.3; pitch = 36.0; tp = math.tan(R(pitch)); t = 0.14; zs = 0.95; L1 = 3.12; dw, dh = 3.9, 3.85; xl = -2.0
    b.box(x0-0.05, x1+0.05, y0-0.05, y1+0.05, DEEP, fl, "dirt", "earth", skip="d")
    for y, q in ((y1, 1), (y0, -1)): b.prism([(y+q*0.04, fl), (y+q*1.1, -0.28), (y+q*1.1, DEEP), (y+q*0.04, DEEP)], -2.3, 2.3, 'yz', "dirt", "earth")
    # stone footing
    for sd, ps, a0, a1 in (("L", x0, y0, y1), ("R", x1, y0, 0.88), ("R", x1, 2.22, y1), ("F", y1, x0, -dw/2-0.05), ("F", y1, dw/2+0.05, x1), ("B", y0, x0, -dw/2-0.05), ("B", y0, dw/2+0.05, x1)):
        sg = SIDE[sd][1]; u0, u1 = sorted((sg*a0, sg*a1))
        with b.side(sd, ps): b.box(u0, u1, -0.32, 0.06, DEEP, zs, "stone", "stone", skip="d", tint=0.75); 
        with b.side(sd, ps):
            with b.at(0, 0.06, 0): b.stones(u0+0.02, u1-0.02, -0.05, zs, (), (1.15, 0.48), "stone", 0.04)
    # timber walls
    kw = dict(mo="wood_dark", mi="wood", t=t, cls="wood", fl=fl, skin=0.03)
    for sd, x in (("L", x0), ("R", x1)):
        ops = [gap(-4.6, 1.1, 2.15, 1.0), gap(3.6, 1.1, 2.15, 1.0), door(1.55, "side", "plank", "out", mat="wood", frame="wood_light", drop=fl)] if sd == "R" else [gap(-3.0, 1.1, 2.15, 1.0), gap(6.6, 1.0, 2.15, 1.0)]
        j = b.wall(sd, x, y0+t, y1-t, zs, zw, ops, **kw)
        with b.side(sd, x):
            b.boards(j["u0"]-t, j["u1"]+t, zs-0.05, zw, j["holes"], 0.27, "wood", tint=(0.42, 1.0), d=0.03)
            for h in [h for h in j["holes"] if h[2] > 0.5]: b.ring(h[0]-0.08, h[1]+0.08, h[2]-0.08, h[3]+0.08, 0.09, 0, 0.07, "wood_light", outer=True); b.mark(b.num("win"), (h[0]+h[1])/2, -t-0.75, fl, 0)
    G = {}
    for sd, y in (("F", y1), ("B", y0)):
        ops = [gap(0, dw, dh, id="door_f" if sd == "F" else "door_b"), gap(-3.0, 1.0, L1-fl+1.75, L1-fl+0.88)]+([gap(0, 1.3, 6.6, 5.1)] if sd == "F" else [])
        b.gable_wall(sd, y, x0, x1, zs, zw, pitch, t, ops, "wood_dark", "wood", boards="wood", bw=0.27, fl=fl)
        with b.side(sd, y):
            sg = SIDE[sd][1]; c = sg*-3.0; b.ring(c-0.58, c+0.58, L1+0.80, L1+1.83, 0.09, 0, 0.07, "wood_light", outer=True); b.mark(b.num("win"), c, -t-0.62, L1, 0) if sd == "B" else None
            if sd == "F": b.ring(-0.73, 0.73, 5.08, 6.74, 0.09, 0, 0.07, "wood_light", outer=True); b.quad([(-0.65, -0.13, 5.16), (0.65, -0.13, 5.16), (0.65, -0.13, 6.66), (-0.65, -0.13, 6.66)], "black", (0, 1, 0)); b.box(-0.07, 0.07, 0, 0.9, 7.0, 7.16, "wood_light", skip="b"); b.cyl(0, 0.75, 6.5, 6.98, 0.015, "metal_dark", 4); b.lathe([(0.0, 0), (0.07, 0.05), (0.0, 0.14)], 0, 0.75, 6.4, "metal_worn", 6)
            b.box(-dw-0.2, dw+0.2, 0.04, 0.16, dh+fl+0.06, dh+fl+0.18, "metal_dark", skip="b")
            for q in (-1, 1):       # leaves pushed aside
                a, e = sorted((q*(dw/2-0.02), q*(dw-0.05))); b.box(a, e, 0.08, 0.13, 0.12, dh+fl, "wood_dark", "wood", skip="b"); 
                with b.at(0, 0.13, 0): b.boards(a, e, 0.12, dh+fl, (), 0.24, "wood", tint=(0.5, 1.0), d=0.01)
                for z in (0.5, 2.05, 3.55): b.box(a+0.02, e-0.02, 0.145, 0.185, z-0.09, z+0.09, "wood_light", skip="b")
                b.beam((a+0.1, 0.16, 0.6), (e-0.1, 0.16, 1.95), 0.035, 0.16, "wood_light"); b.beam((e-0.1, 0.16, 2.15), (a+0.1, 0.16, 3.45), 0.035, 0.16, "wood_light")
    b.gable(x0, x1, y0, y1, zw, pitch, "y", 0.6, 0.6, "shifer", "rust", th=0.08, barge="wood_light", under="wood_dark", cls="sheet")
    # frame
    for i, y in enumerate((-7.75, -4.0, 0.0, 4.0, 7.75)):
        for x in (-4.72, xl-0.1, 2.1, 4.72):
            if abs(x) < 3 or i in (1, 2, 3): b.box(x-0.10, x+0.10, y-0.10, y+0.10, fl, zw+(5-abs(x))*tp-0.16, "wood_light" if abs(x) < 3 else "wood", "wood", skip="du", tint=b.rt(0.75, 1))
        if i in (1, 2, 3):
            zr = zw+5*tp; b.box(-3.6, 3.6, y-0.09, y+0.09, 5.28, 5.48, "wood", "wood", skip="lr"); b.box(-0.09, 0.09, y-0.09, y+0.09, 5.48, zr-0.1, "wood", skip="du")
            for q in (-1, 1): b.beam((q*4.9, y, zw), (0, y, zr-0.08), 0.14, 0.18, "wood", skip="bf"); b.beam((q*2.1, y, zw-0.9), (q*3.1, y, zw+0.95), 0.10, 0.12, "wood", skip="bf")
    # loft on the left
    ye = 1.0; b.slab(x0+t, xl, y0+t, ye, L1-0.14, L1, "wood_light", "wood", "wood", planks="x", step=0.3, sides="rf", edge="wood", lines=False)
    for y in (-6, -2, 0.9): b.box(x0+t, xl, y-0.07, y+0.07, L1-0.30, L1-0.14, "wood", skip="lu")
    b.flight(-2.62, ye+15*0.26, fl, L1, 180, 1.15, 16, 0.26, "wood_light", style="open", side="wood", ids=("s0", "s1"), rails="l", rmat="wood"); b.rail([(xl-0.05, ye-1.25, L1), (xl-0.05, y0+0.25, L1)], 0.95, "wood", step=2.0); b.rail([(-4.85, ye-0.05, L1), (-3.28, ye-0.05, L1)], 0.95, "wood", step=2.0)
    b.nav("of", 0, y1+1.6, 0, out=True); b.nav("ob", 0, y0-1.6, 0, out=True); b.nav("m1", 0, 5.6, fl); b.nav("m2", 0, 0, fl); b.nav("m3", 0, -5.6, fl); b.path("of", "door_f", "m1", "m2", "m3", "door_b", "ob"); b.nav("sb", -0.9, 5.75, fl); b.path("m1", "sb", "s0")
    b.nav("l1", -3.05, -2.0, L1); b.nav("l2", -3.05, -6.4, L1); b.path("s1", "l1", "l2"); b.nav("r1", 3.4, 2.2, fl); b.nav("r2", 3.2, -5.9, fl); b.path("m2", "r1", "side"); b.path("m3", "r2"); b.nav("u1", -3.4, -2.0, fl); b.path("m2", "u1")
    # hay, stalls, clutter
    def bale(x, y, z, a=0, s=1.0):
        with b.at(x, y, z, a): b.box(-0.5*s, 0.5*s, -0.28, 0.28, 0, 0.42, "hay", "wood", 0.05, "d", tint=b.rt(0.75, 1)); [b.box(q-0.012, q+0.012, -0.285, 0.285, 0, 0.427, "wood_dark", skip="dlr") for q in (-0.22, 0.22)]
    for x, y, z, a in ((-4.15, -4.6, L1, 90), (-4.15, -3.5, L1, 88), (-4.15, -4.0, L1+0.42, 92), (3.9, 6.9, fl, 0), (4.3, 6.3, fl, 90), (3.8, 6.85, fl+0.42, 8), (3.9, -0.6, fl, 3), (2.95, -0.6, fl, -2), (3.4, -0.6, fl+0.42, 0), (-4.3, -7.0, fl, 90), (-3.7, -7.2, fl, 95), (-4.0, -7.1, fl+0.42, 0)): bale(x, y, z, a)
    b.lathe([(1.15, 0), (0.95, 0.35), (0.45, 0.75), (0, 0.9)], 3.55, -3.4, fl, "hay", 9, cls="wood", tint=0.9)
    b.rail([(2.1, -1.2, fl), (4.7, -1.2, fl)], 1.2, "wood", step=1.3); b.rail([(2.1, 0.1, fl), (2.1, -1.2, fl)], 1.2, "wood", step=1.3)
    with b.at(-4.4, 5.2, fl, -90): f_table(b, 1.6, 0.6, 0.85, "wood", items=False)
    o_barrel_at(b, -4.45, 7.3, fl, "rust"); b.loot(3.9, 6.9, fl+0.42); b.loot(-4.15, -3.2, L1+0.42)
    b.pos(-1.2, 6.9, fl, to=(-1.2, 12)); b.pos(1.2, -6.9, fl, to=(1.2, -12)); b.pos(3.0, 4.2, fl, to=(0, 8)); b.pos(-3.2, -5.0, L1, to=(0, -2)); b.pos(-2.7, 0.0, L1, to=(0, 8)); b.pos(2.8, -4.9, fl, to=(0, 8)); b.finish(9500)

# ------------------------------------------------------------------ larger buildings
def uturn(b, x0, x1, yb, ya, z0, z1, n, going, w, tag, mat="concrete", side=None, rmat="metal_dark", last=False, first=False):
    """U-shaped stairs in a well x0..x1, yb..ya: up along the +x side to a landing at the back, back along the -x side.
    Creates nav nodes <tag>a (bottom) <tag>b, <tag>c (landing) <tag>d (top). `last` adds the guard rail of the topmost hole."""
    zm = (z0+z1)/2; run = (n-1)*going; yl = ya-run; xa, xb = x1-w/2, x0+w/2; side = side or mat
    b.flight(xa, ya, z0, zm, 180, w, n, going, mat, "concrete", side=side, ids=(tag+"a", tag+"b"), under="fill" if first else None, rails="r", rmat=rmat, rstep=2.5)
    b.box(x0, x1, yb, yl, zm-0.2, zm, mat, "concrete", skip="lrb"); b.flight(xb, yl, zm, z1, 0, w, n, going, mat, "concrete", side=side, ids=(tag+"c", tag+"d"), rails="r", rmat=rmat, rstep=2.5); b.path(tag+"b", tag+"c")
    b.rail([(x0+w-0.04, yl-0.04, zm), (x1-w+0.04, yl-0.04, zm)], 0.95, rmat, 0.05, mid=False)
    if last: b.rail([(x0+w+0.03, ya+0.04, z1), (x1-0.03, ya+0.04, z1)], 0.95, rmat, 0.05)

def parapet(b, x0, x1, y0, y1, z0, z1, t=0.22, mo="plaster", mi="concrete_dark", cap="concrete", cls="concrete", skip=""):
    """Low walls round a flat roof with a coping."""
    for sd, ps, a0, a1 in (("F", y1, x0, x1), ("B", y0, x0, x1), ("L", x0, y0+t, y1-t), ("R", x1, y0+t, y1-t)):
        if sd in skip: continue
        b.wall(sd, ps, a0, a1, z0, z1, (), mo, mi, t, 0, cls, lines=False); _, sg = SIDE[sd]; u0, u1 = sorted((sg*a0, sg*a1)); e = 0.05 if sd in "FB" else -0.0501
        with b.side(sd, ps): b.box(u0-e, u1+e, -t-0.05, 0.05, z1, z1+0.07, cap, skip="lr" if sd in "LR" else "")

def seams(b, sd, ps, us, zs, u0, u1, z0, z1, mat="concrete_dark", holes=(), w=0.022, d=0.003):
    """Dark joints between wall panels."""
    with b.side(sd, ps):
        for u in us:
            for a, c in minus(z0, z1, [h[2:4] for h in holes if h[0] < u < h[1]]): b.quad([(u-w, d, a), (u+w, d, a), (u+w, d, c), (u-w, d, c)], mat, (0, 1, 0), tint=0.6)
        for z in zs:
            for a, c in minus(u0, u1, [h[:2] for h in holes if h[2] < z < h[3]]): b.quad([(a, d, z-w), (c, d, z-w), (c, d, z+w), (a, d, z+w)], mat, (0, 1, 0), tint=0.6)

def o_vent(b, x, y, z, w=1.0, d=0.7, h=1.1, mat="concrete"):
    b.box(x-w/2, x+w/2, y-d/2, y+d/2, z, z+h, mat, "concrete", skip="d"); b.box(x-w/2-0.08, x+w/2+0.08, y-d/2-0.08, y+d/2+0.08, z+h+0.14, z+h+0.22, mat, "concrete"); b.box(x-w/2+0.08, x+w/2-0.08, y-d/2+0.08, y+d/2-0.08, z+h, z+h+0.14, "black", skip="du")

def f_desk(b, mat="wood", w=1.5, pc=True):
    """Desk with its back edge (chair side) at y = 0."""
    b.box(-w/2, w/2, 0, 0.75, 0.70, 0.75, mat, "wood"); b.box(-w/2+0.04, -w/2+0.46, 0.05, 0.68, 0.04, 0.70, mat, "wood", skip="u", tint=0.8); b.box(w/2-0.10, w/2-0.05, 0.05, 0.68, 0, 0.70, mat, "wood", skip="du", tint=0.8); b.box(-w/2+0.46, w/2-0.10, 0.62, 0.66, 0.30, 0.70, mat, "wood", skip="lru", tint=0.7)
    b.box(-0.12, 0.18, 0.18, 0.40, 0.75, 0.762, "white", skip="d")
    if pc: b.box(0.25, 0.65, 0.36, 0.70, 0.76, 1.08, "canvas", None, 0.02, "d"); b.quad([(0.29, 0.355, 0.81), (0.61, 0.355, 0.81), (0.61, 0.355, 1.03), (0.29, 0.355, 1.03)], "lens", (0, -1, 0))
    b.loot(-w*0.25, 0.35, 0.75)

def f_shopshelf(b, w=1.8, d=0.5, h=1.7, mat="metal_worn", rows=4, loot=False):
    """Double shelf unit with goods (centred)."""
    b.box(-w/2, w/2, -d/2, d/2, 0, h, None, "metal")
    for x in (-1, 1): b.box(x*w/2-0.02, x*w/2+0.02, -d/2, d/2, 0, h, mat, skip="d")
    for i in range(rows): z = 0.12+(h-0.35)*i/(rows-1)+0.0; b.box(-w/2, w/2, -d/2, d/2, z-0.03, z, mat, skip="lr")
    for i in range(rows):
        z = 0.12+(h-0.35)*i/(rows-1); x = -w/2+0.06
        while x < w/2-0.22:
            ww = b.rnd.uniform(0.18, 0.42); hh = b.rnd.uniform(0.14, 0.27)
            if x+ww > w/2-0.04: break
            if b.rnd.random() < 0.8: b.box(x, x+ww, -d/2+0.05, d/2-0.05, z, z+hh, b.rnd.choice(("red", "blue", "yellow", "green", "white", "orange", "wood_light")), skip="d", tint=b.rt(0.7, 1))
            x += ww+b.rnd.uniform(0.02, 0.10)
    if loot: b.loot(0, 0, 0.12+(h-0.35)*2/(rows-1))

def shop():
    """Village store: white plaster, blue tiled plinth and band, big shop windows, concrete canopy, sales floor, storeroom, office."""
    b = Bld("shop", 1.4, 51); b.tile = 2; x0, x1, y0, y1 = -6.0, 6.0, -5.0, 5.0; fl = 0.18; H = fl+3.15; RZ = H+0.28; g = TI/2; yp = -1.2
    b.base(x0, x1, y0, y1, fl, "concrete", "concrete", "plain", 0.03); b.slab(x0+T, x1-T, y0+T, y1-T, fl-0.1, fl, "white", None, "concrete", planks="xy", step=0.8, joint="concrete_dark"); b.slab(x0+T, x1-T, y0+T, y1-T, H, RZ, "concrete_dark", "white", "concrete")
    kw = dict(mo="plaster", mi="plaster", fl=fl, cls="brick"); sw = dict(style="shop", frame="metal_worn", sillout="concrete", sillin="concrete", board=False)
    jobs = [("F", y1, b.wall("F", y1, x0, x1, fl-0.02, RZ, [win(-4.15, 2.5, 2.05, 0.45, **sw), win(-1.75, 1.3, 2.05, 0.45, fire=False, **sw), door(0, "front", "glazed", "out", mat="blue", frame="metal_worn", ext=True, drop=fl), win(1.75, 1.3, 2.05, 0.45, fire=False, **sw), win(4.15, 2.5, 2.05, 0.45, **sw)], **kw)),
            ("B", y0, b.wall("B", y0, x0, x1, fl-0.02, RZ, [door(-3.6, "back", "metal", "out", mat="green", frame="metal_worn", ext=True, drop=fl), win(-0.6, 1.0, 0.7, 1.7, "bath", fire=False), win(3.9, 1.2, 1.36, style="plain")], **kw)),
            ("L", x0, b.wall("L", x0, y0+T, y1-T, fl-0.02, RZ, [win(2.0, 2.2, 1.2, 1.3, fire=False, **sw)], **kw)), ("R", x1, b.wall("R", x1, y0+T, y1-T, fl-0.02, RZ, [win(-3.1, 1.2, 1.36, style="plain")], **kw))]
    parapet(b, x0, x1, y0, y1, RZ, RZ+0.62, 0.22, "plaster")
    for sd, ps, j in jobs:      # tile band below the windows and a painted stripe above
        with b.side(sd, ps):
            for a, c in minus(j["u0"]-0.02*(sd in "FB"), j["u1"]+0.02*(sd in "FB"), [h[:2] for h in j["holes"] if h[2] < fl+0.1]):
                n = max(1, round((c-a)/0.42))
                for i in range(n): p, q = a+(c-a)*i/n, a+(c-a)*(i+1)/n; b.quad([(p+0.008, 0.012, fl+0.01), (q-0.008, 0.012, fl+0.01), (q-0.008, 0.012, fl+0.40), (p+0.008, 0.012, fl+0.40)], "blue", (0, 1, 0), tint=b.rt(0.6, 1))
            b.box(j["u0"]-(0.02 if sd in "FB" else 0), j["u1"]+(0.02 if sd in "FB" else 0), 0, 0.02, H-0.22, H-0.02, "blue", skip="b"); b.box(j["u0"], j["u1"], 0, 0.02, H+0.05, H+0.10, "blue", skip="b")
    b.iwall("F", yp, x0+T, x1-T, fl, H, [door(-3.4, "to_store", "flush", "in", mat="white"), door(2.2, "to_office", "panel", "in", mat="wood")], fl=fl); b.iwall("R", 0.9, y0+T, yp-g, fl, H, fl=fl)
    with b.side("F", y1):      # canopy, sign with groceries (no text), steps
        b.box(-6.2, 6.2, 0, 1.55, H-0.02+0.12, H+0.32, "concrete", "concrete", 0.02, "b"); [b.box(x-0.06, x+0.06, 1.25, 1.37, -0.5, H+0.10, "metal_worn", "metal", skip="du") for x in (-5.7, -1.9, 1.9, 5.7)]
        b.box(-2.3, 2.3, -0.02, 0.10, RZ+0.62-0.35, RZ+1.35, "blue", "metal", 0.0); b.ring(-2.35, 2.35, RZ+0.22, RZ+1.40, 0.07, 0.10, 0.13, "white", outer=True)
        with b.at(0, 0.105, RZ+0.80): 
            loaf = [(-1.75+0.42*math.cos(R(a)), 0.30*math.sin(R(a))-0.08) for a in range(0, 181, 30)]; b.quad([(x, 0, z) for x, z in loaf], "wood_light", (0, 1, 0)); [b.quad([(-1.95+0.18*i, 0.004, -0.02), (-1.90+0.18*i, 0.004, -0.02), (-1.82+0.18*i, 0.004, 0.14), (-1.87+0.18*i, 0.004, 0.14)], "wood", (0, 1, 0)) for i in range(3)]
            b.quad([(-0.72, 0, -0.30), (-0.28, 0, -0.30), (-0.28, 0, 0.12), (-0.42, 0, 0.24), (-0.42, 0, 0.36), (-0.58, 0, 0.36), (-0.58, 0, 0.24), (-0.72, 0, 0.12)], "white", (0, 1, 0)); b.quad([(-0.72, 0.004, -0.18), (-0.28, 0.004, -0.18), (-0.28, 0.004, 0.0), (-0.72, 0.004, 0.0)], "red", (0, 1, 0))
            b.quad([(0.62+0.26*math.cos(R(a)), 0, -0.04+0.25*math.sin(R(a))) for a in range(0, 360, 36)], "red", (0, 1, 0)); b.quad([(0.62, 0.004, 0.20), (0.80, 0.004, 0.36), (0.66, 0.004, 0.36)], "green", (0, 1, 0))
            b.quad([(1.75+0.40*math.cos(R(a)), 0, 0.17*math.sin(R(a))) for a in range(0, 360, 30)], "metal", (0, 1, 0)); b.quad([(1.42, 0.0, 0.0), (1.18, 0.0, 0.20), (1.18, 0.0, -0.20)], "metal", (0, 1, 0)); b.quad([(1.97+0.03*math.cos(R(a)), 0.004, 0.05+0.03*math.sin(R(a))) for a in range(0, 360, 60)], "black", (0, 1, 0))
        with b.at(0, 0, fl): b.stoop(5.6, 1.35, fl)
        with b.at(-4.2, 0.03, 0): o_bench(b, 1.6)
        with b.at(4.3, 0.35, 0): f_crate(b, 0.7, 0.45, 0.35); [b.cbox((q, 0, 0.37), (0.13, 0.13, 0.10), m, skip="d") for q, m in ((-0.22, "red"), (-0.05, "red"), (0.12, "yellow"), (0.26, "green"))]
        with b.at(3.4, 0.35, 0): f_crate(b, 0.7, 0.45, 0.35); f_crate(b, 0.6, 0.4, 0.6)
    with b.side("B", y0):
        with b.at(3.6, 0, fl): b.stoop(1.8, 1.0, fl)
        with b.at(3.6, 0, 0): o_canopy(b, 1.8, 0.9, 2.62, "roof_metal", "seam", "metal_worn")
        o_meter(b, 1.6); b.box(-1.4, -0.5, 0.02, 0.34, 0.35, 0.95, "white", "metal", 0.02, "b"); b.quad([(-1.32, 0.345, 0.42), (-0.86, 0.345, 0.42), (-0.86, 0.345, 0.88), (-1.32, 0.345, 0.88)], "metal_dark", (0, 1, 0)); b.bare(-4.6, 1.2, 1.3, 1.0)
        with b.at(5.3, 0.45, 0): f_crate(b, 0.7, 0.6, 0.5)
    o_barrel_at(b, x0-0.45, -3.6, 0, "rust"); o_vent(b, -3.4, -2.6, RZ, 0.8, 0.8, 0.7); o_vent(b, 3.0, 0.6, RZ, 1.3, 0.8, 0.5, "metal_worn"); b.ob(k.cyl("vp", 0.09, 1.0, (0.4, -3.2, RZ+0.5), 'z', "metal_worn", None, 8))
    # sales floor
    with b.at(-4.2, 0.35, fl): b.box(-1.4, 1.4, -0.3, 0.3, 0, 0.92, "wood_light", "wood", skip="d"); b.box(-1.45, 1.45, -0.36, 0.36, 0.92, 0.97, "white", "wood"); b.box(-0.9, -0.45, -0.22, 0.18, 0.97, 1.22, "metal_worn", None, 0.03, "d"); b.box(0.1, 0.55, -0.15, 0.15, 0.97, 1.05, "chrome", skip="d"); b.loot(0.95, 0, 0.97); [b.box(-1.38+0.46*i+0.02, -1.38+0.46*(i+1)-0.02, 0.3, 0.312, 0.08, 0.86, "blue", skip="b", tint=b.rt(0.7, 1)) for i in range(6)]
    with b.at(-4.5, yp+g, fl): f_shelf(b, 1.0, 0.36, 2.0, "wood_light", 4)
    with b.at(3.3, 2.1, fl, 90): f_shopshelf(b, 2.2, 0.55, loot=True)
    with b.at(1.4, 2.0, fl, 90): f_shopshelf(b, 2.0, 0.55)
    with b.at(x1-T, 0.9, fl, 90): f_fridge(b); b.box(0.4, 1.5, 0.05, 0.70, 0, 0.85, "white", "metal", 0.03, "d"); b.box(0.45, 1.45, 0.12, 0.64, 0.845, 0.865, "glass", skip="d")
    with b.at(4.4, yp+g, fl): f_shelf(b, 1.8, 0.36, 2.0, "wood_light", 4)
    # store and office
    with b.at(x0+T, -3.4, fl, -90): f_shelf(b, 1.9, 0.45, 1.9, "metal_worn", 3)
    for x, y, a in ((-1.2, -1.75, 5), (-0.4, -1.8, -8), (0.3, -4.1, 0), (0.25, -3.4, 90)):
        with b.at(x, y, fl, a): f_crate(b, 0.7, 0.55, 0.5)
    with b.at(-0.8, -1.78, fl+0.5, 3): f_crate(b, 0.7, 0.5, 0.45); b.loot(0, 0, 0.45)
    with b.at(4.2, -1.95, fl, 180): f_desk(b, "wood")
    with b.at(4.0, -1.62, fl, 180): f_chair(b)
    with b.at(0.9+g, -3.6, fl, -90): f_wardrobe(b, 1.0); 
    with b.at(3.8, yp-g, fl, 180): f_portrait(b, 0, 1.75, skin="yellow", hat="white")
    for x, y in ((-3.8, 2.6), (0, 2.6), (3.8, 2.6), (-3.0, -3.0), (3.6, -2.9)): b.box(x-0.6, x+0.6, y-0.07, y+0.07, H-0.09, H-0.03, "light_white", skip="u")
    b.nav("mid", 0, 2.6, fl); b.nav("w", -3.4, 1.55, fl); b.nav("w1", -2.15, 1.5, fl); b.nav("w2", -2.15, 0.3, fl); b.nav("w3", -2.2, -0.5, fl); b.nav("w4", -3.4, -0.5, fl); b.nav("fm", 0, 3.9, fl); b.nav("e", 2.35, 0.1, fl); b.nav("e2", 4.6, 2.3, fl); b.nav("e3", 4.5, 0.2, fl); b.nav("m0", 0.2, 0.1, fl); b.nav("fw", -3.6, 3.7, fl); b.nav("fe", 2.4, 3.9, fl); b.nav("fe2", 4.5, 3.8, fl)
    b.path("front", "fm", "mid", "m0", "e", "e3", "e2", "fe2", "fe", "fm", "fw", "w", "w1", "w2", "w3", "w4", "to_store"); b.path("mid", "w1"); b.path("w2", "m0"); b.path("e", "to_office")
    b.nav("store", -3.5, -2.9, fl); b.nav("store2", -1.6, -3.2, fl); b.path("to_store", "store", "back"); b.path("store", "store2"); b.nav("office", 2.25, -2.5, fl); b.nav("office2", 2.4, -4.0, fl); b.path("to_office", "office", "office2")
    b.pos(-5.2, 1.5, fl, to=(-4, 5)); b.pos(-0.4, 0.8, fl, to=(0, 5)); b.pos(2.4, 1.6, fl, to=(0, 5)); b.pos(-2.4, -4.0, fl, to=(-3.4, -1.2)); b.pos(2.1, -4.1, fl, to=(2.2, -1.2)); b.pos(5.2, -4.1, fl, to=(2.2, -1.2)); b.finish(9000)

def apartment():
    """Panel block: five storeys, one stairwell to the roof, two walk-in flats per floor (the outer flats are closed), balconies, mosaic gable."""
    b = Bld("apartment", 1.5, 61); b.tol = 0.22; b.lite = True; x0, x1, y0, y1 = -13.0, 13.0, -5.7, 4.7; fl = 0.54; S = 2.9; N = 5; L = [fl+S*i for i in range(N+1)]; RZ = L[N]; g = TI/2; W = 1.45; tw = 0.2; xo = 7.35; ya = -2.10; run = 7*0.27; yl = ya-run; yb = y0+T; ci = S-0.2
    b.base(x0, x1, y0, y1, fl, "concrete_dark", "concrete", "plain", 0.04); kw = dict(mo="plaster", mi="plaster", t=T, cls="concrete", lines=True); pw = dict(style="plain", sillout="concrete"); cur = lambda: b.rnd.choice(("white", "white", "plaster_b", "red", "green", "blue", "yellow"))
    opened = lambda i, sx: sx < 0 or i % 2 == 0; bl = lambda c, w=1.4: blind(c, w, 1.36, curtain=cur() if b.rnd.random() < 0.85 else None, sillout="concrete")
    H = {"F": [], "B": []}
    for i in range(N):
        z = L[i]; z1 = L[i+1]; kf = dict(kw, fl=z)
        for sx in (-1, 1):
            o = opened(i, sx); a, c = sorted((sx*W+sx*tw*0.5, sx*x1)); ff = [bl(sx*9.1), bl(sx*11.6), win(sx*5.9, 1.4, **pw) if o else bl(sx*5.9)]
            ff += [win(sx*2.7, 1.4, **pw)] if i == 0 else [blind(sx*2.55, 1.2, 2.2, 0, curtain=cur(), sillout=None), bl(sx*3.95, 1.1)] if not o else [door(sx*2.55, f"bal{i}{sx}", "glazed", "in", mat="white", arch=False), win(sx*3.95, 1.1, fire=False, **pw)]
            H["F"] += [((sx, i), b.wall("F", y1, a, c, z-0.02 if i == 0 else z, z1, ff, **dict(kf, ends="l" if sx < 0 else "r", mi="plaster" if o else None)))]
            H["B"] += [((sx, i), b.wall("B", y0, a, c, z-0.02 if i == 0 else z, z1, [bl(sx*9.1), bl(sx*11.6), win(sx*3.0, 1.2, **pw) if o else bl(sx*3.0, 1.2), win(sx*5.9, 1.4, **pw) if o else bl(sx*5.9)], **dict(kf, ends="r" if sx < 0 else "l", mi="plaster" if o else None)))]
            # flat: party wall, wall to the stair hall, inner walls
            if not o:       # locked flat
                b.iwall("R", sx*(W+tw/2), yb, y1-T, z, z+ci, t=tw, cls="concrete", fl=z)
                with b.side("L" if sx > 0 else "R", sx*W):
                    with b.at(0.45*(1 if sx > 0 else -1), 0, z): b.ring(-0.66, 0.66, 0, 2.26, 0.06, 0, 0.03, "wood", bottom=False, outer=True); b.quad([(-0.6, 0.012, 0), (0.6, 0.012, 0), (0.6, 0.012, 2.2), (-0.6, 0.012, 2.2)], cur(), (0, 1, 0), tint=0.8); b.box(0.38, 0.52, 0.012, 0.06, 1.03, 1.065, "metal", skip="b")
                continue
            b.iwall("R", sx*xo, yb, y1-T, z, z+ci, m="plaster", t=tw, cls="concrete", fl=z)
            b.iwall("R", sx*(W+tw/2), yb, y1-T, z, z+ci, [door(0.45, f"flat{i}{sx}", "flush", "out" if sx > 0 else "in", mat=b.rnd.choice(("wood", "green", "red", "blue", "wood_dark")), frame="wood")], t=tw, cls="concrete", fl=z)
            p, q = sorted((sx*(W+tw), sx*(xo-tw/2))); b.iwall("F", -0.95, p, q, z, z+ci, [gap(sx*2.7, 1.2, 2.2, id=f"kit{i}{sx}"), gap(sx*5.6, 1.2, 2.2, id=f"bed{i}{sx}")], fl=z); b.iwall("R", sx*4.35, yb, -0.95-g, z, z+ci, fl=z)
            p, q = sorted((sx*W, sx*(xo-tw/2))); b.slab(p, q, yb, y1-T, z-(0.1 if i == 0 else 0.2), z, "wood_light" if (i+sx) % 2 else "wood", None if i == 0 else "white", "concrete", planks="y" if i % 2 else None, step=0.7)
        b.wall("F", y1, -W-tw*0.5, W+tw*0.5, z-0.02 if i == 0 else z, z1, [door(0, "front", "metal", "out", mat="wood_dark", frame="metal_worn")] if i == 0 else [win(0, 1.3, **pw)], **dict(kf, ends="", mo="plaster_c"))
        b.slab(-W, W, yb, y1-T, z-(0.1 if i == 0 else 0.2), z, "concrete", None if i == 0 else "white", "concrete", holes=[] if i == 0 else [(-W, W, yb, ya)], edge="concrete", lines=i < 1)
        uturn(b, -W, W, yb, ya, z, z1, 8, 0.27, 1.30, f"s{i}", first=i == 0, last=i == N-1)
        zm = z+S/2; b.wall("B", y0, -W-tw*0.5, W+tw*0.5, zm, zm+S if i < N-1 else RZ+0.2, [win(0, 1.2, 1.2, **pw)] if i < N-1 else [win(0, 1.2, 1.2, fire=False, **pw)], **dict(kf, fl=zm, ends="", mo="plaster_c"))
        # walk graph
        h = b.nav(f"h{i}", 0, 0.45, z); b.path(f"s{i}a", h); b.nav(f"w{i}", 0, 3.3, z); b.path(h, f"w{i}")
        if i: b.path(f"s{i-1}d", h); b.path(f"s{i-1}d", f"s{i}a")
        for sx in (-1, 1):
            if not opened(i, sx): continue
            t = f"{i}{sx}"; b.path(h, "flat"+t); b.nav("liv"+t, sx*2.65, 0.45, z); b.nav("li2"+t, sx*5.3, 0.55, z); b.nav("ktc"+t, sx*2.75, -2.6, z); b.nav("bdr"+t, sx*5.6, -2.9, z); b.path("flat"+t, "liv"+t, "kit"+t, "ktc"+t); b.path("liv"+t, "li2"+t, "bed"+t, "bdr"+t)
            if i: b.nav("lf"+t, sx*2.55, 3.3, z); b.nav("ba"+t, sx*2.55, y1+0.6, z); b.path("liv"+t, "lf"+t, "bal"+t, "ba"+t)
    b.wall("B", y0, -W-tw*0.5, W+tw*0.5, fl-0.02, fl+S/2, (), **dict(kw, ends="", mo="plaster_c")); b.nav("pf", 0, y1+0.85, fl); b.nav("out", 0, y1+3.9, 0, out=True); b.path("out", "pf", "front", "w0")
    j = {}
    for sd, xx in (("L", x0), ("R", x1)): j[sd] = b.wall(sd, xx, y0+T, y1-T, fl-0.02, RZ, (), **dict(kw, lines=False, mi=None))
    # roof
    b.slab(x0+T, x1-T, y0+T, y1-T, RZ-0.2, RZ, "concrete_dark", "white", "concrete", holes=[(-W, W, yb, ya)], edge="concrete"); parapet(b, x0, x1, y0, y1, RZ, RZ+0.95, 0.22, "plaster")
    rh = RZ+2.62; b.wall("F", -0.55, -W-0.2, W+0.2, RZ, rh, [door(0, "roof", "metal", "out", mat="rust", frame="metal_worn", arch=False)], "plaster_c", "plaster", 0.2, RZ, "concrete"); b.wall("B", y0+0.24, -W-0.2, W+0.2, RZ, rh, (), "plaster_c", "plaster", 0.2, RZ, "concrete")
    for sd, xx in (("L", -W-0.2), ("R", W+0.2)): b.wall(sd, xx, y0+0.44, -0.75, RZ, rh, (), "plaster_c", "plaster", 0.2, RZ, "concrete")
    b.box(-W-0.35, W+0.35, y0+0.1, -0.35, rh, rh+0.16, "concrete", "concrete", 0.0); b.quad([(-W, y0+0.44, rh-0.004), (W, y0+0.44, rh-0.004), (W, -0.75, rh-0.004), (-W, -0.75, rh-0.004)], "white", (0, 0, -1))
    b.nav("rs", 0, -1.4, RZ); b.path(f"s{N-1}d", "rs", "roof"); b.nav("r0", 0, 0.6, RZ); b.path("roof", "r0"); b.nav("rf", 0, 3.6, RZ); b.path("r0", "rf")
    for sx in (-1, 1): b.nav(f"r1{sx}", sx*5.0, 1.6, RZ); b.nav(f"r2{sx}", sx*11.0, 1.6, RZ); b.nav(f"r3{sx}", sx*11.0, -4.4, RZ); b.path("r0", f"r1{sx}", f"r2{sx}", f"r3{sx}"); b.path(f"r1{sx}", "rf")
    for x, y in ((-7.4, -2.2), (7.4, -2.2), (-8.6, 3.0), (3.4, -3.6)): o_vent(b, x, y, RZ)
    for x, y, h in ((-4.2, -1.6, 2.4), (9.0, -0.6, 2.6)): o_antenna(b, x, y, RZ, h)
    for x, y, to in ((-11.8, 3.8, (-11.8, 9)), (11.8, 3.8, (11.8, 9)), (-3.0, 3.8, (-3, 9)), (3.0, 3.8, (3, 9)), (-11.8, -4.8, (-11.8, -9)), (11.8, -4.8, (11.8, -9))): b.pos(x, y, RZ, to=to)
    # facade: joints, balconies, painted gable
    Z = [L[i] for i in range(1, N)]
    for sd, ps in (("F", y1), ("B", y0)):
        hs = [h for _, w in H[sd] for h in w["holes"]+w["blind"]]; seams(b, sd, ps, (-10.35, -7.35, -4.65, -1.55, 1.55, 4.65, 7.35, 10.35), Z, -x1, x1, fl, RZ, holes=hs)
        with b.side(sd, ps):
            for u in (-10.35, 10.35, -4.65, 4.65):
                for i in range(N):
                    if abs(u) > 5 or sd == "B": b.quad([(u-0.42, 0.007, L[i]+0.9), (u+0.42, 0.007, L[i]+0.9), (u+0.42, 0.007, L[i]+2.26), (u-0.42, 0.007, L[i]+2.26)], "plaster_c", (0, 1, 0), tint=b.rt(0.85, 1))
    for sd, ps in (("L", x0), ("R", x1)): seams(b, sd, ps, (-1.7, 1.7), Z, j[sd]["u0"]-T, j[sd]["u1"]+T, fl, RZ)
    pal = ["blue", "yellow", "red", "green", "white", "wood", "plaster_c", "orange"]
    for i in range(1, N):
        for sx in (-1, 1):
            a, c = sorted((sx*1.75, sx*4.75)); z = L[i]; m = b.rnd.choice(pal); b.box(a, c, y1, y1+1.25, z-0.16, z, "concrete", "concrete", skip="b")
            with b.side("F", y1):
                u0, u1 = a, c; b.box(u0+0.03, u1-0.03, 1.16, 1.22, z-0.05, z+0.98, m, "sheet", tint=0.9); b.box(u0, u1, 1.12, 1.25, z+0.98, z+1.03, "metal_worn", "metal"); [b.box(u-0.02, u+0.02, 1.22, 1.245, z, z+0.96, "white" if m != "white" else "blue", skip="b") for u in divide([u0+0.03, u1-0.03], 0.62)[1:-1]]
                for u, q in ((u0, 1), (u1, -1)): b.box(*sorted((u+q*0.03, u+q*0.08)), 0, 1.18, z-0.05, z+0.98, m, "sheet", tint=0.75); b.box(*sorted((u, u+q*0.11)), 0, 1.25, z+0.98, z+1.03, "metal_worn", "metal", skip="b")
            if b.rnd.random() < 0.6:      # washing line
                for q in range(4): x = a+0.45+0.62*q; b.box(x, x+b.rnd.uniform(0.3, 0.45), y1+1.27, y1+1.285, z+0.45, z+0.96, b.rnd.choice(("white", "red", "blue", "yellow")), tint=b.rt(0.8, 1))
            if opened(i, sx): b.pos(sx*4.2, y1+0.58, z, 0)
    cx, cz = -1.0, 9.3     # mosaic: smiling sun over waves (x runs along the wall)
    for sd, ps in (("L", x0), ("R", x1)):
        with b.side(sd, ps):
            c = 0.5; P = lambda r, a: (c+r*math.cos(R(a)), 0.012, cz+r*math.sin(R(a))); b.quad([P(1.35, a) for a in range(0, 360, 24)], "yellow", (0, 1, 0))
            for a in range(0, 360, 24): b.quad([P(1.5, a+3), P(1.5, a+21), P(2.5 if a % 48 else 2.05, a+12)], "orange" if a % 48 else "red", (0, 1, 0), tint=b.rt(0.8, 1))
            for q in (-0.45, 0.45): b.quad([(c+q+0.20*math.cos(R(a)), 0.016, cz+0.25+0.26*math.sin(R(a))) for a in range(0, 360, 45)], "white", (0, 1, 0)); b.quad([(c+q+0.08*math.cos(R(a)), 0.020, cz+0.22+0.11*math.sin(R(a))) for a in range(0, 360, 60)], "black", (0, 1, 0))
            b.quad([(c+0.75*math.cos(R(a)), 0.016, cz-0.30+0.55*math.sin(R(a))) for a in range(180, 361, 20)]+[(c+0.62*math.cos(R(a)), 0.016, cz-0.30+0.32*math.sin(R(a))) for a in range(340, 199, -20)], "red", (0, 1, 0))
            for r_, (zz, m) in enumerate(((5.0, "blue"), (4.4, "plaster_c"), (3.8, "blue"))):
                n = 10; b.quad([(-4.4+0.98*i, 0.012+0.003*r_, zz+(0.30 if (i+r_) % 2 else 0.0)) for i in range(n)]+[(4.42, 0.012+0.003*r_, zz-0.62), (-4.4, 0.012+0.003*r_, zz-0.62)], m, (0, 1, 0))
    with b.side("F", y1):
        with b.at(0, 0, fl): b.stoop(3.4, 1.5, fl)
        b.box(-1.8, 1.8, 0, 1.75, fl+2.52, fl+2.68, "concrete", "concrete", 0.02, "b"); [b.box(x-0.05, x+0.05, 1.5, 1.6, fl, fl+2.52, "metal_worn", "metal", skip="du") for x in (-1.6, 1.6)]
        for x in (-3.2, 3.2):
            with b.at(x, 0.1, 0): o_bench(b, 1.8, "green")
        for x in (-11, -8.5, -5.2, 5.2, 8.5, 11): b.box(x-0.35, x+0.35, 0.03, 0.05, 0.08, 0.36, "black", skip="b")
    with b.side("B", y0):
        for x, z in ((-7.9, 4.9), (7.9, 13.2)): o_dish_at(b, x, z)
        for x, z in ((4.4, 3.95), (-1.95, 9.8)): b.box(x-0.4, x+0.4, 0.02, 0.32, z, z+0.52, "white", "metal", 0.0, "b"); b.quad([(x-0.32, 0.325, z+0.06), (x+0.10, 0.325, z+0.06), (x+0.10, 0.325, z+0.46), (x-0.32, 0.325, z+0.46)], "metal_dark", (0, 1, 0))
    # furniture
    with b.at(-W, 2.6, fl, -90): b.box(-0.7, 0.7, 0, 0.16, 1.0, 1.7, "blue", None, skip="b"); [b.box(-0.68+0.46*q+0.02, -0.68+0.46*(q+1)-0.02, 0.16, 0.17, 1.02+0.23*r_, 1.21+0.23*r_, "blue", skip="b", tint=0.7) for q in range(3) for r_ in range(3)]
    for i in range(N):
        z = L[i]; b.box(-0.35, 0.35, 1.7, 1.8, z+ci-0.06, z+ci-0.01, "light_white", skip="u")
        for sx in (-1, 1):
            if not opened(i, sx): continue
            yw = 90 if sx > 0 else -90; m = b.rnd.choice(("red", "green", "blue", "yellow")); v = (i*2+(sx > 0)) % 3; lamp = lambda x, y: b.box(x-0.13, x+0.13, y-0.13, y+0.13, z+ci-0.12, z+ci, "light_white", skip="u")
            with b.at(sx*(xo-tw/2), 2.35, z, yw):
                if v == 0: f_sofa(b, 1.7, 0.8, m)
                elif v == 1: f_wardrobe(b, 1.2)
                else: f_cabinet(b, 1.3, 0.45, 0.9, "wood")
            with b.at(sx*(W+tw), -3.0 if v else -3.4, z, -yw): f_kitchen(b, 1.3 if v else 1.6, sink=v == 0)
            with b.at(*((sx*6.72, -0.95-g, z, 180) if v != 2 else (sx*(xo-tw/2), -3.0, z, yw))): (f_bed(b, 1.0, 1.9, cover=m, loot=True) if v != 2 else f_shelf(b, 1.0, 0.32, 1.7, "wood", 3))
            if v == 1: 
                with b.at(sx*5.2, 2.6, z): f_rug(b, 2.0, 1.5, m, "white")
            if v == 2:
                with b.at(sx*5.0, 3.0, z): f_table(b, 1.1, 0.8, items=False)
            lamp(sx*4.3, 1.6); b.pos(sx*3.7, 1.9, z, to=(sx*1.5, 0.45)); b.pos(sx*5.2, -4.9, z, to=(sx*5.6, -0.9))
    b.finish(16000)

def office():
    """Three-storey town hall / police station: rusticated ground floor, ochre plaster, white pilasters, column portico with balcony, clock gable, hipped metal roof."""
    b = Bld("office", 1.5, 71); b.tol = 0.25; b.lite = True; b.rib = 0.95; x0, x1, y0, y1 = -8.0, 8.0, -6.0, 4.6; t = 0.34; fl = 0.72; S = 3.1; L = [fl+S*i for i in range(4)]; H = L[3]+0.1; g = TI/2; W = 1.55; yb = y0+t; run = 7*0.28; ya = yb+1.35+run; cf, cb = 0.75, -1.05; lx = 2.45; ci = S-0.2
    b.base(x0, x1, y0, y1, fl, "stone", "stone", size=(1.9, 0.42)); vw = dict(casing="white"); vw2 = dict(vw, ped=False); pw = dict(style="plain", sillout="white", casing=None)
    rooms = lambda i: [("L", -1), ("R", 1)]
    for i in range(3):
        z = L[i]; z1 = L[i+1] if i < 2 else H; mo = "plaster" if i == 0 else "plaster_b"; kf = dict(mo=mo, mi="plaster", t=t, fl=z, cls="brick"); wv = (pw, vw, vw2)[i]; za = z-0.02 if i == 0 else z
        front = [win(x, 1.1, 1.5, **wv) for x in (-6.4, -4.0, 4.0, 6.4)]+([door(0, "front", "panel", "in", mat="wood", ext=False), win(-1.75, 0.9, 1.5, fire=False, **wv), win(1.75, 0.9, 1.5, fire=False, **wv)] if i == 0 else [door(0, "bal", "glazed", "in", mat="white"), win(-1.75, 0.9, 1.5, **wv), win(1.75, 0.9, 1.5, **wv)] if i == 1 else [win(-1.6, 1.1, 1.5, **wv), win(0, 1.1, 1.5, fire=False, **wv), win(1.6, 1.1, 1.5, **wv)])
        j = {"F": b.wall("F", y1, x0, x1, za, z1, front, **kf), "L": b.wall("L", x0, y0+t, y1-t, za, z1, [win(2.6, 1.1, 1.5, **wv), win(-0.15, 1.1, 1.5, **wv), win(-3.4, 1.1, 1.5, fire=False, **wv)], **kf), "R": b.wall("R", x1, y0+t, y1-t, za, z1, [win(2.6, 1.1, 1.5, fire=False, **wv), win(-0.15, 1.1, 1.5, **wv) if i else door(-0.15, "side", "metal", "out", mat="wood_dark", frame="white", ext=True, drop=fl, reach=3.4), win(-3.4, 1.1, 1.5, **wv)], **kf)}
        for sx in (-1, 1):
            a, c = sorted((sx*(W+0.07), sx*x1)); j["B"+str(sx)] = b.wall("B", y0, a, c, za, z1, [win(sx*3.2, 1.1, 1.5, fire=i != 1, **wv), win(sx*6.2, 1.1, 1.5, **wv)], **dict(kf, ends="r" if sx < 0 else "l"))
            # partitions: corridor walls, lobby walls, stair walls
            p, q = sorted((sx*lx, sx*(x1-t))); st = dict(style="panel", mat="wood", frame="wood"); lf = (i*2+(sx > 0)) % 3 != 1; b.iwall("F", cf+g, *((p, q)), z, z+ci, [door(sx*4.6, f"f{i}{sx}", swing="out", leaf=lf, **st)], fl=z)
            p, q = sorted((sx*(W+TI), sx*(x1-t))); b.iwall("F", cb-g, p, q, z, z+ci, [door(sx*3.6, f"b{i}{sx}", swing="in", leaf=not lf, **st)], fl=z); b.iwall("R", sx*(W+g), yb, cb, z, z+ci, fl=z, ends="l")
            b.iwall("R", sx*(lx-g), cf, y1-t, z, z+ci, fl=z, ends="r")
        if i == 2: b.iwall("F", cf+g, -lx+TI, lx-TI, z, z+ci, [door(0, "chief", "panel", "out", mat="wood", frame="wood")], fl=z)
        b.slab(x0+t, x1-t, y0+t, y1-t, z-(0.12 if i == 0 else 0.2), z, "wood" if i else "plaster_c", None if i == 0 else "white", "wood" if i else "concrete", holes=[] if i == 0 else [(-W, W, yb, ya)], edge="white", planks="xy" if i == 0 else "x", step=1.0 if i == 0 else 0.55, joint="wood_dark" if i else "concrete_dark")
        if i < 2: uturn(b, -W, W, yb, ya, z, L[i+1], 8, 0.28, 1.35, f"s{i}", "stone", "white", "wood_dark", first=i == 0, last=i == 1); b.wall("B", y0, -W-0.07, W+0.07, z+S/2, z+S*1.5 if i == 0 else H, [win(0, 1.2, 1.5, **vw)], **dict(kf, fl=z+S/2, mo="plaster_b", ends=""))
        h = b.nav(f"h{i}", 0, -0.15, z)
        if i < 2: b.path(f"s{i}a", h)
        if i: b.path(f"s{i-1}d", h); (b.path(f"s{i-1}d", f"s{i}a") if i < 2 else None)
        for sx in (-1, 1):
            q = f"{i}{sx}"; b.nav("cf"+q, sx*4.6, -0.15, z); b.nav("cb"+q, sx*3.6, -0.15, z); b.path(h, "cb"+q, "cf"+q); b.path("cf"+q, "f"+q); b.path("cb"+q, "b"+q); b.nav("rf"+q, sx*4.6, 2.3, z); b.nav("rb"+q, sx*3.6, -2.6, z); b.nav("rg"+q, sx*4.4, 3.6, z); b.nav("rh"+q, sx*6.7, 3.55, z); b.nav("rc"+q, sx*3.6, -4.6, z); b.nav("rd"+q, sx*6.7, -4.6, z); b.path("f"+q, "rf"+q, "rg"+q, "rh"+q); b.path("b"+q, "rb"+q, "rc"+q, "rd"+q)
            b.nav("ce"+q, sx*7.0, -0.15, z); b.path("cf"+q, "ce"+q)
        if i == 0: b.nav("lob", 0, 2.6, z); b.path(h, "lob", "front"); b.path("ce01", "side")
        if i == 1: b.nav("lob1", 0, 2.6, z); b.path(h, "lob1", "bal")
        if i == 2: b.nav("ch", 0, 2.3, z); b.path(h, "chief", "ch")
        if i == 0:      # rustication joints
            for sd, ps in (("F", y1), ("L", x0), ("R", x1)): seams(b, sd, ps, (), [z+0.5*q for q in range(1, 6)], j[sd]["u0"]-(0 if sd == "F" else t), j[sd]["u1"]+(0 if sd == "F" else t), z, z1, "concrete_dark", [(h_[0]-0.1, h_[1]+0.1, h_[2]-0.1, h_[3]+0.1) for h_ in j[sd]["holes"]], 0.018)
            for sx in (-1, 1): seams(b, "B", y0, (), [z+0.5*q for q in range(1, 6)], j[f"B{sx}"]["u0"], j[f"B{sx}"]["u1"], z, z1, "concrete_dark", [(h_[0]-0.1, h_[1]+0.1, h_[2]-0.1, h_[3]+0.1) for h_ in j[f"B{sx}"]["holes"]], 0.018)
    b.wall("B", y0, -W-0.07, W+0.07, fl-0.02, fl+S/2, (), "plaster", "plaster", t, fl, "brick", ends=""); b.slab(x0+t, x1-t, y0+t, y1-t, L[2]+ci, L[2]+ci+0.15, None, "white", "wood")
    b.cornice(x0, x1, y0, y1, L[1]-0.12, "white", 0.2, 0.09); b.cornice(x0, x1, y0, y1, H-0.42, "white", 0.42, 0.20)
    for sd, ps, us in (("F", y1, (-7.72, -5.2, -2.75, 2.75, 5.2, 7.72)), ("B", y0, (-7.72, -4.7, 4.7, 7.72)), ("L", x0, (-5.72, -1.2, 4.32)), ("R", x1, (-4.32, 1.2, 5.72))):
        with b.side(sd, ps):
            for u in us: b.box(u-0.24, u+0.24, 0, 0.09, L[1]+0.1, H-0.42, "white", skip="bdu"); b.box(u-0.30, u+0.30, 0, 0.14, H-0.62, H-0.42, "white", skip="bu"); b.box(u-0.30, u+0.30, 0, 0.13, L[1]+0.08, L[1]+0.30, "white", skip="bd")
    # portico
    b.box(-3.4, 3.4, y1, y1+1.75, DEEP, fl, "stone", "stone", skip="bd"); zb = L[1]
    for x in (-3.0, -1.35, 1.35, 3.0):
        b.box(x-0.30, x+0.30, y1+1.05, y1+1.65, fl, fl+0.22, "white", "stone", skip="d"); b.lathe([(0.26, 0.22), (0.235, 1.2), (0.20, S-0.62), (0.29, S-0.50)], x, y1+1.35, fl, "white", 10); b.cyl(x, y1+1.35, fl, zb-0.5, 0.24, None, cls="stone", cseg=6)
    b.box(-3.4, 3.4, y1, y1+1.75, zb-0.5, zb-0.16, "white", "concrete", skip="b"); b.box(-3.5, 3.5, y1, y1+1.85, zb-0.16, zb, "white", "concrete", skip="b")
    b.rail([(-3.38, y1+0.06, zb), (-3.38, y1+1.72, zb), (3.38, y1+1.72, zb), (3.38, y1+0.06, zb)], 1.0, "white", 0.16, 1.7, mid=False, bal=0.5, cls="stone", top=0.2); b.nav("balc", 0, y1+0.85, zb); b.path("bal", "balc")
    with b.at(0, y1+1.74, 0):
        n = 4; q = fl/n
        for i in range(1, n+2): b.box(-3.4-0.05*i, 3.4+0.05*i, 0, 0.32*i, -i*q-0.3+fl, fl-i*q, "stone", None, 0, "bd", tint=b.rt(0.85, 1))
        b.prism([(0, fl), (0.32*(n+1), fl-(n+1)*q), (0.32*(n+1), DEEP), (0, DEEP)], -3.4, 3.4, 'yz', None, "stone")
    b.nav("pf", 0, y1+0.85, fl); b.nav("steps", 0, y1+4.4, 0, out=True); b.path("steps", "pf", "front")
    with b.side("R", x1):
        with b.at(0.15, 0, fl): b.stoop(1.9, 1.0)
        with b.at(0.15, 0, 0): o_canopy(b, 1.9, 0.95, 3.1, "roof_metal", "seam", "white")
    # roof with clock gable
    b.tile = 3; b.hip(x0, x1, y0, y1, H, 27, 0.55, "seam", "roof_metal", gutter="roof_metal"); b.gable(-2.5, 2.5, 0.8, y1+0.12, H, 34, "y", 0.25, 0.22, "seam", "roof_metal", barge="white", tails=False); b.gable_end("F", y1+0.12, -2.5, 2.5, H, 34, mat="plaster_b", style="plain", vent=False)
    with b.at(0, y1+0.13, H+0.62):
        c = lambda r, n, y: [(r*math.cos(2*math.pi*i/n), y, r*math.sin(2*math.pi*i/n)) for i in range(n)]
        b.quad(c(0.60, 16, 0.02), "wood_dark", (0, 1, 0)); b.quad(c(0.52, 16, 0.03), "white", (0, 1, 0))
        for i in range(12): a = 2*math.pi*i/12; e = V((math.cos(a), 0, math.sin(a))); o = V((-e.z, 0, e.x))*0.018; b.quad([e*0.40-o+V((0, .036, 0)), e*0.40+o+V((0, .036, 0)), e*0.49+o+V((0, .036, 0)), e*0.49-o+V((0, .036, 0))], "black", (0, 1, 0))
        b.beam((0, 0.05, 0), (0.20, 0.05, 0.16), 0.03, 0.05, "black", up=(0, 1, 0)); b.beam((0, 0.05, 0), (-0.10, 0.05, 0.37), 0.03, 0.035, "black", up=(0, 1, 0))
    b.chimney(-5.0, -1.8, H+0.6, 14.0, 0.7, 0.5); b.chimney(5.0, -1.8, H+0.6, 14.0, 0.7, 0.5)
    # furniture
    with b.at(-1.75, 1.9, fl, -90): b.box(-0.9, 0.9, -0.3, 0.3, 0, 1.05, "wood", "wood", skip="d"); b.box(-0.95, 0.95, -0.36, 0.36, 1.05, 1.10, "wood_light", "wood"); b.loot(0.4, 0, 1.10); b.box(-0.5, -0.2, -0.15, 0.1, 1.10, 1.22, "black", skip="d")
    with b.at(lx-TI, 2.6, fl, 90): o_bench(b, 1.7)
    for i in range(3):
        z = L[i]
        for sx in (-1, 1):
            yw = 90 if sx > 0 else -90; v = (i+(sx > 0)) % 3
            with b.at(sx*(x1-t-1.75), 2.35, z, yw): f_desk(b, pc=v != 1)
            if v != 1:
                with b.at(sx*(x1-t-1.45), 2.75, z, 180+yw*0.6): f_chair(b)
            with b.at(sx*(lx+0.02), 2.3, z, -yw): (f_cabinet(b, 1.1, 0.45, 1.2, "metal_worn") if v else f_wardrobe(b, 1.1))
            with b.at(sx*5.4, -3.6, z, 0): (f_desk(b, "wood_light", pc=v == 1) if v != 2 else f_table(b, 1.8, 0.9, items=False))
            with b.at(sx*(x1-t), -1.9, z, yw): (f_shelf(b, 1.0, 0.34, 1.9, "wood", 3) if v == 0 else f_cabinet(b, 0.9, 0.45, 0.9))
            if v == 1:
                with b.at(sx*(W+TI), -3.8, z, -yw): f_shelf(b, 1.1, 0.34, 1.9, "wood_light", 3)
            b.box(sx*4.6-0.5, sx*4.6+0.5, 2.2, 2.34, z+ci-0.07, z+ci-0.01, "light_white", skip="u"); b.pos(sx*3.4, 3.5, z, to=(sx*4.6, 0.8)); b.pos(sx*2.4, -4.8, z, to=(sx*3.6, -1.1))
        b.box(-3.4, -2.6, -0.2, -0.08, z+ci-0.07, z+ci-0.01, "light_white", skip="u"); b.box(2.6, 3.4, -0.2, -0.08, z+ci-0.07, z+ci-0.01, "light_white", skip="u")
    with b.at(1.35, 1.75, L[2], 90): f_table(b, 1.2, 0.7, items=False)
    with b.at(-1.4, cf+TI, L[2]): f_portrait(b, 0, 1.8, 0.6, 0.76, "green", "red")
    with b.at(-lx+TI, 1.65, L[1], -90): f_sofa(b, 1.5, 0.8, "red")
    b.pos(1.6, 3.6, fl, to=(0, -1)); b.pos(-1.6, 3.5, L[2], to=(0, 0)); b.pos(-2.4, y1+0.9, zb, 0); b.pos(2.4, y1+0.9, zb, 0); b.finish(16000)

def arch(b, x0, x1, z1, rise, ys, mat, n=4, nor=1):
    """Fills the upper corners of a rectangular opening so that it reads as an arch (wall frame). ys = planes to draw."""
    c = (x0+x1)/2; w = (x1-x0)/2
    for y, q in ys:
        for sx in (-1, 1): b.quad([(c+sx*w, y, z1), (c+sx*w, y, z1-rise)]+[(c+sx*w*math.cos(R(90*i/n)), y, z1-rise+rise*math.sin(R(90*i/n))) for i in range(1, n+1)], mat, (0, q, 0))

def hood(b, x0, x1, z0, z1, rise, w, d, mat, n=8, y=0.0, legs=True):
    """Raised round-arched surround of an opening."""
    c = (x0+x1)/2; h = (x1-x0)/2; I = [(c+h*math.cos(R(180*i/n)), z1-rise+rise*math.sin(R(180*i/n))) for i in range(n+1)]; O = [(c+(h+w)*math.cos(R(180*i/n)), z1-rise+(rise+w)*math.sin(R(180*i/n))) for i in range(n+1)]
    if legs: I = [(x1, z0)]+I+[(x0, z0)]; O = [(x1+w, z0)]+O+[(x0-w, z0)]
    m = len(I); vs = [(p[0], y+d, p[1]) for p in I]+[(p[0], y+d, p[1]) for p in O]+[(p[0], y, p[1]) for p in O]
    b.raw(vs, [(i, i+1, m+i+1, m+i) for i in range(m-1)]+[(m+i, m+i+1, 2*m+i+1, 2*m+i) for i in range(m-1)], mat)

def onion(b, x, y, z, r, h, mat="blue", seg=12, stars=0):
    """Onion dome on a short neck, with a plain ball and spike on top (h = height of the bulb)."""
    prof = [(0.80, 0.0), (0.98, 0.10), (1.05, 0.22), (0.98, 0.36), (0.76, 0.52), (0.46, 0.68), (0.22, 0.82), (0.10, 0.94), (0.06, 1.0)]
    b.lathe([(r*a, h*q) for a, q in prof], x, y, z, mat, seg); b.lathe([(r*0.13, 0), (0.0, r*0.10)], x, y, z+h-r*0.02, "brass", 6)
    b.lathe([(0, 0), (r*0.16, r*0.14), (0, r*0.30)], x, y, z+h, "brass", 8); b.cyl(x, y, z+h+r*0.26, z+h+r*0.85, r*0.035, "brass", 5, r2=0.005, cap="")
    for i in range(stars):
        a = 2*math.pi*(i+0.5*(i % 2))/stars; q = (0.24, 0.52)[i % 2]; j = max(k_ for k_ in range(len(prof)) if prof[k_][1] <= q); (r0, h0), (r1, h1) = prof[j], prof[j+1]; f = (q-h0)/(h1-h0); rr = r*(r0+(r1-r0)*f)+0.02
        n = V((math.cos(a), math.sin(a), 0.3*(r0-r1)/(h1-h0)*r/h)).normalized(); t = V((-math.sin(a), math.cos(a), 0)); u = n.cross(t); c = V((x+rr*math.cos(a), y+rr*math.sin(a), z+h*q)); e = r*0.13
        b.quad([c+(t*math.cos(R(45*m))+u*math.sin(R(45*m)))*(e if m % 2 == 0 else e*0.38)+n*0.01 for m in range(8)], "brass", n)

def church():
    """Village church: white plaster on a stone plinth, bell tower with a walkable stair and open belfry under an onion dome, nave with pews, apse."""
    b = Bld("church", 1.6, 81); b.tol = 0.12; b.rib = 0.9; X = 4.8; y0, y1 = -8.6, 6.6; t = 0.45; fl = FL; H = 6.5; tx = 2.7; ty0, ty1 = 6.6, 12.0; tt = 0.40; cy = (ty0+ty1)/2; q = tx-tt; TB = fl+12.0; TH = TB+3.75; g = TI/2; ra = 3.4
    kw = dict(mo="plaster", mi="white", t=t, fl=fl, cls="stone"); tw = dict(style="tall", casing=None, sillout="stone", sillin="stone", fire=False, frame="wood_dark")
    b.base(-X, X, y0, y1, fl, size=(1.3, 0.42)); b.base(-tx, tx, y1, ty1, fl, size=(1.3, 0.42)); b.slab(-X+t, X-t, y0+t, y1-t, fl-0.1, fl, "stone", None, "stone", planks="xy", step=1.1, joint="concrete_dark"); b.slab(-q, q, y1-t, ty1-tt, fl-0.1, fl, "stone", None, "stone")
    # nave
    wy = (4.2, 1.0, -2.2, -5.4); hs = []
    for sd, x in (("L", -X), ("R", X)):
        ops = [win(y, 1.15, 3.0, 1.5, **tw) for y in wy if not (sd == "R" and y == -5.4)]+([door(-5.4, "side", "plank", "in", mat="wood", ext=True, reach=2.6)] if sd == "R" else []); j = b.wall(sd, x, y0+t, y1-t, fl-0.02, H, ops, **kw)
        with b.side(sd, x):
            for h in j["holes"]:
                if h[2] < fl+0.5: continue
                arch(b, h[0], h[1], h[3], 0.55, ((-0.06, 1), (-t+0.06, -1)), "plaster"); hood(b, h[0], h[1], h[2], h[3], 0.55, 0.14, 0.05, "white")
            for u in ([-6.45, -2.6, 0.6, 3.8, 8.3] if sd == "R" else [6.3, 2.6, -0.6, -3.8, -8.3]):      # buttresses
                b.prism([(0, -0.4), (0.62, -0.4), (0.62, 2.6), (0.38, 3.2), (0.38, 4.7), (0, 5.4)], u-0.28, u+0.28, 'yz', "plaster", "stone"); b.box(u-0.31, u+0.31, 0, 0.66, -0.3, fl+0.02, "stone", skip="b")
    b.wall("F", y1, -X, X, fl-0.02, H, [gap(0, 1.4, 2.3, id="pass")], **kw); b.gable_end("F", y1, -X, X, H, 41, t, "plaster", "plain", "stone", vent=False); b.gable_end("B", y0, -X, X, H, 41, t, "plaster", "plain", "stone", vent=False)
    b.wall("B", y0, -X, X, fl-0.02, H, [gap(0, 4.4, 5.2, id="apse")], **kw)
    with b.side("B", y0): arch(b, -2.2, 2.2, fl+5.2, 2.0, ((-t, -1), (-0.05, 1)), "white", 6)
    b.slab(-X+t, X-t, y0+t, y1-t, H-0.16, H, None, "wood_light", "wood", planks=None, lines=True); [b.box(-X+t, X-t, y-0.12, y+0.12, H-0.42, H-0.16, "wood_dark", "wood", skip="ulr") for y in (5.0, 2.6, -0.6, -3.8, -7.0)]
    b.gable(-X, X, y0, y1, H, 41, "y", 0.45, 0.3, "seam", "roof_metal", barge="white", under="wood", cls="sheet", tails=False, rr=0.16)
    for sd, x in (("L", -X), ("R", X)):
        with b.side(sd, x): b.hexa([(-y1 if sd == "R" else y0, 0, H-0.45), (-y0 if sd == "R" else y1, 0, H-0.45), (-y0 if sd == "R" else y1, 0.08, H-0.45), (-y1 if sd == "R" else y0, 0.08, H-0.45), (-y1 if sd == "R" else y0, 0, H-0.15), (-y0 if sd == "R" else y1, 0, H-0.15), (-y0 if sd == "R" else y1, 0.24, H-0.15), (-y1 if sd == "R" else y0, 0.24, H-0.15)], "white", skip="b")
    # apse: seven wall segments and a half cone
    n = 7; da = 180/n; ap = ra*math.cos(R(da/2)); hw = ra*math.sin(R(da/2)); he = 5.3
    for i in range(n):
        with b.at(0, y0+0.05, 0, 90+da*(i+0.5)):       # local +y points outwards
            o = [win(0, 0.8, 1.9, 1.7, **dict(tw, style="plain"))] if i in (1, 5) else []
            b.wall("F", ap, -hw, hw, DEEP, he, o, **dict(kw, ends="", lines=False)); b.box(-hw-0.03, hw+0.03, ap, ap+0.06, DEEP, fl, "stone", skip="lrbd"); b.box(-hw-0.04, hw+0.04, ap, ap+0.12, he-0.25, he, "white", skip="lrb")
            if o: hood(b, -0.4, 0.4, fl+1.7, fl+3.6, 0.4, 0.11, 0.05, "white", 6, ap); arch(b, -0.4, 0.4, fl+3.6, 0.36, ((ap-0.06, 1),), "plaster")
            de = ap+0.35; we = hw*de/ap; zr = 8.0; L_ = math.hypot(de, zr-he); P = lambda u, s_, de=de: V((u, de*(1-s_), he+(zr-he)*s_)); b.slope(P, lambda s_: -we*(1-s_), lambda s_: we*(1-s_), L_, (0, zr-he, de), "plain", "roof_metal", 0.05, "wood_dark", "sheet"); b.beam(P(-we, 0)+V((0, 0, 0.08)), P(0, 1)+V((0, 0, 0.08)), 0.05, 0.07, "roof_metal", skip="d")
    b.quad([(1.0*(ra-0.4)*math.cos(R(a)), y0+0.05-(ra-0.4)*math.sin(R(a)), fl) for a in range(0, 181, 15)], "stone", (0, 0, 1)); b.box(-2.9, 2.9, y0-ra+0.3, y0+t, DEEP, fl-0.004, None, "stone"); b.quad([(1.0*(ra-0.3)*math.cos(R(a)), y0+0.05-(ra-0.3)*math.sin(R(a)), he-0.02) for a in range(0, 181, 15)], "white", (0, 0, -1))
    # tower
    sl = dict(style="plain", frame="wood_dark", sillout="stone", casing=None, sillin="stone", fire=False)
    hf = b.wall("F", ty1, -tx, tx, fl-0.02, TB, [door(0, "front", "plank", "in", mat="wood", frame="wood_dark"), win(0, 0.9, 1.7, 9.0, **sl), win(0, 0.7, 1.1, 5.2, **sl)], **dict(kw, t=tt)); hl = b.wall("L", -tx, ty0, ty1-tt, fl-0.02, TB, [win(cy, 0.8, 1.6, 9.4, **sl)], **dict(kw, t=tt)); hr = b.wall("R", tx, ty0, ty1-tt, fl-0.02, TB, [win(cy, 0.8, 1.6, 6.9, **sl)], **dict(kw, t=tt)); b.wall("B", ty0+0.02, -tx, tx, H, TB, [win(0, 0.7, 1.1, 10.2-0.3, **sl)], **dict(kw, t=tt+0.02, ends=""))
    for sd, ps, j in (("F", ty1, hf), ("L", -tx, hl), ("R", tx, hr)):
        with b.side(sd, ps):
            for h in j["holes"]:
                if h[2] > 1: arch(b, h[0], h[1], h[3], (h[1]-h[0])*0.45, ((-0.05, 1),), "plaster"); hood(b, h[0], h[1], h[2], h[3], (h[1]-h[0])*0.45, 0.12, 0.05, "white", 6)
    bel = dict(kw, t=tt, fl=TB, mi="plaster")
    for sd, ps, a0, a1 in (("F", ty1, -tx, tx), ("B", ty0, -tx, tx), ("L", -tx, ty0+tt, ty1-tt), ("R", tx, ty0+tt, ty1-tt)):
        c = 0 if sd in "FB" else cy; j = b.wall(sd, ps, a0, a1, TB, TH, [gap(c, 1.9, 3.2, 0.95)], **bel); h = j["holes"][0]
        with b.side(sd, ps):
            arch(b, h[0], h[1], h[3], 0.9, ((-0.02, 1), (-tt+0.02, -1)), "plaster", 5); hood(b, h[0], h[1], h[2], h[3], 0.9, 0.16, 0.06, "white", 8); b.box(h[0]-0.12, h[1]+0.12, -tt-0.03, 0.10, h[2]-0.10, h[2]+0.005, "stone", None, 0, "")
            if sd != "B": b.mark(b.num("win"), (h[0]+h[1])/2, -tt-0.6, TB, 0)
            for u in (-tx+0.02, tx-0.42) if sd in "FB" else (-cy-tx+0.02 if sd == "R" else ty0+0.02, -cy+tx-0.42 if sd == "R" else ty1-0.42): b.box(u, u+0.40, 0, 0.07, fl if sd == "F" else (0.3 if sd != "B" else 10.5), TH, "white", skip="bdu")
    b.cornice(-tx, tx, ty0, ty1, TB-0.35, "white", 0.28, 0.16); b.cornice(-tx, tx, ty0, ty1, TH, "white", 0.34, 0.26); b.box(-tx, tx, ty0, ty1, TH, TH+0.34, "white", "stone", skip="lrbfd"); b.quad([(-q, ty0+tt, TH), (q, ty0+tt, TH), (q, ty1-tt, TH), (-q, ty1-tt, TH)], "wood", (0, 0, -1))
    z = TH+0.34; e, i_ = tx+0.30, 1.9; b.raw([(sx*e, cy+sy*e, z) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]+[(sx*i_, cy+sy*i_, z+0.95) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)], "roof_metal", "sheet")
    b.cyl(0, cy, z+0.6, z+2.0, 1.75, "plaster", 8, cls="stone", cap=""); b.cyl(0, cy, z+2.0, z+2.22, 1.92, "white", 8, r2=2.02, cap="ud")
    for i in range(8):
        with b.at(0, cy, 0, 45*i+22.5): w_ = 1.75*math.cos(R(22.5)); b.quad([(-0.26, w_+0.012, z+1.02), (0.26, w_+0.012, z+1.02), (0.26, w_+0.012, z+1.60), (0.13, w_+0.012, z+1.80), (-0.13, w_+0.012, z+1.80), (-0.26, w_+0.012, z+1.60)], "black", (0, 1, 0))
    onion(b, 0, cy, z+2.22, 2.0, 24.0-z-2.22-1.7, "blue", 14, 14); b.cyl(0, cy, z+2.2, 22.5, 1.7, None, r2=0.3, cls="sheet", cseg=6)
    b.cyl(0, -4.6, 10.4, 11.5, 0.50, "plaster", 8, cap=""); b.cyl(0, -4.6, 11.5, 11.6, 0.62, "white", 8, cap="ud"); onion(b, 0, -4.6, 11.6, 0.72, 1.6, "blue", 10)
    # tower stairs: square spiral with corner landings
    w = 1.1; go = (2*q-2*w)/9; dz = 2.0; c0 = q-w; yw = [180, -90, 0, 90]; sp = [(-q+w/2, c0), (-c0, -q+w/2), (q-w/2, -c0), (c0, q-w/2)]; cn = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for i in range(6):
        sx, sy = sp[i % 4]; z = fl+dz*i; b.flight(sx, cy+sy, z, z+dz, yw[i % 4], w, 10, go, "wood", ids=(f"t{i}a", f"t{i}b"), rails="l", rmat="wood", rstep=2.6, side="wood_dark")
        if i < 5: kx, ky = cn[i % 4]; b.box(*sorted((kx*q, kx*c0)), *sorted((cy+ky*q, cy+ky*c0)), z+dz-0.18, z+dz, "wood", "wood"); b.box(kx*c0-0.05*(kx > 0), kx*c0+0.05*(kx < 0), cy+ky*c0-0.05*(ky > 0), cy+ky*c0+0.05*(ky < 0), z+dz-0.3, z+dz+0.95, "wood", "wood")
        if i: b.path(f"t{i-1}b", f"t{i}a")
    b.slab(-q, q, ty0+tt, ty1-tt, TB-0.18, TB, "wood_light", "wood", "wood", holes=[(-q, c0, ty0+tt, cy-c0)], edge="wood", planks="y", step=0.4); b.rail([(-q+0.04, cy-c0+0.05, TB), (c0-0.02, cy-c0+0.05, TB)], 0.95, "wood", step=1.8); b.rail([(-q+0.04, ty0+tt+0.05, TB), (c0, ty0+tt+0.05, TB)], 0.95, "wood", step=1.8)
    b.box(-0.12, 0.12, ty0+0.1, ty1-0.1, TH-0.35, TH-0.10, "wood_dark", "wood"); b.lathe([(0.52, 0), (0.50, 0.10), (0.36, 0.42), (0.27, 0.75), (0.16, 0.92), (0, 0.95)], 0, cy+0.3, TH-1.35, "brass", 12); b.lathe([(0, 0.9), (0.46, 0.05), (0.52, 0.0)], 0, cy+0.3, TH-1.35, "metal_dark", 12); b.lathe([(0, -0.12), (0.07, -0.05), (0.03, 0.8)], 0, cy+0.3, TH-1.35, "metal_dark", 6)
    b.nav("bf", 1.75, cy-0.3, TB); b.nav("bf2", -0.8, cy+0.9, TB); b.path("t5b", "bf", "bf2"); b.pos(1.5, cy+1.5, TB, to=(1.5, 20)); b.pos(-1.6, cy+0.9, TB, to=(-9, cy))
    # entrance, floor plan nodes
    with b.side("F", ty1):
        with b.at(0, 0, fl): b.stoop(3.0, 1.2, mat="stone", cls="stone")
        with b.at(0, 0, 0): o_porch(b, 2.5, 1.15, 2.95, pitch=40, mat="roof_metal", style="seam", frame="wood", barge="white", front="siding", fmat="wood")
    with b.side("R", X):
        with b.at(5.4, 0, fl): b.stoop(1.8, 0.95, mat="stone", cls="stone")
        with b.at(5.4, 0, 0): o_canopy(b, 1.9, 0.95, 2.74, "roof_metal", "seam")
    b.nav("ps", 0, ty1+0.65); b.nav("out", 0, ty1+2.6, 0, out=True); b.nav("tw", 0, cy); b.path("out", "ps", "front", "tw", "pass"); b.nav("ta", -1.2, cy+1.8); b.path("tw", "ta", "t0a")
    b.nav("n1", 0, 5.2); b.nav("n2", 0, 0.5); b.nav("n3", 0, -5.4); b.nav("n4", 0, -7.4); b.nav("n5", 0, -10.0); b.path("pass", "n1", "n2", "n3", "n4", "apse", "n5"); b.nav("sd", 3.6, -5.4); b.path("n3", "sd", "side"); b.nav("nl", -3.4, 5.2); b.nav("nr", 3.4, 5.2); b.path("n1", "nl"); b.path("n1", "nr"); b.nav("sl", -3.4, -5.4); b.path("n3", "sl")
    # pews, screen, altar, candles
    for y in (3.6, 2.4, 1.2, 0.0, -1.2, -2.4, -3.6):
        for sx in (-1, 1):
            a, c = sorted((sx*0.95, sx*4.0)); b.box(a, c, y-0.18, y+0.20, 0.42+fl, 0.47+fl, "wood_light", "wood"); b.box(a, c, y+0.20, y+0.25, 0.42+fl, 0.92+fl, "wood_light", "wood"); [b.box(u-0.03, u+0.03, y-0.18, y+0.25, fl, 0.62+fl, "wood", "wood", skip="d") for u in (a, c)]
    ys = y0+t+0.35
    for sx in (-1, 1):
        a, c = sorted((sx*0.85, sx*(X-t))); b.box(a, c, ys-0.08, ys+0.08, fl, fl+2.9, "wood", "wood", skip="d"); b.box(a, c, ys-0.12, ys+0.13, fl+2.9, fl+3.05, "brass"); b.box(a, c, ys+0.08, ys+0.12, fl, fl+0.8, "wood_dark", skip="bd")
        for i in range(3): u = sx*(1.45+1.05*i); b.box(u-0.38, u+0.38, ys+0.08, ys+0.12, fl+0.95, fl+2.65, "brass", skip="b"); b.quad([(u+0.30*x, ys+0.125, fl+zz) for x, zz in ((-1, 1.03), (1, 1.03), (1, 2.2), (0.7, 2.45), (0, 2.57), (-0.7, 2.45), (-1, 2.2))], ("blue", "red", "green")[i], (0, 1, 0)); b.quad([(u+0.16*math.cos(R(a_)), ys+0.13, fl+1.95+0.16*math.sin(R(a_))) for a_ in range(0, 360, 45)], "yellow", (0, 1, 0)); b.quad([(u+0.15*x, ys+0.13, fl+zz) for x, zz in ((-1, 1.1), (1, 1.1), (0.8, 1.6), (0.3, 1.78), (-0.3, 1.78), (-0.8, 1.6))], "white", (0, 1, 0)); 
    b.box(-0.8, 0.8, -10.9, -10.2, fl, fl+1.0, "white", "wood", skip="d"); b.box(-0.88, 0.88, -10.96, -10.14, fl+1.0, fl+1.06, "brass", "wood"); b.loot(0, -10.5, fl+1.06)
    for x, y in ((-2.6, -5.9), (2.2, -6.6), (-1.6, 5.75), (1.6, 5.75)): b.lathe([(0.20, 0), (0.03, 0.06), (0.03, 0.92), (0.24, 1.0), (0, 1.0)], x, y, fl, "brass", 8); [b.box(x+a-0.015, x+a+0.015, y+c-0.015, y+c+0.015, fl+1.0, fl+1.0+h, m, skip="d") for a, c, h, m in ((0.1, 0, .22, "white"), (-0.08, 0.06, .16, "white"), (0, -0.1, .19, "white"))]
    for y in (3.0, -2.6): b.box(-0.012, 0.012, y-0.012, y+0.012, 4.2, H-0.42, "metal_dark", skip="ud"); b.lathe([(0.72, 0), (0.78, 0.10), (0.70, 0.10)], 0, y, 4.0, "brass", 10); b.beam((-0.72, y, 4.06), (0.72, y, 4.06), 0.03, 0.03, "brass"); b.beam((0, y-0.72, 4.06), (0, y+0.72, 4.06), 0.03, 0.03, "brass"); [b.box(0.74*math.cos(a)-0.03, 0.74*math.cos(a)+0.03, y+0.74*math.sin(a)-0.03, y+0.74*math.sin(a)+0.03, 4.1, 4.28, "light_white", skip="d") for a in (0.3, 1.35, 2.4, 3.45, 4.5, 5.55)]
    with b.at(-X+t, 5.35, fl, -90): f_cabinet(b, 1.0)
    b.pos(-1.5, 4.8, fl, to=(0, 12)); b.pos(3.3, 4.7, fl, to=(0, 7)); b.pos(-3.0, -5.0, fl, to=(0, 7)); b.pos(1.3, -6.85, fl, to=(0, 7)); b.pos(-1.6, -9.6, fl, to=(0, 7)); b.finish(16000)

def ribs(b, u0, u1, w0, w1, holes, mat, step=0.45, w=0.10, d=0.05, tint=(0.75, 1.0)):
    """Corrugated sheet: V ribs over a wall face (wall frame)."""
    n = max(1, round((u1-u0)/step))
    for i in range(n):
        u = u0+(u1-u0)*(i+0.5)/n; t = b.rt(*tint)
        for a, c in minus(w0, w1, [h[2:4] for h in holes if h[0]-w < u < h[1]+w]): b.raw([(u-w, 0.001, a), (u, d, a), (u+w, 0.001, a), (u-w, 0.001, c), (u, d, c), (u+w, 0.001, c)], [(0, 3, 4, 1), (1, 4, 5, 2)], mat, None, [t*0.8, t, t*0.8]*2)

def f_pallet(b, load="crate", h=0.9):
    """Euro pallet with a load (centred)."""
    for x in (-0.5, 0, 0.5): b.box(x-0.06, x+0.06, -0.4, 0.4, 0, 0.10, "wood_light", skip="du", tint=0.6)
    b.box(-0.6, 0.6, -0.4, 0.4, 0.10, 0.14, "wood_light", None, skip="d", tint=0.8); b.box(-0.6, 0.6, -0.4, 0.4, 0, 0.14, None, "wood")
    if load == "crate": b.box(-0.55, 0.55, -0.37, 0.37, 0.14, h, "wood_light", "wood", skip="d", tint=b.rt(0.7, 1)); [b.box(x-0.05, x+0.05, *sorted((q*0.37, q*0.385)), 0.14, h, "wood", skip="d"+("b" if q > 0 else "f")) for x in (-0.5, 0.5) for q in (-1, 1)]
    elif load == "bags": [b.hexa([(p*(0.53 if z_ else 0.55)+0.0*i, q_*(0.30 if z_ else 0.36), 0.14+0.23*j+0.22*z_) if False else (-0.55+0.55*i+(0.53 if p > 0 else 0)+(0.05*z_ if p < 0 else -0.05*z_), q_*(0.37-0.05*z_), 0.14+0.23*j+0.22*z_) for z_ in (0, 1) for p, q_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "sandbag", skip="d", tint=b.rt(0.7, 1)) for j in range(max(1, int((h-0.14)/0.22))) for i in range(2)]; b.box(-0.55, 0.53, -0.36, 0.36, 0.14, h, None, "earth")
    elif load == "boxes": [b.box(-0.56+0.38*i+0.01, -0.18+0.38*i-0.01, -0.36+0.36*l, 0.36*l-0.01, 0.14+0.33*j, 0.46+0.33*j, "wood_light", skip="d", tint=b.rt(0.6, 1)) for j in range(max(1, int((h-0.14)/0.33))) for i in range(3) for l in (0, 1) if b.rnd.random() < 0.95]; b.box(-0.56, 0.56, -0.36, 0.36, 0.14, h, None, "wood")

def warehouse():
    """Steel-frame warehouse: concrete dado, corrugated walls, low gable roof with skylights, two vehicle doors at the front, one at the back, pallet racks, foreman's platform."""
    b = Bld("warehouse", 1.6, 91); b.tol = 0.14; b.lite = True; b.rib = 1.2; x0, x1, y0, y1 = -7.0, 7.0, -12.0, 12.0; fl = 0.08; H = 5.35; pitch = 13.0; tp = math.tan(R(pitch)); t = 0.25; zd = 1.0; top = lambda x: H+(7-abs(x))*tp
    b.box(x0, x1, y0, y1, DEEP, fl, "concrete", "concrete", skip="du"); b.slab(x0+0.02, x1-0.02, y0+0.02, y1-0.02, fl-0.06, fl, "concrete", None, None, planks="xy", step=4.0, joint="concrete_dark")
    for yy, q, xs in ((y1, 1, (-3.5, 3.5)), (y0, -1, (3.4,))):
        for x in xs: b.prism([(yy-q*0.01, fl), (yy+q*1.0, -0.25), (yy+q*1.0, DEEP), (yy-q*0.01, DEEP)], x-2.3, x+2.3, 'yz', "concrete", "concrete")
    fr = [gap(-3.5, 4.0, 4.1, id="g1"), gap(3.5, 4.0, 4.1), door(0, "front", "metal", "out", mat="orange", frame="metal_worn", ext=True, drop=fl)]; bk = [gap(3.4, 4.0, 4.1, id="g2"), door(-3.2, "back", "metal", "out", mat="orange", frame="metal_worn", ext=True, drop=fl)]
    for sd, y, ops in (("F", y1, fr), ("B", y0, bk)):
        b.wall(sd, y, x0, x1, fl-0.02, zd, [o if o["kind"] == "gap" and not o.get("id") else gap(o["c"], o["w"], 9) for o in ops], "concrete", "concrete", t, fl, "concrete", ends="lru"); b.gable_wall(sd, y, x0, x1, zd, H, pitch, 0.10, ops, "roof_metal", "roof_metal", "sheet", fl=fl); _, sg = SIDE[sd]
        with b.side(sd, y):
            hh = [(sg*o["c"]-o["w"]/2, sg*o["c"]+o["w"]/2, fl+o["z0"], fl+o["z1"]) for o in ops]; n = 30
            for i in range(n):
                u = -7+14*(i+0.5)/n; tt = b.rt(0.75, 1)
                for a, c in minus(zd, top(u)-0.02, [h[2:4] for h in hh if h[0]-0.1 < u < h[1]+0.1]): b.raw([(u-0.1, 0.001, a), (u, 0.05, a), (u+0.1, 0.001, a), (u-0.1, 0.001, c), (u, 0.05, c), (u+0.1, 0.001, c)], [(0, 3, 4, 1), (1, 4, 5, 2)], "roof_metal", None, [tt*0.8, tt, tt*0.8]*2)
            for a, c in minus(-7.05, 7.05, [h[:2] for h in hh if h[3] > 4]): b.box(a, c, 0.0, 0.07, 3.35, 3.75, "blue", skip="b")
            for h in hh:
                if h[1]-h[0] > 2: b.ring(h[0]-0.12, h[1]+0.12, 0, h[3]+0.12, 0.12, -t, 0.09, "yellow", bottom=False, outer=True); b.box(h[0]-0.1, h[1]+0.1, 0.09, 0.62, h[3]+0.12, h[3]+0.62, "metal_worn", "sheet", 0.0, "b")
    with b.side("F", y1):       # the second vehicle door is down
        b.box(1.5, 5.5, -0.16, -0.08, fl, fl+4.1, "white", "sheet", skip="lrdu"); [b.box(1.5, 5.5, -0.08, -0.055, fl+0.29*i+0.03, fl+0.29*(i+1)-0.03, "white", skip="blr", tint=b.rt(0.75, 1)) for i in range(14)]; b.box(3.3, 3.7, -0.06, -0.02, fl+0.42, fl+0.50, "metal_dark", skip="b")
    for sd, x in (("L", x0), ("R", x1)):
        b.wall(sd, x, y0+t, y1-t, fl-0.02, zd, (), "concrete", "concrete", t, fl, "concrete", ends="u"); ops = [win(y, 2.4, 1.1, 2.7, style="ind", sillout=None, board=False, fire=False, frame="white") for y in ((-7.5, 0.0, 7.5) if sd == "L" else (-7.5, 7.5))]+([gap(-1.0, 1.2, 1.9, 0.92)] if sd == "R" else [])
        j = b.wall(sd, x, y0+0.1, y1-0.1, zd, H, [o for o in ops if o["kind"] == "win"], "roof_metal", "roof_metal", 0.10, fl, "sheet", lines=False)
        with b.side(sd, x): ribs(b, j["u0"], j["u1"], zd, H, j["holes"], "roof_metal", 0.5, 0.1); b.box(j["u0"]-0.1, j["u1"]+0.1, 0, 0.07, 3.98 if False else 1.0, 1.10, "blue", skip="b")
    b.gable(x0, x1, y0, y1, H, pitch, "y", 0.35, 0.35, "seam", "roof_metal", th=0.06, barge="blue", under="roof_metal", tails=False, cls="sheet", gutter="roof_metal", pipes="lr")
    for sx in (-1, 1):      # skylight strips
        for y in (-8.0, -2.7, 2.7, 8.0):
            P = lambda x, y_: (sx*x, y_, top(x)+0.115); b.quad([P(2.4, y-1.4), P(5.0, y-1.4), P(5.0, y+1.4), P(2.4, y+1.4)], "glass", (0, 0, 1)); b.quad([(sx*2.4, y-1.4, top(2.4)-0.012), (sx*5.0, y-1.4, top(5.0)-0.012), (sx*5.0, y+1.4, top(5.0)-0.012), (sx*2.4, y+1.4, top(2.4)-0.012)], "light_white", (0, 0, -1))
    # frames
    for y in (-11.75, -7.05, -2.35, 2.35, 7.05, 11.75):
        for sx in (-1, 1): b.box(*sorted((sx*6.72, sx*6.46)), y-0.10, y+0.10, fl, H, "metal_worn", "metal", skip="du"); b.beam((sx*6.75, y, H-0.10), (0, y, top(0)-0.14), 0.12, 0.26, "metal_worn", skip="bf"); b.beam((sx*6.5, y, H-1.1), (sx*5.2, y, top(5.2)-0.25), 0.08, 0.14, "metal_worn", skip="bf")
    for x in (-5.0, -2.5, 2.5, 5.0): b.box(x-0.05, x+0.05, y0+0.1, y1-0.1, top(x)-0.13, top(x)-0.02, "metal_worn", skip="bfu")
    for x, y in ((-3.5, 5.5), (3.2, 5.5), (-3.5, -5.5), (3.2, -5.5)): b.lathe([(0.26, 0), (0.08, 0.22), (0, 0.24)], x, y, 4.7, "green", 8); b.lathe([(0, 0.0), (0.20, 0.05)], x, y, 4.68, "light_white", 6); b.box(x-0.01, x+0.01, y-0.01, y+0.01, 4.9, top(x)-0.05, "black", skip="du")
    # pallet racks
    def rack(x, ya, yb, lev=(1.5, 2.9), d=1.0):
        n = max(1, round((yb-ya)/2.6))
        for i in range(n+1):
            y = ya+(yb-ya)*i/n
            for dx in (-d/2, d/2): b.box(x+dx-0.045, x+dx+0.045, y-0.045, y+0.045, fl, lev[-1]+1.1, "blue", "metal", skip="d")
            b.beam((x-d/2, y, fl+0.5), (x+d/2, y, 1.4), 0.03, 0.04, "blue"); b.beam((x+d/2, y, 1.6), (x-d/2, y, 2.6), 0.03, 0.04, "blue")
        for z in lev:
            for dx in (-d/2, d/2): b.box(x+dx-0.03, x+dx+0.03, ya, yb, z-0.12, z-0.02, "orange", "metal", skip="bf")
            b.box(x-d/2, x+d/2, ya, yb, z-0.02, z, "wood_light", "wood", skip="bf", tint=0.7)
        for z in (fl,)+lev:
            for i in range(n):
                for j in range(2):
                    if b.rnd.random() < (0.80 if z > 0.2 else 0.72):
                        with b.at(x, ya+(yb-ya)*(i+0.27+0.46*j)/n, z, 90): f_pallet(b, b.rnd.choice(("crate", "crate", "boxes" if z > 0.2 else "bags", "bags")), b.rnd.choice((0.7, 0.9, 1.05)))
    rack(-0.35, -6.8, 1.0); rack(-5.7, 1.2, 6.6, (1.5,)); rack(5.75, 1.0, 6.4)
    # foreman's platform in the back left corner
    zp = 2.85; b.box(-6.72, -2.6, -11.72, -8.4, zp-0.16, zp, "metal_worn", "metal"); b.quad([(-6.7, -11.7, zp+0.004), (-2.62, -11.7, zp+0.004), (-2.62, -8.42, zp+0.004), (-6.7, -8.42, zp+0.004)], "wood_light", (0, 0, 1)); [b.box(x-0.08, x+0.08, y-0.08, y+0.08, fl, zp-0.16, "yellow", "metal", skip="du") for x, y in ((-2.75, -8.5), (-6.55, -8.5), (-2.75, -11.6 if False else -10.9))]
    b.flight(-5.95, -8.4+14*0.27, fl, zp, 180, 1.1, 15, 0.27, "metal_worn", "metal", "open", side="yellow", ids=("s0", "s1"), rails="l", rmat="yellow", rstep=2.0); b.rail([(-5.35, -8.45, zp), (-2.65, -8.45, zp), (-2.65, -11.65, zp)], 1.0, "yellow", 0.05, 1.6)
    with b.at(-3.9, -11.7, zp): f_desk(b, "metal_worn", pc=True)
    with b.at(-6.7, -10.5, zp, -90): f_cabinet(b, 1.0, 0.4, 1.3, "metal_worn")
    # loose goods and nodes
    for x, y, a, l, h in ((5.2, -3.2, 5, "crate", 1.05), (3.6, -3.4, -4, "bags", 0.82), (5.3, -4.4, 0, "boxes", 0.9), (-3.4, -4.2, 88, "crate", 1.05), (-4.9, 9.9, 0, "bags", 0.65)):
        with b.at(x, y, fl, a): f_pallet(b, l, h)
    for x, y, m in ((6.2, -8.9, "blue"), (6.2, -9.6, "red"), (5.5, -9.4, "blue"), (0.9, 11.3, "metal_worn")): o_barrel_at(b, x, y, fl, m)
    b.nav("of", -3.5, y1+1.7, 0, out=True); b.nav("ob", 3.4, y0-1.7, 0, out=True)
    for id, x, y in (("a1", -3.4, 9.2), ("a2", 0, 10.2), ("a3", 3.1, 9.0), ("b1", -2.9, 3.0), ("b2", 2.6, 3.0), ("c1", -2.7, -2.6), ("c2", 2.0, -3.6), ("d1", -2.3, -7.9), ("d2", 3.4, -8.2), ("d3", -1.75, -10.3), ("e1", -4.6, -3.0), ("a4", 5.4, 9.0)): b.nav(id, x, y, fl)
    b.path("of", "g1", "a1", "a2", "front"); b.path("a2", "a3", "a4"); b.path("a1", "b1", "c1", "d1", "d2", "g2", "ob"); b.path("a3", "b2", "c2", "d2"); b.path("d1", "d3"); b.nav("bk", -3.2, -10.9, fl); b.path("d3", "bk", "back"); b.nav("s00", -5.3, -3.4, fl); b.path("c1", "e1", "s00"); b.path("e1", "s0"); b.nav("pl", -4.3, -9.3, zp); b.path("s1", "pl"); b.links.append(("a1", "a3")) if False else None
    b.pos(-5.6, 9.0, fl, to=(-3.5, 12)); b.pos(5.6, 10.6, fl, to=(0, 12)); b.pos(-1.7, 2.2, fl, to=(-3.5, 12)); b.pos(1.0, 2.0, fl, to=(0, 12)); b.pos(4.3, -2.2, fl, to=(2.5, 12)); b.pos(5.7, -10.9, fl, to=(3.4, 0)); b.pos(-3.4, -9.1, zp, to=(3, 0)); b.pos(-5.8, -9.4, zp, to=(-3, 8)); b.loot(-5.2, 5.2, fl+0.0) if False else None; b.loot(4.4, 9.8, fl); b.loot(-6.2, 8.6, fl); b.finish(16000)

def factory_hall():
    """Brick factory with saw-tooth roof: sliding front gate, open rear gate, side doors, crane, machines, two-level office corner."""
    b = Bld("factory_hall", 1.8, 95); b.tol = 0.13; b.lite = True; b.rib = 1.1; x0, x1, y0, y1 = -11.0, 11.0, -18.0, 18.0; fl = 0.10; H = 6.9; t = 0.38; ZT = 9.9; g = TI/2
    b.box(x0, x1, y0, y1, DEEP, fl, None, "concrete"); b.slab(x0+t, x1-t, y0+t, y1-t, fl-0.06, fl, "concrete", None, None, planks="xy", step=4.5, joint="concrete_dark")
    iw = dict(style="ind", sillout="concrete", sillin="concrete", frame="metal_worn", board=False); kw = dict(mo="brick", mi="plaster", me="brick", t=t, fl=fl, cls="brick")
    ys = [-15.75+4.5*i for i in range(8)]; J = []
    J.append(("F", y1, b.wall("F", y1, x0, x1, fl-0.02, H, [gap(-1.0, 5.0, 4.6, id="gate"), door(-5.6, "wick", "metal", "in", mat="green", frame="metal_worn", ext=True, drop=fl), win(-8.7, 2.4, 2.6, 0.95, **iw), win(8.7, 2.4, 2.6, 0.95, **iw)], **kw)))
    J.append(("B", y0, b.wall("B", y0, x0, x1, fl-0.02, H, [gap(3.0, 4.6, 4.4, id="rear"), win(-2.4, 2.4, 2.6, 0.95, **iw), win(-6.0, 2.4, 1.6, 0.95, **iw), win(8.7, 2.4, 2.6, 0.95, **iw)], **kw)))
    J.append(("L", x0, b.wall("L", x0, y0+t, y1-t, fl-0.02, H, [win(y, 2.8, 2.6, 0.95, fire=i in (4, 6), **iw) for i, y in enumerate(ys) if i not in (0, 1, 3)]+[win(ys[0], 2.4, 1.6, 0.95, **iw), win(ys[1], 2.4, 1.6, 0.95, fire=False, **iw), door(ys[3], "left", "metal", "out", mat="green", frame="metal_worn", ext=True, drop=fl)], **kw)))
    J.append(("R", x1, b.wall("R", x1, y0+t, y1-t, fl-0.02, H, [win(y, 2.8, 2.6, 0.95, fire=i in (1, 5), **iw) for i, y in enumerate(ys) if i != 3]+[door(ys[3], "right", "metal", "out", mat="green", frame="metal_worn", ext=True, drop=fl)], **kw)))
    for sd, ps, j in J:
        with b.side(sd, ps):
            u0, u1 = j["u0"], j["u1"]; b.box(u0-(0.06 if sd in "FB" else 0), u1+(0.06 if sd in "FB" else 0), 0, 0.06, DEEP, fl+0.35, "concrete", skip="b") if sd in "LR" else [b.box(a, c, 0, 0.06, DEEP, fl+0.35, "concrete", skip="b") for a, c in minus(u0-0.06, u1+0.06, [h[:2] for h in j["holes"] if h[2] < 0.3])]
            b.bricks(u0, u1, 0.6, H-0.6, 90 if sd in "LR" else 55, holes=j["holes"], tint=(0.45, 1), size=(0.42, 0.11)); b.box(u0-(0.12 if sd in "FB" else 0), u1+(0.12 if sd in "FB" else 0), 0, 0.12, H-0.38, H-0.12, "brick", skip="b", tint=0.8); b.box(u0-(0.16 if sd in "FB" else 0), u1+(0.16 if sd in "FB" else 0), 0, 0.16, H-0.12, H+0.02, "concrete", skip="b")
            for h in j["holes"]:
                if h[2] > 0.5: b.box(h[0]-0.2, h[1]+0.2, 0, 0.05, h[3], h[3]+0.32, "concrete", skip="b", tint=0.9)
            piers = [18-4.5*i for i in range(9)] if sd in "LR" else ([-10.7, -7.05, 4.0, 6.9, 10.7] if sd == "F" else [-10.7, -7.1, -5.6, 0.45, 4.2, 10.7])
            for u in piers: u = max(u0+0.27 if sd in "LR" else -10.7, min(u1-0.27 if sd in "LR" else 10.7, u)); b.box(u-0.3, u+0.3, 0, 0.18, DEEP, H-0.38, "brick", "brick", skip="bdu", tint=b.rt(0.85, 1))
    # saw teeth: glass faces the back, sheet slopes to the front
    for i in range(4):
        ya, yb = y0+9*i, y0+9*(i+1); lo = H+0.15; P = lambda u, s_, ya=ya, yb=yb: V((u, yb+0.0-(yb-ya)*s_, lo+(ZT-lo)*s_)); L_ = math.hypot(9, ZT-lo); n = V((0, ZT-lo, 9)).normalized()
        b.slope(P, lambda s_: x0-0.3, lambda s_: x1+0.3, L_, n, "seam", "roof_metal", 0.10, "wood", "sheet", rows=3)
        for x, q in ((x0, -1), (x1, 1)): b.prism([(ya, H), (yb, H), (yb, lo), (ya, ZT)], *sorted((x, x-q*t)), 'yz', "brick", "brick"); b.beam(P(x+q*0.32, 0)+n*0.03, P(x+q*0.32, 1)+n*0.03, 0.05, 0.24, "concrete", up=n)
        b.box(x0, x1, ya-0.02, ya+0.22, H, H+0.75, "brick", "brick", skip="lrd"); b.box(x0+0.0, x1, ya+0.02, ya+0.18, ZT-0.25, ZT+0.10, "metal_worn", "sheet", skip="lr"); z0_, z1_ = H+0.75, ZT-0.25; b.box(x0+0.2, x1-0.2, ya+0.09, ya+0.11, z0_, z1_, None, "glass"); b.quad([(x0, ya+0.10, z0_), (x1, ya+0.10, z0_), (x1, ya+0.10, z1_), (x0, ya+0.10, z1_)], "glass", (0, -1, 0)); b.quad([(x0, ya+0.105, z0_), (x1, ya+0.105, z0_), (x1, ya+0.105, z1_), (x0, ya+0.105, z1_)], "glass", (0, 1, 0))
        for k_ in range(15): x = x0+22*k_/14; b.box(x-0.03, x+0.03, ya+0.05, ya+0.15, z0_, z1_, "metal_worn", skip="du")
        b.box(x0, x1, ya+0.06, ya+0.14, (z0_+z1_)/2-0.03, (z0_+z1_)/2+0.03, "metal_worn", skip="lr")
        for x in (-5.4, 5.4): b.beam((x, ya+0.2, H-0.05), (x, yb-0.05, H-0.05), 0.14, 0.24, "metal_worn", cls="metal", skip="bf"); b.beam((x, ya+0.25, ZT-0.35), (x, yb-0.3, H+0.05), 0.12, 0.18, "metal_worn", skip="bf"); [b.beam((x, ya+0.2+9*f, H), (x, ya+0.2+9*f, ZT-(ZT-H)*f-0.3), 0.08, 0.08, "metal_worn", up=(1, 0, 0), skip="bf") for f in (0.0, 0.3, 0.6)]
    b.box(x0, x1, y1-0.38, y1, H, H+0.16, "brick", "brick", skip="lrd")
    # columns, crane
    for y in (-9.0, 0.0, 9.0):
        b.box(x0+t, x1-t, y-0.12, y+0.12, H-0.32, H+0.02, "metal_worn", "metal", skip="lr")
        for x in (-5.4, 5.4): b.box(x-0.22, x+0.22, y-0.22, y+0.22, fl, H-0.3, "concrete", "concrete", 0.0, "du"); b.box(x-0.24, x+0.24, y-0.24, y+0.24, fl, fl+1.1, "yellow", None, 0, "du"); b.box(*sorted((x*0.99, x*0.88)), y-0.12, y+0.12, 5.1, 5.4, "metal_worn", "metal")
    for x in (-4.95, 4.95): b.box(x-0.10, x+0.10, y0+t+0.3, y1-t-0.3, 5.4, 5.7, "metal_worn", "metal", skip="")
    b.box(-5.1, 5.1, 4.4, 4.75, 5.72, 6.25, "yellow", "metal"); b.box(-5.15, -4.75, 4.0, 5.15, 5.7, 5.95, "yellow"); b.box(4.75, 5.15, 4.0, 5.15, 5.7, 5.95, "yellow"); b.box(0.9, 1.7, 4.25, 4.9, 5.35, 5.72, "metal_dark", "metal"); b.box(1.28, 1.32, 4.555, 4.595, 3.1, 5.35, "metal_dark"); b.box(1.17, 1.43, 4.45, 4.7, 2.85, 3.15, "yellow", None, 0.03); b.ob(k.pipe("hk", [(1.3, 4.575, 2.86), (1.3, 4.575, 2.66), (1.42, 4.575, 2.55), (1.30, 4.575, 2.44), (1.18, 4.575, 2.55)], 0.035, "metal_dark", 5))
    for i in range(8): b.quad([(-4.4+1.1*i, 4.395, 5.76), (-4.0+1.1*i, 4.395, 5.76), (-3.7+1.1*i, 4.395, 6.21), (-4.1+1.1*i, 4.395, 6.21)], "black", (0, -1, 0))
    # gates
    with b.side("F", y1):
        b.box(-3.75, 6.7, 0.10, 0.22, fl+4.68, fl+4.86, "metal_dark", "metal"); b.ring(-3.62, 1.62, 0, fl+4.72, 0.12, -t-0.02, 0.03, "metal_worn", bottom=False)
    geo = Geo(); pv = V((-3.55, y1+0.20, fl+0.02))
    with b.into(geo), b.at(*pv):
        b.box(0, 5.1, 0, 0.06, 0, 4.62, "green"); [b.box(5.1*i/4-0.05 if i else 0.0, 5.1*i/4+0.05 if i < 4 else 5.1, 0.06, 0.09, 0.0, 4.62, "green", skip="b", tint=0.8) for i in range(5)]; [b.box(0, 5.1, 0.06, 0.085, z, z+0.10, "green", skip="b", tint=0.8) for z in (0.02, 1.5, 3.05, 4.5)]; b.box(0.25, 0.32, 0.09, 0.16, 1.0, 1.45, "metal"); [b.box(x-0.1, x+0.1, -0.03, 0.12, 4.6, 4.85, "metal_dark") for x in (0.5, 4.6)]
    b.parts.append(("door_slide_1", geo, pv)); b.slides = [("door_slide_1", pv, 5.1)]
    with b.side("B", y0): b.ring(-5.42, -0.58, 0, fl+4.52, 0.12, -t-0.02, 0.05, "yellow", bottom=False, outer=True); b.box(-5.4, -0.6, 0.05, 0.60, fl+4.52, fl+5.02, "metal_worn", "sheet")
    for yy, q, xa, xb in ((y1, 1, -3.7, 1.7), (y0, -1, 0.6, 5.4)): b.prism([(yy-q*0.02, fl), (yy+q*1.0, -0.25), (yy+q*1.0, DEEP), (yy-q*0.02, DEEP)], xa, xb, 'yz', "concrete", "concrete")
    # office corner: rooms below, platform above
    zp = 3.0; xa, yc = -4.9, -9.6; b.iwall("F", yc, x0+t, xa, fl, zp-0.2, [door(-9.4, "off1", "flush", "in", mat="green", frame="metal_worn"), win(-6.9, 2.4, 1.2, 0.95, style="wide", casing=None, sillout=None, board=False, fire=False, frame="metal_worn")], t=0.15, fl=fl, cls="brick", ends="r"); b.iwall("R", xa, y0+t, yc-0.0, fl, zp-0.2, [door(-15.9, "off2", "flush", "out", mat="green", frame="metal_worn"), win(-12.4, 2.4, 1.2, 0.95, style="wide", casing=None, sillout=None, board=False, fire=False, frame="metal_worn")], t=0.15, fl=fl, cls="brick", ends="l")
    b.slab(x0+t, xa+0.15, y0+t, yc+0.15, zp-0.2, zp, "wood_light", "white", "concrete", sides="rf", edge="concrete", planks="x", step=0.8)
    b.flight(x0+t+0.60, yc+0.15+15*0.27, fl, zp, 180, 1.15, 16, 0.27, "metal_worn", "metal", "open", side="yellow", ids=("s0", "s1"), rails="l", rmat="yellow", rstep=2.2); b.rail([(x0+t+1.22, yc+0.10, zp), (xa+0.10, yc+0.10, zp), (xa+0.10, y0+t+0.05, zp)], 1.0, "yellow", 0.05, 1.8)
    with b.at(-8.4, y0+t, fl): f_shelf(b, 1.6, 0.4, 1.9, "metal_worn", 3)
    with b.at(-6.6, -13.6, fl, 180): f_desk(b)
    with b.at(-7.2, y0+t, zp): f_cabinet(b, 1.4, 0.45, 1.2, "metal_worn")
    with b.at(-6.2, -13.0, zp): f_crate(b, 1.0, 0.7, 0.6); b.loot(0, 0, 0.6)
    # machines
    def lathe_(x, y, a):
        with b.at(x, y, fl, a): b.box(-1.5, 1.5, -0.45, 0.45, 0, 0.75, "green", "metal", 0.0, "d"); b.box(-1.5, -0.75, -0.42, 0.42, 0.75, 1.42, "green", "metal", 0.04, "d", tint=0.9); b.box(-0.75, 1.45, -0.16, 0.16, 0.75, 0.86, "metal", "metal", skip="d"); b.cyl(0, 0, 0, 0.001, 0.01, None); b.box(1.0, 1.4, -0.22, 0.22, 0.86, 1.25, "green", "metal", 0.03, "d"); b.box(0.05, 0.45, -0.28, 0.28, 0.86, 1.08, "metal_worn", None, 0.02, "d"); b.box(-0.75, 1.0, -0.03, 0.03, 1.05, 1.11, "chrome"); b.box(-0.8, -0.72, -0.16, 0.16, 0.92, 1.24, "metal"); b.box(-1.35, -0.95, 0.42, 0.44, 1.0, 1.3, "black", skip="b"); [b.box(-1.3+0.14*i, -1.22+0.14*i, 0.44, 0.46, 1.1, 1.18, m, skip="b") for i, m in enumerate(("red", "yellow", "white"))]
    def press(x, y, a):
        with b.at(x, y, fl, a): b.box(-0.8, 0.8, -0.6, 0.6, 0, 0.7, "blue", "metal", 0.0, "d"); [b.box(*sorted((q*0.8, q*0.52)), -0.5, 0.5, 0.7, 2.5, "blue", "metal", skip="du") for q in (-1, 1)]; b.box(-0.8, 0.8, -0.6, 0.6, 2.5, 3.1, "blue", "metal", 0.05, ""); b.box(-0.4, 0.4, -0.35, 0.35, 1.7, 2.5, "metal_worn", skip="u"); b.box(-0.5, 0.5, -0.4, 0.4, 0.7, 0.82, "metal"); b.box(0.80, 0.92, -0.2, 0.2, 1.2, 1.7, "yellow", skip="l")
    lathe_(8.6, -9.6, 90); lathe_(8.6, -4.5, 90); lathe_(-8.4, 3.6, 90); press(8.7, 2.6, 90); press(8.7, 6.2, 90); lathe_(-8.4, 8.6, 90)
    with b.at(0.0, -3.0, fl): b.box(-0.45, 0.45, -5.0, 3.6, 0.78, 0.88, "rubber", "metal"); [b.box(x-0.05, x+0.05, -5.0, 3.6, 0.70, 0.93, "yellow", "metal", skip="") for x in (-0.5, 0.5)]; [b.box(x-0.05, x+0.05, y-0.05, y+0.05, 0, 0.7, "metal_worn", skip="du") for x in (-0.5, 0.5) for y in (-4.8, -2.0, 0.8, 3.4)]; [b.box(-0.28, 0.28, y-0.25, y+0.25, 0.88, 1.28, "wood_light", "wood", skip="d", tint=b.rt(0.7, 1)) for y in (-3.6, -1.5, 0.4, 2.6)]
    for x, y, a, l, h in ((8.7, 11.2, 0, "crate", 1.05), (8.8, 12.4, 5, "bags", 0.82), (7.2, 13.0, 90, "crate", 0.9), (-1.9, -13.6, 0, "crate", 1.05), (-1.9, -12.2, 4, "boxes", 0.9), (-8.6, 13.3, 0, "bags", 0.82), (-7.2, 13.4, 92, "crate", 1.05), (9.2, -14.2, 0, "crate", 0.9)):
        with b.at(x, y, fl, a): f_pallet(b, l, h)
    for x, y, m in ((10.25, 14.0, "blue"), (10.25, 14.7, "blue"), (10.2, 13.3, "rust"), (-5.4, -8.95, "red"), (7.6, -16.9, "metal_worn")): o_barrel_at(b, x, y, fl, m)
    for x, y in ((-2.7, 7), (2.7, 7), (-2.7, -2), (2.7, -2), (0, -11), (8.2, 0), (-8.2, 0)): b.lathe([(0.34, 0), (0.10, 0.28), (0, 0.30)], x, y, 6.1, "green", 8); b.lathe([(0, 0.0), (0.26, 0.06)], x, y, 6.08, "light_white", 6); b.box(x-0.012, x+0.012, y-0.012, y+0.012, 6.4, 7.4, "black", skip="du")
    b.ob(k.pipe("duct", [(10.0, -14.5, 5.3), (10.0, 13.5, 5.3)], 0.30, "metal", 8)); [b.ob(k.pipe("dd", [(10.0, y, 5.2), (9.5, y, 4.2), (8.9, y, 2.9 if y > 0 else 2.0)], 0.12, "metal", 6)) for y in (-9.6, -4.5, 2.6, 6.2)]
    # walk graph
    b.nav("of", -1.0, y1+1.8, 0, out=True); b.nav("ob", 3.0, y0-1.8, 0, out=True)
    for id, x, y in (("f1", -1.0, 14.6), ("f2", -5.6, 14.8), ("f3", 5.4, 14.6), ("m1", 2.9, 7.0), ("m2", 2.9, 1.0), ("m3", 2.9, -9.0), ("k1", -3.2, 7.0), ("k2", -3.2, 1.0), ("k3", -3.2, -5.4), ("k4", -3.4, -9.4), ("r1", 3.0, -15.6), ("l3", -8.0, -2.25), ("w1", 7.0, -2.25), ("w2", 7.0, 4.4), ("w3", 6.9, 9.7), ("w4", 6.9, -8.0), ("x1", -6.6, 6.1), ("k5", -3.6, -15.9), ("o1", -9.3, -11.2), ("o2", -8.9, -15.2), ("o3", -6.3, -15.9), ("x2", -6.4, 11.6)): b.nav(id, x, y, fl)
    b.path("of", "gate", "f1", "f2", "wick"); b.path("f1", "f3", "w3", "w2", "w1", "w4", "m3"); b.path("f1", "m1", "m2", "m3", "r1", "rear", "ob"); b.path("f1", "k1", "k2"); b.path("k3", "k4", "k5", "r1"); b.nav("kc", -3.2, -2.25, fl); b.path("k2", "kc", "k3"); b.path("kc", "l3", "left"); b.path("m2", "w1", "right"); b.path("k1", "x1"); b.path("k1", "m1"); b.path("k5", "off2", "o3", "o2", "o1", "off1"); b.path("f2", "x2"); 
    b.nav("l5", -9.3, -8.3, fl); b.path("off1", "l5"); b.nav("l7", -7.4, -7.4, fl); b.path("l5", "l7", "k3"); b.path("l3", "s0"); b.nav("p1", -8.0, -11.2, zp); b.nav("p2", -5.7, -10.6, zp); b.nav("p3", -8.6, -15.8, zp); b.path("s1", "p1", "p2"); b.path("p1", "p3")
    b.pos(-4.4, 16.2, fl, to=(-1, 18)); b.pos(2.8, 16.4, fl, to=(-1, 18)); b.pos(-1.4, 1.6, fl, to=(-1, 18)); b.pos(1.4, -8.6, fl, to=(3, -18)); b.pos(5.4, 1.2, fl, to=(-1, 18)); b.pos(-5.6, -9.99, zp, to=(-1, 18)); b.pos(-5.5, -14.5, zp, to=(3, -10)); b.pos(-1.0, -11.0, fl, to=(3, -18)); b.pos(7.2, -11.4, fl, to=(3, -18)); b.loot(-6.0, -13.0, zp) if False else None; b.loot(0.0, 0.6, fl+0.88); b.loot(6.6, 16.6, fl); b.finish(16000)

# ------------------------------------------------------------------ small structures and towers
def silo():
    """Corrugated grain silo with conical roof, caged ladder and filling pipe."""
    b = Bld("silo", 1.0, 101); r = 2.88; z0, z1 = 0.7, 11.6; n = 18
    b.cyl(0, 0, DEEP, z0, 3.0, "concrete", 14, cls="concrete", cseg=10); b.cyl(0, 0, z0, 12.4, r, None, cls="metal", cseg=10); b.cyl(0, 0, 12.4, 13.6, r, None, r2=0.4, cls="metal", cseg=10)
    m = 26; vs = []; tn = []
    for j in range(m+1):
        rr = r+(0.045 if j % 2 else -0.02); w = 0.72+0.28*(1 if j % 2 else 0)*(0.8+0.2*b.rnd.random())
        for i in range(n): a = 2*math.pi*(i+0.5)/n; vs.append((rr*math.cos(a), rr*math.sin(a), z0+(z1-z0)*j/m)); tn.append(w*(0.9+0.1*((i*7+j//6*3) % 5)/4))
    b.raw(vs, [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i) for j in range(m) for i in range(n)], "roof_metal", None, tn)
    for i in range(0, n, 2):
        with b.at(0, 0, 0, 360*(i+0.5)/n-90): b.box(-0.05, 0.05, r+0.02, r+0.10, z0-0.05, z1, "metal_worn", skip="bud")
    b.lathe([(r+0.16, z1-0.12), (r+0.18, z1-0.02), (0.55, 13.35), (0.55, 13.55), (0.68, 13.58), (0.60, 13.75), (0, 13.95)], 0, 0, 0, "roof_metal", n); b.lathe([(r, z1-0.10), (r+0.16, z1-0.12)], 0, 0, 0, "metal_dark", n)
    for i in range(n):
        a = 2*math.pi*i/n; c, s_ = math.cos(a), math.sin(a); b.beam(((r+0.16)*c, (r+0.16)*s_, z1+0.02), (0.6*c, 0.6*s_, 13.36), 0.05, 0.07, "roof_metal", up=(0, 0, 1), skip="bfd")
    with b.at(0, 0, 0, 0):       # ladder with cage at the front
        for x in (-0.22, 0.22): b.box(x-0.025, x+0.025, r+0.18, r+0.22, 0.9, z1+0.9, "yellow", "metal", skip="d")
        for i in range(24): b.box(-0.2, 0.2, r+0.185, r+0.215, 1.15+0.45*i, 1.185+0.45*i, "yellow", skip="lr")
        for i in range(8): z = 3.0+1.2*i; q = [(0.36*math.cos(R(a)), r+0.22+0.62*max(0, math.sin(R(a)))**0.8) for a in range(0, 181, 45)]; [b.beam((*p, z), (*w, z), 0.03, 0.05, "yellow", skip="bf") for p, w in zip(q, q[1:])]
        for a in (45, 90, 135): p = (0.36*math.cos(R(a)), r+0.22+0.62*max(0, math.sin(R(a)))**0.8); b.beam((*p, 3.0), (*p, 11.4), 0.03, 0.03, "yellow", up=(0, 1, 0), skip="bf")
    with b.at(0, 0, 0, -90):     # discharge hatch and filling pipe
        b.box(-0.6, 0.6, r-0.1, r+0.12, 1.0, 2.5, "rust", "metal", 0.03, "b"); b.box(-0.5, 0.5, r+0.12, r+0.15, 1.1, 2.4, "metal_worn", skip="b"); b.beam((-0.4, r+0.19, 1.75), (0.4, r+0.19, 1.75), 0.05, 0.05, "metal"); b.ob(k.pipe("fill", [(1.0, r+0.55, 0.6), (1.0, r+0.55, 11.6), (0.8, r+0.1, 12.9), (0.1, 0.3, 14.0), (0.0, 0.0, 13.8)], 0.13, "rust", 8)); [b.beam((1.0, r+0.5, z), (0.9, r-0.05, z), 0.05, 0.08, "metal_worn", skip="bf") for z in (2.5, 5.5, 8.5, 11.0)]
        b.lathe([(0.42, 0.0), (0.42, 0.5), (0.17, 0.75)], 1.0, r+0.55, 0.05, "rust", 8, cls="metal")
    b.finish(3000)

def octo(b, ap, t, z0, z1, mo, mi, ops=None, cls="brick", fl=0.0, lines=False, n=8, phase=0.0, **kw):
    """Ring of n wall segments (polygon tower). ops = {segment index: [openings]}; segment 0 faces +Y."""
    hw = ap*math.tan(math.pi/n)
    for i in range(n):
        with b.at(0, 0, 0, -360*i/n+phase): b.wall("F", ap, -hw, hw, z0, z1, (ops or {}).get(i, ()), mo, mi, t, fl, cls, ends="", lines=lines, **kw)
    return hw

def water_tower():
    """Octagonal brick water tower with a planked tank under a pointed slate roof; the pump room at the bottom is open to walk in."""
    b = Bld("water_tower", 1.2, 111); fl = 0.18; ap = 2.45; t = 0.35; za = 12.6
    b.cyl(0, 0, DEEP, fl, 2.95, "stone", 8, cls="stone", phase=0.5+0.0); b.cyl(0, 0, fl-0.02, fl, ap/math.cos(math.pi/8)-0.1, "concrete", 8)
    slit = lambda z: blind(0, 0.55, 1.2, z, sillout="concrete")
    hw = octo(b, ap, t, fl-0.02, 4.0, "brick", "plaster", {0: [door(0, "front", "plank", "out", mat="green", frame="wood_dark", ext=True, drop=fl, reach=1.9)], 2: [win(0, 0.9, 1.1, 1.0, "plain", sillout="concrete")], 6: [win(0, 0.9, 1.1, 1.0, "plain", sillout="concrete")]}, fl=fl)
    octo(b, ap, t, 4.0, za, "brick", None, {0: [slit(5.0), slit(8.8)], 3: [slit(6.6)], 5: [slit(7.6)]}, me="brick"); b.cyl(0, 0, 3.2, 3.36, 2.4, "wood_light", 8, cls="wood", cap="d")
    for i in range(8):
        with b.at(0, 0, 0, -45*i): b.bricks(-hw+0.2, hw-0.2, 0.4, za-0.6, 22, tint=(0.45, 1), size=(0.34, 0.10), holes=[(-0.75, 0.75, 0, 2.7)] if i in (0, 2, 6) else [(-0.4, 0.4, 0, 12)] if i in (3, 5) else ()); 
        with b.at(0, 0, 0, -45*i-22.5): rr = ap/math.cos(math.pi/8); b.box(-0.2, 0.2, rr-0.22, rr+0.08, fl, za-0.5, "brick", skip="bud", tint=0.85)
    for a, c, rr in ((3.9, 4.12, 2.86), (za-0.55, za-0.3, 2.9), (za-0.3, za, 3.15)): b.cyl(0, 0, a, c, rr, "concrete" if rr != 3.15 else "brick", 8, cap="ud")
    # tank
    zb = 16.9; rt = 3.62; m = 20; b.cyl(0, 0, za, za+0.22, 3.95, "wood_dark", 12, cls="wood", cap="ud"); b.cyl(0, 0, za+0.2, zb, rt-0.1, "wood_dark", 12, cls="wood", cap="")
    for i in range(m*2):
        a0, a1 = 2*math.pi*(i+0.03)/(2*m), 2*math.pi*(i+0.97)/(2*m); tt = b.rt(0.5, 1); b.raw([(rt*math.cos(a0), rt*math.sin(a0), za+0.2), (rt*math.cos(a1), rt*math.sin(a1), za+0.2), (rt*math.cos(a1), rt*math.sin(a1), zb), (rt*math.cos(a0), rt*math.sin(a0), zb)], [(0, 1, 2, 3)], "wood", None, tt)
    for z in (za+0.9, za+2.1, za+3.4): b.lathe([(rt+0.01, 0), (rt+0.05, 0.03), (rt+0.05, 0.13), (rt+0.01, 0.16)], 0, 0, z, "metal_worn", 16)
    for i in range(12): a = 2*math.pi*(i+0.5)/12; c, s_ = math.cos(a), math.sin(a); b.beam((2.7*c, 2.7*s_, za-1.15), (3.75*c, 3.75*s_, za-0.02), 0.14, 0.16, "wood_dark")
    # roof
    zr = 19.6; b.cyl(0, 0, zb, zr, 4.1, None, 8, r2=0.2, cls="wood")
    for i in range(8):
        with b.at(0, 0, 0, -45*i):
            e = 4.0; we = e*math.tan(math.pi/8); P = lambda u, s_: V((u, e*(1-s_), zb-0.1+(zr-zb+0.1)*s_)); b.slope(P, lambda s_: -we*(1-s_), lambda s_: we*(1-s_), math.hypot(e, zr-zb), (0, zr-zb+0.1, e), "shingle", "roof_slate", 0.06, "wood_dark", None, rows=6)
            b.beam(P(-we, 0)+V((0, 0, 0.10)), P(0, 1)+V((0, 0, 0.12)), 0.12, 0.08, "roof_slate", skip="d")
    b.lathe([(0.24, 0), (0.12, 0.2), (0.05, 0.3), (0.12, 0.40), (0.02, 0.5), (0, 0.9)], 0, 0, zr-0.12, "copper", 7)
    # ladder on the right-hand side, pump room
    with b.at(0, 0, 0, -135):
        for x in (-0.2, 0.2): b.box(x-0.02, x+0.02, 2.98, 3.02, 2.6, za-0.2, "metal_worn", skip="d")
        for i in range(24): b.box(-0.2, 0.2, 2.985, 3.015, 2.75+0.4*i, 2.78+0.4*i, "metal_worn", skip="lr")
    b.cyl(-0.9, -0.9, fl, 3.2, 0.16, "blue", 8, cls="metal"); b.cyl(-0.9, -0.9, fl+1.0, fl+1.12, 0.26, "blue", 8, cap="ud"); b.box(-0.45, 0.65, -1.6, -1.05, fl, fl+0.45, "green", "metal", 0.03, "d"); b.cyl(0.95, -1.25, fl, fl+0.62, 0.24, "red", 8, cls="metal"); b.ob(k.pipe("p", [(-0.9, -0.9, fl+0.35), (-0.4, -1.3, fl+0.25)], 0.09, "blue", 6)); b.lathe([(0.20, 0), (0.24, 0.02), (0.20, 0.04)], -0.55, -0.80, fl+1.4, "red", 8)
    b.nav("in", 0, 0.55, fl); b.path("front", "in"); b.nav("in2", 0.6, -0.4, fl); b.path("in", "in2"); b.pos(-1.0, 0.6, fl, to=(0, 3)); b.loot(0.0, -1.3, fl+0.45); b.finish(5000)

def chimney():
    """Tall tapered brick factory chimney: square plinth, iron hoops, red and white warning bands, rungs."""
    b = Bld("chimney", 1.4, 121); n = 14; rad = lambda z: 1.62-(z-3)*0.021; zt = 34.0
    b.box(-2.05, 2.05, -2.05, 2.05, DEEP, 0.4, "concrete", "concrete", skip="d"); b.box(-1.9, 1.9, -1.9, 1.9, 0.4, 2.9, "brick", "brick", skip="d"); b.box(-2.02, 2.02, -2.02, 2.02, 2.9, 3.1, "concrete", None); b.box(-1.95, 1.95, -1.95, 1.95, 2.6, 2.72, "brick", skip="ud", tint=0.8)
    for sd, ps in (("F", 1.9), ("B", -1.9), ("L", -1.9), ("R", 1.9)):
        with b.side(sd, ps): b.bricks(-1.85, 1.85, 0.45, 2.55, 24, tint=(0.45, 1), size=(0.34, 0.10))
    zs = [3.1]+[3.1+1.55*i for i in range(1, 14)]+[24.2, 26.2, 28.2, 30.2, 32.2]
    for i, (a, c) in enumerate(zip(zs, zs[1:]+[33.3])):
        m = "brick" if a < 24 else ("white" if int((a-24.2)/2+0.1) % 2 else "red"); vs = []; tn = []
        for z in (a, c):
            for j in range(n): q = 2*math.pi*(j+0.5*(i % 2)*0)/n; vs.append((rad(z)*math.cos(q), rad(z)*math.sin(q), z)); tn.append(0.78+0.22*((j*5+i*3) % 7)/6)
        b.raw(vs, [(j, (j+1) % n, n+(j+1) % n, n+j) for j in range(n)], m, None, tn)
    for i, (a, c, rr) in enumerate(((3.1, 15, None), (15, 34, None))): b.cyl(0, 0, a, c, rad(a), None, r2=rad(c), cls="brick", cseg=8)
    for _ in range(170):       # proud bricks on the shaft
        z = 3.3+round(b.rnd.uniform(0, 20.5)/0.11)*0.11; a = 2*math.pi*(b.rnd.randrange(n)+0.5)/n; w = 0.16; r0, r1 = rad(z)*math.cos(math.pi/n)+0.012, rad(z+0.1)*math.cos(math.pi/n)+0.012; t = V((-math.sin(a), math.cos(a), 0)); o = V((math.cos(a), math.sin(a), 0)); q = t*b.rnd.uniform(-0.12, 0.12); b.quad([o*r0+q-t*w+V((0, 0, z)), o*r0+q+t*w+V((0, 0, z)), o*r1+q+t*w+V((0, 0, z+0.1)), o*r1+q-t*w+V((0, 0, z+0.1))], "brick", o, tint=b.rt(0.4, 1))
    for z in (4.6, 7.7, 10.8, 13.9, 17.0, 20.1, 23.2): b.lathe([(rad(z)+0.005, 0), (rad(z)+0.045, 0.02), (rad(z)+0.045, 0.12), (rad(z)+0.005, 0.14)], 0, 0, z, "rust", n)
    rt = rad(33.3); b.lathe([(rt, 0), (rt+0.16, 0.12), (rt+0.16, 0.50), (rt+0.04, 0.70), (rt-0.22, 0.70), (rt-0.24, -0.9)], 0, 0, 33.3, "concrete_dark", n); b.quad([((rt-0.23)*math.cos(2*math.pi*i/n), (rt-0.23)*math.sin(2*math.pi*i/n), 32.6) for i in range(n)], "black", (0, 0, 1))
    for i in range(3): a = 2*math.pi*(i+0.25)/3; b.cyl((rt+0.05)*math.cos(a), (rt+0.05)*math.sin(a), 33.9, 34.9, 0.02, "metal", 4, cap="")
    for a in (0.6, 0.6+math.pi): x, y = (rt+0.26)*math.cos(a), (rt+0.26)*math.sin(a); b.lathe([(0.09, 0), (0.11, 0.05), (0.10, 0.18), (0, 0.24)], x, y, 33.5, "light_red", 7)
    for i in range(60): z = 3.6+0.5*i; y = rad(z)*math.cos(math.pi/n); b.box(-0.20, 0.20, y+0.12, y+0.15, z, z+0.03, "metal_worn", skip="b"); [b.box(x-0.015, x+0.015, y-0.02, y+0.12, z, z+0.03, "metal_worn", skip="bf") for x in ((-0.185, 0.185) if i % 3 == 0 else ())]
    with b.side("F", 1.9): hood(b, -0.55, 0.55, 0.4, 1.7, 0.55, 0.16, 0.05, "concrete", 6); b.quad([(-0.55, 0.012, 0.4), (0.55, 0.012, 0.4), (0.55, 0.012, 1.15)]+[(0.55*math.cos(R(a)), 0.012, 1.15+0.55*math.sin(R(a))) for a in range(30, 180, 30)]+[(-0.55, 0.012, 1.15)], "rust", (0, 1, 0)); b.box(-0.03, 0.03, 0.012, 0.04, 0.4, 1.68, "metal_dark", skip="bd")
    b.finish(4000)

def pump(b, x, y, z, mat="red"):
    """Friendly retro fuel pump."""
    with b.at(x, y, z):
        b.box(-0.34, 0.34, -0.24, 0.24, 0, 0.12, "concrete_dark", skip="d"); b.box(-0.30, 0.30, -0.20, 0.20, 0.12, 1.32, mat, "metal", 0.05, "d"); b.lathe([(0.24, 1.32), (0.27, 1.40), (0.27, 1.70), (0.18, 1.80), (0, 1.82)], 0, 0, 0, "white", 10)
        for q in (-1, 1): b.quad([(-0.22, q*0.204, 0.86), (0.22, q*0.204, 0.86), (0.22, q*0.204, 1.20), (-0.22, q*0.204, 1.20)], "white", (0, q, 0)); b.quad([(-0.16, q*0.208, 0.99), (0.16, q*0.208, 0.99), (0.16, q*0.208, 1.14), (-0.16, q*0.208, 1.14)], "black", (0, q, 0)); b.box(-0.22, 0.22, *sorted((q*0.20, q*0.225)), 0.25, 0.70, mat, skip="b" if q > 0 else "f", tint=0.75)
        b.box(0.30, 0.38, -0.05, 0.05, 0.86, 1.10, "black"); b.ob(k.pipe("hose", [(x+0.34, y, z+1.05), (x+0.46, y, z+0.9), (x+0.50, y, z+0.45), (x+0.40, y+0.05, z+0.22), (x+0.32, y+0.1, z+0.5)], 0.022, "rubber", 5)) if False else b.beam((0.36, 0, 0.86), (0.46, 0, 0.40), 0.035, 0.035, "rubber"); b.beam((0.46, 0, 0.42), (0.31, 0, 0.18), 0.035, 0.035, "rubber")

def fuel_station():
    """Roadside filling station: canopy over two pump islands, small glazed kiosk, apron."""
    b = Bld("fuel_station", 1.4, 131); b.tol = 0.045; ap = 0.10; fl = 0.24; x0, x1, y0, y1 = 1.7, 6.9, -4.8, 0.6; H = fl+2.95; g = TI/2; t = 0.28
    b.box(-7, 7, -5, 5, DEEP, ap, None, "concrete"); b.slab(-7, 7, -5, 5, ap-0.05, ap, "concrete", None, None, holes=[(x0, x1, y0, y1), (-5.15, -4.05, -2.1, 2.5), (-1.55, -0.45, -2.1, 2.5)], edge="concrete", planks="xy", step=2.5, joint="concrete_dark", lines=True)
    for sd, ps, a in (("F", 5, 7), ("B", -5, 7), ("L", -7, 5), ("R", 7, 5)):
        with b.side(sd, ps): b.quad([(-a, 0, ap), (a, 0, ap), (a+0.6, 0.6, -0.25), (-a-0.6, 0.6, -0.25)], "concrete", (0, 1, 1), "concrete")
    # kiosk
    b.box(x0-0.04, x1+0.04, y0-0.04, y1+0.04, ap-0.02, fl-0.01, "concrete_dark", "concrete", skip="d"); b.slab(x0+t, x1-t, y0+t, y1-t, fl-0.05, fl, "white", None, "concrete", planks="xy", step=0.65, joint="concrete_dark"); b.slab(x0+t, x1-t, y0+t, y1-t, H, H+0.25, "concrete_dark", "white", "concrete")
    kw = dict(mo="white", mi="plaster", t=t, fl=fl, cls="brick"); sw = dict(style="shop", frame="metal_worn", sillout="metal_worn", sillin="metal_worn")
    J = [("F", y1, b.wall("F", y1, x0, x1, fl-0.02, H+0.25, [door(2.95, "front", "glazed", "out", mat="red", frame="metal_worn", ext=False), win(5.2, 2.2, 1.7, 0.75, **sw)], **kw)), ("L", x0, b.wall("L", x0, y0+t, y1-t, fl-0.02, H+0.25, [win(-1.4, 2.4, 1.55, 0.9, **sw)], **kw)), ("B", y0, b.wall("B", y0, x0, x1, fl-0.02, H+0.25, [win(3.0, 1.0, 0.7, 1.6, "bath", fire=False)], **kw)), ("R", x1, b.wall("R", x1, y0+t, y1-t, fl-0.02, H+0.25, [door(-3.4, "side", "metal", "out", mat="red", frame="metal_worn", ext=True, drop=fl, reach=1.7)], **kw))]
    for sd, ps, j in J:
        with b.side(sd, ps):
            e = 0.03 if sd in "FB" else 0
            for a, c in minus(j["u0"]-e, j["u1"]+e, [h[:2] for h in j["holes"] if h[2] < fl+0.1]): b.box(a, c, 0, 0.03, fl+0.02, fl+0.42, "red", skip="b"); b.box(a, c, 0, 0.03, fl+0.46, fl+0.54, "yellow", skip="b")
            b.box(j["u0"]-e*5, j["u1"]+e*5, 0, 0.15, H+0.02, H+0.62, "red", "sheet", skip="b"); b.box(j["u0"]-e*5, j["u1"]+e*5, 0.15, 0.17, H+0.24, H+0.38, "yellow", skip="b"); b.quad([(j["u0"], -0.1, H+0.62), (j["u1"], -0.1, H+0.62), (j["u1"], 0, H+0.62), (j["u0"], 0, H+0.62)], "red", (0, 0, 1)); b.quad([(j["u0"]-e*8, -0.1, H+0.25), (j["u1"]+e*8, -0.1, H+0.25), (j["u1"]+e*8, -0.1, H+0.62), (j["u0"]-e*8, -0.1, H+0.62)], "concrete_dark", (0, -1, 0))
    o_vent(b, 5.2, -3.0, H+0.25, 0.9, 0.9, 0.45, "metal_worn")
    # canopy
    a0, a1, c0, c1, zc = -6.8, 1.2, -3.6, 3.9, 4.35; b.box(a0, a1, c0, c1, zc, zc+0.50, "white", "sheet", skip="u"); b.quad([(a0, c0, zc+0.44), (a1, c0, zc+0.44), (a1, c1, zc+0.44), (a0, c1, zc+0.44)], "concrete_dark", (0, 0, 1)); b.box(a0-0.03, a1+0.03, c0-0.03, c1+0.03, zc+0.14, zc+0.30, "red", skip="ud"); b.box(a0-0.03, a1+0.03, c0-0.03, c1+0.03, zc+0.34, zc+0.39, "yellow", skip="ud")
    for x in (-4.6, -1.0):
        b.box(x-0.55, x+0.55, -2.1, 2.5, ap, ap+0.16, "concrete", "concrete", 0.03, "d"); b.box(x-0.57, x+0.57, -2.12, -1.8, ap, ap+0.165, "yellow", skip="d"); b.box(x-0.57, x+0.57, 2.2, 2.52, ap, ap+0.165, "yellow", skip="d")
        b.box(x-0.14, x+0.14, 0.06, 0.34, ap+0.16, zc, "white", "metal", skip="du"); b.box(x-0.155, x+0.155, 0.045, 0.355, ap+0.16, ap+1.2, "red", skip="d"); pump(b, x, -1.05, ap+0.16, "red" if x < -2 else "yellow"); pump(b, x, 1.45, ap+0.16, "yellow" if x < -2 else "red")
        for y in (-1.6, 1.9): b.box(x-0.5, x+0.5, y-0.12, y+0.12, zc-0.05, zc+0.0, "light_white", skip="u")
    # totem with coloured price squares, air bottle, bin, tyres
    b.box(-6.55, -6.35, 4.35, 4.55, ap, 5.2, "metal_worn", "metal", skip="d"); b.box(-7.1, -5.8, 4.33, 4.57, 5.2, 7.3, "red", "sheet", 0.03)
    for i, m in enumerate(("white", "yellow", "white")): [b.quad([(-6.95, 4.45+q*0.125, 5.38+0.42*i), (-5.95, 4.45+q*0.125, 5.38+0.42*i), (-5.95, 4.45+q*0.125, 5.70+0.42*i), (-6.95, 4.45+q*0.125, 5.70+0.42*i)], m, (0, q, 0)) for q in (-1, 1)]
    for q in (-1, 1): b.quad([(-6.45+0.26*math.cos(a), 4.45+q*0.128, 6.92+0.26*math.sin(a)-(0.0)) for a in [2*math.pi*i/12 for i in range(12)]], "yellow", (0, q, 0)); b.quad([(-6.45+0.13*c, 4.45+q*0.131, 6.92+h) for c, h in ((0, 0.20), (-0.75, -0.02), (-0.55, -0.15), (0, -0.19), (0.55, -0.15), (0.75, -0.02))], "red", (0, q, 0))
    for i in range(3): b.lathe([(0.17, 0), (0.32, 0.02), (0.34, 0.10), (0.32, 0.19), (0.17, 0.21), (0.17, 0.0)], 6.3, 2.0, ap+0.21*i, "rubber", 10)
    b.cyl(6.3, 2.0, ap, ap+0.63, 0.33, None, cls="wood"); o_barrel_at(b, 6.45, -4.55 if False else 2.9, ap, "blue"); b.box(6.45, 6.85, 0.8, 1.15, ap, ap+0.8, "green", "metal", 0.03, "d"); b.box(6.41, 6.89, 0.76, 1.19, ap+0.8, ap+0.86, "metal_dark")
    # kiosk furniture
    with b.at(3.9, -2.2, fl): b.box(-1.1, 1.1, -0.28, 0.28, 0, 0.95, "red", "wood", skip="d"); b.box(-1.15, 1.15, -0.34, 0.34, 0.95, 1.0, "white", "wood"); b.box(0.3, 0.75, -0.2, 0.2, 1.0, 1.24, "metal_dark", None, 0.03, "d"); b.loot(-0.5, 0, 1.0)
    with b.at(4.4, y0+t, fl): f_shelf(b, 1.9, 0.36, 2.0, "metal_worn", 4)
    with b.at(6.33, -0.75, fl, 90): f_shopshelf(b, 1.1, 0.45, 1.3, rows=3)
    with b.at(x1-t, -1.9, fl, 90): f_fridge(b)
    b.nav("in", 2.95, -0.6, fl); b.nav("in2", 5.45, -0.9, fl); b.nav("in3", 5.52, -2.5, fl); b.nav("in4", 5.52, -3.45, fl); b.nav("in5", 2.4, -1.4, fl); b.nav("in6", 2.35, -3.4, fl); b.path("front", "in", "in2", "in3", "in4", "side"); b.path("in", "in5", "in6", "in7"); 
    b.nav("in7", 4.0, -3.45, fl); b.path("in7", "in4"); [b.nav(n, x, y, ap) for n, x, y in (("a0", 2.95, 2.1), ("a1", 1.0, 2.6), ("a2", -2.8, 3.3), ("a3", -2.8, -3.0), ("a4", -6.0, -3.0), ("a5", -6.0, 3.3))]; [b.nav(n, x, y, 0, out=True) for n, x, y in (("n1", -2.8, 6.3), ("n2", 2.95, 6.3), ("n3", -8.3, 3.3), ("n4", -2.8, -6.3))]
    b.path("front", "a0", "a1", "a2", "a3", "a4", "a5", "a2", "n1"); b.path("a0", "n2"); b.path("a5", "n3"); b.path("a3", "n4")
    b.pos(2.36, -3.2, fl, to=(3, 0.6)); b.pos(-2.8, 0.2, ap, 0); b.pos(-6.0, -1.0, ap, 0); b.pos(5.9, -4.1, fl, to=(7, -3.4)) if False else None; b.loot(-6.4, -4.4, ap); b.loot(6.4, 2.45, ap) if False else None; b.finish(6000)

def bus_stop():
    """Soviet-style concrete bus shelter with a mosaic, bench and bin."""
    b = Bld("bus_stop", 0.8, 141); X = 1.5; y0, y1 = -0.8, 0.75; fl = 0.12
    b.box(-X-0.25, X+0.25, y0-0.1, y1+0.55, DEEP, fl, "concrete", "concrete", 0.02, "d"); rz = lambda x, y: 2.35+0.16*math.sin(math.pi*min(max((x+X+0.30)/(2*X+0.6), 0), 1))+0.22*(y-y0+0.15)/(y1+0.42-y0+0.15)+0.02; b.prism([(-X, fl), (X, fl)]+[(X-2*X*i/6, rz(X-2*X*i/6, y0+0.08)) for i in range(7)], y0, y0+0.16, 'xz', "concrete", "concrete")
    for sx in (-1, 1): b.prism([(y0+0.16, fl), (y1-0.30, fl), (y1, rz(X, y1)), (y0+0.16, rz(X, y0+0.16))], *sorted((sx*X, sx*(X-0.16))), 'yz', "concrete", "concrete"); 
    n = 6; pr = [(-X-0.30+(2*X+0.6)*i/n, 2.35+0.16*math.sin(math.pi*i/n)) for i in range(n+1)]
    for (a, za), (c, zc) in zip(pr, pr[1:]): b.hexa([(a, y0-0.15, za), (c, y0-0.15, zc), (c, y1+0.42, zc+0.22), (a, y1+0.42, za+0.22), (a, y0-0.15, za+0.12), (c, y0-0.15, zc+0.12), (c, y1+0.42, zc+0.34), (a, y1+0.42, za+0.34)], "white", "concrete", skip=("" if a < -X else "l")+("" if c > X else "r"), tint=0.95)
    b.quad([(-X+0.16, y0+0.17, fl), (X-0.16, y0+0.17, fl), (X-0.16, y0+0.17, 2.35), (-X+0.16, y0+0.17, 2.35)], "plaster_c", (0, 1, 0))
    def mosaic(w, h, z0, q=1):       # cheerful sunflower field (wall frame, y outwards)
        nx = max(3, round(w/0.34))
        for i in range(nx):
            for j in range(2): a = -w/2+w*i/nx; z = z0+0.17*j; b.quad([(a+0.01, 0.006, z), (a+w/nx-0.01, 0.006, z), (a+w/nx-0.01, 0.006, z+0.15), (a+0.01, 0.006, z+0.15)], ("green", "leaf", "leaf_dark")[(i+j) % 3] if False else ("green", "blue", "green")[(i*2+j) % 3], (0, 1, 0), tint=b.rt(0.6, 1))
        for i in range(max(2, round(w/0.75))):
            c = -w/2+w*(i+0.5)/max(2, round(w/0.75)); zz = z0+0.95+0.22*(i % 2); b.quad([(c-0.02, 0.008, z0+0.34), (c+0.02, 0.008, z0+0.34), (c+0.02, 0.008, zz), (c-0.02, 0.008, zz)], "green", (0, 1, 0))
            for p in range(9): a = 2*math.pi*p/9; d = 0.13; b.quad([(c+d*math.cos(a-0.3), 0.010, zz+d*math.sin(a-0.3)), (c+0.27*math.cos(a), 0.010, zz+0.27*math.sin(a)), (c+d*math.cos(a+0.3), 0.010, zz+d*math.sin(a+0.3))], "yellow", (0, 1, 0), tint=b.rt(0.8, 1))
            b.quad([(c+0.145*math.cos(2*math.pi*p/9), 0.013, zz+0.145*math.sin(2*math.pi*p/9)) for p in range(9)], "wood", (0, 1, 0))
        b.quad([(w*0.36+0.17*math.cos(2*math.pi*p/10), 0.006, z0+1.72+0.17*math.sin(2*math.pi*p/10)) for p in range(10)], "orange", (0, 1, 0))
    with b.side("B", y0): b.quad([(-X+0.05, 0.003, fl+0.05), (X-0.05, 0.003, fl+0.05), (X-0.05, 0.003, 2.3), (-X+0.05, 0.003, 2.3)], "plaster_c", (0, 1, 0)); mosaic(2.8, 2.0, fl+0.10)
    for sd in "LR":
        with b.side(sd, X if sd == "R" else -X): mosaic(0.9, 2.0, fl+0.1)
    with b.at(0, y0+0.17, fl): [b.box(x-0.06, x+0.06, 0.05, 0.42, 0, 0.42, "concrete_dark", "concrete", skip="du") for x in (-0.95, 0.95)]; [b.box(-1.2, 1.2, y, y+0.12, 0.42, 0.47, "wood", "wood", tint=b.rt(0.75, 1)) for y in (0.05, 0.19, 0.33)]
    with b.at(X+0.02, y1+0.32, fl): b.lathe([(0.13, 0), (0.17, 0.5), (0.19, 0.55), (0.15, 0.55), (0.12, 0.1)], 0, 0, 0, "blue", 8, cls="metal")
    b.nav("in", 0, 0.25, fl); b.nav("out", 0, 2.3, 0, out=True); b.path("in", "out"); b.pos(0.6, 0.2, fl, 0); b.pos(-0.7, 0.2, fl, 0); b.finish(2000)

def well():
    """Stone draw well under a little shingled roof."""
    b = Bld("well", 0.6, 151); r = 0.82; n = 12
    b.lathe([(r+0.02, -0.5), (r+0.02, 0.86), (r-0.24, 0.86), (r-0.24, -0.6)], 0, 0, 0, "stone", n, tint=0.6); b.quad([((r-0.24)*math.cos(2*math.pi*i/n), (r-0.24)*math.sin(2*math.pi*i/n), 0.25) for i in range(n)], "lens", (0, 0, 1)); b.cyl(0, 0, DEEP, 0.92, r+0.04, None, cls="stone", cseg=8)
    for j in range(4):
        for i in range(9):
            a0, a1 = 2*math.pi*(i+0.5*(j % 2)+0.03)/9, 2*math.pi*(i+0.5*(j % 2)+0.97)/9; z0, z1 = -0.10+0.24*j+0.01, -0.10+0.24*(j+1)-0.01; o = r+0.07+b.rnd.uniform(-0.015, 0.02); am = (a0+a1)/2
            vs = [(q*math.cos(a), q*math.sin(a), z) for z, zz in ((z0, 0), (z1, 1)) for q, a in ((r, a0), (o, a0+0.06), (o, a1-0.06), (r, a1))]; b.raw(vs, [(1, 5, 4, 0), (2, 6, 5, 1), (3, 7, 6, 2), (5, 6, 7, 4)], "stone", None, b.rt(0.65, 1))
    for i in range(9): a0, a1 = 2*math.pi*(i+0.02)/9, 2*math.pi*(i+0.98)/9; z = 0.86; h = 0.09+b.rnd.uniform(0, 0.02); vs = [(q*math.cos(a), q*math.sin(a), z+w) for w in (0, h) for q, a in ((r-0.29, a0), (r+0.12, a0), (r+0.12, a1), (r-0.29, a1))]; b.raw(vs, orient(vs, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], (0.8*math.cos((a0+a1)/2), 0.8*math.sin((a0+a1)/2), z+h/2)), "stone", None, b.rt(0.8, 1))
    for x in (-0.98, 0.98): b.box(x-0.07, x+0.07, -0.08, 0.08, -0.6, 2.02, "wood", "wood", 0.012, "d"); b.beam((x, 0, 1.45), (x*0.98, 0.52, 1.98), 0.07, 0.07, "wood"); b.beam((x, 0, 1.45), (x*0.98, -0.52, 1.98), 0.07, 0.07, "wood")
    b.gable(-1.12, 1.12, -0.55, 0.55, 2.0, 40, "x", 0.16, 0.12, "shingle", "wood", 0.05, "wood_light", tails=False, rr=0.08); [b.quad([(x, -0.55, 2.0), (x, 0.55, 2.0), (x, 0, 2.46)], "wood_light", (x, 0, 0)) for x in (-1.10, 1.10)]
    b.ob(k.cyl("drum", 0.13, 1.7, (0, 0, 1.30), 'x', "wood_light", None, 9)); [b.ob(k.cyl("rope", 0.15, 0.07, (x, 0, 1.30), 'x', "canvas", None, 9)) for x in (-0.05, 0.03, 0.11)]; b.beam((1.02, 0, 1.30), (1.22, 0, 1.30), 0.04, 0.04, "metal_dark"); b.beam((1.2, 0, 1.30), (1.2, 0.05, 0.98), 0.04, 0.04, "metal_dark"); b.beam((1.18, 0.05, 0.98), (1.42, 0.05, 0.98), 0.045, 0.045, "wood"); b.box(0.02, 0.04, 0.13, 0.15, 1.02, 1.30, "canvas", skip="ud")
    b.lathe([(0.12, 0), (0.17, 0.26), (0.14, 0.26), (0.10, 0.04), (0, 0.04)], 0.03, 0.62, 0.95, "wood_light", 9); b.lathe([(0.15, 0.08), (0.158, 0.12)], 0.03, 0.62, 0.95, "metal_dark", 9); b.lathe([(0.168, 0.20), (0.176, 0.24)], 0.03, 0.62, 0.95, "metal_dark", 9)
    b.finish(1800)

def power_pole():
    """Wooden distribution pole on a concrete stub; wires run along Y through wire_1..3."""
    b = Bld("power_pole", 0.6, 161); b.lathe([(0.15, -1.2), (0.14, 0.0), (0.105, 8.35), (0.06, 8.42), (0, 8.42)], 0, 0, 0, "wood", 8, tint=0.9); b.cyl(0, 0, -1.2, 8.4, 0.14, None, r2=0.11, cls="wood", cseg=6)
    b.box(-0.13, 0.13, -0.36, -0.13, -1.0, 1.35, "concrete", "concrete", 0.03, "d"); [b.box(-0.17, 0.17, -0.38, 0.16, z, z+0.06, "rust") for z in (0.35, 1.0)]
    b.box(-1.0, 1.0, -0.20, -0.08, 7.55, 7.69, "wood", None, 0.01); [b.beam((q*0.62, -0.16, 7.55), (0, -0.15, 6.95), 0.03, 0.05, "metal_worn") for q in (-1, 1)]
    def ins(x, y, z): b.box(x-0.012, x+0.012, y-0.012, y+0.012, z-0.12, z+0.02, "metal_dark", skip="ud"); b.lathe([(0.035, 0), (0.06, 0.02), (0.035, 0.06), (0.055, 0.08), (0.03, 0.13), (0.04, 0.16), (0, 0.18)], x, y, z, "white", 7)
    for i, (x, y, z) in enumerate(((-0.88, -0.14, 7.77), (0.0, 0.0, 8.50), (0.88, -0.14, 7.77))): ins(x, y, z); b.mark(f"wire_{i+1}", x, y, z+0.14)
    b.box(-0.012, 0.012, -0.012, 0.012, 8.35, 8.5, "metal_dark"); b.box(-0.10, 0.10, 0.13, 0.15, 2.0, 2.2, "yellow", skip="b"); b.quad([(0.02, 0.153, 2.17), (-0.05, 0.153, 2.09), (0.0, 0.153, 2.09), (-0.02, 0.153, 2.03), (0.05, 0.153, 2.11), (0.0, 0.153, 2.11)], "black", (0, 1, 0)); b.finish(500)

def pylon():
    """Lattice transmission tower; wires run along Y through wire_1..6."""
    b = Bld("pylon", 1.5, 171); hw = lambda z: 2.6+(0.62-2.6)*min(z, 18.0)/18.0 if z < 18 else 0.62-(z-18)*0.022; Z = [0.0, 4.2, 7.8, 10.8, 13.4, 15.8, 18.0, 20.4, 22.8, 25.2]; m = "metal_worn"
    leg = lambda z, sx, sy: V((sx*hw(z), sy*hw(z), z)); C = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; sk = "bf"
    for sx, sy in C:
        b.cyl(sx*2.62, sy*2.62, DEEP, 0.35, 0.42, "concrete", 8, r2=0.34, cls="concrete")
        for a, c in zip(Z, Z[1:]): b.beam(leg(a, sx, sy), leg(c, sx, sy), 0.17 if a < 15 else 0.12, 0.17 if a < 15 else 0.12, m, up=(sx, sy, 0), skip=sk)
        b.beam(leg(0, sx, sy), leg(18, sx, sy), 0.2, 0.2, None, up=(sx, sy, 0), cls="metal")
    b.beam((0, 0, 18), (0, 0, 27.5), 0.9, 0.9, None, up=(0, 1, 0), cls="metal")
    for i in range(4):
        p, q = C[i], C[(i+1) % 4]; nrm = V((p[0]+q[0], p[1]+q[1], 0))
        for j, (a, c) in enumerate(zip(Z, Z[1:])):
            w = 0.08 if a < 15 else 0.06; b.beam(leg(a, *p), leg(c, *q), w, w*0.7, m, up=nrm, skip=sk); b.beam(leg(a, *q), leg(c, *p), w, w*0.7, m, up=nrm, skip=sk); b.beam(leg(c, *p), leg(c, *q), w, w, m, up=nrm, skip=sk)
    for sx, sy in C: b.beam(leg(25.2, sx, sy), (0, 0, 28.0), 0.10, 0.10, m, up=(sx, sy, 0), skip=sk)
    k_ = 0
    for z, L in ((18.0, 4.2), (20.4+0.0, 5.4), (22.8, 3.8)) if False else ((18.0, 4.4), (21.6, 5.6), (25.2, 3.6)):
        for sx in (-1, 1):
            h = hw(z); tip = V((sx*L, 0, z+0.05)); 
            for sy in (-1, 1): b.beam((sx*h, sy*h, z), tip, 0.09, 0.09, m, skip=sk); b.beam((sx*h, sy*h, z+1.25), tip+V((0, 0, 0.1)), 0.08, 0.08, m, skip=sk)
            for f in (0.33, 0.66):
                lo = [V((sx*h, sy*h, z)).lerp(tip, f) for sy in (-1, 1)]; hi = [V((sx*h, sy*h, z+1.25)).lerp(tip, f) for sy in (-1, 1)]; b.beam(lo[0], lo[1], 0.05, 0.05, m, skip=sk); b.beam(lo[0], hi[0], 0.05, 0.05, m, up=(0, 1, 0), skip=sk); b.beam(lo[1], hi[1], 0.05, 0.05, m, up=(0, 1, 0), skip=sk)
            k_ += 1; b.box(tip.x-0.02, tip.x+0.02, -0.02, 0.02, tip.z-0.35, tip.z, "metal_dark", skip="ud")
            for i in range(5): b.lathe([(0.03, 0.10), (0.13, 0.05), (0.03, 0.0)], tip.x, 0, tip.z-0.50-0.15*i, "white" if False else "roof_tile", 6)
            b.box(tip.x-0.03, tip.x+0.03, -0.16, 0.16, tip.z-1.22, tip.z-1.14, "metal_dark"); b.mark(f"wire_{k_}", tip.x, 0, tip.z-1.2)
    with b.at(0, hw(2.2)+0.05, 0): b.box(-0.3, 0.3, 0, 0.02, 2.0, 2.45, "yellow"); b.quad([(0.05, 0.024, 2.42), (-0.12, 0.024, 2.21), (0.0, 0.024, 2.21), (-0.05, 0.024, 2.04), (0.12, 0.024, 2.25), (0.0, 0.024, 2.25)], "black", (0, 1, 0)); b.beam((-hw(2.2), -0.02, 2.2), (hw(2.2), -0.02, 2.2), 0.06, 0.06, m, skip=sk)
    b.finish(4000)

def pier():
    """Wooden jetty, 4 x 40 m along Y. Origin = water level; the deck lies at z 2.35 so that its +Y end meets a 2.3 m quay. A stair in the deck leads down into the water; piles reach 6 m deep."""
    b = Bld("pier", 0.9, 181); zt = 2.35; X = 1.9; y0, y1 = -20.0, 20.0; c0, c1, cx = -3.15, 1.15, 0.70
    for a, c, r in ((y0, c0, X), (c0, c1, cx), (c1, y1, X)): b.box(-X, r, a, c, zt-0.10, zt, None, "wood")
    n = round((y1-y0)/0.33)
    for i in range(n):
        a = y0+(y1-y0)*i/n+0.01; c = y0+(y1-y0)*(i+1)/n-0.01; t = b.rt(0.55, 1); l, r = -X-b.rnd.uniform(0, 0.10), X+b.rnd.uniform(0, 0.10); z = zt+b.rnd.uniform(-0.012, 0.0)
        if c > c0 and a < c1: r = cx
        b.raw([(l, a, z-0.09), (r, a, z-0.09), (r, c, z-0.09), (l, c, z-0.09), (l, a, z), (r, a, z), (r, c, z), (l, c, z)], [(4, 5, 6, 7), (3, 2, 1, 0), (0, 4, 7, 3), (1, 2, 6, 5)], "wood_light" if b.rnd.random() < 0.7 else "wood", None, t)
    for y, q, r0 in ((y0+0.01, -1, -X), (y1-0.01, 1, -X), (c0-0.005, 1, cx), (c1+0.005, -1, cx)): b.quad([(r0, y, zt-0.09), (X, y, zt-0.09), (X, y, zt), (r0, y, zt)], "wood", (0, q, 0))
    for x, a, c in ((-1.55, y0+0.05, y1), (0, y0+0.05, y1), (1.55, y0+0.05, c0-0.1), (1.55, c1+0.1, y1), (cx-0.12, c0-0.4, c1+0.4)): b.box(x-0.10, x+0.10, a, c, zt-0.36, zt-0.09, "wood_dark", "wood", skip="u")
    for i, y in enumerate((-19.65, -15.6, -11.6, -7.6, -3.6, 1.7, 5.7, 9.7, 13.7, 17.7)):
        for sx in (-1, 1):
            h = zt+(0.55 if i % 2 == 0 else 0.25); b.lathe([(0.17, 0), (0.15, h+5.9), (0.11, h+6.0), (0, h+6.0)], sx*2.02, y, -6.0, "wood_dark", 7, tint=b.rt(0.7, 1)); b.cyl(sx*2.02, y, -6, h, 0.16, None, cls="wood", cseg=6)
            if i % 2 == 0: b.lathe([(0.17, 0), (0.185, 0.04), (0.17, 0.08)], sx*2.02, y, h-0.36, "canvas", 7); b.lathe([(0.165, 0), (0.18, 0.04), (0.165, 0.08)], sx*2.02, y, h-0.27, "canvas", 7)
        b.box(-2.2, 2.2, y-0.10, y+0.10, zt-0.62, zt-0.36, "wood_dark", None, skip=""); b.beam((-1.95, y+0.12, zt-0.5), (1.95, y+0.12, -1.2), 0.08, 0.16, "wood_dark"); b.beam((1.95, y-0.12, zt-0.5), (-1.95, y-0.12, -1.2), 0.08, 0.16, "wood_dark")
    b.flight(1.30, c1-15*0.28, -0.65, zt, 0, 1.15, 16, 0.28, "wood_light", "wood", "open", side="wood", rails="", rmat="wood"); b.rail([(cx-0.06, c1, zt), (cx-0.06, c0, zt)], 0.95, "wood", 0.08, 2.1); b.rail([(cx-0.06, c0-0.06, zt), (1.84, c0-0.06, zt)], 0.95, "wood", 0.08, 1.2)
    ring = [(q, d) for q, d in ((0.17, 0.0), (0.17, 0.20), (0.32, 0.20), (0.34, 0.0))]
    for sx, y in ((-1, -13.6), (1, -9.6), (-1, -5.6), (1, 3.7), (-1, 7.7)):       # tyres as fenders
        with b.at(sx*2.06, y, zt-0.62, 90 if sx < 0 else -90): b.raw([(q*math.cos(2*math.pi*i/9), d, q*math.sin(2*math.pi*i/9)) for q, d in ring for i in range(9)], [(j*9+i, j*9+(i+1) % 9, (j+1)*9+(i+1) % 9, (j+1)*9+i) for j in range(3) for i in range(9)], "rubber"); b.box(-0.02, 0.02, 0.08, 0.11, 0.30, 0.56, "canvas", skip="ud")
    for sx in (-1, 1): b.rail([(sx*1.82, 5.0, zt), (sx*1.82, 17.4, zt)], 0.95, "wood", 0.09, 2.4)
    for x, y in ((-1.55, -9.4), (1.55, -13.2), (1.55, 3.0)): b.lathe([(0.16, 0), (0.13, 0.05), (0.10, 0.20), (0.17, 0.27), (0.15, 0.34), (0, 0.36)], x, y, zt, "metal_dark", 9, cls="metal")
    with b.at(-1.1, -18.4, zt, 12): f_crate(b, 0.9, 0.7, 0.6)
    with b.at(-1.15, -17.4, zt, -6): f_crate(b, 0.7, 0.6, 0.5); b.loot(0, 0, 0.5)
    with b.at(-1.3, -0.6, zt, 90): f_crate(b, 1.0, 0.7, 0.75)
    o_barrel_at(b, 1.35, -18.9, zt, "blue"); o_barrel_at(b, -1.45, 0.7, zt, "rust"); b.lathe([(0.24, 0), (0.30, 0.04), (0.28, 0.12), (0.20, 0.12), (0.18, 0.02)], 0.5, -18.9, zt, "canvas", 9)
    q = b.nav("land", 0, 19.5, zt, out=True)
    for i, y in enumerate((14.0, 8.0, 2.0, -5.0, -12.0, -18.4)): b.nav(f"d{i}", 0.0 if i != 2 else -0.3, y, zt); b.path(q, f"d{i}"); q = f"d{i}"
    b.pos(-0.1, -19.4, zt, 180); b.pos(-1.0, -16.2, zt, 180); b.pos(1.0, -5.2, zt, 0); b.pos(-0.6, 12.0, zt, 0); b.finish(5000)
# ------------------------------------------------------------------ ruins and rubble
def broken(b, side, pos, prof, t, ops=(), mo="plaster", mi="plaster", core="brick", cls="brick", z0=-0.3, step=0.42, rise=0.17, jit=0.16, rag=0.45, bricks=1.0, brick=(0.25, 0.12, 0.085)):
    """Broken wall: thin vertical strips whose tops follow prof = [(world coordinate, height), ...] in irregular steps. ops = [(a0, a1, z0, z1)].
    The skin has come off along the broken edge (core material). Returns [(u0, u1, top)] in the wall frame."""
    _, sg = SIDE[side]; pr = sorted((sg*a, z) for a, z in prof); u0, u1 = pr[0][0], pr[-1][0]; hs = [(min(sg*a, sg*c), max(sg*a, sg*c), p, q) for a, c, p, q in ops]; out = []
    def top(u):
        for (a, za), (c, zc) in zip(pr, pr[1:]):
            if a-1e-6 <= u <= c+1e-6: return za+(zc-za)*(u-a)/max(c-a, 1e-6)
        return z0
    us = divide([u0, u1]+[x for h in hs for x in h[:2] if u0 < x < u1], step); us = [us[0]]+[u+(b.rnd.uniform(-.09, .09)*step/0.42 if not any(abs(u-x) < 1e-3 for h in hs for x in h[:2]) else 0) for u in us[1:-1]]+[us[-1]]
    strips = []
    for a, c in zip(us, us[1:]):
        m = (a+c)/2; h = max(z0+0.1, round((top(m)+b.rnd.uniform(-jit, jit))/rise)*rise); strips.append((a, c, h, minus(z0, h, [q[2:4] for q in hs if q[0] < m < q[1]])))
    with b.side(side, pos):
        for i, (a, c, h, iv) in enumerate(strips):
            out.append((a, c, h))
            for lo, hi in iv:
                b.box(a, c, -t, 0, lo, hi, None, cls); cut = max(lo, h-b.rnd.uniform(0.35, 1.3)*rag) if hi == h else hi
                for y, m, q in ((0, mo, 1), (-t, mi, -1)):
                    if not m: continue
                    if cut > lo: b.quad([(a, y, lo), (c, y, lo), (c, y, cut), (a, y, cut)], m, (0, q, 0))
                    if hi > cut: b.quad([(a, y-q*0.006, cut), (c, y-q*0.006, cut), (c, y-q*0.006, hi), (a, y-q*0.006, hi)], core, (0, q, 0), tint=b.rt(0.7, 1))
                b.quad([(a, -t, hi), (c, -t, hi), (c, 0, hi), (a, 0, hi)], core, (0, 0, 1), tint=b.rt(0.6, 1))
                if lo > z0+1e-3: b.quad([(a, -t, lo), (c, -t, lo), (c, 0, lo), (a, 0, lo)], core, (0, 0, -1), tint=0.7)
                for u, j, q in ((a, i-1, -1), (c, i+1, 1)):
                    nb = strips[j][3] if 0 <= j < len(strips) else []
                    for p, r_ in minus(lo, hi, nb): b.quad([(u, -t, p), (u, 0, p), (u, 0, r_), (u, -t, r_)], core, (q, 0, 0), tint=b.rt(0.6, 1))
            if iv and iv[-1][1] == h:
                for _ in range(int(bricks+b.rnd.random())):
                    w = brick[0]*b.rnd.uniform(0.8, 1.1); x = b.rnd.uniform(a, c); y = b.rnd.uniform(-t+brick[1]*0.6, -brick[1]*0.6)
                    with b.at(x, y, h, b.rnd.choice((0, 0, 90, b.rnd.uniform(0, 180)))): b.box(-w/2, w/2, -brick[1]/2, brick[1]/2, 0, brick[2], core, skip="d", tint=b.rt(0.55, 1))
    return out

def heap(b, x, y, rx, ry, h, z=0.0, mats=("concrete_dark", "brick", "dirt"), cls="stone", nr=4, na=12, rough=0.18, sink=0.9, tint=(0.62, 1.0), pw=0.8):
    """Irregular mound of dust and debris. mats = (main, patches, rarer patches)."""
    vs = [(x+b.rnd.uniform(-.1, .1)*rx, y+b.rnd.uniform(-.1, .1)*ry, z+h)]; ph = b.rnd.uniform(0, 6); ph2 = b.rnd.uniform(0, 6)
    for i in range(1, nr+1):
        f = i/nr
        for j in range(na): a = 2*math.pi*(j+0.5*(i % 2))/na; q = f*(1+0.13*math.sin(2*a+ph)+0.10*math.sin(3*a+2*ph))*(1+b.rnd.uniform(-1, 1)*rough*0.5); vs.append((x+rx*q*math.cos(a), y+ry*q*math.sin(a), z+(h*max(0, 1-f**1.4)**pw*(1+b.rnd.uniform(-1, 1)*rough) if i < nr else -sink)))
    fs = [(0, 1+j, 1+(j+1) % na) for j in range(na)]
    for i in range(nr-1):
        o = 1+i*na
        for j in range(na): l = (j+1) % na; fs += [(o+j, o+na+j, o+l), (o+na+j, o+na+l, o+l)] if i % 2 == 0 else [(o+j, o+na+j, o+na+l), (o+j, o+na+l, o+l)]
    wv = [V(v) for v in vs]; F = []
    for f in fs: n = (wv[f[1]]-wv[f[0]]).cross(wv[f[2]]-wv[f[0]]); F.append(f if n.z >= 0 else f[::-1])
    for f in F:
        c = (wv[f[0]]+wv[f[1]]+wv[f[2]])/3; v = math.sin(c.x*1.15+ph)*math.cos(c.y*1.3+ph2)+b.rnd.uniform(-0.25, 0.25); m = mats[1] if v > 0.38 else mats[2] if v < -0.55 else mats[0]
        b.raw([vs[i] for i in f], [(0, 1, 2)], m, None, b.rt(*tint)*(0.8 if m == "brick" else 1))
    if cls: b.raw(vs, F, None, cls)
def debris(b, pts, mats=("brick", "brick", "concrete"), size=(0.12, 0.30), cls=None):
    """Loose lumps at [(x, y, z), ...]."""
    for x, y, z in pts:
        w = b.rnd.uniform(*size); 
        with b.at(x, y, z, b.rnd.uniform(0, 180), b.rnd.uniform(-25, 25), b.rnd.uniform(-25, 25)): m = b.rnd.choice(mats); b.box(-w/2, w/2, -w*0.32, w*0.32, -w*0.12, w*0.34, m, cls, skip="d", tint=b.rt(0.55, 1))

def panel(b, x, y, z, w, d, th, yaw, pitch, roll=0.0, mat="concrete", bars=0, cls="concrete"):
    """Fallen slab with torn edge and optional reinforcement bars at its +x end."""
    with b.at(x, y, z, yaw, pitch, roll):
        n = 4; top = [(-w/2, -d/2), (w/2-0.1*w*b.rnd.random(), -d/2)]+[(w/2-0.14*w*b.rnd.random(), -d/2+d*i/n) for i in range(1, n)]+[(w/2-0.1*w*b.rnd.random(), d/2), (-w/2, d/2)]
        b.prism(top, -th/2, th/2, 'xy', mat, cls, tint=b.rt(0.75, 1))
        for i in range(bars): y_ = -d/2+d*(i+0.5)/bars; b.beam((w/2-0.2, y_, 0), (w/2+0.35, y_+0.04, 0.05), 0.022, 0.022, "rust", skip="b"); b.beam((w/2+0.35, y_+0.04, 0.05), (w/2+0.5, y_+0.1, 0.25*b.rnd.uniform(-1, 1)), 0.022, 0.022, "rust", skip="b")

def ruin_house():
    """Shelled farmhouse: stepped broken walls at chest to head height, window gaps, stove with chimney, fallen roof beams, rubble."""
    b = Bld("ruin_house", 1.1, 191); b.open = True; x0, x1, y0, y1 = -4.5, 4.5, -4.0, 4.0; fl = 0.22; t = 0.32
    b.base(x0, x1, y0, y1, fl, size=(1.1, 0.4)); b.quad([(x0+t, y0+t, fl), (x1-t, y0+t, fl), (x1-t, y1-t, fl), (x0+t, y1-t, fl)], "concrete_dark", (0, 0, 1))
    for i in range(17):      # what is left of the floor boards
        y = -3.5+0.42*i
        if b.rnd.random() < 0.72: a = b.rnd.uniform(-4.1, -2.0); c = b.rnd.uniform(0.2, 4.1); b.box(a, c, y+0.01, y+0.40, fl, fl+0.03, "wood", skip="d", tint=b.rt(0.45, 0.95))
    kw = dict(mo="plaster", mi="plaster_c", z0=fl-0.05); wb = (-0.65, 0.55)
    broken(b, "F", y1, [(x0, 2.9), (-3.4, 2.7), (-1.6, 1.4), (-0.6, 2.5), (0.75, 2.75), (2.2, 1.0), (3.3, 1.6), (x1, 2.2)], t, [(-3.2, -2.1, fl+0.9, 2.45), (-0.45, 0.85, fl-0.05, fl+2.3), (2.1, 3.1, fl+0.9, 9)], **kw)
    broken(b, "B", y0, [(x0, 1.2), (-3.0, 0.9), (-1.8, 2.6), (-0.4, 3.0), (0.6, 3.3), (2.0, 3.5), (3.0, 3.0), (x1, 3.6)], t, [(*wb, fl+0.9, fl+2.15)], **kw)
    broken(b, "L", x0, [(y0+t, 1.3), (-2.6, 1.1), (-1.3, 0.45), (0.1, 0.45), (0.9, 1.5), (2.2, 2.4), (y1-t, 2.9)], t, [(1.6, 2.6, fl+0.9, 2.3)], **kw)
    broken(b, "R", x1, [(y0+t, 3.6), (-2.6, 3.9), (-1.4, 3.1), (0.0, 2.6), (1.2, 1.3), (2.6, 1.2), (y1-t, 2.1)], t, [(-2.1, -1.1, fl+0.9, fl+2.25), (0.9, 1.9, fl+0.9, 9)], **kw)
    broken(b, "F", 0.06, [(x0+t, 1.6), (-3.0, 2.2), (-2.0, 1.0), (-1.2, 0.35)], 0.14, (), bricks=0.7, **dict(kw, mo="plaster_c", mi="plaster_b")); broken(b, "R", 1.27, [(y0+t, 2.9), (-2.0, 2.4), (-1.2, 1.2), (-0.7, 0.5)], 0.14, (), bricks=0.7, **dict(kw, mo="plaster_b", mi="plaster_c"))
    for sd, ps, c, w, top in (("F", y1, 0.2, 0.62, fl+2.3), ("B", y0, -0.05, 0.6, fl+2.15), ("R", x1, -1.6, 0.5, fl+2.25), ("F", y1, -2.65, 0.55, 2.45)):      # charred lintels
        with b.side(sd, ps): u = c*SIDE[sd][1]; b.box(u-w-0.18, u+w+0.18, -t+0.04, 0.02, top-0.02, top+0.12, "wood_dark", None)
    with b.side("F", y1): b.box(-3.2, -3.14, -0.2, -0.12, fl+0.9, 2.42, "white", skip="ud"); b.box(-3.2, -2.1, -0.2, -0.12, fl+0.9, fl+0.96, "white", skip="lr"); b.beam((-2.66, -0.16, fl+0.96), (-2.60, -0.12, 1.9), 0.04, 0.05, "white")
    # stove with its chimney still standing
    with b.at(-3.3, 0.12, fl): f_stove(b, 1.2, 0.95, 1.2); b.box(-0.45, 0.15, 0.08, 0.58, 1.28, 4.3, "brick", "brick", skip="d", tint=0.85); b.box(-0.45, -0.08, 0.08, 0.50, 4.3, 4.75, "brick", "brick", skip="d", tint=0.7)
    with b.at(-3.45, 0.70, 0): b.bricks(-0.3, 0.3, 1.7, 4.2, 14, tint=(0.4, 1))
    # roof timbers
    for p, q in (((3.9, -3.3, 3.55), (0.4, 1.2, fl+0.1)), ((3.9, -1.7, 3.0), (1.5, 2.9, fl+0.15)), ((1.9, -3.75, 3.4), (2.9, 1.8, fl+0.1)), ((-4.2, 3.1, 2.75), (-0.9, 0.9, fl+0.05))): b.beam(p, q, 0.13, 0.17, "wood_dark", cls="wood", tint=b.rt(0.6, 1))
    b.beam((3.3, -2.9, 3.1), (2.5, 0.3, 1.65), 0.09, 0.05, "wood_dark"); b.beam((1.6, -0.35, 1.5), (3.6, -0.1, 1.65), 0.10, 0.04, "wood_dark", tint=0.7)
    for _ in range(26): x, y = b.rnd.uniform(0.6, 3.8), b.rnd.uniform(-1.4, 2.4); b.box(x-0.16, x+0.16, y-0.12, y+0.12, fl+0.03, fl+0.07+b.rnd.uniform(0, 0.05), "roof_tile", skip="d", tint=b.rt(0.5, 1))
    # rubble in the corners and outside the gaps
    heap(b, 3.2, 2.7, 1.25, 1.1, 0.85, fl, nr=3, na=10, sink=0.05); heap(b, -4.35, -0.8, 1.35, 1.15, 0.62, 0.1, nr=3, na=10); heap(b, 3.0, 4.7, 1.4, 0.9, 0.55, 0, nr=3, na=10); heap(b, -2.6, -4.4, 1.6, 0.8, 0.55, 0, nr=3, na=10)
    pts = [(b.rnd.uniform(-4, 4), b.rnd.uniform(-3.5, 3.5), 0) for _ in range(30)]+[(cx+rx*b.rnd.uniform(-1, 1), cy+ry*b.rnd.uniform(-1, 1), 0) for cx, cy, rx, ry in ((3.2, 2.6, 1.0, 1.0), (-4.4, -0.8, 1.2, 1.0), (3.0, 4.7, 1.3, 0.8), (-2.6, -4.5, 1.5, 0.7)) for _ in range(14)]+[(x1+b.rnd.uniform(0.2, 1.2), b.rnd.uniform(-1, 3.5), 0) for _ in range(9)]
    debris(b, [(x, y, zat(b, x, y, 0.95)+0.03) for x, y, _ in pts]); panel(b, -0.3, -4.9, 0.18, 1.3, 0.8, 0.14, 20, 12, 6)
    ivy(b, "R", x1, 1.0, 3.6, 0.1, 2.9, 20); ivy(b, "L", x0, -3.9, -2.4, 0.1, 2.4, 14); tufts(b, [(b.rnd.uniform(-4.6, 4.6), q*(4.25+b.rnd.uniform(0, 0.35)), 0) for q in (-1, 1) for _ in range(7)]+[(b.rnd.uniform(-3.6, 1), b.rnd.uniform(-3.2, 3), fl) for _ in range(6)])
    with b.at(0.74, -2.35, fl, 90): f_table(b, 1.2, 0.65, 0.72, "wood", items=False, loot=False)
    b.box(1.75, 2.75, -3.65, -1.95, fl+0.1, fl+0.34, "metal_worn", "metal", skip="d"); [b.box(x-0.03, x+0.03, y-0.03, y+0.03, fl, fl+(0.95 if y < -3 else 0.6), "metal_worn") for x in (1.75, 2.75) for y in (-3.65, -1.95)]
    b.nav("front", 0.2, y1-t/2, fl); b.nav("out", 0.2, y1+1.5, 0, out=True); b.nav("hall", 0.15, 2.4, fl); b.nav("mid", -0.35, 0.6, fl); b.nav("l", -1.9, 2.55, fl); b.nav("bl", -2.4, -1.6, fl); b.nav("bm", -0.55, -1.6, fl); b.nav("br", 0.4, -0.15, fl)
    b.path("out", "front", "hall", "mid", "bm", "bl"); b.path("hall", "l"); b.path("mid", "br")
    b.pos(-2.65, 2.95, fl, to=(-2.65, 9)); b.pos(-1.6, 3.2, fl, to=(-1.6, 9)); b.pos(-0.05, -3.2, fl, to=(-0.05, -9)); b.pos(-3.0, -3.2, fl, to=(-3, -9)); b.pos(-1.0, 1.9, fl, to=(0.2, 9)); b.pos(-3.75, -2.6, fl, to=(-9, -2.6)); b.loot(0.74, -2.35, fl+0.72); b.loot(2.2, -3.0, fl+0.34); b.finish(7000)
def castle_ruin():
    """Ruined castle: curtain wall with gate arch, timber wall walk, collapsed east side, square keep tower with stairs to the roof. The yard is the bare terrain."""
    b = Bld("castle_ruin", 1.8, 201); b.tol = 0.12; b.open = True; A = 11.6; t = 1.1
    sk = lambda sd, ps, u0, u1, z0, tops, holes=(), skipf=0.35, size=(1.05, 0.52): stoneface(b, sd, ps, u0, u1, z0, tops, holes, skipf, size)
    kw = dict(mo="stone", mi="stone", core="stone", cls="stone", z0=DEEP, step=0.95, rise=0.26, jit=0.22, bricks=0.55, brick=(0.55, 0.42, 0.24))
    W = [("F", A, [(-A, 5.4), (-3.6, 5.2), (-2.6, 5.9), (2.6, 5.9), (3.4, 4.9), (6.5, 3.4), (8.6, 1.4), (A, 0.9)], [(-1.6, 1.6, -2, 4.0)]), ("B", -A, [(-4.6, 5.3), (-1.0, 5.0), (2.2, 3.9), (4.2, 1.6), (5.4, 0.7), (6.6, 1.5), (9.0, 3.6), (A, 4.4)], [(-1.9, -1.0, 1.0, 2.6)]),
         ("L", -A, [(-4.9, 5.4), (-1.0, 4.9), (2.4, 5.2), (A-t, 5.4)], [(1.0, 1.9, 1.0, 2.6), (5.0, 5.9, 1.0, 2.6)]), ("R", A, [(-A+t, 4.4), (-8.0, 3.4), (-5.4, 1.4), (-2.6, 0.45), (0.6, 0.45), (3.2, 1.2), (6.0, 2.2), (8.4, 1.3), (A-t, 0.9)], [(-9.0, -8.2, 1.0, 2.4)])]
    for sd, ps, pr, ops in W:
        S = broken(b, sd, ps, pr, t, ops, **kw); _, sg = SIDE[sd]; H = [(min(sg*a, sg*c), max(sg*a, sg*c), p, q) for a, c, p, q in ops]
        sk(sd, ps, S[0][0], S[-1][1], 0.0, S, H)
        inner = {"F": "B", "B": "F", "L": "R", "R": "L"}[sd]; stoneface(b, inner, ps-(t if sd in "FR" else -t), -S[-1][1], -S[0][0], 0.0, [(-c, -a, h) for a, c, h in S[::-1]], [(-c, -a, p, q) for a, c, p, q in H], 0.55, (1.05, 0.52))
    with b.side("F", A):      # gate arch
        for y, q in ((0.0, 1), (-t, -1)): arch(b, -1.6, 1.6, 4.0, 1.5, ((y, q),), "stone", 5)
        pts = [(1.6*math.cos(R(180*i/10)), 2.5+1.5*math.sin(R(180*i/10))) for i in range(11)]; [b.quad([(p[0], -t, p[1]), (p[0], 0, p[1]), (q[0], 0, q[1]), (q[0], -t, q[1])], "stone", (-(p[0]+q[0]), 0, 5-(p[1]+q[1])), tint=0.7) for p, q in zip(pts, pts[1:])]
        for i in range(9):
            a0, a1 = R(20*i+1.2), R(20*i+18.8); vs = [(rr*math.cos(a), y, 2.5+rr*0.94*math.sin(a)) for y in (0.0, 0.10) for rr, a in ((1.60, a0), (2.12, a0), (2.12, a1), (1.60, a1))]; b.raw(vs, orient(vs, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]), "stone", None, b.rt(0.7, 1))
        for sx in (-1, 1): b.box(*sorted((sx*1.62, sx*2.15)), 0, 0.12, DEEP, 2.5, "stone", skip="bd", tint=0.8)
        for x in (-1.0, -0.35, 0.3, 0.95): b.box(x-0.05, x+0.05, -0.62, -0.50, 2.9-0.35*abs(x), 4.0, "rust", skip="u")
        b.box(-1.55, 1.55, -0.60, -0.52, 3.25, 3.35, "rust", skip="lr")
    b.cyl(A-0.6, A-0.6, DEEP, 1.2, 1.5, "stone", 9, r2=1.4, cls="stone")          # stump of a corner turret
    # keep tower, back left corner
    X0, X1, Y0, Y1 = -A, -A+7.0, -A, -A+7.0; tt = 1.0; cx, cy = (X0+X1)/2, (Y0+Y1)/2; q = 3.5-tt; Z1 = 4.2; Z2 = 8.4; fl = 0.18
    b.box(X0-0.25, X1+0.25, Y0-0.25, Y1+0.25, DEEP, 0.0, "stone", "stone", skip="d"); b.slab(X0+tt, X1-tt, Y0+tt, Y1-tt, fl-0.12, fl, "stone", None, "stone", planks="xy", step=1.0, joint="concrete_dark")
    w4 = lambda c: gap(c, 0.95, Z1+2.2, Z1+0.92)
    ops = {"F": [door(cx+0.6, "tdoor", "plank", "in", mat="wood", frame="wood_dark", ext=True, drop=fl, reach=1.9), w4(cx-1.2), w4(cx+1.2)], "R": [w4(cy)], "L": [w4(cy+2.0)], "B": [w4(cx+1.85)]}
    for sd, ps, a0, a1 in (("F", Y1, X0, X1), ("B", Y0, X0, X1), ("L", X0, Y0+tt, Y1-tt), ("R", X1, Y0+tt, Y1-tt)):
        j = b.wall(sd, ps, a0, a1, fl-0.5, Z2, ops[sd], "stone", "stone", tt, fl, "stone", ends="lru" if sd in "FB" else "u"); hh = j["holes"]; e = 0 if sd in "FB" else tt
        stoneface(b, sd, ps, j["u0"]-e, j["u1"]+e, 0.0, [(j["u0"]-e, j["u1"]+e, Z2)], hh, 0.45, (1.15, 0.56))
        with b.side(sd, ps):
            for h in hh:
                if h[2] > 1: b.box(h[0]-0.2, h[1]+0.2, 0, 0.09, h[3], h[3]+0.35, "stone", skip="b", tint=0.95); b.box(h[0]-0.15, h[1]+0.15, 0, 0.12, h[2]-0.2, h[2], "stone", skip="b", tint=0.9); b.mark(b.num("win"), (h[0]+h[1])/2, -tt-0.45, fl+Z1, 0)
                else: b.box(h[0]-0.25, h[1]+0.25, 0, 0.10, h[3], h[3]+0.45, "stone", skip="b", tint=0.95)
            u0, u1 = j["u0"]-e, j["u1"]+e; b.box(u0-0.14, u1+0.14, 0, 0.14, Z2-0.35, Z2-0.02, "stone", skip="b", tint=0.8); n = 5       # string course, crenels (one corner broken away)
            for i in range(n):
                if sd in "LR" and i in (0, n-1): continue
                p = u0+(u1-u0)*i/(n-0.42); c = p+(u1-u0)/(n-0.42)*0.58; b.box(p, c, -0.45, 0.0, Z2, Z2+(0.95 if sd == "F" and i == n-1 else 1.9)+b.rnd.uniform(-0.12, 0.06), "stone", "stone", 0.05, "d", tint=b.rt(0.75, 1))
            i = 0 if sd in "FB" else 0.45; b.box(u0+i, u1-i, -0.45, 0, Z2, Z2+0.92, "stone", "stone", skip="d", tint=0.85)
    # floors and stairs: per storey along the left wall to a corner landing, then along the back wall
    w = 1.15; go = 0.262; ys = cy+q-1.0; yl = ys-10*go; hx1 = cx-q+w+10*go
    for z0, z1, tag in ((fl, fl+Z1, "s"), (fl+Z1, Z2+fl, "u")):
        zm = (z0+z1)/2; un = "fill" if z0 < 1 else None; b.flight(-q+cx+w/2, ys, z0, zm, 180, w, 11, go, "stone", "stone", ids=(tag+"a", tag+"b"), under=un, rails="l", rmat="wood", rstep=3)
        b.box(cx-q, cx-q+w, cy-q, yl, zm-0.25, zm, "stone", "stone", skip="l"); b.flight(cx-q+w, cy-q+w/2, zm, z1, -90, w, 11, go, "stone", "stone", ids=(tag+"c", tag+"d"), under=un, rails="l", rmat="wood", rstep=3); b.path(tag+"b", tag+"c")
        wd = z1 < 6; b.slab(cx-q, cx+q, cy-q, cy+q, z1-0.22, z1, "wood" if wd else "stone", "wood_dark", "wood" if wd else "stone", holes=[(cx-q, cx-q+w, cy-q+w, ys-3*go), (cx-q, hx1, cy-q, cy-q+w)], edge="wood_dark" if wd else "stone", planks="y" if wd else "xy", step=0.5 if wd else 1.0, joint="wood_dark" if wd else "concrete_dark")
        b.rail([(cx-q+w+0.05, ys-3*go, z1), (cx-q+w+0.05, cy-q+w+0.05, z1), (hx1, cy-q+w+0.05, z1)], 0.95, "wood", step=1.6)
    for x in (cx-0.6, cx+1.4): b.box(x-0.11, x+0.11, cy-q+w+0.1 if x < cx else cy-q, cy+q, fl+Z1-0.45, fl+Z1-0.22, "wood_dark", "wood", skip="u")
    # collapsed parts
    st = ("stone", "rock", "dirt"); heap(b, 10.2, -1.0, 3.5, 4.4, 1.25, 0, st, "stone", 4, 13, pw=1.0); heap(b, 9.4, 9.0, 2.6, 2.4, 1.05, 0, st, "stone", 4, 11); heap(b, 5.1, -10.8, 2.5, 3.0, 1.0, 0, st, "stone", 4, 11, pw=1.0); heap(b, 7.2, 12.2, 2.4, 1.1, 0.7, 0, st, "stone", 3, 9)
    pts = [(b.rnd.uniform(6.4, 13), b.rnd.uniform(-6, 4)) for _ in range(34)]+[(b.rnd.uniform(2, 8), -A+b.rnd.uniform(-1.8, 3)) for _ in range(18)]+[(b.rnd.uniform(5, 12), A+b.rnd.uniform(-4, 2)) for _ in range(20)]+[(b.rnd.uniform(-9, 5), b.rnd.uniform(-9, 9)) for _ in range(8)]
    debris(b, [(x, y, z+0.06) for x, y in pts for z in [zat(b, x, y)] if z < 1.3], ("stone", "stone", "rock"), (0.3, 0.85))
    # timber wall walk along the left and front walls
    zw = 3.55; xw = -A+t+1.25; b.box(-A+t, xw, Y1+0.6, A-t, zw-0.1, zw, "wood_light", "wood"); b.box(xw, -3.2, A-t-1.25, A-t, zw-0.1, zw, "wood_light", "wood")
    for y in (Y1+0.8, 0.2, 4.2, 8.0, A-t-0.2): b.box(xw-0.2, xw-0.05, y-0.07, y+0.07, -0.8, zw-0.1, "wood", "wood", skip="du"); b.beam((xw-0.12, y, zw-0.8), (-A+t, y, zw-0.14), 0.08, 0.1, "wood", skip="bf")
    for x in (-6.4, -3.4): b.box(x-0.07, x+0.07, A-t-1.2, A-t-1.05, -0.8, zw-0.1, "wood", "wood", skip="du")
    nf = 19; ga = 0.27; ya = A-t-1.25-(nf-1)*ga; b.flight(xw+0.62, ya, 0.0, zw, 0, 1.15, nf, ga, "wood_light", "wood", "open", side="wood", ids=("w0", "w1"), rails="r", rmat="wood", rstep=2.6); b.box(xw+0.02, xw+1.22, ya-0.35, ya+0.3, -0.7, 0.03, "stone", "stone", skip="d", tint=0.8)
    b.rail([(xw-0.05, Y1+0.7, zw), (xw-0.05, A-t-1.75, zw)], 0.95, "wood", 0.08, 2.6); b.rail([(xw+1.3, A-t-1.2, zw), (-3.3, A-t-1.2, zw)], 0.95, "wood", 0.08, 2.6)
    # walk graph
    g = lambda n, x, y, out=False: b.nav(n, x, y, 0.0 if out else zat(b, x, y), out=out)
    b.nav("gate", 0, A-t/2, 0.0); g("out", 0, A+1.8, True); g("c0", 0, 7.4); g("c1", 0, 0.4); g("c2", 5.6, 1.6); g("c3", 5.8, -5.6); g("c4", -0.5, -6.6); g("c5", -5.6, 1.6); g("c6", -6.0, 6.6); g("c7", 5.6, 6.6); b.path("out", "gate", "c0", "c1", "c2", "c3", "c4", "c1", "c5", "c6", "c0", "c7", "c2")
    for i, x in enumerate((6.2, 7.6, 8.9, 10.2, 11.5, 12.9)): g(f"e{i}", x, -1.0)
    g("eo", 15.0, -1.0, True); b.path("c2", "e0", "e1", "e2", "e3", "e4", "e5", "eo"); b.path("c3", "e0")
    for i, y in enumerate((-7.0, -8.4, -9.8, -11.2, -12.6)): g(f"b{i}", 5.4, y)
    g("bo", 5.4, -15.0, True); b.path("c3", "b0", "b1", "b2", "b3", "b4", "bo")
    b.path("c5", "out_tdoor"); b.nodes["out_tdoor"] = (b.nodes["out_tdoor"][0], False) if "out_tdoor" in b.nodes else None
    b.nav("t1", cx+0.6, cy+1.85, fl); b.path("tdoor", "t1", "sa"); b.nav("f1", cx+1.7, cy+0.4, fl+Z1); b.path("sd", "f1"); b.nav("f2", cx-0.2, cy+1.75, fl+Z1); b.path("f1", "f2", "ua"); b.nav("r1", cx+1.6, cy+0.4, fl+Z2); b.path("ud", "r1"); b.nav("r2", cx-0.6, cy+1.7, fl+Z2); b.path("r1", "r2")
    g("w", xw+0.62, ya-0.9); b.path("c5", "w", "w0"); xm = -A+t+0.62; b.nav("ww1", xm, 9.75, zw); b.nav("ww2", xm, 1.2, zw); b.nav("ww3", xm, -3.2, zw); b.nav("ww0", -4.0, A-t-0.62, zw); b.path("w1", "ww1", "ww2", "ww3"); b.path("w1", "ww0")
    # paving stones, weeds, ivy, camp
    for i in range(44):
        f = i/43; x = b.rnd.uniform(-0.9, 0.9)-(5.2*max(0, f-0.45)/0.55); y = 10.4-f*13.2+b.rnd.uniform(-0.5, 0.5)
        with b.at(x, y, 0, b.rnd.uniform(-20, 20)): c = b.rnd.uniform(0.22, 0.42); e = b.rnd.uniform(0.2, 0.36); b.box(-c, c, -e, e, -0.22, b.rnd.uniform(0.02, 0.05), "stone", skip="d", tint=b.rt(0.55, 0.95))
    ivy(b, "F", A, -10.8, -6.6, 0.1, 4.7, 34, size=(0.35, 0.8)); ivy(b, "R", X1, Y0+0.6, Y0+3.4, 0.1, 6.6, 30, size=(0.35, 0.8)); ivy(b, "B", -A, 8.4, 11.4, 0.1, 3.0, 20, size=(0.35, 0.75)); ivy(b, "L", -A, -9.8, -6.6, 0.1, 7.2, 30, size=(0.35, 0.8)); ivy(b, "B", A-t, 2.4, 5.4, 0.1, 3.3, 20, size=(0.3, 0.7))
    tufts(b, [(b.rnd.uniform(-10, 10), q*(A+0.25+b.rnd.uniform(0, 0.4)), 0) for q in (-1, 1) for _ in range(12)]+[(x, y, zat(b, x, y)) for x, y in [(b.rnd.uniform(6.5, 12.5), b.rnd.uniform(-5, 10)) for _ in range(16)]], r=(0.25, 0.55))
    for i in range(8): a = 2*math.pi*i/8; b.box(2.6+0.5*math.cos(a)-0.12, 2.6+0.5*math.cos(a)+0.12, 3.6+0.5*math.sin(a)-0.12, 3.6+0.5*math.sin(a)+0.12, -0.2, 0.16, "rock", skip="d", tint=b.rt(0.6, 1))
    for a in (0, 60, 120): b.beam((2.6-0.35*math.cos(R(a)), 3.6-0.35*math.sin(R(a)), 0.06), (2.6+0.35*math.cos(R(a)), 3.6+0.35*math.sin(R(a)), 0.14), 0.1, 0.1, "wood_dark")
    with b.at(3.5, 4.7, 0, 30): f_crate(b, 0.8, 0.6, 0.5); b.loot(0, 0, 0.5)
    with b.at(cx+2.1, cy+1.75, fl+Z1, 4): f_crate(b, 0.66, 0.6, 0.55); b.loot(0, 0, 0.55)
    b.pos(cx-1.6, cy+2.0-0.35, fl+Z2, to=(cx-1.6, 20)); b.pos(cx+1.7, cy+1.65, fl+Z2, to=(20, 10)); b.pos(cx+1.7, cy-1.2, fl+Z2, to=(20, cy-1.2)); b.pos(xm, 6.0, zw, to=(-30, 6)); b.pos(xm, -1.5, zw, to=(-30, -1.5)); b.pos(-6.0, A-t-0.62, zw, to=(-6, 30)); b.pos(5.9, -2.6, 0.0, to=(30, -2.6)); b.pos(4.0, 8.9, 0.0, to=(6, 30)); b.pos(2.0, -9.2, 0.0, to=(2, -30)); b.finish(16000)
def stoneface(b, sd, ps, u0, u1, z0, tops, holes, skipf=0.35, size=(1.05, 0.52), mat="stone"):
    """Scattered large blocks standing proud of a wall face whose height varies (tops = [(u0, u1, z)])."""
    zt = max(h for _, _, h in tops); rows = int((zt-z0)/size[1])
    with b.side(sd, ps):
        for j in range(rows):
            z = z0+j*size[1]; u = u0+(size[0]*0.5 if j % 2 else 0.0)
            while u < u1:
                w = size[0]*b.rnd.uniform(0.75, 1.2); a, c = max(u, u0)+0.015, min(u+w, u1)-0.015; u += w
                if c-a < 0.3 or b.rnd.random() < skipf: continue
                if min([h for p, q, h in tops if p < c and q > a] or [0]) < z+size[1]+0.02 or any(h[0] < c and a < h[1] and h[2] < z+size[1] and z < h[3] for h in holes): continue
                d = b.rnd.uniform(0.035, 0.085); e = 0.05; vs = [(a, 0, z+0.015), (c, 0, z+0.015), (c, 0, z+size[1]-0.015), (a, 0, z+size[1]-0.015), (a+e, d, z+0.015+e), (c-e, d, z+0.015+e), (c-e, d, z+size[1]-0.015-e), (a+e, d, z+size[1]-0.015-e)]
                b.raw(vs, [(4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], mat, None, b.rt(0.62, 1))

def rubble(name, X, Y, h, seed, heaps, slabs, beams, stubs, nb, budget):
    b = Bld(name, 1.2, seed); b.open = True
    for a in heaps: heap(b, *a[:5], 0, ("concrete_dark", "brick", "dirt"), "stone", *a[5:])
    for a in slabs: panel(b, *a)
    for p, q, m in beams: b.beam(p, q, 0.18 if m != "metal_worn" else 0.10, 0.2, m, cls="wood" if m != "metal_worn" else "metal", tint=b.rt(0.6, 1))
    for sd, ps, pr, ops in stubs: broken(b, sd, ps, pr, 0.30, ops, mo="plaster", mi="plaster_c", z0=-0.9, bricks=0.8)
    vs, fs = [], []
    for g in b.col.values(): o = len(vs); vs += g.v; fs += [[o+i for i in f] for f in g.f]
    tree = BVHTree.FromPolygons(vs, fs); pts = []; cl = [(b.rnd.uniform(-X/2, X/2)*0.8, b.rnd.uniform(-Y/2, Y/2)*0.8) for _ in range(max(4, nb//16))]
    for i in range(nb):          # bricks gather in clusters
        if i % 3: x, y = cl[i % len(cl)]; x += b.rnd.gauss(0, 0.6); y += b.rnd.gauss(0, 0.6)
        else: x, y = b.rnd.uniform(-X/2, X/2), b.rnd.uniform(-Y/2, Y/2)
        hit = tree.ray_cast(V((x, y, 9)), V((0, 0, -1))); pts.append((x, y, (max(hit[0].z, 0) if hit[0] is not None else 0.0)+0.03))
    debris(b, pts, ("brick", "brick", "brick", "concrete", "roof_tile"), (0.16, 0.42)); return b
def rubble_small():
    """Collapsed small building: brick heap with slabs, beams, a wall corner, a door leaf and an old stove."""
    b = rubble("rubble_small", 8.6, 7.4, 1.6, 211, [(-0.6, -0.2, 3.7, 3.1, 1.15, 5, 14), (2.4, 1.2, 1.9, 2.0, 0.75, 4, 11), (-2.9, -1.9, 1.5, 1.5, 0.7, 3, 10)], [(0.7, -0.2, 1.05, 2.6, 1.7, 0.17, 24, 16, -9, "concrete", 4), (-1.6, 1.5, 0.75, 2.2, 1.4, 0.16, -48, -20, 8, "concrete", 3), (2.7, -1.6, 0.35, 1.9, 1.3, 0.16, 75, 14, 12, "concrete", 3), (-3.3, 0.4, 0.38, 1.4, 1.1, 0.15, 10, 20, -10, "concrete_dark", 0)],
        [((-2.9, -2.6, 0.15), (0.7, 0.2, 1.75), "wood_dark"), ((1.5, 2.9, 0.1), (-0.5, 0.4, 1.6), "wood_dark"), ((3.7, 0.3, 0.12), (0.7, -1.7, 1.2), "wood"), ((-0.6, -3.1, 0.12), (1.6, -1.2, 1.15), "metal_worn")], [("B", -3.55, [(-4.3, 1.5), (-3.2, 1.35), (-2.2, 0.7), (-0.9, 0.25)], ()), ("L", -4.3, [(-3.25, 1.4), (-2.0, 0.8), (-0.9, 0.25)], ())], 120, 3000)
    with b.at(2.3, 0.7, 0.72, 35, -14, 8): b.box(-0.45, 0.45, -1.0, 1.0, 0, 0.05, "plaster_c", "wood"); [b.box(-0.33, 0.33, y-0.36, y+0.36, 0.05, 0.065, "plaster_c", skip="d", tint=0.7) for y in (-0.48, 0.48)]; b.lathe([(0.03, 0.05), (0.03, 0.12), (0, 0.13)], 0.36, 0, 0, "brass", 6)
    with b.at(-1.5, 2.55, 0.12, 200, 10, -14): b.box(-0.35, 0.35, -0.3, 0.3, 0, 0.8, "white", "metal", 0.03, "d"); b.box(-0.27, 0.27, 0.30, 0.32, 0.12, 0.5, "metal_dark", skip="b"); b.box(-0.33, 0.33, -0.28, 0.28, 0.79, 0.815, "metal_dark", skip="d"); [b.cyl(x, y, 0.8, 0.835, 0.1, "metal_worn", 8) for x in (-0.16, 0.16) for y in (-0.13, 0.13)]; b.box(-0.3, 0.3, 0.29, 0.31, 0.62, 0.74, "metal_worn", skip="b")
    tufts(b, [(4.3*math.cos(a), 3.6*math.sin(a), 0) for a in [b.rnd.uniform(0, 6.28) for _ in range(9)]]); b.finish(3500)
def rubble_large():
    """Collapsed large building: several heaps, floor slabs leaning on each other, wall corners with a window, household things."""
    b = rubble("rubble_large", 19.0, 13.2, 2.5, 221, [(-3.4, 0.4, 5.6, 4.7, 1.9, 6, 16), (4.6, -1.4, 4.6, 4.2, 1.55, 6, 15), (7.4, 3.4, 2.3, 2.2, 0.8, 3, 11), (-8.0, -3.6, 1.9, 2.2, 0.8, 3, 11), (0.6, 4.6, 2.6, 1.8, 0.75, 3, 11)],
        [(-2.4, 0.2, 1.95, 4.2, 2.6, 0.22, 18, 14, -7, "concrete", 5), (-5.6, 1.7, 1.25, 3.4, 2.2, 0.20, -52, -24, 6, "concrete", 4), (4.7, -0.6, 1.62, 3.8, 2.4, 0.20, 70, 15, 9, "concrete", 5), (6.9, -3.5, 0.7, 3.0, 2.0, 0.20, 25, 22, -12, "concrete", 4), (1.0, -3.3, 0.72, 3.1, 1.8, 0.20, -20, -18, 10, "concrete", 4), (1.2, 3.1, 0.75, 2.6, 1.7, 0.18, 105, 20, 5, "concrete_dark", 3), (-7.9, -1.6, 0.6, 2.2, 1.6, 0.18, 60, 16, -14, "concrete_dark", 3), (8.6, 0.9, 0.35, 2.0, 1.5, 0.18, -15, 10, 15, "concrete", 3)],
        [((-7.6, -4.6, 0.1), (-1.9, -0.9, 2.45), "wood_dark"), ((-0.6, 5.6, 0.1), (-3.2, 1.3, 2.35), "wood_dark"), ((8.9, -4.9, 0.1), (3.6, -1.2, 1.9), "metal_worn"), ((2.7, 2.9, 0.2), (5.2, -2.6, 1.95), "metal_worn"), ((-9.0, 2.9, 0.1), (-4.9, 0.6, 1.9), "wood"), ((0.9, -5.5, 0.1), (2.6, -1.9, 1.2), "wood")],
        [("B", -6.4, [(-9.6, 2.45), (-7.9, 2.4), (-6.3, 1.6), (-5.0, 1.0), (-3.4, 0.35)], [(-7.9, -6.9, 0.9, 9)]), ("L", -9.6, [(-6.1, 2.4), (-4.6, 1.9), (-3.0, 0.9), (-1.6, 0.3)], ()), ("R", 9.5, [(1.4, 0.3), (2.6, 1.1), (4.2, 1.9), (6.2, 2.2)], ()), ("F", 6.5, [(9.2, 2.2), (7.6, 1.6), (6.2, 0.9), (4.9, 0.3)], ())], 300, 8000)
    with b.at(7.3, 2.9, 0.62, 40, 10, 16): f_fridge(b)
    with b.at(-6.9, -3.9, 0.62, -35, 8, -12): b.box(-0.35, 0.35, 0, 1.6, 0, 0.5, "white", "metal", 0.05, "du"); b.quad([(-0.27, 0.08, 0.2), (0.27, 0.08, 0.2), (0.27, 1.52, 0.2), (-0.27, 1.52, 0.2)], "metal_worn", (0, 0, 1)); [b.box(*a, 0.44, 0.52, "white", skip="d") for a in ((-0.38, -0.28, -0.03, 1.63), (0.28, 0.38, -0.03, 1.63), (-0.28, 0.28, -0.03, 0.07), (-0.28, 0.28, 1.53, 1.63))]
    with b.at(0.9, 4.4, 0.72, 65, -16, 10): b.box(-0.45, 0.45, -1.0, 1.0, 0, 0.05, "wood_light", "wood"); b.lathe([(0.03, 0.05), (0.03, 0.12), (0, 0.13)], 0.36, 0, 0, "brass", 6)
    tufts(b, [(9.6*math.cos(a), 6.6*math.sin(a), 0) for a in [b.rnd.uniform(0, 6.28) for _ in range(16)]], r=(0.2, 0.45)); b.finish(7500)
def zat(b, x, y, z=9.0):
    """Height of the collision geometry recorded so far (0 = terrain)."""
    vs, fs = [], []
    for g in b.col.values(): o = len(vs); vs += g.v; fs += [[o+i for i in f] for f in g.f]
    h = BVHTree.FromPolygons(vs, fs).ray_cast(V((x, y, z)), V((0, 0, -1)))[0]; return max(h.z, 0.0) if h is not None else 0.0

def ivy(b, side, pos, u0, u1, z0, z1, n, mats=("leaf_dark", "leaf_dark", "leaf"), top=None, size=(0.28, 0.62)):
    """Leafy cushions creeping up a wall: dense at the foot, thinning out upwards."""
    with b.side(side, pos):
        for _ in range(n):
            f = b.rnd.random()**1.5; z = z0+(z1-z0)*f; m = (u0+u1)/2; u = m+(u1-u0)/2*b.rnd.uniform(-1, 1)*(1-0.55*f)
            if top and z > top(u)-0.1: continue
            r = b.rnd.uniform(*size)*(1-0.3*f); a0 = b.rnd.uniform(0, 1); vs = [(u, r*0.42, z)]
            for q, d in ((0.62, r*0.34), (1.0, -0.02)): vs += [(u+r*q*b.rnd.uniform(0.8, 1.15)*math.cos(a0+2*math.pi*i/6), d, z+r*q*b.rnd.uniform(0.75, 1.05)*math.sin(a0+2*math.pi*i/6)) for i in range(6)]
            fs = [(0, 1+(i+1) % 6, 1+i) for i in range(6)]+[(1+i, 1+(i+1) % 6, 7+(i+1) % 6, 7+i) for i in range(6)]; b.raw(vs, orient(vs, fs, (u, -0.1, z)), b.rnd.choice(mats), None, b.rt(0.6, 1))

def tufts(b, pts, mats=("leaf", "leaf", "leaf_dark", "leaf_dark", "leaf_yellow"), r=(0.16, 0.34)):
    """Small cushions of weeds."""
    for x, y, z in pts: q = b.rnd.uniform(*r); b.lathe([(q, -0.05), (q*0.95, q*0.35), (q*0.45, q*0.75), (0, q*0.85)], x, y, z, b.rnd.choice(mats), 6, tint=b.rt(0.65, 1))

MODELS = {"house_a": house_a, "house_b": house_b, "house_c": house_c, "cottage": cottage, "house_d": house_d, "shed": shed, "garage": garage, "barn": barn, "shop": shop, "apartment": apartment, "office": office, "church": church, "warehouse": warehouse, "factory_hall": factory_hall, "silo": silo, "water_tower": water_tower, "chimney": chimney, "fuel_station": fuel_station, "bus_stop": bus_stop, "well": well, "power_pole": power_pole, "pylon": pylon, "pier": pier, "ruin_house": ruin_house, "castle_ruin": castle_ruin, "rubble_small": rubble_small, "rubble_large": rubble_large}

def _count(name, fn):
    """--stats: triangles per builder (nested builders are charged to the inner one)."""
    def run(self, *args, **kw):
        t0 = self.geo.tris(); i0 = sum(self.tally.values()); r = fn(self, *args, **kw); d = self.geo.tris()-t0-(sum(self.tally.values())-i0); self.tally[name] = self.tally.get(name, 0)+d; return r
    return run

def main():
    names = []
    for a in sys.argv[1:]:
        if a.startswith("--cut="): OPT["cut"] = float(a[6:])
        elif a.startswith("--out="): OPT["out"] = a[6:]
        elif a in ("--fast", "--stats"): OPT[a[2:]] = True
        else: names.append(a)
    if OPT.get("stats"):
        for n in ("window", "doorway", "stoop", "rail", "flight", "slope", "gable", "gable_end", "hip", "cap", "chimney", "base", "boards", "siding", "stones", "bricks", "bare", "quoins", "gutter", "flowerbox", "_emit", "cornice"): setattr(Bld, n, _count(n, getattr(Bld, n)))
        for n, f in list(globals().items()):
            if n[:2] in ("f_", "o_") and callable(f): globals()[n] = _count(n, f)
    fail = []
    for n in names or MODELS:
        try: MODELS[n]()
        except SystemExit as e:
            if len(names or MODELS) == 1: raise
            print(e); fail.append(n)
    if fail: raise SystemExit("[civil] failed: "+", ".join(fail))

if __name__ == "__main__": main()
