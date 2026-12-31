extends BaseTest
## Every ground vehicle: rests level, reaches its speed, brakes, corners without rolling, climbs, reverses, parks.

func ids() -> Array:
	if args.has("id"): return (args.id as String).split(",")
	return VDB.ids(["wheeled", "tracked"]).filter(func(i: String) -> bool: return FileAccess.file_exists(VDB.get_def(i).path))

func put(id: String, x: float, z: float, yaw: float) -> Vehicle:
	var v := world.spawn_vehicle(id, world.ground(Vector3(x, 0, z)) + Vector3(0, 0.05, 0), yaw); var s := soldier("east", "rifleman", Vector3(x, 0, z + 5), 0); s.brain = null
	if not v.board(s, 0): print("   could not board ", id)
	v.set_engine(true); return v

func tilt(v: Vehicle) -> float: return rad_to_deg(v.global_basis.y.angle_to(Vector3.UP))

func run() -> void:
	await load_world(); var all := ids(); var p: String = args.get("part", "")
	if p in ["", "speed"]: await speed(all)
	if p in ["", "turn"]: await turn(all)
	if p in ["", "hill"]: await hill(all)
	if p in ["", "park"]: await park(all)

func speed(all: Array) -> void:
	var n := 5; var rows := {}
	for id: String in all: rows[id] = {}
	var b := 0
	while b < all.size():
		var vs: Array[Vehicle] = []; for i in range(b, mini(b + n, all.size())): vs.append(put(all[i], -480.0, -250.0 + (i - b - 2) * 7.6, -PI / 2))
		await secs(2.0)
		for v in vs:
			var r: Dictionary = rows[v.id]; var g := 0; for w: DriveGround.Wheel in v.drive.wheels: if w.road and w.touch: g += 1
			r.rest = "%d/%d wheels, tilt %.1f, y %.2f, v %.3f" % [g, v.drive.n_road, tilt(v), v.global_position.y - 14.0, v.linear_velocity.length()]
			check(g == v.drive.n_road and tilt(v) < 2.5 and v.linear_velocity.length() < 0.06, v.id + " rests on all wheels", r.rest)
			v.drive.throttle = 1.0; r.t60 = -1.0; r.top = 0.0; r.x0 = v.global_position.x; r.z0 = v.global_position.z; r.dz = 0.0; r.done = false; r.t = 0.0
		var t := 0.0; var left := vs.size()
		while t < 75.0 and left > 0:
			await get_tree().physics_frame; t += 1.0 / 60.0
			for v in vs:
				var r: Dictionary = rows[v.id]; if r.done: continue
				var sp := v.linear_velocity.length(); r.top = maxf(r.top, sp); r.dz = maxf(r.dz, absf(v.global_position.z - r.z0)); if r.t60 < 0.0 and sp > v.def.vmax * 0.6: r.t60 = t
				if v.global_position.x > 330.0 or sp > v.def.vmax * 0.985 or t > 60.0: r.done = true; r.t = t; r.vb = sp; v.drive.throttle = 0.0; v.drive.brake = 1.0; r.xb = v.global_position.x; left -= 1
		await secs(9.0)
		for v in vs:
			var r: Dictionary = rows[v.id]; var bd: float = v.global_position.x - r.xb; var dec: float = r.vb * r.vb / 2.0 / maxf(bd, 0.1)
			check(r.top > v.def.vmax * 0.85 and r.top < v.def.vmax * 1.08, v.id + " top speed", "%.1f of %.1f m/s, 60%% after %.1f s, run %.0f m, drift %.1f m" % [r.top, v.def.vmax, r.t60, r.xb - r.x0, r.dz])
			check(v.linear_velocity.length() < 0.2 and dec > 4.0 and dec < 12.0, v.id + " brakes", "%.0f m, %.1f m/s2" % [bd, dec])
			v.queue_free()
		await ticks(3)
		b += n

