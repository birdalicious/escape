extends Node3D
## Visual effects. Two big sprite pools live entirely on the GPU (one instance write per particle), plus pooled lights and decals.

const N_PUFF := 3072
const N_GLOW := 1536
const N_TRACER := 256
const N_DECAL := 160
var puffs: MultiMesh; var glows: MultiMesh; var tracers: MultiMesh; var _pm: ShaderMaterial; var _gm: ShaderMaterial
var _pi := 0; var _gi := 0; var _lights: Array[OmniLight3D] = []; var _li := 0; var _decals: Array[Decal] = []; var _di := 0
var emitters: Array[Dictionary] = []   # continuous sources: smoke screens, fires, exhausts
var wind := Vector3(1.6, 0.0, 0.7)
var tex := {}
var enabled := true
var count := {"puff": 0, "glow": 0, "decal": 0}

func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; process_priority = 50
	enabled = not Game.headless
	_pm = _mat("res://src/shaders/puff.gdshader"); _gm = _mat("res://src/shaders/glow.gdshader"); _pm.render_priority = 1; _gm.render_priority = 2
	puffs = _pool(N_PUFF, _pm); glows = _pool(N_GLOW, _gm)
	tracers = MultiMesh.new(); tracers.transform_format = MultiMesh.TRANSFORM_3D; tracers.use_colors = true; var q := QuadMesh.new(); q.size = Vector2.ONE; tracers.mesh = q; tracers.instance_count = N_TRACER; tracers.visible_instance_count = 0
	var ti := MultiMeshInstance3D.new(); ti.multimesh = tracers; ti.material_override = _mat("res://src/shaders/tracer.gdshader"); ti.custom_aabb = AABB(Vector3.ONE * -20000, Vector3.ONE * 40000); ti.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; add_child(ti)
	for i in 10:
		var l := OmniLight3D.new(); l.visible = false; l.shadow_enabled = false; l.omni_attenuation = 1.4; add_child(l); _lights.append(l)
	if enabled: _make_decal_textures()
	for i in N_DECAL:
		var d := Decal.new(); d.visible = false; d.cull_mask = 1; d.distance_fade_enabled = true; d.distance_fade_begin = 60.0; d.distance_fade_length = 25.0; d.upper_fade = 0.05; d.lower_fade = 0.05; add_child(d); _decals.append(d)

func _mat(p: String) -> ShaderMaterial:
	var m := ShaderMaterial.new(); m.shader = load(p); m.set_shader_parameter("noise_tex", MatLib.noise()); return m

func _pool(n: int, mat: ShaderMaterial) -> MultiMesh:
	var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_colors = true; mm.use_custom_data = true; var q := QuadMesh.new(); q.size = Vector2(2, 2); mm.mesh = q; mm.instance_count = n
	for i in n: mm.set_instance_custom_data(i, Color(0, 0, 0, -1000.0))
	var mi := MultiMeshInstance3D.new(); mi.multimesh = mm; mi.material_override = mat; mi.custom_aabb = AABB(Vector3.ONE * -20000, Vector3.ONE * 40000); mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; mi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED; add_child(mi); return mm

func clock() -> float:
	return Game.time + (Engine.get_physics_interpolation_fraction() / float(Engine.physics_ticks_per_second) if not get_tree().paused else 0.0)

func reset() -> void:
	emitters.clear()
	for d in _decals: d.visible = false
	for i in N_PUFF: puffs.set_instance_custom_data(i, Color(0, 0, 0, -1000.0))
	for i in N_GLOW: glows.set_instance_custom_data(i, Color(0, 0, 0, -1000.0))

