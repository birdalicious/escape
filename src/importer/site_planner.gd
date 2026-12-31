class_name SitePlanner
extends RefCounted
## Finds room for the military sites the game modes need and builds them from the layouts of our own map.

const G := 30.0
## how many on 200 square kilometres of land, how far apart, free of houses around the fence, distance to a road, tries, largest and mean cut or fill in metres
const PLAN := {
	"base_major": [1, 9000.0, 60.0, [40.0, 700.0], 26000, 11.0, 3.4], "prison": [4, 2300.0, 330.0, [50.0, 900.0], 9000, 6.0, 1.6], "base_minor": [5, 2100.0, 60.0, [40.0, 600.0], 12000, 7.0, 2.0],
	"depot_vehicle": [6, 1800.0, 50.0, [30.0, 420.0], 9000, 5.0, 1.5], "depot_ammo": [7, 1700.0, 90.0, [30.0, 500.0], 9000, 5.0, 1.5], "radar": [1, 9000.0, 80.0, [40.0, 900.0], 6000, 5.0, 1.6], "comms": [5, 1900.0, 80.0, [30.0, 900.0], 6000, 4.0, 1.3],
	"mortar": [11, 1700.0, 150.0, [60.0, 900.0], 7000, 3.4, 1.0], "camp": [9, 1300.0, 220.0, [80.0, 1100.0], 7000, 3.0, 0.9], "ruin": [3, 2500.0, 160.0, [40.0, 900.0], 4000, 4.0, 1.2], "extraction": [8, 1500.0, 90.0, [50.0, 1500.0], 9000, 5.0, 1.4]}
const LABEL := {"base_major": ["Fort %s"], "prison": ["%s Prison", "%s Penitentiary", "%s Colony"], "base_minor": ["Camp %s", "Garrison %s", "Outpost %s"], "depot_vehicle": ["%s Motor Pool"], "depot_ammo": ["%s Depot"], "radar": ["%s Radar"], "comms": ["%s Relay"], "mortar": ["Battery %s"], "camp": ["%s Camp"], "ruin": ["Old %s", "%s Ruins"], "roadblock": ["Checkpoint %s"], "airfield": ["%s Airfield"]}
const LZ := ["Jelly", "Custard", "Marmalade", "Pancake", "Pickle", "Turnip", "Waffle", "Noodle", "Dumpling", "Pudding", "Biscuit", "Radish"]
const SOLID := ["house_a", "cottage", "barn", "garage", "warehouse", "barracks", "hq_building", "comm_building", "control_tower", "hangar", "aircraft_shelter", "guard_tower", "bunker_small", "bunker_large", "prison_block", "prison_tower", "ammo_bunker", "tent_large", "tent_small", "radar", "helipad", "fuel_station", "castle_ruin", "ruin_house", "shed", "rubble_small", "water_tower"]
var m: ArmaMap; var tally := {}; var T := {}; var names: Array; var n := 0; var rng := RandomNumberGenerator.new(); var used := {}; var land := 0.0
var s_h: PackedFloat64Array; var s_hh: PackedFloat64Array; var s_house: PackedFloat64Array; var s_road: PackedFloat64Array; var s_wet: PackedFloat64Array; var s_tree: PackedFloat64Array; var s_fort: PackedFloat64Array

func run(map: ArmaMap) -> void:
	m = map; rng.seed = 511; var js: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://src/importer/site_templates.json")); names = js.names
	for t: Dictionary in js.sites:
		if not T.has(t.tpl): T[t.tpl] = []
		T[t.tpl].append(t)
	_survey(); m.names = PlaceMaker.read_names(m)
	for r in m.runways: _airfield(r)
	for k: String in PLAN: _place(k)
	_roadblocks(); tally["land km2"] = snappedf(land, 0.1)

