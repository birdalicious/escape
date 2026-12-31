class_name Heat
extends Node
## How badly they want you back. What the player does is weighed here and answered with men, vehicles, aircraft and shells,
## all of which really stand somewhere on the map (see Garrisons). Empty a motor pool and nothing drives out of it any more.

signal radio(who: String, text: String)                    # their radio traffic: audible to anybody who carries a radio
signal level_changed(now: int, before: int)
signal sent(what: String, g: AIGroup)

const STAGE := ["Nobody cares", "Curious", "Annoyed", "Angry", "Furious", "Going bananas"]
const PRICE := {"soft": 3.0, "light": 4.0, "apc": 6.0, "ifv": 7.0, "mbt": 10.0, "arty": 8.0, "aa": 7.0, "air": 9.0, "static": 2.0, "at": 2.0}
const GAP := [0.0, 190.0, 145.0, 110.0, 85.0, 62.0]        # seconds between answers at each level
const MEN := [0, 16, 24, 32, 40, 48]                       # how many of the men sent out may be about at the same time
const WAVES := [
	{"n": "foot", "lv": 1, "w": 2.5, "squad": ["leader", "rifleman", "autorifle", "rifleman", "grenadier", "medic"]},
	{"n": "truck", "lv": 1, "w": 3.0, "want": ["truck_transport", "truck_open"], "squad": ["leader", "rifleman", "mg", "at", "rifleman", "medic", "grenadier"], "say": "A truck full of angry blobs is on its way to %s."},
	{"n": "car", "lv": 2, "w": 2.5, "want": ["mrap", "jeep_hmg", "car_pickup_hmg"], "squad": ["leader", "rifleman"], "say": "Sending a car with a big gun to %s."},
	{"n": "insert", "lv": 2, "w": 1.5, "want": ["heli_transport_east"], "squad": ["leader", "rifleman", "autorifle", "rifleman", "at"], "say": "Helicopter with troops going to %s.", "air": true},
	{"n": "apc", "lv": 3, "w": 2.4, "want": ["apc"], "squad": ["leader", "rifleman", "autorifle", "grenadier"], "say": "Armoured carrier rolling to %s."},
	{"n": "scout", "lv": 3, "w": 1.2, "want": ["heli_light_armed"], "squad": [], "say": "Light gunship heading for %s.", "air": true},
	{"n": "tank", "lv": 4, "w": 2.0, "want": ["tank"], "squad": [], "say": "You asked for it. Tank going to %s."},
	{"n": "hind", "lv": 4, "w": 1.5, "want": ["heli_attack_east"], "squad": [], "say": "Attack helicopter to %s. Keep your heads down.", "air": true},
	{"n": "jet", "lv": 5, "w": 1.4, "want": ["jet"], "squad": [], "say": "Jet scrambling to %s. Everybody hug the ground.", "air": true},
	{"n": "flak", "lv": 2, "w": 4.0, "want": ["aa"], "squad": [], "say": "They are flying! Sending flak to %s.", "fly": true}]

var world: World; var ai: AIDirector; var gr: Garrisons; var us := Callable()      # us() -> the soldiers on the run
var value := 0.0; var peak := 0.0; var floor_ := 0.0; var pace := 1.0; var diff := 1; var on := false
var lkp := {}                                              # last known position {p, t, first}
var camp := {"p": Vector3.INF, "t": 0.0}                   # where the player has been hanging around, and since when
var hunters: Array[Dictionary] = []                        # {g, n, until, home, told}
var checks: Array[Dictionary] = []                         # radio checks nobody will answer {t, p, name}
var next_wave := INF; var shell_t := 0.0; var road_t := 0.0; var shells := 0; var count := {}; var _t := 0.0; var _add_t := -99.0; var _fly_t := -99.0; var _wiped := {}; var last := ""

func setup(w: World, garrisons: Garrisons, who: Callable) -> void:
	world = w; ai = w.ai; gr = garrisons; us = who; diff = clampi(Game.settings.difficulty, 0, 3); pace = [0.65, 0.85, 1.0, 1.25][diff]; ai.auto_arty = false
	ai.reported.connect(_on_report); w.soldier_died.connect(_on_kill); gr.cleared.connect(_on_cleared); road_t = Game.time + randf_range(150.0, 260.0)

