class_name ArmaMap
extends RefCounted
## Turns an Arma world into one of our map folders (docs/TERRAIN_SPEC.md). It takes the shape of the land, what stands where, the roads and the
## place names. Every tree, house and fence is replaced by the most similar model of ours; nothing of Arma's own files is copied.

const SEA_FLOOR := -60.0; const TREE_CELL := 128.0; const HASH := 32.0; const FLAG := 16.0; const MAX_PLANTS := 1300000; const MAX_RUN := 90000
var w: Wrp; var cfg := {}; var title := ""; var shapes: Array[Dictionary] = []        # world, its config class, roads from a shape file
var size := 0.0; var half := 0.0; var res := 4096; var cell := 3.75; var ox := 0.0; var oz := 0.0
var h: PackedFloat32Array; var lock: PackedByteArray; var road: PackedByteArray; var ground: PackedByteArray; var gres := 2048
var net := RoadNet.new(); var kinds: Array[Dictionary] = []; var rng := RandomNumberGenerator.new(); var stats := {}; var fail := ""; var stop := false
var sizes := {}; var items: Array[Array] = []          # [model, x, z, yaw in degrees, height or null for the ground]
var boxes: Array[PackedFloat32Array] = []; var near := {}; var flags: PackedByteArray; var fn := 0      # footprints: centre, axis along the width, half sizes, 1 = a building
var homes := PackedVector2Array(); var forts := PackedVector2Array(); var hangars: Array[Array] = []; var lakes: Array[Dictionary] = []; var runways: Array[Dictionary] = []
var px := PackedFloat32Array(); var pz := PackedFloat32Array(); var pk := PackedByteArray(); var pr := PackedFloat32Array(); var ps := PackedFloat32Array()      # plants
var source := ""; var sites: Array[Dictionary] = []; var names: Array[Dictionary] = []; var places: Array = []; var _tell: Callable; var _t := 0

## Reads nothing from disk itself. Returns "" or what went wrong.
func convert_world(world: Wrp, config: Dictionary, name_: String, out: String, tell := Callable()) -> String:
	w = world; cfg = config; title = name_; _tell = tell; _t = Time.get_ticks_msec(); rng.seed = 7411; sizes = JSON.parse_string(FileAccess.get_file_as_string("res://src/importer/model_sizes.json"))
	size = w.size; half = size * 0.5; var cs := size / w.res; ox = cs * 0.5 - half; oz = half - cs * 0.5
	if size < 900.0 or size > 42000.0: return "This world is %d m wide. Worlds between 1 and 40 km can be imported." % int(size)
	for step: Array in [["Shaping the land", 0.05, _heights], ["Sorting %d objects" % w.count, 0.12, _sort], ["Laying roads", 0.22, _roads], ["Building houses", 0.34, _houses], ["Placing the army", 0.48, _army], ["Levelling the ground", 0.60, _level], ["Naming places", 0.66, _places], ["Planting trees", 0.70, _plants], ["Painting fields and forests", 0.80, _paint], ["Writing the map", 0.92, _save.bind(out)]]:
		if stop: return "Stopped."
		if _tell.is_valid(): _tell.call(step[0], step[1])
		(step[2] as Callable).call(); if fail != "": return fail
		stats["ms " + (step[2] as Callable).get_method()] = Time.get_ticks_msec() - _t; _t = Time.get_ticks_msec()
	return ""

# ================================================================ land
func _heights() -> void:
	var n := w.res; var a := w.heights.duplicate(); var bad := 0; var top := -INF
	for i in a.size():
		var v := a[i]
		if v < SEA_FLOOR: a[i] = SEA_FLOOR if v > -20000.0 else 0.0; bad += int(v <= -20000.0)
		elif v > top: top = v
		if v != v or v > 9000.0: a[i] = 0.0; bad += 1
	if bad > a.size() / 1000 or top == -INF: fail = "The heights in this file make no sense."; return
	res = 2048 if size / 2048.0 <= 4.1 else 4096; cell = size / res; var im := Image.create_from_data(n, n, false, Image.FORMAT_RF, a.to_byte_array()); im.flip_y()
	if n != res: im.resize(res, res, Image.INTERPOLATE_CUBIC if n < res else Image.INTERPOLATE_BILINEAR)
	h = im.get_data().to_float32_array(); lock.resize(res * res); road.resize(res * res * 4); fn = ceili(size / FLAG) + 1; flags.resize(fn * fn)

## Height of the finished surface, with the triangles the game uses.
func y(x: float, z: float) -> float:
	var fx := (x + half) / cell - 0.5; var fz := (z + half) / cell - 0.5; var i := clampi(floori(fx), 0, res - 2); var j := clampi(floori(fz), 0, res - 2); var u := clampf(fx - i, 0.0, 1.0); var v := clampf(fz - j, 0.0, 1.0); var k := j * res + i
	var b := h[k + 1]; var c := h[k + res]
	if u + v <= 1.0: var a := h[k]; return a + (b - a) * u + (c - a) * v
	var d := h[k + res + 1]; return d + (c - d) * (1.0 - u) + (b - d) * (1.0 - v)

func slope(x: float, z: float, e := 6.0) -> float:
	return Vector2(y(x + e, z) - y(x - e, z), y(x, z + e) - y(x, z - e)).length() / (2.0 * e)

func road_dist(x: float, z: float) -> float:
	var i := (clampi(int((z + half) / cell), 0, res - 1) * res + clampi(int((x + half) / cell), 0, res - 1)) * 4; return (128 - maxi(road[i], road[i + 1])) / 8.0

func inside(x: float, z: float, margin := 0.0) -> bool: return absf(x) < half - margin and absf(z) < half - margin

## Presses a gentle plane into the land: flat inside the box, eased out over `blend` metres. Cells fixed by a higher `level` stay as they are.
func pad(x: float, z: float, wd: float, dp: float, yaw: float, y0: float, gu: float, gv: float, blend: float, level: int) -> void:
	var r := deg_to_rad(yaw); var c := cos(r); var s := sin(r); var hw := wd * 0.5; var hd := dp * 0.5; var far := blend * 2.0; var ex := absf(c) * hw + absf(s) * hd + far; var ez := absf(s) * hw + absf(c) * hd + far
	for j in range(maxi(0, int((z - ez + half) / cell)), mini(res, int((z + ez + half) / cell) + 1)):
		var qz := (j + 0.5) * cell - half - z
		for i in range(maxi(0, int((x - ex + half) / cell)), mini(res, int((x + ex + half) / cell) + 1)):
			var k := j * res + i; if lock[k] > level: continue
			var qx := (i + 0.5) * cell - half - x; var u := qx * c - qz * s; var v := -qx * s - qz * c; var q := Vector2(maxf(absf(u) - hw, 0.0), maxf(absf(v) - hd, 0.0)).length(); var t := y0 + gu * clampf(u, -hw, hw) + gv * clampf(v, -hd, hd)
			if q <= cell * 0.72: h[k] = t; lock[k] = level; continue
			if lock[k] == level: continue
			var b := blend * clampf(absf(h[k] - t) / 3.0, 0.8, 2.0); var f := (q - cell * 0.72) / b; if f < 1.0: h[k] += (t - h[k]) * (1.0 - f * f * (3.0 - 2.0 * f))

