"""Western firearms: carbine_556 dmr_762 lmg_556 gpmg_762 sniper_338 amr_50 smg_9 pistol_9 shotgun_12.
All numbers in mm from the bore axis (z) and the pistol grip (y), see weapons_lib.py."""
from weapons_lib import *

DK, WN, BK, RB, TAN, GRN = "metal_dark", "metal_worn", "polymer_black", "rubber", "polymer_tan", "polymer_green"

# ------------------------------------------------------------------ shared pieces
def sight_base(y0, y1, top, mat=DK):
    """Clamp that sits over a picatinny rail whose top surface is at z = top."""
    xsec(sym([(8.5, top+4.2, 1), (13.6, top+1.5, 1), (13.6, top-4.6), (10.6, top-6.8, 1)]), y0, y1, mat, 0.8)
    screw((13.4, (y0+y1)/2+4, top-1.6), 'x', 1, 3.2, 1.4, slot=False)

def flip_rear(y, top, line, mat=DK):
    """Flip-up rear sight: 8 mm aperture ring on a slim stem between two ears."""
    sight_base(y-16, y+14, top, mat); tube(6.3, 4.0, y-10.5, y-5.5, mat, (0, line), 'y', 18, 0.7)
    xsec([(6.5, top+3), (3.6, top+9, 4), (2.7, line-5.2), (-2.7, line-5.2), (-3.6, top+9, 4), (-6.5, top+3)], y-10.5, y-5.5, mat, 0.7)
    for s in (-1, 1): prism([(y-14, top+2), (y+6, top+2, 1), (y+1, top+8, 4), (y-4, line-4, 4), (y-11, line-4, 3), (y-14, line-11, 3)], s*10.8-1.5, s*10.8+1.5, mat, 0.7)
    cyl(2.0, -12.8, 12.8, WN, (y-8, top+6), 'x', 8); cyl(3.8, 12, 16.4, WN, (y-8, line-11), 'x', 10, 0.7)

def flip_front(y, top, line, mat=DK):
    """Flip-up front sight: 3 mm post between two hooked ears."""
    sight_base(y-14, y+12, top, mat); front_post(y, top+3, line, mat)
    cyl(2.0, -12.6, 12.6, WN, (y-8, top+4.5), 'x', 8)

def front_post(y, z0, line, mat=DK, ear=10.0, d=4.5):
    """Post with ears growing out of something at height z0."""
    xsec(sym([(4.0, line-12, 1), (4.6, line-15, 3), (7.6, z0+2), (7.6, z0)]), y-d, y+d, mat, 0.7)
    lathe([(2.7, line-12.3), (2.7, line-9.4), (1.5, line-8.4), (1.5, line)], WN, (0, y), 'z', 8)
    for s in (-1, 1):
        xsec([(s*(ear-3.8), z0), (s*(ear-0.6), z0), (s*(ear+0.6), z0+5, 4), (s*(ear+0.6), line-1, 7), (s*(ear-3.6), line+6.2), (s*(ear-4.9), line+4.4), (s*(ear-2.0), line-2, 5), (s*(ear-2.0), z0+7, 4)], y-d, y+d, mat, 0.7)
        prism([(y-d-6, z0), (y+d+4, z0), (y+d-0.5, z0+8, 3), (y-d+0.5, z0+10, 4)], s*(ear-0.7)-1.4, s*(ear-0.7)+1.4, mat, 0.6)

def birdcage(y0, y1, r=11.0, mat=DK, n=5, bore=4.2, step=60, washer=True, seg=18):
    """Slotted flash hider with a real hollow muzzle."""
    ob = lathe([(bore, y1), (r-1.4, y1), (r, y1-1.4), (r, y0+6.5), (r-1.8, y0+5), (r-1.8, y0), (bore, y0), (bore, y1)], mat, seg=seg, reg=False); L = y1-y0
    cut(ob, *[box((3.6, L*0.50, r*1.6), (math.sin(R(a))*r*1.1, y0+L*0.61, math.cos(R(a))*r*1.1), None, 0, (0, a, 0), reg=False) for a in [(i-(n-1)/2)*step for i in range(n)]], inner="black")
    keep(ob); cyl(bore+0.3, y0, y0+3, "black", seg=10)
    if washer: lathe([(r-1.4, y0-3), (r-0.2, y0-2), (r-1.4, y0)], WN, seg=14)

def bore_hole(y, r=4.0, depth=18, ro=9.0, mat=DK, seg=16):
    """Hollow muzzle end (crowned) from y-depth to y."""
    lathe([(r, y-depth), (ro, y-depth), (ro, y-1.2), (ro-1.2, y), (r+0.6, y), (r, y-1.0), (r, y-depth)], mat, seg=seg); cyl(r+0.2, y-depth, y-depth+2, "black", seg=10)

def pistol_grip(st, mat=BK, ribs=5):
    """Oval grip along (y, z) stations with finger ribs and a heel plate."""
    sweep(st, mat, m=2, cap=1.5)
    for i in range(ribs):
        x = (0.30+0.60*i/max(1, ribs-1))*(len(st)-1); j = min(int(x), len(st)-2); q = [st[j][c]+(st[j+1][c]-st[j][c])*(x-j) for c in range(5)]
        for s in (-1, 1): box((2.0, q[4]*0.50, 3.4), (s*(q[3]/2-0.2), q[0]-1, q[1]), mat, 0, (q[2], 0, 0) if s > 0 else (q[2], 0, 0))

def trigger(y, z, L=20, mat=WN, w=6.5): band([(y+1.5, z+2), (y-1.5, z-L*0.35, 6), (y-0.5, z-L*0.68, 6), (y+5, z-L)], w, 4.2, mat, 0.8)

def slot(ang, y, L, w, r, depth=14): return box((w, L, depth), (math.sin(R(ang))*r, y, math.cos(R(ang))*r), None, 0, (0, ang, 0), reg=False)

def ribs(n, y0, dy, at, size, mat, taper=(0.75, 0.6)):
    """Row of cheap raised ribs along y. size = (x, y, z) with z as the height; at = (x, z, roll)."""
    for i in range(n): box(size, (at[0], y0+i*dy, at[1]), mat, 0, (0, at[2], 0), taper)

def buttpad(y, z, w, h, t=10, r=12, mat=RB, grooves=5, tilt=0.0):
    """Rubber pad whose rear face is centred on (y, z); tilt > 0 leans its top forward (degrees)."""
    c, s = math.cos(R(90-tilt)), math.sin(R(90-tilt)); sweep([(y+t*s, z-t*c, 90-tilt, w, h, r), (y, z, 90-tilt, w-2, h-3, r)], mat, m=2, cap=2.2)
    for i in range(grooves): q = -h*0.36+h*0.72*i/max(1, grooves-1); box((w-5, 1.6, 3.4), (0, y+q*c, z+q*s), mat, 0, (-tilt, 0, 0))

def folded_leg(x, y0, z0, y1, z1, r=5.5, mat=DK, foot=1):
    """Bipod leg folded along the gun, foot at (y1, z1)."""
    d = V((0, y1-y0, z1-z0)).normalized(); a, b = V((x, y0, z0)), V((x, y1, z1)); m = a+(b-a)*0.55
    pipe([a, m], r, mat, 8); pipe([m-d*4, m+d*4], r+1.6, WN, 8); pipe([m, b], r*0.78, WN, 8)
    if foot: prism([(y1-6, z1+7, 2), (y1+6, z1+7, 2), (y1+9, z1-6, 3), (y1-9, z1-6, 3)], x-6.5, x+6.5, RB, 1.4)

def belt(cal, path, y, n0=0, steel=False, link=DK):
    """Rounds lying along +y at (x, z) points of `path` (their centres)."""
    rr, rb, ls, lc = CART[cal][:4]
    for x, z in path[n0:]:
        cart(cal, (x, y, z), seg=6, steel=steel); lathe([(rb+0.9, y+lc*0.30), (rb+0.9, y+lc*0.62)], link, (x, z), seg=6)

