extends BaseTest
## AI groups on the proving ground. Parts: move fight town detect aid armor statics ride guns heli insert plane sleep perf marks

var ai: AIDirector

func run() -> void:
	await load_world(); ai = load("res://src/ai/ai_director.gd").new(); world.ai = ai; world.add_child(ai); ai.verbose = args.get("v", "0") == "1"; world.cam_pos = Vector3(0, 30, 0)
	var part: String = args.get("part", ""); if part == "": part = "move"
	for p in part.split("+"): print(" -- ", p); await call("t_" + p); await _clear()

func _clear() -> void:
	for g in ai.groups.duplicate(): for m: Soldier in g.members.duplicate(): if is_instance_valid(m): m.queue_free()
	for v in world.vehicles.duplicate(): if is_instance_valid(v): v.queue_free()
	ai.groups.clear(); ai.brains.clear(); ai.crews.clear(); await ticks(5)

func up(g: AIGroup) -> int:
	var n := 0; for m in g.members: if is_instance_valid(m) and m.able(): n += 1
	return n
func shots(ms: Array) -> int:
	var n := 0; for m in ms: if is_instance_valid(m) and m.inv.primary: n += m.inv.primary.shots
	return n
func far_apart(g: AIGroup) -> float:
	var r := 0.0; for m in g.members: r = maxf(r, C.flat(m.global_position - g.center).length())
	return r

func t_move() -> void:
	var g := ai.spawn_group("west", "squad", Vector3(-60, 14, 60), 0.0, {"k": "move", "p": Vector3(150, 14, -80)}); await secs(1.0); check(g.members.size() == 8, "squad has 8", str(g.members.size())); var worst := 0.0; var slot := 0.0; var n := 0
	for i in 40:
		await secs(5.0); worst = maxf(worst, far_apart(g)); for b in g.squad(): if b.s != g.leader: slot += b.s.global_position.distance_to(g.slot_pos(b.idx)); n += 1
		if ai.verbose: print("    t %3d  leader %s  spread %.1f  job %s  form %s  speed %.1f" % [(i + 1) * 5, str(g.leader.global_position.round()), far_apart(g), g.squad()[0].job.k, g.formation, g.leader_speed()])
		if g.oi >= 1: break
	check(g.oi >= 1, "arrives at the ordered place", "%.0f m short" % g.center.distance_to(Vector3(150, 14, -80))); check(worst < 32.0, "stays together", "%.1f m" % worst); check(slot / maxf(n, 1) < 9.0, "keeps formation", "%.1f m from slots" % (slot / maxf(n, 1)))
	await secs(4.0); check(far_apart(g) < 26.0, "gathers at the end", "%.1f" % far_apart(g))

func _battle_log(gs: Array, t: float) -> void:
	var o := "    %4.0f s " % t; for g: AIGroup in gs: o += "| %s %d/%d %s %s %s " % [g.callsign, up(g), g.start_n, g.state, g.plan.k, "fresh %d" % g.fresh.size()]
	print(o)

func _duel(a: AIGroup, b: AIGroup, limit: float) -> float:
	var ms := a.members.duplicate(); ms.append_array(b.members); var t := 0.0
	while t < limit and up(a) > 0 and up(b) > 0:
		await secs(10.0); t += 10.0; if ai.verbose: _battle_log([a, b], t)
	print("    %.0f s: %s %d/%d up, %s %d/%d up; shots %d; %s %s" % [t, a.callsign, up(a), a.start_n, b.callsign, up(b), b.start_n, shots(ms), str(a.tallies), str(b.tallies)]); return t

func t_fight() -> void:
	var a := ai.spawn_group("west", "squad", Vector3(-150, 14, 0), -PI / 2, {"k": "attack", "p": Vector3(140, 14, 0)}); var b := ai.spawn_group("east", "squad", Vector3(140, 14, 0), PI / 2, {"k": "guard", "p": Vector3(140, 14, 0)}); var ms := a.members.duplicate(); ms.append_array(b.members)
	var t := await _duel(a, b, 260.0); check(t > 20.0, "fight lasts more than a moment", "%.0f s" % t); check(shots(ms) > 60, "plenty of shooting", str(shots(ms))); check(up(a) + up(b) <= 12, "it costs men", "%d and %d of 8 still up" % [up(a), up(b)]); check(a.tallies.has("flanks") or a.tallies.has("bounds"), "attackers manoeuvre")

