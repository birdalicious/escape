extends Node
## Offscreen photographer. --shots="name|cam x,y,z|look x,y,z|fov;..." (y relative to the ground with a leading ~)
var world: World
func _ready() -> void:
	var a := {}; for s in OS.get_cmdline_user_args(): var kv := s.trim_prefix("--").split("=", true, 1); a[kv[0]] = kv[1] if kv.size() > 1 else "1"
	Sfx.quiet = true; var sz: PackedStringArray = a.get("size", "1280x720").split("x"); get_window().size = Vector2i(int(sz[0]), int(sz[1]))
	for k in ["grass_density", "object_distance", "shadow_quality", "msaa"]: if a.has(k): Game.settings[k] = float(a[k]) if k != "shadow_quality" and k != "msaa" else int(a[k])
	Game.apply_settings(); var t0 := Time.get_ticks_msec(); world = World.new(); world.hour = float(a.get("hour", "10")); world.overcast = float(a.get("overcast", "0.3")); add_child(world); await world.load_map(a.get("map", "proving_ground")); print("map loaded in %.1f s" % ((Time.get_ticks_msec() - t0) / 1000.0))
	var cam := Camera3D.new(); cam.far = 14000.0; cam.near = 0.05; add_child(cam); cam.current = true
	if a.has("script"): await load("res://tests/%s.gd" % a.script).new().stage(self, a)
	for u: String in (a.get("spawn", "") as String).split(";", false):
		var f := u.split(":"); var p := f[2].split(","); var s := world.spawn_soldier(f[0], f[1], world.ground(Vector3(float(p[0]), 0, float(p[1]))), deg_to_rad(float(p[2]) if p.size() > 2 else 0.0))
		if p.size() > 3: s.stance = int(p[3]) as Soldier.Stance
		if p.size() > 4: s.aiming = p[4] == "1"
	for sh: String in (a.get("shots", "") as String).split(";", false):
		var f := sh.split("|"); cam.position = _v(f[1]); cam.look_at(_v(f[2]), Vector3.UP); cam.fov = float(f[3]) if f.size() > 3 else 65.0; cam.reset_physics_interpolation()
		world.cam_pos = cam.position; world.veg.flush(cam.position); world.structs.flush(cam.position)
		for i in int(a.get("frames", "8")): await get_tree().process_frame
		await RenderingServer.frame_post_draw
		var im := get_viewport().get_texture().get_image(); im.save_png((a.get("out", "/tmp") as String).path_join(f[0] + ".png")); print("shot ", f[0], "  draws ", RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME), " tris ", RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME), _cost())
	get_tree().quit()
## What the picture asks of a graphics card: the view itself, the shadow maps, and memory.
func _cost() -> String:
	var v := get_viewport().get_viewport_rid(); var t := ""
	for k: Array in [["view", RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE], ["shadows", RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW]]:
		t += "  %s: %d calls %.2f M tris %d objects" % [k[0], RenderingServer.viewport_get_render_info(v, k[1], RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME), RenderingServer.viewport_get_render_info(v, k[1], RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME) / 1e6, RenderingServer.viewport_get_render_info(v, k[1], RenderingServer.VIEWPORT_RENDER_INFO_OBJECTS_IN_FRAME)]
	return t + "  memory: %.0f MB (textures %.0f, buffers %.0f)" % [RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1048576.0, RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED) / 1048576.0, RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_BUFFER_MEM_USED) / 1048576.0]
func _v(s: String) -> Vector3:
	var p := s.split(","); if p[1].begins_with("~"): var x := float(p[0]); var z := float(p[2]); return Vector3(x, maxf(world.height_at(x, z), 0.0) + float(p[1].substr(1)), z)
	return Vector3(float(p[0]), float(p[1]), float(p[2]))
