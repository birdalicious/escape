class_name AIPilot
extends RefCounted
## Flies one helicopter or aeroplane: take-off, transit, landing, orbits, attack runs, flares and hard turns.

var c: AICrew; var v: Vehicle; var w: World; var dr: DriveAir; var heli := true
var mode := "rest"; var t_mode := 0.0; var dest := Vector3.INF; var lz := Vector3.INF; var want_land := false; var agl := 45.0; var cruise := 0.8
var tgt: Contact; var tp := Vector3.INF; var ring := 300.0; var side := 1.0; var next_run := 0.0; var runs := 0; var evade_until := 0.0; var evade_yaw := 0.0; var floor_y := 0.0; var floor_t := 0.0; var fired := 0; var hit_t := -99.0; var home := Vector3.INF; var home_yaw := 0.0; var runway := []; var gate := Vector3.INF; var been := false; var lz_t := 0.0; var seek := 0; var asked := Vector3.INF; var stuck_t := 0.0; var hull0 := 1.0; var pull_t := -9.0; var clip := 0

const SLOPE_AT := [15.0, 35.0, 60.0, 90.0, 130.0, 180.0, 240.0, 320.0, 420.0, 540.0, 680.0]

func _init(crew: AICrew) -> void:
	c = crew; v = c.v; w = c.w; dr = v.drive; heli = v.def.kind == "heli"; home = v.global_position; home_yaw = C.yaw_of(-v.global_basis.z); side = 1.0 if randf() < 0.5 else -1.0; agl = 42.0 + randf() * 14.0 if heli else 190.0 + randf() * 60.0
	if v.altitude() > 8.0: set_mode("hold"); dest = v.global_position

func set_mode(m: String) -> void:
	if m != mode: mode = m; t_mode = Game.time

func since() -> float: return Game.time - t_mode
func up() -> bool: return not dr.landed and v.altitude() > 3.0

# ================================================================ orders
func go(p: Vector3, land := false) -> void:
	if asked.distance_to(p) < 20.0 and want_land == land: return
	asked = p
	if mode in ["rest", "down"] and (C.flat(v.global_position - p).length() < 25.0 or land and not heli): dest = p; want_land = land; return
	dest = p; want_land = land; lz = Vector3.INF; seek = 0; been = false; gate = Vector3.INF
	if land or tgt == null or mode not in ["run", "break", "stand", "orbit", "line", "away"]: set_mode("fly" if heli or up() else "roll")

func hold() -> void:
	if mode in ["rest", "down", "land"]: return
	if mode != "hold": asked = Vector3.INF; want_land = false; dest = v.global_position; set_mode("hold")

## Nothing to do: go down where we are, or stay down.
func rest() -> void:
	if mode in ["rest", "down"]: return
	if not heli: hold(); return
	if mode != "land": asked = Vector3.INF; dest = v.global_position; want_land = true; lz = Vector3.INF; seek = 0; set_mode("fly")

func arrived() -> bool:
	if want_land: return mode in ["down", "rest"] and (dr.landed or v.altitude() < 1.5 and v.linear_velocity.length() < 1.0)
	return been or mode == "hold" or dest != Vector3.INF and C.flat(v.global_position - dest).length() < (60.0 if heli else maxf(700.0, v.linear_velocity.length() * 7.0))

## Weapons aboard that can still hurt something.
func armed() -> bool:
	if v.pilot_gun: for m in v.pilot_gun.mounts: if m.total() > 0: return true
	for t in v.turrets: if t.gunner() and t.mount() and t.mount().total() > 0: return true
	return false

func fight(foe: Dictionary) -> void:
	if mode in ["rest", "down"] and (v.def.threat == "soft" or not armed()): return
	if want_land and c.group and c.group.get("cargo_run") == true: return                       # passengers first
	tp = foe.p; tgt = foe.c
	if not armed(): return
	if mode in ["rest", "down", "roll"]:
		if not heli and mode == "roll": return
		set_mode("fly" if heli else "roll"); dest = tp; want_land = false; return
	if mode in ["run", "break", "stand", "orbit", "up", "line", "away"]: return
	if heli: _choose_attack()
	else: set_mode("line")

func _choose_attack() -> void:
	var has_turret := false; for t in v.turrets: if t.mounts.size() and t.mounts[0].ammo().cal >= 20.0 and t.gunner() and t.mounts[0].total() > 0: has_turret = true
	if has_turret: ring = 650.0 if not c.group or c.group.foe.get("air", 0) == 0 else 500.0; set_mode("stand"); next_run = Game.time + randf_range(12.0, 24.0)
	elif v.pilot_gun and _pilot_rounds() > 0: _trim = Vector2.ZERO; set_mode("run" if C.flat(tp - v.global_position).length() > 600.0 or runs == 0 and C.flat(tp - v.global_position).length() > 430.0 else "break")
	else: ring = 170.0; set_mode("orbit")

func _pilot_rounds() -> int:
	var n := 0; if v.pilot_gun: for m in v.pilot_gun.mounts: if not m.def.has("lock") and not m.def.get("bomb", false): n += m.total()
	return n

# ================================================================ clock
func tick(dt: float) -> void:
	if v.pilot_gun: v.pilot_gun.trigger = false; v.pilot_gun.raw = true
	_danger()
	if tgt and (tgt.gone() or c.group == null or want_land and c.group.order().get("k", "") in ["rtb", "pickup"] or c.group.state != "combat" and tgt.age() > (45.0 if heli else 90.0)):
		tgt = null; if mode in ["run", "break", "stand", "orbit", "line"]: set_mode("hold" if dest == Vector3.INF else "fly"); if dest == Vector3.INF: dest = v.global_position
	if tgt: tp = tgt.guess() if tgt.age() > 1.0 else (tgt.o as Node3D).global_position
	if heli: _heli(dt)
	else: _plane(dt)

