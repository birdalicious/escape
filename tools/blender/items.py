"""Small things you find, carry and use -> assets/models/items/   (bpython tools/blender/items.py [name ...])
Origin = bottom centre, everything rests on z = 0. The interesting side faces +Y, or up when the thing lies down
(top edge towards +Y). Only item_map_open faces -Y, towards whoever holds it."""
import math, os, random, sys
from math import cos, sin, pi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as k
import gear as g
from gear import V, T, R, put, grp, raw, flat, tubeloop, bandloop, rollend, sbox, cbox, tab, bolt, rod, slab, disc, ringloop, cord, basis, lerp, lin, curve, buckle, slider, coil, stripes
from mathutils import Matrix, Euler

def lay(parts, h=0.0, z=0.0, y=0.0):
    """Things modelled upright (front +Y, standing on z = 0, h tall) laid on their back: front up, top towards +Y."""
    M = Matrix.Translation((0, y-h/2, z)) @ Euler((R(90), 0, pi)).to_matrix().to_4x4(); return [put(o, M) for o in parts]

def turn(parts, deg, loc=(0, 0, 0)): M = Matrix.Translation(loc) @ Euler((0, 0, R(deg))).to_matrix().to_4x4(); return [put(o, M) for o in parts]

def done(name, q, budget=2500, ao=0.04, extra=None, nodes=()): g.finish(name, q, folder="items", budget=budget, ao=ao, extra=extra, nodes=nodes)

def marker(name, loc):
    def f(root): k.attach(k.empty(name, loc), root); return [name]
    return f

# ------------------------------------------------------------------ printed paper
class Paper:
    """Folded sheet: grid of corner points; decals are clipped to the panels so they follow every crease."""
    def __init__(self, U, W, fn): self.U, self.W, self.G = U, W, [[V(fn(u, v)) for v in W] for u in U]
    def cell(self, i, j, u, v, o):
        U, W, G = self.U, self.W, self.G; a, b_ = (u-U[i])/(U[i+1]-U[i]), (v-W[j])/(W[j+1]-W[j]); p = G[i][j].lerp(G[i+1][j], a).lerp(G[i][j+1].lerp(G[i+1][j+1], a), b_)
        n = (G[i+1][j]-G[i][j]).cross(G[i][j+1]-G[i][j]).normalized(); return p+n*o
    def sheet(self, front="plaster", back="white"):
        """back=None: one side only (stuck on something)."""
        vs = []; fs = []; nu, nv = len(self.U), len(self.W)
        for i in range(nu-1):
            for j in range(nv-1):
                c = [(i, j), (i+1, j), (i+1, j+1), (i, j+1)]; m = len(vs); vs += [self.cell(i, j, self.U[a], self.W[b_], 0) for a, b_ in c]; fs.append((m, m+1, m+2, m+3))
        o = [raw("paper", vs, fs, front)]
        if back: o.append(raw("paperb", vs, [tuple(reversed(f)) for f in fs], back))
        return o
    def decal(self, polys, material, o=0.0006):
        """polys: convex-ish outlines in (u, v)."""
        vs = []; fs = []
        def clip(P, ax, lim, keep_low):
            out = []; inside = lambda q: (q[ax] <= lim) if keep_low else (q[ax] >= lim)
            for i in range(len(P)):
                a, b_ = P[i-1], P[i]; ia, ib = inside(a), inside(b_)
                if ia != ib: t = (lim-a[ax])/(b_[ax]-a[ax]); out.append((lerp(a[0], b_[0], t), lerp(a[1], b_[1], t)))
                if ib: out.append(b_)
            return out
        for P in polys:
            area = sum(P[i-1][0]*P[i][1]-P[i][0]*P[i-1][1] for i in range(len(P))); P = list(P) if area > 0 else list(reversed(P))
            for i in range(len(self.U)-1):
                for j in range(len(self.W)-1):
                    Q = P
                    for ax, lim, low in ((0, self.U[i], False), (0, self.U[i+1], True), (1, self.W[j], False), (1, self.W[j+1], True)):
                        Q = clip(Q, ax, lim, low) if Q else Q
                    if len(Q) >= 3: m = len(vs); vs += [self.cell(i, j, u, v, o) for u, v in Q]; fs.append(tuple(range(m, m+len(Q))))
        return raw("decal", vs, fs, material)
    def line(self, pts, w, material, o=0.0008, dash=False):
        q = []
        for i, (a, b_) in enumerate(zip(pts, pts[1:])):
            if dash and i % 2: continue
            d = V((b_[0]-a[0], b_[1]-a[1])); 
            if d.length < 1e-6: continue
            d.normalize(); n = V((-d.y, d.x))*w/2; e = d*w*0.25; q.append([(a[0]-e.x+n.x, a[1]-e.y+n.y), (a[0]-e.x-n.x, a[1]-e.y-n.y), (b_[0]+e.x-n.x, b_[1]+e.y-n.y), (b_[0]+e.x+n.x, b_[1]+e.y+n.y)])
        return self.decal(q, material, o)

def spl(pts, n): return [V(tuple(p)) for p in g.spline([tuple(q) for q in pts], n)]
def lump(cx, cy, r, seed, n=11, sq=1.0):
    rnd = random.Random(seed); return [(cx+r*rnd.uniform(0.72, 1.12)*cos(2*pi*i/n), cy+sq*r*rnd.uniform(0.72, 1.12)*sin(2*pi*i/n)) for i in range(n)]
def wave(pts, n=4): return [(p.x, p.y) for p in spl([V((a, b_, 0)) for a, b_ in pts], n)]
def ringpts(cx, cy, r, n=14, sq=1.0, ph=0.0): return [(cx+r*cos(2*pi*i/n+ph), cy+sq*r*sin(2*pi*i/n+ph)) for i in range(n+1)]

def cartography(S, w, h, seed=1, dens=1.0):
    """Terrain print in metres from the lower left corner of a w x h sheet: woods, lake, river, contours, roads, houses, grid."""
    rnd = random.Random(seed); q = []; sc = min(w, h)/0.36
    woods = [lump(w*x, h*y, r*sc, seed*10+i, 15) for i, (x, y, r) in enumerate(((0.16, 0.76, 0.055), (0.24, 0.62, 0.040), (0.46, 0.84, 0.042), (0.82, 0.30, 0.060), (0.70, 0.17, 0.040), (0.30, 0.18, 0.038), (0.90, 0.80, 0.034)))]
    q.append(S.decal(woods, "leaf", 0.0004)); q.append(S.decal([lump(w*0.60, h*0.56, 0.036*sc, seed+77, 12, 0.7)], "blue", 0.0005))
    q.append(S.line(wave([(0.0, h*0.42), (w*0.14, h*0.40), (w*0.27, h*0.47), (w*0.42, h*0.47), (w*0.56, h*0.57), (w*0.68, h*0.62), (w*0.80, h*0.74), (w, h*0.70)], 3), 0.0042*sc, "blue", 0.0006))
    for i in range(3): q.append(S.line(ringpts(w*0.80, h*0.52, (0.020+0.016*i)*sc, 12, 0.8, i), 0.0016*sc, "wood_light", 0.0005))
    for i in range(3): q.append(S.line(ringpts(w*0.38, h*0.33, (0.012+0.013*i)*sc, 10, 0.9, i*0.7), 0.0016*sc, "wood_light", 0.0005))
    for i in range(1, 6): q.append(S.line([(w*i/6, 0), (w*i/6, h)], 0.0009*sc, "concrete", 0.0003))
    for i in range(1, 4): q.append(S.line([(0, h*i/4), (w, h*i/4)], 0.0009*sc, "concrete", 0.0003))
    q.append(S.line(wave([(w*0.06, 0), (w*0.12, h*0.22), (w*0.30, h*0.30), (w*0.50, h*0.36), (w*0.55, h*0.72), (w*0.64, h*0.88), (w*0.66, h)], 3), 0.0040*sc, "red", 0.0009))
    q.append(S.line(wave([(0, h*0.88), (w*0.20, h*0.88), (w*0.36, h*0.72), (w*0.54, h*0.70), (w*0.74, h*0.42), (w, h*0.44)], 3), 0.0030*sc, "orange", 0.0008))
    houses = []
    for cx, cy, n in ((0.52, 0.38, 6), (0.56, 0.74, 5), (0.15, 0.28, 3), (0.74, 0.46, 3)):
        for i in range(n): x, y, a, s = w*cx+rnd.uniform(-0.024, 0.024)*sc, h*cy+rnd.uniform(-0.020, 0.020)*sc, rnd.uniform(0, 1.5), rnd.uniform(0.0030, 0.0050)*sc; houses.append([(x+s*1.5*cos(a+b_)*(1 if e else 0.8), y+s*1.5*sin(a+b_)*(1 if e else 0.8)) for e, b_ in enumerate((0, 1.2, pi, pi+1.2))])
    q.append(S.decal(houses, "black", 0.0010)); return q

