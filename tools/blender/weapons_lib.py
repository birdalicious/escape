"""Shared helpers for the weapon scripts (weapons_*.py), on top of kit.py.

While modelling a gun every number is in MILLIMETRES, bore axis at x = 0 / z = 0, y = 0 at the pistol grip.
begin(name, bore) says how far the bore sits above the grip centre, i.e. above the model origin.
Shapes register themselves in the current mesh node (part("mag", pivot) switches node); pass reg=False for boolean cutters.

Differences from kit.export, done here because guns fill the player's screen:
  * edges get cheap 1-segment chamfers + face-weighted normals (flat faces stay flat, chamfers read as round edges)
  * COLOR is stored per face corner: .g (edge wear) only on chamfers and tiny parts, .r = finer AO with 0.6 mm ray offset
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import kit as k
from mathutils import Vector as V, Matrix, Euler
from mathutils.bvhtree import BVHTree

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "weapons"))
R = math.radians
SEE_THROUGH = ("lens", "glass")

class M: name = ""; bore = 0.0; groups = {}; pivots = {}; marks = {}; cur = "body"; step = 0.008; rays = 48; scale = 1.0

def begin(name, bore=0.0, step=8.0, rays=48, scale=1.0):
    """step (mm) / rays: sampling density of the buried-face test; hand-sized items want about 2.5 / 96.
    scale: how much bigger than a gun part the details are (what still counts as a chamfer in lathe profiles)."""
    k.reset(); M.scale = scale; M.name, M.bore, M.groups, M.pivots, M.marks, M.cur, M.step, M.rays = name, bore, {}, {}, {}, "body", step*0.001, rays

def part(name, pivot=None):
    """Following shapes go into mesh node `name`; pivot = its origin in mm (default: model origin)."""
    M.cur = name; M.groups.setdefault(name, [])
    if pivot is not None: M.pivots[name] = pivot

def mark(name, y, z, x=0.0, rot=(0, 0, 0)): M.marks[name] = ((x, y, z), rot)

def P(p): return V((p[0]*0.001, p[1]*0.001, (p[2]+M.bore)*0.001))

# ------------------------------------------------------------------ mesh plumbing
# edge layer "es": 1 = always smooth, 2 = always sharp, 0 = decide by angle (edges made by booleans)
# face layer "bv": 1 = chamfer, gets the worn-edge look
def _es(bm): return bm.edges.layers.int.get("es") or bm.edges.layers.int.new("es")
def _bv(bm): return bm.faces.layers.int.get("bv") or bm.faces.layers.int.new("bv")

def emit(bm, mat, reg=True, rot=None, at=(0, 0, 0), recalc=True):
    """bm in mm -> object in metres, optionally rotated (degrees XYZ) about its own origin and moved to `at` (mm)."""
    T = Matrix.Scale(0.001, 4) @ Matrix.Translation(V((at[0], at[1], at[2]+M.bore)))
    if rot: T = T @ Euler([R(a) for a in rot]).to_matrix().to_4x4()
    bm.transform(T)
    if recalc: bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("p"); bm.to_mesh(me); bm.free()
    me.materials.append(k.mat(mat or "black"))
    ob = bpy.data.objects.new("p", me); bpy.context.scene.collection.objects.link(ob)
    if os.environ.get("WTRI"):
        f = sys._getframe(1)
        while f.f_code.co_filename.endswith("weapons_lib.py"): f = f.f_back
        ob["src"] = f"{f.f_code.co_name}:{f.f_lineno}"
    if reg: M.groups.setdefault(M.cur, []).append(ob)
    return ob

def _mark_all(bm, deg=50):
    es = _es(bm); bm.normal_update()
    for e in bm.edges: e[es] = 2 if len(e.link_faces) != 2 or e.calc_face_angle(0) > R(deg) else 1

def cut(ob, *cutters, b=0.0, inner=None):
    """Boolean cutters out of ob. b = chamfer (mm) on the new convex edges, inner = material name of the cut walls."""
    if inner:
        ob.data.materials.append(k.mat(inner)); mi = len(ob.data.materials)-1
        for c in cutters:
            while len(c.data.materials) <= mi: c.data.materials.append(k.mat(inner))
            for p in c.data.polygons: p.material_index = mi
    for c in cutters:                                                       # cutter edges must not carry sharp/smooth flags over
        bm = bmesh.new(); bm.from_mesh(c.data); es = _es(bm)
        for e in bm.edges: e[es] = 1 if e[es] == 1 and e.calc_face_angle(0) < R(40) else 0
        bm.to_mesh(c.data); bm.free()
    k.cut(ob, *cutters)
    bm = bmesh.new(); bm.from_mesh(ob.data); es = _es(bm)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
    bmesh.ops.dissolve_limit(bm, angle_limit=R(0.15), verts=bm.verts, edges=bm.edges, delimit={'MATERIAL'})
    if b > 0:
        bm.normal_update()
        sel = [e for e in bm.edges if e[es] == 0 and len(e.link_faces) == 2 and e.calc_face_angle_signed(0) > R(35)]
        if sel:
            r = bmesh.ops.bevel(bm, geom=sel, offset=b*0.001, offset_type='OFFSET', segments=1, profile=0.5, affect='EDGES', clamp_overlap=True)
            bv = _bv(bm)
            for f in r["faces"]:
                f[bv] = 1
                for e in f.edges: e[es] = 1
    bm.to_mesh(ob.data); bm.free(); return ob

def keep(ob):
    """Register a shape that was built with reg=False."""
    M.groups.setdefault(M.cur, []).append(ob); return ob

def union(ob, *others):
    k.cut(ob, *others, op='UNION'); return ob

# ------------------------------------------------------------------ outlines
def rc(pts):
    """Outline with rounded corners. Points are (a, b) or (a, b, radius[, segments]). Returns [(a, b, soft)]."""
    out = []; n = len(pts)
    for i, p in enumerate(pts):
        r = p[2] if len(p) > 2 else 0
        if r is True: out.append((p[0], p[1], True)); continue              # explicit "smooth" vertex
        if not r: out.append((p[0], p[1], False)); continue
        c = V((p[0], p[1])); a = V(pts[i-1][:2])-c; b = V(pts[(i+1) % n][:2])-c; la, lb = a.length, b.length
        a.normalize(); b.normalize(); ang = math.acos(max(-1, min(1, a.dot(b)))); turn = math.pi-ang
        if turn < 0.05: out.append((p[0], p[1], True)); continue
        t = min(r*math.tan(turn/2), la*0.49, lb*0.49); rr = t/math.tan(turn/2)
        m = p[3] if len(p) > 3 else max(1, round(math.degrees(turn)/32))
        ctr = c + (a+b).normalized()*(rr/math.sin(ang/2)); s = c+a*t-ctr; e = c+b*t-ctr
        for j in range(m+1):
            q = s.lerp(e, j/m) if m == 1 else (s*math.sin((1-j/m)*turn)+e*math.sin(j/m*turn))/math.sin(turn) if abs(math.sin(turn)) > 1e-3 else s.slerp(e, j/m)
            q = q.normalized()*rr; out.append((ctr.x+q.x, ctr.y+q.y, True))
    return out

def arc(cx, cy, r, a0, a1, n, soft=True):
    """Points on an arc (degrees) for use inside outlines; True marks them as smooth."""
    return [(cx+r*math.cos(R(a0+(a1-a0)*i/n)), cy+r*math.sin(R(a0+(a1-a0)*i/n)), soft) for i in range(n+1)]

def sym(half):
    """Mirror a right-hand half outline (x >= 0, listed top to bottom) into a full closed outline."""
    left = [(-p[0],)+tuple(p[1:]) for p in reversed(half) if abs(p[0]) > 1e-6]
    return list(half)+left

def _extrude(pts, w0, w1, to3, mat, b, reg, ends=(True, True)):
    q = rc(pts); area = sum(q[i][0]*q[(i+1) % len(q)][1]-q[(i+1) % len(q)][0]*q[i][1] for i in range(len(q)))
    if area < 0: q = q[::-1]
    P2 = [V((a, c)) for a, c, _ in q]; n = len(P2); soft = [s for _, _, s in q]; w0, w1 = min(w0, w1), max(w0, w1)
    b = min(b, (w1-w0)*0.45); inset = []
    for i in range(n):
        d1 = (P2[i]-P2[i-1]).normalized(); d2 = (P2[(i+1) % n]-P2[i]).normalized()
        n1 = V((d1.y, -d1.x)); n2 = V((d2.y, -d2.x)); den = max(0.28, 1+n1.dot(n2)); inset.append(P2[i]-(n1+n2)*(b/den))
    bm = bmesh.new(); es = _es(bm); bv = _bv(bm); rows = []
    if b > 0 and ends[0]: rows.append((inset, w0))
    rows.append((P2, w0+(b if b > 0 and ends[0] else 0))); rows.append((P2, w1-(b if b > 0 and ends[1] else 0)))
    if b > 0 and ends[1]: rows.append((inset, w1))
    vs = [[bm.verts.new(to3(p.x, p.y, w)) for p in ring] for ring, w in rows]
    bm.faces.new(vs[0][::-1]); bm.faces.new(vs[-1])
    for j, (r0, r1) in enumerate(zip(vs, vs[1:])):
        rim = 1 if b > 0 and ((ends[0] and j == 0) or (ends[1] and j == len(vs)-2)) else 0
        for i in range(n): bm.faces.new((r0[i], r0[(i+1) % n], r1[(i+1) % n], r1[i]))[bv] = rim
    for j, r in enumerate(vs):
        for i in range(n):
            e = bm.edges.get((r[i], r[(i+1) % n])); e[es] = 1 if b > 0 and (ends[0] or j >= 1) and (ends[1] or j <= len(vs)-2) else 2
            if j+1 < len(vs): e = bm.edges.get((r[i], vs[j+1][i])); e[es] = 1 if soft[i] else 2
    return emit(bm, mat, reg)

def prism(pts, x0, x1=None, mat="metal_dark", b=0.8, reg=True, ends=(True, True)):
    """Side profile [(y, z[, r])] extruded in x from x0 to x1 (only x0 given: -x0..x0)."""
    if x1 is None: x0, x1 = -x0, x0
    return _extrude(pts, x0, x1, lambda a, c, w: (w, a, c), mat, b, reg, ends)

def xsec(pts, y0, y1, mat="metal_dark", b=0.8, reg=True, ends=(True, True)):
    """Front profile [(x, z[, r])] extruded along y."""
    return _extrude(pts, y0, y1, lambda a, c, w: (a, w, c), mat, b, reg, ends)

def plan(pts, z0, z1, mat="metal_dark", b=0.8, reg=True, ends=(True, True)):
    """Top profile [(x, y[, r])] extruded in z."""
    return _extrude(pts, z0, z1, lambda a, c, w: (a, c, w), mat, b, reg, ends)

def rect(w, h, r=0, x=0, z=0): return [(x-w/2, z-h/2, r), (x+w/2, z-h/2, r), (x+w/2, z+h/2, r), (x-w/2, z+h/2, r)]
def ngon(r, n, x=0, z=0, ph=0.0, soft=False): return [(x+r*math.cos(R(ph)+2*math.pi*i/n), z+r*math.sin(R(ph)+2*math.pi*i/n), soft) for i in range(n)]

# ------------------------------------------------------------------ solids
def box(size, at, mat="metal_dark", b=0.6, rot=None, taper=None, reg=True):
    """Centred box. taper = (sx, sy) scales the +z face."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = V((v.co.x*size[0], v.co.y*size[1], v.co.z*size[2]))
        if taper and v.co.z > 0: v.co.x *= taper[0]; v.co.y *= taper[1]
    b = min(b, min(size)*0.4); es = _es(bm); bv = _bv(bm)
    if b > 0:
        for f in bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, profile=0.5, affect='EDGES', clamp_overlap=True)["faces"]: f[bv] = 1
    for e in bm.edges: e[es] = 1 if b > 0 else 2
    return emit(bm, mat, reg, rot, at)

