extends BaseTest
## The escape mode from the locked cell to the end screen, played by a script that uses the same doors, wheel entries and
## orders as a player.
var m: EscapeMode; var pc: PlayerController; var s: Soldier

func start(o := {}) -> void:
	var l := {"mode": "escape", "map": args.get("map", "gloopnarus"), "prison": args.get("prison", "prison_0"), "friends": 2, "hour": 10.0, "overcast": 0.3, "seed": int(args.get("seed", "7"))}; l.merge(o, true); Game.settings.difficulty = int(args.get("diff", "1")); Game.launch = l
	var ses: Node = load("res://src/world/session.tscn").instantiate(); add_child(ses); var t := await until(func() -> bool: return Game.mode is EscapeMode and Game.controller != null and Game.controller.s != null and (Game.mode as EscapeMode).road != null, 90.0)
	world = Game.world; pc = Game.controller; m = Game.mode as EscapeMode; s = pc.s; check(t >= 0.0, "the escape begins", "in %s" % m.home.title()); await secs(1.0)

func run() -> void:
	var part: String = args.get("part", "cell")
	match part:
		"cell": await cell()
		"sneak": await sneak()
		"out": await out()
		"maps": await maps()
		"sites": await sites()
		"heat": await heat()
		"shells": await shells()
		"lift": await lift()
		"death": await death()
		"border": await border()
		"all": await all()
		"dbg": await dbg()

## The map's edge: a warning, then mines, then a wall that nobody sees. Only wings get across.
func border() -> void:
	await start(); Game.cheats.god = true; var h := world.data.half; var best := Vector3.INF; var flat := 0.0
	for i in 800:
		var u := lerpf(-h + 900.0, h - 900.0, i / 799.0)
		for q: Vector3 in [Vector3(u, 0, h - 60.0), Vector3(u, 0, -h + 60.0), Vector3(h - 60.0, 0, u), Vector3(-h + 60.0, 0, u)]:
			var n := world.data.normal(q.x, q.z, 20.0).y; if world.height_at(q.x, q.z) > 3.0 and world.structs.building_at(world.ground(q)) < 0 and n > flat: flat = n; best = q
	check(best != Vector3.INF, "there is land at the edge", str(best)); if best == Vector3.INF: return
	var out := Vector3(signf(best.x), 0, 0) if absf(best.x) > absf(best.z) else Vector3(0, 0, signf(best.z)); var bangs := [0]; Ballistics.exploded.connect(func(p: Vector3, _k: String, _b: Soldier) -> void: if p.distance_to(s.global_position) < 40.0: bangs[0] += 1)
	put(s, world.ground(best - out * 130.0)); await secs(12.0); check(bangs[0] == 0, "190 m before the edge: only a warning", "%d mines" % bangs[0])
	put(s, world.ground(best)); await secs(12.0); check(bangs[0] >= 3, "60 m before the edge: mines", "%d in 12 s" % bangs[0])
	put(s, world.ground(best + out * 45.0)); await secs(1.0); var past := maxf(absf(s.global_position.x), absf(s.global_position.z)) - h; check(past < -30.0, "nobody walks off the map", "%.0f m from the edge" % -past)
	Game.cheats.god = false; put(s, world.ground(best)); var t := await until(func() -> bool: return s.dead or s.unconscious, 60.0); check(t >= 0.0, "whoever stays there is hit", "after %.0f s" % t); Game.cheats.god = true

func act(o: Object, id: String) -> bool:
	for a: Dictionary in Interact.actions(s, o):
		if a.id != id: continue
		if a.ok: a.cb.call(); return true
		print("     ", id, " is refused: ", a.why); return false
	print("     no such action: ", id, " on ", Interact.name_of(o, s), ", there are ", Interact.actions(s, o).map(func(a: Dictionary) -> String: return a.id)); return false

func door(i: int) -> Door:
	for d: Door in world.structs.live[m.block].doors: if d.info.name == "door_%d" % i: return d
	return null

func put(o: Soldier, p: Vector3, yaw := INF) -> void:
	o.global_position = p; o.velocity = Vector3.ZERO; if yaw != INF: o.look_yaw = yaw
	o.reset_physics_interpolation()

func guards() -> Array[Soldier]:
	var l: Array[Soldier] = []; for o in world.soldiers_near(m.home.p, 160.0): if o.faction == "guard" and not o.dead: l.append(o)
	return l