def item_map():
    """Map folded into a concertina, last panel lifting."""
    k.reset(); q = []; W, L = 0.125, 0.205; x0 = W/2; zig = [(-x0, 0.0010), (x0, 0.0030), (-x0, 0.0085), (x0, 0.0115), (-x0, 0.0180), (x0, 0.0215), (-x0, 0.0290), (x0*0.96, 0.0330)]
    for i, (a, b_) in enumerate(zip(zig, zig[1:])): f = (lambda u, v, a=a, b_=b_: (lerp(a[0], b_[0], u), lerp(-L/2, L/2, v), lerp(a[1], b_[1], u))); S = Paper([0, 1], [0, 1], f); q += S.sheet("plaster", "plaster")
    # cover: folded edges rounded, printed panel with a blank title box
    top = Paper([0, W*0.5, W], [0, L], lambda u, v: (lerp(-x0, x0*0.96, u/W), v-L/2, 0.0300+0.0040*u/W+0.0025*sin(pi*u/W))); q += top.sheet("polymer_green", "plaster"); q.append(top.decal([[(0.012, 0.128), (W-0.012, 0.128), (W-0.012, 0.188), (0.012, 0.188)]], "plaster", 0.0006)); q.append(top.decal([[(0.022, 0.150), (W-0.022, 0.150), (W-0.022, 0.166), (0.022, 0.166)]], "red", 0.0010)); q.append(top.line([(0.012, 0.030), (W-0.012, 0.030)], 0.004, "plaster", 0.0006)); q.append(top.line([(0.012, 0.040), (W-0.012, 0.040)], 0.0015, "plaster", 0.0006))
    # half-open outer panel with the print
    cr = 0.55; op = Paper([0, W*0.5, W], [0, L*0.5, L], lambda u, v: (x0*0.96+u*cos(cr)*0.95, v-L/2+0.004*u/W, 0.0335+(u*sin(cr)*0.9)*(1-0.25*u/W)-0.0015*(v > 0.1))); q += op.sheet("plaster", "polymer_green")
    q.append(op.decal([lump(0.030, 0.050, 0.026, 3, 14), lump(0.092, 0.165, 0.028, 5, 14)], "leaf", 0.0005)); q.append(op.line(wave([(0, 0.110), (0.040, 0.100), (0.080, 0.125), (W, 0.110)], 3), 0.0040, "blue", 0.0007)); q.append(op.line(wave([(0.060, 0), (0.056, 0.070), (0.078, 0.120), (0.050, 0.170), (0.056, L)], 3), 0.0034, "red", 0.0009)); q.append(op.line(ringpts(0.092, 0.060, 0.016, 10), 0.0014, "wood_light", 0.0006)); q.append(op.line(ringpts(0.092, 0.060, 0.008, 8), 0.0014, "wood_light", 0.0006))
    for x in (W/3, 2*W/3): q.append(op.line([(x, 0), (x, L)], 0.0008, "concrete", 0.0004))
    for y in (L/4, L/2, 3*L/4): q.append(op.line([(0, y), (W, y)], 0.0008, "concrete", 0.0004))
    for o in q: put(o, Matrix.Translation((-0.028, 0, 0)))
    done("item_map", q)

def item_map_open():
    """Map held open in both hands: 0.50 x 0.36, creased, printed side towards -Y and tilted up to the reader."""
    k.reset(); q = []; W, H = 0.50, 0.36; tilt = 28; U = lin(0, W, 6); Z = lin(0, H, 3)
    def at(u, v):
        x = u-W/2; i, j = round(u/(W/6)), round(v/(H/3)); d = 0.0055*(1 if i % 2 else -1)+0.0030*(1 if j % 2 else -1)-0.030*(1-(x/(W/2))**2)*0.7+0.016*abs(x/(W/2))**3; c, s = cos(R(tilt)), sin(R(tilt)); y = -d; return V((x, v*s+y*c, v*c-y*s+0.004))
    S = Paper(U, Z, lambda u, v: at(u, v)); q += S.sheet("plaster", "white"); q += cartography(S, W, H, 1)
    q.append(S.line([(0.006, 0.006), (W-0.006, 0.006), (W-0.006, H-0.006), (0.006, H-0.006), (0.006, 0.006)], 0.0014, "black", 0.0010))
    # legend, compass rose, pencil marks of the previous owner
    q.append(S.decal([[(0.386, 0.014), (0.488, 0.014), (0.488, 0.062), (0.386, 0.062)]], "white", 0.0012)); q.append(S.line([(0.386, 0.014), (0.488, 0.014), (0.488, 0.062), (0.386, 0.062), (0.386, 0.014)], 0.0010, "black", 0.0014))
    for i, m in enumerate(("red", "orange", "blue")): q.append(S.line([(0.394, 0.024+i*0.013), (0.414, 0.024+i*0.013)], 0.0030, m, 0.0015)); q.append(S.line([(0.420, 0.024+i*0.013), (0.476-0.012*i, 0.024+i*0.013)], 0.0018, "concrete_dark", 0.0015))
    c = (0.040, 0.050); q.append(S.decal([[(c[0]-0.007, c[1]), (c[0], c[1]-0.004), (c[0]+0.007, c[1]), (c[0], c[1]+0.030)]], "black", 0.0013)); q.append(S.decal([[(c[0]-0.007, c[1]), (c[0], c[1]+0.004), (c[0]+0.007, c[1]), (c[0], c[1]-0.024)]], "red", 0.0012)); q.append(S.line(ringpts(c[0], c[1], 0.018, 12), 0.0012, "black", 0.0012))
    q.append(S.line(ringpts(0.262, 0.136, 0.034, 16, 0.9), 0.0032, "red", 0.0016)); q.append(S.line([(0.108, 0.262), (0.132, 0.286)], 0.0040, "red", 0.0016)); q.append(S.line([(0.108, 0.286), (0.132, 0.262)], 0.0040, "red", 0.0016)); q.append(S.line(wave([(0.236, 0.162), (0.200, 0.200), (0.170, 0.215), (0.136, 0.262)], 4), 0.0028, "red", 0.0016, dash=True))
    done("item_map_open", q)

# ------------------------------------------------------------------ instruments
def item_compass():
    """Lensatic field compass, lid open with sighting wire."""
    k.reset(); q = []; m = "polymer_green"; q.append(k.box("base", (0.070, 0.078, 0.014), (0, -0.004, 0.0075), m, 0.005, 2)); q.append(k.lathe("house", [(0.0345, 0.012), (0.0345, 0.020), (0.0325, 0.0225), (0.0300, 0.0225), (0.0295, 0.0180), (0.0, 0.0180)], (0, -0.002, 0), 'z', "metal_dark", 24, close=False))
    c = V((0, -0.002, 0.0185)); up = lambda ob, x=0.0, y=0.0, z=0.0, a=0.0: put(ob, Matrix.Translation(c+V((x, y, z))) @ Euler((0, 0, R(a))).to_matrix().to_4x4() @ basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0, 0))))
    card = [k.lathe("dialf", [(0.0288, 0.0182), (0.0, 0.0184)], (0, -0.002, 0), 'z', "black", 20, close=False)]
    for i in range(16):
        a = 2*pi*i/16; card.append(up(tab(0.0022 if i % 4 else 0.0034, 0.0007, 0.0042 if i % 4 else 0.0070, "white"), 0.0245*sin(a), 0.0245*cos(a), 0, -360*i/16))
    for i in range(20): a = 2*pi*i/20; q.append(put(tab(0.0052, 0.0022, 0.0064, "metal_dark"), basis(V((cos(a), sin(a), 0)), V((0, 0, 1)), V((0.0342*cos(a), -0.002+0.0342*sin(a), 0.0166)))))
    # the whole card is the node `dial`: turn it about Blender Z (Godot Y) so that the red needle finds north
    nd = lambda pts, mat, z: up(slab(pts, 0.0010, mat, 0.0002), 0, 0, z, 0); card.append(nd([(-0.0050, 0.0), (0.0050, 0.0), (0.0, 0.0205)], "red", 0.0012)); card.append(nd([(-0.0050, 0.0), (0.0, -0.0205), (0.0050, 0.0)], "white", 0.0012)); card.append(up(bolt(0.0030, 0.0030, (0, 0, 0), "brass", 8), 0, 0, 0.0012)); q.append(k.lathe("glass", [(0.0300, 0.0225), (0.018, 0.0236), (0.0, 0.0240)], (0, -0.002, 0), 'z', "glass", 18, close=False))
    # lid: frame with a wire down the slot
    L = Matrix.Translation((0, 0.036, 0.0150)) @ Euler((R(-14), 0, 0)).to_matrix().to_4x4(); w, h, t = 0.066, 0.074, 0.0065
    for x, z, sx, sz in ((-0.0245, h/2, 0.017, h), (0.0245, h/2, 0.017, h), (0, 0.010, 0.034, 0.020), (0, h-0.009, 0.034, 0.018)): q.append(put(k.box("lid", (sx, t, sz), (x, 0, z), m, 0.0022, 1), L))
    q.append(put(rod(0.0009, h-0.030, (0, 0, h/2), 'z', "black", 5, 0.0002), L)); q.append(put(k.lathe("dots", [(0.0026, 0), (0.0, 0.0008)], (0, -t/2-0.0002, 0.0085), 'y', "white", 8, close=False), L @ T(0, 0, 0, 0, 0, 0)))
    q.append(rod(0.0036, 0.060, (0, 0.0355, 0.0145), 'x', "brass", 8, 0.0008))
    # rear sight arm and thumb loop
    A = Matrix.Translation((0, -0.041, 0.0155)) @ Euler((R(38), 0, 0)).to_matrix().to_4x4(); q.append(put(k.box("arm", (0.020, 0.0050, 0.026), (0, 0, 0.013), m, 0.0018, 1), A)); q.append(put(rod(0.0072, 0.0072, (0, 0, 0.030), 'y', "metal_dark", 12, 0.0012), A)); q.append(put(rod(0.0046, 0.0078, (0, 0, 0.030), 'y', "lens", 10, 0.0006), A))
    q.append(put(ringloop(0.0175, 0.0052, "metal_dark", 14, 6), Matrix.Translation((0, -0.056, 0.0075)) @ Euler((R(90), 0, 0)).to_matrix().to_4x4())); done("item_compass", q, ao=0.02, nodes=[("dial", card, tuple(c))])

