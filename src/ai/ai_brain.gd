class_name AIBrain
extends RefCounted
## One soldier's head. The group hands it a job; it looks around, walks, finds cover, aims and pulls the trigger by itself.

const STEADY := {"dmr_762": 0.42, "svd_762": 0.46, "sniper_338": 0.20, "amr_50": 0.22}      # aiming error of a man behind a scope, compared with one behind open sights
const REACH := {"smg_9": 110.0, "shotgun_12": 40.0, "aks_short": 180.0, "dmr_762": 750.0, "svd_762": 750.0, "sniper_338": 1200.0, "amr_50": 1300.0, "lmg_556": 480.0, "gpmg_762": 700.0, "pkm_762": 650.0, "pistol_9": 45.0, "pistol_pm": 40.0, "rpg7": 300.0, "law_66": 230.0, "atgm_launcher": 1900.0, "manpads": 3000.0}
const BASE_ROLES := {"leader": 1, "mg": 6, "autorifle": 6, "marksman": 5, "sniper": 7, "atgm": 5, "at": 3, "aa": 4, "radio": 4, "medic": 3, "officer": 4}

var s: Soldier; var g: AIGroup; var d: AIDirector; var w: World; var next := 0.0; var last := 0.0
# ---- moving
var path := PackedVector3Array(); var pi := 0; var goal := Vector3.INF; var gait := "run"; var waiting := false; var ask_t := -9.0; var ref_p := Vector3.ZERO; var ref_t := 0.0; var stuck := 0; var side_dir := Vector3.ZERO; var side_until := 0.0; var push := Vector3.ZERO; var winded := false
var dodge_until := 0.0
# ---- looking
var face := Vector3.INF; var home_yaw := 0.0; var scan := 0.0; var scan_t := 0.0; var glance_until := 0.0; var _fi := 0
# ---- work
var job := {"k": "slot"}; var idx := 0; var job_t := 0.0
# ---- shooting
var tgt: Contact; var vis := false; var vis_t := -99.0; var on := 0.0; var err := Vector2.ZERO; var shoot := false; var burst := 0; var burst_f: Firearm; var shot0 := 0; var rest_until := 0.0; var pull_t := 0.0; var full_auto := false; var cad := 0.4; var hits0 := 0
var point := Vector3.INF; var rel := Vector3.ZERO; var lead := Vector3.ZERO; var rise := 0.0; var clear_t := 0.0; var line_ok := true; var ugl_t := 0.0; var use_ugl := false; var nade_t := 0.0; var launch_t := 0.0; var loot_t := 0.0; var heavy: Contact
# ---- cover
var cover := {}; var phase := "go"; var phase_t := 0.0; var phase_len := 2.0; var plant_t := 0.0; var plant_seen := -9.0; var plant_no := 0.0; var cover_t := -99.0; var idle_t := 0.0; var blind_n := 0

func _init(who: Soldier, grp: AIGroup, dir: AIDirector) -> void:
	s = who; g = grp; d = dir; w = dir.world; home_yaw = s.look_yaw; ref_p = s.global_position; next = Game.time + randf() * 0.3; last = Game.time; s.skill = clampf(d.skill + randf_range(-0.12, 0.12) + (0.18 if s.role in ["specops", "sniper"] else 0.0) - (0.12 if s.faction in ["guard", "guer"] else 0.0), 0.05, 1.0)

func retire() -> void: drop(); s.brain = null; d.brains.erase(self); s.move = Vector2.ZERO; s.trigger = false; s.want_sprint = false; s.want_walk = false; s.lean_in = 0.0; s.aiming = false; s.lowered = false; s.braced = false; s.hold_breath = false
func drop() -> void:
	g.taken.erase(self); path.clear()

## Seconds until this head needs to think again.
func think_gap(cam: Vector3) -> float:
	var far := s.global_position.distance_to(cam); var k := 0.17 if g.state == "combat" else (0.26 if g.state == "alert" else 0.42)
	if far > 700.0: k *= 3.0
	elif far > 250.0: k *= 1.7
	return k * randf_range(0.85, 1.15)

func set_job(j: Dictionary) -> void:
	if job.get("k") == j.get("k") and job.get("p") == j.get("p") and job.get("id", 0) == j.get("id", 0) and j.k != "go": job = j; return
	job = j; job_t = Game.time; if j.k not in ["cover"]: cover = {}; g.taken.erase(self)
	if j.k == "cover" and not cover.is_empty() and j.has("p") and (cover.p as Vector3).distance_to(j.p) > float(j.get("r", 24.0)) * 1.3: cover = {}; cover_t = -99.0
	idle_t = 0.0

# ================================================================ thinking (a few times per second)
func think() -> void:
	var dt := clampf(Game.time - last, 0.02, 1.5); last = Game.time
	if s.is_human or s.dead: return
	if s.unconscious or s.surrendered: halt(); tgt = null; shoot = false; vis = false; return
	_look(dt)
	if s.vehicle: _seated(); return
	_choose(); _weapon(); _crowd()
	if Game.time < dodge_until: s.stance = Soldier.Stance.STAND; shoot = false; return
	if not s.task.is_empty(): halt(); shoot = false; s.stance = maxi(s.stance, Soldier.Stance.CROUCH) as Soldier.Stance if g.state == "combat" else s.stance; return
	if (g.state == "combat" or Game.time - s.last_hurt < 20.0 or s.bleed_rate() > 0.0002) and _care(): return
	if tgt and (_grenade() or _under_barrel()): pass
	match String(job.k):
		"slot": _slot()
		"lead": _lead()
		"post": _post()
		"cover": _cover()
		"go": _go_job()
		"mount": _mount()
		"care": _aid()
		"loot": _loot()
		_: _post()
	_solve(); _doors(); _unstick()

func halt() -> void:
	path.clear(); pi = 0; goal = Vector3.INF; waiting = false; s.move = Vector2.ZERO; s.want_sprint = false

func threat_point() -> Vector3:
	if tgt: return tgt.guess()
	if g.foe.has("p") and g.state == "combat": return g.foe.p
	return job.get("face", Vector3.INF)

# ---------------------------------------------------------------- eyes
func _look(dt: float) -> void:
	var n := g.foes.size(); if n == 0: return
	var glass := 2.6 if s.inv.primary and STEADY.has(s.inv.primary.id) else 1.0      # a scope is also good for looking around
	var todo := mini(n, 3 if g.state == "combat" else 2); var dir := s.look_dir(); var e := s.eye_pos()
	for i in todo:
		_fi = (_fi + 1) % n; var o := g.foe_at(_fi); if o: notice(g, s, e, dir, o, dt * float(n) / todo, glass, self)

