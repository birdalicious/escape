"""Attachments: optic_rds optic_holo optic_4x optic_sniper optic_pso suppressor_rifle suppressor_pistol bipod foregrip ugl_40 flashlight laser_box.
Numbers in mm, origin = mount point = the TOP surface of the gun's rail. Optics stand on +Z; bipod, foregrip and ugl_40 hang from -Z;
flashlight and laser_box stand on +Z because the guns' `side` marker is turned so that its local +Z points away from the gun."""
from weapons_west import *

def knob(r, a, b, at, axis='z', n=12, mat=DK, d=0.9, ch=0.7):
    """Knurled cap."""
    st = 2*math.pi/n; q = []
    for i in range(n):
        for f, rr in ((0.0, r), (0.5, r), (0.58, r-d), (0.92, r-d)): q.append((rr*math.cos((i+f)*st), rr*math.sin((i+f)*st)))
    return _ex(q, a, b, at, axis, mat, ch)

def _ex(q, a, b, at, axis, mat, ch):
    import weapons_lib as wl
    return wl._extrude(q, a, b, lambda u, v, w: wl._AXM[axis](at[0]+u, at[1]+v, w), mat, ch, True)

def clamp(y0, y1, h=7.0, w=13.4, mat=DK, lever=True, nuts=1):
    """Rail clamp whose jaws grip the picatinny teeth below z = 0."""
    xsec(sym([(w-3.6, h, 1), (w, h-3.4, 1), (w, -4.4), (10.4, -6.8, 1), (10.2, -0.6)]), y0, y1, mat, 0.9)
    m = (y0+y1)/2
    if lever:                                                                                                                              # quick-release lever on the left
        cyl(5.2, -w-4.6, -w+1, WN, (m+7, -0.6), 'x', 10, 0.8); prism([(m+12, 3.4, 3), (m+12, -4.2, 3), (m-20, -3.4, 3), (m-23, 0, 3), (m-20, 2.6, 3)], -w-6.4, -w-2.6, mat, 0.9)
    for i in range(nuts):
        y = m+(i-(nuts-1)/2)*24; lathe([(4.8, w-0.4), (4.8, w+2.6), (3.8, w+3.6)], WN, (y, -0.8), 'x', 6)

def see_through(z, r, y0, y1, half=None, eye_back=80):
    """The optic must be open: parallel rays inside the window and rays from the eye through the front window edge may only touch `lens`."""
    import weapons_lib as wl
    bpy.context.view_layer.update(); tree = wl._tree([o for o in bpy.data.objects if o.type == 'MESH']); bad = n = 0; hw, hh = half or (r, r)
    for i in range(-4, 5):
        for j in range(-4, 5):
            if half is None and i*i+j*j > 16: continue
            x, dz = hw*i/4, hh*j/4; n += 2
            if tree.ray_cast(P((x, y0-200, z+dz)), V((0, 1, 0)), 1.0)[0] is not None: bad += 1
            o = P((0, y0-eye_back, z)); t = P((x*0.94, y1, z+dz*0.94)); bad += tree.ray_cast(o, (t-o).normalized(), 1.0)[0] is not None
    if bad: raise SystemExit(f"[weapons] {M.name}: window blocked for {bad} of {n} rays")
    print(f"[weapons] {M.name}: window clear ({n} rays, {2*hw:.0f} x {2*hh:.0f} mm)")

OPT = ("body", "eye", "reticle")