def item_gps():
    """Rugged hand-held satnav lying on its back, map on the display."""
    k.reset(); q = []; W, H, D_ = 0.072, 0.165, 0.034; q.append(k.box("body", (W, D_, H), (0, D_/2, H/2), "polymer_black", 0.009, 2)); q += [k.box("rail", (0.010, D_*0.74, H*0.62), (s*(W/2-0.001), D_/2, H*0.50), "orange", 0.0035, 1) for s in (-1, 1)]
    q.append(tab(0.060, 0.0030, 0.072, "metal_dark", (0, D_-0.0004, 0.104))); q.append(tab(0.050, 0.0014, 0.060, "blue", (0, D_+0.0024, 0.104)))
    f = Paper([0, 0.050], [0, 0.060], lambda u, v: (0.025-u, D_+0.0040, 0.074+v)); q.append(f.decal([lump(0.012, 0.045, 0.010, 4, 8), lump(0.038, 0.016, 0.011, 9, 8)], "green", 0.0002)); q.append(f.line(wave([(0.002, 0.012), (0.018, 0.022), (0.030, 0.034), (0.048, 0.050)], 3), 0.0024, "orange", 0.0005)); q.append(f.line([(0.002, 0.034), (0.020, 0.030), (0.048, 0.024)], 0.0016, "white", 0.0004)); q.append(f.decal([[(0.0230, 0.0225), (0.0265, 0.0245), (0.0300, 0.0225), (0.0265, 0.0320)]], "red", 0.0008)); q.append(tab(0.0515, 0.0026, 0.0615, "glass", (0, D_+0.0026, 0.104)))
    q.append(put(slab(disc(0.0150, 14), 0.0035, "metal_dark", 0.0012), T(0, D_-0.0008, 0.044))); q.append(put(slab([(-0.0042, -0.0115), (0.0042, -0.0115), (0.0042, -0.0042), (0.0115, -0.0042), (0.0115, 0.0042), (0.0042, 0.0042), (0.0042, 0.0115), (-0.0042, 0.0115), (-0.0042, 0.0042), (-0.0115, 0.0042), (-0.0115, -0.0042), (-0.0042, -0.0042)], 0.0030, "polymer_black", 0.0006), T(0, D_+0.0022, 0.044)))
    for x, z, m in ((-0.023, 0.057, "concrete"), (0.023, 0.057, "concrete"), (-0.023, 0.033, "concrete"), (0.023, 0.033, "red"), (-0.011, 0.018, "concrete"), (0.011, 0.018, "concrete")): q.append(put(slab(disc(0.0058, 10, 1.25, 0.8), 0.0026, m, 0.0008), T(x, D_-0.0006, z)))
    q.append(rod(0.0120, 0.052, (-0.020, D_*0.52, H+0.020), 'z', "polymer_black", 12, 0.004)); q += [k.lathe("rib", [(0.0118, 0), (0.0132, 0.0014), (0.0132, 0.0034), (0.0118, 0.0048)], (-0.020, D_*0.52, H+0.012+i*0.009), 'z', "rubber", 12, close=False) for i in range(3)]; q = lay(q, H)
    q.append(cord([(0.030, -0.080, 0.012), (0.046, -0.098, 0.004), (0.070, -0.070, 0.003), (0.066, -0.020, 0.003), (0.054, -0.030, 0.003), (0.052, -0.066, 0.003), (0.036, -0.084, 0.010)], 0.0020, "black", 5, 3)); done("item_gps", q)

def item_radio():
    """Hand-held two-way radio standing on its battery."""
    k.reset(); q = [g.radio(0.160, 0.070, 0.040, 0.185, "polymer_black", 0.0, 0.0062)]; q.append(cbox((0.0715, 0.0415, 0.0030), (0, 0.020, 0.058), "metal_dark", 0.0008)); q.append(tab(0.056, 0.0024, 0.006, "yellow", (0, 0.0402, 0.0125)))
    q.append(put(tab(0.026, 0.005, 0.046, "rubber"), basis(V((1, 0, 0)), V((0, 0, 1)), V((0.0345, 0.020, 0.098))))); q.append(put(tab(0.012, 0.007, 0.012, "red"), basis(V((1, 0, 0)), V((0, 0, 1)), V((0.0345, 0.020, 0.136)))))
    q.append(put(tab(0.034, 0.006, 0.090, "metal_dark"), basis(V((0, -1, 0)), V((0, 0, 1)), V((0, -0.004, 0.095))))); q.append(cbox((0.030, 0.008, 0.016), (0, -0.002, 0.140), "metal_dark", 0.002)); q.append(put(slab(disc(0.0040, 8), 0.0030, "light_red", 0.0008), T(-0.022, 0.040, 0.143)))
    [put(o, Matrix.Translation((0, -0.020, 0))) for o in q]
    q.append(put(ringloop(0.0060, 0.0024, "metal_worn", 8, 4), Matrix.Translation((0.0400, -0.006, 0.150)) @ Euler((0, 0, R(90))).to_matrix().to_4x4())); q.append(cord([(0.041, -0.006, 0.145), (0.047, 0.000, 0.110), (0.054, 0.008, 0.060), (0.062, 0.018, 0.010), (0.086, 0.030, 0.003), (0.100, 0.004, 0.003), (0.084, -0.020, 0.003), (0.062, -0.018, 0.010), (0.053, -0.014, 0.060), (0.046, -0.010, 0.110), (0.041, -0.006, 0.145)], 0.0022, "gear_dark", 5, 3)); done("item_radio", q)

def eyecup(x, y0, r, l, z): return [k.lathe("cup", [(r*0.86, 0.0), (r*0.86, -l*0.35), (r, -l*0.42), (r*1.05, -l*0.96), (r*0.98, -l), (r*0.66, -l), (r*0.62, -l*0.62)], (x, y0, z), 'y', "rubber", 12, close=False), put(slab(disc(r*0.66, 10), 0.002, "lens", 0.0004), basis(V((0, -1, 0)), V((0, 0, 1)), V((x, y0-l*0.62, z))))]

def item_binocular():
    """Marine-style 7x50 field glasses, objectives forward, neck strap on the ground."""
    k.reset(); q = []; z = 0.044
    for s in (-1, 1):
        x = s*0.066; q.append(k.lathe("tube", [(0.0275, -0.046), (0.0285, -0.012), (0.0320, 0.014), (0.0360, 0.052), (0.0385, 0.060), (0.0385, 0.092), (0.0365, 0.096), (0.0320, 0.096), (0.0310, 0.082)], (x, 0, z), 'y', "polymer_green", 18, close=False)); q.append(put(slab(disc(0.0318, 14), 0.0040, "lens", 0.0014), T(x, 0.078, z)))
        q += [k.lathe("grip", [(0.0383, 0), (0.0402, 0.0016), (0.0402, 0.0040), (0.0383, 0.0056)], (x, 0.064+i*0.0085, z), 'y', "rubber", 16, close=False) for i in (0, 1.6)]
        q.append(k.box("prism", (0.066, 0.052, 0.058), (s*0.054, -0.036, z), "polymer_green", 0.016, 2)); q.append(k.box("cap", (0.048, 0.010, 0.044), (s*0.054, -0.063, z), "metal_dark", 0.005, 1)); q += eyecup(s*0.036, -0.062, 0.0225, 0.040, z+0.002); q.append(k.box("arm", (0.032, 0.020, 0.022), (s*0.018, 0.004, z+0.004), "metal_dark", 0.004, 1))
        q.append(put(ringloop(0.0075, 0.0030, "metal_worn", 8, 4), Matrix.Translation((s*0.090, -0.034, z+0.012)) @ Euler((0, 0, R(90))).to_matrix().to_4x4()))
    q.append(rod(0.0085, 0.082, (0, -0.012, z+0.005), 'y', "metal_dark", 12, 0.002)); q.append(rod(0.0150, 0.020, (0, -0.030, z+0.006), 'y', "polymer_black", 12, 0.003)); q += [put(tab(0.0040, 0.0020, 0.018, "polymer_black"), Matrix.Translation((0.0148*sin(2*pi*i/8), -0.030, z+0.006+0.0148*cos(2*pi*i/8))) @ Euler((0, 2*pi*i/8, 0)).to_matrix().to_4x4() @ basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0, 0)))) for i in range(8)]
    L = spl([V(p) for p in ((0.096, -0.034, z+0.008), (0.118, -0.040, 0.030), (0.132, -0.066, 0.006), (0.124, -0.116, 0.002), (0.060, -0.150, 0.002), (-0.030, -0.136, 0.002), (-0.100, -0.146, 0.002), (-0.136, -0.104, 0.002), (-0.128, -0.052, 0.008), (-0.114, -0.038, 0.032), (-0.096, -0.034, z+0.008))], 2)
    q.append(flat("strap", L, [V((0, 0, 1)) if p.z < 0.02 else V((1 if p.x > 0 else -1, 0, 0.5)) for p in L], [0.010 if p.z > 0.02 else 0.020 for p in L], 0.0022, "gear_dark", back=True)); done("item_binocular", q, ao=0.05, extra=marker("eye", (0, -0.106, z+0.002)))

def item_rangefinder():
    """Boxy laser rangefinder: two unequal front windows, buttons on top, hand strap."""
    k.reset(); q = []; z = 0.036; q.append(k.box("body", (0.158, 0.104, 0.064), (0, 0, z), "polymer_tan", 0.014, 2)); q.append(k.box("hump", (0.064, 0.090, 0.016), (0, -0.002, z+0.034), "polymer_tan", 0.006, 1))
    for x, r in ((-0.046, 0.0275), (0.046, 0.0225)): q.append(k.lathe("bezel", [(r+0.0060, 0.0), (r+0.0060, 0.010), (r+0.0040, 0.0125), (r, 0.0125), (r-0.0010, 0.0030)], (x, 0.050, z), 'y', "polymer_black", 20, close=False)); q.append(put(slab(disc(r, 18), 0.0030, "lens", 0.0010), T(x, 0.053, z)))
    q.append(k.lathe("em", [(0.0090, 0.0), (0.0090, 0.006), (0.0060, 0.0070), (0.0, 0.0050)], (0, 0.051, z-0.012), 'y', "eye_black", 12, close=False))
    for s in (-1, 1): q += eyecup(s*0.034, -0.050, 0.0215, 0.036, z+0.003); q.append(k.box("bump", (0.012, 0.092, 0.050), (s*0.0790, 0, z), "rubber", 0.005, 1)); q.append(put(slab(disc(0.0100, 12), 0.0045, "red" if s > 0 else "polymer_black", 0.0014), basis(V((0, 0, 1)), V((0, 1, 0)), V((s*0.050, 0.010, z+0.0315)))))
    for i in range(4): q.append(put(tab(0.040, 0.0022, 0.0042, "polymer_black"), basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0.018-i*0.011, z+0.0418)))))
    L = spl([V(p) for p in ((0.082, 0.040, z+0.010), (0.104, 0.030, z+0.006), (0.112, 0.0, z+0.002), (0.104, -0.030, z+0.006), (0.082, -0.040, z+0.010))], 3); q.append(flat("strap", L, [V((1, 0.4*(p.y/0.04), 0)) for p in L], 0.034, 0.0060, "gear_dark", back=True)); q.append(k.box("batt", (0.034, 0.010, 0.030), (-0.052, -0.054, z-0.006), "polymer_black", 0.004, 1)); done("item_rangefinder", q, ao=0.05, extra=marker("eye", (0, -0.092, z+0.003)))