func _danger() -> void:
	if v.hull < hull0 - 0.005: hit_t = Game.time
	hull0 = v.hull
	var hot := Game.time - v.radar_lock_t < 0.7
	if hot and v.flares > 0 and Game.time - v.flare_t > 1.1: v.drop_flares(); if c.group: c.group.tally("flares")
	if (hot or Game.time - hit_t < 0.4) and Game.time > evade_until and up(): evade_until = Game.time + 3.2; evade_yaw = C.yaw_of(v.linear_velocity if v.linear_velocity.length() > 6.0 else -v.global_basis.z) + (1.2 if randf() < 0.5 else -1.2); if c.group: c.group.tally("evades")

## Top of whatever stands here: water, trees, masts and towers.
func _solid(x: float, z: float) -> float:
	return maxf(maxf(w.height_at(x, z) + (11.0 if w.data.forest(x, z) > 0.12 else 0.0), w.data.water_y(x, z)), w.structs.top(x, z))

## Highest ground (or water) we are about to cross.
func _floor(ahead: float) -> float:
	if Game.time < floor_t: return floor_y
	floor_t = Game.time + 0.15; var p := v.global_position; var vel := C.flat(v.linear_velocity); var hi := -1e9
	for i in 12: var q := p + vel * ahead * i / 11.0; hi = maxf(hi, _solid(q.x, q.z) if i > 0 else maxf(w.height_at(q.x, q.z), w.data.water_y(q.x, q.z)))
	floor_y = maxf(hi, 0.0); return floor_y

# ================================================================ helicopter
func _heli(dt: float) -> void:
	if mode == "rest":
		dr.stick = Vector2.ZERO; dr.pedal = 0.0; dr.climb_goal = NAN; dr.lift = -1.0
		if v.engine_on and since() > 12.0: v.set_engine(false)
		return
	if not fit(): _emergency(); return
	if not v.engine_on: v.set_engine(true); v.unpark()
	if dr.landed and dr.spool < 0.93 and mode != "down": dr.lift = -1.0; dr.climb_goal = NAN; dr.stick = Vector2.ZERO; dr.pedal = 0.0; return
	var p := v.global_position; var vel := C.flat(v.linear_velocity); var yaw := C.yaw_of(-v.global_basis.z); var vmax: float = v.def.vmax; var flo := _floor(7.0)
	if Game.time < evade_until and mode not in ["land", "down"]: _fly(C.dir_from(evade_yaw, 0.0) * vmax * 0.75, evade_yaw, flo + maxf(16.0, agl * 0.5), dt); return
	match mode:
		"fly":
			var to := C.flat(dest - p); var dist := to.length(); var sp := minf(vmax * cruise, sqrt(2.0 * 1.9 * maxf(0.0, dist - 6.0)) + 1.0); var dirv := to / maxf(dist, 0.1)
			if dist < 55.0: been = true
			if dist < 420.0: _seek()
			if dist < 14.0 and vel.length() < 5.0: set_mode("land" if want_land and lz != Vector3.INF else "hold"); return
			var climb_first := v.altitude() < 12.0 and dist > 60.0; if climb_first: sp = minf(sp, 5.0 + v.altitude())
			_fly(dirv * sp, C.yaw_of(to) if dist > 30.0 else yaw, flo + (agl if dist > 260.0 else lerpf(16.0, agl, dist / 260.0)), dt)
		"land":
			if lz == Vector3.INF: set_mode("hold"); return
			var e := C.flat(lz - p); var d2 := e.length(); var alt := p.y - lz.y; var vy := -clampf(alt * 0.32, 0.9, 5.5 if alt < 30.0 else minf(11.0, 5.5 + (alt - 30.0) * 0.12)) if d2 < 3.5 or d2 < 7.0 and alt > 14.0 else clampf((lz.y + 13.0 - p.y) * 0.4, -3.0, 3.0)
			_fly((e * 0.42).limit_length(8.0), yaw, NAN, dt, vy); stuck_t = stuck_t + dt if alt < 1.6 and v.linear_velocity.length() < 0.25 else 0.0; if dr.landed or stuck_t > 1.5: stuck_t = 0.0; set_mode("down"); been = true; dr.climb_goal = NAN
			if since() > 9.0 and d2 < 8.0 and _busy(lz): lz = Vector3.INF; seek += 1; set_mode("fly")
			if since() > 45.0: set_mode("fly"); lz = Vector3.INF; seek += 3; dest = p + C.dir_from(randf() * TAU, 0.0) * 40.0
		"down":
			dr.stick = Vector2.ZERO; dr.pedal = 0.0; dr.climb_goal = NAN; dr.lift = -1.0; if not dr.landed and since() > 2.0 and v.altitude() > 4.0: set_mode("land")
			if since() > 20.0 and (c.group == null or c.group.order().get("k", "") in ["", "stay", "guard"] or c.group.oi >= c.group.orders.size()): set_mode("rest")
		"hold":
			_seek(); if want_land and lz != Vector3.INF: set_mode("fly"); return
			var e := C.flat(dest - p); _fly((e * 0.3).limit_length(12.0), yaw, flo + agl * 0.8, dt)
		"orbit", "stand": _circle(dt, flo, yaw, vmax)
		"run": _heli_run(dt, flo, yaw, vel, vmax)
		"break":
			var away := C.flat(p - tp).normalized(); var dirv := away.rotated(Vector3.UP, side * 0.7); _fly(dirv * vmax * 0.8, C.yaw_of(dirv), flo + agl * 0.8, dt)
			if since() > 5.0 and C.flat(p - tp).length() > 820.0 or since() > 26.0:
				_trim = Vector2.ZERO
				if tgt and _pilot_rounds() > 0: set_mode("run")
				elif tgt: _choose_attack()
				else: set_mode("fly")

