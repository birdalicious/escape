class_name EscapeMode
extends GameMode
## The great escape: a locked cell and a few guards, somebody out on the road with a map, question marks that may hold
## guns, vehicles or friends, a radio mast to call for help, and a helicopter home. Heat (heat.gd) decides what they send.

const DEAL := [                                                                  # Cosy, Regular, Tough, Milsim
	{"ground": 1, "tower": 1, "patrol": 0, "barracks": 0, "pistol": 2, "bandages": 6, "see": 1.7, "road": 3, "army": 0.7},
	{"ground": 2, "tower": 2, "patrol": 2, "barracks": 2, "pistol": 1, "bandages": 4, "see": 1.0, "road": 4, "army": 0.85},
	{"ground": 3, "tower": 2, "patrol": 3, "barracks": 4, "pistol": 0, "bandages": 2, "see": 0.8, "road": 4, "army": 1.0},
	{"ground": 4, "tower": 2, "patrol": 3, "barracks": 6, "pistol": 0, "bandages": 1, "see": 0.6, "road": 5, "army": 1.15}]
const MARKED := ["mortar", "depot_ammo", "depot_vehicle", "comms", "camp", "base_minor", "base_major", "airfield", "radar", "harbour", "prison"]
const ICON := {"mortar": "mortar", "depot_ammo": "ammo", "depot_vehicle": "wheel", "comms": "mast", "camp": "tent", "base_minor": "flag", "base_major": "crown", "airfield": "plane", "radar": "radar", "harbour": "boat", "prison": "lock"}
const CRIMES := ["excessive wobbling", "feeding the tank", "laughing at a general", "bouncing without a permit", "parking on an admiral", "unlicensed jiggling", "impersonating a pudding", "having opinions about soup"]
const THANKS := ["You took your time!", "I was about to do that myself.", "Freedom! Which way is lunch?", "My hero. Please never do that again.", "Is this the queue for escaping?", "I knew keeping quiet would pay off."]
const CLOSE := 750.0                              # the helicopter comes when you are this near the landing zone

var gr: Garrisons; var heat: Heat; var rng := RandomNumberGenerator.new(); var diff := 1; var deal := {}
var home: Garrisons.Site; var block := -1; var cell := 0; var cell_p := Vector3.ZERO
var stage := "cell"; var stage_t := 0.0; var over := false; var won := false; var t0 := 0.0
var loud := false; var out := false; var rollcall := 0.0; var sus := {}; var eye := 0.0; var eye_from: Soldier; var naps: Array[Soldier] = []; var siren: AudioStreamPlayer3D; var siren_t := 0.0
var inmates: Array[Dictionary] = []               # {o, b: building, i: cell, site}
var has_map := false; var maps := 0; var hint := ""; var hint_t := 0.0; var has_radio := false; var road: AIGroup; var been := {}; var desks := {}; var chatter: Array = []
var lz := {}; var lift: Vehicle; var lift_g: AIGroup; var lift_t := 0.0; var lift_n := 0; var aboard_t := 0.0; var board_t := 0.0; var heir: Soldier
var st := {"kills": 0, "mate_kills": 0, "bonks": 0, "sites": 0, "wrecks": 0, "freed": 0, "deaths": 0, "lifts": 0, "foot": 0.0, "ride": 0.0, "air": 0.0, "rides": {}, "silent": true}
var _t := 0.0; var _n := 0; var _at := Vector3.INF; var _edge := 0.0

# ================================================================ setting the stage
func begin(w: World, o: Dictionary) -> void:
	super.begin(w, o); rng.seed = int(o.get("seed", randi())); diff = clampi(Game.settings.difficulty, 0, 3); deal = DEAL[diff]; t0 = Game.time
	var jails := w.locations_of("prison"); if jails.is_empty(): push_error("no prison on this map"); Game.to_menu(); return
	var j: Dictionary = jails[rng.randi() % jails.size()]; for l: Dictionary in jails: if l.id == o.get("prison", ""): j = l
	w.side_of = {"guer": C.Side.WEST}; gr = Garrisons.new(); gr.name = "Garrisons"; gr.strength = deal.army; add_child(gr); var friends := _rebel_camps(j)
	gr.setup(w, func(l: Dictionary) -> String: return _holder(l, j, friends), rng.randi_range(1, 1 << 30)); gr.woke.connect(_on_woke); gr.folded.connect(_on_folded); gr.cleared.connect(_on_cleared)
	home = gr.site(j.id); block = _block(home); _thin_out(home)
	heat = Heat.new(); heat.name = "Heat"; add_child(heat); heat.setup(w, gr, squad); heat.radio.connect(_on_radio); heat.level_changed.connect(_on_heat); w.soldier_died.connect(_on_kill)
	lock_cells(block); w.structs.flush(home.p); cell = rng.randi_range(0, 3); cell_p = cell_pos(block, cell)
	var s := enter("prisoner", "prisoner", cell_p + Vector3(0, 0.05, 0), _to_door(block, cell)); s.captive = true; s.inv.add("item_spoon"); s.inv.add("item_bandage", int(deal.bandages)); _at = s.global_position
	if int(deal.pistol) > 0: var c := Crate.create("pile", _under_bed(), rng.randf() * TAU); c.cargo.title = "Under your mattress"; var g := Firearm.new("pistol_pm"); g.load_mag(g.def.mags[0]); c.cargo.add_weapon(g); c.cargo.add_item(g.def.mags[0], int(deal.pistol))
	var free := [0, 1, 2, 3, 4, 5]; free.erase(cell); free.sort_custom(func(a: int, b: int) -> bool: return absi(a - cell) < absi(b - cell)); for i in clampi(int(o.get("friends", 1)), 0, 3): _inmate(home, block, free[i])
	gr.flush(home.p); road = _road_party(); _set_stage("cell"); Sfx.music(""); if world.ambience: world.ambience.war = true
	pc.black = 1.0
	pc.hud.banner(home.title(), "Day %d. Locked up for %s." % [rng.randi_range(12, 900), CRIMES[rng.randi() % CRIMES.size()]], "lock", UIKit.ACCENT, 7.0)