def optic_rds():
    begin("optic_rds", step=3, rays=96); Z = 38.0; S = 30
    lathe([(17.4, -50), (20.4, -50), (21.8, -48.6), (21.8, -38), (20.2, -36), (20.2, 33), (22.2, 35.4), (22.2, 49.6), (20.8, 51), (17.4, 51), (17.4, -50)], DK, (0, Z), seg=S); lathe([(17.4, 51), (17.0, 50.4), (17.0, -49.4), (17.4, -50)], "black", (0, Z), seg=S, closed=True)
    for y in (-44, 42): lathe([(21.6, y-3.2), (22.8, y-2.4), (22.8, y+2.4), (21.6, y+3.2)], BK, (0, Z), seg=S, closed=True)
    # adjustment caps, brightness knob, battery compartment
    lathe([(9.5, Z+17), (9.5, Z+22), (8, Z+23)], DK, (0, 4), 'z', 14); knob(7.6, Z+22.4, Z+30.5, (0, 4), 'z', 11); lathe([(9.5, 17), (9.5, 22), (8, 23)], DK, (4, Z), 'x', 14); knob(7.6, 22.4, 30, (4, Z), 'x', 11)
    box((10, 24, 20), (-22.6, -20, Z), DK, 2.4); knob(10.5, -33.5, -23, (-20, Z), 'x', 14); box((0.6, 7, 1.6), (-33.7, -23, Z), "white", 0)
    sweep([(-34, Z-19, 90, 20, 20, 9), (-28, Z-19, 90, 23, 23, 10), (18, Z-19, 90, 23, 23, 10), (24, Z-19, 90, 20, 20, 9)], DK, m=3, cap=1.4, x=22); knob(9.4, 24, 33, (22, Z-19), 'y', 12, WN)
    # mount: clamp, pedestal, two ring halves with screws
    clamp(-25, 25, 8, nuts=1); prism([(-21, 6), (21, 6), (17, Z-17, 5), (-17, Z-17, 5)], 10.5, mat=DK, b=1.6)
    for y in (-14, 14):
        lathe([(19.8, y-5.5), (23.6, y-5), (23.6, y+5), (19.8, y+5.5)], DK, (0, Z), seg=S, closed=True)
        box((8, 11, 9), (-21.5, y, Z-9), DK, 1.4)
        for s in (-1, 1): screw((s*8, y, Z+22.0), 'z', 1, 2.6, 1.0, slot=False, seg=6)
    part("lens"); cyl(17.2, 41.6, 42.4, "lens", (0, Z), seg=S); part("body")
    see_through(Z, 15.0, -50, 42); mark("eye", -50, Z); mark("reticle", 42, Z); finish(OPT+("lens",), ao=0.04, budget=4000)

def optic_holo():
    begin("optic_holo", step=3, rays=96); Z = 43.0
    # low body
    prism([(-46, 5, 2), (-48, 14, 4), (-43, 22, 5), (-10, 25, 4), (36, 25, 3), (46, 19, 6), (46, 5, 3)], 21, mat=BK, b=2.4)
    for s in (-1, 1): prism([(-38, 9, 2), (4, 9, 2), (4, 19, 3), (-34, 19, 3)], s*20.4, s*22.4, BK, 0.9); prism([(-34, 12), (0, 12), (0, 13.4), (-34, 13.4)], s*22, s*22.8, "black", 0)
    # armoured hood around the window
    hd = xsec(rect(52, 45, 8, 0, Z-0.5), 0, 34, DK, 2.0, reg=False); cut(hd, xsec(rect(38, 30, 5.5, 0, Z), -10, 60, None, 0, reg=False), b=1.4, inner="black"); keep(hd)
    prism([(-9, 23), (4, 23), (4, Z+8, 10), (-5, 28, 8)], 25.6, 22.2, DK, 0.9); prism([(-9, 23), (4, 23), (4, Z+8, 10), (-5, 28, 8)], -25.6, -22.2, DK, 0.9)
    for s in (-1, 1):
        for z in (Z-15, Z+15): screw((s*22, 33.6, z), 'y', 1, 2.7, 1.1, slot=False, seg=6)
        for y in (9, 25): screw((s*25.6, y, Z+10), 'x', s, 2.6, 1.0, slot=False, seg=6)
    for y in (8, 17, 26): box((30, 3, 1.6), (0, y, Z+22.4), DK, 0.5)
    # buttons, transverse battery tube
    for x in (-10, 10): sweep([(-46, 13.5, 90, 14, 11, 4), (-50.6, 13.5, 90, 12.6, 9.6, 4)], RB, m=2, cap=1.0, x=x)
    cyl(8.4, -23.5, 23.5, BK, (40, 12), 'x', 16, 1.4); knob(8.8, 23, 28.5, (40, 12), 'x', 12, WN); box((1, 10, 2.2), (28.6, 40, 12), "black", 0); lathe([(6, 23), (6, 27), (4.8, 28)], WN, (-8, 12), 'x', 10)
    clamp(-30, 26, 6.5, nuts=2)
    part("lens"); box((37.6, 0.8, 29.6), (0, 27, Z), "lens", 0); part("body")
    see_through(Z, 0, 0, 27, half=(17, 13)); mark("eye", 0, Z); mark("reticle", 27, Z); finish(OPT+("lens",), ao=0.04, budget=4000)

