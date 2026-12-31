"""Hand-made layouts of every military site kind. See layout.Site for the local frame."""
from layout import *

def _campfire(L, u, v, n=3, r=2.1):
    L.put("campfire", u, v)
    for k in range(n):
        t = 2 * math.pi * k / n + .5; L.put("log_seat", u + r * math.cos(t), v + r * math.sin(t), math.degrees(t) + 90, must=False)

def prison(L):
    """Walled yard (7 x 8 wall segments), gate towards the road, barracks and parking outside."""
    V = L.s["var"] % 4; W, B, F = 21.3, -40.0, 8.6; m = -1 if V in (2, 3) else 1          # m mirrors the outside
    for u, v in ((-W, B), (-W, F), (W, F), (W, B)): L.put("prison_corner", u, v)
    for k in range(8):
        v = B + 3.3 + 6 * k; L.put("prison_wall", -W, v, 90); L.put("prison_wall", W, v, -90)
    for k in range(7):
        u = -18 + 6 * k; L.put("prison_wall", u, B, 180); L.put("prison_gate" if k == 3 else "prison_wall", u, F, 0)
    t = 2.45; s = -1 if V in (2,) else 1                                                    # towers at opposite corners
    L.tower(-s * (W - t), F - t, 180, "prison_tower"); L.tower(s * (W - t), B + t, 0, "prison_tower")      # ladders and guards face the yard
    # cell block
    bu, bv, ba = {0: (0, -28.2, 0), 1: (-10.0, -32.5, -90), 2: (10.0, -32.5, 90), 3: (-9, -28.2, 0)}[V]
    L.put("prison_block", bu, bv, ba); L.cells = []
    for k in range(6):
        d = (-2.75 if k % 2 == 0 else 2.75, -6.9 + 3.65 * (k // 2), .1, -90 if k % 2 == 0 else 90); L.cells.append(L.at("prison_block", bu, bv, ba, f"pos_{k + 1}", d))
    L.inside("prison_block", bu, bv, ba, "pos_7", (-1.6, 7.0, .1, 0)); r = math.radians(ba); du, dv = -math.sin(r), math.cos(r)
    L.guard(bu + du * 13.4, bv + dv * 13.4, ba)
    L.yard_uv = (0, -8) if V in (0, 3) else (3.0 * (1 if V == 1 else -1), -12)
    L.many("bench", [(-13, 2.4, 180), (-9, -1.2, 90), (12, -14, 0)], must=False); L.put("table", 13, -10, 0, must=False); L.put("trash_bin", 6.2, 5.6, must=False); L.put("dumpster", -W + 2, -9, -90, must=False)
    L.many("crate_supply", [(W - 1.6, -6), (W - 1.6, -7.5), (W - 3.0, -6.4)], must=False); L.put("pallet_stack", W - 1.7, -10, 90, must=False); L.many("barrel", [(-W + 1.3, -14), (-W + 1.3, -15), (-W + 2.0, -14.6)], must=False)
    L.lamps((-W + 1.2, -20, -90), (W - 1.2, -18, 90), (-8, F - 1.3, 180), (9, F - 1.3, 180), (-5, F + 3.2, 0), (26 * m, 14, 0))
    # outside: barracks, booth, parking
    L.put("barracks", 34 * m, -10, 0); L.guard(34 * m, 3.6, 0); L.loot(28.2 * m, -4, 90 * m, "crate_weapons"); L.put("generator", 42.5 * m, -6, 90)
    L.put("checkpoint_booth", 5.6 * m, 18.5, 90 * m); L.put("boom_gate", 0, 23, 0); L.guard(4.2 * m, 25.5, 0); L.guard(-3.0, F + 2.6, 0); L.guard(9.5, 0.5, 180)
    L.guard(-26.5 * m, -22, 90 * m); L.static(-8.5 * m, 14.5, 0, "static_searchlight")
    L.park(-17 * m, 21, -90 * m, "car"); L.park(-17 * m, 25.2, -90 * m, "car"); L.park(-20 * m, 34, -90 * m, "truck")
    if V in (1, 2): L.put("container", 24.5 * m, 30, 8); L.put("wood_pile", 30 * m, 30, 0)
    else: L.put("tent_large", 24 * m, 31, 90 * m)
    L.put("fuel_tank", -33 * m, 8, 0); L.many("barrel", [(-30.4 * m, 5), (-30.4 * m, 6)]); L.put("pallet_stack", -30 * m, 12)
    L.many("sandbag_wall", [(8.5 * m, 31, 0), (11.4 * m, 31, 0)]); L.put("log_seat", 15 * m, 36, 20, must=False)
    L.fence("razorwire", [(-34, -46), (-10, -46)]); L.fence("razorwire", [(12, -46), (36, -46)])
    L.spawn((-10 * m, 33), (12 * m, 27), (22 * m, 10), (-28 * m, 26)); L.fence("fence_chainlink", [(-46, 44), (-7, 44)]); L.fence("fence_chainlink", [(7, 44), (46, 44)])
    L.drive = [((0, 50), (0, -4)), ((0, 21), (-22 * m, 24), (-22 * m, 34), (0, 38)), ((0, 14), (30 * m, 12), (34 * m, 4))]
    L.yard += [(0, -15.7, 42, 48, 0), (0, 25, 60, 32, 0)]

def mortar(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    for u in (-10.5, 10.5): L.put("sandbag_ring", u, -10, 180); L.static(u, -10, 180, "static_mortar"); L.guard(u * .74, -5.6, 180)
    L.put("camo_net", 0, -3.4, 0); L.loot(-1.6, -3.2, 90, "crate_ammo"); L.loot(.2, -3.2, 90, "crate_ammo"); L.put("crate_supply", 2.0, -4.6); L.put("pallet_stack", 2.0, -2.6, 90)
    L.put("tent_small", -14 * m, 4, -90 * m); L.guard(-9.3 * m, 3.4, -90 * m); _campfire(L, -7.5 * m, 9.2)
    L.park(13.5 * m, 9, 12 * m, "car"); L.put("barrel", 18 * m, 4); L.put("barrel_red", 18.2 * m, 3.1); L.put("jerrycan", 17.2 * m, 4.4)
    L.many("sandbag_wall", [(-6, -18, 180), (0, -18.8, 180), (6, -18, 180), (-19.5, -8, 90), (-19.9, -3, 90), (19.5, -8, -90), (19.9, -3, -90)])
    L.guard(17.6, -13.5, 200)
    if V % 3 == 0: L.nest(6.5, 18, 0)
    else: L.many("sandbag_wall", [(6.2, 18.5, 0), (9, 18.1, -8)]); L.guard(6.8, 16.6, 0)
    if V % 3 == 1: L.put("wood_pile", -15 * m, 13, 30, must=False)
    if V % 4 == 2: L.put("log_seat", -3 * m, 15, 70, must=False)
    L.spawn((-4, 15), (4, 3.4), (-17 * m, 10)); L.drive = [((0, 22), (0, 12), (9 * m, 6))]; L.yard = [(0, 0, 30, 30, 0)]

def comms(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.ring_fence("fence_chainlink", -20, -21, 20, 13, [(0, 13, 6.2)]); L.put("gate_chainlink", 0, 13)
    L.put("radio_mast", -9 * m, -10); L.put("comm_building", 9 * m, -11, 0); L.inside("comm_building", 9 * m, -11, 0, "pos_1", (0, 0, .1, 180)); L.guard(9 * m, -4.7, 0)
    L.put("generator", 17.2 * m, -3, 90); L.many("barrel", [(17.6 * m, -.6), (17.6 * m, .2), (16.8 * m, -.2)]); L.tower(16.4 * m, 9.4, 0)
    L.put("camo_net", -13.4 * m, 5.6); L.park(-13.4 * m, 5.6, 0, "car"); L.put("tent_small", -16 * m, -3.6, -90 * m, must=False); L.put("pallet_stack", 3.4 * m, -16)
    L.loot(3.2 * m, -11, 90, "crate_ammo"); L.loot(15.2 * m, -10, 90, "crate_medical")
    L.nest(7.4, 18.4, 0, "static_hmg" if V % 2 else "static_gmg"); L.many("sandbag_wall", [(-6.4, 18.6, 0), (-9.2, 18.2, 8), (9 * m, -2.6, 0), (12 * m, -2.6, 0)]); L.guard(-6.6, 16.2, 0); L.guard(-15 * m, -17, 180)
    L.lamps((-4.6, 10.6, 180), (3 * m, -8, 0)); L.spawn((-3, 8), (2, 2), (-14, 17)); L.drive = [((0, 24), (0, 2), (-8 * m, 1))]; L.yard = [(0, -4, 36, 32, 0)]

def depot_ammo(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.ring_fence("fence_chainlink", -40, -36, 40, 28, [(0, 28, 6.2)]); L.put("gate_chainlink", 0, 28)
    for u in (-24, 0, 24): L.put("ammo_bunker", u, -27.5, 0)
    for u in (-12, 12): L.put("hbarrier_5", u, -29, 90); L.put("hbarrier_3", u, -22.9, 90)
    for u, k in ((-14, 0), (14, 1)):
        L.put("camo_net", u, -13.5); L.loot(u - 1.6, -13.4, 90, "crate_ammo"); L.loot(u + .2, -13.4, 90, "crate_launchers" if k else "crate_weapons"); L.put("crate_supply", u + 2.0, -15); L.put("pallet_stack", u + 2.0, -12.6, 90)
    L.loot(2.6, -20.2, 0, "crate_ammo"); L.put("tent_large", -29 * m, 12, -90 * m); L.put("tent_large", -29 * m, 4, -90 * m); L.guard(-22 * m, 8, -90 * m)
    L.put("checkpoint_booth", 5.6, 23.6, 90); L.guard(4.2, 30.4, 0); L.park(20 * m, 8, 0, "truck"); L.park(26 * m, 8, 0, "truck"); L.park(33 * m, 9, 0, "car" if V % 3 else "mrap")
    L.tower(-36.4, 24.4, 0); L.tower(36.4, -32.4, 180); L.nest(-9, 34, 8, "static_hmg"); L.many("jersey", [(-4.0, 37.6, 0), (4.0, 33.6, 0)]); L.many("sandbag_wall", [(9.6, 33.6, 0), (12.4, 33.4, -6)]); L.guard(10.6, 31.6, 0)
    L.many("barrel_red", [(36.5 * m, -6), (36.5 * m, -7), (35.7 * m, -6.4)]); L.put("generator", 37 * m, -1.5, 90); L.scatter(["pallet", "crate_supply", "cardboard_box", "cable_reel"], -36, -18, 36, -6, 6); _campfire(L, -14 * m, 18)
    L.guard(0, -18.6, 0); L.guard(-34, -20, 90); L.lamps((-5, 24.5, 180), (-20, -20, 0), (20, -20, 0), (30 * m, 20, 180)); L.spawn((-4, 12), (6, 2), (-16, -4), (14, 20)); L.drive = [((0, 40), (0, -12)), ((0, 0), (20 * m, 0), (30 * m, 1)), ((0, 18), (26 * m, 17)), ((-20, -18), (20, -18))]
    L.yard = [(0, -4, 70, 50, 0)]

def depot_vehicle(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.ring_fence("fence_chainlink", -48, -40, 48, 32, [(0, 32, 6.2)]); L.put("gate_chainlink", 0, 32)
    L.put("hangar", 30 * m, -26, 0); L.put("warehouse", -33 * m, -31, -90 * m)
    L.park(26 * m, -26, 0, "tank" if V % 2 == 0 else "apc"); L.park(35 * m, -26, 0, "mrap")
    for k, c in enumerate(("truck", "truck", "mrap", "apc")): L.park(-42.5 * m + 6.6 * k * m + (.8 * m if k > 2 else 0), -7, 0, c)
    if V % 3 == 0: L.park(-13.0 * m, -7, 0, "tank")
    if V % 3 == 1: L.park(-13.2 * m, -7, 0, "aa")
    L.put("garage", 43.5 * m, 0, 90 * m); L.put("garage", 43.5 * m, 5.6, 90 * m); L.park(43.0 * m, 5.6, 90 * m, "car", must=False)
    L.put("fuel_tank", 41 * m, 20, 0); L.put("fuel_tank", 37 * m, 20, 0); L.many("barrel_red", [(43.6 * m, 17), (43.6 * m, 18)]); L.many("sandbag_wall", [(35.6 * m, 14.8, 180), (39 * m, 14.8, 180)])
    L.put("tent_large", -36 * m, 20, -90 * m); L.put("tent_large", -36 * m, 12.6, -90 * m); L.guard(-29.4 * m, 16.4, -90 * m); _campfire(L, -23 * m, 22)
    L.many("tyre_stack", [(14.6 * m, -16), (14.6 * m, -17.4), (13.2 * m, -16.8)]); L.put("cable_reel", 13.6 * m, -21, 20); L.put("container", -14 * m, -30, 4); L.put("container_open", -10.4 * m, -30, -3); L.put("pallet_stack", -6.6 * m, -30)
    L.loot(15 * m, -28, 90, "crate_launchers"); L.loot(15 * m, -31, 90, "crate_ammo"); L.put("table_folding", 15 * m, -34, 90); L.put("wreck_truck", 0, -33, 82, must=False)
    L.tower(44.4, 28.4, 0); L.tower(-44.4, 28.4, 0); L.put("checkpoint_booth", 5.6, 27.4, 90); L.guard(-4.2, 34.4, 0); L.nest(9, 38, -6, "static_hmg"); L.many("jersey", [(4.0, 41.5, 0), (-4.0, 37.5, 0)])
    L.guard(30 * m, -11.4, 0); L.guard(-18 * m, 2, 0); L.guard(45.6 * m, -10, -90 * m); L.lamps((-5, 28.6, 180), (18 * m, -12, 0), (-26 * m, 2, 0), (30 * m, 12, 90)); L.spawn((-6, 14), (8, 8), (20 * m, 4), (-24 * m, 8), (4, -14))
    L.drive = [((0, 44), (0, -12)), ((0, 4), (-42 * m, 4)), ((0, -4), (30 * m, -6), (30 * m, -12)), ((0, 10), (34 * m, 8))]; L.yard = [(0, -4, 88, 62, 0)]

def base_minor(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.ring_fence("fence_chainlink", -68, -58, 68, 50, [(0, 50, 6.2)]); L.put("gate_chainlink", 0, 50)
    L.put("hq_building", -24 * m, 20, -90 * m); L.inside("hq_building", -24 * m, 20, -90 * m, "pos_1", (2, 1, .1, 0)); L.inside("hq_building", -24 * m, 20, -90 * m, "pos_2", (-2, -1, .1, 0)); L.guard(-14.8 * m, 18, -90 * m); L.put("flagpole", -13 * m, 25)
    L.put("comm_building", -46 * m, 24, -90 * m); L.put("radio_mast", -60 * m, 30); L.put("generator", -46 * m, 31.6, 0)
    L.put("barracks", -50 * m, 4, -90 * m); L.put("barracks", -50 * m, -12, -90 * m); L.guard(-37.6 * m, 4, -90 * m); L.guard(-37.6 * m, -10, -90 * m); L.put("bench", -38 * m, -4, -90 * m)
    L.put("tent_large", -56 * m, -34, 0); L.put("tent_large", -46 * m, -34, 0); L.put("tent_large", -36 * m, -34, 0); _campfire(L, -46 * m, -23.4, 4); L.guard(-41 * m, -24, 0); L.many("table_folding", [(-56 * m, -25), (-56 * m, -23)])
    # motor pool, facing the drive
    pool = [("truck", 40), ("truck", 34), ("mrap", 27.4), ("mrap" if V % 2 else "apc", 21), ("apc", 13.4), ("tank" if V % 2 == 0 else "aa", 5)]
    for c, v in pool: L.park(44 * m, v, 90 * m, c)
    L.put("camo_net", 55 * m, 38, 0); L.many("crate_supply", [(54 * m, 39), (55.4 * m, 39), (54.6 * m, 37)]); L.put("fuel_tank", 61.5 * m, 24, 0); L.put("fuel_tank", 57.4 * m, 24, 0); L.many("barrel_red", [(59 * m, 18), (60 * m, 18)]); L.many("tyre_stack", [(56 * m, 10), (57.4 * m, 10)])
    L.put("warehouse", 55 * m, -6, 90 * m); L.guard(35 * m, 9, 90 * m); L.guard(33 * m, 30, 90 * m)
    L.put("helipad", 44 * m, -38); L.park(44 * m, -38, 0, "heli"); L.guard(30.6 * m, -30, 90 * m); L.lamps((36.4 * m, -45.6), (51.6 * m, -45.6))
    # ammo point behind barriers
    L.put("camo_net", 6 * m, -22); L.loot(4.4 * m, -22, 90, "crate_ammo"); L.loot(6.0 * m, -22, 90, "crate_weapons"); L.loot(7.8 * m, -22, 90, "crate_launchers"); L.loot(4.4 * m, -24.6, 0, "crate_medical"); L.put("crate_supply", 8.6 * m, -24.8)
    L.put("hbarrier_5", 6 * m, -27.8, 180); L.put("hbarrier_5", 1.0 * m, -23.4, 90); L.put("hbarrier_5", 11.4 * m, -23.4, 90)
    L.pit(0, -46, 180, "static_aa" if V % 2 == 0 else "static_howitzer"); L.guard(0, -41, 180); L.bunker("bunker_small", -63 * m, -52.5, 180); L.guard(-60 * m, -47.4, 180)
    L.tower(64.4, 46.4, 0); L.tower(-64.4, 46.4, 0); L.tower(64.4 * m, -54.4, 180); L.put("checkpoint_booth", 5.8, 45.6, 90); L.guard(4.4, 52.6, 0); L.nest(-9.5, 56, 6); L.nest(9.5, 56, -6, "static_gmg"); L.many("jersey", [(-4.1, 59.8), (4.1, 55.6)])
    L.many("sandbag_wall", [(-15 * m, 10.6, -90 * m), (-15 * m, 28.6, -90 * m)]); L.put("container", 24 * m, -50, 90); L.put("container", 24 * m, -47.2, 90); L.put("pallet_stack", 18.6 * m, -50); L.scatter(["pallet", "crate_supply", "cable_reel", "barrel", "concrete_pipe"], 14, -20, 34, 0, 5)
    L.lamps((-5, 44, 180), (6, 26, 90), (6, 4, 90), (-34 * m, 34, 0), (-34 * m, -4, 0), (28 * m, -20, 0)); L.spawn((-6, 36), (12, 10), (-28 * m, -4), (20 * m, -34), (-24 * m, -40), (-30 * m, 36))
    L.drive = [((0, 63), (0, -12)), ((0, -2), (31 * m, -2), (35 * m, 6), (35 * m, 38), (0, 38)), ((0, -12), (-30 * m, -14), (-35 * m, -6), (-35 * m, 30), (-28 * m, 35), (0, 35)), ((0, -12), (20 * m, -14), (28 * m, -30))]; L.yard = [(0, -4, 116, 88, 0)]

def base_major(L):
    g = 144.0; L.ring_fence("fence_chainlink", -172, -144, 172, g, [(0, g, 12.4)]); L.many("gate_chainlink", [(-3.05, g), (3.05, g)]); L.lead = 6.4
    # gate
    L.put("checkpoint_booth", 8.2, 138, 90); L.put("checkpoint_booth", -8.2, 138, -90); L.many("boom_gate", [(-3.3, 134), (3.3, 134, 180)]); L.nest(-13, 149, 6); L.nest(13, 149, -6); L.many("jersey", [(-5.2, 149.5), (5.2, 147.6)]); L.guard(6.4, 146.4, 0); L.guard(-6.4, 140, 0); L.guard(9.8, 135, 0)
    L.bunker("bunker_large", -24, 135, 0, "static_gmg"); L.many("hbarrier_5", [(22, 136, 0), (29.2, 136, 0)])
    # headquarters
    L.put("hq_building", 0, 18, 0); L.many("flagpole", [(-7, 30), (0, 31), (7, 30)]); L.guard(-2.4, 27.2, 0); L.guard(9.6, 25.4, 0); L.inside("hq_building", 0, 18, 0, "pos_1", (2, 1, .1, 0)); L.inside("hq_building", 0, 18, 0, "pos_2", (-2, -1, .1, 0)); L.inside("hq_building", 0, 18, 0, "pos_3", (3, -3, .1, 0))
    L.put("comm_building", 24, 16, 0); L.inside("comm_building", 24, 16, 0, "pos_1", (0, 0, .1, 180)); L.put("radio_mast", 24, 0); L.put("generator", 31, 12, 90); L.put("generator", 31, 16, 90); L.many("hbarrier_5", [(-14, 29, 0), (14.6, 30.5, 0)]); L.park(-14, 22, 0, "car"); L.park(-18, 22, 0, "car"); L.park(-22.6, 21.6, 0, "mrap")
    # barracks quarter
    for u in (-58, -78, -98, -118):
        L.put("barracks", u, 106, 180); L.put("barracks", u, 66, 0); L.put("bench", u + 6.4, 92, 180, must=False); L.lamps((u + 10, 86))
    L.guard(-58, 92.4, 180); L.guard(-98, 80, 0); L.guard(-118, 92.4, 180); L.inside("barracks", -78, 106, 180, "pos_1", (0, 5, .1, 0)); L.inside("barracks", -58, 66, 0, "pos_1", (0, 5, .1, 0))
    L.put("tent_large", -142, 102, -90); L.put("tent_large", -142, 94, -90); L.put("tent_large", -142, 86, -90); L.many("table_folding", [(-130, 101, 90), (-130, 97, 90), (-130, 91, 90)], must=False); _campfire(L, -146, 70, 4); L.put("water_tower", -156, 118); L.guard(-132, 84, -90)
    # motor pool
    for k, c in enumerate(["truck"] * 5 + ["mrap"] * 4): L.park(56 + 6.8 * k, 118, 180, c)
    for k, c in enumerate(["apc"] * 4): L.park(56 + 7.6 * k, 92, 0, c)
    for k, c in enumerate(["tank"] * 4 + ["spg"] * 2 + ["aa"]): L.park(91 + 8.4 * k, 92, 0, c)
    for u in (70, 104): L.put("hangar", u, 52, 0)
    L.park(66, 52, 0, "tank"); L.park(75, 52, 0, "apc"); L.park(104, 53, 0, "tank"); L.put("warehouse", 134, 50, 0); L.put("fuel_tank", 156, 112, 0); L.put("fuel_tank", 160, 112, 0); L.put("fuel_tank", 164, 112, 0); L.many("hbarrier_5", [(152.6, 112, 90), (160, 105.2, 180)]); L.put("fuel_station", 156, 78, 90)
    L.many("tyre_stack", [(86, 44), (86, 45.6), (87.4, 45)]); L.put("cable_reel", 88, 60, 30); L.put("wreck_truck", 155, 45, 14); L.many("barrel_red", [(150.6, 60), (150.6, 61), (149.8, 60.4)]); L.guard(50, 105, 90); L.guard(120, 105, -90); L.guard(87, 68, 0); L.lamps((50, 112, -90), (86, 105, 0), (122, 105, 0), (146, 98, 90), (120, 70, 0))
    # helicopters
    for k, u in enumerate((-146, -117, -88, -59)): L.put("helipad", u, -112); L.park(u, -112, 0, "heli"); L.lamps((u - 8.4, -103.4))
    L.put("control_tower", -100, -76, 180); L.inside("control_tower", -100, -76, 180, "pos_1", (0, 0, 12.6, 0)); L.put("hangar", -134, -72, 180); L.put("fuel_tank", -80, -78, 0); L.put("fuel_tank", -76, -78, 0); L.put("tent_large", -62, -76, 180); L.guard(-100, -88, 180); L.guard(-68, -92, 180); L.guard(-134, -90, 180); L.many("crate_supply", [(-114, -80), (-114, -78.6), (-112.6, -79.4)])
    # gun line
    for u in (48, 78, 108): L.pit(u, -112, 180, "static_howitzer"); L.guard(u + 2.6, -106.6, 180); L.put("camo_net", u + 9.8 + 4.6, -103, 0, must=False); L.put("crate_supply", u + 13, -103, must=False); L.put("pallet_stack", u + 15, -103, must=False)
    L.put("ammo_bunker", 62, -84, 180); L.put("ammo_bunker", 94, -84, 180); L.put("hbarrier_5", 78, -84, 90); L.loot(70, -84, 90, "crate_ammo"); L.loot(70, -86.4, 90, "crate_ammo"); L.loot(86, -84, 90, "crate_launchers"); L.loot(86, -86.6, 90, "crate_weapons")
    # air defence, firing range, stores
    L.pit(150, -60, -90, "static_aa"); L.guard(145, -60, -90); L.pit(-154, 24, 90, "static_aa"); L.guard(-149, 24, 90)
    L.fence("hbarrier_5", [(-166, -48), (-131, -48)]); L.many("target_human", [(-162, -44.6), (-157, -44.6), (-152, -44.6), (-147, -44.6)]); L.many("target_bull", [(-142, -40), (-137, -34)]); L.many("target_steel", [(-160, -20), (-150, -24)]); L.many("sandbag_short", [(-162, 4, 180), (-157, 4, 180), (-152, 4, 180), (-147, 4, 180), (-142, 4, 180)]); L.guard(-150, 7, 180); L.put("table_folding", -138, 6)
    for k in range(5): L.put("container" if k % 2 else "container_open", 56 + 3.4 * k, 12, 0); L.put("container", 56 + 3.4 * k, 4.4, 180)
    L.put("warehouse", 92, 4, 90); L.put("warehouse", 92, -14, 90); L.scatter(["pallet", "pallet_stack", "crate_supply", "cable_reel", "concrete_pipe", "cinder_stack", "barrel"], 108, -24, 140, 24, 16); L.loot(76, 6, 90, "crate_ammo"); L.loot(76, -12, 90, "crate_medical"); L.guard(74, -3, 90)
    L.put("camo_net", -40, 0); L.loot(-41, 0, 90, "crate_weapons"); L.loot(-39, 0, 90, "crate_medical"); L.many("sandbag_wall", [(-40, 5.4, 0), (-45.4, 0, 90)]); L.put("tent_large", -60, 4, -90); L.put("tent_large", -60, -4, -90); L.put("tent_large", -76, 4, 90); L.put("tent_large", -76, -4, 90); L.guard(-68, 9.6, 0); _campfire(L, -68, -13, 4)
    # perimeter
    for u, v, a in ((-168, 140, 0), (168, 140, 0), (168, -140, 180), (-168, -140, 180), (0, -140, 180), (168, 6, -90), (-168, -10, 90)): L.tower(u, v, a)
    L.bunker("bunker_small", -20, -136, 180); L.bunker("bunker_small", 164, -100, -90, "static_at"); L.bunker("bunker_small", -164, 56, 90); L.nest(30, -136, 180, "static_hmg"); L.nest(164, 34, -90, "static_at"); L.guard(-20, -131, 180); L.guard(159, -100, -90)
    L.static(-160, 134, 0, "static_searchlight"); L.static(160, 134, 0, "static_searchlight")
    for v in (124, 98, 72, 46): L.lamps((7, v, 90), (-7, v, -90))
    L.lamps((-30, -30), (30, -40), (0, -80), (40, -90), (-30, -90)); L.spawn((-12, 112), (14, 84), (-20, 52), (36, 104), (-36, -40), (20, -60), (-100, -30), (110, -44), (-124, 30), (36, 40))
    L.drive = [((0, 152), (0, 34)), ((0, 40), (-34, 38), (-40, 86), (-128, 86)), ((0, 86), (-44, 86)), ((0, 104), (140, 104)), ((140, 104), (142, 74), (50, 74), (44, 104)), ((0, 40), (40, 30), (44, -40), (-20, -44), (-32, 34)), ((-20, -44), (-60, -94), (-148, -94)), ((44, -40), (50, -98), (110, -98)), ((44, -4), (78, -4)), ((87, 74), (87, 66))]
    L.yard = [(98, 104, 110, 46, 0), (-102, -108, 118, 34, 0), (0, 24, 60, 30, 0), (78, -104, 90, 26, 0), (-90, 86, 90, 22, 0)]; L.paved = [(98, 104, 104, 12, 0), (0, 92, 8, 116, 0), (0, 35, 30, 6, 0)]

def airfield(L):
    """1500 x 45 m runway along u at v = -120, taxiway, apron with hangars, tower."""
    L.paved = [(0, -120, 1500, 45, 0), (0, -52, 1420, 16, 0), (0, 6, 430, 102, 0)] + [(u, -78, 16, 50, 0) for u in (-702, -260, 260, 702)] + [(0, 129, 7, 176, 0)]
    for k, u in enumerate((-176, -142, -108)): L.put("hangar", u, 73, 180); L.guard(u + 14.6, 58, 180) if k < 2 else None
    L.park(-142, 73, 180, "plane"); L.put("control_tower", 34, 72, 180); L.inside("control_tower", 34, 72, 180, "pos_1", (0, 0, 12.6, 0)); L.guard(34, 62, 180); L.put("hq_building", 58, 76, 180); L.inside("hq_building", 58, 76, 180, "pos_1", (2, 1, .1, 0)); L.put("comm_building", 78, 76, 180); L.put("radio_mast", 78, 92)
    for k, u in enumerate((-470, -430, 430, 470)): L.put("aircraft_shelter", u, -20, 180); L.paved.append((u, -36, 18, 20, 0)); L.many("hbarrier_5", [(u - 12.4, -16, 90), (u + 12.4, -16, -90)])
    for u in (-470, 430): L.park(u, -21, 180, "jet"); L.guard(u + 14.8, -34, 180)
    for u in (-100, -72): L.park(u, 26, 180, "jet")
    for u in (96, 126, 156): L.put("helipad", u, 26); L.park(u, 26, 180, "heli")
    L.guard(-86, 42, 180); L.guard(112, 44, 180); L.put("fuel_tank", -206, 70, 0); L.put("fuel_tank", -211, 70, 0); L.put("fuel_tank", -216, 70, 0); L.many("hbarrier_5", [(-202, 70, 90), (-211, 77.4, 180)]); L.put("fuel_station", -250, 72, 180)
    for u in (120, 136, 152): L.put("barracks", u, 102, 180); L.guard(u, 88.6, 180) if u != 136 else None
    L.put("tent_large", 176, 84, 90); L.put("tent_large", 176, 92, 90); L.put("tent_large", 176, 100, 90); _campfire(L, 190, 90, 4); L.put("warehouse", -72, 110, 180); L.put("warehouse", -52, 110, 180); L.put("water_tower", 200, 128)
    for k, c in enumerate(("truck", "truck", "truck", "apc", "mrap", "aa")): L.park(-22 - 6.6 * k - (2 if k > 2 else 0), 78 - (0 if k < 4 else 0), 0, c) if k < 4 else L.park(16, 96 + 12 * (k - 4), 0, c)
    L.park(23.6, 106, 0, "car"); L.park(27.4, 106, 0, "car"); L.guard(-16, 88, 0)
    L.fence("fence_chainlink", [(-284, 56), (-284, 150), (284, 150), (284, 56)], [(0, 150, 7.2)]); L.put("gate_chainlink", 0, 150); L.put("checkpoint_booth", 6.4, 145, 90); L.guard(4.8, 152.4, 0); L.nest(-10.5, 157, 6); L.nest(10.5, 157, -6, "static_gmg"); L.many("jersey", [(-4.2, 162), (4.2, 158)]); L.put("boom_gate", 0, 141)
    L.tower(-279, 145, 0); L.tower(279, 145, 0); L.tower(-560, -20, 180); L.tower(560, -20, 180); L.pit(-620, -14, 180, "static_aa"); L.pit(620, -14, 180, "static_aa"); L.guard(-616, -8.8, 180); L.guard(616, -8.8, 180); L.pit(230, 80, 0, "static_aa"); L.guard(234, 74, 0)
    L.bunker("bunker_small", -800, -48, 90); L.bunker("bunker_small", 800, -48, -90); L.bunker("bunker_large", -330, -14, 180); L.bunker("bunker_large", 330, -14, 180); L.guard(-794, -42, 90); L.guard(794, -42, -90)
    L.put("camo_net", -30, 122); L.loot(-31, 122, 90, "crate_ammo"); L.loot(-29, 122, 90, "crate_weapons"); L.loot(104, 100, 90, "crate_medical"); L.loot(-88, 100, 90, "crate_launchers"); L.loot(47, 88, 90, "crate_ammo"); L.put("container", -96, 116, 5); L.put("container", -92.4, 116, 2); L.put("container_open", -100, 104, 90); L.scatter(["pallet", "crate_supply", "barrel", "cable_reel", "pallet_stack"], -130, 96, -84, 130, 7)
    L.put("wreck_truck", 240, 110, 40); L.many("target_human", [(236, 128), (240, 128), (244, 128)]); L.lamps(*[(u, 57.6, 180) for u in (-230, -160, -92, -60, 10, 86, 150, 200)], *[(5.6, v, 90) for v in (80, 104, 128)])
    L.spawn((10, 120), (-10, 104), (-120, 40), (60, 40), (190, 40), (-240, 100), (100, 130), (-400, -10), (400, -10)); L.lead = 7
    L.drive = [((0, 120), (90, 122), (166, 122)), ((0, 120), (-60, 130))]; L.yard = [(0, 100, 540, 84, 0)]

def airstrip(L):
    """Mown grass strip along u at v = -32 with a shed and two light planes; the cones stand 25 m from the centre line."""
    L.yard = [(0, -32, 580, 26, 0), (-30, 6, 90, 36, 0)]
    L.put("hangar", -46, 26, 180); L.park(-46, 26, 180, "plane"); L.park(-20, 4, 180, "plane"); L.put("garage", -68, 24, 180); L.put("cottage", 14, 30, 180); L.put("shed", 24, 30, 180); L.put("fuel_tank", -66, 12, 0); L.many("barrel_red", [(-62.6, 10), (-62.6, 11), (-62.6, 12)])
    L.many("cone", [(u, v) for u in range(-260, 261, 52) for v in (-57.4, -6.6)]); L.put("flagpole", 30, -3); L.park(4, 40, 90, "car"); L.park(-8, 24, 0, "truck"); L.guard(-46, 11, 180); L.guard(12, 24, 180); L.guard(4.6, 51, 0); L.guard(-30, 20, 180); L.many("sandbag_wall", [(6.4, 53, 0), (9.2, 52.6, -8)])
    L.loot(-60.8, 28, 90, "crate_ammo"); L.loot(20, 34.6, 0, "crate_medical"); L.put("wreck_car", 44, 26, 40); L.put("tyre_stack", 40, 20); L.put("wood_pile", 14, 37, 0); L.many("fence_wood", [(28 + 3 * k, 34) for k in range(6)]); L.spawn((-10, 12), (0, 20), (30, 4), (-90, 0)); L.drive = [((0, 58), (0, 16), (-20, 14), (-46, 8))]

def radar(L):
    L.ring_fence("fence_chainlink", -36, -32, 36, 26, [(0, 26, 6.2)]); L.put("gate_chainlink", 0, 26); L.put("radar", 0, -16, 0); L.put("comm_building", -17, -4, -90); L.inside("comm_building", -17, -4, -90, "pos_1", (0, 0, .1, 180)); L.guard(-10.6, -3.4, -90)
    L.put("barracks", 23, -12, 90); L.guard(10.6, -10.6, 90); L.many("generator", [(-8, -24, 0), (-4.6, -24, 0), (4, -24, 0)]); L.put("fuel_tank", 12, -25, 90); L.many("barrel", [(17, -23), (17.8, -23), (17.4, -24)]); L.pit(-26, -22, 135, "static_aa"); L.guard(-22.6, -18.6, 135); L.park(20, 8, 90, "truck"); L.park(20, 14.4, 90, "car"); L.park(20, 18.2, 90, "mrap", must=False)
    L.tower(-32.4, 22.4, 0); L.tower(32.4, -28.4, 180); L.nest(8.6, 32, -4); L.nest(-31, -2, 90, "static_gmg", man=False); L.put("checkpoint_booth", -5.6, 21.6, -90); L.guard(-4, 28.4, 0); L.put("camo_net", -20, 13); L.loot(-21, 13, 90, "crate_ammo"); L.loot(-19, 13, 90, "crate_launchers"); L.loot(-11, -11, 0, "crate_medical"); L.put("crate_supply", -17.4, 14.6)
    L.many("sandbag_wall", [(-4, -6, 0), (4, -6, 0), (-9, 33, 0), (-11.8, 32.6, 8)]); L.guard(0, -8.4, 0); L.lamps((5, 22, 180), (-8, 4, 0), (12, 0, 0)); L.spawn((4, 12), (-6, 8), (0, 0)); L.drive = [((0, 37), (0, 0)), ((0, 11), (12, 11))]; L.yard = [(0, -4, 64, 50, 0)]

def camp(L):
    V = L.s["var"]; m = 1 if V % 2 else -1
    _campfire(L, 0, -2, 4, 2.2); L.put("tent_small", -8.6 * m, -6, -60 * m); L.put("tent_small", -8.4 * m, 1.6, -100 * m); L.put("tent_large", 1.5 * m, -12.6, 90) if V % 3 else L.put("tent_small", 2, -10, 0); L.guard(3.0, 2.6, 30); L.guard(-4.4 * m, -4.4, -60 * m); L.guard(-13.5 * m, 6, 60 * m); L.guard(9 * m, -14.6 + (0 if V % 3 else 4), 200)
    if V % 4 == 1: L.park(13 * m, 3, 8 * m, "truck")
    else: L.park(12 * m, 5, 14 * m, "car")
    L.put("camo_net", 11.5 * m, -7.5, 10); L.loot(10.6 * m, -7.4, 90, "crate_ammo"); L.loot(12.4 * m, -7.0, 80, "crate_weapons" if V % 3 == 0 else "crate_medical"); L.put("table_folding", 12 * m, -10, 0, must=False); L.put("wood_pile", -13.6 * m, -11.6, 40 * m, must=False)
    L.scatter(["barrel", "crate_supply", "jerrycan", "cardboard_box"], -15, 7, 8, 13, 4); L.put("log_seat", 5 * m, 12, 70, must=False); L.many("sandbag_wall", [(-4.6, 15.6, 0), (4.8, 15.8, -10)], must=False); L.guard(-4.6, 13.6, 0); L.spawn((3, 8), (-3, 6)); L.drive = [((0, 19), (1, 8))]; L.yard = [(0, 0, 18, 18, 0)]

def ruin(L):
    V = L.s["var"]
    if V % 2 == 0:
        L.put("castle_ruin", 0, -6, 0); L.put("rubble_small", -18.5, -2, 80); L.put("rubble_small", 15, 13.5, 10); L.many("wall_stone", [(-14, 11, 20), (-10, 12.4, 14), (18.5, -8, 95), (18.2, -13, 80), (-8, -22, 5)])
        L.loot(4.6, 9.2, 10, "crate_ammo"); L.loot(-17.4, 5.2, 80, "crate_medical"); L.guard(-3, 9.4, 0); L.guard(16.4, 4, -90); L.guard(-20, -12, 120); L.put("wreck_car", 9, 18.6, 80); L.park(-4.5, 17.5, 60, "car"); L.spawn((0, 14), (-14, 16), (-21, 10.5))
    else:
        L.put("ruin_house", -13, 2, -90); L.put("ruin_house", 13, -2, 90); L.put("ruin_house", -2, -15, 0); L.put("rubble_small", 14, 12, 85); L.put("rubble_small", -15, -13, 10); L.put("well", 0, 0); L.many("wall_stone", [(-20, 9, 80), (-19.4, 13, 95), (20.6, 5, -85), (8, -19.4, 170), (-9, 12.6, 4), (-13, 12.4, 0)])
        L.many("grave", [(19, -14), (21, -14), (19, -17.6), (21, -17.6)]); L.loot(5.4, -11.4, 90, "crate_weapons"); L.loot(-13, 8.2, 0, "crate_medical"); L.guard(0, 4.2, 0); L.guard(6.4, -6, 90); L.guard(-7.4, -6, -90); L.put("wreck_truck", 6, 14.6, 70, must=False); L.park(-4.8, 17, 40, "car"); L.spawn((2, 9), (-4, -6), (8, 4))
    L.drive = [((0, 25), (0, 12))]; L.yard = [(0, 4, 20, 24, 0)]

def harbour(L):
    """Quay at v = -42, piers into the sea, sheds and container stacks."""
    for u in (-48, 0, 4.1, 48): L.items.append(("pier", u, -61.6, 0, "sea")); L.boxes.append((u, 61.6, 2, 20, 0.0, "pier", "obj"))
    L.put("warehouse", -56, 6, 180); L.put("warehouse", -38, 6, 180); L.put("hq_building", -10, 26, 180); L.inside("hq_building", -10, 26, 180, "pos_1", (2, 1, .1, 0)); L.guard(-10, 16.8, 180)
    for r, v in enumerate((-12, -5.4, 6, 12.6)):
        for k in range(6):
            if (r * 7 + k * 5) % 9 != 0: L.put("container_open" if (r + k) % 3 == 0 and r in (1, 2) else "container", 24 + 3.2 * k + (4 if k > 2 else 0), v, 0 if r < 2 else 180)                # open ones face the lane
    L.many("fuel_tank", [(62, 14, 0), (66.4, 14, 0)]); L.many("boat_row", [(-66, -34, 20), (-62, -34, 14), (20, -36, 80)]); L.scatter(["pallet_stack", "pallet", "crate_supply", "barrel", "cable_reel"], -30, -34, 18, -10, 16); L.scatter(["pallet_stack", "crate_supply", "barrel"], 24, -36, 66, -22, 7)
    L.park(8, 4, 0, "truck"); L.park(14, 4, 0, "truck"); L.park(-24, 30, 0, "car"); L.park(-28, 30, 0, "car"); L.tower(68.6, -36, 180); L.nest(-22, -37.6, 180); L.loot(-46.8, -10, 0, "crate_weapons"); L.loot(-29, 12, 90, "crate_ammo"); L.loot(46, -18.6, 0, "crate_launchers"); L.guard(0, -36, 180); L.guard(20, 20, 0); L.guard(-60, -12, 180); L.guard(4.6, 38, 0)
    L.fence("fence_chainlink", [(-72, -30), (-72, 38), (72, 38), (72, -30)], [(0, 38, 8)]); L.lamps(*[(u, -39, 180) for u in (-68, -34, 12, 34)], (6, 32, 90), (-20, 14, 0), (20, 26, 0)); L.spawn((-4, 8), (0, -20), (-20, -6), (40, 24)); L.paved = [(0, -30, 146, 22, 0), (4, 6, 26, 66, 0)]; L.yard = [(0, 2, 138, 66, 0)]; L.drive = [((0, 42), (0, -30)), ((-60, -14), (60, -20)), ((0, 15), (-20, 15), (-26, 23))]

def roadblock(L):
    """Straddles a main road that runs along v (8 m wide, centred). Barriers along both edges leave a lane 5.6 m wide for traffic, closed by a boom."""
    V = L.s["var"]; m = 1 if V % 2 else -1
    L.put("boom_gate", 1.48 * m, 0, 180 if m > 0 else 0); L.put("checkpoint_booth", 6.0 * m, 2.6, 90 * m)
    for sv in (-1, 1):
        for q in (6.5, 9.7): L.put("jersey", 3.3, sv * q, 90); L.put("jersey", -3.3, sv * q, 90)
        L.put("jersey", -3.9 * sv, sv * 14.4, 62 * sv); L.put("jersey", 4.5 * sv, sv * 19.4, 28)
    L.nest(7.8 * m, 11, 0); L.nest(-7.8 * m, -11, 180, "static_hmg" if V % 3 else "static_gmg")
    L.fence("razorwire", [(7.4 * m, -.8), (19.4 * m, -.8)]) if m > 0 else L.fence("razorwire", [(-19.4, -.8), (-7.4, -.8)]); L.many("hedgehog", [(-5.2 * m, 2.6), (-7.4 * m, 1.9), (-9.8 * m, 2.7)])
    L.park(-10.0 * m, -2.4, -90 * m, ("mrap", "apc", "car")[V % 3]); L.put("tent_small", 13.6 * m, -7.6, 0); _campfire(L, 14 * m, 5.0, 3); L.many("barrel", [(6.6 * m, -4), (6.6 * m, -4.8)]); L.put("sandbag_wall", -6.6 * m, 7.6, 0); L.put("sandbag_wall", 6.8 * m, -8.4, 180); L.loot(9.4 * m, -5, 90, "crate_ammo"); L.put("generator", 9.8 * m, 2.2, 0, must=False); L.put("lamp_post", 5.6 * m, 5.6, 90 * m); L.put("road_sign", 5.2 * m, 24, 0); L.put("road_sign", -5.2 * m, -24, 180)
    L.guard(5.0 * m, -1.9, 0); L.guard(-5.0 * m, 4.2, 0); L.guard(11.6 * m, 6.6, 90 * m); L.guard(-6.4 * m, -6.6, 180); L.spawn((12 * m, -3.2), (-9 * m, 5)); L.gate_uv = (0.0, 27.0); L.yard = [(9 * m, -1, 16, 20, 0), (-8 * m, -3, 10, 14, 0)]

def extraction(L): pass

BUILD = dict(prison=prison, mortar=mortar, comms=comms, depot_ammo=depot_ammo, depot_vehicle=depot_vehicle, base_minor=base_minor, base_major=base_major, airfield=airfield, airstrip=airstrip, radar=radar, camp=camp, ruin=ruin,
             harbour=harbour, roadblock=roadblock, extraction=extraction)

def build(s, seed=0):
    L = Site(s, seed + sum(map(ord, s["id"])) * 17); BUILD[s["tpl"]](L); return L

if __name__ == "__main__":
    import sys
    from PIL import Image, ImageDraw
    from sitepick import KINDS
    for tpl in sys.argv[1:] or BUILD:
        kind, var = (tpl.split(":") + ["0"])[:2]; w, d = KINDS[kind][1:3] if kind in KINDS else (50, 56)
        L = build(dict(kind="airfield" if kind == "airstrip" else kind, tpl=kind, id=kind + "_0", x=0.0, z=0.0, yaw=0.0, w=w, d=d, var=int(var)))
        if L.bad: print(tpl, "CLASHES", L.bad)
        k = min(14.0, 1700 / max(w, d)); im = Image.new("RGB", (int((w + 14) * k), int((d + 60 if kind == "harbour" else d + 14) * k)), (128, 142, 92)); D = ImageDraw.Draw(im); T = lambda u, v: ((u + w / 2 + 7) * k, (d / 2 + 7 - v) * k)
        def quad(u, v, w_, d_, a): r = math.radians(a); c, s = math.cos(r), math.sin(r); return [T(u + x * c - y * s, v + x * s + y * c) for x, y in ((-w_ / 2, -d_ / 2), (-w_ / 2, d_ / 2), (w_ / 2, d_ / 2), (w_ / 2, -d_ / 2))]
        for q in L.yard: D.polygon(quad(*q), fill=(150, 138, 104))
        for q in L.paved: D.polygon(quad(*q), fill=(120, 120, 122))
        for q in L.drive: D.line([T(*p) for p in q], fill=(172, 158, 120), width=int(4.5 * k))
        for n, u, v, a, dy in sorted(L.items, key=lambda i: i[0] == "camo_net"):
            f = FOOT[n]; p = quad(u, v, f[0], f[1], a); col = (150, 70, 60) if n in BUILDINGS else (60, 60, 60) if n in FENCES else (90, 110, 60) if n == "camo_net" else (190, 170, 90)
            D.polygon(p, fill=None if n == "camo_net" else col, outline=(0, 0, 0)); r = math.radians(a); D.line([T(u, v), T(u - math.sin(r) * f[1] / 2, v + math.cos(r) * f[1] / 2)], fill=(255, 255, 0))
            if f[0] * f[1] > 5 and k > 3: D.text(T(u - 2, v + .5), n, fill=(255, 255, 255))
        for u, v, dy, a, c in L.slots["park"]: q = VEHICLE[c]; D.polygon(quad(u, v, q[0], q[1], a), outline=(0, 60, 255)); D.text(T(u - 1, v), c, fill=(0, 40, 200)); r = math.radians(a); D.line([T(u, v), T(u - math.sin(r) * q[1] / 2, v + math.cos(r) * q[1] / 2)], fill=(0, 60, 255))
        for u, v, dy, a, c in L.slots["static"]: q = STATIC[c]; D.polygon(quad(u, v, q, q, a), fill=(255, 120, 0)); r = math.radians(a); D.line([T(u, v), T(u - math.sin(r) * 3, v + math.cos(r) * 3)], fill=(255, 120, 0), width=2)
        for u, v, dy, a, c in L.slots["loot"]: q = FOOT[c]; D.polygon(quad(u, v, q[0], q[1], a), fill=(255, 0, 255))
        for u, v, dy, a, c in L.slots["guard"]: x, y = T(u, v); D.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 0, 0) if c == "ground" else (255, 255, 255)); r = math.radians(a); D.line([(x, y), T(u - math.sin(r) * 2.4, v + math.cos(r) * 2.4)], fill=(255, 0, 0))
        for u, v in L.slots["spawn"]: x, y = T(u, v); D.ellipse([x - 3, y - 3, x + 3, y + 3], outline=(0, 255, 255))
        if os.environ.get("SHEETS"): im.save(os.path.join(os.environ["SHEETS"], f"site_{kind}_{var}.png"))
        print(tpl, "objects", len(L.items), {k_: len(v_) for k_, v_ in L.slots.items() if v_})
