class_name Nav
extends RefCounted
## Route finding: a coarse map-wide grid for long moves, 1 m grids around buildings for the last stretch, and the walk graphs inside buildings.

const COARSE := 40.0; const TILE := 64.0; const REG := 208              # local region edge in 1 m cells
var w: Node; var d: TerrainData; var st: Structures; var foot := AStarGrid2D.new(); var wheels := AStarGrid2D.new(); var cn := 0
var regions := {}; var order: Array = []; var queue: Array[Dictionary] = []; var stats := {"paths": 0, "regions": 0}

func setup(world: Node) -> void:
	w = world; d = w.data; st = w.structs; cn = int(ceil(d.size / COARSE))
	for g: AStarGrid2D in [foot, wheels]: g.region = Rect2i(0, 0, cn, cn); g.cell_size = Vector2(COARSE, COARSE); g.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES; g.default_compute_heuristic = AStarGrid2D.HEURISTIC_OCTILE; g.default_estimate_heuristic = AStarGrid2D.HEURISTIC_OCTILE; g.update()
	for z in cn: for x in cn:
		var px := -d.half + (x + 0.5) * COARSE; var pz := -d.half + (z + 0.5) * COARSE; var id := Vector2i(x, z); var h := d.height(px, pz); var dx := d.height(px + 14, pz) - d.height(px - 14, pz); var dz := d.height(px, pz + 14) - d.height(px, pz - 14); var sl := sqrt(dx * dx + dz * dz) / 28.0; var wet := h < 0.4 or d.water_y(px, pz) > h; var rd := d.road_dist(px, pz); var f := d.forest(px, pz)
		if wet or sl > 1.0: foot.set_point_solid(id)
		else: foot.set_point_weight_scale(id, 1.0 + sl * 3.0 + f * 0.25)
		if wet or sl > 0.62: wheels.set_point_solid(id)
		else: wheels.set_point_weight_scale(id, 1.0 if rd < 12.0 else 2.6 + sl * 9.0 + f * 9.0)

func coarse_id(p: Vector3) -> Vector2i:
	return Vector2i(clampi(int((p.x + d.half) / COARSE), 0, cn - 1), clampi(int((p.z + d.half) / COARSE), 0, cn - 1))

## Map-wide route as a list of ground points 40+ m apart.
func long_route(a: Vector3, b: Vector3, vehicle := false) -> PackedVector3Array:
	var g := wheels if vehicle else foot; var ia := _free(g, coarse_id(a)); var ib := _free(g, coarse_id(b)); var ids := g.get_id_path(ia, ib, true); var out := PackedVector3Array()
	for i in ids.size():
		if i == 0 and ids.size() > 1: continue
		if i > 1 and i < ids.size() - 1 and ids[i] - ids[i - 1] == ids[i + 1] - ids[i]: if i % 4 != 0: continue
		if i == ids.size() - 1: break
		var x := -d.half + (ids[i].x + 0.5) * COARSE; var z := -d.half + (ids[i].y + 0.5) * COARSE; out.append(Vector3(x, d.height(x, z), z))
	out.append(b); stats.paths += 1; return out

func _free(g: AStarGrid2D, id: Vector2i) -> Vector2i:
	if not g.is_point_solid(id): return id
	for r in range(1, 8): for z in range(-r, r + 1): for x in range(-r, r + 1):
		var q := id + Vector2i(x, z); if maxi(absi(x), absi(z)) == r and g.is_in_boundsv(q) and not g.is_point_solid(q): return q
	return id

