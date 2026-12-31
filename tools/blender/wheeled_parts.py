"""Shared parts for the wheeled vehicles and the static weapons (vehicles_wheeled.py, statics.py).

Model            node bookkeeping: add parts to named nodes, markers, collision, then done() joins, checks, bakes and exports
panel / grid     sheet metal with rounded rims, window holes and real gaps, mapped onto any surface function
wheel, seat, steering, lamps, mirrors, tools ...   secondary detail
gun_m2 / gun_dshk / gun_mk19                       crew-served guns around a trunnion, shared by vehicles and statics
Model.view / headroom / fit                        numeric sit-in checks (what the driver sees, room for the blob)
"""
import sys, os, math; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh, numpy as np
import kit as k, blob
from mathutils import Vector as V, Matrix, Euler
from mathutils.geometry import delaunay_2d_cdt
from mathutils.bvhtree import BVHTree

R = math.radians
SMOOTH = 46                      # edges sharper than this stay hard; 45 deg chamfers shade round (area weighted normals)
TAU = 2*math.pi

def flat(xs):
    out = []
    for x in xs:
        if x is None: continue
        if isinstance(x, (list, tuple)): out += flat(x)
        else: out.append(x)
    return out

def lerp(a, b, t): return a+(b-a)*t
def smooth(t): t = max(0.0, min(1.0, t)); return t*t*(3-2*t)
def interp(x, pts):
    """Piecewise linear lookup in [(x, value), ...]."""
    if x <= pts[0][0]: return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if x <= b: return lerp(va, vb, (x-a)/(b-a))
    return pts[-1][1]

# ------------------------------------------------------------------ 2D outlines
def area2(p): return sum(p[i-1][0]*p[i][1]-p[i][0]*p[i-1][1] for i in range(len(p)))/2
def ccw(p): return list(p) if area2(p) > 0 else list(reversed(p))
def clean(p, eps=1e-4):
    out = []
    for q in p:
        if not out or math.hypot(q[0]-out[-1][0], q[1]-out[-1][1]) > eps: out.append((q[0], q[1]))
    if len(out) > 1 and math.hypot(out[0][0]-out[-1][0], out[0][1]-out[-1][1]) < eps: out.pop()
    return out
def arc(cx, cy, r, a0, a1, n=8, ry=None):
    ry = r if ry is None else ry
    return [(cx+r*math.cos(R(lerp(a0, a1, i/n))), cy+ry*math.sin(R(lerp(a0, a1, i/n)))) for i in range(n+1)]
def offset(p, d):
    """Move every edge of a ccw loop inwards by d (negative = outwards), mitred."""
    if d == 0: return list(p)
    n = len(p); out = []
    for i in range(n):
        a, b, c = p[i-1], p[i], p[(i+1) % n]
        e1 = (b[0]-a[0], b[1]-a[1]); e2 = (c[0]-b[0], c[1]-b[1]); l1 = math.hypot(*e1) or 1; l2 = math.hypot(*e2) or 1
        n1 = (-e1[1]/l1, e1[0]/l1); n2 = (-e2[1]/l2, e2[0]/l2); q = max(0.2, 1+n1[0]*n2[0]+n1[1]*n2[1])
        out.append((b[0]+(n1[0]+n2[0])/q*d, b[1]+(n1[1]+n2[1])/q*d))
    return out
def fillet(p, r=0.03, n=2, only=None):
    """Round the corners of a loop. r may be a list per vertex; only = indices to round."""
    out = []; m = len(p)
    for i in range(m):
        b = p[i]; rr = r[i] if isinstance(r, (list, tuple)) else (r if only is None or i in only else 0)
        if rr <= 0: out.append(b); continue
        a, c = p[i-1], p[(i+1) % m]; la = math.hypot(a[0]-b[0], a[1]-b[1]); lc = math.hypot(c[0]-b[0], c[1]-b[1]); t = min(rr, la*0.48, lc*0.48)
        s = (b[0]+(a[0]-b[0])/la*t, b[1]+(a[1]-b[1])/la*t); e = (b[0]+(c[0]-b[0])/lc*t, b[1]+(c[1]-b[1])/lc*t)
        for j in range(n+1): u = j/n; out.append(((1-u)**2*s[0]+2*u*(1-u)*b[0]+u*u*e[0], (1-u)**2*s[1]+2*u*(1-u)*b[1]+u*u*e[1]))
    return clean(out)
def rrect(cx, cy, w, h, r=0.03, n=2): return fillet([(cx-w/2, cy-h/2), (cx+w/2, cy-h/2), (cx+w/2, cy+h/2), (cx-w/2, cy+h/2)], r, n)
def inside(q, p):
    c = False; x, y = q[0], q[1]; j = len(p)-1
    for i in range(len(p)):
        (xi, yi), (xj, yj) = p[i], p[j]
        if (yi > y) != (yj > y) and x < (xj-xi)*(y-yi)/(yj-yi)+xi: c = not c
        j = i
    return c

# ------------------------------------------------------------------ mesh builders
def mesh(name, bm, materials, parent=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in ([materials] if isinstance(materials, str) else materials): me.materials.append(k.mat(m))
    ob = bpy.data.objects.new(name, me); return k._link(ob, parent)

def side_fn(s, xf): return lambda u, v, d=0.0: V((s*(xf(u, v)-d), u, v))          # (y, z) -> outer skin at |x| = xf
def top_fn(zf): return lambda u, v, d: V((u, v, zf(u, v)-d))                   # (x, y) -> skin height
def front_fn(yf, s=1): return lambda u, v, d: V((u, yf(u, v)-s*d, v))          # (x, z) -> skin y; s=-1 for rear faces
def plane_fn(o, x, y):
    """Flat panel frame: origin o, u along x, v along y, outer face towards x cross y."""
    o, x, y = V(o), V(x).normalized(), V(y).normalized(); n = x.cross(y).normalized(); return lambda u, v, d: o+x*u+y*v-n*d

def _split(lp, us, vs):
    """Insert vertices where the cut lines cross a loop. Returns [(u, v, {line ids})]."""
    out = []; n = len(lp); lines = [(0, c) for c in us]+[(1, c) for c in vs]
    for i in range(n):
        p, q = lp[i], lp[(i+1) % n]; tags = {j for j, (ax, c) in enumerate(lines) if abs(p[ax]-c) < 2e-3}; out.append((p[0], p[1], tags)); add = []
        for j, (ax, c) in enumerate(lines):
            if (p[ax]-c)*(q[ax]-c) < 0 and abs(p[ax]-c) >= 2e-3 and abs(q[ax]-c) >= 2e-3: t = (c-p[ax])/(q[ax]-p[ax]); add.append((t, j))
        for t, j in sorted(add): out.append((lerp(p[0], q[0], t), lerp(p[1], q[1], t), {j}))
    return out

def panel(name, outline, fn, thick=0.03, r=0.01, holes=(), us=(), vs=(), material="paint", back=True, seg=1, mat_back=None):
    """Plate with rounded rim and holes. outline/holes: 2D loops (u, v); fn(u, v, depth) -> 3D. us/vs: extra cuts so it can bend."""
    loops = [(_split(clean(ccw(outline)), us, vs), 1)]+[(_split(clean(ccw(h)), us, vs), -1) for h in holes]; nl = len(us)+len(vs)
    prof = ([(0, 0)] if r <= 0 else [(r, 0), (0, r)] if seg == 1 else [(r, 0), (r*.293, r*.293), (0, r)]) + [(0, thick)]
    bm = bmesh.new(); first = []; last = []; tags = []
    for lp, sg in loops:
        rings = [[bm.verts.new((p[0], p[1], d)) for p in offset(lp, sg*i)] for i, d in prof]; n = len(lp); tags += [p[2] for p in lp]
        for a, b in zip(rings, rings[1:]):
            for i in range(n):
                j = (i+1) % n; q = (a[i], a[j], b[j], b[i]); bm.faces.new(q if sg > 0 else q[::-1])
        first.append(rings[0]); last.append(rings[-1])
    def cap(rs, flip, mi):
        allv = [v for ring in rs for v in ring]; es = []; o = 0; polys = [[(v.co.x, v.co.y) for v in ring] for ring in rs]; d = allv[0].co.z
        ok = lambda c: inside(c, polys[0]) and not any(inside(c, h) for h in polys[1:])
        for ring in rs: n = len(ring); es += [(o+i, o+(i+1) % n) for i in range(n)]; o += n
        for j in range(nl):
            ax = 1 if j < len(us) else 0; on = sorted((i for i in range(o) if j in tags[i]), key=lambda i: allv[i].co[ax])
            es += [(a, b) for a, b in zip(on, on[1:]) if (allv[a].co-allv[b].co).length > 1e-4 and ok(((allv[a].co.x+allv[b].co.x)/2, (allv[a].co.y+allv[b].co.y)/2)) and (b, a) not in es and (a, b) not in es]
        co, _, fs, ov, _, _ = delaunay_2d_cdt([V((v.co.x, v.co.y)) for v in allv], es, [], 0, 1e-6, True); vm = [allv[w[0]] if w else bm.verts.new((co[i].x, co[i].y, d)) for i, w in enumerate(ov)]
        for f in fs:
            c = (sum(co[i].x for i in f)/len(f), sum(co[i].y for i in f)/len(f))
            if not ok(c): continue
            t = [vm[i] for i in f]
            try: bm.faces.new(t[::-1] if flip else t).material_index = mi
            except ValueError: pass
    cap(first, True, 0)
    if back: cap(last, False, 1 if mat_back else 0)
    f0 = max((f for f in bm.faces if all(v.co.z < 1e-6 for v in f.verts)), key=lambda f: f.calc_area()); c = f0.calc_center_median(); want = fn(c.x, c.y, 0)-fn(c.x, c.y, max(thick, 1e-3))
    for v in [v for v in bm.verts if not v.link_faces]: bm.verts.remove(v)
    for v in bm.verts: v.co = fn(v.co.x, v.co.y, v.co.z)
    f0.normal_update()
    if f0.normal.dot(want) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update(); return mesh(name, bm, [material]+([mat_back] if mat_back else []))

def grid(name, us, vs, fn, material="paint", thick=0.0, mat_back=None):
    """Curved sheet through fn(u, v, depth); thick > 0 closes it into a shell."""
    bm = bmesh.new(); nu, nv = len(us), len(vs); L = []
    for d in ((0.0, thick) if thick > 0 else (0.0,)): L.append([[bm.verts.new(fn(u, v, d)) for v in vs] for u in us])
    A = L[0]; f0 = None
    for i in range(nu-1):
        for j in range(nv-1):
            f = bm.faces.new((A[i][j], A[i+1][j], A[i+1][j+1], A[i][j+1])); f0 = f0 or f
            if thick > 0: B = L[1]; bm.faces.new((B[i][j], B[i][j+1], B[i+1][j+1], B[i+1][j])).material_index = 1 if mat_back else 0
    if thick > 0:
        B = L[1]
        for i in range(nu-1): bm.faces.new((A[i][0], B[i][0], B[i+1][0], A[i+1][0])); bm.faces.new((A[i][-1], A[i+1][-1], B[i+1][-1], B[i][-1]))
        for j in range(nv-1): bm.faces.new((A[0][j], A[0][j+1], B[0][j+1], B[0][j])); bm.faces.new((A[-1][j], B[-1][j], B[-1][j+1], A[-1][j+1]))
    bm.normal_update(); i, j = (nu-1)//2, (nv-1)//2; um, vm = (us[0]+us[1])/2, (vs[0]+vs[1])/2
    if f0.normal.dot(fn(um, vm, 0)-fn(um, vm, max(thick, 1e-3))) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update(); return mesh(name, bm, [material]+([mat_back] if mat_back else []))

def ruled(a, b, thick=0.015, material="paint", down=(0,0,-1), mat_back=None):
    """Strip between two equally long point rows (closes the slits between screens, roofs and cowls)."""
    a = [V(p) for p in a]; b = [V(p) for p in b]; q = V(down).normalized()
    return grid("ruled", list(range(len(a))), [0, 1], lambda u, v, d: a[int(u)].lerp(b[int(u)], v)+q*d, material, thick, mat_back)

def sheet(pts, material="glass", name="pane"):
    """Single-sided polygon (glass is drawn from both sides). Give points ccw seen from outside."""
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new(V(p)) for p in pts])
    if len(pts) > 4: bmesh.ops.triangulate(bm, faces=[f])
    bm.normal_update(); return mesh(name, bm, material)

