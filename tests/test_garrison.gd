extends BaseTest
## Places on the map: they fill with men and vehicles when somebody comes near, remember losses, and send real reinforcements.
var gr: Garrisons
func run() -> void:
	await load_world(args.get("map", "gloopnarus")); world.ai = AIDirector.new(); world.add_child(world.ai); gr = Garrisons.new(); add_child(gr); var t0 := Time.get_ticks_msec(); gr.setup(world, Callable(), 5); print("  planned %d places in %d ms: %d men" % [gr.sites.size(), Time.get_ticks_msec() - t0, gr.men_total()]); var p: String = args.get("part", "")
	if p in ["", "wake"]: await wake()
	if p in ["", "send"]: await send()
	if p in ["", "all"]: await all()
	if p in ["", "fight"]: await fight()
	if p == "dbg": await dbg()
	if p == "hit": await hit()

func count(side := -1) -> int:
	var n := 0; for s in world.soldiers: if not s.dead and (side < 0 or s.side == side): n += 1
	return n

func wake() -> void:
	var s := gr.of(["depot_vehicle"])[0]; gr.focus = s.p + Vector3(300, 0, 0); world.cam_pos = gr.focus; var t := await until(func() -> bool: return s.ready, 20.0); check(t >= 0.0, "a motor pool comes to life", "%.1f s, %d men, %d vehicles, %d guns, %d crates" % [t, s.groups.reduce(func(a: int, g: AIGroup) -> int: return a + g.members.size(), 0), s.stock.size(), s.guns.size(), s.boxes.size()])
	await secs(3.0); var low := 0; var bad := []; for o in world.soldiers: if o.global_position.y < world.height_at(o.global_position.x, o.global_position.z) - 0.5: low += 1
	for q in s.posts:
		if not q.up: continue
		var n := 99.0; for o in world.soldiers: n = minf(n, o.global_position.distance_to(q.p))
		if n > 2.5: bad.append([q.post, snappedf(n, 0.1), (q.p as Vector3).round()])
	check(low == 0, "nobody sinks into the ground"); check(bad.size() <= 1, "guards stand at their posts", "%d posts, away: %s" % [s.posts.size(), bad])
	var v: Vehicle = s.stock[0].v; v.explode(null); var m := s.groups[0].members[0]; m.die(null); var up0 := s.up(); await secs(1.0); check(s.up() == up0 or s.up() == up0 - 1, "losses are noted", "%d left" % s.up()); var up1 := s.up(); for g in s.groups: g.state = "calm"; g.contacts.clear()
	gr.focus = s.p + Vector3(4000, 0, 0); world.cam_pos = gr.focus; t = await until(func() -> bool: return _gone(s), 30.0); check(t >= 0.0, "it folds away when everybody is gone", "%.1f s" % t); await secs(0.5); check(s.stock[0].st == "lost" and s.up() == up1, "wreck and dead stay on the books", "%s, %d men" % [s.stock[0].st, s.up()])
	gr.focus = s.p + Vector3(200, 0, 0); world.cam_pos = gr.focus; t = await until(func() -> bool: return s.ready, 20.0); await secs(0.5); var men := 0; for o in world.soldiers: if not o.dead and o.has_meta("site") and o.get_meta("site") == s.id: men += 1
	check(men + 1 >= up1 and s.stock[0].v == null, "and comes back without them", "%d of %d men" % [men, up1])

func _gone(s: Garrisons.Site) -> bool:
	for g in s.groups: g.state = "calm"
	return not s.live

