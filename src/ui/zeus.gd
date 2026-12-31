class_name Zeus
extends Control
## Y: the view from above. Fly anywhere, put anything down, carry it around, tell it what to do, break it or take it away.
## Right: what can be put down. Left: who is out there. Bottom: what is selected and what can be done with it.

const FAR := 9000.0
const DEED := {"move": "on the way", "attack": "attacking", "hunt": "hunting", "patrol": "patrolling", "guard": "on guard", "defend": "on guard", "stay": "standing still", "garrison": "in the houses", "follow": "following", "wait": "waiting", "leave": "getting out", "insert": "landing troops", "cas": "attacking from the air", "rtb": "flying home", "hold": "holding position", "pickup": "picking up"}
const SIGN := {"move": "goto", "attack": "attack", "hunt": "attack", "cas": "attack", "patrol": "follow", "guard": "hold", "defend": "hold", "stay": "hold", "garrison": "house", "insert": "heli", "rtb": "heli", "pickup": "heli"}
## What the screen remembers until next time.
static var st := {"tab": "Groups", "fac": "west", "first": "guard", "cat": "Armour", "crew": true, "air": true, "thing": "Cover", "safe": true, "lines": true, "find": "", "who": "Units", "map": "", "cam": Vector3.ZERO, "yaw": 0.0, "pitch": -0.6}

var pc: PlayerController; var mode: GameMode; var mk: Maker; var world: World
var cam := Camera3D.new(); var yaw := 0.0; var pitch := -0.6; var vel := Vector3.ZERO; var push := Vector3.ZERO; var glide := {}; var look := false; var rm := {}
var sel: Array = []; var hover: Variant = null; var arm := {}; var drag := {}; var ghost: ZeusGhost; var clip: Array = []; var turn := NAN      # turn: how things in hand are turned, NAN = the way the camera looks
var create: ZeusCreate; var who: ZeusWho; var bar: ZeusBar; var info: ZeusInfo; var keys: Control; var map: MapScreen; var menu := PopupMenu.new(); var _cbs: Array[Callable] = []
var bare := false; var night := false; var over := false; var _mouse := Vector2.ZERO; var _p := Vector3.INF; var _q := Vector3.INF; var _seen := Vector3.INF; var _tags: Array = []; var pings: Array = []; var _ring_t := 0.0

func _init(c: PlayerController, m: GameMode) -> void:
	pc = c; mode = m; mk = m.maker; world = Game.world; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme(); mouse_filter = MOUSE_FILTER_STOP; focus_mode = FOCUS_NONE; process_mode = PROCESS_MODE_ALWAYS; process_priority = 30
	set_meta("away", true); set_meta("sticky", true); Game.away = st.safe

func _ready() -> void:
	world.add_child(cam); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.process_mode = Node.PROCESS_MODE_ALWAYS; cam.far = 16000.0; cam.near = 0.1; cam.fov = pc.vfov(Game.settings.fov); cam.top_level = true
	var eye := pc.cam.global_position; var p: Vector3 = st.cam
	if st.map == world.map_dir and p.distance_to(eye) < 700.0: yaw = st.yaw; pitch = st.pitch
	else: yaw = C.yaw_of(-pc.cam.global_basis.z); pitch = -0.55; p = eye - C.dir_from(yaw, 0.0) * 17.0 + Vector3(0, 13.0, 0); p.y = maxf(p.y, world.height_at(p.x, p.z) + 6.0)
	_place(p); cam.make_current(); ghost = ZeusGhost.new(mk); world.add_child(ghost)
	info = ZeusInfo.new(self); create = ZeusCreate.new(self); who = ZeusWho.new(self); bar = ZeusBar.new(self); for c: Control in [info, create, who, bar]: add_child(c)
	add_child(menu); menu.id_pressed.connect(func(i: int) -> void: if i < _cbs.size(): _cbs[i].call())

func _exit_tree() -> void:
	st.map = world.map_dir if is_instance_valid(world) else ""; st.yaw = yaw; st.pitch = pitch; if cam.is_inside_tree(): st.cam = cam.global_position
	Game.away = false; if get_tree() and get_tree().paused: get_tree().paused = false
	if look: _look(false)
	for n: Node in [cam, ghost]: if is_instance_valid(n): n.queue_free()
	if "gr" in mode and is_instance_valid(mode.get("gr")): mode.get("gr").look = Vector3.INF
	if is_instance_valid(pc) and pc.is_inside_tree(): pc.cam.make_current(); if is_instance_valid(pc.s) and pc.s.rig: pc.s.rig.set_first_person(true)

func close() -> void: Sfx.ui("map_close", -10.0); pc.close_screen()

# ================================================================ the flying eye
func _place(p: Vector3) -> void:
	var h := world.data.half + 900.0; p.x = clampf(p.x, -h, h); p.z = clampf(p.z, -h, h); p.y = clampf(p.y, maxf(world.height_at(p.x, p.z), 0.0) + 0.7, 3500.0); cam.global_transform = Transform3D(Basis.from_euler(Vector3(pitch, yaw, 0.0)), p)

## Glides to where p is in view from `dist` metres away.
func fly_to(p: Vector3, dist := 45.0) -> void:
	var pi2 := clampf(pitch, -0.9, -0.42); glide = {"t": 0.0, "a": cam.global_position, "b": p - C.dir_from(yaw, pi2) * dist, "p0": pitch, "p1": pi2, "far": cam.global_position.distance_to(p) > 2500.0}; vel = Vector3.ZERO; push = Vector3.ZERO