func _rebel_camps(j: Dictionary) -> Array:
	var l := world.locations_of("camp").filter(func(q: Dictionary) -> bool: return Vector2(q.x - j.x, q.z - j.z).length() > 1300.0); var r := []
	for i in mini(3, l.size()): var q: Dictionary = l[rng.randi() % l.size()]; l.erase(q); r.append(q.id)
	return r

## Who holds what: guards the prisons, the army everything military and part of the towns, rebels a few camps.
func _holder(l: Dictionary, j: Dictionary, friends: Array) -> String:
	if l.kind == "prison": return "guard"
	if l.id in friends: return "guer"
	if l.kind in Garrisons.MILITARY: return "east"
	if l.kind != "town" or Vector2(l.x - j.x, l.z - j.z).length() < 900.0: return ""
	return "east" if rng.randf() < {"city": 1.0, "town": 1.0, "village": 0.5}.get(l.size, 0.25) else ""

## A small prison with a few guards. One of them has the keys and walks up and down past the cells.
func _thin_out(s: Garrisons.Site) -> void:
	var left := {"ground": int(deal.ground), "tower": int(deal.tower)}; var keep_: Array[Dictionary] = []
	for q in s.posts:
		if left.get(q.post, 0) <= 0: continue
		left[q.post] -= 1; keep_.append(q)
	var loops := s.patrols.duplicate(); s.posts = keep_; s.patrols.clear(); s.barracks = int(deal.barracks)
	if int(deal.patrol) > 0 and not loops.is_empty(): loops[0].n = int(deal.patrol); s.patrols.append(loops[0])
	if block >= 0: var x: Transform3D = world.structs.items[block].x; s.patrols.append({"pts": [x * Vector3(0, 0.1, -6.9), x * Vector3(0, 0.1, 6.4)], "n": 1, "pause": 17.0, "indoor": true})

## A few soldiers on the nearest road. Their officer carries what you need.
func _road_party() -> AIGroup:
	var best := []; var bs := INF
	for i in 48:
		var r := world.roads.nearest(home.p + C.dir_from(i * TAU / 48.0, 0.0) * (520.0 + 90.0 * (i % 4)), 260.0); if r.is_empty(): continue
		var a := world.ground(Vector3(r.p.x, 0, r.p.y)); var dd := C.flat(a - home.p).length(); if dd < 400.0 or dd > 950.0: continue
		var q := world.roads.nearest(a + C.dir_from(rng.randf() * TAU, 0.0) * 260.0, 260.0); if q.is_empty(): continue
		var b := world.ground(Vector3(q.p.x, 0, q.p.y)); var sc := absf(dd - 620.0) + 2.0 * maxf(0.0, 150.0 - C.flat(a - b).length()) + (500.0 if C.flat(b - home.p).length() < 330.0 else 0.0) + rng.randf() * 120.0
		if sc < bs: bs = sc; best = [a, b]
	if best.is_empty(): var a := world.ground(home.p + Vector3(560, 0, 0)); best = [a, world.ground(a + Vector3(0, 0, 200))]
	var team := ["officer", "rifleman", "autorifle", "rifleman", "medic"].slice(0, int(deal.road)); var g: AIGroup = world.ai.spawn_group("east", team, world.room(best[0]), C.yaw_of(best[1] - best[0]), {"k": "patrol", "pts": best, "i": 1, "pause": 40.0}); return g

# ================================================================ cells
func _block(s: Garrisons.Site) -> int:
	for id in world.structs.near(s.p, s.r): if world.structs.items[id].type == "prison_block": return id
	return -1

func cell_pos(b: int, i: int) -> Vector3: return world.structs.marks(b, "pos")[i].origin
func _to_door(b: int, i: int) -> float: var x: Transform3D = world.structs.items[b].x; var l := x.affine_inverse() * cell_pos(b, i); return C.yaw_of(x * Vector3(0, l.y, l.z + 0.9) - cell_pos(b, i))
func _under_bed() -> Vector3: var x: Transform3D = world.structs.items[block].x; var l := x.affine_inverse() * cell_p; return x * Vector3(l.x + signf(l.x) * 0.75, l.y, l.z - 0.7)
func door_open(b: int, i: int) -> bool: return world.structs.state.get("%d:door_%d" % [b, i + 1], false)

func lock_cells(b: int) -> void:
	for i in 6: if not door_open(b, i): world.structs.state["%d:door_%d:lock" % [b, i + 1]] = true
	if world.structs.live.has(b): for d: Door in world.structs.live[b].doors: d.locked = world.structs.state.get(d.key + ":lock", false)

func _inmate(site: Garrisons.Site, b: int, i: int) -> Soldier:
	var p := cell_pos(b, i); var yaw := _to_door(b, i); var o := world.spawn_soldier("prisoner", "prisoner", p + Vector3(0, 0.05, 0), yaw); o.captive = true
	world.ai.make_group([o], {"k": "stay", "p": p, "r": 1.0, "posts": [{"p": p, "yaw": yaw}]}); inmates.append({"o": o, "b": b, "i": i, "site": site}); return o

func in_cell(o: Soldier) -> int:
	if block < 0: return -1
	for i in 6: if C.flat(o.global_position - cell_pos(block, i)).length() < 1.75 and not door_open(block, i): return i
	return -1

## Whoever finds his door open joins the squad.
func _release() -> void:
	for k in range(inmates.size() - 1, -1, -1):
		var e := inmates[k]; var o: Soldier = e.o if is_instance_valid(e.o) else null
		if o == null or o.dead: inmates.remove_at(k); continue
		if not door_open(e.b, e.i) or o.global_position.distance_to(pc.s.global_position) > 16.0 or pc.s.dead: continue
		inmates.remove_at(k); pc.recruit(o); o.captive = pc.s.captive; st.freed += 1; pc.hud.say(o.display_name, THANKS[randi() % THANKS.size()], UIKit.INFO, 4.0); o.say("celebrate", 1.0)
		var s: Garrisons.Site = e.site; if s != home: s.data["inmates"] = int(s.data.get("inmates", 1)) - 1