def optic_4x():
    begin("optic_4x", step=3, rays=96); Z = 38.0; S = 26
    # cast body: ocular, prism housing, objective bell
    lathe([(15.4, -62), (18, -62), (19, -60.8), (19, -45), (17.4, -43), (17, -28), (0, -26)], DK, (0, Z), seg=S, closed=False); lathe([(0, -54), (14.2, -54), (15.0, -61), (15.4, -62)], "black", (0, Z), seg=S, closed=False)
    sweep([(-34, Z, 90, 34, 34, 15), (-26, Z-2, 90, 38, 40, 13), (14, Z-2, 90, 38, 40, 13), (28, Z, 90, 36, 36, 16)], DK, m=3, cap=1)
    lathe([(0, 20), (17.2, 24), (17.6, 34), (20.6, 46), (22.4, 58), (22.4, 78), (21.2, 79.4), (18.8, 79.4), (18.4, 72), (0, 72)], DK, (0, Z), seg=S)
    for y in (-57, 62, 68): lathe([(18.8 if y < 0 else 22.2, y-1.6), (20.2 if y < 0 else 23.2, y-1), (20.2 if y < 0 else 23.2, y+1), (18.8 if y < 0 else 22.2, y+1.6)], BK, (0, Z), seg=S, closed=True)
    lathe([(19.2, -61), (20.6, -65), (20.0, -70), (17.4, -70.6), (16.6, -66), (16.4, -61), (19.2, -61)], RB, (0, Z), seg=S, smooth=True)                 # eye cup
    # fibre-optic light pipe along the top
    prism([(-30, Z+16), (-27, Z+22, 4), (30, Z+22, 4), (46, Z+20, 3), (46, Z+15)], 6.4, mat=DK, b=1.2); sweep([(-22, Z+22, 90, 6.6, 6.4, 3), (-18, Z+22.6, 90, 7.4, 7, 3), (30, Z+22.6, 90, 7.4, 7, 3), (36, Z+21.6, 90, 6, 6, 3)], "red", m=2, cap=0.6)
    for y in (-10, 10): box((9.6, 3, 5), (0, y, Z+23.2), DK, 0.8)
    # turrets
    lathe([(8.6, 14), (8.6, 21), (7.6, 22)], DK, (4, Z+1), 'x', 14); knob(6.8, 21.4, 28, (4, Z+1), 'x', 10)
    lathe([(8, -14), (8, -20.4), (7, -21.4)], DK, (-16, Z+4), 'x', 14); knob(6.4, -26.6, -20.8, (-16, Z+4), 'x', 10)
    for s in (-1, 1):
        for y, z in ((-22, Z-15), (10, Z-15), (-22, Z+9), (20, Z+9)): screw((s*18.6, y, z), 'x', s, 2.2, 0.8, slot=False, seg=6)
    # mount with thumb screws
    prism([(-26, 6), (18, 6), (12, Z-20, 5), (-20, Z-20, 5)], 9.5, mat=DK, b=1.4); clamp(-31, 24, 8, lever=False, nuts=0)
    for y in (-17, 10): knob(8.2, -25, -14.4, (y, -0.4), 'x', 12, WN); lathe([(4.6, 13), (4.6, 16), (3.6, 17)], WN, (y, -0.4), 'x', 6)
    part("lens"); lathe([(18.5, 72.6), (10, 74.0), (0, 74.4)], "lens", (0, Z), seg=S, smooth=True, closed=False); lathe([(0, -56), (8, -55.8), (14.3, -55.2)], "lens", (0, Z), seg=S, smooth=True, closed=False); part("body")
    mark("eye", -62, Z); mark("reticle", 74, Z); finish(OPT+("lens",), ao=0.04, budget=4500)

def scope_ring(y, Z, r, w=20, S=26):
    """Two-piece scope ring with base clamp and six bolts."""
    lathe([(r-0.6, y-w/2), (r+4.4, y-w/2+0.8), (r+4.4, y+w/2-0.8), (r-0.6, y+w/2)], DK, (0, Z), seg=S); prism([(y-w/2, 4), (y+w/2, 4), (y+w/2, Z-r+4, 1), (y-w/2, Z-r+4, 1)], 10.5, mat=DK, b=1.2); clamp(y-w/2-1, y+w/2+1, 8, lever=False, nuts=1)
    for s in (-1, 1):
        xsec([(s*(r-2), Z-6, 1), (s*(r+8.2), Z-6, 2), (s*(r+8.2), Z+6, 2), (s*(r-2), Z+6, 1)], y-w/2, y+w/2, DK, 1); box((9, w+0.4, 0.8), (s*(r+5), y, Z), "black", 0)
        for d in (-5.4, 5.4): lathe([(2.7, Z+5.6), (2.7, Z+8), (2.1, Z+8.6)], WN, (s*(r+4.8), y+d), 'z', 6)

