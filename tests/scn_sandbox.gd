extends RefCounted
## The real session scene with the sandbox: pictures of the park, the armoury, the range and every menu tab.
func run(h: Node) -> void:
	Game.launch = {"mode": "sandbox", "map": h.a.get("map", "proving_ground"), "hour": float(h.a.get("hour", "10")), "overcast": 0.3}; var ses: Node = load("res://src/world/session.tscn").instantiate(); h.add_child(ses); RenderingServer.render_loop_enabled = false
	while Game.controller == null or Game.controller.s == null: await h.get_tree().process_frame
	h.world = Game.world; h.pc = Game.controller; h.s = h.pc.s; h.mode = Game.mode; await h.secs(2.5); if ses.loading and is_instance_valid(ses.loading): ses.loading.queue_free()
	var pc: PlayerController = h.pc; var want: PackedStringArray = (h.a.get("do", "start,park,arm,tabs") as String).split(",")
	if "start" in want: await h.snap("start")
	if "park" in want: pc.s.look_yaw = 0.0 - 0.6; await h.secs(0.3); await h.snap("park"); pc.s.look_yaw = 0.9; await h.secs(0.3); await h.snap("helis")
	if "arm" in want: pc.s.global_position = Game.world.ground(Vector3(-5, 0, 58)); pc.s.look_yaw = PI / 2; pc.s.look_pitch = -0.25; await h.secs(0.4); await h.snap("armoury"); pc.s.look_yaw = -PI / 2; pc.s.look_pitch = 0.0; pc.s.global_position = Game.world.ground(Vector3(11, 0, 60)); await h.secs(0.5); await h.snap("range")
	if "tabs" in want:
		for t: String in ["Vehicles", "Troops", "Battles", "Gear", "World"]: SandboxMenu.st.tab = t; Game.mode.open_menu(); await h.secs(0.2); await h.snap("tab_" + t.to_lower(), 4); pc.close_screen(); await h.secs(0.1)
	if "squad" in want:
		var m: Sandbox = Game.mode; pc.s.global_position = Game.world.ground(Vector3(16, 0, -6)); pc.s.look_yaw = -0.75; m.add_group("west", "squad", "join", 0.0); await h.secs(3.0); pc.third_person = true; pc.orb = Vector2(pc.s.look_yaw + 0.5, -0.18); await h.secs(1.2); await h.snap("squad"); pc.third_person = false
	if "big" in want: await h.snap("big_start"); pc.s.look_yaw += PI * 0.5; await h.secs(0.4); await h.snap("big_left"); pc.s.look_yaw += PI; await h.secs(0.4); await h.snap("big_right")