# ================================================================ objects
func _sort() -> void:
	var mark := PackedInt32Array(); mark.resize(w.models.size()); mark.fill(-1); var I := w.ints; var F := w.floats; var seen := PackedInt32Array(); seen.resize(w.models.size())
	for q in w.count:
		var m := I[q * 15 + 1]; if m < 0 or m >= mark.size(): continue
		if seen[m] > 6: continue
		seen[m] += 1; if mark[m] >= 0: continue
		var e: Variant = w.marks.get(I[q * 15]); if e != null: mark[m] = e if e is int else int(e[0])
	var by := {}; var un := {}
	for m in w.models.size():
		var k := ArmaNames.classify(w.models[m], mark[m]); k["mark"] = mark[m]; kinds.append(k); by[k.k] = by.get(k.k, 0) + 1
		if seen[m] > 0 and not k.known and k.k == ArmaNames.SKIP: un[ArmaNames.base_of(w.models[m])] = true
	stats["models"] = by; stats["unknown"] = un.keys(); var plant := PackedByteArray(); plant.resize(kinds.size()); var sp := PackedInt32Array(); sp.resize(kinds.size()); var sc := PackedFloat32Array(); sc.resize(kinds.size())
	for m in kinds.size(): if kinds[m].k == ArmaNames.PLANT: plant[m] = 1; sp[m] = kinds[m].l[0]; sc[m] = kinds[m].s
	var total := 0
	for q in w.count: var m := I[q * 15 + 1]; if m >= 0 and m < plant.size() and plant[m]: total += 1
	var keep := minf(1.0, float(MAX_PLANTS) / maxf(1.0, total)); var at: Array[PackedInt32Array] = []; at.resize(9); for i in 9: at[i] = PackedInt32Array()
	for q in w.count:
		var b := q * 15; var m := I[b + 1]; if m < 0 or m >= plant.size(): continue
		if plant[m] == 0:
			var kk: int = kinds[m].k; if kk != ArmaNames.SKIP: at[kk].append(q)
			continue
		if keep < 1.0 and fposmod(q * 0.6180339, 1.0) > (keep if sp[m] < ArmaNames.BUSH else keep * keep): continue
		px.append(F[b + 11] + ox); pz.append(oz - F[b + 13]); pk.append(sp[m]); pr.append(atan2(-F[b + 8], F[b + 10])); ps.append(clampf(sc[m] * Vector3(F[b + 5], F[b + 6], F[b + 7]).length(), 0.55, 1.5))
	_at = at; stats["plants read"] = px.size(); stats["objects"] = w.count
	for q in at[ArmaNames.ROAD]: var b := ArmaNames.base_of(w.models[I[q * 15 + 1]]); if b.contains("bridge") or b.begins_with("most"): bridges.append(place(q))
var _at: Array[PackedInt32Array] = []; var bridges := PackedVector2Array()

## Middle, long axis, length and width of an object's outline on the paper map: [centre, axis, long, short], or nothing.
func _outline(q: int) -> Array:
	var e: Variant = w.marks.get(w.ints[q * 15]); if not e is Array or (e[1] as PackedFloat32Array).size() < 8: return []
	var f: PackedFloat32Array = e[1]; var p: Array[Vector2] = []; var c := Vector2.ZERO
	for i in 4: p.append(Vector2(f[i * 2] + ox, oz - f[i * 2 + 1])); c += p[i] * 0.25
	var a := p[1] - p[0]; var b := p[2] - p[0]; var d := p[3] - p[0]; var l := [a, b, d]; l.sort_custom(func(s: Vector2, t: Vector2) -> bool: return s.length_squared() > t.length_squared())
	var u: Vector2 = l[1]; var v: Vector2 = l[2]; if u.length() < 0.05 or c.distance_to(place(q)) > 90.0: return []
	return [c, u.normalized(), u.length(), v.length()]

func place(q: int) -> Vector2: return Vector2(w.floats[q * 15 + 11] + ox, oz - w.floats[q * 15 + 13])
func forward(q: int) -> Vector2: var v := Vector2(w.floats[q * 15 + 8], -w.floats[q * 15 + 10]); return v.normalized() if v.length() > 0.01 else Vector2(0, -1)
static func yaw_of(front: Vector2) -> float: return rad_to_deg(atan2(-front.x, -front.y))

# ================================================================ roads
func _roads() -> void:
	var pieces: Array = []; var snap := 1.6
	for s in shapes:
		var l := PackedVector2Array(); for p: Vector2 in s.pts: l.append(Vector2(p.x + ox, oz - p.y))
		pieces.append({"pts": l, "type": s.type, "w": s.w, "line": true})
	if pieces.is_empty():
		var by := {}; for m in w.models.size(): by[w.models[m]] = m
		for r in w.roads:
			var k: Dictionary = kinds[by[r.model]] if by.has(r.model) else ArmaNames.classify(r.model); if k.k != ArmaNames.ROAD or (r.pts as PackedVector3Array).size() < 2: continue
			var l := PackedVector2Array(); for p: Vector3 in r.pts: l.append(Vector2(p.x + ox, oz - p.z))
			pieces.append({"pts": l, "type": k.l[0], "w": RoadNet.WIDTH[k.l[0]]})
	if pieces.size() < 20:                               # no road net in the file: the outlines on the paper map have to do
		snap = 2.6
		for q in _at[ArmaNames.ROAD]:
			var o := _outline(q); var k := kinds[w.ints[q * 15 + 1]]; var t: String = k.l[0]
			if o.is_empty(): var f := forward(q) * 12.5; o = [place(q), f.normalized(), 25.0, 6.0]
			pieces.append({"pts": PackedVector2Array([o[0] - o[1] * o[2] * 0.5, o[0] + o[1] * o[2] * 0.5]), "type": t, "w": RoadNet.WIDTH[t]})
	pieces = pieces.filter(func(p: Dictionary) -> bool: return inside(p.pts[0].x, p.pts[0].y, 5.0) and inside(p.pts[-1].x, p.pts[-1].y, 5.0))
	net.build(pieces, snap); if net.edges.is_empty(): var c := _dry(); net.add(PackedVector2Array([c - Vector2(30, 0), c, c + Vector2(30, 0)]), "track", 3.6)
	net.join(way); for e in net.edges: ink_line(e.pts, e.w * 0.5, 1 if e.type == "track" else 0)
	for e in net.loose: ink_line(e.pts, e.w * 0.5, 1 if e.type == "track" else 0)
	_runways(); stats["roads"] = net.stats

## Level, dry ground, as near to the middle as possible: where the first track of a world without roads begins.
func _dry() -> Vector2:
	var best := Vector2.ZERO; var low := INF
	for i in 4000:
		var p := Vector2.from_angle(i * 2.399963) * sqrt(i / 4000.0) * half * 0.8; var hh := minf(y(p.x - 30.0, p.y), y(p.x + 30.0, p.y)); if hh < 2.0: continue
		var s := p.length() * 0.001 + slope(p.x, p.y, 25.0) * 8.0; if s < low: low = s; best = p
	return best

func ink_line(p: PackedVector2Array, hw: float, ch: int) -> void:
	for i in p.size() - 1: _ink(p[i], p[i + 1], hw, ch)

## Writes the distance to a road's edge into the road picture.
func _ink(a: Vector2, b: Vector2, hw: float, ch: int) -> void:
	var m := hw + 15.0; var i0 := maxi(0, int((minf(a.x, b.x) - m + half) / cell)); var i1 := mini(res - 1, int((maxf(a.x, b.x) + m + half) / cell)); var j0 := maxi(0, int((minf(a.y, b.y) - m + half) / cell)); var j1 := mini(res - 1, int((maxf(a.y, b.y) + m + half) / cell))
	var dx := b.x - a.x; var dz := b.y - a.y; var l2 := maxf(dx * dx + dz * dz, 0.0001); var top := 128.0 + hw * 8.0
	for j in range(j0, j1 + 1):
		var z := (j + 0.5) * cell - half - a.y; var k := (j * res + i0) * 4 + ch
		for i in range(i0, i1 + 1):
			var x := (i + 0.5) * cell - half - a.x; var t := clampf((x * dx + z * dz) / l2, 0.0, 1.0); var ex := x - dx * t; var ez := z - dz * t; var v := int(top - sqrt(ex * ex + ez * ez) * 8.0)
			if v > road[k]: road[k] = mini(v, 255)
			k += 4

