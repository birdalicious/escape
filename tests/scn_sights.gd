extends RefCounted
## What every gunner sees, with the eye and through the sight: --ids=a,b (default: everything with a gun)
func run(h: Node) -> void:
	var w: World = h.world; var pc: PlayerController = h.pc; h.enter("west", "rifleman", 0.0, 0.0, 0.0); var ids: Array = (h.a.ids as String).split(",") if h.a.has("ids") else VDB.ids(["wheeled", "tracked", "heli", "static", "plane"])
	for i in 3: w.spawn_vehicle(["tank_east", "truck_transport", "car_hatch"][i], w.ground(Vector3(150 + i * 60, 0, -30 + i * 22)), 0.6, "")
	var part := int(h.a.get("part", "0")); var parts := int(h.a.get("parts", "1")); var n := -1
	for id: String in ids:
		var d := VDB.get_def(id); n += 1; if n % parts != part: continue
		for i in d.seats.size():
			var gun: bool = d.seats[i].turret >= 0 or d.has("pilot_weapons") and i == 0
			if h.a.has("riders"): if gun and i > 0 or i > 1 and i != d.seats.size() - 1 and i != 4: continue
			if not h.a.has("riders") and not gun: continue
			var air: bool = d.kind in ["heli", "plane"]; var s: Soldier = h.s; if s.vehicle: var o: Vehicle = s.vehicle; s.leave_vehicle(true); o.queue_free()
			var v := w.spawn_vehicle(id, w.ground(Vector3(-60, 0, 8)) + Vector3(0, 26.0 if air else 0.05, 0), deg_to_rad(-90.0), ""); if air: v.freeze_mode = RigidBody3D.FREEZE_MODE_KINEMATIC; v.freeze = true
			await h.secs(0.5); v.board(s, i); pc.third_person = false; await h.secs(0.6); await h.snap("%s_%d_eye" % [id, i], 2)
			if h.a.has("riders"): continue
			pc.optic_on = true; await h.secs(0.5); await h.snap("%s_%d_sight" % [id, i], 2); pc.optic_on = false; if h.a.has("tp"): pc.third_person = true; pc.orb = Vector2(0.9, -0.15); pc.free = Vector2(0.9, 0.0); pc.tp_zoom = 0.62; await h.secs(0.7); await h.snap("%s_%d_tp" % [id, i], 2); pc.free = Vector2.ZERO
