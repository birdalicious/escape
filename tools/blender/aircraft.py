"""Aircraft for Armoured Assault (docs/ASSET_SPEC.md section 5).   bpython tools/blender/aircraft.py [name ...] [--fast]
Blender space: +Y forward, +X right, +Z up. Origin on the ground under the rotor mast / centre of mass.

How the models are built
  Body   lofted fuselage described by a few key stations (half width, top, bottom, widest height, squareness)
  Hull   the solid made from a Body; `hollow` carves the cabin, `window`/`door` cut openings. Panes are a single sheet of glass
         lying in the skin, their rims get a trim strip, so cockpits are really looked out of
  Wing   airfoil surface from (span, leading edge, chord, height, thickness) keys; `piece` = part of the chord, `flap` = hinged surface
  vision() / seats_ok() ray-check every pilot's view and the head room over every seat
Door guns and turrets rest pointing forward (+Y) with level barrels, so yaw/pitch work like on every other turret."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as k, bpy, bmesh
import numpy as np
from scipy.interpolate import PchipInterpolator
from mathutils import Vector as V, Matrix, Euler
from mathutils.bvhtree import BVHTree

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "vehicles")
FAST = "--fast" in sys.argv
pi, sin, cos = math.pi, math.sin, math.cos
def rad(d): return math.radians(d)
def lerp(a, b, t): return a+(b-a)*t

# =============================================================== low level mesh helpers
def raw(name, verts, faces, material, smooth=True):
    """Mesh from data, keeping the winding exactly as given (for open sheets)."""
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    me.materials.append(k.mat(material))
    for p in me.polygons: p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob

def drop(*obs):
    for o in obs: bpy.data.objects.remove(o, do_unlink=True)

def _extent(ob):
    c = np.empty(len(ob.data.vertices)*3); ob.data.vertices.foreach_get("co", c); c = c.reshape(-1, 3) if len(c) else np.zeros((1, 3))
    bm = bmesh.new(); bm.from_mesh(ob.data); v = bm.calc_volume(signed=True); bm.free(); return c.min(0), c.max(0), v

def boolean(ob, others, op='DIFFERENCE', keep=False):
    """Exact boolean that keeps every operand's own materials. Verified: a wrong result (coincident planes confuse the solver) is retried
    with the cutter nudged by a millimetre."""
    for c in others:
        if ob.location.length > 0 or ob.rotation_euler != Euler((0, 0, 0)): bpy.context.view_layer.update()
        old = ob.data.copy(); lo, hi, vol = _extent(ob); home = c.location.copy()
        for t in range(5):
            m = ob.modifiers.new("b", 'BOOLEAN'); m.operation = op; m.object = c; m.solver = 'EXACT'; m.material_mode = 'TRANSFER'
            k.apply_mods(ob); l2, h2, v2 = _extent(ob)
            if (l2 >= lo-1e-3).all() and (h2 <= hi+1e-3).all() and -1e-6 <= v2 <= vol+1e-6 and (op == 'DIFFERENCE' or len(ob.data.polygons)): break
            ob.data = old.copy(); c.location = home+V((0.0011*(t+1), -0.0013*(t+1), 0.0009*(t+1)))
        else: raise RuntimeError(f"boolean {op} of {ob.name} with {c.name} failed")
        c.location = home
        if not keep: drop(c)
    return ob

def aim(ob, d):
    """Flip an open sheet so that it faces direction d."""
    n = V((0, 0, 0))
    for p in ob.data.polygons: n += p.normal*p.area
    if n.dot(V(d)) < 0: ob.data.flip_normals()
    return ob

def merge(obs, name="part", origin=(0, 0, 0)): return k.join(obs, name, origin)

def mirrored(obs):
    """The parts plus their mirror images across x = 0."""
    obs = [o for o in obs if o is not None]; return obs + [k.mirror(o) for o in obs]

def rnd(pts, r, n=3):
    """Round the corners of a 2D polygon. r may be one radius or one per corner."""
    o = []; N = len(pts)
    for i in range(N):
        p = np.array(pts[i], float); a = np.array(pts[i-1], float)-p; b = np.array(pts[(i+1) % N], float)-p
        la, lb = np.linalg.norm(a), np.linalg.norm(b); a /= la; b /= lb; rr = r[i] if isinstance(r, (list, tuple)) else r
        ang = math.acos(max(-1, min(1, float(a@b)))); d = min(rr/max(math.tan(ang/2), 1e-3), la*0.46, lb*0.46)
        if d < 1e-4: o.append(tuple(p)); continue
        for j in range(n+1): t = j/n; o.append(tuple((1-t)**2*(p+a*d)+2*t*(1-t)*p+t*t*(p+b*d)))
    return o

def rect(x0, x1, y0, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

def slab(name, pts, a0, a1, plane='yz', material="black"):
    """Closed prism of a 2D polygon between two positions along the plane normal (cutters, plain plates)."""
    def to3(a, b, s): return {'yz': (s, a, b), 'xz': (a, s, b), 'xy': (a, b, s)}[plane]
    n = len(pts); vs = [to3(a, b, a0) for a, b in pts]+[to3(a, b, a1) for a, b in pts]
    return k.from_data(name, vs, [tuple(range(n)), tuple(range(2*n-1, n-1, -1))]+[(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)], material)

def solid(pts, thick, at, plane='yz', material="paint", bevel=0.01, seg=1):
    """Bevelled plate: 2D polygon extruded by `thick` around `at` along the plane normal."""
    return k.prism("solid", pts, thick, {'yz': (at, 0, 0), 'xz': (0, at, 0), 'xy': (0, 0, at)}[plane], plane, material, bevel, seg)

def beam(p0, p1, w, h, material="paint", up=(0, 0, 1), bevel=0.006, seg=1, taper=1.0):
    """Rectangular bar between two points: w across, h along `up`."""
    p0, p1 = V(p0), V(p1); t = (p1-p0).normalized(); s = t.cross(V(up))
    if s.length < 1e-3: s = t.cross(V((0, 1, 0)))
    s.normalize(); u = s.cross(t); vs = []
    for p, q in ((p0, 1.0), (p1, taper)): vs += [p+s*(a*w/2*q)+u*(b*h/2*q) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    bm = bmesh.new(); bv = [bm.verts.new(v) for v in vs]
    for f in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)): bm.faces.new([bv[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); k._bevel(bm, min(bevel, w*0.4, h*0.4), seg)
    return k.from_bm(bm, "beam", material)

def rod(p0, p1, r, material="metal_dark", seg=10, r2=None):
    return k.pipe("rod", [p0, p1], [r, r if r2 is None else r2], material, seg)

def fair(p0, p1, chord, thick, material="paint", chord2=None, thick2=None, seg=12, y=(0, 1, 0)):
    """Streamlined strut: elliptical section, long axis along `y`."""
    p0, p1 = V(p0), V(p1); t = (p1-p0).normalized(); f = V(y); s = t.cross(f).normalized(); rs = []
    for p, c, th in ((p0, chord, thick), (p1, chord2 or chord, thick2 or thick)): rs.append([p+f*(cos(2*pi*i/seg)*c/2)+s*(sin(2*pi*i/seg)*th/2) for i in range(seg)])
    return k.loft("fair", rs, material)

def on(ob, p, n, fwd=(0, 1, 0)):
    """Stand a part (modelled on the XY plane, +Z up) on a surface point with normal n; its +Y turns towards fwd."""
    n = V(n).normalized(); f = V(fwd); f = f-n*f.dot(n)
    if f.length < 1e-3: f = V((0, 0, 1))-n*n.z
    f.normalize(); x = f.cross(n); ob.matrix_world = Matrix((x, f, n)).transposed().to_4x4(); ob.location = V(p); return ob

def place(ob, loc=(0, 0, 0), rot=(0, 0, 0)):
    ob.location = V(loc); ob.rotation_euler = Euler([rad(a) for a in rot]); return ob

def band(pts, nrm, w, h, material="rubber", closed=True, sink=0.010, shift=0.0, flat=False):
    """Low strip along a path lying on a surface (window rubbers, door seams, straps). flat = just a painted line."""
    P = [V(p) for p in pts]; n = len(P); N = [V(q).normalized() for q in nrm]; b = min(w*0.28, h*0.9); vs = []; fs = []
    prof = [(-w/2, h), (w/2, h)] if flat else [(-w/2, -sink), (-w/2+b*0.6, h), (w/2-b*0.6, h), (w/2, -sink)]
    for i in range(n):
        a = P[i]-P[i-1] if closed or i > 0 else V((0, 0, 0)); c = P[(i+1) % n]-P[i] if closed or i < n-1 else V((0, 0, 0))
        a = a.normalized() if a.length > 1e-7 else c.normalized(); c = c.normalized() if c.length > 1e-7 else a
        t = (a+c); t = t.normalized() if t.length > 1e-5 else c; m = 1/max(0.62, t.dot(a)); s = t.cross(N[i]).normalized(); u = s.cross(t)
        vs += [P[i]+s*(x*m+shift)+u*z for x, z in prof]
    q = len(prof)
    for i in range(n if closed else n-1):
        j = (i+1) % n
        for e in range(q-1): fs.append((i*q+e, i*q+e+1, j*q+e+1, j*q+e))
    if not closed and not flat: fs += [tuple(range(q-1, -1, -1)), tuple((n-1)*q+e for e in range(q))]
    return raw("band", vs, fs, material)

def loops(ob, tol=0.0045, near=0.018):
    """Ordered boundary loops of an open sheet as (points, normals), with needless points removed."""
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.normal_update(); W = ob.matrix_world; nxt = {}
    for e in bm.edges:
        if len(e.link_faces) == 1:
            for l in e.link_faces[0].loops:
                if l.edge == e: nxt[l.vert] = l.link_loop_next.vert
    out = []
    while nxt:
        st, _ = next(iter(nxt.items())); L = [st]; c = nxt.pop(st)
        while c != st and c in nxt: L.append(c); c = nxt.pop(c)
        P = [W @ v.co for v in L]; N = [v.normal.copy() for v in L]; i = 0
        while len(P) > 6 and i < len(P):
            a, b, c2 = P[i-1], P[i], P[(i+1) % len(P)]; d = c2-a
            dev = (b-a).cross(d).length/max(d.length, 1e-6)
            if (dev < tol and d.length < 0.45 and (b-a).dot(d) > 0) or (b-a).length < near*0.5: P.pop(i); N.pop(i)
            else: i += 1
        out.append((P, N))
    bm.free(); return out

class Surf:
    """Ray-cast helper: find points on finished geometry to stand details on."""
    def __init__(s, *obs):
        bpy.context.view_layer.update(); vs = []; fs = []
        for o in obs:
            b = len(vs); vs += [o.matrix_world @ v.co for v in o.data.vertices]; fs += [[b+i for i in p.vertices] for p in o.data.polygons]
        s.t = BVHTree.FromPolygons(vs, fs)
    def cast(s, o, d):
        h = s.t.ray_cast(V(o), V(d).normalized())
        if h[0] is None: raise ValueError(f"no surface from {tuple(o)} along {tuple(d)}")
        n = h[1] if h[1].dot(V(d)) < 0 else -h[1]; return h[0], n
    def side(s, y, z, sx=1): return s.cast((sx*12, y, z), (-sx, 0, 0))
    def top(s, x, y): return s.cast((x, y, 15), (0, 0, -1))
    def bot(s, x, y): return s.cast((x, y, -8), (0, 0, 1))
    def front(s, x, z): return s.cast((x, 30, z), (0, -1, 0))
    def back(s, x, z): return s.cast((x, -30, z), (0, 1, 0))
    def outline(s, pts, view, closed=True, w=0.014, h=0.0025, material="paint_dark", flat=True, step=0.10, sx=1, **kw):
        """Project a 2D outline onto the surface as a seam/trim strip. view: side/top/bot/front/back."""
        P = []; n = len(pts)
        for i in range(n if closed else n-1):
            a, b = V((*pts[i], 0)), V((*pts[(i+1) % n], 0)); m = max(1, int((b-a).length/step)); P += [a.lerp(b, j/m) for j in range(m)]
        if not closed: P.append(V((*pts[-1], 0)))
        hits = [(s.side(p.x, p.y, sx) if view == 'side' else getattr(s, view)(p.x, p.y)) for p in P]
        return band([q[0] for q in hits], [q[1] for q in hits], w, h, material, closed, flat=flat, **kw)

def grid(name, x0, x1, y0, y1, z, material, step=0.30, up=1):
    """Finely divided floor/ceiling sheet so baked AO has vertices to live on."""
    nx, ny = max(1, round((x1-x0)/step)), max(1, round((y1-y0)/step)); vs = [(lerp(x0, x1, i/nx), lerp(y0, y1, j/ny), z) for i in range(nx+1) for j in range(ny+1)]
    f = [(i*(ny+1)+j, (i+1)*(ny+1)+j, (i+1)*(ny+1)+j+1, i*(ny+1)+j+1) for i in range(nx) for j in range(ny)]
    return raw(name, vs, f if up > 0 else [q[::-1] for q in f], material)

def floor(B, y0, y1, z, off=0.05, material="metal_dark", step=0.32, dz=0.004, up=1):
    """Cabin floor (or ceiling) sheet following the inside width of the body at height z."""
    ny = max(1, round(abs(y1-y0)/step)); nx = max(2, round(2*B.width((y0+y1)/2, z, -off)/step)); vs = []
    for j in range(ny+1): y = lerp(min(y0, y1), max(y0, y1), j/ny); w = max(0.02, B.width(y, z, -off)); vs += [(lerp(-w, w, i/nx), y, z+dz*up) for i in range(nx+1)]
    f = [(j*(nx+1)+i, j*(nx+1)+i+1, (j+1)*(nx+1)+i+1, (j+1)*(nx+1)+i) for j in range(ny) for i in range(nx)]
    return raw("floor", vs, f if up > 0 else [q[::-1] for q in f], material)

# =============================================================== fuselage
class Body:
    """Fuselage from key stations (y, half width, z top, z bottom, z widest, squareness top, squareness bottom). 2 = ellipse, 5 = boxy."""
    def __init__(s, keys, seg=36):
        K = np.array([tuple(q)+(2.3, 2.3)[len(q)-5:] if len(q) < 7 else tuple(q) for q in keys], float)
        if K[0, 0] < K[-1, 0]: K = K[::-1]
        d = np.diff(K, axis=0); L = np.sqrt(d[:, 0]**2+d[:, 1]**2+0.5*d[:, 2]**2+0.5*d[:, 3]**2)
        s.t = np.concatenate([[0], np.cumsum(np.maximum(L, 1e-5))]); s.f = PchipInterpolator(s.t, K)
        s.tt = np.linspace(0, s.t[-1], 6000); s.yy = s.f(s.tt)[:, 0]; s.yf, s.yb = K[0, 0], K[-1, 0]; s.seg = seg
    def T(s, y): return float(np.interp(-y, -s.yy, s.tt))
    def par(s, y): return s.f(s.T(y))
    @staticmethod
    def _p(q, a, off=0.0):
        y, hw, zt, zb, zm, nt, nb = q; c, sn = cos(a), sin(a); h, n = (zt-zm, nt) if sn >= 0 else (zm-zb, nb)
        r = (abs(c)**n+abs(sn)**n)**(-1/n); return (max(hw+off, 1e-4)*r*c, y, zm+max(h+off, 1e-4)*r*sn)
    def pt(s, y, ang, off=0.0):
        """Surface point. ang (degrees): 0 = right, 90 = top, 180 = left, 270 = bottom; 45 is always the 'corner'."""
        p = V(s._p(s.par(y), rad(ang))); return p+s.nrm(y, ang)*off if off else p
    def nrm(s, y, ang):
        e = 0.02; dy = V(s._p(s.par(min(y+e, s.yf)), rad(ang)))-V(s._p(s.par(max(y-e, s.yb)), rad(ang))); da = V(s._p(s.par(y), rad(ang+1)))-V(s._p(s.par(y), rad(ang-1)))
        n = da.cross(dy).normalized(); q = s.par(y); return n if n.dot(V((cos(rad(ang)), 0, sin(rad(ang))))) >= 0 else -n
    def width(s, y, z, off=0.0):
        """Half width of the section at height z."""
        _, hw, zt, zb, zm, nt, nb = s.par(y); h, n = (zt-zm+off, nt) if z >= zm else (zm-zb+off, nb); q = abs(z-zm)/max(h, 1e-6)
        return 0.0 if q >= 1 else (hw+off)*(1-q**n)**(1/n)
    def solid(s, off=0.0, y0=None, y1=None, n=44, material="paint", seg=None, ys=(), name="body"):
        """Closed solid between stations y0 (front) and y1 (back), skin moved by `off` (a number or a function of y)."""
        ta, tb = (0.0 if y0 is None else s.T(y0)), (s.t[-1] if y1 is None else s.T(y1)); seg = seg or s.seg
        ts = sorted(set([round(ta+(tb-ta)*i/n, 5) for i in range(n+1)]+[round(s.T(y), 5) for y in ys if ta < s.T(y) < tb])); rs = []; keep = [ts[0]]
        for t in ts[1:]:
            if t-keep[-1] > (tb-ta)/n*0.25 or t == ts[-1] or (ys and min(abs(t-s.T(y)) for y in ys) < 1e-4 and t-keep[-1] > 0.02): keep.append(t)
        for t in keep:
            q = s.f(t); d = off(q[0]) if callable(off) else off
            if q[1]+d < 0.012: rs.append([(0, q[0], q[4])])
            else: rs.append([s._p(q, 2*pi*i/seg, d) for i in range(seg)])
        while len(rs[0]) == 1 and len(rs[1]) == 1: rs.pop(0)
        while len(rs[-1]) == 1 and len(rs[-2]) == 1: rs.pop()
        bm = bmesh.new(); bv = [[bm.verts.new(p) for p in r] for r in rs]
        for a, b in zip(bv, bv[1:]):
            m = max(len(a), len(b))
            for i in range(m):
                j = (i+1) % m
                f = (a[0], b[i], b[j]) if len(a) == 1 else (b[0], a[j], a[i]) if len(b) == 1 else (a[i], b[i], b[j], a[j])
                bm.faces.new(f)
        if len(bv[0]) > 1: bm.faces.new(bv[0])
        if len(bv[-1]) > 1: bm.faces.new(bv[-1][::-1])
        return k.from_bm(bm, name, material)
    def patch(s, y0, y1, a0, a1, h=0.012, material="paint", ny=None, na=None, b=0.012, body_off=0.0):
        """Raised access panel hugging the skin between stations y0..y1 and angles a0..a1."""
        ny = ny or max(1, round(abs(y1-y0)/0.22)); na = na or max(1, round(abs(a1-a0)/14)); q = s.par((y0+y1)/2); r = max(0.1, (q[1]+(q[2]-q[3])/2)/2)
        by = b/abs(y1-y0); ba = b/(rad(abs(a1-a0))*r); us = [0, by]+[lerp(by, 1-by, i/ny) for i in range(1, ny)]+[1-by, 1]; ws = [0, ba]+[lerp(ba, 1-ba, i/na) for i in range(1, na)]+[1-ba, 1]
        vs = []; fs = []; m = len(ws)
        for i, u in enumerate(us):
            for j, w in enumerate(ws):
                e = i in (0, len(us)-1) or j in (0, m-1); vs.append(s.pt(lerp(y0, y1, u), lerp(a0, a1, w), body_off+(-0.012 if e else h)))
        for i in range(len(us)-1):
            for j in range(m-1): fs.append((i*m+j, i*m+j+1, (i+1)*m+j+1, (i+1)*m+j))
        o = raw("patch", vs, fs, material); c = o.data.polygons[len(fs)//2]
        if c.normal.dot(s.nrm((y0+y1)/2, (a0+a1)/2)) < 0: o.data.flip_normals()
        return o
    def line(s, pts, w=0.014, h=0.003, material="paint_dark", flat=True, closed=False, step=0.30, **kw):
        """Seam along (y, angle) waypoints."""
        P = []; n = len(pts)
        for i in range(n if closed else n-1):
            (y0, a0), (y1, a1) = pts[i], pts[(i+1) % n]; m = max(1, int((s.pt(y0, a0)-s.pt(y1, a1)).length/step), int(abs(a1-a0)/14.5)); P += [(lerp(y0, y1, j/m), lerp(a0, a1, j/m)) for j in range(m)]
        if not closed: P.append(pts[-1])
        return band([s.pt(*p) for p in P], [s.nrm(*p) for p in P], w, h, material, closed, flat=flat, **kw)
    def ring(s, y, w=0.014, a0=0, a1=360, **kw):
        full = abs(a1-a0) >= 360; n = max(3, int(abs(a1-a0)/14)); return s.line([(y, a0+(a1-a0)*i/n) for i in range(n if full else n+1)], w, closed=full, **kw)

GREY = "roof_slate" # western cockpit walls: plain dark grey (paint_dark collects brown dust that looks like camouflage indoors)

class Hull:
    """Solid fuselage that gets hollowed, windowed and collected into one mesh."""
    def __init__(s, body, n=44, material="paint", ys=(), seg=None):
        s.b, s.n, s.ys = body, n, ys; s.ob = body.solid(0, n=n, ys=ys, material=material, seg=seg); s.sk = Surf(s.ob); s.cut = []; s.holes = []; s.parts = []; s.panes = []; s.seg = seg
    def add(s, *obs):
        for o in obs: s.parts += [q for q in (o if isinstance(o, (list, tuple)) else [o]) if q is not None]
    def sym(s, *obs):
        for o in obs: s.parts += mirrored(o if isinstance(o, (list, tuple)) else [o])
    def hollow(s, t, y0, y1, zf, inner="paint_dark", floor="metal_dark", n=30, ztop=None, seg=None):
        """Carve a cabin: walls t thick between bulkheads y0 (front) and y1 (back), flat floor at zf. t = (cockpit, cabin, y where it changes) for two."""
        f = (lambda y: -(t[0]+(t[1]-t[0])*max(0.0, min(1.0, (t[2]-y)/0.12)))) if isinstance(t, tuple) else -t
        c = s.b.solid(f, y0, y1, n, inner, seg or s.b.seg, ys=(t[2], t[2]-0.12) if isinstance(t, tuple) else ()); boolean(c, [slab("f", rect(-9, 9, -30, 30), zf, 12 if ztop is None else ztop, 'xy', floor)], 'INTERSECT'); s.cut.append(c); return s
    def link(s, y0, y1, x, z0, z1, material="paint_dark"):
        """Passage between two cavities."""
        s.cut.append(slab("lk", rect(-x, x, min(y0, y1), max(y0, y1)), z0, z1, 'xy', material)); return s
    def carve(s, *obs): s.cut += list(obs); return s
    def window(s, *cutters, depth=0.016, trim=0.034, th=0.007, material="rubber"):
        s.holes += [(c, True, depth, trim, th, material) for c in cutters]; return s
    def door(s, *cutters, trim=0.045, th=0.008, material="paint_dark"):
        s.holes += [(c, False, 0.004, trim, th, material) for c in cutters]; return s
    def build(s):
        """Run the booleans; panes and trims are taken from the skin surface itself."""
        boolean(s.ob, s.cut); s.cut = []
        for c, glass, depth, trim, th, m in s.holes:
            sheet = s.b.solid(-depth, n=s.n, ys=s.ys, material="glass", seg=s.seg); boolean(sheet, [c], 'INTERSECT', keep=True)
            bm = bmesh.new(); bm.from_mesh(sheet.data); gi = [i for i, q in enumerate(sheet.data.materials) if q and q.name == "glass"]
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in gi], context='FACES')
            bmesh.ops.dissolve_limit(bm, angle_limit=rad(0.6), verts=bm.verts, edges=bm.edges); bm.to_mesh(sheet.data); bm.free()
            if trim:
                for P, N in loops(sheet):
                    if len(P) > 3: s.parts.append(band(P, N, trim, th+depth, m, True, sink=0.004, shift=trim*0.40-0.004))
            if glass: s.panes.append(sheet)
            else: drop(sheet)
            boolean(s.ob, [c])
        s.holes = []; s.parts.append(s.ob); return s

# =============================================================== wings
class Wing:
    """Airfoil surface. keys: (span, y leading edge, chord, height, thickness/chord[, twist deg]). vertical = fins (span is z, height is x)."""
    def __init__(s, keys, side=1, vertical=False, camber=0.015, n=8, te=0.014):
        s.K = np.array([tuple(q)+(0.0,)*(6-len(q)) for q in keys], float); s.side, s.v, s.m, s.n, s.te = side, vertical, camber, n, te
    def q(s, u): return [float(np.interp(u, s.K[:, 0], s.K[:, i])) for i in range(1, 6)]
    def half(s, u, c):
        ch, tc = s.q(u)[1], s.q(u)[3]; c = max(0.0, min(1.0, c)); t = 5*tc*(0.2969*math.sqrt(c)-0.126*c-0.3516*c*c+0.2843*c**3-0.1036*c**4)
        return max(t, s.te/2/ch*min(1, c*6))
    def p(s, u, c, z=0.0):
        """Point at span u, chord fraction c, z chord-units off the camber line."""
        yl, ch, h, tc, tw = s.q(u); z = z+s.m*4*c*(1-c); a = rad(tw); cx = 0.3+(c-0.3)*cos(a)+z*sin(a); cz = -(c-0.3)*sin(a)+z*cos(a)
        y = yl-cx*ch; o = h+cz*ch; return V((o, y, u)) if s.v else V((s.side*u, y, o))
    def ring(s, u, c0, c1, nose=False):
        cs = [c0+(c1-c0)*(0.5*(1-cos(pi*i/s.n)) if c0 < 0.02 else i/s.n) for i in range(s.n+1)]
        up = [s.p(u, c, s.half(u, c)) for c in reversed(cs)]; lo = [s.p(u, c, -s.half(u, c)) for c in cs]
        if c0 < 0.002: return up+lo[1:]
        r = s.half(u, c0); mid = [s.p(u, c0-r*sin(rad(a)), r*cos(rad(a))) for a in (45, 90, 135)] if nose else []; return up+mid+lo
    def piece(s, u0, u1, c0=0.0, c1=1.0, nu=None, nose=False, material="paint", name="wing"):
        us = sorted(set([u0, u1]+[float(x) for x in s.K[:, 0] if u0 < x < u1]+([u0+(u1-u0)*i/nu for i in range(1, nu)] if nu else [])))
        return k.loft(name, [s.ring(u, c0, c1, nose) for u in us], material)
    def flap(s, name, u0, u1, c0, gap=0.008, parent=None, material="paint", trail=True, nu=None):
        """Hinged trailing part; origin on the hinge line, identity rotation. A thin dark strip seals the hinge gap against daylight."""
        ch = s.q((u0+u1)/2)[1]; r = s.half((u0+u1)/2, c0); c = c0+gap/ch+r; o = s.piece(u0+gap, u1-gap, c, 1.0, nu, True, material, name)
        us = [u0+gap]+[float(x) for x in s.K[:, 0] if u0+gap < x < u1-gap]+[u1-gap]; seal = k.loft("seal", [[s.p(u, a, b*r) for a, b in ((c0-0.004/ch, 0.15), (c, 0.15), (c, -0.15), (c0-0.004/ch, -0.15))] for u in us], "metal_dark")
        o = k.join([o, seal], name, s.p((u0+u1)/2, c))
        if parent: k.attach(o, parent)
        return o
    def top(s, u, c): return s.p(u, c, s.half(u, c))
    def bot(s, u, c): return s.p(u, c, -s.half(u, c))
    def seam(s, a, b, upper=True, w=0.014, h=0.003, material="paint_dark", n=6):
        """Panel line between (span, chord) points on the upper or lower skin."""
        sg = 1 if upper else -1; P = [(lerp(a[0], b[0], i/n), lerp(a[1], b[1], i/n)) for i in range(n+1)]; up = V((sg, 0, 0)) if s.v else V((0, 0, sg))
        return band([s.p(u, c, sg*s.half(u, c)) for u, c in P], [up]*len(P), w, h, material, False, flat=True)

# =============================================================== lathe-like parts
def wheel(r, w, loc, rim=0.56, material="paint_light", seg=20, name="w", side=0):
    """Aircraft tyre on a disc hub, axle along X. side = +-1 puts the bolts on the outer face only."""
    h = w/2; q = r*rim; o = [k.lathe("tyre", [(q, -h*0.74), (r*0.82, -h), (r*0.95, -h*0.82), (r, -h*0.45), (r, -h*0.14), (r*0.965, -h*0.10), (r*0.965, h*0.10), (r, h*0.14), (r, h*0.45), (r*0.95, h*0.82), (r*0.82, h), (q, h*0.74)], (0, 0, 0), 'x', "rubber", seg, close=False)]
    for sg in (-1, 1): o += [aim(k.lathe("disc", [(0, sg*h*0.62), (q*0.32, sg*h*0.60), (q*0.42, sg*h*0.32), (q*0.84, sg*h*0.24), (q*1.03, sg*h*0.80)], (0, 0, 0), 'x', material, 12, close=False), (sg, 0, 0)), nubs(5, q*0.09, q*0.62, (sg*h*0.30, 0, 0), 'x', "metal_worn", sg*h*0.12) if side in (0, sg) else None]
    o = merge(o, name); o.location = V(loc); return o

def fan(r, y, x, z, blades=18, spin=0.34, material="metal_dark", hub="metal_worn", face=1):
    """Compressor face: dark disc, blades and a spinner looking towards face*Y."""
    f = face; q = [(r*cos(2*pi*i/18), -0.05*f, r*sin(2*pi*i/18)) for i in range(18)]; pt = [raw("d", q, [tuple(range(18)) if f < 0 else tuple(range(17, -1, -1))], "black")]; vs = []; fs = []
    for i in range(blades):
        a = 2*pi*i/blades; b = a+2*pi/blades*0.80; n = len(vs); q = r*spin*0.9
        vs += [(q*cos(a), 0, q*sin(a)), (r*cos(a), 0.0, r*sin(a)), (r*cos(b), -0.035*f, r*sin(b)), (q*cos(b), -0.035*f, q*sin(b))]; fs.append((n, n+1, n+2, n+3) if f < 0 else (n+3, n+2, n+1, n))
    pt.append(raw("bl", vs, fs, material, False)); pt.append(k.lathe("sp", [(r*spin, -0.03*f), (r*spin*0.92, 0.10*r*f), (r*spin*0.6, 0.38*r*f), (0, 0.55*r*f)], (0, 0, 0), 'y', hub, 14, close=False))
    o = merge(pt, "fan"); o.location = V((x, y, z)); return o

def nozzle(r0, r1, L, loc, material="metal_worn", depth=0.6, seg=18, wall=0.02, inner="black", rot=(0, 0, 0)):
    """Hollow exhaust pointing -Y. loc = centre of the exit, r0 at the engine, r1 at the exit."""
    o = k.lathe("noz", [(r0, L), (lerp(r0, r1, 0.6), L*0.4), (r1, 0.0), (r1-wall, 0.0), (lerp(r0, r1, 0.5)-wall*1.6, L*depth)], (0, 0, 0), 'y', material, seg, close=False)
    c = aim(k.lathe("plug", [(lerp(r0, r1, 0.5)-wall*1.6, L*depth), (r0*0.3, L*depth), (0, L*depth*0.55)], (0, 0, 0), 'y', inner, seg, close=False), (0, -1, 0)); return place(merge([o, c], "noz"), loc, rot)

def rsec(y, x0, x1, z0, z1, r=0.08, n=2):
    """Rounded rectangle section at station y for k.loft."""
    return [(x, y, z) for x, z in rnd(rect(min(x0, x1), max(x0, x1), z0, z1), r, n)]

def duct(w, h, L, loc, rot=(0, 0, 0), material="metal_dark", wall=0.018, depth=0.7, r=0.03, taper=1.0, inner="black"):
    """Rectangular hollow duct whose opening faces -Y; loc = centre of the opening."""
    out = rnd(rect(-w/2, w/2, -h/2, h/2), r, 2); inn = rnd(rect(-w/2+wall, w/2-wall, -h/2+wall, h/2-wall), r*0.7, 2); n = len(out)
    vs = [(x*taper, L, z*taper) for x, z in out]+[(x, 0, z) for x, z in out]+[(x, 0, z) for x, z in inn]+[(x, L*depth, z) for x, z in inn]
    a = raw("duct", vs, [(i*n+j, i*n+(j+1) % n, (i+1)*n+(j+1) % n, (i+1)*n+j) for i in range(3) for j in range(n)], material, False)
    b = aim(raw("dk", vs[3*n:], [tuple(range(n))], inner), (0, -1, 0)); c = a.data.polygons[0]
    if c.normal.dot(V(c.center)-V((0, c.center.y, 0))) < 0: a.data.flip_normals()
    return place(merge([a, b], "duct"), loc, rot)

def plate(pts, t=0.02, material="paint", toward=None):
    """Thin plate from a planar 3D polygon, thickened towards the point `toward` (default: the fuselage centre line)."""
    P = [V(q) for q in pts]; c = sum(P, V((0, 0, 0)))/len(P); n = V((0, 0, 0))
    for i in range(len(P)): n += (P[i]-c).cross(P[(i+1) % len(P)]-c)
    n.normalize(); w = V(toward) if toward else V((0, c.y, c.z-0.3))
    if n.dot(w-c) < 0: n = -n
    m = len(P); return k.from_data("plate", P+[q+n*t for q in P], [tuple(range(m)), tuple(range(2*m-1, m-1, -1))]+[(i, (i+1) % m, m+(i+1) % m, m+i) for i in range(m)], material)

def lamp(p, n, material="light_white", r=0.035, base="paint_dark", stretch=1.0):
    a = k.lathe("base", [(r*1.4, -r), (r*1.25, r*0.25), (r*0.9, r*0.3)], (0, 0, 0), 'z', base, 10, close=False)
    b = k.lathe("bulb", [(r, r*0.2), (r*0.8, r*0.8*stretch), (0, r*1.22*stretch)], (0, 0, 0), 'z', material, 10, close=False); return on(merge([a, b], "lamp"), p, n)

def antenna(p, n, h=0.16, c=0.14, material="paint_dark", sweep=0.06, tip=0.6):
    """Blade antenna."""
    w = Wing([(-0.02, c*0.5, c, 0, 0.16), (h*0.94, c*0.5-sweep, c*tip, 0, 0.14), (h, c*0.5-sweep-c*0.08, c*tip*0.7, 0, 0.08)], vertical=True, camber=0, n=4, te=0.006); return on(w.piece(-0.02, h, material=material), p, n)

def whip(p, d, L, r=0.007, material="black"): p = V(p); d = V(d).normalized(); return merge([rod(p-d*0.02, p+d*0.07, 0.018, "metal_dark"), rod(p+d*0.05, p+d*L, r, material, 6, r*0.6)], "whip")

def nubs(n, r, ring_r, loc, axis='x', material="metal_worn", h=None, phase=0.0):
    """Ring of small five-sided bolt heads (cheaper than kit.bolts)."""
    o = []; h = h or r
    for i in range(n): a = phase+2*pi*i/n; c, d = cos(a)*ring_r, sin(a)*ring_r; o.append(k.lathe("nb", [(r, -h*0.5), (r*0.92, h*0.5), (0, h*0.55)], V(loc)+V({'x': (0, c, d), 'y': (c, 0, d), 'z': (c, d, 0)}[axis]), axis, material, 5, close=False))
    return merge(o, "nubs")

def handle(p0, p1, n, h=0.05, r=0.011, material="metal_dark"):
    p0, p1, n = V(p0), V(p1), V(n).normalized(); d = (p1-p0)*0.12; return k.pipe("h", [p0-n*0.01, p0+n*h*0.75+d*0.2, p0+n*h+d, p1+n*h-d, p1+n*h*0.75-d*0.2, p1-n*0.01], r, material, 6)

def cap(p, n, r=0.07, material="paint_dark"):
    """Round filler cap / inspection cover."""
    return on(merge([k.lathe("c", [(r, -0.01), (r, 0.008), (r*0.86, 0.013), (r*0.8, 0.007), (0, 0.009)], (0, 0, 0), 'z', material, 10, close=False), k.box("b", (r*1.1, r*0.22, 0.014), (0, 0, 0.010), "metal_worn", 0, 1)], "cap"), p, n)

def grille(p, n, w, l, fwd=(0, 1, 0), slats=6, material="paint_dark", tilt=35, h=0.02):
    """Framed louvre, w along local X and l along local Y (towards fwd)."""
    pt = [raw("bk", [(-w/2, -l/2, 0.002), (w/2, -l/2, 0.002), (w/2, l/2, 0.002), (-w/2, l/2, 0.002)], [(0, 1, 2, 3)], "black")]; vs = []; fs = []; d = l/slats
    for sx in (-1, 1): pt.append(k.box("f", (0.022, l+0.022, h*1.3), (sx*w/2, 0, h*0.4), material, 0, 1))
    for sy in (-1, 1): pt.append(k.box("f", (w, 0.022, h*1.3), (0, sy*l/2, h*0.4), material, 0, 1))
    c, q = cos(rad(tilt)), sin(rad(tilt))
    for i in range(slats): # each slat: tilted face plus its front lip
        y = l*((i+0.5)/slats-0.5); b = len(vs); y0, z0, y1, z1 = y-d*0.40*c, h*0.45-d*0.40*q*0.5, y+d*0.40*c, min(h*0.95, h*0.45+d*0.40*q*0.5)
        for yy, zz in ((y0, z0), (y1, z1), (y1+0.004, z1-0.008)): vs += [(-w/2, yy, zz), (w/2, yy, zz)]
        fs += [(b, b+1, b+3, b+2), (b+2, b+3, b+5, b+4)]
    pt.append(raw("sl", vs, fs, material, False)); return on(merge(pt, "grille"), p, n, fwd)

def scoop(p, n, w, l, h, fwd=(0, 1, 0), material="paint"):
    """Little ram-air scoop opening towards fwd."""
    t = 0.012; prof = lambda s, y, hh: [(-w/2*s, y, -0.01), (-w/2*s, y, hh*0.7), (-w/2*s*0.7, y, hh), (w/2*s*0.7, y, hh), (w/2*s, y, hh*0.7), (w/2*s, y, -0.01)]
    a = k.loft("sc", [prof(1, l*0.5, h), prof(1, l*0.1, h), prof(0.55, -l*0.5, h*0.12)], material, cap=False, closed=False); a.data.materials.append(k.mat("black")); b = raw("in", [V(q)+V((0, -0.05*l, 0)) for q in prof(1-2*t/w, l*0.5, h-t)], [(5, 4, 3, 2, 1, 0)], "black")
    lip = band(prof(1, l*0.5, h), [(0, 1, 0)]*6, t*2, 0.004, material, False, sink=0.02)
    if a.data.polygons[2].normal.z < 0: a.data.flip_normals()
    if b.data.polygons[0].normal.y < 0: b.data.flip_normals()
    return on(merge([a, b, lip], "scoop"), p, n, fwd)

# =============================================================== rotors
def _rot_copies(obs, n, axis, phase=0.0, name="r"):
    b = merge(obs, "one"); o = [b]
    for i in range(1, n): c = k.copy(b); c.matrix_world = Matrix.Rotation(2*pi*i/n, 4, axis); o.append(c)
    if phase:
        for c in o: c.matrix_world = Matrix.Rotation(rad(phase), 4, axis) @ c.matrix_world
    bpy.context.view_layer.update(); return merge(o, name)

def blade(r0, R, chord, twist=(9, -1), droop=0.0, sweep=0.0, tc=0.12, material="polymer_black", tipmat="yellow", root=0.16, cuff=0.10, cuff_h=0.09, r_in=0.35, lead=True, taper=1.0):
    """One rotor blade along +X (leading edge +Y): cuff, twisted airfoil, coloured tip, erosion strip."""
    def sec(x, c, t, off=0.0, n=4, lo=0.0, hi=1.0):
        f = (x-r_in)/(R-r_in); a = rad(lerp(twist[0], twist[1], f)); z = -droop*max(0, f)**1.8; sw = -sweep*max(0.0, (x-R*0.935)/(R*0.065))**1.2; up = []; dn = []
        for i in range(n+1):
            q = lo+(hi-lo)*0.5*(1-cos(pi*i/n)); h = max(5*t*(0.2969*math.sqrt(q)-0.126*q-0.3516*q*q+0.2843*q**3-0.1036*q**4), 0.010*min(1, q*8))+off/c
            for lst, sg in ((up, 1), (dn, -1)): yy = (0.27-q)*c+(off if q < 0.02 else 0)+sw; zz = sg*h*c; lst.append((x, yy*cos(a)-zz*sin(a), yy*sin(a)+zz*cos(a)+z))
        return up[::-1]+dn[1:] if lo == 0 else up[::-1]+dn
    xs = [r0, lerp(r0, R, 0.05), lerp(r0, R, 0.35), lerp(r0, R, 0.65), R*0.935, R*0.97, R*0.995]; cs = [chord*0.72, chord]+[chord*lerp(1, taper, f) for f in (0.35, 0.65, 0.93, 0.97, 0.99)]
    if sweep: cs[-1] *= 0.86
    o = [k.loft("blade", [sec(x, c, tc) for x, c in zip(xs, cs)]+[sec(R, cs[-1]*0.8, tc*0.35)], material)]
    if tipmat: o.append(k.loft("tip", [sec(x, chord*taper*(0.93 if sweep and x > R*0.96 else 1.0), tc, 0.003) for x in (R*0.935, R*0.962)], tipmat, cap=False))
    if lead: o.append(k.loft("le", [sec(x, c*1.0, tc, 0.0025, 2, 0.0, 0.10) for x, c in zip(xs[1:-1], cs[1:-1])], "metal_dark", cap=False, closed=False))
    def box_sec(x, w, h, a, z): return [(x, u*cos(rad(a))-v*sin(rad(a)), u*sin(rad(a))+v*cos(rad(a))+z) for u, v in rnd(rect(-w/2, w/2, -h/2, h/2), min(w, h)*0.3, 2)]
    zr = -droop*((r0-r_in)/(R-r_in))**1.8; o.append(k.loft("cuff", [box_sec(r_in, root*0.8, cuff_h, 0, 0), box_sec(lerp(r_in, r0, 0.35), root, cuff_h, twist[0]*0.5, zr*0.3), box_sec(lerp(r_in, r0, 0.8), root*1.05, cuff_h*0.8, twist[0], zr*0.8), box_sec(r0+chord*0.35, root*0.9, chord*tc*1.25, twist[0], zr)], "paint_dark"))
    return o

def main_rotor(hub, R, n, chord, droop=0.12, r0=0.9, style="west", twist=(9, -1), sweep=0.0, parent=None, scale=1.0, phase=0.0, zplate=-0.42, material="rubber", taper=1.0, tipmat="yellow", extra=()):
    """Hub, grips, dampers, pitch links, swashplate and blades; pivot at the hub, spins about Z."""
    s = scale; one = blade(r0, R, chord, twist, droop, sweep, material=material, root=0.20*s, cuff_h=0.10*s, r_in=0.42*s, taper=taper, tipmat=tipmat)
    one += [k.box("arm", (0.46*s, 0.19*s, 0.11*s), (0.27*s, 0, 0), "metal_worn", 0.02*s, 1), k.lathe("pin", [(0, -0.10*s), (0.055*s, -0.10*s), (0.055*s, 0.09*s), (0.045*s, 0.10*s), (0, 0.10*s)], (0.44*s, 0, 0), 'z', "metal", 10, close=False), nubs(3, 0.016*s, 0.05*s, (r0+chord*0.10, 0, chord*0.05+0.018*s-droop*((r0-0.42*s)/(R-0.42*s))**1.8), 'z', "metal_worn", 0.03*s)]
    one += [k.box("horn", (0.09*s, 0.26*s, 0.05*s), (0.50*s, 0.16*s, -0.03*s), "metal_dark", 0.012*s, 1), rod((0.50*s, 0.27*s, -0.03*s), (0.27*s, 0.25*s, zplate*s+0.02*s), 0.017*s, "metal", 8)]
    if style == "west": one += [rod((0.17*s, -0.17*s, 0.03*s), (0.46*s, -0.13*s, 0.0), 0.034*s, "metal_dark", 10), rod((0.26*s, -0.16*s, 0.025*s), (0.38*s, -0.145*s, 0.01*s), 0.045*s, "rubber", 10)]
    else: one += [rod((0.10*s, -0.20*s, 0.07*s), (0.50*s, -0.15*s, 0.04*s), 0.03*s, "metal", 10), k.cyl("res", 0.045*s, 0.10*s, (0.22*s, -0.20*s, 0.12*s), 'z', "paint_dark", seg=10), k.cyl("pin2", 0.05*s, 0.17*s, (0.30*s, 0, 0), 'z', "metal", seg=10)]
    pt = [_rot_copies(one, n, 'Z', phase), k.lathe("hub", [(0, 0.13*s), (0.10*s, 0.13*s), (0.13*s, 0.09*s), (0.20*s, 0.07*s), (0.22*s, 0.02*s), (0.22*s, -0.05*s), (0.17*s, -0.09*s), (0.09*s, -0.11*s), (0.085*s, zplate*s-0.10*s)], (0, 0, 0), 'z', "metal_worn", 16, close=False)]
    pt += [k.lathe("swash", [(0.10*s, zplate*s+0.03*s), (0.28*s, zplate*s+0.03*s), (0.30*s, zplate*s+0.01*s), (0.30*s, zplate*s-0.02*s), (0.10*s, zplate*s-0.03*s)], (0, 0, 0), 'z', "metal_dark", 18, close=False), nubs(6, 0.018*s, 0.155*s, (0, 0, 0.085*s), 'z', "metal", 0.02*s)]
    o = merge(pt+list(extra), "rotor_main"); o.location = V(hub)
    if parent: k.attach(o, parent)
    return o

def tail_rotor(hub, R, n, chord, side=1, r0=None, parent=None, scale=1.0, phases=None, material="rubber", tipmat="yellow", name="rotor_tail"):
    """Tail rotor spinning about X on the `side` of the fin. phases: blade angles (deg) for scissor types."""
    s = scale; r0 = r0 or 0.30*R; b = blade(r0, R, chord, (7, 1), 0, 0, tc=0.13, material=material, root=0.09*s, cuff_h=0.055*s, r_in=0.10*s, tipmat=tipmat, lead=False)
    b += [k.box("arm", (0.22*s, 0.09*s, 0.06*s), (0.10*s, 0, 0), "metal_worn", 0.01*s, 1), rod((0.16*s, 0.075*s, 0.0), (0.06*s, 0.07*s, 0.12*s), 0.010*s, "metal", 6), k.box("h", (0.04*s, 0.10*s, 0.03*s), (0.16*s, 0.045*s, 0), "metal_dark", 0.006, 1)]
    if phases:
        a = merge(b, "one"); L = []
        for i, ph in enumerate(phases): c = k.copy(a); c.matrix_world = Matrix.Translation((0, 0, 0.05*s*(-1)**(i // 2) if len(phases) == 4 else 0)) @ Matrix.Rotation(rad(ph), 4, 'Z'); L.append(c)
        drop(a); bpy.context.view_layer.update(); o = merge(L, "r")
    else: o = _rot_copies(b, n, 'Z')
    h = k.lathe("hub", [(0, 0.17*s), (0.035*s, 0.17*s), (0.05*s, 0.13*s), (0.05*s, 0.05*s), (0.085*s, 0.04*s), (0.085*s, -0.04*s), (0.045*s, -0.06*s), (0.045*s, -0.16*s), (0, -0.16*s)], (0, 0, 0), 'z', "metal_worn", 14, close=False)
    p = k.lathe("sp", [(0.05*s, 0.105*s), (0.09*s, 0.115*s), (0.09*s, 0.135*s), (0.04*s, 0.14*s)], (0, 0, 0), 'z', "metal_dark", 12, close=False)
    o = merge([o, h, p], name); o.data.transform(Matrix.Rotation(rad(90*side), 4, 'Y')); o.location = V(hub)
    if parent: k.attach(o, parent)
    return o

# =============================================================== cockpit parts
def seat(p, yaw=0, w=0.50, drop_to=None, style="crew", mat_c="canvas", mat_f="metal_dark", back=0.74):
    """Seat whose cushion centre (marker spot) is p. crew = armoured bucket, troop = canvas and tubes, eject = ejection seat, civil = padded."""
    o = []; f = (p[2]-drop_to) if drop_to is not None else 0.25
    if style in ("crew", "eject"):
        o += [k.box("pan", (w, 0.55, 0.09), (0, -0.025, -0.045), mat_c, 0.03, 1), k.box("back", (w*0.92, 0.09, back), (0, -0.325, back/2-0.02), mat_c, 0.03, 1, rot=(5, 0, 0)), k.box("shell", (w+0.05, 0.05, back+0.14), (0, -0.395, back/2+0.01), mat_f, 0.02, 1, rot=(5, 0, 0)), k.box("tub", (w+0.05, 0.54, 0.06), (0, -0.02, -0.115), mat_f, 0, 1)]
        o.append(k.box("head", (0.30, 0.09, 0.19), (0, -0.375, back+0.12), "leather" if style == "crew" else "gear_dark", 0.03, 1))
        for sx in (-1, 1): o.append(solid([(-0.40, -0.12), (0.12, -0.12), (0.16, 0.02), (-0.10, 0.20), (-0.24, 0.42), (-0.28, 0.50), (-0.40, 0.50)], 0.03, sx*(w/2+0.035), 'yz', "polymer_black" if mat_f == "metal_dark" else mat_f, 0.006))
        if style == "crew":
            for sx in (-1, 1): o += [k.box("rail", (0.05, 0.50, 0.04), (sx*w*0.36, -0.05, -f+0.02), "metal_worn", 0, 1), rod((sx*w*0.36, -0.22, -f), (sx*w*0.36, -0.36, -0.10), 0.02, "metal_worn", 6), rod((sx*w*0.36, 0.14, -f), (sx*w*0.36, 0.12, -0.12), 0.02, "metal_worn", 6)]
        else:
            for sx in (-1, 1): o += [k.box("gun", (0.07, 0.07, back+0.42), (sx*(w/2-0.05), -0.45, back/2+0.06), "metal_dark", 0.015, 1, rot=(5, 0, 0)), k.pipe("pull", [(sx*0.06, 0.25, 0.0), (sx*0.05, 0.28, 0.07), (0, 0.285, 0.09)], 0.010, "yellow", 8)]
            o += [k.box("box", (w*0.8, 0.14, 0.20), (0, -0.44, back+0.17), "gear_dark", 0.03, 2), k.cyl("pin", 0.014, w*0.7, (0, -0.42, back+0.29), 'x', "yellow", seg=8)]
    elif style == "troop":
        o += [k.box("pan", (w, 0.42, 0.035), (0, 0.0, -0.018), mat_c, 0, 1), k.box("back", (w, 0.03, 0.50), (0, -0.315, 0.32), mat_c, 0, 1, rot=(5, 0, 0))]
        for sx in (-1, 1): o += [k.pipe("fr", [(sx*w/2, 0.21, -0.02), (sx*w/2, -0.29, -0.02), (sx*w/2, -0.36, 0.62)], 0.015, mat_f, 6), k.pipe("leg", [(sx*w/2, 0.17, -0.02), (sx*w/2, 0.13, -f)], 0.013, mat_f, 6, cap=False), k.pipe("leg", [(sx*w/2, -0.24, -0.02), (sx*w/2, -0.20, -f)], 0.013, mat_f, 6, cap=False)]
        o += [k.pipe("cr", [(-w/2, 0.21, -0.02), (w/2, 0.21, -0.02)], 0.015, mat_f, 6, cap=False), k.pipe("cr", [(-w/2, -0.36, 0.62), (w/2, -0.36, 0.62)], 0.015, mat_f, 6, cap=False)]
    else: # civil
        o += [k.box("pan", (w, 0.52, 0.13), (0, 0.0, -0.065), mat_c, 0.045, 3), k.box("back", (w*0.94, 0.12, 0.62), (0, -0.33, 0.30), mat_c, 0.045, 3, rot=(7, 0, 0)), k.box("head", (0.28, 0.09, 0.16), (0, -0.40, 0.74), mat_c, 0.035, 2, rot=(7, 0, 0))]
        for sx in (-1, 1): o += [rod((sx*0.07, -0.385, 0.58), (sx*0.07, -0.40, 0.70), 0.009, "chrome", 6), k.box("rail", (0.04, 0.50, 0.03), (sx*w*0.32, -0.04, -f+0.015), "metal_worn", 0.005, 1), k.box("leg", (0.035, 0.05, f-0.12), (sx*w*0.32, 0.14, -(f+0.12)/2), "metal_worn", 0.005, 1), k.box("leg", (0.035, 0.05, f-0.12), (sx*w*0.32, -0.20, -(f+0.12)/2), "metal_worn", 0.005, 1)]
    if style == "troop":
        for sx in (-1, 1): o.append(k.ribbon("belt", [(sx*0.09, -0.350, 0.60), (sx*0.10, -0.300, 0.40), (sx*0.12, -0.285, 0.04)], 0.045, 0.012, "gear_dark", normal=(0, 1, 0.1)))
    elif style != "civil":   # harness
        for sx in (-1, 1): o += [k.ribbon("belt", [(sx*0.07, -0.36, back*0.98), (sx*0.09, -0.268, back*0.80), (sx*0.12, -0.262, 0.36), (sx*0.15, -0.24, 0.10)], 0.045, 0.008, "gear_dark", normal=(0, 1, 0.1)), k.ribbon("lap", [(sx*w*0.48, -0.20, 0.0), (sx*w*0.34, -0.12, 0.018), (sx*w*0.22, 0.0, 0.016)], 0.045, 0.008, "gear_dark", normal=(0, 0, 1))]
        if style not in ("civil", "troop"): o.append(k.box("bk", (0.06, 0.07, 0.016), (0.02, 0.03, 0.014), "metal", 0, 1))
    o = merge(o, "seat"); return place(o, p, (0, 0, yaw))

def panel(items, loc, tilt=0, yaw=0):
    """Instruments on a plate. Local plane XZ facing -Y (towards the pilot). items: ('g',x,z,r) dial  ('m',x,z,w,h) screen  ('l',x,z,colour) lamp
    ('s',x,z,n) switch row  ('b',x,z,w,h[,material]) box/plate."""
    o = []
    for q in items:
        t, x, z = q[:3]
        if t == 'g':
            r = q[3]; a = (x*7.3+z*3.1) % 5.0; o += [k.lathe("bz", [(r*1.16, 0.0), (r*1.10, -0.012), (r*0.95, -0.004), (0, -0.003)], (x, 0, z), 'y', "metal_dark", 9, close=False)]
            for i in range(7): # dial ticks
                b = 2*pi*i/8; c, d = cos(b), sin(b); o.append(raw("t", [(x+c*r*0.70-d*r*0.05, -0.0062, z+d*r*0.70+c*r*0.05), (x+c*r*0.70+d*r*0.05, -0.0062, z+d*r*0.70-c*r*0.05), (x+c*r*0.90+d*r*0.05, -0.0062, z+d*r*0.90-c*r*0.05), (x+c*r*0.90-d*r*0.05, -0.0062, z+d*r*0.90+c*r*0.05)], [(0, 1, 2, 3)], "white"))
            c, d = cos(a), sin(a); o.append(raw("n", [(x-d*r*0.07, -0.008, z+c*r*0.07), (x+d*r*0.07, -0.008, z-c*r*0.07), (x+c*r*0.80, -0.008, z+d*r*0.80)], [(0, 1, 2)], "orange"))
        elif t == 'm':
            w, h = q[3:5]; o += [k.box("mfd", (w, 0.022, h), (x, -0.004, z), "metal_dark", 0.006, 1), raw("sc", [(x-w*0.38, -0.0165, z-h*0.38), (x+w*0.38, -0.0165, z-h*0.38), (x+w*0.38, -0.0165, z+h*0.38), (x-w*0.38, -0.0165, z+h*0.38)], [(0, 1, 2, 3)], "black")]
            for (ax, az, bx, bz) in ((-0.30, 0.0, 0.30, 0.03), (-0.30, 0.22, -0.12, 0.25), (0.12, 0.22, 0.30, 0.25), (-0.03, -0.22, 0.0, 0.24), (-0.30, -0.26, 0.05, -0.23), (0.15, -0.20, 0.30, -0.10)): o.append(raw("sy", [(x+ax*w, -0.0175, z+az*h), (x+bx*w, -0.0175, z+az*h), (x+bx*w, -0.0175, z+bz*h), (x+ax*w, -0.0175, z+bz*h)], [(0, 1, 2, 3)], "green"))
            for i in range(4): u = x+w*(i-1.5)*0.2; o.append(raw("k", [(u-w*0.05, -0.0165, z-h*0.455), (u+w*0.05, -0.0165, z-h*0.455), (u+w*0.05, -0.0165, z-h*0.42), (u-w*0.05, -0.0165, z-h*0.42)], [(0, 1, 2, 3)], "paint_light"))
        elif t == 'l': o.append(k.box("lt", (0.020, 0.014, 0.012), (x, -0.004, z), q[3], 0, 1))
        elif t == 's':
            for i in range(q[3]): u = x+i*0.026; o.append(raw("sw", [(u-0.004, 0.0, z-0.006), (u+0.004, 0.0, z-0.006), (u, 0.0, z+0.008), (u, -0.024, z+0.008)], [(0, 1, 3), (1, 2, 3), (2, 0, 3)], "metal", False))
        elif t == 'b': o.append(k.box("pl", (q[3], 0.03, q[4]), (x, 0.012, z), q[5] if len(q) > 5 else "polymer_black", 0, 1))
    return place(merge(o, "panel"), loc, (tilt, 0, yaw))

def stick(base, top, material="polymer_black", tilt=0.0):
    """Cyclic / control stick with a pistol grip; top = grip centre."""
    b, t = V(base), V(top); m = V((t.x, t.y+0.04, t.z-0.10)); o = [k.pipe("st", [b, V((b.x, b.y, lerp(b.z, m.z, 0.5))), V((lerp(b.x, m.x, 0.8), lerp(b.y, m.y, 0.8), lerp(b.z, m.z, 0.85))), m], 0.013, "metal_dark", 8), k.lathe("boot", [(0.06, 0), (0.055, 0.02), (0.03, 0.05), (0.018, 0.09)], b, 'z', "rubber", 10, close=False)]
    g = k.loft("grip", [[(a*0.026*q, b2*0.021*q+dy, z) for a, b2 in ((cos(2*pi*i/10), sin(2*pi*i/10)) for i in range(10))] for z, q, dy in ((-0.085, 0.8, 0.012), (-0.07, 1.15, 0.008), (-0.02, 0.95, 0), (0.05, 1.25, 0.006), (0.085, 0.9, 0.012))], material)
    g.location = t; o += [g, k.cyl("bt", 0.008, 0.012, t+V((0.012, -0.012, 0.086)), 'z', "red", seg=8), k.box("tr", (0.012, 0.016, 0.034), t+V((0, 0.026, 0.028)), "red", 0.004, 1), k.cyl("hat", 0.007, 0.014, t+V((-0.012, -0.008, 0.088)), 'z', "metal", seg=8)]; return merge(o, "stick")

def pedals(x, y, z, w=0.26):
    o = [k.cyl("bar", 0.012, w+0.16, (x, y+0.05, z+0.06), 'x', "metal_dark", seg=8)]
    for sx in (-1, 1): o += [k.box("ped", (0.10, 0.02, 0.15), (x+sx*w/2, y, z+0.14), "metal_worn", 0.006, 1, rot=(-28, 0, 0)), rod((x+sx*w/2, y+0.05, z+0.06), (x+sx*w/2, y+0.02, z+0.13), 0.010, "metal_dark", 6)]
    return merge(o, "ped")

def lever(p0, p1, r=0.014, grip="polymer_black", L=0.12):
    """Collective / throttle lever."""
    p0, p1 = V(p0), V(p1); d = (p1-p0).normalized(); return merge([rod(p0, p1, r, "metal_dark", 8), rod(p1-d*L, p1, r*1.8, grip, 10), k.box("sw", (0.05, 0.05, 0.03), p1+V((0, 0, 0.015)), grip, 0.008, 1)], "lever")

def hud(p, w=0.17, h=0.15):
    """Combiner glass on a pedestal in front of the pilot; p = centre of the glass."""
    x, y, z = p; g = raw("hudglass", [(x-w/2, y-0.05, z-h/2), (x+w/2, y-0.05, z-h/2), (x+w/2*0.86, y+0.05, z+h/2), (x-w/2*0.86, y+0.05, z+h/2)], [(0, 1, 2, 3)], "glass")
    f = [k.box("base", (w*0.8, 0.20, 0.07), (x, y+0.01, z-h/2-0.035), "polymer_black", 0.015, 2), k.cyl("lens", w*0.26, 0.012, (x, y+0.02, z-h/2+0.002), 'z', "black", seg=14)]
    for sx in (-1, 1): f.append(beam((x+sx*(w/2+0.004), y-0.055, z-h/2-0.02), (x+sx*(w/2*0.86+0.004), y+0.05, z+h/2), 0.008, 0.016, "metal_dark", (0, 1, 0), 0.002))
    return merge(f, "hud"), g

# =============================================================== weapons
def pod(tubes=19, r=0.20, L=1.65, material="paint", nose=0.0, tail=0.35, tube_r=None, rockets=True):
    """Rocket pod, nose +Y, origin at its centre. nose = length of a conical front ring."""
    rows = {7: ((1, 0), (6, 0.62)), 19: ((1, 0), (6, 0.40), (12, 0.78)), 20: ((1, 0), (6, 0.40), (13, 0.78)), 32: ((1, 0), (6, 0.32), (11, 0.57), (14, 0.82))}[tubes]; tr = tube_r or {7: 0.27, 19: 0.165, 20: 0.16, 32: 0.115}[tubes]*r
    y1 = L/2; n = 14; o = [k.lathe("shell", [(r*0.90, y1-0.03), (r*0.90, y1), (r*0.97, y1), (r, y1-0.02-nose), (r, y1*0.45), (r*1.02, y1*0.45-0.01), (r*1.02, y1*0.45-0.06), (r, y1*0.45-0.07), (r, -y1+tail), (r*0.62, -y1), (0, -y1+0.02)], (0, 0, 0), 'y', material, n, close=False), raw("face", [(r*0.905*cos(2*pi*i/n), y1-0.03, r*0.905*sin(2*pi*i/n)) for i in range(n)], [tuple(range(n-1, -1, -1))], "metal_dark")]
    vs = []; fs = []; bs = []; bf = []; m = 10 if tubes == 7 else 6
    for c, q in rows:
        for i in range(c):
            a = 2*pi*i/c+(0.26 if c > 6 else 0); x, z = cos(a)*q*r, sin(a)*q*r; j = len(vs)
            for rr, yy in ((tr*1.12, y1-0.028), (tr*1.10, y1-0.008), (tr*0.90, y1-0.008), (tr*0.90, y1-0.08)): vs += [(x+rr*cos(2*pi*e/m), yy, z+rr*sin(2*pi*e/m)) for e in range(m)]
            for g in range(1, 3): fs += [(j+g*m+e, j+g*m+(e+1) % m, j+(g+1)*m+(e+1) % m, j+(g+1)*m+e) for e in range(m)]
            j = len(bs); bs += [(x+tr*0.90*cos(2*pi*e/m), y1-0.08, z+tr*0.90*sin(2*pi*e/m)) for e in range(m)]; bf.append(tuple(range(j+m-1, j-1, -1)))
            if rockets: o.append(aim(k.lathe("rk", [(tr*0.80, y1-0.07), (0, y1+0.012)] if tubes > 7 else [(tr*0.78, y1-0.08), (tr*0.55, y1-0.03), (0, y1+0.012)], (x, 0, z), 'y', "polymer_green" if (i+c) % 5 else "yellow", 6, close=False), (0, 1, 0)))
    t = raw("tb", vs, fs, "metal_worn"); o += [t, raw("bore", bs, bf, "black")]
    if t.data.polygons[0].normal.y < 0: t.data.flip_normals()
    return merge(o, "pod")

def fins(r, y0, y1, span, n=4, phase=45, material="paint_dark", t=0.012, sweep=0.0, tip=None):
    """Cruciform fins on a round body along Y: root y0 (front) .. y1 (back)."""
    o = []; tip = (y0-y1)*0.7 if tip is None else tip
    for i in range(n): f = k.prism("fin", [(y0, r*0.8), (y0-sweep, r+span), (y0-sweep-tip, r+span), (y1, r*0.8)], t, (0, 0, 0), 'yz', material, 0.0, 1); f.matrix_world = Matrix.Rotation(rad(phase+360*i/n), 4, 'Y'); o.append(f)
    bpy.context.view_layer.update(); return merge(o, "fins")

def missile(kind="agm"):
    """Nose +Y, origin at the centre. agm = 1.6 m laser guided, tv = fat TV guided, aam = short range air to air, tube = wire guided in its tube, kh = long eastern."""
    if kind == "agm": r, L = 0.09, 1.60; o = [k.lathe("b", [(0, -L/2), (r*0.8, -L/2), (r, -L/2+0.02), (r, L/2-0.24), (r*0.98, L/2-0.22), (r*0.98, L/2-0.12)], (0, 0, 0), 'y', "paint_dark", 18, close=False), k.lathe("s", [(r*0.98, L/2-0.12), (r*0.84, L/2-0.055), (r*0.5, L/2-0.012), (0, L/2)], (0, 0, 0), 'y', "lens", 18, close=False), k.cyl("y", r*1.012, 0.03, (0, L*0.22, 0), 'y', "yellow", seg=18), k.cyl("br", r*1.012, 0.03, (0, -L*0.12, 0), 'y', "brass", seg=18), fins(r, -0.28, -0.72, 0.10, tip=0.30, sweep=0.12), fins(r, 0.50, 0.38, 0.045, tip=0.05, sweep=0.05)]
    elif kind == "tv": r, L = 0.155, 2.45; o = [k.lathe("b", [(0, -L/2+0.04), (r*0.6, -L/2+0.04), (r*0.6, -L/2), (r*0.8, -L/2), (r, -L/2+0.10), (r, L/2-0.42), (r*0.96, L/2-0.34), (r*0.80, L/2-0.12)], (0, 0, 0), 'y', "white", 20, close=False), k.lathe("s", [(r*0.80, L/2-0.12), (r*0.70, L/2-0.04), (r*0.4, L/2-0.005), (0, L/2)], (0, 0, 0), 'y', "lens", 20, close=False), k.cyl("y", r*1.012, 0.04, (0, 0.30, 0), 'y', "yellow", seg=20), k.cyl("br", r*1.012, 0.04, (0, -0.62, 0), 'y', "brass", seg=20), fins(r, 0.30, -1.02, 0.20, material="white", tip=0.22, sweep=0.98, t=0.016), fins(r, -1.05, -1.20, 0.17, material="white", tip=0.10, sweep=0.05, t=0.016)]
    elif kind == "aam": r, L = 0.075, 2.85; o = [k.lathe("b", [(0, -L/2), (r*0.8, -L/2), (r, -L/2+0.03), (r, L/2-0.30), (r*0.86, L/2-0.16), (r*0.62, L/2-0.06)], (0, 0, 0), 'y', "white", 16, close=False), k.lathe("s", [(r*0.62, L/2-0.06), (r*0.42, L/2-0.015), (0, L/2)], (0, 0, 0), 'y', "black", 16, close=False), k.cyl("y", r*1.015, 0.035, (0, 0.52, 0), 'y', "yellow", seg=16), k.cyl("br", r*1.015, 0.035, (0, -0.30, 0), 'y', "brass", seg=16), fins(r, -0.86, -1.34, 0.20, material="white", tip=0.26, sweep=0.20), fins(r, 1.10, 0.92, 0.15, material="paint_dark", tip=0.05, sweep=0.14)]
    elif kind == "tube": r, L = 0.105, 1.85; o = [k.lathe("b", [(0, -L/2), (r*1.10, -L/2), (r*1.10, -L/2+0.10), (r, -L/2+0.12), (r, L/2-0.16), (r*1.12, L/2-0.14), (r*1.12, L/2-0.02), (r*0.98, L/2), (r*0.9, L/2-0.015), (0, L/2-0.01)], (0, 0, 0), 'y', "paint", 18, close=False), k.cyl("b1", r*1.05, 0.05, (0, 0.30, 0), 'y', "metal_dark", seg=18), k.cyl("b2", r*1.05, 0.05, (0, -0.35, 0), 'y', "metal_dark", seg=18), k.box("bx", (0.05, 0.36, 0.05), (0, -0.62, r+0.01), "metal_dark", 0.01, 1)]
    else: r, L = 0.14, 3.0; o = [k.lathe("b", [(0, -L/2), (r*0.7, -L/2), (r, -L/2+0.10), (r, L/2-0.62), (r*0.82, L/2-0.30), (r*0.55, L/2-0.10)], (0, 0, 0), 'y', "white", 18, close=False), k.lathe("s", [(r*0.55, L/2-0.10), (r*0.35, L/2-0.02), (0, L/2)], (0, 0, 0), 'y', "lens", 18, close=False), k.cyl("y", r*1.012, 0.04, (0, 0.45, 0), 'y', "red", seg=18), k.cyl("br", r*1.012, 0.04, (0, -0.55, 0), 'y', "black", seg=18), fins(r, -0.45, -1.40, 0.24, material="white", tip=0.22, sweep=0.72, t=0.016), fins(r, 0.98, 0.78, 0.13, material="white", tip=0.06, sweep=0.12, t=0.014)]
    return merge(o, "missile")

def bomb(L=2.2, r=0.15, material="polymer_green", east=False):
    """Low drag bomb, nose +Y, origin at the centre."""
    h = L/2; o = [k.lathe("b", [(0, -h+0.10), (r*0.42, -h+0.10), (r*0.55, -h*0.60), (r*0.90, -h*0.20), (r, h*0.05), (r*0.97, h*0.35), (r*0.72, h*0.72), (r*0.34, h*0.95), (r*0.22, h*0.965)], (0, 0, 0), 'y', material, 20, close=False), k.lathe("f", [(r*0.22, h*0.965), (r*0.18, h*0.99), (0, h)], (0, 0, 0), 'y', "brass", 12, close=False)]
    if east: o += [k.lathe("ring", [(r*0.95, -h+0.02), (r*1.02, -h+0.02), (r*1.02, -h+0.24), (r*0.95, -h+0.24), (r*0.95, -h+0.02)], (0, 0, 0), 'y', material, 20, close=False), fins(r*0.42, -h*0.58, -h+0.03, r*0.56, material=material, tip=0.24, sweep=0.12), k.cyl("bd", r*1.0, 0.05, (0, h*0.40, 0), 'y', "white", seg=20)]
    else: o += [fins(r*0.40, -h*0.62, -h, r*1.02, material=material, tip=0.20, sweep=0.20, t=0.014), k.lathe("bd", [(r*0.93, h*0.52), (r*0.90, h*0.56)], (0, 0, 0), 'y', "yellow", 20, close=False)]
    for y in (-0.18, 0.18): o.append(k.pipe("lug", [(0, y-0.03, r*0.93), (0, y-0.02, r+0.035), (0, y+0.02, r+0.035), (0, y+0.03, r*0.93)], 0.009, "metal_worn", 6))
    return merge(o, "bomb")

def minigun(L=0.80, material="metal_dark"):
    """Six-barrel gun, muzzle at +Y; origin where it is mounted (housing centre)."""
    o = []; y1 = L-0.22
    for i in range(6): a = 2*pi*i/6; o.append(k.tube("br", 0.0135, 0.0075, L-0.10, (cos(a)*0.042, y1-(L-0.10)/2, sin(a)*0.042), 'y', "metal_worn", 8))
    for y, r in ((y1-0.04, 0.066), (y1-0.26, 0.062)): o.append(k.lathe("cl", [(0.0, y-0.014), (r, y-0.014), (r, y+0.014), (0.0, y+0.014)], (0, 0, 0), 'y', material, 16, close=False))
    o += [k.lathe("rot", [(0, 0.16), (0.055, 0.16), (0.072, 0.12), (0.072, -0.04), (0.085, -0.06), (0.085, -0.20), (0.06, -0.24), (0, -0.24)], (0, 0, 0), 'y', material, 18, close=False), k.cyl("mot", 0.045, 0.20, (0.075, -0.12, 0.06), 'y', material, seg=14, bevel=0.01), k.box("feed", (0.10, 0.16, 0.13), (-0.09, -0.06, -0.01), material, 0.015, 1), k.box("brk", (0.10, 0.14, 0.05), (0, -0.02, 0.085), "metal_worn", 0.01, 1)]
    return merge(o, "mini")

def mg(style="west", L=0.62):
    """Door machine gun: origin at the trunnion, barrel +Y, spade grips -Y."""
    o = [k.box("rec", (0.075, 0.46, 0.105), (0, -0.10, 0), "metal_dark", 0.010, 1), k.box("top", (0.085, 0.26, 0.035), (0, -0.05, 0.066), "metal_dark", 0.010, 1), k.cyl("brl", 0.0165, L, (0, 0.13+L/2, 0.012), 'y', "metal_dark", seg=12), k.lathe("fh", [(0.017, 0.0), (0.024, 0.01), (0.026, 0.075), (0.012, 0.075), (0.0, 0.03)], (0, 0.12+L, 0.012), 'y', "metal_worn", 10, close=False), k.cyl("gas", 0.013, L*0.62, (0, 0.13+L*0.31, -0.034), 'y', "metal_worn", seg=10), k.box("fs", (0.010, 0.014, 0.075), (0, 0.08+L, 0.060), "metal_dark", 0, 1), k.box("rs", (0.010, 0.02, 0.05), (-0.013, -0.20, 0.103), "metal_dark", 0, 1), k.box("rs", (0.010, 0.02, 0.05), (0.013, -0.20, 0.103), "metal_dark", 0, 1), k.box("fsb", (0.034, 0.05, 0.05), (0, 0.13+L*0.62, -0.012), "metal_dark", 0, 1)]
    if style == "west": o += [k.box("heat", (0.055, 0.34, 0.018), (0, 0.34, 0.045), "polymer_black", 0.006, 1)]+[k.lathe("rib", [(0.016, -0.009), (0.0245, -0.007), (0.0245, 0.007), (0.016, 0.009)], (0, 0.20+0.075*i, 0.012), 'y', "metal_dark", 9, close=False) for i in range(4)]
    else: o += [k.cyl("fl", 0.021, 0.10, (0, 0.20, 0.012), 'y', "metal_worn", seg=12), k.pipe("carry", [(0.03, 0.15, 0.03), (0.075, 0.17, 0.05), (0.075, 0.27, 0.05)], 0.009, "wood_dark", 8)]
    o += [k.box("bkp", (0.09, 0.03, 0.13), (0, -0.34, -0.005), "metal_dark", 0.008, 1), k.box("trg", (0.04, 0.012, 0.03), (0, -0.372, 0.005), "metal_worn", 0, 1)]
    for sx in (-1, 1): o += [k.pipe("sp", [(sx*0.035, -0.34, 0.055), (sx*0.062, -0.40, 0.060), (sx*0.062, -0.435, 0.045)], 0.009, "metal_dark", 8), rod((sx*0.062, -0.435, 0.055), (sx*0.062, -0.435, -0.065), 0.0165, "wood_dark" if style == "east" else "polymer_black", 10), k.pipe("sp2", [(sx*0.035, -0.34, -0.055), (sx*0.062, -0.40, -0.066), (sx*0.062, -0.435, -0.055)], 0.009, "metal_dark", 8)]
    o += [k.box("can", (0.15, 0.24, 0.19), (-0.135 if style == "west" else 0.135, -0.05, -0.11), "polymer_green", 0.012, 1), k.box("lid", (0.155, 0.245, 0.02), (-0.135 if style == "west" else 0.135, -0.05, -0.012), "paint_dark", 0, 1)]
    sx = -1 if style == "west" else 1
    for i in range(5): t = i/4; o.append(k.cyl("rd", 0.0085, 0.07, (sx*lerp(0.10, 0.045, t), -0.03, 0.0+0.045*sin(t*pi*0.6)), 'y', "brass", seg=6))
    return merge(o, "mg")

def yoke(p, foot, w=0.13, material="metal_dark"):
    """Pintle: fork under the trunnion p and a post going down/back to `foot`."""
    p, f = V(p), V(foot); o = [k.box("b", (w+0.03, 0.06, 0.03), p-V((0, 0, 0.10)), material, 0, 1), k.cyl("post", 0.026, 0.12, p-V((0, 0, 0.165)), 'z', "metal_worn", seg=12)]
    for sx in (-1, 1): o += [k.box("s", (0.018, 0.06, 0.13), p+V((sx*w/2, 0, -0.045)), material, 0.005, 1), k.cyl("t", 0.018, 0.03, p+V((sx*w/2, 0, 0)), 'x', "metal", seg=10)]
    return merge(o, "yoke")

# =============================================================== nodes, collision, checks
def mk(root, name, loc, rot=(0, 0, 0), parent=None): return k.empty(name, loc, rot, parent or root)
def node(obs, name, root, origin=(0, 0, 0)):
    if "--stats" in sys.argv:
        c = {}
        for o in obs: q = o.name.split(".")[0]; a = c.get(q, (0, 0)); c[q] = (a[0]+sum(len(p.vertices)-2 for p in o.data.polygons), a[1]+1)
        print(f"  {name}: {sum(a for a, _ in c.values())} tris:", ", ".join(f"{q}x{n}={a}" for q, (a, n) in sorted(c.items(), key=lambda z: -z[1][0])[:22]))
        if "--big" in sys.argv: print("   big:", sorted(((sum(len(p.vertices)-2 for p in o.data.polygons), o.name) for o in obs), reverse=True)[:26])
    return k.join(obs, name, origin, root)

def col(root, i, pts):
    """Convex collision piece from points."""
    bm = bmesh.new()
    for p in pts: bm.verts.new(V(p))
    r = bmesh.ops.convex_hull(bm, input=bm.verts); junk = [v for v in set(r['geom_interior']+r['geom_unused']) if isinstance(v, bmesh.types.BMVert)]; bmesh.ops.delete(bm, geom=junk, context='VERTS')
    bmesh.ops.dissolve_limit(bm, angle_limit=rad(1), verts=bm.verts, edges=bm.edges); assert len(bm.verts) <= 24, f"col_{i}: {len(bm.verts)} verts"
    assert min(v.co.z for v in bm.verts) >= 0.249, f"col_{i} too low"; return k.from_bm(bm, f"col_{i}", None, parent=root, smooth=False)
def csec(y, x0, x1, z0, z1, c=0.0):
    """Collision cross-section rectangle with chamfer c."""
    return [(x, y, z) for x, z in ([(x0+c, z0), (x1-c, z0), (x1, z0+c), (x1, z1-c), (x1-c, z1), (x0+c, z1), (x0, z1-c), (x0, z0+c)] if c else rect(x0, x1, z0, z1))]

MOVING = ("rotor_", "prop_", "col_")
def _tree(skip_glass=True):
    bpy.context.view_layer.update(); vs = []; fs = []; own = []
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.name.startswith(MOVING): continue
        b = len(vs); vs += [o.matrix_world @ v.co for v in o.data.vertices]; mt = [m.name if m else "" for m in o.data.materials]
        for p in o.data.polygons:
            if skip_glass and mt and mt[min(p.material_index, len(mt)-1)] in ("glass", "lens"): continue
            fs.append([b+i for i in p.vertices]); own.append((o.name, mt[p.material_index] if mt else ""))
    return BVHTree.FromPolygons(vs, fs), own

def vision(*seats, show=True):
    """Share of the forward view cone (+-35 deg, -12..+20 deg) that only passes glass, from each pilot eye."""
    t, own = _tree(); res = {}
    for sname in seats:
        o = bpy.data.objects[sname]; e = o.matrix_world @ V((0, 0.2, 0.78)); q = o.matrix_world.to_3x3(); ok = tot = 0; rows = []; who = {}
        for el in range(20, -13, -4):
            r = ""
            for az in range(-35, 36, 5):
                h = t.ray_cast(e, q @ V((sin(rad(az))*cos(rad(el)), cos(rad(az))*cos(rad(el)), sin(rad(el))))); tot += 1
                if h[0] is None: ok += 1; r += " ."
                else: r += " #"; w = own[h[2]]; who[w] = who.get(w, 0)+1
            rows.append(f"{el:4d} {r}")
        res[sname] = ok/tot; print(f"  view {sname}: {100*ok/tot:.0f} % clear  blocked by {dict(sorted(who.items(), key=lambda z: -z[1])[:4])}")
        if show: print("\n".join(rows))
    return res

def seats_ok(*skip):
    """Head room over each seat (>= 1.08 m) and elbow room around a 0.66 m wide blob."""
    t, own = _tree(False)
    for o in sorted((o for o in bpy.data.objects if o.name.startswith("seat_") and o.type == 'EMPTY'), key=lambda o: o.name):
        W = o.matrix_world; hs = []
        for a in range(0, 360, 45):
            for r in (0.0, 0.14):
                h = t.ray_cast(W @ V((r*cos(rad(a)), r*sin(rad(a)), 0.12)), V((0, 0, 1))); hs.append(9 if h[0] is None else h[3]+0.12)
        el = {}
        for z in (0.35, 0.6):
            for a in range(0, 360, 15):
                h = t.ray_cast(W @ V((0, 0, z)), (W.to_3x3() @ V((sin(rad(a)), cos(rad(a)), 0)))); d = 9 if h[0] is None else h[3]
                if d < 0.32: el[a] = min(el.get(a, 9), round(d, 2))
        flag = "" if min(hs) >= 1.08 else "  <-- LOW"; print(f"  {o.name}: head room {min(min(hs), 9):.2f}{flag}  tight at {el if el else '-'}")

def edge_wear(obs, wide=0.022):
    """Keep the paint-wear channel on the crest of bevelled edges only (not on whole small parts, rods or wing skins)."""
    for o in obs:
        bm = bmesh.new(); bm.from_mesh(o.data); big = set(); c = o.data.color_attributes["Color"]
        for f in bm.faces:
            if f.calc_area()/max(e.calc_length() for e in f.edges) > wide: big.update(v.index for v in f.verts)
        for v in bm.verts:
            if v.index in big or not any(e.other_vert(v).index in big for e in v.link_edges): q = c.data[v.index].color; c.data[v.index].color = (q[0], 0.0, q[2], 1.0)
        bm.free()

def finish(name, root, required=(), pivots=(), ao=0.7, pilots=(), lo=15000, hi=35000):
    """Checks, AO bake (glass must not shade the cockpit) and export."""
    if pilots: vision(*pilots)
    seats_ok()
    base = ["hull", "col_1", "col_2", "col_3", "contact_f", "contact_l", "contact_r", "exit_l", "exit_r", "engine", "fuel"]
    k.check(required=base+list(required)+list(pivots), pivots=["hull"]+list(pivots), max_tris=99999 if "--fat" in sys.argv else hi)
    bake = k.bake_ao
    def patched(obs, **kw):
        bake([o for o in obs if not o.name.startswith("glass")], **kw); edge_wear([o for o in obs if not o.name.startswith("glass")])
        for o in obs:
            if o.name.startswith("glass"):
                c = o.data.color_attributes.new("Color", 'FLOAT_COLOR', 'POINT'); o.data.color_attributes.active_color = c
                for d in c.data: d.color = (1, 0, 0.5, 1)
            elif o.name.startswith(("rotor_", "prop_")): # no dust on spinning parts
                for d in o.data.color_attributes["Color"].data: d.color = (d.color[0], d.color[1], 1.0, 1.0)
    k.bake_ao = patched
    try: k.export(os.path.join(OUT, name+".glb"), ao=True, ao_dist=ao, rays=8 if FAST else 24)
    finally: k.bake_ao = bake
    n = k.tri_count(); cn = sum(len(p.vertices)-2 for o in bpy.data.objects if o.name.startswith("col_") for p in o.data.polygons); print(f"  {name}: {n-cn} visible tris, nodes: {len(bpy.data.objects)}"); assert n >= lo, "too coarse for the budget"

MODELS = {}
def model(f): MODELS[f.__name__] = f; return f

def flir(p, r=0.15, material="paint_dark", mount=0.10):
    """Sensor ball hanging below p."""
    x, y, z = p; c = V((x, y, z-mount-r)); o = [k.cyl("m", r*0.7, mount+r*0.5, (x, y, z-(mount+r*0.5)/2), 'z', material, seg=16), k.ellipsoid("b", (r, r, r), c, material, 16, 10)]
    for sx in (-1, 1): o.append(k.cyl("yk", r*0.62, 0.03, c+V((sx*r*0.98, 0, 0)), 'x', "metal_dark", seg=14))
    for dx, dz, rr in ((-0.42, 0.16, 0.30), (0.40, 0.22, 0.24), (0.06, -0.42, 0.22)): o.append(k.lathe("l", [(rr*r*1.2, 0), (rr*r*1.2, r*0.14), (rr*r, r*0.14), (rr*r, r*0.08), (0, r*0.08)], c+V((dx*r, r*0.80, dz*r)), 'y', "lens" if rr > 0.23 else "black", 12, close=False))
    return merge(o, "flir")

def cutter(p, L=0.34, h=0.20, up=1, y0=0.0):
    """Wire strike cutter fin, leaning forward."""
    x, y, z = p; return merge([solid([(y, z-0.02*up), (y-0.16, z-0.02*up), (y+L*0.55, z+h*up), (y+L*0.62, z+h*0.92*up)], 0.022, x, 'yz', "metal_dark", 0.004), beam((x, y+0.02, z+0.01*up), (x, y+L*0.50, z+h*0.55*up), 0.018, 0.018, "metal")], "cutter")

def fill(B, y0, y1, z0, z1, off=0.05, material="polymer_black", x0=-9, x1=9, holes=(), n=4):
    """Part of the fuselage's inside volume as a solid: bulkheads, dashboards, shelves that fit the skin."""
    o = B.solid(-off, max(y0, y1), min(y0, y1), n, material); boolean(o, [slab("s", rect(x0, x1, -30, 30), z0, z1, 'xy', material)], 'INTERSECT')
    if holes: boolean(o, list(holes))
    return o

