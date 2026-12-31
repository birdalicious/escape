extends Control
## The main menu: escape, sandbox, settings, help. Remembers what was chosen last time.

const TIMES := [[5.9, "Dawn"], [9.0, "Morning"], [13.0, "Midday"], [18.7, "Evening"], [22.5, "Night"]]
const SKIES := [[0.08, "Clear"], [0.35, "Some clouds"], [0.65, "Cloudy"], [0.95, "Grey"]]
var scene: MenuScene; var logo := Logo.new(); var main := VBoxContainer.new(); var hold := CenterContainer.new(); var open: Control; var o := {"s_map": "proving_ground", "s_side": "west", "s_hour": 9.0, "s_sky": 0.35, "e_map": "gloopnarus", "e_prison": "", "e_hour": 5.9, "e_sky": 0.35, "e_friends": 1}

func _ready() -> void:
	get_tree().paused = false; Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; theme = UIKit.theme(); o.merge(Game.settings.get("menu", {}), true); Game.mode = null; Fx.reset(); scene = MenuScene.new(); add_child(scene)
	var sh := TextureRect.new(); var gt := GradientTexture2D.new(); var g := Gradient.new(); g.set_color(0, Color(0.03, 0.04, 0.02, 0.88)); g.set_color(1, Color(0.03, 0.04, 0.02, 0.0)); gt.gradient = g; gt.fill_to = Vector2(1, 0); sh.texture = gt; sh.set_anchors_preset(PRESET_LEFT_WIDE); sh.offset_right = 1050; sh.mouse_filter = MOUSE_FILTER_IGNORE; add_child(sh)
	logo.position = Vector2(90, 84); add_child(logo); add_child(main); main.position = Vector2(92, 392); main.add_theme_constant_override("separation", 12); _item("Escape", "exit", "Break out of prison, find a map, get off the island", _escape); _item("Sandbox", "crate", "Every weapon and vehicle to play with, and battles on demand", _sandbox)
	_item("Import an Arma map", "map", "Rebuild a map from your own Arma 2 or Arma 3 folder, for private tries", _import); _item("Settings", "gear", "Graphics, sound, keys, difficulty", func() -> void: _show_panel(SettingsPanel.new())); _item("How to play", "question", "The controls that matter on one page", func() -> void: _show_panel(HelpPanel.new())); _item("Quit", "back", "Back to the real world", func() -> void: get_tree().quit())
	hold.set_anchors_preset(PRESET_FULL_RECT); hold.mouse_filter = MOUSE_FILTER_IGNORE; add_child(hold); var l := UIKit.label("Gloopnarus is 15 km across. Bring snacks.", 18, UIKit.MUTED); l.set_anchors_preset(PRESET_BOTTOM_LEFT); l.position = Vector2(96, size.y - 58); l.offset_top = -58; l.offset_left = 96; add_child(l); Sfx.music("menu", -9.0)

func _item(text: String, ic: String, sub: String, cb: Callable) -> void:
	var b := UIKit.button(text, cb, ic, 430.0); b.custom_minimum_size.y = 66; b.alignment = HORIZONTAL_ALIGNMENT_LEFT; b.add_theme_font_size_override("font_size", 30); b.add_theme_font_override("font", UIKit.head2()); b.add_theme_constant_override("icon_max_width", 32); b.add_theme_constant_override("h_separation", 18); b.tooltip_text = sub; main.add_child(b)

func _show_panel(p: Control) -> void:
	_close(); open = p; hold.mouse_filter = MOUSE_FILTER_STOP; hold.add_child(p); main.visible = false; logo.visible = false; if p.has_signal("closed"): p.connect("closed", _close)

func _close() -> void:
	if open: open.queue_free(); open = null
	hold.mouse_filter = MOUSE_FILTER_IGNORE; main.visible = true; logo.visible = true; Game.save_settings()

func _input(e: InputEvent) -> void:
	if open and e.is_action_pressed("pause", false): get_viewport().set_input_as_handled(); _close()

func _panel(title: String, text: String, go: Callable) -> VBoxContainer:
	var p := PanelContainer.new(); p.custom_minimum_size.x = 1040; var v := VBoxContainer.new(); v.add_theme_constant_override("separation", 14); p.add_child(v); v.add_child(UIKit.label(title, 40, UIKit.PAPER, UIKit.head())); var l := UIKit.label(text, 20, UIKit.MUTED); l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; l.custom_minimum_size.x = 980; v.add_child(l); var rows := VBoxContainer.new(); rows.add_theme_constant_override("separation", 12); v.add_child(rows)
	var h := HBoxContainer.new(); h.alignment = BoxContainer.ALIGNMENT_END; h.add_theme_constant_override("separation", 14); v.add_child(h); h.add_child(UIKit.button("Back", _close, "back", 150.0)); var b := UIKit.button("Start", go, "enter", 220.0); b.add_theme_font_size_override("font_size", 26); b.custom_minimum_size.y = 58; h.add_child(b); _show_panel(p); b.grab_focus(); return rows

