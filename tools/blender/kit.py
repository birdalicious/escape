"""Armoured Assault modelling kit (Blender bpy).

Conventions (Blender space): +Y = forward, +X = right, +Z = up, metres.
The glTF exporter turns that into Godot's -Z forward / +Y up.
Every public builder returns a bpy object whose origin sits at `loc`.
"""
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, Euler, Quaternion
from mathutils.bvhtree import BVHTree

V = Vector
R = math.radians

# name: (rgb, metallic, roughness, emission)
MATERIALS = {
    # painted / faction coloured (the game swaps these for camo shaders)
    "paint":          ((0.33, 0.36, 0.24), 0.0, 0.62, None),
    "paint_dark":     ((0.17, 0.19, 0.14), 0.0, 0.65, None),
    "paint_light":    ((0.62, 0.60, 0.48), 0.0, 0.60, None),
    "uniform":        ((0.38, 0.40, 0.28), 0.0, 0.92, None),
    "gear":           ((0.30, 0.31, 0.22), 0.0, 0.88, None),
    "gear_dark":      ((0.13, 0.13, 0.11), 0.0, 0.88, None),
    # fixed materials
    "metal":          ((0.46, 0.47, 0.48), 0.85, 0.38, None),
    "metal_dark":     ((0.075, 0.078, 0.085), 0.65, 0.42, None),
    "metal_worn":     ((0.27, 0.27, 0.27), 0.8, 0.45, None),
    "chrome":         ((0.85, 0.85, 0.86), 1.0, 0.12, None),
    "brass":          ((0.78, 0.55, 0.20), 0.9, 0.32, None),
    "copper":         ((0.70, 0.36, 0.20), 0.9, 0.35, None),
    "polymer_black":  ((0.055, 0.057, 0.06), 0.0, 0.58, None),
    "polymer_tan":    ((0.52, 0.42, 0.28), 0.0, 0.60, None),
    "polymer_green":  ((0.20, 0.24, 0.15), 0.0, 0.60, None),
    "rubber":         ((0.045, 0.045, 0.047), 0.0, 0.90, None),
    "wood":           ((0.42, 0.23, 0.11), 0.0, 0.55, None),
    "wood_light":     ((0.66, 0.48, 0.29), 0.0, 0.75, None),
    "wood_dark":      ((0.22, 0.13, 0.07), 0.0, 0.70, None),
    "glass":          ((0.10, 0.16, 0.19), 0.1, 0.06, None),
    "lens":           ((0.12, 0.30, 0.42), 0.4, 0.05, None),
    "leather":        ((0.24, 0.13, 0.07), 0.0, 0.65, None),
    "canvas":         ((0.42, 0.40, 0.29), 0.0, 0.95, None),
    "sandbag":        ((0.56, 0.48, 0.33), 0.0, 0.97, None),
    "white":          ((0.88, 0.88, 0.86), 0.0, 0.55, None),
    "black":          ((0.02, 0.02, 0.02), 0.0, 0.60, None),
    "red":            ((0.70, 0.07, 0.05), 0.0, 0.50, None),
    "orange":         ((0.92, 0.36, 0.05), 0.0, 0.55, None),
    "yellow":         ((0.93, 0.70, 0.08), 0.0, 0.50, None),
    "blue":           ((0.08, 0.20, 0.55), 0.0, 0.50, None),
    "green":          ((0.12, 0.45, 0.14), 0.0, 0.55, None),
    "light_white":    ((1.0, 0.96, 0.85), 0.0, 0.3, (1.0, 0.95, 0.8)),
    "light_red":      ((0.9, 0.08, 0.05), 0.0, 0.3, (1.0, 0.08, 0.05)),
    "light_amber":    ((1.0, 0.55, 0.08), 0.0, 0.3, (1.0, 0.5, 0.05)),
    "track":          ((0.16, 0.15, 0.14), 0.7, 0.55, None),
    # characters
    "skin":           ((0.85, 0.16, 0.12), 0.0, 0.45, None),
    "eye_white":      ((0.96, 0.96, 0.95), 0.0, 0.18, None),
    "eye_black":      ((0.01, 0.01, 0.01), 0.0, 0.12, None),
    "mouth":          ((0.10, 0.02, 0.03), 0.0, 0.5, None),
    # buildings / nature
    "plaster":        ((0.80, 0.76, 0.66), 0.0, 0.92, None),
    "plaster_b":      ((0.72, 0.60, 0.44), 0.0, 0.92, None),
    "plaster_c":      ((0.58, 0.66, 0.66), 0.0, 0.92, None),
    "brick":          ((0.50, 0.22, 0.15), 0.0, 0.90, None),
    "concrete":       ((0.55, 0.54, 0.51), 0.0, 0.93, None),
    "concrete_dark":  ((0.36, 0.36, 0.35), 0.0, 0.93, None),
    "stone":          ((0.47, 0.45, 0.42), 0.0, 0.95, None),
    "roof_tile":      ((0.55, 0.20, 0.12), 0.0, 0.82, None),
    "roof_slate":     ((0.24, 0.26, 0.29), 0.0, 0.80, None),
    "roof_metal":     ((0.42, 0.46, 0.47), 0.5, 0.55, None),
    "rust":           ((0.38, 0.19, 0.10), 0.3, 0.85, None),
    "bark":           ((0.24, 0.17, 0.11), 0.0, 0.95, None),
    "bark_birch":     ((0.80, 0.78, 0.72), 0.0, 0.85, None),
    "leaf":           ((0.20, 0.36, 0.10), 0.0, 0.85, None),
    "leaf_dark":      ((0.10, 0.22, 0.09), 0.0, 0.85, None),
    "leaf_yellow":    ((0.42, 0.44, 0.12), 0.0, 0.85, None),
    "rock":           ((0.40, 0.39, 0.37), 0.0, 0.95, None),
    "dirt":           ((0.33, 0.25, 0.17), 0.0, 1.0, None),
    "hay":            ((0.76, 0.62, 0.28), 0.0, 1.0, None),
}