def circle(x, y, r, n=16): return [(x+r*cos(2*pi*i/n), y+r*sin(2*pi*i/n)) for i in range(n)]

def saddle(ob, *bodies, off=0.03):
    """Trim a cowling with the fuselage it sits on; leaves it open underneath (cheap, never pokes into the cabin)."""
    for B in bodies:
        c = B.solid(-off, n=30, material="hay"); boolean(ob, [c]); bm = bmesh.new(); bm.from_mesh(ob.data); hi = [i for i, q in enumerate(ob.data.materials) if q and q.name == "hay"]
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in hi], context='FACES'); bm.to_mesh(ob.data); bm.free()
    return ob

def bubble(B, minus=(), n=22, seg=36, y0=None, y1=None):
    """Glass sheet of a canopy body, trimmed where it dives into the given solids."""
    o = B.solid(0, y0, y1, n, "glass", seg); boolean(o, minus, 'DIFFERENCE', keep=True) if minus else None
    bm = bmesh.new(); bm.from_mesh(o.data); gi = [i for i, q in enumerate(o.data.materials) if q and q.name == "glass"]
    caps = [f for f in bm.faces if f.material_index not in gi or (abs(f.normal.y) > 0.9999 and f.calc_area() > 0.02)]
    bmesh.ops.delete(bm, geom=caps, context='FACES'); bm.to_mesh(o.data); bm.free(); return o

