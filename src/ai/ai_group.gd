class_name AIGroup
extends RefCounted
## A handful of blobs with a common purpose: formation, orders, shared sightings and a battle plan that is made anew as things change.

const NAMES: Array[String] = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliett", "Kilo", "Lima", "Mike", "November", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango", "Uniform", "Victor"]
static var _count := 0

var d: AIDirector; var w: World; var id := 0; var callsign := ""; var side := -1; var faction := ""; var leader: Soldier; var members: Array[Soldier] = []; var vehicles: Array[Vehicle] = []; var start_n := 0
var hold_fire := false; var led_by_human := false; var state := "calm"; var state_t := 0.0; var next := 0.0; var asleep := false; var tallies := {}; var pinned := false      # pinned: never put to sleep
# ---- what we know
var contacts := {}; var fresh: Array[Contact] = []; var foes: Array[Node3D] = []; var foes_t := 0.0; var last_contact := -999.0; var foe := {}
# ---- where we are going
var orders: Array = []; var oi := 0; var order_t := 0.0; var route := PackedVector3Array(); var ri := 0; var route_to := Vector3.INF; var pace := "walk"; var formation := "wedge"; var spread := 1.0; var head := 0.0; var center := Vector3.ZERO; var trail := PackedVector3Array(); var home := Vector3.INF; var probe := {}
# ---- how we fight
var plan := {"k": ""}; var plan_until := 0.0; var plan_id := 0; var taken := {}; var next_nade := 0.0; var morale := 1.0; var call_t := 0.0; var guns_t := 0.0; var smoke_t := 0.0; var human := {"k": "follow"}; var solo := {}; var ride := {}
var passengers: AIGroup; var vs := 0.0; var vpath := PackedVector2Array(); var vlen := 0.0; var moved_asleep := false

func _init(dir: AIDirector) -> void:
	d = dir; w = dir.world; _count += 1; id = _count; callsign = "%s %d" % [NAMES[id % NAMES.size()], 1 + (id / NAMES.size()) % 9]

func note(t: String) -> void: d.note(callsign + " " + t)
func tally(k: String) -> void: tallies[k] = int(tallies.get(k, 0)) + 1

func add(s: Soldier) -> void:
	if s in members: return
	members.append(s); s.group = self; start_n = maxi(start_n, members.size())
	if side < 0: side = s.side; faction = s.faction; head = s.look_yaw; center = s.global_position; home = center
	if leader == null or s.role in ["leader", "officer"] and leader.role not in ["leader", "officer"] and not leader.is_human: leader = s
	if s.is_human: led_by_human = leader == s
	elif s.brain is AIBrain: (s.brain as AIBrain).g = self
	else: var b := AIBrain.new(s, self, d); s.brain = b; d.brains.append(b)
	_index()

func remove(s: Soldier) -> void:
	members.erase(s); solo.erase(s); if s.group == self: s.group = null
	if leader == s: _elect()

func adopt(v: Vehicle) -> void:
	if v not in vehicles: vehicles.append(v)
	v.group = self; d.crew_of(v)

func alive() -> bool: return not members.is_empty()
func squad() -> Array[AIBrain]:
	var o: Array[AIBrain] = []
	for m in members: if m.able() and m.vehicle == null and m.brain is AIBrain: o.append(m.brain)
	return o
func on_foot() -> int:
	var n := 0; for m in members: if m.able() and m.vehicle == null: n += 1
	return n
func has_radio() -> bool:
	for m in members: if m.able() and (m.role in ["leader", "radio", "officer"] or m.vehicle != null and m.vehicle.kind != "static" or m.inv.has("item_radio")): return true
	return false
func leader_speed() -> float:
	if leader == null: return 0.0
	return leader.anim_velocity.length() if leader.vehicle == null else (leader.vehicle as Vehicle).linear_velocity.length()

# ================================================================ clock
func tick() -> void:
	_roll_call()
	if members.is_empty(): next = Game.time + 4.0; return
	if asleep: _virtual(); next = Game.time + 1.0; return
	if Game.time > foes_t: foes_t = Game.time + randf_range(1.0, 1.4); _find_foes()
	_sort_contacts(); _mood(); _heading()
	var air := _wings()
	if led_by_human: _with_human()
	elif air: _air(air)
	elif state == "combat" and not order().has("now"): _battle()
	else: _orders()                                                  # "now": told by somebody who does not care what is flying about
	_first_aid(); _radio(); next = Game.time + (0.45 if state == "combat" else 0.8) * randf_range(0.9, 1.15)

func _roll_call() -> void:
	var p := Vector3.ZERO; var n := 0; var vp := Vector3.ZERO; var vn := 0
	for i in range(members.size() - 1, -1, -1):
		var m := members[i]; if not is_instance_valid(m) or m.dead: members.remove_at(i); solo.erase(m); continue
		if not m.able() and members.size() > 1: continue
		if m.vehicle == null: p += m.global_position; n += 1; continue
		vp += m.global_position; vn += 1
		if not asleep and m.vehicle is Vehicle: d.crew_of(m.vehicle)
	if n > 0: center = p / n
	elif vn > 0: center = vp / vn
	if not is_instance_valid(leader) or leader.dead or leader not in members or not leader.able() and not leader.is_human: _elect()
	for i in range(vehicles.size() - 1, -1, -1): if not is_instance_valid(vehicles[i]) or vehicles[i].wrecked: vehicles.remove_at(i)

func _elect() -> void:
	var best: Soldier = null; var bs := -1
	for m in members:
		if not is_instance_valid(m) or m.dead: continue
		var k := (10 if m.is_human else 0) + (5 if m.role in ["leader", "officer"] else 0) + (3 if m.able() else 0) + (1 if m.vehicle == null else 0); if k > bs: bs = k; best = m
	leader = best; led_by_human = leader != null and leader.is_human; if best and not led_by_human: plan_until = 0.0; route_to = Vector3.INF
	_index()

func _index() -> void:
	var i := 1
	for m in members:
		if m.brain is AIBrain: (m.brain as AIBrain).idx = 0 if m == leader else i
		if m != leader: i += 1

func _heading() -> void:
	if leader == null: return
	var v := leader.anim_velocity if leader.vehicle == null else C.flat((leader.vehicle as Vehicle).linear_velocity); if v.length() > 0.7: head = lerp_angle(head, C.yaw_of(v), 0.55)
	if trail.is_empty() or trail[-1].distance_to(leader.global_position) > 1.8: trail.append(leader.global_position); if trail.size() > 40: trail = trail.slice(12)

# ================================================================ sightings
func _find_foes() -> void:
	foes.clear(); if leader and leader.captive: return                          # prisoners do not start fights
	var r := 760.0 if vehicles.is_empty() else 1500.0; var r2 := r * r
	for o in w.soldiers:
		if o.dead or o.unconscious or o.surrendered or o.captive or o.asleep or o.vehicle or not C.hostile(side, o.side) or not o.is_inside_tree() or Game.hidden(o): continue
		if o.global_position.distance_squared_to(center) < r2: foes.append(o)
	for v: Vehicle in w.vehicles:
		if not is_instance_valid(v) or v.wrecked or v.asleep or v.crew_count() == 0 or not C.hostile(side, v.side_now()) or Game.hidden(v): continue
		if v.global_position.distance_to(center) < (3200.0 if v.def.threat == "air" else 1900.0): foes.append(v)

## One of the enemies around, or null when it has been removed from the world since the last look.
func foe_at(i: int) -> Node3D:
	var o: Variant = foes[i]; return o if is_instance_valid(o) else null

func contact(o: Node3D) -> Contact:
	var k := o.get_instance_id(); if not contacts.has(k): contacts[k] = Contact.new(o)
	return contacts[k]

func _sort_contacts() -> void:
	fresh.clear()
	for k: int in contacts.keys():
		var c: Contact = contacts[k]; if c.gone() or c.known() and c.age() > 150.0: contacts.erase(k); continue
		if not c.known():
			c.aware = maxf(0.0, c.aware - 0.05); if c.aware <= 0.0 and Game.time - c.checked > 12.0: contacts.erase(k)
			continue
		if c.age() > 45.0: continue
		c.aimed = 0; fresh.append(c); c.err = minf(30.0, c.err + 0.012 * c.age()); if c.age() < 18.0: last_contact = maxf(last_contact, c.t)
	for m in members: if m.brain is AIBrain and (m.brain as AIBrain).tgt: (m.brain as AIBrain).tgt.aimed += 1