## A box with straight edges: runways, aprons (channel 0) and trodden yards (channel 2, soft).
func ink_box(c: Vector2, along: Vector2, hl: float, hw: float, ch: int, strength := 1.0) -> void:
	var side := Vector2(-along.y, along.x); var ex := absf(along.x) * hl + absf(side.x) * hw + 15.0; var ez := absf(along.y) * hl + absf(side.y) * hw + 15.0
	for j in range(maxi(0, int((c.y - ez + half) / cell)), mini(res, int((c.y + ez + half) / cell) + 1)):
		for i in range(maxi(0, int((c.x - ex + half) / cell)), mini(res, int((c.x + ex + half) / cell) + 1)):
			var q := Vector2((i + 0.5) * cell - half, (j + 0.5) * cell - half) - c; var u := absf(q.dot(along)) - hl; var v := absf(q.dot(side)) - hw; var d := Vector2(maxf(u, 0.0), maxf(v, 0.0)).length() + minf(maxf(u, v), 0.0); var k := (j * res + i) * 4 + ch
			var s := int(128.0 - d * 8.0) if ch < 2 else int(255.0 * strength * clampf(0.5 - d / 5.0, 0.0, 1.0)); if s > road[k]: road[k] = mini(s, 255)

var _grid: AStarGrid2D; const GC := 30.0
## A dry and gentle way across country, as a line from a to b; empty when there is none.
func way(a: Vector2, b: Vector2) -> PackedVector2Array:
	var out := PackedVector2Array([a]); var d := a.distance_to(b)
	if d < 260.0: for q in bridges: if Geometry2D.get_closest_point_to_segment(q, a, b).distance_to(q) < 22.0: out.append(b); return out
	if d < 70.0: out.append(b); return out if y((a.x + b.x) * 0.5, (a.y + b.y) * 0.5) > 0.3 else PackedVector2Array()
	if _grid == null:
		var n := ceili(size / GC); _grid = AStarGrid2D.new(); _grid.region = Rect2i(0, 0, n, n); _grid.cell_size = Vector2(GC, GC); _grid.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES; _grid.default_compute_heuristic = AStarGrid2D.HEURISTIC_OCTILE; _grid.default_estimate_heuristic = AStarGrid2D.HEURISTIC_OCTILE; _grid.update()
		for j in n: for i in n: _weigh(i, j)
		for s in sites: block(s)
	var n := _grid.region.size.x; var ia := Vector2i(clampi(int((a.x + half) / GC), 0, n - 1), clampi(int((a.y + half) / GC), 0, n - 1)); var ib := Vector2i(clampi(int((b.x + half) / GC), 0, n - 1), clampi(int((b.y + half) / GC), 0, n - 1))
	var was := [_grid.is_point_solid(ia), _grid.is_point_solid(ib)]; _grid.set_point_solid(ia, false); _grid.set_point_solid(ib, false); var ids := _grid.get_id_path(ia, ib); _grid.set_point_solid(ia, was[0]); _grid.set_point_solid(ib, was[1])
	if ids.is_empty(): return PackedVector2Array()
	for i in range(1, ids.size() - 1): out.append(Vector2((ids[i].x + 0.5) * GC - half, (ids[i].y + 0.5) * GC - half))
	out.append(b)
	for k in 3:                                            # round the corners
		var s := PackedVector2Array([out[0]]); for i in range(1, out.size() - 1): s.append(out[i - 1] * 0.25 + out[i] * 0.5 + out[i + 1] * 0.25)
		s.append(out[-1]); out = s
	return out

func _weigh(i: int, j: int) -> void:
	var x := (i + 0.5) * GC - half; var z := (j + 0.5) * GC - half; var s := slope(x, z, 14.0); var id := Vector2i(i, j)
	if y(x, z) < 0.8 or s > 0.55 or flag_near(x, z): _grid.set_point_solid(id); return
	var built := 0; for a: float in [-10.0, 0.0, 10.0]: for b: float in [-10.0, 0.0, 10.0]: built += 1 if in_box(x + a, z + b, 5.0) else 0
	if built > 5: _grid.set_point_solid(id); return
	_grid.set_point_weight_scale(id, (0.6 if road_dist(x, z) < 14.0 else 1.0) + s * 9.0 + built * 0.9)

## Pushes a new track sideways where it would run into a house.
func dodge(l: PackedVector2Array, hw: float) -> PackedVector2Array:
	var p := PackedVector2Array([l[0]]); var grow := hw + 1.2
	for i in range(1, l.size()): var n := maxi(1, ceili(l[i - 1].distance_to(l[i]) / 4.0)); for k in range(1, n + 1): p.append(l[i - 1].lerp(l[i], float(k) / n))
	for turn in 3:
		var side := PackedVector2Array(); var i := 1; var was := p.duplicate(); var moved := false
		for q in p.size(): side.append((p[mini(q + 1, p.size() - 1)] - p[maxi(q - 1, 0)]).normalized().orthogonal())
		while i < p.size() - 1:
			if not in_box(p[i].x, p[i].y, grow): i += 1; continue
			var j := i; while j < p.size() - 2 and in_box(p[j + 1].x, p[j + 1].y, grow): j += 1
			var best := INF
			for sd: float in [1.0, -1.0]:
				var need := 0.0
				for q in range(i, j + 1):
					while need < 26.0 and in_box(was[q].x + side[q].x * sd * need, was[q].y + side[q].y * sd * need, grow): need += 1.0
				if need < absf(best): best = need * sd
			if absf(best) < 26.0:
				moved = true; for q in range(maxi(1, i - 9), mini(p.size() - 1, j + 10)): p[q] += side[q] * best * smoothstep(0.0, 1.0, 1.0 - maxi(maxi(i - q, q - j), 0) / 10.0)
			i = j + 1
		if not moved: break
	return p

func block(s: Dictionary) -> void:                      # a new building site: later tracks go round it, but may still reach its gate
	if _grid == null or not (s.t as Dictionary).has("w"): return
	var n := _grid.region.size.x; var a := deg_to_rad(s.yaw); var c := cos(a); var q := sin(a); var w2: float = s.t.w * 0.5 + 8.0; var d2: float = s.t.d * 0.5 + 8.0; var r := Vector2(w2, d2).length()
	for j in range(maxi(0, int((s.z - r + half) / GC)), mini(n, int((s.z + r + half) / GC) + 1)):
		for i in range(maxi(0, int((s.x - r + half) / GC)), mini(n, int((s.x + r + half) / GC) + 1)):
			var dx: float = (i + 0.5) * GC - half - s.x; var dz: float = (j + 0.5) * GC - half - s.z; if absf(dx * c - dz * q) < w2 and absf(dx * q + dz * c) < d2: _grid.set_point_solid(Vector2i(i, j))

# ---------------------------------------------------------------- runways
func _runways() -> void:
	var list: Array = []; var bits := PackedVector2Array(); for q in _at[ArmaNames.RUNWAY]: bits.append(place(q))
	if cfg.has("ilsposition"): list.append(cfg)
	if cfg.get("secondaryairports") is Dictionary: for k: String in cfg.secondaryairports: if cfg.secondaryairports[k] is Dictionary: list.append(cfg.secondaryairports[k])
	for a: Dictionary in list:
		if not a.get("ilsposition") is Array or not a.get("ilsdirection") is Array or a.ilsposition.size() < 2 or a.ilsdirection.size() < 3: continue
		var p := Vector2(float(a.ilsposition[0]) + ox, oz - float(a.ilsposition[1])); var d := -Vector2(float(a.ilsdirection[0]), -float(a.ilsdirection[2])); if d.length() < 0.1 or not inside(p.x, p.y, 60.0): continue      # the direction written down points back up the glide path
		d = d.normalized(); var lo := 0.0; var hi := 0.0; var n := 0
		for b in bits: var q := b - p; var t := q.dot(d); if absf(q.cross(d)) < 34.0 and absf(t) < 2600.0: lo = minf(lo, t); hi = maxf(hi, t); n += 1
		if n < 3:                                              # nothing laid out: as far as the ground stays flat, dry and free
			lo = 0.0; hi = 0.0; var y0 := y(p.x, p.y)
			while hi < 1000.0:
				var q := p + d * (hi + 20.0); if not inside(q.x, q.y, 40.0) or absf(y(q.x, q.y) - y0) > 4.0 + hi * 0.012 or y(q.x, q.y) < 0.5 or slope(q.x, q.y, 10.0) > 0.12: break
				hi += 20.0
		if hi - lo < 260.0: continue
		var c := p + d * (lo + hi) * 0.5; if runways.any(func(r: Dictionary) -> bool: return (r.c as Vector2).distance_to(c) < 220.0): continue
		runways.append({"c": c, "d": d, "hl": (hi - lo) * 0.5 + (12.0 if n >= 3 else 0.0), "hw": 15.0 if n >= 3 else 12.0, "paved": n >= 3})
	_strips(bits)
	for r in runways:
		var side := Vector2(-r.d.y, r.d.x); var w2 := 15.0
		if r.paved:                                            # how wide the pieces lie
			for b in bits: var q: Vector2 = b - r.c; if absf(q.dot(r.d)) < r.hl: w2 = maxf(w2, absf(q.dot(side)) + 11.0 if absf(q.dot(side)) < 24.0 else 0.0)
			r.hw = minf(w2, 26.0); ink_box(r.c, r.d, r.hl, r.hw, 0)
		else: ink_box(r.c, r.d, r.hl, r.hw, 2, 0.75)
	for b in bits: if not runways.any(func(r: Dictionary) -> bool: return absf((b - r.c).dot(r.d)) < r.hl + 20.0 and absf((b - r.c).cross(r.d)) < 40.0): ink_box(b, Vector2(1, 0), 10.0, 10.0, 0)
	stats["runways"] = runways.map(func(r: Dictionary) -> String: return "%d x %d m%s" % [int(r.hl * 2.0), int(r.hw * 2.0), "" if r.paved else " grass"])

