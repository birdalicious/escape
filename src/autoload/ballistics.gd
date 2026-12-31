extends Node
## Every bullet, shell, rocket and missile. Integrated each physics tick with drag and gravity; penetration, ricochet
## and wounding follow the remaining kinetic energy.

const RHO := 1.225
## Resistance of a material relative to armour steel, per mm of thickness, and how far a probe looks for the exit face (m).
const MATS := {
	"concrete": [0.085, 0.8], "brick": [0.055, 0.7], "stone": [0.12, 1.2], "wood": [0.012, 0.9], "metal": [0.9, 0.3], "sheet": [0.55, 0.06],
	"glass": [0.02, 0.05], "earth": [0.030, 1.6], "terrain": [0.030, 0.0], "tree": [0.014, 1.1], "fence": [0.0, 0.05], "item": [0.02, 0.8], "sandbag": [0.034, 0.9],
}
const G := 9.81
const MAX_LIVE := 900

class Shot:
	var pos: Vector3; var vel: Vector3; var ammo: Dictionary; var id: String; var by: Soldier; var side := -1
	var k := 0.0                     # drag constant: a = k v^2
	var e0 := 1.0; var pen0 := 0.0; var mass := 0.004; var age := 0.0; var dist := 0.0; var life := 6.0; var start: Vector3; var bounces := 0; var holes := 0
	var tracer := false; var color := Color.WHITE; var big := false; var arty := false; var motor := 0.0; var thrust := 0.0
	var guide := ""; var target: Node3D; var aim_point := Vector3.INF; var launcher: Node3D; var phase := 0; var turn := 0.0; var vmax := 0.0; var decoyed := 0.0
	var node: Node3D; var loop: Node; var near: Array[Soldier] = []; var near_t := 0.0; var passed := {}; var ignore: Array[RID] = []; var weapon := ""; var cracked := false; var dead := false; var smoke_t := 0.0

var shots: Array[Shot] = []
var _zero := {}
var total_fired := 0
var debug_hook := Callable()          # tests: called as (event: String, shot, data)

# ================================================================ external ballistics helpers
static func drag_k(a: Dictionary) -> float:
	var r: float = a.cal * 0.0005; return 0.5 * RHO * PI * r * r / (a.m * 0.001) * a.cd

## Launch angle above the line of sight so that the bullet meets it again at `range_m` (sight sits `h` above the bore).
func zero_angle(ammo_id: String, v: float, range_m: float, h: float) -> float:
	if range_m <= 0.0: return 0.0
	var key := "%s|%d|%d|%d" % [ammo_id, int(v), int(range_m), int(h * 1000.0)]
	if _zero.has(key): return _zero[key]
	var a: Dictionary = DB.AMMO[ammo_id]; var ang := 0.0
	for it in 8:
		var y := flat_path(a, v, ang, range_m).x - h; ang -= atan(y / range_m)
	_zero[key] = ang; return ang

## [height relative to the bore line at launch, time] after `range_m` metres of level flight.
static func flat_path(a: Dictionary, v: float, ang: float, range_m: float) -> Vector2:
	var k := drag_k(a); var p := Vector2.ZERO; var vel := Vector2(cos(ang), sin(ang)) * v; var t := 0.0; var dt := 1.0 / 240.0; var burn: float = a.get("burn", 0.0); var th: float = a.get("thrust", 0.0)
	while p.x < range_m and t < 30.0:
		var s := vel.length(); var acc := -vel * s * k + Vector2(0, -G)
		if t < burn: acc += vel / maxf(s, 1.0) * th
		vel += acc * dt; var n := p + vel * dt
		if n.x >= range_m: var f := (range_m - p.x) / maxf(n.x - p.x, 1e-5); return Vector2(lerpf(p.y, n.y, f), t + dt * f)
		p = n; t += dt
		if vel.x < 1.0: break
	return Vector2(p.y, t)

## Elevation (radians) to hit a point `d` metres away and `dh` higher. NAN when out of reach. Used by gunners and artillery.
func solve_elevation(ammo_id: String, v: float, d: float, dh: float, high := false) -> Vector2:
	var a: Dictionary = DB.AMMO[ammo_id]; var lo := deg_to_rad(-12.0 if not high else 44.0); var hi := deg_to_rad(44.0 if not high else 86.0); var miss := func(ang: float) -> Vector2:
		var r := height_at_range(a, v, ang, d); return Vector2(r.x - dh, r.y)
	var a0: Vector2 = miss.call(lo); var a1: Vector2 = miss.call(hi)
	if signf(a0.x) == signf(a1.x): return Vector2(NAN, 0.0)
	var t := 0.0
	for i in 18:
		var mid := (lo + hi) * 0.5; var m: Vector2 = miss.call(mid); t = m.y
		if signf(m.x) == signf(a0.x): lo = mid
		else: hi = mid
	return Vector2((lo + hi) * 0.5, t)

