"""Throwables and explosives: grenade_frag grenade_frag_east grenade_smoke grenade_flash mine_at mine_ap claymore satchel.
Numbers in mm, +Z up, origin = centre of the body (mine_at: bottom). Things you put down also get a marker `ground` (contact height)."""
from weapons_west import *

def circle(c, r, plane='yz', n=16, a0=0):
    f = {'yz': lambda a: (c[0], c[1]+r*math.cos(a), c[2]+r*math.sin(a)), 'xz': lambda a: (c[0]+r*math.cos(a), c[1], c[2]+r*math.sin(a)), 'xy': lambda a: (c[0]+r*math.cos(a), c[1]+r*math.sin(a), c[2])}[plane]
    return [f(R(a0)+2*math.pi*i/n) for i in range(n)]

def fuse(z, lever, r=11, collar=DK, metal=WN, ring=(19, -6), w=15):
    """Fly-off lever fuse on top of a grenade body that ends at height z. lever = (y, z) path running down the -y side."""
    lathe([(r, z-3), (r+1.5, z-2), (r+1.5, z+3), (r-0.5, z+4.5), (r-2, z+4.5), (r-2, z+11), (0, z+11)], collar, axis='z', seg=14)
    prism([(-9, z+8), (11, z+8), (13, z+12, 2), (13, z+19, 3), (8, z+23, 2), (-9, z+23, 2)], 7.4, mat=collar, b=1.2)                       # striker housing
    cyl(2.2, -9.4, 9.4, metal, (10, z+20), 'x', 8, 0.5)                                                                                    # hinge pin
    band([(15.6, z+16), (15.4, z+23.6, 4), (4, z+25.2)]+lever, w, 1.9, metal, 0.5)
    band([(3, z+26.5)]+[(p[0]-0.9, p[1]+0.9)+tuple(p[2:]) for p in lever[:-1]], 4.6, 1.6, metal, 0.4)                                      # stiffening rib
    cyl(1.5, -11.5, 12, "metal", (-3, z+17), 'x', 6)                                                                                       # safety pin with split ends
    for s in (-1, 1): pipe([(-11, -3, z+17), (-14, -3+s*2, z+16.4), (-17, -3+s*4.5, z+15)], 0.9, "metal", 5)
    ry, rz = ring; pipe(circle((14.6, -3+ry*0.35, z+17+rz-9), 14.5, 'yz', 16, 90), 1.55, "metal", 6, closed=True); pipe(circle((13, -3, z+15.6), 2.8, 'xz', 8), 1.0, "metal", 5, closed=True)

def grenade_frag():
    begin("grenade_frag", step=2.5, rays=128); r = 32.0
    lathe([(0, -r)]+[(r*math.sin(R(a)), r*math.cos(R(a))) for a in (165, 150, 135, 121, 108, 95.5, 84.5, 71, 57, 44, 30, 14)], GRN, axis='z', seg=24, smooth=True)
    lathe([(r-0.6, -2.6), (r+1.2, -1.5), (r+1.2, 1.5), (r-0.6, 2.6)], GRN, axis='z', seg=24)                                               # weld seam
    a0, a1 = R(47), R(54); lathe([(r*math.sin(a)+(0.45 if j else -0.6), r*math.cos(a)+(0.3 if j else -0.4)) for a, j in ((a1+0.01, 0), (a1, 1), (a0, 1), (a0-0.01, 0))], "yellow", axis='z', seg=24)
    fuse(30, [(-14, 54, 6), (-30, 38, 10), (-38.5, 14, 12), (-37.5, -8, 10), (-31, -25)])
    pipe([(-9.4, -10, 41), (-9.4, -22, 44), (-5, -31, 40), (5, -31, 40), (9.4, -22, 44), (9.4, -10, 41)], 1.1, "metal", 5)                    # jungle clip
    mark("top", 0, 55); finish(("body",), ao=0.03, budget=3000)

