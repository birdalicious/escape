class_name Garrisons
extends Node
## Who holds which place on the map: men at their posts, patrols, parked vehicles, guns and crates.
## A place is only a list of numbers until somebody comes near; then it comes to life over a few frames.
## Whatever is destroyed, driven off or looted stays that way, and reinforcements are taken out of the same stock.

signal woke(s: Site)
signal cleared(s: Site)
signal folded(s: Site)

const MILITARY := ["base_major", "base_minor", "airfield", "harbour", "radar", "comms", "depot_ammo", "depot_vehicle", "mortar", "camp", "roadblock", "prison"]
const WAKE_R := {"base_major": 1500.0, "airfield": 1500.0, "base_minor": 1350.0, "town": 800.0, "farm": 600.0, "extraction": 600.0, "ruin": 800.0}
const SHARE := {"base_major": 0.62, "base_minor": 0.75, "airfield": 0.65, "town": 0.7, "ruin": 0.0, "extraction": 0.0, "farm": 0.0}     # how many of the guard posts are filled
const BARRACKS := {"base_major": 44, "base_minor": 20, "airfield": 24, "harbour": 10, "depot_vehicle": 14, "depot_ammo": 9, "radar": 8, "comms": 4, "camp": 6, "roadblock": 2, "mortar": 2, "prison": 6}
const PATROLS := {"base_major": 2, "base_minor": 1, "airfield": 2, "harbour": 1, "radar": 1, "comms": 1, "depot_ammo": 1, "depot_vehicle": 1, "mortar": 1, "camp": 1, "roadblock": 1, "prison": 1}
const MOTOR := {
	"east": {"car": ["jeep", "jeep_hmg", "car_pickup_hmg"], "truck": ["truck_transport", "truck_transport", "truck_repair", "truck_open", "truck_fuel"], "mrap": ["mrap_hmg", "mrap", "mrap_gmg"], "apc": ["apc_wheeled", "ifv_east"], "tank": ["tank_east"], "spg": ["truck_mlrs", "spg"], "aa": ["spaag"], "heli": ["heli_transport_east", "heli_attack_east", "heli_light_armed"], "jet": ["jet_cas_east", "jet_fighter"], "plane": ["plane_light"]},
	"west": {"car": ["jeep", "jeep_hmg", "quad"], "truck": ["truck_transport", "truck_transport", "truck_repair", "truck_open", "truck_fuel"], "mrap": ["mrap_hmg", "mrap", "mrap_gmg"], "apc": ["apc_wheeled_west", "ifv_west"], "tank": ["tank_west"], "spg": ["spg", "truck_mlrs"], "aa": ["spaag"], "heli": ["heli_transport_west", "heli_attack_west", "heli_light"], "jet": ["jet_cas_west", "jet_fighter"], "plane": ["plane_light"]},
	"guer": {"car": ["car_pickup_hmg", "jeep", "car_pickup"], "truck": ["truck_open"], "mrap": ["jeep_hmg"], "apc": ["apc_wheeled"], "tank": ["tank_east"], "heli": ["heli_light"], "plane": ["plane_light"]},
	"civ": {"car": ["car_hatch", "car_pickup", "car_hatch", "car_hatch", "quad"], "truck": ["truck_open"], "plane": ["plane_light"], "heli": ["heli_light"]}}
const TOWER := ["marksman", "mg", "marksman", "autorifle"]
const GROUND := ["leader", "rifleman", "autorifle", "rifleman", "grenadier", "at"]
const CREW_ALWAYS := ["static_mortar", "static_howitzer", "static_aa"]

