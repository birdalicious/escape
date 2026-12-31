"""Builds the blob people: body, eyes, lids, mouth, limbs, hands and boots."""
import sys, os, math; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as k, blob as b
from mathutils import Vector as V, Matrix
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models", "characters")
def out(n): return os.path.join(OUT, n + ".glb")

def body():
    k.reset()
    def dense(z0, z1, n):
        import bisect
        return [z0+(z1-z0)*i/n for i in range(n+1)]
    import numpy as np
    from scipy.interpolate import PchipInterpolator
    zs = [p[0] for p in b.PROFILE]; rs = [p[1] for p in b.PROFILE]
    a = np.concatenate([[0], np.cumsum(np.hypot(np.diff(zs), np.diff(rs)))]); fz, fr = PchipInterpolator(a, zs), PchipInterpolator(a, rs)
    t = np.linspace(0, a[-1], 46); pts = [(max(0.0, float(fr(x))), float(fz(x))) for x in t]; pts[0] = (0, b.BASE); pts[-1] = (0, b.TOP)
    lo = [p for p in pts if p[1] <= b.COLLAR_Z]+[(b.radius(b.COLLAR_Z)+0.002, b.COLLAR_Z)]
    hi = [(b.radius(b.COLLAR_Z-0.03)-0.004, b.COLLAR_Z-0.03)]+[p for p in pts if p[1] > b.COLLAR_Z-0.02]
    shirt = k.lathe("shirt", [(r+0.006 if r > 0 else 0, z) for r, z in lo]+[(b.radius(b.COLLAR_Z)-0.012, b.COLLAR_Z+0.003)], (0,0,0), 'z', "uniform", 40, close=False)
    skin = k.lathe("skin", hi, (0,0,0), 'z', "skin", 40, close=False)
    for o in (shirt, skin): k.deform(o, lambda p: V((p.x, p.y*b.DEPTH, p.z)))
    parts = [shirt, skin]
    # collar, belt, pockets, buttons
    parts.append(b.shell("collar", 12, 348, 1.135, 1.185, 0.004, 0.016, "uniform", na=36, nz=2, bevel=0.006))
    parts.append(b.shell("belt", 0, 360, 0.565, 0.615, 0.006, 0.012, "gear_dark", na=40, nz=2, bevel=0.004))
    bk = k.box("buckle", (0.07, 0.016, 0.055), b.point(0, 0.59, 0.024), "metal", 0.006); parts.append(bk)
    for s in (-1, 1):
        parts.append(b.pouch(s*30, 0.98, (0.115, 0.016, 0.12), 0.0, "uniform", 0.007, True))
    for z in (0.70, 0.82, 0.94, 1.06): parts.append(k.cyl("btn", 0.011, 0.008, b.point(0, z, 0.009), 'y', "gear_dark", seg=10))
    k.join(parts, "body", (0,0,0)); k.export(out("blob_body"), ao=True, ao_dist=0.25)

def eye():
    k.reset(); e = k.ellipsoid("eye", (1,1,1), (0,0,0), "eye_white", 28, 18)
    # slightly wonky pupil, like a felt-tip dot: a cap hugging the ball
    import bmesh
    bm = bmesh.new(); seg = 40; c = bm.verts.new((0, 1.022, 0)); rings = []
    for q in (0.35, 0.7, 1.0):
        ring = []
        for i in range(seg):
            a = 2*math.pi*i/seg; w = 0.315*q*(1+0.030*math.sin(2*a+0.6)+0.018*math.sin(3*a+1)); x, z = w*math.cos(a), w*math.sin(a)*1.08
            ring.append(bm.verts.new((x, math.sqrt(max(0, 1.022**2-x*x-z*z)) if q < 1 else math.sqrt(max(0, 1.004**2-x*x-z*z)), z)))
        rings.append(ring)
    for i in range(seg):
        j = (i+1) % seg; bm.faces.new((c, rings[0][i], rings[0][j]))
        for a, b in zip(rings, rings[1:]): bm.faces.new((a[i], b[i], b[j], a[j]))
    p = k.from_bm(bm, "pupil", "eye_black"); k.join([e, p], "eye", (0,0,0)); k.export(out("blob_eye"), ao=False)
    # eyelid: half shell, closed edge at y=0 plane; rotate around X to blink
    k.reset(); prof = [(1.06*math.cos(a), 1.06*math.sin(a)) for a in [math.pi/2*i/9 for i in range(10)]]; prof[-1] = (0, 1.06)
    k.lathe("lid", [(0.985, 0.0)]+prof, (0,0,0), 'z', "skin", 28, close=False); k.export(out("blob_lid"), ao=False)
    k.reset(); m = k.pipe("mouth", [(x/10*0.062, 0.0 - 0.10*(x/10*0.062)**2*8, -0.006*math.cos(x/10*1.4)) for x in range(-10, 11)], [0.0042+0.0035*(1-abs(x)/10) for x in range(-10, 11)], "mouth", 8); k.export(out("blob_mouth"), ao=False)
    k.reset(); k.ellipsoid("mouth_open", (0.05, 0.02, 0.034), (0,0,0), "mouth", 18, 10); k.export(out("blob_mouth_open"), ao=False)

