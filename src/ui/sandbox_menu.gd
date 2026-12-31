class_name SandboxMenu
extends Control
## F6: vehicles, troops, ready-made battles, gear and world settings, all with pictures.

const GEAR := {"Weapons": [0, 1, 2, 3], "Ammunition": [4, 5], "Parts": [6], "Explosives": [7], "Medical": [8], "Head": [9], "Vests": [10], "Backpacks": [11], "Tools": [12]}
const TROOPS := Palette.GROUPS
const ORDERS := [["join", "Join me"], ["guard", "Guard the spot"], ["attack", "Attack"], ["patrol", "Patrol"], ["hunt", "Hunt me"], ["garrison", "Hold the houses"]]
static var st := {"tab": "Vehicles", "cat": "All", "pal": "", "crew": "", "inside": false, "fly": false, "fac": "west", "order": "join", "dist": 0.0, "gear": "Weapons", "role_fac": "west"}
var pc: PlayerController; var mode: GameMode; var mk: Maker; var tabs := {}; var body := VBoxContainer.new(); var opts := HFlowContainer.new(); var panel := PanelContainer.new()

func _init(c: PlayerController, m: GameMode) -> void:
	pc = c; mode = m; mk = m.maker; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme()

func _ready() -> void:
	var bg := ColorRect.new(); bg.color = Color(0.03, 0.04, 0.02, 0.35); bg.set_anchors_preset(PRESET_FULL_RECT); add_child(bg); var cc := CenterContainer.new(); cc.set_anchors_preset(PRESET_FULL_RECT); add_child(cc); cc.add_child(panel); panel.custom_minimum_size = Vector2(1560, 880)
	var v := VBoxContainer.new(); panel.add_child(v); v.add_theme_constant_override("separation", 12); var top := HBoxContainer.new(); v.add_child(top); var t := UIKit.label("Sandbox", 38, UIKit.PAPER, UIKit.head()); t.size_flags_horizontal = SIZE_EXPAND_FILL; top.add_child(t)
	for q: Array in [["Vehicles", "tank"], ["Troops", "formation"], ["Battles", "attack"], ["Gear", "gun"], ["World", "clock"]]: var b := UIKit.button(q[0], func() -> void: show_tab(q[0]), q[1], 150.0); b.toggle_mode = true; b.add_theme_font_size_override("font_size", 22); tabs[q[0]] = b; top.add_child(b)
	top.add_child(UIKit.button("Close", close, "back")); opts.add_theme_constant_override("h_separation", 10); opts.add_theme_constant_override("v_separation", 8); v.add_child(opts); var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; v.add_child(sc); body.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_theme_constant_override("separation", 12); sc.add_child(body); show_tab(st.tab)

func _input(e: InputEvent) -> void:
	if e.is_action_pressed("pause", false) or e.is_action_pressed("sandbox_menu", false): get_viewport().set_input_as_handled(); close()

func close() -> void: pc.close_screen()

func show_tab(n: String) -> void:
	st.tab = n; for k: String in tabs: (tabs[k] as Button).set_pressed_no_signal(k == n)
	for c in body.get_children() + opts.get_children(): c.queue_free()
	match n:
		"Vehicles": _vehicles()
		"Troops": _troops()
		"Battles": _battles()
		"Gear": _gear()
		"World": _world()

# ---------------------------------------------------------------- building blocks
func _chips(title: String, key: String, choices: Array, redo := true) -> void:
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 4); opts.add_child(h); if title != "": h.add_child(UIKit.label(title, 18, UIKit.MUTED))
	var bs := []
	for c: Array in choices:
		var b := UIKit.button(c[1], func() -> void: pass); b.toggle_mode = true; b.set_pressed_no_signal(st[key] == c[0]); b.add_theme_font_size_override("font_size", 18); h.add_child(b); bs.append([b, c[0]])
		b.pressed.connect(func() -> void: st[key] = c[0]; for q: Array in bs: (q[0] as Button).set_pressed_no_signal(q[1] == c[0]); if redo: show_tab(st.tab))
	var sp := Control.new(); sp.custom_minimum_size.x = 14; h.add_child(sp)

func _tick(text: String, on: bool, cb: Callable, to: Control = null) -> void:
	var c := CheckButton.new(); c.text = text; c.button_pressed = on; c.toggled.connect(func(v: bool) -> void: Sfx.ui("click", -8.0); cb.call(v)); (to if to else opts).add_child(c)

