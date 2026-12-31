class_name ZeusInfo
extends PanelContainer
## The bottom of the Zeus screen: what is selected, what it can be told and what can be done to it.

var z: Zeus; var pic := TextureRect.new(); var head := UIKit.label("", 22, UIKit.PAPER, UIKit.head2()); var sub := UIKit.label("", 17, UIKit.MUTED); var orders := HFlowContainer.new(); var acts := HFlowContainer.new(); var more := HFlowContainer.new(); var open := false; var btn := {}; var _t := 0.0

func _init(zeus: Zeus) -> void:
	z = zeus; set_anchors_preset(PRESET_BOTTOM_WIDE); offset_left = 324; offset_right = -424; offset_bottom = -12; offset_top = -12; grow_vertical = GROW_DIRECTION_BEGIN; add_theme_stylebox_override("panel", UIKit.box(UIKit.PANEL, 12, 1, UIKit.LINE, 10)); visible = false

func _ready() -> void:
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 14); add_child(h); pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; pic.custom_minimum_size = Vector2(128, 104); h.add_child(pic)
	var v := VBoxContainer.new(); v.size_flags_horizontal = SIZE_EXPAND_FILL; v.add_theme_constant_override("separation", 5); h.add_child(v); var t := HBoxContainer.new(); v.add_child(t); t.add_child(head); sub.size_flags_horizontal = SIZE_EXPAND_FILL; sub.clip_text = true; sub.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; t.add_child(sub)
	for f: HFlowContainer in [orders, acts, more]: f.add_theme_constant_override("h_separation", 5); f.add_theme_constant_override("v_separation", 5); v.add_child(f)

func _button(to: Control, text: String, ic: String, cb: Callable, key := "") -> Button:
	var b := ZeusCreate.slim(UIKit.button(text, cb, ic), 8.0, 4.0); to.add_child(b); if key != "": btn[key] = b; b.toggle_mode = true
	return b

func lit(arm: Dictionary) -> void:
	for k: String in btn: if is_instance_valid(btn[k]) and k.contains(":"): (btn[k] as Button).set_pressed_no_signal(k == arm.get("key", ""))

func _vehicles() -> Array: return z.sel.filter(func(n: Variant) -> bool: return n is Vehicle and not n.wrecked)

## What they can be told to do.
func _can(k: String, gs: Array[AIGroup]) -> bool:
	for g in gs:
		var pl := z.mk.pilot_of(g); var foot := g.on_foot() > 0; var rides := false; for s in g.members: if s.vehicle is Vehicle and (s.vehicle as Vehicle).kind != "static": rides = true
		match k:
			"move", "guard", "attack", "patrol", "stop": if foot or rides or k in ["attack", "stop"]: return true
			"garrison": if foot and pl == null: return true
			"board": if foot: return true
			"leave": if rides or g.on_foot() < g.members.size(): return true
			"land": if pl: return true
			"shell": if Maker.is_arty(g): return true
			"follow": if not g.led_by_human: return true
	return false

func refresh() -> void:
	if not is_inside_tree(): return
	var ns := z.sel.filter(func(n: Variant) -> bool: return is_instance_valid(n)); visible = not ns.is_empty() and not z.bare; btn.clear(); for f: Node in [orders, acts, more]: for c in f.get_children(): f.remove_child(c); c.queue_free()
	if ns.is_empty(): return
	var gs := z.groups(); var men := z.men(); var vs := _vehicles(); var one: Variant = ns[0] if ns.size() == 1 else null; pic.texture = _pic(ns); pic.modulate = Color.WHITE if pic.texture and not String(pic.texture.resource_path).contains("/icons/") else UIKit.ACCENT; _words()
	for o: Array in Palette.ORDERS:
		if gs.is_empty() or not _can(o[0], gs): continue
		if o[0] in ["leave", "follow", "stop"]: _button(orders, o[1], o[2], func() -> void: z.tell(o[0], Vector3.INF)); continue
		_button(orders, o[1], o[2], func() -> void: z.hand({"k": "order", "id": o[0], "n": o[1], "icon": o[2], "r": 2.5, "key": "order:" + o[0]}), "order:" + o[0])
	if not gs.is_empty(): var f := _button(orders, "Hold fire", "cease", _hold); f.toggle_mode = true; f.set_pressed_no_signal(gs[0].hold_fire)
	orders.visible = orders.get_child_count() > 0
	if vs.size() == 1 and vs[0].driver() != z.pc.s: _button(acts, "Put me in", "enter", func() -> void: _ride(vs[0]))
	if one != null: var who := Zeus._one_man(one); if who and not who.dead and not who.is_human and z.mode.may_be(who): _button(acts, "Be this one", "swap", func() -> void: _be(who))
	if vs.any(func(v: Vehicle) -> bool: return v.crew_count() == 0) and z.world.ai: _button(acts, "Crew it", "seats", _crew)
	if men.size() > 1 and gs.size() != 1: _button(acts, "Team up", "formation", _team)
	if not men.is_empty(): _button(acts, "Join...", "follow", func() -> void: z.hand({"k": "join", "n": "Join these", "icon": "follow", "r": 1.2, "key": "do:join"}), "do:join")
	if not men.is_empty() or not vs.is_empty(): _button(acts, "Mend", "medkit" if vs.is_empty() else "wrench", _mend)
	if not vs.is_empty() or not men.is_empty(): var b := _button(acts, "Break" if not vs.is_empty() else "Hurt", "explosive", func() -> void: open = not open; refresh()); b.toggle_mode = true; b.set_pressed_no_signal(open)
	_button(acts, "Fly there", "eye", z.go); _button(acts, "Copy", "papers", func() -> void: z.copy(); z.paste()); _button(acts, "Take away", "trash", z.erase); _button(acts, "Destroy", "skull", z.destroy); more.visible = open and (not vs.is_empty() or not men.is_empty())
	if more.visible: _harm(vs, men)
	lit(z.arm)