## Slabs in a long straight row that no config mentions.
func _strips(bits: PackedVector2Array) -> void:
	var left: Array[Vector2] = []; for b in bits: if not runways.any(func(r: Dictionary) -> bool: return absf((b - r.c).dot(r.d)) < r.hl + 40.0 and absf((b - r.c).cross(r.d)) < 60.0): left.append(b)
	for round_ in 4:
		if left.size() < 6: return
		var part: Array[Vector2] = [left.pop_back()]; var i := 0                # one group of slabs that lie next to each other
		while i < part.size():
			for k in range(left.size() - 1, -1, -1): if left[k].distance_to(part[i]) < 62.0: part.append(left[k]); left.remove_at(k)
			i += 1
		var mid := Vector2.ZERO; for b in part: mid += b / part.size()
		var a := part[0]; for b in part: if b.distance_to(mid) > a.distance_to(mid): a = b
		var d := (a - mid).normalized(); var lo := 0.0; var hi := 0.0; var on := 0
		for b in part: var q := b - mid; if absf(q.cross(d)) < 34.0: lo = minf(lo, q.dot(d)); hi = maxf(hi, q.dot(d)); on += 1
		if hi - lo > 320.0 and on > part.size() * 0.6: runways.append({"c": mid + d * (lo + hi) * 0.5, "d": d, "hl": (hi - lo) * 0.5 + 12.0, "hw": 15.0, "paved": true})

# ================================================================ houses, fences, things
func _cells(b: PackedFloat32Array, grow: float) -> Rect2i:
	var ex := absf(b[2]) * b[4] + absf(b[3]) * b[5] + grow; var ez := absf(b[3]) * b[4] + absf(b[2]) * b[5] + grow; return Rect2i(floori((b[0] - ex) / HASH), floori((b[1] - ez) / HASH), 0, 0).expand(Vector2i(floori((b[0] + ex) / HASH), floori((b[1] + ez) / HASH)))

func add_box(b: PackedFloat32Array) -> void:
	var r := _cells(b, 0.0); var id := boxes.size(); boxes.append(b)
	for j in range(r.position.y, r.end.y + 1): for i in range(r.position.x, r.end.x + 1):
		var k := Vector2i(i, j); if not near.has(k): near[k] = PackedInt32Array()
		near[k].append(id)
	var e := Vector2(b[4], b[5]).length() + 1.0
	for j in range(maxi(0, int((b[1] - e + half) / FLAG)), mini(fn, int((b[1] + e + half) / FLAG) + 1)): for i in range(maxi(0, int((b[0] - e + half) / FLAG)), mini(fn, int((b[0] + e + half) / FLAG) + 1)): flags[j * fn + i] = 1

func flag_near(x: float, z: float) -> bool: return flags[clampi(int((z + half) / FLAG), 0, fn - 1) * fn + clampi(int((x + half) / FLAG), 0, fn - 1)] == 1

func in_box(x: float, z: float, grow: float) -> bool:
	if not flag_near(x, z) and grow < 1.1: return false
	for id: int in near.get(Vector2i(floori(x / HASH), floori(z / HASH)), PackedInt32Array()):
		var b := boxes[id]; var dx := x - b[0]; var dz := z - b[1]; if absf(dx * b[2] + dz * b[3]) < b[4] + grow and absf(dz * b[2] - dx * b[3]) < b[5] + grow: return true
	return false

## Does this footprint cut into another one? `gap` below zero allows a little overlap.
func hits(a: PackedFloat32Array, gap: float) -> bool:
	var r := _cells(a, maxf(gap, 0.0)); var seen := {}
	for j in range(r.position.y, r.end.y + 1): for i in range(r.position.x, r.end.x + 1):
		for id: int in near.get(Vector2i(i, j), PackedInt32Array()):
			if seen.has(id): continue
			seen[id] = true; if _apart(a, boxes[id]) < gap: return true
	return false

static func _apart(a: PackedFloat32Array, b: PackedFloat32Array) -> float:
	var dx := b[0] - a[0]; var dz := b[1] - a[1]; var c := absf(a[2] * b[2] + a[3] * b[3]); var s := absf(a[2] * b[3] - a[3] * b[2])
	return maxf(maxf(absf(dx * a[2] + dz * a[3]) - a[4] - b[4] * c - b[5] * s, absf(dz * a[2] - dx * a[3]) - a[5] - b[4] * s - b[5] * c), maxf(absf(dx * b[2] + dz * b[3]) - b[4] - a[4] * c - a[5] * s, absf(dz * b[2] - dx * b[3]) - b[5] - a[4] * s - a[5] * c))

func on_road(b: PackedFloat32Array, gap: float) -> bool:
	var n := ceili(b[4] * 2.0 / 3.5); var m := ceili(b[5] * 2.0 / 3.5)
	for i in n + 1: for j in m + 1:
		if i % n != 0 and j % m != 0 and (i * 2 != n or j * 2 != m): continue
		var u := (2.0 * i / n - 1.0) * b[4]; var v := (2.0 * j / m - 1.0) * b[5]; if road_dist(b[0] + b[2] * u - b[3] * v, b[1] + b[3] * u + b[2] * v) < gap: return true
	return false

## Footprint of one of our models with the middle of its floor at c. yaw in degrees.
func box_of(n: String, c: Vector2, yaw: float) -> PackedFloat32Array:
	var s: Array = sizes[n]; var r := deg_to_rad(yaw); return PackedFloat32Array([c.x, c.y, cos(r), -sin(r), s[0] * 0.5, s[1] * 0.5, 1.0])

## Puts a model down with the middle of its floor at c.
func put(n: String, c: Vector2, yaw: float, solid := true, at: Variant = null) -> void:
	var s: Array = sizes[n]; var r := deg_to_rad(yaw); var k := cos(r); var q := sin(r); items.append([n, c.x - (s[3] * k + s[4] * q), c.y - (-s[3] * q + s[4] * k), wrapf(yaw, -180.0, 180.0), at]); if solid: add_box(box_of(n, c, yaw))

## The way from a point to the nearest road, as [direction, distance].
func to_road(c: Vector2, r := 90.0) -> Array:
	var e := net.nearest(c, r); if e.is_empty(): return [Vector2.ZERO, 1e9]
	var p: Vector2 = net.edges[e[0]].pts[e[1]]; return [(p - c).normalized(), e[2]]