# ---------------------------------------------------------------- local 1 m grids
func region(p: Vector3) -> Dictionary:
	var k := Vector2i(floori(p.x / TILE), floori(p.z / TILE)); if regions.has(k): return regions[k]
	var o := Vector2i(int(k.x * TILE + TILE * 0.5) - REG / 2, int(k.y * TILE + TILE * 0.5) - REG / 2); var g := AStarGrid2D.new(); g.region = Rect2i(0, 0, REG, REG); g.cell_size = Vector2.ONE; g.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES; g.default_compute_heuristic = AStarGrid2D.HEURISTIC_OCTILE; g.default_estimate_heuristic = AStarGrid2D.HEURISTIC_OCTILE; g.update()
	var c := Vector3(o.x + REG * 0.5, 0, o.y + REG * 0.5)
	for z in range(0, REG, 8): for x in range(0, REG, 8):
		var wx := o.x + x + 4.0; var wz := o.y + z + 4.0; var h := d.height(wx, wz)
		if h < -0.9 or absf(d.height(wx + 4, wz) - d.height(wx - 4, wz)) > 9.5 or absf(d.height(wx, wz + 4) - d.height(wx, wz - 4)) > 9.5 or d.water_y(wx, wz) > h + 1.0: g.fill_solid_region(Rect2i(x, z, 8, 8), true)
	for id in st.near(c, REG * 0.72):
		var pr: Structures.Proto = st.protos[st.items[id].type]; var x: Transform3D = st.items[id].x
		if pr.enclosed: _fill_box(g, o, x, pr.foot.grow(0.45))
		else:
			for s in pr.solid:
				var q := x * Vector3(s.x, 0, s.y); var cx := floori(q.x) - o.x; var cz := floori(q.z) - o.y; if cx >= 0 and cz >= 0 and cx < REG and cz < REG: g.set_point_solid(Vector2i(cx, cz), true)
	regions[k] = {"g": g, "o": o}; order.append(k); stats.regions += 1
	if order.size() > 40: regions.erase(order.pop_front())
	return regions[k]

func _fill_box(g: AStarGrid2D, o: Vector2i, x: Transform3D, r: Rect2) -> void:
	var inv := x.affine_inverse(); var mn := Vector2(INF, INF); var mx := -mn
	for c: Vector2 in [r.position, r.end, Vector2(r.position.x, r.end.y), Vector2(r.end.x, r.position.y)]: var q := x * Vector3(c.x, 0, c.y); mn = mn.min(Vector2(q.x, q.z)); mx = mx.max(Vector2(q.x, q.z))
	for z in range(maxi(0, floori(mn.y) - o.y), mini(REG, ceili(mx.y) - o.y + 1)):
		var a := -1; var b := -1
		for cx in range(maxi(0, floori(mn.x) - o.x), mini(REG, ceili(mx.x) - o.x + 1)):
			var l := inv * Vector3(o.x + cx + 0.5, x.origin.y, o.y + z + 0.5)
			if r.has_point(Vector2(l.x, l.z)): if a < 0: a = cx; b = cx
		if a >= 0: g.fill_solid_region(Rect2i(a, z, b - a + 1, 1), true)

func forget(p: Vector3) -> void:                       # something was built or destroyed here
	for k: Vector2i in regions.keys(): if absf(k.x * TILE - p.x) < 200.0 and absf(k.y * TILE - p.z) < 200.0: regions.erase(k); order.erase(k)

func _clear(g: AStarGrid2D, a: Vector2i, b: Vector2i) -> bool:
	var dx := b.x - a.x; var dy := b.y - a.y; var n := maxi(absi(dx), absi(dy)); if n == 0: return true
	for i in range(1, n + 1):
		var x := a.x + roundi(float(dx) * i / n); var y := a.y + roundi(float(dy) * i / n); if g.is_point_solid(Vector2i(x, y)): return false
	return true