# ------------------------------------------------------------------ medical
def item_bandage():
    """Roll of gauze with a loose end on its olive wrapper."""
    k.reset(); q = []; r, w = 0.036, 0.076; c = V((0, 0.012, r+0.003)); n = 20
    q.append(k.lathe("roll", [(r*0.96, -w/2), (r, -w/2+0.004), (r, w/2-0.004), (r*0.96, w/2)], c, 'x', "white", n, close=False))
    for s in (-1, 1): q += rollend(r, [(0.96, 0.0, "white"), (0.78, 0.0016, "plaster"), (0.78, -0.0018, "plaster"), (0.60, 0.0006, "white"), (0.60, -0.0020, "white"), (0.42, 0.0006, "plaster"), (0.42, -0.0022, "plaster"), (0.20, 0.0, "sandbag"), (0.20, -0.012, "sandbag"), (0.01, -0.012, "sandbag")], basis(V((s, 0, 0)), V((0, 0, 1)), c+V((s*w/2, 0, 0))), n)
    L = [(0, c.y+cos(a)*(r+0.0014), c.z+sin(a)*(r+0.0014)) for a in (0.9, 0.45, 0.0, -0.45, -0.9, -1.25)]+[(0, 0.044, 0.0020), (0.002, 0.066, 0.0055), (0.005, 0.086, 0.0024), (0.010, 0.106, 0.0060), (0.016, 0.124, 0.0022)]; L = [V(p) for p in L]; N1 = [V((0, cos(a), sin(a))) for a in (0.9, 0.45, 0.0, -0.45, -0.9)]+[V((0, 0.6, -0.4))]+[V((0, -0.1, 1))]*5
    N1[5] = V((0, 0.7, 0.5)); q.append(flat("tail", L, N1, w*0.97, 0.0022, "white", back=True))
    pk = [k.box("pack", (0.108, 0.078, 0.012), (0, 0, 0.0065), "polymer_green", 0.004, 1), k.box("rim", (0.122, 0.092, 0.0024), (0, 0, 0.0050), "polymer_green", 0, 1), put(tab(0.060, 0.0012, 0.030, "plaster"), basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0.006, 0.0122)))), put(tab(0.084, 0.0010, 0.004, "red"), basis(V((0, 0, 1)), V((0, 1, 0)), V((0, -0.024, 0.0122))))]
    q += turn(pk, 24, (0.020, -0.076, 0)); done("item_bandage", q)

def item_tourniquet():
    """Combat tourniquet as an open loop standing on edge: windlass, clip, white time tab, orange tip."""
    k.reset(); q = []; a, b_, h = 0.072, 0.048, 0.040; n = 26; zc = h/2+0.001; ell = lambda t, o=0.0: V(((a+o)*cos(t), (b_+o)*sin(t), zc)); nr = lambda t: V((cos(t)/a, sin(t)/b_, 0)).normalized()
    q.append(bandloop("loop", [ell(2*pi*i/n) for i in range(n)], [nr(2*pi*i/n) for i in range(n)], h, 0.0030, "black")); q.append(bandloop("loopi", [ell(2*pi*i/n) for i in reversed(range(n))], [-nr(2*pi*i/n) for i in reversed(range(n))], h, 0.0012, "black"))
    TT = lin(R(20), R(176), 13); e = ell(TT[-1], 0.0032); L = [ell(t, 0.0032) for t in TT]+[e+V((-0.006, -0.020, 0)), e+V((-0.022, -0.042, 0)), e+V((-0.052, -0.055, 0))]; NN = [nr(t) for t in TT]+[V((-1, 0.15, 0)), V((-0.7, 0.9, 0)), V((-0.2, 1, 0))]
    q.append(flat("over", L, NN, h*0.94, 0.0034, "gear_dark", back=True)); q.append(flat("tip", [L[-1]+V((0, -0.0004, 0)), L[-1]+V((-0.024, -0.0050, 0))], [V((-0.2, 1, 0)), V((-0.15, 1, 0))], [h*0.95, h*0.60], 0.0044, "orange", back=True))
    F_ = Matrix.Translation((0, b_+0.0045, 0)); q.append(put(slab([(-0.050, 0.004), (0.050, 0.004), (0.054, 0.020), (0.050, 0.038), (-0.050, 0.038), (-0.054, 0.020)], 0.0045, "polymer_black", 0.0014), F_)); q.append(put(rod(0.0058, 0.130, (0.004, 0.0150, 0.022), 'x', "polymer_black", 10, 0.002, None, (0, 0, 0)), F_)); q += [put(k.lathe("gr", [(0.0056, 0), (0.0070, 0.0014), (0.0070, 0.0040), (0.0056, 0.0054)], (x, 0.0150, 0.022), 'x', "polymer_black", 10, close=False), F_) for x in (-0.056, -0.046, 0.050, 0.060)]
    q.append(put(grp([tab(0.012, 0.018, 0.030, "polymer_black", (0, 0.003, 0.021)), tab(0.012, 0.006, 0.010, "polymer_black", (0, 0.020, 0.036)), tab(0.012, 0.006, 0.010, "polymer_black", (0, 0.020, 0.006))]), F_ @ T(-0.034, 0, 0))); q.append(put(flat("time", [V((-0.046, 0.0205, 0.021)), V((-0.034, 0.0265, 0.021)), V((-0.022, 0.0205, 0.021)), V((-0.012, 0.0080, 0.021))], [V((-0.6, 1, 0)), V((0, 1, 0)), V((0.6, 1, 0)), V((0.9, 0.5, 0))], 0.026, 0.0016, "white", back=True), F_))
    q.append(put(bandloop("knot", [V((0.012+0.0085*cos(2*pi*i/10), 0.0135+0.0080*sin(2*pi*i/10), 0.022)) for i in range(10)], [V((cos(2*pi*i/10), sin(2*pi*i/10), 0)) for i in range(10)], 0.022, 0.0026, "gear_dark"), F_)); done("item_tourniquet", q)

def item_morphine():
    """Two squeeze-tube syrettes with capped needles in a small canvas roll."""
    k.reset(); q = [k.box("mat", (0.096, 0.128, 0.0050), (0, 0, 0.0027), "canvas", 0.0016, 1), k.lathe("rolled", [(0.0, -0.048), (0.0110, -0.048), (0.0125, -0.045), (0.0125, 0.045), (0.0110, 0.048), (0.0, 0.048)], (0, -0.068, 0.0125), 'x', "canvas", 12, close=False)]
    def syr(m):
        """Lies along +Y (needle forward) at z = 0."""
        r = 0.0105; S = []; n = 14; 
        for y, rx, rz in ((-0.046, 0.0150, 0.0010), (-0.040, 0.0148, 0.0014), (-0.026, 0.0128, 0.0068), (-0.010, r, r), (0.022, r, r), (0.028, 0.0082, 0.0082), (0.031, 0.0046, 0.0046)): S.append([(rx*cos(2*pi*i/n), y, r+rz*sin(2*pi*i/n)) for i in range(n)])
        o = [k.loft("tube", S, "white")]; o.append(k.loft("band", [[((rr+0.0004)*cos(2*pi*i/n), y, r+(rr+0.0004)*sin(2*pi*i/n)) for i in range(n)] for y, rr in ((0.000, r), (0.016, r))], m, cap=False)); o.append(k.loft("crimp", [[(rx*1.02*cos(2*pi*i/n), y, r+rz*1.3*sin(2*pi*i/n)) for i in range(n)] for y, rx, rz in ((-0.0475, 0.0152, 0.0013), (-0.040, 0.0150, 0.0018))], m)); o.append(rod(0.0062, 0.010, (0, 0.036, r), 'y', m, 10, 0.0012)); o.append(rod(0.0014, 0.026, (0, 0.050, r), 'y', "metal", 6, 0.0003)); o.append(k.lathe("cap", [(0.0052, 0.040), (0.0046, 0.066), (0.0030, 0.070), (0.0, 0.071)], (0, 0, r), 'y', "glass", 10, close=False)); o.append(put(ringloop(0.0068, 0.0020, "metal", 9, 4), Matrix.Translation((0, 0.077, r)) @ Euler((R(90), 0, 0)).to_matrix().to_4x4())); return grp(o)
    for i, a in enumerate((-3, 4)): x = (i-0.5)*0.040; q.append(put(syr("red"), Matrix.Translation((x, -0.012, 0.0050)) @ Euler((0, 0, R(a))).to_matrix().to_4x4()))
    q.append(flat("loop", [V((-0.048, 0.004, 0.004)), V((-0.034, 0.004, 0.0200)), V((-0.018, 0.004, 0.0285)), V((-0.006, 0.004, 0.0200)), V((0.0, 0.004, 0.0060)), V((0.006, 0.004, 0.0200)), V((0.020, 0.004, 0.0285)), V((0.034, 0.004, 0.0200)), V((0.048, 0.004, 0.004))], [V((-1, 0, 0.3)), V((-0.7, 0, 0.8)), V((0, 0, 1)), V((0.7, 0, 0.8)), V((0, 0, 1)), V((-0.7, 0, 0.8)), V((0, 0, 1)), V((0.7, 0, 0.8)), V((1, 0, 0.3))], 0.011, 0.0016, "gear_dark", back=True)); done("item_morphine", q)