def hoop(B, y, w, h, S=None, material="paint", dy=0.0, a0=-30, a1=210, n=26, sink=0.012, off=0.0):
    """Canopy bow following body B at station y (dy = how far the top leans back), only where it is outside surface S."""
    P = []; N = []
    for i in range(n+1):
        a = lerp(a0, a1, i/n); yy = y-dy*max(0.0, sin(rad(a))); q = B.pt(yy, a, off)
        if S is not None:
            try:
                if S.top(q.x, q.y)[0].z > q.z+0.004: continue
            except ValueError: pass
        P.append(q); N.append(B.nrm(yy, a))
    return band(P, N, w, h, material, False, sink=sink)

def nacelle(B, x, r_in, y_lip, depth, S=20, blades=16, material="paint", cuts=()):
    """Engine pod from a Body with its front opened to a fan face."""
    o = B.solid(0, n=9, material=material, seg=22); q = B.par(y_lip-0.02); zc = (q[2]+q[3])/2
    boolean(o, [k.lathe("c", [(0, -depth), (r_in*0.9, -depth), (r_in, 0.0), (r_in*1.12, 0.10), (0, 0.10)], (0, y_lip, zc), 'y', "black", S, close=False), *cuts]); f = fan(r_in*0.9, y_lip-depth+0.06, 0, zc, blades); tint(o, lambda c: c.y < B.yb+0.004, "metal_dark")
    return [place(p, p.location+V((x, 0, 0))) for p in (o, f)]

def lantern(p, r=0.11, h=0.26, material="metal_worn"):
    """Infra-red jammer: ribbed glass drum on a neck."""
    o = [k.cyl("nk", r*0.55, 0.12, (0, 0, 0.04), 'z', "paint_dark", seg=12), k.lathe("b", [(r*0.9, 0.09), (r, 0.10), (r*0.92, 0.10+h), (r*0.5, 0.13+h), (0, 0.13+h)], (0, 0, 0), 'z', "black", 10, close=False)]
    for i in range(3): o.append(k.lathe("rg", [(r*1.0, 0.0), (r*1.06, 0.006), (r*1.06, 0.022), (r*0.98, 0.028)], (0, 0, 0.10+h*(0.08+0.40*i)), 'z', material, 10, close=False))
    return place(merge(o, "lantern"), p)

def flares(p, n, fwd=(0, 1, 0), nx=3, ny=5, c=0.055):
    """Flare dispenser block."""
    w, l = nx*c+0.03, ny*c+0.03; o = [k.box("b", (w, l, 0.07), (0, 0, 0.02), "metal_dark", 0.008, 1)]
    for i in range(nx):
        for j in range(ny): o.append(raw("t", [(x+(i-(nx-1)/2)*c, y+(j-(ny-1)/2)*c, 0.0565) for x, y in rect(-c*0.38, c*0.38, -c*0.38, c*0.38)], [(0, 1, 2, 3)], "metal_worn" if (i+j) % 4 else "black"))
    return on(merge(o, "flares"), p, n, fwd)

def oleo(p0, p1, r=0.05, f=0.55, material="paint_light"):
    """Shock strut: fat cylinder at p0, chromed piston towards p1."""
    a, b = V(p0), V(p1); m = a.lerp(b, f); d = (b-a).normalized(); return merge([rod(a, m, r, material, 12), rod(m-d*0.02, m+d*0.03, r*1.18, "metal_dark", 12), rod(m, b, r*0.66, "chrome", 10)], "oleo")

def door_gun(root, s, p, foot, style="west", outboard=True):
    """turret_s -> gun_s -> muzzle_s at trunnion p. Rests pointing forward."""
    sx = -1 if s == "l" else 1; T = node([yoke(p, foot)], f"turret_{s}", root, p); g = mg(style)
    if outboard and ((style == "west") == (sx > 0)): g2 = k.mirror(g); drop(g); g = g2
    g.location = V(p); G = k.join([g], f"gun_{s}", p, T); mk(root, f"muzzle_{s}", V(p)+V((0, 0.835, 0.012)), parent=G)
    if s == "l": [mk(root, f"hand_{q}", V(p)+V((a*0.062, -0.435, 0.0)), parent=G) for q, a in (("l", -1), ("r", 1))] # node names are unique, so only one gun can have them
    return T, G

# =============================================================== 1. light helicopter
@model
def heli_light():
    k.reset(); R = k.empty("heli_light")
    B = Body([(2.22, 0.0, 1.13, 1.13, 1.13, 2.2, 2.2), (2.19, 0.20, 1.31, 0.96, 1.13, 2.2, 2.2), (2.08, 0.42, 1.55, 0.80, 1.14, 2.2, 2.2), (1.85, 0.62, 1.80, 0.67, 1.16, 2.3, 2.4), (1.50, 0.75, 2.01, 0.56, 1.20, 2.4, 2.6),
              (1.00, 0.815, 2.14, 0.50, 1.25, 2.5, 2.8), (0.40, 0.835, 2.21, 0.48, 1.28, 2.6, 2.8), (-0.30, 0.82, 2.21, 0.49, 1.30, 2.6, 2.8), (-0.85, 0.74, 2.18, 0.60, 1.40, 2.5, 2.5), (-1.35, 0.57, 2.11, 0.86, 1.55, 2.4, 2.3),
              (-1.85, 0.35, 2.03, 1.25, 1.68, 2.2, 2.2), (-2.25, 0.21, 1.97, 1.52, 1.75, 2.1, 2.1), (-2.70, 0.155, 1.93, 1.63, 1.78, 2, 2), (-5.22, 0.10, 1.92, 1.73, 1.825, 2, 2), (-5.36, 0.04, 1.87, 1.78, 1.825, 2, 2)])
    H = Hull(B, 46, seg=32); H.hollow(0.045, 2.10, -0.95, 0.66, GREY, "metal_dark", n=20, seg=28)
    fr = rnd([(0.07, 0.72), (0.90, 0.72), (0.98, 0.92), (0.98, 1.56), (0.80, 1.95), (0.07, 2.01)], 0.09); bk = rnd([(-0.84, 0.96), (-0.66, 0.74), (-0.07, 0.72), (-0.07, 2.01), (-0.70, 1.99), (-0.84, 1.86)], 0.09)
    H.window(slab("w", [(0.035, 1.02), (1.2, 1.02), (1.2, 2.6), (0.035, 2.6)], 1.07, 3, 'xz'), slab("w", [(-0.035, 1.02), (-0.035, 2.6), (-1.2, 2.6), (-1.2, 1.02)], 1.07, 3, 'xz'),
             slab("w", [(0.035, 0.72), (1.2, 0.72), (1.2, 0.955), (0.035, 0.955)], 1.28, 3, 'xz'), slab("w", [(-0.035, 0.72), (-0.035, 0.955), (-1.2, 0.955), (-1.2, 0.72)], 1.28, 3, 'xz'))
    for sx in (-1, 1): H.window(slab("w", rnd(rect(*sorted((sx*0.12, sx*0.52)), 0.40, 0.94), 0.07), 1.9, 3, 'xy'), trim=0.028)
    H.door(slab("d", fr, -2, 2), slab("d", bk, -2, 2)); H.build(); S = H.sk
    # ---- roof hump, mast, engine
    D = Body([(0.86, 0.0, 2.17, 2.10, 2.12, 2.2, 2), (0.80, 0.09, 2.21, 2.05, 2.12, 2.2, 2), (0.52, 0.18, 2.28, 2.0, 2.12, 2.3, 2), (0.10, 0.235, 2.33, 2.0, 2.12, 2.6, 2), (-0.35, 0.25, 2.345, 2.0, 2.12, 2.6, 2), (-0.85, 0.23, 2.32, 1.95, 2.1, 2.5, 2), (-1.35, 0.17, 2.24, 1.9, 2.05, 2.3, 2), (-1.80, 0.09, 2.10, 1.85, 1.98, 2.2, 2), (-2.0, 0.0, 2.0, 1.95, 1.97, 2, 2)], 24)
    dg = D.solid(n=26); DS = Surf(dg); H.add(dg, k.lathe("mast", [(0.16, 2.28), (0.15, 2.36), (0.085, 2.40), (0.06, 2.62)], (0, 0, 0), 'z', "metal_dark", 18), k.lathe("sw", [(0.10, 2.345), (0.185, 2.35), (0.19, 2.385), (0.10, 2.39)], (0, 0, 0), 'z', "metal_worn", 18))
    H.add(D.patch(0.44, -0.28, 50, 130, 0.01), D.ring(-0.60, 0.014, 5, 175))
    for sx in (-1, 1):
        p, n = DS.side(-0.72, 2.17, sx); H.add(grille(p, n, 0.17, 0.34, (0, 1, 0), 6)); H.add(k.pipe("lnk", [(sx*0.12, 0.10, 2.30), (sx*0.13, 0.08, 2.37)], 0.012, "metal", 8))
    p, n = D.pt(0.42, 90), V((0, 0.25, 1)); H.add(antenna(D.pt(-1.05, 90), (0, 0, 1), 0.17, 0.15), lamp(D.pt(0.60, 90), (0, 0.2, 1), "light_red", 0.032), scoop(D.pt(-0.18, 90), (0, 0, 1), 0.30, 0.42, 0.10, material="paint"))
    H.add(nozzle(0.145, 0.165, 0.46, (0, -2.02, 1.20), rot=(-9, 0, 0)), k.lathe("ring", [(0.17, 0), (0.185, 0.03), (0.17, 0.06)], (0, -1.72, 1.235), 'y', "paint_dark", 20, close=False, rot=(-9, 0, 0)))
    # ---- skin details
    H.sym(B.patch(-0.99, -1.66, 285, 338, 0.010), B.patch(-0.99, -1.55, 344, 398, 0.010), B.patch(-0.30, 0.75, 286, 318, 0.008))
    H.add(B.ring(1.055, 0.05, h=0.006, flat=False, material="paint", a0=-60, a1=240), B.ring(-0.965, 0.016), B.ring(-2.62, 0.045, h=0.008, flat=False), B.ring(-3.9, 0.014), B.ring(-4.72, 0.03, h=0.006, flat=False), B.patch(-1.75, -2.45, 65, 115, 0.012, "paint_dark"))
    for sx in (-1, 1):
        for y, z in ((0.985, 1.18), (0.985, 1.62), (-0.865, 1.25), (-0.865, 1.62)): p, n = S.side(y+(0.035 if y > 0 else -0.035), z, sx); H.add(on(k.box("hinge", (0.055, 0.07, 0.03), (0, 0, 0.012), "metal_dark", 0.008, 1), p, n))
        H.add(k.pipe("rail", [S.side(0.80, 2.035, sx)[0], V((sx*0.70, 0.78, 2.10)), V((sx*0.70, -0.62, 2.10)), S.side(-0.66, 2.035, sx)[0]], 0.014, "metal_dark", 8)) # grab rail over the doors
        p, n = S.side(-1.22, 1.62, sx); H.add(cap(p, n, 0.065) if sx > 0 else grille(p, n, 0.18, 0.26, (0, 1, 0), 5))
    H.add(lamp(S.bot(0, 1.55)[0], (0, 0.75, -0.65), "light_white", 0.055), flir((0, 1.86, 0.71), 0.135, mount=0.05), antenna(S.bot(0.0, 0.05)[0], (0, 0, -1), 0.15, 0.16), antenna(S.bot(0.0, -0.45)[0], (0, 0, -1), 0.11, 0.12))
    H.add(cutter((0, 1.12, 2.125), 0.40, 0.21), cutter((0, 1.14, 0.505), 0.36, 0.17, -1), rod((0.10, 2.10, 0.98), (0.10, 2.42, 0.97), 0.010, "metal", 8), rod((-0.10, 2.10, 0.98), (-0.10, 2.42, 0.97), 0.010, "metal", 8), whip(B.pt(-3.0, 90), (0, -0.5, 1), 0.75), whip(B.pt(-2.05, 270), (0, -0.6, -1), 0.5))
    # ---- tail
    fin = Wing([(1.80, -4.42, 0.74, 0, 0.10), (2.68, -4.93, 0.46, 0, 0.09), (2.76, -5.02, 0.32, 0, 0.06)], vertical=True, camber=0); ven = Wing([(1.02, -5.16, 0.20, 0, 0.09), (1.10, -5.08, 0.32, 0, 0.10), (1.82, -4.62, 0.64, 0, 0.10)], vertical=True, camber=0)
    H.add(fin.piece(1.80, 2.76), ven.piece(1.02, 1.82), fin.seam((1.95, 0.66), (2.66, 0.62)), fin.seam((1.95, 0.66), (2.66, 0.62), False), rod((0, -5.08, 1.10), (0, -5.44, 0.94), 0.022, "metal_dark", 10), k.ellipsoid("bmp", (0.034, 0.05, 0.034), (0, -5.44, 0.94), "metal_worn", 10, 8))
    st = Wing([(0, -4.93, 0.42, 2.70, 0.11), (0.80, -4.99, 0.36, 2.70, 0.10)]); H.add(*mirrored([st.piece(0, 0.80), st.seam((0.06, 0.66), (0.78, 0.66))]))
    ep = Wing([(2.55, -5.05, 0.30, 0.82, 0.07), (2.62, -4.98, 0.40, 0.82, 0.08), (2.84, -5.02, 0.36, 0.82, 0.08), (2.88, -5.08, 0.24, 0.82, 0.06)], vertical=True, camber=0); e = ep.piece(2.55, 2.88); H.add(*mirrored([e]))
    H.add(lamp((0.835, -5.15, 2.72), (1, 0, 0), "green", 0.022), lamp((-0.835, -5.15, 2.72), (-1, 0, 0), "light_red", 0.022), lamp((0, -5.20, 2.755), (0, 0, 1), "light_white", 0.024), lamp((0, -5.36, 1.83), (0, -1, 0), "light_white", 0.022))
    H.add(k.lathe("gb", [(0.05, -0.20), (0.085, -0.17), (0.10, -0.04), (0.10, 0.06), (0.05, 0.10)], (0, -5.02, 1.83), 'x', "metal_worn", 16))
    # ---- skids
    sk = [k.pipe("skid", [(1.02, 2.02, 0.32), (1.02, 1.92, 0.20), (1.02, 1.74, 0.095), (1.02, 1.50, 0.052), (1.02, 1.2, 0.046), (1.02, -1.38, 0.046)], 0.045, "metal_dark", 12), k.ellipsoid("plug", (0.045, 0.05, 0.045), (1.02, -1.38, 0.046), "metal_dark", 12, 8), k.ellipsoid("plug", (0.045, 0.045, 0.05), (1.02, 2.02, 0.32), "metal_dark", 12, 8)]
    for y0, y1 in ((0.80, 0.92), (-0.72, -0.60)):
        sk += [fair((0.44, y0, 0.66), (1.0, y1, 0.09), 0.24, 0.085, "paint", 0.16, 0.06, 14), k.lathe("clamp", [(0.05, -0.11), (0.060, -0.10), (0.060, 0.10), (0.05, 0.11)], (1.02, y1, 0.046), 'y', "metal_worn", 12), k.lathe("boot", [(0.17, -0.05), (0.15, 0.0), (0.12, 0.03)], (0.50, y0+0.01, 0.60), 'z', "paint_dark", 14, rot=(0, -42, 0))]
    sk += [k.box("step", (0.16, 0.26, 0.025), (0.84, 1.10, 0.34), "metal_dark", 0.006, 1), rod((0.72, 1.02, 0.42), (0.86, 1.10, 0.34), 0.014, "metal_dark", 8)]
    for y in (1.1, 0.3, -0.3, -1.1): sk.append(k.box("shoe", (0.07, 0.34, 0.016), (1.02, y, 0.008), "metal_worn", 0.004, 1))
    H.sym(sk)
    # ---- cabin
    H.add(floor(B, -0.93, 1.95, 0.66, 0.045))
    for sx in (-1, 1):
        x = sx*0.36; H.add(seat((x, 0.62, 0.94), 0, 0.50, 0.664), stick((x+0.02, 1.16, 0.664), (x+0.02, 1.06, 1.28)), pedals(x, 1.56, 0.664), lever((x-0.30, 0.40, 0.74), (x-0.30, 0.83, 1.18)))
    H.add(solid([(1.36, 0.66), (1.36, 1.02), (1.445, 1.40), (1.58, 1.40), (1.80, 1.06), (1.80, 0.70)], 0.40, 0, 'yz', "polymer_black", 0.02, 2), solid([(1.40, 1.395), (1.64, 1.35), (1.65, 1.38), (1.43, 1.435)], 0.46, 0, 'yz', "gear_dark", 0.008, 1))
    H.add(panel([('m', -0.095, 0.09, 0.165, 0.165), ('m', 0.095, 0.09, 0.165, 0.165), ('g', -0.13, -0.055, 0.036), ('g', -0.043, -0.055, 0.036), ('g', 0.043, -0.055, 0.036), ('g', 0.13, -0.055, 0.036), ('s', -0.15, -0.125, 5), ('s', 0.04, -0.125, 5), ('l', -0.02, -0.125, "light_amber"), ('l', 0.005, -0.125, "light_red")], (0, 1.398, 1.21), -12.6))
    H.add(solid([(0.72, 0.66), (0.72, 0.80), (1.36, 0.92), (1.36, 0.66)], 0.17, 0, 'yz', "polymer_black", 0.015, 1), panel([('b', 0, 0, 0.14, 0.13, "metal_dark"), ('s', -0.04, 0.02, 4), ('s', -0.04, -0.03, 4), ('b', 0, 0.17, 0.14, 0.16, "metal_dark"), ('g', 0, 0.19, 0.035), ('b', 0, 0.36, 0.14, 0.16, "metal_dark"), ('s', -0.04, 0.38, 4), ('s', -0.04, 0.33, 4)], (0, 0.86, 0.835), -79))
    H.add(k.box("mastbox", (0.24, 0.16, 1.55), (0, -0.02, 1.42), "paint_dark", 0.03, 1), k.box("cage", (0.05, 0.05, 1.5), (0.56, -0.02, 1.40), "metal_dark", 0.01, 1), k.box("cage", (0.05, 0.05, 1.5), (-0.56, -0.02, 1.40), "metal_dark", 0.01, 1))
    H.add(k.box("aux", (1.06, 0.42, 0.40), (0, -0.66, 0.87), "polymer_green", 0.05, 2), k.box("strap", (0.05, 0.44, 0.42), (-0.3, -0.66, 0.87), "gear_dark", 0.02, 1), k.box("strap", (0.05, 0.44, 0.42), (0.3, -0.66, 0.87), "gear_dark", 0.02, 1), k.box("rad", (0.42, 0.26, 0.22), (-0.22, -0.70, 1.18), "metal_dark", 0.02, 1), k.box("rad2", (0.34, 0.26, 0.16), (0.26, -0.70, 1.15), "gear_dark", 0.02, 1), k.cyl("ext", 0.055, 0.34, (0.44, -0.34, 0.85), 'z', "red", seg=12, bevel=0.02))
    H.add(digits(S, "06", -3.35, 1.785, 0.15, "paint_light", lift=0.007, step=0.035))
    for q in H.panes: q.name = "g"
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    # ---- benches, armament
    be = [k.box("plank", (0.40, 1.86, 0.05), (1.10, -0.14, 0.715), "polymer_black", 0.018, 2), k.box("pad", (0.36, 0.72, 0.02), (1.10, 0.29, 0.742), "gear_dark", 0.008, 1), k.box("pad", (0.36, 0.72, 0.02), (1.10, -0.54, 0.742), "gear_dark", 0.008, 1), k.pipe("edge", [(1.30, 0.79, 0.69), (1.30, -1.07, 0.69)], 0.022, "metal_dark", 10), k.pipe("back", [(0.93, 0.79, 0.69), (0.93, -1.07, 0.69)], 0.018, "metal_dark", 8)]
    for y in (0.62, -0.86): be += [rod((0.70, y, 0.67), (1.30, y, 0.69), 0.022, "metal_dark", 10), rod((1.22, y, 0.69), (1.03, y+(0.24 if y > 0 else 0.22), 0.08), 0.018, "metal_dark", 8)]
    for y in (0.29, -0.54): be += [k.ribbon("lan", [(0.86, y+0.20, 1.02), (0.96, y+0.21, 0.80), (1.05, y+0.20, 0.757), (1.20, y+0.12, 0.757)], 0.045, 0.008, "yellow", normal=(0.4, 0, 1))]
    node(mirrored(be), "benches", R)
    ar = [k.pipe("beam", [(0.62, -0.12, 1.12), (0.95, -0.12, 1.16), (1.62, -0.12, 1.16)], 0.045, "metal_dark", 12), k.box("rk", (0.09, 0.34, 0.08), (1.12, -0.12, 1.09), "metal_dark", 0.012, 1), k.box("rk", (0.09, 0.60, 0.08), (1.50, -0.12, 1.13), "metal_dark", 0.012, 1), rod((0.74, -0.12, 0.92), (1.10, -0.12, 1.13), 0.022, "metal_dark", 8)]
    g = minigun(0.86); g.location = V((1.12, -0.06, 0.965)); p = pod(7, 0.135, 1.66); p.location = V((1.50, -0.10, 0.955)); ar += [g, p, k.ribbon("feed", [(1.03, -0.12, 0.955), (0.94, -0.18, 0.99), (0.84, -0.30, 1.08), (0.72, -0.40, 1.10)], 0.10, 0.03, "metal_worn", normal=(0, 0, 1))]
    A = node(mirrored(ar), "armament", R)
    for sx, s in ((-1, "l"), (1, "r")): mk(R, f"muzzle_pod_{s}", (sx*1.50, 0.75, 0.955), parent=A)
    mk(R, "muzzle_cannon", (-1.12, 0.80, 0.965), parent=A); mk(R, "muzzle_cannon_r", (1.12, 0.80, 0.965), parent=A)
    main_rotor((0, 0, 2.66), 4.20, 6, 0.20, 0.07, 0.70, "west", (8, -1), parent=R, scale=0.60, phase=30); tail_rotor((-0.22, -5.02, 1.83), 0.70, 4, 0.13, -1, parent=R, scale=0.75)
    # ---- markers
    mk(R, "seat_pilot", (-0.36, 0.62, 0.94)); mk(R, "seat_copilot", (0.36, 0.62, 0.94))
    for i, (sx, y) in enumerate(((-1, 0.29), (-1, -0.54), (1, 0.29), (1, -0.54))): mk(R, f"seat_cargo_{i+1}", (sx*1.12, y, 0.755), (0, 0, -90*sx))
    for n, q in {"exit_l": (-2.0, 0.4, 0), "exit_r": (2.0, 0.4, 0), "engine_1": (0, -2.04, 1.20), "exhaust_1": (0, -2.04, 1.20), "engine": (0, -1.35, 1.65), "fuel": (0, -0.2, 0.62), "ammo": (0, -0.66, 0.9), "contact_f": (0, 1.45, 0), "contact_l": (-1.02, -1.05, 0), "contact_r": (1.02, -1.05, 0),
                 "pylon_1": (-1.50, -0.10, 1.09), "pylon_2": (1.50, -0.10, 1.09), "light_head_l": (-0.05, 1.62, 0.53), "light_head_r": (0.05, 1.62, 0.53), "light_tail_l": (-0.84, -5.15, 2.72), "light_tail_r": (0.84, -5.15, 2.72), "optic_gunner": (0, 2.02, 0.52)}.items(): mk(R, n, q)
    col(R, 1, csec(2.05, -0.36, 0.36, 0.84, 1.48, 0.1)+csec(1.25, -0.76, 0.76, 0.56, 2.02, 0.24)+csec(-0.90, -0.72, 0.72, 0.62, 2.18, 0.24)); col(R, 2, csec(-0.90, -0.42, 0.42, 0.90, 2.14)+csec(-2.6, -0.16, 0.16, 1.60, 1.95)+csec(-5.36, -0.10, 0.10, 1.72, 1.93))
    col(R, 3, csec(-4.55, -0.06, 0.06, 1.5, 2.0)+csec(-5.0, -0.06, 0.06, 1.04, 2.78)+csec(-5.38, -0.06, 0.06, 1.04, 2.78)); col(R, 4, csec(-4.95, -0.84, 0.84, 2.60, 2.80)+csec(-5.38, -0.84, 0.84, 2.60, 2.80)); col(R, 5, csec(0.7, -0.2, 0.2, 2.1, 2.3)+csec(0.1, -0.24, 0.24, 2.1, 2.75)+csec(-1.4, -0.2, 0.2, 2.0, 2.3))
    finish("heli_light", R, ["glass", "benches", "armament", "seat_pilot", "seat_copilot", "engine_1", "muzzle_cannon", "muzzle_pod_l", "muzzle_pod_r"]+[f"seat_cargo_{i}" for i in range(1, 5)], ["rotor_main", "rotor_tail"], 0.6, ("seat_pilot", "seat_copilot"))

