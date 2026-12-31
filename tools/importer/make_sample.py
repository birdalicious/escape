"""Writes one of OUR maps in Arma's file formats (archive, binary world, binary config), so the map importer can be tested
without a single byte of Arma's own content. Model names follow the naming scheme of the Arma 2 era.

    bpython tools/importer/make_sample.py OUT_DIR [--lzo] [--name samplemap] [--noroads] [--truth]
"""
import sys, os, json, struct, math, hashlib, ctypes, argparse
import numpy as np
from numba import njit

A = argparse.ArgumentParser(); A.add_argument("out"); A.add_argument("--lzo", action="store_true"); A.add_argument("--name", default="samplemap"); A.add_argument("--noroads", action="store_true"); A.add_argument("--nonet", action="store_true", help="road pieces, but no road net in the file"); A.add_argument("--nonames", action="store_true"); A.add_argument("--crop", default="", help="x,z,size: only a square part of the map, its middle in our metres"); A.add_argument("--scale", type=float, default=1.0, help="stretch the land and the distances"); A.add_argument("--steam", action="store_true", help="a make-believe home folder: Steam with a second library, a workshop mod in several archives, roads as a shape file"); A.add_argument("--src", default=os.path.join(os.path.dirname(__file__), "../../assets/terrain/gloopnarus")); A.add_argument("--terr", type=int, default=2048)
a = A.parse_args(); os.makedirs(a.out, exist_ok=True); rng = np.random.default_rng(5); P = lambda f: os.path.join(a.src, f)
meta = json.load(open(P("meta.json"))); SIZE = meta["size"]; HALF = SIZE / 2; VER = 25 if a.lzo else 20; a.noroads |= a.steam
CROP = [float(v) for v in a.crop.split(",")] if a.crop else [0.0, 0.0, SIZE]; NEW = CROP[2] * a.scale; OX, OZ = (HALF + CROP[0] - CROP[2] / 2) * a.scale, (HALF - CROP[1] - CROP[2] / 2) * a.scale
def tf(x, z): return x * a.scale - OX, z * a.scale - OZ                                                          # a place in the whole map's axes -> in the part that is written