# ================================================================ what is where, as running sums that answer "how much of it lies in this box"
func _survey() -> void:
	n = ceili(m.size / G); var h := PackedFloat64Array(); var hh := PackedFloat64Array(); var wet := PackedFloat64Array(); var road := PackedFloat64Array(); var house := PackedFloat64Array(); var tree := PackedFloat64Array(); var fort := PackedFloat64Array()
	for a: PackedFloat64Array in [h, hh, wet, road, house, tree, fort]: a.resize(n * n)
	var dry := 0
	for j in n: for i in n:
		var x := (i + 0.5) * G - m.half; var z := (j + 0.5) * G - m.half; var v := m.y(x, z); var k := j * n + i; h[k] = v; hh[k] = v * v; dry += int(v > 0.5); if v < 1.4: wet[k] = 1.0
	for e in m.net.edges: for p: Vector2 in e.pts: road[_k(p)] = 1.0
	for p in m.homes: house[_k(p)] += 1.0
	for p in m.forts: fort[_k(p)] += 1.0; house[_k(p)] += 0.4
	for i in m.px.size(): if m.pk[i] < ArmaNames.BUSH: tree[_k(Vector2(m.px[i], m.pz[i]))] += 1.0
	land = dry * G * G / 1e6; s_h = _sums(h); s_hh = _sums(hh); s_wet = _sums(wet); s_road = _sums(road); s_house = _sums(house); s_tree = _sums(tree); s_fort = _sums(fort)

func _k(p: Vector2) -> int: return clampi(int((p.y + m.half) / G), 0, n - 1) * n + clampi(int((p.x + m.half) / G), 0, n - 1)

func _sums(a: PackedFloat64Array) -> PackedFloat64Array:
	var o := PackedFloat64Array(); o.resize((n + 1) * (n + 1))
	for j in n:
		var row := 0.0
		for i in n: row += a[j * n + i]; o[(j + 1) * (n + 1) + i + 1] = o[j * (n + 1) + i + 1] + row
	return o

func _in(s: PackedFloat64Array, x: float, z: float, r: float) -> float:
	var i0 := clampi(int((x - r + m.half) / G), 0, n); var i1 := clampi(int((x + r + m.half) / G) + 1, 0, n); var j0 := clampi(int((z - r + m.half) / G), 0, n); var j1 := clampi(int((z + r + m.half) / G) + 1, 0, n); var w := n + 1
	return s[j1 * w + i1] - s[j0 * w + i1] - s[j1 * w + i0] + s[j0 * w + i0]

func _cells(x: float, z: float, r: float) -> float:
	return maxf(1.0, float((clampi(int((x + r + m.half) / G) + 1, 0, n) - clampi(int((x - r + m.half) / G), 0, n)) * (clampi(int((z + r + m.half) / G) + 1, 0, n) - clampi(int((z - r + m.half) / G), 0, n))))

# ================================================================ choosing
func _want(k: String) -> int:
	var c: float = PLAN[k][0] * (pow(land / 200.0, 0.6) if land < 200.0 else minf(land / 200.0, 2.6)); return maxi(1, roundi(c)) if k not in ["radar", "ruin"] or land > 25.0 else roundi(c)

func _spacing(k: String) -> float: return float(PLAN[k][1]) * clampf(sqrt(land / 200.0), 0.22, 1.25)

