class_name AICrew
extends RefCounted
## The crew of one vehicle, aircraft or static weapon: gunnery, driving, smoke and flares, bailing out.

class Gun:
	var t: Turret; var c: Contact; var vis := false; var vis_t := -99.0; var err := Vector2.ZERO; var goal := Vector2.ZERO; var burst := 0; var n0 := 0; var rest := 0.0; var on := 0.0; var point := Vector3.INF; var rel := Vector3.ZERO; var scan := 0.0; var scan_p := 0.02; var scan_t := 0.0; var guide_until := 0.0; var fi := 0; var shots := 0; var next := 0.0; var line_ok := false; var salvo := 0; var keep := false

var v: Vehicle; var d: AIDirector; var w: World; var next := 0.0; var last := 0.0; var guns: Array[Gun] = []; var pilot: AIPilot; var group: AIGroup
# ---- driving
var mode := "idle"; var path := PackedVector2Array(); var seg := 0; var total := 0.0; var dest := Vector3.INF; var speed_k := 1.0; var convoy := 0; var stuck_t := 0.0; var back_until := 0.0; var back_steer := 0.0; var tries := 0; var slow := 99.0; var avoid := 0.0; var face := Vector3.INF; var pos_t := 0.0; var idle_t := 0.0; var _cum := PackedFloat32Array(); var hit_hull := 1.0; var hurt_t := -99.0; var jockey_t := 0.0; var way := 0.0; var fleeing := 0.0; var bail_t := -99.0; var relief_t := 0.0

func _init(vehicle: Vehicle, dir: AIDirector) -> void:
	v = vehicle; d = dir; w = dir.world; next = Game.time + randf() * 0.2; last = Game.time; hit_hull = v.hull; way = v.global_position.length()
	for t in v.turrets: var q := Gun.new(); q.t = t; guns.append(q)
	if v.drive is DriveAir: pilot = AIPilot.new(self)

func valid() -> bool:
	if not is_instance_valid(v) or v.wrecked: return false
	for o in v.occupants: if o and not o.dead and not o.is_human: return true
	return false

func driver_ai() -> bool: var o := v.driver(); return o != null and not o.is_human and o.able()

# ================================================================ clock
func tick(dt: float) -> void:
	if v.asleep: return
	if Game.time >= next: var far := w.listener_dist(v.global_position); next = Game.time + (0.18 if far < 900.0 else 0.4) * randf_range(0.9, 1.1); _think()
	for q in guns: _gun_tick(q, dt)
	if v.drive is DriveGround: _drive(dt)
	elif pilot and driver_ai(): pilot.tick(dt)

func _think() -> void:
	var dt := clampf(Game.time - last, 0.05, 1.5); last = Game.time; group = null
	for o in v.occupants: if o and not o.is_human and o.group is AIGroup: group = o.group; break
	if group == null: return
	if v.hull < hit_hull - 0.02: hurt_t = Game.time; hit_hull = v.hull; group.alarm()
	if v.burning >= 0.0 and v.altitude() < 4.0 and v.linear_velocity.length() < 9.0 or not v.can_move() and not v.can_fight() and v.kind != "static" and v.altitude() < 3.0 and v.linear_velocity.length() < 3.0 and group.state == "combat" or pilot and not v.can_move() and v.altitude() < 3.0 and v.linear_velocity.length() < 1.5 and v.crew_count() > 0: _bail(); return
	_relief(dt); _spot(dt)
	for q in guns: _gun_think(q)
	if v.drive is DriveGround and driver_ai(): _ahead()

## The man at the controls is out of action: whoever can reach them shoves him aside. Co-pilots and gunners of gunships have a stick of their own.
func _relief(dt: float) -> void:
	var fly := v.drive is DriveAir; if v.steered() or v.kind == "static" or v.driver() == null and not (fly and v.altitude() > 3.0): relief_t = 0.0; return
	var who: Soldier = null; var need := 99.0
	for i in range(1, v.occupants.size()):
		var o := v.occupants[i]; if o == null or o.is_human or not o.able(): continue
		var role: String = v.def.seats[i].role; var t: float = {"copilot": 0.9, "commander": 2.2, "gunner": 2.6}.get(role, 3.4); if fly and role == "gunner" and v.def.get("crew", 0) == 2: t = 1.3
		if not fly and role == "gunner" and guns.any(func(q: Gun) -> bool: return q.t == v.turret_of(i) and q.c != null and Game.time - q.vis_t < 12.0): continue
		if t < need: need = t; who = o
	relief_t += dt; if who == null or relief_t < need: return
	relief_t = 0.0; if not v.relieve(who, 0): return
	group.note("takes over the controls" if fly else "takes the wheel"); group.tally("relieved")
	if fly and pilot and not group.cargo_run and group.order().get("k", "") in ["cas", "attack", "hunt", "patrol", "move"] and v.def.get("crew", 0) == 2: group.give({"k": "rtb", "p": pilot.home}, true)      # one man alone takes her home