func spotted(c: Contact, who: Soldier) -> void:
	last_contact = Game.time; if Game.time - c.told > 20.0 and c.first >= Game.time - 0.1: who.say("contact", 0.8)
	if state == "calm": note("spotted %s at %.0f m" % [(c.o as Soldier).display_name if c.o is Soldier else (c.o as Vehicle).def.name, center.distance_to(c.pos)])
	if center.distance_to(c.pos) < _engage_range(c.kind): alarm()
	elif state == "calm": _set_state("alert")

func _engage_range(kind: String) -> float:
	var r := 360.0; if not vehicles.is_empty() and on_foot() < members.size(): r = 1600.0
	for m in members: if m.role in ["mg", "autorifle", "marksman", "sniper"]: r = maxf(r, 560.0)
	return r if kind != "air" else maxf(r, 900.0)

func hear(p: Vector3, by: Soldier, dist: float, r: float) -> void:
	if asleep: return
	var k := clampf(dist / 260.0, 0.05, 1.0)
	if by and by.is_inside_tree() and C.hostile(side, by.side) and not by.dead and not by.captive and not Game.hidden(by):
		var o: Node3D = by.vehicle if by.vehicle else by; var c := contact(o)
		if not c.known() or c.age() > 6.0:
			var q := p + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * dist * 0.22; c.pos = q; c.err = dist * 0.2; c.heard = true; c.vel = Vector3.ZERO; c.checked = Game.time; c.aware = minf(0.95, maxf(c.aware, 0.45 if dist > 150.0 else 0.8)) if not c.known() else c.aware; if c.known(): c.t = maxf(c.t, Game.time - 7.0)
			if dist < 70.0 and r > 200.0: c.aware = 1.0; c.t = Game.time - 1.5; c.first = Game.time; last_contact = Game.time
	if state == "calm" and dist < r * (0.9 if randf() < 1.0 - k * 0.5 else 0.5): _set_state("alert"); if by == null or by.side != side: _investigate(p + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * dist * 0.15, dist)
	for m in members: if m.brain is AIBrain and m.vehicle == null and state != "combat": var b := m.brain as AIBrain; b.face = p; b.glance_until = Game.time + randf_range(1.5, 4.0)
	if state != "calm" and dist < 120.0 and r > 300.0 and by and by.side != side: alarm()

func informed(o: Node3D, p: Vector3, _from: AIGroup) -> void:
	if o is Soldier and (o as Soldier).captive or Game.hidden(o): return
	var c := contact(o); if c.known() and c.age() < 9.0: return
	c.pos = p; c.vel = Vector3.ZERO; c.aware = maxf(c.aware, 1.0); c.t = Game.time - 9.0; c.err = 20.0; c.told = Game.time; c.checked = Game.time; if c.first < 0.0: c.first = Game.time
	var dist := center.distance_to(p); if state == "calm" and dist < 900.0: _set_state("alert"); if dist < 420.0: _investigate(p, dist)

## Go and have a look, unless the job says stay put.
func _investigate(p: Vector3, dist: float) -> void:
	var o := order(); var sit: bool = o.get("k", "") in ["garrison", "defend", "man", "stay"]; if sit or led_by_human or dist > float(o.get("leash", 420.0)): return
	probe = {"p": w.ground(p), "t": Game.time, "at": 0.0}; route_to = Vector3.INF

func alarm() -> void:
	last_contact = maxf(last_contact, Game.time - 12.0)
	if state != "combat": _set_state("combat"); plan_until = 0.0; next = minf(next, Game.time + 0.1)

func _set_state(n: String) -> void:
	if n == state: return
	state = n; state_t = Game.time; note("is now " + n)
	if n == "combat": probe = {}; for m in members: m.lowered = false; if m.brain is AIBrain: (m.brain as AIBrain).next = minf((m.brain as AIBrain).next, Game.time + randf_range(0.05, 0.4))

func _mood() -> void:
	var near := INF; for c in fresh: if c.age() < 18.0: near = minf(near, center.distance_to(c.pos) - (0.0 if c.kind != "air" else 200.0))
	match state:
		"combat":
			if Game.time - last_contact > 24.0:
				_set_state("alert"); plan = {"k": ""}; taken.clear(); for b in squad(): b.set_job({"k": "slot"})
				if foe.has("p") and not order().get("k", "") in ["garrison", "defend", "man", "stay"]: probe = {"p": foe.p, "t": Game.time, "at": 0.0}; route_to = Vector3.INF
		"alert":
			if near < _engage_range("man"): alarm()
			elif Game.time - state_t > 75.0 and Game.time - last_contact > 60.0 and probe.is_empty(): _set_state("calm")
		"calm": if near < _engage_range("man"): alarm()
	morale = minf(1.0, morale + 0.004)

func on_hurt(s: Soldier, by: Soldier, amount: float) -> void:
	morale = maxf(0.0, morale - amount * 0.12); if asleep: wake()
	if by == null or not C.hostile(side, by.side) or not by.is_inside_tree(): return
	var o: Node3D = by.vehicle if by.vehicle else by; var c := contact(o); var dist := s.global_position.distance_to(o.global_position)
	if not c.known() or c.age() > 3.0: c.pos = o.global_position + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * dist * 0.10; c.err = dist * 0.08; c.t = Game.time - 0.5; c.aware = 1.0; if c.first < 0.0: c.first = Game.time
	last_contact = Game.time; if by.captive: by.captive = false
	alarm()

func under_fire(s: Soldier, by: Soldier, from: Vector3) -> void:
	if by == null or not is_instance_valid(by) or not C.hostile(side, by.side) or not by.is_inside_tree(): return
	var c := contact(by.vehicle if by.vehicle else by); var dist := s.global_position.distance_to(from); if by.captive: by.captive = false
	if not c.known() or c.age() > 5.0: c.pos = from + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * dist * 0.14; c.vel = Vector3.ZERO; c.err = dist * 0.11; c.t = Game.time - 1.0; c.aware = 1.0; if c.first < 0.0: c.first = Game.time
	last_contact = Game.time; alarm()

func on_death(s: Soldier, by: Soldier) -> void:
	morale = maxf(0.0, morale - 0.9 / maxf(3.0, start_n)); if by: on_hurt(s, by, 0.0)
	if plan.k != "" and plan_until - Game.time > 4.0: plan_until = Game.time + randf_range(1.0, 4.0)
	else: alarm()

func fired(_b: AIBrain) -> void: pass
func replan(t: float) -> void: plan_until = minf(plan_until, Game.time + t)
func free_fire() -> bool: return not hold_fire
func may_fire(b: AIBrain) -> bool:
	if hold_fire: return Game.time - b.s.last_hurt < 8.0
	return b.vis or int(Game.time / 3.2 + b.idx) % 2 == 0 or b.s.role in ["mg", "autorifle"]             # guns take turns when they only keep heads down

func crowd_at(p: Vector3, r: float) -> int:
	var n := 0; for c in fresh: if c.age() < 20.0 and c.pos.distance_to(p) < r: n += 1
	return n

# ================================================================ formation
func slot_pos(i: int) -> Vector3:
	if leader == null: return center
	var l := leader.global_position; var row := float((i + 1) / 2); var sd := -1.0 if i % 2 == 1 else 1.0; var off := Vector3.ZERO; var k := spread
	if formation in ["file", "column"] and trail.size() > 4 and leader_speed() > 0.3 or w.structs.building_at(l) >= 0:
		var back := (2.6 if formation == "file" else 1.9) * i * k; var j := trail.size() - 1; var q := l; while j >= 0 and back > 0.0: var st := q.distance_to(trail[j]); q = q.lerp(trail[j], minf(1.0, back / maxf(st, 0.01))) if st > back else trail[j]; back -= st; j -= 1
		if formation == "column": q += Vector3(sd * 1.5, 0, 0).rotated(Vector3.UP, head)
		return q
	match formation:
		"file": off = Vector3(0, 0, i * 2.6 * k)
		"column": off = Vector3(sd * 1.5 * k, 0, i * 1.9 * k + 1.0)
		"line": off = Vector3(sd * row * 5.0 * k, 0, 0.8 * row)
		_: off = Vector3(sd * row * 4.0 * k, 0, row * 3.6 * k)
	var p := l + off.rotated(Vector3.UP, head); p.y = w.height_at(p.x, p.z); if w.structs.building_at(p) >= 0 or w.water_depth(p) > 0.9: return trail[maxi(0, trail.size() - 1 - i)] if trail.size() else l
	return p