# ================================================================ the squad
## Everybody on the run, the player first.
func squad() -> Array[Soldier]:
	var l: Array[Soldier] = []; var s := pc.s if pc else null; if s == null or not is_instance_valid(s): return l
	if not s.dead: l.append(s)
	if s.group is AIGroup: for o in (s.group as AIGroup).members: if o != s and is_instance_valid(o) and not o.dead: l.append(o)
	return l

func map_allowed() -> bool: return has_map

# ================================================================ clockwork
func _physics_process(dt: float) -> void:
	if world == null or pc == null or pc.s == null or over or gr == null: return
	_t -= dt; if _t > 0.0: return
	_t = 0.2; _n += 1; var s := pc.s; if s.dead: return
	_watch(0.2); _release(); _progress(); _lift(); _border(); if over: return
	if _n % 3 == 0: _items(); _discover()
	if siren and Game.time > siren_t: siren.queue_free(); siren = null
	if rollcall > 0.0 and Game.time > rollcall: _roll_call()
	var d := C.flat(s.global_position - _at).length() if _at != Vector3.INF else 0.0; _at = s.global_position; var v := s.vehicle as Vehicle
	if d < 90.0: st[("air" if v.kind in ["heli", "plane"] else "ride") if v else "foot"] += d
	if v and v.kind != "static": st.rides[v.id] = true

func _set_stage(n: String) -> void:
	if stage == n and stage_t > 0.0: return
	stage = n; stage_t = Game.time; hint_t = 0.0; if n != "cell": Sfx.ui("task_new", -6.0)

func _progress() -> void:
	var p := pc.s.global_position
	match stage:
		"cell": if C.flat(p - cell_p).length() > 2.3 or door_open(block, cell): _set_stage("prison")
		"prison": if C.flat(p - home.p).length() > home.r + 45.0: _got_out()
		"map":
			if has_map: _set_stage("marks")
			elif Game.time > hint_t: hint_t = Game.time + 25.0; hint = _map_hint()
		"marks", "lz": if out and not heat.on: heat.on = true

func _got_out() -> void:
	out = true; for o in squad(): o.captive = false
	heat.on = true; if loud: heat.seen(pc.s.global_position)
	else: rollcall = Game.time + randf_range(170.0, 300.0) / heat.pace; pc.hud.banner("Out!", "Nobody has noticed. Yet.", "exit", UIKit.GOOD)
	_set_stage("marks" if has_map else "map")

func _roll_call() -> void:
	rollcall = 0.0; loud = true; _siren(); var a := randf() * TAU; heat.seen(world.ground(home.p + Vector3(cos(a), 0, sin(a)) * 150.0)); heat.add(4.0); _on_radio(home.title(), "Roll call. We are %d blob%s short. Sound the alarm!" % [squad().size(), "" if squad().size() == 1 else "s"])
	pc.hud.banner("They have counted", "The prison knows you are gone", "clock", UIKit.BAD)

func _map_hint() -> String:
	var best: Soldier = null; var bd := 2600.0; var p := pc.s.global_position
	for o in world.soldiers: if o.side == C.Side.EAST and o.inv.has("item_map"): var dd := o.global_position.distance_to(p) - (900.0 if o.group == road else 0.0); if dd < bd: bd = dd; best = o
	if best == null: return "Officers and patrol leaders carry them."
	var dist := best.global_position.distance_to(p); return "Officers carry them. One is %s to the %s." % ["very close," if dist < 120.0 else "about %d m away" % (roundi(dist / 100.0) * 100), C.compass_word(C.bearing(p, best.global_position))]

# ================================================================ behaving like a prisoner
## Guards do not mind a prisoner in his cell. Anywhere else they need a moment to believe what they see.
func _watch(dt: float) -> void:
	if loud or stage not in ["cell", "prison"]: eye = move_toward(eye, 0.0, dt); return
	if not pc.s.captive: _alarm(pc.s.global_position); return                                   # somebody has been shot at
	for i in range(naps.size() - 1, -1, -1):
		var o: Soldier = naps[i] if is_instance_valid(naps[i]) else null; var gone := o == null or o.dead; if gone: naps.remove_at(i); continue
		if o.able(): naps.remove_at(i); _alarm(o.global_position, o); return                      # woke up with a headache
	var bad := {}; for o in squad(): var w := _wrong(o); if w > 0.0 and o.captive: bad[o] = w
	var near := world.soldiers_near(home.p, 130.0); var down: Array[Soldier] = []; for g in near: if g.side == C.Side.EAST and (g.dead or g.unconscious): down.append(g)
	var top := 0.0; eye_from = null
	for g in near:
		if g.side != C.Side.EAST or not g.able() or g.asleep: continue
		var k := g.get_instance_id(); var up := 0.0; var at := Vector3.INF
		for o: Soldier in bad: var r: float = _notice(g, o.center(), bad[o]); if r > up: up = r; at = o.center()
		for o in down: if o.global_position.distance_to(g.global_position) < 30.0: var r := _notice(g, Interact.body_pos(o) + Vector3(0, 0.25, 0), 0.55); if r > up: up = r; at = o.global_position
		var now := clampf(float(sus.get(k, 0.0)) + (up if up > 0.0 else -0.2) * dt, 0.0, 1.0); sus[k] = now
		if up > 0.0 and now > 0.2 and g.brain is AIBrain: var b := g.brain as AIBrain; b.face = at; b.glance_until = Game.time + 1.5; g.say("alert", 0.12)
		if now >= 1.0: _alarm(at, g); return
		if now > top: top = now; eye_from = g
	eye = top

## How odd this prisoner looks: 0 = where he belongs.
func _wrong(o: Soldier) -> float:
	var armed := o.hands_state == "weapon"
	if in_cell(o) >= 0: return 0.45 if String(o.task.get("label", "")).begins_with("Spoon") else (0.6 if armed else 0.0)
	var w: float = [1.0, 0.7, 0.4][o.stance] * (1.5 if armed else 1.0); return w if world.structs.building_at(o.global_position) >= 0 else w * _shown(o)