func t_town() -> void:
	var a := ai.spawn_group("west", "squad", Vector3(-150, 14, 60), PI, {"k": "attack", "p": Vector3(-160, 14, 175)}); var b := ai.spawn_group("east", "squad", Vector3(-160, 14, 175), 0.0, {"k": "garrison", "p": Vector3(-160, 14, 170), "r": 45.0})
	var t := await _duel(a, b, 260.0); check(t > 20.0, "fight lasts", "%.0f" % t); check(up(a) + up(b) <= 12, "it costs men", "%d and %d of 8 still up" % [up(a), up(b)]); var c := int(a.tallies.get("cover", 0)) + int(b.tallies.get("cover", 0)); check(c >= 4, "men use cover", str(c)); check(a.tallies.has("grenades") or b.tallies.has("grenades") or a.tallies.has("ugl") or b.tallies.has("ugl"), "grenades fly")

func t_detect() -> void:
	for d: Array in [["standing at 60 m", 60.0, 0, 0.0, 6.0], ["running at 90 m", 90.0, 0, 4.0, 6.0], ["crouched at 120 m", 120.0, 1, 0.0, 45.0], ["prone at 150 m", 150.0, 2, 0.0, 9999.0], ["standing behind them at 40 m", -40.0, 0, 0.0, 9999.0]]:
		var g := ai.spawn_group("east", ["rifleman", "rifleman"], Vector3(0, 14, 0), 0.0, {"k": "stay", "posts": [{"p": Vector3(-1, 14, 0), "yaw": 0.0}, {"p": Vector3(1, 14, 0), "yaw": 0.0}]}); await secs(0.5); for m in g.members: m.look_yaw = 0.0
		var s := soldier("west", "rifleman", Vector3(0, 14, -float(d[1])), PI if d[1] > 0 else 0.0); s.stance = d[2] as Soldier.Stance; var side := 1.0;
		var t := 0.0; var seen := -1.0
		while t < 40.0:
			await ticks(6); t += 0.1; s.move = Vector2(side, 0) if d[3] > 0.0 else Vector2.ZERO; if int(t) % 8 == 0: side = 1.0 if int(t / 8.0) % 2 == 0 else -1.0
			if g.fresh.size() > 0: seen = t; break
		var lim: float = d[4]; check(seen >= 0.0 and seen < lim if lim < 9000.0 else seen < 0.0 or seen > 8.0, d[0], "seen after %.1f s" % seen); s.queue_free(); await _clear()

func t_aid() -> void:
	var g := ai.spawn_group("west", "squad", Vector3(0, 14, 0), 0.0, {"k": "stay"}); await secs(1.0); var o: Soldier = null; for m in g.members: if m.role not in ["medic", "leader"]: o = m
	o.hurt(0.55, Soldier.Part.LEG_L, null, Vector3.FORWARD, "bullet"); var br := o.bleed_rate(); check(br > 0.0, "bleeds", "%.4f" % br); var t := await until(func() -> bool: return o.bleed_rate() <= 0.0002, 60.0); check(t >= 0.0, "wound gets bandaged", "%.1f s" % t)
	o.knock_out(200.0); await ticks(5); check(o.unconscious, "knocked out"); t = await until(func() -> bool: return not o.unconscious, 90.0); check(t >= 0.0, "comrades wake him", "%.1f s" % t)

