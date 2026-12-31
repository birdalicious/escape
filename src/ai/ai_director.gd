class_name AIDirector
extends Node
## Runs every group and brain inside a fixed time budget, passes on noises, radio reports and fire missions.

signal reported(g: AIGroup, c: Contact)                          # a group radioed in a contact
var world: World; var groups: Array[AIGroup] = []; var brains: Array[AIBrain] = []; var crews: Array[RefCounted] = []; var missions: Array[Dictionary] = []
var _bi := 0; var _gi := 0; var _noise := {}; var radio: Array[Dictionary] = []; var skill := 0.5; var stats := {"think_us": 0, "steer_us": 0, "group_us": 0, "crew_us": 0}; var frozen := false; var budget := 3200; var stealth := 1.0      # stealth: multiplies how fast humans are noticed
var log_: Array[String] = []; var verbose := false
var dark := 0.0; var cover_left := 3; var auto_arty := true; var radio_delay := 5.0; var _crew := {}; var _li := 0; var _lv := 0; var _slow_t := 0.0
var near_r := 210.0; var sleep_r := 1750.0; var keep := []                  # keep: extra points of interest where nobody sleeps (tests, other players)

func _ready() -> void:
	world = Game.world; process_physics_priority = -5; skill = [0.30, 0.48, 0.66, 0.85][clampi(Game.settings.difficulty, 0, 3)]; stealth = [0.5, 0.8, 1.05, 1.3][clampi(Game.settings.difficulty, 0, 3)]

func note(t: String) -> void:
	if verbose: print("   [%6.1f] %s" % [Game.time, t])
	log_.append(t); if log_.size() > 300: log_ = log_.slice(150)

# ================================================================ making groups
func make_group(members: Array, order := {}) -> AIGroup:
	var g := AIGroup.new(self); groups.append(g); for s: Soldier in members: g.add(s)
	if not order.is_empty(): g.orders = [order]
	return g

## A foot group from a template: "squad", "patrol", ... or a list of roles.
func spawn_group(faction: String, template: Variant, p: Vector3, yaw := 0.0, order := {}) -> AIGroup:
	var roles: Array = Loadouts.GROUPS[template] if template is String else template; var ms := []; var i := 0
	for r: String in roles:
		if not Loadouts.FACTIONS[faction].roles.has(r): r = Loadouts.FACTIONS[faction].roles.keys()[0]
		var off := Vector3((i % 2) * 2.2 - 1.1, 0, (i / 2) * 2.4).rotated(Vector3.UP, yaw); ms.append(world.spawn_soldier(faction, r, world.room(p + off), yaw)); i += 1
	return make_group(ms, order)

## A vehicle with crew (and optionally passengers). Everybody belongs to one group.
func spawn_crewed(vid: String, faction: String, p: Vector3, yaw := 0.0, order := {}, squad: Array = []) -> AIGroup:
	var v := world.spawn_vehicle(vid, p, yaw, Loadouts.FACTIONS[faction].palette); return crew_vehicle(v, faction, order, squad)

func crew_vehicle(v: Vehicle, faction: String, order := {}, squad: Array = []) -> AIGroup:
	var ms := []; var f: Dictionary = Loadouts.FACTIONS[faction]; var need: Array[int] = []; for i in v.def.seats.size(): if v.def.seats[i].role in ["driver", "gunner", "commander", "copilot"] and v.occupants[i] == null and (v.def.seats[i].role != "commander" or v.def.threat in ["mbt", "ifv"]): need.append(i)
	var role := "crew"; if v.kind == "heli": role = "pilot"
	elif v.kind == "plane": role = "jetpilot"
	elif v.kind == "static" or v.def.threat == "soft": role = "rifleman"
	if not f.roles.has(role): role = f.roles.keys()[0]
	for i in need: var s := world.spawn_soldier(faction, role, v.global_position + Vector3(0, 0.2, 0), 0.0); v.board(s, i); ms.append(s)
	for r: String in squad:
		var free := -1; for i in v.def.seats.size(): if v.def.seats[i].role == "cargo" and v.occupants[i] == null: free = i; break
		if free < 0: break
		var s := world.spawn_soldier(faction, r if f.roles.has(r) else f.roles.keys()[0], v.global_position + Vector3(0, 0.2, 0), 0.0); v.board(s, free); ms.append(s)
	if v.kind in ["heli", "plane"] and not squad.is_empty():                                # aircrew and passengers are two groups
		var fly := ms.filter(func(s: Soldier) -> bool: return v.def.seats[s.seat_idx].role != "cargo"); var back := ms.filter(func(s: Soldier) -> bool: return v.def.seats[s.seat_idx].role == "cargo")
		var pg := make_group(back, order.get("then", {})); pg.pinned = true; var ag := make_group(fly, order); ag.adopt(v); ag.passengers = pg; return ag
	var g := make_group(ms, order); g.adopt(v); return g

## Every vehicle with somebody of ours in it has exactly one crew mind.
func crew_of(v: Vehicle) -> AICrew:
	var k := v.get_instance_id(); var c: AICrew = _crew.get(k)
	if c == null: c = AICrew.new(v, self); _crew[k] = c
	if c not in crews: crews.append(c)
	return c

