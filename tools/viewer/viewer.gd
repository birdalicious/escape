extends SceneTree
## Renders GLB models with the real game materials to a PNG contact sheet.
##   tools/preview.sh out.png [--palette=west] [--views=0,1,2,3] [--blob] [--hide=a,b] [--zoom=1.0] [--spin=node:deg:axis] a.glb [b.glb ...]
## One model  -> four views. Several models -> grid, one 3/4 view each. --blob dresses a blob in the models (for gear).
const Mat := preload("res://src/core/mat_lib.gd")
var files: PackedStringArray = []
var opt := {"palette": "west", "views": "", "hide": "", "zoom": "1.0", "size": "", "spin": ""}
var out := "preview.png"
var use_blob := false
var stage: Node3D; var cam: Camera3D; var label: Label; var vp: SubViewport
var jobs: Array = []; var ji := 0; var wait := 0; var sheet: Image; var cell := Vector2i(800, 450); var cols := 2
const ANG := [Vector2(-38, 18), Vector2(142, 24), Vector2(-90, 4), Vector2(0, 5), Vector2(-20, 72), Vector2(180, 5), Vector2(-30, -22)]

func _init() -> void:
	var a := OS.get_cmdline_user_args()
	for s in a:
		if s == "--blob": use_blob = true
		elif s.begins_with("--") and s.contains("="): opt[s.get_slice("=", 0).substr(2)] = s.get_slice("=", 1)
		elif s.ends_with(".png"): out = s
		else: files.append(s)
	vp = SubViewport.new(); vp.own_world_3d = true; vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS; vp.msaa_3d = Viewport.MSAA_4X; root.add_child(vp)
	stage = Node3D.new(); vp.add_child(stage)
	var fill := DirectionalLight3D.new(); fill.rotation_degrees = Vector3(-25, -140, 0); fill.light_energy = 0.45; fill.light_color = Color(0.85, 0.9, 1.0); fill.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY; stage.add_child(fill)
	var sun := DirectionalLight3D.new(); sun.rotation_degrees = Vector3(-46, 32, 0); sun.light_energy = 1.35; sun.shadow_enabled = true; sun.light_color = Color(1, 0.96, 0.88); sun.directional_shadow_max_distance = 80.0; stage.add_child(sun)
	var we := WorldEnvironment.new(); var e := Environment.new(); var sky := Sky.new(); var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.55, 0.62, 0.70); sm.sky_horizon_color = Color(0.72, 0.77, 0.80); sm.ground_bottom_color = Color(0.24, 0.23, 0.2); sm.ground_horizon_color = Color(0.6, 0.62, 0.6); sky.sky_material = sm; sky.radiance_size = Sky.RADIANCE_SIZE_64
	e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.56, 0.60, 0.62); e.sky = sky; e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; e.reflected_light_source = Environment.REFLECTION_SOURCE_SKY; e.ambient_light_energy = 1.25; e.tonemap_mode = Environment.TONE_MAPPER_ACES; e.ssao_enabled = true; e.ssao_radius = 0.6; we.environment = e; stage.add_child(we)
	cam = Camera3D.new(); cam.fov = 28.0; cam.near = 0.02; cam.far = 900.0; stage.add_child(cam); cam.make_current()
	var cl := CanvasLayer.new(); vp.add_child(cl); label = Label.new(); label.position = Vector2(8, 4); label.add_theme_font_size_override("font_size", 17); label.add_theme_color_override("font_color", Color.BLACK); cl.add_child(label)
	if files.size() == 1 or use_blob:
		var vs: PackedStringArray = (opt.views if opt.views != "" else "0,1,2,3").split(",")
		for v in vs: jobs.append([files, int(v)])
		cols = 2 if vs.size() > 1 else 1; cell = Vector2i(800, 450) if vs.size() > 1 else Vector2i(1280, 720)
	else:
		for f in files: jobs.append([PackedStringArray([f]), int(opt.views) if opt.views != "" else 0])
		cols = int(ceil(sqrt(files.size()))); var cw := clampi(1800 / cols, 300, 800); cell = Vector2i(cw, int(cw * 0.62))
	var rows := int(ceil(jobs.size() / float(cols)))
	sheet = Image.create(cell.x * cols, cell.y * rows, false, Image.FORMAT_RGB8); vp.size = cell

