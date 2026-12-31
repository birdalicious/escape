extends BaseTest
## Flying: what helicopters and aeroplanes do under simple stick movements like a player's, how the airflow talks back, and what is left to fly when something breaks.
## Parts: heli, aero, fail (helicopters), plane, wind (aeroplanes), broken (aeroplanes), crew (AI pilots whose machine breaks).

func ids(k: String) -> Array:
	var a: Array = (args.id as String).split(",") if args.has("id") else VDB.ids([k])
	return a.filter(func(i: String) -> bool: return VDB.get_def(i).kind == k and ResourceLoader.exists(VDB.get_def(i).path))

func put(id: String, p: Vector3, yaw: float) -> Vehicle:
	var v := world.spawn_vehicle(id, world.ground(p) + Vector3(0, 0.05, 0), yaw); var s := soldier("west", "pilot", p + Vector3(12, 0, 0), 0); s.brain = null
	if not v.board(s, 0): print("   could not board ", id)
	v.set_engine(true); return v

func tilt(v: Vehicle) -> float: return rad_to_deg(v.global_basis.y.angle_to(Vector3.UP))
func pitch(v: Vehicle) -> float: return asin(clampf(-v.global_basis.z.y, -1, 1))
func roll(v: Vehicle) -> float: return atan2(-v.global_basis.x.y, v.global_basis.y.y)
func yaw(v: Vehicle) -> float: return C.yaw_of(-v.global_basis.z)
func fwd(v: Vehicle) -> float: return -(v.linear_velocity * v.global_basis).z
func names(l: Array) -> String: return ", ".join(l)

func run() -> void:
	await load_world(); var p: String = args.get("part", ""); var all := p == ""
	if all or p == "heli": await helis()
	if all or p == "aero": await aero()
	if all or p == "fail": await fail()
	if all or p == "crew": await crew()
	if all or p == "plane": await planes()
	if all or p == "wind": await wind()
	if all or p == "broken": await broken()

# ---------------------------------------------------------------- hands of a pilot
## Holds nose (down +, degrees), bank (right +) and height with the controls a player has; it does not know what the airflow is about to do, it only corrects.
var _i := {}
func hand(v: Vehicle, down: float, bank := 0.0, height := NAN) -> void:
	var d: DriveAir = v.drive; var om := v.angular_velocity * v.global_basis; var e := Vector2(deg_to_rad(bank) - roll(v), deg_to_rad(down) + pitch(v)); var i: Vector2 = _i.get(v, Vector2.ZERO); i = (i + e * 0.9 / 60.0).clamp(Vector2(-0.7, -0.7), Vector2(0.7, 0.7)); _i[v] = i
	d.stick = Vector2(clampf(e.x * 1.3 + i.x + om.z * 0.25, -1, 1), clampf(e.y * 1.7 + i.y + om.x * 0.30, -1, 1)); if not is_nan(height): d.lift = clampf((height - v.global_position.y) * 0.05 - v.linear_velocity.y * 0.12, -1.0, 1.0)

## Every helicopter there is, in a row and in the air.
func fleet(h: float, sp := 0.0) -> Array[Vehicle]:
	var o: Array[Vehicle] = []; var i := 0; _i.clear()
	for id: String in ids("heli"): var v := put(id, Vector3(-400.0 + i * 60.0, 0, -250), 0.0); o.append(v); i += 1
	await ticks(3); i = 0
	for v in o: reset(v, Vector3(-400.0 + i * 60.0, 14.0 + h, -250), Vector3(0, 0, -sp)); i += 1
	return o

func reset(v: Vehicle, p: Vector3, vel: Vector3) -> void:
	var d: DriveAir = v.drive; v.repair(); v.fuel = 1.0; v.set_engine(true); d.ready(); d.stick = Vector2.ZERO; d.pedal = 0.0; d.lift = 0.0; d.coll = 1.0; d.hover = false; _i.erase(v)
	v.global_transform = Transform3D(Basis(), p); v.linear_velocity = vel; v.angular_velocity = Vector3.ZERO; v._pv = vel; v.reset_physics_interpolation(); for o in v.occupants: if o: o.blood = 1.0

## The same machines again, whole and in a row; wrecks are replaced.
func again(vs: Array[Vehicle], h: float, sp := 0.0, z := -250.0) -> void:
	for i in vs.size():
		var v := vs[i]; if not v.wrecked and v.burning < 0.0 and v.driver() != null and not v.driver().dead: continue
		var id := v.id
		for o in v.occupants: if o: o.queue_free()
		v.queue_free(); await ticks(2); vs[i] = put(id, Vector3(-400.0 + i * 60.0, 0, -400), 0.0)
	await ticks(3)
	for i in vs.size(): reset(vs[i], Vector3(-400.0 + i * 60.0, 14.0 + h, z), Vector3(0, 0, -sp))

## Runs f on every machine each tick.
func each(vs: Array[Vehicle], t: float, f: Callable) -> void:
	for k in int(t * 60.0):
		for v in vs: if is_instance_valid(v) and not v.wrecked: f.call(v)
		await get_tree().physics_frame

func away(vs: Array[Vehicle]) -> void:
	for v in vs: if is_instance_valid(v): for o in v.occupants: if o: o.queue_free()
	for v in vs: if is_instance_valid(v): v.queue_free()
	await ticks(3)

