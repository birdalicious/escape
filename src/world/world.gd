class_name World
extends Node3D
## The running battlefield: map, sky, unit registry, senses (noise, sight, smoke) and per-frame housekeeping.

signal soldier_died(victim: Soldier, killer: Soldier)
signal loaded

var data: TerrainData; var terrain: Terrain; var veg: Vegetation; var structs: Structures; var roads := RoadGraph.new(); var nav := Nav.new(); var ai: Node; var units: Node3D; var fxroot: Node3D
var locations: Array = []; var runways: Array = []; var map_dir := ""; var map_name := ""
var soldiers: Array[Soldier] = []; var vehicles: Array[Node3D] = []; var crates: Array[Node3D] = []; var smokes: Array[Dictionary] = []
var beams: Array[Array] = []                  # lamps that show people up in the dark: [from, direction, cosine of half the angle, range, body to ignore]
var sun: DirectionalLight3D; var env: Environment; var wenv: WorldEnvironment; var sky: ShaderMaterial; var hour := 10.0; var time_speed := 0.0; var overcast := 0.35; var nvg := false; var lamps: Lamps; var ambience: Ambience
var cam_pos := Vector3.ZERO; var _hash := {}; var _hash_t := 0.0; var _near_t := 0.0; var _frame := 0; var stats := {"deaths": 0}

func _init() -> void:
	Game.world = self; physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_ON

func _exit_tree() -> void:
	if Game.world == self: Game.world = null
	Ballistics.shots.clear(); Fx.reset()

# ================================================================ loading
func load_map(name_: String, progress := Callable()) -> bool:
	map_name = name_; map_dir = "res://assets/terrain/%s/" % name_
	if name_.begins_with("user://") or name_.is_absolute_path(): map_dir = name_ if name_.ends_with("/") else name_ + "/"
	var step := func(t: String, f: float) -> void:
		if progress.is_valid(): progress.call(t, f)
	await step.call("Reading the map", 0.05); if is_inside_tree(): await get_tree().process_frame
	data = TerrainData.new(); if not data.load_dir(map_dir): return false
	units = Node3D.new(); units.name = "units"; add_child(units); fxroot = Node3D.new(); fxroot.name = "fx"; add_child(fxroot)
	_sky(); terrain = Terrain.new(); add_child(terrain); terrain.setup(data)
	await step.call("Growing trees", 0.25); await get_tree().process_frame
	veg = Vegetation.new(); add_child(veg); veg.setup(data)
	await step.call("Putting up buildings", 0.45); await get_tree().process_frame
	structs = Structures.new(); add_child(structs); structs.setup(data, _json("objects.json", {}))
	lamps = Lamps.new(); add_child(lamps); lamps.setup(self)
	await step.call("Paving roads", 0.75); await get_tree().process_frame
	roads.setup(_json("roads.json", {})); locations = _json("locations.json", []); nav.setup(self); runways.clear()
	for l: Dictionary in locations: if l.get("slots", {}).has("runway") and (l.slots.runway as Array).size() == 2: var r: Array = l.slots.runway; runways.append([Vector3(r[0][0], r[0][1], r[0][2]), Vector3(r[1][0], r[1][1], r[1][2])])
	await step.call("Briefing the troops", 0.9); await get_tree().process_frame
	ambience = Ambience.new(); ambience.name = "ambience"; add_child(ambience); ambience.setup(self)
	set_time(hour); loaded.emit(); return true

func _json(f: String, def: Variant) -> Variant:
	var s := FileAccess.get_file_as_string(map_dir + f); if s == "": return def
	var v: Variant = JSON.parse_string(s); return v if v != null else def

func fx_root() -> Node3D:
	return fxroot