# ------------------------------------------------------------------ scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(7)

def mat(name):
    m = bpy.data.materials.get(name)
    if m: return m
    if name not in MATERIALS:
        raise KeyError(f"unknown material '{name}' - use one of kit.MATERIALS")
    rgb, metal, rough, emit = MATERIALS[name]
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    if name == "glass":
        b.inputs["Alpha"].default_value = 0.55
    return m

def _link(ob, parent=None):
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None: attach(ob, parent)
    return ob

def attach(child, parent):
    """Parent `child` to `parent`, keeping child's world position."""
    bpy.context.view_layer.update()
    w = child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = Matrix.Identity(4)
    child.matrix_local = parent.matrix_world.inverted() @ w
    bpy.context.view_layer.update()
    return child

def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    """Marker / pivot node. rot in degrees XYZ. World-space loc."""
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_size = 0.1
    ob.location = V(loc)
    ob.rotation_euler = Euler([R(a) for a in rot])
    return _link(ob, parent)

def from_bm(bm, name, material, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    if material: me.materials.append(mat(material))
    for p in me.polygons: p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    ob.location = V(loc); ob.rotation_euler = Euler([R(a) for a in rot])
    return _link(ob, parent)

def from_data(name, verts, faces, material, loc=(0,0,0), rot=(0,0,0), parent=None, smooth=True, recalc=True):
    bm = bmesh.new()
    vs = [bm.verts.new(V(v)) for v in verts]
    for f in faces:
        try: bm.faces.new([vs[i] for i in f])
        except ValueError: pass
    if recalc: bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return from_bm(bm, name, material, loc, rot, parent, smooth)

def _bevel(bm, w, seg=2, angle=30):
    if w <= 0: return
    es = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > R(angle)]
    if es: bmesh.ops.bevel(bm, geom=es, offset=w, segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)