func _houses() -> void:
	var jobs: Array[Array] = []; var tally := {"asked": 0, "built": 0, "no room": 0}
	for q in _at[ArmaNames.FIT]:
		var k := kinds[w.ints[q * 15 + 1]]; var o := _outline(q); if o.is_empty(): var s: Array = sizes[k.l[0]]; o = [place(q), forward(q), maxf(s[0], s[1]), minf(s[0], s[1])]
		if o[2] > 160.0 or not inside(o[0].x, o[0].y, 12.0) or y(o[0].x, o[0].y) < 0.2: continue
		jobs.append([o[2] * o[3], o, k, q])
	jobs.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0])
	for j in jobs:
		tally.asked += 1; var n := _house(j[1], j[2].l, forward(j[3])); tally["built" if n > 0 else "no room"] += 1; _log(j[3], items[-1][0] if n > 0 else "no room")
		if n == 0: continue
		if j[2].mil: forts.append(j[1][0])
		elif j[0] > 28.0: homes.append(j[1][0])
	for q in _at[ArmaNames.PROP]:
		var k := kinds[w.ints[q * 15 + 1]]; var n: String = k.l[0]; var s: Array = sizes.get(n, []); var c := place(q); if s.is_empty() or not inside(c.x, c.y, 6.0): continue
		var o := _outline(q); if o.size(): c = o[0]
		var yaw := yaw_of(forward(q)); var g := y(c.x, c.y)
		if n == "pier":
			if g < 1.6 and g > -9.0: put(n, c, yaw, false, 0.0)
			continue
		if g < 0.1: continue
		var big: bool = maxf(s[0], s[1]) > 2.0; var b := box_of(n, c, yaw)
		if n in ["power_pole", "lamp_post", "road_sign", "pylon", "bench", "trash_bin"]:           # may stand close to the kerb, never on the road
			var d := road_dist(c.x, c.y); if d < 0.7: var e := net.nearest(c, 30.0); if e.size(): var p: Vector2 = net.edges[e[0]].pts[e[1]]; c += (c - p).normalized() * (0.9 - d) if c.distance_to(p) > 0.2 else Vector2(3, 0)
			if road_dist(c.x, c.y) < 0.3 or in_box(c.x, c.y, 0.2): continue
			put(n, c, yaw, n == "pylon"); continue
		if n not in ["helipad", "camo_net"] and (on_road(b, 0.1) or hits(b, -0.4 if big else -0.1)): continue
		put(n, c, yaw, big and n != "camo_net"); if k.mil: forts.append(c)
	for q in _at[ArmaNames.ROCK]: var c := place(q); if inside(c.x, c.y, 6.0) and y(c.x, c.y) > -2.5 and road_dist(c.x, c.y) > 2.5 and not in_box(c.x, c.y, 1.5): put(kinds[w.ints[q * 15 + 1]].l[0], c, yaw_of(forward(q)), false)
	_fences(tally); _ponds(); stats["houses"] = tally; stats["homes"] = homes.size(); stats["forts"] = forts.size()

## Counts what the houses became, for report.txt.
func _log(q: int, what: String) -> void:
	var m := w.ints[q * 15 + 1]; if not became.has(m): became[m] = {}
	became[m][what] = became[m].get(what, 0) + 1
var became := {}

## For whoever wants to see why a map looks the way it does, or to extend the table in arma_names.gd.
func _report() -> String:
	var n := PackedInt32Array(); n.resize(w.models.size()); var rows: Array[Array] = []; var odd: Array[Array] = []
	for q in w.count: var m := w.ints[q * 15 + 1]; if m >= 0 and m < n.size(): n[m] += 1
	for m in n.size():
		if n[m] == 0: continue
		var k := kinds[m]; var what := ""
		match int(k.k):
			ArmaNames.SKIP: what = "left out"
			ArmaNames.PLANT: what = "%s x %.2f" % [ArmaNames.SPECIES[k.l[0]], k.s]
			ArmaNames.FIT: var l: Array[String] = []; for s: String in became.get(m, {}): l.append("%s %d" % [s, became[m][s]]); what = ", ".join(l) if l.size() else "outside the map"
			ArmaNames.ROAD: what = "road, " + str(k.l[0])
			ArmaNames.RUNWAY: what = "runway"
			ArmaNames.POND: what = "pond"
			_: what = str(k.l[0])
		var row := [n[m], w.models[m], what, k.mark]; rows.append(row); if not k.known: odd.append(row)
	var o := PackedStringArray(["%s, from %s" % [title, source if source != "" else "a loose file"], "World format %s %d, %.0f m across, %d x %d heights, %d objects of %d kinds, %d road pieces, %d roads from a shape file" % [w.kind, w.version, size, w.res, w.res, w.count, rows.size(), w.roads.size(), shapes.size()], ""])
	for s: String in ["roads", "runways", "houses", "sites", "places", "plants", "fields"]: if stats.has(s): o.append("%s: %s" % [s, stats[s]])
	for part: Array in [["Names the importer does not know (%d kinds)" % odd.size(), odd], ["What became what: how many, Arma model, symbol on Arma's map, ours", rows]]:
		(part[1] as Array).sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0]); o.append_array(["", part[0]])
		for r: Array in part[1]: o.append("%7d  %-64s %3d  %s" % [r[0], r[1], r[3], r[2]])
	return "\n".join(o) + "\n"

## Our best match for an outline: the model whose floor comes closest, turned so that its door looks at the road. Long houses become a row.
func _house(o: Array, list: Array, dir: Vector2) -> int:
	var L: float = o[2]; var S: float = o[3]; var u: Vector2 = o[1]; var rank: Array[Array] = []; var order := 0.25 if list == ArmaNames.HOMES else 1.3      # among plain homes only the size counts
	for i in list.size():
		var s: Array = sizes[list[i]]
		for turn in 2: var a: float = s[turn]; var b: float = s[1 - turn]; var n := clampi(roundi(L / (a + 1.0)), 1, 5) if L > a * 1.6 else 1; rank.append([_miss(L / n - a) + _miss(S - b) + i * order + turn * 0.1 + (n - 1) * 0.8, list[i], turn, n])
	var tie := absi(int(o[0].x * 7.0) * 31 + int(o[0].y * 5.0)) % 97 / 97.0; for r in rank: r[0] += absf(fposmod(tie + absi(str(r[1]).hash()) % 13 / 13.0, 1.0) - 0.5) * 3.2       # models that fit about as well take turns
	rank.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0]); var built := 0; var face := to_road(o[0]); if face[1] > 80.0: face[0] = dir
	for k in mini(5, rank.size()):
		var r: Array = rank[k]; var front := Vector2(-u.y, u.x) if r[2] == 0 else u; if front.dot(face[0]) < 0.0: front = -front
		for i in int(r[3]):
			var c: Vector2 = o[0] + u * ((i + 0.5) / r[3] - 0.5) * L; var done := false
			for back: float in [0.0, 1.5, 3.0, 5.0]:
				if done or back > 0.0 and face[1] > 40.0: break
				for turn in ([0.0, 180.0] if back == 0.0 else [0.0]):
					var p: Vector2 = c - face[0] * back; var yaw: float = yaw_of(front) + turn; var b := box_of(r[1], p, yaw); if on_road(b, 0.6) or hits(b, -0.5): continue
					put(r[1], p, yaw); if r[1] in ["hangar", "aircraft_shelter"]: hangars.append([p, front.rotated(PI if turn > 0.0 else 0.0), r[1]])
					built += 1; done = true; break
		if built > 0: break
	return built

static func _miss(d: float) -> float: return d if d >= 0.0 else -d * 1.8        # better a bit too small than too big

