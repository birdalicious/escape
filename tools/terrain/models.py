"""What the baker knows about the models it places: footprints from ASSET_SPEC and, when the GLB exists, its markers and real bounds."""
import json, math, os, struct, functools
import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "models"))

# name: (width X, depth along the front axis, height) in metres
FOOT = {
    "house_a": (9, 8, 6), "house_b": (10, 7, 5.5), "house_c": (9, 9, 9), "house_d": (12, 9, 9.5), "cottage": (7, 6, 5), "barn": (10, 16, 8), "shed": (3.5, 3, 2.6), "garage": (5, 7, 3.2),
    "shop": (12, 10, 4.5), "apartment": (26, 12, 16), "office": (16, 12, 11), "church": (12, 24, 24), "factory_hall": (22, 36, 10), "warehouse": (14, 24, 7), "silo": (6, 6, 14), "water_tower": (8, 8, 20),
    "chimney": (4, 4, 34), "fuel_station": (14, 10, 5), "bus_stop": (3, 1.6, 2.6), "well": (2, 2, 2.5), "ruin_house": (9, 8, 4), "castle_ruin": (24, 24, 10), "power_pole": (.4, .4, 8.5), "pylon": (5, 5, 28),
    "pier": (4, 40, 2), "rubble_small": (9, 8, 1.6), "rubble_large": (20, 14, 2.5),
    "barracks": (10, 20, 5), "hq_building": (14, 12, 8), "comm_building": (8, 8, 4), "radio_mast": (3, 3, 45), "control_tower": (8, 8, 16), "hangar": (26, 24, 9), "aircraft_shelter": (20, 22, 7.5),
    "guard_tower": (3.2, 3.2, 8), "bunker_small": (5, 5, 2.6), "bunker_large": (9, 7, 2.8), "prison_block": (10, 18, 4), "prison_wall": (6, .4, 5), "prison_corner": (.6, .6, 5.3), "prison_gate": (6, .4, 5),
    "prison_tower": (3.5, 3.5, 9), "tent_large": (6, 10, 3.2), "tent_small": (4, 4, 2.6), "camo_net": (8, 8, 3.2), "helipad": (14, 14, .1), "ammo_bunker": (8, 10, 3.5), "fuel_tank": (3, 7, 3), "radar": (8, 8, 10),
    "checkpoint_booth": (2, 2, 2.6),
    "sandbag_wall": (2.6, .7, 1.1), "sandbag_short": (1.3, .7, 1.1), "sandbag_corner": (1.8, 1.8, 1.1), "sandbag_ring": (6, 6, 1.1), "sandbag_nest": (4.6, 4.6, 1.1), "hbarrier_1": (1.4, 1.4, 2.1),
    "hbarrier_3": (4.2, 1.4, 2.1), "hbarrier_5": (7, 1.4, 2.1), "wall_concrete": (4, .3, 2.6), "wall_brick": (4, .3, 2), "wall_stone": (4, .5, 1.1), "fence_chainlink": (4, .12, 2.4), "fence_wood": (3, .12, 1.25),
    "fence_rail": (4, .12, 1.1), "gate_chainlink": (6, .16, 2.4), "gate_farm": (4, .16, 1.2), "razorwire": (4, .9, .9), "jersey": (3, .6, .85), "hedgehog": (1.4, 1.4, 1.2), "boom_gate": (6, .5, 1.1),
    "lamp_post": (.4, .4, 7), "flagpole": (.4, .4, 9), "road_sign": (.8, .15, 2.4),
    "crate_ammo": (.9, .5, .4), "crate_weapons": (1.4, .5, .45), "crate_launchers": (1.8, .6, .5), "crate_medical": (.8, .5, .45), "crate_supply": (1.2, 1.2, 1.2), "barrel": (.6, .6, .9), "barrel_red": (.6, .6, .9),
    "pallet": (1.2, 1, .15), "pallet_stack": (1.2, 1, 1), "tyre_stack": (1.1, 1.1, 1), "cable_reel": (1.6, 1.2, 1.5), "container": (2.44, 6.06, 2.6), "container_open": (2.44, 6.06, 2.6), "dumpster": (2, 1.3, 1.4),
    "generator": (2.2, 1.2, 1.4), "table": (1.6, .8, .8), "table_folding": (1.8, .8, .8), "chair": (.5, .5, .9), "campfire": (1.2, 1.2, .4), "log_seat": (1.8, .5, .45), "wood_pile": (3, 1, 1.2), "hay_bale": (1.5, 1.5, 1.4),
    "hay_square": (1.2, .6, .5), "bench": (1.7, .6, .8), "trash_bin": (.5, .5, .9), "wreck_car": (1.9, 4.3, 1.4), "wreck_truck": (2.7, 7.7, 3), "concrete_pipe": (1.4, 2.6, 1.3), "cinder_stack": (1.3, 1.1, 1),
    "boat_row": (1.6, 3.8, .7), "grave": (1, 2.2, 1), "target_human": (.6, .3, 1.7), "target_steel": (.6, .3, 1.5), "target_bull": (.9, .4, 1.6), "jerrycan": (.35, .2, .47), "toolbox": (.5, .3, .3), "cone": (.4, .4, .6),
    "wheelbarrow": (.7, 1.5, .7), "cardboard_box": (.5, .5, .4), "radio_set": (.5, .4, .4), "map_board": (1.6, .4, 1.6), "bed": (1, 2, .6), "bunk": (1, 2, 1.8), "locker": (.5, .5, 1.8),
    "rock_medium": (2.2, 2, 1.4), "rock_large": (4.6, 4.2, 3.2), "rock_cliff": (9, 7, 8), "stump": (.8, .8, .6), "log": (.7, 5, .6),
}
NATURE = {"rock_medium", "rock_large", "rock_cliff", "stump", "log"}
BUILDINGS = {"house_a", "house_b", "house_c", "house_d", "cottage", "barn", "shed", "garage", "shop", "apartment", "office", "church", "factory_hall", "warehouse", "silo", "water_tower", "chimney", "fuel_station", "ruin_house",
             "castle_ruin", "barracks", "hq_building", "comm_building", "control_tower", "hangar", "aircraft_shelter", "guard_tower", "bunker_small", "bunker_large", "prison_block", "prison_tower", "ammo_bunker",
             "tent_large", "tent_small", "radar", "bus_stop", "checkpoint_booth", "fuel_tank", "radio_mast"}
