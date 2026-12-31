"""Static weapons and field equipment -> assets/models/statics/.

    bpython tools/blender/statics.py [static_hmg ...]

Nodes: base -> turret (yaw) -> gun (pitch, level = zero) -> muzzle, sight, hand_l, hand_r. seat_gunner hangs under
turret, so the crew walks round with the gun. col_* hang off the root and do not turn, so they only cover what stays true round the pivot.
Mortar in game: put `bipod` at the `collar` marker (in turret space) and scale its height by collar height / 0.70. Standing gunners: hmg, hmg_east, gmg, at, mortar, searchlight. Seated: howitzer, aa.
"""
import sys, os, math; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wheeled_parts import *
from wheeled_parts import _shift
import bpy

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "statics")
def out(n): return os.path.join(OUT, n + ".glb")
CREWED = ["turret", "gun", "muzzle", "sight", "hand_l", "hand_r", "seat_gunner"]

class Static(Model):
    def __init__(s, name): super().__init__(name); s.nodes.pop("hull"); s.node("base")
    def base(s, *obs): return s.add("base", *obs)
    def finish(s, need, max_tris, ao=0.3, standing=True):
        s.build(); k.check(required=list(need)+list(s.nodes)+["col_1"], pivots=list(s.nodes), max_tris=max_tris)
        if "seat_gunner" in s.obs: s.fit("seat_gunner", standing); s.view("seat_gunner", standing, az=(-60, 61, 5), el=(20, -31, -4), need=((-20, 20), (0, 8)))
        finish(out(s.name), ao); return s

def sandbag(loc, yaw=0.0, L=0.50, w=0.27, h=0.135, tilt=0.0):
    """Filled bag lying flat; origin = centre of its underside."""
    ps = [(-0.50, 0.30), (-0.46, 0.72), (-0.34, 0.97), (0.0, 1.0), (0.34, 0.97), (0.46, 0.72), (0.50, 0.30)]
    b = k.loft("bag", [k.section(L*t, w*q, h*q, h/2, 0, 2.7, 10) for t, q in ps], "sandbag"); t = box((w*0.30, 0.05, h*0.42), (0, -L/2-0.012, h/2), "sandbag", 0.012)
    o = k.join([b, t], "bag", (0, 0, 0)); o.location = V(loc); o.rotation_euler = Euler((R(tilt), 0, R(yaw))); return o

def leg(top, foot, r=0.027, pad=True, split=0.50):
    """Telescopic tripod leg with clamp, spike and foot plate."""
    t, f = V(top), V(foot); d = (f-t).normalized(); m = t.lerp(f, split); L = (f-t).length; a = V((d.x, d.y, 0)).normalized(); ps = [rod(t, m, r, "paint_dark", 10), rod(m-d*0.07, m+d*0.02, r*1.34, "metal_dark", 10), rod(m, f+V((0, 0, 0.015)), r*0.74, "metal_dark", 9), rod(m-d*0.03, m-d*0.03+a.cross(V((0, 0, 1)))*0.075, 0.008, "metal_worn", 6)]
    if pad: ps += [orient(box((0.105, 0.17, 0.014), (0, 0, 0), "paint_dark", 0.005), f+a*0.01+V((0, 0, 0.010)), a), beam(f+a*0.02, f+a*0.06+V((0, 0, 0.085)), 0.075, 0.014, "metal_dark", a, 0.004)]
    return ps

def tripod(M, z, feet, r=0.027, hub=0.062):
    """High tripod: hub at height z, three legs, spreader ring, elevation strut."""
    B = M.base; B(cyl(hub, 0.13, (0, 0, z-0.02), 'z', "paint_dark", 16, 0.012), cyl(hub*1.30, 0.035, (0, 0, z+0.035), 'z', "metal_dark", 16, 0.006), cyl(hub*0.66, 0.22, (0, 0, z-0.16), 'z', "metal_dark", 12, 0.01))
    for f in feet:
        a = V((f[0], f[1], 0)).normalized(); t = V((0, 0, z-0.02))+a*(hub*0.7); B(leg(t, f, r), box((0.05, 0.05, 0.07), t+a*0.012, "paint_dark", 0), rod(V((0, 0, z-0.24)), t.lerp(V(f), 0.36), 0.011, "metal_dark", 7))
    return M

def ammo_can(loc, yaw=0, material="polymer_green"):
    """Belt ammunition can with carrying handle and latch, 0.15 x 0.30 x 0.19."""
    o = k.join([k.box("can", (0.15, 0.30, 0.165), (0, 0, 0.0825), material, 0.010, 1), box((0.158, 0.306, 0.028), (0, 0, 0.176), material, 0.006), pipe([(0, -0.07, 0.19), (0, -0.05, 0.212), (0, 0.05, 0.212), (0, 0.07, 0.19)], 0.007, "metal_dark", 5), box((0.035, 0.014, 0.075), (0, -0.158, 0.150), "metal_dark", 0), box((0.10, 0.004, 0.05), (0, -0.1515, 0.065), "yellow", 0)], "can", (0, 0, 0))
    o.location = V(loc); o.rotation_euler = Euler((0, 0, R(yaw))); return o

FEET = [(0.0, 0.82, 0.0), (-0.70, -0.44, 0.0), (0.70, -0.44, 0.0)]                      # front leg, rear legs clear of the gunner's feet

def static_hmg():
    M = Static("static_hmg"); B = M.base; T = V((0, 0, 1.280)); tripod(M, 0.960, FEET)
    B([sandbag((f[0]*0.96, f[1]*0.96, 0.014), y) for f, y in zip(FEET, (90, 25, -25))], sandbag((0.12, 0.99, 0.0), 78), ammo_can((-0.52, 0.18, 0.0), 12), ammo_can((-0.56, 0.17, 0.192), 4), ammo_can((-0.72, 0.30, 0.0), -30))
    B([rod((s*0.36, -0.226, 0.485), (0, -0.05, 0.485), 0.010, "metal_dark", 6) for s in (-1, 1)])
    M.node("turret", (0, 0, 1.020)); M.node("gun", T, "turret"); P = yoke(T, 0.170, 0.150, 0.038, 0.050); P += [cyl(0.075, 0.030, (0, 0, 1.030), 'z', "metal_dark", 16, 0.006), rod((0, -0.030, 1.040), (0, -0.215, 1.105), 0.013, "metal_dark", 8), cyl(0.032, 0.022, (0, -0.215, 1.105), 'z', "metal_worn", 12, 0.005), rod((0, -0.215, 1.110), (0, -0.215, 1.225), 0.011, "metal_worn", 8), rod((0.0, -0.03, 1.045), (0.095, -0.03, 1.045), 0.008, "metal_worn", 6), cyl(0.017, 0.012, (0.100, -0.03, 1.045), 'x', "metal_dark", 8)]
    M.add("turret", P); gun_m2(M, T); M.mark("seat_gunner", (0, -0.720, 0), parent="turret")
    M.col([(-0.16, -0.16, 0), (0.16, -0.16, 0), (0.16, 0.30, 0), (-0.16, 0.30, 0), (-0.09, -0.09, 1.10), (0.09, -0.09, 1.10), (0.09, 0.09, 1.10), (-0.09, 0.09, 1.10)]); M.col_box(-0.24, 0.14, -0.30, 0.34, 1.12, 1.42)
    M.finish(CREWED, 9500)