# ------------------------------------------------------------------ AR family
def ar_core(g=0.0, w=0.0, magw=22.5, magl=62.0, mat=DK, grip=BK):
    """Lower + upper receiver, controls, grip. g stretches the magwell/port region (7.62 version), w widens everything."""
    hw = 11+w; f = 157+g; ctl = DK if mat != DK else WN
    prism([(-37, -12.6, 1), (-39, 4, 4), (-46, 10, 5), (-48, -8, 6), (-40, -21, 7), (-20, -36, 8), (4, -43, 4), (34, -42, 2), (84, -41, 4), (90, -41, 1), (f-1, -30, 3), (f, -12.6, 1)], hw, mat=mat, b=1.3)
    mw = prism([(84, -20, 6), (f, -20, 3), (f-2, -45, 6), (f-4, -63, 1.5), (81, -65, 1.5), (83, -45, 8)], hw+2.8, mat=mat, b=1.6, reg=False)
    cut(mw, box((magw+1.4, magl+1.6, 50), (0, 121+g/2, -46), None, 0, reg=False), b=0.9, inner="black"); keep(mw)
    for s in (-1, 1): prism([(92, -26, 3), (f-8, -26, 3), (f-9, -52, 4), (90, -54, 4)], s*(hw+2.0), s*(hw+3.8), mat, 0.9)                 # raised magwell panels
    xsec(ngon(16.8, 16, soft=True), -47, -36, mat, 1.2)
    up = xsec(sym([(8.8, 24.4), (9.4+w, 19.6), (13.0+w, 13.8, True), (14.9+w, 6.8, True), (15.2+w, -1, True), (14.2+w, -7.4, True), (11.4+w, -12.4)]), -38, f, mat, 1.2, reg=False)
    cut(up, box((24, 66+g, 19), (13, 95+g/2, 0), None, 0, reg=False), b=0.8, inner="black"); keep(up)
    prism([(59, -12.4), (130+g, -12.4), (130+g, -9.6, 1), (59, -9.6, 1)], 12+w, 16.4+w, mat, 0.6)                                      # port lip
    cyl(1.6, 58, 133+g, ctl, (15.8+w, -11.4), 'y', 6)                                                                                 # dust cover rod
    box((1.8, 65+g, 16), (16.8+w, 95+g/2, -20.5), DK, 0.5); box((1.2, 52+g, 3), (18+w, 95+g/2, -21), DK, 0)                            # open dust cover
    plan([(12+w, 60), (20.5+w, 52, 2), (20.5+w, 45, 2), (12+w, 32)], -5.5, 9.5, mat, 1.3)                                              # brass deflector
    lathe([(8.2, 6), (8.2, -14), (5.6, -15), (5.6, -20), (7.0, -20.6), (7.0, -24.5), (6.2, -25.4)], ctl, seg=12, rot=(0, 0, 24), org=(12.2+w, 27, 5.5))   # forward assist
    for y, z in ((-19, -20.5), (f-9, -20.5)): pin(y, z, hw+1.4, 3.6, WN, 10, 0.6)
    for y, z in ((44, -30), (62, -22.5)): pin(y, z, hw+0.6, 2.2, WN, 8, 0)
    cyl(4.6, -hw-3, hw+3, ctl, (19, -27), 'x', 10, 0.7)                                                                                # selector drum + levers
    for s in (-1, 1): prism([(15, -23.5, 3), (21, -23.0, 3), (38, -29), (37, -33), (20, -31, 4), (15, -30, 3)], s*(hw+2.4), s*(hw+5.0), ctl, 0.8)
    prism([(82, -16, 2), (92, -14, 2), (93, -27, 3), (90, -42, 2), (83, -42, 2), (84, -28, 4)], -hw-6.4, -hw-2.0, ctl, 0.9)             # bolt catch paddle
    box((1.2, 7, 9), (-hw-6.6, 87, -20), WN, 0)
    prism([(70, -26, 3), (86, -26, 2), (86, -43, 2), (70, -43, 5)], hw-0.5, hw+2.6, mat, 0.8); cyl(5.2, hw+2, hw+5.2, WN, (78, -34), 'x', 10, 0.8)   # mag release
    trigger(51, -40, 23); band([(85, -43), (82, -62, 6), (62, -69, 12), (42, -66, 6), (31, -52)], 11, 3.4, mat, 0.8)
    pistol_grip([(12, -39, -14, 22, 50, 7), (9, -52, -20, 24, 45, 9), (2, -70, -23, 28, 43, 11), (-7, -92, -23, 28.5, 45, 11), (-21, -127, -23, 27, 49, 10)], grip)
    sweep([(-16.5, -116, -23, 29.2, 50, 11), (-22, -129, -23, 29.2, 51, 11)], grip, m=2, cap=1.2)
    return f

def ar_bolt(g=0.0, w=0.0):
    part("bolt", (0, -44, 19))
    lathe([(4, 126+g), (9.5, 126+g), (9.5, 120+g), (11.8, 118+g), (11.8, 40)], WN, seg=14)                                             # carrier seen through the port
    for y in (78, 85, 92, 99): box((1.6, 3, 9), (11.8, y+g*0.6, 2), DK, 0)
    box((3, 13, 6), (10.8, 111+g, -5.5), DK, 0.6)
    plan([(5, -36), (5, -40), (17, -41, 2), (27, -43.5, 2), (27, -51, 3), (16, -53, 3), (-16, -53, 3), (-29, -51, 3), (-29, -42, 2), (-17, -41, 2), (-5, -40), (-5, -36)], 14.6, 23.2, DK, 1.2)
    for s in (-1, 1):
        for i in range(3): box((1.8, 9.5, 9.6), (s*(19+i*3.2), -47.2, 18.9), DK, 0)
    plan([(-30.5, -39, 1.5), (-24, -39, 2), (-24, -52, 2), (-33, -52, 3), (-33, -44, 3)], 15.4, 22.4, WN, 0.9)                         # latch
    part("body")

def buffer_tube(y1, mat=DK):
    cyl(14.2, y1, -46, mat, seg=16, ch=1)
    cn = lathe([(17.8, -62), (18.6, -61), (18.6, -52), (17.8, -51)], mat, seg=16, reg=False)
    cut(cn, *[box((5, 5, 5), (18.6*math.cos(R(a)), -61, 18.6*math.sin(R(a))), None, 0, (0, -a, 0), reg=False) for a in range(30, 390, 60)]); keep(cn)
    xsec([(17, 15, 6), (17, -14, 8), (9, -27, 5), (-9, -27, 5), (-17, -14, 8), (-17, 15, 6)], -51.5, -46.5, mat, 0.8); ring_loop((-21, -49, -12), 11, 24, 2.0, 'xz')

def box_mag(st, mat, cal, n=2, dd=(-17, 0, 17), base=BK, steel=False, first=None, ribw=7.0):
    """Curved box magazine through stations, embossed side ribs, floor plate, top rounds. st[0] is inside the gun."""
    sweep(st, mat, m=1, cap=0.8); w = st[1][3]
    for d in dd:
        for s in (-1, 1): sweep([(q[0]+d*math.cos(R(q[2])), q[1]+d*math.sin(R(q[2])), q[2], 1.8, ribw) for q in st[1:]], mat, m=0, cap=0, x=s*(w/2+0.3))
    y, z, a, w, d = st[-1][:5]; c, si = math.cos(R(a)), math.sin(R(a)); sweep([(y-si*-1.5, z+c*1.5, a, w+3, d+4.5, 3), (y+si*7, z-c*7, a, w+3, d+5.5, 3)], base, m=1, cap=1.4)
    rr = CART[cal][0]; y0, z0 = first or (st[0][0]-st[0][4]/2+2, st[0][1]+rr*0.45)
    for i in range(n): cart(cal, ((rr*0.72 if i % 2 == 0 else -rr*0.72), y0, z0-i*rr*1.05), (0, 1, 0.06), steel=steel)