func t_armor() -> void:
	# one duel is partly luck, so up to three
	var fired := 0; var hurt := 0; var back := 0; var n := 0
	while n < 3 and (n == 0 or not (hurt and back)):
		n += 1; var g := ai.spawn_group("west", "at_team", Vector3(-160, 14, 172), 0.0, {"k": "garrison", "p": Vector3(-160, 14, 165), "r": 30.0}); await secs(12.0); var tk := ai.spawn_crewed("tank_east", "east", Vector3(-160, 14, 45), 0.0, {"k": "stay"}); var v := tk.vehicles[0]; var t := 0.0; var near := {}      # rocket -> how it passed the tank
		v.debug_log = func(k: String, sh: Ballistics.Shot, d: Dictionary) -> void: if ai.verbose and sh.ammo.cal > 60.0: print("      %s on the tank: %s" % [k, d])
		Ballistics.debug_hook = func(k: String, sh: Ballistics.Shot, _o: Dictionary) -> void:
			if k == "fire" and sh.by and sh.by.side == C.Side.WEST and sh.ammo.cal > 60.0: near[sh] = [Vector3.ZERO, "own error %.1f/%.1f deg, suppression %.2f, tank %.1f m/s, range %.0f" % [rad_to_deg(sh.by.brain.err.x), rad_to_deg(sh.by.brain.err.y), sh.by.suppression, v.linear_velocity.length(), sh.by.global_position.distance_to(v.global_position)]]
		while t < 150.0 and is_instance_valid(v) and not v.wrecked and up(g) > 0 and tk.vehicles.size():
			await get_tree().physics_frame; t += 1.0 / 60.0
			for sh: Ballistics.Shot in near.keys():
				var dir := sh.vel.normalized(); var c := v.global_position + Vector3(0, 1.1, 0) - sh.pos; var al := c.dot(dir)
				if al > 0.0 and not sh.dead: var m := dir * al - c; near[sh][0] = Vector3(m.dot(dir.cross(Vector3.UP).normalized()), m.y, 0); continue
				if ai.verbose: print("      rocket passed %.1f m right, %.1f m above the middle: %s" % [near[sh][0].x, near[sh][0].y, near[sh][1]])
				near.erase(sh)
		Ballistics.debug_hook = Callable(); print("    duel %d, %.0f s: tank hull %.2f wrecked %s crew %d; team %d/%d; %s %s" % [n, t, v.hull, v.wrecked, v.crew_count(), up(g), g.start_n, g.tallies, tk.tallies])
		if g.tallies.has("rockets") or v.wrecked: fired += 1
		if v.hull < 0.99 or v.wrecked or v.comp.engine < 0.9 or v.comp.track_l < 0.9 or v.comp.track_r < 0.9 or v.crew_count() < 3: hurt += 1
		if tk.tallies.has("shells") or up(g) < 4: back += 1
		await _clear()
	check(fired >= n - 1, "team fires at the tank", "in %d of %d duels" % [fired, n]); check(hurt > 0, "tank gets hurt", "in %d of %d" % [hurt, n]); check(back > 0, "tank shoots back", "in %d of %d" % [back, n])

func t_statics() -> void:
	var g := ai.spawn_group("east", "squad", Vector3(0, 14, 0), 0.0, {"k": "guard", "p": Vector3(0, 14, 0)}); var gun := world.spawn_vehicle("static_hmg_east", Vector3(12, 14, -6), 0.0, ""); await secs(1.0); var a := ai.spawn_group("west", "fireteam", Vector3(10, 14, -210), PI, {"k": "attack", "p": Vector3(0, 14, 0)})
	var t := await until(func() -> bool: return gun.crew_count() > 0, 60.0); check(t >= 0.0, "somebody mans the heavy machine gun", "%.1f s" % t); var n0: int = gun.turrets[0].mount().total(); await secs(35.0); check(gun.turrets[0].mount().total() < n0 or up(a) == 0, "and fires it", "%d rounds" % (n0 - gun.turrets[0].mount().total())); print("    ", g.tallies, a.tallies, " attackers up ", up(a))

func t_ride() -> void:
	var from := Vector3(-300, 14, 215); var rd := world.roads.nearest(Vector3(-250, 14, 100), 400.0); var p0: Vector2 = rd.p; print("    road at ", p0); var v := world.spawn_vehicle("truck_transport", world.ground(Vector3(p0.x + 5.0, 0, p0.y)), 0.0, ""); var g := ai.spawn_group("east", "squad", v.global_position + Vector3(9, 0, 4), 0.0); g.adopt(v); await secs(0.5); var goal := Vector3(420, 14, -90)
	g.give({"k": "attack", "p": goal, "r": 20.0}); var t := await until(func() -> bool: return v.crew_count() >= 6, 60.0); check(t >= 0.0, "squad boards the truck", "%.1f s, %d aboard" % [t, v.crew_count()]); var top := 0.0; var el := 0.0; var off := 0.0; var on := 0.0
	while el < 170.0 and C.flat(v.global_position - goal).length() > 45.0 and not g.ride.get("off", false):
		await secs(1.0); el += 1.0; top = maxf(top, v.linear_velocity.length()); on += 1.0; if world.data.road_dist(v.global_position.x, v.global_position.z) > 3.0: off += 1.0
		if ai.verbose and int(el) % 5 == 0: var c := ai.crew_of(v); print("    %3.0f s %s speed %.1f way %.0f/%.0f mode %s slow %.1f thr %.2f st %.2f hull %.2f" % [el, v.global_position.round(), v.drive.speed, c.way, c.total, c.mode, c.slow, v.drive.throttle, v.drive.steer, v.hull])
	check(C.flat(v.global_position - goal).length() < 60.0, "drives there", "%.0f s, %.0f m short, top %.1f m/s, off road %.0f%%, hull %.2f" % [el, C.flat(v.global_position - goal).length(), top, off / maxf(on, 1.0) * 100.0, v.hull]); check(v.hull > 0.9, "without wrecking the truck", "%.2f" % v.hull)
	await secs(14.0); check(v.crew_count() <= 1, "men dismount at the end", "%d still aboard" % v.crew_count())

