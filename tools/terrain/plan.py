"""The plan: settlements, roads, sites, access tracks and town streets, all on the 15 m planning grid."""
from common import *
from places import *
import roadnet as R
from sitepick import *
import sites as SI
import runways as RW
from occupancy import Occ, SITE

EDGE_TYPE = dict(airfield="side", base_major="side", base_minor="side", harbour="side", prison="track")

def gate_point(s, out=0.0):
    """World position of a site's gate, moved `out` metres outwards."""
    u, v = s["layout"].gate_uv; return to_world(s["x"], s["z"], s["yaw"], u, v + out)

def make_places(H, S, rd, riv, lakes):
    """Planning rasters, settlements, the large airfield and the stream lines. The streams in H and rd are led round the airfield."""
    air = pick_airfields(Picker(planning(H, S, rd, lakes), [], None, None)); riv = RW.divert(H, rd, riv, air); P = planning(H, S, rd, lakes); return P, settlements(P, [air] + RW.corridors(air)), air, riv

def make_plan(P, T, air, H):
    N = R.trunk_roads(P, T, [air]); N.tidy(); fp = forest_potential(P, T); pk = Picker(P, T, N, fp); pk.sites = [air]; choose_sites(pk); log("sites picked", len(pk.sites))
    for k, s in enumerate(pk.sites): s["layout"] = SI.build(s, k)
    access(pk); N.drop_stubs(); N.relax(H); log("crossings joined:", N.planarize(), "parallel stretches rerouted:", N.unhug()); N.planarize(); log("neighbouring junctions merged:", N.collapse()); N.drop_stubs(); N._paint(N.edges[0]["pts"]); pk.roads(); pick_roadblocks(pk)
    for k, s in enumerate(pk.sites):
        if s["kind"] == "roadblock": s["layout"] = SI.build(s, k)
    for s in pk.sites:
        if s["layout"].bad: log("template clash", s["id"], s["layout"].bad)
        if s["kind"] == "roadblock": s["gate"] = tuple(map(float, s["layout"].world(*s["layout"].gate_uv)))
        d = N.nearest(*s["gate"])[2]
        if d > (8 if s["kind"] == "roadblock" else 1.0): log("GATE NOT ON ROAD", s["id"], round(d, 1))
    return N, fp, pk

def access(pk):
    """A road from every gate to the network, keeping out of all pads; then a few tracks that open up the hills."""
    N = pk.N
    for s in pk.sites:
        if s["kind"] != "airfield" or s["tpl"] == "airstrip": N.reserve(s, 14.0 if s["kind"] != "harbour" else 6.0)
    order = sorted(pk.sites, key=lambda s: dict(airfield=0, harbour=0, base_major=1, base_minor=2, prison=3).get(s["kind"], 4))
    for s in order:
        L = s["layout"]; lead = {"airfield": 30, "harbour": 16}.get(s["tpl"], 26.0)
        if s["kind"] == "extraction":                                 # any side will do: leave towards the nearest road
            e, v, d = N.nearest(s["x"], s["z"]); q = N.edges[e]["pts"][v]; a = norm_yaw(yaw_of(q[0] - s["x"], q[1] - s["z"]) - s["yaw"]); r = math.radians(a); L.gate_uv = (-math.sin(r) * 58, math.cos(r) * 58); g = L.world(*L.gate_uv); o = L.world(-math.sin(r) * 96, math.cos(r) * 96)
        else: g = gate_point(s); o = gate_point(s, lead)
        typ = "track" if s["tpl"] == "airstrip" else EDGE_TYPE.get(s["kind"], "track")
        s["gate"] = (float(g[0]), float(g[1])); N.add_gate(*g)
        # corridor: free the cells right in front of the gate
        for t in np.linspace(0, 1, 6): j, i = R.rcell(g[0] + (o[0] - g[0]) * t, g[1] + (o[1] - g[1]) * t); N.block[j, i] = False
        e, v, d = N.nearest(*o)
        if d < 30:                                                   # already at a road
            a = N.split(e, v); N.add(np.array([N.nodes[a], o, g]) if math.hypot(N.nodes[a][0] - g[0], N.nodes[a][1] - g[1]) > 34 else np.array([N.nodes[a], g]), typ, a, None, sigma=9.0, site=s["id"]); continue
        r = N.route(o, None, typ, wander=1.0)
        if not r: log("no access for", s["id"]); a = N.split(e, v); N.add(np.array([N.nodes[a], o, g]), typ, a, None, site=s["id"]); continue
        r = [k for k in r if min(math.hypot(*(N.edges[k]["pts"][q] - o)) for q in (0, -1)) < 1] or r
        # the routed stretch starts at o: extend it to the gate with a straight lead
        E = N.edges[r[0]] if math.hypot(*(np.array(N.edges[r[0]]["pts"][0]) - o)) < 1 else N.edges[r[-1]]; p = E["pts"]; end = "a" if math.hypot(*(p[0] - o)) < math.hypot(*(p[-1] - o)) else "b"; p = p if end == "a" else p[::-1]
        ld = np.linspace(0, 1, max(3, int(lead / 7)))[:-1, None] * (np.array(o) - g) + g; q = np.vstack([ld, p]); m = min(len(q), len(ld) + 9); q[:m] = smooth_line(np.vstack([q[:m]]), 9.0, 5.0)[np.linspace(0, len(smooth_line(q[:m], 9.0, 5.0)) - 1, m).round().astype(int)]
        q = resample_line(q, 9.0); N.nodes[E[end]] = [float(q[0][0]), float(q[0][1])]; E["pts"] = q if end == "a" else q[::-1]; E["site"] = s["id"]; N._cat = None
    # hill tracks: link dead ends and lonely places across the woods
    ends = [k for k, c in enumerate(np.bincount([n for e in N.edges for n in (e["a"], e["b"])], minlength=len(N.nodes))) if c == 1]
    pts = [N.nodes[k] for k in ends if abs(N.nodes[k][0]) < HALF - 60 and abs(N.nodes[k][1]) < HALF - 60]; made = 0
    for q, a in enumerate(pts):
        for b in pts[q + 1:]:
            d = math.hypot(a[0] - b[0], a[1] - b[1])
            if not 500 < d < 2300 or made >= 14: continue
            D = N.dist_from(N.attach(*a)); e, v, dd = N.nearest(*b); L = min(D.get(N.edges[e]["a"], 1e9), D.get(N.edges[e]["b"], 1e9))
            if L > 2.6 * d + 900 and hash01(int(a[0]), int(b[1]), 77) < .7 and N.route(tuple(a), tuple(b), "track", reuse=.45): made += 1
    log("access done, extra tracks", made)

def summary(N):
    return {t: round(sum(line_len(e["pts"]) for e in N.edges if e["type"] == t) / 1000, 1) for t in R.WIDTH}
