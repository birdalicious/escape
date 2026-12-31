extends RefCounted
## The screens a player opens during a mission, on the big map: --do=inv,map,pause,wheel
func run(h: Node) -> void:
	var w: World = h.world; var pc: PlayerController = h.pc; var sp: Array = w.data.meta.spawn; var s: Soldier = h.enter("west", "rifleman", sp[0], sp[1], 40.0); var want: PackedStringArray = (h.a.get("do", "inv,map,pause,wheel") as String).split(",")
	var c := Crate.create("weapons", w.ground(s.global_position + Vector3(1.4, 0, -1.6)), 0.3, "west"); w.add_child(c); c.fill("weapons", "west"); await h.secs(0.6)
	if "inv" in want: pc.open_inventory(c); await h.secs(0.4); await h.snap("ui_inventory"); pc.close_screen(); await h.secs(0.2)
	if "map" in want: s.inv.add("item_map", 1); pc.open_map(); await h.secs(0.5); await h.snap("ui_map"); if pc.screen is MapScreen: var m := pc.screen as MapScreen; m.at = Vector2(s.global_position.x, s.global_position.z); m.zoom = 1.1; m.queue_redraw(); await h.secs(0.4); await h.snap("ui_map_close")
	pc.close_screen(); await h.secs(0.2)
	if "pause" in want:
		pc.open_screen(PauseMenu.new(pc)); for i in 20: await h.get_tree().process_frame
		await h.snap("ui_pause"); pc.close_screen(); h.get_tree().paused = false
	if "wheel" in want:
		var v := w.spawn_vehicle("mrap_hmg", w.ground(s.global_position + Vector3(-2, 0, -4)), 0.5, "west"); await h.secs(0.8); s.look_yaw = C.yaw_of(v.global_position - s.global_position); s.look_pitch = -0.05; await h.secs(0.4); h.hold("wheel"); pc._ctrl(true); await h.secs(0.6); await h.snap("ui_wheel"); h.hold("wheel", false)