## Walk there like a player: look at the point and hold W.
func walk(pts: Array, run := false) -> bool:
	if run: Input.action_press("sprint")
	for p: Vector3 in pts:
		var t := 0.0
		while C.flat(p - s.global_position).length() > 0.35 and t < 60.0: s.look_yaw = C.yaw_of(C.flat(p - s.global_position)); Input.action_press("move_forward"); await get_tree().physics_frame; t += 1.0 / 60.0
		if t >= 60.0: Input.action_release("move_forward"); Input.action_release("sprint"); print("     could not walk to ", p, ", stands at ", s.global_position, ", in the way: ", in_way(p)); return false
	Input.action_release("move_forward"); Input.action_release("sprint"); return true

## Names what stands between a stuck walker and where he is going.
func in_way(p: Vector3) -> Array:
	var q := PhysicsShapeQueryParameters3D.new(); var b := SphereShape3D.new(); b.radius = 0.7; q.shape = b; q.exclude = [s.get_rid()]; q.collision_mask = 0xffffffff; q.transform.origin = s.global_position + C.flat(p - s.global_position).normalized() * 0.6 + Vector3(0, 1.0, 0)
	return s.get_world_3d().direct_space_state.intersect_shape(q).map(func(h: Dictionary) -> String: return "%s %s layer %d at %s" % [h.collider.name, h.collider.get_class() if h.collider.get_script() == null else h.collider.get_script().get_global_name(), h.collider.collision_layer, h.collider.global_position])

func at_block(x: float, z: float) -> Vector3: return (world.structs.items[m.block].x as Transform3D) * Vector3(x, 0.12, z)

# ================================================================
func cell() -> void:
	await start(); check(m.in_cell(s) == m.cell and s.captive, "you wake up in a locked cell", "cell %d" % (m.cell + 1)); check(m.stage == "cell" and s.weapon == null and s.inv.has("item_spoon"), "with a spoon and no gun")
	var d := door(m.cell + 1); check(d != null and d.locked and not d.is_open, "the door is locked"); d.toggle(s.global_position); await secs(0.3); check(not d.is_open, "and stays shut when pushed")
	var g := guards(); var roles := g.map(func(o: Soldier) -> String: return o.role); check(g.size() >= 4 and g.size() <= 9, "a few guards", "%d: %s" % [g.size(), roles]); check(g.any(func(o: Soldier) -> bool: return o.inv.has("item_keys")), "one of them has the keys"); check(not g.any(func(o: Soldier) -> bool: return o.inv.has("item_map")), "none of them has a map")
	check(m.inmates.size() == 2 and m.inmates.all(func(e: Dictionary) -> bool: return e.o.captive and m.in_cell(e.o) == e.i), "two cellmates sit in their own cells"); var pile: Crate = null; for c: Crate in world.crates: if c.cargo.title == "Under your mattress": pile = c
	check(pile != null and pile.global_position.distance_to(s.global_position) < 2.2 and pile.cargo.stuff.any(func(e: Dictionary) -> bool: return e.kind == "weapon"), "something under the mattress", "" if pile == null else str(pile.cargo.stuff.map(func(e: Dictionary) -> String: return e.id)))
	check(m.road.alive() and m.road.members.any(func(o: Soldier) -> bool: return o.inv.has("item_map")), "a patrol with a map is about", "%d men, %.0f m away" % [m.road.members.size(), m.road.center.distance_to(m.home.p)]); check(not m.map_allowed(), "you cannot open a map you do not have")
	await secs(6.0); check(not m.loud and m.eye < 0.05, "sitting in the cell bothers nobody", "%.2f" % m.eye)
	for o in guards(): put(o, m.home.p + Vector3(300, 0, 300)); (o.group as AIGroup).orders.clear()
	s.look_yaw = C.yaw_of(d.middle() - s.eye_pos()); s.look_pitch = 0.0; await secs(0.2); var tg := Interact.find(s, s.eye_pos(), (d.middle() - s.eye_pos()).normalized()); check(tg == d, "looking at the door finds the door", Interact.name_of(tg, s) if tg else "nothing"); check(act(d, "pick"), "the spoon goes into the lock"); await secs(8.6); check(d.is_open and not d.locked, "and opens it"); await secs(0.5); check(m.stage == "prison", "next task", str(m.objective()))
	var i: int = m.inmates[0].i; var mate: Soldier = m.inmates[0].o; var d2 := door(i + 1); var l2 := ((world.structs.items[m.block].x as Transform3D).affine_inverse() * d2.middle()) as Vector3; var ld := ((world.structs.items[m.block].x as Transform3D).affine_inverse() * d.middle()) as Vector3
	check(await walk([at_block(ld.x * 1.6, ld.z), at_block(0.0, ld.z), at_block(0.0, l2.z)]), "walk out of the cell and down the corridor"); s.inv.add("item_keys"); check(act(d2, "unlock"), "keys open the next cell"); await secs(2.2)
	check(mate.group == s.group and s.group is AIGroup and (s.group as AIGroup).leader == s, "the cellmate joins", "%s, %s" % [mate.display_name, s.group])
	await walk([at_block(0.0, -4.0)]); await secs(3.0); check(mate.global_position.distance_to(s.global_position) < 6.0, "and follows out of the cell", "%.1f m" % mate.global_position.distance_to(s.global_position)); check(not m.loud, "all without an alarm")
	for q: Door in world.structs.live[m.block].doors: if q.info.name == "door_7": q.set_locked(false); if not q.is_open: q.toggle(s.global_position)
	await secs(0.6); check(await walk([at_block(-0.1, -6.5), at_block(-0.1, -10.5), at_block(0.0, -17.0)]), "out of the front door"); await secs(4.0); check(mate.global_position.distance_to(s.global_position) < 9.0, "through the front door too", "%.1f m" % mate.global_position.distance_to(s.global_position))