## Out they go, one after the other.
func _bail() -> void:
	var can := false; for o in v.occupants: if o and not o.is_human and o.able(): can = true
	if not can: return
	if Game.time - bail_t > 20.0: group.note("bails out of the " + v.def.name); group.tally("bailed")
	bail_t = Game.time; var first := v.altitude() < 6.0                 # high up nobody waits for his turn
	for o in v.occupants: if o and not o.is_human and o.unconscious and not o.dead: o.leave_vehicle(); if first: return      # dragged out by the others
	for o in v.occupants: if o and not o.is_human and o.able(): o.leave_vehicle(); if o.brain is AIBrain: (o.brain as AIBrain).set_job({"k": "slot"}); if first: return

## Everybody with a window looks out.
func _spot(dt: float) -> void:
	var n := group.foes.size(); if n == 0: return
	var brief := Vector3.INF; if pilot: var o := group.order(); if o.has("p") and o.get("k", "") in ["cas", "attack", "hunt"]: brief = o.p
	for i in v.occupants.size():
		var o := v.occupants[i]; if o == null or o.is_human or not o.able(): continue
		var role: String = v.def.seats[i].role; if role == "cargo": continue
		var t := v.turret_of(i); var q: Gun = null; for g in guns: if g.t == t: q = g
		var e := t.sight_pos() if t else v.global_transform * Vector3(0, v.box.end.y + 0.1, -v.half.z * 0.3); var optics := 1.9 if t and t.def.optic.get("zooms", [1.0]).size() > 1 else 1.2; if v.kind in ["heli", "plane"]: optics *= 1.6
		for k in mini(n, 3):
			var f := group.foe_at(randi() % n); if f == null: continue
			var toward := (f.global_position - e).normalized(); var looking := t != null and randf() < 0.6; AIBrain.notice(group, o, e, t.sight_dir() if looking else toward, f, dt * float(n) / mini(n, 3), (optics if looking else optics * 0.45) * (4.0 if brief != Vector3.INF and f.global_position.distance_to(brief) < 500.0 else 1.0))
		if q and q.c and is_instance_valid(q.c.o): AIBrain.notice(group, o, e, (q.c.pos - e).normalized(), q.c.o, dt, optics)

# ================================================================ gunnery
## How well does this mount hurt that kind of target from here? Returns [score, feed].
static func rate(m: Mount, c: Contact, dist: float) -> Array:
	var best := [0.0, m.feed]; var df: Dictionary = m.def
	for f in df.feed.size():
		if m.total_feed(f) <= 0: continue
		var a: Dictionary = DB.AMMO[df.feed[f][0]]; var cal: float = a.cal; var guide: String = a.get("guide", ""); var pen: float = maxf(a.pen, a.get("heat", 0.0)); var reach := 900.0; var sc := 0.0; var he: bool = a.has("he"); var missile := guide != ""
		if missile: reach = 3200.0 if guide != "heat" else 3800.0
		elif df.get("bomb", false) or a.has("thrust"): reach = 1400.0
		elif cal >= 100.0: reach = 2800.0
		elif a.v < 300.0: reach = 1300.0
		elif cal >= 20.0: reach = 1900.0
		elif cal > 12.0: reach = 1500.0
		if dist > reach or missile and dist < 70.0: continue
		match c.kind:
			"air": sc = 1.3 if guide == "heat" else (0.0 if missile else (0.9 if cal in [23.0, 25.0, 30.0] else (0.35 if cal < 20.0 else 0.03)))
			"armor":
				var vd: Dictionary = (c.o as Vehicle).def if c.o is Vehicle else {}; var sd: float = (vd.get("armor", [100.0, 60.0]) as Array)[1]; var fr: float = (vd.get("armor", [100.0, 60.0]) as Array)[0]; sc = 1.35 if pen > fr * 1.05 else (0.75 if pen > sd * 1.05 else 0.02); if guide == "heat": sc = 0.0
			"light": sc = 0.7 if missile and guide != "heat" else (1.0 if cal >= 20.0 and he else (0.8 if pen > 9.0 else 0.18)); if guide == "heat": sc = 0.0
			"soft": sc = 0.3 if missile and guide != "heat" else (1.0 if he else (0.85 if cal > 12.0 else 0.6)); if guide == "heat": sc = 0.0
			"static": sc = 0.08 if missile and guide != "heat" else (1.1 if he else 0.8); if guide == "heat": sc = 0.0
			_: sc = 0.0 if missile else (0.95 if he and cal < 50.0 else (0.5 if he else (0.9 if cal < 20.0 else 0.25)))
		if df.get("single", false) and not missile and c.kind == "man": sc = (1.3 if m.reload_t <= 0.0 and dist > 45.0 else 0.2) if he and c.aimed != -1 and _worth_a_shell(c) else 0.12
		if sc > best[0]: best = [sc, f]
	return best

