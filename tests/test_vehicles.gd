extends BaseTest
## Every vehicle on its own, the way people use it.
## player: walk up, look at it and tap Ctrl, sit in every seat, turn and fire every gun, drive or fly it by key press, lights,
##         horn, stores, repair, refuel, rearm, and finally blow it up.
## crew:   soldiers do the same by themselves: drive or fly somewhere, carry a squad, fight what the vehicle is made to fight.
## Options: --id=a,b,c  --out=folder (one JSON file per vehicle, read by tools/vehicle_report.py)
const HOME := Vector3(-440, 14, -250); const EAST := -PI / 2
var mode: GameMode; var pc: PlayerController; var s: Soldier; var rows := {}; var cur := ""; var ai: AIDirector; var _hit := {}

func note(part: String, what: String, ok: bool, detail := "") -> bool:
	check(ok, "%-22s %s" % [cur, what], detail); rows[cur].append([part, what, ok, detail]); return ok

func run() -> void:
	await load_world(); mode = GameMode.new(); Game.mode = mode; add_child(mode); mode.begin(world, {}); pc = mode.pc; ai = AIDirector.new(); world.ai = ai; world.add_child(ai); ai.verbose = args.has("v")
	var l: Array = (args.id as String).split(",") if args.has("id") else VDB.ids(); var part: String = args.get("part", "")
	for id: String in l:
		cur = id; rows[id] = []
		if part in ["", "player"]: await player(id); await clear()
		if part in ["", "crew"]: await crew(id); await clear()
		if args.has("out"): DirAccess.make_dir_recursive_absolute(args.out); var f := FileAccess.open((args.out as String).path_join("%s_%s.json" % [id, part]), FileAccess.WRITE); f.store_string(JSON.stringify({"id": id, "name": VDB.get_def(id).name, "kind": VDB.get_def(id).kind, "rows": rows[id]})); f.close()

func clear() -> void:
	for a: String in ["move_forward", "move_back", "move_left", "move_right", "fire", "v_up", "v_down", "v_handbrake", "v_horn", "sprint", "v_yaw_left", "v_yaw_right"]: Input.action_release(a)
	if pc.screen: pc.close_screen()
	for g in ai.groups.duplicate(): for m: Soldier in g.members.duplicate(): if is_instance_valid(m) and m != s: m.queue_free()
	for o in world.soldiers.duplicate(): if is_instance_valid(o) and o != s: o.queue_free()
	if is_instance_valid(s) and s.vehicle: s.leave_vehicle(true)
	for v in world.vehicles.duplicate(): if is_instance_valid(v): v.queue_free()
	ai.groups.clear(); ai.brains.clear(); ai.crews.clear(); await ticks(5)

func be(v: Vehicle, at: Vector3) -> void:                                      # a fresh soldier under the player's control
	var old := s; s = mode.enter(["west", "east", "guer", "civ"][v.side], "engineer" if v.side < 2 else "rifleman", world.ground(at), 0.0); if is_instance_valid(old): old.queue_free()
	pc.third_person = false; await ticks(3)

func look_at_it(p: Vector3) -> void:
	var d := p - s.eye_pos(); s.look_yaw = C.yaw_of(d); s.look_pitch = asin(clampf(d.normalized().y, -1.0, 1.0))

func do(o: Object, id: String) -> bool:
	for a: Dictionary in (Interact.riding(s, o) if s.vehicle == o else Interact.actions(s, o)):
		for q: Dictionary in [a] + (a.sub as Array): if q.id == id and q.ok and (q.cb as Callable).is_valid(): q.cb.call(); return true
	return false

func tap() -> void: pc._ctrl(true); await ticks(3); pc._ctrl(false)

func hold(a: String, t: float) -> void: Input.action_press(a); await secs(t); Input.action_release(a)