## Darkness hides, a searchlight does the opposite.
func _shown(o: Soldier) -> float:
	var dark := world.darkness(); if dark < 0.05: return 1.0
	var glare := world.lit(o.center()); return lerpf(1.0 - 0.55 * dark, 1.6, glare)

func _notice(g: Soldier, p: Vector3, w: float) -> float:
	var e := g.eye_pos(); var v := p - e; var d := v.length(); if d > 75.0: return 0.0
	var f := C.dir_from(g.look_yaw, 0.0).dot(C.flat(v).normalized()); var k := 1.0 if f > 0.5 else (0.35 if f > 0.1 else 0.0); if d < 2.0 and f > -0.25: k = maxf(k, 0.6)
	if k <= 0.0 or not world.sees(e, p): return 0.0
	return w * k / (lerpf(0.55, 3.2, clampf((d - 5.0) / 55.0, 0.0, 1.0)) * float(deal.see))

func _alarm(p: Vector3, who: Soldier = null) -> void:
	if loud: return
	loud = true; eye = 0.0; st.silent = false; home.alarm_t = Game.time; _siren(); if who: who.say("contact", 1.0)
	for o in squad(): o.captive = false
	for g: AIGroup in world.ai.groups:
		if not g.alive() or g.side != C.Side.EAST or g.center.distance_to(home.p) > 260.0: continue
		for o in squad(): if o.global_position.distance_to(p) < 30.0: g.informed(o, o.global_position, null)
		if g.center.distance_to(p) < 130.0: g.alarm()
	heat.on = true; heat.seen(p, who.group as AIGroup if who else null); heat.add(6.0); pc.hud.banner("ALARM!", "The whole prison is looking for you", "surrender", UIKit.BAD); Sfx.music("escape", -9.0)

func _siren() -> void:
	siren_t = Game.time + 95.0; if siren or not Sfx.has("alarm_loop"): return
	var n := Node3D.new(); n.position = home.p + Vector3(0, 9, 0); world.add_child(n); siren = Sfx.loop("alarm_loop", n, 4.0, 1400.0); siren.tree_exited.connect(n.queue_free)

func on_bonk(_s: Soldier, o: Soldier) -> void: st.bonks += 1; naps.append(o); st["bonked"] = true

# ================================================================ maps, papers, radios
func _items() -> void:
	var m := 0; var paper := false; var r := false
	for o in squad(): m += o.inv.count("item_map"); r = r or o.inv.has("item_radio"); if o.inv.has("item_documents"): o.inv.remove("item_documents", 9); paper = true
	has_map = m > 0; if m > maps: _got_map()
	maps = m; if paper: var n := learn(pc.s.global_position, INF, 4); if n > 0: pc.hud.banner("Secret papers", "%d places are no secret any more" % n, "papers"); Sfx.ui("task_done", -4.0)
	if r and not has_radio: pc.hud.note("You can listen to their radio now", "radio", UIKit.GOOD, 5.0)
	has_radio = r

func _got_map() -> void:
	var first: bool = not st.has("map_t"); if first: st["map_t"] = Game.time - t0
	var n := reveal(pc.s.global_position, 5600.0 if first else 4200.0); Sfx.ui("task_done", -4.0)
	if first: pc.hud.banner("You have a map!", "%d question marks. Press %s to look." % [n, Game.key_name("map")], "map", UIKit.GOOD, 6.0)
	elif n > 0: pc.hud.note("%d new question marks on the map" % n, "map", UIKit.GOOD, 5.0)

## Question marks: something is there, but what?
func reveal(p: Vector3, r: float) -> int:
	var n := 0; for s in gr.sites: if s.kind in MARKED and s != home and not s.known and C.flat(s.p - p).length() < r: s.known = true; n += 1
	return n

## The nearest `n` places within `r` lose their question mark.
func learn(p: Vector3, r: float, n: int) -> int:
	var l: Array = gr.sites.filter(func(s: Garrisons.Site) -> bool: return s.kind in MARKED and s != home and not s.seen and C.flat(s.p - p).length() < r); l.sort_custom(func(a: Garrisons.Site, b: Garrisons.Site) -> bool: return a.p.distance_squared_to(p) < b.p.distance_squared_to(p))
	l = l.slice(0, n); for s: Garrisons.Site in l: s.known = true; s.seen = true
	return l.size()

## You see for yourself what a place is, close by or through good glass.
func _discover() -> void:
	var s := pc.s; var p := s.global_position; var glass: bool = pc.binoc or pc.view in ["scope", "optic"]; var e := pc.cam.global_position; var dir := -pc.cam.global_basis.z
	for q in gr.sites:
		var d := C.flat(q.p - p).length(); if d > 1100.0: continue
		if q.kind in MARKED and not q.seen:
			var look := d < maxf(q.r + 130.0, 230.0); if not look and glass: var top := q.p + Vector3(0, 7, 0); look = dir.angle_to(top - e) < 0.10 and world.sees(e, top)
			if look: q.seen = true; q.known = true; if q != home: pc.hud.note("%s: %s" % [q.title(), Garrisons.KIND_NAMES.get(q.kind, q.kind).to_lower()], ICON.get(q.kind, "flag"), UIKit.PAPER, 5.0)
		if d < q.r + 60.0 and not been.has(q.id) and q != home:
			been[q.id] = true
			if q.side == C.Side.WEST and q.fac != "": pc.hud.banner(q.title(), "Rebels! They hate the army too. Some may join you.", "wave", UIKit.GOOD, 6.0); Sfx.ui("task_done", -6.0)
			elif q.loc.get("name", "") != "": pc.hud.note(q.title(), "house" if q.kind == "town" else ICON.get(q.kind, "flag"), UIKit.PAPER, 4.0)