func level() -> int: return clampi(ceili(value / 20.0), 0, 5)
func grid(p: Vector3) -> String: return "grid " + C.grid_ref(p, world.data.size)
func ours(o: Object) -> bool:
	if o is Vehicle: for s in (o as Vehicle).occupants: if s and ours(s): return true
	return o is Soldier and (o as Soldier).side == C.Side.WEST

func add(v: float) -> void:
	if not on: return
	var a := level(); value = clampf(value + (v * pace if v > 0.0 else v), 0.0, 100.0); peak = maxf(peak, value); var b := level()
	if a != b: level_changed.emit(b, a)

# ================================================================ what they notice
func _on_report(g: AIGroup, c: Contact) -> void:
	if g.side == C.Side.EAST and ours(c.o): seen(c.pos, g)

## Somebody has told the headquarters where the player is.
func seen(p: Vector3, g: AIGroup = null) -> void:
	if not on: return
	var fresh := lkp.is_empty() or Game.time - float(lkp.t) > 150.0
	if fresh: next_wave = minf(next_wave, Game.time + randf_range(12.0, 25.0) / pace)
	if fresh or Game.time - _add_t > 22.0: _add_t = Game.time; add(3.0); if g and randf() < 0.8 or fresh: radio.emit(_place(g), ("Prisoners spotted at %s!" if fresh else "They are at %s!") % grid(p))
	lkp = {"p": p, "t": Game.time}
	for h in hunters: if h.g.alive() and h.g.state != "combat" and Game.time - float(h.told) > 25.0 and not h.get("back", false): _retask(h, p)

func _place(g: AIGroup) -> String:
	if g == null: return "Lookout"
	var s: Garrisons.Site = gr.site(g.get_meta("from")) if g.has_meta("from") else gr.nearest(g.center, func(q: Garrisons.Site) -> bool: return q.fac != ""); return s.title() if s and g.center.distance_to(s.p) < s.r + 250.0 else "Patrol"

func _on_kill(v: Soldier, by: Soldier) -> void:
	if v.side != C.Side.EAST or by == null or by.side != C.Side.WEST: return
	add(2.5 if v.role in ["officer", "leader"] else 1.0); var g := v.group as AIGroup; if g and not _wiped.has(g.get_instance_id()): _wiped[g.get_instance_id()] = {"g": g, "p": v.global_position, "name": _place(g), "t": Game.time}

func vehicle_lost(v: Vehicle, by: Soldier) -> void:
	if by and by.side == C.Side.WEST: add(PRICE.get(v.def.threat, 3.0))

func _on_cleared(s: Garrisons.Site) -> void:
	add(5.0); floor_ = minf(34.0, floor_ + 3.0); _check(s.p, s.title())

## Nobody answers there any more. In a few minutes somebody will wonder why.
func _check(p: Vector3, name_: String) -> void:
	for c in checks: if C.flat((c.p as Vector3) - p).length() < 170.0: c.name = name_ if name_ != "Patrol" else c.name; return
	checks.append({"t": Game.time + randf_range(210.0, 330.0) / pace, "p": p, "name": name_})

# ================================================================ clockwork
func _physics_process(dt: float) -> void:
	if not on: return
	_t -= dt; if _t > 0.0: return
	_t = 0.5; var l: Array[Soldier] = []; l.assign(us.call()); if l.is_empty(): return
	var p := l[0].global_position; var v := l[0].vehicle as Vehicle; if v and v.def.threat == "air" and v.altitude() > 12.0: _fly_t = Game.time
	var age := INF if lkp.is_empty() else Game.time - float(lkp.t)
	if age > 70.0 and value > floor_: var a := level(); value = maxf(floor_, value - 0.5 * (0.17 if age < 240.0 else 0.26)); if level() != a: level_changed.emit(level(), a)
	if C.flat(p - (camp.p as Vector3 if camp.p != Vector3.INF else p + Vector3(999, 0, 0))).length() > 170.0: camp = {"p": p, "t": Game.time}
	elif age < 200.0 and Game.time - float(camp.t) > 100.0 and Game.time - _add_t > 22.0: _add_t = Game.time; add(1.5)                                   # lingering
	for k: int in _wiped.keys(): var e: Dictionary = _wiped[k]; if not (e.g as AIGroup).alive(): _wiped.erase(k); _check(e.p, e.name)
	for i in range(checks.size() - 1, -1, -1): if Game.time > checks[i].t: var c := checks[i]; checks.remove_at(i); _missed(c)
	_shells(p, age, l); _hunters(p); if Game.time > road_t: road_t = Game.time + randf_range(230.0, 380.0) / pace; _road_patrol(p)
	if next_wave == INF: next_wave = Game.time + randf_range(40.0, 70.0) / pace
	var lv := level(); if lv >= 1 and age < 300.0 and Game.time > next_wave: next_wave = Game.time + GAP[lv] * randf_range(0.8, 1.2) / pace; _wave(p, lv)