func sneak() -> void:
	await start(); var g: Soldier = null; for o in guards(): if o.role == "leader" and o.global_position.distance_to(at_block(0, 0)) < 12.0: g = o
	check(g != null, "a guard walks the corridor", "" if g == null else str(g.group.order())); var z0 := INF; var z1 := -INF; var t := 0.0; var inv: Transform3D = (world.structs.items[m.block].x as Transform3D).affine_inverse()
	while t < 70.0: await secs(1.0); t += 1.0; var z := (inv * g.global_position).z; z0 = minf(z0, z); z1 = maxf(z1, z)
	check(z0 < -4.0 and z1 > 4.0, "from one end to the other", "z %.1f to %.1f" % [z0, z1]); check(not m.loud, "calm for a minute")
	# hold him still, stand behind him, then in front of him
	(g.group as AIGroup).orders.clear(); (g.group as AIGroup).give({"k": "stay", "p": at_block(0, 0), "posts": [{"p": at_block(0, 0), "yaw": C.yaw_of(at_block(0, -5) - at_block(0, 0))}]}); await secs(6.0); var f := C.dir_from(g.look_yaw, 0.0); door(m.cell + 1).set_locked(false); door(m.cell + 1).toggle(); m._set_stage("prison"); var others := guards(); others.erase(g); var h: Soldier = null
	for o in others:
		if h == null and o.global_position.y < m.home.p.y + 2.0: h = o
		else: o.queue_free()
	await secs(0.5); for k in 20: put(s, g.global_position - C.dir_from(g.look_yaw, 0.0) * 1.5, g.look_yaw); await secs(0.1)
	check(not m.loud and m.eye < 0.6, "right behind his back you are fine", "%.2f" % m.eye); check(act(g, "bonk"), "bonk is on the wheel"); await secs(1.2); check(g.unconscious and not g.dead and not m.loud and m.st.bonks == 1, "he goes to sleep, quietly"); check(act(g, "loot"), "and can be searched"); pc.close_screen(); await secs(0.2); check(g.inv.has("item_keys") and g.inv.primary != null, "keys and a gun", str(g.inv.items.map(func(q: Dictionary) -> String: return q.id)))
	var spot := world.ground(m.home.p + Vector3(6, 0, 4)); put(h, spot, 0.0); (h.group as AIGroup).give({"k": "stay", "p": spot, "posts": [{"p": spot, "yaw": 0.0}]}); put(s, spot + Vector3(30, 0, 8)); m.sus.clear(); await secs(3.0); var warm := m.eye; put(s, world.ground(spot + C.dir_from(h.look_yaw, 0.0) * 9.0)); t = await until(func() -> bool: return m.loud, 9.0)
	check(t > 0.3 and t < 4.0, "in front of a guard it takes a moment", "%.1f s, before %.2f" % [t, warm]); check(not s.captive and m.heat.on, "then the alarm goes off"); t = await until(func() -> bool: return Game.time - s.last_hurt < 0.5 or Game.time - h.last_shot < 0.5, 14.0); check(t >= 0.0, "and they start shooting", "after %.1f s" % t); print("     heat %.1f, %s" % [m.heat.value, m.chatter])