def pane(outline, fn, d=0.0, material="glass", us=(), vs=()):
    """Single layer of glass filling a 2D outline at depth d of a surface function."""
    lp = clean(ccw(outline)); bm = bmesh.new(); f = bm.faces.new([bm.verts.new((p[0], p[1], 0)) for p in lp]); bmesh.ops.triangulate(bm, faces=[f])
    for u in us: bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], dist=1e-5, plane_co=(u, 0, 0), plane_no=(1, 0, 0))
    for v in vs: bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], dist=1e-5, plane_co=(0, v, 0), plane_no=(0, 1, 0))
    for v in bm.verts: v.co = fn(v.co.x, v.co.y, d)
    bm.normal_update(); return mesh("pane", bm, material)

FINE = [False]                   # True while building guns / statics: keep chamfers on small dark parts
_DARK = ("metal_dark", "metal_worn", "black", "rubber", "polymer_black", "gear_dark")
def _plain(material, a, b):
    """Skip chamfers nobody will see: slats, pins and small dark chassis parts."""
    return a <= 0.017 and b <= 0.055 or not FINE[0] and material in _DARK and (a <= 0.055 or material == "black")
def box(size, loc=(0,0,0), material="paint", bevel=0.008, rot=(0,0,0), taper=None, seg=1):
    if _plain(material, *sorted(size)[:2]): bevel = 0
    return k.box("box", size, loc, material, bevel, seg, rot, None, taper)
def box2(x0, x1, y0, y1, z0, z1, material="paint", bevel=0.008, seg=1):
    """Box from its extents."""
    return box((abs(x1-x0), abs(y1-y0), abs(z1-z0)), ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2), material, bevel, seg=seg)
def cyl(r, length, loc=(0,0,0), axis='y', material="metal_dark", seg=14, bevel=0.0, r2=None, rot=(0,0,0)):
    if not bevel: return k.cyl("cyl", r, length, loc, axis, material, r2, seg, 0, rot)
    r2 = r if r2 is None else r2; h = length/2
    return k.lathe("cyl", [(r-bevel, -h), (r, -h+bevel), (r2, h-bevel), (r2-bevel, h)], loc, axis, material, seg, rot)
def lathe(prof, loc=(0,0,0), axis='y', material="metal_dark", seg=16, close=False, rot=(0,0,0)): return k.lathe("lathe", prof, loc, axis, material, seg, rot, None, close)

def face_to(ob, d):
    """Turn an open sheet to look along d (the kit's lathe has to guess which side of an open surface is the outside)."""
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.normal_update()
    if sum((f.normal*f.calc_area() for f in bm.faces), V((0, 0, 0))).dot(V(d)) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update(); bm.to_mesh(ob.data); bm.free(); return ob

def facet(pts, material="paint", bevel=0.012, name="plate"):
    """Convex armour body around a point cloud, coplanar faces merged, edges chamfered."""
    bm = bmesh.new(); vs = [bm.verts.new(V(p)) for p in pts]; r = bmesh.ops.convex_hull(bm, input=vs); dead = [g for g in r["geom_interior"]+r["geom_unused"] if isinstance(g, bmesh.types.BMVert) and g.is_valid]
    if dead: bmesh.ops.delete(bm, geom=list(set(dead)), context='VERTS')
    bmesh.ops.dissolve_limit(bm, angle_limit=R(0.8), verts=bm.verts[:], edges=bm.edges[:]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:]+bm.verts[:], offset=bevel, segments=1, profile=0.5, affect='EDGES', clamp_overlap=True)
    bm.normal_update(); return mesh(name, bm, material)
def sym(pts): return [(s*p[0], p[1], p[2]) for p in pts for s in (-1, 1)]

def orient(ob, loc, y=(0,1,0), z=(0,0,1)):
    """Place an object modelled around the origin so that its +Y points along y and its +Z roughly along z."""
    y = V(y).normalized(); z = V(z); x = y.cross(z)
    if x.length < 1e-4: x = y.cross(V((0, 1, 0)) if abs(y.y) < 0.9 else V((1, 0, 0)))
    x.normalize(); z = x.cross(y); ob.matrix_world = Matrix.Translation(V(loc)) @ Matrix((x, y, z)).transposed().to_4x4(); return ob

def beam(p0, p1, w, h, material="paint", up=(0,0,1), bevel=0.006, ext=0.0, taper=None):
    """Rectangular bar between two points (w across, h along `up`)."""
    p0, p1 = V(p0), V(p1); L = (p1-p0).length
    if _plain(material, min(w, h), max(w, h)): bevel = 0
    b = k.box("beam", (w, L+2*ext, h), (0,0,0), material, bevel, 1); return orient(b, (p0+p1)/2, p1-p0, up)
def rod(p0, p1, r, material="metal_dark", seg=8): return k.pipe("rod", [p0, p1], r, material, seg)
def pipe(pts, r, material="metal_dark", seg=8, closed=False): return k.pipe("pipe", pts, r, material, seg, None, True, closed)
def bend(pts, r=0.05, n=3):
    """Round the corners of a 3D polyline (for pipes)."""
    pts = [V(p) for p in pts]; out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        t = min(r, (a-b).length*0.45, (c-b).length*0.45); s = b+(a-b).normalized()*t; e = b+(c-b).normalized()*t
        for j in range(n+1): u = j/n; out.append(s*(1-u)**2+b*2*u*(1-u)+e*u*u)
    return out+[pts[-1]]
def sweep(path, prof, material="paint", caps=True, shut=True, closed=False):
    """Sweep a cross-section [(outwards, up), ...] along a horizontal polyline; outwards = left of the travel direction."""
    P = [V(p) for p in path]; n = len(P); rings = []
    for i in range(n):
        a = P[i-1] if i or closed else P[i]*2-P[i+1]; c = P[(i+1) % n] if i < n-1 or closed else P[i]*2-P[i-1]
        t1 = (P[i]-a); t2 = (c-P[i]); t1.z = t2.z = 0; t1.normalize(); t2.normalize(); n1 = V((-t1.y, t1.x, 0)); n2 = V((-t2.y, t2.x, 0)); m = (n1+n2)/max(0.35, 1+n1.dot(n2))
        rings.append([P[i]+m*u+V((0, 0, v)) for u, v in prof])
    if closed: rings.append(rings[0])
    return k.loft("sweep", rings, material, cap=caps and not closed, closed=shut)
def torus(R0, r, loc=(0,0,0), axis='y', material="polymer_black", seg=20, ring=6, a0=0, a1=360):
    full = abs(a1-a0) >= 359.9; n = seg; pts = []
    for i in range(n if full else n+1):
        a = R(lerp(a0, a1, i/n)); c, s = R0*math.cos(a), R0*math.sin(a); pts.append(V({'y': (c, 0, s), 'x': (0, c, s), 'z': (c, s, 0)}[axis])+V(loc))
    return k.pipe("torus", pts, r, material, ring, None, True, full)

def strap(r, w, loc, axis='y', material="gear_dark", seg=14):
    """Flat band round a cylinder (tank straps, tie-downs)."""
    return k.lathe("strap", [(r+0.007, -w*0.45), (r+0.007, w*0.45)], loc, axis, material, seg, close=False)

def dot(loc, r, normal=(0,1,0), material="black", seg=8, sx=1.0, lift=0.0):
    """Flat disc decal (holes, gauges). sx stretches it along its local x."""
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new((r*sx*math.cos(TAU*i/seg), 0, r*math.sin(TAU*i/seg))) for i in range(seg)][::-1]); bm.normal_update()
    if f.normal.y < 0: bmesh.ops.reverse_faces(bm, faces=[f])
    if seg > 4: bmesh.ops.triangulate(bm, faces=[f])
    o = mesh("dot", bm, material); return orient(o, V(loc)+V(normal).normalized()*lift, normal)

def studs(pts, r=0.012, h=0.008, normal=(1,0,0), material="paint", seg=6):
    """Rivet/bolt heads: open-bottomed frusta standing on `normal`."""
    n = V(normal).normalized(); a = n.cross(V((0,0,1)) if abs(n.z) < 0.9 else V((0,1,0))).normalized(); b = n.cross(a); bm = bmesh.new()
    for p in pts:
        p = V(p); lo = [bm.verts.new(p-n*0.002+(a*math.cos(TAU*i/seg)+b*math.sin(TAU*i/seg))*r) for i in range(seg)]; hi = [bm.verts.new(p+n*h+(a*math.cos(TAU*i/seg)+b*math.sin(TAU*i/seg))*r*0.72) for i in range(seg)]
        for i in range(seg): j = (i+1) % seg; bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        bm.faces.new(hi)
    bm.normal_update(); bm.faces.ensure_lookup_table()
    if bm.faces[seg].normal.dot(n) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update(); return mesh("studs", bm, material)
def line(p0, p1, n): p0, p1 = V(p0), V(p1); return [p0.lerp(p1, i/(n-1) if n > 1 else 0.5) for i in range(n)]
def ring(n, r, loc, axis='x', phase=0.0):
    out = []
    for i in range(n): a = phase+TAU*i/n; c, s = r*math.cos(a), r*math.sin(a); out.append(V(loc)+V({'x': (0, c, s), 'y': (c, 0, s), 'z': (c, s, 0)}[axis]))
    return out
def both(fn): return [fn(-1), fn(1)]

# ------------------------------------------------------------------ wheels
def _lugs(r, rb, h, n, material, skew=0.35, wide=0.46, inner=0.05):
    """Chevron tread bars wrapping over the shoulder (one mesh, open towards the tyre)."""
    bm = bmesh.new(); da = TAU/n*wide/2; t = r-rb
    for i in range(n):
        for sg in (-1, 1):
            a = TAU*(i+(0.5 if sg > 0 else 0))/n; q = []
            for x, xl, rt, lo in ((inner*h, inner*h, r, rb-0.004), (0.76*h, 0.72*h, r, rb-0.006), (1.03*h, 0.90*h, rb*0.93+t*0.35, rb*0.87)):
                aa = a+skew*(x/h)*TAU/n; q.append([bm.verts.new((sg*xx, rr*math.cos(aa+dd), rr*math.sin(aa+dd))) for xx, rr, dd in ((xl, lo, -da), (x, rt, -da*0.84), (x, rt, da*0.84), (xl, lo, da))])
            for u, w in zip(q, q[1:]):
                for j in range(3): f = (u[j], u[j+1], w[j+1], w[j]); bm.faces.new(f if sg > 0 else f[::-1])
            f = q[0]; bm.faces.new(f[::-1] if sg > 0 else f); f = q[-1]; bm.faces.new(f if sg > 0 else f[::-1])
    bm.normal_update(); bm.faces.ensure_lookup_table(); f = bm.faces[1]; c = f.calc_center_median(); c.x = 0
    if f.normal.dot(c) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update(); return mesh("lugs", bm, material)

