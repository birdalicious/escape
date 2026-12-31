extends RefCounted
## Pictures of the escape: --do=cell,yard,alarm,road,map,site,lift,end  [--prison=prison_0] [--hour=]
func run(h: Node) -> void:
	Game.settings.difficulty = 1; Game.launch = {"mode": "escape", "map": "gloopnarus", "prison": h.a.get("prison", "prison_0"), "friends": 2, "hour": float(h.a.get("hour", "10")), "overcast": float(h.a.get("overcast", "0.3")), "seed": int(h.a.get("seed", "7"))}
	var ses: Node = load("res://src/world/session.tscn").instantiate(); h.add_child(ses); RenderingServer.render_loop_enabled = false
	while Game.controller == null or Game.controller.s == null or not Game.mode is EscapeMode or (Game.mode as EscapeMode).road == null: await h.get_tree().process_frame
	h.world = Game.world; h.pc = Game.controller; h.s = h.pc.s; h.mode = Game.mode; print("world ready ", Time.get_ticks_msec()); if h.a.has("prof"): for i in 40: await h.get_tree().process_frame; print("frame ", i, " ", Time.get_ticks_msec(), " process ", snappedf(Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0, 0.1), " physics ", snappedf(Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0, 0.1), " drawn ", Engine.get_frames_drawn(), " loop ", RenderingServer.render_loop_enabled)
	await h.secs(2.5); print("settled ", Time.get_ticks_msec()); if ses.loading and is_instance_valid(ses.loading): ses.loading.queue_free()
	var m := Game.mode as EscapeMode; var pc: PlayerController = h.pc; var s: Soldier = pc.s; var w: World = h.world; var want: PackedStringArray = (h.a.get("do", "cell,yard,alarm,road,map,site,lift,end") as String).split(","); var x: Transform3D = w.structs.items[m.block].x
	var put := func(p: Vector3, yaw: float, pitch := 0.0) -> void: s.global_position = p; s.velocity = Vector3.ZERO; s.look_yaw = yaw; s.look_pitch = pitch; s.reset_physics_interpolation()
	if "cell" in want:
		await h.snap("cell"); for a in 3: s.look_yaw += TAU / 4.0; await h.secs(0.25); await h.snap("cell_%d" % (a + 1))
		var c := x * Vector3(0, 0.12, -5.5); put.call(c, C.yaw_of(x.basis * Vector3(0, 0, 1))); s.captive = true; await h.secs(0.3); await h.snap("corridor")
	if "yard" in want:
		for a in 4: var p := w.ground(m.home.p + C.dir_from(a * TAU / 4.0 + 0.5, 0.0) * 24.0); put.call(p, C.yaw_of(m.home.p - p)); s.captive = true; await h.secs(0.3); await h.snap("yard_%d" % a)
	if "out" in want:
		for a in 4: var p := w.ground(m.home.p + C.dir_from(a * TAU / 4.0 + 0.8, 0.0) * 95.0); put.call(p, C.yaw_of(m.home.p - p)); s.captive = true; await h.secs(0.3); await h.snap("out_%d" % a)
	if "lamp" in want:
		var lv: Vehicle = null; for e in m.home.guns: if e.id == "static_searchlight": lv = e.v
		print("lamp ", lv, " on ", lv.lights if lv else false, " crew ", lv.crew_count() if lv else 0, " beams ", w.beams.size())
		for a in 3: var p := w.ground(m.home.p + C.dir_from(a * TAU / 3.0 + 0.8, 0.0) * 80.0) + Vector3(0, 0, 0); put.call(p, C.yaw_of(lv.global_position - p)); s.captive = true; await h.secs(4.0); await h.snap("lamp_%d" % a)
		var q := w.ground(lv.global_position + Vector3(6, 0, 7)); put.call(q, C.yaw_of(lv.global_position - q)); await h.secs(1.0); await h.snap("lamp_near")
	if "alarm" in want: m._alarm(s.global_position, null); await h.secs(0.7); await h.snap("alarm"); await h.secs(3.0); await h.snap("alarm_later")
	Game.cheats.god = true; m._got_out()
	if "road" in want: var c := m.road.center; var p := w.room(c + Vector3(9, 0, 7)); put.call(p, C.yaw_of(c - p)); await h.secs(0.6); await h.snap("road")
	if "map" in want:
		put.call(w.ground(m.home.p + Vector3(0, 0, -170)), 0.4); s.inv.add("item_map"); await h.secs(1.0); await h.snap("got_map"); s.inv.add("item_documents"); await h.secs(0.6); pc.open_map(); await h.secs(0.4); await h.snap("map"); pc.close_screen()
	if "site" in want:
		var c: Garrisons.Site = m.gr.of(["comms"])[3]; put.call(w.ground(c.p + Vector3(60, 0, 20)), C.yaw_of(Vector3(-60, 0, -20))); m.gr.flush(s.global_position); await h.secs(0.8); await h.snap("comms"); var t: Terminal = m.desks[c.id]; var b := w.structs.building_at(t.global_position); var q := (w.structs.marks(b, "pos")[1].origin as Vector3) + Vector3(0, 0.05, 0); put.call(q, C.yaw_of(t.global_position - q), -0.25); await h.secs(0.4); await h.snap("desk"); h.hold("wheel"); pc._ctrl(true); await h.secs(0.6); await h.snap("desk_wheel"); h.hold("wheel", false); pc._ctrl(false)
	if "lift" in want:
		var c: Garrisons.Site = m.gr.of(["comms"])[3]; m.call_help(c); put.call(w.ground(m.lz.p + Vector3(24, 0, 16)), C.yaw_of(Vector3(-24, 0, -16))); await h.secs(1.5); var t := 0.0
		while m.stage == "wait" and t < 150.0:
			await h.secs(1.0); t += 1.0; if m.lift: s.look_yaw = C.yaw_of(m.lift.global_position - s.global_position); s.look_pitch = clampf(asin((m.lift.global_position - s.eye_pos()).normalized().y), -0.2, 0.9)
			if m.lift and absf(C.flat(m.lift.global_position - (m.lz.p as Vector3)).length() - 120.0) < 14.0 and "lift" in want: await h.snap("lift_near"); want.remove_at(want.find("lift"))
		await h.secs(1.5); await h.snap("lift_down")
	if "end" in want:
		for won: bool in [true, false]:
			m.over = false; m.st.merge({"kills": 23, "mate_kills": 9, "bonks": 5, "sites": 3, "foot": 7421.0, "ride": 12630.0, "wrecks": 4, "freed": 3, "shells": 4}, true); m.st["rides"] = {"tank_east": 1}; m._finish(won); for i in 260: await h.get_tree().process_frame
			print("finished ", Time.get_ticks_msec(), " ", pc.screen)
			await h.snap("end_won" if won else "end_lost", 5); pc.close_screen(); h.get_tree().paused = false
