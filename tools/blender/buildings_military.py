"""Military buildings and fortifications (ASSET_SPEC section 6) -> assets/models/structures/.
    bpython tools/blender/buildings_military.py prison_block        (no args = all)
Built with parts_military.Build: every wall / floor / stair adds a simple collision part, finish() verifies the walk graph."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts_military import *

ZC = 3.1                                          # ceiling height of a storey whose floor is at 0.1
BIG = 16000

# ---------------------------------------------------------------------------------------------- shared exterior bits
def pilaster(b, x, y, z0, z1, w=0.42, d=0.10, mat="concrete", bev=0.02): b.box((w, d, z1-z0), (x, y, (z0+z1)/2), mat, bev)
def downpipe(b, x, y, z1, z0=0.15, mat="metal_worn"):
    """On a wall whose face is y (local +Y outwards)."""
    b.rod((x, y+0.07, z0+0.1), (x, y+0.07, z1), 0.045, mat, 8, cap=False); b.rod((x, y+0.07, z0+0.12), (x, y+0.17, z0), 0.045, mat, 8)
    for i in range(3): z = z0+0.3+(z1-z0-0.6)*i/2; b.box((0.13, 0.03, 0.03), (x, y+0.05, z), mat)
    b.box((0.20, 0.16, 0.16), (x, y+0.08, z1), mat, 0.02)
def parapet(b, x0, x1, y0, y1, z0, h, t=0.2, mat="concrete", cap="concrete_dark", cls="concrete"):
    for (a, c, d, e) in ((x0, x1, y1-t, y1), (x0, x1, y0, y0+t), (x0, x0+t, y0+t, y1-t), (x1-t, x1, y0+t, y1-t)):
        b.bx(a, c, d, e, z0, z0+h, mat, 0.0, cls); o = 0.04; b.bx(a-o, c+o, d-o, e+o, z0+h, z0+h+0.07, cap, 0.015)
def roof_vent(b, x, y, z, s=1.0): b.cyl(0.13*s, 0.5*s, (x, y, z+0.25*s), "roof_metal", 10); b.lathe([(0.24*s, 0.44*s), (0.24*s, 0.5*s), (0, 0.66*s)], (x, y, z), 'z', "roof_metal", 10)
def ac_box(b, x, y, z, rz=0):
    with b.at(x, y, z, rz): b.box((0.8, 0.32, 0.55), (0, 0.2, 0.275), "white", 0.02); b.cyl(0.21, 0.02, (-0.12, 0.365, 0.28), "metal_dark", 14, 'y'); b.cyl(0.05, 0.03, (-0.12, 0.37, 0.28), "white", 8, 'y'); [b.box((0.2, 0.012, 0.012), (0.27, 0.364, 0.12+0.06*i), "metal_dark") for i in range(6)]; [b.box((0.04, 0.36, 0.04), (sx*0.3, 0.18, -0.02), "metal_dark") for sx in (-1, 1)]
def stain(b, x, z1, w, L, y=0.004, mat="concrete_dark", n=None):
    """Thin run-off streaks below a sill or coping (wall face local y = 0, facing +Y)."""
    r = b.rnd; n = n or max(3, round(w/0.16))
    for i in range(n):
        c = x-w/2+w*(i+r.uniform(.2, .8))/n; q = r.uniform(.018, .042); h = L*r.uniform(.30, 1.0); k_ = r.uniform(-.02, .02)
        b.poly([(c-q, y, z1), (c-q*0.55+k_, y, z1-h*0.8), (c+k_, y, z1-h), (c+q*0.55+k_, y, z1-h*0.75), (c+q, y, z1)][::-1], mat)
def damp(b, x0, x1, z, h=0.10, mat="concrete_dark"):
    """Uneven rising-damp edge above a plinth (wall face local y = 0, facing +Y)."""
    n = max(4, round((x1-x0)/0.22)); b.poly([(x0, 0.003, z)]+[(x0+(x1-x0)*i/n, 0.003, z+h*b.rnd.uniform(.4, 1.3)) for i in range(n+1)]+[(x1, 0.003, z)], mat)
def bricks_patch(b, x, z, w=0.9, h=0.6, y=0.0):
    """Render has fallen off here: ragged hole with brick courses showing (wall face local y, facing +Y)."""
    r = b.rnd; n = max(3, round(h/0.12)); k_ = 13
    b.poly([(x+w*0.60*math.copysign(abs(math.cos(a))**.8, math.cos(a))*q, y+0.003, z+h*0.62*math.copysign(abs(math.sin(a))**.8, math.sin(a))*q) for a, q in ((2*math.pi*i/k_, r.uniform(.80, 1.12)) for i in range(k_))][::-1], "concrete_dark")
    for j in range(n):
        zz = z-h/2+h*(j+.5)/n; hw = w/2*r.uniform(.72, 1.0)*(1 if 0 < j < n-1 else 0.75); xx = x-hw+(0.12 if j % 2 else 0)+r.uniform(-.05, .05)
        while xx < x+hw-0.12: q = min(0.24, x+hw-xx); b.box((q-0.016, 0.022, h/n-0.016), (xx+q/2, y+0.006, zz), "brick"); xx += q
def crack(b, pts, w=0.018, y=0.004, mat="concrete_dark"):
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        a, c = V((p[0], y, p[1])), V((q[0], y, q[1])); d = (c-a).normalized(); s = V((d.z, 0, -d.x))*w*(1-i/len(pts))
        b.poly([a+s, a-s, c-s*0.6, c+s*0.6] if (s.cross(d)).y < 0 else [a-s, a+s, c+s*0.6, c-s*0.6], mat, True)

# ============================================================================================== prison
def prison_block():
    b = Build("prison_block", seg=1); F = 0.1; X, Y = 5.0, 9.0; t = 0.35; xi, yi = X-t, Y-t; W1, W2 = "plaster", "plaster_c"; D = (1.35, W2)
    b.slab(-X-0.06, X+0.06, -Y-0.06, Y+0.06, FOUND, F, "concrete_dark", cell=1.6)
    xc = 1.1; pw = 3.5; ys = [-yi, -yi+pw+0.15, -yi+2*(pw+0.15)]; yg0 = ys[2]+pw; yg1 = yg0+0.2       # cell bays, guard-room wall
    hw = lambda a, w=0.9: WIN(a, w, 1.92, 2.62, bars=True, glass=False, frame=None, win=False)      # high cell windows
    cw = [y+2.0 for y in ys]
    # shell ----------------------------------------------------------------------------------
    b.wall('x', -X, X, yi+t/2, t, F, ZC, [WIN(-2.95, 1.3, 0.92, 2.15, bars=True, frame="metal_worn", mull=1), DOOR(0, 1.2, 2.2, slot=True, swing="in", mat="paint_dark", name="door_7"), WIN(3.35, 1.0, 1.5, 2.15, bars=True, frame="metal_worn", win=False)], "concrete", W1, '+y', dado=D, base=(0.5, "concrete_dark"))
    b.wall('x', -X, X, -yi-t/2, t, F, ZC, [WIN(0, 1.2, 0.92, 2.15, bars=True, frame="metal_worn")], "concrete", W1, '-y', dado=D, base=(0.5, "concrete_dark"))
    b.wall('y', -yi, yi, -xi-t/2, t, F, ZC, [hw(c) for c in cw]+[WIN(3.6, 1.2, 0.92, 2.15, bars=True, frame="metal_worn")], "concrete", W1, '-x', dado=D, base=(0.5, "concrete_dark"), edges="")
    b.wall('y', -yi, yi, xi+t/2, t, F, ZC, [hw(c) for c in cw]+[hw(5.4, 1.1)], "concrete", W1, '+x', dado=D, base=(0.5, "concrete_dark"), edges="")
    b.slab(-X, X, -Y, Y, ZC, ZC+0.25, "concrete_dark", "white", "concrete", cell=2.5, cls="concrete")
    # inner walls ----------------------------------------------------------------------------
    b.wall('x', -xi, xi, (yg0+yg1)/2, 0.2, F, ZC, [GAP(0, 1.5, 2.3)], W1, W1, '+y', dado=D, base=D, edges="")
    for i in (0, 1):
        for s in (-1, 1): b.wall('x', min(s*xi, s*xc), max(s*xi, s*xc), ys[i]+pw+0.075, 0.15, F, ZC, [], W1, W1, '+y', dado=D, base=D, edges="l" if s > 0 else "r")
    xp = 2.12; b.wall('y', yg1, yi, xp, 0.15, F, ZC, [DOOR(7.25, 1.15, 2.2, style="steel", swing="out", mat="paint_dark", name="door_8")], W1, W1, '+x', dado=D, base=D, edges="")
    # cells ----------------------------------------------------------------------------------
    n_door = {}; H = 2.36; bar = "metal_worn"; cells = []
    for i, y0 in enumerate(ys):
        for s in (-1, 1):
            yd = y0+0.88 if s < 0 else y0+pw-0.88; k_ = i*2+(1 if s < 0 else 2); cells.append((k_, s, y0, yd))
            b.bx(s*xc-0.07, s*xc+0.07, y0, y0+pw, F+H, ZC, "concrete", 0.0, "concrete")
            with b.segs(0), b.face(s*xc, yd, '+x' if s < 0 else '-x', F): b.door(1.15, 2.24, 0.10, "bars", "in", fr=0.055, frame=bar, name=f"door_{k_}")
            a0, a1 = yd-0.63, yd+0.63; runs = [(y0, a0), (a1, y0+pw)]
            for u0, u1 in runs:
                if u1-u0 < 0.05: continue
                n = max(1, round((u1-u0)/0.15)); st = (u1-u0)/n
                for z in (0.05, 1.05, H-0.04): b.bx(s*xc-0.03, s*xc+0.03, u0, u1, F+z-0.035, F+z+0.035, bar, 0.0, "metal")
                for q in range(n): yy = u0+st*(q+.5); b.rod((s*xc, yy, F), (s*xc, yy, F+H), 0.018, bar, 6, cap=False, cls="metal")
    b.n["door"] = 7
    order = {1: (1, -1), 2: (1, 1)}
    with b.segs(0):
        for k_, s, y0, yd in sorted(cells):
            far = y0+pw if s < 0 else y0; into = -1 if s < 0 else 1                 # bunk along the wall away from the door
            with b.at(s*(xi-1.04), far+into*0.47, F, 180 if s < 0 else 0, sc=(-1 if s < 0 else -1, 1, 1)): f_bunk(b, "metal_worn", "white", "canvas" if k_ % 2 else "plaster_c", levels=2 if k_ in (1, 6) else 1, tidy=k_ != 3)
            ny = y0+0.5 if s < 0 else y0+pw-0.5
            with b.face(s*(xi-0.36), ny, '+x' if s < 0 else '-x', F): f_toilet(b, seat="wood")
            with b.face(s*(xi-0.26), ny+(0.95 if s < 0 else -0.95), '+x' if s < 0 else '-x', F): f_sink(b, pedestal=False)
            b.mark("pos", s*2.75, y0+pw/2, F, -90 if s < 0 else 90, name=f"pos_{k_}")
    b.n["pos"] = 6
    b.seg = 0
    # cell stories (left wall x = -xi, partitions...)
    yb = lambda i: ys[i]
    f_tally(b, -2.4, yb(0)+0.004, F+1.62, 0, 38, mat="concrete_dark"); f_ballchain(b, -2.2, yb(0)+2.35, F, 200)
    f_poster(b, 3.1, yb(0)+pw-0.0, F+1.62, 180, kind="sun", bg="plaster_c"); 
    # the poster over the tunnel (cell 4, back wall between sink and bunk)
    with b.at(xi, yb(1)+1.33, F, 90):
        b.poly([(0.40*math.cos(a)*q, 0.005, 0.62+0.36*math.sin(a)*q) for a, q in ((2*math.pi*i/13, b.rnd.uniform(.85, 1.12)) for i in range(13))][::-1], "black")
        for i in range(9): a = 2*math.pi*i/9; b.box((0.15, 0.05, 0.09), (0.42*math.cos(a), 0.012, 0.62+0.38*math.sin(a)), "brick", 0.0, rot=(0, b.rnd.uniform(-40, 40), 0))
        rocks(b, 7, lambda r: V((r.uniform(-.4, .4), r.uniform(.1, .4), 0.03)), 0.04, 0.09, "brick")
        with b.at(0.10, 0.02, 0.86, 0, 0, 24): f_poster(b, 0, 0, 0, 0, 0.62, 0.80, "yellow", "boss")
    with b.at(xi-0.1, yb(2)+pw-1.45, F+0.85, 90): f_duck(b, 0.16, 0.1, 0.0, 20, 1.5)
    f_bucket(b, -1.75, yb(2)+2.2, F, "metal_worn", fill="black"); f_tally(b, 1.9, yb(2)+pw-0.004, F+1.6, 180, 9, mat="concrete_dark")
    b.mark("loot", -2.3, yb(1)+0.55, F); b.mark("loot", 2.3, yb(2)+0.6, F)
    # corridor -------------------------------------------------------------------------------
    for s in (-1, 1): b.bx(s*0.72-0.04, s*0.72+0.04, -yi+0.1, yg0-0.1, F, F+0.004, "yellow")
    with b.segs(0):
        for y in (-6.6, -2.9, 0.9): f_tubelight(b, 0, y, ZC, 90)
        f_bucket(b, -0.78, -8.25, F, "blue"); b.rod((-0.70, -8.30, F+0.1), (-0.50, -8.58, F+1.45), 0.013, "wood_light", 6); b.ell((0.07, 0.07, 0.16), (-0.71, -8.27, F+0.24), "white", 6, 4)
    f_poster(b, 0.86, -yi, F+1.7, 0, 0.36, 0.48, "white", "wanted")
    # gate to the guard room: always "accidentally" left open
    for x in (-0.72, 0.72): b.bx(x-0.03, x+0.03, yg0-0.03, yg1+0.03, F, F+2.32, bar, 0, "metal")
    b.bx(-0.75, 0.75, yg0-0.03, yg1+0.03, F+2.26, F+2.32, bar)
    with b.segs(0), b.at(-0.74, yg1+0.06, F, 176): leaf_bars(b, 1.3, 2.2, 0.05)
    b.cbox((1.3, 0.06, 2.2), (-1.40, yg1+0.09, F+1.1), "metal")
    # guard room -----------------------------------------------------------------------------
    with b.segs(0):
        with b.face(-2.75, 6.35, '-x', F):
            f_desk(b, "wood", metal=False, peds=(1,)); f_monitor(b, -0.42, -0.10, 0.77, 14, pic="plaster_c"); f_monitor(b, 0.02, -0.14, 0.77, -8, pic="light_amber"); f_mug(b, 0.34, 0.18, 0.77, "red"); f_donut(b, 0.52, 0.08, 0.77); f_papers(b, 0.05, 0.2, 0.77); f_phone(b, 0.55, -0.2, 0.77, 180)
            b.mark("loot", -0.5, 0.2, 0.77)
            with b.at(0, 0.62, 0, 180): f_office_chair(b)
        with b.face(-xi+0.24, 7.85, '+x', F): f_filing(b, "paint_light")
        with b.face(-3.95, yg1+0.26, '+y', F): f_locker(b, 3, "plaster_c", ajar=1)
        with b.at(1.35, 4.0, F, 0):
            f_table(b, 0.9, 0.8, 0.74); f_mug(b, -0.25, 0.2, 0.74, "blue"); f_mug(b, 0.28, -0.22, 0.74, "white", 90); f_donut(b, 0.05, 0.05, 0.74, False); b.mark("loot", 0.25, 0.18, 0.74)
            for i in range(7): b.box((0.06, 0.09, 0.002), (b.rnd.uniform(-.25, .25), b.rnd.uniform(-.25, .25), 0.742+0.001*i), "white" if i % 3 else "red", rot=(0, 0, b.rnd.uniform(0, 180)))
            with b.at(0, 0.72, 0): f_stool(b)
            with b.at(0.05, -0.74, 0): f_stool(b)
        f_tubelight(b, -1.3, 6.4, ZC, 90); f_tubelight(b, 3.4, 5.6, ZC, 90); f_extinguisher(b, 0.98, yg1, F+0.6)
    with b.at(-xi, 6.35, F+1.75, -90): f_keyboard_hooks(b, 0, 0, 0, 0, 1.0, 0.62)
    f_clock(b, -1.9, yi, F+2.35, 180); f_poster(b, 1.3, yi, F+1.65, 180, kind="wanted", bg="white"); f_poster(b, 1.72, yi, F+1.60, 180, 0.3, 0.42, "plaster_b", "blob", 6); f_poster(b, 2.045, 5.4, F+1.7, 90, 0.6, 0.45, "plaster_c", "sun")
    # property room: everyone's confiscated bits and pieces
    with b.segs(0):
        with b.face(xi-0.26, 3.7, '-x', F): f_shelf(b, 1.9, 0.46, 1.95, 4, stuff=True, loot=True)
        with b.face(xi-0.38, 6.0, '-x', F): f_table(b, 1.3, 0.66, 0.76, "wood", "wood"); b.mark("loot", 0, 0.08, 0.76); f_papers(b, 0.4, 0, 0.76, 2)
        with b.face(2.9, yg1+0.28, '+y', F): f_crate(b, (0.8, 0.45, 0.4), "wood_light")
        f_duck(b, 3.05, yg1+0.3, F+0.41, -30, 1.4); f_cactus(b, xi-0.36, 5.6, F+0.76)
    b.mark("loot", 2.8, yg1+0.28, F+0.41)
    b.seg = 1
    # outside --------------------------------------------------------------------------------
    for x in (-X+0.21, X-0.21):
        for s in (-1, 1): pilaster(b, x, s*(Y+0.04), F-0.3, ZC+0.2)
    for y in [-Y+0.21, ys[1]-0.075, ys[2]-0.075, yg0+0.1, Y-0.21]:
        for s in (-1, 1): b.box((0.10, 0.42, ZC+0.5-F), (s*(X+0.04), y, (ZC+0.2+F-0.3)/2), "concrete", 0.02)
    b.bx(-X-0.10, X+0.10, -Y-0.10, Y+0.10, ZC+0.02, ZC+0.27, "concrete", 0.03); parapet(b, -X, X, -Y, Y, ZC+0.25, 0.5)
    with b.face(0, Y, '+y'):
        b.apron(2.2, F, 1.1); b.box((2.3, 1.15, 0.14), (0, 0.55, 2.62), "concrete", 0.025, "concrete"); [b.beam((x, 0.0, 2.05), (x, 0.85, 2.54), 0.07, 0.07, "metal_dark") for x in (-1.0, 1.0)]
        b.box((2.32, 0.02, 0.10), (0, 1.13, 2.62), "yellow"); f_bulkhead(b, 0.98, 0.0, 1.95)
        for x in (-4.0, 4.0): f_flood(b, x, -0.10, ZC+0.82, 0, -38, 1.15)
        for x, w in ((-2.95, 1.2), (3.35, 0.9)): stain(b, x, 1.0 if x < 0 else 1.55, w, 0.6)
        bricks_patch(b, -4.0, 0.95, 0.8, 0.45); crack(b, [(1.6, 2.7), (1.75, 2.35), (1.68, 2.1), (1.9, 1.75), (1.85, 1.5)])
    for s, f in ((-1, '-x'), (1, '+x')):
        with b.face(s*X, 0, f):
            for c in cw: stain(b, -s*c if f == '+x' else c, F+1.88, 0.8, 1.0)
            downpipe(b, (-s if f == '+x' else 1)*(yg0+0.45), 0, ZC+0.02); bricks_patch(b, (-s if f == '+x' else 1)*-3.3, 0.8, 1.0, 0.5)
    with b.face(0, -Y, '-y'): ac_box(b, 2.6, 0, 1.6); downpipe(b, -3.4, 0, ZC+0.02); stain(b, 0, 1.0, 1.1, 0.6); crack(b, [(-1.5, 0.6), (-1.7, 1.0), (-1.62, 1.3), (-1.9, 1.8)])
    for x, y in ((-2.6, -5), (2.2, 1.0), (2.8, -6.2)): roof_vent(b, x, y, ZC+0.25)
    zt = ZC+0.25+0.5
    for x in (-4.9, 0, 4.9): b.rod((x, Y-0.1, zt), (x, Y-0.1, zt+0.55), 0.02, "metal_dark", 6)
    coil(b, (-4.9, Y-0.1, zt+0.32), (4.9, Y-0.1, zt+0.32), 0.28, 0.55, 9, 0.008, every=4)
    # walk graph -----------------------------------------------------------------------------
    o = b.nav(0, Y+1.5, 0, True); d7 = b.nav(0, Y-t/2, F); g = b.nav(0, 7.2, F); g2 = b.nav(0, 3.2, F); gate = b.nav(0, (yg0+yg1)/2, F); b.link(o, d7, g, g2, gate)
    w1 = b.nav(-1.75, 7.2, F); w2 = b.nav(-1.75, 3.6, F); b.link(g, w1, w2, g2); w3 = b.nav(-3.5, 3.6, F); b.link(w2, w3)
    d8 = b.nav(xp, 7.25, F); p1 = b.nav(3.1, 7.25, F); p2 = b.nav(3.1, 3.9, F); b.link(g, d8, p1, p2)
    cor = {}
    for k_, s, y0, yd in cells: cor[k_] = b.nav(0, yd, F); a = b.nav(s*xc, yd, F); c = b.nav(s*2.75, yd+(0.75 if s < 0 else -0.75), F); b.link(cor[k_], a, c)
    end = b.nav(0, -yi+0.75, F); b.link(*sorted(cor.values(), key=lambda i: -b.nodes[i][0].y)); b.link(gate, max(cor.values(), key=lambda i: b.nodes[i][0].y)); b.link(min(cor.values(), key=lambda i: b.nodes[i][0].y), end)
    b.mark("pos", -1.6, 7.5, F, 0); b.mark("pos", -3.9, 3.7, F, -90); b.mark("pos", 0, -7.6, F, 0); b.mark("pos", 3.1, 5.2, F, 0); b.mark("pos", 0, Y+1.3, 0, 0)
    b.finish(required=[f"door_{i}" for i in range(1, 9)]+[f"pos_{i}" for i in range(1, 7)], pivots=[f"door_{i}" for i in range(1, 9)], budget=BIG+8000, ao_dist=1.1)

def wall_wire(b, x0, x1, z, y=0.0, posts=(), coilz=0.36, rad=0.30, pitch=0.42):
    """Y-brackets, four barbed strands and a razor coil on top of a wall (along x)."""
    for x in posts:
        b.rod((x, y, z-0.05), (x, y, z+0.12), 0.028, "metal_worn", 6, cap=False)
        for sy in (-1, 1): b.beam((x, y, z+0.08), (x, y+sy*0.44, z+0.60), 0.045, 0.02, "metal_worn", up=(1, 0, 0))
    for sy in (-1, 1):
        for t in (0.62, 0.97): b.rod((x0, y+sy*0.44*t, z+0.08+0.52*t), (x1, y+sy*0.44*t, z+0.08+0.52*t), 0.007, "metal", 3, cap=False)
    coil(b, (x0, y, z+coilz), (x1, y, z+coilz), rad, pitch, 10, 0.008, every=3)

def prison_wall():
    b = Build("prison_wall"); H = 5.0
    b.panel('xzy', (-3, 3), (FOUND, H-0.13), (-0.13, 0.13), m0="concrete", cell=1.25, edges="lr"); b.cbx(-3, 3, -0.14, 0.14, FOUND, H, "concrete"); b.cbx(-3, 3, -0.2, 0.2, FOUND, 0.5, "concrete")
    b.bx(-3, 3, -0.20, 0.20, FOUND, 0.50, "concrete_dark", 0.03)
    for x, w in ((-2.89, 0.22), (-1, 0.3), (1, 0.3), (2.89, 0.22)): b.bx(x-w/2, x+w/2, -0.20, 0.20, 0.42, H-0.1, "concrete", 0.025)
    for z, h in ((2.62, 0.16), (4.62, 0.26)): b.bx(-3, 3, -0.165, 0.165, z, z+h, "concrete", 0.02)
    b.bx(-3, 3, -0.27, 0.27, H-0.13, H, "concrete_dark", 0.03)
    for sy, xs in ((1, (-2.2, 0.35, 2.1)), (-1, (-1.9, 0.5, 1.8))):
        with b.at(0, sy*0.13, 0, 0 if sy > 0 else 180):
            for i, x in enumerate(xs): stain(b, x, 4.62, 0.5+0.2*(i % 2), 1.0+0.25*i)
            for x in (-2.0, 0.0, 2.0): damp(b, x-0.84, x+0.84, 0.5)
    with b.at(0, 0.13, 0): bricks_patch(b, 1.95, 1.55, 1.0, 0.72); crack(b, [(-0.3, 2.6), (-0.1, 2.2), (-0.22, 1.85), (0.1, 1.4), (0.05, 1.1)])
    with b.at(0, -0.13, 0, 180): crack(b, [(-2.0, 4.6), (-1.8, 4.1), (-1.95, 3.7), (-1.6, 3.2), (-1.65, 2.8)]); bricks_patch(b, -0.1, 3.4, 0.8, 0.5)
    wall_wire(b, -3, 3, H, posts=(-2.89, -1, 1, 2.89))
    b.finish(budget=3000, ao_dist=0.9)

def prison_corner():
    b = Build("prison_corner"); b.bx(-0.36, 0.36, -0.36, 0.36, FOUND, 0.55, "concrete_dark", 0.03); b.bx(-0.30, 0.30, -0.30, 0.30, 0.5, 5.12, "concrete", 0.035, "concrete"); b.cbx(-0.36, 0.36, -0.36, 0.36, FOUND, 0.55, "concrete")
    for z in (1.6, 3.4): b.bx(-0.325, 0.325, -0.325, 0.325, z, z+0.14, "concrete", 0.02)
    b.bx(-0.37, 0.37, -0.37, 0.37, 5.10, 5.20, "concrete_dark", 0.025); b.box((0.66, 0.66, 0.12), (0, 0, 5.25), "concrete_dark", 0.02, taper=(0.35, 0.35))
    for sx in (-1, 1):
        for sy in (-1, 1): b.rod((sx*0.2, sy*0.2, 5.15), (sx*0.42, sy*0.42, 5.58), 0.018, "metal_worn", 5)
    n = 26; P = [((0.40+0.10*math.cos(4*a))*math.cos(a), (0.40+0.10*math.cos(4*a))*math.sin(a), 5.42+0.10*math.sin(6*a)) for a in [2*math.pi*i/n for i in range(n)]]; b.pipe(P, 0.008, "metal", 3, closed=True)
    P = [((0.36+0.08*math.cos(3*a+1))*math.cos(a), (0.36+0.08*math.cos(3*a+1))*math.sin(a), 5.52-0.09*math.sin(5*a)) for a in [2*math.pi*i/n for i in range(n)]]; b.pipe(P, 0.008, "metal", 3, closed=True)
    for q in range(12): a = q*0.53; c = V((0.42*math.cos(a), 0.42*math.sin(a), 5.46+0.06*math.sin(3*a))); w = 0.03; b.poly([c+V((0, 0, w)), c+V((w, 0, -w)), c+V((-w*0.3, w, -w*0.4))], "metal", True)
    with b.at(0, 0.30, 0): stain(b, 0.05, 5.1, 0.3, 1.1)
    b.finish(budget=1200, ao_dist=0.7)

def gate_leaf_prison(b, w, h, z0=0.10):
    """Local: x 0..w from the hinge, y centred. Sheet below, bars above."""
    fr = "metal_worn"; f = 0.10; zm = 2.75
    for x in (f/2, w-f/2): b.bx(x-f/2, x+f/2, -0.05, 0.05, z0, h, fr, 0.012)
    for z in (z0+0.05, 1.42, zm, h-0.05): b.bx(f, w-f, -0.045, 0.045, z-0.05, z+0.05, fr, 0.010)
    b.bx(f, w-f, -0.012, 0.012, z0+0.1, zm-0.05, "roof_metal"); n = 6
    for i in range(n):
        x = f+(w-2*f)*(i+.5)/n
        for sy in (-1, 1): b.box((0.07, 0.022, zm-1.55), (x, sy*0.02, (zm+1.42)/2), "roof_metal", 0.008); b.box((0.07, 0.022, 0.40), (x, sy*0.02, z0+0.31), "roof_metal", 0.008)
    m = 9
    for i in range(m): x = f+(w-2*f)*(i+1)/(m+1); b.rod((x, 0, zm+0.04), (x, 0, h+0.16), 0.016, fr, 6, r2=0.016, cap=False); b.lathe([(0.026, 0), (0, 0.11)], (x, 0, h+0.14), 'z', fr, 5)
    for sy in (-1, 1): b.stripes(f, w-f, 0.70, 1.33, sy*0.026, pitch=0.44, face=sy)
    for z in (0.55, 2.2, h-0.35): b.rod((-0.02, 0, z-0.10), (-0.02, 0, z+0.10), 0.045, "metal_dark", 8); b.bx(0, 0.36, -0.058, 0.058, z-0.03, z+0.03, "metal_dark")

def prison_gate():
    b = Build("prison_gate"); H = 5.0; P = [(-3.0, -2.65), (1.2, 1.55), (2.8, 3.0)]; X0, X1 = -2.65, 1.2; cx = (X0+X1)/2
    b.bx(-3, 3, -0.30, 0.30, FOUND, 0.02, "concrete_dark", 0.0, "concrete")
    for i, (a, c) in enumerate(P):
        d = 0.30 if i < 2 else 0.2
        b.bx(a, c, -d, d, -0.3, H+(0.25 if i < 2 else -0.1), "concrete", 0.03, "concrete"); b.bx(a-(0.04 if i else 0), c+(0.04 if i < 2 else 0), -d-0.05, d+0.05, -0.3, 0.55, "concrete_dark", 0.03)
        if i < 2:
            b.bx(a-(0.05 if i else 0), c+0.05, -d-0.05, d+0.05, H+0.22, H+0.34, "concrete_dark", 0.025)
            for sy in (-1, 1): b.stripes(a+0.02, c-0.02, 0.62, 1.7, sy*(d+0.004), pitch=0.4, face=sy)
    b.panel('xzy', (1.55, 2.8), (2.31, H-0.13), (-0.14, 0.14), m0="concrete", cell=1.2, cls="concrete", edges="b"); b.bx(1.55, 3.0, -0.26, 0.26, H-0.13, H, "concrete_dark", 0.03); b.bx(1.5, 2.85, -0.17, 0.17, 2.31, 2.47, "concrete", 0.02)
    with b.face((1.55+2.8)/2, 0, '+y', 0.02): b.door(1.15, 2.2, 0.28, "steel", "in", name="door_3", slot=True, stripe=False, mat="paint_dark")
    # overhead beam with stripes, lamps and beacon
    for sy in (-1, 1): b.bx(X0, X1, sy*0.13-0.02, sy*0.13+0.02, 4.55, H, "metal_worn", 0.0); b.stripes(X0, X1, 4.62, 4.93, sy*0.152, pitch=0.5, face=sy)
    b.bx(X0, X1, -0.17, 0.17, 4.52, 4.58, "metal_worn", 0.01); b.bx(X0, X1, -0.17, 0.17, H-0.05, H+0.01, "metal_worn", 0.01); b.cbx(X0, X1, -0.15, 0.15, 4.52, H, "metal")
    for x in (X0+0.55, X1-0.55): f_flood(b, x, 0.10, H+0.01, 0, -42, 1.05); f_flood(b, x, -0.10, H+0.01, 180, -42, 1.05)
    b.cyl(0.09, 0.06, (cx, 0, H+0.04), "metal_dark", 10); b.lathe([(0.075, 0.0), (0.075, 0.10), (0.05, 0.15), (0, 0.17)], (cx, 0, H+0.07), 'z', "light_red", 10)
    wall_wire(b, 1.55, 3.0, H, posts=(2.2,), pitch=0.42)
    # leaves
    w = cx-(X0+0.08)-0.008
    with b.node("door_1", (X0+0.08, 0, 0)):
        with b.at(X0+0.08, 0, 0): gate_leaf_prison(b, w, 4.30)
    with b.node("door_2", (X1-0.08, 0, 0)):
        with b.at(X1-0.08, 0, 0, sc=(-1, 1, 1)):
            gate_leaf_prison(b, w, 4.30)
            for sy in (-1, 1): b.box((0.34, 0.03, 0.22), (w-0.14, sy*0.07, 1.55), "metal_dark", 0.01); b.box((0.05, 0.05, 0.18), (w-0.22, sy*0.10, 1.55), "metal", 0.01)
            b.lathe([(0.03, -0.008), (0.045, -0.008), (0.045, 0.008), (0.03, 0.008)], (w-0.05, 0.11, 1.44), 'y', "metal", 8, True); b.box((0.10, 0.04, 0.09), (w-0.05, 0.11, 1.36), "brass", 0.012)
    # intercom and "no blobs" pictogram beside the side door
    with b.at(1.375, 0.30, 0): b.box((0.16, 0.05, 0.24), (0, 0.025, 1.92), "metal", 0.012); [b.box((0.10, 0.008, 0.010), (0, 0.052, 1.96+0.025*i), "black") for i in range(3)]; b.cyl(0.016, 0.02, (0, 0.055, 1.87), "light_red", 8, 'y')
    with b.at(2.175, 0.14, 3.35):
        b.cyl(0.40, 0.02, (0, 0.01, 0), "white", 20, 'y'); b.lathe([(0.32, 0), (0.40, 0), (0.40, 0.03), (0.32, 0.03)], (0, 0.0, 0), 'y', "red", 20, True)
        f = lambda a, c, rx, rz, m, q: b.v.add([V((a+rx*math.cos(2*math.pi*i/12), q, c+rz*math.sin(2*math.pi*i/12))) for i in range(12)], [tuple(reversed(range(12)))], m, b.M, False)
        f(0, -0.03, 0.15, 0.22, "black", 0.024); [f(sx*0.06, 0.05, 0.055, 0.055, "white", 0.026) for sx in (-1, 1)]; [f(sx*0.05, 0.05, 0.02, 0.02, "black", 0.028) for sx in (-1, 1)]
        b.box((0.70, 0.02, 0.075), (0, 0.032, 0), "red", rot=(0, 45, 0))
    with b.at(0, 0.14, 0): stain(b, 2.3, 4.9, 0.5, 0.9)
    f_bulkhead(b, 2.175, 0.14, 2.62)
    # no nav_ nodes on purpose: the game treats things with doors + nodes as closed buildings, a gate must stay part of the open grid
    b.finish(required=["door_1", "door_2", "door_3"], pivots=["door_1", "door_2", "door_3"], budget=9000, ao_dist=0.9)

def tower_nav(b, L, z0):
    ids = []
    for i, (x, y, z) in enumerate(L): ids.append(b.nav(x, y, z))
    b.link(*ids); return ids

def prison_tower():
    b = Build("prison_tower"); F = 0.1; Z = 6.5; o = 1.75; t = 0.2; i_ = o-t; c = 0.65; ring = i_-c
    b.slab(-o-0.12, o+0.12, -o-0.12, o+0.12, FOUND, F, "concrete_dark", cell=2)
    slit = lambda a, z: GAP(a, 0.32, 0.95, z)
    b.wall('x', -o, o, o-t/2, t, F, Z-0.2, [DOOR(0, 1.15, 2.2, slot=True, swing="out", name="door_1"), slit(0.9, 4.9)], "concrete", "plaster", '+y', cell=1.5, base=(0.7, "concrete_dark"))
    b.wall('x', -o, o, -o+t/2, t, F, Z-0.2, [slit(0, 2.75)], "concrete", "plaster", '-y', cell=1.5, base=(0.7, "concrete_dark"))
    b.wall('y', -i_, i_, -o+t/2, t, F, Z-0.2, [slit(0, 1.65)], "concrete", "plaster", '-x', cell=1.5, edges="", base=(0.7, "concrete_dark"))
    b.wall('y', -i_, i_, o-t/2, t, F, Z-0.2, [slit(0, 3.8)], "concrete", "plaster", '+x', cell=1.5, edges="", base=(0.7, "concrete_dark"))
    b.panel('xzy', (-c, c), (F, Z-0.2), (-c, c), m0="plaster", ms="plaster", cell=1.6, cls="concrete", edges="lr")
    L = b.winding(c, ring, F, Z, 6, 0, mat="concrete", nose="yellow")
    # cabin
    q = 2.15; tw = 0.15; cn = c+0.30; hs = [(-i_, -c, -i_, cn), (-c, c, -i_, -c)]
    b.slab(-q, q, -q, q, Z-0.2, Z, "concrete_dark", "concrete", "concrete", holes=hs, cell=1.6)
    b.bx(-q-0.06, q+0.06, q-0.10, q+0.06, Z-0.30, Z+0.02, "concrete", 0.03); b.bx(-q-0.06, q+0.06, -q-0.06, -q+0.10, Z-0.30, Z+0.02, "concrete", 0.03); b.bx(q-0.10, q+0.06, -q, q, Z-0.30, Z+0.02, "concrete", 0.03); b.bx(-q-0.06, -q+0.10, -q, q, Z-0.30, Z+0.02, "concrete", 0.03)
    for (sx, sy) in ((-1, -1), (-1, 1), (1, -1), (1, 1)):                     # brackets under the overhang
        b.extr([(o-0.02, Z-0.9), (q-0.08, Z-0.28), (o-0.02, Z-0.28)] if sx > 0 else [(-o+0.02, Z-0.9), (-o+0.02, Z-0.28), (-q+0.08, Z-0.28)], 'y', sy*1.2-0.1, sy*1.2+0.1, "concrete"); b.extr([(o-0.02, Z-0.9), (q-0.08, Z-0.28), (o-0.02, Z-0.28)] if sy > 0 else [(-o+0.02, Z-0.9), (-o+0.02, Z-0.28), (-q+0.08, Z-0.28)], 'x', sx*1.2-0.1, sx*1.2+0.1, "concrete")
    sill = 1.0; zt = Z+2.25
    for ax, cc, ot in (('x', q-tw/2, '+y'), ('x', -q+tw/2, '-y'), ('y', -q+tw/2, '-x'), ('y', q-tw/2, '+x')):
        e = q if ax == 'x' else q-tw
        b.wall(ax, -e, e, cc, tw, Z, Z+sill, [], "roof_metal", "wood_light", ot, "metal", cell=1.2, edges="lrt", ms="metal_worn")
        for i in range(9):
            u = -q+0.24+(2*q-0.48)*i/8
            with b.face(u if ax == 'x' else cc, cc if ax == 'x' else u, ot, Z): b.box((0.10, 0.025, sill-0.10), (0, tw/2+0.012, sill/2), "roof_metal", 0.010)
        with b.face(0 if ax == 'x' else cc, cc if ax == 'x' else 0, ot, Z): b.box((2*q+0.02, tw+0.10, 0.05), (0, 0, sill+0.02), "metal_worn", 0.012); b.box((2*q, 0.10, 0.22), (0, 0, 2.25-0.11), "metal_worn", 0.01); b.cbox((2*q, 0.1, 0.25), (0, 0, 2.15), "metal"); b.box((0.08, 0.08, 1.05), (0, 0, 1.0+0.55), "metal_worn", 0.0)
    for sx in (-1, 1):
        for sy in (-1, 1): b.box((0.17, 0.17, 2.25), (sx*(q-0.085), sy*(q-0.085), Z+1.125), "metal_worn", 0.015, "metal")
    r = q+0.45; ap = V((0, 0, zt+0.85)); C = [V((-r, -r, zt)), V((r, -r, zt)), V((r, r, zt)), V((-r, r, zt))]
    b.v.add(C+[ap], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], "roof_metal", b.M, False); b.bx(-r, r, -r, r, zt-0.10, zt, "metal_worn", 0.02); b.col("sheet").add(C+[ap], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], None, b.M)
    for i in range(4):
        a, d = C[i], C[(i+1) % 4]; b.rod(a, ap, 0.05, "metal_worn", 6)
        for u in (0.2, 0.4, 0.6, 0.8): p = a.lerp(d, u); k_ = 1-abs(u-.5)*2; b.beam(p+V((0, 0, 0.012)), p.lerp(ap, 0) + (ap-(a+d)/2)*k_*0.985+V((0, 0, 0.012)), 0.05, 0.04, "roof_metal")
    b.cyl(0.10, 0.10, ap, "metal_worn", 8); b.rod(ap, ap+V((0, 0, 0.9)), 0.015, "metal_dark", 5); b.ell((0.05, 0.05, 0.07), ap+V((0, 0, 0.95)), "light_red", 8, 6)
    # rails, lamps, horns, stool, thermos
    for a, d in (((-c, -c), (-c, cn)), ((-i_, cn), (-c, cn)), ((-c, -c), (c, -c))): b.rail((*a, Z), (*d, Z), mat="metal_worn", post=0.9, ends=(1, 1) if a != (-c, -c) or d == (-c, cn) else (0, 1))
    for x, y, rz in ((q-0.1, q+0.08, 0), (-q+0.1, -q-0.08, 180)): b.box((0.10, 0.4, 0.06), (x, y+(0.1 if rz == 0 else -0.1), Z+0.86), "metal_worn"); f_flood(b, x, y+(0.24 if rz == 0 else -0.24), Z+0.88, rz, -34, 1.35)
    for rz in (45, 225):
        with b.at(0, 0, zt+0.25, rz): b.lathe([(0.03, 0), (0.05, 0.12), (0.19, 0.38), (0.175, 0.38), (0.04, 0.14), (0, 0.14)], (0, r*0.92, -0.02), 'y', "paint_light", 10); b.beam((0, r*0.8, -0.1), (0, r*0.95, -0.05), 0.04, 0.04, "metal_dark")
    b.seg = 0
    with b.at(-0.25, 0.25, Z): f_stool(b)
    with b.face(1.70, 1.66, '-x', Z): f_crate(b, (0.55, 0.38, 0.34), "polymer_green"); f_mug(b, 0.1, 0, 0.35, "red"); b.mark("loot", -0.12, 0, 0.36)
    f_tubelight(b, 0.6, 0.6, zt-0.1, 0); f_bulkhead(b, 0, o, 2.65)
    b.seg = 1
    with b.face(0, o, '+y'): b.apron(1.7, F, 0.9); stain(b, 1.2, 5.6, 0.5, 1.5); crack(b, [(-1.3, 0.8), (-1.15, 1.4), (-1.3, 1.9), (-1.1, 2.5)])
    with b.face(-o, 0, '-x'): stain(b, 0, 1.7, 0.5, 0.9); bricks_patch(b, 0.9, 3.9, 0.7, 0.5)
    with b.face(o, 0, '+x'): stain(b, 0, 3.85, 0.5, 1.4); bricks_patch(b, -0.8, 1.6, 0.8, 0.5)
    # graph
    n0 = b.nav(0, o+1.5, 0, True); n1 = b.nav(0, o-t/2, F); n2 = b.nav(0, (c+i_)/2, F); b.link(n0, n1, n2); ids = tower_nav(b, L[:-1]+[(L[-1][0], L[-1][1], Z)], F); b.link(n2, ids[0])
    t1 = b.nav(1.2, 0.4, Z); t2 = b.nav(0.5, 1.4, Z); t3 = b.nav(-1.2, 1.35, Z); b.link(ids[-1], t1, t2, t3)
    b.mark("pos", 0.6, 1.0, Z, 0); b.mark("pos", 1.25, -1.0, Z, 180); b.mark("pos", 0, o+1.2, 0, 0)
    for x, y, f in ((0.0, q-tw-0.6, '+y'), (1.2, q-tw-0.6, '+y'), (q-tw-0.6, 0.2, '+x'), (1.2, -q+tw+0.6, '-y'), (-q+tw+0.6, 1.35, '-x')):
        with b.face(x, y, f, Z): b.mark("win", 0, 0, 0)
    b.finish(required=["door_1", "pos_1"], pivots=["door_1"], budget=8000, ao_dist=0.9)

def guard_tower():
    b = Build("guard_tower"); Z = 5.0; p = 1.5; c = 0.65; ring = 0.80; q = 1.92; W, WL, WD = "wood_dark", "wood_light", "bark"
    for sx in (-1, 1):
        for sy in (-1, 1): b.bx(sx*p-0.10, sx*p+0.10, sy*p-0.10, sy*p+0.10, FOUND, Z+2.3, W, 0.018, "wood"); b.bx(sx*p-0.22, sx*p+0.22, sy*p-0.22, sy*p+0.22, FOUND, 0.12, "concrete", 0.03, "concrete")
    L = b.winding(c, ring, 0.0, Z, 5, 0, mat=WL, cls="wood", under=W, rails="io", railmat=W, th=0.12)
    for z0, z1, sides in ((0.35, 2.3, "wse"), (2.5, 4.6, "nwse")):                       # X bracing outside the posts
        for d in sides:
            with b.face(0, 0, {'n': '+y', 's': '-y', 'w': '-x', 'e': '+x'}[d]):
                b.beam((-p, p+0.13, z0), (p, p+0.13, z1), 0.05, 0.14, W, 0.008); b.beam((p, p+0.17, z0), (-p, p+0.17, z1), 0.05, 0.14, W, 0.008); b.cbeam((-p, p+0.13, z0), (p, p+0.13, z1), 0.05, 0.12, "wood"); b.cbeam((p, p+0.17, z0), (-p, p+0.17, z1), 0.05, 0.12, "wood")
                for x, z in ((-p, z0), (p, z1), (p, z0), (-p, z1)): b.cyl(0.035, 0.04, (x, p+0.20, z), "metal_dark", 6, 'y')
    for z in (2.40, 4.70):
        for d in ('+y', '-y', '+x', '-x'):
            with b.face(0, 0, d): b.beam((-p-0.25, p+0.06, z), (p+0.25, p+0.06, z), 0.10, 0.18, W, 0.012)
    # platform: joists, planks around the L-shaped stair hole
    hs = [(-c-ring, -c, -c, c+ring), (-c, 1.0, c, c+ring)]
    for x in (-1.75, -c+0.05, 0.2, 1.05, 1.75): b.bx(x-0.05, x+0.05, -q, (c-0.04 if -0.6 < x < 1.1 else q) , Z-0.25, Z-0.06, W)
    b.slab(-q, q, -q, q, Z-0.06, Z, WL, W, W, holes=hs, cell=1.3, cls="wood"); n = 14
    for i in range(1, n): x = -q+2*q*i/n; [b.bx(x-0.006, x+0.006, y0, y1, Z-0.002, Z+0.003, WD) for y0, y1 in (((-q, -c) if -c-ring < x < -c else (-q, c) if -c <= x < 1.0 else (-q, q)),)]
    zt = Z+2.3
    for d in ('+y', '-y', '+x', '-x'):                                                   # plank parapet
        with b.face(0, 0, d, Z):
            for i, z in enumerate((0.16, 0.48, 0.80)): b.box((2*q+0.06, 0.045, 0.27), (0.02*(i-1), q-0.02, z), WL, 0.008, rot=(0, b.rnd.uniform(-.5, .5), 0))
            for x in (-q+0.06, -0.65, 0.65, q-0.06): b.box((0.09, 0.07, 1.0), (x, q-0.08, 0.47), W, 0.01)
            b.box((2*q+0.1, 0.18, 0.05), (0, q-0.04, 0.985), W, 0.012); b.cbox((2*q, 0.10, 1.02), (0, q-0.05, 0.5), "wood")
    # roof
    with b.at(0, 0, zt+0.16, 0, 7):
        r = q+0.35; b.box((2*r, 2*r+0.1, 0.03), (0, 0, 0.05), "roof_metal", 0, "sheet"); m = 13
        for i in range(m): b.box((0.07, 2*r+0.1, 0.035), (-r+0.1+(2*r-0.2)*i/(m-1), 0, 0.075), "roof_metal", 0.012)
        for y in (-p-0.1, 0, p+0.1): b.box((2*r-0.1, 0.10, 0.14), (0, y, -0.03), W, 0.012)
    for sx in (-1, 1):
        b.beam((sx*p, -p-0.35, zt-0.02-0.18), (sx*p, p+0.35, zt+0.23-0.18+0.03), 0.10, 0.16, W, 0.012)
        for sy in (-1, 1): b.beam((sx*p, sy*(p-0.55), zt-0.05), (sx*p, sy*(p-0.04), zt-0.62), 0.07, 0.09, W); b.beam((sx*(p-0.55), sy*p, zt-0.05), (sx*(p-0.04), sy*p, zt-0.62), 0.07, 0.09, W)
    for a, d in (((-c, -c), (-c, c)), ((-c, c), (1.0, c)), ((1.0, c), (1.0, c+ring))): b.rail((*a, Z), (*d, Z), mat=W, r=0.03, post=0.9)
    for x, z, y in ((-1.2, 1.01, 0), (-0.6, 1.01, 0), (0.02, 1.01, 0), (0.64, 1.01, 0), (1.25, 1.01, 0), (-0.32, 1.19, 0.01), (0.95, 1.19, 0.0)): bag(b, T(x, -q+0.05+y, Z+z, b.rnd.uniform(-6, 6)), 0.62, 0.34, 0.19)
    f_flood(b, q-0.12, 0.2, Z+1.01, -120, -30, 1.25); b.cbx(-1.5, 1.55, -q-0.12, -q+0.22, Z+1.0, Z+1.18, "earth")
    b.seg = 0
    with b.face(1.55, 0.15, '-x', Z): f_crate(b, (0.75, 0.4, 0.36), "polymer_green"); b.mark("loot", 0.1, 0, 0.37)
    with b.at(0.95, -0.35, Z): f_stool(b, WL, 0.42); b.mark("loot", 0, 0, 0.42)
    f_mug(b, 0.9, -0.42, Z+0.43, "green")
    with b.at(0, 0, zt+0.05, 0, -90): f_bulkhead(b, 0, 0, 0)
    n0 = b.nav(-1.05, p+1.6, 0, True); ids = tower_nav(b, L[:-1]+[(L[-1][0], L[-1][1], Z)], 0); b.link(n0, ids[0]); t1 = b.nav(0.1, -1.1, Z); t2 = b.nav(1.2, -1.15, Z); b.link(ids[-1], t1, t2)
    b.mark("pos", 0.1, -1.05, Z, 180); b.mark("pos", 1.25, -1.0, Z, -90); b.mark("pos", -1.05, p+1.2, 0, 0)
    for x, y, f in ((-0.45, -q+0.72, '-y'), (0.6, -q+0.72, '-y'), (1.18, -0.9, '+x'), (-q+0.75, -1.15, '-x')):
        with b.face(x, y, f, Z): b.mark("win", 0, 0, 0)
    b.finish(required=["pos_1"], budget=9000, ao_dist=0.8)


# ---------------------------------------------------------------------------------------------- roofs, stairs, extras
def gable_roof(b, X, Y, z, deg=24, over=0.5, mat="roof_slate", gable="plaster", trim="wood_light", rows=5, vent=True, cls="sheet", t=0.3):
    """Ridge along y; eaves at x = +-(X+over), wall tops at z. Overlapping sheet courses, fascia, closed gable ends."""
    a = R(deg); L = (X+over)/math.cos(a); zr = z+0.12+(X+over)*math.tan(a)-over*math.tan(a)
    for sx in (-1, 1):
        with b.mat4(T(sx*(X+over), 0, z+0.12-over*math.tan(a)) @ Matrix.Diagonal((-sx, 1, 1, 1)) @ T(ry=-deg)):          # local x runs from the eave up to the ridge
            st = L/rows
            for i in range(rows): b.box((st+0.12, 2*(Y+over), 0.035), (st*(i+.5)-0.04, 0, 0.05), mat, 0, rot=(0, 1.1, 0))
            for i in range(rows):                                                                                                  # corrugation hints
                for q in range(6): b.box((st*0.96, 0.05, 0.03), (st*(i+.5)-0.04, -(Y+over)+0.35+(2*(Y+over)-0.7)*(q+(0.25 if i % 2 else 0.6))/6, 0.078), mat, 0, rot=(0, 1.1, 0))
            b.box((0.05, 2*(Y+over)+0.04, 0.2), (0.0, 0, -0.02), trim, 0.008); b.cbox((L, 2*(Y+over), 0.06), (L/2, 0, 0.04), cls)
            for sy in (-1, 1): b.box((L, 0.05, 0.2), (L/2, sy*(Y+over+0.01), -0.02), trim, 0.008)
            b.box((over+0.3, 2*(Y+over)-0.1, 0.02), ((over+0.3)/2, 0, -0.03), trim)
        b.rod((sx*(X+over+0.06), -Y-over, z-0.12), (sx*(X+over+0.06), Y+over, z-0.06), 0.06, "metal_worn", 6)
    b.box((0.36, 2*(Y+over)+0.06, 0.05), (0, 0, zr+0.07), mat, 0.02)
    for sy in (-1, 1):
        P = [(-X, z-0.02), (X, z-0.02), (0, z+X*math.tan(a)+0.02)]; b.extr(P, 'y', sy*Y-(t if sy > 0 else 0), sy*Y+(0 if sy > 0 else t), gable, "wood")
        if vent:
            with b.face(0, sy*Y, '+y' if sy > 0 else '-y', z+X*math.tan(a)*0.42): b.box((0.8, 0.05, 0.6), (0, 0.02, 0), trim, 0.008); [b.box((0.68, 0.05, 0.05), (0, 0.045, -0.2+0.1*i), "wood_dark", rot=(35, 0, 0)) for i in range(5)]
    return zr

def f_fireboard(b, x, z=1.35):
    """Post-soviet fire point: red board with shovel, hook, axe and cone buckets (wall face local y = 0)."""
    b.box((1.5, 0.04, 1.0), (x, 0.02, z), "red", 0.008); b.box((1.58, 0.05, 0.05), (x, 0.025, z+0.52), "white"); b.box((1.58, 0.05, 0.05), (x, 0.025, z-0.52), "white")
    b.rod((x-0.55, 0.07, z-0.42), (x-0.55, 0.07, z+0.18), 0.016, "wood_light", 6); b.box((0.20, 0.02, 0.24), (x-0.55, 0.07, z+0.28), "metal_worn", 0.006, taper=(0.7, 1))
    b.rod((x-0.2, 0.07, z-0.35), (x-0.2, 0.07, z+0.35), 0.016, "wood_light", 6); b.box((0.22, 0.03, 0.10), (x-0.15, 0.07, z+0.32), "metal_worn", 0.004)
    for q in (0.18, 0.50): b.lathe([(0.005, -0.17), (0.115, 0.14), (0.10, 0.14), (0, -0.10)], (x+q, 0.13, z), 'z', "red" if q < 0.3 else "white", 9)

def ustairs(b, F, h, w=1.35, gap=0.16, going=0.27, land=1.35, mat="concrete", rail=True, nose=None, top_open=False):
    """Two parallel flights with a half landing. Local frame: +Y uphill, y 0 = first riser and arrival edge, F = lower floor height;
    flight A on +X, B (back towards y 0) on -X. Returns well length and the 6 walk points."""
    n = round(h/2/0.173); c = (w+gap)/2; L = (n-1)*going; m = F+h/2
    with b.at(c, 0, F): b.stairs(h/2, w, going, mat=mat, under="slab", n=n, nose=nose)
    b.slab(-w-gap/2, w+gap/2, L, L+land, m-0.18, m, mat, cell=1.5)
    with b.at(-c, L, m, 180): b.stairs(h/2, w, going, mat=mat, under="slab", n=n, nose=nose)
    if rail:
        b.rail((gap/2+0.03, -0.05, F+0.1), (gap/2+0.03, L, m), post=1.1); b.rail((-gap/2-0.03, L, m+0.1), (-gap/2-0.03, 0, F+h), post=1.1); b.rod((gap/2+0.03, L, m+0.98), (-gap/2-0.03, L, m+1.08), 0.026, "metal_worn", 7)
    return L+land, [(c, -0.6, F), (c, L+land/2, m), (-c, L+land/2, m), (-c, -0.6, F+h)]

def barracks():
    b = Build("barracks"); F = 0.1; X, Y, t = 5.0, 10.0, 0.3; xi, yi = X-t, Y-t; O, I, D = "plaster_b", "plaster", (1.25, "plaster_c"); BS = (0.45, "concrete_dark")
    b.slab(-X-0.08, X+0.08, -Y-0.08, Y+0.08, FOUND, F, "wood", side="concrete_dark", cell=2)
    yb = [3.2, 0.3, -2.6, -5.5, -8.4]; yw = [1.75, -1.15, -4.05, -6.95]; yd = 5.4
    b.wall('x', -X, X, yi+t/2, t, F, ZC, [WIN(-3.0, 1.2), DOOR(0, 1.25, 2.2, "wood", "in", glass=True, mat="wood_dark"), WIN(3.0, 1.2)], O, I, '+y', dado=D, base=BS)
    b.wall('x', -X, X, -yi-t/2, t, F, ZC, [WIN(-1.9, 1.1), DOOR(0, 1.2, 2.2, "steel", "in"), WIN(1.9, 1.1)], O, I, '-y', dado=D, base=BS)
    for s, f in ((-1, '-x'), (1, '+x')): b.wall('y', -yi, yi, s*(xi+t/2), t, F, ZC, [WIN(y, 1.15) for y in yw]+[WIN(7.4, 1.0)], O, I, f, dado=D, base=BS, edges="")
    b.slab(-X, X, -Y, Y, ZC, ZC+0.12, "wood_dark", "white", cell=2.6, cls="wood")
    b.wall('x', -xi, xi, yd, 0.15, F, ZC, [GAP(0, 1.7, 2.3, trim="wood")], I, I, '+y', dado=D, base=D, edges="")
    b.seg = 0
    for s in (-1, 1): b.wall('y', yd+0.075, yi, s*1.25, 0.14, F, ZC, [DOOR(6.35, 1.15, 2.2, "wood", "in", mat="wood")], I, I, '-x' if s > 0 else '+x', dado=D, base=D, edges="")
    b.seg = 1; gable_roof(b, X, Y, ZC+0.02, 24, 0.45, "roof_slate", O, "wood_light")
    b.seg = 0
    for i, y in enumerate(yb):                                              # dormitory: heads to the wall
        for s in (-1, 1):
            with b.face(s*(xi-1.05), y, '+y', F):
                with b.at(0, 0, 0, 0, sc=(s*-1, 1, 1) if s > 0 else 1): f_bunk(b, "metal_worn", "white", ("canvas", "polymer_green", "canvas", "leather", "canvas")[i], tidy=(i*2+(s > 0)) % 7 != 3, lite=True)
            with b.face(s*(xi-0.24), y-0.66 if y-0.66 > -yi+0.2 else y+0.66, '-x' if s > 0 else '+x', F): f_locker(b, 1, "paint_light", 0.42, 0.45, 1.8)
            with b.at(s*(xi-2.42), y, F, -90*s): f_footlocker(b, "polymer_green" if i % 2 else "wood_dark", 0.70, 0.36, 0.32)
    with b.at(0, -5.6, F): f_table(b, 1.5, 0.75, 0.74, loot=True); [f_mug(b, x, y, 0.74, m) for x, y, m in ((-0.4, 0.15, "white"), (0.3, -0.2, "blue"))]; b.box((0.10, 0.16, 0.004), (0.1, 0.1, 0.743), "red", rot=(0, 0, 30)); b.box((0.10, 0.16, 0.004), (0.16, 0.02, 0.744), "white", rot=(0, 0, -20))
    for x, y in ((-0.45, -4.85), (0.45, -6.35)):
        with b.at(x, y, F): f_stool(b)
    with b.at(0, 0.6, F): stove(b, ZC-F)
    b.mark("loot", -2.28, yb[1], F+0.33); b.mark("loot", 2.28, yb[3], F+0.33)
    for y in (3.0, -1.2, -6.2): f_tubelight(b, 0, y, ZC, 90)
    # washroom (left), duty NCO (right)
    for q in (0, 1):
        with b.face(-xi+0.38, 9.2-1.15*q, '+x', F): f_toilet(b)
    b.wall('x', -xi, -xi+1.35, 8.62, 0.06, F, F+1.9, [], "plaster_c", None, '+y', "wood", edges="lrt")
    for y in (6.0, 6.75):
        with b.face(-xi+0.26, y, '+x', F): f_sink(b, False)
    b.box((0.02, 1.4, 0.6), (-xi+0.01, 6.4, F+1.6), "chrome"); f_bucket(b, -1.7, 9.3, F, "blue")
    with b.face(xi-0.42, 6.22, '-x', F): f_desk(b, "wood"); f_phone(b, 0.4, -0.1, 0.77, 180); f_papers(b, -0.2, 0.1, 0.77); f_desklamp(b, -0.55, -0.2, 0.77, 60); b.mark("loot", 0.1, 0.15, 0.77)
    with b.at(3.25, 6.22, F, -90): f_chair(b)
    with b.at(1.78, 8.62, F, -90): f_bunk(b, "metal_worn", "white", "canvas", 1, lite=True)
    f_poster(b, 1.95, yd+0.075, F+1.7, 0, kind="boss", bg="plaster_c"); f_clock(b, 0, yi, F+2.6, 180, 0.15); f_poster(b, -0.0, -yi, F+2.55, 0, 0.5, 0.35, "plaster_c", "sun")
    for x in (-1.7, -1.25, 1.35): f_poster(b, x, yd-0.075, F+1.65, 180, 0.34, 0.46, "white" if x < 0 else "yellow", "wanted" if x < -1.5 else "blob", 4*x)
    f_tubelight(b, 0, 7.6, ZC, 90); f_tubelight(b, -3, 7.6, ZC); f_tubelight(b, 3, 7.6, ZC); f_extinguisher(b, -1.18, 8.6, F+0.7, -90)
    b.seg = 1
    # outside
    for sx in (-1, 1):
        for sy in (-1, 1): pilaster(b, sx*(X-0.2), sy*(Y+0.03), F-0.3, ZC, 0.45, 0.10, "white"); b.box((0.10, 0.45, ZC-F+0.3), (sx*(X+0.03), sy*(Y-0.2), (ZC+F-0.3)/2), "white", 0.02)
    with b.face(0, Y, '+y'):
        b.apron(2.6, F, 1.5); [b.bx(x-0.07, x+0.07, 1.2, 1.34, -0.4, 2.62, "white", 0.012, "wood") for x in (-1.1, 1.1)]
        with b.at(0, 0, 2.62, 0, -9): b.box((2.8, 1.65, 0.05), (0, 0.78, 0.04), "roof_slate", 0.01, "sheet"); b.box((2.8, 0.05, 0.16), (0, 1.60, 0.0), "wood_light", 0.008); [b.box((0.08, 1.55, 0.12), (x, 0.78, -0.04), "wood_light") for x in (-1.1, 1.1)]
        f_bulkhead(b, 0.95, 0, 2.05)
    with b.face(X, 0, '+x'): f_fireboard(b, -0.3, 1.5); downpipe(b, -9.5, 0, ZC-0.1); downpipe(b, 9.5, 0, ZC-0.1)
    with b.face(-X, 0, '-x'): downpipe(b, -9.5, 0, ZC-0.1); downpipe(b, 9.5, 0, ZC-0.1); bricks_patch(b, -3.0, 0.8, 1.2, 0.6)
    with b.face(0, -Y, '-y'): b.apron(1.7, F, 0.8); f_bulkhead(b, 0, 0, 2.55)
    b.cyl(0.10, 1.6, (0, 0.6-0.25, 5.4), "metal_dark", 8); b.lathe([(0.17, 0), (0.17, 0.04), (0, 0.14)], (0, 0.6-0.25, 6.22), 'z', "metal_dark", 8)
    # graph
    o = b.nav(0, Y+1.5, 0, True); d1 = b.nav(0, yi+t/2, F); v = b.nav(0, 7.9, F); v2 = b.nav(0, 6.35, F); g = b.nav(0, yd, F); b.link(o, d1, v, v2, g)
    dl = b.nav(-1.25, 6.35, F); l1 = b.nav(-2.4, 6.35, F); l2 = b.nav(-2.4, 8.6, F); b.link(v2, dl, l1, l2); dr = b.nav(1.25, 6.35, F); r1 = b.nav(2.2, 6.35, F); r2 = b.nav(2.9, 7.6, F); b.link(v2, dr, r1, r2)
    a0 = [b.nav(s*1.1, yw[0]+(0 if j == 0 else 0), F) for j, s in enumerate((-1, 1))]; b.link(g, a0[0]); b.link(g, a0[1])
    side = {-1: [a0[0]], 1: [a0[1]]}
    for s in (-1, 1):
        for y in yw[1:]: side[s].append(b.nav(s*1.1, y, F))
        b.link(*side[s])
    e = b.nav(0, -8.3, F); d2 = b.nav(0, -yi-t/2, F); o2 = b.nav(0, -Y-1.5, 0, True); b.link(side[-1][-1], e, side[1][-1]); b.link(e, d2, o2)
    b.mark("pos", 0.75, 8.15, F, 0); b.mark("pos", -2.4, 7.4, F, 0); b.mark("pos", 2.9, 7.4, F, 0); b.mark("pos", -1.2, 4.2, F, 0); b.mark("pos", 1.2, -3.0, F, 180); b.mark("pos", -1.1, -7.6, F, 180); b.mark("pos", -0.5, Y+2.2, 0, 0)
    b.finish(required=["door_1", "door_2"], pivots=["door_1", "door_2", "door_3", "door_4"], budget=BIG+800, ao_dist=1.2)

def stove(b, H, pipe=True):
    """Pot-belly stove, front +Y, pipe up to H."""
    b.box((0.62, 0.62, 0.05), (0, 0, 0.025), "brick", 0.01); b.lathe([(0.17, 0.12), (0.20, 0.16), (0.235, 0.35), (0.22, 0.55), (0.235, 0.60), (0.235, 0.64), (0, 0.66)], (0, 0, 0), 'z', "metal_dark", 14)
    for i in range(4): a = math.pi/4+i*math.pi/2; b.rod((0.20*math.cos(a), 0.20*math.sin(a), 0.03), (0.15*math.cos(a), 0.15*math.sin(a), 0.18), 0.022, "metal_dark", 5)
    b.box((0.20, 0.05, 0.17), (0, 0.215, 0.36), "metal_dark", 0.01); [b.box((0.03, 0.012, 0.11), (-0.05+0.05*i, 0.243, 0.36), "light_amber") for i in range(3)]; b.box((0.04, 0.05, 0.02), (0.10, 0.25, 0.37), "metal")
    if pipe: b.rod((0, -0.1, 0.62), (0, -0.1, 1.55), 0.055, "metal_dark", 8); b.rod((0, -0.1, 1.55), (0, -0.25, 1.75), 0.055, "metal_dark", 8); b.rod((0, -0.25, 1.72), (0, -0.25, H), 0.055, "metal_dark", 8, cap=False)
    b.lathe([(0.09, 0), (0.10, 0.02), (0.085, 0.11), (0.03, 0.13), (0, 0.15)], (0.07, 0.07, 0.655), 'z', "blue", 10); b.pipe([(0.15, 0.10, 0.70), (0.20, 0.12, 0.77), (0.215, 0.125, 0.79)], 0.012, "blue", 5)
    b.crod((0, 0, 0), (0, 0, 0.66), 0.25, "metal", 8)

def hq_building():
    b = Build("hq_building"); F = 0.1; X, Y, t = 7.0, 6.0, 0.3; xi, yi = X-t, Y-t; H = 3.1; F2 = F+H; RF = F2+H; O, I, D, BS = "plaster_c", "plaster", (1.2, "plaster_b"), (0.55, "concrete_dark")
    hx = 1.55; ys = -2.25; C = F+H-0.2                                      # hall half width, stair line, ceiling height
    b.slab(-X-0.08, X+0.08, -Y-0.08, Y+0.08, FOUND, F, "concrete_dark", cell=2); W = lambda a, w=1.2: WIN(a, w, 0.92, 2.25)
    for q, z in enumerate((F, F2)):
        front = [W(-5.0), W(-2.9), W(2.9), W(5.0)]
        b.wall('x', -X, X, yi+t/2, t, z, z+H, front+[DOOR(0, 1.35, 2.25, "wood", "in", mat="wood_dark", glass=q == 1)], O, I, '+y', dado=D, base=BS if q == 0 else None)
        b.wall('x', -X, X, -yi-t/2, t, z, z+H, [W(-4.2)]+([DOOR(5.3, 1.2, 2.2, "steel", "in")] if q == 0 else [W(4.2)]), O, I, '-y', dado=D, base=BS if q == 0 else None)
        for s, f in ((-1, '-x'), (1, '+x')): b.wall('y', -yi, yi, s*(xi+t/2), t, z, z+H, [W(3.0)]+([W(-3.0)] if (q, s) != (0, 1) else []), O, I, f, dado=D, base=BS if q == 0 else None, edges="")
    b.wall('x', -hx, hx, -yi-0.0+0.02, 0.04, F+1.6, F+2.9, [], I, I, '+y', None, edges="")
    well = (-hx, hx, -yi, ys)
    b.slab(-xi, xi, -yi, yi, C, F2, "wood", "white", "white", holes=[well], cell=2.2)
    b.slab(-xi, xi, -yi, yi, F2+H-0.2, RF, "concrete_dark", "white", "white", holes=[well], cell=2.4)
    b.seg = 0
    for q, z in enumerate((F, F2)):                                          # hall walls and room partitions
        for s in (-1, 1):
            b.wall('y', -yi, yi, s*(hx+0.075), 0.15, z, z+H-0.2, [DOOR(3.6, 1.15, 2.2, "wood", "out" if q == 0 else "out", mat="wood", name=None)]+([DOOR(-1.25, 1.15, 2.2, "wood", "out", mat="wood")]), I, I, '-x' if s < 0 else '+x', dado=D, base=D, edges="")
            b.wall('x', min(s*xi, s*(hx+0.15)), max(s*xi, s*(hx+0.15)), 0.6, 0.15, z, z+H-0.2, [], I, I, '+y', dado=D, base=D, edges="")
    b.seg = 1
    pts = []
    for q, z in enumerate((F, F2)):
        with b.face(0, ys, '-y'): L, P = ustairs(b, z, H, w=1.42, gap=0.2, land=yi+ys-9*0.27+0.27, nose="wood" if q == 0 else None); pts.append([(-x, ys-y, zz) for x, y, zz in P])
    b.rail((-hx, ys, RF), (-0.13, ys, RF))
    # roof, stair house
    parapet(b, -X, X, -Y, Y, RF-0.02, 0.75, mat="plaster_c", cap="white"); b.bx(-X-0.12, X+0.12, -Y-0.12, Y+0.12, RF-0.30, RF-0.02, "white", 0.03)
    HX = hx+0.2; y0, y1 = -Y+0.0, ys+1.2; zt = RF+2.55
    b.wall('x', -HX, HX, y1-0.1, 0.2, RF, zt, [DOOR(-0.75, 1.15, 2.15, "steel", "out", mat="paint_dark")], O, I, '+y', edges="lr"); b.wall('x', -HX, HX, y0+0.1, 0.2, RF, zt, [], O, I, '-y'); [b.wall('y', y0+0.2, y1-0.2, s*(HX-0.1), 0.2, RF, zt, [GAP(-4.4, 0.9, 0.7, 1.3)] if s < 0 else [], O, I, '-x' if s < 0 else '+x', edges="") for s in (-1, 1)]
    b.slab(-HX-0.2, HX+0.2, y0-0.1, y1+0.35, zt, zt+0.16, "concrete_dark", "white", "white", cell=2)
    with b.at(1.1, -4.2, zt+0.16): b.rod((0, 0, 0), (0, 0, 3.4), 0.035, "metal_worn", 6, cls="metal"); [b.rod((-0.5, 0, z), (0.5, 0, z), 0.012, "metal", 4) for z in (2.2, 2.6, 3.0)]; b.rod((0, 0, 3.4), (0, 0, 4.6), 0.010, "metal_dark", 4)
    with b.at(-1.0, -3.2, zt+0.16, 40, 28): b.rod((0, 0, 0), (0, 0, 0.6), 0.04, "metal_worn", 6); b.M = b.M @ T(0, 0, 0.65); f_dish(b, 0.55, "white", 14)
    for x, y in ((-5.2, 3.0), (4.6, -3.6), (5.4, 1.2)): roof_vent(b, x, y, RF)
    ac_box(b, 3.0, 3.6, RF+0.1, 160); ac_box(b, 4.2, 3.6, RF+0.1, 175)
    with b.at(-3.9, 4.95, RF, 0): bag_run(b, 1.9, [1, 1], bagL=0.62); b.cbx(-0.95, 0.95, -0.2, 0.2, 0, 0.38, "earth")
    # entrance: steps, columns, balcony over the door
    with b.face(0, Y, '+y'):
        b.apron(3.4, F, 1.75); b.slab(-1.9, 1.9, -0.05, 1.6, F2-0.24, F2-0.02, "concrete", "white", "white", cell=1.9); [b.lathe([(0.20, -0.3), (0.20, 0.22), (0.15, 0.30), (0.13, H-0.45), (0.19, H-0.30), (0.19, H-0.22)], (x, 1.35, 0), 'z', "white", 12) for x in (-1.6, 1.6)]; [b.crod((x, 1.35, -0.3), (x, 1.35, F2-0.2), 0.16, "concrete", 8) for x in (-1.6, 1.6)]
        for a, c in (((-1.85, 0.05), (-1.85, 1.55)), ((-1.85, 1.55), (1.85, 1.55)), ((1.85, 1.55), (1.85, 0.05))): b.rail((*a, F2-0.02), (*c, F2-0.02), mat="metal_dark", mid=2)
        f_bulkhead(b, -1.0, 0, 2.2); f_bulkhead(b, 1.0, 0, 2.2)
        for x in (-6.75, -1.95, 1.95, 6.75): b.box((0.42 if abs(x) > 6 else 0.36, 0.10, RF-0.35-F), (x, 0.03, (RF-0.35+F)/2), "white", 0.02)
        b.box((2*X+0.06, 0.08, 0.24), (0, 0.02, F2-0.10), "white", 0.015); stain(b, -5, 1.0, 1.1, 0.5); stain(b, 5, 1.0, 1.1, 0.5)
        with b.at(3.9, 0.0, 1.55): b.box((0.9, 0.05, 0.65), (0, 0.03, 0), "wood", 0.01); b.box((0.78, 0.012, 0.53), (0, 0.06, 0), "sandbag"); [b.box((0.15, 0.006, 0.21), (-0.25+0.24*i, 0.07, 0.06-0.05*(i % 2)), "white", rot=(0, 5*(i-1), 0)) for i in range(3)]
    for s, f in ((-1, '-x'), (1, '+x')):
        with b.face(s*X, 0, f): b.box((2*Y+0.06, 0.08, 0.24), (0, 0.02, F2-0.10), "white", 0.015); [b.box((0.42, 0.10, RF-0.35-F), (x, 0.03, (RF-0.35+F)/2), "white", 0.02) for x in (-5.75, 5.75)]; downpipe(b, -5.2, 0.02, RF-0.35); stain(b, 3.0, F2+0.9, 1.0, 0.7)
    with b.face(0, -Y, '-y'):
        b.box((2*X+0.06, 0.08, 0.24), (0, 0.02, F2-0.10), "white", 0.015); bricks_patch(b, 1.6, 1.3, 1.0, 0.6); downpipe(b, 2.3, 0.02, RF-0.35)
        with b.at(-5.3, 0, 0): b.apron(1.6, F, 0.8); f_bulkhead(b, 0, 0, 2.5)
    # ground floor -----------------------------------------------------------------------------
    b.seg = 0
    f_poster(b, -hx, 1.2, F+1.75, -90, 0.7, 0.9, "yellow", "boss"); f_cactus(b, 1.25, 5.3, F) ; f_tubelight(b, 0, 3.4, C, 0); f_clock(b, 0, yi, F+2.62, 180)
    with b.face(-1.2, 1.8, '+x', F): b.box((1.3, 0.36, 0.05), (0, 0, 0.45), "wood_light"); [b.box((0.06, 0.32, 0.43), (x, 0, 0.215), "wood") for x in (-0.5, 0.5)]; b.cbx(-0.65, 0.65, -0.18, 0.18, 0, 0.47, "wood")
    with b.at(-4.35, 3.3, F, 90):                                                         # ops room
        f_table(b, 2.4, 1.3, 0.76, "wood", "wood_dark"); b.mark("loot", 0.6, -0.3, 0.77)
        with b.at(0, 0, 0.762, 0, 90): f_mapwall(b, 1.9, 1.05, 4)
        f_mug(b, 1.05, 0.45, 0.76, "white"); b.box((0.35, 0.05, 0.012), (-0.6, 0.55, 0.77), "wood_light", rot=(0, 0, 20))
    with b.at(-4.2, 0.675, F+1.65): f_mapwall(b, 2.2, 1.2, 9)
    with b.face(-2.35, yi-0.33, '-y', F): f_filing(b, "paint_light", 3)
    f_tubelight(b, -4.2, 3.2, C, 90)
    with b.face(4.6, 4.3, '-y', F): f_desk(b, "wood"); f_monitor(b, 0.35, -0.15, 0.77, 10, pic="green"); f_papers(b, -0.25, 0.1, 0.77); f_mug(b, 0.0, -0.2, 0.77, "blue"); b.mark("loot", -0.5, 0.15, 0.77)
    with b.at(4.6, 3.6, F, 0): f_office_chair(b)
    with b.face(xi-0.3, 1.6, '-x', F): f_filing(b, "metal_worn", 4)
    with b.face(3.0, 0.675+0.24, '+y', F): f_shelf(b, 1.3, 0.42, 1.9, 4)
    f_poster(b, 5.0, 0.675, F+1.7, 0, kind="sun", bg="plaster_c"); f_tubelight(b, 4.2, 3.2, C, 90)
    with b.face(-4.3, -2.6, '+y', F): f_conference(b, 2.4, 1.1, 2); f_mug(b, 0.5, 0.2, 0.75); f_mug(b, -0.7, -0.2, 0.75, "red"); f_donut(b, 0, 0.1, 0.75)
    with b.at(-xi, -1.3, F+1.6, -90): f_mapwall(b, 1.2, 0.9, 12)
    f_tubelight(b, -4.2, -2.6, C)
    with b.face(xi-0.27, -2.2, '-x', F): f_shelf(b, 1.9, 0.46, 1.95, 4, loot=True)
    with b.face(xi-0.3, 0.12, '-x', F): f_locker(b, 2, "paint_dark", 0.40)
    for i, (x, y, z, r) in enumerate(((2.3, -4.9, 0, 5), (2.3, -4.9, 0.41, -8), (3.35, -5.1, 0, 90), (2.25, -3.9, 0, 90))):
        with b.at(x, y, F+z, r): f_crate(b, (0.9, 0.5, 0.4), "polymer_green" if i % 2 else "wood", rope=False, planks=2)
    b.mark("loot", 3.35, -5.1, F+0.42); f_tubelight(b, 4.4, -2.6, C)
    # first floor ------------------------------------------------------------------------------
    with b.face(-4.6, 3.55, '+y', F2): f_desk(b, "wood_dark", peds=(-1, 1), L=1.9, W=0.85); f_phone(b, 0.65, -0.1, 0.77, 180); f_desklamp(b, -0.75, -0.2, 0.77, 40); f_papers(b, 0.05, 0.15, 0.77, 2); f_duck(b, 0.35, -0.2, 0.77, 160, 1.4); b.mark("loot", -0.35, 0.2, 0.77)
    with b.at(-4.6, 4.32, F2, 180): f_office_chair(b, "leather")
    with b.face(-xi+0.5, 1.35, '+x', F2): f_safe(b); b.mark("loot", 0, 0, 0.78)
    with b.face(-3.4, 0.675+0.46, '+y', F2): f_sofa(b, 1.75, "leather", n=2)
    f_poster(b, -3.4, 0.675, F2+1.75, 0, 0.7, 0.9, "plaster_c", "boss"); f_cactus(b, -2.0, 5.3, F2); f_tubelight(b, -4.2, 3.2, RF-0.2, 90)
    with b.face(4.5, 0.675+0.40, '+y', F2):
        f_table(b, 2.2, 0.72, 0.76, "wood", "wood_dark")
        for x in (-0.75, -0.1, 0.55):
            with b.at(x, -0.08, 0.76): f_radio(b, whip=0)
        b.mark("loot", 0.95, 0.1, 0.76)
    with b.at(4.4, 1.95, F2, 180): f_chair(b)
    with b.at(3.6, 1.95, F2, 170): f_chair(b)
    with b.face(xi-0.38, 4.9, '-x', F2): f_rack(b, 1.9, seed=2)
    f_tubelight(b, 4.2, 3.2, RF-0.2, 90)
    for i, (x, y, r) in enumerate(((-xi+1.05, -0.05, 0), (-xi+1.05, -5.2, 0), (-hx-0.62, -4.5, 90))):
        with b.at(x, y, F2, r): f_bunk(b, "metal_worn", "white", "canvas", 1, lite=True)
    with b.face(-3.6, 0.525-0.24, '-y', F2): f_locker(b, 3, "plaster_c", 0.38)
    with b.at(4.3, -2.7, F2, 90): f_conference(b, 2.2, 1.0, 2); f_mug(b, 0.3, 0.2, 0.75); f_papers(b, -0.4, 0, 0.75)
    with b.at(xi, -1.0, F2+1.6, 90): f_mapwall(b, 1.4, 1.0, 21)
    f_tubelight(b, 4.3, -2.7, RF-0.2, 90); f_tubelight(b, -4.2, -2.6, RF-0.2); f_tubelight(b, 0, 3.0, RF-0.2, 0); f_extinguisher(b, hx, 0.4, F+0.7, 90); f_extinguisher(b, hx, 0.4, F2+0.7, 90)
    # walk graph -------------------------------------------------------------------------------
    o = b.nav(0, Y+1.9, 0, True); d = b.nav(0, yi+t/2, F); h1 = b.nav(0, 3.6, F); h2 = b.nav(0, -1.25, F); b.link(o, d, h1, h2)
    def room(z, h, x, y, *more): e = b.nav(math.copysign(hx+0.075, x), y, z); b.link(h, e); last = e; [ (lambda n_: (b.link(last_[0], n_), last_.__setitem__(0, n_)))(b.nav(mx, my, z)) for last_ in [[e]] for mx, my in more ]; return e
    def spur(z, *P): ids = [b.nav(x, y, z) for x, y in P]; b.link(*ids); near = min((i for i in range(len(b.nodes)-len(ids)) if abs(b.nodes[i][0].z-z) < 0.1), key=lambda i: (b.nodes[i][0]-V((*P[0], z))).length); b.link(near, ids[0])
    room(F, h1, -1, 3.6, (-2.5, 3.6), (-2.5, 1.5), (-5.6, 1.4)); spur(F, (-3.0, 5.05)); room(F, h1, 1, 3.6, (2.6, 3.4), (3.4, 2.3), (5.6, 2.6)); spur(F, (2.8, 5.1)); room(F, h2, -1, -1.25, (-2.4, -1.1), (-2.35, -4.6), (-6.1, -4.6))
    e = b.nav(hx+0.075, -1.25, F); r1 = b.nav(3.3, -1.25, F); r2 = b.nav(5.3, -4.4, F); r3 = b.nav(5.3, -yi-t/2, F); r4 = b.nav(5.3, -Y-1.5, 0, True); b.link(h2, e, r1, r2, r3, r4)
    p = pts[0]; s0 = b.nav(p[0][0], ys+0.55, F); s1 = b.nav(*p[1]); s2 = b.nav(*p[2]); s3 = b.nav(p[3][0], ys+0.6, F2); b.link(h2, s0, s1, s2, s3)
    u1 = b.nav(0, 3.6, F2); u2 = b.nav(0, -1.25, F2); b.link(s3, u2, u1); d3 = b.nav(0, yi+t/2, F2); bal = b.nav(0, Y+0.85, F2-0.02); b.link(u1, d3, bal)
    room(F2, u1, -1, 3.6, (-2.4, 3.4), (-2.9, 2.3), (-5.6, 2.35)); spur(F2, (-2.6, 5.05)); room(F2, u1, 1, 3.6, (2.6, 3.6), (5.0, 3.6)); room(F2, u2, -1, -1.25, (-2.9, -1.5), (-4.4, -2.6), (-3.7, -4.6)); room(F2, u2, 1, -1.25, (2.6, -1.2), (2.6, -4.6), (6.0, -4.7))
    p = pts[1]; s4 = b.nav(p[0][0], ys+0.55, F2); s5 = b.nav(*p[1]); s6 = b.nav(*p[2]); s7 = b.nav(p[3][0], ys+0.62, RF); b.link(u2, s4, s5, s6, s7); b.link(s3, s4)
    d4 = b.nav(-0.75, y1-0.1, RF); t1 = b.nav(-0.75, y1+1.2, RF); t2 = b.nav(-5.0, 1.0, RF); t3 = b.nav(-3.9, 3.9, RF); t4 = b.nav(0, 4.6, RF); t5 = b.nav(5.6, 4.6, RF) ; t6 = b.nav(5.8, -4.6, RF); t7 = b.nav(-5.0, -4.6, RF); t8 = b.nav(3.0, 1.0, RF); sm = b.nav(-0.75, ys+0.62, RF)
    b.link(s7, sm, d4, t1, t2, t3, t4, t1); b.link(t4, t5); b.link(t1, t8); b.link(t2, t7); b.link(t8, t6)
    for x, y, z, r in ((0.7, 4.4, F, 0), (-2.4, 2.4, F, 0), (3.6, 2.2, F, 0), (-2.4, -4.4, F, 0), (4.6, -1.0, F, 90), (0, 2.0, F2, 0), (-2.9, 2.6, F2, 0), (5.0, 2.9, F2, 0), (0.0, Y+0.9, F2-0.02, 0), (-3.9, 4.1, RF, 0), (5.6, 4.6, RF, -45), (5.8, -4.6, RF, -135), (-5.0, -4.6, RF, 135), (1.0, Y+2.1, 0, 0)): b.mark("pos", x, y, z, r)
    b.finish(required=["door_1"], budget=BIG+7000, ao_dist=1.2)

def comm_building():
    b = Build("comm_building"); F = 0.1; X = Y = 4.0; t = 0.3; xi = yi = 3.7; yp = 1.2; xp = -0.45; O, I, D, BS = "brick", "plaster", (1.2, "plaster_c"), (0.5, "concrete_dark")
    b.slab(-X-0.08, X+0.08, -Y-0.08, Y+0.08, FOUND, F, "concrete_dark", cell=2)
    b.wall('x', -X, X, yi+t/2, t, F, ZC, [DOOR(-2.1, 1.2, 2.2, "steel", "in", slot=True, mat="paint_dark")], O, I, '+y', dado=D, base=BS)
    b.wall('x', -X, X, -yi-t/2, t, F, ZC, [WIN(0.1, 2.6, 1.42, 2.25, bars=True, win=False, mull=2)], O, I, '-y', dado=D, base=BS)
    b.wall('y', -yi, yi, -xi-t/2, t, F, ZC, [WIN(-0.9, 1.2, bars=True), WIN(2.5, 0.9, 1.45, 2.1, bars=True, win=False)], O, I, '-x', dado=D, base=BS, edges="")
    b.wall('y', -yi, yi, xi+t/2, t, F, ZC, [WIN(-1.3, 1.2, bars=True), WIN(2.4, 0.9, 1.7, 2.25, bars=True, win=False, glass=False, frame="metal_worn", mull=0)], O, I, '+x', dado=D, base=BS, edges="")
    b.slab(-X, X, -Y, Y, ZC, ZC+0.25, "concrete_dark", "white", "concrete", cell=2); b.bx(-X-0.1, X+0.1, -Y-0.1, Y+0.1, ZC+0.02, ZC+0.27, "concrete", 0.03); parapet(b, -X, X, -Y, Y, ZC+0.25, 0.45, mat="brick", cap="concrete"); RF = ZC+0.25
    b.seg = 0
    b.wall('x', -xi, xi, yp, 0.15, F, ZC, [GAP(-2.1, 1.25, 2.25, trim="wood"), DOOR(2.5, 1.15, 2.2, "steel", "in", mat="paint_light")], I, I, '+y', dado=D, base=D, edges=""); b.wall('y', yp+0.075, yi, xp, 0.15, F, ZC, [], I, I, '+x', dado=D, base=D, edges="")
    # operations room
    b.seg = 1
    with b.face(0.1, -yi+0.45, '+y', F):
        f_console(b, 3.4, 2, 4); b.mark("terminal", 0, 0.45, 0.95, name="terminal"); f_mug(b, -1.25, 0.28, 0.77, "red"); f_papers(b, 0.35, 0.26, 0.77, 2); f_phone(b, 1.35, 0.22, 0.77, 180); f_donut(b, -0.9, 0.25, 0.77); f_duck(b, 0.95, -0.30, 1.27, 180, 1.3)
    b.seg = 0
    for x, r in ((-0.7, 170), (0.9, 195)):
        with b.at(x, -2.35, F, r): f_office_chair(b)
    with b.face(-xi+0.34, -2.75, '+x', F): f_table(b, 1.35, 0.6, 0.76, "wood", "wood_dark", n=2); b.mark("loot", -0.46, 0.05, 0.76)
    for i, y in enumerate((-3.19, -2.76)):
        with b.at(-xi+0.32, y, F+0.76, -90): f_radio(b, whip=0.9 if i == 0 else 0)
    with b.at(xi, -2.95, F+1.65, 90): f_mapwall(b, 1.0, 0.95, 7)
    with b.face(xi-0.24, 0.35, '-x', F): f_shelf(b, 1.2, 0.42, 1.9, 4, loot=True)
    with b.at(-0.55, 0.62, F, 0): f_cot(b)
    f_clock(b, -3.0, yp-0.075, F+2.5, 180); f_poster(b, 1.1, yp-0.075, F+1.7, 180, 0.45, 0.6, "yellow", "boss"); f_extinguisher(b, -1.15, yp-0.075, F+0.6, 180); f_tubelight(b, -1.6, -1.6, ZC); f_tubelight(b, 1.6, -1.6, ZC); f_cactus(b, 3.35, -0.75, F)
    # equipment room and hall
    for i in range(4):
        with b.face(0.03+0.66*i, yi-0.42, '-y', F): f_rack(b, 1.95, seed=i*3+1)
    for x in (0.4, 1.4): b.rod((x, 3.2, F+1.95), (x, 3.2, ZC), 0.03, "black", 5, cap=False)
    b.box((2.9, 0.22, 0.06), (1.1, 3.1, ZC-0.35), "metal_worn"); [b.rod((-0.3, 3.04+0.05*i, ZC-0.30), (2.5, 3.04+0.05*i, ZC-0.30), 0.02, ("black", "orange", "black")[i], 4) for i in range(3)]
    with b.face(xi-0.26, 1.75, '-x', F): b.box((0.8, 0.3, 0.5), (0, 0, 0.25), "metal_dark"); [b.box((0.1, 0.04, 0.06), (-0.25+0.16*i, 0.16, 0.36), "red" if i % 2 else "metal") for i in range(4)]; b.cbx(-0.4, 0.4, -0.15, 0.15, 0, 0.5, "metal"); b.mark("loot", 0, 0, 0.51)
    f_tubelight(b, 1.6, 2.2, ZC); f_tubelight(b, -2.1, 2.5, ZC, 90); f_fan(b, 3.44, 2.05, F+0.5, 60)
    with b.face(xp-0.075-0.25, 2.2, '-x', F): f_locker(b, 3, "paint_light", 0.38)
    f_poster(b, -xi, 1.75, F+1.65, -90, 0.4, 0.55, "plaster_b", "wanted")
    # outside
    b.seg = 1
    for x in (-X+0.2, X-0.2):
        for sy in (-1, 1): pilaster(b, x, sy*(Y+0.03), F-0.3, ZC, 0.44, 0.10, "concrete")
    for y in (-Y+0.2, Y-0.2):
        for sx in (-1, 1): b.box((0.10, 0.44, ZC-F+0.3), (sx*(X+0.03), y, (ZC+F-0.3)/2), "concrete", 0.02)
    with b.face(-2.1, Y, '+y'): b.apron(1.9, F, 1.0); b.box((1.9, 0.95, 0.10), (0, 0.45, 2.60), "concrete", 0.02, "concrete"); f_bulkhead(b, 0.85, 0, 2.0)
    with b.face(0, Y, '+y'):
        b.box((2.4, 0.06, 1.3), (1.5, 0.02, 1.55), "metal_worn", 0.01); [b.box((2.2, 0.06, 0.05), (1.5, 0.05, 1.0+0.12*i), "roof_metal", rot=(35, 0, 0)) for i in range(10)]
        b.box((0.55, 0.22, 0.75), (-0.55, 0.11, 1.35), "roof_metal", 0.015); b.poly([(-0.72, 0.226, 1.3), (-0.55, 0.226, 1.58), (-0.38, 0.226, 1.3)], "yellow"); b.poly([(-0.60, 0.228, 1.33), (-0.545, 0.228, 1.43), (-0.575, 0.228, 1.43), (-0.53, 0.228, 1.53), (-0.50, 0.228, 1.45), (-0.525, 0.228, 1.45)], "black", True); b.rod((-0.55, 0.1, 0.0), (-0.55, 0.1, 1.0), 0.03, "metal_dark", 6)
    with b.face(X, 0, '+x'): ac_box(b, -2.5, 0, 0.8); ac_box(b, -1.5, 0, 0.8); downpipe(b, 3.4, 0, ZC); stain(b, -2.0, 0.8, 1.2, 0.5)
    with b.face(-X, 0, '-x'): downpipe(b, 3.4, 0, ZC)
    with b.at(2.4, 2.4, RF):                                              # triangular roof mast
        P = [V((0.32*math.cos(a), 0.32*math.sin(a), 0)) for a in (0.5, 2.6, 4.7)]; up = V((0, 0, 1)); m = 9
        for i, p in enumerate(P):
            q = P[(i+1) % 3]; b.rod(p, p+up*6.3, 0.028, "metal_worn", 5, cls="metal")
            for j in range(m): b.rod(p+up*0.7*j, q+up*0.7*(j+1), 0.013, "metal_worn", 3, cap=False); b.rod(p+up*0.7*(j+1), q+up*0.7*(j+1), 0.013, "metal_worn", 3, cap=False)
        b.rod((0, 0, 6.2), (0, 0, 8.4), 0.03, "metal_dark", 5); b.ell((0.06, 0.06, 0.08), (0, 0, 8.45), "light_red", 8, 5)
        for z, r_, a in ((4.7, 0.62, 25), (3.2, 0.45, 140)):
            with b.at(0, 0, z, a): b.M = b.M @ T(0, 0.38, 0); f_dish(b, r_, "white", 14)
        b.rod((-0.2, 0, 7.3), (1.7, 0.4, 7.3), 0.018, "metal", 5); [b.rod((x, 0.2*(x+0.2)-0.35+0.02*i, 7.3), (x, 0.2*(x+0.2)+0.35-0.02*i, 7.3), 0.010, "metal", 4) for i, x in enumerate((0.1, 0.45, 0.8, 1.1, 1.4, 1.65))]
        b.box((0.8, 0.8, 0.12), (0, 0, 0.06), "concrete", 0.02, "concrete"); b.pipe([(0.1, -0.3, 3.0), (0.1, -0.35, 0.4), (0.0, -0.9, 0.1), (-0.6, -1.6, 0.06)], 0.03, "black", 5)
    ac_box(b, -2.4, -2.0, RF+0.1, 180); roof_vent(b, -2.5, 2.4, RF); roof_vent(b, 0.4, -2.6, RF)
    o = b.nav(-2.1, Y+1.7, 0, True); d1 = b.nav(-2.1, yi+t/2, F); h = b.nav(-2.1, 2.5, F); g = b.nav(-2.1, yp, F); m1 = b.nav(-2.1, -0.75, F); m2 = b.nav(0.1, -1.0, F); m3 = b.nav(2.5, -0.9, F); ds = b.nav(2.5, yp, F); s1 = b.nav(2.5, 2.15, F); s2 = b.nav(0.5, 2.1, F); b.link(o, d1, h, g, m1, m2, m3, ds, s1, s2)
    b.mark("pos", -2.3, 0.3, F, 0); b.mark("pos", 0.1, -1.45, F, 180); b.mark("pos", 2.3, -2.2, F, 45); b.mark("pos", 0.9, 2.05, F, -90); b.mark("pos", -2.4, 3.1, F, 0); b.mark("pos", -0.2, Y+1.6, 0, 0)
    b.finish(required=["door_1", "terminal"], pivots=["door_1", "door_2"], budget=13500, ao_dist=1.1)

def radio_mast():
    b = Build("radio_mast"); H = 36.0; w0, w1 = 2.2, 0.42; hw = lambda z: w0+(w1-w0)*z/H; n = 13; q = 0.93; ls = [q**i for i in range(n)]; zs = [0.35]
    for l in ls: zs.append(zs[-1]+l*(H-0.35)/sum(ls))
    C = lambda z: [V((sx*hw(z), sy*hw(z), z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    b.slab(-3.0, 3.0, -3.0, 3.0, FOUND, 0.06, "concrete_dark", cell=2)
    for i in range(n):
        A, B = C(zs[i]), C(zs[i+1]); m = "red" if i % 2 == 0 else "white"; f = 1-0.45*i/n
        for j in range(4):
            j2 = (j+1) % 4; b.rod(A[j], B[j], 0.088*f, m, 4, cap=False, cls="metal")
            b.rod(A[j], B[j2], 0.036*f, m, 3, cap=False, cls="metal" if i < 2 else None, cseg=3); b.rod(A[j2], B[j], 0.036*f, m, 3, cap=False, cls="metal" if i < 2 else None, cseg=3); b.rod(B[j], B[j2], 0.034*f, m, 3, cap=False)
            if i < 3: b.box((0.20*f, 0.20*f, 0.03), B[j], "metal_worn")
    for p in C(0): b.box((0.95, 0.95, 1.5), (p.x, p.y, -0.40), "concrete", 0.04, "concrete"); b.box((0.42, 0.42, 0.05), (p.x, p.y, 0.375), "metal_worn"); [b.cyl(0.025, 0.08, (p.x+sx*0.15, p.y+sy*0.15, 0.42), "metal_dark", 5) for sx in (-1, 1) for sy in (-1, 1)]
    for x in (-0.18, 0.18): b.rod((x, 0, 0.1), (x, 0, H-0.6), 0.022, "metal_worn", 4, cap=False)
    for i in range(int((H-1)/0.62)): b.rod((-0.18, 0, 0.4+0.62*i), (0.18, 0, 0.4+0.62*i), 0.014, "metal_worn", 3, cap=False)
    b.cbx(-0.22, 0.22, -0.05, 0.05, 0, 12, "metal")
    for i, x in enumerate((0.30, 0.36, 0.42)): b.rod((x*0.9, 0.06, 0.4), (x*0.9, 0.06, 14+7*i), 0.024, "black", 4, cap=False)
    for z in (zs[5], zs[9]):                                                 # work platforms
        h = hw(z)+0.45; b.box((2*h, 2*h, 0.05), (0, 0, z), "metal_worn")
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)): b.rod((sx*h, sy*h, z), (sx*h, sy*h, z+1.0), 0.025, "yellow", 4, cap=False); [b.rod((sx*h, sy*h, z+zz), (-sy*h, sx*h, z+zz), 0.022, "yellow", 4, cap=False) for zz in (0.55, 1.0)]
    for z, r_, a, col in ((zs[3]-0.6, 0.85, 20, "white"), (zs[6]+0.5, 0.70, 200, "white"), (zs[6]+0.7, 0.60, 110, "paint_light"), (zs[8]-0.4, 0.60, -60, "white"), (zs[10], 0.45, 35, "white")):
        with b.at(0, 0, z, a): h = hw(z)*1.12; b.beam((0, h*0.6, 0), (0, h+0.12, 0), 0.10, 0.10, "metal_dark"); b.M = b.M @ T(0, h+0.10, 0); f_dish(b, r_, col, 14)
    for i in range(3):
        with b.at(0, 0, H-2.0, 30+120*i): b.box((0.34, 0.12, 1.9), (0, 0.85, 0), "white", 0.02); [b.beam((0, 0.3, z), (0, 0.8, z), 0.05, 0.05, "metal_dark") for z in (-0.6, 0.6)]
    for i, m in enumerate(("red", "white", "red", "white")): b.rod((0, 0, H-0.6+2.4*i), (0, 0, H-0.6+2.4*(i+1)), 0.085-0.014*i, m, 7, cap=False)
    b.crod((0, 0, H-0.6), (0, 0, 45), 0.07, "metal", 4)
    for z, a in ((38, 0), (40, 90), (42, 0)):
        with b.at(0, 0, z, a): b.pipe([(0.1, 0, -0.4), (0.55, 0, -0.45), (0.62, 0, 0), (0.55, 0, 0.45), (0.1, 0, 0.4)], 0.014, "metal", 4)
    P = [(0, 0, 45.0-0.05)]+[(s*(hw(z)+0.08), s*(hw(z)+0.08), z+0.1) for z in (zs[4], zs[9]) for s in (-1, 1)]
    for p in P: b.cyl(0.07, 0.06, p, "metal_dark", 7); b.lathe([(0.065, 0), (0.07, 0.10), (0.04, 0.17), (0, 0.18)], (p[0], p[1], p[2]+0.03), 'z', "light_red", 8)
    with b.face(0, 2.62, '+y', 0.06):                                       # feeder cabinet
        b.box((1.3, 0.62, 1.65), (0, 0, 0.92), "roof_metal", 0.02, "metal"); b.box((1.36, 0.70, 0.10), (0, 0, 0.06), "concrete", 0.01); b.box((1.40, 0.74, 0.05), (0, 0, 1.77), "roof_metal", 0.015)
        for x in (-0.32, 0.32): b.box((0.60, 0.02, 1.45), (x, 0.315, 0.92), "roof_metal", 0.006); [b.box((0.40, 0.03, 0.022), (x, 0.32, 0.35+0.06*i), "metal_dark") for i in range(4)]; b.box((0.03, 0.04, 0.14), (x*0.22, 0.335, 0.95), "metal")
        b.poly([(-0.47, 0.3265, 1.30), (-0.32, 0.3265, 1.55), (-0.17, 0.3265, 1.30)], "yellow", True); b.poly([(-0.36, 0.328, 1.325), (-0.315, 0.328, 1.41), (-0.34, 0.328, 1.41), (-0.30, 0.328, 1.50), (-0.275, 0.328, 1.43), (-0.295, 0.328, 1.43)], "black", True)
        b.pipe([(0.3, -0.31, 1.5), (0.3, -0.8, 1.6), (0.3, -2.2, 1.6), (0.3, -2.55, 1.2), (0.3, -2.56, 0.6)], 0.035, "black", 5)
    b.finish(budget=6000, ao_dist=1.0, verify_nav=False)

def control_tower():
    b = Build("control_tower"); F = 0.1; cy = -1.2; c = 1.15; ring = 1.2; t = 0.3; i_ = c+ring; o = i_+t; Z = 12.0; O, I, D, BS = "plaster", "plaster", (1.2, "green"), (0.6, "concrete_dark"); H = 3.3; yw = cy+i_+t/2
    b.slab(-4.08, 4.08, 1.0, 4.08, FOUND, F, "concrete_dark", cell=2); b.slab(-o-0.08, o+0.08, cy-o-0.08, 1.0, FOUND, F, "concrete_dark", cell=2)
    # annex
    b.wall('x', -4, 4, 3.85, t, F, H, [WIN(-2.4, 1.3), DOOR(0, 1.3, 2.2, "steel", "in", mat="paint_dark"), WIN(2.4, 1.3)], O, I, '+y', dado=D, base=BS)
    for s in (-1, 1):
        b.wall('y', yw-t/2, 3.7, s*3.85, t, F, H, [WIN(2.55, 1.0, win=False)], O, I, '+x' if s > 0 else '-x', dado=D, base=BS, edges=""); b.wall('x', min(s*4, s*o), max(s*4, s*o), yw, t, F, H, [], I, O, '+y', dado=None, base=D, edges="")
        with b.face(0, yw-t/2, '-y'): b.bx(min(s*o, s*4), max(s*o, s*4), -0.001, 0.02, F, F+0.6, "concrete_dark")
    b.slab(-4, 4, yw+t/2, 4, H, H+0.22, "concrete_dark", "white", "white", cell=2); [b.slab(min(s*o, s*4), max(s*o, s*4), yw-t/2, yw+t/2, H, H+0.22, "concrete_dark", "white", "white") for s in (-1, 1)]
    for a, c_, d, e in ((-4, 4, 3.8, 4.0), (-4, -3.8, yw-t/2, 3.8), (3.8, 4, yw-t/2, 3.8), (-3.8, -o, yw-t/2, yw+0.05), (o, 3.8, yw-t/2, yw+0.05)): b.bx(a, c_, d, e, H+0.22, H+0.62, "plaster", 0, "concrete"); b.bx(a-0.04, c_+0.04, d-0.04, e+0.04, H+0.62, H+0.69, "white", 0.015)
    # shaft
    b.slab(-i_, i_, -0.0+cy-i_, cy+i_, F-0.02, F+0.001, "concrete_dark", cell=2.4)
    slit = lambda a, z: WIN(a, 0.9, z, z+1.25, win=False, frame="metal_worn", mull=0, trans=1)
    for ax, cc, ot, ops in (('x', cy+i_+t/2, '+y', [GAP(1.75, 1.12, 2.25), slit(-0.4, 5.2), slit(-0.4, 8.6)]), ('x', cy-i_-t/2, '-y', [slit(0, 3.2), slit(0, 6.6), slit(0, 9.6)]), ('y', -i_-t/2, '-x', [slit(cy, 2.4), slit(cy, 8.4)]), ('y', i_+t/2, '+x', [slit(cy, 4.0), slit(cy, 7.4)])):
        e = o if ax == 'x' else i_; q = 0 if ax == 'x' else cy
        b.wall(ax, q-e, q+e, cc, t, F, Z-0.25, ops, O, I, ot, base=BS, dado=D, cell=2.4, edges="" if ax == 'y' else "lr")
    b.panel('xzy', (-c, c), (F, Z-0.25), (cy-c, cy+c), m0="plaster", ms="plaster", cell=2.3, cls="concrete", edges="lr")
    for sx in (-1, 1):
        for sy in (-1, 1): b.bx(sx*o-0.12, sx*o+0.12, cy+sy*o-0.12, cy+sy*o+0.12, F-0.4, Z-0.3, "concrete", 0.02)
    for z in (H+0.75, 7.6): [b.box((2*o-0.26, 0.05, 0.22), (0, cy+sy*(o+0.02), z), "white") for sy in (-1, 1)]+[b.box((0.05, 2*o-0.26, 0.22), (sx*(o+0.02), cy, z), "white") for sx in (-1, 1)]
    with b.at(0, cy, 0): L = b.winding(c, ring, F, Z, 7, 3, mat="concrete", nose="yellow")
    b.seg = 1
    with b.at(0, cy, Z):                                                       # everything of the cab in a frame centred on the shaft
        q = 3.35; tw = 0.15; Q = 4.2; hs = [(-i_, c, -i_, -c), (-i_, -c, -c, -0.2)]; zt = 2.65
        b.slab(-Q, Q, -Q, Q, -0.25, 0, "concrete_dark", "concrete", "concrete", holes=hs, cell=1.9)
        for a, c_, d, e in ((-Q-0.05, Q+0.05, Q-0.1, Q+0.05), (-Q-0.05, Q+0.05, -Q-0.05, -Q+0.1), (Q-0.1, Q+0.05, -Q+0.1, Q-0.1), (-Q-0.05, -Q+0.1, -Q+0.1, Q-0.1)): b.bx(a, c_, d, e, -0.36, 0.02, "white", 0.03)
        for u in (-1.8, 0, 1.8):
            for d in FACE:
                with b.face(0, 0, d): b.extr([(o-0.02, -1.15), (Q-0.12, -0.30), (o-0.02, -0.30)], 'x', u-0.11, u+0.11, "concrete")
        pane = lambda a, w=1.92, win=True: WIN(a, w, 0.95, 2.35, mull=0, trans=0, frame="metal_worn", sill=None, win=win, wd=0.43)
        for ax, cc, ot, ops in (('x', q-tw/2, '+y', [pane(-2.12, win=False), pane(0, win=False), pane(2.12, win=False)]), ('x', -q+tw/2, '-y', [pane(-2.12), pane(0), pane(2.12)]), ('y', -q+tw/2, '-x', [pane(-2.12), pane(0), pane(2.12)]), ('y', q-tw/2, '+x', [pane(-2.12), pane(0), DOOR(2.1, 1.15, 2.2, "wood", "out", mat="paint_light", glass=True)])):
            e = q if ax == 'x' else q-tw; b.wall(ax, -e, e, cc, tw, 0, zt, ops, "roof_metal", "wood_light", ot, "sheet", cell=2.0, edges="lr" if ax == 'x' else "", ms="metal_worn")
        r = q+0.55; b.slab(-r, r, -r, r, zt, zt+0.22, "concrete_dark", "white", "white", cell=2.0, cls="concrete"); [b.box((2*r+0.1, 0.10, 0.34), (0, sy*r, zt+0.13), "red", 0.02) for sy in (-1, 1)]; [b.box((0.10, 2*r-0.1, 0.34), (sx*r, 0, zt+0.13), "red", 0.02) for sx in (-1, 1)]
        for a, d in (((-Q+0.04, Q-0.04), (Q-0.04, Q-0.04)), ((Q-0.04, Q-0.04), (Q-0.04, -Q+0.04)), ((Q-0.04, -Q+0.04), (-Q+0.04, -Q+0.04)), ((-Q+0.04, -Q+0.04), (-Q+0.04, Q-0.04))): b.rail((*a, 0), (*d, 0), 1.0, "yellow", 0.02, 1, post=1.4, ends=(1, 0))
        for a, d, e in (((-c, -c), (c, -c), (1, 1)), ((-c, -c), (-c, -0.2), (0, 1)), ((-c, -0.2), (-i_, -0.2), (0, 1)), ((-i_, -0.2), (-i_, -i_), (0, 1)), ((-i_, -i_), (c, -i_), (0, 1))): b.rail((*a, 0), (*d, 0), 0.98, "metal_worn", 0.02, 1, post=1.2, ends=e)
        # consoles, chairs, bits
        with b.face(-0.2, q-tw-0.47, '-y', 0): f_console(b, 4.0, 5, 5, top=1.02, body="paint_light"); f_mug(b, -1.4, 0.3, 0.77, "blue"); f_phone(b, 0.6, 0.25, 0.77, 180); f_papers(b, -0.4, 0.25, 0.77, 3); f_binders(b, 1.45, 0.28, 0.77, 4, 0.26); f_duck(b, 1.0, -0.33, 1.07, 180, 1.3); b.mark("loot", 1.75, 0.2, 0.77); f_mug(b, 1.2, 0.33, 0.77, "white")
        b.seg = 0
        for x, rz in ((-1.2, 10), (0.7, -14)):
            with b.at(x, 1.74, 0, rz): f_office_chair(b, "red")
        with b.at(-0.1, 0.1, 0): f_table(b, 1.5, 0.8, 0.76, "wood_light", "metal_dark", n=2)
        with b.at(-0.5, 0.1, 0.76, 0): f_radio(b, whip=0)
        with b.at(0.25, 0.12, 0.765, 0, 90): f_mapwall(b, 0.7, 0.5, 11)
        f_tubelight(b, -1.6, 0.6, zt); f_tubelight(b, 1.6, 0.6, zt); b.box((0.5, 0.42, 0.9), (-2.9, 2.95, 0.45), "metal_worn", 0, "metal"); f_cactus(b, -3.0, 3.0, 0.9); f_fan(b, -2.8, 2.9, 0.9, 200)
        b.seg = 1
        # roof: beacon, whips, small lattice, cooling unit
        zr = zt+0.22; ac_box(b, -1.8, -1.2, zr+0.08, 200); b.box((0.5, 0.5, 0.3), (0, 0, zr+0.15), "metal_worn", 0.02); b.cyl(0.05, 1.0, (0, 0, zr+0.8), "metal_dark", 8); b.box((0.34, 0.34, 0.10), (0, 0, zr+1.32), "metal_dark", 0.02); b.lathe([(0.13, 0), (0.14, 0.20), (0.09, 0.28), (0, 0.30)], (0, 0, zr+1.37), 'z', "light_red", 12)
        for x, y, h in ((r-0.35, r-0.35, 3.2), (-r+0.35, r-0.35, 2.6), (-r+0.35, -r+0.35, 3.6)): b.cyl(0.05, 0.3, (x, y, zr+0.15), "metal_dark", 7); b.rod((x, y, zr+0.3), (x, y, zr+h), 0.018, "metal_dark", 4, r2=0.006)
        with b.at(r-0.7, -r+0.7, zr):
            P = [V((0.2*math.cos(a), 0.2*math.sin(a), 0)) for a in (0.5, 2.6, 4.7)]; up = V((0, 0, 1))
            for i, p in enumerate(P): n = P[(i+1) % 3]; b.rod(p, p+up*2.8, 0.02, "red", 4); [b.rod(p+up*0.56*j, n+up*0.56*(j+1), 0.010, "white", 3, cap=False) for j in range(5)]
            b.box((1.5, 0.16, 0.22), (0, 0, 2.95), "white", 0.03); b.cyl(0.06, 0.25, (0, 0, 2.8), "metal_dark", 8)
        for sx, sy, a in ((1, 1, -45), (-1, -1, 135)): b.box((0.12, 0.12, 0.5), (sx*(Q-0.1), sy*(Q-0.1), 1.0), "metal_dark"); f_flood(b, sx*(Q-0.1), sy*(Q-0.1), 1.24, a, -34, 1.1)
        # upper part of the walk graph
        ids = [b.nav(x, y, z-Z) for x, y, z in L]; b.link(*ids)
        top = ids[-1]; a1 = b.nav(1.95, -0.3, 0); a2 = b.nav(1.95, 1.05, 0); a3 = b.nav(-0.1, 0.95, 0); a4 = b.nav(-2.3, 0.95, 0); a5 = b.nav(1.15, -0.5, 0); b.link(top, a1, a2, a3, a4); b.link(a1, a5)
        f1 = b.nav(2.45, 2.1, 0); f2 = b.nav(q-tw/2, 2.1, 0); m = 3.77; g = [b.nav(x, y, 0) for x, y in ((m, 2.1), (m, m), (0, m), (-m, m), (-m, 0), (-m, -m), (0, -m), (m, -m), (m, 0))]; b.link(a2, f1, f2, g[0]); b.link(*g, g[0])
        lo = b.nav(2.78, -1.75, 0); b.link(top, lo); lb = b.nav(2.78, -2.8, 0); b.link(lo, lb); la = b.nav(0, -2.78, 0); b.link(lb, la); lc = b.nav(-2.78, -2.78, 0); b.link(la, lc); ld = b.nav(-2.78, 0.6, 0); b.link(lc, ld, a4)
        for x, y, r_ in ((-0.4, 1.35, 0), (2.3, 0.6, -90), (-2.5, 0.75, 90), (m, m, -45), (-m, m, 45), (-m, -m, 135), (m, -m, -135)): b.mark("pos", x, y, 0, r_)
    # annex furniture and front
    b.seg = 0
    with b.face(-3.7+0.38, 2.35, '+x', F): f_desk(b, "wood", peds=(1,)); f_phone(b, 0.45, -0.1, 0.77, 180, "black"); f_papers(b, -0.1, 0.1, 0.77); f_mug(b, -0.5, 0, 0.77, "yellow"); b.mark("loot", -0.35, 0.2, 0.77)
    with b.at(-2.5, 2.4, F, 90): f_chair(b)
    with b.face(3.7-0.24, 2.05, '-x', F): f_locker(b, 3, "paint_light", 0.38)
    with b.at(-3.7, 1.85, F+1.65, -90): f_mapwall(b, 0.7, 0.8, 5)
    f_poster(b, -0.6, yw+t/2, F+1.7, 0, 0.5, 0.66, "yellow", "sun"); f_clock(b, 0.35, yw+t/2, F+2.45, 0); f_tubelight(b, -1.8, 2.6, H); f_tubelight(b, 1.8, 2.6, H); f_extinguisher(b, 0.9, yw+t/2, F+0.6, 0); b.mark("loot", 3.2, 3.35, F)
    b.seg = 1
    with b.face(0, 4, '+y'):
        b.apron(2.0, F, 1.0); b.box((2.3, 1.0, 0.12), (0, 0.48, 2.62), "concrete", 0.02, "concrete"); b.box((2.34, 0.03, 0.09), (0, 0.985, 2.62), "red"); f_bulkhead(b, 0.95, 0, 2.05); stain(b, -2.4, 1.0, 1.2, 0.5); stain(b, 2.4, 1.0, 1.2, 0.5)
        for x in (-3.8, 3.8): b.box((0.42, 0.10, H-F+0.5), (x, 0.03, (H+F-0.1)/2), "white", 0.02)
    with b.face(-o, cy, '-x'): downpipe(b, 2.2, 0, Z-0.4); stain(b, 0, 10.5, 0.9, 1.4)
    with b.face(o, cy, '+x'): stain(b, 0, 7.5, 0.9, 1.2); bricks_patch(b, 1.4, 5.0, 1.0, 0.7)
    with b.face(0, cy-o, '-y'): bricks_patch(b, 1.6, 2.0, 1.1, 0.7); crack(b, [(-1.8, 1.0), (-1.6, 1.7), (-1.8, 2.4), (-1.55, 3.1)])
    n0 = b.nav(0, 5.6, 0, True); n1 = b.nav(0, 3.85, F); n2 = b.nav(0, 2.6, F); n3 = b.nav(1.75, 2.55, F); n4 = b.nav(1.75, yw, F); n5 = b.nav(-1.65, 3.05, F); b.link(n0, n1, n2, n3, n4, ids[0]); b.link(n2, n5)
    b.mark("pos", 0.9, 3.2, F, 0); b.mark("pos", -1.0, 5.3, 0, 0)
    b.finish(required=["door_1", "door_2"], pivots=["door_1", "door_2"], budget=BIG+2500, ao_dist=1.2)

# ---------------------------------------------------------------------------------------------- arches
def ell_arch(A, H, n, p=2.0):
    """Points of a (super-)elliptic arch from x = -A over the top to +A."""
    out = []
    for i in range(n+1): a = math.pi*(1-i/n); c, s = math.cos(a), math.sin(a); out.append((A*math.copysign(abs(c)**(2/p), c), H*max(0.0, s)**(2/p)))
    return out
def arch_top(P):
    def f(x):
        for (x0, z0), (x1, z1) in zip(P, P[1:]):
            if x0-1e-6 <= x <= x1+1e-6: return z0+(z1-z0)*(x-x0)/max(1e-9, x1-x0)
        return 0.0
    return f
def arch_normals(P):
    N = []
    for i in range(len(P)): a, c = P[max(0, i-1)], P[min(len(P)-1, i+1)]; d = V((c[0]-a[0], c[1]-a[1])).normalized(); N.append((-d.y, d.x))
    return N
def arch_rib(b, P, y, w, d0, d1, mat, cls=None, inner=False, stripes=None):
    """Rectangular rib following arch P at y +- w/2, from offset d0 to d1 along the outward normal (d1 is the visible outer side,
    inner=True shows the d0 side as well)."""
    N = arch_normals(P); q = [(x+n[0]*d0, z+n[1]*d0) for (x, z), n in zip(P, N)]; r = [(x+n[0]*d1, z+n[1]*d1) for (x, z), n in zip(P, N)]; Q = []; y0, y1 = y-w/2, y+w/2
    for i in range(len(P)-1):
        n = ((N[i][0]+N[i+1][0])/2, 0, (N[i][1]+N[i+1][1])/2); m = stripes(i) if stripes else mat
        Q += [([(q[i][0], y1, q[i][1]), (q[i+1][0], y1, q[i+1][1]), (r[i+1][0], y1, r[i+1][1]), (r[i][0], y1, r[i][1])], (0, 1, 0), m), ([(q[i][0], y0, q[i][1]), (q[i+1][0], y0, q[i+1][1]), (r[i+1][0], y0, r[i+1][1]), (r[i][0], y0, r[i][1])], (0, -1, 0), m)]
        if inner or d1 > 0: Q.append(([(r[i][0], y0, r[i][1]), (r[i+1][0], y0, r[i+1][1]), (r[i+1][0], y1, r[i+1][1]), (r[i][0], y1, r[i][1])], n, m))
        if inner or d1 <= 0: Q.append(([(q[i][0], y0, q[i][1]), (q[i+1][0], y0, q[i+1][1]), (q[i+1][0], y1, q[i+1][1]), (q[i][0], y1, q[i][1])], (-n[0], 0, -n[2]), m))
    b.faces(Q, mat, cls, sm=40)
def arch_solid(b, P, t, y0, y1, cls):
    """Collision shell of an arch: one convex prism per segment, thickness t inwards."""
    N = arch_normals(P)
    for i in range(len(P)-1): b.cextr([P[i], P[i+1], (P[i+1][0]-N[i+1][0]*t, P[i+1][1]-N[i+1][1]*t), (P[i][0]-N[i][0]*t, P[i][1]-N[i][1]*t)], 'y', y0, y1, cls)
def hang_lamp(b, x, y, z, drop=0.8, s=1.0):
    """Enamel shade on a cord, light straight down."""
    b.rod((x, y, z), (x, y, z-drop), 0.012, "black", 4, cap=False); b.lathe([(0.05*s, 0.16*s), (0.09*s, 0.10*s), (0.30*s, 0.0), (0.31*s, -0.03*s), (0.27*s, 0.0), (0.05*s, 0.08*s)], (x, y, z-drop), 'z', "green", 12, True); b.ell((0.08*s, 0.08*s, 0.09*s), (x, y, z-drop+0.02*s), "light_white", 8, 5); b.mark("lamp", x, y, z-drop-0.08*s, rx=-90)

def hangar():
    b = Build("hangar"); A, H, Y = 12.7, 8.7, 12.0; n = 20; P = ell_arch(A, H, n, 2.15); Pi = ell_arch(A-0.12, H-0.12, n, 2.15); Z0 = 0.05; F = Z0
    b.slab(-13, 13, -Y, Y, FOUND, F, "concrete", side="concrete_dark", cell=3.0); b.extr([(Y-0.02, -1.0), (Y-0.02, F), (Y+0.3, F), (Y+1.5, -0.45), (Y+1.5, -1.0)], 'x', -11.8, 11.8, "concrete_dark", "concrete")
    ev = lambda Q, u: (lambda i, f: (Q[i][0]+(Q[i+1][0]-Q[i][0])*f, Q[i][1]+(Q[i+1][1]-Q[i][1])*f))(min(n-1, int(u*n+1e-6)), u*n-min(n-1, int(u*n+1e-6)))
    rusty = lambda u, v: "rust" if b.rnd.random() < 0.035 else "roof_metal"
    b.surf(lambda u, v: (ev(P, u)[0], -Y+2*Y*v, ev(P, u)[1]), n, 9, rusty, both=False, sm=40); b.surf(lambda u, v: (ev(Pi, 1-u)[0], -Y+2*Y*v, ev(Pi, 1-u)[1]), n, 9, "paint_light", both=False, sm=40); arch_solid(b, ell_arch(A, H, 14, 2.15), 0.14, -Y, Y, "sheet")
    for i in range(25): arch_rib(b, P, -Y+0.12+(2*Y-0.24)*i/24, 0.16, -0.02, 0.075, "roof_metal")
    for y in (-11.6, -7.7, -3.85, 0, 3.85, 7.7): arch_rib(b, Pi, y, 0.14, -0.26, 0.0, "roof_slate"); arch_rib(b, ell_arch(A-0.38, H-0.38, n, 2.15), y, 0.30, -0.03, 0.0, "roof_slate")
    for i in (3, 5, 7, 9, 11, 13, 15, 17):
        (x, z), nn = Pi[i], arch_normals(Pi)[i]; b.beam((x-nn[0]*0.10, -Y+0.1, z-nn[1]*0.10), (x-nn[0]*0.10, Y-0.3, z-nn[1]*0.10), 0.07, 0.14, "roof_slate", up=(nn[0], 0, nn[1]))
    arch_rib(b, P, Y-0.10, 0.45, -0.30, 0.16, "metal_worn", inner=True, stripes=lambda i: ("yellow" if i % 2 else "black") if i < 4 or i > n-5 else "metal_worn")
    # rear wall with personnel door and a window band
    xd = 5.2; f = arch_top(Pi); hd = (xd-0.65, xd+0.65, F, F+2.25); ws = [(x-0.85, x+0.85, 3.3, 4.4) for x in (-6.6, -4.4, -2.2, 0, 2.2, 4.4, 6.6)]
    b.clip_wall(-Y+0.02, -Y+0.17, [q[0] for q in Pi], [F, 2.3, 6.2], f, [hd]+ws, "roof_metal", "paint_light", "metal_worn", "sheet")
    for i in range(33):
        x = -12.0+0.75*i
        if abs(x) < 12.2 and not hd[0]-0.1 < x < hd[1]+0.1:
            top = f(x); segs_ = [(F, min(top, 3.25)), (4.45, top)] if abs(x) < 7.6 else [(F, top)]
            for z0, z1 in segs_:
                if z1-z0 > 0.4: b.box((0.10, 0.05, z1-z0), (x, -Y+0.0, (z0+z1)/2), "roof_metal")
    with b.face(xd, -Y+0.095, '-y', F): b.door(1.2, 2.2, 0.15, "steel", "out", mat="paint_dark", name="door_1"); b.apron(1.6, 0.0, 0.8); f_bulkhead(b, 0, 0.075, 2.6)
    for x0, x1, z0, z1 in ws:
        with b.face((x0+x1)/2, -Y+0.095, '-y', 0): b.window(1.7, 3.3, 4.4, 0.15, "metal_worn", 3, 1, win=False, sill=None)
    # stacked door leaves on both sides of the mouth
    for s in (-1, 1):
        for i in range(3):
            y = Y-0.55-0.22*i; x0, x1 = 9.15+0.25*i, 11.25+0.12*i; h = min(f(x1)-0.35, 4.7); b.bx(*sorted((s*x0, s*x1)), y-0.06, y+0.06, F+0.02, h, "roof_metal", 0.01)
            for x in (x0+0.06, x1-0.06): b.bx(*sorted((s*x-0.05, s*x+0.05)), y-0.085, y+0.085, F+0.02, h, "metal_worn", 0.008)
            for z in (0.12, 1.6, 3.0, h-0.06): b.bx(*sorted((s*x0, s*x1)), y-0.08, y+0.08, z-0.05, z+0.05, "metal_worn")
            if i == 0:
                with b.at(0, y+0.062, 0): b.stripes(*sorted((s*(x0+0.14), s*(x1-0.14))), 0.3, 0.95, 0, pitch=0.5)
        b.cbx(*sorted((s*9.15, s*11.4)), Y-1.1, Y-0.45, F, 4.6, "sheet")
    b.bx(-11.4, 11.4, Y-1.12, Y-0.42, F, F+0.012, "metal_dark")
    # floor paint
    pl = lambda pts, m, z=F+0.004: b.poly([(x, y, z) for x, y in pts], m)
    pl([(-0.09, -9.5), (0.09, -9.5), (0.09, Y-1.2), (-0.09, Y-1.2)], "yellow"); pl([(-1.6, -9.6), (1.6, -9.6), (1.6, -9.4), (-1.6, -9.4)], "yellow", F+0.006)
    for s in (-1, 1):
        x = s*8.9; pl(sorted([(x-0.06, -10.6), (x+0.06, -10.6)])+[(x+0.06, Y-1.4), (x-0.06, Y-1.4)], "red")
        for i in range(5): pl([(s*4.2-0.5+0.2*i*0, -7+3.2*i), (s*4.2+0.5, -7+3.2*i), (s*4.2+0.5, -6.88+3.2*i), (s*4.2-0.5, -6.88+3.2*i)], "white")
    for x, y, r in ((1.2, 2.5, 0.8), (-0.7, -3.2, 0.55), (0.4, 6.0, 0.4)): pl([(x+r*b.rnd.uniform(.6, 1.1)*math.cos(2*math.pi*i/11), y+r*b.rnd.uniform(.6, 1.1)*math.sin(2*math.pi*i/11)) for i in range(11)], "concrete_dark", F+0.003)
    for y in (-7.7, 0, 7.7):
        for x in (-5.0, 5.0): hang_lamp(b, x, y, f(x)-0.35, 0.9, 1.5)
    # workshop clutter along the sides
    b.seg = 0
    with b.face(-10.9, -6.3, '+x', F):
        f_table(b, 2.6, 0.8, 0.86, "wood_light", "metal_dark", n=2); b.box((0.12, 0.2, 0.13), (0.9, 0.1, 0.93), "metal_dark"); b.rod((0.9, 0.28, 0.98), (0.9, 0.02, 0.98), 0.016, "metal", 5); b.box((0.42, 0.2, 0.18), (-0.7, 0, 0.95), "red"); b.box((0.03, 0.03, 0.10), (-0.7, 0, 1.07), "metal_dark"); b.rod((0.0, 0.12, 0.875), (0.35, 0.2, 0.875), 0.014, "chrome", 5); b.mark("loot", 0.1, -0.14, 0.87)
        b.box((2.6, 0.03, 0.9), (0, -0.42, 1.55), "wood"); [b.box((0.03, 0.03, 0.30+0.05*(i % 3)), (-1.1+0.2*i, -0.39, 1.6), ("chrome", "metal", "red", "metal_dark")[i % 4]) for i in range(11)]
    with b.face(-11.0, -2.6, '+x', F): f_shelf(b, 2.2, 0.5, 2.0, 4, loot=True)
    with b.face(-11.0, 0.6, '+x', F): f_locker(b, 4, "red", 0.42)
    with b.at(-10.4, 3.2, F, 65): f_toolcart(b, "blue")
    for x, y, m in ((-11.0, 5.2, "blue"), (-10.35, 5.35, "red"), (-10.8, 5.9, "metal_worn")):
        with b.at(x, y, F, b.rnd.uniform(0, 90)): f_barrel(b, m, seg=12)
    for i in range(4): f_tyre(b, 0.44, 0.26, 0.24, loc=(10.8+0.03*(i % 2), 5.4, F+0.13+0.26*i), seg=14)
    for i in range(2): f_tyre(b, 0.44, 0.26, 0.24, loc=(10.7, 4.4, F+0.13+0.26*i), seg=14)
    b.crod((10.8, 5.4, F), (10.8, 5.4, F+1.04), 0.42, "wood", 8); b.crod((10.7, 4.4, F), (10.7, 4.4, F+0.52), 0.42, "wood", 8)
    for x, y, z, r, sz in ((10.6, -7.6, 0, 88, (1.5, 0.9, 0.8)), (10.7, -7.7, 0.81, 84, (1.1, 0.8, 0.6)), (10.7, -5.7, 0, 95, (1.2, 0.8, 0.7)), (10.9, -4.2, 0, 90, (0.9, 0.5, 0.4))):
        with b.at(x, y, F+z, r): f_crate(b, sz, "wood_light" if sz[0] > 1 else "polymer_green", rope=False, planks=3)
    b.mark("loot", 10.9, -4.2, F+0.42); b.mark("loot", 10.7, -5.7, F+0.72)
    with b.at(10.6, 0.4, F, 0):                                              # access steps on wheels
        for i in range(5): b.box((0.9, 0.28, 0.04), (0, -0.9+0.28*i, 0.3+0.3*i), "metal_worn")
        b.box((0.9, 0.9, 0.05), (0, 0.8, 1.6), "metal_worn")
        for x in (-0.45, 0.45):
            b.beam((x, -1.15, 0.12), (x, 0.4, 1.6), 0.04, 0.12, "yellow"); b.rod((x, -0.95, 1.1), (x, 0.35, 2.5), 0.022, "yellow", 5); b.rod((x, 0.35, 2.5), (x, 1.25, 2.5), 0.022, "yellow", 5)
            for y, z in ((-0.95, 0.35), (0.35, 1.6), (1.25, 0.1)): b.rod((x, y, z), (x, y, 2.5 if y > 0 else 1.1), 0.022, "yellow", 5)
            for y in (-0.9, 1.2): b.cyl(0.10, 0.06, (x, y, 0.10), "rubber", 9, 'x')
        b.cextr([(-1.15, 0), (0.35, 1.6), (1.25, 1.6), (1.25, 0)], 'x', -0.46, 0.46, "metal")
    b.beam((9.7, 2.6, F+0.18), (9.9, 5.9, F+0.18), 0.10, 0.10, "yellow"); b.rod((9.5, 5.95, F+0.13), (10.3, 5.9, F+0.13), 0.05, "yellow", 6); [b.cyl(0.13, 0.09, (x, 5.93, F+0.13), "rubber", 9, 'x') for x in (9.55, 10.25)]
    with b.at(-10.2, 8.6, F, -70): b.cyl(0.17, 0.75, (0, 0, 0.55), "red", 12); b.cyl(0.05, 0.12, (0, 0, 0.98), "metal_dark", 6); [b.cyl(0.14, 0.05, (x, -0.1, 0.14), "rubber", 10, 'x') for x in (-0.2, 0.2)]; b.rod((-0.15, -0.2, 0.2), (-0.15, -0.35, 1.05), 0.014, "metal_dark", 5); b.rod((0.15, -0.2, 0.2), (0.15, -0.35, 1.05), 0.014, "metal_dark", 5); b.rod((-0.15, -0.35, 1.05), (0.15, -0.35, 1.05), 0.014, "metal_dark", 5); b.crod((0, 0, 0), (0, 0, 1.0), 0.2, "metal", 6)
    f_poster(b, 2.4, -Y+0.17, 1.8, 0, 0.7, 0.9, "yellow", "boss")
    # graph: a ring along the sides keeps clear of whatever is parked in the middle
    for z in (0,):
        L = [b.nav(x, y, F) for x, y in ((-8.7, 9.6), (-8.7, 5.0), (-8.7, 0), (-8.7, -5.0), (-8.5, -10.3), (0, -10.5), (xd, -10.5), (8.7, -10.3), (8.7, -5.0), (8.7, 0), (8.6, 5.0), (8.7, 9.6))]; b.link(*L); fr = b.nav(0, 9.6, F); b.link(L[0], fr, L[-1])
        od = b.nav(xd, -Y+0.095, F); oo = b.nav(xd, -Y-1.5, 0, True); b.link(L[6], od, oo); O3 = [b.nav(x, Y+1.9, 0, True) for x in (-7.4, 0, 7.4)]; b.link(*O3); [b.link(a, c) for a, c in zip(O3, (L[0], fr, L[-1]))]
    for x, y, r in ((-9.6, 9.9, 0), (9.6, 9.9, 0), (-9.3, 2.2, 0), (9.3, -3.4, 0), (-5.0, -10.6, 0), (3.3, -10.6, 0), (0, 9.0, 0)): b.mark("pos", x, y, F, r)
    b.finish(required=["door_1"], pivots=["door_1"], budget=BIG, ao_dist=2.0)

def aircraft_shelter():
    b = Build("aircraft_shelter"); Y = 11.0; Z0 = 0.05; F = Z0
    Po = [(-10, 0), (-9.75, 2.4), (-8.9, 4.6), (-7.1, 6.3), (-4.4, 7.2), (-1.5, 7.5), (1.5, 7.5), (4.4, 7.2), (7.1, 6.3), (8.9, 4.6), (9.75, 2.4), (10, 0)]; Pi = [(-8.25, 0), (-8.15, 2.2), (-7.45, 4.0), (-5.95, 5.4), (-3.7, 6.15), (-1.3, 6.4), (1.3, 6.4), (3.7, 6.15), (5.95, 5.4), (7.45, 4.0), (8.15, 2.2), (8.25, 0)]; n = len(Po)-1
    b.slab(-10, 10, -Y, Y, FOUND, F, "concrete", side="concrete_dark", cell=2.8); b.extr([(Y-0.02, -1.0), (Y-0.02, F), (Y+0.3, F), (Y+1.5, -0.45), (Y+1.5, -1.0)], 'x', -9.0, 9.0, "concrete_dark", "concrete")
    r = b.rnd; m = 9; ys = [-Y+2*Y*i/m for i in range(m+1)]; Q = []; No, Ni = arch_normals(Po), arch_normals(Pi)
    for i in range(n):
        for j in range(m):
            a, c = ys[j], ys[j+1]
            moss = i in (0, n-1) and r.random() < 0.55
            Q.append(([(Po[i][0], a, Po[i][1]), (Po[i+1][0], a, Po[i+1][1]), (Po[i+1][0], c, Po[i+1][1]), (Po[i][0], c, Po[i][1])], (No[i][0]+No[i+1][0], 0, No[i][1]+No[i+1][1]), "concrete_dark" if moss or (i in (1, n-2) and r.random() < .15) else "concrete"))
            Q.append(([(Pi[i][0], a, Pi[i][1]), (Pi[i+1][0], a, Pi[i+1][1]), (Pi[i+1][0], c, Pi[i+1][1]), (Pi[i][0], c, Pi[i][1])], (-Ni[i][0]-Ni[i+1][0], 0, -Ni[i][1]-Ni[i+1][1]), "plaster_c" if i in (0, n-1) else "plaster"))
        for y, s_ in ((Y, 1), (-Y, -1)): Q.append(([(Po[i][0], y, Po[i][1]), (Po[i+1][0], y, Po[i+1][1]), (Pi[i+1][0], y, Pi[i+1][1]), (Pi[i][0], y, Pi[i][1])], (0, s_, 0), "concrete"))
    b.faces(Q, "concrete", None, sm=30)
    for i in range(n): b.cextr([Po[i], Po[i+1], Pi[i+1], Pi[i]], 'y', -Y, Y, "concrete")
    for y, w in ((Y-0.45, 0.9), (0, 0.5), (-Y+0.35, 0.7), (Y/2, 0.35), (-Y/2, 0.35)): arch_rib(b, Po, y, w, -0.05, 0.28 if w > 0.5 else 0.14, "concrete")
    # rear wall: exhaust slot, personnel door
    f = arch_top(Pi); xd = 5.6; T0 = 0.8; ex = (-3.2, 3.2, F, F+2.4); hd = (xd-0.65, xd+0.65, F, F+2.25)
    b.clip_wall(-Y, -Y+T0, [q[0] for q in Pi]+[-1.6, 0, 1.6], [F, 4.2], f, [ex, hd], "concrete", "plaster", "concrete_dark", "concrete")
    for x in (-3.35, 3.35): b.bx(x-0.15, x+0.15, -Y-0.06, -Y+T0+0.06, F, F+2.4, "yellow", 0.02)
    b.bx(-3.5, 3.5, -Y-0.08, -Y+T0+0.08, F+2.4, F+2.7, "concrete_dark", 0.03); [b.rod((x, -Y+0.4, F), (x, -Y+0.4, F+2.4), 0.05, "rust", 6, cls="metal", cseg=4) for x in (-1.6, 0, 1.6)]
    b.extr([(-Y-1.8, -0.6), (-Y-1.8, 1.9), (-Y-1.6, 1.9), (-Y-0.8, 0.0), (-Y-0.8, -0.6)], 'x', -3.4, 3.4, "concrete", "concrete"); b.bx(-3.5, 3.5, -Y-1.86, -Y-1.56, 1.88, 1.98, "concrete_dark", 0.02)
    with b.face(xd, -Y+T0/2, '-y', F): b.door(1.2, 2.2, T0, "steel", "out", mat="paint_dark", name="door_1")
    with b.face(xd, -Y, '-y', F): b.extr([(-0.02, -0.8), (-0.02, 0), (0.9, 0), (2.2, -0.55), (2.2, -0.8)], 'x', -0.8, 0.8, "concrete", "concrete"); f_bulkhead(b, 0, 0, 2.55)
    # folded blast doors on both sides of the mouth
    for s in (-1, 1):
        for i in range(2):
            x0, x1 = (8.35, 9.9) if i == 0 else (8.6, 10.0); y = Y+0.32+0.42*i; h = 4.4-0.4*i; b.bx(*sorted((s*x0, s*x1)), y-0.17, y+0.17, F+0.05, h, "metal_worn" if i else "paint_dark", 0.03, "metal")
            for z in (0.4, 1.5, 2.6, h-0.3): b.bx(*sorted((s*(x0+0.05), s*(x1-0.05))), y-0.20, y+0.20, z-0.09, z+0.09, "metal_dark", 0.01)
            if i: 
                with b.at(0, y+0.205, 0): b.stripes(*sorted((s*(x0+0.06), s*(x1-0.06))), 0.62, 1.28, 0, pitch=0.5)
    b.bx(-10, 10, Y+0.08, Y+1.0, -0.4, F+0.012, "metal_dark")
    pl = lambda pts, mt, z=F+0.004: b.poly([(x, y, z) for x, y in pts], mt)
    pl([(-0.09, -7.5), (0.09, -7.5), (0.09, Y), (-0.09, Y)], "yellow"); pl([(-1.4, -7.6), (1.4, -7.6), (1.4, -7.4), (-1.4, -7.4)], "yellow", F+0.006)
    for x in (-6.9, 6.9): pl([(x-0.06, -9.8), (x+0.06, -9.8), (x+0.06, Y), (x-0.06, Y)], "red")
    for x, y, q in ((0.8, 1.5, 0.7), (-0.9, -4.0, 0.5)): pl([(x+q*r.uniform(.6, 1.1)*math.cos(2*math.pi*i/11), y+q*r.uniform(.6, 1.1)*math.sin(2*math.pi*i/11)) for i in range(11)], "concrete_dark", F+0.003)
    # roof vents and grass on the ledges, lamps, cable duct
    for x, y in ((-3, 5.5), (3.2, -2.5), (-2.4, -7.5)): b.box((1.3, 1.3, 0.7), (x, y, 7.62), "concrete", 0.05, "concrete"); [b.box((0.9, 0.04, 0.07), (x, y+0.66, 7.50+0.13*i), "metal_dark") for i in range(3)]; b.box((1.5, 1.5, 0.10), (x, y, 8.0), "concrete_dark", 0.03)
    grass(b, [(s_*(9.2+r.uniform(-.2, .1)), r.uniform(-9.5, 9.5), 4.0) for s_ in (-1, 1) for _ in range(9)], 0.35, "leaf", 5, 0.2)
    for y in (-6.6, 0, 6.6):
        for x in (-4.6, 4.6): f_tubelight(b, x, y, f(x)-0.05, 90, 1.6, drop=0.35)
    for x in (-8.05, 8.05): b.bx(x-0.06, x+0.06, -9.8, 10.5, 2.35, 2.5, "metal_worn"); b.rod((x*0.985, -9.8, 2.65), (x*0.985, 10.5, 2.65), 0.05, "red", 6, cap=False)
    b.seg = 0
    with b.face(-7.55, -7.4, '+x', F): f_table(b, 2.0, 0.7, 0.86, "wood_light", "metal_dark", n=2); b.box((0.42, 0.2, 0.18), (-0.5, 0, 0.95), "red"); f_mug(b, 0.4, 0.1, 0.86); b.mark("loot", 0.1, 0.12, 0.87)
    with b.at(-7.45, -5.0, F, 80): f_toolcart(b)
    for y in (-3.4, -2.75, -2.1):
        with b.at(-7.6, y, F, 90+r.uniform(-6, 6)): f_barrel(b, "blue" if y < -3 else "paint_dark", seg=12)
    for i, (x, y, z, rz, sz) in enumerate(((7.4, 3.0, 0, 90, (1.6, 0.8, 0.6)), (7.45, 3.1, 0.61, 86, (1.4, 0.7, 0.5)), (7.4, 5.0, 0, 94, (1.6, 0.8, 0.6)), (7.45, -3.0, 0, 88, (0.9, 0.5, 0.4)))):
        with b.at(x, y, F+z, rz): f_crate(b, sz, "polymer_green" if i != 1 else "wood", rope=False, planks=2)
    b.mark("loot", 7.45, -3.0, F+0.42); b.mark("loot", 7.4, 5.0, F+0.62)
    with b.at(7.4, -0.6, F, 90):                                            # two practice bombs on a trolley
        b.box((2.4, 0.8, 0.08), (0, 0, 0.42), "yellow", 0, "metal"); [b.cyl(0.19, 0.12, (x, y, 0.19), "rubber", 10, 'y') for x in (-0.85, 0.85) for y in (-0.4, 0.4)]; b.rod((1.2, 0, 0.42), (2.0, 0, 0.2), 0.03, "yellow", 5)
        for y in (-0.22, 0.22): b.lathe([(0, -0.95), (0.10, -0.80), (0.17, -0.45), (0.17, 0.30), (0.08, 0.80), (0.07, 0.85), (0, 0.85)], (0, y, 0.64), 'x', "polymer_green", 10, mats=["yellow"]+["polymer_green"]*5); [b.box((0.26, 0.012, 0.40), (0.78, y, 0.64), "polymer_green", rot=(a, 0, 0)) for a in (45, -45)]
        b.cbx(-1.0, 1.0, -0.42, 0.42, 0.42, 0.83, "metal")
    f_poster(b, -6.0, -Y+T0, 1.9, 0, 0.6, 0.8, "yellow", "boss"); f_extinguisher(b, 4.55, -Y+T0, F+0.7, 0)
    b.seg = 1
    L = [b.nav(x, y, F) for x, y in ((-6.3, 9.4), (-6.3, 4.0), (-6.3, -1.0), (-6.3, -6.0), (-5.6, -9.4), (0, -9.2), (xd, -9.2), (6.2, -6.0), (6.2, -1.0), (6.2, 4.0), (6.3, 9.4))]; fr = b.nav(0, 9.4, F); b.link(*L, fr, L[0])
    od = b.nav(xd, -Y+T0/2, F); oo = b.nav(xd, -Y-1.7, 0, True); b.link(L[6], od, oo); O3 = [b.nav(x, Y+2.4, 0, True) for x in (-5.5, 0, 5.5)]; b.link(*O3); [b.link(a, c) for a, c in zip(O3, (L[0], fr, L[-1]))]
    for x, y, rz in ((-7.0, 10.0, 0), (7.0, 10.0, 0), (-6.6, 1.0, 0), (6.5, -4.4, 0), (-4.6, -9.6, 0), (3.9, -9.3, 180), (0, 8.4, 0)): b.mark("pos", x, y, F, rz)
    b.finish(required=["door_1"], pivots=["door_1"], budget=9500, ao_dist=1.8)

def embrasure_wall(b, axis, a0, a1, c, t, z0, z1, ops, out, mo="concrete", mi="plaster", doors=(), edges="lr", base=None, z=(0.95, 0.68), splay=0.28):
    """Bunker wall of two layers: the outer opening is wider than the inner one (stepped embrasure). ops = [(a, inner width)]."""
    sg = 1 if out[0] == '+' else -1; h0, h = z; t1 = t*0.5
    oo = [GAP(a, w+2*splay, h+0.16, h0-0.08) for a, w in ops]; oi = [GAP(a, w, h, h0) for a, w in ops]
    if doors:                                                    # single layer with door(s)
        b.wall(axis, a0, a1, c, t, z0, z1, list(doors), mo, mi, out, cell=1.6, edges=edges, base=base); return
    b.wall(axis, a0, a1, c+sg*(t/2-t1/2), t1, z0, z1, oo, mo, "concrete_dark", out, cell=1.6, edges=edges, ms="concrete_dark", base=base); b.wall(axis, a0, a1, c-sg*(t/2-(t-t1)/2), t-t1, z0, z1, oi, "concrete_dark", mi, out, cell=1.6, edges=edges, ms="concrete_dark")
    for a, w in ops:
        with b.face(a if axis == 'x' else c, c if axis == 'x' else a, out, z0):
            b.box((w+0.02, 0.05, 0.05), (0, -t/2+0.02, h0-0.02), "metal_worn"); b.box((w+2*splay+0.30, 0.26, 0.13), (0, t/2+0.04, h0+h+0.20), "concrete", 0.03)
            b.mark("win", 0, -t/2-0.62, 0)

def bunker_small():
    b = Build("bunker_small"); F = 0.05; X = 2.5; t = 0.5; i_ = X-t; ZT = F+2.38; C = "concrete"
    b.slab(-X-0.1, X+0.1, -X-0.1, X+0.1, FOUND, F, "concrete_dark", cell=1.7)
    embrasure_wall(b, 'x', -X, X, -X+t/2, t, F, ZT, [(0, 1.8)], '-y'); embrasure_wall(b, 'y', -i_, i_, -X+t/2, t, F, ZT, [(-0.55, 1.1)], '-x', edges=""); embrasure_wall(b, 'y', -i_, i_, X-t/2, t, F, ZT, [(-0.55, 1.1)], '+x', edges="")
    embrasure_wall(b, 'x', -X, X, X-t/2, t, F, ZT, [], '+y', doors=[DOOR(0.9, 1.15, 2.2, "steel", "out", slot=True, mat="paint_dark")])
    b.slab(-X-0.12, X+0.12, -X-0.12, X+0.12, ZT, ZT+0.42, C, "plaster", C, cell=1.4); [b.bx(-X-0.16, X+0.16, *(sorted((s*(X+0.16), s*(X-0.05)))), ZT+0.08, ZT+0.34, C, 0.05) for s in (-1, 1)]; [b.bx(*(sorted((s*(X+0.16), s*(X-0.05)))), -X+0.05, X-0.05, ZT+0.08, ZT+0.34, C, 0.05) for s in (-1, 1)]
    for sx in (-1, 1):
        for sy in (-1, 1): b.box((0.34, 0.34, ZT-F+0.5), (sx*(X-0.10), sy*(X-0.10), (ZT+F-0.5)/2), C, 0.09, rot=None)
    for z in (0.85, 1.75):
        for d in ('-y', '-x', '+x'):                                      # formwork joints and tie holes
            with b.face(0, 0, d): [b.cyl(0.03, 0.012, (x, X+0.003, z+0.05), "black", 6, 'y') for x in (-1.95, 1.95)]
    zr = ZT+0.42; r = b.rnd                                                  # soil and grass on top, held by sandbags
    H = lambda x, y: 0.05+0.30*max(0, 1-(max(abs(x), abs(y))/2.0)**2.2)+0.05*math.sin(x*2.1+1)*math.cos(y*1.7); Xs = [-2.15+4.3*i/8 for i in range(9)]; turf(b, Xs, Xs, lambda x, y: zr+H(x, y)-0.04, 0.46)
    grass(b, [(x, y, zr+H(x, y)-0.05) for x, y in ((r.uniform(-1.8, 1.8), r.uniform(-1.8, 1.8)) for _ in range(16))], 0.30, "leaf", 5, 0.16); grass(b, [(x, y, zr+H(x, y)-0.05) for x, y in ((r.uniform(-1.8, 1.8), r.uniform(-1.8, 1.8)) for _ in range(20))], 0.24, "leaf_yellow", 4, 0.16)
    for d in ('+y', '-y', '+x', '-x'):
        with b.face(0, 0, d, zr): b.M = b.M @ T(0, X-0.18, -0.02); bag_run(b, 4.7 if d[1] == 'y' else 4.0, [1, 1] if d == '-y' else [1], bagL=0.66, H=0.18)
    b.cbx(-X, X, -X, X, zr-0.05, zr+0.22, "earth")
    b.cyl(0.09, 0.8, (1.3, 1.4, zr+0.4), "metal_worn", 9); b.lathe([(0.17, 0.78), (0.17, 0.84), (0, 0.95)], (1.3, 1.4, zr), 'z', "metal_worn", 9); b.rod((-1.5, 1.5, zr), (-1.5, 1.5, zr+0.55), 0.05, "polymer_green", 7); b.box((0.12, 0.14, 0.16), (-1.5, 1.5, zr+0.62), "polymer_green", 0.02); b.box((0.08, 0.012, 0.06), (-1.5, 1.425, zr+0.64), "lens")
    # inside
    b.seg = 0
    with b.face(-i_+0.30, 1.1, '+x', F): b.box((1.5, 0.42, 0.05), (0, 0.0, 0.45), "wood_light"); [b.box((0.06, 0.36, 0.43), (x, 0, 0.215), "wood") for x in (-0.6, 0.6)]; b.cbx(-0.75, 0.75, -0.21, 0.21, 0, 0.47, "wood"); b.mark("loot", -0.3, 0, 0.47)
    with b.at(-i_+0.3, 0.75, F+0.475, -90): f_radio(b, whip=0)
    with b.at(i_-0.28, 0.85, F, 90): f_crate(b, (0.8, 0.45, 0.38), "polymer_green"); b.mark("loot", 0, 0, 0.39)
    with b.at(i_-0.30, 0.80, F+0.385, 80): f_crate(b, (0.6, 0.36, 0.28), "wood", rope=False, planks=2)
    f_poster(b, -i_, 1.1, F+1.6, -90, 0.4, 0.55, "yellow", "boss"); f_tally(b, -0.7, i_-0.004, F+1.65, 180, 7, mat="black")
    with b.at(0, 0.5, ZT, 0, -90): f_bulkhead(b, 0, 0, 0)
    b.seg = 1
    with b.face(0.9, X, '+y'): b.extr([(-0.02, -0.7), (-0.02, F), (0.8, F), (2.0, -0.5), (2.0, -0.7)], 'x', -0.85, 0.85, C, "concrete"); f_bulkhead(b, -0.95, 0, 1.9)
    with b.face(-1.2, X, '+y'): stain(b, 0, 2.4, 0.9, 0.9)
    with b.face(0, -X, '-y'): stain(b, 0, 0.9, 1.9, 0.6); damp(b, -2.2, 2.2, 0.0, 0.22)
    for s, d in ((-1, '-x'), (1, '+x')):
        with b.face(s*X, 0, d): damp(b, -2.2, 2.2, 0.0, 0.2); stain(b, s*0.55, 0.9, 1.1, 0.5)
    with b.face(1.55, -X-0.35, '-y'): bag_run(b, 1.7, [2, 1, 1], bagL=0.6); b.cbx(-0.85, 0.85, -0.3, 0.3, 0, 0.55, "earth")
    o = b.nav(0.9, X+1.6, 0, True); d = b.nav(0.9, X-t/2, F); c_ = b.nav(0.75, 1.25, F); m_ = b.nav(0, 0.2, F); a_ = b.nav(0, -1.2, F); b.link(o, d, c_, m_, a_)
    b.mark("pos", 0, -0.75, F, 180); b.mark("pos", -1.0, -0.3, F, 90); b.mark("pos", 0.2, X+1.3, 0, 0)
    b.finish(required=["door_1", "pos_1"], pivots=["door_1"], budget=8000, ao_dist=0.9)

def bunker_large():
    b = Build("bunker_large"); F = 0.05; X, Y = 4.5, 3.5; t = 0.6; xi, yi = X-t, Y-t; ZT = F+2.45; C = "concrete"
    b.slab(-X-0.1, X+0.1, -Y-0.1, Y+0.1, FOUND, F, "concrete_dark", cell=1.9)
    embrasure_wall(b, 'x', -X, X, -Y+t/2, t, F, ZT, [(-2.1, 1.7), (2.1, 1.7)], '-y'); embrasure_wall(b, 'y', -yi, yi, -X+t/2, t, F, ZT, [(-1.0, 1.4)], '-x', edges=""); embrasure_wall(b, 'y', -yi, yi, X-t/2, t, F, ZT, [(-1.0, 1.4)], '+x', edges="")
    embrasure_wall(b, 'x', -X, X, Y-t/2, t, F, ZT, [], '+y', doors=[DOOR(-2.7, 1.2, 2.2, "steel", "out", slot=True, mat="paint_dark")])
    b.wall('x', -xi, xi, 0.85, 0.25, F, ZT, [GAP(-2.7, 1.3, 2.2), GAP(2.4, 1.25, 2.2)], "plaster", "plaster", '+y', dado=(1.1, "green"), base=(1.1, "green"), edges="")
    b.slab(-X-0.12, X+0.12, -Y-0.12, Y+0.12, ZT, ZT+0.45, C, "plaster", C, cell=1.6); [b.bx(-X-0.17, X+0.17, *(sorted((s*(Y+0.17), s*(Y-0.05)))), ZT+0.10, ZT+0.36, C, 0.05) for s in (-1, 1)]; [b.bx(*(sorted((s*(X+0.17), s*(X-0.05)))), -Y+0.05, Y-0.05, ZT+0.10, ZT+0.36, C, 0.05) for s in (-1, 1)]
    for sx in (-1, 1):
        for sy in (-1, 1): b.box((0.40, 0.40, ZT-F+0.5), (sx*(X-0.10), sy*(Y-0.10), (ZT+F-0.5)/2), C, 0.11)
    zr = ZT+0.45
    # outside stair to the roof position along the back wall, sandbag breastwork on top
    x0 = -1.75
    with b.mat4(T(x0, Y+0.68, 0, -90)): Ls = b.stairs(zr, 1.2, 0.27, 0.185, C, under="solid")
    xt = x0+Ls; b.slab(xt, xt+1.3, Y+0.08, Y+1.28, -0.8, zr, C, cell=1.6)
    b.rail((x0+0.25, Y+1.24, 0.2), (xt, Y+1.24, zr)); b.rail((xt, Y+1.24, zr), (xt+1.26, Y+1.24, zr)); b.rail((xt+1.26, Y+1.24, zr), (xt+1.26, Y+0.15, zr))
    for d, L_, off, lay, gp in (('-y', 8.7, Y-0.27, [1, 1, 1, 1], None), ('+x', 6.0, X-0.27, [1, 1, 1], None), ('-x', 6.0, X-0.27, [1, 1, 1], None), ('+y', 8.7, Y-0.27, [1, 1, 1], lambda a, c, q: -xt-1.32 < (a+c)/2 < -xt+0.02)):
        with b.face(0, 0, d, zr): b.M = b.M @ T(0, off, 0); bag_run(b, L_, lay, bagL=0.78, bagW=0.46, H=0.235, gap=gp, lite=True)
    h1 = 0.92; b.cbx(-X+0.05, X-0.05, -Y+0.05, -Y+0.45, zr, zr+h1, "earth"); [b.cbx(*sorted((s*(X-0.05), s*(X-0.45))), -Y+0.4, Y-0.4, zr, zr+0.70, "earth") for s in (-1, 1)]; b.cbx(-X+0.05, xt, Y-0.45, Y-0.05, zr, zr+0.70, "earth"); b.cbx(xt+1.3, X-0.05, Y-0.45, Y-0.05, zr, zr+0.70, "earth") if xt+1.3 < X-0.1 else None
    b.cyl(0.10, 0.9, (-3.4, 1.9, zr+0.45), "metal_worn", 9); b.lathe([(0.19, 0.86), (0.19, 0.92), (0, 1.04)], (-3.4, 1.9, zr), 'z', "metal_worn", 9)
    with b.at(3.2, -0.6, zr, 80): f_crate(b, (0.9, 0.5, 0.4), "polymer_green"); b.mark("loot", 0, 0, 0.41)
    # rooms
    b.seg = 0
    with b.face(0.1, 0.85-0.125-0.24, '-y', F): f_shelf(b, 1.6, 0.42, 1.9, 4, loot=True)
    for x, y, z, r_, m in ((-0.35, -2.5, 0, 0, "wood"), (0.4, -2.55, 0, 4, "polymer_green"), (0.0, -2.52, 0.405, -5, "wood")):
        with b.at(x, y, F+z, r_): f_crate(b, (0.72, 0.45, 0.4), m, rope=False, planks=2)
    b.mark("loot", 0.4, -2.55, F+0.42)
    with b.at(0.4, 2.3, F, 0): f_bunk(b, "metal_worn", "white", "canvas", 2, lite=True)
    with b.face(3.2, yi-0.38, '-y', F): f_table(b, 1.2, 0.66, 0.76, "wood_light", "wood", n=2); b.mark("loot", -0.35, 0.05, 0.77)
    with b.at(3.2, yi-0.40, F+0.765, 180): f_radio(b, whip=0.8)
    with b.at(3.1, 1.72, F, 0): f_stool(b)
    with b.at(-xi, 1.95, F+1.6, -90): f_mapwall(b, 1.0, 0.8, 17)
    f_poster(b, -1.35, 0.725, F+1.75, 180, 0.4, 0.55, "yellow", "boss"); f_poster(b, 1.0, 0.975, F+2.0, 0, 0.36, 0.5, "plaster_c", "sun")
    for x, y in ((-2.1, -0.9), (2.1, -0.9), (-2.7, 1.9), (2.2, 1.9)):
        with b.at(x, y, ZT, 0, -90): f_bulkhead(b, 0, 0, 0)
    b.seg = 1
    with b.face(-2.7, Y, '+y'): b.extr([(-0.02, -0.7), (-0.02, F), (0.9, F), (2.1, -0.5), (2.1, -0.7)], 'x', -0.9, 0.9, C, "concrete"); f_bulkhead(b, 0.95, 0, 1.95)
    with b.face(0, -Y, '-y'): damp(b, -4.2, 4.2, 0.0, 0.22); stain(b, -2.1, 0.9, 1.9, 0.6); stain(b, 2.1, 0.9, 1.9, 0.6); bricks_patch(b, 0, 1.7, 0.7, 0.4)
    for s, d in ((-1, '-x'), (1, '+x')):
        with b.face(s*X, 0, d): damp(b, -3.2, 3.2, 0.0, 0.2); stain(b, s*1.0, 0.9, 1.4, 0.5)
    o = b.nav(-2.7, Y+1.8, 0, True); d = b.nav(-2.7, Y-t/2, F); e1 = b.nav(-2.7, 1.9, F); g1 = b.nav(-2.7, 0.85, F); f1 = b.nav(-2.4, -0.6, F); f2 = b.nav(0, -0.7, F); f3 = b.nav(2.4, -0.6, F); g2 = b.nav(2.4, 0.85, F); r2 = b.nav(2.2, 1.55, F); b.link(o, d, e1, g1, f1, f2, f3, g2, r2)
    s0 = b.nav(x0-0.6, Y+0.75, 0, True); s1 = b.nav(xt+0.65, Y+0.68, zr); s2 = b.nav(xt+0.65, 2.2, zr); s3 = b.nav(2.6, 0.9, zr); s4 = b.nav(-2.6, 0.6, zr); s5 = b.nav(0, -2.2, zr); s6 = b.nav(-3.0, -2.2, zr); s7 = b.nav(3.0, -2.2, zr) ; b.link(o, s0, s1, s2, s3, s4, s6, s5, s7); b.link(s3, s5)
    for x, y, z, r_ in ((-2.1, -1.5, F, 180), (2.1, -1.5, F, 180), (-1.6, 1.9, F, 0), (1.9, 1.45, F, -90), (-1.8, -2.5, zr, 180), (1.8, -2.5, zr, 180), (-3.6, 0, zr, 90), (3.6, 1.0, zr, -90), (-3.8, Y+1.4, 0, 0)): b.mark("pos", x, y, z, r_)
    b.finish(required=["door_1", "pos_1"], pivots=["door_1"], budget=BIG, ao_dist=1.0)

# ---------------------------------------------------------------------------------------------- canvas
def guy(b, a, c, peg=True):
    b.rod(a, c, 0.008, "sandbag", 3, cap=False); d = (V(c)-V(a)).normalized(); m = V(a).lerp(V(c), 0.82); b.box((0.05, 0.05, 0.02), m, "wood")
    if peg: c = V(c); b.rod(c+V((d.x*0.06, d.y*0.06, -0.25)), c+V((-d.x*0.03, -d.y*0.03, 0.10)), 0.016, "metal_worn", 4)
def tent_flap(b, x, y, z1, s_, zt=1.15, mat="canvas"):
    """Entrance curtain gathered and tied back at height zt; s_ = side (-1 / 1) it is tied to."""
    P = [(x-s_*0.10, y, z1), (x-s_*0.02, y, (z1+zt)/2+0.1), (x+s_*0.02, y, zt), (x-s_*0.02, y+0.02, zt*0.55), (x-s_*0.06, y+0.03, 0.04)]; b.pipe(P, [0.17, 0.13, 0.065, 0.13, 0.17], mat, 7); b.lathe([(0.068, -0.02), (0.085, -0.02), (0.085, 0.02), (0.068, 0.02)], (x+s_*0.02, y, zt), 'z', "leather", 8, True)

def tent_large():
    b = Build("tent_large"); X, Y = 3.0, 5.0; zw, zr = 1.95, 3.15; bay = 2.5; cl = "canvas"; r = b.rnd
    arc = [(-X, -0.45), (-X, 0.95), (-X+0.01, 1.65), (-X+0.04, zw), (-2.2, 2.24), (-1.45, 2.55), (-0.7, 2.86), (0, zr)]; arc += [(-x, z) for x, z in arc[-2::-1]]; na = len(arc)-1
    ys = []
    for i in range(4): ys += [-Y+bay*i+d for d in (0, 0.55, 1.25, 1.95)]
    ys.append(Y); win = lambda i, j: i in (1, na-2) and j % 4 in (1, 2)
    def P(i, y):
        x, z = arc[int(i)]; f = ((y+Y) % bay)/bay; g_ = math.sin(math.pi*f); k_ = 0 if int(i) in (0, na) else 1
        roof = 3 < i < na-3
        return (x-math.copysign(0.035*g_*k_, x) if not roof else x, y, z-(0.055*g_ if roof else 0.0)-(0.03*g_ if int(i) == na//2 else 0))
    grid(b, list(range(na+1)), ys, P, lambda i, j: None if win(i, j) else cl)
    for s_ in (-1, 1):                                                       # collision: side walls with window holes, roof
        b.cbx(*sorted((s_*(X-0.03), s_*(X+0.03))), -Y, Y, -0.45, 0.95, "sheet"); b.cbx(*sorted((s_*(X-0.03), s_*(X+0.03))), -Y, Y, 1.65, zw, "sheet")
        for i in range(5): y = -Y+bay*i; b.cbx(*sorted((s_*(X-0.03), s_*(X+0.03))), max(-Y, y-0.55), min(Y, y+0.55), 0.95, 1.65, "sheet")
        b.cextr([(s_*(X-0.02), zw-0.03), (0, zr-0.05), (0, zr), (s_*(X-0.02), zw+0.03)], 'y', -Y, Y, "sheet")
        for i in range(4):
            y = -Y+bay*(i+.5)
            with b.face(s_*X, y, '+x' if s_ > 0 else '-x'): b.cyl(0.065, 1.45, (0, 0.05, 1.70), cl, 8, 'x'); [b.box((0.04, 0.15, 0.16), (x, 0.05, 1.70), "leather") for x in (-0.45, 0.45)]; b.rod((-0.7, 0.0, 0.95), (0.7, 0.0, 0.95), 0.012, "sandbag", 4, cap=False); b.mark("win", -0.35 if s_ > 0 and i == 3 else 0, -0.72, 0)
    f = arch_top([(-X, 0.95)]+arc[2:-2]+[(X, 0.95)])
    for sy in (-1, 1):
        y = sy*(Y-0.02); b.clip_wall(y-0.012, y+0.012, [q[0] for q in arc[3:-3]]+[-X+0.01, X-0.01, -1.9, 1.9], [-0.45, 1.1, 1.9], lambda x: f(x)-0.01, [(-0.9, 0.9, -0.45, 2.12)], cl, cl, cl, "sheet")
        for s_ in (-1, 1): tent_flap(b, s_*0.95, y+sy*0.03, 2.10, s_)
        with b.at(0, y+sy*0.10, 2.20): b.cyl(0.075, 1.95, (0, 0, 0), cl, 8, 'x'); [b.box((0.04, 0.17, 0.17), (x, 0, 0), "leather") for x in (-0.6, 0.6)]
    for i in range(5):                                                       # frame, ropes
        y = min(Y-0.06, max(-Y+0.06, -Y+bay*i)); b.pipe([(-X+0.06, y, -0.1), (-X+0.07, y, zw-0.04), (0, y, zr-0.06), (X-0.07, y, zw-0.04), (X-0.06, y, -0.1)], 0.028, "metal", 6)
        for s_ in (-1, 1): guy(b, (s_*(X-0.04), y, zw), (s_*(X+1.15), y+(0.0 if 0 < i < 4 else (0.7 if i else -0.7)), 0))
    for x, z in ((-X+0.08, zw-0.05), (X-0.08, zw-0.05), (0, zr-0.10)): b.rod((x, -Y+0.05, z), (x, Y-0.05, z), 0.022, "metal", 6, cap=False)
    for sy in (-1, 1): guy(b, (0, sy*Y, zr-0.05), (0.0+1.5*sy, sy*(Y+1.8), 0)); guy(b, (0, sy*Y, zr-0.05), (-1.5*sy, sy*(Y+1.8), 0))
    b.slab(-X+0.05, X-0.05, -Y+0.05, Y-0.05, -0.05, 0.015, "polymer_green", cell=1.7, cls=None)
    for i in range(22): b.box((1.15, 0.36, 0.03), (r.uniform(-.02, .02), -4.7+0.447*i, 0.032), "wood_light", 0, rot=(0, 0, r.uniform(-1.5, 1.5)))
    b.seg = 0
    for s_ in (-1, 1):
        for y in (-2.5, 0.0):
            with b.at(s_*(X-1.12), y, 0.015, 0, sc=(s_*-1 if s_ > 0 else 1, 1, 1)):
                f_cot(b, "canvas"); b.box((1.15, 0.70, 0.10), (0.25, 0, 0.47), "polymer_green" if y else "leather", 0.03, seg=1)
            with b.at(s_*(X-0.32), y+0.62, 0.015, -90*s_): b.box((0.5, 0.3, 0.34), (0, 0, 0.17), "polymer_green")
    with b.face(-X+0.50, 2.5, '+x', 0.015): f_table_folding(b, 1.5, 0.7); b.mark("loot", -0.45, 0.05, 0.75); f_papers(b, 0.1, 0.05, 0.74); f_lantern(b, 0.45, -0.1, 0.74); f_mug(b, 0.2, -0.2, 0.74, "green")
    with b.at(-X+0.45, 2.15, 0.755, -90): f_radio(b, whip=0.7)
    with b.at(-X+1.15, 2.5, 0.015): f_stool(b)
    for x, y, z, rz, sz, m in ((X-0.55, 2.35, 0, 90, (1.1, 0.6, 0.5), "wood"), (X-0.55, 2.4, 0.51, 84, (0.9, 0.5, 0.4), "polymer_green"), (X-0.55, 3.25, 0, 90, (0.8, 0.5, 0.4), "polymer_green")):
        with b.at(x, y, 0.015+z, rz): f_crate(b, sz, m, rope=False, planks=2)
    b.mark("loot", X-0.55, 3.25, 0.43); f_poster(b, 1.35, -Y+0.02, 1.55, 0, 0.4, 0.55, "yellow", "boss")
    for y in (-2.5, 2.5): hang_lamp(b, 0, y, zr-0.1, 0.55, 0.9)
    L = [b.nav(0, Y+1.4, 0, True), b.nav(0, Y, 0), b.nav(0, 3.2, 0), b.nav(0, 1.25, 0), b.nav(0, -1.25, 0), b.nav(0, -3.6, 0), b.nav(0, -Y, 0), b.nav(0, -Y-1.4, 0, True)]; b.link(*L)
    b.mark("pos", 0.0, 3.6, 0, 0); b.mark("pos", 0.0, -3.9, 0, 180); b.mark("pos", 0.9, 1.25, 0, 0); b.mark("pos", 1.3, Y+0.9, 0, 0)
    b.finish(required=["pos_1"], budget=9000, ao_dist=0.9)

def tent_small():
    b = Build("tent_small"); X = 2.0; zw, zp = 1.95, 2.95; cl = "canvas"; r = b.rnd
    for d in ('+y', '-x', '-y', '+x'):                                       # roof: four concave triangles
        with b.face(0, 0, d):
            fn = lambda u, w: ((X+0.12)*u*(1-w), (X+0.12)*(1-w), zw+(zp-zw)*(0.72*w+0.28*w*w)-0.05*(1-u*u)*(1-w)*4*w); grid(b, [-1, -0.5, 0, 0.5, 1], [0, 0.25, 0.5, 0.75, 1], fn, cl)
            U = [-1+2*i/12 for i in range(13)]; grid(b, U, [0, 1], lambda u, w: ((X+0.13)*u, X+0.13+0.01*w, zw+0.01-w*(0.16 if round((u+1)*6) % 2 == 0 else 0.24)), cl)      # scalloped valance
    b.col("sheet").add([(-X-0.1, -X-0.1, zw), (X+0.1, -X-0.1, zw), (X+0.1, X+0.1, zw), (-X-0.1, X+0.1, zw), (0, 0, zp), (0, 0, zp-0.06), (-X-0.1, -X-0.1, zw-0.05), (X+0.1, -X-0.1, zw-0.05), (X+0.1, X+0.1, zw-0.05), (-X-0.1, X+0.1, zw-0.05)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (7, 6, 5), (8, 7, 5), (9, 8, 5), (6, 9, 5), (0, 6, 7, 1), (1, 7, 8, 2), (2, 8, 9, 3), (3, 9, 6, 0)], None, b.M, False)
    for d in ('-y', '-x', '+x'):                                             # walls with rolled-up windows on the sides
        ho = d != '-y'; us = [-X, -1.2, -0.6, 0, 0.6, 1.2, X]; zs = [-0.45, 0.5, 0.95, 1.6, zw]; hole = lambda i, j: ho and j == 2 and i in (2, 3)
        with b.face(0, 0, d):
            grid(b, us, zs, lambda u, z: (u, X-0.035*math.sin((u/X+1)*math.pi*1.5)**2, z), lambda i, j: None if hole(i, j) else cl)
            if ho:
                b.cbx(-X, X, X-0.03, X+0.03, -0.45, 0.95, "sheet"); b.cbx(-X, X, X-0.03, X+0.03, 1.6, zw, "sheet"); [b.cbx(*sorted((s_*0.6, s_*X)), X-0.03, X+0.03, 0.95, 1.6, "sheet") for s_ in (-1, 1)]; b.cyl(0.06, 1.25, (0, X+0.05, 1.66), cl, 8, 'x'); [b.box((0.04, 0.14, 0.15), (x, X+0.05, 1.66), "leather") for x in (-0.4, 0.4)]; b.mark("win", 0, X-0.62, 0)
            else: b.cbx(-X, X, X-0.03, X+0.03, -0.45, zw, "sheet")
    for s_ in (-1, 1): tent_flap(b, s_*(X-0.12), X+0.02, zw, s_)
    grid(b, [-1, -0.5, 0, 0.5, 1], [0, 0.5, 1], lambda u, w: (1.7*u, X+0.12+1.7*w, zw+0.02+0.10*w-0.10*math.sin(math.pi*w)-0.03*(1-u*u)), cl)   # awning
    for s_ in (-1, 1): b.rod((s_*1.68, X+1.80, -0.3), (s_*1.68, X+1.80, 2.09), 0.022, "wood_light", 6, cls="wood"); guy(b, (s_*1.68, X+1.80, 2.08), (s_*2.2, X+2.9, 0)); [b.rod((s_*(X-0.03), y, -0.3), (s_*(X-0.03), y, zw), 0.025, "wood_light", 6, cap=False) for y in (-X+0.03, X-0.03)]; [guy(b, (s_*(X+0.1), y, zw), (s_*(X+1.1), y*1.35, 0)) for y in (-X-0.08, 0)]
    b.rod((0, 0, 0), (0, 0, zp+0.12), 0.035, "wood_light", 8, cls="wood"); b.ell((0.05, 0.05, 0.05), (0, 0, zp+0.14), "brass", 8, 6); b.slab(-X+0.05, X-0.05, -X+0.05, X-0.05, -0.05, 0.012, "polymer_green", cell=1.4, cls=None)
    b.seg = 0
    with b.face(0.55, -X+0.55, '+y', 0.012): f_table_folding(b, 1.6, 0.72); b.mark("loot", 0.55, 0.05, 0.75); f_mug(b, 0.5, -0.2, 0.74, "red"); f_lantern(b, 0.35, -0.22, 0.74)
    with b.at(0.62, -X+0.60, 0.752, 0, 90): f_mapwall(b, 0.8, 0.5, 31)
    with b.at(0.0, -X+0.50, 0.752, 8): f_radio(b, whip=0.8)
    with b.at(0.7, -0.55, 0.012, 170): f_stool(b)
    with b.at(-1.35, -1.15, 0.012, 75): f_crate(b, (0.9, 0.5, 0.4), "polymer_green"); b.mark("loot", 0, 0, 0.41)
    with b.at(-1.4, -1.1, 0.42, 92): f_crate(b, (0.7, 0.42, 0.3), "wood", rope=False, planks=2)
    hang_lamp(b, 0.5, -0.2, zp-0.32, 0.35, 0.8)
    a = b.nav(-0.7, X+2.6, 0, True); c = b.nav(-0.7, X, 0); d = b.nav(-0.7, 0.6, 0); e = b.nav(0.9, 0.6, 0); g_ = b.nav(-0.6, -0.55, 0); b.link(a, c, d, e); b.link(d, g_)
    b.mark("pos", -0.7, 0.2, 0, 0); b.mark("pos", 1.0, 1.0, 0, 0); b.mark("pos", -1.0, X+1.0, 0, 0)
    b.finish(required=["pos_1"], budget=5500, ao_dist=0.7)

def camo_net():
    b = Build("camo_net"); r = b.rnd; q = [-3.45, 0.0, 3.45]; Hh = [[2.45+r.uniform(-.08, .08), 2.85, 2.5+r.uniform(-.08, .08)], [2.8, 3.2, 2.75], [2.4+r.uniform(-.05, .1), 2.9, 2.5]]; P = {}
    for i, x in enumerate(q):
        for j, y in enumerate(q):
            x2, y2 = x+r.uniform(-.12, .12), y+r.uniform(-.12, .12); h = Hh[i][j]; P[i, j] = (x2, y2, h)
            if (i, j) != (1, 1): b.rod((x2+math.copysign(0.12, x2)*(abs(x) > 1), y2+math.copysign(0.12, y2)*(abs(y) > 1), -0.4), (x2, y2, h+0.06), 0.042, "wood_light" if (i+j) % 3 else "wood", 7, r2=0.032, cls="wood"); b.cyl(0.09, 0.03, (x2, y2, h+0.05), "wood", 8)
    def z(x, y):
        def seg_(v):
            for a in (0, 1):
                if v <= q[a+1] or a == 1: return a, (v-q[a])/(q[a+1]-q[a])
        i, fx = seg_(x); j, fy = seg_(y); cx, cy = max(0, min(1, fx)), max(0, min(1, fy)); a = (Hh[i][j]*(1-cx)+Hh[i+1][j]*cx)*(1-cy)+(Hh[i][j+1]*(1-cx)+Hh[i+1][j+1]*cx)*cy
        return a-0.62*cx*(1-cx)-0.62*cy*(1-cy)-0.55*max(0, abs(x)-3.45)-0.55*max(0, abs(y)-3.45)+0.05*math.sin(x*2.3+1)*math.cos(y*1.9)+0.03*math.sin(x*5+y*4)
    ex = lambda t: 4.02+0.16*math.sin(t*1.7+0.6)+0.10*math.sin(t*3.9)
    def ribbon(P_, w=0.014, m="canvas"):
        for a, c in zip(P_, P_[1:]):
            a, c = V(a), V(c); d = (c-a).normalized(); s_ = d.cross(V((0, 0, 1)))*w; b.poly([a-s_, c-s_, c+s_, a+s_], m, True)
    n = 13; m_ = 12
    for i in range(n):
        t = -3.9+7.8*i/(n-1); L = ex(t); xs = [-L+2*L*j/m_ for j in range(m_+1)]
        ribbon([(x+0.05*math.sin(t*3+x), t+0.05*math.sin(x*2+t), z(x, t)) for x in xs], m="polymer_green" if i % 2 else "canvas"); ribbon([(t+0.05*math.sin(x*2.2+t), x, z(t, x)) for x in xs], m="canvas" if i % 2 else "polymer_green")
    mats = ("leaf", "leaf_dark", "leaf_yellow", "polymer_green", "leaf", "leaf_dark", "canvas")
    for i in range(470):                                                     # scrim: irregular folded rags, denser over the middle
        x, y = r.uniform(-4.0, 4.0), r.uniform(-4.0, 4.0)
        if abs(x) > ex(y) or abs(y) > ex(x): continue
        s_ = r.uniform(.17, .34); a0 = r.uniform(0, 6.28); c = V((x, y, z(x, y)+r.uniform(-.05, .04))); tx, ty = r.uniform(-.5, .5), r.uniform(-.5, .5); k_ = r.choice((5, 5, 6)); pts = []
        for j in range(k_): a = a0+2*math.pi*j/k_; q_ = s_*r.uniform(.55, 1.15); dx, dy = q_*math.cos(a), q_*math.sin(a)*0.8; pts.append(c+V((dx, dy, tx*dx+ty*dy+r.uniform(-.04, .02))))
        b.poly(pts, r.choice(mats), True)
    for i in range(46):                                                      # rags hanging down round the edge
        t = r.uniform(-3.9, 3.9); L = ex(t)-0.05; x, y = r.choice(((t, L), (t, -L), (L, t), (-L, t))); c = V((x, y, z(x, y))); w = r.uniform(.06, .13); h = r.uniform(.22, .5); u = V((1, 0, 0)) if abs(y) > abs(x) else V((0, 1, 0)); b.poly([c-u*w, c+u*w, c+u*w*0.6-V((0, 0, h)), c-u*w*0.4-V((0, 0, h*1.15))], r.choice(mats[:4]), True)
    for (i, j), p_ in P.items():
        if (i, j) == (1, 1): continue
        d = V((p_[0], p_[1], 0)).normalized(); guy(b, (p_[0], p_[1], p_[2]+0.03), (p_[0]+d.x*1.35, p_[1]+d.y*1.35, 0))
    for d in ('+x', '+y'):                                                   # ridge ropes carry the free centre
        with b.face(0, 0, d): b.rod((0, -3.45, 2.83), (0, 0, 3.17), 0.014, "sandbag", 4, cap=False); b.rod((0, 0, 3.17), (0, 3.45, 2.83), 0.014, "sandbag", 4, cap=False)
    b.finish(budget=6500, ao_dist=0.5, verify_nav=False)

def helipad():
    b = Build("helipad"); S_ = 7.0; z = 0.12; r = b.rnd; E = S_+0.0; q = 0.55
    b.slab(-E, E, -E, E, -0.02, z, "concrete", cell=2.6, cls=None, edges=""); b.cbx(-E, E, -E, E, -0.8, z, "concrete")
    for d in FACE:                                                           # sloped shoulder that runs into the ground
        with b.face(0, 0, d): b.faces([([(-E, E, z), (E, E, z), (E+q*1.8, E+q*1.8, -0.35), (-E-q*1.8, E+q*1.8, -0.35)], (0, 0.4, 1))], "concrete_dark"); b.col("concrete").add([(-E, E, z), (E, E, z), (E+1, E+1, -0.35), (-E-1, E+1, -0.35), (-E, E, -0.8), (E, E, -0.8)], [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2), (0, 4, 5, 1)], None, b.M, True)
    ring = lambda r0, r1, m, zz, n=44: b.faces([([(r0*math.cos(a), r0*math.sin(a), zz), (r1*math.cos(a), r1*math.sin(a), zz), (r1*math.cos(c), r1*math.sin(c), zz), (r0*math.cos(c), r0*math.sin(c), zz)], (0, 0, 1)) for a, c in ((2*math.pi*i/n, 2*math.pi*(i+1)/n) for i in range(n))], m); rc = lambda x0, x1, y0, y1, m, zz: b.poly([(x0, y0, zz), (x1, y0, zz), (x1, y1, zz), (x0, y1, zz)], m)
    ring(4.75, 5.15, "yellow", z+0.004)
    for x in (-1.25, 1.25): rc(x-0.26, x+0.26, -1.9, 1.9, "white", z+0.005)
    rc(-0.99, 0.99, -0.26, 0.26, "white", z+0.005)
    for s_ in (-1, 1): rc(-6.7, 6.7, s_*6.6-0.1, s_*6.6+0.1, "white", z+0.004); rc(s_*6.6-0.1, s_*6.6+0.1, -6.5, 6.5, "white", z+0.004)
    for a in range(4):
        with b.at(0, 0, 0, 90*a+45): b.poly([(-0.45, 6.0, z+0.004), (0.45, 6.0, z+0.004), (0, 6.75, z+0.004)], "yellow")
    for i in range(1, 4): t = -7+3.5*i; rc(t-0.02, t+0.02, -E, E, "concrete_dark", z+0.0025); rc(-E, E, t-0.02, t+0.02, "concrete_dark", z+0.0025)
    for x, y, s_ in ((0.8, 2.6, 0.9), (-2.2, -0.8, 0.6), (3.2, -2.9, 0.75), (-3.4, 3.0, 0.5)): b.poly([(x+s_*r.uniform(.6, 1.1)*math.cos(2*math.pi*i/12), y+s_*r.uniform(.5, .9)*math.sin(2*math.pi*i/12), z+0.0033) for i in range(12)], "concrete_dark")
    for i in range(12):                                                      # edge lights
        x, y = [(-6.85, -6.85+3.425*j) for j in range(5)][i] if i < 5 else [(6.85, -6.85+3.425*j) for j in range(5)][i-5] if i < 10 else [(0, 6.85), (0, -6.85)][i-10]
        b.lathe([(0.13, 0), (0.12, 0.03), (0.07, 0.05), (0, 0.05)], (x, y, z), 'z', "metal_dark", 10); b.lathe([(0.06, 0.04), (0.055, 0.09), (0, 0.115)], (x, y, z), 'z', "light_amber" if i % 2 else "light_red", 9); [b.rod((x+dx*0.09, y+dy*0.09, z+0.03), (x-dx*0.09, y-dy*0.09, z+0.03+0.0), 0.006, "metal_worn", 3) for dx, dy in ((1, 0),)]; b.mark("lamp", x, y, z+0.1, rx=90)
    for x, y in ((-2.4, -2.9), (2.4, -2.9), (-2.4, 2.9), (2.4, 2.9)): b.lathe([(0.055, -0.012), (0.075, -0.012), (0.075, 0.012), (0.055, 0.012)], (x, y, z+0.014), 'z', "metal_worn", 9, True); b.cyl(0.10, 0.008, (x, y, z+0.004), "metal_dark", 10)
    grass(b, [(s_*(E+r.uniform(0.2, 0.7)), r.uniform(-7, 7), -0.05) for s_ in (-1, 1) for _ in range(7)]+[(r.uniform(-7, 7), s_*(E+r.uniform(0.2, 0.7)), -0.05) for s_ in (-1, 1) for _ in range(7)], 0.25, "leaf", 4, 0.12)
    b.finish(budget=3500, ao_dist=0.4, verify_nav=False)

def ammo_bunker():
    """Earth-covered magazine: concrete vault under a grassy mound, double steel doors in a headwall (+Y)."""
    b = Build("ammo_bunker"); F = 0.05; r = b.rnd; yf, yb = 4.0, -2.45; C = "concrete"; A = 1.85; t = 0.22
    Pi = [(-A, F), (-A, 1.15)]+[(A*math.cos(a), 1.15+1.62*math.sin(a)) for a in [math.pi*(1-i/8) for i in range(1, 8)]]+[(A, 1.15), (A, F)]; No = arch_normals(Pi); Po = [(x+nn[0]*t, z+nn[1]*t) for (x, z), nn in zip(Pi, No)]; n = len(Pi)-1; m = 5; ys = [yb+(yf-yb)*i/m for i in range(m+1)]; Q = []
    for i in range(n):
        for a, c in zip(ys, ys[1:]): Q.append(([(Pi[i][0], a, Pi[i][1]), (Pi[i+1][0], a, Pi[i+1][1]), (Pi[i+1][0], c, Pi[i+1][1]), (Pi[i][0], c, Pi[i][1])], (-No[i][0]-No[i+1][0], 0, -No[i][1]-No[i+1][1]), "plaster_c" if i in (0, n-1) else "plaster"))
        b.cextr([Pi[i], Pi[i+1], Po[i+1], Po[i]], 'y', yb, yf, "concrete")
    b.faces(Q, "plaster", None, sm=40); f = arch_top(Pi)
    b.clip_wall(yb-0.25, yb, [q[0] for q in Pi], [F, 1.15], f, [], "concrete_dark", "plaster", "concrete_dark", "concrete")
    b.slab(-A-t, A+t, yb-0.2, yf+0.2, FOUND, F, "concrete_dark", cell=1.6); b.extr([(yf+0.18, -0.9), (yf+0.18, F), (yf+0.95, F), (yf+2.1, -0.45), (yf+2.1, -0.9)], 'x', -1.7, 1.7, "concrete_dark", "concrete")
    # headwall with stepped shoulders, wing walls, double door
    top = arch_top([(-4.1, 0.75), (-3.45, 1.25), (-2.55, 2.75), (-2.1, 3.55), (2.1, 3.55), (2.55, 2.75), (3.45, 1.25), (4.1, 0.75)]); y0, y1 = yf, yf+0.35; W, Hd = 2.2, 2.35
    b.clip_wall(y0, y1, [-4.1, -3.45, -2.55, -2.1, 2.1, 2.55, 3.45, 4.1, 0], [-0.6, 1.2, 2.4], top, [(-W/2-0.06, W/2+0.06, -0.6, F+Hd+0.06)], C, "plaster", "concrete_dark", "concrete")
    cop = [(-4.2, 0.70), (-3.45, 1.28), (-2.55, 2.78), (-2.1, 3.58), (2.1, 3.58), (2.55, 2.78), (3.45, 1.28), (4.2, 0.70)]
    for a, c in zip(cop, cop[1:]): b.beam((a[0], (y0+y1)/2, a[1]), (c[0], (y0+y1)/2, c[1]), 0.50, 0.14, "concrete_dark", 0.025, up=(0, 0, 1), ext=0.03)
    for s_ in (-1, 1):
        b.extr([(y1-0.05, -0.8), (y1-0.05, 2.3), (y1+0.25, 2.3), (y1+0.95, 0.35), (y1+0.95, -0.8)], 'x', *sorted((s_*1.85, s_*2.15)), C, "concrete", bev=0.02)
        with b.at(0, y1+0.001, 0): b.stripes(*sorted((s_*1.20, s_*1.42)), F, F+2.35, 0.0, pitch=0.40)
    b.bx(-1.75, 1.75, y1-0.02, y1+0.55, F+2.62, F+2.76, "concrete_dark", 0.02, "concrete"); b.poly([(0.32, y1+0.004, 3.08), (0, y1+0.004, 2.80), (-0.32, y1+0.004, 3.08), (0, y1+0.004, 3.36)], "orange"); b.poly([(0.27, y1+0.007, 3.08), (0, y1+0.007, 2.845), (-0.27, y1+0.007, 3.08), (0, y1+0.007, 3.315)], "white")
    b.poly([(0.10*math.cos(a), y1+0.010, 3.07+0.10*math.sin(a)) for a in [-2*math.pi*i/10 for i in range(10)]], "black"); [b.poly([(0.03*math.cos(a)*1.0+0.0-0.035*math.sin(a), y1+0.012, 3.07+0.03*math.sin(a)+0.035*math.cos(a)), (0.21*math.cos(a), y1+0.012, 3.07+0.17*math.sin(a)), (0.03*math.cos(a)+0.035*math.sin(a), y1+0.012, 3.07+0.03*math.sin(a)-0.035*math.cos(a))], "black", True) for a in (0.3, 0.9, 1.57, 2.25, 2.85)]
    with b.face(0, (y0+y1)/2, '+y', F): b.door2(W, Hd, 0.35, "steel", "out", mat="paint_dark", stripe=True)
    with b.face(1.62, y1, '+y'): f_bulkhead(b, 0, 0, 2.2); stain(b, 0.8, 1.6, 0.9, 0.9); damp(b, -0.4, 2.3, -0.02, 0.24)
    with b.face(-1.62, y1, '+y'): f_extinguisher(b, 0, 0.0, F+0.75, 0); stain(b, -0.9, 1.7, 0.8, 0.9); damp(b, -2.3, 0.4, -0.02, 0.24)
    # mound
    def H(x, y):
        dx, dy = max(0, abs(x)-1.25)/2.95, max(0, -y-2.0)/3.1; d = (dx**2.2+dy**2.2)**(1/2.2); h = 3.42*(1-d**1.32)
        return max(-0.7, h+(0.07*math.sin(x*1.9+y*1.3)+0.05*math.sin(y*2.7-x))*min(1, max(0, h)))
    X_ = [-4.55, -4.1, -3.65, -3.2, -2.75, -2.3, -1.85, -1.3, -0.65, 0, 0.65, 1.3, 1.85, 2.3, 2.75, 3.2, 3.65, 4.1, 4.55]; Y_ = [-5.5, -5.0, -4.5, -4.0, -3.5, -3.0, -2.45, -1.8, -1.1, -0.4, 0.3, 1.0, 1.7, 2.4, 3.1, yf+0.02]
    turf(b, X_, Y_, H, 0.16)
    xs = [-4.55, -3.65, -2.75, -1.85, -0.65, 0.65, 1.85, 2.75, 3.65, 4.55]; yc = [-5.5, -4.6, -3.4, -2.2, 0.8, yf]; P = [(x, y, H(x, y)) for x in xs for y in yc]; ny = len(yc); fs = [(i*ny+j, (i+1)*ny+j, (i+1)*ny+j+1, i*ny+j+1) for i in range(len(xs)-1) for j in range(ny-1)]; b.col("earth").add(P, fs, None, b.M, False)
    grass(b, [(x, y, H(x, y)-0.03) for x, y in ((r.uniform(-3.9, 3.9), r.uniform(-4.9, 3.6)) for _ in range(60))], 0.32, "leaf", 5, 0.18); grass(b, [(x, y, H(x, y)-0.03) for x, y in ((r.uniform(-3.9, 3.9), r.uniform(-4.9, 3.6)) for _ in range(90))], 0.26, "leaf_yellow", 4, 0.2); rocks(b, 9, lambda q: (lambda x, y: V((x, y, H(x, y))))(q.uniform(-3.8, 3.8), q.uniform(-4.8, 3.4)), 0.08, 0.2)
    for y in (-0.8, 2.2): zt = H(0, y); b.cyl(0.13, 0.75, (0, y, zt+0.25), "metal_worn", 10, cls="metal"); b.lathe([(0.24, 0.58), (0.25, 0.64), (0, 0.80)], (0, y, zt), 'z', "metal_worn", 10); b.cyl(0.12, 0.03, (0, y, 2.77), "black", 10); b.lathe([(0.12, 2.74), (0.17, 2.74), (0.17, 2.79), (0.12, 2.79)], (0, y, 0), 'z', "metal_worn", 10, True)
    # inside: racks and stacks
    b.seg = 0; b.poly([(-0.72, yb+0.6, F+0.004), (-0.66, yb+0.6, F+0.004), (-0.66, yf, F+0.004), (-0.72, yf, F+0.004)], "yellow"); b.poly([(0.66, yb+0.6, F+0.004), (0.72, yb+0.6, F+0.004), (0.72, yf, F+0.004), (0.66, yf, F+0.004)], "yellow")
    k_ = 0
    for s_ in (-1, 1):
        for i, y in enumerate((-1.55, 0.05, 1.65)):
            with b.at(s_*1.28, y, F, 90): b.box((1.45, 0.8, 0.10), (0, 0, 0.05), "wood_light"); b.cbx(-0.72, 0.72, -0.4, 0.4, 0, 0.1, "wood")
            hh = (3, 2, 1)[(i+(s_ > 0)) % 3]
            for j in range(hh):
                for q in (-0.36, 0.36):
                    if j == hh-1 and q > 0 and (i+j) % 2: continue
                    with b.at(s_*(1.27+r.uniform(-.02, .02)), y+q, F+0.10+0.405*j, 90*(1 if s_ < 0 else -1)+r.uniform(-2, 2)): f_crate(b, (0.66, 0.72, 0.40), "polymer_green" if (i+j+(s_ > 0)) % 3 else "wood", rope=False, planks=2)
            b.mark("loot", s_*1.25, y-0.36, F+0.11+0.405*hh)
    for i in range(4):                                                       # a row of standing shells against the back wall
        x = -0.48+0.32*i; b.lathe([(0, 0), (0.075, 0), (0.078, 0.02), (0.078, 0.42), (0.070, 0.56), (0.045, 0.70), (0.018, 0.78), (0, 0.79)], (x, yb+0.22, F), 'z', "polymer_green", 12, mats=["brass"]*2+["polymer_green", "yellow", "polymer_green", "metal", "metal"])
    b.cbx(-0.6, 0.6, yb+0.10, yb+0.34, F, F+0.75, "metal"); f_poster(b, 0.0, yb, F+1.75, 0, 0.5, 0.68, "yellow", "boss")
    for y in (-1.2, 1.6): f_tubelight(b, 0, y, 2.77, 90, 1.2)
    b.seg = 1
    o = b.nav(0, yf+2.0, 0, True); d = b.nav(0, (y0+y1)/2, F); a_ = b.nav(0, 1.8, F); c_ = b.nav(0, -1.0, F); b.link(o, d, a_, c_)
    b.mark("pos", 0, 2.6, F, 0); b.mark("pos", 0, -1.6, F, 0); b.mark("pos", 1.45, yf+2.0, 0, 0); b.mark("pos", -1.45, yf+2.0, 0, 0)
    b.finish(required=["door_1", "door_2"], pivots=["door_1", "door_2"], budget=9500, ao_dist=1.2)

def fuel_tank():
    """Horizontal storage tank on concrete saddles, long axis Y."""
    b = Build("fuel_tank", 2); r = b.rnd; zc = 1.72; RR = 1.25; L = 3.02; C = "concrete"
    b.slab(-1.5, 1.5, -3.5, 3.5, -0.9, 0.10, C, cell=1.5)
    for y in (-2.0, 0.0, 2.0):
        P = [(-1.05, 0.05), (1.05, 0.05), (1.05, 0.95)]+[((RR+0.02)*math.sin(a), zc-(RR+0.02)*math.cos(a)) for a in [R(52-26*i) for i in range(5)]]+[(-1.05, 0.95)]; b.extr(P, 'y', y-0.19, y+0.19, C, bev=0.02); b.cbx(-1.05, 1.05, y-0.19, y+0.19, 0.05, 0.6, "concrete")
    prof = [(0, -L-0.30), (0.45, -L-0.27), (0.85, -L-0.17), (1.12, -L-0.03), (RR, -L+0.14)]; ys = [-2.0, -1.0, 0.0, 1.0, 2.0]; pf = list(prof); ms = ["paint_light"]*4
    for y in ys: pf += [(RR, y-0.02), (RR+0.012, y-0.012), (RR+0.012, y+0.012), (RR, y+0.02)]; ms += ["paint_light"]*4
    pf += [(a, -h) for a, h in prof[::-1]]; ms += ["paint_light"]*5; b.lathe(pf, (0, 0, zc), 'y', "paint_light", 28, mats=ms); b.crod((0, -L-0.12, zc), (0, L+0.12, zc), RR, "metal", 12)
    for y0, y1, m in ((-0.62, -0.38, "red"), (0.38, 0.62, "red")): b.lathe([(RR+0.004, y0), (RR+0.004, y1)], (0, 0, zc), 'y', m, 28)
    # rust runs below the seams and the manhole
    for i in range(16):
        y = r.choice(ys)+r.uniform(-.06, .06); s_ = r.choice((-1, 1)); a0 = r.uniform(R(15), R(80)); a1 = a0+r.uniform(R(12), R(48)); w = r.uniform(.02, .06); P = [(s_*(RR+0.006)*math.sin(a0+(a1-a0)*j/3), y+q*w*(1-j/3.4), zc+(RR+0.006)*math.cos(a0+(a1-a0)*j/3)) for j in range(4) for q in (-1, 1)]
        for j in range(3): b.faces([([P[2*j], P[2*j+1], P[2*j+3], P[2*j+2]], (s_*math.sin(a0), 0, math.cos(a0)))], "rust")
    # top: manhole, vents, dip hatch, walkway plank with rail
    b.lathe([(0.30, RR-0.06), (0.30, RR+0.16), (0.36, RR+0.16), (0.36, RR+0.20), (0, RR+0.24)], (0, 1.45, zc), 'z', "metal_worn", 18); [b.cyl(0.016, 0.03, (0.33*math.cos(a), 1.45+0.33*math.sin(a), zc+RR+0.215), "metal_dark", 6) for a in [2*math.pi*i/8 for i in range(8)]]; b.pipe([(-0.12, 1.45, zc+RR+0.23), (-0.10, 1.45, zc+RR+0.30), (0.10, 1.45, zc+RR+0.30), (0.12, 1.45, zc+RR+0.23)], 0.012, "metal_dark", 5)
    b.pipe([(0, -1.4, zc+RR-0.05), (0, -1.4, zc+RR+0.62), (0, -1.33, zc+RR+0.72), (0, -1.2, zc+RR+0.72), (0, -1.13, zc+RR+0.62), (0, -1.13, zc+RR+0.55)], 0.045, "metal_worn", 9); b.cyl(0.08, 0.10, (0, -1.13, zc+RR+0.52), "metal_dark", 10); b.lathe([(0.11, RR-0.02), (0.11, RR+0.12), (0.13, RR+0.12), (0.13, RR+0.16), (0, RR+0.17)], (0, 0.75, zc), 'z', "brass", 12)
    b.bx(0.22, 0.62, -2.4, 2.4, zc+RR-0.10, zc+RR-0.04, "metal_worn", 0.01, "metal"); [b.bx(0.30, 0.62, y-0.03, y+0.03, zc+RR-0.32, zc+RR-0.08, "metal_dark") for y in (-1.8, 0, 1.8)]; b.rail((0.62, -2.4, zc+RR-0.04), (0.62, 2.4, zc+RR-0.04), 0.85, "yellow", 0.018, post=1.6)
    with b.face(0.95, 1.9, '+x'):                                            # ladder on the right side
        for x in (-0.21, 0.21): b.pipe([(x, 0.62, 0.05), (x, 0.42, 1.8), (x, -0.10, zc+RR+0.05), (x, -0.36, zc+RR+0.85)], 0.022, "yellow", 6)
        for i in range(9): q = (i+.6)/9.6; z = 0.05+q*(zc+RR); y = 0.62-0.20*min(1, z/1.8)-0.52*max(0, (z-1.8)/(zc+RR-1.75)); b.rod((-0.21, y, z), (0.21, y, z), 0.014, "yellow", 6, cap=False)
    # valve gear at the +Y end
    y = L+0.24; b.lathe([(0, 0), (0.17, 0), (0.17, 0.05), (0.09, 0.06), (0.09, 0.16)], (0, y-0.02, zc-0.75), 'y', "metal_worn", 14); b.pipe([(0, y+0.10, zc-0.75), (0, y+0.20, zc-0.75), (0, y+0.26, zc-0.82), (0, y+0.26, 0.38), (0.10, y+0.26, 0.30), (0.85, y+0.26, 0.30), (0.95, y+0.24, 0.36), (0.95, y+0.10, 0.44)], 0.062, "metal_worn", 10)
    b.cyl(0.10, 0.16, (0, y+0.26, 0.66), "metal_dark", 10); valve_wheel(b, (0, y+0.44, 0.66), 0.13, 'y'); b.rod((0, y+0.26, 0.66), (0, y+0.44, 0.66), 0.018, "metal", 6); b.cyl(0.09, 0.14, (0.55, y+0.26, 0.30), "metal_dark", 10, 'x'); b.rod((0.55, y+0.26, 0.30), (0.55, y+0.26, 0.56), 0.016, "metal", 6); valve_wheel(b, (0.55, y+0.26, 0.56), 0.11, 'z')
    b.cyl(0.085, 0.10, (-0.42, y+0.04, zc-0.25), "metal_worn", 12, 'y'); b.cyl(0.072, 0.012, (-0.42, y+0.09, zc-0.25), "white", 12, 'y'); b.beam((-0.42, y+0.10, zc-0.25), (-0.38, y+0.10, zc-0.21), 0.006, 0.008, "red", up=(0, 1, 0)); b.rod((0.62, y+0.06, zc-0.60), (0.62, y+0.06, zc+0.60), 0.020, "glass", 6); [b.box((0.06, 0.16, 0.06), (0.62, y-0.0, zc+q), "brass", 0.01) for q in (-0.60, 0.60)]; b.rod((0.62, y+0.06, zc-0.60), (0.62, y+0.06, zc+0.10), 0.012, "orange", 5); b.box((0.46, 0.05, 0.46), (0, y+0.035, zc+0.38), "metal_worn", 0.01, rot=(0, 45, 0))
    with b.at(0, y+0.064, zc+0.38): b.poly([(0.26, 0, 0), (0, 0, -0.26), (-0.26, 0, 0), (0, 0, 0.26)], "red"); b.poly([(0.07, 0.004, -0.12), (-0.07, 0.004, -0.12), (-0.10, 0.004, 0.0), (-0.03, 0.004, 0.05), (0.0, 0.004, 0.17), (0.04, 0.004, 0.06), (0.10, 0.004, 0.02)], "white")
    b.pipe([(-0.95, 2.9, zc-0.80), (-1.15, 3.05, 0.55), (-1.25, 3.1, 0.12)], 0.010, "green", 4); b.rod((-1.25, 3.1, 0.35), (-1.25, 3.1, 0.05), 0.018, "copper", 6)
    with b.at(-1.12, 3.05, 0.10, 0): f_bucket(b, 0, 0.18, 0, "red", 0, "dirt")
    for x, y_, q in ((0.4, 3.3, 0.34), (-0.2, 3.25, 0.22)): b.poly([(x+q*r.uniform(.6, 1.1)*math.cos(2*math.pi*i/10), min(3.49, y_+q*0.8*r.uniform(.6, 1.0)*math.sin(2*math.pi*i/10)), 0.1035) for i in range(10)], "black")
    grass(b, [(s_*r.uniform(1.52, 1.62), r.uniform(-3.4, 3.4), -0.03) for s_ in (-1, 1) for _ in range(6)], 0.25, "leaf", 4, 0.08)
    b.finish(budget=5500, ao_dist=0.6, verify_nav=False)

def radar():
    """Air-search radar: equipment cabin on a pad with a rotating lattice reflector (`dish` spins about Z)."""
    b = Build("radar"); r = b.rnd; F = 0.42; X, Y = 1.75, 2.1; t = 0.10; H = 2.45; G = "paint"; ZT = F+H; C = "concrete"
    b.slab(-2.5, 2.5, -2.6, 2.9, -0.9, 0.08, C, cell=1.8); b.bx(-X, X, -Y, Y, F-0.14, F, "metal_dark", 0.01, "metal"); b.poly([(-X+t, -Y+t, F+0.004), (X-t, -Y+t, F+0.004), (X-t, Y-t, F+0.004), (-X+t, Y-t, F+0.004)], "rubber")
    for x in (-1, 1):
        b.bx(x*1.1-0.10, x*1.1+0.10, -Y-0.15, Y+0.15, F-0.30, F-0.14, "metal_dark", 0.01)
        for y in (-1, 1): b.cyl(0.17, 0.05, (x*1.1, y*1.75, 0.105), "metal_dark", 12); b.rod((x*1.1, y*1.75, 0.1), (x*1.1, y*1.75, F-0.28), 0.06, "metal_worn", 9)
    b.wall('x', -X, X, Y-t/2, t, F, ZT, [DOOR(0.75, 1.15, 2.2, "steel", "out", slot=True, mat="paint")], G, "paint_light", '+y', cls="metal", cell=1.8); b.wall('x', -X, X, -Y+t/2, t, F, ZT, [], G, "paint_light", '-y', cls="metal", cell=1.8)
    b.wall('y', -Y+t, Y-t, -X+t/2, t, F, ZT, [WIN(0.75, 1.0, 1.0, 1.75, frame="metal_dark", sill=None, mull=0, wd=0.6)], G, "paint_light", '-x', cls="metal", cell=1.8, edges=""); b.wall('y', -Y+t, Y-t, X-t/2, t, F, ZT, [], G, "paint_light", '+x', cls="metal", cell=1.8, edges="")
    b.slab(-X-0.04, X+0.04, -Y-0.04, Y+0.04, ZT, ZT+0.10, G, "paint_light", G, cls="metal", cell=1.8)
    for d, w, sk in (('+y', X, (0.75,)), ('-y', X, ()), ('+x', Y, ()), ('-x', Y, (0.75,))):              # pressed ribs, corner posts, warning band
        with b.face(0, 0, d):
            q = (Y if d[1] == 'y' else X)
            for i in range(9):
                x = -w+0.18+(2*w-0.36)*i/8
                if any(abs(x-(a if d == '+y' else a)) < (0.68 if d == '+y' else 0.58) for a in sk): continue
                b.box((0.06, 0.03, H-0.35), (x, q+0.012, F+H/2), G, 0.008)
            b.box((2*w+0.03, 0.03, 0.09), (0, q+0.014, ZT-0.05), G, 0.008); b.box((2*w+0.03, 0.03, 0.12), (0, q+0.014, F+0.03), "metal_dark", 0.008) if d != '+y' else None
    for x in (-1, 1): [b.box((0.10, 0.10, H+0.12), (x*(X-0.03), y*(Y-0.03), F+H/2), G, 0.02) for y in (-1, 1)]
    # steps, platform and rail
    b.bx(0.05, 1.45, Y, Y+0.95, F-0.05, F, "metal_worn", 0.01, "metal")
    for x in (0.10, 1.40): b.rod((x, Y+0.90, -0.1), (x, Y+0.90, F), 0.025, "metal_dark", 6)
    with b.mat4(T(0.75, Y+0.95+0.56, 0.0, 180)): b.stairs(F, 1.2, 0.28, 0.15, "metal_worn", "metal", under="metal_dark")
    b.rail((1.42, Y+0.05, F), (1.42, Y+0.92, F), 0.95, "yellow", 0.018, post=0.9)
    # inside: console, rack, chair
    b.seg = 0
    with b.face(-0.15, -Y+t+0.44, '+y', F): f_console(b, 2.4, 5, 3, 1.25, "polymer_green", "metal_worn"); b.mark("terminal", -0.4, 0.44, 0.80); b.mark("loot", 0.9, 0.22, 0.79); f_mug(b, 0.75, 0.25, 0.775, "white"); f_papers(b, -1.05, 0.26, 0.775)
    with b.face(X-t-0.37, 0.30, '-x', F): f_rack(b, 1.95, 0.62, 0.66, 3, "paint_light")
    with b.at(-0.35, -0.55, F, 200): f_office_chair(b)
    with b.at(-1.40, 1.55, F, -90): b.box((0.55, 0.36, 0.55), (0, 0, 0.275), "polymer_green"); b.cbox((0.55, 0.36, 0.55), (0, 0, 0.275), "metal"); b.mark("loot", 0, 0, 0.56)
    f_poster(b, -X+t, -0.55, F+1.65, -90, 0.42, 0.56, "plaster_c", "sun"); f_clock(b, 0.2, -Y+t, F+2.05, 0, 0.14)
    f_tubelight(b, 0, -0.4, ZT, 0, 1.2); b.seg = 1
    with b.face(-0.12, Y, '+y', F): f_bulkhead(b, 0, 0.03, 2.05)
    # roof: pedestal with bracing, cable ladder, AC unit, warning light
    zr = ZT+0.10; ac_box(b, -1.15, 1.35, zr); zd = zr+1.32
    b.box((1.5, 1.5, 0.10), (0, -0.35, zr+0.05), "metal_dark", 0.02); b.lathe([(0.52, 0.10), (0.50, 0.16), (0.34, 0.95), (0.46, 1.02), (0.46, 1.20), (0, 1.20)], (0, -0.35, zr), 'z', "metal_worn", 18); b.crod((0, -0.35, zr), (0, -0.35, zd), 0.42, "metal", 8)
    for a in range(4):
        a = R(45+90*a); b.beam((1.0*math.cos(a), -0.35+1.0*math.sin(a), zr+0.05), (0.40*math.cos(a), -0.35+0.40*math.sin(a), zr+0.92), 0.07, 0.07, "metal_dark", 0.01)
    b.pipe([(0.45, -0.7, zr+0.2), (0.8, -1.2, zr+0.12), (0.8, -Y-0.05, zr+0.08), (0.8, -Y-0.08, zr-0.1), (0.8, -Y-0.08, 0.35), (1.0, -Y-0.25, 0.12), (1.6, -Y-0.35, 0.11)], 0.035, "rubber", 7)
    b.rod((-1.45, -1.8, zr), (-1.45, -1.8, zr+1.1), 0.02, "metal_worn", 6); b.lathe([(0.05, 1.08), (0.055, 1.18), (0, 1.23)], (-1.45, -1.8, zr), 'z', "light_red", 9); b.mark("lamp", -1.45, -1.8, zr+1.15, rx=90)
    # the reflector: parabolic cylinder of tubes with horizontal slats, feed horn on a boom, counterweight
    with b.node("dish", (0, -0.35, zd)):
        with b.at(0, -0.35, zd):
            b.lathe([(0, -0.10), (0.40, -0.10), (0.40, 0.06), (0.24, 0.14), (0.24, 0.55), (0, 0.55)], (0, 0, 0), 'z', "metal_dark", 16); b.box((0.62, 0.74, 0.46), (0, -0.02, 0.50), G, 0.04); [b.box((0.03, 0.5, 0.3), (sx*0.32, 0, 0.5), "metal_worn", 0.008) for sx in (-1, 1)]
            W2, z0, z1 = 2.75, 0.55, 2.75; dep = lambda x: -0.62+0.62*(x/W2)**2*1.05; lean = lambda z: 0.10*((z-(z0+z1)/2)/1.1)**2*1.6
            pt = lambda x, z: V((x, dep(x)+lean(z)+0.28, z)); nx = 8; xs = [-W2+2*W2*i/nx for i in range(nx+1)]; zs = [z0+(z1-z0)*i/4 for i in range(5)]
            for z in (z0, z1, zs[2]): b.pipe([pt(x, z) for x in xs], 0.030 if z != zs[2] else 0.024, "metal", 6)
            for i, x in enumerate(xs): b.pipe([pt(x, z) for z in zs], 0.026 if i in (0, nx) else 0.020, "metal", 5)
            for j in range(17):                                              # slats
                z = z0+(z1-z0)*(j+.5)/17
                for a, c in zip(xs, xs[1:]): b.beam(pt(a, z)+V((0, 0.02, 0)), pt(c, z)+V((0, 0.02, 0)), 0.006, 0.040, "metal_worn", up=(0, 0, 1))
            for sx in (-1, 1):                                               # back frame
                for z in (z0+0.12, z1-0.25): b.rod((sx*0.22, -0.15, 0.62), pt(sx*1.37, z)-V((0, 0.02, 0)), 0.024, "metal_dark", 6, cap=False)
                b.rod(pt(sx*2.06, z0+0.1), pt(sx*1.37, z1-0.2)-V((0, 0.03, 0)), 0.018, "metal_dark", 5, cap=False)
            b.rod((0, -0.20, 0.70), (0, -0.36, 2.72), 0.045, "metal_dark", 8)
            for sx in (-1, 1): b.rod((sx*0.16, 0.30, 0.42), (sx*0.10, 1.98, 1.25), 0.024, "metal_dark", 6, cap=False)
            b.pipe([(0, 0.30, 0.62), (0, 1.2, 0.86), (0, 1.95, 1.30), (0, 1.98, 1.50)], 0.045, "copper", 8); b.box((0.52, 0.30, 0.26), (0, 1.94, 1.62), "white", 0.03, taper=(1, 1)); b.box((0.46, 0.02, 0.20), (0, 1.785, 1.62), "black")
            b.box((0.85, 0.30, 0.34), (0, -0.78, 0.44), "metal_worn", 0.03); [b.beam((sx*0.25, -0.30, 0.44), (sx*0.25, -0.70, 0.44), 0.07, 0.10, "metal_dark") for sx in (-1, 1)]
            with b.at(0, -0.932, 0.44): b.stripes(-0.40, 0.40, -0.14, 0.14, 0, pitch=0.26, face=-1)
    b.crod((0, -0.35, zd), (0, -0.35, zd+0.75), 0.38, "metal", 8)
    o = b.nav(0.75, Y+2.9, 0, True); s0 = b.nav(0.75, Y+1.75, 0); s1 = b.nav(0.75, Y+0.5, F); d = b.nav(0.75, Y-t/2, F); a_ = b.nav(0.55, 1.15, F); c_ = b.nav(-0.35, 0.35, F); b.link(o, s0, s1, d, a_, c_)
    b.mark("pos", 0.0, 1.0, F, 0); b.mark("pos", -0.7, 0.1, F, 180); b.mark("pos", -0.9, Y+0.9, 0.08, 0)
    b.finish(required=["door_1", "dish", "terminal_1"], pivots=["door_1", "dish"], budget=9500, ao_dist=0.9)

def checkpoint_booth():
    b = Build("checkpoint_booth"); r = b.rnd; X = 1.08; t = 0.10; F = 0.10; H = 2.42; ZT = F+H; i_ = X-t
    b.slab(-X-0.12, X+0.12, -X-0.12, X+0.12, -0.8, F, "concrete", cell=1.3)
    b.wall('x', -X, X, X-t/2, t, F, ZT, [DOOR(-0.32, 1.15, 2.2, "wood", "out", mat="paint_light", glass=True)], "white", "plaster_b", '+y', cls="wood", cell=1.4, base=(0.9, "white")); b.wall('x', -X, X, -X+t/2, t, F, ZT, [WIN(0, 1.5, 0.95, 1.95, frame="white", mull=1, sill="wood_light", wd=0.86)], "white", "plaster_b", '-y', cls="wood", cell=1.4)
    for sx, d in ((-1, '-x'), (1, '+x')): b.wall('y', -i_, i_, sx*(X-t/2), t, F, ZT, [WIN(-0.18, 1.1, 0.95, 1.95, frame="white", mull=0, sill="wood_light", wd=0.55)], "white", "plaster_b", d, cls="wood", cell=1.4, edges="")
    for d, x0, x1 in (('-y', -X, X), ('+x', -X, X), ('-x', -X, X), ('+y', -X, -0.32-0.64), ('+y', -0.32+0.64, X)):       # barber stripes round the skirt
        with b.face(0, 0, d):
            if d == '+y': x0, x1 = -x1, -x0
            b.stripes(*((x0, x1) if d != '+y' else (-x1, -x0)), F+0.10, F+0.72, X+0.008, "red", "white", pitch=0.46) if abs(x1-x0) > 0.1 else None
    for sx in (-1, 1): [b.box((0.09, 0.09, H), (sx*(X-0.02), sy*(X-0.02), F+H/2), "red", 0.015) for sy in (-1, 1)]
    # roof with overhang
    b.box((3.0, 3.0, 0.10), (0, 0.12, ZT+0.05), "wood_light", 0.01, "wood"); b.box((3.1, 3.1, 0.05), (0, 0.12, ZT+0.125), "metal_dark", 0.01); [b.box((3.12 if d[1] == 'y' else 0.05, 0.05 if d[1] == 'y' else 3.12, 0.14), {'+y': (0, 1.67, ZT+0.08), '-y': (0, -1.43, ZT+0.08), '+x': (1.55, 0.12, ZT+0.08), '-x': (-1.55, 0.12, ZT+0.08)}[d], "red", 0.01) for d in FACE]
    roof_vent(b, 0.6, 0.5, ZT+0.15, 0.8)
    f_flood(b, -1.1, -1.05, ZT+0.15, 160, -22, 0.75); b.lathe([(0.09, 0), (0.09, 0.03), (0.07, 0.04), (0.075, 0.13), (0, 0.17)], (0.9, -0.9, ZT+0.15), 'z', "orange", 10, mats=["metal_dark"]*2+["light_amber"]*2)
    with b.at(-0.32, X, 0): b.apron(1.4, F, 0.35, slope=1.8)
    b.seg = 0                                                                # inside
    b.box((1.9, 0.44, 0.04), (0, -i_+0.23, F+0.83), "wood_light"); b.cbx(-0.95, 0.95, -i_, -i_+0.45, F+0.76, F+0.85, "wood"); [b.box((0.04, 0.38, 0.30), (x, -i_+0.21, F+0.66), "wood_light") for x in (-0.7, 0.7)]
    f_phone(b, -0.62, -i_+0.22, F+0.85, 15); f_mug(b, 0.62, -i_+0.16, F+0.85, "green"); f_papers(b, 0.18, -i_+0.24, F+0.851); f_donut(b, 0.80, -i_+0.28, F+0.85); b.mark("loot", -0.25, -i_+0.25, F+0.86)
    with b.at(0.76, 0.36, F, 0): f_stool(b, "wood", 0.60)
    f_poster(b, i_, 0.72, F+1.6, 90, 0.34, 0.46, "white", "wanted")
    with b.face(0.72, i_-0.10, '-y', F): b.box((0.32, 0.16, 0.42), (0, 0, 0.28), "metal_worn"); [b.box((0.03, 0.02, 0.32), (-0.12+0.06*i, 0.085, 0.28), "light_red" if 0 < i < 4 else "metal_dark") for i in range(5)]
    with b.at(0, 0, ZT, 0, -90): f_bulkhead(b, 0, 0, 0)
    b.seg = 1
    with b.face(0.62, X, '+y'): f_bulkhead(b, 0, 0.0, F+2.0); b.box((0.30, 0.02, 0.40), (0.0, 0.012, F+1.35), "wood_light"); [b.poly([(0.11-0.02*i, 0.024+0.001*i, F+1.22), (0.11-0.02*i, 0.024+0.001*i, F+1.50-0.03*i), (-0.10, 0.024+0.001*i, F+1.50-0.03*i), (-0.10, 0.024+0.001*i, F+1.22)], "white") for i in range(1)]
    o = b.nav(-0.32, X+1.7, 0, True); d = b.nav(-0.32, X-t/2, F); a_ = b.nav(-0.28, 0.12, F); b.link(o, d, a_)
    b.mark("pos", -0.25, 0.05, F, 180); b.mark("pos", 0.95, X+1.0, 0, 0); b.mark("pos", -1.5, X+1.1, 0, 0)
    b.finish(required=["door_1", "pos_1"], pivots=["door_1"], budget=5500, ao_dist=0.6)

# ---------------------------------------------------------------------------------------------- field fortifications (length along X)
def bag_path(pts, rad=0.35):
    """Polyline with rounded corners -> (length, fn(s from -L/2) -> (x, y, yaw))."""
    P = [V((x, y, 0)) for x, y in pts]; Q = [P[0]]
    for a, c, e in zip(P, P[1:], P[2:]):
        u, w = (a-c).normalized(), (e-c).normalized(); p0, p2 = c+u*rad, c+w*rad; Q += [p0.lerp(c, t).lerp(c.lerp(p2, t), t) for t in (0, .25, .5, .75, 1)]
    Q.append(P[-1]); L = [0]
    for a, c in zip(Q, Q[1:]): L.append(L[-1]+(c-a).length)
    def fn(s_):
        s_ += L[-1]/2; i = max(0, min(len(L)-2, sum(1 for q in L if q <= s_)-1)); t = (s_-L[i])/max(1e-6, L[i+1]-L[i]); p = Q[i].lerp(Q[i+1], t); d = Q[i+1]-Q[i]; return p.x, p.y, math.degrees(math.atan2(d.y, d.x))
    return L[-1], fn
def bag_wall(b, L, layers=(2, 2, 2, 1, 1, 1), path=None, H=0.185, bagL=0.62, bagW=0.38, gap=None, closed=False, n=None, low=2, core=True, htop=None):
    """Sandbag breastwork with a dirt core (no light gaps) and a simple prism as collision."""
    for i, q in enumerate(layers): bag_run(b, L, [q], H, bagL, bagW, path=path, gap=(lambda a, c, _, i=i: gap(a, c, i)) if gap else None, base=H*i, lite=i < low, c0=i)
    fn = path or (lambda s_: (s_, 0.0, 0.0)); m = n or max(1, round(L/1.3)); w0, w1 = 0.36 if layers[0] == 2 else 0.18, 0.17; zt = len(layers)*H-0.03 if htop is None else htop
    for i in range(m):
        a, c = -L/2+L*i/m, -L/2+L*(i+1)/m; (x0, y0, r0), (x1, y1, r1) = fn(a), fn(c); z1 = zt; u0 = V((math.cos(R(r0)), math.sin(R(r0)), 0))*(0.13 if i == 0 else 0); u1 = V((math.cos(R(r1)), math.sin(R(r1)), 0))*(0.13 if i == m-1 else 0)
        if gap and gap(a+0.05, c-0.05, len(layers)-1): z1 = zt-2*H
        def ring(x, y, r_, z): w = w0+(w1-w0)*min(1, max(0, z)/zt); nx, ny = -math.sin(R(r_)), math.cos(R(r_)); return V((x-nx*w, y-ny*w, z)), V((x+nx*w, y+ny*w, z))
        A, B, C_, D = ring(x0, y0, r0, -0.3), ring(x1, y1, r1, -0.3), ring(x0, y0, r0, z1), ring(x1, y1, r1, z1); vs = [*A, *B, *C_, *D]; fs = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5), (0, 1, 5, 4), (2, 3, 7, 6)]
        b.col("earth").add(vs, fix(vs, fs), None, b.M)
        if core:
            q = [v+(u0 if j in (0, 1, 4, 5) else -u1) for j, v in enumerate(vs)]
            for j in range(0, 8, 2): m_ = (q[j]+q[j+1])/2; q[j] = m_+(q[j]-m_)*0.62; q[j+1] = m_+(q[j+1]-m_)*0.62
            for j in (4, 5, 6, 7): q[j] = q[j]-V((0, 0, 0.10))
            b.v.add(q, fix(q, fs), "dirt", b.M, True, 38, 0.0)
def fix(vs, fs):
    """Consistent outward winding for a convex solid."""
    c = sum(vs, V())/len(vs); out = []
    for f in fs: m = sum((vs[i] for i in f), V())/len(f); n = (vs[f[1]]-vs[f[0]]).cross(vs[f[2]]-vs[f[0]]); out.append(f if n.dot(m-c) > 0 else tuple(reversed(f)))
    return out

def sandbag_wall():
    b = Build("sandbag_wall"); bag_wall(b, 2.6); grass(b, [(b.rnd.uniform(-1.25, 1.25), s_*0.42, -0.03) for s_ in (-1, 1) for _ in range(4)], 0.22, "leaf", 4, 0.07); b.finish(budget=3000, ao_dist=0.35, verify_nav=False)
def sandbag_short():
    b = Build("sandbag_short"); bag_wall(b, 1.3); b.finish(budget=1700, ao_dist=0.35, verify_nav=False)
def sandbag_corner():
    """Arms along the +Y and -X edges of the 1.8 m square (outer corner at -X +Y)."""
    b = Build("sandbag_corner"); L, fn = bag_path([(0.9, 0.54), (-0.54, 0.54), (-0.54, -0.9)], 0.42); bag_wall(b, L, path=fn, n=6); b.finish(budget=3400, ao_dist=0.35, verify_nav=False)
def arc_path(r, a0, a1):
    L = r*R(a1-a0); return L, (lambda s_: (lambda a: (r*math.cos(a), r*math.sin(a), math.degrees(a)+90))(R(a0)+(s_+L/2)/r))
def sandbag_ring():
    """Mortar pit: inner radius 2.3, 1.6 m wide entrance at -Y."""
    b = Build("sandbag_ring"); r = b.rnd; rc = 2.3+0.38; g_ = math.degrees(0.80/rc); L, fn = arc_path(rc, -90+g_+4, 270-g_-4); bag_wall(b, L, (2, 2, 1, 1, 1), fn, H=0.222, bagL=0.74, bagW=0.40, n=18, low=4)
    for s_ in (-1, 1):                                                       # short return walls beside the entrance
        with b.at(s_*1.02, -2.98, 0, 90): bag_run(b, 0.72, [1, 1, 1, 1], 0.222, 0.72, 0.40, lite=True)
        b.cbx(s_*1.02-0.18, s_*1.02+0.18, -3.34, -2.62, 0, 0.85, "earth")
    b.poly([(2.42*math.cos(2*math.pi*i/20), 2.42*math.sin(2*math.pi*i/20), 0.012) for i in range(20)], "dirt"); [b.box((1.25, 0.20, 0.04), (r.uniform(-.03, .03), -3.35+0.25*i, 0.028), "wood_light", 0.0, rot=(0, 0, r.uniform(-3, 3))) for i in range(6)]
    for i in range(5):                                                       # ready rounds in a niche by the wall
        a = R(38+8.5*i); x, y = 2.06*math.cos(a), 2.06*math.sin(a); b.lathe([(0, 0.02), (0.05, 0.02), (0.05, 0.05), (0.018, 0.10), (0.030, 0.20), (0.041, 0.27), (0.034, 0.38), (0.012, 0.47), (0, 0.48)], (x, y, 0), 'z', "polymer_green", 8, mats=["metal_worn"]*3+["polymer_green"]*3+["brass"]*2)
    b.finish(budget=8600, ao_dist=0.4, verify_nav=False)
def sandbag_nest():
    """Machine-gun nest: horseshoe of radius 1.7 open at -Y, lowered embrasure in front (+Y)."""
    b = Build("sandbag_nest"); rc = 1.7+0.36; L, fn = arc_path(rc, -12, 192); em = lambda a, c, i: i >= 4 and abs((a+c)/2) < 0.52
    bag_wall(b, L, (2, 2, 2, 1, 1, 1), fn, n=10, low=4, gap=em); r = b.rnd
    for s_ in (-1, 1):
        with b.at(s_*0.80, rc-0.02, 0.185*4+0.02, 90+s_*6): bag_run(b, 0.72, [1], 0.19, 0.72, 0.36)
    b.poly([(1.78*math.cos(R(a)), 1.78*math.sin(R(a)), 0.012) for a in range(-20, 201, 20)], "dirt")
    with b.at(-1.18, 0.30, 0.0, 78): f_crate(b, (0.46, 0.20, 0.24), "polymer_green", rope=False, planks=1); b.box((0.10, 0.03, 0.02), (0, 0, 0.255), "metal_dark")
    for i in range(14): a = r.uniform(0, 6.28); q = r.uniform(.2, .8); b.cyl(0.0075, 0.05, (0.45+q*math.cos(a)*0.5, 0.45+q*math.sin(a)*0.5, 0.022), "brass", 5, r.choice("xy"))
    b.finish(budget=6600, ao_dist=0.4, verify_nav=False)

def hbarrier(n):
    b = Build(f"hbarrier_{n}"); r = b.rnd; c_ = 1.4; W = 1.4; H = 2.02; L = n*c_; seed = r.uniform(0, 6)
    def bul(u, v, k_): return 0.085*math.sin(math.pi*u)**0.8*(0.35+0.9*(1-v))*math.sin(math.pi*min(1, v*1.15+0.1))**0.5+0.012*math.sin(u*9+k_)*math.sin(v*11+k_*1.7)
    def face(w, k_):                                                         # local frame: y = 0 plane of the cell side, +Y outwards
        us = [i/4 for i in range(5)]; vs = [0, .16, .34, .52, .70, .86, 1.0]
        grid(b, us, vs, lambda u, v: (w*(.5-u), bul(1-u, v, k_)-0.02, -0.15+(H+0.15)*v+(0.03*math.sin((1-u)*14+k_*3) if v == 1 else 0)), "canvas", both=False)
        rib = lambda P, up: [b.faces([([a-up*0.007, a+up*0.007, c+up*0.007, c-up*0.007], (0, 1, 0))], "metal") for a, c in zip(P, P[1:])]
        p = lambda u, v: V((w*(u-.5), bul(u, v, k_)+0.004, -0.15+(H+0.12)*v))
        for i in range(1, 7): rib([p(i/7, v) for v in vs], V((1, 0, 0)))
        for j in range(1, 10): rib([p(u, 0.06+0.104*j) for u in us], V((0, 0, 1)))
    for i in range(n):
        for d, s_ in (('+y', 1), ('-y', -1)):
            with b.face(-L/2+c_*(i+.5), s_*W/2, d): face(c_, seed+i*1.3+s_)
    for d, x in (('+x', L/2), ('-x', -L/2)):
        with b.face(x, 0, d): face(W, seed+x)
    b.faces([([(s_*L/2, -W/2, -0.8), (s_*L/2, W/2, -0.8), (s_*L/2, W/2, -0.13), (s_*L/2, -W/2, -0.13)], (s_, 0, 0)) for s_ in (-1, 1)]+[([(-L/2, s_*W/2, -0.8), (L/2, s_*W/2, -0.8), (L/2, s_*W/2, -0.13), (-L/2, s_*W/2, -0.13)], (0, s_, 0)) for s_ in (-1, 1)], "canvas")      # skirt for sloping ground
    for i in range(n+1):                                                     # coil joints
        for y in (-W/2, W/2): b.rod((-L/2+c_*i, y, -0.15), (-L/2+c_*i, y, H+0.02), 0.022, "metal_worn", 6, cap=False)
        if 0 < i < n: b.bx(-L/2+c_*i-0.008, -L/2+c_*i+0.008, -W/2, W/2, H-0.32, H-0.01, "canvas"); [b.rod((-L/2+c_*i, -W/2, z), (-L/2+c_*i, W/2, z), 0.006, "metal", 3, cap=False) for z in (H-0.02, H+0.03)]
    hf = lambda x, y: H-0.16+0.26*(max(0, 1-(abs(y)/(W/2))**2.6))*(0.72+0.28*math.cos(2*math.pi*(x+L/2)/c_+math.pi))+0.03*math.sin(x*4.1+seed)*math.cos(y*5)
    turf(b, [-L/2+0.01+(L-0.02)*i/(5*n) for i in range(5*n+1)], [-W/2+0.01+(W-0.02)*j/5 for j in range(6)], hf, 9.0)
    rocks(b, 4*n, lambda q: (lambda x, y: V((x, y, hf(x, y))))(q.uniform(-L/2+.1, L/2-.1), q.uniform(-.55, .55)), 0.04, 0.10); grass(b, [(x, y, hf(x, y)-0.03) for x, y in ((r.uniform(-L/2+.1, L/2-.1), r.uniform(-.55, .55)) for _ in range(4*n))], 0.24, "leaf", 4, 0.08)
    b.cbx(-L/2, L/2, -W/2, W/2, -0.8, H, "earth"); b.finish(budget=1000+900*n, ao_dist=0.45, verify_nav=False)
def hbarrier_1(): hbarrier(1)
def hbarrier_3(): hbarrier(3)
def hbarrier_5(): hbarrier(5)

def wall_concrete():
    """Precast fence panel with the diamond relief every post-soviet factory yard has, standing in cup footings."""
    b = Build("wall_concrete"); r = b.rnd; L = 4.0; z0, z1 = 0.22, 2.55; t = 0.075; C = "concrete"; fr = 0.13
    b.bx(-L/2, L/2, -t, t, z0-0.75, z0+fr, C, 0); b.bx(-L/2, L/2, -t, t, z1-fr, z1, C, 0.012); [b.bx(*sorted((s_*L/2, s_*(L/2-fr))), -t, t, z0+fr, z1-fr, C, 0) for s_ in (-1, 1)]
    nx, nz = 16, 8; X0, Z0 = -L/2+fr, z0+fr; dx, dz = (L-2*fr)/nx, (z1-z0-2*fr)/nz
    for s_ in (-1, 1):
        P = {(i, j): V((X0+dx*i, s_*(0.035+(0.052 if (i+j) % 2 == 0 and 0 < i < nx and 0 < j < nz else 0.0)), Z0+dz*j)) for i in range(nx+1) for j in range(nz+1)}; Q = []
        for i in range(nx):
            for j in range(nz):
                a, c, d, e = P[i, j], P[i+1, j], P[i+1, j+1], P[i, j+1]
                for f in (((a, c, e), (c, d, e)) if (i+j) % 2 == 0 else ((a, c, d), (a, d, e))): Q.append((f, (0, s_, 0)))
        b.faces(Q, C, None, sm=10)
        b.faces([([(X0, s_*0.035, Z0), (-X0, s_*0.035, Z0), (-X0, s_*t, Z0), (X0, s_*t, Z0)], (0, 0, 1)), ([(X0, s_*0.035, z1-fr), (-X0, s_*0.035, z1-fr), (-X0, s_*t, z1-fr), (X0, s_*t, z1-fr)], (0, 0, -1)), ([(X0, s_*0.035, Z0), (X0, s_*0.035, z1-fr), (X0, s_*t, z1-fr), (X0, s_*t, Z0)], (1, 0, 0)), ([(-X0, s_*0.035, Z0), (-X0, s_*0.035, z1-fr), (-X0, s_*t, z1-fr), (-X0, s_*t, Z0)], (-1, 0, 0))], C)
        with b.at(0, 0, 0, 0 if s_ > 0 else 180):
            with b.at(0, t, 0): damp(b, -L/2+0.02, L/2-0.02, -0.02, 0.24); stain(b, r.uniform(-1.4, -0.4), z1-0.02, 0.5, 0.35); stain(b, r.uniform(0.5, 1.5), z1-0.02, 0.7, 0.45)
    for x in (-L/2+0.42, L/2-0.42): b.extr([(-0.34, -0.5), (-0.34, 0.10), (-0.17, 0.42), (0.17, 0.42), (0.34, 0.10), (0.34, -0.5)], 'x', x-0.22, x+0.22, "concrete_dark", bev=0.02); b.cbx(x-0.22, x+0.22, -0.28, 0.28, -0.4, 0.38, "concrete")
    for x in (-1.0, 1.0): b.pipe([(x-0.07, 0, z1-0.02), (x-0.06, 0, z1+0.07), (x+0.06, 0, z1+0.07), (x+0.07, 0, z1-0.02)], 0.009, "rust", 4)
    b.cbx(-L/2, L/2, -t, t, z0-0.7, z1, "concrete"); grass(b, [(r.uniform(-1.9, 1.9), s_*r.uniform(.12, .22), -0.03) for s_ in (-1, 1) for _ in range(6)], 0.30, "leaf", 4, 0.09); b.finish(budget=1900, ao_dist=0.5, verify_nav=False)

def wall_brick():
    b = Build("wall_brick"); r = b.rnd; L = 4.0; H = 1.86; t = 0.125
    b.panel('xzy', (-L/2, L/2), (-0.6, H), (-t, t), (), "brick", "brick", "brick", 0.9, None, "lr")
    for x in (-L/2, L/2):                                                    # half piers: two walls side by side make a whole one
        x0, x1 = sorted((x, x-math.copysign(0.20, x))); b.bx(x0, x1, -0.21, 0.21, -0.6, H+0.02, "brick", 0.0); q0, q1 = sorted((x, x-math.copysign(0.25, x))); b.bx(q0, q1, -0.26, 0.26, H+0.02, H+0.09, "concrete", 0.012); b.extr([(-0.26, H+0.09), (0.26, H+0.09), (0, H+0.20)], 'x', q0, q1, "concrete"); b.cbx(x0, x1, -0.21, 0.21, -0.5, H+0.1, "brick")
        b.bx(*sorted((x, x-math.copysign(0.24, x))), -0.245, 0.245, -0.6, 0.16, "brick", 0.0)
    x = -L/2+0.25; w = (L-0.5)/7
    for i in range(7): b.extr([(-0.19, H+0.005+0.004*(i % 2)), (0.19, H+0.005+0.004*(i % 2)), (0.19, H+0.05), (0, H+0.115), (-0.19, H+0.05)], 'x', x+0.005, x+w-0.005, "concrete" if i % 3 else "concrete_dark"); x += w
    for s_ in (-1, 1):
        with b.at(0, 0, 0, 0 if s_ > 0 else 180):
            with b.at(0, t, 0):
                n = 24; P = [(-1.77+3.54*i/n+(r.uniform(-.05, .05) if 0 < i < n else 0), 0.52+0.24*math.sin(i*0.55+s_)+0.10*math.sin(i*1.9)+r.uniform(-.05, .05)) for i in range(n+1)]                         # remains of old render
                if s_ > 0: b.extr([(-1.78, -0.1)]+[(px, pz) for px, pz in P]+[(1.78, -0.1)], 'y', -0.01, 0.022, "plaster")
                else: b.extr([(-1.78, H-0.01), (-1.78, 1.1), (-1.3, 0.95), (-0.9, 1.25), (-0.45, 1.05), (-0.2, 1.45), (0.3, 1.38), (0.6, H-0.01)], 'y', -0.01, 0.022, "plaster")
                for row in range(1, 24):                                     # single bricks in other shades, a few lost ones
                    for q in range(14):
                        px = -1.68+0.25*q+(0.125 if row % 2 else 0); pz = 0.045+0.077*row; u_ = r.random()+0.10*math.sin(px*2+row*0.5)
                        if u_ > 0.24 or px > 1.72: continue
                        m = "black" if u_ < 0.012 else r.choice(("roof_tile", "rust", "roof_tile", "concrete_dark", "leather")); b.poly([(px-0.115, 0.003, pz-0.031), (px-0.115, 0.003, pz+0.031), (px+0.115, 0.003, pz+0.031), (px+0.115, 0.003, pz-0.031)], m)
    b.cbx(-L/2, L/2, -t, t, -0.5, H+0.06, "brick"); grass(b, [(r.uniform(-1.9, 1.9), s_*r.uniform(.16, .30), -0.03) for s_ in (-1, 1) for _ in range(7)], 0.30, "leaf", 4, 0.09); b.finish(budget=1900, ao_dist=0.45, verify_nav=False)

def cobble(b, M, L, W, H, mat="stone", n=6):
    """Rounded field stone: irregular polygon in XZ, depth along Y. 44 tris for n = 6."""
    r = b.rnd; a0 = r.uniform(0, 1); P = [(math.copysign(abs(math.cos(a))**.72, math.cos(a))*L/2*r.uniform(.88, 1.06), math.copysign(abs(math.sin(a))**.72, math.sin(a))*H/2*r.uniform(.90, 1.06)) for a in [2*math.pi*(i+a0*.6)/n for i in range(n)]]; vs = []; ox, oz = r.uniform(-.02, .02), r.uniform(-.015, .015)
    for y, q in ((-W/2*r.uniform(.94, 1.08), .70), (-W/2*.72, 1.0), (W/2*.72, 1.0), (W/2*r.uniform(.94, 1.08), .70)): vs += [V((x*q+ox*(q < 1), y, z*q+oz*(q < 1))) for x, z in P]
    fs = [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i) for j in range(3) for i in range(n)]+[tuple(range(n-1, -1, -1)), tuple(range(3*n, 4*n))]; b.v.add(vs, fs, mat, b.M @ M, True, 42, 0.3)
def wall_stone():
    b = Build("wall_stone"); r = b.rnd; L = 4.0; z = -0.10; b.bx(-L/2+0.02, L/2-0.02, -0.13, 0.13, -0.5, 0.92, "dirt"); c = 0; hs = [0.25, 0.22, 0.20, 0.19, 0.17]; ws = [0.52, 0.49, 0.45, 0.41, 0.38]
    for h, w in zip(hs, ws):
        x = -L/2; c += 1
        while x < L/2-0.02:
            l = min(r.uniform(.30, .62), L/2-x); l = L/2-x if L/2-x-l < 0.22 else l; cobble(b, T(x+l/2, r.uniform(-.015, .015), z+h/2, r.uniform(-3, 3), 0, r.uniform(-4, 4)), l*1.03, w*r.uniform(.95, 1.06), h*1.07, r.choice(("stone", "stone", "rock", "stone", "concrete_dark"))); x += l
        z += h
    x = -L/2+0.02
    while x < L/2-0.05:                                                      # cope stones set on edge
        l = min(r.uniform(.16, .30), L/2-x); l = L/2-x if L/2-x-l < 0.12 else l; h = r.uniform(.15, .22); cobble(b, T(x+l/2, r.uniform(-.02, .02), z+h/2-0.02, r.uniform(-6, 6), 0, r.uniform(-12, 12)), l*1.04, 0.40*r.uniform(.9, 1.1), h, r.choice(("stone", "rock", "stone")), 5); x += l
    for i in range(5): px, s_ = r.uniform(-1.8, 1.8), r.choice((-1, 1)); b.ell((r.uniform(.10, .20), 0.05, 0.035), (px, s_*0.10, 1.04+r.uniform(-.02, .04)), "leaf_dark", 7, 4)
    b.cextr([(-0.26, -0.4), (0.26, -0.4), (0.25, 0.3), (0.19, 1.05), (-0.19, 1.05), (-0.25, 0.3)], 'x', -L/2, L/2, "stone"); grass(b, [(r.uniform(-1.9, 1.9), s_*r.uniform(.28, .36), -0.03) for s_ in (-1, 1) for _ in range(8)], 0.30, "leaf", 4, 0.09); b.finish(budget=3000, ao_dist=0.3, verify_nav=False)

def chain(b, x0, x1, z0, z1, y=0.0, s_=0.17, r=0.0045, mat="metal", node=False):
    """Diamond mesh of straight wires in the XZ plane."""
    H = z1-z0; n = int((x1-x0+H)/s_)+1
    for k_ in (1, -1):
        for i in range(1, n):
            a = x0-H+s_*i if k_ > 0 else x0+s_*i; P = [(a, z0), (a+k_*H, z1)]; p, q = P; t0, t1 = 0.0, 1.0; d = q[0]-p[0]
            for lim, sg in ((x0, 1), (x1, -1)):
                f0, f1 = sg*(p[0]-lim), sg*(q[0]-lim)
                if f0 < 0 and f1 < 0: t0 = 2; break
                if f0 < 0: t0 = max(t0, f0/(f0-f1))
                elif f1 < 0: t1 = min(t1, f0/(f0-f1))
            if t1-t0 < 0.02: continue
            b.rod((p[0]+d*t0, y+0.004*k_, z0+H*t0), (p[0]+d*t1, y+0.004*k_, z0+H*t1), r, mat, 3, cap=False)
def barbed(b, a, c, r=0.0045, every=0.17, mat="metal_worn", sag=0.015):
    a, c = V(a), V(c); n = max(2, round((c-a).length/every)); pt = lambda t: a.lerp(c, t)-V((0, 0, sag*4*t*(1-t))); m = 4; [b.rod(pt(i/m), pt((i+1)/m), r, mat, 3, cap=False) for i in range(m)]; d = (c-a).normalized(); s_ = d.cross(V((0, 0, 1)))
    for i in range(n): p = pt((i+.5)/n); q = 0.022; w = V((0, 0, 1))*(1 if i % 2 else -1); b.poly([p-d*0.006, p+d*0.006, p+(s_+w)*q], mat, True); b.poly([p-d*0.006, p+d*0.006, p-(s_+w)*q], mat, True)
def fence_post(b, x, H=2.02, arm=True, r=0.034, brace=0):
    b.rod((x, 0, -0.6), (x, 0, H+0.03), r, "metal_worn", 8, cls="metal"); b.lathe([(r*1.3, -0.03), (r*1.3, 0.015), (0, 0.035)], (x, 0, H+0.03), 'z', "metal_dark", 8); b.cyl(0.13, 0.12, (x, 0, 0.0), "concrete", 9)
    if arm: b.beam((x, 0, H-0.03), (x, 0.32, H+0.34), 0.045, 0.045, "metal_worn", up=(1, 0, 0))
def fence_chainlink():
    b = Build("fence_chainlink"); L = 4.0; Hm = 2.0; r = b.rnd
    for x in (-L/2, 0, L/2): fence_post(b, x, Hm)
    chain(b, -L/2+0.03, L/2-0.03, 0.05, Hm-0.03, 0.036); b.rod((-L/2, 0.036, Hm-0.02), (L/2, 0.036, Hm-0.02), 0.021, "metal_worn", 6, cap=False, cls="metal"); [b.rod((-L/2, 0.036, z), (L/2, 0.036, z), 0.006, "metal", 4, cap=False) for z in (0.06, 1.0)]
    for z in (0.12, 0.34, 0.56, 0.78, 1.0, 1.22, 1.44, 1.66, 1.85): b.crod((-L/2, 0.036, z), (L/2, 0.036, z), 0.008, "metal", 3)
    for q in (0.12, 0.55, 0.97): barbed(b, (-L/2, 0.32*q, Hm-0.03+0.37*q), (L/2, 0.32*q, Hm-0.03+0.37*q)); b.crod((-L/2, 0.32*q, Hm-0.03+0.37*q), (L/2, 0.32*q, Hm-0.03+0.37*q), 0.008, "metal", 3)
    b.beam((-0.72, 0.05, 1.45), (-0.36, 0.05, 1.45), 0.02, 0.30, "yellow", 0.004); b.poly([(-0.42, 0.0605, 1.34), (-0.66, 0.0605, 1.34), (-0.54, 0.0605, 1.56)], "black"); b.poly([(-0.462, 0.062, 1.362), (-0.618, 0.062, 1.362), (-0.54, 0.062, 1.51)], "yellow"); b.poly([(-0.525, 0.064, 1.47), (-0.515, 0.064, 1.425), (-0.548, 0.064, 1.425), (-0.555, 0.064, 1.375), (-0.565, 0.064, 1.435), (-0.532, 0.064, 1.438)][::-1], "black", True)
    grass(b, [(r.uniform(-1.9, 1.9), r.uniform(-.1, .12), -0.03) for _ in range(12)], 0.30, "leaf", 4, 0.08); b.finish(budget=1900, ao_dist=0.25, verify_nav=False)

def picket(b, x, w, h, t, mat, y=0.0, lean=0.0, z0=0.05, tip=0.09):
    with b.at(x, y, z0, 0, 0, lean): b.extr([(-w/2, 0), (w/2, 0), (w/2, h-tip), (0, h), (-w/2, h-tip)], 'y', -t/2, t/2, mat)
def fence_wood():
    b = Build("fence_wood"); r = b.rnd; L = 3.0; n = 21
    for x in (-L/2, 0, L/2): b.box((0.10, 0.10, 1.75), (x, -0.055, 0.31), "wood_dark", 0.012, rot=(0, r.uniform(-1, 1)*(x == 0), 0)); b.lathe([(0.075, 0), (0, 0.06)], (x, -0.055, 1.185), 'z', "wood_dark", 4, phase=0.5)
    for z in (0.32, 0.92): b.beam((-L/2, -0.02, z), (L/2, -0.02, z+0.0), 0.04, 0.085, "wood_dark", 0.006)
    for i in range(n):
        x = -L/2+L*(i+.5)/n; h = 1.17+r.uniform(-.035, .045)
        if i == 13: picket(b, x, 0.085, 0.62, 0.022, "wood_light", 0.012, 2.0, tip=-0.05); continue
        if i == 6: picket(b, x+0.01, 0.085, h, 0.022, "wood_light", 0.018, 7.0, 0.02); continue
        picket(b, x, 0.092+r.uniform(-.008, .01), h, 0.022, r.choice(("wood_light", "wood_light", "wood_light", "wood", "wood_light")), 0.012+r.uniform(-.003, .004), r.uniform(-1.1, 1.1), 0.05+r.uniform(-.02, .02)); [b.box((0.012, 0.006, 0.012), (x, 0.026, z), "rust") for z in (0.32, 0.92)]
    b.cbx(-L/2, L/2, -0.03, 0.03, 0.06, 1.16, "wood"); [b.cbx(x-0.05, x+0.05, -0.105, -0.005, -0.4, 1.2, "wood") for x in (-L/2, 0, L/2)]
    grass(b, [(r.uniform(-1.4, 1.4), r.uniform(-.14, .12), -0.03) for _ in range(12)], 0.32, "leaf", 4, 0.08); b.finish(budget=1300, ao_dist=0.25, verify_nav=False)
def log(b, a, c, r0, mat="bark", end="wood_light", seg=8, cls="wood", r1=None):
    """Round log with pale sawn ends."""
    a, c = V(a), V(c); b.rod(a, c, r0, mat, seg, r1, cap=False, cls=cls); M, L = b._bm(a, c, (0, 0, 1)); n = seg if b.seg or seg <= 5 else max(5, round(seg*0.72))
    with b.mat4(M): b.faces([([(q*math.cos(2*math.pi*(i+.5)/n), s_*L/2, q*math.sin(2*math.pi*(i+.5)/n)) for i in range(n)], (0, s_, 0)) for s_, q in ((-1, r0), (1, r1 or r0))], end)
def fence_rail():
    b = Build("fence_rail"); r = b.rnd; L = 4.0
    for x in (-L/2, 0, L/2): log(b, (x, -0.02, -0.55), (x+(0.02 if x == 0 else 0), -0.02, 1.10), 0.075, "bark", r1=0.066); [b.box((0.17, 0.05, 0.12), (x, 0.045, z), "wood_dark", 0.0) for z in (0.42, 0.88)]
    for z, y in ((0.42, 0.075), (0.88, 0.075)):
        for x0, x1 in ((-L/2, 0.12), (-0.12, L/2)): log(b, (x0, y+(0.02 if x0 > -1 else 0), z+r.uniform(-.015, .015)+(0.03 if x0 > -1 else 0)), (x1, y+(0.02 if x0 > -1 else 0), z+r.uniform(-.015, .015)), 0.052, "bark" if z > 0.6 else "wood_dark", r1=0.045)
    for x in (-L/2, 0, L/2): [b.lathe([(0.078, -0.012), (0.090, -0.012), (0.090, 0.012), (0.078, 0.012)], (x, -0.02, z), 'z', "rust", 8, True) for z in (0.42, 0.88)]
    grass(b, [(r.choice((-2, 0, 2))+r.uniform(-.16, .16), r.uniform(-.16, .12), -0.03) for _ in range(9)], 0.34, "leaf", 4, 0.08); b.finish(budget=1200, ao_dist=0.25, verify_nav=False)

def gate_chainlink():
    """Double gate (door_1 left, door_2 right); no walk nodes, so AI route finding treats it as an opening between fences."""
    b = Build("gate_chainlink"); L = 6.0; H = 2.05; r = b.rnd
    for x in (-L/2, L/2): fence_post(b, x, 2.02, True, 0.05); b.box((0.20, 0.20, 0.03), (x, 0, 0.075), "metal_dark", 0.005)
    for i, s_ in enumerate((-1, 1)):
        px = s_*(L/2-0.10); w = L/2-0.13; u = lambda q: px-s_*q
        with b.node(f"door_{i+1}", (px, 0, 0.0)):
            F_ = [(u(0.03), 0, 0.12), (u(w-0.02), 0, 0.12), (u(w-0.02), 0, H-0.05), (u(0.03), 0, H-0.05)]; [b.rod(p, q, 0.026, "metal_worn", 7) for p, q in zip(F_, F_[1:]+F_[:1])]; b.rod((u(0.03), 0, 1.05), (u(w-0.02), 0, 1.05), 0.020, "metal_worn", 6); b.rod((u(0.03), 0, 0.12), (u(w-0.02), 0, 1.05), 0.016, "metal_worn", 6)
            chain(b, *sorted((u(0.05), u(w-0.04))), 0.14, H-0.07, 0.0, 0.17); barbed(b, (u(0.05), 0, H+0.06), (u(w-0.05), 0, H+0.06), sag=0.0); [b.rod((u(q), 0, H-0.05), (u(q), 0, H+0.09), 0.010, "metal_worn", 5) for q in (0.05, w/2, w-0.05)]
            for z in (0.35, 1.75): b.box((0.10, 0.05, 0.06), (u(-0.01), 0, z), "metal_dark", 0.008)
            b.cyl(0.07, 0.045, (u(w-0.14), -0.05, 0.07), "rubber", 10, 'x'); b.box((0.03, 0.05, 0.10), (u(w-0.14), -0.02, 0.12), "metal_dark"); b.beam((u(0.40), 0.03, 0.62), (u(1.05), 0.03, 0.62), 0.014, 0.28, "white" if s_ < 0 else "red", 0.004)
            with b.at(0, 0.0375, 0): b.stripes(*sorted((u(0.42), u(1.03))), 0.50, 0.74, 0, "red", "white", pitch=0.22)
            if s_ < 0: b.box((0.10, 0.07, 0.12), (u(w-0.02), 0.03, 1.12), "metal_dark", 0.008); b.pipe([(u(w-0.05), 0.05, 1.02), (u(w), 0.09, 0.92), (u(w+0.05), 0.06, 0.96), (u(w+0.04), 0.03, 1.05)], 0.009, "metal", 4); b.box((0.045, 0.03, 0.055), (u(w+0.00), 0.09, 0.90), "brass", 0.006)
            else: b.rod((u(w-0.05), 0.04, 0.03), (u(w-0.05), 0.04, 0.75), 0.010, "metal", 5)
    b.finish(required=["door_1", "door_2"], pivots=["door_1", "door_2"], budget=2600, ao_dist=0.25, verify_nav=False)
def gate_farm():
    b = Build("gate_farm"); r = b.rnd; L = 4.0
    for x in (-L/2+0.10, L/2-0.10): b.box((0.18, 0.18, 1.95), (x, 0, 0.38), "wood_dark", 0.02, "wood"); b.lathe([(0.135, 0), (0, 0.09)], (x, 0, 1.355), 'z', "wood_dark", 4, phase=0.5)
    x0, x1 = -L/2+0.215, L/2-0.215
    with b.node("door_1", (x0, 0, 0.0)):
        for i, z in enumerate((0.22, 0.42, 0.63, 0.86, 1.10)): b.beam((x0, 0, z), (x1, 0, z), 0.035, 0.085, "wood_light" if i != 2 else "wood", 0.006)
        for x, h in ((x0+0.05, 1.28), (x1-0.05, 1.18)): b.bx(x-0.05, x+0.05, -0.035, 0.035, 0.14, h, "wood_light", 0.008)
        b.beam((x0+0.08, 0.034, 0.20), ((x0+x1)/2, 0.034, 1.12), 0.024, 0.075, "wood_light", 0.004, up=(0, 0, 1)); b.beam(((x0+x1)/2, 0.034, 1.12), (x1-0.08, 0.034, 0.20), 0.024, 0.075, "wood_light", 0.004, up=(0, 0, 1)); b.bx((x0+x1)/2-0.04, (x0+x1)/2+0.04, -0.036, 0.034, 0.16, 1.16, "wood_light", 0.006)
        for z in (0.36, 1.10): b.bx(x0-0.02, x0+0.62, -0.040, 0.040, z-0.025, z+0.025, "metal_dark", 0.004); b.cyl(0.022, 0.10, (x0-0.01, 0, z), "metal_dark", 7)
        b.pipe([(x1-0.10, 0, 1.17), (x1-0.02, 0, 1.24), (x1+0.10, 0, 1.24), (x1+0.13, 0, 1.18), (x1+0.10, 0, 1.12)], 0.011, "metal_worn", 5)
    b.rod((x1+0.035, 0, 1.02), (x1+0.035, 0, 1.14), 0.014, "metal_dark", 6); grass(b, [(s_*1.88+r.uniform(-.15, .15), r.uniform(-.2, .2), -0.03) for s_ in (-1, 1) for _ in range(6)], 0.36, "leaf", 4, 0.08)
    b.finish(required=["door_1"], pivots=["door_1"], budget=1200, ao_dist=0.25, verify_nav=False)

def razorwire():
    b = Build("razorwire"); L = 4.0; r = b.rnd
    coil(b, (-L/2, 0.13, 0.44), (L/2, 0.13, 0.44), 0.43, 0.34, 12, 0.0065, "metal", every=2, cls="metal"); coil(b, (-L/2, -0.15, 0.40), (L/2, -0.15, 0.40), 0.39, 0.34, 12, 0.0065, "metal_worn", every=2, phase=2.2, cls=None)
    for x in (-L/2+0.35, 0.05, L/2-0.35): b.rod((x, 0, -0.4), (x+0.02, 0.02, 0.95), 0.016, "rust", 6, cls="metal"); [b.lathe([(0.018, -0.01), (0.030, 0), (0.018, 0.01)], (x+0.01, 0.01, z), 'z', "rust", 6) for z in (0.45, 0.72, 0.90)]
    for z in (0.46, 0.86): barbed(b, (-L/2, 0.012, z), (L/2, 0.012, z), sag=0.02)
    grass(b, [(r.uniform(-1.9, 1.9), r.uniform(-.4, .4), -0.03) for _ in range(9)], 0.26, "leaf", 4, 0.08); b.finish(budget=3000, ao_dist=0.2, verify_nav=False)

def jersey():
    b = Build("jersey", 2); r = b.rnd; L = 3.0; P = [(-0.30, 0.0), (-0.30, 0.075), (-0.155, 0.32), (-0.095, 0.85), (0.095, 0.85), (0.155, 0.32), (0.30, 0.075), (0.30, 0.0)]; C = "concrete"
    b.extr(P, 'x', -L/2+0.012, L/2-0.012, C, None, bev=0.018); b.bx(-L/2+0.03, L/2-0.03, -0.275, 0.275, -0.28, 0.02, "concrete_dark", 0); b.cextr([(-0.30, -0.28), (0.30, -0.28), (0.30, 0.075), (0.155, 0.32), (0.095, 0.85), (-0.095, 0.85), (-0.155, 0.32), (-0.30, 0.075)], 'x', -L/2, L/2, "concrete")
    for s_ in (-1, 1):
        a = math.degrees(math.atan2(0.06, 0.53))
        with b.at(0, 0, 0, 0 if s_ > 0 else 180):
            with b.mat4(T(0, 0.156, 0.32, 0, a)):
                for i in range(8): x = -L/2+0.10+(L-0.2)*i/8; w = (L-0.2)/8; b.poly([(x, 0.003, 0.10), (x, 0.003, 0.44), (x+w, 0.003, 0.44), (x+w, 0.003, 0.10)], "red" if i % 2 else "white")
                for x in (-1.0, 0.0, 1.0): b.box((0.10, 0.02, 0.05), (x, 0.01, 0.05), "orange" if x else "metal_dark", 0.006)
        for x in (-0.85, 0.85): b.box((0.36, 0.16, 0.10), (x, s_*0.245, 0.045), "black", 0.0, taper=(0.8, 1))       # fork pockets
    for x in (-0.75, 0.75): b.pipe([(x-0.06, 0, 0.83), (x-0.055, 0, 0.92), (x+0.055, 0, 0.92), (x+0.06, 0, 0.83)], 0.011, "rust", 6)
    for s_ in (-1, 1): b.box((0.014, 0.05, 0.50), (s_*(L/2-0.004), 0, 0.42), "metal_dark", 0.0)
    for i in range(7): x, s_ = r.uniform(-1.4, 1.4), r.choice((-1, 1)); b.box((r.uniform(.05, .13), 0.03, r.uniform(.02, .04)), (x, s_*0.090, 0.842), "concrete_dark", 0.0, rot=(r.uniform(-30, 30), r.uniform(-20, 20), r.uniform(-20, 20)))
    b.finish(budget=1200, ao_dist=0.25, verify_nav=False)

def hedgehog():
    b = Build("hedgehog", 1); h = 0.95; r = b.rnd
    up = V((0, 0, 1)); axes = [V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))]; q = V((1, 1, 1)).normalized(); rot = q.rotation_difference(up).to_matrix().to_4x4(); E = [rot @ a for a in axes]; low = min((-e*h).z for e in E)-0.055; w, d, t = 0.15, 0.16, 0.016
    prof = [(-w/2, -d/2), (w/2, -d/2), (w/2, -d/2+t), (t/2, -d/2+t), (t/2, d/2-t), (w/2, d/2-t), (w/2, d/2), (-w/2, d/2), (-w/2, d/2-t), (-t/2, d/2-t), (-t/2, -d/2+t), (-w/2, -d/2+t)]
    for i, e in enumerate(E):
        o = E[(i+1) % 3]*0.085-V((0, 0, low)); m, L = b._bm(o-e*h, o+e*h, E[(i+1) % 3])
        with b.mat4(m): b.extr(prof, 'y', -L/2, L/2, "rust" if i == 1 else "metal_worn"); b.cbox((w, L, d), (0, 0, 0), "metal")
        for s_ in (-1, 1):
            with b.mat4(m): b.box((w+0.01, 0.30, 0.006), (0, s_*(L/2-0.30), d/2+0.002), "red" if (i+s_) % 2 else "white", 0); b.box((w+0.01, 0.30, 0.006), (0, s_*(L/2-0.30), -d/2-0.002), "red" if (i+s_) % 2 else "white", 0)
    c = V((0, 0, -low))+(E[0]+E[1]+E[2])*0.028
    for i, e in enumerate(E):                                               # gussets with bolts
        u, v_ = E[(i+1) % 3], E[(i+2) % 3]; p = c+e*0.10; b.poly([p+u*0.24, p+v_*0.24, p-u*0.10, p-v_*0.10], "rust", True); [b.rod(p+g_, p+g_+e*0.022, 0.014, "metal_dark", 6) for g_ in (u*0.13, v_*0.13, (u+v_)*0.06)]
    for i, e in enumerate(E): f = V((0, 0, -low))-e*h+E[(i+1) % 3]*0.085; b.ell((0.16, 0.15, 0.05), (f.x, f.y, 0.0), "dirt", 8, 4)
    b.finish(budget=900, ao_dist=0.25, verify_nav=False)

def boom_gate():
    """Barrier; `bar` lifts about Y at the pedestal (-X end). No walk nodes on purpose."""
    b = Build("boom_gate", 2); px = -2.62; zp = 1.02
    b.bx(px-0.30, px+0.30, -0.30, 0.30, -0.5, 0.07, "concrete", 0.02, "concrete"); b.box((0.34, 0.30, 0.78), (px, -0.24+0.05, 0.46), "yellow", 0.03, "metal", taper=(0.92, 0.92)); b.box((0.26, 0.02, 0.46), (px, -0.355, 0.44), "metal_worn", 0.008); b.box((0.03, 0.03, 0.09), (px+0.09, -0.372, 0.46), "black", 0.005)
    b.box((0.10, 0.30, 0.26), (px, -0.12, 0.93), "metal_dark", 0.02); b.lathe([(0.055, 0), (0.06, 0.02), (0.05, 0.10), (0, 0.13)], (px, -0.24, 1.055), 'z', "light_red", 10); b.cyl(0.05, 0.30, (px, -0.02, zp), "metal_dark", 12, 'y')
    with b.node("bar", (px, 0.11, zp)):
        x0, x1 = px-0.62, 2.86; y = 0.11; b.box((0.24, 0.10, 0.20), (px, y, zp), "metal_dark", 0.02); n = 9; w = (x1-px-0.10)/n
        for i in range(n): b.rod((px+0.10+w*i, y, zp), (px+0.10+w*(i+1), y, zp), 0.052-0.0016*i, "red" if i % 2 else "white", 10, 0.052-0.0016*(i+1), cap=i == n-1)
        b.rod((px, y, zp), (x0, y, zp), 0.045, "metal_dark", 8); [b.box((0.10, 0.20, 0.30), (px-0.38-0.115*i, y, zp), "metal_worn", 0.015) for i in range(3)]
        b.lathe([(0, -0.012), (0.17, -0.012), (0.17, 0.012), (0, 0.012)], (0.2, y+0.062, zp), 'y', "red", 18); b.lathe([(0, -0.013), (0.13, -0.013), (0.13, 0.013), (0, 0.013)], (0.2, y+0.063, zp), 'y', "white", 18)                                                    # round "no entry" plate, no lettering
        b.box((0.17, 0.005, 0.05), (0.2, y+0.078, zp), "red"); b.rod((2.3, y, zp-0.03), (2.3, y, zp-0.30), 0.010, "metal_worn", 5); b.cyl(0.012, 0.16, (x1-0.10, y+0.02, zp-0.02), "metal", 6, 'y')
        for i in range(7): x = -1.7+0.65*i; b.pipe([(x, y, zp-0.04), (x+0.02, y, zp-0.42)], 0.006, "metal", 3)
        b.rod((-1.7, y, zp-0.42), (2.2, y, zp-0.42), 0.010, "metal", 4)
    b.cyl(0.035, 1.0, (2.80, 0.11, 0.40), "metal_worn", 8, cls="metal"); [b.box((0.03, 0.10, 0.16), (2.80+0.06*s_, 0.11, 0.97), "yellow", 0.005) for s_ in (-1, 1)]; b.box((0.15, 0.10, 0.03), (2.80, 0.11, 0.90), "yellow", 0.005); b.bx(2.62, 2.98, -0.07, 0.29, -0.4, 0.05, "concrete", 0.015, "concrete")
    b.finish(required=["bar"], pivots=["bar"], budget=2200, ao_dist=0.25, verify_nav=False)

def lamp_post():
    b = Build("lamp_post", 2); H = 6.9; b.lathe([(0.115, -0.8), (0.115, 1.2), (0.070, 6.55), (0, 6.58)], (0, 0, 0), 'z', "concrete", 10, sm=45); b.crod((0, 0, -0.5), (0, 0, 6.5), 0.11, "concrete", 8, 0.07)
    b.lathe([(0.24, -0.3), (0.24, 0.10), (0.20, 0.16), (0.115, 0.18)], (0, 0, 0), 'z', "concrete_dark", 12); b.box((0.15, 0.05, 0.42), (0, 0.105, 0.98), "metal_worn", 0.012); b.box((0.02, 0.02, 0.05), (0.045, 0.135, 0.98), "black")
    b.poly([(0.035, 0.134, 1.07), (-0.035, 0.134, 1.07), (0, 0.134, 1.135)], "yellow"); b.pipe([(0, 0, 6.42), (0, 0, 6.72), (0, 0.18, 6.92), (0, 0.55, 7.0), (0, 1.15, 7.0)], 0.030, "metal_worn", 8)
    for z in (6.38, 6.52): b.lathe([(0.072, -0.02), (0.090, -0.02), (0.090, 0.02), (0.072, 0.02)], (0, 0, z), 'z', "metal_dark", 10, True)
    b.box((0.23, 0.62, 0.12), (0, 1.36, 7.01), "metal_worn", 0.045, taper=(0.72, 0.86)); b.ell((0.09, 0.22, 0.055), (0, 1.40, 6.955), "light_white", 12, 8); b.mark("lamp", 0, 1.40, 6.88, 0, "lamp", -90)
    b.pipe([(0.06, -0.06, 6.60), (0.05, -0.09, 4.0), (0.09, -0.07, 1.25), (0.05, 0.08, 1.15)], 0.010, "rubber", 4); b.finish(required=["lamp"], budget=900, ao_dist=0.5, verify_nav=False)
def flagpole():
    """Bare pole with halyard; marker `flag` = upper hoist corner, the cloth flies towards the marker's +X."""
    b = Build("flagpole", 2); H = 8.75; b.lathe([(0.62, -0.5), (0.62, 0.12), (0.56, 0.18), (0.40, 0.18), (0.40, 0.32), (0.36, 0.37), (0, 0.37)], (0, 0, 0), 'z', "concrete", 16, sm=30); b.crod((0, 0, -0.4), (0, 0, 0.17), 0.60, "concrete", 10); b.crod((0, 0, 0.1), (0, 0, 0.36), 0.40, "concrete", 10)
    for i in range(12): a = 2*math.pi*i/12; b.box((0.15, 0.13, 0.13), (0.80*math.cos(a), 0.80*math.sin(a), 0.03), "white", 0.03, rot=(b.rnd.uniform(-9, 9), b.rnd.uniform(-9, 9), math.degrees(a)+b.rnd.uniform(-12, 12)), seg=1)
    b.lathe([(0.10, 0.36), (0.10, 0.44), (0.058, 0.50), (0.052, 4.2), (0.030, H), (0, H)], (0, 0, 0), 'z', "white", 12, sm=30, mats=["metal_worn"]*2+["white"]*3); b.crod((0, 0, 0.3), (0, 0, H), 0.05, "metal", 6, 0.03); b.lathe([(0.02, 0), (0.055, 0.012), (0.03, 0.03), (0.02, 0.04)], (0, 0, H), 'z', "brass", 12); b.ell((0.085, 0.085, 0.085), (0, 0, H+0.12), "brass", 14, 10)
    b.box((0.05, 0.02, 0.07), (0.05, 0, H-0.08), "metal_dark", 0.004); b.cyl(0.028, 0.014, (0.075, 0, H-0.09), "metal", 10, 'y')
    for y in (-0.012, 0.012): b.pipe([(0.090, y, H-0.10), (0.105, y*1.5, 5.0), (0.115, y, 1.45)], 0.006, "sandbag", 4)
    b.box((0.03, 0.03, 0.04), (0.065, 0, 1.42), "metal_dark"); b.rod((0.085, 0, 1.33), (0.085, 0, 1.51), 0.010, "metal_worn", 6); b.lathe([(0.015, -0.04), (0.030, -0.04), (0.030, 0.04), (0.015, 0.04)], (0.10, 0, 1.42), 'z', "sandbag", 8, True); b.mark("flag", 0.06, 0, H-0.18, 0, "flag"); b.finish(required=["flag"], budget=1500, ao_dist=0.4, verify_nav=False)