func _fly(dt: float) -> void:
	var p := cam.global_position
	if not glide.is_empty():
		if glide.far: glide.a = (glide.b as Vector3) + ((glide.a as Vector3) - glide.b).normalized() * 350.0 + Vector3(0, 60, 0); glide.far = false
		glide.t = minf(glide.t + dt / 0.55, 1.0); var k := smoothstep(0.0, 1.0, glide.t); p = (glide.a as Vector3).lerp(glide.b, k); pitch = lerpf(glide.p0, glide.p1, k); if glide.t >= 1.0: glide = {}
		_place(p); return
	var m := Vector3.ZERO
	if map == null and not _typing() and not Input.is_key_pressed(KEY_CTRL):
		m = Vector3(Input.get_action_strength("move_right") - Input.get_action_strength("move_left"), float(Input.is_physical_key_pressed(KEY_Q)) - float(Input.is_physical_key_pressed(KEY_Z)), Input.get_action_strength("move_forward") - Input.get_action_strength("move_back"))
	var h := p.y - maxf(world.height_at(p.x, p.z), 0.0); var v := clampf(h * 0.95, 8.0, 380.0) * (3.0 if Input.is_key_pressed(KEY_SHIFT) else 1.0); var f := C.dir_from(yaw, 0.0)
	vel = vel.lerp((Vector3(-f.z, 0, f.x) * m.x + f * m.z + Vector3(0, m.y * 0.75, 0)) * v, 1.0 - exp(-10.0 * dt)); var s := push * (1.0 - exp(-11.0 * dt)); push -= s; _place(p + vel * dt + s)

## Wheel: towards the spot under the cursor and back again.
func _wheel(d: int) -> void:
	glide = {}; var p := cam.global_position + push; var q := ground_at(_mouse)
	if q == Vector3.INF: push += cam.project_ray_normal(_mouse) * d * 45.0; return
	var r := q - p; var l := r.length(); var s := clampf(l * 0.20, 1.2, 420.0); if d > 0: s = minf(s, maxf(0.0, l - 3.5))
	push += r / maxf(l, 0.01) * s * d

func _look(on: bool) -> void:
	look = on; if Game.headless: return
	if on: Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	else: Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; if is_inside_tree() and rm.has("m"): get_viewport().warp_mouse(rm.m)

func _typing() -> bool: return get_viewport().gui_get_focus_owner() is LineEdit

func set_night(on: bool) -> void: night = on; set_meta("night", on); world.nvg = on; world.set_time(world.hour); pc._away()
func set_stop(on: bool) -> void: get_tree().paused = on; Sfx.ui("click", -8.0); bar.refresh()
func set_bare(on: bool) -> void: bare = on; for c: Control in [create, who, bar, info]: c.visible = not on; if not on: info.refresh()

# ================================================================ what is under the cursor
## The spot on the ground, on a roof or a floor. INF: nothing but sky.
func ground_at(m: Vector2) -> Vector3:
	var ex: Array[RID] = []
	if drag.get("on", false):
		for n: Variant in sel:
			if n is Maker.Built and not n.gone(): ex.append(world.structs.items[n.sid].rid)
			elif is_instance_valid(n) and n is CollisionObject3D: ex.append(n.get_rid())
	var a := cam.project_ray_origin(m); var h := world.ray(a, a + cam.project_ray_normal(m) * FAR, C.L_WORLD, ex); return h.position if h else Vector3.INF

## Everything that can be picked up, except the men inside vehicles.
func all_things() -> Array:
	var o: Array = []; for s in world.soldiers: if is_instance_valid(s) and s.vehicle == null and not s.dead: o.append(s)
	for v in world.vehicles: if is_instance_valid(v): o.append(v)
	for n: Variant in mk.made: if is_instance_valid(n) and (n is Maker.Built and not n.gone() or n is RangeTarget): o.append(n)
	for n: Variant in world.crates: if is_instance_valid(n) and n.kind != "pile": o.append(n)
	for n: Variant in Charge.all: if is_instance_valid(n) and not n.gone: o.append(n)
	return o

static func mid(n: Node3D) -> Vector3:
	if n is Soldier: return n.global_position + Vector3(0, 0.5 if n.stance == Soldier.Stance.PRONE else 0.95, 0)
	if n is Vehicle: return n.global_transform * n.box.get_center()
	if n is Maker.Built: return n.global_position + Vector3(0, clampf(Game.world.structs.proto(n.type).aabb.end.y * 0.5, 0.3, 6.0), 0)
	return n.global_position + Vector3(0, 0.4, 0)

func pick(m: Vector2) -> Node3D:
	var a := cam.project_ray_origin(m); var h := world.ray(a, a + cam.project_ray_normal(m) * 2500.0, C.L_WORLD | C.L_VEHICLE | C.L_CHAR | C.L_ITEM | C.L_DEBRIS | C.L_FENCE); var hit: Node3D = null
	if h:
		var o: Object = h.collider; if o is Soldier: return o if o.vehicle == null else o.vehicle
		if o is Vehicle or o is Charge or o is RangeTarget or o is Crate: return o
		if o and o.has_meta("soldier") and is_instance_valid(o.get_meta("soldier")): return o.get_meta("soldier")
		var i: int = world.structs.body_info.get(h.rid, {}).get("item", -1); if i >= 0: for n: Variant in mk.made: if n is Maker.Built and n.sid == i: hit = n
	var best: Node3D = null; var bd := 19.0
	for n: Node3D in all_things():
		var q := mid(n); if cam.is_position_behind(q) or q.distance_to(a) > 5000.0: continue
		var d := cam.unproject_position(q).distance_to(m); if d < bd: bd = d; best = n
	return best if best else hit

func _tag_at(m: Vector2) -> AIGroup:
	for t: Array in _tags: if (t[0] as Vector2).distance_to(m) < t[2] + 2.0: return t[1]
	return null