def optic_sniper():
    begin("optic_sniper", step=4, rays=96); Z = 41.0; S = 28
    lathe([(0, -141), (18.4, -141), (19.4, -154), (21.8, -154.5), (22.8, -153), (22.8, -112), (21, -108), (18, -96), (17.2, -88), (17.2, 86), (19, 98), (27, 128), (30.6, 140), (30.6, 186), (29.4, 188), (27.6, 188), (27, 176), (0, 176)], DK, (0, Z), seg=S)
    lathe([(22, -152), (24.4, -160), (23.6, -170), (20.6, -171), (19.8, -164), (19.4, -152), (22, -152)], RB, (0, Z), seg=S, smooth=True)                 # eye cup
    knob(24.2, -128, -112, (0, Z), 'y', 22, BK, 1.2); cyl(3.6, 22, 34, BK, (0, -120), 'z', 8, 1, org=(0, 0, Z))                                   # zoom ring and throw lever
    for y in (146, 181): lathe([(30.4, y-2.4), (31.8, y-1.6), (31.8, y+1.6), (30.4, y+2.4)], BK, (0, Z), seg=S, closed=True)
    # turret saddle
    sweep([(-24, Z, 90, 36, 36, 16), (-18, Z, 90, 44, 42, 13), (18, Z, 90, 44, 42, 13), (24, Z, 90, 36, 36, 16)], DK, m=3, cap=1)
    for ax, sg, at, c in (('z', 1, (0, 0), Z), ('x', 1, (0, Z), 0), ('x', -1, (0, Z), 0)):
        a = c+sg*19; lathe([(14.6, a), (14.6, a+sg*4), (13.4, a+sg*5)], DK, at, ax, 18); lo, hi = sorted((a+sg*5.4, a+sg*(20 if sg > 0 else 14))); knob(13.4, lo, hi, at, ax, 18, DK, 1.0, 1.0)
        lathe([(13.7, a+sg*7.2), (14.0, a+sg*7.4), (14.0, a+sg*8.6), (13.7, a+sg*8.8)], "white", at, ax, 18); e = a+sg*(20 if sg > 0 else 14); lathe([(6, e-sg*0.4), (6, e+sg*1.4), (0, e+sg*1.4)], WN, at, ax, 6)
    for y in (-60, 56): scope_ring(y, Z, 17.2)
    # flip-up cover on the objective, bubble level
    prism([(183, Z+29), (189, Z+29), (189, Z+35, 2), (183, Z+35, 2)], 6, mat=BK, b=1); lathe([(0, 0), (29, 0), (31, 1.6), (31, 5), (29.6, 6), (28, 3), (0, 2.6)], BK, (0, 0), 'y', S, rot=(-14, 0, 0), org=(0, 191, Z+63.6))
    part("lens"); lathe([(27.2, 176.6), (14, 179), (0, 180)], "lens", (0, Z), seg=S, smooth=True, closed=False); lathe([(0, -143.8), (10, -143.4), (18.6, -142.4)], "lens", (0, Z), seg=S, smooth=True, closed=False); part("body")
    mark("eye", -154, Z); mark("reticle", 180, Z); finish(OPT+("lens",), ao=0.05, budget=7000)