# ================================================================ helicopters
func helis() -> void:
	var vs: Array[Vehicle] = []; var i := 0
	for id: String in ids("heli"): vs.append(put(id, Vector3(-400.0 + i * 45.0, 0, -250), 0.0)); i += 1
	await secs(1.5)
	for v in vs: check(v.drive.grounded == v.drive.legs.size() and tilt(v) < 4.0, v.id + " sits on its gear", "%d/%d legs, tilt %.1f, y %.2f" % [v.drive.grounded, v.drive.legs.size(), tilt(v), v.global_position.y - 14.0])
	await secs(9.0)
	for v in vs: check(v.drive.landed and v.linear_velocity.length() < 0.2, v.id + " idles on the ground", "%.2f m/s, rotor %.2f" % [v.linear_velocity.length(), v.drive.spool]); v.drive.lift = 1.0
	await secs(5.0)
	for v in vs: check(v.drive.air > 14.0 and tilt(v) < 6.0, v.id + " climbs straight up", "%.0f m after 5 s, %.1f m/s, tilt %.1f" % [v.drive.air, v.linear_velocity.y, tilt(v)]); v.drive.lift = 0.0
	var h0 := {}; for v in vs: h0[v] = v.global_position
	await secs(8.0)
	for v in vs: check(absf(v.linear_velocity.y) < 1.0 and C.flat(v.global_position - h0[v]).length() < 6.0, v.id + ": let the collective go and it comes to rest", "%.1f m/s, went on for %.0f m, side drift %.1f m" % [v.linear_velocity.y, v.global_position.y - h0[v].y, C.flat(v.global_position - h0[v]).length()]); v.drive.pedal = 1.0
	await secs(2.5); var spin := {}; for v in vs: spin[v] = -rad_to_deg(v.angular_velocity.y); check(spin[v] > 45.0, v.id + ": the pedals turn it in the hover", "%.0f deg/s to the right" % spin[v]); v.drive.pedal = 0.0
	await secs(2.0)
	# nose down and go
	var top := {}; for v in vs: top[v] = 0.0; h0[v] = v.global_position.y + 60.0
	await each(vs, 42.0, func(v: Vehicle) -> void: hand(v, 25.0, 0.0, h0[v]); top[v] = maxf(top[v], C.flat(v.linear_velocity).length()))
	for v in vs: check(top[v] > v.def.vmax * 0.90 and top[v] < v.def.vmax * 1.12 and absf(v.global_position.y - h0[v]) < 25.0, v.id + " top speed", "%.0f of %.0f m/s, height kept within %.0f m, collective %.2f" % [top[v], v.def.vmax, absf(v.global_position.y - h0[v]), v.drive.coll])
	var push := {}; for v in vs: push[v] = 0.0
	await each(vs, 3.0, func(v: Vehicle) -> void: hand(v, 20.0, 0.0, h0[v]); push[v] += v.drive.stick.y / 180.0)
	for v in vs: check(push[v] > 0.14 and push[v] < 0.60, v.id + ": the nose fights back at speed", "%.0f%% forward stick just to hold it 20 deg down" % (push[v] * 100.0))
	# pedals at speed
	var y0 := {}; for v in vs: y0[v] = yaw(v)
	await each(vs, 2.0, func(v: Vehicle) -> void: hand(v, 20.0, 0.0, h0[v]); v.drive.pedal = 1.0)
	var y1 := {}; for v in vs: y1[v] = yaw(v)
	await each(vs, 2.0, func(v: Vehicle) -> void: hand(v, 20.0, 0.0, h0[v]))
	for v in vs: var r := absf(rad_to_deg(angle_difference(y1[v], yaw(v)))) / 2.0; check(r < spin[v] * 0.15 and absf(rad_to_deg(v.drive.slip)) > 1.5 and absf(rad_to_deg(v.drive.slip)) < 14.0, v.id + ": hardly any yaw at speed", "full pedal: %.1f deg/s instead of %.0f, the nose only %.0f deg out of the wind" % [r, spin[v], absf(rad_to_deg(v.drive.slip))]); v.drive.pedal = 0.0
	await each(vs, 2.0, func(v: Vehicle) -> void: hand(v, 20.0, 0.0, h0[v]))
	# let go
	var p0 := {}; for v in vs: p0[v] = rad_to_deg(pitch(v)); h0[v] = v.global_position.y; v.drive.stick = Vector2.ZERO; v.drive.lift = 0.0
	await secs(3.0); var p3 := {}; for v in vs: p3[v] = rad_to_deg(pitch(v))
	await secs(4.0)
	for v in vs: check(p3[v] - p0[v] > 10.0 and v.global_position.y > h0[v] + 5.0, v.id + ": hands off, the nose comes up and it climbs", "%.0f to %.0f deg in 3 s, %+.0f m after 7 s" % [p0[v], p3[v], v.global_position.y - h0[v]])
	# bank and pull
	await each(vs, 10.0, func(v: Vehicle) -> void: hand(v, 14.0, 0.0, h0[v] + 30.0))
	for v in vs: y0[v] = yaw(v); h0[v] = v.global_position.y; push[v] = v.linear_velocity.length(); y1[v] = 0.0
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, 4.0, 52.0); v.drive.lift = 0.6; y1[v] -= angle_difference(y0[v], yaw(v)); y0[v] = yaw(v))
	for v in vs: var best := rad_to_deg(9.81 * tan(deg_to_rad(52.0)) / push[v]) * 5.0; check(rad_to_deg(y1[v]) > best * 0.70 and rad_to_deg(y1[v]) < best * 1.4 and v.global_position.y > h0[v] - 40.0, v.id + ": bank and pull turns it", "%.0f deg in 6 s at %.0f m/s (a textbook turn: %.0f), height %+.0f m, %.0f m/s left" % [rad_to_deg(y1[v]), push[v], best, v.global_position.y - h0[v], v.linear_velocity.length()]); v.drive.stick = Vector2.ZERO; v.drive.lift = 0.0; v.drive.hover = true
	await secs(27.0)
	for v in vs: check(C.flat(v.linear_velocity).length() < 0.6 and tilt(v) < 6.0 and absf(v.linear_velocity.y) < 0.4, v.id + " auto-hover stops it", "%.1f m/s, tilt %.1f" % [v.linear_velocity.length(), tilt(v)]); v.global_transform = Transform3D(Basis(), world.ground(Vector3(-400.0 + vs.find(v) * 45.0, 0, -250)) + Vector3(0, 30, 0)); v.drive.lift = -0.7; v.reset_physics_interpolation()
	await until(func() -> bool: return vs.all(func(v: Vehicle) -> bool: return v.drive.landed), 25.0); await secs(2.0)
	for v in vs: check(v.drive.landed and v.hull > 0.97 and tilt(v) < 6.0, v.id + " lands softly with auto-hover", "hull %.2f, tilt %.1f" % [v.hull, tilt(v)]); v.drive.lift = 0.0; v.drive.hover = false
	# by hand: Z down to 9 m, then the collective catches it
	for v in vs: v.drive.lift = 1.0
	await secs(4.0); var hit := {}; for v in vs: v.drive.lift = 0.0
	await each(vs, 24.0, func(v: Vehicle) -> void:
		var a: float = v.drive.air; hand(v, 0.0); v.drive.lift = 0.0 if v.drive.landed and v.linear_velocity.length() < 0.5 else clampf((-(1.0 + maxf(a, 0.0) * 0.28) - v.linear_velocity.y) * 0.5, -1.0, 1.0)
		if not v.drive.landed: hit[v] = v.linear_velocity.y)
	for v in vs: check(v.drive.landed and v.hull > 0.97 and tilt(v) < 6.0, v.id + " lands by hand", "touchdown %.1f m/s, hull %.2f" % [hit.get(v, 0.0), v.hull])
	await away(vs)