## shape 0 smoke, 1 solid clod. size start/end, life s, drag, gravity.
func puff(p: Vector3, v: Vector3, s0: float, s1: float, life: float, col: Color, drag := 2.0, grav := 0.0, shape := 0.0, spin := 0.0, stretch := 0.0) -> void:
	if not enabled: return
	puffs.set_instance_transform(_pi, Transform3D(Vector3(s0, s1, life), Vector3(drag, grav, spin), Vector3(shape, 0, stretch), p)); puffs.set_instance_custom_data(_pi, Color(v.x, v.y, v.z, Game.time)); puffs.set_instance_color(_pi, col); _pi = (_pi + 1) % N_PUFF; count.puff += 1

## shape 0 flame, 1 glow, 2 spark
func glow(p: Vector3, v: Vector3, s0: float, s1: float, life: float, col: Color, drag := 2.0, grav := 0.0, shape := 1.0, stretch := 0.0) -> void:
	if not enabled: return
	glows.set_instance_transform(_gi, Transform3D(Vector3(s0, s1, life), Vector3(drag, grav, 0), Vector3(shape, 0, stretch), p)); glows.set_instance_custom_data(_gi, Color(v.x, v.y, v.z, Game.time)); glows.set_instance_color(_gi, col); _gi = (_gi + 1) % N_GLOW; count.glow += 1

func light(p: Vector3, energy: float, rng: float, life: float, col := Color(1.0, 0.75, 0.45)) -> void:
	if not enabled: return
	var l := _lights[_li]; _li = (_li + 1) % _lights.size(); l.global_position = p; l.light_energy = energy; l.omni_range = rng; l.light_color = col; l.visible = true; l.set_meta("e", energy); l.set_meta("t0", clock()); l.set_meta("life", life)

func _rv(s: float) -> Vector3:
	return Vector3(randfn(0, 1), randfn(0, 1), randfn(0, 1)) * s

func _near(p: Vector3, d: float) -> bool:
	return enabled and (Game.world == null or Game.world.listener_dist(p) < d)

func _process(dt: float) -> void:
	if not enabled: return
	var t := clock(); _pm.set_shader_parameter("now", t); _gm.set_shader_parameter("now", t); _pm.set_shader_parameter("wind", wind)
	for l in _lights:
		if l.visible:
			var k := (t - (l.get_meta("t0") as float)) / (l.get_meta("life") as float)
			if k >= 1.0: l.visible = false
			else: l.light_energy = (l.get_meta("e") as float) * (1.0 - k) * (1.0 - k)
	# tracers
	var n := 0; var f := Engine.get_physics_interpolation_fraction() / float(Engine.physics_ticks_per_second)
	for s: Ballistics.Shot in Ballistics.shots:
		if not s.tracer or s.age < 0.02 or n >= N_TRACER: continue
		var h := s.pos - s.vel * (1.0 / 60.0 - f); var ln := s.vel * minf(0.016, 0.7 * s.dist / maxf(s.vel.length(), 1.0)); tracers.set_instance_transform(n, Transform3D(Vector3(0.022 if s.mass < 0.1 else 0.05, 0, 0), Vector3.UP, ln, h - ln)); tracers.set_instance_color(n, s.color); n += 1
	tracers.visible_instance_count = n
	if not get_tree().paused: _emit(dt)

# ================================================================ emitters
## kind: smoke_screen, fire, wreck, exhaust, damage, dust. node optional (follows it).
func emitter(kind: String, node: Node3D, at: Vector3, dur: float, size := 1.0) -> Dictionary:
	var e := {"kind": kind, "node": node, "had": node != null, "at": at, "until": Game.time + dur, "size": size, "acc": 0.0, "t0": Game.time, "on": true, "rate": 1.0}
	emitters.append(e); return e