# ------------------------------------------------------------------ primitives
def box(name, size, loc=(0,0,0), material="paint", bevel=0.01, seg=2, rot=(0,0,0), parent=None, taper=None):
    """size = (x, y, z). taper=(sx, sy) scales the top face."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = V((v.co.x*size[0], v.co.y*size[1], v.co.z*size[2]))
        if taper and v.co.z > 0: v.co.x *= taper[0]; v.co.y *= taper[1]
    _bevel(bm, min(bevel, min(size)*0.45), seg)
    return from_bm(bm, name, material, loc, rot, parent)

_AX = {'x': (0, 90, 0), 'y': (-90, 0, 0), 'z': (0, 0, 0)}

def lathe(name, profile, loc=(0,0,0), axis='y', material="metal_dark", seg=24, rot=(0,0,0), parent=None, close=True, bevel=0.0):
    """Revolve [(radius, position_along_axis), ...] around `axis`. Ends closed when radius>0."""
    bm = bmesh.new(); rings = []
    for r, h in profile:
        if r <= 1e-6: rings.append([bm.verts.new((0, 0, h))])
        else: rings.append([bm.verts.new((r*math.cos(2*math.pi*i/seg), r*math.sin(2*math.pi*i/seg), h)) for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        n = seg
        for i in range(n):
            j = (i+1) % n
            if len(a) == 1 and len(b) == 1: continue
            if len(a) == 1: bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1: bm.faces.new((a[i], a[j], b[0]))
            else: bm.faces.new((a[i], a[j], b[j], b[i]))
    if close:
        for ring in (rings[0], rings[-1]):
            if len(ring) > 1: bm.faces.new(ring)
    if bevel: _bevel(bm, bevel, 2, 35)
    M = Euler([R(a) for a in _AX[axis]]).to_matrix().to_4x4()
    bm.transform(M)
    return from_bm(bm, name, material, loc, rot, parent)

def cyl(name, r, length, loc=(0,0,0), axis='y', material="metal_dark", r2=None, seg=20, bevel=0.0, rot=(0,0,0), parent=None):
    """Cylinder centred on loc. r2 = radius at the + end."""
    r2 = r if r2 is None else r2
    return lathe(name, [(r, -length/2), (r2, length/2)], loc, axis, material, seg, rot, parent, True, bevel)

def tube(name, r_out, r_in, length, loc=(0,0,0), axis='y', material="metal_dark", seg=20, rot=(0,0,0), parent=None, bevel=0.0):
    """Hollow pipe centred on loc."""
    h = length/2
    return lathe(name, [(r_in, -h), (r_out, -h), (r_out, h), (r_in, h), (r_in, -h)], loc, axis, material, seg, rot, parent, False, bevel)

def ellipsoid(name, radii, loc=(0,0,0), material="paint", seg=24, rings=14, rot=(0,0,0), parent=None):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    for v in bm.verts: v.co = V((v.co.x*radii[0], v.co.y*radii[1], v.co.z*radii[2]))
    return from_bm(bm, name, material, loc, rot, parent)

def capsule(name, r, length, loc=(0,0,0), axis='z', material="paint", seg=20, rings=6, rot=(0,0,0), parent=None):
    """length = overall length including caps."""
    h = max(length/2 - r, 0); p = []
    for i in range(rings+1): a = -math.pi/2 + (math.pi/2)*i/rings; p.append((r*math.cos(a), -h + r*math.sin(a)))
    for i in range(rings+1): a = (math.pi/2)*i/rings; p.append((r*math.cos(a), h + r*math.sin(a)))
    p[0] = (0, p[0][1]); p[-1] = (0, p[-1][1])
    return lathe(name, p, loc, axis, material, seg, rot, parent, False)

def prism(name, pts, width, loc=(0,0,0), plane='yz', material="paint", bevel=0.01, seg=2, rot=(0,0,0), parent=None, holes=None):
    """Extrude a 2D polygon (list of (a, b)) symmetrically by `width` along the plane normal.
    plane 'yz' = side profile (points are (y, z), extruded in x); 'xz' = front profile; 'xy' = top profile."""
    def to3(a, b, s):
        return {'yz': (s, a, b), 'xz': (a, s, b), 'xy': (a, b, s)}[plane]
    bm = bmesh.new()
    lo = [bm.verts.new(to3(a, b, -width/2)) for a, b in pts]
    hi = [bm.verts.new(to3(a, b, width/2)) for a, b in pts]
    n = len(pts)
    f1 = bm.faces.new(lo); f2 = bm.faces.new(list(reversed(hi)))
    for i in range(n): bm.faces.new((lo[i], hi[i], hi[(i+1) % n], lo[(i+1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _bevel(bm, bevel, seg, 20)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng, ngon_method='EAR_CLIP')
    return from_bm(bm, name, material, loc, rot, parent)

def section(y, w, h, z=0.0, x=0.0, n=2.0, seg=24, top=None, bottom=None):
    """Superellipse cross-section at station y (for loft). n=2 ellipse, n=4 boxy-round, n=8 near box.
    top/bottom override half-heights above/below z."""
    pts = []
    for i in range(seg):
        a = 2*math.pi*i/seg; c, s = math.cos(a), math.sin(a)
        px = math.copysign(abs(c)**(2/n), c)*w/2
        hh = (top if top is not None else h/2) if s >= 0 else (bottom if bottom is not None else h/2)
        pz = math.copysign(abs(s)**(2/n), s)*hh
        pts.append((x+px, y, z+pz))
    return pts

def loft(name, sections, material="paint", loc=(0,0,0), rot=(0,0,0), parent=None, cap=True, closed=True):
    """Skin a list of equal-length point rings. A ring may be a single point (nose tip)."""
    bm = bmesh.new(); rings = [[bm.verts.new(V(p)) for p in s] for s in sections]
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 or len(b) == 1:
            tip, ring = (a[0], b) if len(a) == 1 else (b[0], a)
            for i in range(len(ring)): bm.faces.new((tip, ring[i], ring[(i+1) % len(ring)]))
            continue
        n = len(a); last = n if closed else n-1
        for i in range(last): bm.faces.new((a[i], a[(i+1) % n], b[(i+1) % n], b[i]))
    if cap:
        for r in (rings[0], rings[-1]):
            if len(r) > 2: bm.faces.new(r)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng)
    return from_bm(bm, name, material, loc, rot, parent)

def _frames(pts):
    out = []; up = V((0, 0, 1))
    for i, p in enumerate(pts):
        t = (pts[min(i+1, len(pts)-1)] - pts[max(i-1, 0)]).normalized()
        if abs(t.dot(up)) > 0.95: up = V((1, 0, 0)) if abs(t.x) < 0.9 else V((0, 1, 0))
        s = t.cross(up).normalized(); u = s.cross(t).normalized(); up = u
        out.append((p, s, u))
    return out

def bez(p0, p1, p2, p3, n=10):
    p0, p1, p2, p3 = map(V, (p0, p1, p2, p3))
    return [((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*t*t*p2 + (t**3)*p3 for t in (i/n for i in range(n+1))]

def pipe(name, pts, r, material="metal_dark", seg=10, parent=None, cap=True, closed=False):
    """Round pipe through points. r may be a list (one radius per point)."""
    pts = [V(p) for p in pts]
    if closed: pts = pts + [pts[0]]
    rs = r if isinstance(r, (list, tuple)) else [r]*len(pts)
    if closed and len(rs) < len(pts): rs = list(rs) + [rs[0]]
    rings = [[p + (s*math.cos(2*math.pi*k/seg) + u*math.sin(2*math.pi*k/seg))*rr for k in range(seg)] for (p, s, u), rr in zip(_frames(pts), rs)]
    return loft(name, rings, material, parent=parent, cap=cap and not closed)

def ribbon(name, pts, width, thick, material="gear", parent=None, normal=(0,0,1)):
    """Flat strap following points; `normal` = strap face direction hint (or list per point)."""
    pts = [V(p) for p in pts]; rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i+1, len(pts)-1)] - pts[max(i-1, 0)]).normalized()
        nn = V(normal[i] if isinstance(normal, list) else normal)
        s = t.cross(nn).normalized(); u = s.cross(t).normalized()
        rings.append([p + s*width/2 + u*thick/2, p - s*width/2 + u*thick/2, p - s*width/2 - u*thick/2, p + s*width/2 - u*thick/2])
    return loft(name, rings, material, parent=parent)

def plate(name, pts, thick, material="paint", bevel=0.0, parent=None, both=True):
    """Solid plate from an ordered planar-ish 3D polygon."""
    pts = [V(p) for p in pts]; n = V((0, 0, 0))
    for i in range(len(pts)): n += (pts[i]-pts[0]).cross(pts[(i+1) % len(pts)]-pts[0])
    n.normalize(); a = -thick/2 if both else 0; bm = bmesh.new()
    lo = [bm.verts.new(p + n*a) for p in pts]; hi = [bm.verts.new(p + n*(a+thick)) for p in pts]; k = len(pts)
    bm.faces.new(lo); bm.faces.new(list(reversed(hi)))
    for i in range(k): bm.faces.new((lo[i], hi[i], hi[(i+1) % k], lo[(i+1) % k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel: _bevel(bm, bevel, 2, 25)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng, ngon_method='EAR_CLIP')
    return from_bm(bm, name, material, parent=parent)

def hexa(name, corners, material="paint", bevel=0.01, seg=2, parent=None):
    """Box from 8 explicit corners: bottom 4 (ccw from above) then top 4 (same order). Great for armour hulls."""
    f = [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
    bm = bmesh.new(); vs = [bm.verts.new(V(c)) for c in corners]
    for q in f: bm.faces.new([vs[i] for i in q])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); _bevel(bm, bevel, seg, 12)
    return from_bm(bm, name, material, parent=parent)

# ------------------------------------------------------------------ edits
def apply_mods(ob):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg)); ob.modifiers.clear(); ob.data = me
    return ob

def cut(ob, *cutters, op='DIFFERENCE', keep=False):
    """Boolean `cutters` out of `ob` (applied)."""
    for c in cutters:
        m = ob.modifiers.new("b", 'BOOLEAN'); m.operation = op; m.object = c; m.solver = 'EXACT'
        apply_mods(ob)
        if not keep: bpy.data.objects.remove(c, do_unlink=True)
    return ob

def mirror(ob, axis='x', about=0.0, name=None):
    """New mirrored copy across the plane axis=about (world)."""
    bpy.context.view_layer.update()
    i = 'xyz'.index(axis); me = ob.data.copy(); W = ob.matrix_world
    c = bpy.data.objects.new(name or ob.name + "_m", me)
    bm = bmesh.new(); bm.from_mesh(me)
    loc = W.translation.copy(); loc[i] = 2*about - loc[i]
    for v in bm.verts:
        p = W @ v.co; p[i] = 2*about - p[i]; v.co = p - loc
    bmesh.ops.reverse_faces(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    c.location = loc
    _link(c)
    if ob.parent: attach(c, ob.parent)
    return c

def copy(ob, loc=None, name=None, rot=None):
    c = ob.copy(); c.data = ob.data.copy(); c.name = name or ob.name
    bpy.context.scene.collection.objects.link(c)
    if loc is not None: c.location = V(loc)
    if rot is not None: c.rotation_euler = Euler([R(a) for a in rot])
    return c

def join(obs, name, origin=None, parent=None):
    """Merge meshes into one object called `name`; origin in world space (default: first object's)."""
    obs = [o for o in obs if o is not None]; bpy.context.view_layer.update()
    o0 = V(origin) if origin is not None else obs[0].matrix_world.translation.copy()
    me = bpy.data.meshes.new(name); bm = bmesh.new(); slots = []
    for o in obs:
        tmp = o.data.copy(); tmp.transform(Matrix.Translation(-o0) @ o.matrix_world)
        if o.matrix_world.determinant() < 0: tmp.flip_normals()
        remap = []
        for m in (tmp.materials or [None]):
            if m not in slots: slots.append(m)
            remap.append(slots.index(m))
        for p in tmp.polygons: p.material_index = remap[p.material_index] if p.material_index < len(remap) else 0
        bm.from_mesh(tmp); bpy.data.meshes.remove(tmp)
    bm.to_mesh(me); bm.free()
    for m in slots: me.materials.append(m)
    par = obs[0].parent if parent is None else parent
    for o in obs: bpy.data.objects.remove(o, do_unlink=True)
    ob = bpy.data.objects.new(name, me); ob.location = o0; _link(ob)
    if par: attach(ob, par)
    return ob

def set_origin(ob, loc):
    """Move the pivot (world space) without moving geometry."""
    bpy.context.view_layer.update(); W = ob.matrix_world.copy(); d = W.inverted() @ V(loc)
    ob.data.transform(Matrix.Translation(-d)); ob.matrix_world = W @ Matrix.Translation(d); return ob

def deform(ob, fn):
    """fn(Vector world) -> Vector world, applied to every vertex."""
    bpy.context.view_layer.update(); W = ob.matrix_world; I = W.inverted()
    for v in ob.data.vertices: v.co = I @ V(fn(W @ v.co))
    return ob

def subdivide(ob, cuts=1, smooth=0.0):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=cuts, smooth=smooth, use_grid_fill=True); bm.to_mesh(ob.data); bm.free(); return ob