## Around the target. "stand" keeps the nose on it (chin gun, missiles), "orbit" shows it a door gunner.
func _circle(dt: float, flo: float, yaw: float, vmax: float) -> void:
	var p := v.global_position; var to := C.flat(tp - p); var dist := to.length(); var dirv := to / maxf(dist, 0.1); var stand := mode == "stand"
	if not stand and v.turrets.size() == 1: side = 1.0 if (v.turrets[0].rest_yaw > 0.0) else -1.0                                  # left gun: the target stays on the left
	if since() > 14.0 and randf() < dt * 0.03 and (stand or v.turrets.size() > 1): side = -side
	var err := dist - ring; var tang := dirv.cross(Vector3.UP) * side; var sp := 9.0 if stand else 21.0; if Game.time - hit_t < 6.0: sp = minf(vmax * 0.6, sp * 2.4)
	var wv := tang * sp + dirv * clampf(err * 0.12, -16.0, vmax * 0.62); if err > 260.0: wv = dirv * minf(vmax * 0.75, 12.0 + err * 0.12)
	var wy := C.yaw_of(to) if stand or err > 260.0 else C.yaw_of(tang); _fly(wv, wy, flo + (agl if stand else 38.0), dt)
	if stand and Game.time > next_run and v.pilot_gun and _pilot_rounds() > 4 and tgt and tgt.age() < 6.0 and tgt.kind != "air": set_mode("run")

func _heli_run(dt: float, flo: float, yaw: float, vel: Vector3, vmax: float) -> void:
	var p := v.global_position; var to := C.flat(tp - p); var dist := to.length(); var g := v.pilot_gun; next_run = Game.time + randf_range(22.0, 40.0)
	if tgt == null or g == null: set_mode("fly"); return
	if dist < 260.0 or since() > 45.0: runs += 1; side = 1.0 if randf() < 0.5 else -1.0; set_mode("break"); if c.group: c.group.tally("gun_runs"); return
	var ty := C.yaw_of(to); var ey := angle_difference(yaw, ty); var line := absf(ey) < 0.5
	if not line: _trim = Vector2.ZERO; _fly(to / dist * 14.0, ty, flo + agl, dt); return
	_pick_gun(g, dist); var m := g.mount(); if m == null: set_mode("break"); return
	var reach := 950.0 if m.ammo().has("thrust") else 750.0; var alt := p.y - tp.y
	_fly(to / dist * minf(vmax * 0.62, 38.0), ty, flo + maxf(agl, 38.0), dt)
	if dist > reach: return
	# nose on the target: the impact point of rockets or guns is walked onto it
	var hit := _sight(g, 3); var tp := _ahead(); var maxt := deg_to_rad(lerpf(26.0, 34.0, v.def.agility)); var nose := -v.global_basis.z; var pit := asin(clampf(nose.y, -1.0, 1.0))
	var want_p := -atan2(alt, dist) + 0.012; var lat := ey
	if hit != Vector3.INF:
		var a := (hit - p); var b := (tp - p); var ep := atan2(b.y, C.flat(b).length()) - atan2(a.y, C.flat(a).length()); lat = angle_difference(C.yaw_of(a), C.yaw_of(b))
		if absf(ep) < 0.12 and absf(lat) < 0.12: _trim = (_trim + Vector2(ep * 2.4, lat * 2.0) * dt).clamp(Vector2(-0.16, -0.10), Vector2(0.16, 0.10))
		want_p = pit + ep * 1.1 + _trim.x
	dr.stick = dr.stick_for(Vector2(clampf(-lat * 1.0, -0.33, 0.33), clampf(-want_p, -0.4 * maxt, maxt)), 4.0); dr.pedal = clampf(-(lat + _trim.y) * 4.0 + v.angular_velocity.y * 0.4, -1.0, 1.0)
	if hit != Vector3.INF:
		var miss := C.flat(hit - tp).length(); var tol := (11.0 if m.ammo().has("thrust") else 7.0) + dist * 0.012; g.trigger = miss < tol and _clear(g, m) and v.vis != null; if g.trigger: fired += 1
var _aim_hit := Vector3.INF; var _aim_t := 1.0; var _trim := Vector2.ZERO             # trim: pitch and yaw offsets that hold the sight on the target

## Where the rounds would land now, worked out every nth tick.
func _sight(g: Turret, n: int) -> Vector3:
	if int(Game.time * 60.0) % n == 0 or _aim_hit == Vector3.INF: var q := g.fall(1.0 / 30.0, 26.0); _aim_hit = q[0]; _aim_t = clampf(q[1], 0.2, 5.0)
	return _aim_hit

## Where the target will be when they get there.
func _ahead() -> Vector3: return tp + (tgt.vel * _aim_t).limit_length(70.0) if tgt.age() < 2.0 else tp

func _pick_gun(g: Turret, dist: float) -> void:
	var bi := g.sel; var bs := 0.0
	for i in g.mounts.size():
		var m := g.mounts[i]; if heli and (m.def.has("lock") or m.def.get("bomb", false)): continue
		var r := AICrew.rate(m, tgt, dist); var s: float = float(r[0]) * (1.3 if m.ammo().has("thrust") and tgt.kind != "man" else 1.0) * (1.0 if m.reload_t <= 0.5 else 0.2) * (0.5 if m.total() < 4 and not m.def.has("lock") and not m.def.get("bomb", false) else 1.0); if s > bs: bs = s; bi = i
	if bi != g.sel: g.sel = bi; _aim_hit = Vector3.INF; _trim = Vector2.ZERO

func _clear(g: Turret, m: Mount) -> bool:
	return w.ai.friends_near(tp, c.group.side if c.group else -1, 30.0 if m.ammo().has("thrust") else 18.0) == 0 and (c.group == null or not c.group.hold_fire) and tgt != null and tgt.age() < (12.0 if tgt.kind == "man" or tgt.vel.length() > 2.0 else 60.0) and g.manned