func _emit(dt: float) -> void:
	var i := 0
	while i < emitters.size():
		var e := emitters[i]
		if Game.time > e.until or (e.had and not is_instance_valid(e.node)): emitters[i] = emitters[-1]; emitters.pop_back(); continue
		i += 1
		if not e.on: continue
		var p: Vector3 = e.at if not e.had else (e.node as Node3D).global_transform * (e.at as Vector3)
		var far: float = Game.world.listener_dist(p) if Game.world else 0.0; if far > 6000.0: continue
		var s: float = e.size; var k: float = e.rate
		e.acc += dt * k * {"smoke_screen": 7.0, "fire": 16.0, "wreck": 5.0, "exhaust": 9.0, "damage": 7.0, "leak": 16.0, "dust": 14.0, "sparks": 10.0}.get(e.kind, 8.0) * (0.5 if far > 700.0 else 1.0)
		while e.acc > 1.0:
			e.acc -= 1.0
			match e.kind:
				"smoke_screen": var g := randf_range(0.82, 0.95); var a := randf() * TAU; puff(p + Vector3(cos(a), 0.1, sin(a)) * randf() * s * 0.25, Vector3(cos(a), 0.22, sin(a)) * randf_range(0.6, 1.0) * s * 0.42, s * 0.12, s * randf_range(0.42, 0.62), randf_range(9, 14), Color(g, g, g, 0.72), 0.55, -0.05, 0, randf_range(-0.1, 0.1))
				"fire":
					glow(p + _rv(0.28 * s) * Vector3(1, 0.3, 1), Vector3(0, randf_range(1.4, 3.0) * sqrt(s), 0) + _rv(0.25), 0.45 * s, 0.15 * s, randf_range(0.5, 1.0), Color(1.0, 0.36, 0.08, 0.6), 0.5, -0.6, 0.0)
					if randf() < 0.35: var g := randf_range(0.03, 0.10); puff(p + Vector3(0, 0.9 * s, 0) + _rv(0.2 * s), Vector3(0, randf_range(2.5, 4.5), 0) + _rv(0.3), 0.5 * s, 3.2 * s, randf_range(5, 9), Color(g, g, g, 0.62), 0.35, -0.15, 0, 0.1)
					if randf() < 0.25: glow(p + _rv(0.3 * s), Vector3(0, 4, 0) + _rv(1.0), 0.02, 0.01, randf_range(0.8, 1.8), Color(1, 0.5, 0.15, 1), 0.8, -1.0, 2.0, 0.02)
				"wreck": var g := randf_range(0.05, 0.13); puff(p + _rv(0.3 * s) * Vector3(1, 0.2, 1), Vector3(0, randf_range(2.0, 3.6), 0) + _rv(0.25), 0.7 * s, randf_range(4.0, 7.0) * s, randf_range(12, 20), Color(g, g, g, 0.6), 0.14, -0.10, 0, randf_range(-0.1, 0.1))
				"damage": var g := randf_range(0.25, 0.45) / maxf(s, 0.5); puff(p, Vector3(0, 1.8, 0) + _rv(0.3), 0.25, 1.6 * s, randf_range(2.0, 3.5), Color(g, g, g, 0.45), 0.7, -0.2, 0, 0.2)
				"exhaust": if far < 220.0: puff(p, (e.node as Node3D).global_basis * Vector3(0, 0.15, 0.8) + _rv(0.12), 0.08, 0.6 * s, randf_range(0.6, 1.4), Color(0.2, 0.2, 0.21, 0.16 * k), 1.5, -0.3)
				"dust": if far < 900.0: puff(p + _rv(0.25), Vector3(0, 0.7, 0) + _rv(0.6), 0.35 * s, 2.6 * s, randf_range(1.6, 3.4), Color(0.50, 0.42, 0.30, 0.26), 1.0, -0.02)
				"leak": puff(p, _rv(0.4) + Vector3(0, -0.6, 0), 0.10, 1.3, randf_range(1.0, 2.2), Color(0.86, 0.88, 0.90, 0.20), 1.2, 0.4)      # fuel mist
				"sparks": glow(p, _rv(2.0) + Vector3(0, 2, 0), 0.02, 0.01, 0.5, Color(1, 0.7, 0.3, 1), 1.0, 9.0, 2.0, 0.03)