def subsurf(ob, levels=1):
    m = ob.modifiers.new("s", 'SUBSURF'); m.levels = levels; m.render_levels = levels; return apply_mods(ob)

# ------------------------------------------------------------------ compound helpers
def bolts(n, r, ring_r, loc, axis='x', material="metal_worn", h=None, parent=None, phase=0.0):
    out = []; h = h or r
    for i in range(n):
        a = phase + 2*math.pi*i/n; c, s = math.cos(a)*ring_r, math.sin(a)*ring_r
        off = {'x': (0, c, s), 'y': (c, 0, s), 'z': (c, s, 0)}[axis]
        out.append(cyl("bolt", r, h, V(loc)+V(off), axis, material, seg=6))
    return join(out, "bolts", parent=parent)

def wheel(name, r, w, loc=(0,0,0), rim=0.6, material_rim="paint", lugs=18, tread=0.02, side=1, hub_bolts=6, parent=None, seg=32):
    """Road wheel with tyre. Pivot at the hub, axle along X. side=+1 outer face towards +X, -1 towards -X."""
    h = w/2; rr = r*rim
    tyre = lathe(name, [(rr, -h*0.86), (r*0.88, -h), (r*0.97, -h*0.8), (r, -h*0.5), (r, h*0.5), (r*0.97, h*0.8), (r*0.88, h), (rr, h*0.86), (rr, -h*0.86)], (0,0,0), 'x', "rubber", seg, close=False)
    parts = [tyre]
    if lugs:
        for i in range(lugs):
            a = 2*math.pi*i/lugs
            for sgn in (-1, 1):
                aa = a + (math.pi/lugs if sgn > 0 else 0)
                b = box("lug", (h*0.82, r*2*math.pi/lugs*0.42, tread*2), (0,0,0), "rubber", tread*0.4, 1)
                b.matrix_world = Matrix.Rotation(aa, 4, 'X') @ Matrix.Translation((sgn*h*0.46, 0, r)) @ Matrix.Rotation(sgn*0.35, 4, 'Z')
                parts.append(b)
    s = side
    disc = lathe("rim", [(0, s*h*0.52), (rr*0.30, s*h*0.52), (rr*0.36, s*h*0.38), (rr*0.62, s*h*0.18), (rr*0.86, s*h*0.45), (rr*1.02, s*h*0.86), (rr*1.02, -s*h*0.86), (rr*0.8, -s*h*0.6), (0, -s*h*0.4)], (0,0,0), 'x', material_rim, seg, close=False)
    hub = cyl("hub", rr*0.2, h*0.25, (s*h*0.6, 0, 0), 'x', "metal_dark", seg=14, bevel=0.006)
    parts += [disc, hub]
    if hub_bolts: parts.append(bolts(hub_bolts, rr*0.055, rr*0.46, (s*h*0.34, 0, 0), 'x', "metal_worn", h*0.12))
    ob = join(parts, name, (0,0,0)); ob.location = V(loc)
    if parent: attach(ob, parent)
    return ob