class Site:
	var loc := {}; var id := ""; var kind := ""; var name := ""; var p := Vector3.ZERO; var r := 60.0; var fac := ""; var side := C.Side.CIV
	var posts: Array[Dictionary] = []       # {p, yaw, post, up}
	var patrols: Array[Dictionary] = []     # {pts, n}
	var stock: Array[Dictionary] = []       # {id, cls, p, yaw, st: here/out/gone/lost, v, hull, fuel, pal}
	var guns: Array[Dictionary] = []        # the same, plus crew: men left to serve it
	var boxes: Array[Dictionary] = []       # {kind, p, yaw, cargo, c}
	var barracks := 0; var groups: Array[AIGroup] = []; var live := false; var ready := false; var done := false; var visited := false; var known := false; var seen := false; var alarm_t := -9999.0; var scramble_t := 0.0; var quiet := 0.0; var data := {}
	func up() -> int:
		var n := 0; for q in posts: if q.up: n += 1
		for q in patrols: n += int(q.n)
		for q in guns: n += int(q.crew)
		return n
	func title() -> String: return loc.get("name", "") if loc.get("name", "") != "" else Garrisons.KIND_NAMES.get(kind, kind.capitalize())
	func here(classes: Array) -> Dictionary:
		for e in stock: if e.st == "here" and (e.cls in classes or e.id in classes): return e
		return {}

const KIND_NAMES := {"base_major": "Main base", "base_minor": "Army base", "airfield": "Airfield", "harbour": "Harbour", "radar": "Radar station", "comms": "Radio mast", "depot_ammo": "Ammunition depot", "depot_vehicle": "Motor pool", "mortar": "Mortar pit", "camp": "Field camp", "roadblock": "Roadblock", "prison": "Prison", "ruin": "Ruin", "extraction": "Landing zone", "farm": "Farm", "town": "Town"}

var world: World; var ai: AIDirector; var sites: Array[Site] = []; var by_id := {}; var queue: Array = []; var focus := Vector3.INF; var look := Vector3.INF; var strength := 1.0; var _t := 0.0; var _ci := 0; var men_cap := 130; var instant := false

# ================================================================ planning
## `holder.call(location)` names the faction that holds a place ("" = nobody). Default: the east army has all of it.
func setup(w: World, holder := Callable(), seed_ := 0) -> void:
	world = w; ai = w.ai; var rng := RandomNumberGenerator.new(); rng.seed = seed_ if seed_ != 0 else randi(); w.soldier_died.connect(_on_death)
	for l: Dictionary in w.locations:
		var s := Site.new(); s.loc = l; s.id = l.id; s.kind = l.kind; s.p = Vector3(l.x, l.y, l.z); s.r = l.radius; s.fac = holder.call(l) if holder.is_valid() else ("east" if l.kind in MILITARY else "")
		if s.fac != "": s.side = w.side_of.get(s.fac, Loadouts.FACTIONS[s.fac].side)
		_plan(s, rng); sites.append(s); by_id[s.id] = s