func _grid() -> HFlowContainer:
	var g := HFlowContainer.new(); g.add_theme_constant_override("h_separation", 12); g.add_theme_constant_override("v_separation", 12); g.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_child(g); return g

func _card(to: Control, pic: Texture2D, title: String, sub: String, sz: Vector2, cb: Callable) -> Button:
	var b := UIKit.button("", cb); b.custom_minimum_size = sz; to.add_child(b); var v := VBoxContainer.new(); v.set_anchors_preset(PRESET_FULL_RECT); v.offset_left = 8; v.offset_right = -8; v.offset_top = 6; v.offset_bottom = -8; v.mouse_filter = MOUSE_FILTER_IGNORE; v.add_theme_constant_override("separation", 0); b.add_child(v)
	var r := TextureRect.new(); r.texture = pic; r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; r.size_flags_vertical = SIZE_EXPAND_FILL; r.mouse_filter = MOUSE_FILTER_IGNORE; v.add_child(r)
	var l := UIKit.label(title, 18, UIKit.PAPER, UIKit.bold()); l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; l.clip_text = true; v.add_child(l)
	if sub != "": var s := UIKit.label(sub, 15, UIKit.MUTED); s.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; s.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; s.clip_text = true; v.add_child(s)
	return b

# ---------------------------------------------------------------- vehicles
func _vehicles() -> void:
	var cs := []; for k: String in Palette.VEHICLES: cs.append([k, k])
	_chips("", "cat", cs); _chips("Paint", "pal", [["", "Own"], ["west", "West"], ["east", "East"], ["guer", "Rebel"], ["civ", "Civil"]], false); _chips("Crew", "crew", [["", "Empty"], ["mine", "Friends"], ["enemy", "Enemies"]], false)
	_tick("Put me inside", st.inside, func(v: bool) -> void: st.inside = v); _tick("Aircraft start in the air", st.fly, func(v: bool) -> void: st.fly = v); var g := _grid()
	for id: String in VDB.ids():
		if not Palette.in_cat(id, st.cat): continue
		var d := VDB.get_def(id); var pic: Texture2D = load("res://assets/ui/vehicles/%s.png" % id) if ResourceLoader.exists("res://assets/ui/vehicles/%s.png" % id) else UIKit.icon("wheel")
		var guns := PackedStringArray(); for t: Dictionary in d.turrets: for w: String in t.weapons: if DB.WEAPONS.has(w): guns.append(DB.WEAPONS[w].name)
		_card(g, pic, d.name, ", ".join(guns) if not guns.is_empty() else "%d seats" % (d.seats as Array).size(), Vector2(232, 176), func() -> void: _make_vehicle(id, d))

func _make_vehicle(id: String, d: Dictionary) -> void:
	var fly: bool = st.fly and d.kind in ["heli", "plane"] and (st.inside or st.crew != ""); var inside: bool = st.inside; mk.add_vehicle(id, st.pal, st.crew, inside, fly); pc.hud.note("%s delivered" % d.name, "crate"); if inside: close()

# ---------------------------------------------------------------- troops
func _troops() -> void:
	_chips("Side", "fac", [["west", "West"], ["east", "East"], ["guer", "Rebels"]]); _chips("Order", "order", ORDERS, false); _chips("Where", "dist", [[0.0, "Here"], [100.0, "100 m"], [300.0, "300 m"], [600.0, "600 m"]], false); var g := _grid(); var f: Dictionary = Loadouts.FACTIONS[st.fac]
	for t: Array in TROOPS:
		var fac: String = st.fac; if t[0] == "guards": fac = "guard" if st.fac == "east" else ""
		if fac == "" or t[0] == "specops" and not f.roles.has("specops") or t[0] == "aa_team" and not f.roles.has("aa"): continue
		var roles: Array = Loadouts.GROUPS[t[0]]; var n := {}; for r: String in roles: n[r] = n.get(r, 0) + 1
		var bits := PackedStringArray(); for r: String in n: bits.append(("%d x " % n[r] if n[r] > 1 else "") + Loadouts.role_name(r).to_lower())
		var c := _card(g, null, t[1], "%d men" % roles.size(), Vector2(356, 190), func() -> void: mk.add_group(fac, t[0], st.order, st.dist); pc.hud.note("%s on the way" % t[1], "formation"))
		var pics := HBoxContainer.new(); pics.alignment = BoxContainer.ALIGNMENT_CENTER; pics.add_theme_constant_override("separation", 0); pics.set_anchors_preset(PRESET_TOP_WIDE); pics.offset_top = 12; pics.offset_left = 8; pics.offset_right = -8; pics.mouse_filter = MOUSE_FILTER_IGNORE; c.add_child(pics)
		var seen := 0
		for r: String in roles:
			var rd: Dictionary = f.roles.get(r, {}) if fac != "guard" else Loadouts.FACTIONS.guard.roles.get(r, {}); var id: String = rd.get("launcher", rd.get("primary", f.rifle if fac != "guard" else "smg_9")); if id == "": id = rd.get("handgun", "pistol_9")
			if seen >= 4: break
			seen += 1; var tr := TextureRect.new(); tr.texture = UIKit.item_icon(id); tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; tr.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; tr.custom_minimum_size = Vector2(82, 74); tr.mouse_filter = MOUSE_FILTER_IGNORE; pics.add_child(tr)
		var l := UIKit.label(", ".join(bits), 15, UIKit.MUTED); l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; l.set_anchors_preset(PRESET_TOP_WIDE); l.offset_top = 88; l.offset_left = 14; l.offset_right = -14; l.mouse_filter = MOUSE_FILTER_IGNORE; c.add_child(l)