## One look at one possible enemy. Raises awareness; past 1.0 the whole group knows. Shared by foot soldiers, gunners and pilots.
static func notice(grp: AIGroup, who: Soldier, e: Vector3, dir: Vector3, o: Node3D, dt: float, optics: float, br: AIBrain = null) -> bool:
	if not is_instance_valid(o) or not o.is_inside_tree(): return false
	var sol := o as Soldier; var veh := o as Vehicle
	if sol and (sol.dead or sol.unconscious or sol.surrendered or sol.vehicle): return false
	if veh and (veh.wrecked or veh.crew_count() == 0): return false
	var p := sol.center() if sol else veh.global_transform * veh.box.get_center(); var v := p - e; var dist := v.length(); if dist > 2600.0: return false
	var c: Contact = grp.contacts.get(o.get_instance_id()); var known := c != null and c.known() and c.age() < 25.0; var a := dir.angle_to(v); var af := 1.0 if a < 1.0 else (0.28 if a < 1.75 else 0.0)
	if dist < 4.5: af = maxf(af, 0.5)
	if af <= 0.0: return false
	var world: World = Game.world; var rate := 1.0; var sp := 0.0; var dark: float = grp.d.dark
	if sol:
		rate = [1.0, 0.62, 0.30][sol.stance]; sp = sol.anim_velocity.length()
		if Game.time - sol.last_shot < 1.3 and sol.weapon: rate *= 1.4 if sol.weapon.suppressed() else 3.5
		if dark > 0.2:
			var glare := world.lit(p); dark *= 1.0 - glare; rate *= 1.0 + glare * 0.8                              # caught in a beam: worse than daylight
			rate *= lerpf(1.0, 0.55 if who.nvg_on else 0.10, dark) * (9.0 if sol.light_on or Game.time - sol.last_shot < 0.5 else 1.0)
		if sol.is_human: rate *= grp.d.stealth
	else:
		rate = 1.6 if veh.kind == "static" else (9.0 if veh.kind in ["heli", "plane"] else 5.0); sp = veh.linear_velocity.length(); if dark > 0.2: rate *= lerpf(1.0, 0.7 if who.nvg_on else (0.8 if veh.lights else 0.16), dark)
	rate *= af * (1.0 + minf(sp, 6.0) * 0.18) * pow(85.0 / maxf(dist, 8.0), 1.5) * (0.6 + who.skill * 0.9) * (0.5 if grp.state == "calm" else (1.0 if grp.state == "alert" else 1.6)) * optics / sqrt(maxf(1.0, grp.members.size()))
	if not known and rate * dt < 0.003: return false
	var ex: Array[RID] = []; if veh: ex.append(veh.get_rid())
	if who.vehicle is CollisionObject3D: ex.append((who.vehicle as CollisionObject3D).get_rid())
	if not world.sees(e, sol.eye_pos() if sol else p + Vector3(0, veh.half.y * 0.6, 0), ex) and not world.sees(e, p, ex): return false
	var cl := world.clarity(e, p); if cl < 0.05: return false
	if c == null: c = grp.contact(o)
	var vel := sol.anim_velocity if sol else veh.linear_velocity; c.checked = Game.time
	if known: c.seen(who, p, vel); return true
	c.aware += rate * cl * dt
	if c.aware >= 1.0: c.seen(who, p, vel); grp.spotted(c, who); return true
	if c.aware > 0.3: c.pos = p
	if c.aware > 0.3 and grp.state == "calm" and br: br.face = p; br.glance_until = Game.time + 2.6; who.say("alert", 0.25)
	return false

# ---------------------------------------------------------------- whom to shoot, and with what
func reach_of(f: Firearm) -> float:
	return REACH.get(f.id, 320.0) if f else 0.0

func ammo_left(f: Firearm) -> int:
	if f == null: return 0
	var n := f.rounds; for m: String in f.def.mags: n += s.inv.count(m) * int(DB.MAGS[m][1])
	return n

func _use(c: Contact, dist: float) -> float:
	var pr := s.inv.primary; var r := reach_of(pr); var gun := 0.0; if pr and ammo_left(pr) > 0: gun = 1.0 if dist < r else (0.35 if dist < r * 1.35 else 0.0)
	elif s.inv.handgun and ammo_left(s.inv.handgun) > 0 and dist < 70.0: gun = 0.7
	var la := s.inv.launcher; var lk: String = la.def.get("lock", "") if la else ""; var tube := la != null and ammo_left(la) > 0 and dist < reach_of(la) and dist > 18.0
	match c.kind:
		"man", "static": return gun
		"soft": return maxf(gun * 0.8, 0.9 if tube and lk == "" else 0.0)
		"light": return maxf(gun * 0.35, 1.0 if tube and lk != "air" else 0.0)
		"armor": return 1.0 if tube and lk != "air" else 0.0
		"air": return 1.0 if tube and lk == "air" else (gun * 0.3 if dist < 380.0 else 0.0)
	return 0.0

func _choose() -> void:
	var best: Contact = null; var bs := 0.02; var e := s.global_position + Vector3(0, 1.2, 0)
	for c in g.fresh:
		if c.gone(): continue
		var dist := e.distance_to(c.pos); var k := _use(c, dist); if k <= 0.0: continue
		var ag := c.age(); var sc := k * c.threat() * 50.0 / (dist + 25.0) / (1.0 + 0.3 * c.aimed) * (1.0 if ag < 2.5 else (0.45 if ag < 9.0 else 0.15)); if c == tgt: sc *= 1.8 if vis else 1.15
		if sc > bs: bs = sc; best = c
	if best != tgt: tgt = best; on = 0.0; vis = false; burst = 0; s.trigger = false; blind_n = 0; err = Vector2(C.gauss(), C.gauss()) * 0.03
	if tgt == null: vis = false; return
	var was := vis; vis = _sight(tgt); if vis: vis_t = Game.time; if not was: on = minf(on, 0.1)

