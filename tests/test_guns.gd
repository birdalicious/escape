extends BaseTest
## Every mounted weapon: the gunner boards, lays the gun, fires, hits, reloads. Parts: direct, missile, arty, air.

var hits := {}         # weapon owner -> [offsets]
var booms := {}

func ids(k: Array) -> Array:
	var a: Array = (args.id as String).split(",") if args.has("id") else VDB.ids(k)
	return a.filter(func(i: String) -> bool: return VDB.get_def(i).kind in k and ResourceLoader.exists(VDB.get_def(i).path))

func board(p: Vector3, z: float) -> StaticBody3D:
	var b := StaticBody3D.new(); b.collision_layer = C.L_WORLD; var c := CollisionShape3D.new(); var s := BoxShape3D.new(); s.size = Vector3(1.0, 16, z); c.shape = s; b.add_child(c); world.add_child(b); b.global_position = p; return b

func crew(v: Vehicle, i: int, faction := "") -> Soldier:
	var s := soldier(faction if faction != "" else ["west", "east", "guer", "civ"][v.side], "crew", v.global_position + Vector3(4, 0, 4)); s.brain = null; s.is_human = true
	if not v.board(s, i): print("   cannot board ", v.id, " seat ", i)
	return s

func run() -> void:
	await load_world(); var p: String = args.get("part", "")
	Ballistics.debug_hook = func(ev: String, s: Object, d: Variant) -> void:
		if s.launcher == null: return
		var k: int = s.launcher.get_instance_id()
		if ev in ["impact", "boom"]:
			if s.bounces > 0: return
			if not hits.has(k): hits[k] = []
			hits[k].append(d.point)
	if p in ["", "direct"]: await direct()
	if p in ["", "missile"]: await missile()
	if p in ["", "arty"]: await arty()
	if p == "far": await far()
	if p in ["", "air"]: await air()
	Ballistics.debug_hook = Callable()

func direct() -> void:
	var jobs := []
	for id: String in ids(["wheeled", "tracked", "heli", "static"]):
		var d := VDB.get_def(id); if d.turrets.is_empty(): continue
		for si in d.seats.size():
			var ti: int = d.seats[si].turret; if ti < 0: continue
			for wi in d.turrets[ti].weapons.size():
				var w: Dictionary = DB.WEAPONS[d.turrets[ti].weapons[wi]]; if w.get("arty", false) or w.has("lock") or DB.AMMO[w.feed[0][0]].has("guide"): continue
				jobs.append([id, si, ti, wi])
	var n := 6; var b := 0
	while b < jobs.size():
		var run_ := []
		for i in range(b, mini(b + n, jobs.size())):
			var j: Array = jobs[i]; var z := -250.0 + (i - b - 2.5) * 26.0; var td: Dictionary = VDB.get_def(j[0]).turrets[j[2]]; var side_yaw: float = 90.0 * td.get("side", 0)         # door guns look sideways
			var v := world.spawn_vehicle(j[0], world.ground(Vector3(-300, 0, z)), -PI / 2 - deg_to_rad(side_yaw)); var s := crew(v, j[1]); var t := v.turrets[j[2]]; t.sel = j[3]; var r := 500.0 if DB.AMMO[t.mount().ammo_id()].cal > 10.0 else 300.0
			if DB.AMMO[t.mount().ammo_id()].cal == 40.0: r = 300.0
			var target := Vector3(-300 + r, 14 + 5.0, z); board(target + Vector3(0.5, 0, 0), 14.0); t.range_m = r; run_.append([v, t, s, target, r, t.mount().total()])
		var tm := 0.0
		while tm < 6.0:
			await get_tree().physics_frame; tm += 1.0 / 60.0
			for q: Array in run_: q[1].aim_at(q[3])
		for q: Array in run_: check(q[1].on_target and q[1].sight_dir().angle_to(q[3] - q[1].sight_pos()) < 0.004, "%s %s lays on the target" % [q[0].id, q[1].mount().def.name], "error %.2f mrad, range %.0f" % [q[1].sight_dir().angle_to(q[3] - q[1].sight_pos()) * 1000.0, q[1].range_m])
		tm = 0.0
		while tm < 14.0:
			await get_tree().physics_frame; tm += 1.0 / 60.0
			for q: Array in run_: q[1].aim_at(q[3]); var single: bool = q[1].mount().def.get("single", false); q[1].trigger = (fmod(tm, 1.0) < 0.5) if single else tm < 2.0
		for q: Array in run_:
			var v: Vehicle = q[0]; var m: Mount = q[1].mount(); var used: int = q[5] - m.total(); var h: Array = hits.get(v.get_instance_id(), []); var c := Vector3.ZERO; var good := 0; var sp := 0.0
			for p: Vector3 in h: if absf(p.x - q[3].x) < 3.0: c += p; good += 1
			c /= maxf(1, good); for p: Vector3 in h: if absf(p.x - q[3].x) < 3.0: sp += (p - c).length_squared()
			sp = sqrt(sp / maxf(1, good)); var off := Vector2(c.z - q[3].z, c.y - q[3].y)
			check(used >= (2 if m.def.get("single", false) else 8) and good >= used * 0.85 and off.length() < 0.9 + sp * 0.6, "%s seat %s: %s hits at %.0f m" % [v.id, v.def.seats[v.occupants.find(q[2])].node, m.def.name, q[4]], "%d fired, %d hit, centre off (%.2f, %.2f) m, spread %.2f m, %d left, ready %d" % [used, good, off.x, off.y, sp, m.total(), m.ready()])
			v.queue_free()
		for c in world.get_children(): if c is StaticBody3D and c.get_child_count() == 1 and c.collision_layer == C.L_WORLD and c.get_script() == null and c != world.terrain.body: c.queue_free()
		hits.clear(); await ticks(3); b += n