def item_epinephrine():
    """Auto-injector pen: fat yellow barrel, blue safety cap, orange needle end."""
    k.reset(); q = []; r = 0.0165; ax = V((0, 0, r+0.0005)); m = lambda n, pr, mat, seg=16: k.lathe(n, pr, ax, 'y', mat, seg, close=False)
    q.append(m("body", [(0.0, -0.070), (r*0.92, -0.070), (r, -0.066), (r, 0.052), (r*0.94, 0.056)], "yellow")); q.append(m("label", [(r+0.0001, -0.040), (r+0.0007, -0.0396), (r+0.0007, 0.0236), (r+0.0001, 0.024)], "white")); q += [m("st", [(r+0.0006, y), (r+0.0012, y+0.0004), (r+0.0012, y+w-0.0004), (r+0.0006, y+w)], c) for y, w, c in ((-0.036, 0.006, "blue"), (0.012, 0.008, "orange"))]
    q.append(m("tip", [(r*0.94, 0.054), (r*0.86, 0.058), (r*0.80, 0.082), (r*0.70, 0.088), (r*0.42, 0.090), (0.0, 0.088)], "orange")); q += [m("rg", [(r*0.83, y), (r*0.95, y+0.001), (r*0.95, y+0.003), (r*0.83, y+0.004)], "orange", 14) for y in (0.062, 0.070, 0.077)]
    q.append(m("cap", [(r*0.70, -0.069), (r*0.72, -0.074), (r*0.98, -0.076), (r*1.02, -0.080), (r*0.98, -0.092), (r*0.80, -0.096), (0.0, -0.097)], "blue")); q += [put(tab(0.0030, 0.0018, 0.014, "blue"), Matrix.Translation(ax+V((r*0.98*sin(2*pi*i/8), -0.0865, r*0.98*cos(2*pi*i/8)))) @ Euler((0, 2*pi*i/8, 0)).to_matrix().to_4x4() @ basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0, 0)))) for i in range(8)]
    q.append(put(tab(0.010, 0.0030, 0.030, "glass"), basis(V((0.35, 0, 1)), V((0, 1, 0)), ax+V((0.35, 0, 1)).normalized()*(r+0.0002)+V((0, -0.010, 0))))); q.append(put(tab(0.006, 0.0040, 0.056, "polymer_black"), basis(V((-1, 0, 0.25)), V((0, 1, 0)), ax+V((-1, 0, 0.25)).normalized()*(r-0.0002)+V((0, -0.006, 0))))); done("item_epinephrine", q)

def item_bloodbag():
    """Full transfusion bag lying flat, blank label, ports and a curled line with clamp."""
    k.reset(); W, H = 0.132, 0.180; q = [put(slab([(-W/2-0.010, -0.010), (W/2+0.010, -0.010), (W/2+0.014, 0.010), (W/2+0.014, H), (W/2+0.004, H+0.022), (-W/2-0.004, H+0.022), (-W/2-0.014, H), (-W/2-0.014, 0.010)], 0.0050, "glass", 0.0012), T(0, 0.010, 0))]
    o = sbox(W, 0.018, H, "red", 0.026, 0.010); q.append(put(o, T(0, 0.011, 0))); o = sbox(W, 0.009, H, "red", 0.018, 0.0); q.append(put(o, T(0, 0.013, 0, 0, 0, 180)))
    q.append(tab(0.082, 0.0020, 0.092, "white", (0, 0.0375, H*0.50))); q += [tab(w, 0.0008, h, m, (x, 0.0394, z)) for w, h, m, x, z in ((0.066, 0.012, "red", 0, 0.120), (0.046, 0.0045, "concrete_dark", 0.010, 0.100), (0.060, 0.0045, "concrete_dark", 0.003, 0.088), (0.038, 0.0045, "concrete_dark", 0.014, 0.076), (0.020, 0.016, "black", -0.022, 0.058))]
    q += [rod(0.0062, 0.026, (x, 0.013, -0.018), 'z', m, 9, 0.0015) for x, m in ((-0.030, "white"), (0.0, "blue"), (0.030, "white"))]; q.append(put(ringloop(0.0072, 0.0034, "white", 12, 4), T(0, 0.0145, H+0.010))); q = lay(q, H)
    q.append(cord([(0.030, -0.120, 0.013), (0.034, -0.142, 0.008), (0.070, -0.150, 0.0034), (0.104, -0.110, 0.0034), (0.110, -0.050, 0.0034), (0.098, -0.008, 0.0034), (0.114, 0.026, 0.0034), (0.104, 0.056, 0.0034)], 0.0032, "red", 6, 4)); q.append(put(rod(0.0060, 0.020, (0, 0, 0), 'y', "white", 8, 0.0015), Matrix.Translation((0.103, 0.064, 0.0062)))); q.append(k.box("clamp", (0.016, 0.024, 0.010), (0.109, -0.040, 0.0055), "blue", 0.002, 1)); done("item_bloodbag", q)

def heart(w, n=20):
    """Heart outline (x, z) of width w, centred."""
    P = [(16*sin(t)**3, 13*cos(t)-5*cos(2*t)-2*cos(3*t)-cos(4*t)) for t in [2*pi*i/n for i in range(n)]]; return [(x*w/32, (y+2)*w/32) for x, y in P]

def item_medkit():
    """Red first-aid bag with a big white heart, zip all round, carry handle."""
    k.reset(); q = []; W, H, D_ = 0.310, 0.205, 0.066
    for s in (0, 180): q.append(put(sbox(W, D_, H, "red", 0.030, 0.006), T(0, 0, 0, 0, 0, s)))
    P = [(-W/2+0.030, 0.0), (W/2-0.030, 0.0), (W/2-0.009, 0.009), (W/2, 0.030), (W/2, H-0.030), (W/2-0.009, H-0.009), (W/2-0.030, H), (-W/2+0.030, H), (-W/2+0.009, H-0.009), (-W/2, H-0.030), (-W/2, 0.030), (-W/2+0.009, 0.009)]; N1 = [V((0, 0, -1)), V((0, 0, -1)), V((1, 0, -1)), V((1, 0, 0)), V((1, 0, 0)), V((1, 0, 1)), V((0, 0, 1)), V((0, 0, 1)), V((-1, 0, 1)), V((-1, 0, 0)), V((-1, 0, 0)), V((-1, 0, -1))]
    pts = [V((x, 0, max(z, 0.0015))) for x, z in P]; q.append(bandloop("zip", [p-n.normalized()*0.0010 for p, n in zip(pts, N1)], N1, 0.026, 0.0040, "black")); q.append(flat("teeth", [p+n.normalized()*0.0030 for p, n in zip(pts[2:10], N1[2:10])], N1[2:10], 0.006, 0.0016, "metal_worn")); q.append(put(tab(0.010, 0.005, 0.034, "metal_worn"), basis(V((1, 0, 0)), V((0, 0.3, -1)), V((W/2+0.003, 0.004, 0.130)))))
    f = D_+0.004; q.append(put(slab(heart(0.104, 22), 0.0050, "white", 0.0012), T(0, f, H*0.53))); q += [tab(0.030, 0.0022, 0.012, "white", (s*0.109, D_+0.0036, 0.034)) for s in (-1, 1)]; q.append(tab(W*0.26, 0.0022, 0.012, "white", (0, D_+0.0052, 0.034)))
    # pocket with shears and tape on the back, handle and webbing over the top
    B = T(0, 0, 0, 0, 0, 180); q.append(put(grp([sbox(0.230, 0.026, 0.120, "red", 0.014, 0.004, top=0.4), g.wrap(0.230, 0.026, 0.120, 0.092, 0.016, 0.003, "black", r=0.014, bulge=0.004)]), B @ T(0, D_-0.002, 0.018))); q.append(put(g.shears(0.17), B @ T(0.060, D_+0.004, 0.060)))
    for s in (-1, 1): q.append(flat("web", [V((s*0.078, D_+0.002, 0.012)), V((s*0.078, D_+0.006, 0.070)), V((s*0.078, D_+0.0062, 0.140)), V((s*0.078, D_+0.002, H-0.020)), V((s*0.078, D_-0.026, H+0.0035)), V((s*0.078, 0.0, H+0.006)), V((s*0.078, -D_+0.026, H+0.0035))], [V((0, 1, 0)), V((0, 1, 0)), V((0, 1, 0)), V((0, 1, 0.3)), V((0, 0.2, 1)), V((0, 0, 1)), V((0, 0, 1))], 0.024, 0.0036, "black")); q.append(put(buckle(0.030, "polymer_black"), T(s*0.078, D_+0.0095, 0.078)))
    q.append(flat("handle", [V((-0.078, 0, H+0.004)), V((-0.070, 0, H+0.030)), V((-0.044, 0, H+0.044)), V((0.044, 0, H+0.044)), V((0.070, 0, H+0.030)), V((0.078, 0, H+0.004))], [V((-1, 0, 0.2)), V((-0.8, 0, 0.6)), V((-0.1, 0, 1)), V((0.1, 0, 1)), V((0.8, 0, 0.6)), V((1, 0, 0.2))], [0.024, 0.026, 0.034, 0.034, 0.026, 0.024], 0.008, "black", back=True)); done("item_medkit", q, ao=0.05)

# ------------------------------------------------------------------ tools
def spanner(L=0.24, w=0.020, t=0.007, material="metal"):
    """Open-ended spanner as a flat slab: long axis z, face +Y."""
    r = w*1.05; P = [(-w/2, -L/2+r*1.1), (-w/2, L/2-r*1.3), (-r, L/2-r*0.4), (-r*0.92, L/2+r*0.35), (-r*0.42, L/2+r*0.62), (-r*0.42, L/2-r*0.28), (r*0.30, L/2-r*0.34), (r*0.52, L/2+r*0.52), (r*0.98, L/2+r*0.16), (r, L/2-r*0.5), (w/2, L/2-r*1.4), (w/2, -L/2+r*1.1), (r*0.95, -L/2+r*0.4), (r*0.80, -L/2-r*0.45), (r*0.34, -L/2-r*0.62), (r*0.34, -L/2+r*0.16), (-r*0.34, -L/2+r*0.16), (-r*0.34, -L/2-r*0.62), (-r*0.80, -L/2-r*0.45), (-r*0.95, -L/2+r*0.4)]
    return slab(list(reversed(P)), t, material, 0.0012)

