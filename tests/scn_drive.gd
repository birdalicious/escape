extends RefCounted
## Every kind of vehicle from the inside and outside: --do=car,tank,heli,jet,mortar,howitzer,apc
func seat(h: Node, id: String, i: int, p: Vector3, yaw: float) -> Vehicle:
	var w: World = h.world; var s: Soldier = h.s; if s.vehicle: var o: Vehicle = s.vehicle; s.leave_vehicle(true); o.queue_free()
	s.full_heal(); var up := {"heli": 60.0, "plane": 260.0}.get(VDB.get_def(id).kind, 0.05) as float; var v := w.spawn_vehicle(id, w.ground(p) + Vector3(0, up, 0), deg_to_rad(yaw), ""); if up < 1.0: await h.secs(0.4)
	v.board(s, i); v.set_engine(true); if up < 1.0: await h.secs(1.0)
	return v
func run(h: Node) -> void:
	var w: World = h.world; var pc: PlayerController = h.pc; h.enter("west", "rifleman", 0.0, 0.0, 0.0); var want: PackedStringArray = (h.a.get("do", "car,tank,heli,jet,mortar") as String).split(",")
	for i in 3: w.spawn_vehicle(["tank_east", "truck_transport", "car_hatch"][i], w.ground(Vector3(150 + i * 60, 0, -30 + i * 22)), 0.6, "")
	for k in want:
		var id: String = {"car": "jeep", "tank": "tank_west", "heli": "heli_attack_west", "jet": "jet_cas_west", "mortar": "static_mortar", "howitzer": "static_howitzer", "apc": "apc_wheeled", "hmg": "static_hmg", "lheli": "heli_light", "plane": "plane_light"}.get(k, k); var d := VDB.get_def(id); var air: bool = d.kind in ["heli", "plane"]
		var v := await seat(h, id, 0, Vector3(-60, 0, 8), -90.0); pc.third_person = false; w.set_time(float(h.a.get("hour", "10")))
		if air: Sandbox.launch(v, -PI / 2, 80.0 if v.kind == "plane" else 20.0); await h.secs(0.4); await h.snap(k + "_in")
		else: if v.kind != "static": v.drive.throttle = 0.7; h.hold("move_forward"); await h.secs(3.0); h.hold("move_forward", false)
		await h.snap(k + "_seat1"); pc.third_person = true; await h.secs(0.8); await h.snap(k + "_out"); pc.third_person = false
		for i in range(1, mini(v.def.seats.size(), 4)):
			if v.occupants.size() > i and v.occupants[i] == null and v.turret_of(i): h.s.leave_vehicle(true); await h.secs(0.2); v.board(h.s, i); await h.secs(0.8); await h.snap("%s_seat%d" % [k, i + 1]); Input.action_press("ads"); await h.secs(0.8); await h.snap("%s_seat%d_sight" % [k, i + 1]); Input.action_release("ads"); await h.secs(0.2)
		if v.turret_of(0): Input.action_press("ads"); await h.secs(0.8); await h.snap(k + "_seat1_sight"); Input.action_release("ads"); await h.secs(0.2)