## Wind from behind and from the side.
func aero() -> void:
	var vs := await fleet(300.0); var off := {}; var t := 0.0
	# slow and tail first: the pedals still hold it
	await each(vs, 3.0, func(v: Vehicle) -> void: hand(v, -12.0, 0.0, 314.0); v.drive.pedal = clampf(yaw(v) * 1.8 + v.angular_velocity.y * 0.6, -1, 1))
	for v in vs: off[v] = 0.0
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, clampf((-6.0 - fwd(v)) * 3.0, -12.0, 12.0), 0.0, 314.0); v.drive.pedal = clampf(yaw(v) * 1.8 + v.angular_velocity.y * 0.6, -1, 1); off[v] = maxf(off[v], absf(rad_to_deg(yaw(v)))))
	for v in vs: check(fwd(v) < -3.0 and off[v] < 15.0, v.id + " flies slowly backwards under control", "%.0f km/h, heading within %.0f deg" % [-fwd(v) * 3.6, off[v]]); v.drive.pedal = 0.0; off[v] = 0.0
	# faster and faster, feet off the pedals
	var gone := {}; t = 0.0
	while t < 30.0:
		for v in vs:
			if gone.has(v): continue
			hand(v, -16.0, 0.0, 314.0); v.drive.pedal = 0.0; if absf(yaw(v)) > 0.8: gone[v] = v.linear_velocity.length(); v.drive.stick = Vector2.ZERO; v.drive.lift = 0.0
		if gone.size() == vs.size(): break
		await get_tree().physics_frame; t += 1.0 / 60.0
	for v in vs: check(gone.has(v) and gone[v] > 7.0 and gone[v] < 26.0, v.id + ": too fast backwards and the tail comes round", "at %.0f km/h" % (gone.get(v, 0.0) * 3.6))
	await secs(5.0); for v in vs: check(fwd(v) > 0.0 and absf(rad_to_deg(v.drive.slip)) < 30.0, v.id + " ends up nose into the wind", "%.0f km/h forwards, slip %.0f deg" % [fwd(v) * 3.6, rad_to_deg(v.drive.slip)])
	# thrown into fast backward flight: nobody holds that
	for v in vs: reset(v, v.global_position, Vector3(0, 0, 26)); off[v] = -1.0
	t = 0.0
	while t < 8.0: 
		for v in vs: hand(v, -10.0, 0.0, 314.0); v.drive.pedal = clampf(yaw(v) * 1.8 + v.angular_velocity.y * 0.6, -1, 1) if t < 0.4 else 0.0; if off[v] < 0.0 and absf(yaw(v)) > 1.6: off[v] = t
		await get_tree().physics_frame; t += 1.0 / 60.0
	for v in vs: check(off[v] > 0.0, v.id + ": at 95 km/h backwards it swaps ends in seconds", "after %.1f s" % off[v])
	# sideways
	for v in vs: reset(v, v.global_position, Vector3(18, 0, 0))
	await each(vs, 2.5, func(v: Vehicle) -> void: hand(v, 0.0, 12.0, 314.0))
	for v in vs: check(rad_to_deg(yaw(v)) < -30.0, v.id + " weathercocks out of fast sideways flight", "%.0f deg in 2.5 s" % rad_to_deg(yaw(v)))
	await away(vs)

