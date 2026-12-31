class_name VehicleVis
extends RefCounted
## Everything you see and hear of a vehicle that does not change the simulation.

var v: Vehicle; var steer_node: Node3D; var steer_r := 0.0; var steer_rest: Transform3D; var tracks: Array = [null, null]; var rotors: Array[Array] = []; var surfs := {}; var gears: Array[Node3D] = []; var gear_vis := 1.0; var bipod: Node3D; var collar: Node3D; var gear_rest: Array[Transform3D] = []; var glass: Array[MeshInstance3D] = []
var shaft: ShaderMaterial; var shaft_t := 0.0; var snd := {}; var snd_on := false; var own := {}; var soft := 0.0; var flyby_t := 0.0; var past := PackedVector3Array(); var past_t := 0.0; var fires: Array[Dictionary] = []; var ex: Array[Dictionary] = []; var dust: Array[Dictionary] = []; var lamps: Array[SpotLight3D] = []; var heads: Array[Node3D] = []; var smoke: Dictionary = {}; var leak: Dictionary = {}; var spin := 0.0; var radar: Node3D; var discs: Array[MeshInstance3D] = []; var _t := 0.0; var tossed: RigidBody3D; var _far := false; var beacon: OmniLight3D

func setup(veh: Vehicle, root: Node3D) -> void:
	v = veh; steer_node = C.find(root, "steer")
	if steer_node: steer_rest = steer_node.transform; for m in MatLib.find_meshes(steer_node): steer_r = m.get_aabb().size.x * 0.5; break
	for i in 2: tracks[i] = C.find(root, ["track_l", "track_r"][i])
	for r: Array in [["rotor_main", Vector3.UP, 6.4], ["rotor_tail", Vector3.RIGHT, 28.0], ["prop_1", Vector3.BACK, 40.0], ["prop_2", Vector3.BACK, 40.0]]: var n := C.find(root, r[0]); if n: rotors.append([n, r[1], r[2] * TAU, n.transform.basis, _disc(n, r[1])])
	for s: String in ["aileron_l", "aileron_r", "elevator_l", "elevator_r", "rudder", "rudder_l", "rudder_r", "flap_l", "flap_r"]: var n := C.find(root, s); if n: surfs[s] = [n, n.transform.basis]
	if v.id == "static_mortar": bipod = C.find(root, "bipod"); collar = C.find(root, "collar")
	for s: String in ["gear_front", "gear_l", "gear_r"]: var n := C.find(root, s); if n: gears.append(n); gear_rest.append(n.transform)
	radar = C.find(root, "radar")
	for s: String in ["light_head_l", "light_head_r"]: var n := C.find(root, s); if n: heads.append(n)
	for w in (v.drive.wheels if v.drive is DriveGround else []): (w.node as Node3D).physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	for n: Variant in [steer_node, radar] + rotors.map(func(r: Array) -> Node3D: return r[0]) + gears + surfs.values().map(func(s: Array) -> Node3D: return s[0]): if n: (n as Node3D).physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	for m in MatLib.find_meshes(root): m.gi_mode = GeometryInstance3D.GI_MODE_DISABLED; m.visibility_range_end = clampf(v.box.size.length() * 420.0, 900.0, 6000.0)

func _disc(n: Node3D, axis: Vector3) -> MeshInstance3D:
	if Game.headless: return null
	var r := 0.0; for m in MatLib.find_meshes(n): var a := m.get_aabb(); r = maxf(r, maxf(absf(a.position.z), absf(a.end.z)) if axis != Vector3.BACK else maxf(absf(a.position.x), absf(a.end.y)))
	var q := MeshInstance3D.new(); var c := CylinderMesh.new(); c.top_radius = r; c.bottom_radius = r; c.height = 0.004; c.radial_segments = 40; c.rings = 1; q.mesh = c; var sm := ShaderMaterial.new(); sm.shader = load("res://src/shaders/rotor.gdshader"); sm.set_shader_parameter("radius", r); q.material_override = sm; q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; q.visible = false
	n.get_parent().add_child(q); q.position = n.position; if axis == Vector3.RIGHT: q.rotation.z = PI * 0.5
	elif axis == Vector3.BACK: q.rotation.x = PI * 0.5
	return q

