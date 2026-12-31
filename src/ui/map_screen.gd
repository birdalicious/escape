class_name MapScreen
extends Control
## Paper map: drag to pan, wheel to zoom, right click for orders. Lays artillery when you sit at a gun.

var pc: PlayerController; var tex: Texture2D; var world: World; var zoom := 0.35; var at := Vector2.ZERO; var menu := PopupMenu.new(); var _cbs: Array[Callable] = []; var _drag := false; var _moved := 0.0; var gun: Turret; var reach := Vector2.ZERO; var _reach_t := 0.0; static var keep := {}; var mode_hint := ""
var extra := Callable()                         # draws more on the map (Zeus shows everybody)
var on_pick := Callable()                       # one-shot: the next left click goes here (sandbox teleport, respawn, battle placement)

func _init(c: PlayerController) -> void:
	pc = c; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme(); clip_contents = true; mouse_filter = MOUSE_FILTER_STOP; focus_mode = FOCUS_ALL

func _ready() -> void:
	world = Game.world; tex = load_map(world.data.dir); add_child(menu); menu.id_pressed.connect(func(i: int) -> void: if i < _cbs.size(): _cbs[i].call())
	var s := pc.s; at = Vector2(s.global_position.x, s.global_position.z) if s else Vector2.ZERO; zoom = keep.get("zoom", 0.4); if s and s.vehicle: var t := (s.vehicle as Vehicle).turret_of(s.seat_idx); if t and is_arty(t): gun = t; zoom = minf(zoom, 0.22)
	mouse_default_cursor_shape = CURSOR_CROSS

static func is_arty(t: Turret) -> bool: return t.mount() != null and t.mount().ammo().get("arty", false) or t.mount() != null and t.mount().def.get("arty", false)

static func load_map(dir: String) -> Texture2D:
	var p := dir + "map.png"; if ResourceLoader.exists(p): return load(p)
	if _loose.has(dir): return _loose[dir]
	if _task >= 0: WorkerThreadPool.wait_for_task_completion(_task); _task = -1
	if not _ready_im.has(dir): _decode(dir)
	var im: Image = _ready_im.get(dir); _ready_im.clear(); if im == null: return null
	_loose.clear(); _loose[dir] = ImageTexture.create_from_image(im); return _loose[dir]

## An imported map's picture is a plain file that takes a moment to unpack: done in the background while the game starts.
static func warm(dir: String) -> void:
	if ResourceLoader.exists(dir + "map.png") or _loose.has(dir) or _task >= 0: return
	_task = WorkerThreadPool.add_task(_decode.bind(dir))

static func _decode(dir: String) -> void:
	var im := Image.load_from_file(dir + "map.png") if FileAccess.file_exists(dir + "map.png") else null; if im: im.generate_mipmaps()
	_ready_im.clear(); _ready_im[dir] = im
static var _loose := {}; static var _ready_im := {}; static var _task := -1

func _exit_tree() -> void: keep["zoom"] = zoom

func to_px(w: Vector2) -> Vector2: return (w - at) * zoom + size * 0.5
func to_world(p: Vector2) -> Vector2: return (p - size * 0.5) / zoom + at
func p3(w: Vector2) -> Vector3: return Vector3(w.x, maxf(world.height_at(w.x, w.y), 0.0), w.y)

func _gui_input(e: InputEvent) -> void:
	if e is InputEventMouseButton:
		if e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN] and e.pressed: var w := to_world(e.position); zoom = clampf(zoom * (1.18 if e.button_index == MOUSE_BUTTON_WHEEL_UP else 0.85), size.y / world.data.size * 0.8, 4.0); at += w - to_world(e.position); _clamp()
		elif e.button_index == MOUSE_BUTTON_LEFT:
			if e.pressed: _drag = true; _moved = 0.0
			else: _drag = false; if _moved < 6.0: _click(to_world(e.position))
		elif e.button_index == MOUSE_BUTTON_RIGHT and e.pressed: _context(to_world(e.position))
		accept_event()
	elif e is InputEventMouseMotion and _drag: _moved += e.relative.length(); if _moved >= 6.0: at -= e.relative / zoom; _clamp()

func _clamp() -> void: var h := world.data.half; at = at.clamp(Vector2(-h, -h), Vector2(h, h))

func _click(w: Vector2) -> void:
	if on_pick.is_valid(): var f := on_pick; on_pick = Callable(); mode_hint = ""; f.call(p3(w)); return
	if gun: fire_at(w)
	else: pc.set_meta("waypoint", p3(w)); Sfx.ui("marker", -6.0)

func fire_at(w: Vector2) -> void:
	var p := p3(w)
	if gun.lay_on(p): Sfx.ui("marker", -4.0); pc.hud.note("Laying on %s, %d m" % [C.grid_ref(p, world.data.size), int(gun.lay.dist)], "target", UIKit.PAPER, 5.0)
	elif gun.masked: Sfx.ui("error", -6.0); pc.hud.note("A hill is in the way of every shot at that spot", "target", UIKit.BAD)
	else: Sfx.ui("error", -6.0); pc.hud.note("Out of reach (%.1f to %.1f km)" % [reach.x / 1000.0, reach.y / 1000.0], "target", UIKit.BAD)

