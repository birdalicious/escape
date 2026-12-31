class_name RoadGraph
extends RefCounted
## The road network: nearest-point queries and routes as polylines.

class Net extends AStar2D:
	var cost := {}
	func _compute_cost(a: int, b: int) -> float: return cost.get(a * 100000 + b, get_point_position(a).distance_to(get_point_position(b)))
	func _estimate_cost(a: int, b: int) -> float: return get_point_position(a).distance_to(get_point_position(b)) * 0.8

const CELL := 160.0
var nodes: PackedVector2Array = PackedVector2Array(); var edges: Array[Dictionary] = []; var net := Net.new(); var by := {}; var seg := {}     # by: a*100000+b -> edge index

func setup(js: Dictionary) -> void:
	for n: Array in js.get("nodes", []): nodes.append(Vector2(n[0], n[1])); net.add_point(nodes.size() - 1, nodes[-1])
	for e: Dictionary in js.get("edges", []):
		var pts := PackedVector2Array(); for p: Array in e.pts: pts.append(Vector2(p[0], p[1]))
		var ln := 0.0; for i in pts.size() - 1: ln += pts[i].distance_to(pts[i + 1])
		var i := edges.size(); edges.append({"a": int(e.a), "b": int(e.b), "type": e.type, "w": float(e.width), "pts": pts, "len": ln}); var k: float = ln * {"main": 1.0, "side": 1.25, "track": 1.9}.get(e.type, 1.3)
		var a := int(e.a); var b := int(e.b); if a == b: continue
		if not by.has(a * 100000 + b) or edges[by[a * 100000 + b]].len > ln: by[a * 100000 + b] = i; by[b * 100000 + a] = i; net.cost[a * 100000 + b] = k; net.cost[b * 100000 + a] = k; net.connect_points(a, b)
		for j in pts.size() - 1:
			var m := (pts[j] + pts[j + 1]) * 0.5; var c := Vector2i(floori(m.x / CELL), floori(m.y / CELL)); if not seg.has(c): seg[c] = []
			seg[c].append([i, j])

## {edge, seg, t, p, d} of the closest road point within r metres, or {}.
func nearest(p: Vector3, r := 1200.0) -> Dictionary:
	var q := Vector2(p.x, p.z); var c := Vector2i(floori(q.x / CELL), floori(q.y / CELL)); var best := {}; var bd := r; var ring := 0
	while ring * CELL < bd + CELL and ring < 12:
		for z in range(c.y - ring, c.y + ring + 1): for x in range(c.x - ring, c.x + ring + 1):
			if maxi(absi(x - c.x), absi(z - c.y)) != ring: continue
			for s: Array in seg.get(Vector2i(x, z), []):
				var pts: PackedVector2Array = edges[s[0]].pts; var a := pts[s[1]]; var b := pts[s[1] + 1]; var n := Geometry2D.get_closest_point_to_segment(q, a, b); var dd := n.distance_to(q)
				if dd < bd: bd = dd; best = {"edge": s[0], "seg": s[1], "p": n, "d": dd}
		ring += 1
	return best

## Road route between two world points as a polyline (excluding the legs to and from the road). Empty when no road is close.
func route(from: Vector3, to: Vector3) -> PackedVector2Array:
	var a := nearest(from); var b := nearest(to); var out := PackedVector2Array(); if a.is_empty() or b.is_empty(): return out
	if a.edge == b.edge:
		var pts: PackedVector2Array = edges[a.edge].pts; out.append(a.p)
		if a.seg < b.seg: for i in range(a.seg + 1, b.seg + 1): out.append(pts[i])
		else: for i in range(a.seg, b.seg, -1): out.append(pts[i])
		out.append(b.p); return out
	var best := INF; var bp: PackedInt64Array; var be := [0, 0]; var ea: Dictionary = edges[a.edge]; var eb: Dictionary = edges[b.edge]
	for na: int in [ea.a, ea.b]: for nb: int in [eb.a, eb.b]:
		var path := net.get_id_path(na, nb) if na != nb else PackedInt64Array([na]); if path.is_empty(): continue
		var cost := _along(a, na) + _along(b, nb); for i in path.size() - 1: cost += net._compute_cost(path[i], path[i + 1])
		if cost < best: best = cost; bp = path; be = [na, nb]
	if best == INF: return out
	out.append(a.p); _leg(a, be[0], out, false)
	for i in bp.size() - 1:
		var ei: int = by[bp[i] * 100000 + bp[i + 1]]; var pts: PackedVector2Array = edges[ei].pts.duplicate(); if edges[ei].a != bp[i]: pts.reverse()
		for j in range(1, pts.size()): out.append(pts[j])
	var tail := PackedVector2Array(); _leg(b, be[1], tail, false); tail.reverse(); for q in tail: out.append(q)
	out.append(b.p); return out

func _along(h: Dictionary, node: int) -> float:
	return (h.p as Vector2).distance_to(nodes[node]) * 1.1

func _leg(h: Dictionary, node: int, out: PackedVector2Array, _r: bool) -> void:
	var e: Dictionary = edges[h.edge]; var pts: PackedVector2Array = e.pts
	if node == e.a: for i in range(h.seg, -1, -1): out.append(pts[i])
	else: for i in range(h.seg + 1, pts.size()): out.append(pts[i])

static func length(p: PackedVector2Array) -> float:
	var l := 0.0; for i in p.size() - 1: l += p[i].distance_to(p[i + 1])
	return l

## Point `s` metres along a polyline and its direction.
static func at(p: PackedVector2Array, s: float) -> Array:
	for i in p.size() - 1:
		var l := p[i].distance_to(p[i + 1]); if s <= l or i == p.size() - 2: return [p[i].lerp(p[i + 1], clampf(s / maxf(l, 0.01), 0.0, 1.0)), (p[i + 1] - p[i]).normalized(), i]
		s -= l
	return [p[0] if p.size() else Vector2.ZERO, Vector2.UP, 0]