## Can I put a bullet on it from here? Sets the aiming point.
func _sight(c: Contact) -> bool:
	if not is_instance_valid(c.o): return false
	var e := s.eye_pos(); var ex: Array[RID] = [s.get_rid()]; var pts: Array[Vector3] = []; var vel := Vector3.ZERO
	if c.o is Soldier: var t := c.o as Soldier; pts = [t.center(), t.eye_pos() + Vector3(0, 0.02, 0)]; vel = t.anim_velocity
	else:
		var v := c.o as Vehicle; ex.append(v.get_rid()); vel = v.linear_velocity; pts = [v.global_transform * v.box.get_center(), v.global_transform * Vector3(0, v.box.end.y - 0.3, 0)]
		if c.kind in ["soft", "light", "static"]: for i in v.occupants.size(): if v.occupants[i] and v.def.seats[i].open and (v.def.seats[i].role in ["gunner", "driver"]) and not v.occupants[i].dead: pts.push_front(v.occupants[i].center()); break
	for p in pts:
		if e.distance_to(p) > 40.0 and s.look_dir().angle_to(p - e) > 1.5 and Game.time - vis_t > 3.0: return false
		if w.sees(e, p, ex) and w.clarity(e, p) > 0.12: point = p; rel = p - c.o.global_position; c.seen(s, c.o.global_position + Vector3(0, 0.9, 0) if c.o is Soldier else pts[-1], vel); return true
	return false

func _weapon() -> void:
	var want := "primary" if s.inv.primary else "handgun"; var la := s.inv.launcher
	if s.inv.primary and ammo_left(s.inv.primary) <= 0 and s.inv.handgun and ammo_left(s.inv.handgun) > 0: want = "handgun"
	if la and ammo_left(la) > 0 and tgt and tgt.kind in ["armor", "light", "air", "soft"] and tgt.age() < 12.0:
		var lk: String = la.def.get("lock", ""); var dist := s.global_position.distance_to(tgt.pos); var fits := lk == "air" and tgt.kind == "air" or lk == "ground" and tgt.kind in ["armor", "light"] or lk == "" and tgt.kind in ["armor", "light"] or lk == "" and tgt.kind == "soft" and dist < 150.0 and s.role == "at"
		if fits and dist < reach_of(la) * 1.05 and dist > 16.0: want = "launcher"
	elif la and la.id == "rpg7" and tgt and tgt.kind in ["man", "static"] and tgt.age() < 15.0 and Game.time > launch_t and ammo_left(la) > 0:      # a rocket at a dug-in gun or a bunch of them
		var dist := s.global_position.distance_to(tgt.pos); if dist > 45.0 and dist < 240.0 and (tgt.kind == "static" or g.crowd_at(tgt.pos, 9.0) >= 3 or w.structs.building_at(tgt.pos) >= 0): want = "launcher"
	if s.inv.get(want) == null: want = "primary" if s.inv.primary else ("handgun" if s.inv.handgun else "")
	if s.weapon_slot != want and s.next_slot == "" and s.swap_t <= 0.0 and s.task.is_empty() and s.hands_state in ["weapon", "none"]: s.select(want); burst = 0
	var f := s.weapon; if f == null or s.reload_t >= 0.0: return
	if f.rounds <= 0 and ammo_left(f) > 0: s.start_reload(_pick_mag(f))
	elif not vis and f.def.slot != "launcher" and f.rounds < f.mag_size() * (0.35 if Game.time - vis_t < 6.0 else 0.75) and Game.time - vis_t > 1.5 and ammo_left(f) > f.rounds: s.start_reload(); s.say("reload", 0.35)
	if s.inv.nvg != s.nvg_on and g.d.dark > 0.55: s.nvg_on = s.inv.nvg
	elif s.nvg_on and g.d.dark < 0.4: s.nvg_on = false

func _pick_mag(f: Firearm) -> String:
	if f.id == "rpg7" and tgt: return "m_og7" if tgt.kind in ["man", "static"] and s.inv.has("m_og7") else ("m_pg7" if s.inv.has("m_pg7") else "")
	return ""

# ---------------------------------------------------------------- firing solution
func _solve() -> void:
	shoot = false; var f := s.weapon; if tgt == null or f == null or s.hands_state != "weapon" or not g.may_fire(self): _idle_gun(); return
	var e := s.eye_pos(); var tube: bool = f.def.slot == "launcher"; var rushing := gait == "sprint" and pi < path.size() and not vis
	if not vis:
		var willing: bool = job.get("supp", false) and tgt.age() < 16.0 and tgt.kind != "armor" and not tube and not rushing and phase != "hide" and ammo_left(f) > f.mag_size() * 1.5 and s.suppression < 0.8
		if not willing: _idle_gun(); return
		if burst <= 0 or point == Vector3.INF: var j := 0.5 + tgt.err * 0.5; point = tgt.guess() + Vector3(randf_range(-j, j), randf_range(0.1, 1.1), randf_range(-j, j)); rel = Vector3.INF
	var dist := e.distance_to(point); if dist > reach_of(f) * (1.0 if vis else 1.3) and not use_ugl: if dist > reach_of(f) * 1.35: _idle_gun(); return
	var vel := tgt.vel if vis else Vector3.ZERO
	if use_ugl:
		var r := Ballistics.solve_elevation("40g", 78.0, C.flat(point - e).length(), point.y - e.y + 0.1); if is_nan(r.x): use_ugl = false; return
		rise = r.x - atan2(point.y - e.y, C.flat(point - e).length()) - Ballistics.zero_angle("40g", 78.0, 100.0, 0.1); lead = vel * r.y
	elif f.mode() == "lock": rise = 0.03; lead = Vector3.ZERO; s.lock_target = tgt.o if vis else null
	else: var q := Ballistics.quick(f.ammo_id(), f.velocity(), dist); lead = vel * q.y; rise = q.x - Ballistics.zero_angle(f.ammo_id(), f.velocity(), f.zero(), 0.06 if not tube else 0.10)
	if Game.time > clear_t: clear_t = Game.time + 0.45; line_ok = _line_free(e, point, tube)
	shoot = line_ok; s.aiming = shoot and (not _moving() or gait == "walk") and (dist > 7.0 or tube)
	if not line_ok: s.trigger = false; s.aiming = false

func _idle_gun() -> void:
	s.trigger = false; s.aiming = false; use_ugl = false; s.hold_breath = false; if burst > 0: burst = 0

## Nobody of ours in the way, nothing solid right in front of the barrel, and nobody behind a rocket tube.
func _line_free(e: Vector3, p: Vector3, tube: bool) -> bool:
	var dv := p - e; var dist := dv.length(); var dir := dv / maxf(dist, 0.1)
	for o in w.soldiers_near(e + dir * minf(dist, 60.0) * 0.5, minf(dist, 60.0) * 0.5 + 2.0):
		if o == s or o.dead or C.hostile(o.side, s.side): continue
		var r := o.center() - e; var t := r.dot(dir); if t > 0.3 and t < dist + 3.0 and (r - dir * t).length() < 0.55 + t * 0.012: return false
		if tube and t < 0.0 and t > -7.0 and (r - dir * t).length() < 2.0 + -t * 0.3: return false
	var m := s.muzzle_point(); var h := w.ray(m, m + dir * minf(4.0 if not tube else 14.0, dist), C.L_WORLD | C.L_TREE, [s.get_rid()]); return h.is_empty()