def carbine_556():
    begin("carbine_556", 78); T = TAN
    ar_core(); rail(-36, 156, 24.3); buffer_tube(-205)
    # collapsible stock
    xsec(sym([(12, 19.5, 5), (20, 10, 8), (20, -8, 8), (12, -21, 5)]), -268, -112, T, 2.0)
    web = prism([(-116, -16), (-268, -10), (-272, -108, 9), (-258, -112, 10), (-236, -92, 16), (-150, -40, 18), (-122, -34, 8)], 10.5, mat=T, b=2.4, reg=False)
    cut(web, prism([(-160, -29, 4), (-250, -29, 6), (-252, -88, 8), (-240, -80, 8)], 30, mat=None, b=0, reg=False), b=1.6); keep(web)
    sweep([(-262, -46, 90, 24, 128, 10), (-271, -47, 90, 31, 131, 13)], T, m=2, cap=1.5); buttpad(-280, -47, 30, 129, 10, 13)
    prism([(-128, -20, 2), (-182, -20, 3), (-186, -27, 3), (-150, -33, 5), (-126, -30, 4)], 7, mat=BK, b=1.2)                          # adjustment lever
    for s in (-1, 1): cyl(6.5, s*9, s*12.2, WN, (-262, -96), 'x', 10, 0.8); prism([(-238, 7, 2), (-134, 7, 2), (-134, 3, 2), (-238, 3, 2)], s*19.4, s*20.8, T, 0.6)
    # quad rail
    a, c = 21.5, 10.5; hg = xsec([(c, a), (a, c), (a, -c), (c, -a), (-c, -a), (-a, -c), (-a, c), (-c, a)], 163, 400, T, 1.4, reg=False)
    cut(hg, cyl(17.0, 150, 410, None, seg=14, reg=False), *[slot(q, 188+i*38, 21, 8, 24) for i in range(6) for q in (45, -45)], b=0.8); cut(hg, *[slot(q, 200+i*66, 26, 8, 24) for i in range(3) for q in (135, -135)]); keep(hg)
    rail(158, 400, 24.3, T); rail(168, 398, a-0.6, T, 'b'); rail(168, 398, a-0.6, T, 'l'); rail(168, 398, a-0.6, T, 'r'); xsec(rect(20, 6, 0, 0, 22), 160, 400, T, 0)
    cyl(20.5, 156.5, 164, DK, seg=16, ch=1.0)
    for s in (-1, 1):                                                                                                                  # rubber ladder covers
        for y in (214, 278): box((5.4, 62, 23.5), (s*26.6, y+31, 0), BK, 1.6); ribs(5, y+8, 11.5, (s*29.6, 0, s*90), (19, 6.5, 2), BK)
        cyl(6.0, s*20, s*23.5, WN, (183, -15.5), 'x', 10, 0.8)
    lathe([(10.5, 157), (10.5, 230), (9.2, 236), (9.2, 505), (8.2, 507), (8.2, 516)], DK, seg=16); cyl(13.4, 372, 393, DK, seg=12, ch=1); cyl(3.0, 165, 380, WN, (0, 14.5), 'y', 6)
    birdcage(518, 564)
    part("irons", (0, 0, 31.5)); flip_rear(-14, 31.5, 66); flip_front(384, 31.5, 66); part("body"); ar_bolt()
    part("mag", (0, 121, -62))
    box_mag([(121, -16, 0, 21.5, 60, 2.5), (121, -62, 0, 22, 60.5, 2.5), (121.8, -96, 3, 22, 60.5, 2.5), (125.5, -127, 9, 22, 60.5, 2.5), (131.5, -154, 14, 22, 60.5, 2.5), (139.5, -181, 18, 22, 60.5, 2.5)], WN, "556")
    part("body")
    mark("muzzle", 565, 0); mark("eject", 95, 1, 17); mark("grip_l", 296, -30); mark("sight", -22, 66); mark("rail", 60, 31.5)
    mark("under", 330, -28); mark("side", 372, 0, -28, (0, -90, 0)); mark("stock", -282, -46); finish(GUN+("irons",), front=384)

def dmr_762():
    begin("dmr_762", 80); T = TAN; g, w = 22, 1.2
    f = ar_core(g, w, 27, 82, T, BK); rail(-36, f-1, 24.3); buffer_tube(-60, T)
    # fixed A2 style stock with cheek riser
    sweep([(-60, -1, 90, 38, 38, 14), (-90, -7, 90, 39, 50, 14), (-160, -21, 90, 38, 80, 13), (-240, -34, 90, 38, 107, 13), (-296, -42, 90, 38, 122, 13)], T, m=2, cap=1.5); buttpad(-305, -42, 37, 121, 10, 13)
    sweep([(-108, 18, 90, 35, 13, 6), (-120, 20, 90, 37, 17, 7), (-214, 20, 90, 37, 17, 7), (-226, 18, 90, 35, 13, 6)], BK, m=2, cap=1)
    for s in (-1, 1):
        prism([(-120, -8, 4), (-268, -14, 6), (-270, -74, 10), (-236, -64, 10), (-130, -24, 6)], s*18.6, s*20.2, T, 0.8); screw((s*20.0, -252, -28), 'x', s, 4, 1); cyl(4.2, s*17, s*21, WN, (-150, 6), 'x', 10, 0.8)
    ring_loop((0, -262, -103), 24, 13, 2.2, 'xz'); box((14, 12, 6), (0, -262, -96), DK, 1)
    # long free float handguard with M-LOK slots
    q = [(9.5, 22.5), (22.5, 9.5), (22.5, -9.5), (9.5, -22.5)]; hg = xsec(sym(q), f+4, 505, T, 1.6, reg=False)
    cut(hg, cyl(18.6, 150, 520, None, seg=14, reg=False), *[slot(a, 214+i*50, 33, 8, 24, 10) for i in range(6) for a in (90, -90, 45, -45)], b=0.7); cut(hg, *[slot(180, 239+i*50, 33, 8, 24, 10) for i in range(5)]); keep(hg)
    rail(f, 505, 24.3, DK); xsec(rect(20, 5, 0, 0, 22.6), f+3, 505, T, 0); cyl(22.6, f-0.5, f+7, DK, seg=16, ch=1.2)
    for s in (-1, 1): screw((s*22.5, f+16, 0), 'x', s, 3.6, 1.2)
    lathe([(12, f), (12, 330), (10.6, 336), (10.6, 688), (9.4, 689)], DK, seg=16); cyl(3.2, f, 420, WN, (0, 15.5), 'y', 6); cyl(14.6, 410, 436, DK, seg=12, ch=1); birdcage(691, 737, 12)
    part("irons", (0, 0, 31.5)); flip_rear(-14, 31.5, 66); flip_front(488, 31.5, 66); part("body"); ar_bolt(g, w)
    part("mag", (0, 132, -62)); box_mag([(132, -18, 0, 26, 80, 3), (132, -62, 0, 26.6, 80.5, 3), (133, -100, 3, 26.6, 80.5, 3), (136.5, -139, 6, 26.6, 80.5, 3)], WN, "762n", dd=(-24, 0, 24), ribw=9); part("body")
    mark("muzzle", 738, 0); mark("eject", 106, 1, 18); mark("grip_l", 370, -32); mark("sight", -22, 66); mark("rail", 70, 31.5)
    mark("under", 455, -23); mark("side", 470, 0, -23, (0, -90, 0)); mark("stock", -306, -42); finish(GUN+("irons",), front=488)

# ------------------------------------------------------------------ machine guns
def ring_front(y, z0, line, mat=DK, ro=10.8, hw=5.0, d=6):
    """Post inside a protective ring on a pedestal that starts at height z0."""
    tube(ro, ro-2.2, y-d, y+d, mat, (0, line), 'y', 18, 0.6); lathe([(2.6, line-ro+1), (2.6, line-ro+3.4), (1.5, line-ro+4.4), (1.5, line)], WN, (0, y), 'z', 8)
    prism([(y-d-8, z0), (y+d+7, z0), (y+d, line-ro+1, 3), (y-d, line-ro+1, 3)], hw, mat=mat, b=1.2)

def ring_rear(y, z0, line, mat=DK, hw=10):
    """Aperture ring on a block with windage and elevation drums."""
    tube(6.4, 4.0, y-3, y+3, mat, (0, line), 'y', 18, 0.7); xsec(sym([(2.8, line-5.4), (3.6, line-9, 3), (hw*0.75, z0+9, 3), (hw*0.75, z0)]), y-3, y+3, mat, 0.7)
    prism([(y-12, z0), (y-12, z0+9, 3), (y-4, z0+13, 3), (y+12, z0+9, 4), (y+16, z0)], hw, mat=mat, b=1.2)
    for s in (-1, 1): prism([(y-9, z0+6), (y+6, z0+6), (y+3, line-6, 3), (y-6, line-6, 3)], s*(hw-1)-1.4, s*(hw-1)+1.4, mat, 0.6)
    lathe([(6.0, hw-1), (6.0, hw+1.5), (7.4, hw+2.2), (7.4, hw+7), (6.4, hw+8)], WN, (y, z0+7), 'x', 12)

def mg_grip(z, bk=BK): pistol_grip([(12, z+34, -14, 24, 50, 7), (8, z+20, -20, 26, 45, 9), (1, z, -22, 29, 44, 11), (-8, z-22, -22, 29.5, 46, 11), (-19, z-48, -22, 28, 49, 10)], bk)

def heat_shield(y0, y1, r, a0, a1, rows, n, mat=DK, L=16, w=5.5, t=2.2):
    ob = xsec(arc(0, 0, r, a0, a1, 10)+arc(0, 0, r-t, a1, a0, 10), y0, y1, mat, 0.6, reg=False); st = (y1-y0)/n
    cut(ob, *[slot(a, y0+st*(i+0.5), L, w, r, 8) for a in rows for i in range(n)]); keep(ob); return ob

