class_name Structures
extends Node3D
## Every placed building, wall and prop: instanced visuals per 256 m cell, one static physics body each, and live doors and
## windows around the camera.

const VC := 256.0                      # visual cell
const HC := 64.0                       # lookup cell
const ACTIVE_R := 95.0
const TC := 24.0                       # cell of the table of tall things

class Proto:
	var name := ""; var visuals: Array = []        # [Mesh, Transform3D, node name]
	var trim: ArrayMesh; var shapes: Array = []     # [Shape3D, class]
	var doors: Array[Dictionary] = []; var panes: Array[Dictionary] = []; var marks := {}; var nav := {}; var aabb := AABB(); var radius := 1.0; var solid: PackedVector2Array = PackedVector2Array(); var enclosed := false; var vis_end := 900.0; var foot := Rect2()

var tall := {}                                  # cell -> highest roof, mast or tower
var late := {}                                  # item id -> meshes of things put up while the game runs
var inst_ref := {}                              # item id -> [[multimesh, index, cell centre]] of crushable things
var d: TerrainData; var protos := {}; var items: Array[Dictionary] = []; var hash_cells := {}; var body_info := {}; var live := {}; var vis_nodes := {}; var trim_ref := {}; var state := {}       # "item:door_1" -> value
var _last := Vector3.INF; var _busy: Array = []

func proto(n: String) -> Proto:
	if protos.has(n): return protos[n]
	var p := Proto.new(); p.name = n; protos[n] = p; var sc: PackedScene = null
	for sub: String in ["structures", "props", "nature"]:
		var path := "res://assets/models/%s/%s.glb" % [sub, n]
		if ResourceLoader.exists(path): sc = DB.scene(path); break
	if sc == null: return p
	var root := sc.instantiate() as Node3D; var first := true; var trims: Array = []
	for c in root.find_children("*", "Node3D", true, false):
		var nm := String(c.name); var x := C.rel_xform(c, root)
		if c is MeshInstance3D:
			if nm.begins_with("col_"):
				var sh: ConcavePolygonShape3D = c.mesh.create_trimesh_shape(); var cls := nm.substr(4); if cls == "sandbag" or not Ballistics.MATS.has(cls): cls = "concrete" if not Ballistics.MATS.has(cls) else cls
				if x != Transform3D.IDENTITY: var f := sh.get_faces(); for i in f.size(): f[i] = x * f[i]; sh = ConcavePolygonShape3D.new(); sh.set_faces(f)
				p.shapes.append([sh, cls]); p.aabb = c.get_aabb() if first else p.aabb.merge(x * c.get_aabb()); first = false; continue
			if nm in ["lod1", "lod2"]: continue
			var mesh := _painted(c.mesh)
			if nm.begins_with("door_"): p.doors.append({"name": nm, "x": x, "mesh": mesh, "box": c.get_aabb(), "slide": nm.begins_with("door_slide"), "metal": _is_metal(c.mesh)}); trims.append([mesh, x])
			elif nm.begins_with("glass_"): p.panes.append({"x": x, "mesh": mesh, "box": c.get_aabb()}); trims.append([mesh, x])
			else: p.visuals.append([mesh, x, nm])
		elif c.get_child_count() == 0 or nm.begins_with("nav") or nm.begins_with("pos") or nm.begins_with("win"):
			if nm.begins_with("nav"):
				var a := nm.split("__"); var id := int(a[0].get_slice("_", 1)); var l: Array[int] = []
				if a.size() > 1: for t in a[1].split("_", false): l.append(int(t))
				p.nav[id] = {"p": x.origin, "l": l, "out": nm.begins_with("navo")}
			else:
				var pre := nm.rstrip("0123456789").trim_suffix("_"); if not p.marks.has(pre): p.marks[pre] = []
				p.marks[pre].append(x)
	if first:
		for v: Array in p.visuals: p.aabb = p.aabb.merge(v[1] * (v[0] as Mesh).get_aabb())
	for id: int in p.nav: for o: int in p.nav[id].l: if p.nav.has(o) and id not in p.nav[o].l: p.nav[o].l.append(id)       # links go both ways
	p.radius = Vector2(maxf(absf(p.aabb.position.x), absf(p.aabb.end.x)), maxf(absf(p.aabb.position.z), absf(p.aabb.end.z))).length(); p.foot = Rect2(p.aabb.position.x, p.aabb.position.z, p.aabb.size.x, p.aabb.size.z)
	p.enclosed = p.nav.size() >= 2; p.vis_end = clampf(p.aabb.size.length() * 95.0, 160.0, 5200.0)
	if not trims.is_empty(): p.trim = _merge(trims)
	_rasterise(p); root.free(); return p