func tick(dt: float) -> void:
	var w := Game.world; var d: float = w.listener_dist(v.global_position) if w else 0.0; _t -= dt
	if _t <= 0.0: _t = 0.25; _sounds(d); _effects(d)
	if snd_on: _mix(dt, d)
	_extra(dt, d)
	if v.wrecked: return
	if d > 1400.0 and v.kind in ["wheeled", "tracked", "static"]: return
	if v.drive is DriveGround: _ground(dt, d)
	elif v.drive is DriveAir: _air(dt, d)
	if bipod and collar: var p := C.rel_xform(collar, bipod.get_parent() as Node3D).origin; bipod.position = p; bipod.scale.y = clampf((p.y + 0.1) / 0.70, 0.25, 1.6)          # the legs follow the barrel
	if radar and v.crew_count() > 0: radar.rotate_y(dt * 2.4)

func _ground(dt: float, _d: float) -> void:
	var dr: DriveGround = v.drive
	if v.parked and absf(dr.speed) < 0.05: return
	for w in dr.wheels:
		var sp: float = w.sv if w.touch and not dr.tracked else (dr.track_v[0 if w.side < 0 else 1] if dr.tracked else w.sv * 0.98); w.spin = fposmod(w.spin + sp / maxf(w.r, 0.1) * dt, TAU); var off := w.drop if w.road else 0.0
		w.node.transform = Transform3D(Basis(Vector3.UP, -w.steer) * Basis(Vector3.RIGHT, -w.spin), w.rest + Vector3(0, clampf(off, -0.2, 0.26) if v.sim_lod == 0 else 0.0, 0))
	if dr.tracked: for i in 2: if tracks[i]: dr.scroll[i] = fposmod(dr.scroll[i] + dr.track_v[i] * dt / 0.16, 1000.0); for m in MatLib.find_meshes(tracks[i]): m.set_instance_shader_parameter("scroll", -dr.scroll[i])
	if steer_node: steer_node.transform = steer_rest * Transform3D(Basis(Vector3.BACK, -dr.str_now * 5.0), Vector3.ZERO)

func _air(dt: float, d: float) -> void:
	var dr: DriveAir = v.drive; var rs := dr.spool; spin = fposmod(spin + dt * rs, 1000.0)
	for r in rotors:
		var lost: bool = dr.heli and (v.comp.rotor <= 0.02 if r[1] == Vector3.UP else v.comp.tail <= 0.05); if lost != (r[0] as Node3D).has_meta("lost"): _shed(r, lost, d)
		if lost: continue
		var pr: float = rs if dr.heli else rs * (0.35 + 0.65 * dr.throttle); (r[0] as Node3D).transform.basis = (r[0] as Node3D).transform.basis.rotated(r[1], -fposmod(r[2] * pr * dt, TAU)).orthonormalized()
		if r[4]: r[4].visible = pr > 0.25; (r[4].material_override as ShaderMaterial).set_shader_parameter("amount", clampf((pr - 0.25) * 1.6, 0.0, 1.0)); (r[0] as Node3D).visible = pr < 0.8 or dr.heli and r[1] == Vector3.UP
	if not dr.heli:
		var s := dr.surf
		for k: String in surfs:
			var n: Node3D = surfs[k][0]; var a := 0.0; var ax := Vector3.RIGHT
			match k:
				"aileron_l": a = s.x * 0.35
				"aileron_r": a = -s.x * 0.35
				"elevator_l", "elevator_r": a = -s.y * 0.35
				"flap_l", "flap_r": a = dr.flap_t * 0.6
				_: a = s.z * 0.4; ax = Vector3.UP
			n.transform.basis = (surfs[k][1] as Basis) * Basis(ax, a)
		if v.def.id != "plane_light": for i in gears.size(): gears[i].transform = gear_rest[i] * Transform3D(Basis(Vector3.RIGHT, (1.0 - dr.gear_t) * (1.5 if i == 0 or v.id == "jet_cas_west" else -1.5)), Vector3.ZERO); gears[i].visible = dr.gear_t > 0.03
	elif v.id == "heli_attack_east" and not gears.is_empty():
		var want := 0.0 if dr.air > 14.0 else 1.0; if gear_vis != want: gear_vis = move_toward(gear_vis, want, dt / 1.8); for i in gears.size(): gears[i].transform = gear_rest[i] * Transform3D(Basis(Vector3.RIGHT, (gear_vis - 1.0) * 1.45), Vector3.ZERO)
	if d < 900.0 and dr.heli and rs > 0.5 and Game.world and dr.air < 16.0 and randf() < dt * 22.0:                                           # rotor wash
		var a := randf() * TAU; var rr: float = v.def.rotor * randf_range(0.35, 0.65); var p := v.global_position + Vector3(cos(a) * rr, 0, sin(a) * rr); var wy: float = Game.world.data.water_y(p.x, p.z); var gy: float = Game.world.height_at(p.x, p.z); var wet := wy > gy; p.y = maxf(gy, wy if wet else gy) + 0.2
		Fx.puff(p, Vector3(cos(a), 0.12, sin(a)) * randf_range(5, 10), 0.6, 3.4, randf_range(1.0, 2.2), Color(0.86, 0.9, 0.94, 0.25) if wet else Color(0.55, 0.47, 0.34, 0.22 * (1.0 - dr.air / 18.0)), 1.6)