## Everything that can go wrong with it, one by one.
func _harm(vs: Array, men: Array) -> void:
	var seen := {}
	for v: Vehicle in vs: for p: Array in z.mk.parts_of(v): if not seen.has(p[0]): seen[p[0]] = true; _button(more, p[1], p[2], _break.bind(p[0]))
	if men.is_empty() or not vs.is_empty(): return
	for q: Array in [["wound", "Wound", "bandage"], ["out", "Knock out", "bonk"], ["kill", "Kill", "skull"]]: _button(more, q[1], q[2], func() -> void: z.mk.harm(z.men().filter(func(s: Soldier) -> bool: return not s.is_human), q[0]))

func _break(part: String) -> void:
	for q: Vehicle in _vehicles(): if z.mk.parts_of(q).any(func(r: Array) -> bool: return r[0] == part): z.mk.break_part(q, part)
	refresh()

func _hold() -> void:
	var gs := z.groups(); if gs.is_empty(): return
	var on := not gs[0].hold_fire; for g in gs: g.hold_fire = on
	refresh()

func _crew() -> void:
	for v: Vehicle in _vehicles(): if v.crew_count() == 0: z.mk.crew(v, Zeus.st.fac if Zeus.st.fac in ["west", "east", "guer"] else "east", Zeus.st.first)
	refresh()

func _team() -> void: z.mk.team(z.men().filter(func(s: Soldier) -> bool: return not s.is_human)); refresh()

func _mend() -> void:
	for n: Variant in z.sel: if is_instance_valid(n): z.mk.mend(n)
	refresh()

func _ride(v: Vehicle) -> void:
	if is_instance_valid(v) and z.mk.put_me_in(v): z.close()
	else: Sfx.ui("error", -8.0)

func _be(s: Soldier) -> void: z.close(); z.mk.become(s)

func _pic(ns: Array) -> Texture2D:
	var n: Variant = ns[0]; for q: Variant in ns: if q is Vehicle: n = q; break
	if n is Vehicle: return ZeusCreate._veh_pic(n.id)
	if n is Soldier:
		var s: Soldier = n; for q: Variant in ns: if q is Soldier and q.group is AIGroup and q.group.leader == q: s = q; break
		var t := Palette.pic("men", "%s_%s" % [s.faction, s.role]); return t if t else UIKit.icon("person")
	if n is Maker.Built: var t := Palette.pic("things", n.type); return ZeusCreate.near(t, 0.82) if t else UIKit.icon("house")
	if n is Charge: return UIKit.item_icon(n.kind)
	return UIKit.icon("crate" if n is Crate else "target")

func _process(dt: float) -> void:
	_t -= dt / maxf(Engine.time_scale, 0.01); if _t <= 0.0 and visible: _t = 0.25; _words()

func _words() -> void:
	var ns := z.sel.filter(func(n: Variant) -> bool: return is_instance_valid(n)); if ns.is_empty(): return
	var gs := z.groups(); var tail := ""; if gs.size() == 1: tail = "%s, %s" % [gs[0].callsign, Zeus.deed(gs[0])]
	elif gs.size() > 1: tail = "%d groups" % gs.size()
	if ns.size() == 1:
		head.text = Zeus.title(ns[0]); var n: Variant = ns[0]; var bits := PackedStringArray()
		if n is Vehicle:
			if not n.wrecked: bits.append(n.status_line()); if n.kind != "static": bits.append("fuel %d %%" % int(n.fuel * 100.0))
			if n.drive is DriveAir and n.altitude() > 3.0: bits.append("%d m up, %d km/h" % [int(n.altitude()), int(n.linear_velocity.length() * 3.6)])
			if not n.wrecked: bits.append("%d on board" % n.crew_count() if n.crew_count() > 0 else "empty")
		elif n is Soldier: bits.append("dead" if n.dead else ("out cold" if n.unconscious else _health(n))); if n.weapon: bits.append(n.weapon.def.name)
		if tail != "": bits.append(tail)
		sub.text = "   " + ", ".join(bits); return
	var nm := ns.filter(func(n: Variant) -> bool: return n is Soldier).size(); var nv := ns.filter(func(n: Variant) -> bool: return n is Vehicle).size(); var no := ns.size() - nm - nv; var t := PackedStringArray(); if nm > 0: t.append("%d men" % nm if nm > 1 else "1 man")
	if nv > 0: t.append("%d vehicles" % nv if nv > 1 else "1 vehicle")
	if no > 0: t.append("%d things" % no if no > 1 else "1 thing")
	head.text = ", ".join(t); sub.text = "   " + tail

static func _health(s: Soldier) -> String:
	if s.blood < 0.6: return "bleeding badly"
	return "in pain" if s.pain > 0.35 else ("hurt" if s.blood < 0.93 or s.pain > 0.08 else "well")