## Shells are for men with rockets, men in buildings and bunches of them.
static func _worth_a_shell(c: Contact) -> bool:
	if not is_instance_valid(c.o) or not c.o is Soldier: return false
	var s := c.o as Soldier; var w: World = Game.world; if s.inv.launcher or w.structs.building_at(c.pos) >= 0: return true
	var n := 0; for o in w.soldiers_near(c.pos, 8.0): if not o.dead and o.side == s.side: n += 1
	return n >= 3

func _gun_think(q: Gun) -> void:
	var t := q.t; var who := t.gunner(); if who == null or who.is_human or not who.able(): t.trigger = false if who == null else t.trigger; q.c = null; return
	t.raw = true; if Game.time < q.guide_until: q.vis = _los(q); return
	if v.def.threat == "arty" or not t.lay.is_empty(): t.trigger = false; return                                     # fire missions come from the director
	var best: Contact = null; var bs := 0.03; var bm := t.sel; var bf := 0; var y0 := deg_to_rad(t.def.yaw[0]); var y1 := deg_to_rad(t.def.yaw[1])
	for c in group.fresh:
		if c.gone() or group.hold_fire and Game.time - hurt_t > 10.0: continue
		var to := c.pos - v.global_position; var dist := to.length(); var l := v.global_basis.inverse() * to; var yw := C.yaw_of(l); if y1 - y0 < TAU - 0.02 and (yw < y0 - 0.15 or yw > y1 + 0.15): continue
		var pt := atan2(l.y, Vector2(l.x, l.z).length()); if pt < deg_to_rad(t.def.pitch[0]) - 0.05 or pt > deg_to_rad(t.def.pitch[1]): continue
		for i in t.mounts.size():
			var r := rate(t.mounts[i], c, dist); if r[0] <= 0.0: continue
			var sc: float = r[0] * c.threat() * 150.0 / (dist + 150.0) * (1.0 if c.age() < 3.0 else (0.4 if c.age() < 12.0 else 0.08)) / (1.0 + 0.25 * c.aimed); if c == q.c: sc *= 1.6 if q.vis else 1.1
			if t.mounts[i].reload_t > 1.0: sc *= 0.55
			if sc > bs: bs = sc; best = c; bm = i; bf = r[1]
	if best != q.c: q.c = best; q.on = 0.0; q.burst = 0; q.vis = false; q.err = Vector2(C.gauss(), C.gauss()) * 0.02; q.shots = 0; q.goal = Vector2.ZERO; if best and t.gunner(): _spread(q, t.gunner(), 0.5 if t.mounts[bm].def.get("single", false) else 1.0)
	if best == null: t.trigger = false; t.lock_target = null; return
	if bm != t.sel: t.sel = bm; t.lock_target = null; t.lock_t = 0.0; q.burst = 0
	if t.mount().feed != bf: t.mount().select_feed(bf)
	q.vis = _los(q); if q.vis: q.vis_t = Game.time

func _los(q: Gun) -> bool:
	var c := q.c; if c == null or not is_instance_valid(c.o) or not c.o.is_inside_tree(): return false
	var e := q.t.sight_pos(); var ex: Array[RID] = [v.get_rid()]; var pts: Array[Vector3] = []; var vel := Vector3.ZERO
	if c.o is Soldier: var s := c.o as Soldier; pts = [s.center(), s.eye_pos()]; vel = s.anim_velocity
	else: var o := c.o as Vehicle; ex.append(o.get_rid()); vel = o.linear_velocity; pts = [o.global_transform * o.box.get_center(), o.global_transform * Vector3(0, o.box.end.y - 0.4, o.box.get_center().z)]
	for p in pts:
		if e.distance_to(p) > 5.0 and w.sees(e, p, ex) and w.clarity(e, p) > 0.10:
			q.point = p; q.rel = p - c.o.global_position; c.seen(q.t.gunner(), c.o.global_position, vel); q.line_ok = _line(q, p, ex); return true
	return false