func _moving() -> bool: return pi < path.size() and s.anim_velocity.length() > 0.6

func _new_burst(dist: float) -> void:
	var f := s.weapon; var md := f.modes(); full_auto = false; burst_f = f; shot0 = f.shots; var mg: bool = f.def.get("mg", false) or f.def.get("belt", false)
	if use_ugl: f.mode_i = md.find("ugl"); burst = 1; rest_until = 0.0; cad = 0.5
	elif "auto" in md and (mg or dist < 40.0 or not "semi" in md or not vis and dist < 200.0): f.mode_i = md.find("auto"); full_auto = true; burst = randi_range(6, 14) if mg else (randi_range(3, 7) if dist > 15.0 else randi_range(5, 12))
	else: f.mode_i = maxi(0, md.find("semi")); burst = randi_range(2, 5) if dist < 200.0 else randi_range(1, 3); cad = lerpf(0.42, 0.20, s.skill) + clampf(dist / 500.0, 0.0, 0.6) * randf_range(0.6, 1.2)
	if f.def.slot == "launcher" or f.mode() in ["bolt", "pump", "single", "lock"]: burst = 1; cad = 0.8
	var k := lerpf(0.0155, 0.0034, s.skill) * (1.0 + 2.0 * exp(-on * 1.1)) * (1.0 + s.suppression * 1.6) * (1.0 + minf(tgt.vel.length() if tgt else 0.0, 7.0) * 0.09) * (1.7 if _moving() else 1.0) * (1.35 if not vis else 1.0)
	k *= float(STEADY.get(f.id, 1.0))
	if f.def.slot == "launcher": k = lerpf(0.0110, 0.0042, s.skill) * (1.0 + 1.3 * exp(-on * 1.1)) * (1.0 + s.suppression * 0.8 + (1.0 - s.stamina) * 0.5) * (1.5 if _moving() else 1.0) * (1.0 + minf(tgt.vel.length() if tgt else 0.0, 20.0) * 0.06)      # one shot, so he makes it count
	if use_ugl: k *= 1.6
	if vis and shot0 > 0: err *= 0.55
	else: err = Vector2.ZERO
	err += Vector2(C.gauss(), C.gauss() * 0.75) * k; err = err.limit_length(0.09)

# ---------------------------------------------------------------- explosives
func _grenade() -> bool:
	if Game.time < nade_t or Game.time < g.next_nade or g.hold_fire: return false
	nade_t = Game.time + randf_range(0.9, 1.6); var id := ""
	for t in s.inv.throwables(): if t.begins_with("grenade_frag"): id = t
	if id == "" or tgt == null or tgt.kind not in ["man", "static"] or tgt.age() > 9.0 or vis and randf() > 0.25: return false
	var p := tgt.guess(); p.y = w.floor_at(p, p.y); var e := s.eye_pos(); var dist := C.flat(p - e).length(); if dist < 12.0 or dist > 36.0 or s.suppression > 0.9: return false
	if d.friends_near(p, s.side, 11.0) > 0: return false
	var v := lob(e, p + Vector3(0, 0.2, 0)); if v == Vector3.INF: return false
	s.look_yaw = C.yaw_of(p - e); s.nade_id = id; if s.throw_grenade(1.0, v): g.next_nade = Game.time + randf_range(6.0, 13.0); nade_t = Game.time + 12.0; s.say("grenade"); d.note("%s throws a grenade" % s.display_name); g.tally("grenades"); return true
	return false

## Throwing velocity that lands at `p` without hitting anything on the way, or INF.
func lob(e: Vector3, p: Vector3) -> Vector3:
	var f := C.flat(p - e); var dx := f.length(); var dy := p.y - e.y; f /= maxf(dx, 0.1)
	for deg: float in [42.0, 58.0, 24.0]:
		var a := deg_to_rad(deg); var den := 2.0 * pow(cos(a), 2) * (dx * tan(a) - dy); if den <= 0.0: continue
		var v := sqrt(9.81 * dx * dx / den); if v > 19.5: continue
		var vel := f * cos(a) * v + Vector3(0, sin(a) * v, 0); var q := e; var ok := true; var tt := dx / (cos(a) * v)
		for i in 8:
			var t := tt * (i + 1) / 8.0; var n := e + vel * t - Vector3(0, 4.905 * t * t, 0); if i < 7 and not w.ray(q, n, C.L_WORLD | C.L_TREE | C.L_VEHICLE | C.L_FENCE, [s.get_rid()]).is_empty(): ok = false; break
			q = n
		if ok: return vel
	return Vector3.INF

func _under_barrel() -> bool:
	if use_ugl or s.weapon == null or not s.weapon.has_ugl() or Game.time < ugl_t or not s.weapon.ugl_loaded or g.hold_fire: return false
	var dist := s.global_position.distance_to(tgt.pos); if dist < 42.0 or dist > 190.0 or tgt.kind not in ["man", "static", "soft"] or tgt.age() > 7.0: return false
	if vis and g.crowd_at(tgt.pos, 8.0) < 2 and randf() < 0.7: ugl_t = Game.time + 3.0; return false
	if d.friends_near(tgt.pos, s.side, 14.0) > 0: return false
	use_ugl = true; burst = 0; ugl_t = Game.time + randf_range(9.0, 16.0); g.tally("ugl"); return true

func throw_smoke(p: Vector3) -> bool:
	for id: String in s.inv.throwables():
		if not "smoke" in id: continue
		var v := lob(s.eye_pos(), p); if v == Vector3.INF: v = C.flat(p - s.global_position).normalized() * 9.0 + Vector3(0, 7, 0)
		s.look_yaw = C.yaw_of(p - s.global_position); s.nade_id = id; if s.throw_grenade(1.0, v): g.tally("smoke"); return true
	return false

## A bullet cracked past my ear.
func on_bullet(sh: Ballistics.Shot, _gap: float) -> void: g.under_fire(s, sh.by, sh.start)

