class_name DriveGround
extends RefCounted
## Wheels and tracks: ray suspension, tyre friction circle, power-limited engine, skid steering, amphibious swimming.

class Wheel:
	var node: Node3D; var rest: Vector3; var r := 0.4; var side := -1; var road := true; var driven := true; var steer_k := 0.0; var rear := false
	var x := 0.0; var touch := false; var spin := 0.0; var steer := 0.0; var hp := 1.0; var load := 0.0; var slip := 0.0; var gp := Vector3.ZERO; var drop := 0.0; var surf := "grass"; var sv := 0.0; var free_spin := false

const SURF := {      # [grip, rolling resistance]
	"road": [1.0, 0.014], "concrete": [1.0, 0.014], "gravel": [0.74, 0.035], "dirt": [0.72, 0.045], "grass": [0.66, 0.060], "forest": [0.60, 0.085], "field": [0.58, 0.100], "sand": [0.55, 0.120], "rock": [0.78, 0.050], "mud": [0.45, 0.15], "wood": [0.8, 0.02], "metal": [0.7, 0.015], "water": [0.45, 0.15]}
const UP := 0.30
const DROOP := 0.22

var v: Vehicle; var tracked := false; var wheels: Array[Wheel] = []; var n_road := 0; var n_drive := 0; var k := 1.0; var c := 1.0; var sag := 0.15; var base := 2.5; var zref := 1.0; var steer_max := 0.5; var drag_k := 1.0
var throttle := 0.0; var steer := 0.0; var brake := 0.0; var handbrake := false                       # inputs
var speed := 0.0; var grounded := 0; var rpm := 0.0; var gear := 1; var str_now := 0.0; var skid := 0.0; var track_v := [0.0, 0.0]; var scroll := [0.0, 0.0]; var surf_now := "road"; var swim := 0.0; var _fr := 0; var _q := PhysicsRayQueryParameters3D.new(); var force_now := 0.0; var offroad := 0.8; var brake_k := 0.9

func setup(vehicle: Vehicle, root: Node3D) -> void:
	v = vehicle; var d := v.def; tracked = d.kind == "tracked"; offroad = d.get("offroad", 1.0 if tracked else 0.7); steer_max = deg_to_rad(d.get("steer", 32.0)); var zs := {}
	for n: Node in root.get_children():
		var nm := String(n.name); if not nm.begins_with("wheel_"): continue
		var w := Wheel.new(); w.node = n; w.rest = n.position; w.side = -1 if nm[6] == "l" else 1; w.r = _radius(n); w.road = w.rest.y - w.r < 0.12; wheels.append(w); if w.road: zs[snappedf(w.rest.z, 0.05)] = true
	var axles := zs.keys(); axles.sort(); var ns := 0
	if not tracked: ns = {2: 1, 3: 1, 4: 2}.get(axles.size(), 1)
	var rear := 0.0; for i in range(ns, axles.size()): rear += axles[i]
	zref = rear / maxf(1, axles.size() - ns); base = maxf(0.8, zref - (axles[0] if axles.size() else -1.0)); var drv: String = d.get("drive", "awd")
	for w in wheels:
		if not w.road: continue
		n_road += 1; var ai := axles.find(snappedf(w.rest.z, 0.05)); w.steer_k = (zref - w.rest.z) / base if ai < ns else 0.0; w.rear = ai >= ns; w.driven = drv != "rwd" or w.rear; if w.driven: n_drive += 1
	brake_k = 0.72 if tracked else (0.95 if d.mass < 2500.0 else 0.75)
	sag = 0.13 if d.mass < 2500.0 else (0.17 if not tracked else 0.16); if d.mass < 500.0: sag = 0.10
	k = v.mass * 9.81 / maxf(1, n_road) / sag; c = 2.0 * (0.42 if not tracked else 0.55) * sqrt(k * v.mass / maxf(1, n_road))
	# drag constant that balances engine power at the published top speed on a road
	var vm: float = d.vmax; var fr := 0.014 * v.mass * 9.81; drag_k = maxf(0.05, (d.power * 1000.0 * 0.85 / vm - fr) / (vm * vm))
	_q.collision_mask = C.L_WORLD | C.L_VEHICLE | C.L_ITEM; _q.exclude = [v.get_rid()]