def grenade_frag_east():
    begin("grenade_frag_east", step=2.5, rays=128); prof = [(-39, 12), (-35, 18.5), (-26, 25), (-14, 28.7), (0, 29.8), (13, 28.4), (24, 24.6), (32, 19.2), (37, 13.5)]
    def rad(z):
        for (a, ra), (b, rb) in zip(prof, prof[1:]):
            if a <= z <= b: return ra+(rb-ra)*(z-a)/(b-a)
        return 12
    lathe([(0, -39)]+[(max(4, ra-2.8), z) for z, ra in prof]+[(0, 38)], GRN, axis='z', seg=16, smooth=True)
    for z0, z1 in ((-34, -22.4), (-20, -8.0), (-5.6, 6.8), (9.2, 20.6), (23, 32.4)):                                                    # cast segments
        for c in range(8):
            g = 2.6/rad((z0+z1)/2); A = [2*math.pi*c/8+g/2+(2*math.pi/8-g)*q/2 for q in range(3)]; zm = (z0+z1)/2; rows = []
            for z, d in ((z0, -3.6), (z0+0.9, -0.2), (zm, 0), (z1-0.9, -0.2), (z1, -3.6)): rows.append((z, rad(z)+d))
            bm = bmesh.new(); es_pts = [[bm.verts.new((rr*math.cos(a), rr*math.sin(a), z)) for a in A] for z, rr in rows]; lo = [[bm.verts.new(((rad(z)-3.6)*math.cos(a), (rad(z)-3.6)*math.sin(a), z)) for z, _ in rows[1:-1]] for a in (A[0]-0.02, A[-1]+0.02)]
            for p, q in zip(es_pts, es_pts[1:]):
                for i in range(2): bm.faces.new((p[i], p[i+1], q[i+1], q[i]))
            for s, col in ((0, 0), (1, 2)):
                ch = [es_pts[0][col]]+lo[s]+[es_pts[-1][col]]; up = [es_pts[j][col] for j in range(5)]
                bm.faces.new((ch[0], up[1], ch[1])); bm.faces.new((ch[1], up[1], up[2], ch[2])); bm.faces.new((ch[2], up[2], up[3], ch[3])); bm.faces.new((ch[3], up[3], ch[4]))
            bm.normal_update(); ref = V((math.cos(A[1]), math.sin(A[1]), 0))
            import weapons_lib as wl; wl._mark_all(bm, 34); ob = emit(bm, GRN)
            k_flip(ob, ref)
    fuse(37, [(-13, 61.5, 6), (-26, 48, 9), (-34.5, 22, 14), (-36, -2, 12), (-31, -24)], r=10.5)
    mark("top", 0, 62); finish(("body",), ao=0.03, budget=3500)

def k_flip(ob, ref):
    """Open shell pieces: make sure they face outwards."""
    me = ob.data; s = sum((p.normal.dot(ref))*p.area for p in me.polygons)
    if s < 0: me.flip_normals()

def grenade_smoke():
    begin("grenade_smoke", step=2.5, rays=128)
    lathe([(0, -55), (24, -55), (24, -53.4), (27.6, -53.4), (28.2, -56.5), (30.6, -56.5), (31.6, -55), (31.6, -52), (30.2, -50.6), (30.2, 50.6), (31.6, 52), (31.6, 55), (30.6, 56.5), (28.2, 56.5), (27.6, 53.4), (14, 53.4), (12, 56), (0, 56)], GRN, axis='z', seg=22)
    lathe([(30.1, 8), (30.7, 8.4), (30.7, 37.6), (30.1, 38)], "white", axis='z', seg=22)
    for z in (-30, -8): lathe([(30.1, z-1.6), (31.1, z-0.8), (31.1, z+0.8), (30.1, z+1.6)], GRN, axis='z', seg=22)
    for a in range(45, 360, 90): lathe([(4.4, 53), (4.4, 54.0), (3.2, 54.3), (0, 54.3)], "black", (20.5*math.cos(R(a)), 20.5*math.sin(R(a))), 'z', 8)
    lathe([(0, -55.4), (6, -55.4), (6, -55), (8, -55)], "black", axis='z', seg=10, closed=False)
    fuse(54, [(-14, 78, 6), (-30, 65, 8), (-36.4, 50, 10), (-36, -6, 20), (-33.6, -22)], r=12)
    mark("top", 0, 79); finish(("body",), ao=0.03, budget=3000)

