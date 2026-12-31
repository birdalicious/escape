extends RefCounted
## Pictures of the Zeus screen. --mode=escape for the escape, else the sandbox; --map=...

func run(h: Node) -> void:
	Game.launch = {"mode": h.a.get("mode", "sandbox"), "map": h.a.get("map", "proving_ground"), "hour": float(h.a.get("hour", 10.0))}; var ses: Node = load("res://src/world/session.tscn").instantiate(); h.add_child(ses); RenderingServer.render_loop_enabled = false
	while Game.mode == null or not is_instance_valid(Game.controller) or Game.controller.s == null or Game.mode.maker == null: await h.get_tree().process_frame
	h.world = Game.world; h.pc = Game.controller; h.s = h.pc.s; await h.secs(3.0); if ses.loading and is_instance_valid(ses.loading): ses.loading.queue_free()
	var pc := Game.controller; var w := Game.world; var mk: Maker = Game.mode.maker; pc.press("zeus"); await h.secs(0.5); var z := pc.screen as Zeus; var c := mk.flat(pc.s.global_position + Vector3(50, 0, -30)); z.look = true
	var tank := mk.put_vehicle("tank_west", mk.flat(c + Vector3(14, 0, 4)), 2.4, {"crew": "west", "first": "stay"}); var g := mk.put_group("west", "squad", c, 2.4, "guard"); mk.put_group("east", "fireteam", mk.flat(c + Vector3(60, 0, 50)), 0.0, "patrol"); mk.put_vehicle("heli_transport_east", c + Vector3(70, 0, -20), 1.0, {"crew": "east", "first": "guard", "air": 40.0}); mk.put_vehicle("jeep_hmg", mk.flat(c + Vector3(-16, 0, 8)), 1.0, {"pal": "west"})
	for i in 4: mk.put_thing("sandbag_wall", w.ground(c + Vector3(-8 + i * 3.1, 0, -9)), 0.0)
	await h.secs(1.5); z.yaw = C.yaw_of(Vector3(0.4, 0, 1)); z.pitch = -0.5; z.fly_to(c, 42.0); await h.secs(1.2); z.select(z.nodes_of(g)); z.create.show_tab("Groups"); await h.secs(0.5); await h.snap("groups")
	z.create.show_tab("Vehicles"); z.select([tank]); z.info.open = true; z.info.refresh(); await h.secs(0.4); await h.snap("vehicles")
	z.create.show_tab("Things"); z.hand({"k": "thing", "id": "bunker_small", "n": "Small bunker", "fac": "west", "key": "thing:bunker_small"}); z.look = false; z._mouse = z.scr(c + Vector3(4, 0, 16)); z.look = true; await h.secs(0.4); z._p = w.ground(c + Vector3(4, 0, 16)); await h.snap("things"); z.hand({})
	z.create.show_tab("Fire"); z.show_keys(); await h.secs(0.4); await h.snap("keys"); z.show_keys(); z.create.show_tab("Events"); z.select([]); await h.secs(0.4); await h.snap("events"); z.create.show_tab("Men"); z.open_map(); await h.secs(0.6); await h.snap("map"); z.open_map(); await h.secs(0.2)
