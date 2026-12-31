class_name Vegetation
extends Node3D
## Trees (streamed multimeshes with per-tree LOD), their trunk colliders near active units, falling trees, and the grass around the camera.

const R0 := 85.0; const R1 := 330.0
const SUPER := 4                                # lod2 is drawn in blocks of 4x4 tree cells
const TRUNK := {"tree_spruce_a": 0.24, "tree_spruce_b": 0.18, "tree_pine": 0.24, "tree_oak": 0.36, "tree_beech": 0.30, "tree_birch": 0.17, "tree_poplar": 0.26, "tree_apple": 0.16, "tree_dead": 0.20, "rock_medium": 0.0, "rock_large": 0.0}
const LEAF := {"leaf": [Color(0.115, 0.215, 0.045), Color(0.225, 0.315, 0.075)], "leaf_dark": [Color(0.040, 0.098, 0.035), Color(0.085, 0.155, 0.050)], "leaf_yellow": [Color(0.270, 0.310, 0.075), Color(0.420, 0.390, 0.105)], "bark": [Color(0.175, 0.125, 0.080), Color(0.26, 0.20, 0.14)], "bark_birch": [Color(0.62, 0.60, 0.55), Color(0.80, 0.78, 0.72)], "bark_dark": [Color(0.10, 0.075, 0.05), Color(0.16, 0.12, 0.09)]}

var d: TerrainData; var cell := 128.0; var species: Array = []; var index: PackedInt32Array; var data: PackedFloat32Array; var cells := {}      # Vector2i -> Array of row numbers
var protos := {}                               # species -> {lod0, lod1, lod2 meshes, h}
var live0 := {}; var live2 := {}; var bodies := {}; var body_info := {}; var end2 := 2800.0; var scenario: RID; var mats: Array[ShaderMaterial] = []; var grass: MultiMeshInstance3D; var gmat: ShaderMaterial; var lawns: Array[MultiMeshInstance3D] = []
var fallen := {}                                # row*65536+i -> true
var _last := Vector3.INF; var _todo: Array = []; var falling: Array[Dictionary] = []

func setup(data_: TerrainData) -> void:
	d = data_; cell = d.meta.get("tree_cell", 128.0); species = d.meta.get("species", []); end2 = float(Game.settings.object_distance) * 1.55
	if FileAccess.file_exists(d.dir + "trees_index.bin"): index = FileAccess.get_file_as_bytes(d.dir + "trees_index.bin").to_int32_array(); data = FileAccess.get_file_as_bytes(d.dir + "trees.bin").to_float32_array()
	for r in index.size() / 5:
		var k := Vector2i(index[r * 5], index[r * 5 + 1])
		if not cells.has(k): cells[k] = []
		cells[k].append(r)
	if not Game.headless:
		scenario = get_world_3d().scenario
		for s: String in species: protos[s] = _proto(s)
		_grass()

func _proto(s: String) -> Dictionary:
	var sc := DB.scene("res://assets/models/nature/%s.glb" % s); var o := {}; if sc == null: return o
	var n := sc.instantiate()
	for m in MatLib.find_meshes(n):
		var l := String(m.name)
		if l not in ["lod0", "lod1", "lod2"]: continue
		var mesh: ArrayMesh = m.mesh.duplicate(); var win: Array = {"lod0": [0.0, R0], "lod1": [R0, R1], "lod2": [R1, end2]}[l]
		if s.begins_with("rock"):                       # rocks keep the generic look
			for i in mesh.get_surface_count(): mesh.surface_set_material(i, MatLib.get_mat(mesh.surface_get_material(i).resource_name))
			o[l] = mesh; continue
		if s.begins_with("bush") or s in ["fern", "reeds", "flowers", "grass_tuft", "wheat_tuft", "corn"]: win = {"lod0": [0.0, 45.0], "lod1": [45.0, 150.0], "lod2": [150.0, 620.0]}[l]
		for i in mesh.get_surface_count():
			var mn: String = mesh.surface_get_material(i).resource_name.get_slice(".", 0); var c: Array = LEAF.get(mn, LEAF["leaf"] if mn.begins_with("leaf") else LEAF["bark"]); var sm := ShaderMaterial.new(); sm.shader = load("res://src/shaders/foliage.gdshader")
			for kv: Array in [["color", c[0]], ["color2", c[1]], ["noise_tex", MatLib.noise()], ["leaf", 1.0 if mn.begins_with("leaf") else 0.0], ["near_d", win[0]], ["far_d", win[1]]]: sm.set_shader_parameter(kv[0], kv[1])
			mesh.surface_set_material(i, sm); mats.append(sm)
		o[l] = mesh
	n.free(); return o