func t_guns() -> void:
	for d: Array in [["mrap_hmg", "west", "east", 260.0], ["apc_wheeled", "east", "west", 320.0], ["ifv_west", "west", "east", 420.0], ["tank_west", "west", "east", 500.0], ["static_hmg", "west", "east", 280.0], ["spaag", "east", "west", 320.0]]:
		var g := ai.spawn_crewed(d[0], d[1], Vector3(-100, 14, 0), -PI / 2, {"k": "stay"}); var t := ai.spawn_group(d[2], "fireteam", Vector3(-100 + float(d[3]), 14, 0), PI / 2, {"k": "stay"}); await secs(0.3); var n0 := 0; for u in g.vehicles[0].turrets: for m in u.mounts: n0 += m.total()
		if args.has("only") and args.only != d[0]: await _clear(); continue
		if ai.verbose:
			for i in 12:
				await secs(5.0); if g.vehicles.is_empty(): break
				var c := ai.crew_of(g.vehicles[0]); for q in c.guns: print("   %2d s  up %d  gun %s vis %s c %s err %s shots %d burst %d on %.1f line %s rounds %d fresh %d state %s" % [i * 5 + 5, up(t), q.t.mount().id, q.vis, (q.c.o.name if q.c else "-"), q.err, q.shots, q.burst, q.on, q.line_ok, q.t.mount().total(), g.fresh.size(), g.state], "  men: ", t.members.map(func(m: Soldier) -> String: return "%s %.0f %s" % [Soldier.Stance.keys()[m.stance], m.global_position.distance_to(g.center), m.global_position.round()]))
		var tm := await until(func() -> bool: return up(t) == 0, 60.0); var n1 := 0; if g.vehicles.size(): for u in g.vehicles[0].turrets: for m in u.mounts: n1 += m.total()
		var fled := C.flat(t.center - Vector3(-100 + float(d[3]), 14, 0)).length(); check(up(t) <= 1 or up(t) <= 3 and fled > 35.0, "%s crew beats a fire team at %.0f m or drives it off" % [d[0], d[3]], "%.0f s, %d rounds, %d left, %.0f m further away" % [tm, n0 - n1, up(t), fled]); await _clear()

func t_duel() -> void:
	for d: Array in [["tank_west", "tank_east", 700.0], ["ifv_west", "tank_east", 800.0], ["static_at", "tank_east", 700.0], ["spaag", "heli_attack_west", 900.0]]:
		var fa := "west" if d[0] != "spaag" else "east"; var fb := "east" if fa == "west" else "west"; var a := ai.spawn_crewed(d[0], fa, Vector3(-300, 14, -20), -PI / 2, {"k": "stay"}); var b := ai.spawn_crewed(d[1], fb, Vector3(-300 + float(d[2]), 14, 20), PI / 2, {"k": "stay" if d[1] != "heli_attack_west" else "cas", "p": Vector3(-300, 14, 0)}); var va := a.vehicles[0]; var vb := b.vehicles[0]
		var t := await until(func() -> bool: return not is_instance_valid(va) or va.wrecked or not is_instance_valid(vb) or vb.wrecked or up(a) == 0 or up(b) == 0, 100.0); check(t >= 0.0, "%s against %s ends" % [d[0], d[1]], "%.0f s; %s hull %.2f crew %d %s; %s hull %.2f crew %d %s" % [t, d[0], va.hull, up(a), a.tallies, d[1], vb.hull, up(b), b.tallies]); await _clear()