func _fences(tally: Dictionary) -> void:
	var list := _at[ArmaNames.RUN]; var n := 0; var skip := 0; var share := minf(1.0, MAX_RUN / maxf(1.0, list.size() * 1.6))
	for q in list:
		if share < 1.0 and fposmod(q * 0.6180339, 1.0) > share: continue
		var k := kinds[w.ints[q * 15 + 1]]; var name_: String = k.l[0]; var o := _outline(q); var seg: float = sizes[name_][0]; var f := forward(q)
		if o.is_empty(): var l := _length_in(w.models[w.ints[q * 15 + 1]]); o = [place(q), Vector2(-f.y, f.x), l if l > 0.0 else seg, 0.3]
		var u: Vector2 = o[1]; var L: float = o[2]; if L > 80.0 or L < 0.6: continue
		var side := Vector2(-u.y, u.x); var front := side if side.dot(f) >= 0.0 else -side; var m := maxi(1, ceili(L / seg - 0.25)); if k.mil and L > 3.0: forts.append(o[0])
		for i in m:
			var c: Vector2 = o[0] + u * ((i + 0.5) / m - 0.5) * L; var b := box_of(name_, c, 0.0)
			if not inside(c.x, c.y, 4.0) or y(c.x, c.y) < 0.0 or road_dist(c.x, c.y) < 0.25 or road_dist(c.x + u.x * seg * 0.45, c.y + u.y * seg * 0.45) < 0.0 or road_dist(c.x - u.x * seg * 0.45, c.y - u.y * seg * 0.45) < 0.0 or in_box(c.x, c.y, -0.3): skip += 1; continue
			put(name_, c, yaw_of(front), false); n += 1; add_rail(c - u * seg * 0.5, c + u * seg * 0.5)
	tally["fence parts"] = n; tally["fence parts left out"] = skip

## Fences are no footprints, but nothing may be parked on one.
var rails := {}
func add_rail(a: Vector2, b: Vector2) -> void:
	var k := Vector2i(((a + b) * 0.5 / HASH).floor()); if not rails.has(k): rails[k] = []
	(rails[k] as Array).append([a, b])

func by_rail(p: Vector2, r: float) -> bool:
	var k := Vector2i((p / HASH).floor())
	for j in range(-1, 2): for i in range(-1, 2): for s: Array in rails.get(k + Vector2i(i, j), []): if Geometry2D.get_closest_point_to_segment(p, s[0], s[1]).distance_to(p) < r: return true
	return false

## Room for something `l` long and `wd` wide that looks along `yaw`.
func room(p: Vector2, yaw: float, l: float, wd: float) -> bool:
	var a := deg_to_rad(yaw); var b := PackedFloat32Array([p.x, p.y, cos(a), -sin(a), wd * 0.5, l * 0.5, 0.0]); if hits(b, 0.35): return false
	var f := Vector2(-sin(a), -cos(a)); for t: float in [-0.5, -0.25, 0.0, 0.25, 0.5]: if by_rail(p + f * (l * t), wd * 0.5 + 0.35): return false
	return true

## The length many fence models carry in their name: wall_fenw1_5 is five metres long.
static func _length_in(path: String) -> float:
	var b := ArmaNames.base_of(path).trim_suffix("_f").trim_suffix("_ep1"); for p in b.split("_"): if p.ends_with("m") and p.trim_suffix("m").is_valid_int(): return p.to_float()
	var last := b.get_slice("_", b.count("_")); return last.to_float() if last.is_valid_int() and last.to_int() >= 2 and last.to_int() <= 40 else 0.0

func _ponds() -> void:
	for q in _at[ArmaNames.POND]:
		var c := place(q); var o := _outline(q); var r: float = maxf(o[2], o[3]) * 0.5 if o.size() else (45.0 if w.models[w.ints[q * 15 + 1]].contains("big") else 22.0); var lvl := w.floats[q * 15 + 12]; var low := y(c.x, c.y)
		for i in 8: var p := c + Vector2(r * 0.4, 0).rotated(i * TAU / 8.0); low = minf(low, y(p.x, p.y))
		if lvl < low + 0.3 or lvl > low + 14.0: lvl = low + 1.0
		var have := false
		for l in lakes: if Vector2(l.x, l.z).distance_to(c) < l.r + r and absf(l.y - lvl) < 1.5: l.r = maxf(l.r, Vector2(l.x, l.z).distance_to(c) + r); have = true; break
		if not have and lvl > 0.5: lakes.append({"name": "Pond", "x": snappedf(c.x, 0.1), "z": snappedf(c.y, 0.1), "y": snappedf(lvl, 0.01), "r": r})

# ================================================================ military sites
func _army() -> void:
	var p := SitePlanner.new(); p.run(self); stats["sites"] = p.tally; var n := items.size(); if p.land < 0.15 or sites.is_empty(): fail = "There is hardly any dry land in this world."; return
	items = items.filter(func(i: Array) -> bool: return i.size() > 5 or not in_site(i[1], i[2]))      # fences, poles and junk that stood where a base stands now
	stats["cleared for the army"] = n - items.size()

# ================================================================ cut and fill
func _level() -> void:
	# roads first: flat from side to side, no steps along them
	var todo: Array = []
	for r in runways:
		var line := PackedVector2Array(); var n := ceili(r.hl / 20.0); for i in range(-n, n + 1): line.append(r.c + r.d * (r.hl * i / n))
		todo.append([line, r.hw + 4.0, 5])
	for e in net.edges + net.loose: todo.append([e.pts, float(e.w) * 0.5 + 0.8, 1 if (e.pts as PackedVector2Array).size() > 2 else 0])
	for t in todo:
		var p: PackedVector2Array = t[0]; var v := PackedFloat32Array(); for q in p: v.append((y(q.x, q.y) * 2.0 + y(q.x + 3.0, q.y) + y(q.x - 3.0, q.y) + y(q.x, q.y + 3.0) + y(q.x, q.y - 3.0)) / 6.0)
		if t[1] < 9.0: for i in v.size(): v[i] = maxf(v[i], 1.2)             # we have no bridges: a road through water runs on a dam
		for k in int(t[2]) * 2:
			var s := v.duplicate(); for i in range(1, v.size() - 1): s[i] = (v[i - 1] + v[i] * 2.0 + v[i + 1]) * 0.25
			v = s
		t.append(v)
	for t in todo: var p: PackedVector2Array = t[0]; for i in p.size() - 1: if p[i].distance_to(p[i + 1]) > 0.3: _bed(p[i], p[i + 1], t[3][i], t[3][i + 1], t[1])
	for b in boxes:
		if b[6] < 0.5 or minf(b[4], b[5]) < 1.9: continue
		var s := 0.0; var yaw := rad_to_deg(atan2(-b[3], b[2]))
		for k: Vector2 in [Vector2(0, 0), Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, -1)]: s += y(b[0] + b[2] * b[4] * k.x - b[3] * b[5] * k.y, b[1] + b[3] * b[4] * k.x + b[2] * b[5] * k.y)
		pad(b[0], b[1], b[4] * 2.0, b[5] * 2.0, yaw, s / 5.0, 0.0, 0.0, 4.0, 3)

func _bed(a: Vector2, b: Vector2, ya: float, yb: float, hw: float) -> void:
	var m := hw + 5.0; var dx := b.x - a.x; var dz := b.y - a.y; var l2 := dx * dx + dz * dz; var inner := hw + cell * 0.35
	for j in range(maxi(0, int((minf(a.y, b.y) - m + half) / cell)), mini(res, int((maxf(a.y, b.y) + m + half) / cell) + 1)):
		var z := (j + 0.5) * cell - half - a.y
		for i in range(maxi(0, int((minf(a.x, b.x) - m + half) / cell)), mini(res, int((maxf(a.x, b.x) + m + half) / cell) + 1)):
			var x := (i + 0.5) * cell - half - a.x; var t := clampf((x * dx + z * dz) / l2, 0.0, 1.0); var ex := x - dx * t; var ez := z - dz * t; var d := sqrt(ex * ex + ez * ez); if d >= m: continue
			var k := j * res + i; if lock[k] > 1: continue
			var f := clampf((d - inner) / maxf(m - inner, 0.5), 0.0, 1.0); h[k] += (ya + (yb - ya) * t - h[k]) * (1.0 - f * f * (3.0 - 2.0 * f)); if d <= inner: lock[k] = 1