def grenade_flash():
    begin("grenade_flash", step=2.5, rays=128)
    ob = tube(21.5, 17.5, -44, 44, WN, axis='z', seg=24, reg=False)
    cut(ob, *[hole(a+(30 if r % 2 else 0), -31.5+r*21) for r in range(4) for a in range(0, 360, 60)], inner="black", b=0.7)
    keep(ob); cyl(16.2, -44, 44, DK, axis='z', seg=18); lathe([(21.4, -2.6), (22, -2.2), (22, 2.2), (21.4, 2.6)], "blue", axis='z', seg=24)
    for z0, z1 in ((-58, -43), (43, 56)):
        plan(ngon(25.5, 6, ph=30), z0, z1, DK, 2.2); lathe([(22.4, z0-1.2 if z0 < 0 else z1-0.4), (22.4, z0+0.4 if z0 < 0 else z1+1.2)], BK, axis='z', seg=18)
    lathe([(13, -61), (15, -59.6), (15, -58)], WN, axis='z', seg=12)
    fuse(57.5, [(-14, 81.5, 6), (-24, 70, 7), (-28.6, 54, 10), (-28.6, -4, 20), (-26, -20)], r=11, w=13)
    mark("top", 0, 83); finish(("body",), ao=0.03, budget=3800)

def hole(a, z):
    """Round hole through one wall at angle a."""
    return cyl(5.6, 11, 28, None, (0, 0), 'x', 10, reg=False, rot=(0, 0, a), org=(0, 0, z), ph=18)

def mine_at():
    begin("mine_at", step=5, rays=64)
    lathe([(0, 1), (110, 1), (112, 0), (146, 0), (156, 5), (159, 12), (159, 40), (162.5, 43), (162.5, 51), (159, 54), (159, 76), (154, 87), (140, 95), (118, 99.5), (92, 100.5), (90, 96), (66, 96), (0, 96)], GRN, axis='z', seg=44)
    for i in range(16): box((40, 9, 5), (126*math.cos(R(i*22.5)), 126*math.sin(R(i*22.5)), 97.2), GRN, 1.4, (0, 9.5, i*22.5))                     # pressed radial ribs
    lathe([(65, 94), (66, 95), (66, 108), (62, 112), (55, 113), (54, 111), (47, 111), (46, 116), (43, 121), (36, 124), (0, 125)], DK, axis='z', seg=30)  # fuse with pressure cap
    for i in range(6): box((30, 7, 3.4), (22*math.cos(R(i*60)), 22*math.sin(R(i*60)), 125), DK, 1, (0, 1.5, i*60))
    lathe([(9, 124), (9, 127.4), (7.6, 128.4), (0, 128.4)], WN, axis='z', seg=12); lathe([(4.5, 128.2), (4.5, 128.9), (0, 128.9)], "red", axis='z', seg=8)
    for i in range(8): screw((59*math.cos(R(i*45+20)), 59*math.sin(R(i*45+20)), 111.4), 'z', 1, 3.4, 1.6, slot=False, seg=8)
    cyl(13, 150, 165, DK, (0, 25), 'y', 12, 1.6); box((3.2, 2, 14), (0, 165.5, 25), "black", 0)                                              # spare fuse well
    # carry strap on the side
    for s in (-1, 1): ring_loop((s*62, -153, 30), 30, 12, 2.4, 'xz', WN, (0, 0, s*22))
    pts = curve([(-62, -158, 32), (-52, -172, 40), (-26, -183, 45), (0, -186, 46), (26, -183, 45), (52, -172, 40), (62, -158, 32)], 3); rings = []
    for i, p in enumerate(pts): rings.append([V(p)+V((0, 0, 12)), V(p)+V((0, 2.6, 12)), V(p)+V((0, 2.6, -12)), V(p)+V((0, 0, -12))])
    loft3(rings, "canvas", 40)
    mark("ground", 0, 0); finish(("body",), ao=0.05, budget=4500)

def mine_ap():
    begin("mine_ap", step=2.5, rays=128); H = 27
    lathe([(0, -H+1), (44, -H+1), (46, -H), (55, -H), (60, -H+4), (60, -4), (62, -2), (62, 5), (60, 7), (60, 14), (56, 20), (49, 21.5), (47, 17), (0, 17)], GRN, axis='z', seg=32)
    for i in range(24): box((3, 5, 15), (60.2*math.cos(R(i*15)), 60.2*math.sin(R(i*15)), -14.5), GRN, 0.9, (0, 0, i*15))
    c = 14.5; o = 41; q = [(c, c, 4), (o, c, 6), (o, -c, 6), (c, -c, 4), (c, -o, 6), (-c, -o, 6), (-c, -c, 4), (-o, -c, 6), (-o, c, 6), (-c, c, 4), (-c, o, 6), (c, o, 6)]
    plan(q, 14, H, RB, 3.2); q2 = [(a*0.6, b*0.6, r*0.6) for a, b, r in q]; plan(q2, H-1, H+1.6, RB, 1.2)                                       # rubber cross
    lathe([(46.8, 16.8), (46.8, 18.6), (44, 19.2), (42, 17)], DK, axis='z', seg=32)
    cyl(9.5, 54, 78, DK, (0, -9), 'x', 14, 1.4); cyl(6.6, 77, 88, WN, (0, -9), 'x', 10, 1.2); cyl(11, 62, 67, DK, (0, -9), 'x', 14, 0.8)       # side fuse with safety ring
    pipe(circle((86, 0, -23), 13, 'yz', 14, 90), 1.6, "metal", 6, closed=True); box((3, 12, 5), (71, 0, 1.4), "red", 1)
    mark("ground", 0, -H); finish(("body",), ao=0.04, budget=4000)

