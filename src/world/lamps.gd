class_name Lamps
extends Node3D
## Electric light and camp fires: real lights close to the camera, glowing dots far away. Guards see you better in it, and a
## bullet puts it out.

enum {ROOM, HALL, WALL, FLOOD, STREET, BEACON, FIRE}
#               reach, energy, colour, half angle of the cone (0 = all round), size of the glow, how bright somebody in it looks
const LOOK := {
	ROOM: [7.8, 1.5, Color(1.0, 0.89, 0.72), 0.0, 0.34, 0.55], HALL: [17.0, 3.6, Color(1.0, 0.93, 0.80), 0.0, 0.7, 0.55], WALL: [8.5, 1.5, Color(1.0, 0.80, 0.52), 0.0, 0.62, 0.5],
	FLOOD: [46.0, 5.0, Color(0.93, 0.96, 1.0), 38.0, 1.15, 0.62], STREET: [15.0, 3.6, Color(1.0, 0.76, 0.44), 64.0, 1.0, 0.55], BEACON: [0.0, 0.0, Color(1.0, 0.10, 0.05), 0.0, 0.8, 0.0], FIRE: [10.0, 2.6, Color(1.0, 0.52, 0.20), 0.0, 1.5, 0.55]}
const HOME := 64.0; const GRID := 16.0
const SEEN := {ROOM: 62.0, HALL: 90.0, WALL: 85.0, FLOOD: 190.0, STREET: 125.0, BEACON: 0.0, FIRE: 100.0}
const CIVIL := ["house_a", "house_b", "house_c", "house_d", "cottage", "apartment", "shop", "office", "church", "warehouse", "factory_hall", "garage", "barn", "shed", "fuel_station"]

var w: World; var pos := PackedVector3Array(); var dir := PackedVector3Array(); var kind := PackedByteArray(); var item := PackedInt32Array(); var thr := PackedFloat32Array(); var broken := {}
var home := {}; var grid := {}; var spots := {}; var of_item := {}; var night := 0.0; var homes_lit := 0.0; var used := {}; var free_o: Array[Light3D] = []; var free_s: Array[Light3D] = []; var fires := {}; var glow: MultiMeshInstance3D; var near: MultiMeshInstance3D; var glow_i := {}; var _t := 0.0; var _memo := {}; var _memo_t := 0.0; var shadows := 4

func setup(world: World) -> void:
	w = world; for id in w.structs.items.size(): add_item(id)
	if Game.headless: return
	var q := clampi(Game.settings.shadow_quality, 0, 3); shadows = [0, 3, 6, 10][q]
	for i in int([10, 18, 26, 34][q]): var o := OmniLight3D.new(); o.omni_attenuation = 1.1; free_o.append(_dim(o))
	for i in int([7, 11, 15, 20][q]): var s := SpotLight3D.new(); s.spot_attenuation = 0.8; s.spot_angle_attenuation = 0.7; free_s.append(_dim(s))
	glow = _sheet(); near = _sheet(); var far := PackedInt32Array(); for i in pos.size(): if kind[i] >= WALL: far.append(i)
	glow.multimesh.instance_count = far.size() + 200; for k in far.size(): glow_i[far[k]] = k; _dot(glow.multimesh, k, far[k])
	glow.multimesh.visible_instance_count = far.size(); near.multimesh.instance_count = 260; near.multimesh.visible_instance_count = 0

func _dim(l: Light3D) -> Light3D:
	l.visible = false; l.light_energy = 0.0; l.light_specular = 0.4; l.shadow_bias = 0.04; l.shadow_normal_bias = 1.2; l.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; add_child(l); return l

func _sheet() -> MultiMeshInstance3D:
	var mi := MultiMeshInstance3D.new(); var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_colors = true; mm.use_custom_data = true; var qm := QuadMesh.new(); qm.size = Vector2(2, 2); var mt := ShaderMaterial.new(); mt.shader = load("res://src/shaders/flare.gdshader"); mt.render_priority = 2; qm.material = mt; mm.mesh = qm
	mi.multimesh = mm; mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; mi.custom_aabb = AABB(Vector3(-20000, -500, -20000), Vector3(40000, 3000, 40000)); mi.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; mi.visible = false; add_child(mi); return mi