static func height_at_range(a: Dictionary, v: float, ang: float, d: float) -> Vector2:
	var k := drag_k(a); var p := Vector2.ZERO; var vel := Vector2(cos(ang), sin(ang)) * v; var t := 0.0; var dt := clampf(d / maxf(v, 50.0) / 60.0, 0.004, 0.06); var burn: float = a.get("burn", 0.0); var th: float = a.get("thrust", 0.0)
	while t < 90.0:
		var s := vel.length(); var acc := -vel * s * k + Vector2(0, -G)
		if t < burn: acc += vel / maxf(s, 1.0) * th
		var nv := vel + acc * dt; var n := p + (vel + nv) * 0.5 * dt; vel = nv; t += dt
		if n.x >= d: var f := (d - p.x) / maxf(n.x - p.x, 1e-5); return Vector2(lerpf(p.y, n.y, f), t)
		p = n
		if vel.x < 0.5 or p.y < -2500.0: break
	return Vector2(-9999.0, t)

var _quick := {}
## Superelevation (radians) and flight time over `d` metres of flat fire, from a table that is built once per weapon and round.
func quick(ammo_id: String, v: float, d: float) -> Vector2:
	var key := "%s|%d" % [ammo_id, int(v)]
	if not _quick.has(key): _quick[key] = _quick_table(ammo_id, v)
	var t: PackedVector2Array = _quick[key]; var f := clampf(d / 20.0, 0.0, t.size() - 1.001); var i := int(f); return t[i].lerp(t[i + 1], f - i)

func _quick_table(ammo_id: String, v: float) -> PackedVector2Array:
	var a: Dictionary = DB.AMMO[ammo_id]; var out := PackedVector2Array([Vector2.ZERO]); var k := drag_k(a); var p := Vector2.ZERO; var vel := Vector2(v, 0.0); var t := 0.0; var dt := 1.0 / 240.0; var burn: float = a.get("burn", 0.0); var th: float = a.get("thrust", 0.0)
	while out.size() < 170 and t < 14.0 and vel.x > 4.0:
		var s := vel.length(); var acc := -vel * s * k + Vector2(0, -G)
		if t < burn: acc += vel / maxf(s, 1.0) * th
		vel += acc * dt; var n := p + vel * dt; t += dt
		while out.size() < 170 and n.x >= out.size() * 20.0: var x := out.size() * 20.0; var f := (x - p.x) / maxf(n.x - p.x, 1e-5); out.append(Vector2(-atan2(lerpf(p.y, n.y, f), x), t - dt + dt * f))
		p = n
	if out.size() < 2: out.append(Vector2(0.6, 3.0))
	return out

## Like lead(), but from the table: good for bullets, shells and rockets on flat arcs.
func lead_fast(ammo_id: String, v: float, from: Vector3, to: Vector3, tvel: Vector3, own_vel := Vector3.ZERO) -> Vector3:
	var p := to; var q := quick(ammo_id, v, from.distance_to(p))
	for i in 2: p = to + (tvel - own_vel) * q.y; q = quick(ammo_id, v, from.distance_to(p))
	var f := p - from; var l := Vector2(f.x, f.z).length(); var el := atan2(f.y, l); el += q.x * cos(el); f.y = 0.0; f = f.normalized(); return f * cos(el) + Vector3(0, sin(el), 0)

## Aim correction for a moving target: returns world direction for a direct-fire weapon (low arc).
func lead(ammo_id: String, v: float, from: Vector3, to: Vector3, tvel: Vector3, own_vel := Vector3.ZERO) -> Vector3:
	var p := to; var t := 0.0
	for i in 3:
		var d := Vector2(p.x - from.x, p.z - from.z).length(); var r := solve_elevation(ammo_id, v, maxf(d, 1.0), p.y - from.y)
		t = r.y if not is_nan(r.x) else d / maxf(v, 1.0); p = to + (tvel - own_vel) * t
		if i == 2:
			var ang := r.x if not is_nan(r.x) else deg_to_rad(20.0); var f := Vector3(p.x - from.x, 0, p.z - from.z).normalized(); return (f * cos(ang) + Vector3.UP * sin(ang)).normalized()
	return (to - from).normalized()