static func _radius(n: Node) -> float:
	for m in MatLib.find_meshes(n): var a := m.get_aabb(); return maxf(a.size.y, a.size.z) * 0.5
	return 0.4

func surface_of(h: Dictionary) -> String:
	var w := Game.world; if w == null: return "road"
	return w.data.surface(h.position.x, h.position.z) if h.collider == w.terrain.body else "concrete"

func broken_tracks() -> int:
	return (1 if v.comp.track_l <= 0.0 else 0) + (1 if v.comp.track_r <= 0.0 else 0) if tracked else 0

func tick(dt: float) -> void:
	_fr += 1; var xf := v.global_transform; var up := xf.basis.y; var fwd := -xf.basis.z; var vel := v.linear_velocity; var om := v.angular_velocity; var com := xf * v.center_of_mass; speed = vel.dot(fwd); var sp := v.get_world_3d().direct_space_state
	var eng: float = clampf(v.comp.engine * 1.6, 0.0, 1.0) if v.engine_on and v.fuel > 0.0 else 0.0; var th := throttle; var bt := broken_tracks(); if bt > 0: th = 0.0
	var braking := brake; if absf(th) > 0.05 and signf(th) != signf(speed) and absf(speed) > 1.2: braking = maxf(braking, absf(th)); th = 0.0
	if not v.engine_on and absf(throttle) < 0.01 and v.driver() == null: braking = 1.0
	# steering: angle limited so that keyboard steering cannot flip the vehicle
	var alat: float = 6.2 * float(v.def.get("grip", 1.0)) * (SURF[surf_now][0] as float) + 0.8; var lim := minf(steer_max, atan(base * alat / maxf(speed * speed, 0.5))); 
	var pull := 0.0; if not tracked: for w in wheels: if w.hp <= 0.0 and w.road: pull += w.side * (0.018 if w.steer_k != 0.0 else 0.008)
	str_now = move_toward(str_now, steer * lim + clampf(pull, -0.035, 0.035) * clampf(base / 2.6, 0.35, 1.6) * clampf(absf(speed) / 6.0, 0.0, 1.0), dt * (1.7 if absf(speed) < 12.0 else 1.1))      # a flat tyre drags her to its own side
	# engine
	var p: float = v.def.power * 1000.0 * lerpf(0.68, 0.85, clampf(absf(speed) / v.def.vmax * 1.3, 0.0, 1.0)) * eng; var vmin := 1.9 if not tracked else 0.95; var f := th * p / maxf(absf(speed), vmin); f = clampf(f, -v.mass * 9.0, v.mass * 9.0)
	var rmax: float = v.def.vmax * (0.32 if not tracked else 0.5); if th < 0.0 and speed < -rmax: f = 0.0
	force_now = f; _rpm(dt, th, eng)
	var fd := f / maxf(1, n_drive); var mw := v.mass / maxf(1, n_road); grounded = 0; skid = 0.0; var steer_t := 0.0; var roll_f := 0.0
	for w in wheels:
		if not w.road: continue
		var hub := xf * w.rest; _q.from = hub + up * UP; _q.to = hub - up * (w.r + DROOP); var h := sp.intersect_ray(_q); var r := w.r * (0.62 if w.hp <= 0.0 and not tracked else 1.0)
		if h.is_empty(): w.touch = false; w.x = 0.0; w.drop = C.damp(w.drop, -minf(sag, DROOP), 10.0, dt); w.load = 0.0; continue
		var ln := hub.distance_to(h.position) * signf((hub - (h.position as Vector3)).dot(up)); var x := sag + (r - ln); w.drop = clampf(r - ln, -DROOP, UP)
		if x <= 0.0: w.touch = false; w.x = 0.0; w.load = 0.0; continue
		var n: Vector3 = h.normal; if n.dot(up) < 0.3: w.touch = false; continue
		var gp: Vector3 = h.position; var pv := vel + om.cross(gp - com); if h.collider is RigidBody3D: pv -= h.collider.linear_velocity
		var dx := -pv.dot(n); var fs := k * x + c * dx; if x > sag + UP * 0.7: fs += k * 6.0 * (x - sag - UP * 0.7) + c * maxf(dx, 0.0)
		fs = clampf(fs, 0.0, k * sag * 9.0); w.x = x; w.touch = true; w.load = fs; w.gp = gp; grounded += 1; if _fr % 6 == 0 or w.surf == "": w.surf = surface_of(h)
		var s: Array = SURF.get(w.surf, SURF["grass"]); var gr: float = lerpf(s[0], 1.0, 0.35 * (offroad - 0.7)) * float(v.def.get("grip", 1.0)) if w.surf not in ["road", "concrete"] else float(v.def.get("grip", 1.0)); if tracked: gr = maxf(gr, 0.82)
		if w.hp <= 0.0 and not tracked: gr *= 0.55
		# ground frame
		var a := str_now * w.steer_k if w.steer_k != 0.0 else 0.0
		if w.steer_k != 0.0 and absf(str_now) > 0.001: a = atan((zref - w.rest.z) * tan(str_now) / base)
		w.steer = a; var wf := fwd.rotated(up, -a); wf = (wf - n * wf.dot(n)).normalized(); var ws := wf.cross(n)
		if tracked: pv = vel - om * 0.0 + (om - up * om.dot(up)).cross(gp - com)            # turning on the spot is handled by the yaw controller
		var vl := pv.dot(wf); var vs := pv.dot(ws); var fl := 0.0
		if w.driven: fl += fd
		var rr: float = s[1] * (1.0 if not tracked else 0.8); if w.surf not in ["road", "concrete"]: rr *= 1.35 - 0.5 * offroad
		if w.hp <= 0.0 and not tracked: rr = rr * 1.4 + 0.10 + 0.012 * absf(speed)                            # running on the rim
		fl -= clampf(vl * mw / dt * 0.5, -rr * fs, rr * fs)
		var bk := braking * gr * fs * brake_k if not (handbrake and w.rear) else gr * fs; if bt > 0 and tracked: bk = gr * fs * 0.6
		if bk > 0.0: fl -= clampf(vl * mw / dt * 0.7, -bk, bk)
		if absf(th) < 0.05 and braking < 0.05: fl -= clampf(vl * mw / dt * 0.3, -0.06 * fs, 0.06 * fs)         # engine braking
		var ft := -vs * mw / dt * (0.42 if not tracked else 0.3); var mu := gr * fs; var ml := mu * (0.55 if handbrake and w.rear and absf(speed) > 3.0 else 1.0)
		ft = clampf(ft, -ml, ml); var tot := sqrt(fl * fl + ft * ft); w.slip = 0.0
		if tot > mu:
			w.slip = clampf(tot / maxf(mu, 1.0) - 1.0, 0.0, 1.0) * clampf((absf(vs) + absf(vl) * 0.3) / 4.0, 0.0, 1.0); skid = maxf(skid, w.slip)
			if handbrake and w.rear: fl *= mu / tot; ft *= mu / tot
			else: ft = clampf(ft, -mu * 0.95, mu * 0.95); var room := sqrt(maxf(mu * mu - ft * ft, 0.0)); fl = clampf(fl, -room, room)           # cornering grip first
		w.sv = vl if not (handbrake and w.rear) else 0.0
		# side forces act near the centre of mass height: less body roll
		var arm := gp - xf.origin; v.apply_force(n * fs + wf * fl, arm); v.apply_force(ws * ft, arm + up * minf((com - gp).dot(up) * (0.72 if not tracked else 0.85), 1.6)); roll_f += fl
	if grounded > 0: surf_now = wheels[_fr % wheels.size()].surf if wheels[_fr % wheels.size()].touch and wheels[_fr % wheels.size()].surf in SURF else surf_now
	v.apply_central_force(-vel * vel.length() * drag_k)
	if not tracked and grounded >= 2 and not handbrake and absf(speed) > 3.0:                    # stability control: no spinning out under full throttle
		var we := -speed * tan(str_now) / base; var wy := om.dot(up); var over := wy - we; if absf(wy) > absf(we) + 0.10: v.apply_torque(up * -clampf(over, -0.8, 0.8) * v.inertia.y * 4.5)
	if tracked: _skid_steer(dt, up, om, eng, bt)
	_water(dt, xf, vel, eng)
	# visuals
	for i in 2:
		var sd := -1 if i == 0 else 1; var yv := om.dot(up) * 1.3 * sd; track_v[i] = speed + yv if (v.comp.track_l if i == 0 else v.comp.track_r) > 0.0 else 0.0

