class_name MenuScene
extends Node3D
## Evening at the campfire behind the main menu: blobs that follow the mouse with their eyes, a tank and the prison they left.

var cam := Camera3D.new(); var men: Array[Soldier] = []; var base: Array[float] = []; var fire := OmniLight3D.new(); var beam := SpotLight3D.new(); var t := 0.0; var act_t := 4.0; var fire_e := {}; var aim := Vector3.ZERO; var hush := 0.0

func _ready() -> void:
	add_child(cam); cam.fov = 33.0; cam.far = 900.0; cam.look_at_from_position(Vector3(-0.25, 1.75, 7.4), Vector3(-0.55, 1.12, 0.0)); cam.make_current(); _light(); _ground()
	_man("west", "leader", Vector3(0.10, 0, -0.35), 0.15, Soldier.Stance.STAND); _man("prisoner", "prisoner", Vector3(1.05, 0, 0.12), -0.05, Soldier.Stance.STAND); _man("guer", "at", Vector3(2.02, 0, -0.30), -0.25, Soldier.Stance.STAND); _man("west", "medic", Vector3(2.85, 0, 0.45), -0.55, Soldier.Stance.CROUCH); _man("guer", "autorifle", Vector3(-0.72, 0, 0.35), 0.45, Soldier.Stance.CROUCH)

func _light() -> void:
	var we := WorldEnvironment.new(); var e := Environment.new(); var sky := Sky.new(); var sm := ProceduralSkyMaterial.new(); sm.sky_top_color = Color(0.045, 0.075, 0.16); sm.sky_horizon_color = Color(0.86, 0.43, 0.22); sm.sky_curve = 0.11; sm.ground_horizon_color = Color(0.30, 0.17, 0.12); sm.ground_bottom_color = Color(0.03, 0.03, 0.03); sm.sun_angle_max = 0.0; sky.sky_material = sm; sky.radiance_size = Sky.RADIANCE_SIZE_64
	e.background_mode = Environment.BG_SKY; e.sky = sky; e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; e.ambient_light_energy = 0.75; e.reflected_light_source = Environment.REFLECTION_SOURCE_SKY; e.tonemap_mode = Environment.TONE_MAPPER_AGX; e.tonemap_exposure = 1.45; e.glow_enabled = true; e.glow_intensity = 0.5; e.glow_hdr_threshold = 1.2; e.fog_enabled = true; e.fog_mode = Environment.FOG_MODE_EXPONENTIAL; e.fog_density = 0.006; e.fog_light_color = Color(0.50, 0.30, 0.24); e.fog_sky_affect = 0.0; e.adjustment_enabled = true; e.adjustment_saturation = 1.12; we.environment = e; add_child(we)
	var sun := DirectionalLight3D.new(); sun.rotation_degrees = Vector3(-9, 158, 0); sun.light_color = Color(1.0, 0.52, 0.28); sun.light_energy = 1.1; sun.shadow_enabled = true; sun.directional_shadow_max_distance = 60.0; add_child(sun)
	var fill := DirectionalLight3D.new(); fill.rotation_degrees = Vector3(-30, 20, 0); fill.light_color = Color(0.55, 0.66, 1.0); fill.light_energy = 0.38; add_child(fill)

func _put(path: String, p: Vector3, yaw := 0.0, pal := "west") -> Node3D:
	var n := DB.model("res://assets/models/%s.glb" % path, pal); add_child(n); n.position = p; n.rotation.y = yaw; return n