func _exit_tree() -> void:
	for t: Dictionary in [live0, live2]:
		for k: Vector2i in t: _free(t[k])
	for b: RID in body_info: PhysicsServer3D.free_rid(b)

func _free(a: Array) -> void:
	for r: RID in a: RenderingServer.free_rid(r)

func cell_center(k: Vector2i) -> Vector3:
	return Vector3(-d.half + (k.x + 0.5) * cell, 0, -d.half + (k.y + 0.5) * cell)

func cell_of(p: Vector3) -> Vector2i:
	return Vector2i(int(floorf((p.x + d.half) / cell)), int(floorf((p.z + d.half) / cell)))

# ---------------------------------------------------------------- streaming
func update(cam: Vector3, dt: float) -> void:
	_fall(dt)
	if Game.headless or protos.is_empty(): return
	for m in mats: m.set_shader_parameter("t_now", Game.time)
	for g in lawns: (g.material_override as ShaderMaterial).set_shader_parameter("t_now", Game.time)
	if _last == Vector3.INF or _last.distance_to(cam) > 16.0: _last = cam; _plan(cam)
	var budget := 6 if _todo.size() < 400 else 40
	while budget > 0 and not _todo.is_empty(): var j: Array = _todo.pop_back(); budget -= 1; (_make0 if j[0] == 0 else _make2).call(j[1])

func flush(cam: Vector3) -> void:                      # loading screen: build everything now
	_last = cam; _plan(cam)
	while not _todo.is_empty(): var j: Array = _todo.pop_back(); (_make0 if j[0] == 0 else _make2).call(j[1])

func _plan(cam: Vector3) -> void:
	_todo.clear(); var want := {}; var c := cell_of(cam); var r := int(ceil((R1 + 40.0) / cell)) + 1
	for z in range(c.y - r, c.y + r + 1): for x in range(c.x - r, c.x + r + 1):
		var k := Vector2i(x, z)
		if cells.has(k) and _box_dist(cell_center(k), cell * 0.5, cam) < R1 + 30.0: want[k] = true; if not live0.has(k): _todo.append([0, k, _box_dist(cell_center(k), cell * 0.5, cam)])
	for k: Vector2i in live0.keys(): if not want.has(k): _free(live0[k]); live0.erase(k)
	var sc := cell * SUPER; var s := Vector2i(int(floorf((cam.x + d.half) / sc)), int(floorf((cam.z + d.half) / sc))); var rs := int(ceil(end2 / sc)) + 1; want = {}
	for z in range(s.y - rs, s.y + rs + 1): for x in range(s.x - rs, s.x + rs + 1):
		var k := Vector2i(x, z); var ctr := Vector3(-d.half + (x + 0.5) * sc, 0, -d.half + (z + 0.5) * sc); var bd := _box_dist(ctr, sc * 0.5, cam)
		if x < 0 or z < 0 or bd > end2: continue
		want[k] = true; if not live2.has(k): _todo.append([2, k, bd])
	for k: Vector2i in live2.keys(): if not want.has(k): _free(live2[k]); live2.erase(k)
	_todo.sort_custom(func(a: Array, b: Array) -> bool: return a[2] > b[2])

func _box_dist(c: Vector3, h: float, p: Vector3) -> float:
	return Vector2(maxf(absf(p.x - c.x) - h, 0.0), maxf(absf(p.z - c.z) - h, 0.0)).length()

func _rows_buffer(r: int) -> PackedFloat32Array:
	var f := index[r * 5 + 3] * 12; var b := data.slice(f, f + index[r * 5 + 4] * 12)
	for i in index[r * 5 + 4]: if fallen.has(r * 65536 + i): for j in [0, 1, 2, 4, 5, 6, 8, 9, 10]: b[i * 12 + j] = 0.0
	return b