## Velocity controller: tilt gives acceleration, collective holds the height, pedals point the nose.
## How fast a helicopter may go without meeting the hillside: every point ahead must be reachable later than it is climbable.
func _slope_speed(wv: Vector3, vel: Vector3) -> float:
	var p := v.global_position; var out := wv.length(); var dirs := [wv.normalized()]; if vel.length() > 8.0: dirs.append(vel.normalized())
	for d: Vector3 in dirs:
		for q: float in SLOPE_AT:
			var need := _solid(p.x + d.x * q, p.z + d.z * q) + 12.0 - p.y; if need > 0.0: out = minf(out, maxf(4.0, maxf(q - 25.0, 6.0) * 7.0 / need))
	return out

func _fly(wv: Vector3, wyaw: float, alt_y: float, dt: float, vy := NAN) -> void:
	var b := v.global_basis; var f := C.flat(-b.z).normalized(); var r := Vector3(-f.z, 0, f.x); var vel := C.flat(v.linear_velocity); var ag: float = v.def.agility; var maxt := deg_to_rad(lerpf(26.0, 34.0, ag)); var maxr := deg_to_rad(lerpf(38.0, 58.0, ag))
	if wv.length() > 4.0: wv = wv.limit_length(_slope_speed(wv, vel))
	var a := ((wv - vel) * 0.55 + vel * dr.drag_k(vel.length())).limit_length(6.0)
	dr.hover = false; dr.stick = dr.stick_for(Vector2(clampf(atan(a.dot(r) / 9.81), -maxr, maxr), clampf(atan(a.dot(f) / 9.81), -maxt, maxt)), 3.2); dr.pedal = clampf(-angle_difference(C.yaw_of(f), wyaw) * 1.6 + v.angular_velocity.y * 0.4, -1.0, 1.0); dr.lift = 0.3
	if is_nan(vy): vy = clampf((alt_y - v.global_position.y) * 0.42, -7.5 if v.global_position.y - alt_y < 40.0 else -11.5, 10.0)
	dr.climb_goal = vy

# ---------------------------------------------------------------- when things break
## Can it still be flown the normal way?
func fit() -> bool: return v.can_run() and v.comp.tail > 0.05 and (not heli or v.comp.rotor > 0.1) and v.burning < 0.0

## Engine or tail rotor gone, or on fire. High up and beyond saving: jump. Else no power, no torque: collective down, best glide towards open ground, flare,
## and just above it the rotor gives back what it has stored.
func _emergency() -> void:
	var p := v.global_position; var alt := p.y - maxf(w.height_at(p.x, p.z), w.data.water_y(p.x, p.z)); if v.engine_on: v.set_engine(false)
	if dr.landed: dr.stick = Vector2.ZERO; dr.pedal = 0.0; dr.climb_goal = NAN; dr.lift = -1.0; if mode != "down": set_mode("down"); been = true
	if dr.landed: return
	if alt > 75.0 and (v.comp.rotor <= 0.1 or v.burning >= 0.0): c._bail(); return
	if mode != "glide": set_mode("glide"); lz = Vector3.INF; seek = 0; lz_t = 0.0; if c.group: c.group.note("loses the " + ("engine" if not v.can_run() else ("tail rotor" if v.comp.tail <= 0.05 else "fight with the fire")) + " and goes down"); c.group.tally("autorotations")
	var vel := C.flat(v.linear_velocity); var sp := vel.length(); var vy := v.linear_velocity.y; var f := C.flat(-v.global_basis.z).normalized()
	if lz == Vector3.INF and seek < 10 and Game.time > lz_t and alt > 25.0: lz_t = Game.time + 0.3; seek += 1; lz = find_lz(p + vel * clampf(alt / 11.0, 0.0, 12.0) * 0.7, 20.0 + alt * 0.9)
	var bank := 0.0; var want := 27.0
	if lz != Vector3.INF and alt > 20.0:
		var to := C.flat(lz - p); var need := to.length(); if need > 12.0: bank = clampf(-angle_difference(C.yaw_of(vel if sp > 8.0 else f), C.yaw_of(to)) * 1.1, -0.55, 0.55)
		want = clampf(27.0 * need / maxf((alt - 6.0) * 2.6, 1.0), 9.0, 30.0)
	var nd := clampf((want - sp) * 0.024, -0.17, 0.14)
	if alt < 13.0 + sp * 1.0:                                          # flare against the drift, whichever way the nose points
		var k := clampf((sp - 1.0) * 0.040, 0.0, 0.56) if alt > 4.5 else clampf((sp - 0.6) * 0.03, 0.0, 0.20); var d := vel / maxf(sp, 0.1); nd = -k * d.dot(f); bank = -k * d.dot(Vector3(-f.z, 0, f.x)) * (1.0 if alt > 3.0 else 0.5)
	dr.hover = false; dr.climb_goal = NAN; dr.stick = dr.stick_for(Vector2(bank, nd), 3.0); dr.pedal = clampf(v.angular_velocity.y * 0.8, -1.0, 1.0)
	dr.lift = clampf((-sqrt(1.0 + 11.0 * maxf(alt - 0.6, 0.0)) - vy) * 0.5, -1.0, 1.0) if alt < 27.0 else -1.0

# ---------------------------------------------------------------- landing zones
func _busy(p: Vector3) -> bool:
	var r: float = v.def.get("rotor", 10.0) * 0.5
	for o: Vehicle in w.vehicles_near(p, r + 7.0): if o != v: return true
	return false

## Looks for a place to land, further and further afield.
func _seek() -> void:
	if not want_land or lz != Vector3.INF or Game.time < lz_t: return
	lz_t = Game.time + 0.8; lz = find_lz(dest, 25.0 + 22.0 * minf(20.0, seek)); seek += 1; if lz != Vector3.INF: dest = lz

## Our own parking place, or a painted pad: made for it, whatever stands around.
func _pad(p: Vector3) -> bool:
	if home.distance_to(p) < 6.0: return true
	for id in w.structs.near(p, 5.0): if w.structs.items[id].type == "helipad": return true
	return false

