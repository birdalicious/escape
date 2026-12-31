class_name ZeusBar
extends PanelContainer
## The top of the Zeus screen: clock, weather, speed of the game and a few switches.

var z: Zeus; var row := HBoxContainer.new(); var stop: Button; var hour: HSlider; var sw := {}; var _t := 0.0

func _init(zeus: Zeus) -> void:
	z = zeus; set_anchors_preset(PRESET_TOP_WIDE); offset_left = 12; offset_right = -12; offset_top = 10; offset_bottom = 58; add_theme_stylebox_override("panel", UIKit.box(UIKit.PANEL, 12, 1, UIKit.LINE, 7))

func _ready() -> void:
	add_child(row); row.add_theme_constant_override("separation", 8); var w := z.world
	var i := TextureRect.new(); i.texture = UIKit.icon("crown"); i.modulate = UIKit.ACCENT; i.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; i.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; i.custom_minimum_size = Vector2(30, 30); row.add_child(i); row.add_child(UIKit.label("Zeus", 24, UIKit.PAPER, UIKit.head()))
	stop = ZeusCreate.slim(UIKit.button("Pause", func() -> void: z.set_stop(not get_tree().paused), "clock")); stop.toggle_mode = true; stop.custom_minimum_size.x = 104; row.add_child(stop)
	hour = _slide("Time", w.hour, 0.0, 23.95, 0.05, 170.0, func(x: float) -> String: return "%02d:%02d" % [int(x), int(fmod(x, 1.0) * 60.0)], func(x: float) -> void: w.set_time(x))
	_slide("Clouds", w.overcast, 0.0, 1.0, 0.01, 90.0, func(x: float) -> String: return "%d %%" % int(x * 100.0), func(x: float) -> void: w.overcast = x; w.set_time(w.hour))
	_slide("Speed", Engine.time_scale, 0.1, 1.0, 0.05, 90.0, func(x: float) -> String: return "%d %%" % int(round(x * 100.0)), func(x: float) -> void: Engine.time_scale = x)
	_switch("safe", "My body is safe", "heart", func() -> bool: return Zeus.st.safe, func(on: bool) -> void: Zeus.st.safe = on; Game.away = on); _switch("still", "AI stands still", "hold", func() -> bool: return w.ai != null and w.ai.frozen, func(on: bool) -> void: if w.ai: w.ai.frozen = on); _switch("lines", "Orders", "goto", func() -> bool: return Zeus.st.lines, func(on: bool) -> void: Zeus.st.lines = on)
	var gap := Control.new(); gap.size_flags_horizontal = SIZE_EXPAND_FILL; row.add_child(gap)
	for q: Array in [["Undo", "back", z.undo], ["Map", "map", z.open_map], ["Tidy up", "trash", func() -> void: z.mk.clean_up(); z.select([])]]: row.add_child(ZeusCreate.slim(UIKit.button(q[0], q[2], q[1])))
	_switch("keys", "Keys", "key", func() -> bool: return z.keys != null, func(_on: bool) -> void: z.show_keys()); row.add_child(ZeusCreate.slim(UIKit.button("Back", z.close, "exit")))

func _slide(text: String, v: float, a: float, b: float, step: float, wide: float, show: Callable, cb: Callable) -> HSlider:
	row.add_child(UIKit.label(text, 17, UIKit.MUTED)); var s := HSlider.new(); s.min_value = a; s.max_value = b; s.step = step; s.value = v; s.custom_minimum_size.x = wide; s.size_flags_vertical = SIZE_SHRINK_CENTER; s.focus_mode = FOCUS_NONE; row.add_child(s)
	var o := UIKit.label(show.call(v), 17, UIKit.ACCENT); o.custom_minimum_size.x = 48; row.add_child(o); s.value_changed.connect(func(x: float) -> void: o.text = show.call(x); if not s.has_meta("quiet"): cb.call(x)); return s

func _switch(id: String, text: String, ic: String, is_on: Callable, cb: Callable) -> void:
	var b := ZeusCreate.slim(UIKit.button(text, func() -> void: cb.call(not is_on.call()); refresh(), ic)); b.toggle_mode = true; b.set_pressed_no_signal(is_on.call()); row.add_child(b); sw[id] = [b, is_on]

func refresh() -> void:
	stop.set_pressed_no_signal(get_tree().paused); stop.text = "Paused" if get_tree().paused else "Pause"; for k: String in sw: (sw[k][0] as Button).set_pressed_no_signal(sw[k][1].call())

func _process(dt: float) -> void:
	_t -= dt; if _t > 0.0 or z.world.time_speed <= 0.0: return
	_t = 1.0; hour.set_meta("quiet", true); hour.value = z.world.hour; hour.remove_meta("quiet")

## All keys at a glance, only when asked for.
static func key_list() -> Control:
	var p := PanelContainer.new(); p.theme = UIKit.theme(); p.add_theme_stylebox_override("panel", UIKit.box(Color(UIKit.PANEL, 0.95), 12, 1, UIKit.LINE, 18)); p.set_anchors_and_offsets_preset(Control.PRESET_CENTER); p.grow_horizontal = Control.GROW_DIRECTION_BOTH; p.grow_vertical = Control.GROW_DIRECTION_BOTH; p.mouse_filter = Control.MOUSE_FILTER_IGNORE; var g := GridContainer.new(); g.columns = 4; g.add_theme_constant_override("h_separation", 22); g.add_theme_constant_override("v_separation", 5); p.add_child(g)
	var l := KEYS.size() / 2; for i in l: for k: Array in [KEYS[i], KEYS[i + l]]: g.add_child(UIKit.label(k[0], 18, UIKit.ACCENT, UIKit.bold())); g.add_child(UIKit.label(k[1], 18))
	return p

const KEYS := [["W A S D", "fly around, Shift: faster"], ["Q, Z", "up, down"], ["Hold right mouse", "look around"], ["Wheel", "closer, away"], ["F", "fly to what is selected"], ["Space", "pause"], ["M", "map"], ["N", "night view"], ["Backspace", "hide everything"], ["1 to 6", "tabs on the right"], ["Delete", "take away"], ["End", "destroy"], ["Y", "back to your body"],
	["Click, drag a box", "select, Ctrl: add"], ["Double click", "the whole group"], ["Drag", "carry it somewhere else"], ["Shift and drag", "turn it"], ["Alt and drag", "lift it"], ["Right click", "go there, attack, get in"], ["Shift, right click", "and after that..."], ["Click with a card", "put it down"], ["Hold and drag", "choose the direction"], ["Shift and click", "put down several"], ["Alt and wheel", "turn it in hand"], ["Ctrl C, Ctrl V", "copy, paste"], ["Ctrl Z", "undo"]]
