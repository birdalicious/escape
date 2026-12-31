class_name Turret
extends RefCounted
## A traversing gun station (or the fixed forward weapons of a pilot). Whoever sits at it sets `aim` and `trigger`.

const MIN_LAY := 0.11              # artillery never lays flatter than this (radians)
var v: Vehicle; var idx := -1; var def := {}; var fixed := false
var base: Node3D; var gun: Node3D; var muzzle: Node3D; var others := {}          # other marker name -> Node3D
var optic: Node3D; var iron: Node3D; var hand: Array = [null, null]; var barrels: Array[Vector3] = [Vector3.ZERO]
var rest_yaw := 0.0; var yaw := 0.0; var pitch := 0.0; var sup := 0.0            # sight angles and extra barrel elevation
var mounts: Array[Mount] = []; var sel := 0
var aim := Vector3.FORWARD; var manned := false; var raw := false                # raw: aim already includes ballistics (AI, artillery)
var trigger := false; var latched := false; var salvo := 0
var range_m := 300.0; var auto_range := true; var lase_t := 0.0; var zoom_i := 0
var lock_target: Node3D; var lock_t := 0.0; var on_target := false; var slewing := 0.0; var health := 1.0; var gun_health := 1.0
var masked := false; var lay := {}                                                                       # artillery: {yaw, pitch, point, tof}
var lased: Node3D; var lased_t := -100.0; var _far_t := 0.0
var shapes: Array = []; var _shape_yaw := 0.0            # collision hulls that turn with the turret: [CollisionShape3D, rest transform]
var loop: AudioStreamPlayer3D; var kick := 0.0; var _gun_rest: Transform3D

func setup(vehicle: Vehicle, i: int, d: Dictionary, root: Node3D) -> void:
	v = vehicle; idx = i; def = d; var n: Array = d.nodes; base = C.find(root, n[0]); gun = C.find(root, n[1]); muzzle = C.find(root, n[2])
	if base == null: base = root
	if gun == null: gun = base
	if muzzle == null: muzzle = gun
	_gun_rest = gun.transform; yaw = 0.0
	for k: String in ["muzzle_coax", "muzzle_atgm"]: var m := C.find(root, k); if m and idx == 0: others[k] = m
	for k: String in ["optic_gunner", "optic_commander", "sight"]: if optic == null: optic = _child(base, k)
	if optic and d.optic.has("shift"): optic.position += d.optic.shift                     # clear of its own barrel
	for j in 2: hand[j] = _child(base, ["hand_l", "hand_r"][j])
	var md := C.rel_xform(muzzle, root).basis * Vector3.FORWARD; rest_yaw = C.yaw_of(md) if absf(md.y) < 0.9 else 0.0; yaw = rest_yaw; pitch = clampf(0.0, deg_to_rad(d.pitch[0]), deg_to_rad(d.pitch[1])); aim = v.global_basis * C.dir_from(yaw, pitch) if v.is_inside_tree() else C.dir_from(yaw, pitch)
	iron = _child(base, "sight"); var y0 := deg_to_rad(d.yaw[0]); var y1 := deg_to_rad(d.yaw[1])
	if y1 - y0 < TAU - 0.01 and (yaw < y0 + 0.05 or yaw > y1 - 0.05): yaw = (y0 + y1) * 0.5; aim = v.global_basis * C.dir_from(yaw, pitch) if v.is_inside_tree() else C.dir_from(yaw, pitch); apply()          # door guns stand facing out of the door
	for w: String in d.weapons: mounts.append(Mount.new(w))
	if int(d.get("barrels", 1)) > 1:
		barrels.clear(); var found := root.find_children(n[2] + "_*", "Node3D", true, false)
		for f: Node in found: if String(f.name).substr(String(n[2]).length() + 1).is_valid_int(): barrels.append(muzzle.transform.affine_inverse() * (f as Node3D).transform.origin)
		if barrels.is_empty(): for j in int(d.barrels): barrels.append(Vector3((j % 2 - 0.5) * 0.36, (j / 2 - 0.5) * 0.24 if int(d.barrels) > 2 else 0.0, 0))
	range_m = 300.0