func _painted(m: Mesh) -> Mesh:
	var o: ArrayMesh = m.duplicate()
	for i in o.get_surface_count(): var sm := o.surface_get_material(i); if sm: o.surface_set_material(i, _bulb(sm.resource_name) if sm.resource_name.begins_with("light_") else MatLib.get_mat(sm.resource_name, "east"))
	return o

var bulbs := {}
func _bulb(n: String) -> Material:
	n = n.get_slice(".", 0); if bulbs.has(n): return bulbs[n]
	var m := ShaderMaterial.new(); m.shader = load("res://src/shaders/bulb.gdshader"); m.set_shader_parameter("col", {"light_red": Color(0.9, 0.08, 0.05), "light_amber": Color(1, 0.5, 0.06)}.get(n, Color(1, 0.95, 0.82))); if n == "light_white": m.set_meta("lamp", true)
	bulbs[n] = m; return m

func _is_metal(m: Mesh) -> bool:
	for i in m.get_surface_count(): var sm := m.surface_get_material(i); if sm and (sm.resource_name.begins_with("metal") or sm.resource_name in ["rust", "paint"]): return true
	return false

func _merge(parts: Array) -> ArrayMesh:
	var by := {}
	for t: Array in parts: for i in (t[0] as Mesh).get_surface_count():
		var mt: Material = (t[0] as Mesh).surface_get_material(i); if not by.has(mt): by[mt] = SurfaceTool.new(); by[mt].begin(Mesh.PRIMITIVE_TRIANGLES)
		(by[mt] as SurfaceTool).append_from(t[0], i, t[1])
	var out := ArrayMesh.new()
	for mt: Material in by: (by[mt] as SurfaceTool).commit(out); out.surface_set_material(out.get_surface_count() - 1, mt)
	return out

## Spots (0.5 m lattice, model space) where walls stand in the way of a walking blob.
func _rasterise(p: Proto) -> void:
	var seen := {}
	for sh: Array in p.shapes:
		var f := (sh[0] as ConcavePolygonShape3D).get_faces(); var i := 0
		while i < f.size():
			var a := f[i]; var b := f[i + 1]; var c := f[i + 2]; i += 3
			if maxf(a.y, maxf(b.y, c.y)) < 0.45 or minf(a.y, minf(b.y, c.y)) > 1.5: continue
			var n := clampi(int(ceil(maxf(a.distance_to(b), maxf(b.distance_to(c), c.distance_to(a))) / 0.4)), 1, 60)
			for u in n + 1: for v in n + 1 - u:
				var q := a + (b - a) * (float(u) / n) + (c - a) * (float(v) / n)
				if q.y > 0.45 and q.y < 1.5: seen[Vector2i(int(round(q.x * 2.0)), int(round(q.z * 2.0)))] = true
	for k: Vector2i in seen: p.solid.append(Vector2(k) * 0.5)

# ---------------------------------------------------------------- placement
func setup(data: TerrainData, objs: Dictionary) -> void:
	d = data; var types: Array = objs.get("types", [])
	for it: Array in objs.get("items", []): _register(types[int(it[0])], Transform3D(Basis(Vector3.UP, deg_to_rad(it[4])), Vector3(it[1], it[2], it[3])))
	if not Game.headless: _build_visuals()