func _place(k: String) -> void:
	var P: Array = PLAN[k]; var list: Array = T.get(k, []); var t0: Dictionary = list[0] if list.size() else {"w": 124.0, "d": 124.0}; var r := maxf(t0.w, t0.d) * 0.5; var want := _want(k); var got := 0; var gap := _spacing(k); var tries: int = P[4]
	for relax: float in [1.0, 0.6]:                          # the second round accepts places closer together and rougher ground
		if got >= want or relax < 1.0 and got > want / 2: break
		var cand: Array[Array] = []
		for i in tries:
			var x := rng.randf_range(-m.half + r + 60.0, m.half - r - 60.0); var z := rng.randf_range(-m.half + r + 60.0, m.half - r - 60.0)
			if _in(s_wet, x, z, r + 10.0) > 0.0 or _in(s_house, x, z, r + 20.0) > 0.5: continue
			if _in(s_road, x, z, r * 0.7) > 0.0 or P[2] * relax > 60.0 and _in(s_house, x, z, r + P[2] * relax) > (3.0 if k != "prison" else 1.5): continue
			var c := _cells(x, z, r); var mean := _in(s_h, x, z, r) / c; var rough := sqrt(maxf(0.0, _in(s_hh, x, z, r) / c - mean * mean)); if rough > r * (0.085 if k in ["mortar", "comms", "camp", "radar", "ruin"] else 0.06) / relax: continue
			var s := -rough * 30.0 / r + rng.randf() * 1.6; var wood := _in(s_tree, x, z, r + 200.0) / _cells(x, z, r + 200.0); var c2 := _cells(x, z, 600.0); var over := mean - _in(s_h, x, z, 600.0) / c2
			match k:
				"base_major", "base_minor": s += minf(_in(s_fort, x, z, r + 500.0), 12.0) * 0.25 - minf(wood, 4.0) * 0.3
				"prison": s += minf(wood, 5.0) * 0.5 - _in(s_house, x, z, 900.0) * 0.06
				"comms", "radar": s += over * 0.07
				"mortar": s += over * 0.03 + minf(wood, 5.0) * 0.3
				"camp", "ruin": s += minf(wood, 5.0) * 0.5
				"depot_ammo", "depot_vehicle": s += minf(_in(s_house, x, z, 1100.0), 12.0) * 0.08 - minf(wood, 4.0) * 0.2
				"extraction": s -= wood * 1.5; if wood > 2.0: continue
			cand.append([s, x, z])
		cand.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0]); var done := 0
		for q in cand:
			if got >= want or done > 260: break
			if m.sites.any(func(s: Dictionary) -> bool: return _clash(s, k, q[1], q[2], r, gap * relax)): continue
			done += 1
			if k == "extraction": if _open_field(q[1], q[2]): got += 1
			if k == "extraction": continue
			var t: Dictionary = list[got % list.size()]; var f := _fit(t, q[1], q[2], P[3][0], P[3][1] * (2.0 - relax), P[5] / relax, P[6] / relax); if f.is_empty(): continue
			_build(k, k, t, q[1], q[2], f, got); got += 1
	tally[k] = "%d of %d" % [got, want]

func _clash(s: Dictionary, k: String, x: float, z: float, r: float, gap: float) -> bool:
	var d := Vector2(s.x - x, s.z - z).length(); if s.kind == k: return d < gap
	if d < s.r + r + 60.0: return true
	return k in ["prison", "extraction", "camp"] and s.kind in ["base_major", "base_minor", "airfield", "radar"] and d < minf(1100.0, gap * 0.6)