FENCES = {"prison_wall", "prison_corner", "prison_gate", "wall_concrete", "wall_brick", "wall_stone", "fence_chainlink", "fence_wood", "fence_rail", "gate_chainlink", "gate_farm", "razorwire", "sandbag_wall",
          "sandbag_short", "sandbag_corner", "hbarrier_1", "hbarrier_3", "hbarrier_5", "jersey"}
# Solid parts between ground and head height that stick out of the spec footprint (steps, porches, buttresses), measured from the
# finished models: x from, x to, z from, z to in model space (front = -z). Refresh with  bpython models.py --measure
REACH = {
    "house_a": (-5.22, 4.94, -5.82, 5.67), "house_b": (-5.06, 5.44, -4.39, 5.17), "house_c": (-4.5, 4.94, -6.27, 6.17), "house_d": (-6.72, 6.47, -5.38, 6.22), "cottage": (-4.27, 4.02, -4.82, 3.02), "barn": (-5.06, 5.06, -8.54, 8.54),
    "shed": (-1.78, 1.78, -2.44, 1.53), "garage": (-2.54, 2.54, -4.0, 3.54), "shop": (-6.72, 6.0, -6.82, 6.47), "apartment": (-13, 13, -7.27, 5.7), "office": (-8, 10.2, -7.8, 6), "church": (-5.42, 6.52, -13.97, 11.86),
    "factory_hall": (-11.18, 11.18, -18.56, 18.56), "warehouse": (-7, 7, -12.54, 12.54), "silo": (-2.85, 3.85, -3.1, 3), "fuel_station": (-7.34, 7.34, -5.34, 5.34), "bus_stop": (-1.75, 1.75, -1.3, .9), "well": (-1.24, 1.24, -.79, .79),
    "ruin_house": (-5.49, 4.5, -5.32, 5.51), "castle_ruin": (-11.85, 12.77, -13.16, 13.54), "pylon": (-2.96, 2.96, -2.96, 2.96), "barracks": (-5.08, 5.08, -11.96, 11.26), "hq_building": (-7.08, 7.08, -8.21, 7.26),
    "comm_building": (-4.08, 4.08, -5.46, 4.08), "control_tower": (-4.08, 4.08, -5.46, 3.93), "hangar": (-13, 13, -12.66, 13.05), "aircraft_shelter": (-10, 10, -11.91, 12.8), "bunker_small": (-2.6, 2.6, -3.63, 3.15),
    "bunker_large": (-4.6, 4.6, -4.78, 3.6), "prison_block": (-5.06, 5.06, -10.56, 9.06), "prison_tower": (-1.87, 1.87, -3.11, 1.87), "tent_small": (-2.1, 2.1, -3.82, 2.1), "ammo_bunker": (-4.26, 4.26, -5.3, 5.17),
    "checkpoint_booth": (-1.2, 1.2, -1.79, 1.2), "guard_tower": (-1.72, 1.72, -3.1, 1.72), "sandbag_ring": (-3.01, 3.01, -3.01, 3.34),
    "radio_mast": (-3.0, 3.0, -3.0, 3.0), "container_open": (-1.39, 1.64, -4.12, 3.03), "helipad": (-7.47, 7.47, -7.47, 7.47), "map_board": (-.8, .8, -.2, .53), "concrete_pipe": (-1.1, 1.1, -1.3, 1.3),
}

