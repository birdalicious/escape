extends BaseTest
## Electric light: burns at night, shows people to the guards, and can be shot out.
func run() -> void:
	await load_world("proving_ground"); Game.settings.difficulty = 1; world.set_time(10.0); var l := world.lamps
	var c := world.ground(Vector3(-150, 0, 150)); var id := world.structs.place("lamp_post", Transform3D(Basis(), c)); var pid := world.structs.place("prison_block", Transform3D(Basis(), world.ground(c + Vector3(20, 0, 130)))); await secs(0.5)
	var li: int = l.of_item[id][0]; var under := world.ground(c + Vector3(0, 0, -3.5)) + Vector3(0, 1.0, 0); var room: int = l.of_item[pid][0]
	check(not l.is_on(li) and l.light_at(under) == 0.0, "street lamps are off by day"); check(l.kind[room] == Lamps.ROOM and l.is_on(room), "prison corridors are always lit")
	world.set_time(23.5); await secs(0.6); var under_v := l.light_at(under); check(l.is_on(li) and under_v > 0.25, "and burn at night", "light %.2f under it" % under_v); check(l.light_at(c + Vector3(25, 1, 25)) == 0.0, "but not everywhere")
	var hid := world.structs.place("wall_concrete", Transform3D(Basis(), world.ground(c + Vector3(0, 0, -5.0)))); await ticks(3); l._memo.clear(); check(l.light_at(world.ground(c + Vector3(0, 0, -7.4)) + Vector3(0, 0.5, 0)) < l.light_at(under), "a wall throws a shadow"); world.structs.demolish(hid)
	world.ai = AIDirector.new(); world.add_child(world.ai); var lit_t := await _spot(under); var dark_t := await _spot(world.ground(c + Vector3(0, 0, -40)) + Vector3(0, 1.0, 0)); check(lit_t > 0.0 and (dark_t < 0.0 or dark_t > lit_t * 2.5), "guards see you much sooner in the light", "%.1f s in it, %s in the dark" % [lit_t, "%.1f s" % dark_t if dark_t > 0.0 else "not within 25 s"])
	var me := soldier("west", "rifleman", c + Vector3(12, 0, 6)); me.is_human = true; Game.player = me; await secs(0.3); var eye := me.eye_pos(); var fire := func(at: Vector3) -> void: Ballistics.fire({"ammo": "556", "pos": eye, "dir": (at - eye).normalized(), "v": 900.0, "by": me})
	fire.call(l.pos[li] + Vector3(0, 1.4, 0)); await secs(0.4); check(not l.broken.has(li), "a miss leaves the lamp alone"); fire.call(l.pos[li]); await secs(0.4); check(l.broken.has(li) and l.light_at(under) == 0.0, "a bullet puts it out")
	var id2 := world.structs.place("lamp_post", Transform3D(Basis(), world.ground(c + Vector3(-40, 0, 0)))); var l2: int = l.of_item[id2][0]; await ticks(3); check(l.is_on(l2), "another one burns"); Ballistics.explode(l.pos[l2] + Vector3(1.0, -1.0, 0), "he_155", null); await ticks(3); check(l.broken.has(l2), "a shell puts that one out")
	var id3 := world.structs.place("lamp_post", Transform3D(Basis(), world.ground(c + Vector3(-70, 0, 0)))); world.structs.demolish(id3); check(l.broken.has(l.of_item[id3][0]), "a knocked over lamp is dark"); Game.player = null; await _cost()

## Seconds until a guard 45 m away has noticed a man standing here, -1 = never.
func _spot(p: Vector3) -> float:
	var o := world.spawn_soldier("west", "rifleman", world.ground(p), 0.0); o.select("", true); var gp := Vector3.ZERO; for k in 16: gp = world.ground(p + Vector3(45, 0, 0).rotated(Vector3.UP, k * 0.39)); if world.sees(gp + Vector3(0, 1.5, 0), o.global_position + Vector3(0, 1.4, 0)) and world.sees(gp + Vector3(0, 1.4, 0), o.global_position + Vector3(0, 0.8, 0)): break
	var g: AIGroup = world.ai.spawn_group("east", ["rifleman"], gp, C.yaw_of(p - gp), {"k": "guard", "p": gp}); await ticks(2); var s: Soldier = g.members[0]; s.inv.nvg = false; s.nvg_on = false; s.look_yaw = C.yaw_of(p - s.global_position)
	var t := await until(func() -> bool: s.global_position = gp; s.look_yaw = C.yaw_of(p - gp); return g.contacts.has(o.get_instance_id()) and g.contacts[o.get_instance_id()].known(), 25.0)
	if args.has("v"): print("  spot ", p.round(), " guard ", s.global_position.round(), " at first ", gp.round(), " sees ", world.sees(s.eye_pos(), o.eye_pos()), " lit ", world.lit(o.center()), " dark ", g.d.dark, " clarity ", world.clarity(s.eye_pos(), o.center()), " state ", g.state, " contact ", g.contacts.get(o.get_instance_id()).aware if g.contacts.has(o.get_instance_id()) else -1.0, " alive ", not s.dead)
	for q in g.members.duplicate(): (q as Soldier).queue_free()
	o.queue_free(); await secs(0.4); return t

func _cost() -> void:
	var w2 := World.new(); remove_child(world); w2.hour = 22.5; add_child(w2); Game.world = w2; await w2.load_map("gloopnarus"); var l := w2.lamps; check(l.pos.size() > 9000, "the island is wired up", "%d lamps" % l.pos.size())
	Game.headless = false; l.glow = l._sheet(); l.near = l._sheet(); l.near.multimesh.instance_count = 260; for i in 26: l.free_o.append(l._dim(OmniLight3D.new())); if i < 15: l.free_s.append(l._dim(SpotLight3D.new()))
	Game.headless = true; var t0 := Time.get_ticks_usec(); for i in 40: l._pick(Vector3(4640 + i * 4, 8, -600)); 
	var us := (Time.get_ticks_usec() - t0) / 40.0; check(us < 4000.0, "choosing the lights near the camera is quick, even in the city", "%.2f ms, four times a second" % (us / 1000.0)); check(l.used.size() >= 30, "and they are all in use", str(l.used.size()))