# ================================================================ choosing
func select(nodes: Array, add := false) -> void:
	if not add: sel = []
	for n: Variant in nodes:
		if not is_instance_valid(n): continue
		var o: Node3D = n; if o is Soldier and (o as Soldier).vehicle is Vehicle: o = (o as Soldier).vehicle
		if o not in sel: sel.append(o)
	if info: info.refresh()

func nodes_of(g: AIGroup) -> Array:
	var o: Array = []; if g == null: return o
	for s in g.members: if is_instance_valid(s): var n: Node3D = s.vehicle if s.vehicle is Vehicle else s; if n not in o: o.append(n)
	return o

## The groups behind what is selected.
func groups() -> Array[AIGroup]:
	var o: Array[AIGroup] = []; for n: Variant in sel: if is_instance_valid(n): var g := Maker.group_of(n); if g and g.alive() and g not in o: o.append(g)
	return o

func men(able := false) -> Array:
	var o: Array = []
	for n: Variant in sel:
		if n is Soldier: o.append(n)
		elif n is Vehicle: for s: Soldier in n.occupants: if s and not s.dead: o.append(s)
	return o.filter(func(s: Soldier) -> bool: return s.able()) if able else o

static func deed(g: AIGroup) -> String:
	if g.asleep: return "resting"
	if g.state == "combat": return "fighting"
	if g.led_by_human: return "with you"
	return DEED.get(g.order().get("k", ""), "on guard")

static func group_icon(g: AIGroup) -> String:
	for s in g.members: if is_instance_valid(s) and s.vehicle is Vehicle: return vehicle_icon(s.vehicle)
	return "person" if g.members.size() == 1 else "formation"

static func vehicle_icon(v: Vehicle) -> String:
	if v.def.threat == "arty": return "mortar" if v.id == "static_mortar" else "artillery"
	return {"heli": "heli", "plane": "plane", "tracked": "tank", "static": "hmg"}.get(v.kind, "tank" if v.def.threat == "apc" else "car")

static func title(n: Variant) -> String:
	if n is Soldier: return "%s, %s" % [n.display_name, Loadouts.role_name(n.role).to_lower()]
	if n is Vehicle: return n.def.name + (" (wreck)" if n.wrecked else "")
	if n is Maker.Built: return Palette.thing_name(n.type)
	if n is Crate: return n.cargo.title
	if n is Charge: return DB.item_name(n.kind)
	if n is RangeTarget: for q: Array in Palette.TARGETS: if q[0] == n.kind: return q[1]
	return "Something"

static func side(n: Variant) -> int:
	if n is Soldier: return n.side
	if n is Vehicle: return n.side_now()
	return -1

static func hue(s: int) -> Color: return Palette.SIDE_COL[s] if s >= 0 else Color("cfc9b4")

# ================================================================ the thing in hand
## Takes something in hand: the next click puts it down (or tells somebody where to go). {} lets go of it.
func hand(what: Dictionary) -> void:
	if not arm.is_empty() and not what.is_empty() and arm.get("key", "") == what.get("key", "?"): what = {}
	arm = what; drag = {}; ghost.clear(); _seen = Vector3.INF; turn = NAN; if not arm.is_empty(): ghost.build(arm)
	create.lit(arm.get("key", "")); info.lit(arm)

static func room_for(a: Dictionary) -> float:
	match a.get("k", ""):
		"vehicle": return Maker.room_of(VDB.get_def(a.id))
		"man", "me": return 0.45
		"crate": return 0.7
	return 0.0

## Where it would end up: the spot itself, or the nearest one with room.
func _fit(p: Vector3) -> Vector3:
	if p == Vector3.INF: return p
	if arm.k in ["group", "man", "me", "vehicle"] and world.water_depth(p) > 0.8 and mk.above(p) < 0.6: return Vector3.INF
	var r := room_for(arm); return mk.spot(p, r) if r > 0.0 else p

## Puts down what is in hand. Everything that appears can be taken back with Ctrl+Z.
func put(p: Vector3, way: float) -> Array:
	var a := arm; var out: Array = []; var word := ""; var n0 := mk.made.size(); var q := _fit(p); if q == Vector3.INF: pc.hud.note("No room there", "cease", UIKit.BAD); Sfx.ui("error", -10.0); return out
	match a.k:
		"group": var g := mk.put_group(a.fac, a.id, q, way, st.first); out.assign(g.members)
		"man": out = [mk.put_man(a.fac, a.id, q, way, st.first)]
		"vehicle":
			var up: float = (0.0 if not a.get("air", false) else (300.0 if VDB.get_def(a.id).kind == "plane" else 60.0)); if up > 0.0: q = p
			out = [mk.put_vehicle(a.id, q, way, {"crew": a.get("crew", ""), "pal": a.get("pal", ""), "squad": a.get("squad", ""), "first": st.first, "air": up})]
		"crate": out = [mk.put_crate(a.id, q, way, a.fac)]
		"thing": out = [mk.put_thing(a.id, p, way)]
		"charge": out = [mk.put_charge(a.id, p, way, a.fac)]
		"target": out = [mk.put_target(a.id, p, way)]
		"fire": out.assign(mk.put_fire(a.id, p, a.fac)); pings.append({"p": p, "t": 0.0, "col": UIKit.BAD, "r": 6.0})
		"fight": mk.fight(a.id, p)
		"paste": out.assign(mk.restore(a.list, p - (a.mid as Vector3)))
		"call": word = a.cb.call(p)
		"me": mk.teleport(q); word = "Here you are"
		"order": tell(a.id, p, pick(_mouse), a.get("add", false)); return out
		"join": var o := pick(_mouse); var s := _one_man(o); if s: mk.join(men(), s); word = "One team now"
	var fresh := mk.made.slice(n0) if mk.made.size() > n0 else []; if not fresh.is_empty(): mk.remember({"new": fresh})
	if get_tree().paused: world._rehash()
	if a.k not in ["fire", "fight", "call", "me", "join"]: Sfx.ui("drop" if Sfx.has("drop") else "click", -8.0); if a.k != "thing" or a.get("keep", false): select(out)
	if word != "": pc.hud.note(word, a.get("icon", "info"))
	return out