def item_toolkit():
    """Steel cantilever toolbox with spanner, screwdriver and hammer held by straps."""
    k.reset(); q = []; W, D_, H = 0.420, 0.190, 0.125; q.append(k.box("box", (W, D_, H), (0, 0, H/2+0.004), "blue", 0.008, 2)); q.append(k.prism("lid", [(-D_/2-0.004, H+0.006), (D_/2+0.004, H+0.006), (D_/2+0.004, H+0.030), (0.052, H+0.066), (-0.052, H+0.066), (-D_/2-0.004, H+0.030)], W+0.008, plane='yz', material="blue", bevel=0.004, seg=1)); q.append(k.box("seam", (W+0.004, D_+0.004, 0.006), (0, 0, H+0.003), "black", 0, 1))
    for s in (-1, 1):
        q.append(k.box("foot", (0.030, D_-0.020, 0.010), (s*(W/2-0.030), 0, 0.005), "rubber", 0.002, 1)); q.append(put(grp([tab(0.040, 0.006, 0.050, "metal_worn", (0, 0, 0)), tab(0.030, 0.010, 0.022, "metal", (0, 0.004, 0.012)), tab(0.044, 0.004, 0.010, "metal", (0, 0.010, 0.026))]), T(s*0.130, D_/2+0.0015, H+0.000))); q.append(k.box("post", (0.016, 0.026, 0.050), (s*0.150, 0, H+0.084), "metal_worn", 0.003, 1)); q += [k.box("corner", (0.034, 0.034, 0.030), (s*(W/2-0.013), t*(D_/2-0.013), 0.020), "metal_dark", 0.004, 1) for t in (-1, 1)]
    q.append(rod(0.0095, 0.330, (0, 0, H+0.106), 'x', "metal", 10, 0.002)); q.append(rod(0.0150, 0.140, (0, 0, H+0.106), 'x', "rubber", 12, 0.004)); q += [k.lathe("ring", [(0.0148, 0), (0.0166, 0.002), (0.0166, 0.006), (0.0148, 0.008)], (x, 0, H+0.106), 'x', "rubber", 12, close=False) for x in (-0.052, -0.030, -0.008, 0.014, 0.036)]
    # tools on the front face
    F_ = T(0, D_/2+0.001, 0); q.append(put(spanner(0.230, 0.021), F_ @ T(-0.060, 0.001, 0.074, 0, 78, 0)))
    q.append(put(grp([k.lathe("sd", [(0.0, -0.052), (0.0100, -0.050), (0.0135, -0.040), (0.0120, -0.010), (0.0135, 0.026), (0.0110, 0.040), (0.0060, 0.044)], (0, 0, 0), 'z', "orange", 10, close=False), rod(0.0036, 0.090, (0, 0, 0.086), 'z', "metal", 7, 0.001), k.box("bl", (0.0085, 0.0018, 0.010), (0, 0, 0.134), "metal", 0)]), F_ @ T(0.105, 0.014, 0.040, 0, -80, 0))); q += [put(flat("lp", [V((x, 0.0, z-0.026)), V((x, h, z-0.016)), V((x, h, z+0.016)), V((x, 0.0, z+0.026))], [V((0, 0.4, -1)), V((0, 1, -0.3)), V((0, 1, 0.3)), V((0, 0.4, 1))], 0.018, 0.003, "leather", back=True), F_) for x, z, h in ((-0.120, 0.062, 0.011), (-0.004, 0.086, 0.011), (0.088, 0.044, 0.029), (0.150, 0.052, 0.012))]
    q.append(put(grp([k.pipe("hh", [(0, 0, 0.0), (0, 0, 0.150), (0, 0, 0.250)], [0.0125, 0.0100, 0.0090], "wood_light", 9), k.box("hd", (0.026, 0.074, 0.026), (0, 0.006, 0.256), "metal_dark", 0.004, 1), k.lathe("face", [(0.0130, 0.0), (0.0165, 0.004), (0.0165, 0.018), (0.0145, 0.021), (0.0, 0.021)], (0, 0.040, 0.256), 'y', "metal", 12, close=False), k.prism("claw", [(-0.028, 0.268), (-0.060, 0.258), (-0.080, 0.236), (-0.078, 0.230), (-0.056, 0.246), (-0.028, 0.246)], 0.022, plane='yz', material="metal_dark", bevel=0.002, seg=1)]), basis(V((-sin(R(14)), 0, cos(R(14)))), V((cos(R(14)), 0, sin(R(14)))), V((-0.170, -D_/2-0.0145, 0.036))))); q += [flat("lp", [V((x, -D_/2+0.002, z-0.030)), V((x, -D_/2-0.0285, z-0.016)), V((x, -D_/2-0.0285, z+0.016)), V((x, -D_/2+0.002, z+0.030))], [V((0, -0.4, -1)), V((0, -1, -0.3)), V((0, -1, 0.3)), V((0, -0.4, 1))], 0.020, 0.003, "leather", back=True) for x, z in ((-0.115, 0.050), (0.010, 0.081))]
    done("item_toolkit", q, budget=2800, ao=0.06)

def item_wirecutter():
    """Bolt croppers lying flat: red handles, black grips, compound jaws."""
    k.reset(); q = []; z = 0.017; m = "metal_dark"
    for s in (-1, 1):
        q.append(k.pipe("arm", [(s*0.020, 0.120, z), (s*0.030, 0.085, z), (s*0.050, 0.0, z), (s*0.066, -0.110, z), (s*0.070, -0.190, z)], [0.0095, 0.0100, 0.0100, 0.0095, 0.0095], "red", 9)); q.append(k.pipe("grip", [(s*0.0665, -0.150, z), (s*0.0695, -0.190, z), (s*0.072, -0.290, z), (s*0.074, -0.312, z)], [0.0138, 0.0145, 0.0145, 0.0110], "rubber", 10)); q += [k.lathe("rg", [(0.0142, 0), (0.0160, 0.002), (0.0160, 0.006), (0.0142, 0.008)], (s*(0.0690+0.0006*i), -0.180-i*0.028, z), 'y', "rubber", 10, close=False) for i in range(4)]
        # forged link and jaw
        P = [(0.004, 0.232), (0.018, 0.226), (0.034, 0.200), (0.036, 0.170), (0.030, 0.140), (0.010, 0.136), (0.003, 0.160), (0.012, 0.184), (0.010, 0.204), (0.0015, 0.222)]; P = [(s*x, y) for x, y in P]; o = slab(P if s < 0 else list(reversed(P)), 0.016, m, 0.0022); q.append(put(o, basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0, z-0.008))) @ Matrix.Diagonal((-1, 1, 1, 1))))
        q.append(k.box("link", (0.024, 0.066, 0.020), (s*0.024, 0.118, z), m, 0.004, 1, rot=(0, 0, s*10))); q += [k.lathe("pin", [(0.0090, 0.0), (0.0090, 0.0040), (0.0070, 0.0058), (0.0, 0.0058)], (s*x, y, z+0.0085), 'z', "metal_worn", 8, close=False) for x, y in ((0.023, 0.150), (0.021, 0.102))]
    for d in (-1, 1): q.append(k.box("strap", (0.064, 0.026, 0.005), (0, 0.150, z+d*0.0105), "metal_worn", 0.0014, 1))
    q.append(k.box("stop", (0.046, 0.014, 0.012), (0, 0.040, z), m, 0.002, 1)); q.append(rod(0.0050, 0.090, (0, 0.040, z), 'x', "metal_worn", 8, 0.001))
    for o in q: put(o, Matrix.Translation((0, 0.040, 0)))
    done("item_wirecutter", q, ao=0.05)

def item_canteen():
    """Water bottle in its canvas carrier, cap on a strap."""
    k.reset(); q = []; W, D_, H = 0.128, 0.040, 0.176
    for s in (0, 180): q.append(put(sbox(W, D_, H, "polymer_green", 0.036, 0.004, seg=3), T(0, 0, 0.002, 0, 0, s))); q.append(put(sbox(W+0.010, D_+0.005, 0.122, "gear", 0.036, 0.004, top=0.15, seg=3), T(0, 0, 0, 0, 0, s)))
    q.append(bandloop("edge", [V((x, y, 0.1175)) for x, y in g.disc(1, 20, (W+0.010)/2-0.001, D_+0.0042)], [V((cos(2*pi*i/20), sin(2*pi*i/20), 0)) for i in range(20)], 0.012, 0.003, "gear_dark"))
    q.append(k.lathe("neck", [(0.034, 0.168), (0.026, 0.178), (0.019, 0.184), (0.019, 0.196)], (0, 0, 0), 'z', "polymer_green", 14, close=False)); q.append(k.lathe("cap", [(0.0225, 0.190), (0.0240, 0.193), (0.0240, 0.214), (0.0215, 0.219), (0.0, 0.220)], (0, 0, 0), 'z', "polymer_black", 16, close=False)); q += [put(tab(0.0032, 0.0022, 0.020, "polymer_black"), basis(V((cos(a), sin(a), 0)), V((0, 0, 1)), V((0.0236*cos(a), 0.0236*sin(a), 0.2035)))) for a in [2*pi*i/12 for i in range(12)]]
    q.append(cord([(0.0, -0.022, 0.216), (0.020, -0.016, 0.221), (0.040, -0.004, 0.210), (0.046, 0.0, 0.190), (0.030, 0.004, 0.182), (0.019, 0.006, 0.187)], 0.0030, "polymer_black", 5, 3))
    for s in (-1, 1): q.append(flat("flap", [V((s*0.036, D_+0.0110, 0.084)), V((s*0.036, D_+0.0104, 0.112)), V((s*0.036, D_+0.0040, 0.142)), V((s*0.036, D_-0.008, 0.165)), V((s*0.036, D_*0.40, 0.180)), V((s*0.036, -D_*0.40, 0.180)), V((s*0.036, -D_+0.008, 0.165)), V((s*0.036, -D_-0.0040, 0.142)), V((s*0.036, -D_-0.0080, 0.108))], [V((0, 1, 0)), V((0, 1, 0.1)), V((0, 1, 0.35)), V((0, 0.7, 0.7)), V((0, 0.25, 1)), V((0, -0.25, 1)), V((0, -0.7, 0.7)), V((0, -1, 0.35)), V((0, -1, 0.1))], [0.026, 0.040, 0.044, 0.044, 0.044, 0.044, 0.044, 0.044, 0.044], 0.0036, "gear", back=True)); q.append(put(k.lathe("snap", [(0.0085, 0.0), (0.0085, 0.0024), (0.0052, 0.0046), (0.0, 0.0046)], (0, 0, 0), 'y', "brass", 10, close=False), T(s*0.036, D_+0.0140, 0.096))); q.append(cbox((0.016, 0.007, 0.064), (s*0.036, -D_-0.012, 0.090), "metal_dark", 0.002))
    q.append(tab(0.060, 0.003, 0.022, "gear_dark", (0, D_+0.0085, 0.044))); done("item_canteen", q, ao=0.05)

