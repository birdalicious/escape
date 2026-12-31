"""Shared builders for buildings_military.py and props.py (sits on top of kit.py).

`Build` collects geometry in plain lists instead of one bpy object per part (thousands of bars, planks, bags),
keeps a *separate, simpler* collision mesh per class, places doors / windows / stairs / markers, and holds the AI walk
graph. `finish()` verifies all of it (see `verify`) and hands the result to kit.export_structure().

Local frames: `with b.at(x, y, z, rz)` / `with b.face(x, y, '+x')` (local +Y = the named direction).
"""
import sys, os, math, random
from contextlib import contextmanager
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import kit as k
from mathutils import Vector as V, Matrix, Euler
from mathutils.bvhtree import BVHTree

R = math.radians
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FACE = {'+y': 0, '-y': 180, '+x': -90, '-x': 90}
FOUND = -1.25                                   # foundations reach this deep

def T(x=0, y=0, z=0, rz=0, rx=0, ry=0):
    return Matrix.Translation((x, y, z)) @ Euler((R(rx), R(ry), R(rz))).to_matrix().to_4x4()

# ---------------------------------------------------------------------------------------------- mesh accumulator
_rb = {}
def _rbox(size, bev, seg):
    """Box centred on 0. seg 0 = sharp (12 tris), 1 = chamfer (44), 2 = rounded (108). Returns verts, faces."""
    hx, hy, hz = size[0]/2, size[1]/2, size[2]/2
    bev = min(bev, min(hx, hy, hz)*0.92)
    if bev <= 1e-5: seg = 0
    key = (round(hx, 5), round(hy, 5), round(hz, 5), round(bev, 5), seg)
    if key in _rb: return _rb[key]
    if seg == 0:
        vs = [V((x, y, z)) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)]
        fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    elif seg == 1:
        idx = {}; vs = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    for a in range(3):
                        p = [hx-bev, hy-bev, hz-bev]; p[a] += bev
                        idx[(sx, sy, sz, a)] = len(vs); vs.append(V((p[0]*sx, p[1]*sy, p[2]*sz)))
        fs = []; S = (-1, 1)
        def ix(s, a): return idx[(s[0], s[1], s[2], a)]
        for a in range(3):
            u, v = [i for i in range(3) if i != a]
            for sg in S:
                q = []
                for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    s = [0, 0, 0]; s[a] = sg; s[u] = su; s[v] = sv; q.append(ix(s, a))
                fs.append(tuple(q))
            for su in S:                                      # 12 edge strips: edge along axis a
                for sv in S:
                    s0 = [0, 0, 0]; s0[a] = -1; s0[u] = su; s0[v] = sv; s1 = list(s0); s1[a] = 1
                    fs.append((ix(s0, u), ix(s1, u), ix(s1, v), ix(s0, v)))
        for sx in S:
            for sy in S:
                for sz in S: fs.append(tuple(ix((sx, sy, sz), a) for a in range(3)))
        fs = _orient(vs, fs)
    else:
        L = [(-h, -(h-bev), h-bev, h) for h in (hx, hy, hz)]; idx = {}; vs = []
        def pt(i):
            if i in idx: return idx[i]
            p = V((L[0][i[0]], L[1][i[1]], L[2][i[2]])); q = V([max(-(h-bev), min(h-bev, c)) for c, h in zip(p, (hx, hy, hz))])
            d = p-q
            if d.length > 1e-9: p = q + d.normalized()*bev
            idx[i] = len(vs); vs.append(p); return idx[i]
        fs = []
        for a in range(3):
            u, v = [i for i in range(3) if i != a]
            for e in (0, 3):
                for i in range(3):
                    for j in range(3):
                        q = []
                        for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                            c = [0, 0, 0]; c[a] = e; c[u] = i+du; c[v] = j+dv; q.append(pt(tuple(c)))
                        fs.append(tuple(q))
        fs = _orient(vs, fs)
    _rb[key] = (vs, fs)
    return vs, fs

def _orient(vs, fs):
    """Outward winding for a convex solid around the origin."""
    out = []
    for f in fs:
        a, b, c = vs[f[0]], vs[f[1]], vs[f[2]]; n = (b-a).cross(c-a); m = sum((vs[i] for i in f), V())/len(f)
        out.append(f if n.dot(m) > 0 else tuple(reversed(f)))
    return out

class MB:
    """Vertex / face lists with material, smoothing angle and edge-wear cap."""
    def __init__(s): s.v = []; s.f = []; s.mi = []; s.sm = []; s.g = []; s.mats = []
    def m(s, name):
        if name is None: return 0
        if name not in s.mats:
            assert name in k.MATERIALS, f"unknown material {name}"
            s.mats.append(name)
        return s.mats.index(name)
    def add(s, vs, fs, mat=None, M=None, closed=True, sm=38, g=0.3):
        """mat: one name or a list (per face). closed: fix the winding by signed volume, else by the transform's handedness."""
        if M is not None: vs = [M @ V(p) for p in vs]
        else: vs = [V(p) for p in vs]
        flip = False
        if closed:
            c = sum(vs, V())/len(vs); vol = 0.0
            for f in fs:
                a = vs[f[0]]-c
                for i in range(1, len(f)-1): vol += a.dot((vs[f[i]]-c).cross(vs[f[i+1]]-c))
            flip = vol < 0
        elif M is not None: flip = M.determinant() < 0
        n = len(s.v); s.v += vs; s.g += [g]*len(vs)
        for i, f in enumerate(fs):
            s.f.append(tuple(n+j for j in (reversed(f) if flip else f)))
            s.mi.append(s.m(mat[i] if isinstance(mat, list) else mat)); s.sm.append(sm)
    def tris(s): return sum(len(f)-2 for f in s.f)
    def ob(s, name, origin=(0, 0, 0), parent=None):
        me = bpy.data.meshes.new(name); o = V(origin)
        me.from_pydata([p-o for p in s.v], [], s.f)
        for m in s.mats: me.materials.append(k.mat(m))
        me.polygons.foreach_set("material_index", s.mi)
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
        for f in bm.faces: f.smooth = True
        for e in bm.edges:
            lf = e.link_faces; e.smooth = not (len(lf) == 2 and e.calc_face_angle(0) > R(min(s.sm[lf[0].index], s.sm[lf[1].index])))
        bm.to_mesh(me); bm.free()
        at = me.attributes.new("gcap", 'FLOAT', 'POINT'); at.data.foreach_set("value", s.g)
        ob = bpy.data.objects.new(name, me); ob.location = o; bpy.context.scene.collection.objects.link(ob)
        if parent: k.attach(ob, parent)
        ob["keep_flat"] = True                                # smoothing already done per part
        return ob

# kit.bake_ao derives edge wear from dihedral angles, which paints whole faces of sharp boxes as "worn": cap it there.
_kit_bake = k.bake_ao
def _bake(obs, **kw):
    _kit_bake(obs, **kw)
    for o in obs:
        at = o.data.attributes.get("gcap"); col = o.data.color_attributes.get("Color")
        if at and col:
            cap = [d.value for d in at.data]
            for i, c in enumerate(cap):
                q = col.data[i].color
                if q[1] > c: col.data[i].color = (q[0], c, q[2], 1.0)
        if at: o.data.attributes.remove(o.data.attributes["gcap"])
k.bake_ao = _bake

def _lines(a0, a1, cuts, cell):
    L = sorted({round(x, 5) for x in (a0, a1, *cuts) if a0-1e-6 <= x <= a1+1e-6}); out = [L[0]]
    for p, q in zip(L, L[1:]):
        n = max(1, math.ceil((q-p)/cell - 0.2))
        out += [p+(q-p)*i/n for i in range(1, n+1)]
    return out

# openings for Build.wall(); positions `a` are absolute along the wall axis, heights relative to the wall's floor
def DOOR(a, w=1.2, h=2.2, style="steel", swing="in", **kw): return dict(kind="door", a=a, w=w, h=h, style=style, swing=swing, **kw)
def GAP(a, w=1.3, h=2.25, z=0.0, **kw): return dict(kind="gap", a=a, w=w, h=h, z=z, **kw)
def WIN(a, w=1.2, z0=0.92, z1=2.2, **kw): return dict(kind="win", a=a, w=w, z0=z0, z1=z1, **kw)