func _inst(mesh: Mesh, buf: PackedFloat32Array, n: int, at: Vector3, ab: AABB, shadow: bool, vis: int) -> Array:
	var mm := RenderingServer.multimesh_create(); RenderingServer.multimesh_allocate_data(mm, n, RenderingServer.MULTIMESH_TRANSFORM_3D); RenderingServer.multimesh_set_mesh(mm, mesh.get_rid()); RenderingServer.multimesh_set_buffer(mm, buf); RenderingServer.multimesh_set_visible_instances(mm, vis); RenderingServer.multimesh_set_custom_aabb(mm, ab)
	var i := RenderingServer.instance_create2(mm, scenario); RenderingServer.instance_set_transform(i, Transform3D(Basis(), at)); RenderingServer.instance_geometry_set_cast_shadows_setting(i, RenderingServer.SHADOW_CASTING_SETTING_ON if shadow else RenderingServer.SHADOW_CASTING_SETTING_OFF)
	return [i, mm]

func _make0(k: Vector2i) -> void:
	var out: Array = []; var at := cell_center(k); var y0 := d.height(at.x, at.z); var ab := AABB(Vector3(-cell * 0.5 - 8, y0 - 90, -cell * 0.5 - 8), Vector3(cell + 16, 200, cell + 16))
	for r: int in cells[k]:
		var s: String = species[index[r * 5 + 2]]; var p: Dictionary = protos.get(s, {}); if p.is_empty(): continue
		var n := index[r * 5 + 4]; var b := _rows_buffer(r); var vis := maxi(1, int(n * float(Game.settings.tree_density))) if s.begins_with("bush") else n
		if p.has("lod0"): out.append_array(_inst(p.lod0, b, n, at, ab, true, vis))
		if p.has("lod1"): out.append_array(_inst(p.lod1, b, n, at, ab, not s.begins_with("bush"), vis))
		if s.begins_with("bush") and p.has("lod2"): out.append_array(_inst(p.lod2, b, n, at, ab, false, vis))
	live0[k] = out

func _make2(k: Vector2i) -> void:
	var by := {}; var sc := cell * SUPER; var at := Vector3(-d.half + (k.x + 0.5) * sc, 0, -d.half + (k.y + 0.5) * sc)
	for z in SUPER: for x in SUPER:
		var ck := Vector2i(k.x * SUPER + x, k.y * SUPER + z); if not cells.has(ck): continue
		var off := cell_center(ck) - at
		for r: int in cells[ck]:
			var s: int = index[r * 5 + 2]; var nm: String = species[s]; if nm.begins_with("bush") or not protos.get(nm, {}).has("lod2"): continue
			var b := _rows_buffer(r); var n := int(ceil(index[r * 5 + 4] * float(Game.settings.tree_density)))
			for i in n: b[i * 12 + 3] += off.x; b[i * 12 + 11] += off.z
			if not by.has(s): by[s] = PackedFloat32Array()
			by[s].append_array(b.slice(0, n * 12))
	var out: Array = []; var y0 := d.height(at.x, at.z); var ab := AABB(Vector3(-sc * 0.5 - 8, y0 - 160, -sc * 0.5 - 8), Vector3(sc + 16, 360, sc + 16))
	for s: int in by: out.append_array(_inst(protos[species[s]].lod2, by[s], by[s].size() / 12, at, ab, false, -1))
	live2[k] = out

# ---------------------------------------------------------------- trunk colliders around active units
func need_colliders(points: Array[Vector3], reach := 40.0) -> void:
	var want := {}
	for p in points:
		var a := cell_of(p - Vector3(reach, 0, reach)); var b := cell_of(p + Vector3(reach, 0, reach))
		for z in range(a.y, b.y + 1): for x in range(a.x, b.x + 1): if cells.has(Vector2i(x, z)): want[Vector2i(x, z)] = true
	var made := 0
	for k: Vector2i in want:
		if bodies.has(k): bodies[k].t = Game.time; continue
		if made >= 3 and Game.time > 1.0: break
		made += 1; _make_body(k)
	for k: Vector2i in bodies.keys(): if Game.time - bodies[k].t > 12.0: PhysicsServer3D.free_rid(bodies[k].rid); body_info.erase(bodies[k].rid); bodies.erase(k)