## A yaw and a gentle plane for this layout here, or nothing: dry, clear of houses and roads, not too much earth to move.
func _fit(t: Dictionary, x: float, z: float, near: float, far: float, most: float, mean: float, free := false) -> Array:
	var r := Vector2(t.w, t.d).length() * 0.5; var e := m.net.nearest(Vector2(x, z), far + r); if e.is_empty() or e[2] < near + t.d * 0.3 and not free: return []
	for l in m.lakes: if Vector2(l.x - x, l.z - z).length() < l.r + r: return []
	if not free: for a in m.runways: var q := Vector2(x, z) - (a.c as Vector2); if absf(q.dot(a.d)) < a.hl + r + 60.0 and absf(q.cross(a.d)) < a.hw + r + 30.0: return []
	var to: Vector2 = (m.net.edges[e[0]].pts[e[1]] as Vector2) - Vector2(x, z); var base := ArmaMap.yaw_of(to); var step := 7.0 if t.w < 120.0 else 15.0
	for turn: float in ([0.0, 30.0, -30.0, 60.0, -60.0, 90.0, -90.0] if not free else [t.yaw - base]):
		var yaw := base + turn; var c := cos(deg_to_rad(yaw)); var s := sin(deg_to_rad(yaw)); var nu := ceili((t.w + 8.0) / step); var nv := ceili((t.d + 8.0) / step); var hs := PackedFloat32Array(); var ok := true; var sum := 0.0; var su := 0.0; var sv := 0.0; var uu := 0.0; var vv := 0.0
		for a in nu + 1:
			var u: float = (float(a) / nu - 0.5) * (t.w + 8.0)
			for b in nv + 1:
				var v: float = (float(b) / nv - 0.5) * (t.d + 8.0); var wx := x + u * c - v * s; var wz := z - u * s - v * c; if not m.inside(wx, wz, 30.0): ok = false; break
				var hh := m.y(wx, wz); if hh < 1.5 or m.lock[clampi(int((wz + m.half) / m.cell), 0, m.res - 1) * m.res + clampi(int((wx + m.half) / m.cell), 0, m.res - 1)] > 1 or not free and m.road_dist(wx, wz) < 3.0 or m.flag_near(wx, wz) and m.in_box(wx, wz, step * 0.5): ok = false; break
				if free and m.net.nearest(Vector2(wx, wz), 9.0).size(): ok = false; break
				hs.append(hh); sum += hh; su += u * hh; sv += v * hh; uu += u * u; vv += v * v
			if not ok: break
		if not ok: continue
		var y0 := sum / hs.size(); var gu := su / uu; var gv := sv / vv; var g := Vector2(gu, gv).length(); if g > t.grade: gu *= t.grade / g; gv *= t.grade / g
		var worst := 0.0; var all := 0.0; var k := 0
		for a in nu + 1: for b in nv + 1: var d := absf(hs[k] - y0 - gu * (float(a) / nu - 0.5) * (t.w + 8.0) - gv * (float(b) / nv - 0.5) * (t.d + 8.0)); worst = maxf(worst, d); all += d; k += 1
		if worst < most and all / hs.size() < mean: return [yaw, y0, gu, gv]
	return []

func _open_field(x: float, z: float) -> bool:
	var lo := INF; var hi := -INF
	for a in 5: for b in 5: var q := Vector2((a - 2) * 13.0, (b - 2) * 13.0); var hh := m.y(x + q.x, z + q.y); lo = minf(lo, hh); hi = maxf(hi, hh); if hh < 1.5 or m.road_dist(x + q.x, z + q.y) < 4.0 or m.in_box(x + q.x, z + q.y, 9.0): return false
	if hi - lo > 5.0: return false
	var used_n := m.sites.filter(func(s: Dictionary) -> bool: return s.kind == "extraction").size(); if used_n >= LZ.size(): return false
	m.clear(x, z, 0.0, 84.0, 84.0); m.sites.append({"id": "extraction_%d" % used_n, "kind": "extraction", "name": "LZ " + LZ[used_n], "x": x, "z": z, "yaw": 0.0, "r": 60.0, "size": "", "t": {}, "gate": _road_near(Vector2(x, z))}); return true

# ================================================================ building
func _build(kind: String, tpl: String, t: Dictionary, x: float, z: float, f: Array, num: int, size := "") -> Dictionary:
	var yaw: float = wrapf(f[0], -180.0, 180.0); var s := {"id": "%s_%d" % [kind, num], "kind": kind, "tpl": tpl, "x": x, "z": z, "yaw": yaw, "r": Vector2(t.w, t.d).length() * 0.5, "size": size, "t": t, "name": label(kind, x, z)}
	if f.size() > 1: m.pad(x, z, t.w + 3.0, t.d + 3.0, yaw, f[1], f[2], f[3], 9.0 if t.w < 120.0 else 16.0, 2)
	m.clear(x, z, yaw, t.w + 6.0, t.d + 6.0); var c := cos(deg_to_rad(yaw)); var q := sin(deg_to_rad(yaw))
	for i: Array in t.items:
		var nm: String = names[int(i[0])]; var p := world(s, i[1], i[2]); var a: float = yaw + i[3]; m.items.append([nm, p.x, p.y, wrapf(a, -180.0, 180.0), null, true])
		if nm in SOLID: var sz: Array = m.sizes[nm]; var ra := deg_to_rad(a); var b := m.box_of(nm, p + Vector2(sz[3] * cos(ra) + sz[4] * sin(ra), -sz[3] * sin(ra) + sz[4] * cos(ra)), a); m.add_box(b)
	for b: Array in t.yard: m.ink_box(world(s, b[0], b[1]), Vector2(cos(deg_to_rad(yaw + b[4])), -sin(deg_to_rad(yaw + b[4]))), b[2] * 0.5, b[3] * 0.5, 2, 0.85)
	for b: Array in t.paved: m.ink_box(world(s, b[0], b[1]), Vector2(cos(deg_to_rad(yaw + b[4])), -sin(deg_to_rad(yaw + b[4]))), b[2] * 0.5, b[3] * 0.5, 0)
	for l: Array in t.drive: var p := PackedVector2Array(); for v: Array in l: p.append(world(s, v[0], v[1])); if p.size() > 1 and v == l[-1]: m.ink_line(p, 1.9, 1)
	if kind != "roadblock": _connect(s, world(s, t.gate[0], t.gate[1]), Vector2(-q, -c))
	else: s["gate"] = Vector2(x, z)
	m.block(s); m.sites.append(s); return s

