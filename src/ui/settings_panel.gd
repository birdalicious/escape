class_name SettingsPanel
extends PanelContainer
## Tabs for graphics, sound, game and keys. Changes apply immediately and are saved.

signal closed
var tabs := {}; var body := VBoxContainer.new(); var waiting: Button; var wait_action := ""

func _init() -> void:
	theme = UIKit.theme(); custom_minimum_size = Vector2(880, 700)

func _ready() -> void:
	var v := VBoxContainer.new(); add_child(v); var top := HBoxContainer.new(); v.add_child(top); var t := UIKit.label("Settings", 34, UIKit.PAPER, UIKit.head()); t.size_flags_horizontal = SIZE_EXPAND_FILL; top.add_child(t)
	for n: String in ["Game", "Graphics", "Sound", "Keys"]: var b := UIKit.button(n, func() -> void: show_tab(n)); b.toggle_mode = true; tabs[n] = b; top.add_child(b)
	top.add_child(UIKit.button("Done", func() -> void: closed.emit(), "back")); var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; v.add_child(sc); body.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_theme_constant_override("separation", 6); sc.add_child(body); show_tab("Game")

func show_tab(n: String) -> void:
	for k: String in tabs: (tabs[k] as Button).set_pressed_no_signal(k == n)
	for c in body.get_children(): c.queue_free()
	match n:
		"Game":
			slider("Mouse speed", "sensitivity", 0.1, 4.0, 0.05); slider("Mouse speed when aiming", "ads_sensitivity", 0.1, 2.0, 0.05); check("Invert mouse up/down", "invert_y"); slider("Field of view", "fov", 60, 110, 1); check("Aim with one click (off: hold)", "ads_toggle"); check("Lean stays on (off: hold)", "lean_toggle"); check("Hip crosshair", "crosshair"); check("Allow third-person view", "third_person_ok")
			choice("Difficulty", "difficulty", ["Cosy", "Regular", "Tough", "Milsim"]); slider("Head bob", "head_bob", 0.0, 1.0, 0.05); slider("Screen shake", "screen_shake", 0.0, 1.5, 0.05); slider("HUD size", "hud_scale", 0.7, 1.4, 0.05)
		"Graphics":
			preset(); check("Fullscreen", "fullscreen"); check("Vertical sync", "vsync"); slider("Render scale", "render_scale", 0.5, 1.0, 0.05); choice("Smoothing (MSAA)", "msaa", ["Off", "2x", "4x"]); check("Temporal smoothing (TAA)", "taa"); choice("Shadows", "shadow_quality", ["Low", "Medium", "High", "Ultra"]); slider("Terrain view distance (m)", "view_distance", 1500, 10000, 250); slider("Object distance (m)", "object_distance", 600, 4000, 100); slider("Tree density", "tree_density", 0.3, 1.0, 0.05); slider("Grass density", "grass_density", 0.0, 1.0, 0.05)
			check("Ambient occlusion", "ssao"); check("Volumetric fog", "volumetric_fog"); check("Bounce light (SSIL)", "ssil"); check("Glow", "glow"); check("Show frames per second", "show_fps")
		"Sound": slider("Everything", "vol_master", 0.0, 1.0, 0.01); slider("Effects", "vol_sfx", 0.0, 1.0, 0.01); slider("Voices", "vol_voice", 0.0, 1.0, 0.01); slider("Music", "vol_music", 0.0, 1.0, 0.01); slider("Interface", "vol_ui", 0.0, 1.0, 0.01); check("Echoes off hills and houses", "echo")
		"Keys":
			for a: String in Game.ACTIONS: key(a)
			body.add_child(UIKit.button("Put all keys back to default", func() -> void: reset_keys(), "back"))

func _line(text: String, c: Control) -> void:
	var h := HBoxContainer.new(); var l := UIKit.label(text, 20); l.size_flags_horizontal = SIZE_EXPAND_FILL; h.add_child(l); h.add_child(c); h.custom_minimum_size.y = 38; body.add_child(h)

