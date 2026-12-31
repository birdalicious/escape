class_name DriveAir
extends RefCounted
## Helicopters and aeroplanes. Rate / attitude commands on top of real forces, so they fly the way they look.

class Leg:
	var at: Vector3; var x := 0.0; var touch := false; var steer := false; var wheel := false; var gp := Vector3.ZERO

var v: Vehicle; var heli := true; var legs: Array[Leg] = []; var kl := 1.0; var cl := 1.0; var _q := PhysicsRayQueryParameters3D.new()
# inputs
var stick := Vector2.ZERO              # x: roll right +, y: heli nose down + / plane nose up +
var pedal := 0.0; var lift := 0.0; var throttle := 0.0; var flaps := 0.0; var gear_down := true; var brake := 0.0; var hover := false; var hover_to := Vector3.INF; var climb_goal := NAN
# state
var spool := 0.0                       # rotor (or turbine) speed, 1 = nominal; in the air a helicopter's lift and control hang on it
var speed := 0.0; var air := 0.0; var grounded := 0; var tilt := Vector2.ZERO; var aoa := 0.0; var slip := 0.0; var g_load := 1.0; var stalled := false; var gear_t := 1.0; var flap_t := 0.0; var surf := Vector3.ZERO; var _spoke := 0; var thrust_now := 0.0; var landed := true; var swim := 0.0
var coll := 1.0; var power := 0.0; var eng := 0.0; var rattle := 0.0; var trim := 0.0   # collective in g, engine power used (1 = hover), engine output, shaking of the airframe, trimmed angle of attack
var _t := 0.0
# what the airframe is like (setup)
var pr := 1.0; var rr := 1.5; var rs := 3.5; var pedal_acc := 2.2; var vh := 11.0; var kd := 0.0005; var spin := -1.0; var c_max := 1.6; var nose_lim := 9.0

func setup(vehicle: Vehicle, root: Node3D) -> void:
	v = vehicle; heli = v.def.kind == "heli"; var pts: Array[Vector3] = []
	for n: String in ["contact_f", "contact_l", "contact_r"]:
		var m := C.find(root, n); if m: var l := Leg.new(); l.at = C.rel_xform(m, root).origin; l.steer = n == "contact_f"; l.wheel = not heli or C.find(root, "gear_front") != null or v.def.mass > 3000.0; legs.append(l); pts.append(l.at)
	if legs.size() == 3 and heli and absf(legs[0].at.x) < 0.1 and v.def.id.begins_with("heli_light"):       # skids: two front points
		var f := legs[0]; var w := absf(legs[1].at.x); f.at.x = -w; var g := Leg.new(); g.at = Vector3(w, f.at.y, f.at.z); legs.append(g)
	if legs.is_empty(): for p: Vector3 in [Vector3(0, 0, -2.5), Vector3(-1.4, 0, 1), Vector3(1.4, 0, 1)]: var l := Leg.new(); l.at = p; legs.append(l)
	kl = v.mass * 9.81 / legs.size() / 0.09; cl = 2.0 * 0.6 * sqrt(kl * v.mass / legs.size()); _q.collision_mask = C.L_WORLD | C.L_VEHICLE | C.L_ITEM; _q.exclude = [v.get_rid()]
	if not heli: flaps = 0.5; flap_t = 0.5; pr = deg_to_rad(v.def.pitch_rate); rr = deg_to_rad(v.def.roll_rate); spin = 1.0 if randf() < 0.5 else -1.0; return
	var ag: float = v.def.agility; var k := clampf((ag - 0.5) * 2.0, 0.0, 1.0); var r: float = v.def.rotor * 0.5
	pr = lerpf(0.55, 1.20, k); rr = lerpf(0.85, 1.90, k); rs = lerpf(2.6, 4.6, k); pedal_acc = lerpf(1.7, 2.8, k); c_max = lerpf(1.42, 1.80, k); nose_lim = lerpf(0.80, 1.35, k) if k < 0.95 else 9.0
	vh = clampf(sqrt(v.mass * 9.81 / (2.45 * PI * r * r)), 8.0, 14.0); kd = 9.81 * tan(deg_to_rad(lerpf(18.0, 24.0, k))) / pow(v.def.vmax, 2); spin = 1.0 if v.side == C.Side.EAST else -1.0      # western rotors push the nose right, eastern ones left