# =============================================================== 2. western transport helicopter
@model
def heli_transport_west():
    k.reset(); R = k.empty("heli_transport_west")
    B = Body([(4.58, 0.0, 1.13, 1.13, 1.13, 2.4, 2.4), (4.55, 0.24, 1.33, 0.93, 1.12, 2.4, 2.4), (4.42, 0.47, 1.46, 0.77, 1.10, 2.6, 2.6), (4.12, 0.74, 1.56, 0.64, 1.10, 2.9, 3.0), (3.80, 0.92, 1.68, 0.58, 1.12, 3.1, 3.4), (3.40, 1.06, 2.00, 0.55, 1.18, 3.3, 4.0),
              (3.02, 1.14, 2.25, 0.55, 1.28, 3.6, 4.6), (2.60, 1.18, 2.345, 0.55, 1.32, 4.0, 5.0), (1.50, 1.18, 2.35, 0.55, 1.32, 4.0, 5.0), (-1.90, 1.18, 2.35, 0.55, 1.32, 4.0, 5.0), (-2.60, 1.09, 2.34, 0.63, 1.38, 3.6, 4.0), (-3.40, 0.87, 2.32, 0.82, 1.50, 3.0, 3.2),
              (-4.30, 0.60, 2.30, 1.06, 1.64, 2.7, 2.7), (-5.50, 0.46, 2.28, 1.27, 1.76, 2.5, 2.5), (-7.50, 0.34, 2.28, 1.50, 1.88, 2.4, 2.4), (-8.90, 0.27, 2.30, 1.62, 1.95, 2.3, 2.3), (-9.60, 0.15, 2.22, 1.76, 1.98, 2.2, 2.2), (-9.80, 0.0, 2.0, 2.0, 2.0, 2, 2)])
    H = Hull(B, 32, seg=28, ys=(3.0, 2.3, 1.0, -1.95)); H.hollow((0.030, 0.055, 2.30), 4.25, -1.97, 0.72, GREY, "metal_dark", n=12, seg=24)
    wl = rnd([(0.225, 1.60), (0.86, 1.57), (0.96, 1.76), (0.83, 2.17), (0.225, 2.25)], 0.06); cw = rnd(rect(-0.155, 0.155, 1.60, 2.26), 0.05); chin = rnd([(0.30, 0.76), (0.72, 0.80), (0.80, 1.10), (0.30, 1.12)], 0.06)
    H.window(slab("w", wl, 2.98, 5, 'xz'), slab("w", [(-a, b) for a, b in wl], 2.98, 5, 'xz'), slab("w", cw, 2.98, 5, 'xz'), slab("w", chin, 3.55, 5, 'xz'), slab("w", [(-a, b) for a, b in chin], 3.55, 5, 'xz'))
    H.window(slab("w", rnd([(2.36, 1.42), (3.46, 1.40), (3.40, 1.66), (3.05, 2.08), (2.36, 2.13)], 0.07), -2, 2))
    for sx in (-1, 1): H.window(slab("w", rnd(rect(*sorted((sx*0.17, sx*0.72)), 2.42, 2.88), 0.07), 1.9, 3, 'xy'), trim=0.028)
    cab = rnd([(-1.02, 0.76), (0.82, 0.76), (0.82, 2.09), (-1.02, 2.09)], 0.12); H.door(slab("d", cab, -2, 2)); H.door(slab("d", rnd([(1.44, 1.36), (2.18, 1.36), (2.18, 2.09), (1.44, 2.09)], 0.08), -2, 2)); H.build(); S = H.sk
    # ---- roof deck: gearbox fairing, engines, exhausts
    F = Body([(2.66, 0.0, 2.335, 2.315, 2.32, 2.4, 2), (2.52, 0.30, 2.44, 2.315, 2.33, 2.5, 4), (2.10, 0.46, 2.66, 2.315, 2.35, 2.7, 4), (1.50, 0.55, 2.90, 2.315, 2.38, 3.0, 4), (0.80, 0.58, 3.03, 2.315, 2.4, 3.2, 4), (0.0, 0.56, 3.06, 2.315, 2.42, 3.2, 4), (-1.0, 0.54, 3.02, 2.315, 2.42, 3.2, 4), (-2.0, 0.48, 2.92, 2.315, 2.4, 3.0, 4), (-2.3, 0.45, 2.88, 2.2, 2.39, 2.9, 3), (-3.0, 0.38, 2.76, 2.1, 2.35, 2.7, 2), (-4.2, 0.22, 2.50, 2.1, 2.28, 2.4, 2), (-5.4, 0.0, 2.25, 2.1, 2.2, 2, 2)], 28)
    fo = F.solid(n=17, seg=20); FS = Surf(fo); N = Body([(0.36, 0.27, 2.90, 2.34, 2.62, 2.6, 2.6), (0.30, 0.32, 2.95, 2.29, 2.62, 2.7, 2.7), (-0.20, 0.34, 2.98, 2.26, 2.62, 3.2, 3.2), (-1.70, 0.34, 2.97, 2.26, 2.62, 3.4, 3.4), (-2.25, 0.31, 2.93, 2.30, 2.62, 3.2, 3.2)], 28)
    H.add(fo, F.ring(1.02, 0.016, 5, 175), F.ring(-0.62, 0.016, 5, 175), F.ring(-2.40, 0.016, 5, 175), F.patch(0.55, -0.35, 62, 118, 0.012), F.patch(-1.1, -2.1, 66, 114, 0.012, "paint_dark"))
    for sx in (-1, 1):
        nx = sx*0.80; H.add(nacelle(N, nx, 0.205, 0.36, 0.34))
        for y0, y1 in ((-0.10, -0.85), (-0.95, -1.62)): q = N.patch(y0, y1, *((-20, 62) if sx > 0 else (118, 200)), 0.012); H.add(place(q, (nx, 0, 0)))
        H.add(place(N.ring(-0.05, 0.03, h=0.006, flat=False), (nx, 0, 0)))
        secs = [[(nx+(x*w+dx)*sx, y+x*w*sk, z*h+2.60+dz) for x, z in rnd(rect(-0.5, 0.5, -0.5, 0.5), 0.12, 2)] for y, w, h, dx, dz, sk in ((-2.15, 0.60, 0.60, 0.0, 0.0, 0), (-2.55, 0.56, 0.58, 0.05, 0.02, 0.0), (-2.95, 0.48, 0.56, 0.16, 0.04, 0.35), (-3.22, 0.44, 0.52, 0.27, 0.06, 0.65))]
        hs = k.loft("hirss", secs, "metal_dark"); hS = Surf(hs); H.add(hs); c = V((nx+sx*0.285, -3.235, 2.66)); nn = V((sx*0.55, -0.84, 0)).normalized(); H.add(grille(c, nn, 0.42, 0.40, (0, 0, 1), 4, "metal_worn", 0, 0.05))
        for i in range(3): p, n = hS.side(-2.52-0.16*i, 2.62, sx); H.add(grille(p, n, 0.10, 0.36, (0, 0, 1), 5, "metal_worn"))
        p, n = FS.side(1.55, 2.62, sx); H.add(grille(p, n, 0.30, 0.22, (0, 0, 1), 5)); H.add(antenna(B.pt(-6.6, 270+sx*30), B.nrm(-6.6, 270+sx*30), 0.18, 0.18))
    H.add(k.lathe("mast", [(0.36, 2.98), (0.33, 3.07), (0.17, 3.12), (0.135, 3.16), (0.125, 3.56)], (0, 0, 0), 'z', "metal_dark", 20), k.lathe("sw", [(0.17, 3.10), (0.36, 3.105), (0.37, 3.15), (0.17, 3.16)], (0, 0, 0), 'z', "metal_worn", 20), lantern((0, -2.55, 2.81), 0.12, 0.24), antenna((0, 1.6, 2.86), (0, 0.2, 1), 0.16, 0.17), scoop(F.pt(-0.95, 90), (0, 0, 1), 0.34, 0.40, 0.10))
    for a in range(3): t = 2*pi*a/3+0.5; H.add(rod((0.20*cos(t), 0.20*sin(t), 3.00), (0.29*cos(t), 0.29*sin(t), 3.12), 0.024, "metal", 8))
    # ---- skin details
    H.add(B.ring(-2.02, 0.016), B.ring(-4.36, 0.05, h=0.007, flat=False), B.ring(-6.35, 0.016), B.ring(-8.42, 0.04, h=0.007, flat=False), B.ring(4.02, 0.016, 28, 152), B.patch(4.36, 4.06, 52, 128, 0.010))
    for sx in (-1, 1):
        H.add(S.outline(rnd([(2.27, 0.80), (3.30, 0.80), (3.60, 1.30), (3.52, 1.70), (3.10, 2.17), (2.27, 2.20)], 0.08), 'side', sx=sx, w=0.018)); p, n = S.side(2.36, 1.24, sx); H.add(handle(p+V((0, 0.0, 0)), p+V((0, 0.17, 0)), n, 0.045))
        H.add(beam((sx*1.215, -2.98, 2.135), (sx*1.215, 0.90, 2.135), 0.045, 0.045, "metal_dark"), beam((sx*1.200, -2.98, 0.715), (sx*1.200, 0.90, 0.715), 0.05, 0.035, "metal_dark"))
        # sliding door parked behind the opening
        d = solid(rnd(rect(-2.92, -1.09, 0.745, 2.10), 0.12), 0.045, 0, 'yz', "paint", 0.012, 1); d.location.x = sx*1.232; g = []
        for y in (-2.45, -1.56): c = rnd(rect(y-0.31, y+0.31, 1.42, 1.96), 0.08); boolean(d, [slab("c", c, -2, 2)]); g.append(raw("dg", [(sx*1.235, a, b) for a, b in c], [tuple(range(len(c)))], "glass")); H.add(band([(sx*1.2545, a, b) for a, b in c], [(sx, 0, 0)]*len(c), 0.035, 0.006, "rubber", True, shift=0.006*sx))
        H.panes += g; H.add(d, handle((sx*1.254, -1.20, 1.22), (sx*1.254, -1.20, 1.38), (sx, 0, 0), 0.05), k.box("em", (0.02, 0.62, 0.36), (sx*1.255, -2.0, 1.05), "paint", 0.006, 1))
        p, n = S.side(-2.62, 1.05, sx); H.add(cap(p, n, 0.085)); H.add(k.box("step", (0.10, 0.22, 0.03), (sx*1.20, 2.62, 0.70), "metal_dark", 0.008, 1), handle(S.side(2.22, 1.62, sx)[0], S.side(2.22, 1.92, sx)[0], (sx, 0, 0), 0.05))
        H.add(rod((sx*0.30, 2.62, 2.34), (sx*0.34, 2.68, 2.50), 0.020, "paint_dark", 8), rod((sx*0.34, 2.66, 2.50), (sx*0.34, 3.02, 2.50), 0.014, "metal", 8)); H.add(lamp(S.bot(sx*0.36, 3.80)[0], (0, 0.6, -0.8), "light_white", 0.07))
        H.add(beam(S.front(sx*0.26, 1.60)[0]+V((0, 0.01, 0)), S.front(sx*0.50, 1.95)[0]+V((0, 0.015, 0.01)), 0.014, 0.014, "black", bevel=0), lamp(S.side(-3.9, 2.05, sx)[0], (sx, 0, 0), "green" if sx > 0 else "light_red", 0.028))
        H.add(B.patch(-3.0, -4.1, *((-28, 24) if sx > 0 else (156, 208)), 0.010))
    H.add(cutter((0, 2.72, 2.345), 0.48, 0.28), cutter((0, 3.70, 0.565), 0.42, 0.18, -1), antenna(S.bot(0, 1.3)[0], (0, 0, -1), 0.20, 0.18), antenna(S.bot(0, -0.6)[0], (0, 0, -1), 0.16, 0.2), lamp(S.bot(0, 0.4)[0], (0, 0, -1), "light_red", 0.04), k.box("dop", (0.42, 0.55, 0.06), (0, -3.6, 0.88), "paint_dark", 0.02, 1, rot=(-14, 0, 0)))
    H.add(k.pipe("hf", [B.pt(-4.7, 200)+V((-0.10, 0, 0)), B.pt(-6.2, 200)+V((-0.11, 0, 0)), B.pt(-8.0, 200)+V((-0.10, 0, 0))], 0.016, "metal_worn", 8)); [H.add(rod(B.pt(y, 200), B.pt(y, 200)+V((-0.11, 0, 0)), 0.012, "metal_dark", 6)) for y in (-4.75, -5.8, -6.9, -7.95)]
    p, n = S.side(-5.05, 1.70, 1); H.add(flares(p, n)); p, n = S.side(-5.05, 1.70, -1); H.add(flares(p, n))
    for i in range(5): p, n = S.side(-2.35-0.11*i, 1.45+0.0*i, 1); H.add(k.box("st", (0.02, 0.09, 0.035), p+V((-0.004, 0, -0.45+0.0)), "black", 0, 1)) if i in (0, 2, 4) else None
    H.add(digits(S, "204", -5.95, 1.95, 0.26, "paint_light", lift=0.009, step=0.06))
    # ---- tail
    fin = Wing([(1.72, -8.50, 1.85, 0, 0.20), (2.30, -8.66, 1.66, 0, 0.19), (3.66, -9.70, 1.10, 0, 0.17), (3.82, -9.86, 0.92, 0, 0.13), (3.88, -9.98, 0.72, 0, 0.06)], vertical=True, camber=0, n=9)
    H.add(fin.piece(1.72, 3.88), fin.seam((2.42, 0.02), (2.42, 0.97)), fin.seam((2.42, 0.02), (2.42, 0.97), False), fin.seam((2.42, 0.70), (3.62, 0.66)), fin.seam((2.42, 0.70), (3.62, 0.66), False), lamp((0, -10.80, 3.70), (0, -1, 0.1), "light_white", 0.03), lamp((0, -10.25, 3.875), (0, 0, 1), "light_red", 0.045))
    H.add(k.lathe("gbx", [(0.10, -0.12), (0.19, -0.08), (0.22, 0.10), (0.19, 0.22), (0.10, 0.26)], (0, -10.18, 3.52), 'x', "paint_dark", 18), k.ellipsoid("gbf", (0.19, 0.42, 0.21), (0.0, -10.10, 3.52), "paint", 14, 8))
    H.add(k.box("tk", (0.42, 0.36, 0.16), (0, -7.62, 1.46), "paint_dark", 0.05, 2), fair((0, -7.46, 1.50), (0, -7.72, 0.42), 0.22, 0.12, "paint_light", 0.15, 0.10), oleo((0, -7.92, 1.52), (0, -7.74, 0.50), 0.045)); H.add(*[beam((sx*0.13, -7.74, 0.42), (sx*0.13, -7.80, 0.20), 0.035, 0.11, "paint_light", (0, 1, 0)) for sx in (-1, 1)]); H.add(k.box("fk", (0.30, 0.15, 0.07), (0, -7.73, 0.44), "paint_light", 0.015, 1), wheel(0.205, 0.17, (0, -7.80, 0.205)))
    # ---- main gear
    mg_ = [fair((1.04, 2.02, 0.70), (1.30, 1.18, 0.38), 0.13, 0.22, "paint", 0.11, 0.16, 14, (0, 0, 1)), oleo((1.20, 1.52, 1.62), (1.33, 1.17, 0.48), 0.062, 0.60, "paint_light"), solid([(1.70, 0.60), (2.42, 0.60), (2.34, 0.92), (1.86, 0.98)], 0.20, 1.13, 'yz', "paint", 0.035, 2), k.box("br", (0.12, 0.20, 0.14), (1.20, 1.54, 1.64), "paint", 0.03, 1), rod((1.18, 1.15, 0.36), (1.52, 1.15, 0.335), 0.05, "metal_dark", 10), wheel(0.335, 0.25, (1.42, 1.15, 0.335), side=1), k.box("stp", (0.15, 0.24, 0.02), (1.36, 1.62, 0.60), "metal_dark", 0.005, 1), k.pipe("hose", [(1.22, 1.46, 1.40), (1.28, 1.34, 1.0), (1.30, 1.22, 0.60), (1.26, 1.18, 0.42)], 0.010, "rubber", 6)]
    H.sym(mg_)
    # ---- cockpit
    H.add(floor(B, -1.95, 4.15, 0.72, 0.055, step=0.36)); H.add(fill(B, 3.98, 3.55, 1.14, 1.575, 0.058, "polymer_black"), fill(B, 3.98, 3.49, 1.565, 1.60, 0.058, "gear_dark"), k.box("con", (0.36, 1.10, 0.42), (0, 3.02, 0.93), "polymer_black", 0.02, 1))
    it = []
    for sx in (-1, 1): it += [('m', sx*0.66, 0.02, 0.235, 0.255), ('m', sx*0.40, 0.02, 0.235, 0.255), ('g', sx*0.84, 0.06, 0.036), ('s', sx*0.60-0.06, -0.155, 5)]
    it += [('g', x, z, 0.048) for x in (-0.12, 0.0, 0.12) for z in (0.08, -0.04)]+[('l', -0.15+0.03*i, 0.15, c) for i, c in enumerate(("light_red", "light_amber", "light_amber", "green", "light_amber", "light_red"))]+[('s', -0.12, -0.12, 10)]
    H.add(panel(it, (0, 3.545, 1.36), 0), panel([('b', 0, z, 0.30, 0.17, "metal_dark") for z in (0.40, 0.20, 0.0, -0.20, -0.40)]+[('s', -0.09, z, 7) for z in (0.42, 0.23, -0.02, -0.22, -0.42)]+[('m', 0, 0.02, 0.18, 0.13), ('g', -0.08, 0.16, 0.026), ('g', 0.08, 0.16, 0.026)], (0, 3.02, 1.142), -90))
    for sx in (-1, 1):
        x = sx*0.50; H.add(seat((x, 2.85, 1.05), 0, 0.52, 0.724), stick((x+0.02, 3.40, 0.724), (x+0.02, 3.29, 1.39)), pedals(x, 3.72, 0.724), lever((x-0.32, 2.62, 0.82), (x-0.30, 3.06, 1.29)))
    H.add(k.box("over", (0.42, 0.55, 0.05), (0, 2.82, 2.25), "polymer_black", 0.015, 1, rot=(-6, 0, 0))); H.add(fill(B, 2.31, 2.27, 0.72, 2.3, 0.05, GREY, holes=[slab("h", rnd(rect(-0.86, 0.86, 0.60, 2.12), 0.10), 1.9, 2.6, 'xz', GREY)]))
    # ---- cabin
    seats = [(-0.74, -1.42, 0), (0.0, -1.42, 0), (0.74, -1.42, 0), (-0.74, 0.98, 180), (0.0, 0.98, 180), (0.74, 0.98, 180), (-0.37, -0.22, 90), (0.37, -0.22, -90)]
    for x, y, a in seats: H.add(seat((x, y, 1.05), a, 0.50, 0.724, "troop"))
    for sx in (-1, 1): H.add(seat((sx*0.50, 1.82, 1.06), -90*sx, 0.50, 0.724, "troop"), k.box("ammo", (0.20, 0.34, 0.30), (sx*0.98, 1.24, 0.88), "polymer_green", 0.015, 1), rod((sx*1.02, -1.80, 0.72), (sx*1.02, -1.80, 2.2), 0.018, "metal_worn", 8))
    H.add(fill(B, -1.90, -1.95, 0.72, 2.3, 0.05, "gear_dark")); H.add(k.cyl("ext", 0.07, 0.40, (0.95, -1.82, 1.60), 'z', "red", seg=12, bevel=0.02), k.box("aid", (0.34, 0.12, 0.26), (0.42, -1.83, 1.92), "white", 0.02, 1), k.box("lite", (0.10, 0.22, 0.03), (0, 0.38, 2.285), "light_white", 0, 1))
    # ---- door guns
    for s, sx in (("l", -1), ("r", 1)):
        p = (sx*1.44, 1.82, 1.56); H.add(beam((sx*1.10, 1.82, 1.325), (sx*1.45, 1.82, 1.325), 0.09, 0.05, "metal_dark"), k.cyl("pv", 0.045, 0.07, (sx*1.44, 1.82, 1.335), 'z', "metal_worn", seg=12), rod((sx*1.17, 1.64, 1.10), (sx*1.40, 1.80, 1.30), 0.018, "metal_dark", 8), rod((sx*1.17, 2.0, 1.10), (sx*1.40, 1.84, 1.30), 0.018, "metal_dark", 8)); door_gun(R, s, p, (sx*1.44, 1.82, 1.34))
        mk(R, f"seat_gunner_{s}", (sx*0.50, 1.82, 1.06), (0, 0, -90*sx))
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    st = Wing([(0.0, -9.42, 1.16, 1.98, 0.13), (0.20, -9.42, 1.16, 1.98, 0.13), (2.10, -9.62, 0.82, 1.98, 0.12), (2.19, -9.68, 0.66, 1.98, 0.06)], camber=0); sr = [st.piece(0.10, 2.19), st.seam((0.3, 0.30), (2.05, 0.30)), st.seam((0.3, 0.72), (2.05, 0.72)), st.seam((1.15, 0.04), (1.15, 0.96))]; sl = [k.mirror(o) for o in sr]; node(sr, "elevator_r", R, (0.9, -9.80, 1.98)); node(sl, "elevator_l", R, (-0.9, -9.80, 1.98))
    # ---- rotors
    bf = []
    for a in range(4):
        q = [k.box("ba", (0.62, 0.10, 0.05), (0.42, 0, 0.21), "metal_worn", 0.015, 1), k.cyl("bw", 0.10, 0.12, (0.74, 0, 0.21), 'z', "metal_dark", seg=14), k.cyl("bw", 0.05, 0.16, (0.74, 0, 0.21), 'z', "metal", seg=10)]
        for o in q: o.matrix_world = Matrix.Rotation(rad(90*a+45), 4, 'Z') @ o.matrix_world
        bf += q
    main_rotor((0, 0, 3.60), 8.18, 4, 0.55, 0.22, 1.35, "west", (9, -2), 0.28, R, 1.18, 45, zplate=-0.36, extra=bf+[k.cyl("ped", 0.10, 0.24, (0, 0, 0.14), 'z', "metal_dark", seg=14)]); tail_rotor((0.50, -10.18, 3.52), 1.68, 4, 0.26, 1, parent=R, scale=1.5)
    # ---- markers
    for n, x in (("seat_pilot", -0.50), ("seat_copilot", 0.50)): mk(R, n, (x, 2.85, 1.05))
    for i, (x, y, a) in enumerate(seats): mk(R, f"seat_cargo_{i+1}", (x, y, 1.05), (0, 0, a))
    for n, q in {"exit_l": (-2.1, -0.1, 0), "exit_r": (2.1, -0.1, 0), "engine_1": (-1.12, -3.25, 2.66), "engine_2": (1.12, -3.25, 2.66), "exhaust_1": (-1.12, -3.25, 2.66), "exhaust_2": (1.12, -3.25, 2.66), "engine": (0, -1.1, 2.65), "fuel": (0, -2.5, 1.3), "ammo": (0, 1.3, 0.95), "contact_f": (0, -7.80, 0), "contact_l": (-1.42, 1.15, 0), "contact_r": (1.42, 1.15, 0),
                 "light_head_l": (-0.36, 3.82, 0.55), "light_head_r": (0.36, 3.82, 0.55), "light_tail_l": (-0.1, -10.82, 3.70), "light_tail_r": (0.1, -10.82, 3.70)}.items(): mk(R, n, q)
    col(R, 1, csec(4.52, -0.30, 0.30, 0.92, 1.36)+csec(3.70, -0.98, 0.98, 0.56, 1.78, 0.15)+csec(2.85, -1.16, 1.16, 0.55, 2.32, 0.2)); col(R, 2, csec(2.85, -1.18, 1.18, 0.55, 2.35, 0.2)+csec(-2.0, -1.18, 1.18, 0.55, 2.35, 0.2)); col(R, 3, csec(-2.0, -1.16, 1.16, 0.56, 2.34)+csec(-4.3, -0.60, 0.60, 1.04, 2.32)); col(R, 4, csec(-4.3, -0.60, 0.60, 1.04, 2.34)+csec(-9.7, -0.22, 0.22, 1.68, 2.30))
    col(R, 5, csec(-8.7, -0.15, 0.15, 1.9, 2.4)+csec(-9.9, -0.15, 0.15, 1.9, 3.88)+csec(-10.8, -0.12, 0.12, 2.5, 3.88)); col(R, 6, csec(2.4, -0.5, 0.5, 2.3, 2.5)+csec(0.8, -1.12, 1.12, 2.3, 3.05)+csec(-2.4, -1.12, 1.12, 2.3, 3.0)+csec(-4.0, -0.25, 0.25, 2.3, 2.5))
    finish("heli_transport_west", R, ["glass", "seat_pilot", "seat_copilot", "seat_gunner_l", "seat_gunner_r", "engine_1", "engine_2", "muzzle_l", "muzzle_r"]+[f"seat_cargo_{i}" for i in range(1, 9)], ["rotor_main", "rotor_tail", "turret_l", "gun_l", "turret_r", "gun_r", "elevator_l", "elevator_r"], 0.8, ("seat_pilot", "seat_copilot"))

# =============================================================== 3. eastern transport helicopter
@model
def heli_transport_east():
    k.reset(); R = k.empty("heli_transport_east")
    B = Body([(5.28, 0.0, 1.48, 1.48, 1.48, 2.2, 2.2), (5.25, 0.30, 1.77, 1.19, 1.48, 2.2, 2.2), (5.12, 0.60, 2.07, 0.98, 1.50, 2.3, 2.4), (4.82, 0.91, 2.42, 0.81, 1.54, 2.4, 2.6), (4.40, 1.11, 2.70, 0.71, 1.60, 2.5, 2.9), (3.90, 1.22, 2.89, 0.65, 1.66, 2.6, 3.2), (3.30, 1.26, 2.97, 0.62, 1.70, 2.7, 3.4),
              (-1.90, 1.26, 2.98, 0.62, 1.70, 2.7, 3.4), (-2.70, 1.23, 2.98, 0.74, 1.76, 2.6, 3.0), (-3.50, 1.08, 2.97, 1.08, 1.92, 2.4, 2.4), (-4.20, 0.82, 2.95, 1.58, 2.20, 2.2, 2.2), (-4.90, 0.59, 2.92, 1.96, 2.42, 2.1, 2.1), (-5.60, 0.49, 2.89, 2.05, 2.47, 2, 2), (-11.50, 0.30, 2.83, 2.30, 2.56, 2, 2), (-11.95, 0.22, 2.78, 2.38, 2.58, 2, 2), (-12.10, 0.0, 2.58, 2.58, 2.58, 2, 2)])
    H = Hull(B, 26, seg=28, ys=(3.96, 3.04, 0.5, -1.0, -2.9)); H.hollow((0.030, 0.055, 3.05), 5.16, -3.05, 0.95, "plaster_c", "metal_dark", n=13, seg=26)
    ui = rnd([(0.045, 1.63), (0.90, 1.63), (0.90, 2.30), (0.62, 2.56), (0.045, 2.62)], 0.05, 2); uo = rnd(rect(0.935, 1.5, 1.63, 2.44), 0.05, 2); li = rnd(rect(0.045, 0.56, 1.04, 1.50), 0.05, 2); lo = rnd(rect(0.64, 1.5, 1.04, 1.50), 0.05, 2); fl = lambda q: [(-a, b) for a, b in q]
    for q, y in ((ui, 4.30), (uo, 4.00), (li, 4.40), (lo, 4.22)): H.window(slab("w", q, y, 7, 'xz'), slab("w", fl(q), y, 7, 'xz'))
    H.window(slab("w", rnd(rect(3.18, 3.86, 1.63, 2.46), 0.09), -2, 2), trim=0.05, th=0.014)
    for y in (2.25, 1.35, 0.45, -0.45, -1.35, -2.20): H.window(slab("w", circle(y, 1.98, 0.225, 12), 0, 2), trim=0.05, th=0.010)
    for y in (0.95, 0.05, -0.85, -1.75): H.window(slab("w", circle(y, 1.98, 0.225, 12), -2, 0), trim=0.05, th=0.010)
    H.door(slab("d", rnd(rect(1.70, 2.64, 1.0, 2.48), 0.12), -2, 0)); H.build(); S = H.sk
    # ---- engine deck
    C = Body([(3.56, 0.74, 3.52, 2.5, 3.10, 3.0, 3), (3.50, 0.84, 3.62, 2.5, 3.10, 3.0, 3), (2.60, 0.90, 3.72, 2.5, 3.10, 3.0, 3), (1.20, 0.89, 3.78, 2.5, 3.10, 3.0, 3), (0.40, 0.81, 3.92, 2.5, 3.10, 2.8, 3), (-0.60, 0.71, 3.87, 2.5, 3.05, 2.7, 3), (-1.60, 0.59, 3.66, 2.5, 3.0, 2.6, 3), (-2.60, 0.45, 3.40, 2.6, 2.95, 2.5, 3), (-3.70, 0.28, 3.15, 2.6, 2.9, 2.3, 2), (-4.70, 0.12, 2.97, 2.6, 2.85, 2.2, 2), (-5.20, 0.0, 2.88, 2.7, 2.8, 2, 2)])
    cs = C.solid(n=20, seg=28); H.add(saddle(cs, B)); CS = Surf(cs)
    H.add(C.ring(2.55, 0.016, 5, 175), C.ring(0.98, 0.04, 5, 175, h=0.007, flat=False), C.ring(-0.95, 0.016, 5, 175), C.line([(3.4, 90), (1.0, 90)]), C.patch(2.40, 1.15, 100, 150, 0.012), C.patch(2.40, 1.15, 30, 80, 0.012), C.patch(0.35, -0.75, 20, 62, 0.012), C.patch(0.35, -0.75, 118, 160, 0.012))
    for sx in (-1, 1):
        x, z = sx*0.43, 3.24; H.add(k.lathe("pzu", [(0.36, 3.40), (0.40, 3.50), (0.415, 3.62), (0.405, 3.72), (0.375, 3.74), (0.355, 3.71), (0.34, 3.56)], (x, 0, z), 'y', "paint", 18, close=False), k.lathe("in", [(0.36, 3.56), (0, 3.56)], (x, 0, z), 'y', "black", 16, close=False), k.lathe("dome", [(0, 3.68), (0.27, 3.68), (0.315, 3.72), (0.30, 3.80), (0.23, 3.90), (0.12, 3.965), (0, 3.985)], (x, 0, z), 'y', "metal_worn", 18, close=False), k.lathe("stem", [(0.10, 3.55), (0.10, 3.70)], (x, 0, z), 'y', "metal_dark", 10, close=False))
        d = V((sx*0.94, -0.34, 0.0)); e = V((sx*1.17, 0.60, 3.33)); n = nozzle(0.21, 0.235, 0.46, (0, 0, 0), depth=0.72, seg=16); n.matrix_world = Matrix.Rotation(rad(70*sx), 4, 'Z'); n.location = e; H.add(n); q = k.lathe("col", [(0.23, -0.03), (0.30, -0.02), (0.30, 0.02), (0.23, 0.04)], (0, 0, 0), 'y', "paint_dark", 18, close=False); q.matrix_world = Matrix.Rotation(rad(70*sx), 4, 'Z'); q.location = e-d*0.32; H.add(q)
        p, nn = CS.side(-0.25, 3.35, sx); H.add(grille(p, nn, 0.24, 0.46, (0, 1, 0), 6)); p, nn = CS.side(-1.75, 3.25, sx); H.add(grille(p, nn, 0.20, 0.34, (0, 1, 0), 5)); p, nn = CS.side(1.85, 3.0, sx); H.add(cap(p, nn, 0.08))
    H.add(k.lathe("mast", [(0.40, 3.80), (0.36, 3.92), (0.18, 3.97), (0.145, 4.02), (0.135, 4.40)], (0, 0, 0), 'z', "metal_dark", 14), k.lathe("sw", [(0.18, 3.95), (0.40, 3.955), (0.41, 4.01), (0.18, 4.02)], (0, 0, 0), 'z', "metal_worn", 16), lantern((0, -2.05, 3.50), 0.13, 0.26), scoop(C.pt(3.02, 90), (0, 0, 1), 0.44, 0.60, 0.14))
    # ---- skin details
    H.add(B.ring(2.92, 0.016), B.ring(-2.96, 0.045, h=0.008, flat=False), B.ring(-5.62, 0.055, h=0.010, flat=False), B.ring(-7.6, 0.016), B.ring(-9.6, 0.016), B.line([(-3.0, 270), (-4.75, 270)], 0.03), B.ring(-11.5, 0.05, h=0.008, flat=False))
    for sx in (-1, 1):
        A = (-34, 2) if sx > 0 else (178, 214); H.add(B.patch(4.14, 3.06, *A, 0.022, "paint_dark"), S.outline(circle(-3.42, 2.05, 0.26, 14), 'side', sx=sx, w=0.03, h=0.012, flat=False), B.line([(-3.0, 0 if sx > 0 else 180), (-4.4, 0 if sx > 0 else 180)]))
        for y in (-5.80, -6.16): a = 24 if sx > 0 else 156; H.add(flares(B.pt(y, a, 0.02), B.nrm(y, a), (0, 1, 0), 3, 5))
        t = k.lathe("tank", [(0, 1.52), (0.16, 1.50), (0.29, 1.40), (0.355, 1.24), (0.365, 1.05), (0.365, -0.52), (0.35, -0.68), (0.27, -0.84), (0.15, -0.93), (0, -0.95)], (sx*1.53, 0, 1.06), 'y', "paint", 14, close=False); H.add(t, cap((sx*1.53, 1.10, 1.42), (0, 0, 1), 0.07))
        for y in (0.80, -0.45): H.add(k.lathe("strap", [(0.366, y-0.03), (0.376, y-0.026), (0.376, y+0.026), (0.366, y+0.03)], (sx*1.53, 0, 1.06), 'y', "metal_dark", 14, close=False), beam((sx*1.24, y, 1.36), (sx*1.50, y, 1.42), 0.05, 0.03, "metal_dark"))
        H.add(solid([(-0.98, 0.86), (1.50, 0.86), (1.36, 1.22), (-0.86, 1.22)], 0.24, sx*1.28, 'yz', "paint", 0.03, 1)) # fairing behind the tank
        H.add(rod((sx*0.62, 5.02, 1.24), (sx*0.66, 5.48, 1.24), 0.013, "metal", 8), beam(S.front(sx*0.10, 1.66)[0]+V((0, 0.012, 0)), S.front(sx*0.42, 2.12)[0]+V((0, 0.016, 0.0)), 0.014, 0.014, "black", bevel=0), lamp(S.bot(sx*0.42, 4.35)[0], (0, 0.6, -0.8), "light_white", 0.075), lamp(S.side(2.80, 1.30, sx)[0], (sx, 0, 0), "green" if sx > 0 else "light_red", 0.030))
        H.add(antenna(B.pt(-8.6, 270+sx*40), B.nrm(-8.6, 270+sx*40), 0.20, 0.16))
    H.add(beam((-1.29, 0.20, 2.56), (-1.29, 2.76, 2.56), 0.05, 0.05, "metal_dark"), handle(S.side(2.74, 1.55, -1)[0], S.side(2.74, 1.95, -1)[0], (-1, 0, 0), 0.05), k.box("dstep", (0.16, 0.60, 0.03), (-1.34, 2.17, 0.70), "metal_dark", 0.008, 1), rod((-0.90, 1.95, 0.76), (-1.36, 1.95, 0.70), 0.016, "metal_dark", 6), rod((-0.90, 2.40, 0.76), (-1.36, 2.40, 0.70), 0.016, "metal_dark", 6))
    H.add(solid([(-5.95, 2.12), (-7.25, 2.18), (-7.25, 2.02), (-7.05, 1.92), (-6.15, 1.90), (-5.95, 1.98)], 0.42, 0, 'yz', "paint_dark", 0.04, 1), antenna(S.bot(0, 1.0)[0], (0, 0, -1), 0.20, 0.2), antenna(S.bot(0, -1.2)[0], (0, 0, -1), 0.20, 0.2), lamp(S.bot(0, -0.3)[0], (0, 0, -1), "light_red", 0.045), lamp(B.pt(-7.0, 90), (0, 0, 1), "light_red", 0.05))
    for a, b in (((0.0, -11.6, 3.35), (0.0, -5.0, 3.30)), ((0.0, -5.0, 3.30), (0.0, -4.6, 2.95))): H.add(rod(a, b, 0.006, "black", 5))
    H.add(digits(S, "27", -8.6, 2.57, 0.42, "yellow", lift=0.010, step=0.07))
    # ---- tail
    fin = Wing([(2.30, -11.02, 1.30, 0, 0.26), (2.90, -11.40, 1.22, 0, 0.23), (3.85, -12.14, 0.86, 0, 0.20), (4.06, -12.32, 0.66, 0, 0.14), (4.12, -12.42, 0.48, 0, 0.06)], vertical=True, camber=0, n=9)
    H.add(fin.piece(2.30, 4.12), fin.seam((2.95, 0.02), (2.95, 0.97)), fin.seam((2.95, 0.02), (2.95, 0.97), False), lamp((0, -12.98, 3.80), (0, -1, 0), "light_white", 0.03), lamp((0, -12.62, 4.115), (0, 0, 1), "light_red", 0.045), k.ellipsoid("gb", (0.21, 0.40, 0.24), (0, -12.62, 3.75), "paint", 14, 8), k.lathe("gbx", [(0.10, -0.32), (0.16, -0.28), (0.20, -0.12), (0.20, 0.05)], (0, -12.68, 3.75), 'x', "paint_dark", 16))
    st = Wing([(0.0, -10.10, 0.90, 2.58, 0.13), (1.40, -10.26, 0.72, 2.58, 0.11), (1.48, -10.32, 0.56, 2.58, 0.05)], camber=0); H.sym([st.piece(0, 1.48), st.seam((0.3, 0.70), (1.38, 0.70))])
    H.add(rod((0.16, -10.75, 2.36), (0, -11.42, 1.60), 0.028, "metal_dark", 8), rod((-0.16, -10.75, 2.36), (0, -11.42, 1.60), 0.028, "metal_dark", 8), rod((0, -11.72, 2.45), (0, -11.42, 1.60), 0.034, "metal_worn", 8), k.box("skid", (0.14, 0.30, 0.05), (0, -11.42, 1.58), "metal_worn", 0.015, 1, rot=(-12, 0, 0)))
    # ---- wheels
    H.sym([oleo((1.20, -1.15, 1.86), (2.02, -1.25, 0.50), 0.075, 0.55, "paint_light"), rod((1.05, -0.72, 0.78), (2.02, -1.22, 0.47), 0.045, "paint", 10), rod((1.05, -1.60, 0.78), (2.02, -1.28, 0.47), 0.045, "paint", 10), rod((1.98, -1.25, 0.47), (2.16, -1.25, 0.46), 0.06, "metal_dark", 10), wheel(0.46, 0.29, (2.22, -1.25, 0.46), side=1, seg=18), k.box("lug", (0.12, 0.22, 0.18), (1.20, -1.15, 1.88), "paint", 0.03, 1)])
    H.add(oleo((0, 3.12, 0.86), (0, 3.02, 0.36), 0.065, 0.5), k.cyl("ax", 0.035, 0.34, (0, 3.00, 0.30), 'x', "metal_dark", seg=10), rod((0, 3.55, 0.72), (0, 3.06, 0.42), 0.03, "paint_light", 8), wheel(0.30, 0.15, (-0.15, 3.00, 0.30), side=-1, seg=14), wheel(0.30, 0.15, (0.15, 3.00, 0.30), side=1, seg=14))
    # ---- cockpit
    H.add(floor(B, -3.03, 5.02, 0.95, 0.055, step=0.42)); H.add(fill(B, 4.93, 4.60, 1.26, 1.60, 0.058, "plaster_c"), fill(B, 4.96, 4.54, 1.60, 1.635, 0.058, "gear_dark"), fill(B, 2.92, 2.87, 0.95, 2.95, 0.05, "plaster_c", holes=[slab("h", rnd(rect(-0.36, 0.36, 0.6, 2.62), 0.06), 2.6, 3.4, 'xz', "plaster_c")]), k.box("con", (0.34, 0.62, 0.52), (0, 4.28, 1.21), "plaster_c", 0.02, 1))
    it = []
    for sx in (-1, 1): it += [('b', sx*0.55, 0.0, 0.56, 0.30, "black")]+[('g', sx*(0.55+dx), dz, r) for dx, dz, r in ((-0.19, 0.075, 0.056), (-0.05, 0.065, 0.066), (0.10, 0.075, 0.056), (-0.19, -0.065, 0.050), (-0.06, -0.075, 0.056), (0.07, -0.07, 0.050), (0.20, -0.02, 0.046))]
    it += [('b', 0, 0.02, 0.42, 0.26, "black")]+[('g', x, z, 0.044) for x in (-0.12, 0, 0.12) for z in (0.08, -0.035)]+[('l', -0.12+0.06*i, 0.142, c) for i, c in enumerate(("light_red", "light_amber", "green", "light_amber", "light_red"))]
    H.add(panel(it, (0, 4.572, 1.43), 0), panel([('b', 0, 0, 0.30, 0.52, "metal_dark"), ('s', -0.10, 0.18, 8), ('s', -0.10, 0.10, 8), ('s', -0.10, 0.02, 8), ('g', -0.07, -0.10, 0.04), ('g', 0.07, -0.10, 0.04), ('s', -0.10, -0.20, 8)], (0, 4.28, 1.478), -90), panel([('b', 0, 0, 0.60, 0.42, "metal_dark"), ('s', -0.24, 0.12, 8), ('s', 0.03, 0.12, 8), ('s', -0.24, 0.0, 8), ('s', 0.03, 0.0, 8), ('g', -0.15, -0.12, 0.04), ('g', 0.15, -0.12, 0.04)], (0, 3.86, 2.80), 78))
    for sx in (-1, 1):
        x = sx*0.62; H.add(seat((x, 3.72, 1.36), 0, 0.52, 0.954, mat_f="plaster_c"), stick((x+0.02, 4.30, 0.954), (x+0.02, 4.16, 1.70)), pedals(x, 4.62, 0.954), lever((x-0.31, 3.48, 1.08), (x-0.30, 3.93, 1.60)))
    # ---- cabin
    for sx in (-1, 1):
        b = [k.box("pan", (0.42, 4.44, 0.035), (sx*0.86, -0.66, 1.292), "canvas", 0.01, 1), k.box("back", (0.025, 4.44, 0.42), (sx*1.135, -0.66, 1.62), "canvas", 0, 1), k.pipe("rl", [(sx*0.65, 1.56, 1.29), (sx*0.65, -2.88, 1.29)], 0.018, "metal_worn", 8), k.pipe("rl", [(sx*1.12, 1.56, 1.84), (sx*1.12, -2.88, 1.84)], 0.016, "metal_worn", 6)]
        for i in range(6): y = 1.50-0.86*i; b.append(k.pipe("leg", [(sx*1.10, y, 1.27), (sx*0.66, y, 1.27), (sx*0.70, y, 0.955)], 0.014, "metal_worn", 6))
        for i in range(6): y = 1.18-0.73*i; b += [k.ribbon("belt", [(sx*1.10, y+0.16*q, 1.80), (sx*1.09, y+0.17*q, 1.42), (sx*0.98, y+0.18*q, 1.318)], 0.045, 0.012, "gear_dark", normal=(1, 0, 0.2)) for q in (1,)]
        H.add(b); [mk(R, f"seat_cargo_{i+1+(0 if sx < 0 else 6)}", (sx*0.84, 1.18-0.73*i, 1.31), (0, 0, 90*sx)) for i in range(6)]
    H.add(k.box("crate", (0.5, 0.8, 0.42), (0.86, 2.35, 1.165), "polymer_green", 0.02, 1), k.box("lid", (0.52, 0.82, 0.05), (0.86, 2.35, 1.39), "paint_dark", 0.01, 1), k.cyl("ext", 0.07, 0.42, (1.08, 2.80, 1.62), 'z', "red", seg=12), *[k.box("lt", (0.12, 0.30, 0.04), (0, y, 2.905), "light_white", 0, 1) for y in (1.2, -1.0)])
    H.add(seat((-0.66, 2.17, 1.31), 90, 0.46, 0.954, "troop"), k.box("ammo", (0.30, 0.20, 0.24), (-0.98, 1.66, 1.07), "polymer_green", 0.012, 1), beam((-1.235, 1.66, 1.50), (-1.235, 2.68, 1.50), 0.05, 0.05, "metal_dark"), beam((-1.20, 2.17, 1.50), (-1.58, 2.17, 1.50), 0.07, 0.05, "metal_dark"), k.cyl("pv", 0.045, 0.07, (-1.56, 2.17, 1.51), 'z', "metal_worn", seg=12), rod((-1.26, 2.17, 1.16), (-1.52, 2.17, 1.48), 0.020, "metal_dark", 8))
    door_gun(R, "l", (-1.56, 2.17, 1.74), (-1.56, 2.17, 1.52), "east"); mk(R, "seat_gunner_l", (-0.66, 2.17, 1.31), (0, 0, 90))
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    # ---- outriggers and rocket pods
    ar = []
    for y in (0.62, -0.30): ar += [rod((1.16, y, 1.74), (2.98, y, 1.74), 0.045, "metal_dark", 10), rod((1.10, y, 2.42), (2.80, y, 1.78), 0.030, "metal_dark", 8)]
    ar += [rod((1.20, -0.30, 1.74), (2.92, 0.62, 1.74), 0.024, "metal_dark", 8)]
    for x in (2.12, 2.76): p = pod(20, 0.25, 1.72); p.location = V((x, 0.16, 1.36)); ar += [p, k.box("py", (0.09, 1.10, 0.13), (x, 0.16, 1.67), "paint_dark", 0.015, 1)]
    A = node(mirrored(ar), "armament", R)
    for sx, s in ((-1, "l"), (1, "r")): mk(R, f"muzzle_pod_{s}", (sx*2.44, 1.06, 1.36), parent=A)
    for i, x in enumerate((-2.76, -2.12, 2.12, 2.76)): mk(R, f"pylon_{i+1}", (x, 0.16, 1.61))
    main_rotor((0, 0, 4.42), 10.50, 5, 0.56, 0.42, 1.55, "east", (9, -1), 0, R, 1.38, 18, zplate=-0.32); tail_rotor((-0.46, -12.68, 3.75), 1.95, 3, 0.29, -1, parent=R, scale=1.7)
    # ---- markers
    mk(R, "seat_pilot", (-0.62, 3.72, 1.36)); mk(R, "seat_copilot", (0.62, 3.72, 1.36))
    for n, q in {"exit_l": (-2.3, 2.15, 0), "exit_r": (2.3, 2.15, 0), "exit_back": (0, -5.6, 0), "engine_1": (-1.20, 0.58, 3.33), "engine_2": (1.20, 0.58, 3.33), "exhaust_1": (-1.20, 0.58, 3.33), "exhaust_2": (1.20, 0.58, 3.33), "engine": (0, 1.8, 3.25), "fuel": (-1.53, 0.3, 1.06), "ammo": (0.86, 2.35, 1.2), "contact_f": (0, 3.0, 0), "contact_l": (-2.22, -1.25, 0), "contact_r": (2.22, -1.25, 0),
                 "light_head_l": (-0.42, 4.38, 0.70), "light_head_r": (0.42, 4.38, 0.70), "light_tail_l": (-0.05, -13.0, 3.80), "light_tail_r": (0.05, -13.0, 3.80)}.items(): mk(R, n, q)
    col(R, 1, csec(5.22, -0.45, 0.45, 1.05, 1.95, 0.1)+csec(4.35, -1.12, 1.12, 0.72, 2.70, 0.25)+csec(3.3, -1.26, 1.26, 0.62, 2.96, 0.3)); col(R, 2, csec(3.3, -1.26, 1.26, 0.62, 2.97, 0.3)+csec(-2.0, -1.26, 1.26, 0.62, 2.97, 0.3)); col(R, 3, csec(-2.0, -1.26, 1.26, 0.62, 2.97)+csec(-3.3, -1.12, 1.12, 1.0, 2.97)+csec(-5.4, -0.50, 0.50, 2.02, 2.93)); col(R, 4, csec(-5.4, -0.50, 0.50, 2.02, 2.92)+csec(-12.0, -0.28, 0.28, 2.30, 2.84))
    col(R, 5, csec(-11.2, -0.16, 0.16, 2.4, 2.9)+csec(-12.35, -0.16, 0.16, 2.6, 4.12)+csec(-12.98, -0.12, 0.12, 3.0, 4.12)); col(R, 6, csec(3.95, -0.86, 0.86, 2.85, 3.60)+csec(0.4, -0.88, 0.88, 2.85, 3.92)+csec(-3.4, -0.35, 0.35, 2.85, 3.2)); col(R, 7, csec(1.5, -1.90, 1.90, 0.72, 1.42)+csec(-0.95, -1.90, 1.90, 0.72, 1.42))
    finish("heli_transport_east", R, ["glass", "armament", "seat_pilot", "seat_copilot", "seat_gunner_l", "engine_1", "engine_2", "muzzle_l", "muzzle_pod_l", "muzzle_pod_r"]+[f"seat_cargo_{i}" for i in range(1, 13)], ["rotor_main", "rotor_tail", "turret_l", "gun_l"], 0.8, ("seat_pilot", "seat_copilot"))