func out() -> void:
	await start(); for o in guards(): put(o, m.home.p + Vector3(-300, 0, 300)); (o.group as AIGroup).orders.clear()
	door(m.cell + 1).set_locked(false); door(m.cell + 1).toggle(); await secs(0.5); put(s, world.ground(m.home.p + Vector3(0, 0, -140))); await secs(1.0); check(m.stage == "map" and m.out and not s.captive, "outside the walls you are a free and hunted blob", m.stage); check(m.rollcall > Game.time + 60.0, "they will count later", "in %.0f s" % (m.rollcall - Game.time)); await secs(0.5); print("     hint: ", m.objective())
	m.rollcall = Game.time + 1.0; await secs(2.0); check(m.loud and not m.heat.lkp.is_empty(), "the roll call finds out", str(m.chatter)); check(m.heat.level() >= 1, "somebody starts looking", "heat %.1f" % m.heat.value)
	var lead: Soldier = null; for o in m.road.members: if o.inv.has("item_map"): lead = o
	check(lead != null, "the officer still walks about", "" if lead == null else "%s, %.0f m off" % [lead.role, lead.global_position.distance_to(s.global_position)])

func maps() -> void:
	await start(); Game.cheats.god = true; put(s, world.ground(m.home.p + Vector3(0, 0, -150))); await secs(1.0); var n0 := m.map_markers().size(); s.inv.add("item_map"); await secs(1.0); var n1 := m.map_markers().size(); check(m.has_map and m.stage == "marks" and n1 > n0 + 5, "a map brings question marks", "%d marks" % n1); check(m.map_markers().filter(func(q: Dictionary) -> bool: return q.icon == "question").size() > 5, "what they are stays a secret")
	pc.open_map(); await secs(0.3); check(pc.screen is MapScreen, "the map opens"); pc.close_screen(); var seen0 := m.gr.sites.filter(func(q: Garrisons.Site) -> bool: return q.seen).size(); s.inv.add("item_documents"); await secs(1.0); var seen1 := m.gr.sites.filter(func(q: Garrisons.Site) -> bool: return q.seen).size(); check(seen1 >= seen0 + 3, "papers name a few places", "%d to %d" % [seen0, seen1]); check(not s.inv.has("item_documents"), "and are eaten afterwards")
	var q: Garrisons.Site = m.gr.nearest(s.global_position, func(x: Garrisons.Site) -> bool: return x.kind in m.MARKED and not x.seen); put(s, world.ground(q.p + Vector3(180, 0, 0))); await secs(1.5); check(q.seen, "going there shows what it is", q.title())
	# glass: look at a place from far away
	var ok := 0; var tried := 0
	for x in m.gr.sites:
		if tried >= 6 or x.seen or x.kind not in m.MARKED: continue
		for a in 12:
			var e := world.ground(x.p + C.dir_from(a * TAU / 12.0, 0.0) * 620.0) + Vector3(0, 1.5, 0); if not world.sees(e, x.p + Vector3(0, 7, 0)): continue
			tried += 1; put(s, e - Vector3(0, 1.45, 0)); s.inv.add("item_binocular"); await secs(0.6); if not pc.binoc: pc.toggle_binoc()
			for k in 12: var d := (x.p + Vector3(0, 7, 0)) - pc.cam.global_position; s.look_yaw = C.yaw_of(d); s.look_pitch = asin(d.normalized().y); await secs(0.1)
			if x.seen: ok += 1
			else: print("     not seen: %s %s at %s from %s, %.0f m, glass %s" % [x.kind, x.title(), x.p, s.global_position, s.global_position.distance_to(x.p), pc.binoc])
			if pc.binoc: pc.toggle_binoc()
			break
	check(tried > 0 and ok == tried, "binoculars show it from afar", "%d of %d" % [ok, tried])