func _on_cleared(s: Garrisons.Site) -> void:
	if s.side != C.Side.EAST or s.kind == "roadblock" and not s.visited: return
	s.known = true; s.seen = true; if s != home: st.sites += 1
	pc.hud.banner("%s is yours" % s.title(), _spoils(s), "check", UIKit.GOOD, 5.5); Sfx.ui("task_done", -2.0)

func _spoils(s: Garrisons.Site) -> String:
	var v := 0; for e in s.stock + s.guns: if e.st == "here" and e.id not in ["static_searchlight"]: v += 1
	var l := []; if v > 0: l.append("%d vehicle%s or gun%s" % [v, "" if v == 1 else "s", "" if v == 1 else "s"])
	if not s.boxes.is_empty(): l.append("%d crate%s" % [s.boxes.size(), "" if s.boxes.size() == 1 else "s"])
	return "Help yourself: " + " and ".join(l) if not l.is_empty() else "Nobody left to argue"

# ================================================================ places that need more than guards
func _on_woke(s: Garrisons.Site) -> void:
	if s.kind in ["comms", "radar"] and not desks.has(s.id):
		for id in world.structs.near(s.p, s.r + 12.0): var m := world.structs.marks(id, "terminal"); if not m.is_empty() and not desks.has(s.id): desks[s.id] = Terminal.create(s, m[0]); (desks[s.id] as Terminal).read = s.data.get("read", false)
	if s.kind == "prison" and s != home:
		var b := _block(s); if b < 0: return
		var n: int = s.data.get("inmates", -1); if n < 0: n = rng.randi_range(1, 3); s.data["inmates"] = n
		lock_cells(b); var k := 0; for i in 6: if k < n and not door_open(b, i): _inmate(s, b, i); k += 1

func _on_folded(s: Garrisons.Site) -> void:
	if desks.has(s.id): (desks[s.id] as Node).queue_free(); desks.erase(s.id)
	for k in range(inmates.size() - 1, -1, -1): if inmates[k].site == s and s != home: if is_instance_valid(inmates[k].o): (inmates[k].o as Node).queue_free(); inmates.remove_at(k)

func terminal_actions(s: Soldier, t: Terminal) -> Array:
	return [Interact.act("call", "Call for help", "radio", func() -> void: s.start_task("Calling for help", 16.0, func() -> void: call_help(t.site), {"still": true, "sound": "radio"}), lz.is_empty(), "help is on its way"),
		Interact.act("read", "Read what they know", "papers", func() -> void: s.start_task("Reading their mail", 5.0, func() -> void: _read(t), {"still": true}), not t.read, "you have read it all")]

func _read(t: Terminal) -> void:
	t.read = true; t.site.data["read"] = true; var n := learn(t.site.p, 4200.0, 99); pc.hud.banner("Their mail", "%d places are no secret any more" % n if n > 0 else "Mostly complaints about the soup", "papers"); Sfx.ui("task_done", -4.0)

## A taken depot or airfield serves you as it served them.
func service_at(p: Vector3, what: String) -> bool:
	for s in gr.sites: if s.done and s.kind in {"repair": ["depot_vehicle", "airfield", "base_major", "base_minor"], "ammo": ["depot_ammo", "airfield", "base_major", "base_minor"], "fuel": ["depot_vehicle", "airfield", "harbour", "base_major"]}.get(what, []) and C.flat(s.p - p).length() < s.r + 30.0: return true
	return false

# ================================================================ the way home
func call_help(from: Garrisons.Site) -> void:
	if not lz.is_empty(): return
	st["call_t"] = Game.time - t0; _pick_lz(from.p, 1200.0); heat.add(14.0); heat.seen(from.p); _say_home("We hear you! Get to %s. Bring everybody. Bring snacks." % lz.name)
	pc.hud.banner("Help is coming", "Get to %s, %s" % [lz.name, _way(lz.p)], "heli", UIKit.GOOD, 7.0); _set_stage("lz")

func _say_home(t: String) -> void: pc.hud.say("Auntie Wobble", t, UIKit.GOOD, 7.0); Sfx.ui("radio_beep", -4.0); chatter.append([Game.time, "Auntie Wobble", t])

func _way(p: Vector3) -> String:
	var d := C.flat(p - pc.s.global_position).length(); return "%s to the %s" % ["%.1f km" % (d / 1000.0) if d > 950.0 else "%d m" % (roundi(d / 50.0) * 50), C.compass_word(C.bearing(pc.s.global_position, p))]

const FIELDS := ["Butterscotch", "Crumpet", "Dumpling", "Gherkin", "Meringue", "Parsnip", "Rhubarb", "Trifle", "Toffee", "Strudel"]
## How much of theirs could shoot at something in the air there.
func _threat(p: Vector3, r: float) -> float:
	var t := 0.0
	for s in gr.sites:
		if s.side != C.Side.EAST or s.done or s.fac == "": continue
		var d := maxf(0.0, C.flat(s.p - p).length() - s.r); if d < r: t += (1.0 - d / r) * (3.0 if s.kind in ["base_major", "base_minor", "airfield", "radar", "depot_ammo", "depot_vehicle", "harbour"] else (1.6 if s.kind in ["comms", "mortar", "prison", "camp"] else 1.0))
	return t

const FLAK := {"static_aa": [2600.0, 1.0], "static_hmg": [1200.0, 0.35], "static_hmg_east": [1200.0, 0.35], "static_gmg": [700.0, 0.2]}
## How many guns could see a helicopter there; a hill in between hides it.
func _flak(p: Vector3, up: float) -> float:
	var a := Vector3(p.x, world.data.height(p.x, p.z) + up, p.z); var n := 0.0
	for s in gr.sites:
		if s.side != C.Side.EAST or s.done or C.flat(s.p - p).length() > 3200.0: continue
		for e: Dictionary in s.guns:
			if not FLAK.has(e.id) or e.st != "here": continue
			var r: float = FLAK[e.id][0]; var b: Vector3 = e.p + Vector3(0, 2.0, 0); var d := b.distance_to(a); if d > r: continue
			var hidden := false; var k := int(d / 70.0) + 1
			for i in range(1, k): var q := b.lerp(a, float(i) / k); if world.data.height(q.x, q.z) > q.y: hidden = true; break
			if not hidden: n += (1.0 - d / r * 0.5) * float(FLAK[e.id][1])
	return n