# =============================================================== 4. western attack helicopter
def chaingun(L=1.45):
    """30 mm chain gun, barrel +Y, origin at the pitch trunnion."""
    o = [k.box("rec", (0.17, 0.62, 0.20), (0, -0.10, 0), "metal_dark", 0.02, 1), k.box("mot", (0.12, 0.30, 0.10), (0, -0.16, 0.13), "paint_dark", 0.02, 1), k.lathe("slv", [(0.05, 0.18), (0.055, 0.20), (0.055, 0.44), (0.042, 0.46), (0.042, 0.60), (0.028, 0.63), (0.026, L-0.14)], (0, 0, 0), 'y', "metal_dark", 12, close=False)]
    o += [k.lathe("mb", [(0.026, L-0.15), (0.040, L-0.14), (0.040, L-0.09), (0.030, L-0.08), (0.030, L-0.065), (0.042, L-0.06), (0.042, L-0.01), (0.034, L), (0.017, L), (0.017, L-0.10), (0, L-0.10)], (0, 0, 0), 'y', "metal_worn", 12, close=False), k.lathe("rib", [(0.04, 0.50), (0.05, 0.505), (0.05, 0.525), (0.04, 0.53)], (0, 0, 0), 'y', "metal_worn", 12, close=False)]
    for sx in (-1, 1): o += [k.box("cr", (0.02, 0.60, 0.05), (sx*0.105, 0.10, 0.02), "metal_worn", 0.006, 1), k.cyl("tr", 0.045, 0.05, (sx*0.12, 0, 0), 'x', "metal", seg=12)]
    return merge(o+[k.ribbon("ch", [(0.10, -0.12, 0.02), (0.19, -0.14, 0.05), (0.21, -0.14, 0.20), (0.12, -0.14, 0.32)], 0.12, 0.045, "metal_worn", normal=(1, 0, 0.3))], "cg")

@model
def heli_attack_west():
    k.reset(); R = k.empty("heli_attack_west")
    B = Body([(4.58, 0.27, 1.70, 1.06, 1.40, 3.5, 3.5), (4.50, 0.34, 1.78, 1.02, 1.40, 3.8, 3.8), (4.12, 0.47, 1.925, 0.98, 1.42, 5.5, 4.2), (3.62, 0.555, 1.985, 0.95, 1.45, 6, 4.5), (2.62, 0.605, 2.07, 0.94, 1.48, 6, 4.5), (2.20, 0.615, 2.19, 0.94, 1.50, 6, 4.5), (1.25, 0.63, 2.41, 0.94, 1.55, 6, 4.5), (0.80, 0.635, 2.46, 0.94, 1.55, 5.5, 4.5),
              (-1.20, 0.63, 2.48, 0.96, 1.55, 5, 4.5), (-2.20, 0.58, 2.42, 1.08, 1.62, 4, 4), (-3.30, 0.45, 2.27, 1.32, 1.76, 3.2, 3.2), (-5.00, 0.34, 2.15, 1.50, 1.82, 2.8, 2.8), (-8.40, 0.225, 2.08, 1.68, 1.88, 2.5, 2.5), (-9.20, 0.17, 2.02, 1.74, 1.88, 2.3, 2.3), (-9.34, 0.0, 1.88, 1.88, 1.88, 2, 2)])
    H = Hull(B, 30, seg=32, ys=(4.1, 2.6, 0.9))
    H.carve(slab("t1", [(-0.36, 4.03), (-0.43, 3.62), (-0.45, 2.66), (0.45, 2.66), (0.43, 3.62), (0.36, 4.03)], 1.03, 4, 'xy', GREY), slab("t2", [(-0.49, 2.58), (-0.50, 1.02), (0.50, 1.02), (0.49, 2.58)], 1.52, 4, 'xy', GREY)); H.build(); S = H.sk
    # ---- flat pane canopy: sill (b) and roof (t) points of the right hand side
    a0, b1, b2, b3, b4, b5 = (0.41, 4.13, 1.945), (0.515, 3.62, 2.005), (0.57, 2.62, 2.085), (0.58, 2.20, 2.205), (0.60, 1.25, 2.43), (0.60, 0.92, 2.475); t1, t2, t3, t4, t5 = (0.33, 3.60, 2.535), (0.36, 2.62, 2.548), (0.37, 2.18, 3.09), (0.37, 1.25, 3.14), (0.37, 0.92, 3.14)
    M = lambda q: (-q[0], q[1], q[2]); fr = []; up3 = (0, 0, 1)
    def pane(*q, both=True):
        H.panes.append(raw("pane", q, [tuple(range(len(q)))], "glass"))
        if both: H.panes.append(raw("pane", [M(p) for p in q], [tuple(range(len(q)))], "glass"))
    pane(a0, M(a0), M(t1), t1, both=False); pane(t1, M(t1), M(t2), t2, both=False); pane(t2, M(t2), M(t3), t3, both=False); pane(t3, M(t3), M(t4), t4, both=False); pane(a0, b1, t1); pane(b1, b2, t2, t1); pane(b2, b3, t3, t2); pane(b3, b4, t4, t3)
    for p, q, w in ((a0, t1, 0.05), (b1, t1, 0.05), (t1, t2, 0.055), (b2, t2, 0.06), (t2, t3, 0.055), (b3, t3, 0.05), (t3, t4, 0.055), (b4, t4, 0.06)): d = (V(q)-V(p)).normalized()*0.018; fr.append(beam(V(p)-d, V(q)+d, w, 0.05, "paint", (V(p)+V(q))/2-V((0, (p[1]+q[1])/2-0.05, 1.75)), 0.008))
    H.sym(fr); H.add(*[beam(M(q), q, w, 0.05, "paint", (0, 0.5, 1), 0.008) for q, w in ((a0, 0.05), (t1, 0.05), (t2, 0.06), (t3, 0.055), (t4, 0.06))])
    sills = [a0, b1, b2, b3, b4, b5]; H.sym([beam(p, q, 0.05, 0.05, "paint", (1, 0, 0.6), 0.008) for p, q in zip(sills, sills[1:])]+[plate([p, q, (q[0]+0.022, q[1], q[2]-0.24), (p[0]+0.022, p[1], p[2]-0.24)], 0.02) for p, q in zip(sills, sills[1:])]); H.add(plate([a0, M(a0), (-0.42, 4.20, 1.80), (0.42, 4.20, 1.80)], 0.02, toward=(0, 3, 1.5)))
    dk = [((x, y, S.top(x, y)[0].z+0.004), (q[0]-0.01, q[1], q[2]-0.02)) for x, y, q in ((0.35, 4.04, a0), (0.42, 3.62, b1), (0.44, 2.64, b2), (0.48, 2.20, b3), (0.49, 1.25, b4), (0.49, 1.02, b5))]
    H.sym([aim(raw("dk", [p[0], q[0], q[1], p[1]], [(0, 1, 2, 3)], GREY, False), (-0.3, 0, 1)) for p, q in zip(dk, dk[1:])]); H.add(aim(raw("dk", [dk[0][0], M(dk[0][0]), M(dk[0][1]), dk[0][1]], [(0, 1, 2, 3)], GREY, False), (0, -0.3, 1)))
    H.sym([plate([b4, b5, t5, t4], 0.02)]); H.add(plate([t4, M(t4), M(t5), t5], 0.02), k.box("bh", (0.98, 0.03, 0.72), (0, 0.99, 2.62), GREY, 0, 1))
    # ---- transmission fairing, mast, radar dome
    F = Body([(0.98, 0.36, 3.13, 2.35, 2.75, 6, 3), (0.90, 0.40, 3.17, 2.35, 2.75, 6, 3), (0.30, 0.45, 3.24, 2.35, 2.75, 5, 3), (-0.60, 0.45, 3.22, 2.35, 2.72, 4.5, 3), (-1.40, 0.42, 3.10, 2.30, 2.65, 4, 3), (-2.40, 0.34, 2.84, 2.2, 2.52, 3.2, 3), (-3.40, 0.22, 2.50, 2.1, 2.35, 2.6, 3), (-4.30, 0.10, 2.27, 2.1, 2.2, 2.2, 2), (-4.60, 0.0, 2.18, 2.1, 2.14, 2, 2)], 26)
    fo = saddle(F.solid(n=15, seg=24), B); FS = Surf(fo); H.add(fo, F.ring(0.40, 0.016, 5, 175), F.ring(-0.90, 0.016, 5, 175), F.ring(-2.10, 0.016, 5, 175), F.patch(-0.98, -2.02, 62, 118, 0.012, "paint_dark"), F.patch(0.30, -0.80, 8, 48, 0.012), F.patch(0.30, -0.80, 132, 172, 0.012))
    H.add(k.lathe("mast", [(0.40, 3.20), (0.36, 3.30), (0.19, 3.34), (0.15, 3.40), (0.14, 3.70)], (0, 0, 0), 'z', "metal_dark", 18), k.lathe("sw", [(0.18, 3.32), (0.36, 3.325), (0.37, 3.37), (0.18, 3.38)], (0, 0, 0), 'z', "metal_worn", 18), k.cyl("sp", 0.055, 0.62, (0, 0, 4.0), 'z', "metal_worn", seg=12))
    H.add(k.lathe("radome", [(0.10, 4.20), (0.16, 4.24), (0.40, 4.27), (0.50, 4.36), (0.53, 4.48), (0.50, 4.60), (0.38, 4.70), (0.18, 4.74), (0, 4.75)], (0, 0, 0), 'z', "paint_light", 24, close=False), k.lathe("rb", [(0.532, 4.455), (0.540, 4.46), (0.540, 4.50), (0.532, 4.505)], (0, 0, 0), 'z', "paint_dark", 24, close=False), k.box("rfi", (0.34, 0.22, 0.14), (0, 0.10, 4.14), "paint_dark", 0.03, 1))
    # ---- engines with three-slot exhaust suppressors
    N = Body([(0.34, 0.235, 2.70, 2.23, 2.465, 2.2, 2.2), (0.24, 0.29, 2.77, 2.16, 2.465, 2.5, 2.5), (-0.20, 0.335, 2.81, 2.10, 2.46, 3.2, 3.2), (-1.55, 0.335, 2.80, 2.10, 2.46, 3.4, 3.4), (-2.05, 0.28, 2.72, 2.16, 2.45, 3, 3), (-2.30, 0.18, 2.62, 2.26, 2.44, 2.6, 2.6)], 26)
    for sx in (-1, 1):
        nx = sx*0.94; H.add(nacelle(N, nx, 0.185, 0.34, 0.30, cuts=[place(k.box("ct", (0.15, 0.62, 0.48), (0, 0.18, 0), "black", 0, 1), (sx*(0.345-0.115*i), -1.98-0.33*i, 2.455), (0, 0, sx*38)) for i in range(2)]))
        H.add(place(N.ring(0.06, 0.03, h=0.006, flat=False), (nx, 0, 0)), place(N.ring(-1.02, 0.016), (nx, 0, 0))); A = (-22, 58) if sx > 0 else (122, 202)
        H.add(place(N.patch(-0.08, -0.96, *A, 0.012), (nx, 0, 0)), solid([(-1.5, 2.2), (0.0, 2.2), (0.0, 2.62), (-1.5, 2.62)], 0.34, sx*0.62, 'yz', "paint", 0.03, 1))
        for i in range(3): H.add(duct(0.165, 0.50, 0.55, (nx+sx*(0.345-0.115*i), -1.98-0.33*i, 2.455), (0, 0, sx*38), taper=0.9))
        p, n = FS.side(-1.70, 2.75, sx); H.add(grille(p, n, 0.20, 0.36, (0, 1, 0), 5))
    # ---- cheek fairings, nose sensors
    ef = lambda sx: k.loft("efab", [rsec(y, sx*0.42, sx*x, z0, z1, q) for y, x, z0, z1, q in ((3.98, 0.56, 1.14, 1.46, 0.04), (3.86, 0.70, 1.03, 1.60, 0.07), (3.50, 0.86, 0.97, 1.70, 0.09), (2.90, 0.94, 0.95, 1.75, 0.10), (1.20, 0.96, 0.95, 1.77, 0.10), (0.30, 0.95, 0.97, 1.75, 0.10), (-0.10, 0.84, 1.02, 1.69, 0.09), (-0.30, 0.66, 1.10, 1.60, 0.05))], "paint")
    for sx in (-1, 1):
        e = ef(sx); eS = Surf(e); H.add(e); [H.add(eS.outline(rnd(rect(y0, y1, 1.10, 1.62), 0.05), 'side', sx=sx)) for y0, y1 in ((0.35, 1.15), (1.30, 2.10), (2.25, 3.05))]
        p, n = eS.side(3.30, 1.36, sx); H.add(grille(p, n, 0.26, 0.24, (0, 0, 1), 4)); p, n = S.side(-2.55, 1.75, sx); H.add(cap(p, n, 0.08)); H.add(handle(S.side(0.85, 1.92, sx)[0], S.side(0.85, 2.12, sx)[0], (sx, 0, 0), 0.05), k.box("stp", (0.10, 0.20, 0.025), (sx*0.99, 2.62, 1.10), "metal_dark", 0.006, 1))
        H.add(S.outline(rnd(rect(-2.10, -1.25, 1.20, 1.95), 0.06), 'side', sx=sx), S.outline(rnd(rect(-3.30, -2.75, 1.52, 1.98), 0.05), 'side', sx=sx)); q = B.pt(-5.4, 10 if sx > 0 else 170); H.add(flares(S.side(-5.6, 1.86, sx)[0], (sx, 0, 0), (0, 1, 0), 3, 5)) if sx < 0 else None
    H.add(k.cyl("tb", 0.17, 0.44, (0, 4.74, 1.36), 'z', "metal_dark", seg=16), k.box("tbk", (0.30, 0.20, 0.34), (0, 4.62, 1.36), "paint_dark", 0.03, 1))
    H.add(k.loft("tv", [rsec(4.56, -0.42, -0.13, 1.18, 1.54, 0.08), rsec(4.64, -0.46, -0.12, 1.12, 1.60, 0.09), rsec(4.96, -0.46, -0.12, 1.12, 1.60, 0.09), rsec(5.02, -0.44, -0.14, 1.14, 1.58, 0.08)], "paint"), k.loft("ir", [rsec(4.56, 0.13, 0.42, 1.18, 1.54, 0.12), rsec(4.64, 0.12, 0.47, 1.11, 1.61, 0.15), rsec(4.98, 0.12, 0.47, 1.11, 1.61, 0.15), rsec(5.04, 0.15, 0.44, 1.14, 1.58, 0.12)], "paint"))
    H.add(solid(rnd(rect(-0.41, -0.17, 1.20, 1.52), 0.05), 0.02, 5.02, 'xz', "lens", 0.004), solid(rnd(rect(-0.39, -0.19, 1.145, 1.185), 0.01), 0.02, 5.02, 'xz', "black", 0.004), k.lathe("ln", [(0.175, 5.03), (0.17, 5.06), (0.15, 5.06), (0.145, 5.045)], (0.295, 0, 1.36), 'y', "metal_dark", 18, close=False), k.lathe("ln", [(0.146, 5.045), (0, 5.05)], (0.295, 0, 1.36), 'y', "lens", 18, close=False))
    H.add(k.lathe("pn", [(0.15, 1.60), (0.15, 1.72), (0.125, 1.82), (0.07, 1.87), (0, 1.88)], (0.10, 4.66, 0), 'z', "paint", 16, close=False), k.cyl("pl", 0.075, 0.06, (0.10, 4.79, 1.735), 'y', "metal_dark", seg=14), k.cyl("pl", 0.058, 0.066, (0.10, 4.79, 1.735), 'y', "lens", seg=14))
    # ---- stub wings
    W = Wing([(0.50, -0.05, 1.20, 1.93, 0.17), (2.46, -0.24, 0.90, 1.93, 0.15), (2.56, -0.30, 0.78, 1.93, 0.10), (2.60, -0.38, 0.60, 1.93, 0.04)], camber=0.02); wg = [W.piece(0.50, 2.60), W.seam((0.7, 0.70), (2.45, 0.70)), W.seam((1.3, 0.05), (1.3, 0.95)), lamp((2.60, -0.55, 1.95), (1, 0, 0), "light_white", 0.03)]
    for x in (1.46, 2.16): wg += [k.loft("pyl", [[(x+u, y, z) for u, y in rnd([(-0.05, -0.90), (0.05, -0.90), (0.07, -0.55), (0.05, 0.02), (0, 0.10), (-0.05, 0.02), (-0.07, -0.55)], 0.03, 1)] for z in (1.93, 1.66)], "paint_dark")]
    H.sym(wg); H.add(lamp((2.60, -0.40, 1.97), (1, 0.3, 0.3), "green", 0.028), lamp((-2.60, -0.40, 1.97), (-1, 0.3, 0.3), "light_red", 0.028))
    # ---- landing gear
    H.sym([fair((0.60, 1.92, 1.06), (0.86, 1.22, 0.40), 0.12, 0.22, "paint", 0.10, 0.15, 12, (0, 0, 1)), oleo((0.72, 1.12, 1.62), (0.86, 1.18, 0.46), 0.065, 0.55), rod((0.80, 1.18, 0.35), (1.06, 1.18, 0.335), 0.045, "metal_dark", 10), wheel(0.335, 0.25, (1.02, 1.18, 0.335), side=1, seg=18), k.box("lug", (0.14, 0.26, 0.16), (0.62, 1.95, 1.06), "paint_dark", 0.03, 1)])
    H.add(k.box("tm", (0.24, 0.40, 0.20), (0, -8.95, 1.70), "paint_dark", 0.05, 1), fair((0, -8.86, 1.66), (0, -9.26, 0.44), 0.18, 0.11, "paint_light", 0.13, 0.09), oleo((0, -9.20, 1.70), (0, -9.29, 0.50), 0.04), *[beam((sx*0.12, -9.27, 0.46), (sx*0.12, -9.36, 0.20), 0.03, 0.10, "paint_light", (0, 1, 0)) for sx in (-1, 1)], k.box("fk", (0.28, 0.13, 0.06), (0, -9.27, 0.47), "paint_light", 0.012, 1), wheel(0.20, 0.15, (0, -9.36, 0.20), seg=14))
    H.add(digits(S, "53", -7.5, 1.87, 0.21, "paint_light", lift=0.008, step=0.05))
    # ---- tail
    fin = Wing([(1.62, -8.18, 1.30, 0, 0.19), (2.20, -8.46, 1.20, 0, 0.18), (3.30, -9.02, 0.92, 0, 0.16), (3.42, -9.12, 0.76, 0, 0.12), (3.47, -9.22, 0.58, 0, 0.05)], vertical=True, camber=0, n=8)
    H.add(fin.piece(1.62, 3.47), fin.seam((2.24, 0.02), (2.24, 0.97)), fin.seam((2.24, 0.02), (2.24, 0.97), False), fin.seam((2.24, 0.68), (3.26, 0.66)), fin.seam((2.24, 0.68), (3.26, 0.66), False), k.ellipsoid("gb", (0.16, 0.38, 0.19), (0, -9.32, 3.02), "paint", 12, 8), k.lathe("gbx", [(0.09, -0.30), (0.15, -0.26), (0.18, -0.08), (0.17, 0.05)], (0, -9.36, 3.02), 'x', "paint_dark", 14), lamp((0, -9.82, 3.36), (0, -1, 0), "light_white", 0.028), lamp((0, -9.40, 3.465), (0, 0, 1), "light_red", 0.04))
    H.add(k.box("stm", (0.26, 0.80, 0.14), (0, -9.42, 1.72), "paint_dark", 0.04, 1), B.ring(-3.42, 0.045, h=0.007, flat=False), B.ring(-5.0, 0.016), B.ring(-6.8, 0.016), B.ring(-8.2, 0.04, h=0.007, flat=False), cutter((0, 0.84, 3.17), 0.40, 0.24), cutter((0, 3.62, 0.955), 0.38, 0.16, -1), antenna(B.pt(-4.9, 90), (0, 0, 1), 0.22, 0.20), antenna(S.bot(0, -0.6)[0], (0, 0, -1), 0.18, 0.18), antenna(S.bot(0, -3.4)[0], (0, 0, -1), 0.18, 0.18), whip(B.pt(-7.4, 270), (0, -0.7, -1), 0.7), lamp(S.bot(0, 0.2)[0], (0, 0, -1), "light_red", 0.04), lamp(S.bot(0, 3.95)[0], (0, 0.75, -0.65), "light_white", 0.075))
    H.add(k.pipe("ds", [B.pt(-3.2, 90)+V((0, 0, -0.02)), (0, -5.5, 2.17), (0, -8.3, 2.11)], 0.075, "paint", 10))
    # ---- cockpits
    H.add(grid("fl", -0.40, 0.40, 2.68, 4.00, 1.034, "metal_dark"), grid("fl", -0.48, 0.48, 1.04, 2.56, 1.524, "metal_dark"))
    H.add(k.prism("pf", [(-0.42, 1.42), (0.42, 1.42), (0.42, 1.90), (0.36, 2.02), (-0.36, 2.02), (-0.42, 1.90)], 0.13, (0, 3.80, 0), 'xz', "polymer_black", 0.015, 1), k.box("cw", (0.80, 0.24, 0.025), (0, 3.76, 2.035), "gear_dark", 0.008, 1), k.box("td", (0.25, 0.20, 0.27), (0, 3.68, 1.84), "metal_dark", 0.02, 1))
    H.add(panel([('m', 0, 0, 0.21, 0.21)], (0, 3.578, 1.84), 0), panel([('m', -0.275, 0.02, 0.205, 0.205), ('m', 0.275, 0.02, 0.205, 0.205), ('s', -0.36, -0.14, 6), ('s', 0.20, -0.14, 6), ('l', -0.32, 0.155, "light_red"), ('l', -0.28, 0.155, "light_amber"), ('l', 0.28, 0.155, "green"), ('l', 0.32, 0.155, "light_amber")], (0, 3.733, 1.80), 0))
    for sx in (-1, 1): H.add(rod((sx*0.11, 3.66, 1.82), (sx*0.15, 3.49, 1.84), 0.012, "metal_dark", 8), rod((sx*0.15, 3.475, 1.77), (sx*0.15, 3.485, 1.92), 0.020, "polymer_black", 10), k.box("cons", (0.12, 0.70, 0.30), (sx*0.375, 3.12, 1.34), "polymer_black", 0.015, 1), panel([('s', -0.03, 0.20, 3), ('s', -0.03, 0.10, 3), ('g', 0, -0.02, 0.03), ('s', -0.03, -0.14, 3)], (sx*0.375, 3.12, 1.492), -90))
    H.add(seat((0, 3.05, 1.42), 0, 0.50, 1.034), pedals(0, 3.86, 1.034), stick((0.30, 3.44, 1.034), (0.27, 3.42, 1.60)), lever((-0.29, 2.96, 1.20), (-0.29, 3.34, 1.50)))
    H.add(k.prism("pp", [(-0.47, 1.90), (0.47, 1.90), (0.47, 2.20), (0.36, 2.545), (-0.36, 2.545), (-0.47, 2.20)], 0.13, (0, 2.50, 0), 'xz', "polymer_black", 0.015, 1), k.box("cw", (0.70, 0.22, 0.022), (0, 2.47, 2.555), "gear_dark", 0.008, 1), panel([('m', -0.21, 0.03, 0.235, 0.235), ('m', 0.21, 0.03, 0.235, 0.235), ('m', 0, 0.09, 0.13, 0.10), ('g', 0, -0.04, 0.042), ('g', -0.34, -0.10, 0.034), ('g', 0.34, -0.10, 0.034), ('s', -0.28, -0.14, 5), ('s', 0.16, -0.14, 5), ('l', -0.05, 0.165, "light_red"), ('l', 0, 0.165, "light_amber"), ('l', 0.05, 0.165, "green")], (0, 2.433, 2.33), 0))
    for sx in (-1, 1): H.add(k.box("cons", (0.15, 1.05, 0.34), (sx*0.415, 1.80, 1.80), "polymer_black", 0.015, 1), panel([('s', -0.04, 0.34, 4), ('s', -0.04, 0.26, 4), ('m', 0, 0.12, 0.11, 0.09), ('s', -0.04, 0.0, 4), ('g', 0, -0.10, 0.032), ('s', -0.04, -0.22, 4)], (sx*0.415, 1.90, 1.972), -90))
    H.add(seat((0, 1.75, 1.95), 0, 0.50, 1.524), pedals(0, 2.40, 1.524), stick((0.02, 2.30, 1.524), (0.02, 2.19, 2.29)), lever((-0.30, 1.58, 1.74), (-0.30, 1.96, 2.19)))
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    # ---- chin gun
    T = node([k.lathe("ring", [(0.30, 0.99), (0.30, 0.93), (0.26, 0.90), (0, 0.90)], (0, 2.62, 0), 'z', "metal_dark", 18, close=False), k.box("yk", (0.36, 0.26, 0.06), (0, 2.62, 0.885), "paint_dark", 0.015, 1), *[solid([(2.50, 0.88), (2.76, 0.88), (2.70, 0.56), (2.56, 0.56)], 0.035, sx*0.165, 'yz', "paint_dark", 0.008) for sx in (-1, 1)]], "turret", R, (0, 2.62, 0.95)); g = chaingun(1.52); g.location = V((0, 2.62, 0.62)); G = k.join([g], "gun", (0, 2.62, 0.62), T); mk(R, "muzzle", (0, 4.15, 0.62), parent=G)
    # ---- weapons
    ar = [k.box("rk", (0.08, 0.90, 0.10), (1.46, -0.42, 1.62), "metal_dark", 0.015, 1), k.box("rk", (0.10, 1.00, 0.09), (2.16, -0.42, 1.63), "metal_dark", 0.015, 1), k.box("rk", (0.44, 0.20, 0.05), (2.16, -0.20, 1.30), "metal_dark", 0.01, 1), k.box("rk", (0.44, 0.20, 0.05), (2.16, -0.72, 1.30), "metal_dark", 0.01, 1), k.box("rk", (0.06, 0.80, 0.34), (2.16, -0.44, 1.42), "metal_dark", 0.01, 1)]; q = pod(19, 0.205, 1.66); q.location = V((1.46, -0.36, 1.36)); ar.append(q)
    for dx in (-0.175, 0.175): ar += [k.box("rl", (0.045, 1.45, 0.05), (2.16+dx, -0.42, 1.565), "metal_worn", 0.008, 1), k.box("rl", (0.045, 1.45, 0.05), (2.16+dx, -0.42, 1.285), "metal_worn", 0.008, 1), k.box("rv", (0.03, 0.16, 0.26), (2.16+dx, -0.42, 1.42), "metal_dark", 0, 1)]
    A = node(mirrored(ar), "armament", R); i = 1
    for sx in (-1, 1):
        for dz in (1.445, 1.165):
            for dx in (-0.175, 0.175): m = missile("agm"); m.location = V((sx*2.16+dx, -0.32, dz)); k.join([m], f"missile_{i}", (sx*2.16+dx, -0.32, dz), R); i += 1
    for sx, s in ((-1, "l"), (1, "r")): mk(R, f"muzzle_pod_{s}", (sx*1.46, 0.49, 1.36), parent=A)
    for i, x in enumerate((-2.16, -1.46, 1.46, 2.16)): mk(R, f"pylon_{i+1}", (x, -0.42, 1.66))
    st = Wing([(0.10, -9.02, 0.98, 1.72, 0.12), (1.58, -9.16, 0.78, 1.72, 0.11), (1.66, -9.22, 0.62, 1.72, 0.05)], camber=0); sr = [st.piece(0.10, 1.66), st.seam((0.2, 0.72), (1.56, 0.72)), st.seam((0.85, 0.04), (0.85, 0.96))]; sl = [k.mirror(o) for o in sr]; node(sr, "elevator_r", R, (0.8, -9.34, 1.72)); node(sl, "elevator_l", R, (-0.8, -9.34, 1.72))
    main_rotor((0, 0, 3.78), 7.30, 4, 0.53, 0.18, 1.25, "west", (9, -2), 0.24, R, 1.05, 45, zplate=-0.40); tail_rotor((-0.40, -9.36, 3.02), 1.40, 4, 0.25, -1, parent=R, scale=1.35, phases=(0, 180, 55, 235))
    # ---- markers
    mk(R, "seat_gunner", (0, 3.05, 1.42)); mk(R, "seat_pilot", (0, 1.75, 1.95))
    for n, q in {"exit_l": (-2.1, 2.9, 0), "exit_r": (2.1, 2.9, 0), "engine_1": (-1.22, -2.35, 2.455), "engine_2": (1.22, -2.35, 2.455), "exhaust_1": (-1.22, -2.35, 2.455), "exhaust_2": (1.22, -2.35, 2.455), "engine": (0, -1.0, 2.5), "fuel": (0, -1.6, 1.4), "ammo": (0, 1.6, 1.2), "contact_f": (0, -9.36, 0), "contact_l": (-1.02, 1.18, 0), "contact_r": (1.02, 1.18, 0),
                 "light_head_l": (-0.05, 4.02, 0.94), "light_head_r": (0.05, 4.02, 0.94), "light_tail_l": (-0.05, -9.85, 3.36), "light_tail_r": (0.05, -9.85, 3.36)}.items(): mk(R, n, q)
    mk(R, "optic_gunner", (0.24, 4.24, 0.64), parent=T) # beside the muzzle: swings with the turret, sees neither barrel nor hull
    col(R, 1, csec(5.0, -0.42, 0.42, 1.12, 1.60)+csec(3.6, -0.62, 0.62, 0.94, 2.55)+csec(2.55, -0.62, 0.62, 0.94, 2.60)); col(R, 2, csec(2.62, -0.62, 0.62, 0.94, 2.60)+csec(2.18, -0.50, 0.50, 0.94, 3.12)+csec(-1.4, -0.50, 0.50, 0.96, 3.22)+csec(-2.2, -0.58, 0.58, 1.08, 2.5)); col(R, 3, csec(-2.0, -0.58, 0.58, 1.06, 2.80)+csec(-5.0, -0.34, 0.34, 1.50, 2.16)+csec(-9.3, -0.18, 0.18, 1.70, 2.08))
    col(R, 4, csec(-8.3, -0.12, 0.12, 1.65, 2.1)+csec(-9.2, -0.12, 0.12, 1.62, 3.45)+csec(-9.88, -0.10, 0.10, 1.62, 3.45)); col(R, 5, csec(3.6, -0.94, 0.94, 0.96, 1.74)+csec(-0.2, -0.94, 0.94, 0.96, 1.74)); col(R, 6, csec(0.30, -1.28, 1.28, 2.10, 2.80)+csec(-2.1, -1.28, 1.28, 2.10, 2.80)); col(R, 7, csec(0.0, -2.60, 2.60, 1.85, 2.02)+csec(-1.12, -2.60, 2.60, 1.85, 2.02))
    finish("heli_attack_west", R, ["glass", "armament", "seat_pilot", "seat_gunner", "engine_1", "engine_2", "muzzle", "muzzle_pod_l", "muzzle_pod_r", "elevator_l", "elevator_r"]+[f"missile_{i}" for i in range(1, 9)], ["rotor_main", "rotor_tail", "turret", "gun"], 0.7, ("seat_pilot", "seat_gunner"))

