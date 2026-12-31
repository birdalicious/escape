extends BaseTest
## The Zeus screen in a real sandbox session: opens on Y, puts down one of everything, carries, copies, orders, breaks, undoes.

var z: Zeus; var pc: PlayerController; var mk: Maker; var w: World

func run() -> void:
	var mode: String = args.get("mode", "sandbox"); Game.launch = {"mode": mode, "map": args.get("map", "proving_ground"), "hour": 10.0}
	var ses: Node = load("res://src/world/session.tscn").instantiate(); await get_tree().process_frame; get_tree().root.add_child(ses)
	await until(func() -> bool: return Game.mode != null and is_instance_valid(Game.controller) and Game.controller.s != null and Game.mode.maker != null, 60.0); await secs(1.0)
	pc = Game.controller; w = Game.world; mk = Game.mode.maker; check(pc.s != null, "%s session is running" % mode)
	pc.press("zeus"); await ticks(3); z = pc.screen as Zeus; check(z != null, "Y opens Zeus"); if z == null: return
	check(Game.away and get_viewport().get_camera_3d() == z.cam, "the eye leaves the body, which is safe")
	var c := mk.flat(pc.s.global_position + Vector3(60, 0, 40)) if mode == "sandbox" and w.data.size < 3000.0 else _quiet(); print("  place: ", c, ", ", w.nearest_place(c)); z.fly_to(c, 60.0); await secs(1.0); check(z.cam.global_position.distance_to(c) < 75.0, "flies to a place", "%.0f m" % z.cam.global_position.distance_to(c))
	for t: Array in ZeusCreate.TABS: z.create.show_tab(t[0]); await ticks(1); check(not z.create.cards.is_empty(), "tab %s has cards" % t[0], "%d" % z.create.cards.size())
	await _everything(c); await _hands(c); await _orders(c); await _breaking(c); await _closing()

## A flat meadow on the big map, far from everybody.
func _quiet() -> Vector3:
	var best := pc.s.global_position; var top := -INF; seed(5)
	for i in 6000:
		var p := w.ground(pc.s.global_position + Vector3(randf_range(-4000, 4000), 0, randf_range(-4000, 4000))); if p.y < 4.0 or maxf(absf(p.x), absf(p.z)) > w.data.half - 900.0 or w.data.normal(p.x, p.z, 30.0).y < 0.992: continue
		var far := 1500.0; for l: Dictionary in w.locations: far = minf(far, Vector2(l.x - p.x, l.z - p.z).length())
		if far < 700.0: continue
		var v := far * 0.01; for q: Vector3 in [Vector3.ZERO, Vector3(70, 0, 0), Vector3(-60, 0, 0), Vector3(85, 0, 10), Vector3(0, 0, -25), Vector3(-20, 0, -25), Vector3(12, 0, 12), Vector3(-25, 0, 10), Vector3(30, 0, 0)]: if mk.spot(w.ground(p + q), 3.5, [], 2.0) != Vector3.INF: v += 10.0
		if v > top: top = v; best = p
	randomize(); return best

## Puts down every single card of every tab and takes it away again.
func _everything(c: Vector3) -> void:
	w.ai.frozen = true; var n := 0; var bad := PackedStringArray()
	for fac: String in ["west", "east", "guer", "guard", "civ"]:
		for tab: String in ["Groups", "Men", "Vehicles"]:
			if tab == "Vehicles" and fac != "west" or tab == "Groups" and fac == "civ": continue
			Zeus.st.fac = fac; Zeus.st.find = "" if tab != "Vehicles" else " "; z.create.show_tab(tab)
			if tab == "Vehicles": Zeus.st.find = "e"; z.create.fill()
			for k: String in z.create.cards.keys():
				z.hand({}); z.hand(z.create.cards[k][1].call()); var out := z.put(c, 0.5); n += 1; if out.is_empty(): bad.append(fac + " " + k)
				await ticks(1); z.undo(); await ticks(1)
				if n % 25 == 0: await ticks(5)
	check(bad.is_empty(), "every group, man and vehicle can be put down and taken back", "%d cards%s" % [n, "" if bad.is_empty() else ", not: " + ", ".join(bad)])
	n = 0; bad.clear(); Zeus.st.find = ""; Zeus.st.fac = "west"
	for kind: String in ZeusCreate.KINDS:
		Zeus.st.thing = kind; z.create.show_tab("Things")
		for k: String in z.create.cards.keys():
			z.hand({}); z.hand(z.create.cards[k][1].call()); var out := z.put(c, 0.5); n += 1; if out.is_empty() or not is_instance_valid(out[0]): bad.append(k)
			await ticks(1); z.undo()
	check(bad.is_empty(), "every crate, mine, target and building too", "%d cards%s" % [n, "" if bad.is_empty() else ", not: " + ", ".join(bad)]); await ticks(5)
	n = 0; z.create.show_tab("Fire"); for k: String in z.create.cards.keys(): z.hand({}); z.hand(z.create.cards[k][1].call()); z.put(c + Vector3(0, 0, 40), 0.0); n += 1; await ticks(4)
	check(n > 25, "fire and explosions", "%d kinds" % n); mk.showers.clear(); z.undo(); z.undo(); z.hand({}); w.ai.frozen = false; await secs(1.0); mk.clean_up(true); await ticks(5)

