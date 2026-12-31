"""Props (ASSET_SPEC section 7) -> assets/models/props/.
    bpython tools/blender/props.py crate_ammo barrel        (no args = all)
Built with parts_military.Build; the furniture functions f_* are shared with the military buildings."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts_military import *
from buildings_military import stove as f_stove, log as f_log, cobble

TAU = 2*math.pi
def done(b, budget=2500, ao=0.12, **kw): b.finish("props", budget=budget, ao_dist=ao, verify_nav=False, **kw)

# ---------------------------------------------------------------------------------------------- flat shapes and pictograms (facing +Y)
def flat(b, pts, y, mat): b.faces([([(x, y, z) for x, z in pts], (0, 1, 0))], mat)
def rect(b, x0, x1, z0, z1, y, mat): flat(b, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y, mat)
def disc(b, x, z, r, y, mat, n=12, sz=1.0): flat(b, [(x+r*math.cos(TAU*(i+.5)/n), z+r*sz*math.sin(TAU*(i+.5)/n)) for i in range(n)], y, mat)
def ribbon(b, a, c, w, y, mat): d = (V((c[0]-a[0], c[1]-a[1]))).normalized()*w/2; flat(b, [(a[0]-d.y, a[1]+d.x), (a[0]+d.y, a[1]-d.x), (c[0]+d.y, c[1]-d.x), (c[0]-d.y, c[1]+d.x)], y, mat)
def icon(b, kind, s=1.0, col="sandbag"):
    """Stencil pictogram, roughly 0.30 x 0.20 m at s = 1. No lettering."""
    with b.at(sc=s):
        if kind == "ammo":
            for x in (-0.08, 0, 0.08): rect(b, x-0.024, x+0.024, -0.095, -0.080, 0, col); rect(b, x-0.021, x+0.021, -0.074, 0.02, 0, col); flat(b, [(x-0.012, 0.028), (x+0.012, 0.028), (x+0.012, 0.055), (x+0.006, 0.085), (x, 0.098), (x-0.006, 0.085), (x-0.012, 0.055)], 0, col)
        elif kind == "rifle":
            rect(b, 0.05, 0.20, 0.012, 0.024, 0, col); rect(b, 0.185, 0.195, 0.024, 0.045, 0, col); rect(b, -0.06, 0.09, -0.004, 0.034, 0.0002, col); flat(b, [(-0.06, 0.030), (-0.20, 0.018), (-0.20, -0.045), (-0.17, -0.045), (-0.06, 0.000)], 0, col); flat(b, [(0.035, -0.002), (0.012, -0.002), (0.022, -0.050), (0.048, -0.082), (0.072, -0.070), (0.048, -0.042)], 0, col); flat(b, [(-0.028, -0.002), (-0.050, -0.002), (-0.066, -0.055), (-0.044, -0.060)], 0, col); rect(b, -0.02, 0.035, 0.040, 0.052, 0, col)
        elif kind == "rocket":
            rect(b, -0.13, 0.05, -0.016, 0.016, 0, col); flat(b, [(0.05, -0.016), (0.075, -0.042), (0.13, -0.040), (0.185, -0.006), (0.185, 0.006), (0.13, 0.040), (0.075, 0.042), (0.05, 0.016)], 0, col); [flat(b, [(-0.13, q*0.020), (-0.10, q*0.020), (-0.145, q*0.060), (-0.175, q*0.060)], 0, col) for q in (-1, 1)]; [rect(b, -0.21-0.0, -0.155, z-0.004, z+0.004, 0, col) for z in (-0.012, 0, 0.012)]
        elif kind == "plaster":                                     # crossed sticking plasters
            for a in (45, -45):
                with b.at(0, 0.0004*(a > 0), 0, 0, 0, a):
                    cap = [(0.10+0.034*math.cos(t), 0.034*math.sin(t)) for t in [R(-90+30*i) for i in range(7)]]; flat(b, cap+[(-x, -z) for x, z in cap], 0.001 if a > 0 else 0, col); rect(b, -0.036, 0.036, -0.034, 0.034, 0.0016 if a > 0 else 0.0004, "white" if col != "white" else "sandbag")
                    [disc(b, x, z, 0.0045, 0.002 if a > 0 else 0.0008, "leather", 5) for x in (-0.085, -0.062, 0.062, 0.085) for z in (-0.013, 0.013)]
        elif kind == "flame":
            flat(b, [(0.062, -0.085), (-0.062, -0.085), (-0.088, -0.030), (-0.060, 0.018), (-0.048, -0.010), (-0.030, 0.050), (0.004, 0.105), (0.012, 0.050), (0.034, 0.026), (0.046, 0.058), (0.080, 0.000), (0.086, -0.040)], 0, col); flat(b, [(0.030, -0.083), (-0.030, -0.083), (-0.036, -0.050), (-0.006, 0.000), (0.012, -0.030), (0.036, -0.050)], 0.0006, "orange" if col != "orange" else "white")
        elif kind == "up":
            for x in (-0.055, 0.055): rect(b, x-0.012, x+0.012, -0.07, 0.03, 0, col); flat(b, [(x-0.038, 0.028), (x+0.038, 0.028), (x, 0.085)], 0, col)
            rect(b, -0.10, 0.10, -0.092, -0.080, 0, col)

# ---------------------------------------------------------------------------------------------- lootable crates with a working lid
def open_crate(name, L, W, H, wood, trim, kind, col, inside, handle="rope", band=None, liner="wood_dark", budget=2450):
    """Hollow chest; `lid` pivots about X at the back (-Y) top edge."""
    b = Build(name, 1); r = b.rnd; t = 0.024; f = 0.035; hl = max(0.09, H*0.24); zh = H-hl; n = 2 if zh-f < 0.24 else 3; h = (zh-f)/n; bx_ = L*0.36
    for x in (-bx_, bx_): b.box((0.075, W-0.03, f), (x, 0, f/2), wood, 0.004)
    b.box((L-0.012, W-0.012, 0.022), (0, 0, f+0.011), wood)
    for i in range(n):
        z = f+h*(i+.5); m = band if band and i == n//2 else wood
        for s in (-1, 1): b.box((L, t, h-0.005), (0, s*(W/2-t/2), z), m, 0.004); b.box((t, W-2*t, h-0.005), (s*(L/2-t/2), 0, z), m, 0.004)
    x1, y1 = L/2-t-0.001, W/2-t-0.001; z0 = f+0.024
    b.faces([([(s*x1, -y1, z0), (s*x1, y1, z0), (s*x1, y1, zh), (s*x1, -y1, zh)], (-s, 0, 0)) for s in (-1, 1)]+[([(-x1, s*y1, z0), (x1, s*y1, z0), (x1, s*y1, zh), (-x1, s*y1, zh)], (0, -s, 0)) for s in (-1, 1)]+[([(-x1, -y1, z0), (x1, -y1, z0), (x1, y1, z0), (-x1, y1, z0)], (0, 0, 1))], liner)
    for x in (-bx_, bx_):
        for s in (-1, 1): b.box((0.075, 0.016, zh-f), (x, s*(W/2+0.006), (zh+f)/2), wood, 0.004)
        b.box((0.055, 0.018, 0.045), (x, W/2+0.021, zh-0.050), "metal", 0.004); b.cyl(0.011, 0.075, (x, -W/2-0.016, zh), "metal_worn", 7, 'x')
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in (f+0.025, zh-0.025): b.box((0.055, 0.055, 0.05), (sx*(L/2-0.024), sy*(W/2-0.024), z), trim)
        q = L/2
        if handle == "rope": b.box((0.03, 0.05, 0.05), (sx*(q+0.008), -0.09, zh*0.72), trim, 0.006); b.box((0.03, 0.05, 0.05), (sx*(q+0.008), 0.09, zh*0.72), trim, 0.006); b.pipe([(sx*(q+0.02), -0.09, zh*0.70), (sx*(q+0.045), -0.075, zh*0.58), (sx*(q+0.052), 0, zh*0.52), (sx*(q+0.045), 0.075, zh*0.58), (sx*(q+0.02), 0.09, zh*0.70)], 0.013, "sandbag", 6)
        else: b.box((0.012, 0.16, 0.05), (sx*(q+0.006), 0, zh*0.62), trim, 0.003); b.pipe([(sx*(q+0.010), -0.055, zh*0.64), (sx*(q+0.040), -0.050, zh*0.60), (sx*(q+0.040), 0.050, zh*0.60), (sx*(q+0.010), 0.055, zh*0.64)], 0.008, "metal", 6)
    s_ = min(1.0, (zh-f)/0.235)
    with b.at(0, W/2+0.0018, (zh+f)/2-0.004): icon(b, kind, s_, col)
    inside(b, x1, y1, z0, zh)
    b.cbx(-L/2, L/2, -W/2, W/2, 0, H, "wood")
    with b.node("lid", (0, -W/2, zh)):
        m = 3 if W > 0.45 else 2
        for i in range(m): b.box((L, W/m-0.004, t), (0, -W/2+W*(i+.5)/m, H-t/2), band if band and i == m//2 else wood, 0.004)
        for s in (-1, 1): b.box((L, t, hl-t), (0, s*(W/2-t/2), zh+(hl-t)/2), wood, 0.004); b.box((t, W-2*t, hl-t), (s*(L/2-t/2), 0, zh+(hl-t)/2), wood, 0.004)
        b.faces([([(-x1, -y1, H-t-0.001), (x1, -y1, H-t-0.001), (x1, y1, H-t-0.001), (-x1, y1, H-t-0.001)], (0, 0, -1))]+[([(s*x1, -y1, zh), (s*x1, y1, zh), (s*x1, y1, H-t), (s*x1, -y1, H-t)], (-s, 0, 0)) for s in (-1, 1)]+[([(-x1, s*y1, zh), (x1, s*y1, zh), (x1, s*y1, H-t), (-x1, s*y1, H-t)], (0, -s, 0)) for s in (-1, 1)], liner)
        for x in (-bx_, bx_): b.box((0.075, W+0.006, 0.015), (x, 0, H+0.005), wood, 0.004); [b.box((0.075, 0.014, hl), (x, s*(W/2+0.005), H-hl/2), wood, 0.003) for s in (-1, 1)]; b.box((0.034, 0.012, 0.095), (x, W/2+0.034, zh-0.008), "metal", 0.003); b.box((0.06, 0.02, 0.012), (x, W/2+0.024, zh+0.040), "metal")
        for sx in (-1, 1): [b.box((0.055, 0.055, 0.045), (sx*(L/2-0.024), sy*(W/2-0.024), H-0.020), trim) for sy in (-1, 1)]
        with b.at(0, 0, H+0.0018, 0, 90): icon(b, kind, min(1.35, W/0.36), col)
    done(b, budget, 0.10, required=["lid"], pivots=["lid"])
def _grid_in(nx, ny, h=0.6, mat="sandbag"):
    def f(b, x1, y1, z0, zh):
        z1 = z0+(zh-z0)*h
        for i in range(1, nx): x = -x1+2*x1*i/nx; b.box((0.010, 2*y1, z1-z0), (x, 0, (z0+z1)/2), mat)
        for i in range(1, ny): y = -y1+2*y1*i/ny; b.box((2*x1, 0.010, z1-z0), (0, y, (z0+z1)/2+0.002), mat)
    return f
def _cradles(nn, rr, paper="sandbag"):
    def f(b, x1, y1, z0, zh):
        r = b.rnd; b.surf(lambda u, v: (-x1+2*x1*u, -y1+2*y1*v, z0+0.018+0.014*math.sin(u*17+v*5)+0.010*math.sin(v*13+u*8)), 9, 4, paper, both=False); z1 = z0+(zh-z0)*0.62
        for x in (-x1*0.62, x1*0.62):
            P = [(-y1, z0), (y1, z0), (y1, z1)]
            for i in range(nn-1, -1, -1): y = -y1+2*y1*(i+.5)/nn; P += [(y+rr*math.cos(a), z1+rr*0.15-rr*math.sin(a)*1.1) if 0 < a < math.pi else (y+rr*math.cos(a), z1) for a in [math.pi*j/5 for j in range(6)]]
            P.append((-y1, z1)); b.extr(P, 'x', x-0.016, x+0.016, "wood_light")
    return f
def crate_ammo(): open_crate("crate_ammo", 0.9, 0.5, 0.4, "polymer_green", "metal_dark", "ammo", "yellow", _grid_in(4, 2))
def crate_weapons(): open_crate("crate_weapons", 1.4, 0.5, 0.45, "wood", "metal_worn", "rifle", "sandbag", _cradles(4, 0.036))
def crate_launchers(): open_crate("crate_launchers", 1.8, 0.6, 0.5, "canvas", "metal_dark", "rocket", "black", _cradles(3, 0.075, "canvas"), "metal", liner="polymer_green")
def crate_medical(): open_crate("crate_medical", 0.8, 0.5, 0.45, "white", "metal", "plaster", "polymer_tan", _grid_in(3, 2, 0.45, "plaster_c"), "metal", band="red", liner="plaster_c")

def crate_supply():
    b = Build("crate_supply", 1); H = 1.2; X = 0.6; r = b.rnd; f = 0.10; n = 6
    for x in (-0.48, 0, 0.48): b.box((0.10, 1.16, f), (x, 0, f/2), "wood", 0.006)
    for d in FACE:
        with b.face(0, 0, d):
            for i in range(n): h = (H-f-0.02)/n; b.box((1.13, 0.022, h-0.008), (0, X-0.030, f+h*(i+.5)), "wood_light" if r.random() < 0.8 else "wood", 0.0, rot=(0, 0, 0))
            for z in (f+0.055, H-0.055): b.box((1.20, 0.030, 0.10), (0, X-0.012, z), "wood", 0.006)
            for x in (-0.55, 0.55): b.box((0.10, 0.029, H-f-0.21), (x, X-0.012, (H+f)/2), "wood", 0.006)
            b.beam((-0.50, X-0.013, f+0.11), (0.50, X-0.013, H-0.11), 0.020, 0.09, "wood", 0.004, up=(0, 1, 0)) if d in ('+x', '-x') else None
            if d in ('+y', '-y'):
                with b.at(0.22, X-0.0175, 0.42): icon(b, "up", 1.1, "black")
                with b.at(-0.20, X-0.0175, 0.80): icon(b, "ammo" if d == '+y' else "plaster", 1.0, "black" if d == '+y' else "red")
            for x in (-0.55, 0.55): [b.box((0.016, 0.006, 0.016), (x, X+0.004, z), "metal_dark") for z in (f+0.055, H-0.055)]
    for i in range(7): b.box((1.16, 0.158, 0.022), (0, -0.505+0.1685*i, H-0.012), "wood_light" if i % 3 else "wood", 0.0)
    for x in (-0.3, 0.3): b.bx(x-0.02, x+0.02, -X-0.006, X+0.006, H-0.001, H+0.004, "metal"); [b.bx(x-0.02, x+0.02, *sorted((s*(X+0.003), s*(X+0.007))), 0.0, H+0.004, "metal") for s in (-1, 1)]
    b.cbx(-X, X, -X, X, 0, H, "wood"); done(b, 1700, 0.14)

# ---------------------------------------------------------------------------------------------- barrels, pallets, industrial
def barrel():
    b = Build("barrel", 2); f_barrel(b, "blue", seg=20, band="white", lid="metal_worn")
    for i in range(7): a = b.rnd.uniform(0, TAU); z = b.rnd.choice((0.88, 0.60, 0.31)); h = b.rnd.uniform(.05, .16); w = b.rnd.uniform(.02, .05); q = 0.2795; b.faces([([(q*math.cos(a-w), q*math.sin(a-w), z-0.03), (q*math.cos(a+w), q*math.sin(a+w), z-0.03), (q*math.cos(a+w*.4), q*math.sin(a+w*.4), z-0.03-h), (q*math.cos(a-w*.4), q*math.sin(a-w*.4), z-0.03-h)], (math.cos(a), math.sin(a), 0))], "rust")
    done(b, 900, 0.10)
def barrel_red():
    b = Build("barrel_red", 2); f_barrel(b, "red", seg=20, band="yellow", lid="red")
    for a in (90, 270):
        with b.at(0, 0, 0, a-90):
            with b.at(0, 0.2935, 0.445, 0, 0, 45): b.box((0.20, 0.008, 0.20), (0, 0, 0), "white", 0.0); b.box((0.178, 0.009, 0.178), (0, 0.0005, 0), "orange")
            with b.at(0, 0.2990, 0.450): icon(b, "flame", 0.72, "black")
    b.pipe([(-0.12, 0.02, 0.868), (-0.08, 0.0, 0.93), (0.06, -0.02, 0.93), (0.10, -0.03, 0.868)], 0.010, "metal_worn", 5); done(b, 900, 0.10)
def f_pallet(b, z=0.0, rz=0.0, x=0.0, y=0.0, L=1.2, W=0.8, bev=0.0):
    r = b.rnd
    with b.at(x, y, z, rz):
        for i in range(5): b.box((L, (0.145 if i in (0, 2, 4) else 0.10), 0.022), (0, -W/2+0.0725+(W-0.145)*i/4, 0.133), r.choice(("wood_light", "wood_light", "wood")), bev)
        for xx in (-L/2+0.072, 0, L/2-0.072): b.box((0.145, W, 0.022), (xx, 0, 0.111), "wood_light", 0); [b.box((0.145, 0.10 if yy else 0.145, 0.078), (xx, yy, 0.061), "wood") for yy in (-W/2+0.05, 0, W/2-0.05)]
        for yy, w in ((-W/2+0.05, 0.10), (0, 0.145), (W/2-0.05, 0.10)): b.box((L, w, 0.022), (0, yy, 0.011), "wood_light", bev)
def pallet(): b = Build("pallet", 1); f_pallet(b, bev=0.004); b.cbx(-0.6, 0.6, -0.4, 0.4, 0, 0.144, "wood"); done(b, 700, 0.10)
def pallet_stack():
    b = Build("pallet_stack", 0); r = b.rnd
    for i in range(7): f_pallet(b, 0.145*i, r.uniform(-2.5, 2.5), r.uniform(-.025, .025), r.uniform(-.025, .025))
    with b.at(0.02, -0.52, 0.0, 3, 76): f_pallet(b, 0, 0, 0, 0.42)
    b.cbx(-0.62, 0.62, -0.42, 0.42, 0, 1.015, "wood"); b.cbx(-0.6, 0.6, -0.72, -0.42, 0, 0.75, "wood"); done(b, 2100, 0.14)
def tyre_stack():
    b = Build("tyre_stack", 1); r = b.rnd; z = 0
    for i in range(5):
        x, y = r.uniform(-.05, .05), r.uniform(-.05, .05); a = r.uniform(-2, 2); q = 0.345
        with b.at(x, y, z+0.115, r.uniform(0, 90), a, r.uniform(-2, 2)): b.lathe([(0.20, -0.075), (0.225, -0.115), (0.30, -0.112), (q, -0.075), (q+0.004, 0), (q, 0.075), (0.30, 0.112), (0.225, 0.115), (0.20, 0.075), (0.215, 0.0)], (0, 0, 0), 'z', "rubber", 15, True, sm=50); [b.box((0.020, 0.052, 0.19), (q*math.cos(t), q*math.sin(t), 0), "black", 0, rot=(0, 0, math.degrees(t))) for t in [TAU*(j+.5)/10 for j in range(10)]]
        z += 0.228
    with b.at(0.56, 0.10, 0.0, 8, 0, -16): b.lathe([(0.20, -0.075), (0.225, -0.115), (0.30, -0.112), (0.345, -0.075), (0.345, 0.075), (0.30, 0.112), (0.225, 0.115), (0.20, 0.075)], (0, 0, 0.345), 'x', "rubber", 14, True, sm=50); b.lathe([(0.205, -0.08), (0.18, -0.03), (0.18, 0.04), (0.07, 0.015), (0.06, 0.05), (0, 0.05)], (0, 0, 0.345), 'x', "metal_worn", 14); b.faces([([(-0.03, 0.18*math.cos(TAU*i/14), 0.345+0.18*math.sin(TAU*i/14)) for i in range(14)], (-1, 0, 0))], "metal_dark"); [disc_x(b, 0.030, 0.10*math.cos(a), 0.345+0.10*math.sin(a), 0.016, "black", 1) for a in [TAU*i/5 for i in range(5)]]
    b.crod((0, 0, 0), (0, 0, 1.13), 0.35, "wood", 8); b.cbox((0.24, 0.62, 0.66), (0.50, 0.10, 0.33), "wood", (0, -16, 8)); done(b, 2500, 0.14)
def cable_reel():
    b = Build("cable_reel", 1); R_ = 0.62; w = 0.36; zc = R_
    for s in (-1, 1):
        n = 7
        for i in range(n):                                               # disc of planks, cut round
            x0, x1 = -R_+2*R_*i/n+0.003, -R_+2*R_*(i+1)/n-0.003; P = [(x0, -math.sqrt(max(0, R_**2-x0**2))), (x1, -math.sqrt(max(0, R_**2-x1**2)))]+[(x, math.sqrt(max(0, R_**2-x**2))) for x in (x1, (x0+x1)/2, x0)]; P.insert(1, ((x0+x1)/2, -math.sqrt(R_**2-((x0+x1)/2)**2))); b.extr([(x, zc+z) for x, z in P], 'y', s*w-0.022, s*w+0.022, "wood_light" if i % 3 else "wood", bev=0.0)
        b.lathe([(0.10, 0), (0.10, 0.03), (0.045, 0.03), (0.045, 0)], (0, s*(w+0.022)-(0.03 if s < 0 else 0), zc), 'y', "metal_worn", 14, True); b.cyl(0.044, 0.01, (0, s*(w+0.010), zc), "black", 12, 'y'); [b.cyl(0.020, 0.02, (0.33*math.cos(a), s*(w+0.026), zc+0.33*math.sin(a)), "metal", 6, 'y') for a in [TAU*(i+.5)/6 for i in range(6)]]
    k_ = 9; prof = []
    for i in range(k_): y0 = -w+0.03+(2*w-0.06)*i/k_; q = (2*w-0.06)/k_; prof += [(0.415, y0+q*0.04), (0.448, y0+q*0.28), (0.448, y0+q*0.72), (0.415, y0+q*0.96)]
    b.lathe([(0.2, -w+0.02)]+prof+[(0.2, w-0.02)], (0, 0, zc), 'y', "black", 20, sm=60); b.pipe([(0.40, -0.12, zc+0.20), (0.46, -0.10, zc-0.12), (0.52, -0.05, 0.26), (0.66, 0.05, 0.035), (0.86, 0.02, 0.03), (0.98, -0.12, 0.03)], 0.026, "black", 7); b.cyl(0.018, 0.05, (0.985, -0.125, 0.03), "copper", 6, 'x')
    for s in (-1, 1): b.extr([(s*0.12, 0), (s*0.42, 0), (s*0.42, 0.14)], 'y', -0.09, 0.09, "wood")
    b.crod((0, -w-0.02, zc), (0, w+0.02, zc), R_, "wood", 12); done(b, 2500, 0.14)

def corrug(b, L, z0, z1, mat, depth=0.036, pitch=0.30, rows=2, both=False, rust=0.05):
    """Corrugated sheet in the XZ plane facing +Y, x from -L/2 to L/2; crests at y = 0."""
    r = b.rnd; n = max(1, round(L/pitch)); q = L/n; X_ = []
    for i in range(n): x = -L/2+q*i; X_ += [(x, 0.0), (x+q*0.40, 0.0), (x+q*0.50, -depth), (x+q*0.90, -depth)]
    X_.append((L/2, 0.0)); Z_ = [z0+(z1-z0)*i/rows for i in range(rows+1)]; P = [V((x, y, z)) for x, y in X_ for z in Z_]; m = rows+1; fs, mm = [], []
    for i in range(len(X_)-1):
        for j in range(rows): fs.append(((i+1)*m+j, i*m+j, i*m+j+1, (i+1)*m+j+1)); mm.append("rust" if r.random() < rust else mat)
    b.v.add(P, fs, mm, b.M, False, 30)
    if both: b.v.add(P, [tuple(reversed(f)) for f in fs], [("metal_worn" if m_ == "rust" else mat) for m_ in mm], b.M, False, 30)
def f_container(b, mat, open_=False, rust=0.05):
    X, Y, H = 1.22, 3.03, 2.59; zf = 0.15; r = b.rnd
    for sx in (-1, 1):
        for sy in (-1, 1): b.box((0.13, 0.13, H-0.10), (sx*(X-0.065), sy*(Y-0.065), H/2), mat, 0.012); [b.box((0.17, 0.18, 0.12), (sx*(X-0.080), sy*(Y-0.085), z), "metal_dark", 0.014) for z in (0.06, H-0.06)]; [disc_x(b, sx*(X+0.0055), sy*(Y-0.085), z, 0.034, "black", sx) for z in (0.06, H-0.06)]
        b.box((0.07, 2*Y-0.3, 0.15), (sx*(X-0.04), 0, 0.105), mat, 0.008); b.box((0.07, 2*Y-0.3, 0.07), (sx*(X-0.04), 0, H-0.055), mat, 0.008)
        with b.face(sx*(X-0.012), 0, '+x' if sx > 0 else '-x'): corrug(b, 2*Y-0.26, 0.17, H-0.08, mat, both=open_, rust=rust)
        for y in (-0.55, 0.55): b.box((0.012, 0.36, 0.11), (sx*(X-0.004), y, 0.085), "black")
    with b.face(0, -Y+0.012, '-y'): corrug(b, 2*X-0.26, 0.15, H-0.08, mat, both=open_, rust=rust); [b.box((2*X-0.26, 0.09, 0.13), (0, -0.045, z), mat, 0.008) for z in (0.09, H-0.06)]
    with b.at(0, 0, H-0.035, 90, 90): corrug(b, 2*Y-0.26, -X+0.08, X-0.08, mat, 0.02, 0.36, 2, open_, rust)
    b.box((2*X-0.24, 0.10, 0.13), (0, Y-0.05, H-0.06), mat, 0.008); b.box((2*X-0.24, 0.10, 0.12), (0, Y-0.05, 0.08), mat, 0.008)
    def leaf(w):                                                         # door leaf: x 0..w from the hinge, outer face +Y at y 0
        h0, h1 = 0.17, H-0.14; b.box((w, 0.045, h1-h0), (w/2, -0.03, (h0+h1)/2), mat, 0.008)
        for i in range(3): z = h0+(h1-h0)*(i+.5)/3; b.box((w-0.20, 0.014, (h1-h0)/3-0.16), (w/2, -0.004, z), mat, 0.006)
        for x in (w*0.36, w*0.80):
            b.rod((x, 0.045, h0-0.03), (x, 0.045, h1+0.04), 0.017, "metal", 7); [b.box((0.07, 0.05, 0.05), (x, 0.028, z), "metal_worn", 0.006) for z in (h0+0.02, h0+0.75, h1-0.62, h1-0.02)]; b.beam((x, 0.066, 1.12), (x+(0.24 if x < w/2 else -0.24), 0.066, 1.09), 0.012, 0.035, "metal_worn", 0.003); b.box((0.05, 0.03, 0.07), (x+(0.24 if x < w/2 else -0.24), 0.045, 1.08), "metal_dark", 0.004)
        for i in range(4): z = h0+0.14+(h1-h0-0.28)*i/3; b.box((0.11, 0.022, 0.10), (0.04, 0.012, z), "metal_dark", 0.004); b.cyl(0.018, 0.13, (-0.012, 0.012, z), "metal_dark", 7)
        b.box((0.02, 0.05, h1-h0), (w+0.004, -0.03, (h0+h1)/2), "black")
    return X, Y, H, zf, leaf
def disc_x(b, x, y, z, r, mat, s): b.faces([([(x, y+r*0.75*math.cos(TAU*(i+.5)/8), z+r*1.25*math.sin(TAU*(i+.5)/8)) for i in range(8)], (s, 0, 0))], mat)
def container():
    b = Build("container", 1); X, Y, H, zf, leaf = f_container(b, "blue", False, 0.045); w = X-0.145
    for s in (-1, 1):
        with b.segs(0), b.mat4(T(s*(X-0.14), Y-0.012, 0) @ Matrix.Diagonal((-s, 1, 1, 1))): leaf(w)
    rect(b, 0.42, 0.78, 1.72, 1.98, Y-0.0035, "white"); rect(b, -0.80, -0.40, 1.55, 1.98, Y-0.0035, "yellow")
    with b.at(-0.60, Y-0.002, 1.765): icon(b, "up", 1.2, "black")
    b.cbx(-X, X, -Y, Y, 0, H, "metal"); done(b, 2900, 0.30)
def container_open():
    """Doors swung wide, plywood floor: enterable cover."""
    b = Build("container_open", 0); r = b.rnd; X, Y, H, zf, leaf = f_container(b, "rust", True, 0.0); w = X-0.145
    for s in (-1, 1):
        with b.segs(0), b.mat4(T(s*(X-0.03), Y+0.02, 0, -s*(112 if s > 0 else 98)) @ Matrix.Diagonal((-s, 1, 1, 1))): leaf(w); b.cbx(0, w, -0.06, 0.05, 0.17, H-0.14, "metal")
    for i in range(7): b.box((2*X-0.16, 0.835, 0.035), (0, -Y+0.50+0.845*i, zf-0.017), "wood" if i % 3 else "wood_light", 0.0)
    b.extr([(Y-0.02, 0), (Y-0.02, zf), (Y+0.02, zf), (Y+0.55, 0.0)], 'x', -0.85, 0.85, "metal_worn", "metal")
    b.cbx(-X, X, -Y, Y, 0, zf, "wood"); [b.cbx(*sorted((s*X, s*(X-0.06))), -Y, Y, zf, H, "metal") for s in (-1, 1)]; b.cbx(-X, X, -Y, -Y+0.06, zf, H, "metal"); b.cbx(-X, X, -Y, Y, H-0.07, H, "metal")
    b.seg = 0
    with b.at(0.45, -2.25, zf, 8): f_crate(b, (0.9, 0.6, 0.5), "wood_light", rope=False, planks=3); b.mark("loot", 0, 0, 0.52)
    with b.at(-0.62, -2.35, zf, -12): f_crate(b, (0.6, 0.5, 0.42), "wood", rope=False, planks=2)
    for i in range(3): b.box((0.10, 1.9-0.3*i, 0.03), (0.98-0.13*i, -0.2-0.1*i, zf+0.016), "wood_light", 0, rot=(0, 0, r.uniform(-4, 4)))
    b.mark("pos", 0, 1.8, zf, 0); b.mark("pos", 0, -1.2, zf, 0); done(b, 3600, 0.45)
def dumpster():
    b = Build("dumpster", 1); X = 0.95; m = "green"; P = [(-0.50, 0.20), (-0.58, 1.16), (0.58, 0.98), (0.46, 0.20)]; r = b.rnd
    q = [([(x*X, y, z) for y, z in P], (x, 0, 0), m) for x in (-1, 1)]+[([(x, *P[i]) for x in (-X, X)]+[(x, *P[j]) for x in (X, -X)], n, m) for i, j, n in ((0, 1, (0, -1, 0)), (2, 3, (0, 1, 0)), (3, 0, (0, 0, -1)))]; b.faces(q, m)
    I = [(-0.46, 0.24), (-0.55, 1.15), (0.55, 0.975), (0.42, 0.24)]; X2 = X-0.03; b.faces([([(x*X2, y, z) for y, z in I], (-x, 0, 0)) for x in (-1, 1)]+[([(x, *I[i]) for x in (-X2, X2)]+[(x, *I[j]) for x in (X2, -X2)], n) for i, j, n in ((0, 1, (0, 1, 0)), (2, 3, (0, -1, 0)), (3, 0, (0, 0, 1)))], "metal_dark")
    b.beam((-X-0.02, -0.58, 1.165), (X+0.02, -0.58, 1.165), 0.06, 0.05, m, 0.01); b.beam((-X-0.02, 0.59, 0.985), (X+0.02, 0.59, 0.985), 0.06, 0.05, m, 0.01); [b.beam((s*X, -0.58, 1.165), (s*X, 0.59, 0.985), 0.06, 0.05, m, 0.01) for s in (-1, 1)]
    for x in (-0.62, 0, 0.62): b.beam((x, 0.475, 0.22), (x, 0.595, 0.96), 0.07, 0.035, m, 0.008, up=(0, 1, 0)); b.beam((x, -0.515, 0.22), (x, -0.592, 1.13), 0.07, 0.035, m, 0.008, up=(0, 1, 0))
    for s in (-1, 1):
        b.box((0.05, 0.42, 0.16), (s*(X+0.02), 0, 0.72), "metal_dark", 0.01); b.box((0.052, 0.34, 0.09), (s*(X+0.024), 0, 0.72), "black"); b.beam((s*(X+0.01), -0.38, 0.30), (s*(X+0.01), 0.36, 0.30), 0.03, 0.06, m, 0.006)
        for y in (-0.34, 0.32): b.box((0.09, 0.09, 0.06), (s*0.78, y, 0.185), "metal_worn", 0.006); [b.box((0.012, 0.09, 0.12), (s*0.78+q_*0.034, y+0.01, 0.11), "metal_worn") for q_ in (-1, 1)]; b.cyl(0.08, 0.045, (s*0.78, y+0.02, 0.08), "rubber", 12, 'x', bev=0.008)
    with b.mat4(T(-X/2, -0.60, 1.20, 0, -8.7)): b.surf(lambda u, v: (-0.455+0.91*u, 1.24*v, 0.020+0.035*math.sin(math.pi*v)+0.012*math.sin(math.pi*u)), 4, 5, "polymer_black", thick=0.02); [b.box((0.05, 1.1, 0.02), (x, 0.6, 0.055), "polymer_black", 0.006) for x in (-0.25, 0.25)]; b.box((0.16, 0.05, 0.03), (0, 1.22, 0.035), "polymer_black", 0.01)
    with b.mat4(T(X/2, -0.62, 1.20, 0, -98)): b.surf(lambda u, v: (-0.455+0.91*u, -1.0*v, 0.010+0.035*math.sin(math.pi*v)), 4, 4, "polymer_black", thick=0.02)
    for x, y, z, rz, m_, sz in ((0.52, 0.10, 0.96, 20, "black", (0.55, 0.50, 0.36)), (0.20, -0.22, 0.98, 70, "black", (0.50, 0.46, 0.34)), (0.72, -0.24, 1.02, -30, "blue", (0.40, 0.38, 0.30))): pillow(b, sz, (x, y, z), m_, (r.uniform(-12, 12), r.uniform(-12, 12), rz), 9, 1.1); b.rod((x, y, z+sz[2]*0.42), (x+0.02, y+0.01, z+sz[2]*0.42+0.09), 0.018, m_, 5, r2=0.045)
    b.box((0.38, 0.26, 0.20), (0.36, 0.22, 0.98), "wood_light", 0, rot=(18, 12, 35)); b.lathe([(0.030, 0), (0.030, 0.16), (0.012, 0.21), (0.012, 0.25), (0, 0.25)], (0.70, 0.30, 0.94), 'z', "green", 8, rot=(24, 20, 0))
    b.cbx(-X, X, -0.55, 0.56, 0.16, 1.05, "metal"); done(b, 2400, 0.16)
def generator():
    b = Build("generator", 1); m = "yellow"
    for y in (-0.33, 0.33): b.box((1.75, 0.10, 0.10), (0, y, 0.07), "metal_dark", 0.012); [b.cyl(0.05, 0.02, (s*0.88, y, 0.07), "metal_dark", 8, 'x') for s in (-1, 1)]
    b.box((1.55, 0.74, 0.18), (0, 0, 0.21), "metal_dark", 0.015); b.box((1.50, 0.76, 0.66), (0, 0, 0.63), m, 0.035); b.box((1.56, 0.82, 0.05), (0, 0, 0.975), "metal_dark", 0.015); b.box((1.42, 0.70, 0.05), (0, 0, 1.02), m, 0.02)
    with b.at(0, 0.38, 0):                                                 # control side (+Y)
        b.box((0.46, 0.03, 0.42), (0.44, 0.005, 0.69), "metal_dark", 0.01); [b.cyl(0.042, 0.025, (0.32+0.12*i, 0.025, 0.80), "metal", 12, 'y', bev=0.004) for i in range(3)]; [disc(b, 0.32+0.12*i, 0.80, 0.034, 0.0385, "white", 12) for i in range(3)]; [ribbon(b, (0.32+0.12*i, 0.795), (0.335+0.12*i, 0.822-0.008*i), 0.006, 0.0392, "red") for i in range(3)]
        b.cyl(0.026, 0.03, (0.32, 0.03, 0.68), "red", 10, 'y'); b.cyl(0.020, 0.025, (0.40, 0.03, 0.68), "green", 10, 'y'); b.box((0.05, 0.03, 0.03), (0.50, 0.03, 0.68), "black", 0.006); b.cyl(0.010, 0.02, (0.58, 0.026, 0.70), "light_red", 8, 'y'); b.cyl(0.010, 0.02, (0.58, 0.026, 0.66), "light_amber", 8, 'y')
        for i in range(3): b.box((0.10, 0.035, 0.09), (0.31+0.13*i, 0.02, 0.555), "blue" if i < 2 else "red", 0.01); b.cyl(0.028, 0.02, (0.31+0.13*i, 0.04, 0.555), "black", 10, 'y')
        b.box((0.78, 0.018, 0.50), (-0.30, 0.004, 0.64), m, 0.008); [b.box((0.62, 0.022, 0.018), (-0.30, 0.016, 0.50+0.05*i), "metal_dark", 0, rot=(-25, 0, 0)) for i in range(6)]; b.box((0.10, 0.03, 0.03), (0.02, 0.022, 0.84), "metal", 0.006); [b.cyl(0.016, 0.07, (-0.695, 0.016, z), "metal_dark", 7) for z in (0.48, 0.80)]
    with b.at(0, -0.38, 0, 180): b.box((1.2, 0.018, 0.50), (0, 0.004, 0.64), m, 0.008); [b.box((1.0, 0.022, 0.018), (0, 0.016, 0.46+0.05*i), "metal_dark", 0, rot=(-25, 0, 0)) for i in range(8)]
    with b.face(-0.75, 0, '-x'): b.box((0.60, 0.03, 0.54), (0, 0.005, 0.64), "metal_dark", 0.008); [b.box((0.54, 0.02, 0.014), (0, 0.022, 0.42+0.05*i), "metal_worn") for i in range(10)]
    with b.face(0.75, 0, '+x'): b.cyl(0.10, 0.03, (0.0, 0.01, 0.62), "metal_worn", 14, 'y'); disc(b, 0, 0.62, 0.05, 0.026, "black"); b.box((0.20, 0.012, 0.16), (-0.18, 0.006, 0.82), "white"); 
    b.pipe([(-0.42, -0.12, 1.02), (-0.42, -0.12, 1.22), (-0.42, -0.16, 1.30), (-0.42, -0.30, 1.34)], 0.045, "rust", 10); b.cyl(0.075, 0.16, (-0.42, -0.12, 1.13), "metal_worn", 12, bev=0.01)
    b.cyl(0.055, 0.05, (0.28, 0.14, 1.06), "black", 12, bev=0.008); b.pipe([(-0.10, 0, 1.04), (-0.10, 0, 1.13), (0.02, 0, 1.13), (0.02, 0, 1.04)], 0.014, "metal", 7)
    b.pipe([(0.31, 0.43, 0.545), (0.33, 0.56, 0.46), (0.36, 0.66, 0.12), (0.46, 0.80, 0.022), (0.78, 0.92, 0.022), (0.98, 0.78, 0.022)], 0.016, "black", 6)
    with b.at(0, 0.8265/2+0.003-0.0, 0): b.stripes(-0.75, 0.75, 0.13, 0.20, -0.04, pitch=0.18)
    b.cbx(-0.88, 0.88, -0.41, 0.41, 0, 1.05, "metal"); done(b, 2600, 0.14)

# ---------------------------------------------------------------------------------------------- furniture
def table():
    b = Build("table", 2); f_table(b, 1.5, 0.85, 0.76, "wood_light", "wood", True, 5); b.box((0.46, 0.020, 0.085), (-0.25, 0.374, 0.665), "wood_light", 0.004); b.cyl(0.014, 0.03, (-0.25, 0.392, 0.665), "brass", 8, 'y'); done(b, 1600, 0.12)                    # drawer on the +Y side
def table_folding(): b = Build("table_folding", 2); f_table_folding(b, 1.7, 0.75, loot=True); done(b, 1500, 0.12)
def chair(): b = Build("chair", 2); f_chair(b); pillow(b, (0.37, 0.36, 0.055), (0, 0.01, 0.485), "canvas", (0, 0, 0), 12); [b.cyl(0.012, 0.012, (x, y, 0.512), "leather", 6) for x in (-0.08, 0.08) for y in (-0.07, 0.09)]; done(b, 1900, 0.08)
def bed():
    b = Build("bed", 2); f_bed(b, "wood", "red"); pillow(b, (0.24, 0.24, 0.10), (0.20, 0.18, 0.64), "yellow", (0, 0, 25), 8)
    for y in (-0.33, -0.11, 0.11, 0.33): b.box((1.24, 0.05, 0.006), (0.335, y, 0.588), "yellow", 0.0)
    done(b, 2500, 0.14)
def bunk(): b = Build("bunk", 1); f_bunk(b, "paint_dark", "white", "canvas", 2, tidy=True); done(b, 2500, 0.14)
def cabinet():
    """Kitchen dresser: cupboard below, open shelves with crockery above. Front +Y."""
    b = Build("cabinet", 1); W, D, H = 1.05, 0.46, 1.95; m = "plaster_c"; w2 = "wood_light"
    b.box((W, D, 0.74), (0, 0, 0.48), m, 0.01); b.box((W+0.05, D+0.05, 0.04), (0, 0.01, 0.87), w2, 0.012); [b.box((0.07, 0.07, 0.11), (x*(W/2-0.05), y*(D/2-0.05), 0.055), w2, 0.01, taper=(1.3, 1.3)) for x in (-1, 1) for y in (-1, 1)]
    for s in (-1, 1):
        b.box((W/2-0.05, 0.024, 0.46), (s*W/4, D/2+0.008, 0.38), m, 0.006); b.box((W/2-0.17, 0.028, 0.34), (s*W/4, D/2+0.012, 0.38), w2, 0.006); b.cyl(0.017, 0.03, (s*0.055, D/2+0.034, 0.44), "brass", 8, 'y')
        b.box((W/2-0.05, 0.024, 0.15), (s*W/4, D/2+0.008, 0.74), m, 0.006); b.cyl(0.017, 0.03, (s*W/4, D/2+0.034, 0.74), "brass", 8, 'y')
    d2 = 0.26; y0 = -D/2+d2/2; [b.box((0.028, d2, H-0.92), (s*(W/2-0.03), y0, (H+0.88)/2), m, 0.005) for s in (-1, 1)]; b.box((W-0.05, 0.02, H-0.90), (0, -D/2+0.012, (H+0.88)/2), m); b.box((W+0.04, d2+0.05, 0.05), (0, y0+0.01, H-0.02), w2, 0.014); b.extr([(-W/2+0.02, H-0.05), (W/2-0.02, H-0.05), (W/2-0.02, H-0.15), (0.25, H-0.095), (0, H-0.13), (-0.25, H-0.095), (-W/2+0.02, H-0.15)], 'y', y0+d2/2-0.02, y0+d2/2, m)
    for z in (1.22, 1.55): b.box((W-0.06, d2-0.02, 0.022), (0, y0, z), w2, 0.004); b.box((W-0.06, 0.012, 0.03), (0, y0+d2/2-0.012, z+0.04), w2)
    for i in range(4): x = -0.36+0.20*i; b.lathe([(0, 0), (0.07, 0.004), (0.088, 0.016), (0.088, 0.02), (0.05, 0.008), (0, 0.008)], (x, -D/2+0.055, 1.33), 'y', "white", 14, rot=(9, 0, 0)); disc(b, x, 1.33, 0.03, -D/2+0.069, "blue", 8)
    for i, c in enumerate(("red", "white", "green", "white")): f_mug(b, -0.33+0.21*i, y0+0.02, 1.561, c, 40*i)
    b.lathe([(0.055, 0), (0.075, 0.05), (0.07, 0.13), (0.035, 0.17), (0, 0.19)], (0.40, y0, 1.231), 'z', "blue", 12); f_cactus(b, -0.40, 0.02, 0.89); b.lathe([(0.10, 0), (0.12, 0.02), (0.12, 0.13), (0.11, 0.13), (0.10, 0.02), (0, 0.02)], (0.22, 0.05, 0.89), 'z', "metal", 14)
    b.cbx(-W/2, W/2, -D/2, D/2, 0, 0.89, "wood"); b.cbx(-W/2, W/2, -D/2, -D/2+d2, 0.89, H, "wood"); b.mark("loot", 0.0, 0.08, 0.90); done(b, 2500, 0.14)
def locker(): b = Build("locker", 1); f_locker(b, 3, "blue", ajar=1); b.box((0.30, 0.40, 0.02), (0, 0, 1.52), "metal_worn"); done(b, 1000, 0.14)
def shelf(): b = Build("shelf", 1); f_shelf(b, 1.4, 0.45, 1.95, 4, loot=True); done(b, 1900, 0.14)
def stove():
    b = Build("stove", 2); f_stove(b, 1.98); b.lathe([(0.10, -0.06), (0.10, 0.0), (0, 0.05)], (0, -0.25, 2.04), 'z', "metal_dark", 10); done(b, 1600, 0.14)
def sofa(): b = Build("sofa", 1); f_sofa(b, 1.95, "red"); pillow(b, (0.36, 0.36, 0.14), (0.62, -0.02, 0.60), "yellow", (62, 12, 14), 8); done(b, 2500, 0.16)
def desk():
    b = Build("desk", 1); f_desk(b, "wood", "wood_dark", 1.5, 0.75, loot=True, peds=(-1, 1)); f_desklamp(b, 0.56, -0.16, 0.77, 25); f_mug(b, -0.60, -0.10, 0.77, "blue", 60); b.box((0.52, 0.36, 0.006), (0, 0.12, 0.774), "polymer_green"); f_papers(b, -0.05, 0.12, 0.778, 2); b.rod((0.16, 0.10, 0.786), (0.20, 0.22, 0.786), 0.005, "yellow", 5); done(b, 2300, 0.13)
def radio_set():
    """Field radio with battery box and headset; about 0.75 m wide, fits on a table."""
    b = Build("radio_set", 2)
    with b.at(0.12, 0, 0): f_radio(b, whip=1.35)
    with b.at(-0.30, -0.01, 0): b.box((0.24, 0.24, 0.21), (0, 0, 0.105), "polymer_green", 0.016); b.box((0.20, 0.02, 0.15), (0, 0.118, 0.105), "metal_dark", 0.006); [b.cyl(0.016, 0.022, (x, 0.135, 0.075), "brass", 8, 'y') for x in (-0.05, 0.0, 0.05)]; b.cyl(0.026, 0.014, (0, 0.130, 0.14), "metal", 12, 'y'); disc(b, 0, 0.14, 0.021, 0.1378, "white", 10); [b.pipe([(sx*0.128, -0.05, 0.17), (sx*0.150, -0.045, 0.14), (sx*0.150, 0.045, 0.14), (sx*0.128, 0.05, 0.17)], 0.007, "metal_dark", 5) for sx in (-1, 1)]
    b.pipe([(-0.25, 0.146, 0.075), (-0.20, 0.20, 0.03), (-0.12, 0.20, 0.03), (-0.09, 0.15, 0.06)], 0.008, "black", 5)
    with b.at(-0.30, -0.01, 0.212, 18): b.pipe([(-0.085, 0, 0.03), (-0.078, 0.06, 0.035), (0, 0.095, 0.035), (0.078, 0.06, 0.035), (0.085, 0, 0.03)], 0.008, "metal", 6); [b.cyl(0.040, 0.03, (sx*0.085, -0.012, 0.036), "black", 12, 'x', bev=0.008) for sx in (-1, 1)]; b.pipe([(0.085, -0.03, 0.02), (0.13, -0.05, 0.0), (0.18, 0.0, -0.10), (0.2, 0.06, -0.20)], 0.005, "black", 4)
    done(b, 2300, 0.08)
def map_board():
    """Standing briefing board: big map with pins, string and a pointer."""
    b = Build("map_board", 2)
    for x in (-0.62, 0.62): b.beam((x, 0.02, 0.0), (x*0.86, -0.05, 1.92), 0.045, 0.030, "wood_light", 0.006); b.beam((x*0.92, -0.50, 0.0), (x*0.80, -0.07, 1.50), 0.035, 0.028, "wood_light", 0.005)
    b.beam((-0.57, -0.36, 0.42), (0.57, -0.36, 0.42), 0.022, 0.040, "wood_light", 0.004); b.box((1.30, 0.09, 0.022), (0, 0.045, 0.715), "wood_light", 0.005); b.box((1.32, 0.022, 1.02), (0, -0.002, 1.27), "wood", 0.006, rot=(-2.2, 0, 0))
    with b.at(0, 0.012, 1.27, 0, -2.2):
        f_mapwall(b, 1.20, 0.86, 11, "wood_light"); y = 0.030
        for a, c in (((-0.35, -0.20), (0.02, 0.12)), ((0.02, 0.12), (0.38, 0.22))): b.rod((a[0], y+0.022, a[1]), (c[0], y+0.022, c[1]), 0.0025, "red", 3)
        for x, z, m in ((-0.35, -0.20, "red"), (0.02, 0.12, "red"), (0.38, 0.22, "red"), (0.10, -0.24, "blue"), (-0.18, 0.30, "blue")): b.rod((x, y, z), (x, y+0.022, z), 0.003, "metal", 4); b.ell((0.013,)*3, (x, y+0.028, z), m, 8, 6)
        ring_ = [(0.38+0.085*math.cos(TAU*i/14), 0.22+0.070*math.sin(TAU*i/14)) for i in range(14)]; [ribbon(b, p, q, 0.012, y+0.0012+0.0002*(i % 2), "red") for i, (p, q) in enumerate(zip(ring_, ring_[1:]+ring_[:1]))]; ribbon(b, (-0.47, 0.02), (-0.37, 0.12), 0.016, y+0.001, "black"); ribbon(b, (-0.47, 0.12), (-0.37, 0.02), 0.016, y+0.0014, "black")
        b.box((0.16, 0.004, 0.20), (0.46, y+0.004, -0.27), "white", 0, rot=(0, 7, 0)); b.box((0.12, 0.004, 0.12), (-0.48, y+0.004, -0.33), "yellow", 0, rot=(0, -6, 0))
    b.rod((0.30, 0.066, 0.733), (-0.38, 0.074, 0.733), 0.007, "wood_dark", 6, r2=0.004); b.cyl(0.010, 0.05, (0.45, 0.06, 0.736), "red", 6, 'x'); b.cyl(0.010, 0.05, (0.52, 0.055, 0.736), "blue", 6, 'x')
    b.cbox((1.32, 0.06, 1.24), (0, 0.0, 1.16), "wood", (-2.2, 0, 0)); [b.cbeam((x*0.92, -0.50, 0.0), (x*0.80, -0.07, 1.50), 0.05, 0.05, "wood") for x in (-0.62, 0.62)]; b.mark("loot", 0, 0.055, 0.728); done(b, 2300, 0.12)

# ---------------------------------------------------------------------------------------------- outdoors
def campfire():
    """Stone ring, charred logs, pot on a tripod. Marker `fire` = flame base."""
    b = Build("campfire", 2); r = b.rnd
    for i in range(11): a = TAU*i/11+r.uniform(-.06, .06); cobble(b, T(0.46*math.cos(a), 0.46*math.sin(a), 0.065, math.degrees(a)+90+r.uniform(-10, 10), r.uniform(-8, 8)), r.uniform(.20, .27), r.uniform(.14, .19), r.uniform(.13, .18), r.choice(("stone", "rock", "concrete_dark")))
    b.poly([(0.42*math.cos(TAU*i/14), 0.42*math.sin(TAU*i/14), 0.02) for i in range(14)], "black"); b.ell((0.24, 0.24, 0.06), (0, 0, 0.02), "concrete_dark", 12, 6)
    for i in range(6): a = TAU*i/6+0.3; f_log2(b, (0.36*math.cos(a), 0.36*math.sin(a), 0.055), (0.05*math.cos(a+.5), 0.05*math.sin(a+.5), 0.27+0.02*(i % 2)), 0.036, "black" if i % 2 else "wood_dark", 7)
    for i in range(16): a = r.uniform(0, TAU); q = r.uniform(.02, .20); b.box((r.uniform(.03, .05),)*3, (q*math.cos(a), q*math.sin(a), 0.075+0.05*(1-q*4)), "light_amber" if i % 3 else "black", 0.0, rot=(r.uniform(0, 60), r.uniform(0, 60), r.uniform(0, 90)))
    top = V((0, 0, 1.18))
    for i in range(3): a = TAU*i/3+0.5; p = V((0.66*math.cos(a), 0.66*math.sin(a), 0.0)); b.rod(p, top+(top-p)*0.10, 0.019, "bark", 6, r2=0.014)
    b.lathe([(0.026, -0.02), (0.034, -0.02), (0.034, 0.03), (0.026, 0.03)], top, 'z', "sandbag", 8, True); b.rod(top, (0, 0, 0.72), 0.005, "metal_dark", 4); b.pipe([(-0.135, 0, 0.58), (-0.10, 0, 0.68), (0, 0, 0.72), (0.10, 0, 0.68), (0.135, 0, 0.58)], 0.006, "metal", 5); b.lathe([(0, 0.40), (0.09, 0.40), (0.135, 0.45), (0.14, 0.58), (0.15, 0.585), (0.15, 0.60), (0.13, 0.60), (0.125, 0.55), (0, 0.55)], (0, 0, 0), 'z', "metal_dark", 14, mats=["metal_dark"]*7+["orange"])
    b.crod((0, 0, 0), (0, 0, 0.16), 0.52, "stone", 10); b.mark("fire", 0, 0, 0.16, 0, "fire"); done(b, 2400, 0.10)
def f_log2(b, a, c, r0, mat, seg=7): b.rod(a, c, r0, mat, seg, r0*0.8)
def log_seat():
    b = Build("log_seat", 2); r = b.rnd; n = 12; L = 1.7; Y_ = [-1, -0.98, -0.5, 0, 0.45, 0.98, 1]
    P = lambda t, i: (lambda a, q: V((t*L/2, q*math.cos(a), 0.20+min(0.165, q*math.sin(a)))))(TAU*(i+.5)/n, 0.225*(1+0.05*math.sin(t*4+i*1.3))*(1 if abs(t) < 0.99 else 0.95))
    vs = [P(t, i) for t in Y_ for i in range(n)]; m = len(Y_); fs, mm = [], []
    for j in range(m-1):
        for i in range(n): fs.append((j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i)); mm.append("wood_light" if 1 <= i <= 4 else "bark")
    fs += [tuple(range(n-1, -1, -1)), tuple(range((m-1)*n, m*n))]; mm += ["wood_light"]*2; b.v.add(vs, fs, mm, b.M, True, 50, 0.3)
    for s in (-1, 1):
        for q, c in ((0.15, "wood"), (0.09, "wood_light"), (0.045, "wood")): b.faces([([(s*(L/2+0.0008*(3-q*10)), q*1.05*math.cos(TAU*i/12), 0.185+q*0.95*math.sin(TAU*i/12)) for i in range(12)], (s, 0, 0))], c)
    b.rod((0.42, 0.17, 0.25), (0.50, 0.33, 0.34), 0.034, "bark", 7, r2=0.026); b.ell((0.12, 0.05, 0.03), (-0.45, -0.20, 0.27), "leaf_dark", 8, 5); [b.ell((0.035, 0.035, 0.012), (-0.2+0.07*i, 0.225, 0.20+0.03*(i % 2)), "sandbag", 8, 5) for i in range(3)]
    for x in (-0.55, 0.55): b.rod((x, -0.24, 0.03), (x, 0.24, 0.03), 0.045, "bark", 7)
    b.cbx(-L/2, L/2, -0.21, 0.21, 0, 0.37, "wood"); done(b, 900, 0.10)
def wood_pile():
    b = Build("wood_pile", 1); r = b.rnd; L = 2.0; D = 0.44; z = 0.06; row = 0
    for y in (-0.15, 0.15): b.box((L+0.1, 0.07, 0.06), (0, y, 0.03), "wood_dark")
    while z < 1.02:
        x = -L/2+(0.04 if row % 2 else 0.0)
        while x < L/2-0.09:
            q = min(r.uniform(.068, .098), (L/2-x)/2); k_ = r.random(); xx = x+q; d = D+r.uniform(-.05, .05)
            if k_ < 0.55: f_log(b, (xx, -d/2, z+q*0.95), (xx, d/2, z+q*0.95), q, "bark" if r.random() < 0.85 else "bark_birch", seg=7, cls=None)
            else:                                                           # split billet
                a0 = r.uniform(0, 360)
                with b.at(xx, 0, z+q*0.95, 0, 0, a0): b.extr([(-q*0.95, -q*0.55), (q*0.95, -q*0.55), (q*0.55, q*0.35), (0, q*0.75), (-q*0.55, q*0.35)], 'y', -d/2, d/2, "wood_light" if k_ < 0.85 else "wood")
            x += 2*q
        z += 0.152; row += 1
    for s in (-1, 1): b.beam((s*(L/2+0.035), -0.12, -0.35), (s*(L/2+0.05), -0.12, 1.24), 0.06, 0.06, "wood_dark", 0.006); b.beam((s*(L/2+0.035), 0.12, -0.35), (s*(L/2+0.05), 0.12, 1.18), 0.06, 0.06, "wood_dark", 0.006)
    b.surf(lambda u, v: (-L/2-0.12+(L+0.24)*u, -0.34+0.68*v, 1.16+0.10*(1-v)-0.03*math.cos(u*TAU*9)*0.4), 18, 1, "roof_metal", both=True); [b.box((0.16, 0.12, 0.09), (x, 0.05, 1.24), "brick", 0.0, rot=(0, 0, 12*x)) for x in (-0.7, 0.55)]
    b.cbx(-L/2-0.06, L/2+0.06, -D/2, D/2, 0, 1.18, "wood"); done(b, 2500, 0.12)
def straw(b, pts, h=0.12, n=4):
    for p, d in pts:
        p, d = V(p), V(d)
        for _ in range(n): o = V((b.rnd.uniform(-1, 1), b.rnd.uniform(-1, 1), b.rnd.uniform(-1, 1))); e = (d+o*0.9).normalized()*h*b.rnd.uniform(.5, 1.2); w = e.cross(V((0.3, 0.2, 1))).normalized()*0.006; b.poly([p-w, p+w, p+e], "hay" if b.rnd.random() < .6 else "wood_light", True)
def hay_bale():
    """Round bale lying on its side, axis X."""
    b = Build("hay_bale", 2); r = b.rnd; R_ = 0.75; L = 1.24; prof = [(0, -L/2+0.05), (0.14, -L/2+0.01), (0.17, -L/2+0.04), (0.32, -L/2), (0.35, -L/2+0.035), (0.50, -L/2), (0.53, -L/2+0.035), (0.66, -L/2+0.01), (R_-0.02, -L/2+0.05), (R_, -L/2+0.13)]
    prof += [(R_+0.006*math.sin(i*2.1), -L/2+0.13+(L-0.26)*i/5) for i in range(1, 5)]+[(q, -x) for q, x in prof[::-1]]; b.lathe(prof, (0, 0, R_-0.035), 'x', "hay", 22, sm=55)
    for i in range(9): x = -0.46+0.115*i; b.lathe([(R_+0.012, x-0.005), (R_+0.012, x+0.005)], (0, 0, R_-0.035), 'x', "white", 22)
    pts = []
    for i in range(46): a = r.uniform(0, TAU); x = r.uniform(-.6, .6); pts.append(((x, R_*math.cos(a), R_-0.035+R_*math.sin(a)), (0, math.cos(a), math.sin(a))))
    for i in range(30): s = r.choice((-1, 1)); a = r.uniform(0, TAU); q = r.uniform(.05, .7); pts.append(((s*L/2*0.97, q*math.cos(a), R_-0.035+q*math.sin(a)), (s, 0, 0)))
    straw(b, pts, 0.13, 4); b.crod((-L/2, 0, R_-0.035), (L/2, 0, R_-0.035), R_, "earth", 10); done(b, 2500, 0.14)
def hay_square():
    b = Build("hay_square", 2); r = b.rnd; L, W, H = 1.0, 0.48, 0.40; n = 9
    for i in range(n): x = -L/2+L*(i+.5)/n; b.box((L/n+0.006, W*r.uniform(.96, 1.03), H*r.uniform(.96, 1.03)), (x, r.uniform(-.006, .006), H/2), "hay", 0.030, rot=(r.uniform(-1.5, 1.5), r.uniform(-2, 2), 0), seg=1)
    for y in (-0.12, 0.12): b.pipe([(-L/2-0.006, y, 0.02), (-L/2-0.006, y, H+0.006), (0, y, H+0.012), (L/2+0.006, y, H+0.006), (L/2+0.006, y, 0.02)], 0.006, "blue", 4)
    pts = [((r.uniform(-.48, .48), s*W/2, r.uniform(.04, .38)), (0, s, 0)) for s in (-1, 1) for _ in range(20)]+[((r.uniform(-.48, .48), r.uniform(-.22, .22), H), (0, 0, 1)) for _ in range(22)]+[((s*L/2, r.uniform(-.2, .2), r.uniform(.04, .36)), (s, 0, 0)) for s in (-1, 1) for _ in range(8)]; straw(b, pts, 0.09, 4); b.cbx(-L/2, L/2, -W/2, W/2, 0, H, "earth"); done(b, 1500, 0.10)
def bench():
    b = Build("bench", 2); L = 1.7
    for x in (-0.62, 0.62): b.extr([(-0.22, 0), (0.24, 0), (0.24, 0.06), (0.14, 0.12), (0.17, 0.38), (-0.12, 0.38), (-0.25, 0.86), (-0.31, 0.84), (-0.20, 0.36), (-0.12, 0.12), (-0.22, 0.06)], 'x', x-0.045, x+0.045, "concrete", bev=0.010)
    for i, y in enumerate((-0.09, 0.005, 0.10, 0.195)): b.box((L, 0.080, 0.032), (0, y, 0.398-0.006*(3-i)), "green", 0.008)
    for z in (0.56, 0.68, 0.80): b.box((L, 0.028, 0.085), (0, -0.155-(z-0.40)*0.27+0.005, z), "green", 0.008, rot=(15, 0, 0)); [b.cyl(0.012, 0.012, (x, -0.125-(z-0.40)*0.27, z), "metal", 6, 'y') for x in (-0.62, 0.62)]
    b.cbx(-L/2, L/2, -0.14, 0.24, 0.0, 0.42, "wood"); b.cbox((L, 0.05, 0.46), (0, -0.23, 0.65), "wood", (15, 0, 0)); done(b, 1500, 0.10)
def trash_bin():
    """Street urn: concrete bowl on a foot with a steel liner full of rubbish."""
    b = Build("trash_bin", 1); r = b.rnd; b.lathe([(0.17, 0), (0.18, 0.05), (0.12, 0.09), (0.12, 0.13), (0.20, 0.22), (0.255, 0.60), (0.265, 0.62), (0.265, 0.66), (0.225, 0.66), (0.215, 0.55), (0, 0.55)], (0, 0, 0), 'z', "concrete", 14, sm=34, mats=["concrete"]*8+["metal_dark"]*2); [b.beam((0.158*math.cos(a), 0.158*math.sin(a), 0.21), (0.256*math.cos(a), 0.256*math.sin(a), 0.58), 0.03, 0.018, "concrete_dark", 0.004, up=(math.cos(a), math.sin(a), 0)) for a in [TAU*(i+.5)/14 for i in range(14)]]
    for i in range(7): a = r.uniform(0, TAU); q = r.uniform(0, .13); b.ell((r.uniform(.05, .08), r.uniform(.05, .07), r.uniform(.04, .06)), (q*math.cos(a), q*math.sin(a), 0.60+r.uniform(0, .05)), r.choice(("white", "sandbag", "wood_light", "white")), 6, 4, rot=(r.uniform(0, 90), r.uniform(0, 90), 0))
    b.lathe([(0.03, 0), (0.03, 0.12), (0.012, 0.17), (0.012, 0.22), (0, 0.22)], (0.08, -0.05, 0.60), 'z', "green", 8, rot=(24, 10, 0)); b.cyl(0.033, 0.11, (-0.08, 0.06, 0.66), "red", 10, 'x'); b.lathe([(0.018, 0), (0.05, 0.004), (0.032, 0.012), (0.018, 0.012)], (0.02, 0.10, 0.66), 'z', "yellow", 8, rot=(40, 0, 0))
    b.crod((0, 0, 0), (0, 0, 0.66), 0.24, "concrete", 8); done(b, 1500, 0.10)
def concrete_pipe():
    """Drain pipe section lying along X; hollow, crawl-through cover."""
    b = Build("concrete_pipe", 1); ro, ri, L = 0.75, 0.62, 2.2; zc = ro-0.03; n = 20
    b.lathe([(ri, -L/2), (ro, -L/2), (ro, L/2-0.28), (ro+0.07, L/2-0.22), (ro+0.07, L/2), (ri+0.05, L/2), (ri+0.05, L/2-0.12), (ri, L/2-0.12)], (0, 0, zc), 'x', "concrete", n, True, sm=30); [b.lathe([(ro+0.002, x-0.012), (ro+0.006, x), (ro+0.002, x+0.012)], (0, 0, zc), 'x', "concrete_dark", n) for x in (-0.55, 0.15)]
    for i in range(12): a0, a1 = TAU*i/12, TAU*(i+1)/12; b.cextr([(ro*1.02*math.cos(a0), zc+ro*1.02*math.sin(a0)), (ro*1.02*math.cos(a1), zc+ro*1.02*math.sin(a1)), (ri*math.cos(a1), zc+ri*math.sin(a1)), (ri*math.cos(a0), zc+ri*math.sin(a0))], 'x', -L/2, L/2, "concrete")
    b.poly([(-L/2+0.02, -0.26, zc-ri*0.905), (L/2-0.14, -0.26, zc-ri*0.905), (L/2-0.14, 0.26, zc-ri*0.905), (-L/2+0.02, 0.26, zc-ri*0.905)], "dirt")
    for s in (-1, 1): [b.extr([(s*0.30, 0), (s*0.62, 0), (s*0.62, 0.17)], 'x', x-0.05, x+0.05, "wood") for x in (-0.7, 0.55)]
    grass(b, [(b.rnd.uniform(-1, 1), s*b.rnd.uniform(.5, .7), -0.02) for s in (-1, 1) for _ in range(5)], 0.25, "leaf", 4, 0.08); done(b, 900, 0.16)
def cinder_stack():
    b = Build("cinder_stack", 0); r = b.rnd; f_pallet(b, L=1.2, W=0.8); z0 = 0.145; bl, bw, bh = 0.39, 0.19, 0.19
    def block(x, y, z, rz=0, mat="concrete"):
        with b.at(x, y, z, rz):
            b.box((bl, bw, bh), (0, 0, bh/2), mat); [b.poly([(sx*0.095-0.065, -0.058, bh+0.001), (sx*0.095+0.065, -0.058, bh+0.001), (sx*0.095+0.065, 0.058, bh+0.001), (sx*0.095-0.065, 0.058, bh+0.001)], "black") for sx in (-1, 1)]
            for sx in (-1, 1): b.faces([([(sx*(bl/2+0.0008), -0.03, 0.01), (sx*(bl/2+0.0008), 0.03, 0.01), (sx*(bl/2+0.0008), 0.03, bh-0.01), (sx*(bl/2+0.0008), -0.03, bh-0.01)], (sx, 0, 0))], "concrete_dark")
    for lv in range(4):
        for i in range(3):
            for j in range(4):
                if lv == 3 and (i == 2 or j == 3 or (i == 1 and j > 1)): continue
                if 0 < lv < 3 and 0 < i < 2 and 0 < j < 3: continue
                block(-0.40+0.40*i+r.uniform(-.008, .008), -0.30+0.20*j+r.uniform(-.006, .006), z0+0.195*lv, r.uniform(-1.5, 1.5), "concrete" if r.random() < 0.8 else "concrete_dark")
    block(0.86, 0.12, 0, 28); block(0.80, -0.22, 0, -12); b.cbx(-0.6, 0.6, -0.4, 0.4, 0, z0+0.585, "concrete"); b.cbx(-0.6, 0.0, -0.4, 0.2, z0+0.585, z0+0.78, "concrete"); b.cbx(0.66, 1.05, -0.32, 0.26, 0, 0.19, "concrete"); done(b, 1600, 0.12)
def boat_row():
    """Clinker rowing boat, bow at +Y, oars shipped."""
    b = Build("boat_row", 1); L = 3.6; n = 12
    def sec(t, a):                                                        # t: -1 stern .. 1 bow; a: -1..1 across
        w = 0.66*(1-max(0, t)**2.3)*(1-0.22*max(0, -t)**2); sheer = 0.50+0.14*t*t+0.08*max(0, t); keel = 0.06+0.26*max(0, t)**3.5; q = abs(a); x = math.copysign(w*(1-(1-q)**1.9)*(0.93+0.07*q), a) if w > 0 else 0; return V((x, t*L/2+0.10*max(0, t)**2*q, keel+(sheer-keel)*q**2.1))
    A_ = [-1, -0.82, -0.62, -0.40, -0.15, 0.15, 0.40, 0.62, 0.82, 1]; T_ = [-1+2*i/n for i in range(n)]+[0.985]
    vs = [sec(t, a) for t in T_ for a in A_]; m = len(A_); outer, inner, mo, mi = [], [], [], []
    for i in range(len(T_)-1):
        for j in range(m-1): f = (i*m+j, i*m+j+1, (i+1)*m+j+1, (i+1)*m+j); outer.append(tuple(reversed(f))); inner.append(f); mo.append("white" if j in (0, 8) else "blue"); mi.append("wood_light")
    iv = [p+V((-math.copysign(0.02, p.x) if abs(p.x) > 0.03 else 0, 0, 0.018)) for p in vs]; b.v.add(vs, outer, mo, b.M, False, 28); b.v.add(iv, inner, mi, b.M, False, 28)
    st = [sec(-1, a) for a in A_]; b.faces([([p-V((0, 0.0, 0)) for p in st], (0, -1, 0)), ([p+V((0, 0.03, 0)) for p in st], (0, 1, 0))], "wood"); b.box((0.50, 0.05, 0.05), (0, -L/2+0.012, 0.635), "wood", 0.01)
    for s in (-1, 1):
        G = [sec(t, s)+V((s*0.004, 0, 0.012)) for t in T_]; [b.beam(p, q, 0.05, 0.035, "wood", up=(0, 0, 1), ext=0.004) for p, q in zip(G, G[1:])]
        with b.at(s*0.60, 0.10, 0.545): b.box((0.05, 0.16, 0.03), (0, 0, 0), "wood_dark"); [b.rod((0, q, 0.0), (0, q*1.3, 0.09), 0.010, "metal", 6) for q in (-0.035, 0.035)]
    b.rod((0, 1.72, 0.30), (0, 1.90, 0.76), 0.035, "wood", 7); b.beam((0, -L/2+0.05, 0.045), (0, 1.35, 0.075), 0.045, 0.06, "wood_dark"); b.beam((0, 1.35, 0.075), (0, 1.76, 0.30), 0.045, 0.06, "wood_dark")
    for y, w in ((-1.25, 1.05), (-0.15, 1.28), (0.85, 1.05)): b.box((w, 0.24, 0.03), (0, y, 0.40), "wood", 0.006)
    for t in (-0.72, -0.42, 0.14, 0.32, 0.62): P = [sec(t, a)+V((-math.copysign(0.03, a), 0, 0.028)) for a in (-0.98, -0.62, -0.3, 0, 0.3, 0.62, 0.98)]; [b.beam(p, q, 0.03, 0.024, "wood", up=(0, 1, 0)) for p, q in zip(P, P[1:])]
    for s in (-1, 1): b.rod((s*0.20, -1.55, 0.46), (s*0.12, 0.95, 0.45), 0.019, "wood_light", 7); b.box((0.11, 0.50, 0.018), (s*0.115, 1.18, 0.45), "red", 0.006, rot=(0, 0, s*1.8))
    f_bucket(b, 0.25, -0.75, 0.13, "red", 0); b.pipe([(0, 1.86, 0.66), (0.18, 1.95, 0.45), (0.35, 1.95, 0.10), (0.55, 2.05, 0.02), (0.5, 2.3, 0.02), (0.25, 2.25, 0.02)], 0.011, "sandbag", 5)
    b.cbx(-0.60, 0.60, -1.75, 1.0, 0.06, 0.20, "wood"); [b.cbox((0.06, 2.75, 0.40), (s*0.60, -0.40, 0.38), "wood", (0, s*14, 0)) for s in (-1, 1)]; b.cbx(-0.55, 0.55, -1.82, -1.74, 0.15, 0.64, "wood"); [b.cbeam((s*0.58, 0.95, 0.42), (s*0.05, 1.80, 0.50), 0.06, 0.40, "wood") for s in (-1, 1)]; done(b, 2500, 0.16)
def grave():
    """Village grave: headstone with an oval blob portrait, mound, flowers, low kerb. Head end at -Y."""
    b = Build("grave", 2); r = b.rnd; hb = -0.86
    for d in ('+x', '-x'):
        with b.face(0, 0, d): b.box((2.0, 0.09, 0.16), (0, 0.44, 0.04), "concrete", 0.012)
    b.box((0.97, 0.09, 0.16), (0, 0.98, 0.04), "concrete", 0.012); b.box((0.97, 0.22, 0.22), (0, hb-0.02, 0.07), "concrete_dark", 0.015)
    P = [(-0.30, 0.16), (0.30, 0.16), (0.30, 0.86)]+[(0.30*math.cos(a)*(1 if math.sin(a) < .5 else 1), 0.86+0.18*math.sin(a)) for a in [math.pi*i/8 for i in range(1, 8)]]+[(-0.30, 0.86)]; b.extr(P, 'y', hb-0.06, hb+0.04, "stone", bev=0.012); y = hb+0.0415
    disc(b, 0, 0.78, 0.115, y, "brass", 16, 1.25); disc(b, 0, 0.78, 0.100, y+0.001, "white", 16, 1.25); disc(b, 0, 0.745, 0.060, y+0.002, "leather", 12, 1.35); [disc(b, s*0.022, 0.785, 0.018, y+0.003, "white", 8) for s in (-1, 1)]; [disc(b, s*0.020, 0.783, 0.007, y+0.004, "black", 6) for s in (-1, 1)]; ribbon(b, (-0.018, 0.742), (0.018, 0.742), 0.006, y+0.003, "black")
    for i, (z, w) in enumerate(((0.52, 0.17), (0.47, 0.12), (0.40, 0.20))): rect(b, -w, w, z-0.008, z+0.008, y, "concrete_dark")                             # engraved lines, no lettering
    hf = lambda x, yy: 0.05+0.20*max(0, 1-(x/0.40)**2)*max(0, 1-((yy-0.05)/0.92)**4); xs = [-0.40+0.8*i/6 for i in range(7)]; ys = [-0.74+1.68*i/8 for i in range(9)]; turf(b, xs, ys, hf, 0.55); grass(b, [(x, yy, hf(x, yy)-0.02) for x, yy in ((r.uniform(-.34, .34), r.uniform(-.6, .85)) for _ in range(14))], 0.13, "leaf", 4, 0.06)
    for i in range(6): a = TAU*i/6; x, yy = 0.09*math.cos(a), -0.42+0.09*math.sin(a); z = hf(x, yy); b.rod((x*0.4, -0.42, z), (x*1.3, yy, z+0.17+0.02*(i % 2)), 0.004, "leaf", 4, cap=False); b.lathe([(0, 0), (0.030, 0.014), (0.024, 0.022), (0, 0.012)], (x*1.3, yy, z+0.17+0.02*(i % 2)), 'z', ("red", "yellow", "white")[i % 3], 7)
    b.lathe([(0.05, 0), (0.035, 0.05), (0.05, 0.13), (0.04, 0.13), (0, 0.10)], (0.24, -0.58, 0.05), 'z', "red", 10, mats=["red"]*3+["light_amber"]); b.cbx(-0.49, 0.49, -1.0, 1.02, -0.1, 0.12, "stone"); b.cbx(-0.30, 0.30, hb-0.06, hb+0.04, 0.12, 1.04, "stone"); done(b, 1900, 0.10)

# ---------------------------------------------------------------------------------------------- burnt-out wrecks (front +Y)
def blot(b, x, y, z, rx_, ry_, m, n=9, j=0.16, d='z', s=1):
    """Irregular flat stain; d = plane normal axis, s = side it faces."""
    r = b.rnd; w = [r.uniform(1-j, 1+j) for _ in range(n)]; w = [(w[i-1]+2*w[i]+w[(i+1) % n])/4 for i in range(n)]; P = [(rx_*q*math.cos(TAU*i/n), ry_*q*math.sin(TAU*i/n)) for i, q in enumerate(w)]
    b.faces([([(x+u, y+v, z) for u, v in P], (0, 0, s)) if d == 'z' else ([(x, y+u, z+v) for u, v in P], (s, 0, 0))], m)
def ash(b, x, y, rx_, ry_, n=24):
    r = b.rnd; blot(b, x, y, 0.006, rx_, ry_, "concrete_dark", n, 0.22); blot(b, x+0.05, y-0.08, 0.010, rx_*0.80, ry_*0.80, "black", n, 0.26)
    for i in range(9): a = r.uniform(0, TAU); q = r.uniform(1.0, 1.22); blot(b, x+rx_*q*math.cos(a), y+ry_*q*math.sin(a), 0.008, r.uniform(.06, .20), r.uniform(.06, .20), "black" if i % 2 else "concrete_dark", 6, 0.3)
def bare_rim(b, x, y, z, s, r=0.20, w=0.15, cam=0.0, tyre=None, mat="rust"):
    """Wheel on axis X at (x, y, z), s = outer side; optional remains of a melted tyre."""
    with b.at(x, y, z, 0, 0, cam):
        with b.mat4(Matrix.Diagonal((s, 1, 1, 1))): b.lathe([(r*0.86, -w*0.30), (r+0.014, -w/2), (r-0.02, -w*0.25), (r-0.02, w*0.25), (r+0.014, w/2), (r*0.80, w*0.18), (r*0.45, w*0.30), (r*0.30, w*0.16), (0, w*0.16)], (0, 0, 0), 'x', mat, 12); disc_x(b, w*0.16+0.002, 0, 0, r*0.20, "black", 1); b.faces([([(-w*0.30, r*0.86*math.cos(TAU*i/12), r*0.86*math.sin(TAU*i/12)) for i in range(12)], (-1, 0, 0))], "metal_dark")
        with b.mat4(Matrix.Diagonal((s, 1, 1, 1))): [b.faces([([(w*0.245, r*0.62*math.cos(a)+r*0.10*math.cos(TAU*j/5), r*0.62*math.sin(a)+r*0.10*math.sin(TAU*j/5)) for j in range(5)], (1, 0, 0))], "black") for a in [TAU*(i+.5)/6 for i in range(6)]]
        if tyre: b.lathe([(r+0.002, -w*0.55), (r+tyre*0.9, -w*0.52), (r+tyre*0.9, w*0.52), (r+0.002, w*0.55)], (0, 0, 0), 'x', "rubber", 12)
def side_plate(b, prof, x, t, mat, s, m_in="metal_dark"):
    """Body side: polygon (y, z) seen from outside plus a dark inner skin."""
    b.faces([([(s*x, y, z) for y, z in prof], (s, 0, 0))], mat); b.faces([([(s*(x-t), y, z) for y, z in prof], (-s, 0, 0))], m_in); n = len(prof); c = V((sum(p[0] for p in prof)/n, sum(p[1] for p in prof)/n)); q = []
    for i in range(n):
        p0, p1 = prof[i], prof[(i+1) % n]; e = V((p1[0]-p0[0], p1[1]-p0[1])); nrm = V((e.y, -e.x)); area = sum(prof[j][0]*prof[(j+1) % n][1]-prof[(j+1) % n][0]*prof[j][1] for j in range(n)); nrm = nrm if area > 0 else -nrm; q.append(([(s*x, *p0), (s*x, *p1), (s*(x-t), *p1), (s*(x-t), *p0)], (0, nrm.x, nrm.y)))
    b.faces(q, mat)
def arc(cy, cz, r, a0, a1, n): return [(cy+r*math.cos(R(a0+(a1-a0)*i/n)), cz+r*math.sin(R(a0+(a1-a0)*i/n))) for i in range(n+1)]

def wreck_car():
    """Burnt-out saloon, front +Y: no glass, bonnet up, one door on the ground, one wheel gone."""
    b = Build("wreck_car", 1); r = b.rnd; ash(b, 0, 0, 1.25, 2.45)
    with b.mat4(T(0, 0, 0, 0, 0.9, 2.2)):
        X = 0.79; rw, fw = -1.20, 1.24
        prof = [(-2.02, 0.40), (-1.66, 0.30)]+arc(rw, 0.30, 0.37, 172, 8, 6)+[(-0.80, 0.26), (0.84, 0.26)]+arc(fw, 0.30, 0.37, 172, 8, 6)+[(1.72, 0.30), (2.02, 0.38), (2.05, 0.74), (1.55, 0.84), (0.86, 0.90), (-1.42, 0.92), (-2.00, 0.88)]
        side_plate(b, prof, X, 0.05, "rust", 1); side_plate(b, prof, X, 0.05, "rust", -1)
        # door seams, handles, belt line
        for s in (-1, 1):
            for y in (0.80, -0.14, -0.88): b.beam((s*(X+0.001), y, 0.34 if y > -0.8 else 0.66), (s*(X+0.001), y-(0.02 if y > 0 else 0), 0.89), 0.012, 0.010, "black", up=(s, 0, 0))
            for y in (0.02, -0.80): b.box((0.02, 0.10, 0.025), (s*(X+0.008), y+0.06, 0.76), "metal_dark")
            b.beam((s*(X-0.01), 2.02, 0.80), (s*(X-0.01), -2.0, 0.905), 0.03, 0.02, "rust")
        # floor, sills, firewall, dash, engine block
        b.bx(-X+0.05, X-0.05, -1.95, 1.95, 0.24, 0.28, "metal_dark"); b.bx(-X+0.05, X-0.05, 0.78, 0.83, 0.28, 0.90, "rust"); b.bx(-X+0.05, X-0.05, -1.02, -0.98, 0.28, 0.88, "metal_dark"); b.box((1.42, 0.16, 0.14), (0, 0.66, 0.80), "black", 0.02); b.lathe([(0.165, -0.010), (0.185, -0.010), (0.185, 0.010), (0.165, 0.010)], (-0.36, 0.46, 0.86), 'y', "metal_dark", 12, True, rot=(-25, 0, 0)); b.rod((-0.36, 0.62, 0.80), (-0.36, 0.46, 0.86), 0.02, "metal_dark", 6)
        b.box((0.52, 0.62, 0.34), (0.03, 1.32, 0.56), "metal_dark", 0.03); b.box((0.22, 0.50, 0.12), (0.03, 1.32, 0.78), "rust", 0.02); b.cyl(0.13, 0.05, (0.03, 1.66, 0.60), "metal_worn", 10, 'y'); b.lathe([(0.06, 0.74), (0.14, 0.76), (0.14, 0.82), (0.05, 0.84), (0, 0.84)], (-0.30, 1.15, 0), 'z', "rust", 10); b.box((0.26, 0.18, 0.18), (0.56, 1.02, 0.70), "black", 0.01)
        # front and rear fascia
        b.bx(-X, X, 1.97, 2.03, 0.40, 0.76, "rust", 0.01); [b.bx(-0.40, 0.40, 2.026, 2.034, z-0.010, z+0.010, "black") for z in (0.52, 0.57, 0.62, 0.67)]
        for s in (-1, 1):
            with b.at(s*0.58, 2.033, 0.61): b.lathe([(0.095, 0), (0.105, 0.012), (0.085, 0.012), (0.07, -0.02), (0, -0.03)], (0, 0, 0), 'y', "metal_worn", 12, mats=["metal_worn"]*2+["black"]*2)
        b.beam((-0.84, 2.10, 0.40), (0.84, 2.12, 0.29), 0.06, 0.11, "metal_worn", 0.015); b.bx(-X, X, -2.03, -1.97, 0.40, 0.88, "rust", 0.01); [b.box((0.22, 0.012, 0.12), (s*0.60, -2.036, 0.70), "black", 0) for s in (-1, 1)]; b.beam((-0.84, -2.10, 0.40), (0.84, -2.10, 0.42), 0.06, 0.11, "metal_worn", 0.015); b.box((0.40, 0.010, 0.10), (0, -2.036, 0.58), "metal_worn")
        # bonnet propped open, boot lid buckled
        with b.mat4(T(0, 0.86, 0.905, 0, 38)): b.surf(lambda u, v: (-0.72+1.44*u, 1.12*v, 0.04*math.sin(math.pi*u)+0.03*math.sin(v*5+u*3)), 5, 4, "rust", thick=0.022)
        b.rod((0.55, 1.75, 0.80), (0.50, 1.52, 1.32), 0.008, "metal_dark", 5); b.surf(lambda u, v: (-0.72+1.44*u, -1.42-0.58*v, 0.915+0.05*math.sin(math.pi*u)*math.sin(math.pi*v)-0.04*v+0.05*u*v), 4, 3, "rust", thick=0.02)
        # pillars and sagging roof
        rz = lambda x, y: 1.375+0.02*(1-(x/0.6)**2)-0.10*math.exp(-((x-0.18)/0.33)**2-((y+0.32)/0.36)**2); xr = 0.60
        for s in (-1, 1):
            for (y0, z0), (y1, z1), w in (((0.84, 0.90), (0.24, 1.36), 0.05), ((-0.16, 0.90), (-0.22, 1.37), 0.055), ((-1.42, 0.92), (-0.98, 1.36), 0.085)): b.beam((s*(X-0.03), y0, z0), (s*xr, y1, z1), w, 0.05, "rust", up=(s, 0, 0))
            b.beam((s*(X-0.03), 0.84, 0.905), (s*(X-0.03), -1.42, 0.925), 0.05, 0.035, "rust"); b.beam((s*xr, 0.26, 1.365), (s*xr, -1.0, 1.365), 0.05, 0.05, "rust", 0.01)
        b.surf(lambda u, v: (-xr+2*xr*u, -1.02+1.30*v, rz(-xr+2*xr*u, -1.02+1.30*v)), 5, 5, "rust", thick=0.022)
        # seat frames and springs
        for x in (-0.36, 0.36):
            b.box((0.46, 0.44, 0.05), (x, 0.10, 0.44), "metal_dark", 0.01); [b.lathe([(0.045, 0), (0.05, 0.035)], (x-0.12+0.24*i, 0.02+0.16*j, 0.46), 'z', "rust", 6, sm=60) for i in range(2) for j in range(2)]
            P = [(x-0.21, -0.14, 0.44), (x-0.19, -0.26, 0.92), (x-0.09, -0.29, 1.02), (x+0.09, -0.29, 1.02), (x+0.19, -0.26, 0.92), (x+0.21, -0.14, 0.44)]; b.pipe(P, 0.014, "rust", 5); [b.rod((x-0.195, -0.23-0.0*z, z), (x+0.195, -0.23, z), 0.006, "metal_dark", 4, cap=False) for z in (0.60, 0.72, 0.84)]
        b.box((1.28, 0.50, 0.06), (0, -0.74, 0.44), "metal_dark", 0.01); b.pipe([(-0.62, -0.96, 0.46), (-0.60, -1.0, 0.92), (0.60, -1.0, 0.92), (0.62, -0.96, 0.46)], 0.014, "rust", 5)
    bare_rim(b, 0.74, 1.24, 0.215, 1, cam=5); bare_rim(b, -0.74, 1.24, 0.235, -1, tyre=0.05); bare_rim(b, 0.74, -1.20, 0.235, 1, tyre=0.045); b.cyl(0.13, 0.04, (-0.72, -1.20, 0.30), "metal_worn", 12, 'x'); b.box((0.20, 0.40, 0.19), (-0.55, -1.12, 0.095), "concrete")                              # wheel nicked, on a block
    with b.at(1.42, 0.25, 0.045, 14, 4, 0): b.extr([(-0.48, -0.26), (0.46, -0.26), (0.46, 0.30), (-0.44, 0.30)], 'z', -0.02, 0.02, "rust", bev=0.012); b.pipe([(-0.44, 0.30, 0), (-0.28, 0.66, 0.02), (0.44, 0.68, 0.0), (0.46, 0.30, 0)], 0.018, "rust", 5); b.extr([(-0.36, -0.16), (0.36, -0.16), (0.34, 0.20), (-0.34, 0.20)], 'z', 0.021, 0.026, "metal_dark")
    for i in range(8): b.box((r.uniform(.04, .16), r.uniform(.03, .09), 0.015), (r.uniform(-1.3, 1.3), r.uniform(-2.5, 2.5), 0.012), r.choice(("rust", "metal_dark", "black")), 0, rot=(0, 0, r.uniform(0, 180)))
    b.cbx(-0.80, 0.80, -2.05, 2.10, 0.12, 0.90, "metal")
    for s in (-1, 1): b.cbeam((s*0.74, 0.84, 0.90), (s*0.60, 0.24, 1.36), 0.07, 0.07, "metal"); b.cbeam((s*0.74, -0.16, 0.90), (s*0.60, -0.22, 1.36), 0.07, 0.07, "metal"); b.cbeam((s*0.74, -1.42, 0.90), (s*0.60, -1.0, 1.36), 0.09, 0.07, "metal")
    b.cbx(-0.62, 0.62, -1.04, 0.30, 1.30, 1.40, "metal"); done(b, 3700, 0.22)

def wreck_truck():
    """Burnt-out 6x6 cargo truck, front +Y, sagging on its rims."""
    b = Build("wreck_truck", 1); r = b.rnd; ash(b, 0, -0.2, 1.75, 3.9, 20)
    with b.mat4(T(0, 0, -0.04, 0, -0.6, 2.6)):
        for s in (-1, 1): b.beam((s*0.42, -3.35, 0.82), (s*0.42, 3.05, 0.82), 0.08, 0.18, "metal_dark", 0.01)
        for y in (-3.25, -2.2, -1.1, 0.1, 1.2): b.beam((-0.42, y, 0.80), (0.42, y, 0.80), 0.10, 0.12, "metal_dark")
        for y in (-2.45, -1.15, 2.05): b.rod((-0.92, y, 0.44), (0.92, y, 0.44), 0.065, "metal_dark", 7, cap=False); b.ell((0.20, 0.17, 0.17), (0.05, y, 0.46), "rust", 9, 6)
        for s in (-1, 1): b.beam((s*0.55, -2.85, 0.56), (s*0.55, -0.75, 0.56), 0.07, 0.07, "rust", 0.006); b.pipe([(s*0.55, 1.45, 0.72), (s*0.55, 2.05, 0.55), (s*0.55, 2.65, 0.72)], 0.035, "rust", 6)
        b.rod((0, 1.2, 0.72), (0, -1.1, 0.52), 0.045, "rust", 8); b.beam((-1.14, 3.22, 0.72), (1.14, 3.24, 0.66), 0.10, 0.22, "metal_worn", 0.02); [b.pipe([(s*0.42, 3.27, 0.74), (s*0.42, 3.38, 0.72), (s*0.42, 3.38, 0.66), (s*0.42, 3.27, 0.64)], 0.02, "metal_dark", 6) for s in (-1, 1)]
        # bonnet, radiator, wings
        side = [(1.40, 1.02), (3.02, 1.02), (3.02, 1.50), (1.40, 1.66)]
        for s in (-1, 1):
            side_plate(b, side, 0.52, 0.03, "rust", s); [b.beam((s*0.524, y, 1.14), (s*0.524, y+0.05, 1.42-0.03*i), 0.05, 0.008, "black", up=(s, 0, 0)) for i, y in enumerate((1.75, 1.90, 2.05, 2.20, 2.35))]
            A = arc(2.05, 0.46, 0.66, 200, -8, 8); P = [V((s*0.0, y, z)) for y, z in A]; b.surf(lambda u, v, A=A, s=s: (lambda i: (s*(0.50+0.62*v), A[i][0], A[i][1]+(-0.05*v if 0 < i < 8 else 0)))(round(u*8)), 8, 1, "rust", thick=0.022)
            b.lathe([(0.115, 0), (0.125, 0.015), (0.10, 0.015), (0.08, -0.05), (0, -0.06)], (s*0.80, 2.80, 0.98), 'y', "metal_worn", 12, mats=["metal_worn"]*2+["black"]*2); b.box((0.10, 0.10, 0.10), (s*0.80, 2.74, 0.90), "rust")
        b.bx(-0.52, 0.52, 2.98, 3.05, 0.90, 1.52, "rust", 0.015); [b.bx(x-0.022, x+0.022, 3.045, 3.056, 0.98, 1.42, "black") for x in [-0.40+0.10*i for i in range(9)]]; b.bx(-0.36, 0.36, 1.6, 2.8, 0.80, 1.30, "black", 0.03)
        with b.mat4(T(0, 1.40, 1.67, 0, -5.5)): b.surf(lambda u, v: (-0.54+1.08*u, 1.64*v, 0.07*math.sin(math.pi*u)-0.06*math.exp(-((u-.6)/.2)**2-((v-.5)/.25)**2)), 5, 4, "rust", thick=0.022)
        # cab: doors, back wall, roof on pillars
        lo = [(0.02, 0.92), (1.40, 0.92), (1.40, 1.66), (0.02, 1.66)]; rx_ = 0.98
        side_plate(b, lo, 1.06, 0.05, "rust", 1); [b.beam((1.062, y, 0.96), (1.062, y, 1.64), 0.014, 0.010, "black", up=(1, 0, 0)) for y in (0.10, 1.30)]; b.box((0.03, 0.12, 0.03), (1.07, 0.24, 1.52), "metal_dark"); b.beam((-1.04, 0.02, 0.94), (-1.04, 1.40, 0.94), 0.06, 0.08, "rust", 0.006); b.bx(-1.05, 1.05, 0.0, 0.05, 0.92, 1.66, "rust"); b.bx(-1.05, 1.05, 0.02, 1.40, 0.90, 0.95, "metal_dark"); b.bx(-1.05, 1.05, 1.36, 1.42, 0.92, 1.66, "rust"); b.box((1.8, 0.22, 0.20), (0, 1.25, 1.54), "black", 0.02)
        for s in (-1, 1):
            for (y0, z0), (y1, z1) in (((1.38, 1.66), (1.16, 2.30)), ((0.04, 1.66), (0.06, 2.30))): b.beam((s*1.02, y0, z0), (s*rx_, y1, z1), 0.07, 0.06, "rust", up=(s, 0, 0))
        b.beam((0, 1.38, 1.66), (0, 1.16, 2.31), 0.05, 0.05, "rust"); [b.beam((-rx_, y, 2.30), (rx_, y, 2.30), 0.07, 0.06, "rust") for y in (1.16, 0.06)]; b.bx(-1.0, -0.42, 0.01, 0.05, 1.66, 2.30, "rust"); b.bx(0.42, 1.0, 0.01, 0.05, 1.66, 2.30, "rust")
        b.surf(lambda u, v: (-1.02+2.04*u, -0.02+1.24*v, 2.33+0.05*math.sin(math.pi*u)-0.13*math.exp(-((u-.34)/.2)**2-((v-.45)/.3)**2)), 5, 4, "rust", thick=0.025)
        b.lathe([(0.21, -0.012), (0.235, -0.012), (0.235, 0.012), (0.21, 0.012)], (-0.48, 0.98, 1.66), 'z', "metal_dark", 12, True, rot=(28, 0, 0)); b.rod((-0.48, 1.18, 1.52), (-0.48, 0.98, 1.66), 0.022, "metal_dark", 6)
        for x, w in ((-0.48, 0.5), (0.40, 0.9)): b.box((w, 0.44, 0.06), (x, 0.42, 1.20), "metal_dark", 0.01); b.pipe([(x-w/2+0.02, 0.22, 1.22), (x-w/2+0.02, 0.12, 1.66), (x+w/2-0.02, 0.12, 1.66), (x+w/2-0.02, 0.22, 1.22)], 0.015, "rust", 5); [b.lathe([(0.05, 0), (0.055, 0.045)], (x-w/2+0.12+0.17*i, 0.42, 1.23), 'z', "rust", 6, sm=60) for i in range(int(w/0.17))]
        # driver's door hanging open
        with b.mat4(T(-1.06, 1.36, 0.0, -64)): b.bx(-0.02, 0.03, -1.28, 0.0, 0.96, 1.64, "rust", 0.01); b.pipe([(0, -1.26, 1.64), (0, -1.20, 2.22), (0, -0.30, 2.22), (0, -0.02, 1.66)], 0.02, "rust", 5)
        b.cyl(0.24, 0.80, (0.98, -0.42, 0.72), "rust", 12, 'y', bev=0.03); b.box((0.30, 0.55, 0.36), (-0.95, -0.45, 0.72), "metal_dark", 0.02)
        # cargo bed: steel frame, hoops, charred planks
        zb = 1.14
        for s in (-1, 1): b.beam((s*1.10, -3.40, zb), (s*1.10, -0.18, zb), 0.06, 0.10, "rust", 0.006)
        for y in (-3.38, -2.76, -2.10, -1.45, -0.80, -0.20): b.beam((-1.10, y, zb-0.03), (1.10, y, zb-0.03), 0.06, 0.08, "metal_dark")
        for i in range(9):
            x = -0.98+0.245*i; k_ = r.random(); y0, y1 = (-3.36, -0.22) if k_ < 0.45 else (-3.36, r.uniform(-2.6, -1.2)) if k_ < 0.75 else (r.uniform(-2.2, -1.2), -0.22); b.box((0.215, y1-y0, 0.03), (x, (y0+y1)/2, zb+0.045), r.choice(("wood_dark", "black", "wood_dark")), 0, rot=(r.uniform(-.5, .5), r.uniform(-2, 2), r.uniform(-.8, .8)))
        for s in (-1, 1):
            for y in (-3.34, -2.30, -1.26, -0.24): b.beam((s*1.12, y, zb), (s*1.12, y, zb+0.62), 0.05, 0.05, "rust")
            for z, y0, y1 in ((0.18, -3.38, -0.20), (0.40, -3.38, -1.3 if s > 0 else -0.2), (0.60, -2.4 if s < 0 else -3.38, -0.20 if s < 0 else -2.2)): b.box((0.03, y1-y0, 0.17), (s*1.12, (y0+y1)/2, zb+z), r.choice(("wood_dark", "black")), 0, rot=(r.uniform(-.8, .8), 0, 0))
        for y, d in ((-3.30, 0.0), (-2.28, 0.05), (-1.26, -0.22), (-0.28, 0.0)): b.pipe([(-1.12, y, zb+0.6), (-1.12, y+d*0.4, zb+1.18), (-0.80, y+d, zb+1.42+d*0.6), (0.80, y+d, zb+1.42-abs(d)*0.8), (1.12, y+d*0.5, zb+1.16), (1.12, y, zb+0.6)], 0.022, "rust", 5)
        b.surf(lambda u, v: (-1.14+1.0*u*(1-0.4*v), -3.32+1.10*v, zb+1.20+0.24*min(1, u*2.2)-0.06*math.sin(math.pi*v)+0.03*math.sin(u*9+v*7)), 4, 5, lambda u, v: None if (u > 0.7 and v > 0.5) or r.random() < .10 else "black", both=True)
    for x, y, t in ((0.98, 2.05, None), (-0.98, 2.05, 0.06), (0.98, -1.15, 0.06), (-0.98, -1.15, None), (0.98, -2.45, None), (-0.98, -2.45, 0.05)): s = 1 if x > 0 else -1; bare_rim(b, x, y, (0.30 if not t else 0.34), s, 0.29, 0.24, r.uniform(-4, 4), t)
    for i in range(12): b.box((r.uniform(.05, .3), r.uniform(.04, .12), 0.02), (r.uniform(-1.7, 1.7), r.uniform(-3.9, 3.7), 0.015), r.choice(("rust", "metal_dark", "black", "wood_dark")), 0, rot=(0, 0, r.uniform(0, 180)))
    b.cbx(-1.14, 1.14, -3.45, -0.15, 0.95, 1.80, "metal"); b.cbx(-0.55, 0.55, -3.4, 3.3, 0.30, 1.0, "metal"); b.cbx(-1.08, 1.08, 0.0, 1.42, 0.85, 1.68, "metal"); b.cbx(-0.56, 0.56, 1.40, 3.06, 0.85, 1.68, "metal"); b.cbx(-1.04, 1.04, -0.02, 1.22, 2.24, 2.40, "metal")
    for s in (-1, 1): b.cbx(*sorted((s*0.5, s*1.12)), 1.42, 2.72, 0.75, 1.12, "metal"); [b.crod((s*0.84, y, 0.32), (s*1.10, y, 0.32), 0.33, "metal", 8) for y in (2.05, -1.15, -2.45)]; b.cbeam((s*1.02, 1.38, 1.66), (s*0.98, 1.16, 2.30), 0.08, 0.08, "metal"); b.cbx(*sorted((s*0.42, s*1.02)), 0.0, 0.06, 1.66, 2.30, "metal")
    b.cbx(-1.16, 1.16, 3.14, 3.32, 0.55, 0.85, "metal"); done(b, 5200, 0.34)

# ---------------------------------------------------------------------------------------------- shooting range (targets face +Y)
def blob_outline(w, h, n=12, z0=0.0):
    """Outline of a blob soldier: round top, slightly pear-shaped body. (x, z) points, counter-clockwise."""
    R_ = w*0.44; zc = z0+h-R_; P = [(-w*0.36, z0), (w*0.36, z0), (w*0.47, z0+h*0.12), (w*0.50, z0+h*0.30), (w*0.46, z0+h*0.52)]; P += [(R_*math.cos(math.pi*i/n), zc+R_*math.sin(math.pi*i/n)) for i in range(n+1)]; return P+[(-w*0.46, z0+h*0.52), (-w*0.50, z0+h*0.30), (-w*0.47, z0+h*0.12)]
def oval(b, x, z, rx_, rz_, y, mat, n=16): flat(b, [(x+rx_*math.cos(TAU*(i+.5)/n), z+rz_*math.sin(TAU*(i+.5)/n)) for i in range(n)], y, mat)
def target_human():
    """Pop-up blob silhouette. `plate` is hinged at its bottom edge and falls backwards (towards -Y)."""
    b = Build("target_human", 1); zp = 0.17
    for x in (-0.36, 0.36): b.box((0.07, 0.95, 0.06), (x, -0.08, 0.03), "metal_worn", 0.008)
    b.box((0.79, 0.07, 0.06), (0, 0.28, 0.03), "metal_worn", 0.008); b.box((0.79, 0.07, 0.06), (0, -0.46, 0.03), "metal_worn", 0.008); [b.extr([(-0.05, 0.05), (0.05, 0.05), (0.028, zp+0.03), (-0.028, zp+0.03)], 'x', x-0.012, x+0.012, "metal_dark") for x in (-0.315, 0.315)]; b.rod((-0.34, 0, zp), (0.34, 0, zp), 0.012, "metal", 8)
    b.extr([(0.18, 0.0), (0.30, 0.0), (0.30, 0.20), (0.24, 0.24), (0.18, 0.12)], 'x', -0.40, 0.40, "metal_worn", bev=0.008); b.box((0.26, 0.20, 0.13), (0, -0.22, 0.095), "polymer_green", 0.015); b.cyl(0.012, 0.03, (0.08, -0.22, 0.17), "light_red", 8)
    [b.lathe([(0.030, 0), (0.030, 0.012), (0.018, 0.018), (0.018, 0)], (x, 0.301, 0.09), 'y', "metal_dark", 8) for x in (-0.25, 0, 0.25)]
    with b.node("plate", (0, 0, zp)):
        with b.at(0, 0, zp+0.02):
            H = 1.52; b.extr(blob_outline(0.62, H), 'y', -0.014, 0.014, "wood_light"); y = 0.0145
            flat(b, blob_outline(0.60, H-0.02, z0=0.01), y, "polymer_green")
            for i, (rx_, rz_, m) in enumerate(((0.225, 0.300, "white"), (0.165, 0.220, "polymer_green"), (0.105, 0.140, "white"), (0.050, 0.066, "red"))): oval(b, 0, 0.56, rx_, rz_, y+0.0012*(i+1), m)
            for s in (-1, 1): disc(b, s*0.105, 1.18, 0.092, y+0.0012, "white", 14); disc(b, s*0.090, 1.175, 0.036, y+0.0024, "black", 10); ribbon(b, (s*0.20, 1.335), (s*0.045, 1.275), 0.030, y+0.0024, "black")      # cross little face
            ribbon(b, (-0.055, 1.010), (0.0, 1.030), 0.016, y+0.0012, "black"); ribbon(b, (0.0, 1.030), (0.055, 1.010), 0.016, y+0.0014, "black")
            for x, z in ((0.13, 0.80), (-0.05, 0.62), (0.18, 0.44), (-0.17, 0.90), (0.03, 1.36)): disc(b, x, z, 0.013, y+0.0066, "black", 6)
            for x in (-0.17, 0.17): b.box((0.05, 0.02, 0.24), (x, -0.024, 0.10), "metal_worn", 0.004); b.box((0.06, 0.05, 0.04), (x, 0, -0.02), "metal_worn", 0.006)
            b.beam((0, -0.030, 0.06), (0, -0.030, 1.20), 0.05, 0.03, "wood"); b.beam((-0.22, -0.030, 0.72), (0.22, -0.030, 0.72), 0.03, 0.05, "wood", up=(0, 0, 1))
    b.cbx(-0.40, 0.40, -0.50, 0.32, 0, 0.06, "metal"); b.cbx(-0.40, 0.40, 0.18, 0.31, 0, 0.23, "metal"); b.cbx(-0.27, 0.27, -0.014, 0.014, zp+0.02, zp+1.50, "wood"); done(b, 1400, 0.10, required=["plate"], pivots=["plate"])
def target_steel():
    """Two steel gongs on chains under a tube frame."""
    b = Build("target_steel", 1); H = 1.75; X = 0.85
    for s in (-1, 1): b.rod((s*X, 0.42, 0), (s*(X-0.03), 0.0, H), 0.026, "metal_worn", 8); b.rod((s*X, -0.42, 0), (s*(X-0.03), 0.0, H), 0.026, "metal_worn", 8); b.rod((s*(X-0.008), -0.30, 0.52), (s*(X-0.008), 0.30, 0.52), 0.016, "metal_worn", 6); [b.box((0.10, 0.12, 0.012), (s*X, y, 0.006), "metal_dark") for y in (-0.42, 0.42)]; b.cbx(*sorted((s*(X-0.05), s*(X+0.05))), -0.40, 0.40, 0, 0.5, "metal"); b.cbx(*sorted((s*(X-0.06), s*(X+0.02))), -0.12, 0.12, 0.5, H, "metal")
    b.rod((-X-0.02, 0, H), (X+0.02, 0, H), 0.032, "metal_worn", 9, cls="metal")
    for cx, zc, q, tilt in ((-0.38, 0.95, 0.24, -4), (0.38, 1.10, 0.17, -6)):
        for s in (-1, 1):
            a = V((cx+s*q*0.62, 0, H-0.03)); c = V((cx+s*q*0.62, 0.03, zc+q*0.80)); n = max(4, round((a-c).length/0.045))
            for i in range(n): p = a.lerp(c, (i+.5)/n); b.box((0.026 if i % 2 else 0.008, 0.008 if i % 2 else 0.026, 0.050), p, "metal", 0.0)
            b.lathe([(0.030, -0.012), (0.040, -0.012), (0.040, 0.012), (0.030, 0.012)], (cx+s*q*0.62, 0, H), 'x', "metal", 8, True); b.cyl(0.013, 0.05, (cx+s*q*0.62, 0.03, zc+q*0.78), "metal", 6, 'y')
        with b.at(cx, 0.03, zc, 0, tilt):
            b.lathe([(0, -0.012), (q, -0.012), (q, 0.012), (0, 0.012)], (0, 0, 0), 'y', "metal_worn", 20, g=0.8); disc(b, 0, 0, q*0.94, 0.0125, "white", 20); disc(b, 0, 0, q*0.34, 0.0135, "red", 14)
            for i in range(9): a, d = b.rnd.uniform(0, TAU), b.rnd.uniform(.05, .85)*q; disc(b, d*math.cos(a), d*math.sin(a), b.rnd.uniform(.012, .022), 0.0145, "metal", 7); disc(b, d*math.cos(a), d*math.sin(a), 0.006, 0.0155, "metal_dark", 5)
            b.crod((0, -0.014, 0), (0, 0.014, 0), q, "metal", 10)
    done(b, 1800, 0.10)
def target_bull():
    """Bullseye board on an easel with a straw backing."""
    b = Build("target_bull", 1); zc = 1.12; q = 0.58; r = b.rnd
    with b.at(0, 0.0, zc, 0, -7):
        b.lathe([(0, -0.10), (q*0.55, -0.11), (q*0.97, -0.085), (q, -0.03), (q*0.98, 0.0), (0, 0.0)], (0, 0, 0), 'y', "hay", 24, sm=50)
        for i, (k_, m) in enumerate(((0.96, "white"), (0.80, "black"), (0.64, "blue"), (0.48, "red"), (0.32, "yellow"), (0.07, "black"))): disc(b, 0, 0, q*k_, 0.002+0.0012*i, m, 24 if k_ > .2 else 8)
        for i in range(8): a, d = r.uniform(0, TAU), q*r.uniform(.05, .8); disc(b, d*math.cos(a), d*math.sin(a), 0.011, 0.0092, "black", 6); disc(b, d*math.cos(a), d*math.sin(a), 0.006, 0.0096, "hay", 5)
        for x, z in ((-0.3, 0.44), (0.3, 0.44), (-0.3, -0.44), (0.3, -0.44)): b.cyl(0.012, 0.01, (x, 0.012, z), "metal", 6, 'y')
        b.crod((0, -0.10, 0), (0, 0.0, 0), q, "earth", 12); straw(b, [((q*math.cos(a), -0.05, q*math.sin(a)), (math.cos(a), -0.2, math.sin(a))) for a in [r.uniform(0, TAU) for _ in range(20)]], 0.07, 3)
    for s in (-1, 1): b.beam((s*0.60, 0.13, 0.0), (s*0.10, -0.15, 1.92), 0.055, 0.035, "wood_light", 0.006, cls="wood")
    b.beam((0, -0.92, 0.0), (0, -0.17, 1.86), 0.055, 0.035, "wood_light", 0.006, cls="wood"); b.beam((-0.50, 0.08, 0.50), (0.50, 0.08, 0.50), 0.13, 0.04, "wood", 0.006); b.beam((-0.26, -0.135, 1.36), (0.26, -0.135, 1.36), 0.03, 0.05, "wood", 0.004); done(b, 1500, 0.12)

# ---------------------------------------------------------------------------------------------- small stuff
def jerrycan():
    b = Build("jerrycan", 2); W, D, H = 0.34, 0.165, 0.40; m = "polymer_green"
    b.extr([(-W/2, 0), (W/2, 0), (W/2, H-0.04), (W/2-0.10, H), (-W/2, H)], 'y', -D/2, D/2, m, bev=0.022)
    for s in (-1, 1):
        with b.at(0, 0, 0, 0 if s > 0 else 180):
            y = D/2; b.box((0.235, 0.010, 0.27), (0, y, 0.19), m, 0.004); a = (0.105, 0.125)
            for u in (-1, 1): b.beam((-u*a[0], y+0.006, 0.19-a[1]), (u*a[0], y+0.006, 0.19+a[1]), 0.012, 0.030, m, 0.005, up=(1, 0, 0), seg=1)
            b.lathe([(0.022, 0), (0.036, 0.006), (0.036, 0.012), (0, 0.012)], (0, y, 0.19), 'y', m, 12)
    for y in (-0.05, 0, 0.05): b.pipe([(-0.135, y, H-0.01), (-0.125, y, H+0.045), (0.035, y, H+0.045), (0.055, y, H-0.01)], 0.0095, m, 7)
    b.rod((0.125, 0, H-0.03), (0.150, 0, H+0.035), 0.030, "metal_worn", 12); b.rod((0.149, 0, H+0.033), (0.156, 0, H+0.052), 0.034, "metal", 12); b.box((0.012, 0.018, 0.07), (0.117, 0, H+0.035), "metal", 0.003, rot=(0, 25, 0)); b.cbx(-W/2, W/2, -D/2, D/2, 0, H+0.03, "metal"); done(b, 1700, 0.05)
def toolbox():
    """Cantilever toolbox, lid ajar, a few tools."""
    b = Build("toolbox", 1); L, W, H = 0.52, 0.23, 0.19; m = "red"; b.box((L, W, H-0.02), (0, 0, (H-0.02)/2+0.01), m, 0.010); b.box((L+0.012, W+0.012, 0.014), (0, 0, 0.012), "metal_dark", 0.003); b.poly([(-L/2+0.012, -W/2+0.012, H-0.0088), (L/2-0.012, -W/2+0.012, H-0.0088), (L/2-0.012, W/2-0.012, H-0.0088), (-L/2+0.012, W/2-0.012, H-0.0088)], "metal_dark")
    for s in (-1, 1):
        with b.mat4(T(0, s*(W/2-0.002), H-0.008, 0, -s*58)): b.box((L, 0.115, 0.012), (0, -s*0.058, 0.006), m, 0.003); [b.box((L, 0.012, 0.026), (0, -s*0.112, -0.004), m, 0.003)]
        b.box((0.012, 0.05, 0.10), (s*(L/2-0.05), 0, H+0.035), "metal_worn", 0.003); b.box((0.020, 0.05, 0.05), (s*0.12, W/2+0.004, H-0.05), "metal", 0.004)
    b.rod((-L/2+0.05, 0, H+0.085), (L/2-0.05, 0, H+0.085), 0.011, "metal", 9); b.cyl(0.018, 0.18, (0, 0, H+0.085), "black", 10, 'x')
    b.beam((-0.18, 0.045, H+0.006), (0.05, 0.055, H+0.030), 0.024, 0.008, "metal", 0.002); b.lathe([(0.012, -0.005), (0.026, -0.005), (0.026, 0.005), (0.012, 0.005)], (0.06, 0.056, H+0.031), 'z', "metal", 10, True); b.rod((0.0, -0.045, H+0.010), (0.12, -0.035, H+0.022), 0.013, "yellow", 8); b.rod((0.12, -0.035, H+0.022), (0.21, -0.028, H+0.031), 0.004, "metal", 6); b.rod((-0.21, -0.05, H+0.012), (-0.05, -0.035, H+0.012), 0.012, "wood", 7); b.box((0.03, 0.09, 0.03), (-0.215, -0.05, H+0.016), "metal_dark", 0.006)
    b.cbx(-L/2, L/2, -W/2, W/2, 0, H+0.08, "metal"); done(b, 1400, 0.05)
def cone():
    b = Build("cone", 2); H = 0.72; q = lambda z: 0.150-0.128*(z/H)
    b.box((0.40, 0.40, 0.032), (0, 0, 0.016), "black", 0.012, seg=1); [b.box((0.07, 0.07, 0.018), (x*0.155, y*0.155, 0.033), "black", 0.006, seg=0) for x in (-1, 1) for y in (-1, 1)]
    zs = [0.030, 0.045, 0.25, 0.40, 0.48, 0.58, H-0.01, H]; b.lathe([(0.17, 0.030)]+[(q(z), z) for z in zs[1:-1]]+[(0.017, H), (0.010, H), (0.008, H-0.05), (0, H-0.05)], (0, 0, 0), 'z', "orange", 20, mats=["orange", "orange", "white", "orange", "white", "orange", "orange", "orange", "black", "black"], sm=50); b.crod((0, 0, 0), (0, 0, H), 0.14, "wood", 8, 0.02); b.cbx(-0.2, 0.2, -0.2, 0.2, 0, 0.035, "wood"); done(b, 700, 0.07)
def wheelbarrow():
    """Front (wheel) towards +Y."""
    b = Build("wheelbarrow", 1); r = b.rnd; m = "green"
    top = [(-0.30, -0.36), (0.30, -0.36), (0.34, 0.34), (0.20, 0.52), (-0.20, 0.52), (-0.34, 0.34)]; bot = [(-0.20, -0.24), (0.20, -0.24), (0.21, 0.18), (0.13, 0.27), (-0.13, 0.27), (-0.21, 0.18)]; zt = lambda y: 0.60+0.10*max(0, y); n = 6
    vs = [V((x, y, 0.35+0.03*(y > 0))) for x, y in bot]+[V((x, y, zt(y))) for x, y in top]; fs = [tuple(range(n))]+[(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
    b.v.add(vs, [tuple(reversed(f)) if k_ == 0 else f for k_, f in enumerate(fs)], m, b.M, False, 30); b.v.add([v+V((-math.copysign(0.012, v.x), -math.copysign(0.012, v.y), 0.010)) for v in vs], [f if k_ == 0 else tuple(reversed(f)) for k_, f in enumerate(fs)], "metal_worn", b.M, False, 30); b.pipe([vs[n+i]+V((0, 0, 0.004)) for i in range(n)], 0.011, m, 6, closed=True)
    for s in (-1, 1): b.pipe([(s*0.30, -0.98, 0.60), (s*0.29, -0.70, 0.52), (s*0.21, -0.26, 0.335), (s*0.13, 0.26, 0.30), (s*0.055, 0.66, 0.20)], 0.016, "metal_dark", 7); b.rod((s*0.304, -1.04, 0.617), (s*0.297, -0.88, 0.572), 0.021, "rubber", 8); b.pipe([(s*0.20, -0.20, 0.33), (s*0.24, -0.26, 0.012), (s*0.24, -0.12, 0.012), (s*0.185, -0.02, 0.32)], 0.013, "metal_dark", 6); b.rod((s*0.055, 0.66, 0.20), (s*0.13, 0.50, 0.60), 0.009, "metal_dark", 5)
    b.rod((-0.24, -0.19, 0.10), (0.24, -0.19, 0.10), 0.010, "metal_dark", 5); b.rod((-0.075, 0.66, 0.20), (0.075, 0.66, 0.20), 0.012, "metal", 6); f_tyre(b, 0.195, 0.085, 0.115, 'x', (0, 0.66, 0.20), 16, "red")
    turf(b, [-0.27+0.54*i/5 for i in range(6)], [-0.30+0.74*i/6 for i in range(7)], lambda x, y: 0.565+0.13*max(0, 1-(x/0.30)**2-((y-0.06)/0.46)**2)+0.03*max(0, y), 9.0); b.beam((0.10, -0.62, 0.60), (-0.08, 0.35, 0.72), 0.024, 0.024, "wood_light", 0.005); b.box((0.20, 0.26, 0.012), (-0.10, 0.46, 0.725), "metal", 0.004, rot=(-6, 4, 10))
    b.cbx(-0.32, 0.32, -0.36, 0.50, 0.33, 0.66, "metal"); b.cbx(-0.05, 0.05, 0.47, 0.86, 0, 0.40, "metal"); [b.cbx(s*0.24-0.02, s*0.24+0.02, -0.28, -0.10, 0, 0.35, "metal") for s in (-1, 1)]; done(b, 1700, 0.10)
def cardboard_box():
    b = Build("cardboard_box", 1); L, W, H = 0.52, 0.40, 0.34; m = "wood_light"; t = 0.008
    b.faces([([(s*L/2, -W/2, 0), (s*L/2, W/2, 0), (s*L/2, W/2, H), (s*L/2, -W/2, H)], (s, 0, 0)) for s in (-1, 1)]+[([(-L/2, s*W/2, 0), (L/2, s*W/2, 0), (L/2, s*W/2, H), (-L/2, s*W/2, H)], (0, s, 0)) for s in (-1, 1)]+[([(-L/2, -W/2, 0), (L/2, -W/2, 0), (L/2, W/2, 0), (-L/2, W/2, 0)], (0, 0, -1))], m); q = t
    b.faces([([(s*(L/2-q), -W/2+q, 0.01), (s*(L/2-q), W/2-q, 0.01), (s*(L/2-q), W/2-q, H), (s*(L/2-q), -W/2+q, H)], (-s, 0, 0)) for s in (-1, 1)]+[([(-L/2+q, s*(W/2-q), 0.01), (L/2-q, s*(W/2-q), 0.01), (L/2-q, s*(W/2-q), H), (-L/2+q, s*(W/2-q), H)], (0, -s, 0)) for s in (-1, 1)]+[([(-L/2+q, -W/2+q, 0.01), (L/2-q, -W/2+q, 0.01), (L/2-q, W/2-q, 0.01), (-L/2+q, W/2-q, 0.01)], (0, 0, 1))], "wood")
    for s, a, c in ((1, 128, "y"), (-1, 105, "y"), (1, 112, "x"), (-1, 140, "x")):
        rz, w, d = (0 if s > 0 else 180, L, W/2) if c == "y" else (-90*s, W, L*0.36)
        with b.at(0, 0, 0, rz):
            e = W/2 if c == "y" else L/2
            with b.mat4(T(0, e-0.004, H, 0, 90-a)): b.extr([(-w/2+0.006, 0), (w/2-0.006, 0), (w/2-0.03, d-0.01), (-w/2+0.03, d-0.01)], 'z', -0.004, 0.004, m)
    b.bx(-0.028, 0.028, W/2-0.001, W/2+0.0022, H*0.45, H, "sandbag"); b.bx(-0.028, 0.028, -W/2-0.0022, -W/2+0.001, H*0.35, H, "sandbag")
    with b.at(0.13, W/2+0.001, 0.13): icon(b, "up", 0.62, "black")
    pillow(b, (0.30, 0.20, 0.13), (-0.06, 0.03, 0.17), "red", (4, 6, 20), 8); f_duck(b, 0.13, -0.06, 0.15, 40, 1.9); f_binders(b, -0.22, -0.10, 0.02, 3, 0.26); b.cbx(-L/2, L/2, -W/2, W/2, 0, H, "wood"); done(b, 900, 0.07)
def toilet():
    b = Build("toilet", 2); f_toilet(b); b.rod((-0.26, -0.22, 0.02), (-0.26, -0.22, 0.42), 0.014, "wood_light", 6); b.lathe([(0.055, 0), (0.06, 0.05), (0.045, 0.10), (0.014, 0.12), (0, 0.12)], (-0.26, -0.22, 0.0), 'z', "red", 12); done(b, 1900, 0.09)
def sink():
    b = Build("sink", 2); f_sink(b); b.box((0.075, 0.05, 0.022), (0.165, -0.175, 0.868), "green", 0.008); done(b, 1500, 0.09)

MODELS = {n: f for n, f in list(globals().items()) if callable(f) and getattr(f, "__module__", "") == "__main__" and f.__code__.co_argcount == 0 and n not in ("main",)}
def main():
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(MODELS)
    for n in names: MODELS[n]()
if __name__ == "__main__": main()