func straggling() -> bool:
	var far := 0; for b in squad(): if b.s != leader and b.job.k == "slot" and b.s.global_position.distance_to(leader.global_position) > 24.0 + members.size() * 4.0: far += 1
	return far > 0

func _choose_formation() -> void:
	var p := leader.global_position; if w.data.road_dist(p.x, p.z) < 5.0 and state == "calm": formation = "column"
	elif w.data.forest(p.x, p.z) > 0.55 and state == "calm" or w.structs.building_at(p) >= 0: formation = "file"
	else: formation = "wedge" if probe.is_empty() else "line"

# ================================================================ orders
func order() -> Dictionary: return orders[oi] if oi < orders.size() else {}
func give(o: Dictionary, clear := true) -> void:
	if clear: orders.clear(); oi = 0; order_t = 0.0; route_to = Vector3.INF; probe = {}; ride = {}
	orders.append(o); vpath = PackedVector2Array()
	for b in squad(): if clear and state != "combat": b.set_job({"k": "slot"})

func next_order() -> void:
	oi += 1; order_t = 0.0; route_to = Vector3.INF; ride = {}; vpath = PackedVector2Array(); if oi >= orders.size() and orders.size() and orders[-1].get("loop", false): oi = 0

func _orders() -> void:
	if not probe.is_empty(): _probe(); return
	var o := order(); if order_t == 0.0: order_t = Game.time
	match String(o.get("k", "")):
		"move", "attack", "hunt":
			if o.k == "hunt" and o.has("o") and is_instance_valid(o.o): var c: Contact = contacts.get((o.o as Node).get_instance_id()); if c and c.known() and c.pos.distance_to(o.p) > 40.0: o["p"] = c.pos
			if _travel(o.p, o.get("pace", "run" if o.k != "move" else "walk"), o.get("r", 14.0)):
				if o.k == "move" or o.has("done"): next_order()
				elif not o.has("t"): o["t"] = Game.time; probe = {"p": o.p, "t": Game.time, "at": 0.0, "r": o.get("r", 40.0)}
				else: next_order()
		"patrol":
			var pts: Array = o.pts; var i: int = o.get("i", 0) % pts.size()
			if o.get("rest", 0.0) > Game.time: _stand_by(true); return
			if _travel(pts[i], o.get("pace", "walk"), o.get("near", 8.0)): o["i"] = i + 1; o["rest"] = Game.time + randf_range(4.0, float(o.get("pause", 14.0))); route_to = Vector3.INF
		"guard", "defend", "stay": _guard(o)
		"garrison": _garrison(o)
		"leave": if _get_out(): next_order()
		"follow": if o.get("g") is AIGroup and (o.g as AIGroup).alive(): var f := o.g as AIGroup; _travel(f.center + Vector3(0, 0, 22.0).rotated(Vector3.UP, f.head), "run", 12.0)
		_: _stand_by(false)

func _stand_by(short: bool) -> void:
	for b in squad():
		if b.s == leader:
			if b.job.k in ["lead", "slot"]: b.set_job({"k": "post", "p": b.s.global_position, "yaw": b.s.look_yaw})
		elif b.job.k not in ["slot", "care", "mount", "post", "loot"]: b.set_job({"k": "slot"})
	if not short and not vehicles.is_empty(): for v in vehicles: d.crew_of(v).idle()

## Guard posts are given or made up once: a few stand and watch, the rest wander about.
func _guard(o: Dictionary) -> void:
	var men := squad(); var p: Vector3 = o.get("p", home); var r: float = o.get("r", 18.0); var posts: Array = o.get("posts", [])
	for i in men.size():
		var b := men[i]; if b.job.get("gid", 0) == id and b.job.k == "post" or b.job.k in ["care", "mount", "loot"]: continue
		if i < posts.size(): var q: Dictionary = posts[i]; b.set_job({"k": "post", "gid": id, "p": q.p, "yaw": q.get("yaw", 0.0), "stance": q.get("stance", 0)}); continue
		var a := TAU * i / maxf(1.0, men.size()) + float(id); var q := p + Vector3(cos(a), 0, sin(a)) * r * randf_range(0.35, 0.9); q = _open_ground(q, p); var walk: bool = i % 2 == 1 and o.k != "stay"
		b.set_job({"k": "post", "gid": id, "p": q, "yaw": C.yaw_of(q - p), "stroll": r * 0.6 if walk else 0.0, "stance": 0})
	for v in vehicles: d.crew_of(v).idle()

func _open_ground(q: Vector3, fallback: Vector3) -> Vector3:
	for i in 8:
		var k := q if i == 0 else q + Vector3(randf_range(-7, 7), 0, randf_range(-7, 7)); k = w.ground(k); if w.structs.building_at(k) < 0 and w.water_depth(k) < 0.2 and w.data.normal(k.x, k.z).y > 0.75: return k
	return w.ground(fallback)

## Man windows and rooms of the buildings around a point.
func _garrison(o: Dictionary) -> void:
	if not o.has("spots"):
		var sp := []; for bid in w.structs.near(o.p, o.get("r", 30.0)):
			for m in w.structs.marks(bid, "win"): sp.append({"p": m.origin, "yaw": C.yaw_of(-m.basis.z), "w": 1})
			for m in w.structs.marks(bid, "pos"): sp.append({"p": m.origin, "yaw": C.yaw_of(-m.basis.z), "w": 0})
		sp.shuffle(); sp.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return a.w > b.w); o["spots"] = sp
	var spots: Array = o.spots; if spots.is_empty(): _guard(o); return
	var men := squad(); var used := []; for b in men: if b.job.get("gid", 0) == id and b.job.has("spot"): used.append(b.job.spot)
	for b in men:
		if b.job.get("gid", 0) == id and b.job.k == "post" or b.job.k in ["care", "mount", "loot"]: continue
		var pick := -1; for j in spots.size(): if j not in used: pick = j; break
		if pick < 0: b.set_job({"k": "post", "gid": id, "p": _open_ground(o.p, o.p), "yaw": randf() * TAU, "stroll": 10.0}); continue
		used.append(pick); var q: Dictionary = spots[pick]; b.set_job({"k": "post", "gid": id, "spot": pick, "p": q.p, "yaw": q.yaw})

## Search the place where they were last seen: advance in line, poke around, give up after a while.
func _probe() -> void:
	var p: Vector3 = probe.p; pace = "run" if center.distance_to(p) > 90.0 else "sneak"
	if probe.at == 0.0:
		if Game.time - probe.t > 200.0: probe = {}; route_to = Vector3.INF; return
		if not _travel(p, pace, 14.0): return
		probe.at = Game.time; var men := squad(); var spots: Array[Vector3] = []; for bid in w.structs.near(p, probe.get("r", 30.0)): for m in w.structs.marks(bid, "pos"): spots.append(m.origin)
		spots.shuffle(); for i in men.size(): var a := TAU * i / men.size() + randf(); var q: Vector3 = spots[i] if i < spots.size() and i < 5 else _open_ground(p + Vector3(cos(a), 0, sin(a)) * randf_range(10.0, 26.0), p); men[i].set_job({"k": "go", "pts": [q], "gait": "run", "then": {"k": "post", "p": q, "yaw": C.yaw_of(q - p + Vector3(0.1, 0, 0))}})
	elif Game.time - probe.at > 22.0: probe = {}; route_to = Vector3.INF; for b in squad(): b.set_job({"k": "slot"})

