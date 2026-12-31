class_name RoadNet
extends RefCounted
## Builds one connected road graph out of loose pieces of road.

const WIDTH := {"main": 8.0, "side": 5.6, "track": 3.6}
var nodes := PackedVector2Array(); var edges: Array[Dictionary] = []       # {a, b, type, w, pts, new}
var loose: Array[Dictionary] = []                                          # drawn, but not part of the graph
var stats := {}
var _jp := PackedVector2Array(); var _jn := PackedInt32Array(); var _grid := {}; var _segs: Array[Array] = []; var _at: Array[PackedInt32Array] = []; var _snap := 1.6

## pieces: [{pts: PackedVector2Array of its ends, type, w}]
func build(pieces: Array, snap := 1.6) -> void:
	_snap = snap; var seen := {}
	for p: Dictionary in pieces:
		var pts: PackedVector2Array = p.pts; var j := PackedInt32Array(); if pts.size() < 2: continue
		if p.get("line", false) or pts.size() == 2:
			for i in pts.size(): j.append(_joint(pts[i]))
			for i in j.size() - 1: _seg(j[i], j[i + 1], p.type, p.w, seen, false)
		else:
			var c := _joint(_middle(pts)); for q in pts: _seg(c, _joint(q), p.type, p.w, seen, true)
	# an arm of a junction belongs to the road that goes on from it
	for s in _segs:
		if not s[4]: continue
		var o: int = s[1] if _at[s[0]].size() > 2 else s[0]
		for k in _at[o]: if not _segs[k][4]: s[2] = _segs[k][2]; s[3] = _segs[k][3]
	_chains(); stats = {"pieces": pieces.size(), "joints": _jp.size(), "nodes": nodes.size(), "edges": edges.size()}

func _middle(p: PackedVector2Array) -> Vector2:
	var c := Vector2.ZERO; for q in p: c += q
	c /= p.size(); if p.size() != 3: return c
	var best := 2.0; var k := 0                            # a T: the middle lies on the road that runs straight on
	for i in 3: var d := (p[(i + 1) % 3] - c).normalized().dot((p[(i + 2) % 3] - c).normalized()); if d < best: best = d; k = i
	return Geometry2D.get_closest_point_to_segment(p[k], p[(k + 1) % 3], p[(k + 2) % 3])

func _joint(p: Vector2) -> int:
	var c := Vector2i(floori(p.x / _snap), floori(p.y / _snap)); var best := -1; var bd := _snap
	for z in range(c.y - 1, c.y + 2): for x in range(c.x - 1, c.x + 2):
		for i: int in _grid.get(Vector2i(x, z), []): var d := (_jp[i] / _jn[i]).distance_to(p); if d < bd: bd = d; best = i
	if best >= 0: _jp[best] += p; _jn[best] += 1; return best
	if not _grid.has(c): _grid[c] = []
	_grid[c].append(_jp.size()); _jp.append(p); _jn.append(1); _at.append(PackedInt32Array()); return _jp.size() - 1

func _seg(a: int, b: int, type: String, w: float, seen: Dictionary, arm: bool) -> void:
	if a == b: return
	var k := Vector2i(mini(a, b), maxi(a, b)); if seen.has(k): return
	seen[k] = true; _at[a].append(_segs.size()); _at[b].append(_segs.size()); _segs.append([a, b, type, w, arm])

func _pos(j: int) -> Vector2: return _jp[j] / _jn[j]