def wheel(name, r, w, loc=(0,0,0), side=1, style="steel", tread="road", rim=0.58, paint="paint", seg=20, lugs=12):
    """Vehicle wheel (~900-1200 tris), pivot at the hub, axle along X, outer face towards side. r = radius over the tread."""
    h = w/2; rr = r*rim; s = side; t = r*0.055 if tread == "mud" else r*0.032 if tread == "at" else 0.0; rb = r-t; rs = 14 if r < 0.45 else 16
    wall = [(rr*0.98, 0.78*h), (rr+(rb-rr)*0.45, 1.0*h), (rb*0.95, 0.93*h), (rb, 0.72*h)]; mid = []
    if tread == "mud": wall = [(rr*0.98, 0.78*h), (rr+(rb-rr)*0.55, 1.0*h), (rb, 0.78*h)]
    if tread == "road":
        g = r*0.04
        for x in (0.32, -0.32): mid += [(rb, (x+0.06)*h), (rb-g, x*h), (rb, (x-0.06)*h)]
        seg += 4
    parts = [lathe(wall+mid+[(a, -b) for a, b in reversed(wall)], (0,0,0), 'x', "rubber", seg)]
    if t: parts.append(_lugs(r, rb, h, lugs, "rubber", 0.5 if tread == "mud" else 0.25, 0.44 if tread == "mud" else 0.64, 0.04))
    X = lambda pts, m, sg=rs, out=1: face_to(lathe([(a*rr, s*b*h) for a, b in pts], (0,0,0), 'x', m, sg), (s*out, 0, 0))
    lip = [(0.93, 0.74), (1.01, 0.88), (1.05, 0.80)]; hole = lambda n, rad, x, size, tilt=0.0, sx=1.0, ph=0.0, sides=6: [dot((s*x*h, rad*rr*math.cos(a), rad*rr*math.sin(a)), rr*size, (s*(1-tilt), tilt*math.cos(a), tilt*math.sin(a)), "black", sides, sx, 0.006) for a in (TAU*(i+ph)/n for i in range(n))]
    nuts = lambda n, rad, x, size, hh, sides=5: studs(ring(n, rad*rr, (s*x*h, 0, 0)), rr*size, h*hh, (s, 0, 0), "metal_dark", sides)
    if style == "steel":       # stamped car wheel with chrome cap
        parts += [X([(0.27, 0.30), (0.50, 0.40), (0.66, 0.42), (0.86, 0.20)]+lip, paint), X([(0, 0.66), (0.17, 0.62), (0.28, 0.50), (0.31, 0.30)], "chrome", 12), nuts(4, 0.42, 0.35, 0.05, 0.10)]+hole(8, 0.76, 0.32, 0.080, 0.42, 1.4)
    elif style == "mod":       # 8-hole off-road steel wheel
        parts += [X([(0.16, 0.18), (0.44, 0.22), (0.60, 0.34), (0.74, 0.30), (0.88, -0.05)]+lip, paint), cyl(rr*0.18, h*0.42, (s*0.34*h, 0, 0), 'x', "metal_dark", 10, 0.008), nuts(6, 0.32, 0.19, 0.05, 0.12)]+hole(8, 0.71, 0.29, 0.10, 0.2)
    elif style == "humvee":    # two-piece bolted rim with geared hub
        parts += [X([(0.10, 0.62), (0.22, 0.62), (0.29, 0.36), (0.56, 0.24), (0.70, 0.34), (0.86, 0.36)]+lip, paint), cyl(rr*0.125, h*0.20, (s*0.60*h, 0, 0), 'x', "metal_dark", 8), nuts(10, 0.78, 0.35, 0.05, 0.07), nuts(6, 0.41, 0.30, 0.05, 0.09)]
    elif style == "truck":     # military disc: long hub, tyre pressure line, ring of nuts, hand holes
        parts += [X([(0.0, 0.98), (0.17, 0.97), (0.22, 0.86), (0.24, 0.48), (0.37, 0.45), (0.44, 0.24), (0.80, 0.16)]+lip, paint), nuts(8, 0.31, 0.46, 0.042, 0.08, 4), beam((s*0.80*h, 0, 0), (s*0.55*h, 0, 0.72*rr), 0.03, 0.02, "metal_dark", (s, 0, 0), 0)]+hole(6, 0.64, 0.20, 0.095, 0.1, 1.0, 0.5, 7)
    elif style == "apc":       # combat wheel: convex disc, big hub, heavy bead-lock ring
        parts += [X([(0.09, 0.80), (0.20, 0.80), (0.28, 0.46), (0.52, 0.38), (0.64, 0.24), (0.82, 0.30), (0.86, 0.60)]+lip, paint), cyl(rr*0.10, h*0.12, (s*0.80*h, 0, 0), 'x', "metal_dark", 8), nuts(8, 0.40, 0.41, 0.045, 0.07), nuts(10, 0.92, 0.70, 0.032, 0.08, 4)]
    elif style == "atv":
        parts += [X([(0.18, 0.10), (0.42, 0.10), (0.56, 0.30), (0.82, 0.18)]+lip, paint), cyl(rr*0.20, h*0.30, (s*0.2*h, 0, 0), 'x', "metal_dark", 9, 0.006)]+hole(6, 0.68, 0.25, 0.10)
    parts.append(X([(0.0, -0.10), (0.34, -0.50), (0.95, -0.62), (1.05, -0.80)], "metal_dark", 10, -1))
    ob = k.join(parts, name, (0,0,0)); ob.location = V(loc); return ob

def spare(r, w, loc, rot, style="steel", tread="road", **kw):
    o = wheel("spare", r, w, (0,0,0), 1, style, tread, **kw); o.location = V(loc); o.rotation_euler = Euler([R(a) for a in rot]); return o