## A rotor comes off and whirls away on its own; a repair puts a new one on.
func _shed(r: Array, lost: bool, d: float) -> void:
	var n: Node3D = r[0]; n.visible = not lost; if r[4]: r[4].visible = false
	if not lost: n.remove_meta("lost"); return
	n.set_meta("lost", true); if d > 1800.0 or Game.world == null: return
	var b := RigidBody3D.new(); var main: bool = r[1] == Vector3.UP; b.mass = 180.0 if main else 25.0; b.collision_layer = C.L_DEBRIS; b.collision_mask = C.L_WORLD; b.gravity_scale = 0.55; var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); var l: float = v.def.rotor * (0.7 if main else 0.12); bx.size = Vector3(l, 0.12, l) if main else Vector3(0.12, l, l); cs.shape = bx; b.add_child(cs)
	var m := n.duplicate() as Node3D; m.visible = true; b.add_child(m); m.transform = Transform3D(n.transform.basis, Vector3.ZERO); var x := (n.get_parent() as Node3D).global_transform; Game.world.add_child(b); b.global_transform = Transform3D(x.basis.orthonormalized(), n.global_position); b.reset_physics_interpolation()
	var ax: Vector3 = b.global_basis * (r[1] as Vector3); b.linear_velocity = v.linear_velocity * 0.8 + ax * randf_range(5.0, 9.0) * (1.0 if main else -signf(v.points.tail.x + 0.001) * -1.0) + Vector3(randf_range(-6, 6), randf_range(0, 3), randf_range(-6, 6)); b.angular_velocity = -ax * (9.0 if main else 30.0) + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)); b.angular_damp = 0.3
	for i in 6: Fx.impact(n.global_position, Vector3.UP, "metal", 0.03)
	Sfx.at("crash", n.global_position, 3.0, 1.5 if main else 2.0, "", 500.0); b.get_tree().create_timer(25.0).timeout.connect(b.queue_free)