func sites() -> void:
	await start(); Game.cheats.god = true; m._got_out(); m.heat.on = false; var cs: Array = m.gr.of(["comms"]); var c: Garrisons.Site = cs[mini(int(args.get("n", "3")), cs.size() - 1)]; put(s, world.ground(c.p + Vector3(300, 0, 0))); m.gr.flush(s.global_position); await secs(1.0); check(m.desks.has(c.id), "a relay station has a radio desk", c.title()); var t: Terminal = m.desks.get(c.id)
	var b := world.structs.building_at(t.global_position); check(b >= 0 and world.structs.items[b].type == "comm_building", "inside the building"); for g in c.groups: for o in g.members.duplicate(): o.die(s)
	c.barracks = 0; var stand := world.structs.marks(b, "pos")[1].origin as Vector3; put(s, stand + Vector3(0, 0.05, 0)); await secs(1.0); s.look_yaw = C.yaw_of(t.global_position - s.global_position); var tg := Interact.find(s, s.eye_pos(), (t.global_position - s.eye_pos()).normalized()); check(tg == t, "the wheel finds it", Interact.name_of(tg, s) if tg else "nothing")
	var r := await until(func() -> bool: return c.done, 20.0); check(r >= 0.0, "with everybody gone the place is taken", "after %.1f s, %s" % [r, m._spoils(c)]); check(act(t, "read"), "their mail can be read"); await secs(5.6); check(t.read and m.gr.sites.filter(func(q: Garrisons.Site) -> bool: return q.seen).size() >= 5, "and says what is around")
	var reb: Garrisons.Site = null; for q in m.gr.sites: if q.fac == "guer": reb = q
	if reb == null and m.gr.of(["camp"]).size() < 3: print("     too few camps here for rebels"); return
	check(reb != null and reb.side == C.Side.WEST, "some camps belong to rebels", "" if reb == null else reb.title()); put(s, world.ground(reb.p + Vector3(20, 0, 0))); m.gr.flush(s.global_position); await secs(4.0); var men: Array = world.soldiers_near(reb.p, 90.0).filter(func(o: Soldier) -> bool: return o.faction == "guer")
	check(men.size() >= 3 and men.all(func(o: Soldier) -> bool: return o.side == C.Side.WEST) and s.last_hurt < 0.0, "who are friendly", "%d men" % men.size()); put(s, (men[0] as Soldier).global_position + Vector3(1.2, 0, 0)); check(act(men[0], "join"), "and join you"); await secs(0.5); check((men[0] as Soldier).group == s.group, "squad of %d" % (s.group as AIGroup).members.size())
	var p2: Garrisons.Site = null; for q in m.gr.of(["prison"]): if q != m.home: p2 = q
	if p2 == null: print("     there is only one prison here"); return
	put(s, world.ground(p2.p + Vector3(90, 0, 60))); m.gr.flush(s.global_position); await secs(1.0); var there := m.inmates.filter(func(e: Dictionary) -> bool: return e.site == p2); check(there.size() >= 1, "another prison has prisoners", "%d in %s" % [there.size(), p2.title()])
	if there.is_empty(): return
	for g in p2.groups: for o in g.members.duplicate(): o.die(s)
	var e0: Dictionary = there[0]; world.structs.flush(p2.p); await secs(0.3); s.inv.add("item_keys"); put(s, m.cell_pos(e0.b, e0.i) + ((world.structs.items[e0.b].x as Transform3D).basis * Vector3(-signf(((world.structs.items[e0.b].x as Transform3D).affine_inverse() * m.cell_pos(e0.b, e0.i)).x) * 2.6, 0.05, 0.4))); await secs(0.3)
	for d: Door in world.structs.live[e0.b].doors: if d.info.name == "door_%d" % (int(e0.i) + 1): check(act(d, "unlock"), "their cells open too"); await secs(2.0)
	check((e0.o as Soldier).group == s.group and not (e0.o as Soldier).captive, "and they come along")
	(e0.o as Soldier).inv.primary = null; (e0.o as Soldier).inv.handgun = null; var spot := world.room(p2.p + Vector3(170, 0, 60)); var foe := world.spawn_soldier("east", "rifleman", spot); foe.die(null); put(s, world.room(spot + Vector3(2, 0, 2))); put(e0.o, world.room(spot + Vector3(-3, 0, 9))); r = -1.0; var tt := 0.0
	while tt < 25.0:
		await secs(0.5); tt += 0.5; if (e0.o as Soldier).inv.primary != null: r = tt; break
		if fmod(tt, 3.0) < 0.1: var bb := (e0.o as Soldier).brain as AIBrain; print("     %.0f s: job %s, state %s, %.1f m from the body, loot %.1f task %s led %s" % [tt, bb.job, bb.g.state, (e0.o as Soldier).global_position.distance_to(foe.global_position), bb.loot_t - Game.time, (e0.o as Soldier).task, bb.g.led_by_human])
	check(r >= 0.0, "a blob without a gun helps himself to one", "after %.1f s" % r)