func find_lz(p: Vector3, r: float) -> Vector3:
	if _pad(p) and not _busy(p) and w.ray(w.ground(p) + Vector3(0, 45, 0), w.ground(p) + Vector3(0, 1.2, 0), C.L_WORLD, [v.get_rid()]).is_empty(): return w.ground(p)
	var rot: float = v.def.get("rotor", 10.0) * 0.5; var best := Vector3.INF; var bs := -INF
	for i in 40:
		var a := randf() * TAU; var q := p + Vector3(cos(a), 0, sin(a)) * r * sqrt(randf()) if i > 0 else p; q.y = w.height_at(q.x, q.z)
		if w.data.water_y(q.x, q.z) > q.y - 0.2 or q.y < 0.3 or w.data.forest(q.x, q.z) > 0.25: continue
		var s := 0.0; var bad := false; for j in 6: var e := q + Vector3(cos(j * 1.047), 0, sin(j * 1.047)) * (rot * 0.6 + 1.5); s = maxf(s, absf(w.height_at(e.x, e.z) - q.y))
		if s > 1.1 or _busy(q): continue
		for t: Array in w.veg.trunks_near(q, rot + 2.5): if t[1] > 0.0: bad = true; break
		if bad or not w.structs.near(q, rot + 3.0).is_empty(): continue
		if not w.ray(q + Vector3(0, 45, 0), q + Vector3(0, 1.2, 0), C.L_WORLD, [v.get_rid()]).is_empty(): continue
		var sc := -q.distance_to(p) / r - s * 0.8; if sc > bs: bs = sc; best = q; if i == 0 and s < 0.5: break
	return best

# ================================================================ aeroplane
func _hill_ahead(p: Vector3, vel: Vector3) -> bool:
	for i in range(1, 9): var q := p + vel * 0.9 * i; if q.y < _solid(q.x, q.z) + 26.0 + 2.0 * i: return true
	return false

func _plane(dt: float) -> void:
	var p := v.global_position; var b := v.global_basis.orthonormalized(); var vel := v.linear_velocity; var sp := vel.length(); var vs: float = v.def.stall; var vm: float = v.def.vmax; var alt := v.altitude(); dr.pedal = 0.0
	if mode == "rest":
		dr.throttle = 0.0; dr.brake = 1.0; dr.stick = Vector2.ZERO; if v.engine_on and since() > 15.0: v.set_engine(false)
		if since() > 8.0 and want_land and home.distance_to(p) > 30.0 and home.distance_to(p) < 3000.0 and w.listener_dist(p) > 700.0 and w.listener_dist(home) > 700.0 and not _busy(home): _park()
	if mode == "rest": return
	if not fit() and dr.grounded == 0:                                 # out over the side while there is height, else straight ahead and down
		if alt > 60.0 and since() > 1.0: c._bail(); return
		dr.throttle = 0.0; dr.gear_down = true; dr.flaps = 1.0; _point(clampf(0.02 + (30.0 - alt) * 0.003, -0.08, 0.10) if sp > vs else -0.10, 0.0); return
	if not v.engine_on and v.can_run(): v.set_engine(true); v.unpark()
	if mode == "down":
		dr.throttle = 0.0; dr.brake = 1.0 if sp < 60.0 else 0.6; dr.flaps = 1.0; dr.stick = Vector2(0, 0.0); if runway.size() == 2: _steer_ground(runway[1])
		if sp < 0.5: set_mode("rest")
		return
	if mode == "roll": _take_off(dt, p, b, vel, sp, vs, alt); return
	dr.brake = 0.0; dr.gear_down = mode == "final"; dr.flaps = 0.0 if sp > vs * 1.45 and mode != "final" else (1.0 if mode == "final" else 0.5); var cr := clampf(vm * 0.62, vs * 1.7, 170.0)
	var flo := _floor(clampf(1100.0 / maxf(sp, 40.0), 6.0, 14.0)); var safe := flo + 70.0
	if mode not in ["final", "run"] and _hill_ahead(p, vel): pull_t = Game.time + 1.2
	if Game.time < pull_t: _point(0.5 if sp > vs * 1.35 else 0.28, 0.0); dr.throttle = 1.0; return                    # pull up!
	if Game.time < evade_until and mode != "final": _nav(evade_yaw, maxf(p.y, flo + 160.0), vm, 1.15); return
	match mode:
		"up", "fly":
			var to := C.flat(dest - p); var dist := to.length(); if mode == "up" and (alt > 90.0 or since() > 25.0): set_mode("fly")
			if dist < 700.0: been = true; set_mode("approach" if want_land and _strip().size() == 2 else "hold")
			_nav(C.yaw_of(to), flo + agl, cr, 0.95 if mode == "fly" else 0.3)
		"hold":                                                    # racetrack around the destination
			var to := C.flat(dest - p); var dist := to.length(); var tang := to.normalized().rotated(Vector3.UP, side * clampf(1.57 - (dist - 850.0) / 900.0, 0.25, 2.2)); _nav(C.yaw_of(tang), flo + agl, cr * 0.9, 0.9)
		"line":
			if tgt == null: set_mode("fly"); return
			var to := C.flat(tp - p); var dist := to.length(); var err := angle_difference(C.yaw_of(-b.z), C.yaw_of(to)); if tgt.kind == "air": _dogfight(b, sp, flo, vm); return
			if dist < 1500.0 and absf(err) > 0.5: set_mode("away"); return
			_nav(C.yaw_of(to), tp.y + 330.0, cr * 0.95, 1.25); _aim_hit = Vector3.INF
			if dist < 1000.0: set_mode("away"); return
			if dist < 1850.0 and absf(err) < 0.25: set_mode("run"); _pick_gun(v.pilot_gun, dist); if c.group: c.group.note("dives on the target with " + v.pilot_gun.mount().def.get("name", v.pilot_gun.mount().id))
		"run": _dive(p, b, sp, flo, vs, cr)
		"away":                                                    # out of range, then round again
			var out := C.flat(p - tp); var hd := C.yaw_of(-b.z); _nav(hd + side * 0.35 * sin(Game.time * 1.1), flo + 170.0, vm * 0.85, 0.9)
			if v.flares > 8 and since() < 4.0 and int(Game.time * 60.0) % 70 == 0: v.drop_flares()
			if out.length() > 2150.0 or since() > 32.0:
				if tgt and armed(): set_mode("line")
				else: set_mode("fly")
		"approach": _approach(p, b, sp, flo)
		"final": _final(p, b, sp, vs, alt)
	if mode != "final" and p.y < safe and vel.y < 0.0 and mode != "run": dr.stick.y = maxf(dr.stick.y, clampf((safe - p.y) * 0.03 - vel.y * 0.03, 0.0, 1.0))