def claymore():
    begin("claymore", step=5, rays=64); R1 = 222.0; cy = -R1+16; H = 42
    def shell(r0, r1, a, z0, z1, mat, b, n=12): plan([(p[0], p[1], p[2]) for p in arc(0, cy, r1, 90-a, 90+a, n)][::-1]+[(p[0], p[1], p[2]) for p in arc(0, cy, r0, 90+a, 90-a, n)][::-1], z0, z1, mat, b)
    shell(R1-32, R1, 28.6, -H, H, GRN, 3.4)
    shell(R1-1, R1+2.2, 25.6, H-13, H-8.5, GRN, 1.0); shell(R1-1, R1+2.2, 25.6, -H+8.5, -H+13, GRN, 1.0)                                       # raised frame and ribs on the kill side
    for i in range(9): a = R(90-24+i*6); box((3.4, 3.6, 2*H-26), ((R1+0.2)*math.cos(a), cy+(R1+0.2)*math.sin(a), 0), GRN, 0.9, (0, 0, math.degrees(a)-90))
    shell(R1-34.4, R1-31, 21, H-16, H-11, GRN, 1.0); shell(R1-34.4, R1-31, 21, -H+11, -H+16, GRN, 1.0)
    shell(R1-33.4, R1-31, 6, -9, 9, "yellow", 0.4, 4)                                                                                        # "this side towards you" patch
    # moulded slit sight and detonator wells
    for s in (-1, 1):
        prism([(-6, H-2), (8, H-2), (6, H+12, 3), (-4, H+12, 3)], s*5-2, s*5+2, GRN, 0.8); x, y = s*52, cy+math.sqrt((R1-16)**2-52**2)
        lathe([(10, H-3), (10, H+5), (8.6, H+6.4), (6, H+6.4), (6, H+9)], DK if s > 0 else GRN, (x, y), 'z', 12); lathe([(8, H+6), (8.6, H+7), (8.6, H+14), (7.4, H+15.4), (0, H+15.4)], BK, (x, y), 'z', 10)
    x, y = 52, cy+math.sqrt((R1-16)**2-52**2)
    cyl(3.4, H+14, H+30, "metal", (x, y), 'z', 8, 0.8); pipe(curve([(x, y, H+29), (x+2, y-6, H+42), (x+14, y-24, H+36), (x+20, y-40, H-6), (x+4, y-50, -50), (x-30, y-66, -86), (x-90, y-84, -90), (x-120, y-130, -90)], 5), 2.0, "black", 6)
    # scissor legs
    for s in (-1, 1):
        yb = cy+math.sqrt((R1-16)**2-74**2); X = s*74
        box((14, 26, 9), (X, yb, -H-2.5), DK, 1.4); cyl(2.6, X-9, X+9, WN, (yb, -H-3), 'x', 8, 0.4)
        for t, xo in ((-1, -3.6), (1, 3.6)):
            prism([(yb-t*4, -H-1), (yb+t*4, -H-1), (yb+t*36, -92, 1), (yb+t*33, -96), (yb+t*27, -90, 1)], X+xo-1.6, X+xo+1.6, DK, 0.6); prism([(yb+t*22, -89, 1), (yb+t*42, -89, 1), (yb+t*42, -92.5, 1), (yb+t*22, -92.5, 1)], X+xo-5, X+xo+5, DK, 0.7)
    mark("ground", 0, -92.5); finish(("body",), ao=0.05, budget=4500)