## The quietest way in from outside: [direction from the landing zone, threat along it].
func _lane(p: Vector3) -> Array:
	var best := [Vector3.FORWARD, INF]
	for k in 16:
		var d := C.dir_from(k * TAU / 16.0, 0.0); var t := 0.0; for i in range(1, 6): t += (_threat(p + d * 600.0 * i, 950.0) + _flak(p + d * 600.0 * i, 70.0) * 1.5) * (1.4 - i * 0.18)
		if t < best[1]: best = [d, t]
	return best

## A named landing zone or an open field: as far from trouble as can be had, but not at the other end of the country.
func _pick_lz(p: Vector3, least: float) -> void:
	var l := []; for q: Dictionary in world.locations_of("extraction"): if q.name != lz.get("name", ""): l.append([q.name, world.ground(Vector3(q.x, 0, q.z)), 0.7])
	var fields := FIELDS.duplicate(); var n := 0
	for i in 300:
		if n >= 26: break
		var q := world.ground(p + C.dir_from(rng.randf() * TAU, 0.0) * rng.randf_range(least, 3000.0))
		if not world.data.inside(q.x, q.z, 500.0) or q.y < 1.0 or world.water_depth(q) > -0.3 or world.data.forest(q.x, q.z) > 0.02 or world.data.road_dist(q.x, q.z) < 25.0 or world.data.normal(q.x, q.z, 10.0).y < 0.985 or not world.structs.near(q, 45.0).is_empty(): continue
		n += 1; l.append(["LZ " + String(fields[n % fields.size()]), q, 0.0])
	var best := []; var bs := INF
	for e: Array in l:
		var d := C.flat((e[1] as Vector3) - p).length(); if d < least or d > 6000.0: continue
		var sc: float = _threat(e[1], 1500.0) * 1.6 + d / 800.0 - float(e[2]) + rng.randf() * 1.3; if sc > bs: continue
		sc += _flak(e[1], 12.0) * 5.0 + _flak(e[1], 50.0) * 2.5; if sc > bs: continue
		sc += float(_lane(e[1])[1]) * 0.5; if sc < bs: bs = sc; best = e
	lz = {"name": best[0] if best else "the open field", "p": best[1] if best else world.room(p + Vector3(least, 0, 0))}

func _lift() -> void:
	if lz.is_empty(): return
	var s := pc.s; var d := C.flat(s.global_position - (lz.p as Vector3)).length()
	if lift and (not is_instance_valid(lift) or lift.wrecked or lift.driver() == null or not lift.driver().able()): _lost_lift()
	if lift == null:
		if d < CLOSE and Game.time > lift_t: _send_lift()
		return
	if stage == "fly":
		if s.vehicle != lift: _set_stage("board" if lift.altitude() < 4.0 else "lz"); return
		if lift.altitude() > 18.0 and C.flat(lift.global_position - (lz.p as Vector3)).length() > 700.0: _finish(true)
		return
	var down := lift.altitude() < 1.6 and lift.linear_velocity.length() < 1.2; if down and stage == "wait": _set_stage("board"); _say_home("We are down! Get in, get in, get in!")
	if stage != "board": return
	var late: Array[Soldier] = []; for o in squad(): if o != s and o.vehicle != lift and o.able() and o.global_position.distance_to(lift.global_position) < 220.0: late.append(o)
	if d < 90.0 and not late.is_empty() and Game.time > board_t and s.group is AIGroup: board_t = Game.time + 9.0; (s.group as AIGroup).order_board(lift)
	if s.vehicle != lift: aboard_t = 0.0; return
	aboard_t += 0.2; if late.is_empty() and aboard_t > 2.0 or aboard_t > 45.0: take_off()

func take_off() -> void:
	if lift_g and lift_g.alive() and not lift_g.order().is_empty(): lift_g.order()["go"] = true
	_set_stage("fly"); _say_home("Everybody hold on to something that is not a lever.")

func _send_lift() -> void:
	var p: Vector3 = lz.p; var a := p + (_lane(p)[0] as Vector3) * 3000.0; a.y = maxf(world.height_at(a.x, a.z), 0.0) + 95.0; lift_n += 1; st.lifts = lift_n; var yaw := C.yaw_of(p - a)
	lift = world.spawn_vehicle("heli_transport_west", a, yaw, "west"); lift_g = world.ai.crew_vehicle(lift, "west", {"k": "pickup", "p": p, "agl": 24.0}); lift_g.pinned = true; lift_g.give({"k": "move", "p": a}, false); Sandbox.launch(lift, yaw, 45.0)
	_say_home("Two minutes out, coming from the %s. Keep that field tidy!" % C.compass_word(C.bearing(p, a))); _set_stage("wait")

func _lost_lift() -> void:
	lift = null; lift_g = null; aboard_t = 0.0; lift_t = Game.time + 140.0; if lift_n >= 2: _pick_lz(lz.p, 900.0)
	_say_home("They got our helicopter! Hang on, we have another one. Get to %s." % lz.name); pc.hud.banner("Helicopter lost", "The next one comes to %s in a few minutes" % lz.name, "heli", UIKit.BAD, 6.0); Sfx.ui("task_fail", -4.0); _set_stage("lz")

func ride_actions(v: Vehicle) -> Array:
	return [Interact.act("go", "Go, go, go!", "heli", take_off)] if v == lift and stage == "board" else []