func dodge(gr: Node3D) -> void:
	if not s.able() or s.vehicle or Game.time < dodge_until: return
	var p := gr.global_position; var a := C.flat(s.global_position - p); if a.length() < 0.3: a = Vector3(randf() - 0.5, 0, randf() - 0.5)
	if randf() > 0.55 + s.skill * 0.45: return
	dodge_until = Game.time + randf_range(1.8, 2.6); s.say("grenade", 0.5); s.cancel_task(); path = PackedVector3Array([w.ground(s.global_position + a.normalized() * 11.0)]); pi = 0; goal = path[0]; gait = "sprint"; cover = {}; job_t = Game.time

# ---------------------------------------------------------------- wounds
func _care() -> bool:
	var br := s.bleed_rate(); if br < 0.0003 and s.pain < 0.75: return false
	var hot := Game.time - s.last_hurt < 1.6 or vis and tgt.age() < 1.0; var hidden := phase == "hide" and not cover.is_empty()
	if hot and not hidden and br < 0.018: return false
	var wst := s.worst_wound(); if wst >= 2 and s.bleeding[wst] > 0.007 and s.inv.has("item_tourniquet"): if s.treat(s, "tourniquet"): halt(); return true
	if br >= 0.0003 and s.treat(s, "bandage"): halt(); return true
	if s.pain > 0.75 and s.inv.has("item_morphine") and s.treat(s, "morphine"): halt(); return true
	return false

func _aid() -> void:
	var o: Soldier = job.get("o"); if not is_instance_valid(o) or o.dead or not (o.unconscious or o.needs_care()) or Game.time - job_t > 60.0: set_job({"k": "slot"}); g.replan(0.5); return
	if s.global_position.distance_to(o.global_position) > 1.9: go(o.global_position, "sprint" if g.state == "combat" else "run"); s.stance = Soldier.Stance.STAND; return
	halt(); s.stance = Soldier.Stance.CROUCH; face = o.global_position
	if o.unconscious:
		if o.worst_wound() >= 0 and o.bleed_rate() > 0.006 and s.inv.has("item_bandage"): s.treat(o, "bandage")
		elif s.inv.has("item_epinephrine"): s.treat(o, "epinephrine")
		else: s.treat(o, "revive")
	elif s.inv.has("item_medkit"): s.treat(o, "medkit")
	elif o.bleed_rate() > 0.0002 and s.inv.has("item_bandage"): s.treat(o, "bandage")
	else: set_job({"k": "slot"})

# ================================================================ jobs
func _slot() -> void:
	var p := g.slot_pos(idx); var l := C.flat(p - s.global_position).length(); var ls := g.leader_speed(); var halted := ls < 0.4
	if _snap_fight(): return
	if l > (2.6 if halted else 1.6):
		go(p, "sprint" if l > 20.0 else ("walk" if l < 4.5 and ls < 2.2 and g.state == "calm" else "run")); s.stance = Soldier.Stance.STAND if g.pace != "sneak" else Soldier.Stance.CROUCH; idle_t = 0.0
	else:
		if halted: halt(); idle_t += 0.3
		s.stance = Soldier.Stance.CROUCH if halted and (g.state != "calm" or idle_t > 6.0 and idx % 2 == 0) or g.pace == "sneak" else Soldier.Stance.STAND
	var sec: float = [0.0, 0.8, -0.8, 1.5, -1.5, 2.4, -2.4, PI][idx % 8]; home_yaw = g.head + sec * (1.0 if halted else 0.45); s.lowered = g.state == "calm"

func _lead() -> void:
	if _snap_fight(): return
	s.lowered = g.state == "calm"; home_yaw = g.head; s.stance = Soldier.Stance.CROUCH if g.pace == "sneak" else Soldier.Stance.STAND
	if g.ri >= g.route.size(): halt(); return
	var q := g.route[g.ri]; if C.flat(q - s.global_position).length() < (9.0 if g.ri < g.route.size() - 1 else g.near_): g.ri += 1; if g.ri >= g.route.size(): halt(); return
	if g.straggling(): halt(); s.stance = Soldier.Stance.CROUCH if g.state != "calm" else s.stance; return
	go(g.route[g.ri], "walk" if g.pace == "walk" else "run")

func _post() -> void:
	if _snap_fight(): return
	var p: Vector3 = job.get("p", s.global_position); s.lowered = g.state == "calm"
	if job.get("stroll", 0.0) > 0.0 and g.state == "calm":
		idle_t += 0.4; if idle_t > float(job.get("wait", 9.0)): idle_t = 0.0; job["wait"] = randf_range(6.0, 22.0); var a := randf() * TAU; var q: Vector3 = p + Vector3(cos(a), 0, sin(a)) * float(job.stroll) * sqrt(randf()); q = w.ground(q); if w.water_depth(q) < 0.2 and w.structs.building_at(q) < 0: job["q"] = q
		p = job.get("q", p)
	if C.flat(p - s.global_position).length() > 0.9 or absf(p.y - s.global_position.y) > 1.5: go(p, "walk" if g.state == "calm" else "run"); s.stance = Soldier.Stance.STAND; return
	halt(); home_yaw = job.get("yaw", home_yaw); s.stance = job.get("stance", Soldier.Stance.STAND) if g.state == "calm" or job.has("stance") else Soldier.Stance.CROUCH
	if g.state == "calm" and randf() < 0.004: s.say("idle"); if randf() < 0.3: s.gesture_t = 1.0

## Somebody close and visible beats every plan: stop and shoot. True while doing so.
func _snap_fight() -> bool:
	if not vis or not g.may_fire(self): return false
	var dist := s.global_position.distance_to(tgt.pos); if dist > (60.0 if g.state != "combat" else 32.0): return false
	halt(); s.lowered = false; s.stance = Soldier.Stance.CROUCH if dist > 14.0 and _clear_from(Soldier.Stance.CROUCH) else Soldier.Stance.STAND; if g.state != "combat": g.alarm()
	return true

func _clear_from(st: int) -> bool:
	var ex: Array[RID] = [s.get_rid()]; if tgt and tgt.o is Vehicle: ex.append((tgt.o as Vehicle).get_rid())
	return w.sees(s.global_position + Basis(Vector3.UP, s.look_yaw) * Soldier.EYES[st], point, ex)