# ================================================================ trees
var trees: PackedFloat32Array; var tree_rows: PackedInt32Array; var wood: PackedFloat32Array; var wn := 1024
func _plants() -> void:
	var n := px.size(); var nc := ceili(size / TREE_CELL); var kn := ArmaNames.SPECIES.size(); var cells := PackedInt32Array(); cells.resize(n); cells.fill(-1); var cnt := PackedInt32Array(); cnt.resize(nc * nc * kn); wn = clampi(int(size / 15.0), 256, 1024); wood.resize(wn * wn); var ws := wn / size; var gone := 0
	for i in n:
		var x := px[i]; var z := pz[i]; if absf(x) >= half - 1.0 or absf(z) >= half - 1.0: gone += 1; continue
		var tree := pk[i] < ArmaNames.BUSH; var g := road[(int((z + half) / cell) * res + int((x + half) / cell)) * 4]; var g2 := road[(int((z + half) / cell) * res + int((x + half) / cell)) * 4 + 1]
		if maxi(g, g2) > (116 if tree else 122) or h[int((z + half) / cell) * res + int((x + half) / cell)] < -0.4 or flags[int((z + half) / FLAG) * fn + int((x + half) / FLAG)] == 1 and in_box(x, z, 1.0 if tree else 0.4) or in_site(x, z): gone += 1; continue
		var c := int((z + half) / TREE_CELL) * nc + int((x + half) / TREE_CELL); cells[i] = c; cnt[c * kn + pk[i]] += 1; wood[int((z + half) * ws) * wn + int((x + half) * ws)] += 1.0 if tree else 0.22
	# no more than five kinds in a square: the rare ones join their relatives
	var to := PackedInt32Array(); to.resize(nc * nc * kn); var rows := PackedInt32Array(); rows.resize(nc * nc * kn); tree_rows.clear(); var at := 0
	for c in nc * nc:
		var have: Array = []; for k in kn: to[c * kn + k] = k; if cnt[c * kn + k] > 0: have.append(k)
		if have.is_empty(): continue
		if have.size() > 5:
			have.sort_custom(func(a: int, b: int) -> bool: return cnt[c * kn + a] > cnt[c * kn + b]); var top := have.slice(0, 5)
			for k: int in have.slice(5):
				var best: int = top[0]; var bs := 99
				for t: int in top: var s := (0 if FAMILY[t] == FAMILY[k] else (3 if (t < ArmaNames.BUSH) == (k < ArmaNames.BUSH) else 9)) * 6 + top.find(t); if s < bs: bs = s; best = t
				to[c * kn + k] = best; cnt[c * kn + best] += cnt[c * kn + k]; cnt[c * kn + k] = 0
		for k in kn: var m := cnt[c * kn + k]; rows[c * kn + k] = at; if m > 0: tree_rows.append_array([c % nc, c / nc, k, at, m]); at += m
	trees.resize(at * 12); var stride := _coprime(n); var i := 0
	for q in n:                                             # visited in a scattered order, so that every tenth tree of a wood is spread all over it
		i = (i + stride) % n; var c := cells[i]; if c < 0: continue
		var k := to[c * kn + pk[i]]; var slot := rows[c * kn + k] * 12; rows[c * kn + k] += 1; var x := px[i]; var z := pz[i]; var s := snappedf(ps[i], 0.05); var a := snappedf(pr[i], TAU / 32.0); var cs := cos(a) * s; var sn := sin(a) * s
		trees[slot] = cs; trees[slot + 2] = sn; trees[slot + 3] = x + half - (c % nc + 0.5) * TREE_CELL; trees[slot + 5] = s; trees[slot + 7] = y(x, z); trees[slot + 8] = -sn; trees[slot + 10] = cs; trees[slot + 11] = z + half - (c / nc + 0.5) * TREE_CELL
	stats["plants"] = at; stats["plants removed"] = gone
const FAMILY := [0, 0, 0, 1, 1, 1, 1, 2, 2, 3, 3, 3, 4]

static func _coprime(n: int) -> int:
	if n < 3: return 1
	var s := int(n * 0.6180339) | 1
	while true:
		var a := s; var b := n
		while b != 0: var t := a % b; a = b; b = t
		if a == 1: return s
		s += 2
	return 1

func in_site(x: float, z: float) -> bool:
	for s: Dictionary in site_cells.get(Vector2i(floori(x / 128.0), floori(z / 128.0)), []):
		var dx: float = x - s.x; var dz: float = z - s.z; if absf(dx * s.c - dz * s.s) < s.hw and absf(dx * s.s + dz * s.c) < s.hd: return true
	return false
var site_cells := {}

## Keeps trees off a rectangle.
func clear(x: float, z: float, yaw: float, wd: float, dp: float) -> void:
	var r := deg_to_rad(yaw); var o := {"x": x, "z": z, "c": cos(r), "s": sin(r), "hw": wd * 0.5, "hd": dp * 0.5}; var e := Vector2(wd, dp).length() * 0.5
	for j in range(floori((z - e) / 128.0), floori((z + e) / 128.0) + 1): for i in range(floori((x - e) / 128.0), floori((x + e) / 128.0) + 1):
		var k := Vector2i(i, j); if not site_cells.has(k): site_cells[k] = []
		site_cells[k].append(o)

# ================================================================ the look of the ground
func _paint() -> void:
	gres = 2048 if size < 21000.0 else 4096; var parts: Array[PackedByteArray] = []; var n := 16; parts.resize(n); _soft = _blur(wood, wn); _thick(); _fields()
	var im := Image.create_from_data(wn, wn, false, Image.FORMAT_RF, _soft.to_byte_array()); im.resize(gres, gres, Image.INTERPOLATE_CUBIC); _soft = im.get_data().to_float32_array(); var id := WorkerThreadPool.add_group_task(func(k: int) -> void: var p := _rows(k * gres / n, (k + 1) * gres / n); _mx.lock(); parts[k] = p; _mx.unlock(), n)
	WorkerThreadPool.wait_for_group_task_completion(id); ground.clear(); for p in parts: ground.append_array(p)
	for b in boxes: if b[6] > 0.5 and minf(b[4], b[5]) > 2.0: ink_box(Vector2(b[0], b[1]), Vector2(b[2], b[3]), b[4] + 1.5, b[5] + 1.5, 2, 0.8)
var _mx := Mutex.new(); var _soft: PackedFloat32Array; var fields: PackedByteArray

static func _blur(a: PackedFloat32Array, n: int) -> PackedFloat32Array:
	var o := PackedFloat32Array(); o.resize(n * n)
	for j in range(1, n - 1): for i in range(1, n - 1): var k := j * n + i; o[k] = (a[k] * 4.0 + (a[k - 1] + a[k + 1] + a[k - n] + a[k + n]) * 2.0 + a[k - n - 1] + a[k - n + 1] + a[k + n - 1] + a[k + n + 1]) / 16.0
	return o

## A row of trees along a field is no wood: half of what usually stands inside the woods of this map marks their edge.
func _thick() -> void:
	var per := pow(size / wn, 2.0) / 225.0; var l: Array[float] = []; for i in range(0, _soft.size(), 3): if _soft[i] > 0.9 * per: l.append(_soft[i])
	l.sort(); _wood_at = clampf((l[l.size() * 6 / 10] if l.size() > 50 else 2.4 * per) * 0.5, 0.62 * per, 1.35 * per); stats["trees inside woods per 15 m square"] = snappedf(_wood_at * 2.0 / per, 0.01)
var _wood_at := 1.2

func _rows(j0: int, j1: int) -> PackedByteArray:
	var o := PackedByteArray(); o.resize((j1 - j0) * gres * 4); var gc := size / gres; var e := gc; var k := 0
	for j in range(j0, j1):
		var z := (j + 0.5) * gc - half
		for i in gres:
			var x := (i + 0.5) * gc - half; var q := j * gres + i; var c := _hb(x, z); var sl := Vector2(_hb(x + e, z) - _hb(x - e, z), _hb(x, z + e) - _hb(x, z - e)).length() / (2.0 * e); var f := smoothstep(_wood_at * 0.74, _wood_at * 1.26, _soft[q])
			var rock := smoothstep(0.72, 1.05, sl + absf(fposmod(x * 0.131 + z * 0.077, 1.0) - 0.5) * 0.1); var sand := 0.0
			if c < 2.6: sand = 1.0 - smoothstep(1.2, 2.6, c); if c > 0.4 and minf(minf(_hb(x + 40.0, z), _hb(x - 40.0, z)), minf(_hb(x, z + 40.0), _hb(x, z - 40.0))) > -0.2: sand = 0.0
			o[k] = int(255.0 * f); o[k + 1] = int(255.0 * rock); o[k + 2] = int(fields[q] * (1.0 - f) * (1.0 - smoothstep(0.10, 0.17, sl))) if fields[q] > 0 else 0; o[k + 3] = int(255.0 * sand); k += 4
	return o