def lmg_556():
    begin("lmg_556", 92); L = 70
    prism([(-58, 10, 3), (-58, -32, 6), (-34, -46, 4), (228, -46, 3), (232, -34, 3), (232, 15, 2), (-50, 15, 3)], 19, b=1.6)               # receiver channel
    for s in (-1, 1):
        prism([(-42, 2, 3), (48, 2, 3), (62, -14, 4), (62, -34, 3), (-42, -34, 5)], s*18.4, s*20.6, DK, 0.9)
        prism([(112, -20, 3), (224, -20, 3), (224, -40, 3), (112, -40, 3)], s*18.4, s*20.4, DK, 0.9)
        for y, z in ((-34, -4), (-34, -28), (40, -4), (54, -28), (120, -30), (216, -30), (216, 6)): cyl(2.7, s*18.6, s*21.6, WN, (y, z), 'x', 6)
    box((1.2, 54, 17), (18.9, 84, -25), "black", 0); prism([(56, -15, 2), (112, -15, 2), (112, -12, 1), (56, -12, 1)], 18.5, 23.5, DK, 0.6)     # ejection port + lip
    plan([(-46, 108, 5), (-46, 200, 5), (24, 200, 2), (24, 108, 2)], 11.5, 17, DK, 1.0)                                                         # feed tray
    prism([(6, 16), (6, 29, 5), (44, 42, 9), (196, 42, 6), (218, 31, 6), (218, 16)], 21, b=2.2); box((1.4, 84, 11), (-20.6, 154, 23), "black", 0)   # top cover, belt mouth
    prism([(110, 30, 2), (198, 30, 2), (198, 33.5, 1), (110, 33.5, 1)], -26, -20, DK, 0.8)
    for s in (-1, 1): prism([(70, 36), (200, 36), (200, 39.5, 1), (70, 39.5, 1)], s*20.4, s*22.2, DK, 0.6)
    cyl(5.4, -24.5, 24.5, WN, (20, 24), 'x', 10, 1); cyl(4.6, -23, 23, WN, (212, 22), 'x', 10, 0.8); rail(66, 190, 42)
    ring_rear(28, 36, L)
    # barrel group, carry handle
    lathe([(16, 212), (16, 246), (11.4, 250), (11.4, 466), (10.4, 470), (10.4, 688)], DK, seg=16); birdcage(690, 742, 12.8, n=5)
    cyl(17.6, 222, 240, DK, seg=14, ch=1.2); pipe(curve([(6, 231, 14), (22, 231, 27), (34, 236, 36), (36, 250, 39)], 3), 4.6, DK, 8)
    lathe([(7, 240), (10, 242), (10, 262), (9, 266), (9, 274), (10, 278), (10, 298), (9, 302), (9, 310), (10, 314), (10, 332), (7, 335)], BK, (37, 40), seg=12, smooth=True)
    heat_shield(246, 446, 18.5, -8, 188, (-48, 0, 48), 6)
    cyl(10.8, 230, 470, WN, (0, -27), seg=12); prism([(458, 13), (494, 13), (496, -30, 4), (490, -40, 5), (456, -40, 5)], 11.5, b=1.8)
    lathe([(11, 492), (13.6, 494), (13.6, 507), (9.5, 509), (9.5, 516)], WN, (0, -27), seg=12); box((5, 7, 13), (0, 501, -44), WN, 1); ring_front(478, 10, L)
    # polymer handguard, folded bipod
    xsec(sym([(20, -2, 3), (27, -10, 6), (27, -36, 10), (13, -52, 9)]), 236, 436, BK, 2.6)
    for s in (-1, 1): ribs(9, 262, 18.5, (s*27.2, -23, s*90), (27, 9, 2.4), BK); folded_leg(s*15, 452, -52, 262, -63); cyl(4, s*9, s*24, WN, (452, -49), 'x', 8, 0.6)
    box((30, 22, 13), (0, 452, -45), DK, 2)
    # trigger group, grip, stock
    prism([(-34, -44), (90, -44), (90, -54, 4), (-20, -62, 7)], 14, mat=BK, b=2); trigger(54, -54, 24); band([(88, -50), (87, -82, 8), (46, -88, 8), (33, -70)], 12, 3.6, DK, 0.8); mg_grip(-90); cyl(4.4, -17, 17, WN, (40, -52), 'x', 10, 0.6)
    prism([(-56, 12, 4), (-298, 16, 8), (-306, -90, 10), (-290, -104, 10), (-236, -80, 24), (-150, -44, 20), (-96, -36, 12), (-56, -36, 4)], 17.5, mat=BK, b=5)
    for s in (-1, 1): prism([(-100, -2, 6), (-272, 0, 8), (-276, -70, 12), (-240, -58, 14), (-150, -28, 10), (-104, -22, 6)], s*17, s*18.8, BK, 1.0)
    buttpad(-311, -38, 36, 116, 12, 13, tilt=4.3); ring_loop((0, -262, -92), 24, 13, 2.2, 'xz', rot=(20, 0, 0)); cyl(17.5, -60, -52, DK, (0, -10), seg=14, ch=1)
    part("bolt", (0, 176, -6))
    box((3.4, 46, 11), (20.4, 176, -6), WN, 0.8); box((22, 13, 9), (32, 188, -6), WN, 1.6); lathe([(5, 40), (7.6, 42), (7.6, 60), (5.5, 62)], BK, (188, -6), 'x', 12, smooth=True); part("body")
    box((1.0, 150, 7), (19.0, 140, -6), "black", 0)
    # 200 round box and belt
    part("mag", (-12, 150, -50)); xsec(rect(92, 104, 12, -12, -112), 78, 222, GRN, 4.5); xsec(rect(96, 20, 6, -12, -68), 75, 225, GRN, 3)
    for y in (104, 128, 152, 176, 200):
        for s in (-1, 1): box((3, 10, 66), (-12+s*46.2, y, -118), GRN, 1.2)
    box((26, 6, 26), (-12, 227, -72), DK, 1.5); box((26, 6, 26), (-12, 73, -72), DK, 1.5); box((40, 100, 12), (-6, 150, -53), GRN, 2); xsec([(-54, -58, 3), (-54, -42, 5), (-34, -42, 3), (-34, -58)], 112, 196, GRN, 1.5)
    belt("556", [(-45, -42), (-49, -32), (-51.5, -21.5), (-51, -10.5), (-48, 0), (-42.5, 9.5), (-34.5, 17), (-25, 22)], 122); part("body")
    mark("muzzle", 743, 0); mark("eject", 84, -25, 21); mark("grip_l", 336, -58); mark("sight", 25, L); mark("rail", 128, 49.2)
    mark("under", 410, -53); mark("side", 412, -20, -28, (0, -90, 0)); mark("stock", -313, -38); finish(front=478)

def ladder_rear(y, z0, line, mat=DK):
    """Raised ladder sight with an aperture slide."""
    prism([(y-14, z0), (y-14, z0+7, 2), (y+16, z0+7, 3), (y+22, z0)], 13, mat=mat, b=1.2)
    for s in (-1, 1): box((3.2, 4.4, line-z0+12), (s*10.4, y, (z0+line+12)/2), mat, 0.7)
    box((24, 4.4, 3.4), (0, y, line+12.5), mat, 0.7); tube(6.4, 4.0, y-3.6, y+3.6, WN, (0, line), 'y', 18, 0.7)
    for s in (-1, 1): box((7.6, 5.6, 5.4), (s*9.4, y, line), WN, 0.9)
    cyl(3.6, 13, 18, WN, (y, line), 'x', 10, 0.7); cyl(2.6, -14.5, 14.5, WN, (y, z0+5), 'x', 8)