func _line(q: Gun, p: Vector3, ex: Array[RID]) -> bool:
	var m := q.t.mount(); if m == null: return false
	var from := q.t.barrel_point(m); var dv := p - from; var dist := dv.length(); var dir := dv / maxf(dist, 0.1); if not w.ray(from, from + dir * minf(dist - 0.5, 60.0), C.L_WORLD | C.L_TREE, ex).is_empty(): return false
	for s in w.soldiers_near(from + dir * minf(dist, 90.0) * 0.5, minf(dist, 90.0) * 0.5 + 2.0): if not s.dead and not C.hostile(s.side, group.side) and s.vehicle != v: var r := s.center() - from; var t := r.dot(dir); if t > 0.0 and t < dist + 4.0 and (r - dir * t).length() < 0.7 + t * 0.01: return false
	return not (m.ammo().has("he") and d.friends_near(p, group.side, 9.0 if m.ammo().cal < 60.0 else 16.0) > 0)

## A searchlight wanders over the ground until somebody turns up, then it stays on them.
func _sweep(t: Turret, who: Soldier) -> void:
	v.lights = d.dark > 0.4 and who.able(); t.trigger = false; if not v.lights or group == null: return
	t.raw = true; var from := t.sight_pos(); var best: Contact = null; var bd := 380.0
	for c in group.fresh: var dc := c.pos.distance_to(from); if c.kind != "air" and c.age() < 12.0 and dc < bd: bd = dc; best = c
	if best == null:      # something moved at the edge of the beam: back to it for a closer look
		for c: Contact in group.contacts.values(): if not c.known() and c.aware > 0.35 and not c.heard and Game.time - c.checked < 3.0 and c.pos != Vector3.ZERO and c.pos.distance_to(from) < 200.0: best = c
	if best: t.aim = (best.guess() + Vector3(0, 0.9, 0) - from).normalized(); return
	var k := Game.time + way; var yw := t.rest_yaw + sin(k * 0.13) * 1.5 + sin(k * 0.31) * 0.45; var far := 48.0 + sin(k * 0.21) * 22.0
	var p := v.global_position + v.global_basis * C.dir_from(yw, 0.0) * far; p.y = w.height_at(p.x, p.z) + 0.6; t.aim = (p - from).normalized()

func _gun_tick(q: Gun, dt: float) -> void:
	var t := q.t; var who := t.gunner(); if who == null or who.is_human: return
	if v.lamp_node: _sweep(t, who); return
	var m := t.mount(); var now := Game.time; if not who.able() or m == null: t.trigger = false; return
	if not t.lay.is_empty(): return
	t.raw = true
	if q.c == null:
		if now > q.scan_t: q.scan_t = now + randf_range(2.5, 7.0); q.scan = randf_range(-1.3, 1.3) if group == null or group.state != "calm" else randf_range(-0.6, 0.6); q.scan_p = randf_range(0.0, 0.06) if v.def.threat != "aa" else randf_range(0.1, 0.5)
		t.aim = v.global_basis * C.dir_from(t.rest_yaw + q.scan, q.scan_p); t.trigger = false; return
	var a := m.ammo(); var guide: String = a.get("guide", ""); var from := t.barrel_point(m); var p := q.point if q.point != Vector3.INF else q.c.guess() + Vector3(0, 1, 0); if q.vis and is_instance_valid(q.c.o): p = q.c.o.global_position + q.rel
	var dist := from.distance_to(p); var dir: Vector3; var bore: Vector3 = t._muzzle_for(m)[1]
	if guide == "wire": dir = (p - t.sight_pos()).normalized(); bore = t.sight_dir()
	elif guide != "": dir = (p - from).normalized(); t.lock_target = q.c.o if q.vis else null
	else:
		dir = Ballistics.lead_fast(m.ammo_id(), m.velocity(), from, p, q.c.vel if q.vis else Vector3.ZERO, v.linear_velocity); var b := Basis.looking_at(dir, Vector3.UP if absf(dir.y) < 0.98 else Vector3.RIGHT); dir = (dir + b.x * q.err.x + b.y * q.err.y).normalized()
	t.aim = dir; var off := bore.angle_to(dir); var size := 0.5 if q.c.kind == "man" else 1.4; var tol := clampf(size / maxf(dist, 1.0), 0.0014 if a.cal > 90.0 else 0.003, 0.05); if guide != "": tol = 0.03
	q.on = q.on + dt if off < tol * 3.0 else maxf(0.0, q.on - dt); if q.on > 0.0: q.err = q.err.lerp(q.goal, 1.0 - exp(-2.4 * dt))            # the sight settles on the target
	var supp: bool = not q.vis and now - q.vis_t < 7.0 and a.cal < 60.0 and guide == "" and q.c.kind != "armor" and m.fill() > 0.25; var free := (q.vis and q.line_ok or supp) and now > q.rest and (q.on > lerpf(0.8, 0.25, who.skill) or q.burst > 0) and (group == null or not group.hold_fire or now - hurt_t < 10.0)
	if guide == "wire":
		if now < q.guide_until: t.trigger = false; return
		t.trigger = free and off < 0.012 and m.can_fire() and (v.linear_velocity.length() < 2.0 or v.kind == "heli")
		if m.count != q.n0: q.n0 = m.count; q.guide_until = now + dist / 170.0 + 1.0; q.rest = q.guide_until + 1.0; q.shots += 1; t.trigger = false; if group: group.tally("missiles")
		return
	if m.def.has("lock"):
		t.trigger = free and t.locked() and off < 0.20 and not t.trigger; if m.count != q.n0: q.n0 = m.count; q.rest = now + 3.5; q.shots += 1; t.trigger = false; if group: group.tally("missiles")
		return
	if m.def.get("single", false):
		var steady: bool = t.def.get("stab", false) or v.linear_velocity.length() < 0.8 and v.angular_velocity.length() < 0.15; var fine := tol * clampf(0.3 + (q.on - 1.5) * 0.12, 0.3, 1.0); t.trigger = free and off < fine and (q.err - q.goal).length() < fine and m.can_fire() and steady   # patient at first, less so later
		if m.count != q.n0: q.n0 = m.count; q.shots += 1; q.rest = now + 0.6; _spread(q, who, 0.5); if group: group.tally("shells")
		return
	if q.burst <= 0:
		t.trigger = false; if not free or off > tol: return
		q.burst = randi_range(3, 7) if a.cal >= 20.0 and m.def.rpm < 500 else randi_range(8, 22); q.n0 = m.count; _spread(q, who, 1.0); q.err = q.goal
	if m.count - q.n0 >= q.burst or not (q.vis or supp) or m.ready() <= 0: q.burst = 0; t.trigger = false; q.rest = now + randf_range(0.4, 1.3) * (1.0 + clampf(dist / 900.0, 0.0, 1.2)); q.shots += 1; return
	t.trigger = off < tol * 4.0 and (q.line_ok or not q.vis)