# ================================================================ firing
## opts: ammo, pos, dir, v, by, tracer, inherit, target, aim (Callable -> Vector3 for wire guided), launcher, weapon, ignore
func fire(o: Dictionary) -> Shot:
	var s := Shot.new(); var a: Dictionary = DB.AMMO[o.ammo]; s.id = o.ammo; s.ammo = a; s.pos = o.pos; s.start = o.pos; var v: float = o.get("v", a.v)
	s.vel = o.dir * v + o.get("inherit", Vector3.ZERO); s.by = o.get("by"); s.side = s.by.side if s.by else int(o.get("side", -1)); s.k = drag_k(a); s.mass = a.m * 0.001; s.pen0 = a.pen; s.life = a.get("life", 8.0 if s.mass < 0.1 else 14.0)
	s.e0 = 0.5 * s.mass * maxf(a.v, 1.0) * maxf(a.v, 1.0); s.big = a.get("big", false); s.arty = a.get("arty", false); s.weapon = o.get("weapon", "")
	if s.arty: s.life = 90.0
	s.tracer = o.get("tracer", false) and a.has("tr"); s.color = a.get("tr", Color(1, 0.7, 0.4)); s.motor = a.get("burn", 0.0); s.thrust = a.get("thrust", 0.0); s.guide = a.get("guide", ""); s.turn = deg_to_rad(a.get("turn", 0.0)); s.vmax = a.get("vmax", 0.0); s.target = o.get("target"); s.launcher = o.get("launcher"); s.aim_point = o.get("aim_point", Vector3.INF)
	if s.by: s.ignore.append(s.by.get_rid())
	if s.launcher is CollisionObject3D: s.ignore.append(s.launcher.get_rid())
	if s.by and s.by.vehicle is CollisionObject3D and s.by.vehicle != s.launcher: s.ignore.append(s.by.vehicle.get_rid())
	if a.has("model") and Game.world:
		s.node = DB.model("res://assets/models/weapons/%s.glb" % a.model, "east"); s.node.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; Game.world.fx_root().add_child(s.node); s.node.global_position = s.pos
		if a.get("motor", false): Fx.attach_motor(s.node, a.cal); s.loop = Sfx.loop("missile_motor_loop" if s.guide != "" else "rocket_motor_loop", s.node, 4.0, 900.0)
	total_fired += 1
	if shots.size() < MAX_LIVE: shots.append(s)
	_scan(s)
	if debug_hook.is_valid(): debug_hook.call("fire", s, o)
	return s

## Soldiers that could be hit or suppressed along the path, refreshed now and then.
func _scan(s: Shot) -> void:
	s.near_t = 0.35
	if Game.world == null: return
	var reach := s.vel.length() * 0.4 + 12.0; s.near = Game.world.soldiers_along(s.pos, s.vel.normalized(), minf(reach, 420.0), 14.0 + reach * 0.03)

func _physics_process(dt: float) -> void:
	if shots.is_empty(): return
	var sp := get_viewport().world_3d.direct_space_state if Game.world == null else Game.world.get_world_3d().direct_space_state; var i := 0
	while i < shots.size():
		var s := shots[i]
		if not s.dead: _advance(s, dt, sp)
		if s.dead:
			if s.node and is_instance_valid(s.node): Fx.detach_motor(s.node)
			if s.loop and is_instance_valid(s.loop): s.loop.queue_free()
			shots[i] = shots[-1]; shots.pop_back()
		else: i += 1