# ---------------------------------------------------------------- battles
func _battles() -> void:
	opts.add_child(UIKit.label("Battles are set up around the direction you are looking in. On the map, right-click a spot for more.", 19, UIKit.MUTED)); var g := _grid()
	for b: Array in Maker.BATTLES:
		var c := UIKit.button("", func() -> void: close(); mk.fight(b[0])); c.custom_minimum_size = Vector2(490, 124); g.add_child(c); var h := HBoxContainer.new(); h.set_anchors_preset(PRESET_FULL_RECT); h.offset_left = 18; h.offset_right = -14; h.mouse_filter = MOUSE_FILTER_IGNORE; h.add_theme_constant_override("separation", 18); c.add_child(h)
		var r := TextureRect.new(); r.texture = UIKit.icon(b[3]); r.modulate = UIKit.ACCENT; r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; r.custom_minimum_size.x = 62; r.mouse_filter = MOUSE_FILTER_IGNORE; h.add_child(r)
		var v := VBoxContainer.new(); v.alignment = BoxContainer.ALIGNMENT_CENTER; v.size_flags_horizontal = SIZE_EXPAND_FILL; v.mouse_filter = MOUSE_FILTER_IGNORE; h.add_child(v); v.add_child(UIKit.label(b[1], 25, UIKit.PAPER, UIKit.head2())); var l := UIKit.label(b[2], 17, UIKit.MUTED); l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; v.add_child(l)

# ---------------------------------------------------------------- gear
func _gear() -> void:
	_chips("Uniform", "role_fac", [["west", "West"], ["east", "East"], ["guer", "Rebel"], ["guard", "Prison guard"], ["prisoner", "Prisoner"], ["civ", "Civilian"]]); var h := HFlowContainer.new(); h.add_theme_constant_override("h_separation", 6); h.add_theme_constant_override("v_separation", 6); body.add_child(h); h.add_child(UIKit.label("Become a", 19, UIKit.MUTED))
	for r: String in Loadouts.FACTIONS[st.role_fac].roles: h.add_child(UIKit.button(Loadouts.role_name(r), func() -> void: mode.respawn_as(st.role_fac, r); pc.hud.note("New uniform: " + Loadouts.role_name(r).to_lower(), "person", UIKit.ACCENT)))
	var h2 := HBoxContainer.new(); body.add_child(h2); h2.add_theme_constant_override("separation", 6); h2.add_child(UIKit.label("Or take one thing", 19, UIKit.MUTED))
	for k: String in GEAR: var b := UIKit.button(k, func() -> void: st.gear = k; show_tab("Gear")); b.toggle_mode = true; b.set_pressed_no_signal(st.gear == k); h2.add_child(b)
	var g := _grid()
	for i: int in GEAR[st.gear]: for id: String in Sandbox._stock(i): _card(g, UIKit.item_icon(id), DB.item_name(id), "%.1f kg" % DB.item_mass(id), Vector2(206, 138), func() -> void: give(id))