def static_hmg_east():
    M = Static("static_hmg_east"); B = M.base; T = V((0, 0, 1.280)); feet = [(0.0, 0.86, 0.0), (-0.74, -0.46, 0.0), (0.74, -0.46, 0.0)]
    # welded column with bowed legs, spreader rods, folded seat pad, belt boxes
    B(lathe([(0, 0.52), (0.048, 0.52), (0.060, 0.60), (0.060, 0.86), (0.082, 0.90), (0.082, 0.98), (0.070, 1.00), (0, 1.00)], (0, 0, 0), 'z', "paint", 16))
    for f in feet:
        a = V((f[0], f[1], 0)).normalized(); F = V(f); h = V((0, 0, 1)); q = [a*0.055+h*0.90, a*0.30+h*0.74, a*0.56+h*0.42, F+h*0.03]
        B(pipe(bend(q, 0.20, 3), 0.030, "paint", 9), pipe([a*0.055+h*0.60, a*0.36+h*0.645], 0.016, "paint_dark", 7), cyl(0.085, 0.022, F+h*0.012, 'z', "paint_dark", 14, 0.006), rod(F+h*0.02, F+h*0.09, 0.040, "paint_dark", 9), studs([F+h*0.022+a*0.055, F+h*0.022-a*0.055], 0.012, 0.010, (0, 0, 1), "metal_worn"))
        B(rod(a*0.445+h*0.565, h*0.40, 0.009, "metal_dark", 6))
    B(cyl(0.030, 0.10, (0, 0, 0.42), 'z', "metal_dark", 10, 0.006), sandbag((0.0, 0.86, 0.020), 90), sandbag((-0.72, -0.45, 0.020), 28), [ammo_can(p, y, "paint_dark") for p, y in (((-0.62, 0.22, 0.0), 8), ((-0.80, 0.26, 0.0), -4), ((-0.70, 0.24, 0.192), 14))])
    M.node("turret", (0, 0, 1.000)); M.node("gun", T, "turret"); P = yoke(T, 0.185, 0.155, 0.042, 0.070, "paint"); a = P.append
    a(cyl(0.088, 0.034, (0, 0, 1.020), 'z', "metal_dark", 18, 0.006)); a(lathe([(0.090, -0.006), (0.098, 0.0), (0.090, 0.006), (0.078, 0.0)], (0, -0.180, 1.085), 'x', "metal_dark", 16, True)); a(beam((0, -0.180, 1.000), (0, -0.180, 1.170), 0.014, 0.010, "metal_dark", (0, 1, 0), 0)); a(rod((0, -0.180, 1.085), (0, -0.05, 1.085), 0.012, "metal_worn", 7)); a(rod((0, -0.200, 1.150), (-0.0, -0.245, 1.150), 0.010, "wood", 7))
    # shield: low centre with barrel slot, tall swept wings with thick windows
    sy = 0.360
    for s in (-1, 1):
        n = V((s*0.34, 0.94, 0)).normalized(); u = V((s*0.94, -0.34, 0)); o = V((s*0.275, sy, 0.985)); f = lambda x, z, d, o=o, u=u, n=n: o+u*x+V((0, -0.10*z, z))-n*d; w = fillet([(0.075, 0.415), (0.245, 0.415), (0.215, 0.575), (0.075, 0.575)], 0.02, 1)
        a(panel("wing", fillet([(0, 0), (0.24, 0.05), (0.335, 0.20), (0.300, 0.640), (0.045, 0.640), (0, 0.560)], 0.03, 1), f, 0.016, 0.005, [w], mat_back="paint_dark")); a(pane(w, f, 0.008)); a(panel("bez", offset(ccw(w), -0.024), lambda x, z, d, f=f: f(x, z, d-0.012), 0.014, 0.004, [w], back=False))
        g = lambda x, z, d: V((s*x, sy-0.10*z-d, 0.985+z)); a(panel("inner", [(0.095, 0.0), (0.275, 0.0), (0.275, 0.470), (0.235, 0.480), (0.095, 0.480)], g, 0.016, 0.005, mat_back="paint_dark")); a(beam((s*0.13, sy-0.030, 1.09), (s*0.075, 0.035, 1.100), 0.030, 0.022, "paint_dark", (0, 0, 1), 0.004)); a(beam((s*0.275, sy-0.060, 1.03), (s*0.10, 0.02, 1.085), 0.026, 0.020, "paint_dark", (0, 0, 1), 0.004)); a(studs([g(0.115, z, -0.001) for z in (0.06, 0.24, 0.42)]+[g(0.255, z, -0.001) for z in (0.06, 0.24, 0.42)], 0.010, 0.007, (0, 1, 0.1), "metal_dark")); a([hinge((s*0.278, sy-0.10*z-0.004, 0.985+z), s, 0.07, "paint_dark") for z in (0.10, 0.38)])
    a(panel("sill", [(-0.095, 0.0), (0.095, 0.0), (0.095, 0.145), (-0.095, 0.145)], lambda x, z, d: V((x, sy-0.10*z-d, 0.985+z)), 0.016, 0.005, mat_back="paint_dark"))
    M.add("turret", P); gun_dshk(M, T, box_mat="paint"); M.mark("seat_gunner", (0, -0.720, 0), parent="turret")
    M.col([(-0.16, -0.16, 0), (0.16, -0.16, 0), (0.16, 0.30, 0), (-0.16, 0.30, 0), (-0.09, -0.09, 1.10), (0.09, -0.09, 1.10), (0.09, 0.09, 1.10), (-0.09, 0.09, 1.10)]); M.col_box(-0.58, 0.58, 0.24, 0.36, 0.98, 1.60)
    M.finish(CREWED, 10500)

def static_gmg():
    M = Static("static_gmg"); B = M.base; T = V((0, 0, 1.240)); tripod(M, 0.900, FEET, 0.030, 0.070)
    B([sandbag((f[0]*0.96, f[1]*0.96, 0.014), y) for f, y in zip(FEET, (90, 25, -25))], sandbag((-0.10, 1.00, 0.0), 100), crate((0.44, 0.28, 0.20), (-0.60, 0.22, 0), "polymer_green", 14), crate((0.44, 0.28, 0.20), (-0.62, 0.24, 0.205), "polymer_green", 4))
    B([orient(k.join([cyl(0.0195, 0.050, (0, -0.028, 0), 'y', "brass", 9), lathe([(0.0205, 0.0), (0.0205, 0.030), (0.014, 0.052), (0, 0.058)], (0, 0, 0), 'y', "metal_worn", 9), cyl(0.0208, 0.008, (0, 0.006, 0), 'y', "yellow", 9)], "g40", (0, 0, 0)), (0.52+0.06*i, 0.16+0.03*(i % 2), 0.052), (0.05*i-0.1, 0, 1)) for i in range(4)])
    M.node("turret", (0, 0, 0.965)); M.node("gun", T, "turret"); P = yoke(T, 0.220, 0.165, 0.042, 0.055); P += [cyl(0.085, 0.030, (0, 0, 0.978), 'z', "metal_dark", 16, 0.006), rod((0, -0.030, 0.985), (0, -0.225, 1.050), 0.014, "metal_dark", 8), cyl(0.036, 0.024, (0, -0.225, 1.050), 'z', "metal_worn", 12, 0.005), rod((0, -0.225, 1.055), (0, -0.225, 1.180), 0.012, "metal_worn", 8), box((0.10, 0.10, 0.10), (0, 0.075, 1.010), "paint_dark", 0.010)]
    M.add("turret", P); gun_mk19(M, T, can="polymer_green"); M.mark("seat_gunner", (0, -0.730, 0), parent="turret")
    M.col([(-0.17, -0.17, 0), (0.17, -0.17, 0), (0.17, 0.30, 0), (-0.17, 0.30, 0), (-0.09, -0.09, 1.05), (0.09, -0.09, 1.05), (0.09, 0.09, 1.05), (-0.09, 0.09, 1.05)]); M.col_box(-0.36, 0.16, -0.34, 0.34, 1.00, 1.42)
    M.finish(CREWED, 9500)