func _advance(s: Shot, dt: float, sp: PhysicsDirectSpaceState3D) -> void:
	s.age += dt; s.near_t -= dt; if not is_instance_valid(s.by): s.by = null                  # the shooter may be long gone
	if s.near_t <= 0.0: _scan(s)
	if s.guide != "": _guide(s, dt)
	var v := s.vel.length(); var acc := -s.vel * v * s.k
	if s.guide == "" or (s.motor <= 0.0 and s.guide != "wire"): acc.y -= G
	if s.motor > 0.0:
		s.motor -= dt
		if s.vmax <= 0.0 or v < s.vmax: acc += s.vel / maxf(v, 0.1) * s.thrust
	var nv := s.vel + acc * dt; var to := s.pos + (s.vel + nv) * 0.5 * dt; s.vel = nv; var from := s.pos
	if s.node and is_instance_valid(s.node):
		if s.motor > 0.0 or s.guide != "": s.smoke_t -= dt; if s.smoke_t <= 0.0: s.smoke_t = 0.03; Fx.trail(from, s.ammo.cal)
	for guard in 6:
		if s.dead: return
		var hit_t := _walk(s, from, to, sp)
		if hit_t: from = s.pos; to = s.pos + s.vel * dt * 0.35
		else: break
	if s.dead: return
	s.dist += s.pos.distance_to(to) if s.pos != to else 0.0; s.pos = to
	if s.node and is_instance_valid(s.node): s.node.look_at_from_position(s.pos, s.pos + s.vel, Vector3.UP if absf(s.vel.normalized().y) < 0.98 else Vector3.RIGHT)
	if s.ammo.has("prox") and s.age > 0.3: _proximity(s)
	if s.arty and not s.cracked and s.vel.y < 0.0 and s.ammo.cal > 60.0: _incoming(s)
	if s.age > s.life or s.pos.y < -60.0 or v < 25.0 and s.guide == "" and s.mass < 0.5: _expire(s)
	elif s.ammo.has("selfd") and s.age > float(s.ammo.selfd): detonate(s, s.pos, Vector3.UP, null)

## Move from a to b. Returns true when something changed the path (penetration, ricochet) and the rest of the tick must continue from s.pos.
func _walk(s: Shot, a: Vector3, b: Vector3, sp: PhysicsDirectSpaceState3D) -> bool:
	var q := PhysicsRayQueryParameters3D.create(a, b, C.MASK_BULLET, s.ignore); var h := sp.intersect_ray(q); var end: Vector3 = h.position if not h.is_empty() else b; var best: Soldier = null; var bt := 2.0; var bz := []
	for t in s.near:
		if not is_instance_valid(t) or t == s.by: continue
		if t.vehicle and t.vehicle.get("def") and not t.vehicle.def.seats[t.seat_idx].open: continue
		var r := _vs_soldier(s, t, a, end)
		if r and r[0] < bt: bt = r[0]; best = t; bz = r
	if best: return _hit_soldier(s, best, bz, a, end)
	if s.by and s.by.is_human and Game.world and Game.world.lamps: Game.world.lamps.shot(a, end)
	if h.is_empty(): return false
	s.dist += a.distance_to(h.position); return _hit_world(s, h, sp)

# ---------------------------------------------------------------- soldiers
## Closest approach between the bullet segment and the body axis. [t, zone, point, height fraction] on a hit; also handles near misses.
func _vs_soldier(s: Shot, t: Soldier, a: Vector3, b: Vector3) -> Array:
	var c := t.global_position if t.ragdoll_body == null else t.ragdoll_body.global_position; var ab := b - a; var l2 := ab.length_squared(); if l2 < 1e-6: return []
	var u := clampf((c + Vector3(0, 0.9, 0) - a).dot(ab) / l2, 0.0, 1.0); var d := (a + ab * u).distance_to(c + Vector3(0, 0.9, 0))
	if d > 7.0: return []
	var seg := t.hit_segment(); var r := _seg_seg(a, b, seg[0], seg[1]); var gap: float = r[2]
	if gap < Soldier.HIT_R and not (t.dead and t.ragdoll_body == null):
		var pt := a + ab * (r[0] as float); var f: float = r[1]; var zone := Soldier.Part.BODY
		if f > 0.60: zone = Soldier.Part.HEAD
		elif gap > 0.215 and f > 0.2: zone = Soldier.Part.ARM_R if (pt - seg[0]).dot(t.body_basis().x) > 0.0 else Soldier.Part.ARM_L
		return [maxf(0.0, (r[0] as float) - sqrt(maxf(0.0, Soldier.HIT_R * Soldier.HIT_R - gap * gap)) / sqrt(l2)), zone, pt, f]
	if not t.dead and t.vehicle == null and t.stance != Soldier.Stance.PRONE:      # legs
		var bb := t.body_basis(); var hip := t.global_position + bb.y * 0.5; var r2 := _seg_seg(a, b, t.global_position + Vector3(0, 0.05, 0), hip)
		if r2[2] < 0.19:
			var pt := a + ab * (r2[0] as float); return [r2[0], Soldier.Part.LEG_R if (pt - hip).dot(bb.x) > 0.0 else Soldier.Part.LEG_L, pt, 0.0]
	if not t.dead and gap < 6.5 and s.vel.length() > 120.0 and not s.passed.has(t):     # near miss
		s.passed[t] = true
		if not (s.by and s.by.side == t.side and s.start.distance_to(t.global_position) < 25.0):
			var str := (1.0 - gap / 6.5) * clampf(0.10 + s.mass * 6.0, 0.10, 0.75); t.suppress(str, s.start); if t.brain: t.brain.on_bullet(s, gap)
		if t.is_human:
			var pt := a + ab * (r[0] as float); Sfx.crack(pt, s.vel.length() > C.SPEED_OF_SOUND * 1.02, gap, s.mass, s.start)
	return []

