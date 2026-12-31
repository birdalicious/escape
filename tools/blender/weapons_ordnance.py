"""Ordnance and ammunition: rocket_pg7 rocket_pg7_he missile_atgm missile_aa missile_agm rocket_70 rocket_122 bomb_250 shell_120
shell_155 mortar_shell_82 grenade_40 casing_rifle casing_pistol ammo_box_556 ammo_belt_box_762.
Numbers in mm, nose along +Y, origin = centre (rocket_pg7*: where the round meets the launcher muzzle). Marker `nozzle` = exhaust, `tip` = nose."""
from weapons_west import *

def spin(fn, n=4, a0=45.0):
    """n copies of the +Z-pointing shape fn() (built with reg=False) around the long axis."""
    for i in range(n): ob = fn(); ob.data.transform(Matrix.Rotation(R(a0+i*360/n), 4, 'Y')); keep(ob)

def fin(root, tip, r0, r1, t=3.0, mat=DK, b=0.8, lean=0.0):
    """Straight fin: root = (y0, y1) at radius r0, tip = (y0, y1) at radius r1."""
    return prism([(root[0], r0), (root[1], r0), (tip[1], r1, 3), (tip[0], r1, 3)], t/2, mat=mat, b=b, reg=False)

def wrap_fin(y0, y1, r, span, t=2.6, mat=DK, n=5, sweep_=0.0):
    """Curved fin that folds around a tube of radius r, shown sprung open."""
    q = [(r*math.sin(R(a))*0.9, r+span*a/70.0) for a in [70*i/n for i in range(n+1)]]; rings = []
    for y, s in ((y0, 1), (y1, -1)):
        ring = [V((x+t/2, y-sweep_*s*(i/n), z)) for i, (x, z) in enumerate(q)]+[V((x-t/2, y-sweep_*s*(i/n), z)) for i, (x, z) in reversed(list(enumerate(q)))]; rings.append(ring)
    return loft3(rings, mat, 40, reg=False)

def nozzle(y, r, depth, mat="black", at=(0, 0), seg=20, rim=DK, ro=None):
    """Exhaust bell opening at y, facing -Y."""
    ro = ro or r+2.4; lathe([(0, y+depth), (r*0.42, y+depth), (r, y)], mat, at, seg=seg, closed=False); lathe([(r, y), (ro, y), (ro, y+4)], rim, at, seg=seg, closed=False)

def hoop(r, y0, y1, h, mat, seg=28, c=0.6): return lathe([(r-0.5, y0), (r+h, y0+c), (r+h, y1-c), (r-0.5, y1)], mat, seg=seg, closed=True)

def marks(tip, noz): mark("tip", tip, 0); mark("nozzle", noz, 0)

# ------------------------------------------------------------------ RPG rounds
def pg_motor(seg=20):
    """Sustainer and booster charge: everything behind y = 0 stays inside a 40 mm tube."""
    lathe([(19.6, -250), (19.6, -2), (21.8, 1), (21.8, 15), (19.6, 18)], DK, seg=seg)
    for i in range(6): a = R(i*60); lathe([(3.6, 1), (3.6, 9), (2.2, 9)], "black", (17.6*math.cos(a), 17.6*math.sin(a)), 'y', 8)
    lathe([(18.4, -252), (18.8, -254), (18.8, -462), (17.4, -466)], "canvas", seg=seg)
    for y in (-262, -300, -440): hoop(18.6, y-4, y+4, 0.6, DK, seg)
    lathe([(9, -466), (17.6, -466), (17.6, -494), (15.5, -498), (0, -498)][::-1], "metal", seg=seg)
    spin(lambda: prism([(-430, 16), (-240, 16), (-236, 19.4), (-430, 19.4)], 1.0, mat=WN, b=0, reg=False), 4, 45)

def rocket_pg7():
    begin("rocket_pg7"); S = 28; pg_motor()
    lathe([(19.6, 16), (24, 24), (41, 112), (43, 120), (43, 138), (41.6, 144), (31, 250), (18, 352), (14.6, 366), (0, 366)], GRN, seg=S)
    hoop(43, 122, 136, 0.9, DK, S); hoop(35.9, 201, 207, 0.9, "yellow", S); lathe([(26, 291), (26.8, 291.4), (25.2, 303.6), (24.4, 304)], "black", seg=S, closed=True)
    spin(lambda: prism([(30, 24), (100, 38), (100, 40.6), (30, 27.4)], 1.6, mat=GRN, b=0.5, reg=False), 6, 0)
    lathe([(14.8, 362), (15.8, 364), (15.8, 374), (12.4, 377), (12.4, 388), (9.4, 392), (8, 408), (6.4, 411), (0, 411)], "metal", seg=16); knob_ring(12.6, 378, 387, 12)
    marks(411, -500); finish(("body", "tip", "nozzle"), ao=0.05, budget=4000)