def arch_liner(y, z, r, x_in, x_out, side, a0=0, a1=180, n=10, material="black", pts=None):
    """Inside of a wheel well: half pipe (or the open outline pts) facing the axle plus the inner wall."""
    bm = bmesh.new(); s = side; P = pts or arc(y, z, r, a0, a1, n); n = len(P)-1
    A = [bm.verts.new((s*x_in, a, b)) for a, b in P]; B = [bm.verts.new((s*x_out, a, b)) for a, b in P]
    for i in range(n): bm.faces.new((A[i], A[i+1], B[i+1], B[i]))
    bm.normal_update(); bm.faces.ensure_lookup_table(); f = bm.faces[n//2]; c = f.calc_center_median()
    if f.normal.dot(V((c.x, y, z))-c) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    w = bm.faces.new([bm.verts.new(v.co) for v in A]); w.normal_update()
    if w.normal.x*s < 0: bmesh.ops.reverse_faces(bm, faces=[w])
    bmesh.ops.triangulate(bm, faces=[w])
    bm.normal_update()
    for f in bm.faces[:]: bm.faces.new([bm.verts.new(v.co-v.normal*0.006) for v in reversed(f.verts)])   # second skin: also closed towards the cabin and from below
    bm.normal_update(); return mesh("arch", bm, material)

# ------------------------------------------------------------------ exterior detail
def lamp(loc, r, d=(0,1,0), lens="light_white", bezel="chrome", depth=0.03, seg=14, guard=False):
    """Round lamp: bezel ring and domed lens."""
    a = lathe([(r*1.19, -depth), (r*1.20, depth*0.3), (r*1.10, depth*0.75), (r*0.98, depth*0.2)], (0,0,0), 'y', bezel, seg)
    b = face_to(lathe([(0, depth*0.75), (r*0.60, depth*0.52), (r*1.0, 0)], (0,0,0), 'y', lens, seg), (0, 1, 0)); ps = [a, b]
    if guard: ps += [beam((-r*1.15, depth*1.3, z), (r*1.15, depth*1.3, z), 0.012, 0.012, "paint_dark", bevel=0) for z in (-r*0.4, r*0.4)]+[beam((x, depth*1.4, -r*1.15), (x, depth*1.4, r*1.15), 0.012, 0.012, "paint_dark", (0,1,0), 0) for x in (-r*0.4, r*0.4)]
    return orient(k.join(ps, "lamp", (0,0,0)), loc, d)
def lamp_box(loc, w, h, d=(0,1,0), lens="light_white", bezel="metal_dark", depth=0.03, ribs=0, up=(0,0,1)):
    """Rectangular lamp with bezel."""
    small = w < 0.10; ps = [box((w+0.03, depth, h+0.03), (0, 0, 0), bezel, 0 if small else 0.006), box((w, depth*0.6, h), (0, depth*0.45, 0), lens, 0 if small else min(0.008, h*0.2))]
    ps += [box((0.006, depth*0.7, h*0.96), (w*((i+1)/(ribs+1)-0.5), depth*0.45, 0), lens, 0.002) for i in range(ribs)]
    return orient(k.join(ps, "lamp", (0,0,0)), loc, d, up)
def blackout(loc, d=(0,1,0)): return orient(k.join([box((0.09, 0.05, 0.05), (0,0,0), "paint_dark", 0.01), box((0.06, 0.02, 0.018), (0, 0.022, -0.004), "light_white", 0.003), box((0.10, 0.05, 0.012), (0, 0.02, 0.028), "paint_dark", 0.004)], "bo", (0,0,0)), loc, d)

def mirror(p0, p1, w=0.16, h=0.22, material="polymer_black", arm=0.010, yaw=0.0, stay=True):
    """Wing mirror: arm from p0 to the housing at p1; glass faces the rear."""
    p0, p1 = V(p0), V(p1); hs = [box((w, 0.045, h), (0,0,0), material, 0.012), sheet([(w*0.44, -0.0235, -h*0.44), (-w*0.44, -0.0235, -h*0.44), (-w*0.44, -0.0235, h*0.44), (w*0.44, -0.0235, h*0.44)][::-1], "chrome")]
    m = k.join(hs, "mir", (0,0,0)); m.location = p1; m.rotation_euler = Euler((0, 0, R(yaw))); out = [m, rod(p0, p1+V((0, 0.02, 0)), arm, "metal_dark", 6)]
    if stay: out.append(rod(p0+V((0, 0, -0.14)), p1+V((0, 0.02, -h*0.3)), arm, "metal_dark", 6))
    return out
def wiper(p, tip, normal, blade=0.42, lift=0.02):
    """Wiper: pivot p, arm to `tip` (blade centre), blade across the arm direction tilted a little."""
    p, tip, n = V(p), V(tip), V(normal).normalized(); d = (tip-p).normalized(); up = n*lift; b = blade/2
    return [cyl(0.014, 0.03, p+n*0.01, 'z', "metal_dark", 8), beam(p+up*0.7, tip+up*1.3, 0.012, 0.008, "black", n, 0), beam(tip-d*b*0.55+up*0.8, tip+d*b+up*0.8, 0.012, 0.018, "black", n, 0)]
def handle(loc, s, L=0.13, material="chrome", recess="black"):
    """Pull handle on a body side (s = +-1 side), along Y."""
    x, y, z = loc; return [box((0.006, L*1.12, 0.05), (x+s*0.002, y, z), recess, 0.002), box((0.018, L, 0.020), (x+s*0.022, y, z+0.006), material, 0.005)]+[box((0.03, 0.02, 0.02), (x+s*0.010, y+e*L*0.42, z+0.006), material, 0.004) for e in (-1, 1)]
def handle_t(loc, d=(1,0,0), material="metal_dark", L=0.12):
    """Rotary armoured-door lever on a boss."""
    return orient(k.join([cyl(0.028, 0.03, (0, 0.010, 0), 'y', material, 10, 0.005), box((L, 0.018, 0.026), (L*0.34, 0.030, 0), material, 0.006)], "hd", (0,0,0)), loc, d)
def hinge(loc, s, h=0.08, material="paint", axis='z', plate=0.05): x, y, z = loc; return [cyl(0.014, h, (x+s*0.012, y, z), axis, material, 8), box((0.012, plate*2, h*0.7) if axis == 'z' else (0.012, h*0.7, plate*2), (x+s*0.004, y, z), material, 0.003)]
def grab(p0, p1, out=(0,0,1), h=0.05, r=0.009, material="metal_dark", seg=6):
    """Bent grab handle standing off a surface."""
    p0, p1, o = V(p0), V(p1), V(out).normalized()*h; return pipe(bend([p0, p0+o, p1+o, p1], h*0.6, 1), r, material, min(seg, 5))
def hook(loc, d=(0,1,0), size=0.09, material="metal_dark"):
    """Tow hook with latch, opening upwards."""
    s = size; pts = [(0, -s*0.4, s*0.1), (0, s*0.3, s*0.1), (0, s*0.75, -s*0.05), (0, s*0.9, -s*0.45), (0, s*0.55, -s*0.8), (0, s*0.15, -s*0.7), (0, s*0.02, -s*0.42)]
    return orient(k.join([k.pipe("hook", pts[::-1], [s*0.10, s*0.15, s*0.18, s*0.19, s*0.18, s*0.17, s*0.17], material, 5), box((s*0.7, s*0.18, s*0.7), (0, -s*0.35, 0.0), material, 0.006)], "hook", (0,0,0)), loc, d)
def shackle(loc, d=(0,1,0), size=0.08, material="metal_dark"):
    """D-shackle through a pad eye."""
    s = size; U = pipe([(-s*0.38, 0.0, 0), (-s*0.42, s*0.4, 0), (-s*0.28, s*0.85, 0), (0, s*1.02, 0), (s*0.28, s*0.85, 0), (s*0.42, s*0.4, 0), (s*0.38, 0.0, 0)], s*0.12, material, 6)
    return orient(k.join([U, cyl(s*0.13, s*1.15, (0, s*0.05, 0), 'x', "metal_worn", 8), box((s*0.36, s*0.9, s*0.8), (0, -s*0.2, 0), "paint", 0.008)], "shk", (0,0,0)), loc, d)
def antenna(loc, h=2.2, lean=(0, -0.12), r=0.008, material="polymer_black"):
    x, y, z = loc; pts = [(x+lean[0]*t*t*h, y+lean[1]*t*t*h, z+0.16+(h-0.16)*t) for t in (0, 0.25, 0.5, 0.75, 1.0)]
    return [cyl(0.032, 0.06, (x, y, z+0.03), 'z', "metal_dark", 10, 0.006), lathe([(0.018, 0.05), (0.024, 0.08), (0.016, 0.10), (0.024, 0.12), (0.016, 0.14), (0.014, 0.17)], (x, y, z), 'z', "rubber", 8), k.pipe("whip", pts, [r, r*0.9, r*0.8, r*0.65, r*0.5], material, 5)]
def shovel(p0, p1, up=(0,0,1), clamps=True):
    """Spade lying on a surface: p0 = grip end, p1 = blade tip."""
    p0, p1, n = V(p0), V(p1), V(up).normalized(); d = (p1-p0).normalized(); L = (p1-p0).length; x = d.cross(n).normalized(); a = p0+n*0.022; b = p0+d*(L-0.27)+n*0.022
    out = [rod(a+d*0.05, b, 0.015, "wood_light", 7), rod(a-x*0.055, a+x*0.055, 0.014, "wood_light", 7), beam(a, a+d*0.09, 0.07, 0.018, "metal_dark", n, 0.004), beam(b-d*0.10, b+d*0.04, 0.034, 0.030, "metal_dark", n, 0.006)]
    bl = [(-0.10, 0.0), (-0.11, 0.12), (-0.075, 0.21), (0.0, 0.27), (0.075, 0.21), (0.11, 0.12), (0.10, 0.0)]
    out.append(panel("blade", bl, lambda u, v, dd: b+x*u+d*v+n*(0.010*(1-(u/0.11)**2)-dd-0.010), 0.008, 0.002, us=(-0.05, 0, 0.05), material="metal_dark"))
    if clamps: out += [beam(p0+d*L*t-x*0.045+n*0.02, p0+d*L*t+x*0.045+n*0.02, 0.03, 0.045, "gear_dark", n, 0.006) for t in (0.25, 0.55)]
    return out
def axe(p0, p1, up=(0,0,1), clamps=True):
    """Axe lying on a surface: p0 = butt of the handle, p1 = head."""
    p0, p1, n = V(p0), V(p1), V(up).normalized(); d = (p1-p0).normalized(); x = d.cross(n).normalized(); L = (p1-p0).length; o = p1+n*0.022
    out = [beam(p0+n*0.022, o+d*0.03, 0.036, 0.024, "wood_light", n, 0.008)]
    out.append(k.hexa("head", [o-d*0.03-x*0.04-n*0.018, o+d*0.03-x*0.04-n*0.018, o+d*0.075+x*0.13-n*0.003, o-d*0.075+x*0.13-n*0.003, o-d*0.03-x*0.04+n*0.018, o+d*0.03-x*0.04+n*0.018, o+d*0.075+x*0.13+n*0.003, o-d*0.075+x*0.13+n*0.003], "metal_worn", 0.003, 1))
    if clamps: out.append(beam(p0+d*L*0.4-x*0.04+n*0.02, p0+d*L*0.4+x*0.04+n*0.02, 0.03, 0.045, "gear_dark", n, 0.006))
    return out
def crowbar(p0, p1, up=(0,0,1)): n = V(up).normalized(); p0, p1 = V(p0)+n*0.015, V(p1)+n*0.015; d = (p1-p0).normalized(); return [rod(p0, p1, 0.012, "metal_dark", 6), rod(p1, p1+d*0.05+n*0.03, 0.013, "metal_dark", 6)]
def jerry(loc, rot=(0,0,0), material="paint_dark", rack=False):
    """Jerrycan with pressed cross and three handles; origin at its centre, 0.17 x 0.34 x 0.46."""
    ps = [k.prism("can", fillet([(-0.17, -0.22), (0.17, -0.22), (0.17, 0.15), (0.10, 0.22), (-0.17, 0.22)], 0.035, 1), 0.16, (0,0,0), 'yz', material, 0.018, 1)]
    ps += [box((0.170, 0.26, 0.030), (0, -0.005, -0.02), material, 0, (a, 0, 0)) for a in (48, -48)]
    ps += [box((0.022, 0.20, 0.022), (x, -0.05, 0.262), material, 0) for x in (-0.045, 0, 0.045)]+[box((0.12, 0.022, 0.05), (0, y, 0.238), material, 0) for y in (-0.14, 0.04)]+[cyl(0.030, 0.05, (0, 0.125, 0.215), 'y', "metal_dark", 9, rot=(35,0,0))]
    if rack: ps += [box((0.20, 0.38, 0.03), (0, 0, -0.235), "metal_dark", 0.006)]+[box((0.205, 0.03, 0.02), (0, y, z), "gear_dark", 0.004) for y in (-0.18, 0.18) for z in (-0.04,)]+[box((0.205, 0.40, 0.03), (0, 0, -0.10), "gear_dark", 0.006)]
    o = k.join(ps, "jerry", (0,0,0)); o.location = V(loc); o.rotation_euler = Euler([R(a) for a in rot]); return o
def step_iron(loc, s, w=0.30, d=0.13, h=0.0, material="metal_dark"):
    """Open step: hoop + tread. loc = centre of the tread, s = outward side."""
    x, y, z = loc; ps = [box((d, w, 0.022), (x, y, z), material, 0.005)]+[box((0.012, w*0.94, 0.008), (x+o, y, z+0.013), "metal_worn", 0) for o in (-d*0.3, 0, d*0.3)]
    if h: ps += [beam((x-s*d*0.3, y+e*w*0.45, z), (x-s*d*0.55, y+e*w*0.45, z+h), 0.02, 0.03, material, (0,1,0), 0.004) for e in (-1, 1)]
    return ps
def louvres(loc, w, h, n, d=(0,1,0), material="paint_dark", up=(0,0,1), frame=True, vertical=False, depth=0.02):
    """Grille of tilted slats in a frame on a dark backing; origin = centre of the grille plane."""
    ps = [box((w, 0.006, h), (0, -depth*0.5, 0), "black", 0)]
    for i in range(n):
        t = (i+0.5)/n-0.5; ps.append(box((w*0.98, depth, 0.008), (0, 0, t*h), material, 0.002, (28, 0, 0)) if not vertical else box((w/n*0.42, depth, h*0.98), (t*w, 0, 0), material, 0.003))
    if frame: b = 0.005 if w*h > 0.11 else 0; ps += [box((w+0.03, depth*1.1, 0.02), (0, 0, z), material, b) for z in (-h/2, h/2)]+[box((0.02, depth*1.1, h+0.02), (x, 0, 0), material, b) for x in (-w/2, w/2)]
    return orient(k.join(ps, "louvre", (0,0,0)), loc, d, up)
def number_plate(loc, d=(0,1,0), w=0.40, h=0.10): return orient(k.join([box((w, 0.010, h), (0,0,0), "black", 0.003), box((w-0.02, 0.006, h-0.02), (0, 0.005, 0), "white", 0.002)], "np", (0,0,0)), loc, d)
def reflector(loc, d, r=0.025, material="light_red"): return dot(loc, r, d, material, 10, 1, 0.004)
def crate(size, loc, material="polymer_green", rot=0, bands="paint_dark", handles=True):
    """Wooden/steel ammunition box with lid line, latches and rope handles."""
    w, d, h = size; ps = [box((w, d, h*0.76), (0, 0, h*0.38), material, 0.008), box((w+0.012, d+0.012, h*0.22), (0, 0, h*0.89), material, 0.008)]
    ps += [box((0.045, d+0.02, h*0.98), (x, 0, h*0.5), bands, 0) for x in (-w*0.32, w*0.32)]+[box((0.05, 0.016, 0.06), (x, -d/2-0.008, h*0.78), "metal_dark", 0) for x in (-w*0.18, w*0.18)]
    if handles: ps += [pipe([(s*w/2, -d*0.22, h*0.62), (s*(w/2+0.035), -d*0.16, h*0.52), (s*(w/2+0.035), d*0.16, h*0.52), (s*w/2, d*0.22, h*0.62)], 0.012, "canvas", 4) for s in (-1, 1)]
    o = k.join(ps, "crate", (0,0,0)); o.location = V(loc); o.rotation_euler = Euler((0, 0, R(rot))); return o
def extinguisher(loc, d=(0,0,1), L=0.36): return orient(k.join([k.capsule("e", 0.055, L, (0,0,0), 'y', "red", 10, 3), cyl(0.02, 0.05, (0, L*0.52, 0), 'y', "metal_dark", 8), box((0.03, 0.07, 0.015), (0.0, L*0.60, 0.02), "metal_dark", 0.003)], "ex", (0,0,0)), loc, d, (0,1,0))
def leaf_spring(y, z, x, L=1.0, sag=0.10, w=0.07, n=4, material="metal_dark"):
    """Leaf spring pack along Y hanging under the frame, centre at (x, y, z)."""
    ps = []
    for i in range(n):
        l = L*(1-0.18*i)/2; pts = [(x, y+l*t, z+sag*(abs(t)**2)*(1-0.18*i)**2-0.013*i) for t in (-1, -0.5, 0, 0.5, 1)]; ps.append(k.ribbon("leaf", pts, w, 0.011, material))
    return ps+[box((w*1.5, 0.12, 0.07), (x, y, z-0.02), material, 0.008)]
def axle(y, z, x, r=0.05, diff=0.15, material="metal_dark", dx=0.0):
    """Live axle tube with a differential housing."""
    return [cyl(r, 2*x, (0, y, z), 'x', material, 10), k.ellipsoid("diff", (diff*0.95, diff, diff*0.98), (dx, y, z), material, 9, 5), cyl(diff*0.4, diff*0.7, (dx, y+diff, z), 'y', material, 8)]

def periscope(loc, d=(0,1,0), w=0.17, h=0.10, material="paint_dark"):
    """Armoured vision block: hood with a glass face towards d."""
    return orient(k.join([k.prism("per", [(-0.055, 0), (0.050, 0), (0.030, h), (-0.045, h)], w, (0, 0, 0), 'yz', material, 0.008, 1), orient(box((w*0.80, 0.006, h*0.62), (0, 0, 0), "lens", 0), (0, 0.0445, h*0.50), (0, 1, 0.20)), box((w+0.02, 0.07, 0.012), (0, -0.002, h+0.004), material, 0)], "per", (0, 0, 0)), loc, d)
def port(loc, n, up=(0,0,1), r=0.062):
    """Firing port: ball boss with a swivelling cover and its pin."""
    return orient(k.join([lathe([(r*1.25, -0.01), (r*1.20, 0.012), (r*0.92, 0.020), (0, 0.022)], (0,0,0), 'y', "paint", 10), box((r*0.5, 0.016, r*2.1), (0, 0.026, r*0.30), "paint_dark", 0), cyl(r*0.24, 0.02, (0, 0.034, r*0.95), 'y', "metal_dark", 6)], "port", (0,0,0)), loc, n, up)
def smoke_tube(loc, d, r=0.045, L=0.20, material="paint_dark"):
    """Smoke grenade discharger with a loaded round."""
    return orient(k.join([k.lathe("sm", [(r*0.86, L*0.5-0.03), (r*0.86, L*0.5), (r, L*0.5), (r, -L*0.5), (r*0.7, -L*0.5-0.02), (0, -L*0.5-0.02)], (0,0,0), 'y', material, 10, close=False), dot((0, L*0.5-0.028, 0), r*0.88, (0, 1, 0), "polymer_black", 10)], "sm", (0,0,0)), loc, d)
def cable(pts, r=0.014, material="metal_worn"):
    """Steel tow cable with thimble eyes."""
    P = [V(p) for p in pts]; out = [pipe(bend(P, 0.10, 2), r, material, 5)]
    for a, b in ((P[0], P[1]), (P[-1], P[-2])): d = (a-b).normalized(); out.append(orient(torus(r*2.6, r*1.05, (0,0,0), 'z', "metal_dark", 9, 4), a+d*r*2.6, d))
    return out

# ------------------------------------------------------------------ interior
def cushion(size, loc, material="leather", rot=(0,0,0), bevel=0.028): return k.box("cushion", size, loc, material, min(bevel, min(size)*0.42), 1, rot)
def seat(loc, w=0.50, d=0.50, back=0.62, material="leather", recline=10, head=True, frame="metal_dark", thick=0.12, base=None, yaw=0):
    """Seat whose cushion surface is at loc (= the seat marker). The backrest front touches the blob's back 0.27 behind it."""
    a = R(recline); L = back; ps = [cushion((w, d, thick), (0, -0.02, -thick/2), material)]
    c, s = math.cos(a), math.sin(a); f = lambda h, o: (0, -0.285-o*c-h*s, h*c-o*s)       # h up the back, o behind its face
    ps.append(cushion((w*0.96, 0.10, L), f(L/2+0.02, 0.05), material, (recline, 0, 0)))
    ps += [cushion((0.07, 0.13, L*0.62), (e*w*0.42, *f(L*0.42, 0.025)[1:]), material, (recline, 0, 0), 0.025) for e in (-1, 1)]
    if head: ps += [cushion((w*0.52, 0.085, 0.17), f(L+0.14, 0.05), material, (recline, 0, 0), 0.03)]+[rod(tuple(V(f(L-0.02, 0.05))+V((e*0.06, 0, 0))), tuple(V(f(L+0.10, 0.05))+V((e*0.06, 0, 0))), 0.007, frame, 5) for e in (-1, 1)]
    ps.append(box((w*0.80, d*0.84, 0.05), (0, -0.02, -thick-0.02), frame, 0.008))
    if base: ps += [box((0.035, d*0.8, base), (e*w*0.32, -0.02, -thick-0.04-base/2), frame, 0.006) for e in (-1, 1)]
    o = k.join(ps, "seat", (0,0,0)); o.location = V(loc); o.rotation_euler = Euler((0, 0, R(yaw))); return o
def bench_slats(p0, p1, depth, inward, n=4, material="wood_light", thick=0.035):
    """Slatted bench: p0-p1 = inner edge line at the seating height, slats stacked towards -inward."""
    p0, p1, i = V(p0), V(p1), V(inward).normalized(); w = depth/n; return [beam(p0-i*w*(j+0.5)-V((0,0,thick/2)), p1-i*w*(j+0.5)-V((0,0,thick/2)), w*0.86, thick, material, (0,0,1), 0.006) for j in range(n)]
def gauge(loc, r, d, face="white", needle=40, up=(0,0,1), rim="chrome"):
    """Dial facing direction d."""
    ps = [lathe([(r*1.18, -0.004), (r*1.12, 0.007), (r*0.98, 0.001)], (0,0,0), 'y', rim, 12), dot((0, 0.001, 0), r, (0,1,0), face, 12)]; tk = "black" if face == "white" else "white"
    def bar(a, r0, r1, w, y, m): c, q = math.cos(R(a)), math.sin(R(a)); return sheet([(q*r0-c*w, y, c*r0+q*w), (q*r0+c*w, y, c*r0-q*w), (q*r1+c*w, y, c*r1-q*w), (q*r1-c*w, y, c*r1+q*w)][::-1], m)
    ps += [bar(a, r*0.70, r*0.90, r*0.035, 0.002, tk) for a in range(-120, 121, 40)]+[bar(needle, -r*0.15, r*0.78, r*0.05, 0.003, "red")]
    return orient(k.join(ps, "gauge", (0,0,0)), loc, d, up)
def switches(loc, n, d, pitch=0.035, up=(0,0,1), material="metal"): return orient(k.join([box((pitch*n+0.02, 0.006, 0.045), (0,0,0), "black", 0.002)]+[cyl(0.006, 0.026, ((i-(n-1)/2)*pitch, 0.014, 0), 'y', material if i % 3 else "red", 6) for i in range(n)], "sw", (0,0,0)), loc, d, up)
def lever(p0, p1, r=0.009, knob=0.024, material="metal_dark", boot=True):
    p0, p1 = V(p0), V(p1); out = [rod(p0, p1, r, material, 6), k.ellipsoid("knob", (knob, knob, knob), p1, "polymer_black", 8, 5)]
    if boot: out.append(lathe([(0.055, 0), (0.045, 0.03), (0.050, 0.04), (0.030, 0.07), (0.034, 0.08), (0.012, 0.11)], p0, 'z', "rubber", 8))
    return out
def pedals(x, y, z, pitch=0.10): return [k.join([box((0.06, 0.012, 0.075), (x+i*pitch, y, z), "rubber", 0.004, (-35, 0, 0)), beam((x+i*pitch, y+0.01, z), (x+i*pitch, y+0.10, z+0.16), 0.014, 0.010, "metal_dark", (0,1,0), 0)], "ped", (0,0,0)) for i in (-1, 0, 1)]

# ------------------------------------------------------------------ guns (trunnion = origin `at`, level, +Y forward)
def _round(p, L, r, case="brass", tip="copper", d=(0,1,0), seg=7):
    """Cartridge centred on p."""
    return orient(k.join([lathe([(0, -L/2), (r, -L/2), (r, L*0.18), (r*0.62, L*0.26), (r*0.60, L*0.30)], (0,0,0), 'y', case, seg), lathe([(r*0.60, L*0.29), (r*0.52, L*0.38), (0, L/2)], (0,0,0), 'y', tip, seg)], "rnd", (0,0,0)), p, d)
def _belt(pts, L, r, case="brass", tip="copper"): return [_round(p, L, r, case, tip) for p in pts]
def _spade(y, z, x, h, wood="wood", frame="metal_dark", up=0.0):
    """Twin spade grips joined to a back plate."""
    ps = []
    for s in (-1, 1): ps += [lathe([(0.013, -h/2), (0.019, -h/2+0.012), (0.017, 0), (0.020, h/2-0.012), (0.013, h/2)], (s*x, y, z), 'z', wood, 10), cyl(0.008, h+0.03, (s*x, y, z), 'z', frame, 6)]
    for e in (-1, 1): ps += [box((2*x+0.035, 0.022, 0.016), (0, y, z+e*(h/2+0.008)), frame, 0.005)]+[beam((s*x*0.8, y, z+e*(h/2+0.008)), (s*x*0.55, y+0.10, z+e*(h/2-0.01)), 0.022, 0.016, frame, bevel=0.004) for s in (-1, 1)]
    return ps
def fine(fn):
    """Decorator: small parts keep their chamfers while fn runs."""
    def w(*a, **kw):
        old = FINE[0]; FINE[0] = True
        try: return fn(*a, **kw)
        finally: FINE[0] = old
    return w
def gun_marks(M, node, at, muzzle, sight, hand_y, hand_x, hand_z, bore):
    a = V(at); M.mark("muzzle", a+V((0, muzzle, bore)), parent=node); M.mark("sight", a+V((0, *sight)), parent=node); M.mark("optic_gunner", a+V((0, sight[0]-0.02, sight[1]+0.02)), parent=node)
    M.mark("hand_l", a+V((-hand_x, hand_y, hand_z)), parent=node); M.mark("hand_r", a+V((hand_x, hand_y, hand_z)), parent=node)

@fine
def gun_m2(M, at, node="gun", can="paint_dark", marks=True):
    """12.7 mm heavy MG, short recoil type. Bore 0.06, sights 0.15 above the trunnion; grips 0.44 behind, muzzle 1.20 ahead."""
    P = []; a = P.append; b = 0.06; sz = 0.150
    a(box2(-0.046, 0.046, -0.335, 0.27, -0.022, 0.100, "metal_dark", 0.007)); a(box2(-0.052, 0.052, -0.18, 0.12, -0.012, 0.072, "metal_dark", 0.006))
    a(box2(-0.041, 0.041, -0.20, 0.235, 0.098, 0.116, "metal_dark", 0.006)); a(box2(-0.030, 0.030, -0.10, 0.20, 0.114, 0.124, "metal_dark", 0.004)); a(cyl(0.012, 0.088, (0, 0.238, 0.106), 'x', "metal_worn", 8)); a(box2(-0.018, 0.018, -0.225, -0.195, 0.10, 0.122, "metal_worn", 0.004))
    a(studs(line((0.053, -0.15, 0.03), (0.053, 0.10, 0.03), 4), 0.008, 0.005, (1,0,0), "metal_worn")); a(studs(line((-0.053, -0.15, 0.03), (-0.053, -0.02, 0.03), 3), 0.008, 0.005, (-1,0,0), "metal_worn"))
    # perforated barrel support
    a(k.tube("j", 0.041, 0.035, 0.02, (0, 0.285, b), 'y', "metal_dark", 14)); a(k.tube("j", 0.041, 0.035, 0.03, (0, 0.52, b), 'y', "metal_dark", 14))
    for i in range(6): t = TAU*(i+0.5)/6; c, s = math.cos(t)*0.037, math.sin(t)*0.037; a(orient(k.box("rib", (0.020, 0.24, 0.008), (0,0,0), "metal_dark", 0.002, 1), (c, 0.40, b+s), (0,1,0), (c, 0, s)))
    a(k.tube("j", 0.041, 0.034, 0.018, (0, 0.40, b), 'y', "metal_dark", 14))
    a(lathe([(0, 0.24), (0.026, 0.24), (0.026, 0.54), (0.023, 0.56), (0.019, 0.90), (0.0175, 1.06), (0.0175, 1.09), (0.027, 1.10), (0.029, 1.115), (0.029, 1.185), (0.026, 1.20), (0.0115, 1.20), (0.0115, 1.12), (0, 1.12)], (0, 0, b), 'y', "metal_dark", 14))
    for i in range(6): t = TAU*i/6; a(dot((0.0295*math.cos(t), 1.15, b+0.0295*math.sin(t)), 0.0065, (math.cos(t), 0, math.sin(t)), "black", 6, 1.0, 0.0006))
    a(k.tube("c", 0.030, 0.020, 0.03, (0, 0.60, b), 'y', "metal_worn", 12)); a(pipe([(0.028, 0.60, b), (0.065, 0.60, b+0.018), (0.075, 0.62, b+0.022)], 0.006, "metal_worn", 6)); a(cyl(0.015, 0.10, (0.078, 0.665, b+0.023), 'y', "wood", 9, 0.004))
    # back plate, buffer, spade grips, butterfly trigger
    a(box2(-0.050, 0.050, -0.352, -0.333, -0.028, 0.106, "metal_dark", 0.005)); a(cyl(0.026, 0.07, (0, -0.375, 0.068), 'y', "metal_dark", 12, 0.006)); a(cyl(0.012, 0.012, (0, -0.415, 0.068), 'y', "metal_worn", 8))
    P += _spade(-0.445, 0.035, 0.068, 0.105); a(box((0.085, 0.010, 0.022), (0, -0.425, 0.062), "metal_worn", 0.004)); a(box((0.020, 0.05, 0.012), (0, -0.40, 0.050), "metal_worn", 0.003))
    # charging handle on the right, bolt slot
    a(box((0.004, 0.20, 0.016), (0.0535, 0.02, 0.052), "black", 0)); a(box((0.018, 0.045, 0.028), (0.060, 0.06, 0.052), "metal_worn", 0.005)); a(rod((0.066, 0.06, 0.052), (0.112, 0.055, 0.052), 0.008, "metal_worn", 7)); a(lathe([(0.0, -0.016), (0.014, -0.014), (0.017, 0.0), (0.014, 0.014), (0, 0.016)], (0.118, 0.054, 0.052), 'x', "polymer_black", 9))
    # sights: leaf with peep behind, hooded blade in front
    a(box2(-0.022, 0.022, -0.165, -0.105, 0.114, 0.128, "metal_worn", 0.003)); a(k.tube("peep", 0.0145, 0.0080, 0.006, (0, -0.135, sz), 'y', "metal_dark", 12)); P += [box((0.006, 0.008, 0.050), (s*0.0165, -0.135, 0.145), "metal_dark", 0.002) for s in (-1, 1)]; a(cyl(0.008, 0.014, (0.028, -0.135, 0.128), 'x', "metal_worn", 8))
    a(box2(-0.012, 0.012, 0.235, 0.265, 0.098, 0.128, "metal_dark", 0.003)); a(box((0.0036, 0.010, 0.026), (0, 0.25, sz-0.013), "metal_worn", 0)); P += [box((0.003, 0.024, 0.036), (s*0.015, 0.25, 0.144), "metal_dark", 0.001, (0, s*12, 0)) for s in (-1, 1)]
    # cradle, trunnion pin, ejection chute
    a(box2(-0.040, 0.040, -0.24, 0.24, -0.050, -0.020, "paint_dark", 0.006)); a(cyl(0.020, 0.150, (0, 0, 0), 'x', "metal_worn", 12, 0.004)); a(box2(-0.028, 0.028, -0.06, 0.05, -0.075, -0.045, "metal_dark", 0.004))
    if can:   # belt can on the left with belt to the feedway
        a(box2(-0.080, -0.044, 0.00, 0.16, 0.030, 0.046, "metal_dark", 0.004)); a(box2(-0.245, -0.075, -0.075, 0.215, -0.125, -0.110, "metal_dark", 0.004)); a(box2(-0.245, -0.236, -0.06, 0.20, -0.12, 0.0, "metal_dark", 0.003)); a(box2(-0.09, -0.05, 0.02, 0.12, -0.125, -0.040, "metal_dark", 0.004))
        a(k.box("can", (0.145, 0.275, 0.165), (-0.160, 0.07, -0.025), can, 0.010, 1)); a(box((0.150, 0.280, 0.010), (-0.160, 0.07, 0.012), can, 0.003)); a(box((0.012, 0.275, 0.12), (-0.246, 0.07, 0.075), can, 0.004, (0, -22, 0)))
        P += _belt([(-0.150, 0.075, 0.064), (-0.128, 0.075, 0.075), (-0.105, 0.075, 0.080), (-0.082, 0.075, 0.078), (-0.060, 0.075, 0.074), (-0.172, 0.075, 0.052), (-0.193, 0.075, 0.040)], 0.135, 0.0105)
    M.add(node, _shift(P, at))
    if marks: gun_marks(M, node, at, 1.20, (-0.135, sz), -0.445, 0.068, 0.035, b)
def _shift(obs, at):
    """Translate freshly built parts."""
    bpy.context.view_layer.update(); obs = flat(obs)
    for o in obs: o.matrix_world = Matrix.Translation(V(at)) @ o.matrix_world
    return obs

@fine
def gun_dshk(M, at, node="gun", box_mat="paint_dark", marks=True):
    """12.7 mm heavy MG, eastern: finned barrel, drum feed cover, doughnut muzzle brake. Sights 0.165 above the trunnion."""
    P = []; a = P.append; b = 0.060; sz = 0.168
    a(k.prism("rec", [(-0.335, -0.005), (-0.31, -0.030), (0.15, -0.030), (0.15, 0.100), (-0.30, 0.100), (-0.335, 0.085)], 0.092, (0,0,0), 'yz', "metal_dark", 0.007, 1)); a(box2(-0.053, 0.053, -0.12, 0.13, -0.022, 0.060, "metal_dark", 0.006))
    a(cyl(0.050, 0.150, (0, 0.045, 0.098), 'y', "metal_dark", 16, 0.008)); P += [box((0.012, 0.13, 0.008), (0.051*math.sin(R(t)), 0.045, 0.098+0.051*math.cos(R(t))), "metal_worn", 0.002, (0, t, 0)) for t in (-60, -20, 20, 60)]; a(box2(-0.036, 0.036, -0.17, -0.03, 0.098, 0.116, "metal_dark", 0.005))
    a(studs(line((0.054, -0.09, 0.03), (0.054, 0.10, 0.03), 3), 0.009, 0.006, (1,0,0), "metal_worn"))
    fins = [(0.034, 0.14), (0.034, 0.17)]
    for i in range(13): y = 0.18+i*0.036; fins += [(0.0235, y), (0.0350, y+0.016)]
    a(lathe(fins+[(0.022, 0.66), (0.0195, 1.02), (0.0195, 1.045), (0.026, 1.05), (0.028, 1.075), (0.051, 1.092), (0.056, 1.110), (0.049, 1.128), (0.031, 1.141), (0.049, 1.154), (0.056, 1.172), (0.050, 1.190), (0.028, 1.200), (0.0125, 1.200), (0.0125, 1.12), (0, 1.12)], (0,0,b), 'y', "metal_dark", 12))
    # gas tube and regulator, front sight tower
    a(cyl(0.015, 0.60, (0, 0.43, 0.004), 'y', "metal_dark", 10)); a(box2(-0.018, 0.018, 0.70, 0.76, -0.014, 0.075, "metal_dark", 0.005)); a(cyl(0.021, 0.05, (0, 0.765, 0.004), 'y', "metal_worn", 10, 0.005))
    a(k.prism("fs", [(0.90, 0.070), (1.00, 0.070), (0.975, 0.135), (0.945, 0.135)], 0.016, (0,0,0), 'yz', "metal_dark", 0.003, 1)); a(box((0.0042, 0.010, 0.036), (0, 0.96, sz-0.018), "metal_worn", 0)); a(torus(0.020, 0.0035, (0, 0.96, sz-0.004), 'y', "metal_dark", 12, 4))
    # rear sight ladder with notch
    a(box2(-0.024, 0.024, -0.165, -0.095, 0.114, 0.130, "metal_worn", 0.004)); P += [box((0.007, 0.008, 0.058), (s*0.019, -0.13, 0.153), "metal_dark", 0.002) for s in (-1, 1)]; P += [box((0.0135, 0.010, 0.016), (s*0.0118, -0.13, sz-0.007), "metal_dark", 0.0015) for s in (-1, 1)]; a(box((0.036, 0.010, 0.006), (0, -0.13, sz-0.016), "metal_dark", 0.001))
    # grips on a bow yoke
    a(box2(-0.044, 0.044, -0.352, -0.330, -0.030, 0.098, "metal_dark", 0.005)); P += _spade(-0.445, 0.030, 0.082, 0.110, "wood"); P += [beam((s*0.055, -0.422, 0.055), (0, -0.40, 0.050), 0.020, 0.010, "metal_worn", bevel=0.002) for s in (-1, 1)]
    a(box((0.004, 0.16, 0.014), (0.0545, -0.02, 0.045), "black", 0)); a(pipe([(0.052, -0.14, 0.045), (0.085, -0.15, 0.045), (0.100, -0.15, 0.030)], 0.008, "metal_worn", 6))
    a(box2(-0.036, 0.036, -0.22, 0.20, -0.055, -0.028, "paint_dark", 0.006)); a(cyl(0.021, 0.160, (0, 0, 0), 'x', "metal_worn", 12, 0.004))
    # belt box
    a(box2(-0.10, -0.045, -0.02, 0.11, 0.022, 0.040, "metal_dark", 0.004)); a(box2(-0.27, -0.09, -0.12, 0.19, -0.165, -0.150, "metal_dark", 0.004)); a(box2(-0.10, -0.05, 0.0, 0.08, -0.16, -0.045, "metal_dark", 0.004))
    a(k.box("can", (0.165, 0.30, 0.19), (-0.180, 0.035, -0.054), box_mat, 0.012, 1)); P += [box((0.172, 0.022, 0.194), (-0.180, y, -0.054), "metal_dark", 0.003) for y in (-0.06, 0.13)]
    P += _belt([(-0.205, 0.045, 0.045), (-0.184, 0.045, 0.058), (-0.160, 0.045, 0.067), (-0.135, 0.045, 0.072), (-0.110, 0.045, 0.074), (-0.086, 0.045, 0.074), (-0.062, 0.045, 0.074)], 0.145, 0.0108)
    M.add(node, _shift(P, at))
    if marks: gun_marks(M, node, at, 1.20, (-0.13, sz), -0.445, 0.082, 0.030, b)

@fine
def gun_mk19(M, at, node="gun", can="paint_dark", marks=True):
    """40 mm grenade MG: fat receiver, short barrel with slotted brake, big belt box. Sights 0.185 above the trunnion."""
    P = []; a = P.append; b = 0.055; sz = 0.190
    a(k.prism("rec", [(-0.33, -0.030), (0.20, -0.030), (0.22, -0.010), (0.22, 0.100), (0.17, 0.128), (-0.33, 0.128)], 0.165, (0,0,0), 'yz', "metal_dark", 0.010, 1)); a(box2(-0.066, 0.066, -0.26, 0.15, 0.126, 0.146, "metal_dark", 0.008)); a(box2(-0.030, 0.030, -0.20, 0.10, 0.144, 0.156, "metal_dark", 0.005))
    P += [box((0.006, 0.36, 0.035), (s*0.084, -0.07, 0.085), "metal_dark", 0.003) for s in (-1, 1)]; P += [studs(line((s*0.083, -0.28, 0.0), (s*0.083, 0.16, 0.0), 5), 0.009, 0.006, (s,0,0), "metal_worn") for s in (-1, 1)]
    a(cyl(0.013, 0.15, (0, 0.155, 0.138), 'x', "metal_worn", 8)); P += [box((0.022, 0.05, 0.016), (s*0.05, -0.275, 0.140), "metal_worn", 0.004) for s in (-1, 1)]
    a(lathe([(0, 0.20), (0.050, 0.20), (0.052, 0.23), (0.040, 0.245), (0.036, 0.36), (0.036, 0.375), (0.046, 0.385), (0.046, 0.50), (0.042, 0.515), (0.0235, 0.515), (0.0235, 0.38), (0, 0.38)], (0,0,b), 'y', "metal_dark", 16))
    for i in range(8):
        t = TAU*i/8
        for y in (0.415, 0.465): a(dot((0.0465*math.cos(t), y, b+0.0465*math.sin(t)), 0.010, (math.cos(t), 0, math.sin(t)), "black", 7, 1.0, 0.0012))
    for s in (-1, 1): a(box((0.004, 0.17, 0.018), (s*0.0845, -0.02, 0.035), "black", 0)); a(box((0.024, 0.030, 0.034), (s*0.094, 0.05, 0.035), "metal_worn", 0.005)); a(cyl(0.011, 0.085, (s*0.112, 0.05, 0.000), 'z', "polymer_black", 8, 0.003))
    a(box2(-0.060, 0.060, -0.350, -0.325, -0.02, 0.120, "metal_dark", 0.006)); P += _spade(-0.455, 0.040, 0.075, 0.115, "polymer_black"); a(box((0.090, 0.010, 0.024), (0, -0.430, 0.065), "metal_worn", 0.004)); a(box((0.022, 0.09, 0.014), (0, -0.39, 0.052), "metal_worn", 0.003))
    a(box2(-0.026, 0.026, -0.215, -0.155, 0.154, 0.166, "metal_worn", 0.003)); P += [box((0.007, 0.008, 0.050), (s*0.0185, -0.185, 0.186), "metal_dark", 0.002) for s in (-1, 1)]; a(k.tube("peep", 0.0145, 0.0080, 0.006, (0, -0.185, sz), 'y', "metal_dark", 12)); P += [box((0.007, 0.006, 0.005), (s*0.0165, -0.185, sz), "metal_dark", 0) for s in (-1, 1)]
    a(box2(-0.011, 0.011, 0.105, 0.135, 0.144, 0.168, "metal_dark", 0.003)); a(box((0.0038, 0.010, 0.026), (0, 0.12, sz-0.013), "metal_worn", 0)); P += [box((0.003, 0.022, 0.038), (s*0.015, 0.12, 0.184), "metal_dark", 0.001, (0, s*10, 0)) for s in (-1, 1)]
    a(box2(-0.050, 0.050, -0.24, 0.17, -0.058, -0.028, "paint_dark", 0.006)); a(cyl(0.021, 0.200, (0, 0, 0), 'x', "metal_worn", 12, 0.004))
    # feed throat, belt and can
    a(k.prism("throat", [(-0.080, 0.020), (-0.080, 0.105), (-0.155, 0.075), (-0.185, 0.030), (-0.150, 0.000)], 0.135, (0, 0.045, 0), 'xz', "metal_dark", 0.005, 1)); a(box2(-0.36, -0.10, -0.13, 0.22, -0.215, -0.200, "metal_dark", 0.004)); a(box2(-0.14, -0.06, -0.02, 0.10, -0.21, -0.045, "metal_dark", 0.004))
    a(k.box("can", (0.175, 0.33, 0.205), (-0.265, 0.045, -0.098), can, 0.012, 1)); a(box((0.180, 0.335, 0.012), (-0.265, 0.045, -0.022), can, 0.004)); a(box((0.014, 0.33, 0.16), (-0.372, 0.045, 0.045), can, 0.004, (0, -20, 0))); P += [box((0.010, 0.05, 0.03), (-0.355, y, -0.05), "metal_worn", 0.003) for y in (-0.05, 0.14)]
    P += [orient(k.join([cyl(0.0195, 0.050, (0, -0.028, 0), 'y', "brass", 9), lathe([(0.0205, 0.0), (0.0205, 0.030), (0.014, 0.052), (0, 0.058)], (0,0,0), 'y', "metal_worn", 9), cyl(0.0208, 0.008, (0, 0.006, 0), 'y', "yellow", 9)], "g40", (0,0,0)), p, (0,1,0)) for p in ((-0.300, 0.05, 0.005), (-0.262, 0.05, 0.026), (-0.222, 0.05, 0.043), (-0.182, 0.05, 0.056))]
    M.add(node, _shift(P, at))
    if marks: gun_marks(M, node, at, 0.515, (-0.185, sz), -0.455, 0.075, 0.040, b)

def yoke(at, w=0.17, drop=0.16, r_post=0.035, post=0.0, material="paint_dark"):
    """Fork carrying the trunnion pins (belongs to the yawing part). Post hangs `post` below the fork base."""
    x, y, z = at; ps = [k.prism("cheek", fillet([(y-0.050, z-drop), (y+0.050, z-drop), (y+0.034, z+0.030), (y-0.034, z+0.030)], 0.02, 2), 0.014, (x+s*w/2, 0, 0), 'yz', material, 0.004, 1) for s in (-1, 1)]
    ps += [cyl(0.030, 0.016, (x+s*(w/2+0.012), y, z), 'x', "metal_worn", 10, 0.004) for s in (-1, 1)]+[box((w+0.03, 0.12, 0.028), (x, y, z-drop), material, 0.006), cyl(0.055, 0.05, (x, y, z-drop-0.035), 'z', material, 14, 0.008)]
    if post: ps.append(cyl(r_post, post, (x, y, z-drop-0.05-post/2), 'z', material, 14))
    return ps

# ------------------------------------------------------------------ node bookkeeping, checks, bake, export
class Model:
    def __init__(s, name):
        k.reset(); s.name = name; s.root = k.empty(name); s.nodes = {}; s.marks = []; s.ncol = 0; s.obs = {}; s.node("hull")
    def node(s, name, origin=(0,0,0), parent=None, rot=None):
        """Mesh node. rot (deg): parts are modelled around the local origin and the whole node is tilted (only `steer`)."""
        s.nodes[name] = dict(o=V(origin), p=parent, rot=rot, obs=[]); return name
    def add(s, name, *obs): s.nodes[name]["obs"] += flat(obs); return s
    def hull(s, *obs): return s.add("hull", *obs)
    def mark(s, name, loc, rot=(0,0,0), parent=None): s.marks.append((name, V(loc), rot, parent)); return s
    def marks2(s, name, loc, rot=(0,0,0)):
        """Marker pair name_l / name_r mirrored in x."""
        for n, sg in (("l", -1), ("r", 1)): s.mark(f"{name}_{n}", (sg*abs(loc[0]), loc[1], loc[2]), rot)
        return s
    def wheels(s, xs, ys, r, w, **kw):
        for i, y in enumerate(ys):
            for n, sg in (("l", -1), ("r", 1)): nm = f"wheel_{n}{i+1}"; s.node(nm, (sg*xs, y, r)); s.add(nm, wheel(nm+"_", r, w, (sg*xs, y, r), sg, **kw))
        return s
    def steering(s, loc, tilt=25, r=0.19, spokes=(90, 210, 330), rim="polymer_black", hub="polymer_black", column=0.35, thick=0.013, seg=22):
        s.node("steer", loc, rot=(-tilt, 0, 0)); ps = [torus(r, thick, (0,0,0), 'y', rim, seg, 7), lathe([(0, -0.030), (0.035, -0.028), (0.045, -0.010), (0.040, 0.03), (0, 0.03)], (0,0,0), 'y', hub, 12)]
        ps += [beam((0.03*math.cos(R(a)), 0.004, 0.03*math.sin(R(a))), (r*math.cos(R(a)), 0, r*math.sin(R(a))), 0.026, 0.012, "metal_dark" if len(spokes) < 4 else rim, (0, 1, 0), 0.003) for a in spokes]
        s.add("steer", ps); d = V((0, math.cos(R(tilt)), -math.sin(R(tilt)))); p = V(loc); s.hull(rod(p+d*0.03, p+d*column, 0.022, "metal_dark", 8), rod(p+d*0.05, p+d*0.17, 0.036, "polymer_black", 10))
        s.hull(rod(p+d*0.09+V((-0.03, 0, 0)), p+d*0.05+V((-0.15, 0, 0.02)), 0.007, "polymer_black", 5)); return s
    def col(s, corners):
        """Convex collision hull from 8 corners (kit.hexa order)."""
        s.ncol += 1; o = k.hexa(f"col_{s.ncol}", corners, "black", 0); k.attach(o, s.root); return o
    def col_box(s, x0, x1, y0, y1, z0, z1, inset_top=0.0, front=0.0, rear=0.0):
        """Box; optionally the top face is narrower (inset_top) and pulled back at the front / rear."""
        t = inset_top; return s.col([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0+t, y0+rear, z1), (x1-t, y0+rear, z1), (x1-t, y1-front, z1), (x0+t, y1-front, z1)])

    # -------------------------------------------------------------- assembly
    def build(s):
        if os.environ.get("TRIS"):      # where do the triangles go?
            for n, d in s.nodes.items():
                c = {}
                for o in d["obs"]: q = c.setdefault(o.name.split(".")[0], [0, 0]); q[0] += sum(len(p.vertices)-2 for p in o.data.polygons); q[1] += 1
                if n[:6] != "wheel_" or n == "wheel_l1": print(f"  tris {n}: {sum(v[0] for v in c.values())} = " + ", ".join(f"{a} {v[0]}/{v[1]}" for a, v in sorted(c.items(), key=lambda x: -x[1][0])[:22]))
        for n, d in s.nodes.items():
            if not d["obs"]: raise SystemExit(f"node {n} is empty")
            if d["rot"] is not None: ob = k.join(d["obs"], n, (0,0,0)); ob.rotation_euler = Euler([R(a) for a in d["rot"]]); ob.location = d["o"]
            else: ob = k.join(d["obs"], n, d["o"])
            k.attach(ob, s.obs[d["p"]] if d["p"] else s.root); s.obs[n] = ob
        for n, loc, rot, par in s.marks: s.obs[n] = k.empty(n, loc, rot, s.obs[par] if par else s.root)
        bpy.context.view_layer.update(); return s
    def done(s, path, required=(), pivots=(), ao_dist=0.5, max_tris=None, views=(), seats=(), quiet=False):
        s.build(); auto = [n for n in s.nodes if n != "steer"]
        k.check(required=list(required)+list(s.nodes)+["col_1", "col_2"], pivots=list(pivots)+auto, max_tris=max_tris)
        bad = [o.name for o in bpy.data.objects if o.name.endswith(("_col", "_wheel", "_rigid", "_loop", "_occ"))]
        if bad: raise SystemExit(f"bad names {bad}")
        for st in seats: s.headroom(st); s.fit(st)
        for v in views: s.view(*v) if isinstance(v, tuple) else s.view(v)
        finish(path, ao_dist); return s

    # -------------------------------------------------------------- numeric sit-in checks
    def _tree(s, skip=()):
        vs, fs, info = [], [], []
        for n, d in s.nodes.items():
            if n in skip: continue
            o = s.obs[n]; W = o.matrix_world; b = len(vs); vs += [W @ v.co for v in o.data.vertices]
            for p in o.data.polygons: fs.append([b+i for i in p.vertices]); info.append((n, o.data.materials[p.material_index].name))
        return BVHTree.FromPolygons(vs, fs), info, vs, fs
    def _eye(s, seat, standing=False): return s.obs[seat].matrix_world @ (V((0, 0.222, 1.495)) if standing else V((0, 0.2, 0.78)))
    def view(s, seat, standing=False, az=(-60, 61, 5), el=(20, -31, -3), need=((-14, 24), (-6, 5)), skip=()):
        """ASCII picture of what this eye sees: . open  : through glass  letter = node/material that blocks. Prints the clear share of the needed window."""
        tree, info, _, _ = s._tree(skip); W = s.obs[seat].matrix_world.to_3x3(); e = s._eye(seat, standing); bad = 0; tot = 0; key = {}
        def ray(a, b):
            d = W @ V((math.sin(R(a))*math.cos(R(b)), math.cos(R(a))*math.cos(R(b)), math.sin(R(b)))); o = e.copy(); g = False
            for _ in range(12):
                h = tree.ray_cast(o, d, 30.0)
                if h[0] is None: return ':' if g else '.', None
                n, m = info[h[2]]
                if m in ("glass", "lens"): g = True; o = h[0]+d*0.002; continue
                return m[0], (n, m, h[0], (h[0]-e).length)
            return '?', None
        print(f"  view {s.name}.{seat}  eye ({e.x:.2f}, {e.y:.2f}, {e.z:.2f})")
        for b in range(*el): print(f"   {b:4d} "+"".join(ray(a, b)[0] for a in range(*az)))
        for a in range(need[0][0], need[0][1]+1, 2):
            for b in range(need[1][0], need[1][1]+1):
                c, h = ray(a, b); tot += 1
                if h: bad += 1; q = (h[0], h[1]); key.setdefault(q, [0, h[2]])[0] += 1
        low = next((b for b in range(0, -60, -1) if ray(0, b)[1] is not None), -60)
        print(f"   window az {need[0]} el {need[1]}: {100*(1-bad/tot):.0f}% clear, sees down to {low} deg" + "".join(f"  [{n}/{m} {c}x at ({p.x:.2f},{p.y:.2f},{p.z:.2f})]" for (n, m), (c, p) in key.items())); return bad/tot
    def headroom(s, seat):
        tree, info, _, _ = s._tree(); W = s.obs[seat].matrix_world; best = (99, None)
        for r, n in ((0, 1), (0.12, 8), (0.20, 12)):
            for i in range(n):
                p = W @ V((r*math.cos(TAU*i/n), r*math.sin(TAU*i/n), 0.45)); h = tree.ray_cast(p, V((0,0,1)), 5.0)
                if h[0] is not None and h[0].z-W.translation.z < best[0]: best = (h[0].z-W.translation.z, info[h[2]])
        print(f"  headroom {s.name}.{seat}: {'open sky' if best[1] is None else '%.3f m (%s)' % (best[0], best[1][1])}{'   <<<<<< LOW' if best[0] < 1.08 else ''}"); return best[0]
    def fit(s, seat, standing=False, tol=0.03, show=4):
        """Geometry poking into the seated (1.00 m tall) or standing blob: depth and place."""
        _, info, vs, fs = s._tree(); I = s.obs[seat].matrix_world.inverted(); hits = {}; top = 1.8 if standing else 1.0
        for f, key in zip(fs, info):
            q = [I @ vs[i] for i in f]; lo = [min(p[c] for p in q) for c in range(3)]; hi = [max(p[c] for p in q) for c in range(3)]
            if lo[0] > 0.33 or hi[0] < -0.33 or lo[1] > 0.31 or hi[1] < -0.31 or lo[2] > top or hi[2] < 0.05: continue
            for t in range(1, len(q)-1):
                a, b, c = q[0], q[t], q[t+1]; m = max(1, min(14, int(max((b-a).length, (c-a).length, (c-b).length)/0.04)))
                for i in range(m+1):
                    for j in range(m+1-i):
                        p = a+(b-a)*(i/m)+(c-a)*(j/m)
                        if p.z < 0.05: continue
                        depth = blob.radius(p.z if standing else 0.36+p.z*1.44)-math.hypot(p.x, p.y/blob.DEPTH)
                        if depth > tol and (key not in hits or hits[key][0] < depth): hits[key] = (depth, p.copy())
        print(f"  fit {s.name}.{seat}: " + ("ok" if not hits else "".join(f"  [{n}/{m} {d*100:.0f} cm at local ({p.x:.2f},{p.y:.2f},{p.z:.2f})]" for (n, m), (d, p) in sorted(hits.items(), key=lambda x: -x[1][0])[:show]))); return hits