func _spread(q: Gun, who: Soldier, k: float) -> void:
	var fine: bool = q.t.def.optic.get("rf", false); var sg := lerpf(0.0020, 0.0005, who.skill) if fine else lerpf(0.0062, 0.0020, who.skill); sg *= (0.32 + 1.5 * exp(-q.shots * 0.55)) * k * (1.0 + minf(q.c.vel.length() if q.c else 0.0, 25.0) * 0.05) * (1.0 + who.suppression * 1.2) * (1.0 if q.t.def.get("stab", false) else 1.0 + v.linear_velocity.length() * 0.18)
	if q.c and q.c.kind == "man" and q.t.mount().def.get("single", false): sg *= 3.5             # shells are for armour; against men the first ones only frighten
	q.goal = q.goal * 0.35 + Vector2(C.gauss(), C.gauss()) * sg

# ================================================================ orders to the driver or pilot
func go(p: Vector3, k := 1.0, place := 0) -> void:
	speed_k = k; convoy = place; if pilot: pilot.go(p); return
	if dest != Vector3.INF and dest.distance_to(p) < 9.0 and mode in ["go", "there"]: return
	dest = p; mode = "go"; _set_path(plan_route(w, v.global_position, p)); tries = 0

func _set_path(p: PackedVector2Array) -> void:
	path = p; seg = 0; _cum = PackedFloat32Array([0.0]); for i in path.size() - 1: _cum.append(_cum[-1] + path[i].distance_to(path[i + 1]))
	total = _cum[-1]; way = 0.0

func arrived() -> bool: return pilot.arrived() if pilot else mode == "there" or dest == Vector3.INF or C.flat(v.global_position - dest).length() < 12.0 + convoy * 13.0
func stop() -> void:
	if pilot: pilot.hold()
	elif mode != "stop": mode = "stop"; path = PackedVector2Array(); dest = Vector3.INF

func idle() -> void:
	if pilot: pilot.rest()
	elif mode not in ["stop", "idle"] and arrived(): mode = "idle"; dest = Vector3.INF; path = PackedVector2Array()

## Trundle along behind men on foot.
func follow(p: Vector3) -> void:
	if pilot: pilot.go(p); return
	var l := C.flat(p - v.global_position).length(); if l < 26.0: stop(); return
	if mode != "go" or dest.distance_to(p) > 16.0: speed_k = clampf(l / 120.0, 0.18, 0.7); mode = "go"; dest = p; _set_path(PackedVector2Array([Vector2(v.global_position.x, v.global_position.z), Vector2(p.x, p.z)]) if l < 90.0 else plan_route(w, v.global_position, p))