# =============================================================== 5. eastern attack helicopter
@model
def heli_attack_east():
    k.reset(); R = k.empty("heli_attack_east")
    B = Body([(6.08, 0.0, 1.25, 1.25, 1.25, 2.2, 2.2), (6.05, 0.18, 1.42, 1.08, 1.25, 2.2, 2.2), (5.92, 0.33, 1.56, 0.98, 1.26, 2.3, 2.4), (5.60, 0.47, 1.68, 0.90, 1.28, 2.6, 2.7), (5.10, 0.57, 1.76, 0.82, 1.32, 3, 3.2), (4.40, 0.65, 1.83, 0.77, 1.36, 3.4, 3.6), (3.70, 0.72, 2.02, 0.75, 1.40, 3.4, 3.8), (3.10, 0.79, 2.13, 0.74, 1.43, 3.4, 4.0), (2.40, 0.90, 2.27, 0.74, 1.46, 3.4, 4.0), (1.80, 1.00, 2.37, 0.74, 1.50, 3.6, 4.2),
              (-1.20, 1.00, 2.39, 0.74, 1.52, 3.6, 4.2), (-2.20, 0.95, 2.37, 0.82, 1.58, 3.4, 3.8), (-3.20, 0.79, 2.33, 1.05, 1.68, 3.0, 3.0), (-4.40, 0.56, 2.29, 1.38, 1.85, 2.6, 2.6), (-6.00, 0.43, 2.27, 1.57, 1.94, 2.3, 2.3), (-9.20, 0.29, 2.30, 1.80, 2.06, 2.1, 2.1), (-9.80, 0.18, 2.26, 1.92, 2.08, 2, 2), (-9.95, 0.0, 2.08, 2.08, 2.08, 2, 2)])
    H = Hull(B, 30, seg=32, ys=(5.2, 3.7, 2.3, 1.75, -1.3)); U = B.solid(0, n=30, seg=32, ys=(5.2, 3.7, 2.3, 1.75, -1.3)); US = Surf(U)
    G = Body([(5.48, 0.0, 1.70, 1.60, 1.66, 2, 2), (5.44, 0.17, 1.86, 1.40, 1.62, 2.1, 2), (5.24, 0.37, 2.07, 1.30, 1.60, 2.2, 2), (4.92, 0.49, 2.23, 1.30, 1.60, 2.3, 2), (4.50, 0.545, 2.31, 1.30, 1.62, 2.4, 2), (4.10, 0.55, 2.31, 1.40, 1.70, 2.4, 2), (3.74, 0.51, 2.27, 1.50, 1.76, 2.4, 2), (3.60, 0.47, 2.22, 1.60, 1.80, 2.3, 2)], 30)
    P = Body([(4.04, 0.0, 2.04, 1.98, 2.00, 2, 2), (4.00, 0.20, 2.23, 1.80, 1.98, 2.1, 2), (3.80, 0.41, 2.50, 1.75, 1.98, 2.2, 2), (3.48, 0.535, 2.71, 1.75, 1.98, 2.3, 2), (3.06, 0.58, 2.80, 1.75, 2.00, 2.4, 2), (2.70, 0.58, 2.80, 1.80, 2.04, 2.4, 2), (2.36, 0.55, 2.77, 1.90, 2.10, 2.4, 2), (2.26, 0.53, 2.75, 1.95, 2.10, 2.4, 2)], 30)
    H.carve(slab("t1", rnd([(-0.30, 5.24), (-0.42, 4.95), (-0.45, 4.50), (-0.45, 3.80), (0.45, 3.80), (0.45, 4.50), (0.42, 4.95), (0.30, 5.24)], 0.05), 0.86, 4, 'xy', "plaster_c"), slab("t2", rnd([(-0.36, 3.72), (-0.47, 3.40), (-0.49, 2.42), (0.49, 2.42), (0.47, 3.40), (0.36, 3.72)], 0.05), 1.30, 4, 'xy', "plaster_c"))
    H.hollow(0.05, 1.78, -1.32, 0.86, "plaster_c", "metal_dark", n=6, ztop=2.31, seg=24)
    for y in (1.22, 0.52, -0.18, -0.88): H.window(slab("w", rnd(rect(y-0.21, y+0.21, 1.56, 1.98), 0.07, 2), -2, 2), trim=0.045, th=0.010)
    H.build(); S = H.sk
    # ---- double bubble canopies
    gs = G.solid(0, n=20, seg=30); ps = P.solid(0, n=20, seg=30); g = bubble(G, [U, ps], 18, 30); p = bubble(P, [U], 18, 30); H.panes += [g, p]; both = Surf(U, ps)
    for b, body, lim in ((g, G, both), (p, P, US)):
        for L, N in loops(b, 0.004, 0.02): H.add(band(L, N, 0.055, 0.014, "paint", True, sink=0.02, shift=-0.012))
    bow = lambda b, y, w, lim, dy=0.0, a0=-20, a1=200: hoop(b, y, w, 0.014, lim, "paint", dy, a0, a1, 24, 0.016)
    H.add(bow(G, 4.86, 0.055, both, 0.10), bow(G, 3.98, 0.05, both, 0.0), bow(P, 3.42, 0.055, US, 0.10), bow(P, 2.62, 0.05, US)); drop(gs, ps, U)
    # ---- engine deck: two long intake tunnels, gearbox hump
    F = Body([(2.42, 0.50, 2.74, 2.0, 2.50, 3.2, 3), (2.36, 0.56, 2.78, 2.0, 2.50, 3.2, 3), (1.60, 0.76, 2.95, 2.0, 2.55, 3.4, 3), (0.80, 0.80, 3.12, 2.0, 2.55, 3.2, 3), (0.20, 0.72, 3.38, 2.0, 2.55, 2.7, 3), (-0.50, 0.66, 3.42, 2.0, 2.52, 2.6, 3), (-1.40, 0.56, 3.22, 2.0, 2.50, 2.6, 3), (-2.40, 0.42, 2.90, 2.0, 2.45, 2.5, 3), (-3.60, 0.24, 2.60, 2.0, 2.35, 2.3, 3), (-4.60, 0.0, 2.33, 2.2, 2.28, 2, 2)], 28)
    fo = saddle(F.solid(n=18, seg=26), B); FS = Surf(fo); H.add(fo, F.ring(1.40, 0.016, 5, 175), F.ring(-0.95, 0.016, 5, 175), F.patch(-1.05, -1.90, 62, 118, 0.012), F.patch(0.55, -0.40, 14, 54, 0.012), F.patch(0.55, -0.40, 126, 166, 0.012))
    E = Body([(2.10, 0.255, 3.17, 2.66, 2.915, 2.2, 2.2), (2.00, 0.285, 3.21, 2.62, 2.915, 2.3, 2.3), (1.40, 0.30, 3.24, 2.55, 2.91, 2.5, 2.5), (0.40, 0.31, 3.27, 2.50, 2.90, 2.6, 2.6), (-0.40, 0.29, 3.22, 2.50, 2.88, 2.6, 2.6), (-0.95, 0.20, 3.08, 2.60, 2.84, 2.4, 2.4), (-1.25, 0.0, 2.86, 2.80, 2.83, 2, 2)], 24)
    for sx in (-1, 1):
        x = sx*0.44; H.add(nacelle(E, x, 0.21, 2.10, 0.26, blades=14)); H.add(place(E.ring(0.98, 0.016), (x, 0, 0)), place(E.ring(1.92, 0.03, h=0.006, flat=False), (x, 0, 0)))
        H.add(k.lathe("dome", [(0, 2.06), (0.17, 2.06), (0.225, 2.10), (0.225, 2.16), (0.19, 2.27), (0.11, 2.35), (0, 2.38)], (x, 0, 2.915), 'y', "metal_worn", 18, close=False))
        e = V((sx*1.08, -0.30, 2.86)); n = nozzle(0.20, 0.225, 0.44, (0, 0, 0), depth=0.72); n.matrix_world = Matrix.Rotation(rad(66*sx), 4, 'Z'); n.location = e; q = k.lathe("cl", [(0.22, -0.03), (0.29, -0.02), (0.29, 0.02), (0.22, 0.04)], (0, 0, 0), 'y', "paint_dark", 18, close=False); q.matrix_world = Matrix.Rotation(rad(66*sx), 4, 'Z'); q.location = e+V((-sx*0.27, 0.12, 0)); H.add(n, q)
        p_, n_ = FS.side(-1.55, 2.75, sx); H.add(grille(p_, n_, 0.22, 0.42, (0, 1, 0), 6))
    H.add(k.lathe("mast", [(0.38, 3.30), (0.34, 3.44), (0.17, 3.49), (0.14, 3.55), (0.13, 3.92)], (0, 0, 0), 'z', "metal_dark", 18), k.lathe("sw", [(0.17, 3.46), (0.36, 3.465), (0.37, 3.51), (0.17, 3.52)], (0, 0, 0), 'z', "metal_worn", 18), lantern((0, -2.15, 2.96), 0.125, 0.26))
    # ---- skin details
    H.add(B.ring(-3.05, 0.045, h=0.007, flat=False), B.ring(-5.2, 0.016), B.ring(-7.2, 0.016), B.ring(-9.0, 0.04, h=0.007, flat=False), B.ring(2.05, 0.016, -60, 240))
    for sx in (-1, 1):
        d = rnd([(1.56, 0.80), (-1.20, 0.80), (-1.20, 2.16), (1.56, 2.16)], 0.10); H.add(S.outline(d, 'side', sx=sx, w=0.020), S.outline([(1.56, 1.42), (-1.20, 1.42)], 'side', False, sx=sx, w=0.018)); q, n = S.side(0.17, 1.33, sx); H.add(handle(q+V((0, -0.09, 0)), q+V((0, 0.09, 0)), n, 0.045), k.box("stp", (0.10, 0.50, 0.03), (sx*0.93, 0.17, 0.80), "metal_dark", 0.008, 1))
        H.add(S.outline(rnd([(4.72, 1.02), (3.98, 1.02), (3.98, 1.60), (4.72, 1.60)], 0.08), 'side', sx=sx))
        for y, z in ((3.45, 1.08), (3.15, 1.55)): q, n = S.side(y, z, sx); H.add(on(k.box("st", (0.12, 0.20, 0.02), (0, 0, 0.004), "black", 0, 1), q, n))
        q, n = S.side(-1.75, 1.30, sx); H.add(cap(q, n, 0.08)); H.add(flares(S.side(-5.9, 1.95, sx)[0], (sx, 0, 0.1), (0, 1, 0), 3, 5), S.outline(circle(-2.6, 1.70, 0.24, 12), 'side', sx=sx, w=0.03, h=0.010, flat=False))
        H.add(lamp(S.side(-7.9, 2.10, sx)[0], (sx, 0, 0), "green" if sx > 0 else "light_red", 0.028), antenna(B.pt(-8.0, 270+sx*42), B.nrm(-8.0, 270+sx*42), 0.18, 0.16))
    H.add(k.pipe("pitot", [(0.42, 5.42, 1.62), (0.52, 5.62, 1.70), (0.52, 6.62, 1.70)], [0.022, 0.022, 0.012], "metal_worn", 8), beam((0.52, 6.20, 1.70), (0.52, 6.30, 1.82), 0.010, 0.05, "metal_dark", (0, 1, 0)), antenna(B.pt(-3.9, 90), (0, 0, 1), 0.22, 0.20), antenna(S.bot(0, -2.6)[0], (0, 0, -1), 0.20, 0.2), lamp(S.bot(0, 1.4)[0], (0, 0, -1), "light_red", 0.045), lamp(S.bot(0.0, 3.35)[0], (0, 0.75, -0.65), "light_white", 0.085))
    H.add(solid([(4.88, 0.86), (4.05, 0.80), (4.05, 0.58), (4.30, 0.50), (4.80, 0.56)], 0.26, -0.44, 'yz', "paint_dark", 0.03, 1), solid(rnd(rect(-0.53, -0.35, 0.57, 0.73), 0.03), 0.02, 4.865, 'xz', "lens", 0.0), solid([(5.10, 0.86), (4.40, 0.80), (4.40, 0.60), (5.02, 0.64)], 0.20, 0.40, 'yz', "paint_dark", 0.03, 1), k.cyl("ln", 0.065, 0.03, (0.40, 5.07, 0.74), 'y', "lens", seg=14))
    # ---- wings
    an = math.tan(rad(15)); Z = lambda u: 1.98-an*(u-0.9); W = Wing([(0.86, 0.38, 1.62, Z(0.86), 0.13), (3.12, -0.06, 1.05, Z(3.12), 0.12), (3.24, -0.12, 0.92, Z(3.24), 0.08)], camber=0.015); wg = [W.piece(0.86, 3.24), W.seam((1.05, 0.72), (3.05, 0.72)), W.seam((2.1, 0.04), (2.1, 0.96)), beam((3.24, 0.12, Z(3.24)-0.02), (3.24, -1.20, Z(3.24)-0.02), 0.07, 0.30, "paint_dark", bevel=0.015)]
    for x in (1.72, 2.52): wg.append(k.loft("pyl", [[(x+u, y, z) for u, y in rnd([(-0.05, -1.00), (0.05, -1.00), (0.07, -0.60), (0.05, 0.10), (0, 0.18), (-0.05, 0.10), (-0.07, -0.60)], 0.03, 1)] for z in (Z(x)+0.02, Z(x)-0.26)], "paint_dark"))
    H.sym(wg); H.add(lamp((3.285, -0.10, Z(3.24)+0.12), (1, 0, 0.3), "green", 0.03), lamp((-3.285, -0.10, Z(3.24)+0.12), (-1, 0, 0.3), "light_red", 0.03))
    # ---- tail
    fin = Wing([(1.86, -8.55, 1.55, 0, 0.19), (2.40, -8.95, 1.42, 0, 0.18), (3.70, -10.10, 0.98, 0, 0.17), (3.86, -10.26, 0.80, 0, 0.12), (3.92, -10.38, 0.60, 0, 0.05)], vertical=True, camber=0, n=8)
    H.add(fin.piece(1.86, 3.92), fin.seam((2.44, 0.02), (2.44, 0.97)), fin.seam((2.44, 0.02), (2.44, 0.97), False), fin.seam((2.44, 0.66), (3.6, 0.62)), fin.seam((2.44, 0.66), (3.6, 0.62), False), k.ellipsoid("gb", (0.18, 0.40, 0.21), (0, -10.46, 3.46), "paint", 14, 8), k.lathe("gbx", [(0.10, -0.32), (0.16, -0.28), (0.20, -0.10), (0.19, 0.05)], (0, -10.50, 3.46), 'x', "paint_dark", 16), lamp((0, -11.02, 3.70), (0, -1, 0), "light_white", 0.03), lamp((0, -10.60, 3.915), (0, 0, 1), "light_red", 0.045))
    H.add(k.pipe("skid", [(0, -8.7, 1.85), (0, -9.35, 1.42), (0, -9.72, 1.36)], 0.030, "metal_dark", 8), rod((0, -9.35, 1.42), (0, -9.45, 1.95), 0.024, "metal_dark", 8), k.box("shoe", (0.10, 0.26, 0.04), (0, -9.72, 1.34), "metal_worn", 0.012, 1))
    # ---- wheel wells
    H.add(S.outline(rnd(rect(-0.26, 0.26, 2.62, 3.72), 0.06), 'bot', w=0.018))
    # ---- cockpits
    H.add(grid("fl", -0.42, 0.42, 3.82, 5.10, 0.864, "metal_dark"), grid("fl", -0.46, 0.46, 2.44, 3.66, 1.304, "metal_dark"))
    H.add(k.prism("pf", [(-0.40, 1.22), (0.40, 1.22), (0.37, 1.70), (-0.37, 1.70)], 0.13, (0, 5.00, 0), 'xz', "plaster_c", 0.015, 1), k.box("cw", (0.76, 0.24, 0.022), (0, 4.98, 1.712), "gear_dark", 0.008, 1), k.box("sg", (0.17, 0.20, 0.20), (0, 4.94, 1.63), "metal_dark", 0.02, 1), k.cyl("ep", 0.05, 0.06, (0, 4.82, 1.66), 'y', "rubber", seg=12), *[rod((sx*0.08, 4.90, 1.60), (sx*0.135, 4.87, 1.60), 0.011, "metal_dark", 8) for sx in (-1, 1)], *[rod((sx*0.135, 4.865, 1.53), (sx*0.135, 4.875, 1.68), 0.019, "polymer_black", 10) for sx in (-1, 1)])
    H.add(panel([('b', 0, 0.0, 0.66, 0.34, "black"), ('g', -0.26, 0.09, 0.055), ('g', -0.13, 0.09, 0.055), ('g', -0.26, -0.05, 0.05), ('g', -0.13, -0.05, 0.05), ('g', 0.27, 0.09, 0.05), ('g', 0.27, -0.05, 0.05), ('s', -0.04, -0.09, 6), ('l', -0.02, 0.0, "light_red"), ('l', 0.01, 0.0, "green")], (0, 4.928, 1.47), 0))
    H.add(seat((0, 4.45, 1.18), 0, 0.50, 0.864, mat_f="plaster_c"), stick((0.26, 4.86, 0.864), (0.25, 4.80, 1.38)), lever((-0.33, 4.34, 0.98), (-0.33, 4.72, 1.24)), k.box("cons", (0.12, 0.72, 0.30), (0.38, 4.42, 1.12), "plaster_c", 0.015, 1), panel([('s', -0.03, 0.20, 3), ('s', -0.03, 0.10, 3), ('g', 0, -0.03, 0.035), ('s', -0.03, -0.16, 3)], (0.38, 4.42, 1.272), -90))
    H.add(k.prism("pp", [(-0.45, 1.70), (0.45, 1.70), (0.45, 1.98), (0.36, 2.19), (-0.36, 2.19), (-0.45, 1.98)], 0.13, (0, 3.62, 0), 'xz', "plaster_c", 0.015, 1), k.box("cw", (0.72, 0.24, 0.022), (0, 3.60, 2.20), "gear_dark", 0.008, 1), panel([('b', 0, -0.01, 0.80, 0.40, "black"), ('g', -0.30, 0.08, 0.055), ('g', -0.17, 0.09, 0.062), ('g', -0.02, 0.09, 0.062), ('g', 0.13, 0.09, 0.055), ('g', 0.27, 0.08, 0.055), ('g', -0.30, -0.06, 0.05), ('g', -0.17, -0.06, 0.055), ('g', -0.03, -0.06, 0.055), ('g', 0.11, -0.06, 0.05), ('m', 0.28, -0.07, 0.15, 0.13), ('s', -0.32, -0.16, 9), ('l', -0.08, 0.175, "light_red"), ('l', -0.04, 0.175, "light_amber"), ('l', 0.0, 0.175, "green"), ('l', 0.04, 0.175, "light_amber")], (0, 3.547, 1.97), 0))
    h, hg = hud((0, 3.52, 2.31), 0.15, 0.13); H.add(h); H.panes.append(hg)
    H.add(seat((0, 2.98, 1.64), 0, 0.50, 1.304, mat_f="plaster_c"), stick((0.02, 3.46, 1.304), (0.02, 3.42, 1.98)), pedals(0, 3.60, 1.304), lever((-0.33, 2.80, 1.44), (-0.30, 3.19, 1.88)), k.box("cons", (0.13, 0.90, 0.30), (0.40, 2.95, 1.56), "plaster_c", 0.015, 1), panel([('s', -0.035, 0.30, 3), ('s', -0.035, 0.20, 3), ('g', 0, 0.06, 0.036), ('s', -0.035, -0.08, 3), ('s', -0.035, -0.18, 3)], (0.40, 2.95, 1.712), -90), k.box("bh", (0.92, 0.03, 0.56), (0, 2.40, 2.40), "plaster_c", 0, 1))
    # ---- cabin
    H.add(floor(B, -1.30, 1.76, 0.86, 0.055, step=0.40), k.box("spine", (0.09, 2.30, 0.78), (0, 0.42, 1.55), "canvas", 0.015, 1), k.box("rail", (0.05, 2.40, 0.05), (0, 0.42, 2.00), "metal_worn", 0.01, 1))
    for sx in (-1, 1):
        H.add(k.box("bn", (0.46, 2.30, 0.06), (sx*0.30, 0.42, 1.15), "canvas", 0.02, 1), *[rod((sx*0.46, y, 0.86), (sx*0.46, y, 1.13), 0.016, "metal_worn", 6) for y in (1.45, 0.42, -0.60)])
        for i in range(3): H.add(k.ribbon("belt", [(sx*0.05, 1.18-0.76*i+0.16, 1.80), (sx*0.06, 1.18-0.76*i+0.17, 1.30), (sx*0.16, 1.18-0.76*i+0.18, 1.19)], 0.045, 0.010, "gear_dark", normal=(1, 0, 0.2)))
        for i in range(3): mk(R, f"seat_cargo_{i+1+(0 if sx < 0 else 3)}", (sx*0.36, 1.18-0.76*i, 1.18), (0, 0, -90*sx))
    H.add(digits(S, "08", -6.7, 1.96, 0.36, "yellow", lift=0.010, step=0.07))
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    # ---- chin turret
    c = (0, 5.42, 0.86); T = node([k.lathe("t", [(0.20, 0.98), (0.235, 0.92), (0.235, 0.84), (0.19, 0.74), (0.10, 0.69), (0, 0.68)], (0, 5.42, 0), 'z', "paint_dark", 20, close=False)]+[solid([(5.42, 0.94), (5.70, 0.90), (5.70, 0.76), (5.42, 0.72)], 0.03, sx*0.085, 'yz', "paint_dark", 0.008) for sx in (-1, 1)], "turret", R, (0, 5.42, 0.95))
    g = [k.cyl("dr", 0.066, 0.30, (0, 0.10, 0), 'y', "metal_dark", seg=16), k.cyl("tr", 0.030, 0.17, (0, 0, 0), 'x', "metal", seg=10)]
    for i in range(4): a = pi/4+pi/2*i; g.append(k.tube("b", 0.017, 0.010, 0.62, (cos(a)*0.036, 0.52, sin(a)*0.036), 'y', "metal_worn", 8))
    for y in (0.34, 0.62, 0.80): g.append(k.lathe("c", [(0, y-0.014), (0.064, y-0.014), (0.064, y+0.014), (0, y+0.014)], (0, 0, 0), 'y', "metal_dark", 14, close=False))
    g = merge(g, "g"); g.location = V((0, 5.60, 0.83)); Gn = k.join([g], "gun", (0, 5.60, 0.83), T); mk(R, "muzzle", (0, 6.44, 0.83), parent=Gn)
    # ---- weapons: rocket pods, tip mounted tube missiles
    ar = []
    for x in (1.72, 2.52): q = pod(20, 0.24, 1.72); q.location = V((x, -0.28, Z(x)-0.52)); ar.append(q)
    ar += [k.box("rk", (0.40, 0.70, 0.05), (3.24, -0.45, Z(3.24)-0.18), "metal_dark", 0.01, 1)]; A = node(mirrored(ar), "armament", R); i = 1
    for sx in (-1, 1):
        for dx in (-0.12, 0.12): m = missile("tube"); L = (sx*3.24+dx, -0.42, Z(3.24)-0.32); m.location = V(L); k.join([m], f"missile_{i}", L, R); i += 1
    for sx, s in ((-1, "l"), (1, "r")): mk(R, f"muzzle_pod_{s}", (sx*2.12, 0.62, Z(2.12)-0.52), parent=A)
    for i, x in enumerate((-3.24, -2.52, -1.72, 1.72, 2.52, 3.24)): mk(R, f"pylon_{i+1}", (x, -0.40, Z(abs(x))-0.26))
    st = Wing([(0.10, -8.62, 0.92, 2.14, 0.12), (1.55, -8.98, 0.66, 2.14, 0.11), (1.63, -9.06, 0.50, 2.14, 0.05)], camber=0); sr = [st.piece(0.10, 1.63), st.seam((0.25, 0.72), (1.5, 0.72))]; sl = [k.mirror(o) for o in sr]; node(sr, "elevator_r", R, (0.8, -8.95, 2.14)); node(sl, "elevator_l", R, (-0.8, -8.95, 2.14))
    # ---- retractable gear (folds aft)
    nose = [oleo((0, 3.62, 0.94), (0, 3.55, 0.36), 0.055, 0.5), k.cyl("ax", 0.03, 0.30, (0, 3.52, 0.25), 'x', "metal_dark", seg=10), wheel(0.25, 0.13, (-0.13, 3.52, 0.25), side=-1, seg=14), wheel(0.25, 0.13, (0.13, 3.52, 0.25), side=1, seg=14), rod((0, 3.25, 0.90), (0, 3.55, 0.55), 0.022, "metal_worn", 8), beam((0, 3.60, 0.40), (0, 3.52, 0.27), 0.10, 0.07, "paint_light")]; node(nose, "gear_front", R, (0, 3.62, 0.94))
    ml = lambda sx: [oleo((sx*0.72, -1.48, 1.06), (sx*1.24, -1.62, 0.44), 0.065, 0.5), rod((sx*0.70, -1.90, 1.04), (sx*1.22, -1.66, 0.46), 0.032, "paint_light", 8), rod((sx*1.20, -1.62, 0.41), (sx*1.42, -1.62, 0.40), 0.05, "metal_dark", 10), wheel(0.40, 0.25, (sx*1.44, -1.62, 0.40), side=sx, seg=18)]
    for sx, s in ((-1, "l"), (1, "r")): node(ml(sx), f"gear_{s}", R, (sx*0.72, -1.48, 1.06))
    main_rotor((0, 0, 3.98), 8.65, 5, 0.58, 0.32, 1.40, "east", (9, -1), 0, R, 1.25, 18, zplate=-0.36); tail_rotor((-0.44, -10.50, 3.46), 1.95, 3, 0.29, -1, parent=R, scale=1.65)
    # ---- markers
    mk(R, "seat_gunner", (0, 4.45, 1.18)); mk(R, "seat_pilot", (0, 2.98, 1.64))
    for n, q in {"exit_l": (-2.0, 1.9, 0), "exit_r": (2.0, 1.9, 0), "engine_1": (-1.10, -0.31, 2.86), "engine_2": (1.10, -0.31, 2.86), "exhaust_1": (-1.10, -0.31, 2.86), "exhaust_2": (1.10, -0.31, 2.86), "engine": (0, 0.8, 2.75), "fuel": (0, -1.8, 1.5), "ammo": (0, 1.95, 1.1), "contact_f": (0, 3.52, 0), "contact_l": (-1.44, -1.62, 0), "contact_r": (1.44, -1.62, 0),
                 "light_head_l": (-0.05, 3.42, 0.70), "light_head_r": (0.05, 3.42, 0.70), "light_tail_l": (-0.05, -11.05, 3.70), "light_tail_r": (0.05, -11.05, 3.70)}.items(): mk(R, n, q)
    mk(R, "optic_gunner", (0.24, 6.52, 0.84), parent=T)
    col(R, 1, csec(6.02, -0.24, 0.24, 1.02, 1.46)+csec(4.95, -0.56, 0.56, 0.80, 2.20)+csec(3.75, -0.70, 0.70, 0.75, 2.30)); col(R, 2, csec(3.95, -0.58, 0.58, 0.76, 2.30)+csec(3.3, -0.66, 0.66, 0.74, 2.80)+csec(2.2, -0.90, 0.90, 0.74, 2.85)); col(R, 3, csec(2.2, -0.96, 0.96, 0.74, 2.36, 0.2)+csec(-2.0, -0.98, 0.98, 0.76, 2.38, 0.2)); col(R, 4, csec(-2.0, -0.96, 0.96, 0.80, 2.37)+csec(-4.4, -0.56, 0.56, 1.36, 2.30)+csec(-9.8, -0.20, 0.20, 1.88, 2.28))
    col(R, 5, csec(-8.7, -0.13, 0.13, 1.9, 2.35)+csec(-10.1, -0.13, 0.13, 2.0, 3.90)+csec(-11.0, -0.10, 0.10, 3.2, 3.90)); col(R, 6, csec(2.1, -0.75, 0.75, 2.30, 3.22)+csec(-0.6, -0.78, 0.78, 2.30, 3.42)+csec(-3.0, -0.34, 0.34, 2.28, 2.78)); col(R, 7, [(sx*x, y, Z(x)+dz) for sx in (-1, 1) for x in (3.26,) for y in (0.05, -1.1) for dz in (-0.16, 0.12)]+[(sx*0.95, y, z) for sx in (-1, 1) for y in (0.3, -1.2) for z in (1.80, 2.06)])
    finish("heli_attack_east", R, ["glass", "armament", "seat_pilot", "seat_gunner", "engine_1", "engine_2", "muzzle", "muzzle_pod_l", "muzzle_pod_r", "elevator_l", "elevator_r"]+[f"missile_{i}" for i in range(1, 5)]+[f"seat_cargo_{i}" for i in range(1, 7)], ["rotor_main", "rotor_tail", "turret", "gun", "gear_front", "gear_l", "gear_r"], 0.7, ("seat_pilot", "seat_gunner"))

# =============================================================== shared jet parts
def tint(ob, test, material):
    """Give the faces whose centre passes the test another material."""
    names = [m.name for m in ob.data.materials]
    if material not in names: ob.data.materials.append(k.mat(material)); names.append(material)
    for p in ob.data.polygons:
        if test(p.center): p.material_index = names.index(material)
    return ob

def stripe(ob, B, lo, hi, y0, y1, material):
    """Straight-edged colour band on the skin of body B between two side-view lines ((y, z), (y, z)) and stations y0 > y > y1."""
    bm = bmesh.new(); bm.from_mesh(ob.data); f = lambda L, y: lerp(L[0][1], L[1][1], (y-L[0][0])/(L[1][0]-L[0][0]))
    for co, no in [((0, a[0], a[1]), (0, -(b[1]-a[1]), b[0]-a[0])) for a, b in (lo, hi)]+[((0, y, 0), (0, 1, 0)) for y in (y0, y1)]: bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], dist=1e-4, plane_co=co, plane_no=V(no).normalized())
    bm.to_mesh(ob.data); bm.free(); return tint(ob, lambda c: y1 < c.y < y0 and f(lo, c.y) < c.z < f(hi, c.y) and abs(c.x) > B.width(c.y, c.z, -0.012), material)

GLYPH = {"0": [[(0, .2), (0, .8), (.2, 1), (.8, 1), (1, .8), (1, .2), (.8, 0), (.2, 0), (0, .2)]], "1": [[(.15, .72), (.55, 1), (.55, 0)]], "2": [[(0, .75), (.2, 1), (.8, 1), (1, .78), (1, .6), (0, 0), (1, 0)]], "3": [[(0, 1), (1, 1), (.45, .58), (.8, .55), (1, .4), (1, .18), (.8, 0), (.2, 0), (0, .15)]],
         "4": [[(.72, 0), (.72, 1), (0, .3), (1, .3)]], "5": [[(.95, 1), (.05, 1), (0, .55), (.75, .6), (1, .42), (1, .18), (.8, 0), (0, 0)]], "6": [[(.9, 1), (.35, .85), (0, .45), (0, .18), (.2, 0), (.8, 0), (1, .18), (1, .38), (.8, .56), (.25, .56), (0, .42)]], "7": [[(0, 1), (1, 1), (.35, 0)]], "8": [[(.5, .54), (.1, .7), (.1, .88), (.28, 1), (.72, 1), (.9, .88), (.9, .7), (.5, .54), (0, .34), (0, .14), (.2, 0), (.8, 0), (1, .14), (1, .34), (.5, .54)]], "9": [[(1, .5), (.8, .4), (.2, .4), (0, .56), (0, .84), (.2, 1), (.8, 1), (1, .84), (1, .3), (.6, 0)]],
         "A": [[(0, 0), (.5, 1), (1, 0)], [(.2, .34), (.8, .34)]], "B": [[(0, 0), (0, 1), (.7, 1), (.9, .85), (.9, .68), (.7, .54), (0, .54)], [(.7, .54), (1, .38), (1, .15), (.8, 0), (0, 0)]], "C": [[(1, .8), (.8, 1), (.2, 1), (0, .8), (0, .2), (.2, 0), (.8, 0), (1, .2)]], "L": [[(0, 1), (0, 0), (.9, 0)]], "O": [[(0, .2), (0, .8), (.2, 1), (.8, 1), (1, .8), (1, .2), (.8, 0), (.2, 0), (0, .2)]], "-": [[(.15, .48), (.85, .48)]]}
def digits(S, text, y, z, h, material="white", w=None, sx=(-1, 1), lean=0.0, dy=0.0, lift=0.006, step=0.12):
    """Painted characters on both sides of surface S, centred on (y, z) with height h; readable from outside on either side."""
    o = []; q = h*0.58; g = h*0.26; w = w or h*0.15; L = len(text)*(q+g)-g
    for s_ in sx:
        for i, c in enumerate(text):
            for st in GLYPH.get(c, []): o.append(S.outline([(y+s_*(-L/2+i*(q+g)+a*q+lean*b*h), z+(b-0.5)*h+dy*(-L/2+i*(q+g)+a*q)*s_) for a, b in st], 'side', False, w, lift, material, sx=s_, step=step))
    return o

def tub(H, pts, zf, material):
    """Cut a cockpit opening (plan polygon) down to floor height zf; refuses to break through the belly."""
    for x, y in pts: assert H.b.width(y, zf, -0.015) >= abs(x), f"tub corner {x, y} pokes through the skin at z {zf} (room {H.b.width(y, zf, -0.015):.2f})"
    H.carve(slab("tub", rnd(pts, 0.05), zf, 4, 'xy', material))

def canopy(H, G, U, bows=(), lines=(), minus=(), n=20, seg=30, rim=0.05):
    """Bubble canopy G on the uncut fuselage solid U: glass sheet, rim strip, bows (y, width, lean) and frames along (y, angle) lines."""
    g = bubble(G, [U, *minus], n, seg); H.panes.append(g); lim = Surf(U, *minus)
    for L, N in loops(g, 0.004, 0.02): H.add(band(L, N, rim, 0.014, "paint", True, sink=0.02, shift=-0.012))
    for y, w, dy in bows: H.add(hoop(G, y, w, 0.014, lim, "paint", dy, -20, 200, 24, 0.016))
    for pts in lines: H.add(band([G.pt(*q) for q in pts], [G.nrm(*q) for q in pts], 0.045, 0.012, "paint", False, sink=0.014))
    return g

def office(H, p, fl, dash, hw, east=False):
    """Jet cockpit fittings. p = seat marker, fl = floor height, dash = (y, z top of the coaming), hw = inner half width at the dash."""
    x, y, z = p; dy, dz = dash; tub = "plaster_c" if east else "metal_dark"; w = hw*2
    H.add(seat(p, 0, 0.48, fl, "eject", mat_f=tub if not east else "gear_dark"), pedals(0, dy+0.10, fl, 0.24), stick((0.02, y+0.47, fl), (0.02, y+0.44, z+0.34)), k.prism("dash", [(-hw, dz-0.42), (hw, dz-0.42), (hw, dz-0.14), (hw*0.78, dz), (-hw*0.78, dz), (-hw, dz-0.14)], 0.12, (0, dy, 0), 'xz', tub if east else "polymer_black", 0.012, 1), k.box("cw", (w*0.80, 0.26, 0.022), (0, dy-0.02, dz+0.012), "gear_dark", 0.008, 1))
    if east: it = [('b', 0, -0.02, w*0.93, 0.33, "black")]+[('g', hw*a, b, q) for a, b, q in ((-0.72, 0.03, 0.05), (-0.40, 0.055, 0.058), (0.0, 0.055, 0.062), (0.40, 0.055, 0.058), (-0.72, -0.10, 0.046), (-0.40, -0.085, 0.054), (0.0, -0.09, 0.054))]+[('m', hw*0.60, -0.10, 0.17, 0.15), ('l', -0.05, 0.135, "light_red"), ('l', -0.02, 0.135, "light_amber"), ('l', 0.01, 0.135, "green"), ('l', 0.04, 0.135, "light_amber"), ('s', -hw*0.75, -0.165, 5)]
    else: it = [('m', -hw*0.55, -0.03, 0.20, 0.20), ('m', hw*0.55, -0.03, 0.20, 0.20), ('g', 0.0, 0.05, 0.05), ('g', -0.055, -0.07, 0.042), ('g', 0.055, -0.07, 0.042), ('g', -hw*0.80, 0.115, 0.026), ('g', hw*0.80, 0.115, 0.026), ('s', -hw*0.8, -0.165, 6), ('s', hw*0.35, -0.165, 6), ('l', -0.05, 0.135, "light_red"), ('l', -0.02, 0.135, "light_amber"), ('l', 0.01, 0.135, "green"), ('l', 0.04, 0.135, "light_amber")]
    H.add(panel(it, (0, dy-0.066, dz-0.19), 0)); a, b = y-0.30, dy-0.08; m = (a+b)/2
    for sx in (-1, 1): H.add(k.box("cons", (0.11, b-a, 0.30), (sx*(hw-0.045), m, z-0.02), tub if east else "polymer_black", 0.012, 1), panel([('b', 0, 0, 0.09, (b-a)*0.9, "metal_dark"), ('s', -0.03, 0.30, 3), ('s', -0.03, 0.22, 3), ('g', 0, 0.10, 0.03), ('s', -0.03, -0.02, 3), ('s', -0.03, -0.12, 3), ('g', 0, -0.24, 0.03)], (sx*(hw-0.045), m, z+0.133), -90))
    H.add(lever((-hw+0.05, y+0.10, z+0.11), (-0.31, y+0.19, z+0.24), 0.012, L=0.09)); h, g = hud((0, dy+0.0, dz+0.125), 0.17, 0.15); H.add(h); H.panes.append(g)

def leg(R, name, piv, hub, r, w, side=0, twin=0.0, brace=None, door=None, light=False, seg=18, thick=0.055, off=0.0):
    """Retractable undercarriage leg: pivot piv, wheel centre hub; twin = half distance of a wheel pair; off = strut offset from a single wheel; light = lamp on the front of the strut (True) or at an offset from it."""
    p, h = V(piv), V(hub); s = h+V((off, 0, 0.0)); o = [oleo(p, s+(p-s).normalized()*0.02, thick, 0.52)]
    if twin: o += [wheel(r, w, h+V((sx*twin, 0, 0)), side=sx, seg=seg) for sx in (-1, 1)]+[k.cyl("ax", thick*0.55, twin*2, h, 'x', "metal_dark", seg=10)]
    else: o += [wheel(r, w, h, side=side, seg=seg), rod(s-V((math.copysign(0.03, off), 0, 0)) if off else h-V((w*0.7, 0, 0)), h, thick*0.62, "metal_dark", 10)]
    m = p.lerp(s, 0.52); q = p.lerp(s, 0.88); e = V((0, -0.16, 0)); o += [beam(m, m.lerp(q, 0.5)+e, 0.05, 0.03, "metal_dark", bevel=0), beam(m.lerp(q, 0.5)+e, q, 0.05, 0.03, "metal_dark", bevel=0)]
    if brace: o.append(rod(p.lerp(s, 0.45), brace, thick*0.5, "metal_worn", 8))
    if door: o.append(door)
    if light: o.append(lamp(p.lerp(s, 0.42)+V((0, thick*1.2, 0) if light is True else light), (0, 1, -0.1), "light_white", 0.07))
    return node(o, name, R, piv)

def gatling(L, n, ring, rb, clamps, material="metal_worn", seg=8):
    """Bare barrel cluster along +Y, muzzle at y = L."""
    o = [k.tube("b", rb, rb*0.62, L, (cos(2*pi*i/n)*ring, L/2, sin(2*pi*i/n)*ring), 'y', material, seg) for i in range(n)]
    for y in clamps: o.append(k.lathe("c", [(0, y-0.02), (ring+rb*1.35, y-0.02), (ring+rb*1.35, y+0.02), (0, y+0.02)], (0, 0, 0), 'y', "metal_dark", 18, close=False))
    return merge(o, "gat")

def pylon(x, z0, z1, y0, y1, w=0.10, material="paint", rake=0.12):
    """Weapon pylon between the wing (z0) and the rack (z1)."""
    f = lambda c, z, a, b: [(x+u, y, z) for u, y in rnd([(-w/2, b), (w/2, b), (w/2, a-0.22), (0, a), (-w/2, a-0.22)], 0.04, 1)]; return k.loft("pyl", [f(0, z0, y0, y1), f(0, z1, y0-rake, y1+rake*0.5)], material)