func _dot(mm: MultiMesh, k: int, i: int) -> void:
	var l: Array = LOOK[kind[i]]; var c: Color = l[2]; mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * (l[4] as float)), pos[i])); c.a = 0.0 if broken.has(i) else 1.0; mm.set_instance_color(k, c); mm.set_instance_custom_data(k, Color(fposmod(thr[i] * 37.7, 1.0), 1.0 if kind[i] == BEACON else (2.0 if kind[i] == FIRE else 0.0), 1.0 if kind[i] in [FLOOD, STREET, WALL] else 0.0, 0.0))

# ---------------------------------------------------------------- where they are
func add_item(id: int) -> void:
	var it: Dictionary = w.structs.items[id]; var ty: String = it.type; if not spots.has(ty): spots[ty] = _spots(ty, w.structs.protos[ty])
	var l: Array = spots[ty]; if l.is_empty(): return
	var x: Transform3D = it.x; var h := house_thr(id, ty); var mine := PackedInt32Array()
	for s: Array in l:
		var i := pos.size(); var p := x * (s[1] as Vector3); var d := x.basis * (s[2] as Vector3); mine.append(i)
		pos.append(p); dir.append(d); kind.append(s[0]); item.append(id); thr.append(h if s[0] == ROOM or s[0] == HALL else fposmod(p.x * 0.317 + p.z * 0.731, 1.0))
		var k := Vector2i(floori(p.x / HOME), floori(p.z / HOME)); if not home.has(k): home[k] = PackedInt32Array()
		home[k].append(i); var r: float = LOOK[s[0]][0]; if r <= 0.0: continue
		var c := p + d * (r * 0.5 if s[0] == FLOOD else 0.0); var rr := r * (0.72 if s[0] == FLOOD else 1.0)
		for gx in range(floori((c.x - rr) / GRID), floori((c.x + rr) / GRID) + 1): for gz in range(floori((c.z - rr) / GRID), floori((c.z + rr) / GRID) + 1):
			var g := Vector2i(gx, gz); if not grid.has(g): grid[g] = PackedInt32Array()
			grid[g].append(i)
	of_item[id] = mine

## A building that appeared while the game runs.
func add_late(id: int) -> void:
	add_item(id); _t = 0.0; _memo.clear(); if glow == null: return
	for i: int in of_item.get(id, PackedInt32Array()):
		var k := glow.multimesh.visible_instance_count; if kind[i] < WALL or k >= glow.multimesh.instance_count: continue
		glow_i[i] = k; _dot(glow.multimesh, k, i); glow.multimesh.visible_instance_count = k + 1

## 0 = somebody is always up (barracks, prison), otherwise how late these people go to bed.
static func house_thr(id: int, ty: String) -> float: return 0.02 + fposmod(id * 0.61803, 1.0) * 0.98 if ty in CIVIL else 0.0

func _spots(ty: String, p: Structures.Proto) -> Array:
	var out := []
	if ty == "campfire": return [[FIRE, Vector3(0, 0.55, 0), Vector3.UP]]
	for m: Transform3D in p.marks.get("lamp", []):
		if ty == "lamp_post" and m.origin.y < 1.0: continue
		var d := -m.basis.z.normalized(); var k := BEACON if d.y > 0.5 else (STREET if ty == "lamp_post" else ((HALL if m.origin.y > 4.8 and ty in ["hangar", "aircraft_shelter"] else ROOM) if d.y < -0.9 else (FLOOD if d.y < -0.3 else WALL)))
		out.append([k, m.origin + d * (0.12 if d.y < -0.9 else 0.32), d])
	if not out.is_empty() or ty not in CIVIL: return out
	for v: Array in p.visuals:                      # houses: every lamp glass that hangs from a ceiling
		var ms: Mesh = v[0]
		for s in ms.get_surface_count():
			var mt := ms.surface_get_material(s); if mt == null or not mt.has_meta("lamp"): continue
			var pts: PackedVector3Array = ms.surface_get_arrays(s)[Mesh.ARRAY_VERTEX]; var gr: Array = []
			for q in pts:
				var hit := false
				for g: Array in gr: if (g[0] as Vector3).distance_squared_to(q) < 2.7: g[1] = (g[1] as AABB).expand(q); hit = true; break
				if not hit: gr.append([q, AABB(q, Vector3.ZERO)])
			for g: Array in gr:
				var c := (g[1] as AABB).get_center(); if c.y < 1.7: continue
				if out.size() < 48: out.append([HALL if ty in ["warehouse", "factory_hall", "barn", "church"] and c.y > 4.5 else ROOM, (v[1] as Transform3D) * Vector3(c.x, (g[1] as AABB).position.y - 0.12, c.z), Vector3.DOWN])
	return out