# ================================================================ sky and light
func _sky() -> void:
	if Game.headless: return
	sun = DirectionalLight3D.new(); sun.shadow_enabled = Game.settings.shadow_quality > 0; sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS; sun.directional_shadow_max_distance = [80.0, 160.0, 260.0, 380.0][clampi(Game.settings.shadow_quality, 0, 3)]; sun.directional_shadow_split_1 = 0.055; sun.directional_shadow_split_2 = 0.16; sun.directional_shadow_split_3 = 0.42; sun.directional_shadow_fade_start = 0.85; sun.light_angular_distance = 0.0; sun.shadow_blur = 0.75; sun.shadow_bias = 0.05; sun.shadow_normal_bias = 1.4; sun.directional_shadow_blend_splits = true; add_child(sun)
	env = Environment.new(); sky = ShaderMaterial.new(); sky.shader = load("res://src/shaders/sky.gdshader"); sky.set_shader_parameter("noise_tex", MatLib.noise()); sky.set_shader_parameter("cloud_tex", load("res://assets/textures/clouds.png")); var s := Sky.new(); s.sky_material = sky; s.radiance_size = Sky.RADIANCE_SIZE_128; s.process_mode = Sky.PROCESS_MODE_INCREMENTAL
	env.background_mode = Environment.BG_SKY; env.sky = s; env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY; env.tonemap_mode = Environment.TONE_MAPPER_AGX; env.tonemap_exposure = 1.25; env.tonemap_white = 6.0
	env.ssao_enabled = Game.settings.ssao; env.ssao_radius = 1.6; env.ssao_intensity = 1.6; env.ssil_enabled = Game.settings.ssil; env.glow_enabled = Game.settings.glow; env.glow_intensity = 0.45; env.glow_bloom = 0.02; env.glow_hdr_threshold = 1.3
	env.fog_enabled = true; env.fog_mode = Environment.FOG_MODE_EXPONENTIAL; env.fog_density = 0.00016; env.fog_aerial_perspective = 0.55; env.fog_sky_affect = 0.0; env.fog_sun_scatter = 0.12; env.adjustment_enabled = true; env.adjustment_saturation = 1.12; env.adjustment_contrast = 1.04
	wenv = WorldEnvironment.new(); wenv.environment = env; add_child(wenv)

func sun_dir() -> Vector3:
	var a := (hour - 6.0) / 12.0 * PI; return Vector3(cos(a), sin(a) * 0.86, sin(a) * 0.48 + 0.08).normalized()        # rises in the east, stands in the south

## 0 = full day, 1 = deep night
func darkness() -> float:
	return 1.0 - smoothstep(-0.12, 0.10, sun_dir().y)

func set_time(h: float) -> void:
	hour = fposmod(h, 24.0); if lamps: lamps.set_time(hour, darkness())
	if sun == null: return
	var sd := sun_dir(); var up := sd.y; var night := darkness(); var dusk := (1.0 - smoothstep(0.02, 0.42, up)) * (1.0 - night); var ld := sd if up > -0.04 else Vector3(-sd.x * 0.6, 0.65, 0.45).normalized()
	sun.look_at_from_position(Vector3.ZERO, -ld, Vector3.UP); var warm := Color(1.0, 0.955, 0.88).lerp(Color(1.0, 0.60, 0.32), dusk); sun.light_color = warm if up > -0.04 else Color(0.55, 0.68, 1.0); sun.light_energy = (1.75 * smoothstep(-0.04, 0.16, up) if up > -0.04 else 0.34 * smoothstep(-0.04, -0.12, up)) * (1.0 - overcast * 0.35)
	var top := Color(0.13, 0.31, 0.64).lerp(Color(0.12, 0.20, 0.42), dusk).lerp(Color(0.020, 0.036, 0.085), night); var hz := Color(0.60, 0.71, 0.80).lerp(Color(0.90, 0.56, 0.36), dusk).lerp(Color(0.055, 0.085, 0.150), night)
	top = top.lerp(Color(0.42, 0.47, 0.52).lerp(Color(0.030, 0.040, 0.060), night), overcast * 0.35); hz = hz.lerp(Color(0.62, 0.65, 0.68).lerp(Color(0.045, 0.058, 0.080), night), overcast * 0.3)
	for kv: Array in [["top", top], ["horizon", hz], ["ground", hz.darkened(0.45)], ["sun_col", warm if up > -0.04 else Color(0.5, 0.6, 0.85)], ["night", night], ["sun_dir", ld], ["cover", 0.28 + overcast * 0.55], ["cloud_lit", Color(1, 0.98, 0.95).lerp(Color(1.0, 0.70, 0.52), dusk)], ["cloud_dark", Color(0.50, 0.56, 0.64).lerp(Color(0.46, 0.38, 0.45), dusk)]]: sky.set_shader_parameter(kv[0], kv[1])
	env.fog_light_color = hz.lerp(Color(0.66, 0.74, 0.82), 0.25 * (1.0 - night)); env.fog_light_energy = lerpf(0.92, 0.6, night); env.ambient_light_color = Color(0.13, 0.19, 0.31); env.ambient_light_sky_contribution = lerpf(1.0, 0.45, night); env.ambient_light_energy = lerpf(1.0, 1.15, night); env.tonemap_exposure = lerpf(1.25, 1.7, night); env.background_energy_multiplier = 1.0