# ================================================================ events
func muzzle(p: Vector3, dir: Vector3, k: float, by: Soldier) -> void:
	if not _near(p, 2500.0): return
	var fp: bool = Game.is_player(by) and Game.controller != null and not Game.controller.third_person; var s := k * (0.55 if fp else 1.0)
	glow(p + dir * 0.06 * k, dir * 2.0, 0.10 * s, 0.17 * s, 0.045, Color(1.0, 0.66, 0.30, 0.85), 1, 0, 1.0)
	for i in 2: glow(p + dir * 0.05, (dir + _rv(0.22)).normalized() * 9.0 * k, 0.05 * s, 0.09 * s, 0.05, Color(1.0, 0.58, 0.22, 0.6), 5, 0, 0.0, 0.012)
	if _near(p, 260.0): light(p + dir * 0.35, 2.6 * k, 7.0 * sqrt(k), 0.06); puff(p + dir * 0.15, dir * 2.6 + Vector3(0, 0.35, 0), 0.05, 0.42 * k, 0.9, Color(0.72, 0.72, 0.72, 0.12 if fp else 0.2), 3.0, -0.2)

## Bigger barrels: k 1 = 12.7 mm .. 6 = 155 mm
func cannon(p: Vector3, dir: Vector3, k: float) -> void:
	if not _near(p, 6000.0): return
	light(p + dir * k, 5.0 * k, 12.0 * k, 0.10); glow(p + dir * 0.3 * k, dir * 3.0, 0.35 * k, 0.6 * k, 0.09, Color(1, 0.62, 0.28, 1), 1, 0, 1.0)
	for i in int(4 + k * 3): glow(p + dir * 0.2 * k, (dir + _rv(0.18)).normalized() * randf_range(5, 16) * k * 0.6, 0.2 * k, 0.45 * k, randf_range(0.07, 0.16), Color(1, 0.5, 0.18, 0.8), 6, 0, 0.0)
	for i in int(3 + k * 4): puff(p + dir * 0.4 * k, (dir + _rv(0.22)).normalized() * randf_range(2, 9) * k * 0.6, 0.2 * k, randf_range(0.8, 1.3) * k, randf_range(1.2, 3.2), Color(0.62, 0.61, 0.58, 0.30), 2.2, -0.1)
	if k >= 2.0 and Game.world:
		var g: float = Game.world.height_at(p.x, p.z)
		if p.y - g < 4.5: for i in int(6 * k): var a := randf() * TAU; puff(Vector3(p.x, g + 0.1, p.z), Vector3(cos(a), 0.12, sin(a)) * randf_range(3, 9) * sqrt(k) * 0.7, 0.4, 1.5 * sqrt(k), randf_range(1.2, 3.0), Color(0.52, 0.44, 0.32, 0.3), 1.8, -0.05)

func casing(rig: Node3D, _kind: String) -> void:
	if not enabled or rig.weapon == null or not rig.w_marks.has("eject"): return
	var x: Transform3D = rig.weapon.global_transform * rig.w_marks["eject"]; var r := x.basis.x.normalized(); puff(x.origin + r * 0.02, r * randf_range(1.6, 2.6) + Vector3(0, randf_range(0.8, 1.6), 0) + rig.s.velocity, 0.009, 0.009, 0.75, Color(0.85, 0.62, 0.22, 1.0), 0.2, 9.8, 1.0, 20.0, 0.004)

func backblast(p: Vector3, dir: Vector3) -> void:
	light(p, 6.0, 12.0, 0.12)
	for i in 9: glow(p, (dir + _rv(0.16)).normalized() * randf_range(8, 22), 0.2, 0.6, randf_range(0.08, 0.2), Color(1, 0.55, 0.2, 0.8), 6, 0, 0.0)
	for i in 16: puff(p + dir * randf(), (dir + _rv(0.2)).normalized() * randf_range(3, 16), 0.3, randf_range(1.4, 2.6), randf_range(1.5, 3.5), Color(0.75, 0.73, 0.68, 0.36), 2.4, -0.1)