## The edge of the world: free to fly over, not to walk over.
func _border() -> void:
	var s := pc.s; var p := s.global_position; var past := maxf(absf(p.x), absf(p.z)) - world.data.half; if past < -320.0: return
	var v := s.vehicle as Vehicle; var fly := v != null and v.kind in ["heli", "plane"] and v.altitude() > 4.0; _edge -= 0.2
	if fly and v != lift:
		if past > -40.0: st["flew"] = v.def.name; _finish(true)
		elif _edge <= 0.0: _edge = 20.0; pc.hud.note("The border!", "flag", UIKit.GOOD)
		return
	if v != null and v == lift: return
	if past > -250.0 and _edge <= 0.0: _edge = 14.0; pc.hud.note("Nothing but cold water that way" if world.height_at(p.x, p.z) < 0.5 else "The border. Mines everywhere. You need wings to cross it.", "cease", UIKit.BAD, 5.0)
	if past > -130.0 and world.height_at(p.x, p.z) > 0.5 and randf() < 0.18: Ballistics.explode(world.ground(p + C.dir_from(randf() * TAU, 0.0) * randf_range(5.0, 14.0) * (1.0 if past < -80.0 else 0.4)), "frag", null)
	if past <= -30.0: return
	var m := world.data.half - 32.0; var q := Vector3(clampf(p.x, -m, m), p.y, clampf(p.z, -m, m))
	if v: v.global_position = q; v.linear_velocity = Vector3.ZERO
	else: s.global_position = q

# ================================================================ dying, and how it ends
func on_player_died(_killer: Soldier) -> void:
	st.deaths += 1; heir = _heir(); if heir == null: get_tree().create_timer(5.5).timeout.connect(func() -> void: if not over and is_instance_valid(pc.s) and pc.s.dead: _finish(false))

func _heir() -> Soldier:
	var best: Soldier = null; var bs := INF
	for o in squad(): if o != pc.s: var sc := o.global_position.distance_to(pc.s.global_position) + (4000.0 if not o.able() else 0.0); if sc < bs: bs = sc; best = o
	return best

func respawn_hint() -> String:
	heir = _heir(); return "%s: carry on as %s" % [Game.key_name("jump"), heir.display_name] if heir else ("%s: the end" % Game.key_name("jump"))

func on_respawn_key() -> void:
	heir = _heir(); if heir: pc.attach(heir); pc.hud.note("You are %s now" % heir.display_name, "person", UIKit.GOOD, 5.0); heir = null
	else: _finish(false)

func _finish(w: bool) -> void:
	if over: return
	over = true; won = w; st["zeus"] = maker.used; st["time"] = Game.time - t0; st["heat"] = heat.peak; st["shells"] = heat.shells; st["squad"] = squad().size(); st["counts"] = heat.count; heat.on = false; pc.locked_input = true; Sfx.music("victory" if w else "defeat", -4.0)
	await get_tree().create_timer(1.6 if w else 0.6).timeout; if not is_inside_tree(): return
	var e := EndScreen.new(self); e.set_meta("sticky", true); pc.open_screen(e); get_tree().paused = true

# ================================================================ what others tell the mode
func _on_kill(v: Soldier, by: Soldier) -> void:
	if by == null or v.side != C.Side.EAST or by.side != C.Side.WEST or by == v: return
	if by == pc.s: st.kills += 1
	elif by in squad(): st.mate_kills += 1

func on_vehicle_lost(v: Vehicle, by: Soldier) -> void:
	heat.vehicle_lost(v, by); if by and by in squad(): st.wrecks += 1

func _on_radio(who: String, text: String) -> void:
	chatter.append([Game.time, who, text]); if not has_radio and pc.s and not pc.s.inv.has("item_radio"): return
	pc.hud.say(who, text, UIKit.BAD, 6.0); Sfx.ui("radio", -8.0)

func _on_heat(now: int, before: int) -> void:
	if now > before: pc.hud.banner(Heat.STAGE[now], ["", "Somebody is looking for you", "They are sending more", "Now they send armour", "Now they send everything", "Every base wants a piece of you"][now], "fire", UIKit.ACCENT if now < 4 else UIKit.BAD, 4.0); Sfx.ui("heat_up", -3.0)
	elif now < before and now <= 2: pc.hud.note("They are calming down: " + Heat.STAGE[now].to_lower(), "fire", UIKit.GOOD)

func pause_actions() -> Array: return super() + [["Start over", func() -> void: Game.start("escape", opts), "swap"]]

## Only friends: whoever stepped into a guard's boots could simply walk out of here.
func may_be(s: Soldier) -> bool: return not s.dead and is_instance_valid(pc.s) and s.side == pc.s.side

## What Zeus can meddle with in here.
func zeus_tools() -> Array:
	var pics := {"foot": ["A squad on foot", "goto"], "truck": ["A truck with men", "wheel"], "car": ["A gun car", "car"], "insert": ["Troops by helicopter", "heli"], "apc": ["An armoured carrier", "tank"], "scout": ["A light gunship", "heli"], "tank": ["A tank", "tank"], "hind": ["An attack helicopter", "heli"], "jet": ["A jet", "plane"], "flak": ["Air defence", "radar"]}; var send: Array[Dictionary] = []
	for q: Dictionary in Heat.WAVES: send.append({"text": pics[q.n][0], "icon": pics[q.n][1], "do": func() -> String: return "On its way from the nearest base" if heat.send(q, pc.s.global_position) else "No base near enough has one left"})
	return [["The escape", [{"text": "Heat", "max": 100.0, "get": func() -> float: return heat.value, "set": func(x: float) -> void: var a := heat.level(); heat.on = heat.on or x > 0.0; heat.value = x; heat.peak = maxf(heat.peak, x); if heat.level() != a: heat.level_changed.emit(heat.level(), a), "show": func(x: float) -> String: return Heat.STAGE[clampi(ceili(x / 20.0), 0, 5)]},
		{"text": "A map in my pocket", "icon": "map", "do": func() -> String: pc.s.inv.add("item_map"); return "You have a map"}, {"text": "All question marks", "icon": "question", "do": func() -> String: return "%d new question marks on the map" % reveal(pc.s.global_position, 1e6)}, {"text": "The name of every place", "icon": "flag", "do": func() -> String: return "%d places are no secret any more" % learn(pc.s.global_position, 1e6, 999)},
		{"text": "The helicopter home lands here", "icon": "heli", "at": _lift_to}]], ["Send after me", send]]