func _register(type: String, x: Transform3D) -> int:
	var p := proto(type); var id := items.size(); items.append({"type": type, "x": x, "rid": RID()})
	var k := Vector2i(floori(x.origin.x / HC), floori(x.origin.z / HC)); if not hash_cells.has(k): hash_cells[k] = PackedInt32Array()
	hash_cells[k].append(id)
	if p.aabb.end.y > 8.0:                          # pilots want to know
		var top_y := x.origin.y + p.aabb.end.y; var rr := p.radius + 14.0
		for i in range(floori((x.origin.x - rr) / TC), floori((x.origin.x + rr) / TC) + 1): for j in range(floori((x.origin.z - rr) / TC), floori((x.origin.z + rr) / TC) + 1): tall[Vector2i(i, j)] = maxf(tall.get(Vector2i(i, j), -1e9), top_y)
	if not p.shapes.is_empty():
		var b := PhysicsServer3D.body_create(); PhysicsServer3D.body_set_mode(b, PhysicsServer3D.BODY_MODE_STATIC); var cl: Array[String] = []; var fence := true
		for s: Array in p.shapes: PhysicsServer3D.body_add_shape(b, (s[0] as Shape3D).get_rid()); cl.append(s[1]); fence = fence and s[1] == "fence"
		PhysicsServer3D.body_set_state(b, PhysicsServer3D.BODY_STATE_TRANSFORM, x); PhysicsServer3D.body_set_collision_layer(b, C.L_FENCE if fence or type in ["fence_chainlink", "gate_chainlink", "razorwire", "fence_rail", "camo_net"] else C.L_WORLD); PhysicsServer3D.body_set_collision_mask(b, 0); PhysicsServer3D.body_attach_object_instance_id(b, get_instance_id()); PhysicsServer3D.body_set_space(b, get_world_3d().space); items[id].rid = b; body_info[b] = {"item": id, "cls": cl}
	return id

## Put something up while the game runs (Zeus, scripted sites).
func place(type: String, x: Transform3D) -> int:
	var id := _register(type, x); if Game.world and Game.world.lamps: Game.world.lamps.add_late(id)
	if not Game.headless:
		var p := proto(type); var ns: Array[MeshInstance3D] = []; var parts := p.visuals.duplicate(); if p.trim: parts.append([p.trim, Transform3D.IDENTITY, "__trim"])
		for v: Array in parts:
			var mi := MeshInstance3D.new(); mi.mesh = v[0]; mi.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; add_child(mi); mi.global_transform = x * (v[1] as Transform3D); ns.append(mi)
			if v[2] == "__trim": mi.set_instance_shader_parameter("house", Lamps.house_thr(id, type) + 0.001); trim_ref[id] = [mi]
			elif v[2] in ["dish", "bar", "lid", "plate"]: vis_nodes["%d:%s" % [id, v[2]]] = [mi, 0, Vector3.ZERO, v[1]]
		late[id] = ns
	if Game.world: Game.world.nav.forget(x.origin)
	_last = Vector3.INF; return id

func _exit_tree() -> void:
	for b: RID in body_info: PhysicsServer3D.free_rid(b)

func _build_visuals() -> void:
	var by := {}
	for i in items.size():
		var it := items[i]; var o: Vector3 = it.x.origin; var k := Vector2i(floori(o.x / VC), floori(o.z / VC)); var key := [k, it.type]
		if not by.has(key): by[key] = PackedInt32Array()
		by[key].append(i)
	var od: float = Game.settings.object_distance
	for key: Array in by:
		var p := proto(key[1]); var ids: PackedInt32Array = by[key]; var c := Vector3((key[0].x + 0.5) * VC, 0, (key[0].y + 0.5) * VC); var end := minf(p.vis_end * od / 1800.0, 9000.0) + VC * 0.7
		var parts := p.visuals.duplicate(); if p.trim: parts.append([p.trim, Transform3D.IDENTITY, "__trim"])
		for v: Array in parts:
			var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_custom_data = v[2] == "__trim"; mm.mesh = v[0]; mm.instance_count = ids.size()
			if v[2] == "__trim": for i in ids.size(): mm.set_instance_custom_data(i, Color(Lamps.house_thr(ids[i], key[1]) + 0.001, 0, 0, 0))              # lit windows at night
			for i in ids.size(): var t: Transform3D = items[ids[i]].x * (v[1] as Transform3D); t.origin -= c; mm.set_instance_transform(i, t)
			var mi := MultiMeshInstance3D.new(); mi.multimesh = mm; mi.position = c; mi.visibility_range_end = end if v[2] != "__trim" else minf(end, 700.0); mi.visibility_range_end_margin = 20.0; mi.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; add_child(mi)
			if SOFT.has(key[1]):
				for i in ids.size():
					if not inst_ref.has(ids[i]): inst_ref[ids[i]] = []
					inst_ref[ids[i]].append([mm, i, c])
			if v[2] == "__trim":
				for i in ids.size(): trim_ref[ids[i]] = [mm, i, c]
			elif v[2] in ["dish", "bar", "lid", "plate"]:
				for i in ids.size(): vis_nodes["%d:%s" % [ids[i], v[2]]] = [mm, i, c, v[1]]