func setup_fixed(vehicle: Vehicle, weapons: Array, root: Node3D) -> void:
	v = vehicle; fixed = true; idx = 99; def = {"weapons": weapons, "yaw": [0, 0], "pitch": [0, 0], "speed": [0, 0], "optic": {"zooms": [1.0]}}; base = v; gun = v; muzzle = v
	for k: String in ["muzzle_cannon", "muzzle_cannon_r", "muzzle_pod_l", "muzzle_pod_r"]: var m := C.find(root, k); if m: others[k] = m
	for w: String in weapons: mounts.append(Mount.new(w))

func _child(n: Node, nm: String) -> Node3D:
	return n.find_child(nm, true, false) as Node3D

func mount() -> Mount:
	return mounts[sel] if sel < mounts.size() else null

func next_weapon() -> void:
	if mounts.is_empty(): return
	sel = (sel + 1) % mounts.size(); lock_target = null; lock_t = 0.0

func gunner() -> Soldier:
	for i in v.def.seats.size(): if (v.def.seats[i].turret == idx or fixed and v.def.seats[i].role == "driver") and v.occupants[i]: return v.occupants[i]
	return null

# ---------------------------------------------------------------- geometry
func sight_dir() -> Vector3:
	return (v.global_basis * C.dir_from(yaw, pitch)).normalized() if not fixed else (-v.global_basis.z).normalized()

## Where the eye belongs at an open mount: over the gun, or down behind its iron sights. INF: no such sights, use the head.
func eye(close: bool) -> Vector3:
	if fixed or def.optic.get("arty", false): return Vector3.INF
	if iron == null: return gun.get_global_transform_interpolated() * Vector3(0, 0.118, 0.36) if close and def.get("manual", false) else Vector3.INF
	var x := iron.get_global_transform_interpolated(); return x.origin - sight_dir() * 0.26 if close else x * (def.get("eye", Vector3(0, 0.10, 0.40)) as Vector3)

func sight_pos() -> Vector3:
	if fixed: return v.global_transform * Vector3(0, 1.5, -2.0)
	if optic: return optic.global_position
	return gun.global_position + v.global_basis.y * 0.35

func bore() -> Transform3D:
	return muzzle.global_transform

func barrel_point(m: Mount) -> Vector3:
	return _muzzle_for(m)[0]

## [position, direction]
func _muzzle_for(m: Mount) -> Array:
	var fwd := -v.global_basis.z.normalized()
	if fixed:
		var nodes: Array = []
		if m.def.get("bomb", false):
			var b := v.pylon_point(m); return [b, fwd]
		if m.def.has("lock"): var p := v.pylon_point(m); return [p, fwd]
		if m.id in ["v_hydra", "v_hydra14", "v_s8"]: nodes = [others.get("muzzle_pod_l"), others.get("muzzle_pod_r")]
		else: nodes = [others.get("muzzle_cannon"), others.get("muzzle_cannon_r")]
		nodes = nodes.filter(func(x: Variant) -> bool: return x != null)
		if nodes.is_empty(): return [v.global_transform * Vector3(0.6 if m.barrel % 2 == 0 else -0.6, 0.9, -v.half.z - 0.4), fwd]
		return [(nodes[m.barrel % nodes.size()] as Node3D).global_position, fwd]
	var mk: Node3D = muzzle; var a := DB.AMMO[m.def.feed[0][0]] as Dictionary
	if m.id.begins_with("v_coax") and others.has("muzzle_coax"): mk = others["muzzle_coax"]
	elif a.get("guide", "") in ["wire", "lock"]:
		if others.has("muzzle_atgm"): mk = others["muzzle_atgm"]
		elif a.guide == "lock": return [v.pylon_point(m), fwd]
	var x := mk.global_transform; var off := barrels[m.barrel % barrels.size()] if mk == muzzle else Vector3.ZERO
	return [x * off, (gun.global_basis * Vector3.FORWARD).normalized() if mk != others.get("muzzle_atgm") else sight_dir()]