func heat() -> void:
	await start(); var h := m.heat; m._got_out(); s.inv.add("item_radio"); put(s, world.ground(m.home.p + Vector3(-260, 0, -420))); await secs(1.0); Game.cheats.god = true; h.seen(s.global_position); h.add(float(args.get("heat", "30"))); check(h.level() >= 1, "they are after you", "%.0f, %s" % [h.value, Heat.STAGE[h.level()]]); var t := 0.0; var best := {}; var close := 0
	var here := func() -> bool: return best.values().any(func(b: Array) -> bool: return b[0] < 420.0)
	while t < float(args.get("t", "200")) or t < 560.0 and not here.call():      # a truck from three kilometres away takes its time
		await secs(5.0); t += 5.0; if int(t) % 20 == 0: h.seen(s.global_position); h.value = maxf(h.value, float(args.get("heat", "30")))
		for e: Dictionary in h.hunters: var g: AIGroup = e.g; var dd := g.center.distance_to(s.global_position); var k := g.get_instance_id(); if dd < best.get(k, [INF])[0]: best[k] = [dd, e.n]
		if args.has("v"): print("   %3.0f s heat %.0f " % [t, h.value], h.hunters.map(func(e: Dictionary) -> String: return "%s %.0f m %s" % [e.n, e.g.center.distance_to(s.global_position), "asleep" if e.g.asleep else e.g.state]))
	for k: int in best: if best[k][0] < 420.0: close += 1
	check(not h.count.is_empty(), "they send people", str(h.count)); check(close >= 1, "who get here", str(best.values())); for g: Dictionary in h.hunters: check((g.g as AIGroup).has_meta("from"), "%s comes from a real place" % g.n, m.gr.site(g.g.get_meta("from", "")).title() if (g.g as AIGroup).has_meta("from") else "nowhere")
	for c: Array in m.chatter: print("     radio: ", c[1], ": ", c[2])
	# calm down again
	h.lkp = {"p": m.home.p, "t": Game.time - 300.0}; h.value = 30.0; h.floor_ = 0.0; h.camp.t = Game.time; put(s, world.ground(m.home.p + Vector3(-2600, 0, 900))); var v0 := h.value; h.on = true
	for e: Dictionary in h.hunters:                       # they lost him: nobody is left to stumble over the others
		for q: Soldier in (e.g as AIGroup).members.duplicate(): q.queue_free()
		for v: Vehicle in (e.g as AIGroup).vehicles.duplicate(): v.queue_free()
	h.hunters.clear(); h.checks.clear(); h._wiped.clear(); for o in world.soldiers: if o != s and o.side == s.side and not o.dead: o.global_position = world.drop(s.global_position + Vector3(randf_range(-4, 4), 0, randf_range(2, 6))); o.reset_physics_interpolation()
	m.rollcall = 0.0; m.loud = true; world.ai.reported.disconnect(h._on_report); await secs(1.0); h.value = 30.0; h.lkp = {"p": m.home.p, "t": Game.time - 300.0}; h.next_wave = INF; h.road_t = INF; h.camp.t = Game.time      # nobody has seen him for five minutes
	var said := m.chatter.size()
	for k in 10:
		await secs(3.0)
		if args.has("v"): print("     cooling: heat %.1f floor %.1f last seen %.0f s ago, %d hunters, %d checks" % [h.value, h.floor_, Game.time - float(h.lkp.get("t", 0.0)), h.hunters.size(), h.checks.size()])
	if h.value >= v0 - 3.0: for c: Array in m.chatter.slice(said): print("     radio: ", c[1], ": ", c[2])
	check(h.value < v0 - 3.0, "hiding cools things down", "%.1f to %.1f" % [v0, h.value])

func shells() -> void:
	await start(); Game.cheats.god = true; m._got_out(); var h := m.heat; var q: Garrisons.Site = null
	for x in m.gr.of(["mortar"]): if x.fac == "east" and (q == null or x.p.distance_to(m.home.p) < q.p.distance_to(m.home.p)): q = x
	var p := Vector3.INF
	for a in 48: var g := world.ground(q.p + C.dir_from(a * 0.7, 0.0) * (900.0 + 60.0 * (a % 8))); if world.data.normal(g.x, g.z, 6.0).y > 0.97 and world.structs.near(g, 60.0).is_empty(): p = g; break
	put(s, p); await secs(1.0); h.seen(p); h.value = 45.0; h.camp = {"p": p, "t": Game.time - 200.0}; var near := world.ai.friends_near(p, C.Side.EAST, 150.0) as int; check(near == 0, "none of theirs is near"); var guns0 := world.soldiers.size(); var t := await until(func() -> bool: return h.shells > 0, 20.0); check(t >= 0.0, "linger too long and the mortars are told", "after %.1f s, from %s" % [t, q.title()]); if t < 0.0: return
	var marks := []; Ballistics.exploded.connect(func(pp: Vector3, _k: String, _b: Soldier) -> void: marks.append(pp.distance_to(p)))
	t = await until(func() -> bool: return s.last_hurt > 0.0 or marks.size() >= 3, 90.0); await secs(15.0); check(marks.size() >= 3, "and shells come down", "%d shells, nearest %.0f m, farthest %.0f m, first after %.0f s" % [marks.size(), marks.min() if marks else -1.0, marks.max() if marks else -1.0, t]); print("     men %d -> %d, radio %s" % [guns0, world.soldiers.size(), m.chatter])
	# with friends of theirs next to you they hold back
	await until(func() -> bool: return world.ai.missions.is_empty(), 60.0); await secs(4.0); var g2: AIGroup = world.ai.spawn_group("east", ["rifleman"], world.room(p + Vector3(60, 0, 0)), 0.0, {"k": "stay"}); (g2.members[0] as Soldier).knock_out(90.0); h.shell_t = 0.0; var n := h.shells; h.seen(p); h.camp = {"p": p, "t": Game.time - 200.0}; await secs(6.0); print("     friends near: ", world.ai.friends_near(p, C.Side.EAST, 150.0))
	check(h.shells == n, "not while their own people are close")