## Move an animated part (radar dish, boom bar ...) of a placed structure.
func set_part(id: int, part: String, local: Transform3D) -> void:
	var r: Array = vis_nodes.get("%d:%s" % [id, part], []); if r.is_empty() or gone.has(id): return
	if r[0] is MeshInstance3D: (r[0] as MeshInstance3D).global_transform = items[id].x * (r[3] as Transform3D) * local; return
	var t: Transform3D = items[id].x * (r[3] as Transform3D) * local; t.origin -= r[2]; (r[0] as MultiMesh).set_instance_transform(r[1], t)

func near(p: Vector3, r: float) -> PackedInt32Array:
	var out := PackedInt32Array(); var a := Vector2i(floori((p.x - r) / HC), floori((p.z - r) / HC)); var b := Vector2i(floori((p.x + r) / HC), floori((p.z + r) / HC))
	for z in range(a.y, b.y + 1): for x in range(a.x, b.x + 1):
		for id: int in hash_cells.get(Vector2i(x, z), PackedInt32Array()):
			var o: Vector3 = items[id].x.origin; if Vector2(o.x - p.x, o.z - p.z).length() < r + protos[items[id].type].radius: out.append(id)
	return out

## Id of the enclosed building around a point, or -1.
## Highest point of any building around here (-1e9 = none).
func top(x: float, z: float) -> float:
	return tall.get(Vector2i(floori(x / TC), floori(z / TC)), -1e9)

func building_at(p: Vector3) -> int:
	for id in near(p, 1.0):
		var pr: Proto = protos[items[id].type]
		if not pr.enclosed: continue
		var l: Vector3 = (items[id].x as Transform3D).affine_inverse() * p
		if pr.foot.has_point(Vector2(l.x, l.z)) and l.y > -1.0 and l.y < pr.aabb.end.y + 0.5: return id
	return -1

func marks(id: int, kind: String) -> Array[Transform3D]:
	var out: Array[Transform3D] = []
	for m: Transform3D in protos[items[id].type].marks.get(kind, []): out.append(items[id].x * m)
	return out

func nav_world(id: int, node: int) -> Vector3:
	return items[id].x * (protos[items[id].type].nav[node].p as Vector3)

# ---------------------------------------------------------------- live doors and glass near the camera
func update(cam: Vector3) -> void:
	if _last == Vector3.INF or _last.distance_to(cam) > 8.0:
		_last = cam; var want := {}
		for id in near(cam, ACTIVE_R):
			var p: Proto = protos[items[id].type]; if p.doors.is_empty() and p.panes.is_empty(): continue
			want[id] = true; if not live.has(id) and id not in _busy: _busy.append(id)
		for id: int in live.keys(): if not want.has(id) and (items[id].x.origin as Vector3).distance_to(cam) > ACTIVE_R + p_radius(id) + 25.0: _sleep(id)
		_busy.sort_custom(func(a: int, b: int) -> bool: return (items[a].x.origin as Vector3).distance_squared_to(cam) > (items[b].x.origin as Vector3).distance_squared_to(cam))
	for i in 2: if not _busy.is_empty(): _wake(_busy.pop_back())

func flush(cam: Vector3) -> void:
	_last = Vector3.INF; update(cam)
	while not _busy.is_empty(): _wake(_busy.pop_back())

func p_radius(id: int) -> float: return protos[items[id].type].radius

func _show_trim(id: int, on: bool) -> void:
	var r: Array = trim_ref.get(id, []); if r.is_empty(): return
	if r[0] is MeshInstance3D: (r[0] as MeshInstance3D).visible = on; return
	var t: Transform3D = items[id].x; t.origin -= r[2]; if not on: t.basis = Basis.from_scale(Vector3.ONE * 0.0001)
	(r[0] as MultiMesh).set_instance_transform(r[1], t)