_AXM = {'x': lambda a, c, h: (h, a, c), 'y': lambda a, c, h: (a, h, c), 'z': lambda a, c, h: (a, c, h)}

def lathe(prof, mat="metal_dark", at=(0, 0), axis='y', seg=16, smooth=False, reg=True, ph=0.0, closed=None, rot=None, org=(0, 0, 0)):
    """Revolve [(radius, position along axis)]. at = the two other coordinates: axis y -> (x, z), x -> (y, z), z -> (x, y).
    Ends with r > 0 are capped unless the profile returns to its first point (hollow body). closed=True joins the last point to the
    first; closed=False leaves an open skin whose outside is on the right-hand side of the profile direction (up the outside = outwards)."""
    bm = bmesh.new(); es = _es(bm); f3 = _AXM[axis]; rings = []
    hollow = closed if closed is not None else (abs(prof[0][0]-prof[-1][0]) < 1e-6 and abs(prof[0][1]-prof[-1][1]) < 1e-6)
    pr = prof[:-1] if hollow and prof[0] == prof[-1] else prof
    for r, h in pr:
        if r <= 1e-5: rings.append([bm.verts.new(f3(at[0], at[1], h))])
        else: rings.append([bm.verts.new(f3(at[0]+r*math.cos(R(ph)+2*math.pi*i/seg), at[1]+r*math.sin(R(ph)+2*math.pi*i/seg), h)) for i in range(seg)])
    m = len(rings); pairs = [(i, (i+1) % m) for i in range(m if hollow else m-1)]; bv = _bv(bm)
    for ia, ib in pairs:
        a, c = rings[ia], rings[ib]; d = V(pr[ib])-V(pr[ia]); rim = 1 if not smooth and 0.4 < d.length < 2.6*M.scale and abs(d.x) > 0.25 and abs(d.y) > 0.25 else 0
        for i in range(seg):
            j = (i+1) % seg
            if len(a) == 1 and len(c) == 1: break
            if len(a) == 1: bm.faces.new((a[0], c[i], c[j]))
            elif len(c) == 1: bm.faces.new((a[i], a[j], c[0]))
            else: bm.faces.new((a[i], a[j], c[j], c[i]));
            if len(a) > 1 and len(c) > 1: bm.edges.get((a[i], c[i]))[es] = 1
            else:
                e = bm.edges.get((a[0], c[i])) if len(a) == 1 else bm.edges.get((a[i], c[0])); e[es] = 1
    if closed is False:
        A = V(f3(0, 0, 1)); c0 = V(f3(at[0], at[1], 0)); bm.normal_update(); per = [q for ia, ib in pairs for q in [(pr[ia], pr[ib])]*(0 if len(rings[ia]) == len(rings[ib]) == 1 else seg)]
        for f, (p0, p1) in zip(list(bm.faces), per):
            c = f.calc_center_median()-c0; c -= A*c.dot(A)
            if f.normal.dot(c.normalized()*(p1[1]-p0[1])-A*(p1[0]-p0[0])) < 0: f.normal_flip()
    elif not hollow:
        for ring in (rings[0], rings[-1]):
            if len(ring) > 1: bm.faces.new(ring)
    # ring edges: smooth on small chamfers and curved profiles, crisp where two long faces meet
    for i, ring in enumerate(rings):
        if len(ring) == 1: continue
        if hollow or 0 < i < m-1:
            p0, p1, p2 = V(pr[i-1]), V(pr[i]), V(pr[(i+1) % m]); d1, d2 = p1-p0, p2-p1
            t = abs(math.degrees(d1.angle_signed(d2))) if d1.length > 1e-6 and d2.length > 1e-6 else 0
            s = t < 52 and (smooth or t < 6 or min(d1.length, d2.length) < 2.6*M.scale)
        else: s = False
        for j in range(seg): bm.edges.get((ring[j], ring[(j+1) % seg]))[es] = 1 if s else 2
    return emit(bm, mat, reg, rot, org, recalc=closed is not False)