func _plan(s: Site, rng: RandomNumberGenerator) -> void:
	var sl: Dictionary = s.loc.slots; var held := s.fac != ""; var k := s.kind
	if held:
		var share: float = SHARE.get(k, 0.85) * strength; var g: Array = sl.get("guard", []).duplicate(); var want := clampi(roundi(g.size() * share), mini(1, g.size()), g.size())
		while g.size() > want:                                                       # towers and doors keep their men longest
			var i := rng.randi_range(0, g.size() - 1); if g[i].post == "ground" or rng.randf() < 0.12 or g.all(func(q: Dictionary) -> bool: return q.post != "ground"): g.remove_at(i)
		for q: Dictionary in g: s.posts.append({"p": Vector3(q.x, q.y, q.z), "yaw": deg_to_rad(q.yaw), "post": q.post, "up": true})
		var loops: Array = sl.get("patrol", []); var n: int = PATROLS.get(k, 0); if k == "town": n = {"city": 3, "town": 1}.get(s.loc.size, 1 if rng.randf() < 0.45 else 0)
		for i in mini(n, loops.size()):
			var pts := loops[i].map(func(q: Array) -> Vector3: return Vector3(q[0], 0, q[1])) as Array; s.patrols.append({"pts": pts, "n": clampi(roundi(rng.randf_range(3.0, 4.6) * strength), 2, 5)})
		s.barracks = roundi(BARRACKS.get(k, {"city": 14, "town": 6}.get(s.loc.size, 0)) * strength)
	var fam: Dictionary = MOTOR.get(s.fac if s.fac in MOTOR else ("east" if s.fac == "guard" else "civ"), MOTOR.civ); if k in ["town", "farm", "ruin"]: fam = MOTOR.civ
	var n := {}; var civ := fam == MOTOR.civ
	for q: Dictionary in sl.get("park", []):
		if civ and rng.randf() > (0.55 if s.loc.size in ["city", "town"] else 0.75): continue
		if not fam.has(q.cls): continue
		var list: Array = fam[q.cls]; var i: int = n.get(q.cls, rng.randi_range(0, 1)); n[q.cls] = i + 1; var vid: String = list[i % list.size()]
		if k == "depot_ammo" and q.cls == "truck" and i % 2 == 0: vid = "truck_ammo"
		if k == "prison" and q.cls == "car": vid = "jeep"
		s.stock.append({"id": vid, "cls": q.cls, "p": Vector3(q.x, q.y, q.z), "yaw": deg_to_rad(q.yaw), "st": "here", "v": null, "hull": 1.0, "fuel": rng.randf_range(0.25, 0.95) if civ else rng.randf_range(0.7, 1.0), "pal": "civ#%d" % rng.randi_range(0, 9) if civ else (Loadouts.FACTIONS[s.fac].palette if held else "")})
	for q: Dictionary in sl.get("static", []):
		if not held: continue
		var vid: String = q.type; if vid == "static_hmg" and s.fac in ["east", "guard", "guer"]: vid = "static_hmg_east"
		s.guns.append({"id": vid, "cls": "static", "p": Vector3(q.x, q.y, q.z), "yaw": deg_to_rad(q.yaw), "st": "here", "v": null, "hull": 1.0, "fuel": 1.0, "pal": Loadouts.FACTIONS[s.fac].palette, "crew": 1 if vid in CREW_ALWAYS or vid != "static_searchlight" and rng.randf() < 0.45 * strength else 0})
	for q: Dictionary in sl.get("loot", []):
		var kd := String(q.type).trim_prefix("crate_"); if not held and rng.randf() < 0.5: continue
		s.boxes.append({"kind": kd, "p": Vector3(q.x, q.y, q.z), "yaw": deg_to_rad(q.yaw), "cargo": null, "c": null})

func site(id: String) -> Site: return by_id.get(id)
func of(kinds: Array) -> Array[Site]:
	var o: Array[Site] = []; for s in sites: if s.kind in kinds: o.append(s)
	return o
func nearest(p: Vector3, test: Callable) -> Site:
	var best: Site = null; var bd := INF; for s in sites: var dd := C.flat(s.p - p).length(); if dd < bd and test.call(s): bd = dd; best = s
	return best
func men_total() -> int:
	var n := 0; for s in sites: n += s.up() + s.barracks
	return n

# ================================================================ life
func _physics_process(dt: float) -> void:
	if world == null: return
	var t0 := Time.get_ticks_usec(); var cost := 3000 if not instant else 1000000000
	while not queue.is_empty() and Time.get_ticks_usec() - t0 < cost: (queue.pop_front() as Callable).call()
	_t -= dt; if _t > 0.0: return
	_t = 0.2; var f := focus if focus != Vector3.INF else (Game.player.global_position if is_instance_valid(Game.player) else world.cam_pos)
	for i in 30:
		_ci = (_ci + 1) % sites.size(); var s := sites[_ci]; var dd := C.flat(s.p - f).length(); if look != Vector3.INF: dd = minf(dd, C.flat(s.p - look).length())
		var rr: float = WAKE_R.get(s.kind, 1150.0)
		if not s.live and dd < rr: _wake(s)
		elif s.live and s.ready and dd > rr + 450.0: _fold(s)
	for s in sites:
		if s.live and s.ready: _tend(s, f)
		if s.fac != "": _returns(s, f)