static func _seg_seg(p1: Vector3, q1: Vector3, p2: Vector3, q2: Vector3) -> Array:
	var d1 := q1 - p1; var d2 := q2 - p2; var r := p1 - p2; var a := d1.length_squared(); var e := d2.length_squared(); var f := d2.dot(r); var s := 0.0; var t := 0.0
	if a < 1e-9: t = clampf(f / maxf(e, 1e-9), 0.0, 1.0)
	else:
		var c := d1.dot(r)
		if e < 1e-9: s = clampf(-c / a, 0.0, 1.0)
		else:
			var b := d1.dot(d2); var den := a * e - b * b
			s = clampf((b * f - c * e) / den, 0.0, 1.0) if den > 1e-9 else 0.0
			t = (b * s + f) / e
			if t < 0.0: t = 0.0; s = clampf(-c / a, 0.0, 1.0)
			elif t > 1.0: t = 1.0; s = clampf((b - c) / a, 0.0, 1.0)
	return [s, t, (p1 + d1 * s).distance_to(p2 + d2 * t)]

func energy(s: Shot) -> float:
	return 0.5 * s.mass * s.vel.length_squared()

func pen_now(s: Shot) -> float:
	return s.pen0 * pow(clampf(energy(s) / s.e0, 0.0, 1.6), 0.75)

func _hit_soldier(s: Shot, t: Soldier, z: Array, a: Vector3, b: Vector3) -> bool:
	var pt: Vector3 = z[2]; var zone: int = z[1]; var dir := s.vel.normalized(); s.dist += a.distance_to(pt)
	if t.vehicle and t.vehicle.get("def") and t.vehicle.def.has("tub") and t.vehicle.def.seats[t.seat_idx].role != "cargo" and not s.ammo.has("he") and pen_now(s) < float(t.vehicle.def.tub) * randf_range(0.5, 1.5):      # armoured seats and cockpits
		Fx.impact(pt, -dir, "metal", s.mass); Sfx.at("hit_metal", pt, -2.0); if not t.dead: t.suppress(0.5, s.start)
		s.dead = true; return false
	if s.ammo.has("he") or s.ammo.has("smoke") or s.mass > 0.15 and s.ammo.has("heat"):
		if s.dist > float(s.ammo.get("arm", 0.0)): detonate(s, pt, -dir, t); return false
		t.hurt(clampf(energy(s) / 2500.0, 0.1, 0.8), zone, s.by, dir, "impact"); s.dead = true; return false
	var frontal := dir.dot(-t.body_basis().z) < -0.2; var face: bool = zone == Soldier.Part.HEAD and frontal and z[3] < 0.93
	var arm := 0.0 if face else t.armor_at(zone, frontal); var e := energy(s); var p := pen_now(s); var blunt := 0.0
	if zone == Soldier.Part.BODY and z[3] < 0.10: arm = 0.0
	if arm > 0.0:
		if p <= arm * 1.05:                                  # stopped by the plate
			blunt = clampf(e / 1000.0 * 0.075, 0.02, 0.6); t.hurt(blunt, zone, s.by, dir, "blunt"); Fx.impact(pt, -dir, "metal", s.mass); Sfx.at("hit_metal", pt, -4.0); s.dead = true
			if debug_hook.is_valid(): debug_hook.call("armor", s, {"target": t, "zone": zone, "blunt": blunt})
			return false
		s.vel *= sqrt(pow(clampf((p - arm) / p, 0.02, 1.0), 1.0 / 0.75)); e = energy(s)
	var mult: float = [3.4, 1.0, 0.42, 0.42, 0.46, 0.46][zone]; var dmg := 0.37 * pow(e / 1000.0, 0.6) * mult * (1.0 + clampf((s.ammo.cal - 7.8) * 0.045, -0.12, 0.6))
	t.hurt(dmg, zone, s.by, dir, "bullet"); Fx.goo(pt, dir, t, dmg); Sfx.at("hit_blob", pt, -2.0)
	if t.dead and t.ragdoll_body: t.push_ragdoll(dir * s.mass * s.vel.length() * 9.0, pt - t.ragdoll_body.global_position)
	if debug_hook.is_valid(): debug_hook.call("hit", s, {"target": t, "zone": zone, "dmg": dmg, "e": e})
	# about 35 cm of jelly behaves like soft armour: strong rounds carry on
	var need := 1.9; var pn := pen_now(s); s.near.erase(t)
	if pn <= need: s.dead = true; return false
	s.vel = (s.vel * sqrt(pow((pn - need) / pn, 1.0 / 0.75))).rotated(Vector3.UP, C.gauss() * 0.02); s.pos = pt + dir * 0.4; return true