def knob_ring(r, y0, y1, n, mat=WN):
    for i in range(n): a = 360*i/n; box((1.8, y1-y0, 1.2), (r*math.sin(R(a)), (y0+y1)/2, r*math.cos(R(a))), mat, 0, (0, a, 0))

def rocket_pg7_he():
    begin("rocket_pg7_he"); S = 24; pg_motor()
    lathe([(19.6, 16), (22.4, 22), (22.4, 214), (21.2, 222), (18, 258), (15, 276), (0, 276)], GRN, seg=S)
    for i in range(9): hoop(22.4, 38+i*17, 48+i*17, 1.3, GRN, S, 1.2)                                                                              # fragmentation sleeve
    hoop(22.4, 196, 203, 0.8, "yellow", S); lathe([(15.4, 272), (16.4, 274), (16.4, 288), (15, 291), (11.4, 318), (8.6, 324), (8.6, 334), (7, 337), (0, 337)], "metal", seg=16); knob_ring(16, 276, 286, 12); hoop(12.6, 303, 306, 0.9, "red", 16)
    marks(337, -500); finish(("body", "tip", "nozzle"), ao=0.05, budget=4500)

# ------------------------------------------------------------------ guided missiles
def missile_atgm():
    begin("missile_atgm", scale=1.6); S = 32
    lathe([(54, -540), (58, -536), (60, -528), (60, 440), (59, 446), (58, 470), (0, 470)], GRN, seg=S, closed=False); nozzle(-540, 46, 60, seg=S, rim=DK, ro=54)
    lathe([(58, 466), (59.6, 468), (59.6, 490), (56, 497), (52, 498), (0, 498)], DK, seg=S); lathe([(52, 497), (49, 510), (41, 525), (28, 536), (14, 541), (0, 543)], "lens", seg=S, smooth=True)
    for y0, y1, m in ((-380, -372, DK), (330, 352, "yellow"), (300, 310, "black"), (150, 158, DK), (-90, -82, DK), (-470, -460, DK)): hoop(60, y0, y1, 1.2, m, S)
    spin(lambda: prism([(-360, 58), (140, 58), (132, 66, 2), (-352, 66, 2)], 8, mat=GRN, b=2, reg=False), 2, 0)                                       # cable ducts
    spin(lambda: fin((-70, 60), (-60, 6), 58, 122, 4, DK, 1.2), 8, 22.5); spin(lambda: fin((-532, -430), (-540, -470), 58, 118, 5, DK, 1.4), 4, 45)
    spin(lambda: box((26, 60, 14), (0, -455, 60), DK, 2.5, reg=False), 4, 45); spin(lambda: box((10, 34, 8), (0, -545, 42), WN, 1.5, reg=False), 4, 45)
    marks(543, -540); finish(("body", "tip", "nozzle"), ao=0.10, budget=5500)

def missile_aa():
    begin("missile_aa", scale=1.2); S = 26
    lathe([(31, -750), (32, -748), (32, -640), (35, -634), (35, 560), (0, 560)], GRN, seg=S, closed=False); nozzle(-750, 25, 45, seg=S, ro=31)
    lathe([(35, 556), (35.8, 558), (35.8, 640), (34, 646), (26, 690), (22, 706), (0, 706)], DK, seg=S); lathe([(22, 704), (21, 718), (17, 731), (10, 741), (0, 746)], "lens", seg=S, smooth=True)
    for y0, y1, m in ((430, 444, "yellow"), (404, 412, "black"), (-120, -108, "black"), (120, 126, DK), (-300, -294, DK), (300, 306, DK)): hoop(35, y0, y1, 0.9, m, S)
    spin(lambda: fin((585, 630), (585, 606), 34, 72, 3, WN, 0.8), 4, 45); spin(lambda: fin((-745, -665), (-752, -712), 31, 96, 3.4, DK, 0.9), 4, 45)
    spin(lambda: box((12, 90, 7), (0, -700, 34), DK, 1.6, reg=False), 4, 45); spin(lambda: box((7, 300, 4), (0, 60, 35.6), GRN, 1, reg=False), 2, 90)
    marks(746, -750); finish(("body", "tip", "nozzle"), ao=0.08, budget=4500)