func _ground() -> void:
	var m := MeshInstance3D.new(); var q := PlaneMesh.new(); q.size = Vector2(600, 600); m.mesh = q; var mt := StandardMaterial3D.new(); mt.albedo_color = Color(0.25, 0.27, 0.12); mt.roughness = 1.0; var nt := NoiseTexture2D.new(); nt.noise = FastNoiseLite.new(); nt.seamless = true; var g := Gradient.new(); g.set_color(0, Color(0.62, 0.60, 0.5)); g.set_color(1, Color(1.1, 1.1, 1.0)); nt.color_ramp = g; mt.albedo_texture = nt; mt.uv1_scale = Vector3(60, 60, 60); m.material_override = mt; add_child(m)
	_put("props/campfire", Vector3(1.0, 0, 1.95)); fire.position = Vector3(1.0, 0.62, 1.95); fire.light_color = Color(1.0, 0.55, 0.22); fire.omni_range = 11.0; fire.light_energy = 2.4; fire.shadow_enabled = true; add_child(fire); fire_e = Fx.emitter("fire", null, Vector3(1.0, 0.16, 1.95), 1e9, 0.34)
	_put("props/log_seat", Vector3(3.6, 0, 1.6), 0.9); _put("props/crate_ammo", Vector3(-1.35, 0, -0.55), 0.35); _put("props/crate_supply", Vector3(3.7, 0, -1.5), -0.3); _put("structures/tent_small", Vector3(-3.6, 0, -4.6), 0.55); _put("vehicles/tank_west", Vector3(4.9, 0, -6.6), 2.55); _put("vehicles/jeep_hmg", Vector3(-1.0, 0, -8.2), -2.3, "guer"); _put("props/barrel", Vector3(-1.9, 0, -1.6)); _put("props/jerrycan", Vector3(-1.45, 0, 0.35), 0.8)
	for i in 9: _put("structures/prison_wall", Vector3(-34.0 + i * 8.0, 0, -44.0))
	_put("structures/prison_tower", Vector3(-15.5, 0, -43.0)); _put("structures/prison_tower", Vector3(26.0, 0, -43.0)); _put("structures/prison_block", Vector3(5.0, 0, -62.0)); beam.position = Vector3(-15.5, 8.6, -42.0); beam.spot_range = 90.0; beam.spot_angle = 9.0; beam.light_energy = 16.0; beam.light_color = Color(1.0, 0.95, 0.8); beam.light_volumetric_fog_energy = 4.0; add_child(beam)
	var rng := RandomNumberGenerator.new(); rng.seed = 7; for i in 46: var a := rng.randf_range(-0.95, 0.95); var r := rng.randf_range(20.0, 40.0) if i < 14 else rng.randf_range(70.0, 130.0); var n := _put("nature/" + ["tree_spruce_a", "tree_spruce_b", "tree_pine", "bush_a"][i % 4], Vector3(sin(a) * r, 0, -cos(a) * r), rng.randf() * TAU, "civ"); n.scale = Vector3.ONE * rng.randf_range(0.8, 1.25); if absf(sin(a) * r) < 9.0 and r < 60.0: n.position.x += 16.0 * signf(sin(a))
	for i in 70: var n := _put("nature/" + ("grass_tuft" if i % 5 else "flowers"), Vector3(rng.randf_range(-5.5, 5.5), 0, rng.randf_range(-3.5, 3.6)), rng.randf() * TAU, "civ"); if n.position.distance_to(Vector3(1.0, 0, 1.95)) < 0.9: n.position.x += 1.6

func _man(f: String, r: String, p: Vector3, yaw: float, st: int) -> void:
	var s := Soldier.new(); Loadouts.equip(s, f, r); add_child(s); s.set_physics_process(false); s.set_process(false); s.global_position = p; s.look_yaw = yaw + PI; s.stance = st; s.lowered = true; s.rig.yaw = yaw + PI; men.append(s); base.append(yaw + PI); for i in 30: s.rig.pose(0.05, 0)

func _process(dt: float) -> void:
	t += dt; fire.light_energy = 2.3 + sin(t * 11.0) * 0.22 + sin(t * 17.3 + 1.0) * 0.18 + sin(t * 5.1) * 0.15; beam.rotation = Vector3(-0.24, PI + 0.4 + sin(t * 0.32) * 0.85, 0)
	var mp := get_viewport().get_mouse_position(); aim = aim.lerp(cam.project_position(mp, 5.2), 1.0 - exp(-dt * 10.0)); act_t -= dt
	for i in men.size():
		var s := men[i]; var e := s.global_position + Vector3(0, 1.45 if s.stance == Soldier.Stance.STAND else 1.05, 0); var d := (aim - e).normalized(); var y := C.yaw_of(d); var pt := asin(clampf(d.y, -1.0, 1.0)); s.look_yaw = lerp_angle(s.look_yaw, base[i] + clampf(angle_difference(base[i], y) * 0.45, -0.55, 0.55), 1.0 - exp(-dt * 5.0)); s.look_pitch = lerpf(s.look_pitch, clampf(pt * 0.4, -0.4, 0.4), 1.0 - exp(-dt * 5.0))
		s.rig.gaze_t = 1.0; s.rig.gaze_goal = Vector2(clampf(angle_difference(s.look_yaw, y), -0.6, 0.6), clampf(pt - s.look_pitch, -0.45, 0.45)); s.gesture_t = maxf(0.0, s.gesture_t - dt); s.rig.pose(minf(dt, 0.1), 0)
	if act_t < 0.0: act_t = randf_range(2.5, 6.0); var s: Soldier = men.pick_random(); s.rig.bump(2.2); if randf() < 0.55: s.gesture_t = 1.4; s.rig.talk_until = Game.time + 0.9

## Everybody waves goodbye.
func cheer() -> void:
	for s in men: s.gesture_t = 1.6; s.rig.bump(3.0); s.rig.talk_until = Game.time + 1.0

func _exit_tree() -> void:
	fire_e["until"] = 0.0
