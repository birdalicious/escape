"""Planning rasters (15 m grid) and the choice of settlement positions."""
from common import *
from scipy import ndimage as ndi

PR = 1024; PC = SIZE / PR             # planning grid

def lake_mask(res, lakes, grow=0.0):
    from landform import lake_rho
    m = np.zeros((res, res), bool); a = axis(res); c = SIZE / res
    for l in lakes:
        R = l["r"] + grow + 2 * c; i0, i1 = np.searchsorted(a, [l["x"] - R, l["x"] + R]); j0, j1 = np.searchsorted(a, [l["z"] - R, l["z"] + R])
        for j in range(j0, j1):
            for i in range(i0, i1):
                x, z = a[i] - l["x"], a[j] - l["z"]
                if math.hypot(x, z) < lake_rho(x, z, l["R"], l["seed"]) + grow: m[j, i] = True
    return m

def planning(H, S, rd, lakes):
    k = H.shape[0] // PR; f = lambda a, op: getattr(a.reshape(PR, k, PR, k), op)((1, 3))
    h = f(H, "mean").astype(np.float32); s = f(S, "min"); lk = lake_mask(PR, lakes); water = (s <= 0) | lk
    hs = ndi.gaussian_filter(h, 1.3); gz, gx = np.gradient(hs, PC); st = np.hypot(gx, gz)
    dw = ndi.distance_transform_edt(~water).astype(np.float32) * PC
    box = lambda a, r: ndi.uniform_filter(a.astype(np.float32), max(1, int(2 * r / PC)) | 1, mode="nearest")
    land = (~water).astype(np.float32); hl = np.where(water, 0, h)
    tpi = lambda r: h - box(hl, r) / np.maximum(box(land, r), .05)
    return dict(h=h, hs=hs, st=st.astype(np.float32), gx=gx.astype(np.float32), gz=gz.astype(np.float32), water=water, dw=dw, sea=s <= 0, dsea=ndi.distance_transform_edt(s > 0).astype(np.float32) * PC,
                river=f(rd, "min"), dwr=np.minimum(ndi.distance_transform_edt(~water).astype(np.float32) * PC, f(rd, "min") + 8), t3=tpi(300), t9=tpi(900))

def boxm(a, r):
    return ndi.uniform_filter(a.astype(np.float32), max(1, int(round(2 * r / PC))) | 1, mode="nearest")

def cell(x, z):
    return min(PR - 1, max(0, int((z + HALF) / PC))), min(PR - 1, max(0, int((x + HALF) / PC)))

def pos(j, i):
    return -HALF + (i + .5) * PC, -HALF + (j + .5) * PC


# ---- settlements ----  name, wanted x, z (metres)
CITIES = [("Gloopograd", -120, 4420), ("Squishinsk", 4620, -560)]
TOWNS = [("Wobblovka", -4800, 4500), ("Plopovo", -5500, 650), ("Blobensk", -2050, 750), ("Zhelegorsk", -3000, -3550), ("Pudgorod", 2950, -2750),
         ("Bulbino", 3300, 3050), ("Splodnaya", 5450, -4500)]
VILLAGES = ["Squelchino", "Jigglovo", "Mushkovo", "Dollopka", "Puddinsk", "Goopnoye", "Wigglitsa", "Bloopsk", "Slimovets", "Tubbino", "Custardovo", "Dumplinka",
            "Squashny Bor", "Gelatinovka", "Noodlino", "Porridzhka", "Flobberovo", "Blubberkino"]
HAMLETS = ["Plip", "Malaya Gloopa", "Burpino", "Stary Splat", "Novy Splat", "Drizzlyak", "Bogushka", "Wobbly Khutor", "Splishka", "Krumblino", "Oozhets", "Lumpy Yar", "Blinny Ugol", "Quiverka", "Mumblovka", "Snoozhki"]
RADIUS = dict(city=520.0, town=270.0, village=165.0, hamlet=95.0)

def settlements(P, avoid=()):
    out = []
    X, Z = np.meshgrid(axis(PR), axis(PR)); near = np.full((PR, PR), 1e9); st = np.where(P["water"], .6, P["st"])
    flat = {k: boxm(st, r) for k, r in (("city", 380), ("town", 210), ("village", 120), ("hamlet", 75))}
    worst = {k: ndi.maximum_filter(boxm(st, 30), int(2 * r / PC) | 1) for k, r in (("village", 70), ("hamlet", 45))}
    wet = boxm(P["water"], 60); clear = np.full((PR, PR), 1e9)
    for a in avoid:
        u, v = to_local(a["x"], a["z"], a["yaw"], X, Z); clear = np.minimum(clear, np.hypot(np.maximum(np.abs(u) - a["w"] / 2, 0), np.maximum(np.abs(v) - a["d"] / 2, 0)))
    def add(name, size, j, i):
        x, z = pos(j, i); out.append(dict(name=name, size=size, x=x, z=z, radius=RADIUS[size])); np.minimum(near, np.hypot(X - x, Z - z) - RADIUS[size] * .8, out=near)
    for size, items in (("city", CITIES), ("town", TOWNS)):
        for name, x, z in items:
            d = np.hypot(X - x, Z - z); c = flat[size] * 12 + d / 500 + (P["river"] < 60) * .3 + (wet > 0) * 3; c[(d > 650) | (clear < RADIUS[size] + 80)] = 1e9
            add(name, size, *np.unravel_index(c.argmin(), c.shape))
    # villages: flat ground at the valley edges and coast, spread out
    for size, names, count, gap in (("village", VILLAGES, 16, 1500.0), ("hamlet", HAMLETS, 14, 1150.0)):
        n = 0
        while n < count:
            edge = np.minimum(np.minimum(X + HALF, HALF - X), np.minimum(Z + HALF, HALF - Z))
            c = flat[size] * (11 if size == "village" else 10) + worst[size] * 1.5 + np.abs(np.minimum(P["river"], 400) - 170) / 700 - np.minimum(near, gap * 1.9) / 1100
            c += np.where((P["dsea"] > 90) & (P["dsea"] < 380), -.45, 0) + P["h"] / (900 if size == "village" else 2500)
            c += .5 * noise_map(PR, 1300, 2, .5, 200 + n + (50 if size == "hamlet" else 0))
            c[(near < gap) | (edge < 420) | (wet > 0) | (flat[size] > .15) | (P["river"] < 45) | (clear < RADIUS[size] + 260)] = 1e9
            k = c.argmin()
            if c.flat[k] > 1e8: gap *= .93; continue
            add(names[n], size, *np.unravel_index(k, c.shape)); n += 1
    return out