func running() -> float:
	return clampf(v.comp.engine * 1.5, 0.0, 1.0) if v.engine_on and v.fuel > 0.0 else 0.0

## Engine warm, rotor at full speed: for aircraft that start in the air.
func ready() -> void: spool = 1.0; eng = 1.0; landed = false

func tick(dt: float) -> void:
	var run := running(); _t += dt; speed = v.linear_velocity.length()
	if heli: eng = move_toward(eng, run, dt / (3.5 if run > eng else 0.5)); _legs(dt); _heli(dt)
	else: spool = move_toward(spool, 1.0 if run > 0.0 else 0.0, dt / (4.0 if run > 0.0 else 8.0)); _legs(dt); _plane(dt, run)
	_water(dt)

func _legs(dt: float) -> void:
	var xf := v.global_transform; var up := xf.basis.y; var sp := v.get_world_3d().direct_space_state; var com := xf * v.center_of_mass; var bang := 0.0; var bang_p := Vector3.ZERO; grounded = 0; if gear_t < 0.6 and not heli: landed = false; _scrape(dt, xf, sp); return
	for l in legs:
		var a := xf * l.at; _q.from = a + up * 0.7; _q.to = a - up * 0.12; var h := sp.intersect_ray(_q)
		if h.is_empty(): l.touch = false; l.x = 0.0; continue
		var x: float = 0.09 - (a - (h.position as Vector3)).dot(up); if x <= 0.0: l.touch = false; l.x = 0.0; continue
		var n: Vector3 = h.normal; var gp: Vector3 = h.position; var pv := v.linear_velocity + v.angular_velocity.cross(gp - com); var f := maxf(0.0, kl * x - cl * pv.dot(n)); f = minf(f, kl * 0.09 * 9.0); l.x = x; l.touch = true; l.gp = gp; grounded += 1
		if x > 0.32 and -pv.dot(n) > maxf(bang, 4.5): bang = -pv.dot(n); bang_p = gp
		var fw := -xf.basis.z; if l.steer and l.wheel and not heli: fw = fw.rotated(up, -clampf(pedal, -1, 1) * 0.6 * clampf(1.2 - speed / 40.0, 0.06, 1.0))
		fw = (fw - n * fw.dot(n)).normalized(); var sd := fw.cross(n); var ml := v.mass / legs.size(); var mu := 0.75 * f; var roll := 0.36 if not l.wheel else clampf(0.02 + brake * 0.6 + (0.5 if not v.engine_on or heli else 0.0), 0.0, 0.8)
		if heli and v.driver() and lift > 0.1: roll = 0.1
		var fl := clampf(-pv.dot(fw) * ml / dt * 0.4, -roll * f, roll * f); var ft := clampf(-pv.dot(sd) * ml / dt * 0.4, -mu, mu); v.apply_force(n * f + fw * fl + sd * ft, gp - xf.origin)
	landed = grounded >= 2; if bang > 0.0 and (v._hit_cd <= 0.0 or bang * 0.92 > v._hit_dv + 3.0): v.crash(bang * 0.92, bang_p)              # the gear bottoms out: one bang, however many legs