## Move the whole group. Returns true once it has arrived.
var near_ := 2.0                       # how close the leader walks to the end of the way
func _travel(p: Vector3, how: String, r: float) -> bool:
	pace = how; near_ = clampf(r * 0.7, 0.7, 2.0); var dist := C.flat(center - p).length(); if _riding(p, dist): return C.flat(center - p).length() < maxf(r, 28.0) and ride.get("off", false)
	if leader == null or leader.vehicle: return dist < maxf(r, 28.0)
	if C.flat(leader.global_position - p).length() < maxf(r, 1.2): route_to = Vector3.INF; return true
	if route_to == Vector3.INF or route_to.distance_to(p) > 12.0:
		route_to = p; ri = 0; route = w.nav.long_route(leader.global_position, p) if dist > 130.0 else PackedVector3Array([p])
		if dist > 260.0 and state == "calm" and w.data.road_dist(leader.global_position.x, leader.global_position.z) < 90.0 and w.data.road_dist(p.x, p.z) < 90.0:
			var rr := w.roads.route(leader.global_position, p); if rr.size() > 2 and RoadGraph.length(rr) < dist * 1.7: route = PackedVector3Array(); var s0 := 0.0; var tot := RoadGraph.length(rr); while s0 < tot: var q: Vector2 = RoadGraph.at(rr, s0)[0]; route.append(Vector3(q.x, w.height_at(q.x, q.y), q.y)); s0 += 28.0
			route.append(p)
	_choose_formation()
	for b in squad():
		if b.s == leader: b.set_job({"k": "lead"})
		elif b.job.k not in ["care", "loot"]: b.set_job({"k": "slot"})
	if not vehicles.is_empty(): for v in vehicles: if v.crew_count() > 0: d.crew_of(v).follow(center)
	return false

# ================================================================ wheels
## Use our own transport for longer trips. True while the trip is by vehicle.
func _riding(p: Vector3, dist: float) -> bool:
	if vehicles.is_empty(): return false
	var men := squad(); var seats := 0; var usable: Array[Vehicle] = []; var aboard := 0
	for v in vehicles: if v.can_move() and v.kind != "static": usable.append(v); seats += v.free_seats().size()
	for m in members: if m.vehicle and m.vehicle in usable: aboard += 1
	if usable.is_empty(): return false
	if ride.get("off", false) and ride.get("p", Vector3.INF).distance_to(p) < 60.0: return aboard > 0 and men.is_empty()
	if dist < 170.0 and not men.is_empty() and aboard == 0: return false
	if not men.is_empty() and seats >= 1 and Game.time - float(ride.get("t0", Game.time)) < 40.0 and dist > 170.0:
		if not ride.has("t0"): ride = {"t0": Game.time, "p": p}
		_seat(usable, men); for v in usable: d.crew_of(v).stop()
		return true
	if ride.is_empty() or not ride.has("p") or (ride.p as Vector3).distance_to(p) > 30.0: ride = {"t0": Game.time, "p": p}
	var there := true; var cargo := false; for m in members: if m.vehicle and m.vehicle.def.seats[m.seat_idx].role == "cargo": cargo = true
	for i in usable.size(): var cr := d.crew_of(usable[i]); if cr.driver_ai() or usable[i].driver() != null: cr.go(p, order().get("speed", 1.0), i); there = there and cr.arrived()
	if there:
		if cargo and (order().get("k", "") != "move" or order().get("unload", false)): _unload(usable, false)
		else: ride["off"] = true
		return true
	return true

## Hand out seats: a driver first, then guns, then the rest.
func _seat(vs_: Array[Vehicle], men: Array[AIBrain]) -> void:
	var res := {}; for b in men: if b.job.k == "mount" and is_instance_valid(b.job.v): res[[b.job.v, b.job.seat]] = true
	for b in men:
		if b.job.k in ["mount", "care"]: continue
		var best: Array = []; var bs := INF
		for v in vs_: for i in v.free_seats():
			if res.has([v, i]) or v.wrecked: continue
			var role: String = v.def.seats[i].role; var sc := v.global_position.distance_to(b.s.global_position) * 0.05 + {"driver": 0.0, "gunner": 10.0, "commander": 26.0, "copilot": 28.0, "cargo": 20.0}.get(role, 30.0) as float; if sc < bs: bs = sc; best = [v, i]
		if best.is_empty(): return
		res[best] = true; b.set_job({"k": "mount", "v": best[0], "seat": best[1]})

func _unload(vs_: Array[Vehicle], everybody: bool) -> void:
	for v in vs_:
		if v.linear_velocity.length() > 2.5 or v.altitude() > 2.5: d.crew_of(v).stop(); continue
		for i in v.occupants.size(): var o: Soldier = v.occupants[i]; if o and o.able() and not o.is_human and (v.def.seats[i].role == "cargo" or everybody): o.leave_vehicle(); if o.brain is AIBrain: (o.brain as AIBrain).set_job({"k": "slot"})

## Stop, everybody out, and leave the thing where it is. True when that is done.
func _get_out() -> bool:
	var all_out := true
	for v: Variant in vehicles.duplicate():
		if not is_instance_valid(v) or v.wrecked: vehicles.erase(v); continue
		if v.linear_velocity.length() > 2.5 or v.altitude() > 2.5: d.crew_of(v).stop(); all_out = false; continue
		_unload([v] as Array[Vehicle], true); vehicles.erase(v)
	return all_out

# ================================================================ wings
var cargo_run := false                                       # men in the back: the drop comes before any shooting
## The aircraft this group flies, if it is an aircrew.
func _wings() -> AICrew:
	for v in vehicles: if v.kind in ["heli", "plane"] and v.driver() and v.driver().group == self: var cr := d.crew_of(v); if cr.driver_ai(): return cr
	return null

## insert {p, then}: land near p, let everybody out. cas {p, t}: hang around and shoot. rtb {p}: home. move / patrol as on foot.
func _air(cr: AICrew) -> void:
	var o := order(); var pl := cr.pilot; var v := cr.v; if order_t == 0.0: order_t = Game.time
	var f := _focus() if v.kind == "heli" else _bomb_focus(); if not f.is_empty(): foe = f
	cargo_run = false; for i in v.occupants.size(): if v.occupants[i] and v.def.seats[i].role == "cargo" and v.occupants[i].able(): cargo_run = true
	if state == "combat" and not foe.is_empty() and not (cargo_run and o.get("k", "") == "insert") and o.get("k", "") not in ["rtb", "pickup"] and (pl.up() or not o.is_empty()): pl.fight(foe); if pl.mode in ["run", "break", "stand", "orbit", "line", "away"]: return
	match String(o.get("k", "")):
		"insert":
			pl.go(o.p, true)
			if pl.arrived() and v.linear_velocity.length() < 1.5:
				var out := 0; for i in v.occupants.size(): var m: Soldier = v.occupants[i]; if m and not m.is_human and v.def.seats[i].role == "cargo" and m.able(): m.leave_vehicle(); out += 1; if m.brain is AIBrain: (m.brain as AIBrain).set_job({"k": "slot"})
				if out > 0: tally("inserted"); note("drops %d men" % out); o["t"] = Game.time
				elif not cargo_run and Game.time - float(o.get("t", 0.0)) > 3.0: next_order()
		"move", "attack", "hunt": pl.go(o.p, o.get("land", false)); if pl.arrived(): next_order()
		"pickup": pl.agl = o.get("agl", pl.agl); pl.go(o.p, true); if o.get("go", false): next_order()                          # land and wait, engine running, until told to leave
		"cas":
			if Game.time > guns_t and center.distance_to(o.p) < 3500.0: guns_t = Game.time + 3.0; if d.intel(self, o.p, 700.0) > 0 and state != "combat": alarm()
			pl.go(o.p, false); if pl.arrived() and not o.has("t0"): o["t0"] = Game.time
			if o.has("t0") and Game.time - float(o.t0) > float(o.get("t", 240.0)) or not pl.armed(): next_order()
		"patrol": var pts: Array = o.pts; var i: int = o.get("i", 0) % pts.size(); pl.go(pts[i], false); if pl.arrived(): o["i"] = i + 1; pl.been = false
		"rtb":
			var p: Vector3 = o.get("p", pl.home); pl.go(p, true); if pl.arrived(): next_order(); tally("home")
		"hold": pl.hold()                                                                                                    # stay up here
		_: if pl.up(): pl.rest()

