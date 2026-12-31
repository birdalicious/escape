extends Node
## Plays a scripted scene with the real player controller and takes pictures: --scene=name runs tests/scn_<name>.gd
var world: World; var pc: PlayerController; var s: Soldier; var a := {}; var mode: GameMode
func _ready() -> void:
	for q in OS.get_cmdline_user_args(): var kv := q.trim_prefix("--").split("=", true, 1); a[kv[0]] = kv[1] if kv.size() > 1 else "1"
	Sfx.quiet = true; var sz: PackedStringArray = a.get("size", "1280x720").split("x"); get_window().size = Vector2i(int(sz[0]), int(sz[1])); Game.settings.volumetric_fog = false; Game.apply_settings(); get_viewport().disable_3d = true      # the world is only drawn for pictures: a drawn frame costs a second here
	if a.has("noworld"): await load("res://tests/scn_%s.gd" % a.scene).new().run(self); get_tree().quit(); return
	world = World.new(); world.hour = float(a.get("hour", "10")); add_child(world); RenderingServer.render_loop_enabled = false; await world.load_map(a.get("map", "proving_ground")); mode = GameMode.new(); Game.mode = mode; add_child(mode); mode.begin(world, {}); pc = mode.pc; pc.capture(false); Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if ClassDB.class_exists("AIDirector") or ResourceLoader.exists("res://src/ai/ai_director.gd"): world.ai = load("res://src/ai/ai_director.gd").new(); world.add_child(world.ai)
	await load("res://tests/scn_%s.gd" % a.scene).new().run(self); get_tree().quit()
func enter(faction := "west", role := "rifleman", x := 0.0, z := 0.0, yaw := 0.0) -> Soldier:
	s = mode.enter(faction, role, world.ground(Vector3(x, 0, z)), deg_to_rad(yaw)); return s
func secs(t: float) -> void:
	var e := Game.time + t
	while Game.time < e: await get_tree().process_frame
func snap(n: String, settle := 3) -> void:
	world.veg.flush(pc.cam.global_position); world.structs.flush(pc.cam.global_position); RenderingServer.render_loop_enabled = true; get_viewport().disable_3d = false
	for i in settle: await get_tree().process_frame
	await RenderingServer.frame_post_draw; get_viewport().get_texture().get_image().save_png((a.get("out", "/tmp") as String).path_join(n + ".png")); print("snap ", n, " ", Time.get_ticks_msec()); RenderingServer.render_loop_enabled = false; get_viewport().disable_3d = true
## Names everything that is drawn within a metre of the camera.
func close(n: Node, r := 1.2) -> void:
	if n is GeometryInstance3D and (n as GeometryInstance3D).is_visible_in_tree():
		var g := n as GeometryInstance3D; var b := g.global_transform * g.get_aabb(); var c := pc.cam.global_position; if c.distance_to(c.clamp(b.position, b.end)) < r: print("  near: ", g.get_class(), " ", (g as MeshInstance3D).mesh.resource_path if g is MeshInstance3D and (g as MeshInstance3D).mesh else "", " ", g.name, " in ", g.get_parent().name, " box ", b.size.snappedf(0.01), " layers ", g.layers, " at ", (g.global_position - c).snappedf(0.01))
	for q in n.get_children(): close(q, r)
func hold(act: String, on := true) -> void:
	if on: Input.action_press(act)
	else: Input.action_release(act)