class Build:
    def __init__(s, name, seg=1):
        k.reset(); s.name = name; s.root = k.empty(name); s.v = MB(); s.c = {}; s.M = Matrix.Identity(4); s.seg = seg
        s.n = {}; s.nodes = []; s.links = set(); s.nocol = False; s.doors = []; s.wins = []; s.poss = []; s.vis = [s.v]
        s.rnd = random.Random(sum(ord(c)*(i+3) for i, c in enumerate(name)))
        s.slides = []

    # ------------------------------------------------------------------ frames
    @contextmanager
    def at(s, x=0, y=0, z=0, rz=0, rx=0, ry=0, sc=None):
        old = s.M; s.M = old @ T(x, y, z, rz, rx, ry)
        if sc is not None: s.M = s.M @ Matrix.Diagonal((sc, sc, sc, 1) if isinstance(sc, (int, float)) else (*sc, 1))
        try: yield s
        finally: s.M = old
    def face(s, x, y, out='+y', z=0): return s.at(x, y, z, FACE[out])
    @contextmanager
    def mat4(s, M):
        old = s.M; s.M = old @ M
        try: yield s
        finally: s.M = old
    @contextmanager
    def node(s, name, origin=(0, 0, 0), parent=None):
        """Everything modelled inside becomes a separate mesh node whose pivot is `origin` (local coordinates)."""
        old, on = s.v, s.nocol; s.v = MB(); s.nocol = True; s.vis.append(s.v); o = s.M @ V(origin)
        try: yield s
        finally:
            mb = s.v; s.v, s.nocol = old, on
            ob = mb.ob(name, o, parent or s.root); ob["keep"] = True; s.last = ob
    @contextmanager
    def segs(s, n):
        old = s.seg; s.seg = n
        try: yield s
        finally: s.seg = old
    def col(s, cls):
        assert cls in k.SOLID, cls
        return MB() if s.nocol else s.c.setdefault(cls, MB())

    # ------------------------------------------------------------------ primitives
    def box(s, size, loc=(0, 0, 0), mat="concrete", bev=0.0, cls=None, rot=None, taper=None, seg=None, sm=38):
        """Box centred on loc. rot = degrees XYZ. taper = scale of the top face."""
        sg = s.seg if seg is None else seg
        vs, fs = _rbox(size, bev if sg else 0, sg); M = s.M @ (T(*loc, rx=rot[0], ry=rot[1], rz=rot[2]) if rot else Matrix.Translation(loc))
        tp = (lambda q: [V((p.x*taper[0], p.y*taper[1], p.z)) if p.z > 0 else p for p in q]) if taper else (lambda q: q)
        s.v.add(tp(vs), fs, mat, M, True, sm, 1.0 if (sg >= 2 and bev > 0) else 0.3)
        if cls: a, b = _rbox(size, 0, 0); s.col(cls).add(tp(a), b, None, M)
    def bx(s, x0, x1, y0, y1, z0, z1, mat="concrete", bev=0.0, cls=None, seg=None, taper=None):
        s.box((x1-x0, y1-y0, z1-z0), ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2), mat, bev, cls, None, taper, seg)
    def cbox(s, size, loc, cls, rot=None):
        """Collision only."""
        a, b = _rbox(size, 0, 0); s.col(cls).add(a, b, None, s.M @ (T(*loc, rx=rot[0], ry=rot[1], rz=rot[2]) if rot else Matrix.Translation(loc)))
    def cbx(s, x0, x1, y0, y1, z0, z1, cls): s.cbox((x1-x0, y1-y0, z1-z0), ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2), cls)
    def _bm(s, a, b, up):
        a, b = V(a), V(b); d = (b-a); L = d.length; d.normalize(); up = V(up)
        if abs(d.dot(up)) > 0.98: up = V((0, 1, 0)) if abs(d.y) < 0.9 else V((1, 0, 0))
        x = d.cross(up).normalized(); z = x.cross(d).normalized()
        M = Matrix((x, d, z)).transposed().to_4x4(); M.translation = (a+b)/2; return M, L
    def beam(s, a, b, w, h, mat="wood", bev=0.0, cls=None, up=(0, 0, 1), seg=None, ext=0.0, taper=None):
        """Rectangular bar from a to b; w across, h along `up`."""
        M, L = s._bm(a, b, up)
        with s.mat4(M): s.box((w, L+2*ext, h), (0, 0, 0), mat, bev, cls, seg=seg)
    def cbeam(s, a, b, w, h, cls, up=(0, 0, 1), ext=0.0):
        M, L = s._bm(a, b, up)
        with s.mat4(M): s.cbox((w, L+2*ext, h), (0, 0, 0), cls)
    def rod(s, a, b, r, mat="metal_worn", seg=8, r2=None, cap=True, cls=None, cseg=4, g=0.3):
        a, b = V(a), V(b); M, L = s._bm(a, b, (0, 0, 1)); r2 = r if r2 is None else r2
        if s.seg == 0 and seg > 5: seg = max(5, round(seg*0.72))
        def mk(n, f=1.0):
            vs = [V((r*f*math.cos(2*math.pi*(i+.5)/n), -L/2, r*f*math.sin(2*math.pi*(i+.5)/n))) for i in range(n)]
            vs += [V((r2*f*math.cos(2*math.pi*(i+.5)/n), L/2, r2*f*math.sin(2*math.pi*(i+.5)/n))) for i in range(n)]
            return vs, [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
        vs, fs = mk(seg)
        if cap: fs = fs+[tuple(range(seg-1, -1, -1)), tuple(range(seg, 2*seg))]
        s.v.add(vs, fs, mat, s.M @ M, True, max(38, 360/seg+2), g)
        if cls:
            vs, fs = mk(cseg, 1.1); s.col(cls).add(vs, fs+[tuple(range(cseg-1, -1, -1)), tuple(range(cseg, 2*cseg))], None, s.M @ M)
    def cyl(s, r, h, loc=(0, 0, 0), mat="metal_worn", seg=16, axis='z', r2=None, cls=None, cseg=8, bev=0.0, g=0.3):
        """Cylinder centred on loc; bev adds a rounded rim."""
        d = V({'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}[axis])*h/2; c = V(loc)
        if bev <= 0: s.rod(c-d, c+d, r, mat, seg, r2, True, None, g=g)
        else:
            q = r if r2 is None else r2
            s.lathe([(0, -h/2), (r-bev, -h/2), (r-bev*.3, -h/2+bev*.3), (r, -h/2+bev), (q, h/2-bev), (q-bev*.3, h/2-bev*.3), (q-bev, h/2), (0, h/2)], loc, axis, mat, seg, g=1.0)
        if cls: s.crod(c-d, c+d, r, cls, cseg, r2)
    def crod(s, a, b, r, cls, n=8, r2=None):
        M, L = s._bm(a, b, (0, 0, 1)); r2 = r if r2 is None else r2
        vs = [V((q*math.cos(2*math.pi*(i+.5)/n), y, q*math.sin(2*math.pi*(i+.5)/n))) for q, y in ((r, -L/2), (r2, L/2)) for i in range(n)]
        s.col(cls).add(vs, [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]+[tuple(range(n-1, -1, -1)), tuple(range(n, 2*n))], None, s.M @ M)
    def lathe(s, prof, loc=(0, 0, 0), axis='z', mat="metal_worn", seg=16, ring=False, g=0.3, sm=40, phase=0.0, rot=None, mats=None):
        """Revolve [(r, h)]; r = 0 closes the end. ring=True: the profile itself is a closed loop (hollow part).
        mats = one material per profile segment."""
        if s.seg == 0 and seg > 8: seg = max(8, round(seg*0.66))
        vs = []; rings = []
        for r, h in prof:
            if r <= 1e-6: rings.append([len(vs)]); vs.append(V((0, 0, h)))
            else:
                rings.append([len(vs)+i for i in range(seg)])
                vs += [V((r*math.cos(2*math.pi*(i+phase)/seg), r*math.sin(2*math.pi*(i+phase)/seg), h)) for i in range(seg)]
        fs = []; mm = []; prs = list(zip(rings, rings[1:]))+([(rings[-1], rings[0])] if ring else [])
        for q, (a, b) in enumerate(prs):
            for i in range(seg):
                j = (i+1) % seg
                if len(a) == 1 and len(b) == 1: continue
                if len(a) == 1: fs.append((a[0], b[j], b[i]))
                elif len(b) == 1: fs.append((a[i], a[j], b[0]))
                else: fs.append((a[i], a[j], b[j], b[i]))
                mm.append(mats[q] if mats else mat)
        A = {'z': (0, 0, 0), 'x': (0, 90, 0), 'y': (-90, 0, 0)}[axis]
        M = s.M @ (T(*loc, rx=rot[0], ry=rot[1], rz=rot[2]) if rot else Matrix.Translation(loc)) @ T(rx=A[0], ry=A[1])
        s.v.add(vs, fs, mm, M, True, max(sm, 360/seg+2), g)
    def tube(s, ro, ri, h, loc=(0, 0, 0), mat="metal_worn", seg=16, axis='z', g=0.3):
        s.lathe([(ri, -h/2), (ro, -h/2), (ro, h/2), (ri, h/2)], loc, axis, mat, seg, True, g)
    def ell(s, rad, loc=(0, 0, 0), mat="sandbag", seg=12, rings=8, rot=None, half=False):
        """Ellipsoid (half: only z >= 0, closed below)."""
        P = []; n0 = 0 if not half else rings//2
        for i in range(n0, rings+1): a = -math.pi/2+math.pi*i/rings; P.append((max(0.0, math.cos(a)), math.sin(a)))
        if half: P = [(0, 0)]+P
        else: P[0] = (0, -1)
        P[-1] = (0, 1); old = s.M; s.M = s.M @ (T(*loc, rx=rot[0], ry=rot[1], rz=rot[2]) if rot else Matrix.Translation(loc)) @ Matrix.Diagonal((*rad, 1))
        s.lathe(P, (0, 0, 0), 'z', mat, seg, sm=88 if half else 179); s.M = old
    def extr(s, pts, axis, a0, a1, mat="concrete", cls=None, sm=38, bev=0.0):
        """Extrude a polygon along an axis: 'x' takes (y, z) points, 'y' (x, z), 'z' (x, y)."""
        f3 = {'x': lambda p, a: V((a, p[0], p[1])), 'y': lambda p, a: V((p[0], a, p[1])), 'z': lambda p, a: V((p[0], p[1], a))}[axis]
        n = len(pts); vs = [f3(p, a0) for p in pts]+[f3(p, a1) for p in pts]
        fs = [tuple(range(n)), tuple(range(2*n-1, n-1, -1))]+[(i, n+i, n+(i+1) % n, (i+1) % n) for i in range(n)]
        if bev > 0 and s.seg:
            bm = bmesh.new(); bv = [bm.verts.new(p) for p in vs]
            for f in fs: bm.faces.new([bv[i] for i in f])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces); k._bevel(bm, bev, s.seg, 20); bm.verts.index_update()
            s.v.add([v.co.copy() for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces], mat, s.M, True, sm, 1.0 if s.seg > 1 else 0.3); bm.free()
        else: s.v.add(vs, fs, mat, s.M, True, sm)
        if cls: s.col(cls).add(vs, fs, None, s.M)
    def cextr(s, pts, axis, a0, a1, cls):
        v = s.v; s.v = MB(); s.extr(pts, axis, a0, a1, "concrete", cls); s.v = v
    def pipe(s, pts, r, mat="metal_worn", seg=6, closed=False, cls=None, g=0.3):
        P = [V(p) for p in pts]; n = len(P); rs = r if isinstance(r, (list, tuple)) else [r]*n; vs = []; fs = []
        if closed:
            Q = [P[-1]]+P+[P[0]]; fr = k._frames(Q)[1:-1]
        else: fr = k._frames(P)
        for (p, a, u), q in zip(fr, rs): vs += [p+(a*math.cos(2*math.pi*(j+.5)/seg)+u*math.sin(2*math.pi*(j+.5)/seg))*q for j in range(seg)]
        for i in range(n if closed else n-1):
            i2 = (i+1) % n; sh = 0
            if closed and i2 == 0:                              # frames may not close up: pick the best matching offset
                sh = min(range(seg), key=lambda q: sum((vs[i*seg+j]-vs[(j+q) % seg]).length for j in range(seg)))
            fs += [(i*seg+j, i*seg+(j+1) % seg, i2*seg+(j+1+sh) % seg, i2*seg+(j+sh) % seg) for j in range(seg)]
        if not closed: fs += [tuple(range(seg-1, -1, -1)), tuple(range((n-1)*seg, n*seg))]
        s.v.add(vs, fs, mat, s.M, True, max(50, 360/seg+2), g)
        if cls:
            for a, b in zip(P, P[1:]+([P[0]] if closed else [])): s.crod(a, b, max(rs)*1.1, cls, 4)
    def surf(s, fn, nu, nv, mat="canvas", both=True, sm=60, wrap=False, cls=None, thick=0.0):
        """Parametric sheet fn(u, v), 0..1. both: visible from both sides; thick > 0: solid sheet."""
        n = nu if wrap else nu+1; P = [V(fn(i/nu, j/nv)) for i in range(n) for j in range(nv+1)]
        q = [(i*(nv+1)+j, ((i+1) % n)*(nv+1)+j, ((i+1) % n)*(nv+1)+j+1, i*(nv+1)+j+1) for i in range(nu) for j in range(nv)]
        if callable(mat): mm = [mat((i+.5)/nu, (j+.5)/nv) for i in range(nu) for j in range(nv)]
        else: mm = [mat]*len(q)
        q2 = [(f, m) for f, m in zip(q, mm) if m]; q = [f for f, m in q2]; mm = [m for f, m in q2]
        if thick > 0:
            N = [V() for _ in P]
            for f in q:
                nn = (P[f[1]]-P[f[0]]).cross(P[f[3]]-P[f[0]])+(P[f[3]]-P[f[2]]).cross(P[f[1]]-P[f[2]])
                for i in f: N[i] += nn
            B = [p-(m.normalized() if m.length > 0 else V((0, 0, 1)))*thick for p, m in zip(P, N)]; m0 = len(P); fs = list(q)+[tuple(m0+i for i in reversed(f)) for f in q]; ed = {}
            for f in q:
                for a, b in zip(f, f[1:]+f[:1]): ed[(a, b)] = 1
            side = [(b, a, m0+a, m0+b) for a, b in ed if (b, a) not in ed]
            s.v.add(P+B, fs+side, mm+mm+[mm[0]]*len(side), s.M, False, sm)
            if cls: s.col(cls).add(P+B, fs+side, None, s.M, False)
            return
        s.v.add(P, q, mm, s.M, False, sm)
        if both: s.v.add(P, [tuple(reversed(f)) for f in q], mm, s.M, False, sm)
        if cls: s.col(cls).add(P, q, None, s.M, False)
    def poly(s, pts, mat, both=False):
        """Flat polygon, visible from the side where the points run counter-clockwise."""
        f = tuple(range(len(pts))); s.v.add(pts, [f], mat, s.M, False)
        if both: s.v.add(pts, [tuple(reversed(f))], mat, s.M, False)
    def faces(s, qs, mat=None, cls=None, sm=38, g=0.3):
        """List of (points, outward direction[, material]): winding is fixed per face, equal corners are shared."""
        ix = {}; vs = []; fs = []; mm = []
        for q in qs:
            pts, n = [V(p) for p in q[0]], V(q[1]); P = [p for i, p in enumerate(pts) if (p-pts[i-1]).length > 1e-5]
            if len(P) < 3: continue
            a = V(); [a.__iadd__(P[i].cross(P[(i+1) % len(P)])) for i in range(len(P))]
            if a.dot(n) < 0: P.reverse()
            f = []
            for p in P:
                kk = (round(p.x, 4), round(p.y, 4), round(p.z, 4))
                if kk not in ix: ix[kk] = len(vs); vs.append(p)
                f.append(ix[kk])
            fs.append(tuple(f)); mm.append(q[2] if len(q) > 2 else mat)
        if mm and mm[0] is not None: s.v.add(vs, fs, mm, s.M, False, sm, g)
        if cls: s.col(cls).add(vs, fs, None, s.M, False)
    def clip_wall(s, y0, y1, xs, zs, top, holes=(), m0="concrete", m1=None, ms=None, cls=None):
        """Wall in the XZ plane (y0 < y1) under a curve top(x). holes = (x0, x1, z0, z1); m0 / m1 = material at y0 / y1."""
        U = sorted({round(x, 4) for x in list(xs)+[h[i] for h in holes for i in (0, 1)]}); Z = sorted({round(z, 4) for z in list(zs)+[h[i] for h in holes for i in (2, 3)]}); nu, nz = len(U)-1, len(Z); m1 = m1 or m0; ms = ms or m0
        zz = lambda i, j: top(U[i]) if j >= nz else min(Z[j], top(U[i]))
        hole = lambda i, j: any(h[0] < (U[i]+U[i+1])/2 < h[1] and h[2] < (Z[j]+(Z[j+1] if j+1 < nz else Z[j]+50))/2 < h[3] for h in holes)
        qs = []
        for i in range(nu):
            for j in range(nz):
                P = [(U[i], zz(i, j)), (U[i+1], zz(i+1, j)), (U[i+1], zz(i+1, j+1)), (U[i], zz(i, j+1))]
                if not hole(i, j):
                    qs += [([(x, y0, z) for x, z in P], (0, -1, 0), m0), ([(x, y1, z) for x, z in P], (0, 1, 0), m1)]; continue
                for (a, c, n, i2, j2) in ((P[0], P[1], (0, 0, 1), i, j-1), (P[1], P[2], (-1, 0, 0), i+1, j), (P[2], P[3], (0, 0, -1), i, j+1), (P[3], P[0], (1, 0, 0), i-1, j)):
                    if j2 < 0 or i2 < 0 or i2 >= nu or hole(i2, j2): continue
                    qs.append(([(a[0], y0, a[1]), (c[0], y0, c[1]), (c[0], y1, c[1]), (a[0], y1, a[1])], n, ms))
        s.faces(qs, m0, cls)
    def take(s, ob, cls=None, sm=None, g=1.0):
        """Absorb an object made with the kit's builders (its material names are kept)."""
        bpy.context.view_layer.update(); W = ob.matrix_world; me = ob.data; mats = [m.name for m in me.materials] or ["concrete"]
        vs = [W @ v.co for v in me.vertices]; fs = [tuple(p.vertices) for p in me.polygons]
        s.v.add(vs, fs, [mats[min(p.material_index, len(mats)-1)] for p in me.polygons], s.M, True, sm or 38, g)
        if cls: s.col(cls).add(vs, fs, None, s.M)
        bpy.data.objects.remove(ob, do_unlink=True)

    # ------------------------------------------------------------------ walls, floors, roofs
    def panel(s, ax, u, v, w, holes=(), m0="concrete", m1=None, ms=None, cell=1.4, cls=None, edges="lrbt", us=(), vs=(), mf=None, skip0=False):
        """Slab with rectangular holes as one clean manifold. ax = e.g. 'xzy': u runs along x, v along z, thickness along y.
        m0/m1 = material of the low/high side of w, ms = reveals and rims. edges: which outer rims to close (l r b t).
        mf(side, u, v) may return another material for a face."""
        m1 = m1 or m0; ms = ms or m0; ai = ['xyz'.index(c) for c in ax]; ev = sum(1 for i in range(3) for j in range(i) if ai[j] > ai[i]) % 2 == 0
        def build(mb, cell, us, vs, vis):
            U = _lines(u[0], u[1], [c for h in holes for c in h[:2]]+list(us), cell); W = _lines(v[0], v[1], [c for h in holes for c in h[2:4]]+list(vs), cell)
            nu, nv = len(U)-1, len(W)-1
            sol = [[not any(h[0] < (U[i]+U[i+1])/2 < h[1] and h[2] < (W[j]+W[j+1])/2 < h[3] for h in holes) for j in range(nv)] for i in range(nu)]
            P = []; ix = {}; F = []; mm = []
            def p(i, j, e):
                if (i, j, e) not in ix:
                    c = [0, 0, 0]; c[ai[0]] = U[i]; c[ai[1]] = W[j]; c[ai[2]] = w[e]; ix[(i, j, e)] = len(P); P.append(V(c))
                return ix[(i, j, e)]
            def side(a, b, axis, sg):
                q = [p(*a, 0), p(*b, 0), p(*b, 1), p(*a, 1)]; n = (P[q[1]]-P[q[0]]).cross(P[q[2]]-P[q[0]])
                F.append(tuple(q) if n[ai[axis]]*sg > 0 else tuple(reversed(q))); mm.append(ms)
            for i in range(nu):
                for j in range(nv):
                    if not sol[i][j]: continue
                    for e in ((1,) if (vis and skip0) else (0, 1)):
                        q = (p(i, j, e), p(i+1, j, e), p(i+1, j+1, e), p(i, j+1, e)); m = (m0, m1)[e]
                        if mf: m = mf(e, (U[i]+U[i+1])/2, (W[j]+W[j+1])/2) or m
                        F.append(q if (e == 1) == ev else tuple(reversed(q))); mm.append(m)
                    if (i == 0 and 'l' in edges) or (i > 0 and not sol[i-1][j]): side((i, j), (i, j+1), 0, -1)
                    if (i == nu-1 and 'r' in edges) or (i < nu-1 and not sol[i+1][j]): side((i+1, j), (i+1, j+1), 0, 1)
                    if (j == 0 and 'b' in edges) or (j > 0 and not sol[i][j-1]): side((i, j), (i+1, j), 1, -1)
                    if (j == nv-1 and 't' in edges) or (j < nv-1 and not sol[i][j+1]): side((i, j+1), (i+1, j+1), 1, 1)
            mb.add(P, F, mm if vis else None, s.M, False)
        build(s.v, cell, us, vs, True)
        if cls: build(s.col(cls), 1e9, (), (), False)
    def slab(s, x0, x1, y0, y1, z0, z1, top="concrete", bot=None, side=None, holes=(), cell=1.4, cls="concrete", edges="lrbt", mf=None, us=(), vs=()):
        s.panel('xyz', (x0, x1), (y0, y1), (z0, z1), holes, bot or top, top, side or top, cell, cls, edges, us, vs, mf, z0 < -1.0)
    def wall(s, axis, a0, a1, c, t, z0, z1, ops=(), mo="plaster", mi=None, out='+y', cls="concrete", cell=2.0, edges="lr", ms=None, dado=None, base=None, frame=None, vs=(), us=()):
        """Wall along x or y centred on c, thickness t, floor at z0. `out` names the outside. mo/mi = outer/inner material.
        dado = (height, material) for the lower inside, base = the same outside. ops = DOOR / WIN / GAP list: holes are cut and
        leaves, frames, glass, sills and win_ markers placed."""
        mi = mi or mo; hs = []
        for o in ops:
            if o["kind"] == "door": f = o.get("fr", 0.05); hs.append((o["a"]-o["w"]/2-f, o["a"]+o["w"]/2+f, z0-1, z0+o["h"]+f))
            elif o["kind"] == "win": hs.append((o["a"]-o["w"]/2, o["a"]+o["w"]/2, z0+o["z0"], z0+o["z1"]))
            else: hs.append((o["a"]-o["w"]/2, o["a"]+o["w"]/2, z0-1 if o["z"] <= 0 else z0+o["z"], z0+o["z"]+o["h"]))
        hs = [(h[0], h[1], max(h[2], z0), h[3]) for h in hs]; hi = out[0] == '+'
        def mf(e, u, v):
            outer = (e == 1) == hi
            if not outer and dado and v < z0+dado[0]: return dado[1]
            if outer and base and v < z0+base[0]: return base[1]
            return mo if outer else mi
        zz = list(vs)+[z0+q[0] for q in (dado, base) if q]
        s.panel('xzy' if axis == 'x' else 'yzx', (a0, a1), (z0, z1), (c-t/2, c+t/2), hs, mo, mo, ms or mo, cell, cls, edges, us, zz, mf)
        for o in ops:
            x, y = (o["a"], c) if axis == 'x' else (c, o["a"])
            with s.face(x, y, out, z0):
                if z0 > 1.0 and (o["kind"] == "door" or (o["kind"] == "gap" and o["z"] <= 0)): s.box((o["w"]+0.1, t, 0.14), (0, 0, -0.073), ms or mo, 0, cls)      # sill between the floors
                if o["kind"] == "door": s.door(o["w"], o["h"], t, **{q: o[q] for q in o if q not in ("kind", "a", "w", "h")})
                elif o["kind"] == "win": s.window(o["w"], o["z0"], o["z1"], t, **{q: o[q] for q in o if q not in ("kind", "a", "w", "z0", "z1")})
                elif o.get("trim"): s.trim(o["w"], o["z"]+o["h"], t, o["trim"], o["z"])
    def trim(s, w, h, t, mat="wood", z=0.0, fw=0.07, d=0.02):
        for x in (-1, 1): s.bx(x*w/2-fw*(x < 0)-0.0, x*w/2+fw*(x > 0), -t/2-d, t/2+d, z, h+fw, mat, 0.008)
        s.bx(-w/2, w/2, -t/2-d, t/2+d, h, h+fw, mat, 0.008)

    # ------------------------------------------------------------------ doors (local frame: +Y = outside, floor at z 0)
    def num(s, kind): s.n[kind] = s.n.get(kind, 0)+1; return s.n[kind]
    def door(s, w, h, t, style="steel", swing="in", fr=0.05, frame="metal_worn", name=None, mat=None, td=0.055, **kw):
        """Leaf w x h in a wall of thickness t. The game turns leaves +95 deg about +Z, which fixes the hinge side."""
        if frame:
            for x in (-1, 1): s.box((fr, t+0.04, h+fr), (x*(w/2+fr/2), 0, (h+fr)/2), frame, 0.008)
            s.box((w, t+0.04, fr), (0, 0, h+fr/2), frame, 0.008)
        assert not any(d[0] == name for d in s.doors), f"{name} used twice"
        o = 1 if swing == "out" else -1                       # opening direction; leaf runs along rot(o, -90)
        piv = (-o*w/2, o*t/2, 0.0); name = name or f"door_{s.num('door')}"
        with s.node(name, piv):
            with s.mat4(T(*piv) @ Matrix(((o, 0, 0, 0), (0, -o, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))):
                LEAF[style](s, w-0.012, h-0.012, td, mat, **kw)
        s.doors.append((name, s.M @ V(piv), w, h)); s.last_door = s.last
    def door2(s, w, h, t, style="steel", swing="out", fr=0.06, frame="metal_worn", names=None, mat=None, td=0.055, **kw):
        """Double door, total width w. The right leaf is a mirror image: it swings the other way round (the game turns every leaf away
        from whoever opens it)."""
        if frame:
            for x in (-1, 1): s.box((fr, t+0.04, h+fr), (x*(w/2+fr/2), 0, (h+fr)/2), frame, 0.008)
            s.box((w, t+0.04, fr), (0, 0, h+fr/2), frame, 0.008)
        o = 1 if swing == "out" else -1; names = names or [f"door_{s.num('door')}" for _ in (0, 1)]
        for nm, sx in zip(names, (-o, o)):
            piv = (sx*w/2, o*t/2, 0.0)
            with s.node(nm, piv):
                with s.mat4(T(*piv) @ Matrix(((-sx, 0, 0, 0), (0, -o, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))): LEAF[style](s, w/2-0.008, h-0.012, td, mat, **kw)
            s.doors.append((nm, s.M @ V(piv), w/2, h, 1 if sx == -o else -1))
    def window(s, w, z0, z1, t, frame="white", mull=1, trans=0, bars=False, glass=True, win=True, sill="concrete", fw=0.055, ybias=0.25, barmat="metal_dark", shutter=None, wd=0.6):
        """Frame, glass_N pane, sills, optional security bars and the win_N marker (0.6 m inside, facing out)."""
        y = t*ybias; d = 0.07
        if frame:
            for x in (-1, 1): s.box((fw, d, z1-z0), (x*(w/2-fw/2), y, (z0+z1)/2), frame, 0.0)
            for z in (z0+fw/2, z1-fw/2): s.box((w-2*fw, d, fw), (0, y, z), frame, 0.0)
            for i in range(mull): s.box((fw*0.8, d*0.9, z1-z0-2*fw), (-w/2+w*(i+1)/(mull+1), y, (z0+z1)/2), frame, 0.0)
            for i in range(trans): s.box((w-2*fw, d*0.85, fw*0.7), (0, y, z0+(z1-z0)*(0.68 if trans == 1 else (i+1)/(trans+1))), frame, 0.0)
        if glass:
            with s.node(f"glass_{s.num('glass')}", (0, y, (z0+z1)/2)): s.box((w-fw, 0.014, z1-z0-fw), (0, y, (z0+z1)/2), "glass")
        if sill:
            s.box((w+0.14, 0.14, 0.05), (0, t/2+0.02, z0-0.02), sill, 0.012 if s.seg > 1 else 0, rot=(-6, 0, 0)); s.box((w+0.08, t*0.5+0.06, 0.035), (0, -t*0.25-0.02, z0-0.012), sill if sill != "concrete" else "wood_light", 0.0)
        if bars:
            n = max(2, 2*round(w/0.3)); yb = t/2-0.05      # even count: a gap in the middle to shoot through
            for i in range(n): x = -w/2+w*(i+.5)/n; s.rod((x, yb, z0), (x, yb, z1), 0.013, barmat, 6, cap=False, cls="metal")
            for z in (z0+(z1-z0)*0.22, z0+(z1-z0)*0.78): s.box((w, 0.012, 0.045), (0, yb, z), barmat, 0, "metal")
        if shutter:
            for x in (-1, 1):
                s.box((w*0.48, 0.035, z1-z0+0.04), (x*(w*0.74+0.03), t/2+0.03, (z0+z1)/2), shutter, 0.008)
                for z in (0.22, 0.78): s.box((w*0.40, 0.02, 0.07), (x*(w*0.74+0.03), t/2+0.055, z0+(z1-z0)*z), shutter, 0.0)
        if win: s.mark("win", 0, -t/2-wd, 0)

    # ------------------------------------------------------------------ stairs (local frame: +Y = uphill, y 0 = first riser)
    def stairs(s, h, w, going=0.28, rise=0.18, mat="concrete", cls="concrete", under="solid", th=0.16, rail="", railmat="metal_worn", nose=None, n=None):
        """Flight rising by h (visual steps + a smooth ramp to walk on). Returns the y of the top edge (= start of the upper floor)."""
        n = n or max(2, math.ceil(h/rise-0.02)); r = h/n; L = (n-1)*going
        if under == "solid" or under == "slab":
            P = [(0, 0)]
            for i in range(n): P += [(i*going, (i+1)*r), ((i+1)*going if i < n-1 else L, (i+1)*r)]
            P = P[:-1]
            if under == "slab": P += [(L, h-r-th), (going*0.9, 0)] if h > 0.5 else [(L, 0)]
            else: P += [(L, 0)]
            s.extr(P, 'x', -w/2, w/2, mat)
        else:                                                    # open treads on stringers
            for i in range(n-1): s.box((w-0.06, going+0.03, 0.045), (0, (i+.5)*going, (i+1)*r-0.0225), mat, 0.008)
            for x in (-1, 1): s.beam((x*(w/2-0.02), -going*0.3, r*0.35), (x*(w/2-0.02), L, h-r*0.4), 0.06, 0.24, under, 0.01)
        if nose:
            for i in range(n-1): s.box((w-0.04, 0.045, 0.012), (0, i*going+0.022, (i+1)*r+0.002), nose)
        s.cextr([(-going, -0.01), (-going, 0.0), (L, h), (L, h-0.22), (0.05, -0.01)], 'x', -w/2, w/2, cls)
        for c in rail:
            x = (-1 if c == 'l' else 1)*(w/2-0.03); s.rail((x, 0, r), (x, L, h), mat=railmat)
        return L
    def winding(s, c, ring, z0, z1, nfl, start=0, going=0.26, mat="concrete", cls="concrete", under="slab", th=0.16, rails="", railmat="metal_worn", nose=None, post=None):
        """Square stair winding counter-clockwise around a core of half size c (0: open), `ring` wide, nfl flights.
        Corners 0 = NW, 1 = SW, 2 = SE, 3 = NE; flight i runs from corner (start+i) to the next. rails: 'i' inner, 'o' outer.
        Returns the landing centres [(x, y, z)], bottom and top included (the top landing is left to the caller's floor)."""
        m = c+ring/2; C = [(-m, m), (-m, -m), (m, -m), (m, m)]; D = ['-y', '+x', '+y', '-x']; h = (z1-z0)/nfl; n = round(2*c/going)+1; out = [(*C[start % 4], z0)]
        for i in range(nfl):
            k0 = (start+i) % 4; za = z0+h*i; d = D[k0]; x, y = {'-y': (-m, c), '+x': (-c, -m), '+y': (m, -c), '-x': (c, m)}[d]
            with s.face(x, y, d, za): s.stairs(h, ring, 2*c/(n-1), mat=mat, cls=cls, under=under, th=th, n=n, rail=("l" if 'i' in rails else "")+("r" if 'o' in rails else ""), railmat=railmat, nose=nose)
            q = C[(k0+1) % 4]; out.append((*q, za+h))
            if i < nfl-1:
                s.slab(q[0]-ring/2, q[0]+ring/2, q[1]-ring/2, q[1]+ring/2, za+h-th, za+h, mat, cls=cls)
        return out
    def stripes(s, x0, x1, z0, z1, y, a="yellow", bg="black", pitch=0.36, lean=1.0, face=1, d=0.004):
        """Hazard band in the XZ plane facing local +Y (face=1) or -Y."""
        H = z1-z0; s.poly([(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)][::face], bg) if bg else None; x = x0-H*abs(lean); yy = y+face*d
        while x < x1:
            P = [(x, z0), (x+pitch/2, z0), (x+pitch/2+H*lean, z1), (x+H*lean, z1)]
            def clip(P, lim, sg):
                out = []
                for p, q in zip(P, P[1:]+P[:1]):
                    ip, iq = sg*(p[0]-lim) >= -1e-9, sg*(q[0]-lim) >= -1e-9
                    if ip: out.append(p)
                    if ip != iq: t = (lim-p[0])/(q[0]-p[0]); out.append((lim, p[1]+(q[1]-p[1])*t))
                return out
            P = clip(clip(P, x0, 1), x1, -1)
            if len(P) > 2: s.poly([(u, yy, w) for u, w in P][::-face], a)
            x += pitch
    def rail(s, a, b, h=0.98, mat="metal_worn", r=0.022, mid=1, cls="metal", post=1.25, toe=None, ends=(1, 1)):
        """Handrail with posts between two floor points."""
        a, b = V(a), V(b); L = V((b.x-a.x, b.y-a.y, 0)).length; n = max(1, round(L/post)); up = V((0, 0, h))
        for i in range(n+1):
            if (i == 0 and not ends[0]) or (i == n and not ends[1]): continue
            p = a.lerp(b, i/n); s.rod(p-V((0, 0, 0.02)), p+up, r*0.95, mat, 6, cap=False, cls=cls)
        s.rod(a+up, b+up, r*1.2, mat, 7, cls=cls)
        for i in range(mid): s.rod(a+up*(i+1)/(mid+1), b+up*(i+1)/(mid+1), r*0.8, mat, 6, cap=False, cls=cls)
        if toe: s.beam(a+V((0, 0, 0.06)), b+V((0, 0, 0.06)), 0.02, 0.12, toe)
    def apron(s, w, z, d=0.9, out=0.0, mat="concrete", steps=False, cls="concrete", slope=2.3):
        """Door threshold (local frame, +Y = away from the building, y 0 = wall face): flat landing d deep, then a ramp that runs
        on below ground so it still meets uneven terrain."""
        zb = -0.55; L = (z-zb)*slope
        s.extr([(-0.02, zb-0.3), (-0.02, z), (d, z), (d+L, zb), (d+L, zb-0.3)], 'x', -w/2, w/2, mat, cls)

    # ------------------------------------------------------------------ markers and walk graph
    def mark(s, kind, x, y, z=0.0, rz=0.0, name=None, rx=0.0):
        nm = name or f"{kind}_{s.num(kind)}"; M = s.M @ T(x, y, z, rz, rx); e = k.empty(nm, M.translation); e.rotation_euler = M.to_euler()
        e.scale = (1, 1, 1); k.attach(e, s.root)
        if kind == "win": s.wins.append((nm, M.copy()))
        if kind in ("pos", "win"): s.poss.append((nm, M.copy()))
        return e
    def nav(s, x, y, z=0.0, out=False):
        s.nodes.append((s.M @ V((x, y, z)), out)); return len(s.nodes)-1
    def link(s, *ids):
        for a, b in zip(ids, ids[1:]): s.links.add((min(a, b), max(a, b)))

    # ------------------------------------------------------------------ finishing
    def finish(s, folder="structures", required=(), pivots=(), budget=None, ao_dist=1.2, ground=0.0, rays=24, open_ok=(), hw=0.31, verify_nav=True, angle=38):
        if verify_nav: autonodes(s, hw)
        nb = {i: [] for i in range(len(s.nodes))}
        for a, b in s.links: nb[a].append(b); nb[b].append(a)
        for i, (p, o) in enumerate(s.nodes): k.attach(k.empty(f"{'navo' if o else 'nav'}_{i}__"+"_".join(map(str, sorted(nb[i]))), p), s.root)
        if s.v.f: s.v.ob("body", (0, 0, 0), s.root)
        for i, (c, mb) in enumerate(sorted(s.c.items())):
            if mb.f: k.solid(mb.ob("col_proxy_"+c, (0, 0, 0), s.root), c)
        vt = sum(m.tris() for m in s.vis); ct = sum(m.tris() for m in s.c.values())
        bad = verify(s, nb, open_ok, hw) if verify_nav else []
        if budget and vt > budget and not os.environ.get("NOBUDGET"): bad.append(f"{vt} visible tris > budget {budget}")
        if bad: raise SystemExit(f"[{s.name}] CHECK FAILED:\n  - "+"\n  - ".join(bad[:40]))
        real = k.export
        def export(path, **kw):
            for o in list(bpy.data.objects):
                if o.name.startswith("col_proxy_"): bpy.data.objects.remove(o, do_unlink=True)
            k.check(required, pivots); real(path, **kw)
        k.export = export
        try: k.export_structure(os.path.join(ROOT, "assets", "models", folder, s.name+".glb"), ao_dist=ao_dist, ground=ground, rays=rays, angle=angle)
        finally: k.export = real
        print(f"    {s.name}: visible {vt} tris, collision {ct} tris, doors {len(s.doors)}, nav {len(s.nodes)}, markers "+" ".join(f"{a}:{b}" for a, b in s.n.items()))

# ---------------------------------------------------------------------------------------------- verification
def _near_node(b, p):
    """The walk-graph node the game picks for a point (Nav._node_near: no line-of-sight test there)."""
    return min(range(len(b.nodes)), key=lambda j: math.hypot(b.nodes[j][0].x-p.x, b.nodes[j][0].y-p.y)+4*abs(b.nodes[j][0].z-p.z)) if b.nodes else -1
def _tree(b):
    vs = []; fs = []; own = []
    for c, mb in b.c.items():
        if c == "glass": continue
        n = len(vs); vs += mb.v; fs += [tuple(n+i for i in f) for f in mb.f]; own += [c]*len(mb.f)
    return (BVHTree.FromPolygons(vs, fs) if fs else None), own
HEIGHTS = (0.5, 0.62, 0.74, 0.86, 1.0, 1.1, 1.22, 1.34, 1.46, 1.6, 1.7)
def _blocked(tree, a, c, w):
    d = V((c.x-a.x, c.y-a.y, 0)); up = V((0, 0, 1))
    if d.length < 1e-3: return False
    sd = V((-d.y, d.x, 0)).normalized()
    for off in (0, -w, w):
        for h in HEIGHTS:
            p, q = a+sd*off+up*h, c+sd*off+up*h; e = q-p
            if tree.ray_cast(p, e.normalized(), e.length)[0] is not None: return True
    return False
def autonodes(b, hw=0.31):
    """The game sends a blob to a marker through the *nearest* node, so a marker whose nearest node is behind a wall gets a node
    of its own, linked to the closest nodes in straight reach."""
    if not b.nodes: return
    tree, _ = _tree(b)
    if tree is None: return
    for nm, M in b.poss:
        p = M.translation; j = _near_node(b, p)
        if abs(b.nodes[j][0].z-p.z) < 0.6 and not _blocked(tree, b.nodes[j][0], p, 0.25): continue
        ok = [i for i in sorted(range(len(b.nodes)), key=lambda i: (b.nodes[i][0]-p).length) if abs(b.nodes[i][0].z-p.z) < 0.6 and not _blocked(tree, b.nodes[i][0], p, hw)][:2]
        if ok: n = len(b.nodes); b.nodes.append((p.copy(), False)); [b.links.add((i, n)) for i in ok]
def verify(b, nb, open_ok=(), hw=0.31):
    """Walk graph and marker checks against the collision meshes: every link is swept with rays at 11 heights from 0.5 to 1.7 m (centre
    and both shoulders), must have a floor under it without steps > 13 cm, doors must swing free, windows must be shootable."""
    bad = []; vs = []; fs = []; own = []
    for c, mb in b.c.items():
        if c == "glass": continue
        n = len(vs); vs += mb.v; fs += [tuple(n+i for i in f) for f in mb.f]; own += [c]*len(mb.f)
    if not fs: return bad
    tree = BVHTree.FromPolygons(vs, fs); up = V((0, 0, 1))
    def ray(a, c):
        d = c-a; L = d.length
        if L < 1e-6: return None
        h = tree.ray_cast(a, d/L, L); return None if h[0] is None else (own[h[2]], h[0])
    def floor(p, reach=0.9, drop=1.6, outdoor=False):
        h = tree.ray_cast(p+up*reach, -up, reach+drop); z = h[0].z if h[0] is not None else None
        if (outdoor or z is None or abs(p.z) < 0.03) and abs(p.z) < 0.45 and (z is None or z < 0): z = 0.0          # terrain
        return z
    def swept(a, c, w=hw):
        d = V((c.x-a.x, c.y-a.y, 0))
        if d.length < 1e-3: return None
        sd = V((-d.y, d.x, 0)).normalized()
        for off in (0, -w, w):
            for h in HEIGHTS:
                x = ray(a+sd*off+up*h, c+sd*off+up*h)
                if x: return f"{x[0]} at ({x[1].x:.2f}, {x[1].y:.2f}, {x[1].z:.2f}) h={h} off={off:+.2f}"
    f3 = lambda p: f"({p.x:.2f}, {p.y:.2f}, {p.z:.2f})"
    for i, (p, o) in enumerate(b.nodes):
        z = floor(p, outdoor=o)
        if z is None or abs(z-p.z) > 0.12: bad.append(f"nav {i} {f3(p)}: floor is at {z}")
        if not nb[i]: bad.append(f"nav {i} has no links")
    for a, c in sorted(b.links):
        (p, o1), (q, o2) = b.nodes[a], b.nodes[c]; x = swept(p, q)
        if x: bad.append(f"link {a}-{c} {f3(p)} -> {f3(q)} blocked by {x}")
        n = max(2, int((q-p).length/0.1)); last = None
        for i in range(n+1):
            m = p.lerp(q, i/n); z = floor(m, 0.8, 0.8, o1 or o2)
            if z is None: bad.append(f"link {a}-{c}: no floor at {f3(m)}"); break
            if last is not None and abs(z-last) > (q-p).length/n*1.05+0.03: bad.append(f"link {a}-{c}: step of {z-last:+.2f} m at {f3(m)}"); break
            last = z
            hd = tree.ray_cast(V((m.x, m.y, z+0.5)), up, 1.38)
            if hd[0] is not None: bad.append(f"link {a}-{c}: only {hd[3]+0.5:.2f} m headroom at {f3(m)}"); break
    if b.nodes:                                                  # connected, reachable from outside
        seen = {0}; st = [0]
        while st:
            for j in nb[st.pop()]:
                if j not in seen: seen.add(j); st.append(j)
        if len(seen) != len(b.nodes): bad.append(f"nav graph not connected: {sorted(set(nb)-seen)} unreachable from 0")
        if not any(o for _, o in b.nodes): bad.append("no navo_ node")
    for nm, M in b.poss:
        p = M.translation; z = floor(p)
        if z is None or abs(z-p.z) > 0.15: bad.append(f"{nm} {f3(p)}: floor is at {z}")
        for i in range(8):
            d = V((math.cos(i*math.pi/4), math.sin(i*math.pi/4), 0))
            for h in (0.45, 1.0, 1.6):
                x = ray(p+up*h, p+up*h+d*0.29)
                if x: bad.append(f"{nm} {f3(p)}: {x[0]} closer than 0.29 m (h {h}, dir {i*45})"); break
            else: continue
            break
        if tree.ray_cast(p+up*0.5, up, 1.4)[0] is not None: bad.append(f"{nm}: no headroom")
        if b.nodes and nm not in open_ok:
            j = _near_node(b, p)
            if abs(b.nodes[j][0].z-p.z) >= 0.6 or swept(b.nodes[j][0], p, 0.25): bad.append(f"{nm} {f3(p)}: no nav node in straight reach (nearest is {j})")
    for nm, M in b.wins:
        p = M.translation; d = (M.to_3x3() @ V((0, 1, 0))).normalized()
        if all(ray(p+up*h, p+up*h+d*3.0) for h in (1.25, 1.35, 1.45, 1.55)) and nm not in open_ok: bad.append(f"{nm} {f3(p)}: cannot shoot out (standing)")
    for nm, piv, w, h, *sg in b.doors:                           # sweep of the leaf, 12..95 deg
        sg = sg[0] if sg else 1
        ob = bpy.data.objects[nm]; far = max((V((v.co.x, v.co.y, 0)) for v in ob.data.vertices), key=lambda c: c.length); d0 = far.normalized(); q = None
        for a in range(12, 96, 8):
            d = Matrix.Rotation(R(a)*sg, 3, 'Z') @ d0
            for hh in (0.35, h*0.5, h-0.25):
                q = q or ray(piv+up*hh+d*0.12, piv+up*hh+d*(w-0.03))
        if q and nm not in open_ok: bad.append(f"{nm} {f3(piv)} swings into {q[0]} at {f3(q[1])}")
        q = None                                                 # the game may also swing it the other way: note only
        for a in range(30, 96, 8):
            d = Matrix.Rotation(R(-a)*sg, 3, 'Z') @ d0; q = q or ray(piv+d0*0.16+up*0.5+d*0.1, piv+d0*0.16+up*0.5+d*(w-0.1)) or ray(piv+d0*0.16+up*1.2+d*0.1, piv+d0*0.16+up*1.2+d*(w-0.1))
        if q: print(f"    note: {nm} meets {q[0]} at {f3(q[1])} when it swings the other way")
    return bad

# ---------------------------------------------------------------------------------------------- door leaves
# leaf frame: x 0..w from the hinge, y 0..td (0 = side it opens towards), z 0..h
def _lever(b, x, z, td, mat="metal"):
    for y, sg in ((0, -1), (td, 1)):
        if b.seg == 0: b.box((0.05, 0.03, 0.15), (x, y+sg*0.008, z), mat); b.box((0.13, 0.02, 0.025), (x-0.05, y+sg*0.045, z+0.03), mat); continue
        b.box((0.05, 0.012, 0.17), (x, y+sg*0.006, z), mat, 0.0); b.rod((x, y, z+0.03), (x, y+sg*0.055, z+0.03), 0.012, mat, 6); b.box((0.13, 0.02, 0.025), (x-0.05, y+sg*0.06, z+0.03), mat, 0.007)
def _hinges(b, h, mat="metal_dark", r=0.016, n=3):
    if b.seg == 0: n = 2
    for i in range(n):
        z = h*(0.12+0.76*i/(n-1))
        if b.seg: b.rod((0.0, -0.004, z-0.06), (0.0, -0.004, z+0.06), r, mat, 6)
        else: b.box((r*1.8, r*1.8, 0.12), (0.0, -0.004, z), mat)
def leaf_steel(b, w, h, td, mat=None, slot=False, stripe=False, mat2=None):
    m = mat or "paint_dark"; m2 = mat2 or m
    b.box((w, td, h), (w/2, td/2, h/2+0.006), m, 0.006)
    for y in (-0.004, td+0.004):
        for z0, z1 in ((0.32, h*0.46), (h*0.52, h-0.42 if slot else h-0.16)): b.box((w-0.26, 0.016, z1-z0), (w/2, y, (z0+z1)/2), m2, 0.007 if b.seg > 1 else 0, taper=None)
        b.box((w-0.05, 0.008, 0.2), (w/2, y, 0.12), "metal_worn")
        if slot:
            b.box((0.44, 0.014, 0.24), (w/2, y, h-0.24), "metal_dark"); b.box((0.34, 0.016, 0.14), (w/2, y, h-0.24), "black")
            for i in range(3): b.box((0.018, 0.024, 0.15), (w/2-0.09+0.09*i, y, h-0.24), "metal_worn")
    if stripe:
        for i in range(6): b.box((w/6*0.5, td+0.02, 0.16), (w*(i+.5)/6, td/2, 0.12), "yellow", rot=(0, 25, 0))
    _lever(b, w-0.1, 1.05, td); _hinges(b, h)
def leaf_wood(b, w, h, td, mat=None, glass=False):
    m = mat or "wood"; st = 0.12
    b.box((w, td*0.55, h), (w/2, td/2, h/2+0.006), m, 0.0)
    for x in (st/2, w-st/2): b.box((st, td, h), (x, td/2, h/2+0.006), m, 0.006)
    for z, q in ((0.12, 0.24), (h*0.45, 0.16), (h-0.07, 0.14)): b.box((w-2*st, td, q), (w/2, td/2, z), m, 0.006)
    b.box((w-2*st-0.1, td*0.9, h*0.45-0.44), (w/2, td/2, (0.24+h*0.45-0.08)/2), m, 0.008)
    if glass: b.box((w-2*st-0.06, td*0.62, h*0.55-0.34), (w/2, td/2, (h*0.45+0.08+h-0.14)/2), "glass"); b.box((0.03, td*0.8, h*0.55-0.24), (w/2, td/2, (h*0.45+0.08+h-0.14)/2), m)
    else: b.box((w-2*st-0.1, td*0.9, h*0.55-0.36), (w/2, td/2, (h*0.45+0.08+h-0.14)/2), m, 0.008)
    _lever(b, w-0.07, 1.03, td, "brass"); _hinges(b, h, "brass", 0.012)
def leaf_bars(b, w, h, td, mat=None, n=None, plate=True):
    """Barred cell door: you can see and shoot between the bars."""
    m = mat or "metal_worn"; y = td/2; f = 0.055; n = n or max(4, round((w-2*f)/0.145)-1); lock = w-0.13; bv = 0.008 if b.seg > 1 else 0.0
    for x in (f/2, w-f/2): b.box((f, td, h), (x, y, h/2+0.006), m, bv)
    for z in (0.045, h*0.36, h*0.68, h-0.035): b.box((w-2*f, td*0.8, 0.07), (w/2, y, z), m, bv)
    for i in range(n): x = f+(w-2*f)*(i+1)/(n+1); b.rod((x, y, 0.05), (x, y, h-0.03), 0.018, m, 8 if b.seg > 1 else 6, cap=False)
    if plate:
        b.box((0.24, td*1.5, 0.30), (lock, y, 1.05), "metal_dark", 0.014)
        for sg in (-1, 1):
            b.box((0.05, 0.012, 0.05), (lock+0.03, y+sg*(td*0.75+0.004), 1.10), "brass", 0, rot=(0, 45, 0)); b.box((0.024, 0.024, 0.22), (lock-0.06, y+sg*(td*0.75+0.045), 1.05), "metal", 0)
            if b.seg: b.box((0.012, 0.012, 0.03), (lock+0.03, y+sg*(td*0.75+0.007), 1.098), "black"); b.box((0.02, 0.05, 0.02), (lock-0.06, y+sg*(td*0.75+0.02), 0.96), "metal"); b.box((0.02, 0.05, 0.02), (lock-0.06, y+sg*(td*0.75+0.02), 1.14), "metal")
            else: b.box((0.02, 0.05, 0.05), (lock-0.06, y+sg*(td*0.75+0.02), 1.05), "metal")
    _hinges(b, h, "metal_dark", 0.024)
def leaf_plank(b, w, h, td, mat=None, z="wood_dark"):
    m = mat or "wood_light"; n = max(4, round(w/0.17))
    for i in range(n): b.box((w/n-0.008, td*0.55, h-(0.02 if i % 2 else 0)), (w*(i+.5)/n, td*0.65, h/2), m, 0.006)
    for q in (0.3, h-0.35): b.box((w-0.06, td*0.45, 0.12), (w/2, td*0.2, q), z, 0.006)
    b.beam((0.1, td*0.2, 0.38), (w-0.1, td*0.2, h-0.42), td*0.4, 0.1, z, 0.005)
    _lever(b, w-0.09, 1.02, td, "black"); _hinges(b, h, "black")                  # no metal_*: the game reads leaves with metal as steel doors
LEAF = {"steel": leaf_steel, "wood": leaf_wood, "bars": leaf_bars, "plank": leaf_plank}

# ============================================================================================== furniture and clutter
# origin = bottom centre, front (the side you use it from) = +Y, back to the wall = -Y. Shared by buildings and props;
# b.seg sets the bevel quality (0 / 1 in buildings, 2 for props).
def pillow(b, size, loc, mat="white", rot=(0, 0, 0), seg=10, puff=1.0):
    """Soft cushion / pillow / full sack: a pinched super-ellipsoid."""
    sx, sy, sz = size[0]/2, size[1]/2, size[2]/2; rings = [(-1, .72, .22), (-.82, .97, .74), (-.35, 1.0, 1.0), (.35, 1.0, 1.0), (.82, .97, .74), (1, .72, .22)]; vs = []; fs = []
    for u, w, h in rings:
        for i in range(seg):
            a = 2*math.pi*(i+.5)/seg; c, s = math.cos(a), math.sin(a)
            vs.append(V((u*sx, math.copysign(abs(c)**.62, c)*sy*w, math.copysign(abs(s)**.85, s)*sz*h*puff)))
    n = len(rings)
    for r in range(n-1): fs += [(r*seg+i, r*seg+(i+1) % seg, (r+1)*seg+(i+1) % seg, (r+1)*seg+i) for i in range(seg)]
    fs += [tuple(range(seg-1, -1, -1)), tuple(range((n-1)*seg, n*seg))]
    b.v.add(vs, fs, mat, b.M @ T(*loc, rx=rot[0], ry=rot[1], rz=rot[2]), True, 120, 0.3)

def f_bunk(b, frame="paint_dark", mattress="white", blanket="canvas", levels=2, L=2.0, W=0.86, cls="metal", tidy=True, lite=False):
    H = {1: 0.95, 2: 1.72}[levels]; r = 0.022
    if lite:                                                    # dormitory version, half the triangles
        for x in (-L/2+r, L/2-r):
            for y in (-W/2+r, W/2-r): b.rod((x, y, 0), (x, y, H), r*1.1, frame, 5)
            for z in ([0.80, 1.62] if levels == 2 else [0.80]): b.rod((x, -W/2, z), (x, W/2, z), r*0.85, frame, 5, cap=False); b.rod((x, -W/2, z-0.16), (x, W/2, z-0.16), r*0.7, frame, 5, cap=False)
        for z in [0.42, 1.24][:levels]:
            b.box((L-0.05, W-0.01, 0.085), (0, 0, z), frame); b.box((L-0.07, W-0.08, 0.12), (0, 0, z+0.10), mattress); b.box((0.34, 0.56, 0.11), (-L/2+0.24, 0.01, z+0.20), "white", 0.04, rot=(0, 0, b.rnd.uniform(-8, 8)), seg=1)
            b.box((L*0.62, W-0.03, 0.15), (L*0.155, 0, z+0.10), blanket, 0.035, seg=1, rot=(0, 0, 0 if tidy else 5))
            b.cbx(-L/2, L/2, -W/2, W/2, z-0.06, z+0.18, "wood")
        for x in (-1, 1): b.cbx(x*L/2-0.03, x*L/2+0.03, -W/2, W/2, 0.0, H, cls)
        return
    for x in (-L/2+r, L/2-r):
        for y in (-W/2+r, W/2-r):
            b.rod((x, y, 0), (x, y, H), r, frame, 6)
            if b.seg: b.cyl(r*1.5, 0.03, (x, y, 0.015), "rubber", 6); b.cyl(r*1.25, 0.03, (x, y, H), "metal_worn", 6)
        for z in ([0.42, 1.24] if levels == 2 else [0.42]): b.rod((x, -W/2, z+0.38), (x, W/2, z+0.38), r*0.8, frame, 6, cap=False); b.rod((x, -W/2, z+0.20), (x, W/2, z+0.20), r*0.7, frame, 6, cap=False)
    for q, z in enumerate([0.42, 1.24][:levels]):
        for y in (-W/2+r, W/2-r): b.box((L-0.05, 0.03, 0.085), (0, y, z), frame, 0.006)
        for x in (-L/2+r, L/2-r): b.box((0.03, W-0.05, 0.085), (x, 0, z), frame, 0.006)
        b.box((L-0.08, W-0.08, 0.02), (0, 0, z+0.015), "metal_dark")
        b.box((L-0.07, W-0.08, 0.13), (0, 0, z+0.095), mattress, 0.035, seg=max(b.seg, 1))
        if b.seg: pillow(b, (0.34, 0.56, 0.12), (-L/2+0.24, 0.01, z+0.20), "white", (0, 0, 4*(q+1)))
        else: b.box((0.34, 0.56, 0.11), (-L/2+0.24, 0.01, z+0.20), "white", 0.04, rot=(0, 0, 4*(q+1)), seg=1)
        if tidy:
            b.box((L*0.62, W-0.03, 0.15), (L*0.155, 0, z+0.10), blanket, 0.03, seg=max(b.seg, 1)); b.box((0.16, W-0.02, 0.022), (-L*0.13, 0, z+0.178), "white", 0.008)
        else: b.box((L*0.5, W-0.06, 0.05), (L*0.2, 0.03, z+0.17), blanket, 0.02, rot=(0, 2, 7)); pillow(b, (0.42, 0.62, 0.15), (L*0.10, 0.04, z+0.20), blanket, (0, 0, 20))
    if levels == 2 and b.seg:
        for x in (L/2-0.40, L/2-0.08): b.rod((x, W/2+0.01, 0.0), (x, W/2+0.01, 1.42), 0.014, frame, 6)
        for z in (0.30, 0.62, 0.94, 1.18): b.rod((L/2-0.40, W/2+0.01, z), (L/2-0.08, W/2+0.01, z), 0.013, frame, 6)
    b.cbx(-L/2, L/2, -W/2, W/2, 0.36, 0.60, "wood")
    if levels == 2: b.cbx(-L/2, L/2, -W/2, W/2, 1.18, 1.42, "wood")
    for x in (-1, 1): b.cbx(x*L/2-0.03, x*L/2+0.03, -W/2, W/2, 0.0, H, cls)

def f_bed(b, wood="wood", blanket="red", L=2.02, W=1.0):
    for x, h in ((-L/2, 0.95), (L/2, 0.62)):
        b.box((0.05, W, h-0.22), (x, 0, (h+0.22)/2), wood, 0.015)
        for y in (-W/2+0.03, W/2-0.03): b.box((0.075, 0.075, h+0.05), (x, y, (h+0.05)/2), wood, 0.014); b.ell((0.045, 0.045, 0.045), (x, y, h+0.075), wood, 8, 6)
    for y in (-W/2+0.03, W/2-0.03): b.box((L, 0.04, 0.18), (0, y, 0.33), wood, 0.012)
    b.box((L-0.08, W-0.07, 0.2), (0, 0, 0.45), "white", 0.05, seg=max(1, b.seg))
    for y in (-0.22, 0.22) if W > 1.2 else (0,): pillow(b, (0.42, 0.62, 0.17), (-L/2+0.30, y, 0.61), "white", (0, -8, 3))
    b.box((L*0.62, W+0.02, 0.24), (L*0.165, 0, 0.465), blanket, 0.055, seg=max(1, b.seg)); b.box((0.22, W+0.03, 0.06), (-L*0.135, 0, 0.575), "white", 0.025, seg=max(1, b.seg))
    b.cbx(-L/2, L/2, -W/2, W/2, 0.0, 0.58, "wood"); b.cbx(-L/2-0.03, -L/2+0.03, -W/2, W/2, 0, 0.95, "wood")

def f_cot(b, cloth="canvas", L=1.95, W=0.72):
    for y in (-W/2+0.02, W/2-0.02): b.rod((-L/2, y, 0.42), (L/2, y, 0.42), 0.022, "wood_light", 6)
    for x in (-L/2+0.12, 0, L/2-0.12):
        b.beam((x-0.02, -W/2+0.05, 0.02), (x-0.02, W/2-0.03, 0.42), 0.022, 0.035, "wood_light"); b.beam((x+0.02, W/2-0.05, 0.02), (x+0.02, -W/2+0.03, 0.42), 0.022, 0.035, "wood_light")
    b.surf(lambda u, v: (-L/2+L*u, (v-.5)*W, 0.435-0.055*math.sin(math.pi*v)*(0.7+0.3*math.sin(math.pi*u))), 4, 4, cloth, thick=0.012)
    pillow(b, (0.30, 0.5, 0.11), (-L/2+0.2, 0, 0.46), cloth, (0, 0, 5))
    b.cbx(-L/2, L/2, -W/2, W/2, 0.30, 0.44, "wood")

def f_table(b, L=1.4, W=0.8, H=0.76, wood="wood_light", leg="wood", loot=False, n=4):
    for i in range(n): b.box((L, W/n-0.006, 0.045), (0, -W/2+W*(i+.5)/n, H-0.0225), wood, 0.008)
    for y in (-W/2+0.07, W/2-0.07): b.box((L-0.18, 0.03, 0.10), (0, y, H-0.095), leg, 0.005)
    for x in (-L/2+0.08, L/2-0.08): b.box((0.03, W-0.16, 0.10), (x, 0, H-0.095), leg, 0.005)
    for x in (-1, 1):
        for y in (-1, 1): b.box((0.055, 0.055, H-0.045), (x*(L/2-0.08), y*(W/2-0.08), (H-0.045)/2), leg, 0.01, taper=(1.35, 1.35))
    b.cbx(-L/2, L/2, -W/2, W/2, H-0.09, H, "wood")
    for x in (-1, 1): b.cbx(x*(L/2-0.08)-0.04, x*(L/2-0.08)+0.04, -W/2+0.04, W/2-0.04, 0, H-0.09, "wood")
    if loot: b.mark("loot", 0.1, 0, H)

def f_table_folding(b, L=1.6, W=0.72, H=0.74, top="canvas", loot=False):
    b.box((L, W, 0.035), (0, 0, H-0.018), top, 0.010)
    for y in (-1, 1): b.box((L+0.012, 0.018, 0.045), (0, y*W/2, H-0.022), "metal", 0.005)
    for x in (-1, 1): b.box((0.018, W, 0.045), (x*L/2, 0, H-0.022), "metal", 0.005); b.box((0.05, 0.05, 0.05), (x*(L/2-0.02), W/2-0.02, H-0.022), "metal_dark", 0.012); b.box((0.05, 0.05, 0.05), (x*(L/2-0.02), -W/2+0.02, H-0.022), "metal_dark", 0.012)
    for x in (-1, 1):
        for y in (-1, 1): b.rod((x*(L/2-0.13), y*(W/2-0.05), 0.02), (x*(L/2-0.24), y*(W/2-0.09), H-0.04), 0.014, "metal", 8); b.cyl(0.02, 0.03, (x*(L/2-0.13), y*(W/2-0.05), 0.015), "rubber", 8)
        b.rod((x*(L/2-0.152), -W/2+0.06, 0.18), (x*(L/2-0.152), W/2-0.06, 0.18), 0.011, "metal", 6)
        b.rod((x*(L/2-0.19), 0, 0.42), (x*0.18, 0, H-0.05), 0.010, "metal", 6); b.rod((x*(L/2-0.19), -W/2+0.08, 0.42), (x*(L/2-0.19), W/2-0.08, 0.42), 0.010, "metal", 6)
    b.cbx(-L/2, L/2, -W/2, W/2, H-0.06, H, "wood")
    for x in (-1, 1): b.cbx(x*(L/2-0.17)-0.05, x*(L/2-0.17)+0.05, -W/2+0.05, W/2-0.05, 0, H-0.06, "metal")
    if loot: b.mark("loot", 0, 0, H)

def f_chair(b, wood="wood", cls="wood"):
    s = 0.42
    if b.seg == 0:                                              # buildings: 7 boxes
        b.box((s, s, 0.035), (0, 0, 0.45), wood)
        for x in (-1, 1): b.box((0.038, 0.038, 0.44), (x*(s/2-0.03), s/2-0.03, 0.22), wood); b.beam((x*(s/2-0.03), -s/2+0.035, 0), (x*(s/2-0.04), -s/2-0.03, 0.92), 0.036, 0.036, wood)
        for z, h in ((0.64, 0.07), (0.83, 0.13)): b.box((s-0.09, 0.018, h), (0, -s/2-0.005-0.05*(z-0.5), z), wood, rot=(-5, 0, 0))
        b.cbx(-s/2, s/2, -s/2, s/2, 0.40, 0.47, cls); b.cbx(-s/2, s/2, -s/2-0.05, -s/2+0.02, 0.0, 0.92, cls); b.cbx(-s/2, s/2, s/2-0.05, s/2, 0, 0.42, cls); return
    b.box((s, s, 0.035), (0, 0, 0.45), wood, 0.012)
    for x in (-1, 1):
        b.box((0.038, 0.038, 0.44), (x*(s/2-0.03), s/2-0.03, 0.22), wood, 0.007); b.beam((x*(s/2-0.03), -s/2+0.01, 0), (x*(s/2-0.03), -s/2+0.035, 0.46), 0.036, 0.038, wood, 0.006)
        b.beam((x*(s/2-0.03), -s/2+0.035, 0.44), (x*(s/2-0.045), -s/2-0.05, 0.92), 0.036, 0.034, wood, 0.006); b.box((0.02, s-0.09, 0.025), (x*(s/2-0.03), 0, 0.2), wood)
    for z in (0.62, 0.74, 0.86): t = (z-0.44)/0.48; b.box((s-0.09, 0.018, 0.075), (0, -s/2+0.035-0.085*t, z), wood, 0.006, rot=(-10, 0, 0))
    b.box((s-0.09, 0.02, 0.025), (0, s/2-0.03, 0.26), wood)
    b.cbx(-s/2, s/2, -s/2, s/2, 0.40, 0.47, cls); b.cbx(-s/2, s/2, -s/2-0.05, -s/2+0.02, 0.0, 0.92, cls); b.cbx(-s/2, s/2, s/2-0.05, s/2, 0, 0.42, cls)

def f_office_chair(b, col="gear_dark"):
    for i in range(5): a = 2*math.pi*i/5; b.beam((0, 0, 0.09), (0.27*math.cos(a), 0.27*math.sin(a), 0.055), 0.04, 0.03, "metal_dark", 0.006); b.box((0.04, 0.05, 0.05), (0.27*math.cos(a), 0.27*math.sin(a), 0.025), "rubber")
    b.cyl(0.025, 0.36, (0, 0, 0.26), "metal", 8); b.box((0.46, 0.45, 0.09), (0, 0, 0.47), col, 0.035, seg=max(1, b.seg))
    b.beam((0, -0.2, 0.44), (0, -0.27, 0.72), 0.06, 0.025, "metal_dark"); b.box((0.42, 0.07, 0.46), (0, -0.25, 0.80), col, 0.03, rot=(-6, 0, 0), seg=max(1, b.seg))
    b.cbx(-0.2, 0.2, -0.22, 0.2, 0.0, 0.5, "wood"); b.cbx(-0.2, 0.2, -0.30, -0.2, 0.5, 1.0, "wood")

def f_stool(b, wood="wood", h=0.45):
    b.cyl(0.17, 0.035, (0, 0, h-0.018), wood, 14, bev=0.01 if b.seg else 0)
    for i in range(4): a = math.pi/4+i*math.pi/2; b.rod((0.17*math.cos(a), 0.17*math.sin(a), 0), (0.11*math.cos(a), 0.11*math.sin(a), h-0.03), 0.016, wood, 6)
    b.crod((0, 0, 0), (0, 0, h), 0.15, "wood", 6)

def f_desk(b, wood="wood", top=None, L=1.45, W=0.72, H=0.77, metal=False, loot=False, peds=(1,)):
    """User sits at +Y; drawers face +Y."""
    body = "metal_worn" if metal else wood; top = top or wood
    b.box((L, W, 0.045), (0, 0, H-0.0225), top, 0.012)
    b.box((L-0.10, 0.025, H-0.18), (0, -W/2+0.06, H/2+0.04), body, 0.005)
    for sx in (-1, 1):
        if sx in peds:
            x = sx*(L/2-0.24); b.box((0.40, W-0.09, H-0.10), (x, 0, (H-0.10)/2+0.05), body, 0.008); b.box((0.35, W-0.16, 0.06), (x, 0, 0.03), "metal_dark", 0)
            for i, (z, q) in enumerate(((H-0.13, 0.13), (H-0.29, 0.15), (0.26, H-0.50+0.08))):
                b.box((0.355, 0.022, q-0.015), (x, W/2-0.043, z), body, 0.007); b.box((0.12, 0.022, 0.016), (x, W/2-0.024, z+0.01), "metal" if metal else "brass", 0.004)
            b.cbx(x-0.2, x+0.2, -W/2+0.04, W/2-0.04, 0, H-0.05, "wood")
        else:
            x = sx*(L/2-0.05); b.box((0.045, W-0.10, H-0.05), (x, 0, (H-0.05)/2), body, 0.006); b.cbx(x-0.03, x+0.03, -W/2+0.05, W/2-0.05, 0, H-0.05, "wood")
    b.cbx(-L/2, L/2, -W/2, W/2, H-0.06, H, "wood")
    if loot: b.mark("loot", -L*0.25, 0.05, H)

def f_filing(b, mat="metal_worn", n=4, W=0.48, D=0.62, ajar=True):
    H = 0.33*n+0.05; b.box((W, D-0.02, H), (0, -0.01, H/2), mat, 0.012)
    for i in range(n):
        z = 0.05+0.33*i+0.155; y = D/2; o = 0.16 if (ajar and i == n-2) else 0.0
        if o:
            for x in (-1, 1): b.box((0.012, o+0.04, 0.24), (x*(W/2-0.05), y+o/2-0.02, z-0.01), mat)
            b.box((W-0.12, 0.02, 0.24), (0, y+o*0.55, z+0.03), "white", rot=(6, 0, 0)); b.box((W-0.13, 0.015, 0.25), (0.01, y+o*0.35, z+0.035), "sandbag", rot=(-4, 0, 2))
        b.box((W-0.045, 0.03, 0.29), (0, y+o, z), mat, 0.008); b.box((0.15, 0.024, 0.024), (0, y+o+0.026, z+0.05), "metal", 0.006); b.box((0.11, 0.008, 0.055), (0, y+o+0.017, z+0.105), "white")
    b.cbx(-W/2, W/2, -D/2, D/2, 0, H, "metal")

def f_locker(b, n=3, mat="paint_dark", W=0.36, D=0.48, H=1.85, ajar=None):
    L = W*n; b.box((L, D-0.03, H-0.08), (0, -0.015, H/2+0.04), mat, 0.012); b.box((L-0.05, D-0.10, 0.09), (0, -0.02, 0.045), "metal_dark")
    for i in range(n):
        x = -L/2+W*(i+.5); y = D/2-0.018
        if ajar == i:
            b.box((W-0.05, 0.02, H-0.16), (x, y-0.006, H/2+0.04), "black")
            with b.at(x-W/2+0.012, y+0.012, 0, 38): b.box((W-0.024, 0.022, H-0.13), (W/2-0.012, 0, H/2+0.04), mat, 0.006); b.box((W*0.5, 0.004, 0.30), (W/2, -0.013, H*0.70), "yellow"); b.box((W*0.22, 0.006, 0.12), (W/2, -0.015, H*0.71), "red")
            continue
        b.box((W-0.02, 0.026, H-0.13), (x, y, H/2+0.04), mat, 0.007)
        fl = lambda x0, x1, z0, z1, m: b.poly([(x0, y+0.0145, z0), (x0, y+0.0145, z1), (x1, y+0.0145, z1), (x1, y+0.0145, z0)], m)
        for z in (H-0.26, H-0.30, H-0.34, 0.36, 0.32, 0.28): fl(x-W*0.25, x+W*0.25, z-0.007, z+0.007, "black")
        b.box((0.03, 0.03, 0.12), (x+W/2-0.07, y+0.02, H*0.53), "metal", 0.007 if b.seg > 1 else 0); fl(x-0.045, x+0.045, H-0.20, H-0.16, "white")
    b.cbx(-L/2, L/2, -D/2, D/2, 0, H, "metal")

def f_shelf(b, L=1.2, D=0.45, H=1.9, n=4, mat="metal_worn", board="metal_worn", stuff=True, loot=False, wood=False):
    for x in (-1, 1):
        for y in (-1, 1): b.box((0.04, 0.04, H), (x*(L/2-0.02), y*(D/2-0.02), H/2), mat, 0.004)
        b.beam((x*(L/2-0.02), -D/2+0.03, 0.15), (x*(L/2-0.02), D/2-0.03, H-0.15), 0.006, 0.03, mat)
    zs = [0.10+(H-0.16)*i/(n-1) for i in range(n)]
    for z in zs: b.box((L-0.02, D-0.02, 0.03), (0, 0, z), board, 0.005); b.cbx(-L/2, L/2, -D/2, D/2, z-0.02, z+0.02, "wood" if wood else "metal")
    for x in (-1, 1): b.cbx(x*(L/2-0.02)-0.02, x*(L/2-0.02)+0.02, -D/2, D/2, 0, H, "wood" if wood else "metal")
    b.beam((-L/2+0.03, -D/2+0.012, 0.15), (L/2-0.03, -D/2+0.012, H-0.12), 0.006, 0.03, mat)
    if stuff:
        r = b.rnd
        for j, z in enumerate(zs[:-1]):
            x = -L/2+0.08; z += 0.016; hm = (H-0.16)/(n-1)-0.06
            while x < L/2-0.2:
                q = r.random(); w = r.uniform(0.18, 0.34)
                if x+w > L/2-0.05: break
                if loot and j == min(2, n-2) and x+w > -0.19 and x < 0.21: x = 0.21; continue      # keep the loot spot free
                h = min(hm, r.uniform(0.14, 0.30))
                if q < 0.5: b.box((w, D*0.72, h), (x+w/2, 0.01, z+h/2), r.choice(("wood_light", "canvas", "polymer_green", "sandbag")), 0.008, rot=(0, 0, r.uniform(-6, 6)))
                elif q < 0.75: b.cyl(0.075, min(h, 0.2), (x+0.09, 0.02, z+min(h, 0.2)/2), r.choice(("metal", "red", "blue", "white")), 10); w = 0.19
                x += w+r.uniform(0.03, 0.14)
    if loot: b.mark("loot", 0, 0.02, zs[min(2, n-2)]+0.02)

def f_toilet(b, tank=True, seat="wood"):
    """Ceramic loo; back at -Y."""
    W = "white"; lo = b.seg == 0; bv = 0.0 if lo else 0.03
    if lo: b.lathe([(0.13, 0), (0.10, 0.10), (0.11, 0.22), (0.195, 0.385), (0.195, 0.41), (0.14, 0.41), (0.05, 0.27), (0, 0.27)], (0, 0.04, 0), 'z', W, 13)
    else: b.lathe([(0.13, 0), (0.125, 0.03), (0.10, 0.09), (0.105, 0.20), (0.165, 0.33), (0.195, 0.385), (0.195, 0.41), (0.145, 0.41), (0.11, 0.33), (0.05, 0.27), (0, 0.26)], (0, 0.04, 0), 'z', W, 16)
    old = b.M; b.M = b.M @ T(0, 0.06, 0.418) @ Matrix.Diagonal((0.205, 0.245, 1, 1)); b.lathe([(0.62, 0), (1, 0), (1, 0.022), (0.62, 0.022)] if not lo else [(0.62, 0.0), (1, 0), (0.94, 0.022), (0.66, 0.022)], (0, 0, 0), 'z', seat, 18 if not lo else 13, True); b.M = old
    b.box((0.30, 0.17, 0.36), (0, -0.18, 0.18), W, bv)
    if tank:
        b.box((0.40, 0.18, 0.36), (0, -0.23, 0.60), W, 0.03, seg=max(1, b.seg)); b.box((0.43, 0.20, 0.04), (0, -0.23, 0.795), W, bv*0.4); b.cyl(0.025, 0.02, (0, -0.23, 0.825), "chrome", 10 if not lo else 6)
        b.box((0.36, 0.028, 0.40), (0, -0.115, 0.63), seat, 0.012, rot=(12, 0, 0))
    b.cbx(-0.2, 0.2, -0.32, 0.28, 0, 0.42, "stone"); b.cbx(-0.2, 0.2, -0.32, -0.13, 0.42, 0.80, "stone")

def f_sink(b, pedestal=True, h=0.84):
    W = "white"
    if b.seg == 0:
        b.lathe([(0, h-0.19), (0.12, h-0.17), (0.235, h-0.01), (0.235, h+0.012), (0.19, h+0.012), (0.09, h-0.12), (0, h-0.13)], (0, 0.02, 0), 'z', W, 12); b.box((0.50, 0.12, 0.09), (0, -0.19, h-0.03), W); b.box((0.03, 0.03, 0.10), (0, -0.17, h+0.06), "chrome"); b.box((0.026, 0.14, 0.026), (0, -0.11, h+0.115), "chrome"); b.box((0.24, 0.025, 0.025), (0, -0.18, h+0.04), "chrome"); b.rod((0, -0.02, h-0.18), (0, -0.16, h-0.48), 0.022, "chrome", 5, cap=False)
        b.cbx(-0.24, 0.24, -0.25, 0.25, h-0.2, h+0.01, "stone"); return
    b.lathe([(0, h-0.19), (0.10, h-0.19), (0.20, h-0.10), (0.235, h-0.01), (0.235, h+0.012), (0.20, h+0.012), (0.17, h-0.06), (0.07, h-0.135), (0, h-0.14)], (0, 0.02, 0), 'z', W, 18)
    b.box((0.50, 0.12, 0.09), (0, -0.19, h-0.03), W, 0.02, seg=max(1, b.seg))
    if pedestal: b.lathe([(0.12, 0), (0.115, 0.04), (0.075, 0.12), (0.07, h-0.30), (0.11, h-0.16)], (0, -0.04, 0), 'z', W, 14)
    else: b.pipe([(0, 0, h-0.18), (0, 0, h-0.36), (0, -0.08, h-0.42), (0, -0.2, h-0.42)], 0.02, "chrome", 6)
    b.cyl(0.018, 0.10, (0, -0.17, h+0.06), "chrome", 8); b.pipe([(0, -0.17, h+0.10), (0, -0.14, h+0.135), (0, -0.06, h+0.13), (0, -0.045, h+0.10)], 0.013, "chrome", 6)
    for x in (-1, 1): b.cyl(0.02, 0.035, (x*0.10, -0.18, h+0.035), "chrome", 8); b.box((0.055, 0.012, 0.012), (x*0.10, -0.18, h+0.058), "chrome")
    b.cbx(-0.24, 0.24, -0.25, 0.25, h-0.2, h+0.01, "stone")
    if pedestal: b.cbx(-0.1, 0.1, -0.15, 0.08, 0, h-0.2, "stone")

def f_barrel(b, mat="paint_dark", r=0.29, h=0.88, seg=18, band=None, bung=True, cls="metal", lid=None):
    P = [(0, 0.03), (r-0.03, 0.03), (r-0.022, 0.0), (r, 0.0), (r, 0.02), (r-0.012, 0.03)]
    for z in (h*0.34, h*0.66): P += [(r-0.012, z-0.035), (r+0.006, z-0.012), (r+0.006, z+0.012), (r-0.012, z+0.035)]
    P += [(r-0.012, h-0.03), (r, h-0.02), (r, h), (r-0.022, h), (r-0.03, h-0.025), (0, h-0.025)]
    ms = [mat]*(len(P)-1)
    if band: ms[9] = band
    if lid: ms[-1] = lid
    b.lathe(P, (0, 0, 0), 'z', mat, seg, mats=ms)
    if bung: b.cyl(0.035, 0.02, (r*0.55, 0.05, h-0.018), "metal_worn", 10); b.cyl(0.022, 0.016, (-r*0.6, -0.04, h-0.018), "metal_worn", 8)
    b.crod((0, 0, 0), (0, 0, h), r, cls, 10)

def f_footlocker(b, mat="polymer_green", L=0.78, W=0.40, H=0.36):
    """Barracks trunk, latches towards +Y."""
    b.box((L, W, H*0.72), (0, 0, H*0.36+0.01), mat, 0.012); b.box((L+0.016, W+0.016, H*0.26), (0, 0, H*0.87), mat, 0.018); [b.box((0.05, 0.02, 0.09), (x, W/2+0.008, H*0.72), "metal") for x in (-L*0.3, L*0.3)]
    for x in (-1, 1): b.box((0.025, 0.12, 0.03), (x*(L/2+0.01), 0, H*0.52), "leather")
    b.cbx(-L/2, L/2, -W/2, W/2, 0, H, "wood")
def f_crate(b, size=(0.9, 0.5, 0.4), wood="wood", trim="metal_dark", cls="wood", rope=True, planks=3, bands=2):
    """Closed crate for piles (the lootable ones live in props.py)."""
    x, y, z = size; b.box((x-0.02, y-0.02, z-0.02), (0, 0, z/2), wood, 0.006)
    for sy in (-1, 1):
        for i in range(planks): b.box((x, 0.016, z/planks-0.008), (0, sy*(y/2-0.006), z*(i+.5)/planks), wood, 0.004)
        for i in range(bands): b.box((0.055, 0.03, z+0.004), (-x/2+x*(i+.5)/bands if bands > 1 else 0, sy*(y/2-0.004), z/2), trim, 0.0)
    for i in range(max(2, round(y/0.18))): n = max(2, round(y/0.18)); b.box((x, y/n-0.008, 0.016), (0, -y/2+y*(i+.5)/n, z-0.006), wood, 0.004)
    for i in range(bands): b.box((0.055, y+0.012, 0.018), (-x/2+x*(i+.5)/bands if bands > 1 else 0, 0, z), trim, 0.0)
    if rope:
        for sx in (-1, 1): b.pipe([(sx*x/2, -0.10, z*0.68), (sx*(x/2+0.035), -0.08, z*0.60), (sx*(x/2+0.045), 0, z*0.56), (sx*(x/2+0.035), 0.08, z*0.60), (sx*x/2, 0.10, z*0.68)], 0.012, "sandbag", 5)
    b.cbx(-x/2, x/2, -y/2, y/2, 0, z+0.008, cls)

def f_radio(b, mat="polymer_green", seg=None, whip=1.1, handset=True):
    """Table-top field radio 0.46 x 0.28 x 0.30, dials towards +Y."""
    if b.seg == 0:
        fl = lambda x0, x1, z0, z1, m, y=0.1395: b.poly([(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)], m)
        b.box((0.46, 0.26, 0.28), (0, 0, 0.155), mat); b.box((0.42, 0.02, 0.235), (0, 0.128, 0.155), "metal_dark"); fl(-0.175, -0.025, 0.198, 0.253, "light_amber"); [fl(0.03, 0.155, 0.141+0.022*i, 0.149+0.022*i, "black") for i in range(5)]; fl(0.157, 0.173, 0.067, 0.083, "light_red")
        b.cyl(0.045, 0.03, (-0.10, 0.152, 0.13), "metal", 10, 'y'); [b.cyl(0.018, 0.026, (0.02+0.05*i, 0.15, 0.075), "metal", 5, 'y') for i in range(3)]; [b.box((0.02, 0.045, 0.25), (x, 0.145, 0.155), "metal") for x in (-0.215, 0.215)]
        if handset: b.box((0.055, 0.19, 0.04), (0.10, -0.01, 0.325), "polymer_black"); [b.box((0.065, 0.06, 0.05), (0.10, y, 0.31), "polymer_black") for y in (-0.10, 0.08)]
        if whip: b.rod((-0.19, -0.09, 0.29), (-0.19, -0.09, 0.33+whip), 0.006, "metal_dark", 4, r2=0.003)
        b.cbx(-0.23, 0.23, -0.14, 0.16, 0, 0.30, "metal"); return
    b.box((0.46, 0.26, 0.28), (0, 0, 0.155), mat, 0.02); b.box((0.42, 0.02, 0.235), (0, 0.128, 0.155), "metal_dark", 0.008)
    for x in (-0.2, 0.2): b.box((0.03, 0.05, 0.31), (x+0.02*(1 if x > 0 else -1), 0.13, 0.155), mat, 0.012)
    b.rod((-0.215, 0.165, 0.05), (-0.215, 0.165, 0.26), 0.010, "metal", 6); b.rod((0.215, 0.165, 0.05), (0.215, 0.165, 0.26), 0.010, "metal", 6)
    b.box((0.15, 0.01, 0.055), (-0.10, 0.142, 0.225), "light_amber"); b.box((0.004, 0.014, 0.05), (-0.085, 0.146, 0.225), "red")
    b.cyl(0.045, 0.03, (-0.10, 0.152, 0.13), "metal", 14, 'y', bev=0.006); b.cyl(0.018, 0.05, (-0.10, 0.16, 0.13), "black", 10, 'y')
    for i in range(3): b.cyl(0.018, 0.026, (0.02+0.05*i, 0.15, 0.075), "metal", 10, 'y'); b.box((0.004, 0.03, 0.02), (0.02+0.05*i, 0.151, 0.085), "white")
    for i in range(5): b.box((0.13, 0.008, 0.008), (0.09, 0.141, 0.145+0.022*i), "black")
    b.cyl(0.008, 0.02, (0.165, 0.146, 0.075), "light_red", 8, 'y')
    if handset:
        b.box((0.055, 0.19, 0.045), (0.10, -0.01, 0.325), "polymer_black", 0.016)
        for y in (-0.10, 0.08): b.box((0.065, 0.06, 0.05), (0.10, y, 0.315), "polymer_black", 0.018)
        b.pipe([(0.10, -0.12, 0.31), (0.16, -0.16, 0.30), (0.24, -0.10, 0.20), (0.245, 0.02, 0.12), (0.23, 0.1, 0.10)], 0.007, "black", 5)
    if whip: b.cyl(0.016, 0.05, (-0.19, -0.09, 0.315), "metal_dark", 8); b.rod((-0.19, -0.09, 0.33), (-0.19, -0.09, 0.33+whip), 0.005, "metal_dark", 5, r2=0.003); b.ell((0.012,)*3, (-0.19, -0.09, 0.33+whip), "metal", 6, 4)
    b.cbx(-0.23, 0.23, -0.14, 0.16, 0, 0.30, "metal")

def f_mug(b, x, y, z, mat="white", rz=0):
    with b.at(x, y, z, rz):
        b.lathe([(0.032, 0), (0.038, 0.09), (0.032, 0.09), (0.030, 0.07), (0, 0.07)], (0, 0, 0), 'z', mat, 10, mats=[mat]*3+["leather"])
        if b.seg: b.pipe([(0.036, 0, 0.075), (0.062, 0, 0.066), (0.060, 0, 0.032), (0.036, 0, 0.022)], 0.006, mat, 5)
        else: b.box((0.03, 0.012, 0.05), (0.05, 0, 0.048), mat)
def f_papers(b, x, y, z, n=3):
    for i in range(n): b.box((0.21, 0.29, 0.003), (x+b.rnd.uniform(-.04, .04), y+b.rnd.uniform(-.04, .04), z+0.002+0.003*i), "white" if i % 2 == 0 else "sandbag", rot=(0, 0, b.rnd.uniform(-25, 25)))
def f_phone(b, x, y, z, rz=0, mat="red"):
    with b.at(x, y, z, rz):
        b.box((0.17, 0.20, 0.07), (0, 0, 0.035), mat, 0.02, taper=(0.8, 0.7)); b.cyl(0.045, 0.012, (0, 0.03, 0.074), "white", 12)
        b.box((0.20, 0.04, 0.035), (0, -0.05, 0.095), mat, 0.014); [b.box((0.05, 0.055, 0.045), (sx*0.09, -0.05, 0.08), mat, 0.014) for sx in (-1, 1)]
def f_monitor(b, x, y, z, rz=0, mat="paint_light", s=1.0, pic="light_amber", crt=True):
    """CCTV / computer screen facing local +Y."""
    with b.at(x, y, z, rz, sc=s):
        b.box((0.36, 0.05, 0.31), (0, 0.10, 0.19), mat, 0.012)
        if crt: b.box((0.30, 0.26, 0.26), (0, -0.05, 0.18), mat, 0.03, taper=(0.9, 0.9))
        b.box((0.29, 0.012, 0.225), (0, 0.125, 0.20), "black", 0.004); b.box((0.25, 0.006, 0.185), (0, 0.132, 0.20), pic) if pic else None
        b.box((0.20, 0.18, 0.04), (0, 0, 0.02), mat, 0.01); b.cyl(0.008, 0.01, (0.14, 0.128, 0.065), "light_red", 6, 'y')
def f_desklamp(b, x, y, z, rz=0, mat="green"):
    with b.at(x, y, z, rz): b.cyl(0.07, 0.02, (0, 0, 0.01), "metal_dark", 12); b.pipe([(0, 0, 0.02), (0, -0.04, 0.20), (0, 0.02, 0.34), (0, 0.09, 0.35)], 0.008, "metal_dark", 5); b.lathe([(0.025, 0.05), (0.075, -0.03), (0.068, -0.03), (0.02, 0.035)], (0, 0.11, 0.34), 'z', mat, 12, True); b.ell((0.03,)*3, (0, 0.11, 0.335), "light_white", 8, 6)
def f_binders(b, x, y, z, n=6, h=0.28):
    cs = ("red", "blue", "black", "green", "white", "yellow"); xx = x
    for i in range(n): w = b.rnd.uniform(0.03, 0.06); b.box((w-0.004, 0.22, h*b.rnd.uniform(.85, 1)), (xx+w/2, y, z+h/2-0.01), b.rnd.choice(cs), 0.003, rot=(0, b.rnd.choice((0, 0, 0, 7)), 0)); xx += w
def f_extinguisher(b, x, y, z, rz=0):
    """Hangs with its back (-Y) on a wall."""
    with b.at(x, y, z, rz): b.cyl(0.075, 0.42, (0, 0.09, 0.21), "red", 12, bev=0.03); b.cyl(0.025, 0.06, (0, 0.09, 0.44), "metal_dark", 8); b.box((0.03, 0.12, 0.02), (0, 0.12, 0.48), "metal_dark", rot=(12, 0, 0)); b.pipe([(0.02, 0.10, 0.45), (0.09, 0.12, 0.40), (0.095, 0.12, 0.24), (0.085, 0.13, 0.16)], 0.012, "rubber", 5); b.box((0.12, 0.02, 0.05), (0, 0.01, 0.30), "metal_dark")
def f_bucket(b, x, y, z=0, mat="metal", rz=0, fill=None):
    with b.at(x, y, z, rz):
        b.lathe([(0, 0.01), (0.105, 0), (0.15, 0.27), (0.158, 0.27), (0.158, 0.285), (0.143, 0.285), (0.10, 0.02), (0, 0.02)], (0, 0, 0), 'z', mat, 12)
        b.pipe([(-0.15, 0, 0.26), (-0.12, 0.06, 0.33), (0, 0.10, 0.37), (0.12, 0.06, 0.33), (0.15, 0, 0.26)], 0.005, "metal_dark", 4)
        if fill: b.poly([(0.13*math.cos(2*math.pi*i/12), 0.13*math.sin(2*math.pi*i/12), 0.2) for i in range(12)], fill)
def f_cactus(b, x, y, z):
    with b.at(x, y, z): b.lathe([(0.05, 0), (0.075, 0.09), (0.085, 0.09), (0.085, 0.11), (0.06, 0.11), (0.055, 0.09), (0, 0.09)], (0, 0, 0), 'z', "roof_tile", 10, mats=["roof_tile"]*5+["dirt"]); b.ell((0.042, 0.042, 0.10), (0, 0, 0.19), "green", 8, 6); b.pipe([(0.03, 0, 0.18), (0.075, 0, 0.19), (0.08, 0, 0.25)], [0.018, 0.02, 0.018], "green", 6); b.ell((0.016,)*3, (0, 0, 0.29), "red", 6, 4)
def f_duck(b, x, y, z, rz=0, s=1.0):
    lo = b.seg == 0; n = (7, 4) if lo else (10, 6)
    with b.at(x, y, z, rz, sc=s): b.ell((0.032, 0.042, 0.026), (0, 0, 0.024), "yellow", *n); b.ell((0.022, 0.022, 0.022), (0, 0.022, 0.060), "yellow", *n); b.box((0.018, 0.02, 0.007), (0, 0.047, 0.057), "orange"); [b.box((0.006, 0.006, 0.008), (sx*0.012, 0.040, 0.067), "black") for sx in (-1, 1)]
def f_donut(b, x, y, z, plate=True):
    with b.at(x, y, z):
        if plate: b.lathe([(0.05, 0), (0.09, 0.014), (0.05, 0.006), (0, 0.006)], (0, 0, 0), 'z', "white", 12)
        q = 5 if b.seg == 0 else 8; P = [(0.036+0.02*math.cos(a), 0.026+0.017*math.sin(a)) for a in [2*math.pi*i/q for i in range(q)]]; b.lathe(P, (0, 0, 0), 'z', "sandbag", 12, True, sm=80); P = [(0.036+0.0215*math.cos(a), 0.030+0.0165*math.sin(a)) for a in ([0, .8, 1.57, 2.34, 3.14] if b.seg else [0, 1.57, 3.14])]; b.lathe(P, (0, 0, 0), 'z', "red", 12, True, sm=80)
def f_poster(b, x, y, z, rz, w=0.45, h=0.6, bg="yellow", kind="blob", tilt=0):
    """Thin poster on a wall (back at -Y): a blob mugshot, a big cheese or a sunset. No text."""
    with b.at(x, y, z, rz):
        with b.at(0, 0, 0, 0, 0, tilt):
            def rect(a, c, ww, hh, m, q, an=0): co, si = math.cos(R(an)), math.sin(R(an)); b.poly([(a+u*ww/2*co+v*hh/2*si, q, c-u*ww/2*si+v*hh/2*co) for u, v in ((-1, -1), (-1, 1), (1, 1), (1, -1))], m)
            f = lambda a, c, rx, rz_, m, q, n=12: b.v.add([V((a+rx*math.cos(2*math.pi*i/n), q, c+rz_*math.sin(2*math.pi*i/n))) for i in range(n)], [tuple(reversed(range(n)))], m, b.M, False)
            b.box((w, 0.006, h), (0, 0.004, 0), "white"); rect(0, 0, w-0.06, h-0.06, bg, 0.0085)
            if kind in ("blob", "wanted", "boss"):
                f(0, -h*0.12, w*0.27, h*0.30, {"blob": "red", "wanted": "blue", "boss": "green"}[kind], 0.0105, 14)
                for sx in (-1, 1): f(sx*w*0.105, h*0.02, w*0.10, w*0.10, "white", 0.0125, 10); f(sx*w*0.09, h*0.02, w*0.035, w*0.035, "black", 0.0145, 6)
                if kind == "boss": [rect(sx*w*0.07, -h*0.10, w*0.15, h*0.05, "black", 0.0145, sx*14) for sx in (-1, 1)]; rect(0, h*0.17, w*0.55, h*0.07, "black", 0.0145)
                if kind == "wanted": [rect(-w*0.24+w*0.16*i, -h*0.12, 0.012, h*0.42, "black", 0.0165) for i in range(4)]
            else: f(0, h*0.06, w*0.2, w*0.2, "orange", 0.0105); rect(0, -h*0.30, w-0.06, h*0.24, "blue", 0.0125)
        if b.seg > 1:
            for sx in (-1, 1): b.cyl(0.010, 0.012, (sx*(w/2-0.03), 0.012, h/2-0.03), "red", 6, 'y')
def f_clock(b, x, y, z, rz, r=0.16):
    with b.at(x, y, z, rz):
        b.lathe([(r, 0), (r, 0.045), (r*0.86, 0.045), (r*0.86, 0.035), (0, 0.035)], (0, 0, 0), 'y', "black", 14, mats=["black"]*3+["white"]); b.beam((0, 0.038, 0), (0.05, 0.038, 0.07), 0.004, 0.012, "black", up=(0, 1, 0)); b.beam((0, 0.038, 0), (-0.02, 0.038, 0.115), 0.004, 0.008, "black", up=(0, 1, 0))
        for i in range(4): a = math.pi/2*i; b.box((0.012, 0.006, 0.03), (r*0.7*math.cos(a), 0.036, r*0.7*math.sin(a)), "black", rot=(0, -math.degrees(a)+90, 0))

def f_tally(b, x, y, z, rz, n=13, h=0.16, mat="white", cols=3):
    """Scratched day count on a cell wall (wall at -Y)."""
    def scratch(px, pz, w, hh, a):
        c, s = math.cos(R(a)), math.sin(R(a)); b.poly([(px+u*c*w/2+v*s*hh/2, 0.004, pz-u*s*w/2+v*c*hh/2) for u, v in ((-1, -1), (-0.6, 1), (0.8, 1), (1, -1))], mat)
    with b.at(x, y, z, rz):
        for i in range(n):
            g, q = divmod(i, 5); ox = (g % cols)*0.30; oz = -(g//cols)*0.24
            if q < 4: scratch(ox+q*0.045, oz, 0.012, h*b.rnd.uniform(.85, 1.1), b.rnd.uniform(-7, 7))
            else: scratch(ox+0.068, oz, 0.012, 0.25, 66)
def f_keyboard_hooks(b, x, y, z, rz, w=0.8, h=0.55):
    """Key board: hooks with rings of keys (wall at -Y)."""
    with b.at(x, y, z, rz):
        b.box((w, 0.025, h), (0, 0.0125, 0), "wood", 0.008); b.box((w-0.08, 0.008, h-0.08), (0, 0.027, 0), "wood_light")
        for j in range(2):
            for i in range(4):
                px = -w/2+w*(i+.5)/4; pz = h*0.28-j*h*0.46; b.box((0.012, 0.05, 0.012), (px, 0.055, pz), "brass"); b.poly([(px-0.025, 0.032, pz+0.04), (px-0.025, 0.032, pz+0.07), (px+0.025, 0.032, pz+0.07), (px+0.025, 0.032, pz+0.04)], "white")
                if (i+j) % 5 != 3:
                    b.lathe([(0.029, -0.003), (0.039, -0.003), (0.034, 0.004)], (px, 0.062, pz-0.025), 'y', "metal", 7, True, sm=100)
                    for q in range(2+(i+j) % 2):
                        with b.at(px, 0.062+0.008*q, pz-0.055, 0, 0, -16+22*q): b.box((0.011, 0.005, 0.085), (0, 0, -0.045), "brass"); b.box((0.032, 0.006, 0.030), (0, 0, -0.005), "brass", 0, rot=(0, 45, 0)); b.poly([(0.004, 0.003, -0.088), (0.004, 0.003, -0.062), (0.024, 0.003, -0.066), (0.024, 0.003, -0.086)], "brass")
def f_ballchain(b, x, y, z=0, rz=0):
    """The classic. Purely for morale."""
    with b.at(x, y, z, rz):
        b.ell((0.125,)*3, (0, 0, 0.125), "metal_dark", 12 if b.seg > 1 else 10, 7 if b.seg > 1 else 6); b.lathe([(0.022, -0.006), (0.034, 0), (0.022, 0.006), (0.014, 0)], (0.05, 0.02, 0.26), 'y', "metal_worn", 8, True)
        for i in range(7):
            t = i/6; p = V((0.09+0.46*t, 0.05+0.10*math.sin(3*t), max(0.012, 0.20-0.45*t))); b.lathe([(0.015, -0.004), (0.026, -0.004), (0.020, 0.005)], p, 'z' if i % 2 else 'y', "metal_worn", 6, True)
        b.lathe([(0.045, -0.02), (0.056, -0.02), (0.056, 0.02), (0.045, 0.02)], (0.62, 0.08, 0.022), 'z', "metal_worn", 10, True)
    b.crod((x, y, 0), (x, y, 0.24), 0.12, "metal", 6)

# ---------------------------------------------------------------------------------------------- lights
def f_flood(b, x, y, z, rz=0, tilt=-30, s=1.0, mark=True, mat="metal_dark"):
    """Searchlight-style flood lamp on a yoke, beam along local +Y."""
    n = 18 if b.seg > 1 else 12
    with b.at(x, y, z, rz, sc=s):
        b.box((0.10, 0.10, 0.12), (0, 0, 0.06), mat, 0.012); b.box((0.42, 0.04, 0.025), (0, 0, 0.12), mat); [b.box((0.022, 0.05, 0.24), (sx*0.205, 0, 0.23), mat) for sx in (-1, 1)]
        with b.at(0, 0, 0.30, 0, tilt):
            b.lathe([(0, -0.15), (0.07, -0.145), (0.12, -0.10), (0.165, 0.05), (0.182, 0.06), (0.182, 0.11), (0.158, 0.11), (0.15, 0.075)], (0, 0, 0), 'y', mat, n); b.lathe([(0.152, 0.080), (0, 0.095)], (0, 0, 0), 'y', "light_white", n)
            if b.seg > 1: [b.lathe([(0.10+0.022*i, -0.115+0.05*i), (0.135+0.022*i, -0.115+0.05*i), (0.135+0.022*i, -0.105+0.05*i), (0.10+0.022*i, -0.105+0.05*i)], (0, 0, 0), 'y', mat, 12, True) for i in range(3)]
            for q in (-0.06, 0.06): b.box((0.32, 0.006, 0.010), (0, 0.113, q), "metal_worn"); b.box((0.010, 0.006, 0.32), (q, 0.113, 0), "metal_worn")
            [b.cyl(0.028, 0.03, (sx*0.19, 0, 0), "metal_worn", 6, 'x') for sx in (-1, 1)]
            if mark: b.mark("lamp", 0, 0.14, 0)
def f_bulkhead(b, x, y, z, rz=0, mark=True, s=1.0):
    """Caged oval bulkhead lamp on a wall (back at -Y) or, with b.at(rx=...), a ceiling."""
    with b.at(x, y, z, rz, sc=s):
        b.box((0.30, 0.05, 0.18), (0, 0.025, 0), "metal_dark", 0.02); old = b.M; b.M = b.M @ T(0, 0.05, 0) @ Matrix.Diagonal((0.12, 0.075, 0.07, 1)) @ T(rx=-90); b.lathe([(1, 0), (0.80, 0.6), (0, 1)], (0, 0, 0), 'z', "light_white", 10, sm=80); b.M = old
        for q in (-0.05, 0.05): b.pipe([(q, 0.05, -0.085), (q, 0.125, -0.045), (q, 0.125, 0.045), (q, 0.05, 0.085)], 0.007, "metal_dark", 3)
        b.pipe([(-0.14, 0.05, 0), (-0.09, 0.13, 0), (0.09, 0.13, 0), (0.14, 0.05, 0)], 0.007, "metal_dark", 3)
        if mark: b.mark("lamp", 0, 0.16, 0)
def f_tubelight(b, x, y, z, rz=0, L=1.2, mark=True, drop=0.0):
    """Fluorescent batten under a ceiling at height z."""
    with b.at(x, y, z-drop, rz):
        if drop: [b.rod((sx*L*0.35, 0, 0), (sx*L*0.35, 0, drop), 0.006, "metal_dark", 4) for sx in (-1, 1)]
        b.box((L, 0.16, 0.05), (0, 0, -0.025), "white", 0.01, taper=(1, 1)); [b.rod((-L/2+0.05, y_, -0.07), (L/2-0.05, y_, -0.07), 0.018, "light_white", 8) for y_ in (-0.04, 0.04)]; [b.box((0.04, 0.14, 0.06), (sx*(L/2-0.03), 0, -0.06), "white", 0.006) for sx in (-1, 1)]
        if mark: b.mark("lamp", 0, 0, -0.10, rx=-90)

def f_mapwall(b, w=1.6, h=1.1, seed=3, frame="wood"):
    """Wall / table map: coloured patches, roads, river, pins (centre at origin, faces +Y, back at y 0)."""
    r = random.Random(seed); b.box((w, 0.02, h), (0, 0.01, 0), "white", 0.0)
    for x in (-1, 1): b.box((0.05, 0.04, h+0.1), (x*(w/2+0.02), 0.02, 0), frame, 0.008)
    for z in (-1, 1): b.box((w+0.09, 0.04, 0.05), (0, 0.02, z*(h/2+0.02)), frame, 0.008)
    P = lambda pts, m, y: b.poly([(x, y, z) for x, z in pts][::-1] if sum((q[0]-p[0])*(q[1]+p[1]) for p, q in zip(pts, pts[1:]+pts[:1])) < 0 else [(x, y, z) for x, z in pts], m)
    P([(-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)], "plaster_b", 0.0215)
    P([(-w/2, -h/2), (w/2, -h/2), (w/2, -h*0.27), (w*0.22, -h*0.33), (0, -h*0.24), (-w*0.25, -h*0.36), (-w/2, -h*0.30)], "plaster_c", 0.0225)
    for i in range(7):
        cx, cz, q = r.uniform(-w*.38, w*.38), r.uniform(-h*.12, h*.38), r.uniform(.08, .16)*w; P([(cx+q*r.uniform(.6, 1.1)*math.cos(a), max(-h/2, min(h/2, cz+q*0.7*r.uniform(.6, 1.1)*math.sin(a)))) for a in [2*math.pi*j/7 for j in range(7)]], "leaf" if i % 2 else "leaf_yellow", 0.0225+0.0004*i)
    def road(pts, m, q, y):
        for a, c in zip(pts, pts[1:]): d = V((c[0]-a[0], c[1]-a[1])).normalized()*q; P([(a[0]+d.y, a[1]-d.x), (c[0]+d.y, c[1]-d.x), (c[0]-d.y, c[1]+d.x), (a[0]-d.y, a[1]+d.x)], m, y)
    road([(-w/2, h*.05), (-w*.2, h*.12), (w*.05, -h*.05), (w*.3, h*.08), (w/2, h*.02)], "red", 0.008, 0.0265); road([(-w*.1, h/2), (-w*.05, h*.2), (w*.05, -h*.05), (w*.02, -h*.25)], "red", 0.006, 0.0262); road([(w*.3, h*.08), (w*.28, h*.45)], "wood_dark", 0.004, 0.026)
    for i in range(5): x, z = r.uniform(-w*.4, w*.4), r.uniform(-h*.2, h*.4); b.box((0.030, 0.03, 0.030), (x, 0.04, z), "red" if i % 2 else "blue", 0)
def f_rack(b, H=1.95, W=0.62, D=0.72, seed=0, body="metal_dark"):
    """Equipment rack with blinkenlights, front +Y."""
    r = random.Random(seed+5); b.box((W, D, H), (0, 0, H/2), body, 0.01); z = 0.12
    while z < H-0.12:
        h = r.choice((0.09, 0.14, 0.18, 0.27)); h = min(h, H-0.08-z); m = r.choice(("metal_worn", "paint_light", "metal", "metal_worn")); b.box((W-0.08, 0.03, h-0.012), (0, D/2+0.004, z+h/2), m); k_ = r.randint(0, 3)
        q = D/2+0.0205; rect = lambda x0, x1, z0, z1, mm: b.poly([(x0, q, z0), (x0, q, z1), (x1, q, z1), (x1, q, z0)], mm)
        for i in range(r.randint(1, 4)): x = -W/2+0.09+0.035*i; rect(x, x+0.016, z+h/2-0.008, z+h/2+0.008, r.choice(("light_red", "light_amber", "light_amber", "green")))
        if k_ == 0: [rect(0.0, 0.2, z+0.02+0.02*i, z+0.03+0.02*i, "black") for i in range(max(1, int((h-0.03)/0.02)))]
        elif k_ == 1 and h > 0.1: rect(0.0, 0.18, z+0.025, z+h-0.035, "black"); rect(0.01, 0.17, z+0.035, z+h-0.045, "light_amber")
        elif k_ == 2: [b.cyl(0.018, 0.03, (0.02+0.06*i, D/2+0.02, z+h/2), "black", 6, 'y') for i in range(3)]
        z += h+0.008
    b.cbx(-W/2, W/2, -D/2, D/2, 0, H, "metal")
def f_console(b, L=3.2, seed=1, screens=3, top=1.22, body="polymer_green", desk="wood_light"):
    """Operator console: cabinets, worktop (z 0.77), sloped instrument panel. User at +Y, back at -Y."""
    r = random.Random(seed); D = 0.85; y0, z0, y1, z1 = 0.03, 0.80, 0.03-(top-0.80)*0.42, top
    b.box((L, 0.60, 0.72), (0, -0.10, 0.36), body, 0.01); b.box((L+0.04, D, 0.05), (0, 0, 0.745), desk, 0.012); n = max(2, round(L/0.7))
    for i in range(n): x = -L/2+L*(i+.5)/n; b.box((L/n-0.05, 0.02, 0.56), (x, 0.205, 0.39), "metal_worn", 0.006); b.box((0.12, 0.025, 0.02), (x, 0.22, 0.60), "metal")
    b.extr([(-D/2+0.02, 0.77), (y0, 0.77), (y0, z0), (y1, z1), (-D/2+0.02, z1+0.05)], 'x', -L/2+0.02, L/2-0.02, body); h = math.hypot(z1-z0, y0-y1)
    with b.at(0, (y0+y1)/2, (z0+z1)/2, 0, math.degrees(math.atan2(y0-y1, z1-z0))):
        rect = lambda x0, x1, q0, q1, m, y=0.006: b.poly([(x0, y, q0), (x0, y, q1), (x1, y, q1), (x1, y, q0)], m)
        rect(-L/2+0.06, L/2-0.06, -h/2+0.02, h/2-0.02, "metal_dark", 0.003); xs = [-L/2+L*(i+.5)/screens for i in range(screens)]
        for i, x in enumerate(xs):
            w = min(0.40, h*1.05); q = h*0.40
            if i % 2 == 0:                                                                     # round scope
                b.lathe([(q*0.98, 0), (q*0.98, 0.035), (q*0.80, 0.035), (q*0.78, 0.012), (0, 0.016)], (x, 0, 0), 'y', "metal_worn", 14, mats=["metal_worn"]*3+["green"]); b.beam((x, 0.017, 0), (x+q*0.6, 0.017, q*0.42), 0.006, 0.012, "light_amber", up=(0, 1, 0)); [b.box((0.018, 0.012, 0.018), (x+q*a, 0.016, q*c), "light_amber") for a, c in ((-0.3, 0.35), (0.2, -0.4), (-0.45, -0.2))]
            else: b.box((w, 0.05, h*0.80), (x, 0.012, 0), "metal_worn", 0.012); rect(x-w/2+0.03, x+w/2-0.03, -h*0.33, h*0.33, "black", 0.0385); [rect(x-w/2+0.06, x-w/2+0.06+r.uniform(0.08, w-0.14), h*0.24-0.045*j, h*0.24-0.045*j+0.018, "light_amber", 0.0395) for j in range(max(2, int(h/0.075)))]
        for i in range(screens+1):                                                                # switch fields between the screens
            c = -L/2+L*i/screens; c = max(-L/2+0.15, min(L/2-0.15, c))
            for j in range(3):
                for q in range(3): rect(c-0.07+0.055*q, c-0.035+0.055*q, h*0.28-j*h*0.25-0.018, h*0.28-j*h*0.25+0.018, r.choice(("light_red", "light_amber", "white", "green", "metal", "metal", "red")), 0.010)
    b.cbx(-L/2, L/2, -D/2, D/2, 0, 0.77, "metal"); b.cbx(-L/2, L/2, -D/2, y1+0.04, 0.77, top+0.05, "metal")
def f_tyre(b, r=0.34, w=0.22, rim=0.19, axis='z', loc=(0, 0, 0), seg=16, rimmat=None):
    """Lying (axis z) or standing tyre, centred on loc."""
    b.lathe([(rim, -w*0.36), (rim+0.03, -w/2), (r*0.90, -w/2), (r, -w*0.30), (r, w*0.30), (r*0.90, w/2), (rim+0.03, w/2), (rim, w*0.36)], loc, axis, "rubber", seg, True, sm=50)
    if rimmat: b.lathe([(0, -w*0.05), (rim*0.55, -w*0.05), (rim*0.75, w*0.12), (rim+0.004, w*0.20), (rim+0.004, w*0.34)], loc, axis, rimmat, seg); b.lathe([(rim+0.004, -w*0.30), (rim*0.6, -w*0.12), (0, -w*0.12)], loc, axis, rimmat, seg)
def f_toolcart(b, mat="red"):
    b.box((0.70, 0.42, 0.62), (0, 0, 0.45), mat, 0.012); b.box((0.74, 0.46, 0.04), (0, 0, 0.79), "metal_dark", 0.01)
    for i, z in enumerate((0.24, 0.40, 0.53, 0.66)): b.box((0.64, 0.02, 0.11 if i else 0.17), (0, 0.215, z), mat, 0.006); b.box((0.50, 0.025, 0.018), (0, 0.23, z+0.03), "metal")
    for x in (-0.28, 0.28): [b.cyl(0.055, 0.035, (x, y, 0.055), "rubber", 8, 'x') for y in (-0.15, 0.15)]
    b.rod((-0.40, -0.16, 0.74), (-0.40, 0.16, 0.74), 0.013, "metal", 6); b.beam((0.05, -0.05, 0.825), (0.24, 0.07, 0.825), 0.03, 0.018, "chrome"); b.cyl(0.05, 0.10, (-0.2, 0.05, 0.86), "blue", 8)
    b.cbx(-0.37, 0.37, -0.23, 0.23, 0.1, 0.81, "sheet")
def f_lantern(b, x, y, z, rz=0):
    """Paraffin lantern."""
    with b.at(x, y, z, rz):
        b.lathe([(0, 0), (0.07, 0), (0.075, 0.05), (0.045, 0.07), (0, 0.07)], (0, 0, 0), 'z', "red", 10); b.lathe([(0.042, 0.07), (0.055, 0.12), (0.040, 0.19), (0, 0.19)], (0, 0, 0), 'z', "light_amber", 10); b.lathe([(0.05, 0.19), (0.055, 0.21), (0.03, 0.25), (0, 0.26)], (0, 0, 0), 'z', "red", 10)
        for sx in (-1, 1): b.rod((sx*0.07, 0, 0.04), (sx*0.055, 0, 0.21), 0.006, "metal_worn", 4, cap=False)
        b.pipe([(-0.05, 0, 0.21), (-0.04, 0, 0.29), (0, 0, 0.32), (0.04, 0, 0.29), (0.05, 0, 0.21)], 0.004, "metal_worn", 3)
def valve_wheel(b, loc, r=0.13, axis='y', mat="red"):
    b.lathe([(r-0.014, -0.012), (r+0.010, -0.012), (r+0.010, 0.012), (r-0.014, 0.012)], loc, axis, mat, 12, True); L = V(loc); u, v = {'y': ((1, 0, 0), (0, 0, 1)), 'x': ((0, 1, 0), (0, 0, 1)), 'z': ((1, 0, 0), (0, 1, 0))}[axis]
    for q in (V(u), V(v)): b.rod(L-q*r, L+q*r, 0.010, mat, 4, cap=False)
def grid(b, U, W, fn, mat, both=True, sm=50):
    """Sheet over explicit parameter lists: fn(u, w) -> point; mat = name or fn(i, j) -> name / None (hole)."""
    nu, nw = len(U)-1, len(W)-1; b.surf(lambda u, v: fn(U[round(u*nu)], W[round(v*nw)]), nu, nw, mat if isinstance(mat, str) else (lambda u, v: mat(int(u*nu), int(v*nw))), both, sm)
def f_fan(b, x, y, z, rz=0):
    with b.at(x, y, z, rz): b.cyl(0.10, 0.02, (0, 0, 0.01), "white", 10); b.rod((0, 0, 0.02), (0, 0, 0.26), 0.012, "white", 6); b.lathe([(0.14, -0.03), (0.15, 0), (0.14, 0.03), (0.13, 0)], (0, 0.03, 0.34), 'y', "metal", 12, True); [b.box((0.08, 0.008, 0.10), (0.065*math.cos(a), 0.03, 0.34+0.065*math.sin(a)), "blue", rot=(18, -math.degrees(a)+90, 0)) for a in (0.3, 2.4, 4.5)]
def f_dish(b, r=0.6, mat="white", seg=16, depth=0.28):
    """Parabolic dish, axis along +Y, origin at the back mount."""
    b.lathe([(0, 0.06), (r*0.45, 0.06+depth*0.22), (r*0.8, 0.06+depth*0.65), (r, 0.06+depth), (r*1.02, 0.05+depth), (r*0.8, 0.03+depth*0.62), (r*0.42, 0.03+depth*0.16), (0, 0.02)], (0, 0, 0), 'y', mat, seg, g=0.3)
    for i in range(3): a = 2*math.pi*i/3+0.5; b.rod((r*0.92*math.cos(a), 0.06+depth*0.9, r*0.92*math.sin(a)), (0, 0.06+r*0.95, 0), 0.010, "metal_dark", 4, cap=False)
    b.cyl(0.05, 0.10, (0, 0.06+r*0.95, 0), "metal_dark", 8, 'y'); b.box((0.12, 0.10, 0.12), (0, -0.02, 0), "metal_dark", 0.01)
def f_conference(b, L=2.6, W=1.15, n=None):
    f_table(b, L, W, 0.75, "wood", "wood_dark", n=2 if b.seg == 0 else 4); n = n or max(2, round(L/0.75))
    for s in (-1, 1):
        for i in range(n):
            with b.at(-L/2+L*(i+.5)/n, s*(W/2+0.22), 0, 180 if s > 0 else 0): f_chair(b)
def f_safe(b):
    b.box((0.60, 0.55, 0.75), (0, 0, 0.39), "metal_dark", 0.02); b.box((0.50, 0.03, 0.63), (0, 0.28, 0.39), "metal_worn", 0.01); b.cyl(0.055, 0.05, (0.10, 0.31, 0.44), "metal", 12, 'y'); [b.rod((-0.10, 0.33, 0.44), (-0.10+0.09*math.cos(a), 0.33, 0.44+0.09*math.sin(a)), 0.010, "brass", 5) for a in (0.5, 2.6, 4.7)]; b.cyl(0.02, 0.06, (-0.10, 0.31, 0.44), "brass", 8, 'y'); b.cbx(-0.3, 0.3, -0.275, 0.29, 0, 0.77, "metal")
def f_sofa(b, L=1.9, mat="leather", leg="wood_dark", n=3):
    D = 0.86; q = max(1, b.seg); w = (L-0.36)/n
    b.box((L-0.08, D-0.10, 0.20), (0, -0.02, 0.21), mat, 0.03, seg=q); b.box((L-0.10, 0.20, 0.58), (0, -D/2+0.12, 0.56), mat, 0.07, rot=(9, 0, 0), seg=q)
    for i in range(n):
        x = -L/2+0.18+w*(i+.5); b.box((w-0.012, D-0.30, 0.17), (x, 0.07, 0.385-0.010*(i % 2)), mat, 0.05, seg=q, rot=(0, 0.8*(1-i), 0)); b.box((w-0.02, 0.17, 0.40), (x, -D/2+0.27, 0.62), mat, 0.06, rot=(12, 0, 0), seg=q)
    for s in (-1, 1): b.box((0.20, D-0.04, 0.42), (s*(L/2-0.10), 0, 0.36), mat, 0.07, seg=q); b.cyl(0.09, D-0.05, (s*(L/2-0.10), 0, 0.57), mat, 12, 'y', bev=0.02 if b.seg > 1 else 0)
    for x in (-1, 1): [b.cyl(0.028, 0.12, (x*(L/2-0.12), y, 0.06), leg, 6, r2=0.04) for y in (-D/2+0.12, D/2-0.12)]
    b.cbx(-L/2, L/2, -D/2, D/2, 0.08, 0.46, "wood"); b.cbx(-L/2, L/2, -D/2, -D/2+0.3, 0.46, 0.88, "wood"); [b.cbx(s*(L/2-0.1)-0.1, s*(L/2-0.1)+0.1, -D/2, D/2, 0.46, 0.64, "wood") for s in (-1, 1)]

# ---------------------------------------------------------------------------------------------- field fortification parts
def bag(b, M, L=0.60, W=0.36, H=0.20, mat="sandbag", rnd=None, lite=False):
    """One sagging sandbag, long axis X, resting on z = 0 of matrix M. 76 tris (lite: 44)."""
    r = rnd or b.rnd; u = r.uniform; vs = []; fs = []; n = 6 if lite else 8; lean = u(-.05, .05); fat = u(.94, 1.08); hh = H*u(.94, 1.08); rg = ((-1, .80, .30, .36), (-.74, 1.0, .86, .47), (0, 1.02*fat, 1.0, .5), (.74, 1.0, .86, .47), (1, .80, .30, .36))
    if lite: rg = ((-1, .82, .34, .38), (-.62, 1.04, 1.02, .48), (.62, 1.04, 1.02, .48), (1, .82, .34, .38))
    for t, w, h, z in rg:
        jy = u(-.02, .02); jz = u(-.03, .03)*H; e = 1+u(-.04, .04)
        for i in range(n):
            a = 2*math.pi*(i+(0 if lite else .5))/n; c, s = math.cos(a), math.sin(a)
            y = math.copysign(abs(c)**.70, c)*W/2*w*e; q = math.copysign(abs(s)**.80, s)*hh/2*h
            vs.append(V((t*L/2+lean*y*(1 if t else 0), y+jy, hh*z+jz+q)))
    m = len(rg)
    for j in range(m-1): fs += [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i) for i in range(n)]
    fs += [tuple(range(n-1, -1, -1)), tuple(range((m-1)*n, m*n))]; b.v.add(vs, fs, mat, b.M @ M, True, 180, 0.0)
def bag_run(b, L, layers, H=0.185, bagL=0.62, bagW=0.38, mat="sandbag", path=None, ends=True, gap=None, base=0.0, taper=True, lite=False, c0=0):
    """Stacked courses along +X from -L/2..L/2 (or along path(s) -> (x, y, yaw_deg)). layers = list of rows per course,
    'h' = header course (bags laid across). gap(s0, s1, course) -> True leaves a bag out."""
    r = b.rnd; path = path or (lambda s: (s, 0.0, 0.0)); ph = [r.uniform(0, 6.3) for _ in range(3)]
    for c, kind in enumerate(layers):
        z = base+c*H; w = 1.0
        if kind == 'h': step, wid = bagW*0.98, None
        else: step, wid = bagL*0.985, kind
        n = max(1, round(L/step)); st = L/n; off = ((c+c0) % 2)*0.5
        cells = [((i-off)*st, (i+1-off)*st) for i in range(n+(1 if off else 0))]
        for s0, s1 in cells:
            s0, s1 = max(0, s0), min(L, s1)
            if s1-s0 < 0.1 or (gap and gap(s0-L/2, s1-L/2, c)): continue
            s = (s0+s1)/2-L/2; x, y, yaw = path(s); sag = 0.016*math.sin(s*2.3+ph[0])+0.010*math.sin(s*5.1+ph[1]+c)
            if kind == 'h': bag(b, T(x, y, z+sag, yaw+90+r.uniform(-5, 5), r.uniform(-3, 3), r.uniform(-2, 2)), bagW*2.02, (s1-s0)*1.10, H*1.22, mat, lite=lite); continue
            for q in range(kind):
                o = (q-(kind-1)/2)*bagW*0.98; M = T(x, y, z+sag+r.uniform(-.006, .006), yaw) @ T(r.uniform(-.012, .012), o+r.uniform(-.014, .014), 0, r.uniform(-4, 4), r.uniform(-4, 4), r.uniform(-2.5, 2.5))
                bag(b, M, (s1-s0)*1.05, bagW*1.05, H*1.22, mat, lite=lite)

def coil(b, p0, p1, rad=0.30, pitch=0.30, seg=12, r=0.007, mat="metal", barb=True, sag=0.0, cls="metal", squash=1.0, phase=0.0, up=(0, 0, 1), every=2):
    """Razor-wire concertina between two points: one helix (3-sided wire) with blade barbs. Collision = five thin rods."""
    p0, p1 = V(p0), V(p1); d = p1-p0; L = d.length; d.normalize(); s = d.cross(V(up)).normalized(); u = s.cross(d); n = max(2, round(L/pitch)); N = n*seg; P = []
    for i in range(N+1):
        a = 2*math.pi*i/seg+phase; t = i/N; wob = 1+0.05*math.sin(i*0.9)+0.04*math.sin(i*0.37+1)
        P.append(p0+d*(L*t+0.35*pitch*math.sin(a)*(1 if (i//seg) % 2 else -1)*0.6)+(s*math.cos(a)+u*math.sin(a)*squash)*rad*wob-V((0, 0, 1))*sag*math.sin(math.pi*t))
    b.pipe(P, r, mat, 3)
    if barb:
        for i in range(1, N, every):
            t = (P[i+1]-P[i-1]).normalized(); c = p0+d*(P[i]-p0).dot(d); o = (P[i]-c).normalized(); w = 0.030
            q = [P[i]-t*w+o*w*0.8, P[i]-t*w*0.25, P[i]-t*w-o*w*0.8, P[i]+t*w-o*w*0.8, P[i]+t*w*0.25, P[i]+t*w+o*w*0.8]
            b.poly([q[0], q[1], q[2]], mat, True); b.poly([q[3], q[4], q[5]], mat, True)
    if cls:
        for i in range(5): a = 2*math.pi*(i+.25)/5; o = (s*math.cos(a)+u*math.sin(a)*squash)*rad*0.95; b.crod(p0+o, p1+o, 0.012, cls, 3)

def rocks(b, n, fn, smin=0.05, smax=0.16, mat="rock"):
    for i in range(n):
        p = fn(b.rnd); q = b.rnd.uniform(smin, smax); b.ell((q, q*b.rnd.uniform(.6, .95), q*b.rnd.uniform(.45, .75)), p, mat, 6, 4, rot=(b.rnd.uniform(-20, 20), b.rnd.uniform(-20, 20), b.rnd.uniform(0, 180)))
def turf(b, X_, Y_, H, dirt=0.18, jit=0.32, seed=1.0, base="leaf", alt="leaf", bare="dirt", both=False):
    """Grassy ground skin z = H(x, y) over a jittered triangle grid; material patches follow smooth noise, so they look natural."""
    r = b.rnd; nx, ny = len(X_), len(Y_); P = []
    for i, x in enumerate(X_):
        for j, y in enumerate(Y_):
            if 0 < i < nx-1: x2 = x+r.uniform(-jit, jit)*min(x-X_[i-1], X_[i+1]-x)
            else: x2 = x
            y2 = y+r.uniform(-jit, jit)*min(y-Y_[j-1], Y_[j+1]-y) if 0 < j < ny-1 else y
            P.append(V((x2, y2, H(x2, y2))))
    fs, mm = [], []
    N = lambda x, y: 0.5+0.28*math.sin(x*1.9+seed*3+1.3*math.sin(y*1.1+seed))+0.24*math.sin(y*2.3-seed+1.1*math.sin(x*1.7))+r.uniform(-.12, .12)
    for i in range(nx-1):
        for j in range(ny-1):
            a, c, d, e = i*ny+j, (i+1)*ny+j, (i+1)*ny+j+1, i*ny+j+1
            for f in (((a, c, d), (a, d, e)) if r.random() < .5 else ((a, c, e), (c, d, e))):
                m = (P[f[0]]+P[f[1]]+P[f[2]])/3; q = N(m.x, m.y); fs.append(f); mm.append(bare if q < dirt else alt if q > 0.88 else base)
    b.v.add(P, fs, mm, b.M, False, 75)
    if both: b.v.add(P, [tuple(reversed(f)) for f in fs], mm, b.M, False, 75)
def grass(b, pts, h=0.28, mat="leaf", n=5, spread=0.12):
    """Little blade tufts (double-sided triangles) to break up earth mounds."""
    for p in pts:
        p = V(p)
        for i in range(n):
            a = b.rnd.uniform(0, 6.28); o = V((math.cos(a), math.sin(a), 0)); q = p+o*b.rnd.uniform(0, spread); w = o.cross(V((0, 0, 1)))*0.02; hh = h*b.rnd.uniform(.6, 1.15)
            b.poly([q-w, q+w, q+o*hh*0.45+V((0, 0, hh))], mat, True)