## Heading, height and speed hold with banked turns.
func _nav(yaw: float, y: float, speed_: float, max_bank: float) -> void:
	var b := v.global_basis.orthonormalized(); var vel := v.linear_velocity; var sp := vel.length(); var e := angle_difference(C.yaw_of(-b.z), yaw); var bank := clampf(atan(-e * maxf(sp, 30.0) / 25.0), -max_bank, max_bank); var climb := clampf((y - v.global_position.y) * 0.12, -28.0, 30.0)
	if sp < float(v.def.stall) * 1.25: bank *= 0.4; climb = minf(climb, 3.0)
	_point(clampf((climb - vel.y) / maxf(sp, 30.0) * 1.3 + asin(clampf(vel.y / maxf(sp, 1.0), -1.0, 1.0)) + 0.03, -0.35, 0.42), bank); dr.throttle = clampf(0.5 + (speed_ - sp) * 0.05, 0.0, 1.0)

func _point(pitch: float, roll: float) -> void: dr.stick = dr.stick_to(pitch, roll)

func _dive(p: Vector3, b: Basis, sp: float, flo: float, _vs: float, cr: float) -> void:
	var g := v.pilot_gun; if tgt == null or g == null: set_mode("fly"); return
	var to := tp - p; var dist := C.flat(to).length(); var m := g.mount(); var alt := p.y - maxf(flo, tp.y); var ahead := to.dot(-b.z) > 0.0
	var close := 520.0 if m and not m.def.get("bomb", false) else 60.0
	if dist < close or not ahead or alt < 95.0 + maxf(0.0, -v.linear_velocity.y) * 1.3 or since() > 22.0:
		runs += 1; side = -side; set_mode("away"); if c.group: c.group.tally("gun_runs")
		return
	dr.throttle = clampf(0.45 + (cr - sp) * 0.05, 0.0, 1.0)
	if m.def.get("bomb", false):                                         # bombs: fly over it, let go when the predicted impact arrives
		var hit := g.impact_point(); var e := angle_difference(C.yaw_of(-b.z), C.yaw_of(to)); _nav(C.yaw_of(to), tp.y + 260.0, cr, 0.6); dr.stick.x += clampf(-e * 2.0, -0.3, 0.3)
		if hit != Vector3.INF: var rest := C.flat(tp - hit).dot(C.flat(-b.z).normalized()); g.trigger = rest < 14.0 and rest > -40.0 and C.flat(tp - hit).length() < 45.0 and _clear(g, m)
		return
	if m.def.has("lock"):                                                # missiles: hold the nose near it until the seeker is happy
		_nav(C.yaw_of(to), tp.y + 300.0, cr, 0.7); g.lock_target = tgt.o if tgt.age() < 3.0 and to.normalized().dot(-b.z) > 0.93 else null
		if g.locked() and dist > 700.0 and Game.time - v.fired_at > 2.6 and _clear(g, m): g.trigger = true; runs += 0; if c.group: c.group.tally("missiles")
		return
	var hit := _sight(g, 2); var pit := asin(clampf(-b.z.y, -1.0, 1.0)); var ep := 0.0; var ey := 0.0
	var b2 := _ahead() - p; var a := hit - p if hit != Vector3.INF else -b.z * 2000.0; ep = atan2(b2.y, C.flat(b2).length()) - atan2(a.y, C.flat(a).length()); ey = angle_difference(C.yaw_of(a), C.yaw_of(b2))
	_trim.y = clampf(_trim.y + ey * 0.35, -0.6, 0.6) if absf(ey) < 0.06 and hit != Vector3.INF else 0.0                          # the rudder does the last degree
	var bank := clampf(-ey * 7.0, -0.7, 0.7); _point(clampf(pit + ep * 1.25, -0.55, 0.2), bank); dr.pedal = clampf(-ey * 14.0 - _trim.y, -1.0, 1.0)
	var off := Vector2(ep, ey).length(); var rk := m.ammo().has("thrust"); g.trigger = hit != Vector3.INF and off < (0.017 if rk else 0.011) and dist < (1500.0 if rk else 1250.0) and _clear(g, m)
	if g.trigger: fired += 1