static func world(s: Dictionary, u: float, v: float) -> Vector2:
	var c := cos(deg_to_rad(s.yaw)); var q := sin(deg_to_rad(s.yaw)); return Vector2(s.x + u * c - v * q, s.z - u * q - v * c)

## A track from the gate to the next road.
func _connect(s: Dictionary, gate: Vector2, out: Vector2) -> void:
	var a := gate + out * 9.0; var e := m.net.nearest(a, 2500.0); s["gate"] = gate; if e.is_empty(): return
	var b: Vector2 = m.net.edges[e[0]].pts[e[1]]; var l := m.way(a, b); if l.size() < 2: l = PackedVector2Array([a, b])
	l.insert(0, gate); var w := 6.0 if s.kind in ["base_major", "airfield"] else (4.6 if s.kind in ["base_minor", "prison", "depot_ammo", "depot_vehicle"] else 3.6); var kind := "side" if w > 4.0 else "track"
	l = RoadNet.tidy(m.dodge(l, w * 0.5)); var node := m.net.node_at(e[0], e[1]); m.net.add(l, kind, w, -1, node); m.ink_line(l, w * 0.5, 1 if kind == "track" else 0)

func _road_near(p: Vector2) -> Vector2:
	var e := m.net.nearest(p, 4000.0); return p if e.is_empty() else m.net.edges[e[0]].pts[e[1]]

func _roadblocks() -> void:
	var want := maxi(2, roundi(11.0 * clampf(land / 200.0, 0.0, 2.2))); var gap := 1500.0 * clampf(sqrt(land / 200.0), 0.25, 1.2); var cand: Array[Array] = []; var got := 0
	for e in m.net.edges.size():
		var d := m.net.edges[e]; var p: PackedVector2Array = d.pts; if d.type == "track" or p.size() < 7 or d.new: continue
		for i in range(3, p.size() - 3): cand.append([rng.randf() + (1.0 if d.type == "main" else 0.0), e, i])
	cand.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0]); var list: Array = T.roadblock
	for q in cand:
		if got >= want: break
		var d := m.net.edges[q[1]]; var p: PackedVector2Array = d.pts; var i: int = q[2]; if i + 2 >= p.size(): continue
		var c := p[i]; var a := (p[i] - p[i - 2]).normalized(); var b := (p[i + 2] - p[i]).normalized(); if a.dot(b) < 0.994 or not m.inside(c.x, c.y, 80.0) or _in(s_house, c.x, c.y, 220.0) > 4.0: continue
		if absf(m.y(p[i - 2].x, p[i - 2].y) - m.y(p[i + 2].x, p[i + 2].y)) / p[i - 2].distance_to(p[i + 2]) > 0.06 or m.y(c.x, c.y) < 1.8: continue
		var ok := true; var dir := (a + b).normalized(); var side := Vector2(-dir.y, dir.x)
		for s: Vector2 in [Vector2(14, 0), Vector2(-14, 0), Vector2(14, 12), Vector2(-14, -12), Vector2(14, -12), Vector2(-14, 12), Vector2(8, 20), Vector2(-8, -20)]: var w := c + side * s.x + dir * s.y; if absf(m.y(w.x, w.y) - m.y(c.x, c.y)) > 1.5 or m.in_box(w.x, w.y, 7.0) or m.road_dist(w.x, w.y) < 2.0: ok = false; break
		if not ok or m.sites.any(func(s: Dictionary) -> bool: return Vector2(s.x - c.x, s.z - c.y).length() < (gap if s.kind == "roadblock" else s.r + 260.0)): continue
		_build("roadblock", "roadblock", list[got % list.size()], c.x, c.y, [ArmaMap.yaw_of(dir)], got); got += 1
	tally["roadblock"] = "%d of %d" % [got, want]