func _go_job() -> void:
	var pts: Array = job.pts; var i: int = job.get("i", 0); s.lowered = false
	if i >= pts.size(): var nx: Dictionary = job.get("then", {"k": "cover", "p": s.global_position, "r": 18.0}); set_job(nx); return
	if vis and not job.get("rush", false):                                      # shoot it out for a moment, then carry on
		var dist := s.global_position.distance_to(tgt.pos); if dist < 45.0 and on < 3.5: halt(); s.stance = Soldier.Stance.CROUCH if dist > 14.0 and _clear_from(Soldier.Stance.CROUCH) else Soldier.Stance.STAND; return
	if vis and s.global_position.distance_to(tgt.pos) < 9.0: halt(); s.stance = Soldier.Stance.STAND; return
	var p: Vector3 = pts[i]; if C.flat(p - s.global_position).length() < (2.2 if i < pts.size() - 1 else 1.2): job["i"] = i + 1; job_t = Game.time; return
	if Game.time - job_t > 28.0: job["i"] = i + 1; job_t = Game.time
	go(p, job.get("gait", "run")); s.stance = Soldier.Stance.CROUCH if job.get("gait", "") == "sneak" else Soldier.Stance.STAND

# ---------------------------------------------------------------- cover
func _cover() -> void:
	var th := threat_point(); s.lowered = false
	if th == Vector3.INF: th = s.global_position + C.dir_from(home_yaw, 0) * 60.0
	if not cover.is_empty():
		var f0: Vector3 = cover.face; if C.flat(f0).angle_to(C.flat(th - cover.p)) > 0.95 or s.last_hurt > phase_t and phase == "hide" and Game.time - s.last_hurt < 1.0 or blind_n >= 3: cover = {}; cover_t = Game.time - 0.9; blind_n = 0; g.taken.erase(self)
	if cover.is_empty() and Game.time - cover_t > 1.3 and d.cover_left > 0:
		d.cover_left -= 1; cover_t = Game.time; cover = Cover.find(s, th, job.get("r", 24.0), job.get("p", Vector3.INF), g.taken.values()); phase = "go"; phase_t = Game.time
		if cover.is_empty(): cover_t = Game.time + 2.5
		else: g.taken[self] = cover.p; g.tally("cover")
	if cover.is_empty(): _in_the_open(th); return
	var l := C.flat(cover.p - s.global_position).length(); var dist := s.global_position.distance_to(th)
	if l > 0.75 and phase == "go":
		if vis and dist < 16.0: halt(); s.stance = Soldier.Stance.STAND; return
		go(cover.p, "sprint" if l > 6.0 else "run"); s.stance = Soldier.Stance.STAND if l > 3.0 or g.state != "combat" else Soldier.Stance.CROUCH
		if Game.time - phase_t > 14.0: cover = {}; g.taken.erase(self)
		return
	if phase == "go": halt(); _phase("hide", randf_range(0.2, 0.8))
	if l > 1.6: phase = "go"; return
	face = th + Vector3(0, 0.8, 0); var busy := s.reload_t >= 0.0; var mg: bool = s.weapon != null and s.weapon.def.get("mg", false)
	if phase == "hide":
		s.stance = cover.hide; s.lean_in = 0.0; s.braced = false; if not job.get("low", false) and not busy and Game.time - phase_t > phase_len and (s.suppression < 0.62 + s.skill * 0.2 or Game.time - phase_t > 5.0): _phase("peek", randf_range(2.4, 5.0) * (2.0 if mg else 1.0))
	else:
		s.stance = cover.fire; s.lean_in = cover.lean; if mg or s.role in ["marksman", "sniper"]: s.braced = s.anim_velocity.length() < 0.2
		if vis: blind_n = 0
		if busy or s.suppression > 0.60 + s.skill * 0.25 or Game.time - s.last_hurt < 0.4 or Game.time - phase_t > phase_len:
			if not vis and not busy and Game.time - vis_t > 5.0: blind_n += 1
			_phase("hide", randf_range(0.7, 1.9) * (1.0 + s.suppression * 1.4)); if s.suppression > 0.7: s.say("suppressed", 0.4)

func _phase(p: String, l: float) -> void: phase = p; phase_t = Game.time; phase_len = l

func _in_the_open(th: Vector3) -> void:
	phase = "peek"; var dist := s.global_position.distance_to(th); face = th + Vector3(0, 0.8, 0); s.lean_in = 0.0; s.braced = false
	if job.get("low", false) and dist > 40.0: halt(); s.stance = Soldier.Stance.PRONE; phase = "hide"; return
	var near: Vector3 = job.get("p", s.global_position); if C.flat(near - s.global_position).length() > float(job.get("r", 24.0)): go(near, "run"); s.stance = Soldier.Stance.STAND; return
	halt(); if dist < 28.0: s.stance = Soldier.Stance.CROUCH if s.suppression > 0.4 else Soldier.Stance.STAND
	elif vis and _clear_from(Soldier.Stance.PRONE) or not vis and s.suppression > 0.45: s.stance = Soldier.Stance.PRONE; s.braced = true
	else: s.stance = Soldier.Stance.CROUCH

# ---------------------------------------------------------------- vehicles
func _mount() -> void:
	if job.get("was_in", false): set_job({"k": "slot"}); return                  # got out again: do not climb straight back in
	var o: Variant = job.get("v"); if not is_instance_valid(o): set_job({"k": "slot"}); return
	var v: Vehicle = o; var i: int = job.get("seat", -1)
	if v.wrecked or v.burning >= 0.0 or i < 0 or v.occupants[i] != null and v.occupants[i] != s or Game.time - job_t > 75.0: set_job({"k": "slot"}); return
	if v.linear_velocity.length() > 3.0: halt(); return
	s.lowered = true; s.stance = Soldier.Stance.STAND
	if v.hull_dist(s.global_position + Vector3(0, 0.8, 0)) < 1.9:
		if v.why_not(s, i) == "" and v.board(s, i): halt(); job["was_in"] = true; g.tally("boarded")
		else: set_job({"k": "slot"})
		return
	var l := v.global_transform.affine_inverse() * s.global_position; var sx := signf(l.x) if absf(l.x) > 0.1 else 1.0; var sn := v.global_transform.affine_inverse() * v.seat_nodes[i].global_position; go(w.ground(v.global_transform * Vector3(sx * (v.half.x + 0.7), 0, clampf(sn.z, v.box.position.z, v.box.end.z))), "run" if g.state == "calm" else "sprint")

func _seated() -> void:
	if job.k == "mount": job["was_in"] = true
	shoot = false; var v: Vehicle = s.vehicle; var seat: Dictionary = v.def.seats[s.seat_idx]; if v.wrecked or v.burning >= 0.0 and v.linear_velocity.length() < 6.0 and v.altitude() < 4.0: s.leave_vehicle(); return
	if seat.role != "cargo" or not seat.get("ffv", false) or s.weapon == null: return
	_choose(); if tgt and vis and s.reload_t < 0.0 and s.weapon.rounds <= 0: s.start_reload()
	if s.hands_state == "weapon": _solve()