func _hb(x: float, z: float) -> float: return h[clampi(int((z + half) / cell), 0, res - 1) * res + clampi(int((x + half) / cell), 0, res - 1)]

## Arma keeps its fields in pictures we leave alone. Ours: a patchwork on open, gentle land not too far from the next house.
func _fields() -> void:
	fields.resize(gres * gres); var step := 175.0; var n := ceili(size / step); var pt := PackedVector2Array(); pt.resize(n * n); var ok := PackedByteArray(); ok.resize(n * n); var gc := size / gres; var count := 0; var live := PackedByteArray(); var ln := ceili(size / 100.0); live.resize(ln * ln)
	for p in homes: var i := clampi(int((p.x + half) / 100.0), 0, ln - 1); var j := clampi(int((p.y + half) / 100.0), 0, ln - 1); live[j * ln + i] = mini(255, live[j * ln + i] + 1)
	for j in n: for i in n: pt[j * n + i] = Vector2((i + 0.5 + rng.randf_range(-0.38, 0.38)) * step - half, (j + 0.5 + rng.randf_range(-0.38, 0.38)) * step - half)
	for q in n * n:
		var p := pt[q]; if not inside(p.x, p.y, 60.0) or y(p.x, p.y) < 3.0 or slope(p.x, p.y, 45.0) > 0.085 or in_site(p.x, p.y): continue
		var li := int((p.x + half) / 100.0); var lj := int((p.y + half) / 100.0); var here := 0; var around := 0; var trees_ := 0.0
		for dj in range(-8, 9): for di in range(-8, 9): var a := li + di; var b := lj + dj; if a >= 0 and b >= 0 and a < ln and b < ln: around += live[b * ln + a]; if absi(di) < 2 and absi(dj) < 2: here += live[b * ln + a]
		for t: Vector2 in [Vector2.ZERO, Vector2(50, 0), Vector2(-50, 0), Vector2(0, 50), Vector2(0, -50)]: trees_ += _soft[clampi(int((p.y + t.y + half) / size * wn), 0, wn - 1) * wn + clampi(int((p.x + t.x + half) / size * wn), 0, wn - 1)]
		if around >= 3 and here < 9 and trees_ < _wood_at * 2.0 and rng.randf() < 0.8: ok[q] = 1
	for q in n * n:
		if ok[q] == 0: continue
		var p := pt[q]; var others := PackedVector2Array(); count += 1; var id := 1 + (q * 97 + 31) % 254; var nx := q % n; var nz := q / n
		for dj in range(-2, 3): for di in range(-2, 3): var a := nx + di; var b := nz + dj; if (di != 0 or dj != 0) and a >= 0 and b >= 0 and a < n and b < n: others.append(pt[b * n + a])
		for j in range(maxi(0, int((p.y - step * 1.2 + half) / gc)), mini(gres, int((p.y + step * 1.2 + half) / gc))): for i in range(maxi(0, int((p.x - step * 1.2 + half) / gc)), mini(gres, int((p.x + step * 1.2 + half) / gc))):
			var c := Vector2((i + 0.5) * gc - half, (j + 0.5) * gc - half); var d := c.distance_to(p); var edge := 1e9
			for o in others: edge = minf(edge, c.distance_to(o) - d); if edge < -gc * 3.2: break
			if edge > -gc * 3.2: _field_id(i, j, gc, id, edge > 0.0)              # the crop goes a little beyond the edge, where the picture still fades
			if edge <= 0.0: continue
			var rd := road_dist(c.x, c.y); if rd < 1.0 or in_site(c.x, c.y) or flag_near(c.x, c.y) and in_box(c.x, c.y, 6.0): continue
			fields[j * gres + i] = int(255.0 * smoothstep(0.0, gc * 1.3, edge) * smoothstep(0.5, 6.0, rd))
	stats["fields"] = count

func _field_id(i: int, j: int, gc: float, id: int, mine: bool) -> void:
	var k := gc / cell
	for b in range(int(j * k), ceili((j + 1) * k)): for a in range(int(i * k), ceili((i + 1) * k)): var q := (mini(b, res - 1) * res + mini(a, res - 1)) * 4 + 3; if mine or road[q] == 0: road[q] = id

# ================================================================ places
func _places() -> void:
	var p := PlaceMaker.new(); places = p.run(self); stats["places"] = p.tally

# ================================================================ files
func _save(out: String) -> void:
	if DirAccess.make_dir_recursive_absolute(out) != OK: fail = "Cannot write to " + out; return
	var lo := INF; var hi := -INF; for v in h: lo = minf(lo, v); hi = maxf(hi, v)
	lo = floorf(lo - 1.0); hi = ceilf(hi + 1.0); var hb := PackedByteArray(); hb.resize(res * res * 2); var k := 65535.0 / (hi - lo); var n := 16; var parts: Array[PackedByteArray] = []; parts.resize(n)
	var id := WorkerThreadPool.add_group_task(func(q: int) -> void:
		var a := q * res / n * res; var b := (q + 1) * res / n * res; var p := PackedByteArray(); p.resize((b - a) * 2)
		for i in range(a, b): p.encode_u16((i - a) * 2, int((h[i] - lo) * k + 0.5))
		_mx.lock(); parts[q] = p; _mx.unlock(), n)
	WorkerThreadPool.wait_for_group_task_completion(id); hb.clear(); for p in parts: hb.append_array(p)
	_file(out, "height.bin", hb); _file(out, "ground.bin", ground); _file(out, "roads.bin", road); _file(out, "trees.bin", trees.to_byte_array()); _file(out, "trees_index.bin", tree_rows.to_byte_array())
	var types := {}; var lines := PackedStringArray()
	for i in items:
		if not types.has(i[0]): types[i[0]] = types.size()
		lines.append("[%d,%.2f,%.3f,%.2f,%.1f]" % [types[i[0]], i[1], y(i[1], i[2]) if i[4] == null else float(i[4]), i[2], i[3]])
	_text(out, "objects.json", "{\"types\":%s,\"items\":[\n%s\n]}" % [JSON.stringify(types.keys()), ",\n".join(lines)]); _text(out, "roads.json", JSON.stringify(net.to_json())); _text(out, "locations.json", "[\n" + ",\n".join(places.map(func(l: Dictionary) -> String: return JSON.stringify(l))) + "\n]\n")
	var start: Array = [0.0, 0.0]; for l: Dictionary in places: if l.kind == "base_major" or start == [0.0, 0.0]: start = [l.x, l.z]
	_text(out, "meta.json", JSON.stringify({"name": out.get_file(), "title": title, "size": size, "height_res": res, "height_min": lo, "height_max": hi, "ground_res": gres, "roads_res": res, "tree_cell": TREE_CELL, "species": ArmaNames.SPECIES, "spawn": start, "lakes": lakes, "hills": hills, "imported": true, "source": source}, " ")); _text(out, "report.txt", _report()); stats["items"] = items.size()
var hills: Array = []

func _file(out: String, n: String, b: PackedByteArray) -> void:
	var f := FileAccess.open(out.path_join(n), FileAccess.WRITE); if f == null: fail = "Cannot write %s." % out.path_join(n); return
	f.store_buffer(b); if f.get_error() != OK: fail = "The disk is full or cannot be written to."

func _text(out: String, n: String, s: String) -> void: _file(out, n, s.to_utf8_buffer())