def static_at():
    M = Static("static_at"); B = M.base; T = V((0.040, 0.050, 1.215)); feet = [(0.0, 0.86, 0.0), (-0.74, -0.34, 0.0), (0.70, -0.52, 0.0)]; tripod(M, 0.880, feet, 0.032, 0.080)
    B([sandbag((f[0]*0.96, f[1]*0.96, 0.014), y) for f, y in zip(feet, (90, 15, -35))], box((0.30, 0.20, 0.17), (0.30, 0.36, 0.085), "polymer_green", 0.012), box((0.26, 0.17, 0.012), (0.30, 0.36, 0.174), "polymer_black", 0), pipe(bend([(0.24, 0.30, 0.17), (0.18, 0.16, 0.30), (0.10, 0.06, 0.62), (0.06, 0.03, 0.82)], 0.10, 2), 0.012, "rubber", 6))
    M.node("turret", (0, 0, 0.945)); M.node("gun", T, "turret"); M.node("missile", (T.x, T.y-0.10, T.z), "gun"); P = []; a = P.append
    a(cyl(0.125, 0.105, (0, 0, 0.995), 'z', "paint", 20, 0.014)); a(cyl(0.105, 0.030, (0, 0, 0.950), 'z', "metal_dark", 20, 0.005)); a(box((0.26, 0.17, 0.040), (0.020, 0.030, 1.060), "paint", 0.010))
    for x in (-0.095, 0.175): a(k.prism("arm", fillet([(-0.045, 1.060), (0.145, 1.060), (0.105, 1.265), (-0.005, 1.265)], 0.03, 2), 0.028, (x, 0, 0), 'yz', "paint", 0.007, 1)); a(cyl(0.040, 0.022, (x+(0.020 if x > 0 else -0.020), T.y, T.z), 'x', "metal_dark", 12, 0.005))
    # control handles for the gunner on the left
    a(beam((-0.080, -0.020, 1.020), (-0.460, -0.200, 1.060), 0.055, 0.045, "paint_dark", (0, 0, 1), 0.008)); a(box((0.20, 0.09, 0.09), (-0.460, -0.215, 1.075), "paint_dark", 0.012)); a([cyl(0.030, 0.024, (-0.460+e*0.125, -0.225, 1.090), 'x', "metal_dark", 12, 0.004) for e in (-1, 1)]); a([rod((-0.460+e*0.145, -0.225, 1.090), (-0.460+e*0.150, -0.260, 1.000), 0.017, "polymer_black", 9) for e in (-1, 1)]); a([rod((-0.460+e*0.10, -0.225, 1.090), (-0.460+e*0.15, -0.225, 1.090), 0.012, "metal_worn", 7) for e in (-1, 1)])
    M.add("turret", P); G = []; g = G.append; c = tuple(T)
    # hollow launch tube with clamp rings, bridge and breech
    g(k.lathe("tube", [(0.088, 0.02), (0.108, 0.02), (0.108, 0.20), (0.098, 0.215), (0.098, 1.47), (0.108, 1.485), (0.108, 1.56), (0.088, 1.56)], c, 'y', "paint", 20, close=True)); g(k.lathe("breech", [(0.090, -0.20), (0.122, -0.20), (0.122, 0.04), (0.108, 0.05), (0.090, 0.05)], c, 'y', "paint_dark", 20, close=True)); g([k.lathe("ring", [(0.097, y), (0.112, y), (0.112, y+0.035), (0.097, y+0.035)], c, 'y', "metal_dark", 20, close=False) for y in (0.42, 0.98)])
    g(cyl(0.030, 0.250, (T.x, T.y, T.z-0.0), 'x', "metal_dark", 10)); g(box((0.10, 0.34, 0.055), (T.x, T.y-0.03, T.z-0.118), "paint_dark", 0.010)); g(box((0.07, 0.20, 0.045), (T.x, T.y-0.08, T.z+0.128), "paint_dark", 0.010)); g(grab((T.x, T.y+0.52, T.z+0.098), (T.x, T.y+0.72, T.z+0.098), (0, 0, 1), 0.055, 0.010)); g(handle_t((T.x+0.122, T.y-0.10, T.z+0.02), (1, 0, 0)))
    # day sight and thermal sight on the left, eyepiece in front of the gunner
    sx = -0.345; g(box2(-0.205, -0.070, T.y-0.09, T.y+0.07, T.z+0.015, T.z+0.115, "paint_dark", 0.010)); g(k.box("day", (0.190, 0.400, 0.170), (sx+0.045, 0.040, 1.400), "paint", 0.016, 1)); g(cyl(0.056, 0.030, (sx+0.045, 0.248, 1.405), 'y', "metal_dark", 16, 0.004)); g(dot((sx+0.045, 0.2635, 1.405), 0.047, (0, 1, 0), "lens", 14)); g(box((0.21, 0.07, 0.014), (sx+0.045, 0.235, 1.492), "paint_dark", 0))
    g(k.box("night", (0.150, 0.330, 0.130), (sx+0.065, 0.050, 1.552), "polymer_black", 0.014, 1)); g(cyl(0.048, 0.030, (sx+0.065, 0.220, 1.555), 'y', "metal_dark", 14, 0.004)); g(dot((sx+0.065, 0.2355, 1.555), 0.040, (0, 1, 0), "lens", 12)); g(k.capsule("gas", 0.026, 0.22, (sx+0.165, 0.030, 1.545), 'y', "metal", 9, 3))
    g(lathe([(0.030, 0.0), (0.030, 0.05), (0.036, 0.055), (0.036, 0.095), (0.026, 0.100)], (sx, -0.265, 1.470), 'y', "rubber", 12)); g(dot((sx, -0.262, 1.470), 0.027, (0, -1, 0), "lens", 10)); g(box((0.060, 0.060, 0.060), (sx, -0.170, 1.460), "paint_dark", 0.008)); g([cyl(0.014, 0.022, (sx-0.058, y, z), 'x', "metal_dark", 8) for y, z in ((-0.06, 1.42), (0.04, 1.38))])
    M.add("gun", G)
    # the loaded round: sealed container, visible from behind and through the muzzle
    m = (T.x, T.y, T.z); M.add("missile", lathe([(0, -0.800), (0.060, -0.800), (0.072, -0.785), (0.088, -0.780), (0.088, -0.690), (0.080, -0.680), (0.080, 0.300), (0.070, 0.420), (0.030, 0.560), (0, 0.590)], m, 'y', "polymer_green", 18), [k.lathe("band", [(0.078, -w), (0.0835, -w), (0.0835, w), (0.078, w)], (T.x, T.y+y, T.z), 'y', c, 18, close=True) for y, w, c in ((-0.50, 0.022, "yellow"), (-0.42, 0.011, "black"))], grab((T.x, T.y-0.62, T.z+0.080), (T.x, T.y-0.34, T.z+0.080), (0, 0, 1), 0.050, 0.010), box((0.05, 0.10, 0.03), (T.x, T.y-0.27, T.z-0.085), "metal_dark", 0.005), dot((T.x, T.y-0.8005, T.z), 0.040, (0, -1, 0), "metal_worn", 12))
    M.mark("muzzle", (T.x, T.y+1.57, T.z), parent="gun").mark("sight", (sx, -0.270, 1.470), parent="gun").mark("rear", (T.x, T.y-0.82, T.z), (0, 0, 180), "gun").mark("optic_gunner", (sx+0.045, 0.290, 1.405), parent="gun").mark("hand_l", (-0.610, -0.250, 1.040), parent="turret").mark("hand_r", (-0.310, -0.250, 1.040), parent="turret").mark("seat_gunner", (-0.460, -0.660, 0), parent="turret")
    M.col([(-0.18, -0.18, 0), (0.18, -0.18, 0), (0.18, 0.32, 0), (-0.18, 0.32, 0), (-0.12, -0.12, 1.06), (0.12, -0.12, 1.06), (0.12, 0.12, 1.06), (-0.12, 0.12, 1.06)]); M.col_box(T.x-0.14, T.x+0.14, T.y-0.50, T.y+0.50, T.z-0.13, T.z+0.13); M.col_box(-0.42, -0.10, -0.18, 0.25, 1.28, 1.62)
    M.finish(CREWED+["missile", "rear"], 9500)

def _bomb(loc, d=(0, 0, 1), body="paint_dark"):
    """82 mm bomb, 0.33 long, standing on its fins; origin at the tail."""
    ps = [lathe([(0, 0.0), (0.016, 0.0), (0.018, 0.075), (0.030, 0.115), (0.041, 0.165), (0.041, 0.205), (0.030, 0.265), (0.017, 0.290), (0.015, 0.320), (0, 0.330)], (0, 0, 0), 'y', body, 12), strap(0.041, 0.016, (0, 0.192, 0), 'y', "yellow", 12)]
    ps += [box((0.004, 0.055, 0.076), (0, 0.032, 0), "metal_dark", 0, (0, a, 0)) for a in (0, 60, 120)]; return orient(k.join(ps, "bomb", (0, 0, 0)), loc, d)

def static_mortar():
    M = Static("static_mortar"); B = M.base; Z = 0.100; L = 1.220; BALL = V((0, 0, Z))
    # round base plate: dished, ribbed, with carrying lugs, bedded into the soil; open crate of bombs beside it
    B(lathe([(0, 0.052), (0.070, 0.052), (0.090, 0.040), (0.225, 0.026), (0.262, 0.030), (0.278, 0.016), (0.270, 0.0), (0.10, 0.0), (0, 0.0)], (0, 0, 0), 'z', "paint", 24), [beam((0.075*math.cos(a), 0.075*math.sin(a), 0.044), (0.250*math.cos(a), 0.250*math.sin(a), 0.033), 0.016, 0.030, "paint", bevel=0) for a in (TAU*(i+0.5)/8 for i in range(8))], [dot((0.180*math.cos(a), 0.180*math.sin(a), 0.0315), 0.021, (0, 0, 1), "black", 9) for a in (TAU*i/8 for i in range(8))])
    B([grab((0.262*math.cos(a)-0.05*math.sin(a), 0.262*math.sin(a)+0.05*math.cos(a), 0.022), (0.262*math.cos(a)+0.05*math.sin(a), 0.262*math.sin(a)-0.05*math.cos(a), 0.022), (math.cos(a), math.sin(a), 0.5), 0.05, 0.009, "metal_dark") for a in (R(200), R(340))])
    B(box((0.52, 0.40, 0.022), (0.72, -0.30, 0.011), "wood_light", 0), [box((0.52, 0.018, 0.17), (0.72, -0.30+e*0.191, 0.105), "wood_light", 0) for e in (-1, 1)], [box((0.018, 0.40, 0.17), (0.72+e*0.251, -0.30, 0.105), "wood_light", 0) for e in (-1, 1)], [box((0.03, 0.42, 0.03), (0.72+e*0.17, -0.30, 0.045), "wood", 0) for e in (-1, 1)], [_bomb((0.575+0.097*i, -0.385+0.17*j, 0.030)) for i, j in ((0, 0), (1, 0), (2, 0), (3, 0), (0, 1), (2, 1))], box((0.50, 0.40, 0.020), (0.735, -0.565, 0.200), "wood_light", 0, (66, 0, 4)))
    M.node("turret", BALL); M.node("gun", BALL, "turret"); M.node("bipod", BALL+V((0, 0.80, 0)), "turret")
    M.add("turret", lathe([(0.030, -0.048), (0.062, -0.048), (0.058, -0.010), (0.046, 0.004), (0.036, -0.006)], tuple(BALL), 'z', "metal_dark", 16, True), [box((0.022, 0.040, 0.034), (s*0.058, 0, Z-0.026), "metal_dark", 0.004) for s in (-1, 1)])
    # barrel with cooling grooves, breech cap and ball, blast cone
    G = []; g = G.append; b = tuple(BALL); g(k.ellipsoid("ball", (0.034, 0.034, 0.034), b, "metal_worn", 12, 8)); g(lathe([(0.022, 0.018), (0.024, 0.045), (0.050, 0.060), (0.058, 0.085), (0.058, 0.150), (0.052, 0.160)], b, 'y', "metal_dark", 18))
    prof = [(0.050, 0.155), (0.050, 0.200)]
    for i in range(7): y = 0.215+i*0.030; prof += [(0.0535, y), (0.0535, y+0.015), (0.0475, y+0.018), (0.0475, y+0.027)]
    prof += [(0.050, 0.430), (0.050, 1.040), (0.058, 1.050), (0.058, 1.070), (0.052, 1.078), (0.066, L-0.010), (0.066, L), (0.060, L), (0.0425, 1.085), (0.0425, 0.70), (0, 0.70)]; g(k.lathe("tube", prof, b, 'y', "paint", 18, close=False))
    # collar clamp, recoil buffers, sight on an arm to the left (level when the tube stands at 60 degrees)
    cy = 0.80; g(k.lathe("collar", [(0.050, cy-0.035), (0.068, cy-0.035), (0.068, cy+0.035), (0.050, cy+0.035)], b, 'y', "metal_dark", 16, close=True)); g([box((0.030, 0.060, 0.034), (s*0.074, cy, Z), "metal_dark", 0.006) for s in (-1, 1)]); g([rod((s*0.052, cy-0.12, Z-0.064), (s*0.052, cy+0.12, Z-0.064), 0.017, "metal_worn", 9) for s in (-1, 1)]); g(beam((-0.075, cy, Z), (-0.150, cy-0.010, Z+0.035), 0.030, 0.022, "metal_dark", (0, 1, 0), 0.004))
    t = R(-60); fw = V((0, math.cos(t), math.sin(t))); u = V((0, -math.sin(t), math.cos(t))); S = V((-0.165, cy-0.010, Z+0.050)); sg = lambda y, z, x=0.0: S+V((x, 0, 0))+fw*y+u*z
    g(orient(box((0.050, 0.050, 0.090), (0, 0, 0), "metal_dark", 0.006), sg(0, -0.005), fw, u)); g(orient(cyl(0.030, 0.022, (0, 0, 0), 'z', "metal_worn", 14, 0.004), sg(0, 0.050), fw, u)); g(rod(sg(-0.055, 0.085), sg(0.050, 0.085), 0.019, "metal_dark", 10)); g(rod(sg(-0.085, 0.085), sg(-0.050, 0.085), 0.023, "rubber", 10)); g(dot(sg(0.051, 0.085), 0.016, fw, "lens", 9)); g(dot(sg(-0.0855, 0.085), 0.016, -fw, "lens", 9)); g([rod(sg(0, z, x0), sg(0, z, x1), 0.011, "metal_worn", 8) for z, x0, x1 in ((0.010, 0.025, 0.050), (-0.020, -0.050, -0.025))])
    M.add("gun", G)
    # bipod: cross axle, elevating screw, two splayed legs, handwheel, spreader chain; hangs 0.70 below the collar
    C = BALL+V((0, cy, 0)); at = lambda x, y, z: C+V((x, y, z)); q = [cyl(0.021, 0.200, tuple(at(0, 0, -0.085)), 'x', "metal_dark", 12, 0.004), rod(at(0, 0, -0.080), at(0, 0, -0.300), 0.024, "metal_dark", 12), rod(at(0, 0, -0.230), at(0, 0, -0.340), 0.032, "paint", 12), k.ellipsoid("hub", (0.048, 0.040, 0.045), at(0, 0, -0.335), "paint", 12, 7)]
    q += [box((0.036, 0.055, 0.060), at(s*0.052, 0, -0.045), "metal_dark", 0.006) for s in (-1, 1)]+[torus(0.052, 0.008, at(-0.130, 0, -0.085), 'x', "metal_dark", 14, 5), rod(at(-0.130, 0, -0.085), at(-0.09, 0, -0.085), 0.011, "metal_worn", 7), rod(at(-0.133, 0.040, -0.052), at(-0.170, 0.040, -0.052), 0.009, "wood", 7), rod(at(0.034, 0, -0.335), at(0.100, 0, -0.300), 0.010, "metal_worn", 7), k.ellipsoid("kn", (0.017, 0.017, 0.017), at(0.105, 0, -0.297), "polymer_black", 8, 5)]+[beam(at(-0.130, 0, -0.085-0.05), at(-0.130, 0, -0.085+0.05), 0.012, 0.010, "metal_dark", (0, 1, 0), 0)]
    for s in (-1, 1): q += [rod(at(s*0.020, 0, -0.345), at(s*0.185, 0, -0.545), 0.021, "paint", 10), rod(at(s*0.170, 0, -0.527), at(s*0.305, 0, -0.690), 0.015, "metal_dark", 9), rod(at(s*0.165, 0, -0.521), at(s*0.192, 0, -0.553), 0.026, "metal_dark", 10), cyl(0.040, 0.012, at(s*0.305, 0, -0.690), 'z', "metal_dark", 12, 0.003), rod(at(s*0.305, 0, -0.694), at(s*0.311, 0, -0.700), 0.010, "metal_worn", 6)]
    q += [pipe([at(-0.215, 0, -0.580), at(-0.10, 0, -0.622), at(0, 0, -0.635), at(0.10, 0, -0.622), at(0.215, 0, -0.580)], 0.006, "metal_worn", 5)]; M.add("bipod", q)
    M.mark("muzzle", (0, L+0.01, Z), parent="gun").mark("collar", (0, cy, Z), parent="gun").mark("sight", tuple(sg(-0.095, 0.085)), (-60, 0, 0), "gun").mark("hand_l", (-0.175, cy-0.02, Z+0.01), parent="gun").mark("hand_r", (-0.070, cy-0.22, Z), parent="gun")
    M.mark("seat_gunner", (-0.600, 0.120, 0), parent="turret").mark("pos_loader", (0.560, 0.160, 0), (0, 0, 50), "turret"); M.col_box(-0.27, 0.27, -0.27, 0.27, 0.0, 0.14, 0.03); M.col([(-0.09, 0.05, 0.10), (0.09, 0.05, 0.10), (0.30, 0.50, 0.0), (-0.30, 0.50, 0.0), (-0.09, 0.42, 1.10), (0.09, 0.42, 1.10), (0.09, 0.62, 1.10), (-0.09, 0.62, 1.10)])
    s = M; s.build(); k.check(required=CREWED+["bipod", "collar", "pos_loader", "col_1"], pivots=list(s.nodes), max_tris=8000); finish(out(s.name), 0.25)