static func _one_man(n: Variant) -> Soldier:
	if n is Soldier: return n
	if n is Vehicle: for s: Soldier in n.occupants: if s and not s.dead: return s
	return null

# ================================================================ telling them
func tell(kind: String, p: Vector3, n: Variant = null, add := false) -> void:
	var word := ""; var i := 0
	for g in groups():
		var q := p if p == Vector3.INF or i == 0 or kind in ["attack", "shell", "board"] else world.ground(p + Vector3(cos(i * 2.4), 0, sin(i * 2.4)) * (12.0 + 7.0 * i)); var w := mk.order(g, kind, q, n if is_instance_valid(n) else null, add); if w != "": word = w; i += 1
	if word == "": pc.hud.note("They cannot do that", "cease", UIKit.BAD); Sfx.ui("error", -10.0); return
	Sfx.ui("radio_beep", -12.0); pc.hud.note(word, "radio"); if p != Vector3.INF: pings.append({"p": p, "t": 0.0, "col": UIKit.BAD if kind in ["attack", "shell"] else UIKit.GOOD, "r": 2.5})
	info.refresh()

## Right click: go there, attack that, get in here.
func smart(m: Vector2, add: bool) -> void:
	if not arm.is_empty(): hand({}); return
	var n := pick(m); var p := ground_at(m); var gs := groups()
	if gs.is_empty():
		if n: select([n])
		elif p != Vector3.INF: _here(p)
		return
	var kind := "move"
	if n is Soldier and not n.dead and C.hostile(gs[0].side, n.side): kind = "attack"
	elif n is Vehicle and not n.wrecked and n not in sel:
		if n.side_now() >= 0 and C.hostile(gs[0].side, n.side_now()): kind = "attack"
		elif not n.free_seats().is_empty(): kind = "board"
	if n and kind != "move": p = n.global_position
	if p != Vector3.INF: tell(kind, p, n if kind != "move" else null, add)

func _here(p: Vector3) -> void:
	var o: Array = [["Put me here", func() -> void: mk.teleport(p); pc.hud.note("Here you are", "person")], ["My waypoint here", func() -> void: pc.set_meta("waypoint", p); Sfx.ui("marker", -6.0)]]; if not clip.is_empty(): o.append(["Paste here", func() -> void: paste(); put(p, 0.0); hand({})])
	menu.clear(); _cbs.clear(); for a: Array in o: menu.add_item(a[0], _cbs.size()); _cbs.append(a[1])
	menu.reset_size(); menu.position = Vector2i(get_viewport().get_screen_transform() * _mouse); menu.popup()

# ================================================================ changing what is selected
func _mean(nodes: Array) -> Vector3:
	var c := Vector3.ZERO; var n := 0; for o: Variant in nodes: if is_instance_valid(o): c += o.global_position; n += 1
	return c / maxi(n, 1)

func copy() -> void:
	clip = []; for n: Variant in sel: if is_instance_valid(n): var e := mk.describe(n); if not e.is_empty(): clip.append(e)
	if not clip.is_empty(): Sfx.ui("click", -8.0); pc.hud.note("%d copied" % clip.size(), "clipboard" if UIKit.icon("clipboard") else "papers")

func paste() -> void:
	if clip.is_empty(): return
	var c := Vector3.ZERO; for e: Dictionary in clip: c += e.x.origin
	hand({"k": "paste", "list": clip, "mid": c / clip.size(), "key": "paste", "n": "Copy", "icon": "papers"})

func erase() -> void:
	var old := []; var gone := 0
	for n: Variant in sel.duplicate(): if is_instance_valid(n) and n != pc.s and not (n is Vehicle and pc.s in n.occupants): old.append(mk.describe(n)); mk.remove(n); gone += 1
	old = old.filter(func(e: Dictionary) -> bool: return not e.is_empty()); if not old.is_empty(): mk.remember({"old": old})
	if gone > 0: Sfx.ui("click", -6.0)
	select([])

func undo() -> void:
	var w := mk.undo(); Sfx.ui("click" if w != "" else "error", -8.0); if w != "": pc.hud.note(w, "back")
	select([])

func destroy() -> void:
	for n: Variant in sel.duplicate():
		if not is_instance_valid(n): continue
		if n is Vehicle: n.explode(null)
		elif n is Soldier:
			if not n.dead and n != pc.s: n.die(null, "zeus", Vector3(randf_range(-1, 1), 2.0, randf_range(-1, 1)) * 60.0)
		elif n is Maker.Built: world.structs.demolish(n.sid); mk.remove(n)
		elif n is Charge: n.blow()
		else: Ballistics.explode(n.global_position + Vector3(0, 0.3, 0), "frag", null); mk.remove(n)
	mk.used += 1; info.refresh()

## Everything selected goes along by d, or stays where it is and faces `face`, or goes up by `lift`.
func shift(d: Vector3, face := Vector3.INF, lift := 0.0) -> void:
	var was := []; var ns := sel.filter(func(n: Variant) -> bool: return is_instance_valid(n)); var solo := ns.size() == 1; var c := _mean(ns)
	for n: Node3D in ns:
		var y: float = n.look_yaw if n is Soldier else (n.yaw if n is Maker.Built else C.yaw_of(-n.global_basis.z)); was.append([n, n.global_position, y]); var h := maxf(0.0, mk.above(n.global_position)); if h < 0.6: h = 0.0
		var q := n.global_position + d; if d != Vector3.ZERO: q = _p if solo and _p != Vector3.INF and mk.above(_p) > 0.6 and h == 0.0 else world.ground(q) + Vector3(0, h, 0)
		if lift != 0.0: q.y = maxf(world.height_at(q.x, q.z), q.y + lift)
		elif d != Vector3.ZERO and mk.above(q) < 0.6 and (n is Soldier or n is Vehicle): var f := mk.spot(q, Maker.room_of(n.def) if n is Vehicle else 0.4, ns); if f != Vector3.INF: q = f
		if face != Vector3.INF: y = C.yaw_of(face - (n.global_position if solo else c))
		mk.move(n, q, y)
	if was.is_empty(): return
	mk.remember({"was": was}); mk.carry(ns); if get_tree().paused: world._rehash()