func flare(p: Vector3, vel: Vector3) -> void:
	if not enabled: return
	light(p, 6.0, 40.0, 0.6, Color(1, 0.8, 0.6))
	for i in 10: glow(p + vel * i * 0.03, vel, 0.45, 0.2, 2.2 + i * 0.12, Color(1.0, 0.85, 0.65, 1.0), 0.5, 9.0, 1.0)
	for i in 6: puff(p + vel * i * 0.05, vel * randf_range(0.7, 1.0), 0.3, 2.2, randf_range(3, 5), Color(0.92, 0.92, 0.9, 0.5), 0.6, 3.0)

func attach_motor(n: Node3D, cal: float) -> void:
	if not enabled: return
	var l := OmniLight3D.new(); l.name = "motor_light"; l.light_color = Color(1, 0.7, 0.4); l.light_energy = 3.0; l.omni_range = 9.0; l.position.z = 0.6; n.add_child(l); n.set_meta("cal", cal)

func detach_motor(n: Node3D) -> void:
	n.queue_free()

func trail(p: Vector3, cal: float) -> void:
	var k := clampf(cal / 85.0, 0.6, 2.0); glow(p, _rv(0.4), 0.14 * k, 0.05, 0.10, Color(1, 0.62, 0.25, 1), 1, 0, 1.0); puff(p, _rv(0.35), 0.12 * k, 0.75 * k, randf_range(1.6, 3.2), Color(0.86, 0.85, 0.83, 0.34), 1.2, -0.05)

const DUST := {"dirt": Color(0.42, 0.33, 0.22), "grass": Color(0.40, 0.36, 0.22), "forest": Color(0.32, 0.26, 0.17), "field": Color(0.46, 0.37, 0.24), "sand": Color(0.70, 0.62, 0.45), "rock": Color(0.55, 0.53, 0.50), "road": Color(0.45, 0.45, 0.45), "gravel": Color(0.5, 0.48, 0.44), "concrete": Color(0.68, 0.67, 0.64), "stone": Color(0.55, 0.53, 0.50), "brick": Color(0.62, 0.36, 0.27), "wood": Color(0.62, 0.48, 0.32), "tree": Color(0.50, 0.40, 0.28), "glass": Color(0.8, 0.88, 0.9), "earth": Color(0.42, 0.33, 0.22), "sandbag": Color(0.62, 0.54, 0.38), "item": Color(0.5, 0.42, 0.3)}

func impact(p: Vector3, n: Vector3, mat: String, mass: float) -> void:
	if not _near(p, 900.0): return
	var k := clampf(pow(mass / 0.004, 0.33), 0.7, 4.0)
	if mat == "water":
		for i in 5: puff(p + _rv(0.05), Vector3(0, randf_range(2, 5) * k, 0) + _rv(0.4), 0.05, 0.22 * k, 0.7, Color(0.9, 0.95, 1, 0.6), 1, 9.0)
		return
	if mat in ["metal", "armor", "sheet"]:
		for i in int(5 * k): glow(p, (n + _rv(0.6)).normalized() * randf_range(3, 11), 0.012, 0.006, randf_range(0.12, 0.4), Color(1, 0.72, 0.35, 1), 1.5, 9, 2.0, 0.02)
		glow(p + n * 0.02, Vector3.ZERO, 0.07 * k, 0.02, 0.06, Color(1, 0.8, 0.5, 1)); puff(p, n * 0.8, 0.03, 0.25, 0.5, Color(0.5, 0.5, 0.5, 0.3)); decal(p, n, "hole_metal", 0.06 * k); return
	var c: Color = DUST.get(mat, DUST["dirt"]); c.a = 0.62; var tall := mat in ["dirt", "grass", "forest", "field", "sand", "earth"]
	for i in int(3 + k): puff(p + n * 0.04, n * randf_range(0.8, 3.4) * k * (1.5 if tall else 0.8) + _rv(0.35), 0.05 * k, (0.42 if tall else 0.30) * k, randf_range(0.5, 1.4), c, 2.8, 0.4)
	if _near(p, 160.0):
		var d := c.darkened(0.35); d.a = 1.0
		for i in int(3 * k): puff(p + n * 0.03, (n + _rv(0.55)).normalized() * randf_range(1.5, 5.0), 0.012 * k, 0.012 * k, randf_range(0.4, 0.8), d, 0.3, 9.8, 1.0, 8.0)
		if not tall: decal(p, n, "hole", 0.075 * k)