## Aircraft parking next to a runway of the map.
func _airfield(r: Dictionary) -> void:
	var num := m.sites.filter(func(s: Dictionary) -> bool: return s.kind == "airfield").size(); var t: Dictionary = (T.apron[0] as Dictionary).duplicate(); var side := Vector2(-r.d.y, r.d.x); var best := []; var bs := INF
	for sd: float in [1.0, -1.0]:
		var front: Vector2 = side * sd; t.yaw = ArmaMap.yaw_of(front); var u: float = -r.hl + 95.0
		while u < r.hl - 90.0:
			for back: float in [12.0, 34.0, 60.0]:
				var c: Vector2 = r.c + r.d * u + front * (r.hw + back + t.d * 0.5); if _in(s_wet, c.x, c.y, 80.0) > 0.0: continue
				var f := _fit(t, c.x, c.y, 0.0, 3000.0, 6.0, 2.2, true); if f.is_empty(): continue
				var s: float = absf(u) * 0.01 + back * 0.05 + _in(s_tree, c.x, c.y, 90.0) * 0.02 - minf(_in(s_fort, c.x, c.y, 400.0), 10.0) * 0.4; if s < bs: bs = s; best = [c, f, front]
			u += 30.0
	var size := "large" if r.paved and r.hl > 300.0 else "small"
	if best.is_empty(): var s := {"id": "airfield_%d" % num, "kind": "airfield", "tpl": "", "x": r.c.x, "z": r.c.y, "yaw": ArmaMap.yaw_of(side), "r": minf(r.hl, 400.0), "size": size, "t": {}, "name": label("airfield", r.c.x, r.c.y), "runway": r, "gate": _road_near(r.c)}; m.sites.append(s); tally["airfield %d" % num] = "no apron"; return
	var s := _build("airfield", "apron", t, best[0].x, best[0].y, best[1], num, size); s["runway"] = r; tally["airfield %d" % num] = "apron"; var c: Vector2 = best[0]; var q: float = (c - (r.c as Vector2)).dot(r.d)
	for u: float in [-60.0, 60.0]: var a: Vector2 = c + r.d * u - best[2] * (t.d * 0.5 - 6.0); m.ink_line(PackedVector2Array([a, r.c + r.d * (q + u)]), 8.0, 0) if r.paved else m.ink_line(PackedVector2Array([a, r.c + r.d * (q + u)]), 5.0, 1)

## A name after the nearest place on the map.
func label(kind: String, x: float, z: float) -> String:
	var best := ""; var bd := INF; var hill := kind in ["comms", "radar", "mortar"]
	for p: Dictionary in m.names:
		var k: String = str(p.name).get_slice(" (", 0); if used.has(kind + k): continue
		var d := (p.at as Vector2).distance_to(Vector2(x, z)) * (0.5 if hill and p.type == "hill" else (1.0 if (p.type == "hill") == hill else 1.6)); if d < bd: bd = d; best = k
	if best == "": best = LZ[used.size() % LZ.size()] + ("" if used.size() < LZ.size() else " %d" % (used.size() / LZ.size() + 1))
	used[kind + best] = true; var l: Array = LABEL.get(kind, ["%s"]); return str(l[used.size() % l.size()]) % best