# ================================================================ per frame
func _process(dt: float) -> void:
	if data == null or structs == null or nav.cn == 0: return
	var cam := get_viewport().get_camera_3d(); if cam: cam_pos = cam.get_global_transform_interpolated().origin
	elif Game.player: cam_pos = Game.player.global_position
	_stream(dt)
	if sky: sky.set_shader_parameter("t_now", Game.time)
	if time_speed > 0.0: set_time(hour + dt * time_speed / 3600.0)
	_pose_rigs(dt, cam)

func _stream(dt: float) -> void:
	_frame += 1; RenderingServer.global_shader_parameter_set("cam_pos", cam_pos); terrain.update(cam_pos); veg.update(cam_pos, dt); structs.update(cam_pos); Sfx.set_listener(cam_pos)

## The game stands still but the camera moves (Zeus): the ground, trees and houses around it still have to appear.
func look_around(dt: float, cam: Camera3D) -> void:
	cam_pos = cam.global_position; _stream(dt); _pose_rigs(dt, cam)

func _pose_rigs(dt: float, cam: Camera3D) -> void:
	for s in soldiers:
		if s.rig == null or not s.rig.visible or not s.is_inside_tree(): continue
		var r := s.rig; var d := s.global_position.distance_to(cam_pos); var every := 1; var det := 0
		if not Game.is_player(s):
			if s.has_meta("rest"): if d > 60.0 or _frame % 6 != 0: continue
			if d > 900.0: every = 12; det = 2
			elif d > 350.0: every = 6; det = 2
			elif d > 120.0: every = 3; det = 1
			elif d > 45.0: every = 2
			if cam and not cam.is_position_in_frustum(s.global_position + Vector3(0, 0.9, 0)) and d > 4.0: every *= 4
		r.set_meta("acc", (r.get_meta("acc", 0.0) as float) + dt)
		if (_frame + s.get_index()) % every != 0: continue
		var a: float = r.get_meta("acc"); r.set_meta("acc", 0.0); r.pose(minf(a, 0.25), det); if s.light_on: s.update_light()

func _physics_process(dt: float) -> void:
	if nav.cn == 0: return
	_hash_t -= dt; _near_t -= dt
	if _hash_t <= 0.0: _hash_t = 0.2; _rehash(); _gather_beams()
	if _near_t <= 0.0:
		_near_t = 0.5; var pts: Array[Vector3] = [cam_pos]
		for s in soldiers: if not s.dead and s.sim_lod == 0 and s.vehicle == null: pts.append(s.global_position)
		for v in vehicles: if v is RigidBody3D and not v.sleeping: pts.append(v.global_position)
		veg.need_colliders(pts, 26.0)
	nav.tick()
	var i := 0
	while i < smokes.size():
		if Game.time > smokes[i].until: smokes[i] = smokes[-1]; smokes.pop_back()
		else: i += 1

func _rehash() -> void:
	_hash.clear()
	for s in soldiers:
		if not s.is_inside_tree(): continue
		var p := s.global_position; var k := Vector2i(floori(p.x / 50.0), floori(p.z / 50.0)); if not _hash.has(k): _hash[k] = [] as Array[Soldier]
		_hash[k].append(s)