func _dogfight(b: Basis, sp: float, flo: float, vm: float) -> void:
	var g := v.pilot_gun; var p := v.global_position; if g == null: set_mode("away"); return
	var to := tp - p; var dist := to.length()
	for i in g.mounts.size():
		var lk0: bool = g.mounts[i].def.get("lock", "") == "air"; if lk0 and g.mounts[i].total() > 0 and dist > 350.0 or not g.mounts[i].def.has("lock") and dist <= 350.0: g.sel = i
	var m := g.mount(); var dirv := to.normalized(); var lk: bool = m.def.has("lock"); if not lk: dirv = Ballistics.lead_fast(m.ammo_id(), m.velocity(), p, tp, tgt.vel, v.linear_velocity)
	var l := b.inverse() * dirv; var ey := atan2(l.x, -l.z); var ep := atan2(l.y, -l.z); var roll := clampf(ey * 2.6, -1.35, 1.35); if absf(ey) < 0.12: roll *= 0.5
	_point(clampf(asin(clampf(-b.z.y, -1.0, 1.0)) + (ep + absf(ey) * 0.35 if absf(ey) < 1.4 else 0.25), -0.7, 0.8), roll); dr.throttle = 1.0 if dist > 700.0 else 0.6
	if p.y < flo + 130.0: dr.stick.y = maxf(dr.stick.y, 0.5)
	if lk: g.lock_target = tgt.o if absf(ey) < 0.35 and absf(ep) < 0.35 and dist < 3800.0 else null; g.trigger = g.locked() and Game.time - v.fired_at > 3.0
	else: g.trigger = absf(ey) < 0.03 and absf(ep) < 0.03 and dist < 900.0
	if sp < float(v.def.stall) * 1.2: dr.stick.y = minf(dr.stick.y, 0.0)

# ---------------------------------------------------------------- runway work
func _strip() -> Array:
	if runway.size() == 2: return runway
	var best := []; var bd := INF
	for r: Array in w.runways: var d := v.global_position.distance_to((r[0] + r[1]) * 0.5); if d < bd: bd = d; best = r
	if best.is_empty(): return []
	var a: Vector3 = best[0]; var z: Vector3 = best[1]; runway = [a, z] if v.global_position.distance_to(a) <= v.global_position.distance_to(z) else [z, a]; return runway

func _lane_free(a: Vector3, ax: Vector3) -> bool:
	for o: Vehicle in w.vehicles_near(a + ax * 140.0, 190.0):
		if o == v or o.altitude() > 25.0: continue
		var e := o.global_position - a; var al := e.dot(ax); if absf(e.cross(ax).y) < 15.0 and al > -20.0 and al < 330.0: return false
	return true

## Somebody else is coming in just ahead of us.
func _in_the_pipe(r: Array) -> bool:
	var ax: Vector3 = (r[1] - r[0]).normalized(); var me: float = (v.global_position - (r[0] as Vector3)).dot(ax)
	for o: Vehicle in w.vehicles:
		if o == v or o.kind != "plane" or o.wrecked or o.altitude() < 3.0: continue
		var e: Vector3 = o.global_position - r[0]; var al := e.dot(ax); if al > 60.0 or al < -4000.0 or absf(e.cross(ax).y) > 130.0 or o.linear_velocity.dot(ax) < 20.0: continue
		if al - me < 1300.0 and (al > me + 1.0 or absf(al - me) <= 1.0 and o.get_instance_id() > v.get_instance_id()): return true
	return false

func _strip_free(r: Array) -> bool:
	var ax: Vector3 = (r[1] - r[0]).normalized(); var l: float = (r[0] as Vector3).distance_to(r[1])
	for o: Vehicle in w.vehicles_near((r[0] + r[1]) * 0.5, l * 0.5 + 90.0):
		if o == v or o.altitude() > 18.0: continue
		var e: Vector3 = o.global_position - r[0]; if absf(e.cross(ax).y) < 20.0: return false
	return true

func _steer_ground(p: Vector3) -> float:
	var e := angle_difference(C.yaw_of(-v.global_basis.z), C.yaw_of(p - v.global_position)); dr.pedal = clampf(-e * 2.2, -1.0, 1.0); return e