func _skid_steer(dt: float, up: Vector3, om: Vector3, eng: float, bt: int) -> void:
	if grounded < 2: return
	var g := float(grounded) / n_road; var rate := deg_to_rad(v.def.get("turn", 40.0)) * clampf(1.15 - absf(speed) / v.def.vmax * 0.55, 0.3, 1.0) * eng; var want := -steer * rate * (-1.0 if throttle < -0.1 and speed < 0.5 else 1.0)
	if bt == 1: want = (rate * 0.25 * throttle) * (-1.0 if v.comp.track_r <= 0.0 else 1.0)
	elif bt == 2: want = 0.0
	var w := om.dot(up); var acc := clampf((want - w) * 6.0, -2.6, 2.6); v.apply_torque(up * acc * v.inertia.y * g)

func _rpm(dt: float, th: float, eng: float) -> void:
	var s: float = absf(speed) / v.def.vmax; var n := 5 if not tracked else 4; var g := clampi(int(s * n * 0.98) + 1, 1, n); if g != gear: gear = g
	var lo := float(g - 1) / n; var fr := clampf((s - lo) * n, 0.0, 1.1); var goal := 0.18 + 0.62 * fr * (0.5 + 0.5 * g / n) + 0.25 * absf(th); if eng <= 0.0: goal = 0.0
	if tracked and absf(steer) > 0.2: goal = maxf(goal, 0.55)
	rpm = C.damp(rpm, goal, 5.0, dt)