func _make_body(k: Vector2i) -> void:
	var b := PhysicsServer3D.body_create(); PhysicsServer3D.body_set_mode(b, PhysicsServer3D.BODY_MODE_STATIC); var at := cell_center(k); var map: Array = []
	for r: int in cells[k]:
		var s: String = species[index[r * 5 + 2]]; var rad: float = TRUNK.get(s, 0.0); if rad <= 0.0: continue
		var f := index[r * 5 + 3] * 12
		for i in index[r * 5 + 4]:
			if fallen.has(r * 65536 + i): continue
			var o := f + i * 12; var sc := data[o + 5]; PhysicsServer3D.body_add_shape(b, _trunk(rad * snappedf(sc, 0.15)), Transform3D(Basis(), Vector3(data[o + 3], data[o + 7] + 3.0, data[o + 11]))); map.append(r * 65536 + i)
	PhysicsServer3D.body_set_state(b, PhysicsServer3D.BODY_STATE_TRANSFORM, Transform3D(Basis(), at)); PhysicsServer3D.body_set_collision_layer(b, C.L_TREE); PhysicsServer3D.body_set_collision_mask(b, 0); PhysicsServer3D.body_attach_object_instance_id(b, get_instance_id()); PhysicsServer3D.body_set_space(b, get_world_3d().space)
	bodies[k] = {"rid": b, "t": Game.time}; body_info[b] = {"mat": "tree", "cell": k, "map": map}

var _trunks := {}
func _trunk(r: float) -> RID:
	var key := snappedf(maxf(r, 0.1), 0.05)
	if not _trunks.has(key): var c := CylinderShape3D.new(); c.radius = key; c.height = 7.0; _trunks[key] = c
	return (_trunks[key] as CylinderShape3D).get_rid()

## Trunk positions near a point: [Vector3 base, radius].
func trunks_near(p: Vector3, r: float) -> Array:
	var out := []; var a := cell_of(p - Vector3(r, 0, r)); var b := cell_of(p + Vector3(r, 0, r)); var r2 := r * r
	for z in range(a.y, b.y + 1): for x in range(a.x, b.x + 1):
		var k := Vector2i(x, z); if not cells.has(k): continue
		var c := cell_center(k)
		for row: int in cells[k]:
			var rad: float = TRUNK.get(species[index[row * 5 + 2]], 0.0); if rad <= 0.0: continue
			var f := index[row * 5 + 3] * 12
			for i in index[row * 5 + 4]:
				var o := f + i * 12; var dx := c.x + data[o + 3] - p.x; var dz := c.z + data[o + 11] - p.z
				if dx * dx + dz * dz < r2 and not fallen.has(row * 65536 + i): out.append([Vector3(p.x + dx, data[o + 7], p.z + dz), rad * data[o + 5], row * 65536 + i])
	return out

func knock_by_shape(rid: RID, shape: int, dir: Vector3) -> bool:
	var inf: Dictionary = body_info.get(rid, {}); if inf.is_empty() or shape >= inf.map.size(): return false
	if fallen.has(inf.map[shape]): return false
	PhysicsServer3D.body_set_shape_disabled(rid, shape, true); _knock(inf.map[shape], inf.cell, dir); return true

func knock_id(id: int, at: Vector3, dir: Vector3) -> void:
	if fallen.has(id): return
	var k := cell_of(at); _knock(id, k, dir)
	if bodies.has(k): var i: int = body_info[bodies[k].rid].map.find(id); if i >= 0: PhysicsServer3D.body_set_shape_disabled(bodies[k].rid, i, true)

func blast(p: Vector3, r: float) -> void:
	for t: Array in trunks_near(p, r):
		if randf() < 1.15 - (t[0] as Vector3).distance_to(p) / r * 0.7:
			var k := cell_of(t[0]); _knock(t[2], k, C.flat((t[0] as Vector3) - p).normalized())
			if bodies.has(k): var inf: Dictionary = body_info[bodies[k].rid]; var i: int = inf.map.find(t[2]); if i >= 0: PhysicsServer3D.body_set_shape_disabled(bodies[k].rid, i, true)

func _knock(id: int, k: Vector2i, dir: Vector3) -> void:
	fallen[id] = true; var row := id / 65536; var i := id % 65536; var o := index[row * 5 + 3] * 12 + i * 12; var c := cell_center(k); var s: String = species[index[row * 5 + 2]]; var xf := Transform3D(Basis(Vector3(data[o], data[o + 4], data[o + 8]), Vector3(data[o + 1], data[o + 5], data[o + 9]), Vector3(data[o + 2], data[o + 6], data[o + 10])), Vector3(c.x + data[o + 3], data[o + 7], c.z + data[o + 11]))
	Sfx.at("crash", xf.origin, -6.0)
	if Game.headless or not protos.has(s) or not protos[s].has("lod1"): return
	if live0.has(k): _free(live0[k]); _make0(k)
	var sk := Vector2i(k.x / SUPER, k.y / SUPER); if live2.has(sk): _free(live2[sk]); _make2(sk)
	var m := MeshInstance3D.new(); var mesh: ArrayMesh = protos[s].lod1.duplicate()
	for j in mesh.get_surface_count(): var sm: ShaderMaterial = mesh.surface_get_material(j).duplicate(); sm.set_shader_parameter("near_d", 0.0); sm.set_shader_parameter("far_d", 900.0); sm.set_shader_parameter("sway", 0.0); mesh.surface_set_material(j, sm)
	m.mesh = mesh; add_child(m); m.global_transform = xf; m.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; var ax := Vector3.UP.cross(dir if dir.length() > 0.1 else Vector3.RIGHT).normalized(); falling.append({"n": m, "x": xf, "ax": ax, "a": 0.02, "w": 0.35, "until": Game.time + 180.0})