## Bring everything around `p` to life right now (start of a mission).
func flush(p: Vector3) -> void:
	focus = p; instant = true; for s in sites: if not s.live and C.flat(s.p - p).length() < WAKE_R.get(s.kind, 1150.0): _wake(s)
	while not queue.is_empty(): (queue.pop_front() as Callable).call()
	instant = false; focus = Vector3.INF

## Vehicles that were sent out: lost, or home again and back in stock.
func _returns(s: Site, f: Vector3) -> void:
	for e in s.stock:
		if e.st != "out": continue
		var g := e.get("g") as AIGroup; var v: Vehicle = e.v if is_instance_valid(e.v) else null
		if v == null or v.wrecked: e.st = "lost"; e.v = null; continue
		if g == null or not g.alive(): e.st = "gone"; continue
		if not g.order().is_empty() or g.state != "calm" or C.flat(v.global_position - (e.p as Vector3)).length() > 140.0 or C.flat(f - v.global_position).length() < 350.0 or v.altitude() > 3.0: continue
		s.barracks += g.members.size(); for m in g.members.duplicate(): m.queue_free()
		g.members.clear(); g.vehicles.clear(); e.p = v.global_position; e.yaw = C.yaw_of(-v.global_basis.z); e.hull = v.hull; e.fuel = 1.0; e.st = "here"; e.g = null; v.set_engine(false); if not s.live: v.queue_free(); e.v = null

func _wake(s: Site) -> void:
	s.live = true; s.ready = false; s.groups.clear()
	for e in s.stock + s.guns: if e.st == "here" and not is_instance_valid(e.v): queue.append(_park.bind(s, e))
	for b in s.boxes: if not is_instance_valid(b.c): queue.append(_box.bind(s, b))
	if s.fac != "" and not s.done:
		var left: Array[Dictionary] = []; for q in s.posts: if q.up: left.append(q)
		while not left.is_empty():                                                   # neighbours form a squad
			var a: Dictionary = left.pop_front(); var team: Array[Dictionary] = [a]; left.sort_custom(func(x: Dictionary, y: Dictionary) -> bool: return (x.p as Vector3).distance_squared_to(a.p) < (y.p as Vector3).distance_squared_to(a.p))
			while team.size() < 5 and not left.is_empty() and (left[0].p as Vector3).distance_to(a.p) < 55.0: team.append(left.pop_front())
			_squad(s, team, {})
		for q in s.patrols: if q.n > 0: _squad(s, [], q)
	queue.append(func() -> void: s.ready = true; s.quiet = Game.time; woke.emit(s))

func _park(s: Site, e: Dictionary) -> void:
	if not s.live or e.st != "here": return
	var v := world.spawn_vehicle(e.id, world.ground(e.p) if e.cls != "static" else Vector3(e.p.x, maxf(e.p.y, world.height_at(e.p.x, e.p.z)), e.p.z), e.yaw, e.pal); e.v = v; v.fuel = e.fuel; if e.hull < 1.0: v.hull = e.hull
	v.set_meta("site", s.id)
	if e.get("crew", 0) > 0 and s.fac != "": _serve(s, e)

func _serve(s: Site, e: Dictionary) -> void:
	var g := ai.crew_vehicle(e.v, s.fac, {"k": "stay", "p": e.p}); s.groups.append(g); for m in g.members: m.died.connect(func(_a: Soldier, _b: Soldier) -> void: e.crew = 0, CONNECT_ONE_SHOT)

func _box(s: Site, b: Dictionary) -> void:
	if not s.live: return
	var c := Crate.create(b.kind, world.drop(b.p, 0.6), b.yaw, "east"); b.c = c
	if b.cargo == null: c.fill(b.kind, "east" if s.fac in ["east", "guard", ""] else s.fac); b.cargo = c.cargo
	else: c.cargo = b.cargo