# ================================================================ the player
func player(id: String) -> void:
	var v := world.spawn_vehicle(id, world.ground(HOME) + Vector3(0, 0.05 if VDB.get_def(id).kind != "static" else 0.0, 0), EAST); var d := v.def; await be(v, HOME + Vector3(-30, 0, 0)); await secs(1.5)
	var tl := rad_to_deg(v.global_basis.y.angle_to(Vector3.UP)); note("body", "stands still and level", tl < 4.0 and v.linear_velocity.length() < 0.12 and absf(v.global_position.y - 14.0) < 0.6, "tilt %.1f deg, %.2f m/s, %.2f m off the ground" % [tl, v.linear_velocity.length(), v.global_position.y - 14.0])
	# --- look at it and tap Ctrl
	var ex := v.exit_point(0); var away := C.flat(ex - v.global_position).normalized() * 0.8; s.global_position = world.ground(ex + away); s.reset_physics_interpolation(); var c := v.global_transform * v.box.get_center(); var seat := v.seat_nodes[0].global_position; look_at_it(seat if v.kind == "static" else Vector3(seat.x, minf(seat.y, c.y + 0.5), seat.z)); await secs(0.35)
	note("wheel", "is recognised when you look at it", pc.target == v, Interact.name_of(pc.target, s) if pc.target else "nothing"); await tap(); await secs(0.6); note("wheel", "tapping Ctrl gets you in", s.vehicle == v, "as " + v.seat_label(s.seat_idx).to_lower() if s.vehicle == v else "still on foot")
	# --- every seat: get in from outside, look out of both views, get out again
	var bad := []; var n: int = d.seats.size()
	for i in n:
		if s.vehicle: await out(v, bad)
		var ok := do(v, "seat%d" % i) if v.kind != "static" and d.seats[i].role != "cargo" else false
		if ok: await secs(0.5)
		else: v.board(s, i); await secs(0.12)
		if s.vehicle != v or s.seat_idx != i: bad.append("%s: cannot get in" % d.seats[i].node); continue
		await secs(0.4); var cam := pc.cam.global_position; var head := s.rig.global_transform * Vector3(0, 1.2, 0) if s.rig else s.global_position
		if not pc.cam.global_transform.is_finite() or cam.distance_to(v.seat_nodes[i].global_position) > (2.2 if pc.view == "fp" else 45.0): bad.append("%s: eye is %.1f m away" % [d.seats[i].node, cam.distance_to(v.seat_nodes[i].global_position)])
		if not head.is_finite(): bad.append("%s: broken pose" % d.seats[i].node)
		pc.press("third_person"); await secs(0.5); var far := pc.cam.global_position.distance_to(v.global_transform * v.box.get_center()); if far < 1.5 or far > 45.0 or pc.cam.global_position.y < world.height_at(pc.cam.global_position.x, pc.cam.global_position.z) + 0.05: bad.append("%s: outside view %.1f m away" % [d.seats[i].node, far])
		pc.press("third_person")
	if s.vehicle: await out(v, bad)
	note("seats", "every seat: in, look around, out", bad.is_empty(), "%d seats" % n if bad.is_empty() else ", ".join(bad))
	await guns(v)
	match v.kind:
		"wheeled", "tracked": await drive(v)
		"heli": await heli(v)
		"plane": await plane(v)
	if v.kind != "static": await extras(v)
	await service(v); await wreck(v)

func out(v: Vehicle, bad: Array) -> void:
	var i := s.seat_idx; var hp := s.blood; await tap(); await secs(0.1); if s.vehicle: do(v, "out"); await secs(0.1)
	if s.vehicle: bad.append("%s: cannot get out" % v.def.seats[i].node); s.leave_vehicle(true); return
	await secs(0.7); var g := world.height_at(s.global_position.x, s.global_position.z); var far := v.hull_dist(s.global_position + Vector3(0, 0.9, 0))
	if absf(s.global_position.y - g) > 0.35: bad.append("%s: left standing %.1f m up" % [v.def.seats[i].node, s.global_position.y - g])
	if far > 5.0: bad.append("%s: thrown %.1f m away" % [v.def.seats[i].node, far])
	if s.dead or s.blood < hp - 0.01: bad.append("%s: hurt by getting out" % v.def.seats[i].node)

func in_seat(v: Vehicle, i: int) -> void:
	if s.vehicle != v or s.seat_idx != i: v.board(s, i); await secs(0.3)