func lift() -> void:
	await start({"friends": 1}); Game.cheats.god = true; m._got_out(); m.heat.on = args.has("war"); var mate: Soldier = m.inmates[0].o; pc.recruit(mate); m.inmates.clear(); mate.captive = false; var cs: Array = m.gr.of(["comms"]); var c: Garrisons.Site = cs[mini(int(args.get("n", "3")), cs.size() - 1)]; put(s, world.ground(c.p + Vector3(60, 0, 0))); await secs(1.0); m.call_help(c); check(not m.lz.is_empty() and m.stage == "lz", "help is coming", "%s, %.0f m from the mast" % [m.lz.name, C.flat(m.lz.p - c.p).length()])
	put(s, world.ground(m.lz.p + Vector3(40, 0, 25))); put(mate, world.ground(m.lz.p + Vector3(43, 0, 28))); await secs(1.5); check(is_instance_valid(m.lift) and m.stage == "wait", "the helicopter is on its way", "" if not is_instance_valid(m.lift) else "%.0f m out" % m.lift.global_position.distance_to(m.lz.p)); if not is_instance_valid(m.lift): return
	var t := 0.0; var bird := m.lift; world.ai.verbose = args.has("v")
	var ex := func(p: Vector3, kind: Variant, by: Variant) -> void:
		if is_instance_valid(bird) and p.distance_to(bird.global_position) < 40.0: print("     BANG %s, %.0f m from the helicopter, by %s" % [kind, p.distance_to(bird.global_position), "nobody" if not is_instance_valid(by) else "%s (%s) at %s, %.0f m away, in %s" % [by.display_name, by.side, by.global_position, by.global_position.distance_to(bird.global_position), by.vehicle.id if by.vehicle else "no vehicle"]])
	Ballistics.exploded.connect(ex); var hull0 := 1.0
	while m.stage == "wait" and t < 240.0:
		await secs(1.0); t += 1.0
		if is_instance_valid(bird) and bird.hull < hull0 - 0.02:
			hull0 = bird.hull; var by: Variant = bird.last_hit_by
			print("     %.0f s hull %.2f, burning %.1f, %.0f m from the landing zone, %.0f m up, %.0f m/s; last hit by %s" % [t, bird.hull, bird.burning, C.flat(bird.global_position - m.lz.p).length(), bird.altitude(), bird.linear_velocity.length(), "nobody" if not is_instance_valid(by) else "%s, %.0f m away, %s, group order %s" % [by.role, by.global_position.distance_to(bird.global_position), by.vehicle.id if by.vehicle else (by.weapon.id if by.weapon else "no weapon"), by.group.order() if by.group else {}]])
		if m.lift == null: print("     LOST: hull %.2f wreck %s burning %.1f pos %s alt %.0f driver %s parts %s last hits %s, st %s, talk %s" % [bird.hull, bird.wrecked, bird.burning, bird.global_position, bird.altitude(), bird.driver(), bird.get("parts"), bird.get("log_"), m.st, m.chatter]); check(false, "the helicopter survives"); return
		if args.has("v") and int(t) % 5 == 0: var pl: AIPilot = m.lift_g._wings().pilot; print("   %3.0f s %.0f m alt %.0f v %.0f mode %s" % [t, C.flat(m.lift.global_position - m.lz.p).length(), m.lift.altitude(), m.lift.linear_velocity.length(), pl.mode])
	check(m.stage == "board", "it lands", "after %.0f s, %.0f m from the middle" % [t, C.flat(m.lift.global_position - m.lz.p).length()]); if m.stage != "board": return
	await secs(3.0); check(m.lift.altitude() < 2.0 and m.lift.engine_on, "and waits with the engine running"); var free := m.lift.free_seats(); check(free.size() >= 6, "with room for everybody", "%d seats" % free.size()); put(s, m.lift.global_transform * Vector3(2.4, 0.2, 0.5)); await secs(0.3); check(act(m.lift, "board"), "the wheel lets you in"); await secs(1.0); check(s.vehicle == m.lift, "you are aboard")
	t = await until(func() -> bool: return mate.vehicle == m.lift, 40.0); check(t >= 0.0, "so is your friend", "after %.0f s" % t); t = await until(func() -> bool: return m.stage == "fly", 60.0); check(t >= 0.0, "off you go"); t = await until(func() -> bool: return m.over, 90.0); check(t >= 0.0 and m.won, "and you are free", "after %.0f s" % t if t >= 0.0 else "stage %s, %.0f m up, %.0f m away, hull %.2f, parts %s, pilot %s, crew %s" % [m.stage, bird.altitude(), C.flat(bird.global_position - m.lz.p).length(), bird.hull, bird.comp, m.lift_g._wings().pilot.mode if m.lift_g else "none", bird.crew_count()]); t = 0.0
	for i in 200: await get_tree().process_frame
	check(pc.screen is EndScreen, "the end screen comes up", "medals %s" % [(pc.screen as EndScreen).medals.map(func(q: Array) -> String: return q[1])] if pc.screen is EndScreen else ""); get_tree().paused = false; print("     ", m.st)