def missile_agm():
    begin("missile_agm", scale=2.2); S = 34
    lathe([(82, -812), (87, -806), (89, -796), (89, 560), (0, 560)], GRN, seg=S, closed=False); nozzle(-812, 52, 90, seg=S, ro=82)
    lathe([(89, 556), (90.4, 560), (90.4, 640), (88, 648), (80, 720), (76, 726), (0, 726)], DK, seg=S); lathe([(76, 724), (74, 748), (64, 778), (46, 800), (24, 811), (0, 814)], "lens", seg=S, smooth=True)
    for y0, y1, m in ((420, 446, "yellow"), (380, 394, "black"), (-250, -226, "black"), (180, 192, DK), (-420, -408, DK), (-800, -770, DK)): hoop(89, y0, y1, 1.6, m, S)
    spin(lambda: fin((560, 668), (560, 590), 87, 158, 6, WN, 1.8), 4, 45); spin(lambda: fin((-790, -470), (-800, -640), 87, 176, 7, DK, 2.0), 4, 45)
    spin(lambda: prism([(-400, 86), (170, 86), (160, 97, 3), (-390, 97, 3)], 14, mat=GRN, b=3, reg=False), 2, 90); spin(lambda: box((20, 120, 12), (0, -640, 90), DK, 3, reg=False), 4, 45)
    for y in (-150, 230): prism([(y-34, 84), (y+34, 84), (y+28, 101, 3), (y-28, 101, 3)], 22, mat=DK, b=2.5); box((60, 40, 6), (0, y, 101), DK, 2)     # launch rail shoes
    marks(814, -812); finish(("body", "tip", "nozzle"), ao=0.16, budget=5500)

# ------------------------------------------------------------------ unguided rockets, bomb
def rocket_70():
    begin("rocket_70", scale=1.2); S = 26
    lathe([(0, -596), (33, -596), (35, -592), (35, 200), (0, 200)], "paint_light", seg=S); lathe([(35, 196), (36.2, 199), (36.2, 214), (35, 218), (35, 420), (33, 460), (27, 510), (21, 540), (0, 540)], GRN, seg=S)
    lathe([(21, 536), (22, 538), (22, 548), (19, 552), (12, 584), (8, 594), (0, 599)], "metal", seg=18); knob_ring(21.6, 539, 547, 14)
    for y0, y1, m in ((330, 346, "yellow"), (300, 308, "black"), (-560, -540, DK), (150, 158, "black"), (-200, -194, DK)): hoop(35, y0, y1, 0.9, m, S)
    for i in range(4): a = R(45+i*90); nozzle(-604, 9.5, 14, at=(17*math.cos(a), 17*math.sin(a)), seg=12, ro=11.5); cyl(11.5, -601, -590, DK, (17*math.cos(a), 17*math.sin(a)), 'y', 12)
    spin(lambda: wrap_fin(-592, -470, 35, 62, 2.6, WN, 5, 10), 3, 0); spin(lambda: box((9, 124, 7), (0, -531, 36), DK, 1.6, reg=False), 3, 0)
    marks(599, -604); finish(("body", "tip", "nozzle"), ao=0.08, budget=4500)

def rocket_122():
    begin("rocket_122", scale=2.0); S = 30
    lathe([(58, -1435), (60, -1430), (60, -1300), (61, -1296), (61, 780), (0, 780)], GRN, seg=S, closed=False); nozzle(-1435, 45, 80, seg=S, ro=58)
    lathe([(61, 770), (62.6, 774), (62.6, 800), (61, 806), (61, 1010), (59, 1080), (52, 1190), (41, 1290), (30, 1350), (0, 1350)], GRN, seg=S)
    lathe([(30, 1346), (31.6, 1349), (31.6, 1366), (28, 1372), (19, 1412), (12, 1428), (6, 1434), (0, 1435)], "metal", seg=20); knob_ring(31, 1350, 1365, 16)
    for y0, y1, m in ((900, 922, "yellow"), (870, 878, "black"), (300, 312, DK), (-300, -288, DK), (-880, -868, DK), (-1290, -1262, DK), (-1424, -1404, DK)): hoop(61 if y0 > -1300 else 60, y0, y1, 1.6, m, S)
    spin(lambda: wrap_fin(-1420, -1200, 61, 96, 4.4, DK, 6, 14), 4, 0); spin(lambda: box((14, 224, 9), (0, -1310, 62), DK, 2.2, reg=False), 4, 0)
    cyl(9, 58, 70, WN, (0, -1180), 'z', 12, 1.6); marks(1435, -1435); finish(("body", "tip", "nozzle"), ao=0.18, budget=5000)