def item_keys():
    """Gaoler's ring with a fan of oversized keys and a wooden tag."""
    k.reset(); q = []; FL = Euler((R(-90), 0, 0)).to_matrix().to_4x4()                     # hanging things laid flat: down (-z) -> -Y... towards the reader
    q.append(put(ringloop(0.046, 0.0062, "metal", 22, 6), Matrix.Translation((0, 0.040, 0.0085)) @ Euler((R(94), 0, 0)).to_matrix().to_4x4()))
    for i, (a, L, m) in enumerate(((-64, 0.075, "brass"), (-34, 0.092, "metal"), (-6, 0.084, "metal_worn"), (24, 0.098, "brass"), (52, 0.080, "metal"))): x, y = 0.046*sin(R(a)), 0.040-0.046*cos(R(a)); q.append(put(g.jailkey(L, m), Matrix.Translation((x, y+0.012*cos(R(a)), 0.0070+0.0055*(i % 2))) @ Euler((0, 0, R(a*0.86))).to_matrix().to_4x4() @ FL @ Matrix.Scale(1.25, 4) @ T(0, 0, 0, 0, 0, 0)))
    q.append(put(slab([(-0.017, -0.034), (0.017, -0.034), (0.019, 0.010), (0.008, 0.026), (-0.008, 0.026), (-0.019, 0.010)], 0.0060, "wood_light", 0.0016), Matrix.Translation((0.074, 0.074, 0.0010)) @ Euler((0, 0, R(130))).to_matrix().to_4x4() @ basis(V((0, 0, 1)), V((0, 1, 0)), V((0, 0, 0))))); q.append(cord([(0.040, 0.062, 0.010), (0.047, 0.064, 0.013), (0.056, 0.063, 0.0085)], 0.0020, "red", 5, 3)); done("item_keys", q, ao=0.03)

def item_spoon():
    """The escape tool: a prison spoon, bent and filed thin at the end."""
    k.reset(); q = []; L = [(0.0, 0.098, 0.004), (0.001, 0.060, 0.006), (0.000, 0.022, 0.010), (-0.003, -0.012, 0.012), (-0.010, -0.040, 0.022), (-0.022, -0.056, 0.036)]
    o = k.pipe("handle", [(x, y, z) for x, y, z in L], [0.0052, 0.0044, 0.0036, 0.0034, 0.0042, 0.0050], "metal", 8); q.append(o)
    vs = []; fs = []; N = 16; rings = [(1.0, 0.0), (0.86, -0.0055), (0.58, -0.0105), (0.26, -0.0130)]          # the bowl: shallow, open towards +Z
    for s, dz in rings:
        for i in range(N): a = 2*pi*i/N; vs.append((0.0225*s*cos(a), 0.0330*s*sin(a)*(1.0+0.10*sin(a)), 0.0150+dz))
    for j in range(len(rings)-1):
        for i in range(N): fs.append((j*N+i, j*N+(i+1) % N, (j+1)*N+(i+1) % N, (j+1)*N+i))
    fs.append(tuple((len(rings)-1)*N+i for i in range(N))); m = len(vs); vs += [(x*1.05, y*1.05, z-0.0016) for x, y, z in vs]; fs += [tuple(m+i for i in reversed(f)) for f in list(fs)]; fs += [(i, m+i, m+(i+1) % N, (i+1) % N) for i in range(N)]
    q.append(put(raw("bowl", vs, fs, "metal"), Matrix.Translation((0, 0.126, -0.0002)))); done("item_spoon", q, ao=0.02)

# ------------------------------------------------------------------ papers, electronics, food
def item_documents():
    """Buff folder stuffed with papers, photo under a clip, red tape round it."""
    k.reset(); q = []; W, L = 0.235, 0.320; q.append(k.box("back", (W, L, 0.0024), (0, 0, 0.0016), "sandbag", 0, 1)); q.append(k.box("tab", (0.070, 0.024, 0.0024), (0.060, L/2+0.010, 0.0018), "sandbag", 0, 1))
    for i, (x, y, a) in enumerate(((0.004, 0.006, 1.5), (-0.005, 0.002, -2.0), (0.010, -0.004, 3.5), (-0.002, 0.010, -0.8))): q.append(k.box("sheet", (W*0.90, L*0.93, 0.0018), (x, y, 0.0042+i*0.0024), ("white", "plaster", "white", "white")[i], 0, 1, rot=(0, 0, a)))
    top = Paper([0, W/2, W], [0, L/2, L], lambda u, v: (u-W/2, v-L/2, 0.0135+0.0060*(u/W)**1.5+0.0020*sin(pi*v/L))); q += top.sheet("sandbag", "sandbag")
    q.append(top.decal([[(0.030, 0.196), (0.140, 0.196), (0.140, 0.262), (0.030, 0.262)]], "white", 0.0008)); q += [top.line([(0.040, y), (x, y)], 0.0040, "concrete_dark", 0.0012) for y, x in ((0.248, 0.120), (0.234, 0.130), (0.220, 0.096))]; q.append(top.line([(0.036, 0.206), (0.134, 0.206)], 0.0024, "red", 0.0012))
    # stamp frame at an angle (blank on purpose)
    c = (0.152, 0.088); fr = [(c[0]+x*cos(0.3)-y*sin(0.3), c[1]+x*sin(0.3)+y*cos(0.3)) for x, y in ((-0.048, -0.018), (0.048, -0.018), (0.048, 0.018), (-0.048, 0.018), (-0.048, -0.018))]; q.append(top.line(fr, 0.0042, "red", 0.0010)); q += [top.line([(c[0]+x0*cos(0.3)-y*sin(0.3), c[1]+x0*sin(0.3)+y*cos(0.3)), (c[0]+x1*cos(0.3)-y*sin(0.3), c[1]+x1*sin(0.3)+y*cos(0.3))], 0.0060, "red", 0.0010) for y, x0, x1 in ((0.0, -0.034, 0.034),)]
    # clipped mugshot of a blob
    M = Matrix.Translation((0.066, 0.086, 0.0205)) @ Euler((0, R(-2.5), R(-9))).to_matrix().to_4x4(); up = basis(V((0, 0, 1)), V((0, -1, 0)), V((0, 0, 0))) @ Matrix.Scale(-1, 4, V((0, 0, 1)))
    q.append(put(k.box("photo", (0.070, 0.088, 0.0014), (0, 0, 0), "white", 0, 1), M)); q.append(put(k.box("grey", (0.060, 0.070, 0.0008), (0, 0.004, 0.0010), "concrete", 0, 1), M))
    bl = [(0.017*cos(t), 0.026*sin(t) if sin(t) > 0 else 0.0) for t in lin(0, pi, 10)]; bl = [(x, y-0.004) for x, y in bl]+[(-0.017, -0.030), (0.017, -0.030)]; q.append(put(raw("mug", [(x, y, 0.0018) for x, y in bl], [tuple(range(len(bl)))], "orange", (0, V((0, 0, 1)))), M))
    for s in (-1, 1): q.append(put(raw("eye", [(s*0.0074+0.0068*cos(2*pi*i/10), 0.007+0.0068*sin(2*pi*i/10), 0.0023) for i in range(10)], [tuple(range(10))], "white", (0, V((0, 0, 1)))), M)); q.append(put(raw("pup", [(s*0.0074+0.0020+0.0026*cos(2*pi*i/8), 0.006+0.0026*sin(2*pi*i/8), 0.0027) for i in range(8)], [tuple(range(8))], "black", (0, V((0, 0, 1)))), M))
    q.append(put(raw("mouth", [(-0.007, -0.0095, 0.0023), (0.007, -0.0075, 0.0023), (0.007, -0.0095, 0.0023), (-0.007, -0.0115, 0.0023)], [(0, 1, 2, 3)], "black", (0, V((0, 0, 1)))), M)); q.append(k.pipe("clip", [(0.052, 0.170, 0.021), (0.052, 0.118, 0.0235), (0.066, 0.116, 0.0238), (0.066, 0.166, 0.0215), (0.058, 0.168, 0.0212), (0.058, 0.126, 0.0232)], 0.0014, "metal", 5))
    q.append(flat("tape", [V((-W/2-0.003, -0.098, 0.0006)), V((-W/2-0.003, -0.098, 0.0138)), V((0, -0.100, 0.0185)), V((W/2+0.003, -0.102, 0.0215)), V((W/2+0.003, -0.102, 0.0006))], [V((-1, 0, 0)), V((-0.7, 0, 0.7)), V((0, 0, 1)), V((0.7, 0, 0.7)), V((1, 0, 0))], 0.012, 0.0014, "red", back=True)); done("item_documents", q, ao=0.03)