# ---------------------------------------------------------------- when they burn
func is_on(i: int) -> bool:
	if broken.has(i): return false
	match kind[i]:
		ROOM, HALL: return thr[i] <= 0.0 or (night > 0.25 and thr[i] < homes_lit)
		FIRE: return night > 0.12
	return night > 0.10 + thr[i] * 0.25

## Called whenever the clock moves.
func set_time(hour: float, dark: float) -> void:
	night = dark; var c := [[0.0, 0.34], [1.5, 0.14], [4.5, 0.14], [6.0, 0.46], [7.5, 0.60], [16.0, 0.62], [21.5, 0.72], [23.0, 0.52], [24.0, 0.34]]
	for i in c.size() - 1: if hour >= c[i][0] and hour <= c[i + 1][0]: homes_lit = lerpf(c[i][1], c[i + 1][1], (hour - float(c[i][0])) / (float(c[i + 1][0]) - float(c[i][0])))
	RenderingServer.global_shader_parameter_set("night", night); RenderingServer.global_shader_parameter_set("homes_lit", homes_lit); if glow: glow.visible = night > 0.05; near.visible = true

# ---------------------------------------------------------------- lights near the camera
func _process(dt: float) -> void:
	if w == null or glow == null: return
	_t -= dt; if _t <= 0.0: _t = 0.25; _pick(w.cam_pos)
	for i: int in used.keys():
		var u: Array = used[i]; var l: Light3D = u[0]; var goal: float = u[1]; var e := move_toward(u[2] as float, goal, dt * 3.0 * float(LOOK[kind[i]][1])); u[2] = e
		if kind[i] == FIRE: l.light_energy = e * (0.86 + 0.10 * sin(Game.time * 11.0 + i) + 0.09 * sin(Game.time * 17.3 + i * 2.0))
		else: l.light_energy = e
		if e <= 0.0 and goal <= 0.0: l.visible = false; l.shadow_enabled = false; used.erase(i); (free_s if l is SpotLight3D else free_o).append(l)

func _pick(c: Vector3) -> void:
	var o := []; var s := []; var dots := []; var r := 190.0
	for kx in range(floori((c.x - r) / HOME), floori((c.x + r) / HOME) + 1): for kz in range(floori((c.z - r) / HOME), floori((c.z + r) / HOME) + 1):
		for i: int in home.get(Vector2i(kx, kz), PackedInt32Array()):
			var k := kind[i]; var d := pos[i].distance_to(c); if d > SEEN[k] or not is_on(i): continue
			if k == FLOOD or k == STREET: s.append([maxf(0.0, d - (30.0 if k == FLOOD else 0.0)), i])
			else: o.append([d, i]); if k < WALL: dots.append([d, i])
	o.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0]); s.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0]); dots.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	var want := {}; for k in mini(o.size(), free_o.size() + _count(false)): want[o[k][1]] = k
	for k in mini(s.size(), free_s.size() + _count(true)): want[s[k][1]] = k
	for i: int in used: used[i][1] = float(LOOK[kind[i]][1]) if want.has(i) else 0.0
	for i: int in want:
		if used.has(i): _shade(i, used[i][0], want[i]); continue
		var spot := kind[i] == FLOOD or kind[i] == STREET; var pool := free_s if spot else free_o; if pool.is_empty(): continue
		var l: Light3D = pool.pop_back(); var k: Array = LOOK[kind[i]]; l.light_color = k[2]; l.visible = true; used[i] = [l, k[1], 0.0]; _shade(i, l, want[i])
		if spot: (l as SpotLight3D).spot_range = k[0]; (l as SpotLight3D).spot_angle = k[3]; l.global_transform = Transform3D(Basis.looking_at(dir[i], Vector3.UP if absf(dir[i].y) < 0.95 else Vector3.FORWARD), pos[i])
		else: (l as OmniLight3D).omni_range = k[0]; l.global_transform = Transform3D(Basis(), pos[i])
	var mm := near.multimesh; var n := mini(dots.size(), 260); mm.visible_instance_count = n; for k in n: _dot(mm, k, dots[k][1])
	for i: int in fires.keys(): if not is_on(i) or pos[i].distance_to(c) > 190.0: fires[i].until = 0.0; fires.erase(i)
	for q: Array in o: if kind[q[1]] == FIRE and not fires.has(q[1]): fires[q[1]] = Fx.emitter("fire", null, pos[q[1]] - Vector3(0, 0.4, 0), 1e9, 0.34)

