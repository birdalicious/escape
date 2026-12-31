extends RefCounted
## The flight instruments when all is well and when it is not: --do=cruise,engine,flare,pull,tail,hurt,stall,chute [--id=heli_transport_west]
func run(h: Node) -> void:
	var w: World = h.world; var pc: PlayerController = h.pc; h.enter("west", "pilot", 0.0, 0.0, 0.0); Game.cheats.god = true; var want: PackedStringArray = (h.a.get("do", "cruise,engine,flare,pull,tail,hurt,stall,chute") as String).split(","); w.set_time(float(h.a.get("hour", "10")))
	for k in want:
		var s: Soldier = h.s; if s.vehicle: var o: Vehicle = s.vehicle; s.leave_vehicle(true); o.queue_free()
		var id: String = "jet_cas_west" if k == "stall" else h.a.get("id", "heli_transport_west"); var high: float = {"flare": 27.0, "pull": 9.0, "stall": 400.0, "chute": 120.0}.get(k, 70.0); var v := w.spawn_vehicle(id, w.ground(Vector3(-160, 0, 8)) + Vector3(0, high, 0), -PI / 2, ""); v.board(s, 0); pc.third_person = k in ["tail", "chute"]
		Sandbox.launch(v, -PI / 2, {"pull": 5.0, "stall": 66.0, "tail": 1.0}.get(k, 45.0)); var d: DriveAir = v.drive; d.hover = false; v.board(s, 0); await h.secs(0.1)
		match k:
			"engine", "flare", "pull": v.comp.engine = 0.0; v.set_engine(false); v.linear_velocity.y = -9.0; Input.action_press("v_down")
			"tail": v.comp.tail = 0.0
			"hurt": v.hull = 0.5; v.comp.engine = 0.6; v.comp.tail = 0.2; v.comp.rotor = 0.7; v.fuel = 0.1
			"stall": d.throttle = 0.0; Input.action_press("move_back")
			"chute": s.leave_vehicle(true); s.global_position = v.global_position + Vector3(0, -4, 12); s.velocity = Vector3(20, -12, 0); s.reset_physics_interpolation()
		await h.secs({"cruise": 1.5, "tail": 2.2, "stall": 3.4, "engine": 1.0, "chute": 0.5}.get(k, 0.35)); await h.snap(k); for a: String in ["v_down", "move_back"]: Input.action_release(a)
		if k == "chute": await h.secs(0.6); pc.press("jump"); await h.secs(1.6); await h.snap("chute_open"); s.vehicle = null
		if is_instance_valid(v): v.queue_free()