func t_heli() -> void:
	for id: String in ["heli_attack_west", "heli_light_armed", "heli_transport_west"]:
		var g := ai.spawn_crewed(id, "west", Vector3(-220, 14, -120), -PI / 2, {"k": "cas", "p": Vector3(300, 14, 0), "t": 200.0}); var e := ai.spawn_group("east", "squad", Vector3(300, 14, 0), PI / 2, {"k": "stay"}); var v := g.vehicles[0]; var t := 0.0; var low := 999.0; var air_t := 0.0; await secs(0.5); var n0 := _rounds(v)
		while t < 170.0 and up(e) > 0 and not v.wrecked:
			await secs(1.0); t += 1.0; if v.altitude() > 5.0: air_t += 1.0; low = minf(low, v.altitude()) if air_t > 12.0 else low
			if ai.verbose and int(t) % 5 == 0: var p := ai.crew_of(v).pilot; print("    %3.0f s %s alt %.0f speed %.0f mode %s enemies %d hull %.2f rounds %d" % [t, v.global_position.round(), v.altitude(), v.linear_velocity.length(), p.mode, up(e), v.hull, n0 - _rounds(v)])
		check(air_t > 20.0, "%s takes off and flies" % id, "%.0f s" % air_t); check(not v.wrecked, "%s survives rifles" % id, "hull %.2f" % v.hull); check(low > 8.0, "%s keeps clear of the ground" % id, "lowest %.0f m" % low); check(n0 - _rounds(v) > 20, "%s shoots" % id, "%d rounds" % (n0 - _rounds(v))); check(up(e) <= 5, "%s hurts them" % id, "%d of 8 left after %.0f s, %s" % [up(e), t, g.tallies]); await _clear()

func _rounds(v: Vehicle) -> int:
	var n := 0; if not is_instance_valid(v): return 0
	for u in v.turrets: for m in u.mounts: n += m.total()
	if v.pilot_gun: for m in v.pilot_gun.mounts: n += m.total()
	return n

func t_insert() -> void:
	for id: String in ["heli_transport_east", "heli_light"]:
		var fac := "east" if id.ends_with("east") else "west"; var g := ai.spawn_crewed(id, fac, Vector3(-220, 14, -120), -PI / 2, {"k": "insert", "p": Vector3(330, 14, 40), "then": {"k": "move", "p": Vector3(400, 14, -60)}}, ["leader", "rifleman", "rifleman", "medic"]); g.orders.append({"k": "rtb"}); var v := g.vehicles[0]; var pg := g.passengers; await secs(0.5); check(pg.members.size() == 4, "%s: four passengers" % id, str(pg.members.size())); var t := 0.0
		while t < 170.0 and not g.tallies.has("home"):
			await secs(1.0); t += 1.0; if ai.verbose and int(t) % 5 == 0: var p := ai.crew_of(v).pilot; print("    %3.0f s %s alt %.1f speed %.0f vy %.1f mode %s order %s on foot %d" % [t, v.global_position.round(), v.altitude(), C.flat(v.linear_velocity).length(), v.linear_velocity.y, p.mode, g.order().get("k", "-"), pg.on_foot()])
			if t > 150.0: break
		check(g.tallies.has("inserted"), "%s lands and drops the men" % id, str(g.tallies)); check(pg.on_foot() == 4, "all four on their feet", "%d" % pg.on_foot()); check(g.tallies.has("home"), "%s flies home and lands" % id, "%.0f s, %s hull %.2f" % [t, v.global_position.round(), v.hull]); check(v.hull > 0.95, "no scratches", "%.2f" % v.hull); await _clear()

func t_plane() -> void: await _jet("jet_cas_west", "apc_wheeled")
func t_plane2() -> void: await _jet("jet_cas_east", "mrap_hmg")
func t_plane3() -> void: await _jet("plane_light", "truck_open")