def cyl(r, a, b, mat="metal_dark", at=(0, 0), axis='y', seg=14, ch=0.0, r2=None, reg=True, ph=0.0, rot=None, org=(0, 0, 0)):
    """Cylinder from a to b along axis; ch = end chamfer; r2 = radius at b."""
    r2 = r if r2 is None else r2; a, b, r, r2 = (a, b, r, r2) if a <= b else (b, a, r2, r)
    pr = [(r-ch, a), (r, a+ch), (r2, b-ch), (r2-ch, b)] if ch > 0 else [(r, a), (r2, b)]
    return lathe(pr, mat, at, axis, seg, reg=reg, ph=ph, rot=rot, org=org)

def tube(ro, ri, a, b, mat="metal_dark", at=(0, 0), axis='y', seg=16, ch=0.0, reg=True, ph=0.0, rot=None, org=(0, 0, 0)):
    c = ch; pr = [(ri, a), (ro-c, a), (ro, a+c), (ro, b-c), (ro-c, b), (ri, b), (ri, a)] if c > 0 else [(ri, a), (ro, a), (ro, b), (ri, b), (ri, a)]
    return lathe(pr, mat, at, axis, seg, reg=reg, ph=ph, rot=rot, org=org)

def _ring(w, d, r, m):
    """Rounded rectangle (px, pd) with 4*(m+1) points."""
    hw, hd = w/2, d/2; r = max(0.01, min(r, hw, hd)); out = []
    if m == 0: return [(hw, hd), (-hw, hd), (-hw, -hd), (hw, -hd)]
    for cx, cy, a0 in ((hw-r, hd-r, 0), (-hw+r, hd-r, 90), (-hw+r, -hd+r, 180), (hw-r, -hd+r, 270)):
        for i in range(m+1): a = R(a0+90*i/m); out.append((cx+r*math.cos(a), cy+r*math.sin(a)))
    return out