var cur: Node3D; var cur_files: PackedStringArray
func _load(fs: PackedStringArray) -> void:
	if cur: cur.free()
	cur = Node3D.new(); stage.add_child(cur); cur_files = fs; var tris := 0
	if use_blob:
		for p in ["blob_body", "blob_eye:-1", "blob_eye:1", "blob_mouth"]: _add_blob(p)
	for f in fs:
		var n := load_glb(f)
		if n == null: continue
		if not use_blob or f.contains("/characters/") == false: Mat.apply(n, opt.palette)
		cur.add_child(n)
		if opt.spin != "":
			for sp: String in opt.spin.split(","):
				var q := n.find_child(sp.get_slice(":", 0), true, false) as Node3D
				if q: q.rotate_object_local({"x": Vector3.RIGHT, "y": Vector3.UP, "z": Vector3.BACK}[sp.get_slice(":", 2)], deg_to_rad(float(sp.get_slice(":", 1))))
		for h in opt.hide.split(",", false):
			var x := n.find_child(h, true, false); if x: x.visible = false
		for m in Mat.find_meshes(n):
			if str(m.name).begins_with("col_"): m.visible = false; continue
			for i in m.mesh.get_surface_count(): tris += m.mesh.surface_get_array_index_len(i) / 3
	var b := bounds(cur); label.text = "%s   %.2f x %.2f x %.2f m (WxHxL)  %d tris" % [fs[0].get_file() if fs.size() == 1 else "%d models" % fs.size(), b.size.x, b.size.y, b.size.z, tris]
	print(label.text)

func _add_blob(p: String) -> void:
	var n := load_glb("res://assets/models/characters/%s.glb" % p.get_slice(":", 0)); Mat.apply(n, opt.palette); cur.add_child(n)
	if p.begins_with("blob_eye"): n.position = Vector3(0.114 * int(p.get_slice(":", 1)), 1.495, -0.222); n.scale = Vector3.ONE * 0.114
	if p == "blob_mouth": n.position = Vector3(0, 1.29, -0.268)

static func load_glb(path: String) -> Node3D:
	var d := GLTFDocument.new(); var s := GLTFState.new()
	if d.append_from_file(ProjectSettings.globalize_path(path), s) != OK: printerr("cannot load ", path); return null
	return d.generate_scene(s) as Node3D

func bounds(n: Node3D) -> AABB:
	var r := AABB(); var first := true
	for m in Mat.find_meshes(n):
		if not m.is_visible_in_tree(): continue
		var b := m.global_transform * m.get_aabb()
		if first: r = b; first = false
		else: r = r.merge(b)
	return r

func _process(_d: float) -> bool:
	if wait == 0:
		if ji >= jobs.size():
			sheet.save_png(out if out.is_absolute_path() else ProjectSettings.globalize_path("res://").path_join(out)); print("saved ", out); return true
		if cur == null or cur_files != jobs[ji][0]: _load(jobs[ji][0])
		var b := bounds(cur); var v: Vector2 = ANG[jobs[ji][1]]; var c := b.get_center(); var dir := Basis(Vector3.UP, deg_to_rad(-v.x)) * (Basis(Vector3.RIGHT, deg_to_rad(-v.y)) * Vector3.FORWARD) # camera sits in front of the model (-Z)
		dir = Vector3(dir.x, absf(dir.y) if v.y >= 0 else -absf(dir.y), dir.z)
		cam.look_at_from_position(c + dir * 50.0, c, Vector3.UP if absf(v.y) < 80 else Vector3.FORWARD); var inv := cam.global_transform.affine_inverse(); var ext := Vector3.ZERO
		for i in 8: var p := inv * b.get_endpoint(i); ext = ext.max(Vector3(absf(p.x), absf(p.y), p.z + 50.0))
		var asp := float(cell.x) / cell.y; var t := tan(deg_to_rad(cam.fov * 0.5)); var dist := maxf(ext.y / t, ext.x / (t * asp)) * 1.05 + ext.z
		cam.look_at_from_position(c + dir * dist / float(opt.zoom), c); cam.near = maxf(dist * 0.01, 0.005); wait = 1; return false
	wait += 1
	if wait < 5: return false
	var img := vp.get_texture().get_image(); img.convert(Image.FORMAT_RGB8); sheet.blit_rect(img, Rect2i(Vector2i.ZERO, cell), Vector2i((ji % cols) * cell.x, (ji / cols) * cell.y)); wait = 0; ji += 1
	return false