def optic_pso():
    begin("optic_pso", step=4, rays=96); Z = 40.0; S = 26
    lathe([(0, -116), (15.6, -116), (16.4, -127), (18.6, -127), (19.4, -125.6), (19.4, -92), (17.6, -88), (14.6, -78), (14.2, -70), (14.2, 60), (15.4, 66), (18.4, 80), (18.8, 86), (18.8, 134), (17.6, 136), (16.6, 136), (16.2, 126), (0, 126)], DK, (0, Z), seg=S)
    lathe([(18.6, -122), (20.2, -124), (20.2, -138), (21.6, -152), (25.6, -176), (24.6, -180), (22.6, -179), (18.6, -154), (17.4, -140), (17, -122), (18.6, -122)], RB, (0, Z), seg=S, smooth=True)     # long rubber eye cup
    for y in (-134, -144): lathe([(20, y-2), (21.6, y-1), (21.6, y+1), (20, y+2)], RB, (0, Z), seg=S, closed=True)
    lathe([(18.6, 98), (20.2, 99), (20.2, 142), (19.4, 143.4), (18.4, 143.4), (18.4, 134)], DK, (0, Z), seg=S, closed=False); knob(20.8, 100, 108, (0, Z), 'y', 20, DK, 0.9)                                  # sliding sun shade
    # turret housing: big elevation drum on top, windage on the right, battery housing at the front left
    sweep([(-26, Z, 90, 30, 30, 13), (-20, Z-1, 90, 37, 38, 9), (20, Z-1, 90, 37, 38, 9), (26, Z, 90, 30, 30, 13)], DK, m=2, cap=1)
    for ax, at, c in (('z', (0, 0), Z), ('x', (0, Z), 0)):
        lathe([(15, c+17), (15, c+21), (13.6, c+22)], DK, at, ax, 18); knob(15.4, c+22.2, c+34, at, ax, 20, DK, 1.1, 0.8); lathe([(12, c+33.6), (12, c+36), (5, c+36.6), (5, c+37.6), (0, c+37.6)], WN, at, ax, 14)
        for i in range(12): a = R(i*30); q = {'z': (15.6*math.cos(a), 15.6*math.sin(a), c+20), 'x': (c+20, 15.6*math.cos(a), Z+15.6*math.sin(a))}[ax]; box((0.9, 0.9, 2.6) if ax == 'z' else (2.6, 0.9, 0.9), q, "white", 0)
    cyl(9.4, 34, 74, DK, (-14, Z-15), 'y', 14, 1.4); knob(9, 73, 82, (-14, Z-15), 'y', 11, WN); box((8, 16, 12), (12, 44, Z-12), DK, 1.6); cyl(3, 14, 22, WN, (44, Z-12), 'x', 8, 0.6)
    # side bracket: from the housing down the left side to the receiver dovetail
    xsec([(12, Z-14, 3), (12, Z-23, 3), (-12, Z-25, 4), (-22, Z-33, 5), (-23.5, -8, 4), (-23.5, -30), (-32.5, -30), (-32.5, -2, 6), (-31, Z-22, 9), (-18, Z-13, 5)], -19, 19, DK, 1.8)
    prism([(-46, -26, 4), (-40, -20, 6), (-24, -18, 6), (-14, -2, 8), (14, -2, 8), (24, -18, 6), (40, -20, 6), (46, -26, 4), (46, -56, 5), (-46, -56, 5)], -34, -24.6, DK, 1.8)
    prism([(-34, -28, 3), (34, -28, 3), (34, -50, 3), (-34, -50, 3)], -35.6, -33.6, DK, 0.8); prism([(-44, -34), (44, -34), (44, -37.4), (-44, -37.4)], -25, -22.4, DK, 0.6); prism([(-44, -45), (44, -45), (44, -48.4), (-44, -48.4)], -25, -22.4, DK, 0.6)
    cyl(6.6, -40, -35, WN, (18, -39), 'x', 12, 1); prism([(24, -34, 4), (24, -44, 4), (-28, -42.6, 3), (-32, -39, 3), (-28, -36, 3)], -42.4, -38.4, DK, 1); cyl(3.4, -37, -34, WN, (-24, -31), 'x', 8, 0.5)
    part("lens"); lathe([(16.3, 128), (9, 130.2), (0, 131)], "lens", (0, Z), seg=S, smooth=True, closed=False); lathe([(0, -118.8), (8, -118.4), (15.7, -117.4)], "lens", (0, Z), seg=S, smooth=True, closed=False); part("body")
    mark("eye", -127, Z); mark("reticle", 131, Z); finish(OPT+("lens",), ao=0.05, budget=7000)