func register_soldier(s: Soldier) -> void:
	if s not in soldiers: soldiers.append(s)

func unregister_soldier(s: Soldier) -> void:
	soldiers.erase(s)
	for k: Vector2i in _hash: (_hash[k] as Array).erase(s)

# ================================================================ queries
func height_at(x: float, z: float) -> float: return data.height(x, z)
func listener_dist(p: Vector3) -> float: return p.distance_to(cam_pos)
func space() -> PhysicsDirectSpaceState3D: return get_world_3d().direct_space_state

func ray(a: Vector3, b: Vector3, mask := C.MASK_BULLET, ex: Array[RID] = []) -> Dictionary:
	return space().intersect_ray(PhysicsRayQueryParameters3D.create(a, b, mask, ex))

func ground(p: Vector3) -> Vector3:
	return Vector3(p.x, data.height(p.x, p.z), p.z)

## Highest floor below y + 0.6 (terrain or structure).
func floor_at(p: Vector3, y: float) -> float:
	var h := data.height(p.x, p.z); return h if y - h < 1.2 else y

func drop(p: Vector3, up := 2.5) -> Vector3:
	var h := ray(p + Vector3(0, up, 0), p + Vector3(0, -30, 0), C.L_WORLD); return h.position if h else ground(p)

## A spot near `p` where a man has room to stand: not in a wall, a tree, a vehicle or deep water.
func room(p: Vector3, reach := 14.0) -> Vector3:
	var sp := get_world_3d().direct_space_state; var q := PhysicsShapeQueryParameters3D.new(); var c := CapsuleShape3D.new(); c.radius = 0.5; c.height = 1.5; q.shape = c; q.collision_mask = C.L_WORLD | C.L_TREE | C.L_VEHICLE | C.L_FENCE; var r := 0.0; var a := 0.0
	while r <= reach:
		var g := ground(p + Vector3(cos(a), 0, sin(a)) * r); q.transform.origin = g + Vector3(0, 1.15, 0)
		if water_depth(g) < 0.6 and sp.intersect_shape(q, 1).is_empty(): return g
		r += 0.45; a += 2.4
	return ground(p)

## Water surface minus feet height (negative above water, -100 on dry land).
func water_depth(p: Vector3) -> float:
	var y := data.water_y(p.x, p.z); return y - p.y if y > -1e5 else -100.0

func surface_at(p: Vector3) -> String:
	if p.y - data.height(p.x, p.z) > 0.32:
		var h := ray(p + Vector3(0, 0.4, 0), p + Vector3(0, -0.6, 0), C.L_WORLD | C.L_VEHICLE)
		if h: var m := material_of(h); return m if m != "terrain" else data.surface(p.x, p.z)
	return data.surface(p.x, p.z)

func material_of(h: Dictionary) -> String:
	var inf: Dictionary = structs.body_info.get(h.rid, {}); if not inf.is_empty(): return inf.cls[mini(h.shape, inf.cls.size() - 1)]
	if veg.body_info.has(h.rid): return "tree"
	var c: Object = h.collider; if c and c.has_meta("mat"): return c.get_meta("mat")
	return "metal" if c is RigidBody3D else "concrete"

func break_glass(h: Dictionary, dir: Vector3) -> void:
	structs.break_pane(h.rid, h.shape, dir)

func soldiers_near(p: Vector3, r: float) -> Array[Soldier]:
	var out: Array[Soldier] = []; var a := Vector2i(floori((p.x - r - 2.0) / 50.0), floori((p.z - r - 2.0) / 50.0)); var b := Vector2i(floori((p.x + r + 2.0) / 50.0), floori((p.z + r + 2.0) / 50.0)); var r2 := r * r
	for z in range(a.y, b.y + 1): for x in range(a.x, b.x + 1):
		for s: Variant in _hash.get(Vector2i(x, z), []): if is_instance_valid(s) and s.is_inside_tree() and s.global_position.distance_squared_to(p) <= r2: out.append(s)
	return out

