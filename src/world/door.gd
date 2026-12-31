class_name Door
extends AnimatableBody3D
## A door leaf that swings (or slides). Its state is remembered by Structures when the building is unloaded.

var info := {}; var key := ""; var owner_id := -1; var st: Structures; var is_open := false; var locked := false; var t := 0.0; var home: Transform3D; var sgn := 1.0; var box: AABB; var auto_close := 0.0

func setup(s: Structures, id: int, d: Dictionary) -> void:
	st = s; owner_id = id; info = d; key = "%d:%s" % [id, d.name]; home = d.x; transform = home; box = d.box; sync_to_physics = false; collision_layer = C.L_WORLD; collision_mask = 0; set_meta("mat", "sheet" if d.metal else "wood")
	var cs := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = box.size.max(Vector3.ONE * 0.03); cs.shape = b; cs.position = box.get_center(); add_child(cs)
	if not Game.headless: var m := MeshInstance3D.new(); m.mesh = d.mesh; add_child(m)
	locked = st.state.get(key + ":lock", false); is_open = st.state.get(key, false); sgn = st.state.get(key + ":s", 1.0); t = 1.0 if is_open else 0.0; _apply(); set_physics_process(false)

func middle() -> Vector3:
	return get_parent().global_transform * home * box.get_center()

func set_locked(v: bool) -> void:
	locked = v; st.state[key + ":lock"] = v

func toggle(from := Vector3.INF) -> void:
	if locked: Sfx.at("dryfire", middle(), 0.0); return
	is_open = not is_open; st.state[key] = is_open
	if is_open and from != Vector3.INF and not info.slide:         # swing away from whoever opens it
		var l: Vector3 = (get_parent().global_transform * home).affine_inverse() * from; var c := box.get_center(); var along := Vector3(c.x, 0, c.z).normalized(); var nrm := along.cross(Vector3.UP); sgn = 1.0 if nrm.dot(l) * 1.0 > 0.0 else -1.0; st.state[key + ":s"] = sgn
	var k := "door_metal" if info.metal else "door_wood"; Sfx.at("cell_door" if st.items[owner_id].type == "prison_block" and info.metal else k + ("_open" if is_open else "_close"), middle(), -2.0); set_physics_process(true)
	if info.slide and Sfx.live(): var l := Sfx.loop("gate_loop", self, -5.0, 90.0); get_tree().create_timer(0.55).timeout.connect(l.queue_free)

func _physics_process(dt: float) -> void:
	t = move_toward(t, 1.0 if is_open else 0.0, dt * 2.4); _apply()
	if (is_open and t >= 1.0) or (not is_open and t <= 0.0): set_physics_process(false)

func _apply() -> void:
	var e := smoothstep(0.0, 1.0, t); collision_layer = C.L_WORLD if t <= 0.02 else C.L_LEAF
	if info.slide: transform = home * Transform3D(Basis(), Vector3(box.size.x * 0.95 * e, 0, 0))
	else: transform = home * Transform3D(Basis(Vector3.UP, deg_to_rad(98.0) * e * sgn), Vector3.ZERO)