DIRS = []
for _i in range(72):                          # even directions over the sphere
    _z = 1-2*(_i+0.5)/72; _a = _i*math.pi*(3-math.sqrt(5)); DIRS.append(V((math.sqrt(1-_z*_z)*math.cos(_a), math.sqrt(1-_z*_z)*math.sin(_a), _z)))

def _normals(ob):
    me = ob.data
    for p in me.polygons: p.use_smooth = True
    bm = bmesh.new(); bm.from_mesh(me)
    for e in bm.edges: e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > R(SMOOTH))
    bm.to_mesh(me); bm.free(); m = ob.modifiers.new("wn", 'WEIGHTED_NORMAL'); m.keep_sharp = True; m.weight = 50; m.mode = 'FACE_AREA_WITH_ANGLE'; k.apply_mods(ob)

def _bake(ob, occ, dist, z0, z1, strength=0.72, height=None):
    """Per-corner AO (red), crisp wear on chamfer strips only (green), height in the model (blue). Glass never shades."""
    vs = []; fs = []
    for o in occ:
        b = len(vs); W = o.matrix_world; vs += [W @ v.co for v in o.data.vertices]; clear = {i for i, m in enumerate(o.data.materials) if m and m.name in ("glass", "lens")}
        fs += [[b+i for i in p.vertices] for p in o.data.polygons if p.material_index not in clear]
    tree = BVHTree.FromPolygons(vs, fs); me = ob.data; W = ob.matrix_world; N = W.to_3x3(); nl = len(me.loops)
    for a in list(me.color_attributes): me.color_attributes.remove(a)
    buf = np.zeros(nl*3, dtype=np.float32); me.corner_normals.foreach_get("vector", buf); cn = np.round(buf.reshape(-1, 3), 2).tolist(); ang = {}
    bm = bmesh.new(); bm.from_mesh(me)
    for e in bm.edges:          # convex edges between a sliver and a much larger face are chamfers; equal facets (tubes) are not
        if len(e.link_faces) != 2: continue
        a, b = e.verts; t = e.calc_face_angle_signed(0); f, g = e.link_faces; fa, ga = f.calc_area(), g.calc_area()
        if t >= 0.62: ang[(f.index, min(a.index, b.index), max(a.index, b.index))] = t if ga > 2.6*fa else 0.0; ang[(g.index, min(a.index, b.index), max(a.index, b.index))] = t if fa > 2.6*ga else 0.0
    bm.free(); cache = {}; P = [W @ v.co for v in me.vertices]; out = np.ones((nl, 4), dtype=np.float32); dz = max(z1-z0, 1e-6)
    none = {i for i, m in enumerate(me.materials) if m and (m.name in ("glass", "lens") or m.name.startswith("light_"))}
    for p in me.polygons:
        vi = p.vertices[:]; n = len(vi); li = p.loop_start
        if p.material_index in none:
            for j in range(n): out[li+j] = (1, 0, 0.6, 1)
            continue
        L = max((P[vi[j]]-P[vi[j-1]]).length for j in range(n)); thin = p.area < 0.026*L
        for j in range(n):
            v = vi[j]; nn = cn[li+j]; key = (v, *nn); ao = cache.get(key)
            if ao is None:
                nw = (N @ V(nn)).normalized(); o = P[v]+nw*0.005; hit = tot = 0.0
                for d in DIRS:
                    c = d.dot(nw)
                    if c <= 0.02: continue
                    tot += c; h = tree.ray_cast(o, d, dist)[3]
                    if h is not None: hit += c*(1-h/dist)
                ao = cache[key] = 1-strength*hit/max(tot, 1e-6)
            wear = 0.0
            if thin: q = vi[j-1]; r = vi[(j+1) % n]; wear = max(ang.get((p.index, min(v, q), max(v, q)), 0.0), ang.get((p.index, min(v, r), max(v, r)), 0.0)); wear = min(0.72, wear*0.92)
            out[li+j] = (ao, wear, (P[v].z-z0)/dz if height is None else height, 1)
    col = me.color_attributes.new("Color", 'FLOAT_COLOR', 'CORNER'); col.data.foreach_set("color", out.ravel())
    me.color_attributes.active_color = col; me.color_attributes.render_color_index = me.color_attributes.find("Color")