func _take_off(_dt: float, p: Vector3, b: Basis, vel: Vector3, sp: float, vs: float, alt: float) -> void:
	dr.gear_down = alt < 12.0; dr.stick = Vector2.ZERO; dr.flaps = 0.5; var r := _strip(); if dr.spool < 0.8: dr.brake = 1.0; dr.throttle = 0.0; return
	if r.is_empty():                                                 # no runway anywhere: straight ahead and hope
		r = [p, p - b.z * 900.0]; runway = r
	var ax: Vector3 = (r[1] - r[0]).normalized(); var along: float = (p - (r[0] as Vector3)).dot(ax); var off: float = absf((p - (r[0] as Vector3)).cross(ax).y); var lined := absf(angle_difference(C.yaw_of(-b.z), C.yaw_of(ax)))
	if sp < 22.0 and alt < 3.0 and (off > 9.0 or lined > 0.12 or along > r[0].distance_to(r[1]) * 0.35):          # taxi to the threshold
		var goal: Vector3 = r[0] + ax * 25.0
		if w.listener_dist(p) > 900.0 and since() > 3.0 and _lane_free(r[0], ax): var q := w.ground(r[0] + ax * 30.0); v.global_transform = Transform3D(Basis.looking_at(C.flat(ax).normalized(), Vector3.UP), q + Vector3(0, v.global_position.y - w.height_at(p.x, p.z) + 0.1, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation(); return
		if p.distance_to(goal) < 18.0 or off < 9.0 and along < r[0].distance_to(r[1]) * 0.35: goal = p + ax * 60.0 - (p - (r[0] as Vector3) - ax * along) * 1.5
		if not _lane_free(r[0], ax) and p.distance_to(r[0]) < 130.0 and absf(off) > 14.0: _steer_ground(goal); dr.throttle = 0.0; dr.brake = 1.0; return          # somebody is on the runway
		var e := _steer_ground(goal); var ws := 9.0 if absf(e) < 0.4 else 3.5; dr.throttle = clampf((ws - sp) * 0.12, 0.0, 0.45); dr.brake = clampf((sp - ws) * 0.2, 0.0, 1.0); return
	dr.throttle = 1.0; dr.brake = 0.0; if alt < 3.0: _steer_ground(p + ax * 160.0 - (p - (r[0] as Vector3) - ax * along) * 1.0)
	if sp > vs * 1.08: _point(0.17, 0.0)
	if alt > 25.0 and vel.y > 0.0: set_mode("up"); dr.gear_down = false; if dest == Vector3.INF: dest = p - b.z * 3000.0

## Nobody is looking: back to the parking place.
func _park() -> void:
	v.global_transform = Transform3D(Basis(Vector3.UP, home_yaw), home + Vector3(0, 0.1, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation(); want_land = false

## Which end to come in from: the open one, and the one that saves a lap.
func _pick_end(p: Vector3) -> void:
	var r := _strip(); if r.size() != 2: return
	var best := r; var bs := INF
	for k: Array in [[r[0], r[1]], [r[1], r[0]]]:
		var a: Vector3 = k[0]; var ax: Vector3 = (k[1] - k[0]).normalized(); var steep := 0.0; for i in 8: var q := a - ax * (400.0 + 350.0 * i); steep = maxf(steep, (w.height_at(q.x, q.z) - a.y) / (400.0 + 350.0 * i))
		var s := C.flat(p - (a - ax * 2600.0)).length() + maxf(0.0, steep - 0.03) * 150000.0 + (0.0 if (v.linear_velocity.dot(ax)) > 0.0 else 500.0); if s < bs: bs = s; best = k
	runway = best

## Circuit: fly out beside the runway on whichever side we are, turn in behind it, then down the centre line.
func _approach(p: Vector3, b: Basis, sp: float, flo: float) -> void:
	if gate == Vector3.INF: _pick_end(p)
	var r := runway; if r.size() != 2: set_mode("hold"); return
	var ax: Vector3 = C.flat(r[1] - r[0]).normalized(); var n := Vector3(-ax.z, 0, ax.x); var rel: Vector3 = C.flat(p - (r[0] as Vector3)); var along := rel.dot(ax); var lat := rel.dot(n); var vs: float = v.def.stall; var va := vs * 1.5; var rad := va * va / 9.81 / tan(0.8)
	if gate == Vector3.INF: gate = Vector3(1.0 if lat >= 0.0 else -1.0, 1.0 if along > -1300.0 - rad * 0.4 else 0.0, 0.0)              # x: side, y: still on the way out
	if gate.y > 0.5:
		var turn := -1300.0 - rad * 0.4; if along < turn: gate.y = 0.0
		var goal: Vector3 = (r[0] as Vector3) + ax * (turn - 500.0) + n * gate.x * rad * 2.1; _nav(C.yaw_of(goal - p), maxf((r[0] as Vector3).y + 210.0, flo + 80.0), va * 1.1, 1.1); dr.brake = clampf((sp - va * 1.1) * 0.05, 0.0, 1.0); return
	var ahead := clampf(rad * 1.15, 300.0, 900.0); var goal: Vector3 = (r[0] as Vector3) + ax * minf(along + ahead, 0.0); var he := absf(angle_difference(C.yaw_of(-b.z), C.yaw_of(ax)))
	var hy := C.yaw_of(goal - p); if he > 1.75 and absf(lat) > rad * 0.4: hy = C.yaw_of(-n * signf(lat))                             # still flying away from it: base leg first, so that we turn the short way
	_nav(hy, maxf((r[0] as Vector3).y + clampf(-along * 0.075, 60.0, 190.0), flo + 45.0), va if absf(lat) < rad * 2.5 else va * 1.15, 0.9)
	if along > -1000.0: gate = Vector3.INF; return                                                                                 # too late: another lap
	if absf(lat) < 110.0 and he < 0.30 and along > -3600.0 and not _in_the_pipe(r): set_mode("final"); gate = Vector3.INF
	if sp < 1.0: set_mode("rest")

func _final(p: Vector3, b: Basis, sp: float, vs: float, alt: float) -> void:
	var r := runway; var ax: Vector3 = (r[1] - r[0]).normalized(); var td: Vector3 = r[0] + ax * 110.0; var along := (p - td).dot(ax); var lat: Vector3 = C.flat((p - td) - ax * along); var h0 := p.y - td.y; var goal: Vector3 = p + ax * clampf(h0 * 4.5, 230.0, 520.0) - lat; var e := angle_difference(C.yaw_of(-b.z), C.yaw_of(goal - p))
	if h0 < 38.0 and h0 > 12.0 and (lat.length() > 24.0 or absf(angle_difference(C.yaw_of(v.linear_velocity), C.yaw_of(ax))) > 0.22) or along < -700.0 and lat.length() > 260.0: set_mode("approach"); gate = Vector3.INF; dr.throttle = 1.0; return      # that will not work out
	if h0 > 14.0 and (along > -900.0 and not _strip_free(r) or _in_the_pipe(r)): set_mode("approach"); gate = Vector3.INF; dr.throttle = 1.0; return         # somebody is still rolling: go around
	var gy: float = td.y + maxf(0.0, -along) * 0.065; var h := p.y - td.y; dr.gear_down = true; dr.flaps = 1.0
	if dr.grounded >= 1 and h < 6.0 and sp < vs * 1.35: set_mode("down"); return
	if h < 11.0 and along > -160.0: _point(0.085, clampf(-e * 0.8, -0.12, 0.12)); dr.throttle = 0.0; dr.pedal = clampf(-e * 2.0, -0.6, 0.6); return                    # flare
	var climb := clampf((gy - p.y) * 0.22 - sp * 0.065, -9.0, 4.0); _point(clampf((climb - v.linear_velocity.y) / maxf(sp, 30.0) * 1.2 + asin(clampf(v.linear_velocity.y / maxf(sp, 1.0), -1.0, 1.0)) + 0.06, -0.16, 0.22), clampf(-e * 2.0, -clampf(h * 0.011, 0.10, 0.65), clampf(h * 0.011, 0.10, 0.65))); dr.throttle = clampf(0.35 + (vs * 1.28 - sp) * 0.09, 0.0, 1.0)
	if along > 350.0 or alt < 4.0 and lat.length() > 22.0: set_mode("approach"); gate = Vector3.INF; dr.throttle = 1.0          # go around