# ---------------------------------------------------------------- per tick
func tick(dt: float) -> void:
	kick = C.damp(kick, 0.0, 6.0, dt)
	var g := gunner(); manned = g != null and g.able(); var load_k := 1.0
	if g and not g.able(): trigger = false
	if not manned and not v.remote_fire: trigger = false
	for m in mounts: if manned or m.reload_t > 0.0 and m.def.get("single", false) and v.crew_count() > 0: m.tick(dt, load_k)
	if manned and auto_range and not raw and not fixed and def.optic.get("rf", false) and g.is_human and Game.world: _auto_lase(dt)
	if not fixed: _slew(dt)
	_locks(dt)
	if manned and trigger and not v.wrecked: _fire(dt)
	else: latched = trigger; _stop_loop()
	if not trigger: latched = false; salvo = 0

func _slew(dt: float) -> void:
	var inv := v.global_basis.inverse(); var d := (inv * aim).normalized(); var ty := C.yaw_of(d); var tp := asin(clampf(d.y, -1.0, 1.0))
	if not lay.is_empty(): d = (inv * C.dir_from(lay.yaw, lay.pitch)).normalized(); ty = C.yaw_of(d); tp = asin(clampf(d.y, -1.0, 1.0))      # laid against the horizon, whatever the hull does
	var y0 := deg_to_rad(def.yaw[0]); var y1 := deg_to_rad(def.yaw[1]); var full: bool = y1 - y0 > TAU - 0.01
	if not full: ty = clampf(wrapf(ty, (y0 + y1) * 0.5 - PI, (y0 + y1) * 0.5 + PI), y0, y1)
	var lowest: float = def.pitch[0]
	if def.has("deck") and absf(wrapf(yaw - rest_yaw - PI, -PI, PI)) < deg_to_rad(def.deck[0]): lowest = def.deck[1]          # the gun cannot dip into its own engine deck
	tp = clampf(tp, deg_to_rad(lowest), deg_to_rad(def.pitch[1]))
	var k := clampf(health, 0.0, 1.0); if health <= 0.05: k = 0.0
	if not manned: slewing = 0.0; if lay.is_empty(): return
	var sy := deg_to_rad(def.speed[0]) * k * dt; var sp := deg_to_rad(def.speed[1]) * k * dt; var dy := angle_difference(yaw, ty) if full else ty - yaw; var stp := clampf(dy, -sy, sy); yaw = wrapf(yaw + stp, -PI, PI) if full else yaw + stp
	var dp := clampf(tp - pitch, -sp, sp); pitch += dp; slewing = C.damp(slewing, (absf(stp) + absf(dp)) / maxf(dt, 0.001), 10.0, dt)
	var tol := 0.012 if lay.is_empty() else 0.0006; on_target = absf(dy - stp) < tol and absf(tp - pitch) < tol
	var m := mount(); var ts := 0.0
	if m and not raw and lay.is_empty() and not DB.AMMO[m.ammo_id()].has("guide"): ts = Ballistics.zero_angle(m.ammo_id(), m.velocity(), range_m, 0.0)
	sup = C.damp(sup, ts, 12.0, dt); apply()

func apply() -> void:
	if fixed: return
	base.rotation.y = yaw - rest_yaw; gun.rotation.x = clampf(pitch + sup, deg_to_rad(def.pitch[0]) - 0.1, deg_to_rad(def.pitch[1]) + 0.05)
	gun.position = _gun_rest.origin + Basis(Vector3.RIGHT, gun.rotation.x) * Vector3(0, 0, kick)

	if not shapes.is_empty() and absf(angle_difference(yaw, _shape_yaw)) > 0.06:
		_shape_yaw = yaw; var c := Transform3D(Basis(Vector3.UP, yaw - rest_yaw), Vector3.ZERO); var o := C.rel_xform(base, v.model).origin
		for a: Array in shapes: (a[0] as CollisionShape3D).transform = Transform3D(Basis(), o) * c * Transform3D(Basis(), -o) * (a[1] as Transform3D)

func aim_at(p: Vector3) -> void:
	aim = (p - sight_pos()).normalized()

## Range under the sight.
func lase() -> float:
	if Game.world == null: return range_m
	var a := sight_pos(); var h: Dictionary = Game.world.ray(a, a + sight_dir() * 4000.0, C.L_WORLD | C.L_VEHICLE, [v.get_rid()]); return a.distance_to(h.position) if h else 4000.0