def static_howitzer():
    M = Static("static_howitzer"); B = M.base; T = V((0, 0.060, 1.180)); WR, WX, WY = 0.470, 0.985, 0.250; H = 0.560
    # saddle, axle beam, torsion arms, split trails with spades, handles and aiming stakes
    B(lathe([(0, 0.400), (0.200, 0.400), (0.270, 0.440), (0.270, 0.560), (0.230, 0.590), (0.230, 0.640), (0, 0.640)], (0, 0.060, 0), 'z', "paint", 24), box2(-0.780, 0.780, WY-0.075, WY+0.075, 0.400, 0.540, "paint", 0.018), [box2(s*0.740, s*0.850, WY-0.10, WY+0.10, 0.360, 0.580, "paint_dark", 0.014) for s in (-1, 1)], [cyl(0.050, 0.10, (s*0.860, WY, WR), 'x', "metal_dark", 12) for s in (-1, 1)])
    for s in (-1, 1):
        p0, p1 = V((s*0.260, -0.120, 0.500)), V((s*1.270, -3.080, 0.250)); d = (p1-p0).normalized(); x = V((d.y, -d.x, 0)).normalized(); q = lambda t, a=0.0, h=0.0: p0.lerp(p1, t)+x*a+V((0, 0, h))
        B(cyl(0.075, 0.260, tuple(p0), 'z', "metal_dark", 14, 0.010), beam(q(0), q(0.52), 0.150, 0.170, "paint", (0, 0, 1), 0.016), beam(q(0.50), q(1.0), 0.120, 0.140, "paint", (0, 0, 1), 0.014), box((0.20, 0.10, 0.20), q(0.51), "paint_dark", 0.012, (0, 0, math.degrees(math.atan2(d.y, d.x))-90)))
        B(orient(k.prism("spade", [(-0.02, 0.10), (0.05, 0.10), (0.16, -0.30), (0.08, -0.36), (0.03, -0.30)], 0.520, (0, 0, 0), 'yz', "paint_dark", 0.010, 1), q(1.0), d), [orient(k.prism("rib", [(-0.24, 0.06), (0.02, 0.06), (0.07, -0.20)], 0.022, (0, 0, 0), 'yz', "paint_dark", 0, 1), q(1.0, e*0.20), d) for e in (-1, 1)], grab(q(0.93, 0, 0.070), q(0.84, 0, 0.070), (0, 0, 1), 0.12, 0.015, "metal_dark"), grab(q(0.90, s*0.060, 0), q(0.80, s*0.060, 0), x*s, 0.09, 0.014, "metal_dark"))
        B(box(tuple((0.16, 0.42, 0.13)), q(0.33, 0, 0.150), "paint", 0.012, (math.degrees(math.asin(d.z)), 0, math.degrees(math.atan2(d.y, d.x))-90)) if s > 0 else [rod(q(t0, e*0.035, 0.098), q(0.48, e*0.035, 0.098), 0.016, c, 8) for e, c, t0 in ((-1, "white", 0.10), (1, "red", 0.10))], [beam(q(t, -0.085, 0.10), q(t, 0.085, 0.10), 0.035, 0.040, "gear_dark", (0, 0, 1), 0) for t in (0.20, 0.42)])
    M.node("wheel_l1", (-WX, WY, WR)); M.node("wheel_r1", (WX, WY, WR)); [M.add(n, wheel(n+"_", WR, 0.235, (s*WX, WY, WR), s, style="truck", tread="at", seg=20, lugs=13), cyl(0.185, 0.090, (s*(WX-0.090), WY, WR), 'x', "metal_dark", 18, 0.010)) for n, s in (("wheel_l1", -1), ("wheel_r1", 1))]
    # ---- upper carriage: cheeks, equilibrators, laying gear, seat, shield
    M.node("turret", (0, 0.060, 0.640)); M.node("gun", T, "turret"); P = []; a = P.append; ty = T.y
    a(cyl(0.250, 0.050, (0, ty, 0.668), 'z', "paint", 24, 0.010)); a(box2(-0.250, 0.250, ty-0.230, ty+0.230, 0.680, 0.745, "paint", 0.014))
    for s in (-1, 1): a(k.prism("cheek", fillet([(ty-0.260, 0.720), (ty+0.250, 0.720), (ty+0.110, 1.180), (ty+0.085, 1.270), (ty-0.085, 1.270), (ty-0.120, 1.180)], 0.05, 2), 0.050, (s*0.225, 0, 0), 'yz', "paint", 0.010, 1)); a(cyl(0.085, 0.030, (s*0.262, ty, T.z), 'x', "metal_dark", 16, 0.008)); a(rod((s*0.310, ty+0.300, 0.780), (s*0.310, ty-0.140, 1.080), 0.052, "paint_dark", 12)); a(rod((s*0.310, ty-0.100, 1.052), (s*0.310, ty-0.200, 1.120), 0.026, "metal_worn", 9)); a(beam((s*0.24, ty+0.29, 0.77), (s*0.36, ty+0.29, 0.77), 0.07, 0.07, "paint", (0, 0, 1), 0.008))
    # gunner's place on the left: seat, two handwheels, gearbox
    gx, gy, gz = -0.640, -0.660, 0.640; a(beam((-0.200, ty-0.180, 0.710), (gx, gy+0.02, gz-0.050), 0.070, 0.050, "paint_dark", (0, 0, 1), 0.008)); a(cushion((0.400, 0.360, 0.060), (gx, gy, gz-0.030), "leather")); a(rod((gx, gy, gz-0.06), (gx, gy, gz-0.16), 0.030, "metal_dark", 9))
    for wx, wy, wz, ax in ((-0.560, -0.215, 1.040, 'y'), (-0.420, -0.115, 1.180, 'y')): a(torus(0.110, 0.013, (wx, wy, wz), ax, "metal_dark", 18, 6)); a([beam((wx, wy, wz), (wx+0.108*math.cos(R(t)), wy, wz+0.108*math.sin(R(t))), 0.020, 0.012, "metal_dark", (0, 1, 0), 0) for t in (90, 210, 330)]); a(rod((wx, wy-0.01, wz), (wx+0.06, ty-0.02, wz-0.02), 0.018, "metal_worn", 8)); a(rod((wx-0.08, wy-0.005, wz+0.060), (wx-0.08, wy-0.090, wz+0.060), 0.015, "wood", 8))
    a(box2(-0.520, -0.250, ty-0.120, ty+0.060, 0.960, 1.120, "paint_dark", 0.014))
    # shield: folded wings, barrel slot, sight port
    sy = ty+0.390; slot = 0.205
    for s in (-1, 1):
        f = lambda x, z, d, s=s: V((s*x, sy-0.16*(z-0.62)-d, z)); hole = [rrect(0.530, 1.485, 0.320, 0.230, 0.02, 1)] if s < 0 else []
        a(panel("shield", fillet([(slot, 0.620), (0.700, 0.620), (0.700, 1.000), (0.700, 1.780), (slot, 1.780)], [0, 0.04, 0, 0, 0], 1), f, 0.014, 0.004, hole, mat_back="paint_dark")); wn = V((s*0.42, 0.91, 0)).normalized(); wu = V((s*0.91, -0.42, 0)); g = lambda x, z, d, s=s, wu=wu, wn=wn: V((s*0.700, sy-0.16*(z-0.62), z))+wu*x-wn*d
        a(panel("shieldw", fillet([(0, 1.000), (0.400, 1.020), (0.340, 1.700), (0, 1.780)], [0, 0.05, 0.08, 0], 2), g, 0.014, 0.004, mat_back="paint_dark")); a([hinge((s*0.702, sy-0.16*(z-0.62)-0.002, z), s, 0.10, "paint_dark") for z in (1.12, 1.62)]); a(studs([f(x, z, 0) for x in (0.250, 0.650) for z in (0.70, 1.05, 1.40, 1.72)], 0.014, 0.009, (0, 1, 0.15), "metal_dark")); a([beam((s*0.250, ty+0.180, z0), f(0.300, z1, 0.014), 0.045, 0.030, "paint_dark", (0, 0, 1), 0.005) for z0, z1 in ((0.800, 0.840), (1.080, 1.420))]); a(beam(f(0.230, 1.06, 0.022), f(0.690, 1.06, 0.022), 0.030, 0.020, "paint_dark", (0, 0, 1), 0)); a(beam(f(0.230, 1.70, 0.022), f(0.690, 1.70, 0.022), 0.030, 0.020, "paint_dark", (0, 0, 1), 0))
        if s < 0: a(panel("rim", offset(ccw(hole[0]), -0.022), lambda x, z, d: f(x, z, d-0.010), 0.010, 0.003, hole, back=False)); a(orient(box((0.340, 0.012, 0.130), (0, 0, 0), "paint", 0.004), f(0.530, 1.655, -0.052), (0, 0.80, 0.60), (0, -0.60, 0.80))); a([hinge(f(0.530+e*0.11, 1.612, -0.008), -1, 0.045, "metal_dark", 'x') for e in (-1, 1)])
    a(box2(-slot-0.01, slot+0.01, sy-0.020, sy-0.004, 0.620, 0.800, "paint", 0.004)); M.add("turret", P)
    # ---- barrel, cradle, recoil gear, breech, sight
    G = []; g = G.append; b = V((0, ty, T.z+0.060)); g(k.lathe("barrel", [(0.125, -0.620), (0.125, -0.200), (0.105, -0.180), (0.105, 0.900), (0.092, 0.930), (0.072, 2.560), (0.072, 2.600), (0.0535, 2.600), (0.0535, 1.90), (0, 1.90)], tuple(b), 'y', "paint", 20, close=False))
    mb = b.y+2.560; g(k.lathe("brake", [(0.054, 0.0), (0.092, 0.0), (0.104, 0.030), (0.104, 0.130), (0.080, 0.145), (0.080, 0.190), (0.108, 0.205), (0.112, 0.330), (0.096, 0.350), (0.058, 0.350), (0.058, 0.0)], (0, mb, b.z), 'y', "metal_dark", 18, close=True)); g([box((0.012, 0.075, 0.110), (s*0.104, mb+y, b.z), "black", 0) for s in (-1, 1) for y in (0.080, 0.268)])
    g(box2(-0.170, 0.170, b.y-0.860, b.y-0.560, b.z-0.170, b.z+0.170, "metal_dark", 0.018)); g(box2(-0.125, 0.125, b.y-0.800, b.y-0.640, b.z-0.205, b.z+0.010, "metal_worn", 0.012)); y9 = b.y-0.860; g(k.lathe("chamber", [(0.064, -0.012), (0.092, -0.012), (0.100, 0.004), (0.064, 0.004)], (0, y9, b.z), 'y', "metal_worn", 18, close=True)); g(dot((0, y9-0.003, b.z), 0.066, (0, -1, 0), "black", 18)); g([box((0.010, 0.012, 0.330), (s*0.118, y9-0.002, b.z), "black", 0) for s in (-1, 1)]); g(box2(-0.110, 0.110, y9-0.010, y9+0.05, b.z-0.168, b.z-0.112, "metal_worn", 0.006)); g(box2(-0.110, 0.110, y9-0.010, y9+0.05, b.z+0.112, b.z+0.150, "metal_worn", 0.006)); g(studs([(sx_*0.146, y9, b.z+z_) for sx_ in (-1, 1) for z_ in (-0.13, 0, 0.13)], 0.012, 0.010, (0, -1, 0), "metal_worn", 6)); g(rod((0.170, b.y-0.700, b.z+0.080), (0.270, b.y-0.740, b.z+0.100), 0.016, "metal_worn", 8)); g(rod((0.260, b.y-0.740, b.z+0.100), (0.275, b.y-0.760, b.z-0.060), 0.020, "metal_dark", 8))
    g(box2(-0.135, 0.135, ty-0.480, ty+1.020, T.z-0.115, T.z-0.030, "paint", 0.014)); g([rod((s*0.070, ty-0.420, T.z-0.150), (s*0.070, ty+1.150, T.z-0.150), 0.050, "paint_dark", 12) for s in (-1, 1)]); g(rod((0, ty-0.300, b.z+0.170), (0, ty+1.050, b.z+0.155), 0.055, "paint_dark", 12)); g([k.lathe("clamp", [(0.106, y), (0.135, y), (0.135, y+0.060), (0.106, y+0.060)], tuple(b), 'y', "paint_dark", 18, close=True) for y in (0.100, 0.800)]); g([box2(-0.075, 0.075, ty+y, ty+y+0.060, b.z+0.090, b.z+0.215, "paint_dark", 0.008) for y in (0.100, 0.800)]); g([box2(-0.140, 0.140, ty+y, ty+y+0.060, T.z-0.205, T.z-0.020, "paint_dark", 0.008) for y in (-0.300, 0.960)])
    g(cyl(0.060, 0.500, (0, ty, T.z), 'x', "metal_dark", 14)); g(k.prism("arc", fillet([(ty-0.350, T.z-0.100), (ty+0.10, T.z-0.100), (ty+0.02, T.z-0.340), (ty-0.20, T.z-0.300)], 0.05, 2), 0.030, (-0.150, 0, 0), 'yz', "metal_worn", 0, 1))
    # recoil guard and panoramic sight on the left
    g(pipe(bend([(-0.190, b.y-0.520, b.z-0.060), (-0.230, b.y-1.000, b.z-0.060), (-0.230, b.y-1.000, b.z+0.160), (-0.190, b.y-0.520, b.z+0.160)], 0.06, 1), 0.014, "metal_dark", 6)); S = V((-0.445, ty-0.080, T.z+0.250)); g(beam((-0.120, ty-0.080, T.z+0.050), S+V((0.02, 0, -0.10)), 0.060, 0.045, "paint_dark", (0, 1, 0), 0.008)); g(box((0.085, 0.090, 0.130), S+V((0, 0, -0.045)), "paint_dark", 0.010)); g(cyl(0.040, 0.035, S+V((0, 0, 0.035)), 'z', "metal_worn", 16, 0.005)); g(rod(S+V((0, 0, 0.04)), S+V((0, 0, 0.130)), 0.026, "metal_dark", 12)); g(k.prism("head", [(-0.035, 0), (0.040, 0), (0.040, 0.050), (0.0, 0.075), (-0.035, 0.050)], 0.065, tuple(S+V((0, 0, 0.125))), 'yz', "metal_dark", 0.008, 1)); g(dot(S+V((0, 0.0405, 0.153)), 0.021, (0, 1, 0), "lens", 10)); g(rod(S+V((0, -0.030, 0.000)), S+V((0, -0.130, 0.020)), 0.019, "metal_dark", 10)); g(rod(S+V((0, -0.125, 0.019)), S+V((0, -0.165, 0.027)), 0.026, "rubber", 10)); g(dot(S+V((0, -0.1655, 0.027)), 0.018, (0, -1, 0.2), "lens", 9))
    M.add("gun", G); M.mark("muzzle", (0, mb+0.360, b.z), parent="gun").mark("sight", S+V((0, -0.175, 0.027)), parent="gun").mark("hand_l", (-0.640, -0.300, 1.100), parent="turret").mark("hand_r", (-0.500, -0.200, 1.240), parent="turret").mark("seat_gunner", (gx, gy, gz), parent="turret").mark("pos_loader", (0.780, -1.120, 0), (0, 0, 55), "turret").mark("breech", (0, b.y-0.880, b.z), parent="gun").mark("optic_gunner", (S.x, sy+0.02, 1.520), parent="gun")
    M.col_box(-1.10, 1.10, -0.05, 0.62, 0.30, 0.95); M.col_box(-1.02, 1.02, 0.26, 0.46, 0.95, 1.75); M.col_box(-0.18, 0.18, -0.82, 1.15, T.z-0.18, T.z+0.26)
    for s in (-1, 1): c = [(s*0.17, -0.10, 0.36), (s*0.37, -0.10, 0.36), (s*1.40, -3.15, 0.02), (s*1.12, -3.15, 0.02), (s*0.17, -0.10, 0.62), (s*0.37, -0.10, 0.62), (s*1.40, -3.15, 0.36), (s*1.12, -3.15, 0.36)]; M.col([c[3], c[2], c[1], c[0], c[7], c[6], c[5], c[4]] if s > 0 else [c[2], c[3], c[0], c[1], c[6], c[7], c[4], c[5]])
    M.finish(CREWED+["wheel_l1", "wheel_r1", "pos_loader"], 15000, 0.45, standing=False)