func soldiers_along(p: Vector3, dir: Vector3, reach: float, width: float) -> Array[Soldier]:
	var out: Array[Soldier] = []; var w2 := width * width
	for s in soldiers:
		if not s.is_inside_tree(): continue
		var v := s.global_position - p; var t := v.dot(dir); if t < -4.0 or t > reach: continue
		if v.length_squared() - t * t < w2: out.append(s)
	return out

func vehicles_near(p: Vector3, r: float) -> Array[Node3D]:
	var out: Array[Node3D] = []
	for v in vehicles: if is_instance_valid(v) and v.is_inside_tree() and v.global_position.distance_to(p) <= r: out.append(v)
	return out

## Fraction of sight (0..1) that survives smoke, forest and tall crops between two points.
func clarity(a: Vector3, b: Vector3) -> float:
	var k := 1.0; var ab := b - a; var l := ab.length(); if l < 0.5: return 1.0
	for s in smokes:
		var c: Vector3 = s.p; var r: float = s.r * minf(1.0, (Game.time - s.t0) / 4.0 + 0.1); var u := clampf((c - a).dot(ab) / (l * l), 0.0, 1.0); var dd := (a + ab * u).distance_to(c); if dd < r: k *= clampf(dd / r, 0.02, 1.0) * 0.35
	if l > 14.0:
		var n := mini(int(l / 14.0), 24); var st := ab / float(n + 1)
		for i in range(1, n + 1):
			var p := a + st * i; var h := p.y - data.height(p.x, p.z); if h > 13.0: continue
			var f := data.forest(p.x, p.z); if f > 0.3: k *= exp(-f * l / n / (46.0 if h < 5.0 else 24.0))
			if h < 2.0:
				var cr := TerrainData.crop_of(data.field_id(p.x, p.z))
				if cr == "corn": k *= exp(-l / n / 7.0)
				elif cr == "wheat" and h < 0.9: k *= exp(-l / n / 12.0)
			if k < 0.03: return 0.0
	return k

func sees(a: Vector3, b: Vector3, ex: Array[RID] = []) -> bool:
	return ray(a, b, C.MASK_SIGHT, ex).is_empty()

func _gather_beams() -> void:
	beams.clear(); if darkness() < 0.2: return
	for v: Vehicle in vehicles: if v.lights and not v.wrecked: beams.append(v.beam())
	for s in soldiers: if s.light_on and not s.dead and s.vehicle == null: beams.append([s.muzzle_point(), s.look_dir(), 0.93, 40.0, s.get_rid()])

## How brightly somebody's lamp lights up this point: 0 = not at all, 1 = caught in the middle of the beam.
func lit(p: Vector3) -> float:
	var k := 0.0
	for b in beams:
		var to := p - (b[0] as Vector3); var l := to.length(); if l > b[3] or l < 0.4: continue
		var c := (b[1] as Vector3).dot(to / l); if c < b[2]: continue
		var q: float = clampf((c - b[2]) / (1.0 - b[2]) * 2.5, 0.0, 1.0) * sqrt(1.0 - l / b[3]); if q > k and sees(b[0], p, [b[4]] as Array[RID]): k = q
	return maxf(k, lamps.light_at(p)) if lamps else k

func add_smoke(p: Vector3, r: float, dur: float) -> void:
	smokes.append({"p": p + Vector3(0, r * 0.25, 0), "r": r, "until": Game.time + dur, "t0": Game.time}); Fx.smoke_cloud(p, r, dur - 8.0)

## Best thing to lock on to inside a cone. kind "ground" or "air".
func find_lock(eye: Vector3, dir: Vector3, kind: String, cone_deg: float, max_d: float, side: int, own := RID()) -> Node3D:
	var best: Node3D = null; var ba := deg_to_rad(cone_deg)
	for v in vehicles:
		if not is_instance_valid(v) or v.wrecked: continue
		var air: bool = v.kind in ["heli", "plane"]; if air and v.altitude() < 4.0: air = false
		if (kind == "air") != air: continue
		var t := v.global_position + Vector3(0, 1.2, 0); var dd := eye.distance_to(t); if dd > max_d or dd < 20.0: continue
		if v.side_now() == side and v.crew_count() > 0: continue
		var a := dir.angle_to(t - eye); if a < ba and sees(eye, t, [v.get_rid(), own]) and clarity(eye, t) > 0.15: ba = a; best = v
	return best