## Things that break in the air.
func fail() -> void:
	var vs := await fleet(120.0); var hit := {}; var low := {}; var x := {}
	# ---- engine, in the hover: collective down, and pull before the ground comes up
	await secs(0.5); for v in vs: v.comp.engine = 0.0; v.set_engine(false); low[v] = 0.0
	await each(vs, 20.0, func(v: Vehicle) -> void: var a: float = v.drive.air; hand(v, 0.0); v.drive.lift = clampf((-sqrt(1.0 + 10.0 * maxf(a - 0.8, 0.0)) - v.linear_velocity.y) * 0.5, -1.0, 1.0) if a < 28.0 and not v.drive.landed else -1.0; low[v] = minf(low[v], v.linear_velocity.y); if not v.drive.landed: hit[v] = v.linear_velocity.y)
	for v in vs: check(v.drive.landed and v.hull > 0.85 and low[v] > -24.0 and low[v] < -10.0, v.id + ": engine dead in the hover, down on the rotor alone", "sank with %.0f m/s, touchdown %.1f m/s, hull %.2f, rotor %.2f" % [-low[v], hit[v], v.hull, v.drive.spool])
	# ---- the same with nothing but the two keys: Z until 20 m, then Shift
	await again(vs, 120.0); for v in vs: v.comp.engine = 0.0; v.set_engine(false)
	await each(vs, 20.0, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = 1.0 if v.drive.air < 20.0 and v.linear_velocity.y < -2.0 and not v.drive.landed else -1.0; if not v.drive.landed: hit[v] = v.linear_velocity.y)
	for v in vs: var live := v.driver() != null and not v.driver().dead; check(v.drive.landed and live and v.hull > 0.5, v.id + ": the same with two keys, everybody walks away", "touchdown %.1f m/s, hull %.2f" % [hit[v], v.hull])
	# ---- engine, in cruise: a proper glide with flare
	await again(vs, 120.0, 45.0, 200.0)
	await each(vs, 2.0, func(v: Vehicle) -> void: hand(v, 9.0))
	var sink := {}; for v in vs: v.comp.engine = 0.0; v.set_engine(false); x[v] = v.global_position; sink[v] = 0.0; hit[v] = 0.0
	await each(vs, 30.0, func(v: Vehicle) -> void:
		var a: float = v.drive.air; var sp := fwd(v); if v.drive.landed: v.drive.stick = Vector2.ZERO; v.drive.lift = -1.0; return
		hand(v, clampf((27.0 - sp) * 1.0, -9.0, 7.0) if a > 30.0 else (clampf((4.0 - sp) * 1.5, -25.0, 0.0) if a > 5.0 else -5.0)); v.drive.lift = clampf((-(0.8 + a * 0.75) - v.linear_velocity.y) * 0.5, -1.0, 1.0) if a < 16.0 else -1.0; hit[v] = v.linear_velocity.y; low[v] = sp; if a > 35.0 and a < 65.0: sink[v] = -v.linear_velocity.y)
	for v in vs: var far := C.flat(v.global_position - x[v]).length(); check(v.drive.landed and v.hull > 0.80 and sink[v] > 5.0 and sink[v] < 14.0 and far > 180.0, v.id + ": engine dead in cruise, glides, flares and lands", "sank %.0f m/s, %.0f m far from 120 m up, touchdown %.1f m/s down and %.0f m/s forward, hull %.2f" % [sink[v], far, hit[v], low[v], v.hull])
	# ---- nothing done at all: no gentle landing
	await again(vs, 120.0, 0.0); for v in vs: v.comp.engine = 0.0; v.set_engine(false); low[v] = 0.0
	await each(vs, 14.0, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = 0.0; low[v] = minf(low[v], v.linear_velocity.y))
	for v in vs: check(low[v] < -11.0 and (v.wrecked or v.hull < 0.75), v.id + ": engine dead and nobody touches the collective: a crash", "hits the ground with %.0f m/s, hull %.2f" % [-low[v], v.hull])
	# ---- the collective has to go down: pulling, the rotor dies
	await again(vs, 400.0); for v in vs: v.comp.engine = 0.0; v.set_engine(false)
	await each(vs, 2.5, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = 0.5)
	for v in vs: low[v] = v.drive.spool; check(low[v] < 0.86, v.id + ": pulling up without an engine eats the rotor speed", "%.0f%% after 2.5 s" % (low[v] * 100.0))
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = -1.0)
	for v in vs: check(v.drive.spool > low[v] + 0.03, v.id + ": collective down brings it back", "%.0f%%" % (v.drive.spool * 100.0))
	# ---- tail rotor, in the hover
	await again(vs, 400.0)
	await each(vs, 1.0, func(v: Vehicle) -> void: hand(v, 0.0, 0.0, 414.0)); for v in vs: v.comp.tail = 0.0
	await each(vs, 4.0, func(v: Vehicle) -> void: hand(v, 0.0, 0.0, 414.0))
	for v in vs: var r := rad_to_deg(v.angular_velocity.y); check(absf(r) > 110.0 and absf(r) < 260.0 and (r > 0.0) == (v.side == C.Side.EAST), v.id + ": no tail rotor in the hover, it spins", "%.0f deg/s to the %s" % [absf(r), "left" if r > 0.0 else "right"]); low[v] = absf(r)
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = -1.0)
	for v in vs: check(absf(rad_to_deg(v.angular_velocity.y)) < low[v] * 0.45, v.id + ": collective down slows the spin", "%.0f deg/s" % absf(rad_to_deg(v.angular_velocity.y)))
	# ---- tail rotor, at speed
	await again(vs, 400.0, 50.0, 250.0)
	await each(vs, 2.0, func(v: Vehicle) -> void: hand(v, 12.0, 0.0, 414.0)); for v in vs: v.comp.tail = 0.0
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, 12.0, 0.0, 414.0))
	for v in vs: check(absf(rad_to_deg(v.angular_velocity.y)) < 12.0 and absf(rad_to_deg(v.drive.slip)) > 3.0 and absf(rad_to_deg(v.drive.slip)) < 28.0, v.id + ": no tail rotor at %.0f km/h, it only flies crooked" % (C.flat(v.linear_velocity).length() * 3.6), "%.0f deg/s, nose %.0f deg out" % [absf(rad_to_deg(v.angular_velocity.y)), absf(rad_to_deg(v.drive.slip))]); x[v] = 0.0; low[v] = 0.0
	await each(vs, 32.0, func(v: Vehicle) -> void:
		hand(v, clampf(-fwd(v) * 1.2, -11.0, 8.0), 0.0, 414.0); if x[v] < 60.0: low[v] = C.flat(v.linear_velocity).length()
		x[v] = maxf(x[v], absf(rad_to_deg(v.angular_velocity.y))))
	for v in vs: check(x[v] > 90.0, v.id + ": slow down and the spin comes back", "%.0f deg/s, it started at %.0f km/h" % [x[v], low[v] * 3.6]); v.set_engine(false)
	await each(vs, 6.0, func(v: Vehicle) -> void: hand(v, 0.0); v.drive.lift = -1.0)
	for v in vs: check(absf(rad_to_deg(v.angular_velocity.y)) < 45.0, v.id + ": engine off, no torque, no spin", "%.0f deg/s" % absf(rad_to_deg(v.angular_velocity.y)))
	# ---- tail rotor gone in the hover: down on the rotor alone, engine off, everybody lives
	await again(vs, 60.0); await secs(0.5); for v in vs: v.comp.tail = 0.0; hit[v] = 0.0
	await each(vs, 22.0, func(v: Vehicle) -> void: var a: float = v.drive.air; hand(v, 0.0); v.set_engine(false); v.drive.lift = clampf((-sqrt(1.0 + 10.0 * maxf(a - 0.8, 0.0)) - v.linear_velocity.y) * 0.5, -1.0, 1.0) if a < 28.0 and not v.drive.landed else -1.0; if not v.drive.landed: hit[v] = v.linear_velocity.y)
	for v in vs: check(v.drive.landed and v.hull > 0.7 and v.driver() != null and not v.driver().dead, v.id + ": tail rotor gone, engine off, autorotates down", "touchdown %.1f m/s, turning %.0f deg/s, hull %.2f" % [hit[v], absf(rad_to_deg(v.angular_velocity.y)), v.hull])
	# ---- half an engine: not enough to hover, enough to fly
	await again(vs, 400.0, 30.0, 250.0); for v in vs: v.comp.engine = 0.24
	await each(vs, 14.0, func(v: Vehicle) -> void: hand(v, clampf((30.0 - fwd(v)) * 1.5 + 3.0, -10.0, 14.0), 0.0, 414.0))
	for v in vs: x[v] = v.global_position.y; check(v.global_position.y > 398.0 and v.drive.spool > 0.88, v.id + ": a shot-up engine still carries it at 110 km/h", "%+.0f m in 14 s, rotor %.0f%%" % [v.global_position.y - 414.0, v.drive.spool * 100.0])
	await each(vs, 34.0, func(v: Vehicle) -> void: hand(v, clampf((0.0 - fwd(v)) * 1.5, -10.0, 14.0), 0.0, 414.0))
	for v in vs: check(v.global_position.y < x[v] - 12.0 and v.drive.spool < 0.9, v.id + ": but not in the hover", "%.0f m lost, going down %.0f m/s, rotor %.0f%%" % [x[v] - v.global_position.y, -v.linear_velocity.y, v.drive.spool * 100.0])
	# ---- main rotor
	await again(vs, 80.0); for v in vs: v.comp.rotor = 0.0; low[v] = 0.0
	await each(vs, 9.0, func(v: Vehicle) -> void: v.drive.lift = 1.0; low[v] = minf(low[v], v.linear_velocity.y))
	for v in vs: check(low[v] < -20.0 and (v.wrecked or v.burning >= 0.0 or v.hull < 0.05), v.id + ": no main rotor, no helicopter", "hits the ground with %.0f m/s, hull %.2f, burning %.1f, %.0f m up, lod %d" % [-low[v], v.hull, v.burning, v.altitude(), v.sim_lod])
	await away(vs)