func _context(w: Vector2) -> void:
	var p := p3(w); var o := []; var s := pc.s; var g: AIGroup = s.group if s and s.group is AIGroup else null
	if gun: o.append(["Fire mission here", func() -> void: fire_at(w)])
	o.append(["Set waypoint", func() -> void: pc.set_meta("waypoint", p); Sfx.ui("marker", -6.0)]); if pc.has_meta("waypoint"): o.append(["Clear waypoint", func() -> void: pc.remove_meta("waypoint")])
	if g and g.leader == s and g.members.size() > 1: o.append(["Squad: go here", func() -> void: g.player_order("move", p); Sfx.ui("radio_beep", -8.0)]); o.append(["Squad: attack here", func() -> void: g.player_order("attack", p); Sfx.ui("radio_beep", -8.0)])
	if Game.mode and Game.mode.has_method("map_actions"): o.append_array(Game.mode.map_actions(p))
	menu.clear(); _cbs.clear(); for a: Array in o: menu.add_item(a[0], _cbs.size()); _cbs.append(a[1])
	menu.reset_size(); menu.position = Vector2i(get_viewport().get_screen_transform() * get_global_mouse_position()); menu.popup()

func _process(dt: float) -> void:
	_reach_t -= dt; if gun and _reach_t <= 0.0: _reach_t = 2.0; reach = gun.arty_reach()
	var m := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down"); if m != Vector2.ZERO: at += m * dt * 900.0 / zoom; _clamp()
	queue_redraw()

const INK := Color(0.16, 0.14, 0.10)
func _label(p: Vector2, t: String, fs: int, col := INK, f: Font = null) -> void:
	var fo := f if f else UIKit.head2(); var w := fo.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x; draw_string_outline(fo, p - Vector2(w * 0.5, 0), t, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 6, Color(0.96, 0.94, 0.86, 0.85)); draw_string(fo, p - Vector2(w * 0.5, 0), t, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)