def static_aa():
    M = Static("static_aa"); B = M.base; T = V((0, 0.150, 1.075)); RZ = 0.430
    # ground carriage: ring on a Y frame, three levelling jacks, road wheels swung up at the sides, draw bar
    B(lathe([(0.180, 0.300), (0.430, 0.300), (0.460, 0.330), (0.460, 0.400), (0.420, 0.425), (0.180, 0.425)], (0, 0, 0), 'z', "paint", 28, True), cyl(0.20, 0.05, (0, 0, 0.315), 'z', "metal_dark", 16))
    for f in ((0, 1.180), (-0.780, -0.780), (0.780, -0.780)):
        a = V((f[0], f[1], 0)); n = a.normalized(); B(beam(n*0.36+V((0, 0, 0.300)), a+V((0, 0, 0.270)), 0.130, 0.110, "paint", (0, 0, 1), 0.014), rod(a+V((0, 0, 0.400)), a+V((0, 0, 0.040)), 0.032, "metal_worn", 10), rod(a+V((0, 0, 0.330)), a+V((0, 0, 0.200)), 0.052, "paint_dark", 12), cyl(0.135, 0.030, (f[0], f[1], 0.018), 'z', "paint_dark", 18, 0.008), rod(a+V((-0.09, 0, 0.410)), a+V((0.09, 0, 0.410)), 0.012, "metal_dark", 7))
    B(rod((0, 1.20, 0.27), (0, 1.62, 0.20), 0.034, "paint", 10), torus(0.055, 0.016, (0, 1.690, 0.190), 'z', "metal_dark", 14, 6))
    for s in (-1, 1): B(beam((s*0.36, -0.06, 0.345), (s*1.060, -0.06, 0.270), 0.110, 0.080, "paint", (0, 0, 1), 0.012), spare(0.330, 0.170, (s*1.130, -0.06, 0.285), (0, -90+s*20, 0), "steel", "at", paint="paint", seg=18), rod((s*0.60, 0.06, 0.33), (s*1.00, 0.06, 0.27), 0.022, "metal_dark", 8))
    # ---- rotating platform: deck, seats, foot rests, side frames, handwheels
    M.node("turret", (0, 0, RZ)); M.node("gun", T, "turret"); P = []; a = P.append; SY, SZ = -0.720, 0.640
    a(cyl(0.440, 0.040, (0, 0, RZ+0.022), 'z', "paint", 28, 0.008)); a(box2(-0.700, 0.700, -0.900, 0.120, RZ+0.030, RZ+0.062, "paint_dark", 0.008)); a([box2(s*0.42-0.20, s*0.42+0.20, y-0.010, y+0.010, RZ+0.062, RZ+0.070, "metal_worn", 0) for s in (-1, 1) for y in (-0.34, -0.24, -0.14, -0.04)])
    for s in (-1, 1):
        a(k.prism("frame", fillet([(-0.200, RZ+0.04), (0.420, RZ+0.04), (0.260, T.z-0.05), (0.215, T.z+0.085), (0.085, T.z+0.085), (0.040, T.z-0.05)], 0.05, 2), 0.045, (s*0.390, 0, 0), 'yz', "paint", 0.009, 1)); a(cyl(0.075, 0.030, (s*0.424, T.y, T.z), 'x', "metal_dark", 14, 0.007))
        x = s*0.365; a(cushion((0.420, 0.360, 0.055), (x, SY, SZ-0.028), "leather")); a(cushion((0.400, 0.050, 0.240), (x, SY-0.320, SZ+0.230), "leather", (8, 0, 0))); a([rod((x+e*0.13, SY-0.17, SZ-0.04), (x+e*0.13, SY-0.345, SZ+0.200), 0.013, "metal_dark", 6) for e in (-1, 1)]); a(rod((x, SY, RZ+0.05), (x, SY, SZ-0.05), 0.034, "metal_dark", 10))
        a(beam((x, -0.09, RZ+0.05), (x, -0.32, RZ+0.05), 0.03, 0.03, "paint_dark")); a(box((0.300, 0.110, 0.020), (x, -0.100, RZ+0.130), "metal_worn", 0.004, (28, 0, 0))); a(beam((x, -0.05, RZ+0.05), (x, -0.090, RZ+0.125), 0.04, 0.03, "paint_dark", (0, 1, 0), 0))
        hx, hy, hz = s*0.610, -0.260, 1.060; a(torus(0.115, 0.013, (hx, hy, hz), 'y', "metal_dark", 18, 6)); a([beam((hx, hy, hz), (hx+0.113*math.cos(R(t)), hy, hz+0.113*math.sin(R(t))), 0.020, 0.012, "metal_dark", (0, 1, 0), 0) for t in (90, 210, 330)]); a(rod((hx-s*0.08, hy, hz+0.07), (hx-s*0.08, hy-0.080, hz+0.07), 0.015, "wood", 8)); a(rod((hx, hy, hz), (s*0.560, 0.02, hz-0.06), 0.018, "metal_worn", 8)); a(box((0.17, 0.18, 0.17), (s*0.520, 0.060, hz-0.070), "paint_dark", 0.014)); a(beam((s*0.52, 0.06, hz-0.15), (s*0.42, 0.06, RZ+0.05), 0.07, 0.05, "paint_dark", (0, 1, 0), 0))
    a(box((0.24, 0.22, 0.20), (0, -0.02, RZ+0.15), "paint_dark", 0.016)); a([rod((e*0.17, 0.30, RZ+0.06), (e*0.17, 0.42, T.z-0.18), 0.040, "paint_dark", 10) for e in (-1, 1)]); a([rod((e*0.17, 0.40, T.z-0.24), (e*0.17, 0.45, T.z-0.06), 0.024, "metal_worn", 8) for e in (-1, 1)])
    M.add("turret", P)
    # ---- twin cannon: receivers, barrels with flash cones, cradle, belt boxes, sight
    G = []; g = G.append; X = 0.180; g(cyl(0.045, 0.760, tuple(T), 'x', "metal_dark", 12)); g(box2(-0.290, 0.290, T.y-0.20, T.y+0.40, T.z-0.115, T.z-0.060, "paint", 0.012)); g(box2(-0.080, 0.080, T.y-0.16, T.y+0.30, T.z-0.07, T.z+0.030, "paint_dark", 0.010))
    for s in (-1, 1):
        c = V((s*X, T.y, T.z+0.030)); g(k.prism("rec", [(T.y-0.535, c.z-0.060), (T.y+0.260, c.z-0.080), (T.y+0.260, c.z+0.065), (T.y-0.475, c.z+0.065), (T.y-0.535, c.z+0.035)], 0.120, (c.x, 0, 0), 'yz', "metal_dark", 0.010, 1)); g(box2(c.x-0.045, c.x+0.045, T.y-0.36, T.y+0.10, c.z+0.062, c.z+0.088, "metal_dark", 0.006)); g(cyl(0.030, 0.040, (c.x, T.y-0.545, c.z-0.010), 'y', "metal_worn", 10, 0.006))
        g(k.lathe("barrel", [(0.052, 0.250), (0.052, 0.430), (0.042, 0.445), (0.040, 0.560), (0.030, 0.600), (0.0265, 1.840), (0.034, 1.850), (0.034, 1.890), (0.028, 1.900), (0.062, 2.120), (0.062, 2.135), (0.054, 2.135), (0.016, 1.960), (0, 1.960)], tuple(c), 'y', "metal_dark", 14, close=False)); g(k.lathe("collar", [(0.040, 0.72), (0.044, 0.72), (0.044, 0.76), (0.030, 0.76)], tuple(c), 'y', "metal_worn", 12, close=False)); g(grab((c.x, T.y+0.66, c.z+0.028), (c.x, T.y+0.86, c.z+0.026), (0, 0, 1), 0.055, 0.010)); g(rod((c.x, T.y+0.24, c.z-0.075), (c.x, T.y+0.62, c.z-0.055), 0.018, "metal_worn", 8))
        bx = s*0.640; g(k.box("belt", (0.260, 0.380, 0.250), (bx, T.y+0.040, T.z-0.010), "paint", 0.014, 1)); g(box((0.268, 0.388, 0.020), (bx, T.y+0.040, T.z+0.105), "paint_dark", 0.004)); g(box2(min(s*0.240, s*0.515), max(s*0.240, s*0.515), T.y-0.060, T.y+0.120, T.z+0.035, T.z+0.100, "paint_dark", 0.008)); g([box((0.012, 0.392, 0.030), (bx+s*0.128, T.y+0.040, T.z+z), "paint_dark", 0) for z in (-0.08, 0.04)]); g(grab((bx, T.y-0.03, T.z+0.115), (bx, T.y+0.11, T.z+0.115), (0, 0, 1), 0.040, 0.009)); g(beam((s*0.29, T.y+0.04, T.z-0.09), (s*0.54, T.y+0.04, T.z-0.115), 0.20, 0.030, "paint_dark", (0, 0, 1), 0.004))
    g(box2(-X-0.05, X+0.05, T.y+0.50, T.y+0.56, T.z-0.015, T.z+0.075, "paint_dark", 0.008))
    # AA ring sight in front of the left seat, reflector box, back sight; both on a rail beside the receivers
    sx, sz = -0.365, SZ+0.785; g(beam((sx+0.060, T.y-0.36, T.z+0.105), (sx+0.060, T.y+0.36, T.z+0.105), 0.040, 0.040, "paint_dark", (0, 0, 1), 0.006)); g(beam((-0.230, T.y+0.02, T.z+0.075), (sx+0.050, T.y+0.02, T.z+0.105), 0.080, 0.040, "paint_dark", (0, 0, 1), 0.006)); fy, ry = T.y+0.330, T.y-0.350
    g(rod((sx+0.055, fy, T.z+0.11), (sx, fy, sz-0.142), 0.012, "metal_dark", 7)); g(torus(0.140, 0.0065, (sx, fy, sz), 'y', "metal_dark", 22, 5)); g(torus(0.070, 0.0045, (sx, fy, sz), 'y', "metal_dark", 16, 4)); g([beam((sx+0.140*math.cos(R(t)), fy, sz+0.140*math.sin(R(t))), (sx+0.016*math.cos(R(t)), fy, sz+0.016*math.sin(R(t))), 0.006, 0.006, "metal_dark", (0, 1, 0), 0) for t in (0, 90, 180, 270)]); g(torus(0.015, 0.004, (sx, fy, sz), 'y', "red", 10, 4)); g(rod((sx+0.055, ry, T.z+0.11), (sx+0.004, ry, sz-0.022), 0.010, "metal_dark", 7)); g(torus(0.020, 0.0050, (sx, ry, sz), 'y', "metal_dark", 14, 5))
    M.add("gun", G); M.mark("muzzle", (0, T.y+2.150, T.z+0.030), parent="gun").mark("muzzle_l", (-X, T.y+2.150, T.z+0.030), parent="gun").mark("muzzle_r", (X, T.y+2.150, T.z+0.030), parent="gun").mark("sight", (sx, ry, sz), parent="gun").mark("hand_l", (-0.665, -0.300, 1.060), parent="turret").mark("hand_r", (-0.500, -0.300, 1.060), parent="turret").mark("seat_gunner", (-0.365, SY, SZ), parent="turret").mark("pos_loader", (1.080, -0.62, 0), (0, 0, 50), "turret")
    M.col_box(-0.80, 0.80, -0.85, 0.85, 0.05, 0.50); M.col_box(-0.62, 0.62, -0.55, 0.62, 0.50, 1.22)
    M.finish(CREWED+["pos_loader"], 15000, 0.4, standing=False)