# ---------------------------------------------------------------- effects that run on their own
func _effects(d: float) -> void:
	if not Fx.enabled: return
	var near := d < 420.0 and v.engine_on and not v.wrecked
	if near and ex.is_empty() and v.kind in ["wheeled", "tracked"]:
		for i in range(1, 3): var n := C.find(v.model, "exhaust_%d" % i); if n: ex.append(Fx.emitter("exhaust", n, Vector3.ZERO, 1e9, 1.0 if v.mass < 4000.0 else 2.0))
	elif not near and not ex.is_empty(): for e in ex: e.until = -1.0
	if not near: ex = []
	for e in ex: e.rate = 0.35 + 1.6 * absf(v.drive.throttle) if v.drive is DriveGround else 1.0
	if near and v.drive is DriveGround:
		var dr: DriveGround = v.drive; var on := absf(dr.speed) > 4.0 and dr.surf_now not in ["road", "concrete"] and dr.grounded > 0
		if on and dust.is_empty(): for sx: float in [-1.0, 1.0]: dust.append(Fx.emitter("dust", v, Vector3(sx * v.half.x * 0.75, 0.15, v.half.z * 0.85), 1e9, 0.9 if v.mass < 4000.0 else 1.5))
		for e in dust: e.on = on; e.rate = clampf(absf(dr.speed) / 14.0, 0.2, 1.6)
	elif not dust.is_empty(): for e in dust: e.until = -1.0
	if not near: dust = []
	var hurt: bool = v.comp.engine < 0.55 or v.hull < 0.45
	if hurt and smoke.is_empty() and not v.wrecked and v.burning < 0.0 and v.kind != "static": smoke = Fx.emitter("damage", v, v.points.engine + Vector3(0, 0.3, 0), 1e9, 1.0 if v.hull > 0.3 else 2.0)
	elif not smoke.is_empty() and (not hurt or v.wrecked): smoke.until = -1.0; smoke = {}
	var drips: bool = v.comp.fuel < 0.35 and v.fuel > 0.0 and not v.wrecked and v.kind != "static" and d < 1500.0
	if drips and leak.is_empty(): leak = Fx.emitter("leak", v, v.points.fuel, 1e9, 1.0)
	elif not drips and not leak.is_empty(): leak.until = -1.0; leak = {}
	_lights(d)

func _lights(d: float) -> void:
	var on := v.lights and not v.wrecked and d < (700.0 if v.lamp_node == null else 1800.0)
	if on and lamps.is_empty() and v.lamp_node: _search_lamp()
	if on and lamps.is_empty(): for h in heads: var l := SpotLight3D.new(); l.spot_range = 70.0; l.spot_angle = 28.0; l.light_energy = 9.0; l.light_color = Color(1, 0.94, 0.8); l.shadow_enabled = d < 60.0 and lamps.is_empty(); h.add_child(l); l.rotation.x = -0.06; lamps.append(l)
	for l in lamps: l.visible = on
	if on and shaft and Game.time > shaft_t:
		shaft_t = Game.time + 0.07; var b := v.beam(); var hit: Dictionary = Game.world.ray(b[0], (b[0] as Vector3) + (b[1] as Vector3) * 150.0, C.L_WORLD, [v.get_rid()] as Array[RID])
		shaft.set_shader_parameter("cut", 150.0 if hit.is_empty() else (hit.position as Vector3).distance_to(b[0]) + 1.0)

func _search_lamp() -> void:
	var l := SpotLight3D.new(); l.spot_range = 260.0; l.spot_angle = 6.0; l.spot_attenuation = 0.4; l.light_energy = 60.0; l.light_color = Color(1.0, 0.95, 0.82); l.shadow_enabled = true; l.distance_fade_enabled = true; l.distance_fade_begin = 1400.0; l.distance_fade_length = 300.0; v.lamp_node.add_child(l); lamps.append(l)
	var c := CylinderMesh.new(); c.bottom_radius = 0.24; c.top_radius = 0.24 + 150.0 * tan(deg_to_rad(5.2)); c.height = 150.0; c.radial_segments = 40; c.rings = 6; c.cap_top = false; c.cap_bottom = false
	var sm := ShaderMaterial.new(); sm.shader = load("res://src/shaders/beam.gdshader"); var q := MeshInstance3D.new(); q.mesh = c; q.material_override = sm; q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; l.add_child(q); q.position = Vector3(0, 0, -75.0); q.rotation.x = -PI * 0.5; shaft = sm

func fire(on: bool) -> void:
	for f in fires: f.until = -1.0
	fires = []
	if on: var s := clampf(v.half.x * 0.9, 0.7, 2.0); fires = [Fx.emitter("fire", v, v.points.engine + Vector3(0, 0.2, 0), 1e9, s)]