func recruit(o: Soldier, by: Soldier) -> void:
	var g: AIGroup = by.group if by.group is AIGroup else null
	if g == null: g = AIGroup.new(self); groups.append(g); g.add(by); g.leader = by; g.led_by_human = true
	if o.group is AIGroup and o.group != g: (o.group as AIGroup).remove(o)
	g.add(o); g.leader = by; g.led_by_human = true

func forget(s: Soldier) -> void:
	if s.group is AIGroup: (s.group as AIGroup).remove(s)
	for i in range(brains.size() - 1, -1, -1): if brains[i].s == s: brains.remove_at(i)

func add_crew(c: RefCounted) -> void: if c not in crews: crews.append(c)

# ================================================================ clockwork
func _physics_process(dt: float) -> void:
	if frozen: return
	cover_left = 2; _detail(); var t0 := Time.get_ticks_usec(); var cam := world.cam_pos; var i := 0
	while i < brains.size():
		var b := brains[i]
		if not is_instance_valid(b.s) or b.s.dead: b.drop(); brains[i] = brains[-1]; brains.pop_back(); continue
		b.steer(dt); i += 1
	var t1 := Time.get_ticks_usec(); stats.steer_us = lerpf(stats.steer_us, t1 - t0, 0.05); i = 0
	while i < brains.size() and Time.get_ticks_usec() - t1 < budget:                      # whoever is due, in turn
		_bi = (_bi + 1) % brains.size(); var b := brains[_bi]; i += 1
		if Game.time >= b.next: b.next = Game.time + b.think_gap(cam); b.think()
	var t2 := Time.get_ticks_usec(); stats.think_us = lerpf(stats.think_us, t2 - t1, 0.05)
	for k in mini(3, groups.size()):
		_gi = (_gi + 1) % groups.size(); var g := groups[_gi]
		if g.members.is_empty() and g.vehicles.is_empty(): groups.remove_at(_gi); break
		if Game.time >= g.next: g.tick()
	var t3 := Time.get_ticks_usec(); stats.group_us = lerpf(stats.group_us, t3 - t2, 0.05); i = 0
	while i < crews.size():
		var c := crews[i]
		if not c.valid(): crews[i] = crews[-1]; crews.pop_back(); if not is_instance_valid(c.v) or c.v.wrecked: _crew.erase(_crew.find_key(c))
		if i < crews.size() and crews[i] != c or i >= crews.size(): continue
		c.tick(dt); i += 1
	_missions(); _radio(); stats.crew_us = lerpf(stats.crew_us, Time.get_ticks_usec() - t3, 0.05)

## How much of everybody is simulated: full physics nearby, height-map walking further out, only on paper far away.
func _detail() -> void:
	if Game.time > _slow_t:
		_slow_t = Game.time + 0.5; dark = world.darkness()
		for g in groups:
			if g.pinned or g.led_by_human or g.members.is_empty(): if g.asleep: g.wake()
			if g.pinned or g.led_by_human: continue
			var dist := interest(g.center); if not g.asleep and dist > sleep_r and g.state == "calm" and Game.time - g.state_t > 6.0: g.sleep()
			elif g.asleep and dist < sleep_r - 220.0: g.wake()
	for k in mini(12, world.soldiers.size()):
		_li = (_li + 1) % world.soldiers.size(); var s := world.soldiers[_li]; if not is_instance_valid(s) or s.dead or s.is_human or s.vehicle or s.asleep: continue
		var p := s.global_position; var far := interest(p) > near_r + (30.0 if s.sim_lod == 0 else 0.0) and s.on_ground and s.chute == null and not s.swimming and world.structs.building_at(p) < 0 and absf(p.y - world.height_at(p.x, p.z)) < 0.6
		if far and s.sim_lod == 0: s.sim_lod = 1
		elif not far and s.sim_lod == 1: s.sim_lod = 0; s.global_position = world.drop(p, 1.0); s.velocity = Vector3.ZERO

func interest(p: Vector3) -> float:
	var r := p.distance_to(world.cam_pos); for q: Vector3 in keep: r = minf(r, p.distance_to(q))
	var pc := Game.controller; if is_instance_valid(pc) and pc.gone() and is_instance_valid(pc.s): r = minf(r, p.distance_to(pc.s.global_position))      # Zeus is somewhere else, the body is still there
	return r

# ================================================================ ears
func on_noise(p: Vector3, r: float, by: Soldier) -> void:
	var k := by.get_instance_id() if by else 0; if Game.time - float(_noise.get(k, -9.0)) < 0.45 and k != 0: return
	_noise[k] = Game.time; if _noise.size() > 400: _noise.clear()
	for g in groups: if g.alive() and (by == null or g.side != by.side): var d := g.center.distance_to(p); if d < r * 1.3: g.hear(p, by, d, r)