def static_searchlight():
    M = Static("static_searchlight"); B = M.base; T = V((0, 0, 1.090)); feet = [(0.0, 0.66, 0.0), (-0.60, -0.36, 0.0), (0.60, -0.36, 0.0)]; tripod(M, 0.560, feet, 0.028, 0.075)
    B([sandbag((f[0]*0.96, f[1]*0.96, 0.014), y) for f, y in zip(feet, (90, 25, -25))])
    # little generator pack with cable
    B(box((0.42, 0.30, 0.26), (0.78, 0.30, 0.170), "paint", 0.016), box((0.44, 0.32, 0.030), (0.78, 0.30, 0.030), "metal_dark", 0), [box((0.03, 0.30, 0.03), (0.78+e*0.17, 0.30, 0.050), "rubber", 0) for e in (-1, 1)], louvres((0.78, 0.143, 0.180), 0.26, 0.15, 4, (0, -1, 0), "paint_dark"), pipe(bend([(0.60, 0.20, 0.30), (0.60, 0.20, 0.400), (0.96, 0.20, 0.400), (0.96, 0.20, 0.30)], 0.05, 1), 0.012, "metal_dark", 6), cyl(0.035, 0.05, (0.88, 0.34, 0.315), 'z', "red", 10, 0.006), cyl(0.028, 0.10, (0.990, 0.36, 0.200), 'x', "metal_worn", 9))
    B(pipe([(0.58, 0.32, 0.10), (0.46, 0.36, 0.020), (0.30, 0.22, 0.016), (0.24, 0.02, 0.016), (0.10, -0.08, 0.020), (0.050, -0.03, 0.20), (0.030, 0, 0.36)], 0.013, "rubber", 6))
    M.node("turret", (0, 0, 0.620)); M.node("gun", T, "turret"); P = []; a = P.append; W = 0.375
    a(cyl(0.080, 0.050, (0, 0, 0.640), 'z', "metal_dark", 18, 0.008)); a(pipe(bend([(-W, 0, T.z), (-W, 0, 0.700), (W, 0, 0.700), (W, 0, T.z)], 0.10, 3), 0.026, "paint", 10)); a(cyl(0.050, 0.060, (0, 0, 0.690), 'z', "paint", 14, 0.008)); a([cyl(0.045, 0.040, (s*W, 0, T.z), 'x', "metal_dark", 14, 0.006) for s in (-1, 1)]); a([rod((s*(W+0.015), 0, T.z), (s*(W+0.075), 0, T.z), 0.013, "metal_worn", 7) for s in (-1, 1)]); a([k.ellipsoid("kn", (0.030, 0.030, 0.030), (s*(W+0.085), 0, T.z), "polymer_black", 9, 6) for s in (-1, 1)]); M.add("turret", P)
    # drum lamp: ribbed body, dished reflector, bulb with shade, glass and guard bars, handles behind
    G = []; g = G.append; c = tuple(T); g(k.lathe("drum", [(0, -0.265), (0.110, -0.262), (0.200, -0.235), (0.270, -0.185), (0.300, -0.120), (0.300, -0.060), (0.312, -0.055), (0.312, -0.035), (0.300, -0.030), (0.300, 0.150), (0.325, 0.160), (0.325, 0.200), (0.300, 0.205), (0.296, 0.150)], c, 'y', "paint", 28, close=False))
    g(face_to(k.lathe("reflector", [(0.296, 0.150), (0.250, 0.040), (0.180, -0.050), (0.090, -0.105), (0, -0.120)], c, 'y', "chrome", 24, close=False), (0, 1, 0))); g(k.ellipsoid("bulb", (0.050, 0.075, 0.050), (T.x, T.y+0.000, T.z), "light_white", 12, 8)); g(rod((0, -0.11, T.z), (0, -0.05, T.z), 0.026, "metal_worn", 10)); g(face_to(k.lathe("glass", [(0.298, 0.176), (0.180, 0.194), (0, 0.200)], c, 'y', "glass", 24, close=False), (0, 1, 0)))
    g([box((0.012, 0.014, 0.600*math.sqrt(1-(x/0.31)**2)), (x, 0.212, T.z), "metal_dark", 0) for x in (-0.18, -0.06, 0.06, 0.18)]); g([box((0.016, 0.016, 0.030), (0.312*math.cos(R(t)), 0.180, T.z+0.312*math.sin(R(t))), "metal_dark", 0, (0, 90-t, 0)) for t in (30, 150, 270)]); g(k.lathe("vent", [(0.060, -0.02), (0.060, 0.045), (0.085, 0.050), (0.085, 0.070), (0, 0.080)], (0, -0.060, T.z+0.295), 'z', "paint_dark", 14, close=False)); g([cyl(0.030, 0.085, (s*0.325, 0, T.z), 'x', "metal_dark", 12) for s in (-1, 1)])
    g([pipe(bend([(s*0.165, -0.225, T.z-0.060), (s*0.175, -0.400, T.z-0.060), (s*0.175, -0.400, T.z+0.075), (s*0.165, -0.225, T.z+0.075)], 0.03, 1), 0.012, "metal_dark", 7) for s in (-1, 1)]); g([rod((s*0.1745, -0.400, T.z-0.040), (s*0.1745, -0.400, T.z+0.055), 0.019, "rubber", 9) for s in (-1, 1)]); g(box((0.120, 0.040, 0.090), (0, -0.270, T.z+0.010), "paint_dark", 0.010)); g(rod((0, -0.285, T.z+0.020), (0, -0.315, T.z+0.045), 0.009, "red", 7)); g([rod((0, y, T.z+0.300 if y > 0 else T.z+0.230), (0, y, T.z+0.375), 0.007, "metal_dark", 6) for y in (0.170, -0.200)]); g(torus(0.022, 0.005, (0, -0.200, T.z+0.395), 'y', "metal_dark", 12, 5)); g(k.ellipsoid("bead", (0.009, 0.009, 0.009), (0, 0.170, T.z+0.392), "metal_worn", 8, 5))
    M.add("gun", G); M.mark("beam", (0, 0.215, T.z), parent="gun").mark("muzzle", (0, 0.215, T.z), parent="gun").mark("sight", (0, -0.200, T.z+0.395), parent="gun").mark("hand_l", (-0.1745, -0.400, T.z+0.008), parent="gun").mark("hand_r", (0.1745, -0.400, T.z+0.008), parent="gun").mark("seat_gunner", (0, -0.780, 0), parent="turret")
    M.col([(-0.30, -0.22, 0), (0.30, -0.22, 0), (0.12, 0.45, 0), (-0.12, 0.45, 0), (-0.10, -0.10, 0.74), (0.10, -0.10, 0.74), (0.10, 0.10, 0.74), (-0.10, 0.10, 0.74)]); M.col_box(-0.40, 0.40, -0.28, 0.22, 0.76, 1.42); M.col_box(0.56, 1.00, 0.14, 0.46, 0.0, 0.40)
    M.finish(CREWED+["beam"], 8500, 0.3)