# ================================================================ mouse and keys
func _gui_input(e: InputEvent) -> void:
	if e is InputEventMouseMotion:
		_mouse = e.position if not look else _mouse
		if rm.has("m") and not look and (rm.m as Vector2).distance_to(e.position) > 5.0: _look(true)
		elif not drag.is_empty(): _dragging(e.position)
	elif e is InputEventMouseButton:
		accept_event(); if e.pressed: get_viewport().gui_release_focus()
		match e.button_index:
			MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN:
				if e.pressed and not look:
					var d := 1 if e.button_index == MOUSE_BUTTON_WHEEL_UP else -1
					if e.alt_pressed and not arm.is_empty(): turn = (yaw if is_nan(turn) else turn) + d * PI / 12.0
					else: _wheel(d)
			MOUSE_BUTTON_LEFT:
				_mouse = e.position; if e.pressed: _down(e)
				else: _up(e)
			MOUSE_BUTTON_RIGHT:
				if e.pressed: rm = {"m": e.position}; _mouse = e.position
				else:
					var was := look; if look: _look(false)
					elif rm.has("m"): smart(rm.m, e.shift_pressed)
					if was: _mouse = rm.get("m", _mouse)
					rm = {}

func _down(e: InputEventMouseButton) -> void:
	var m := e.position
	if not arm.is_empty():
		var p := ground_at(m); if p != Vector3.INF: drag = {"k": "put", "m": m, "p": p}
	else:
		var g := _tag_at(m); var n: Node3D = null if g else pick(m); if n and e.double_click and Maker.group_of(n): g = Maker.group_of(n)
		if g:
			select(nodes_of(g), e.ctrl_pressed or e.shift_pressed and not e.double_click); n = sel[0] if not sel.is_empty() else null
		elif n and e.ctrl_pressed and n in sel: sel.erase(n); info.refresh(); return
		elif n and n not in sel: select([n], e.ctrl_pressed)
		drag = {"k": "carry", "m": m, "n": n} if n else {"k": "box", "m": m, "add": e.ctrl_pressed}

func _dragging(m: Vector2) -> void:
	if not drag.get("on", false):
		if (drag.m as Vector2).distance_to(m) < (12.0 if drag.k == "put" else 7.0): return
		drag["on"] = true
		if drag.k == "carry":
			if not is_instance_valid(drag.n): drag = {}; return
			drag["how"] = "turn" if Input.is_key_pressed(KEY_SHIFT) else ("lift" if Input.is_key_pressed(KEY_ALT) else "move"); drag["a"] = drag.n.global_position
			if drag.how != "turn": ghost.mirror(sel, drag.a)
	if drag.k == "put": var q := ground_at(m); if q != Vector3.INF and C.flat(q - drag.p).length() > 0.4: turn = C.yaw_of(q - drag.p)

func _up(e: InputEventMouseButton) -> void:
	var d := drag; if d.is_empty(): return
	match d.k:
		"put": _p = d.p; put(d.p, yaw if is_nan(turn) else turn); if not (e.shift_pressed or e.ctrl_pressed or arm.get("keep", false)) or arm.get("k", "") == "order": hand({})
		"box":
			if not d.get("on", false):
				if not d.add: select([])
			else:
				var r := Rect2(d.m, Vector2.ZERO).expand(e.position); var a: Array = []; var b: Array = []
				for n: Node3D in all_things():
					var q := mid(n); if cam.is_position_behind(q) or q.distance_to(cam.global_position) > 4000.0 or not r.has_point(cam.unproject_position(q)): continue
					if n is Soldier or n is Vehicle: a.append(n)
					else: b.append(n)
				select(a if not a.is_empty() else b, d.add)
		"carry":
			if d.get("on", false):
				_p = ground_at(e.position)
				match d.how:
					"move": if _p != Vector3.INF: shift(C.flat(_p - d.a))
					"turn": if _p != Vector3.INF: shift(Vector3.ZERO, _p)
					"lift": shift(Vector3.ZERO, Vector3.INF, _lifted(e.position))
				ghost.clear()
	drag = {}

## How far the thing being lifted has gone up.
func _lifted(m: Vector2) -> float:
	var l := cam.global_position.distance_to(drag.a); return ((drag.m as Vector2).y - m.y) * l * 2.0 * tan(deg_to_rad(cam.fov) * 0.5) / maxf(size.y, 1.0)