func wreck() -> void:
	fire(false); var s := clampf(v.half.x, 0.6, 2.2); if v.kind != "static": Fx.emitter("fire", v, Vector3(0, v.box.get_center().y, 0), randf_range(45, 90), s); Fx.emitter("wreck", v, Vector3(0, v.box.end.y * 0.8, 0), randf_range(150, 300), s)
	MatLib.apply(v.model, v.palette, "burn"); for k: String in snd: if is_instance_valid(snd[k]): snd[k].queue_free()
	snd = {}; snd_on = false; for l in lamps: l.queue_free()
	for k: String in own: if is_instance_valid(own[k].p): own[k].p.queue_free()
	own = {}
	lamps = []; for r in rotors: if r[4]: r[4].visible = false; (r[0] as Node3D).visible = not (r[0] as Node3D).has_meta("lost")
	if v.drive is DriveGround and not v.drive.tracked: for w: DriveGround.Wheel in v.drive.wheels: w.hp = 0.0; w.node.transform = Transform3D(w.node.transform.basis, w.rest + Vector3(0, 0.1, 0))

func track_broken(part: String) -> void:
	var t: Node3D = tracks[0 if part == "track_l" else 1]; if t: t.visible = false
	Fx.impact(v.global_transform * Vector3(-v.half.x if part == "track_l" else v.half.x, 0.4, 0), Vector3.UP, "metal", 0.3)

func fix_tracks() -> void:
	for t: Variant in tracks: if t: t.visible = true

## Ammunition cook-off throws the turret clear.
func toss_turret() -> void:
	if v.turrets.is_empty() or Game.world == null or v.def.threat not in ["mbt", "ifv", "apc", "arty", "aa"] or tossed: return
	var t := v.turrets[0].base; if t == v.model: return
	var b := RigidBody3D.new(); b.mass = v.mass * 0.15; b.collision_layer = C.L_DEBRIS; b.collision_mask = C.L_WORLD | C.L_VEHICLE; var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(v.half.x * 1.3, 0.7, v.half.x * 1.5); cs.shape = bx; cs.position.y = 0.35; b.add_child(cs); Game.world.add_child(b); var x := t.global_transform; b.global_transform = Transform3D(x.basis.orthonormalized(), x.origin + Vector3(0, 0.6, 0))
	t.get_parent().remove_child(t); b.add_child(t); t.transform = Transform3D.IDENTITY; MatLib.apply(t, v.palette, "burn"); b.linear_velocity = Vector3(randf_range(-3, 3), randf_range(8, 14), randf_range(-3, 3)); b.angular_velocity = Vector3(randf_range(-3, 3), randf_range(-2, 2), randf_range(-3, 3)); tossed = b; Fx.emitter("fire", b, Vector3(0, 0.2, 0), 25.0, 0.9); v.turrets.clear()

# ---------------------------------------------------------------- sound
## Recorded engine speeds of the idle and the high loop, so both stay in tune through the crossfade.
const REVS := {"car": [850.0, 3900.0], "truck": [650.0, 2000.0], "apc": [700.0, 2300.0], "tank": [650.0, 1900.0], "tankt": [650.0, 1900.0], "quad": [1350.0, 6300.0]}
const LOOPS := {"car": ["car_idle_loop", "car_high_loop", 330.0], "truck": ["truck_idle_loop", "truck_high_loop", 480.0], "quad": ["quad_idle_loop", "quad_high_loop", 380.0], "apc": ["apc_idle_loop", "apc_high_loop", 750.0], "tank": ["tank_idle_loop", "tank_high_loop", 1000.0], "tankt": ["turbine_tank_loop", "tank_high_loop", 900.0],
	"heli_light": ["heli_turbine_loop", "rotor_light_loop", 2400.0], "heli_heavy": ["heli_turbine_loop", "rotor_heavy_loop", 3400.0], "jet": ["jet_idle_loop", "jet_power_loop", 5200.0], "prop": ["prop_idle_loop", "prop_high_loop", 1500.0]}