def road_wheel(name, r, w, loc=(0,0,0), side=1, material="paint", parent=None, double=True):
    """Tank road wheel. Pivot at hub, axle along X."""
    parts = []; ws = w*0.4 if double else w
    for off in ((-w*0.3, w*0.3) if double else (0,)):
        parts.append(tube("tyre", r, r*0.84, ws, (off,0,0), 'x', "rubber", 28))
        parts.append(lathe("disc", [(0, ws*0.10*side), (r*0.3, ws*0.10*side), (r*0.45, -ws*0.05*side), (r*0.78, ws*0.02*side), (r*0.84, ws*0.42*side), (r*0.84, -ws*0.42*side), (0, -ws*0.42*side)], (off,0,0), 'x', material, 28, close=False))
    parts.append(cyl("cap", r*0.24, w*0.5, (side*w*0.36,0,0), 'x', material, seg=16, bevel=0.012))
    parts.append(bolts(8, r*0.035, r*0.34, (side*w*0.42,0,0), 'x', "metal_worn", 0.02))
    ob = join(parts, name, (0,0,0)); ob.location = V(loc)
    if parent: attach(ob, parent)
    return ob

def sprocket(name, r, w, loc=(0,0,0), teeth=12, material="paint_dark", parent=None):
    parts = [cyl("drum", r*0.72, w*0.9, (0,0,0), 'x', material, seg=24, bevel=0.01), cyl("hub", r*0.35, w*1.1, (0,0,0), 'x', material, seg=16, bevel=0.01)]
    for x in (-w*0.38, w*0.38):
        parts.append(cyl("ring", r*0.88, w*0.1, (x,0,0), 'x', "metal_worn", seg=teeth*2))
        for i in range(teeth):
            t = box("t", (w*0.1, r*0.16, r*0.3), (0,0,0), "metal_worn", 0.008, 1, taper=(1, 0.5)); t.matrix_world = Matrix.Rotation(2*math.pi*i/teeth, 4, 'X') @ Matrix.Translation((x, 0, r*0.9)); parts.append(t)
    ob = join(parts, name, (0,0,0)); ob.location = V(loc)
    if parent: attach(ob, parent)
    return ob