func _input(e: InputEvent) -> void:
	if look and e is InputEventMouseMotion:
		var k: float = 0.0019 * Game.settings.sensitivity; yaw = wrapf(yaw - e.relative.x * k, -PI, PI); pitch = clampf(pitch - e.relative.y * k, -1.55, 1.35); glide = {}; get_viewport().set_input_as_handled(); return
	if not e is InputEventKey or not e.pressed: return
	var k: int = e.physical_keycode if e.physical_keycode != 0 else e.keycode; var used := true
	if _typing():
		if k in [KEY_ESCAPE, KEY_ENTER, KEY_KP_ENTER]: get_viewport().gui_release_focus(); get_viewport().set_input_as_handled()
		return
	if e.echo: return
	if e.is_action_pressed("pause", false):
		if map: open_map()
		elif not arm.is_empty(): hand({})
		elif not drag.is_empty(): drag = {}; ghost.clear()
		else: close()
	elif e.is_action_pressed("zeus", false): close()
	elif e.is_action_pressed("map", false): open_map()
	elif map: used = false
	elif e.ctrl_pressed:
		match k:
			KEY_C: copy()
			KEY_V: paste()
			KEY_X: copy(); erase()
			KEY_Z: undo()
			_: used = false
	else:
		match k:
			KEY_SPACE: set_stop(not get_tree().paused)
			KEY_F: go()
			KEY_N: set_night(not night)
			KEY_BACKSPACE: set_bare(not bare)
			KEY_DELETE: erase()
			KEY_END: destroy()
			KEY_F1: show_keys()
			KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6: create.show_tab(ZeusCreate.TABS[k - KEY_1][0])
			_: used = false
	if used: get_viewport().set_input_as_handled()

## Over to what is selected, or back to the body.
func go() -> void:
	var ns := sel.filter(func(n: Variant) -> bool: return is_instance_valid(n)); var c := _mean(ns) if not ns.is_empty() else mk.me(); var r := 20.0; for n: Node3D in ns: r = maxf(r, n.global_position.distance_to(c) * 1.6 + (float(n.half.length()) * 2.5 if n is Vehicle else 0.0))
	fly_to(c, r)

func open_map() -> void:
	if map: map.queue_free(); map = null; Sfx.ui("map_close", -8.0); return
	Sfx.ui("map_open", -8.0); hand({}); map = MapScreen.new(pc); add_child(map); map.at = Vector2(cam.global_position.x, cam.global_position.z); map.extra = _on_map; map.mode_hint = "Click: fly there"
	map.on_pick = func(p: Vector3) -> void: open_map(); fly_to(p, 90.0)

## Everybody, drawn on the paper map.
func _on_map(m: MapScreen) -> void:
	for v in world.vehicles: if is_instance_valid(v) and not v.wrecked: var q := m.to_px(Vector2(v.global_position.x, v.global_position.z)); m.draw_rect(Rect2(q - Vector2(4.5, 4.5), Vector2(9, 9)), hue(v.side_now()).darkened(0.35))
	for s in world.soldiers: if is_instance_valid(s) and not s.dead and s.vehicle == null: m.draw_circle(m.to_px(Vector2(s.global_position.x, s.global_position.z)), 3.2, hue(s.side).darkened(0.35))
	var c := m.to_px(Vector2(cam.global_position.x, cam.global_position.z)); var f := Vector2(-sin(yaw), -cos(yaw)); m.draw_circle(c, 7.0, UIKit.ACCENT); m.draw_line(c, c + f * 26.0, UIKit.ACCENT, 3.0, true)

func show_keys() -> void:
	if keys: keys.queue_free(); keys = null
	else: keys = ZeusBar.key_list(); add_child(keys)
	bar.refresh()

# ================================================================ every frame
func _process(dt: float) -> void:
	if not is_instance_valid(world) or not is_instance_valid(pc): return
	dt = minf(dt / maxf(Engine.time_scale, 0.01), 0.1); var stop := get_tree().paused; if look and not Game.headless and not Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT): _look(false); rm = {}
	if not look and not Game.headless: _mouse = get_local_mouse_position()
	var n0 := sel.size(); sel = sel.filter(func(n: Variant) -> bool: return is_instance_valid(n) and not n.is_queued_for_deletion()); if sel.size() != n0: info.refresh()
	_fly(dt); if stop and pc.screen == self: world.look_around(dt, cam); pc.hud._process(dt); pc._away()
	if "gr" in mode and is_instance_valid(mode.get("gr")): mode.get("gr").look = world.ground(cam.global_position) if world.height_at(cam.global_position.x, cam.global_position.z) > cam.global_position.y - 700.0 else Vector3.INF
	over = map == null and (Game.headless or get_viewport().gui_get_hovered_control() == self or not drag.is_empty()); hover = null; _p = ground_at(_mouse) if over and not look and (not arm.is_empty() or drag.get("on", false)) else Vector3.INF
	if over and arm.is_empty() and drag.is_empty() and not look: hover = pick(_mouse)
	_ghost(); for g: Dictionary in pings.duplicate(): g.t += dt; if g.t > 0.9: pings.erase(g)
	mouse_default_cursor_shape = CURSOR_CROSS if not arm.is_empty() else (CURSOR_MOVE if drag.get("on", false) and drag.k == "carry" else (CURSOR_POINTING_HAND if hover else CURSOR_ARROW)); queue_redraw()

func _ghost() -> void:
	ghost.visible = false; if ghost.parts.is_empty(): return
	if not arm.is_empty():
		var p: Vector3 = drag.p if drag.get("k", "") == "put" else _p; if p == Vector3.INF: return
		if p.distance_to(_seen) > 0.15: _seen = p; _q = _fit(p)
		ghost.visible = true; ghost.pose(_q if _q != Vector3.INF else p, yaw if is_nan(turn) else turn, _q != Vector3.INF, hue(arm.get("side", -1)) if arm.get("side", -1) >= 0 else UIKit.INFO)
	elif drag.get("on", false) and drag.k == "carry" and drag.how != "turn":
		if drag.how == "lift": ghost.visible = true; ghost.pose(drag.a, 0.0, true, UIKit.INFO, _lifted(_mouse))
		elif _p != Vector3.INF: ghost.visible = true; ghost.pose(_p, 0.0, true)

# ================================================================ drawing on top of the world
func scr(p: Vector3) -> Vector2: return Vector2.INF if cam.is_position_behind(p) else cam.unproject_position(p)
func _on(q: Vector2) -> bool: return q != Vector2.INF and q.x > -40.0 and q.y > -40.0 and q.x < size.x + 40.0 and q.y < size.y + 40.0