# ================================================================ battle
func _power() -> float:
	var n := 0.0; for m in members: if m.able(): n += 1.0 + (0.6 if m.role in ["mg", "autorifle"] else 0.0) + (0.4 if m.inv.launcher else 0.0)
	for v in vehicles: if v.crew_count() > 0: n += {"mbt": 9.0, "ifv": 7.0, "apc": 5.0, "light": 3.0, "aa": 5.0, "air": 8.0}.get(v.def.threat, 0.5)
	return n * lerpf(0.5, 1.0, morale)

func _tubes(what: String) -> Array[AIBrain]:
	var o: Array[AIBrain] = []
	for b in squad(): var la := b.s.inv.launcher; if la and b.ammo_left(la) > 0: var lk: String = la.def.get("lock", ""); if (lk == "air") == (what == "air"): o.append(b)
	return o

func _focus() -> Dictionary:
	var a: Contact = null; var bs := 0.0
	for c in fresh: var k := c.threat() / (center.distance_to(c.pos) + 40.0) / (1.0 + c.age() * 0.08); if k > bs: bs = k; a = c
	if a == null: return {}
	var p := Vector3.ZERO; var n := 0; var pw := 0.0; var ar := 0; var ai := 0; var mt := 0
	for c in fresh:
		if c.kind == "armor" and center.distance_to(c.pos) < 900.0: ar += 1
		if c.kind == "air" and center.distance_to(c.pos) < 1500.0: ai += 1
		if c.kind == "man": mt += 1
		if c.pos.distance_to(a.pos) < 55.0: p += c.guess(); n += 1; pw += c.threat()
	p /= n; return {"p": p, "n": n, "power": pw, "armor": ar, "air": ai, "men": mt, "c": a, "dist": C.flat(p - center).length(), "dir": C.flat(p - center).normalized()}

## What an aeroplane goes for: vehicles and guns first, men only when they stand together.
func _bomb_focus() -> Dictionary:
	var a: Contact = null; var bs := 0.0
	for c in fresh:
		var k := c.threat() * (3.0 if c.kind != "man" else 0.6) / (1.0 + c.age() * 0.03); if c.kind == "man": for e in fresh: if e != c and e.pos.distance_to(c.pos) < 15.0: k += 0.3
		if c == foe.get("c"): k *= 1.5
		if k > bs: bs = k; a = c
	return {} if a == null else {"p": a.guess(), "n": 1, "power": a.threat(), "armor": 0, "air": 1 if a.kind == "air" else 0, "men": 0, "c": a, "dist": C.flat(a.pos - center).length(), "dir": C.flat(a.pos - center).normalized()}

func _battle() -> void:
	var f := _focus(); if not f.is_empty(): foe = f
	if foe.is_empty(): return
	_vehicles_fight(); if Game.time > guns_t: guns_t = Game.time + 3.5; _man_guns(); _call_for_fire()
	if Game.time < plan_until: _run_plan(); return
	_make_plan()

func _make_plan() -> void:
	var men := squad(); var n := men.size(); if n == 0: plan_until = Game.time + 3.0; return
	var f := foe; var dist: float = f.dist; var ratio := _power() / maxf(1.0, f.power); var o := order(); var sit: bool = o.get("k", "") in ["guard", "garrison", "defend", "man", "stay"]; var k := "hold"
	if f.armor > 0: k = "hide" if _tubes("ground").is_empty() else "stalk"
	elif f.air > 0 and f.men == 0: k = "hide" if _tubes("air").is_empty() else "hold"
	elif morale < 0.28 or n <= 2 and ratio < 0.45 and dist < 260.0: k = "fallback"
	elif o.get("k", "") == "garrison": k = "man"
	elif sit: k = "hold" if dist > 75.0 or ratio < 1.5 else "bound"
	elif dist < 30.0: k = "bound"
	elif n >= 4 and dist < 340.0 and ratio > 0.7: k = "flank" if plan.k != "flank" or randf() < 0.6 else "bound"
	elif dist < 340.0 and ratio > 1.0: k = "bound"
	elif dist >= 340.0 and o.get("k", "") in ["attack", "hunt"]: k = "close"
	_start(k, men)

func _start(k: String, men: Array[AIBrain]) -> void:
	plan_id += 1; var f := foe; var dir: Vector3 = f.dir; var dist: float = f.dist; var now := Game.time; men.sort_custom(func(a: AIBrain, b: AIBrain) -> bool: return int(AIBrain.BASE_ROLES.get(a.s.role, 0)) > int(AIBrain.BASE_ROLES.get(b.s.role, 0))); men = men.filter(func(b: AIBrain) -> bool: return b.job.k not in ["care", "mount"])
	if men.is_empty(): plan_until = now + 2.0; return
	match k:
		"flank":
			var nm := clampi(int(men.size() * 0.46), 2, 5); var r := _flank_route(dist); if r.is_empty(): _start("bound", men); return
			var base := men.slice(0, men.size() - nm); var mv := men.slice(men.size() - nm); var fwd := clampf(dist - 170.0, 0.0, 35.0)
			for b: AIBrain in base: b.set_job({"k": "cover", "id": plan_id, "p": center + dir * fwd, "r": 26.0, "supp": true})
			var side_v := dir.cross(Vector3.UP); for i in mv.size():
				var pts := []; for q: Vector3 in r.pts: pts.append(w.ground(q + side_v * (i - mv.size() * 0.5) * 2.6 + dir * float(i % 2) * 2.0))
				(mv[i] as AIBrain).set_job({"k": "go", "id": plan_id, "pts": pts, "gait": "sprint", "then": {"k": "cover", "id": plan_id, "p": r.pts[-1], "r": 17.0}})
			plan = {"k": k, "stage": 0, "base": base, "move": mv, "end": r.pts[-1], "t": now}; plan_until = now + 80.0; tally("flanks"); note("flanks %s, %.0f m out" % [r.side, dist]); men[0].s.say("move", 0.8)
			if r.open > 0.55 and now > smoke_t: _smoke(center + dir * minf(24.0, dist * 0.4) + side_v * (12.0 if r.side == "right" else -12.0))
		"bound":
			var a := []; var b2 := []; for i in men.size(): (a if i % 2 == 0 else b2).append(men[i])
			plan = {"k": k, "teams": [a, b2], "leap": 0, "t": now, "leap_t": 0.0, "c0": dist}; plan_until = now + 55.0; tally("bounds"); note("bounds forward, %.0f m" % dist); _leap()
		"close":
			var q := center + dir * minf(120.0, dist - 220.0); q = _concealed(q, f.p, 45.0); for i in men.size(): men[i].set_job({"k": "go", "id": plan_id, "pts": [w.ground(q + Vector3(randf_range(-9, 9), 0, randf_range(-9, 9)))], "gait": "sprint" if i % 3 else "run", "then": {"k": "cover", "id": plan_id, "p": q, "r": 26.0, "supp": true}})
			plan = {"k": k, "t": now}; plan_until = now + 26.0; tally("closes")
		"stalk":
			var at := _tubes("ground"); for b in men: b.set_job({"k": "cover", "id": plan_id, "p": b.s.global_position, "r": 34.0, "low": b not in at})
			var q := _concealed(center + dir * clampf(dist - 180.0, 0.0, 60.0) + dir.cross(Vector3.UP) * (30.0 if randf() < 0.5 else -30.0), f.p, 40.0); for b in at: b.set_job({"k": "cover", "id": plan_id, "p": q, "r": 36.0})
			plan = {"k": k, "t": now}; plan_until = now + 24.0; tally("stalks"); note("hunts the " + (String((f.c.o as Vehicle).def.name) if f.c.o is Vehicle else "armour"))
		"hide":
			var q := _concealed(center - dir * 45.0, f.p, 60.0); for b in men: b.set_job({"k": "go", "id": plan_id, "pts": [w.ground(q + Vector3(randf_range(-8, 8), 0, randf_range(-8, 8)))], "gait": "sprint", "rush": true, "then": {"k": "cover", "id": plan_id, "p": q, "r": 28.0, "low": true}})
			plan = {"k": k, "t": now}; plan_until = now + 24.0; tally("hides"); if now > smoke_t and dist < 350.0: _smoke(center + dir * 16.0)
		"fallback":
			var away := -dir; if home != Vector3.INF and center.distance_to(home) > 150.0: away = (away + C.flat(home - center).normalized()).normalized()
			var q := _concealed(center + away * 110.0, f.p, 60.0); for b in men: b.set_job({"k": "go", "id": plan_id, "pts": [w.ground(q + Vector3(randf_range(-8, 8), 0, randf_range(-8, 8)))], "gait": "sprint", "rush": true, "then": {"k": "cover", "id": plan_id, "p": q, "r": 26.0}})
			plan = {"k": k, "t": now}; plan_until = now + 35.0; tally("retreats"); note("falls back"); morale = minf(1.0, morale + 0.25); if now > smoke_t: _smoke(center + dir * 14.0)
		"man":
			for b in men: if b.job.get("gid", 0) != id: b.set_job({"k": "cover", "id": plan_id, "p": b.s.global_position, "r": 15.0, "supp": true})
			plan = {"k": k, "t": now}; plan_until = now + 14.0
		_:
			var o := order(); var leash: float = float(o.get("r", 20.0)) * 1.6 if o.has("p") and o.k != "move" else 26.0
			for b in men:
				var q := b.s.global_position; if o.has("p") and o.k in ["guard", "defend", "stay"] and q.distance_to(o.p) > leash + 20.0: q = o.p
				b.set_job({"k": "cover", "id": plan_id, "p": q, "r": 24.0, "supp": b.s.role in ["mg", "autorifle"] or randf() < 0.3})
			plan = {"k": "hold", "t": now}; plan_until = now + randf_range(14.0, 24.0); tally("holds")