func death() -> void:
	await start({"friends": 2}); m._got_out(); for e: Dictionary in m.inmates.duplicate(): pc.recruit(e.o); e.o.captive = false
	m.inmates.clear(); put(s, world.ground(m.home.p + Vector3(0, 0, -200))); var i := 0; for o in m.squad(): if o != s: i += 1; put(o, world.ground(s.global_position + Vector3(3.0 * i, 0, 2)))
	await secs(1.0); check(m.squad().size() == 3, "three on the run"); s.die(null); await secs(2.0); check(m.heir != null and m.respawn_hint().contains(m.heir.display_name), "somebody can carry on", m.respawn_hint()); m.on_respawn_key(); await secs(1.5); check(pc.s != s and not pc.s.dead and pc.s.is_human, "you are somebody else now", pc.s.display_name); check((pc.s.group as AIGroup).leader == pc.s and m.squad().size() == 2, "and lead what is left")
	for o in m.squad(): if o != pc.s: o.die(null)
	pc.s.die(null); await secs(1.0); check(m.heir == null, "nobody left"); await secs(6.0); for k in 200: await get_tree().process_frame
	check(m.over and not m.won and pc.screen is EndScreen, "that is the end"); get_tree().paused = false

func dbg() -> void:
	await start(); var g: Soldier = null; for o in guards(): if o.role == "leader" and o.global_position.distance_to(at_block(0, 0)) < 12.0: g = o
	for i in 8:
		var b := g.brain as AIBrain; var q := g.group as AIGroup; print("  guard at ", ((world.structs.items[m.block].x as Transform3D).affine_inverse() * g.global_position).snappedf(0.1), " job ", b.job, " order ", q.order(), " state ", q.state, " route ", q.route.size(), " ri ", q.ri, " path ", b.path.size(), " pi ", b.pi, " asleep ", q.asleep, " lod ", g.sim_lod); await secs(2.0)
	var h := guards()[0]; var spot := world.ground(m.home.p + Vector3(6, 0, 4)); put(h, spot, 0.0); (h.group as AIGroup).give({"k": "stay", "p": spot, "posts": [{"p": spot, "yaw": 0.0}]}); door(m.cell + 1).set_locked(false); door(m.cell + 1).toggle(); await secs(1.0); put(s, world.ground(spot + C.dir_from(h.look_yaw, 0.0) * 9.0))
	for i in 6: await secs(0.5); print("  h yaw %.2f at %s, me %s, stage %s wrong %.2f notice %.2f sees %s eye %.2f asleep %s able %s captive %s building %d" % [h.look_yaw, h.global_position, s.global_position, m.stage, m._wrong(s), m._notice(h, s.center(), 1.0), world.sees(h.eye_pos(), s.center()), m.eye, h.asleep, h.able(), s.captive, world.structs.building_at(s.global_position)])

## Every prison, every difficulty: does the start make sense?
func all() -> void:
	await start(); print("     ", m.gr.men_total(), " men on the map; held places: ", m.gr.sites.filter(func(q: Garrisons.Site) -> bool: return q.fac != "").size(), " of ", m.gr.sites.size()); var g := guards(); var free := 0; for o in g: if o.global_position.y < world.height_at(o.global_position.x, o.global_position.z) - 0.4: free += 1
	check(free == 0, "nobody is stuck below ground", "%d guards" % g.size()); check(m.in_cell(s) == m.cell, "cell"); check(m.road.center.distance_to(m.home.p) > 380.0, "patrol", "%.0f m, water %.1f" % [m.road.center.distance_to(m.home.p), world.water_depth(m.road.center)]); await secs(20.0); check(not m.loud, "peaceful for 20 s", "eye %.2f" % m.eye); check(s.global_position.distance_to(m.cell_p) < 1.0, "the player still stands in his cell")
