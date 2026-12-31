"""Exports our hand-made site layouts (tools/terrain/sites.py) in local coordinates, for the map importer to place on any land.
    bpython tools/importer/make_templates.py        -> src/importer/site_templates.json
Local frame: u = right, v = towards the gate, angles counter-clockwise, 0 = facing the gate side. Slot heights: metres above the ground
right there, or [u0, v0, h] = h above the ground under the building that stands at u0, v0."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "../terrain"))
import sites as SI
from sitepick import KINDS

def apron(L):
    """Parking for aircraft beside a runway that already exists. The runway lies along u beyond the back edge (v = -d/2), the gate is in front."""
    L.paved = [(-6, -20, 156, 62, 0)]
    for u in (-66, -38): L.put("aircraft_shelter", u, 25, 180); L.park(u, 24, 180, "jet"); L.paved.append((u, 14, 18, 10, 0))
    L.put("hangar", -6, 27, 180); L.park(-6, 26, 180, "plane"); L.paved.append((-6, 14, 24, 8, 0)); L.put("control_tower", 22, 28, 180); L.inside("control_tower", 22, 28, 180, "pos_1", (0, 0, 12.6, 0)); L.put("comm_building", 34, 27, 180); L.put("radio_mast", 42, 27)
    L.park(-58, -24, 180, "jet"); L.park(-32, -24, 180, "jet"); L.park(-6, -24, 180, "plane")
    for u in (24, 52): L.put("helipad", u, -24); L.park(u, -24, 180, "heli")
    for k, c in enumerate(("truck", "truck", "mrap", "aa")): L.park(52 + 7.2 * k, 22, 180, c)
    L.put("fuel_tank", 79, 0, 0); L.put("fuel_tank", 74.6, 0, 0); L.many("hbarrier_5", [(70.6, 0, 90), (77, 7.4, 0)]); L.many("barrel_red", [(76, -6), (77, -6), (78, -6.2)])
    L.fence("fence_chainlink", [(-88, 12), (-88, 50), (88, 50), (88, 12)], [(8, 50, 6.2)]); L.put("gate_chainlink", 8, 50); L.put("checkpoint_booth", 13.8, 45.6, 90); L.guard(12.4, 53, 0); L.nest(-1.5, 56, 6); L.nest(17.5, 56, -6, "static_gmg")
    L.tower(-84, 46, 0); L.tower(84, 46, 0); L.pit(84, -36, 180, "static_aa"); L.guard(75, -31, 180); L.put("tent_large", 62, 41, 90); L.put("tent_large", 74, 41, 90); L.put("camo_net", -84, -6); L.loot(-85.4, -6, 90, "crate_ammo"); L.loot(-83.6, -6, 90, "crate_launchers"); L.loot(-81.8, -6, 90, "crate_medical"); L.loot(38.4, 34, 0, "crate_weapons")
    L.guard(-52, 8, 180); L.guard(-22, 10, 180); L.guard(10, 12, 180); L.guard(38, -10, 180); L.guard(-20, -44, 180); L.guard(40, -44, 180); L.guard(66, 14, 180); L.lamps((-52, 13, 180), (-22, 13, 180), (12, 14, 180), (46, 14, 180), (2, 42, 180)); L.spawn((-24, 40), (4, 14), (30, 14), (-50, 42), (56, 6), (-70, 0))
    L.gate_uv = (8.0, 60.0); L.drive = [((8, 60), (8, 38), (12, 8)), ((8, 38), (60, 34))]; L.yard = [(0, 26, 172, 46, 0)]
KINDS["apron"] = (1, 180, 104, .012); SI.BUILD["apron"] = apron

WANT = dict(prison=4, base_major=1, base_minor=2, mortar=4, comms=2, depot_ammo=3, depot_vehicle=4, camp=4, radar=1, ruin=2, roadblock=6, airstrip=1, apron=1)
r2 = lambda v: [r2(q) for q in v] if isinstance(v, (list, tuple)) else (round(float(v), 2) if not isinstance(v, str) else v)
out = []
for tpl, n in WANT.items():
    for var in range(n):
        w, d = KINDS[tpl][1:3]; L = SI.build(dict(kind="airfield" if tpl in ("airstrip", "apron") else tpl, tpl=tpl, id="%s_%d" % (tpl, var), x=0.0, z=0.0, yaw=0.0, w=w, d=d, var=var)); assert not L.bad, (tpl, var, L.bad)
        o = dict(tpl=tpl, kind=L.kind, w=w, d=d, grade=KINDS[tpl][3], gate=r2(L.gate_uv), lead=float(getattr(L, "lead", 4.4)), items=[r2(i) for i in L.items], paved=r2(L.paved), yard=r2(L.yard), drive=[r2(q) for q in L.drive])
        for k in ("park", "static", "guard", "loot", "spawn"): o[k] = r2(L.slots[k])
        if hasattr(L, "cells"): o["cells"] = r2(L.cells); o["yard_uv"] = r2(L.yard_uv)
        out.append(o)
names = sorted({i[0] for o in out for i in o["items"]}); num = {n: k for k, n in enumerate(names)}
for o in out: o["items"] = [[num[i[0]]] + i[1:4] for i in o["items"]]
p = os.path.join(HERE, "../../src/importer/site_templates.json"); json.dump({"names": names, "sites": out}, open(p, "w"), separators=(",", ":")); print(len(out), "templates", os.path.getsize(p) // 1024, "KB", {o["tpl"] + str(i): len(o["items"]) for i, o in enumerate(out)})