func _wake(id: int) -> void:
	if live.has(id): return
	var p: Proto = protos[items[id].type]; var n := Node3D.new(); add_child(n); n.global_transform = items[id].x; live[id] = {"node": n, "doors": [], "panes": [], "glass": RID()}
	for i in p.doors.size(): var dr := Door.new(); dr.setup(self, id, p.doors[i]); n.add_child(dr); live[id].doors.append(dr)
	if not p.panes.is_empty():
		var b := PhysicsServer3D.body_create(); PhysicsServer3D.body_set_mode(b, PhysicsServer3D.BODY_MODE_STATIC)
		for i in p.panes.size():
			var pn := p.panes[i]; var broken: bool = state.get("%d:g%d" % [id, i], false); var bx := BoxShape3D.new(); bx.size = (pn.box as AABB).size.max(Vector3.ONE * 0.02); live[id].panes.append([null, bx]); PhysicsServer3D.body_add_shape(b, bx.get_rid(), pn.x * Transform3D(Basis(), (pn.box as AABB).get_center()), broken)
			if not broken and not Game.headless: var mi := MeshInstance3D.new(); mi.mesh = pn.mesh; mi.transform = pn.x; mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; mi.set_instance_shader_parameter("house", Lamps.house_thr(id, p.name) + 0.001); n.add_child(mi); live[id].panes[i][0] = mi
		PhysicsServer3D.body_set_state(b, PhysicsServer3D.BODY_STATE_TRANSFORM, items[id].x); PhysicsServer3D.body_set_collision_layer(b, C.L_GLASS); PhysicsServer3D.body_set_collision_mask(b, 0); PhysicsServer3D.body_attach_object_instance_id(b, get_instance_id()); PhysicsServer3D.body_set_space(b, get_world_3d().space); live[id].glass = b; body_info[b] = {"item": id, "glass": true, "cls": ["glass"]}
	_show_trim(id, false)

func _sleep(id: int) -> void:
	var l: Dictionary = live[id]; if (l.glass as RID).is_valid(): body_info.erase(l.glass); PhysicsServer3D.free_rid(l.glass)
	(l.node as Node).queue_free(); live.erase(id); _show_trim(id, true)

func break_pane(rid: RID, shape: int, dir: Vector3) -> void:
	var inf: Dictionary = body_info.get(rid, {}); if not inf.get("glass", false): return
	var id: int = inf.item; var key := "%d:g%d" % [id, shape]; if state.get(key, false): return
	state[key] = true; PhysicsServer3D.body_set_shape_disabled(rid, shape, true); var pn: Array = live[id].panes[shape]; var p: Proto = protos[items[id].type]; var c: Vector3 = items[id].x * (p.panes[shape].x as Transform3D) * (p.panes[shape].box as AABB).get_center()
	if pn[0]: (pn[0] as Node).queue_free(); pn[0] = null
	for i in 14: Fx.puff(c + Vector3(randfn(0, 0.3), randfn(0, 0.3), randfn(0, 0.3)), dir * randf_range(0.5, 2.5) + Vector3(randfn(0, 0.6), randf(), randfn(0, 0.6)), randf_range(0.02, 0.07), 0.02, randf_range(0.6, 1.1), Color(0.8, 0.9, 0.95, 0.75), 0.4, 9.8, 1.0, 9.0)
	Sfx.at("hit_glass", c, 0.0)

func door_near(p: Vector3, dir: Vector3, reach := 2.4) -> Door:
	var best: Door = null; var bs := 0.0
	for id: int in live:
		if (items[id].x.origin as Vector3).distance_to(p) > p_radius(id) + 4.0: continue
		for dr: Door in live[id].doors:
			var c := dr.middle(); var v := c - p; var l := v.length(); if l > reach: continue
			var sc := v.normalized().dot(dir) * 1.2 + (1.0 - l / reach); if sc > bs: bs = sc; best = dr
	return best

## Open every closed door close to a walking AI.
func open_for(p: Vector3) -> void:
	for id: int in live:
		if (items[id].x.origin as Vector3).distance_to(p) > p_radius(id) + 2.0: continue
		for dr: Door in live[id].doors: if not dr.is_open and not dr.locked and dr.middle().distance_to(p) < 1.7: dr.toggle(p)