func _squad(s: Site, team: Array[Dictionary], loop: Dictionary) -> void:
	var ms: Array[Soldier] = []; var fac := s.fac
	if loop.is_empty():
		var o := {"k": "guard", "p": team[0].p, "r": 22.0, "posts": team.duplicate()}
		for i in team.size():
			var q := team[i]; var role: String = "leader" if i == 0 else (TOWER[i % TOWER.size()] if q.post == "tower" else GROUND[i % GROUND.size()]); if fac == "guard": role = "marksman" if q.post == "tower" else ("leader" if i == 0 and team.size() > 2 else ["rifleman", "shotgun", "rifleman", "pistol"][(i + s.groups.size()) % 4])
			if i == 0 and q.post == "inside" and fac == "east" and s.kind != "town": role = "officer"
			queue.append(_man.bind(s, ms, role, q.p, q.yaw, q))
		queue.append(_form.bind(s, ms, o))
	else:
		var pts: Array = loop.pts; var i0 := randi() % pts.size(); var a: Vector3 = pts[i0]; var b: Vector3 = pts[(i0 + 1) % pts.size()]; var at := a.lerp(b, randf() * 0.8); var yaw := C.yaw_of(b - a)
		for i in int(loop.n): queue.append(_man.bind(s, ms, GROUND[i % GROUND.size()] if fac != "guard" else (["rifleman", "shotgun", "rifleman", "pistol", "rifleman"][i % 5] if not loop.get("indoor", false) else "leader"), at + Vector3((i % 2) * 2.0 - 1.0, 0, i * 1.6).rotated(Vector3.UP, yaw), yaw, loop))
		queue.append(_form.bind(s, ms, {"k": "patrol", "pts": pts, "i": i0 + 1, "pause": loop.get("pause", 20.0), "near": 1.2 if loop.get("indoor", false) else 8.0}))

func _man(s: Site, ms: Array[Soldier], role: String, p: Vector3, yaw: float, src: Dictionary) -> void:
	if not s.live or s.fac == "": return
	if not Loadouts.FACTIONS[s.fac].roles.has(role): role = "rifleman"
	var o := world.spawn_soldier(s.fac, role, world.drop(p, 0.9) if src.has("post") or src.get("indoor", false) else world.room(p), yaw); ms.append(o); o.set_meta("site", s.id)
	o.died.connect(func(_a: Soldier, _b: Soldier) -> void:
		if src.has("post"): src.up = false
		else: src.n = maxi(0, int(src.n) - 1), CONNECT_ONE_SHOT)

func _form(s: Site, ms: Array[Soldier], order: Dictionary) -> void:
	var on := ms.filter(func(o: Soldier) -> bool: return is_instance_valid(o) and not o.dead); if on.is_empty(): return
	s.groups.append(ai.make_group(on, order))

## Away again: what is left goes back on the list.
func _fold(s: Site) -> void:
	for g in s.groups: if g.alive() and (g.state != "calm" or g.led_by_human): return
	for g in s.groups:
		if g.center.distance_to(s.p) > s.r + 500.0 and g.alive() and g.members[0].has_meta("site") and not g.asleep: continue
		for m in g.members.duplicate(): if not m.is_human and not m.dead: m.queue_free()
		g.members.clear(); g.vehicles.clear()
	s.groups.clear()
	for e in s.stock + s.guns:
		var v: Vehicle = e.v if is_instance_valid(e.v) else null
		if e.st != "here" or v == null: continue
		if v.wrecked: e.st = "lost"; e.v = null; continue
		if v.crew_count() > 0 or v.global_position.distance_to(e.p) > 80.0: e.st = "gone"; continue                                                                # somebody took it
		e.hull = v.hull; e.fuel = v.fuel; e.p = v.global_position; e.yaw = C.yaw_of(-v.global_basis.z); e.v = null; v.queue_free()
	for b in s.boxes: if is_instance_valid(b.c): b.c.queue_free(); b.c = null
	s.live = false; s.ready = false; folded.emit(s)

func _on_death(o: Soldier, _by: Soldier) -> void:
	if o.has_meta("site"): var s := site(o.get_meta("site")); if s: s.alarm_t = Game.time