def tip_light(p, sx, r=0.03): return lamp(p, (sx, 0.2, 0), "green" if sx > 0 else "light_red", r)

# =============================================================== 6. western attack jet
def shark(B, sx, yf=7.10, L=1.35):
    """Nose art: a toothy grin and an eye, painted on the skin of body B."""
    side = lambda a: a if sx > 0 else 180-a; at = lambda q: -14+12*q-6*sin(pi*q); ab = lambda q: -64+56*q; o = []; P = lambda q, a, h: B.pt(yf-L*q, side(a), h); n = 12
    v = [P(i/n, lerp(at(i/n), ab(i/n), j/3), 0.004) for i in range(n+1) for j in range(4)]; o.append(raw("m", v, [(i*4+j, i*4+j+1, i*4+j+5, i*4+j+4) for i in range(n) for j in range(3)], "red")); m = 8; v = []; f = []
    for i in range(m):
        for top in (True, False):
            e0, e1 = (at, ab) if top else (ab, at); a, b = (i+0.04)/m*0.96, (i+0.96)/m*0.96; c = (a+b)/2; j = len(v); v += [P(a, e0(a), 0.009), P(b, e0(b), 0.009), P(c, lerp(e0(c), e1(c), 0.46), 0.009)]; f.append((j, j+1, j+2))
    o.append(raw("t", v, f, "white", False)); c = B.pt(yf-0.52, side(24)); nn = B.nrm(yf-0.52, side(24)); t = V((0, 1, 0))-nn*nn.y; t.normalize(); u = nn.cross(t)
    for q, h, mt, dx in ((0.115, 0.006, "black", 0), (0.10, 0.009, "white", 0), (0.045, 0.012, "black", 0.030)): o.append(raw("e", [c+t*(cos(2*pi*i/14)*q*1.15+dx)+u*(sin(2*pi*i/14)*q*0.85)+nn*h for i in range(14)], [tuple(range(14))], mt))
    for ob in o:
        for p in ob.data.polygons:
            if p.normal.dot(V((p.center.x, 0, p.center.z-1.64))) < 0: p.flip()
    return o

@model
def jet_cas_west():
    k.reset(); R = k.empty("jet_cas_west")
    B = Body([(7.42, 0.0, 1.64, 1.64, 1.64, 2.1, 2.1), (7.38, 0.13, 1.77, 1.51, 1.64, 2.1, 2.1), (7.20, 0.27, 1.93, 1.36, 1.64, 2.2, 2.2), (6.80, 0.41, 2.11, 1.23, 1.66, 2.3, 2.4), (6.20, 0.52, 2.27, 1.14, 1.70, 2.5, 2.7), (5.50, 0.59, 2.42, 1.10, 1.76, 2.7, 3.0), (4.80, 0.63, 2.53, 1.10, 1.80, 2.9, 3.2), (4.00, 0.65, 2.63, 1.11, 1.84, 3.0, 3.4), (3.00, 0.67, 2.71, 1.13, 1.88, 3.0, 3.5),
              (1.20, 0.68, 2.74, 1.18, 1.92, 3.0, 3.5), (-2.00, 0.68, 2.71, 1.26, 1.96, 3.0, 3.4), (-4.00, 0.60, 2.63, 1.44, 2.02, 2.8, 3.0), (-6.00, 0.43, 2.51, 1.74, 2.12, 2.6, 2.6), (-7.60, 0.27, 2.39, 1.94, 2.16, 2.3, 2.3), (-8.50, 0.15, 2.30, 2.04, 2.17, 2.1, 2.1), (-8.86, 0.0, 2.17, 2.17, 2.17, 2, 2)])
    ys = (7.38, 7.32, 7.22, 7.05, 6.85, 5.7, 3.7); H = Hull(B, 30, seg=30, ys=ys); U = B.solid(0, n=30, seg=30, ys=ys); S = H.sk
    tub(H, [(-0.30, 5.72), (-0.44, 5.20), (-0.46, 3.72), (0.46, 3.72), (0.44, 5.20), (0.30, 5.72)], 1.48, GREY); H.build()
    G = Body([(6.20, 0.0, 2.29, 2.20, 2.24, 2, 2), (6.14, 0.18, 2.42, 2.0, 2.18, 2.1, 2), (5.86, 0.35, 2.68, 1.95, 2.16, 2.2, 2), (5.46, 0.47, 2.92, 1.95, 2.18, 2.3, 2), (4.96, 0.545, 3.10, 1.95, 2.22, 2.4, 2), (4.46, 0.57, 3.18, 2.0, 2.26, 2.4, 2), (3.96, 0.56, 3.17, 2.05, 2.30, 2.4, 2), (3.56, 0.53, 3.10, 2.10, 2.32, 2.4, 2), (3.40, 0.51, 3.06, 2.10, 2.32, 2.4, 2)], 30)
    canopy(H, G, U, [(5.50, 0.06, 0.12), (3.72, 0.06, 0.0)])
    D = Body([(3.42, 0.50, 3.05, 2.10, 2.32, 2.4, 2), (3.10, 0.47, 3.00, 2.10, 2.32, 2.4, 2), (2.30, 0.36, 2.88, 2.10, 2.32, 2.3, 2), (1.30, 0.22, 2.78, 2.10, 2.32, 2.2, 2), (0.60, 0.0, 2.70, 2.5, 2.6, 2, 2)], 26); H.add(saddle(D.solid(n=9, seg=22), B)); H.add(plate([(-0.44, 3.68, 1.48), (0.44, 3.68, 1.48), (0.50, 3.45, 2.40), (0.40, 3.43, 2.92), (0, 3.43, 3.03), (-0.40, 3.43, 2.92), (-0.50, 3.45, 2.40)], 0.02, "gear_dark", toward=(0, 0, 2)))
    office(H, (0, 4.45, 2.00), 1.485, (5.24, 2.56), 0.43); drop(U)
    # ---- cannon
    g = gatling(0.95, 7, 0.078, 0.027, (0.32, 0.62)); g.location = V((0, 6.72, 1.33)); H.add(g, k.lathe("port", [(0.15, 0.30), (0.17, 0.0), (0.17, -0.34), (0.10, -0.70)], (0, 6.95, 1.35), 'y', "metal_dark", 20, close=False), k.lathe("pf", [(0, 6.98), (0.155, 6.98)], (0, 0, 1.34), 'y', "black", 20, close=False)); H.add(shark(B, 1), shark(B, -1))
    # ---- skin details
    H.add(B.ring(6.55, 0.016, 20, 160), B.ring(3.32, 0.016, 190, 350), B.ring(1.55, 0.016), B.ring(-2.45, 0.016), B.ring(-5.0, 0.016), B.ring(-6.8, 0.016), cap(B.pt(6.62, 90, 0.0), (0, 0.15, 1), 0.075), antenna(B.pt(-0.4, 90), (0, 0, 1), 0.24, 0.22), antenna(B.pt(-4.9, 90), (0, 0, 1), 0.20, 0.2), antenna(S.bot(0, 2.6)[0], (0, 0, -1), 0.20, 0.2), antenna(S.bot(0, -3.0)[0], (0, 0, -1), 0.22, 0.22), lamp(S.bot(0, 0.6)[0], (0, 0, -1), "light_red", 0.045), lamp((0, -8.84, 2.20), (0, -1, 0), "light_white", 0.035))
    for sx in (-1, 1):
        H.add(S.outline(rnd(rect(2.05, 3.05, 1.40, 2.10), 0.08), 'side', sx=sx), S.outline(rnd(rect(-4.45, -3.55, 1.70, 2.20), 0.08), 'side', sx=sx), S.outline(rnd(rect(5.35, 6.25, 1.38, 1.86), 0.08), 'side', sx=sx)); p, n = S.side(-1.4, 2.15, sx); H.add(cap(p, n, 0.08)); H.add(flares(S.side(-6.35, 2.12, sx)[0], S.side(-6.35, 2.12, sx)[1], (0, 1, 0), 3, 5)); p, n = S.side(4.30, 1.85, sx)
        H.add(*[on(k.box("st", (0.05, 0.16, 0.02), (0, 0, 0.004), "black", 0, 1), *S.side(y, z, sx)) for y, z in ((3.60, 1.45), (3.60, 1.85))])
    H.add(fair((0, 1.0, 2.72), (0, 0.72, 3.10), 0.30, 0.05, "paint_dark", 0.18, 0.04, 10))
    # ---- wings: flat centre section, outer panels with dihedral, drooped tips
    di = math.tan(rad(7)); Zw = lambda u: 1.60+max(0, u-2.62)*di; W = Wing([(0.45, 1.28, 3.02, 1.60, 0.155), (2.62, 1.28, 3.02, 1.60, 0.155), (8.45, 0.70, 1.92, Zw(8.45), 0.135), (8.70, 0.52, 1.66, Zw(8.45)-0.07, 0.10), (8.78, 0.40, 1.40, Zw(8.45)-0.20, 0.05)], camber=0.03, n=10)
    fu, au = (3.02, 5.49), (5.51, 8.20); cf, ca = 0.74, 0.70; wp = [W.piece(0.45, fu[0]), W.piece(fu[0], au[0]-0.01, 0.0, cf), W.piece(au[0]-0.01, au[1]+0.0, 0.0, ca), W.piece(au[1], 8.78), W.seam((0.8, 0.12), (8.2, 0.12)), W.seam((0.8, 0.70), (2.9, 0.70)), W.seam((2.62, 0.02), (2.62, 0.98)), W.seam((5.5, 0.02), (5.5, 0.72)), W.seam((0.8, 0.12), (8.2, 0.12), False), W.seam((2.62, 0.02), (2.62, 0.98), False)]
    pd = Body([(2.42, 0.0, 1.42, 1.42, 1.42, 2, 2), (2.36, 0.14, 1.56, 1.28, 1.42, 2, 2), (2.05, 0.28, 1.72, 1.12, 1.42, 2.1, 2.1), (1.40, 0.36, 1.80, 1.02, 1.42, 2.2, 2.2), (0.40, 0.375, 1.80, 1.00, 1.42, 2.2, 2.2), (-0.60, 0.34, 1.76, 1.04, 1.42, 2.2, 2.2), (-1.40, 0.20, 1.64, 1.20, 1.42, 2, 2), (-1.85, 0.0, 1.45, 1.40, 1.42, 2, 2)], 22)
    wp += [place(pd.solid(n=12, seg=20), (2.62, 0, 0)), place(pd.ring(1.95, 0.016), (2.62, 0, 0))]
    H.sym(wp); [H.add(tip_light(W.p(8.66, 0.25)+V((0.09 if sx > 0 else -17.41, 0, 0)), sx, 0.035)) for sx in (1, -1)]
    # ---- engines on pylons
    N = Body([(-1.90, 0.585, 3.81, 2.64, 3.225, 2, 2), (-1.98, 0.625, 3.85, 2.60, 3.225, 2, 2), (-2.40, 0.68, 3.91, 2.55, 3.225, 2, 2), (-3.20, 0.68, 3.90, 2.55, 3.225, 2, 2), (-4.10, 0.60, 3.82, 2.63, 3.225, 2, 2), (-4.55, 0.53, 3.76, 2.70, 3.225, 2, 2)], 24)
    for sx in (-1, 1):
        x = sx*1.34; H.add(nacelle(N, x, 0.52, -1.90, 0.55, 22, 22)); H.add(*[place(q, (x, 0, 0)) for q in (N.ring(-2.12, 0.035, h=0.007, flat=False), N.ring(-3.15, 0.016), N.ring(-4.0, 0.016), N.line([(-3.15, 270), (-4.0, 270)]))])
        H.add(k.lathe("fn", [(0.53, -4.55), (0.50, -4.58), (0.46, -4.50), (0.40, -4.30)], (x, 0, 3.225), 'y', "metal_dark", 20, close=False), k.lathe("fnc", [(0.41, -4.32), (0.30, -4.32)], (x, 0, 3.225), 'y', "black", 20, close=False), nozzle(0.31, 0.245, 0.80, (x, -5.02, 3.225), depth=0.55, seg=20), k.lathe("plug", [(0.14, -4.75), (0.10, -5.0), (0.02, -5.22), (0, -5.23)], (x, 0, 3.225), 'y', "metal_dark", 12, close=False))
        H.add(k.loft("pyl", [[(sx*0.45, y, z) for y, z in ((-2.25, 2.50), (-2.45, 2.80), (-4.35, 2.76), (-4.55, 2.46))], [(sx*1.00, y, z) for y, z in ((-2.30, 2.88), (-2.50, 3.24), (-4.15, 3.20), (-4.35, 2.84))]], "paint"))
    # ---- tail
    T_ = Wing([(0.12, -6.42, 2.00, 2.20, 0.10), (2.86, -6.62, 1.78, 2.20, 0.10)], camber=0); hp = [T_.piece(0.12, 0.40), T_.piece(0.40, 2.74, 0, 0.66), T_.piece(2.74, 2.86), T_.seam((0.4, 0.14), (2.7, 0.14))]
    F = Wing([(1.62, -7.10, 1.02, 2.90, 0.09), (1.95, -6.62, 1.72, 2.90, 0.10), (2.40, -6.58, 1.84, 2.90, 0.10), (4.18, -7.02, 1.26, 2.90, 0.10), (4.40, -7.18, 1.02, 2.90, 0.08), (4.47, -7.32, 0.80, 2.90, 0.04)], vertical=True, camber=0); hp += [F.piece(1.62, 2.02), F.piece(2.02, 4.12, 0, 0.68), F.piece(4.12, 4.47), lamp((2.90, -7.75, 4.47), (0, 0, 1), "light_red", 0.03)]; H.sym(hp); H.add(digits(Surf(*[o for o in H.parts if o.name.startswith("wing")]), "81", -7.42, 3.55, 0.42, "paint_light"))
    node(H.panes, "glass", R); hull = node(H.parts, "hull", R)
    # ---- moving surfaces
    for nm, w, a, b, c in (("flap", W, *fu, cf), ("aileron", W, *au, ca), ("elevator", T_, 0.40, 2.74, 0.66), ("rudder", F, 2.02, 4.12, 0.68)):
        o = w.flap(nm+"_r", a, b, c, 0.007); L_ = o.location.copy(); m = k.mirror(o); k.join([m], nm+"_l", (-L_.x, L_.y, L_.z), R); k.attach(o, R)
    # ---- undercarriage: main legs fit both ways (the real ones fold forwards, +X), the nose leg folds forwards
    leg(R, "gear_front", (0.34, 5.05, 1.38), (0.34, 5.08, 0.34), 0.34, 0.21, side=1, off=-0.17, brace=(0.04, 5.06, 1.27), light=(-0.10, -0.01, 0), door=k.box("dr", (0.02, 0.52, 0.42), (0.57, 4.88, 0.98), "paint", 0.008, 1))
    for sx, n in ((-1, "l"), (1, "r")): leg(R, f"gear_{n}", (sx*2.62, -0.52, 1.24), (sx*2.62, -0.52, 0.47), 0.47, 0.29, side=sx, off=-sx*0.22, brace=(sx*2.50, -0.28, 1.12), seg=20, thick=0.07)
    # ---- weapons
    i = [1, 1]; pw = []
    for x, kind in ((1.55, "b"), (3.42, "b"), (4.32, "m"), (5.22, "m")):
        zb = Zw(x)-0.20 if x > 2.6 else 1.42; pw.append(pylon(x, zb+0.10, zb-0.24, 0.92, -0.95, 0.11, "paint"))
        for sx in (-1, 1):
            if kind == "b": q = bomb(2.25, 0.165, "polymer_green"); L_ = (sx*x, 0.0, zb-0.24-0.20); nm = f"bomb_{i[0]}"; i[0] += 1
            else: q = missile("tv"); L_ = (sx*x, 0.12, zb-0.24-0.25); nm = f"missile_{i[1]}"; i[1] += 1
            q.location = V(L_); k.join([q], nm, L_, R)
        if kind == "m": pw.append(k.box("rail", (0.09, 1.9, 0.09), (x, -0.05, zb-0.28), "metal_worn", 0.015, 1))
    k.join([hull]+mirrored(pw), "hull", (0, 0, 0), R)
    for i_, x in enumerate((-5.22, -4.32, -3.42, -1.55, 1.55, 3.42, 4.32, 5.22)): mk(R, f"pylon_{i_+1}", (x, 0.0, (Zw(abs(x))-0.20 if abs(x) > 2.6 else 1.42)-0.24))
    # ---- markers
    mk(R, "seat_pilot", (0, 4.45, 2.00)); mk(R, "muzzle_cannon", (0, 7.70, 1.33))
    for n, q in {"exit_l": (-1.7, 4.4, 0), "exit_r": (1.7, 4.4, 0), "engine_1": (-1.34, -5.05, 3.225), "engine_2": (1.34, -5.05, 3.225), "exhaust_1": (-1.34, -5.05, 3.225), "exhaust_2": (1.34, -5.05, 3.225), "engine": (0, -3.2, 2.9), "fuel": (0, 0, 2.0), "ammo": (0, 2.9, 1.8), "contact_f": (0.34, 5.08, 0), "contact_l": (-2.62, -0.52, 0), "contact_r": (2.62, -0.52, 0),
                 "light_head_l": (0.12, 5.14, 0.94), "light_head_r": (0.22, 5.14, 0.94), "light_tail_l": (-0.05, -8.88, 2.20), "light_tail_r": (0.05, -8.88, 2.20)}.items(): mk(R, n, q)
    col(R, 1, csec(7.35, -0.25, 0.25, 1.40, 1.90)+csec(5.6, -0.58, 0.58, 1.12, 2.45)+csec(4.5, -0.64, 0.64, 1.10, 3.13)+csec(-2.5, -0.68, 0.68, 1.26, 2.72)); col(R, 2, csec(-2.5, -0.68, 0.68, 1.28, 2.72)+csec(-8.8, -0.20, 0.20, 2.02, 2.32)); col(R, 3, [(sx*x, y, z) for sx in (-1, 1) for x, z0, z1, a, b in ((2.8, 1.36, 1.84, 1.3, -1.75), (8.75, 2.10, 2.42, 0.65, -1.2)) for y in (a, b) for z in (z0, z1)])
    col(R, 4, csec(-1.95, -1.98, 1.98, 2.60, 3.88)+csec(-4.9, -1.90, 1.90, 2.70, 3.76)); col(R, 5, csec(-6.75, -2.85, 2.85, 2.10, 2.30)+csec(-8.55, -2.85, 2.85, 2.12, 2.28)); [col(R, 6+i, [(sx*x, y, z) for x in (2.83, 3.02) for y, z in ((-6.6, 1.75), (-7.2, 4.48), (-8.3, 4.48), (-8.75, 1.75))]) for i, sx in enumerate((-1, 1))]
    finish("jet_cas_west", R, ["glass", "seat_pilot", "engine_1", "engine_2", "muzzle_cannon"]+[f"missile_{i}" for i in range(1, 5)]+[f"bomb_{i}" for i in range(1, 5)]+[f"pylon_{i}" for i in range(1, 9)], ["gear_front", "gear_l", "gear_r"]+[f"{n}_{q}" for n in ("aileron", "flap", "elevator", "rudder") for q in "lr"], 0.8, ("seat_pilot",))

# =============================================================== 7. eastern attack jet
def trunk(secs, depth, wall=0.03, material="paint", inner="metal_dark", n=2):
    """Intake trunk as one closed skin. secs = (y, centre x, half width, z0, z1, corner radius[, rake]) from the back to the lip; the duct goes `depth` deep."""
    f = lambda y, cx, hw, z0, z1, q, rk=0.0, e=0.0: [(x, y+rk*(z-(z0+z1)/2), z) for x, z in rnd(rect(cx-hw+e, cx+hw-e, z0+e, z1-e), max(q-e, 0.01), n)]
    L = secs[-1]; D = (L[0]-depth,)+tuple(L[1:6]); m = [f(*q) for q in secs]+[f(*L, e=wall)]+[f(*D, e=wall)]; o = k.loft("trunk", m, material); w = L[2]-wall; za, zb = L[3]+wall, L[4]-wall
    tint(o, lambda c: c.y > D[0]-0.01 and abs(c.x-L[1]) < w+0.002 and za-0.002 < c.z < zb+0.002, inner); return tint(o, lambda c: abs(c.y-D[0]) < 0.004 and abs(c.x-L[1]) < 0.05, "black")

@model
def jet_cas_east():
    k.reset(); R = k.empty("jet_cas_east")
    B = Body([(7.22, 0.0, 1.54, 1.54, 1.54, 2.2, 2.2), (7.19, 0.13, 1.66, 1.43, 1.54, 2.3, 2.3), (7.02, 0.26, 1.80, 1.30, 1.55, 2.4, 2.4), (6.60, 0.39, 1.95, 1.17, 1.58, 2.5, 2.6), (6.00, 0.49, 2.10, 1.09, 1.62, 2.6, 2.9), (5.30, 0.56, 2.23, 1.05, 1.67, 2.7, 3.2), (4.60, 0.60, 2.36, 1.04, 1.70, 2.8, 3.4), (3.80, 0.62, 2.48, 1.04, 1.74, 2.9, 3.4), (2.80, 0.63, 2.57, 1.05, 1.78, 2.9, 3.4),
              (1.20, 0.63, 2.60, 1.08, 1.82, 2.9, 3.2), (-1.00, 0.61, 2.58, 1.12, 1.86, 2.8, 3.0), (-3.20, 0.54, 2.53, 1.24, 1.90, 2.6, 2.8), (-5.20, 0.40, 2.46, 1.52, 2.00, 2.4, 2.4), (-6.60, 0.25, 2.39, 1.80, 2.12, 2.2, 2.2), (-7.10, 0.18, 2.35, 1.92, 2.14, 2.1, 2.1), (-7.36, 0.12, 2.30, 2.00, 2.15, 2, 2)])
    ys = (7.17, 7.10, 6.98, 6.8, 5.45, 3.6); H = Hull(B, 30, seg=30, ys=ys); U = B.solid(0, n=30, seg=30, ys=ys); S = H.sk
    tub(H, [(-0.26, 5.46), (-0.40, 5.00), (-0.42, 3.62), (0.42, 3.62), (0.40, 5.00), (0.26, 5.46)], 1.26, "plaster_c"); H.build()
    G = Body([(5.86, 0.0, 2.13, 2.05, 2.09, 2, 2), (5.80, 0.17, 2.25, 1.9, 2.04, 2.1, 2), (5.54, 0.32, 2.47, 1.85, 2.02, 2.2, 2), (5.16, 0.425, 2.69, 1.85, 2.04, 2.3, 2), (4.74, 0.475, 2.83, 1.85, 2.08, 2.4, 2), (4.30, 0.49, 2.88, 1.9, 2.12, 2.4, 2), (3.80, 0.485, 2.89, 1.95, 2.15, 2.4, 2), (3.40, 0.475, 2.88, 1.95, 2.16, 2.4, 2)], 30)
    canopy(H, G, U, [(5.14, 0.05, 0.10), (3.70, 0.06, 0.0)])
    D = Body([(3.42, 0.465, 2.87, 1.95, 2.16, 2.4, 2), (2.80, 0.45, 2.87, 1.95, 2.16, 2.4, 2), (1.60, 0.41, 2.84, 1.95, 2.2, 2.4, 2), (0.0, 0.33, 2.77, 1.95, 2.2, 2.4, 2), (-1.80, 0.20, 2.67, 1.95, 2.2, 2.3, 2), (-3.40, 0.0, 2.52, 2.3, 2.4, 2, 2)], 26); dk = saddle(D.solid(n=11, seg=22), B); H.add(dk, D.ring(2.50, 0.016, 0, 180), D.ring(0.80, 0.016, 0, 180), D.patch(2.35, 0.95, 62, 118, 0.010))
    H.add(plate([(-0.40, 3.58, 1.26), (0.40, 3.58, 1.26), (0.45, 3.43, 2.15), (0.38, 3.43, 2.62), (0.20, 3.43, 2.84), (-0.20, 3.43, 2.84), (-0.38, 3.43, 2.62), (-0.45, 3.43, 2.15)], 0.02, "gear_dark", toward=(0, 0, 2)))
    office(H, (0, 4.34, 1.72), 1.264, (5.10, 2.30), 0.40, True); drop(U)
    # ---- nose: laser window, twin booms, cannon
    H.add(solid(rnd(rect(-0.10, 0.10, 1.47, 1.63), 0.03), 0.10, 7.17, 'xz', "metal_dark", 0.01), solid(rnd(rect(-0.078, 0.078, 1.49, 1.61), 0.02), 0.02, 7.224, 'xz', "lens", 0.0))
    for sx, L in ((-1, 0.92), (1, 0.80)): H.add(k.pipe("boom", [(sx*0.15, 7.02, 1.76), (sx*0.16, 7.02+L, 1.76)], [0.024, 0.013], "metal_worn", 8), beam((sx*0.155, 7.42, 1.76), (sx*0.155, 7.42, 1.86), 0.035, 0.008, "metal_dark", (0, 1, 0), 0.0))
    for dx in (-0.045, 0.045): H.add(k.tube("gb", 0.032, 0.019, 1.10, (-0.24+dx, 6.24, 1.115), 'y', "metal_worn", 10))
    H.add(k.box("gh", (0.20, 1.05, 0.14), (-0.24, 5.55, 1.13), "paint_dark", 0.03, 1), k.box("gc", (0.15, 0.10, 0.08), (-0.24, 6.42, 1.115), "metal_dark", 0.012, 1), k.box("gv", (0.03, 0.60, 0.02), (-0.24, 5.60, 1.055), "black", 0, 1))
    # ---- skin
    H.add(B.ring(6.62, 0.016), B.ring(3.30, 0.016, 200, 340), B.ring(-3.55, 0.016, 60, 120), B.ring(-5.05, 0.03, h=0.006, flat=False), B.ring(-6.72, 0.016), antenna(S.bot(0, 3.3)[0], (0, 0, -1), 0.20, 0.2), antenna(S.bot(0, -4.4)[0], (0, 0, -1), 0.24, 0.24), lamp(S.bot(0, 1.0)[0], (0, 0, -1), "light_red", 0.045), k.cyl("chute", 0.105, 0.05, (0, -7.36, 2.15), 'y', "metal_dark", seg=16), lamp((0, -7.38, 2.15), (0, -1, 0), "light_white", 0.035))
    for sx in (-1, 1):
        H.add(S.outline(rnd(rect(4.35, 5.55, 1.20, 1.84), 0.06), 'side', sx=sx, w=0.02), digits(S, "15", 6.10, 1.62, 0.34, "white", sx=(sx,)), solid(rnd(rect(3.62, 5.05, 1.26, 1.92), 0.10), 0.03, sx*0.60, 'yz', "paint", 0.008, 1), flares(S.top(sx*0.20, -5.9)[0], (sx*0.5, 0, 1), (0, 1, 0), 3, 6))
        H.add(*[on(k.box("st", (0.05, 0.16, 0.02), (0, 0, 0.004), "black", 0, 1), *S.side(y, z, sx)) for y, z in ((3.40, 1.40), (3.40, 1.80))])
    # ---- engines beside the fuselage
    N = Body([(2.62, 0.355, 2.07, 1.31, 1.69, 2.4, 2.4), (2.55, 0.385, 2.10, 1.28, 1.69, 2.4, 2.4), (2.10, 0.450, 2.15, 1.20, 1.69, 2.5, 2.5), (1.00, 0.50, 2.19, 1.14, 1.68, 2.6, 2.6), (-1.00, 0.51, 2.19, 1.13, 1.68, 2.6, 2.6), (-2.60, 0.47, 2.13, 1.22, 1.69, 2.3, 2.3), (-3.70, 0.40, 2.08, 1.30, 1.69, 2.1, 2.1), (-4.05, 0.37, 2.06, 1.32, 1.69, 2, 2)], 26)
    for sx in (-1, 1):
        x = sx*1.0; H.add(nacelle(N, x, 0.325, 2.62, 0.80, 20, 18)); H.add(*[place(q, (x, 0, 0)) for q in (N.ring(2.35, 0.03, h=0.006, flat=False), N.ring(0.62, 0.016), N.ring(-1.75, 0.016), N.ring(-2.95, 0.03, h=0.006, flat=False))], place(N.patch(0.45, -1.55, *((-70, -28) if sx > 0 else (208, 250)), 0.010), (x, 0, 0)))
        H.add(nozzle(0.355, 0.285, 0.46, (x, -4.32, 1.69), depth=0.55, seg=20), k.lathe("plug", [(0.16, -3.80), (0.13, -4.0), (0.03, -4.22), (0, -4.23)], (x, 0, 1.69), 'y', "metal_dark", 12, close=False), scoop(V((x, 0.95, 2.185)), (0, 0, 1), 0.16, 0.42, 0.10))
    # ---- shoulder wing, tip pods
    dr = -math.tan(rad(2.5)); Zw = lambda u: 2.10+(u-1.0)*dr; W = Wing([(0.45, 1.36, 3.72, Zw(0.45), 0.105), (1.30, 1.05, 3.40, Zw(1.3), 0.105), (3.95, 0.09, 2.34, Zw(3.95), 0.105), (3.96, 0.21, 2.46, Zw(3.96), 0.10), (6.92, -0.86, 1.24, Zw(6.92), 0.10)], camber=0.02, n=10)
    fu, au = (1.62, 4.59), (4.61, 6.70); cf, ca = 0.76, 0.74; wp = [W.piece(0.45, fu[0]), W.piece(fu[0], au[0]-0.01, 0.0, cf), W.piece(au[0]-0.01, au[1], 0.0, ca), W.piece(au[1], 6.92), W.seam((1.5, 0.13), (6.7, 0.13)), W.seam((1.5, 0.13), (6.7, 0.13), False), W.seam((1.55, 0.02), (1.55, 0.98)), W.seam((3.0, 0.13), (3.0, 0.76)), W.seam((4.6, 0.02), (4.6, 0.75))]
    T0 = Body([(0.12, 0.0, 0.0, 0.0, 0.0, 2, 2), (0.06, 0.085, 0.09, -0.09, 0.0, 2, 2), (-0.35, 0.155, 0.165, -0.165, 0.0, 2.2, 2.2), (-1.2, 0.165, 0.175, -0.175, 0.0, 2.4, 2.4), (-2.3, 0.14, 0.15, -0.15, 0.0, 2.6, 2.6), (-2.95, 0.10, 0.06, -0.06, 0.0, 3, 3)], 18); zt = Zw(6.98)
    wp += [place(T0.solid(n=9, seg=16), (7.05, 0, zt)), place(T0.ring(-1.45, 0.02), (7.05, 0, zt))]; H.sym(wp); [H.add(lamp((sx*7.13, 0.02, zt), (sx*0.8, 0.6, 0), "green" if sx > 0 else "light_red", 0.035), lamp((sx*7.05, -0.42, zt-0.165), (0, 0.4, -1), "light_white", 0.05)) for sx in (-1, 1)]
    # ---- tail
    F = Wing([(2.30, -3.55, 3.55, 0, 0.075), (2.62, -4.20, 2.86, 0, 0.09), (4.60, -5.62, 1.52, 0, 0.09), (4.74, -5.78, 1.30, 0, 0.07), (4.80, -5.92, 1.02, 0, 0.04)], vertical=True, camber=0, n=9); H.add(F.piece(2.30, 2.86), F.piece(2.86, 4.42, 0, 0.70), F.piece(4.42, 4.80), F.seam((2.9, 0.16), (4.4, 0.16)), F.seam((2.9, 0.16), (4.4, 0.16), False), lamp((0, -6.95, 4.72), (0, -1, 0), "light_white", 0.03), antenna((0, -4.55, 2.92), (0, 0.6, 1), 0.12, 0.2))
    dt = math.tan(rad(5)); T_ = Wing([(0.18, -5.12, 1.78, 2.24, 0.09), (2.28, -5.88, 1.02, 2.24+2.1*dt, 0.09), (2.36, -5.98, 0.86, 2.24+2.18*dt, 0.05)], camber=0); H.sym([T_.piece(0.18, 0.44), T_.piece(0.44, 2.24, 0, 0.66), T_.piece(2.24, 2.36), T_.seam((0.4, 0.15), (2.2, 0.15))])
    node(H.panes, "glass", R); hull = node(H.parts, "hull", R)
    for nm, w, a, b, c in (("flap", W, *fu, cf), ("aileron", W, *au, ca), ("elevator", T_, 0.44, 2.24, 0.66)):
        o = w.flap(nm+"_r", a, b, c, 0.007); L_ = o.location.copy(); m = k.mirror(o); k.join([m], nm+"_l", (-L_.x, L_.y, L_.z), R); k.attach(o, R)
    F.flap("rudder", 2.86, 4.42, 0.70, 0.007, R)
    # ---- undercarriage: nose leg folds forwards (+X), main legs fit both ways
    leg(R, "gear_front", (-0.20, 3.02, 1.34), (-0.20, 3.10, 0.33), 0.33, 0.22, side=-1, off=0.18, brace=(-0.06, 3.46, 1.24), light=True, door=k.box("dr", (0.02, 0.50, 0.34), (-0.40, 3.04, 0.98), "paint", 0.008, 1))
    for sx, n in ((-1, "l"), (1, "r")): leg(R, f"gear_{n}", (sx*1.02, -0.45, 1.68), (sx*1.20, -0.62, 0.42), 0.42, 0.27, side=sx, off=-sx*0.21, brace=(sx*0.94, 0.10, 1.40), seg=20, thick=0.07, door=k.box("dr", (0.02, 0.62, 0.44), (sx*1.36, -0.46, 1.08), "paint", 0.008, 1))
    # ---- weapons: bombs, rocket pods (armament), stand-off and air to air missiles
    ar = []; pw = []; bi = mi = 1
    for x, kind in ((2.02, "b"), (2.86, "b"), (3.70, "p"), (4.72, "kh"), (5.72, "aam")):
        zb = Zw(x)-0.14; y0 = W.q(x)[0]-0.30; h = 0.20 if kind == "aam" else 0.26; pw.append(pylon(x, zb+0.12, zb-h, y0, y0-(1.15 if kind == "aam" else 1.75), 0.08 if kind == "aam" else 0.11, "paint"))
        yc = y0-(0.55 if kind == "aam" else 0.85); zc = zb-h
        if kind == "p": q = pod(20, 0.24, 1.70); q.location = V((x, yc+0.10, zc-0.23)); ar.append(q); px, py, pz = x, yc+0.97, zc-0.23; continue
        for sx in (-1, 1):
            if kind == "b": q = bomb(2.10, 0.175, "metal_dark", True); L_ = (sx*x, yc, zc-0.19); nm = f"bomb_{bi}"; bi += 1
            else: q = missile(kind); L_ = (sx*x, yc+(0.10 if kind == "kh" else 0), zc-(0.21 if kind == "kh" else 0.13)); nm = f"missile_{mi}"; mi += 1
            q.location = V(L_); k.join([q], nm, L_, R)
        if kind != "b": pw.append(k.box("rail", (0.07, 1.5, 0.07), (x, yc, zc-0.03), "metal_worn", 0.012, 1))
    k.join([hull]+mirrored(pw), "hull", (0, 0, 0), R); A = node(mirrored(ar), "armament", R)
    for sx, q in ((-1, "l"), (1, "r")): mk(R, f"muzzle_pod_{q}", (sx*px, py, pz), parent=A)
    for i_, x in enumerate((-5.72, -4.72, -3.70, -2.86, -2.02, 2.02, 2.86, 3.70, 4.72, 5.72)): mk(R, f"pylon_{i_+1}", (x, W.q(abs(x))[0]-1.1, Zw(abs(x))-0.40))
    # ---- markers
    mk(R, "seat_pilot", (0, 4.34, 1.72)); mk(R, "muzzle_cannon", (-0.24, 6.82, 1.115))
    for n, q in {"exit_l": (-1.7, 4.4, 0), "exit_r": (1.7, 4.4, 0), "engine_1": (-1.0, -4.34, 1.69), "engine_2": (1.0, -4.34, 1.69), "exhaust_1": (-1.0, -4.34, 1.69), "exhaust_2": (1.0, -4.34, 1.69), "engine": (0, -2.4, 1.7), "fuel": (0, 0.6, 1.9), "ammo": (0, 3.0, 1.5), "contact_f": (-0.20, 3.10, 0), "contact_l": (-1.20, -0.62, 0), "contact_r": (1.20, -0.62, 0),
                 "light_head_l": (-0.17, 3.20, 0.92), "light_head_r": (-0.07, 3.20, 0.92), "light_tail_l": (-0.05, -7.40, 2.15), "light_tail_r": (0.05, -7.40, 2.15)}.items(): mk(R, n, q)
    col(R, 1, csec(7.18, -0.20, 0.20, 1.36, 1.72)+csec(5.4, -0.56, 0.56, 1.06, 2.30)+csec(4.4, -0.60, 0.60, 1.04, 2.88)); col(R, 2, csec(4.4, -0.62, 0.62, 1.04, 2.88)+csec(1.6, -0.62, 0.62, 1.08, 2.85)+csec(-3.4, -0.55, 0.55, 1.26, 2.54)); col(R, 3, csec(-3.4, -0.55, 0.55, 1.26, 2.54)+csec(-7.35, -0.16, 0.16, 1.96, 2.34)); col(R, 4, csec(2.6, -1.34, 1.34, 1.24, 2.10)+csec(1.0, -1.42, 1.42, 1.14, 2.18)+csec(-4.2, -1.28, 1.28, 1.34, 2.05))
    col(R, 5, [(sx*x, y, z) for sx in (-1, 1) for x, z0, z1, a, b in ((1.0, 1.92, 2.26, 1.1, -2.4), (7.18, 1.68, 1.99, 0.05, -2.8)) for y in (a, b) for z in (z0, z1)]); col(R, 6, csec(-3.9, -0.10, 0.10, 2.4, 2.7)+csec(-5.7, -0.10, 0.10, 2.4, 4.78)+csec(-7.15, -0.10, 0.10, 2.3, 4.78)); col(R, 7, [(sx*2.36, y, z) for sx in (-1, 1) for y in (-5.95, -6.88) for z in (2.38, 2.48)]+[(sx*0.2, y, z) for sx in (-1, 1) for y in (-5.1, -6.95) for z in (2.16, 2.32)])
    finish("jet_cas_east", R, ["glass", "armament", "seat_pilot", "engine_1", "engine_2", "muzzle_cannon", "muzzle_pod_l", "muzzle_pod_r"]+[f"missile_{i}" for i in range(1, 5)]+[f"bomb_{i}" for i in range(1, 5)]+[f"pylon_{i}" for i in range(1, 11)], ["gear_front", "gear_l", "gear_r", "rudder"]+[f"{n}_{q}" for n in ("aileron", "flap", "elevator") for q in "lr"], 0.8, ("seat_pilot",))