func goo(p: Vector3, dir: Vector3, t: Soldier, dmg: float) -> void:
	if not _near(p, 500.0): return
	var c: Color = MatLib.PALETTES.get(t.palette.get_slice("#", 0), MatLib.PALETTES["west"]).skin; c = c.lightened(0.08); c.a = 1.0; var k := clampf(0.6 + dmg, 0.6, 1.8)
	for i in int(7 * k): puff(p, (dir * 0.7 + _rv(0.55) + Vector3(0, 0.3, 0)) * randf_range(1.2, 4.6), randf_range(0.012, 0.045), 0.012, randf_range(0.4, 0.9), c, 0.6, 9.8, 1.0, 5.0)
	var m := c; m.a = 0.45; puff(p, dir * 0.8, 0.06, 0.4 * k, 0.45, m, 3.0, 0.5)
	if Game.world and _near(p, 60.0):
		var h: Dictionary = Game.world.ray(p, p + (dir + Vector3(0, -0.6, 0)).normalized() * 3.5, C.L_WORLD | C.L_VEHICLE)
		if h: decal(h.position, h.normal, "goo", randf_range(0.25, 0.5) * k, c)

func explosion(p: Vector3, x: Dictionary, n: Vector3) -> void:
	if not _near(p, 9000.0): return
	var k: float = x.fx; var water: bool = Game.world != null and Game.world.water_depth(p) > 0.3; var surf: String = Game.world.surface_at(p) if Game.world else "dirt"; var dc: Color = DUST.get(surf, DUST["dirt"])
	light(p + n * 0.6 * k, 14.0 * k, 16.0 * k, 0.22); glow(p, Vector3.ZERO, 1.6 * k, 2.4 * k, 0.12, Color(1, 0.8, 0.5, 1))
	if x.has("stun"): glow(p, Vector3.ZERO, 2.0, 0.5, 0.25, Color(1, 1, 1, 1)); return
	for i in int(9 * k): glow(p + _rv(0.15 * k), (n * 0.7 + _rv(0.6)) * randf_range(2.0, 7.0) * k, 0.5 * k, 1.1 * k, randf_range(0.18, 0.55), Color(1, 0.42, 0.12, 0.8), 4.5, -1.0, 0.0)
	for i in int(12 * k): glow(p, (n + _rv(0.8)).normalized() * randf_range(8, 30) * sqrt(k), 0.03, 0.012, randf_range(0.3, 0.9), Color(1, 0.62, 0.25, 1), 1.2, 9.0, 2.0, 0.022)
	if water:
		for i in int(16 * k): puff(p, Vector3(0, randf_range(5, 14) * sqrt(k), 0) + _rv(1.2 * k), 0.4 * k, 1.4 * k, randf_range(1.0, 2.2), Color(0.88, 0.93, 0.97, 0.6), 1.0, 7.0)
		return
	var g := 0.16
	for i in int(10 * k): puff(p + _rv(0.2 * k), (n * 0.8 + _rv(0.6)) * randf_range(1.5, 5.0) * k, 0.5 * k, randf_range(1.8, 3.2) * k, randf_range(2.5, 5.5), Color(g, g * 0.95, g * 0.9, 0.6), 2.2, -0.35, 0, 0.2)
	dc.a = 0.62
	for i in int(12 * k): puff(p + _rv(0.2 * k), n * randf_range(3, 11) * sqrt(k) + _rv(1.5 * sqrt(k)), 0.35 * k, randf_range(1.2, 2.4) * k, randf_range(1.6, 4.0), dc, 1.6, 2.5)
	for i in int(10 * k): var a := TAU * i / (10.0 * k); puff(p, Vector3(cos(a), 0.08, sin(a)) * 9.0 * sqrt(k), 0.4 * k, 1.8 * k, randf_range(0.8, 1.8), Color(dc.r, dc.g, dc.b, 0.3), 3.2, 0)
	var d := dc.darkened(0.4); d.a = 1.0
	for i in int(16 * k): puff(p, (n * 1.3 + _rv(0.7)) * randf_range(4, 12) * sqrt(k), randf_range(0.03, 0.09) * sqrt(k), 0.03, randf_range(1.0, 2.2), d, 0.15, 9.8, 1.0, 6.0)
	decal(p, n, "scorch", 1.9 * k)