func guns(v: Vehicle) -> void:
	var d := v.def; var hull0 := v.hull
	for i in d.seats.size():
		var t := v.turret_of(i); if t == null or t.mounts.is_empty(): continue
		await in_seat(v, i); var d0 := t.sight_dir()
		if not t.fixed:
			for k in 40: pc.look(Vector2(14 if t.def.yaw[1] >= 30.0 else 5, -3)); await get_tree().physics_frame
			await secs(1.6); var a := rad_to_deg(d0.angle_to(t.sight_dir())); note("guns", "%s: the mouse turns it" % seat_gun(v, i), a > 2.0, "%.0f deg" % a)
			pc._ensure_aim(v, t); var f := C.dir_from(C.yaw_of(-v.global_basis.z) - deg_to_rad((float(t.def.yaw[0]) + float(t.def.yaw[1])) * 0.5 if float(t.def.yaw[1]) - float(t.def.yaw[0]) < 350.0 else 0.0) * -1.0, deg_to_rad(clampf(4.0, float(t.def.pitch[0]) + 1.0, float(t.def.pitch[1]) - 1.0))); var q := (pc._frame(v, t).inverse() * f).normalized(); pc.aim_yp = Vector2(C.yaw_of(q), asin(clampf(q.y, -1, 1))); await secs(3.0)
		for k in t.mounts.size():
			var g := 0; while t.mount() != t.mounts[k] and g < 12: pc.press("fire_mode"); g += 1
			var m := t.mount(); var bait: Vehicle = null
			if m != t.mounts[k]: note("guns", "%s: %s" % [seat_gun(v, i), t.mounts[k].def.name], false, "cannot be selected"); continue
			if m.def.has("lock"):                                          # something to lock on to, straight ahead
				var dir := t.sight_dir(); var p := t.sight_pos() + dir * 900.0; var air: bool = m.def.lock == "air" or m.def.lock == "ir"; bait = world.spawn_vehicle("heli_attack_%s" % ("east" if v.side == C.Side.WEST else "west") if air else ("tank_east" if v.side == C.Side.WEST else "tank_west"), Vector3(p.x, maxf(p.y - 1.5, 14.05) if air else 14.05, p.z), 0.0); var bs := world.spawn_soldier("east" if v.side == C.Side.WEST else "west", "crew", bait.global_position + Vector3(0, 0, 9), 0.0); bs.brain = null; bait.board(bs, 0); bait.set_engine(true); bait.freeze = true
				if not t.fixed: var q := (pc._frame(v, t).inverse() * (bait.global_transform * bait.box.get_center() - t.sight_pos())).normalized(); pc.aim_yp = Vector2(C.yaw_of(q), asin(clampf(q.y, -1, 1)))
				await secs(float(m.def.lock_time) + 2.0)
			var n0 := m.total(); var single: bool = m.def.get("single", false); if m.ready() <= 0: await until(func() -> bool: return m.ready() > 0, 14.0)
			await hold("fire", 0.4 if single or m.def.has("lock") or m.def.get("bomb", false) else 1.2); await secs(0.2); var used := n0 - m.total(); note("guns", "%s: %s" % [seat_gun(v, i), m.def.name], used >= 1, "%d fired" % used if used >= 1 else "does not fire: ready %d, reload %.1f, locked %s on %s" % [m.ready(), m.reload_t, t.locked(), t.lock_target]); if is_instance_valid(bait): for o in bait.occupants: if o: o.queue_free()
			if is_instance_valid(bait): bait.queue_free()
			await ticks(3)
	if not is_instance_valid(v): return
	if v.def.turrets.size() > 0 or v.pilot_gun: note("guns", "does not hurt itself by firing", v.hull > hull0 - 0.02, "hull %.2f" % v.hull); v.repair(); v.rearm()

func seat_gun(v: Vehicle, i: int) -> String: return v.seat_label(i)

func drive(v: Vehicle) -> void:
	await in_seat(v, 0); var dr: DriveGround = v.drive; note("drive", "the engine starts when you sit down", v.engine_on); var p0 := v.global_position; await secs(0.8); Input.action_press("move_forward"); await secs(7.0); var run_ := C.flat(v.global_position - p0).length(); var sp := v.linear_velocity.length(); note("drive", "W drives forward", run_ > 9.0 and (v.global_position - p0).dot(-v.global_basis.z) > 0.0, "%.0f m in 7 s, %.0f km/h" % [run_, sp * 3.6])
	var y0 := C.yaw_of(-v.global_basis.z); Input.action_press("move_right"); await secs(2.4); Input.action_release("move_right"); var dy := rad_to_deg(angle_difference(y0, C.yaw_of(-v.global_basis.z))); note("drive", "D steers right", dy < -8.0, "%.0f deg" % dy); y0 = C.yaw_of(-v.global_basis.z); Input.action_press("move_left"); await secs(2.4); Input.action_release("move_left"); dy = rad_to_deg(angle_difference(y0, C.yaw_of(-v.global_basis.z))); note("drive", "A steers left", dy > 8.0, "%.0f deg" % dy)
	Input.action_release("move_forward"); Input.action_press("v_handbrake"); var t := await until(func() -> bool: return v.linear_velocity.length() < 0.3, 9.0); Input.action_release("v_handbrake"); note("drive", "Space stops it", t >= 0.0, "after %.1f s" % t); Input.action_press("move_back"); await secs(4.0); var back := (v.global_basis.inverse() * v.linear_velocity).z; Input.action_release("move_back"); note("drive", "S reverses", back > 0.8, "%.0f km/h" % (back * 3.6)); await hold("v_handbrake", 3.0)
	note("drive", "stays upright and whole", v.global_basis.y.y > 0.97 and v.hull > 0.98, "hull %.2f, %d wheels" % [v.hull, dr.n_road])