def road_sign():
    """Warning triangle: beware of crossing blobs."""
    b = Build("road_sign", 2); b.rod((0, -0.03, -0.5), (0, -0.03, 2.62), 0.030, "metal", 10, cls="metal"); b.cyl(0.10, 0.08, (0, -0.03, 0.02), "concrete", 10); zc = 2.22; tri = lambda q, dz=0.0: [(q*math.cos(R(a)), zc+dz+q*math.sin(R(a))) for a in (90, 210, 330)]
    def rounded(q, e): 
        P = tri(q); out = []
        for i in range(3):
            p0, p, p1 = V((*P[i-1], 0)), V((*P[i], 0)), V((*P[(i+1) % 3], 0)); u, w = (p0-p).normalized()*e, (p1-p).normalized()*e; out += [(p+u*(1-t)**2+w*t*t).to_2d()[:] for t in (0, .33, .67, 1)]
        return [(x, z) for x, z in out]
    b.extr(rounded(0.52, 0.12), 'y', 0.0, 0.018, "red"); b.extr(rounded(0.515, 0.12), 'y', -0.004, 0.0, "metal_worn"); q = rounded(0.375, 0.07); b.poly([(x, 0.0205, z) for x, z in q][::-1], "white")
    B = lambda pts, m, y: b.poly([(x, y, z) for x, z in pts][::-1] if sum((c[0]-a[0])*(c[1]+a[1]) for a, c in zip(pts, pts[1:]+pts[:1])) < 0 else [(x, y, z) for x, z in pts], m)
    w = 0.072; body = [(-w*1.12, zc-0.105), (w*1.12, zc-0.105), (w*1.05, zc-0.02), (w*0.92, zc+0.06)]+[(w*0.92*math.cos(a), zc+0.075+w*0.95*math.sin(a)) for a in [math.pi*i/8 for i in range(0, 9)]]+[(-w*0.92, zc+0.06), (-w*1.05, zc-0.02)]; B(body, "black", 0.0225)
    for sx, k_ in ((-1, 0.03), (1, -0.02)): B([(sx*0.040-0.022, zc-0.165+k_*0.4), (sx*0.040+0.030, zc-0.165+k_*0.4), (sx*0.040+0.020, zc-0.10), (sx*0.040-0.020, zc-0.10)], "black", 0.0224); B([(sx*0.026+0.021*math.cos(a), zc+0.082+0.024*math.sin(a)) for a in [2*math.pi*i/10 for i in range(10)]], "white", 0.0240); B([(sx*0.026+0.010+0.009*math.cos(a), zc+0.080+0.010*math.sin(a)) for a in [2*math.pi*i/8 for i in range(8)]], "black", 0.0255)
    B([(0.070, zc+0.00), (0.115, zc+0.045), (0.130, zc+0.030), (0.080, zc-0.035)], "black", 0.0226); B([(-0.070, zc+0.00), (-0.115, zc-0.050), (-0.098, zc-0.062), (-0.064, zc-0.035)], "black", 0.0226)
    for z in (zc-0.14, zc+0.20): b.box((0.10, 0.025, 0.03), (0, -0.012, z), "metal_dark", 0.004)
    b.finish(budget=700, ao_dist=0.25, verify_nav=False)

MODELS = {n: f for n, f in list(globals().items()) if callable(f) and getattr(f, "__module__", "") == "__main__" and f.__code__.co_argcount == 0 and n not in ("main",)}
def main():
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(MODELS)
    for n in names: MODELS[n]()
if __name__ == "__main__": main()