func _missed(c: Dictionary) -> void:
	radio.emit("Headquarters", "%s, radio check. %s? ... Somebody go and look at %s." % [c.name, c.name, grid(c.p)]); add(5.0)
	if lkp.is_empty() or Game.time - float(lkp.t) > 90.0: lkp = {"p": c.p, "t": Game.time - 60.0}
	next_wave = minf(next_wave, Game.time + 8.0)

func men_out() -> int:
	var n := 0; for h in hunters: n += (h.g as AIGroup).members.size()
	return n

func radar_up() -> bool: return gr.of(["radar"]).any(func(s: Garrisons.Site) -> bool: return not s.done)

# ================================================================ sending people
func _wave(p: Vector3, lv: int) -> void:
	if men_out() >= MEN[lv]: return
	var flying := Game.time - _fly_t < 60.0; var opts := []; var sum := 0.0; var q: Vector3 = lkp.p
	for w: Dictionary in WAVES:
		if w.lv > lv or w.get("fly", false) and not flying: continue
		var k: float = w.w * (1.0 if w.lv < lv else 1.35) * (0.45 if w.n == last else 1.0); if w.get("air", false) and not radar_up(): k *= 0.3
		opts.append([w, k]); sum += k
	while not opts.is_empty():                                             # try until somebody has it
		var r := randf() * sum; var i := 0; while i < opts.size() - 1 and r > opts[i][1]: r -= opts[i][1]; i += 1
		var w: Dictionary = opts[i][0]; sum -= opts[i][1]; opts.remove_at(i); if send(w, q): last = w.n; return
	radio.emit("Headquarters", "Does ANYBODY have anything left to send?")

func send(w: Dictionary, q: Vector3) -> bool:
	var a := randf() * TAU; var spread := clampf((Game.time - float(lkp.get("t", Game.time))) * 1.2, 0.0, 180.0); var goal := world.ground(q + Vector3(cos(a), 0, sin(a)) * spread * sqrt(randf())); var g: AIGroup; var squad: Array = w.squad
	if w.n == "foot": g = gr.dispatch_foot(q, squad, {"k": "attack", "p": goal, "r": 60.0}, 220.0, 1500.0)
	elif w.n == "insert": g = gr.dispatch(w.want, q, squad, {"k": "insert", "p": world.ground(q + C.dir_from(randf() * TAU, 0.0) * randf_range(170.0, 300.0)), "then": {"k": "attack", "p": goal, "r": 50.0}}, 900.0)
	elif w.get("air", false): g = gr.dispatch(w.want, q, squad, {"k": "cas", "p": goal, "t": 170.0 if w.n != "jet" else 110.0}, 900.0)
	else: g = gr.dispatch(w.want, q, squad, {"k": "attack", "p": goal, "r": 60.0}, 650.0, 9000.0)
	if g == null: return false
	var from := gr.site(g.get_meta("from")); var secs := 260.0 + C.flat(g.center - q).length() / 9.0; _hunt(g, w.n, secs, from); if g.passengers: _hunt(g.passengers, "squad", secs + 120.0, from)
	if w.has("say"): radio.emit(from.title(), w.say % grid(q))
	else: radio.emit(from.title(), "Squad on foot, going to %s." % grid(q))
	count[w.n] = count.get(w.n, 0) + 1; sent.emit(w.n, g); return true

func _hunt(g: AIGroup, n: String, secs: float, from: Garrisons.Site) -> void:
	hunters.append({"g": g, "n": n, "until": Game.time + secs, "from": from, "told": Game.time, "home": g.get_meta("home") if g.has_meta("home") else from.p}); g.set_meta("hunter", n)

func _retask(h: Dictionary, p: Vector3) -> void:
	var o: Dictionary = h.g.order(); if h.g.asleep and C.flat(h.g.center - p).length() > 2500.0 or o.get("k", "") in ["insert", "rtb"]: return
	if o.has("p") and C.flat((o.p as Vector3) - p).length() < 130.0: return
	h.told = Game.time; h.until = maxf(h.until, Game.time + 200.0)
	if o.get("k", "") == "cas": o["p"] = world.ground(p); return
	h.g.give({"k": "attack", "p": world.ground(p), "r": 60.0}, true)