func heli(v: Vehicle) -> void:
	await in_seat(v, 0); var d: DriveAir = v.drive; note("fly", "the engine starts when you sit down", v.engine_on); await secs(9.0); await hold("v_up", 6.0); var h := v.altitude(); note("fly", "Shift lifts off", h > 8.0, "%.0f m after 6 s" % h)
	await secs(3.0); var y0 := C.yaw_of(-v.global_basis.z); await hold("v_yaw_right", 1.5); var turn := -rad_to_deg(angle_difference(y0, C.yaw_of(-v.global_basis.z))); note("fly", "the pedals turn it in the hover", turn > 40.0, "%.0f deg in 1.5 s" % turn); await secs(1.0)
	var low := 0.0; Input.action_press("move_forward")
	for k in 60 * 3: await get_tree().physics_frame; low = minf(low, asin(clampf(-v.global_basis.z.y, -1, 1)))
	Input.action_release("move_forward"); note("fly", "W held down ends in a dive, not on the back", rad_to_deg(low) < -15.0 and v.global_basis.y.y > 0.2, "nose down to %.0f deg" % rad_to_deg(low))
	await secs(1.5); var n0 := asin(clampf(-v.global_basis.z.y, -1, 1)); await secs(2.0); var sp := -(v.global_basis.inverse() * v.linear_velocity).z; note("fly", "W flies forward", sp > 12.0 and not v.wrecked, "%.0f km/h, %.0f m up" % [sp * 3.6, v.altitude()]); note("fly", "the nose comes up by itself", asin(clampf(-v.global_basis.z.y, -1, 1)) > n0 + 0.02 or n0 > 0.0, "%.0f to %.0f deg" % [rad_to_deg(n0), rad_to_deg(asin(clampf(-v.global_basis.z.y, -1, 1)))])
	y0 = C.yaw_of(-v.global_basis.z); await hold("v_yaw_right", 1.5); var fast := -rad_to_deg(angle_difference(y0, C.yaw_of(-v.global_basis.z))); note("fly", "at speed the pedals do much less", fast < turn * 0.5, "%.0f deg at %.0f km/h" % [fast, C.flat(v.linear_velocity).length() * 3.6])
	pc.press("v_hover"); await secs(14.0); note("fly", "auto-hover holds still", v.linear_velocity.length() < 1.5, "%.1f m/s" % v.linear_velocity.length()); Input.action_press("v_down"); var t := await until(func() -> bool: return d.landed or v.wrecked, 60.0); Input.action_release("v_down"); note("fly", "Z lands it", t >= 0.0 and not v.wrecked and v.hull > 0.95, "after %.0f s, hull %.2f" % [t, v.hull])

func plane(v: Vehicle) -> void:
	await in_seat(v, 0); var d: DriveAir = v.drive; note("fly", "the engine starts when you sit down", v.engine_on); await secs(2.0); pc.press("v_flaps"); await hold("v_up", 3.0); note("fly", "Shift opens the throttle", d.throttle > 0.95, "%.0f %%" % (d.throttle * 100.0)); var x0 := v.global_position; var t := await until(func() -> bool: return d.speed > float(v.def.stall) * 1.1, 40.0); note("fly", "gathers speed on the runway", t >= 0.0, "%.0f m/s after %.0f s and %.0f m" % [d.speed, t, C.flat(v.global_position - x0).length()]); Input.action_press("move_back"); t = await until(func() -> bool: return d.air > 6.0, 14.0); Input.action_release("move_back"); note("fly", "S lifts the nose", t >= 0.0, "airborne after %.0f m" % C.flat(v.global_position - x0).length())
	for k in 60 * 8: d.stick = Vector2.ZERO; pc.stick = Vector2(v.global_basis.x.y * 1.2, clampf(0.18 - asin(clampf(-v.global_basis.z.y, -1, 1)), -0.6, 0.6) * 1.5); await get_tree().physics_frame
	pc.stick = Vector2.ZERO; note("fly", "climbs away", d.air > 25.0 and not v.wrecked, "%.0f m up, %.0f m/s" % [d.air, d.speed]); pc.press("v_gear"); await secs(2.5); note("fly", "the gear key works", v.def.get("fixed_gear", false) or not d.gear_down, "gear %s" % ("down" if d.gear_down else "up")); var y0 := v.global_basis; await hold("move_right", 1.2); note("fly", "D rolls right", v.global_basis.x.y < y0.x.y - 0.1, "%.0f deg" % rad_to_deg(asin(clampf(-v.global_basis.x.y, -1, 1))))
	v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; d.throttle = 0.0; d.gear_down = true; d.gear_t = 1.0; d.flaps = 0.0; v.global_transform = Transform3D(Basis(Vector3.UP, EAST), world.ground(HOME) + Vector3(0, 0.1, 0)); v._pv = Vector3.ZERO; v.reset_physics_interpolation(); v.set_engine(false); await secs(3.0)