def static_radio():
    M = Static("static_radio"); B = M.base; CZ = 0.620
    # stout supply crate with rope handles, folded canvas under the set
    B(k.box("chest", (0.860, 0.520, 0.480), (0, 0, 0.300), "polymer_green", 0.014, 1), k.box("lid", (0.880, 0.540, 0.070), (0, 0, CZ-0.043), "polymer_green", 0.012, 1), [box((0.055, 0.545, 0.56), (x, 0, 0.330), "paint_dark", 0) for x in (-0.30, 0.30)], [box((0.10, 0.50, 0.06), (x, 0, 0.030), "wood", 0) for x in (-0.30, 0.30)], [box((0.06, 0.018, 0.075), (x, -0.272, CZ-0.085), "metal_dark", 0) for x in (-0.17, 0.17)], [pipe(bend([(s*0.430, -0.13, 0.42), (s*0.480, -0.12, 0.34), (s*0.480, 0.12, 0.34), (s*0.430, 0.13, 0.42)], 0.04, 1), 0.014, "canvas", 6) for s in (-1, 1)], cushion((0.62, 0.44, 0.022), (-0.06, 0.0, CZ+0.003), "canvas", bevel=0.008))
    z0 = CZ+0.014; F = -0.165; N = (0, -1, 0)
    # receiver-transmitter: ribbed case, recessed face with dials, meter, knobs, speaker
    B(k.box("rt", (0.440, 0.300, 0.250), (-0.100, 0.000, z0+0.135), "paint", 0.014, 1), [box((0.446, 0.018, 0.256), (-0.100, y, z0+0.135), "paint_dark", 0) for y in (0.07, 0.02, -0.03)], [box((0.40, 0.03, 0.020), (-0.100, y, z0+0.004), "rubber", 0) for y in (-0.10, 0.10)], panel("face", offset(ccw(rrect(-0.100, z0+0.135, 0.450, 0.260, 0.02, 1)), 0.0), front_fn(lambda x, z: F, -1), 0.022, 0.004, [rrect(-0.100, z0+0.135, 0.400, 0.210, 0.015, 1)], material="paint_dark", back=False), box((0.402, 0.006, 0.212), (-0.100, F+0.016, z0+0.135), "polymer_black", 0))
    fy = F+0.012; B(gauge((-0.225, fy, z0+0.185), 0.036, N, "white", -25), gauge((-0.225, fy, z0+0.092), 0.026, N, "white", 30), box((0.120, 0.006, 0.034), (-0.085, fy, z0+0.205), "green", 0), [box((0.012, 0.004, 0.020), (-0.128+0.029*i, fy-0.004, z0+0.205), "black", 0) for i in range(4)], [cyl(r, 0.026, (x, fy-0.010, z0+z), 'y', "metal_dark", 10, 0.004) for x, z, r in ((-0.130, 0.145, 0.019), (-0.075, 0.145, 0.019), (-0.020, 0.145, 0.015), (-0.140, 0.075, 0.024))], [cyl(0.006, 0.026, (x, fy-0.010, z0+0.078), 'y', "metal" if i else "red", 6) for i, x in enumerate((-0.080, -0.050, -0.020))], cyl(0.044, 0.008, (0.050, fy-0.002, z0+0.180), 'y', "metal_dark", 16), [box((0.070, 0.004, 0.005), (0.050, fy-0.008, z0+0.165+0.015*i), "black", 0) for i in range(3)], [cyl(0.013, 0.022, (x, fy-0.010, z0+0.080), 'y', "metal_worn", 9) for x in (0.030, 0.072)])
    B([pipe(bend([(x, F+0.004, z0+0.025), (x, F-0.045, z0+0.025), (x, F-0.045, z0+0.245), (x, F+0.004, z0+0.245)], 0.03, 1), 0.007, "metal_dark", 6) for x in (-0.318, 0.118)], grab((-0.200, 0, z0+0.262), (0.0, 0, z0+0.262), (0, 0, 1), 0.045, 0.009))
    # battery / amplifier box, handset on its hook with coiled lead, headphones, map board, mug
    B(k.box("amp", (0.230, 0.290, 0.170), (0.270, 0.010, z0+0.088), "paint", 0.012, 1), louvres((0.270, -0.139, z0+0.090), 0.15, 0.09, 4, N, "paint_dark", frame=False), box((0.03, 0.03, 0.03), (0.180, -0.140, z0+0.15), "red", 0))
    h = [V((0.215, -0.060, z0+0.200)), V((0.335, -0.030, z0+0.200))]; d = (h[1]-h[0]).normalized(); B(rod(h[0], h[1], 0.014, "polymer_black", 9), [rod(p+V((0, 0, 0.012)), p+V((0, 0, -0.022)), 0.027, "polymer_black", 12) for p in (h[0]-d*0.012, h[1]+d*0.012)], pipe([h[0]+V((-0.02, 0.0, -0.01)), (0.165, -0.105, z0+0.150), (0.140, -0.185, z0+0.060), (0.100, -0.200, z0+0.030), (0.074, -0.180, z0+0.075)], 0.007, "rubber", 6))
    B([cyl(0.034, 0.030, (0.10+0.10*i, 0.175, z0+0.018), 'z', "rubber", 12, 0.006) for i in range(2)], pipe([(0.10, 0.175, z0+0.036), (0.105, 0.195, z0+0.085), (0.15, 0.205, z0+0.112), (0.195, 0.195, z0+0.085), (0.20, 0.175, z0+0.036)], 0.007, "metal_dark", 6))
    # sectional mast behind the crate with ground-plane head, guy lines, feeder cable
    mx, my = 0.400, 0.400; B(cyl(0.075, 0.020, (mx, my, 0.010), 'z', "metal_dark", 14, 0.004), rod((mx, my, 0.0), (mx, my, 0.95), 0.024, "paint_dark", 10), rod((mx, my, 0.93), (mx, my, 1.90), 0.019, "paint_dark", 9), rod((mx, my, 1.88), (mx, my, 2.62), 0.015, "paint_dark", 8), [rod((mx, my, z-0.035), (mx, my, z+0.035), r, "metal_dark", 10) for z, r in ((0.94, 0.031), (1.89, 0.025))], cyl(0.034, 0.080, (mx, my, 2.660), 'z', "polymer_black", 12, 0.008), rod((mx, my, 2.69), (mx, my, 3.42), 0.007, "metal", 6), [rod((mx, my, 2.655), (mx+0.42*math.cos(a), my+0.42*math.sin(a), 2.42), 0.006, "metal", 5) for a in (R(45+90*i) for i in range(4))])
    for g in (V((mx+0.80, my+0.46, 0)), V((mx-0.80, my+0.46, 0)), V((mx+0.70, my-0.62, 0))): B(rod((mx, my, 1.86), g+V((0, 0, 0.05)), 0.0045, "canvas", 4), rod(g+V((0, 0, 0.09)), g, 0.011, "wood_light", 6))
    B(pipe([(mx-0.02, my, 2.62), (mx-0.03, my-0.01, 1.70), (mx-0.03, my-0.01, 0.90), (mx-0.08, my-0.10, 0.70), (0.30, 0.18, z0+0.120), (0.280, 0.150, z0+0.100)], 0.007, "rubber", 5), box((0.030, 0.045, 0.012), (0.20, 0.215, z0+0.006), "metal_dark", 0))
    B(orient(k.join([box((0.24, 0.32, 0.010), (0, 0, 0), "wood", 0), box((0.21, 0.28, 0.004), (0, -0.01, 0.007), "white", 0), box((0.08, 0.025, 0.014), (0, 0.145, 0.010), "metal", 0)]+[box((0.15, 0.004, 0.002), (0, 0.08-0.035*i, 0.0095), "black", 0) for i in range(5)], "board", (0, 0, 0)), (-0.08, -0.345, 0.166), (0.0, 0.31, 0.95), (0, -0.95, 0.31)))
    M.mark("pos_operator", (-0.05, -0.720, 0)).mark("hand_r", (0.275, -0.045, z0+0.205)).mark("hand_l", (-0.140, F-0.03, z0+0.110)).mark("speaker", (0.050, F-0.01, z0+0.180), (0, 0, 180))
    M.col_box(-0.45, 0.50, -0.28, 0.28, 0.0, CZ+0.28); M.finish(["pos_operator", "hand_l", "hand_r"], 6500, 0.25)

MODELS = {"static_hmg": static_hmg, "static_hmg_east": static_hmg_east, "static_gmg": static_gmg, "static_at": static_at, "static_mortar": static_mortar,
          "static_howitzer": static_howitzer, "static_aa": static_aa, "static_searchlight": static_searchlight, "static_radio": static_radio}

def main():
    for n in (sys.argv[1:] or list(MODELS)): MODELS[n]()
if __name__ == "__main__": main()