## Selecting, carrying, turning, copying.
func _hands(c: Vector3) -> void:
	Zeus.st.first = "stay"; z.hand({"k": "group", "id": "fireteam", "fac": "west", "side": 0, "n": "Fire team", "key": "x"}); var men := z.put(c, 0.0); z.hand({}); await ticks(5)
	check(z.sel.size() == 4, "what was put down is selected", "%d" % z.sel.size()); var p0: Vector3 = men[0].global_position; z._p = c + Vector3(30, 0, 0); z.shift(Vector3(30, 0, 0)); await ticks(10)
	check(absf(men[0].global_position.x - p0.x - 30.0) < 3.0, "carried 30 m away", "%.1f m" % (men[0].global_position.x - p0.x)); await secs(3.0); check(C.flat(men[0].global_position - p0).length() > 25.0, "and they stay there", "%.1f m" % C.flat(men[0].global_position - p0).length())
	z.shift(Vector3.ZERO, men[0].global_position + Vector3(100, 0, 0)); await secs(1.5); check(absf(angle_difference(men[1].brain.home_yaw, C.yaw_of(Vector3(1, 0, 0)))) < 0.1, "turned towards the cursor", "%.2f instead of %.2f" % [men[1].brain.home_yaw, C.yaw_of(Vector3(1, 0, 0))])
	z.undo(); z.undo(); await ticks(3); check(C.flat(men[0].global_position - p0).length() < 4.0, "both taken back", "%.1f m" % C.flat(men[0].global_position - p0).length())
	z.select(men); z.copy(); z.paste(); var twin := z.put(c + Vector3(-25, 0, 10), 0.0); z.hand({}); await ticks(3); check(twin.size() == 4 and twin[0].group != men[0].group and twin[0].group == twin[3].group, "a copy is a group of its own", "%d" % twin.size())
	z.select(twin); z.erase(); await ticks(3); check(twin.filter(func(n: Variant) -> bool: return is_instance_valid(n)).is_empty(), "taken away"); z.undo(); await ticks(3); check(w.soldiers.filter(func(s: Soldier) -> bool: return s.global_position.distance_to(c + Vector3(-25, 0, 10)) < 12.0).size() == 4, "and brought back")
	var tank: Vehicle = mk.put_vehicle("tank_west", c + Vector3(0, 0, -25), 0.0, {"crew": "west", "first": "stay"}); await secs(1.0); z.select([tank]); var before := tank.global_position; z._p = w.ground(before + Vector3(-20, 0, 0)); z.shift(Vector3(-20, 0, 0)); await secs(2.0)
	check(absf(tank.global_position.x - before.x + 20.0) < 3.0 and tank.global_basis.y.y > 0.95, "a tank carried 20 m stands well", "%.1f m" % (before.x - tank.global_position.x))
	var wall := mk.put_thing("sandbag_wall", c + Vector3(12, 0, 12), 0.0); var id := wall.sid; z.select([wall]); z.shift(Vector3(5, 0, 0)); await ticks(2); check(wall.sid != id and w.structs.gone.has(id) and absf(wall.global_position.x - c.x - 17.0) < 0.5, "sandbags moved")
	mk.clean_up(true); mk.done.clear(); await ticks(5)

func _orders(c: Vector3) -> void:
	Zeus.st.first = "guard"; var g := mk.put_group("west", "fireteam", c, 0.0, "guard"); await secs(1.0); z.select(z.nodes_of(g)); var to := mk.flat(c + Vector3(70, 0, 0)); z.tell("move", to); await until(func() -> bool: return C.flat(g.leader.global_position - to).length() < 12.0, 60.0)
	check(C.flat(g.leader.global_position - to).length() < 12.0, "a group goes where it is told", "%.0f m off" % C.flat(g.leader.global_position - to).length())
	var truck := mk.put_vehicle("truck_transport", mk.flat(to + Vector3(15, 0, 10)), 0.0, {"pal": "west"}); await ticks(5); z.tell("board", truck.global_position, truck); await until(func() -> bool: return truck.crew_count() == 4, 45.0); check(truck.crew_count() == 4, "gets into a lorry", "%d of 4" % truck.crew_count())
	z.select([truck]); z.tell("move", mk.flat(c + Vector3(-60, 0, 0))); await until(func() -> bool: return truck.global_position.distance_to(c + Vector3(-60, 0, 0)) < 30.0, 60.0); check(truck.global_position.distance_to(c + Vector3(-60, 0, 0)) < 30.0, "drives there", "%.0f m off" % truck.global_position.distance_to(c + Vector3(-60, 0, 0)))
	z.tell("leave", Vector3.INF); await until(func() -> bool: return truck.crew_count() == 0, 20.0); check(truck.crew_count() == 0, "gets out", "%d still inside" % truck.crew_count())
	var h := mk.put_vehicle("heli_transport_west", c, 0.0, {"crew": "west", "first": "guard", "air": 60.0}); await secs(3.0); check(h.altitude() > 30.0, "a helicopter put in the air stays there", "%.0f m" % h.altitude()); var goal := c + Vector3(0, 0, -220); z.select([h]); z.tell("move", goal); await until(func() -> bool: return C.flat(h.global_position - goal).length() < 60.0, 60.0)
	check(C.flat(h.global_position - goal).length() < 60.0 and not h.wrecked, "it flies where it is told", "%.0f m off" % C.flat(h.global_position - goal).length()); z.tell("land", mk.flat(goal)); await until(func() -> bool: return h.altitude() < 1.5 and h.linear_velocity.length() < 0.5, 70.0); check(h.altitude() < 1.5 and not h.wrecked, "and lands", "%.1f m up" % h.altitude())
	mk.clean_up(true); mk.done.clear(); await ticks(5)