## AI pilots: what they make of a dead engine, a lost tail rotor and a fire.
func crew() -> void:
	var ai: AIDirector = load("res://src/ai/ai_director.gd").new(); world.ai = ai; world.add_child(ai); ai.verbose = args.get("v", "0") == "1"; world.cam_pos = Vector3(0, 60, 0)
	for id: String in ids("heli"):
		var fac := "east" if id.ends_with("east") else "west"
		for what: String in ["engine", "tail", "fire"]:
			var g := ai.spawn_crewed(id, fac, Vector3(-300, 14, 0), -PI / 2, {"k": "move", "p": Vector3(300, 14, 60)}); var v := g.vehicles[0]; var n := g.members.size(); await until(func() -> bool: return v.altitude() > 38.0 and v.linear_velocity.length() > 24.0 or v.wrecked, 60.0); var h := v.altitude(); var sp := v.linear_velocity.length(); await secs(1.0)
			match what:
				"engine": v.comp.engine = 0.0
				"tail": v.comp.tail = 0.0
				"fire": v.ignite(); v.burning = 25.0
			var hit := 0.0; var t := 0.0
			while t < 40.0 and not v.wrecked and not (v.crew_count() == 0): await get_tree().physics_frame; t += 1.0 / 60.0; hit = v.linear_velocity.y if not v.drive.landed else hit
			var alive := 0; for m in g.members: if is_instance_valid(m) and not m.dead: alive += 1
			check(alive >= n - 1 and (what == "fire" or v.hull > 0.45), "%s crew survives: %s" % [id, {"engine": "engine dead", "tail": "tail rotor gone", "fire": "on fire"}[what]], "from %.0f m and %.0f m/s, touchdown %.1f m/s after %.0f s, hull %.2f, %d of %d alive, %d still aboard" % [h, sp, hit, t, v.hull, alive, n, v.crew_count()]); await clear()
	for what: String in ["engine", "tail"]:
		var g := ai.spawn_crewed("jet_cas_west", "west", Vector3(-400, 14 + 260, 0), -PI / 2, {"k": "move", "p": Vector3(3000, 14, 0)}); var v := g.vehicles[0]; Sandbox.launch(v, -PI / 2, 130.0); await secs(3.0); v.comp[what] = 0.0; var h := v.altitude(); var t := await until(func() -> bool: return v.crew_count() == 0 or v.wrecked, 25.0); var m: Soldier = g.members[0] if g.members else null; var down := await until(func() -> bool: return m == null or not is_instance_valid(m) or m.dead or m.on_ground, 60.0)
		check(t >= 0.0 and m and is_instance_valid(m) and not m.dead and down >= 0.0, "jet pilot jumps: %s" % ("engine dead" if what == "engine" else "tail shot off"), "at %.0f m, out after %.1f s, on the ground after %.0f s" % [h, t, down]); await clear()