func _sounds(d: float) -> void:
	var l: Array = LOOPS.get(v.def.snd, LOOPS.car); var spooled: float = v.drive.spool if v.drive is DriveAir else 0.0; var want: bool = (v.engine_on or spooled > 0.08) and not v.wrecked and d < l[2] * 1.05 and v.kind != "static" and Sfx.live()
	if want == snd_on: return
	snd_on = want
	if want:
		snd = {"a": Sfx.loop(l[0], v, -60.0, l[2]), "b": Sfx.loop(l[1], v, -60.0, l[2])}
		if v.drive is DriveGround: snd["roll"] = Sfx.loop("tracks_loop" if v.drive.tracked else "tyres_road_loop", v, -60.0, 420.0 if v.drive.tracked else 140.0); snd["dirt"] = Sfx.loop("tyres_dirt_loop", v, -60.0, 140.0); snd["skid"] = Sfx.loop("skid_loop", v, -60.0, 180.0)
		elif v.kind == "heli": snd["far"] = Sfx.loop("rotor_far_loop", v, -60.0, 4500.0)
		elif v.def.snd == "jet": snd["far"] = Sfx.loop("jet_far_loop", v, -60.0, 7000.0); snd.a.unit_size = 90.0; snd.b.unit_size = 190.0; snd.far.unit_size = 300.0
		if v.drive is DriveAir: past.clear(); for k: String in snd: snd[k].top_level = true; snd[k].global_position = v.global_position
	else:
		for k: String in snd: if is_instance_valid(snd[k]): snd[k].queue_free()
		snd = {}

func _vol(k: String, vol: float, pitch: float) -> void:
	var p: AudioStreamPlayer3D = snd.get(k); if p == null: return
	Sfx.set_level(p, vol, pitch)

func _mix(_dt: float, d: float) -> void:
	var inside := Game.player != null and Game.player.vehicle == v; var g := lerpf(0.60, 0.45, Sfx.muffle / 0.55) if inside else (0.68 if v.drive is DriveGround else 0.9)
	if v.drive is DriveAir: _late(_dt)
	if v.drive is DriveGround:
		var dr: DriveGround = v.drive; var r := dr.rpm; var rv: Array = REVS.get(v.def.snd, REVS["car"]); var n: float = lerpf(rv[0], float(rv[1]) * 1.3, r); _vol("a", g * lerpf(0.9, 0.12, clampf(r * 1.4, 0.0, 1.0)), n / float(rv[0])); _vol("b", g * lerpf(0.03, 1.0, clampf(r * 1.3, 0.0, 1.0)), n / float(rv[1]))
		var s := absf(dr.speed); soft = move_toward(soft, 0.0 if dr.surf_now in ["road", "concrete"] or dr.tracked else 1.0, _dt * 3.0); var rl := g * clampf(s / 12.0, 0.0, 0.9) * (1.0 if dr.grounded > 0 or dr.tracked else 0.0); _vol("roll", rl * (1.0 - soft), 0.6 + s / 26.0); _vol("dirt", rl * soft, 0.6 + s / 30.0); _vol("skid", clampf(dr.skid, 0.0, 0.8) if not dr.tracked else 0.0, 0.95)
	elif v.kind == "heli":
		var dr: DriveAir = v.drive; var s := dr.spool; var ld := clampf(dr.thrust_now / (v.mass * 9.81), 0.3, 1.6); _vol("a", g * s * 0.5, 0.6 + s * 0.45); _vol("b", g * s * s * (0.6 + ld * 0.4), maxf(0.3, s)); _vol("far", s * s * smoothstep(300.0, 1200.0, d), maxf(0.3, s))
	else:
		var dr: DriveAir = v.drive; var s := dr.spool; var t := s * dr.throttle; _vol("a", g * s * lerpf(0.8, 0.3, t), 0.6 + s * 0.4 + t * 0.4); _vol("b", g * s * (0.30 + 0.70 * dr.throttle), 0.6 + t * 0.5); _vol("far", (0.3 + 0.7 * t) * s * smoothstep(400.0, 1600.0, d), 0.8 + t * 0.3)

## Sound needs its time: an aircraft is heard where it was when the noise left it, a jet well behind itself.
func _late(dt: float) -> void:
	past_t += dt; if past_t >= 0.1 or past.is_empty(): past_t = 0.0; past.append(v.global_position); if past.size() > 160: past.remove_at(0)
	var q := v.global_position
	for j in 2: var i := maxf(0.0, past.size() - 1 - (q.distance_to(Sfx.listener) / C.SPEED_OF_SOUND - past_t) / 0.1); q = v.global_position if i >= past.size() - 1 else past[int(i)].lerp(past[int(i) + 1], i - int(i))
	for k: String in snd: (snd[k] as Node3D).global_position = q