def reach(name):
    """Box really taken by a model: (centre right, centre forward, width, depth) around its origin; never smaller than the footprint."""
    w, d, _ = FOOT[name]
    if name not in REACH: return 0.0, 0.0, w, d
    x0, x1, z0, z1 = REACH[name]; x0, x1, z0, z1 = min(x0, -w / 2), max(x1, w / 2), min(z0, -d / 2), max(z1, d / 2); return (x0 + x1) / 2, -(z0 + z1) / 2, x1 - x0, z1 - z0

CIVIL_ON_MAP = {"house_a", "house_b", "house_c", "house_d", "cottage", "barn", "garage", "shop", "apartment", "office", "church", "factory_hall", "warehouse", "silo", "water_tower", "chimney", "fuel_station", "shed", "pier"}
VEHICLE = {"car": (2.4, 5), "truck": (4, 10), "mrap": (3.6, 7), "apc": (4.4, 9.5), "tank": (5, 10), "spg": (5, 10), "aa": (4.6, 9), "heli": (24, 24), "jet": (18, 20), "plane": (13, 11)}
STATIC = {"static_hmg": 1.6, "static_hmg_east": 1.6, "static_gmg": 1.4, "static_at": 1.6, "static_mortar": 1.4, "static_howitzer": 5.0, "static_aa": 4.2, "static_searchlight": 1.2, "static_radio": .9}


@functools.lru_cache(None)
def glb(name):
    """Markers {node: (x, y, z, yaw)} in model space (Godot axes) and the mesh bounds; None when the model is not built yet."""
    for d in ("structures", "props", "nature", "statics", "vehicles"):
        p = os.path.join(ROOT, d, name + ".glb")
        if os.path.exists(p): break
    else: return None
    try:
        with open(p, "rb") as f:
            f.read(12); n, _ = struct.unpack("<II", f.read(8)); g = json.loads(f.read(n))
    except Exception: return None
    marks, lo, hi = {}, np.full(3, 1e9), np.full(3, -1e9)
    def mat(nd):
        if "matrix" in nd: return np.array(nd["matrix"], float).reshape(4, 4).T
        x, y, z, w = nd.get("rotation", (0, 0, 0, 1)); s = np.array(nd.get("scale", (1, 1, 1)), float); m = np.eye(4)
        m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * s
        m[:3, 3] = nd.get("translation", (0, 0, 0)); return m
    def walk(i, M):
        nd = g["nodes"][i]; M = M @ mat(nd); f = -M[:3, 2]
        marks[nd.get("name", str(i))] = (M[0, 3], M[1, 3], M[2, 3], math.degrees(math.atan2(-f[0], -f[2])))
        if "mesh" in nd and not nd.get("name", "").startswith("col_"):
            for pr in g["meshes"][nd["mesh"]]["primitives"]:
                a = g["accessors"][pr["attributes"]["POSITION"]]
                for k in range(8):
                    c = np.array([a["max" if k >> b & 1 else "min"][b] for b in range(3)] + [1.0]); q = (M @ c)[:3]; lo[:] = np.minimum(lo, q); hi[:] = np.maximum(hi, q)
        for c in nd.get("children", ()): walk(c, M)
    sc = g["scenes"][g.get("scene", 0)]
    for r in sc["nodes"]: walk(r, np.eye(4))
    return marks, lo, hi