func _locks(dt: float) -> void:
	if not is_instance_valid(lock_target): lock_target = null
	if not is_instance_valid(lased): lased = null
	var m := mount(); if m == null or not m.def.has("lock") or not manned: lock_t = maxf(0.0, lock_t - dt); return
	var g := gunner()
	if g.is_human and Game.world:
		var t: Node3D = Game.world.find_lock(sight_pos(), sight_dir(), m.def.lock, 6.0 if lock_target == null else 14.0, 5000.0, g.side, v.get_rid())
		if t != lock_target: lock_target = t; lock_t = 0.0
	if lock_target and is_instance_valid(lock_target): lock_t = minf(lock_t + dt, 9.0)
	else: lock_target = null; lock_t = 0.0

func locked() -> bool:
	var m := mount(); return m != null and m.def.has("lock") and lock_target != null and lock_t >= float(m.def.lock_time)

# ---------------------------------------------------------------- firing
func _fire(_dt: float) -> void:
	var m := mount(); if m == null or gun_health <= 0.05: return
	if m.ready() <= 0 or m.reload_t > 0.0: _stop_loop(); return
	if (m.def.get("single", false) or m.def.has("lock") or m.def.get("bomb", false)) and latched: return
	if m.def.has("lock") and not locked(): return
	if not m.can_fire(): return
	latched = true; fire_once(m)

func fire_once(m: Mount) -> Ballistics.Shot:
	var x := _muzzle_for(m); var from: Vector3 = x[0]; var dir: Vector3 = x[1]; var a := m.ammo(); var spread := deg_to_rad(float(m.def.moa) / 60.0) * (1.0 if lay.is_empty() else 1.0); var g := gunner(); var id := m.ammo_id()
	var b := Basis.looking_at(dir, Vector3.UP if absf(dir.y) < 0.99 else Vector3.RIGHT); dir = (dir + b.x * C.gauss() * spread * 0.5 + b.y * C.gauss() * spread * 0.5).normalized(); var tr: int = m.def.get("tracer", 0)
	var inh := v.linear_velocity; var bomb: bool = m.def.get("bomb", false)
	if not raw and not fixed and lay.is_empty() and not a.has("guide"): dir = _converge(from, x[1], m, spread, inh)
	var s := Ballistics.fire({"ammo": id, "pos": from, "dir": dir, "v": m.velocity(), "by": g if g else v.last_driver, "side": v.side_now(), "tracer": tr > 0 and m.count % tr == 0, "inherit": inh, "target": lock_target if m.def.has("lock") else null, "launcher": v, "weapon": "%s (%s)" % [m.def.name, v.def.name]})
	m.consume(); if g and g.is_human and Game.cheats.ammo: m.refund()
	m.barrel += 1; var cal: float = a.cal; var n_every := maxi(1, int(float(m.def.rpm) / 760.0))
	if m.def.has("loop"): _run_loop(m)
	elif not bomb and m.count % n_every == 0: Sfx.gunshot(m.def.snd, from, false, g)
	if a.get("arty", false) or cal >= 57.0 and not a.has("motor"): Fx.cannon(from, x[1], clampf(cal / 32.0, 1.6, 5.0)); v.gun_recoil(x[1], a); kick = 0.35 if cal > 90.0 else 0.0
	elif a.get("motor", false): Fx.backblast(from - (x[1] as Vector3) * 1.2, -(x[1] as Vector3))
	elif cal >= 20.0: Fx.cannon(from, x[1], 1.0); kick = 0.05
	elif m.count % n_every == 0: Fx.muzzle(from, x[1], 1.5, g)
	if cal < 20.0: kick = 0.02
	if Game.world and m.count % n_every == 0: Game.world.noise(from, 1500.0 if cal < 40.0 else 3000.0, g)
	if bomb or a.has("guide") or m.id == "v_mlrs": v.hide_store(m)
	if m.def.has("lock"): lock_t = 0.0; Sfx.ui("click") if g and g.is_human else null
	if cal >= 57.0 and float(m.def.get("reload", 0.0)) > 2.5 and v.kind != "static" and Sfx.live() and v.global_position.distance_to(Sfx.listener) < 25.0: v.get_tree().create_timer(0.7).timeout.connect(func() -> void: if is_instance_valid(v) and not v.wrecked: Sfx.at("autoload", v.global_position + Vector3(0, 1.5, 0), -9.0, 1.0, "", 30.0))
	v.fired_at = Game.time; return s

