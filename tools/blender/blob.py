"""The blob soldier's body shape + helpers for wrapping gear around it.
Origin: ground between the feet. Faces +Y. Crown at z = 1.80 m."""
import math
import kit as k
from mathutils import Vector as V

BASE, TOP = 0.36, 1.80
# (height, radius) of the bean; depth (Y) is DEPTH * width
PROFILE = [(0.36, 0.0), (0.365, 0.0825), (0.385, 0.1595), (0.43, 0.2332), (0.5, 0.2805), (0.6, 0.3069), (0.72, 0.3168), (0.85, 0.3146), (1.0, 0.3047), (1.15, 0.2948), (1.3, 0.2904), (1.42, 0.286), (1.52, 0.275), (1.6, 0.2552), (1.67, 0.2233), (1.725, 0.1815), (1.765, 0.1287), (1.79, 0.0682), (1.8, 0.0)]
DEPTH = 0.92
EYE = V((0.114, 0.222, 1.495)); EYE_R = 0.114     # eyeball centres are (+-x, y, z)
MOUTH_Z = 1.290
COLLAR_Z = 1.165                                    # uniform below, skin above
SHOULDER = V((0.285, 0.0, 1.050))                   # arm hose start (+-x)
HIP = V((0.140, 0.0, 0.440))                        # leg hose start (+-x)
ARM_R, LEG_R = 0.060, 0.086

def radius(z):
    p = PROFILE
    if z <= p[0][0] or z >= p[-1][0]: return 0.0
    for (z0, r0), (z1, r1) in zip(p, p[1:]):
        if z0 <= z <= z1:
            t = (z-z0)/(z1-z0); return r0 + (r1-r0)*t
    return 0.0

def point(ang, z, off=0.0):
    """Point on the body. ang in degrees: 0 = front (+Y), 90 = the blob's right side (+X), 180 = back, 270 = left (-X)."""
    a = math.radians(ang); r = radius(z)
    d = V((math.sin(a), math.cos(a), 0)); n = V((math.sin(a), math.cos(a)/DEPTH, 0)).normalized()
    return V((d.x*r, d.y*r*DEPTH, z)) + n*off

def normal(ang, z):
    a = math.radians(ang); e = 0.01; slope = (radius(z+e)-radius(z-e))/(2*e)
    return V((math.sin(a), math.cos(a)/DEPTH, -slope)).normalized()

def shell(name, a0, a1, z0, z1, off, thick, material="gear", na=None, nz=6, bevel=0.008, parent=None, zfn=None):
    """Curved panel hugging the body between angles a0..a1 (deg) and heights z0..z1, `off` above the skin, `thick` thick.
    zfn(angle_fraction 0..1, height_fraction 0..1) -> z offset lets you shape the edges."""
    na = na or max(3, int(abs(a1-a0)/9)); full = abs(abs(a1-a0)-360) < 0.01; vs = []; fs = []
    for layer in (off, off+thick):
        for i in range(na+1):
            for j in range(nz+1):
                z = z0+(z1-z0)*j/nz
                if zfn: z += zfn(i/na, j/nz)
                vs.append(point(a0+(a1-a0)*i/na, z, layer))
    n = (na+1)*(nz+1); idx = lambda l, i, j: l*n + i*(nz+1)+j
    for i in range(na):
        for j in range(nz):
            fs.append((idx(1,i,j), idx(1,i,j+1), idx(1,i+1,j+1), idx(1,i+1,j))); fs.append((idx(0,i,j), idx(0,i+1,j), idx(0,i+1,j+1), idx(0,i,j+1)))
        fs.append((idx(0,i,0), idx(1,i,0), idx(1,i+1,0), idx(0,i+1,0))); fs.append((idx(0,i,nz), idx(0,i+1,nz), idx(1,i+1,nz), idx(1,i,nz)))
    if not full:
        for j in range(nz):
            fs.append((idx(0,0,j), idx(0,0,j+1), idx(1,0,j+1), idx(1,0,j))); fs.append((idx(0,na,j), idx(1,na,j), idx(1,na,j+1), idx(0,na,j+1)))
    import bmesh
    from mathutils.geometry import normal as _n
    bm = bmesh.new(); bv = [bm.verts.new(v) for v in vs]
    for f in fs: bm.faces.new([bv[i] for i in f])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    if bevel: k._bevel(bm, bevel, 2, 50)
    return k.from_bm(bm, name, material, parent=parent)

def pouch(ang, z, size, off=0.03, material="gear", bevel=0.012, flap=True, tilt=0.0, parent=None):
    """Box pouch sitting on the body. size = (width, depth, height)."""
    p = point(ang, z, off + size[1]/2); rot = (0, 0, -ang)
    b = k.box("pouch", size, (0,0,0), material, bevel, 2); parts = [b]
    if flap: parts.append(k.box("flap", (size[0]*1.04, size[1]*1.08, size[2]*0.30), (0, 0.003, size[2]*0.36), material, bevel*0.8, 2))
    o = k.join(parts, "pouch", (0,0,0)); o.rotation_euler = k.Euler([k.R(tilt), 0, k.R(rot[2])]); o.location = p
    if parent: k.attach(o, parent)
    return o

def reference():
    """The body as a preview dummy (not for export): call before modelling gear, then delete with drop_reference()."""
    import bpy
    o = k.lathe("REF_body", [(r, z) for z, r in PROFILE], (0,0,0), 'z', "skin", 40, close=False); o.scale.y = DEPTH
    es = [k.ellipsoid("REF_eye", (EYE_R,)*3, (s*EYE.x, EYE.y, EYE.z), "eye_white") for s in (-1, 1)]
    return [o]+es
def drop_reference():
    import bpy
    for o in list(bpy.data.objects):
        if o.name.startswith("REF_"): bpy.data.objects.remove(o, do_unlink=True)