func _shade(i: int, l: Light3D, rank: int) -> void:
	var on := rank < (shadows if l is OmniLight3D else maxi(1, shadows / 2)) and shadows > 0 and kind[i] != BEACON; if l.shadow_enabled != on: l.shadow_enabled = on

func _count(spot: bool) -> int:
	var n := 0; for i: int in used: if (used[i][0] is SpotLight3D) == spot: n += 1
	return n

# ---------------------------------------------------------------- what the light does
## How well lamps show somebody at this spot: 0 = shadow, about 0.6 = as good as daylight.
func light_at(p: Vector3) -> float:
	if night < 0.1: return 0.0
	if Game.time > _memo_t: _memo_t = Game.time + 0.4; _memo.clear()
	var key := Vector3i((p * 2.0).round()); if _memo.has(key): return _memo[key]
	var best := 0.0
	for i: int in grid.get(Vector2i(floori(p.x / GRID), floori(p.z / GRID)), PackedInt32Array()):
		var l: Array = LOOK[kind[i]]; var to := p - pos[i]; var d := to.length(); if d >= l[0] or not is_on(i): continue
		var q: float = sqrt(1.0 - d / l[0]) * l[5]
		if l[3] > 0.0 and d > 0.3: var edge := cos(deg_to_rad(l[3])); q *= clampf((dir[i].dot(to / d) - edge) / (1.0 - edge) * 3.0, 0.0, 1.0)
		if q > best and w.sees(pos[i], p): best = q
	for f in Maker.HungLight.all: best = maxf(best, f.at(p))
	_memo[key] = best; return best

## A bullet on its way from a to b: does it hit a lamp?
func shot(a: Vector3, b: Vector3) -> void:
	var n := clampi(ceili(a.distance_to(b) / 12.0), 1, 12); var seen := {}
	for k in n + 1:
		var q := a.lerp(b, float(k) / n); var g := Vector2i(floori(q.x / GRID), floori(q.z / GRID)); if seen.has(g): continue
		seen[g] = true
		for i: int in grid.get(g, PackedInt32Array()): if not broken.has(i) and kind[i] != FIRE and pos[i].distance_squared_to(q) < 220.0 and Geometry3D.get_closest_point_to_segment(pos[i], a, b).distance_to(pos[i]) < (0.32 if kind[i] == FLOOD else 0.24): smash(i)

func blast(p: Vector3, r: float) -> void:
	for kx in range(floori((p.x - r) / HOME), floori((p.x + r) / HOME) + 1): for kz in range(floori((p.z - r) / HOME), floori((p.z + r) / HOME) + 1):
		for i: int in home.get(Vector2i(kx, kz), PackedInt32Array()): if not broken.has(i) and pos[i].distance_to(p) < r and kind[i] != FIRE: smash(i)

func smash(i: int) -> void:
	if broken.has(i): return
	var lit := is_on(i); broken[i] = true; _memo.clear(); if used.has(i): used[i][1] = 0.0; used[i][2] = 0.0
	if glow_i.has(i): _dot(glow.multimesh, glow_i[i], i)
	Sfx.at("hit_glass", pos[i], -4.0); for k in 8: Fx.puff(pos[i], dir[i] * randf_range(0.2, 1.4) + Vector3(randfn(0, 0.7), randfn(0, 0.5), randfn(0, 0.7)), randf_range(0.015, 0.05), 0.012, randf_range(0.5, 1.0), Color(0.85, 0.93, 0.95, 0.75), 0.4, 9.8, 1.0, 9.0)
	if lit: Fx.light(pos[i], 5.0, 7.0, 0.10, Color(0.8, 0.9, 1.0)); for k in 7: Fx.glow(pos[i], dir[i] * randf_range(0.5, 2.0) + Vector3(randfn(0, 1.3), randf_range(0.0, 1.6), randfn(0, 1.3)), 0.012, 0.006, randf_range(0.2, 0.55), Color(1.0, 0.85, 0.5), 0.6, 9.8, 2.0, 0.03)
	_t = 0.0

## The building is gone, and its lamps with it.
func drop_item(id: int) -> void:
	for i: int in of_item.get(id, PackedInt32Array()):
		broken[i] = true
		if used.has(i): used[i][1] = 0.0
		if glow_i.has(i): _dot(glow.multimesh, glow_i[i], i)