## On the belly: sparks, noise and a ruined underside.
func _scrape(dt: float, xf: Transform3D, sp: PhysicsDirectSpaceState3D) -> void:
	if speed < 5.0 or air > 6.0: return
	_q.from = xf.origin + xf.basis.y * (v.box.position.y + 1.5); _q.to = xf.origin + xf.basis.y * (v.box.position.y - 0.35); var h := sp.intersect_ray(_q); if h.is_empty(): return
	v.damage(speed * dt * 0.0008, null, "scrape"); v.comp.engine = maxf(0.0, v.comp.engine - speed * dt * 0.0016); if v.comp.engine <= 0.0 and v.engine_on: v.set_engine(false)
	rattle = maxf(rattle, 0.5); if randf() < dt * 25.0: Fx.impact((h.position as Vector3) + xf.basis.x * randf_range(-0.8, 0.8), Vector3.UP, "metal", 0.03)
	if fmod(_t, 0.45) < dt: Sfx.at("hit_metal", h.position, 2.0, randf_range(0.4, 0.6), "", 500.0)

# ================================================================ helicopter
## Flies like the standard model of Arma 3. The cyclic turns the airframe, it does not set an attitude: bank, then pull. The collective rests where the rotor
## carries the machine. The faster it goes the more the airflow has a say: the nose wants up, the pedals fade, and flown tail first it swaps ends.
func _heli(dt: float) -> void:
	var m := v.mass; var b := v.global_basis.orthonormalized(); var vel := v.linear_velocity; var lv := vel * b; var up := b.y; var om := v.angular_velocity * b; air = v.altitude()
	var rot: float = clampf(v.comp.rotor * 1.4, 0.0, 1.0); var n := spool; var fs := -lv.z; var ss := lv.x; var h := Vector2(fs, ss).length(); var vmax: float = v.def.vmax; var low := landed and lift <= 0.05 and (is_nan(climb_goal) or climb_goal <= 0.0)
	var pit := asin(clampf(-b.z.y, -1.0, 1.0)); var bank := atan2(-b.x.y, b.y.y); tilt = Vector2(bank, -pit); slip = atan2(ss, absf(fs)) if h > 2.0 else 0.0
	# ---- collective: neutral carries the weight, the keys ask for more or less and it comes back when they are let go
	var env := lift_at(vel, b); var auto := hover or not is_nan(climb_goal); var full := n * n * rot * env; var want_c := 1.0 + (lift * (c_max - 1.0) if lift > 0.0 else lift * 0.45)
	if auto and eng > 0.05:
		var vy := climb_goal if not is_nan(climb_goal) else lift * (8.0 if lift > 0.0 else 9.0); if vy < 0.0 and air < 14.0: vy = maxf(vy, -(1.0 + air * 0.45))
		want_c = clampf((1.0 + (vy - vel.y) * 0.16) / maxf(up.y, 0.42) / maxf(full, 0.2), 0.12, c_max)
	coll = C.damp(coll, 0.20 if low else want_c, 14.0 if auto else 5.0, dt)
	var th := minf(coll * full, 2.3 * n * n * rot); thrust_now = th * m * 9.81; v.apply_central_force(up * thrust_now)
	_rotor(dt, th, vel.dot(up), h, low)
	# ---- the airframe turns
	var w := natural(lv, pit, bank); var auth := clampf(n * n, 0.0, 1.0) * lerpf(0.3, 1.0, rot); var st := stick
	if hover: var g := (C.flat(hover_to - v.global_position) * 0.35).limit_length(9.0) if hover_to != Vector3.INF else Vector3.ZERO; st = stick_for(_level(g + _flat_fwd(b) * stick.y * 8.0 + _flat_right(b) * stick.x * 8.0 - C.flat(vel)))
	if st.y * pit < 0.0: st.y *= clampf(((minf(nose_lim, 1.15) if pit < 0.0 else nose_lim) - absf(pit)) / 0.30, 0.0, 1.0)      # holding W ends in a steep dive, not on the back
	if nose_lim < 5.0 and st.x * bank > 0.0: st.x *= clampf((nose_lim + 0.15 - absf(bank)) / 0.30, 0.0, 1.0)
	var tp := (-st.y * pr) * auth + w.y; var tr := (st.x * rr) * auth + w.x; var air_k := clampf(h / 25.0, 0.0, 1.0); var k := 1.0 - exp(-rs * maxf(auth, 0.25 * air_k) * dt)
	if rot < 0.75: tp += sin(_t * 31.0) * (0.75 - rot) * 1.6 * auth; tr += cos(_t * 27.0) * (0.75 - rot) * 2.0 * auth
	if rot < 0.12 and not landed: tp = -0.45; tr = 0.9 * spin                                               # no rotor: over it goes
	var gr := 1.0; if low: tp = 0.0; tr = 0.0; gr = 0.25
	om.x += (tp - om.x) * k * gr; om.z += (-tr - om.z) * k * gr; om.y += 0.0 if low else _yaw(fs, ss, h, om.y, bank, n) * dt; v.angular_velocity = b * om
	# ---- drag: balances the nose-down attitude of top speed, rises steeply beyond it; the flat side is a barn door
	var hv := C.flat(vel); var hs := hv.length(); var f3 := _flat_fwd(b); var r3 := _flat_right(b); var vf := hv.dot(f3); var vs := hv.dot(r3); var dk := drag_k(hs)
	v.apply_central_force(-(f3 * vf * dk + r3 * vs * dk * 3.6 + Vector3.UP * vel.y * absf(vel.y) * kd * 1.6 + hv * 0.004) * m)
	# ---- how much everything shakes: getting off the rotor's own downwash, near top speed, hard pulls, a tired rotor
	var sh := 0.0; if air > 1.0 and n > 0.5: sh = 0.30 * clampf(1.0 - absf(h - 9.0) / 4.5, 0.0, 1.0) * clampf(eng * 2.0, 0.0, 1.0) + clampf((hs / vmax - 0.93) * 4.0, 0.0, 0.7) + clampf((th - 1.55) * 0.9, 0.0, 0.5) + (1.0 - rot) * 0.8 + clampf((0.86 - n) * 2.5, 0.0, 0.5)
	rattle = C.damp(rattle, sh, 5.0, dt)
	if n > 0.35: _rotor_strike(dt)