## Where the sight points at the set range, seen from the muzzle; with a computer also the lead on a lased vehicle.
func _converge(from: Vector3, bore_dir: Vector3, m: Mount, spread: float, inh: Vector3) -> Vector3:
	var p := sight_pos() + sight_dir() * maxf(range_m, 30.0); var d := (p - from).normalized(); d = d.rotated(d.cross(Vector3.UP).normalized(), sup)
	if is_instance_valid(lased) and lased is Vehicle and def.optic.get("rf", false) and (lased as Vehicle).linear_velocity.length() > 0.6 and Game.time - lased_t < 1.0: d = Ballistics.lead(m.ammo_id(), m.velocity(), from, p, (lased as Vehicle).linear_velocity, inh)
	if d.angle_to(bore_dir) > 0.16: d = bore_dir
	var b := Basis.looking_at(d, Vector3.UP); return (d + b.x * C.gauss() * spread * 0.5 + b.y * C.gauss() * spread * 0.5).normalized()

## Rangefinder optics keep measuring what is under the reticle. A jump to far behind the target has to last before it counts.
func _auto_lase(dt: float) -> void:
	lase_t -= dt; if lase_t > 0.0: return
	lase_t = 0.12; var a := sight_pos(); var h: Dictionary = Game.world.ray(a, a + sight_dir() * 4000.0, C.L_WORLD | C.L_VEHICLE | C.L_TREE, [v.get_rid()]); var r := a.distance_to(h.position) if h else 4000.0
	if h and h.collider is Vehicle: lased = h.collider; lased_t = Game.time
	if r > range_m * 1.5: _far_t += 0.12
	else: _far_t = 0.0
	if _far_t == 0.0 or _far_t > 0.6 and r < 3900.0: range_m = clampf(r, 30.0, 4000.0)

func _run_loop(m: Mount) -> void:
	if not Sfx.live(): return
	if (loop == null or not loop.playing) and m.def.snd == "gau" and v.global_position.distance_to(Sfx.listener) > 250.0: Sfx.at("gau_far", v.global_position, 8.0, 1.0, "", 5000.0)
	if loop == null: loop = Sfx.loop(m.def.loop, v, 6.0, 2500.0)
	elif not loop.playing: loop.play()

func _stop_loop() -> void:
	if loop and loop.playing: loop.stop()

## Where the selected unguided weapon would strike the ground if fired now (rockets, bombs, forward guns).
func impact_point() -> Vector3: return fall(1.0 / 30.0, 26.0)[0]

## Follows a shot fired right now down to the ground: [point, seconds], INF when it never lands in time.
func fall(dt: float, longest: float) -> Array:
	var m := mount(); if m == null or Game.world == null: return [Vector3.INF, 0.0]
	var x := _muzzle_for(m); var a := m.ammo(); var k := Ballistics.drag_k(a); var p: Vector3 = x[0]; var vel: Vector3 = (x[1] as Vector3) * m.velocity() + v.linear_velocity; var t := 0.0; var burn: float = a.get("burn", 0.0); var th: float = a.get("thrust", 0.0)
	while t < longest:
		var s := vel.length(); var acc := -vel * s * k + Vector3(0, -9.81, 0)
		if t < burn: acc += vel / maxf(s, 0.1) * th
		var nv := vel + acc * dt; var q := p + (vel + nv) * 0.5 * dt; vel = nv; t += dt; var g: float = Game.world.height_at(q.x, q.z)
		if q.y < g: var g0: float = Game.world.height_at(p.x, p.z); return [p.lerp(q, clampf((p.y - g0) / maxf((p.y - g0) - (q.y - g), 0.01), 0.0, 1.0)), t]
		p = q
	return [Vector3.INF, t]