# ---------------------------------------------------------------- world, walls, vehicles
func _hit_world(s: Shot, h: Dictionary, sp: PhysicsDirectSpaceState3D) -> bool:
	var col: Object = h.collider; var pt: Vector3 = h.position; var n: Vector3 = h.normal; var dir := s.vel.normalized(); if n.dot(dir) > 0.0: n = -n
	if col and col.has_method("take_shot"):                       # vehicles, crates, targets, doors
		var res: int = col.take_shot(s, h)                         # 0 stopped, 1 passes (s.vel / s.pos updated), 2 bounced
		if res == 0: s.dead = true; return false
		return true
	var mat: String = Game.world.material_of(h) if Game.world else "concrete"
	if mat == "fence" and s.mass < 0.6: s.pos = pt + dir * 0.05; _soft_ignore(s, h); return true
	if s.ammo.has("he") or s.ammo.has("smoke") or s.ammo.has("heat"):
		if mat == "glass" and Game.world: Game.world.break_glass(h, dir); s.pos = pt + dir * 0.03; return true
		if s.dist > float(s.ammo.get("arm", 0.0)): detonate(s, pt, n, col)
		else: Fx.impact(pt, n, mat, s.mass); s.dead = true
		return false
	if pt.y < 0.3 and Game.world and Game.world.water_depth(pt) > 0.02: mat = "water"
	Fx.impact(pt, n, mat if mat != "terrain" else Game.world.surface_at(pt) if Game.world else "dirt", s.mass); Sfx.impact(pt, mat, s.mass)
	if mat == "glass" and Game.world: Game.world.break_glass(h, dir)
	if debug_hook.is_valid(): debug_hook.call("impact", s, {"mat": mat, "point": pt, "e": energy(s)})
	var m: Array = MATS.get(mat, MATS["concrete"]); var inc := absf(dir.dot(n)); var e := energy(s)
	# ricochet: shallow angle on something hard
	var hard: float = {"metal": 0.42, "concrete": 0.24, "stone": 0.26, "terrain": 0.10, "brick": 0.16, "sheet": 0.16, "water": 0.10}.get(mat, 0.0)
	if inc < hard and s.bounces < 2 and randf() < 0.8:
		s.bounces += 1; s.vel = (s.vel.bounce(n) * randf_range(0.35, 0.62)); s.vel = s.vel.rotated(Vector3.UP, C.gauss() * 0.10) + n * s.vel.length() * randf_range(0.0, 0.08); s.pos = pt + n * 0.02; s.passed.clear(); Sfx.ricochet(pt); return s.vel.length() > 30.0 or _kill(s)
	if mat in ["terrain", "water"]: s.dead = true; return false
	# penetration: find the far face, compare its steel equivalent with what the round can still do
	var probe: float = m[1]; var far := pt + dir * probe; var back := sp.intersect_ray(PhysicsRayQueryParameters3D.create(far, pt, C.MASK_BULLET, s.ignore)); var thick := probe
	if mat == "tree": thick = clampf(0.34 * inc, 0.08, 0.5)
	elif mat == "glass": thick = 0.008 / maxf(inc, 0.2)
	elif not back.is_empty() and back.rid == h.rid: thick = maxf(0.004, pt.distance_to(back.position))
	elif mat == "sheet": thick = 0.0015 / maxf(inc, 0.15)
	if mat == "sheet": thick = minf(thick, 0.004 / maxf(inc, 0.15))
	if mat == "metal" and thick > 0.12: thick = 0.012 / maxf(inc, 0.15)               # hollow sections, beams
	var need := thick * 1000.0 * float(m[0]); var p := pen_now(s)
	if p <= need or s.holes > 6: s.dead = true; return false
	s.holes += 1; s.vel *= sqrt(pow(clampf((p - need) / p, 0.0, 1.0), 1.0 / 0.75)); var dev := clampf(need / p, 0.0, 1.0) * 0.05; s.vel = s.vel.rotated(Vector3.UP, C.gauss() * dev).rotated(Vector3.RIGHT, C.gauss() * dev); s.pos = pt + dir * (thick + 0.015)
	Fx.impact(s.pos, dir, mat, s.mass * 0.6)
	if debug_hook.is_valid(): debug_hook.call("pen", s, {"mat": mat, "thick": thick, "left": energy(s) / e})
	return s.vel.length() > 30.0 or _kill(s)