## Drag over speed: gentle up to cruise, a wall beyond top speed.
func drag_k(hs: float) -> float: var x := hs / float(v.def.vmax); return kd * hs * (0.62 + 0.38 * x * x * x + maxf(0.0, x - 0.98) * 7.0)

func _flat_fwd(b: Basis) -> Vector3: return C.flat(-b.z).normalized() if absf(b.z.y) < 0.98 else C.flat(b.y * signf(b.z.y)).normalized()
func _flat_right(b: Basis) -> Vector3: var f := _flat_fwd(b); return Vector3(-f.z, 0, f.x)

## Lift for the same collective, against the hover. Trimmed level flight needs the neutral collective at any speed; a raised nose bites and climbs, a dropped one sinks.
func lift_at(vel: Vector3, b: Basis) -> float:
	var hv := C.flat(vel); var hs := hv.length(); var vmax: float = v.def.vmax; var tt := atan(drag_k(minf(hs, vmax)) * minf(hs, vmax) / 9.81); var kv := 0.045 / (1.0 + hs / 80.0); var inflow := hv.dot(b.y) - hs * sin(tt)
	inflow *= 0.65 * smoothstep(6.0, 32.0, hs) * (0.45 if inflow > 0.0 else 1.0); var gr := 1.0 + 0.14 * pow(clampf(1.0 - air / maxf(v.def.rotor, 6.0), 0.0, 1.0), 2.0)
	return clampf(1.0 - kv * (inflow + (vel.y / (1.0 + vel.y / 22.0) if vel.y > 0.0 else vel.y) * absf(b.y.y)), 0.25, 2.2) / cos(tt) * gr * (1.0 + 0.05 * clampf(1.0 - absf(hs - 26.0) / 18.0, 0.0, 1.0)) * (1.0 - clampf((hs / vmax - 1.05) * 1.6, 0.0, 0.6))