def limb():
    k.reset(); prof = []
    for i in range(5): a = -math.pi/2+math.pi/2*i/4; prof.append((max(0.0, math.cos(a)), math.sin(a)))
    prof += [(1.0, i/18) for i in range(1, 18)]
    for i in range(5): a = math.pi/2*i/4; prof.append((max(0.0, math.cos(a)), 1+math.sin(a)))
    prof[0] = (0, -1); prof[-1] = (0, 2); k.lathe("limb", prof, (0,0,0), 'z', "uniform", 14, close=False); k.export(out("blob_limb"), ao=False)

def smooth_pts(pts, n=5):
    """Catmull-Rom through points."""
    P = [V(p) for p in pts]; P = [P[0]*2-P[1]]+P+[P[-1]*2-P[-2]]; o = []
    for i in range(1, len(P)-2):
        a, b, c, d = P[i-1:i+3]
        for j in range(n): t = j/n; o.append(0.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    return o+[P[-2]]
def finger(pts, r0, r1):
    q = smooth_pts(pts); return k.join([k.pipe("f", q, [r0+(r1-r0)*i/(len(q)-1) for i in range(len(q))], "skin", 14), k.ellipsoid("t", (r1,)*3, q[-1], "skin", 14, 10)], "f")

def hand():
    """Right hand. Origin = centre of the closed grip; fingers wrap an axis along Z, knuckles towards +Y, wrist towards -Y/+X."""
    for pose in ("grip", "open"):
        k.reset(); parts = []
        if pose == "grip":
            parts.append(k.ellipsoid("palm", (0.031, 0.053, 0.056), (0.037, -0.006, 0.0), "skin", 22, 16))
            for z in (0.037, 0.0, -0.037): parts.append(finger([(0.044, 0.018, z), (0.034, 0.046, z), (0.004, 0.056, z), (-0.028, 0.042, z), (-0.038, 0.012, z), (-0.026, -0.014, z)], 0.0225, 0.0175))
            parts.append(finger([(0.040, -0.030, 0.030), (0.018, -0.046, 0.044), (-0.010, -0.044, 0.050), (-0.032, -0.026, 0.050)], 0.024, 0.0185))
        else:
            parts.append(k.ellipsoid("palm", (0.027, 0.052, 0.054), (0, 0, 0), "skin", 22, 16))
            for z, L in ((0.037, 0.085), (0.0, 0.094), (-0.037, 0.080)): parts.append(finger([(0, 0.020, z), (0.002, 0.030+L*0.4, z*1.12), (-0.006, 0.030+L*0.8, z*1.2), (-0.018, 0.030+L, z*1.22)], 0.0225, 0.0185))
            parts.append(finger([(0, -0.024, 0.034), (-0.012, -0.004, 0.066), (-0.020, 0.018, 0.084), (-0.026, 0.040, 0.094)], 0.024, 0.0185))
        parts.append(k.ellipsoid("wrist", (0.034, 0.036, 0.036), (0.036 if pose == "grip" else 0.0, -0.045, -0.004), "skin", 14, 10)); k.join(parts, "hand", (0,0,0)); k.export(out("blob_hand_" + pose), ao=True, ao_dist=0.04)

def boot():
    k.reset(); secs = []
    for y, w, h, z in ((-0.115, 0.070, 0.05, 0.045), (-0.105, 0.118, 0.095, 0.060), (-0.06, 0.142, 0.125, 0.072), (0.0, 0.148, 0.118, 0.068), (0.06, 0.158, 0.098, 0.060), (0.12, 0.162, 0.088, 0.055), (0.165, 0.130, 0.072, 0.048), (0.185, 0.075, 0.045, 0.042)): secs.append(k.section(y, w, h, z, n=2.8, seg=18))
    u = k.loft("upper", secs, "leather"); sh = k.lathe("shaft", [(0.074, 0.06), (0.084, 0.10), (0.083, 0.17), (0.090, 0.185), (0.086, 0.20), (0.070, 0.20)], (0, -0.035, 0), 'z', "leather", 18, close=False)
    sole = k.prism("sole", [(-0.075, -0.10), (-0.055, -0.125), (0.055, -0.125), (0.075, -0.10), (0.084, 0.06), (0.080, 0.14), (0.045, 0.19), (-0.045, 0.19), (-0.080, 0.14), (-0.084, 0.06)], 0.034, (0,0,0.017), 'xy', "rubber", 0.007)
    laces = [k.box("l", (0.075, 0.010, 0.010), (0, 0.045+0.016*i*-1, 0.112+0.016*i), "gear_dark", 0.003, 1, rot=(-40,0,0)) for i in range(4)]
    k.join([u, sh, sole]+laces, "boot", (0,0,0)); k.export(out("blob_boot"), ao=True, ao_dist=0.12)

if __name__ == "__main__":
    body(); eye(); limb(); hand(); boot()