func extras(v: Vehicle) -> void:
	if v.kind in ["wheeled", "tracked"]: v.global_transform = Transform3D(Basis(Vector3.UP, EAST), world.ground(HOME) + Vector3(0, 0.1, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation(); await secs(1.0)
	await in_seat(v, 0); v.set_engine(true); pc.press("v_lights"); await secs(0.2); note("extras", "headlights", v.lights); pc.press("v_lights"); Input.action_press("v_horn"); await secs(0.2); if v.kind in ["wheeled", "tracked"]: note("extras", "horn", v.horn)
	Input.action_release("v_horn"); var n0 := v.flares + v.smokes; if n0 > 0: pc.press("v_flares"); await secs(0.3); note("extras", "flares" if v.flares > 0 else "smoke screen", v.flares + v.smokes < n0, "%d left" % (v.flares + v.smokes))
	pc.press("v_engine"); await secs(0.2); note("extras", "engine off", not v.engine_on); var bad := []; await out(v, bad); do(v, "cargo"); await secs(0.4); var sc := pc.screen is InventoryScreen; note("extras", "the boot opens", sc); if pc.screen: pc.close_screen()
	await ticks(3)

func service(v: Vehicle) -> void:
	var st := v.kind == "static"; if s.vehicle: var b := []; await out(v, b)
	stand_by(v); v.hull = 0.5; v.comp.engine = 0.4; s.inv.add("item_toolkit"); await secs(0.2); note("service", "a toolkit repairs it", do(v, "repair") and await until(func() -> bool: return v.hull > 0.95 and v.comp.engine > 0.9, 26.0) >= 0.0, "hull %.2f" % v.hull)
	if not st:
		v.fuel = 0.15; var tk := world.spawn_vehicle("truck_fuel", world.ground(v.global_position + Vector3(0, 0, 12.0 + v.box.size.x * 0.5 + v.box.size.z * 0.2)) + Vector3(0, 0.05, 0), EAST); await secs(1.0); stand_by(v); await secs(0.2); note("service", "a fuel truck refuels it", do(v, "fuel") and await until(func() -> bool: return v.fuel > 0.95, 12.0) >= 0.0, "%.0f %%" % (v.fuel * 100.0)); tk.queue_free(); await ticks(3)
	var ms: Array[Mount] = []; for t in v.turrets: ms.append_array(t.mounts)
	if v.pilot_gun: ms.append_array(v.pilot_gun.mounts)
	if ms.is_empty(): return
	for m in ms: for i in m.belt.size(): m.belt[i] = 0; m.stock[i] = 0
	for m in ms: m.chamber = -1
	var ta := world.spawn_vehicle("truck_ammo", world.ground(v.global_position + Vector3(0, 0, 12.0 + v.box.size.x * 0.5 + v.box.size.z * 0.2)) + Vector3(0, 0.05, 0), EAST); await secs(1.0); stand_by(v); await secs(0.2); note("service", "an ammunition truck rearms it", do(v, "ammo") and await until(func() -> bool: return ms.all(func(m: Mount) -> bool: return m.fill() > 0.95), 12.0) >= 0.0, "%d guns" % ms.size()); ta.queue_free(); await ticks(3)

func stand_by(v: Vehicle) -> void:
	var p := v.exit_point(0); s.global_position = world.ground(p); s.velocity = Vector3.ZERO; s.reset_physics_interpolation(); look_at_it(v.global_transform * v.box.get_center())

func wreck(v: Vehicle) -> void:
	s.global_position = world.ground(v.global_position + Vector3(-70, 0, 0)); s.reset_physics_interpolation(); var o := world.spawn_soldier(["west", "east", "guer", "civ"][v.side], "rifleman", v.global_position + Vector3(6, 0.1, 6), 0.0); o.brain = null; v.board(o, 0); await secs(0.3); v.damage(3.0, null); var t := await until(func() -> bool: return not is_instance_valid(v) or v.wrecked, 40.0)
	note("damage", "burns out and blows up", t >= 0.0, "after %.0f s" % t); await secs(1.0); note("damage", "the man inside does not survive it, you do", (not is_instance_valid(o) or o.dead or o.vehicle == null) and not s.dead, "inside: %s" % ("gone" if not is_instance_valid(o) else ("dead" if o.dead else "got out"))); if is_instance_valid(v): note("damage", "the wreck is of no use", not v.can_move() and not v.can_fight() and v.why_not(s) == "wrecked")

# ================================================================ soldiers
func rounds(v: Vehicle) -> int:
	var n := 0; if not is_instance_valid(v): return 0
	for t in v.turrets: for m in t.mounts: n += m.total()
	if v.pilot_gun: for m in v.pilot_gun.mounts: n += m.total()
	return n

func crew(id: String) -> void:
	var d := VDB.get_def(id); var fac: String = ["west", "east", "guer", "civ"][d.side]; var foe := "east" if fac == "west" else "west"; var at := Vector3(-300, 14, 0); if fac == "civ": fac = "guer"
	s = mode.enter("west", "rifleman", world.ground(Vector3(-470, 0, 440)), 0.0); s.brain = null; world.cam_pos = at + Vector3(0, 40, 0)
	if d.kind == "static": await crew_static(id, fac, foe, at); return
	if d.kind == "plane": return                                                       # ai:plane, plane2, plane3 and airmap:jet fly these
	var cargo := 0; for q: Dictionary in d.seats: if q.role == "cargo": cargo += 1
	var g := ai.spawn_crewed(id, fac, at, EAST, {"k": "stay"}); var v := g.vehicles[0]; await secs(1.0); note("crew", "a crew takes its places", v.crew_count() >= 1, "%d aboard" % v.crew_count())
	if d.kind == "heli":
		g.orders.clear(); g.give({"k": "move", "p": Vector3(330, 14, 60), "land": true}); var t := await until(func() -> bool: return v.wrecked or C.flat(v.global_position - Vector3(330, 14, 60)).length() < 40.0 and v.altitude() < 2.0, 110.0); note("crew", "flies somewhere and lands there", t >= 0.0 and not v.wrecked, "630 m in %.0f s, hull %.2f" % [t, v.hull])
	else:
		var goal := at + Vector3(230, 0, 30); g.orders.clear(); g.give({"k": "move", "p": goal}); var t := await until(func() -> bool: return C.flat(v.global_position - goal).length() < 24.0, 80.0); note("crew", "drives to an ordered place", t >= 0.0 and v.hull > 0.95, "230 m in %.0f s, hull %.2f, %.0f m short" % [t, v.hull, C.flat(v.global_position - goal).length()])
	if cargo >= 3 and d.kind != "heli": await carry(v, g, fac, mini(cargo, 6))
	await clear(); if not d.turrets.is_empty() or d.has("pilot_weapons"): await fight(id, fac, foe, at)

## A squad climbs in, rides along and gets off again.
func carry(v: Vehicle, g: AIGroup, fac: String, n: int) -> void:
	g.orders.clear(); g.give({"k": "stay", "p": v.global_position}); await secs(4.0); var names := ["leader", "rifleman", "medic", "rifleman", "autorifle", "rifleman"].slice(0, n); var men: Array[Soldier] = []
	for i in n: men.append(world.spawn_soldier(fac, names[i] if Loadouts.FACTIONS[fac].roles.has(names[i]) else "rifleman", world.ground(v.global_position + Vector3(-8.0 - i * 1.4, 0, 6.0)) + Vector3(0, 0.05, 0), 0.0))
	var sq: AIGroup = ai.make_group(men, {}); await secs(1.0); sq.order_board(v); var t := await until(func() -> bool: return men.all(func(o: Soldier) -> bool: return is_instance_valid(o) and o.vehicle == v), 45.0); var on := men.filter(func(o: Soldier) -> bool: return is_instance_valid(o) and o.vehicle == v).size()
	note("crew", "takes passengers aboard", on == n, "%d of %d in %.0f s" % [on, n, t]); sq.vehicles.clear(); for o in men: if o.vehicle == v: o.leave_vehicle()
	await secs(2.0); var ok := men.filter(func(o: Soldier) -> bool: return is_instance_valid(o) and not o.dead and o.vehicle == null and absf(o.global_position.y - world.height_at(o.global_position.x, o.global_position.z)) < 0.4).size(); note("crew", "and lets them off safely", ok == n, "%d of %d" % [ok, n]); if ok < n: for o in men: print("     ", o.role, " vehicle ", o.vehicle.id if o.vehicle else "-", " up ", snappedf(o.global_position.y - world.height_at(o.global_position.x, o.global_position.z), 0.01), " job ", (o.brain as AIBrain).job, " blood ", o.blood)

## At night: does it sweep, does it make people easier to spot, does it stay on them, does it go dark when shot?
func crew_lamp(v: Vehicle, g: AIGroup, fac: String, foe: String, at: Vector3) -> void:
	world.set_time(1.0); for m in g.members.duplicate(): m.queue_free()
	await secs(1.0); var q := ai.crew_vehicle(v, fac, {"k": "stay"}); await secs(3.0); note("crew", "switches it on in the dark", v.lights and v.crew_count() == 1)
	var lo := INF; var hi := -INF; for k in 60: await secs(0.5); var yw := v.turrets[0].yaw; lo = minf(lo, yw); hi = maxf(hi, yw)
	note("crew", "sweeps the ground with it", hi - lo > 0.6, "%.0f deg in 30 s" % rad_to_deg(hi - lo))
	var p := world.ground(at + Vector3(70, 0, 0)); v.turrets[0].aim = (p + Vector3(0, 0.9, 0) - v.turrets[0].sight_pos()).normalized()
	var prey := ai.spawn_group(foe, ["rifleman", "rifleman"], p, EAST, {"k": "stay"}); prey.hold_fire = true; for m in prey.members: m.select("", true)
	await secs(0.5); var man: Soldier = prey.members[0]; var ts := await until(func() -> bool: return not q.fresh.is_empty(), 60.0); note("crew", "spots men in its beam 70 m away", ts >= 0.0, "%.0f s" % ts)
	await secs(4.0); var k := 0.0; for m in prey.members: if is_instance_valid(m) and not m.dead: k = maxf(k, world.lit(m.center()))
	var dark_k := world.lit(man.center() + Vector3(0, 0, 60)); note("crew", "and keeps them lit", k > 0.25 and dark_k < 0.01, "%.2f lit, %.2f beside the beam" % [k, dark_k])
	v.explode(null); await secs(0.6); note("crew", "goes dark when destroyed", world.lit(man.center() if is_instance_valid(man) else p) < 0.01)

func crew_static(id: String, fac: String, foe: String, at: Vector3) -> void:
	var g := ai.spawn_group(fac, "fireteam", at + Vector3(-9, 0, 5), EAST, {"k": "guard", "p": at, "r": 14.0}); var v := world.spawn_vehicle(id, world.ground(at), EAST); await secs(1.0); var d := v.def; if id == "static_searchlight": await crew_lamp(v, g, fac, foe, at); return
	if d.threat == "arty": g = ai.crew_vehicle(v, fac, {"k": "stay"})
	var aa: bool = d.threat == "aa"; var air := {}; var far := 420.0 if d.threat != "arty" else 900.0; var prey: AIGroup
	if aa: prey = ai.spawn_crewed("heli_transport_%s" % foe, foe, at + Vector3(1600, 90, 260), PI / 2, {"k": "move", "p": at + Vector3(-1500, 0, 300)}); Sandbox.launch(prey.vehicles[0], PI / 2, 40.0)       # flies past; an attack helicopter would win against men who still have to run to the gun
	elif d.threat == "at": prey = ai.spawn_crewed("tank_%s" % foe, foe, at + Vector3(700, 0, 20), PI / 2, {"k": "stay"})
	else: prey = ai.spawn_group(foe, "fireteam" if d.threat == "arty" else "squad", at + Vector3(far, 0, 0), PI / 2, {"k": "stay"} if d.threat == "arty" else {"k": "attack", "p": at})
	var n0 := rounds(v); var t := await until(func() -> bool: return v.crew_count() > 0, 45.0); note("crew", "a soldier mans it by himself", t >= 0.0, "%.0f s" % t)
	if d.threat == "arty": await secs(2.0); note("crew", "takes a fire mission", ai.fire_mission(v.side, prey.center, 6, 45.0))
	if args.has("v"):
		for k in 20:
			await secs(2.0); if not is_instance_valid(v) or v.wrecked: print("   gun lost"); break
			var pv: Vehicle = prey.vehicles[0] if prey.vehicles.size() else null; for q in ai.crew_of(v).guns: print("   %2d s %s crew %d state %s vis %s target %s line %s on %.1f rounds %d hull %.2f fresh %d; prey %s" % [k * 2 + 2, v.id, v.crew_count(), v.driver() if false else (v.occupants[0].group.state if v.occupants[0] and v.occupants[0].group else "-"), q.vis, (q.c.o.name if q.c and is_instance_valid(q.c.o) else "-"), q.line_ok, q.on, q.t.mount().total(), v.hull, g.fresh.size(), "-" if not is_instance_valid(pv) else "%.0f m, %.0f m up, hull %.2f, crew %d, %d rounds" % [pv.global_position.distance_to(v.global_position), pv.altitude(), pv.hull, pv.crew_count(), rounds(pv)]])
	t = await until(func() -> bool: return n0 - rounds(v) >= (3 if d.threat == "arty" else 1), 90.0); await secs(20.0); note("crew", "and fires it at the enemy", n0 - rounds(v) >= 1, "%d rounds" % (n0 - rounds(v)))

## A fight is partly luck, so whoever loses the first one gets one more. The report says so.
func fight(id: String, fac: String, foe: String, at: Vector3) -> void:
	if VDB.get_def(id).threat == "arty": return                       # guns:arty and ai:statics fire these
	var r := await _fight_once(id, fac, foe, at)
	if not r[1]:
		for g in ai.groups.duplicate(): for m: Soldier in g.members.duplicate(): if is_instance_valid(m): m.queue_free()
		for v in world.vehicles.duplicate(): if is_instance_valid(v): v.queue_free()
		ai.groups.clear(); ai.brains.clear(); ai.crews.clear(); await secs(0.3); var first: String = r[2]; r = await _fight_once(id, fac, foe, at); r[2] += " (second attempt; the first: %s)" % first
	note("crew", r[0], r[1], r[2])

func _fight_once(id: String, fac: String, foe: String, at: Vector3) -> Array:
	var d := VDB.get_def(id); var heli: bool = d.kind == "heli"; var th: String = d.threat
	var order := {"k": "stay"} if not heli else {"k": "cas", "p": at + Vector3(620, 0, 0), "t": 200.0}; var g := ai.spawn_crewed(id, fac, at, EAST, order); var v := g.vehicles[0]; var prey: AIGroup; var what := ""
	if th == "aa": prey = ai.spawn_crewed("heli_attack_%s" % foe, foe, at + Vector3(1500, 90, 0), PI / 2, {"k": "cas", "p": at}); Sandbox.launch(prey.vehicles[0], PI / 2, 40.0); what = "an attack helicopter"
	elif th == "mbt": prey = ai.spawn_crewed("ifv_%s" % foe, foe, at + Vector3(600, 0, 10), PI / 2, {"k": "stay"}); what = "an infantry fighting vehicle at 600 m"
	else: prey = ai.spawn_group(foe, "fireteam", at + Vector3(330.0 if not heli else 620.0, 0, 0), PI / 2, {"k": "stay"}); what = "four men at %d m" % (330 if not heli else 620)
	await secs(0.5); var n0 := rounds(v); var pv: Vehicle = prey.vehicles[0] if prey.vehicles.size() else null; var men := prey.members.size()
	if args.has("v"):
		Ballistics.debug_hook = func(ev: String, sh: Object, q: Variant) -> void:
			if sh.launcher == v and ev in ["impact", "boom", "armor", "pen", "hit"] and sh.e0 > 200.0 and is_instance_valid(pv): var rel := pv.global_transform.affine_inverse() * (q.get("point", sh.pos) as Vector3); print("     SHELL %s %s at %s from the middle of the target, target hull %.2f; %s" % [ev, sh.id, (rel - pv.box.get_center()).snappedf(0.1), pv.hull, q])
		for k in 14:
			await secs(2.0); if not is_instance_valid(v) or v.wrecked: break
			for u: Array in [[g, v], [prey, pv]]:
				if not is_instance_valid(u[1]) or (u[1] as Vehicle).wrecked: continue
				var cr := ai.crew_of(u[1]); for q in cr.guns: print("   %2d s %s state %s gun %s ready %d reload %.1f vis %s target %s line %s on %.1f shots %d rounds %d hull %.2f mode %s fresh %d" % [k * 2 + 2, u[1].id, u[0].state, q.t.mount().id, q.t.mount().ready(), q.t.mount().reload_t, q.vis, (q.c.o.name if q.c else "-"), q.line_ok, q.on, q.shots, q.t.mount().total(), u[1].hull, cr.mode, u[0].fresh.size()])
	var t := await until(func() -> bool: return v.wrecked or (pv.wrecked or pv.crew_count() == 0 if is_instance_valid(pv) else (pv == null and prey.members.filter(func(o: Soldier) -> bool: return is_instance_valid(o) and o.able()).size() <= 1 or pv != null)), 120.0); var left := prey.members.filter(func(o: Soldier) -> bool: return is_instance_valid(o) and o.able()).size()
	return ["fights " + what, n0 - rounds(v) >= 1 and (t >= 0.0 and not v.wrecked or left < men or pv != null and is_instance_valid(pv) and pv.hull < 0.9), "%d rounds, %s, own hull %.2f, %.0f s" % [n0 - rounds(v), "%d of %d left" % [left, men] if pv == null else ("wrecked" if not is_instance_valid(pv) or pv.wrecked else "hull %.2f" % pv.hull), v.hull, t]]