func _ring(p: Vector3, r: float, col: Color, w := 2.0) -> void:
	var pts := PackedVector2Array(); var fly := mk.above(p) > 1.5
	for i in 33:
		var q := p + Vector3(cos(i * TAU / 32), 0, sin(i * TAU / 32)) * r; if not fly: q.y = world.height_at(q.x, q.z) + 0.12
		var s := scr(q); if s == Vector2.INF: return
		pts.append(s)
	draw_polyline(pts, col, w, true)

func _arrow(p: Vector3, way: float, l: float, col: Color) -> void:
	var a := scr(p + Vector3(0, 0.15, 0)); var b := scr(p + C.dir_from(way, 0.0) * l + Vector3(0, 0.15, 0)); if a == Vector2.INF or b == Vector2.INF or a.distance_to(b) < 6.0: return
	var d := (b - a).normalized(); var n := Vector2(-d.y, d.x); draw_line(a, b, col, 2.5, true); draw_colored_polygon(PackedVector2Array([b + d * 10.0, b - d * 3.0 + n * 6.5, b - d * 3.0 - n * 6.5]), col)

func _link(a: Vector3, b: Vector3, col: Color, w := 2.0) -> void:
	var p := scr(a); var q := scr(b); if p == Vector2.INF and q == Vector2.INF: return
	if p == Vector2.INF or q == Vector2.INF:                      # one end is behind the eye: cut the line there
		var f := -cam.global_basis.z; var o := cam.global_position; var x := a if p == Vector2.INF else b; var y := b if p == Vector2.INF else a; var dx := (x - o).dot(f); var dy := (y - o).dot(f); var c := scr(x.lerp(y, clampf((0.6 - dx) / maxf(dy - dx, 0.001), 0.0, 1.0))); if c == Vector2.INF: return
		if p == Vector2.INF: p = c
		else: q = c
	if p.distance_to(q) < 60000.0: draw_line(p, q, col, w, true)

func _draw() -> void:
	if map or not is_instance_valid(world) or not is_instance_valid(pc): return
	var eye := cam.global_position; _tags.clear(); var gs := groups(); var ai := world.ai
	if ai: for g: AIGroup in ai.groups: if g.alive() and is_instance_valid(g.leader) and (g in gs or st.lines and not bare and g.leader.global_position.distance_to(eye) < 2500.0): _plan(g, g in gs)
	if not bare:
		for n: Variant in mk.made: if is_instance_valid(n) and not n is Soldier and not n is Vehicle and n.global_position.distance_to(eye) < 500.0: var q := scr(mid(n)); if _on(q): draw_rect(Rect2(q - Vector2(2.5, 2.5), Vector2(5, 5)), Color(UIKit.PAPER, 0.55))
		for v in world.vehicles:
			if not is_instance_valid(v) or v.wrecked or v.crew_count() > 0: continue
			var l: float = v.global_position.distance_to(eye); if l > 2500.0: continue
			var q := scr(v.global_transform * Vector3(0, v.box.end.y + 0.8, 0)); if _on(q): UIKit.draw_icon(self, vehicle_icon(v), q, lerpf(20.0, 12.0, clampf(l / 1500.0, 0.0, 1.0)), Color(hue(-1), 0.8))
		for s in world.soldiers:
			if not is_instance_valid(s) or s.dead or s.vehicle: continue
			var l := s.global_position.distance_to(eye); if l > 1800.0: continue
			var q := scr(s.global_position + Vector3(0, 1.9, 0)); if _on(q): draw_circle(q, 3.6 if l < 300.0 else 2.4, Color(0, 0, 0, 0.45)); draw_circle(q, 2.6 if l < 300.0 else 1.7, hue(s.side) if not s.unconscious else UIKit.MUTED)
		if ai: for g: AIGroup in ai.groups: if g.alive() and is_instance_valid(g.leader): _tag(g, g in gs, eye)
		if is_instance_valid(pc.s): var q := scr(pc.s.global_position + Vector3(0, 2.3, 0)); if _on(q): UIKit.draw_icon(self, "crown", q, 24, UIKit.ACCENT)
	for n: Variant in sel: if is_instance_valid(n): _mark(n, UIKit.ACCENT)
	if hover and is_instance_valid(hover) and hover not in sel: _mark(hover, Color(UIKit.PAPER, 0.7))
	for g: Dictionary in pings: var k: float = g.t / 0.9; _ring(g.p, g.r * (0.3 + k), Color(g.col, 1.0 - k), 3.0)
	_in_hand(); _tip()

func _mark(n: Node3D, col: Color) -> void:
	var r := 0.75; if n is Vehicle: r = maxf(1.2, Vector2(n.half.x, n.half.z).length() * 0.95)
	elif n is Maker.Built: r = clampf(world.structs.proto(n.type).radius, 0.8, 40.0)
	_ring(n.global_position, r, col, 2.4); if n in sel and sel.size() < 60: _arrow(n.global_position, n.look_yaw if n is Soldier else C.yaw_of(-n.global_basis.z), r * 1.5, Color(col, 0.85))
	var v := -1.0; if n is Vehicle: v = n.hull if not n.wrecked else 0.0
	elif n is Soldier: v = clampf(minf(n.blood * 1.6 - 0.6, 1.0 - n.pain * 0.4), 0.0, 1.0) if not n.dead else 0.0
	if v < 0.0 or sel.size() > 40: return
	var q := scr(n.global_position + Vector3(0, 2.25 if n is Soldier else n.box.end.y + 0.3, 0)); if _on(q): UIKit.bar(self, Rect2(q - Vector2(21, 2), Vector2(42, 5)), v, UIKit.GOOD.lerp(UIKit.BAD, 1.0 - v))