def bomb_250():
    begin("bomb_250", scale=3.2); S = 36
    prof = [(0, 1062), (38, 1062), (46, 1050), (70, 960), (95, 840), (115, 700), (129, 540), (136, 360), (137, 200), (137, -60), (132, -220), (118, -400), (98, -560), (90, -610), (0, -612)]
    lathe(prof[::-1], GRN, seg=S, smooth=True)
    lathe([(30, 1056), (31, 1060), (31, 1068), (24, 1073), (24, 1086), (17, 1098), (0, 1101)], "metal", seg=20); knob_ring(24, 1074, 1084, 12)
    def rad(y):
        for (r1, y1), (r0, y0) in zip(prof[1:], prof[2:]):
            if y0 <= y <= y1: return r0+(r1-r0)*(y-y0)/(y1-y0)
        return 90
    for y0, y1 in ((850, 880), (905, 935)): lathe([(rad(y0)-1, y0), (rad(y0)+1.4, y0+1), (rad(y1)+1.4, y1-1), (rad(y1)-1, y1)], "yellow", seg=S, closed=True)
    lathe([(rad(300)-1, 296), (rad(300)+1.6, 298), (rad(300)+1.6, 304), (rad(300)-1, 306)], DK, seg=S, closed=True)
    # conical fin assembly
    lathe([(44, -1096), (56, -1096), (60, -1090), (94, -640), (98, -632), (98, -604), (92, -598)], DK, seg=S, closed=False); lathe([(0, -1080), (44, -1080), (44, -1096)], "black", seg=S, closed=False)
    spin(lambda: prism([(-690, 80), (-840, 196, 8), (-1092, 196, 8), (-1092, 50)], 3.6, mat=GRN, b=1.6, reg=False), 4, 45); spin(lambda: prism([(-690, 70), (-1086, 40), (-1086, 72), (-690, 96)], 9, mat=GRN, b=2.5, reg=False), 4, 45)
    for i in range(8): a = R(i*45+22.5); box((9, 9, 5), (98*math.cos(a), -618, 98*math.sin(a)), WN, 1.8, (0, 90-math.degrees(a), 0))
    # suspension lugs, wiring conduit, arming well
    for y in (-28, 328):
        lathe([(26, 128), (26, 141), (22, 145), (0, 145)], DK, (0, y), 'z', 16); pipe([(0, y-18, 140), (0, y-19, 160), (0, y-12, 176), (0, y, 182), (0, y+12, 176), (0, y+19, 160), (0, y+18, 140)], 7, WN, 8)
    prism([(6, 132), (294, 132), (286, 146, 3), (14, 146, 3)], 13, mat=GRN, b=2.5); lathe([(20, 130), (20, 143), (16, 146), (0, 146)], WN, (0, 150), 'z', 14)
    marks(1101, -1096); finish(("body", "tip"), ao=0.22, budget=6000)

# ------------------------------------------------------------------ gun ammunition
def shell_120():
    begin("shell_120", scale=1.8); S = 34
    lathe([(0, -488), (30, -488), (30, -492), (79, -492), (81.5, -489), (81.5, -479), (79, -476), (79, -470), (78.6, -384), (0, -384)], WN, seg=S); lathe([(0, -489), (11, -489), (12, -491)], "copper", seg=14, closed=False)
    lathe([(77.8, -386), (77.8, 58), (74, 82), (63, 118), (60, 124), (0, 124)], "sandbag", seg=S); hoop(77.8, -370, -362, 1.0, "black", S); hoop(77.8, -30, 6, 1.0, "yellow", S); hoop(77.8, -200, -194, 0.8, DK, S)
    # multi-purpose projectile with spike nose
    lathe([(59, 120), (59, 236), (56, 262), (44, 320), (30, 362), (26, 368), (0, 368)], DK, seg=S)
    for y in (134, 152): hoop(59, y, y+12, 2.0, "canvas", S, 1.2)
    hoop(59, 196, 212, 1.0, "yellow", S); lathe([(26, 364), (28, 367), (28, 378), (23, 384), (21, 460), (17, 474), (17, 488), (14, 492), (0, 492)], WN, seg=24); hoop(22.4, 398, 410, 1.0, DK, 24)
    mark("tip", 492, 0); finish(("body",), ao=0.10, budget=4500)