func slider(text: String, k: String, a: float, b: float, step: float) -> void:
	var h := HBoxContainer.new(); var s := HSlider.new(); s.min_value = a; s.max_value = b; s.step = step; s.value = Game.settings[k]; s.custom_minimum_size.x = 300; s.size_flags_vertical = SIZE_SHRINK_CENTER; var l := UIKit.label(fmt(s.value, step), 20, UIKit.ACCENT); l.custom_minimum_size.x = 70; l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	s.value_changed.connect(func(v: float) -> void: l.text = fmt(v, step); Game.settings[k] = v; Game.apply_settings()); s.drag_ended.connect(func(_c: bool) -> void: Game.save_settings()); h.add_child(s); h.add_child(l); _line(text, h)

static func fmt(v: float, step: float) -> String: return str(int(v)) if step >= 1.0 else "%.2f" % v

func check(text: String, k: String) -> void:
	var c := CheckButton.new(); c.button_pressed = Game.settings[k]; c.toggled.connect(func(on: bool) -> void: Sfx.ui("click", -8.0); Game.set_setting(k, on)); _line(text, c)

func choice(text: String, k: String, names: Array) -> void:
	var o := OptionButton.new(); for n: String in names: o.add_item(n)
	o.select(int(Game.settings[k])); o.custom_minimum_size.x = 200; o.item_selected.connect(func(i: int) -> void: Sfx.ui("click", -8.0); Game.set_setting(k, i)); _line(text, o)

const PRESETS := {"Potato": {"render_scale": 0.6, "msaa": 0, "shadow_quality": 0, "view_distance": 2000.0, "object_distance": 800.0, "tree_density": 0.6, "grass_density": 0.2, "ssao": false, "volumetric_fog": false, "ssil": false, "glow": false}, "Medium": {"render_scale": 0.85, "msaa": 0, "shadow_quality": 1, "view_distance": 3000.0, "object_distance": 1300.0, "tree_density": 0.85, "grass_density": 0.5, "ssao": true, "volumetric_fog": false, "ssil": false, "glow": true},
	"High": {"render_scale": 1.0, "msaa": 1, "shadow_quality": 2, "view_distance": 4500.0, "object_distance": 1800.0, "tree_density": 1.0, "grass_density": 0.8, "ssao": true, "volumetric_fog": true, "ssil": false, "glow": true}, "Ultra": {"render_scale": 1.0, "msaa": 2, "shadow_quality": 3, "view_distance": 8000.0, "object_distance": 3000.0, "tree_density": 1.0, "grass_density": 1.0, "ssao": true, "volumetric_fog": true, "ssil": true, "glow": true}}
func preset() -> void:
	var h := HBoxContainer.new()
	for n: String in PRESETS: h.add_child(UIKit.button(n, func() -> void: Game.settings.merge(PRESETS[n], true); Game.apply_settings(); Game.save_settings(); show_tab("Graphics")))
	_line("Quick pick", h)

func key(a: String) -> void:
	var b := UIKit.button(Game.key_name(a), func() -> void: pass, "", 190.0); b.pressed.connect(func() -> void: waiting = b; wait_action = a; b.text = "press a key…"); _line(Game.ACTIONS[a][0], b)

func reset_keys() -> void:
	for a: String in Game.ACTIONS: Game.rebind(a, Game.event_from(Game.ACTIONS[a][1]))
	show_tab("Keys")

func _input(e: InputEvent) -> void:
	if waiting == null or not is_instance_valid(waiting): return
	if e is InputEventKey and e.pressed and not e.echo or e is InputEventMouseButton and e.pressed and e.button_index not in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		get_viewport().set_input_as_handled(); if not (e is InputEventKey and (e as InputEventKey).physical_keycode == KEY_ESCAPE and wait_action != "pause"): Game.rebind(wait_action, e)
		waiting.text = Game.key_name(wait_action); waiting = null