func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.36, 0.48, 0.55)); var h := world.data.half; if tex: draw_texture_rect(tex, Rect2(to_px(Vector2(-h, -h)), Vector2.ONE * world.data.size * zoom), false)
	# grid: kilometres, and hundreds of metres when close enough
	var step := 1000.0 if zoom < 0.45 else 100.0; var a := to_world(Vector2.ZERO); var b := to_world(size); var i := floorf(maxf(a.x, -h) / step) * step
	while i <= minf(b.x, h):
		var x := to_px(Vector2(i, 0)).x; var maj := fmod(absf(i + h), 1000.0) < 1.0; draw_line(Vector2(x, 0), Vector2(x, size.y), Color(0.1, 0.1, 0.1, 0.32 if maj else 0.13), 1.4 if maj else 1.0)
		if i >= -h: draw_string(UIKit.bold(), Vector2(x + 4, 16), "%03d" % int((i + h) / 100.0), HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(INK, 0.8))
		i += step
	i = floorf(maxf(a.y, -h) / step) * step
	while i <= minf(b.y, h):
		var y := to_px(Vector2(0, i)).y; var maj := fmod(absf(i + h), 1000.0) < 1.0; draw_line(Vector2(0, y), Vector2(size.x, y), Color(0.1, 0.1, 0.1, 0.32 if maj else 0.13), 1.4 if maj else 1.0)
		if i >= -h: draw_string(UIKit.bold(), Vector2(4, y - 4), "%03d" % int((h - i) / 100.0), HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(INK, 0.8))
		i += step
	# names
	var marks: Array = Game.mode.map_markers() if Game.mode and Game.mode.has_method("map_markers") else []; var spots := {}; for m: Dictionary in marks: if m.get("icon", "") != "": spots[Vector2i(roundi(m.pos.x), roundi(m.pos.z))] = true
	for l: Dictionary in world.locations:
		if l.kind != "town" and not (Game.mode and Game.mode.has_method("shows_site") and Game.mode.shows_site(l)): continue
		var big: int = {"city": 30, "town": 24, "village": 19, "hamlet": 16}.get(l.get("size", ""), 17); if zoom < 0.10 and big < 24 or zoom < 0.18 and big < 17: continue
		_label(to_px(Vector2(l.x, l.z)) + Vector2(0, -25 if spots.has(Vector2i(roundi(l.x), roundi(l.z))) else -10), l.name, big, INK if l.kind == "town" else Color(0.45, 0.10, 0.06))
	if gun: var g0 := gun.gun.global_position; var c := to_px(Vector2(g0.x, g0.z)); draw_arc(c, reach.y * zoom, 0, TAU, 128, Color(0.75, 0.16, 0.08, 0.9), 2.5, true); if reach.x > 60.0: draw_arc(c, reach.x * zoom, 0, TAU, 96, Color(0.75, 0.16, 0.08, 0.6), 2.0, true); draw_rect(Rect2(c - Vector2(7, 7), Vector2(14, 14)), Color(0.75, 0.16, 0.08))
	if gun and not gun.lay.is_empty(): var t := to_px(Vector2(gun.lay.point.x, gun.lay.point.z)); draw_arc(t, 16, 0, TAU, 32, Color(0.8, 0.1, 0.05), 3.0, true); draw_line(t - Vector2(24, 0), t + Vector2(24, 0), Color(0.8, 0.1, 0.05), 2.0); draw_line(t - Vector2(0, 24), t + Vector2(0, 24), Color(0.8, 0.1, 0.05), 2.0); _label(t + Vector2(0, 42), "laid" if gun.laid() else "laying…", 17, Color(0.7, 0.08, 0.04))
	for m: Dictionary in marks:
		var q := to_px(Vector2(m.pos.x, m.pos.z)); var col: Color = m.get("col", Color(0.15, 0.25, 0.55)); if m.has("r"): draw_circle(q, m.r * zoom, Color(col, 0.13)); draw_arc(q, m.r * zoom, 0, TAU, 72, Color(col, 0.7), 2.0, true)
		if m.get("icon", "") != "": draw_circle(q, 17, Color(0.97, 0.95, 0.88, 0.92)); draw_arc(q, 17, 0, TAU, 32, col, 2.4, true); UIKit.draw_icon(self, m.icon, q, 24, col)
		if m.get("label", "") != "" and zoom > float(m.get("min_zoom", 0.0)): _label(q + Vector2(0, 36), m.label, 17, col.darkened(0.25))
	if pc.has_meta("waypoint"): var w: Vector3 = pc.get_meta("waypoint"); var q := to_px(Vector2(w.x, w.z)); UIKit.draw_icon(self, "flag", q + Vector2(9, -12), 32, Color(0.8, 0.35, 0.0))
	var s := pc.s
	if s:
		if s.group is AIGroup: for o: Soldier in s.group.members: if is_instance_valid(o) and o != s and not o.dead: var q := to_px(Vector2(o.global_position.x, o.global_position.z)); draw_circle(q, 5.5, Color(0.97, 0.95, 0.88)); draw_circle(q, 4.0, Color(0.1, 0.35, 0.65)); if zoom > 0.8: _label(q + Vector2(0, -9), o.display_name, 14, Color(0.1, 0.3, 0.6))
		var q := to_px(Vector2(s.global_position.x, s.global_position.z)); var y := C.yaw_of(-pc.cam.global_basis.z); var d := Vector2(-sin(y), -cos(y)); var n := Vector2(-d.y, d.x); var pts := PackedVector2Array([q + d * 19.0, q - d * 11.0 + n * 11.0, q - d * 5.0, q - d * 11.0 - n * 11.0]); draw_colored_polygon(pts, Color(0.05, 0.35, 0.75)); pts.append(pts[0]); draw_polyline(pts, Color(1, 1, 1, 0.9), 2.0, true)
	if extra.is_valid(): extra.call(self)
	# frame: title, cursor read-out, scale
	var mp := get_local_mouse_position(); var mw := to_world(mp); draw_style_box(UIKit.box(UIKit.PANEL, 12), Rect2(18, size.y - 92, 420, 74)); var cur := p3(mw); UIKit.text(self, Vector2(34, size.y - 60), "Grid %s   %d m high" % [C.grid_ref(cur, world.data.size), int(world.height_at(mw.x, mw.y))], 21)
	if s: var dist := Vector2(s.global_position.x, s.global_position.z).distance_to(mw); UIKit.text(self, Vector2(34, size.y - 34), "%s away, bearing %03d°" % ["%d m" % int(dist) if dist < 1000.0 else "%.1f km" % (dist / 1000.0), int(C.bearing(s.global_position, cur))], 18, UIKit.MUTED)
	var bar := 1000.0 if zoom < 0.35 else (500.0 if zoom < 0.8 else 100.0); var bw := bar * zoom; draw_style_box(UIKit.box(UIKit.PANEL, 12), Rect2(size.x - bw - 60, size.y - 66, bw + 42, 48)); draw_line(Vector2(size.x - bw - 39, size.y - 32), Vector2(size.x - 39, size.y - 32), UIKit.PAPER, 4.0); UIKit.text(self, Vector2(size.x - 39 - bw * 0.5, size.y - 42), "%d m" % int(bar), 17, UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER)
	var t := mode_hint; if t == "": t = "Click: lay the gun    Right click: more    %s: close" % Game.key_name("map") if gun else "Click: waypoint    Right click: orders    Wheel: zoom    %s: close" % Game.key_name("map")
	var tw := UIKit.width(t, 18) + 36.0; draw_style_box(UIKit.box(UIKit.PANEL, 12), Rect2(size.x * 0.5 - tw * 0.5, size.y - 58, tw, 40)); UIKit.text(self, Vector2(size.x * 0.5, size.y - 32), t, 18, UIKit.ACCENT if mode_hint != "" else UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER)