## What the airframe does by itself: x rolls right, y raises the nose (rad/s). It levels out slowly, the tailplane keeps the nose in the airflow, and the faster the wind the
## harder both push the nose up out of a dive: at top speed the stick has to be held forward.
func natural(lv: Vector3, pit: float, bank: float) -> Vector2:
	var fs := -lv.z; var x := clampf(absf(fs) / float(v.def.vmax), 0.0, 1.2); var blow := (0.16 * pow(x, 1.2) if fs > 0.0 else -0.40 * x); var wind := clampf(atan2(-lv.y, maxf(fs, 4.0)), -1.0, 1.0) * x if fs > 0.0 else 0.0; var kr := (0.05 + 0.14 * x) * rr
	return Vector2(-kr * bank * clampf(1.6 - absf(bank), 0.0, 1.0) - rr * 0.28 * clampf(lv.x / 26.0, -1.0, 1.0), pr * ((0.16 + 0.16 * x) * (blow - pit) * cos(bank) - 0.50 * wind))

## Stick that turns the airframe towards an attitude (x roll right, y nose down, radians), all the airflow does taken into account. For autopilots.
func stick_for(want: Vector2, gain := 2.4) -> Vector2:
	var b := v.global_basis.orthonormalized(); var lv := v.linear_velocity * b; var pit := asin(clampf(-b.z.y, -1.0, 1.0)); var bank := atan2(-b.x.y, b.y.y); var w := natural(lv, pit, bank); var hd := -v.angular_velocity.y; var auth := clampf(spool * spool, 0.25, 1.0)
	var q := clampf((-want.y - pit) * gain, -0.9, 0.9) * cos(bank) + hd * cos(pit) * sin(bank); var p := clampf(angle_difference(bank, want.x) * gain, -1.4, 1.4) - hd * sin(pit)
	return Vector2(clampf((p - w.x) / rr / auth, -1.0, 1.0), clampf(-(q - w.y) / pr / auth, -1.0, 1.0))

## Attitude that takes this velocity error out (auto-hover).
func _level(e: Vector3) -> Vector2:
	var b := v.global_basis; return Vector2(clampf(e.dot(_flat_right(b)) * 0.07, -0.40, 0.40), clampf(e.dot(_flat_fwd(b)) * 0.07, -0.40, 0.40))

## Yaw acceleration. Pedals and the torque of the main rotor against the tail fin, which grows with the square of the airspeed: it holds the nose into the wind and,
## when the wind comes from behind, throws it round.
func _yaw(fs: float, ss: float, h: float, r: float, bank: float, n: float) -> float:
	var tail: float = clampf(v.comp.tail * 1.6, 0.0, 1.0) if v.comp.tail > 0.05 else 0.0; var fin := 0.0076 * h * h * (ss / maxf(h, 0.5)) * (1.0 if fs > 0.0 else lerpf(1.0, 2.4, clampf(-fs / 11.0, 0.0, 1.0))); var damp := (1.6 + 0.07 * h) * lerpf(0.90, 1.0, tail); var a := -pedal * pedal_acc * tail * clampf(n * n, 0.0, 1.0)
	if fs > 6.0: r += 9.81 * sin(bank) / maxf(h, 16.0) * smoothstep(6.0, 20.0, fs) * 0.9                    # the nose goes round with the turn
	if fs < -5.0: a += (sin(_t * 1.9) + sin(_t * 3.1 + 1.0)) * 0.30 * clampf((-fs - 5.0) / 10.0, 0.0, 1.0)      # never quite still
	var left := maxf(0.0, power / maxf(n, 0.4) - 2.2 * tail * n * n); return a - fin - damp * r + spin * 4.5 * left