## Guided missiles against a moving vehicle.
func missile() -> void:
	var jobs := []
	for id: String in ids(["wheeled", "tracked", "heli", "static"]):
		var d := VDB.get_def(id)
		for si in d.seats.size():
			var ti: int = d.seats[si].turret; if ti < 0: continue
			for wi in d.turrets[ti].weapons.size(): if DB.AMMO[DB.WEAPONS[d.turrets[ti].weapons[wi]].feed[0][0]].has("guide"): jobs.append([id, si, ti, wi])
	var b := 0
	while b < jobs.size():
		var run_ := []
		for i in range(b, mini(b + 4, jobs.size())):
			var j: Array = jobs[i]; var z := -300.0 + (i - b) * 34.0; var v := world.spawn_vehicle(j[0], world.ground(Vector3(-400, 0, z)), -PI / 2)
			if v.kind == "heli": v.freeze = true; v.global_position.y += 25.0
			var s := crew(v, j[1]); var t := v.turrets[j[2]]; t.sel = j[3]
			var e := world.spawn_vehicle("tank_east" if v.side == C.Side.WEST else "tank_west", world.ground(Vector3(350, 0, z + 14)), 0.0); var es := crew(e, 0, "east" if v.side == C.Side.WEST else "west"); es.is_human = true; e.drive.throttle = 0.25; run_.append([v, t, s, e, t.mount().total()])
		var tm := 0.0
		while tm < 17.0:
			await get_tree().physics_frame; tm += 1.0 / 60.0
			for q: Array in run_:
				if q[3].wrecked: continue
				q[1].aim_at(q[3].global_position + Vector3(0, 1.3, 0)); q[1].trigger = tm > 5.0 and tm < 5.2 or tm > 6.0 and tm < 6.2 and q[4] == q[1].mount().total()
		for q: Array in run_: var e: Vehicle = q[3]; check(e.hull < 0.75 or e.wrecked, "%s: %s hits a moving tank at %.0f m" % [q[0].id, q[1].mount().def.name, q[0].global_position.distance_to(e.global_position)], "hull %.2f%s, %d fired" % [e.hull, " wrecked" if e.wrecked else "", q[4] - q[1].mount().total()])
		for q: Array in run_: q[0].queue_free(); q[3].queue_free()
		await ticks(3); b += 4