func on_grenade(gr: Node3D) -> void:
	var p := gr.global_position; for s in world.soldiers_near(p, 13.0): if s.brain is AIBrain and s.vehicle == null: (s.brain as AIBrain).dodge(gr)

func on_hurt(s: Soldier, by: Soldier, amount: float) -> void:
	if s.group is AIGroup: (s.group as AIGroup).on_hurt(s, by, amount)

func on_death(s: Soldier, by: Soldier) -> void:
	if s.group is AIGroup: (s.group as AIGroup).on_death(s, by)

func on_vehicle_lost(v: Vehicle, _by: Soldier) -> void:
	for g in groups: if v in g.vehicles: g.vehicles.erase(v); g.note("lost our " + v.def.name)

# ================================================================ radio: contacts travel to friends with a delay
func report(g: AIGroup, c: Contact) -> void:
	reported.emit(g, c)
	for o in groups:
		if o == g or o.side != g.side or not o.alive() or not o.has_radio(): continue
		var d := o.center.distance_to(c.pos); if d < 1500.0: radio.append({"to": o, "o": c.o, "p": c.pos + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * 25.0, "at": Game.time + randf_range(5.0, 11.0), "from": g})

func _radio() -> void:
	for i in range(radio.size() - 1, -1, -1):
		var m := radio[i]; if Game.time < m.at: continue
		radio.remove_at(i); if is_instance_valid(m.o) and (m.to as AIGroup).alive(): (m.to as AIGroup).informed(m.o, m.p, m.from)

## What friends know about the enemy near `p`: the talk-on for a pilot who has just arrived.
func intel(g: AIGroup, p: Vector3, r: float) -> int:
	var n := 0
	for o in groups:
		if o == g or o.side != g.side or not o.alive() or not o.has_radio(): continue
		for c in o.fresh: if not c.gone() and c.age() < 40.0 and c.pos.distance_to(p) < r: g.informed(c.o, c.pos, o); n += 1
	return n

# ================================================================ artillery and mortars
## Guns of this side that can reach `p` and have nothing to do.
func batteries(side: int, p: Vector3) -> Array[Turret]:
	var out: Array[Turret] = []
	for v: Vehicle in world.vehicles:
		if not is_instance_valid(v) or v.wrecked or v.def.threat != "arty" and v.id not in ["static_mortar", "static_howitzer"] or v.turrets.is_empty(): continue
		var t := v.turrets[0]; var g := t.gunner(); if g == null or g.side != side or g.is_human or not g.able() or t.mount().total() <= 0: continue
		var busy := false; for m in missions: if t in m.guns: busy = true
		if busy: continue
		if t.solve(p).is_empty(): continue
		out.append(t)
	return out

## Call for fire. Shells walk in: the first ones land wide, later ones closer. Returns false when nobody can answer.
func fire_mission(side: int, p: Vector3, rounds := 6, spread := 45.0, label := "") -> bool:
	for m in missions: if m.side == side and (m.p as Vector3).distance_to(p) < 120.0: return true
	var g := batteries(side, p); if g.is_empty(): return false
	g = g.slice(0, 3); missions.append({"side": side, "p": p, "n": rounds, "spread": spread, "guns": g, "t": Game.time, "aim": {}, "label": label, "shot": 0}); note("fire mission on %s with %d guns" % [C.grid_ref(p, world.data.size), g.size()]); return true

func _missions() -> void:
	for i in range(missions.size() - 1, -1, -1):
		var m := missions[i]; var live := false; m.guns = m.guns.filter(func(t: Turret) -> bool: return is_instance_valid(t.v))
		for t: Turret in m.guns:
			var g := t.gunner(); if g == null or not g.able() or t.v.wrecked or m.n <= 0: continue
			live = true
			if not m.aim.has(t):
				var k := clampf(1.0 - float(m.shot) / 9.0, 0.25, 1.0); var a := randf() * TAU; var q: Vector3 = m.p + Vector3(cos(a), 0, sin(a)) * m.spread * sqrt(randf()) * k; q.y = world.height_at(q.x, q.z)
				if not t.lay_on(q): m.n = 0; continue
				m.aim[t] = Game.time
			t.trigger = false
			if t.laid() and t.mount().can_fire() and Game.time - float(m.aim[t]) > 1.2: t.fire_once(t.mount()); m.n -= 1; m.shot += 1; m.aim.erase(t); if m.n <= 0: break
		if not live or m.n <= 0 or Game.time - m.t > 180.0: for t: Turret in m.guns: t.lay = {}
		if not live or m.n <= 0 or Game.time - m.t > 180.0: missions.remove_at(i)

# ================================================================ questions others ask
func nearest_foe(side: int, p: Vector3, r: float) -> Soldier:
	var best: Soldier = null; var bd := r
	for s in world.soldiers: if is_instance_valid(s) and not s.dead and C.hostile(side, s.side): var d := s.global_position.distance_to(p); if d < bd: bd = d; best = s
	return best

func friends_near(p: Vector3, side: int, r: float, except: Soldier = null) -> int:
	var n := 0; for s in world.soldiers_near(p, r): if s != except and s.side == side and not s.dead: n += 1
	return n