def belt_path(circles, n_arc=10):
    """Outer hull path (list of (y,z)) around circles [(y, z, r), ...] given in order, clockwise seen from +X
    (start at rear-top going forward). Straight tangents between, arcs around each."""
    pts = []; k = len(circles)
    def tangent(a, b):
        (y1, z1, r1), (y2, z2, r2) = a, b
        d = math.hypot(y2-y1, z2-z1); ang = math.atan2(z2-z1, y2-y1); off = math.acos(max(-1, min(1, (r1-r2)/d)))
        t = ang + off
        return (y1+r1*math.cos(t), z1+r1*math.sin(t), t), (y2+r2*math.cos(t), z2+r2*math.sin(t), t)
    T = [tangent(circles[i], circles[(i+1) % k]) for i in range(k)]
    for i in range(k):
        y, z, r = circles[i]; a0 = T[i-1][1][2]; a1 = T[i][0][2]
        while a1 > a0: a1 -= 2*math.pi
        while a1 < a0 - 2*math.pi: a1 += 2*math.pi
        m = max(1, int(n_arc*abs(a1-a0)/math.pi))
        for j in range(m+1): a = a0+(a1-a0)*j/m; pts.append((y+r*math.cos(a), z+r*math.sin(a)))
    return pts

def track(name, circles, width, x, thick=0.05, link=0.16, parent=None, material="track", guide=True):
    """Tank track around [(y, z, r)...] circles, centred at x. UV.v runs along the track (1 unit = 1 link)
    so the game scrolls it. Path order: see belt_path."""
    path = belt_path([(y, z, r+thick*0.5) for y, z, r in circles])
    P = [V((0, a, b)) for a, b in path]; P2 = []
    for i in range(len(P)):
        a, b = P[i], P[(i+1) % len(P)]; d = (b-a).length
        if d < 1e-4: continue
        for j in range(max(1, int(d/link))): P2.append(a.lerp(b, j/max(1, int(d/link))))
    n = len(P2); bm = bmesh.new(); uv = bm.loops.layers.uv.new("UVMap"); rows = []; L = [0.0]
    for i in range(n): L.append(L[-1] + (P2[(i+1) % n]-P2[i]).length)
    total = round(L[-1]/link); k = total/L[-1]
    for i in range(n+1):
        p = P2[i % n]; t = (P2[(i+1) % n] - P2[(i-1) % n]).normalized(); nn = V((0, -t.z, t.y))
        rows.append([bm.verts.new(p + nn*o + V((x+xx*width/2, 0, 0))) for xx, o in ((-1, -thick/2), (-1, thick/2), (1, thick/2), (1, -thick/2))])
    for i in range(n):
        for j in range(4):
            q = (rows[i][j], rows[i][(j+1) % 4], rows[i+1][(j+1) % 4], rows[i+1][j]); f = bm.faces.new(q)
            for lp, (u, v) in zip(f.loops, ((j/4, L[i]*k), ((j+1)/4, L[i]*k), ((j+1)/4, L[i+1]*k), (j/4, L[i+1]*k))): lp[uv].uv = (u, v)
    return from_bm(bm, name, material, parent=parent, smooth=False)