var bad := {}                          # things he tried to reach in vain, until when he leaves them alone
func gave_up(o: Object) -> bool: return float(bad.get(o.get_instance_id(), 0.0)) > Game.time

func _loot() -> void:
	var raw: Variant = job.get("o"); if not is_instance_valid(raw) or Game.time - job_t > 40.0: set_job({"k": "slot"}); return
	var o: Object = raw
	var p: Vector3 = (o as Soldier).ragdoll_body.global_position if o is Soldier and (o as Soldier).ragdoll_body else (o as Node3D).global_position
	var far := C.flat(p - s.global_position).length()
	if far > 1.7:
		if far < float(job.get("best", INF)) - 1.0: job["best"] = far; job["best_t"] = Game.time
		elif Game.time - float(job.best_t) > 6.0: bad[o.get_instance_id()] = Game.time + 90.0; loot_t = 0.0; set_job({"k": "slot"}); return               # no way to get there
		go(w.ground(p), "run"); return
	halt(); s.stance = Soldier.Stance.CROUCH; face = p
	var oid := o.get_instance_id()
	s.start_task("Scrounging ammo" if not job.has("arm") else "Taking a gun", 2.5 if not job.has("arm") else 1.4, func() -> void:
		var q := instance_from_id(oid)
		if q and s.inv.primary == null: Interact.arm(s, (q as Soldier).inv if q is Soldier else (q as Node).get("cargo"), q as Soldier)
		if q: Interact.grab_ammo(s, (q as Soldier).inv if q is Soldier else (q as Node).get("cargo"))
		loot_t = Game.time + 45.0; set_job({"k": "slot"})); g.tally("scrounged")

# ================================================================ walking
func go(p: Vector3, how := "run") -> void:
	gait = how; var here := s.global_position
	if goal != Vector3.INF and goal.distance_squared_to(p) < 1.0 and (waiting or pi < path.size()): return
	if waiting and Game.time - ask_t < 1.5: return
	var l := C.flat(p - here).length(); if l < 0.35: halt(); return
	if goal != Vector3.INF and Game.time - ask_t < 0.55 and pi < path.size(): return
	goal = p; ask_t = Game.time
	if l < 60.0 and s.sim_lod == 0 or s.sim_lod > 0 and l < 90.0:
		var k := Vector2i(floori((here.x + p.x) * 0.5 / Nav.TILE), floori((here.z + p.z) * 0.5 / Nav.TILE)); if w.nav.regions.has(k) and w.structs.building_at(here) < 0 and w.structs.building_at(p) < 0:
			var r: Dictionary = w.nav.regions[k]; var o: Vector2i = r.o; var lim := Rect2i(1, 1, Nav.REG - 2, Nav.REG - 2); var ia := Vector2i(floori(here.x) - o.x, floori(here.z) - o.y); var ib := Vector2i(floori(p.x) - o.x, floori(p.z) - o.y)
			if lim.has_point(ia) and lim.has_point(ib) and not (r.g as AStarGrid2D).is_point_solid(ia) and w.nav._clear(r.g, ia, ib): path = PackedVector3Array([p]); pi = 0; waiting = false; return
	waiting = true; w.nav.request(here, p, _got_path)

func _got_path(p: PackedVector3Array) -> void:
	if not waiting: return
	waiting = false; path = p; pi = 0; ref_p = s.global_position; ref_t = Game.time
	while pi < path.size() - 1 and C.flat(path[pi] - s.global_position).length() < 0.8 and absf(path[pi].y - s.global_position.y) < 1.2: pi += 1

func arrived(p: Vector3, r := 1.2) -> bool: return C.flat(p - s.global_position).length() < r

## Keep a little distance from the others.
func _crowd() -> void:
	push = Vector3.ZERO; if s.sim_lod > 0 and g.state == "calm": return
	for o in w.soldiers_near(s.global_position, 1.3):
		if o == s or o.dead or o.vehicle: continue
		var v := C.flat(s.global_position - o.global_position); var l := v.length(); if l < 0.05: v = Vector3(randf() - 0.5, 0, randf() - 0.5); l = 0.3
		push += v / l * (1.3 - l) * 0.9

func _doors() -> void:
	if pi >= path.size() or s.sim_lod > 0: return
	var n := path[pi]; var here := s.global_position; if stuck > 0 or w.structs.building_at(here) >= 0 or here.distance_to(n) < 6.0 and w.structs.building_at(n) >= 0: w.structs.open_for(here + (n - here).normalized() * 0.7 + Vector3(0, 1.0, 0))

func _unstick() -> void:
	if pi >= path.size() or Game.time - ref_t < 1.1: return
	var moved := s.global_position.distance_to(ref_p); ref_p = s.global_position; ref_t = Game.time; if s.task.is_empty() and moved > (0.45 if s.stance != Soldier.Stance.PRONE else 0.2) or s.anim_velocity.length() > 1.5 and moved > 0.8: stuck = maxi(0, stuck - 1); return
	stuck += 1; var dir := C.flat(path[pi] - s.global_position).normalized()
	match stuck:
		1: side_dir = dir.rotated(Vector3.UP, 1.2 if randf() < 0.5 else -1.2); side_until = Game.time + 0.7
		2: s.look_yaw = C.yaw_of(dir); s.try_vault()
		3:
			goal = Vector3.INF; path.clear(); side_dir = -dir.rotated(Vector3.UP, randf_range(-0.8, 0.8)); side_until = Game.time + 0.8; if randf() < 0.1: w.nav.forget(s.global_position)
		_:
			stuck = 0; if s.captive: return                                     # bars are bars
			if w.listener_dist(s.global_position) > 60.0 or not _watched(): var q := s.global_position + dir * 1.2; s.global_position = w.drop(q, 1.2); s.reset_physics_interpolation()

func _watched() -> bool:
	var cam := w.get_viewport().get_camera_3d(); return cam != null and cam.is_position_in_frustum(s.global_position + Vector3(0, 0.9, 0))

