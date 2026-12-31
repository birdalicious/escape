extends Node
## Renders the little pictures for the menus: --what=weapons|items|gear|vehicles|things|men
var vp := SubViewport.new(); var stage := Node3D.new(); var cam := Camera3D.new(); var a := {}
func _ready() -> void:
	for q in OS.get_cmdline_user_args(): var kv := q.trim_prefix("--").split("=", true, 1); a[kv[0]] = kv[1] if kv.size() > 1 else "1"
	vp.own_world_3d = true; vp.transparent_bg = true; vp.msaa_3d = Viewport.MSAA_4X; vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS; add_child(vp); vp.add_child(stage)
	var sun := DirectionalLight3D.new(); sun.rotation_degrees = Vector3(-46, 32, 0); sun.light_energy = 1.7; sun.light_color = Color(1, 0.96, 0.88); sun.shadow_enabled = true; sun.directional_shadow_max_distance = 60.0; stage.add_child(sun)
	var fill := DirectionalLight3D.new(); fill.rotation_degrees = Vector3(-20, -140, 0); fill.light_energy = 0.7; fill.light_color = Color(0.85, 0.9, 1.0); stage.add_child(fill)
	var we := WorldEnvironment.new(); var e := Environment.new(); e.background_mode = Environment.BG_COLOR; e.background_color = Color(0, 0, 0, 0); e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color(0.80, 0.84, 0.90); e.ambient_light_energy = 0.85; e.tonemap_mode = Environment.TONE_MAPPER_AGX; e.tonemap_exposure = 1.35; we.environment = e; stage.add_child(we)
	cam.fov = 20.0; cam.near = 0.02; cam.far = 400.0; stage.add_child(cam); cam.make_current(); var ids: Array = []
	match a.get("what", "items"):
		"weapons": ids = DB.WEAPONS.keys().filter(func(q: String) -> bool: return DB.WEAPONS[q].has("slot")) + DB.ATTACH.keys()
		"gear": ids = DB.GEAR.keys()
		"vehicles": ids = VDB.ids()
		"things": for k: String in Palette.THINGS: for q: Array in Palette.THINGS[k]: ids.append(q[0])
		"men": for f: String in Loadouts.FACTIONS: for r: String in Loadouts.FACTIONS[f].roles: ids.append(f + "_" + r)
		_: ids = DB.ITEMS.keys() + DB.MAGS.keys()
	if a.get("what", "") == "icon": await _icon(); get_tree().quit(); return
	if a.has("only"): ids = Array((a.only as String).split(","))
	var part: PackedStringArray = (a.get("part", "0/1") as String).split("/"); var done := 0
	for i in ids.size():
		if i % int(part[1]) != int(part[0]): continue
		if a.get("what", "") == "men": await _man(ids[i])
		else: await _shoot(ids[i])
		done += 1
	print("thumbs: ", a.get("what", "items"), " ", done); get_tree().quit()