## Roads where they help, open country for the rest.
static func plan_route(world: World, a: Vector3, b: Vector3) -> PackedVector2Array:
	var a2 := Vector2(a.x, a.z); var b2 := Vector2(b.x, b.z); var out := PackedVector2Array([a2]); var direct := a2.distance_to(b2)
	if direct > 90.0:
		var ra := world.roads.nearest(a, 600.0); var rb := world.roads.nearest(b, 600.0)
		if not ra.is_empty() and not rb.is_empty() and float(ra.d) + float(rb.d) < direct * 0.85:
			var r := world.roads.route(a, b); if r.size() >= 2 and RoadGraph.length(r) < direct * 3.2 + 500.0:
				if float(ra.d) > 60.0: for q in world.nav.long_route(a, Vector3(r[0].x, 0, r[0].y), true): out.append(Vector2(q.x, q.z))
				for q in r: if out[-1].distance_to(q) > 0.8: out.append(q)
				if float(rb.d) > 60.0: for q in world.nav.long_route(Vector3(r[-1].x, 0, r[-1].y), b, true): if out[-1].distance_to(Vector2(q.x, q.z)) > 0.8: out.append(Vector2(q.x, q.z))
				if out[-1].distance_to(b2) > 2.0: out.append(b2)
				return out
		for q in world.nav.long_route(a, b, true): if out[-1].distance_to(Vector2(q.x, q.z)) > 0.8: out.append(Vector2(q.x, q.z))
	if out[-1].distance_to(b2) > 0.5 or out.size() < 2: out.append(b2)
	return out

# ================================================================ fighting with the vehicle
func fight(foe: Dictionary) -> void:
	if pilot: pilot.fight(foe); return
	if group == null or not driver_ai() or not v.can_move() or Game.time < pos_t: return
	var dist := C.flat(v.global_position - (foe.p as Vector3)).length(); var th: String = v.def.threat; var range_: float = {"mbt": 950.0, "ifv": 720.0, "apc": 480.0, "light": 340.0, "aa": 600.0}.get(th, 500.0); face = foe.p; var sees_ := false; for q in guns: if q.vis and q.c and q.c.age() < 4.0: sees_ = true
	pos_t = Game.time + 2.0
	if (v.hull < 0.45 or Game.time - hurt_t < 2.5 and th in ["light", "apc"] and v.hull < 0.8) and Game.time > fleeing:                       # that hurt: smoke and backwards
		fleeing = Game.time + 25.0; v.pop_smoke(); back_until = Game.time + 6.0; back_steer = 0.0; mode = "stop"; pos_t = Game.time + 7.0; group.tally("reversed"); return
	if sees_ and dist < range_ * 1.25:
		if mode == "go" and (dest == Vector3.INF or C.flat(v.global_position - dest).length() < 25.0 or th in ["mbt", "ifv"]): stop(); jockey_t = Game.time + randf_range(12.0, 22.0)
		if Game.time > jockey_t and jockey_t > 0.0 and Game.time - hurt_t < 12.0: jockey_t = Game.time + 20.0; var p := _firing_spot(foe.p, minf(dist, range_)); if p != Vector3.INF: go(p, 0.8); pos_t = Game.time + 6.0
		return
	if mode == "go" and dest != Vector3.INF and not arrived(): return
	var men := group.on_foot(); if men >= 2 and v.global_position.distance_to(group.center) > 90.0: go(w.ground(group.center - (foe.dir as Vector3) * 22.0), 0.8); pos_t = Game.time + 5.0; return
	var p := _firing_spot(foe.p, clampf(dist * 0.85, 60.0, range_)); if p != Vector3.INF: go(p, 0.75); pos_t = Game.time + 5.0; group.tally("repositions")

## Somewhere the gun can see over and the hull cannot be seen, at a sensible distance.
func _firing_spot(tp: Vector3, want: float) -> Vector3:
	var best := Vector3.INF; var bs := -INF; var here := v.global_position; var eye := tp + Vector3(0, 1.6, 0); var hgt := v.box.end.y
	for i in 22:
		var a := randf() * TAU; var q := here + Vector3(cos(a), 0, sin(a)) * randf_range(12.0, 150.0); if i < 6: q = here.lerp(tp, clampf(1.0 - want / maxf(1.0, here.distance_to(tp)), 0.0, 0.8)) + Vector3(cos(a), 0, sin(a)) * 40.0
		q = w.ground(q); var id := w.nav.coarse_id(q); if w.nav.wheels.is_point_solid(id) or w.data.slope_deg(q.x, q.z) > 17.0 or w.structs.building_at(q) >= 0 or w.data.forest(q.x, q.z) > 0.5: continue
		if Cover.blocked(w, q + Vector3(0, hgt, 0), eye) or not w.sees(q + Vector3(0, hgt, 0), eye, [v.get_rid()]): continue
		var sc := -absf(q.distance_to(tp) - want) / 160.0 - q.distance_to(here) / 170.0 + (1.1 if Cover.blocked(w, eye, q + Vector3(0, hgt * 0.45, 0)) else 0.0) + randf() * 0.2; if sc > bs: bs = sc; best = q
	return best