func _breaking(c: Vector3) -> void:
	var v := mk.put_vehicle("jeep_hmg", mk.flat(c), 0.0, {"crew": "east", "first": "stay"}); await secs(0.5); for p: Array in mk.parts_of(v): if p[0] not in ["fire", "explode"]: mk.break_part(v, p[0])
	await ticks(3); check(v.comp.engine <= 0.0 and v.comp.fuel <= 0.0, "parts break one by one", v.status_line()); mk.mend(v); check(v.comp.engine >= 1.0 and v.hull >= 1.0, "and can be mended"); z.select([v]); z.destroy(); await ticks(5); check(v.wrecked, "destroyed")
	var m := mk.put_man("east", "rifleman", c + Vector3(20, 0, 0), 0.0, "stay"); await ticks(5); mk.harm([m], "wound"); check(m.blood < 1.0 or m.pain > 0.0, "a man can be hurt"); mk.harm([m], "out"); check(m.unconscious, "knocked out"); mk.harm([m], "kill"); check(m.dead, "killed"); await ticks(3); mk.clean_up(true); await ticks(3)

func _closing() -> void:
	var body := pc.s.global_position; var mate := mk.put_group("east", "patrol", mk.flat(body + Vector3(25, 0, 25)), 0.0, "guard"); await secs(1.0); z.fly_to(w.ground(Vector3(-0.6 * w.data.half * signf(body.x + 1.0), 0, 0.5 * w.data.half)), 80.0); await secs(8.0)
	check(pc.s.global_position.distance_to(body) < 0.3 and not pc.s.dead, "the eye far away: the body stays where it is", "eye %.1f km away, body moved %.2f m" % [z.cam.global_position.distance_to(body) / 1000.0, pc.s.global_position.distance_to(body)])
	check(not mate.asleep and w.ai.interest(body) < 1.0, "and the world around it stays awake"); mk.clean_up(true); mk.done.clear(); await ticks(3)
	z.set_stop(true); check(get_tree().paused, "pause"); var p := z.cam.global_position; z.push = Vector3(0, 30, 0); for i in 20: await get_tree().process_frame
	check(z.cam.global_position.y > p.y + 15.0, "the eye still flies while everything stands still", "%.0f m" % (z.cam.global_position.y - p.y)); z.set_night(true); z.set_night(false); z.open_map(); await get_tree().process_frame; check(z.map != null, "map"); z.open_map()
	z.close(); await get_tree().process_frame; await get_tree().process_frame; check(not get_tree().paused and pc.screen == null and not Game.away and get_viewport().get_camera_3d() == pc.cam, "back in the body, everything as before")
	var jet := mk.put_vehicle("jet_cas_west", pc.s.global_position + Vector3(0, 0, -100), 0.0, {"crew": "west", "first": "guard", "air": 300.0}); await secs(1.0); check(mk.put_me_in(jet) and jet.driver() == pc.s, "put into a flying jet"); pc.press("zeus"); await secs(25.0); check(jet.altitude() > 90.0 and not jet.wrecked, "it flies on by itself while the pilot is Zeus", "%.0f m up" % jet.altitude())
	var heli := mk.put_vehicle("heli_attack_east", mk.flat(w.ground(Vector3(0, 0, 100))), 0.0, {"crew": "west", "first": "guard", "air": 60.0}); mk.put_me_in(heli); await secs(10.0); check(heli.altitude() > 25.0 and not heli.wrecked and heli.linear_velocity.length() < 12.0, "a helicopter hovers on", "%.0f m up, %.0f m/s" % [heli.altitude(), heli.linear_velocity.length()]); pc.close_screen(); await ticks(3)