func clear() -> void:
	for g in world.ai.groups.duplicate(): for m: Soldier in g.members.duplicate(): if is_instance_valid(m): m.queue_free()
	for v: Vehicle in world.vehicles.duplicate(): if is_instance_valid(v): v.queue_free()
	world.ai.groups.clear(); world.ai.brains.clear(); world.ai.crews.clear(); await ticks(5)

# ================================================================ aeroplanes
## Hold a pitch angle and wings level (or a bank).
func steer(v: Vehicle, want_pitch: float, want_roll := 0.0) -> void:
	v.drive.stick.y = clampf((want_pitch - pitch(v)) * 4.0 - (v.global_basis.inverse() * v.angular_velocity).x * 0.6, -1, 1); v.drive.stick.x = clampf((want_roll - roll(v)) * 2.2, -1, 1)

func planes() -> void:
	for id: String in ids("plane"):
		var v := put(id, Vector3(-480, 0, -250), -PI / 2); await secs(1.5); var d: DriveAir = v.drive; var vs: float = v.def.stall
		check(d.grounded == 3 and tilt(v) < 4.0 and v.linear_velocity.length() < 0.15, id + " sits on its wheels", "tilt %.1f, %.2f m/s" % [tilt(v), v.linear_velocity.length()]); d.throttle = 1.0; d.flaps = 0.5; var x0 := v.global_position.x; var lift := -1.0; var t := 0.0
		while t < 40.0:
			await get_tree().physics_frame; t += 1.0 / 60.0
			if d.speed > vs * 1.05: steer(v, 0.16)
			else: v.drive.stick = Vector2.ZERO
			if d.air > 3.0 and d.grounded == 0 and lift < 0.0: lift = v.global_position.x - x0
			if d.air > 40.0: break
		check(lift > 0.0 and lift < 900.0, id + " takes off", "%.0f m of runway, %.0f m/s, %.1f s" % [lift, d.speed, t]); d.gear_down = false; d.flaps = 0.0; var top := 0.0
		for k in 60 * 12: await get_tree().physics_frame; steer(v, 0.22)
		var h := v.global_position.y; for k in 60 * 45: await get_tree().physics_frame; steer(v, clampf((h - v.global_position.y) * 0.004 - v.linear_velocity.y * 0.012 + 0.03, -0.3, 0.3)); top = maxf(top, d.speed)
		check(top > v.def.vmax * 0.8 and top < v.def.vmax * 1.12, id + " top speed in level flight", "%.0f of %.0f m/s, height kept within %.0f m, aoa %.1f" % [top, v.def.vmax, absf(v.global_position.y - h), rad_to_deg(d.aoa)])
		d.throttle = 0.7; var y1 := yaw(v); var turned := 0.0; var g := 0.0; h = v.global_position.y
		for k in 60 * 12:
			await get_tree().physics_frame; steer(v, 0.05, 1.1); v.drive.stick.y = 0.55; var y2 := yaw(v); turned -= angle_difference(y1, y2); y1 = y2; g = maxf(g, d.g_load)
		var book := rad_to_deg(9.81 * tan(1.1) / d.speed) * 11.0; check(rad_to_deg(turned) > book * 0.75, id + " turns right", "%.0f deg in 12 s at %.0f m/s (a textbook turn: %.0f), %.1f g, height %+.0f m" % [rad_to_deg(turned), d.speed, book, g, v.global_position.y - h])
		g = 0.0; for k in 60 * 5: await get_tree().physics_frame; steer(v, 0.05, 1.35); v.drive.stick.y = 1.0; g = maxf(g, d.g_load)
		check(g > (2.4 if v.def.get("prop", false) else 4.5) and not d.stalled, id + " pulls hard", "%.1f g at %.0f m/s" % [g, d.speed])
		# stall: idle and hold the nose up, then recover
		v.global_position.y = 900.0; for k in 60 * 5: await get_tree().physics_frame; steer(v, 0.0)
		d.throttle = 0.0; d.brake = 1.0; var st := false; var lo := 999.0
		for k in 60 * 60:
			await get_tree().physics_frame; if d.speed > vs * 1.3: steer(v, 0.02)
			else: v.drive.stick = Vector2(0, 1)
			if d.stalled: st = true; lo = d.speed; break
		h = v.global_position.y; var deep := h; d.brake = 0.0; for k in 60 * 7: await get_tree().physics_frame; v.drive.stick = Vector2(0, 1); deep = minf(deep, v.global_position.y)
		var nose := rad_to_deg(pitch(v)); d.throttle = 1.0
		for k in 60 * 16:
			await get_tree().physics_frame; deep = minf(deep, v.global_position.y); if k < 180: v.drive.stick = Vector2.ZERO
			else: steer(v, -0.25 if d.speed < vs * 1.3 else 0.08)
		check(st and h - deep > 15.0 and d.speed > vs * 1.05 and tilt(v) < 40.0 and v.drive.air > 100.0, id + " stalls and recovers", "at %.0f m/s with the stick held back; 7 s later the nose points %.0f deg, lost %.0f m, now %.0f m/s" % [lo, nose, h - deep, d.speed])
		# landing: placed on a 3 degree final
		d.throttle = 0.3; d.gear_down = true; d.gear_t = 1.0; d.flaps = 1.0; d.flap_t = 1.0; var td := Vector3(-430, 14, -250); var va := vs * 1.25; v.global_transform = Transform3D(Basis(Vector3.UP, -PI / 2), td + Vector3(-900, 47, 0)); v.linear_velocity = Vector3(va, -va * 0.05, 0); v.angular_velocity = Vector3.ZERO; v.reset_physics_interpolation(); v._pv = v.linear_velocity; var tv := 0.0; t = 0.0
		while t < 70.0:
			await get_tree().physics_frame; t += 1.0 / 60.0; var gone := v.global_position.x - td.x; var alt := v.global_position.y - 14.0; var vy := -va * 0.052 if alt > 9.0 else -maxf(0.7, alt * 0.28)
			if d.grounded == 0: steer(v, clampf(0.06 + (vy - v.linear_velocity.y) * 0.035, -0.18, 0.20)); d.throttle = clampf(0.34 + (va * (1.0 if alt > 6.0 else 0.9) - d.speed) * 0.08, 0.0, 1.0); tv = v.linear_velocity.y; d.pedal = 0.0
			else: d.throttle = 0.0; d.brake = 1.0; d.stick = Vector2.ZERO; d.pedal = clampf((v.global_position.z + 250.0) * -0.03, -0.4, 0.4)
			if d.grounded >= 2 and v.linear_velocity.length() < 1.0: break
			if gone > 2000.0 or v.wrecked: break
		check(d.grounded >= 2 and v.linear_velocity.length() < 1.5 and v.hull > 0.9 and not v.wrecked, id + " lands and stops", "touchdown %.1f m/s down, stops after %.0f m, hull %.2f" % [tv, v.global_position.x - td.x, v.hull])
		v.queue_free(); await ticks(3)