def sweep(st, mat="polymer_black", m=2, cap=1.0, shape=None, deg=50, reg=True, x=0.0):
    """Loft of rounded rectangles along a path in the side view. Station = (y, z, ang, w, d[, r]): centre, direction of the
    depth axis in degrees from +y towards +z (0 for a vertical grip, 90 for a stock/handguard running along y), width in x,
    depth along that axis, corner radius. shape = custom unit outline [(u, v)] in -1..1 instead of the rounded rectangle."""
    def ring(s, dw=0.0):
        y, z, ang, w, d = s[:5]; r = s[5] if len(s) > 5 and s[5] is not None else min(w, d)*0.35; D = (math.cos(R(ang)), math.sin(R(ang)))
        pts = [(u*(w/2-dw), t*(d/2-dw)) for u, t in shape] if shape else _ring(w-2*dw, d-2*dw, max(0.05, r-dw), m)
        return pts, y, z, D
    def place(r, off=(0, 0)): pts, y, z, D = r; return [V((x+px, y+off[0]+pd*D[0], z+off[1]+pd*D[1])) for px, pd in pts]
    S = [ring(s) for s in st]; rows = [place(s) for s in S]
    if cap > 0:
        d0 = V((st[1][0]-st[0][0], st[1][1]-st[0][1])).normalized()*cap; d1 = V((st[-1][0]-st[-2][0], st[-1][1]-st[-2][1])).normalized()*cap
        rows = [place(ring(st[0], cap))]+[place(S[0], d0)]+rows[1:-1]+[place(S[-1], -d1)]+[place(ring(st[-1], cap))]
    bm = bmesh.new(); bv = _bv(bm); vs = [[bm.verts.new(p) for p in r] for r in rows]; n = len(vs[0])
    for j, (a, c) in enumerate(zip(vs, vs[1:])):
        for i in range(n): bm.faces.new((a[i], a[(i+1) % n], c[(i+1) % n], c[i]))[bv] = 1 if cap > 0 and j in (0, len(vs)-2) else 0
    bm.faces.new(vs[0]); bm.faces.new(vs[-1]); _mark_all(bm, deg)
    return emit(bm, mat, reg)

def loft3(rings, mat, deg=50, reg=True, caps=True):
    """Skin explicit 3D rings (mm). A one-point ring is a tip."""
    bm = bmesh.new(); vs = [[bm.verts.new(V(p)) for p in r] for r in rings]
    for a, c in zip(vs, vs[1:]):
        n = max(len(a), len(c))
        for i in range(n):
            j = (i+1) % n
            if len(a) == 1: bm.faces.new((a[0], c[j], c[i]))
            elif len(c) == 1: bm.faces.new((a[i], a[j], c[0]))
            else: bm.faces.new((a[i], a[j], c[j], c[i]))
    if caps:
        for r in (vs[0], vs[-1]):
            if len(r) > 2: bm.faces.new(r)
    _mark_all(bm, deg); return emit(bm, mat, reg)

