class_name Terrain
extends Node3D
## Draws the land: nested grid rings around the camera displaced on the GPU, plus the sea and lakes. Also owns the collision height field.

const N := 96                  # half width of a ring in grid cells
const LEVELS := 7
var d: TerrainData; var mat: ShaderMaterial; var rings: Array[Node3D] = []; var waters: Array[MeshInstance3D] = []; var body: StaticBody3D

func setup(data: TerrainData) -> void:
	d = data; _collision()
	if Game.headless: return
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	mat = ShaderMaterial.new(); mat.shader = load("res://src/shaders/terrain.gdshader"); bind(mat); mat.set_shader_parameter("tree_end", 2800.0)
	var cache := {}; var ab := AABB(Vector3(-N - 2, d.hmin - 5.0, -N - 2), Vector3(2 * N + 4, d.hrange + 30.0, 2 * N + 4))
	for l in LEVELS:
		var ring := Node3D.new(); add_child(ring); rings.append(ring)
		for bz in 6: for bx in 6:
			var x0 := -N + bx * 32; var z0 := -N + bz * 32; var x1 := x0 + 32; var z1 := z0 + 32
			if l > 0 and x0 >= -N / 2.0 and x1 <= N / 2.0 and z0 >= -N / 2.0 and z1 <= N / 2.0: continue     # covered by the finer ring
			if bx == 0: x0 -= 2
			if bx == 5: x1 += 2
			if bz == 0: z0 -= 2
			if bz == 5: z1 += 2
			_block(ring, x0, z0, x1, z1, cache, ab, l > 0)
	_water(0.0, Vector3.ZERO, 60000.0)
	for lk: Dictionary in d.lakes: _water(lk.y, Vector3(lk.x, lk.y, lk.z), float(lk.r) * 2.0)

func bind(m: ShaderMaterial) -> void:
	for k: Array in [["height_tex", d.height_tex], ["ground_tex", d.ground_tex], ["roads_tex", d.roads_tex], ["noise_tex", MatLib.noise()], ["map_size", d.size], ["map_cell", d.cell], ["h_min", d.hmin], ["h_range", d.hrange]]: m.set_shader_parameter(k[0], k[1])

func _block(ring: Node3D, x0: int, z0: int, x1: int, z1: int, cache: Dictionary, ab: AABB, hole: bool) -> void:
	var key := "%d,%d,%d,%d,%s" % [x0, z0, x1, z1, hole]
	if not cache.has(key):
		var w := x1 - x0 + 1; var dp := z1 - z0 + 1; var v := PackedVector3Array(); v.resize(w * dp); var idx := PackedInt32Array()
		for z in dp: for x in w: v[z * w + x] = Vector3(x0 + x, 0, z0 + z)
		for z in dp - 1: for x in w - 1:
			# the ring below covers the middle: leave out cells well inside it
			if hole and absi(2 * (x0 + x) + 1) < N - 4 and absi(2 * (z0 + z) + 1) < N - 4: continue
			var a := z * w + x; idx.append_array([a, a + 1, a + w, a + 1, a + w + 1, a + w])
		if idx.is_empty(): cache[key] = null
		else:
			var arr := []; arr.resize(Mesh.ARRAY_MAX); arr[Mesh.ARRAY_VERTEX] = v; arr[Mesh.ARRAY_INDEX] = idx; var m := ArrayMesh.new(); m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr); cache[key] = m
	if cache[key] == null: return
	var mi := MeshInstance3D.new(); mi.mesh = cache[key]; mi.material_override = mat; mi.custom_aabb = AABB(Vector3(x0 - 1, ab.position.y, z0 - 1), Vector3(x1 - x0 + 2, ab.size.y, z1 - z0 + 2)); mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON; mi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED; ring.add_child(mi)

func _water(y: float, at: Vector3, sz: float) -> void:
	var mi := MeshInstance3D.new(); var p := PlaneMesh.new(); p.size = Vector2(sz, sz); mi.mesh = p; var m := ShaderMaterial.new(); m.shader = load("res://src/shaders/water.gdshader"); bind(m); m.set_shader_parameter("level", y); mi.material_override = m; mi.position = Vector3(at.x, y, at.z); mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; add_child(mi); waters.append(mi)

func _collision() -> void:
	body = StaticBody3D.new(); body.collision_layer = C.L_WORLD; body.collision_mask = 0; var hs := HeightMapShape3D.new(); hs.map_width = d.res; hs.map_depth = d.res; hs.map_data = d.h; var cs := CollisionShape3D.new(); cs.shape = hs; cs.scale = Vector3(d.cell, d.hrange, d.cell); cs.position = Vector3(0, d.hmin, 0); body.add_child(cs); body.set_meta("mat", "terrain"); add_child(body)

func update(cam: Vector3) -> void:
	if rings.is_empty(): return
	for l in LEVELS:
		var s := d.cell * (1 << l); var g := s * 2.0; var o := d.cell * 0.5     # vertices of the finest ring sit exactly on height samples
		rings[l].transform = Transform3D(Basis.from_scale(Vector3(s, 1, s)), Vector3(snappedf(cam.x - o, g) + o, 0, snappedf(cam.z - o, g) + o))
	for w in waters: (w.material_override as ShaderMaterial).set_shader_parameter("t_now", Game.time)
	if not waters.is_empty(): waters[0].position = Vector3(snappedf(cam.x, 100.0), 0, snappedf(cam.z, 100.0))