def can(name, L, r, rb, rc_, bands, grip, mat=DK, S=24):
    """Suppressor: hollow at both ends, extends +Y from its rear face."""
    begin(name, step=4, rays=64)
    ob = lathe([(rb, L), (r-4, L), (r-1.6, L-1), (r, L-3.4), (r, 34), (r-1.4, 32), (r-1.4, 26), (r, 24), (r, 3), (r-1.6, 0.8), (r-3, 0), (rc_, 0), (rc_, 14), (0, 14)][::-1], mat, seg=S, reg=False, closed=False)
    keep(ob); cyl(rb+0.2, L-22, L-20, "black", seg=10)
    tube(rb+2.2, rb, L-20, L+0.2, WN, seg=14, ch=0.8); lathe([(0, 13.6), (rc_+0.1, 13.6)], "black", seg=S, closed=False); lathe([(rc_+1.8, -0.6), (rc_+1.8, 0.4), (rc_, 0.4), (rc_, -0.6), (rc_+1.8, -0.6)], WN, seg=S)
    for y in bands: lathe([(r-0.3, y-1.8), (r+0.7, y-1), (r+0.7, y+1), (r-0.3, y+1.8)], mat, seg=S)
    y0, y1, n = grip
    for i in range(n): a = 360*i/n; box((2.4, y1-y0, 1.8), (r*math.sin(R(a)), (y0+y1)/2, r*math.cos(R(a))), mat, 0.5, (0, a, 0))
    for a in range(0, 360, 60): q = (rb+r-1.8)/2; box((2.8, 1.0, 2.8), (q*math.sin(R(a+30)), L-0.35, q*math.cos(R(a+30))), "black", 0, (0, a, 0))                 # wrench holes in the front cap

def suppressor_rifle():
    can("suppressor_rifle", 172, 19.5, 5.0, 12.4, (60, 100, 140), (5, 22, 16)); mark("muzzle", 172, 0); finish(("body", "muzzle"), ao=0.05, budget=3000)

def suppressor_pistol():
    can("suppressor_pistol", 128, 16.0, 5.6, 8.0, (52, 104), (5, 22, 14), S=22); mark("muzzle", 128, 0); finish(("body", "muzzle"), ao=0.05, budget=3000)

def bipod():
    begin("bipod", step=4, rays=64)
    xsec(sym([(10.2, 0.4), (10.4, 6.6, 1), (13.4, 4.2), (13.4, -3, 1), (16, -5, 1), (16, -13, 2)]), -26, 24, DK, 1.0); knob(8, -25, -14, (0, -1), 'x', 11, WN); lathe([(4.8, 13), (4.8, 16.4), (3.8, 17.4)], WN, (0, -1), 'x', 6)
    prism([(-30, -10, 4), (30, -10, 4), (24, -28, 7), (-24, -28, 7)], 21, mat=DK, b=2); cyl(4.6, 28, 40, WN, (0, -19), 'y', 10, 1); prism([(36, -14, 2), (40, -14, 2), (40, -24, 2), (36, -24, 2)], 9, mat=DK, b=0.8)
    part("legs", (0, 0, -24)); cyl(5.6, -34, 34, WN, (0, -24), 'x', 12, 1)
    for s in (-1, 1):
        a = V((s*24, 0, -24)); f = V((s*118, 26, -262)); d = (f-a).normalized(); L = (f-a).length
        prism([(-11, -14, 6), (11, -14, 6), (12, -34, 6), (-12, -34, 6)], s*22-(0 if s > 0 else 9), s*22+(9 if s > 0 else 0), DK, 1.6)
        pipe([a+d*2, a+d*118], 8.0, DK, 12); pipe([a+d*8, a+d*20], 9.4, WN, 12); pipe([a+d*108, a+d*124], 10.0, DK, 12); pipe([a+d*120, f-d*10], 5.6, WN, 10)
        for i in range(6): pipe([a+d*(136+i*14), a+d*(139+i*14)], 6.4, DK, 10)
        o = V((0, -11.5, 0)); pipe([a+d*16+o, a+d*100+o], 1.6, "metal", 6)                                                                         # spring
        for i in range(11): pipe([a+d*(22+i*7)+o, a+d*(25.4+i*7)+o], 3.0, "metal", 7)
        pipe([a+d*102+V((s*3, 7, 0)), a+d*118+V((s*5, 12, 0))], 3.0, WN, 7); pipe([f-d*24, f-d*20, f-d*6, f, f+d*6], [6.4, 9.4, 11.4, 10.4, 6], RB, 12)            # leg release, rubber foot
    part("body"); mark("ground", 26, -268); finish(("body", "legs"), ao=0.05, budget=5000)