func _jet(id: String, prey: String) -> void:
	var fac := "east" if id.ends_with("east") else "west"; var foe := "east" if fac == "west" else "west"; var g := ai.spawn_crewed(id, fac, Vector3(-440, 14.2, -250), -PI / 2, {"k": "cas", "p": Vector3(200, 14, 200), "t": 100.0}); g.orders.append({"k": "rtb"}); var eg := ai.spawn_crewed(prey, foe, Vector3(100, 14, 60), 0.0, {"k": "stay"}); var sq := ai.spawn_group(foe, "fireteam", Vector3(240, 14, 230), 0.0, {"k": "stay"}); var e := eg.vehicles[0]; var v := g.vehicles[0]; var t := 0.0; var low := 999.0; var up_ := -1.0; await secs(0.5); var n0 := _rounds(v)
	while t < 330.0 and not v.wrecked:
		await secs(1.0); t += 1.0; if up_ < 0.0 and v.altitude() > 30.0: up_ = t
		var p := ai.crew_of(v).pilot; if up_ > 0.0 and p.mode not in ["final", "down", "rest", "approach"]: low = minf(low, v.altitude())
		if ai.verbose and int(t) % 5 == 0: print("    %3.0f s %s alt %.0f speed %.0f vy %.0f mode %s thr %.2f rounds %d prey %s men %d hull %.2f" % [t, v.global_position.round(), v.altitude(), v.linear_velocity.length(), v.linear_velocity.y, p.mode, v.drive.throttle, n0 - _rounds(v), "dead" if e.wrecked else "%.2f" % e.hull, up(sq), v.hull])
		if g.tallies.has("home"): break
	check(up_ > 0.0, "%s takes off" % id, "%.0f s" % up_); check(not v.wrecked, "%s stays in one piece" % id, "lowest %.0f m, hull %.2f" % [low, v.hull])
	if id != "plane_light": check(n0 - _rounds(v) > 0, "%s attacks" % id, "%d rounds, runs %d, %s" % [n0 - _rounds(v), ai.crew_of(v).pilot.runs, g.tallies]); check(e.wrecked or e.hull < 0.7 or up(sq) < 3 or up(eg) < 2, "%s hurts them" % id, "%s %s, %d of 4 men left" % [prey, "dead" if e.wrecked else "%.2f" % e.hull, up(sq)])
	check(g.tallies.has("home"), "%s lands again" % id, "%.0f s mode %s at %s hull %.2f" % [t, ai.crew_of(v).pilot.mode, v.global_position.round(), v.hull])

func t_sleep() -> void:
	var g := ai.spawn_group("east", "patrol", Vector3(300, 14, 0), 0.0, {"k": "patrol", "pts": [Vector3(300, 14, -200), Vector3(-200, 14, -150)]}); await secs(2.0); world.cam_pos = Vector3(4000, 30, 0); var t := await until(func() -> bool: return g.asleep, 25.0); check(t >= 0.0, "sleeps when nobody is near", "%.1f s" % t); var p := g.center; await secs(30.0); check(g.center.distance_to(p) > 25.0, "still moves on paper", "%.0f m" % g.center.distance_to(p))
	world.cam_pos = Vector3(0, 30, 0); t = await until(func() -> bool: return not g.asleep, 10.0); check(t >= 0.0, "wakes up when somebody comes", "%.1f s" % t); await secs(1.0); check(far_apart(g) < 20.0, "in one bunch", "%.1f m" % far_apart(g)); await secs(8.0); check(g.leader.anim_velocity.length() > 0.5 or g.order().get("rest", 0.0) > Game.time, "and walks on", "%.1f m/s" % g.leader.anim_velocity.length())

func t_perf() -> void:
	for i in 7: ai.spawn_group("west", "squad", Vector3(-200, 14, -180 + i * 50), -PI / 2, {"k": "attack", "p": Vector3(150, 14, -180 + i * 50)}); ai.spawn_group("east", "squad", Vector3(150, 14, -180 + i * 50), PI / 2, {"k": "guard"})
	var t0 := Time.get_ticks_usec(); var worst := 0
	for k in 8: var a := Time.get_ticks_usec(); await secs(5.0); var ms := (Time.get_ticks_usec() - a) / 300000.0; print("    %d men, %.1f ms per tick; think %.0f steer %.0f group %.0f crew %.0f us" % [world.soldiers.size(), ms, ai.stats.think_us, ai.stats.steer_us, ai.stats.group_us, ai.stats.crew_us])
	check(true, "ran", "%.1f s" % ((Time.get_ticks_usec() - t0) / 1e6))

## Trace of one gun run (debugging aid)
func t_run() -> void:
	var g := ai.spawn_crewed("heli_light_armed", "west", Vector3(-220, 14, -120), -PI / 2, {"k": "cas", "p": Vector3(300, 14, 0), "t": 200.0}); var e := ai.spawn_group("east", "squad", Vector3(300, 14, 0), PI / 2, {"k": "stay"}); var v := g.vehicles[0]; await secs(0.5); var p := ai.crew_of(v).pilot; var n0 := _rounds(v)
	for i in 160:
		await ticks(20); if p.mode != "run": continue
		var pit := rad_to_deg(asin(-v.global_basis.z.y)); var hit := v.pilot_gun.impact_point(); var to := p.tp - v.global_position; print("    %5.1f d %4.0f alt %3.0f v %4.1f pitch %5.1f need %5.1f yawerr %5.1f miss %5.1f gun %s trig %s rounds %d stick %.2f,%.2f" % [i / 3.0, C.flat(to).length(), v.altitude(), C.flat(v.linear_velocity).length(), pit, rad_to_deg(atan2(to.y, C.flat(to).length())), rad_to_deg(angle_difference(C.yaw_of(-v.global_basis.z), C.yaw_of(to))), C.flat(hit - p.tp).length() if hit != Vector3.INF else -1.0, v.pilot_gun.mount().id, v.pilot_gun.trigger, n0 - _rounds(v), v.drive.stick.x, v.drive.stick.y])
	print("    enemies left ", up(e)); check(true, "traced")