def pipe(pts, r, mat="metal_dark", seg=8, closed=False, reg=True):
    """Round wire through 3D points (mm)."""
    pts = [V(p) for p in pts]; n = len(pts); rs = r if isinstance(r, (list, tuple)) else [r]*n; rings = []; up = V((0.13, 0.21, 0.97)); f0 = None
    for i, p in enumerate(pts):
        t = ((pts[(i+1) % n]-pts[i-1]) if closed else (pts[min(i+1, n-1)]-pts[max(i-1, 0)])).normalized()
        if abs(t.dot(up)) > 0.98: up = V((1, 0, 0)) if abs(t.x) < 0.9 else V((0, 1, 0))
        s = t.cross(up).normalized(); u = s.cross(t).normalized(); up = u
        rings.append([p+(s*math.cos(2*math.pi*j/seg)+u*math.sin(2*math.pi*j/seg))*rs[i] for j in range(seg)])
    bm = bmesh.new(); vs = [[bm.verts.new(p) for p in r] for r in rings]; m = n if closed else n-1
    for i in range(m):
        a, c = vs[i], vs[(i+1) % n]; off = 0
        if closed and i == n-1: off = min(range(seg), key=lambda o: sum((a[j].co-c[(j+o) % seg].co).length for j in range(seg)))
        for j in range(seg): bm.faces.new((a[j], a[(j+1) % seg], c[(j+1+off) % seg], c[(j+off) % seg]))
    if not closed: bm.faces.new(vs[0]); bm.faces.new(vs[-1])
    _mark_all(bm, 62); return emit(bm, mat, reg)