def shell_155():
    begin("shell_155", scale=1.8); S = 34
    lathe([(0, -350), (60, -350), (66, -346), (69, -338), (77.5, -282), (77.5, -60), (76, 10), (70, 90), (59, 170), (44, 244), (35, 280), (0, 280)], GRN, seg=S, smooth=False)
    lathe([(77, -268), (80.4, -265), (80.4, -258), (79, -256.6), (79, -253.4), (80.4, -252), (80.4, -245), (79, -243.6), (79, -240), (77, -238)], "copper", seg=S, closed=True)
    hoop(77.2, -30, -18, 1.4, WN, S); lathe([(63.5, 134), (65.2, 135), (61.7, 159), (60.2, 160)], "yellow", seg=S, closed=True); hoop(77.4, -120, -112, 1.0, "yellow", S)
    lathe([(35, 276), (36, 279), (36, 290), (33, 294), (24, 322), (15, 342), (9, 349), (0, 350)], "metal", seg=22); knob_ring(35.4, 280, 289, 16); lathe([(28.6, 306), (30.0, 306.6), (28.6, 311), (27.2, 311)], DK, seg=22, closed=True)
    mark("tip", 350, 0); finish(("body",), ao=0.10, budget=4000)

def mortar_shell_82():
    begin("mortar_shell_82"); S = 28
    lathe([(0, -98), (13, -98), (17, -86), (27, -62), (37, -32), (40.6, -10), (41, 4), (41, 24), (39.4, 46), (34, 78), (24, 108), (21, 114), (0, 114)], GRN, seg=S, smooth=True)
    for y in (4, 10, 16, 22): hoop(41, y-2, y+2, 0.9, GRN, S, 0.7)
    lathe([(37.0, 60), (38.0, 60.5), (36.4, 69.5), (35.6, 70)], "yellow", seg=S, closed=True)
    lathe([(21, 111), (22, 113), (22, 121), (18, 124), (16.6, 142), (12, 156), (7, 163), (0, 165)], "metal", seg=18); knob_ring(21.6, 114, 120, 14); hoop(17.4, 130, 133, 0.7, "red", 18)
    # tail boom with propellant rings and fins
    lathe([(0, -162), (10, -162), (12, -160), (12, -96), (0, -96)], WN, seg=16); lathe([(0, -162.6), (5, -162.6), (6, -161)], "brass", seg=10, closed=False)
    for i in range(3): lathe([(11.6, -112+i*7.4), (22, -112.4+i*7.4), (24, -110+i*7.4), (24, -107.6+i*7.4), (22, -105.6+i*7.4), (11.6, -106+i*7.4)], "canvas", seg=18, closed=True)
    spin(lambda: prism([(-164, 9), (-164, 39, 4), (-130, 39, 6), (-116, 26, 4), (-116, 9)], 1.3, mat=DK, b=0.5, reg=False), 10, 0)
    marks(165, -165); finish(("body", "tip"), ao=0.05, budget=4500)

def grenade_40():
    begin("grenade_40", step=3, rays=64); S = 26
    lathe([(0, -50.6), (19.6, -50.6), (21.8, -49), (21.8, -46), (20.2, -45), (20.2, -9), (19.4, -8), (0, -8)], "metal", seg=S); lathe([(0, -51.2), (4.4, -51.2), (5.2, -50.4)], "copper", seg=12, closed=False)
    hoop(20.2, -30, -28, 0.5, DK, S); lathe([(19, -9), (19, 12), (0, 12)], GRN, seg=S, closed=False); hoop(19, -5, 1, 1.0, "copper", S)
    lathe([(19, 10), (19.8, 11), (19.8, 17), (18.6, 23), (14.6, 34), (9, 43), (6, 46), (6, 50), (4.8, 51.4), (0, 51.6)], "brass", seg=S); hoop(19.8, 12.5, 15.5, 0.5, "yellow", S)
    mark("tip", 51, 0); finish(("body",), ao=0.03, budget=2000)