def foregrip():
    begin("foregrip", step=3, rays=96)
    xsec(sym([(10.2, 0.4), (10.4, 6.6, 1), (13.6, 4.2), (13.6, -3, 1), (17, -6, 2), (17, -13, 3), (12, -18, 2)]), -27, 27, BK, 1.2); knob(6.6, 13, 20, (0, -1.5), 'x', 10, WN); lathe([(4.6, -13), (4.6, -16.4), (3.6, -17.4)], WN, (0, -1.5), 'x', 6)
    sweep([(0, -12, 0, 30, 46, 11), (0, -22, 0, 27, 37, 12), (0, -40, 0, 30, 39, 14), (0, -78, 0, 30, 39, 14), (0, -92, 0, 33, 43, 15), (0, -104, 0, 32, 42, 15)], BK, m=3, cap=2)
    for i in range(6):
        for s in (-1, 1): box((2.2, 24, 3.6), (s*14.8, 0, -36-i*8.4), BK, 0.6)
        box((16, 2.2, 3.6), (0, 19.4, -36-i*8.4), BK, 0.6)
    sweep([(0, -102, 0, 30, 40, 14), (0, -110, 0, 30, 40, 14)], DK, m=3, cap=2); box((12, 2, 1.2), (0, 0, -110.4), "black", 0)
    mark("grip_l", 0, -58); finish(("body", "grip_l"), ao=0.04, budget=3000)

def ugl_40():
    begin("ugl_40", step=4, rays=64); Z = -37.0; S = 24
    # receiver with rail clamp, breech and trigger group
    xsec(sym([(10.2, 0.4), (10.4, 6.6, 1), (13.4, 4.2), (13.4, -3, 1), (18, -8, 3), (18, -14, 2)]), -112, 74, DK, 1.2)
    for y in (-88, 52): lathe([(4.8, 13), (4.8, 16.4), (3.8, 17.4)], WN, (y, -1), 'x', 6); cyl(5, -17.4, -13, WN, (y, -1), 'x', 10, 0.8)
    xsec(sym([(19, -8, 6), (25.5, Z+8, 8), (25.5, Z-14, 10), (14, Z-26, 8)]), -146, -104, DK, 2.4); cyl(24, -108, -100, WN, (0, Z), seg=S, ch=1.6)
    prism([(-150, -16, 5), (-106, -16, 4), (-106, Z-24, 4), (-128, Z-30, 6), (-152, Z-14, 6)], 14, mat=DK, b=2)
    trigger(-134, Z-22, 24); band([(-104, Z-22), (-104, Z-52, 9), (-152, Z-50, 9), (-154, Z-10)], 13, 3.8, DK, 0.9); prism([(-116, Z-30, 2), (-110, Z-30, 2), (-110, Z-46, 2), (-115, Z-42, 3)], 8, mat=WN, b=0.9)
    cyl(5.6, -30, -24, WN, (-124, Z), 'x', 10, 1); prism([(-126, Z+3, 3), (-104, Z+3, 3), (-104, Z-3, 3), (-126, Z-3, 3)], -29.4, -26, DK, 0.8)                                 # barrel latch
    prism([(66, -10), (78, -10), (80, Z+20, 3), (68, Z+20, 3)], 15, mat=DK, b=1.4)
    # leaf sight on the left
    box((4, 26, 14), (-17, 58, -4), DK, 1); prism([(48, 0), (54, 0), (54, 34, 3), (48, 34, 3)], -19.6, -16.6, DK, 0.8)
    # sliding barrel
    part("barrel", (0, 0, Z)); lathe([(20.2, 158), (22.6, 158), (24, 156.6), (24, 146), (22.8, 144), (22.8, -99), (0, -99), (0, 80), (20.2, 80), (20.2, 158)], DK, (0, Z), seg=S, closed=True); lathe([(20.1, 80.4), (0, 80.4)], "black", (0, Z), seg=S, closed=False)
    lathe([(20.2, 158), (19.8, 157.4), (19.8, 81), (20.2, 81)], "black", (0, Z), seg=S, closed=True)
    sweep([(-84, Z-1, 90, 50, 50, 22), (-78, Z-1, 90, 55, 54, 24), (62, Z-1, 90, 55, 54, 24), (70, Z-1, 90, 50, 50, 22)], BK, m=3, cap=1.6)
    for i in range(9): lathe([(27, -70+i*15), (29.2, -69+i*15), (29.2, -64+i*15), (27, -63+i*15)], BK, (0, Z-1), seg=S)
    part("body"); mark("muzzle", 158, Z); mark("grip_l", -8, Z-24); finish(("body", "barrel", "muzzle", "grip_l"), ao=0.05, budget=5500)