def gpmg_762():
    begin("gpmg_762", 98); L = 70
    prism([(-64, 12, 3), (-64, -44, 7), (-40, -50, 3), (298, -50, 3), (302, -20, 3), (302, 15, 2), (-56, 15, 3)], 20.5, b=1.8)
    for s in (-1, 1):
        for y0, y1, z0, z1 in ((-50, 88, -44, -8), (100, 292, -44, -26)): prism([(y0, z1, 4), (y1, z1, 4), (y1, z0, 4), (y0, z0, 4)], s*20, s*22.4, DK, 1.0)
        for y, z in ((-42, -15), (-42, -38), (20, -15), (80, -15), (80, -38), (110, -35), (170, -35), (230, -35), (284, -35), (292, 4)): cyl(3.0, s*20, s*23.8, WN, (y, z), 'x', 6)
    plan([(-52, 146, 5), (-52, 246, 5), (26, 246, 2), (26, 146, 2)], 10.5, 16, DK, 1.0)                                                          # feed tray
    prism([(22, 15), (22, 30, 6), (62, 44, 10), (268, 44, 8), (292, 32, 6), (292, 15)], 23, b=2.6); box((1.4, 92, 12), (-22.6, 196, 23), "black", 0)
    prism([(148, 31, 2), (248, 31, 2), (248, 35, 1), (148, 35, 1)], -30, -21, DK, 0.8); cyl(6, -27, 27, WN, (36, 24), 'x', 10, 1); cyl(5, -25, 25, WN, (284, 22), 'x', 10, 0.8); rail(76, 262, 44)
    ladder_rear(-22, 14, L)
    lathe([(17, 290), (17, 322), (13.2, 328), (13.2, 560), (11.8, 566), (11.8, 868)], DK, seg=16); birdcage(870, 926, 13.6, n=5)
    # gas cylinder, collar, front sight, forearm with rails
    cyl(12, 300, 588, WN, (0, -33), seg=12); lathe([(12, 586), (15.4, 588), (15.4, 606), (11, 609), (11, 618)], DK, (0, -33), seg=12); ribs(1, 598, 0, (0, -49, 180), (6, 12, 4), WN)
    prism([(566, 12, 4), (584, 12, 4), (586, -40, 6), (560, -40, 6)], 12, b=2); cyl(15.6, 784, 822, DK, seg=14, ch=1.4); front_post(802, 14, L, ear=11)
    xsec(sym([(21, -4, 3), (28, -12, 6), (28, -42, 8), (14, -56, 7)]), 306, 520, BK, 2.8)
    for s in (-1, 1): ribs(9, 330, 20.5, (s*28.4, -27, s*90), (28, 9, 2.6), BK)
    heat_shield(310, 548, 20, -6, 186, (-50, 0, 50), 7, BK, 19, 6.5)
    # carry handle, folded bipod
    cyl(18.5, 326, 346, DK, seg=14, ch=1.2); pipe(curve([(8, 336, 14), (26, 338, 25), (38, 344, 33), (42, 358, 36)], 3), 5.2, DK, 8)
    lathe([(7, 346), (10.6, 348), (10.6, 370), (9.4, 374), (9.4, 384), (10.6, 388), (10.6, 410), (9.4, 414), (9.4, 424), (10.6, 428), (10.6, 446), (7, 449)], BK, (43, 37), seg=12, smooth=True)
    box((38, 20, 14), (0, 548, -51), DK, 2.2)
    for s in (-1, 1):
        prism([(552, -52, 4), (552, -64, 4), (330, -73, 3), (330, -64, 3)], s*20-4, s*20+4, DK, 1.4); prism([(336, -60, 2), (326, -58, 2), (312, -78, 4), (340, -78, 4)], s*20-9, s*20+9, DK, 1.6); cyl(4.4, s*12, s*28, WN, (548, -56), 'x', 8, 0.6)
    # trigger group, stock
    prism([(-36, -48), (104, -48), (104, -60, 5), (-20, -68, 7)], 15.5, mat=DK, b=2); trigger(54, -60, 24); band([(100, -56), (99, -89, 8), (48, -95, 8), (34, -76)], 13, 3.8, DK, 0.8); mg_grip(-96); cyl(4.6, -18.5, 18.5, WN, (38, -58), 'x', 10, 0.6)
    prism([(-64, 8, 4), (-300, 8, 10), (-312, -100, 10), (-296, -118, 10), (-262, -104, 20), (-150, -56, 20), (-64, -42, 4)], 19, mat=BK, b=5.5); cyl(20, -74, -58, DK, (0, -16), seg=14, ch=1.4)
    for s in (-1, 1): prism([(-96, -6, 6), (-276, -6, 8), (-284, -84, 14), (-250, -78, 16), (-150, -38, 10), (-100, -30, 6)], s*18.4, s*20.4, BK, 1.0); screw((s*20.2, -262, -24), 'x', s, 4.6, 1.2)
    buttpad(-316, -48, 39, 120, 14, 13, tilt=6.3); ring_loop((0, -262, -112), 26, 14, 2.4, 'xz', rot=(22, 0, 0)); box((1.0, 170, 8), (20.4, 176, -8), "black", 0)
    part("bolt", (0, 232, -8)); box((3.4, 52, 12), (22, 232, -8), WN, 0.8); box((24, 15, 10), (34, 246, -8), WN, 1.8); lathe([(6, 43), (8.6, 45), (8.6, 66), (6.5, 68)], BK, (246, -8), 'x', 12, smooth=True)
    # belt pouch box on the left
    part("mag", (-62, 196, -14)); xsec([(-100, -18, 8), (-34, -18, 5), (-30, -112, 12), (-100, -112, 14)], 134, 258, GRN, 4.5); xsec([(-103, -12, 6), (-31, -12, 4), (-31, -32, 3), (-103, -32, 4)], 131, 261, GRN, 3)
    for y in (160, 196, 232): box((3, 12, 62), (-100.4, y, -70), GRN, 1.2)
    for y in (129.5, 262.5): box((24, 5, 28), (-66, y, -34), DK, 1.4)
    box((16, 90, 9), (-30, 196, -36), DK, 1.5)
    belt("762n", [(-66, -8), (-64, 5), (-57, 16), (-46, 22.5), (-33, 25)], 160); part("body")
    mark("muzzle", 927, 0); mark("eject", 120, -52); mark("grip_l", 400, -62); mark("sight", -25.6, L); mark("rail", 170, 51.2)
    mark("under", 490, -57); mark("side", 500, -24, -29, (0, -90, 0)); mark("stock", -318, -48); finish(front=802)

# ------------------------------------------------------------------ bolt action and .50
def sniper_338():
    begin("sniper_338", 78); L = 55; G = GRN
    st = prism([(434, -8, 6), (438, -36, 14), (420, -52, 14), (194, -60, 6), (188, -68, 4), (84, -70, 4), (74, -79, 6), (34, -83, 8), (22, -96, 14), (14, -128, 8), (6, -139, 8), (-26, -143, 8), (-60, -134, 20), (-140, -112, 30), (-220, -118, 20), (-312, -136, 10), (-318, -124, 6), (-318, -2, 8), (-262, 2, 20), (-120, 0, 20), (-60, -10, 20), (-34, -6, 4)], 20.5, mat=G, b=4.5, reg=False)
    cut(st, prism([(-26, -36, 14), (-74, -30, 18), (-92, -58, 22), (-74, -104, 18), (-44, -112, 14), (-30, -86, 24)], 40, mat=None, b=0, reg=False), prism([(38, -44, 4), (76, -44, 4), (78, -71, 5), (44, -76, 10), (34, -66, 10)], 40, mat=None, b=0, reg=False), box((29, 104, 60), (0, 136, -60), None, 0, reg=False), b=2.4); keep(st)
    for s in (-1, 1):
        for y, z in ((404, -30), (300, -34), (206, -36), (66, -28), (-12, -24), (-122, -24), (-128, -88), (-286, -24), (-286, -104)): screw((s*20.4, y, z), 'x', s, 4.2, 0.9, WN)
        prism([(390, -16, 3), (222, -16, 3), (222, -23, 3), (390, -23, 3)], s*20, s*21.8, G, 0.9); cyl(5.4, s*18, s*22.4, WN, (-228, -60), 'x', 10, 0.8)
    sweep([(-116, 8, 90, 32, 16, 7), (-130, 12, 90, 36, 24, 9), (-246, 12, 90, 36, 24, 9), (-258, 8, 90, 32, 16, 7)], BK, m=2, cap=1.5)
    for i in range(3): sweep([(-316-i*4, -64, 90, 38.5, 124, 9), (-319.6-i*4, -64, 90, 38.5, 124, 9)], BK if i % 2 == 0 else DK, m=2, cap=0.8)
    buttpad(-341, -64, 38, 124, 14, 12); cyl(6, -158, -132, DK, (0, -292), 'z', 10, 1); cyl(9, -164, -157, RB, (0, -292), 'z', 12, 2)
    # action, rail, barrel, brake
    ac = lathe([(15, -24), (17.6, -21), (17.6, 234), (16, 238)], DK, seg=20, reg=False); cut(ac, box((26, 100, 22), (13, 142, 7), None, 0, reg=False), b=0.8, inner="black"); keep(ac)
    xsec(rect(15, 8, 0, 0, 15), -20, 230, DK, 0); rail(-16, 226, 17.4)
    br = lathe([(16, 236), (16, 276), (13.4, 330), (12.2, 798)], DK, seg=18, reg=False); cut(br, *[cyl(3.0, 356, 752, None, (15.2*math.sin(R(a)), 15.2*math.cos(R(a))), 'y', 6, reg=False) for a in range(30, 390, 60)]); keep(br)
    mb = lathe([(4.8, 868), (13.4, 868), (15.2, 866), (15.2, 803), (13.6, 800), (4.8, 800), (4.8, 868)], DK, seg=18, reg=False); cut(mb, *[box((40, 13, 17), (0, y, 0), None, 0, reg=False) for y in (822, 846)], b=0.7, inner="black"); keep(mb)
    # bipod folded forward
    box((34, 26, 12), (0, 402, -55), DK, 2.4); cyl(5, -23, 23, WN, (408, -60), 'x', 10, 0.8)
    for s in (-1, 1): folded_leg(s*15, 408, -62, 652, -40, 6)
    trigger(58, -42, 24)
    part("irons", (0, 0, 24.6)); flip_rear(4, 24.6, L); lathe([(12, 752), (15.6, 754), (15.6, 780), (12, 782)], DK, seg=14); front_post(766, 13, L, ear=10.5); part("body")
    part("bolt", (0, -30, 0)); cyl(10.4, -22, 190, "metal", seg=14, ch=1); lathe([(9, -62), (13, -58), (15.8, -40), (15.8, -25), (14, -23)], DK, seg=16, smooth=True); cyl(4, -66, -60, "red", seg=8)
    pipe(curve([(10, 2, 0), (24, 2, -4), (40, 0, -15), (52, -3, -25)], 3), [5.2]*9+[4.6], "metal", 8); lathe([(3.5, -9), (8, -8), (11.2, -2), (11.2, 5), (7.5, 11), (0, 12.5)], BK, seg=12, smooth=True, rot=(0, 0, -115), org=(57, -5, -28))
    part("mag", (0, 136, -66)); box_mag([(136, -24, 0, 27, 100, 3), (136, -66, 0, 27.4, 101, 3), (136, -101, 0, 27.4, 101, 3)], DK, "338", n=2, dd=(-30, 0, 30), base=BK, ribw=10); part("body")
    mark("muzzle", 869, 0); mark("eject", 142, 8, 18); mark("grip_l", 320, -58); mark("sight", -4, L); mark("rail", 90, 24.6)
    mark("under", 340, -56); mark("side", 420, -20, -21, (0, -90, 0)); mark("stock", -342, -64); finish(GUN+("irons",), front=766)