def curve(pts, n=4, closed=False):
    """Catmull-Rom through points of any dimension (n steps per span)."""
    Q = [V(p) for p in pts]; L = len(Q); o = []
    Q2 = [Q[-1]]+Q+[Q[0], Q[1]] if closed else [Q[0]*2-Q[1]]+Q+[Q[-1]*2-Q[-2]]
    for i in range(1, L+1 if closed else L):
        a, b, c, d = Q2[i-1:i+3]
        for j in range(n): t = j/n; o.append(0.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    return [tuple(p) for p in (o if closed else o+[Q[-1]])]

def band(path, w, t, mat="metal_dark", b=0.5, x=0.0, reg=True):
    """Flat strip of width w (in x) and thickness t following a (y, z[, r]) side-view path - trigger guards, springs, straps."""
    q = [V((a, c)) for a, c, _ in _open_rc(path)]; n = len(q); L = []; Rr = []
    for i in range(n):
        d1 = (q[i]-q[max(i-1, 0)]) if i else (q[1]-q[0]); d2 = (q[min(i+1, n-1)]-q[i]) if i < n-1 else d1
        d1 = d1.normalized(); d2 = d2.normalized(); n1 = V((-d1.y, d1.x)); n2 = V((-d2.y, d2.x)); m = (n1+n2)/max(0.4, 1+n1.dot(n2))
        L.append((q[i].x+m.x*t/2, q[i].y+m.y*t/2, 0 < i < n-1)); Rr.append((q[i].x-m.x*t/2, q[i].y-m.y*t/2, 0 < i < n-1))
    return prism(L+Rr[::-1], x-w/2, x+w/2, mat, b, reg)

def _open_rc(path):
    if len(path) < 3: return [(p[0], p[1], False) for p in path]
    r = rc([(path[0][0], path[0][1])]+list(path[1:-1])+[(path[-1][0], path[-1][1])]); return r

# ------------------------------------------------------------------ small hardware
def screw(at, axis='x', side=1, r=3.0, h=1.0, mat="metal_worn", slot=True, seg=10):
    """Screw head standing `h` proud of the point `at`, facing +axis (side=1) or -axis."""
    o = {'x': (at[1], at[2]), 'y': (at[0], at[2]), 'z': (at[0], at[1])}[axis]; p = at['xyz'.index(axis)]; s = side
    pr = [(r, p-s*1.0), (r, p+s*h*0.5), (r-h*0.5, p+s*h)]
    ob = lathe(pr, mat, o, axis, seg)
    if slot:
        d = p+s*(h+0.02); L = r*1.5; w = max(0.7, r*0.28)
        sz = {'x': (0.12, L, w), 'y': (L, 0.12, w), 'z': (w, L, 0.12)}[axis]; c = list(at); c['xyz'.index(axis)] = d; box(sz, c, "black", 0)
    return ob

def pin(y, z, hw, r=2.4, mat="metal_worn", seg=10, ch=0.4): return cyl(r, -hw, hw, mat, (y, z), 'x', seg, ch)

def rail(y0, y1, off, mat="metal_dark", side='t', u=0.0, pitch=10.0, tooth=5.4, first=None, w=21.0):
    """Picatinny rail running y0..y1; its base sits `off` mm from the bore axis on side t/b/l/r, 7.2 mm tall."""
    f = {'t': lambda a, h: (u+a, off+h), 'b': lambda a, h: (u-a, -off-h), 'l': lambda a, h: (-off-h, u+a), 'r': lambda a, h: (off+h, u-a)}[side]
    W, t = w/2, w/2-2.8; xsec([f(-t, 0), f(t, 0), f(W, 2.8), f(W, 4.2), f(-W, 4.2), f(-W, 2.8)], y0, y1, mat, 0)
    n = max(1, int((y1-y0-tooth+0.01)//pitch)+1); s = y0+((y1-y0)-(n-1)*pitch-tooth)/2 if first is None else first
    bm = bmesh.new(); es = _es(bm); floor = []
    for i in range(n):
        a = s+i*pitch; v = [bm.verts.new((f(q, h)[0], yy, f(q, h)[1])) for yy in (a, a+tooth) for q, h in ((-W, 4.2), (W, 4.2), (W-2.9, 7.2), (-W+2.9, 7.2))]
        for q in ((0, 1, 2, 3), (4, 7, 6, 5), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0), (0, 4, 5, 1)): fc = bm.faces.new([v[j] for j in q])
        floor.append(fc)
    for e in bm.edges: e[es] = 2
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bmesh.ops.delete(bm, geom=floor, context='FACES_ONLY')
    return emit(bm, mat, recalc=False)

def ring_loop(at, w, h, r=1.6, plane='xz', mat="metal_dark", rot=None, seg=6, rad=None):
    """Closed wire loop (sling swivel) w x h centred on `at` in the given plane."""
    rad = min(w, h)*0.3 if rad is None else rad; q = rc([(-w/2, -h/2, rad, 2), (w/2, -h/2, rad, 2), (w/2, h/2, rad, 2), (-w/2, h/2, rad, 2)])
    pts = [{'xz': V((a, 0, c)), 'yz': V((0, a, c)), 'xy': V((a, c, 0))}[plane] for a, c, _ in q]
    if rot: E = Euler([R(x) for x in rot]).to_matrix(); pts = [E @ p for p in pts]
    return pipe([V(at)+p for p in pts], r, mat, seg, closed=True)

# calibre: (rim r, body r, shoulder r at, case length, neck r, overall length, bullet r)
CART = {"556": (4.8, 4.75, 36, 45, 3.3, 57, 2.9), "762n": (6.0, 5.95, 40, 51, 4.4, 71, 3.95), "762s": (5.7, 5.6, 30, 39, 4.3, 56, 3.95), "545": (5.0, 5.0, 31, 40, 3.2, 57, 2.8),
        "762r": (7.2, 6.2, 39, 54, 4.4, 77, 3.95), "9": (4.95, 4.9, 19, 19, 4.8, 29.5, 4.5), "918": (4.95, 4.9, 18, 18, 4.8, 25, 4.6), "338": (7.5, 7.4, 55, 70, 4.9, 93, 4.3), "50": (10.2, 10.1, 76, 99, 7.0, 138, 6.5)}
def cart(cal, at, d=(0, 1, 0), seg=7, steel=False, bullet="copper", mat=None, lo=True):
    """Cartridge with its base at `at`, pointing along d. lo = cheap version for magazines and belts."""
    rr, rb, ls, lc, rn, L, br = CART[cal]; d = V(d).normalized(); q = V((0, 1, 0)).rotation_difference(d).to_euler(); rot = [math.degrees(a) for a in q]
    mat = mat or ("paint_dark" if steel else "brass"); o = []; n = L-lc
    if lo:
        o.append(lathe([(rr, 0), (rb*0.97, ls), (rn, ls+(lc-ls)*0.45), (rn, lc)] if ls < lc else [(rr, 0), (rn, lc)], mat, seg=seg, rot=rot, org=at))
        o.append(lathe([(br, lc-0.5), (br*0.78, lc+n*0.6), (0, L)], bullet, seg=seg, rot=rot, org=at, smooth=True)); return o
    o.append(lathe([(rr*0.7, 0), (rr, 0.5), (rr, 1.6), (rb, 2.2), (rb*0.96, ls), (rn, ls+(lc-ls)*0.45), (rn, lc)] if ls < lc else [(rr*0.7, 0), (rr, 0.5), (rn, lc)], mat, seg=seg, rot=rot, org=at, smooth=False))
    o.append(lathe([(br, lc-0.5), (br, lc+n*0.25), (br*0.72, lc+n*0.66), (0, L)], bullet, seg=seg, rot=rot, org=at, smooth=True)); return o

# ------------------------------------------------------------------ finishing
def _flag(ob):
    """Turn the es layer into sharp-edge flags (join keeps those)."""
    bm = bmesh.new(); bm.from_mesh(ob.data); es = _es(bm); bm.normal_update()
    for e in bm.edges:
        a = e.calc_face_angle(0) if len(e.link_faces) == 2 else 3
        e.smooth = (a < R(64)) if e[es] == 1 else (a < R(4)) if e[es] == 2 else (a < R(26))
    bm.edges.layers.int.remove(es); bm.to_mesh(ob.data); bm.free()

def _hidden(bm):
    """Faces buried inside the other parts of the same node: no ray from anywhere on them reaches the open air."""
    tree = BVHTree.FromBMesh(bm); d0 = _dirs(M.rays); out = []
    for f in bm.faces:
        n = f.normal
        if n.length < 0.5: out.append(f); continue
        t = n.orthogonal().normalized(); b = n.cross(t); seen = False; p = [v.co for v in f.verts]; p = p if len(p) == 4 else [p[0], p[1], p[2], p[2]]
        def steps(L): m = max(1, min(40, math.ceil(L/M.step))); return [0.03]+[(i+0.5)/m for i in range(m)]+[0.97]
        for u in steps(max((p[1]-p[0]).length, (p[2]-p[3]).length)):
            for w in steps(max((p[3]-p[0]).length, (p[2]-p[1]).length)):
                o = p[0].lerp(p[1], u).lerp(p[3].lerp(p[2], u), w)+n*0.00004
                for x, y, z in d0:
                    if tree.ray_cast(o, t*x+b*y+n*z, 3.0)[0] is None: seen = True; break
                if seen: break
            if seen: break
        if not seen: out.append(f)
    return out

def _tidy(ob):
    """Triangulate n-gons, face-weighted corner normals, per-face wear value."""
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng, quad_method='BEAUTY', ngon_method='BEAUTY')
    bad = [f for f in bm.faces if f.calc_area() < 1e-11]
    if bad: bmesh.ops.delete(bm, geom=bad, context='FACES_ONLY')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.normal_update(); bm.faces.index_update(); bm.faces.ensure_lookup_table()
    reg = [-1]*len(bm.faces); area = []; wear = []; bv = _bv(bm)
    for f in bm.faces:
        if reg[f.index] >= 0: continue
        i = len(area); reg[f.index] = i; st = [f]; A = 0.0; per = 0.0; cv = 0.0; mem = []
        while st:
            g = st.pop(); mem.append(g); A += g.calc_area()
            for e in g.edges:
                if len(e.link_faces) != 2: continue
                h = e.link_faces[0] if e.link_faces[1] is g else e.link_faces[1]
                if reg[h.index] < 0 and h.material_index == g.material_index and e.calc_face_angle(0) < R(0.6): reg[h.index] = i; st.append(h)
        for g in mem:
            for e in g.edges:
                if len(e.link_faces) == 2 and reg[e.link_faces[0].index] == reg[e.link_faces[1].index]: continue
                l = e.calc_length(); per += l; cv += l*max(0.0, e.calc_face_angle_signed(0) if len(e.link_faces) == 2 else 0.0)
        area.append(A); th = 2*A/max(per, 1e-9); wear.append(0.9 if th < 0.009*M.scale and sum(g.calc_area() for g in mem if g[bv]) > 0.5*A else 0.6 if th < 0.0009 and cv/max(per, 1e-9) > 0.5 else 0.0)
    nrm = {}
    for v in bm.verts:
        ls = list(v.link_loops); ix = {l.face: i for i, l in enumerate(ls)}; par = list(range(len(ls)))
        def find(i):
            while par[i] != i: i = par[i]
            return i
        for e in v.link_edges:
            if e.smooth and len(e.link_faces) == 2:
                a, b = ix.get(e.link_faces[0]), ix.get(e.link_faces[1])
                if a is not None and b is not None: par[find(a)] = find(b)
        acc = {}
        for i, l in enumerate(ls): r = find(i); acc[r] = acc.get(r, V((0, 0, 0)))+l.face.normal*(area[reg[l.face.index]]*l.calc_angle())
        for i, l in enumerate(ls):
            n = acc[find(i)]; nrm[l] = tuple(n.normalized() if n.length > 1e-20 else l.face.normal)
    wf = {f: wear[reg[f.index]] for f in bm.faces}
    hid = _hidden(bm); bmesh.ops.delete(bm, geom=hid, context='FACES')
    wl = [wf[f] for f in bm.faces]; nrm = [nrm[l] for f in bm.faces for l in f.loops]
    if os.environ.get("WTRI"): print(f"   {ob.name}: {len(hid)} hidden faces removed")
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    me.normals_split_custom_set(nrm); at = me.attributes.new("wear", 'FLOAT', 'FACE'); at.data.foreach_set("value", wl); ob["keep_flat"] = True

def _dirs(n):
    """Cosine-weighted directions around +z (Hammersley)."""
    out = []
    for i in range(n):
        u = (i+0.5)/n; b = 0.0; f = 0.5; j = i
        while j: b += f*(j & 1); j >>= 1; f *= 0.5
        r = math.sqrt(u); a = 2*math.pi*b; out.append((r*math.cos(a), r*math.sin(a), math.sqrt(1-u)))
    return out

def _tree(obs, skip=SEE_THROUGH):
    vs = []; fs = []
    for o in obs:
        base = len(vs); W = o.matrix_world; vs += [W @ v.co for v in o.data.vertices]; bad = {i for i, m in enumerate(o.data.materials) if m and m.name in skip}
        fs += [[base+i for i in p.vertices] for p in o.data.polygons if p.material_index not in bad]
    return BVHTree.FromPolygons(vs, fs) if fs else None

def _bake(obs, rays=24, dist=0.06, strength=0.75, ground=None):
    """Replacement for kit.bake_ao with per-corner colours (same channel meaning)."""
    bpy.context.view_layer.update(); tree = _tree(obs); dirs = _dirs(30)
    zs = [(o.matrix_world @ v.co).z for o in obs for v in o.data.vertices]; z0, z1 = min(zs), max(zs)
    for o in obs:
        me = o.data; W = o.matrix_world; N = W.to_3x3(); wl = me.attributes.get("wear"); wv = [0.0]*len(me.polygons)
        if wl: wl.data.foreach_get("value", wv)
        cn = [0.0]*(3*len(me.loops)); me.corner_normals.foreach_get("vector", cn); keys = {}
        for p in me.polygons:
            for li in p.loop_indices:
                vi = me.loops[li].vertex_index; n = cn[3*li:3*li+3]; ky = (vi, round(n[0], 2), round(n[1], 2), round(n[2], 2))
                q = keys.get(ky)
                if q is None: q = keys[ky] = [V(n), V((0, 0, 0)), []]
                d = p.center-me.vertices[vi].co; q[1] += d.normalized() if d.length > 0 else d; q[2].append((li, p.index))
        for a in [a for a in me.color_attributes]: me.color_attributes.remove(a)
        col = me.color_attributes.new("Color", 'FLOAT_COLOR', 'CORNER'); buf = [0.0]*(4*len(me.loops))
        for (vi, *_), (n, dd, ls) in keys.items():
            n = (N @ n).normalized(); co = W @ me.vertices[vi].co; dd = N @ dd; dd -= n*dd.dot(n)            # sideways only: on curved skins dd points inwards
            s = co+n*0.0006+dd*(0.0007/max(dd.length, 1.0))
            t = n.orthogonal().normalized(); b = n.cross(t); hit = 0.0
            if tree:
                for x, y, z in dirs:
                    h = tree.ray_cast(s, t*x+b*y+n*z, dist)
                    if h[0] is not None: hit += 1-h[3]/dist
            ao = 1-strength*hit/len(dirs)*1.15; hz = (co.z-z0)/max(z1-z0, 1e-6)
            for li, pi in ls: buf[4*li:4*li+4] = (max(0.0, ao), wv[pi], hz, 1.0)
        col.data.foreach_set("color", buf); me.color_attributes.active_color = col; me.color_attributes.render_color_index = me.color_attributes.find("Color")
        if wl: me.attributes.remove(me.attributes["wear"])
k.bake_ao = _bake

def check_sight(front_y, clear=2.6, tol=0.35):
    """Ray test of the iron sights from 0.25 m behind `sight`: free above the post tip, post visible below it, aperture clear."""
    bpy.context.view_layer.update(); (sx, sy, sz), _ = M.marks["sight"]; bad = []
    tree = _tree([o for o in bpy.data.objects if o.type == 'MESH'])
    def shot(dx, dz, frm=-250.0):
        h = tree.ray_cast(P((dx, sy+frm, sz+dz)), V((0, 1, 0)), 4.0); return None if h[0] is None else h[0].y*1000
    if abs(sx) > 1e-6: bad.append("sight marker is not at x = 0")
    for dz in (tol, 1.0, 2.0, 3.0):
        y = shot(0, dz)
        if y is not None: bad.append(f"line {dz:+.1f} mm above the sight line is blocked at y={y:.0f}")
    for dz in (-tol, -1.0, -2.0, -3.0):
        y = shot(0, dz)
        if y is None or abs(y-front_y) > 14: bad.append(f"line {dz:+.1f} mm should end on the front post (y={front_y:.0f}) but hits y={y}")
    for dx in (-clear, clear):
        for dz in (0.5, 2.0):
            y = shot(dx, dz)
            if y is not None and y < front_y-60: bad.append(f"sight picture blocked at x={dx:+.1f} z={dz:+.1f}: y={y:.0f}")
    for e in (-120, -200, -300):                                             # is there room for the camera?
        for d in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)):
            h = tree.ray_cast(P((0, sy+e, sz)), V(d), 0.014)
            if h[0] is not None: bad.append(f"geometry {h[3]*1000:.0f} mm from the eye at {e} mm behind the sight")
    if bad: raise SystemExit(f"[weapons] {M.name}: IRON SIGHT CHECK FAILED\n  - "+"\n  - ".join(bad))
    print(f"[weapons] {M.name}: sights ok (post at {front_y-sy:.0f} mm, line {sz:.0f} mm above bore)")