# ================================================================ the wheel
## Look for things in the way: other vehicles, friends on foot, walls and trunks.
func _ahead() -> void:
	slow = 99.0; avoid = 0.0; var dr: DriveGround = v.drive; var sp := absf(dr.speed); var x := v.global_transform; var f := -x.basis.z; var rt := x.basis.x; var reach := 7.0 + sp * 1.7; var nose := v.half.z
	if Game.time < back_until or mode != "go": return
	for o: Vehicle in w.vehicles_near(v.global_position + f * reach * 0.5, reach * 0.6 + 6.0):
		if o == v or o.kind == "static" and o.mass < 400.0 and v.mass > 9000.0: continue
		var r := o.global_position - v.global_position; var al := r.dot(f); var la := r.dot(rt); if al < 0.5 or absf(la) > v.half.x + o.half.x + 0.7: continue
		var gap := al - nose - o.half.z; var os := o.linear_velocity.dot(f); if os < -1.5: avoid = 0.55; slow = minf(slow, maxf(5.0, gap * 0.4)); continue      # oncoming: keep right
		slow = minf(slow, maxf(0.0, os) + maxf(0.0, gap - (5.0 if os < 1.0 else 8.0)) * 0.55); if os < 0.6 and gap < 16.0: avoid = -signf(la) * 0.7 if absf(la) > 0.3 else 0.7; slow = maxf(slow, 2.6)
	for s in w.soldiers_near(v.global_position + f * (nose + 4.0 + sp * 0.5), 4.0 + sp * 0.6):
		if s.dead or s.vehicle or C.hostile(s.side, group.side) and s.side != C.Side.CIV: continue
		var r := s.global_position - v.global_position; var al := r.dot(f) - nose; var la := r.dot(rt); if al < -0.3 or absf(la) > v.half.x + 0.75: continue
		slow = minf(slow, maxf(0.0, al - 2.0) * 0.6); if al < 7.0 and Game.time > v.horn_until + 1.2 and randf() < 0.1: v.honk(randf_range(0.2, 1.1))
		if s.brain is AIBrain and al < 9.0: var b := s.brain as AIBrain; b.side_dir = rt * (1.0 if la >= 0.0 else -1.0); b.side_until = Game.time + 0.8
	var mask := C.L_WORLD | (C.L_TREE if v.mass < 9000.0 else 0); var hits := [99.0, 99.0, 99.0]
	for i in 3:
		var a := x * Vector3((i - 1) * v.half.x * 0.95, 0.95, -nose * 0.9); var h := w.ray(a, a + f * reach + Vector3(0, 0.25, 0), mask, [v.get_rid()]); if h.is_empty() or (h.normal as Vector3).y > 0.55: continue
		hits[i] = a.distance_to(h.position)
	var near: float = minf(hits[0], minf(hits[1], hits[2])); if near < 90.0: slow = minf(slow, maxf(1.6, (near - 1.0) * 0.75)); avoid = 0.8 if hits[0] < hits[2] else -0.8
	if near < 2.0 and sp < 1.0: back_until = Game.time + 1.8; back_steer = -signf(avoid)