func _shoot(id: String) -> void:
	var veh: bool = a.get("what", "") == "vehicles"; var thing: bool = a.get("what", "") == "things"; var n: Node3D; var dirv := Vector3(0.62, 0.30, -0.80)
	if veh: var d := VDB.get_def(id); n = DB.model(d.path, d.palette if d.palette != "" else ("west" if d.side == C.Side.WEST else ("guer" if d.side == C.Side.GUER else "east")))
	elif thing: n = DB.model(Palette.model_path(id), "east"); dirv = Vector3(0.62, 0.36, 0.80)
	elif DB.WEAPONS.has(id): n = SoldierRig.build_weapon(Firearm.new(id), "west"); dirv = Vector3(1.0, 0.10, -0.16)
	else: n = DB.model(DB.item_model(id), "west"); if DB.ATTACH.has(id): dirv = Vector3(1.0, 0.22, -0.45)
	if n == null: print("no model ", id); return
	stage.add_child(n); for m in MatLib.find_meshes(n): if String(m.name).begins_with("col_") or String(m.name) in ["lod1", "lod2"]: m.visible = false
	var b := AABB(); var first := true; for m in MatLib.find_meshes(n): if m.is_visible_in_tree(): var x := m.global_transform * m.get_aabb(); b = x if first else b.merge(x); first = false
	vp.size = Vector2i(320, 180) if veh else Vector2i(208, 136) if thing else (Vector2i(256, 128) if DB.WEAPONS.has(id) else Vector2i(128, 128)); var asp := float(vp.size.x) / vp.size.y; dirv = dirv.normalized(); var c := b.get_center(); cam.look_at_from_position(c + dirv * 10.0, c, Vector3.UP); var hw := 0.0; var hh := 0.0
	for i in 8: var q := cam.global_basis.inverse() * (b.get_endpoint(i) - c); hw = maxf(hw, absf(q.x)); hh = maxf(hh, absf(q.y))
	var t := tan(deg_to_rad(cam.fov * 0.5)); var dist := maxf(hh / t, hw / t / asp) * 1.10 + b.size.length() * 0.35; cam.look_at_from_position(c + dirv * dist, c, Vector3.UP); cam.near = maxf(0.01, dist - b.size.length())
	for i in 3: await get_tree().process_frame
	await RenderingServer.frame_post_draw; var im := vp.get_texture().get_image(); im.convert(Image.FORMAT_RGBA8); im.save_png("res://assets/ui/%s/%s.png" % ["vehicles" if veh else "things" if thing else "items", id]); n.free()

## Head, shoulders and gun of one soldier.
func _man(id: String) -> void:
	Game.headless = false; seed(hash(id)); var s := Soldier.new(); Loadouts.equip(s, id.get_slice("_", 0), id.get_slice("_", 1)); stage.add_child(s); s.set_physics_process(false); s.set_process(false); s.look_yaw = PI - 0.42; s.look_pitch = 0.02; s.rig.yaw = PI - 0.42; s.lowered = true
	if s.inv.launcher and s.role in ["at", "atgm", "aa"]: s.select("launcher", true)
	for i in 40: s.rig.blink_t = 2.0; s.alert = 0.0; s.suppression = 0.0; s.rig.gaze_t = 1.0; s.rig.gaze_goal = Vector2(0.10, 0.03); s.rig.pose(0.05, 0)
	vp.size = Vector2i(128, 128); cam.fov = 24.0; cam.near = 0.05; cam.look_at_from_position(Vector3(0.0, 1.45, 3.15), Vector3(0.0, 1.20, 0.0), Vector3.UP)
	for i in 4: s.rig.blink_t = 2.0; s.rig.pose(0.016, 0); await get_tree().process_frame
	await RenderingServer.frame_post_draw; var im := vp.get_texture().get_image(); im.convert(Image.FORMAT_RGBA8); im.save_png("res://assets/ui/men/%s.png" % id); s.free()

## The blob on the desktop icon.
func _icon() -> void:
	Game.headless = false; var s := Soldier.new(); Loadouts.equip(s, a.get("faction", "west"), a.get("role", "leader")); stage.add_child(s); s.set_physics_process(false); s.set_process(false); s.look_yaw = PI - 0.30; s.look_pitch = 0.04; s.rig.yaw = PI - 0.30; s.lowered = true
	for i in 40: s.rig.blink_t = 2.0; s.alert = 0.0; s.suppression = 0.5 if a.has("wide") else 0.0; s.rig.gaze_t = 1.0; s.rig.gaze_goal = Vector2(0.10, 0.03); s.rig.pose(0.05, 0)
	vp.size = Vector2i(1024, 1024); cam.fov = 24.0; cam.look_at_from_position(Vector3(0.0, 1.52, 2.95), Vector3(0.0, 1.34, 0.0), Vector3.UP)
	for i in 4: s.rig.blink_t = 2.0; s.rig.pose(0.016, 0); await get_tree().process_frame
	await RenderingServer.frame_post_draw; var im := vp.get_texture().get_image(); im.convert(Image.FORMAT_RGBA8); im.save_png(a.get("out", "/tmp/icon.png")); print("icon")