# =============================================================== 8. fighter
@model
def jet_fighter():
    k.reset(); R = k.empty("jet_fighter")
    B = Body([(8.20, 0.0, 1.58, 1.58, 1.58, 2, 2), (8.17, 0.055, 1.635, 1.525, 1.58, 2, 2), (7.95, 0.15, 1.73, 1.43, 1.58, 2, 2), (7.45, 0.27, 1.86, 1.32, 1.59, 2.1, 2.1), (6.80, 0.37, 2.00, 1.24, 1.62, 2.2, 2.2), (6.10, 0.45, 2.13, 1.18, 1.66, 2.3, 2.4), (5.40, 0.505, 2.25, 1.15, 1.70, 2.4, 2.6), (4.60, 0.535, 2.35, 1.14, 1.74, 2.5, 2.7), (3.60, 0.54, 2.45, 1.15, 1.80, 2.5, 2.7),
              (2.40, 0.52, 2.52, 1.22, 1.86, 2.5, 2.6), (1.00, 0.48, 2.54, 1.36, 1.90, 2.5, 2.5), (-0.80, 0.42, 2.50, 1.48, 1.92, 2.4, 2.4), (-2.60, 0.36, 2.38, 1.54, 1.90, 2.3, 2.3), (-4.20, 0.30, 2.20, 1.58, 1.88, 2.2, 2.2), (-5.40, 0.22, 2.05, 1.66, 1.86, 2.2, 2.2), (-6.05, 0.16, 1.98, 1.74, 1.86, 2.2, 2.2)])
    ys = (8.14, 8.05, 7.85, 7.6, 6.95, 5.7, 3.8); H = Hull(B, 30, seg=30, ys=ys); U = B.solid(0, n=30, seg=30, ys=ys); S = H.sk
    tub(H, [(-0.26, 5.66), (-0.38, 5.25), (-0.41, 3.82), (0.41, 3.82), (0.38, 5.25), (0.26, 5.66)], 1.38, "plaster_c"); H.build(); tint(H.ob, lambda c: c.y > 6.95, "paint_light")
    G = Body([(6.04, 0.0, 2.15, 2.06, 2.10, 2, 2), (5.98, 0.17, 2.27, 1.9, 2.05, 2.1, 2), (5.72, 0.32, 2.50, 1.85, 2.03, 2.2, 2), (5.34, 0.425, 2.71, 1.85, 2.05, 2.3, 2), (4.90, 0.475, 2.85, 1.9, 2.09, 2.4, 2), (4.44, 0.49, 2.90, 1.9, 2.12, 2.4, 2), (3.90, 0.47, 2.88, 1.95, 2.15, 2.4, 2), (3.45, 0.425, 2.79, 1.95, 2.17, 2.4, 2), (3.20, 0.39, 2.71, 1.95, 2.17, 2.4, 2)], 30)
    canopy(H, G, U, [(5.30, 0.05, 0.10), (3.72, 0.05, 0.0)])
    D = Body([(3.22, 0.38, 2.70, 1.95, 2.17, 2.4, 2), (2.40, 0.33, 2.64, 1.95, 2.17, 2.4, 2), (1.00, 0.27, 2.62, 1.95, 2.2, 2.4, 2), (-1.00, 0.20, 2.56, 1.95, 2.2, 2.3, 2), (-3.00, 0.11, 2.42, 1.95, 2.1, 2.2, 2), (-4.40, 0.0, 2.20, 2.0, 2.1, 2, 2)], 24); H.add(saddle(D.solid(n=11, seg=20), B), D.ring(1.90, 0.016, 5, 175), D.patch(1.70, 0.40, 60, 120, 0.010), D.patch(-0.20, -1.40, 55, 125, 0.012, "paint_dark"))
    H.add(plate([(-0.38, 3.78, 1.38), (0.38, 3.78, 1.38), (0.42, 3.24, 2.15), (0.30, 3.24, 2.52), (0.14, 3.24, 2.67), (-0.14, 3.24, 2.67), (-0.30, 3.24, 2.52), (-0.42, 3.24, 2.15)], 0.02, "gear_dark", toward=(0, 0, 2)))
    office(H, (0, 4.55, 1.72), 1.384, (5.30, 2.30), 0.40, True); drop(U)
    # ---- nose: pitot, search ball
    H.add(k.pipe("pitot", [(0, 8.12, 1.58), (0, 8.45, 1.58), (0, 8.92, 1.58)], [0.030, 0.020, 0.010], "metal_worn", 8), k.lathe("irst", [(0.085, -0.03), (0.085, 0.02), (0.075, 0.03)], (0.10, 6.22, 2.115), 'z', "paint_dark", 14, close=False), k.lathe("irs", [(0.075, 0.025), (0.068, 0.065), (0.042, 0.095), (0, 0.105)], (0.10, 6.22, 2.115), 'z', "lens", 14, close=False), B.ring(6.95, 0.018), B.ring(6.42, 0.014), B.ring(2.95, 0.016, 200, 340), antenna(S.bot(0, 6.3)[0], (0, 0, -1), 0.14, 0.18), lamp(S.bot(0, 2.0)[0], (0, 0, -1), "light_red", 0.04))
    for sx in (-1, 1): H.add(S.outline(rnd(rect(6.0, 6.75, 1.44, 1.86), 0.07), 'side', sx=sx), digits(S, "31", 5.35, 1.60, 0.40, "white", sx=(sx,)), *[beam(B.pt(6.55, 0 if sx > 0 else 180)-V((sx*0.01, 0, 0)), B.pt(6.55, 0 if sx > 0 else 180)+V((sx*0.12, 0.05, 0)), 0.05, 0.012, "metal_dark", (0, 0, 1), 0.0)])
    # ---- blended wing with leading edge extension
    W = Wing([(0.36, 4.86, 7.46, 1.99, 0.040), (0.62, 3.98, 6.58, 1.99, 0.040), (1.02, 2.56, 5.16, 1.985, 0.050), (1.34, 1.52, 4.14, 1.98, 0.056), (5.02, -1.82, 1.24, 1.95, 0.046), (5.14, -1.98, 1.02, 1.95, 0.02)], camber=0.008, n=10)
    fu, au = (1.62, 3.33), (3.35, 4.78); cf, ca = 0.77, 0.75; wp = [W.piece(0.45, fu[0]), W.piece(0.36, 0.45, 0.17, 1), W.piece(fu[0], au[0]-0.01, 0, cf), W.piece(au[0]-0.01, au[1], 0, ca), W.piece(au[1], 5.14), W.seam((1.45, 0.13), (4.9, 0.13)), W.seam((1.45, 0.13), (4.9, 0.13), False), W.seam((1.50, 0.02), (1.50, 0.98)), W.seam((3.34, 0.13), (3.34, 0.76)), W.seam((0.95, 0.42), (0.95, 0.95))]
    # louvred upper intakes on the leading edge extension
    for i in range(4): wp.append(W.seam((0.80, 0.20+0.032*i), (1.12, 0.20+0.032*i-0.02), True, 0.05, 0.004, "black", 2))
    tr = lambda: trunk([(-4.80, 0.92, 0.445, 1.27, 2.16, 0.42), (-4.10, 0.92, 0.48, 1.21, 2.19, 0.44), (-3.00, 0.92, 0.495, 1.12, 2.19, 0.34), (-1.60, 0.92, 0.485, 1.00, 2.12, 0.22), (0.0, 0.92, 0.445, 0.95, 2.03, 0.12), (1.50, 0.92, 0.405, 0.95, 1.96, 0.07), (2.20, 0.92, 0.375, 0.98, 1.92, 0.05), (2.55, 0.92, 0.35, 1.01, 1.90, 0.04, 0.45)], 1.25, 0.028, n=4)
    t1 = tr(); tS = Surf(t1); wp += [t1, k.loft("bm", [[(1.47+a*w, y, z+b*h) for a, b in ((cos(2*pi*i/12), sin(2*pi*i/12)) for i in range(12))] for y, w, h, z in ((-1.30, 0.03, 0.03, 1.99), (-1.70, 0.10, 0.09, 1.985), (-2.70, 0.165, 0.165, 1.965), (-4.30, 0.17, 0.155, 1.95), (-5.40, 0.13, 0.11, 1.93), (-5.80, 0.05, 0.05, 1.92))], "paint")]
    wp += [tS.outline(rnd(rect(-0.30, 1.05, 1.10, 1.62), 0.08), 'side'), tS.outline(rnd(rect(-2.70, -1.00, 1.24, 1.76), 0.10), 'side'), k.lathe("cl", [(0.445, -4.76), (0.475, -4.80), (0.47, -4.98), (0.44, -5.02)], (0.92, 0, 1.715), 'y', "metal_dark", 22, close=False), nozzle(0.435, 0.355, 0.80, (0.92, -5.62, 1.715), depth=0.85, seg=22), lamp((1.47, -5.82, 1.92), (0, -1, 0), "light_white", 0.025)]
    for i in range(11): a = 2*pi*i/11; wp.append(beam((0.92+cos(a)*0.437, -5.02, 1.715+sin(a)*0.437), (0.92+cos(a)*0.360, -5.60, 1.715+sin(a)*0.360), 0.018, 0.012, "metal_dark", (cos(a), 0, sin(a)), 0.0))
    F = Wing([(1.98, -1.50, 3.62, 1.455, 0.042), (2.38, -2.40, 2.74, 1.50, 0.055), (3.96, -4.06, 1.44, 1.665, 0.055), (4.18, -4.32, 1.08, 1.69, 0.045), (4.24, -4.46, 0.84, 1.695, 0.02)], vertical=True, camber=0, n=8); wp += [F.piece(1.98, 2.46), F.piece(2.46, 3.80, 0, 0.72), tint(F.piece(3.80, 4.24), lambda c: c.z > 3.95, "paint_dark"), F.seam((2.46, 0.14), (3.8, 0.14)), F.seam((2.46, 0.14), (3.8, 0.14), False), lamp((1.69, -5.42, 4.12), (0, -1, 0), "light_white", 0.022)]
    # fin root strakes with flare dispensers, more panel lines
    zt = lambda y: W.top(1.455, (1.416-y)/4.05).z; up = [(y, zt(y)+h) for y, h in ((0.46, 0.0), (0.16, 0.10), (-0.70, 0.125), (-1.62, 0.15), (-2.20, 0.16))]
    wp.append(solid([(0.46, 1.98)]+up+[(-2.20, 1.98)], 0.20, 1.455, 'yz', "paint", 0.025))
    for i in range(11):
        y = 0.02-0.135*i; f = (y+0.70)/0.86 if y > -0.70 else (y+0.70)/0.92; z = lerp(up[2][1], up[1][1], f) if y > -0.70 else lerp(up[2][1], up[3][1], -f)
        wp += [k.box("cm", (0.062, 0.105, 0.016), (1.455+dx*0.038, y, z), "black" if i % 3 else "metal_dark", 0, 1) for dx in (-1, 1)]
    wp += [W.seam((1.55, 0.44), (4.7, 0.44)), W.seam((2.35, 0.13), (2.35, 0.76)), W.seam((4.10, 0.13), (4.10, 0.74)), W.seam((2.80, 0.13), (2.80, 0.76), False), W.seam((3.34, 0.13), (3.34, 0.76), False), W.seam((1.55, 0.44), (4.7, 0.44), False), tS.outline(rnd(rect(0.64, 1.24, -4.45, -3.00), 0.08), 'top'), tS.outline(rnd(rect(0.70, 1.20, -1.10, 0.20), 0.10), 'bot'), tS.outline(rnd(rect(0.70, 1.20, -4.20, -2.20), 0.10), 'bot')]
    wp += [*[on(k.box("mir", (a, b, 0.010), (0, 0, 0), m, 0.004, 1), V((0.315, 5.225, 2.645))+V((-0.45, -0.88, -0.10))*d, (-0.45, -0.88, -0.10)) for a, b, m, d in ((0.056, 0.036, "chrome", 0.004), (0.066, 0.046, "polymer_black", 0.0))]]
    H.add(*[antenna(S.top(x, 6.66)[0], (0, 0, 1), 0.085, 0.05) for x in (-0.05, 0.0, 0.05)], S.outline(rnd(rect(-0.15, 0.15, -5.75, -4.75), 0.05), 'top'), S.outline(rnd(rect(-0.22, 0.22, 6.05, 6.38), 0.05), 'bot'), B.ring(4.92, 0.014, 200, 340), B.ring(3.70, 0.014, 185, 355), B.ring(1.40, 0.016, 200, 340), tint(B.solid(0.004, -5.86, -6.06, n=3), lambda c: True, "metal_dark"))
    # centreline tank between the engine trunks
    H.add(k.lathe("tank", [(0, 1.72), (0.075, 1.62), (0.165, 1.36), (0.245, 0.92), (0.285, 0.40), (0.295, -0.20), (0.295, -1.30), (0.27, -1.90), (0.20, -2.45), (0.10, -2.90), (0.03, -3.08), (0, -3.10)], (0, 0, 1.06), 'y', "paint", 20, close=False), *[k.lathe("tr", [(0.2965, y-0.008), (0.2995, y-0.008), (0.2995, y+0.008), (0.2965, y+0.008)], (0, 0, 1.06), 'y', "paint_dark", 20, close=False) for y in (-0.20, -1.28)], solid([(0.55, 1.30), (0.35, 1.62), (-1.95, 1.66), (-2.10, 1.28)], 0.09, 0, 'yz', "paint", 0.02), *[plate([(sx*0.18, -2.42, 1.06), (sx*0.44, -2.78, 1.06), (sx*0.44, -3.02, 1.06), (sx*0.09, -2.94, 1.06)], 0.016, "paint", toward=(0, 0, 9)) for sx in (-1, 1)])
    H.sym(wp); H.add(*[lamp(W.p(5.10, 0.30)*1+V((-10.24 if sx < 0 else 0.02, 0, 0)), (sx, 0.2, 0), "green" if sx > 0 else "light_red", 0.028) for sx in (-1, 1)])
    H.add(k.tube("mz", 0.040, 0.020, 0.34, (-0.66, 3.80, 1.995), 'y', "metal_dark", 12), k.ellipsoid("blis", (0.085, 0.55, 0.075), (-0.66, 3.42, 1.995), "paint", 12, 8), k.box("gas", (0.012, 0.50, 0.09), (-0.555, 4.10, 1.98), "metal_worn", 0, 1))
    node(H.panes, "glass", R); hull = node(H.parts, "hull", R)
    for nm, w, a, b, c in (("flap", W, *fu, cf), ("aileron", W, *au, ca), ("rudder", F, 2.46, 3.80, 0.72)):
        o = w.flap(nm+"_r", a, b, c, 0.007); L_ = o.location.copy(); m = k.mirror(o); k.join([m], nm+"_l", (-L_.x, L_.y, L_.z), R); k.attach(o, R)
    T_ = Wing([(1.60, -3.72, 2.36, 1.945, 0.050), (3.55, -5.62, 1.12, 1.92, 0.046), (3.64, -5.76, 0.90, 1.92, 0.02)], camber=0); sr = [T_.piece(1.60, 3.64), T_.seam((1.7, 0.80), (3.5, 0.76)), T_.seam((1.7, 0.18), (3.5, 0.18))]; sl = [k.mirror(o) for o in sr]; node(sr, "elevator_r", R, (1.75, -4.98, 1.94)); node(sl, "elevator_l", R, (-1.75, -4.98, 1.94))
    # ---- undercarriage: every leg fits folded forwards or aft
    leg(R, "gear_front", (0, 3.05, 1.36), (0, 3.18, 0.27), 0.27, 0.13, twin=0.125, brace=(0, 3.45, 1.20), light=True, seg=14, door=merge([k.box("dr", (0.02, 0.55, 0.30), (sx*0.17, 3.02, 1.02), "paint", 0.006, 1) for sx in (-1, 1)]+[k.box("mud", (0.40, 0.03, 0.16), (0, 2.86, 0.24), "metal_dark", 0.008, 1, rot=(-18, 0, 0))]))
    for sx, n in ((-1, "l"), (1, "r")): leg(R, f"gear_{n}", (sx*1.04, -0.38, 1.58), (sx*1.22, -0.55, 0.37), 0.37, 0.22, side=sx, off=-sx*0.18, brace=(sx*0.96, 0.10, 1.28), seg=18, thick=0.062, door=k.box("dr", (0.02, 0.60, 0.42), (sx*1.35, -0.42, 0.98), "paint", 0.008, 1))
    # ---- missiles
    pw = []; mi = 1
    for x, dz in ((2.30, 0.20), (3.35, 0.18)):
        zb = 1.90; y0 = W.q(x)[0]-0.15; pw += [pylon(x, zb+0.03, zb-dz, y0, y0-1.35, 0.08), k.box("rail", (0.07, 1.95, 0.07), (x, y0-0.55, zb-dz-0.03), "metal_worn", 0.012, 1)]
        for sx in (-1, 1): q = missile("aam"); L_ = (sx*x, y0-0.45, zb-dz-0.145); q.location = V(L_); k.join([q], f"missile_{mi}", L_, R); mi += 1
    k.join([hull]+mirrored(pw), "hull", (0, 0, 0), R)
    for i_, x in enumerate((-3.35, -2.30, 2.30, 3.35)): mk(R, f"pylon_{i_+1}", (x, W.q(abs(x))[0]-0.70, 1.70))
    # ---- markers
    mk(R, "seat_pilot", (0, 4.55, 1.72)); mk(R, "muzzle_cannon", (-0.66, 4.00, 1.995))
    for n, q in {"exit_l": (-1.8, 4.9, 0), "exit_r": (1.8, 4.9, 0), "engine_1": (-0.92, -5.64, 1.715), "engine_2": (0.92, -5.64, 1.715), "exhaust_1": (-0.92, -5.64, 1.715), "exhaust_2": (0.92, -5.64, 1.715), "engine": (0, -3.2, 1.75), "fuel": (0, 0.6, 1.95), "ammo": (-0.4, 2.9, 1.8), "contact_f": (0, 3.18, 0), "contact_l": (-1.22, -0.55, 0), "contact_r": (1.22, -0.55, 0),
                 "light_head_l": (-0.05, 3.25, 0.90), "light_head_r": (0.05, 3.25, 0.90), "light_tail_l": (-1.47, -5.86, 1.92), "light_tail_r": (1.47, -5.86, 1.92)}.items(): mk(R, n, q)
    col(R, 1, csec(8.1, -0.12, 0.12, 1.46, 1.70)+csec(5.9, -0.46, 0.46, 1.16, 2.18)+csec(4.7, -0.52, 0.52, 1.14, 2.90)); col(R, 2, csec(4.7, -0.54, 0.54, 1.14, 2.90)+csec(3.4, -0.54, 0.54, 1.15, 2.78)+csec(-4.8, -0.36, 0.36, 1.56, 2.20)); col(R, 3, csec(2.6, -1.28, 1.28, 0.99, 1.95)+csec(-1.6, -1.41, 1.41, 0.98, 2.13)+csec(-5.5, -1.32, 1.32, 1.30, 2.16))
    col(R, 4, [(sx*x, y, z) for sx in (-1, 1) for x, a, b in ((0.45, 4.5, -2.6), (1.34, 1.5, -2.6), (5.12, -1.95, -3.0)) for y in (a, b) for z in (1.90, 2.05)]); [col(R, 5+i, [(sx*x, y, z) for a, b, y, z in ((1.36, 1.56, -1.75, 2.0), (1.36, 1.60, -5.35, 1.95), (1.60, 1.75, -4.25, 4.24), (1.60, 1.75, -5.45, 4.24)) for x in (a, b)]) for i, sx in enumerate((-1, 1))]; col(R, 7, [(sx*x, y, z) for sx in (-1, 1) for x, a, b in ((1.5, -3.8, -6.0), (3.62, -5.75, -6.7)) for y in (a, b) for z in (1.87, 1.99)])
    finish("jet_fighter", R, ["glass", "seat_pilot", "engine_1", "engine_2", "muzzle_cannon"]+[f"missile_{i}" for i in range(1, 5)]+[f"pylon_{i}" for i in range(1, 5)], ["gear_front", "gear_l", "gear_r"]+[f"{n}_{q}" for n in ("aileron", "flap", "elevator", "rudder") for q in "lr"], 0.8, ("seat_pilot",))

# =============================================================== 9. civil light aeroplane
def control_yoke(x, y, z, L=0.22):
    """Aeroplane control wheel L in front of the panel at (x, y, z)."""
    o = [k.box("hb", (0.09, 0.03, 0.05), (x, y-L, z), "polymer_black", 0.010, 1)]
    for sx in (-1, 1): o.append(k.pipe("hn", [(x+sx*0.03, y-L, z), (x+sx*0.12, y-L-0.005, z-0.005), (x+sx*0.145, y-L-0.01, z+0.035), (x+sx*0.140, y-L-0.01, z+0.10)], 0.013, "polymer_black", 8))
    return merge(o, "yk")

@model
def plane_light():
    k.reset(); R = k.empty("plane_light"); C = "paint_light"
    B = Body([(2.34, 0.31, 1.40, 0.94, 1.18, 3.2, 3.2), (2.28, 0.375, 1.46, 0.87, 1.18, 3.2, 3.2), (2.00, 0.47, 1.51, 0.80, 1.17, 3.3, 3.4), (1.55, 0.55, 1.55, 0.75, 1.15, 3.5, 3.8), (1.32, 0.60, 1.585, 0.735, 1.15, 3.6, 4.2), (1.18, 0.635, 1.70, 0.73, 1.17, 3.6, 4.4), (0.92, 0.68, 1.97, 0.73, 1.22, 3.8, 4.8), (0.68, 0.71, 2.19, 0.73, 1.27, 4.2, 5.0), (0.52, 0.725, 2.265, 0.73, 1.30, 4.5, 5.0),
              (0.0, 0.73, 2.275, 0.73, 1.30, 4.6, 5.0), (-0.90, 0.67, 2.255, 0.75, 1.30, 4.3, 4.6), (-1.35, 0.58, 2.10, 0.79, 1.30, 3.6, 4.0), (-1.75, 0.50, 1.91, 0.84, 1.31, 3.1, 3.4), (-2.30, 0.41, 1.77, 0.92, 1.32, 2.8, 3.0), (-3.60, 0.27, 1.62, 1.07, 1.35, 2.4, 2.5), (-4.80, 0.15, 1.52, 1.20, 1.37, 2.2, 2.2), (-5.50, 0.08, 1.46, 1.29, 1.375, 2, 2), (-5.62, 0.0, 1.375, 1.375, 1.375, 2, 2)])
    H = Hull(B, 32, C, seg=30, ys=(1.34, 0.6, -0.3, -1.0)); H.hollow(0.035, 1.34, -1.52, 0.80, "plaster", "gear_dark", n=14, seg=26)
    H.window(slab("w", rnd([(-0.56, 1.655), (0.56, 1.655), (0.60, 1.86), (0.56, 2.08), (0.46, 2.17), (-0.46, 2.17), (-0.56, 2.08), (-0.60, 1.86)], 0.05), 0.60, 3, 'xz'), trim=0.040)
    H.window(slab("w", rnd([(1.02, 1.55), (0.62, 2.03), (0.54, 2.09), (-0.14, 2.10), (-0.14, 1.53), (1.00, 1.53)], 0.06), -2, 2), slab("w", rnd([(-0.24, 1.56), (-0.24, 2.10), (-0.92, 2.06), (-1.12, 1.80), (-1.12, 1.56)], 0.07), -2, 2), slab("w", rnd([(-0.38, 1.90), (0.38, 1.90), (0.34, 2.10), (-0.34, 2.10)], 0.06), -3, -1.05, 'xz'), trim=0.036); H.build(); S = H.sk
    stripe(H.ob, B, ((2.30, 1.06), (-5.40, 1.31)), ((2.30, 1.33), (-5.40, 1.445)), 2.24, -5.40, "paint"); H.add(*[S.outline([(2.20, 1.015), (-0.9, 1.115), (-4.6, 1.235)], "side", False, 0.026, 0.0025, "paint_dark", sx=sx) for sx in (-1, 1)], *digits(S, "B-10B", -2.55, 1.312, 0.125, "white", dy=0.0148))
    # ---- cowling, exhaust, propeller hub
    for sx in (-1, 1):
        H.add(solid(rnd(rect(*sorted((sx*0.13, sx*0.30)), 1.14, 1.32), 0.05), 0.04, 2.332, 'xz', "black", 0.0), band([(sx*(0.215+a*0.095), 2.352, 1.23+b*0.10) for a, b in ((cos(2*pi*i/14), sin(2*pi*i/14)) for i in range(14))], [(0, 1, 0)]*14, 0.022, 0.012, "metal_worn", True), S.outline(rnd([(1.42, 1.00), (2.20, 1.02), (2.20, 1.36), (1.42, 1.44)], 0.06), 'side', sx=sx), S.outline(rnd([(1.02, 0.82), (-0.14, 0.82), (-0.19, 2.13), (0.52, 2.13), (1.02, 1.62)], 0.06), 'side', sx=sx, w=0.018))
        p, n = S.side(-0.04, 1.42, sx); H.add(handle(p+V((0, 0.0, 0)), p+V((0, 0.13, 0)), n, 0.035, material="metal"), k.box("stp", (0.12, 0.18, 0.02), (sx*0.80, 0.42, 0.56), "metal_dark", 0.005, 1), rod((sx*0.62, 0.40, 0.76), (sx*0.80, 0.42, 0.57), 0.013, "metal_dark", 6))
        for y, z in ((1.06, 1.05), (1.06, 1.45)): H.add(on(k.box("hg", (0.03, 0.07, 0.02), (0, 0, 0.008), "metal_worn", 0.004, 1), *S.side(y, z, sx)))
    H.add(k.box("carb", (0.26, 0.12, 0.09), (0, 2.27, 0.93), "black", 0.015, 1), k.tube("exh", 0.035, 0.026, 0.34, (0.20, 1.62, 0.72), 'y', "metal_worn", 10, rot=(-28, 0, 0)), B.ring(1.36, 0.016), lamp((0, 2.342, 1.03), (0, 1, 0), "light_white", 0.055), S.outline(rnd(rect(-0.16, 0.16, 1.62, 1.95), 0.04), 'top'))
    # ---- wings
    W = Wing([(0.0, 0.80, 1.63, 2.375, 0.115), (0.75, 0.80, 1.63, 2.378, 0.12), (2.90, 0.80, 1.63, 2.44, 0.12), (5.30, 0.62, 1.16, 2.51, 0.115), (5.44, 0.54, 1.00, 2.505, 0.08), (5.50, 0.44, 0.80, 2.48, 0.03)], camber=0.028, n=9)
    fu, au = (0.80, 2.87), (2.89, 5.08); cf, ca = 0.72, 0.76; wp = [W.piece(0.0, fu[0], material=C), W.piece(fu[0], au[0]-0.01, 0, cf, material=C), W.piece(au[0]-0.01, au[1], 0, ca, material=C), W.piece(au[1], 5.50, material="paint"), W.seam((0.8, 0.10), (5.05, 0.10)), W.seam((2.88, 0.02), (2.88, 0.72)), cap(W.top(1.15, 0.30), (0, 0, 1), 0.055)]
    wp += [fair((0.66, 0.02, 0.86), (2.74, 0.24, 2.36), 0.15, 0.052, C), k.ellipsoid("cuff", (0.10, 0.13, 0.05), (2.72, 0.24, 2.345), C, 12, 8), k.ellipsoid("cuff", (0.06, 0.12, 0.09), (0.685, 0.02, 0.875), C, 12, 8)]
    H.sym(wp); H.add(*[lamp((sx*5.49, 0.30, 2.49), (sx, 0.3, 0), "green" if sx > 0 else "light_red", 0.026) for sx in (-1, 1)], k.pipe("pit", [(-2.35, 0.30, 2.34), (-2.35, 0.34, 2.24), (-2.35, 0.58, 2.24)], 0.011, "metal", 6))
    # ---- tail
    F = Wing([(1.36, -3.20, 2.42, 0, 0.035), (1.60, -3.90, 1.72, 0, 0.055), (1.78, -4.42, 1.22, 0, 0.09), (2.62, -5.00, 0.80, 0, 0.09), (2.70, -5.08, 0.66, 0, 0.06), (2.73, -5.16, 0.50, 0, 0.03)], vertical=True, camber=0, n=8); H.add(F.piece(1.36, 1.62, material=C), F.piece(1.62, 2.58, 0, 0.62, material="paint"), F.piece(2.58, 2.73, material="paint"), lamp((0, -5.42, 2.725), (0, 0, 1), "light_red", 0.032), whip((0, -0.9, 2.44), (0, -0.4, 1), 0.42), whip((0.0, -1.25, 2.12), (0, -0.5, 1), 0.30))
    T_ = Wing([(0.0, -4.52, 1.12, 1.43, 0.09), (0.12, -4.52, 1.12, 1.43, 0.09), (1.62, -4.74, 0.76, 1.43, 0.09), (1.70, -4.82, 0.58, 1.43, 0.04)], camber=0); H.sym([T_.piece(0.0, 0.16, material=C), T_.piece(0.16, 1.58, 0, 0.58, material=C), T_.piece(1.58, 1.70, material=C)])
    H.add(k.pipe("tie", [(0, -5.36, 1.30), (0, -5.42, 1.22), (0, -5.50, 1.24)], 0.010, "metal_dark", 6), lamp((0, -5.63, 1.38), (0, -1, 0), "light_white", 0.022))
    # ---- fixed undercarriage with wheel pants
    pant = lambda x, y, z, r, q: k.loft("pant", [[(x+a*w, y+dy, z+dz+b*h) for a, b in ((cos(2*pi*i/14), sin(2*pi*i/14)) for i in range(14))] for dy, w, h, dz in ((0.36*q, 0.015, 0.015, 0.02), (0.31*q, 0.06, 0.06, 0.02), (0.16*q, 0.105, 0.105, 0.03), (-0.06*q, 0.11, 0.115, 0.035), (-0.30*q, 0.075, 0.075, 0.04), (-0.55*q, 0.015, 0.015, 0.05))], "paint")
    H.sym([k.loft("leg", [[(x+a*0.022, y+b*c0, z) for a, b in rnd(rect(-1, 1, -1, 1), 0.5, 2)] for x, y, z, c0 in ((0.40, -0.30, 0.80, 0.11), (0.74, -0.34, 0.62, 0.095), (1.04, -0.38, 0.36, 0.075), (1.13, -0.40, 0.24, 0.065))], "metal_worn"), wheel(0.205, 0.14, (1.25, -0.42, 0.205), seg=18, side=1), pant(1.25, -0.42, 0.235, 0, 1.0), k.cyl("ax", 0.022, 0.18, (1.17, -0.42, 0.205), 'x', "metal_dark", seg=8)])
    H.add(oleo((0, 1.38, 0.86), (0, 1.32, 0.40), 0.042, 0.45, C), *[beam((sx*0.10, 1.31, 0.42), (sx*0.10, 1.30, 0.20), 0.022, 0.07, "metal_worn", (0, 1, 0)) for sx in (-1, 1)], k.box("fk", (0.23, 0.10, 0.04), (0, 1.31, 0.42), "metal_worn", 0.008, 1), wheel(0.185, 0.13, (0, 1.30, 0.185), seg=16), pant(0, 1.30, 0.215, 0, 0.92))
    # ---- cabin
    H.add(floor(B, -1.48, 1.28, 0.80, 0.036, "gear_dark", 0.36), fill(B, 1.30, 1.08, 1.20, 1.605, 0.036, "polymer_black"), fill(B, 1.30, 1.02, 1.600, 1.625, 0.040, "gear_dark"), k.box("ped", (0.16, 0.42, 0.22), (0, 0.94, 0.90), "polymer_black", 0.015, 1))
    it = [('b', -0.33, -0.01, 0.50, 0.33, "paint_dark"), ('b', 0.36, -0.01, 0.44, 0.33, "paint_dark")]+[('g', x, z, 0.044) for x in (-0.45, -0.34, -0.23) for z in (0.075, -0.035)]+[('g', -0.545, 0.03, 0.028), ('g', -0.545, -0.04, 0.028)]+[('b', 0.03, 0.02, 0.17, 0.26, "metal_dark"), ('m', 0.03, 0.085, 0.15, 0.09), ('m', 0.03, -0.015, 0.15, 0.06), ('s', -0.025, -0.075, 5), ('g', 0.24, 0.075, 0.038), ('g', 0.34, 0.075, 0.038), ('g', 0.44, 0.075, 0.034), ('b', 0.36, -0.06, 0.24, 0.11, "leather"), ('s', -0.50, -0.125, 9), ('l', -0.33, 0.135, "light_red"), ('l', -0.30, 0.135, "light_amber")]
    H.add(panel(it, (0, 1.076, 1.42), 0)); [H.add(k.cyl("knob", 0.016, 0.05, (0.0+0.055*i, 1.03, 1.255), 'y', c, seg=10), rod((0.055*i, 1.03, 1.255), (0.055*i, 1.08, 1.255), 0.006, "metal", 6)) for i, c in ((0, "black"), (1, "red"), (-1, "white"))]
    for sx in (-1, 1): x = sx*0.36; H.add(seat((x, 0.33, 1.075), 0, 0.50, 0.804, "civil", "leather"), rod((x, 1.08, 1.40), (x, 0.80, 1.40), 0.012, "metal", 8), control_yoke(x, 1.08, 1.40, 0.28) if sx > 0 else None, pedals(x, 1.20, 0.804, 0.22), k.ribbon("belt", [(sx*0.64, -0.10, 1.95), (sx*0.52, -0.02, 1.62), (sx*0.40, 0.02, 1.40)], 0.045, 0.008, "gear_dark", normal=(0, 1, 0.1)))
    H.add(k.box("rb", (1.14, 0.50, 0.15), (0, -0.62, 0.980), "leather", 0.045, 2), k.box("rbb", (1.12, 0.12, 0.60), (0, -0.96, 1.40), "leather", 0.045, 2, rot=(8, 0, 0)), k.box("rbf", (1.04, 0.44, 0.11), (0, -0.60, 0.86), "metal_dark", 0.01, 1), k.box("bag", (0.46, 0.26, 0.28), (0.12, -1.22, 0.965), "canvas", 0.05, 2), k.box("bag2", (0.26, 0.22, 0.20), (-0.26, -1.21, 0.930), "blue", 0.04, 2), k.box("lite", (0.10, 0.16, 0.02), (0, -0.1, 2.225), "light_white", 0, 1), k.box("mir", (0.02, 0.012, 0.10), (0, 0.70, 2.10), "metal_dark", 0, 1))
    node(H.panes, "glass", R); node(H.parts, "hull", R)
    for nm, w, a, b, c, mt in (("flap", W, *fu, cf, C), ("aileron", W, *au, ca, C), ("elevator", T_, 0.16, 1.58, 0.58, C)):
        o = w.flap(nm+"_r", a, b, c, 0.006, material=mt); L_ = o.location.copy(); m = k.mirror(o); k.join([m], nm+"_l", (-L_.x, L_.y, L_.z), R); k.attach(o, R)
    F.flap("rudder", 1.62, 2.58, 0.62, 0.006, R, "paint"); node([control_yoke(-0.36, 1.08, 1.40, 0.28)], "steer", R, (-0.36, 0.80, 1.40))
    # ---- propeller
    b = blade(0.20, 0.965, 0.155, (40, 14), 0, 0, 0.10, "metal_dark", "yellow", 0.075, 0.06, 0.05, 0.05, lead=False, taper=0.72); p = _rot_copies(b, 2, 'Z', 24); p.data.transform(Matrix.Rotation(rad(-90), 4, 'X'))
    sp = k.lathe("spin", [(0.0, -0.045), (0.150, -0.045), (0.152, 0.02), (0.135, 0.12), (0.090, 0.21), (0.035, 0.265), (0, 0.275)], (0, 0, 0), 'y', "paint", 20, close=False); pr = merge([p, sp], "prop_1"); pr.location = V((0, 2.40, 1.175)); k.attach(pr, R)
    # ---- markers
    mk(R, "seat_pilot", (-0.36, 0.33, 1.075)); mk(R, "seat_copilot", (0.36, 0.33, 1.075)); mk(R, "seat_cargo_1", (-0.35, -0.60, 1.055)); mk(R, "seat_cargo_2", (0.35, -0.60, 1.055))
    for n, q in {"exit_l": (-1.7, 0.9, 0), "exit_r": (1.7, 0.9, 0), "engine_1": (0, 2.40, 1.175), "exhaust_1": (0.20, 1.45, 0.66), "engine": (0, 1.85, 1.15), "fuel": (0, 0.1, 2.36), "contact_f": (0, 1.30, 0), "contact_l": (-1.25, -0.42, 0), "contact_r": (1.25, -0.42, 0), "light_head_l": (-0.03, 2.40, 1.03), "light_head_r": (0.03, 2.40, 1.03), "light_tail_l": (-0.03, -5.66, 1.38), "light_tail_r": (0.03, -5.66, 1.38)}.items(): mk(R, n, q)
    col(R, 1, csec(2.35, -0.36, 0.36, 0.86, 1.44)+csec(1.32, -0.60, 0.60, 0.74, 1.60)); col(R, 2, csec(1.32, -0.62, 0.62, 0.74, 1.62)+csec(0.55, -0.72, 0.72, 0.73, 2.27)+csec(-0.95, -0.68, 0.68, 0.74, 2.27)+csec(-1.4, -0.58, 0.58, 0.78, 2.10)); col(R, 3, csec(-1.4, -0.56, 0.56, 0.80, 2.05)+csec(-5.6, -0.08, 0.08, 1.28, 1.48)); col(R, 4, [(sx*x, y, z) for sx in (-1, 1) for x, z0, z1, a, b in ((0.0, 2.28, 2.48, 0.78, -0.82), (5.45, 2.44, 2.56, 0.55, -0.5)) for y in (a, b) for z in (z0, z1)]); col(R, 5, csec(-4.5, -0.05, 0.05, 1.4, 1.9)+csec(-5.05, -0.05, 0.05, 1.4, 2.72)+csec(-5.75, -0.05, 0.05, 1.5, 2.72)); col(R, 6, csec(-4.55, -1.68, 1.68, 1.38, 1.48)+csec(-5.55, -1.68, 1.68, 1.38, 1.48))
    finish("plane_light", R, ["glass", "seat_pilot", "seat_copilot", "seat_cargo_1", "seat_cargo_2", "engine_1"], ["prop_1", "rudder", "steer"]+[f"{n}_{q}" for n in ("aileron", "flap", "elevator") for q in "lr"], 0.6, ("seat_pilot", "seat_copilot"), lo=12000)

if __name__ == "__main__":
    for n in [a for a in sys.argv[1:] if not a.startswith("-")] or MODELS:
        if n not in MODELS: raise SystemExit(f"unknown model '{n}': {', '.join(MODELS)}")
        print(f"== {n}"); MODELS[n]()