func _chains() -> void:
	# short stretches of another kind between two alike count as the longer one
	var done := PackedByteArray(); done.resize(_segs.size()); var node := {}
	var ends := func(j: int) -> bool: return _at[j].size() != 2 or _segs[_at[j][0]][2] != _segs[_at[j][1]][2]
	for pass_ in 2:
		for s0 in _segs.size():
			if done[s0]: continue
			var s := _segs[s0]; var j: int = -1
			if pass_ == 0:
				if ends.call(s[0]): j = s[0]
				elif ends.call(s[1]): j = s[1]
				else: continue
			else: j = s[0]                                       # a ring without any junction
			var line := PackedVector2Array([_pos(j)]); var first := j; var k := s0; var wsum := 0.0; var len := 0.0
			while true:
				done[k] = 1; var n: int = _segs[k][1] if _segs[k][0] == j else _segs[k][0]; var l := _pos(j).distance_to(_pos(n)); len += l; wsum += l * float(_segs[k][3]); line.append(_pos(n)); j = n
				if ends.call(j) or j == first: break
				var o: int = _at[j][0] if _at[j][1] == k else _at[j][1]; if done[o]: break
				k = o
			for q: int in [first, j]: if not node.has(q): node[q] = nodes.size(); nodes.append(_pos(q))
			edges.append({"a": node[first], "b": node[j], "type": s[2], "w": wsum / maxf(len, 0.01), "pts": tidy(line), "new": false})

## Points 8 to 25 m apart, the ends untouched, corners kept.
static func tidy(p: PackedVector2Array) -> PackedVector2Array:
	var a := PackedVector2Array([p[0]])
	for i in range(1, p.size() - 1):
		if p[i].distance_to(a[-1]) < 8.0 or p[i].distance_to(p[-1]) < 6.0: continue
		a.append(p[i])
	if p.size() > 2 and a.size() == 1 and p[0].distance_to(p[-1]) < 3.0: a.append(p[p.size() / 2])        # a tiny loop
	a.append(p[-1]); var o := PackedVector2Array([a[0]])
	for i in range(1, a.size()):
		var n := ceili(a[i - 1].distance_to(a[i]) / 24.0); for k in range(1, n + 1): o.append(a[i - 1].lerp(a[i], float(k) / n))
	if o.size() == 1: o.append(a[-1])
	return o

static func length(p: PackedVector2Array) -> float:
	var l := 0.0; for i in p.size() - 1: l += p[i].distance_to(p[i + 1])
	return l

# ================================================================ one connected net
var _find := {}                                             # 60 m cell -> [[edge, point]]

func _hash() -> void:
	_find.clear()
	for e in edges.size(): _hash_edge(e)

func _hash_edge(e: int) -> void:
	var p: PackedVector2Array = edges[e].pts
	for i in p.size():
		var c := Vector2i(floori(p[i].x / 60.0), floori(p[i].y / 60.0))
		if not _find.has(c): _find[c] = []
		_find[c].append(Vector2i(e, i))

## Nearest road point: [edge, point number, distance], or an empty list. `ok` may refuse edges.
func nearest(q: Vector2, r := 400.0, ok := Callable()) -> Array:
	if _find.is_empty(): _hash()
	var c := Vector2i(floori(q.x / 60.0), floori(q.y / 60.0)); var best := []; var bd := r; var ring := 0
	while (ring - 1) * 60.0 < bd:
		for z in range(c.y - ring, c.y + ring + 1): for x in range(c.x - ring, c.x + ring + 1):
			if maxi(absi(x - c.x), absi(z - c.y)) != ring: continue
			for k: Vector2i in _find.get(Vector2i(x, z), []):
				var e := edges[k.x]; if k.y >= (e.pts as PackedVector2Array).size(): continue
				var d := (e.pts[k.y] as Vector2).distance_to(q); if d < bd and (not ok.is_valid() or ok.call(e)): bd = d; best = [k.x, k.y, d]
		ring += 1
	return best

## A node at point `i` of edge `e`; cuts the edge in two when it lies inside.
func node_at(e: int, i: int) -> int:
	var d := edges[e]; var p: PackedVector2Array = d.pts
	if i <= 0: return d.a
	if i >= p.size() - 1: return d.b
	var n := nodes.size(); nodes.append(p[i]); var tail := d.duplicate(); tail.a = n; tail.pts = p.slice(i); d.b = n; d.pts = p.slice(0, i + 1); edges.append(tail); _hash_edge(edges.size() - 1); return n