func turn(all: Array) -> void:
	var n := 5; var b := 0
	while b < all.size():             # full lock on grass at 55 % speed, flat out
		var vs: Array[Vehicle] = []; for i in range(b, mini(b + n, all.size())): vs.append(put(all[i], -300.0, -390.0 + (i - b) * 14.0, -PI / 2))
		for q in vs: for o in vs: if o != q: q.add_collision_exception_with(o)                              # room to skid: open grass, and they pass through one another
		await secs(0.5)
		var mx := {}; var h0 := {}; for v in vs: v.drive.throttle = 1.0; mx[v.id] = 0.0
		var t := 0.0
		while t < 22.0:
			await get_tree().physics_frame; t += 1.0 / 60.0
			for v in vs: if v.linear_velocity.length() > v.def.vmax * 0.55 or t > 16.0: if not h0.has(v.id): h0[v.id] = [C.yaw_of(-v.global_basis.z), t, v.linear_velocity.length()]; v.drive.steer = 1.0
			for v in vs: if h0.has(v.id) and t - h0[v.id][1] < 5.0: mx[v.id] = maxf(mx[v.id], tilt(v))
		for v in vs: check(mx[v.id] < 25.0 and tilt(v) < 25.0, v.id + " full lock at speed stays upright", "from %.1f m/s, max lean %.1f deg, now %.1f m/s, yaw rate %.0f deg/s" % [h0[v.id][2], mx[v.id], v.linear_velocity.length(), rad_to_deg(v.angular_velocity.y)])
		for v in vs: v.queue_free()
		await ticks(3); b += n
func hill(all: Array) -> void:
	var b := 0
	# hills: 30 degree ramps for the off-roaders, 20 for the rest; ramps are 12 m high
	while b < all.size():
		var vs: Array[Vehicle] = []; var goal := {}
		for i in range(b, mini(b + 2, all.size())):
			var off: float = VDB.get_def(all[i]).get("offroad", 1.0 if VDB.get_def(all[i]).kind == "tracked" else 0.7); var ri := 4 if off >= 0.85 and VDB.get_def(all[i]).threat != "apc" else (3 if off >= 0.75 else 2); if i > b and goal.values().has(ri): ri -= 1
			var v := put(all[i], -480.0 + ri * 60.0, 312.0, PI); v.freeze = false; vs.append(v); goal[v.id] = ri; v.drive.throttle = 1.0
		var res := {}; var t := 0.0
		while t < 32.0 and res.size() < vs.size():
			await get_tree().physics_frame; t += 1.0 / 60.0
			for v in vs: if v.global_position.y > 24.5 and not res.has(v.id): res[v.id] = t; v.drive.throttle = 0.0; v.drive.brake = 1.0
		for v in vs: check(res.has(v.id), v.id + " climbs %d deg" % [10, 15, 20, 25, 30, 35, 40][goal[v.id]], "%.1f s, y %.1f" % [res.get(v.id, -1.0), v.global_position.y - 14.0])
		for v in vs: v.queue_free()
		await ticks(2); b += 2

func park(all: Array) -> void:
	var b := 0
	# reverse, then get out and see that it parks
	while b < all.size():
		var vs: Array[Vehicle] = []; for i in range(b, mini(b + 8, all.size())): vs.append(put(all[i], -430.0 + (i - b) * 100.0, -190.0, 0.0))
		await secs(0.6); for v in vs: v.drive.throttle = -1.0
		await secs(5.0); var rv := {}; for v in vs: rv[v.id] = v.drive.speed; v.drive.throttle = 0.0; v.drive.brake = 1.0
		await secs(4.0)
		for v in vs: v.driver().leave_vehicle()
		for v in vs: v.set_engine(false)
		await secs(4.0)
		for v in vs: check(rv[v.id] < -2.0 and v.parked and v.crew_count() == 0, v.id + " reverses, driver gets out, parks", "%.1f m/s, parked %s" % [rv[v.id], v.parked])
		for v in vs: v.queue_free()
		await ticks(2); b += 8
