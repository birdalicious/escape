"""Writes the finished map into the files described in docs/TERRAIN_SPEC.md."""
import json
from common import *
from scipy import ndimage as ndi
from models import FOOT, BUILDINGS
from occupancy import _hit, BUILD, FENCE, PROP
from stamp import tri
import runways as RW

def quantise(H):
    """16 bit heights and the exact surface the game will read back."""
    lo, hi = math.floor(float(H.min()) * 4) / 4, math.ceil(float(H.max()) * 4) / 4; q = np.clip(np.round((H.astype(np.float64) - lo) / (hi - lo) * 65535), 0, 65535).astype("<u2"); return q, lo, hi, (q / 65535.0 * (hi - lo) + lo).astype(np.float64)

r2 = lambda v: round(float(v), 2)
r3 = lambda v: round(float(v), 3)
def ry(a): a = round(norm_yaw(float(a)), 1); return -180.0 if a == 180.0 else a

# ---------------------------------------------------------------- objects
def world_items(L):
    for n, u, v, a, dy in L.items: x, z = L.world(u, v); yield n, x, z, L.wyaw(a), dy

def all_items(sites, towns, R):
    """(name, x, z, yaw, dy) of everything in objects.json; dy "sea" puts the origin at sea level."""
    for s in list(sites) + [c for t in towns for c in t.sites]: yield from world_items(s["layout"])
    for t in towns:
        for n, x, z, yaw in t.items: yield n, x, z, yaw, 0.0
    for x, z, yaw in R.piers: yield "pier", x, z, yaw, "sea"

def write_objects(H, sites, towns, R, path):
    rows = [(str(n), r2(x), r3(0.0 if dy == "sea" else tri(H, r2(x), r2(z)) + dy), r2(z), ry(yaw)) for n, x, z, yaw, dy in all_items(sites, towns, R)]; types = sorted({r[0] for r in rows}); ix = {n: k for k, n in enumerate(types)}
    with open(path, "w") as f: f.write('{"types":' + json.dumps(types, separators=(",", ":")) + ',"items":[' + ",".join(json.dumps([ix[r[0]], *r[1:]], separators=(",", ":")) for r in rows) + "]}")
    return rows

def write_roads(N, path):
    e = [dict(a=int(e["a"]), b=int(e["b"]), type=e["type"], width=r2(e["width"]), pts=[[r2(x), r2(z)] for x, z in e["pts"]]) for e in N.edges]; n = [[r2(x), r2(z)] for x, z in N.nodes]
    for q in e: q["pts"][0], q["pts"][-1] = list(n[q["a"]]), list(n[q["b"]])
    with open(path, "w") as f: json.dump(dict(nodes=n, edges=e), f, separators=(",", ":"))

# ---------------------------------------------------------------- patrols
@njit(cache=True)
def _leg(H, B, head, nxt, lakes, x0, z0, x1, z1):
    """Cost of walking a straight leg: 1e6 when blocked by water, cliffs or buildings; fences are only disliked."""
    L = math.hypot(x1 - x0, z1 - z0); n = max(2, int(L / 4)); c = L; py = tri(H, x0, z0); st = L / n
    if L < 14: return 1e6
    for k in range(n + 1):
        x, z = x0 + (x1 - x0) * k / n, z0 + (z1 - z0) * k / n
        if abs(x) > HALF - 30 or abs(z) > HALF - 30: return 1e6
        y = tri(H, x, z)
        if y < .9: return 1e6
        for q in range(lakes.shape[0]):
            if math.hypot(x - lakes[q, 0], z - lakes[q, 1]) < lakes[q, 3] and y < lakes[q, 2] + .3: return 1e6
        g = math.hypot(tri(H, x + 4, z) - tri(H, x - 4, z), tri(H, x, z + 4) - tri(H, x, z - 4)) / 8
        if g > .78 or abs(y - py) > .75 * st: return 1e6
        c += st * g * 2.5; py = y
        if _hit(B, head, nxt, x, z, .35, .35, 0., .35, (1 << BUILD)) >= 0: return 1e6
        if _hit(B, head, nxt, x, z, .3, .3, 0., .2, (1 << FENCE) | (1 << PROP)) >= 0: c += 60
    return c