func send() -> void:
	var goal := world.ground(Vector3(-1347, 0, 774)); gr.focus = goal; world.cam_pos = goal + Vector3(0, 2, 0); var base := gr.of(["base_minor"]); var rows := []
	for w: Array in [["truck with a squad", ["truck_transport", "truck_open"], ["leader", "rifleman", "autorifle", "at", "rifleman", "medic"]], ["armoured car", ["mrap"], ["leader", "rifleman"]], ["APC", ["apc"], ["leader", "rifleman", "autorifle", "grenadier"]], ["tank", ["tank"], []], ["helicopter", ["heli_transport_east"], ["leader", "rifleman", "autorifle", "rifleman"]], ["attack helicopter", ["heli_attack_east", "heli_light_armed"], []], ["jet", ["jet"], []]]:
		if args.has("only") and args.only != String(w[0]).split(" ")[0]: continue
		var o := {"k": "attack", "p": goal, "r": 40.0}
		if w[0] == "helicopter": o = {"k": "insert", "p": goal, "then": {"k": "attack", "p": goal}}
		elif "attack" in w[0] or w[0] == "jet": o = {"k": "cas", "p": goal, "t": 90.0}
		var g := gr.dispatch(w[1], goal, w[2], o); if not check(g != null, w[0] + " is on its way", "" if g == null else "%s from %s, %.1f km" % [g.vehicles[0].def.name, gr.site(g.get_meta("from")).title(), g.center.distance_to(goal) / 1000.0]): continue
		rows.append([w[0], g, g.center.distance_to(goal), Game.time])
	var t := 0.0
	while t < float(args.get("t", "560")) and rows.any(func(r: Array) -> bool: return r.size() == 4):
		var ms0 := Time.get_ticks_msec(); t += 5.0
		for k in 10:
			await secs(0.5)
			for r: Array in rows: if r.size() == 4 and (r[1] as AIGroup).alive() and (r[1] as AIGroup).center.distance_to(goal) < 420.0: r.append(Game.time - r[3])
		if args.has("only"):
			for r: Array in rows:
				var g: AIGroup = r[1]; var v: Vehicle = g.vehicles[0] if not g.vehicles.is_empty() and is_instance_valid(g.vehicles[0]) else null; if v == null: print("      no vehicle, %d men" % g.members.size()); continue
				var cr: AICrew = world.ai.crew_of(v); print("      %s at %s alt %.0f v %.0f hull %.2f fuel %.2f eng %s crew %d wreck %s pilot %s orders %s %s%s%s%s" % [v.id, v.global_position.round(), v.altitude(), v.linear_velocity.length(), v.hull, v.fuel, v.engine_on, v.crew_count(), v.wrecked, cr.pilot.mode if cr and cr.pilot else "-", g.orders.map(func(q: Dictionary) -> String: return q.k), g.state, " asleep" if g.asleep else " awake", " %.0f of %.0f m" % [g.vs, g.vlen], " mode %s dest %s path %d/%d stuck %s" % [cr.mode, cr.dest.round(), cr.pi if "pi" in cr else -1, cr.path.size() if "path" in cr else -1, cr.stuck_t if "stuck_t" in cr else 0.0] if cr else ""])
		if world.ai.verbose or args.has("v"): print("   %3.0f s %.1f ms/tick  " % [t, (Time.get_ticks_msec() - ms0) / 300.0], rows.map(func(r: Array) -> String: return "%s %.0f m%s" % [r[0], (r[1] as AIGroup).center.distance_to(goal), " asleep" if (r[1] as AIGroup).asleep else ""]))
	for r: Array in rows: check(r.size() == 5, "%s arrives" % r[0], "%.1f km in %.0f s" % [r[2] / 1000.0, r[4]] if r.size() == 5 else "%.0f m short, %s" % [(r[1] as AIGroup).center.distance_to(goal), (r[1] as AIGroup).orders])

func all() -> void:
	# every place on the map once: wakes, nobody falls through, vehicles stay whole
	var rng := RandomNumberGenerator.new(); var list := gr.sites.filter(func(s: Garrisons.Site) -> bool: return s.kind != "extraction"); var a := int(args.get("from", "0")); var n := int(args.get("n", "40")); var worst := 0.0
	for s: Garrisons.Site in list.slice(a, a + n):
		gr.focus = s.p; world.cam_pos = s.p + Vector3(0, 2, 0); gr.set_physics_process(false); gr._wake(s); var u := Time.get_ticks_usec(); while not gr.queue.is_empty(): var u1 := Time.get_ticks_usec(); (gr.queue.pop_front() as Callable).call(); worst = maxf(worst, (Time.get_ticks_usec() - u1) / 1000.0)
		var ms := (Time.get_ticks_usec() - u) / 1000.0; await secs(2.5); var bad := []; var low := 0; var men := 0
		for e in s.stock + s.guns:
			if not is_instance_valid(e.v): bad.append(e.id + " missing"); continue
			var v: Vehicle = e.v; if v.wrecked or v.hull < 0.99 or v.global_basis.y.y < 0.90: bad.append("%s hull %.2f tilt %.0f at %s" % [v.id, v.hull, rad_to_deg(acos(clampf(v.global_basis.y.y, -1, 1))), v.global_position.round()])
		for o in world.soldiers: if o.has_meta("site") and o.get_meta("site") == s.id: men += 1; if o.dead or o.global_position.y < world.height_at(o.global_position.x, o.global_position.z) - 0.6: low += 1; bad.append("%s %s at %s" % ["dead" if o.dead else "under ground", o.role, o.global_position.round()])
		check(bad.is_empty(), "%-13s %-24s" % [s.id, s.title()], "%d men, %d vehicles, %d guns, %.0f ms%s" % [men, s.stock.size(), s.guns.size(), ms, "" if bad.is_empty() else "  " + str(bad.slice(0, 5))])
		for g in s.groups: g.state = "calm"; g.contacts.clear(); g.fresh.clear()
		gr._fold(s); if s.live: check(false, s.id + " folds away")
		for o in world.soldiers.duplicate(): o.queue_free()
		for v: Vehicle in world.vehicles.duplicate(): v.queue_free()
		await ticks(3)
	print("  slowest single step %.1f ms" % worst)