func _run_plan() -> void:
	var now := Game.time; var dir: Vector3 = foe.dir
	match String(plan.k):
		"flank":
			var mv: Array = plan.move.filter(func(b: AIBrain) -> bool: return is_instance_valid(b.s) and b.s.able()); var base: Array = plan.base.filter(func(b: AIBrain) -> bool: return is_instance_valid(b.s) and b.s.able())
			if mv.is_empty(): plan_until = now; return
			var there := 0; for b: AIBrain in mv: if b.job.k == "cover" or b.arrived(plan.end, 16.0): there += 1
			if plan.stage == 0 and (there * 2 >= mv.size() or now - float(plan.t) > 60.0): plan.stage = 1; plan["ts"] = now; tally("flank_set"); note("flankers in place"); for b: AIBrain in mv: b.job["supp"] = true
			elif plan.stage == 1 and now - float(plan.ts) > 6.0:
				plan.stage = 2; plan["ts"] = now; for b: AIBrain in base: b.set_job({"k": "cover", "id": plan_id + 1000, "p": b.s.global_position + dir * minf(26.0, maxf(0.0, float(foe.dist) - 26.0)), "r": 18.0, "supp": true})
			elif plan.stage == 2 and now - float(plan.ts) > 9.0:
				plan.stage = 3; _assault(mv); plan_until = now + 22.0
		"bound":
			if float(foe.dist) < 34.0 and not plan.has("in"): plan["in"] = true; _assault(plan.teams[0]); plan_until = now + 16.0
			elif not plan.has("in") and now - float(plan.leap_t) > 7.5: _leap()

## Half the men dash to the next cover while the other half shoots.
func _leap() -> void:
	plan.leap = int(plan.leap) + 1; plan.leap_t = Game.time; var go_: Array = plan.teams[int(plan.leap) % 2]; var stay: Array = plan.teams[(int(plan.leap) + 1) % 2]; var dir: Vector3 = foe.dir; plan_id += 1
	for b: AIBrain in stay:
		if not is_instance_valid(b.s) or not b.s.able() or b.job.k in ["care", "mount"]: continue
		if b.job.k == "cover": b.job["supp"] = true
		else: b.set_job({"k": "cover", "id": plan_id, "p": b.s.global_position, "r": 14.0, "supp": true})
	for b: AIBrain in go_: if is_instance_valid(b.s) and b.s.able() and b.job.k not in ["care", "mount"]: b.cover = {}; b.cover_t = -99.0; b.set_job({"k": "cover", "id": plan_id, "p": b.s.global_position + dir * minf(24.0, maxf(4.0, float(foe.dist) - 20.0)), "r": 15.0})
	if go_.size(): (go_[0] as AIBrain).s.say("move", 0.5)

## Clear them out: walk through the place where they were last seen, shooting.
func _assault(men: Array) -> void:
	tally("assaults"); var p: Vector3 = foe.p; var dir: Vector3 = foe.dir; var sv := dir.cross(Vector3.UP); plan_id += 1
	for i in men.size(): var b: AIBrain = men[i]; if is_instance_valid(b.s) and b.s.able() and b.s.vehicle == null: var o := sv * (i - men.size() * 0.5) * 4.0; b.set_job({"k": "go", "id": plan_id, "pts": [w.ground(p + o - dir * 9.0), w.ground(p + o + dir * 7.0)], "gait": "run", "then": {"k": "cover", "id": plan_id, "p": p, "r": 16.0}})

func _smoke(p: Vector3) -> void:
	for b in squad(): if b.s.global_position.distance_to(p) < 34.0 and b.throw_smoke(w.ground(p)): smoke_t = Game.time + 40.0; note("pops smoke"); return
	smoke_t = Game.time + 10.0

## Way around their side. Prefers folds in the ground, woods and buildings. {pts, side, open} or {}.
func _flank_route(dist: float) -> Dictionary:
	var dir: Vector3 = foe.dir; var fp: Vector3 = foe.p; var eye := fp + Vector3(0, 1.4, 0); var best := {}; var bs := INF
	for sd: float in [-1.0, 1.0]: for wide: float in [0.55, 0.85]:
		var sv := dir.cross(Vector3.UP) * sd; var r := clampf(dist * wide, 32.0, 120.0); var p1 := center + sv * r * 0.8 + dir * dist * 0.30; var p2 := fp + sv * r * 0.75 - dir * 12.0; if r * 0.75 < 26.0: p2 = fp + sv * 26.0 - dir * 14.0
		p1 = _concealed(p1, fp, 16.0); var pts := [w.ground(p1), w.ground(p2)]; var open := 0.0; var cost := 0.0; var bad := false; var a := center; var cnt := 0
		for q: Vector3 in pts:
			var n := maxi(1, int(a.distance_to(q) / 14.0)); for i in n:
				var m := a.lerp(q, (i + 0.5) / n); m.y = w.height_at(m.x, m.z); cnt += 1; if w.water_depth(m) > 0.9 or m.y < 0.0 or w.data.slope_deg(m.x, m.z) > 46.0: bad = true
				var hid := Cover.blocked(w, eye, m + Vector3(0, 1.3, 0)) or w.data.forest(m.x, m.z) > 0.45 or i % 2 == 0 and not w.sees(eye, m + Vector3(0, 1.2, 0)); cost += 1.0 if hid else 2.6; open += 0.0 if hid else 1.0
			a = q
		if bad or d.friends_near(p2, side, 20.0) > 2: continue
		if cost < bs: bs = cost; best = {"pts": pts, "side": "right" if sd > 0.0 else "left", "open": open / maxf(1.0, cnt)}
	return best

## A spot near `p` that `from` cannot look into, if there is one.
func _concealed(p: Vector3, from: Vector3, r: float) -> Vector3:
	var eye := from + Vector3(0, 1.5, 0); var best := p; var bs := -INF
	for i in 13:
		var a := TAU * i / 12.0; var q := p if i == 12 else p + Vector3(cos(a), 0, sin(a)) * r * (0.5 if i % 2 else 1.0); q = w.ground(q); if w.water_depth(q) > 0.5 or w.structs.building_at(q) >= 0 or w.data.slope_deg(q.x, q.z) > 42.0: continue
		var sc := -q.distance_to(p) / r * 0.6 + w.data.forest(q.x, q.z) * 0.8 + (1.2 if not w.sees(eye, q + Vector3(0, 1.0, 0)) or Cover.blocked(w, eye, q + Vector3(0, 1.2, 0)) else 0.0) + (0.4 if w.structs.near(q, 7.0).size() > 0 else 0.0); if sc > bs: bs = sc; best = q
	return w.ground(best)