## Walkable path within a couple of hundred metres. Always returns at least the goal.
func local_path(a: Vector3, b: Vector3) -> PackedVector3Array:
	stats.paths += 1; var ba := st.building_at(a); var bb := st.building_at(b); var out := PackedVector3Array()
	if ba >= 0 and ba == bb: return _inside(ba, a, b)
	var a2 := a; var b2 := b; var tail := PackedVector3Array()
	if ba >= 0: var e := _exit(ba, a, b); if e.size(): out.append_array(e); a2 = e[-1]
	if bb >= 0: tail = _exit(bb, b, a2); tail.reverse(); if tail.size(): b2 = tail[0]
	var r := region((a2 + b2) * 0.5 if a2.distance_to(b2) < 190.0 else a2); var g: AStarGrid2D = r.g; var o: Vector2i = r.o; var ia := Vector2i(floori(a2.x) - o.x, floori(a2.z) - o.y); var ib := Vector2i(floori(b2.x) - o.x, floori(b2.z) - o.y); var lim := Rect2i(1, 1, REG - 2, REG - 2)
	ia = ia.clamp(lim.position, lim.end); var whole := lim.has_point(ib); ib = ib.clamp(lim.position, lim.end); ia = _free(g, ia); ib = _free(g, ib)
	if _clear(g, ia, ib): if whole: out.append(b2); out.append_array(tail); return out
	var ids := g.get_id_path(ia, ib, true); var i := 0
	while i < ids.size() - 1:                         # string pulling
		var j := mini(ids.size() - 1, i + 60); while j > i + 1 and not _clear(g, ids[i], ids[j]): j = i + (j - i) / 2 if j - i > 6 else j - 1
		i = j; var x := o.x + ids[j].x + 0.5; var z := o.y + ids[j].y + 0.5; out.append(Vector3(x, d.height(x, z), z))
	if whole and not out.is_empty() and ids.size() and ids[-1] == ib: out[-1] = b2
	out.append_array(tail); if out.is_empty(): out.append(b)
	return out

# ---------------------------------------------------------------- inside buildings
func _node_near(id: int, p: Vector3, only_in := false) -> int:
	var pr: Structures.Proto = st.protos[st.items[id].type]; var l: Vector3 = st.items[id].x.affine_inverse() * p; var best := -1; var bd := INF
	for n: int in pr.nav:
		if only_in and pr.nav[n].out: continue
		var q: Vector3 = pr.nav[n].p; var dd := Vector2(q.x - l.x, q.z - l.z).length() + absf(q.y - l.y) * 4.0; if dd < bd: bd = dd; best = n
	return best

func _graph(id: int, a: int, goal: Callable) -> Array[int]:
	var nav: Dictionary = st.protos[st.items[id].type].nav; var dist := {a: 0.0}; var prev := {}; var open: Array[int] = [a]; var out: Array[int] = []
	while not open.is_empty():
		var bi := 0; for i in open.size(): if dist[open[i]] < dist[open[bi]]: bi = i
		var n: int = open[bi]; open.remove_at(bi)
		if goal.call(n):
			out.push_front(n); while prev.has(n): n = prev[n]; out.push_front(n)
			return out
		for m: int in nav[n].l:
			if not nav.has(m): continue
			var nd: float = dist[n] + (nav[n].p as Vector3).distance_to(nav[m].p)
			if not dist.has(m) or nd < dist[m]:
				dist[m] = nd; prev[m] = n
				if m not in open: open.append(m)
	return out

func _inside(id: int, a: Vector3, b: Vector3) -> PackedVector3Array:
	var out := PackedVector3Array(); var na := _node_near(id, a); var nb := _node_near(id, b); if na >= 0 and nb >= 0 and na != nb: for n in _graph(id, na, func(x: int) -> bool: return x == nb): out.append(st.nav_world(id, n))
	out.append(b); return out

## From inside building `id` to the outdoor node that is best for reaching `to`.
func _exit(id: int, from: Vector3, to: Vector3) -> PackedVector3Array:
	var out := PackedVector3Array(); var nav: Dictionary = st.protos[st.items[id].type].nav; var a := _node_near(id, from); if a < 0: return out
	var best := -1; var bd := INF
	for n: int in nav: if nav[n].out: var dd := st.nav_world(id, n).distance_to(to) + st.nav_world(id, n).distance_to(from) * 0.6; if dd < bd: bd = dd; best = n
	if best < 0: return out
	for n in _graph(id, a, func(x: int) -> bool: return x == best): out.append(st.nav_world(id, n))
	return out

# ---------------------------------------------------------------- request queue (keeps the frame time flat)
func request(a: Vector3, b: Vector3, cb: Callable) -> void:
	queue.append({"a": a, "b": b, "cb": cb})

func tick(budget_us := 2500) -> void:
	var t := Time.get_ticks_usec()
	while not queue.is_empty() and Time.get_ticks_usec() - t < budget_us:
		var q: Dictionary = queue.pop_front(); var cb: Callable = q.cb
		if cb.is_valid(): cb.call(local_path(q.a, q.b))