# ================================================================ every physics tick: legs, neck and trigger finger
func steer(dt: float) -> void:
	if s.is_human or s.unconscious or s.surrendered: return
	if s.vehicle: if shoot: _aim_seated(dt)
	if s.vehicle: return
	var now := Game.time; var here := s.global_position; var mv := Vector3.ZERO; var going := false
	if pi < path.size():
		var t := path[pi]; var tx := t.x - here.x; var tz := t.z - here.z; var l := sqrt(tx * tx + tz * tz); var last_one := pi == path.size() - 1
		if l < (0.35 if last_one else 0.7) and absf(t.y - here.y) < 2.4: pi += 1; going = pi < path.size()
		else: mv = Vector3(tx / l, 0, tz / l); going = true
	if now < side_until: mv = side_dir; going = true
	var tube := shoot and vis and _planted(now, here)
	if tube: going = false; mv = Vector3.ZERO
	elif going or push.length_squared() > 0.09: mv = (mv + push).limit_length(1.0)
	# ---- where to look
	var gy := home_yaw + scan; var gp := 0.0; var rate := 6.0
	if shoot and tgt:
		var p := point; if vis and rel != Vector3.INF and is_instance_valid(tgt.o): p = tgt.o.global_position + rel
		p += lead; var cy := cos(s.look_yaw); var sy := sin(s.look_yaw); var e := s.eye_pos() + Vector3(cy * 0.11 - sy * 0.9, -0.10, -sy * 0.11 - cy * 0.9); var dv := p - e; gy = atan2(-dv.x, -dv.z) + err.x; gp = atan2(dv.y, sqrt(dv.x * dv.x + dv.z * dv.z)) + rise + err.y; rate = lerpf(6.0, 13.0, s.skill)
		if tube or STEADY.has(s.weapon.id): gy -= s.sway.x; gp -= s.sway.y      # he waits for the sight to settle on the target; what is left is his own error
	elif now < glance_until or face != Vector3.INF and (not going or gait != "sprint") and (g.state == "combat" or not going or job.k == "care"): var dv := face - s.eye_pos(); gy = atan2(-dv.x, -dv.z) + (scan * 0.4 if g.state == "combat" else 0.0); gp = clampf(atan2(dv.y, sqrt(dv.x * dv.x + dv.z * dv.z)), -0.7, 0.7)
	elif going: gy = atan2(-mv.x, -mv.z) + (scan * 0.5 if gait != "sprint" else 0.0)
	var dy := angle_difference(s.look_yaw, gy); var dp := gp - s.look_pitch; var mx := 6.5 * dt; s.look_yaw = wrapf(s.look_yaw + clampf(dy * (1.0 - exp(-rate * dt)), -mx, mx), -PI, PI); s.look_pitch += clampf(dp * (1.0 - exp(-rate * dt)), -mx, mx)
	if now > scan_t: scan_t = now + randf_range(1.6, 4.5); scan = randf_range(-0.9, 0.9) * (0.5 if g.state == "combat" else 1.0) if randf() < 0.8 else 0.0
	# ---- legs
	if going or mv != Vector3.ZERO:
		var c := cos(s.look_yaw); var n := sin(s.look_yaw); s.move = Vector2(mv.x * c - mv.z * n, -mv.x * n - mv.z * c)
		if s.stamina < 0.10: winded = true
		elif s.stamina > 0.38: winded = false
		s.want_sprint = gait == "sprint" and not winded and s.move.y > 0.4 and going; s.want_walk = gait == "walk"; if going: s.braced = false; s.lean_in = 0.0
	else: s.move = Vector2.ZERO; s.want_sprint = false; s.want_walk = false
	if shoot: _trigger(dt, absf(dy) + absf(dp))
	elif s.trigger: s.trigger = false

## Nobody hits anything with a rocket on the run: feet still from the moment the target is in sight until it is off, five seconds at most.
func _planted(now: float, here: Vector3) -> bool:
	var f := s.weapon; if f == null or f.def.slot != "launcher" or f.rounds <= 0 or now < rest_until or now < plant_no: return false
	if now - plant_seen > 1.0: plant_t = now
	plant_seen = now; if now - plant_t > 5.0: plant_no = now + 3.0; return false
	ref_t = now; ref_p = here; return true

func _trigger(dt: float, off: float) -> void:
	var now := Game.time; var f := s.weapon; if f == null: s.trigger = false; return
	var dist := s.global_position.distance_to(point); var tol := clampf(0.42 / maxf(dist, 1.0), 0.0035, 0.06); on = on + dt if off < tol * 2.5 else maxf(0.0, on - dt * 0.6)
	if burst > 0 and burst_f != f: burst = 0; on = 0.0      # that burst was meant for the weapon he has just put away
	if burst <= 0:
		if now < rest_until or on < (lerpf(0.75, 0.22, s.skill) if f.def.slot != "launcher" else lerpf(1.5, 0.8, s.skill)) and dist > 6.0: s.trigger = false; return
		_new_burst(dist); return      # the aim first has to come round to it
	if f.shots - shot0 >= burst:
		s.trigger = false; burst = 0; var mg: bool = f.def.get("mg", false); rest_until = now + randf_range(0.35, 0.9) * (1.0 + clampf(dist / 300.0, 0.0, 1.4)) * (0.7 if mg else 1.0) * (1.6 if not vis else 1.0); g.fired(self)
		if use_ugl: use_ugl = false; f.mode_i = 0
		if f.def.slot == "launcher": launch_t = now + randf_range(14.0, 26.0); g.tally("rockets"); if cover.is_empty() == false: blind_n = 3
		return
	var ok := off < tol and s.can_fire()
	if f.def.slot == "launcher" and f.mode() == "lock": s.trigger = ok and s.lock_t >= float(f.def.lock_time); return
	if use_ugl and f.mode() != "ugl": f.mode_i = f.modes().find("ugl")
	if full_auto: s.trigger = ok or s.trigger and off < tol * 5.0
	elif s.trigger: s.trigger = false
	elif ok and now >= pull_t: s.trigger = true; pull_t = now + cad * randf_range(0.8, 1.25)

func _aim_seated(dt: float) -> void:
	if tgt == null or not is_instance_valid(tgt.o): return
	var p := (tgt.o.global_position + rel if rel != Vector3.INF else point) + lead; var v := s.vehicle as Vehicle; var dv := (p - s.eye_pos()).normalized() ; var up := rise + err.y; var l := s.global_basis.inverse() * (dv + Vector3(0, up, 0)).normalized(); var gy := atan2(-l.x, -l.z) + err.x; var gp := asin(clampf(l.y, -1.0, 1.0))
	if absf(gy) > 2.6: s.trigger = false; return
	var dy := angle_difference(s.look_yaw, gy); var dp := gp - s.look_pitch; s.look_yaw += clampf(dy * (1.0 - exp(-8.0 * dt)), -0.1, 0.1); s.look_pitch += clampf(dp * (1.0 - exp(-8.0 * dt)), -0.1, 0.1); s.aiming = true
	if v: _trigger(dt, absf(dy) + absf(dp))