## Rotor speed. The engine holds it; without one the collective eats it up and the air coming from below drives it: go down, keep some speed, flare, then pull.
func _rotor(dt: float, th: float, up_v: float, h: float, low: bool) -> void:
	var n := spool
	if landed or v.comp.rotor <= 0.02:
		power = eng * (0.35 if low else 1.0); spool = move_toward(n, 1.0, dt / 7.5) if eng > 0.0 and v.comp.rotor > 0.02 else move_toward(n, 0.0, dt / (16.0 if landed else 5.0)); return
	var load_ := th / maxf(n * n, 0.05); var vi := vh * sqrt(maxf(th, 0.05)) / sqrt(1.0 + pow(h / (1.1 * vh), 2.0)); var need := 0.22 * n * n * n * (1.0 + pow(h / 75.0, 2.0)) * (1.0 + 2.2 * maxf(0.0, load_ - 1.6)) + 0.78 * th * (vi + (up_v * 0.5 if up_v > 0.0 else up_v)) / vh
	power = clampf(need + (1.0 - n) * 7.0, 0.0, 2.1 * eng); spool = clampf(n + (power - need) * 0.118 * dt, 0.0, 1.12)

func _rotor_strike(_dt: float) -> void:
	if v.sim_lod > 0: return
	var hub := v.global_transform * v.rotor_hub; var r: float = v.def.rotor * 0.5; _q.collision_mask = C.L_WORLD | C.L_TREE
	for i in 2:
		_spoke = (_spoke + 5) % 16; var a := TAU * _spoke / 16.0; _q.from = hub; _q.to = hub + v.global_basis * Vector3(cos(a), 0.02, sin(a)) * r; var h := v.get_world_3d().direct_space_state.intersect_ray(_q)
		if h: v.rotor_hit(h.position); break
	if air < 45.0 and v.comp.tail > 0.0 and _spoke % 4 == 0:              # the little one at the back is easily forgotten
		var tp: Vector3 = v.global_transform * (v.points.tail as Vector3); var tu := v.global_basis.y * float(v.def.rotor) * 0.085; _q.from = tp + tu; _q.to = tp - tu; var h := v.get_world_3d().direct_space_state.intersect_ray(_q); if h: v.tail_hit(h.position)
	_q.collision_mask = C.L_WORLD | C.L_VEHICLE | C.L_ITEM

# ================================================================ aeroplane
## How much is left of ailerons, elevator and rudder at 0, 25, 50 … 150 % of top speed. Arma 3 describes its aeroplanes with the same kind of table.
const AIL := [0.6, 1.0, 0.95, 0.9, 0.85, 0.8, 0.75]; const ELE := [0.6, 1.0, 0.95, 0.85, 0.72, 0.6, 0.5]; const RUD := [1.0, 1.0, 0.8, 0.55, 0.32, 0.26, 0.22]

static func curve(a: Array, x: float) -> float:
	var i := clampf(x * 4.0, 0.0, 5.999); return lerpf(a[int(i)], a[int(i) + 1], fmod(i, 1.0))