func _row(to: Control, title: String, choices: Array, key: String, cb := Callable()) -> void:
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 6); to.add_child(h); var l := UIKit.label(title, 21); l.custom_minimum_size.x = 210; h.add_child(l); var bs := []; var fl := HFlowContainer.new(); fl.size_flags_horizontal = SIZE_EXPAND_FILL; fl.add_theme_constant_override("h_separation", 6); fl.add_theme_constant_override("v_separation", 6); h.add_child(fl)
	for c: Array in choices:
		var b := UIKit.button(c[1], func() -> void: pass); b.toggle_mode = true; b.set_pressed_no_signal(_same(o[key], c[0])); fl.add_child(b); bs.append([b, c[0]])
		b.pressed.connect(func() -> void: o[key] = c[0]; for q: Array in bs: (q[0] as Button).set_pressed_no_signal(_same(q[1], c[0])); if cb.is_valid(): cb.call(c[0]))

static func _same(a: Variant, b: Variant) -> bool: return is_equal_approx(a, b) if a is float and b is float else a == b

## Maps the player can choose: the two that come with the game and everything imported into user://maps.
static func maps() -> Array:
	var r := [["proving_ground", "Proving ground (2 km)"], ["gloopnarus", "Gloopnarus (15 km)"]]
	for m in ImportScreen.imported(): r.append([m.dir, "%s (%d km)" % [m.title, roundi(m.size / 1000.0)]])
	return r

func _import() -> void:
	var p := ImportScreen.new(); p.play.connect(_play_on); _show_panel(p)

## From the import screen straight to the choices for a mode, with the new map picked.
func _play_on(mode: String, dir: String) -> void:
	if mode == "sandbox": o.s_map = dir; _sandbox(); return
	o.e_map = dir; o.e_prison = ""; _escape()

func _sandbox() -> void:
	if not maps().any(func(m: Array) -> bool: return m[0] == o.s_map): o.s_map = "proving_ground"
	var v := _panel("Sandbox", "All vehicles, weapons and troops to try out. %s opens the menu that makes anything appear. %s is Zeus: the same from above, with orders for every group." % [Game.key_name("sandbox_menu"), Game.key_name("zeus")], _start_sandbox); _row(v, "Map", maps(), "s_map"); _row(v, "You fight for", [["west", "West"], ["east", "East"], ["guer", "Rebels"]], "s_side"); _row(v, "Time", TIMES, "s_hour"); _row(v, "Sky", SKIES, "s_sky")

func _start_sandbox() -> void:
	_go("sandbox", {"map": o.s_map, "faction": o.s_side, "hour": o.s_hour, "overcast": o.s_sky})

func _escape() -> void:
	var l := [["gloopnarus", "Gloopnarus (15 km)"]]; for m in ImportScreen.imported(): if m.prison: l.append([m.dir, "%s (%d km)" % [m.title, roundi(m.size / 1000.0)]])
	if not l.any(func(m: Array) -> bool: return m[0] == o.e_map): o.e_map = "gloopnarus"; o.e_prison = ""
	var where: String = l.filter(func(m: Array) -> bool: return m[0] == o.e_map)[0][1]
	var v := _panel("Escape", "You are in prison on %s. Get out, take what the guards carry, and find a soldier with a map. The question marks on it may hold weapons or vehicles. Do not linger: the more noise you make, the more they send, and they send it from real bases. Reach a landing zone and get away." % where.get_slice(" (", 0), _start_escape)
	if l.size() > 1: _row(v, "Map", l, "e_map", func(_m: String) -> void: o.e_prison = ""; _escape())
	var ps := [["", "Surprise me"]]; for s: Dictionary in _sites(o.e_map): if s.kind == "prison": ps.append([s.id, s.name])
	_row(v, "Prison", ps, "e_prison"); _row(v, "Cellmates", [[0, "Just me"], [1, "One"], [2, "Two"], [3, "Three"]], "e_friends"); _row(v, "Time", TIMES, "e_hour"); _row(v, "Sky", SKIES, "e_sky"); o["diff"] = Game.settings.difficulty; _row(v, "Difficulty", [[0, "Cosy"], [1, "Regular"], [2, "Tough"], [3, "Milsim"]], "diff", func(d: int) -> void: Game.set_setting("difficulty", d))

static func _sites(map: String) -> Array:
	var j: Variant = JSON.parse_string(FileAccess.get_file_as_string((map if map.contains("/") else "res://assets/terrain/%s/" % map) + "locations.json")); return j if j is Array else []

func _start_escape() -> void:
	_go("escape", {"map": o.e_map, "prison": o.e_prison, "friends": int(o.e_friends), "hour": o.e_hour, "overcast": o.e_sky})

func _go(mode: String, opts: Dictionary) -> void:
	Game.settings["menu"] = o; Game.save_settings(); scene.cheer(); Sfx.music(""); hold.visible = false; var c := ColorRect.new(); c.color = Color(0.135, 0.165, 0.105, 0.0); c.set_anchors_preset(PRESET_FULL_RECT); add_child(c); var tw := create_tween(); tw.tween_interval(0.35); tw.tween_property(c, "color:a", 1.0, 0.35); tw.tween_callback(func() -> void: Game.start(mode, opts))