def casing(name, prof, primer, seg=10):
    """Spent case. One material on purpose: these get spawned by the hundred, the dark inside comes from the baked AO."""
    begin(name, step=2, rays=48); (r, y), y0 = prof[-1], prof[0][1]
    lathe([(0, y0+0.5), (primer, y0+0.5), (primer+0.3, y0)]+prof[1:]+[(r, y-7), (0, y-7)], "brass", seg=seg, closed=False)
    finish(("body",), ao=0.012, budget=400)

def casing_rifle(): casing("casing_rifle", [(0, -23), (5.1, -23), (5.4, -22.4), (5.4, -20.8), (4.5, -20.2), (4.5, -19), (5.3, -18.2), (5.1, 12), (3.7, 17), (3.7, 23), (3.0, 23)], 2.3)
def casing_pistol(): casing("casing_pistol", [(0, -9.8), (5.1, -9.8), (5.4, -9.2), (5.4, -8), (4.6, -7.4), (4.6, -6.6), (5.3, -6), (5.2, 9.8), (4.5, 9.8)], 2.3)

# ------------------------------------------------------------------ ammunition boxes
def ammo_box_556():
    begin("ammo_box_556", scale=1.6, step=6, rays=64); G = "paint_dark"; W, L = 148, 276; Z0, Z1 = -95, 72
    plan([(-W/2, -L/2, 14), (W/2, -L/2, 14), (W/2, L/2, 14), (-W/2, L/2, 14)], Z0, Z1, G, 2.5); plan([(-W/2-2, -L/2-2, 15), (W/2+2, -L/2-2, 15), (W/2+2, L/2+2, 15), (-W/2-2, L/2+2, 15)], Z0-1, Z0+9, G, 1.6)
    for s in (-1, 1):                                                                                                                                 # pressed panels
        prism([(-108, -74, 8), (108, -74, 8), (108, 40, 8), (-108, 40, 8)], s*(W/2-1), s*(W/2+2.6), G, 1.6); prism([(-92, -58, 6), (92, -58, 6), (92, 24, 6), (-92, 24, 6)], s*(W/2+2), s*(W/2+4.4), G, 1.4)
        prism([(-70, -34, 2), (-6, -34, 2), (-6, -6, 2), (-70, -6, 2)], s*(W/2+4.2), s*(W/2+4.8), "yellow", 0); xsec(rect(2*(W/2-50), 90, 5, 0, -15), s*(L/2-1), s*(L/2+2.4), G, 1.4)
    # lid
    plan([(-W/2-3.5, -L/2-3.5, 16), (W/2+3.5, -L/2-3.5, 16), (W/2+3.5, L/2+3.5, 16), (-W/2-3.5, L/2+3.5, 16)], 58, 84, G, 3); plan([(-W/2+14, -L/2+14, 10), (W/2-14, -L/2+14, 10), (W/2-14, L/2-14, 10), (-W/2+14, L/2-14, 10)], 82, 88, G, 2.4)
    for s in (-1, 1): sweep([(-100, 88, 90, 13, 9, 4), (100, 88, 90, 13, 9, 4)], G, m=2, cap=3, x=s*44)
    # folding carry handle
    for s in (-1, 1): box((26, 16, 12), (0, s*66, 90), WN, 2.4); cyl(3, -16, 16, WN, (s*66, 93), 'x', 8, 0.6)
    pipe(curve([(0, -66, 94), (0, -62, 101), (0, -48, 105), (0, 48, 105), (0, 62, 101), (0, 66, 94)], 3), 4.6, DK, 8); sweep([(-42, 105, 90, 15, 13, 5), (42, 105, 90, 15, 13, 5)], DK, m=2, cap=2)
    # latch at the front, hinge at the back
    y = L/2+3; xsec([(-20, 66, 3), (20, 66, 3), (20, 26, 5), (12, 0, 5), (-12, 0, 5), (-20, 26, 5)], y, y+5, WN, 1.4); cyl(4.4, -27, 27, WN, (y+5, 58), 'x', 10, 0.8); xsec([(-9, 12, 3), (9, 12, 3), (7, -12, 4), (-7, -12, 4)], y+4, y+13, WN, 1.6)
    pipe([(-24, y+5, 58), (-24, y+8, 74), (-20, y+6, 82), (20, y+6, 82), (24, y+8, 74), (24, y+5, 58)], 2.4, "metal", 6)
    for x in (-38, 0, 38): cyl(5.4, x-14, x+14, WN, (-y-2, 58), 'x', 10, 1)
    mark("ground", 0, Z0-1); finish(("body",), ao=0.06, budget=4500)