func _tag(g: AIGroup, on: bool, eye: Vector3) -> void:
	var o: Node3D = g.leader.vehicle if g.leader.vehicle is Vehicle else g.leader; var l := o.global_position.distance_to(eye); if l > 6000.0: return
	if g.passengers == null and o is Vehicle and Maker.group_of(o) != g: return                              # carried by somebody else
	var q := scr(o.global_transform * Vector3(0, o.box.end.y + 1.3, 0) if o is Vehicle else o.global_position + Vector3(0, 2.9, 0)); if not _on(q): return
	var r := lerpf(15.0, 9.0, clampf((l - 150.0) / 1500.0, 0.0, 1.0)) * (1.15 if on else 1.0); var col := hue(g.side); q.y -= r; draw_circle(q, r + 2.0, UIKit.ACCENT if on else Color(0, 0, 0, 0.55)); draw_circle(q, r, col.darkened(0.45)); UIKit.draw_icon(self, group_icon(g), q, r * 1.45, col.lightened(0.55)); _tags.append([q, g, r])
	if on or l < 90.0: UIKit.text(self, q + Vector2(0, -r - 7.0), "%s, %d" % [g.callsign, g.members.size()], 15, Color(UIKit.PAPER, 1.0 if on else 0.75), null, HORIZONTAL_ALIGNMENT_CENTER)

## Lines to where a group is going.
func _plan(g: AIGroup, on: bool) -> void:
	var a := g.leader.global_position + Vector3(0, 0.6, 0); var col := Color(hue(g.side), 0.9 if on else 0.28); var n := 0
	for i in range(maxi(g.oi, 0), g.orders.size()):
		var o: Dictionary = g.orders[i]; var k: String = o.get("k", ""); var pts: Array = o.get("pts", []); if n > 7: break
		if k == "patrol" and not pts.is_empty():
			for j in pts.size(): _link(pts[j] + Vector3(0, 0.4, 0), pts[(j + 1) % pts.size()] + Vector3(0, 0.4, 0), Color(col, col.a * 0.7), 1.6)
			a = pts[0]; if on: _sign(k, pts[0], col)
			break
		if not o.has("p") or k == "" or k == "wait": continue
		var p: Vector3 = o.p; if k in ["guard", "stay", "garrison", "defend"] and C.flat(p - a).length() < 12.0: a = p; continue
		_link(a, p + Vector3(0, 0.6, 0), col, 2.2 if on else 1.3); if on or a.distance_to(p) > 40.0: _sign(k, p, col)
		a = p + Vector3(0, 0.6, 0); n += 1

func _sign(k: String, p: Vector3, col: Color) -> void:
	var q := scr(p + Vector3(0, 1.0, 0)); if _on(q) and SIGN.has(k): draw_circle(q, 11.0, Color(0, 0, 0, 0.5 * col.a)); UIKit.draw_icon(self, SIGN[k], q, 17.0, col)

func _in_hand() -> void:
	if drag.get("k", "") == "box" and drag.get("on", false): var r := Rect2(drag.m, Vector2.ZERO).expand(_mouse); draw_rect(r, Color(UIKit.ACCENT, 0.12)); draw_rect(r, Color(UIKit.ACCENT, 0.9), false, 1.6)
	if drag.get("on", false) and drag.k == "carry" and is_instance_valid(drag.n):
		if drag.how == "lift": UIKit.text(self, _mouse + Vector2(20, 6), "%+.0f m" % _lifted(_mouse), 20, UIKit.ACCENT)
		elif _p != Vector3.INF: _link(drag.a, _p, Color(UIKit.ACCENT, 0.9), 2.0); _ring(_p, 0.9, UIKit.ACCENT)
	if arm.is_empty(): return
	var p: Vector3 = drag.p if drag.get("k", "") == "put" else _p; if p == Vector3.INF: return
	var way := yaw if is_nan(turn) else turn; var good := _q != Vector3.INF or ghost.parts.is_empty(); var col := UIKit.BAD if arm.k in ["fire"] or not good else UIKit.ACCENT; var r: float = arm.get("r", 1.2)
	if arm.k in ["fire", "fight", "call", "order", "join"]:
		_ring(p, r, col, 2.6); if r > 4.0: _ring(p, 0.6, col, 2.0)
	else: _arrow(_q if good else p, way, maxf(2.2, room_for(arm) * 1.5), col)
	var s: String = arm.get("n", ""); if arm.get("air", false): s += ", %d m up" % (300 if VDB.get_def(arm.id).kind == "plane" else 60)
	if s != "": UIKit.text(self, _mouse + Vector2(22, 6), s, 18, UIKit.PAPER if good else UIKit.BAD)

func _tip() -> void:
	if not is_instance_valid(hover) or not over or hover == null: return
	var g := Maker.group_of(hover); var t := title(hover); var d := ""
	if hover is Soldier: d = "you" if hover == pc.s else FreeCam._state(hover) if g == null else (("out cold, " if hover.unconscious else "") + g.callsign + ", " + deed(g))
	elif hover is Vehicle: d = (("%d on board, " % hover.crew_count()) + (deed(g) if g else "") if hover.crew_count() > 0 else "nobody inside") if not hover.wrecked else ""
	var w := maxf(UIKit.width(t, 19), UIKit.width(d, 16)) + 24.0; var q := (_mouse + Vector2(20, 14)).min(size - Vector2(w + 6.0, 60.0)); draw_style_box(UIKit.box(UIKit.PANEL, 8), Rect2(q, Vector2(w, 50.0 if d != "" else 30.0)))
	UIKit.text(self, q + Vector2(12, 21), t, 19, hue(side(hover)).lightened(0.35)); if d != "": UIKit.text(self, q + Vector2(12, 41), d, 16, UIKit.MUTED)