func _soft_ignore(s: Shot, h: Dictionary) -> void:
	s.ignore = s.ignore.duplicate(); s.ignore.append(h.rid)

func _kill(s: Shot) -> bool:
	s.dead = true; return false

func _expire(s: Shot) -> void:
	if s.ammo.has("he") and s.mass > 0.15 and (s.guide != "" or s.id in ["pg7", "og7", "law"]): detonate(s, s.pos, Vector3.UP, null)
	else: s.dead = true

# ================================================================ warheads
func detonate(s: Shot, p: Vector3, n: Vector3, struck: Object) -> void:
	if s.dead: return
	s.dead = true
	if debug_hook.is_valid(): debug_hook.call("boom", s, {"point": p, "struck": struck})
	if s.ammo.has("smoke"): Fx.impact(p, n, "dirt", 0.05); if Game.world: Game.world.add_smoke(p, 9.0, float(s.ammo.smoke)); return
	explode(p + n * 0.12, s.ammo.get("he", "frag"), s.by, {"normal": n, "struck": struck, "dir": s.vel.normalized()})

## Blast + fragments. `kind` = key of DB.EXPLOSIONS.
signal exploded(p: Vector3, kind: String, by: Soldier)
func explode(p: Vector3, kind: String, who: Variant, o := {}) -> void:
	var by: Soldier = who if is_instance_valid(who) else null      # the thrower may have left the world meanwhile
	exploded.emit(p, kind, by)
	var x: Dictionary = DB.EXPLOSIONS[kind]; var kg: float = x.kg; var w: World = Game.world; Fx.explosion(p, x, o.get("normal", Vector3.UP)); Sfx.explosion(x.snd, p, kg)
	if w == null: return
	w.noise(p, 1400.0 + kg * 60.0, by); var rb := 3.3 * pow(kg, 0.3333); var rf := clampf(sqrt(float(x.frag)) * 0.75, 0.0, 70.0); var reach := maxf(rb * 2.2, rf); var sp := w.get_world_3d().direct_space_state
	var cone: float = x.get("cone", 0.0); var cdir: Vector3 = o.get("dir", Vector3.FORWARD); if cone > 0.0: reach = x.range
	for t: Soldier in w.soldiers_near(p, reach + 1.0):
		var shield := 1.0
		if t.vehicle:
			if t.vehicle.get("def") == null or not t.vehicle.def.seats[t.seat_idx].open: continue
			shield = float(t.vehicle.def.get("shell", 0.45)) if t.seat_pose != "stand" else 0.75
			if t.vehicle.kind == "static": shield = 1.0
		var c := t.center(); var d := maxf(p.distance_to(c), 0.25)
		if cone > 0.0 and d > 3.0 and rad_to_deg(cdir.angle_to(c - p)) > cone * 0.5: continue
		var clear := 0.0
		for pt: Vector3 in [c, c + Vector3(0, 0.45 if t.stance != Soldier.Stance.PRONE else 0.12, 0)]:
			if sp.intersect_ray(PhysicsRayQueryParameters3D.create(p, pt, C.L_WORLD | C.L_VEHICLE if t.vehicle == null else C.L_WORLD)).is_empty(): clear += 0.5
		if t.dead: t.push_ragdoll((c - p).normalized() * 260.0 * rb / (d + 1.0) + Vector3(0, 120.0 * rb / (d + 1.0), 0)); continue
		var blast := pow(clampf(1.0 - d / (rb * 2.0), 0.0, 1.0), 1.6) * 2.4 * (0.25 + 0.75 * clear) * shield
		var area: float = [0.62, 0.42, 0.16][t.stance] if t.vehicle == null else 0.3; var hits := float(x.frag) * area / (4.0 * PI * d * d) * clear * shield * exp(-d / 26.0)
		if cone > 0.0: hits = float(x.frag) * area / (1.1 * d * d) * clear
		var dir := (c - p).normalized()
		if blast > 0.02: t.hurt(blast, Soldier.Part.BODY, by, dir, "blast")
		var nh := mini(int(hits) + (1 if randf() < fposmod(hits, 1.0) else 0), 14)
		for i in nh:
			if t.dead: break
			var roll := randf(); var zone := Soldier.Part.HEAD if roll < 0.16 else (Soldier.Part.BODY if roll < 0.56 else int(2 + randi() % 4)); var ap: float = float(x.fpen) * clampf(1.2 - d / 60.0, 0.2, 1.0)
			if t.armor_at(zone, true) < ap or randf() < 0.12: t.hurt(randf_range(0.10, 0.30) * (1.7 if zone == Soldier.Part.HEAD else 1.0), zone, by, dir, "frag")
		if not t.dead: t.suppress(clampf(1.3 - d / (reach * 1.3), 0.1, 1.0), p)
		if x.has("stun") and d < 9.0 and clear > 0.0: t.stun = maxf(t.stun, float(x.stun) * (1.0 - d / 9.0)); t.suppression = 1.0
		if t.is_human and Game.controller:
			Game.controller.shake(clampf(rb * 1.8 / d, 0.0, 2.2))
			if d < rb * 1.7: Sfx.deafen(clampf(1.0 - d / (rb * 1.7), 0.0, 1.0))
		elif t.dead and t.ragdoll_body: t.push_ragdoll(dir * 240.0 * rb / (d + 1.0) + Vector3(0, 180.0 * rb / (d + 1.0), 0))
	w.blast(p, x, by, o)