# ---------------------------------------------------------------- weapons standing around
func _man_guns() -> void:
	var men := squad(); if men.size() < 2 or foe.is_empty(): return
	for v: Vehicle in w.vehicles_near(center, 75.0):
		if v.wrecked or v.locked or v.burning >= 0.0 or v.turrets.is_empty() or v.def.threat == "arty" or v.id in ["static_searchlight", "static_mortar", "static_howitzer"] or v.disabled_by_player: continue
		if v.kind not in ["static", "wheeled", "tracked"] or v.crew_count() > 0 and v.group != self and v.side_now() != side: continue
		var gi := -1; for i in v.def.seats.size(): if v.def.seats[i].turret == 0 and v.occupants[i] == null: gi = i
		if gi < 0 or v.why_not(men[0].s, gi) != "" or v.turrets[0].mount() == null or v.turrets[0].mount().total() <= 0 or v.global_position.distance_to(foe.p) < 25.0: continue
		var busy := false; for b in men: if b.job.k == "mount" and b.job.v == v: busy = true
		if busy: continue
		var best: AIBrain = null; var bd := 80.0; for b in men: if b.s.inv.launcher == null and b.s.role not in ["mg", "medic"] and b.job.k not in ["care", "mount"] and b.s != leader: var dd := b.s.global_position.distance_to(v.global_position); if dd < bd: bd = dd; best = b
		if best: best.set_job({"k": "mount", "v": v, "seat": gi}); note("mans the " + v.def.name); tally("manned"); return

func _call_for_fire() -> void:
	if not d.auto_arty or Game.time < call_t or not has_radio() or foe.is_empty() or float(foe.dist) < 140.0: return
	var c: Contact = foe.c; if c.kind == "air" or c.vel.length() > 2.0 or c.age() > 25.0 or d.friends_near(foe.p, side, 95.0) > 0: return
	call_t = Game.time + 25.0; if d.fire_mission(side, foe.p, 6, 55.0, callsign): call_t = Game.time + 110.0; tally("fire_missions"); note("calls for fire"); if leader and leader.is_inside_tree(): Sfx.at("radio", leader.global_position, -4.0)

func _vehicles_fight() -> void:
	if vehicles.is_empty(): return
	for v in vehicles:
		if v.kind == "static": continue
		var cr := d.crew_of(v); var soft: bool = v.def.threat == "soft" or v.def.threat == "light" and v.turrets.is_empty(); var cargo := false; for i in v.occupants.size(): if v.occupants[i] and v.def.seats[i].role == "cargo": cargo = true
		if v.def.threat == "air": cr.fight(foe); continue
		if float(foe.dist) < (420.0 if not soft else 500.0) and (cargo or soft) and foe.c.age() < 15.0:
			cr.stop(); if v.linear_velocity.length() < 2.5: if cargo or soft and v.crew_count() > 0: note("dismounts the " + v.def.name); tally("dismounts"); _unload([v] as Array[Vehicle], soft)
		else: cr.fight(foe)

# ================================================================ wounded and radio
func _first_aid() -> void:
	var men := squad(); if men.is_empty(): return
	for o in members:
		if o.dead or o.vehicle and not o.unconscious or not (o.unconscious or o.bleed_rate() > 0.012 and o.task.is_empty() and not o.inv.has("item_bandage")): continue
		var busy := false; for b in men: if b.job.k == "care" and b.job.o == o: busy = true
		if busy or o.vehicle: continue
		var best: AIBrain = null; var bs := INF
		for b in men:
			if b.s == o or b.job.k in ["care", "mount"] or b.vis and b.s.role != "medic" or b.s.needs_care() and b.s.bleed_rate() > 0.004: continue
			var dist := b.s.global_position.distance_to(o.global_position) * (0.3 if b.s.role == "medic" else 1.0) + (25.0 if state == "combat" and b.s.role != "medic" else 0.0); if dist < bs and dist < 70.0: bs = dist; best = b
		if best == null or state == "combat" and men.size() < 2: continue
		if state == "combat" and foe.has("p") and o.global_position.distance_to(foe.p) < 22.0: continue
		best.set_job({"k": "care", "o": o}); tally("rescues"); if state == "combat" and Game.time > smoke_t and randf() < 0.4 and foe.has("dir"): _smoke(o.global_position + (foe.dir as Vector3) * 7.0)
	for b in men:                                                                                # no gun: get one, whatever is going on
		var bare := b.s.inv.handgun == null; if b.s.captive or b.s.inv.primary or not bare and state == "combat" or b.job.k in ["loot", "care", "mount"] or Game.time < b.loot_t: continue
		b.loot_t = Game.time + (4.0 if bare else 9.0); var src := _gun_near(b, 45.0 if not bare else (70.0 if state != "combat" else 35.0), not bare); if src: b.set_job({"k": "loot", "o": src, "arm": true})
	if state != "combat" and Game.time - last_contact > 12.0: for b in men: if b.job.k in ["slot", "post"] and Game.time > b.loot_t and b.s.inv.primary and b.ammo_left(b.s.inv.primary) < b.s.inv.primary.mag_size() * 2: b.loot_t = Game.time + 20.0; var src := _ammo_near(b); if src: b.set_job({"k": "loot", "o": src}); break

## A weapon nobody holds any more: in a crate, on the ground or on somebody who will not miss it.
func _gun_near(b: AIBrain, r: float, long := false) -> Node3D:
	var best: Node3D = null; var bd := r; var p := b.s.global_position; var mine := []; for q in squad(): if q != b and q.job.k == "loot": mine.append(q.job.o)
	for c in w.crates:
		if not is_instance_valid(c) or not c is Node3D or c.get("cargo") == null or c in mine or b.gave_up(c): continue
		var dd := (c as Node3D).global_position.distance_to(p); if dd < bd and (c.cargo.stuff as Array).any(func(e: Dictionary) -> bool: return e.kind == "weapon" and (e.ref as Firearm).def.slot in (["primary"] if long else ["primary", "handgun"])): bd = dd; best = c
	for o in w.soldiers_near(p, bd):
		if o == b.s or not (o.dead or o.unconscious and C.hostile(o.side, side)) or o in mine or o.vehicle or b.gave_up(o): continue
		if o.inv.primary or o.inv.handgun and not long: var dd := o.global_position.distance_to(p); if dd < bd: bd = dd; best = o
	return best

func _ammo_near(b: AIBrain) -> Node3D:
	var f := b.s.inv.primary; var best: Node3D = null; var bd := 60.0
	for c in w.crates: if is_instance_valid(c) and c is Node3D and c.get("cargo") != null: var dd := (c as Node3D).global_position.distance_to(b.s.global_position); if dd < bd: for e: Dictionary in c.cargo.stuff: if e.id in f.def.mags: bd = dd; best = c; break
	for o in w.soldiers_near(b.s.global_position, minf(bd, 45.0)): if o.dead and o != b.s: for m: String in f.def.mags: if o.inv.has(m) or o.inv.primary and o.inv.primary.mag_id == m and o.inv.primary.rounds > 0: var dd := o.global_position.distance_to(b.s.global_position); if dd < bd: bd = dd; best = o
	return best

func _radio() -> void:
	if fresh.is_empty() or not has_radio(): return
	for c in fresh: if c.age() < 6.0 and Game.time - c.first > d.radio_delay and Game.time - c.told > 22.0: c.told = Game.time; d.report(self, c); if leader and leader.able() and leader.is_inside_tree(): Sfx.at("radio", leader.global_position, -6.0); break