# ---------------------------------------------------------------- packing
@njit(cache=True)
def _lzss(src):
    n = len(src); out = np.empty(n + n // 8 + 32, np.uint8); o = 0; head = np.full(1 << 16, -1, np.int64); prev = np.full(4096, -1, np.int64); i = 0; cs = 0
    for k in range(n): cs += src[k]
    while i < n:
        fp = o; o += 1; fl = 0
        for b in range(8):
            if i >= n: break
            best = 0; bd = 0
            if i + 2 < n:
                h = ((int(src[i]) << 8) ^ (int(src[i + 1]) << 4) ^ int(src[i + 2])) & 65535; c = head[h]; t = 32; m = min(18, n - i)
                while c >= 0 and i - c < 4096 and t > 0:
                    l = 0
                    while l < m and src[c + l] == src[i + l]: l += 1
                    if l > best: best = l; bd = i - c
                    if best == m: break
                    q = prev[c & 4095]; c = q if q < c else -1; t -= 1
            if best >= 3: out[o] = bd & 255; out[o + 1] = ((bd >> 4) & 0xf0) | (best - 3); o += 2; s = best
            else: fl |= 1 << b; out[o] = src[i]; o += 1; s = 1
            for k in range(i, i + s):
                if k + 2 < n: h = ((int(src[k]) << 8) ^ (int(src[k + 1]) << 4) ^ int(src[k + 2])) & 65535; prev[k & 4095] = head[h]; head[h] = k
            i += s
        out[fp] = fl
    for k in range(4): out[o + k] = (cs >> (8 * k)) & 255
    return out[:o + 4]

def lzss(b): return _lzss(np.frombuffer(b, np.uint8)).tobytes()

_lz = None
def lzo(b, best=False):
    global _lz
    if _lz is None: _lz = ctypes.CDLL("liblzo2.so.2")
    dst = ctypes.create_string_buffer(len(b) + len(b) // 16 + 64 + 3); n = ctypes.c_size_t(0); wrk = ctypes.create_string_buffer(14 * 16384 * 8)
    r = (_lz.lzo1x_999_compress if best else _lz.lzo1x_1_compress)(b, ctypes.c_size_t(len(b)), dst, ctypes.byref(n), wrk); assert r == 0; return dst.raw[:n.value]

_k = 0
def packed(b):
    global _k; _k += 1
    if len(b) < 1024: return b
    return lzo(b, _k % 2 == 0) if a.lzo else lzss(b)

# ---------------------------------------------------------------- small writers
z = lambda s: s.encode("utf-8") + b"\0"
i32 = lambda *v: struct.pack("<%di" % len(v), *v)
f32 = lambda *v: struct.pack("<%df" % len(v), *v)

def quad(arr, el):
    """The 4x4 tree Arma uses for its sparse grids. arr[y, x]; el = bytes per element."""
    lw, lh = {1: (1, 1), 2: (1, 0), 4: (0, 0)}[el]; H, W = arr.shape; lx, ly = int(math.ceil(math.log2(W))), int(math.ceil(math.log2(H))); L = max((lx - lw + 1) // 2, (ly - lh + 1) // 2); fmt = {1: "<B", 2: "<H", 4: "<i"}[el]
    def leaf(y, x):
        if el == 1: return struct.pack("<4B", *([int(arr[y, x])] * 4))
        if el == 2: return struct.pack("<2H", int(arr[y, x]), int(arr[y, min(x + 1, W - 1)]))
        return struct.pack("<i", int(arr[y, x]))
    def node(y, x, l):
        w, h = 1 << (lw + 2 * (l - 1)), 1 << (lh + 2 * (l - 1)); mask = 0; out = []
        for k in range(16):
            cy, cx = y + (k >> 2) * h, x + (k & 3) * w
            if cy >= H or cx >= W: out.append(b"\0\0\0\0"); continue
            s = arr[cy:cy + h, cx:cx + w]
            if l == 1 or (s == s.flat[0]).all(): out.append(leaf(cy, cx))
            else: mask |= 1 << k; out.append(node(cy, cx, l - 1))
        return struct.pack("<H", mask) + b"".join(out)
    if (arr == arr.flat[0]).all(): return b"\0" + leaf(0, 0)
    return b"\1" + node(0, 0, L)

def rap(root):
    """A config as binary: nested dicts, key "" = parent class."""
    def varint(n):
        o = b""
        while True:
            c = n & 127; n >>= 7
            if n: o += bytes([c | 128])
            else: return o + bytes([c])
    def val(v):
        if isinstance(v, str): return 0, z(v)
        if isinstance(v, float): return 1, f32(v)
        if isinstance(v, int): return 2, i32(v)
        return 3, varint(len(v)) + b"".join(bytes([val(q)[0]]) + val(q)[1] for q in v)
    out = bytearray(b"\0raP" + i32(0, 8, 0))
    def body(d):
        at = len(out); subs = []; e = [(k, v) for k, v in d.items() if k != ""]; out.extend(z(d.get("", "")) + varint(len(e)))
        for k, v in e:
            if isinstance(v, dict): out.extend(b"\0" + z(k)); subs.append((len(out), v)); out.extend(i32(0))
            elif v is None: out.extend(b"\3" + z(k))
            elif isinstance(v, (list, tuple)): out.extend(b"\2" + z(k) + val(v)[1])
            else: t, b = val(v); out.extend(b"\1" + bytes([t]) + z(k) + b)
        for p, v in subs: q = body(v); out[p:p + 4] = i32(q)
        return at
    body(root); out[12:16] = i32(len(out)); out.extend(i32(0)); return bytes(out)

def pbo(path, prefix, files):
    """files: name -> (bytes, pack?)"""
    h = z("") + struct.pack("<5I", 0x56657273, 0, 0, 0, 0) + z("prefix") + z(prefix) + z("product") + z("sample") + z(""); d = b""
    for n, (b, pk) in files.items(): c = lzss(b) if pk else b; h += z(n) + struct.pack("<5I", 0x43707273 if pk else 0, len(b), 0, 1300000000, len(c)); d += c
    h += z("") + struct.pack("<5I", 0, 0, 0, 0, 0); all_ = h + d; open(path, "wb").write(all_ + b"\0" + hashlib.sha1(all_).digest())

# ---------------------------------------------------------------- names: our model -> what a map of 2009 would call it, type on the paper map
V = lambda p, *n: [p + q for q in n]
N = {
 "tree_spruce_a": (V("ca\\plants2\\tree\\", "t_picea1s", "t_picea2s", "t_larix3s"), 0), "tree_spruce_b": (V("ca\\plants2\\tree\\", "t_picea3f"), 1), "tree_pine": (V("ca\\plants2\\tree\\", "t_pinusn1s", "t_pinusn2s", "t_pinuss2f"), 0), "tree_oak": (V("ca\\plants2\\tree\\", "t_quercus2f", "t_quercus3s"), 0),
 "tree_beech": (V("ca\\plants2\\tree\\", "t_fagus2s", "t_fagus2w", "t_acer2s", "t_carpinus2s", "t_fraxinus2s"), 0), "tree_birch": (V("ca\\plants2\\tree\\", "t_betula2w", "t_betula2s", "t_betula1f"), 0), "tree_poplar": (V("ca\\plants2\\tree\\", "t_populus3s"), 0), "tree_apple": (V("ca\\plants2\\tree\\", "t_malus1s", "t_pyrus2s"), 1), "tree_dead": (V("ca\\plants2\\tree\\", "t_stub_picea", "t_piceadead"), 1),
 "bush_a": (V("ca\\plants2\\bush\\", "b_corylus2s", "b_sambucus"), 2), "bush_b": (V("ca\\plants2\\bush\\", "b_craet1", "b_canina2s"), 2), "bush_c": (V("ca\\plants2\\bush\\", "b_salix2s", "b_betulahumilis"), 2), "reeds": (V("ca\\plants2\\clutter\\", "c_reed"), 2),
 "house_a": (V("ca\\structures\\house\\housev\\", "housev_1i1", "housev_1i4", "housev_1l2"), 4), "house_b": (V("ca\\structures\\house\\housev\\", "housev_2i", "housev_1t", "housev_2l"), 4), "house_c": (V("ca\\structures\\house\\housev2\\", "housev2_01a", "housev2_02_interier", "housev2_04"), 4), "house_d": (V("ca\\structures\\house\\houseblock\\", "houseblock_a1", "houseblock_b2", "houseblock_c3"), 4), "cottage": (V("ca\\structures\\house\\housev\\", "housev_3i1", "housev_3i4"), 4),
 "apartment": (V("ca\\buildings\\", "panelak", "panelak2", "panelak3"), 4), "shop": (V("ca\\structures\\house\\a_generalstore_01\\", "a_generalstore_01", "a_generalstore_01a"), 3), "office": (V("ca\\structures\\house\\a_office01\\", "a_office01"), 3), "church": (V("ca\\structures\\house\\church_02\\", "church_02"), 8), "garage": (V("ca\\buildings\\", "garaz"), 3), "shed": (V("ca\\structures\\shed\\shed_small\\", "shed_w02", "shed_w03", "shed_m01"), 3), "barn": (V("ca\\structures\\barn_w\\", "barn_w_01", "barn_w_02"), 3), "warehouse": (V("ca\\structures\\shed_ind\\", "shed_ind02"), 3), "factory_hall": (V("ca\\structures\\ind_sawmill\\", "ind_sawmill"), 3), "hangar": (V("ca\\buildings\\", "ss_hangar", "hangar_2"), 3), "aircraft_shelter": (V("ca\\buildings\\", "ss_hangar"), 3),
 "barracks": (V("ca\\structures\\mil\\", "mil_barracks_i", "mil_barracks_l"), 3), "hq_building": (V("ca\\structures\\mil\\", "mil_house"), 3), "control_tower": (V("ca\\structures\\mil\\", "mil_controltower"), 3), "checkpoint_booth": (V("ca\\buildings\\", "hlidac_budka"), 3), "comm_building": (V("ca\\buildings\\", "trafostanica_velka"), 3), "guard_tower": (V("ca\\misc\\", "fort_watchtower"), 15), "bunker_small": (V("ca\\misc3\\", "fortified_nest_small"), 12), "bunker_large": (V("ca\\misc3\\", "fortified_nest_big"), 12), "ammo_bunker": (V("ca\\misc3\\", "fort_artillery_nest"), 12),
 "silo": (V("ca\\structures\\ind\\", "ind_silovelke_01", "ind_silomale"), 3), "chimney": (V("ca\\structures\\ind_chimney\\", "ind_mlyn_03"), 27), "water_tower": (V("ca\\buildings\\", "watertower1"), 30), "fuel_tank": (V("ca\\structures\\ind_tank\\", "ind_tanksmall"), 3), "fuel_station": (V("ca\\structures\\ind\\", "ind_fuelstation_build_ep1", "fuelstation"), 18), "radio_mast": (V("ca\\structures\\a_tvtower\\", "a_tvtower_base"), 26), "radar": (V("ca\\misc3\\", "antenna"), 26), "castle_ruin": (V("ca\\structures\\castle\\", "a_castle_bergfrit"), 28), "ruin_house": (V("ca\\buildings\\ruins\\", "rumbl_housev_1i1", "ruin_01"), 28), "rubble_small": (V("ca\\buildings\\ruins\\", "rubble_wood_01"), 28), "rubble_large": (V("ca\\buildings\\ruins\\", "rubble_concrete_01"), 28), "bus_stop": (V("ca\\structures\\misc\\", "zastavka_jih"), 23), "well": (V("ca\\misc_well\\", "misc_wellpump"), 14), "pier": (V("ca\\structures\\nav_pier\\", "nav_pier_c"), 17),
 "fence_wood": (V("ca\\structures\\wall\\", "wall_fen1_5", "wall_woodf_5"), 20), "fence_rail": (V("ca\\structures\\wall\\", "wall_gbg_5", "plot_wood"), 20), "fence_chainlink": (V("ca\\structures\\wall\\", "wall_indfnc_3", "wall_indfnc_9"), 20), "wall_stone": (V("ca\\structures\\wall\\", "wall_vilvar1_4", "zidka_kamenna"), 21), "wall_brick": (V("ca\\structures\\wall\\", "wall_vilvar2_4", "wall_brick_01"), 21), "wall_concrete": (V("ca\\structures\\wall\\", "wall_indcnc_4", "wall_indcnc2_3"), 21), "gate_farm": (V("ca\\structures\\wall\\", "wall_gate_wood"), 20), "gate_chainlink": (V("ca\\structures\\wall\\", "wall_gate_ind2"), 20),
 "prison_wall": (V("ca\\structures\\wall\\", "wall_l1_5m_ep1"), 21), "rock_medium": (V("ca\\rocks2\\", "r2_boulder1", "r2_stone"), 11), "rock_large": (V("ca\\rocks2\\", "r2_boulder2", "r2_rock1"), 11), "rock_cliff": (V("ca\\rocks2\\", "r2_rockwall", "r2_rocktower"), 11), "power_pole": (V("ca\\misc_powerline\\", "powlines_wood1", "powlines_wood2"), 34), "pylon": (V("ca\\misc_powerline\\", "powlines_concl"), 34), "lamp_post": (V("ca\\buildings\\misc\\", "lampa_ind", "lampa_sidl"), -1),
 "hay_bale": (V("ca\\misc3\\", "misc_haybale"), -1), "hay_square": (V("ca\\buildings\\misc\\", "stoh_malej"), -1), "stump": (V("ca\\plants2\\tree\\", "t_stub_quercus"), 1), "log": (V("ca\\plants2\\misc\\", "misc_fallenspruce"), 1), "wreck_car": (V("ca\\wheeled\\", "hatchbackwreck", "skodovkawreck"), -1), "wreck_truck": (V("ca\\wheeled\\", "uralwreck"), -1), "grave": (V("ca\\structures\\misc_cemetery\\", "hrob1", "hrob2"), -1), "bench": (V("ca\\buildings\\misc\\", "lavicka_1"), -1), "barrel": (V("ca\\misc2\\", "barrel1"), -1), "road_sign": (V("ca\\signs2\\", "sign_p_blockcorners"), -1), "tent_large": (V("ca\\misc2\\", "tent2_west"), -1), "tent_small": (V("ca\\misc\\", "astan"), -1), "camo_net": (V("ca\\misc3\\", "camonet_east"), -1), "sandbag_wall": (V("ca\\misc3\\", "fort_bagfence_long"), -1), "sandbag_nest": (V("ca\\misc3\\", "fort_bagfence_round"), -1), "hbarrier_5": (V("ca\\misc3\\", "fort_bigbagfence_long", "hbarrier5"), -1), "hedgehog": (V("ca\\misc\\", "jezek_kov"), -1), "razorwire": (V("ca\\misc\\", "fort_razorwire"), -1), "helipad": (V("ca\\misc\\", "heli_h_civil"), -1), "container": (V("ca\\structures\\misc\\", "misc_cargo1a"), -1), "boat_row": (V("ca\\misc\\", "fishingboat_wreck"), -1), "wood_pile": (V("ca\\misc\\", "woodpile"), -1), "flagpole": (V("ca\\misc\\", "flagpole"), -1),
 "trash_bin": (V("ca\\misc\\", "popelnice", "garbage_can"), -1), "dumpster": (V("ca\\misc_e\\", "misc_gcontainer_big", "garbage_container"), -1), "wheelbarrow": (V("ca\\misc3\\", "kolecko"), -1), "tyre_stack": (V("ca\\misc3\\", "misc_tyreheap", "pneu"), -1), "pallet_stack": (V("ca\\misc3\\", "misc_palletsfoiled", "paleta1"), -1), "campfire": (V("ca\\misc3\\", "ohniste"), -1),
 "table": (V("ca\\misc3\\", "misc_table"), -1), "concrete_pipe": (V("ca\\misc3\\", "misc_concpipeline"), -1), "generator": (V("ca\\misc3\\", "misc_powergenerator"), -1), "cable_reel": (V("ca\\misc3\\", "misc_spool"), -1), "crate_supply": (V("ca\\misc3\\", "bedna_velka"), -1), "barrel_red": (V("ca\\misc\\", "barel3"), -1), "jersey": (V("ca\\misc3\\", "cncblock_stripes"), -1), "cone": (V("ca\\misc\\", "roadcone"), -1),
}
DIM = json.load(open(os.path.join(os.path.dirname(__file__), "../../src/importer/model_sizes.json")))      # type -> width, depth, height, centre x, centre z

# ---------------------------------------------------------------- collect objects in Arma's axes (x east, y up, z NORTH, corner origin)
H = np.fromfile(P("height.bin"), "<u2").reshape(meta["height_res"], -1).astype(np.float64) / 65535 * (meta["height_max"] - meta["height_min"]) + meta["height_min"]
T = a.terr; step = CROP[2] / T; n0 = H.shape[0]
from scipy.ndimage import map_coordinates
g = np.arange(T) * step; col = (g + OX / a.scale) / SIZE * n0 - .5; row = (SIZE - g - OZ / a.scale) / SIZE * n0 - .5                                # sample i sits on the corner i * step, row 0 = south
E = map_coordinates(H, np.meshgrid(row, col, indexing="ij"), order=1, mode="nearest").astype(np.float32)

idx = np.fromfile(P("trees_index.bin"), "<i4").reshape(-1, 5); dat = np.fromfile(P("trees.bin"), "<f4").reshape(-1, 12); cell = meta["tree_cell"]; sp = meta["species"]
models = []; mid = {}
def model(p):
    p += ".p3d"
    if p not in mid: mid[p] = len(models); models.append(p)
    return mid[p]
rec = []; kinds = []; quads = []                                                                                 # model, x, y, z, yaw(deg, our sign), scale
for cx, cz, s, f, n in idx:
    t = dat[f:f + n]; x = t[:, 3] - HALF + (cx + .5) * cell; zz = t[:, 11] - HALF + (cz + .5) * cell; y = t[:, 7]; sc = np.sqrt(t[:, 0] ** 2 + t[:, 4] ** 2 + t[:, 8] ** 2); yaw = np.degrees(np.arctan2(t[:, 2], t[:, 0])); ps, mt = N[sp[s]]; m = np.array([model(p) for p in ps])[rng.integers(0, len(ps), n)]
    rec.append(np.column_stack([m, x + HALF, y, HALF - zz, yaw, sc])); kinds.append(np.full(n, mt)); quads.append(np.zeros((n, 8), np.float32))
O = json.load(open(P("objects.json"))); left = {}; r2 = []; k2 = []; q2 = []
for ti, x, y, zz, yaw in O["items"]:
    t = O["types"][ti]
    if t not in N: left[t] = left.get(t, 0) + 1; continue
    ps, mt = N[t]; p = ps[int(rng.integers(0, len(ps)))]; r2.append((model(p), x + HALF, y, HALF - zz, yaw, 1.0)); k2.append(mt)
    w, d, h, ox, oz = DIM[t]; c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)); q = []
    for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)): u += ox; v += oz; q += [x + u * c + v * s + HALF, HALF - (zz - u * s + v * c)]
    q2.append(q)