# ================================================================ while somebody is near
func _tend(s: Site, f: Vector3) -> void:
	for e in s.stock + s.guns: if e.st == "here" and is_instance_valid(e.v) and (e.v as Vehicle).wrecked: e.st = "lost"; e.v = null
	if s.fac == "" or s.done: return
	var here: bool = C.flat(f - s.p).length() < s.r + 30.0; if here: s.visited = true
	for g in s.groups: if g.alive() and g.state == "combat": s.alarm_t = Game.time; s.data["foe"] = g.foe.get("p", s.p) if not g.foe.is_empty() else s.p
	var men := 0; for o in world.soldiers_near(s.p, s.r + 45.0): if o.side == s.side and not o.dead and not o.unconscious and not o.surrendered: men += 1
	if men > 0: s.quiet = Game.time                                                              # the last moment somebody was still standing here
	var empty := Game.time - s.quiet
	if s.visited and (empty > 4.0 and s.barracks <= 0 or empty > 25.0 and here):
		s.done = true; s.barracks = 0; for q in s.posts: q.up = false
		for q in s.patrols: q.n = 0
		cleared.emit(s); return
	if Game.time - s.alarm_t < 20.0 and Game.time > s.scramble_t and s.barracks >= 3 and queue.is_empty(): _scramble(s, f, men)
	if world.darkness() > 0.55 and world.soldiers.size() < men_cap: for e in s.guns: if e.id == "static_searchlight" and e.crew == 0 and e.st == "here" and is_instance_valid(e.v) and not e.has("lit") and s.up() > 0: e["lit"] = true; e.crew = 1; _serve(s, e)

## Men pour out of the barracks: crews run to armed vehicles, the rest attack on foot.
func _scramble(s: Site, f: Vector3, men: int) -> void:
	s.scramble_t = Game.time + randf_range(35.0, 60.0); if world.soldiers.size() > men_cap: return
	var foe: Vector3 = s.data.get("foe", s.p); var e := {}
	for q in s.stock: if q.st == "here" and is_instance_valid(q.v) and (q.v as Vehicle).crew_count() == 0 and not (q.v as Vehicle).turrets.is_empty() and q.cls in ["tank", "apc", "mrap", "car", "aa"] and (q.v as Vehicle).global_position.distance_to(f) > 45.0 and (q.v as Vehicle).can_move(): e = q; break
	var start := _hidden(s, f); var n := mini(s.barracks, 5)
	if not e.is_empty() and randf() < 0.6:
		var g := ai.spawn_group(s.fac, "crew3" if e.cls in ["tank", "apc"] else "crew2", start, C.yaw_of(e.p - start)); g.adopt(e.v); g.give({"k": "attack", "p": foe, "r": 30.0}); g.order_board(e.v); s.barracks -= g.members.size(); e.st = "out"; s.groups.append(g); g.note("scrambles to the " + (e.v as Vehicle).def.name); return
	if men > 26: return
	var roles := GROUND.slice(0, n) if s.fac != "guard" else ["leader", "rifleman", "shotgun", "rifleman", "rifleman"].slice(0, n); var g := ai.spawn_group(s.fac, roles, start, C.yaw_of(foe - start), {"k": "attack", "p": foe, "r": 25.0}); s.barracks -= n; s.groups.append(g); g.note("pours out of the barracks of " + s.title())

func _hidden(s: Site, f: Vector3) -> Vector3:
	var best := s.p; var bs := -INF; var eye := f + Vector3(0, 1.6, 0)
	for q: Array in s.loc.slots.get("spawn", []): var p := world.ground(Vector3(q[0], 0, q[1])); var sc := minf(p.distance_to(f), 200.0) + (0.0 if world.sees(eye, p + Vector3(0, 1.2, 0)) else 260.0); if sc > bs: bs = sc; best = p
	return best