func squadron() -> Array[Vehicle]:
	var o: Array[Vehicle] = []; var i := 0
	for id: String in ids("plane"): var v := put(id, Vector3(-400.0 + i * 90.0, 0, -250), 0.0); o.append(v); i += 1
	await ticks(3); return o

func fly_at(v: Vehicle, i: int, sp: float, h := 1500.0) -> void:
	var d: DriveAir = v.drive; v.repair(); v.fuel = 1.0; v.set_engine(true); d.ready(); d.gear_down = false; d.gear_t = 0.0; d.flaps = 0.0; d.flap_t = 0.0; d.stick = Vector2.ZERO; d.pedal = 0.0; d.throttle = clampf(pow(sp / v.def.vmax, 2.0) + 0.05, 0.1, 1.0)
	var q := pow(sp / float(v.def.stall), 2.0); d.trim = deg_to_rad((2.04 / q - 0.28) / 0.110); v.global_transform = Transform3D(Basis(Vector3.RIGHT, d.trim), Vector3(-400.0 + i * 90.0, h, -250)); v.linear_velocity = Vector3(0, 0, -sp); v._pv = v.linear_velocity; v.angular_velocity = Vector3.ZERO; v.reset_physics_interpolation()

## How the air talks back to aeroplanes.
func wind() -> void:
	var vs := await squadron(); var a := {}; var b := {}
	var rud := func(share: float) -> Dictionary:
		var o := {}; for i in vs.size(): fly_at(vs[i], i, lerpf(float(vs[i].def.stall) * 1.25, float(vs[i].def.vmax) * 0.95, share))
		await each(vs, 1.0, func(v: Vehicle) -> void: steer(v, v.drive.trim))
		for v in vs: v.drive.pedal = 1.0
		await each(vs, 3.0, func(v: Vehicle) -> void: steer(v, v.drive.trim)); for v in vs: o[v] = [absf(rad_to_deg(v.drive.slip)), yaw(v)]
		await each(vs, 2.0, func(v: Vehicle) -> void: steer(v, v.drive.trim)); for v in vs: o[v].append(absf(rad_to_deg(angle_difference(o[v][1], yaw(v)))) / 2.0)
		return o
	var s: Dictionary = await rud.call(0.0); var f: Dictionary = await rud.call(1.0)
	for v in vs: check(s[v][0] > 8.0 and f[v][0] < 6.0 and f[v][0] > 1.5 and f[v][2] < 4.0, v.id + ": the rudder fades with speed", "full pedal: nose %.0f deg out of the wind when slow, %.0f deg at top speed, then turns %.1f deg/s" % [s[v][0], f[v][0], f[v][2]])
	# rudder alone rolls it the same way
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 1.8); vs[i].drive.pedal = 1.0
	await secs(3.0); for v in vs: check(rad_to_deg(roll(v)) > 5.0, v.id + ": rudder alone also banks it", "%.0f deg right after 3 s" % rad_to_deg(roll(v)))
	# hands off, trimmed: straight and level
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.vmax) * 0.6)
	for v in vs: a[v] = v.global_position.y
	await secs(10.0); for v in vs: check(absf(v.global_position.y - a[v]) < 60.0 and absf(rad_to_deg(roll(v))) < 6.0 and absf(rad_to_deg(pitch(v))) < 8.0, v.id + " flies on hands off", "%+.0f m in 10 s, nose %.0f deg" % [v.global_position.y - a[v], rad_to_deg(pitch(v))]); a[v] = v.global_position.y; v.drive.throttle = 1.0
	await secs(8.0); for v in vs: check(v.global_position.y > a[v] + 4.0, v.id + ": full power, it speeds up and climbs", "%+.0f m, %.0f m/s" % [v.global_position.y - a[v], v.drive.speed])
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 2.0); vs[i].drive.throttle = 0.0
	for v in vs: a[v] = v.global_position.y; b[v] = rad_to_deg(pitch(v))
	await secs(9.0); for v in vs: check(v.global_position.y < a[v] - 8.0 and v.linear_velocity.y < -2.2, v.id + ": power off, it slows down and the nose drops", "%+.0f m, going down %.0f m/s, nose %.0f to %.0f deg, %.0f m/s" % [v.global_position.y - a[v], -v.linear_velocity.y, b[v], rad_to_deg(pitch(v)), v.drive.speed])
	# banked without pulling: it falls into the turn; with pulling it goes round level
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 2.2)
	await each(vs, 2.5, func(v: Vehicle) -> void: v.drive.stick.x = clampf((1.05 - roll(v)) * 2.2, -1, 1))
	for v in vs: a[v] = yaw(v); b[v] = v.global_position.y; v.drive.stick = Vector2.ZERO
	await secs(4.0); for v in vs: check(rad_to_deg(angle_difference(a[v], yaw(v))) < -8.0 and v.linear_velocity.y < -4.0, v.id + ": banked and let go, it slides into a descending turn", "%.0f deg, going down %.0f m/s" % [rad_to_deg(angle_difference(a[v], yaw(v))), -v.linear_velocity.y])
	await away(vs)