## Everything that is not the engine: horn, turret motor, metal on tarmac, water, a jet going over, and the bells and tones of a cockpit.
func _extra(dt: float, d: float) -> void:
	if not Sfx.live() or d > 430.0 and own.is_empty() and v.def.snd != "jet": return
	var inside := Game.player != null and Game.player.vehicle == v and not Game.player.dead
	_run("horn", "horn_car_loop" if v.mass < 3500.0 else "horn_truck_loop", 1.0 if (v.horn or Game.time < v.horn_until) and not v.wrecked and v.kind != "static" and d < 420.0 else 0.0, 1.0, 420.0, dt * 14.0)
	if v.kind == "static" and not inside or v.wrecked and v.linear_velocity.length_squared() < 4.0 and v.sleeping: return
	var sl := 0.0; if d < 60.0 and v.def.threat in ["mbt", "ifv", "apc", "aa", "arty"] and v.engine_on: for t: Turret in v.turrets: sl = maxf(sl, clampf(t.slewing / 0.5, 0.0, 1.0))
	_run("turret", "turret_loop", sl * (0.42 if inside else 0.5), 0.8 + sl * 0.3, 60.0, dt * 6.0)
	var sp := v.linear_velocity.length(); var up := v.global_basis.y.y; var scr := clampf(sp / 9.0, 0.0, 1.0) if d < 200.0 and v.kind != "static" and sp > 2.0 and up < 0.55 and v.altitude() < v.half.x + 0.8 else 0.0
	_run("scrape", "scrape_loop", scr, 0.85 + sp * 0.01, 200.0, dt * 8.0)
	if d < 260.0 and sp > 2.5 and Game.world:
		var wet: float = Game.world.water_depth(v.global_position); if wet > 0.35 and v._splash <= 0.35 and v._splash > -20.0: Sfx.at("splash", v.global_position, clampf(sp * 0.5 - 5.0, -6.0, 5.0), 0.9, "", 300.0)
		v._splash = wet
	if v.def.snd == "jet" and not inside and sp > 80.0 and Game.time > flyby_t:                                  # the roar has its peak two seconds in
		var r := v.global_position - Sfx.listener; var tc := -r.dot(v.linear_velocity) / (sp * sp); var miss := (r + v.linear_velocity * tc).length()
		if tc > 0.6 and tc < 2.0 - miss / C.SPEED_OF_SOUND and miss < 420.0: flyby_t = Game.time + 7.0; Sfx.pass_by("jet_flyby", r + v.linear_velocity * tc, 3.0 - 5.0 * log(maxf(miss, 60.0) / 60.0) / log(2.0))
	if v.kind in ["heli", "plane"]:
		var dr: DriveAir = v.drive; var fly := inside and not dr.landed and not v.wrecked; var bad: bool = v.comp.rotor < 0.45 or v.comp.engine < 0.35 or v.comp.tail < 0.3 or v.hull < 0.3 or v.fuel < 0.03 or dr.heli and dr.spool < 0.86
		_run("alarm", "heli_alarm_loop", 0.30 if fly and bad else 0.0, 1.0, 40.0, dt * 9.0); _run("stall", "stall_warning_loop", 0.34 if fly and dr.stalled and not dr.heli else 0.0, 1.0, 40.0, dt * 9.0); _run("rwr", "missile_warn_loop", 0.36 if inside and Game.time - v.radar_lock_t < 0.6 else 0.0, 1.0, 40.0, dt * 20.0)

## A loop that exists only while it is wanted. vol 0 to 1, step = how fast it may change.
func _run(k: String, n: String, vol: float, pitch: float, reach: float, step: float) -> void:
	var e: Dictionary = own.get(k, {})
	if e.is_empty():
		if vol <= 0.01: return
		e = {"p": Sfx.loop(n, v, -60.0, reach), "v": 0.0}; own[k] = e
	e.v = move_toward(e.v, vol, step); var p: AudioStreamPlayer3D = e.p
	if e.v <= 0.004 and vol <= 0.01: p.queue_free(); own.erase(k); return
	Sfx.set_level(p, e.v, pitch)