def _loop(H, occ, lakes, cx, cz, yaw, w, d, off, k, rng, rmin, rmax):
    """Closed walk around a rectangle, `off` metres outside its rim; each corner picked from a few candidates."""
    a0 = rng.uniform(0, 2 * math.pi); cand = []
    for q in range(k):
        row = []
        for da, dr in ((0, 0), (0, .35), (0, -.35), (.25, 0), (-.25, 0), (.25, .5), (-.25, .5), (.3, -.4), (-.3, -.4)):
            a = a0 + 2 * math.pi * (q + da) / k; c, s = math.cos(a), math.sin(a); rim = min(w / 2 / max(abs(c), 1e-6), d / 2 / max(abs(s), 1e-6), math.hypot(w, d) / 2 * .94); r = min(rmax, max(rmin, rim + off * (1 + dr))); row.append(to_world(cx, cz, yaw, c * r, s * r))
        cand.append(row)
    m = len(cand[0]); G = [np.array([[_leg(H, occ.B, occ.head, occ.nxt, lakes, *a, *b) for b in cand[(q + 1) % k]] for a in cand[q]]) for q in range(k)]; best = None
    for s in range(m):
        cost = np.full(m, 1e9); cost[s] = 0; back = []
        for q in range(k): t = cost[:, None] + G[q]; back.append(t.argmin(0)); cost = t.min(0)
        if best is None or cost[s] < best[0]:
            i = s; path = []
            for q in range(k - 1, -1, -1): i = int(back[q][i]); path.append(cand[q][i])
            best = (cost[s], path[::-1])
    return None if best[0] >= 1e6 else [[r2(x), r2(z)] for x, z in best[1]]

def clean_loop(H, lakes, loop):
    """Street patrols: leave out corners that would lead over a cliff or through water (houses are the path finder's business)."""
    LK = np.array([(l["x"], l["z"], l["y"], l["r"]) for l in lakes], float); q = [tuple(p) for p in loop]; from occupancy import NC
    no = np.full((NC, NC), -1, np.int32); e = np.full(1, -1, np.int32); B = np.zeros((1, 6))
    while len(q) >= 4:
        bad = [k for k in range(len(q)) if _leg(H, B, no, e, LK, *q[k], *q[(k + 1) % len(q)]) >= 1e6]
        if not bad: return q
        q.pop((bad[0] + 1) % len(q))
    return None

RINGS = dict(prison=(16, 75, 190), base_major=(-26, 34, 130), base_minor=(26, 120), mortar=(34, 130), comms=(36, 120), depot_ammo=(24, 110), depot_vehicle=(24, 110), roadblock=(60, 160), camp=(48, 150), radar=(24, 120), ruin=(40, 140), harbour=(30,), airstrip=(26, 130), extraction=(40,))

def patrols(H, s, occ, lakes, rng):
    """Two or three loops per site: one close to the perimeter, one or two further out (80-400 m)."""
    LK = np.array([(l["x"], l["z"], l["y"], l["r"]) for l in lakes], float); out = []
    if s["tpl"] == "harbour": jobs = [(0, 78, 150, 60, 14, 7), (-10, 130, 240, 150, 10, 8), (0, 6, 100, 40, 6, 6)]                     # the sea is behind it: walk the land side
    elif s["tpl"] == "airfield": jobs = [(0, 45, 580, 230, 12, 9), (-590, -60, 420, 190, 45, 8), (590, -60, 420, 190, 45, 8), (0, 60, 640, 250, 120, 10)]
    else: jobs = [(0, 0, s["w"], s["d"], o, None) for o in RINGS[s["tpl"]]]
    for u, v, w, d, off, k in jobs:
        c = to_world(s["x"], s["z"], s["yaw"], u, v)
        for t in range(14):
            o = off * (1 + .22 * t * (1 if t % 2 else -.6)) if off > 0 else off - t; per = 2 * (w + d) + 6 * max(o, 0); n = k or int(np.clip(round(per / 85), 5, 10)); n = max(4, n - (t > 6) - (t > 10))
            small = s["tpl"] not in ("airfield", "base_major", "harbour")                                                 # nothing closer than 80 m to the centre of the smaller sites
            q = _loop(H, occ, LK, *c, s["yaw"], w, d, o, n, rng, 81.0 if small else 18.0, 395.0)
            if q: out.append(q); break
    return out

# ---------------------------------------------------------------- locations
def slot_y(H, L, u, v, dy):
    if isinstance(dy, tuple): return tri(H, *L.world(dy[0], dy[1])) + dy[2]
    return tri(H, *L.world(u, v)) + dy