func arty() -> void:
	for id: String in ids(["wheeled", "tracked", "static"]):
		var d := VDB.get_def(id); if not d.turrets or not d.turrets[0].optic.get("arty", false): continue
		var v := world.spawn_vehicle(id, world.ground(Vector3(-500, 0, -250)), -PI / 2); var gi := 0; for i in d.seats.size(): if d.seats[i].turret == 0: gi = i
		crew(v, gi); var t := v.turrets[0]; var reach := t.arty_reach(); print("  %s reach %.0f - %.0f m" % [id, reach.x, reach.y]); var fired := 0; await ticks(5)
		for dist: float in [420.0, 760.0, 1050.0]:
			var tp := world.ground(Vector3(-500 + dist, 0, -250)); var ok := t.lay_on(tp)
			if dist < reach.x * 0.98: check(not ok, id + " refuses a target inside its minimum range", "%.0f m" % dist); continue
			if not check(ok, id + " finds a firing solution at %.0f m" % dist): continue
			await until(func() -> bool: return t.laid() and t.mount().can_fire(), 40.0); hits.clear(); t.trigger = true; var shots := 1 if t.mount().def.get("single", false) else 6; var m0 := t.mount().total(); await until(func() -> bool: return m0 - t.mount().total() >= shots, 6.0); t.trigger = false; fired += m0 - t.mount().total(); var tof: float = t.lay.get("tof", 5.0)
			await secs(tof + 4.0); var h: Array = hits.get(v.get_instance_id(), []); var e := 0.0; for p: Vector3 in h: e = maxf(e, C.flat(p - tp).length())
			check(h.size() == shots and e < (14.0 if shots == 1 else 60.0), "%s hits at %.0f m" % [id, dist], "%d impacts, worst miss %.1f m, flight %.1f s, elevation %.0f, charge %d" % [h.size(), e, tof, rad_to_deg(t.lay.pitch), t.lay.charge])
		v.queue_free(); await ticks(3)

## Long shots over hills on the big map (run it @gloopnarus): rockets start at 5.5 km.
func far() -> void:
	var from := world.room(Vector3(-1282, 0, 682) + Vector3(330, 0, 120)); print("  firing from ", from.snappedf(1.0))
	for id: String in ids(["wheeled", "tracked", "static"]):
		var d := VDB.get_def(id); if not d.turrets or not d.turrets[0].optic.get("arty", false): continue
		var v := world.spawn_vehicle(id, from, -PI / 2); var gi := 0; for i in d.seats.size(): if d.seats[i].turret == 0: gi = i
		crew(v, gi); var t := v.turrets[0]; var reach := t.arty_reach(); await ticks(5)
		for k: float in [0.12, 0.45, 0.8]:
			var dist := lerpf(reach.x, minf(reach.y, 9500.0), k); var tp := Vector3.ZERO; var ok := false; var ang := 0.0; var blocked := 0
			for q in 60:
				ang = deg_to_rad(q * 6.0 + (30.0 if id != "truck_mlrs" else 0.0)); tp = world.ground(v.global_position + C.dir_from(ang, 0.0) * dist)
				if tp.y < 2.0 or absf(tp.x) > 7200.0 or absf(tp.z) > 7200.0 or id == "truck_mlrs" and absf(wrapf(ang + PI / 2, -PI, PI)) > 1.6: continue
				ok = not t.solve(tp).is_empty(); if ok: break
				if t.masked: blocked += 1
			if not ok: print("  no target for ", id, " at ", dist); continue
			if not check(t.lay_on(tp), id + " finds a firing solution at %.1f km" % (dist / 1000.0), "%.0f m higher or lower, %d others behind hills refused" % [tp.y - v.global_position.y, blocked]): continue
			await until(func() -> bool: return t.laid() and t.mount().can_fire(), 60.0); hits.clear(); var n := 1 if t.mount().def.get("single", false) else 8; t.trigger = true; var m0 := t.mount().total(); await until(func() -> bool: return m0 - t.mount().total() >= n, 10.0); t.trigger = false; var shots := m0 - t.mount().total()
			await until(func() -> bool: return (hits.get(v.get_instance_id(), []) as Array).size() >= shots, 120.0); var h: Array = hits.get(v.get_instance_id(), []); var c := Vector3.ZERO; var e := 0.0
			for p: Vector3 in h: c += p / maxf(1, h.size()); e = maxf(e, C.flat(p - tp).length())
			if args.has("v"):
				for p: Vector3 in h.slice(0, 2):
					var o := v.global_position; var u := C.flat(tp - o).normalized(); var x := C.flat(p - o).dot(u); print("     landed at ", p.snappedf(1.0), " ground ", snappedf(world.height_at(p.x, p.z), 0.1), ", ", snappedf(x, 1.0), " m along, ", snappedf(C.flat(p - o - u * x).length(), 1.0), " m aside, elevation ", snappedf(rad_to_deg(t.lay.pitch), 0.1), " charge ", t.lay.charge, "; ground along the way ", range(0, int(dist), 500).map(func(q: int) -> int: return int(world.height_at(o.x + u.x * q, o.z + u.z * q))))
			check(h.size() == shots and C.flat(c - tp).length() < 30.0 + dist * 0.012, "%s hits at %.1f km" % [id, dist / 1000.0], "%d of %d landed, middle %.0f m off, worst %.0f m, flight %.0f s" % [h.size(), shots, C.flat(c - tp).length(), e, t.lay.get("tof", 0.0)])
		v.queue_free(); await ticks(3)

