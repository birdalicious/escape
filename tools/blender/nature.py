"""Trees, bushes, small plants, rocks and dead wood for Armoured Assault (docs/ASSET_SPEC.md section 8).

    bpython tools/blender/nature.py tree_oak bush_a            # build some (no args = all)
    bpython tools/blender/nature.py tree_oak --out=/tmp/x      # build somewhere else

Foliage is real geometry: every crown is a set of clumps (deformed icospheres). lod0 covers them with overlapping leaf
sprays ("flakes", folded kites whose root is dark and whose tip is bright), lod1 keeps the bare clumps, lod2 is a low shell with
the same outline. Faces that lie inside other clumps are dropped. Shading that would need many vertices is put into the
vertex data instead: normals lean towards the crown normal, COLOR.r holds occlusion, and the two coarse LODs take their
occlusion from the visible surface of lod0, so that the switch does not change the brightness of a tree.
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
import kit as k
from mathutils import Vector as V, Matrix, noise
from mathutils.bvhtree import BVHTree

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "nature"))
OPT = {"out": None}
UP = V((0, 0, 1)); TAU = 2*math.pi
_bake = k.bake_ao
def _bake_each(obs, **kw):
    """LODs overlap in space, so every mesh gets its own occlusion pass; foliage brings its own values."""
    for o in obs:
        if not o.get("baked"): _bake([o], **kw)
k.bake_ao = _bake_each

# ------------------------------------------------------------------ mesh of one LOD
class Lod:
    def __init__(s): s.v = []; s.n = []; s.a = []; s.f = []; s.m = []
    def add(s, vs, ns, ao, fs, mat):
        b = len(s.v); s.v += [V(p) for p in vs]; s.n += [V(q).normalized() for q in ns]; s.a += list(ao) if isinstance(ao, (list, tuple)) else [ao]*len(vs)
        for i, f in enumerate(fs): s.f.append(tuple(b+j for j in f)); s.m.append(mat if isinstance(mat, str) else mat[i])
    def tris(s): return sum(len(f)-2 for f in s.f)
    def tree(s): return BVHTree.FromPolygons(s.v, s.f)
    def write(s, name, root):
        me = bpy.data.meshes.new(name); me.from_pydata(s.v, [], s.f); names = list(dict.fromkeys(s.m))
        for n in names: me.materials.append(material(n))
        for p, m in zip(me.polygons, s.m): p.material_index = names.index(m); p.use_smooth = True
        me.normals_split_custom_set_from_vertices(s.n); c = me.color_attributes.new("Color", 'FLOAT_COLOR', 'POINT'); zs = [p.z for p in s.v]; z0, z1 = min(zs), max(zs)
        for i, (p, a) in enumerate(zip(s.v, s.a)): c.data[i].color = (max(0.0, min(1.0, a)), 0.0, (p.z-z0)/max(z1-z0, 1e-6), 1.0)
        me.color_attributes.active_color = c; me.color_attributes.render_color_index = 0
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); k.attach(o, root); o["keep_flat"] = 1; o["baked"] = 1; return o
def material(n):
    if n in k.MATERIALS: return k.mat(n)
    m = bpy.data.materials.get(n)          # bark_dark: known to the game's foliage shader, not to the kit
    if m is None: m = bpy.data.materials.new(n); m.use_nodes = True; m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.13, 0.10, 0.07, 1); m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    return m

# ------------------------------------------------------------------ parts
def _ico(n):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=n, radius=1.0); r = [v.co.normalized() for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces]; bm.free(); return r
ICO = {n: _ico(n) for n in (1, 2)}
def perp(d):
    a = V((1, 0, 0)) if abs(d.x) < 0.8 else V((0, 1, 0)); return (a-d*a.dot(d)).normalized()
def curve(p0, p1, bend=(0, 0, 0), n=3, rnd=None, wob=0.0):
    """Points from p0 to p1, bowed by `bend` in the middle."""
    p0, p1, b = V(p0), V(p1), V(bend); q = []
    for i in range(n+1):
        t = i/n; p = p0.lerp(p1, t)+b*(4*t*(1-t))
        if rnd and 0 < i < n: p += V([rnd.uniform(-wob, wob) for _ in range(3)])
        q.append(p)
    return q
def tube(L, pts, rad, seg=6, mat="bark", ao=(0.75, 0.75), flare=0.0, phase=0.0):
    """Tapered limb through pts; a last radius of 0 makes a point."""
    pts = [V(p) for p in pts]; n = len(pts); r = list(rad) if isinstance(rad, (list, tuple)) else [rad]*n
    if len(r) == 2 and n > 2: r = [r[0]+(r[1]-r[0])*i/(n-1) for i in range(n)]
    vs, ns, a, fs = [], [], [], []; x = None; rings = []
    for i in range(n):
        d = (pts[min(i+1, n-1)]-pts[max(i-1, 0)]).normalized(); x = perp(d) if x is None else (x-d*x.dot(d)).normalized(); y = d.cross(x); sh = ao[0]+(ao[1]-ao[0])*i/(n-1)
        if r[i] < 1e-4: vs.append(pts[i]); ns.append(d); a.append(sh); rings.append([len(vs)-1]); continue
        ring = []
        for j in range(seg):
            t = TAU*j/seg+phase; f = 1+flare*(max(0, math.cos(2.5*t+0.6))**2) if flare and i < 2 else 1; o = x*math.cos(t)+y*math.sin(t); vs.append(pts[i]+o*r[i]*f); ns.append(o); a.append(sh); ring.append(len(vs)-1)
        rings.append(ring)
    for p, q in zip(rings, rings[1:]):
        if len(q) == 1: fs += [(p[j], p[(j+1) % seg], q[0]) for j in range(seg)]
        else: fs += [t for j in range(seg) for t in ((p[j], p[(j+1) % seg], q[(j+1) % seg]), (p[j], q[(j+1) % seg], q[j]))]
    L.add(vs, ns, a, fs, mat)

class Clump:
    """Leaf mass: ellipsoid with a lumpy surface. r = radii along its own axes, yaw/tilt in degrees, mat = leaf material."""
    def __init__(s, c, r, mat="leaf", yaw=0.0, tilt=0.0, jag=0.14, seed=0, up=None):
        s.c = V(c); s.r = V(r if isinstance(r, (tuple, list, V)) else (r, r, r)); s.mat = mat; s.jag = jag; s.seed = seed
        s.R = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Matrix.Rotation(math.radians(tilt), 3, 'X'); s.I = s.R.transposed(); s.up = up
    def q(s, p): l = s.I @ (V(p)-s.c); return math.sqrt((l.x/s.r.x)**2+(l.y/s.r.y)**2+(l.z/s.r.z)**2)
    def at(s, d, k_=1.0):
        """Surface point and normal in the local direction d."""
        f = 1+s.jag*noise.noise(V(d)*1.9+V((s.seed*7.3, s.seed*3.1, 1.7)))*2; return s.c+s.R @ V((d.x*s.r.x, d.y*s.r.y, d.z*s.r.z))*f*k_, (s.R @ V((d.x/s.r.x, d.y/s.r.y, d.z/s.r.z))).normalized()
def fib(n, rnd):
    """n even directions with jitter."""
    o = rnd.uniform(0, 6)
    for i in range(n): z = 1-2*(i+0.5)/n; t = i*2.399963+o; q = math.sqrt(1-z*z); d = V((q*math.cos(t), q*math.sin(t), z))+V([rnd.gauss(0, 0.35/math.sqrt(n/4)) for _ in range(3)]); yield d.normalized()

class Crown:
    """A set of clumps with a centre line; knows what is hidden and how open a point is."""
    def __init__(s, clumps, c, r, ao_dist=3.0, strength=0.85):
        s.cl = clumps; s.c = V(c); s.r = V(r); s.ad = ao_dist; s.st = strength; vs, fs = [], []
        for q in clumps: o = len(vs); vs += [q.at(d, 0.97)[0] for d in ICO[2][0]]; fs += [[o+i for i in f] for f in ICO[2][1]]
        s.tree = BVHTree.FromPolygons(vs, fs); rnd = random.Random(5); s.dirs = []
        while len(s.dirs) < 40:
            d = V((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
            if 0.05 < d.length < 1: s.dirs.append(d.normalized())
    def normal(s, p): l = V(p)-s.c; return V((l.x/s.r.x**2, l.y/s.r.y**2, l.z/s.r.z**2)).normalized()
    def hidden(s, p, own=None, k_=0.95): return any(o is not own and o.q(p) < k_ for o in s.cl)
    def open(s, p, n):
        """1 = open sky side, 0 = buried. Light comes mostly from above."""
        p = V(p)+n*0.12; h = t = 0.0
        for d in s.dirs:
            k_ = d.dot(n)
            if k_ < 0: d = -d; k_ = -k_
            w = k_*(0.65+0.35*d.z); t += w; q = s.tree.ray_cast(p, d, s.ad)
            if q[0] is not None: h += w*(1-(q[3]/s.ad)**2)
        x = max(0.0, min(1.0, (1-s.st*h/t-0.30)/0.52)); return x*x*(3-2*x)
def body(L, crown, cl, detail=2, ao=0.55, grow=1.0, rough=0.0, mixn=0.35, drop=0.94, src=None, mat=None):
    """Closed clump surface; triangles buried in neighbours are left out. rough = random in/out of the vertices, hollows are darker."""
    D, F = ICO[detail]; P = []; N = []; A = []; rnd = random.Random(cl.seed*17+3)
    for i, d in enumerate(D):
        j = rnd.uniform(-1, 1); p, n = cl.at(d, grow*(1+rough*j)); P.append(p); m = (n*(1-mixn)+crown.normal(p)*mixn+UP*0.30).normalized(); N.append(m); A.append((src(p, n) if src else ao*(0.45+0.55*crown.open(p, n)))*(1+2.2*rough*j))
    hid = [crown.hidden(p, cl, drop) for p in P]; fs = [f for f in F if not all(hid[i] for i in f)]
    use = sorted({i for f in fs for i in f}); ix = {i: j for j, i in enumerate(use)}
    if fs: L.add([P[i] for i in use], [N[i] for i in use], [A[i] for i in use], [tuple(ix[i] for i in f) for f in fs], mat or cl.mat)
def flakes(L, crown, cl, n, size, width=0.75, lift=0.45, pull=(0, 0, -0.3), rnd=None, mats=None, fold=0.14, src=None, base=0.12, own=0.45, sky=0.25, lifted=0.30):
    """Leaf sprays that overlap like shingles: folded kites, dark at the root and bright at the tip.
    lift: 0 = flat on the clump, 1 = sticking straight out; pull = growth direction; mats = function(point, normal, openness, rnd) -> material."""
    for d in fib(n, rnd):
        p, N = cl.at(d)
        if crown.hidden(p, cl, 0.97): continue
        o = crown.open(p, N)
        if o < 0.03 and rnd.random() < 0.6: continue
        g = V(pull)+(V((p.x, p.y, 0))-V((crown.c.x, crown.c.y, 0))).normalized()*0.25+V([rnd.gauss(0, 0.45) for _ in range(3)]); t = g-N*g.dot(N); t = t.normalized() if t.length > 1e-3 else perp(N); lf = lift*rnd.uniform(0.7, 1.35)
        D = (N*lf+t*(1-lf)).normalized(); S = D.cross(N).normalized(); l = size*rnd.uniform(0.72, 1.3); w = l*width*rnd.uniform(0.8, 1.2); q = p-D*l*0.42-N*l*0.06; f = l*fold; M = crown.normal(p)
        u1, u2 = rnd.uniform(0.34, 0.52), rnd.uniform(0.52, 0.74); w1, w2 = w*rnd.uniform(0.42, 0.66), w*rnd.uniform(0.34, 0.58)
        if rnd.random() < 0.5: u1, u2 = u2, u1
        vs = [q, q+D*l*u1+S*w1-N*f, q+D*l+S*w*rnd.uniform(-0.2, 0.2)-N*l*0.05, q+D*l*u2-S*w2-N*f]; fs = [(0, 1, 2), (0, 2, 3)]; e = (vs[1]-vs[0]).cross(vs[2]-vs[0])
        if e.dot(N) < 0: fs = [t_[::-1] for t_ in fs]; e = -e
        B = (e.normalized()*own+(N*0.5+M*0.5)*(1-own)+UP*lifted).normalized(); ns = [B, B*0.85+S*0.40, B*0.8+D*0.25+UP*sky, B*0.85-S*0.40]
        ao = [base*o, 0.10+0.62*o, 0.30+0.70*o, 0.10+0.62*o] if src is None else [src(p, N)*x for x in (0.7, 1.0, 1.2, 1.0)]; j = rnd.uniform(0.88, 1.08); m = mats(p, N, o, rnd) if mats else cl.mat
        if isinstance(m, tuple): m, gn = m; j *= gn
        L.add(vs, ns, [min(1, x*j) for x in ao], fs, m)

class Shade:
    """Occlusion of the visible outside of lod0, used to colour the coarse LODs."""
    def __init__(s, L, n=5000, leaf=True):
        T = L.tree(); rnd = random.Random(9); F = [f for f, m in zip(L.f, L.m) if m.startswith("leaf") == leaf]; ar = [((L.v[f[1]]-L.v[f[0]]).cross(L.v[f[2]]-L.v[f[0]])).length/2 for f in F]; tot = sum(ar); P, N, A, W = [], [], [], []
        views = [V((math.cos(a), math.sin(a), e)).normalized() for a in np.arange(0, TAU, TAU/8) for e in (0.05, 0.5)]+[UP]
        for f, a in zip(F, ar):
            m = max(1, int(round(n*a/max(tot, 1e-6)))); g = (L.v[f[1]]-L.v[f[0]]).cross(L.v[f[2]]-L.v[f[0]]).normalized()
            for _ in range(min(m, 24)):
                u, v = sorted((rnd.random(), rnd.random())); b = (u, v-u, 1-v); p = sum((L.v[i]*x for i, x in zip(f, b)), V()); see = sum(max(0, g.dot(d)) for d in views if g.dot(d) > 0.05 and T.ray_cast(p+g*0.01+d*0.02, d, 40)[0] is None)
                if see > 0.02: P.append(p[:]); N.append(g[:]); A.append(sum(L.a[i]*x for i, x in zip(f, b))); W.append(see*a/m)
        s.P, s.N, s.A, s.W = (np.array(x) for x in (P, N, A, W)); s.mean = float((s.A*s.W).sum()/s.W.sum())
    def __call__(s, p, n, r=1.1):
        d2 = ((s.P-np.array(p[:]))**2).sum(1); w = s.W*np.exp(-d2/(2*r*r))*np.clip(0.35+(s.N @ np.array(n[:])), 0.02, None); t = w.sum(); return float((s.A*w).sum()/t) if t > 1e-9 else s.mean

def reach(T, axis, a, z, dz, pct=0.78):
    """How far a crown reaches from the vertical axis in direction a around height z."""
    got = []; d = V((math.cos(a), math.sin(a), 0))
    for da in (-0.3, -0.15, 0, 0.15, 0.3):
        e = V((math.cos(a+da), math.sin(a+da), 0))
        for h in (-dz, 0, dz):
            q = T.ray_cast(V((axis[0], axis[1], z+h))+e*30, -e, 30); got.append(0 if q[0] is None else V((q[0].x-axis[0], q[0].y-axis[1], 0)).dot(d))
    return sorted(got)[int(len(got)*pct)]
def discs(L, crown, src, bands, n, mat, axis=(0, 0), lods=None, push=1.0):
    """Flat separate layers (pine): each a low double cone whose rim follows the clumps at that height."""
    T = lods.tree()
    for i, (z, h) in enumerate(bands):
        P = [V((axis[0]+q*math.cos(t), axis[1]+q*math.sin(t), z+h*0.25*(-1)**j)) for j in range(n) for t in [TAU*j/n+i*0.5] for q in [max(0.35, reach(T, axis, t, z, h*0.6)*push)]]; m = sum(P, V())/n; N = [V((p.x-m.x, p.y-m.y, 0)).normalized()+UP*0.55 for p in P]; P += [V((m.x, m.y, z+h)), V((m.x, m.y, z-h*0.8))]; N += [UP, -UP*0.5+V((0.3, 0, 0))]
        L.add(P, N, [src(p, q.normalized(), 1.0) for p, q in zip(P, N)], [(j, (j+1) % n, n) for j in range(n)]+[((j+1) % n, j, n+1) for j in range(n)], mat)
def shell(L, crown, src, z0, z1, ns, nr, mat, axis=(0, 0), phase=0.0, mixn=0.45, mats=None, lods=None, rough=0.14, push=1.0, zs=None):
    """Closed low surface that follows the outline of `lods` (star shaped around a vertical axis). Neighbouring vertices go out and in
    by turns and the hollows are darker, which reads as clumps from far away. ns must be even."""
    T = lods.tree(); P = []; N = []; K = []
    dz = (z1-z0)/(nr+1); rings = []; zs = zs or [z0+dz*(i+0.35)*(nr+1)/(nr+0.55) for i in range(nr)]
    for i, z in enumerate(zs):
        ring = []
        for j in range(ns): a = TAU*j/ns+phase; o = 1 if (i+j) % 2 else -1; r = max(0.2, reach(T, axis, a, z, dz*0.3)*push*(1+rough*o-rough*0.35)); ring.append(len(P)); K.append(o); P.append(V((axis[0]+r*math.cos(a), axis[1]+r*math.sin(a), z+dz*(0.16*o if i else 0.30*math.sin(j*2.4+1)))))
        rings.append(ring)
    b, t = len(P), len(P)+1; P += [V((axis[0], axis[1], z0+dz*0.45)), V((axis[0], axis[1], z1))]; K += [-0.5, 0.8]; fs = []
    for i in range(nr-1):
        for j in range(ns):
            p, q = rings[i], rings[i+1]; l = (j+1) % ns; fs += [(p[j], p[l], q[l]), (p[j], q[l], q[j])] if (i+j) % 2 else [(p[j], p[l], q[j]), (p[l], q[l], q[j])]
    fs += [(b, rings[0][(j+1) % ns], rings[0][j]) for j in range(ns)]+[(t, rings[-1][j], rings[-1][(j+1) % ns]) for j in range(ns)]
    G = [V() for _ in P]
    for f in fs:
        n = (P[f[1]]-P[f[0]]).cross(P[f[2]]-P[f[0]])
        for i in f: G[i] += n
    G = [g.normalized() for g in G]; N = [(g*(1-mixn)+crown.normal(p)*mixn+UP*0.30).normalized() for g, p in zip(G, P)]
    L.add(P, N, [src(p, g, 1.6)*(1+(0.42 if q > 0 else 0.55)*q) for p, g, q in zip(P, G, K)], fs, mats and [mats(f, P) for f in fs] or mat)

# ------------------------------------------------------------------ finishing
STATS = {}
def match(lods, gain):
    """Coarse LODs get the same visible occlusion as lod0; gain corrects for lod0's dark gaps (measured in the game's light)."""
    if len(lods) < 2 or not any(m.startswith("leaf") for m in lods[0].m): return
    m0 = Shade(lods[0], 3000).mean
    for L, g in zip(lods[1:], gain):
        fol = {i for f, m in zip(L.f, L.m) if m.startswith("leaf") for i in f}
        for _ in range(3):
            q = m0/max(Shade(L, 1500).mean, 1e-3)
            for i in fol: L.a[i] = min(1.0, L.a[i]*q)
        for i in fol: L.a[i] = min(1.0, L.a[i]*g)
def finish(name, lods, budgets, gain=(0.82, 0.5)):
    match(lods, gain)
    k.reset(); root = k.empty(name)
    for i, (L, b) in enumerate(zip(lods, budgets)):
        t = L.tris(); L.write(f"lod{i}", root)
        if t > b:
            if OPT["out"]: print(f"[nature] {name} lod{i}: {t} tris > {b} BUDGET")
            else: raise SystemExit(f"[nature] {name} lod{i}: {t} tris > {b}")
    k.check(required=[f"lod{i}" for i in range(len(lods))])
    zs = [max(p.z for p in L.v) for L in lods]; k.export(os.path.join(OPT["out"] or OUT, name+".glb")); m = [np.average(np.array(L.a)) for L in lods]
    print(f"[nature] {name}: "+" / ".join(str(L.tris()) for L in lods)+" tris, top "+" / ".join(f"{z:.2f}" for z in zs)+" m, mean AO "+" / ".join(f"{x:.2f}" for x in m)); STATS[name] = [L.tris() for L in lods]

# ------------------------------------------------------------------ broadleaf trees
def broadleaf(name, trunk, limbs, clumps, crown, size, budgets, bark="bark", lift=0.45, pull=(0, 0, -0.3), width=0.75, seed=1, sh=(8, 4), z=None, l1=None, seg=8, ao_dist=3.0, tr1=1, bd=1, mats=None, sink=0.84, l1s=1.5, l1min=0.0, extra=None, twig=None, rough=0.14, bao=0.40, gain=(0.82, 0.5), l1g=1.0, push=1.0, cmat=None, bands=None, **fk):
    """trunk/limbs = [(points, radii)]; size = length of a leaf spray; bd = detail of the clump bodies."""
    rnd = random.Random(seed); C = Crown(clumps, *crown, ao_dist=ao_dist); a, b, c = Lod(), Lod(), Lod()
    for i, (p, r) in enumerate([trunk]+limbs): tube(a, p, r, seg if i == 0 else 4 if twig else 5, (twig or bark) if i else bark, (0.85, 0.55) if i == 0 else (0.6, 0.45), flare=0.35 if i == 0 else 0)
    if extra: extra(a)
    for q in clumps: body(a, C, q, bd, bao, grow=sink)
    cover(a, C, clumps, budgets[0], size, width, lift, pull, seed, mats=mats, **fk)
    S = Shade(a); B = Shade(a, 1500, False) if any(m.startswith("bark") for m in a.m) else S
    p, r = trunk; i = 2 if tr1 else 1; tube(b, [p[0], p[i], p[-1]], [r[0], r[i], r[-1]], 4, bark, (0.8, 0.5))
    for p, r in limbs[:l1]: tube(b, [p[0], p[-1]], [r[0], r[-1]], 3, bark, (0.5, 0.4))
    g = 1+size*0.22/np.mean([min(q.r) for q in clumps])
    for q in clumps:
        if q.r.x >= l1min: body(b, C, q, 1, grow=g*l1g, rough=0.11, src=S, drop=1.02, mat=cmat)
    cover(b, C, clumps, budgets[1], size*l1s, width, lift, pull, seed+1, S, mats=mats, **fk)
    p, r = trunk; m = min(2, len(r)-1); tube(c, [p[0], p[-1]], [r[m]*1.3, max(r[-1], r[m]*0.75)], 3, bark, (0.75, 0.5)); z0, z1 = z; ax = (C.c.x, C.c.y)
    if bands: discs(c, C, S, bands, 6, cmat or clumps[0].mat, ax, b, push)
    else: shell(c, C, S, z0, z1, sh[0], sh[1], cmat or clumps[0].mat, axis=ax, lods=b, phase=0.3, rough=rough, push=push)
    finish(name, (a, b, c), budgets, gain)

def area(q): a, b, c = q.r; return 4*math.pi*(((a*b)**1.6+(a*c)**1.6+(b*c)**1.6)/3)**(1/1.6)
def cover(L, crown, clumps, budget, size, width, lift, pull, seed, src=None, **kw):
    """Spends what is left of the triangle budget on leaf sprays, spread evenly over the clumps."""
    left = (budget-L.tris())//2; tot = sum(area(q) for q in clumps); nf = 1.6*left/tot
    if left < 1: return
    for _ in range(4):
        T = Lod(); rnd = random.Random(seed)
        for q in clumps: flakes(T, crown, q, max(1, round(area(q)*nf)), size, width, lift, pull, rnd, src=src, **kw)
        n = T.tris()//2
        if left*0.97 <= n <= left: break
        nf *= left*0.985/max(n, 1)
    fs = list(range(n)); random.Random(1).shuffle(fs); o = len(L.v); L.v += T.v; L.n += T.n; L.a += T.a
    for i in fs[:left]:
        for j in (2*i, 2*i+1): L.f.append(tuple(o+q for q in T.f[j])); L.m.append(T.m[j])
def spread(center, radii, n, rnd, r, zlim=(-0.6, 1.0), flat=0.75, mats=("leaf",), jag=0.14, inner=0.62, gap=1.0):
    """Clumps spread evenly over an egg; r = (min, max) clump radius."""
    out = []; i = 0; best = []
    P = []
    for d in fib(n, rnd):
        if zlim[0] <= d.z <= zlim[1]: P.append(d)
    for i, d in enumerate(P): q = rnd.uniform(*r)*(1.0-0.18*max(0, d.z)); c = V(center)+V((d.x*radii[0], d.y*radii[1], d.z*radii[2]))*inner*rnd.uniform(0.92, 1.1); out.append(Clump(c, (q, q*rnd.uniform(0.85, 1.05), q*flat*rnd.uniform(0.9, 1.1)), rnd.choice(mats), yaw=rnd.uniform(0, 180), tilt=rnd.uniform(-12, 12), jag=jag, seed=rnd.random()*50))
    return out

def tint(main="leaf", hi=None, lo="leaf_dark", ph=0.10, pl=0.10):
    """Leaf material by position: a few bright sprays on open tops, dark ones where it is shady."""
    def f(p, N, o, rnd):
        x = rnd.random()
        if hi and N.z > 0.1 and o > 0.5 and x < ph: return hi
        return lo if lo and x > 1-pl-(0.30 if o < 0.35 else 0) else main
    return f

def tree_oak():
    """Broad oak: short thick trunk, five heavy bent limbs, cloud-like crown wider than tall."""
    rnd = random.Random(11); T = [(0, 0, -0.5), (0.02, 0, 0.35), (0.08, 0.04, 1.6), (0.05, 0.1, 2.7), (-0.1, 0.1, 4.6)]
    tips = [(3.9, 0.7, 5.6), (1.2, 3.8, 6.2), (-3.3, 2.7, 5.4), (-3.6, -2.2, 6.3), (0.9, -3.9, 5.5), (0.2, 0.3, 9.6)]
    limbs = [(curve((0.05, 0.08, 1.9+0.22*i), t, (0.22*t[0], 0.22*t[1], -0.35), 3, rnd, 0.12), (0.27-0.015*i, 0.09)) for i, t in enumerate(tips[:5])]+[(curve((-0.05, 0.1, 4.0), tips[5], (0.3, -0.2, 0), 2), (0.27, 0.07))]
    cl = [Clump((x, y, z), (r, r*0.95, r*f), "leaf", yaw=y0, seed=i) for i, (x, y, z, r, f, y0) in enumerate((
        (4.2, 0.6, 5.9, 2.0, 0.72, 10), (1.5, 4.2, 6.3, 2.0, 0.7, 60), (-3.4, 3.1, 5.8, 1.95, 0.72, 30), (-4.2, -2.2, 6.4, 2.0, 0.7, 140), (0.8, -4.3, 5.9, 2.0, 0.72, 80), (1.0, 1.1, 11.0, 2.1, 0.74, 0), (3.4, 2.5, 8.6, 2.05, 0.72, 45),
        (-1.9, 3.1, 8.9, 2.0, 0.75, 100), (-3.4, 0.2, 9.4, 2.0, 0.74, 20), (2.8, -1.6, 9.6, 2.1, 0.74, 70), (-0.9, -3.4, 8.9, 1.95, 0.75, 0), (4.3, -2.6, 7.1, 1.7, 0.72, 0), (-5.2, 0.7, 6.0, 1.45, 0.75, 0), (4.0, 3.3, 5.6, 1.35, 0.75, 0), (-2.0, -4.2, 5.4, 1.3, 0.8, 0), (-1.0, -0.9, 11.2, 1.9, 0.75, 0), (0, 0.3, 7.4, 2.6, 0.9, 0)))]
    broadleaf("tree_oak", (T, (0.62, 0.46, 0.38, 0.36, 0.22)), limbs, cl, ((0, 0, 6.6), (6.2, 6.0, 6.0)), 1.25, (1800, 420, 70), seed=5, z=(3.9, 12.6), l1=5, mats=tint(), l1min=1.6, l1g=0.97, push=1.05)

def tree_beech():
    """Tall egg-shaped, dense crown on a smooth grey trunk that forks late; layered sprays, lighter green than the oak."""
    rnd = random.Random(4); T = [(0, 0, -0.5), (0, 0, 0.4), (0.05, 0, 2.6), (0.0, 0.1, 5.2), (-0.1, 0.05, 9.5)]
    tips = [(2.4, 1.0, 5.9), (-1.6, 2.4, 6.3), (-1.9, -2.0, 5.7), (1.4, -2.4, 6.8), (2.0, 1.9, 9.3), (-2.0, 0.6, 9.9)]
    limbs = [(curve((0.02, 0.05, 2.9+0.55*i), t, (0.12*t[0], 0.12*t[1], -0.35), 3, rnd, 0.08), (0.17-0.012*i, 0.05)) for i, t in enumerate(tips)]
    cl = []; i = 0
    for z, R_, n, r, f in ((4.9, 2.1, 4, 1.5, 0.75), (6.6, 2.95, 6, 1.65, 0.75), (8.8, 3.15, 6, 1.75, 0.8), (11.1, 2.5, 5, 1.75, 0.85), (13.45, 1.05, 3, 1.55, 0.90)):
        for j in range(n): a = TAU*(j+0.5*(i % 2))/n+rnd.uniform(-0.22, 0.22)+0.4*i; q = r*rnd.uniform(0.85, 1.14); d = R_*rnd.uniform(0.85, 1.12); cl.append(Clump((d*math.cos(a), d*math.sin(a), z+rnd.uniform(-0.45, 0.45)), (q, q, q*f), "leaf", seed=i*7+j, yaw=rnd.uniform(0, 180), tilt=rnd.uniform(-8, 8)))
        i += 1
    cl.append(Clump((0, 0, 8.6), (2.4, 2.4, 4.2), "leaf", seed=99))
    broadleaf("tree_beech", (T, (0.50, 0.36, 0.30, 0.25, 0.12)), limbs, cl, ((0, 0, 8.8), (4.7, 4.7, 6.2)), 1.1, (1700, 400, 70), bark="bark", seed=8, z=(3.7, 14.9), l1=3, mats=tint(lo="leaf_dark", pl=0.05), pull=(0, 0, -0.5), l1min=1.45, lift=0.40, l1g=0.95)

def tree_birch():
    """Slender white trunk with dark marks, airy crown of small hanging clumps on thin drooping twigs."""
    rnd = random.Random(12); T = [(0, 0, -0.5), (0.0, 0, 0.3), (0.1, 0.03, 3.0), (0.02, 0.12, 6.2), (0.22, 0.05, 9.2), (0.3, 0, 11.2)]; TR = (0.24, 0.185, 0.155, 0.12, 0.07, 0.02)
    def at(z):
        for p, q in zip(T, T[1:]):
            if z <= q[2]: t = (z-p[2])/(q[2]-p[2]); return V(p).lerp(V(q), t)
        return V(T[-1])
    limbs, cl = [], []
    for i in range(18):
        u = i/17; z = 3.7+u*6.9; a = i*2.4+rnd.uniform(-0.3, 0.3); d = 1.22*math.sin(math.pi*(0.16+0.74*u))**0.8*rnd.uniform(0.85, 1.2); p = at(z); e = p+V((d*math.cos(a), d*math.sin(a), 0.62))
        if i % 2 == 0: limbs.append((curve(p, e, (0, 0, 0.25), 2), (0.05-0.002*i, 0.015)))
        r = rnd.uniform(0.74, 0.98)*(1-0.22*u); cl.append(Clump(e+V((0.05*math.cos(a), 0.05*math.sin(a), -0.45)), (r, r*0.9, r*rnd.uniform(1.15, 1.45)), "leaf", seed=i, yaw=rnd.uniform(0, 180), tilt=rnd.uniform(-14, 14)))
    cl.append(Clump((0.32, 0, 11.0), (0.52, 0.52, 1.0), "leaf", seed=40)); cl.append(Clump((0.05, 0.1, 6.9), (0.8, 0.8, 2.6), "leaf", seed=42)); gold = (3, 11)
    def bm(p, N, o, rnd): return "leaf_yellow" if rnd.random() < (0.45 if any(cl[i].q(p) < 1.12 for i in gold) else 0.03) else "leaf"
    def marks(a):
        for i in range(12):
            z = 0.5+i*0.62+rnd.uniform(-0.2, 0.2); t = rnd.uniform(0, TAU); c = at(z); rr = np.interp(z, [q[2] for q in T], TR)*1.03; w = rnd.uniform(0.45, 0.95); h = rnd.uniform(0.05, 0.11)
            q = [c+V((rr*math.cos(t+u), rr*math.sin(t+u), v)) for u, v in ((-w, 0), (0, -h), (w, 0.02), (0, h))]; n = [V((math.cos(t+u), math.sin(t+u), 0)) for u in (-w, 0, w, 0)]; L = [q[1]+n[1]*rr*0.12, q[3]+n[3]*rr*0.12]; a.add([q[0], L[0], q[2], L[1]], n, 0.35, [(0, 1, 3), (1, 2, 3)], "bark_dark")
        tube(a, [(0, 0, -0.5), (0, 0, 0.42)], [0.27, 0.19], 7, "bark_dark", (0.5, 0.6), flare=0.3)
    broadleaf("tree_birch", (T, TR), limbs, cl, ((0.1, 0, 7.6), (2.7, 2.7, 4.9)), 0.66, (1300, 320, 60), bark="bark_birch", seed=3, z=(2.9, 12.0), sh=(6, 4), l1=0, seg=7, mats=bm, pull=(0, 0, -1.3), lift=0.27, width=0.6, l1min=0.70, l1g=0.93, push=1.08, extra=marks, twig="bark_dark", ao_dist=1.6)

def tree_poplar():
    """Lombardy poplar: narrow flame, all branches steep, crown almost down to the ground."""
    rnd = random.Random(6); T = [(0, 0, -0.5), (0, 0, 0.4), (0.04, 0, 2.2), (0.0, 0.05, 9.0), (0.05, 0, 16.5)]; cl = []; limbs = []
    prof = lambda z: 1.18*math.sin(math.pi*min(1, max(0, ((z-1.0)/17.2)))**0.72)**0.75
    for i in range(20):
        z = 2.7+i*0.735; a = i*2.4+rnd.uniform(-0.3, 0.3); R_ = prof(z); d = 0.52*R_; r = max(0.42, 0.62*R_)*rnd.uniform(0.9, 1.12); cl.append(Clump((d*math.cos(a), d*math.sin(a), z), (r, r, 1.25+0.5*R_), "leaf", seed=i, yaw=rnd.uniform(0, 90)))
        if i < 7: limbs.append((curve((0.03*math.cos(a), 0.03*math.sin(a), max(1.1, z-1.7)), (d*0.9*math.cos(a), d*0.9*math.sin(a), z), (0.10*math.cos(a), 0.10*math.sin(a), 0), 2), (0.10, 0.04)))
    cl.append(Clump((0.04, 0, 16.7), (0.42, 0.42, 1.3), "leaf", seed=77)); cl.append(Clump((0, 0, 9), (0.8, 0.8, 6.5), "leaf", seed=78))
    broadleaf("tree_poplar", (T, (0.42, 0.30, 0.26, 0.16, 0.04)), limbs, cl, ((0, 0, 8.5), (1.8, 1.8, 10)), 0.95, (1200, 300, 50), seed=2, z=(1.6, 18.0), sh=(4, 5), l1=0, mats=tint(pl=0.12), pull=(0, 0, 1.3), lift=0.22, width=0.55, l1min=0.55, rough=0.12, sky=0.1, l1g=0.90, gain=(0.82, 0.60))

def tree_apple():
    """Small orchard tree: short crooked trunk, low fork, round open crown with fruit."""
    rnd = random.Random(21); T = [(0, 0, -0.5), (0, 0, 0.15), (0.10, 0.02, 0.8), (0.02, 0.06, 1.35), (0.1, 0.0, 2.6)]; tips = [(1.25, 0.35, 2.45), (-0.5, 1.3, 2.5), (-1.25, -0.35, 2.35), (0.25, -1.25, 2.55)]
    limbs = [(curve((0.05, 0.04, 1.15+0.1*i), t, (0.25*t[0], 0.25*t[1], -0.12), 3, rnd, 0.05), (0.105, 0.035)) for i, t in enumerate(tips)]
    cl = [Clump((x, y, z), (r, r*0.95, r*0.78), "leaf", seed=i, yaw=i*50) for i, (x, y, z, r) in enumerate(((1.35, 0.35, 2.75, 0.86), (-0.55, 1.4, 2.8, 0.86), (-1.4, -0.4, 2.65, 0.9), (0.3, -1.4, 2.8, 0.86), (0.75, 0.95, 3.55, 0.86), (-0.8, 0.55, 3.7, 0.86), (-0.35, -0.75, 3.8, 0.88), (0.85, -0.5, 3.6, 0.8), (0.1, 0.1, 4.25, 0.8), (1.2, -1.0, 2.5, 0.62), (0, 0, 3.0, 1.1)))]
    def fruit(a, cr=[None]):
        n = 0
        for q in cl[:10]:
            for d in fib(7, rnd):
                p, N = q.at(d, 1.05)
                if n >= 14 or d.z > 0.25 or any(o is not q and o.q(p) < 1.1 for o in cl): continue
                n += 1; r = 0.075; P = [p+V(v)*r for v in ((1, 0, 0), (-0.5, 0.87, 0), (-0.5, -0.87, 0), (0, 0, 1), (0, 0, -1))]; a.add(P, [x-p for x in P], 1.0, [(0, 1, 3), (1, 2, 3), (2, 0, 3), (1, 0, 4), (2, 1, 4), (0, 2, 4)], "leaf_yellow")
    broadleaf("tree_apple", (T, (0.27, 0.19, 0.16, 0.15, 0.07)), limbs, cl, ((0, 0, 3.1), (2.3, 2.3, 1.9)), 0.55, (900, 250, 50), seed=9, z=(1.95, 5.0), sh=(6, 3), l1=4, mats=tint(pl=0.08), ao_dist=1.4, l1min=0.79, extra=fruit, l1g=0.94, push=1.08, gain=(0.82, 0.52))

# ------------------------------------------------------------------ conifers
def bough(L, p, a, l, w, slope, droop, mat, ao, rnd, tip=None):
    """Spruce branch: a pointed roof with two side fingers per side and a dark underside (10 triangles)."""
    c, s_ = math.cos(a), math.sin(a); D = V((c, s_, 0)); S = V((-s_, c, 0)); g = rnd.uniform(0.42, 0.78) if tip else 1.0
    def at(t, side=0.0, z=0.0): return V(p)+D*(l*t)+S*(side*w)+UP*(l*(slope*t-droop*4*t*(1-t)*0.5+0.16*t*t)+z)
    h = 0.17*w; f = lambda: rnd.uniform(0.85, 1.15); R_, M, T = at(0.0, 0, h), at(0.55, 0, h*0.9), at(1.0, 0, -0.02)
    P = [R_, M, T]; N = [UP+D*0.1, UP+D*0.35, UP*0.8+D*0.7]; A = [0.05, 0.50*(1+g)/2, g]
    for q in (1, -1): P += [at(0.42*f(), 0.52*q*f(), -h*1.3), at(0.50, 0.20*q, -h*0.2), at(0.80*f(), 0.42*q*f(), -h*1.5)]; N += [UP*0.8+S*q*0.7+D*0.3, UP+S*q*0.3+D*0.3, UP*0.7+S*q*0.6+D*0.6]; A += [0.75, 0.36, 0.92*g]
    F = [(0, 3, 4), (0, 4, 1), (1, 4, 5), (1, 5, 2), (0, 7, 6), (0, 1, 7), (1, 8, 7), (1, 2, 8)]; m = [mat, mat, tip or mat, tip or mat]*2; n0 = (P[4]-P[0]).cross(P[1]-P[0])
    if n0.z < 0: F = [t[::-1] for t in F]
    b = len(P); P += [at(0.05, 0, -h*0.5), at(0.62, 0.40, -h*1.5), at(0.62, -0.40, -h*1.5), at(0.95, 0, -h*0.6)]; N += [-UP*0.5+D*0.5]*4; A += [0.0, 0.32, 0.32, 0.5]; G = [(b, b+1, b+3), (b, b+3, b+2)]
    if (P[b+1]-P[b]).cross(P[b+3]-P[b]).z > 0: G = [t[::-1] for t in G]
    L.add(P, N, [min(1, x*ao) for x in A], F+G, m+[mat]*2)
def star(L, z, h, r, n, a0, mat, ao, under=True, drop=0.0, rnd=None, notch=0.66, light=0.6):
    """Whorl of a coarse spruce: a zigzag cone."""
    P = [V((0, 0, z+h))]; N = [UP]; A = [0.12*ao]
    for i in range(2*n):
        a = a0+math.pi*i/n; o = i % 2 == 0; q = (r*(rnd.uniform(0.9, 1.1) if rnd else 1)) if o else r*notch; P.append(V((q*math.cos(a), q*math.sin(a), z-(drop if o else 0)+(0 if o else h*(1-notch)*0.55)))); N.append(V((math.cos(a), math.sin(a), 1.1))); A.append((1.0 if o else 0.34)*ao)
    m = 2*n; F = [(0, 1+i, 1+(i+1) % m) for i in range(m)]; k_ = random.Random(int(z*977)); pick = [k_.random() < light for _ in range(n)]; M = [("leaf" if pick[((i+1)//2) % n] else mat) for i in range(m)]
    for i in range(n):
        if pick[i]: A[1+2*i] *= 0.62
    if under:
        b = len(P); P.append(V((0, 0, z+h*0.22))); N.append(-UP*0.6); A.append(0.0)
        for i in range(m): P.append(P[1+i].copy()); a = a0+math.pi*i/n; N.append(V((math.cos(a), math.sin(a), -0.6))); A.append(0.35*ao if i % 2 == 0 else 0.12*ao)
        F += [(b, b+1+(i+1) % m, b+1+i) for i in range(m)]; M += [mat]*m
    L.add(P, N, A, F, M)
def spruce(name, H, z0, R_, layers, per, budgets, seed, tr, power=0.9, l1=12, l2=(4, 6)):
    """Spruce: whorls of drooping boughs that overlap like skirts, shorter and flatter towards the top. z0 = height of the lowest tips."""
    rnd = random.Random(seed); a, b, c = Lod(), Lod(), Lod(); prof = lambda u: R_*max(0.0, 1-u)**power+0.10; sl = lambda u: -0.62+0.50*u+(1.6*(u-0.85) if u > 0.85 else 0); zl = z0+0.55*R_
    zs = [zl+(H-0.55-zl)*(1-(1-i/(layers-1))**1.15) for i in range(layers)]
    tube(a, [(0, 0, -0.5), (0, 0, 0.35), (0, 0, zl), (0, 0, H*0.6), (0, 0, H-0.35)], (tr*1.75, tr*1.2, tr, tr*0.5, 0.03), 7, "bark", (0.8, 0.2), flare=0.35)
    tube(a, [(0, 0, zl-0.75), (0, 0, zl-0.35), (0, 0, H*0.62), (0, 0, H-0.5)], (tr*1.02, prof(0.05)*0.42, prof(0.6)*0.42, 0.04), 6, "leaf_dark", (0.12, 0.25))
    for i, z in enumerate(zs):
        u = (z-zl)/(H-zl); n = max(4, round(per*(1-0.45*u))); a0 = i*0.9+rnd.uniform(-0.2, 0.2)
        for j in range(n): l = prof(u)*rnd.uniform(0.84, 1.16); bough(a, (0, 0, z+rnd.uniform(-0.14, 0.14)), a0+TAU*j/n+rnd.uniform(-0.12, 0.12), l, min(1.25*TAU*l*0.62/n, l*0.95), sl(u)+rnd.uniform(-0.08, 0.08), -0.10*(1-u), "leaf_dark", 0.80+0.20*u, rnd, "leaf" if rnd.random() < 0.72 else None)
    P = [V((0.17*math.cos(TAU*i/5), 0.17*math.sin(TAU*i/5), H-0.95)) for i in range(5)]+[V((0, 0, H))]; a.add(P, [V((p.x, p.y, 0.1)) for p in P[:5]]+[UP], [0.5]*5+[1.0], [(i, (i+1) % 5, 5) for i in range(5)], "leaf_dark")
    tube(b, [(0, 0, -0.5), (0, 0, zl)], (tr*1.4, tr), 4, "bark", (0.8, 0.4))
    for i in range(l1):
        u = 0.965*(1-(1-i/(l1-1))**1.25); z = zl+(H-0.95-zl)*u; r_ = prof(u)*1.08+0.05; star(b, z-0.52*r_*(1-0.7*u), r_*0.52*(1-0.7*u)+1.5*(H-zl)/l1*(1-0.45*u), r_, 7, i*0.9, "leaf_dark", 0.9+0.1*u, i < l1-5, 0.10*r_, rnd)
    tube(c, [(0, 0, -0.5), (0, 0, zl)], (tr*1.4, tr), 3, "bark", (0.8, 0.4)); m, n = l2
    for i in range(m):
        u = 0.93*i/m; z = zl+(H-zl)*u-0.55*prof(u)*(1-0.6*u); top = H if i == m-1 else z+(H-zl)/m*1.75; star(c, z, top-z, prof(u)*1.06, n, i*0.5, "leaf_dark", 0.9+0.1*u, False, 0.12*prof(u), None, 0.70)
    finish(name, (a, b, c), budgets, (0.80, 0.40))
def tree_spruce_a(): spruce("tree_spruce_a", 17.0, 1.5, 3.4, 18, 9, (1400, 350, 60), 3, 0.24)
def tree_spruce_b(): spruce("tree_spruce_b", 12.0, 0.35, 2.9, 16, 10, (1400, 350, 60), 8, 0.18, power=0.82, l1=12)

def tree_pine():
    """Scots pine: tall bare trunk with a slight bend, flat dark needle clouds on a few crooked limbs in the upper half."""
    rnd = random.Random(31); T = [(0, 0, -0.5), (0, 0, 0.35), (0.12, 0.02, 4.0), (-0.05, 0.10, 8.2), (0.16, 0.0, 11.8), (0.05, 0, 14.6)]; TR = (0.42, 0.29, 0.24, 0.20, 0.13, 0.05)
    data = ((1.9, 0.9, 9.5, 1.25), (-2.2, 0.5, 10.3, 1.35), (0.5, -2.2, 10.9, 1.3), (0.7, 2.2, 11.4, 1.25), (2.0, -0.7, 12.3, 1.25), (-1.5, -1.3, 12.7, 1.2), (-1.2, 1.4, 13.4, 1.15), (0.9, 0.5, 14.1, 1.2), (-0.2, -0.4, 15.0, 1.1), (-2.5, -1.5, 8.7, 0.85), (2.6, 0.2, 11.0, 0.85))
    cl = [Clump((x, y, z), (r*1.12, r*1.03, r*0.58), "leaf_dark", seed=i, yaw=i*37, tilt=rnd.uniform(-9, 9)) for i, (x, y, z, r) in enumerate(data)]; limbs = []
    for i, (x, y, z, r) in enumerate(data):
        if i == 8: continue
        zz = z-1.25-0.12*math.hypot(x, y); q = V((0.05, 0.05, zz)); limbs.append((curve(q, (x*0.9, y*0.9, z-0.18), (0.12*x, 0.12*y, -0.22), 2 if i > 5 else 3, rnd, 0.07), (0.10-0.004*i, 0.03)))
    limbs += [([(0.05, 0.05, 6.3), (0.85, -0.35, 6.55)], (0.05, 0.0)), ([(0.0, 0.08, 7.3), (-0.6, 0.55, 7.7)], (0.045, 0.0)), ([(0.08, 0.02, 5.0), (0.05, 0.62, 5.12)], (0.04, 0.0))]
    broadleaf("tree_pine", (T, TR), limbs, cl, ((0, 0, 11.6), (3.3, 3.3, 4.2)), 0.80, (1400, 350, 60), seed=4, z=(8.4, 16.0), sh=(6, 4), l1=3, seg=7, mats=lambda p, N, o, rnd: ("leaf", rnd.uniform(0.45, 0.80)) if rnd.random() < 0.72 else "leaf_dark", pull=(0, 0, 0.35), lift=0.42, width=0.58, l1min=0.8, ao_dist=1.5, sink=0.88, bao=0.75, gain=(1.35, 1.45), l1g=0.86, push=1.22, bands=((9.45, 1.0), (11.2, 1.05), (13.0, 1.05), (14.8, 1.1)))

def tree_dead():
    """Bare grey tree: twisted trunk, broken top, forked limbs that end in points."""
    rnd = random.Random(14); a, b, c = Lod(), Lod(), Lod(); T = [(0, 0, -0.5), (0.02, 0, 0.3), (0.12, 0.05, 1.9), (-0.08, 0.12, 3.6), (0.12, 0.02, 5.4), (0.05, -0.12, 7.0)]; TR = (0.40, 0.27, 0.205, 0.175, 0.13, 0.085)
    tube(a, T, TR, 7, "bark", (0.75, 0.95), flare=0.5); a.add([(0.05+0.085*math.cos(TAU*i/3), -0.12+0.085*math.sin(TAU*i/3), 6.98) for i in range(3)]+[(0.13, -0.16, 7.45)], [UP]*4, 0.9, [(0, 1, 3), (1, 2, 3), (2, 0, 3)], "bark")
    M = [((0.0, 0.05, 2.7), (1.9, 0.9, 4.7), 0.115), ((0, 0.1, 3.5), (-1.9, 0.5, 5.6), 0.11), ((0, 0.1, 4.2), (0.3, -1.9, 6.2), 0.10), ((0.1, 0.05, 5.1), (0.9, 1.4, 7.6), 0.09), ((0.08, 0, 5.8), (-0.9, -0.9, 8.3), 0.08), ((0.08, -0.05, 6.4), (0.75, -0.55, 9.0), 0.075)]
    for i, (p, q, r) in enumerate(M):
        pts = curve(p, q, (0.12*q[0], 0.12*q[1], -0.40), 3, rnd, 0.10); tube(a, pts, (r, r*0.72, r*0.45, 0.0), 5, "bark", (0.85, 1.0)); tube(b, [pts[0], pts[1], pts[-1]], (r*1.1, r*0.75, 0), 3, "bark", (0.8, 1.0))
        tube(c, [pts[0], pts[-1]], (r*1.7, 0.0), 3, "bark", (0.35, 0.6))
        for j in range(4 if i < 4 else 3):
            t = 1 if j < 2 else 2; o = pts[t].lerp(pts[t+1], rnd.uniform(0.15, 0.7)); d = (V(q)-V(p)).normalized(); e = (d*0.7+V((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.0, 0.9)))).normalized()*rnd.uniform(0.75, 1.25)*(1.15-0.12*j); tw = curve(o, o+e, V((rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1), -0.10)), 2); tube(a, tw, (r*0.40, r*0.28, 0), 3, "bark", (0.9, 1.0))
            if j < 2: tube(b, [o, o+e], (r*0.45, 0), 3, "bark", (0.9, 1.0))
    tube(b, [T[0], T[2], T[4], T[5]], (0.38, 0.215, 0.14, 0.03), 5, "bark", (0.6, 0.8)); tube(c, [T[0], T[2], T[5]], (0.36, 0.24, 0.0), 3, "bark", (0.35, 0.55)); finish("tree_dead", (a, b, c), (500, 160, 40))

# ------------------------------------------------------------------ bushes
def bush(name, clumps, crown, size, stems, z, seed, mats, budgets=(400, 120, 24), sh=(4, 3), l1n=5, **kw):
    a, b, c = Lod(), Lod(), Lod(); C = Crown(clumps, *crown, ao_dist=0.7)
    for p, r in stems: tube(a, p, r, 3, "bark", (0.5, 0.4))
    for q in clumps: body(a, C, q, 1, 0.42, grow=0.84)
    cover(a, C, clumps, budgets[0], size, kw.get("width", 0.65), kw.get("lift", 0.45), kw.get("pull", (0, 0, 0.35)), seed, mats=mats); S = Shade(a, 2500); g = 1+size*0.22/np.mean([min(q.r) for q in clumps])
    for p, r in stems[:3]:
        if len(stems) > 1: tube(b, [p[0], p[-1]], (r[0]*1.3, 0.0), 3, "bark", (0.4, 0.4))
    for q in sorted(clumps, key=lambda q: -q.r.x)[:l1n]: body(b, C, q, 1, grow=g*kw.get("l1g", 1.0), rough=0.10, src=lambda p, n: S(p, n, 0.25), drop=1.02)
    cover(b, C, clumps, budgets[1], size*1.5, kw.get("width", 0.65), kw.get("lift", 0.45), kw.get("pull", (0, 0, 0.35)), seed+1, lambda p, n: S(p, n, 0.25), mats=mats)
    shell(c, C, lambda p, n, r=0: S(p, n, 0.35), z[0], z[1], sh[0], sh[1], clumps[0].mat, axis=(C.c.x, C.c.y), lods=b, phase=0.4, rough=0.10, push=kw.get("push", 1.17)); finish(name, (a, b, c), budgets)
def bush_a():
    """Dense dark thorn bush, knee to head high."""
    cl = [Clump((x, y, z), (r, r*0.95, r*f), "leaf_dark" if i % 3 == 1 else "leaf", seed=i, yaw=i*40) for i, (x, y, z, r, f) in enumerate(((0.45, 0.10, 0.55, 0.56, 0.95), (-0.42, 0.28, 0.58, 0.54, 0.95), (-0.10, -0.48, 0.52, 0.54, 0.95), (0.05, 0.08, 1.05, 0.52, 0.9), (0.30, 0.52, 0.42, 0.42, 0.95), (-0.60, -0.28, 0.42, 0.42, 0.95), (0.52, -0.42, 0.42, 0.42, 1.0)))]
    bush("bush_a", cl, ((0, 0, 0.45), (1.05, 1.05, 1.1)), 0.34, [([(0, 0, -0.3), (0.1, 0, 0.4)], (0.05, 0.03))], (-0.05, 1.58), 3, tint(main="leaf", lo="leaf_dark", pl=0.30), l1g=0.92, push=1.15)
def bush_b():
    """Low spreading juniper-like bush with upright light sprays."""
    cl = [Clump((x, y, z), (r, r*0.9, r*f), "leaf", seed=i+20, yaw=i*55) for i, (x, y, z, r, f) in enumerate(((0.55, 0.12, 0.34, 0.48, 0.85), (-0.50, 0.30, 0.36, 0.48, 0.85), (-0.12, -0.52, 0.33, 0.48, 0.85), (0.02, 0.05, 0.60, 0.46, 0.85), (0.35, 0.60, 0.26, 0.36, 0.85), (-0.72, -0.30, 0.25, 0.36, 0.85), (0.55, -0.50, 0.26, 0.36, 0.85)))]
    bush("bush_b", cl, ((0, 0, 0.2), (1.1, 1.1, 0.85)), 0.32, [([(0, 0, -0.3), (0.05, 0, 0.3)], (0.05, 0.03))], (-0.05, 1.08), 5, tint(main="leaf", hi="leaf_yellow", ph=0.16, lo=None, pl=0), lift=0.62, pull=(0, 0, 1.0), width=0.42, l1g=0.87, push=1.22)
def bush_c():
    """Tall hazel: several stems from one root, airy leaf masses on top."""
    rnd = random.Random(2); cl = []; st = []
    for i in range(6): a = TAU*i/6+rnd.uniform(-0.25, 0.25); d = rnd.uniform(0.45, 0.68); z = (1.25, 1.7, 1.4, 1.85, 1.2, 1.6)[i]; r = rnd.uniform(0.40, 0.50); cl.append(Clump((d*math.cos(a), d*math.sin(a), z), (r, r*0.95, r*1.0), "leaf", seed=i+40, yaw=i*30)); st.append(([(0.10*math.cos(a), 0.10*math.sin(a), -0.3), (0.32*d*math.cos(a), 0.32*d*math.sin(a), 0.55), (0.9*d*math.cos(a), 0.9*d*math.sin(a), z-0.1)], (0.045, 0.035, 0.02)))
    cl.append(Clump((0.02, 0.03, 1.95), (0.42, 0.42, 0.44), "leaf", seed=50)); cl.append(Clump((0.25, -0.15, 0.85), (0.40, 0.40, 0.38), "leaf", seed=51))
    bush("bush_c", cl, ((0, 0, 1.35), (1.1, 1.1, 1.2)), 0.36, st, (-0.12, 2.4), 6, tint(main="leaf", lo="leaf_dark", pl=0.12), pull=(0, 0, -0.4))

# ------------------------------------------------------------------ small plants (lod0 only)
def blade(L, p, a, l, w, up, bend, mat, ao=(0.25, 1.0), n=3, wid=None, twist=0.0):
    """Leaf or frond seen from both sides: starts at p in direction a (radians), rises with `up`, bends over by `bend`. wid = width profile."""
    c, s_ = math.cos(a), math.sin(a); D = V((c, s_, 0)); S = V((-s_, c, 0)); wid = wid or [1.0, 0.9, 0.6, 0.0]; n = len(wid)-1; P, N, B, A, F = [], [], [], [], []; q = V(p); e = up
    for i, x in enumerate(wid):
        t = i/n; d = (D*math.cos(e)+UP*math.sin(e)); up_ = d.cross(S)*-1 if d.cross(S).z < 0 else d.cross(S); sd = (S*math.cos(twist*t)+up_*math.sin(twist*t)); nf = (up_*math.cos(twist*t)-S*math.sin(twist*t)); m = (nf+UP*0.35).normalized(); m2 = (-nf*0.8+UP*0.45).normalized(); sh = ao[0]+(ao[1]-ao[0])*t
        if x > 0: P += [q+sd*w*x/2, q-sd*w*x/2]; N += [m, m]; B += [m2, m2]; A += [sh, sh]
        else: P.append(q.copy()); N.append(m); B.append(m2); A.append(sh)
        q = q+d*(l/n); e -= bend/n
    for i in range(n):
        b = 2*i; F += [(b, b+1, b+2)] if wid[i+1] == 0 else [(b, b+1, b+3), (b, b+3, b+2)]
    if (P[1]-P[0]).cross(P[2]-P[0]).dot(N[0]) < 0: F = [f[::-1] for f in F]
    L.add(P+P, N+B, A+A, F+[tuple(len(P)+j for j in f[::-1]) for f in F], mat)
def spindle(L, p, d, l, r, mat, ao=(0.6, 1.0), seg=3, k_=0.45):
    """Ear, cob or bulb: double cone."""
    p, d = V(p), V(d).normalized(); x = perp(d); y = d.cross(x); P = [p]+[p+d*l*k_+(x*math.cos(TAU*i/seg)+y*math.sin(TAU*i/seg))*r for i in range(seg)]+[p+d*l]; N = [UP*0.6-d*0.4+V((0.01, 0, 0))]+[(q-p-d*l*k_).normalized()+UP*0.3 for q in P[1:-1]]+[d]
    L.add(P, N, [ao[0]]+[(ao[0]+ao[1])/2]*seg+[ao[1]], [(0, 1+(i+1) % seg, 1+i) for i in range(seg)]+[(1+i, 1+(i+1) % seg, seg+1) for i in range(seg)], mat)
def stalk(L, p, q, r, mat, ao=(0.3, 0.8)): tube(L, [p, q], (r, 0.0), 3, mat, ao)

def fern():
    rnd = random.Random(1); L = Lod()
    for i in range(7): blade(L, (0, 0, -0.02), i*2.4+rnd.uniform(-0.2, 0.2), rnd.uniform(0.70, 0.86), rnd.uniform(0.22, 0.27), rnd.uniform(1.05, 1.25), rnd.uniform(1.3, 1.7), "leaf", (0.10, 0.95), wid=[0.10, 1.0, 0.40, 0.86, 0.32, 0.58, 0.0])
    finish("fern", (L,), (160,))
def reeds():
    rnd = random.Random(2); L = Lod()
    for i in range(15): a = i*2.4; d = 0.42*math.sqrt((i+0.5)/15); h = rnd.uniform(1.15, 1.85); blade(L, (d*math.cos(a), d*math.sin(a), -0.05), a+rnd.uniform(-0.8, 0.8), h, 0.055, 1.40+rnd.uniform(-0.08, 0.08), rnd.uniform(0.25, 1.0), "leaf_yellow" if i % 5 == 0 else "leaf", (0.10, 1.0), wid=[0.9, 1.0, 0.0], twist=rnd.uniform(-0.6, 0.6))
    for i in range(4): a = 0.9+i*1.7; d = 0.10+0.07*i; h = 1.62+0.14*((i*2) % 4); p = V((d*math.cos(a), d*math.sin(a), 0)); q = p+V((0.10*math.cos(a), 0.10*math.sin(a), h)); stalk(L, p, q+V((0, 0, 0.12)), 0.012, "leaf"); tube(L, [q-V((0, 0, 0.26)), q-V((0, 0, 0.02))], (0.030, 0.026), 4, "bark", (0.8, 1.0)); L.add([q+V((0.026*math.cos(t), 0.026*math.sin(t), -0.02)) for t in (0, 2.1, 4.2)], [UP]*3, 1.0, [(0, 1, 2)], "bark")
    finish("reeds", (L,), (160,))
def corn():
    """Three plants in a clump: thick stem, long leaves that bend over, cob and tassel."""
    rnd = random.Random(3); L = Lod()
    for i, (x, y, h) in enumerate(((0.20, 0.06, 1.95), (-0.17, 0.17, 1.80), (-0.04, -0.23, 1.70))):
        p = V((x, y, 0)); t = V((x*1.15, y*1.15, h)); tube(L, [p-UP*0.05, t], (0.024, 0.0), 3, "leaf", (0.2, 0.9)); a0 = rnd.uniform(0, 6)
        for j in range(6): z = 0.30+j*0.255*h/1.9; blade(L, p.lerp(t, z/h), a0+j*math.pi+rnd.uniform(-0.5, 0.5), 0.86-0.07*abs(j-2), 0.115, 1.12+rnd.uniform(-0.12, 0.12), 1.45+rnd.uniform(-0.3, 0.3), "leaf", (0.15+0.09*j, 0.75+0.05*j), wid=[0.5, 1.0, 0.0])
        d = V((math.cos(a0+1.2), math.sin(a0+1.2), 0)); spindle(L, p+UP*(0.48*h)+d*0.02, d*0.45+UP, 0.24, 0.032, "leaf_yellow", (0.6, 1.0))
        for j in range(2): blade(L, t-UP*0.05, a0+j*2.6, 0.22, 0.045, 1.30, 0.4, "leaf_yellow", (0.8, 1.0), wid=[0.6, 0.0] if j else [0.7, 0.0])
    finish("corn", (L,), (160,))
def wheat_tuft():
    rnd = random.Random(4); L = Lod()
    for i in range(16):
        a = i*2.4; d = 0.27*math.sqrt((i+0.5)/16); h = rnd.uniform(0.68, 0.86); p = V((d*math.cos(a), d*math.sin(a), -0.03)); q = p+V((0.10*math.cos(a)+rnd.uniform(-0.04, 0.04), 0.10*math.sin(a)+rnd.uniform(-0.04, 0.04), h)); s_ = V((-math.sin(a+i), math.cos(a+i), 0))*0.012
        m = s_.normalized().cross((q-p).normalized()); L.add([p-s_, p+s_, q]*2, [m+UP*0.35]*3+[-m+UP*0.45]*3, [0.15, 0.15, 0.8]*2, [(0, 1, 2), (5, 4, 3)], "leaf_yellow"); spindle(L, q-UP*0.02, q-p+V((0.35*math.cos(a), 0.35*math.sin(a), 0))*0.6, 0.17, 0.0115, "leaf_yellow", (0.75, 1.0), k_=0.5)
    finish("wheat_tuft", (L,), (160,))
def grass_tuft():
    rnd = random.Random(5); L = Lod()
    for i in range(24): a = i*2.4+rnd.uniform(-0.3, 0.3); d = 0.20*math.sqrt((i+0.5)/24); blade(L, (d*math.cos(a), d*math.sin(a), -0.03), a, rnd.uniform(0.34, 0.58), 0.034, rnd.uniform(1.05, 1.45), rnd.uniform(0.6, 1.5), "leaf_yellow" if i % 6 == 0 else "leaf", (0.08, 1.0), wid=[1.0, 0.8, 0.0])
    finish("grass_tuft", (L,), (160,))
def flowers():
    """Meadow daisies: white petals round a yellow button, a few basal leaves."""
    rnd = random.Random(6); L = Lod()
    for i in range(7):
        a = i*2.4; d = 0.24*math.sqrt((i+0.4)/7); h = rnd.uniform(0.24, 0.42); p = V((d*math.cos(a), d*math.sin(a), -0.02)); q = p+V((0.07*math.cos(a), 0.07*math.sin(a), h)); stalk(L, p, q, 0.007, "leaf", (0.3, 0.8)); n = V((0.35*math.cos(a), 0.35*math.sin(a), 1)).normalized(); x = perp(n); y = n.cross(x); r_ = rnd.uniform(0.050, 0.064)
        P = [q]+[q+(x*math.cos(TAU*j/6)+y*math.sin(TAU*j/6))*r_+n*0.006 for j in range(6)]; L.add(P, [n]*7, [0.55]+[1.0]*6, [(0, 1+j, 1+(j+1) % 6) for j in range(6)], "bark_birch"); L.add([P[1], P[5], P[3]], [UP*0.4-n]*3, 0.7, [(0, 1, 2)], "bark_birch"); L.add([q+(x*math.cos(TAU*j/3)+y*math.sin(TAU*j/3))*0.020+n*0.004 for j in range(3)]+[q+n*0.018], [n+x*0.5, n-x*0.3+y*0.4, n-x*0.3-y*0.4, n], 1.0, [(0, 1, 3), (1, 2, 3), (2, 0, 3)], "leaf_yellow")
    for i in range(7): blade(L, (0.05*math.cos(i*0.9), 0.05*math.sin(i*0.9), -0.02), i*0.9+0.4, rnd.uniform(0.18, 0.27), 0.045, 0.85, 0.9, "leaf", (0.15, 0.9), wid=[0.4, 1.0, 0.0])
    finish("flowers", (L,), (160,))

# ------------------------------------------------------------------ rocks and dead wood
def chunk(size, F, seed, base=-0.12, flat=0.80, block=False):
    """Convex boulder cut from an ellipsoid by F planes (bmesh with n-gon faces). block: upright slab with a tilted top."""
    rnd = random.Random(seed); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=8.0*max(size)); S = V(size)/2; pl = [(V((0, 0, -1)), -base*size[2])]
    for d in fib(F-1, rnd):
        d = V((d.x, d.y, d.z+0.05)).normalized()
        if d.z < -0.55: d.z = -0.3; d.normalize()
        pl.append((d, V((d.x*S.x, d.y*S.y, d.z*S.z)).length*rnd.uniform(flat, 1.0)))
    if block:
        n = F-5; pl = pl[:1]; t0 = rnd.uniform(0, 1)
        for i in range(n): t = TAU*(i+t0)/n+rnd.uniform(-0.16, 0.16); d = V((math.cos(t), math.sin(t), rnd.uniform(-0.02, 0.16))).normalized(); pl.append((d, (abs(d.x)*S.x+abs(d.y)*S.y)*rnd.uniform(0.80, 0.94)))
        pl.append((V((rnd.uniform(-0.14, 0.14), rnd.uniform(-0.14, 0.14), 1)).normalized(), S.z*0.96)); t0 = rnd.uniform(0, 6)
        for i in range(3): t = t0+TAU*i/3+rnd.uniform(-0.5, 0.5); d = V((math.cos(t), math.sin(t), rnd.uniform(0.7, 1.4))).normalized(); pl.append((d, (abs(d.x)*S.x+abs(d.y)*S.y+abs(d.z)*S.z)*rnd.uniform(0.74, 0.86)))
    for n, q in pl:
        r_ = bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], plane_co=n*q, plane_no=n, clear_outer=True); e = [x for x in r_["geom_cut"] if isinstance(x, bmesh.types.BMEdge)]
        if e: bmesh.ops.contextual_create(bm, geom=e)
    bmesh.ops.dissolve_degenerate(bm, dist=min(size)*0.02, edges=bm.edges[:]); z0 = min(v.co.z for v in bm.verts); return bm
def rock(name, parts, budgets, moss=0.8, dist=1.2, seed=1):
    """parts: (size, planes, seed, position, yaw, tilt, kwargs). lod0 has bevelled edges and moss on level faces, lod1 the plain blocks, lod2 one hull."""
    k.reset(); root = k.empty(name); obs = [[], [], []]; rnd = random.Random(seed); big = max(p[0][0] for p in parts); hull = []
    for i, (size, F, sd, pos, yaw, tilt, kw) in enumerate(parts):
        M = Matrix.Translation(V(pos)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z') @ Matrix.Rotation(math.radians(tilt), 4, 'X'); bm = chunk(size, F, sd, **kw); bm.transform(M)
        for l in (0, 1):
            b = bm.copy()
            if l == 0:
                w = min(size)*0.055; bmesh.ops.bevel(b, geom=b.edges[:], offset=w, segments=1, profile=0.5, affect='EDGES', clamp_overlap=True); b.normal_update(); T = [f for f in b.faces if f.normal.z > moss and f.calc_area() > 0.010*big*big and f.calc_area() > 0.032*f.calc_perimeter()**2 and f.calc_center_median().z > 0.10*size[2]]
                me = bpy.data.meshes.new("r"); me.materials.append(k.mat("rock")); me.materials.append(k.mat("leaf")); cush = []
                for f in T:          # moss: flat cushions with a ragged edge that dips into the stone
                    c = f.calc_center_median(); n = f.normal.copy(); vs = [v.co.copy() for v in f.verts]; ring = []
                    for q0, q1 in zip(vs, vs[1:]+vs[:1]):
                        for t in ((0.0, 0.5) if (q1-q0).length > 0.30*max(size[:2]) else (0.0,)): q = q0.lerp(q1, t); ring.append(c+(q-c)*(rnd.uniform(0.72, 0.90) if t == 0 else rnd.uniform(0.74, 1.0))-n*0.012*min(size))
                    if len(ring) >= 4: cush.append((ring, c+n*0.022*min(size)))
                for f in b.faces: f.material_index = 0
                for ring, c in cush:
                    vr = [b.verts.new(q) for q in ring]; vc = b.verts.new(c)
                    for q0, q1 in zip(vr, vr[1:]+vr[:1]): b.faces.new((q0, q1, vc)).material_index = 1
            else: me = bpy.data.meshes.new("r"); me.materials.append(k.mat("rock"))
            bmesh.ops.triangulate(b, faces=b.faces[:]); bmesh.ops.dissolve_degenerate(b, dist=1e-3*min(size), edges=b.edges[:]); bmesh.ops.triangulate(b, faces=b.faces[:]); bmesh.ops.recalc_face_normals(b, faces=b.faces[:]); b.to_mesh(me); b.free(); o = bpy.data.objects.new("p", me); bpy.context.scene.collection.objects.link(o); obs[l].append(o)
        hull += [v.co.copy() for v in bm.verts]; bm.free()
    bm = bmesh.new(); [bm.verts.new(v) for v in hull]; h = bmesh.ops.convex_hull(bm, input=bm.verts[:]); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS'); me = bpy.data.meshes.new("r"); me.materials.append(k.mat("rock")); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new("p", me); bpy.context.scene.collection.objects.link(o); obs[2].append(o); T = []
    for l in range(3):
        o = k.join(obs[l], f"lod{l}") if len(obs[l]) > 1 else obs[l][0]; o.name = f"lod{l}"; t = sum(len(p.vertices)-2 for p in o.data.polygons)
        if t > budgets[l]:
            m = o.modifiers.new("d", 'DECIMATE'); m.ratio = budgets[l]/t*0.98; dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data = me
        k.attach(o, root) if o.parent is None else None; T.append(sum(len(p.vertices)-2 for p in o.data.polygons)); obs[l] = o
    k.solid(obs[1], "stone"); zt = max((obs[0].matrix_world @ v.co).z for v in obs[0].data.vertices); bb = [[(obs[0].matrix_world @ v.co)[i] for v in obs[0].data.vertices] for i in (0, 1)]
    k.check(required=["lod0", "lod1", "lod2"]); k.export_structure(os.path.join(OPT["out"] or OUT, name+".glb"), ao_dist=dist, ground=0.0, angle=25); print(f"[nature] {name}: "+" / ".join(map(str, T))+f" tris, {max(bb[0])-min(bb[0]):.2f} x {max(bb[1])-min(bb[1]):.2f} x {zt:.2f} m"); STATS[name] = T
    if any(t > b for t, b in zip(T, budgets)): print(f"[nature] {name}: BUDGET {budgets}")
def rock_small(): rock("rock_small", [((0.72, 0.60, 0.92), 14, 3, (0, 0, 0.05), 20, 0, {})], (200, 80, 30), dist=0.3)
def rock_medium(): rock("rock_medium", [((1.9, 1.65, 2.5), 15, 5, (-0.12, 0.05, 0.12), 0, 6, {}), ((1.1, 1.2, 1.25), 12, 8, (0.72, -0.45, 0.05), 40, 0, {})], (320, 80, 30), dist=0.7)
def rock_large(): rock("rock_large", [((3.6, 3.2, 5.7), 17, 11, (-0.35, 0.15, 0.30), 0, 5, {}), ((2.3, 2.1, 3.0), 14, 12, (1.35, -0.75, 0.15), 30, -8, {}), ((1.5, 1.9, 1.7), 12, 13, (-0.9, -1.35, 0.05), 70, 0, {}), ((1.0, 0.9, 0.9), 10, 14, (1.5, 1.3, 0.0), 10, 0, {})], (600, 80, 30), dist=1.4)
def rock_cliff():
    """Outcrop with a broken front: upright slabs of different height, a ledge and fallen blocks at the foot."""
    B = {"block": True}; rock("rock_cliff", [((5.2, 4.6, 16.2), 12, 21, (-0.4, 0.9, 0.0), 8, 2, B), ((4.2, 4.2, 12.0), 11, 22, (2.3, 0.5, 0.0), -14, -3, B), ((3.4, 3.8, 9.4), 11, 23, (-2.6, 0.2, 0.0), 24, 4, B), ((4.2, 2.8, 5.6), 11, 27, (0.7, -1.9, 0.0), 6, 3, B), ((2.2, 1.9, 2.3), 10, 25, (-2.2, -2.2, 0.0), 60, 0, {}), ((1.5, 1.3, 1.3), 9, 26, (3.0, -2.3, 0.0), 20, 0, {})], (600, 80, 30), dist=2.5, moss=0.85)

def dead_wood(name, build, wood, budget=200):
    k.reset(); root = k.empty(name); L = Lod(); build(L); me = bpy.data.meshes.new("lod0"); names = list(dict.fromkeys(L.m)); me.from_pydata(L.v, [], L.f)
    for n in names: me.materials.append(k.mat(n))
    for p, m in zip(me.polygons, L.m): p.material_index = names.index(m)
    o = bpy.data.objects.new("lod0", me); bpy.context.scene.collection.objects.link(o); k.attach(o, root); C = Lod(); wood(C); me = bpy.data.meshes.new("col_wood"); me.from_pydata(C.v, [], C.f); c = bpy.data.objects.new("col_wood", me); bpy.context.scene.collection.objects.link(c); k.attach(c, root)
    k.check(required=["lod0", "col_wood"]); k.export(os.path.join(OPT["out"] or OUT, name+".glb"), ao_dist=0.35, ground=0.0, angle=40); print(f"[nature] {name}: {L.tris()} tris, collision {C.tris()}"); STATS[name] = [L.tris()]
    if L.tris() > budget: print(f"[nature] {name}: BUDGET {budget}")
def cap(L, c, d, ring, mats, rise=0.0, rnd=None):
    """Sawn face: outer sapwood ring and darker heart, slightly uneven."""
    n = len(ring); d = V(d); inner = [V(c)+(q-V(c))*0.58+d*rise for q in ring]; b = [V(c)+d*rise*1.4]; L.add(ring, [d]*n, 1.0, [], mats[0]); o = len(L.v)-n; L.v += inner+b; L.n += [d]*(n+1); L.a += [1.0]*(n+1)
    for j in range(n): l = (j+1) % n; L.f += [(o+j, o+l, o+n+l), (o+j, o+n+l, o+n+j), (o+n+j, o+n+l, o+2*n)]; L.m += [mats[0], mats[0], mats[1]]
def stump():
    """Sawn-off trunk with root flares, a splinter edge and moss."""
    rnd = random.Random(3); n = 9; R0 = [0.40+0.13*(1 if j in (0, 3, 5, 7) else -0.35)+rnd.uniform(-0.02, 0.02) for j in range(n)]
    def go(L):
        P = []; Z = ((-0.25, 1.05), (0.03, 1.0), (0.17, 0.0), (0.50, -1.0))
        for z, w in Z:
            for j in range(n): t = TAU*j/n; q = R0[j]*w if w > 0.5 else (0.345+0.25*(R0[j]-0.4) if w == 0 else 0.315+0.10*(R0[j]-0.4)); zz = z+(0.05*math.cos(t-0.7)+(0.055 if j in (2, 3) else 0) if w < 0 else 0); P.append(V((q*math.cos(t), q*math.sin(t), zz)))
        L.add(P, [V((p.x, p.y, 0.2)) for p in P], 1.0, [f for i in range(3) for j in range(n) for f in ((i*n+j, i*n+(j+1) % n, (i+1)*n+(j+1) % n), (i*n+j, (i+1)*n+(j+1) % n, (i+1)*n+j))], ["leaf" if (i, j, h) in ((1, 0, 0), (1, 0, 1), (1, 8, 0), (0, 0, 1), (1, 4, 0), (1, 4, 1), (2, 4, 0), (1, 5, 1)) else "bark" for i in range(3) for j in range(n) for h in (0, 1)])
        ring = [P[3*n+j].copy() for j in range(n)]; cap(L, sum(ring, V())/n, UP, ring, ("wood_light", "wood"), -0.012)
    def col(C):
        tube(C, [(0, 0, -0.25), (0, 0, 0.12), (0, 0, 0.51)], (0.46, 0.40, 0.33), 7); b = len(C.v)-7; C.f.append(tuple(range(b, b+7))); C.m.append("bark")
    dead_wood("stump", go, col)
def log():
    """Fallen trunk, 5 m along Y, sawn at both ends, with two branch stubs and moss on top."""
    rnd = random.Random(8); n = 8; pts = [V((0.03, -2.5, 0.30)), V((-0.05, -0.9, 0.27)), V((0.02, 0.8, 0.285)), V((0.07, 2.5, 0.25))]; R_ = (0.30, 0.285, 0.265, 0.235)
    def go(L):
        P = []
        for p, q in zip(pts, R_): P += [p+V((math.cos(TAU*j/n+0.2), 0, math.sin(TAU*j/n+0.2)))*q*rnd.uniform(0.94, 1.05) for j in range(n)]
        F = [f for i in range(3) for j in range(n) for f in ((i*n+j, (i+1)*n+j, (i+1)*n+(j+1) % n), (i*n+j, (i+1)*n+(j+1) % n, i*n+(j+1) % n))]; L.add(P, [(p-pts[i//n]) for i, p in enumerate(P)], 1.0, F, "bark")
        cap(L, pts[0], V((0, -1, 0)), [P[j].copy() for j in range(n)], ("wood_light", "wood"), 0.0); cap(L, pts[3], V((0, 1, 0)), [P[3*n+j].copy() for j in range(n)][::-1], ("wood_light", "wood"), 0.0)
        for p, d, l, r in (((-0.02, -0.5, 0.42), (0.55, 0.45, 0.75), 0.42, 0.075), ((0.05, 1.3, 0.36), (-0.8, 0.35, 0.45), 0.36, 0.065)):
            d = V(d).normalized(); b = len(L.v); tube(L, [V(p), V(p)+d*l], (r*1.25, r*0.8), 5, "bark", (1, 1)); e = [L.v[-5+j].copy() for j in range(5)]; L.add(e, [d]*5, 1.0, [(0, 1, 2), (0, 2, 3), (0, 3, 4)], "wood_light")
        for y, w, l, x in ((-1.6, 0.17, 0.62, 0.05), (0.35, 0.15, 0.5, -0.07), (1.95, 0.13, 0.42, 0.04)):          # moss along the top
            q = np.interp(y, [p.y for p in pts], R_); c = V((x+np.interp(y, [p.y for p in pts], [p.x for p in pts]), y, np.interp(y, [p.y for p in pts], [p.z for p in pts]))); e = [c+V((math.sin(math.sin(t)*w/q)*q*0.97, l*math.cos(t)*rnd.uniform(0.8, 1.15), math.cos(math.sin(t)*w/q*1.5)*q*0.97)) for t in np.arange(7)*TAU/7]; f = [(j, (j+1) % 7, 7) for j in range(7)]; L.add(e+[c+UP*(q+0.025)], [UP]*8, 1.0, [t[::-1] for t in f], "leaf")
    def col(C):
        tube(C, [pts[0], pts[1], pts[3]], (0.30, 0.285, 0.235), 7); b = len(C.v); C.f += [tuple(range(b-21, b-14))[::-1], tuple(range(b-7, b))]; C.m += ["bark"]*2
    dead_wood("log", go, col)

MODELS = {f.__name__: f for f in (tree_oak, tree_beech, tree_birch, tree_poplar, tree_apple, tree_spruce_a, tree_spruce_b, tree_pine, tree_dead, bush_a, bush_b, bush_c, fern, reeds, corn, wheat_tuft, grass_tuft, flowers, rock_small, rock_medium, rock_large, rock_cliff, stump, log)}
def main():
    a = sys.argv[1:]; OPT["out"] = next((x[6:] for x in a if x.startswith("--out=")), None); names = [x for x in a if not x.startswith("--")] or list(MODELS)
    for n in names: MODELS[n]()
if __name__ == "__main__": main()