# ================================================================ sending help
## Takes a vehicle of one of the wanted classes (or ids) out of the nearest place that still has one, with crew and squad.
## Nothing is made up: no stock or no men, no help. Returns the group on its way, or null.
func dispatch(want: Array, p: Vector3, squad: Array, order: Dictionary, near := 700.0, far := 1e9, fac := "east") -> AIGroup:
	var need := 3 + squad.size(); var eye := focus if focus != Vector3.INF else (Game.player.global_position if is_instance_valid(Game.player) else p); var opts := []
	for s in sites:
		if s.fac != fac or s.done or s.barracks < need: continue
		var dd := C.flat(s.p - p).length(); if dd >= far or C.flat(s.p - eye).length() < near: continue
		for q in s.stock: if q.st == "here" and (q.cls in want or q.id in want) and (not is_instance_valid(q.v) or (q.v as Vehicle).crew_count() == 0 and (q.v as Vehicle).can_move()): opts.append([dd, s, q]); break
	if opts.is_empty(): return null
	opts.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	if VDB.get_def(opts[0][2].id).kind not in ["heli", "plane"] and opts.size() > 1:                    # by road the nearest base is not always the quickest
		opts = opts.slice(0, 4); for o: Array in opts: o[0] = RoadGraph.length(AICrew.plan_route(world, o[1].p, p))
		opts.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	return _send(opts[0][1], opts[0][2], squad, order)

func _send(s: Site, e: Dictionary, squad: Array, order: Dictionary) -> AIGroup:
	var v: Vehicle = e.v if is_instance_valid(e.v) else null; if v == null: v = world.spawn_vehicle(e.id, world.ground(e.p), e.yaw, e.pal); e.v = v
	v.unpark(); v.fuel = maxf(v.fuel, 0.8); var g := ai.crew_vehicle(v, s.fac, order, squad); s.barracks = maxi(0, s.barracks - g.members.size() - (g.passengers.members.size() if g.passengers else 0)); e.st = "out"; e["g"] = g; e["t"] = Game.time; s.scramble_t = Game.time + 30.0; g.set_meta("from", s.id); g.set_meta("home", e.p); if g.passengers: g.passengers.set_meta("from", s.id)
	if v.kind in ["heli", "plane"]: g.pinned = true; g.give({"k": "rtb", "p": e.p}, false)          # aircraft really fly the whole way, there and back
	return g

## A squad on foot from the nearest barracks.
func dispatch_foot(p: Vector3, squad: Array, order: Dictionary, near := 250.0, far := 1600.0, fac := "east") -> AIGroup:
	var best: Site = null; var bd := far
	for s in sites: if s.fac == fac and not s.done and s.barracks >= squad.size(): var dd := C.flat(s.p - p).length(); if dd < bd and dd > near: bd = dd; best = s
	if best == null: return null
	var a := _hidden(best, p); best.barracks -= squad.size(); var g := ai.spawn_group(best.fac, squad, a, C.yaw_of(p - a), order); g.set_meta("from", best.id); return g

## Mortars and howitzers of `fac` in reach of `p` get their crews even when nobody is near them.
func ready_guns(p: Vector3, fac := "east", at_most := 2, heavy := false) -> int:
	var n := 0; var l: Array[Site] = []; var ids := ["static_mortar", "static_howitzer"] if heavy else ["static_mortar"]; for s in sites: if s.fac == fac and not s.done: for e in s.guns: if e.id in ids and e.st == "here" and e.crew > 0: l.append(s); break
	l.sort_custom(func(a: Site, b: Site) -> bool: return a.p.distance_squared_to(p) < b.p.distance_squared_to(p))
	for s in l:
		if n >= at_most: break
		var hit := false
		for e in s.guns:
			if e.id not in ids or e.st != "here" or e.crew <= 0: continue
			var dd := C.flat((e.p as Vector3) - p).length(); if dd < (120.0 if e.id == "static_mortar" else 900.0) or dd > (3080.0 if e.id == "static_mortar" else 11000.0): continue
			if not is_instance_valid(e.v): e.v = world.spawn_vehicle(e.id, Vector3(e.p.x, maxf(e.p.y, world.height_at(e.p.x, e.p.z)), e.p.z), e.yaw, e.pal); (e.v as Vehicle).set_meta("site", s.id)
			if (e.v as Vehicle).crew_count() == 0: _serve(s, e)
			hit = true
		if hit: n += 1; if s.p not in ai.keep: ai.keep.append(s.p)
	return n