func _fall(dt: float) -> void:
	var i := 0
	while i < falling.size():
		var f := falling[i]
		if f.a < 1.45:
			f.w += sin(f.a) * 1.7 * dt; f.a = minf(1.45, f.a + f.w * dt); (f.n as Node3D).global_transform = Transform3D(Basis(f.ax, f.a) * f.x.basis, f.x.origin)
			if f.a >= 1.45: Fx.impact(f.x.origin + Basis(f.ax, f.a) * Vector3(0, 6, 0), Vector3.UP, "grass", 0.05); Sfx.at("crash", f.x.origin, -4.0)
		if Game.time > f.until: f.n.queue_free(); falling[i] = falling[-1]; falling.pop_back()
		else: i += 1

# ---------------------------------------------------------------- grass
func _grass() -> void:
	for g in lawns: if is_instance_valid(g): g.queue_free()
	lawns.clear(); grass = null; gmat = null; var dens: float = Game.settings.grass_density; if dens <= 0.01: return
	grass = _lawn(21.0, int(15000 * dens), 9, true, 1.0); gmat = grass.material_override; _lawn(74.0, int(44000 * dens), 5, false, 1.0)

## A square of tufts around the camera. Near ones have curved blades, far ones are plain spikes.
func _lawn(ext: float, n: int, blades: int, fine: bool, wide: float) -> MultiMeshInstance3D:
	var st := SurfaceTool.new(); st.begin(Mesh.PRIMITIVE_TRIANGLES); var rng := RandomNumberGenerator.new(); rng.seed = 5 + blades
	for b in blades:
		var a := rng.randf() * TAU; var o := Vector3(rng.randf_range(-0.30, 0.30), 0, rng.randf_range(-0.30, 0.30)); var dir := Vector3(cos(a), 0, sin(a)); var side := Vector3(-dir.z, 0, dir.x) * (rng.randf_range(0.012, 0.022) if fine else rng.randf_range(0.030, 0.050)); var ht := rng.randf_range(0.65, 1.0); var bend := dir * rng.randf_range(0.10, 0.32)
		var pts := [[o - side, 0.0], [o + side, 0.0], [o + bend * 0.35 - side * 0.8 + Vector3(0, ht * 0.55, 0), 0.55], [o + bend * 0.35 + side * 0.8 + Vector3(0, ht * 0.55, 0), 0.55], [o + bend + Vector3(0, ht, 0), 1.0]]
		for t: Array in ([[0, 1, 2], [1, 3, 2], [2, 3, 4]] if fine else [[0, 1, 4]]): for i: int in t: st.set_uv(Vector2(0, pts[i][1])); st.set_normal(Vector3.UP); st.add_vertex(pts[i][0])
	var mm := MultiMesh.new(); mm.transform_format = MultiMesh.TRANSFORM_3D; mm.use_custom_data = true; mm.mesh = st.commit(); mm.instance_count = n
	for i in n: mm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, rng.randf() * TAU), Vector3(rng.randf_range(-ext, ext), 0, rng.randf_range(-ext, ext)))); mm.set_instance_custom_data(i, Color(rng.randf(), rng.randf(), 0, 0))
	var mat := ShaderMaterial.new(); mat.shader = load("res://src/shaders/grass.gdshader"); Game.world.terrain.bind(mat); mat.set_shader_parameter("extent", ext); mat.set_shader_parameter("wide", wide)
	var g := MultiMeshInstance3D.new(); g.multimesh = mm; g.material_override = mat; g.custom_aabb = AABB(Vector3.ONE * -30000, Vector3.ONE * 60000); g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; g.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; add_child(g); lawns.append(g); return g