MOVED = []
def free_spot(occ, x, z, need=.4):
    """The spot itself, or the nearest one that is not inside or right against something solid."""
    m = 1 << BUILD | 1 << FENCE | 1 << PROP
    if not occ.hit(x, z, .1, .1, 0, need, m): return float(x), float(z)
    for r in np.arange(.4, 6.1, .4):
        for a in np.arange(0, 6.28, .52):
            u, v = x + r * math.cos(a), z + r * math.sin(a)
            if not occ.hit(u, v, .1, .1, 0, need, m): MOVED.append(round(float(r), 1)); return float(u), float(v)
    return float(x), float(z)

def on_road(N, x, z):
    """Road vertex nearest to a point: gates of settlements and farms lie on the graph."""
    e, v, d = N.nearest(x, z); return [r2(q) for q in N.edges[e]["pts"][v]]

def site_slots(H, L, key, occ=None):
    """Slots of one layout in world coordinates."""
    out = []; tag = dict(park="cls", static="type", guard="post", loot="type")[key]
    for u, v, dy, a, c in L.slots[key]:
        x, z = L.world(u, v); y = slot_y(H, L, u, v, dy)
        if key == "guard" and c == "ground" and occ is not None:
            p = free_spot(occ, x, z)
            if p != (x, z): x, z = p; y = tri(H, x, z)
        out.append({"x": r2(x), "y": r3(y), "z": r2(z), "yaw": ry(L.wyaw(a)), tag: c})
    return out

FARMS = ["Splodge", "Bubbling", "Turnipov", "Muckov", "Squelch", "Beetrov", "Wheezhy", "Hiccup", "Moochik", "Gruntov", "Tubbik", "Flumpik", "Porkov", "Oinkin", "Cluckov", "Mooshin", "Dribblik", "Snorkel", "Sludgik", "Wobbin", "Plonkin", "Chuffik", "Bumblin", "Grizzlov", "Dungov", "Loafin", "Puddlik", "Quackov", "Honkin", "Muddlov"]

def write_locations(H, N, sites, towns, R, occ, lakes, path):
    rng = np.random.default_rng(SEED + 1900); out = []; keys = ("park", "static", "guard", "loot")
    for k, t in enumerate(t for t in towns if t is not R):
        S = t.slots; gy = lambda x, z: r3(tri(H, x, z)); sl = dict(park=[dict(x=r2(x), y=gy(x, z), z=r2(z), yaw=ry(a), cls=c) for x, z, a, c in S["park"]], static=[], guard=[dict(x=r2(x), y=gy(x, z), z=r2(z), yaw=ry(a), post=p) for x, z, dy, a, p in S["guard"]],
                                                           patrol=[[[r2(x), r2(z)] for x, z in l] for l in (clean_loop(H, lakes, l) for l in S["patrol"]) if l], loot=[dict(x=r2(x), y=gy(x, z), z=r2(z), yaw=ry(a), type=c) for x, z, a, c in S["loot"]], spawn=[[r2(x), r2(z)] for x, z in S["spawn"]], gate=on_road(N, *S["gate"]))
        sl["spawn"] = [[r2(v) for v in free_spot(occ, *p)] for p in sl["spawn"]]
        for g in sl["guard"]:
            if g["post"] == "ground": x, z = free_spot(occ, g["x"], g["z"]); g.update(x=r2(x), z=r2(z), y=gy(r2(x), r2(z)))
        for c in t.sites:
            for q in keys: sl[q] += site_slots(H, c["layout"], q, occ)
        s = t.s; out.append(dict(id=f"town_{k}", kind="town", name=s["name"], x=r2(s["x"]), y=gy(s["x"], s["z"]), z=r2(s["z"]), yaw=0.0, radius=r2(s["radius"]), size=s["size"], slots=sl))
    for s in sites:
        L = s["layout"]; sl = {q: site_slots(H, L, q, occ) for q in keys}; sl["patrol"] = patrols(H, s, occ, lakes, rng); sl["spawn"] = [[r2(v) for v in free_spot(occ, *L.world(*q))] for q in L.slots["spawn"]]; sl["gate"] = [r2(v) for v in s["gate"]]
        if s["kind"] == "prison":
            sl["cells"] = [dict(x=r2(L.world(u, v)[0]), y=r3(slot_y(H, L, u, v, dy)), z=r2(L.world(u, v)[1]), yaw=ry(L.wyaw(a))) for u, v, dy, a in L.cells]; sl["yard"] = [r2(v) for v in L.world(*L.yard_uv)]
        if RW.has_runway(s): sl["runway"] = [[r2(x), r3(tri(H, r2(x), r2(z))), r2(z)] for x, z in RW.ends(s)]
        rad = 60.0 if s["kind"] == "extraction" else .5 * math.hypot(s["w"], s["d"]); out.append(dict(id=s["id"], kind=s["kind"], name=s["name"], x=r2(s["x"]), y=r3(tri(H, s["x"], s["z"])), z=r2(s["z"]), yaw=ry(s["yaw"]), radius=r2(rad), size=s["size"], slots=sl))
    n = 0
    for c in R.sites:                                             # lone farms: extra kind, handy for finding a car
        if c["tpl"] != "c_farm": continue
        L = c["layout"]; sl = {q: site_slots(H, L, q, occ) for q in keys}; sl.update(patrol=[], spawn=[[r2(v) for v in free_spot(occ, *L.world(*q))] for q in ((-5.0, 10.0), (3.0, -2.0))], gate=on_road(N, *L.world(0, c["d"] / 2 + 3)))
        out.append(dict(id=f"farm_{n}", kind="farm", name="Khutor " + FARMS[n % len(FARMS)], x=r2(c["x"]), y=r3(tri(H, c["x"], c["z"])), z=r2(c["z"]), yaw=ry(c["yaw"]), radius=r2(.5 * math.hypot(c["w"], c["d"])), size="", slots=sl)); n += 1
    log("spots moved clear of objects:", len(MOVED), "furthest", max(MOVED or [0])); MOVED.clear()
    with open(path, "w") as f: f.write("[\n" + ",\n".join(json.dumps(l, separators=(",", ":"), ensure_ascii=False) for l in out) + "\n]\n")
    return out