func _hunters(p: Vector3) -> void:
	for i in range(hunters.size() - 1, -1, -1):
		var h := hunters[i]; var g: AIGroup = h.g
		if not g.alive(): hunters.remove_at(i); continue
		if h.get("back", false):
			if g.vehicles.is_empty() and C.flat(g.center - (h.home as Vector3)).length() < 160.0 and C.flat(g.center - p).length() > 420.0:                # on foot and home: back into the barracks
				(h.from as Garrisons.Site).barracks += g.members.size(); for m in g.members.duplicate(): m.queue_free()
				g.members.clear(); hunters.remove_at(i)
			continue
		if g.state != "calm": continue
		if g.order().is_empty() and Game.time < h.until: _beat(g)                                                                                        # nothing found: comb the area
		elif Game.time > h.until and not (g.order().get("k", "") in ["rtb", "insert", "cas"]): h["back"] = true; g.give({"k": "move", "p": h.home}, true)

## Walk or drive in circles around the last known position.
func _beat(g: AIGroup) -> void:
	var c: Vector3 = lkp.get("p", g.center); if C.flat(g.center - c).length() > 900.0: c = g.center
	var pts := []; var a := randf() * TAU; var r := 130.0 if g.vehicles.is_empty() else 260.0; for i in 5: pts.append(world.ground(c + C.dir_from(a + i * TAU / 5.0, 0.0) * r * randf_range(0.6, 1.3)))
	g.give({"k": "patrol", "pts": pts, "pause": 7.0}, true)

## Every now and then a vehicle drives along a road somewhere near: danger, or a lift.
func _road_patrol(p: Vector3) -> void:
	var n := 0; for h in hunters: if h.n == "road": n += 1
	if n >= 2 or level() >= 4: return
	for k in 12:
		var a := randf() * TAU; var ra := world.roads.nearest(p + C.dir_from(a, 0.0) * randf_range(700.0, 1100.0), 500.0); var rb := world.roads.nearest(p - C.dir_from(a, 0.0) * randf_range(700.0, 1100.0), 500.0); if ra.is_empty() or rb.is_empty(): continue
		var pa := world.ground(Vector3(ra.p.x, 0, ra.p.y)); var pb := world.ground(Vector3(rb.p.x, 0, rb.p.y)); if RoadGraph.length(AICrew.plan_route(world, pa, pb)) > 5200.0: continue
		var kind := randi() % 3; var g := gr.dispatch([["mrap"], ["jeep", "jeep_hmg", "car_pickup_hmg"], ["truck_transport", "truck_open"]][kind], p, [["leader", "rifleman"], ["leader"], ["leader", "rifleman", "rifleman", "autorifle", "medic"]][kind], {"k": "patrol", "pts": [pa, pb], "pause": 12.0}, 900.0, 6500.0)
		if g: var from := gr.site(g.get_meta("from")); _hunt(g, "road", 700.0, from); radio.emit(from.title(), "Road patrol leaving."); count["road"] = count.get("road", 0) + 1
		return

# ================================================================ shells
## They know where you are, you have stayed too long and nobody of theirs is near enough to be hit.
func _shells(p: Vector3, age: float, l: Array[Soldier]) -> void:
	if Game.time < shell_t or age > 200.0 or C.flat((lkp.p as Vector3) - p).length() > 180.0: return
	if Game.time - float(camp.t) < [110.0, 80.0, 60.0, 42.0][diff] or l[0].vehicle and (l[0].vehicle as Vehicle).linear_velocity.length() > 5.0: return
	var q: Vector3 = lkp.p; if ai.friends_near(q, C.Side.EAST, 150.0) > 0 or ai.friends_near(p, C.Side.EAST, 90.0) > 0: return
	if gr.ready_guns(q, "east", 2, level() >= 4) == 0: shell_t = Game.time + 25.0; return
	var lv := level(); var a := randf() * TAU; var off := 35.0 * (1.0 - 0.15 * lv)
	if ai.fire_mission(C.Side.EAST, world.ground(q + Vector3(cos(a), 0, sin(a)) * off), 4 + lv * 2, 75.0 - lv * 7.0, "mortars"):
		shells += 1; shell_t = Game.time + randf_range(110.0, 170.0) / pace; radio.emit("Mortars", "Fire mission, %s. Shells in the air. Pop!" % grid(q)); add(1.0)
	else: shell_t = Game.time + 15.0