## Pilot weapons from a hovering / flying aircraft held on a line.
func air() -> void:
	for id: String in ids(["heli", "plane"]):
		var d := VDB.get_def(id); if not d.has("pilot_weapons"): continue
		for wi in d.pilot_weapons.size():
			var w: Dictionary = DB.WEAPONS[d.pilot_weapons[wi]]; var v := world.spawn_vehicle(id, Vector3(-500, 60, -250), -PI / 2); v.freeze_mode = RigidBody3D.FREEZE_MODE_KINEMATIC; v.freeze = true; var s := crew(v, 0); var t := v.pilot_gun; t.sel = wi; var n0 := t.mount().total(); hits.clear()
			if w.has("lock"):
				var air_t: bool = w.lock == "air"; var e := world.spawn_vehicle("heli_transport_west" if v.side == C.Side.EAST else "heli_transport_east", Vector3(500, 75, -250), PI) if air_t else world.spawn_vehicle("tank_west" if v.side == C.Side.EAST else "tank_east", world.ground(Vector3(350, 0, -250)), 0.0); var es := crew(e, 0, "west" if v.side == C.Side.EAST else "east"); es.is_human = true; if air_t: e.freeze = true; e.drive.spool = 1.0
				v.look_at_from_position(v.global_position, e.global_position + Vector3(0, 1, 0)); var got := await until(func() -> bool: return t.locked(), 8.0); check(got > 0.0, "%s: %s locks on" % [id, w.name], "%.1f s" % got); t.trigger = true; await secs(0.2); t.trigger = false; await secs(9.0); check(e.hull < 0.8 or e.wrecked, "%s: %s hits its target" % [id, w.name], "hull %.2f" % e.hull); e.queue_free()
			elif w.get("bomb", false):
				v.freeze = false; v.linear_velocity = Vector3(100, 0, 0); v._pv = v.linear_velocity; v.drive.ready(); await ticks(3); var ip := t.impact_point(); t.trigger = true; await ticks(3); t.trigger = false; v.freeze = true; v.global_position.y = 400.0; await secs(6.0); var h: Array = hits.get(v.get_instance_id(), []); check(h.size() == 1 and C.flat(h[0] - ip).length() < 14.0, "%s: bomb falls where the sight says" % id, "%d impacts, %.1f m off, %.0f m ahead" % [h.size(), C.flat(h[0] - ip).length() if h else -1.0, ip.x + 500.0])
			else:
				var tp := Vector3(100, 14, -250); v.look_at_from_position(v.global_position, tp); await ticks(3); tp = t.impact_point(); t.trigger = true; await secs(1.0); t.trigger = false; await secs(5.0); var h: Array = hits.get(v.get_instance_id(), []); var c := Vector3.ZERO; for p: Vector3 in h: c += p
				c /= maxf(1, h.size()); check(h.size() >= (n0 - t.mount().total()) * 0.9 and n0 - t.mount().total() > 3 and C.flat(c - tp).length() < 25.0, "%s: %s" % [id, w.name], "%d fired, %d landed, centre %.0f m from the predicted impact" % [n0 - t.mount().total(), h.size(), C.flat(c - tp).length()])
			v.queue_free(); await ticks(3)