## Trace of a jet's attack circuits (debugging aid)
func t_strafe() -> void:
	var id: String = args.get("id", "jet_cas_west"); var fac := "west" if id.ends_with("west") else "east"; var foe := "east" if fac == "west" else "west"; var g := ai.spawn_crewed(id, fac, Vector3(-440, 14.2, -250), -PI / 2, {"k": "cas", "p": Vector3(200, 14, 200), "t": 400.0}); var e := world.spawn_vehicle("truck_transport", Vector3(100, 14, 60), 0.0, ""); ai.crew_vehicle(e, foe, {"k": "stay"}); var v := g.vehicles[0]; await secs(0.5); var p := ai.crew_of(v).pilot; var n0 := _rounds(v)
	for i in int(float(args.get("t", 200)) * 3.0):
		await ticks(20); if p.mode not in ["run", "line"] or p.mode == "line" and i % 6 != 0 or p.tgt == null or v.wrecked: continue
		var b := v.global_basis; var hit := v.pilot_gun.impact_point(); var to := p.tp - v.global_position; print("    %5.1f %s d %4.0f alt %3.0f v %4.0f pitch %5.1f bank %5.1f need %5.1f yawerr %6.1f slip %5.1f miss %6.1f tgt %s age %.0f gun %s trig %s rounds %d" % [i / 3.0, p.mode, C.flat(to).length(), v.altitude(), v.linear_velocity.length(), rad_to_deg(asin(-b.z.y)), rad_to_deg(atan2(-b.x.y, b.y.y)), rad_to_deg(atan2(to.y, C.flat(to).length())), rad_to_deg(angle_difference(C.yaw_of(-b.z), C.yaw_of(to))), rad_to_deg(angle_difference(C.yaw_of(-b.z), C.yaw_of(v.linear_velocity))), C.flat(hit - p.tp).length() if hit != Vector3.INF else -1.0, p.tgt.kind, p.tgt.age(), v.pilot_gun.mount().id, v.pilot_gun.trigger, n0 - _rounds(v)])
	print("    truck ", "dead" if e.wrecked else "%.2f" % e.hull); check(true, "traced")