## The nose swings into the direction of flight, up and down as well as sideways, and the lift turns that direction: bank and pull to turn, faster and she climbs, slower and the nose drops.
func _plane(dt: float, run: float) -> void:
	var d := v.def; var m := v.mass; var b := v.global_basis.orthonormalized(); var vel := v.linear_velocity; var lv := vel * b; var fs := -lv.z; var vs: float = d.stall; var top: float = d.vmax; var hp: float = clampf(v.comp.rotor * 1.3, 0.2, 1.0); var tail: float = clampf(v.comp.tail * 1.6, 0.08, 1.0); air = v.altitude(); var vl := vel.length()
	flap_t = move_toward(flap_t, flaps, dt * 0.5); gear_t = move_toward(gear_t, 1.0 if gear_down else 0.0, dt * 0.45); aoa = atan2(-lv.y, maxf(fs, 1.0)) if fs > 3.0 else 0.0; slip = atan2(lv.x, maxf(fs, 1.0)) if fs > 3.0 else 0.0; var ad := rad_to_deg(aoa)
	# ---- lift
	var c := 0.28 + flap_t * 0.42 + ad * 0.110; stalled = ad > 17.0 or (air > 2.0 and fs < vs * lerpf(0.95, 0.78, flap_t)); if absf(ad) > 16.0: c = signf(c) * maxf(0.45, absf(c) - (absf(ad) - 16.0) * 0.14)
	var q := pow(maxf(fs, 0.0) / vs, 2.0); var lf := clampf(q * c / 2.04, -3.5, 7.5) * hp; g_load = C.damp(g_load, lf, 8.0, dt); var vd := vel.normalized() if vl > 1.0 else -b.z; var ld := b.x.cross(vd).normalized(); if ld.dot(b.y) < 0.0: ld = -ld
	v.apply_central_force(ld * lf * m * 9.81); v.apply_central_force(-b.x * lv.x * m * clampf(absf(fs) / 150.0, 0.0, 0.55))
	# ---- thrust and drag
	var tmax: float = d.thrust; var th := throttle * run * spool * lerpf(1.0, 0.82, clampf(fs / top, 0.0, 1.0)); if d.get("prop", false): th *= lerpf(1.35, 0.9, clampf(fs / top, 0.0, 1.0))
	thrust_now = m * tmax * th; v.apply_central_force(-b.z * thrust_now); var cd := tmax * 0.80 * pow(vl / top, 2.0) * (1.0 + maxf(0.0, vl / top - 1.05) * 6.0) + 0.030 * 9.81 * lf * lf / maxf(q, 0.3) * 0.5 + (flap_t * 0.9 + gear_t * 0.7) * pow(vl / (vs * 1.6), 2.0) + brake * (0.0 if grounded > 0 else 3.0) * clampf(vl / 60.0, 0.0, 1.5) + (4.0 if stalled else 0.0) * clampf(vl / vs, 0.0, 1.0) + absf(sin(slip)) * 0.10 * 9.81 * minf(q, 6.0)
	if vl > 0.5: v.apply_central_force(-vd * cd * m)
	# ---- controls
	var om := v.angular_velocity * b; var bank := atan2(-b.x.y, b.y.y); var au := authority(fs, hp); var want := Vector3.ZERO; var py := stick.y; if py > 0.0: py *= clampf((lerpf(22.0, 15.5, clampf((fs / vs - 1.10) / 0.45, 0.0, 1.0)) - ad) / 5.0, 0.0, 1.0)      # pulling too hard only stalls her when she is slow
	else: py *= 0.6
	var level := clampf((2.04 / maxf(q, 0.2) - 0.28 - flap_t * 0.42) / 0.110, -4.0, 12.5 if air > 2.0 else 4.0); trim = C.damp(trim, deg_to_rad(level), 0.16 if air > 2.0 else 1.0, dt)      # trimmed for level flight, a few seconds behind the speed
	want.x = py * pitch_max(fs) * au * tail - (0.85 * (aoa - trim) * tail * clampf(fs / vs, 0.0, 1.3) if air > 1.5 else 0.0)
	var roll := stick.x * rr * curve(AIL, fs / top) * au - 1.2 * slip * clampf(fs / vs, 0.0, 1.0) + (1.0 - hp) * 0.7 * spin; if stalled and air > 2.0: roll += (sin(_t * 2.3) + sin(_t * 3.7)) * 0.14
	if stalled and air > 2.0: want.x += -(0.20 + 0.45 * clampf((ad - 12.0) / 20.0, 0.0, 1.0)) * (0.5 + 0.5 * clampf(vl / vs, 0.0, 1.4)) if b.z.y < 0.62 else 0.0      # the nose falls through until the wing bites again
	if v.comp.tail <= 0.05 and air > 3.0: want.x += 0.35 * sin(_t * 1.1); roll += 0.5 * spin
	want.z = -roll; var k := 1.0 - exp(-lerpf(1.2, 6.0, maxf(au, 0.15)) * dt)
	if air > 1.2 or fs > vs * 0.7:
		var wf := 1.18 * clampf(fs / vs, 0.35, 4.0) * sqrt(tail); var turn := 9.81 * sin(bank) / maxf(fs, 20.0) * 0.9 if air > 2.0 else 0.0
		om.x += (want.x - om.x) * k; om.z += (want.z - om.z) * k; om.y += (-wf * wf * (slip + deg_to_rad(13.0) * curve(RUD, fs / top) * pedal * hp - 0.03 * stick.x) - 1.4 * wf * (om.y + turn) + (0.8 * spin if v.comp.tail <= 0.05 and air > 3.0 else 0.0)) * dt; v.angular_velocity = b * om
	elif grounded > 0: v.angular_velocity = v.angular_velocity.lerp(v.angular_velocity * Vector3(1, 0.0, 1) + Vector3.UP * (-pedal * clampf(fs / 6.0, -0.5, 1.0) * 0.55), 1.0 - exp(-3.0 * dt))
	surf = surf.lerp(Vector3(stick.x, stick.y, pedal), 1.0 - exp(-10.0 * dt))
	rattle = C.damp(rattle, (clampf((ad - 12.0) * 0.12, 0.0, 0.7) + clampf((vl / top - 1.02) * 4.0, 0.0, 0.7) + clampf((lf - 5.0) * 0.2, 0.0, 0.4) + (1.0 - hp) * 0.4 if air > 2.0 and fs > vs * 0.5 else clampf(fs / vs, 0.0, 1.0) * 0.10), 5.0, dt)