def amr_50():
    begin("amr_50", 100); L = 70; T = TAN
    up = xsec(sym([(12, 30, 3), (22, 23, 5), (24, 6, 6), (24, -8)]), -288, 566, T, 2.2, reg=False)
    cut(up, box((30, 150, 24), (22, 178, 8), None, 0, reg=False), *[box((5, 40, 13), (s*24, 352+i*56, 8), None, 0, reg=False) for s in (-1, 1) for i in range(4)], b=0.9, inner="black"); keep(up)
    lo = prism([(-300, -6), (-314, -10, 6), (-316, -84, 10), (-292, -92, 12), (-256, -66, 20), (-150, -46, 24), (92, -46, 3), (96, -66, 3), (262, -66, 4), (270, -42, 10), (500, -32, 6), (512, -8)], 20.5, mat=T, b=2.6, reg=False)
    cut(lo, box((37, 152, 60), (0, 179, -58), None, 0, reg=False), b=1.0, inner="black"); keep(lo)
    for s in (-1, 1):
        prism([(-140, -14, 5), (60, -14, 5), (60, -38, 5), (-120, -38, 8)], s*20, s*22, T, 1.0); prism([(290, -14, 4), (480, -14, 4), (480, -27, 4), (290, -36, 5)], s*20, s*22, T, 1.0)
        for y, z in ((-250, -30), (-150, -26), (70, -30), (276, -26), (492, -20)): cyl(4.6, s*19, s*23.6, WN, (y, z), 'x', 8, 0.7)
    prism([(-292, 30, 2), (-120, 30, 6), (-112, 34, 3), (-130, 40, 6), (-262, 40, 8), (-292, 34, 4)], 19, mat=BK, b=3)                          # cheek rest
    sweep([(-306, -22, 90, 42, 122, 10), (-318, -24, 90, 44, 128, 12)], DK, m=2, cap=2); buttpad(-338, -25, 43, 126, 20, 14)
    cyl(8, -124, -84, DK, (0, -284), 'z', 10, 1); cyl(11, -132, -122, RB, (0, -284), 'z', 12, 2); rail(-88, 332, 30)
    # barrel, arrow brake
    br = lathe([(18.5, 560), (18.5, 580), (16.2, 584), (15.2, 1014)], DK, seg=18, reg=False); cut(br, *[cyl(3.6, 604, 990, None, (18.4*math.sin(R(a)), 18.4*math.cos(R(a))), 'y', 6, reg=False) for a in range(0, 360, 45)]); keep(br)
    cyl(21, 556, 570, DK, seg=16, ch=1.5)
    bd = plan([(-15, 1008, 2), (15, 1008, 2), (17, 1020), (17, 1112, 3), (12, 1124, 3), (-12, 1124, 3), (-17, 1112, 3), (-17, 1020)], -19, 19, DK, 2.0, reg=False)
    cut(bd, cyl(8, 990, 1140, None, seg=12, reg=False), inner="black"); keep(bd)
    for yf in (1120, 1078):
        for q in (-1, 1): plan([(q*14, yf, 3), (q*24, yf-6, 4), (q*45, yf-34, 3), (q*44, yf-41, 2), (q*15, yf-16)], -19, 19, DK, 1.6)
        for q in (-1, 1): plan([(q*16.6, yf-20), (q*17.6, yf-20), (q*17.6, yf-36), (q*16.6, yf-36)], -13, 13, "black", 0)
    for q in (-1, 1): screw((0, 1050, q*19), 'z', q, 4, 1); screw((0, 1098, q*19), 'z', q, 4, 1)
    # carry handle folded on the right, bipod folded back
    for y in (386, 470): pipe([(8, y, 27), (28, y, 29), (38, y, 17)], 4, DK, 8)
    lathe([(7, 380), (10.4, 383), (10.4, 473), (7, 476)], BK, (38, 14), seg=12)
    box((50, 26, 20), (0, 502, -36), DK, 3); cyl(6, -33, 33, WN, (500, -40), 'x', 10, 1)
    for s in (-1, 1): folded_leg(s*29, 500, -42, 276, -58, 7, foot=0); lathe([(9, 0), (9, 12), (2, 22), (0, 23)], DK, seg=8, rot=(4, 0, 180), org=(s*29, 282, -57.6))
    trigger(54, -46, 24); band([(94, -50), (88, -72, 6), (62, -77, 12), (44, -74, 6), (31, -58)], 12, 3.6, DK, 0.8); mg_grip(-96); cyl(4.4, -23.5, 23.5, WN, (22, -34), 'x', 10, 0.8)
    part("irons", (0, 0, 37.2)); flip_rear(-52, 37.2, L); sight_base(538, 564, 30.4); front_post(551, 33, L); part("body")
    part("bolt", (0, 178, 8)); box((30, 148, 20), (8, 178, 8), WN, 1.5); box((3, 40, 8), (24, 214, 12), DK, 0.8)
    for i in range(4): box((1.6, 4, 16), (23.2, 122+i*9, 8), DK, 0)
    pipe(curve([(20, 150, 6), (34, 150, 4), (46, 146, 0)], 3), 5, DK, 8); lathe([(5, -10), (8, -8), (8, 8), (5, 10)], BK, seg=10, smooth=True, rot=(0, 0, -90), org=(52, 144, -2)); part("body")
    part("mag", (0, 179, -66)); box_mag([(179, -30, 0, 35, 148, 3), (179, -68, 0, 35.4, 148.5, 3), (183, -178, 3, 35.4, 148.5, 3)], DK, "50", n=2, dd=(-48, -16, 16, 48), base=DK, ribw=12); part("body")
    mark("muzzle", 1125, 0); mark("eject", 178, 10, 25); mark("grip_l", 330, -46); mark("sight", -60, L); mark("rail", 60, 37.2)
    mark("under", 380, -40); mark("side", 520, 0, -25, (0, -90, 0)); mark("stock", -339, -25); finish(GUN+("irons",), front=551)