def jerrycan(loc, rot=(0,0,0), material="paint_dark"):
    a = box("can", (0.17, 0.34, 0.44), (0,0,0), material, 0.03, 2); b = box("h", (0.03, 0.24, 0.04), (0,0,0.245), material, 0.01, 1); c = cyl("cap", 0.03, 0.05, (0, 0.11, 0.245), 'z', "metal_dark", seg=12)
    o = join([a, b, c], "jerrycan", (0,0,0)); o.location = V(loc); o.rotation_euler = Euler([R(x) for x in rot]); return o

# ------------------------------------------------------------------ finishing
def smooth_by_angle(ob, deg=38):
    me = ob.data
    if not me.polygons: return
    for p in me.polygons: p.use_smooth = True
    bm = bmesh.new(); bm.from_mesh(me)
    for e in bm.edges: e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > R(deg))
    bm.to_mesh(me); bm.free()

def bake_ao(obs, rays=24, dist=0.8, strength=0.75, ground=None):
    """Vertex-colour ambient occlusion. COLOR.r = AO (1 = open), .g = curvature/edge wear, .b = height 0..1 in model."""
    bpy.context.view_layer.update(); vs = []; fs = []
    for o in obs:
        base = len(vs); W = o.matrix_world; vs += [W @ v.co for v in o.data.vertices]
        fs += [[base+i for i in p.vertices] for p in o.data.polygons]
    if not fs: return
    tree = BVHTree.FromPolygons(vs, fs); rnd = random.Random(3); dirs = []
    while len(dirs) < rays:
        d = V((rnd.uniform(-1,1), rnd.uniform(-1,1), rnd.uniform(-1,1)))
        if 0.05 < d.length < 1: dirs.append(d.normalized())
    zs = [v.z for v in vs]; z0, z1 = min(zs), max(zs)
    for o in obs:
        me = o.data; W = o.matrix_world; N = W.to_3x3(); col = me.color_attributes.get("Color") or me.color_attributes.new("Color", 'FLOAT_COLOR', 'POINT')
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); eps = 0.004
        for v in bm.verts:
            n = (N @ v.normal).normalized() if v.normal.length > 0 else V((0,0,1)); p = W @ v.co + n*eps; hit = 0.0; tot = 0.0
            for d in dirs:
                k = d.dot(n)
                if k < 0: d = -d; k = -k
                tot += k; h = tree.ray_cast(p, d, dist)
                if h[0] is not None: hit += k*(1 - h[3]/dist)
                elif ground is not None and d.z < 0 and (ground-p.z)/d.z < dist: hit += k*0.6
            ao = 1 - strength*hit/max(tot, 1e-6)
            curv = 0.0; es = [e for e in v.link_edges if len(e.link_faces) == 2]
            if es: curv = max(0.0, max((e.calc_face_angle_signed(0) for e in es)))
            col.data[v.index].color = (ao, min(1.0, curv/1.2), (p.z-z0)/max(z1-z0, 1e-6), 1.0)
        bm.free()
        try: me.color_attributes.active_color = col; me.color_attributes.render_color_index = me.color_attributes.find("Color")
        except Exception: pass