# things our own map paints or fills in, and Arma places as objects: the big runway (two rows of slabs) and the ponds
for l in [l for l in json.load(open(P("locations.json"))) if "runway" in l["slots"]][:1]:
    p0, p1 = [np.array([q[0], q[2]]) for q in l["slots"]["runway"]]; D = float(np.hypot(*(p1 - p0))); d = (p1 - p0) / D
    for v in np.arange(20, D, 40.0):
        for o_ in (-11.0, 11.0): c_ = p0 + d * v + np.array([-d[1], d[0]]) * o_; r2.append((model("ca\\roads2\\runway_main_40"), c_[0] + HALF, l["y"], HALF - c_[1], math.degrees(math.atan2(-d[0], -d[1])), 1.0)); k2.append(-1); q2.append([0] * 8)
for l in meta.get("lakes", []): r2.append((model("ca\\structures\\pond\\pond_big_01"), l["x"] + HALF, l["y"], HALF - l["z"], 0.0, 1.0)); k2.append(-1); q2.append([0] * 8)
rec.append(np.array(r2)); kinds.append(np.array(k2)); quads.append(np.array(q2, np.float32)); print("not written (no name):", left)

# roads: pieces of up to 25 m with their ends, a junction piece where three or more meet
R = json.load(open(P("roads.json"))); links = []; r3 = []; k3 = []; q3 = []
if not a.noroads:
    use = {"main": ("asf1", 32), "side": ("asf2", 24), "track": ("ces1", 31)}; deg = [[] for _ in R["nodes"]]; ends = {}
    hy = lambda x, zz: float(map_coordinates(H, [[(zz + HALF) / SIZE * n0 - .5], [(x + HALF) / SIZE * n0 - .5]], order=1, mode="nearest")[0])
    for ei, e in enumerate(R["edges"]): deg[e["a"]].append((ei, 0)); deg[e["b"]].append((ei, 1))
    def put(nm, mt, w, pts):
        m = model("ca\\roads2\\" + nm); a0, b0 = np.array(pts[0]), np.array(pts[-1]); c = (a0 + b0) / 2; d = b0 - a0; L = float(np.hypot(*d)); d = d / max(L, 1e-6); s = np.array([-d[1], d[0]]) * w / 2; r3.append((m, c[0] + HALF, hy(*c), HALF - c[1], math.degrees(math.atan2(-d[0], -d[1])), 1.0)); k3.append(mt); q3.append([v for k in (a0 - s, a0 + s, b0 + s, b0 - s) for v in (k[0] + HALF, HALF - k[1])]); links.append((len(r3) - 1, m, [(q[0] + HALF, hy(*q), HALF - q[1]) for q in pts]))
    cut = {}
    for ni, l in enumerate(deg):
        if len(l) < 3: continue
        arms = []
        for ei, side in l:
            p = np.array(R["edges"][ei]["pts"], float); p = p[::-1] if side else p; s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; L = min(6.25, s[-1] * .3); cut[ei, side] = L; arms.append((np.interp(L, s, p[:, 0]), np.interp(L, s, p[:, 1])))
        t = sorted({use[R["edges"][ei]["type"]][0] for ei, _ in l}); put("kr_%s_%s_%s" % ("t" if len(l) == 3 else "x", t[0], t[-1]), 24, 8.0, arms)
    for ei, e in enumerate(R["edges"]):
        p = np.array(e["pts"], float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; a0, b0 = cut.get((ei, 0), 0.0), s[-1] - cut.get((ei, 1), 0.0); nm, mt = use[e["type"]]; n = max(1, int(math.ceil((b0 - a0) / 25.0))); g_ = np.linspace(a0, b0, n + 1)
        for i in range(n): put("%s_%s" % (nm, "25" if g_[1] - g_[0] > 18 else "12"), mt, e["width"], [(np.interp(v, s, p[:, 0]), np.interp(v, s, p[:, 1])) for v in (g_[i], g_[i + 1])])
    rec.append(np.array(r3)); kinds.append(np.array(k3)); quads.append(np.array(q3, np.float32))
if a.nonet: links = []
nroad = len(r3); rec = np.concatenate(rec); kinds = np.concatenate(kinds); quads = np.concatenate(quads)
if a.crop or a.scale != 1:
    k = a.scale; first = len(rec) - nroad; mid = rec[:, [1, 3]].copy(); rec[:, 1], rec[:, 3] = tf(mid[:, 0], mid[:, 1]); q = quads.reshape(-1, 4, 2); has = np.abs(q).sum((1, 2)) > 0; new = np.stack([rec[:, 1], rec[:, 3]], 1)
    q[:first][has[:first]] += (new - mid)[:first][has[:first]][:, None].astype(np.float32); q[first:] = np.stack(tf(q[first:, :, 0], q[first:, :, 1]), 2); ok = (new > 1).all(1) & (new < NEW - 1).all(1); num = np.cumsum(ok) - 1
    links = [(int(num[first + i] - num[first - 1] - 1), m, [(*tf(v[0], v[2]), ) if len(v) == 2 else (tf(v[0], v[2])[0], v[1], tf(v[0], v[2])[1]) for v in pts]) for i, m, pts in links if ok[first + i]]; nroad = int(ok[first:].sum()); rec, kinds, quads = rec[ok], kinds[ok], quads[ok]
SIZE_OLD, SIZE = SIZE, NEW; K = len(rec); ids = np.arange(K) + 1000; first_road = K - nroad
LAND = 512 if NEW > 9000 else 256; LC = SIZE / LAND; key = np.clip((rec[:, 3] / LC).astype(int), 0, LAND - 1) * LAND + np.clip((rec[:, 1] / LC).astype(int), 0, LAND - 1); order = np.argsort(key, kind="stable")
w = np.zeros((K, 15), "<f4"); wi = w.view("<i4"); ya = np.radians(rec[:, 4]); sc = rec[:, 5]; c, s = np.cos(ya) * sc, np.sin(ya) * sc; wi[:, 0] = ids; wi[:, 1] = rec[:, 0]
w[:, 2] = c; w[:, 4] = s; w[:, 6] = sc; w[:, 8] = -s; w[:, 10] = c; w[:, 11:14] = rec[:, 1:4]; wi[:, 14] = 2                             # right, up, forward (north at yaw 0), place
def mapinfo():
    o = []
    for i in order:
        t = int(kinds[i]); h = i32(t, int(ids[i]))
        if t < 0: continue
        if t in (24, 31, 32): o.append(h + quads[i].tobytes())
        elif t in (3, 4, 8, 9, 18, 19, 20, 21, 28, 29): o.append(h + quads[i].tobytes() + b"\x40\x40\x40\xff")
        elif t == 34: o.append(h + f32(*(float(v) for v in (rec[i, 1], rec[i, 3], rec[i, 1] + 40, rec[i, 3]))))
        else: o.append(h + f32(float(rec[i, 1]), float(rec[i, 3])))
    o.append(i32(25, 0) + i32(0) + f32(0, 0, 100, 100)); o.append(i32(44, 5, 3) + f32(1, 2, 3, 4, 5, 6)); return b"".join(o)

by = [[] for _ in range(LAND * LAND)]
for li, (i, m, pts) in enumerate(links): j = first_road + i; by[key[j]].append((j, m, pts))
net = []
for l in by:
    net.append(i32(len(l)))
    for j, m, pts in l: net.append(struct.pack("<H", len(pts)) + b"".join(f32(*p) for p in pts) + (bytes(len(pts)) if VER >= 24 else b"") + i32(int(ids[j])) + z(models[m]) + w[j, 2:14].tobytes())
net = b"".join(net)
start = np.zeros(LAND * LAND + 1, np.int64); np.add.at(start, key + 1, 1); start = np.cumsum(start)[:-1].reshape(LAND, LAND) * 60
mats = ["", "ca\\samplemap\\data\\layers\\p_000-000_l00.rvmat", "ca\\samplemap\\data\\layers\\p_000-001_l01.rvmat"]; mg = np.where(rng.random((LAND, LAND)) < .01, 2, 1).astype(int); geo = np.zeros((LAND, LAND), int); geo[(E[::T // LAND, ::T // LAND] < 0)] = 3; snd = np.zeros((LAND, LAND), int); snd[:LAND // 2] = 7
o = [b"OPRW", i32(VER)]
if VER >= 25: o.append(i32(107410))
o += [i32(LAND, LAND, T, T), f32(LC), quad(geo, 2), quad(snd, 1), i32(2), f32(100, 20, 100, 500, 90, 700), quad(mg, 2)]
if VER < 21: o.append(packed(rng.integers(0, 30000, LAND * LAND).astype("<i2").tobytes()))
o.append(packed((rng.random(T * T) * 3).astype(np.uint8).tobytes()))
if VER >= 22: o.append(packed(np.repeat(rng.integers(0, 4, T * T // 16), 16).astype(np.uint8).tobytes()))
o += [packed(E.astype("<f4").tobytes()), i32(len(mats)), b"".join(z(m) + b"\0" for m in mats), i32(len(models)), b"".join(z(m) for m in models), i32(1), z("Land_Sample"), z("ca\\x\\y.p3d"), f32(1, 2, 3), i32(1000)]
mi = mapinfo(); o += [quad(start, 4), i32(K * 60), quad(start, 4), i32(len(mi)), packed(np.zeros(LAND * LAND, np.uint8).tobytes()), packed(rng.integers(0, 2, T * T).astype(np.uint8).tobytes()), i32(int(ids.max())), i32(len(net)), net, w[order].tobytes(), mi]; wrp = b"".join(o)

# ---------------------------------------------------------------- the config with place names and the airfields
L = json.load(open(P("locations.json"))); names = {}; table = []
for l in L:
    if l["kind"] == "town":
        big = {"city": "NameCityCapital", "town": "NameCity", "village": "NameVillage", "hamlet": "NameLocal"}[l["size"]]; key_ = "STR_LOC_" + l["id"].upper(); use_ = len(names) % 3 == 0; cls = {"city": "ACityC_", "town": "City_", "village": "Vill_", "hamlet": "Local_"}[l["size"]] + l["name"].replace(" ", "")
        names[cls] = {"name": "$" + key_ if use_ else l["name"], "position": [round(l["x"] + HALF, 2), round(HALF - l["z"], 2)], "type": big, "radiusA": float(l["radius"]), "radiusB": float(l["radius"]) * .8, "angle": 0.0}
        if use_: table.append((key_, l["name"]))
for h in meta.get("hills", [])[:8]: names["Hill_" + h["name"].replace(" ", "")] = {"name": h["name"], "position": [h["x"] + HALF, HALF - h["z"]], "type": "Hill", "radiusA": 100.0, "radiusB": 100.0, "angle": 0.0}
names = {k: {**v, "position": [round(float(q), 2) for q in tf(*v["position"])]} for k, v in names.items() if all(0 < q < NEW for q in tf(*v["position"]))}
if a.nonames: names = {}; table = []
names["strong_1"] = {"name": "", "position": [3000.0, 3000.0], "type": "StrongpointArea", "radiusA": 120.0, "radiusB": 120.0, "angle": 0.0}
def ils(l):
    r = l["slots"]["runway"]; p0, p1 = [np.array([q[0] + HALF, HALF - q[2]]) for q in r]; d = (p1 - p0) / np.hypot(*(p1 - p0)); p0, p1 = np.array(tf(*p0)), np.array(tf(*p1)); u = p0 + d * 80 * a.scale
    return {"ilsPosition": [float(v) for v in u], "ilsDirection": [float(-d[0]), 0.08, float(-d[1])], "ilsTaxiIn": [float(v) for v in (*(p1 - d * 40), *p1)], "ilsTaxiOff": [float(v) for v in (*p0, *(p0 + d * 60), *p1)]}
air = [l for l in L if l["kind"] == "airfield" and all(0 < q < NEW for q in tf(l["x"] + HALF, HALF - l["z"]))]; world = {"": "CAWorld", "description": "Sample " + a.name.capitalize(), "worldName": "\\ca\\%s\\%s.wrp" % (a.name, a.name), "centerPosition": [7680.0, 7680.0, 300.0], "Names": names, **(ils(air[0]) if air else {}), "SecondaryAirports": {"Airport_%d" % i: ils(l) for i, l in enumerate(air[1:], 1)}}
cfg = {"CfgPatches": {"Sample": {"units": [], "requiredVersion": 1.0}}, "CfgWorlds": {"DefaultWorld": None, "CAWorld": {"": "DefaultWorld", "gridNumber": 0}, a.name.capitalize(): world}, "CfgWorldList": {a.name.capitalize(): {}}}
xml = '<?xml version="1.0" encoding="utf-8"?>\n<Project name="Sample"><Package name="Names">\n' + "".join('<Key ID="%s"><Original>%s</Original><English>%s</English><German>%s</German></Key>\n' % (k, v, v, v + "burg") for k, v in table) + "</Package></Project>\n"
files = {"config.bin": (rap(cfg), False), "stringtable.xml": (xml.encode(), False), "%s.wrp" % a.name: (wrp, not a.lzo and False), "data\\readme.txt": (b"made from our own map " * 60, True)}
if a.steam:
    def shapes():
        """Roads as newer worlds keep them: lines with a number for their kind, and a list of the kinds."""
        b = b""; rows = b""; kind = {"main": 1, "side": 2, "track": 3}
        for i, e in enumerate(R["edges"]):
            q = [(200000.0 + x + HALF, HALF - y) for x, y in e["pts"]]; xs, ys = [v[0] for v in q], [v[1] for v in q]; c = struct.pack("<i4d3i", 3, min(xs), min(ys), max(xs), max(ys), 1, len(q), 0) + b"".join(struct.pack("<2d", *v) for v in q); b += struct.pack(">2i", i + 1, len(c) // 2) + c; rows += b" " + ("%10d" % kind[e["type"]]).encode() + b"%5d" % 0
        head = struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(b)) // 2) + struct.pack("<2i8d", 1000, 3, 200000.0, 0.0, 200000.0 + SIZE, SIZE, 0, 0, 0, 0); f = lambda n, w: n.encode().ljust(11, b"\0") + b"N" + bytes(4) + bytes([w, 0]) + bytes(14)
        return head + b, struct.pack("<B3BIHH20x", 3, 113, 1, 1, len(R["edges"]), 97, 16) + f("ID", 10) + f("ORDER", 5) + b"\r" + rows + b"\x1a"
    shp, dbf = shapes(); lib = "class RoadTypesLibrary\r\n{\r\n" + "".join("\tclass Road%04d\r\n\t{\r\n\t\twidth = %s;\r\n\t\tmainStrTex = \"ca\\x\\surf_%d_ca.paa\";\r\n\t\tmap = \"%s\";\r\n\t};\r\n" % v for v in ((1, "10", 1, "main road"), (2, "7.5", 2, "road"), (3, "5", 3, "track"), (4, "2", 4, "hide"))) + "};\r\n"
    base = {**world, "worldName": "", "Names": names}; child = {"": "SampleBase", "description": "$STR_SAMPLE_TITLE", "worldName": world["worldName"], "newRoadsShape": "\\ca\\%s\\data\\roads\\roads.shp" % a.name}; H_ = a.out; lib2 = os.path.join(H_, "disk2", "SteamLibrary"); W = os.path.join(lib2, "steamapps", "workshop", "content", "107410", "583544987"); ad = os.path.join(W, "addons")
    for d in (os.path.join(H_, ".local/share/Steam/steamapps/common/Half a Game"), ad, os.path.join(lib2, "steamapps/common/Arma 3/!Workshop"), os.path.join(lib2, "steamapps/common/Arma 3/Addons"), os.path.join(H_, "Documents/mods/@Old Mod/AddOns"), os.path.join(H_, "Pictures")): os.makedirs(d, exist_ok=True)
    open(os.path.join(H_, ".local/share/Steam/steamapps/libraryfolders.vdf"), "w").write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"label"\t\t""\n\t\t"apps"\n\t\t{\n\t\t\t"33930"\t\t"123"\n\t\t}\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % (os.path.join(H_, ".local/share/Steam"), lib2))
    open(os.path.join(W, "meta.cpp"), "w").write('protocol = 1;\npublishedid = 583544987;\nname = "Sample Terrains - Maps";\n'); csv = "LANGUAGE,English,Czech\r\nSTR_SAMPLE_TITLE,\"Sample Land, the wide one\",\"X\"\r\n" + "".join('%s,"%s","%s"\r\n' % (k.lower() if i % 2 else k, v, v + "ov") for i, (k, v) in enumerate(table))
    pbo(os.path.join(ad, "Sample_Map.pbo"), "ca\\" + a.name, {"%s.wrp" % a.name: (wrp, False), "data\\readme.txt": (b"x" * 99, True)}); pbo(os.path.join(ad, "sample_config.pbo"), "ca\\sample_config", {"config.bin": (rap({"CfgPatches": {"C": {"units": []}}, "CfgWorlds": {"CAWorld": None, "SampleBase": None, "SampleMap": child}}), False)})
    pbo(os.path.join(ad, "sample_base.pbo"), "ca\\sample_base", {"config.bin": (rap({"CfgPatches": {"B": {"units": []}}, "CfgVehicles": {"Hut": {"scope": 1}}, "CfgWorlds": {"CAWorld": None, "SampleBase": base}}), False)}); pbo(os.path.join(ad, "sample_language.pbo"), "ca\\sample_language", {"stringtable.csv": (csv.encode(), True)})
    pbo(os.path.join(ad, "sample_roads.pbo"), "ca\\%s\\data\\roads" % a.name, {"roads.shp": (shp, True), "roads.dbf": (dbf, True), "roadslib.cfg": (lib.encode(), False)}); link = os.path.join(lib2, "steamapps/common/Arma 3/!Workshop/@Sample Terrains")
    if not os.path.islink(link): os.symlink(W, link)
    pbo(os.path.join(H_, "Documents/mods/@Old Mod/AddOns/old_isle.pbo"), "old\\isle", {"isle.wrp": (b"OPRW" + i32(75) + bytes(200), False), "config.cpp": (b'class CfgWorlds { class CAWorld; class Isle: CAWorld { description = "Old Isle"; worldName = "\\old\\isle\\isle.wrp"; }; };', False)})
    open(os.path.join(H_, "Pictures", "broken.pbo"), "wb").write(b"not an archive at all" * 40); json.dump({"objects": int(K), "names": len(names), "size": SIZE, "edges": len(R["edges"])}, open(os.path.join(H_, "steam.json"), "w")); print("home folder written"); sys.exit()
pbo(os.path.join(a.out, a.name + ".pbo"), "ca\\" + a.name, files); open(os.path.join(a.out, a.name + ".wrp"), "wb").write(wrp)
json.dump({"objects": int(K), "models": len(models), "roads": len(links), "size": SIZE, "version": VER, "land": LAND, "terr": T, "hmin": float(E.min()), "hmax": float(E.max()), "hsum": float(E.astype(np.float64).sum()), "marks": int((kinds >= 0).sum()) + 2, "names": len(names)}, open(os.path.join(a.out, a.name + ".json"), "w"))
print(open(os.path.join(a.out, a.name + ".json")).read(), "wrp %.1f MB" % (len(wrp) / 1e6), "roads %.2f MB" % (len(net) / 1e6))