func fight() -> void:
	# a squad attacks a depot: alarm, scramble, clearing
	var s := gr.of(["depot_ammo"])[0]; gr.focus = s.p + Vector3(150, 0, 0); world.cam_pos = gr.focus; await until(func() -> bool: return s.ready, 20.0); var log_ := []; gr.cleared.connect(func(q: Garrisons.Site) -> void: log_.append(q.id)); var a := world.ground(s.p + Vector3(210, 0, 60)); var gs := []
	for i in 3: gs.append(world.ai.spawn_group("west", "squad", a + Vector3(0, 0, i * 25 - 25), PI / 2, {"k": "attack", "p": s.p, "r": 30.0}))
	var b0 := s.barracks; var n0: int = s.up(); var t := 0.0
	while t < 200.0 and log_.is_empty():
		await secs(5.0); t += 5.0; for g: AIGroup in gs: if g.alive(): gr.focus = g.center; world.cam_pos = g.center + Vector3(0, 2, 0)
		if args.has("v"): print("   %3.0f s  west %d, east %d, barracks %d, alarm %.0f s ago" % [t, count(C.Side.WEST), count(C.Side.EAST), s.barracks, Game.time - s.alarm_t])
		if args.has("v") and int(t) % 15 == 0:
			for g: AIGroup in gs + s.groups: if g.alive(): print("        %s %d men %s plan %s morale %.2f order %s, %.0f m from the depot, foe %s" % ["W" if g.side == C.Side.WEST else "E", g.members.size(), g.state, g.plan.get("k", "-"), g.morale, g.order().get("k", "-"), C.flat(g.center - s.p).length(), "none" if g.foe.is_empty() else "%.0f m seen %.0f s ago power %.1f men %d" % [g.foe.dist, g.foe.c.age(), g.foe.power, g.foe.men]])
	check(s.barracks < b0 or not log_.is_empty(), "the alarm empties the barracks", "%d -> %d" % [b0, s.barracks]); var all := n0 + b0 - s.barracks; check(s.up() < all, "defenders fall", "%d of %d left" % [s.up(), all]); print("   after %.0f s: west %d, east %d, cleared %s" % [t, count(C.Side.WEST), count(C.Side.EAST), log_])

func dbg() -> void:
	var s := gr.site(args.get("site", "airfield_1")); gr.focus = s.p; world.cam_pos = s.p + Vector3(0, 2, 0); gr.set_physics_process(false); gr._wake(s); print("  queue %d posts %d patrols %s guns %d" % [gr.queue.size(), s.posts.size(), s.patrols.map(func(q: Dictionary) -> int: return q.n), s.guns.size()])
	while not gr.queue.is_empty(): (gr.queue.pop_front() as Callable).call()
	var n := {}; for o in world.soldiers: if o.has_meta("site"): var k := "%s %s" % [o.faction, o.role]; n[k] = n.get(k, 0) + 1
	print("  ", n, " groups ", s.groups.map(func(g: AIGroup) -> int: return g.members.size()))
	for i in 5:
		await ticks(6); for e in s.stock: var v: Vehicle = e.v; print("   %s hull %.2f tilt %.0f at %s v %s contact %s" % [v.id, v.hull, rad_to_deg(acos(clampf(v.global_basis.y.y, -1, 1))), v.global_position, v.linear_velocity, v.parked])

func hit() -> void:
	# what is a vehicle touching right after everything was put down?
	var s := gr.site(args.get("site", "airfield_1")); gr.set_physics_process(false); world.cam_pos = s.p + Vector3(0, 2, 0); await secs(float(args.get("w", "1.0"))); gr._wake(s)
	while not gr.queue.is_empty(): (gr.queue.pop_front() as Callable).call()
	for b in s.boxes: print("  box %s at %s" % [b.kind, b.p])
	var v: Vehicle = s.stock[int(args.get("n", "0"))].v
	for k in int(args.get("k", "3")):
		print("  %s at %s hull %.2f v %s" % [v.id, v.global_position, v.hull, v.linear_velocity])
		for c in v.get_children():
			if c is CollisionShape3D:
				var q := PhysicsShapeQueryParameters3D.new(); q.shape = (c as CollisionShape3D).shape; q.transform = v.global_transform * (c as CollisionShape3D).transform; q.exclude = [v.get_rid()]; q.collision_mask = 0xffff
				for h in v.get_world_3d().direct_space_state.intersect_shape(q, 8): print("     %s touches %s %s layer %d %s" % [c.name, h.collider.name if h.collider else "server body", h.collider.get_class() if h.collider else "", PhysicsServer3D.body_get_collision_layer(h.rid), "" if h.collider == null else str(h.collider.global_position)])
		await ticks(1)