def tri_count():
    return sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')

def export(path, ao=True, ao_dist=0.8, angle=38, ground=None, rays=24):
    """Smooth, bake AO (skips col_* meshes) and write a GLB."""
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o.modifiers: apply_mods(o)
    ms = [o for o in bpy.data.objects if o.type == 'MESH']; vis = [o for o in ms if not o.name.startswith("col_")]
    for o in ms:
        if o.data.users > 1: o.data = o.data.copy()
        if o not in vis or not o.get("keep_flat"): smooth_by_angle(o, angle)
    if ao: bake_ao(vis, dist=ao_dist, ground=ground, rays=rays)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=False, export_vertex_color='ACTIVE' if ao else 'NONE',
        export_animations=False, export_skins=False, export_morph=False, export_cameras=False, export_lights=False, export_extras=False, export_tangents=False)
    print(f"[kit] {os.path.basename(path)}  tris={tri_count()}  objects={len(bpy.data.objects)}  {os.path.getsize(path)//1024} KB")

# ------------------------------------------------------------------ structures: collision classes
SOLID = ("concrete", "brick", "wood", "metal", "glass", "earth", "stone", "sheet")
def solid(ob, cls):
    """Mark a mesh as collidable; `cls` drives bullet penetration in the game (see SOLID)."""
    assert cls in SOLID, f"collision class must be one of {SOLID}"
    ob["solid"] = cls; return ob

def export_structure(path, merge=True, **kw):
    """For static structures: makes one `col_<class>` mesh per collision class from everything marked with solid(),
    then merges the visible static meshes (children named door_*, glass_*, lod* and anything with ['keep'] stay separate)."""
    bpy.context.view_layer.update(); root = next((o for o in bpy.data.objects if o.parent is None), None)
    ms = [o for o in bpy.data.objects if o.type == 'MESH']; groups = {}
    for o in ms:
        if o.get("solid") and not o.name.startswith(("door_", "glass_")): groups.setdefault(o["solid"], []).append(o)
    for c, obs in groups.items():
        cp = []
        for o in obs:
            q = o.copy(); q.data = o.data.copy(); q.parent = None; bpy.context.scene.collection.objects.link(q); q.matrix_world = o.matrix_world.copy(); cp.append(q)
        j = join(cp, "col_" + c, (0, 0, 0)); j.data.materials.clear()
        for a in list(j.data.color_attributes): j.data.color_attributes.remove(a)
        if root: attach(j, root)
    if merge:
        st = [o for o in ms if not o.name.startswith(("door_", "glass_", "lod", "col_")) and not o.get("keep")]
        if len(st) > 1:
            b = join(st, "body", (0, 0, 0))
            if root: attach(b, root)
    export(path, **kw)

def check(required=(), pivots=(), max_tris=None):
    """Fail loudly when a model breaks the node contract in ASSET_SPEC.md. Call right before export()."""
    bpy.context.view_layer.update(); names = {o.name: o for o in bpy.data.objects}; bad = []
    for r in required:
        if r not in names: bad.append(f"missing node '{r}'")
    for p in pivots:
        o = names.get(p)
        if o is None: bad.append(f"missing pivot '{p}'"); continue
        q = o.matrix_world.to_quaternion()
        if abs(q.w) < 0.9999: bad.append(f"pivot '{p}' must have identity rotation (bake the rotation into the mesh)")
    for n in names:
        if "." in n: bad.append(f"node name '{n}' has a .001 suffix - names must be unique and exact")
    roots = [o.name for o in bpy.data.objects if o.parent is None]
    if len(roots) != 1: bad.append(f"need exactly one root, found {roots[:8]}")
    if max_tris and tri_count() > max_tris: bad.append(f"{tri_count()} tris > budget {max_tris}")
    if bad: raise SystemExit("[kit] MODEL CHECK FAILED:\n  - " + "\n  - ".join(bad))