def flashlight():
    begin("flashlight", step=3, rays=96); Z = 21.0; S = 22
    lathe([(0, -58), (10, -58), (11.6, -56.6), (11.6, -44), (12.4, -43), (12.4, 26), (13.4, 30), (17, 42), (17.6, 45), (17.6, 60), (16.4, 61.4), (14.8, 61.4), (14, 56), (0, 56)], DK, (0, Z), seg=S)
    knob(13.2, -40, -20, (0, Z), 'y', 16, DK, 1.0); knob(12.6, -57, -46, (0, Z), 'y', 14, BK, 0.9); lathe([(6.6, -58), (6.6, -61), (5, -62.6), (0, -63)], RB, (0, Z), seg=12)
    for i in range(3): lathe([(17.4, 47+i*4.4), (18.4, 47.8+i*4.4), (18.4, 49.4+i*4.4), (17.4, 50.2+i*4.4)], DK, (0, Z), seg=S, closed=True)
    for i in range(6): a = R(i*60); box((5, 3, 3), (17*math.cos(a), 61.6, Z+17*math.sin(a)), DK, 0.8, (0, -i*60, 0))
    for y in (-10, 14): lathe([(12, y-5), (15.4, y-4.4), (15.4, y+4.4), (12, y+5)], DK, (0, Z), seg=S); prism([(y-5, 4), (y+5, 4), (y+5, Z-8), (y-5, Z-8)], 9, mat=DK, b=1)
    clamp(-20, 24, 7, lever=False, nuts=1); knob(6.6, -22, -13, (2, -0.6), 'x', 10, WN)
    part("lens"); lathe([(14.4, 57.2), (8, 58.2), (0, 58.4)], "lens", (0, Z), seg=S, smooth=True, closed=False); part("body"); lathe([(14, 57.0), (4, 56.6), (0, 56.4)], "white", (0, Z), seg=S, closed=False)
    mark("light", 62, Z); finish(("body", "lens", "light"), ao=0.04, budget=4000)

def laser_box():
    begin("laser_box", step=3, rays=96); T = TAN
    xsec([(-31, 6, 5), (31, 6, 5), (33, 14, 4), (33, 27, 6), (24, 34, 6), (-24, 34, 6), (-33, 27, 6), (-33, 14, 4)], -50, 46, T, 2.6); clamp(-34, 30, 7, mat=DK, nuts=2)
    prism([(-40, 32), (-36, 37, 3), (30, 37, 3), (36, 32)], 14, mat=T, b=1.4)
    # emitters: visible laser, infrared laser, illuminator
    for x, z, r, m in ((-20, 22, 7.4, "red"), (18, 15, 5.6, "green"), (18, 28, 5.6, "lens")): lathe([(r, 44), (r, 52), (r-1, 53), (r-2.4, 53), (r-2.6, 50), (0, 50)], DK, (x, z), seg=16); lathe([(r-2.7, 50.4), (0, 50.8)], m, (x, z), seg=16, closed=False)
    # adjusters, activation pad, mode switch, battery cap, cable to a pressure switch
    for x, y in ((-21, 26), (21, 26)): lathe([(5.4, 30), (5.4, 36), (4.4, 37)], WN, (x, y), 'z', 10); box((1.2, 8, 0.5), (x, y, 37.0), "black", 0)
    plan(rect(17, 30, 5, 0, -10), 36, 40, RB, 1.4); knob(7, 33.6, 39.6, (21, -26), 'z', 10, BK); box((1.4, 7, 0.6), (21, -28.6, 39.8), "white", 0)
    knob(9.4, -58, -49, (-17, 20), 'y', 12, DK); cyl(4.6, -56, -49, WN, (16, 18), 'y', 8, 0.8)
    pipe(curve([(16, -55, 18), (16, -70, 17), (10, -86, 12), (0, -104, 9), (-4, -118, 8)], 4), 2.4, "black", 7); box((15, 46, 7), (-4, -140, 7), RB, 2.4)
    mark("laser", 53, 22, -20); mark("light", 53, 28, 18); finish(("body", "laser"), ao=0.04, budget=3500)

MODELS = {f.__name__: f for f in (optic_rds, optic_holo, optic_4x, optic_sniper, optic_pso, suppressor_rifle, suppressor_pistol, bipod, foregrip, ugl_40, flashlight, laser_box)}
if __name__ == "__main__": run(MODELS)