func location(id: String) -> Dictionary:
	for l: Dictionary in locations: if l.id == id: return l
	return {}

func locations_of(kind: String) -> Array:
	return locations.filter(func(l: Dictionary) -> bool: return l.kind == kind)

func nearest_place(p: Vector3, kinds := ["town"]) -> Dictionary:
	var best := {}; var bd := INF
	for l: Dictionary in locations: if l.kind in kinds: var dd := Vector2(l.x - p.x, l.z - p.z).length(); if dd < bd: bd = dd; best = l
	return best

# ================================================================ events
func noise(p: Vector3, r: float, by: Soldier) -> void:
	if ai: ai.on_noise(p, r, by)

func warn_grenade(g: Node3D) -> void:
	if ai: ai.on_grenade(g)

func on_hurt(s: Soldier, by: Soldier, amount: float) -> void:
	if ai: ai.on_hurt(s, by, amount)
	if Game.mode and Game.mode.has_method("on_hurt"): Game.mode.on_hurt(s, by, amount)

func on_death(s: Soldier, by: Soldier) -> void:
	stats.deaths += 1; if ai: ai.on_death(s, by)
	soldier_died.emit(s, by)

func on_vehicle_lost(v: Vehicle, by: Soldier) -> void:
	stats["vehicles"] = stats.get("vehicles", 0) + 1; if ai: ai.on_vehicle_lost(v, by)
	if mode_hook("on_vehicle_lost"): Game.mode.on_vehicle_lost(v, by)

func mode_hook(f: String) -> bool:
	return Game.mode != null and Game.mode.has_method(f)

func spawn_vehicle(id: String, p: Vector3, yaw := 0.0, pal := "") -> Vehicle:
	var n := data.normal(p.x, p.z, 2.0); var b := Basis(Vector3.UP, yaw); var f := -b.z; f = (f - n * f.dot(n)).normalized(); var x := Transform3D(Basis.looking_at(f, n) if n.y < 0.999 else b, p + Vector3(0, 0.02, 0)); return Vehicle.create(id, pal, x)

func blast(p: Vector3, x: Dictionary, by: Soldier, o: Dictionary) -> void:
	var kg: float = x.kg; var r := 3.3 * pow(kg, 0.3333)
	for v in vehicles_near(p, r * 3.0 + 9.0): if v.has_method("take_blast"): v.take_blast(p, x, by, o)
	if kg > 1.5: veg.blast(p, r * 0.8)
	if lamps: lamps.blast(p, r * 1.5)
	for id: int in structs.live.keys():
		var l: Dictionary = structs.live[id]; if not (l.glass as RID).is_valid(): continue
		if (structs.items[id].x.origin as Vector3).distance_to(p) > r * 6.0 + structs.p_radius(id): continue
		var pr: Structures.Proto = structs.protos[structs.items[id].type]
		for i in pr.panes.size(): var c: Vector3 = structs.items[id].x * (pr.panes[i].x as Transform3D).origin; if c.distance_to(p) < r * 6.0: structs.break_pane(l.glass, i, (c - p).normalized())
	for c in crates: if is_instance_valid(c) and c is RigidBody3D and c.global_position.distance_to(p) < r * 2.0: c.apply_central_impulse((c.global_position - p).normalized() * 90.0 * pow(kg, 0.4) / (1.0 + c.global_position.distance_to(p)))

# ================================================================ spawning
var side_of := {}                                            # faction -> side, where a mode has its own idea of who is friends with whom
func spawn_soldier(faction: String, role: String, p: Vector3, yaw := 0.0) -> Soldier:
	var s := Soldier.new(); s.display_name = Loadouts.random_name(); s.look_yaw = yaw; Loadouts.equip(s, faction, role); s.side = side_of.get(faction, s.side); s.load_mass = s.inv.mass(); units.add_child(s); s.global_position = p; s.reset_physics_interpolation(); return s