# ---------------------------------------------------------------- crushing fences and light walls
const SOFT := {"fence_chainlink": 2500.0, "fence_wood": 1500.0, "fence_rail": 1200.0, "gate_chainlink": 3000.0, "gate_farm": 1500.0, "razorwire": 800.0, "sandbag_wall": 9000.0, "sandbag_short": 7000.0, "sandbag_corner": 9000.0, "sandbag_nest": 12000.0, "wall_stone": 16000.0, "wall_brick": 22000.0, "hay_bale": 2500.0, "boom_gate": 2500.0, "shed": 24000.0, "bus_stop": 14000.0, "camo_net": 4000.0, "tent_small": 5000.0, "checkpoint_booth": 14000.0, "power_pole": 9000.0, "lamp_post": 6000.0, "road_sign": 800.0, "grave": 4000.0, "wood_pile": 9000.0, "cone": 100.0, "crate_supply": 3000.0, "barrel": 700.0, "table_folding": 300.0, "wheelbarrow": 300.0, "jersey": 30000.0}
var gone := {}

## Knock over light structures in front of a vehicle with enough momentum.
func crush(v: Node3D, nose: Vector3, hw: float, sp: float, _heavy: bool) -> void:
	for id in near(nose, hw + 0.6):
		var it := items[id]; if gone.has(id) or not SOFT.has(it.type): continue
		var need: float = SOFT[it.type]; if v.mass * absf(sp) * 0.7 < need: continue
		var pr: Proto = protos[it.type]; var l: Vector3 = (it.x as Transform3D).affine_inverse() * nose; var c := Vector2(l.x, l.z).clamp(pr.foot.position, pr.foot.end); if Vector2(l.x, l.z).distance_to(c) > hw + 0.35: continue
		v.linear_velocity *= clampf(1.0 - need / (v.mass * absf(sp)) * 0.6, 0.5, 1.0); v._pv = v.linear_velocity; demolish(id)

func demolish(id: int) -> void:
	if gone.has(id): return
	remove(id); var it := items[id]; var o: Vector3 = it.x.origin; var pr: Proto = protos[it.type]; Sfx.at("crash", o, -3.0); for i in 7: Fx.impact(o + Vector3(randf_range(-1, 1) * pr.foot.size.x * 0.4, randf_range(0.2, 1.0), randf_range(-1, 1) * 0.4), Vector3.UP, "wood" if "wood" in it.type or "gate" in it.type else "dirt", 0.05)

## Takes a thing away without a sound.
func remove(id: int) -> void:
	if gone.has(id): return
	gone[id] = true; _busy.erase(id); var it := items[id]; var o: Vector3 = it.x.origin
	if (it.rid as RID).is_valid(): body_info.erase(it.rid); PhysicsServer3D.free_rid(it.rid); it.rid = RID()
	if live.has(id): _sleep(id)
	if Game.world and Game.world.lamps: Game.world.lamps.drop_item(id)
	for r: Array in inst_ref.get(id, []): var t := Transform3D(Basis.from_scale(Vector3.ONE * 0.0001), o - r[2]); (r[0] as MultiMesh).set_instance_transform(r[1], t)
	if late.has(id): trim_ref.erase(id)
	for n: Node in late.get(id, []): n.queue_free()
	late.erase(id); var k := Vector2i(floori(o.x / HC), floori(o.z / HC)); var a: PackedInt32Array = hash_cells[k]; a.remove_at(a.find(id)); hash_cells[k] = a; if Game.world: Game.world.nav.forget(o)
	_lower(o, protos[it.type])

## One of the tall ones is gone: look again how high the others reach around there.
func _lower(o: Vector3, pr: Proto) -> void:
	if pr.aabb.end.y <= 8.0: return
	var rr := pr.radius + 14.0; var others := near(o, rr * 2.0 + 60.0)
	for i in range(floori((o.x - rr) / TC), floori((o.x + rr) / TC) + 1):
		for j in range(floori((o.z - rr) / TC), floori((o.z + rr) / TC) + 1):
			tall.erase(Vector2i(i, j))
			for id in others:
				var q: Proto = protos[items[id].type]; var c: Vector3 = items[id].x.origin; var r := q.radius + 14.0; if q.aabb.end.y <= 8.0: continue
				if i >= floori((c.x - r) / TC) and i <= floori((c.x + r) / TC) and j >= floori((c.z - r) / TC) and j <= floori((c.z + r) / TC): tall[Vector2i(i, j)] = maxf(tall.get(Vector2i(i, j), -1e9), c.y + q.aabb.end.y)
