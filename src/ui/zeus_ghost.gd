class_name ZeusGhost
extends Node3D
## See-through preview of whatever is about to be put down or moved.

var mat := ShaderMaterial.new(); var mk: Maker; var parts: Array[Dictionary] = []      # {node, off: from the middle, turn, up: metres above the ground, k, id}
static var _pill: CapsuleMesh

func _init(m: Maker) -> void:
	mk = m; mat.shader = load("res://src/shaders/holo.gdshader"); physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; process_mode = Node.PROCESS_MODE_ALWAYS

func clear() -> void:
	parts.clear(); for c in get_children(): c.queue_free()

func _part(n: Node3D, k: String, off := Vector3.ZERO, turn := 0.0, up := 0.0, id := "") -> void:
	add_child(n); n.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; parts.append({"node": n, "k": k, "off": off, "turn": turn, "up": up, "id": id})

func _model(path: String, pal := "west", hide := []) -> Node3D:
	var m := DB.model(path, pal)
	for h: String in hide: var n := C.find(m, h); if n: n.visible = false
	for q in MatLib.find_meshes(m):
		if String(q.name).begins_with("col_") or String(q.name) in ["lod1", "lod2"]: q.visible = false
		q.material_override = mat; q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return m

func _man() -> Node3D:
	if _pill == null: _pill = CapsuleMesh.new(); _pill.radius = 0.33; _pill.height = 1.55; _pill.radial_segments = 20; _pill.rings = 6
	var n := Node3D.new(); var m := MeshInstance3D.new(); m.mesh = _pill; m.position.y = 0.78; m.material_override = mat; m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; n.add_child(m); return n

## The preview of the thing in hand.
func build(a: Dictionary) -> void:
	clear()
	match a.get("k", ""):
		"group": var roles: Array = Loadouts.GROUPS[a.id]; for i in roles.size(): _part(_man(), "man", Vector3((i % 2) * 2.2 - 1.1, 0, (i / 2) * 2.4))
		"man", "me": _part(_man(), "man")
		"vehicle": var d := VDB.get_def(a.id); _part(_model(d.path, "west", d.get("hide", [])), "vehicle", Vector3.ZERO, 0.0, 0.0, a.id)
		"crate": _part(_model("res://assets/models/props/%s.glb" % Crate.LOOK.get(a.id, "crate_supply")), "crate")
		"thing": _part(_model(Palette.model_path(a.id), "east"), "thing", Vector3.ZERO, 0.0, 0.0, a.id)
		"charge": _part(_model(DB.item_model(a.id)), "crate")
		"target": _part(_model("res://assets/models/props/target_%s.glb" % a.id), "crate")
		"paste": for e: Dictionary in a.list: if not e.is_empty(): _copy(e, a.mid)

func _copy(e: Dictionary, mid: Vector3) -> void:
	var o: Vector3 = e.x.origin; var off := C.flat(o - mid); var up := maxf(0.0, mk.above(o)); if up < 0.6: up = 0.0
	match e.t:
		"vehicle": var d := VDB.get_def(e.id); _part(_model(d.path, "west", d.get("hide", [])), "vehicle", off, e.yaw, up, e.id)
		"man": _part(_man(), "man", off, e.yaw, up)
		"thing": _part(_model(Palette.model_path(e.id), "east"), "thing", off, e.yaw, up, e.id)
		"crate": _part(_model("res://assets/models/props/%s.glb" % Crate.LOOK.get(e.id, "crate_supply")), "crate", off, e.yaw, up)
		"charge": _part(_model(DB.item_model(e.id)), "crate", off, e.yaw, up)
		"target": _part(_model("res://assets/models/props/target_%s.glb" % e.id), "crate", off, e.yaw, up)

## The preview of things that are being carried somewhere else. A crowd is shown by its first two dozen.
func mirror(nodes: Array, mid: Vector3) -> void:
	clear()
	for n: Variant in nodes.slice(0, 24):
		if n is Soldier: _part(_man(), "man", C.flat(n.global_position - mid), n.look_yaw, _up(n)); continue
		if n is Vehicle: var d := VDB.get_def(n.id); _part(_model(d.path, "west", d.get("hide", [])), "vehicle", C.flat(n.global_position - mid), C.yaw_of(-n.global_basis.z), _up(n), n.id); continue
		var e := mk.describe(n); if not e.is_empty(): _copy(e, mid)

func _up(n: Node3D) -> float: var u := mk.above(n.global_position); return u if u > 0.6 else 0.0

## Moves the preview to p, turned by yaw. `lift`: metres on top of what each thing had.
func pose(p: Vector3, yaw: float, ok: bool, col := UIKit.INFO, lift := 0.0) -> void:
	mat.set_shader_parameter("col", col if ok else UIKit.BAD); var floor_ := p.y - mk.world.height_at(p.x, p.z); if floor_ < 0.6: floor_ = 0.0
	for q in parts:
		var o := p + (q.off as Vector3).rotated(Vector3.UP, yaw); var h: float = mk.world.height_at(o.x, o.z); o.y = h + maxf(floor_, q.up) + lift; var y: float = yaw + q.turn; var n: Node3D = q.node
		if q.k == "thing": n.global_transform = mk.stand(q.id, o, y); continue
		var b := Basis(Vector3.UP, y)
		if q.k != "man" and o.y - h < 0.6: var up := mk.world.data.normal(o.x, o.z, 2.0); if up.y < 0.999: var f := -b.z; b = Basis.looking_at((f - up * f.dot(up)).normalized(), up)
		n.global_transform = Transform3D(b, o)