def satchel():
    begin("satchel", step=5, rays=64); Z0 = -48
    # six wrapped blocks
    for lay in range(2):
        for i in range(3):
            x = (i-1)*66; z = Z0+17+lay*34; d = 1.5*((i+lay) % 2); sweep([(-82+d, z, 90, 60, 30, 6), (-74+d, z, 90, 64, 33, 6), (74+d, z, 90, 64, 33, 6), (82+d, z, 90, 60, 30, 6)], "canvas" if (i+lay) % 3 else "paint_light", m=1, cap=2, x=x)
            for y in (-81.5, 81.5): box((40, 2.6, 13), (x+4, y+d+(0.6 if y > 0 else -0.6), z+2), "paint_light", 0.8)
    # straps around the bundle with buckles
    T = Z0+68; w = 100.5
    for y in (-46, 46):
        xsec([(-w, Z0-1.8, 5), (w, Z0-1.8, 5), (w, T+1.8, 6), (-w, T+1.8, 6)], y-11, y+11, "gear_dark", 0.8); box((26, 28, 4), (62, y, T+2.6), WN, 1.2); box((12, 16, 5), (62, y, T+3.0), "black", 0)
        prism([(y-9, T+1), (y+9, T+1), (y+9, T+3.4, 1), (y-9, T+3.4, 1)], 74, 98, "gear_dark", 0.5)
    plan([(-11, -84, 2), (11, -84, 2), (11, 84, 2), (-11, 84, 2)], T+1.4, T+3.6, "gear_dark", 0.6)
    pipe(curve([(-101, -40, 0), (-114, -34, 8), (-124, -14, 14), (-124, 14, 14), (-114, 34, 8), (-101, 40, 0)], 4), 4.6, "gear_dark", 8)                                 # carry handle
    # timer unit
    z = T+3; box((96, 66, 26), (-26, 0, z+13), BK, 3.4); prism([(-29, z+25), (29, z+25), (24, z+30, 2), (-24, z+30, 2)], -70, 18, BK, 1.4)
    box((50, 22, 2.4), (-36, 11, z+30), "black", 0.6); seg = []
    for d, digit in enumerate(("abcdef", "abged", "abcdef", "acdfg")):                                                                       # four LCD digits
        x = -56+d*12+(3 if d > 1 else 0); S = {'a': (0, 7, 5.4, 1.5), 'g': (0, 0, 5.4, 1.5), 'd': (0, -7, 5.4, 1.5), 'f': (-3.2, 3.5, 1.5, 5.4), 'b': (3.2, 3.5, 1.5, 5.4), 'e': (-3.2, -3.5, 1.5, 5.4), 'c': (3.2, -3.5, 1.5, 5.4)}
        for q in digit: sx, sy, sw, sh = S[q]; box((sw, sh, 0.5), (x+sx, 11+sy, z+31.4), "light_red", 0)
    for sy in (-3, 3): box((1.6, 1.6, 0.5), (-36.5, 11+sy, z+31.4), "light_red", 0)
    for i in range(4): box((9.5, 8, 4), (-60+i*15.5, -13, z+31), ("red", "paint_light", "paint_light", "yellow")[i], 1.0)
    lathe([(8, z+29), (8, z+33), (6.6, z+35), (0, z+35)], WN, (10, -2), 'z', 12); box((2, 9, 1), (10, -1, z+35.2), "red", 0)
    cyl(2.4, 0, 46, DK, (0, 0), 'z', 6, rot=(0, 24, 0), org=(18, 26, z+16)); lathe([(3.4, 44), (3.4, 50), (0, 51)], RB, axis='z', seg=8, rot=(0, 24, 0), org=(18, 26, z+16))      # stub antenna
    # detonators and wires
    for i, (x, m) in enumerate(((-66, "red"), (0, "yellow"), (66, "blue"))):
        cyl(4.0, 80, 96, "metal", (x, Z0+51), 'y', 8, 0.8); pipe(curve([(x, 95, Z0+51), (x*0.9, 108, Z0+58), (x*0.55-10, 98, T+16), (-26+i*9-9, 60, T+22), (-26+i*9-9, 30, T+18)], 4), 1.9, m, 6)
    mark("ground", 0, Z0-1.8); finish(("body",), ao=0.05, budget=5500)

MODELS = {f.__name__: f for f in (grenade_frag, grenade_frag_east, grenade_smoke, grenade_flash, mine_at, mine_ap, claymore, satchel)}
if __name__ == "__main__": run(MODELS)