## The shooting range: how many rounds and seconds until the first hit on a man who just stands there (or a parked vehicle, seen from the side)?
func t_marks() -> void:
	# role, range, vehicle, then the share of trials that must and may end with a hit within a minute
	var rows := [["rifleman", 50.0, "", 0.5, 1.0], ["rifleman", 100.0, "", 0.3, 1.0], ["rifleman", 200.0, "", 0.05, 0.8], ["rifleman", 300.0, "", 0.0, 0.4], ["autorifle", 150.0, "", 0.1, 0.9], ["marksman", 300.0, "", 0.15, 0.9], ["sniper", 450.0, "", 0.1, 0.9], ["shotgun", 25.0, "", 0.6, 1.0], ["at", 60.0, "tank_west", 0.8, 1.0], ["at", 120.0, "tank_west", 0.6, 1.0], ["at", 200.0, "tank_west", 0.1, 0.8], ["at", 120.0, "truck_open", 0.3, 1.0]]
	var n := int(args.get("n", "8")); var only: String = args.get("row", "")
	for r: Array in rows:
		if only != "" and r[0] != only: continue
		var hits := 0; var rounds := []; var times := []; var first := 0
		for i in n:
			var o := Vector3(-300, 14, 0); var tp := o + Vector3(r[1], 0, 0); var tg: Node3D; var st := {"hit": false, "shots": 0, "t0": -1.0}; var near := {}
			if r[2] == "": var m := soldier("west", "rifleman", tp, PI / 2); m.brain = null; tg = m
			else: var v := world.spawn_vehicle(r[2], tp, 0.0); var m := soldier("west", "crew", tp + Vector3(0, 0, 6)); m.brain = null; v.board(m, 0); tg = v; v.debug_log = func(_k: String, sh: Ballistics.Shot, _d: Dictionary) -> void: if sh.by and sh.by.side == C.Side.EAST and sh.ammo.cal > 60.0: st.hit = true
			var g := ai.spawn_group("east", [r[0]], o, -PI / 2, {"k": "stay"}); var man := g.members[0]; man.skill = float(args.get("skill", "0.5"))
			Ballistics.debug_hook = func(k: String, sh: Ballistics.Shot, d: Dictionary) -> void:
				if sh.by != man or r[2] != "" and sh.ammo.cal < 60.0: return
				if k == "fire": st.shots += 1; st.t0 = Game.time if st.t0 < 0.0 else st.t0
				if k == "fire" and r[2] != "": near[sh] = [Vector3.ZERO, "own error %.1f/%.1f deg, aim %s, stance %d, lean %.1f" % [rad_to_deg(man.brain.err.x), rad_to_deg(man.brain.err.y), (man.brain.point - tg.global_position).snappedf(0.1), man.stance, man.lean]]
				if k in ["hit", "armor"] and d.target == tg: st.hit = true
			var t := 0.0
			while t < 60.0 and (not st.hit or not near.is_empty()) and is_instance_valid(tg):
				await get_tree().physics_frame; t += 1.0 / 60.0
				for sh: Ballistics.Shot in near.keys():
					var dir := sh.vel.normalized(); var c := tg.global_position + Vector3(0, 1.1, 0) - sh.pos; var al := c.dot(dir)
					if al > 0.0 and not sh.dead: var m := dir * al - c; near[sh][0] = Vector3(m.dot(dir.cross(Vector3.UP).normalized()), m.y, al); continue
					if ai.verbose: print("       %s rocket %.1f m right, %.1f m above the middle, %.0f m short%s: %s" % [sh.id, near[sh][0].x, near[sh][0].y, near[sh][0].z, " (gone)" if sh.dead else "", near[sh][1]])
					near.erase(sh)
				if args.has("steps") and int(t * 60.0) % 120 == 0: var b := man.brain; print("      %4.1f s %s %s plan %s job %s phase %s: target %s vis %s, %s rounds %d, shoot %s line %s aiming %s on %.2f burst %d, supp %.2f stance %d at %.0f m, shots %d" % [t, g.state, man.task, g.plan.k, b.job.get("k", "?"), b.phase, b.tgt.kind if b.tgt else "-", b.vis, man.weapon.id if man.weapon else "-", man.weapon.rounds if man.weapon else 0, b.shoot, b.line_ok, man.aiming, b.on, b.burst, man.suppression, man.stance, man.global_position.distance_to(tg.global_position), st.shots])
			if ai.verbose: print("     trial %d: hit %s, shots %d, last error %.1f/%.1f deg, %s, launchers %s, noticed %s, stood %.0f m away" % [i, st.hit, st.shots, rad_to_deg(man.brain.err.x) if is_instance_valid(man) and man.brain else 0.0, rad_to_deg(man.brain.err.y) if is_instance_valid(man) and man.brain else 0.0, g.state, man.inv.launcher.id + " %d" % man.inv.launcher.rounds if man.inv.launcher else "-", not g.fresh.is_empty(), man.global_position.distance_to(tp)])
			if st.hit: hits += 1; rounds.append(st.shots); times.append(Game.time - st.t0); if st.shots == 1: first += 1
			Ballistics.debug_hook = Callable(); if is_instance_valid(tg): tg.queue_free()
			await _clear(); for b: Soldier in world.soldiers.duplicate(): if is_instance_valid(b): b.queue_free()
			await ticks(3)
		rounds.sort(); times.sort(); print("    %-10s %4.0f m %-10s hit in %d of %d, first shot %d, median %s rounds and %.1f s" % [r[0], r[1], r[2], hits, n, first, rounds[rounds.size() / 2] if rounds.size() else "-", times[times.size() / 2] if times.size() else -1.0])
		check(hits >= n * float(r[3]) - 0.01 and hits <= n * float(r[4]) + 0.01, "%s hits as often as he should at %.0f m%s" % [r[0], r[1], " (%s)" % r[2] if r[2] != "" else ""], "%d of %d, wanted %.0f to %.0f" % [hits, n, n * float(r[3]), n * float(r[4])])