func smoke_cloud(p: Vector3, r: float, dur: float) -> void:
	emitter("smoke_screen", null, p + Vector3(0, 0.3, 0), dur, r)

# ================================================================ decals
func decal(p: Vector3, n: Vector3, kind: String, size: float, col := Color.WHITE) -> void:
	if not enabled or not tex.has(kind) or not _near(p, 220.0): return
	var d := _decals[_di]; _di = (_di + 1) % N_DECAL; count.decal += 1; d.texture_albedo = tex[kind]; d.modulate = col; d.size = Vector3(size * 2.0, clampf(size, 0.12, 1.2), size * 2.0); d.visible = true; d.distance_fade_begin = 40.0 + size * 60.0; d.distance_fade_length = 30.0
	var up := n.normalized(); var x := up.cross(Vector3.FORWARD if absf(up.z) < 0.9 else Vector3.RIGHT).normalized(); d.global_transform = Transform3D(Basis(x, up, x.cross(up)).rotated(up, randf() * TAU), p)

func _make_decal_textures() -> void:
	for k: String in ["hole", "hole_metal", "scorch", "goo"]:
		var sz := 128 if k in ["scorch", "goo"] else 48; var im := Image.create_empty(sz, sz, true, Image.FORMAT_RGBA8); var ns := FastNoiseLite.new(); ns.seed = hash(k); ns.frequency = 0.05 if sz == 128 else 0.12
		for y in sz: for x in sz:
			var u := (x + 0.5) / sz * 2.0 - 1.0; var v := (y + 0.5) / sz * 2.0 - 1.0; var r := sqrt(u * u + v * v); var nz := ns.get_noise_2d(x, y); var c := Color(0, 0, 0, 0)
			match k:
				"hole": var a := 1.0 - smoothstep(0.75, 1.0, r + nz * 0.4); c = Color(0.62, 0.60, 0.56, a * 0.55); if r < 0.42 + nz * 0.15: c = Color(0.05, 0.05, 0.05, 1)
				"hole_metal": var a := 1.0 - smoothstep(0.7, 0.95, r); c = Color(0.7, 0.7, 0.72, a); if r < 0.5: c = Color(0.02, 0.02, 0.02, 1)
				"scorch": var a := 1.0 - smoothstep(0.15, 1.0, r + nz * 0.7); c = Color(0.03, 0.028, 0.025, a * 0.9)
				_: pass
			if k == "goo":
				var a := 0.0
				for i in 9:
					var an := i * 2.4; var rr := 0.12 + 0.62 * fposmod(i * 0.377, 1.0) if i > 0 else 0.0; var s := 0.42 if i == 0 else 0.10 + 0.10 * fposmod(i * 0.61, 1.0); a = maxf(a, 1.0 - smoothstep(s * 0.8, s, Vector2(u - cos(an) * rr, v - sin(an) * rr).length() + nz * 0.08))
				c = Color(1, 1, 1, a)
			im.set_pixel(x, y, c)
		im.generate_mipmaps(); tex[k] = ImageTexture.create_from_image(im)