def along(pts, step):
    """Points at equal spacing along a smooth 2D path."""
    q = [V(p) for p in curve(pts, 12)]; out = [q[0]]; need = step
    for a, b in zip(q, q[1:]):
        d = (b-a).length
        while d > 1e-9 and need <= d: a = a+(b-a)*(need/d); d = (b-a).length; out.append(a); need = step
        need -= d
    return [tuple(p) for p in out]

def ammo_belt_box_762():
    begin("ammo_belt_box_762", scale=1.6, step=6, rays=64); G = "paint_dark"; Z0, Z1 = -84, 60; hw, hl = 50, 112
    # open box: four walls and a floor
    ob = plan([(-hw, -hl, 10), (hw, -hl, 10), (hw, hl, 10), (-hw, hl, 10)], Z0, Z1, G, 2, reg=False); cut(ob, box((2*hw-7, 2*hl-7, 200), (0, 0, Z0+106), None, 0, reg=False), b=0.9); keep(ob)
    for s in (-1, 1): prism([(-88, -62, 8), (88, -62, 8), (88, 34, 8), (-88, 34, 8)], s*(hw-1), s*(hw+2.4), G, 1.4); box((3, 10, 88), (s*(hw+2.8), -30, -14), G, 1.2); box((3, 10, 88), (s*(hw+2.8), 30, -14), G, 1.2)
    plan([(-hw-2, -hl-2, 11), (hw+2, -hl-2, 11), (hw+2, hl+2, 11), (-hw-2, hl+2, 11)], Z0-1, Z0+7, G, 1.4)
    # lid swung open on the left long side, latch and handle
    def lid(pts, d0, d1): return loft3([[V((-hw-4-d*0.954-v*0.30, u, Z1+4+v*0.954-d*0.30)) for u, v, _ in rc(pts)] for d in (d0, d1)], G, 40)
    lid([(-hl-3, 2, 8), (hl+3, 2, 8), (hl+3, 104, 8), (-hl-3, 104, 8)], 0, 6); lid([(-hl+16, 16, 6), (hl-16, 16, 6), (hl-16, 88, 6), (-hl+16, 88, 6)], 5, 9)
    for y in (-60, 0, 60): cyl(4.8, y-18, y+18, WN, (-hw-4, Z1), 'y', 10, 1)
    for s in (-1, 1): box((22, 5, 12), (0, s*(hl+2), 30), WN, 1.6); pipe(curve([(-16, s*(hl+4), 28), (-14, s*(hl+13), 14), (0, s*(hl+15), 8), (14, s*(hl+13), 14), (16, s*(hl+4), 28)], 4), 2.8, DK, 7)
    box((6, 34, 30), (hw+3, 0, 40), WN, 1.6); cyl(3.4, -22, 22, WN, (hw+6, 52), 'y', 8, 0.6)
    # rounds inside and the belt running out over the edge
    y = -36
    for i in range(6): belt("762r", [(-39+i*14.6, 34+(3 if i % 2 else 0))], y, steel=True)
    path = along([(-22, 44), (-6, 58), (14, 71), (36, 78), (55, 73), (65, 56), (68, 30), (67, 0), (68, -30), (66, -58), (74, -75), (90, -76), (106, -75)], 14.8); belt("762r", path, y, steel=True)
    mark("ground", 0, Z0-1); finish(("body",), ao=0.06, budget=6500)

MODELS = {f.__name__: f for f in (rocket_pg7, rocket_pg7_he, missile_atgm, missile_aa, missile_agm, rocket_70, rocket_122, bomb_250, shell_120, shell_155, mortar_shell_82, grenade_40, casing_rifle, casing_pistol, ammo_box_556, ammo_belt_box_762)}
if __name__ == "__main__": run(MODELS)