## Aeroplanes with something missing.
func broken() -> void:
	var vs := await squadron(); var a := {}; var b := {}
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 1.9); vs[i].comp.engine = 0.0; vs[i].set_engine(false)
	var glide := func(v: Vehicle) -> void: steer(v, clampf((v.drive.speed - float(v.def.stall) * 1.45) * 0.008 - 0.06, -0.2, 0.06))
	await each(vs, 34.0, glide); for v in vs: a[v] = v.global_position
	await each(vs, 24.0, glide)
	for v in vs: var fell: float = (a[v] as Vector3).y - v.global_position.y; var far := C.flat(v.global_position - a[v]).length(); check(far / maxf(fell, 1.0) > 5.0 and far / maxf(fell, 1.0) < 20.0 and v.drive.speed > float(v.def.stall) * 1.05, v.id + ": engine dead, it glides", "%.0f m for every metre of height, %.0f m/s" % [far / maxf(fell, 1.0), v.drive.speed])
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 2.0); vs[i].comp.rotor = 0.35; a[vs[i]] = 0.0
	await secs(2.0); for v in vs: check(absf(rad_to_deg(roll(v))) > 8.0, v.id + ": a torn wing pulls it round", "%.0f deg after 2 s hands off" % rad_to_deg(roll(v)))
	await each(vs, 6.0, func(v: Vehicle) -> void: steer(v, 0.10)); for v in vs: check(absf(rad_to_deg(roll(v))) < 25.0, v.id + ": but the stick can hold it", "%.0f deg" % rad_to_deg(roll(v)))
	for i in vs.size(): fly_at(vs[i], i, float(vs[i].def.stall) * 2.0); vs[i].comp.tail = 0.0; a[vs[i]] = 0.0
	await each(vs, 8.0, func(v: Vehicle) -> void: steer(v, 0.03); a[v] = maxf(a[v], maxf(absf(rad_to_deg(v.drive.slip)), absf(rad_to_deg(v.drive.aoa)))))
	for v in vs: check(a[v] > 14.0, v.id + ": without a tail nobody keeps it straight", "%.0f deg off the wind" % a[v])
	await away(vs)