# ---------------------------------------------------------------- meta
HILLS = ["Gora Gloop", "Mount Pudding", "Big Belly Hill", "Gora Snooz", "Wartovka", "Mount Bogey", "Custard Peak", "Gora Hrumf", "Lazy Shoulder", "Old Bald One", "Mount Dollop", "Gora Plump", "Burp Ridge", "The Pimple", "Gora Yawn", "Soggy Top", "Mount Squash", "Lumpy Knees", "Gora Tubb", "Nosebleed Hill"]
LAKES = ["Lake Slurpa", "Lake Glug", "Lake Splosha"]

def hills(H, locs, count=20):
    """Named summits: the highest points of their surroundings, comms hills first."""
    k = 8; h = H.reshape(H.shape[0] // k, k, H.shape[1] // k, k).max((1, 3)); c = SIZE / h.shape[0]; top = (h == ndi.maximum_filter(h, int(760 / c) | 1)) & (h > 90); j, i = np.nonzero(top); prom = h[j, i] - ndi.minimum_filter(ndi.uniform_filter(h, 9), int(1100 / c) | 1)[j, i]; o = np.argsort(-prom); out = []
    for l in locs:
        if l["kind"] == "comms": out.append(dict(name=l["name"].replace(" Relay", ""), x=l["x"], y=l["y"], z=l["z"]))
    names = iter(HILLS)
    for q in o:
        x, z = (i[q] + .5) * c - HALF, (j[q] + .5) * c - HALF
        if len(out) >= count or max(abs(x), abs(z)) > HALF - 250: continue
        if min([math.hypot(x - a["x"], z - a["z"]) for a in out] or [1e9]) < 1050: continue
        out.append(dict(name=next(names), x=r2(x), y=r2(h[j[q], i[q]]), z=r2(z)))
    return out

def write_meta(lo, hi, lakes, species, spawn, hl, path):
    m = dict(name="gloopnarus", title="Gloopnarus", size=SIZE, height_res=4096, height_min=lo, height_max=hi, ground_res=2048, roads_res=4096, tree_cell=128.0, species=species, spawn=spawn,
             lakes=[dict(name=n, x=r2(l["x"]), z=r2(l["z"]), y=r3(l["y"]), r=r2(l["r"])) for n, l in zip(LAKES, lakes)], hills=hl, seed=SEED)
    with open(path, "w") as f: json.dump(m, f, indent=1, ensure_ascii=False)
    return m
