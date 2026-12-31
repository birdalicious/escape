class_name RangeTarget
extends StaticBody3D
## Something to shoot at: tells you distance, speed and energy of every hit. Boards fall over and get up again, steel rings.

var kind := "human"; var model: Node3D; var down := 0.0; var tilt := 0.0; var hits := 0; var _holes: Array[Node3D] = []; var wob := 0.0; var popup := true
static var last := {}; static var _dot: Mesh

static func create(k: String, p: Vector3, yaw: float) -> RangeTarget:
	var t := RangeTarget.new(); t.kind = k; t.collision_layer = C.L_WORLD; t.collision_mask = 0; t.set_meta("mat", "metal" if k == "steel" else "wood"); t.model = DB.model("res://assets/models/props/target_%s.glb" % k); t.add_child(t.model)
	for m in MatLib.find_meshes(t.model):
		if not String(m.name).begins_with("col_"): continue
		var cs := CollisionShape3D.new(); cs.shape = m.mesh.create_trimesh_shape(); cs.transform = C.rel_xform(m, t.model); (cs.shape as ConcavePolygonShape3D).backface_collision = true; t.add_child(cs); m.visible = false
	Game.world.add_child(t); t.global_transform = Transform3D(Basis(Vector3.UP, yaw), p); t.set_process(false); return t

func take_shot(s: Ballistics.Shot, h: Dictionary) -> int:
	var p: Vector3 = h.position; var d := s.vel.normalized(); var lp := model.global_transform.affine_inverse() * p; hits += 1; wob = 1.0; set_process(true)
	if s.ammo.has("he") or s.ammo.has("heat"): Ballistics.detonate(s, p, h.normal, self); _fall(); return 0
	Fx.impact(p, h.normal, "metal" if kind == "steel" else "wood", s.mass); Sfx.impact(p, "metal" if kind == "steel" else "wood", s.mass)
	if s.by and s.by == Game.player:
		var part := ""; if kind == "human": part = "head" if lp.y > 1.28 else ("body" if lp.y > 0.55 else "legs")
		var r := Game.player.global_position.distance_to(global_position); last = {"dist": r, "e": 0.5 * s.mass * s.vel.length_squared(), "v": s.vel.length(), "part": part, "t": Game.time}
		if Game.controller: Game.controller.hud.note("Hit%s   %d m   %d m/s   %d J" % [" the " + part if part != "" else "", int(r), int(s.vel.length()), int(last.e)], "target", UIKit.ACCENT)
	if not Game.headless:
		if _dot == null: var q := SphereMesh.new(); q.radius = 0.014; q.height = 0.028; q.radial_segments = 6; q.rings = 3; var mt := StandardMaterial3D.new(); mt.albedo_color = Color(0.05, 0.05, 0.05); mt.roughness = 1.0; q.material = mt; _dot = q
		var m := MeshInstance3D.new(); m.mesh = _dot; model.add_child(m); m.position = lp; _holes.append(m); if _holes.size() > 40: _holes.pop_front().queue_free()
	if kind == "steel": return 0
	if kind == "human" and popup and lp.y > 0.5: _fall()
	s.pos = p + d * 0.06; s.ignore = s.ignore.duplicate(); s.ignore.append(get_rid()); s.vel *= 0.97; return 1

func take_blast(_p: Vector3, _x: Dictionary, _by: Soldier, _o: Dictionary) -> void: _fall()

func _fall() -> void:
	if kind == "steel" or down > 0.0: return
	down = 4.0; set_process(true); collision_layer = 0

func _process(dt: float) -> void:
	down = maxf(0.0, down - dt); tilt = move_toward(tilt, 1.0 if down > 0.0 else 0.0, dt * (3.2 if down > 0.0 else 1.6)); wob = maxf(0.0, wob - dt * 0.9)
	model.rotation = Vector3(-smoothstep(0.0, 1.0, tilt) * 1.45, sin(Game.time * 34.0) * wob * wob * 0.05 * (2.2 if kind == "steel" else 1.0), 0)
	if down <= 0.0 and tilt <= 0.0: collision_layer = C.L_WORLD
	if down <= 0.0 and tilt <= 0.0 and wob <= 0.0: set_process(false)