func _lift_to(p: Vector3) -> String:
	if over: return ""
	if is_instance_valid(lift): maker.remove(lift); lift = null; lift_g = null
	lz = {"name": "the marked field", "p": maker.flat(p)}; aboard_t = 0.0; lift_t = 0.0; if not st.has("call_t"): st["call_t"] = Game.time - t0
	_set_stage("lz"); _send_lift(); return "Two minutes out"

# ================================================================ what is shown
func objective() -> Array:
	var ctrl := Game.key_name("wheel")
	match stage:
		"cell": return ["Get out of your cell", "Look at the lock and hold %s: your spoon opens it. Wait until the guard walks away." % ctrl, "lock"]
		"prison": return ["Get out of the prison", "They know! Take a gun off a guard and run." if loud else "Guards need a moment to notice you. Sneak up from behind and tap %s to bonk them. One has the keys." % ctrl, "exit"]
		"map": return ["Find a map", hint, "map"]
		"marks": return ["Call for help", "Radio masts stand on hilltops. The question marks may hold guns, vehicles or friends. Or steal something that flies.", "question"]
		"lz": return ["Get to %s" % lz.name, _way(lz.p) + (". The next helicopter comes in %d s." % int(lift_t - Game.time) if Game.time < lift_t else ". The helicopter comes when you are close."), "flag"]
		"wait": return ["Hold %s" % lz.name, "The helicopter is %.1f km away." % (C.flat(lift.global_position - (lz.p as Vector3)).length() / 1000.0) if is_instance_valid(lift) else "", "heli"]
		"board": return ["Get in the helicopter!", "Everybody aboard, then it leaves. %s has a hurry-up button." % ctrl, "heli"]
	return ["Hold on tight", "Nearly home", "heli"]

func objective_text() -> String: return objective()[0]

static func lines_of(t: String, w: float, fs: int) -> PackedStringArray:
	var o := PackedStringArray(); var l := ""
	for k in t.split(" "):
		if l != "" and UIKit.width(l + " " + k, fs) > w: o.append(l); l = ""
		l = k if l == "" else l + " " + k
	if l != "": o.append(l)
	return o

func draw_hud(h: HUD) -> void:
	var o := objective(); var full := h.show_tasks > 0.0 or Game.time - stage_t < 16.0 or stage == "cell"; var a := 1.0 if full else 0.6
	UIKit.draw_icon(h, o[2], Vector2(50, 45), 30, Color(UIKit.ACCENT, a)); UIKit.text(h, Vector2(75, 54), o[0], 26, Color(UIKit.PAPER, a), UIKit.head2())
	if full: var y := 80.0; for l in lines_of(o[1], 430.0, 18): UIKit.text(h, Vector2(75, y), l, 18, UIKit.MUTED); y += 21.0
	if heat.on or heat.value > 0.0:
		var lv := heat.level(); for i in 5: var p := Vector2(h.size.x - 46.0 - (4 - i) * 31.0, 44.0); var lit := i < lv; UIKit.draw_icon(h, "fire", p, 30.0 if lit else 25.0, Color(UIKit.ACCENT.lerp(UIKit.BAD, i / 4.0), 0.95) if lit else Color(UIKit.PAPER, 0.22))
		UIKit.text(h, Vector2(h.size.x - 30.0, 78.0), Heat.STAGE[lv], 17, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_RIGHT)
	if eye > 0.03 and not loud:
		var c := h.size * 0.5 + Vector2(0, 118); var col := UIKit.PAPER.lerp(UIKit.BAD, eye); h.draw_arc(c, 27.0, 0, TAU, 40, Color(0, 0, 0, 0.35), 6.0, true); h.draw_arc(c, 27.0, -PI * 0.5, -PI * 0.5 + TAU * eye, 40, col, 5.0, true); UIKit.draw_icon(h, "eye", c, 30, col)
		if eye_from and is_instance_valid(eye_from): var b := deg_to_rad(C.bearing(pc.cam.global_position, eye_from.global_position) - C.bearing(Vector3.ZERO, -pc.cam.global_basis.z)); var n := Vector2(sin(b), -cos(b)); var t := Vector2(-n.y, n.x); h.draw_colored_polygon(PackedVector2Array([c + n * 47.0, c + n * 36.0 + t * 8.0, c + n * 36.0 - t * 8.0]), col)

func hud_markers() -> Array:
	var m := []; if not lz.is_empty() and stage != "fly" and not (is_instance_valid(lift) and C.flat(lift.global_position - (lz.p as Vector3)).length() < 60.0): m.append({"pos": lz.p, "icon": "flag", "col": UIKit.GOOD, "label": lz.name})
	if is_instance_valid(lift) and pc.s.vehicle != lift: m.append({"pos": lift.global_position, "icon": "heli", "col": UIKit.INFO, "label": "Helicopter"})
	return m

func shows_site(l: Dictionary) -> bool:
	if l.kind == "extraction": return l.name == lz.get("name", "")
	var s := gr.site(l.id); return s != null and (s.seen or s == home)

func map_markers() -> Array:
	var m := marks.duplicate()
	for s in gr.sites:
		if not s.known and s != home: continue
		var ours := s.side == C.Side.WEST and s.fac != ""; var col := Color(0.13, 0.42, 0.18) if s.done or ours else Color(0.62, 0.12, 0.08); m.append({"pos": s.p, "icon": ("check" if s.done else ICON.get(s.kind, "flag")) if s.seen or s == home else "question", "col": col if s.seen or s == home else Color(0.30, 0.22, 0.12)})
	if not lz.is_empty(): m.append({"pos": lz.p, "icon": "heli", "col": Color(0.08, 0.40, 0.14), "r": 60.0})
	if has_radio and not heat.lkp.is_empty() and heat.on: var age: float = Game.time - float(heat.lkp.t); if age < 400.0: m.append({"pos": heat.lkp.p, "icon": "", "label": "They are looking here", "col": Color(0.75, 0.2, 0.05), "r": 90.0 + age * 1.3})
	return m