## Grip of the controls: none standing still, all of it a little above stalling speed.
func authority(fs: float, hp := 1.0) -> float:
	return clampf((fs / float(v.def.stall) - 0.45) / 0.75, 0.0, 1.0) * (0.35 if stalled and air > 2.0 else 1.0) * hp

func pitch_max(fs: float) -> float: return minf(pr * curve(ELE, fs / float(v.def.vmax)), 8.8 * 9.81 / maxf(fs, 20.0))

## Stick that brings nose and wings to an attitude (nose up, bank right, radians) and keeps them there. For autopilots.
func stick_to(pitch: float, roll: float) -> Vector2:
	var b := v.global_basis.orthonormalized(); var fs := -(v.linear_velocity * b).z; var pit := asin(clampf(-b.z.y, -1.0, 1.0)); var bank := atan2(-b.x.y, b.y.y); var hd := -v.angular_velocity.y; var om := v.angular_velocity * b; var au := maxf(authority(fs), 0.2)
	var q := clampf((pitch - pit) * 3.6, -1.0, 1.0) * cos(bank) + hd * cos(pit) * sin(bank); var p := angle_difference(bank, roll) * 3.6 - hd * sin(pit)
	var y := (q + 0.85 * (aoa - trim) * clampf(fs / float(v.def.stall), 0.0, 1.3) - (om.x - q) * 0.25) / (pitch_max(fs) * au); if y < 0.0: y /= 0.6
	return Vector2(clampf((p + 1.2 * slip) / (rr * curve(AIL, fs / float(v.def.vmax)) * au), -1.0, 1.0), clampf(y, -1.0, 1.0))

func _water(dt: float) -> void:
	swim = 0.0; if Game.world == null: return
	var p := v.global_position; var wy: float = Game.world.data.water_y(p.x, p.z); if wy < -1e5 or p.y > wy: return
	var dep := clampf((wy - p.y) / 2.0, 0.0, 1.0); swim = dep; v.apply_central_force(Vector3(0, v.mass * 9.81 * dep * 0.75, 0) - v.linear_velocity * v.mass * 1.6 * dep); v.apply_torque(-v.angular_velocity * v.inertia * 2.0 * dep)
	if dep > 0.5: v.comp.engine = maxf(0.0, v.comp.engine - dt * 0.8); if v.comp.engine <= 0.0 and v.engine_on: v.set_engine(false)