# ------------------------------------------------------------------ small arms
def smg_9():
    begin("smg_9", 82); L = 53
    # stamped receiver
    xsec([*arc(0, 5, 17.5, 0, 180, 8), (-17.5, -12, 4), (-12, -20), (12, -20), (17.5, -12, 4)], -64, 172, DK, 1.4)
    for s in (-1, 1):
        for z in (4, -7): prism([(-20, z-1.6), (150, z-1.6), (154, z), (150, z+1.6), (-20, z+1.6), (-24, z)], s*16.8, s*18.8, DK, 0.7)
        for y in (-52, 88, 160): cyl(2.8, s*16, s*19, WN, (y, -13), 'x', 6)
    cyl(9.8, 40, 346, DK, (0, 25), seg=14, ch=1.6); cyl(7.6, 344, 351, WN, (0, 25), seg=12, ch=1); box((1.2, 100, 5.4), (-9.6, 268, 26), "black", 0)      # cocking tube
    box((1.4, 54, 17), (17.2, 96, 2), "black", 0); prism([(66, 11.5), (126, 11.5), (126, 14, 1), (66, 14, 1)], 12, 18.6, DK, 0.5)                       # ejection port
    # end cap and sliding stock
    sweep([(-60, -3, 90, 37, 42, 13), (-78, -3, 90, 34, 38, 13)], DK, m=2, cap=2)
    for s in (-1, 1): box((4.6, 330, 10.5), (s*21, -98, -4), WN, 1.0)
    prism([(-250, 14, 6), (-262, 16, 5), (-274, 2, 14), (-280, -48, 40), (-274, -104, 8), (-264, -108, 5), (-262, -96, 6), (-268, -48, 40), (-262, -8, 8), (-250, -12, 5)], 14, mat=DK, b=2.2)
    prism([(-244, 4, 3), (-266, 6, 3), (-266, -13, 3), (-244, -13, 3)], 24, mat=DK, b=1.8)
    prism([(-266, 10, 4), (-276, 0, 14), (-282, -48, 40), (-276, -100, 8), (-271, -100, 3), (-277, -48, 40), (-271, 0, 12)], 16, mat=RB, b=1.2)
    # polymer trigger group with integral guard
    tg = prism([(-52, -18), (96, -18), (96, -38, 5), (88, -44, 5), (84, -70, 9), (44, -74, 8), (30, -58, 4), (-30, -44, 12), (-52, -36, 5)], 14.5, mat=BK, b=2.2, reg=False)
    cut(tg, prism([(36, -42, 5), (78, -42, 5), (77, -65, 7), (46, -68, 7), (35, -56, 5)], 30, mat=None, b=0, reg=False), b=1.4); keep(tg); trigger(54, -40, 23)
    pistol_grip([(8, -40, -8, 25, 46, 8), (5, -56, -12, 26, 42, 10), (0, -82, -14, 29, 44, 12), (-5, -106, -14, 30, 47, 12), (-10, -130, -14, 29, 49, 11)], BK)
    for s in (-1, 1): prism([(8, -24, 3), (16, -24, 3), (38, -34, 2), (36, -38, 2), (14, -32, 3), (6, -30, 3)], s*14.2, s*18, WN, 0.8); cyl(5, s*14, s*17, DK, (12, -28), 'x', 10, 0.7)
    for q, c in (("white", 0), ("red", -14)): cyl(1.6, -15.0, -14.6, q, (22+c*0.4, -41+c*0.1), 'x', 8)
    # magwell with paddle release, magazine
    mw = prism([(97, -14), (146, -14), (146, -44, 3), (143, -52, 2), (100, -52, 2), (97, -44, 3)], 15.5, mat=DK, b=1.6, reg=False); cut(mw, box((24, 38, 50), (0, 122, -34), None, 0, reg=False), inner="black", b=0.8); keep(mw)
    prism([(88, -40), (95, -40), (95, -62, 2), (90, -66, 2), (86, -60, 2)], 8, mat=WN, b=1)
    part("mag", (0, 122, -50)); m = [(122, -14, 0, 22, 36, 3), (122, -50, 0, 22.4, 36, 3), (123.5, -84, 4, 22.4, 36, 3), (127.5, -116, 9, 22.4, 36, 3), (134.5, -148, 15, 22.4, 36, 3), (145, -180, 21, 22.4, 36, 3)]
    box_mag(m, DK, "9", dd=(-8, 8), base=DK, ribw=5, first=(106, -11)); part("body")
    # wide forearm, barrel, front sight ring
    sweep([(168, -5, 90, 38, 44, 12), (180, -8, 90, 50, 56, 15), (300, -8, 90, 50, 56, 15), (330, -2, 90, 36, 42, 13)], BK, m=2, cap=1.6)
    for s in (-1, 1): ribs(12, 188, 10, (s*25, -10, s*90), (28, 4.6, 2.2), BK)
    lathe([(8.6, 326), (8.6, 376), (9.2, 377), (9.2, 384), (8.6, 385), (8.6, 388)], DK, seg=14); bore_hole(392, 4.6, 12, 8.6, seg=14)
    for a in (90, 210, 330): box((5, 8, 5), (9.4*math.cos(R(a)), 366, 9.4*math.sin(R(a))), DK, 0.8, (0, 90-a, 0))
    prism([(326, -12, 3), (346, -12, 3), (350, 20, 4), (346, 38), (330, 38), (326, 20, 3)], 8.5, mat=DK, b=1.5); tube(14.6, 11.8, 330, 347, DK, (0, L), 'y', 20, 1.0)
    prism([(334, L-13), (342, L-13), (340, L), (336, L)], 1.6, mat=WN, b=0.3)
    # drum rear sight, claw rail
    prism([(-60, 18), (-60, 29, 3), (-26, 29, 3), (-20, 18)], 11, mat=DK, b=1.4); lathe([(9, 27), (11, 28), (11, L-10), (9, L-8)], DK, (0, -43), 'z', 16); ribs(1, -43, 0, (0, 30, 0), (23, 4, 6), WN)
    tube(7.0, 4.1, -50, -36, DK, (0, L), 'y', 18, 1.0); box((6, 9, 8), (0, -43, L-9), DK, 1)
    for s in (-1, 1): prism([(-54, 27), (-32, 27), (-35, L-3, 5), (-50, L-3, 5)], s*13-1.4, s*13+1.4, DK, 0.7)
    rail(18, 134, 22.6); box((25, 12, 9), (0, 30, 20), DK, 1.4); box((25, 12, 9), (0, 122, 20), DK, 1.4); ring_loop((-19, -70, 8), 10, 20, 2, 'xz')
    part("bolt", (-9, 326, 26)); pipe([(-6, 330, 26), (-14, 330, 27), (-24, 324, 31)], 4, WN, 8); prism([(316, 26, 3), (332, 26, 3), (334, 34, 3), (328, 40, 3), (314, 38, 3)], -38, -20, BK, 1.8)
    box((3, 50, 14), (15.6, 96, 2), WN, 0.8); box((1.4, 8, 5), (17.2, 114, -3), DK, 0); part("body")
    mark("muzzle", 393, 0); mark("eject", 96, 2, 18); mark("grip_l", 262, -36); mark("sight", -43, L); mark("rail", 76, 29.8)
    mark("under", 290, -35); mark("side", 296, -8, -25, (0, -90, 0)); mark("stock", -282, -44); finish(front=338)