def marker(name, node, default):
    """(u right, v forward, height, yaw) of a marker relative to the model, or the default when unknown."""
    g = glb(name)
    if g and node in g[0]:
        x, y, z, a = g[0][node]; return (x, -z, y, a)
    return default


# ---------------------------------------------------------------- bpython models.py --measure
def solid_extent(name, lo=-.1, hi=2.0):
    """(x0, x1, z0, z1) of a finished model's collision meshes between two heights, or None."""
    p = next((q for q in (os.path.join(ROOT, d, name + ".glb") for d in ("structures", "props", "nature")) if os.path.exists(q)), None)
    if p is None: return None
    b = open(p, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n]); B = b[28 + n:]; tri = []; ct = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
    def acc(i): a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; k = dict(SCALAR=1, VEC3=3)[a["type"]]; return np.frombuffer(B, ct[a["componentType"]], a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    def walk(i, M):
        nd = g["nodes"][i]; x, y, z, w = nd.get("rotation", (0, 0, 0, 1)); m = np.eye(4); m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(nd.get("scale", (1, 1, 1)), float); m[:3, 3] = nd.get("translation", (0, 0, 0)); M = M @ m
        if "mesh" in nd and nd.get("name", "").startswith("col_"):
            for q in g["meshes"][nd["mesh"]]["primitives"]: tri.append((acc(q["attributes"]["POSITION"]).astype(float) @ M[:3, :3].T + M[:3, 3])[acc(q["indices"]).ravel()].reshape(-1, 3, 3))
        for c in nd.get("children", ()): walk(c, M)
    for r in g["scenes"][g.get("scene", 0)]["nodes"]: walk(r, np.eye(4))
    if not tri: return None
    T = np.concatenate(tri); P = []
    for a, b_ in ((0, 1), (1, 2), (2, 0)):                                  # clip every edge to the height band
        A, D = T[:, a], T[:, b_] - T[:, a]; dy = np.where(np.abs(D[:, 1]) < 1e-9, 1e-9, D[:, 1])
        for h in (lo, hi): q = A + D * np.clip((h - A[:, 1]) / dy, 0, 1)[:, None]; P.append(q[(q[:, 1] > lo - 1e-6) & (q[:, 1] < hi + 1e-6)])
    P = np.concatenate(P); return None if not len(P) else tuple(round(float(v), 2) for v in (P[:, 0].min(), P[:, 0].max(), P[:, 2].min(), P[:, 2].max()))

if __name__ == "__main__":
    import sys
    if "--measure" not in sys.argv: sys.exit("usage: models.py --measure   prints what REACH should say for the models as they are now")
    for n in FOOT:
        e = solid_extent(n)
        if e is None: continue
        w, d, _ = FOOT[n]; big = max(-e[0] - w / 2, e[1] - w / 2, -e[2] - d / 2, e[3] - d / 2) > .05; old = REACH.get(n)
        if not big and not old: continue
        t = old or (-w / 2, w / 2, -d / 2, d / 2); grown = max(t[0] - e[0], e[1] - t[1], t[2] - e[2], e[3] - t[3])
        print(f'    "{n}": {e},' + (f"      # was {old}: {'grew' if grown > 0 else 'shrank'} {abs(grown):.2f} m" if abs(grown) > .12 or old is None else ""))