def item_laptop():
    """Rugged field computer, open, screen and keyboard towards +Y."""
    k.reset(); q = []; W, D_, t = 0.340, 0.255, 0.032; q.append(k.box("base", (W, D_, t), (0, 0, t/2+0.003), "polymer_green", 0.007, 1)); q.append(k.box("deck", (W-0.030, D_-0.040, 0.0030), (0, 0.004, t+0.0035), "polymer_black", 0, 1))
    up = lambda ob, x, y, z=0.0: put(ob, basis(V((0, 0, 1)), V((0, -1, 0)), V((x, y, t+0.005+z))))
    for r in range(4):
        n = (12, 12, 11, 10)[r]; w = 0.0222
        for i in range(n): q.append(up(tab(w-0.0036, 0.0032, 0.0172, "concrete_dark" if (r, i) not in ((3, 0), (0, 0), (2, 10)) else "orange", ch=0.18), (i-(n-1)/2)*w, -0.066+r*0.0212))
    q.append(up(tab(0.120, 0.0032, 0.0165, "concrete_dark", ch=0.18), 0, 0.0190)); q += [up(tab(0.030, 0.0032, 0.0165, "concrete_dark", ch=0.18), s*0.082, 0.0190) for s in (-1, 1)]; q.append(up(tab(0.084, 0.0016, 0.050, "metal_dark"), 0, 0.062)); q += [up(tab(0.040, 0.0030, 0.013, "polymer_black"), s*0.022, 0.0965) for s in (-1, 1)]
    for sx in (-1, 1):
        for sy in (-1, 1): q.append(k.box("bump", (0.030, 0.030, t+0.007), (sx*(W/2-0.011), sy*(D_/2-0.011), t/2+0.003), "rubber", 0.007, 1))
        q.append(k.box("foot", (0.030, 0.200, 0.004), (sx*0.120, 0, 0.002), "rubber", 0, 1))
    q.append(k.pipe("handle", [(-0.070, D_/2-0.004, t/2), (-0.066, D_/2+0.030, t/2), (0.066, D_/2+0.030, t/2), (0.070, D_/2-0.004, t/2)], 0.0085, "polymer_black", 8))
    # lid leaning back
    H = 0.235; L = Matrix.Translation((0, -D_/2+0.006, t+0.010)) @ Euler((R(17), 0, 0)).to_matrix().to_4x4(); q.append(put(k.box("lid", (W, 0.020, H), (0, -0.010, H/2), "polymer_green", 0.007, 1), L)); q.append(put(k.box("bezel", (W-0.022, 0.004, H-0.022), (0, 0.0010, H/2), "polymer_black", 0.001, 1), L)); q += [put(k.box("bump", (0.030, 0.027, 0.030), (sx*(W/2-0.011), -0.010, H-0.011), "rubber", 0.007, 1), L) for sx in (-1, 1)]
    sw, sh = 0.270, 0.168; sc = Paper([0, sw], [0, sh], lambda u, v: L @ V((sw/2-u, 0.0032, H/2-sh/2+0.006+v))); q += sc.sheet("blue", None)
    q.append(sc.decal([lump(0.070, 0.112, 0.030, 21, 10), lump(0.150, 0.070, 0.036, 22, 11), lump(0.112, 0.036, 0.018, 23, 9)], "green", 0.0004)); q += [sc.line([(0.045*i, 0), (0.045*i, sh-0.014)], 0.0008, "plaster_c", 0.0006) for i in range(1, 5)]; q += [sc.line([(0, 0.038*i), (0.205, 0.038*i)], 0.0008, "plaster_c", 0.0006) for i in range(1, 4)]
    q.append(sc.line(ringpts(0.146, 0.074, 0.017, 12), 0.0024, "light_red", 0.0010)); q.append(sc.line([(0.030, 0.030), (0.066, 0.052), (0.098, 0.050), (0.130, 0.066)], 0.0026, "light_amber", 0.0009)); q.append(sc.decal([[(0, sh-0.014), (sw, sh-0.014), (sw, sh), (0, sh)]], "light_white", 0.0008)); q.append(sc.decal([[(0.206, 0), (sw, 0), (sw, sh-0.014), (0.206, sh-0.014)]], "black", 0.0008)); q += [sc.line([(0.213, 0.140-i*0.0135), (0.213+w, 0.140-i*0.0135)], 0.0046, m, 0.0012) for i, (w, m) in enumerate(((0.046, "light_white"), (0.034, "green"), (0.040, "green"), (0.026, "light_amber"), (0.044, "green"), (0.036, "green"), (0.018, "light_red"), (0.040, "green"), (0.030, "green")))]
    q += [rod(0.0105, 0.070, (s*0.100, -D_/2+0.004, t+0.008), 'x', "metal_dark", 10, 0.002) for s in (-1, 1)]; q.append(put(rod(0.0062, 0.090, (W/2-0.030, -0.012, H+0.040), 'z', "rubber", 7, 0.002), L)); done("item_laptop", q, budget=3000, ao=0.05)

def item_mre():
    """Ration pouch with crimped edges, spoon and a couple of small packets."""
    k.reset(); W, H = 0.185, 0.250; o = sbox(W, 0.026, H, "polymer_tan", 0.030, 0.010); q = [put(o, T(0, 0.011, 0)), put(sbox(W, 0.008, H, "polymer_tan", 0.024, 0.0), T(0, 0.0125, 0, 0, 0, 180))]
    q.append(put(slab([(-W/2-0.014, -0.022), (W/2+0.014, -0.022), (W/2+0.014, H+0.004), (W/2-0.006, H+0.022), (-W/2-0.014, H+0.022)], 0.0040, "polymer_tan", 0.0008), T(0, 0.0100, 0))); q += [tab(W+0.024, 0.0016, 0.0024, "wood_light", (0, 0.0138, z)) for z in (-0.017, -0.012, H+0.011, H+0.016)]
    f = 0.0465; q += [tab(w, 0.0012, h, m, (x, f, z)) for w, h, m, x, z in ((0.104, 0.030, "wood_dark", 0.0, 0.172), (0.078, 0.0080, "wood_dark", 0.013, 0.142), (0.090, 0.0055, "wood_dark", 0.007, 0.126), (0.058, 0.0055, "wood_dark", 0.023, 0.114), (0.040, 0.026, "wood_dark", 0.030, 0.076), (0.040, 0.004, "wood_dark", -0.030, 0.084), (0.040, 0.004, "wood_dark", -0.030, 0.074), (0.040, 0.004, "wood_dark", -0.030, 0.064))]; q = lay(q, H, 0.0, 0.010)
    # spoon on top, crackers and sauce beside
    S = Matrix.Translation((-0.138, 0.004, 0.0004)) @ Euler((0, 0, R(-9))).to_matrix().to_4x4(); q.append(put(flat("spoon", [V((0, -0.088, 0.0015)), V((0, -0.040, 0.0035)), V((0, 0.012, 0.0045)), V((0, 0.034, 0.0030)), V((0, 0.050, 0.0008)), V((0, 0.066, 0.0008)), V((0, 0.080, 0.0036))], [V((0, 0, 1))]*7, [0.012, 0.0095, 0.0080, 0.0180, 0.0290, 0.0270, 0.0100], 0.0030, "white", back=True), S))
    q += turn([k.box("crk", (0.066, 0.066, 0.014), (0, 0, 0.0072), "polymer_green", 0.005, 1), put(tab(0.046, 0.0010, 0.012, "plaster"), basis(V((0, 0, 1)), V((0, -1, 0)), V((0, 0.010, 0.0141))))], 17, (0.150, 0.066, 0)); q += turn([k.box("sauce", (0.032, 0.070, 0.008), (0, 0, 0.0042), "red", 0.003, 1), k.box("sc", (0.036, 0.078, 0.0016), (0, 0, 0.0040), "red", 0, 1)], -28, (0.146, -0.026, 0)); done("item_mre", q)

def dogtags():
    """Two identity discs with rubber rims on a ball chain (blank embossed bars, no text)."""
    k.reset(); q = []; w, h = 0.036, 0.062
    def plate_(w, h, r, n=5): c = [(w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)]; return [(x+r*cos(R(a+90*i/n)), y+r*sin(R(a+90*i/n))) for x, y, a in c for i in range(n+1)]
    for x, y, z, a, tip in ((-0.016, -0.018, 0.0004, 14, 0), (0.016, -0.024, 0.0010, -16, 4)):
        M = Matrix.Translation((x, y, z)) @ Euler((0, R(tip), R(a))).to_matrix().to_4x4(); up = M @ basis(V((0, 0, 1)), V((0, -1, 0)), V((0, 0, 0))); O = plate_(w, h, 0.015); n = len(O)
        q.append(put(slab(O, 0.0028, "metal", 0.0006), up)); q.append(put(tubeloop("rim", [V((px, 0.0016, pz)) for px, pz in O], [V((px, 0, pz)).normalized() for px, pz in O], 0.0050, 0.0040, "black", 5), up)); q += [put(tab(b_, 0.0009, 0.0030, "metal"), up @ T(dx, 0.0026, dz)) for b_, dx, dz in ((0.022, 0, 0.008), (0.017, 0.0025, 0.002), (0.022, 0, -0.004), (0.013, 0.0045, -0.010), (0.018, 0.002, -0.016))]; q.append(put(slab(disc(0.0036, 10), 0.0006, "black", 0.0001), up @ T(0, 0.0026, 0.0225)))
    L = spl([V(p) for p in ((-0.012, 0.004, 0.0050), (-0.030, 0.026, 0.0024), (-0.054, 0.040, 0.0020), (-0.050, 0.070, 0.0020), (-0.012, 0.074, 0.0020), (0.022, 0.060, 0.0020), (0.052, 0.068, 0.0020), (0.060, 0.038, 0.0020), (0.036, 0.018, 0.0024), (0.014, 0.002, 0.0056), (0.002, 0.002, 0.0060), (-0.012, 0.004, 0.0050))], 10); d = [0.0]
    for a, b_ in zip(L, L[1:]): d.append(d[-1]+(b_-a).length)
    n = int(d[-1]/0.0056); j = 0
    for i in range(n):
        t = d[-1]*i/n
        while d[j+1] < t: j += 1
        p = L[j].lerp(L[j+1], (t-d[j])/max(d[j+1]-d[j], 1e-9)); r = 0.0021; vs = [p+V(v)*r for v in ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]; q.append(raw("ball", vs, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)], "chrome", (0, V((1, 1, 1)))))
    q.append(cord(L, 0.0008, "metal", 3, 1)); done("dogtags", q, ao=0.02)

MODELS = {f.__name__: f for f in (
    item_map, item_map_open, item_compass, item_gps, item_radio, item_binocular, item_rangefinder,
    item_bandage, item_tourniquet, item_morphine, item_epinephrine, item_bloodbag, item_medkit,
    item_toolkit, item_wirecutter, item_canteen, item_keys, item_spoon, item_documents, item_laptop, item_mre, dogtags,
)}

def main():
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(MODELS)
    for n in names: MODELS[n]()

if __name__ == "__main__":
    main()