# ---------------------------------------------------------------- artillery
## Does a shot at this elevation pass over everything on its way to a point `far` metres off?
func _clears(from: Vector3, p: Vector3, elev: float, m: Mount) -> bool:
	if Game.world == null: return true
	var a := m.ammo(); var k := Ballistics.drag_k(a); var dir := C.flat(p - from).normalized(); var far := C.flat(p - from).length(); var q := Vector2(0.0, from.y); var vel := Vector2(cos(elev), sin(elev)) * m.velocity(); var t := 0.0; var burn: float = a.get("burn", 0.0); var th: float = a.get("thrust", 0.0); var stop := far - maxf(45.0, far * 0.015); var room: float = 0.0015 + float(m.def.get("moa", 2.0)) * 0.0006          # misses grow with the distance
	while q.x < stop and t < 120.0:
		var s := vel.length(); var dt := 0.025 if t < burn else clampf(26.0 / maxf(s, 1.0), 0.04, 0.16); var acc := -vel * s * k + Vector2(0, -9.81); if t < burn: acc += vel / maxf(s, 1.0) * th
		var nv := vel + acc * dt; q += (vel + nv) * 0.5 * dt; vel = nv; t += dt; if q.x > 25.0 and q.x < stop and q.y < Game.world.height_at(from.x + dir.x * q.x, from.z + dir.z * q.x) + minf(5.0 + q.x * room, (stop - q.x) * 0.07): return false
	return true

## Firing solution on a ground point. Returns {} when out of reach, or when every arc runs into a hill (then `masked` is set).
func solve(p: Vector3) -> Dictionary:
	var m := mount(); masked = false; if m == null: return {}
	var from := gun.global_position; var tube := from.distance_to(muzzle.global_position); var d := Vector2(p.x - from.x, p.z - from.z).length(); var dh := p.y - from.y; var lo := deg_to_rad(def.pitch[0]); var hi := deg_to_rad(def.pitch[1]); var n: int = m.def.get("charges", [1.0]).size()
	for arc: bool in ([true] if m.def.get("high", false) else [false, true]):
		for c in n:
			m.charge = c; var r := Ballistics.solve_elevation(m.ammo_id(), m.velocity(), d, dh, arc)
			if not is_nan(r.x): r = Ballistics.solve_elevation(m.ammo_id(), m.velocity(), d - tube * cos(r.x), dh - tube * sin(r.x), arc)
			if is_nan(r.x) or r.x < maxf(lo, 0.0 if arc else MIN_LAY) or r.x > hi: continue
			if not _clears(from, p, r.x, m): masked = true; continue
			masked = false; return {"yaw": C.yaw_of(p - from), "pitch": r.x, "tof": r.y, "charge": c, "point": p, "dist": d}
	m.charge = -1; return {}

func lay_on(p: Vector3) -> bool:
	lay = solve(p); if lay.is_empty(): return false
	mount().charge = lay.charge; on_target = false; return true

func laid() -> bool:
	return not lay.is_empty() and on_target

func arty_reach() -> Vector2:
	var m := mount(); if m == null: return Vector2.ZERO
	var c := m.charge; var ch: Array = m.def.get("charges", [1.0]); var mx := 0.0; var a: Dictionary = DB.AMMO[m.ammo_id()]
	m.charge = ch.size() - 1; for e: float in [38.0, 42.0, 45.0, 48.0, 52.0]: if e <= def.pitch[1]: mx = maxf(mx, _range_at(a, m.velocity(), deg_to_rad(maxf(e, def.pitch[0]))))
	m.charge = 0; var mn := _range_at(a, m.velocity(), deg_to_rad(def.pitch[1])) if m.def.get("high", false) else minf(_range_at(a, m.velocity(), MIN_LAY), _range_at(a, m.velocity(), deg_to_rad(maxf(def.pitch[1], 45.0)))); m.charge = c; return Vector2(mn, mx)

static func _range_at(a: Dictionary, vel0: float, ang: float) -> float:
	var k := Ballistics.drag_k(a); var p := Vector2(0, 1); var vel := Vector2(cos(ang), sin(ang)) * vel0; var t := 0.0
	while p.y > 0.0 and t < 120.0:
		var s := vel.length(); var acc := -vel * s * k + Vector2(0, -9.81)
		if t < float(a.get("burn", 0.0)): acc += vel / maxf(s, 1.0) * float(a.thrust)
		vel += acc * 0.05; p += vel * 0.05; t += 0.05
	return p.x