func _water(dt: float, xf: Transform3D, vel: Vector3, eng: float) -> void:
	swim = 0.0; if Game.world == null: return
	var wy: float = Game.world.data.water_y(xf.origin.x, xf.origin.z); if wy < -1e5 or wy < xf.origin.y - 0.2: return
	var am: bool = v.def.get("amphib", false); var h := v.half; var tot := 0.0; var body_h := v.box.size.y * (0.62 if am else 1.0)
	for sx: float in [-0.8, 0.8]: for sz: float in [-0.8, 0.8]:
		var p := xf * Vector3(h.x * sx, 0.35, v.box.get_center().z + h.z * sz); var dep := clampf((wy - p.y) / body_h, 0.0, 1.0); if dep <= 0.0: continue
		tot += dep * 0.25; var pv := vel + v.angular_velocity.cross(p - xf.origin); v.apply_force(Vector3(0, v.mass * 0.25 * (9.81 * dep * (1.75 if am else 0.42) - pv.y * 2.2 * dep), 0), p - xf.origin)
	swim = tot; if tot <= 0.0: return
	v.apply_central_force(-C.flat(vel) * v.mass * (0.55 if am else 1.6) * tot); v.apply_torque(-v.angular_velocity * v.inertia * 1.4 * tot)
	if am and grounded < n_road * 0.6:
		v.apply_central_force(-xf.basis.z * throttle * eng * v.mass * 1.5 * tot); v.apply_torque(xf.basis.y * -steer * eng * v.inertia.y * 0.55 * tot)
	if not am and v.engine_point().y < wy - 0.1 and v.engine_on: v.comp.engine = maxf(0.0, v.comp.engine - dt * 0.7); if v.comp.engine <= 0.0: v.set_engine(false)

func wheel_hp() -> float:
	var m := 0.0; for w in wheels: m += w.hp
	return m / maxf(1, wheels.size())
