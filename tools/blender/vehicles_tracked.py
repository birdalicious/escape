"""Tracked armour: tank_east, tank_west, ifv_east, ifv_west, spg, spaag  ->  assets/models/vehicles/

    bpython tools/blender/vehicles_tracked.py [names...]

Hull parts are built in vehicle space. Turret parts are built around the ring centre, gun parts around the trunnion,
and only moved into place when they are joined, so moving a turret or a gun means changing one coordinate.
Hatches open with a positive turn about +X (hinge at their rear edge), side-hinged doors turn about Z.
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import kit as k
from mathutils import Vector as V, Matrix, Euler

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "vehicles")
R = math.radians
PI2 = 2*math.pi

# ================================================================= shading
# One-segment bevels + area weighted normals = flat plates with soft edges for half the triangles.
_plain_smooth = k.smooth_by_angle
def _weighted_smooth(ob, deg=38):
    if ob.name.startswith("col_"): return _plain_smooth(ob, 10)
    _plain_smooth(ob, max(deg, 74))
    if ob.data.polygons:
        m = ob.modifiers.new("wn", 'WEIGHTED_NORMAL'); m.keep_sharp = True; m.weight = 50; k.apply_mods(ob)
k.smooth_by_angle = _weighted_smooth

# Edge wear is painted from vertex curvature. A part whose every vertex lies on an edge would be worn all over, so
# only painted plates that own flat (sliced) vertices keep the full value.
_plain_bake = k.bake_ao
DUST_TOP = 2.2      # metres: dust fades out towards this height (the kit would measure to the antenna tip)
def _bake(obs, **kw):
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    _plain_bake(obs, **kw)
    for o in obs:
        me = o.data; n = len(me.vertices); e = np.empty(len(me.edges)*2, np.int32)
        if not n: continue
        me.edges.foreach_get("vertices", e); e = e.reshape(-1, 2); at = me.color_attributes["Color"].data
        c = np.empty(n*4, np.float32); at.foreach_get("color", c); c = c.reshape(-1, 4)
        _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), False)
        painted = np.array([m.name.startswith("paint") for m in me.materials]+[False]); np_ = len(me.polygons)
        mi = np.empty(np_, np.int32); tot = np.empty(np_, np.int32); lv = np.empty(len(me.loops), np.int32)
        me.polygons.foreach_get("material_index", mi); me.polygons.foreach_get("loop_total", tot); me.loops.foreach_get("vertex_index", lv)
        ok = np.zeros(n, bool); ok[lv] = painted[np.repeat(mi, tot)]
        flat = np.bincount(lab, (c[:, 1] < 0.12) & ok, minlength=lab.max()+1) > 0
        c[:, 1] = np.where(flat[lab], c[:, 1], np.minimum(c[:, 1], 0.44))
        co = np.empty(n*3, np.float32); me.vertices.foreach_get("co", co); W = np.array(o.matrix_world); z = co.reshape(-1, 3) @ W[2, :3]+W[2, 3]
        c[:, 2] = np.clip(z/DUST_TOP, 0, 1)
        dark = np.array([m.name.startswith("black") for m in me.materials]+[False]); hole = np.zeros(n, bool); hole[lv[dark[np.repeat(mi, tot)]]] = True
        c[hole, :3] = (0, 0, 1); at.foreach_set("color", c.ravel())      # bores, vents, hatch wells: no light, wear or dust
k.bake_ao = _bake

# ================================================================= basics
def mtx(loc=(0, 0, 0), rot=(0, 0, 0)):
    return Matrix.Translation(V(loc)) @ Euler([R(a) for a in rot]).to_matrix().to_4x4()

def on(loc, n, fwd=(0, 1, 0)):
    """Frame on a surface: local Z = normal n, local Y = fwd slid onto the surface."""
    n = V(n).normalized(); f = V(fwd); f = (f - n*f.dot(n)).normalized(); s = f.cross(n)
    m = Matrix((s, f, n)).transposed().to_4x4(); m.translation = V(loc); return m

def J(parts, name="p"):
    return k.join(parts, name, (0, 0, 0))

def put(o, loc=(0, 0, 0), rot=(0, 0, 0), M=None):
    """Move a part (or a list of parts, which get joined) from its own frame to where it belongs."""
    if isinstance(o, (list, tuple)): o = J(list(o))
    o.matrix_basis = (M if M is not None else mtx(loc, rot)) @ o.matrix_basis
    return o

def both(o):
    """The part and its mirror image on the other side."""
    if isinstance(o, (list, tuple)): o = J(list(o))
    return [o, k.mirror(o)]

def lerp(a, b, t): return a+(b-a)*t

def _slice(bm, step):
    """Cut big plates into a grid so baked AO, dust and edge wear have vertices to live on."""
    for ax in range(3):
        c = [v.co[ax] for v in bm.verts]; lo, hi = min(c), max(c); n = int(round((hi-lo)/step)); no = V((0, 0, 0)); no[ax] = 1
        for i in range(1, n):
            co = V((0, 0, 0)); co[ax] = lo+(hi-lo)*i/n
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], dist=1e-4, plane_co=co, plane_no=no)

def _tidy(bm):
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng, ngon_method='EAR_CLIP')

def cvx(name, pts, material="paint", bevel=0.012, seg=1, grid=0.0, ang=8):
    """Convex solid around a cloud of corner points - the quickest way to a sloped armour shape."""
    bm = bmesh.new()
    for p in pts: bm.verts.new(V(p))
    r = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    junk = list({g for g in r["geom_interior"]+r["geom_unused"] if isinstance(g, bmesh.types.BMVert)})
    if junk: bmesh.ops.delete(bm, geom=junk, context='VERTS')
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.dissolve_limit(bm, angle_limit=R(1.0), verts=bm.verts[:], edges=bm.edges[:])
    k._bevel(bm, bevel, seg, ang)
    if grid: _slice(bm, grid)
    _tidy(bm); return k.from_bm(bm, name, material)

def planes(name, ps, inside, **kw):
    """Convex solid from half-spaces [(point, outward normal), ...]: every armour face stays perfectly flat."""
    import numpy as np
    from scipy.spatial import HalfspaceIntersection
    A = np.array([[*V(n).normalized(), -V(n).normalized().dot(V(p))] for p, n in ps])
    pts = {tuple(round(float(c), 5) for c in q) for q in HalfspaceIntersection(A, np.array(inside, float)).intersections if np.isfinite(q).all()}
    return cvx(name, sorted(pts), **kw)

def sym(pts):
    """Add the mirrored points."""
    return list(pts)+[(-p[0], p[1], p[2]) for p in pts]

def prof(name, pts, a0, a1, material="paint", bevel=0.012, seg=1, grid=0.0, plane='yz', ang=10):
    """Extrude an outline from a0 to a1 along the plane normal (kit.prism, but off-centre and sliceable)."""
    f = {'yz': lambda a, b, s: (s, a, b), 'xz': lambda a, b, s: (a, s, b), 'xy': lambda a, b, s: (a, b, s)}[plane]
    bm = bmesh.new(); n = len(pts)
    lo = [bm.verts.new(f(a, b, a0)) for a, b in pts]; hi = [bm.verts.new(f(a, b, a1)) for a, b in pts]
    bm.faces.new(lo); bm.faces.new(hi[::-1])
    for i in range(n): bm.faces.new((lo[i], hi[i], hi[(i+1) % n], lo[(i+1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    k._bevel(bm, bevel, seg, ang)
    if grid: _slice(bm, grid)
    _tidy(bm); return k.from_bm(bm, name, material)

def rebevel(ob, w, ang=40, grid=0.0, seg=1):
    """Bevel (and slice) after booleans."""
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(bm, angle_limit=R(1.0), verts=bm.verts[:], edges=bm.edges[:])
    k._bevel(bm, w, seg, ang)
    if grid: _slice(bm, grid)
    _tidy(bm); bm.to_mesh(ob.data); bm.free(); return ob

def bx(size, loc=(0, 0, 0), material="paint", bevel=0.008, rot=(0, 0, 0), taper=None, seg=1):
    return k.box("b", size, loc, material, bevel, seg, rot, None, taper)

def cy(r, l, loc=(0, 0, 0), axis='y', material="metal_dark", seg=12, bevel=0.0, r2=None, rot=(0, 0, 0)):
    return k.cyl("c", r, l, loc, axis, material, r2, seg, bevel, rot)

def la(profile, loc=(0, 0, 0), axis='y', material="metal_dark", seg=16, rot=(0, 0, 0), close=False):
    return k.lathe("l", profile, loc, axis, material, seg, rot, None, close)

def rod(pts, r=0.012, material="metal_dark", seg=5, closed=False):
    return k.pipe("r", pts, r, material, seg, None, True, closed)

def pad(w, l, h, loc=(0, 0, 0), material="paint", c=None, rot=(0, 0, 0)):
    """Plate stuck on a surface: sloped sides, no underside (10 tris). Base centre at loc, w x l in local X/Y, height along Z."""
    a, b, c = w/2, l/2, min(h*.7 if c is None else c, w*.3, l*.3)
    return k.from_data("pd", [(-a, -b, 0), (a, -b, 0), (a, b, 0), (-a, b, 0), (-a+c, -b+c, h), (a-c, -b+c, h), (a-c, b-c, h), (-a+c, b-c, h)], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], material, loc, rot)

def pads(size, spots, material="paint_dark", c=None):
    """The same small plate at several places: spots = [(point, normal, up), ...]"""
    return J([put(pad(*size, material=material, c=c), M=on(p, n, u)) for p, n, u in spots])

def disc(r, loc, axis='y', material="black", seg=10, flip=1):
    """Single-sided lid for muzzles, vents and lamps."""
    return la([(0, 0.002*flip), (r, 0)], loc, axis, material, seg)

def studs(spots, r=0.016, h=0.012, material="paint_dark", seg=5):
    """Bolt heads without undersides. spots = [(point, normal), ...]; h = 0 gives flat dots."""
    bm = bmesh.new()
    for p, n in spots:
        M = on(p, n, (0, 1, 0) if abs(V(n).normalized().y) < 0.9 else (0, 0, 1)); a = []; b = []
        for i in range(seg):
            c, q = math.cos(PI2*i/seg), math.sin(PI2*i/seg); b.append(bm.verts.new(M @ V((c*r*(0.85 if h else 1), q*r*(0.85 if h else 1), h or .0025))))
            if h: a.append(bm.verts.new(M @ V((c*r, q*r, -0.002))))
        for i in range(seg if h else 0): j = (i+1) % seg; bm.faces.new((a[i], a[j], b[j], b[i]))
        bm.faces.new(b)
    return k.from_bm(bm, "studs", material)

def stud_line(p0, p1, n, nrm, r=0.016, h=0.012, material="paint_dark"):
    p0, p1 = V(p0), V(p1); return studs([(p0.lerp(p1, i/max(1, n-1)), nrm) for i in range(n)], r, h, material)

# ================================================================= running gear
_SPOKE = lambda s, a: Matrix.Rotation(a, 4, 'X') @ Matrix(((0, 0, s, 0), (s, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # local Y = radial, Z = outboard
def rwheel(name, r, w, loc, s, root, style="dish", seg=20, material="paint"):
    """Lean double road wheel (~550 tris). s = +1 right side, -1 left side."""
    g, h, rr = w*0.10, w/2, r*0.80
    P = [k.lathe("t", [(0, -s*h*.96), (r, -s*h), (r, -s*g), (rr, 0), (r, s*g), (r, s*(h-0.035)), (r-0.03, s*h), (rr, s*h)], (0, 0, 0), 'x', "rubber", seg, close=False)]
    d = {"dish": [(rr*1.02, .985), (rr*.92, .97), (rr*.82, .30), (rr*.52, .42), (rr*.44, .96), (0, 1.02)],
         "cast": [(rr*1.02, .985), (rr*.90, .97), (rr*.84, .18), (rr*.48, .18), (rr*.40, .96), (0, 1.06)],
         "holes": [(rr*1.02, .985), (rr*.92, .97), (rr*.86, .44), (rr*.48, .44), (rr*.40, .94), (0, 1.02)],
         "ribs": [(rr*1.02, .985), (rr*.90, .97), (rr*.86, .34), (rr*.40, .20), (rr*.34, .92), (0, 1.04)]}[style]
    P.append(k.lathe("d", [(a, s*h*b) for a, b in d], (0, 0, 0), 'x', material, seg, close=False))
    ring = lambda n, q, b, ph=0: [((s*h*b, rr*q*math.cos(a), rr*q*math.sin(a)), (s, 0, 0)) for a in (PI2*(i+ph)/n for i in range(n))]
    if style == "dish": P.append(studs(ring(8, .36, .97), r*.045, .012, "metal_worn"))
    if style == "cast":
        for i in range(6): P.append(put(cvx("sp", sym([(rr*.10, rr*.40, .18*h), (rr*.10, rr*.40, .80*h), (rr*.17, rr*.86, .18*h), (rr*.17, rr*.86, .84*h)]), material, 0), M=_SPOKE(s, PI2*i/6)))
        P.append(studs(ring(6, .31, .99, .5), r*.036, .010, "metal_worn"))
    if style == "holes": P += [studs(ring(8, .67, .44), rr*.125, 0, "black", 8), studs(ring(6, .32, .95), r*.036, .010, "metal_worn")]
    if style == "ribs":
        for i in range(9): P.append(put(bx((.022, rr*.52, .46*h), (0, rr*.62, .42*h), material, 0), M=_SPOKE(s, PI2*i/9)))
    ob = J(P, name); ob.location = V(loc); k.attach(ob, root); return ob

def gear(r0, r1, teeth, t, x, s, material="metal_worn"):
    """Toothed ring; only the outboard face is closed."""
    bm = bmesh.new(); a, b = [], []
    for i in range(teeth):
        for da, rr in ((-.30, r0), (-.15, r1), (.15, r1), (.30, r0)):
            q = PI2*(i+da)/teeth; y, z = rr*math.cos(q), rr*math.sin(q); a.append(bm.verts.new((x-s*t/2, y, z))); b.append(bm.verts.new((x+s*t/2, y, z)))
    n = len(a); bm.faces.new(b)
    for i in range(n): bm.faces.new((a[i], a[(i+1) % n], b[(i+1) % n], b[i]))
    _tidy(bm); return k.from_bm(bm, "gear", material)

def drive_wheel(name, r, w, loc, s, root, teeth=12, material="paint_dark"):
    """Sprocket: two toothed rings on a bolted drum."""
    h = w/2; q = r*0.90
    P = [k.lathe("dr", [(0, -s*h*.86), (q*.80, -s*h*.86), (q*.80, s*h*.86), (q*.62, s*h*.98), (q*.55, s*h*.55), (q*.34, s*h*.55), (q*.30, s*h*1.04), (0, s*h*1.04)], (0, 0, 0), 'x', material, 18, close=False)]
    P += [gear(q*.93, r*1.10, teeth, w*.10, x, s) for x in (-h*.72, h*.72)]
    P.append(studs([((s*h*.92, q*.70*math.cos(a), q*.70*math.sin(a)), (s, 0, 0)) for a in (PI2*i/9 for i in range(9))], r*.055, .014, "metal_worn"))
    ob = J(P, name); ob.location = V(loc); k.attach(ob, root); return ob

def idler_wheel(name, r, w, loc, s, root, spokes=8, material="paint"):
    """Steel idler: two rims with a spoked centre."""
    h, g = w/2, w*.10
    P = [k.lathe("id", [(0, -s*h*.8), (r, -s*h*.86), (r, -s*g), (r*.80, 0), (r, s*g), (r, s*h*.92), (r*.88, s*h*.92), (r*.80, s*h*.30), (r*.42, s*h*.30), (r*.34, s*h*.92), (0, s*h*.98)], (0, 0, 0), 'x', material, 18, close=False)]
    for i in range(spokes): P.append(put(bx((r*.13, r*.50, .50*h), (0, r*.62, .52*h), material, 0), M=_SPOKE(s, PI2*i/spokes)))
    ob = J(P, name); ob.location = V(loc); k.attach(ob, root); return ob

def belt(rear, front, first, last, supports=(), sag=0.0, n_arc=12, step=0.17):
    """Track centre line, clockwise seen from +X, starting on top of the rear wheel. Circles are (y, z, r).
    Unlike kit.belt_path the top run may sag onto supports (return rollers or wheel tops) that lie below the tangent."""
    C = [rear, *supports, front, first, last]; n = len(C); T = []; top = len(supports)+1
    for i in range(n):
        (y1, z1, r1), (y2, z2, r2) = C[i], C[(i+1) % n]; d = math.hypot(y2-y1, z2-z1)
        t = math.atan2(z2-z1, y2-y1) + math.acos(max(-1, min(1, (r1-r2)/d))); T.append(t)
    pts = []
    for i in range(n):
        y, z, r = C[i]; a0, a1 = T[i-1], T[i]
        while a1 > a0+math.pi: a1 -= PI2
        while a1 < a0-1.75*math.pi: a1 += PI2
        if a1 < a0:
            m = max(1, int(n_arc*(a0-a1)/math.pi))
            pts += [(y+r*math.cos(lerp(a0, a1, j/m)), z+r*math.sin(lerp(a0, a1, j/m))) for j in range(m+1)]
        else: pts.append((y+r*math.cos((a0+a1)/2), z+r*math.sin((a0+a1)/2)))
        y2, z2, r2 = C[(i+1) % n]; p = pts[-1]; q = (y2+r2*math.cos(T[i]), z2+r2*math.sin(T[i])); d = math.dist(p, q); m = max(1, int(d/step))
        for j in range(1, m):
            t = j/m; pts.append((lerp(p[0], q[0], t), lerp(p[1], q[1], t) - (sag*4*t*(1-t)*min(1.0, d/1.2) if i < top else 0)))
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, out[-1]) > 0.01: out.append(p)
    return out

def running_gear(root, x, w, thick, link, ys, r, front, rear, drive, style, supports=(), sag=0.0, teeth=12, spokes=8, material="paint", ww=0.86):
    """Tracks, road wheels, then sprocket (n+1) and idler (n+2) on both sides. front/rear = (y, z, r) of the end wheels."""
    hub = r+thick; n = len(ys); t2 = thick/2
    path = belt(*[(c[0], c[1], c[2]+t2) for c in (rear, front, (ys[0], hub, r), (ys[-1], hub, r))], [(c[0], c[1], c[2]+t2) for c in supports], sag)
    kit_belt = k.belt_path
    for s, side in ((-1, 'l'), (1, 'r')):
        for i, y in enumerate(ys): rwheel(f"wheel_{side}{i+1}", r, w*ww, (s*x, y, hub), s, root, style, material=material)
        dr, idl = (front, rear) if drive == "front" else (rear, front)
        drive_wheel(f"wheel_{side}{n+1}", dr[2], w*.92, (s*x, dr[0], dr[1]), s, root, teeth)
        idler_wheel(f"wheel_{side}{n+2}", idl[2], w*.80, (s*x, idl[0], idl[1]), s, root, spokes, material)
        k.belt_path = lambda circles, n_arc=10: path          # kit.track keeps building mesh + scrolling UVs
        k.track(f"track_{side}", [(0, 0, 0)], w, s*x, thick, link, parent=root)
        k.belt_path = kit_belt

def roller(x, y, z, r, w, s):
    """Return roller, static, with its bracket towards the hull."""
    h = w/2
    return J([k.lathe("ro", [(0, -s*h), (r, -s*h), (r, -s*h*.3), (r*.6, 0), (r, s*h*.3), (r, s*h), (r*.75, s*h), (r*.55, s*h*.6), (0, s*h*.6)], (x, y, z), 'x', "paint_dark", 12, close=False), cy(r*.4, w*.9, (x-s*w*.6, y, z), 'x', "paint_dark", 8)])

def swing_arm(x0, x1, y0, z0, y1, z1, r=.075, boss=False):
    """Torsion-bar arm from the hull pivot (y0, z0) towards the wheel hub (y1, z1)."""
    s = 1 if x1 > x0 else -1; xm = x0+s*.09
    return J(([cy(r*1.3, .16, (x0+s*.03, y0, z0), 'x', "paint_dark", 8)] if boss else [])+[cvx("arm", [(xx, y0+sy*r, z0+sz*r) for xx in (xm-.035, xm+.035) for sy in (-1, 1) for sz in (-1, 1)]+[(xx, y1+sy*r*.7, z1+sz*r*.7) for xx in (xm-.035, xm+.035) for sy in (-1, 1) for sz in (-1, 1)], "paint_dark", 0)])

# ================================================================= small fittings (own frame: base on z = 0, facing +Y unless noted)
def handle(p0, p1, up, r=0.011, material="paint_dark"):
    p0, p1, up = V(p0), V(p1), V(up); d = (p1-p0)*0.12
    return rod([p0-up*.1, p0+up+d*.6, p1+up-d*.6, p1-up*.1], r, material)

def periscope(w=.17, d=.12, h=.085, material="paint_dark"):
    return J([prof("pe", [(-d/2, 0), (d/2, 0), (d/2, h*.92), (d/2-.014, h), (-d/2+.03, h), (-d/2, h*.45)], -w/2, w/2, material, 0), put(pad(w*.80, h*.52, .008, material="lens", c=.004), M=on((0, d/2, h*.50), (0, 1, 0), (0, 0, 1)))])

def window(w, h, loc=(0, 0, 0), glass="lens"):
    """Sight window lying on z = 0: a dark backing (glass is see-through in the game) under the tinted pane."""
    return J([pad(w+.024, h+.024, .008, loc, "black", .003), pad(w, h, .008, V(loc)+V((0, 0, .008)), glass, .003)])

def era(w=.31, h=.18, t=.075, material="paint", stamp=True):
    """Reactive armour brick, optionally with a stamped lid; no underside (18 / 34 tris)."""
    a, b, c = w/2, h/2, .013
    ring = lambda i, z: [(-a+i, -b+i, z), (a-i, -b+i, z), (a-i, b-i, z), (-a+i, b-i, z)]
    rs = [ring(0, 0), ring(0, t-c), ring(c, t)]+([ring(c+.022, t), ring(c+.031, t-.009)] if stamp else []); m = len(rs)-1; vs = [p for q in rs for p in q]
    return k.from_data("era", vs, [(i*4+j, i*4+(j+1) % 4, i*4+4+(j+1) % 4, i*4+4+j) for i in range(m) for j in range(4)]+[(m*4, m*4+1, m*4+2, m*4+3)], material)

def lamp(r=.10, d=.13, glass="light_white", body="paint_dark", seg=12):
    """Round headlamp, lens at y = 0 looking along +Y."""
    return J([la([(0, -d), (r*.6, -d*.95), (r, -d*.35), (r, .012), (r*.84, .012), (r*.82, -.012)], material=body, seg=seg), la([(r*.82, -.012), (0, .014)], material=glass, seg=seg)]+([disc(r*.84, (0, -.045, 0), 'y', "black", seg)] if glass in ("glass", "lens") else []))

def lamp_guard(w, h, d, r=.013, material="paint_dark"):
    """Bent-bar cage in front of a lamp: base corners on z = 0, d deep in Y."""
    P = [rod([(sx*w/2, -d/2, 0), (sx*w/2, -d/2, h*.92), (sx*w/2, d/2-.03, h), (sx*w/2, d/2, h*.88), (sx*w/2, d/2, 0)], r, material) for sx in (-1, 1)]
    return J(P+[rod([(-w/2, d/2, h*q), (w/2, d/2, h*q)], r, material) for q in (.30, .88)]+[rod([(0, d/2, h*.30), (0, d/2, h*.88)], r, material)])

def smoke_tube(r=.052, l=.27, material="paint_dark"):
    """Grenade discharger along +Y from its base."""
    return J([la([(r*.78, 0), (r*.78, l*.25), (r, l*.31), (r, l), (r*.80, l)], material=material, seg=9), la([(r*.80, l), (r*.76, l-.025), (0, l-.02)], material="rubber", seg=9)])

def tie_down(r=.05, material="metal_worn"):
    """Lifting ring standing on z = 0 in the YZ plane."""
    return J([rod([(0, r*1.05*math.cos(a), r*.75+r*math.sin(a)) for a in (PI2*i/8 for i in range(8))], r*.23, material, 5, True), pad(r*1.0, r*2.3, r*.4)])

def shackle(r=.055, material="metal_dark"):
    """Tow shackle hanging in the XZ plane under y = 0, pin along X."""
    return J([rod([(-r, 0, .02), (-r*1.12, 0, -r*.9), (-r*.62, 0, -r*1.9), (r*.62, 0, -r*1.9), (r*1.12, 0, -r*.9), (r, 0, .02)], r*.30, material, 6), cy(r*.36, r*3.0, (0, 0, 0), 'x', "metal_worn", 6)])

def tow_hook(material="metal_dark"):
    """Open hook bolted to a plate behind it (y = 0), pointing along +Y."""
    return J([prof("hk", [(0, -.07), (.10, -.075), (.16, -.04), (.17, .03), (.13, .075), (.085, .07), (.10, .03), (.09, .0), (.05, .0), (.03, .07), (0, .07)], -.034, .034, material, 0), put(pad(.18, .21, .022, material="paint"), M=on((0, 0, 0), (0, 1, 0), (0, 0, 1))), studs([((x, .02, z), (0, 1, 0)) for x in (-.062, .062) for z in (-.07, .07)], .014, .012, "metal_worn")])

def cable(pts, r=.018, eyes=True, material="metal_worn", n=4, ends=.07):
    """Tow rope through control points (Catmull-Rom) with an eye at each end."""
    P = [V(p) for p in pts]; P = [P[0]*2-P[1]]+P+[P[-1]*2-P[-2]]; o = []
    for i in range(1, len(P)-2):
        a, b, c, d = P[i-1:i+3]
        for j in range(n): t = j/n; o.append(0.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    o.append(P[-2]); out = [rod(o, r, material)]
    if eyes:
        for p, q in ((o[0], o[1]), (o[-1], o[-2])):
            d = (p-q).normalized(); u = d.cross(V((0, 0, 1))); u = u.normalized() if u.length > .1 else V((1, 0, 0)); c = p+d*ends
            out.append(rod([c+d*ends*math.cos(a)+u*ends*.62*math.sin(a) for a in (PI2*i/8 for i in range(8))], r*1.05, "metal_dark", 5, True)); out.append(rod([p-d*.09, p+d*.01], r*1.7, "metal_dark", 6))
    return J(out)

def grille(w, l, n, along='x', h=.05, tilt=38, material="metal_dark", frame="paint", back="black"):
    """Louvre panel lying on z = 0, w (X) by l (Y); slats run along `along`."""
    f = .045; P = [pad(w-.03, l-.03, .006, material=back, c=.004)]
    P += [pad(w, f, h, (0, s*(l-f)/2, 0), frame, .010) for s in (-1, 1)]+[pad(f, l-f, h, (s*(w-f)/2, 0, 0), frame, .010) for s in (-1, 1)]
    span, run = ((w-1.6*f)/2, l-2*f) if along == 'x' else ((l-1.6*f)/2, w-2*f); pitch = run/n; bm = bmesh.new(); c, q = math.cos(R(tilt))*pitch*.62, math.sin(R(tilt))*pitch*.62
    for i in range(n):
        m = -run/2+pitch*(i+.5); z = h*.45; row = [(m-c, z-q), (m+c, z+q), (m+c, z+q-.014), (m-c, z-q-.014)]; row = [(a, max(b, .008)) for a, b in row]
        A, B = ([bm.verts.new((e, a, b) if along == 'x' else (a, e, b)) for a, b in row] for e in (-span, span))
        for j in (0, 1): bm.faces.new((A[j], B[j], B[j+1], A[j+1]) if along == 'x' else (A[j+1], B[j+1], B[j], A[j]))
    me = k.bpy.data.meshes.new("sl"); bm.normal_update()
    for f_ in bm.faces:
        if f_.normal.z < -.01 or (abs(f_.normal.z) <= .01 and (f_.normal.y if along == 'x' else f_.normal.x) < 0): f_.normal_flip()
    bm.to_mesh(me); bm.free(); me.materials.append(k.mat(material)); o = bpy.data.objects.new("sl", me); bpy.context.scene.collection.objects.link(o); P.append(o)
    return J(P)

def bin_(sx, sy, sz, face=(0, 1), latches=2, material="paint", lid=True, grip=False):
    """Stowage bin sitting on z = 0; latches on the side given by face = (x, y)."""
    P = [bx((sx, sy, sz), (0, 0, sz/2), material, .014)]
    if lid: P.append(bx((sx+.022, sy+.022, .045), (0, 0, sz-.012), material, .010))
    fx, fy = face; L, D = (sx, sy) if fy else (sy, sx)
    for i in range(latches):
        c = L*((i+.5)/latches-.5); P.append(put(pad(.05, .09, .024, material="metal_dark"), M=on((c, fy*(D/2+.002), sz-.06) if fy else (fx*(D/2+.002), c, sz-.06), (fx, fy, 0), (0, 0, 1))))
    if grip:
        p = V((0, fy*D/2, sz*.45)) if fy else V((fx*D/2, 0, sz*.45)); t = V((.07, 0, 0)) if fy else V((0, .07, 0)); P.append(handle(p-t, p+t, V((fx, fy, 0))*.035, .009))
    return J(P)

def tarp(l, r, material="canvas", straps=3, seg=12, axis='x'):
    """Rolled tarpaulin / bedroll with straps."""
    h = l/2; P = [la([(0, -h+.02), (r*.45, -h+.012), (r*.50, -h), (r*.90, -h), (r, -h+.03), (r, h-.03), (r*.90, h), (r*.50, h), (r*.45, h-.012), (0, h-.02)], axis=axis, material=material, seg=seg)]
    for i in range(straps): c = l*((i+.5)/straps-.5); P.append(la([(r*1.0, c-.026), (r*1.07, c-.018), (r*1.07, c+.018), (r*1.0, c+.026)], axis=axis, material="gear_dark", seg=seg))
    return J(P)

def sack(sx, sy, sz, material="gear", straps=2, flap=True):
    """Stuffed rucksack / kit bag on z = 0."""
    P = [bx((sx, sy, sz), (0, 0, sz/2), material, min(sx, sy, sz)*.26, taper=(.88, .84), seg=2)]
    if flap: P.append(bx((sx*.90, sy*.88, sz*.18), (0, 0, sz*.95), material, .03, taper=(.86, .8)))
    for i in range(straps): c = sx*((i+.5)/straps-.5)*.9; P.append(bx((.035, sy*1.03, sz*.99), (c, 0, sz*.51), "gear_dark", 0, taper=(1, .85)))
    return J(P)

def ammo_can(material="polymer_green"):
    return J([bx((.15, .29, .19), (0, 0, .095), material, .010), bx((.162, .302, .035), (0, 0, .185), material, .008), handle((0, -.06, .20), (0, .06, .20), (0, 0, .035), .008), put(pad(.05, .09, .018, material="metal_dark"), M=on((0, .146, .14), (0, 1, 0), (0, 0, 1)))])

def drum(r, l, material="paint", straps=(), seg=16):
    """Oil/fuel drum lying along X, with optional steel straps."""
    h = l/2; q = l/6; p = [(0, -h+.03), (r*.88, -h+.03), (r*.93, -h), (r, -h+.02)]
    for c in (-q, q): p += [(r*.985, c-.035), (r*1.045, c), (r*.985, c+.035)]
    return J([la(p+[(r, h-.02), (r*.93, h), (r*.88, h-.03), (0, h-.03)], axis='x', material=material, seg=seg)]+[la([(r*.99, c-.032), (r*1.075, c-.024), (r*1.075, c+.024), (r*.99, c+.032)], axis='x', material="metal_worn", seg=seg) for c in straps])

def antenna(h=1.7, lean=6, material="metal_dark"):
    c, s = math.cos(R(lean)), math.sin(R(lean)); q = lambda t: (0, -s*t - .05*(t/h)**2*h, .16+c*t)
    return J([cy(.045, .07, (0, 0, .035), 'z', "paint_dark", 8), la([(.022, .07), (.034, .09), (.022, .11), (.034, .13), (.014, .17)], axis='z', material="rubber", seg=7), rod([q(0), q(h*.35), q(h*.7), q(h)], [.011, .009, .007, .005], material)])

def shovel(l=1.0):
    """Flat on z = 0, blade towards +Y."""
    return J([rod([(0, -l*.5, .025), (0, l*.18, .025)], .018, "wood", 6), rod([(-.06, -l*.5, .025), (.06, -l*.5, .025)], .015, "wood"), prof("bl", [(-.10, l*.16), (-.10, l*.40), (-.05, l*.5), (.05, l*.5), (.10, l*.40), (.10, l*.16), (.03, l*.12), (-.03, l*.12)], .014, .030, "metal_dark", 0, plane='xy')])

def pickaxe(l=.9):
    return J([rod([(0, -l*.5, .028), (0, l*.46, .028)], .019, "wood", 6), rod([(-.27, l*.33, .028), (-.13, l*.43, .028), (0, l*.45, .028), (.13, l*.43, .028), (.27, l*.33, .028)], [.007, .020, .030, .020, .007], "metal_dark")])

def sledge(l=.85):
    return J([rod([(0, -l*.5, .03), (0, l*.46, .03)], .018, "wood", 6), bx((.17, .075, .075), (0, l*.45, .038), "metal_dark", .010)])

def crowbar(l=1.1):
    return rod([(0, -l*.5, .02), (0, l*.40, .02), (.02, l*.47, .03), (.07, l*.50, .045)], .014, "metal_worn")

def axe(l=.75):
    return J([rod([(0, -l*.5, .025), (0, l*.46, .025)], .017, "wood", 6), prof("ax", [(-.03, l*.36), (.03, l*.38), (.14, l*.32), (.15, l*.52), (.03, l*.47), (-.03, l*.47)], .010, .042, "metal_dark", 0, plane='xy')])

def clamps(spots, rot=(0, 0, 0)):
    """Spring clips holding tools down."""
    return [put(pad(.09, .045, .06, material="gear_dark", c=.012), p, rot) for p in spots]

def extinguisher():
    return J([la([(0, -.20), (.055, -.20), (.062, -.18), (.062, .14), (.035, .18), (.018, .19), (.018, .23), (0, .23)], (0, 0, .065), 'y', "red", 10), pad(.10, .03, .135, (0, .02, 0), "gear_dark"), bx((.03, .10, .03), (0, .24, .085), "metal_dark", 0)])

def spare_links(n, w=.33, pitch=.145):
    """Spare track links held by a strap: a row along X, w across, flat on z = 0."""
    P = [bx((pitch-.02, w, .05), (pitch*(i-(n-1)/2), 0, .025), "metal_worn", .010) for i in range(n)]
    P += [pad(pitch*.52, w*.40, .014, (pitch*(i-(n-1)/2), q*w*.24, .049), "rubber") for i in range(n) for q in (-1, 1)]
    return J(P+[pad(n*pitch+.08, .035, .062, material="paint_dark", c=.006)])

def mudflap(w, h, t=.02, material="rubber"):
    """Hangs down from z = 0 with a stiffening strip."""
    return J([bx((w, t, h), (0, 0, -h/2), material, .006), bx((w*.98, t+.022, .05), (0, 0, -.022), "paint_dark", 0), studs([((w*(i/3-.5)*.8, t/2+.011, -.022), (0, 1, 0)) for i in range(4)], .013, .008, "metal_worn")])

def basket(w, l, h, bars=2, posts=4, r=.014, floor=True, material="paint_dark"):
    """Stowage rack: w along X, l along Y, open towards +Y, floor on z = 0."""
    P = []
    for i in range(bars+1): z = h*i/bars; P.append(rod([(-w/2, l/2, z), (-w/2, -l/2+.05, z), (-w/2+.05, -l/2, z), (w/2-.05, -l/2, z), (w/2, -l/2+.05, z), (w/2, l/2, z)], r if i < bars else r*1.25, material))
    P += [rod([(x, -l/2, 0), (x, -l/2, h)], r, material) for x in (lerp(-w/2+.05, w/2-.05, i/(posts-1)) for i in range(posts))]
    for s in (-1, 1): P += [rod([(s*w/2, y, 0), (s*w/2, y, h)], r, material) for y in (-l/2+.07, l/2-.03)]
    if floor: P += [bx((w*.98, .035, .012), (0, lerp(-l/2+.05, l/2-.05, i/4), 0), material, 0) for i in range(5)]+[bx((.035, l*.97, .010), (lerp(-w/2+.2, w/2-.2, i/3), 0, 0), material, 0) for i in range(4)]
    return J(P)

def lid(r, t=.055, material="paint", grip=True, seg=18):
    """Round hatch lid centred on the origin, hinge at the rear."""
    P = [la([(0, t*1.15), (r*.55, t*1.15), (r*.62, t*.92), (r*.92, t*.84), (r, t*.4), (r, -.01)], axis='z', material=material, seg=seg), la([(r, -.01), (0, -.012)], axis='z', material="paint_dark", seg=seg)]
    if grip: P.append(handle((-.07, r*.62, t*.9), (.07, r*.62, t*.9), (0, 0, .045), .010))
    return J(P+[pad(.065, .15, .04, (s*r*.42, -r*.92, t*.62), "paint_dark") for s in (-1, 1)]+[cy(.020, r*1.25, (0, -r*1.02, t*.8), 'x', "metal_dark", 6)])

def collar(r, h, wall=.045, material="paint", seg=18, loc=(0, 0, 0)):
    """Coaming under a hatch: ring with a sloped outside and a dark well."""
    return J([la([(r+wall*1.5, 0), (r+wall, h*.8), (r+wall*.7, h), (r, h), (r, .02)], loc, 'z', material, seg), disc(r*1.01, V(loc)+V((0, 0, .02)), 'z', "black", 12)])

def rounds(p0, p1, n, sagz=-.03, l=.12, r=.014):
    """A few linked cartridges hanging from the feed tray to the box; they lie along Y."""
    P = []
    for i in range(n):
        t = i/(n-1); p = V(p0).lerp(V(p1), t)+V((0, 0, sagz*4*t*(1-t)))
        P.append(la([(0, -l*.5), (r, -l*.5), (r, l*.12), (r*.55, l*.22)], p, 'y', "brass", 5)); P.append(la([(r*.55, l*.22), (0, l*.5)], p, 'y', "copper", 5))
    return J(P)

# ================================================================= machine guns (trunnion at the origin, bore along +Y)
def mg_east():
    """12.7 mm heavy MG, NSV/Kord class. Muzzle at y = 1.24."""
    P = [prof("rc", [(-.44, -.055), (.24, -.065), (.24, .055), (-.28, .070), (-.44, .035)], -.056, .056, "metal_dark", .010),
         pad(.098, .36, .032, (0, -.06, .062), "metal_dark", .012), bx((.13, .20, .07), (0, -.02, .012), "metal_dark", .010),
         la([(.036, .22), (.040, .24), (.040, .34), (.028, .37), (.026, .70), (.031, .71), (.031, .75), (.024, .76), (.024, 1.05), (.036, 1.06), (.054, 1.23), (.052, 1.24), (.040, 1.24), (.022, 1.12), (0, 1.12)], material="metal_dark", seg=10),
         rod([(0, .22, -.045), (0, .72, -.045), (0, .73, 0)], .014, "metal_worn"), bx((.012, .02, .07), (0, .98, .055), "metal_dark", 0),
         rod([(.045*math.cos(a), .05, .150+.045*math.sin(a)) for a in (PI2*i/8 for i in range(8))], .007, "metal_dark", 4, True), rod([(0, .05, .09), (0, .05, .11)], .008, "metal_dark", 4), bx((.13, .03, .10), (0, -.45, -.005), "metal_dark", 0)]
    for s in (-1, 1): P += [rod([(s*.065, -.45, .045), (s*.068, -.55, .045), (s*.068, -.56, -.06), (s*.065, -.45, -.06)], .013, "polymer_black"), bx((.020, .44, .055), (s*.080, -.02, -.085), "paint_dark", 0)]
    return P+[bx((.18, .16, .035), (0, .0, -.115), "paint_dark", 0), bx((.13, .36, .24), (-.17, -.04, -.10), "paint_dark", .012), bx((.142, .372, .030), (-.17, -.04, .022), "paint_dark", .008), rounds((-.13, .02, .035), (-.06, .02, .035), 4, .02), rod([(.056, -.16, .0), (.11, -.16, .0)], .012, "metal_worn")]

def mg_west():
    """.50 heavy MG, M2 class. Muzzle at y = 1.19."""
    P = [bx((.108, .60, .150), (0, -.12, -.004), "metal_dark", .010), pad(.100, .34, .034, (0, -.03, .070), "metal_dark", .012), bx((.125, .10, .11), (0, .13, .0), "metal_dark", .010),
         la([(.046, .17), (.048, .19), (.048, .50), (.040, .52), (.027, .53), (.025, 1.10), (.036, 1.105), (.036, 1.18), (.030, 1.19), (.017, 1.19), (.017, 1.13), (0, 1.13)], material="metal_dark", seg=10),
         bx((.115, .024, .135), (0, -.425, -.004), "metal_dark", 0), rod([(.055, -.12, -.01), (.115, -.12, -.01), (.115, -.12, .035)], .012, "metal_worn"), bx((.012, .02, .06), (0, .50, .075), "metal_dark", 0), bx((.05, .016, .055), (0, -.30, .105), "metal_dark", 0),
         studs([((.047*math.cos(a), y, .047*math.sin(a)), (math.cos(a), 0, math.sin(a))) for y in (.24, .31, .38, .45) for a in (R(-18), R(18), R(54), R(90), R(126), R(162), R(198))], .013, 0, "black")]
    for s in (-1, 1): P += [rod([(s*.050, -.43, .050), (s*.058, -.52, .050), (s*.058, -.52, -.055), (s*.050, -.43, -.055)], .010, "metal_dark"), cy(.019, .10, (s*.058, -.522, -.002), 'z', "polymer_black", 7), bx((.018, .40, .06), (s*.072, -.08, -.085), "paint_dark", 0)]
    return P+[bx((.16, .16, .035), (0, -.04, -.115), "paint_dark", 0), bx((.15, .30, .20), (-.175, .0, -.10), "polymer_green", .010), bx((.160, .31, .030), (-.175, .0, .003), "polymer_green", .008), rounds((-.15, .02, .035), (-.06, .02, .040), 5, .025)]

def pintle(h=.58, y=.55):
    """Fork in front of a cupola (base of the ring at z = 0) that carries a heavy MG; trunnion at (0, y, h)."""
    return [cvx("fork", [(s*x, a, b) for x in (.105, .135) for a, b in ((y-.17, .05), (y+.05, .05), (y+.055, h+.04), (y-.05, h+.04))], "paint_dark", 0) for s in (-1, 1)]+[bx((.25, .13, .04), (0, y-.05, .20), "paint_dark", .008), cy(.028, .30, (0, y, h), 'x', "metal_worn", 8)]

def mg_node(parts, h, cup, muzzle, parent):
    """gun2 + muzzle2 on the pintle of a station whose origin is cup. The gun sits .10 ahead of the trunnion so its grips clear the hatch at +55 deg."""
    g = node([put(parts, (0, .10, 0))], "gun2", cup+V((0, .55, h)), parent); mark("muzzle2", (0, muzzle+.10, 0), g, rel=g); return g

def mg_light():
    """7.62 mm GPMG for loaders and coax dressing. Muzzle at y = .86."""
    return [bx((.075, .42, .11), (0, -.08, 0), "metal_dark", .008), pad(.070, .22, .026, (0, -.02, .052), "metal_dark", .008), bx((.055, .26, .10), (0, -.40, -.012), "polymer_black", .018), bx((.04, .06, .13), (0, -.17, -.11), "polymer_black", .010, (12, 0, 0)),
         la([(.024, .12), (.026, .14), (.020, .20), (.018, .72), (.027, .73), (.027, .85), (.015, .86), (0, .82)], material="metal_dark", seg=8), rod([(0, .12, -.035), (0, .48, -.035)], .012), rod([(0, .30, .02), (.0, .30, .075), (0, .22, .080)], .008),
         bx((.12, .16, .15), (-.105, .0, -.07), "polymer_green", .010), rounds((-.10, .02, .03), (-.04, .02, .035), 3, .015, .08, .010)]

# ================================================================= scene assembly
def rig(name):
    k.reset(); return k.empty(name)

def node(parts, name, loc, parent):
    """Join parts that were built around the origin into a pivot node at world position loc."""
    ob = k.join(parts, name, (0, 0, 0)); ob.location = V(loc); return k.attach(ob, parent)

def mark(name, loc, parent, rot=(0, 0, 0), rel=None):
    """Marker; loc is relative to `rel` (an object) when given."""
    if rel is not None: bpy.context.view_layer.update(); loc = rel.matrix_world.translation+V(loc)
    return k.empty(name, loc, rot, parent)

BACK, LEFT, RIGHT, UP = (0, 0, 180), (0, 0, 90), (0, 0, -90), (90, 0, 0)

def cols(root, *clouds):
    for i, pts in enumerate(clouds):
        o = cvx(f"col_{i+1}", pts, "black", 0); k.attach(o, root)
        assert len(o.data.vertices) <= 24 and min((o.matrix_world @ v.co).z for v in o.data.vertices) >= .249, f"col_{i+1}: {len(o.data.vertices)} verts"

def cbox(x0, x1, y0, y1, z0, z1): return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]

def finish(name, required, pivots, seats, max_tris=32000, coax=True):
    gear_ = [o.name for o in bpy.data.objects if o.name.startswith(("wheel_", "track_"))]
    k.check(required=["hull", "turret", "gun", "muzzle", "optic_gunner", "optic_driver", "optic_commander", "engine", "fuel", "ammo", "exhaust_1", "light_head_l", "light_head_r", "light_tail_l", "light_tail_r", "exit_l", "exit_r", "exit_back", "col_1", "track_l", "track_r", "wheel_l1", "wheel_r1"]+["muzzle_coax"]*coax+seats+list(required), pivots=["turret", "gun"]+gear_+list(pivots), max_tris=max_tris)
    k.export(os.path.join(OUT, name+".glb"), ao_dist=.6, ground=0.0)


# ================================================================= shared vehicle pieces
def hatch_node(name, r, loc, parent, **kw):
    """Round hatch as its own node, pivot on the hinge at its rear edge. loc = centre of the hatch (world)."""
    return node([put(lid(r, **kw), (0, r*1.02, 0))], name, V(loc)-V((0, r*1.02, 0)), parent)

def fuel_cell(w, l, h, ribs=3, cap=True):
    """Fender fuel cell with pressed ribs, on z = 0."""
    P = [bx((w, l, h), (0, 0, h/2), "paint", .022)]+[pad(w*.80, .07, .020, (0, l*((i+.5)/ribs-.5), h-.002)) for i in range(ribs)]
    if cap: P.append(cy(.052, .05, (w*.24, l*.40, h+.012), 'z', "paint_dark", 9))
    return J(P+[bx((w+.012, .035, h+.012), (0, s*l*.33, h/2), "paint_dark", 0) for s in (-1, 1)])

def arc_bin(a0, a1, r_in, r_out, z0, z1, n=4, material="paint", latches=2, lid_=True):
    """Box bent around a turret. Angles in degrees clockwise from the front; radii are functions of the angle."""
    A = [lerp(a0, a1, i/n) for i in range(n+1)]; pt = lambda a, r: (r*math.sin(R(a)), r*math.cos(R(a)))
    out = lambda e: [pt(a+(e/1.2*57*(-1 if i == 0 else 1 if i == n else 0)), r_out(a)+e) for i, a in enumerate(A)]+[pt(a, r_in(a)) for a in A[::-1]]
    P = [prof("ab", out(0), z0, z1, material, .014, plane='xy')]
    if lid_: P.append(prof("al", out(.014), z1-.035, z1+.014, material, 0, plane='xy'))
    for i in range(latches):
        a = lerp(a0, a1, (i+.5)/latches); x, y = pt(a, r_out(a)*math.cos(R((a1-a0)/n/2))+.004); P.append(put(pad(.055, .10, .026, material="metal_dark"), M=on((x, y, z1-.06), (x, y, 0), (0, 0, 1))))
    return J(P)

def curve(table):
    """Smooth periodic-free interpolation of [(x, y), ...]."""
    def f(x):
        x = abs((x+180) % 360-180) if x > table[-1][0] or x < table[0][0] else x
        for (x0, y0), (x1, y1) in zip(table, table[1:]):
            if x0 <= x <= x1: t = (x-x0)/(x1-x0); t = t*t*(3-2*t)*.5+t*.5; return lerp(y0, y1, t)
        return table[-1][1]
    return f

def polar_shell(name, outline, rings, seg=40, material="paint"):
    """Cast turret: horizontal rings of (z, scale of outline) or (z, radius, 0) for a true circle."""
    secs = []
    for q in rings:
        z = q[0]; secs.append([((q[1] if len(q) > 2 else q[1]*outline(360*i/seg))*math.sin(PI2*i/seg), (q[1] if len(q) > 2 else q[1]*outline(360*i/seg))*math.cos(PI2*i/seg), z) for i in range(seg)])
    return k.loft(name, secs, material)

def radial(a, r, z, pitch):
    """Frame on a turret wall at angle a (deg, clockwise from front): Z outwards, tilted up by pitch, Y up."""
    c = math.cos(R(pitch)); return on((r*math.sin(R(a)), r*math.cos(R(a)), z), (math.sin(R(a))*c, math.cos(R(a))*c, math.sin(R(pitch))), (0, 0, 1))

def barrel(profile, bore=.07, seg=18, material="paint"):
    """Gun tube from (radius, y) pairs; the last pair is the muzzle face."""
    y = profile[-1][1]; return J([la(list(profile)+[(bore, y), (bore, y-.16)], material=material, seg=seg), disc(bore, (0, y-.15, 0), 'y', "black", seg)])

def wall(p, q, z, lean, s=1):
    """Half-space for planes(): turret wall through the plan points p -> q (clockwise from the front, right side) at height z, leaning in."""
    d = (q[0]-p[0], q[1]-p[1]); m = V((-d[1], d[0], 0)).normalized()*math.cos(R(lean)); return ((s*p[0], p[1], z), (s*m.x, m.y, math.sin(R(lean))))

def skirt(s, x, y0, y1, z0, z1, n, t=.022, grid=.4, material="paint", bolts=True, cuts=None):
    """Row of side skirt panels from y0 (front) back to y1. cuts = {panel: outline override [(y, z)...]}"""
    P = []; L = (y0-y1)/n
    for i in range(n):
        a, b = y0-L*i-.008, y0-L*(i+1)+.008; pts = (cuts or {}).get(i, [(a, z1), (a, z0), (b, z0), (b, z1)])
        P.append(prof("sk", pts, s*x, s*(x+t), material, min(.008, t*.3), grid=grid))
        if bolts: P.append(stud_line((s*(x+t), a-.10, z1-.05), (s*(x+t), b+.10, z1-.05), 3, (s, 0, 0), .020, .014))
    return J(P)

# ================================================================= T-72 / T-80 class main battle tank
def tank_east():
    root = rig("tank_east"); H = []
    TX, TW, TH = 1.39, .56, .065; r = .375; ys = [2.02-.85*i for i in range(6)]
    running_gear(root, TX, TW, TH, .145, ys, r, (2.86, .70, .29), (-3.00, .72, .33), "rear", "cast", [(y, .905, .11) for y in (-1.8, -.35, 1.15)], .035, 12)
    # hull tub, fenders, skirts
    H.append(prof("tub", [(3.42, .93), (3.36, 1.00), (2.24, 1.40), (-3.24, 1.40), (-3.31, 1.32), (-3.36, .86), (-2.95, .47), (2.72, .47)], -1.06, 1.06, bevel=.022, grid=.42))
    for y in ys: H += [swing_arm(s*1.02, s*(TX-.10), y+.36, .60, y, r+TH, .06) for s in (-1, 1)]
    for s in (-1, 1):
        H.append(prof("fender", [(-3.36, 1.135), (2.92, 1.135), (3.28, 1.05), (3.46, .90), (3.485, .915), (3.30, 1.078), (2.93, 1.163), (-3.36, 1.163)], s*1.05, s*1.705, bevel=.006, grid=.5))
        H.append(put(mudflap(.60, .28), (s*1.38, 3.475, .925), (-4, 0, 0))); H.append(put(mudflap(.60, .42), (s*1.38, -3.40, 1.15), BACK))
        H.append(skirt(s, 1.700, 3.02, -2.98, .66, 1.170, 5, grid=.5))
        for i in range(7): H += [put(era(.295, .20, .07, stamp=False), M=on((s*1.722, 2.84-.315*i, z), (s, 0, 0), (0, 0, 1))) for z in (.80, 1.02)]
    # glacis: reactive bricks, splash board, lamps, hooks, folded dozer blade
    n = V((0, .336, .942)); gl = lambda x, q, h=0: V((x, 3.36-.942*q, 1.00+.336*q))+n*h
    for j, q in enumerate((.145, .360, .575, .790)):
        H += [put(era(.315, .195, .07), M=on(gl(x, q), n)) for x in ((i-2.5)*.335 for i in range(6)) if j < 2 or abs(x) < .8]
    for s in (-1, 1):
        H.append(k.plate("splash", [gl(0, .925, -.02), gl(s*1.0, 1.06, -.02), gl(s*1.0, 1.06, .13), gl(0, .925, .13)], .018, "paint", .005))
        H.append(put([put(lamp(.100, .15), (0, .02, .125)), lamp_guard(.30, .245, .26)], gl(s*.86, .66), (0, 0, -s*4)))
        H.append(put(tow_hook(), (s*.70, 3.395, .90))); H.append(put(bx((.07, .07, .09), (0, 0, .04), "light_amber", .012), (s*1.60, 3.20, 1.10)))
    H.append(put([bx((1.80, .60, .03), (0, 0, .02), "paint", .008)]+[pad(.075, .54, .05, (x, 0, .034)) for x in (-.8, -.48, -.16, .16, .48, .8)]+[bx((1.86, .06, .06), (0, -.30, .03), "metal_worn", .012)], M=on((0, 3.07, .70), (0, .549, -.836))))
    # driver
    H.append(collar(.285, .045, .05, loc=(0, 1.86, 1.395))); hatch_node("hatch_driver", .28, (0, 1.86, 1.435), root)
    H.append(put(periscope(.26, .13, .10), (0, 2.19, 1.395))); H += [put(periscope(.17, .12, .09), (s*.33, 2.06, 1.395), (0, 0, -s*38)) for s in (-1, 1)]
    # fender stowage: fuel cells right; cells, bins and the exhaust left
    H += [put(fuel_cell(.60, 1.06, .245), (1.385, 1.98-1.10*i, 1.163)) for i in range(4)]+[put(bin_(.58, .60, .22, (1, 0), 2), (1.38, -2.80, 1.163))]
    H += [put(fuel_cell(.60, 1.02, .245), (-1.385, 2.00, 1.163)), put(bin_(.58, .92, .225, (-1, 0), 3), (-1.38, 1.00, 1.163)), put(bin_(.58, .92, .225, (-1, 0), 3), (-1.38, .04, 1.163)), put(fuel_cell(.60, 1.10, .245), (-1.385, -1.01, 1.163)), put(bin_(.56, .55, .20, (-1, 0), 1), (-1.38, -2.86, 1.163))]
    H.append(cvx("exh", [(x, y, z) for x, z in ((-1.06, 1.163), (-1.06, 1.45), (-1.66, 1.42), (-1.70, 1.163)) for y in (-1.62, -2.54)], bevel=.016)); H.append(put(grille(.70, .20, 4, 'x', .04, 35), M=on((-1.688, -2.08, 1.29), (-1, 0, .15), (0, 0, 1))))
    H.append(cable([(-1.60, 2.42, 1.43), (-1.62, 1.6, 1.43), (-1.60, .5, 1.42), (-1.62, -.6, 1.43), (-1.60, -1.40, 1.43)], .021)); H += clamps([(-1.61, y, 1.405) for y in (1.85, .55, -.75)])
    H.append(put(shovel(1.0), (1.55, .98, 1.415))); H.append(put(crowbar(1.2), (1.24, -.15, 1.415))); H += clamps([(1.55, .72, 1.405), (1.24, .1, 1.405), (1.24, -.5, 1.405)])
    # engine deck
    H.append(bx((1.98, .38, .03), (0, -1.60, 1.41), "paint", .008)); H += [stud_line((-.92, y, 1.425), (.92, y, 1.425), 8, (0, 0, 1), .018) for y in (-1.46, -1.74)]
    H.append(put(grille(1.98, .52, 6), (0, -2.09, 1.395)))
    for s in (-1, 1): H += [put(grille(.97, .66, 7), (s*.50, -2.72, 1.395)), cy(.095, .05, (s*.70, -1.60, 1.44), 'z', "paint_dark", 12), put(tie_down(.055), (s*.98, -3.14, 1.40))]
    H.append(bx((2.0, .10, .028), (0, -3.13, 1.41), "paint", .006))
    # stern: drums on brackets, unditching log, lights
    for s in (-1, 1):
        H.append(put(drum(.265, .90, straps=(-.30, .30)), (s*.50, -3.68, 1.06)))
        H += [cvx("arm", [(s*x+dx, y, z) for dx in (-.025, .025) for y, z in ((-3.30, 1.16), (-3.33, .80), (-3.44, .80), (-3.84, .86), (-3.84, .81), (-3.44, .76))], "paint_dark", 0) for x in (.20, .80)]
        H.append(put([bx((.16, .07, .12), (0, 0, 0), "paint_dark", .010), bx((.12, .012, .045), (0, .037, .025), "light_red", 0), bx((.12, .012, .035), (0, .037, -.03), "light_amber", 0)], (s*1.55, -3.39, 1.25), BACK)); H.append(put(tow_hook(), (s*.62, -3.345, .74), BACK))
    H.append(la([(0, -1.18), (.10, -1.18), (.115, -1.12), (.105, -.4), (.118, .2), (.108, .7), (.115, 1.15), (.09, 1.18), (0, 1.18)], (0, -3.50, .66), 'x', "wood_dark", 10)); H += [la([(.11, c-.03), (.130, c-.025), (.130, c+.025), (.11, c+.03)], (0, -3.50, .66), 'x', "metal_worn", 10) for c in (-.75, .75)]
    k.join(H, "hull", (0, 0, 0), root)

    # ---------------- turret
    RING = V((0, .08, 1.40)); T = []
    ol = curve([(0, 1.36), (30, 1.42), (50, 1.41), (70, 1.35), (90, 1.27), (120, 1.18), (150, 1.12), (180, 1.10)])
    dome = polar_shell("dome", ol, [(-.02, 1.06, 0), (.08, 1.08, 0), (.130, .92), (.225, 1.0), (.34, .985), (.47, .90), (.585, .78), (.675, .63), (.735, .45), (.76, .25)])
    T.append(rebevel(k.cut(dome, bx((.50, 1.3, 1.2), (0, 1.42, .77), "paint", 0)), .012, 48))
    for j, (z, off, pitch, q) in enumerate(((.228, .035, -14, 1.0), (.415, .025, 26, .965), (.590, .01, 50, .80))):
        for i in range(6 if j < 2 else 5):
            a = 17.5+13.2*i if j < 2 else 23+16*i
            T += [put(era(.315, .195, .08), M=radial(s*a, ol(a)*q+off, z, pitch)) for s in (-1, 1) if not (j == 2 and s > 0 and i == 0)]      # gap for the searchlight
    T += [put(era(.26, .30, .055), (s*(.80+.02*i), .30-.36*i, .665-.02*i), (0, s*16, -s*14)) for s in (-1, 1) for i in range(2)]
    # gunner: hatch, sight with hood, spare periscopes
    T.append(collar(.295, .07, .05, loc=(-.50, -.14, .715)))
    T += [bx((.34, .46, .24), (-.45, .44, .80), "paint", .018), prof("hood", [(.66, .87), (.74, .925), (.20, .925), (.20, .90), (.64, .90)], -.63, -.27, "paint", 0), put(window(.26, .15), M=on((-.45, .67, .81), (0, 1, 0), (0, 0, 1)))]
    T.append(put(periscope(.18, .13, .11), (-.80, .22, .635), (0, 0, 24))); T.append(put(periscope(.15, .12, .09), (-.50, .20, .735)))
    # infrared searchlight right of the gun
    T.append(put([put(lamp(.175, .24, "glass", seg=16), (0, .10, .10)), bx((.10, .16, .16), (0, -.06, .02), "paint_dark", .012), rod([(-.19, .06, -.06), (-.19, .06, .16), (-.10, .06, .29), (.10, .06, .29), (.19, .06, .16), (.19, .06, -.06)], .013, "paint_dark")], (.47, 1.24, .60)))
    for s in (-1, 1):       # smoke dischargers on a shelf
        T += [put(smoke_tube(.056, .27), (s*1.17*math.sin(R(a)), 1.17*math.cos(R(a)), .54), (42, 0, -s*(a-40))) for a in (88, 95.5, 103, 110.5)]
        T.append(put(arc_bin(84, 115, lambda a: 1.0, lambda a: 1.21, .46, .55, 3, "paint_dark", 0, False)) if s > 0 else arc_bin(-115, -84, lambda a: 1.0, lambda a: 1.21, .46, .55, 3, "paint_dark", 0, False))
    # stowage round the back, snorkel, tarp
    rin = lambda a: ol(a)*.90
    for a0, a1, d, top in ((109, 149, .27, .46), (153, 207, .31, .50), (211, 251, .27, .46)): T.append(arc_bin(a0, a1, rin, lambda a, d=d: ol(a)+d, .10, top, 3, latches=3))
    T.append(put(tarp(1.25, .12), (.0, -1.26, .635))); T.append(put(la([(0, -.80), (.10, -.80), (.118, -.78), (.118, -.60), (.10, -.59), (.10, .55), (.118, .56), (.118, .80), (.10, .82), (0, .82)], axis='x', material="paint_dark", seg=12), (-.02, -1.02, .74))); T += [bx((.05, .22, .16), (x, -1.02, .68), "paint_dark", 0) for x in (-.45, .45)]
    T += [put(ammo_can("paint_dark"), (1.16-.16*i, -.62-.20*i, .475), (0, 0, 40)) for i in range(2)]
    T.append(put(antenna(1.5), (-.66, -.72, .60))); T += [rod([(.10, -.72, .66), (.10, -.72, .92)], .014), bx((.06, .06, .11), (.10, -.72, .95), "paint_dark", .010), cy(.045, .015, (.10, -.72, 1.015), 'z', "metal_dark", 8)]
    T += [put(tie_down(.055), (s*.80, -.72, .50), (0, s*30, 0)) for s in (-1, 1)]
    turret = node(T, "turret", RING, root); hatch_node("hatch_gunner", .29, RING+V((-.50, -.14, .775)), turret)

    # ---------------- gun
    TR = RING+V((0, .92, .42)); G = [la([(0, -.235), (.245, -.235), (.255, -.20), (.255, .20), (.245, .235), (0, .235)], axis='x', material="paint", seg=18)]
    G.append(k.loft("boot", [k.section(y, w, h, 0, n=3, seg=16) for y, w, h in ((.10, .44, .47), (.18, .45, .48), (.24, .39, .43), (.30, .40, .44), (.36, .345, .375), (.42, .355, .385), (.49, .31, .32), (.55, .32, .33), (.62, .285, .285))], "canvas"))
    G.append(barrel([(.142, .56), (.142, .63), (.124, .64), (.122, 1.44), (.134, 1.45), (.134, 1.50), (.120, 1.51), (.117, 2.28), (.129, 2.29), (.129, 2.34), (.114, 2.35), (.114, 2.70), (.150, 2.80), (.170, 2.90), (.170, 3.44), (.150, 3.54), (.112, 3.64), (.109, 4.08), (.120, 4.09), (.120, 4.14), (.105, 4.15), (.101, 4.90), (.114, 4.91), (.114, 5.02)]))
    G.append(bx((.05, .09, .045), (0, 4.84, .115), "paint_dark", .008)); G.append(la([(.024, .5), (.024, .77), (.014, .772), (0, .74)], (.175, 0, .02), 'y', "metal_dark", 8))
    gun = node(G, "gun", TR, turret)
    mark("muzzle", (0, 5.02, 0), gun, rel=gun); mark("muzzle_coax", (.175, .80, .02), gun, rel=gun); mark("optic_gunner", (-.45, .12, .53), gun, rel=gun)

    # ---------------- commander's station
    CUP = RING+V((.50, -.20, .70)); C = [collar(.33, .17, .05), la([(.45, .0), (.45, .05), (.36, .07)], axis='z', material="paint_dark", seg=18)]
    C += [put(periscope(.17, .12, .10), (.43*math.sin(R(a)), .43*math.cos(R(a)), .06), (0, 0, -a)) for a in (-62, 0, 62)]
    C += pintle(.58)+[put(lamp(.075, .11), (.25, .47, .22)), rod([(.25, .40, .06), (.25, .40, .22)], .016, "paint_dark")]
    t2 = node(C, "turret2", CUP, turret); hatch_node("hatch_commander", .325, CUP+V((0, 0, .175)), t2)
    mg_node(mg_east(), .58, CUP, 1.24, t2); mark("optic_commander", (0, -.10, .86), t2, rel=t2)

    # ---------------- markers and collision
    mark("seat_driver", (0, 1.70, .52), root); mark("seat_commander", (.50, -.24, -.42), turret, rel=turret); mark("seat_gunner", (-.50, -.20, -.42), turret, rel=turret)
    mark("exit_l", (-2.45, .1, 0), root, LEFT); mark("exit_r", (2.45, .1, 0), root, RIGHT); mark("exit_back", (0, -4.7, 0), root, BACK)
    mark("exhaust_1", (-1.76, -2.08, 1.30), root, LEFT); mark("engine", (0, -2.35, .95), root); mark("fuel", (1.38, -.40, 1.28), root); mark("ammo", (0, .08, .85), root); mark("optic_driver", (0, 2.30, 1.56), root)
    for s, q in ((-1, 'l'), (1, 'r')): mark(f"light_head_{q}", gl(s*.86, .66)+V((0, .06, .15)), root); mark(f"light_tail_{q}", (s*1.55, -3.45, 1.25), root, BACK)
    cols(root, [(s*1.72, y, z) for s in (-1, 1) for y, z in ((3.45, .92), (2.85, .34), (-3.36, .34), (-3.40, 1.42), (2.25, 1.42))], [(rr*math.sin(PI2*i/8+.39), .02+rr*math.cos(PI2*i/8+.39), z) for i in range(8) for rr, z in ((1.50, 1.43), (1.42, 1.86), (.95, 2.16))], cbox(-.96, .96, -3.95, -3.38, .82, 1.38))
    finish("tank_east", ["turret2", "gun2", "muzzle2"], ["turret2", "gun2", "hatch_driver", "hatch_gunner", "hatch_commander"], ["seat_driver", "seat_commander", "seat_gunner"])

# ================================================================= Abrams class main battle tank
def tank_west():
    root = rig("tank_west"); H = []
    TX, TW, TH = 1.43, .635, .07; r = .32; ys = [2.27-.775*i for i in range(7)]
    running_gear(root, TX, TW, TH, .19, ys, r, (3.08, .68, .31), (-3.24, .745, .33), "rear", "dish", [(y, .915, .11) for y in (-1.25, 1.15)], .03, 11)
    # hull: tub between the tracks, full-width upper hull, almost flat glacis
    H.append(prof("tub", [(3.93, .99), (3.85, 1.075), (2.05, 1.39), (-3.90, 1.39), (-3.93, 1.05), (-3.58, .50), (3.08, .47)], -1.08, 1.08, bevel=.022, grid=.45))
    H.append(prof("upper", [(3.02, 1.165), (2.62, 1.365), (2.10, 1.39), (-1.28, 1.39), (-1.42, 1.445), (-3.93, 1.445), (-3.93, 1.165)], -1.765, 1.765, bevel=.020, grid=.45))
    for y in ys: H += [swing_arm(s*1.04, s*(TX-.10), y+.36, .56, y, r+TH, .06) for s in (-1, 1)]
    n = V((0, .1723, .985)); gl = lambda x, y, h=0: V((x, y, 1.075+(3.85-y)*.175))+n*h
    for s in (-1, 1):
        H.append(prof("fender", [(3.05, 1.15), (3.52, 1.135), (3.74, 1.02), (3.755, 1.035), (3.53, 1.163), (3.05, 1.185)], s*1.06, s*1.765, bevel=0)); H.append(put(mudflap(.66, .34), (s*1.42, 3.74, 1.045)))
        H.append(cvx("fw", [(s*x, y, z) for x in (1.06, 1.09) for y, z in ((3.05, 1.17), (3.52, 1.15), (3.05, 1.02), (3.52, 1.02))], bevel=0))
        # heavy skirts in front, thin ones behind, last panel cut away round the sprocket
        a, b = 3.42, -3.30; L = (a-b)/7; P = []
        for i in range(7):
            y0, y1, t = a-L*i-.009, a-L*(i+1)+.009, .055 if i < 3 else .030
            q = {0: [(y0, 1.35), (y0, .98), (y0-.26, .64), (y1, .64), (y1, 1.35)], 6: [(y0, 1.35), (y0, .64), (y1+.42, .64), (y1, .96), (y1, 1.35)]}.get(i, [(y0, 1.35), (y0, .64), (y1, .64), (y1, 1.35)])
            P.append(prof("sk", q, s*(1.83-t), s*1.83, bevel=.010, grid=.5)); P.append(stud_line((s*1.83, y0-.12, 1.29), (s*1.83, y1+.12, 1.29), 3, (s, 0, 0), .022, .014))
            P.append(put(pad(.17, .085, .010, material="black"), M=on((s*1.829, (y0+y1)/2, .74), (s, 0, 0), (0, 0, 1)))); P.append(put(pad(.10, .13, .026, material="paint_dark"), M=on((s*1.829, y0-.07, 1.06), (s, 0, 0), (0, 0, 1))))
        H += P; H.append(put(mudflap(.62, .50), (s*1.42, -3.955, 1.18), BACK))
        # lamps behind a brush guard, shackles
        H.append(put([put(lamp(.080, .13), (-.09, .0, .100)), put(lamp(.06, .10, "light_amber"), (.09, .02, .090)), lamp_guard(.40, .195, .24, .015)], M=on(gl(s*.90, 3.25, -.01), n)))
        H.append(bx((.05, .12, .16), (s*.72, 3.78, .92), "paint", .010)); H.append(put(shackle(.062), (s*.72, 3.86, .90), (-25, 0, 0))); H.append(put(tie_down(.055), M=on(gl(s*.55, 3.55), n)))
        H.append(cy(.085, .04, (s*1.40, 2.25, 1.40), 'z', "paint_dark", 12)); H.append(bx((.05, .10, .16), (s*.72, -3.93, .92), "paint", .010)); H.append(put(shackle(.062), (s*.72, -3.99, .90), (25, 0, 0)))
    H.append(put(pad(1.5, .10, .03), M=on(gl(0, 2.95), n))); H.append(put([bx((.30, .20, .10), (x, 0, .05), "metal_dark", .015) for x in (-.34, 0, .34)]+[pad(.24, .07, .012, (x, sy*.05, .10), "rubber") for x in (-.34, 0, .34) for sy in (-1, 1)]+[pad(1.06, .05, .05, (0, 0, 0), "paint_dark")], M=on(gl(-.0, 3.62), n)))
    # driver
    H.append(prof("dr", [(-.40, 2.02), (-.44, 2.30), (-.30, 2.52), (.30, 2.52), (.44, 2.30), (.40, 2.02)], 1.36, 1.425, bevel=.014, plane='xy')); H.append(disc(.29, (0, 2.24, 1.427), 'z', "black", 14)); hatch_node("hatch_driver", .30, (0, 2.24, 1.434), root, t=.028, grip=False)
    for a in (-34, 0, 34): H.append(put(periscope(.21, .12, .10), (.62*math.sin(R(a))*.72, 2.08+.55*math.cos(R(a)), 1.375), (0, 0, -a)))
    # deck stowage: tow cable, tools
    H.append(cable([(-1.60, 2.55, 1.40), (-1.66, 1.9, 1.415), (-1.64, .8, 1.415), (-1.66, -.4, 1.415), (-1.62, -1.15, 1.415)], .021)); H += clamps([(-1.65, y, 1.385) for y in (1.6, .3, -.9)])
    H.append(put(sledge(.85), (1.60, 1.55, 1.39))); H.append(put(shovel(1.0), (1.62, .45, 1.39), BACK)); H.append(put(crowbar(1.2), (1.42, .95, 1.39))); H += clamps([(1.60, 1.40, 1.385), (1.62, .60, 1.385), (1.42, .7, 1.385), (1.42, 1.3, 1.385)])
    # engine deck
    for s in (-1, 1):
        H.append(pad(.92, .78, .022, (s*.52, -1.92, 1.443), c=.012)); H.append(studs([((s*.52+x, -1.92+y, 1.462), (0, 0, 1)) for x in (-.41, 0, .41) for y in (-.33, .33)], .016)); H.append(handle((s*.52-.07, -1.92, 1.462), (s*.52+.07, -1.92, 1.462), (0, 0, .035)))
        H.append(put(grille(.94, .60, 6, h=.030), (s*.52, -2.66, 1.443))); H.append(put(grille(.55, .86, 6, 'y', h=.030), (s*1.36, -2.20, 1.443))); H.append(pad(.60, .75, .020, (s*1.36, -3.18, 1.443), c=.012)); H.append(put(tie_down(.05), (s*1.02, -3.42, 1.443)))
        H.append(pad(.92, .62, .022, (s*.52, -3.40, 1.443), c=.012)); H.append(studs([((s*.52+x, -3.40+y, 1.462), (0, 0, 1)) for x in (-.41, .41) for y in (-.25, .25)], .016)); H.append(cy(.075, .035, (s*1.36, -3.55, 1.46), 'z', "paint_dark", 12))
    # stern: turbine exhaust, lights, pintle, telephone
    for x in (-.70, 0, .70): H.append(put(grille(.70, .36, 5, h=.05), M=on((x, -3.925, 1.23), (0, -1, 0), (0, 0, 1))))
    H.append(put([bx((.24, .06, .18), (0, 0, 0), "paint", .012), la([(.075, .03), (.085, .06), (.04, .10), (.03, .07)], axis='y', material="metal_dark", seg=10)], (0, -3.93, .87), BACK))
    for s in (-1, 1): H.append(put([bx((.24, .07, .15), (0, 0, 0), "paint_dark", .012), put(la([(.045, 0), (0, .02)], axis='y', material="light_red", seg=10), (-.05, .036, .0)), put(la([(.035, 0), (0, .015)], axis='y', material="light_amber", seg=10), (.055, .036, .0))], (s*1.42, -3.95, 1.31), BACK))
    H.append(put(bin_(.24, .20, .36, (0, 1), 1), (1.10, -4.02, .86), BACK)); H.append(put(k.jerrycan((0, 0, 0)), (-1.12, -4.04, 1.0), (0, 0, 90))); H.append(bx((.38, .20, .03), (-1.12, -4.03, .77), "paint_dark", .005)); H.append(bx((.36, .20, .03), (-1.12, -4.04, 1.02), "gear_dark", 0))
    k.join(H, "hull", (0, 0, 0), root)

    # ---------------- turret: planes, then a slot for the mantlet
    RING = V((0, .33, 1.39)); T = []; Q = []; B, D = .112, .88          # Q = roof fittings, built for a roof at z = .95 and dropped onto the real one
    CH, SD = ((.50, 1.80), (1.72, .84)), ((1.72, .84), (1.54, -2.30))
    body = planes("shell", [((0, 0, B), (0, 0, -1)), ((0, 0, D), (0, 0, 1)), ((0, .62, D), (0, math.sin(R(7)), math.cos(R(7)))), ((0, -2.30, B), (0, -math.cos(R(8)), math.sin(R(8)))), ((0, 1.82, B), (0, math.cos(R(30)), math.sin(R(30)))), ((0, -1.0, B), (0, -math.sin(R(3)), -math.cos(R(3))))]+[wall(*CH, B, 32, s) for s in (-1, 1)]+[wall(*SD, B, 26, s) for s in (-1, 1)], (0, 0, .5), bevel=0)
    k.cut(body, bx((1.04, 2.0, 2.0), (0, 1.62, .7), "paint", 0)); T.append(rebevel(body, .020, 12, .42)); T.append(la([(1.12, -.02), (1.12, .13), (0, .13)], axis='z', material="paint_dark", seg=32))
    side = lambda y, z: lerp(1.72, 1.54, (.84-y)/3.14)-(z-B)*math.tan(R(26))
    Q.append(bx((1.06, .10, .035), (0, .60, .935), "paint", .008))
    # cheek armour covers with lifting eyes
    d = V((1.22, -.96, 0)).normalized(); nc = V((-d.y*math.cos(R(32)), d.x*math.cos(R(32)), math.sin(R(32))))
    for s in (-1, 1):
        c = V((1.11, 1.32, B))+V((-nc.x, -nc.y, 0)).normalized()*(.38*math.tan(R(32)))+V((0, 0, .38)); m = V((s*nc.x, nc.y, nc.z)); c = V((s*c.x, c.y, c.z))
        T.append(put([pad(1.12, .60, .016, c=.012), studs([((x, y, .012), (0, 0, 1)) for x in (-.48, -.16, .16, .48) for y in (-.24, .24)], .018)], M=on(c, m, (0, 0, 1)))); Q.append(put(tie_down(.055), (s*1.18, .50, .925), (0, 0, s*30)))
        # smoke dischargers
        T.append(cvx("sb", [(s*x, y, z) for x, z in ((1.50, .36), (1.38, .62), (1.66, .60), (1.68, .38)) for y in (.10, .52)], "paint_dark", .010))
        T += [put(smoke_tube(.054, .25), (s*(1.60-.02*j), .16+.13*i, .455+.115*j), (22, 0, -s*(76-17*i))) for i in range(3) for j in range(2)]
        # side stowage boxes with a rail of kit on top
        for y0, y1 in ((-.02, -.94), (-.98, -1.94)):
            T.append(cvx("box", [(s*x, y, z) for x, z in ((1.28, .14), (1.665, .16), (1.665, .56), (1.26, .70)) for y in (y0, y1)], bevel=.014)); T.append(cvx("lid", [(s*x, y, z) for x, z in ((1.250, .70), (1.250, .73), (1.685, .578), (1.685, .54)) for y in (y0+.01, y1-.01)], bevel=0))
            T.append(pads((.05, .10, .026), [((s*1.666, lerp(y0, y1, q), .50), (s, 0, 0), (0, 0, 1)) for q in (.2, .8)], "metal_dark")); T.append(handle((s*1.665, (y0+y1)/2-.08, .34), (s*1.665, (y0+y1)/2+.08, .34), (s*.035, 0, 0)))
        T.append(rod([(s*1.62, .0, .60), (s*1.62, -.02, .80), (s*1.60, -1.90, .80), (s*1.60, -1.92, .60)], .014, "paint_dark")); T += [rod([(s*1.61, y, .60), (s*1.61, y, .80)], .012, "paint_dark") for y in (-.65, -1.28)]
    T.append(put(sack(.62, .26, .24, "gear"), (1.44, -.36, .665), (0, 14, 90))); T.append(put(tarp(.80, .105, "canvas", 2), (1.45, -1.38, .77), (0, 0, 90))); T.append(put(tarp(.85, .10, "gear", 3), (-1.45, -.52, .77), (0, 0, 90))); T.append(put(sack(.50, .26, .26, "gear_dark", 2), (-1.44, -1.36, .665), (0, -14, 90)))
    # gunner's doghouse
    Q += [cvx("gps", [(x, y, z) for x in (.36, .90) for y, z in ((.98, .84), (.96, 1.14), (.84, 1.20), (.28, 1.20), (.22, .92))], bevel=.018), cvx("gp2", [(x, y, z) for x in (.34, .92) for y, z in ((1.06, 1.175), (.84, 1.225), (.80, 1.225), (.80, 1.195), (1.04, 1.15))], bevel=0)]
    Q.append(put([window(.22, .17, (-.12, 0, 0)), window(.16, .17, (.12, 0, 0), "glass"), pad(.03, .22, .03, (.0, 0, 0), "paint_dark")], M=on((.63, .969, 1.02), (0, 1, .066), (0, 0, 1))))
    # commander's independent sight, loader's hatch with GPMG, blow-off panels
    Q.append(la([(.215, .0), (.215, .05), (.165, .07), (.165, .14), (.190, .15), (.190, .40), (.165, .43), (0, .44)], (-.66, .66, .905), 'z', "paint", 18)); Q.append(put([pad(.20, .17, .035, (0, 0, 0), "paint_dark", .010), pad(.15, .12, .012, (0, 0, .034), "lens", .006)], M=on((-.66, .845, 1.18), (0, 1, 0), (0, 0, 1))))
    Q.append(collar(.345, .055, .05, loc=(-.62, -.22, .94))); Q.append(put(periscope(.19, .13, .10), (-.62, .24, .945))); Q.append(la([(.44, 0), (.44, .03), (.41, .03), (.41, 0)], (-.62, -.22, .945), 'z', "paint_dark", 20))
    Q.append(put(put(mg_light(), (0, .10, .34)), (-1.0, .02, .95), (0, 0, 16))); Q += [rod([(-1.0, .02, .95), (-1.0, .02, 1.24)], .022, "paint_dark", 7), bx((.10, .16, .05), (-1.01, .07, 1.22), "paint_dark", .008, (0, 0, 16))]
    for s in (-1, 1):
        Q.append(pad(.98, .92, .030, (s*.55, -1.52, .945), c=.020)); Q.append(studs([((s*.55+x, -1.52+y, .975), (0, 0, 1)) for x in (-.42, -.14, .14, .42) for y in (-.39, .39)], .017)); Q.append(put(antenna(1.55), (s*1.02, -2.14, .94))); Q.append(put(tie_down(.055), (s*1.10, -.92, .95)))
    Q += [cy(.05, .06, (0, -2.14, .98), 'z', "paint_dark", 10), rod([(0, -2.14, .98), (0, -2.14, 1.34)], .016, "metal_dark"), bx((.09, .09, .10), (0, -2.14, 1.38), "paint_dark", .012)]
    T.append(put(Q, (0, 0, D-.95)))
    # bustle rack and what the crew hung in it
    T.append(put(basket(2.72, .62, .40, 2, 6), (0, -2.66, .25)))
    for x, w, h, m in ((-1.02, .46, .46, "gear"), (.98, .50, .50, "gear")): T.append(put(sack(w, .42, h, m), (x, -2.62, .265)))
    T.append(put(tarp(1.05, .13, "canvas", 3), (-.18, -2.48, .40))); T.append(put(tarp(1.05, .11, "gear", 3), (-.18, -2.74, .385))); T += [put(k.jerrycan((0, 0, 0)), (x, -2.62, .50), (0, 0, 0)) for x in (.48, .67)]
    T.append(put(ammo_can(), (-.58, -2.60, .52), (0, 0, 84))); T.append(put(bin_(.46, .34, .24, (0, -1), 2, "polymer_tan"), (-.10, -2.60, .53)))
    turret = node(T, "turret", RING, root); hatch_node("hatch_loader", .34, RING+V((-.62, -.22, D+.035)), turret)

    # ---------------- gun
    TR = RING+V((0, .95, .50)); G = [la([(0, -.505), (.385, -.505), (.40, -.49), (.40, .49), (.385, .505), (0, .505)], axis='x', material="paint", seg=22)]
    G.append(cvx("mantlet", sym([(.505, .10, .385), (.505, .10, -.385), (.49, .72, .235), (.49, .72, -.265), (.38, .88, .185), (.38, .88, -.215)]), bevel=.020, grid=.45))
    G += [stud_line((-.40, .60, .272), (.40, .60, .272), 5, (0, .24, .97), .020), put(tie_down(.05), (-.30, .38, .315)), put(tie_down(.05), (.30, .38, .315)), la([(.205, .84), (.205, .93), (.185, .97), (.130, .98)], material="paint_dark", seg=16)]
    G.append(la([(.055, .86), (.055, .91), (.035, .92), (.026, .92), (.026, 1.02), (.016, 1.022), (0, .97)], (.33, 0, .02), 'y', "metal_dark", 10)); G.append(put(pad(.13, .10, .016, material="black"), M=on((-.30, .878, .03), (0, 1, 0), (0, 0, 1))))
    G.append(barrel([(.135, .90), (.135, 1.02), (.122, 1.03), (.120, 1.62), (.130, 1.63), (.130, 1.68), (.118, 1.69), (.118, 1.95), (.150, 2.02), (.160, 2.08), (.160, 2.58), (.150, 2.64), (.116, 2.71), (.114, 3.32), (.125, 3.33), (.125, 3.38), (.111, 3.39), (.107, 4.42), (.120, 4.43), (.120, 4.70)]))
    G.append(bx((.075, .16, .055), (.0, 4.58, .135), "paint_dark", .010)); gun = node(G, "gun", TR, turret)
    mark("muzzle", (0, 4.70, 0), gun, rel=gun); mark("muzzle_coax", (.33, 1.06, .02), gun, rel=gun); mark("optic_gunner", (.63, .20, .54), gun, rel=gun)

    # ---------------- commander's weapon station
    CUP = RING+V((.62, -.26, D-.01)); C = [collar(.35, .15, .05), la([(.48, .0), (.48, .05), (.38, .07)], axis='z', material="paint_dark", seg=20)]
    C += [put(periscope(.19, .11, .10), (.44*math.sin(R(a)), .44*math.cos(R(a)), .05), (0, 0, -a)) for a in (-120, -80, -40, 0, 40, 80, 120)]
    C += pintle(.60)
    t2 = node(C, "turret2", CUP, turret); hatch_node("hatch_commander", .345, CUP+V((0, 0, .155)), t2)
    mg_node(mg_west(), .60, CUP, 1.19, t2); mark("optic_commander", (0, -.10, .88), t2, rel=t2)

    # ---------------- markers and collision
    mark("seat_driver", (0, 2.15, .50), root); mark("seat_commander", (.62, -.30, -.25), turret, rel=turret); mark("seat_gunner", (.62, .40, -.25), turret, rel=turret); mark("seat_cargo_1", (-.62, -.25, -.25), turret, rel=turret)
    mark("exit_l", (-2.5, .2, 0), root, LEFT); mark("exit_r", (2.5, .2, 0), root, RIGHT); mark("exit_back", (0, -4.9, 0), root, BACK)
    mark("exhaust_1", (0, -4.02, 1.23), root, BACK); mark("engine", (0, -2.7, .95), root); mark("fuel", (1.35, 2.2, 1.2), root); mark("ammo", (0, -1.5, .50), turret, rel=turret); mark("optic_driver", (0, 2.72, 1.56), root)
    for s, q in ((-1, 'l'), (1, 'r')): mark(f"light_head_{q}", gl(s*.90, 3.30, .13), root); mark(f"light_tail_{q}", (s*1.42, -4.02, 1.31), root, BACK)
    cols(root, [(s*1.82, y, z) for s in (-1, 1) for y, z in ((3.92, 1.0), (3.1, .34), (-3.5, .34), (-3.95, .9), (-3.95, 1.46), (2.1, 1.41))], [(rr*math.sin(PI2*i/8+.39), .28+rr*math.cos(PI2*i/8+.39), z) for i in range(8) for rr, z in ((1.80, 1.47), (1.62, 2.0), (1.30, 2.34))], [(s*x, y, z) for s in (-1, 1) for x, y, z in ((1.55, -.95, 1.49), (1.44, -2.62, 1.62), (1.20, -.95, 2.26), (1.20, -1.95, 2.26), (1.36, -2.62, 2.05))])
    finish("tank_west", ["turret2", "gun2", "muzzle2"], ["turret2", "gun2", "hatch_driver", "hatch_loader", "hatch_commander"], ["seat_driver", "seat_commander", "seat_gunner"])

# ================================================================= BMP-2 class infantry fighting vehicle
def firing_port(p, n):
    return put([la([(.085, -.01), (.085, .018), (.060, .026), (.055, .012), (0, .012)], axis='z', material="paint", seg=12), la([(.036, .010), (.030, .040), (0, .046)], axis='z', material="metal_dark", seg=8), pad(.15, .035, .03, (0, .10, 0), "paint_dark")], M=on(p, n, (0, 0, 1)))

def ifv_east():
    root = rig("ifv_east"); H = []
    TX, TW, TH = 1.325, .36, .05; r = .30; ys = [1.82, 1.12, .42, -.28, -.98, -1.70]
    running_gear(root, TX, TW, TH, .125, ys, r, (2.62, .70, .26), (-2.44, .60, .24), "front", "ribs", [(y, z, .085) for y, z in ((-1.32, .785), (.08, .82), (1.45, .85))], .03, 11, 7)
    for s in (-1, 1):
        H += [roller(s*TX, y, z, .085, .26, s) for y, z in ((-1.32, .785), (.08, .82), (1.45, .85))]; H += [swing_arm(s*1.05, s*(TX-.06), y+.30, .52, y, r+TH, .05, True) for y in ys]
    # hull: boat belly, wedge nose, inward-leaning sides
    H.append(prof("tub", [(3.26, 1.04), (3.31, .98), (2.62, .46), (-2.90, .46), (-3.22, .82), (-3.20, 1.10), (3.1, 1.10)], -1.10, 1.10, bevel=.018, grid=.45))
    GS = .60/2.02; n = V((0, GS, 1)).normalized(); gl = lambda x, y, h=0: V((x, y, 1.02+(3.37-y)*GS))+n*h; lean = math.tan(R(14)); side = lambda z: 1.535-(z-1.02)*lean; ns = V((math.cos(R(14)), 0, math.sin(R(14))))
    H.append(planes("upper", [((0, 0, 1.02), (0, 0, -1)), ((0, 1.35, 1.62), (0, -.012, 1)), ((0, 3.37, 1.02), n), ((0, 3.33, 1.02), (0, 1, -.5)), ((0, -3.21, 1.02), (0, -1, .16))]+[((s*1.535, 0, 1.02), (s*ns.x, 0, ns.z)) for s in (-1, 1)]+[((s*1.535, 2.62, 1.02), (s*.80, .60, .12)) for s in (-1, 1)], (0, 0, 1.3), bevel=.020, grid=.42))
    roof = lambda y: 1.62-(1.35-y)*.012
    # washboard engine cover, trim vane with struts, lamps
    H.append(put([pad(1.96, 1.02, .022, c=.014)]+[pad(1.84, .080, .034, (0, -.42+.12*i, .020)) for i in range(8)], M=on(gl(.10, 2.32), n)))
    H.append(put([bx((2.10, .40, .028), (0, 0, .030), "paint", .008), pad(1.9, .05, .02, (0, .10, .044)), pad(1.9, .05, .02, (0, -.10, .044))], M=on(gl(0, 3.10), n))); H += [rod([gl(s*.82, 2.95, .05), gl(s*.98, 2.62, .07), gl(s*1.02, 2.30, .03)], .014, "paint_dark") for s in (-1, 1)]
    for s in (-1, 1):
        H.append(prof("guard", [(2.42, 1.03), (2.95, .985), (3.06, .90), (3.075, .915), (2.96, 1.005), (2.42, 1.05)], s*1.10, s*1.56, bevel=0)); H.append(put(mudflap(.44, .26), (s*1.34, 3.065, .92)))
        H.append(put([put(lamp(.085, .13), (0, .0, .125)), lamp_guard(.26, .25, .24, .012)], gl(s*1.14, 2.18, -.02), (0, 0, -s*4))); H.append(put(bx((.06, .06, .08), (0, 0, .03), "light_amber", .012), gl(s*1.26, 1.92, 0)))
        H.append(put(tow_hook(), (s*.66, 3.08, .80), (-20, 0, 0)))
        # track cover with pressed ribs
        H.append(prof("cover", [(2.55, 1.05), (2.55, .84), (2.38, .74), (-2.52, .74), (-2.76, .86), (-2.76, 1.05)], s*1.535, s*1.560, bevel=.006, grid=.5)); H += [put(pad(.93, .045, .018), M=on((s*1.559, 1.86-1.02*i, z), (s, 0, 0), (0, 0, 1))) for i in range(5) for z in (.825, .925)]
        H.append(stud_line((s*1.56, 2.30, 1.01), (s*1.56, -2.60, 1.01), 9, (s, 0, 0), .018)); H.append(prof("shelf", [(2.55, 1.045), (2.55, 1.070), (-3.06, 1.070), (-3.06, 1.045)], s*1.40, s*1.575, bevel=0))
        # firing ports and their periscopes
        for y in (-1.18, -1.86, -2.54): z = 1.30; H.append(firing_port((s*(side(z)-.003), y, z), (s*ns.x, 0, ns.z))); H.append(put(periscope(.15, .11, .085), (s*1.22, y, roof(y)-.032), (0, 0, -s*90)))
    # driver, the man behind the driver, their periscopes
    H.append(collar(.265, .045, .045, loc=(-.80, 1.13, 1.607))); hatch_node("hatch_driver", .265, (-.80, 1.13, 1.645), root); H += [put(periscope(.17, .12, .09), (-.80+.40*math.sin(R(a)), 1.13+.40*math.cos(R(a)), 1.583), (0, 0, -a)) for a in (-40, 0, 40)]
    H += [collar(.235, .035, .04, loc=(-.92, .50, 1.605)), put(lid(.235, .045), (-.92, .50, 1.635)), put(periscope(.15, .11, .085), (-1.10, .80, 1.60), (0, 0, 20))]
    # engine deck on the right: intake louvres, exhaust, filler
    H.append(put(grille(.86, .80, 8, h=.035), M=on((.72, 1.60, gl(0, 1.60).z-.002), n))); H.append(put(grille(.62, .46, 5, 'y', h=.035), (.88, .98, 1.607))); H.append(cy(.075, .04, (1.18, .52, 1.62), 'z', "paint_dark", 11))
    H.append(cvx("ex", [(x, y, z) for x, z in ((1.30, 1.16), (1.30, 1.56), (1.50, 1.52), (1.60, 1.20)) for y in (.62, 1.22)], bevel=.014)); H.append(put(grille(.50, .26, 4, h=.03), M=on((1.555, .92, 1.36), (1, 0, .30), (0, 0, 1))))
    # roof hatches for the squad, vents, ditching beam
    for s in (-1, 1):
        H.append(pad(.76, 1.22, .042, (s*.44, -2.33, roof(-2.33)-.004), c=.018)); H.append(pad(.56, .98, .016, (s*.44, -2.33, roof(-2.33)+.036), c=.012)); H.append(handle((s*.18, -2.42, roof(-2.4)+.04), (s*.18, -2.24, roof(-2.4)+.04), (0, 0, .045), .012)); H += [pad(.13, .18, .055, (s*.85, y, roof(y)-.003), "paint_dark") for y in (-1.93, -2.72)]
        H.append(put(tie_down(.05), (s*1.14, -2.96, roof(-2.96)-.004))); H.append(cy(.085, .07, (s*1.05, -1.30, roof(-1.3)+.03), 'z', "paint", 12, .015)); H.append(cy(.055, .025, (s*1.05, -1.30, roof(-1.3)+.075), 'z', "paint_dark", 10))
    H.append(bx((.05, 1.24, .05), (0, -2.33, roof(-2.33)+.012), "paint", .008))
    # right flank: tow rope and spare links; left flank: tools and a tarpaulin
    zz = lambda z: side(z)+.024
    H.append(cable([(zz(1.44), 1.55, 1.40), (zz(1.42), .30, 1.42), (zz(1.40), -.6, 1.44), (zz(1.44), -1.6, 1.45), (zz(1.44), -2.75, 1.44)], .017)); H += [put(pad(.05, .08, .05, material="gear_dark"), M=on((side(1.44), y, 1.44), ns, (0, 0, 1))) for y in (.25, -.62, -1.55, -2.35)]
    H.append(put(spare_links(5), M=on((side(1.24), -.39, 1.24), ns, (0, 0, 1))))
    nl = (-ns.x, 0, ns.z); H.append(put(shovel(.95), M=on((-side(1.40), .10, 1.40), nl, (0, 1, 0)))); H.append(put(axe(.72), M=on((-side(1.22), .10, 1.21), nl, (0, -1, 0)))); H += [put(pad(.05, .34, .062, material="gear_dark", c=.012), M=on((-side(1.30), y, 1.31), nl, (0, 0, 1))) for y in (.30, -.18)]
    H.append(put(tarp(1.15, .095, "canvas", 3, axis='y'), (-1.505, 1.33, 1.165))); H.append(put(k.jerrycan((0, 0, 0)), M=on((-side(1.34)-.085, -.62, 1.31), (0, 0, 1), (0, 1, 0)) @ mtx((0, 0, 0), (0, 14, 0)))); H.append(put(pad(.36, .035, .19, material="gear_dark", c=.02), M=on((-side(1.34), -.62, 1.34), nl, (0, 0, 1))))
    # stern
    for s in (-1, 1):
        H.append(put([bx((.14, .06, .16), (0, 0, 0), "paint_dark", .010), bx((.10, .012, .05), (0, .032, .04), "light_red", 0), bx((.10, .012, .04), (0, .032, -.03), "light_amber", 0)], (s*1.25, -3.19, 1.24), BACK)); H.append(put(mudflap(.40, .34), (s*1.33, -2.86, 1.05), BACK)); H.append(put(tow_hook(), (s*.90, -3.215, .74), BACK))
        H.append(put(bin_(.30, .13, .30, (0, 1), 1), (s*1.02, -3.24, 1.12), (9, 0, 180)))
    H += [put(pad(.62, .64, .006, material="black", c=.002), M=on((s*.38, -3.210+.16*.18-.002, 1.20), (0, -1, .16), (0, 0, 1))) for s in (-1, 1)]      # doorways, seen when the doors are open
    H.append(bx((.05, .05, .90), (0, -3.20, 1.08), "paint", .006, (-9, 0, 0))); H.append(la([(0, -.95), (.075, -.95), (.085, -.90), (.078, 0), (.086, .5), (.075, .95), (0, .95)], (0, -3.36, .56), 'x', "wood_dark", 9)); H += [la([(.082, c-.03), (.100, c-.025), (.100, c+.025), (.082, c+.03)], (0, -3.36, .56), 'x', "metal_worn", 9) for c in (-.62, .62)]
    H += [cvx("arm", [(x+dx, y, z) for dx in (-.02, .02) for y, z in ((-3.10, .66), (-3.10, .50), (-3.38, .46), (-3.38, .52))], "paint_dark", 0) for x in (-.62, .62)]
    k.join(H, "hull", (0, 0, 0), root)
    for s, q in ((-1, 'l'), (1, 'r')):      # bulged fuel-cell doors, hinged on the outside
        hx, hy = s*.735, -3.185; o = lambda x, y, z: (x-hx, y-hy, z-1.08)
        D = [cvx("door", [o(s*x, -3.165-.16*(1.62-z)+d, z) for x0, x1, z0, z1, d in ((.035, .725, .64, 1.555, .02), (.095, .665, .72, 1.475, -.13)) for x in (x0, x1) for z in (z0, z1)], bevel=.022, grid=.4),
             cy(.026, .20, o(s*.735, -3.20, 1.36), 'z', "metal_dark", 7), cy(.026, .20, o(s*.735, -3.28, .82), 'z', "metal_dark", 7), handle(o(s*.12, -3.345, .98), o(s*.12, -3.325, 1.12), (0, -.045, 0), .012), put(pad(.20, .10, .035, material="paint_dark"), M=on(o(s*.42, -3.300, 1.32), (0, -1, .16), (0, 0, 1))), put(pad(.15, .05, .010, material="lens", c=.003), M=on(o(s*.42, -3.337, 1.325), (0, -1, .16), (0, 0, 1)))]
        if s < 0: D.append(put(firing_port((0, 0, 0), (0, 0, 1)), M=on(o(-.38, -3.345, 1.04), (0, -1, .16), (0, 0, 1))))
        else: D.append(cy(.06, .03, o(.38, -3.350, 1.04), 'y', "paint_dark", 10))
        node(D, f"door_{q}", (hx, hy, 1.08), root)

    # ---------------- turret
    RING = V((0, -.36, 1.61)); T = []
    cone = la([(0, -.02), (.98, -.02), (1.04, .03), (1.04, .075), (.80, .41), (0, .435)], axis='z', material="paint", seg=36)
    T.append(rebevel(k.cut(cone, bx((.36, 1.0, .60), (0, .98, .385), "paint", 0)), .014, 24)); T.append(la([(1.10, -.012), (1.10, .012), (1.0, .02)], axis='z', material="paint_dark", seg=30))
    for s in (-1, 1):       # thickened front cheeks beside the gun
        T.append(cvx("ck", [(s*x, y, z) for x, y, z in ((.18, 1.10, .10), (.18, 1.02, .30), (.18, .60, .43), (.52, .98, .10), (.50, .88, .30), (.46, .55, .425), (.18, .60, .08), (.62, .60, .08))], bevel=.014))
        T += [put(smoke_tube(.048, .24), (s*.93*math.sin(R(a)), .93*math.cos(R(a)), .24), (40, 0, -s*(a-12))) for a in (58, 70, 82)]; T.append(put(tie_down(.045), (s*.62, -.62, .30), (0, s*25, 0)))
    # gunner left, commander right
    T.append(collar(.265, .05, .04, loc=(-.42, -.10, .41))); T.append(put(periscope(.16, .12, .09), (-.62, .27, .405), (0, 0, 28))); T.append(put(periscope(.15, .11, .085), (-.80, -.02, .345), (0, 0, 78)))
    T += [bx((.28, .34, .20), (-.36, .40, .49), "paint", .016), put(window(.19, .11), M=on((-.36, .57, .50), (0, 1, 0), (0, 0, 1))), pad(.31, .40, .02, (-.36, .43, .59), "paint_dark")]
    T.append(collar(.305, .085, .045, loc=(.42, -.14, .405))); T += [put(periscope(.16, .12, .10), (.42+.37*math.sin(R(a)), -.14+.37*math.cos(R(a)), .415), (0, 0, -a)) for a in (-50, 50)]
    T += [bx((.17, .22, .22), (.42, .29, .50), "paint", .014), put(window(.11, .11), M=on((.42, .40, .52), (0, 1, 0), (0, 0, 1)))]
    T.append(put([put(lamp(.13, .18, "glass", seg=14), (0, .06, .05)), bx((.07, .10, .12), (0, -.03, -.04), "paint_dark", .008)], (.66, .60, .42)))
    # missile tube on its post, stowage bin and a melon for the road
    AT = V((.02, -.36, .80)); T += [rod([(.02, -.36, .42), (.02, -.36, .68)], .032, "paint_dark", 8), bx((.12, .30, .07), (.02, -.36, .69), "paint_dark", .010), put(la([(.055, -.64), (.098, -.62), (.098, -.54), (.086, -.52), (.086, .50), (.098, .52), (.098, .62), (.075, .625)], material="polymer_green", seg=14), AT), put(disc(.080, (0, .615, 0), 'y', "black", 14), AT), put(disc(.080, (0, -.615, 0), 'y', "black", 14, -1), AT), put(la([(.088, -.05), (.094, -.04), (.094, .04), (.088, .05)], material="yellow", seg=14), AT), bx((.13, .16, .12), (.16, -.42, .78), "paint_dark", .012)]
    T.append(arc_bin(146, 214, lambda a: .84, lambda a: 1.20, .06, .34, 4, latches=3)); T.append(put(tarp(.66, .085, "gear", 2), (.13, -1.02, .425))); T.append(put(antenna(1.5), (-.58, -.60, .33)))
    m = la([(0, -.150), (.060, -.128), (.096, -.070), (.106, 0), (.096, .070), (.060, .128), (0, .150)], (0, 0, 0), 'x', "polymer_green", 14); m.data.materials.append(k.mat("green"))
    for q in m.data.polygons: q.material_index = int(math.atan2(q.center.y, q.center.z)/PI2*14+14) % 2
    m.location = V((-.34, -1.0, .445))
    T.append(m)
    turret = node(T, "turret", RING, root); hatch_node("hatch_gunner", .265, RING+V((-.42, -.10, .45)), turret); hatch_node("hatch_commander", .30, RING+V((.42, -.14, .485)), turret)

    # ---------------- 30 mm gun with coax
    TR = RING+V((0, .70, .25)); G = [la([(0, -.17), (.175, -.17), (.175, .17), (0, .17)], axis='x', material="paint", seg=16), cvx("sl", sym([(.115, .05, .13), (.115, .05, -.12), (.095, .56, .095), (.095, .56, -.09)]), bevel=.016)]
    G.append(barrel([(.082, .54), (.082, .62), (.066, .64), (.058, .90), (.050, .92), (.044, 1.70), (.050, 1.71), (.050, 1.76), (.042, 1.77), (.040, 2.22), (.066, 2.25), (.066, 2.31), (.044, 2.33), (.044, 2.37), (.066, 2.39), (.066, 2.45), (.042, 2.47), (.040, 2.52)], .026, 12, "metal_dark"))
    G.append(la([(.030, .10), (.030, .56), (.020, .57), (.020, .72), (.011, .722), (0, .69)], (.135, 0, -.045), 'y', "metal_dark", 8)); gun = node(G, "gun", TR, turret)
    mark("muzzle", (0, 2.52, 0), gun, rel=gun); mark("muzzle_coax", (.135, .74, -.045), gun, rel=gun); mark("optic_gunner", (-.36, .65, .32), gun, rel=gun); mark("muzzle_atgm", AT+V((0, .66, 0)), turret, rel=turret)

    # ---------------- markers and collision
    mark("seat_driver", (-.78, 1.10, .60), root); mark("seat_commander", (.42, -.18, -.56), turret, rel=turret); mark("seat_gunner", (-.42, -.14, -.56), turret, rel=turret); mark("seat_cargo_1", (-.82, .45, .60), root)
    for i in range(6): s = -1 if i < 3 else 1; mark(f"seat_cargo_{i+2}", (s*.36, (-1.35, -2.05, -2.75)[i % 3], .60), root, LEFT if s < 0 else RIGHT)
    mark("exit_l", (-2.2, .2, 0), root, LEFT); mark("exit_r", (2.2, .2, 0), root, RIGHT); mark("exit_back", (0, -4.3, 0), root, BACK)
    mark("exhaust_1", (1.63, .92, 1.38), root, RIGHT); mark("engine", (.62, 1.65, 1.0), root); mark("fuel", (0, -2.0, .85), root); mark("ammo", (0, -.36, .95), root); mark("optic_driver", (-.80, 1.62, 1.78), root); mark("optic_commander", (.42, .46, .62), turret, rel=turret)
    for s, q in ((-1, 'l'), (1, 'r')): mark(f"light_head_{q}", gl(s*1.14, 2.22, .12), root); mark(f"light_tail_{q}", (s*1.25, -3.26, 1.25), root, BACK)
    cols(root, [(s*x, y, z) for s in (-1, 1) for x, y, z in ((1.55, 2.75, 1.02), (1.10, 3.36, 1.02), (1.10, 2.7, .40), (1.10, -3.0, .40), (1.55, -3.0, .60), (1.55, -3.2, 1.05), (1.36, -3.1, 1.60), (1.36, 1.35, 1.63), (1.55, 2.4, .60))], [(rr*math.sin(PI2*i/8+.39), -.36+rr*math.cos(PI2*i/8+.39), z) for i in range(8) for rr, z in ((1.10, 1.63), (.88, 2.08))])
    finish("ifv_east", ["muzzle_atgm", "door_l", "door_r"], ["hatch_driver", "hatch_gunner", "hatch_commander", "door_l", "door_r"], ["seat_driver", "seat_commander", "seat_gunner"]+[f"seat_cargo_{i}" for i in range(1, 8)])

# ================================================================= Bradley class infantry fighting vehicle
def applique(w, h, t=.045, nx=3, ny=2, material="paint"):
    """Bolt-on armour plate, base on z = 0."""
    return J([bx((w, h, t), (0, 0, t/2), material, .010), studs([((w*(i/(nx-1)-.5)*.84, h*(j/(ny-1)-.5)*.76, t), (0, 0, 1)) for i in range(nx) for j in range(ny)], .022, .014)])

def camp_chair():
    """Folded camp chair, about .85 long along X, flat on z = 0."""
    return J([rod([(-.42, -.05, .03), (.42, -.02, .03)], .013, "metal", 5), rod([(-.42, .05, .03), (.42, .02, .05)], .013, "metal", 5), rod([(-.40, .0, .07), (.40, .0, .07)], .013, "metal", 5), bx((.46, .13, .07), (.10, 0, .05), "canvas", .025)])

def ifv_west():
    root = rig("ifv_west"); H = []
    TX, TW, TH = 1.305, .53, .055; r = .305; ys = [1.94-.77*i for i in range(6)]
    running_gear(root, TX, TW, TH, .152, ys, r, (2.70, .70, .28), (-2.66, .60, .25), "front", "holes", [(y, z, .10) for y, z in ((-1.3, .80), (1.0, .85))], .03, 11)
    for y in ys: H += [swing_arm(s*.95, s*(TX-.10), y+.32, .54, y, r+TH, .055) for s in (-1, 1)]
    H.append(prof("tub", [(3.18, 1.04), (3.22, .96), (2.76, .45), (-2.86, .45), (-3.04, .62), (-3.04, 1.15), (3.02, 1.15)], -.98, .98, bevel=.018, grid=.45))
    # upper hull: glacis, vertical flanks breaking inwards, square stern
    ROOF = 1.96; n = V((0, .93, 1.84)).normalized(); gl = lambda x, y, h=0: V((x, y, 1.03+(3.22-y)*.93/1.84))+n*h; na = V((math.cos(R(24)), 0, math.sin(R(24)))); BR = 1.56
    side = lambda z: 1.60-max(0, z-BR)*math.tan(R(24))
    H.append(planes("upper", [((0, 0, 1.07), (0, 0, -1)), ((0, 0, ROOF), (0, 0, 1)), ((0, 3.22, 1.03), n), ((0, 3.20, 1.07), (0, 1, 0)), ((0, -3.04, 1.07), (0, -1, .03))]+[((s*1.60, 0, 1.07), (s, 0, 0)) for s in (-1, 1)]+[((s*1.60, 0, BR), (s*na.x, 0, na.z)) for s in (-1, 1)]+[((s*1.60, 2.86, 1.07), (s*.7, .7, .1)) for s in (-1, 1)], (0, 0, 1.4), bevel=.020, grid=.42))
    # nose: bolted plates, lamps in box guards, tow rope over the glacis
    for i in range(3): H.append(put(applique(.86, .56, .05), M=on(gl((i-1)*.90, 2.78), n)))
    H.append(put(applique(.86, .56, .05), M=on(gl(-.90, 2.17), n)))
    H.append(put(bx((2.70, .07, .16), (0, 0, 0), "paint", .012), (0, 3.215, .97)))
    for s in (-1, 1):
        H.append(put([put(lamp(.085, .13), (-.10, .0, .12)), put(lamp(.085, .13, "light_amber"), (.10, .0, .12)), lamp_guard(.46, .25, .26, .015)], gl(s*1.30, 2.62, -.02)))
        H.append(prof("guard", [(2.60, 1.075), (3.20, 1.055), (3.36, .92), (3.375, .935), (3.205, 1.085), (2.60, 1.10)], s*.99, s*1.60, bevel=0)); H.append(put(mudflap(.58, .30), (s*1.30, 3.365, .94)))
        H.append(bx((.05, .12, .16), (s*.62, 3.10, .82), "paint", .010)); H.append(put(shackle(.058), (s*.62, 3.17, .80), (-25, 0, 0))); H.append(put(tie_down(.05), M=on(gl(s*1.02, 1.62), n)))
        # skirts and flank armour
        a, b = 3.02, -2.98; L = (a-b)/5; q = {0: [(a-.008, 1.12), (a-.008, .92), (a-.24, .66), (a-L+.008, .66), (a-L+.008, 1.12)], 4: [(b+L-.008, 1.12), (b+L-.008, .66), (b+.26, .66), (b+.008, .84), (b+.008, 1.12)]}
        H.append(skirt(s, 1.600, a, b, .66, 1.12, 5, .030, .5, cuts=q)); H += [put(pad(.20, .10, .012, material="black"), M=on((s*1.629, a-L*(i+.5), .76), (s, 0, 0), (0, 0, 1))) for i in range(5)]
        for i in range(4): H.append(put(applique(1.08, .40, .05, 4), M=on((s*1.60, 1.46-1.12*i, 1.36), (s, 0, 0), (0, 0, 1)))); H.append(put(applique(1.08, .30, .04, 4), M=on((s*side(1.76), 1.02-1.12*i, 1.765), (s*na.x, 0, na.z), (0, 0, 1))))
        H.append(cvx("fc", [(s*x, y, z) for x, y, z in ((1.60, 2.12, 1.16), (1.645, 2.12, 1.16), (1.60, 2.70, 1.16), (1.645, 2.62, 1.16), (1.60, 2.12, 1.54), (1.645, 2.12, 1.54), (1.60, 2.40, 1.36))], bevel=.008))
    H.append(cable([(-1.12, 2.35, gl(0, 2.35).z+.075), (-.40, 2.44, gl(0, 2.44).z+.09), (.45, 2.42, gl(0, 2.42).z+.09), (1.06, 2.30, gl(0, 2.30).z+.05), (1.12, 1.95, gl(0, 1.95).z+.04)], .020)) 
    # driver's station on the left
    H.append(cvx("coam", [(-.62+x, y, z) for x, y, z in ((-.40, 1.02, 1.95), (.40, 1.02, 1.95), (-.40, 1.02, 2.02), (.40, 1.02, 2.02), (-.36, 1.62, 2.02), (.36, 1.62, 2.02), (-.40, 1.86, 1.68), (.40, 1.86, 1.68))], bevel=.016)); hatch_node("hatch_driver", .30, (-.62, 1.30, 2.032), root, t=.035, grip=False)
    H += [put(periscope(.19, .13, .11), (-.62+.27*i, 1.70-.06*abs(i), 1.90-.0*abs(i)), (0, 0, -24*i)) for i in (-1, 0, 1)]
    # power pack on the right: grille, access door, exhaust
    H.append(put(grille(1.02, .74, 8, h=.045), M=on(gl(.62, 1.86, -.004), n))); H.append(pad(.96, .56, .026, (.62, 1.06, ROOF-.002), c=.014)); H.append(studs([((.62+x, 1.06+y, ROOF+.024), (0, 0, 1)) for x in (-.42, .42) for y in (-.21, .21)], .018)); H.append(handle((.54, 1.18, ROOF+.02), (.70, 1.18, ROOF+.02), (0, 0, .04)))
    H.append(put(grille(.60, .24, 4, h=.045), M=on((side(1.76)-.005, 1.62, 1.76), na, (0, 0, 1))))
    H.append(cy(.075, .04, (1.18, .52, ROOF+.01), 'z', "paint_dark", 11))
    # squad compartment roof
    H.append(pad(1.66, 1.06, .045, (-.05, -2.18, ROOF-.004), c=.020)); H.append(pad(1.40, .80, .016, (-.05, -2.18, ROOF+.040), c=.012)); H += [pad(.13, .18, .06, (x, -2.78, ROOF-.004), "paint_dark") for x in (-.55, .45)]; H.append(handle((-.15, -1.76, ROOF+.05), (.05, -1.76, ROOF+.05), (0, 0, .045), .012))
    H += [put(periscope(.18, .12, .09), (s*1.12, y, ROOF), (0, 0, -s*90)) for s in (-1, 1) for y in (-1.55, -2.45)]; H += [put(tie_down(.055), (s*1.18, -2.90, ROOF-.004)) for s in (-1, 1)]
    # kit on the flanks
    for s in (-1, 1): H.append(rod([(s*1.42, -.62, 1.93), (s*1.60, -.62, 1.95), (s*1.60, -2.86, 1.95), (s*1.42, -2.86, 1.93)], .015, "paint_dark")); H += [rod([(s*1.60, y, 1.95), (s*1.62, y, 1.60)], .012, "paint_dark") for y in (-.70, -1.42, -2.12, -2.80)]
    H += [put(sack(.58, .22, .36, "gear"), (1.53, -1.06, 1.63), (0, 0, 90)), put(tarp(.62, .10, "canvas", 2, axis='y'), (1.53, -1.78, 1.74)), put(sack(.56, .22, .32, "gear_dark"), (1.53, -2.46, 1.63), (0, 0, 90)), put(tarp(.66, .10, "gear", 2, axis='y'), (-1.53, -1.06, 1.74)), put(sack(.56, .22, .36, "gear"), (-1.53, -1.77, 1.63), (0, 0, 90)), put(k.jerrycan((0, 0, 0)), (-1.53, -2.28, 1.755)), put(k.jerrycan((0, 0, 0)), (-1.53, -2.64, 1.755))]
    # stern boxes, lamps, pintle
    for s in (-1, 1):
        H.append(cvx("box", [(s*x, y, z) for x in (1.02, 1.585) for y, z in ((-3.02, 1.10), (-3.34, 1.10), (-3.36, 1.62), (-3.28, 1.78), (-3.02, 1.80))], bevel=.016)); H.append(pads((.05, .10, .026), [((s*x, -3.352, 1.48), (0, -1, .05), (0, 0, 1)) for x in (1.16, 1.44)], "metal_dark")); H.append(put(pad(.52, .035, .016, material="paint"), M=on((s*1.30, -3.357, 1.56), (0, -1, .05), (0, 0, 1))))
        H.append(put([bx((.30, .07, .13), (0, 0, 0), "paint_dark", .012), put(la([(.045, 0), (0, .02)], axis='y', material="light_red", seg=10), (.07, .036, 0)), put(la([(.038, 0), (0, .015)], axis='y', material="light_amber", seg=10), (-.07, .036, 0))], (s*1.30, -3.06, 1.02), BACK)); H.append(put(mudflap(.54, .40), (s*1.30, -3.09, .95), BACK)); H.append(bx((.05, .12, .16), (s*.72, -3.04, .60), "paint", .010)); H.append(put(shackle(.055), (s*.72, -3.11, .58), (25, 0, 0)))
    H.append(put([bx((.22, .06, .16), (0, 0, 0), "paint", .012), la([(.07, .03), (.08, .06), (.038, .10), (.028, .07)], axis='y', material="metal_dark", seg=10)], (0, -3.03, .56), BACK))
    H.append(put(camp_chair(), (1.30, -3.20, 1.80), (0, 0, 4))); H.append(put(camp_chair(), (1.28, -3.10, 1.80), (0, 0, -3)))
    H.append(put(pad(1.66, .98, .006, material="black", c=.002), M=on((0, -3.040, 1.29), (0, -1, .03), (0, 0, 1)))); H.append(disc(.29, (-.62, 1.30, 2.022), 'z', "black", 14))
    k.join(H, "hull", (0, 0, 0), root)
    # ramp with its personnel door
    o = lambda x, y, z: (x, y+3.06, z-.66); D = [cvx("ramp", [o(x, y, z) for x in (-.96, .96) for y, z in ((-3.03, .66), (-3.15, .66), (-3.13, 1.84), (-3.03, 1.90))], bevel=.020, grid=.42)]
    D.append(put([bx((.74, 1.02, .035), (0, 0, .010), "paint", .012), pad(.26, .12, .05, (0, .34, .027), "paint_dark"), pad(.19, .07, .012, (0, .34, .077), "lens", .004), pad(.08, .16, .05, (-.31, .24, .02), "paint_dark"), pad(.08, .16, .05, (-.31, -.30, .02), "paint_dark"), handle((.27, -.08, .02), (.27, .08, .02), (0, 0, .055), .013)], M=on(o(-.42, -3.142, 1.26), (0, -1, .02), (0, 0, 1))))
    D += [put(pad(.76, 1.02, .016, c=.012), M=on(o(.48, -3.140, 1.26), (0, -1, .02), (0, 0, 1))), put(pad(.09, .92, .045, material="paint"), M=on(o(.30, -3.15, 1.26), (0, -1, .02), (0, 0, 1))), put(pad(.09, .92, .045, material="paint"), M=on(o(.66, -3.15, 1.26), (0, -1, .02), (0, 0, 1)))]
    D += [cy(.045, .30, o(x, -3.10, .66), 'x', "metal_dark", 8) for x in (-.62, 0, .62)]; node(D, "door_ramp", (0, -3.06, .66), root)

    # ---------------- turret, slightly right of centre
    RING = V((.17, -.20, ROOF)); T = []; Z = .60
    body = planes("shell", [((0, 0, .05), (0, 0, -1)), ((0, 0, Z), (0, 0, 1)), ((0, .35, Z), (0, math.sin(R(9)), math.cos(R(9)))), ((0, 1.16, .05), (0, math.cos(R(38)), math.sin(R(38)))), ((0, -1.02, .05), (0, -math.cos(R(10)), math.sin(R(10))))]+[wall((.56, 1.12), (1.02, .52), .05, 30, s) for s in (-1, 1)]+[wall((1.02, .52), (.98, -.70), .05, 17, s) for s in (-1, 1)]+[wall((.98, -.70), (.70, -1.02), .05, 14, s) for s in (-1, 1)], (0, 0, .3), bevel=0)
    k.cut(body, bx((.52, 1.6, 1.2), (0, 1.26, .69), "paint", 0)); T.append(rebevel(body, .016, 12, .42)); T.append(la([(1.06, -.02), (1.06, .07), (0, .07)], axis='z', material="paint_dark", seg=30))
    # launcher box on the left with its two tubes, on a swing arm
    AX, AY, AZ = -1.31, .06, .385
    T.append(cvx("tow", [(AX+x, AY+y, AZ+z) for x, z in ((-.265, -.15), (-.265, .17), (-.235, .20), (.235, .20), (.265, .17), (.265, -.15), (.235, -.18), (-.235, -.18)) for y in (-.74, .74)], bevel=.014, grid=.5)); T.append(bx((.56, .05, .42), (AX, AY+.60, AZ+.01), "paint", .010)); T.append(bx((.56, .05, .42), (AX, AY-.62, AZ+.01), "paint", .010))
    for q in (-.125, .125): T += [put(la([(.112, -.01), (.112, .028), (.092, .032), (.088, -.05)], material="paint_dark", seg=14), (AX+q, AY+.745, AZ)), put(disc(.09, (0, -.02, 0), 'y', "black", 14), (AX+q, AY+.745, AZ)), put(disc(.095, (0, .004, 0), 'y', "paint_dark", 12, -1), (AX+q, AY-.742, AZ))]
    T += [bx((.30, .30, .16), (-.98, .02, .30), "paint_dark", .014), cy(.09, .22, (-.98, .02, .30), 'x', "metal_dark", 12), stud_line((AX-.266, AY-.45, AZ+.10), (AX-.266, AY+.45, AZ+.10), 4, (-1, 0, 0), .018), pad(.40, .20, .02, (AX, AY, AZ+.198), "paint_dark")]
    for s in (-1, 1):
        T.append(cvx("sb", [(s*x, y, z) for x, z in ((.74, .16), (.64, .42), (.90, .40), (.96, .20)) for y in (.62, .92)] if s > 0 else [(s*x, y, z) for x, z in ((.60, .16), (.52, .42), (.76, .40), (.80, .20)) for y in (.72, .98)], "paint_dark", .010))
        T += [put(smoke_tube(.052, .25), ((.86-.03*j if s > 0 else -.70+.03*j), .76+.0*j+(.0 if s > 0 else .08)-.12*i, .25+.115*j), (24, 0, -s*(30+24*i))) for i in range(2) for j in range(2)]
    # gunner's sight unit, hatches, commander's viewer
    T += [cvx("isu", [(x, y, z) for x in (-.80, -.28) for y, z in ((.66, .36), (.66, .88), (.56, .93), (.20, .93), (.14, .40))], bevel=.018), bx((.56, .44, .022), (-.54, .47, .935), "paint", .006)]; T.append(put([window(.19, .22, (-.12, 0, 0)), window(.15, .22, (.115, 0, 0), "glass"), pad(.035, .28, .03, (0, 0, 0), "paint_dark")], M=on((-.54, .660, .74), (0, 1, 0), (0, 0, 1))))
    T.append(collar(.28, .055, .045, loc=(-.45, -.18, Z-.006))); T.append(collar(.315, .11, .045, loc=(.42, -.16, Z-.006))); T += [put(periscope(.17, .12, .10), (.42+.40*math.sin(R(a)), -.16+.40*math.cos(R(a)), Z-.004), (0, 0, -a)) for a in (-70, -23, 23, 70)]; T.append(put(periscope(.17, .12, .10), (-.80, .02, Z-.02), (0, 0, 60)))
    T.append(la([(.20, .0), (.20, .05), (.145, .07), (.145, .12), (.17, .13), (.17, .34), (.14, .37), (0, .38)], (.52, -.74, Z-.01), 'z', "paint", 16)); T.append(put([pad(.17, .15, .03, (0, 0, 0), "paint_dark", .010), pad(.13, .11, .012, (0, 0, .029), "lens", .006)], M=on((.52, -.578, Z+.23), (0, 1, 0), (0, 0, 1))))
    # bustle bin with kit
    T.append(cvx("bus", [(x, y, z) for x, y, z in ((-.80, -.90, .175), (.80, -.90, .175), (-.84, -.90, .50), (.84, -.90, .50), (-.76, -1.42, .20), (.76, -1.42, .20), (-.80, -1.46, .50), (.80, -1.46, .50))], bevel=.016)); T.append(bx((1.66, .56, .035), (0, -1.18, .505), "paint", .010)); T.append(pads((.055, .10, .026), [((x, -1.462, .43), (0, -1, -.05), (0, 0, 1)) for x in (-.55, 0, .55)], "metal_dark"))
    T += [put(sack(.48, .34, .30, "gear"), (-.50, -1.18, .52)), put(tarp(.80, .115, "canvas", 3), (.24, -1.28, .635)), put(ammo_can(), (.30, -1.04, .52), (0, 0, 90)), put(ammo_can(), (.62, -1.04, .52), (0, 0, 84))]; T += [put(antenna(1.45), (s*.82, -.80, Z-.10)) for s in (-1, 1)]
    turret = node(T, "turret", RING, root); hatch_node("hatch_gunner", .28, RING+V((-.45, -.18, Z+.04)), turret); hatch_node("hatch_commander", .31, RING+V((.42, -.16, Z+.10)), turret)

    # ---------------- 25 mm chain gun with coax
    TR = RING+V((0, .60, .345)); G = [la([(0, -.25), (.245, -.25), (.25, -.24), (.25, .24), (.245, .25), (0, .25)], axis='x', material="paint", seg=18)]
    G.append(cvx("mant", sym([(.25, .08, .235), (.25, .08, -.235), (.235, .50, .13), (.235, .50, -.16), (.17, .58, .10), (.17, .58, -.12)]), bevel=.016)); G.append(stud_line((-.19, .36, .172), (.19, .36, .172), 4, (0, .25, .97), .018))
    G.append(barrel([(.088, .56), (.088, .70), (.070, .72), (.066, 1.02), (.050, 1.05), (.044, 1.10), (.044, 1.82), (.036, 1.84), (.036, 1.95), (.052, 1.97), (.052, 2.24), (.044, 2.26)], .024, 12, "metal_dark"))
    G.append(studs([((.051*math.cos(a), y, .051*math.sin(a)), (math.cos(a), 0, math.sin(a))) for y in (2.03, 2.10, 2.17) for a in (PI2*i/6+.3 for i in range(6))], .014, 0, "black")); G += [la([(.074, y-.012), (.078, y), (.074, y+.012)], material="metal_dark", seg=12) for y in (.80, .88, .96)]
    G.append(la([(.040, .52), (.040, .60), (.022, .61), (.022, .78), (.012, .782), (0, .74)], (.165, 0, .0), 'y', "metal_dark", 8)); gun = node(G, "gun", TR, turret)
    mark("muzzle", (0, 2.26, 0), gun, rel=gun); mark("muzzle_coax", (.165, .80, 0), gun, rel=gun); mark("optic_gunner", (-.54, .50, .44), gun, rel=gun); mark("muzzle_atgm", (AX, AY+.80, AZ), turret, rel=turret)

    # ---------------- markers and collision
    mark("seat_driver", (-.62, 1.28, .92), root); mark("seat_commander", (.42, -.20, -.42), turret, rel=turret); mark("seat_gunner", (-.45, -.22, -.42), turret, rel=turret)
    for i in range(6): s = -1 if i < 3 else 1; mark(f"seat_cargo_{i+1}", (s*.62, (-1.30, -2.00, -2.70)[i % 3], .80), root, RIGHT if s < 0 else LEFT)
    mark("exit_l", (-2.3, .2, 0), root, LEFT); mark("exit_r", (2.3, .2, 0), root, RIGHT); mark("exit_back", (0, -4.4, 0), root, BACK)
    mark("exhaust_1", (1.60, 1.62, 1.82), root, RIGHT); mark("engine", (.60, 1.85, 1.15), root); mark("fuel", (.55, .3, .85), root); mark("ammo", (.17, -.20, 1.35), root); mark("optic_driver", (-.62, 1.86, 2.10), root); mark("optic_commander", (.42, .32, Z+.24), turret, rel=turret)
    for s, q in ((-1, 'l'), (1, 'r')): mark(f"light_head_{q}", gl(s*1.30, 2.62, .10)+V((-.10, .04, 0)), root); mark(f"light_tail_{q}", (s*1.30, -3.14, 1.02), root, BACK)
    cols(root, [(s*x, y, z) for s in (-1, 1) for x, y, z in ((1.63, 3.05, 1.05), (1.0, 3.22, 1.03), (1.63, 2.7, .45), (1.63, -3.0, .45), (1.63, -3.05, 1.60), (1.42, -3.05, 1.97), (1.42, 1.38, 1.97), (1.63, 2.15, 1.58))], cbox(-1.58, 1.58, -3.36, -3.0, 1.05, 1.79), [(.17+rr*math.sin(PI2*i/8+.39), -.20+rr*math.cos(PI2*i/8+.39), z) for i in range(8) for rr, z in ((1.22, 1.99), (1.02, 2.56))], cbox(-1.41, -.87, -.90, .62, 2.16, 2.55), cbox(-.66, 1.00, -1.66, -1.0, 2.14, 2.47))
    finish("ifv_west", ["muzzle_atgm", "door_ramp"], ["hatch_driver", "hatch_gunner", "hatch_commander", "door_ramp"], ["seat_driver", "seat_commander", "seat_gunner"]+[f"seat_cargo_{i}" for i in range(1, 7)])

# ================================================================= 2S3 / M109 class self-propelled howitzer
def howitzer_shell():
    """155 mm shell standing on z = 0, .74 tall."""
    return J([la([(0, .0), (.070, .0), (.0775, .03), (.0775, .10)], axis='z', material="polymer_green", seg=11), la([(.0775, .10), (.082, .105), (.082, .13), (.0775, .135)], axis='z', material="copper", seg=11), la([(.0775, .135), (.0775, .40), (.066, .54)], axis='z', material="polymer_green", seg=11), la([(.066, .54), (.057, .60)], axis='z', material="yellow", seg=11), la([(.057, .60), (.030, .70), (.022, .74), (0, .74)], axis='z', material="metal_worn", seg=11)])

def aiming_stake(l=1.5, n=5):
    """Red and white surveying pole along Y, flat on z = 0."""
    return J([la([(.017, l*(i/n-.5)), (.017, l*((i+1)/n-.5))], (0, 0, .02), 'y', "red" if i % 2 else "white", 6) for i in range(n)]+[la([(.017, l*.5), (0, l*.5+.06)], (0, 0, .02), 'y', "metal_worn", 6), la([(0, -l*.5-.01), (.017, -l*.5)], (0, 0, .02), 'y', "metal_worn", 6)])

def frying_pan():
    return J([la([(0, 0), (.095, 0), (.125, .040), (.117, .040), (.090, .010), (0, .010)], axis='z', material="metal_dark", seg=12), rod([(0, .115, .034), (0, .30, .046)], .012, "wood_dark", 5)])

def spg():
    root = rig("spg"); H = []
    TX, TW, TH = 1.35, .42, .05; r = .335; ys = [1.95-.80*i for i in range(6)]; ret = ((-1.75, .842), (-.65, .868), (.45, .894), (1.55, .920))
    running_gear(root, TX, TW, TH, .135, ys, r, (2.76, .745, .28), (-2.86, .625, .27), "front", "holes", [(y, z, .085) for y, z in ret], .025, 12)
    for s in (-1, 1): H += [roller(s*TX, y, z, .085, .30, s) for y, z in ret]; H += [swing_arm(s*1.06, s*(TX-.08), y+.34, .55, y, r+TH, .055, True) for y in ys]
    # hull: tub, then a flat box over the tracks with a shallow glacis
    H.append(prof("tub", [(3.30, 1.10), (3.34, 1.00), (2.80, .47), (-3.12, .47), (-3.30, .66), (-3.30, 1.14), (3.05, 1.14)], -1.09, 1.09, bevel=.018, grid=.45))
    D = 1.52; GS = .48/1.38; n = V((0, GS, 1)).normalized(); gl = lambda x, y, h=0: V((x, y, 1.04+(3.38-y)*GS))+n*h; side = lambda z: 1.57-(z-1.10)*.10; ns = V((1, 0, .10)).normalized(); nl = (-ns.x, 0, ns.z)
    H.append(planes("upper", [((0, 0, 1.10), (0, 0, -1)), ((0, 0, D), (0, 0, 1)), ((0, 3.38, 1.04), n), ((0, 3.35, 1.10), (0, 1, -.4)), ((0, -3.31, 1.10), (0, -1, .04))]+[((s*1.57, 0, 1.10), (s, 0, .10)) for s in (-1, 1)]+[((s*1.57, 2.82, 1.10), (s*.75, .66, .15)) for s in (-1, 1)], (0, 0, 1.3), bevel=.020, grid=.42))
    # glacis: transmission covers, folded travel lock, spare links, lamps
    H.append(put([pad(1.16, .92, .022, c=.012), studs([((x, y, .018), (0, 0, 1)) for x in (-.52, -.17, .17, .52) for y in (-.40, .40)], .018), handle((-.30, .0, .02), (-.16, .0, .02), (0, 0, .045)), handle((.16, .0, .02), (.30, .0, .02), (0, 0, .045))], M=on(gl(.60, 2.62), n)))
    H.append(put([pad(1.02, .46, .022, c=.012), studs([((x, y, .018), (0, 0, 1)) for x in (-.45, 0, .45) for y in (-.18, .18)], .018)], M=on(gl(-.56, 2.40), n))); H.append(put(spare_links(6, .30), M=on(gl(-.56, 2.86), n)))
    ring = [(q*math.cos(a), q*math.sin(a)) for q, A in ((.175, [R(200-22*i) for i in range(11)]), (.122, [R(-20+22*i) for i in range(11)])) for a in A]
    H.append(put([rod([(sx*.42, .46, .05), (sx*.10, -.36, .12)], .030, "paint_dark", 7) for sx in (-1, 1)]+[rod([(-.30, .15, .08), (.30, .15, .08)], .022, "paint_dark", 6), prof("clamp", ring, .085, .165, "metal_dark", 0, plane='xy'), cy(.040, 1.02, (0, .46, .05), 'x', "metal_dark", 8)]+[pad(.12, .16, .09, (sx*.42, .46, 0), "paint_dark") for sx in (-1, 1)], M=on(gl(0, 2.42), n)))
    for s in (-1, 1):
        H.append(put([put(lamp(.085, .13), (-.10, .0, .12)), put(lamp(.075, .12, "light_amber"), (.10, .0, .12)), lamp_guard(.46, .25, .26, .015)], M=on(gl(s*1.28, 2.62, -.01), (0, 0, 1)) @ mtx((0, 0, 0), (0, 0, -s*5))))
        H.append(prof("guard", [(2.62, 1.080), (3.12, 1.065), (3.23, .94), (3.245, .955), (3.13, 1.090), (2.62, 1.105)], s*1.11, s*1.60, bevel=0)); H.append(put(mudflap(.46, .28), (s*1.36, 3.235, .955)))
        H.append(prof("shelf", [(2.62, 1.080), (2.62, 1.105), (-3.30, 1.105), (-3.30, 1.080)], s*1.50, s*1.625, bevel=0)); H.append(put(tow_hook(), (s*.78, 3.18, .84), (-34, 0, 0))); H.append(put(tie_down(.055), M=on(gl(s*1.02, 2.20), n)))
    # driver, front left
    H.append(collar(.27, .045, .045, loc=(-.80, 1.60, D-.006))); hatch_node("hatch_driver", .27, (-.80, 1.60, D+.040), root); H += [put(periscope(.18, .12, .10), (-.80+.41*math.sin(R(a)), 1.60+.41*math.cos(R(a)), D-.01 if a else D-.02), (0, 0, -a)) for a in (-42, 0, 42)]
    # engine, front right: intake and radiator louvres, exhaust through the flank; everything behind y = 1.1 stays under the turret
    H.append(put(grille(1.14, .74, 8, h=.045), (.72, 1.60, D-.003))); H.append(put(grille(1.14, .46, 9, 'y', h=.045), (.72, .92, D-.003))); H.append(pad(.70, .62, .022, (-.80, .78, D-.002), c=.012)); H.append(studs([((-.80+x, .78+y, D+.017), (0, 0, 1)) for x in (-.29, .29) for y in (-.25, .25)], .016)); H.append(cy(.080, .035, (-.18, .74, D+.012), 'z', "paint_dark", 12)); H.append(cy(.080, .035, (-.18, 1.45, D+.012), 'z', "paint_dark", 12))
    H.append(put(grille(1.00, .27, 6, h=.045), M=on((side(1.31)-.004, 1.50, 1.31), ns, (0, 0, 1)))); H.append(put(pad(1.10, .05, .035, material="paint"), M=on((side(1.47)-.004, 1.50, 1.47), ns, (0, 0, 1))))
    # flanks: tools right, tow rope and a ladder rung left
    q = lambda y, z: on((side(z), y, z), ns, (0, 1, 0)); H.append(put(shovel(1.05), M=q(.30, 1.38))); H.append(put(pickaxe(.90), M=q(-.85, 1.31))); H.append(put(crowbar(1.15), M=q(.28, 1.20))); H.append(put(sledge(.80), M=q(-1.95, 1.33))); H += [put(pad(.05, h, .066, material="gear_dark", c=.012), M=on((side(z), y, z), ns, (0, 0, 1))) for y, z, h in ((.55, 1.29, .30), (-.05, 1.29, .30), (-1.12, 1.31, .10), (-.70, 1.31, .10), (-2.15, 1.33, .10), (-1.80, 1.33, .10))]
    H.append(put(extinguisher(), M=on((side(1.31), -2.75, 1.31), ns, (0, 0, 1))))
    zz = lambda z: -(side(z)+.026); H.append(cable([(zz(1.42), 1.95, 1.40), (zz(1.40), 1.0, 1.41), (zz(1.40), -.1, 1.39), (zz(1.40), -1.2, 1.41), (zz(1.42), -2.2, 1.40)], .020)); H += [put(pad(.05, .09, .055, material="gear_dark"), M=on((-side(1.40), y, 1.40), nl, (0, 0, 1))) for y in (1.45, .45, -.65, -1.75)]
    for y0, y1 in ((.95, .05), (-.05, -.95), (-1.05, -1.95)): H.append(put([bx((y0-y1, .20, .055), (0, 0, .022), "paint", .012)]+[pad(.05, .08, .022, (c, .07, .049), "metal_dark") for c in (-.28, .28)], M=on((-side(1.23), (y0+y1)/2, 1.23), nl, (0, 0, 1))))
    H.append(handle((-side(1.3)+.01, 2.18, 1.28), (-side(1.3)+.01, 1.90, 1.28), (-.07, 0, 0), .014)); H.append(put(k.jerrycan((0, 0, 0)), M=on((-side(1.30)-.09, -2.55, 1.315), (0, 0, 1), (0, 1, 0)))); H.append(put(pad(.36, .035, .185, material="gear_dark", c=.02), M=on((-side(1.30), -2.55, 1.30), nl, (0, 0, 1))))
    # stern: doorway, folded recoil spades, lamps
    H.append(put(pad(.74, .66, .006, material="black", c=.002), M=on((0, -3.306, 1.07), (0, -1, .02), (0, 0, 1)))); H += [put(tie_down(.055), (s*1.38, -3.14, D-.004)) for s in (-1, 1)]
    for s in (-1, 1):
        H.append(cvx("spade", [(s*x, y, z) for x in (.56, 1.24) for y, z in ((-3.445, .74), (-3.490, .76), (-3.365, 1.40), (-3.410, 1.42))], bevel=.010, grid=.35)); H.append(bx((.70, .07, .07), (s*.90, -3.470, .74), "metal_worn", .010)); H += [cvx("rib", [(s*x+dx, y, z) for dx in (-.022, .022) for y, z in ((-3.48, .80), (-3.55, .84), (-3.41, 1.36), (-3.44, 1.34))], "paint", 0) for x in (.70, .90, 1.10)]
        H += [cvx("arm", [(s*x+dx, y, z) for dx in (-.025, .025) for y, z in ((-3.28, .58), (-3.28, .70), (-3.44, .84), (-3.46, .74))], "paint_dark", 0) for x in (.68, 1.02)]; H += [bx((.12, .10, .10), (s*x, -3.335, 1.36), "paint_dark", .010) for x in (.70, 1.10)]
        H.append(put([bx((.16, .06, .20), (0, 0, 0), "paint_dark", .010), put(la([(.050, 0), (0, .02)], axis='y', material="light_red", seg=10), (0, .031, .045)), put(la([(.040, 0), (0, .015)], axis='y', material="light_amber", seg=10), (0, .031, -.05))], (s*1.43, -3.33, 1.31), BACK)); H.append(put(mudflap(.44, .38), (s*1.36, -3.265, 1.095), BACK)); H.append(put(tow_hook(), (s*.36, -3.27, .60), (0, 0, 180)))
    H.append(put([bx((.22, .06, .16), (0, 0, 0), "paint", .012), la([(.07, .03), (.08, .06), (.038, .10), (.028, .07)], axis='y', material="metal_dark", seg=10)], (0, -3.27, .60), BACK))
    k.join(H, "hull", (0, 0, 0), root)
    o = lambda x, y, z: (x-.46, y+3.33, z-1.07); door = [bx((.86, .055, .78), o(0, -3.345, 1.07), "paint", .016), put([pad(.58, .50, .020, c=.014), pad(.24, .11, .045, (0, .12, .016), "paint_dark"), pad(.18, .06, .010, (0, .12, .061), "lens", .003), handle((-.33, -.16, 0), (-.33, -.02, 0), (0, 0, .055), .013), pad(.10, .13, .03, (-.33, .10, 0), "paint_dark")], M=on(o(0, -3.372, 1.07), (0, -1, 0), (0, 0, 1)))]
    door += [cy(.028, .16, o(.455, -3.35, z), 'z', "metal_dark", 7) for z in (.82, 1.32)]; node(door, "door_back", (.46, -3.33, 1.07), root)

    # ---------------- turret: big sloped box, slot for the gun rotor
    RING = V((0, -1.15, D+.02)); B, Z = .07, 1.20; T = []; L = 14
    body = planes("shell", [((0, 0, B), (0, 0, -1)), ((0, 0, Z), (0, 0, 1)), ((0, .15, Z), (0, math.sin(R(4)), math.cos(R(4)))), ((0, 1.42, B), (0, math.cos(R(19)), math.sin(R(19)))), ((0, -1.80, B), (0, -math.cos(R(6)), math.sin(R(6))))]+[w for s in (-1, 1) for w in (wall((.70, 1.42), (1.46, .62), B, 17, s), wall((1.46, .62), (1.46, -1.45), B, L, s), wall((1.46, -1.45), (1.12, -1.80), B, 9, s))], (0, 0, .6), bevel=0)
    k.cut(body, bx((.67, 1.6, 1.03), (0, 1.25, .615), "paint", 0)); T.append(rebevel(body, .020, 12, .42)); T.append(la([(1.16, -.02), (1.16, .09), (0, .09)], axis='z', material="paint_dark", seg=34))
    tl = math.tan(R(L)); sd = lambda z: 1.46-(z-B)*tl; na = V((math.cos(R(L)), 0, math.sin(R(L)))); fr = lambda z: 1.42-(z-B)*math.tan(R(19)); nf = V((0, math.cos(R(19)), math.sin(R(19)))); on_side = lambda s, y, z, up=(0, 0, 1): on((s*sd(z), y, z), (s*na.x, 0, na.z), up)
    T.append(rod([(-.40, fr(.10)+.005, .10), (-.40, fr(1.15)+.005, 1.15)], .020, "paint_dark", 4)); T.append(rod([(.40, fr(.10)+.005, .10), (.40, fr(1.15)+.005, 1.15)], .020, "paint_dark", 4))
    for s in (-1, 1):
        # crew door with hinges and a grab handle, steps, stowage box behind it
        T.append(put([pad(.70, .74, .030, c=.018), pad(.50, .52, .014, (0, 0, .029), c=.010), pad(.10, .16, .05, (-.36*s, .22, 0), "paint_dark"), pad(.10, .16, .05, (-.36*s, -.22, 0), "paint_dark"), handle((.24*s, -.08, .03), (.24*s, .08, .03), (0, 0, .055), .013), cy(.034, .03, (0, .20, .045), 'z', "metal_dark", 8)], M=on_side(s, .02, .60)))
        T += [handle(V((s*(sd(z)-.01), .16, z)), V((s*(sd(z)-.01), -.12, z)), (s*.06, 0, 0), .013) for z in (.12,)]; T.append(rod([(s*(sd(1.08)), .52, 1.08), (s*(sd(1.08)+.055), .48, 1.10), (s*(sd(1.08)+.055), -1.25, 1.10), (s*(sd(1.08)), -1.29, 1.08)], .013, "paint_dark"))
        T.append(cvx("box", [(s*x, y, z) for x, z in ((1.30, .13), (1.590, .15), (1.590, .56), (1.26, .66)) for y in (-.52, -1.42)], bevel=.014)); T.append(cvx("lid", [(s*x, y, z) for x, z in ((1.255, .655), (1.255, .685), (1.612, .578), (1.612, .540)) for y in (-.51, -1.43)], bevel=0)); T.append(pads((.05, .10, .026), [((s*1.591, y, .49), (s, 0, 0), (0, 0, 1)) for y in (-.72, -1.22)], "metal_dark"))
        # smoke dischargers on the front corners, lifting eyes, antennas
        c = V((s*1.09, 1.03, .45)); w = V((s*.80, .76, 0)).normalized(); T.append(put(bx((.36, .10, .16), (0, 0, 0), "paint_dark", .010), M=on(c-w*.10, (0, 0, 1), w))); T += [put(smoke_tube(.052, .25), c-w*.06+V((-w.y*.115*i, w.x*.115*i, .0)), (26, 0, -s*(43+9*i*s))) for i in (-1, 0, 1)]
        T += [put(tie_down(.055), (s*1.02, y, Z-.004)) for y in (.62, -1.40)]; T.append(put(antenna(1.6), (s*.80, -1.52, Z-.01)))
    T += [put(aiming_stake(1.62), M=on_side(1, -.42, z, (0, 1, 0)) @ mtx((0, 0, .03))) for z in (.985, 1.045)]; T += [put(pad(.05, .13, .085, material="gear_dark", c=.012), M=on_side(1, y, 1.015)) for y in (.10, -.95)]
    T.append(put(spare_links(4, .34), M=on_side(-1, -.96, .87)))
    # panoramic sight under its armoured hood, gunner's hatch, ventilator dome
    T += [cvx("hood", [(-.62+x, .56+y, z) for x in (-.21, .21) for y, z in ((-.24, 1.18), (.20, 1.14), (.20, 1.42), (.10, 1.49), (-.18, 1.49), (-.24, 1.40))], bevel=.018), put(window(.27, .15), M=on((-.62, .762, 1.345), (0, 1, 0), (0, 0, 1))), pad(.46, .44, .02, (-.62, .52, 1.488), "paint_dark")]
    T.append(collar(.30, .055, .045, loc=(-.56, -.28, Z-.006))); T.append(put(periscope(.17, .12, .10), (-.95, -.10, Z-.01), (0, 0, 60))); T.append(put(periscope(.17, .12, .10), (-.22, .10, Z-.01), (0, 0, -20)))
    T.append(la([(.30, 0), (.30, .045), (.245, .055), (.235, .10), (.17, .155), (.07, .180), (0, .182)], (-.02, -1.18, Z-.005), 'z', "paint", 18)); T.append(la([(.31, -.0), (.36, .0), (.36, .02), (.30, .03)], (-.02, -1.18, Z-.002), 'z', "paint_dark", 18)); T.append(pad(.62, .50, .024, (.02, -.62, Z-.002), c=.014)); T.append(studs([((.02+x, -.62+y, Z+.020), (0, 0, 1)) for x in (-.25, .25) for y in (-.19, .19)], .017))
    # back wall: ammunition doors and a rack with the crew's things
    rr = lambda z: -1.80+(z-B)*math.tan(R(6)); T += [put([pad(.62, .52, .026, c=.016), pad(.10, .09, .05, (sx*.27, .16, 0), "paint_dark"), pad(.10, .09, .05, (sx*.27, -.16, 0), "paint_dark"), handle((-sx*.20, -.07, .02), (-sx*.20, .07, .02), (0, 0, .05), .012)], M=on((sx*.38, rr(.86), .86), (0, -1, .105), (0, 0, 1))) for sx in (-1, 1)]
    T.append(put(basket(2.10, .42, .36, 2, 5), (0, -2.005, .17))); T += [put(howitzer_shell(), (-.93+.175*i, -1.99+.02*(i % 2), .18)) for i in range(3)]; T += [put(tarp(.92, .125, "canvas", 3), (.06, -1.96, .30)), put(tarp(.80, .10, "gear", 2), (.08, -1.98, .52)), put(sack(.44, .32, .44, "gear"), (.78, -1.98, .18))]
    T.append(put(frying_pan(), M=on((.40, -2.232, .34), (0, -1, 0), (0, 0, 1)) @ mtx((0, 0, 0), (0, 0, 7)))); T.append(put(ammo_can(), (-.42, -1.99, .19), (0, 0, 88)))
    turret = node(T, "turret", RING, root); hatch_node("hatch_gunner", .30, RING+V((-.56, -.28, Z+.045)), turret)

    # ---------------- 155 mm gun: the rotor fills the slot at every elevation
    TR = RING+V((0, .95, .57)); G = [la([(0, -.325), (.44, -.325), (.45, -.31), (.45, .31), (.44, .325), (0, .325)], axis='x', material="paint", seg=26)]
    G.append(cvx("shield", sym([(.30, .36, .25), (.30, .36, -.28), (.27, .50, .225), (.27, .50, -.255), (.195, .68, .165), (.195, .68, -.185)]), bevel=.018)); G.append(stud_line((-.20, .52, .222), (.20, .52, .222), 4, (0, .33, .94), .018)); G.append(la([(.200, .64), (.200, .74), (.178, .77), (.15, .775)], material="paint_dark", seg=18))
    G.append(barrel([(.150, .72), (.150, 1.02), (.138, 1.04), (.134, 1.52), (.146, 1.53), (.146, 1.59), (.132, 1.60), (.128, 2.12), (.172, 2.24), (.186, 2.32), (.186, 2.94), (.172, 3.02), (.122, 3.14), (.116, 3.74), (.128, 3.75), (.128, 3.82), (.114, 3.83), (.111, 4.26)], .0775, 18)); G.append(la([(.188, 2.42), (.194, 2.43), (.194, 2.47), (.188, 2.48)], material="paint_dark", seg=18)); G.append(la([(.188, 2.78), (.194, 2.79), (.194, 2.83), (.188, 2.84)], material="paint_dark", seg=18))
    # double-baffle muzzle brake: rings and bridges round a dark core
    G.append(la([(.108, 4.20), (.108, 4.84)], material="metal_dark", seg=16)); G.append(disc(.0785, (0, 4.74, 0), 'y', "black", 18)); G += [la([(.10, a), (.150, a+.02), (.178, a+w*.55), (.178, a+w), (.10, a+w)], material="paint", seg=18) for a, w in ((4.20, .16), (4.44, .13), (4.67, .13))]; G.append(la([(.10, 4.80), (.150, 4.82), (.178, 4.85), (.178, 4.90), (.0775, 4.90), (.0775, 4.73)], material="paint", seg=18)); G += [bx((.17, .62, .05), (0, 4.53, z), "paint", .012) for z in (-.142, .142)]
    G += [la([(.085, .58), (.085, 1.42), (.070, 1.45), (0, 1.46)], (0, 0, -.225), 'y', "paint_dark", 12), bx((.13, .08, .20), (0, 1.36, -.150), "paint_dark", .012)]
    G += [la([(.042, .36), (.042, .78), (.052, .79), (.052, .86), (.040, .86), (.040, .84)], (-.262, 0, .080), 'y', "metal_dark", 10), la([(.040, .84), (0, .85)], (-.262, 0, .080), 'y', "lens", 10), disc(.040, (-.262, .825, .080), 'y', "black", 10), bx((.05, .16, .10), (-.262, .46, .04), "paint_dark", .008)]
    gun = node(G, "gun", TR, turret); mark("muzzle", (0, 4.90, 0), gun, rel=gun); mark("optic_gunner", (-.262, .92, .080), gun, rel=gun)

    # ---------------- commander's cupola with the heavy machine gun
    CUP = RING+V((.52, -.22, Z-.01)); C = [collar(.33, .15, .05), la([(.45, .0), (.45, .05), (.36, .07)], axis='z', material="paint_dark", seg=18)]
    C += [put(periscope(.17, .12, .10), (.43*math.sin(R(a)), .43*math.cos(R(a)), .05), (0, 0, -a)) for a in (-115, -62, 0, 62, 115)]; C += pintle(.58)
    t2 = node(C, "turret2", CUP, turret); hatch_node("hatch_commander", .325, CUP+V((0, 0, .155)), t2); mg_node(mg_east(), .58, CUP, 1.24, t2); mark("optic_commander", (0, -.10, .86), t2, rel=t2)

    # ---------------- markers and collision
    mark("seat_driver", (-.80, 1.50, .58), root); mark("seat_commander", (.52, -.28, -.30), turret, rel=turret); mark("seat_gunner", (-.56, .10, -.30), turret, rel=turret); mark("seat_cargo_1", (-.50, -.90, -.30), turret, rel=turret); mark("seat_cargo_2", (.50, -1.00, -.30), turret, rel=turret)
    mark("exit_l", (-2.3, .9, 0), root, LEFT); mark("exit_r", (2.3, .9, 0), root, RIGHT); mark("exit_back", (0, -4.4, 0), root, BACK)
    mark("exhaust_1", (side(1.31)+.08, 1.50, 1.31), root, RIGHT); mark("engine", (.62, 1.75, 1.0), root); mark("fuel", (-1.25, -.40, 1.28), root); mark("ammo", (0, -1.35, .50), turret, rel=turret); mark("optic_driver", (-.80, 2.14, 1.72), root)
    for s, e in ((-1, 'l'), (1, 'r')): mark(f"light_head_{e}", gl(s*1.28, 2.66, .12), root); mark(f"light_tail_{e}", (s*1.43, -3.40, 1.35), root, BACK)
    cols(root, [(s*x, y, z) for s in (-1, 1) for x, y, z in ((1.10, 3.38, 1.04), (1.58, 2.85, 1.10), (1.58, 2.72, .42), (1.58, -3.20, .42), (1.58, -3.34, 1.10), (1.54, -3.34, D), (1.54, 2.0, D))], [(s*x, -1.15+y, D+z) for s in (-1, 1) for x, y, z in ((.70, 1.42, .09), (1.46, .62, .09), (1.46, -1.45, .09), (1.12, -1.80, .09), (.60, 1.04, 1.21), (1.18, .48, 1.21), (1.18, -1.36, 1.21), (.92, -1.68, 1.21))], cbox(.14, .92, -1.72, -1.0, D+1.20, D+1.42), cbox(-1.06, 1.06, -3.40, -2.86, D+.17, D+.66))
    finish("spg", ["turret2", "gun2", "muzzle2", "door_back"], ["turret2", "gun2", "hatch_driver", "hatch_gunner", "hatch_commander", "door_back"], ["seat_driver", "seat_commander", "seat_gunner", "seat_cargo_1", "seat_cargo_2"], coax=False)

# ================================================================= ZSU-23-4 class self-propelled flak
def rubber_duck():
    """Crew mascot, about 12 cm tall, looking along +Y."""
    P = [k.ellipsoid("d", (.058, .082, .046), (0, 0, .044), "yellow", 10, 7), k.ellipsoid("d", (.040, .040, .038), (0, .048, .112), "yellow", 9, 6), cvx("tail", [(-.026, -.055, .055), (.026, -.055, .055), (0, -.108, .088), (0, -.050, .030)], "yellow", 0), cvx("beak", [(-.024, .080, .104), (.024, .080, .104), (-.017, .114, .100), (.017, .114, .100), (0, .080, .120)], "orange", 0)]
    return J(P+[studs([((s*.024, .078, .124), (s*.55, .8, .2)) for s in (-1, 1)], .008, 0, "black", 6)])

def spaag():
    root = rig("spaag"); H = []
    TX, TW, TH = 1.325, .37, .048; r = .335; hub = r+TH; ys = [1.93-.765*i for i in range(6)]
    running_gear(root, TX, TW, TH, .125, ys, r, (2.70, .715, .265), (-2.72, .74, .275), "rear", "ribs", [(y, hub, r) for y in ys[::-1]], .03, 12, 7)
    for s in (-1, 1): H += [swing_arm(s*1.08, s*(TX-.06), y+.32, .53, y, hub, .052, True) for y in ys]+[bx((.12, .13, .07), (s*1.16, y+.10, .83), "rubber", .012) for y in (ys[0], ys[-1])]
    # hull: narrow tub under a full-width box, 28 degree glacis, stern plate leaning forward
    D = 1.44; HW = 1.50; H.append(prof("tub", [(3.16, 1.02), (3.20, .94), (2.72, .46), (-2.92, .46), (-3.20, .76), (-3.20, 1.10), (3.0, 1.10)], -1.12, 1.12, bevel=.018, grid=.45))
    GS = .46/.88; n = V((0, GS, 1)).normalized(); gl = lambda x, y, h=0: V((x, y, .98+(3.24-y)*GS))+n*h; side = lambda z: HW-(z-1.07)*.05; ns = V((1, 0, .05)).normalized(); nl = V((-ns.x, 0, ns.z)); nr = V((0, -1, .42)).normalized(); rear = lambda z: -3.24+(z-1.07)*.42
    H.append(planes("upper", [((0, 0, 1.07), (0, 0, -1)), ((0, 0, D), (0, 0, 1)), ((0, 3.24, .98), n), ((0, 3.10, 1.07), (0, 1, -.6)), ((0, -3.24, 1.07), nr)]+[((s*HW, 0, 1.07), (s, 0, .05)) for s in (-1, 1)]+[((s*HW, 2.86, 1.07), (s*.72, .68, .12)) for s in (-1, 1)], (0, 0, 1.25), bevel=.020, grid=.42))
    # glacis: spare links, inspection covers, lamps
    H.append(put(spare_links(8, .30), M=on(gl(0, 2.94), n)))
    H.append(put([pad(.96, .40, .022, c=.012), studs([((x, y, .018), (0, 0, 1)) for x in (-.42, 0, .42) for y in (-.15, .15)], .018), handle((-.08, 0, .02), (.08, 0, .02), (0, 0, .045))], M=on(gl(.62, 2.60), n)))
    for s in (-1, 1):
        H.append(put([put(lamp(.090, .14), (0, .0, .13)), lamp_guard(.27, .25, .25, .014)], M=on(gl(s*1.20, 2.74, -.01), (0, 0, 1)) @ mtx((0, 0, 0), (0, 0, -s*5)))); H.append(put(bx((.06, .06, .08), (0, 0, .03), "light_amber", .012), gl(s*1.38, 2.56)))
        H.append(prof("guard", [(2.60, 1.055), (3.02, 1.045), (3.16, .92), (3.175, .935), (3.03, 1.070), (2.60, 1.080)], s*1.12, s*1.555, bevel=0)); H.append(put(mudflap(.42, .26), (s*1.335, 3.165, .935)))
        H.append(prof("shelf", [(2.62, 1.055), (2.62, 1.080), (-3.22, 1.080), (-3.22, 1.055)], s*1.45, s*1.560, bevel=0)); H.append(put(tow_hook(), (s*.70, 3.07, .80), (-44, 0, 0))); H.append(put(tie_down(.055), M=on(gl(s*.98, 2.46), n)))
    # driver, front left; filter housing on the right
    H.append(collar(.265, .045, .045, loc=(-.64, 2.05, D-.006))); hatch_node("hatch_driver", .265, (-.64, 2.05, D+.040), root); H += [put(periscope(.18, .12, .10), (-.64+.40*math.sin(R(a)), 2.05+.40*math.cos(R(a)), D-.01 if a else D-.055), (0, 0, -a)) for a in (-44, 0, 44)]
    H.append(put(grille(.62, .40, 5, h=.045), (.86, 2.06, D-.003))); H.append(la([(.165, 0), (.165, .05), (.13, .06), (.12, .10), (.06, .13), (0, .135)], (.30, 2.12, D-.004), 'z', "paint", 14)); H.append(cy(.075, .035, (1.26, 1.62, D+.012), 'z', "paint_dark", 11)); H.append(cy(.075, .035, (-1.26, 1.62, D+.012), 'z', "paint_dark", 11))
    # engine deck and the two exhausts
    H.append(put(grille(1.90, .40, 5, h=.040), (0, -2.24, D-.003))); H += [stud_line((-1.30, y, D), (1.30, y, D), 9, (0, 0, 1), .017) for y in (-1.98, -3.00)]
    for s in (-1, 1):
        H.append(put(grille(.90, .42, 6, h=.040), (s*.49, -2.72, D-.003))); H.append(pad(.36, .80, .022, (s*1.22, -2.48, D-.002), c=.012)); H.append(handle((s*1.22-.07, -2.48, D+.02), (s*1.22+.07, -2.48, D+.02), (0, 0, .035)))
        m = V((s*ns.x, 0, ns.z)); H.append(put(grille(.86, .26, 5, h=.055), M=on((s*side(1.26), -2.52, 1.26), m, (0, 0, 1))))
        # flat stowage boxes along the flank
        for y0, y1 in ((2.30, 1.42), (1.34, .30))+(((-.88, -1.92),) if s < 0 else ((.22, -.60), (-.68, -1.36))): H.append(put([bx((y0-y1, .27, .060), (0, 0, .026), "paint", .012), pad(y0-y1-.10, .035, .014, (0, .075, .055), "paint")]+[pad(.05, .08, .024, (c*(y0-y1), .085, .054), "metal_dark") for c in (-.3, .3)], M=on((s*side(1.25), (y0+y1)/2, 1.25), m, (0, 0, 1))))
    # right: tow rope over the boxes; left: tools and a fire extinguisher
    H.append(cable([(side(1.41)+.024, 2.20, 1.415), (side(1.41)+.024, 1.2, 1.418), (side(1.41)+.024, .1, 1.408), (side(1.41)+.024, -.7, 1.418), (side(1.41)+.024, -1.45, 1.412)], .019)); H += [put(pad(.05, .08, .05, material="gear_dark"), M=on((side(1.41), y, 1.41), ns, (0, 0, 1))) for y in (1.38, .26, -.64)]
    H.append(put(shovel(.98), M=on((-side(1.33), -.32, 1.33), nl, (0, 1, 0)))); H.append(put(crowbar(1.0), M=on((-side(1.18), -.30, 1.18), nl, (0, -1, 0)))); H += [put(pad(.05, .26, .062, material="gear_dark", c=.012), M=on((-side(1.26), y, 1.26), nl, (0, 0, 1))) for y in (-.02, -.60)]
    H.append(put(extinguisher(), M=on((side(1.26), -1.50, 1.25), ns, (0, 0, 1)))); H.append(put(k.jerrycan((0, 0, 0)), M=on((side(1.29)+.09, -1.83, 1.31), (0, 0, 1), (0, 1, 0)))); H.append(put(pad(.36, .035, .185, material="gear_dark", c=.02), M=on((side(1.29), -1.83, 1.29), ns, (0, 0, 1))))
    # stern: spare road wheel, lamps, hooks
    w = rwheel("spare", .30, .26, (0, 0, 0), 1, root, "ribs", 18); w.parent = None; H.append(put(w, M=Matrix.Translation((0, rear(1.18)-.13, 1.12)) @ Euler((0, 0, R(-90))).to_matrix().to_4x4() @ Matrix.Rotation(R(-6), 4, 'Y'))); H.append(la([(.05, 0), (.05, .30), (.03, .32), (0, .32)], (0, rear(1.18), 1.12), 'y', "paint_dark", 8, (0, 0, 180)))
    for s in (-1, 1):
        H.append(put([pad(.62, .27, .020, c=.012), studs([((x, y, .017), (0, 0, 1)) for x in (-.26, .26) for y in (-.09, .09)], .016)], M=on((s*.72, rear(1.26), 1.26), nr, (0, 0, 1))))
        H.append(put([bx((.15, .06, .18), (0, 0, 0), "paint_dark", .010), bx((.11, .012, .06), (0, .032, .04), "light_red", 0), bx((.11, .012, .045), (0, .032, -.035), "light_amber", 0)], (s*1.30, rear(1.18)-.02, 1.19), BACK)); H.append(put(mudflap(.40, .36), (s*1.33, -3.15, 1.055), BACK)); H.append(put(tow_hook(), (s*.72, -3.20, .88), BACK))
    k.join(H, "hull", (0, 0, 0), root)

    # ---------------- turret: wide flat box, open slot for the guns
    RING = V((0, -.10, D+.02)); B, Z = .05, .82; T = []; L = 10
    body = planes("shell", [((0, 0, B), (0, 0, -1)), ((0, 0, Z), (0, 0, 1)), ((0, 1.50, B), (0, math.cos(R(12)), math.sin(R(12)))), ((0, -1.62, B), (0, -math.cos(R(8)), math.sin(R(8))))]+[w_ for s in (-1, 1) for w_ in (wall((1.02, 1.50), (1.38, 1.06), B, 11, s), wall((1.38, 1.06), (1.38, -1.12), B, L, s), wall((1.38, -1.12), (.96, -1.62), B, 10, s))], (0, 0, .4), bevel=0)
    k.cut(body, bx((.80, 1.6, 1.2), (0, 1.50, .71), "paint", 0)); T.append(rebevel(body, .020, 12, .40)); T.append(la([(1.16, -.02), (1.16, .07), (0, .07)], axis='z', material="paint_dark", seg=34))
    tl = math.tan(R(L)); sd = lambda z: 1.38-(z-B)*tl; na = V((math.cos(R(L)), 0, math.sin(R(L)))); on_side = lambda s, y, z, up=(0, 0, 1): on((s*sd(z), y, z), (s*na.x, 0, na.z), up); fr = lambda z: 1.50-(z-B)*math.tan(R(12)); nf = (0, math.cos(R(12)), math.sin(R(12)))
    for s in (-1, 1):
        # ammunition doors: front, side and roof; ventilation box; rail
        T.append(put([pad(.44, .56, .026, c=.014), studs([((x, y, .022), (0, 0, 1)) for x in (-.18, .18) for y in (-.23, 0, .23)], .017)], M=on((s*.69, fr(.42), .42), nf, (0, 0, 1))))
        T.append(put([pad(.98, .56, .028, c=.016), pad(.76, .36, .012, (0, 0, .027), c=.010), handle((-.20, .0, .035), (-.06, .0, .035), (0, 0, .05), .012), handle((.06, .0, .035), (.20, .0, .035), (0, 0, .05), .012)]+[pad(.13, .09, .045, (x, .27, 0), "paint_dark") for x in (-.30, .30)], M=on_side(s, .46, .41)))
        T.append(cvx("vent", [(s*x, y, z) for x, z in ((1.22, .22), (1.455, .24), (1.440, .56), (1.20, .64)) for y in (-.30, -.98)], bevel=.014)); T.append(put(grille(.54, .24, 4, h=.03), M=on((s*1.450, -.64, .40), (s, 0, .05), (0, 0, 1)))); T.append(rod([(s*sd(.76), .96, .74), (s*(sd(.76)+.05), .92, .76), (s*(sd(.76)+.05), -1.02, .76), (s*sd(.76), -1.06, .74)], .013, "paint_dark"))
        T.append(put([pad(.44, .52, .024, c=.014), studs([((x, y, .020), (0, 0, 1)) for x in (-.17, .17) for y in (-.21, .21)], .016), handle((-.07, -.12, .02), (.07, -.12, .02), (0, 0, .04))], (s*.70, .62, Z-.002))); T += [put(tie_down(.055), (s*x, y, Z-.004)) for x, y in ((1.12, 1.02), (1.08, -1.05))]
        # sight heads
        T.append(la([(.17, 0), (.17, .04), (.125, .05), (.125, .18), (.095, .225), (0, .235)], (s*.72, 1.10, Z-.006), 'z', "paint", 15)); T.append(put(window(.13, .09), M=on((s*.72, 1.218, Z+.12), (0, 1, 0), (0, 0, 1)))); T.append(put(bx((.20, .10, .022), (0, 0, 0), "paint_dark", .005), (s*.72, 1.19, Z+.205), (-8, 0, 0)))
        # bins on the back wall
        T.append(put(bin_(.62, .25, .36, (0, -1), 2), (s*.46, -1.68, .22)))
    T.append(collar(.27, .07, .045, loc=(-.74, -.14, Z-.006))); T.append(collar(.27, .05, .045, loc=(.74, -.14, Z-.006))); T += [put(periscope(.17, .12, .10), (-.74+.38*math.sin(R(a)), -.14+.38*math.cos(R(a)), Z-.004), (0, 0, -a)) for a in (-60, 0, 60)]; T.append(put(periscope(.16, .12, .09), (.74, .24, Z-.004)))
    T.append(put([pad(.70, .74, .026, c=.016), studs([((x, y, .022), (0, 0, 1)) for x in (-.30, 0, .30) for y in (-.32, .32)], .017), handle((-.22, -.07, .02), (-.22, .07, .02), (0, 0, .045)), handle((.22, -.07, .02), (.22, .07, .02), (0, 0, .045))], (0, .22, Z-.002)))
    T.append(la([(.30, 0), (.30, .04), (.25, .05), (.25, .09), (0, .09)], (0, -.92, Z-.006), 'z', "paint_dark", 20)); T.append(put(tarp(1.05, .105, "canvas", 3), (-.16, -1.69, .70))); T.append(put(sack(.32, .24, .26, "gear"), (.60, -1.68, .59))); T.append(put(antenna(1.5), (.92, -1.16, Z-.02))); T.append(put(antenna(1.1, 4), (-.92, -1.16, Z-.02)))
    T.append(put(rubber_duck(), (.98, .86, Z), (0, 0, -24)))
    turret = node(T, "turret", RING, root); hatch_node("hatch_commander", .27, RING+V((-.74, -.14, Z+.060)), turret); hatch_node("hatch_gunner", .27, RING+V((.74, -.14, Z+.040)), turret)

    # ---------------- four 23 mm guns on one cradle
    TR = RING+V((0, 1.10, .45)); G = [prof("cradle", [(-.30, -.14), (-.30, .16), (-.20, .24), (.22, .24), (.36, .15), (.36, -.17), (.22, -.24), (-.20, -.24)], -.345, .345, bevel=.014, grid=.35), cy(.10, .784, (0, 0, 0), 'x', "metal_dark", 14)]
    G.append(put([pad(.60, .44, .040, c=.020), studs([((x, y, .036), (0, 0, 1)) for x in (-.25, 0, .25) for y in (-.18, .18)], .017)], M=on((0, .355, -.01), (0, 1, 0), (0, 0, 1)))); G += [pad(.24, .30, .022, (sx*.165, -.02, .238)) for sx in (-1, 1)]+[handle((sx*.165-.06, -.02, .258), (sx*.165+.06, -.02, .258), (0, 0, .035), .010) for sx in (-1, 1)]
    XZ = [(sx*.165, sz*.118) for sz in (1, -1) for sx in (-1, 1)]
    for x, z in XZ:
        G.append(la([(.082, .385), (.082, .44), (.062, .46), (.062, .80), (.070, .81), (.070, .85), (.062, .86), (.062, 1.26), (.070, 1.27), (.070, 1.32), (.046, 1.36), (.028, 1.38), (.027, 1.66)], (x, 0, z), 'y', "metal_dark", 10)); G.append(la([(.027, 1.66), (.040, 1.68), (.044, 1.74), (.062, 1.95), (.054, 1.95)], (x, 0, z), 'y', "metal_worn", 10)); G.append(la([(.054, 1.95), (.022, 1.80), (0, 1.80)], (x, 0, z), 'y', "black", 10))
    G += [bx((.46, .045, .035), (0, 1.06, z), "paint_dark", 0) for z in (-.118, .118)]+[bx((.035, .045, .30), (x, 1.06, 0), "paint_dark", 0) for x in (-.165, .165)]
    G += [rod([(sx*.255, .36, .0), (sx*.265, .50, .02), (sx*.262, 1.18, .03), (sx*.20, 1.29, sz*.118)], .013, "rubber", 5) for sx in (-1, 1) for sz in (1, -1)]
    gun = node(G, "gun", TR, turret); mark("muzzle", (0, 1.95, 0), gun, rel=gun); mark("optic_gunner", (0, .95, .40), gun, rel=gun)
    for i, (x, z) in enumerate(XZ): mark(f"muzzle_{i+1}", (x, 1.95, z), gun, rel=gun)

    # ---------------- radar: spins about Z on its pedestal
    A = [la([(.23, .0), (.23, .05), (.14, .08), (.12, .16), (0, .16)], axis='z', material="paint_dark", seg=18), bx((.44, .16, .07), (0, -.06, .17), "paint_dark", .012)]
    A += [cvx("yoke", [(s*x, y, z) for x in (.19, .225) for y, z in ((-.15, .16), (.03, .16), (.0, .56), (-.10, .56))], "paint", .008) for s in (-1, 1)]+[cy(.05, .50, (0, -.05, .50), 'x', "metal_dark", 10), bx((.30, .19, .28), (0, -.115, .50), "paint", .016), put(grille(.22, .20, 4, h=.022), M=on((0, -.21, .50), (0, -1, 0), (0, 0, 1)))]
    A.append(la([(.0, -.025), (.20, .0), (.34, .055), (.45, .135), (.462, .150), (.455, .158), (.435, .148), (.33, .078), (.19, .022), (.0, .0)], (0, .02, .50), 'y', "paint", 26)); A += [la([(q, y), (q+.010, y+.010), (q+.020, y+.006)], (0, .02, .50), 'y', "paint_dark", 26) for q, y in ((.19, .024), (.33, .080))]
    A += [rod([(.42*math.cos(a), .165, .50+.42*math.sin(a)), (.035*math.cos(a), .44, .50+.035*math.sin(a))], .010, "metal_dark", 5) for a in (R(90), R(210), R(330))]+[la([(0, .36), (.030, .37), (.055, .42), (.055, .50), (.030, .52), (0, .52)], (0, 0, .50), 'y', "metal_worn", 12)]
    RAD = RING+V((0, -.92, Z+.084)); node(A, "radar", RAD, turret)

    # ---------------- markers and collision
    mark("seat_driver", (-.64, 1.95, .52), root); mark("seat_commander", (-.74, -.18, -.52), turret, rel=turret); mark("seat_gunner", (.74, -.18, -.52), turret, rel=turret)
    mark("exit_l", (-2.2, .6, 0), root, LEFT); mark("exit_r", (2.2, .6, 0), root, RIGHT); mark("exit_back", (0, -4.3, 0), root, BACK)
    mark("exhaust_1", (side(1.26)+.09, -2.52, 1.26), root, RIGHT); mark("exhaust_2", (-side(1.26)-.09, -2.52, 1.26), root, LEFT); mark("engine", (0, -2.45, .95), root); mark("fuel", (.75, 1.55, .85), root); mark("ammo", (0, .35, .40), turret, rel=turret); mark("optic_driver", (-.64, 2.52, 1.60), root); mark("optic_commander", (-.74, .30, Z+.26), turret, rel=turret)
    for s, e in ((-1, 'l'), (1, 'r')): mark(f"light_head_{e}", gl(s*1.20, 2.76)+V((0, 0, .12)), root); mark(f"light_tail_{e}", (s*1.30, rear(1.18)-.08, 1.21), root, BACK)
    cols(root, [(s*x, y, z) for s in (-1, 1) for x, y, z in ((1.10, 3.22, .98), (1.54, 2.80, 1.07), (1.51, 2.66, .42), (1.51, -2.95, .42), (1.54, -3.24, 1.07), (1.48, -3.08, D), (1.48, 2.36, D))], [(s*x, -.10+y, D+z) for s in (-1, 1) for x, y, z in ((1.02, 1.50, .07), (1.38, 1.06, .07), (1.38, -1.12, .07), (.96, -1.62, .07), (.92, 1.33, .83), (1.24, .96, .83), (1.24, -1.06, .83), (.86, -1.50, .83))], cbox(-.46, .46, -1.26, -.74, D+.86, D+1.84))
    finish("spaag", ["radar", "exhaust_2", "muzzle_1", "muzzle_2", "muzzle_3", "muzzle_4"], ["radar", "hatch_driver", "hatch_gunner", "hatch_commander"], ["seat_driver", "seat_commander", "seat_gunner"], coax=False)

MODELS = {"tank_east": tank_east, "tank_west": tank_west, "ifv_east": ifv_east, "ifv_west": ifv_west, "spg": spg, "spaag": spaag}

def main():
    for n in ([a for a in sys.argv[1:] if not a.startswith("-")] or list(MODELS)): MODELS[n]()

if __name__ == "__main__":
    main()