def pistol_9():
    begin("pistol_9", 50); T = TAN; L = 23.5
    # frame: dust cover with accessory rail, trigger guard, beavertail
    fr = prism([(-52, -5), (-58, -9, 3), (-52, -15, 5), (-34, -24, 8), (28, -24), (36, -27, 3), (136, -26, 3), (140, -9, 2), (140, -7)], 12.6, mat=T, b=1.6); xsec(sym([(12.6, -20), (12.6, -25.5, 1), (9.4, -29, 1)]), 84, 138, T, 0.8)
    for y in (100, 116): box((26.4, 5, 3.4), (0, y, -26.8), "black", 0)
    band([(76, -25), (78, -54, 7), (66, -60, 6), (34, -60, 9), (20, -46)], 11, 4.2, T, 1.2)
    st = [(6, -24, -10, 26, 52, 9), (4, -34, -15, 27, 49, 11), (-3, -56, -17, 30, 49, 12), (-10, -80, -17, 30.5, 51, 12), (-17, -103, -17, 31, 53, 11)]
    sweep(st, T, m=2, cap=1.4)
    for i in range(9):
        z = -42-i*6.6; y = 2.2-(i+0.3)*2.0
        for s in (-1, 1): box((1.8, 33, 3.0), (s*(14.0+min(i, 4)*0.18), y, z), T, 0, (-17, 0, 0), (0.7, 0.8))
    trigger(42, -26, 21, DK, 6); box((2, 5, 12), (0, 44.5, -36), WN, 0.5)
    for s in (-1, 1):
        prism([(4, -8, 2), (52, -8, 2), (52, -13, 2), (30, -13, 2), (6, -15, 3)], s*12.2, s*15.2, DK, 0.7); cyl(4.6, s*12, s*15.4, DK, (76, -15), 'x', 10, 0.7); box((2.6, 14, 4), (s*14, 68, -16), DK, 0.6)
        prism([(-36, -6, 2), (-14, -6, 2), (-16, -11, 2), (-34, -13, 2)], s*12.2, s*15.8, DK, 0.7)
    cyl(4.6, -16, 16, DK, (26, -36), 'x', 10, 0.8); pin(20, -17, 13, 2, WN, 8, 0)
    # barrel hood and muzzle stay with the frame while the slide moves
    cyl(8.2, 40, 98, "metal", (0, 2), seg=12); box((16, 44, 12), (0, 72, 8.6), "metal", 1.2); lathe([(4.6, 128), (7.6, 128), (7.6, 150.6), (6.6, 151.6), (5.4, 151.6), (4.6, 150), (4.6, 128)], "metal", seg=14); cyl(4.8, 128, 130, "black", seg=10); cyl(7.4, 90, 129, "metal", seg=14)
    # slide
    part("bolt", (0, -52, 4))
    sl = xsec(sym([(9.6, 17, 1.5), (13.6, 12.5, 2), (13.8, -7.4)]), -52, 146, DK, 1.4, reg=False)
    cut(sl, box((22, 47, 20), (5.4, 73.5, 13), None, 0, reg=False), cyl(8.0, 120, 160, None, seg=12, reg=False), *[box((3, 3.4, 30), (s*14.6, y0+i*6.4, 4), None, 0, (12, 0, 0), reg=False) for s in (-1, 1) for y0, n in ((-44, 6), (112, 4)) for i in range(n)], inner="black"); keep(sl)
    rs = xsec([(11, 15.8), (11, L-1, 2), (9.6, L+0.8, 1), (3, L+0.8), (3, L-4.6), (-3, L-4.6), (-3, L+0.8), (-9.6, L+0.8, 1), (-11, L-1, 2), (-11, 15.8)], -44, -35, DK, 0.5)
    for s in (-1, 1): cyl(1.4, -44.4, -43.6, "white", (s*6.4, L-2.4), 'y', 8)
    prism([(126, 16), (138, 16), (135, L), (131, L)], 1.7, mat=DK, b=0.3); cyl(1.2, 125.5, 128.2, "white", (0, L-3), 'y', 8)
    box((3, 20, 5), (13.4, 86, 9), WN, 0.8); part("body")
    part("mag", (-17, 0, 0)); M.pivots["mag"] = (0, -18, -104); sweep([(4, -27, -17, 21, 33, 5), (-17, -102, -17, 21, 33, 5)], WN, m=1, cap=1)
    sweep([(-17.6, -103.5, -17, 30, 54, 8), (-20.5, -112, -17, 29, 55, 8)], BK, m=2, cap=1.6); cart("9", (0, -2, -25), (0, 1, 0.12)); part("body")
    mark("muzzle", 152, 0); mark("eject", 74, 14, 10); mark("grip_l", 24, -56, -16); mark("sight", -39.5, L); mark("rail", -8, 17)
    mark("under", 110, -29); mark("side", 110, -29, 0, (0, 180, 0)); mark("stock", -27, -48); finish(front=132, clear=2.0)

def shotgun_12():
    begin("shotgun_12", 74); L = 49; W = "wood"
    prism([(-30, 4, 10), (-20, 20, 9), (200, 20, 4), (208, 13, 4), (208, -34, 4), (30, -36, 3), (-10, -32, 6), (-30, -18, 8)], 17.5, b=2.6, reg=True)
    box((1.4, 74, 18), (17.0, 146, 6), "black", 0); box((3, 60, 14), (16.4, 140, 6), "metal", 1.0); box((3, 8, 5), (17, 162, 0), WN, 0.6)                          # ejection port, breech bolt
    box((22, 86, 1.4), (0, 112, -35.6), "black", 0); box((18, 60, 3), (0, 118, -35), WN, 0.8)
    for s in (-1, 1): cyl(3.2, s*17, s*19, WN, (6, -22), 'x', 10, 0.5); cyl(3.2, s*17, s*19, WN, (72, -24), 'x', 10, 0.5); prism([(-12, 13, 3), (100, 13, 3), (100, 9.6, 1), (-12, 9.6, 1)], s*17, s*18.4, DK, 0.6)
    prism([(14, -34), (92, -34), (92, -41, 4), (18, -44, 4)], 11, mat=DK, b=1.6); trigger(46, -40, 24); band([(88, -40), (86, -66, 9), (60, -73, 10), (36, -68, 8), (24, -48)], 11, 3.8, DK, 0.9); cyl(3.6, -13, 13, "red", (72, -39.5), 'x', 8, 0.6)
    # wood stock with pistol grip
    prism([(-26, 15, 4), (-60, 8, 20), (-120, 2, 40), (-322, -10, 8), (-330, -128, 10), (-318, -138, 8), (-150, -84, 60), (-78, -72, 24), (-48, -84, 16), (-38, -124, 9), (-28, -132, 8), (0, -128, 9), (14, -80, 18), (30, -44, 5), (26, -34, 2), (-7, -29, 6), (-24, -16, 6)], 18.5, mat=W, b=5)
    for s in (-1, 1): prism([(2, -58, 5), (-26, -58, 8), (-30, -116, 5), (-6, -114, 5)], s*18, s*20, "wood_dark", 0.9); cyl(5, s*17, s*19.6, WN, (-292, -112), 'x', 10, 0.8)
    buttpad(-338, -72, 37, 128, 12, 13, "rubber", 5, tilt=3.8); ring_loop((0, -262, -124), 26, 14, 2.3, 'xz', rot=(18, 0, 0))
    # barrel, perforated shield, magazine tube
    lathe([(14.5, 206), (14.5, 226), (12.4, 230), (12.4, 634)], DK, seg=16); bore_hole(650, 9.3, 20, 12.4); heat_shield(232, 528, 17, -14, 194, (-52, 0, 52), 7, DK, 26, 7.5)
    cyl(12.8, 206, 556, DK, (0, -28), seg=14); xsec(sym([(11, 14, 4), (15.6, 5, 5), (9, -13, 5), (15.4, -26, 6), (11, -41, 4)]), 540, 556, DK, 1.6); cyl(4, 11, 19, WN, (548, -13), 'x', 8, 0.8)
    # shell carrier on the left
    box((4, 164, 40), (-19.4, 104, -6), DK, 1.4)
    for i in range(6):
        y = 34+i*28; lathe([(10.9, -36), (10.9, -34), (10.3, -33), (10.3, -22)], "brass", (-31, y), 'z', 10); lathe([(10.2, -22), (10.2, 25), (7, 27)], "red", (-31, y), 'z', 10)
    box((13.5, 164, 9), (-30.4, 104, -8), RB, 1.4)
    # ghost ring, post, short rail
    rail(44, 190, 20.4); ring_rear(8, 18, L); cyl(15.4, 612, 632, DK, seg=14, ch=1.2); front_post(622, 13, L, ear=10.5)
    part("bolt", (0, 380, -28)); pr = [(17, 302), (20.5, 304), (23.5, 312)]
    for i in range(7): y = 318+i*17; pr += [(23.8, y), (23.8, y+9), (20.6, y+11.5), (20.6, y+14.5)]
    lathe(pr+[(23.8, 438), (23.8, 448), (20, 454), (16, 455)], W, (0, -28), seg=16, smooth=True); 
    for s in (-1, 1): box((3, 100, 8), (s*13.6, 258, -27), WN, 0.8)
    part("mag", (0, 556, -28)); lathe([(13.6, 556), (15.2, 558), (15.2, 584), (12.6, 590), (6, 592)], DK, (0, -28), seg=14); 
    for i in range(7): box((2.4, 18, 3), (15.2*math.cos(R(i*360/7)), 571, -28+15.2*math.sin(R(i*360/7))), DK, 0, (0, -i*360/7, 0))
    part("body")
    mark("muzzle", 651, 0); mark("eject", 146, 6, 18); mark("grip_l", 380, -46); mark("sight", 5, L); mark("rail", 110, 27.6)
    mark("under", 500, -41); mark("side", 510, 0, -18, (0, -90, 0)); mark("stock", -340, -72); finish(front=622)

MODELS = {f.__name__: f for f in (carbine_556, dmr_762, lmg_556, gpmg_762, sniper_338, amr_50, smg_9, pistol_9, shotgun_12)}
if __name__ == "__main__": run(MODELS)