func _proximity(s: Shot) -> void:
	if s.target and is_instance_valid(s.target) and s.pos.distance_to(s.target.global_position) < float(s.ammo.prox) + 1.5: detonate(s, s.pos, Vector3.UP, s.target)

func _incoming(s: Shot) -> void:
	if Game.world == null: return
	var g: float = Game.world.height_at(s.pos.x, s.pos.z); var t := (s.pos.y - g) / maxf(-s.vel.y, 1.0)
	if t < 2.4: s.cracked = true; Sfx.at("shell_incoming", s.pos + s.vel * 1.2, 2.0, 1.0, "", 900.0)

# ================================================================ guidance
func _guide(s: Shot, dt: float) -> void:
	if s.decoyed > 0.0: s.decoyed -= dt
	var goal := Vector3.INF
	match s.guide:
		"wire":
			if s.launcher and is_instance_valid(s.launcher) and s.launcher.has_method("guide_point"): goal = s.launcher.guide_point(s)
		"heat", "lock", "top":
			if s.target and is_instance_valid(s.target) and s.target.is_inside_tree():
				var tv: Vector3 = s.target.linear_velocity if s.target is RigidBody3D else Vector3.ZERO; var d := s.pos.distance_to(s.target.global_position); goal = s.target.global_position + Vector3(0, 1.1, 0) + tv * clampf(d / maxf(s.vel.length(), 60.0), 0.0, 3.0)
				if s.guide == "top" and d > 45.0 and s.phase == 0:
					var rise := clampf(d * 0.32, 25.0, 150.0); goal.y += rise
					if s.pos.y > s.target.global_position.y + rise * 0.8 or d < 130.0: s.phase = 1
				if s.guide == "heat" and s.target.has_method("flare_spoof") and s.target.flare_spoof(s): s.target = null; s.decoyed = 9.0
	if goal == Vector3.INF or s.age < 0.12: return
	if s.guide == "lock" and s.age < 0.35: return
	var want := (goal - s.pos).normalized(); var sp := s.vel.length(); var cur := s.vel / maxf(sp, 0.1); var ang := cur.angle_to(want); var lim := s.turn * dt * (1.0 if sp > 60.0 else 2.2)
	if ang > 1e-4: cur = cur.slerp(want, minf(1.0, lim / ang)).normalized()
	s.vel = cur * sp
	if s.motor <= 0.0 and s.guide != "heat": s.vel -= s.vel * 0.02 * dt
