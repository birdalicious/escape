class_name ZeusWho
extends PanelContainer
## The left side of the Zeus screen: who is out there, nearest first, and places to fly to.

const ROW := 30.0
## The list itself draws its rows, so hundreds of them cost nothing.
class Rows extends Control:
	var w: ZeusWho; var rows: Array[Dictionary] = []; var at := -1
	func _init(o: ZeusWho) -> void: w = o; size_flags_horizontal = SIZE_EXPAND_FILL; mouse_filter = MOUSE_FILTER_PASS; focus_mode = FOCUS_NONE; mouse_exited.connect(func() -> void: at = -1; queue_redraw())
	func fill(r: Array[Dictionary]) -> void: rows = r; custom_minimum_size.y = rows.size() * ROW; queue_redraw()
	func _gui_input(e: InputEvent) -> void:
		if e is InputEventMouse: var i := int(e.position.y / ROW); if i != at: at = i; queue_redraw()
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and at >= 0 and at < rows.size(): w.hit(rows[at], e.double_click, e.ctrl_pressed); accept_event()
	func _draw() -> void:
		var top := -global_position.y + (get_parent() as Control).global_position.y; var last := int((top + (get_parent() as Control).size.y) / ROW) + 1
		for i in range(maxi(0, int(top / ROW)), mini(rows.size(), last)):
			var r := rows[i]; var y := i * ROW; var col: Color = r.get("col", UIKit.PAPER)
			if r.k == "head": UIKit.text(self, Vector2(4, y + 21), r.a, 17, col, UIKit.head2()); UIKit.text(self, Vector2(size.x - 6, y + 21), r.b, 15, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_RIGHT); continue
			var on: bool = r.get("on", false); if on or i == at: draw_style_box(UIKit.box(Color(UIKit.ACCENT, 0.20) if on else Color(1, 1, 1, 0.07), 7), Rect2(0, y + 1, size.x, ROW - 2))
			UIKit.draw_icon(self, r.icon, Vector2(16, y + ROW * 0.5), 19, col); var bw := UIKit.width(r.b, 15); draw_string(UIKit.bold(), Vector2(32, y + 20), r.a, HORIZONTAL_ALIGNMENT_LEFT, size.x - 46.0 - bw, 17, UIKit.PAPER); draw_string(UIKit.body(), Vector2(size.x - 6 - bw, y + 20), r.b, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, UIKit.MUTED)

var z: Zeus; var rows: Rows; var tabs := {}; var _t := 0.0

func _init(zeus: Zeus) -> void:
	z = zeus; set_anchors_preset(PRESET_LEFT_WIDE); offset_left = 12; offset_right = 312; offset_top = 66; offset_bottom = -12; add_theme_stylebox_override("panel", UIKit.box(UIKit.PANEL, 12, 1, UIKit.LINE, 10))

func _ready() -> void:
	var v := VBoxContainer.new(); add_child(v); var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 4); v.add_child(h)
	for t: Array in [["Units", "formation"], ["Places", "flag"]]: var b := ZeusCreate.slim(UIKit.button(t[0], func() -> void: Zeus.st.who = t[0]; refresh(), t[1])); b.toggle_mode = true; b.size_flags_horizontal = SIZE_EXPAND_FILL; tabs[t[0]] = b; h.add_child(b)
	var me := ZeusCreate.slim(UIKit.button("Me", func() -> void: z.fly_to(z.mk.me(), 18.0), "crown")); h.add_child(me)
	var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; v.add_child(sc); rows = Rows.new(self); sc.add_child(rows); sc.get_v_scroll_bar().value_changed.connect(func(_x: float) -> void: rows.queue_redraw()); refresh()

func _process(dt: float) -> void:
	_t -= dt / maxf(Engine.time_scale, 0.01); if _t <= 0.0 and visible: refresh()

static func far(l: float) -> String: return "%d m" % int(l) if l < 1000.0 else "%.1f km" % (l / 1000.0)

func refresh() -> void:
	_t = 0.6; for k: String in tabs: (tabs[k] as Button).set_pressed_no_signal(k == Zeus.st.who)
	var out: Array[Dictionary] = []; var eye := z.cam.global_position; var w := z.world
	if Zeus.st.who == "Places":
		var ps := w.locations.duplicate(); ps.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return Vector2(a.x - eye.x, a.z - eye.z).length_squared() < Vector2(b.x - eye.x, b.z - eye.z).length_squared())
		for l: Dictionary in ps: out.append({"k": "place", "p": Vector3(l.x, 0, l.z), "r": float(l.get("radius", 80.0)), "icon": "house" if l.kind == "town" else ("plane" if l.kind in ["airfield", "airbase", "airport"] else "flag"), "a": l.name, "b": far(Vector2(l.x - eye.x, l.z - eye.z).length()), "col": UIKit.PAPER if l.kind == "town" else UIKit.ACCENT})
		rows.fill(out); return
	var by := {}; var gs := z.groups()
	for g: AIGroup in (w.ai.groups if w.ai else []):
		if not g.alive() or not is_instance_valid(g.leader): continue
		if not by.has(g.side): by[g.side] = []
		by[g.side].append([g.leader.global_position.distance_to(eye), g])
	for sd: int in [0, 1, 2, 3]:
		if not by.has(sd): continue
		var list: Array = by[sd]; list.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0]); var n := 0; for q: Array in list: n += (q[1] as AIGroup).members.size()
		out.append({"k": "head", "a": ["West", "East", "Rebels", "Civilians"][sd], "b": "%d men" % n, "col": Zeus.hue(sd)})
		for q: Array in list.slice(0, 60): var g: AIGroup = q[1]; out.append({"k": "group", "g": g, "on": g in gs, "icon": Zeus.group_icon(g), "a": "%s, %d" % [g.callsign, g.members.size()], "b": Zeus.deed(g) if q[0] < 1500.0 else far(q[0]), "col": Zeus.hue(sd)})
	var free := []; for v in w.vehicles: if is_instance_valid(v) and not v.wrecked and v.crew_count() == 0: var l: float = v.global_position.distance_to(eye); if l < 2500.0: free.append([l, v])
	if not free.is_empty():
		free.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0]); out.append({"k": "head", "a": "Empty vehicles", "b": "%d" % free.size(), "col": Zeus.hue(-1)})
		for q: Array in free.slice(0, 40): out.append({"k": "node", "n": q[1], "on": q[1] in z.sel, "icon": Zeus.vehicle_icon(q[1]), "a": q[1].def.name, "b": far(q[0]), "col": Zeus.hue(-1)})
	rows.fill(out)

func hit(r: Dictionary, twice: bool, add: bool) -> void:
	Sfx.ui("click", -8.0)
	match r.k:
		"place": z.fly_to(z.world.ground(r.p), clampf(float(r.r) * 1.7, 90.0, 420.0))
		"group": if (r.g as AIGroup).alive(): z.select(z.nodes_of(r.g), add); if twice: z.go()
		"node": if is_instance_valid(r.n): z.select([r.n], add); if twice: z.go()
	refresh()