# ================================================================ led by the player
func player_order(k: String, p := Vector3.INF) -> void:
	match k:
		"cease": hold_fire = not hold_fire
		"spread": spread = 2.0 if spread < 1.5 else 1.0
		"heal":
			for o in members:
				if o.dead or not o.needs_care(): continue
				var best: AIBrain = null; var bd := 80.0
				for b in squad(): var dd := b.s.global_position.distance_to(o.global_position) * (0.3 if b.s.role == "medic" else 1.0); if b.s != o and b.job.k != "care" and dd < bd: bd = dd; best = b
				if best: best.set_job({"k": "care", "o": o})
		"mount":
			var v: Vehicle = leader.vehicle if leader and leader.vehicle is Vehicle else null; var bd := 60.0
			if v == null: for o: Vehicle in w.vehicles_near(center, 60.0): if o.why_not(leader, 0) == "" and o.free_seats().size() >= 1 and o.kind != "static" and o.global_position.distance_to(center) < bd: bd = o.global_position.distance_to(center); v = o
			if v: order_board(v)
		"dismount": for m in members: if m.vehicle and not m.is_human and m.vehicle is Vehicle and (m.vehicle as Vehicle).altitude() < 3.0: m.leave_vehicle(); if m.brain is AIBrain: (m.brain as AIBrain).set_job({"k": "slot"})
		_:
			human = {"k": k, "p": p}; solo.clear(); plan = {"k": ""}; plan_until = 0.0; for b in squad(): b.set_job({"k": "slot"}); b.cover = {}
			if k == "hold": for b in squad(): solo[b.s] = {"k": "hold", "p": b.s.global_position}
			for m in members: if m.vehicle is Vehicle and not m.is_human and (m.vehicle as Vehicle).driver() == m and k in ["move", "attack"]: d.crew_of(m.vehicle).go(p, 1.0, 0)
	for b in squad(): if randf() < 0.5: b.s.say("yes"); break
	next = Game.time

func order_board(v: Vehicle) -> void:
	if v == null: return
	if v not in vehicles: vehicles.append(v)
	_seat([v] as Array[Vehicle], squad()); for b in squad(): if b.job.k == "mount": b.s.say("yes", 0.3)

func order_one(s: Soldier, k: String) -> void:
	if k == "hold": solo[s] = {"k": "hold", "p": s.global_position}
	else: solo.erase(s)
	if s.brain is AIBrain: (s.brain as AIBrain).set_job({"k": "slot"}); s.say("yes", 0.7)

func _with_human() -> void:
	var men := squad(); if leader == null: return
	var f := _focus(); if not f.is_empty(): foe = f
	if human.k == "attack" and human.p != Vector3.INF:                             # off on their own until told to follow again
		if state == "combat" and not foe.is_empty():
			if Game.time > guns_t: guns_t = Game.time + 3.5; _man_guns()
			if Game.time < plan_until: _run_plan()
			else: _make_plan()
			return
		for i in men.size(): if men[i].job.k not in ["care", "mount", "go"] and not men[i].arrived(human.p, 24.0): men[i].set_job({"k": "go", "pts": [w.ground((human.p as Vector3) + Vector3((i % 3 - 1) * 5.0, 0, (i / 3) * 4.0))], "gait": "run", "then": {"k": "cover", "p": human.p, "r": 24.0}})
		return
	formation = "wedge"; pace = "run"; var ls := leader_speed(); if leader.stance == Soldier.Stance.CROUCH and ls < 3.2 and state != "combat": pace = "sneak"
	for b in men:
		if b.job.k in ["care", "mount", "loot"] or b.job.k == "go" and Game.time - b.job_t < 25.0: continue
		if solo.has(b.s):
			var h: Dictionary = solo[b.s]
			if state == "combat": b.set_job({"k": "cover", "p": h.p, "r": 11.0, "supp": true})
			else: b.set_job({"k": "post", "p": h.p, "yaw": b.home_yaw, "stance": 1})
		elif human.k == "move" and human.p != Vector3.INF: b.set_job({"k": "go", "pts": [w.ground((human.p as Vector3) + Vector3((b.idx % 3 - 1) * 4.0, 0, (b.idx / 3) * 3.5))], "gait": "run"}); solo[b.s] = {"k": "hold", "p": w.ground((human.p as Vector3) + Vector3((b.idx % 3 - 1) * 4.0, 0, (b.idx / 3) * 3.5))}
		elif state == "combat" and ls < 1.2 and b.s.global_position.distance_to(leader.global_position) < 45.0: b.set_job({"k": "cover", "p": leader.global_position, "r": 17.0, "supp": b.s.role in ["mg", "autorifle"]})
		elif b.job.k != "cover" or ls > 2.0 or state != "combat": b.set_job({"k": "slot"})

# ================================================================ far away from everybody: the group exists only on paper
func sleep() -> void:
	if asleep: return
	asleep = true; moved_asleep = false; vpath = PackedVector2Array(); taken.clear()
	for m in members: _switch(m, false)
	for v in vehicles: if is_instance_valid(v): v.asleep = true; v.process_mode = Node.PROCESS_MODE_DISABLED; v.visible = false

func _switch(m: Soldier, on: bool) -> void:
	m.asleep = not on; if m.vehicle: return
	m.process_mode = Node.PROCESS_MODE_INHERIT if on else Node.PROCESS_MODE_DISABLED; m.visible = on; if m.brain is AIBrain: (m.brain as AIBrain).halt()

func wake() -> void:
	if not asleep: return
	asleep = false; next = Game.time + 0.1; foes_t = 0.0; vpath = PackedVector2Array(); route_to = Vector3.INF; var i := 0
	for v in vehicles:
		if not is_instance_valid(v): continue
		v.asleep = false; v.process_mode = Node.PROCESS_MODE_INHERIT; v.visible = true; var cr := d.crew_of(v)
		if moved_asleep and cr and cr.pilot == null: cr.mode = "idle"; cr.path = PackedVector2Array(); cr.seg = 0; cr.dest = Vector3.INF; cr.stuck_t = 0.0; cr.back_until = 0.0                 # the old route starts far behind us
		if moved_asleep: var q := w.ground(center + Vector3(0, 0, i * 12.0).rotated(Vector3.UP, head)); var n := w.data.normal(q.x, q.z, 2.0); var f := C.dir_from(head, 0); f = (f - n * f.dot(n)).normalized(); v.global_transform = Transform3D(Basis.looking_at(f, n), q + Vector3(0, 0.15, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation(); i += 1
		v.unpark()
	for m in members:
		_switch(m, true); if m.vehicle: continue
		if moved_asleep: var q := center if m == leader else slot_pos_asleep(members.find(m)); m.global_position = w.ground(_open_ground(q, center)); m.look_yaw = head; m.velocity = Vector3.ZERO; m.reset_physics_interpolation(); if m.brain is AIBrain: (m.brain as AIBrain).set_job({"k": "slot"})

## What the slowest vehicle of the group keeps up on a road, bends and all (m/s).
func _road_speed() -> float:
	var top := 40.0; for v in vehicles: if is_instance_valid(v): top = minf(top, float(v.def.get("vmax", 18.0)))
	return clampf(top * 0.62, 7.0, 19.0)

func slot_pos_asleep(i: int) -> Vector3: return center + Vector3((-1.4 if i % 2 else 1.4), 0, i * 1.8).rotated(Vector3.UP, head)

## Progress along the ordered route on paper.
func _virtual() -> void:
	var o := order(); var k: String = o.get("k", ""); var p := Vector3.INF
	if k in ["move", "attack", "hunt"]: p = o.p
	elif k == "patrol": p = o.pts[int(o.get("i", 0)) % (o.pts as Array).size()]
	if p == Vector3.INF or k == "patrol" and o.get("rest", 0.0) > Game.time: return
	var wheels := false; for v in vehicles: if v.can_move() and v.kind != "static": wheels = true
	if vpath.is_empty(): vpath = AICrew.plan_route(w, center, p) if wheels else PackedVector2Array([Vector2(center.x, center.z), Vector2(p.x, p.z)]); vs = 0.0; vlen = RoadGraph.length(vpath)
	vs += _road_speed() if wheels else (1.5 if o.get("pace", "walk") == "walk" else 3.0); moved_asleep = true
	var a := RoadGraph.at(vpath, minf(vs, vlen)); center = Vector3(a[0].x, w.height_at(a[0].x, a[0].y), a[0].y); head = C.yaw_of(Vector3(a[1].x, 0, a[1].y))
	for m in members: if m.vehicle == null: m.global_position = center
	for v in vehicles: v.global_position = center + Vector3(0, 0.3, 0)
	if vs >= vlen:
		vpath = PackedVector2Array()
		if k == "patrol": o["i"] = int(o.get("i", 0)) + 1; o["rest"] = Game.time + randf_range(5.0, 25.0)
		else: next_order()
