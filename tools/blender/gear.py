"""Gear worn by the blob soldiers: headgear, vests, packs and face items (docs/ASSET_SPEC.md section 2).

    bpython tools/blender/gear.py                    # build everything
    bpython tools/blender/gear.py helmet_combat ...  # build some

Everything is modelled in place on the blob body (blob.py). Two ideas do most of the work:
  * the body surface is a function  P(angle, z, offset)  -> point,   F(angle, z, offset) -> placement matrix
    (local x = sideways, y = outwards, z = up), so straps, pads and pouches hug the body by construction;
  * Dome wraps the same surface in a helmet/hat shell with a rim curve and an offset function.
Vests, belts, packs and scarves get bent by the spine shader, so finish(bend=True) adds edge loops to tall faces.
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
import kit as k, blob as b
from mathutils import Vector as V, Matrix, Euler, noise
from scipy.interpolate import PchipInterpolator

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models")
R, sin, cos, pi = math.radians, math.sin, math.cos, math.pi
D = b.DEPTH

# ------------------------------------------------------------------ the body as a smooth surface
_z = [p[0] for p in b.PROFILE]; _r = [p[1] for p in b.PROFILE]
_a = np.concatenate([[0], np.cumsum(np.hypot(np.diff(_z), np.diff(_r)))])
ST = float(_a[-1])                                   # arc length bottom -> crown
_S = np.linspace(0, ST, 3001)
_FZ, _FR = PchipInterpolator(_a, _z), PchipInterpolator(_a, _r)
_TZ, _TR, _DZ, _DR = _FZ(_S), _FR(_S), _FZ.derivative()(_S), _FR.derivative()(_S)
_TZ[-1] = b.TOP

def _at(s):
    f = min(max(s/ST, 0.0), 1.0)*3000; i = min(int(f), 2999); t = f-i
    g = lambda T: float(T[i]+(T[i+1]-T[i])*t)
    return g(_TR), g(_TZ), g(_DR), g(_DZ)

def s_of(z): return float(np.interp(z, _TZ, _S))

def nrm_s(ang, s):
    a = R(ang); r, z, dr, dz = _at(s)
    return V((sin(a)*dz, cos(a)*dz/D, -dr)).normalized()

def PS(ang, s, off=0.0):
    """Body point by angle (deg, 0 front, 90 = blob's right, 180 back) and arc length s."""
    a = R(ang); r, z, dr, dz = _at(s)
    return V((sin(a)*r, cos(a)*r*D, z)) + V((sin(a)*dz, cos(a)*dz/D, -dr)).normalized()*off

def P(ang, z, off=0.0): return PS(ang, s_of(z), off)
def N(ang, z): return nrm_s(ang, s_of(z))

def basis(y, up, o):
    """Matrix with local y = `y`, local z close to `up`, origin o."""
    y = y.normalized(); x = y.cross(up).normalized(); z = x.cross(y).normalized()
    return Matrix(((x.x, y.x, z.x, o.x), (x.y, y.y, z.y, o.y), (x.z, y.z, z.z, o.z), (0, 0, 0, 1)))

def F(ang, z, off=0.0, roll=0.0, level=False):
    """Placement frame on the body: x sideways (towards bigger angles), y outwards, z up. level=True keeps y horizontal."""
    n = N(ang, z)
    if level: n = V((n.x, n.y, 0)).normalized()
    M = basis(n, V((0, 0, 1)), P(ang, z, off))
    return M @ Matrix.Rotation(R(roll), 4, 'Y') if roll else M

def T(x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    """Local offset/rotation (deg) to chain after a frame: F(...) @ T(0, 0.01, 0.02)."""
    return Matrix.Translation((x, y, z)) @ Euler((R(rx), R(ry), R(rz))).to_matrix().to_4x4()

def put(ob, M):
    ob.matrix_basis = M @ ob.matrix_basis; return ob

# ------------------------------------------------------------------ small maths
def ss(a, b_, x):
    t = min(max((x-a)/(b_-a), 0.0), 1.0); return t*t*(3-2*t)
def lerp(a, b_, t): return a+(b_-a)*t
def wrap180(a): return (a+180) % 360 - 180
def curve(pts):
    """Smooth monotone interpolation through [(x, y), ...], clamped at the ends."""
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; f = PchipInterpolator(xs, ys)
    return lambda x: float(f(min(max(x, xs[0]), xs[-1])))
def sym(pts):
    """Curve over |angle| - left/right symmetric rims and offsets."""
    f = curve(pts); return lambda a: f(abs(wrap180(a)))
def bump(a, c, w): d = wrap180(a-c)/w; return math.exp(-d*d)
def fold(p, amp, freq, seed=0.0):
    """Soft cloth unevenness."""
    return amp*noise.noise(V((p[0]*freq+seed, p[1]*freq-seed, p[2]*freq+2*seed)))
def spline(pts, n=5):
    """Catmull-Rom through tuples of any length."""
    Q = [np.array(p, float) for p in pts]; Q = [Q[0]*2-Q[1]]+Q+[Q[-1]*2-Q[-2]]; o = []
    for i in range(1, len(Q)-2):
        a, b_, c, d = Q[i-1:i+3]
        for j in range(n):
            t = j/n; o.append(0.5*((2*b_)+(c-a)*t+(2*a-5*b_+4*c-d)*t*t+(3*b_-a-3*c+d)*t**3))
    o.append(Q[-2]); return [tuple(float(x) for x in q) for q in o]

# ------------------------------------------------------------------ meshes with explicit winding
def raw(name, verts, faces, material, ref=None):
    """Mesh without normal recalculation (kit recalculates, which guesses wrong on open surfaces).
    ref = (face index, direction): flips everything if that face looks the other way."""
    if ref:
        f = faces[ref[0]]; p = [V(verts[i]) for i in f]; n = V((0, 0, 0))
        for i in range(1, len(p)-1): n += (p[i]-p[0]).cross(p[i+1]-p[0])
        if n.dot(ref[1]) < 0: faces = [tuple(reversed(q)) for q in faces]
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.materials.append(k.mat(material)); me.update()
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob

def tubeloop(name, pts, nrm, w, h, material, seg=6, closed=True):
    """Elliptical tube along a loop. nrm = outward direction per point; w = size along it, h = size across."""
    n = len(pts); vs = []; fs = []
    for i, p in enumerate(pts):
        a = pts[(i-1) % n] if closed or i else pts[i]; c = pts[(i+1) % n] if closed or i < n-1 else pts[i]
        t = (c-a).normalized(); u = (nrm[i]-t*nrm[i].dot(t)).normalized(); s = t.cross(u)
        for q in range(seg): g = 2*pi*(q+0.5)/seg; vs.append(p+u*cos(g)*w/2+s*sin(g)*h/2)
    for i in range(n if closed else n-1):
        j = (i+1) % n
        for q in range(seg): r = (q+1) % seg; fs.append((i*seg+q, i*seg+r, j*seg+r, j*seg+q))
    if not closed: fs += [tuple(reversed(range(seg))), tuple((n-1)*seg+q for q in range(seg))]
    u = (V(vs[0])-pts[0]); return raw(name, vs, fs, material, (0, V(vs[0])+V(vs[1])-pts[0]*2))

def flat(name, pts, nrm, widths, thick, material, prof=((-1, 0), (-1, 1), (1, 1), (1, 0)), back=False):
    """Strap: cross-section `prof` (x in -1..1 of half the width, y in 0..1 of the thickness) swept along points.
    The side lying on the body is left open unless back=True."""
    n = len(pts); m = len(prof); vs = []; fs = []; W = widths if isinstance(widths, (list, tuple)) else [widths]*n; H = thick if isinstance(thick, (list, tuple)) else [thick]*n
    for i, p in enumerate(pts):
        t = (pts[min(i+1, n-1)]-pts[max(i-1, 0)]).normalized(); u = (nrm[i]-t*nrm[i].dot(t)).normalized(); s = t.cross(u)
        for x, y in prof: vs.append(p+s*x*W[i]/2+u*y*H[i])
    for i in range(n-1):
        for q in range(m if back else m-1): r = (q+1) % m; fs.append((i*m+q, i*m+r, (i+1)*m+r, (i+1)*m+q))
    fs += [tuple(reversed(range(m))), tuple((n-1)*m+q for q in range(m))]
    k0 = max(range(m), key=lambda q: prof[q][1]+prof[(q+1) % m][1]); return raw(name, vs, fs, material, (k0, nrm[0]))

def bandloop(name, pts, nrm, w, t, material):
    """Closed strap round something: w wide, t thick, inner side (not modelled) on the points."""
    n = len(pts); vs = []; fs = []
    for i, p in enumerate(pts):
        d = (pts[(i+1) % n]-pts[i-1]).normalized(); u = (nrm[i]-d*nrm[i].dot(d)).normalized(); s = d.cross(u); vs += [p-s*w/2, p-s*w/2+u*t, p+s*w/2+u*t, p+s*w/2]
    for i in range(n):
        j = (i+1) % n; fs += [(i*4+q, i*4+q+1, j*4+q+1, j*4+q) for q in range(3)]
    return raw(name, vs, fs, material, (1, nrm[0]))

def rollend(r, prof, M, n=14):
    """End of a rolled-up thing: stepped discs. prof = [(radius factor, height, material of the face that starts here), ...]; axis = local y."""
    o = []
    for (f0, h0, m), (f1, h1, _) in zip(prof, prof[1:]):
        vs = [(r*f*cos(2*pi*i/n), h, r*f*sin(2*pi*i/n)) for f, h in ((f0, h0), (f1, h1)) for i in range(n)]; fs = [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
        a = raw("end", vs, fs, m); fl = a.data.polygons[0]; c = fl.center; want = V((0, 1, 0)) if abs(f0-f1) > 1e-4 else V((c.x, 0, c.z))*(1 if h1 > h0 else -1)
        if fl.normal.dot(want) < 0: a.data.flip_normals()
        o.append(put(a, M))
    return o

THIN = ((-1, 0), (-1, 1), (1, 1), (1, 0))
SOFT = ((-1, 0), (-1, 0.45), (-0.80, 0.90), (-0.35, 1), (0.35, 1), (0.80, 0.90), (1, 0.45), (1, 0))
RAIL = ((-1, 0), (-1, 1), (-0.66, 1), (-0.52, 0.5), (0.52, 0.5), (0.66, 1), (1, 1), (1, 0))
def reach(o, z, to=0.004):
    """How far a part lying on the uniform (6 mm proud of the profile) reaches in below its offset o, so that no light
    shows under its edge. Nothing for parts lying on plates or on the collar."""
    return max(0.0, o-to)*(1-ss(0.0125, 0.020, o)) if z < 1.135 else 0.0

def strap(path, w, t, material="gear_dark", n=4, prof=THIN, sub=True, back=False):
    """Webbing hugging the body through [(angle, z, offset), ...]. w/t may be lists per control point."""
    q = spline(path, n) if sub else [tuple(p) for p in path]
    def per(x):
        if not isinstance(x, (list, tuple)): return x
        return [y[0] for y in spline([(v,) for v in x], n)] if sub else list(x)
    tt = per(t); tt = tt if isinstance(tt, list) else [tt]*len(q); g = [reach(p[2], p[1]) for p in q]
    return flat("strap", [P(p[0], p[1], p[2]-x) for p, x in zip(q, g)], [N(p[0], p[1]) for p in q], per(w), [a+x for a, x in zip(tt, g)], material, prof, back)

def cord(pts, r, material="rubber", seg=6, n=5):
    """Round cable through world points (smoothed)."""
    return k.pipe("cord", spline([tuple(p) for p in pts], n) if n > 1 else pts, r, material, seg)
def bcord(path, r, material="rubber", seg=6, n=5):
    """Round cable along body coordinates [(angle, z, offset), ...]."""
    return k.pipe("cord", [P(*p) for p in spline(path, n)], r, material, seg)

LITE = 0.0095
def grid(L, n, e):
    """0..1 parameters with two extra lines near both ends for a rounded border of e metres on length L (one line for thin borders)."""
    f = min(e/L, 0.3)
    if e < LITE: return [0, f]+[f+(1-2*f)*x for x in (n if isinstance(n, list) else [i/n for i in range(1, n)])]+[1-f, 1]
    return [0, f*0.30, f]+[f+(1-2*f)*x for x in (n if isinstance(n, list) else [i/n for i in range(1, n)])]+[1-f, 1-f*0.30, 1]

def pad(name, amap, zmap, off, thick, material="gear", nu=10, nv=6, e=0.012, back=True, hfn=None, rc=0.0, cloth=0.0, k0=0.40, k1=0.78, trim=None):
    """Soft-edged panel on the body. trim = material of the border (edge binding). amap(u, v) -> angle, zmap(u, v) -> height (u, v in 0..1).
    e = edge rounding, rc = corner rounding (m), hfn(u, v) -> thickness factor, cloth = wrinkle depth."""
    A = lambda u, v: P(amap(u, v), zmap(u, v), off+thick)
    Lu = max((A(0, .5)-A(.5, .5)).length+(A(.5, .5)-A(1, .5)).length, 1e-3); Lv = max((A(.5, 0)-A(.5, 1)).length, 1e-3)
    U, W = grid(Lu, nu, e), grid(Lv, nv, e); nu1, nv1 = len(U), len(W); lite = e < LITE; H = lambda i, n: k0 if i in (0, n-1) else (k1 if i in (1, n-2) and not lite else 1.0); vs = []; inner = []
    for i, u in enumerate(U):
        for j, v in enumerate(W):
            x, y = 2*u-1, 2*v-1
            if rc:
                g = (abs(x)**7)*(abs(y)**7); x *= 1-g*min(2*rc/Lu, .5)*0.6; y *= 1-g*min(2*rc/Lv, .5)*0.6
            uu, vv = (x+1)/2, (y+1)/2; h = min(H(i, nu1), H(j, nv1))
            if min(H(i, nu1), H(j, nv1)) < 1 and max(H(i, nu1), H(j, nv1)) < 1: h *= 0.93
            t = thick*h*(hfn(uu, vv) if hfn else 1.0); a, z = amap(uu, vv), zmap(uu, vv); p = P(a, z, off+t)
            if cloth and h > 0.9: p = P(a, z, off+t+fold(p, cloth, 9.0))
            vs.append(p); inner.append(P(a, z, off-reach(off, z)))
    ix = lambda i, j: i*nv1+j; fs = []; n0 = len(vs)
    for i in range(nu1-1):
        for j in range(nv1-1): fs.append((ix(i, j), ix(i, j+1), ix(i+1, j+1), ix(i+1, j)))
    ring = [(i, 0) for i in range(nu1)]+[(nu1-1, j) for j in range(1, nv1)]+[(i, nv1-1) for i in range(nu1-2, -1, -1)]+[(0, j) for j in range(nv1-2, 0, -1)]
    rid = {q: n0+m for m, q in enumerate(ring)}; vs += [inner[ix(*q)] for q in ring]
    for m, q in enumerate(ring): r = ring[(m+1) % len(ring)]; fs.append((ix(*q), ix(*r), rid[r], rid[q]))
    if back:                                         # coarse liner so a vest lying on the ground is not see-through
        cu, cv = max(2, round(nu/2.5)), max(2, round((nv1-(3 if lite else 5))/2.5)); m0 = len(vs); vs += [P(amap(i/cu, j/cv), zmap(i/cu, j/cv), off-reach(off, zmap(i/cu, j/cv))) for i in range(cu+1) for j in range(cv+1)]
        for i in range(cu):
            for j in range(cv): g = m0+i*(cv+1)+j; fs.append((g, g+cv+1, g+cv+2, g+1))
    c = ix(nu1//2, nv1//2); f0 = (nu1//2)*(nv1-1)+nv1//2
    o = raw(name, vs, fs, material, (f0, N(amap(.5, .5), zmap(.5, .5))))
    if trim:
        nq = (nu1-1)*(nv1-1); edge = lambda q: q[0] in (0, nu1-2) or q[1] in (0, nv1-2) or (not lite and (q[0] in (1, nu1-3) or q[1] in (1, nv1-3)))
        stripes(o, trim, lambda f: nq <= f.index < nq+len(ring) or (f.index < nq and edge(divmod(f.index, nv1-1))))
    return o

def panel(a0, a1, z0, z1, off, thick, material="gear", **kw):
    """Plain pad between two angles and two heights."""
    kw.setdefault("nu", max(2, int(abs(a1-a0)/9))); kw.setdefault("nv", max(1, int(abs(z1-z0)/0.065)))
    return pad("panel", lambda u, v: lerp(a0, a1, u), lambda u, v: lerp(z0, z1, v), off, thick, material, **kw)

def molle(a0, a1, zs, off, material="gear_dark", h=0.026, t=0.004, cell=0.042):
    """Rows of webbing with a bar-tack every `cell` metres; loops bulge between the tacks. a0/a1 may be functions of z, off a function of (angle, z)."""
    out = []; of = off if callable(off) else (lambda a, z: off)
    for z in zs:
        A0 = a0(z) if callable(a0) else a0; A1 = a1(z) if callable(a1) else a1
        oc = of((A0+A1)/2, z); L = (P(A0, z, oc)-P(A1, z, oc)).length if abs(A1-A0) < 25 else R(abs(A1-A0))*(b.radius(z)+oc)*0.96
        n = max(1, round(L/cell)); vs = []; fs = []
        for i in range(2*n+1):
            a = lerp(A0, A1, i/(2*n)); o0 = of(a, z); o = o0+(t*1.9 if i % 2 else t*0.5 if 0 < i < 2*n else -0.001)
            vs += [P(a, z-h/2, o), P(a, z+h/2, o), P(a, z+h/2, o0-0.002)]
        for i in range(2*n):
            for q in range(2): fs.append((i*3+q, i*3+q+1, i*3+q+4, i*3+q+3))
        out.append(raw("molle", vs, fs, material, (0, N(A0, z))))
    return out

# ------------------------------------------------------------------ hard and soft bits (local: x sideways, y outwards, z up)
SINK = 0.0        # > 0 while a bag is built: soft boxes reach this far back into the surface they hang on
def sbox(w, d, h, material="gear", r=0.012, bulge=0.0, taper=1.0, back=False, seg=2, top=1.0, name="sbox", step=0.065, lid=True):
    """Soft box standing on z=0 with its back at y=0: rounded front corners, soft top and bottom, optional belly."""
    r = min(r, w*0.45, d*0.9, h*0.45); mid = max(1, math.ceil((h-2*r)/step))
    lv = [(0.0, r), (r*0.30, r*0.30), (r, 0.0)]+[(r+(h-2*r)*i/mid, 0.0) for i in range(1, mid)]+[(h-r, 0.0)]+([(h-r*0.30, r*0.30*top), (h, r*top)] if lid else [])
    vs = []; fs = []
    for z, ins in lv:
        f = z/h; s = 1+(taper-1)*f; bl = bulge*sin(pi*f); hw = w/2*s-ins+bl*0.4; dd = d*(1+(taper-1)*f*0.5)-ins+bl; rr = min(r, hw*0.9, max(dd, 1e-3)*0.9)
        ring = [(-hw, -SINK)]+[(-hw+rr-rr*cos(pi/2*i/seg), dd-rr+rr*sin(pi/2*i/seg)) for i in range(seg+1)]+[(hw-rr+rr*sin(pi/2*i/seg), dd-rr+rr*cos(pi/2*i/seg)) for i in range(seg+1)]+[(hw, -SINK)]
        vs += [(x, y, z) for x, y in ring]; m = len(ring)
    for i in range(len(lv)-1):
        for q in range(m-1+(1 if back else 0)): g = (q+1) % m; fs.append((i*m+g, i*m+q, (i+1)*m+q, (i+1)*m+g))
    fs += [tuple(range(m)), tuple((len(lv)-1)*m+q for q in reversed(range(m)))]
    return raw(name, vs, fs, material, (len(fs)-1, V((0, 0, 1))))

def wrap(w, d, h, z, band=0.020, t=0.004, material="gear_dark", r=0.012, bulge=0.0, taper=1.0, back=0.35):
    """Strap round the front and sides of an sbox with the same w, d, h, r, bulge, taper; z = height of its middle."""
    f = z/h; bl = bulge*sin(pi*f); hw = w/2*(1+(taper-1)*f)+bl*0.4; dd = d*(1+(taper-1)*f*0.5)+bl; c = [(cos(R(a)), sin(R(a))) for a in (0, 45, 90)]
    half = [(-hw, dd*back, -1, 0)]+[(-hw+r-r*x, dd-r+r*y, -x, y) for x, y in c]; L = half+[(-x, y, -nx, ny) for x, y, nx, ny in reversed(half)]
    return flat("wrap", [V((x, y-0.0004*ny, z)) for x, y, nx, ny in L], [V((nx, ny, 0)) for x, y, nx, ny in L], band, t, material)

def cbox(size, loc=(0, 0, 0), material="gear", bevel=0.004, seg=1, rot=(0, 0, 0), taper=None):
    """Small bevelled block (kit box with one bevel segment - 44 tris)."""
    return k.box("cbox", size, loc, material, bevel, seg, rot, taper=taper)

def grp(parts, M=None):
    """Merge parts modelled around the origin; optionally place them."""
    o = k.join(parts, "grp", (0, 0, 0)); return put(o, M) if M is not None else o

def rod(r, L, loc=(0, 0, 0), axis='y', material="metal_dark", seg=10, c=0.002, r2=None, rot=(0, 0, 0)):
    """Cylinder with single chamfers (cheaper than kit.cyl with bevel)."""
    r2 = r if r2 is None else r2; return k.lathe("rod", [(r-c, -L/2), (r, -L/2+c), (r2, L/2-c), (r2-c, L/2)], loc, axis, material, seg, rot)

def tab(w, d, h, material="gear_dark", loc=(0, 0, 0), rot=(0, 0, 0), ch=0.25):
    """Cheap raised block without a back: chamfered front, 20 tris. Back at y=0."""
    c = min(w, h, d*2)*ch; vs = [(x*w/2, 0, z*h/2) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]+[(x*w/2, d-c*0.6, z*h/2) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]+[(x*(w/2-c), d, z*(h/2-c)) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    fs = [(l*4+i, l*4+(i+1) % 4, l*4+4+(i+1) % 4, l*4+4+i) for l in (0, 1) for i in range(4)]+[(8, 9, 10, 11)]
    return put(raw("tab", vs, fs, material, (8, V((0, 1, 0)))), T(*loc, *rot))

def bolt(r, h, loc=(0, 0, 0), material="metal_worn", seg=6, rot=(0, 0, 0)):
    """Bolt head / snap / rivet along local y, no hidden back."""
    vs = [(r*cos(2*pi*i/seg), y, r*sin(2*pi*i/seg)) for y in (0, h*0.75) for i in range(seg)]+[(r*0.7*cos(2*pi*i/seg), h, r*0.7*sin(2*pi*i/seg)) for i in range(seg)]
    fs = [(l*seg+i, l*seg+(i+1) % seg, (l+1)*seg+(i+1) % seg, (l+1)*seg+i) for l in (0, 1) for i in range(seg)]+[tuple(range(2*seg, 3*seg))]
    return put(raw("bolt", vs, fs, material, (len(fs)-1, V((0, 1, 0)))), T(*loc, *rot))

def buckle(w=0.034, material="polymer_black"):
    """Side-release buckle, 1.5 w tall, origin at its centre."""
    h = w*1.45; return grp([tab(w, 0.011, h*0.62, material, (0, 0, -h*0.17)), tab(w*0.62, 0.0095, h*0.30, material, (0, 0, h*0.26)), tab(w*0.96, 0.012, h*0.12, material, (0, 0, h*0.44))])

def slider(w=0.034, material="polymer_black"):
    """Tri-glide on a strap."""
    return grp([tab(w*1.18, 0.0075, 0.008, material, (0, 0, s*0.011)) for s in (-1, 1)]+[tab(w*0.30, 0.0070, 0.020, material, (0, 0, 0))])

def dring(w=0.034, r=0.0035, material="metal_dark"):
    q = [(w/2*cos(pi*i/6), 0.004, -w*0.62*sin(pi*i/6)) for i in range(7)]; return k.pipe("d", q, r, material, 6, closed=True)

def pouch(w, d, h, material="gear", flap=0.38, r=0.012, bulge=0.004, close=True, trim="gear_dark", clip=False):
    """Closed pouch with flap and closure strap, standing on z=0, back at y=0."""
    q = [sbox(w, d, h*0.96, material, r, bulge, step=0.10, lid=not flap)]
    if flap:
        fh = h*flap; o = sbox(w+0.007, d+0.006+bulge*0.7, fh, material, r*1.05, bulge*0.3, top=0.9, step=0.12); o.location.z = h-fh+0.002; q.append(o)
        if close:
            q.append(tab(min(0.024, w*0.4), 0.0045, fh*0.95, trim, (0, d+0.006+bulge*0.7, h-fh*0.95)))
            if clip: q.append(put(buckle(min(0.026, w*0.42)), T(0, d+0.007+bulge, h-fh*1.18)))
            else: q.append(bolt(0.0065, 0.004, (0, d+0.010+bulge*0.7, h-fh*1.25), "metal_dark", 8))
    return grp(q)

def mag(w=0.058, d=0.024, h=0.06, material="metal_dark", plate=True):
    """Upside-down magazine sticking out of a pouch (z=0 at its lower end)."""
    q = [cbox((w, d, h), (0, 0, h/2), material, 0.004)]
    if plate: q.append(cbox((w*1.10, d*1.22, 0.012), (0, 0, h+0.003), "polymer_black", 0.003))
    return grp(q)

def magpouch(w=0.074, d=0.034, h=0.125, material="gear", show=0.055, magmat="metal_dark", n=1, bungee=True):
    """Open-top magazine pouch with the mag(s) visible and an elastic retainer."""
    q = [sbox(w, d*n, h, material, 0.009, 0.002, top=0.35)]
    for i in range(n): q.append(put(mag(w-0.014, d-0.010, show+0.03, magmat), T(0, d*(i+0.5)+0.001, h-0.03, 0, 0, 0)))
    if bungee:
        yf = d*n+0.003
        q.append(k.pipe("bg", [(0, yf, h*0.62), (0, yf+0.002, h), (0, yf-0.004, h+show*0.75), (0, d*(n-0.5), h+show+0.013), (0, 0.004, h+show*0.75), (0, 0.0, h)], 0.0028, "black", 5))
        q.append(tab(0.016, 0.005, 0.022, "gear_dark", (0, yf-0.003, h*0.60)))
    return grp(q)

def radio(h=0.150, w=0.066, d=0.036, ant=0.20, material="polymer_black", bend=0.0, whip=0.0055):
    """Hand-held radio standing on z=0; stub antenna of length `ant`."""
    q = [cbox((w, d, h), (0, d/2, h/2), material, 0.007), tab(w*0.74, 0.003, h*0.24, "metal_dark", (0, d, h*0.72)), tab(w*0.54, 0.0025, h*0.13, "blue", (0, d+0.003, h*0.745))]
    for i in range(3): q.append(tab(w*0.66, 0.003, 0.007, "metal_dark", (0, d, h*0.22+i*0.014)))
    q.append(rod(0.0085, 0.018, (-w*0.08, d/2, h+0.007), 'z', "metal_dark", 7, 0.002)); q.append(rod(0.0075, 0.013, (-w*0.36, d/2, h+0.005), 'z', "orange", 6, 0.0015))
    if ant: q.append(k.pipe("ant", [(w*0.32, d/2, h-0.004), (w*0.32, d/2, h+0.03), (w*0.32+bend*0.3, d/2, h+ant*0.55), (w*0.32+bend, d/2, h+ant)], [whip*1.5, whip*1.35, whip, whip*0.85], "rubber", 6))
    return grp(q)

def frag(material="polymer_green"):
    """Little round grenade with lever and pin, centred on its body."""
    q = [k.ellipsoid("g", (0.026, 0.026, 0.028), (0, 0, 0), material, 9, 6), rod(0.010, 0.022, (0, 0, 0.032), 'z', "metal_worn", 6, 0.001), tab(0.013, 0.004, 0.054, "metal_worn", (0, 0.019, 0.020), (14, 0, 0))]
    q.append(put(ringloop(0.011, 0.003, "metal", 8, 3), T(0.020, 0.004, 0.036)))
    return grp(q)

def ringloop(r, t, material="metal", seg=14, m=5):
    """Plain ring in the local xz plane."""
    c = [2*pi*i/seg for i in range(seg)]; return tubeloop("ring", [V((r*cos(a), 0, r*sin(a))) for a in c], [V((cos(a), 0, sin(a))) for a in c], t, t, material, m)

# ------------------------------------------------------------------ headgear shells
class Dome:
    """Shell around the head. rim(angle) -> height of the edge; off(angle, t) -> outer offset from the skin, t 0 rim .. 1 crown.
    Subclasses only replace base()."""
    def __init__(self, rim, off, na=40, nt=9):
        self.rim, self.off, self.na, self.nt = rim, off, na, nt; self._c = {}; self._n = {}; self.T = None   # T: own list of row positions
    def s0(self, a):
        q = self._c.get(round(a, 3))
        if q is None:
            lo, hi = s_of(self.rim(a)-0.08), ST; o = self.off(a, 0); z = self.rim(a)
            for _ in range(24):
                m = (lo+hi)/2
                if PS(a, m, o).z < z: lo = m
                else: hi = m
            q = self._c[round(a, 3)] = (lo+hi)/2
        return q
    def base(self, a, t): s = self.s0(a); return PS(a, s+(ST-s)*t, self.off(a, t))
    def nrm(self, a, t):
        t = min(max(t, 0.0), 0.985); key = (round(a, 2), round(t, 4)); n = self._n.get(key)
        if n is None:
            e = 0.012; da = self.base(a+1.5, t)-self.base(a-1.5, t); dt = self.base(a, min(t+e, 1))-self.base(a, max(t-e, 0)); n = self._n[key] = dt.cross(da).normalized()
        return n
    def pt(self, a, t, extra=0.0): q = self.base(a, t); return q+self.nrm(a, t)*extra if extra else q
    def tz(self, a, z):
        """t of the outer surface at height z."""
        lo, hi = 0.0, 1.0
        for _ in range(20):
            m = (lo+hi)/2
            if self.base(a, m).z < z: lo = m
            else: hi = m
        return (lo+hi)/2
    def z(self, a, z, extra=0.0): return self.pt(a, self.tz(a, z), extra)
    def F(self, a, t, extra=0.0, roll=0.0):
        M = basis(self.nrm(a, t), V((0, 0, 1)) if t < 0.9 else V((sin(R(a)), cos(R(a)), 0))*-1, self.pt(a, t, extra)); return M @ Matrix.Rotation(R(roll), 4, 'Y') if roll else M
    def Fz(self, a, z, extra=0.0, roll=0.0): return self.F(a, self.tz(a, z), extra, roll)
    def shell(self, material, clear=0.008, inner=2, imat="gear_dark", cloth=0.0, freq=11.0, disp=None, drop=0.006, name="shell"):
        """Closed shell: outer surface plus a padded liner that comes to within `clear` of the skin."""
        na, nt = self.na, self.nt; vs = []; fs = []; A = [360*i/na for i in range(na)]; mid = []; inn = []; ring = []
        for a in A:
            o = self.base(a, 0); z = self.rim(a); i_ = P(a, z, clear); m = o.lerp(i_, 0.30); mid.append(V((m.x, m.y, z-drop))); inn.append(V((i_.x, i_.y, z)))
        ring.append(mid)
        for t in (self.T or [j/nt for j in range(nt)]):
            j = len(ring)-1; ring.append([])
            for a in A:
                e = (fold(self.base(a, t), cloth, freq) if cloth and j else 0.0)+(disp(a, t) if disp else 0.0); ring[-1].append(self.pt(a, t, e))
        for q in ring: vs += q
        m = len(ring)
        for i in range(m-1):
            for j in range(na): g = (j+1) % na; fs.append((i*na+j, i*na+g, (i+1)*na+g, (i+1)*na+j))
        top = len(vs); vs.append(self.base(0, 1)+V((0, 0, disp(0, 1) if disp else 0))); fs += [((m-1)*na+j, (m-1)*na+(j+1) % na, top) for j in range(na)]
        o = [raw(name, vs, fs, material, (na*2, self.nrm(0, 0.1)))]
        if inner:                                    # padding seen from below, closes the gap to the head
            iv = mid+inn+[P(a, self.rim(a)+0.05, clear) for a in A]; ff = []
            for i in range(2):
                for j in range(na): g = (j+1) % na; ff.append((i*na+j, (i+1)*na+j, (i+1)*na+g, i*na+g))
            c = len(iv); iv.append(V((0, 0, b.TOP+clear))); ff += [(2*na+(j+1) % na, 2*na+j, c) for j in range(na)]
            o.append(raw("liner", iv, ff, imat, (0, V((0, 0, -1)))))
        return o
    def trim(self, material, w=0.012, h=0.012, out=0.0, dz=0.0, seg=4, a0=None, a1=None):
        """Rolled edge along the rim (whole loop, or a0..a1); only the visible lower/outer half of the roll."""
        full = a0 is None; n = self.na if full else max(4, int(abs(a1-a0)/8)); A = [360*i/n for i in range(n)] if full else [lerp(a0, a1, i/n) for i in range(n+1)]
        p = []
        for a in A: q = self.base(a, 0); u = V((sin(R(a)), cos(R(a))/D, 0)).normalized()*(out-w*0.35); p.append(V((q.x+u.x, q.y+u.y, self.rim(a)+dz)))
        m = len(p); vs = []; fs = []; C = [R(112-(112+128)*i/seg) for i in range(seg+1)]
        for a, q in zip(A, p):
            u = V((sin(R(a)), cos(R(a))/D, 0)).normalized()
            for g in C: vs.append(q+u*cos(g)*w/2+V((0, 0, sin(g)*h/2)))
        for i in range(m if full else m-1):
            for j in range(seg): g = (i+1) % m; fs.append((i*(seg+1)+j, i*(seg+1)+j+1, g*(seg+1)+j+1, g*(seg+1)+j))
        return raw("trim", vs, fs, material, (1, V((sin(R(A[0])), cos(R(A[0])), 0))))
    def band(self, path, w, t, material="gear_dark", n=4, prof=THIN, off=-0.001):
        """Strap on the shell through [(angle, z), ...] (z = height on the shell)."""
        q = spline(path, n); pts = []; nr = []
        for a, z in q: tt = self.tz(a, z); pts.append(self.pt(a, tt, off)); nr.append(self.nrm(a, tt))
        return flat("band", pts, nr, w, t, material, prof)
    def bandt(self, path, w, t, material="gear_dark", n=4, prof=THIN, off=-0.001):
        """Same with (angle, t) control points - for straps over the top."""
        q = spline(path, n); return flat("band", [self.pt(a, u, off) for a, u in q], [self.nrm(a, u) for a, u in q], w, t, material, prof)
    def loop(self, z, w, t, material="gear_dark", n=None, off=-0.001, prof=THIN):
        """Closed band around the shell; z may be a function of the angle."""
        n = n or self.na; f = z if callable(z) else (lambda a: z); A = [360*i/n for i in range(n)]; vs = []; fs = []; m = len(prof)
        for a in A:
            tt = self.tz(a, f(a)); p, u = self.pt(a, tt, off), self.nrm(a, tt); t1 = V((cos(R(a)), -sin(R(a))*D, 0)).normalized(); s = u.cross(t1).normalized()
            for x, y in prof: vs.append(p+s*x*w/2+u*y*t)
        for i in range(n):
            for q in range(m-1): g = (i+1) % n; fs.append((i*m+q, i*m+q+1, g*m+q+1, g*m+q))
        return raw("loop", vs, fs, material, ((m-1)//2, self.nrm(0, 0.3)))
    def patch(self, a0, a1, z0, z1, t, material, nu=4, nv=2, off=0.0, rc=0.35):
        """Flat raised patch (velcro, plate) following the shell."""
        vs = []; fs = []; U = [i/nu for i in range(nu+1)]; W = [j/nv for j in range(nv+1)]
        for l in (0, 1):
            for u in U:
                for v in W:
                    x, y = 2*u-1, 2*v-1; g = (abs(x)*abs(y))**6*rc*0.25; a = lerp(a0, a1, (x*(1-g)+1)/2); z = lerp(z0, z1, (y*(1-g)+1)/2); vs.append(self.pt(a, self.tz(a, z), off+t if l else -0.004))
        n = (nu+1)*(nv+1); ix = lambda l, i, j: l*n+i*(nv+1)+j
        for i in range(nu):
            for j in range(nv): fs.append((ix(1, i, j), ix(1, i, j+1), ix(1, i+1, j+1), ix(1, i+1, j)))
            fs += [(ix(0, i, 0), ix(1, i, 0), ix(1, i+1, 0), ix(0, i+1, 0)), (ix(1, i, nv), ix(0, i, nv), ix(0, i+1, nv), ix(1, i+1, nv))]
        for j in range(nv): fs += [(ix(1, 0, j), ix(0, 0, j), ix(0, 0, j+1), ix(1, 0, j+1)), (ix(0, nu, j), ix(1, nu, j), ix(1, nu, j+1), ix(0, nu, j+1))]
        return raw("patch", vs, fs, material, (0, self.nrm((a0+a1)/2, self.tz((a0+a1)/2, (z0+z1)/2))))

class Crown(Dome):
    """Hat crown from an explicit profile: prof = [(t, radius, height fraction)], radius in X, depth = radius*D+dy.
    height runs from the rim (0) to `top` (1). warp(angle, t, point) may shift points."""
    def __init__(self, rim, prof, top, na=36, nt=9, warp=None, ts=None):
        super().__init__(rim, None, na, nt); T_ = [p[0] for p in prof]; self.fr = PchipInterpolator(T_, [p[1] for p in prof]); self.fh = PchipInterpolator(T_, [p[2] for p in prof]); self.top, self.warp = top, warp
    def base(self, a, t):
        r = float(self.fr(t)); h = float(self.fh(t)); z = self.rim(a); q = V((sin(R(a))*r, cos(R(a))*r*D, z+(self.top-z)*h)); return self.warp(a, t, q) if self.warp else q

def sheet(name, fn, U, W, thick, material, loop=False, hole=None, ref=None, centre=False):
    """Thin solid from a surface fn(u, v) -> point with thickness against its normal (du x dv). loop: closed in u.
    hole = (i0, i1, j0, j1) leaves out those cells and walls the opening. ref = direction the front face looks."""
    nu, nv = len(U), len(W); G = [[V(fn(u, v)) for v in W] for u in U]; e = 1e-3; vs = []; sg = 1
    def nr(u, v):
        u0, u1 = (u-e, u+e) if loop else (max(u-e, U[0]), min(u+e, U[-1])); v0, v1 = max(v-e, W[0]), min(v+e, W[-1]); return (V(fn(u1, v))-V(fn(u0, v))).cross(V(fn(u, v1))-V(fn(u, v0))).normalized()
    if ref is not None and nr(U[nu//2], W[nv//2]).dot(ref) < 0: sg = -1
    for l in (0, 1):
        for i, u in enumerate(U):
            for j, v in enumerate(W): vs.append(G[i][j]+nr(u, v)*sg*thick*((0.5-l) if centre else -l))
    n = nu*nv; ix = lambda l, i, j: l*n+(i % nu)*nv+j; fs = []; ci = nu if loop else nu-1; solid = lambda i, j: 0 <= j < nv-1 and (loop or 0 <= i < nu-1) and not (hole and hole[0] <= i < hole[1] and hole[2] <= j < hole[3])
    first = None
    for i in range(ci):
        for j in range(nv-1):
            if not solid(i, j): continue
            if first is None: first = (i, j)
            fs.append((ix(0, i, j), ix(0, i+1, j), ix(0, i+1, j+1), ix(0, i, j+1))); fs.append((ix(1, i, j), ix(1, i, j+1), ix(1, i+1, j+1), ix(1, i+1, j)))
            for (di, dj), (p, q) in {(0, -1): ((i, j), (i+1, j)), (0, 1): ((i+1, j+1), (i, j+1)), (-1, 0): ((i, j+1), (i, j)), (1, 0): ((i+1, j), (i+1, j+1))}.items():
                if not solid(i+di if not loop else (i+di) % nu, j+dj): fs.append((ix(1, *p), ix(1, *q), ix(0, *q), ix(0, *p)))
    i, j = first; return raw(name, vs, fs, material, (0, nr(U[i], W[j])*sg))

def lin(a, b_, n): return [lerp(a, b_, i/n) for i in range(n+1)]

def mirrored(obs):
    """Mirror a list across x = 0 and return originals + copies."""
    return list(obs)+[k.mirror(o) for o in obs]

# ------------------------------------------------------------------ finishing
WEAR = {"leather": 0.35, "polymer_black": 0.6, "polymer_green": 0.6, "polymer_tan": 0.6, "metal_dark": 0.7, "paint_dark": 0.8}
_bake = k.bake_ao
def bake_ao(obs, **kw):
    """kit's bake, then less edge wear on small soft parts (straps are nothing but edges)."""
    _bake(obs, **kw)
    for o in obs:
        c = o.data.color_attributes.get("Color"); f = [WEAR.get(m.name, 1.0) for m in o.data.materials]
        if c is None: continue
        w = {}
        for p in o.data.polygons:
            for v in p.vertices: w[v] = min(w.get(v, 1.0), f[p.material_index])
        for v, x in w.items():
            if x < 1: q = c.data[v].color; c.data[v].color = (q[0], q[1]*x, q[2], q[3])
k.bake_ao = bake_ao

def loops(ob, step=0.062, limit=0.070):
    """Split faces taller than `limit` along horizontal planes so the spine shader bends them smoothly."""
    bm = bmesh.new(); bm.from_mesh(ob.data); M = ob.matrix_world; oz = M.translation.z
    zs = [v.co.z for v in bm.verts]; z = math.ceil((min(zs)+0.004)/step)*step; hi = max(zs)
    while z < hi:
        fs = [f for f in bm.faces if (lambda q: max(q)-min(q) > limit and min(q) < z-0.010 and max(q) > z+0.010)([v.co.z for v in f.verts])]
        if fs:
            g = set(fs)
            for f in fs: g.update(f.edges); g.update(f.verts)
            bmesh.ops.bisect_plane(bm, geom=list(g), dist=1e-5, plane_co=(0, 0, z), plane_no=(0, 0, 1))
        z += step
    bm.to_mesh(ob.data); bm.free(); return ob

STIFF = ("grp", "collar", "groin", "baton", "tab", "deltoid")          # deltoid: has its own row every 6 cm, only its slanted side walls are taller
def tris(o): return sum(len(f.vertices)-2 for f in o.data.polygons)

def finish(name, parts, folder="gear", bend=False, nodes=(), budget=4000, ao=0.09, extra=None, ground=None):
    """Join everything into `mesh` below the root, add pivots/markers, check and export.
    nodes = [(node name, [objects], pivot)], extra = callback(root) for markers."""
    global SINK; SINK = 0.0
    if os.environ.get("TALLY"):
        c = {}
        for o in bpy.data.objects:
            if o.type == 'MESH': n = o.name.split(".")[0]; v = c.setdefault(n, [0, 0]); v[0] += 1; v[1] += sum(len(p.vertices)-2 for p in o.data.polygons)
        print(name, sum(v[1] for v in c.values()), sorted(((v[1], n, v[0]) for n, v in c.items()), reverse=True))
    if bend:
        for o in parts:
            o.data.transform(o.matrix_basis); o.matrix_basis = Matrix.Identity(4); c0 = tris(o)
            loops(o, limit=0.30 if o.name.startswith(STIFF) else 0.070)   # pouches are stiff: a 15 cm chord is only 2 mm off the arc
            if os.environ.get("TALLY") and tris(o) > c0: print("   loops", o.name, tris(o)-c0)
    root = k.empty(name); body = k.join(parts, "mesh", (0, 0, 0), parent=None)
    k.attach(body, root); req = [name, "mesh"]
    for n, obs, piv in nodes:
        o = k.join(obs, n, piv)
        if bend: loops(o)
        k.attach(o, root); req.append(n)
    if extra: req += extra(root) or []
    k.check(required=req, pivots=[n[0] for n in nodes], max_tris=None if os.environ.get("NOBUDGET") else budget)
    k.export(os.path.join(ROOT, folder, name+".glb"), ao_dist=ao, ground=ground)

# ================================================================== HEADGEAR
def both(path, mid=None):
    """Right half of a symmetric path (outside -> centre) completed on the left."""
    return list(path)+([mid] if mid else [])+[(-p[0],)+tuple(p[1:]) for p in reversed(path)]

def chinstrap(rimz=lambda a: 1.49, front=61, rear=118, cup="gear_dark", mat="gear_dark", chin=True, off=0.004, w=0.020, clip=-1, z=1.222):
    """Four-point harness: two legs per cheek, junction below the eyes, cup under the mouth."""
    q = []
    for s in (-1, 1):
        q.append(strap([(s*front, rimz(front)+0.03, 0.010), (s*(front-5), 1.425, off), (s*49, 1.345, off), (s*31, 1.262, off), (s*13, z+0.004, off)], w, 0.0045, mat, n=3))
        if rear: q.append(strap([(s*rear, rimz(rear)+0.03, 0.010), (s*(rear-9), 1.42, off), (s*80, 1.372, off), (s*50, 1.342, off+0.001)], w, 0.0045, mat, n=3)); q.append(put(slider(w*1.25), F(s*50, 1.343, off+0.002, roll=s*-38)))
    if chin: q.append(strap([(-19, z+0.006, off), (-10, z+0.001, off), (0, z, off), (10, z+0.001, off), (19, z+0.006, off)], [0.026, 0.044, 0.050, 0.044, 0.026], 0.011, cup, prof=SOFT, n=2))
    if clip: q.append(put(buckle(w*1.55), F(clip*25, 1.246, off+0.003, roll=clip*-58)))
    return q

def slab(pts, t, material, c=0.003):
    """Flat plate in the local xz plane, back at y=0 (open), front edge chamfered."""
    n = len(pts); cx, cz = sum(p[0] for p in pts)/n, sum(p[1] for p in pts)/n; f = [1-c/max(math.hypot(x-cx, z-cz), 1e-4) for x, z in pts]
    vs = [(x, 0, z) for x, z in pts]+[(x, t-c*0.7, z) for x, z in pts]+[(cx+(x-cx)*g, t, cz+(z-cz)*g) for (x, z), g in zip(pts, f)]
    fs = [(l*n+i, l*n+(i+1) % n, (l+1)*n+(i+1) % n, (l+1)*n+i) for l in (0, 1) for i in range(n)]+[tuple(range(2*n, 3*n))]
    return raw("slab", vs, fs, material, (len(fs)-1, V((0, 1, 0))))
def disc(r, n=12, sx=1.0, sz=1.0, ph=0.0): return [(r*sx*cos(2*pi*i/n+ph), r*sz*sin(2*pi*i/n+ph)) for i in range(n)]

def shroud(dm, z=1.688, mat="metal_dark"):
    """Three-hole NVG shroud with a slotted socket, on the brow of a Dome."""
    out = [(-0.040, -0.030), (-0.030, -0.042), (0.030, -0.042), (0.040, -0.030), (0.036, 0.022), (0.020, 0.044), (-0.020, 0.044), (-0.036, 0.022)]
    q = [slab(out, 0.012, mat, 0.003), put(slab([(-0.021, -0.030), (0.021, -0.030), (0.024, 0.018), (0.013, 0.030), (-0.013, 0.030), (-0.024, 0.018)], 0.008, mat, 0.002), T(0, 0.012))]
    q += [tab(0.026, 0.002, 0.036, "black", (0, 0.020, -0.004)), tab(0.030, 0.005, 0.006, "metal_worn", (0, 0.020, 0.019))]
    for x, zz in ((-0.030, -0.030), (0.030, -0.030), (0, 0.037)): q.append(bolt(0.0052, 0.004, (x, 0.012, zz)))
    return grp(q, dm.Fz(0, z, -0.003))

def rail(dm, s, a0=47, a1=128, z0=1.612, z1=1.560, mat="polymer_black", bow=0.012, w=0.036):
    """Accessory rail along one side (s = +-1): slotted channel, dovetail blocks and bolts."""
    path = [(s*lerp(a0, a1, t), lerp(z0, z1, t)+bow*sin(pi*t)) for t in (0, .25, .5, .75, 1)]
    q = [dm.band(path, [w*0.6]+[w]*11+[w*0.6], 0.0135, mat, n=3, off=-0.003, prof=RAIL)]
    f = curve([(t, p[1]) for t, p in zip((0, .25, .5, .75, 1), path)])
    for t in (0.24, 0.42, 0.60, 0.78): q.append(put(tab(0.013, 0.0125, w*0.80, mat), dm.Fz(s*lerp(a0, a1, t), f(t), -0.002)))
    for t in (0.09, 0.93): q.append(put(bolt(0.0065, 0.005), dm.Fz(s*lerp(a0, a1, t), f(t), 0.0035)))
    return q

def earcup(mat="gear", w=0.086, h=0.108, d=0.046, cushion="rubber", cap="polymer_black"):
    """Headset cup, local y outwards, cushion starts at y=0."""
    q = [k.lathe("cu", [(1.0, 0.0), (1.05, 0.010), (0.96, 0.020)], (0, 0, 0), 'y', cushion, 14, close=False), k.lathe("ec", [(0.94, 0.016), (1.0, 0.022), (0.97, d*0.72), (0.76, d*0.97), (0, d)], (0, 0, 0), 'y', mat, 14, close=False)]
    for o in q: k.deform(o, lambda p: V((p.x*w/2, p.y, p.z*h/2)))
    q.append(put(slab(disc(1, 10, w*0.27, h*0.28), 0.004, cap, 0.002), T(0, d-0.001, 0)))
    return q

def boom(path, r=0.0038, mic=(0.013, 0.013, 0.019), mat="black"):
    """Microphone boom along body coordinates ending in a foam tip."""
    return [bcord(path, r, "black", 4, 3), put(k.ellipsoid("mic", mic, (0, 0, 0), mat, 8, 6), F(*path[-1]))]

def helmet_combat():
    k.reset()
    rim = sym([(0, 1.603), (44, 1.603), (53, 1.560), (63, 1.505), (76, 1.478), (100, 1.470), (128, 1.440), (155, 1.418), (180, 1.414)])
    def off(a, t):
        s = abs(wrap180(a)); o = 0.034+0.010*bump(s, 92, 34)*(1-ss(0.10, 0.62, t))+0.009*bump(s, 180, 45)*bump(t*90, 0.34*90, 0.24*90)
        return o+0.010*(1-ss(0, 0.13, t))*ss(110, 165, s)+0.006*(1-ss(0, 0.10, t))*(1-ss(40, 60, s))
    d = Dome(rim, off, 40, 9); q = d.shell("uniform", cloth=0.004); q.append(d.trim("gear_dark", 0.014, 0.013)); q.append(shroud(d, 1.684))
    for s in (-1, 1):
        q += rail(d, s)                              # bungees from shroud to rails, velcro panels, seams
        q.append(cord([d.z(s*7.5, 1.668, 0.006), d.z(s*20, 1.655, 0.004), d.z(s*36, 1.632, 0.005), d.z(s*49, 1.612, 0.010)], 0.0032, "black", 4, 3))
        q.append(d.patch(s*63, s*108, 1.632, 1.702, 0.0065, "gear_dark", 5, 2))
        q.append(d.bandt([(s*26, 0.30), (s*34, 0.55), (s*62, 0.80), (s*118, 0.80), (s*146, 0.55), (s*154, 0.24)], 0.008, 0.0045, "uniform", 3))
    q.append(d.patch(-15, 15, 1.748, 1.784, 0.0065, "gear_dark", 3, 1))
    # counterweight pouch, cat eyes, strobe
    q.append(grp([sbox(0.120, 0.034, 0.072, "gear_dark", 0.010, 0.002), put(sbox(0.126, 0.040, 0.030, "gear", 0.008), T(0, 0, 0.045)), tab(0.024, 0.004, 0.040, "gear_dark", (0, 0.039, 0.036))], d.Fz(180, 1.555, -0.004)))
    q.append(d.band([(136, 1.504), (158, 1.494), (180, 1.492), (202, 1.494), (224, 1.504)], 0.026, 0.0055, "gear_dark", 2))
    for a in (164, 196): q.append(d.patch(a-3.8, a+3.8, 1.483, 1.501, 0.0075, "paint_light", 1, 1))
    q.append(grp([cbox((0.036, 0.020, 0.054), (0, 0.008, 0), "polymer_green", 0.005), k.ellipsoid("l", (0.011, 0.007, 0.011), (0, 0.018, 0.010), "lens", 8, 4)], d.F(180, 0.78, 0.0)))
    q += chinstrap(rim, 62, 120)
    finish("helmet_combat", q)

def helmet_light():
    k.reset()
    rim = sym([(0, 1.603), (42, 1.603), (52, 1.585), (66, 1.580), (88, 1.586), (108, 1.572), (128, 1.510), (150, 1.462), (180, 1.452)])
    def off(a, t):
        s = abs(wrap180(a)); return 0.030+0.010*bump(s, 180, 48)*bump(t*90, 30, 24)+0.005*(1-ss(0, 0.12, t))*(1-ss(45, 70, s))
    d = Dome(rim, off, 40, 8); q = d.shell("paint_light"); q.append(d.trim("polymer_black", 0.012, 0.012)); q.append(shroud(d, 1.682, "polymer_black"))
    for s in (-1, 1):
        q += rail(d, s, 45, 126, 1.622, 1.585, bow=0.022)
        for a, z, w in ((30, 1.735, 9), (72, 1.722, 11), (118, 1.722, 11), (156, 1.705, 9)): q.append(d.patch(s*(a-w), s*(a+w), z-0.010, z+0.010, 0.0025, "black", 3, 1, rc=1.6))
        # ear cups hang off the rail
        q.append(grp(earcup("gear_dark", 0.094, 0.114, 0.056), F(s*89, 1.486, -0.007)))
        q.append(cord([P(s*89, 1.495, 0.050), P(s*88, 1.545, 0.060), d.z(s*87, 1.600, 0.012)], 0.0055, "metal_dark", 5, 2))
        q.append(put(tab(0.034, 0.018, 0.022, "polymer_black"), d.Fz(s*87, 1.602, 0.004)))
    q += boom([(-85, 1.445, 0.040), (-68, 1.350, 0.036), (-44, 1.284, 0.034), (-20, 1.262, 0.034)])
    q.append(bcord([(-97, 1.440, 0.030), (-108, 1.370, 0.018), (-124, 1.280, 0.014), (-140, 1.200, 0.024)], 0.0042, "rubber", 4, 3))
    # lamp on the right rail, dial and strap at the back
    q.append(grp([rod(0.013, 0.055, (0, 0, 0), 'x', "polymer_black", 8), rod(0.016, 0.016, (-0.030, 0, 0), 'x', "metal_dark", 8), put(slab(disc(0.012, 8), 0.002, "light_white", 0.001), T(-0.0375, 0, 0, 0, 0, 90)), tab(0.022, 0.014, 0.030, "polymer_black", (0.004, -0.018, 0))], d.Fz(57, 1.640, 0.026)))
    q.append(d.band([(138, 1.545), (180, 1.528), (222, 1.545)], 0.030, 0.0045, "gear_dark", 4)); q.append(grp([rod(0.020, 0.016, (0, 0.010, 0), 'y', "polymer_black", 12)], d.Fz(180, 1.528, 0.0)))
    q.append(d.patch(-16, 16, 1.742, 1.782, 0.004, "gear_dark", 3, 1)); q.append(d.patch(166, 194, 1.620, 1.665, 0.004, "gear_dark", 3, 1))
    q += chinstrap(rim, 60, 122)
    finish("helmet_light", q)

def helmet_heavy():
    """Titanium bowl with a thick flip visor. The visor is modelled raised; rotate node `visor` by -LIFT about X to close it."""
    k.reset(); LIFT = 58
    rim = sym([(0, 1.606), (44, 1.606), (54, 1.562), (66, 1.492), (84, 1.452), (130, 1.432), (180, 1.424)])
    def off(a, t): s = abs(wrap180(a)); return 0.047+0.006*bump(s, 90, 40)*(1-ss(0.1, 0.7, t))+0.006*(1-ss(0, 0.08, t))
    d = Dome(rim, off, 40, 9); q = d.shell("paint"); q.append(d.trim("paint_dark", 0.020, 0.020, 0.004))
    for i in range(14): a = -168+i*24+12; q.append(put(bolt(0.0075, 0.005, material="metal_worn"), d.Fz(a, rim(a)+0.034 if abs(a) > 40 else 1.638)))
    # visor in the closed position: bulging plate that clears the eyeballs, with a slot window
    piv = V((0, 0.070, 1.655)); HX = 0.318
    def vis(ph, z, o=0.0): h = (z-1.515)/0.15; a = R(ph); return V((sin(a)*(0.336+o), 0.030+cos(a)*(0.376+o)-0.020*h*h, z))
    U = [-64, -56, -46, -36, -24, -12, 0, 12, 24, 36, 46, 56, 64]; W = [1.352, 1.385, 1.445, 1.552, 1.605, 1.648]
    lowz = lambda u: 1.352+0.150*(abs(u)/64)**3      # lower corners cut away
    fn = lambda u, v: vis(u, v if v >= 1.552 else lerp(max(lowz(u), 1.352), 1.552, (v-1.352)/0.200))
    vz = [sheet("plate", fn, U, W, 0.016, "paint", hole=(3, 9, 2, 3), ref=V((0, 1, 0)))]
    vz.append(sheet("pane", lambda u, v: vis(u, v, -0.006), [-37, -24, -12, 0, 12, 24, 37], [1.440, 1.557], 0.004, "glass", ref=V((0, 1, 0))))
    fr = [vis(u, 1.445, 0.001) for u in (-36, -24, -12, 0, 12, 24, 36)]+[vis(36, 1.4985, 0.001)]+[vis(u, 1.552, 0.001) for u in (36, 24, 12, 0, -12, -24, -36)]+[vis(-36, 1.4985, 0.001)]
    vz.append(tubeloop("frame", fr, [V((sin(R(u)), cos(R(u)), 0)) for u in (-36, -24, -12, 0, 12, 24, 36, 36, 36, 24, 12, 0, -12, -24, -36, -36)], 0.018, 0.016, "metal_dark", 5))
    for u, z in [(u, z) for u in (-30, -10, 10, 30) for z in (1.424, 1.573)]+[(-43, 1.50), (43, 1.50)]: vz.append(put(bolt(0.0065, 0.005), basis(V((sin(R(u)), cos(R(u)), 0)), V((0, 0, 1)), vis(u, z))))
    vz.append(grp([cbox((0.060, 0.016, 0.014), (0, 0.010, 0), "metal_dark", 0.004)], basis(V((0, 1, 0)), V((0, 0, 1)), vis(0, 1.372))))
    for s in (-1, 1):                                # hinge arms
        vz.append(k.hexa("arm", [(s*0.300, piv.y-0.020, piv.z-0.026), (s*0.316, piv.y-0.020, piv.z-0.026), (s*0.304, 0.196, 1.560), (s*0.287, 0.190, 1.560), (s*0.300, piv.y-0.020, piv.z+0.022), (s*0.316, piv.y-0.020, piv.z+0.022), (s*0.304, 0.182, 1.647), (s*0.287, 0.176, 1.647)], "paint", 0.003, 1))
        vz.append(rod(0.032, 0.020, (s*0.314, piv.y, piv.z), 'x', "paint_dark", 14, 0.004)); vz.append(rod(0.013, 0.012, (s*0.328, piv.y, piv.z), 'x', "metal_worn", 6))
        q.append(rod(0.040, 0.050, (s*0.282, piv.y, piv.z), 'x', "paint_dark", 14, 0.004))
    M = Matrix.Translation(piv) @ Matrix.Rotation(R(LIFT), 4, 'X') @ Matrix.Translation(-piv)
    for o in vz: put(o, M)
    # spring over the brow, radio lead, leather harness
    q.append(grp([cbox((0.070, 0.020, 0.040), (0, 0.006, 0), "paint_dark", 0.006, 2), k.cyl("sp", 0.012, 0.060, (0, 0.020, 0), 'x', "metal_worn", seg=8)], d.Fz(0, 1.705)))
    q.append(bcord([(-128, 1.445, 0.030), (-132, 1.36, 0.016), (-138, 1.27, 0.014), (-146, 1.19, 0.026)], 0.0045, "rubber", 5, 3))
    q += chinstrap(rim, 62, None, "leather", "leather", w=0.026)
    finish("helmet_heavy", q, nodes=[("visor", vz, piv)])

def helmet_ssh():
    k.reset()
    rim = sym([(0, 1.604), (40, 1.600), (56, 1.558), (76, 1.512), (110, 1.488), (150, 1.470), (180, 1.466)])
    def off(a, t): s = abs(wrap180(a)); f = lerp(0.046, 0.032, ss(30, 80, s)); return 0.034+f*(1-ss(0.0, 0.24, t))**1.5+0.004*bump(s, 90, 40)*(1-t)
    d = Dome(rim, off, 40, 11); q = d.shell("paint", inner=2, imat="leather"); q.append(d.trim("paint_dark", 0.011, 0.011, 0.001))
    for a in (-128, -90, -52, 52, 90, 128, 180): q.append(put(bolt(0.0095, 0.006, material="paint_dark", seg=8), d.Fz(a, 1.612 if abs(a) > 60 else 1.655)))
    for s in (-1, 1): q.append(put(dring(0.030, 0.003, "metal_worn"), F(s*66, rim(66)+0.002, 0.012)))
    q.append(strap(both([(66, 1.530, 0.014), (62, 1.440, 0.004), (50, 1.335, 0.004), (28, 1.250, 0.004)], (0, 1.224, 0.004)), 0.026, 0.006, "leather", n=3))
    q.append(put(grp([tab(0.040, 0.008, 0.006, "brass", (0, 0, s*0.016)) for s in (-1, 1)]+[tab(0.006, 0.008, 0.038, "brass", (s*0.019, 0, 0)) for s in (-1, 1)]+[tab(0.036, 0.007, 0.004, "brass", (0, 0, 0))]), F(-40, 1.292, 0.009, roll=48)))
    finish("helmet_ssh", q)

def helmet_6b():
    k.reset()
    rim = sym([(0, 1.603), (42, 1.603), (54, 1.548), (66, 1.478), (86, 1.440), (120, 1.432), (180, 1.424)])
    def off(a, t):
        s = abs(wrap180(a)); return 0.039+0.013*bump(s, 90, 36)*(1-ss(0.05, 0.60, t))+0.008*bump(s, 180, 50)*bump(t*90, 25, 25)-0.006*(1-ss(0, 0.07, t))
    d = Dome(rim, off, 40, 9); q = d.shell("uniform", cloth=0.007, freq=13.0); q.append(d.trim("uniform", 0.018, 0.018, 0.002))
    zb = sym([(0, 1.650), (50, 1.640), (90, 1.560), (130, 1.535), (180, 1.530)])
    q.append(d.loop(zb, 0.030, 0.0065, "gear_dark", 32))
    for a in (62, 78, 94, 110, 126, 150, 210, 234, 250, 266, 282, 298): q.append(put(tab(0.007, 0.004, 0.028, "gear"), d.Fz(a, zb(a), 0.0055)))
    # goggles parked on the brow
    gz = lambda v: lerp(1.672, 1.772, v); lens = lambda u, v, o: d.z(u*31*(1-0.10*abs(2*v-1)**3), gz(v), o+0.004*cos(u*1.4))
    q.append(sheet("lens", lambda u, v: lens(u, v, 0.034), lin(-0.97, 0.97, 6), [0.08, 0.5, 0.92], 0.004, "lens", ref=V((0, 1, 0.4))))
    B = [(u, 0.0) for u in (-0.92, -0.5, 0, 0.5, 0.92)]+[(1.03, 0.22), (1.03, 0.78)]+[(u, 1.0) for u in (0.92, 0.5, 0, -0.5, -0.92)]+[(-1.03, 0.78), (-1.03, 0.22)]
    q.append(tubeloop("gfr", [lens(u, v, 0.016) for u, v in B], [((lens(u, v, 0)-lens(0, .5, 0))-V((0, 1, .4)).normalized()*(lens(u, v, 0)-lens(0, .5, 0)).dot(V((0, 1, .4)).normalized())).normalized() for u, v in B], 0.020, 0.044, "polymer_black", 6))
    zs = sym([(28, 1.722), (60, 1.690), (100, 1.640), (140, 1.612), (180, 1.605)])
    q += [d.band([(s*a, zs(a)) for a in (30, 60, 95, 130, 165, 180)], 0.034, 0.0075, "black", 3) for s in (-1, 1)]
    q.append(grp([slab(disc(0.026, 8, 1.1, 0.8), 0.010, "metal_dark"), bolt(0.006, 0.004, (0, 0.010, 0))], d.Fz(0, 1.640, 0.004)))
    q += chinstrap(rim, 63, 122, "gear", w=0.022)
    finish("helmet_6b", q)

def helmet_tanker():
    """Soviet padded crash helmet: quilted sausages over the crown, big ear pads, throat microphone."""
    k.reset()
    rim = sym([(0, 1.606), (42, 1.606), (54, 1.556), (66, 1.470), (80, 1.412), (108, 1.404), (140, 1.420), (180, 1.426)])
    off = lambda a, t: 0.017+0.004*bump(abs(wrap180(a)), 90, 40)*(1-t)
    d = Dome(rim, off, 36, 8); q = d.shell("gear_dark", cloth=0.003); q.append(d.trim("leather", 0.016, 0.016))
    ROLL = ((-1, -0.10), (-0.95, 0.42), (-0.62, 0.84), (0, 1), (0.62, 0.84), (0.95, 0.42), (1, -0.10))
    for x0, w, t in ((0.0, 0.070, 0.034), (0.082, 0.066, 0.033), (-0.082, 0.066, 0.033), (0.160, 0.060, 0.029), (-0.160, 0.060, 0.029)):
        yf = math.sqrt(max(0.0, 1-(x0/0.262)**2))*0.236; pts = []; nr = []; n = 13
        for i in range(n+1):                         # section of the shell with the plane x = x0
            y = lerp(yf*0.97, -yf*1.02, i/n); a = math.degrees(math.atan2(x0, y/D)); rr = math.hypot(x0, y/D); lo, hi = 0.0, 1.0
            for _ in range(22):
                m = (lo+hi)/2; b0 = d.base(a, m)
                if math.hypot(b0.x, b0.y/D) > rr: lo = m
                else: hi = m
            tt = (lo+hi)/2; pts.append(d.pt(a, tt, -0.004)); nr.append(d.nrm(a, tt))
        ws = [w*0.55]+[w]*(n-1)+[w*0.55]; hs = [t*0.35, t*0.9]+[t]*(n-3)+[t*0.9, t*0.35]; q.append(flat("roll", pts, nr, ws, hs, "gear_dark", ROLL))
    # brow roll, ear pads with speaker discs, neck roll
    q.append(d.band([(-52, 1.620), (-30, 1.632), (0, 1.634), (30, 1.632), (52, 1.620)], [0.034]+[0.046]*7+[0.034], 0.026, "leather", 2, ROLL, -0.003))
    q.append(d.band([(118, 1.470), (150, 1.468), (180, 1.468), (210, 1.468), (242, 1.470)], [0.040]+[0.056]*7+[0.040], 0.026, "gear_dark", 2, ROLL, -0.003))
    for s in (-1, 1):
        q.append(put(sbox(0.150, 0.046, 0.172, "gear_dark", 0.026, 0.006), F(s*87, 1.490, 0.004) @ T(0, 0, -0.086)))
        q.append(grp([k.lathe("ear", [(0.056, 0.0), (0.060, 0.010), (0.052, 0.026), (0.030, 0.031), (0, 0.031)], (0, 0, 0), 'y', "leather", 16, close=False), bolt(0.012, 0.006, (0, 0.031, 0), "metal_worn", 8)], F(s*87, 1.492, 0.048)))
        for i in range(4): q.append(put(tab(0.006, 0.004, 0.030, "leather", (0, 0, 0), (0, 32*(-1)**i, 0)), F(s*61.5, 1.500+i*0.020, 0.024)))
    # chin strap, throat mic with lead and plug
    q.append(strap(both([(72, 1.440, 0.014), (62, 1.360, 0.005), (42, 1.270, 0.004), (20, 1.232, 0.004)], (0, 1.224, 0.004)), 0.030, 0.007, "leather", n=3))
    q.append(put(grp([tab(0.042, 0.008, 0.007, "metal_worn", (0, 0, s*0.018)) for s in (-1, 1)]+[tab(0.007, 0.008, 0.042, "metal_worn", (s*0.020, 0, 0)) for s in (-1, 1)]), F(36, 1.262, 0.010, roll=-32)))
    q.append(bcord([(-100, 1.420, 0.040), (-104, 1.330, 0.022), (-98, 1.240, 0.026), (-84, 1.170, 0.040)], 0.0065, "rubber", 6, 3)); q.append(put(rod(0.013, 0.040, (0, 0, -0.012), 'z', "metal_dark", 8), F(-84, 1.170, 0.040)))
    finish("helmet_tanker", q)

def helmet_pilot():
    """Helicopter crew helmet: fat ear bulges, visor housing on the brow, dark visor parked just above the eyes, boom mic."""
    k.reset()
    rim = sym([(0, 1.606), (43, 1.606), (54, 1.560), (66, 1.478), (80, 1.420), (112, 1.410), (140, 1.440), (180, 1.446)])
    def off(a, t): s = abs(wrap180(a)); return 0.038+0.030*bump(s, 92, 27)*bump(t*90, 16, 24)+0.010*bump(s, 180, 40)*bump(t*90, 30, 24)
    d = Dome(rim, off, 40, 10); q = d.shell("paint_dark"); q.append(d.trim("rubber", 0.018, 0.018))
    # dark visor and its housing
    fz = lambda u, v: d.z(u, lerp(1.622, 1.706, v)-0.012*(abs(u)/58)**2*(1-v), 0.013+0.012*(1-v))
    q.append(sheet("dark", fz, [-58, -48, -36, -24, -12, 0, 12, 24, 36, 48, 58], [0, 0.35, 1], 0.004, "eye_black", ref=V((0, 1, 0.3)))); 
    hz = lambda u, v: d.z(u, lerp(1.684, 1.786, v)-0.026*(abs(u)/64)**2, 0.031*(1-(2*v-1)**6*0.45)*(1-0.55*(abs(u)/66)**6))
    q.append(sheet("housing", hz, [-66, -62, -50, -37, -25, -12, 0, 12, 25, 37, 50, 62, 66], [0, 0.12, 0.5, 0.88, 1], 0.030, "paint_dark", ref=V((0, 1, 0.5))))
    q.append(grp([tab(0.018, 0.006, 0.078, "black"), k.lathe("kn", [(0.012, 0.004), (0.014, 0.010), (0.011, 0.020), (0, 0.020)], (0, 0, -0.012), 'y', "metal_worn", 10, close=False)], d.Fz(0, 1.733, 0.030)))
    for s in (-1, 1):
        q.append(put(bolt(0.012, 0.007, material="metal_dark", seg=10), d.Fz(s*58, 1.722, 0.026)))
        q.append(put(slab(disc(0.036, 12, 1, 1.12), 0.020, "polymer_black", 0.004), d.Fz(s*90, 1.488, -0.013)))
        for i in (-1, 0, 1): q.append(put(tab(0.034, 0.003, 0.006, "metal_dark"), d.Fz(s*90, 1.488, 0.0075) @ T(0, 0, i*0.014)))
        q.append(d.patch(s*118, s*140, 1.560, 1.600, 0.004, "paint_light", 2, 1))
    q += boom([(-76, 1.445, 0.052), (-64, 1.352, 0.046), (-42, 1.284, 0.040), (-15, 1.264, 0.038)], 0.0048, (0.017, 0.015, 0.022))
    q.append(put(rod(0.014, 0.026, (0, 0, 0), 'y', "metal_dark", 10), d.Fz(-76, 1.452, 0.004)))
    q.append(bcord([(-140, 1.470, 0.040), (-142, 1.390, 0.030), (-146, 1.290, 0.026), (-150, 1.190, 0.036)], 0.0062, "rubber", 6, 3)); q.append(put(rod(0.011, 0.034, (0, 0, -0.012), 'z', "metal_worn", 8), F(-150, 1.186, 0.036)))
    q += chinstrap(rim, 64, None, "gear_dark", w=0.024)
    finish("helmet_pilot", q)

def helmet_jet():
    """Fast-jet helmet: white shell, see-through visor bulging over the eyeballs, oxygen mask with ribbed hose."""
    k.reset()
    rim = sym([(0, 1.612), (43, 1.612), (54, 1.560), (66, 1.470), (80, 1.418), (112, 1.408), (142, 1.426), (180, 1.430)])
    def off(a, t): s = abs(wrap180(a)); return 0.033+0.014*bump(s, 92, 30)*(1-ss(0.05, 0.55, t))+0.006*bump(s, 180, 45)*bump(t*90, 28, 24)
    d = Dome(rim, off, 40, 9); q = d.shell("white"); q.append(d.trim("black", 0.018, 0.018))
    # visor: from the brow down over the eyeballs
    def vis(ph, v, o=0.0):
        a = R(ph); e = 0.80; z = lerp(1.392, 1.668, v); lo = 0.030*(1-ss(0.0, 26, abs(ph)))*(1-ss(0, 0.45, v)); h = max(0.0, (z-1.52)/0.15)
        return V((math.copysign(abs(sin(a))**e, a)*(0.300-0.010*h*h+o), 0.040+cos(a)**e*(0.318-0.050*h*h-0.010*max(0, (1.46-z)/0.07)**2+o), z+lo))
    U = [-74, -64, -52, -40, -27, -13, 0, 13, 27, 40, 52, 64, 74]; W = [0, 0.25, 0.5, 0.75, 1.0]
    q.append(sheet("visor", vis, U, W, 0.004, "glass", ref=V((0, 1, 0))))
    e = [vis(-74, 0.6), vis(-74, 0.3)]+[vis(u, 0) for u in U]+[vis(74, 0.3), vis(74, 0.6)]; q.append(tubeloop("edge", e, [V((p.x, p.y, 0)).normalized() for p in e], 0.010, 0.010, "black", 5, closed=False))
    cv = lambda u, v: vis(u, lerp(0.86, 1.10, v), 0.010-0.028*v)
    q.append(sheet("cover", cv, U, [0, 0.35, 1.0], 0.020, "white", ref=V((0, 1, 0.6)))); q.append(grp([tab(0.030, 0.008, 0.030, "black"), bolt(0.009, 0.010, (0, 0.007, 0), "metal_worn", 8)], basis(V((0, 1, 0.45)), V((0, 0, 1)), vis(0, 0.98, 0.004))))
    for s in (-1, 1):
        q.append(put(rod(0.030, 0.026, (0, 0.006, 0), 'y', "paint_dark", 14, 0.005), basis(V((s, 0.15, 0)), V((0, 0, 1)), vis(s*71, 0.66))))
        q.append(put(bolt(0.010, 0.006, material="metal_worn", seg=6), basis(V((s, 0.15, 0)), V((0, 0, 1)), vis(s*71, 0.66)) @ T(0, 0.019)))
        q.append(d.bandt([(s*150, 0.12), (s*146, 0.45), (s*120, 0.80), (s*50, 0.86), (s*28, 0.62), (s*24, 0.40)], 0.018, 0.0045, "red", 4))
    # oxygen mask: loft from the face forwards
    secs = []
    for y, w, zt, zb, n in ((0.236, 0.196, 1.372, 1.204, 3.0), (0.284, 0.186, 1.384, 1.206, 2.8), (0.318, 0.150, 1.392, 1.216, 2.6), (0.350, 0.110, 1.372, 1.228, 2.4), (0.366, 0.066, 1.344, 1.250, 2.2)):
        c = (zt+zb)/2; h = (zt-zb)/2; ring = []
        for i in range(16):
            a = 2*pi*i/16; x = math.copysign(abs(cos(a))**(2/n), cos(a))*w/2; z = math.copysign(abs(sin(a))**(2/n), sin(a))*h
            if z > 0: x *= 1-0.62*(z/h)**1.5         # pinched nose
            ring.append((x, y, c+z))
        secs.append(ring)
    q.append(k.loft("mask", secs, "polymer_black")); q.append(put(rod(0.030, 0.020, (0, 0, 0), 'y', "metal_dark", 12, 0.004), T(0, 0.368, 1.286))); q.append(put(bolt(0.018, 0.004, material="rubber", seg=10), T(0, 0.377, 1.286)))
    hose = spline([(0.0, 0.332, 1.232), (-0.006, 0.352, 1.180), (-0.040, 0.372, 1.110), (-0.100, 0.376, 1.040), (-0.150, 0.362, 0.985)], 6); q.append(k.pipe("hose", hose, [0.0185 if i % 2 else 0.0150 for i in range(len(hose))], "rubber", 8)); q.append(put(rod(0.021, 0.034, (0, 0, 0), 'z', "metal_worn", 10), basis(V((0, 1, 0)), V((0.62, 0, 0.78)), V(hose[-1]))))
    for s in (-1, 1):                                # bayonet straps to the helmet cheeks
        q.append(k.ribbon("bs", [(s*0.086, 0.300, 1.330), (s*0.150, 0.262, 1.362), (s*0.212, 0.206, 1.396), (s*0.262, 0.130, 1.440)], 0.026, 0.006, "gear_dark", normal=[(s*0.4, 0.9, 0), (s*0.6, 0.8, 0), (s*0.8, 0.6, 0), (s*0.95, 0.3, 0)]))
        q.append(put(tab(0.030, 0.014, 0.036, "metal_worn"), basis(V((s*0.86, 0.5, 0)), V((s*0.3, -0.5, 0.8)), V((s*0.246, 0.160, 1.420)))))
    finish("helmet_jet", q)

# ------------------------------------------------------------------ soft hats
def eyebill(L, zc, drop, side=0.030, half=50, r=0.270, thick=0.008, material="uniform", power=0.55, nu=12, nv=3, curl=0.0):
    """Curved cap bill resting on the eyeballs. zc = height at the forehead, drop = fall to the front edge."""
    def fn(u, v):
        a = R(u*half); e = max(1-u*u, 0.0)**power; return V((sin(a)*r*(1+0.03*v), cos(a)*r*D+L*e*v, zc-side*u*u-drop*e*v+curl*v*(1-v)))
    U = [-1, -0.94]+lin(-0.80, 0.80, nu-4)+[0.94, 1]; return sheet("bill", fn, U, lin(0, 1, nv), thick, material, ref=V((0, 0, 1))), fn

def brim(rim, w, zf, r=0.266, thick=0.006, material="uniform", n=36, nv=3, lift=0.0, edge=None, power=1.3):
    """Hat brim all round. w(a) = width, zf(a) = height of the outer edge."""
    def fn(u, v):
        a = R(u); q = r+w(u)*v; z0 = rim(u)+0.004; return V((sin(a)*q, cos(a)*q*lerp(D, 0.98, v), z0+(zf(u)-z0)*v**power+lift*sin(pi*v)))
    o = [sheet("brim", fn, [360*i/n for i in range(n)], lin(0, 1, nv), thick, material, loop=True, ref=V((0, 0, 1)))]
    if edge: o.append(tubeloop("hem", [fn(360*i/n, 1.0)-V((0, 0, thick/2)) for i in range(n)], [V((sin(2*pi*i/n), cos(2*pi*i/n), 0)) for i in range(n)], *edge))
    return o, fn

def hat_boonie():
    k.reset()
    rim = sym([(0, 1.616), (45, 1.612), (90, 1.578), (180, 1.566)])
    d = Crown(rim, [(0, .272, 0), (.22, .271, .28), (.45, .263, .62), (.58, .246, .82), (.72, .200, .93), (1, 0, 1.0)], 1.846, 36, 9)
    q = d.shell("uniform", cloth=0.007, freq=10, drop=0.0, imat="gear_dark")
    w = lambda a: 0.092+0.006*cos(R(2*a)); wave = lambda a: 0.013*sin(R(3*a+40))+0.008*sin(R(5*a+100))
    zf = lambda a: rim(a)-0.004-(0.056*ss(35, 95, abs(wrap180(a))))+wave(a)*ss(30, 70, abs(wrap180(a)))
    o, fn = brim(rim, w, zf, edge=(0.010, 0.010, "uniform", 5)); q += o
    zb = lambda a: rim(a)+0.030; q.append(d.loop(zb, 0.030, 0.0060, "gear_dark"))
    for i in range(12): q.append(put(tab(0.010, 0.004, 0.030, "uniform"), d.Fz(i*30+15, zb(i*30+15), 0.0055)))
    for a in (70, 110, -70, -110): q.append(put(bolt(0.010, 0.004, material="metal_dark", seg=8), d.Fz(a, rim(a)+0.092, 0.002)))
    # chin cord with toggle
    for s in (-1, 1): q.append(bcord([(s*82, 1.575, 0.010), (s*72, 1.460, 0.006), (s*50, 1.330, 0.006), (s*24, 1.240, 0.008), (s*2.0, 1.206, 0.014), (s*3.5, 1.165, 0.030)], 0.0042, "gear_dark", 5, 3))
    q.append(put(rod(0.012, 0.028, (0, 0, 0), 'z', "leather", 8), F(0, 1.205, 0.014)))
    finish("hat_boonie", q)

def hat_cap():
    k.reset()
    rim = sym([(0, 1.612), (50, 1.606), (90, 1.578), (180, 1.562)])
    d = Crown(rim, [(0, .274, 0), (.36, .274, .62), (.46, .272, .78), (.53, .262, .875), (.62, .232, .925), (1, 0, .99)], 1.842, 40, 10)
    q = d.shell("uniform", cloth=0.004, freq=8, drop=0.0, imat="gear_dark"); q.append(d.loop(lambda a: rim(a)+0.026, 0.052, 0.0050, "uniform", prof=SOFT))
    A = [360*i/36 for i in range(36)]; q.append(tubeloop("seam", [d.pt(a, 0.50, -0.001) for a in A], [d.nrm(a, 0.50) for a in A], 0.009, 0.009, "uniform", 4))
    b1, fn = eyebill(0.106, 1.630, 0.020, 0.036, 52, curl=0.010); q.append(b1)
    for v in (0.55, 0.985): q.append(tubeloop("st", [fn(u, v)+V((0, 0, 0.0005 if v < 0.9 else -0.004)) for u in lin(-0.93, 0.93, 12)], [V((0, 0, 1)) if v < 0.9 else V((u, 1, 0)).normalized() for u in lin(-0.93, 0.93, 12)], 0.005 if v < 0.9 else 0.011, 0.005 if v < 0.9 else 0.011, "uniform", 4, closed=False))
    for s in (-1, 1):                                # side vents, ear fold line
        for i in (0, 1): q.append(put(bolt(0.0075, 0.003, material="metal_dark", seg=8), d.Fz(s*(82+i*14), 1.690, 0.001)))
        q.append(d.band([(s*52, 1.700), (s*56, 1.745), (s*58, 1.780)], 0.006, 0.004, "uniform", 2))
    q.append(d.patch(-13, 13, 1.690, 1.735, 0.005, "gear_dark", 3, 1)); q.append(d.patch(164, 196, 1.588, 1.612, 0.008, "gear_dark", 3, 1))
    finish("hat_cap", q)

class Beret(Dome):
    """Rings per angle: high and stiff over the blob's left brow, flopping down past the right ear."""
    def __init__(self, rim, na=40, nt=10):
        super().__init__(rim, None, na, nt); self.f = {}
    def base(self, a, t):
        f = self.f.get(round(a % 360, 3))
        if f is None:
            w = (1+sin(R(a-12)))/2; c = cos(R(a)); z = self.rim(a); T_ = [0, .10, .20, .36, .54, .76, 1]
            rr = [.272, .273, lerp(.274, .318, w), lerp(.268, .366, w), lerp(.226, .330, w), lerp(.130, .205, w), 0]
            zz = [z, z+.034, z+lerp(.060, .034, w), lerp(1.728, 1.610, w)+.022*c, lerp(1.792, 1.686, w)+.018*c, lerp(1.838, 1.778, w)+.008*c, 1.846]
            f = self.f[round(a % 360, 3)] = (PchipInterpolator(T_, rr), PchipInterpolator(T_, zz))
        r = float(f[0](t)); return V((sin(R(a))*r, cos(R(a))*r*D, float(f[1](t))))

def hat_beret():
    k.reset(); rim = sym([(0, 1.606), (50, 1.602), (90, 1.578), (180, 1.558)]); d = Beret(rim)
    q = d.shell("red", cloth=0.010, freq=7, drop=0.0, imat="black"); q.append(d.loop(lambda a: rim(a)+0.017, 0.036, 0.0055, "black", prof=SOFT, off=0.0))
    # leather flash with a plain brass badge above the left eye, ribbon tails at the back
    M = d.Fz(-27, 1.690, 0.004); q.append(put(slab([(-0.030, -0.024), (0, -0.040), (0.030, -0.024), (0.030, 0.034), (-0.030, 0.034)], 0.007, "gear_dark", 0.002), M))
    q.append(put(slab(disc(0.020, 10, 0.95, 1.15), 0.007, "brass", 0.003), M @ T(0, 0.006, 0))); q.append(put(slab(disc(0.010, 6), 0.004, "brass", 0.002), M @ T(0, 0.012, 0)))
    for s in (-1, 1): q.append(k.ribbon("tail", [P(180+s*3, 1.578, 0.016), P(180+s*6, 1.535, 0.016), P(180+s*8, 1.485, 0.014)], 0.022, 0.004, "black", normal=[N(180, 1.55)]*3))
    finish("hat_beret", q)

class Peaked(Dome):
    """Officer cap: upright band, flared crown that is taller at the front."""
    def base(self, a, t):
        c = cos(R(a)); z = self.rim(a); e = 1.742+0.034*max(c, 0)**2-0.018*max(-c, 0); f = self._c.get(round(a % 360, 3))
        if f is None:
            T_ = [0, .20, .24, .42, .56, .62, .70, .84, 1]; rr = [.273, .273, .276, .312, .338+.010*max(c, 0), .336+.010*max(c, 0), .312, .180, 0]; zz = [z, z+.056, z+.060, lerp(z+.060, e, .55), e-.008, e+.008, lerp(e, 1.842, .34), lerp(e, 1.842, .86), 1.842]
            f = self._c[round(a % 360, 3)] = (PchipInterpolator(T_, rr), PchipInterpolator(T_, zz))
        r = float(f[0](t)); return V((sin(R(a))*r, cos(R(a))*r*D, float(f[1](t))))

def hat_guard():
    k.reset(); rim = sym([(0, 1.612), (50, 1.606), (90, 1.576), (180, 1.558)]); d = Peaked(rim, None, 40, 16)
    q = d.shell("uniform", drop=0.0, imat="leather", cloth=0.003, freq=6); q.append(d.loop(lambda a: rim(a)+0.029, 0.052, 0.0050, "gear_dark", prof=SOFT, off=0.0))
    A = [360*i/40 for i in range(40)]
    for t, w in ((0.59, 0.010), (0.225, 0.008)): q.append(tubeloop("piping", [d.pt(a, t, 0.0) for a in A], [d.nrm(a, t) for a in A], w, w, "red", 4))
    b1, fn = eyebill(0.088, 1.632, 0.024, 0.024, 47, 0.272, 0.007, "eye_black", 0.6); q.append(b1)
    q.append(tubeloop("rimb", [fn(u, 0.99)+V((0, 0, -0.0035)) for u in lin(-0.96, 0.96, 14)], [V((u, 1, 0)).normalized() for u in lin(-0.96, 0.96, 14)], 0.010, 0.010, "eye_black", 4, closed=False))
    # cord, buttons, badge
    q.append(cord([d.z(a, 1.640-0.016*(abs(a)/46)**2, 0.010) for a in (-46, -30, -15, 0, 15, 30, 46)], 0.0062, "brass", 6, 2))
    for s in (-1, 1): q.append(put(bolt(0.012, 0.012, material="brass", seg=8), d.Fz(s*47, 1.622, 0.003)))
    M = d.Fz(0, 1.712, 0.0); shield = [(0, -0.036), (0.020, -0.022), (0.029, 0.004), (0.026, 0.026), (0, 0.034), (-0.026, 0.026), (-0.029, 0.004), (-0.020, -0.022)]
    q.append(put(slab(shield, 0.012, "brass", 0.004), M)); q.append(put(slab([(x*0.62, z*0.62) for x, z in shield], 0.004, "red", 0.001), M @ T(0, 0.0115))); q.append(put(slab(disc(0.009, 6), 0.005, "brass", 0.002), M @ T(0, 0.015)))
    for s in (-1, 1): q.append(grp([tab(0.030-i*0.004, 0.006, 0.010, "brass", (s*(0.034+i*0.003), 0.002, -0.014+i*0.014), (0, s*(28-i*8), 0)) for i in range(3)], M))
    finish("hat_guard", q)

def furpad(amap, zmap, off, thick, material, nu, nv, comb=0.0105, hem=0.010, seed=1, e=0.020):
    """Fluffy pad: staggered tufts, each standing higher or lower and hanging further than its neighbours."""
    o = pad("fur", amap, zmap, off, thick, material, nu, nv, e=e, back=False, k0=0.30, k1=0.80); rnd = random.Random(seed); n = nv+5
    amp = [[(1 if (i+max(0, j-2)) % 2 else -1)*rnd.uniform(0.35, 1.0) for j in range(n)] for i in range(nu+5)]; sw = [0 if i in (0, nu+4) else rnd.uniform(-1.0, 1.0) for i in range(nu+5)]
    for v in o.data.vertices[:(nu+5)*n]:
        i, j = divmod(v.index, n); w = amp[i][j]; v.co.rotate(Euler((0, 0, R(sw[i])))); v.co += v.normal*comb*w*(0.35 if j in (0, n-1) else 1.0)+V((0, 0, 1))*hem*w*(-1.0 if j < 2 else (1.0 if j > n-3 else -0.5))
        v.co += v.normal*0.005*noise.noise(v.co*21+V((seed, 0, 0)))
    return o

def hat_ushanka():
    k.reset(); rim = sym([(0, 1.612), (48, 1.606), (62, 1.575), (90, 1.556), (180, 1.520)])
    d = Crown(rim, [(0, .272, 0), (.30, .270, .45), (.50, .256, .75), (.64, .222, .90), (.80, .140, .97), (1, 0, 1.0)], 1.864, 36, 8)
    q = d.shell("uniform", drop=0.0, cloth=0.005, imat="rock")
    for i in range(3): a = i*60; q.append(d.bandt([(a, 0.45), (a, 0.70), (a, 0.93)], 0.006, 0.004, "uniform", 2)); q.append(d.bandt([(a+180, 0.45), (a+180, 0.70), (a+180, 0.93)], 0.006, 0.004, "uniform", 2))
    q.append(put(bolt(0.012, 0.008, material="uniform", seg=8), T(0, 0, 1.862, 90)))
    top = sym([(0, 1.742), (50, 1.738), (64, 1.706), (180, 1.690)]); fur = "stone"
    q.append(furpad(lambda u, v: lerp(-52, 52, u)*(1-0.08*v), lambda u, v: lerp(1.608, 1.742-0.030*abs(2*u-1)**3, v), 0.020, 0.046, fur, 21, 3, seed=1))
    q.append(furpad(lambda u, v: lerp(47, 313, u), lambda u, v: lerp(rim(lerp(50, 310, u))+0.002, top(lerp(50, 310, u)), v), 0.008, 0.044, fur, 43, 3, seed=5))
    # ear flaps sticking out like a spaniel, laces dangling
    for s in (-1, 1):
        def flap(u, v, o=0.0): w = 0.070*(1-0.30*v**2.2); y = (2*u-1)*w+0.004; return V((s*(0.280+0.130*v**0.85+0.010*cos((2*u-1)*1.5)), y, 1.640-0.142*v**1.15-0.012*(2*u-1)**2+o))
        U, W = lin(0, 1, 9), lin(0, 1, 5); rnd = random.Random(5+s); amp = [[(1 if (i+j) % 2 else -1)*rnd.uniform(0.4, 1.0) for j in range(6)] for i in range(10)]; tuft = lambda u, v: amp[min(9, max(0, round(u*9)))][min(5, max(0, round(v*5)))]
        q.append(sheet("flap", lambda u, v: flap(u, v+0.07*v*tuft(u, v), -0.008-0.007*tuft(u, v)), U, W, 0.034, fur, ref=V((0, 0, -1))))
        q.append(sheet("flapc", lambda u, v: flap(lerp(0.05, 0.95, u), lerp(0, 0.95, v), 0.020), lin(0, 1, 4), lin(0, 1, 4), 0.014, "uniform", ref=V((s*0.6, 0, 1))))
        e = flap(0.5, 0.97); q.append(cord([e, e+V((s*0.012, 0.004, -0.030)), e+V((s*0.004, 0.012, -0.075)), e+V((s*0.010, 0.006, -0.125))], 0.0036, "gear_dark", 5, 2)); q.append(put(rod(0.0062, 0.014, (0, 0, 0), 'z', "metal_dark", 6, 0.001), T(*(e+V((s*0.010, 0.006, -0.130))))))
    q.append(put(slab(disc(0.024, 10), 0.024, "brass", 0.004), F(0, 1.680, 0.056))); q.append(put(slab(disc(0.013, 8), 0.006, "red", 0.002), F(0, 1.680, 0.079)))
    finish("hat_ushanka", q)

def hat_beanie():
    k.reset(); rim = sym([(0, 1.606), (46, 1.604), (70, 1.560), (100, 1.540), (180, 1.520)]); n = 52
    class Slouch(Dome):
        def base(self, a, t): q = super().base(a, t); h = ss(0.55, 1.0, t); return q+V((0, -0.022*h, 0.020*h))
    d = Slouch(rim, lambda a, t: 0.021+0.010*sin(pi*min(t*1.1, 1)), n, 8); rib = lambda a, t: (0.0068 if round(a/(360/n)) % 2 else -0.0068)*(1-ss(0.45, 1.0, t))
    q = d.shell("gear_dark", disp=rib, drop=0.0, imat="gear_dark"); vs = []; fs = []; prof = [(-0.004, 0.008), (-0.006, 0.024), (0.002, 0.034), (0.030, 0.038), (0.052, 0.035), (0.058, 0.022)]
    for i in range(n):                               # folded cuff
        a = 360*i/n
        for dz, o in prof: vs.append(P(a, rim(a)+dz, o+(0.0066 if i % 2 else -0.0060)*(1 if o > 0.01 else 0)))
    m = len(prof)
    for i in range(n):
        for j in range(m-1): g = (i+1) % n; fs.append((i*m+j, i*m+j+1, g*m+j+1, g*m+j))
    q.append(raw("cuff", vs, fs, "gear", (2, V((0, 1, 0))))); q.append(put(tab(0.034, 0.005, 0.022, "leather"), F(38, 1.632, 0.032)))
    finish("hat_beanie", q)

class Flat(Dome):
    """Newsboy/flat cap: crown pulled forward over a short bill."""
    def base(self, a, t):
        f = self._c.get(round(a % 360, 3))
        if f is None:
            w = max(cos(R(a)), 0)**1.6; z = self.rim(a); T_ = [0, .08, .22, .42, .62, .82, 1]
            f = self._c[round(a % 360, 3)] = (PchipInterpolator(T_, [.271, .276, .290+.052*w, .276+.040*w, .222+.012*w, .120, 0]), PchipInterpolator(T_, [z, z+.010, z+.036+.004*w, z+.100-.022*w, z+.176-.024*w, 1.822, 1.842]))
        r = float(f[0](t)); return V((sin(R(a))*r, cos(R(a))*r*D, float(f[1](t))))

def hat_flatcap():
    k.reset(); rim = sym([(0, 1.614), (50, 1.606), (90, 1.578), (180, 1.558)]); d = Flat(rim, None, 40, 12)
    q = d.shell("gear", cloth=0.006, freq=8, drop=0.0, imat="leather"); b1, fn = eyebill(0.088, 1.622, 0.014, 0.022, 50, 0.270, 0.008, "gear", 0.6); q.append(b1)
    q.append(tubeloop("hem", [fn(u, 0.99)+V((0, 0, -0.004)) for u in lin(-0.95, 0.95, 14)], [V((u, 1, 0)).normalized() for u in lin(-0.95, 0.95, 14)], 0.011, 0.011, "gear_dark", 4, closed=False))
    for a in (0, 52, 128, 180, 232, 308): q.append(d.bandt([(a, 0.24), (a, 0.42), (a, 0.62), (a, 0.82), (a, 0.96)], 0.0060, 0.0065, "gear_dark", 3))
    q.append(put(bolt(0.015, 0.010, material="gear_dark", seg=10), T(0, 0, 1.840, 90))); q.append(put(bolt(0.008, 0.005, material="metal_dark", seg=8), d.Fz(0, 1.640, 0.002)))
    finish("hat_flatcap", q)

def stripes(ob, material, pick):
    """Second material on the faces chosen by pick(polygon)."""
    ob.data.materials.append(k.mat(material))
    i = len(ob.data.materials)-1
    for f in ob.data.polygons:
        if pick(f): f.material_index = i
    return ob

def hat_straw():
    k.reset(); rim = sym([(0, 1.616), (45, 1.612), (90, 1.580), (180, 1.568)]); rnd = random.Random(4); n = 40
    d = Crown(rim, [(0, .273, 0), (.30, .268, .40), (.52, .252, .72), (.66, .222, .90), (.78, .165, .985), (1, 0, .965)], 1.880, n, 12)
    d.T = [0]+[x for i in range(6) for x in (0.145*i+0.10, 0.145*i+0.145)]+[0.93]
    q = d.shell("hay", disp=lambda a, t: 0.0025*sin(a*7.3), drop=0.0, imat="wood_light"); stripes(q[0], "wood_light", lambda f: n*2 <= f.index < n*14 and (f.index//n) % 2 == 0)
    jag = {i: rnd.uniform(-0.004, 0.010) for i in range(n)}; ab = lambda a: abs(wrap180(a))
    w = lambda a: 0.150+jag[round(a/9) % n]; zf = lambda a: rim(a)-0.010-0.030*ss(35, 80, ab(a))+0.058*bump(ab(a), 90, 38)+0.006*sin(R(4*a))*ss(35, 70, ab(a))
    def fn(u, v):
        a = R(u); q_ = 0.266+w(u)*v; z0 = rim(u)+0.004; return V((sin(a)*q_, cos(a)*q_*lerp(D, 1.0, v), z0+(zf(u)-z0)*v**1.5-0.020*sin(pi*v)*ss(30, 80, ab(u))))
    q.append(stripes(sheet("brim", fn, [360*i/n for i in range(n)], [0, .18, .23, .41, .46, .64, .69, .87, .92, 1], 0.008, "hay", loop=True, ref=V((0, 0, 1))), "wood_light", lambda f: f.index < n*18 and (f.index//2) % 9 % 2 == 1))
    q.append(d.loop(lambda a: rim(a)+0.034, 0.050, 0.0070, "red", prof=SOFT)); q.append(grp([sbox(0.050, 0.016, 0.044, "red", 0.008, 0.004), tab(0.030, 0.006, 0.070, "red", (0.020, 0.002, -0.020), (0, 22, 0))], d.Fz(-96, rim(96)+0.012, 0.003)))
    for i in range(26):                              # loose straws
        a = rnd.uniform(0, 360); v = rnd.uniform(0.80, 0.98); p0 = fn(a, v)+V((0, 0, 0.002)); r_ = V((sin(R(a+rnd.uniform(-50, 50))), cos(R(a+rnd.uniform(-50, 50))), rnd.uniform(-0.25, 0.45)))*rnd.uniform(0.030, 0.055); s_ = r_.cross(V((0, 0, 1))).normalized()*0.0032
        q.append(raw("straw", [p0-s_, p0+s_, p0+V((0, 0, 0.005)), p0+r_], [(0, 1, 3), (1, 2, 3), (2, 0, 3), (0, 2, 1)], "hay", (0, V((0, 0, -1)))))
    finish("hat_straw", q)

def headset():
    k.reset(); q = []; sb = s_of(1.500); m = 22
    def over(w, t, mat, o0, o1, prof=THIN):          # band over the crown from ear to ear
        L = [(-90, lerp(sb, ST, i/m)) for i in range(m)]+[(0, ST)]+[(90, lerp(ST, sb, i/m)) for i in range(1, m+1)]
        L = L[::2]; pts = [PS(a, s_, lerp(o0, o1, ss(sb, ST, s_))) for a, s_ in L]; nr = [nrm_s(a, s_) if s_ < ST else V((0, 0, 1)) for a, s_ in L]; return flat("over", pts, nr, w, t, mat, prof)
    q.append(over(0.030, 0.006, "metal_dark", 0.0165, 0.0195)); q.append(over(0.054, 0.018, "gear_dark", 0.0, 0.003, SOFT))
    for s in (-1, 1):
        q.append(grp(earcup("gear", 0.112, 0.138, 0.062, "rubber", "polymer_black"), F(s*90, 1.488, -0.012))); q.append(put(tab(0.036, 0.022, 0.076, "polymer_black"), F(s*90, 1.558, 0.014)))
    q += boom([(-84, 1.440, 0.052), (-66, 1.350, 0.044), (-42, 1.284, 0.036), (-15, 1.268, 0.032)], 0.0052, (0.018, 0.016, 0.024)); q.append(put(rod(0.016, 0.026, (0, 0, 0), 'y', "metal_dark", 10), F(-84, 1.444, 0.040)))
    q.append(k.pipe("ant", [P(90, 1.540, 0.034), P(90, 1.60, 0.052), P(92, 1.70, 0.120)], [0.005, 0.004, 0.003], "rubber", 6))
    q.append(bcord([(97, 1.425, 0.040), (106, 1.350, 0.022), (118, 1.260, 0.016), (132, 1.185, 0.030)], 0.0050, "rubber", 5, 3))
    finish("headset", q)

# ================================================================== FACE
def front(x, A=0.275, B=0.305, y0=0.048, n=3.0):
    """Depth of a wrap-around visor at lateral position x that clears the bulging eyeballs."""
    return y0+B*max(0.0, 1-abs(x/A)**n)**(1/n)
def skin(x, z, off=0.0):
    """Front skin point at lateral x."""
    r = b.radius(z); x_ = max(-r*0.999, min(r*0.999, x)); a = math.degrees(math.asin(x_/r)); return P(a, z, off)

def goggles():
    k.reset(); q = []
    zt = lambda x: 1.607-0.034*(abs(x)/0.262)**4; zb = lambda x: 1.372+0.052*math.exp(-(x/0.036)**2)+0.040*(abs(x)/0.262)**4
    def lens(x, z, o=0.0): h = (z-1.490)/0.115; return V((x, front(x)-0.016*h*h+o, z))
    X = [-0.236, -0.205, -0.165, -0.115, -0.065, -0.030, 0, 0.030, 0.065, 0.115, 0.165, 0.205, 0.236]
    # frame outline (front ring) and foam skirt back to the skin
    O = [(x, zt(x)) for x in X]+[(0.258, 1.545), (0.264, 1.490), (0.258, 1.435)]+[(x, zb(x)) for x in reversed(X)]+[(-0.258, 1.435), (-0.264, 1.490), (-0.258, 1.545)]
    S = (1.0, 0.95, 0.80, 0.55, 0.26); n = len(O); vs = [lens(x*c, 1.49+(z-1.49)*c) for c in S for x, z in O]+[lens(0, 1.49)]      # lens: rings shrinking from the frame
    fs = [(l*n+i, l*n+(i+1) % n, (l+1)*n+(i+1) % n, (l+1)*n+i) for l in range(len(S)-1) for i in range(n)]+[((len(S)-1)*n+i, (len(S)-1)*n+(i+1) % n, len(S)*n) for i in range(n)]
    q.append(raw("lens", vs, fs, "lens", (len(fs)-1, V((0, 1, 0))))); fr = [lens(x, z, 0.001) for x, z in O]; nr = [V((x*0.55, 0.0, z-1.49)).normalized() for x, z in O]
    q.append(tubeloop("frame", fr, nr, 0.026, 0.020, "polymer_black", 6))
    rings = []
    for f, g in ((0.0, 0.004), (0.45, 0.010), (1.0, 0.002)):
        r_ = []
        for (x, z), p in zip(O, fr):
            zz = z+(0.014 if z > 1.56 else (-0.004 if z < 1.44 else 0)); s_ = skin(x*1.02, zz, 0.004) if abs(x) < 0.25 else P(math.copysign(72, x), zz, 0.004); m = p.lerp(s_, f); d_ = V((x*0.55, 0, z-1.49)).normalized(); r_.append(m+d_*g)
        rings.append(r_)
    n = len(O); vs = [v for r_ in rings for v in r_]; fs = [(l*n+i, l*n+(i+1) % n, (l+1)*n+(i+1) % n, (l+1)*n+i) for l in range(2) for i in range(n)]
    q.append(raw("skirt", vs, fs, "gear_dark", (6, V((0, 0, 1)))))
    for s in (-1, 1):                                # vents, strap clips
        for i in range(3):                           # on the slope between the first two skirt rings
            x = s*(0.060+i*0.048); z = zt(x); d_ = V((x*0.55, 0, z-1.49)).normalized(); p0 = lens(x, z, 0.001)+d_*0.004; p1 = lens(x, z, 0.001).lerp(skin(x*1.02, z+0.014, 0.004), 0.45)+d_*0.010
            q.append(put(tab(0.028, 0.0035, 0.013, "black"), basis(V((s, 0, 0)).cross(p0-p1)*s, p0-p1, p0.lerp(p1, 0.62)-d_*0.0008)))
        q.append(put(tab(0.034, 0.012, 0.062, "polymer_black"), F(s*74, 1.490, 0.004)))
    q.append(strap([(a, 1.490+0.012*sin(R(a-90)), 0.002) for a in range(76, 285, 16)], 0.050, 0.0055, "gear_dark", n=1)); q.append(put(slider(0.052), F(128, 1.498, 0.006, roll=90))); q.append(put(tab(0.060, 0.004, 0.022, "gear"), F(180, 1.502, 0.006)))
    finish("goggles", q, budget=4000)

def aviators():
    k.reset(); q = []; shape = [(-0.080, 0.050), (-0.050, 0.070), (0.010, 0.074), (0.062, 0.062), (0.088, 0.030), (0.086, -0.014), (0.058, -0.058), (0.012, -0.078), (-0.034, -0.066), (-0.066, -0.030), (-0.082, 0.012)]
    for s in (-1, 1):
        def lp(x, z, o=0.0): X = 0.112+x*1.0; d2 = (X-0.114)**2+z*z; return V((s*X, 0.3475-d2/0.46+o, 1.492+z))
        sh = spline(shape+[shape[0]], 2)[:-1]; n = len(sh); vs = [lp(x, z) for x, z in sh]+[lp(x*0.5, z*0.5) for x, z in sh]+[lp(0, 0)]
        fs = [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]+[(n+i, n+(i+1) % n, 2*n) for i in range(n)]
        q.append(raw("lens", vs, fs, "lens", (0, V((0, 1, 0))))); q.append(raw("lensb", [v-V((0, 0.0015, 0)) for v in vs], fs, "lens", (0, V((0, -1, 0)))))
        q.append(tubeloop("frame", [lp(x, z) for x, z in sh], [V((s*x, 0, z)).normalized() for x, z in sh], 0.0095, 0.0095, "brass", 6))
        e = lp(0.089, 0.030); q.append(cord([e, e+V((s*0.016, -0.012, 0.002)), V((s*0.244, 0.250, 1.525)), V((s*0.276, 0.120, 1.524)), P(s*88, 1.520, 0.006), P(s*100, 1.500, 0.005), P(s*108, 1.462, 0.004)], 0.0042, "brass", 6, 3)); q.append(put(rod(0.008, 0.016, (0, 0, 0), 'z', "brass", 8), T(e.x+s*0.010, e.y-0.006, e.z)))
        q.append(put(sbox(0.030, 0.010, 0.012, "black", 0.004), F(s*104, 1.474, 0.0)))
    q.append(k.pipe("br", [(-0.034, 0.327, 1.552), (-0.015, 0.334, 1.556), (0.015, 0.334, 1.556), (0.034, 0.327, 1.552)], 0.0048, "brass", 6)); q.append(k.pipe("br", [(-0.036, 0.330, 1.520), (-0.014, 0.337, 1.512), (0.014, 0.337, 1.512), (0.036, 0.330, 1.520)], 0.0048, "brass", 6))
    finish("aviators", q)

def nvg():
    """Panoramic four-tube goggles hanging from the helmet shroud in front of the eyes, plus a thin head harness."""
    k.reset(); q = []
    def tube_(M, L=0.115):
        o = [k.lathe("t", [(0.026, -0.006), (0.036, 0.0), (0.038, 0.014), (0.033, 0.020), (0.033, L*0.42), (0.039, L*0.48), (0.043, L*0.62), (0.043, L*0.93), (0.039, L), (0.034, L), (0.034, L-0.012)], (0, 0, 0), 'y', "polymer_black", 16, close=False)]
        o.append(k.lathe("l", [(0.0345, L-0.012), (0.020, L-0.004), (0, L-0.002)], (0, 0, 0), 'y', "lens", 14, close=False)); o.append(k.lathe("e", [(0.0, -0.002), (0.027, -0.005)], (0, 0, 0), 'y', "green", 12, close=False))
        for i in range(8): g = 2*pi*i/8; o.append(put(tab(0.010, 0.003, L*0.26, "polymer_black"), Matrix.Rotation(g, 4, 'Y') @ T(0, 0, 0.0425) @ T(0, L*0.78, 0, 90)))
        return grp(o, M)
    for s in (-1, 1):
        q.append(tube_(T(s*0.050, 0.350, 1.500))); q.append(tube_(T(s*0.138, 0.334, 1.500, 0, 0, -s*24)))
        q.append(k.hexa("yoke", [(s*0.006, 0.374, 1.530), (s*0.150, 0.352, 1.530), (s*0.158, 0.402, 1.530), (s*0.006, 0.428, 1.530), (s*0.006, 0.376, 1.560), (s*0.128, 0.358, 1.556), (s*0.134, 0.398, 1.556), (s*0.006, 0.424, 1.560)], "polymer_black", 0.005, 1))
        q.append(put(rod(0.010, 0.014, (0, 0, 0), 'x', "metal_worn", 8), T(s*0.034, 0.372, 1.592)))
    # bridge, arm up to the shroud, foot plate
    q.append(cbox((0.064, 0.060, 0.030), (0, 0.398, 1.572), "polymer_black", 0.006)); q.append(k.hexa("arm", [(-0.016, 0.362, 1.576), (0.016, 0.362, 1.576), (0.016, 0.402, 1.576), (-0.016, 0.402, 1.576), (-0.014, 0.300, 1.690), (0.014, 0.300, 1.690), (0.014, 0.326, 1.704), (-0.014, 0.326, 1.704)], "metal_dark", 0.004, 1))
    q.append(rod(0.015, 0.046, (0, 0.308, 1.694), 'x', "metal_worn", 10)); q.append(cbox((0.040, 0.052, 0.034), (0, 0.283, 1.690), "metal_dark", 0.005)); q.append(cbox((0.052, 0.020, 0.058), (0, 0.262, 1.688), "metal_dark", 0.004, rot=(14, 0, 0)))
    q.append(cord([(0.028, 0.395, 1.580), (0.046, 0.340, 1.640), (0.040, 0.290, 1.716), (0.030, 0.262, 1.736)], 0.0036, "rubber", 5, 3))
    # harness (thin enough to vanish under any helmet)
    q.append(flat("h", [PS(a, s_, 0.001) for a, s_ in [(0, s_of(1.655)), (0, s_of(1.70)), (0, s_of(1.74)), (0, s_of(1.775)), (0, s_of(1.794)), (0, ST), (180, s_of(1.794)), (180, s_of(1.76)), (180, s_of(1.70)), (180, s_of(1.63)), (180, s_of(1.56))]], [nrm_s(a, s_) for a, s_ in [(0, s_of(1.655)), (0, s_of(1.70)), (0, s_of(1.74)), (0, s_of(1.775)), (0, s_of(1.794)), (0, ST*0.9999), (180, s_of(1.794)), (180, s_of(1.76)), (180, s_of(1.70)), (180, s_of(1.63)), (180, s_of(1.56))]], 0.028, 0.004, "gear_dark"))
    q.append(strap([(a, 1.655-0.095*(1-cos(R(a)))/2, 0.001) for a in range(0, 361, 18)], 0.028, 0.004, "gear_dark", n=1)); q.append(k.hexa("fp", [(-0.024, 0.205, 1.655), (0.024, 0.205, 1.655), (0.024, 0.262, 1.655), (-0.024, 0.262, 1.655), (-0.024, 0.190, 1.712), (0.024, 0.190, 1.712), (0.024, 0.262, 1.712), (-0.024, 0.262, 1.712)], "metal_dark", 0.004, 1))
    finish("nvg", q)

def gasmask():
    """Rubber face piece with a round window bulging over each eyeball, filter can and head straps."""
    k.reset(); q = []
    top = sym([(0, 1.628), (45, 1.622), (66, 1.560), (80, 1.500)]); bot = sym([(0, 1.196), (40, 1.206), (62, 1.290), (80, 1.400)])
    q.append(pad("face", lambda u, v: lerp(-80, 80, u), lambda u, v: lerp(bot(lerp(-80, 80, u)), top(lerp(-80, 80, u)), v), -0.004, 0.016, "rubber", 18, 7, e=0.016, back=False))
    for s in (-1, 1):
        ax = V((s*0.10, 1, -0.02)).normalized(); M = basis(ax, V((0, 0, 1)), V((s*0.114, 0.222, 1.495)))
        q.append(put(k.lathe("cone", [(0.146, -0.085), (0.137, -0.020), (0.129, 0.020), (0.127, 0.034)], (0, 0, 0), 'y', "rubber", 22, close=False), M))
        q.append(put(k.lathe("ring", [(0.1185, 0.040), (0.119, 0.050), (0.127, 0.052), (0.133, 0.044), (0.133, 0.028), (0.126, 0.022)], (0, 0, 0), 'y', "metal_worn", 22, close=False), M))
        q.append(put(k.lathe("glass", [(0.1215*sin(g), 0.1215*cos(g)) for g in (R(70), R(56), R(42), R(28), R(14), 0)], (0, 0, 0), 'y', "glass", 20, close=False), M))
    # voice cup, filter can (offset to the left like the old ones), outlet valve
    q.append(put(k.lathe("cup", [(0.092, -0.022), (0.082, 0.018), (0.062, 0.036), (0.040, 0.044), (0, 0.044)], (0, 0, 0), 'y', "rubber", 18, close=False), basis(V((0, 1, -0.10)), V((0, 0, 1)), V((0, 0.262, 1.276)))))
    C = basis(V((0, 1, -0.34)), V((0, 0, 1)), V((0, 0.298, 1.268))); r = 0.060
    q.append(put(k.lathe("can", [(0.036, 0.0), (0.040, 0.012), (r, 0.018), (r+0.004, 0.022), (r, 0.027), (r, 0.044), (r+0.004, 0.049), (r, 0.054), (r, 0.072), (r+0.004, 0.077), (r-0.002, 0.084), (0.026, 0.086), (0.024, 0.080), (0, 0.080)], (0, 0, 0), 'y', "polymer_green", 20, close=False), C))
    for i in range(6): g = 2*pi*i/6; q.append(put(bolt(0.006, 0.002, (0.038*cos(g), 0.084, 0.038*sin(g)), "black", 6), C))
    for s in (-1, 1):
        q.append(put(rod(0.024, 0.022, (0, 0, 0), 'y', "metal_dark", 12, 0.004), F(s*36, 1.272, 0.018))); q.append(put(bolt(0.012, 0.004, (0, 0.010, 0), "red" if s < 0 else "metal_worn", 8), F(s*36, 1.272, 0.018)))
        for z in (1.545, 1.440): q.append(put(slider(0.032), F(s*82, z+0.006, 0.006, roll=90)))
    q.append(strap([(74, 1.555, 0.006), (100, 1.590, 0.001), (140, 1.620, 0.001), (180, 1.626, 0.001), (220, 1.620, 0.001), (260, 1.590, 0.001), (286, 1.555, 0.006)], 0.028, 0.0050, "rubber", n=3)); q.append(strap([(76, 1.440, 0.008), (104, 1.450, 0.002), (142, 1.466, 0.001), (180, 1.472, 0.001), (218, 1.466, 0.001), (256, 1.450, 0.002), (284, 1.440, 0.008)], 0.028, 0.0050, "rubber", n=3))
    q.append(pad("nape", lambda u, v: 180+lerp(-11, 11, u)*(1-0.35*abs(2*v-1)), lambda u, v: lerp(1.450, 1.645, v), 0.0, 0.011, "rubber", 2, 3, e=0.008, back=False))
    finish("gasmask", q)

def scarf():
    """Shemagh: draped cowl up over the mouth, fringed bib on the chest, knot and tails behind."""
    k.reset(); q = []; n = 40
    # mesh rows follow the slanted folds, so every valley is a clean line
    turns, ph, st = 3.15, 0.45, 5; wob = lambda a: 1.10*sin(R(a+20))+0.50*sin(R(2*a+80)); zb = lambda a: 1.130+0.010*cos(R(a)); zt = lambda a: 1.296+0.044*cos(R(a))-0.006*sin(R(a))
    J = range(int((ph-1.6)/pi*st)-1, int((turns*pi+ph+1.6)/pi*st)+2); m = len(J); vs = []; fs = []; top = lambda a: P(a, zt(a), 0.031)
    for i in range(n):
        a = 360*i/n
        for x in J:
            x = x*pi/st; v = min(max((x-ph-wob(a))/(turns*pi), 0.0), 1.0); xx = v*turns*pi+ph+wob(a); rg = abs(sin(xx))**0.75
            o = curve([(0, 0.010), (0.12, 0.034), (0.45, 0.058), (0.80, 0.050), (1, 0.031)])(v)*(1+0.12*sin(R(a*2+30)))+0.032*(rg-0.55)*sin(pi*v)**0.5
            vs.append(P(a, lerp(zb(a), zt(a), v)+0.009*sin(R(3*a+50))*sin(pi*v), max(o, 0.006)))
    for i in range(n):
        for j in range(m-1): g = (i+1) % n; fs.append((i*m+j, i*m+j+1, g*m+j+1, g*m+j))
    o = raw("cowl", vs, fs, "canvas"); bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4); bm.to_mesh(o.data); bm.free(); q.append(o)
    vs = []; fs = []                                 # dark lining down to the skin
    for i in range(n):
        a = 360*i/n; e = 0.031*(1+0.12*sin(R(a*2+30))); vs += [P(a, zt(a)-0.003, e), P(a, zt(a)+0.004, e*0.62), P(a, zt(a)-0.010, 0.001)]
    for i in range(n):
        for j in range(2): g = (i+1) % n; fs.append((i*3+j, i*3+j+1, g*3+j+1, g*3+j))
    q.append(raw("lining", vs, fs, "gear_dark", (0, V((0, 0, 1)))))
    # bib with a darker border and fringe
    half = lambda v: lerp(5, 52, v**0.85); skew = lambda v: 7*(1-v); bz = lambda u, v: lerp(0.950, 1.190, v)+0.020*(1-v)*abs(2*u-1)
    q.append(pad("bib", lambda u, v: lerp(-half(v), half(v), u)+skew(v), bz, 0.024, 0.016, "canvas", 8, 4, e=0.010, cloth=0.014)); q.append(pad("bib2", lambda u, v: lerp(-half(v)*1.02, half(v)*1.02, u)+skew(v), lambda u, v: bz(u, v)-0.026*(1-0.8*v), 0.020, 0.010, "gear_dark", 6, 4, e=0.008, cloth=0.010))
    rnd = random.Random(3); L = 0.036; E = [(sd*(half(v)*1.02-0.5)+skew(v), bz(1, v)-0.026*(1-0.8*v)) for sd in (-1, 1) for v in (0.0, 0.13, 0.26, 0.39, 0.52, 0.65, 0.78)]+[(skew(0), bz(0.5, 0)-0.026)]
    for a, z in E: q.append(put(tab(0.0090, 0.005, L, "canvas", (0, 0, -L/2+0.005), (0, rnd.uniform(-14, 14), 0)), F(a, z, 0.020)))
    # knot: a wrap over two gathered lobes, tails below
    for dx, r_ in ((-0.030, 18), (0.030, -18)): q.append(put(k.ellipsoid("lobe", (0.036, 0.026, 0.030), (0, 0, 0), "canvas", 10, 7), F(168, 1.215, 0.060) @ T(dx, 0, 0, 0, r_, 0)))
    q.append(put(k.ellipsoid("wrap", (0.019, 0.034, 0.037), (0, 0, 0), "gear_dark", 10, 7), F(168, 1.213, 0.062)))
    for a, L, m, w in ((161, 0.250, "canvas", 8.5), (176, 0.200, "canvas", 7.5)): q.append(pad("tail", lambda u, v, a=a, w=w: a+(168-a)*v**2*0.7+lerp(-w, w, u)*(1.25-0.85*v), lambda u, v, L=L: 1.200-L*(1-v)+0.012*(2*u-1)*(1-v), 0.036, 0.013, m, 3, 4, e=0.008, cloth=0.014)); q.append(panel(a-w*1.2, a+w*1.2, 1.206-L, 1.226-L, 0.036, 0.0165, "gear_dark", nu=2, nv=1, e=0.005, back=False))
    finish("scarf", q, bend=True)

def moustache():
    """Handlebar of heroic size."""
    k.reset(); q = []
    for s in (-1, 1):
        for j, (dz, rr, ph) in enumerate(((0.0, 1.0, 0.0), (-0.010, 0.80, 0.8), (0.011, 0.72, -0.7))):
            path = [(0.002, 1.326+dz*0.6), (0.030, 1.330+dz), (0.066, 1.318+dz), (0.104, 1.302+dz*0.8), (0.140, 1.306+dz*0.5), (0.166, 1.334+dz*0.2), (0.168, 1.364), (0.150, 1.378), (0.138, 1.366)]
            rad = [0.012, 0.020, 0.022, 0.018, 0.013, 0.009, 0.0065, 0.0045, 0.0025]; pts = []; rs = []
            sp = spline(path, 3); rp = [max(v[0], 0.0015) for v in spline([(v,) for v in rad], 3)]
            for i, (x, z) in enumerate(sp): f = i/(len(sp)-1); pts.append(skin(s*x, z, 0.012+0.010*sin(pi*min(1, f*1.6)) + (0.006 if j == 0 else 0.0)+0.018*ss(0.55, 1.0, f))); rs.append(rp[i]*rr)
            q.append(k.pipe("hair", pts, rs, "wood_dark", 8))
    finish("moustache", q)

def cigar():
    """Clenched in the left corner of the mouth (+Y is forward)."""
    k.reset(); q = []; a = V((-0.040, 0.262, 1.288)); d = V((-0.34, 0.92, 0.14)).normalized(); M = basis(d, V((0, 0, 1)), a) @ Matrix.Scale(1.45, 4)
    q.append(put(k.lathe("body", [(0.008, -0.010), (0.0125, 0.004), (0.0145, 0.030), (0.0148, 0.090), (0.0140, 0.112)], (0, 0, 0), 'y', "leather", 14, close=True), M))
    q.append(put(k.lathe("band", [(0.0140, 0.026), (0.0160, 0.027), (0.0160, 0.046), (0.0140, 0.047)], (0, 0, 0), 'y', "red", 14, close=False), M)); q.append(put(k.lathe("gold", [(0.0150, 0.033), (0.0170, 0.034), (0.0170, 0.039), (0.0150, 0.040)], (0, 0, 0), 'y', "brass", 14, close=False), M))
    q.append(put(k.lathe("ember", [(0.0142, 0.110), (0.0146, 0.114), (0.0140, 0.119)], (0, 0, 0), 'y', "light_red", 14, close=False), M)); q.append(put(k.lathe("ash", [(0.0138, 0.117), (0.0142, 0.124), (0.0120, 0.136), (0.006, 0.141), (0, 0.142)], (0, 0, 0), 'y', "concrete", 12, close=False), M))
    for v in q[-1].data.vertices: v.co += V((noise.noise(v.co*160), noise.noise(v.co*160+V((5, 0, 0))), noise.noise(v.co*160+V((0, 5, 0)))))*0.0022
    finish("cigar", q, ao=0.03, extra=lambda root: [k.empty("smoke", M @ V((0, 0.143, 0)), parent=root).name])

# ================================================================== VESTS
def plate(ang, half, z0, z1, off, thick, material="gear", scoop=0.0, nu=10, nv=6, **kw):
    """Front/back armour panel. half = half-width in degrees, constant or a list [(v, deg), ...]; scoop = neck cut."""
    h = curve(half) if isinstance(half, list) else (lambda v: half); kw.setdefault("rc", 0.030); kw.setdefault("e", 0.014)
    return pad("plate", lambda u, v: ang+lerp(-h(v), h(v), u), lambda u, v: lerp(z0, z1-scoop*math.exp(-((u-0.5)/0.20)**2), v), off, thick, material, nu, nv, **kw)

def harness(z_end=1.080, z=1.150, a0=24, w=0.050, t=0.014, off=(0.038, 0.032, 0.022), material="gear", prof=SOFT, n=2, rear=None, stitch="gear_dark"):
    """Shoulder straps: from the front panel's top corners, over the arm roots, to the back panel.
    rear = (degrees off the spine, z, offset of the plate face): the strap then lies flat on the back plate and is stitched down."""
    m = lerp(z_end, z, 0.68); out = []; b0, zb, ob = rear or (a0, z_end, off[0])
    for s in (-1, 1):
        L = [(a0, z_end, off[0]), (a0+13, m, off[1]), (60, z, off[2]), (90, z+0.002, off[2]), (120, z, off[2])]
        if rear: L += [(lerp(120, 180-b0, 0.55), lerp(z, zb, 0.30)+0.010, max(off[2], ob*0.80)), (180-b0, zb, ob), (181-b0, zb-0.055, ob)]; W = [w]*5+[w*0.98, w*0.90, w*0.84]; K = [t]*5+[t*0.9, max(t*0.55, 0.009), 0.008]
        else: L += [(167-b0, m, off[1]), (180-b0, zb, ob)]; W = [w]*7; K = [t]*7
        G = [0.0]*len(L); G[1] = L[1][2]-0.008; G[5] = L[5][2]-0.008          # the padding fills the hollow between plate edge and collar
        out.append(strap([(s*a, h, o-x) for (a, h, o), x in zip(L, G)], W, [a+x for a, x in zip(K, G)], material, prof=prof, n=n, back=True))
        if rear and stitch: out.append(put(tab(w*0.94, 0.004, 0.020, stitch), F(s*(181-b0), zb-0.044, ob+0.008)))
    return out

def deltoid(s, off=(0.050, 0.176), z=(1.228, 1.056), half=(24, 30), thick=0.034, material="gear", trim="gear_dark", rows=(0.56,), tongue=0.13):
    """Upper-arm armour: a padded plate that leaves the collar, arches out over the arm root (z 1.05, r 0.068) and hangs down beside it.
    Gives heavy vests their square shoulders - the shape that tells them from a plate carrier at 50 m. tongue = how far the outer end tapers."""
    U = [0, 0.06, 0.35, 0.65, 0.94, 1]; W = [0, 0.36, 0.67, 0.90, 1]; nu, nv = len(U), len(W)
    def fn(u, v):
        x = 2*u-1; h = lerp(half[0], half[1], v)*(1-tongue*max(0.0, (v-0.62)/0.38)**2)
        return P(s*(90+x*h), lerp(z[0], z[1], (1-cos(R(84*v)))/(1-cos(R(84))))-0.022*x*x*(0.4+0.6*v), lerp(off[0], off[1], sin(R(80*v))/sin(R(80))))
    o = sheet("deltoid", fn, U, W, thick, material, ref=V((0, 0, 1))); vs = o.data.vertices; n = nu*nv
    for i in range(nu):
        for j in range(1, nv):
            if i in (0, nu-1) or j == nv-1: q = i*nv+j; vs[q].co = vs[q].co.lerp(vs[n+q].co, 0.55)          # soft edge
    ij = lambda v: divmod(v % n, nv); edge = lambda f: all(ij(v)[0] < 2 for v in f.vertices) or all(ij(v)[0] > nu-3 for v in f.vertices) or all(ij(v)[1] > nv-3 for v in f.vertices)
    out = [stripes(o, trim, edge)]
    for v in rows: out.append(k.ribbon("dw", [V(fn(u, v))+V((0, 0, 0.001)) for u in (0.07, 0.35, 0.65, 0.93)], 0.024, 0.006, trim, normal=[(V(fn(u+0.01, v))-V(fn(u-0.01, v))).cross(V(fn(u, v+0.01))-V(fn(u, v-0.01))).normalized()*s for u in (0.07, 0.35, 0.65, 0.93)]))
    return out

def bands(a0, a1, zs, off, w=0.036, t=0.009, material="gear", n=8):
    """Horizontal straps between two angles (skeletal cummerbund)."""
    return [strap([(lerp(a0, a1, i/n), z, off) for i in range(n+1)], w, t, material, sub=False) for z in zs]

def at(ob, ang, z, off, roll=0.0): return put(ob, F(ang, z, off, roll))

def tourniquet(L=0.120):
    """Rolled tourniquet with windlass, standing on z=0."""
    return grp([sbox(0.036, 0.020, L, "black", 0.008), put(rod(0.0045, L*0.72, (0, 0, 0), 'z', "polymer_black", 6, 0.001), T(0.004, 0.023, L*0.50)), tab(0.040, 0.004, 0.022, "white", (0, 0.0195, L*0.34)), tab(0.030, 0.006, 0.016, "orange", (0, 0.016, L*0.94))])

def shears(L=0.15):
    """Medical shears, handles up."""
    q = [tab(0.022, 0.008, L*0.55, "gear_dark", (0, 0, L*0.27))]
    for s in (-1, 1): q.append(put(ringloop(0.017, 0.007, "orange", 8, 4), T(s*0.017, 0.006, L*0.68, 0, 0, 0)))
    return grp(q)

def knife(L=0.20, handle="polymer_black", sheath="polymer_green"):
    """Sheathed bayonet, handle up, standing on z=0."""
    return grp([sbox(0.034, 0.016, L*0.58, sheath, 0.006, taper=1.0), cbox((0.046, 0.016, 0.010), (0, 0.009, L*0.60), "metal_dark", 0.002), cbox((0.026, 0.019, L*0.34), (0, 0.010, L*0.78), handle, 0.005), cbox((0.030, 0.021, 0.014), (0, 0.010, L*0.96), "metal_dark", 0.003), tab(0.040, 0.004, 0.016, "gear_dark", (0, 0.0165, L*0.40))])

def ptt(material="polymer_black"):
    return grp([slab(disc(0.017, 10), 0.014, material, 0.004), put(bolt(0.009, 0.004, (0, 0, 0), "metal_dark", 8), T(0, 0.013, 0))])

def zipper(ang, z0, z1, off, w=0.016):
    q = [strap([(ang, lerp(z0, z1, i/6), off) for i in range(7)], w, 0.003, "gear_dark", sub=False), strap([(ang, lerp(z0+0.004, z1-0.004, i/6), off+0.002) for i in range(7)], w*0.36, 0.003, "metal_worn", sub=False)]
    q.append(at(tab(0.007, 0.005, 0.026, "metal"), ang, z1-0.030, off+0.004)); return q

def radiopouch(material="gear", h=0.150, ant=0.24, bend=0.0, bag=0.095, rmat="polymer_black"):
    q = [sbox(0.080, 0.048, bag, material, 0.010, 0.002), put(radio(h, 0.066, 0.036, ant, rmat, bend), T(0, 0.006, 0.022)), put(tab(0.018, 0.004, h*0.72, "gear_dark"), T(0, 0.050, bag*0.62)), bolt(0.006, 0.004, (0, 0.053, bag*0.86), "metal_dark", 8)]
    return grp(q)

def frag_pouch(material="gear"):
    """Small round pouch with the grenade top looking out."""
    return grp([sbox(0.062, 0.050, 0.066, material, 0.018, 0.004, top=0.4), put(frag("polymer_green"), T(0, 0.027, 0.064)), tab(0.018, 0.004, 0.050, "gear_dark", (0, 0.053, 0.040))])

def vest_light():
    """Slick plate carrier: thin plates, skeletal cummerbund, one triple magazine shingle."""
    k.reset(); q = []; H = [(0, 35), (0.10, 38), (0.70, 38), (1, 25)]
    q.append(plate(0, H, 0.700, 1.118, 0.012, 0.030, scoop=0.016, trim="gear_dark")); q.append(plate(180, H, 0.700, 1.118, 0.012, 0.030, scoop=0.010, trim="gear_dark"))
    q += harness(1.080, 1.151, 22, 0.052, 0.013, (0.037, 0.023, 0.020), "gear_dark", rear=(24, 1.064, 0.040), stitch="black")
    for s in (-1, 1):
        q += bands(s*36, s*144, (0.735, 0.785, 0.835), 0.009, 0.038, 0.010, "gear"); q.append(strap([(s*88, 0.712, 0.010), (s*88, 0.785, 0.019), (s*88, 0.858, 0.010)], 0.030, 0.004, "gear_dark", n=2))
        q.append(at(buckle(0.036), s*45, 1.139, 0.033, roll=s*66)); q.append(at(buckle(0.034), s*42, 0.760, 0.019, roll=90)); q.append(at(buckle(0.034), s*42, 0.816, 0.019, roll=90))
    f = 0.040
    for a in (-12.6, 0, 12.6): q.append(at(magpouch(0.076, 0.036, 0.120, "gear", 0.052), a, 0.722, f))
    q.append(panel(-19.5, 19.5, 0.712, 0.742, f, 0.010, "gear_dark", nu=6, nv=1, e=0.006, back=False))
    q.append(panel(-20, 17, 0.940, 1.034, f, 0.014, "gear", nu=5, nv=1, e=0.008, back=False, rc=0.02)); q.append(panel(-17, 14, 0.974, 1.018, f+0.013, 0.003, "gear_dark", nu=4, nv=1, e=0.003, back=False)); q += [strap([(a, 1.026, f+0.0135) for a in (-18, -9, 0, 8, 15)], 0.007, 0.003, "metal_dark", sub=False)]
    q.append(panel(-9, 0, 0.985, 1.008, f+0.0155, 0.003, "paint_light", nu=2, nv=1, e=0.003, back=False))
    q.append(at(radiopouch("gear", 0.145, 0.235), -30.5, 0.770, f)); q.append(bcord([(-26, 0.950, 0.075), (-25, 1.000, 0.068), (-24, 1.040, 0.062), (-23, 1.064, 0.060)], 0.0042, "rubber", 5, 3)); q.append(at(ptt(), -23, 1.072, 0.048))
    q.append(at(grp([sbox(0.066, 0.028, 0.075, "gear", 0.008, 0.002, top=0.4)]+[put(mag(0.024, 0.016, 0.040), T(x, 0.015, 0.058)) for x in (-0.015, 0.015)]), 30, 0.722, f)); q.append(at(tourniquet(0.115), 29.5, 0.862, f))
    q += molle(lambda z: 180-33, lambda z: 180+33, (0.775, 0.827, 0.879, 0.931, 0.983), 0.041, "gear_dark", cell=0.052)
    q.append(strap([(168, 1.082, 0.040), (172, 1.110, 0.052), (180, 1.120, 0.056), (188, 1.110, 0.052), (192, 1.082, 0.040)], 0.026, 0.008, "gear_dark", n=2)); q.append(panel(170, 190, 1.022, 1.058, 0.040, 0.004, "gear_dark", nu=2, nv=1, e=0.003, back=False))
    finish("vest_light", q, bend=True, budget=7000)

def flapdrop(z): return max(0.0, b.radius(0.62)-b.radius(z))*0.92

def vest_heavy():
    """Full armour: thick wrap-around shell, stand-up collar, side plates, groin flap and a full load of pouches."""
    k.reset(); q = []; HF = [(0, 56), (0.12, 60), (0.66, 60), (0.86, 48), (1, 36)]
    q.append(plate(0, HF, 0.600, 1.122, 0.012, 0.056, scoop=0.018, nu=11, nv=8, e=0.020, trim="gear_dark")); q.append(plate(180, HF, 0.600, 1.140, 0.012, 0.050, scoop=0.0, nu=10, nv=8, e=0.020, trim="gear_dark"))
    for s in (-1, 1):
        q.append(panel(s*58, s*122, 0.650, 0.945, 0.010, 0.040, "gear", nu=4, nv=5, e=0.009, back=False)); q.append(panel(s*72, s*108, 0.690, 0.905, 0.046, 0.018, "gear", nu=3, nv=3, e=0.009, back=False, rc=0.04, trim="gear_dark")); q += molle(s*77, s*103, (0.765, 0.825), 0.062, "gear_dark", cell=0.050); q += deltoid(s)
    q += harness(1.075, 1.160, 34, 0.078, 0.028, (0.052, 0.026, 0.017), "gear", rear=(36, 1.080, 0.059))
    # collar
    cz = curve([(0, 1.205), (0.10, 1.238), (0.5, 1.272), (0.90, 1.238), (1, 1.205)]); ca = lambda u: lerp(30, 330, u)
    vs = []; fs = []; n = 20; C = ((1.140, 0.018), (1.140, 0.046), (None, 0.066, -0.010), (None, 0.060, 0.0), (None, 0.046, 0.0), (None, 0.030, -0.012), (1.150, 0.012)); m = len(C)
    for i in range(n+1):
        u = i/n; a = ca(u); zt = cz(u); vs += [P(a, c[0] if c[0] else zt+c[2], c[1]) for c in C]
    for i in range(n):
        for j in range(m-1): fs.append((i*m+j, i*m+j+1, (i+1)*m+j+1, (i+1)*m+j))
    fs += [tuple(reversed(range(m))), tuple(n*m+j for j in range(m))]; q.append(raw("collar", vs, fs, "gear", (1, N(30, 1.2))))
    for s in (-1, 1): q.append(strap([(s*32, 1.190, 0.066), (s*60, 1.205, 0.066), (s*90, 1.215, 0.066)], 0.022, 0.003, "gear_dark", n=2))
    # groin flap hangs straight
    gh = curve([(0, 12), (0.25, 17), (1, 21)])
    G = lambda u, v, o: (lambda z: P(lerp(-gh(v), gh(v), u), z, 0.036+flapdrop(z)+o))(lerp(0.405+0.022*(2*u-1)**2, 0.640, v)); q.append(sheet("groin", lambda u, v: G(u, v, 0.022), [0, 0.04, 0.2, 0.4, 0.6, 0.8, 0.96, 1], [0, 0.05, 0.3, 0.55, 0.8, 1], 0.026, "gear", ref=V((0, 1, 0))))
    for v in (0.24, 0.47, 0.70): q.append(k.ribbon("gm", [G(u, v, 0.022) for u in (0.08, 0.36, 0.64, 0.92)], 0.024, 0.008, "gear_dark", normal=[N(lerp(-gh(v), gh(v), u), 0.6) for u in (0.08, 0.36, 0.64, 0.92)]))
    f = 0.066; q += molle(-46, 46, (0.970, 1.025), f, "gear_dark", cell=0.070)
    for a in (-36.5, -12.3, 12.3, 36.5): q.append(at(pouch(0.106, 0.050, 0.170, "gear", 0.42, 0.014, 0.006, clip=True), a, 0.632, f-0.002))
    # chest: radio, admin panel with map window, grenades, shears
    q.append(at(radiopouch("gear", 0.150, 0.30), -38, 0.840, f)); q.append(bcord([(-33, 1.020, 0.098), (-30, 1.060, 0.092), (-26, 1.086, 0.080), (-22, 1.092, 0.076)], 0.0045, "rubber", 5, 3)); q.append(at(ptt(), -21, 1.080, 0.064))
    q.append(panel(-16, 12, 0.846, 0.968, f, 0.026, "gear", nu=4, nv=2, e=0.010, back=False, rc=0.02)); q.append(panel(-13, 9, 0.866, 0.930, f+0.025, 0.003, "gear_dark", nu=3, nv=1, e=0.003, back=False)); q.append(panel(-11, -2, 0.880, 0.912, f+0.0275, 0.003, "paint_light", nu=2, nv=1, e=0.003, back=False))
    for i, m_ in enumerate(("polymer_black", "green")): q.append(at(rod(0.0060, 0.050, (0, 0, 0), 'z', m_, 5, 0.001), 3+i*3.4, 0.978, f+0.013))
    q.append(at(frag_pouch(), 25, 0.835, f)); q.append(at(frag_pouch(), 37.5, 0.835, f)); q.append(at(shears(0.15), 31, 0.965, f+0.004)); q.append(at(tourniquet(0.120), -52, 0.905, f-0.004))
    # flank pouches
    q.append(at(pouch(0.120, 0.056, 0.180, "gear", 0.36, 0.016, 0.008, clip=True), 60, 0.640, f-0.012)); q.append(at(pouch(0.120, 0.050, 0.160, "gear_dark", 0.30, 0.016, 0.006), -60, 0.650, f-0.012)); q.append(at(tab(0.050, 0.004, 0.022, "red"), 60, 0.700, 0.118))
    # back: webbing, flat hydration carrier, drag handle
    q += molle(180-48, 180+48, (0.690, 0.742, 0.794, 0.846), 0.060, "gear_dark", cell=0.090); q.append(plate(180, 24, 0.870, 1.085, 0.058, 0.030, nu=5, nv=3, back=False, e=0.016, trim="gear_dark")); q.append(strap([(156, 0.985, 0.086), (168, 0.985, 0.0885), (180, 0.985, 0.0885), (192, 0.985, 0.0885), (204, 0.985, 0.086)], 0.028, 0.005, "gear_dark", n=2)); q.append(at(buckle(0.034), 180, 0.985, 0.092, roll=90))
    q.append(strap([(166, 1.108, 0.060), (171, 1.140, 0.078), (180, 1.150, 0.084), (189, 1.140, 0.078), (194, 1.108, 0.060)], 0.030, 0.010, "gear_dark", n=2))
    finish("vest_heavy", q, bend=True, budget=7000, ao=0.10)

def ak_pouch(w=0.090, d=0.052, h=0.175, material="gear", toggle=None):
    """Tall pouch for curved magazines with a long flap; wooden toggle or strap closure."""
    q = [sbox(w, d, h*0.95, material, 0.013, 0.006, name="akp")]; fh = h*0.40; o = sbox(w+0.007, d+0.010, fh, material, 0.014, 0.002); o.location.z = h-fh; q.append(o)
    if toggle:
        q.append(tab(0.012, 0.004, 0.060, "leather", (0, d+0.010, h-fh-0.004))); q.append(put(rod(0.0075, 0.036, (0, 0, 0), 'x', toggle, 6, 0.003), T(0, d+0.017, h-fh-0.022)))
    else: q.append(tab(0.026, 0.0045, fh*1.05, "gear_dark", (0, d+0.010, h-fh*0.95))); q.append(bolt(0.007, 0.004, (0, d+0.014, h-fh*1.25), "metal_dark", 8))
    return grp(q)

def vog(material="gear"):
    """One 40 mm launcher round in its loop, standing on z=0."""
    return grp([sbox(0.044, 0.040, 0.058, material, 0.018, top=0.3), put(k.lathe("g", [(0.0175, 0.0), (0.0175, 0.030), (0.012, 0.044), (0, 0.050)], (0, 0, 0), 'z', "polymer_green", 8, close=False), T(0, 0.021, 0.050)), put(k.lathe("gb", [(0.0182, 0.0), (0.0182, 0.008)], (0, 0, 0), 'z', "brass", 8, close=False), T(0, 0.021, 0.058))])

def shovel():
    """Sapper's shovel, blade up in a canvas case, handle hanging down. Origin at the case bottom."""
    blade = [(-0.072, 0.0), (0.072, 0.0), (0.078, 0.110), (0.060, 0.165), (0.0, 0.195), (-0.060, 0.165), (-0.078, 0.110)]
    return grp([slab(blade, 0.022, "gear_dark", 0.006), tab(0.150, 0.006, 0.022, "leather", (0, 0.020, 0.100)), tab(0.018, 0.005, 0.012, "brass", (0.030, 0.025, 0.100)), k.pipe("h", [(0, 0.012, 0.020), (0, 0.013, -0.060), (0, 0.012, -0.150), (0, 0.012, -0.240)], [0.013, 0.0125, 0.0125, 0.015], "wood_light", 8), rod(0.017, 0.022, (0, 0.012, -0.246), 'z', "wood_light", 8, 0.005)])

def vest_east():
    """Eastern assault armour: one round barrel of a vest, deep flapped pouches, launcher rounds on the chest, shovel behind."""
    k.reset(); q = []; HF = [(0, 62), (0.10, 68), (0.70, 68), (0.88, 52), (1, 40)]
    q.append(plate(0, HF, 0.625, 1.108, 0.012, 0.050, scoop=0.030, nu=13, nv=7, e=0.024, rc=0.05, trim="gear_dark", hfn=lambda u, v: 0.86+0.20*sin(pi*v)*sin(pi*u))); q.append(plate(180, HF, 0.625, 1.128, 0.012, 0.046, nu=13, nv=7, e=0.024, rc=0.05, trim="gear_dark", hfn=lambda u, v: 0.88+0.18*sin(pi*v)*sin(pi*u)))
    for s in (-1, 1):
        q.append(panel(s*62, s*118, 0.665, 0.935, 0.010, 0.060, "gear", nu=5, nv=4, e=0.016, back=False, hfn=lambda u, v: 0.80+0.26*sin(pi*v)*sin(pi*u))); q += bands(s*58, s*122, (0.735, 0.865), 0.066, 0.046, 0.009, "gear_dark", 5)      # barrel-shaped flanks
        q.append(at(buckle(0.042), s*72, 0.735, 0.074, roll=90)); q.append(at(buckle(0.042), s*72, 0.865, 0.074, roll=90))
    q += harness(1.070, 1.158, 37, 0.076, 0.032, (0.044, 0.026, 0.015), "gear", rear=(38, 1.068, 0.052))
    for s in (-1, 1): q += deltoid(s, (0.026, 0.164), (1.214, 1.036), (18, 23), 0.040, rows=(), tongue=0.42)          # soft shoulder flaps
    # soft rolled collar
    A = lin(48, 312, 22); cu = curve([(48, 1.176), (80, 1.194), (180, 1.222), (280, 1.194), (312, 1.176)]); q.append(flat("collar", [P(a, cu(a)-0.034, 0.012) for a in A], [N(a, 1.18) for a in A], 0.082, 0.032, "gear", ((-1, 0), (-1, 0.6), (-0.6, 1), (0.5, 1), (0.95, 0.75), (1, 0.3), (0.9, 0))))
    f = 0.062
    for a in (-22.5, 0, 22.5): q.append(at(ak_pouch(0.112, 0.056, 0.195, "gear"), a, 0.640, f-0.002))
    q.append(panel(-46, 46, 0.852, 0.890, f-0.002, 0.007, "gear_dark", nu=10, nv=1, e=0.005, back=False))
    for i in range(5): q.append(at(vog(), 6+i*8.0, 0.905, f+0.002))
    q.append(panel(2, 43, 0.920, 0.944, f+0.040, 0.004, "gear_dark", nu=5, nv=1, e=0.004, back=False))
    q.append(at(radiopouch("gear", 0.165, 0.27, bend=-0.025, bag=0.10, rmat="paint_dark"), -34, 0.880, f-0.002)); q.append(at(knife(0.215, "leather", "polymer_green"), -14.5, 0.895, f, roll=14)); q.append(bcord([(-30, 1.070, 0.096), (-25, 1.092, 0.088), (-20, 1.080, 0.078), (-17, 1.060, 0.072)], 0.0046, "rubber", 5, 3)); q.append(at(ptt("paint_dark"), -16.5, 1.052, f))
    for s in (-1, 1):
        for z in (0.655, 0.765): q.append(at(pouch(0.070, 0.050, 0.088, "gear", 0.45, 0.016, 0.004), s*47.5, z, f-0.006))
    hw = curve(HF); belly = lambda a, z: (lambda v: 0.012+0.046*(0.88+0.18*sin(pi*v)*max(0.0, cos(R(90*(a-180)/hw(v))))))((z-0.625)/0.503)
    q += molle(180-48, 180+48, (0.700, 0.752, 0.985, 1.037), belly, "gear_dark", cell=0.090); q.append(plate(180, 30, 0.785, 0.950, 0.056, 0.034, nu=5, nv=2, back=False, e=0.014)); q.append(strap([(150, 0.900, 0.088), (165, 0.900, 0.091), (180, 0.900, 0.091), (195, 0.900, 0.091), (210, 0.900, 0.088)], 0.030, 0.005, "gear_dark", n=2))
    q.append(strap([(168, 1.092, 0.056), (172, 1.122, 0.072), (180, 1.132, 0.078), (188, 1.122, 0.072), (192, 1.092, 0.056)], 0.030, 0.010, "gear_dark", n=2)); q.append(at(shovel(), 224, 0.690, 0.047))
    finish("vest_east", q, bend=True, budget=7000, ao=0.10)

def vest_chestrig():
    """Modern split-front rig on an H-harness: four open rifle pouches, utility pouches at the ends."""
    k.reset(); q = []; q.append(plate(0, 58, 0.735, 0.935, 0.010, 0.016, nu=11, nv=3, e=0.009, rc=0.03)); f = 0.024
    for a in (-22.2, -7.4, 7.4, 22.2): q.append(at(magpouch(0.084, 0.038, 0.130, "gear", 0.054, "metal_dark"), a, 0.742, f))
    q += molle(-29, 29, (0.768,), f+0.038, "gear_dark", h=0.022, cell=0.060); q.append(at(pouch(0.105, 0.052, 0.150, "gear", 0.36, 0.014, 0.008, clip=True), 41, 0.745, f-0.002)); q.append(at(radiopouch("gear", 0.150, 0.25), -38, 0.762, f)); q.append(at(pouch(0.062, 0.040, 0.092, "gear", 0.42, 0.012, 0.004), -52, 0.752, f-0.004)); q.append(at(tourniquet(0.110), 54.5, 0.775, f-0.004))
    # padded harness, yoke at the back, waist strap
    for s in (-1, 1):
        q.append(strap([(s*29, 0.925, 0.018), (s*30, 1.000, 0.005), (s*36, 1.078, 0.004), (s*46, 1.120, 0.006), (s*60, 1.146, 0.020), (s*90, 1.152, 0.021), (s*122, 1.146, 0.021), (s*145, 1.080, 0.008), (s*152, 0.980, 0.005), (s*154, 0.880, 0.005), (s*155, 0.800, 0.005)], [0.044, 0.050, 0.054, 0.054, 0.054, 0.054, 0.054, 0.050, 0.044, 0.034, 0.030], [0.010, 0.020, 0.023, 0.025, 0.017, 0.016, 0.016, 0.020, 0.014, 0.010, 0.009], "gear", prof=SOFT, n=2))
        q.append(at(buckle(0.034), s*29.5, 0.965, 0.029)); q.append(strap([(s*55, 0.800, 0.013), (s*64, 0.797, 0.005), (s*80, 0.795, 0.004), (s*110, 0.792, 0.004), (s*140, 0.790, 0.004), (s*178, 0.790, 0.004)], 0.034, 0.0075, "gear_dark", n=3)); q.append(at(slider(0.034), s*118, 0.792, 0.0095, roll=90))
        q.append(at(dring(0.036), s*33, 1.040, 0.027))
    for z in (1.010, 0.900): q.append(strap([(148, z, 0.012), (164, z, 0.011), (180, z, 0.011), (196, z, 0.011), (212, z, 0.012)], 0.030, 0.006, "gear_dark", n=2))
    q.append(at(buckle(0.040), 180, 0.790, 0.0095, roll=90))
    # admin flap with pens and a chemlight, press-to-talk
    q.append(panel(-13, 13, 0.948, 1.030, 0.018, 0.020, "gear", nu=4, nv=1, e=0.009, back=False, rc=0.02)); q.append(panel(-10, 10, 0.965, 1.008, 0.037, 0.003, "gear_dark", nu=3, nv=1, e=0.003, back=False)); q.append(strap([(-12, 0.950, 0.020), (-12.5, 0.920, 0.020)], 0.020, 0.004, "gear_dark", n=1)); q.append(strap([(12, 0.950, 0.020), (12.5, 0.920, 0.020)], 0.020, 0.004, "gear_dark", n=1))
    for i, m_ in enumerate(("green", "polymer_black")): q.append(at(rod(0.0062, 0.070, (0, 0, 0), 'z', m_, 6, 0.0015), 5+i*3.5, 1.026, 0.029))
    q.append(bcord([(-33, 0.945, 0.060), (-31, 1.000, 0.048), (-32, 1.050, 0.044)], 0.0042, "rubber", 5, 3)); q.append(at(ptt(), -32.5, 1.058, 0.036))
    finish("vest_chestrig", q, bend=True, budget=7000)

def vest_rig_east():
    """Lifchik: three big toggled magazine pouches, grenade pockets and flares at the sides, thin canvas straps."""
    k.reset(); q = []; q.append(plate(0, 62, 0.725, 0.915, 0.010, 0.012, "gear", nu=11, nv=3, e=0.008, rc=0.02)); f = 0.020
    for a in (-19.2, 0, 19.2): q.append(at(ak_pouch(0.102, 0.056, 0.200, "gear", toggle="wood_light"), a, 0.728, f))
    for s in (-1, 1):
        for i, a in enumerate((36.5, 48.5)): q.append(at(pouch(0.068, 0.048, 0.098, "gear", 0.42, 0.016, 0.006), s*a, 0.735, f-0.002))
        # canvas straps crossing at the back
        q.append(strap([(s*27, 0.905, 0.014), (s*28, 0.990, 0.006), (s*36, 1.066, 0.004), (s*60, 1.108, 0.004), (s*90, 1.114, 0.004), (s*120, 1.106, 0.004), (s*145, 1.066, 0.004), (s*166, 1.005, 0.004), (s*186, 0.930, 0.004+0.005*(s > 0)), (s*206, 0.850, 0.004+0.005*(s > 0)), (s*214, 0.800, 0.004)], 0.036, 0.0070, "canvas", n=2))
        q.append(at(grp([tab(0.044, 0.007, 0.006, "metal_worn", (0, 0, z)) for z in (-0.016, 0.016)]+[tab(0.006, 0.007, 0.036, "metal_worn", (x, 0, 0)) for x in (-0.020, 0.020)]), s*28, 0.965, 0.018)); q.append(strap([(s*59, 0.800, 0.013), (s*68, 0.798, 0.005), (s*90, 0.796, 0.004), (s*130, 0.793, 0.004), (s*178, 0.792, 0.004)], 0.032, 0.0070, "canvas", n=3))
    q.append(at(grp([tab(0.040, 0.007, 0.006, "metal_worn", (0, 0, z)) for z in (-0.019, 0.019)]+[tab(0.006, 0.007, 0.040, "metal_worn", (x, 0, 0)) for x in (-0.020, 0.0, 0.020)]), 180, 0.792, 0.0100))
    # upper grenade pockets on the right, signal flares on the left
    for a in (36.5, 48.5): q.append(at(frag_pouch(), a, 0.842, f-0.004))
    for i in range(4): q.append(at(grp([rod(0.0125, 0.130, (0, 0.013, 0.065), 'z', "metal_worn", 8), rod(0.0135, 0.020, (0, 0.013, 0.135), 'z', ("red", "green", "red", "white")[i], 8)]), -33.5-i*4.8, 0.835, f)); 
    q.append(panel(-52, -30, 0.866, 0.890, f+0.022, 0.005, "gear_dark", nu=4, nv=1, e=0.004, back=False)); q.append(at(knife(0.200, "wood_dark", "leather"), -57, 0.760, f-0.004, roll=-6))
    finish("vest_rig_east", q, bend=True, budget=7000)

def coil(p0, p1, turns=9, r=0.010, t=0.0032, sag=0.03, out=V((0, 1, 0)), material="black"):
    """Curly cord between two points."""
    n = turns*6; pts = []
    for i in range(n+1):
        f = i/n; c = p0.lerp(p1, f)+V((0, 0, -sag*4*f*(1-f)))+out*0.010; d = (p1-p0).normalized(); u = d.cross(out).normalized(); w = u.cross(d); g = 2*pi*i/6; pts.append(c+(u*cos(g)+w*sin(g))*r*min(1, 6*f+0.2, 6*(1-f)+0.2))
    return k.pipe("coil", pts, t, material, 4)

def vest_guard():
    """Prison officer's stab vest: plain black panels, zip, reflective tabs, radio with shoulder microphone, body camera."""
    k.reset(); q = []; H = [(0, 50), (0.10, 53), (0.68, 53), (0.87, 44), (1, 32)]
    q.append(plate(0, H, 0.665, 1.118, 0.012, 0.022, scoop=0.024, nu=12, nv=7)); q.append(plate(180, H, 0.665, 1.130, 0.012, 0.022, nu=12, nv=7)); q += harness(1.078, 1.152, 30, 0.062, 0.015, (0.030, 0.021, 0.019), "gear"); q += zipper(0, 0.680, 1.075, 0.034, 0.020)
    for s in (-1, 1):
        q += bands(s*50, s*130, (0.720, 0.800, 0.880), 0.010, 0.044, 0.009, "gear_dark", 6)
        for z in (0.720, 0.800, 0.880): q.append(at(tab(0.050, 0.004, 0.034, "gear"), s*62, z, 0.018))
    q.append(panel(8, 38, 0.985, 1.030, 0.033, 0.004, "white", nu=4, nv=1, e=0.003, back=False)); q.append(panel(152, 208, 0.940, 1.020, 0.033, 0.004, "white", nu=6, nv=1, e=0.003, back=False)); q += [strap([(lerp(a0, a1, i/6), 0.705, 0.034) for i in range(7)], 0.024, 0.003, "white", sub=False) for a0, a1 in ((-48, -5), (5, 48), (134, 226))]
    # pockets, pens, handcuffs, torch
    q.append(at(pouch(0.120, 0.024, 0.120, "gear", 0.34, 0.010, 0.004), 24, 0.745, 0.032)); q.append(at(pouch(0.120, 0.024, 0.120, "gear", 0.34, 0.010, 0.004), -24, 0.745, 0.032))
    q.append(at(sbox(0.080, 0.014, 0.095, "gear", 0.006, top=0.3), 25, 0.885, 0.033))
    for i, m_ in enumerate(("blue", "metal", "red")): q.append(at(rod(0.0050, 0.060, (0, 0, 0), 'z', m_, 6, 0.001), 20.5+i*4.0, 0.984, 0.042))
    # radio on the left breast, curly cord, speaker microphone clipped to the shoulder strap
    q.append(at(radiopouch("gear", 0.150, 0.17, bag=0.088), -35, 0.880, 0.032)); mc = F(-47, 1.128, 0.044, roll=14)
    q.append(put(grp([cbox((0.050, 0.026, 0.070), (0, 0.013, 0), "polymer_black", 0.006)]+[tab(0.034, 0.003, 0.004, "metal_dark", (0, 0.026, -0.012+i*0.008)) for i in range(4)]+[tab(0.014, 0.004, 0.008, "red", (0.012, 0.026, 0.026)), tab(0.010, 0.012, 0.050, "metal_dark", (0, -0.010, 0))]), mc)); q.append(coil(P(-37, 1.035, 0.062), P(-45, 1.092, 0.062), 5, 0.009, 0.0030, 0.050, N(-40, 1.05)))
    # body camera
    q.append(at(grp([cbox((0.054, 0.024, 0.074), (0, 0.012, 0), "polymer_black", 0.006), k.lathe("lens", [(0.017, 0.022), (0.017, 0.031), (0.012, 0.033)], (0, 0, 0.010), 'y', "metal_dark", 12, close=False), put(slab(disc(0.012, 10), 0.002, "eye_black", 0.001), T(0, 0.030, 0.010)), tab(0.009, 0.003, 0.009, "red", (0.015, 0.024, 0.028))]), 13.5, 1.075, 0.034)) 
    finish("vest_guard", q, bend=True, budget=7000)

def vest_crew():
    """Thin crewman vest: quilted panels, zip, chest holster, intercom box and rescue strap."""
    k.reset(); q = []; H = [(0, 56), (0.70, 56), (0.88, 45), (1, 33)]; m = 7
    rows = [0.5/m]+[x for i in range(1, m) for x in (i/m-0.010, i/m+0.010, (i+0.5)/m)]; quilt = lambda u, v: 0.62+0.46*abs(sin(pi*m*(v-0.024)/0.952))**0.65
    for a, z1, sc in ((0, 1.110, 0.022), (180, 1.120, 0.0)):
        o = plate(a, H, 0.700, z1, 0.009, 0.019, "gear", scoop=sc, nu=12, nv=rows, hfn=quilt, e=0.010, trim="gear_dark"); nr = len(rows)+5; q.append(stripes(o, "gear_dark", lambda f: f.index < 16*nr and f.index % nr in range(4, 4+3*(m-1), 3)))
    q += harness(1.070, 1.148, 31, 0.056, 0.010, (0.018, 0.017, 0.019), "gear"); q += zipper(0, 0.712, 1.072, 0.0245, 0.022)
    for s in (-1, 1): q += bands(s*52, s*128, (0.755, 0.860), 0.009, 0.036, 0.006, "gear_dark", 5); q.append(at(buckle(0.036), s*90, 0.755, 0.014, roll=90)); q.append(at(buckle(0.036), s*90, 0.860, 0.014, roll=90))
    q.append(at(pouch(0.115, 0.026, 0.125, "gear", 0.36, 0.012, 0.004), 26, 0.760, 0.022)); q.append(at(pouch(0.115, 0.026, 0.125, "gear", 0.36, 0.012, 0.004), -26, 0.760, 0.022))
    # pistol across the left breast (grip towards the right hand)
    M = F(-25, 0.985, 0.022, roll=62); q.append(put(grp([sbox(0.060, 0.034, 0.135, "leather", 0.010, 0.002), wrap(0.060, 0.034, 0.135, 0.100, 0.018, 0.0035, r=0.010, bulge=0.002), bolt(0.006, 0.004, (0.018, 0.036, 0.100), "brass", 8)]), M @ T(0, 0, -0.075))); q.append(put(grp([cbox((0.030, 0.024, 0.040), (0, 0.017, 0.012), "metal_dark", 0.004), cbox((0.044, 0.024, 0.088), (-0.030, 0.017, 0.032), "polymer_black", 0.006, rot=(0, -62, 0))]), M @ T(0, 0, 0.062)))
    # intercom box with leads
    q.append(at(grp([cbox((0.074, 0.032, 0.062), (0, 0.016, 0), "paint_dark", 0.005), rod(0.011, 0.014, (-0.018, 0.036, 0.008), 'y', "metal_dark", 8), rod(0.011, 0.014, (0.018, 0.036, 0.008), 'y', "metal_dark", 8), tab(0.030, 0.003, 0.010, "red", (0, 0.032, -0.018)), rod(0.010, 0.020, (0.020, 0.016, 0.040), 'z', "metal_worn", 8)]), 25, 0.965, 0.024))
    q.append(bcord([(29, 1.015, 0.042), (34, 1.060, 0.042), (44, 1.110, 0.044), (60, 1.142, 0.040), (84, 1.170, 0.034)], 0.0052, "rubber", 5, 3)); q.append(strap([(150, 1.080, 0.028), (164, 1.112, 0.044), (180, 1.120, 0.050), (196, 1.112, 0.044), (210, 1.080, 0.028)], 0.034, 0.008, "orange", n=2)); q.append(panel(160, 200, 0.965, 1.030, 0.024, 0.004, "gear_dark", nu=4, nv=1, e=0.003, back=False))
    finish("vest_crew", q, bend=True, budget=7000)

def jailkey(L=0.07, material="brass"):
    """Old-fashioned key hanging down from its bow (top of the bow at the origin)."""
    return grp([put(ringloop(0.0125, 0.006, material, 8, 4), T(0, 0, -0.012)), rod(0.0042, L, (0, 0, -0.024-L/2), 'z', material, 6, 0.001)]+[cbox((0.017, 0.005, 0.008), (0.010, 0, -0.024-L+0.008+j*0.014), material, 0.001) for j in range(2)])

def belt_guard():
    """Duty belt: holster, baton, a comedy bunch of keys, cuffs, torch."""
    k.reset(); q = []; A = [360*i/40 for i in range(40)]; vs = []; fs = []; pr = ((-0.033, 0.010), (-0.033, 0.029), (-0.026, 0.033), (0.026, 0.033), (0.033, 0.029), (0.033, 0.010)); m = len(pr); zc = 0.592
    for a in A: vs += [P(a, zc+dz, o) for dz, o in pr]
    for i in range(40):
        for j in range(m-1): g = (i+1) % 40; fs.append((i*m+j, i*m+j+1, g*m+j+1, g*m+j))
    q.append(raw("belt", vs, fs, "leather", (2, V((0, 1, 0)))))
    q.append(at(grp([slab([(-0.046, -0.038), (0.046, -0.038), (0.050, 0), (0.046, 0.038), (-0.046, 0.038), (-0.050, 0)], 0.010, "metal", 0.004), put(slab([(-0.030, -0.022), (0.030, -0.022), (0.030, 0.022), (-0.030, 0.022)], 0.004, "metal_dark", 0.002), T(0, 0.009)), tab(0.008, 0.006, 0.050, "metal", (0.012, 0.011, 0))]), 0, zc, 0.032))
    for a in (-24, 24, 52, -52, 128, -128, 160, -160): q.append(at(tab(0.022, 0.005, 0.076, "black"), a, zc, 0.031))
    # holster (right hip): hangs straight, pistol grip out of the top
    V0 = lambda a, z, o: basis(V((sin(R(a)), cos(R(a)), 0)), V((0, 0, 1)), P(a, zc, 0)+V((sin(R(a)), cos(R(a)), 0))*o+V((0, 0, z)))
    H = V0(82, 0, 0.034); q.append(put(grp([sbox(0.074, 0.046, 0.150, "leather", 0.014, 0.003, taper=1.12), wrap(0.074, 0.046, 0.150, 0.118, 0.020, 0.0040, "black", r=0.014, bulge=0.003, taper=1.12), tab(0.040, 0.012, 0.120, "leather", (0, -0.006, 0.140)), bolt(0.007, 0.004, (0.022, 0.052, 0.118), "brass", 8)]), H @ T(0, 0, -0.150, 0, 0, 0))); q.append(put(grp([cbox((0.074, 0.030, 0.034), (-0.004, 0.024, 0.010), "metal_dark", 0.004), cbox((0.046, 0.030, 0.092), (-0.040, 0.024, 0.040), "polymer_black", 0.007, rot=(0, -20, 0)), cbox((0.052, 0.033, 0.014), (-0.056, 0.024, 0.086), "polymer_black", 0.004, rot=(0, -20, 0))]), H))
    # baton on the left in a ring, long enough to trip over
    B = V0(-80, 0, 0.040); q.append(put(grp([ringloop(0.026, 0.009, "metal_dark", 12, 5)]), B @ T(0, 0.022, -0.052, 90))); q.append(put(tab(0.034, 0.010, 0.070, "leather"), B @ T(0, -0.008, -0.020))); q.append(put(k.lathe("baton", [(0, -0.300), (0.015, -0.296), (0.019, -0.280), (0.019, -0.060), (0.017, -0.052), (0.021, -0.046), (0.026, -0.040), (0.017, -0.034), (0.018, 0.070), (0.021, 0.084), (0.016, 0.094), (0, 0.095)], (0, 0, 0), 'z', "black", 10, close=False), B @ T(0, 0.022, 0)))
    for i in range(4): q.append(put(k.lathe("grip", [(0.0185, 0), (0.0205, 0.004), (0.0185, 0.008)], (0, 0, 0), 'z', "rubber", 10, close=False), B @ T(0, 0.022, -0.018+i*0.020)))
    # keys on a big ring (left front)
    K = V0(-33, 0, 0.036); q.append(put(tab(0.026, 0.008, 0.060, "leather"), K @ T(0, -0.006, -0.026))); q.append(put(ringloop(0.036, 0.006, "metal", 14, 5), K @ T(0, 0.012, -0.080)))
    for i, (g, L, m_) in enumerate(((-62, 0.060, "brass"), (-34, 0.074, "metal"), (-8, 0.066, "brass"), (20, 0.078, "metal_worn"), (48, 0.058, "metal"))): x, z = 0.036*sin(R(g)), -0.036*cos(R(g)); q.append(put(jailkey(L, m_), K @ T(x, 0.012+0.007*(i % 3), -0.080+z, 0, g*-0.30, 30*(i % 2))))
    # handcuffs, pouch and torch on the right front and behind
    C = V0(34, 0, 0.033); q.append(put(pouch(0.080, 0.028, 0.082, "leather", 0.45, 0.012, 0.004, trim="black"), C @ T(0, 0, -0.046)))
    U = V0(150, 0, 0.034)
    for s in (-1, 1): q.append(put(ringloop(0.030, 0.008, "chrome", 12, 5), U @ T(s*0.022, 0.010+0.008*s, -0.062, 0, 0, s*16)))
    q.append(put(tab(0.040, 0.012, 0.016, "chrome"), U @ T(0, 0.004, -0.030))); q.append(put(tab(0.024, 0.008, 0.060, "leather"), U @ T(0, -0.004, -0.008)))
    L_ = V0(-150, 0, 0.034); q.append(put(grp([sbox(0.050, 0.040, 0.070, "leather", 0.014, top=0.3), rod(0.0155, 0.130, (0, 0.020, 0.050), 'z', "polymer_black", 10), rod(0.021, 0.030, (0, 0.020, 0.122), 'z', "metal_dark", 10, 0.003), put(slab(disc(0.016, 10), 0.002, "white", 0.001), T(0, 0.020, 0.1365, 90))]), L_ @ T(0, 0, -0.062)))
    finish("belt_guard", q, bend=True, budget=7000, ao=0.07)

# ================================================================== PACKS
class Sack:
    """Soft bag on the blob's back: hugs the body inside, rounded box outside.
    w, d = half width and depth behind the spine, constants or curves over the height 0..1; n = squareness."""
    def __init__(self, z0, z1, w, d, n=4.2, r=0.034, gap=0.008, puff=0.012, m=14, cloth=0.004, ref=None):
        f = lambda c: curve(c) if isinstance(c, list) else (lambda v: c)
        self.z0, self.z1, self.fw, self.fd, self.n, self.r, self.gap, self.puff, self.cloth = z0, z1, f(w), f(d), n, r, gap, puff, cloth
        zm = (z0+z1)/2; self.ref = self.yb(0, zm) if ref is None else ref; K = [pi*i/240 for i in range(241)]; pts = [self.xy(x, zm) for x in K]; L = [0.0]; pd = None
        for i in range(1, 241):
            dv = pts[i]-pts[i-1]; turn = pd.angle(dv, 0.0) if pd and dv.length > 1e-7 else 0.0; L.append(L[-1]+dv.length+0.05*turn); pd = dv if dv.length > 1e-7 else pd
        self.cols = [float(np.interp(L[-1]*i/m, L, K)) for i in range(m+1)]
    def yb(self, x, z): r = b.radius(z); return D*math.sqrt(max(r*r-x*x, 4e-4))+self.gap
    def v(self, z): return min(max((z-self.z0)/(self.z1-self.z0), 0.0), 1.0)
    def xy(self, ph, z, ins=0.0):
        v = self.v(z); c = cos(ph); x = (self.fw(v)-ins)*math.copysign(abs(c)**(2/self.n), c); y0 = self.yb(x, z); Y = max(self.ref+self.fd(v)-ins, y0+0.004)
        return V((x, -(y0+(Y-y0)*abs(sin(ph))**(2/self.n)), z))
    def nrm(self, ph, z):
        ph = min(max(ph, 0.05), pi-0.05); z = min(max(z, self.z0+0.012), self.z1-0.012); n = (self.xy(ph+0.02, z)-self.xy(ph-0.02, z)).cross(self.xy(ph, z+0.01)-self.xy(ph, z-0.01)).normalized()
        return n if n.dot(V((cos(ph), -sin(ph), 0))) > 0 else -n
    def pt(self, ph, z, o=0.0): return self.xy(ph, z)+self.nrm(ph, z)*o
    def px(self, x, z): t = max(-1.0, min(1.0, x/self.fw(self.v(z)))); return math.acos(math.copysign(abs(t)**(self.n/2), t))
    def ps(self, s, q): a = math.asin(min(1.0, q)**(self.n/2)); return a if s > 0 else pi-a
    def F(self, ph, z, o=0.0, roll=0.0, h=0.10):
        """Upright frame for something h tall that starts at height z."""
        zm = min(max(z+h/2, self.z0+self.r), self.z1-self.r) if h else z; n = self.nrm(ph, zm); n = V((n.x, n.y, 0)).normalized(); c = self.pt(ph, zm); return basis(n, V((0, 0, 1)), V((c.x, c.y, z))+n*o) @ Euler((0, R(roll), 0)).to_matrix().to_4x4()
    def face(self, ob, x, z, o=0.0, roll=0.0, h=0.10): return put(ob, self.F(self.px(x, z), z, o, roll, h))
    def side(self, ob, s, q, z, o=0.0, roll=0.0, h=0.10): return put(ob, self.F(self.ps(s, q), z, o, roll, h))
    def piping(self, ph=0.42, material="gear_dark", w=0.007, t=0.008):
        """Cord sewn round the outer face."""
        z0, z1 = self.z0+self.r*0.9, self.z1-self.r*0.7; n = max(3, round((z1-z0)/0.07)); C = [c for c in self.cols if ph+0.12 < c < pi-ph-0.12]
        L = [(ph, z) for z in lin(z0, z1, n)]+[(c, z1) for c in C]+[(pi-ph, z) for z in lin(z1, z0, n)]+[(c, z0) for c in reversed(C)]; return tubeloop("pipe", [self.pt(c, z, 0.001) for c, z in L], [self.nrm(c, z) for c, z in L], w, t, material, 4)
    def shell(self, material="gear", base=None, step=0.066, name="sack"):
        r, z0, z1 = self.r, self.z0, self.z1; k_ = max(1, math.ceil((z1-z0-2*r)/step)); m = len(self.cols); vs = []; fs = []
        rows = [(z0, r), (z0+r*0.30, r*0.30), (z0+r, 0.0)]+[(z0+r+(z1-z0-2*r)*i/k_, 0.0) for i in range(1, k_)]+[(z1-r, 0.0), (z1-r*0.30, r*0.30), (z1, r)]; n = len(rows)
        for z, ins in rows:
            for ph in self.cols: p = self.xy(ph, z, ins); vs.append(p+self.nrm(ph, z)*(fold(p, self.cloth, 8.0) if self.cloth and ins == 0 and 0.1 < ph < pi-0.1 else 0.0))
        for j in range(n-1):
            for i in range(m-1): fs.append((j*m+i, (j+1)*m+i, (j+1)*m+i+1, j*m+i+1))
        for j, up in ((0, -1), (n-1, 1)):                    # soft top and bottom
            z, ins = rows[j]; a = len(vs)
            for i, ph in enumerate(self.cols):
                p = vs[j*m+i]; q_ = V((p.x, -self.yb(p.x, z)+0.004, z)); vs += [p.lerp(q_, 0.45)+V((0, 0, up*self.puff*(abs(sin(ph))**0.5))), q_+V((0, 0, up*self.puff*0.5*abs(sin(ph))**0.5))]
            for i in range(m-1):
                f1, f2 = (j*m+i, j*m+i+1, a+2*i+2, a+2*i), (a+2*i, a+2*i+2, a+2*i+3, a+2*i+1); fs += [f1, f2] if up < 0 else [tuple(reversed(f1)), tuple(reversed(f2))]
        a = len(vs); X = lin(-0.92, 0.92, 4); Z = lin(z0+0.010, z1-0.010, max(2, round((z1-z0)/0.12)))
        for z in Z: vs += [V((x*self.fw(self.v(z)), -self.yb(x*self.fw(self.v(z)), z), z)) for x in X]
        for j in range(len(Z)-1):
            for i in range(4): fs.append((a+j*5+i+1, a+j*5+i, a+(j+1)*5+i, a+(j+1)*5+i+1))
        o = raw(name, vs, fs, material, ((n//2)*(m-1)+m//2, V((0, -1, 0))))
        if base: nq = (n-1)*(m-1); stripes(o, base, lambda f: f.index < 3*(m-1) or nq <= f.index < nq+2*(m-1))
        return o
    def web(self, z, p0, p1, w=0.026, t=0.004, material="gear_dark", o=0.0, dz=None):
        """Horizontal strap round the bag between two section angles; dz(f) shifts its height along the way."""
        L = [p0]+[c for c in self.cols if p0+0.06 < c < p1-0.06]+[p1]; zz = lambda c: z+(dz((c-p0)/(p1-p0)) if dz else 0.0); return flat("web", [self.pt(c, zz(c), o) for c in L], [self.nrm(c, zz(c)) for c in L], w, t, material)
    def vert(self, x, z0, z1, w=0.026, t=0.004, material="gear_dark", o=0.0, over=False):
        """Vertical strap down the outer face; over=True carries on across the top to the blob's back."""
        n = max(2, round((z1-z0)/0.066)); L = [(self.pt(self.px(x, z), z, o), self.nrm(self.px(x, z), z)) for z in lin(z0, z1, n)]
        if over:
            z, r = self.z1, self.r; ph = self.px(x, z-r); p1, p2 = self.xy(ph, z-r*0.30, r*0.30), self.xy(ph, z, r); q_ = V((x, -self.yb(x, z)+0.004, z)); p3 = p2.lerp(q_, 0.45)+V((0, 0, self.puff*abs(sin(ph))**0.5)); p4 = q_+V((0, 0, self.puff*0.5)); L = [l for l in L if l[0].z <= z-r+0.004]
            for c, nn in ((p1, (0, -0.8, 0.6)), (p2, (0, -0.35, 0.9)), (p3, (0, 0, 1)), (p4, (0, 0, 1))): nn = V(nn).normalized(); L.append((V((x, c.y, c.z))+nn*(o+0.001), nn))
        return flat("vert", [q[0] for q in L], [q[1] for q in L], w, t, material)
    def rows(self, zs, x0, x1, cell=0.045, o=0.0, material="gear_dark", h=0.024, t=0.004):
        """Webbing rows on the outer face."""
        out = []
        for z in zs:
            n = max(1, round((x1-x0)/cell)); vs = []; fs = []
            for i in range(2*n+1):
                ph = self.px(lerp(x0, x1, i/(2*n)), z); g = o+(t*1.9 if i % 2 else t*0.5 if 0 < i < 2*n else -0.001); vs += [self.pt(ph, z-h/2, g), self.pt(ph, z+h/2, g), self.pt(ph, z+h/2, o-0.002)]
            for i in range(2*n):
                for q in range(2): fs.append((i*3+q, i*3+q+1, i*3+q+4, i*3+q+3))
            out.append(raw("molle", vs, fs, material, (0, V((0, -1, 0)))))
        return out
    def zip(self, z, drop=0.05, p0=0.35, p1=None):
        """Curved zip over the top of the face with a puller."""
        p1 = pi-p0 if p1 is None else p1; dz = lambda f: -drop*abs(2*f-1)**3; return [self.web(z, p0, p1, 0.016, 0.0025, "gear_dark", 0.0035, dz), self.web(z, p0, p1, 0.006, 0.0025, "metal_worn", 0.0055, dz), self.face(tab(0.008, 0.005, 0.030, "gear_dark", (0, 0, -0.014)), 0.050, z-0.002, 0.007, 12, h=0)]

def yoke(S, w=0.058, t=0.024, z=1.172, end=0.885, low=None, material="gear", web="gear_dark", chest=0.985, sa=33, line=True):
    """Shoulder straps: out of the pack's top, over the arms, down the chest and back under the arms to the pack's bottom."""
    q = []; low = S.z0+0.060 if low is None else low; ae = 180-math.degrees(math.asin(min(0.95, max(0.02, S.fw(0.1)-0.025)/b.radius(low)))); zm = lerp(z-0.105, end, 0.5)
    for s in (-1, 1):
        L = [(160, z-0.040, 0.010), (146, z-0.012, 0.014), (120, z, 0.019), (90, z+0.004, 0.019), (62, z, 0.019), (47, z-0.036, 0.014), (sa+4, z-0.105, 0.012), (sa, zm, 0.012), (sa, end, 0.012)]
        G = (0, 0, 0, 0, 0, 0.008, 0.008, 0.008, 0.008); H = (0.7, 1, 1, 1, 1, 1, 0.95, 0.85, 0.45)          # G = how far the padding reaches in below the collar
        q.append(strap([(s*a, h, o-g) for (a, h, o), g in zip(L, G)], [w*0.9, w, w, w, w, w, w, w*0.95, w*0.72], [t*x+g for x, g in zip(H, G)], material, prof=SOFT, n=2, back=True))
        if line: q.append(strap([(s*a, h, o+t*0.98) for a, h, o in L[3:8]], 0.022, 0.003, web, n=2))
        q.append(strap([(s*sa, end+0.030, 0.012+t*0.62), (s*sa, end-0.005, 0.012+t*0.45), (s*(sa+2), end-0.060, 0.008), (s*(sa+12), lerp(end, low, 0.55), 0.004), (s*62, lerp(end, low, 0.80), 0.004), (s*92, lerp(end, low, 0.93), 0.004), (s*122, low, 0.004), (s*(ae+4), low, 0.005)], 0.024, [0.0045, 0.0045, 0.0055, 0.0065, 0.0065, 0.0065, 0.0065, 0.0065], web, n=3)); q.append(at(slider(0.026), s*sa, end-0.012, 0.012+t*0.50))
    if chest: q.append(strap([(-sa+2, chest, 0.012+t*0.98), (-sa*0.62, chest, 0.022), (0, chest-0.004, 0.016), (sa*0.62, chest, 0.022), (sa-2, chest, 0.012+t*0.98)], 0.018, 0.004, web, n=3)); q.append(at(buckle(0.026), 0, chest-0.004, 0.018, roll=90))
    return q

def lrows(w, zs, y, cell=0.042, h=0.022, t=0.004, material="gear_dark"):
    """Webbing rows in local bag coordinates (x across, y outward)."""
    out = []
    for z in zs:
        n = max(1, round(w/cell)); vs = []; fs = []
        for i in range(2*n+1): x = lerp(-w/2, w/2, i/(2*n)); g = y+(t*1.9 if i % 2 else t*0.5 if 0 < i < 2*n else -0.001); vs += [(x, g, z-h/2), (x, g, z+h/2), (x, y-0.002, z+h/2)]
        for i in range(2*n):
            for q in range(2): fs.append((i*3+q, i*3+q+1, i*3+q+4, i*3+q+3))
        out.append(raw("molle", vs, fs, material, (0, V((0, 1, 0)))))
    return out

def lzip(w, h, y, z, r=0.03):
    """Zip round the top of a pocket (local)."""
    pts = [(-w/2, y, z-h), (-w/2, y, z-r), (-w/2+r*0.3, y, z-r*0.3), (-w/2+r, y, z), (w/2-r, y, z), (w/2-r*0.3, y, z-r*0.3), (w/2, y, z-r), (w/2, y, z-h)]; N1 = [V((0, 1, 0))]*8
    return [flat("zip", [V(q) for q in pts], N1, 0.012, 0.003, "gear_dark"), flat("zip", [V(q)+V((0, 0.0025, 0)) for q in pts], N1, 0.0045, 0.0025, "metal_worn"), tab(0.007, 0.005, 0.026, "gear_dark", (w*0.22, y+0.004, z-0.014), (0, 10, 0))]

def grab(S, x=0.045, w=0.026, h=0.030, material="gear_dark"):
    """Carry loop on top of the bag."""
    z = S.z1+S.puff*0.4; y = -S.yb(0, S.z1)-0.030; return flat("grab", [V((-x, y, z-0.004)), V((-x*0.8, y, z+h*0.7)), V((-x*0.3, y, z+h)), V((x*0.3, y, z+h)), V((x*0.8, y, z+h*0.7)), V((x, y, z-0.004))], [V((-1, 0, 0.1)), V((-0.8, 0, 0.6)), V((-0.2, 0, 1)), V((0.2, 0, 1)), V((0.8, 0, 0.6)), V((1, 0, 0.1))], w, 0.007, material, back=True)

def tube_hose(S, s=1, t=0.024, material="black", valve="blue"):
    """Drinking tube from the bag along the shoulder strap to the chest."""
    y = -S.yb(0, S.z1); o = 0.019+t+0.007; pts = [V((s*0.070, y-0.050, S.z1-0.010)), V((s*0.095, y-0.040, S.z1+0.030)), P(s*147, max(1.188, S.z1+0.028), 0.030), P(s*122, 1.186, o), P(s*90, 1.186, o), P(s*62, 1.182, o), P(s*47, 1.144, o-0.004), P(s*38, 1.074, o-0.006), P(s*35, 1.020, o-0.006)]
    return [cord(pts, 0.0062, material, 6, 2), put(rod(0.0095, 0.034, (0, 0, 0), 'z', valve, 7, 0.002), F(s*34.5, 1.006, o-0.006))]

def bottle(r=0.034, h=0.200, material="polymer_green", cap="black"):
    """Water bottle standing on z=0 (axis at y = r)."""
    return grp([k.lathe("b", [(r*0.86, 0.0), (r, r*0.18), (r, h*0.72), (r*0.72, h*0.84), (r*0.50, h*0.88)], (0, r, 0), 'z', material, 10), rod(r*0.60, h*0.13, (0, r, h*0.93), 'z', cap, 8, 0.002)])

def pack_small():
    """Slim daypack with one pocket, bungee cord and drinking tube."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.735, 1.110, [(0, 0.120), (0.15, 0.140), (0.75, 0.134), (1, 0.105)], [(0, 0.080), (0.2, 0.102), (0.7, 0.092), (1, 0.055)], n=3.4, r=0.036, m=12); q = [S.shell("gear", "gear_dark"), S.piping()]; q += yoke(S, 0.050, 0.018, low=0.790)
    q += S.zip(1.030, 0.120, 0.42); q.append(S.face(grp([sbox(0.190, 0.034, 0.140, "gear", 0.016, 0.006)]+lzip(0.166, 0.060, 0.036, 0.122)), 0, 0.752, -0.006))
    q += S.rows((0.930, 0.975), -0.088, 0.088, 0.044)
    zz = [(-0.070, 0.775), (0.070, 0.815), (-0.070, 0.855), (0.070, 0.775), (-0.070, 0.815), (0.070, 0.855)]; q.append(k.pipe("bungee", [S.F(S.px(x, z), z, 0.037, 0, 0) @ V((0, 0, 0)) for x, z in zz], 0.0034, "black", 5)); q += [S.face(bolt(0.007, 0.007, (0, 0, 0), "metal_dark", 7), x, z, 0.031, h=0) for x, z in zz]
    for s in (-1, 1): q.append(S.web(0.800, S.ps(s, 0.12) if s > 0 else S.px(-0.100, 0.8), S.px(0.100, 0.8) if s > 0 else S.ps(s, 0.12), 0.022)); q.append(S.side(buckle(0.026), s, 0.55, 0.800, 0.003, roll=90))
    q.append(grab(S)); q += tube_hose(S, 1, 0.018); q.append(S.face(rod(0.0072, 0.090, (0, 0.006, 0), 'z', "green", 6), -0.104, 0.950, 0.0, 8, h=0))
    finish("pack_small", q, bend=True, budget=6000)

def pack_assault():
    """Three-day assault pack: two stacked pockets, webbing, compression straps, bottle, rolled poncho."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.660, 1.170, [(0, 0.146), (0.12, 0.166), (0.75, 0.160), (1, 0.120)], [(0, 0.100), (0.15, 0.128), (0.65, 0.124), (1, 0.070)], n=4.0, r=0.040); q = [S.shell("gear", "gear_dark"), S.piping()]; q += yoke(S)
    q += S.zip(1.100, 0.110, 0.35); q.append(S.face(grp([sbox(0.262, 0.056, 0.232, "gear", 0.020, 0.008)]+lrows(0.210, (0.052, 0.094, 0.136), 0.062)+lzip(0.222, 0.050, 0.059, 0.206)), 0, 0.682, -0.008))
    q.append(S.face(grp([sbox(0.196, 0.036, 0.118, "gear", 0.014, 0.004), tab(0.140, 0.003, 0.052, "gear_dark", (0, 0.038, 0.062)), tab(0.070, 0.003, 0.030, "paint_light", (0.022, 0.0405, 0.062))]+lzip(0.172, 0.030, 0.0375, 0.106, 0.018)), 0, 0.928, -0.004))
    for s in (-1, 1):
        for z in (0.785, 0.985): a, c = S.ps(s, 0.10), S.px(s*0.128, z); q.append(S.web(z, min(a, c), max(a, c), 0.026)); q.append(S.side(buckle(0.030), s, 0.62, z, 0.003, roll=90))
    # bottle pocket on the right, tourniquet and light stick on the left
    q.append(S.side(grp([sbox(0.090, 0.074, 0.120, "gear_dark", 0.024, 0.003, top=0.4), put(bottle(0.032, 0.215), T(0, 0.004, 0.012))]), 1, 0.50, 0.672)); q.append(S.side(tourniquet(0.120), -1, 0.46, 0.830)); q.append(S.side(rod(0.0075, 0.110, (0, 0.007, 0), 'z', "green", 6), -1, 0.72, 0.905))
    # rolled poncho below
    y = -S.ref-S.fd(0.0)*0.52; roll = k.lathe("roll", [(0.0, -0.142), (0.020, -0.146), (0.036, -0.138), (0.041, -0.120), (0.0385, -0.040), (0.042, 0.0), (0.0385, 0.040), (0.041, 0.120), (0.036, 0.138), (0.020, 0.146), (0.0, 0.142)], (0, y, 0.628), 'x', "uniform", 12, close=False); q.append(roll)
    for x in (-0.080, 0.080): q.append(bandloop("rs", [V((x, y+0.041*cos(2*pi*i/12), 0.628+0.041*sin(2*pi*i/12))) for i in range(12)], [V((0, cos(2*pi*i/12), sin(2*pi*i/12))) for i in range(12)], 0.022, 0.004, "gear_dark"))
    q.append(grab(S)); q += tube_hose(S, 1); q.append(put(ringloop(0.020, 0.006, "metal", 10, 5), F(-33.5, 0.990, 0.044) @ T(0, 0, -0.020))); finish("pack_assault", q, bend=True, budget=6000)

def bedroll(L, r, loc, material="canvas", inner="uniform", straps=(-0.13, 0.13)):
    """Sleeping mat rolled up along x with visible spiral ends."""
    q = [k.lathe("roll", [(r*0.90, -L/2), (r, -L/2+0.010), (r*0.985, -L/4), (r*1.01, 0), (r*0.985, L/4), (r, L/2-0.010), (r*0.90, L/2)], loc, 'x', material, 14, close=False)]
    for s in (-1, 1): q += rollend(r, [(0.90, 0.0, material), (0.76, 0.003, inner), (0.76, -0.004, inner), (0.60, -0.003, material), (0.60, 0.002, material), (0.36, 0.002, inner), (0.36, -0.005, inner), (0.02, -0.004, inner)], basis(V((s, 0, 0)), V((0, 0, 1)), V(loc)+V((s*L/2, 0, 0))))
    for x in straps: q.append(bandloop("rs", [V(loc)+V((x, r*1.004*cos(2*pi*i/14), r*1.004*sin(2*pi*i/14))) for i in range(14)], [V((0, cos(2*pi*i/14), sin(2*pi*i/14))) for i in range(14)], 0.026, 0.0045, "gear_dark")); q.append(put(buckle(0.030), basis(V((0, -1, 0.15)), V((0, 0, 1)), V(loc)+V((x, -r-0.005, 0.008)))))
    return q

def mug(material="white", rim="blue"):
    """Dented enamel mug hanging by its handle (handle ring at the origin)."""
    return grp([k.lathe("mug", [(0.0, -0.040), (0.032, -0.040), (0.036, -0.034), (0.037, 0.034), (0.033, 0.034), (0.031, -0.030), (0.0, -0.031)], (0, 0.038, -0.060), 'x', material, 12, close=False), k.lathe("rim", [(0.0365, 0.030), (0.0390, 0.034), (0.0325, 0.0345)], (0, 0.038, -0.060), 'x', rim, 12, close=False), k.pipe("h", [(-0.022, 0.038, -0.024), (-0.022, 0.038, -0.004), (-0.010, 0.038, 0.006), (0.010, 0.038, 0.004), (0.018, 0.038, -0.010), (0.018, 0.038, -0.024)], 0.0042, material, 6)])

def pack_large():
    """Long-range rucksack: tall body, big lid, side pockets, bedroll underneath, enamel mug swinging at the side."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.655, 1.225, [(0, 0.170), (0.10, 0.190), (0.8, 0.186), (1, 0.170)], [(0, 0.130), (0.12, 0.162), (0.8, 0.156), (1, 0.130)], n=4.4, r=0.038, puff=0.004, m=14); q = [S.shell("gear", "gear_dark")]
    lid = Sack(1.178, 1.300, [(0, 0.196), (0.3, 0.204), (1, 0.176)], [(0, 0.166), (0.3, 0.182), (1, 0.130)], n=3.8, r=0.034, puff=0.016, m=14, ref=S.ref); q.append(lid.shell("gear", name="lid")); q += yoke(S, 0.064, 0.028)
    q += lid.zip(1.246, 0.0, 0.62); q.append(lid.web(1.196, 0.18, pi-0.18, 0.018, 0.004, "gear_dark"))
    for s in (-1, 1):
        x = s*0.100; q.append(S.vert(x, 0.700, 1.190, 0.028)); q.append(lid.vert(x, 1.190, 1.262, 0.028, over=True)); q.append(S.face(buckle(0.036), x, 1.105, 0.004)); q.append(S.face(tab(0.014, 0.004, 0.090, "gear_dark", (0, 0, -0.045)), x, 1.075, 0.005, s*5))
        o = grp([sbox(0.118, 0.072, 0.330, "gear", 0.024, 0.008)]+[put(sbox(0.124, 0.078, 0.082, "gear", 0.022, 0.004), T(0, 0, 0.256))]+[tab(0.024, 0.005, 0.120, "gear_dark", (0, 0.080, 0.262)), put(buckle(0.026), T(0, 0.081, 0.190))]+[wrap(0.118, 0.072, 0.330, 0.085, 0.020, 0.004, r=0.024, bulge=0.008)]); q.append(S.side(o, s, 0.50, 0.690, -0.004, h=0.33))
        q.append(strap([(s*(180-36), 0.700, 0.012), (s*126, 0.690, 0.012), (s*100, 0.680, 0.010)], [0.075, 0.070, 0.045], [0.026, 0.024, 0.010], "gear", prof=SOFT, n=2)); q.append(strap([(s*104, 0.680, 0.016), (s*70, 0.668, 0.010), (s*35, 0.655, 0.009), (s*3, 0.650, 0.009)], 0.030, 0.0045, "gear_dark", n=3))
    q.append(at(buckle(0.044), 0, 0.650, 0.013, roll=90))
    # outer pocket between the straps, spade, bedroll, mug
    q.append(S.face(grp([sbox(0.160, 0.060, 0.215, "gear", 0.022, 0.008), put(sbox(0.168, 0.066, 0.082, "gear", 0.020, 0.004), T(0, 0, 0.142)), tab(0.024, 0.005, 0.100, "gear_dark", (-0.045, 0.068, 0.142)), tab(0.024, 0.005, 0.100, "gear_dark", (0.045, 0.068, 0.142)), put(buckle(0.024), T(-0.045, 0.069, 0.082)), put(buckle(0.024), T(0.045, 0.069, 0.082))]), 0, 0.700, -0.004, h=0.21))
    q += S.rows((0.985, 1.030), -0.075, 0.075, 0.050); q += bedroll(0.470, 0.062, (0, -S.ref-0.088, 0.592), "polymer_green", "canvas", (-0.105, 0.105)); M = S.F(S.ps(-1, 0.86), 1.120, 0.0); q.append(put(mug(), M @ T(0, -0.004, -0.030))); q.append(put(flat("ms", [V((0, 0.0, 0.034)), V((0, 0.018, 0.020)), V((0, 0.032, -0.014)), V((0, 0.036, -0.030))], [V((0, 0.4, 0.9)), V((0, 0.8, 0.6)), V((0, 1, 0.2)), V((0, 1, 0))], 0.014, 0.004, "gear_dark", back=True), M))
    rope = []
    for i in range(4): rope.append(put(ringloop(0.050, 0.013, ("canvas", "sandbag")[i % 2], 14, 5), T(0, 0.010+0.011*i, 0, 6*(i % 2), 0, 0) @ Matrix.Diagonal((0.80, 1, 1.25, 1))))
    rope.append(put(tab(0.040, 0.060, 0.022, "sandbag"), T(0, -0.004, 0.052))); q.append(S.side(grp(rope), 1, 0.52, 1.095, 0.004));
    finish("pack_large", q, bend=True, budget=6000, ao=0.11)

def pack_radio():
    """Manpack radio on a frame: set with dials on top, handset on the shoulder strap, very long whip aerial."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.650, 0.985, [(0, 0.140), (0.15, 0.156), (1, 0.150)], [(0, 0.100), (0.2, 0.122), (1, 0.118)], n=5.0, r=0.030, puff=0.002, m=12); q = [S.shell("gear", "gear_dark")]; q += yoke(S)
    yc = -S.ref-0.064; X, Y_, Z0, H = 0.286, 0.108, 0.960, 0.215
    # radio set
    q.append(cbox((X, Y_, H), (0, yc, Z0+H/2), "paint_dark", 0.009, 1)); zt = Z0+H
    for z in (Z0+0.050, Z0+0.165): q.append(cbox((X+0.010, Y_+0.010, 0.012), (0, yc, z), "paint_dark", 0.003))
    yr = yc-Y_/2; back = lambda ob, x, z, o=0.0: put(ob, basis(V((0, -1, 0)), V((0, 0, 1)), V((x, yr-o, z)))); q.append(back(tab(0.170, 0.006, 0.076, "metal_dark"), 0.030, Z0+0.108)); q += [back(tab(0.150, 0.004, 0.006, "polymer_black"), 0.030, Z0+0.082+i*0.013, 0.005) for i in range(5)]; q.append(back(tab(0.050, 0.004, 0.030, "paint_light"), -0.098, Z0+0.115)); q += [back(bolt(0.006, 0.005, (0, 0, 0), "metal_worn", 6), x, z) for x in (-0.130, 0.130) for z in (Z0+0.022, Z0+0.194)]
    # control panel on top
    top = lambda ob, x, y, o=0.0: put(ob, basis(V((0, 0, 1)), V((0, 1, 0)), V((x, yc+y, zt+o)))); q.append(top(tab(0.262, 0.006, 0.086, "metal_dark"), 0, 0)); q.append(top(tab(0.082, 0.005, 0.030, "green"), 0.020, 0.016, 0.005))
    for x, y, r, m_ in ((-0.060, 0.014, 0.017, "polymer_black"), (0.090, 0.012, 0.017, "polymer_black"), (-0.020, -0.022, 0.011, "polymer_black"), (0.022, -0.022, 0.011, "polymer_black"), (0.062, -0.022, 0.011, "metal_worn")): q.append(rod(r, 0.020, (x, yc+y, zt+0.014), 'z', m_, 9, 0.003)); q.append(cbox((0.004, r*1.2, 0.004), (x, yc+y+r*0.3, zt+0.0255), "white", 0))
    for s in (-1, 1): q.append(k.pipe("guard", [(s*0.132, yc-0.040, zt-0.002), (s*0.132, yc-0.040, zt+0.034), (s*0.132, yc+0.040, zt+0.034), (s*0.132, yc+0.040, zt-0.002)], 0.0055, "metal_worn", 6))
    # aerial with spring foot
    ax, ay = -0.100, yc-0.022; q.append(rod(0.016, 0.030, (ax, ay, zt+0.014), 'z', "brass", 9, 0.003)); q += [k.lathe("spring", [(0.0085, 0), (0.0115, 0.005), (0.0085, 0.010)], (ax, ay, zt+0.030+i*0.010), 'z', "metal_worn", 8, close=False) for i in range(4)]
    q.append(k.pipe("whip", [(ax, ay, zt+0.066), (ax, ay-0.002, zt+0.20), (ax-0.004, ay-0.012, zt+0.40), (ax-0.012, ay-0.034, zt+0.60), (ax-0.024, ay-0.072, zt+0.78), (ax-0.040, ay-0.122, zt+0.93)], [0.0085, 0.0075, 0.0065, 0.0058, 0.0050, 0.0045], "black", 6)); q.append(k.ellipsoid("tip", (0.011, 0.011, 0.011), (ax-0.0415, ay-0.127, zt+0.942), "red", 8, 6))
    # canvas bag below: battery pouch, straps over the set
    q.append(S.face(pouch(0.190, 0.050, 0.170, "gear", 0.40, 0.018, 0.006, clip=True), -0.030, 0.672, -0.004)); q.append(S.face(pouch(0.080, 0.046, 0.130, "gear", 0.42, 0.016, 0.004), 0.112, 0.680, -0.004)); q.append(S.web(0.945, 0.12, pi-0.12, 0.024, 0.004, "gear_dark"))
    for x in (-0.085, 0.085): q.append(flat("over", [V((x, yr-0.004, 0.900)), V((x, yr-0.004, zt-0.040)), V((x, yr-0.004, zt-0.004)), V((x, yr+0.010, zt+0.008)), V((x, yc+0.050, zt+0.008))], [V((0, -1, 0)), V((0, -1, 0)), V((0, -1, 0.3)), V((0, -0.4, 1)), V((0, 0, 1))], 0.022, 0.004, "gear_dark")); q.append(back(buckle(0.028), x, 0.945, 0.010))
    # handset clipped to the left strap, curly lead
    M = F(-34, 0.955, 0.040, roll=8); q.append(put(grp([k.pipe("hs", [(0, 0.016, -0.080), (0, 0.030, -0.045), (0, 0.032, 0.040), (0, 0.016, 0.080)], [0.015, 0.012, 0.012, 0.015], "polymer_black", 8), rod(0.024, 0.024, (0, 0.012, -0.082), 'y', "polymer_black", 10, 0.004), rod(0.024, 0.024, (0, 0.012, 0.082), 'y', "polymer_black", 10, 0.004), tab(0.012, 0.007, 0.036, "metal_dark", (0, 0.042, 0.0))]), M)); q.append(coil(P(-37, 0.862, 0.040), P(-74, 0.800, 0.030), 7, 0.0095, 0.0032, 0.030, N(-55, 0.8))); q.append(cord([P(-74, 0.800, 0.030), P(-104, 0.830, 0.022), P(-138, 0.900, 0.026), V((-0.158, yc+0.030, 1.020)), V((-0.150, yc, 1.060))], 0.0040, "rubber", 5, 2))
    finish("pack_radio", q, bend=True, budget=6000, ao=0.10)

def rpg_round(mat="polymer_green", band="black", nose="metal_worn"):
    """Rocket grenade standing on its tail at z=0."""
    return [k.lathe("war", [(0.0185, 0.0), (0.0200, 0.010), (0.0200, 0.140), (0.0270, 0.170), (0.0430, 0.235), (0.0445, 0.245), (0.0445, 0.292), (0.0400, 0.306), (0.0205, 0.424), (0.0195, 0.430)], (0, 0, 0), 'z', mat, 14, close=False), k.lathe("nose", [(0.0200, 0.424), (0.0180, 0.446), (0.0105, 0.464), (0.0085, 0.480), (0.0, 0.486)], (0, 0, 0), 'z', nose, 12, close=False), k.lathe("bd", [(0.0452, 0.252), (0.0456, 0.254), (0.0456, 0.270), (0.0452, 0.272)], (0, 0, 0), 'z', band, 14, close=False), rod(0.0165, 0.190, (0, 0, -0.092), 'z', "sandbag", 10)]

def pack_rockets():
    """Canvas quiver with three rocket rounds peeking over the blob's head line."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.600, 1.010, [(0, 0.150), (0.12, 0.172), (0.8, 0.184), (1, 0.180)], [(0, 0.080), (0.15, 0.100), (1, 0.108)], n=3.6, r=0.030, puff=0.0, m=14, cloth=0.006); q = [S.shell("canvas", "leather")]; q += yoke(S, 0.050, 0.018, material="canvas", web="leather", chest=0.975)
    yc = -S.ref-0.056; q.append(S.web(0.985, 0.08, pi-0.08, 0.040, 0.006, "leather")); q.append(S.web(0.700, 0.08, pi-0.08, 0.026, 0.005, "leather"))
    for i, (x, tilt, dz) in enumerate(((-0.112, -9, 0.0), (0.0, 0, 0.022), (0.112, 9, 0.0))):
        M = Matrix.Translation((x, yc, 0.990+dz)) @ Euler((R(4), R(tilt), 0)).to_matrix().to_4x4(); q += [put(o, M) for o in rpg_round("polymer_green", "black", "metal_worn")]
        if i == 1: q.append(put(k.lathe("cap", [(0.0225, 0.420), (0.0215, 0.450), (0.0130, 0.470), (0.0115, 0.492), (0.0, 0.496)], (0, 0, 0), 'z', "red", 12, close=False), M)); q.append(put(cord([V((0.012, -0.018, 0.440)), V((0.034, -0.030, 0.400)), V((0.030, -0.052, 0.350)), V((0.036, -0.050, 0.310))], 0.003, "red", 4, 2), M))
        o = 0.012; q.append(put(k.lathe("collar", [(0.034, 0.004), (0.0335, 0.022), (0.0290, 0.047), (0.0250, 0.050), (0.0205, 0.040)], (0, 0, 0), 'z', "canvas", 12, close=False), M))
        # quilted tube seams, toggle straps
        q.append(S.vert((x-0.058) if i else x+0.056, 0.640, 0.965, 0.010, 0.003, "leather")); q.append(S.face(grp([tab(0.020, 0.005, 0.090, "leather"), put(rod(0.0075, 0.036, (0, 0, 0), 'x', "wood_light", 6, 0.003), T(0, 0.012, -0.040))]), x, 0.925, 0.006))
    # booster charges in the lower pockets, folded lid hanging behind
    for i in range(3): x = (i-1)*0.108; q.append(S.face(grp([sbox(0.084, 0.046, 0.150, "canvas", 0.020, 0.004, top=0.4), rod(0.0195, 0.110, (0, 0.024, 0.130), 'z', "sandbag", 10), rod(0.0205, 0.016, (0, 0.024, 0.186), 'z', "red" if i == 1 else "metal_worn", 10), tab(0.018, 0.004, 0.100, "leather", (0, 0.049, 0.075))]), x, 0.622, -0.006))
    finish("pack_rockets", q, bend=True, budget=6000, ao=0.10)

def pack_medic():
    """Medic's bag: broad white band all the way round, dressings, splint, blood bag and shears on show."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.665, 1.150, [(0, 0.150), (0.10, 0.172), (0.8, 0.170), (1, 0.145)], [(0, 0.110), (0.12, 0.136), (0.75, 0.134), (1, 0.095)], n=4.8, r=0.036); q = [S.shell("gear", "gear_dark"), S.piping()]; q += yoke(S)
    q += [S.web(0.920, 0.06, pi-0.06, 0.092, 0.005, "white", 0.001), S.web(0.970, 0.06, pi-0.06, 0.010, 0.004, "gear_dark", 0.003), S.web(0.870, 0.06, pi-0.06, 0.010, 0.004, "gear_dark", 0.003)]; q += S.zip(1.085, 0.060, 0.40)
    q.append(lid := Sack(1.095, 1.185, [(0, 0.150), (1, 0.128)], [(0, 0.118), (1, 0.080)], n=3.6, r=0.026, puff=0.010, m=12, ref=S.ref).shell("gear", name="lid"))
    q.append(S.face(grp([sbox(0.248, 0.054, 0.155, "gear", 0.020, 0.006)]+lzip(0.210, 0.090, 0.057, 0.134)+[tab(0.150, 0.004, 0.034, "white", (0, 0.0585, 0.060))]), 0, 0.684, -0.006))
    for s in (-1, 1): q.append(S.vert(s*0.146, 0.850, 1.100, 0.022)); q.append(S.face(buckle(0.028), s*0.146, 1.040, 0.004))
    # dressings under a strap at the bottom
    y = -S.ref-0.062
    for x in (-0.088, 0.0, 0.088):
        q.append(k.lathe("dress", [(0.0, -0.038), (0.034, -0.039), (0.037, -0.036), (0.037, 0.036), (0.034, 0.039), (0.0, 0.038)], (x, y, 0.626), 'x', "white", 12, close=False)); q += [k.lathe("core", [(0.012, s*0.0395), (0.0, s*0.0395)] if s > 0 else [(0.0, s*0.0395), (0.012, s*0.0395)], (x, y, 0.626), 'x', "sandbag", 8, close=False) for s in (-1, 1)]; q.append(bandloop("rs", [V((x, y+0.0372*cos(2*pi*i/12), 0.626+0.0372*sin(2*pi*i/12))) for i in range(12)], [V((0, cos(2*pi*i/12), sin(2*pi*i/12))) for i in range(12)], 0.018, 0.0035, "gear_dark"))
    # blood bag in a side pocket, splints and tourniquets on the other side
    q.append(S.side(grp([sbox(0.104, 0.052, 0.130, "gear_dark", 0.020, 0.004, top=0.4), put(sbox(0.080, 0.026, 0.120, "red", 0.014, 0.004), T(0, 0.012, 0.082)), tab(0.050, 0.004, 0.044, "white", (0, 0.040, 0.158)), rod(0.006, 0.026, (-0.016, 0.026, 0.208), 'z', "white", 6), rod(0.006, 0.026, (0.016, 0.026, 0.208), 'z', "blue", 6)]), 1, 0.50, 0.690))
    q.append(S.side(grp([put(tab(0.048, 0.010, 0.330, "orange", (0, 0, 0.165)), T(-0.012, 0.0, 0.0, 0, 0, 0)), put(tab(0.048, 0.010, 0.300, "blue", (0, 0, 0.150)), T(0.014, 0.010, 0.0)), sbox(0.112, 0.036, 0.110, "gear_dark", 0.014, 0.003, top=0.4)]), -1, 0.50, 0.690)); q.append(S.side(tab(0.110, 0.012, 0.022, "gear_dark", (0, 0.010, 0)), -1, 0.50, 0.945))
    q.append(at(shears(0.15), -33, 0.965, 0.034)); q.append(at(tourniquet(0.115), 33, 0.900, 0.036)); q.append(grab(Sack(1.095, 1.190, 0.14, 0.1, puff=0.010, ref=S.ref))); finish("pack_medic", q, bend=True, budget=6000)

def carrier(z0=0.690, z1=1.110, w=0.135, d=0.050):
    """Padded back frame for heavy weapon parts."""
    S = Sack(z0, z1, [(0, w*0.86), (0.15, w), (0.85, w), (1, w*0.86)], d, n=4.5, r=0.024, m=10, cloth=0.0); q = [S.shell("gear")]; q += yoke(S, 0.062, 0.028)
    for z in (z0+0.060, z1-0.060): q.append(S.web(z, 0.10, pi-0.10, 0.034, 0.005, "gear_dark"))
    return S, q

def pack_mortar_tube():
    """Mortar barrel slung diagonally, muzzle cap on, folded bipod alongside."""
    global SINK; k.reset(); SINK = 0.026; S, q = carrier(); r = 0.048; c = V((0.0, -S.ref-0.050-r-0.008, 0.925)); M = Matrix.Translation(c) @ Euler((0, R(-34), 0)).to_matrix().to_4x4()   # tube axis = local z, muzzle up on the blob's left
    q.append(put(k.lathe("tube", [(0.0, -0.500), (0.013, -0.497), (0.022, -0.485), (0.0225, -0.472), (0.015, -0.462), (0.015, -0.452), (0.040, -0.448), (0.054, -0.440), (0.056, -0.400), (0.051, -0.392), (r, -0.386), (r, 0.330), (0.051, 0.334), (0.051, 0.352)], (0, 0, 0), 'z', "metal_dark", 18, close=False), M))
    for z in (-0.330, -0.300, -0.270): q.append(put(k.lathe("fin", [(r, z-0.007), (r+0.006, z-0.004), (r+0.006, z+0.004), (r, z+0.007)], (0, 0, 0), 'z', "metal_dark", 18, close=False), M))
    q.append(put(k.lathe("clamp", [(r, -0.012), (r+0.010, -0.008), (r+0.010, 0.040), (r, 0.044)], (0, 0, 0.180), 'z', "paint", 14, close=False), M)); q.append(put(cbox((0.040, 0.030, 0.052), (0, -r-0.012, 0.196), "paint", 0.005), M))
    # canvas muzzle cap with strap
    q.append(put(k.lathe("cap", [(0.057, 0.318), (0.060, 0.326), (0.060, 0.392), (0.050, 0.408), (0.0, 0.414)], (0, 0, 0), 'z', "canvas", 16, close=False), M)); q.append(put(k.lathe("capb", [(0.0585, 0.330), (0.0625, 0.334), (0.0625, 0.352), (0.0585, 0.356)], (0, 0, 0), 'z', "leather", 16, close=False), M)); q.append(put(cord([V((0.02, -0.058, 0.342)), V((0.036, -0.066, 0.280)), V((0.026, -0.060, 0.226))], 0.0035, "leather", 5, 3), M))
    # bipod legs folded along the barrel
    for s in (-1, 1):
        x = s*0.066; q.append(put(k.pipe("leg", [(x, -0.014, 0.196), (x*1.04, -0.012, -0.060), (x*1.02, -0.010, -0.300)], 0.0125, "paint", 8), M)); q.append(put(k.lathe("foot", [(0.0125, 0.0), (0.028, -0.006), (0.028, -0.012), (0.010, -0.018), (0.004, -0.044), (0.0, -0.045)], (x*1.02, -0.010, -0.300), 'z', "metal_worn", 8, close=False), M)); q.append(put(rod(0.017, 0.030, (x*1.03, -0.011, -0.090), 'z', "metal_dark", 8, 0.003), M)); q.append(put(cbox((0.030, 0.030, 0.034), (x, -0.012, 0.196), "paint", 0.005), M))
    q.append(put(k.pipe("cross", [(-0.066, -0.040, -0.120), (0.066, -0.040, -0.120)], 0.0065, "metal_worn", 6), M)); q.append(put(k.pipe("crank", [(0.066, -0.040, 0.120), (0.066, -0.072, 0.120), (0.066, -0.072, 0.090)], 0.0055, "metal_worn", 6), M)); q.append(put(k.ellipsoid("knob", (0.012, 0.012, 0.014), (0.066, -0.072, 0.082), "polymer_black", 8, 6), M))
    # sight box and slings holding the barrel to the frame
    q.append(S.face(grp([sbox(0.104, 0.060, 0.092, "leather", 0.012, 0.0), put(sbox(0.112, 0.066, 0.034, "leather", 0.012), T(0, 0, 0.062)), tab(0.018, 0.006, 0.050, "gear_dark", (0, 0.066, 0.055)), bolt(0.006, 0.004, (0, 0.071, 0.038), "brass", 7)]), 0.082, 0.712, 0.002))
    for z in (-0.215, 0.110): q.append(put(bandloop("sl", [V(((r+0.001)*cos(2*pi*i/14)*(1.0 if sin(2*pi*i/14) < 0.3 else 1.10), (r+0.001)*sin(2*pi*i/14)*(1.0 if sin(2*pi*i/14) < 0.3 else 1.25), z)) for i in range(14)], [V((cos(2*pi*i/14), sin(2*pi*i/14), 0)) for i in range(14)], 0.040, 0.006, "gear_dark"), M)); q.append(put(buckle(0.034), M @ T(0, 0, z) @ basis(V((0.35, -1, 0)), V((1, 0.35, 0)), V((0.35, -1, 0)).normalized()*(r+0.007))))
    finish("pack_mortar_tube", q, bend=True, budget=6000, ao=0.10)

def pack_mortar_base():
    """Round mortar baseplate worn like a turtle shell."""
    global SINK; k.reset(); SINK = 0.026; S, q = carrier(d=0.040); c = V((0, -S.ref-0.048, 0.890)); M = Matrix.Translation(c) @ Euler((R(90), 0, 0)).to_matrix().to_4x4()      # local z = backwards (-Y), local y = up
    q.append(put(k.lathe("disc", [(0.0, -0.004), (0.236, -0.004), (0.248, 0.004), (0.250, 0.014), (0.243, 0.022), (0.228, 0.020), (0.216, 0.026), (0.120, 0.046), (0.076, 0.058), (0.070, 0.050), (0.056, 0.048), (0.050, 0.034), (0.0, 0.030)], (0, 0, 0), 'z', "paint", 28, close=False), M))
    for i in range(8):
        a = 2*pi*i/8+pi/8; q.append(put(k.prism("rib", [(0.066, 0.048), (0.082, 0.070), (0.150, 0.060), (0.232, 0.032), (0.238, 0.018), (0.216, 0.018)], 0.012, plane='yz', material="paint", bevel=0.002, seg=1), M @ Euler((0, 0, a)).to_matrix().to_4x4()))
    q.append(put(k.lathe("socket", [(0.052, 0.030), (0.052, 0.066), (0.046, 0.072), (0.036, 0.072), (0.030, 0.050), (0.0, 0.046)], (0, 0, 0), 'z', "metal_worn", 14, close=False), M)); q.append(put(tab(0.016, 0.012, 0.110, "metal_dark"), M @ T(0, 0, 0.070, 90, 0, 0)))
    for i in range(4):
        a = 2*pi*i/4+pi/4; Q = M @ Euler((0, 0, a)).to_matrix().to_4x4(); q.append(put(k.pipe("handle", [(-0.045, 0.228, 0.014), (-0.040, 0.268, 0.016), (0.040, 0.268, 0.016), (0.045, 0.228, 0.014)], 0.0085, "metal_worn", 7), Q))
        for s in (-1, 1): q.append(put(bolt(0.009, 0.006, (0, 0, 0), "metal_worn", 6), Q @ T(s*0.050, 0.196, 0.028, 90, 0, 0)))
    for s in (-1, 1):                                       # straps over the plate, buckled in the middle of each side
        x = s*0.088; q.append(flat("tie", [V((x, c.y+0.040, 1.128)), V((x, c.y-0.006, 1.146)), V((x, c.y-0.030, 1.118)), V((x, c.y-0.054, 1.010)), V((x, c.y-0.066, 0.930)), V((x, c.y-0.066, 0.850)), V((x, c.y-0.054, 0.770)), V((x, c.y-0.030, 0.662)), V((x, c.y-0.006, 0.634)), V((x, c.y+0.040, 0.652))], [V((0, -0.2, 1)), V((0, -0.8, 0.8)), V((0, -1, 0.3)), V((0, -1, 0.2)), V((0, -1, 0)), V((0, -1, 0)), V((0, -1, -0.2)), V((0, -1, -0.3)), V((0, -0.8, -0.8)), V((0, -0.2, -1))], 0.034, 0.005, "gear_dark")); q.append(put(buckle(0.042), basis(V((0, -1, 0.18)), V((0, 0, 1)), V((x, c.y-0.062, 0.985)))))
    finish("pack_mortar_base", q, bend=True, budget=6000, ao=0.10)

def parachute():
    """Back-type parachute: envelope flaps closed with a pin, static line in rubber bands, wide harness with red ripcord handle."""
    global SINK; k.reset(); SINK = 0.026; S = Sack(0.625, 1.165, [(0, 0.158), (0.10, 0.180), (0.85, 0.176), (1, 0.150)], [(0, 0.105), (0.12, 0.140), (0.75, 0.138), (1, 0.090)], n=3.6, r=0.044, puff=0.014, m=14, cloth=0.007); q = [S.shell("polymer_green")]
    # four flaps meeting in the middle
    zc = 0.900; f = 0.004
    def flapmesh(pts, o, mat):
        """Triangular flap: pts = outline in (x, z) on the face, fan-subdivided."""
        n = 5; a, b_, tip = pts; vs = []; fs = []
        for i in range(n+1):
            u = i/n; l = (lerp(a[0], tip[0], u), lerp(a[1], tip[1], u)); r_ = (lerp(b_[0], tip[0], u), lerp(b_[1], tip[1], u))
            for j in range(4): x, z = lerp(l[0], r_[0], j/3), lerp(l[1], r_[1], j/3); vs.append(S.pt(S.px(x, z), z, o+0.006*(1-u*0.4))); 
        for i in range(n):
            for j in range(3): fs.append((i*4+j, i*4+j+1, i*4+j+5, i*4+j+4))
        return raw("flap", vs, fs, mat, (0, V((0, -1, 0))))
    q.append(flapmesh(((-0.150, 0.690), (0.150, 0.690), (0.0, 0.930)), f, "gear")); q.append(flapmesh(((-0.140, 1.120), (0.140, 1.120), (0.0, 0.870)), f, "gear")); q.append(flapmesh(((-0.158, 0.730), (-0.156, 1.075), (0.025, zc)), f+0.005, "polymer_green")); q.append(flapmesh(((0.158, 0.730), (0.156, 1.075), (-0.025, zc)), f+0.008, "polymer_green"))
    for x0, z0, x1, z1 in ((-0.158, 0.730, 0.025, zc), (-0.156, 1.075, 0.025, zc), (0.158, 0.730, -0.025, zc), (0.156, 1.075, -0.025, zc)): L = [(lerp(x0, x1, i/6), lerp(z0, z1, i/6)) for i in range(7)]; q.append(flat("bind", [S.pt(S.px(x, z), z, f+0.011) for x, z in L], [S.nrm(S.px(x, z), z) for x, z in L], 0.012, 0.004, "gear_dark"))
    q.append(S.face(grp([tab(0.074, 0.010, 0.060, "gear_dark"), put(ringloop(0.015, 0.006, "metal", 10, 5), T(0, 0.016, 0.0)), k.pipe("pin", [(-0.026, 0.016, 0), (0.030, 0.016, 0)], 0.003, "metal", 5)]), 0, zc, f+0.014))
    # static line folded in rubber bands
    pts = []
    for i in range(6): z = 1.035+i*0.0150; pts += [(-0.090 if i % 2 else 0.090, z), (0.090 if i % 2 else -0.090, z)]
    q.append(k.pipe("line", [S.pt(S.px(x, z), z, f+0.013) for x, z in pts], 0.0058, "yellow", 5)); q.append(cord([S.pt(S.px(pts[-1][0], pts[-1][1]), pts[-1][1], f+0.013), V((0.112, -S.ref-0.108, 1.150)), V((0.118, -S.ref-0.062, 1.186)), P(145, 1.200, 0.034), P(120, 1.190, 0.038), P(90, 1.190, 0.038), P(66, 1.184, 0.038)], 0.0058, "yellow", 5, 2))
    q.append(put(grp([rod(0.0085, 0.030, (0, 0.006, 0.020), 'z', "metal", 7, 0.002), put(ringloop(0.019, 0.0075, "metal", 9, 5), T(0, 0.006, -0.012))]), F(56, 1.166, 0.032, roll=62))); q += [S.vert(x, 1.022, 1.124, 0.010, 0.004, "rubber", f+0.018) for x in (-0.055, 0.055)]
    # harness: wide webbing, chest and belly straps, metal releases, ripcord handle, padded collar piece
    q += yoke(S, 0.056, 0.012, z=1.170, end=0.760, low=0.690, material="polymer_green", web="gear_dark", chest=None, sa=31)
    for z, w in ((1.000, 0.036), (0.800, 0.036)): q.append(strap([(-32, z, 0.022), (-16, z-0.003, 0.016), (0, z-0.004, 0.014), (16, z-0.003, 0.016), (32, z, 0.022)], w, 0.006, "gear_dark", n=2)); q.append(at(grp([tab(0.050, 0.010, 0.046, "metal"), tab(0.028, 0.004, 0.024, "metal_dark", (0, 0.010, 0)), tab(0.012, 0.008, 0.052, "metal", (-0.030, 0.0, 0))]), 0, z-0.004, 0.019))
    for s in (-1, 1): q.append(at(grp([tab(0.050, 0.012, 0.070, "metal"), tab(0.034, 0.006, 0.030, "metal_dark", (0, 0.012, 0.010)), put(ringloop(0.016, 0.005, "metal_worn", 9, 4), T(0, 0.020, -0.030))]), s*36, 1.070, 0.024)); q.append(strap([(s*90, 0.700, 0.014), (s*62, 0.722, 0.014), (s*40, 0.770, 0.016), (s*30, 0.800, 0.020)], 0.034, 0.006, "gear_dark", n=2))
    H = F(-33, 0.905, 0.028); q.append(put(grp([tab(0.044, 0.010, 0.074, "gear_dark"), k.pipe("rip", [(-0.022, 0.012, -0.030), (-0.024, 0.034, -0.030), (-0.024, 0.040, 0.0), (-0.024, 0.034, 0.030), (-0.022, 0.012, 0.030)], 0.0068, "red", 6), k.pipe("cab", [(0.0, 0.010, 0.036), (0.004, 0.014, 0.080), (0.016, 0.010, 0.130)], 0.0042, "metal", 5)]), H)); q.append(grab(S, 0.060))
    finish("parachute", q, bend=True, budget=6000, ao=0.10)

MODELS = {f.__name__: f for f in (
    helmet_combat, helmet_light, helmet_heavy, helmet_ssh, helmet_6b, helmet_tanker, helmet_pilot, helmet_jet,
    hat_boonie, hat_cap, hat_beret, hat_guard, hat_ushanka, hat_beanie, hat_flatcap, hat_straw, headset,
    goggles, aviators, nvg, gasmask, scarf, moustache, cigar,
    vest_chestrig, vest_light, vest_heavy, vest_east, vest_rig_east, vest_guard, vest_crew, belt_guard,
    pack_small, pack_assault, pack_large, pack_radio, pack_rockets, pack_medic, pack_mortar_tube, pack_mortar_base, parachute,
)}

def main():
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(MODELS)
    for n in names: MODELS[n]()

if __name__ == "__main__":
    main()