def _tally():
    """WTRI=1: where do the triangles go? Prints the most expensive shapes with the source line that made them."""
    c = {}
    for g, obs in M.groups.items():
        for o in obs:
            if o.name in bpy.data.objects: q = c.setdefault((g, o.get("src", "?")), [0, 0]); q[0] += sum(len(p.vertices)-2 for p in o.data.polygons); q[1] += 1
    for (g, l), (t, n) in sorted(c.items(), key=lambda e: -e[1][0])[:int(os.environ["WTRI"]) if int(os.environ["WTRI"]) > 1 else 26]: print(f"   {t:5d} tris  x{n:<3d} {g:7s} {l}")

GUN = ("body", "mag", "bolt", "muzzle", "eject", "grip_l", "sight", "rail", "under", "side", "stock")

def finish(required=GUN, front=None, ao=0.06, budget=9000, clear=2.6, folder=OUT):
    """Join parts, add markers, verify, export."""
    root = k.empty(M.name); pivots = []
    if os.environ.get("WTRI"): _tally()
    for name, obs in list(M.groups.items()):
        obs = [o for o in obs if o.name in bpy.data.objects]
        if not obs: continue
        for o in obs: _flag(o)
        p = M.pivots.get(name); ob = k.join(obs, name, P(p) if p else (0, 0, 0), root); _tidy(ob); pivots.append(name)
    for n, (loc, rot) in M.marks.items(): k.empty(n, P(loc), rot, root)
    if front is not None: check_sight(front, clear)
    k.check(required=required, pivots=pivots, max_tris=None if os.environ.get("WTRI") else budget)
    k.export(os.path.join(folder, M.name+".glb"), ao_dist=ao)

def run(models, argv=None):
    names = (argv if argv is not None else sys.argv[1:]) or list(models)
    for n in names:
        if n not in models: raise SystemExit(f"unknown model '{n}'. Known: {' '.join(models)}")
        models[n]()