def finish(path, ao_dist=0.5):
    """Like kit.export, but: area weighted normals, glass does not shade, and spinning parts are baked on their own
    (kit bakes the wheel arch shadow into the tyre, which would rotate with the wheel)."""
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o.modifiers: k.apply_mods(o)
    ms = [o for o in bpy.data.objects if o.type == 'MESH']; vis = [o for o in ms if not o.name.startswith("col_")]; bpy.context.view_layer.update()
    for o in vis: _normals(o)
    bpy.context.view_layer.update(); vis = [o for o in bpy.data.objects if o.type == 'MESH' and not o.name.startswith("col_")]
    zs = [(o.matrix_world @ v.co).z for o in vis for v in o.data.vertices]; z0, z1 = min(zs), max(zs)
    spin = [o for o in vis if o.name.startswith(("wheel_", "steer"))]; guns = [o for o in vis if o.name.startswith("gun")]; tur = [o for o in vis if o.name.startswith("turret")]; rest = [o for o in vis if o not in spin+guns+tur]
    for o in spin: _bake(o, [o], min(ao_dist, 0.35), z0, z1, height=0.3 if o.name.startswith("wheel_") else 0.6)
    for o in rest: _bake(o, rest+tur, ao_dist, z0, z1)
    for o in tur: _bake(o, rest+tur, ao_dist, z0, z1)
    for o in guns: _bake(o, guns+tur, min(ao_dist, 0.4), z0, z1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=False, export_vertex_color='ACTIVE',
        export_animations=False, export_skins=False, export_morph=False, export_cameras=False, export_lights=False, export_extras=False, export_tangents=False)
    t = sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in vis)
    print(f"[kit] {os.path.basename(path)}  tris={t}  objects={len(bpy.data.objects)}  {os.path.getsize(path)//1024} KB")
