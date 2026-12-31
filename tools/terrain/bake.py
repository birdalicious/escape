"""Bakes the map gloopnarus (docs/TERRAIN_SPEC.md) from nothing but this code and its seed.

    bpython bake.py                                 everything, into assets/terrain/gloopnarus
    bpython bake.py --cache DIR                     also keeps the state after every step in DIR
    bpython bake.py --cache DIR --from cover        takes up again at a step (land plan towns terrain cover plants export map)
    bpython bake.py --cache DIR --from map --to map
    bpython bake.py --out DIR                       writes somewhere else

Slot heights inside buildings come from the finished models (assets/models/structures); bake again when those change. Then run validate.py.
"""
import argparse, os, pickle, sys
from common import *
import landform, plan, towns as TW, rural, runways, stamp, cover, trees, export, mapdraw
from places import PR
from occupancy import Occ, SITE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.normpath(os.path.join(HERE, "..", "..", "assets", "terrain", "gloopnarus"))

def step_land(C):
    """Hills, valleys, rivers, lakes and the sea floor."""
    e = landform.run_erosion(); C["H0"], C["S"], C["riv"], C["rd"], C["lakes"] = landform.finish(landform.valley_floors(e), 4096)

def step_plan(C):
    """Settlements, road network, military sites and their layouts."""
    P, T, air, C["riv"] = plan.make_places(C["H0"], C["S"], C["rd"], C["riv"], C["lakes"]); N, fp, pk = plan.make_plan(P, T, air, C["H0"]); C.update(P=P, T=T, N=N, fp=fp, sites=pk.sites); log("road km before streets", plan.summary(N))

def step_towns(C):
    """Streets, houses, yards; farms and the power line in the country."""
    P, T, N, sites = C["P"], C["T"], C["N"], C["sites"]; block = np.zeros((PR, PR), bool); X, Z = np.meshgrid(axis(PR), axis(PR)); occ = Occ(150000)
    for s in sites: u, v = to_local(s["x"], s["z"], s["yaw"], X, Z); block |= (np.abs(u) < s["w"] / 2 + 18) & (np.abs(v) < s["d"] / 2 + 18); occ.add(s["x"], s["z"], s["w"] + 8, s["d"] + 8, s["yaw"], SITE)
    block |= runways.zone_dist(X, Z, sites) < 12
    for s in sites:
        for b in runways.zones(s) if runways.has_runway(s) else (): occ.add(*b[:5], SITE)
    TT = [TW.build_town(s, P, N, occ, block, k) for k, s in enumerate(T)]; N.tidy(); N.collapse(); log("streets", plan.summary(N), "corners rounded", N.round_corners(), "respaced", N.respace()); occ.roads(N.edges)
    for t in TT: TW.fill_town(t)
    N.tidy(); N.respace(); occ.roads(N.edges)
    for t in TT: TW.furnish_town(t)
    C["R"] = rural.plan_rural(P, T, N, occ, sites, C["fp"]); TT.append(C["R"]); C.update(towns=TT, occ=occ); log("towns", sum(len(t.items) + sum(len(s["layout"].items) for s in t.sites) for t in TT), "objects")

def step_terrain(C):
    """Cut and fill for roads, pads and houses; small banks for the piers. The heights are final (and quantised) from here on."""
    H = stamp.build_terrain(C["H0"], C["N"], C["sites"], C["towns"]); rural.place_piers(H, C["T"], C["occ"], C["sites"], C["R"]); q, lo, hi, C["H"] = export.quantise(H); C["q"] = (q, lo, hi); stamp.prune_parking(C["H"], C["sites"], C["towns"])

def step_cover(C):
    """Road distances, yards, fields, woods, rock and sand."""
    C["layers"] = cover.road_layers(C["N"], C["sites"], C["towns"]); C["cover"] = cover.land_cover(C["H"], C["S"], C["P"], C["T"], C["N"], C["fp"], C["sites"], C["towns"], C["riv"], C["rd"], C["lakes"], C["layers"], [C["R"].powerline])

def step_plants(C):
    """Poles, signs, hay, boulders, dead wood; then all trees and bushes."""
    side = rural.dress(C["H"], C["cover"], C["N"], C["T"], C["occ"], C["sites"], C["towns"], C["R"], C["lakes"], C["cover"]); C["plants"] = trees.grow(C["H"], C["cover"], C["layers"], C["N"], C["occ"], C["sites"], C["towns"], C["lakes"], side)

def step_export(C):
    """All data files."""
    out = C["out"]; p = lambda f: os.path.join(out, f); q, lo, hi = C["q"]; q.tofile(p("height.bin")); H = C["H"]; C["ground"] = cover.write_ground(C["cover"], p("ground.bin")); C["ids"] = cover.write_roads(C["cover"], C["layers"], p("roads.bin"))[..., 3].copy()
    n, by = trees.write_trees(C["plants"], H, out); rows = export.write_objects(H, C["sites"], C["towns"], C["R"], p("objects.json")); export.write_roads(C["N"], p("roads.json")); locs = export.write_locations(H, C["N"], C["sites"], C["towns"], C["R"], C["occ"], C["lakes"], p("locations.json"))
    big = next(l for l in locs if l["kind"] == "base_major"); export.write_meta(lo, hi, C["lakes"], trees.SPECIES, big["slots"]["spawn"][0], export.hills(H, locs), p("meta.json")); log("exported", len(rows), "objects", len(locs), "locations", plan.summary(C["N"]))

def step_map(C):
    """The paper map."""
    mapdraw.draw_map(C["H"], C["ground"], C["ids"], C["N"], C["sites"], C["towns"], C["R"], C["riv"], C["lakes"], C["plants"], os.path.join(C["out"], "map.png"))

STEPS = ["land", "plan", "towns", "terrain", "cover", "plants", "export", "map"]

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("--out", default=OUT); a.add_argument("--cache"); a.add_argument("--from", dest="start", choices=STEPS, default="land"); a.add_argument("--to", dest="stop", choices=STEPS, default="map"); a = a.parse_args()
    i0, i1 = STEPS.index(a.start), STEPS.index(a.stop); C = {}
    if i0:
        if not a.cache: sys.exit("--from needs --cache")
        with open(os.path.join(a.cache, f"{i0 - 1}_{STEPS[i0 - 1]}.pkl"), "rb") as f: C = pickle.load(f)
        log("state loaded")
    C["out"] = new = os.path.join(a.out, ".baking"); os.makedirs(new, exist_ok=True); [os.remove(os.path.join(new, f)) for f in os.listdir(new)]
    for k in range(i0, i1 + 1):
        t = time.time(); globals()["step_" + STEPS[k]](C); log(f"=== {STEPS[k]} done in {time.time() - t:.1f} s")
        if a.cache and STEPS[k] != "map":
            os.makedirs(a.cache, exist_ok=True)
            with open(os.path.join(a.cache, f"{k}_{STEPS[k]}.pkl"), "wb") as f: pickle.dump(C, f, 4)
    for f in sorted(os.listdir(new)): os.replace(os.path.join(new, f), os.path.join(a.out, f))      # finished files replace the old ones in one go: the game may be reading them
    os.rmdir(new); log("baked into", a.out)

if __name__ == "__main__": main()