func give(id: String) -> void:
	var s := pc.s; var i := s.inv; if s.dead: return
	if DB.WEAPONS.has(id):
		var w := Firearm.new(id); var k: String = w.def.slot; w.load_mag(w.def.mags[0]); if w.def.get("rail", false): w.attach("optic_4x" if w.id in ["dmr_762", "gpmg_762"] else ("optic_sniper" if w.id in ["sniper_338", "amr_50"] else "optic_rds"))
		if w.id == "svd_762": w.attach("optic_pso")
		i.set(k, w); i.add(w.def.mags[0], 2 if k == "launcher" else 6); i.changed.emit(); s.refresh_weapon(); s.select(k, true)
	elif DB.ATTACH.has(id):
		if s.weapon and InventoryScreen.attachable(s.weapon, id): s.weapon.attach(id); s.rig.set_weapon(s.weapon); i.changed.emit()
		else: i.add(id, 1); pc.hud.note("Does not fit the weapon in your hands, it is in your pocket", "optic"); return
	elif id == "nvg": i.nvg = true; s.rig.refresh_gear(); i.changed.emit()
	elif DB.GEAR.has(id): i.set(DB.GEAR[id].slot, id); s.rig.refresh_gear(); i.changed.emit()
	else: i.add(id, 4 if DB.MAGS.has(id) or id in ["item_bandage"] else 1)
	Sfx.ui("pickup" if Sfx.has("pickup") else "click", -6.0); pc.hud.note(DB.item_name(id), "backpack")

# ---------------------------------------------------------------- world
func _slide(text: String, v: float, a: float, b: float, step: float, show: Callable, cb: Callable) -> void:
	var h := HBoxContainer.new(); body.add_child(h); var l := UIKit.label(text, 21); l.custom_minimum_size.x = 260; h.add_child(l); var s := HSlider.new(); s.min_value = a; s.max_value = b; s.step = step; s.value = v; s.custom_minimum_size.x = 620; s.size_flags_vertical = SIZE_SHRINK_CENTER; h.add_child(s)
	var o := UIKit.label(show.call(v), 21, UIKit.ACCENT); o.custom_minimum_size.x = 130; h.add_child(o); s.value_changed.connect(func(x: float) -> void: o.text = show.call(x); cb.call(x))

func _world() -> void:
	var w := Game.world; _slide("Time of day", w.hour, 0.0, 23.95, 0.05, func(x: float) -> String: return "%02d:%02d" % [int(x), int(fmod(x, 1.0) * 60.0)], func(x: float) -> void: w.set_time(x)); _slide("Clouds", w.overcast, 0.0, 1.0, 0.01, func(x: float) -> String: return "%d %%" % int(x * 100.0), func(x: float) -> void: w.overcast = x; w.set_time(w.hour))
	_slide("Clock speed", w.time_speed, 0.0, 120.0, 1.0, func(x: float) -> String: return "x%d" % int(x), func(x: float) -> void: w.time_speed = x); _slide("Game speed", Engine.time_scale, 0.1, 1.0, 0.05, func(x: float) -> String: return "%d %%" % int(x * 100.0), func(x: float) -> void: Engine.time_scale = x)
	var h := HFlowContainer.new(); h.add_theme_constant_override("h_separation", 24); body.add_child(h)
	for q: Array in [["god", "I cannot be hurt"], ["ammo", "Endless ammunition"], ["stamina", "Never tired"], ["fuel", "Endless fuel"]]: _tick(q[1], Game.cheats[q[0]], func(v: bool) -> void: Game.cheats[q[0]] = v, h)
	_tick("AI stands still", w.ai.frozen, func(v: bool) -> void: w.ai.frozen = v, h); var g := _grid(); var veh := pc.s.vehicle as Vehicle
	var acts := [["Patch me up", "medkit", func() -> void: pc.s.full_heal()], ["Fix, fuel and rearm my vehicle", "wrench", func() -> void: if veh and is_instance_valid(veh): veh.repair(true); veh.rearm(); veh.fuel = 1.0], ["Fly around (free camera)", "eye", func() -> void: pc.open_screen(FreeCam.new(pc))], ["Zeus: everything from above", "crown", func() -> void: mode.open_zeus()],
		["Clear away the fallen and wrecks", "trash", func() -> void: mk.clean_up()], ["Send everybody away", "exit", func() -> void: mk.clean_up(true)], ["Stop the waves", "cease", func() -> void: mk.waves = {}], ["Open the map", "map", func() -> void: pc.open_map()]]
	if mode is Sandbox: acts.insert(4, ["Back to the start", "flag", func() -> void: close(); (mode as Sandbox).go_home()])
	for a: Array in acts: var b := UIKit.button(a[0], a[2], a[1], 372.0); b.custom_minimum_size.y = 62; b.add_theme_font_size_override("font_size", 21); g.add_child(b)