func add(pts: PackedVector2Array, type: String, w: float, a := -1, b := -1) -> int:
	if a < 0: a = nodes.size(); nodes.append(pts[0])
	if b < 0: b = nodes.size(); nodes.append(pts[-1])
	edges.append({"a": a, "b": b, "type": type, "w": w, "pts": pts, "new": true}); _hash_edge(edges.size() - 1); return b

func _root(up: PackedInt32Array, i: int) -> int:
	while up[i] != i: up[i] = up[up[i]]; i = up[i]
	return i

func parts() -> PackedInt32Array:                           # the part each node belongs to
	var up := PackedInt32Array(); for i in nodes.size(): up.append(i)
	for e in edges: up[_root(up, e.a)] = _root(up, e.b)
	for i in up.size(): up[i] = _root(up, i)
	return up

## Joins the loose parts with short tracks (`way` returns the line for one, or nothing when there is no dry way), then sets aside what cannot be reached.
func join(way: Callable) -> void:
	for reach: float in [40.0, 120.0, 350.0, 900.0]:
		var up := parts(); var len := {}
		for e in edges: len[up[e.a]] = len.get(up[e.a], 0.0) + length(e.pts)
		if len.size() < 2: break
		var order := len.keys(); order.sort_custom(func(a: int, b: int) -> bool: return len[a] < len[b]); var big: int = order[-1]
		var deg := PackedInt32Array(); deg.resize(nodes.size()); for e in edges: deg[e.a] += 1; deg[e.b] += 1
		var by := {}
		for i in nodes.size():
			if not by.has(up[i]): by[up[i]] = []
			by[up[i]].append(i)
		for k: int in order:
			if k == big or len[k] < reach * 0.25 or _root(up, k) == _root(up, big): continue
			var best := []; var bd := reach; var from := -1
			for i: int in by[k]:
				if by[k].size() > 60 and deg[i] != 1: continue
				var h := nearest(nodes[i], bd, func(e: Dictionary) -> bool: return e.a < up.size() and _root(up, e.a) != _root(up, k)); if h.size(): best = h; bd = h[2]; from = i
			if from < 0: continue
			var line: PackedVector2Array = way.call(nodes[from], edges[best[0]].pts[best[1]]); if line.size() < 2: continue      # (houses are not placed yet: they keep clear of roads themselves)
			var n := node_at(best[0], best[1]); while up.size() < nodes.size(): up.append(_root(up, edges[best[0]].a))
			add(tidy(line), "track", WIDTH.track, from, n); up[_root(up, from)] = _root(up, n)
	var up := parts(); var len := {}; for e in edges: len[up[e.a]] = len.get(up[e.a], 0.0) + length(e.pts)
	var big := -1; for k: int in len: if big < 0 or len[k] > len[big]: big = k
	var keep: Array[Dictionary] = []
	for e in edges: (keep if up[e.a] == big else loose).append(e)
	edges = keep; _hash(); stats["parts"] = len.size(); stats["loose_m"] = roundi(loose.reduce(func(s: float, e: Dictionary) -> float: return s + length(e.pts), 0.0))

func to_json() -> Dictionary:
	var num := {}; var n := []; var es := []
	for e in edges:
		for q: int in [e.a, e.b]: if not num.has(q): num[q] = n.size(); n.append([snappedf(nodes[q].x, 0.01), snappedf(nodes[q].y, 0.01)])
		var p := []; for q: Vector2 in e.pts: p.append([snappedf(q.x, 0.01), snappedf(q.y, 0.01)])
		es.append({"a": num[e.a], "b": num[e.b], "type": e.type, "width": snappedf(e.w, 0.1), "pts": p})
	return {"nodes": n, "edges": es}