func _drive(dt: float) -> void:
	var dr: DriveGround = v.drive; if not driver_ai(): return
	var now := Game.time; var sp := dr.speed
	if now < back_until and v.can_move(): v.unpark(); if not v.engine_on: v.set_engine(true)
	if now < back_until: dr.throttle = -0.85; dr.steer = back_steer; dr.brake = 0.0; dr.handbrake = false; return
	if mode != "go" or path.size() < 2:
		dr.throttle = 0.0; dr.brake = 1.0 if absf(sp) > 0.2 else 0.3; dr.handbrake = absf(sp) < 1.0; dr.steer = 0.0; idle_t += dt; if idle_t > 25.0 and v.engine_on and group and group.state == "calm": v.set_engine(false)
		if mode == "stop" and face != Vector3.INF and dr.tracked and group and group.state == "combat" and v.engine_on: var af := angle_difference(C.yaw_of(-v.global_basis.z), C.yaw_of(face - v.global_position)); if absf(af) > 0.35: dr.brake = 0.0; dr.handbrake = false; dr.steer = clampf(-af * 1.5, -0.8, 0.8)       # thick side forward
		return
	idle_t = 0.0; if not v.engine_on: v.set_engine(true)
	v.unpark(); var here := Vector2(v.global_position.x, v.global_position.z)
	for i in 4:                                                     # progress along the line
		if seg >= path.size() - 2: break
		var a := path[seg]; var b := path[seg + 1]; var ab := b - a; if (here - a).dot(ab) >= ab.length_squared() - 0.5 or here.distance_to(b) < 3.0: seg += 1
		else: break
	var pa := path[seg]; var pb := path[seg + 1]; var ln := maxf(0.01, pa.distance_to(pb)); var on := clampf((here - pa).dot(pb - pa) / ln, 0.0, ln); way = _cum[seg] + on; var left := total - way - convoy * 13.0
	if left < 5.0 or C.flat(v.global_position - dest).length() < 7.0 + convoy * 12.0: mode = "there"; path = PackedVector2Array(); return
	var look := clampf(absf(sp) * (0.85 if not dr.tracked else 0.6) + 4.5, 6.0, 24.0); var tp := _at(way + look); var dirp := (tp - _at(way + look - 2.0)).normalized(); var road: bool = w.data.road_dist(here.x, here.y) < 4.5; if road: tp += Vector2(-dirp.y, dirp.x) * 1.3                  # keep right
	var ang := angle_difference(C.yaw_of(-v.global_basis.z), C.yaw_of(Vector3(tp.x - here.x, 0, tp.y - here.y))); var st := clampf(-ang * (1.7 if not dr.tracked else 2.3) + avoid * clampf(1.2 - absf(sp) / 25.0, 0.3, 1.0), -1.0, 1.0)
	# how fast is wise
	var vm: float = v.def.vmax; var want := vm * (0.82 if road else 0.42) * speed_k; if not road: want = minf(want, 11.0 if not dr.tracked else 12.5)
	if v.group is AIGroup and v.group.state != "calm": want *= 1.1
	var d0 := (_at(way + 3.0) - _at(way)).angle()
	for dd: float in [9.0, 18.0, 32.0, 52.0, 78.0]:
		if way + dd > total: break
		var bend := absf(angle_difference(d0, (_at(way + dd + 3.0) - _at(way + dd)).angle())); if bend < 0.10: continue
		var vc := maxf(3.6, sqrt((3.4 if road else 2.4) * dd / bend)); want = minf(want, sqrt(vc * vc + 2.0 * 2.6 * maxf(0.0, dd - 9.0)))
	want = minf(want, sqrt(2.0 * 2.0 * maxf(left - 2.0, 0.5))); want = minf(want, slow); if absf(ang) > 0.6: want = minf(want, 4.2)
	var pitch_ := asin(clampf(-v.global_basis.z.y, -1.0, 1.0)); if pitch_ < -0.12: want = minf(want, 11.0)
	if absf(ang) > 1.9 and absf(sp) < 4.0:
		if dr.tracked: dr.steer = -signf(ang); dr.throttle = 0.0; dr.brake = 0.0; dr.handbrake = false; return
		back_until = now + 2.3; back_steer = signf(ang); return
	var e := want - sp; dr.steer = st; dr.handbrake = false; dr.throttle = clampf(e * 0.45 + 0.10, 0.0, 1.0) if e > -0.4 else 0.0; dr.brake = clampf(-e * 0.30, 0.0, 1.0) if e < -1.0 else 0.0
	if dr.throttle > 0.25 and absf(sp) < 0.55: stuck_t += dt
	else: stuck_t = maxf(0.0, stuck_t - dt * 1.5)
	if stuck_t > 2.6:
		stuck_t = 0.0; tries += 1; back_until = now + 1.6 + randf() * 1.2; back_steer = signf(ang) if absf(ang) > 0.3 else (1.0 if randf() < 0.5 else -1.0)
		if tries % 3 == 2 and dest != Vector3.INF: _set_path(plan_route(w, v.global_position, dest))
		if tries >= 5 and w.listener_dist(v.global_position) > 140.0: tries = 2; var q := _at(way + 9.0); var g := w.ground(Vector3(q.x, 0, q.y)); v.global_transform = Transform3D(v.global_basis, g + Vector3(0, 0.6, 0)); v.linear_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation()

func _at(s: float) -> Vector2:
	s = clampf(s, 0.0, total); var i := seg; while i < path.size() - 2 and _cum[i + 1] < s: i += 1
	while i > 0 and _cum[i] > s: i -= 1
	return path[i].lerp(path[i + 1], clampf((s - _cum[i]) / maxf(0.01, _cum[i + 1] - _cum[i]), 0.0, 1.0))
