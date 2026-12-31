class_name ActionWheel
extends Control
## Hold-Ctrl wheel. The world is always in the upper half, you are always in the lower half, so a hurried flick up can
## never end in a bandage. Outer ring opens for entries with choices. Release to pick, centre or right click to cancel.

const R0 := 62.0
const R1 := 196.0
const R2 := 330.0
const TOP := [0.0, -36.0, 36.0, -70.0, 70.0]
const LOW := [-108.0, -144.0, 180.0, 144.0, 108.0]
var pc: PlayerController
var is_open := false; var cursor := Vector2.ZERO; var target: Object; var tname := ""; var t := 0.0; var held := 0.0
var slots: Array[Dictionary] = []          # {a: action, ang: degrees from up, top: bool, half: half width}
var hot := -1; var sub_hot := -1; var _last := Vector2i(-1, -1); var moved := false

func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE; set_anchors_preset(Control.PRESET_FULL_RECT); visible = false

func begin(o: Object, top: Array, low: Array, title: String) -> void:
	target = o; tname = title; slots.clear(); cursor = Vector2.ZERO; hot = -1; sub_hot = -1; moved = false; t = 0.0; held = 0.0; is_open = true; visible = false; _last = Vector2i(-1, -1)
	var n := mini(top.size(), 7); var angs: Array = TOP if n <= 5 else [0.0, -27.0, 27.0, -52.0, 52.0, -77.0, 77.0]
	for i in n: slots.append({"a": top[i], "ang": angs[i], "top": true, "half": 17.5 if n <= 5 else 13.0})
	for i in low.size(): slots.append({"a": low[i], "ang": LOW[i], "top": false, "half": 17.5})

func reveal() -> void:
	if visible: return
	visible = true; Sfx.ui("wheel_open", -8.0)

func push(rel: Vector2) -> void:
	cursor = (cursor + rel).limit_length(R2 + 30.0); if cursor.length() > 26.0: moved = true
	_pick()

func _pick() -> void:
	var r := cursor.length(); var ang := rad_to_deg(atan2(cursor.x, -cursor.y))
	if r < R0: hot = -1; sub_hot = -1
	else:
		var keep := hot >= 0 and r > R1 and not (slots[hot].a.sub as Array).is_empty()
		if not keep:
			var best := -1; var bd := 26.0
			for i in slots.size(): var d := absf(wrapf(ang - slots[i].ang, -180.0, 180.0)); if d < bd and slots[i].top == (cursor.y < 0.0): bd = d; best = i      # level is the border: a flick up is never about yourself
			hot = best; sub_hot = -1
		if keep or (hot >= 0 and r > R1):
			var sub: Array = slots[hot].a.sub; sub_hot = -1; var bd := 999.0
			for i in sub.size(): var d := absf(wrapf(ang - _sub_ang(hot, i), -180.0, 180.0)); if d < bd and d < maxf(16.0, _sub_step(hot)): bd = d; sub_hot = i
			if keep and sub_hot < 0 and absf(wrapf(ang - slots[hot].ang, -180.0, 180.0)) > 60.0 + _sub_step(hot) * sub.size() * 0.5: hot = -1; _pick_main(ang)
	var now := Vector2i(hot, sub_hot); if now != _last: _last = now; if hot >= 0: Sfx.ui("wheel_tick", -12.0)

func _pick_main(ang: float) -> void:
	var bd := 26.0
	for i in slots.size(): var d := absf(wrapf(ang - slots[i].ang, -180.0, 180.0)); if d < bd and slots[i].top == (cursor.y < 0.0): bd = d; hot = i

func _sub_step(i: int) -> float: return minf(27.0, 200.0 / maxf(1.0, (slots[i].a.sub as Array).size()))
func _sub_ang(i: int, j: int) -> float: return slots[i].ang + (j - ((slots[i].a.sub as Array).size() - 1) * 0.5) * _sub_step(i)

func choice() -> Dictionary:
	if hot < 0: return {}
	return slots[hot].a.sub[sub_hot] if sub_hot >= 0 else slots[hot].a

## Ctrl released: run what is highlighted.
func finish() -> void:
	if not is_open: return
	var c := choice(); var shown := visible; close()
	if not shown or c.is_empty(): return
	if not c.ok: Sfx.ui("error", -8.0); if c.why != "": pc.hud.note(String(c.why).capitalize() if c.why.length() < 3 else (c.why as String)[0].to_upper() + (c.why as String).substr(1), "cease"); return
	if (c.cb as Callable).is_valid(): Sfx.ui("wheel_select", -6.0); c.cb.call()

func close() -> void:
	is_open = false; visible = false

func _process(dt: float) -> void:
	if not visible: return
	t = minf(1.0, t + dt * 9.0); queue_redraw()

func _sector(c: Vector2, r0: float, r1: float, a0: float, a1: float, col: Color, edge: Color, w := 1.5) -> void:
	var pts := PackedVector2Array(); var n := maxi(6, int(absf(a1 - a0) / 4.0)); var pad := 3.0
	for i in n + 1: var a := deg_to_rad(lerpf(a0 + pad / r1 * 57.3, a1 - pad / r1 * 57.3, float(i) / n)); pts.append(c + Vector2(sin(a), -cos(a)) * r1)
	for i in n + 1: var a := deg_to_rad(lerpf(a1 - pad / r0 * 57.3, a0 + pad / r0 * 57.3, float(i) / n)); pts.append(c + Vector2(sin(a), -cos(a)) * r0)
	draw_colored_polygon(pts, col); pts.append(pts[0]); draw_polyline(pts, edge, w, true)

func _dir(a: float) -> Vector2: var r := deg_to_rad(a); return Vector2(sin(r), -cos(r))

func _draw() -> void:
	var c := size * 0.5; var e := 1.0 - pow(1.0 - t, 3.0); var k := lerpf(0.82, 1.0, e); draw_set_transform(c * (1.0 - k), 0.0, Vector2.ONE * k)
	draw_circle(c, R1 + 60.0, Color(0, 0, 0, 0.10 * e))
	for i in slots.size():
		var s := slots[i]; var a: Dictionary = s.a; var on := i == hot; var base := Color(0.10, 0.125, 0.08, 0.86) if s.top else Color(0.075, 0.10, 0.115, 0.86)
		var col := base if not on else (Color(0.62, 0.40, 0.08, 0.95) if s.top else Color(0.13, 0.37, 0.48, 0.95)); if not a.ok: col = Color(col.lerp(Color(0.12, 0.12, 0.11), 0.75), 0.72)
		_sector(c, R0 + 8.0, R1, s.ang - s.half, s.ang + s.half, Color(col, col.a * e), Color(UIKit.PAPER, 0.75 if on else 0.14), 2.0 if on else 1.2)
		var m := c + _dir(s.ang) * (R0 + R1 + 10.0) * 0.5; var tint := UIKit.PAPER if a.ok else Color(UIKit.PAPER, 0.35); UIKit.draw_icon(self, a.icon, m, 52.0, Color(tint, tint.a * e))
		if hot < 0 or (slots[hot].a.sub as Array).is_empty() and i != hot: _tag(c + _dir(s.ang) * (R1 + 12.0), a.label, s.ang, 18, Color(UIKit.PAPER, (0.92 if a.ok else 0.4) * e))
		if i == 0 and s.top and a.ok: draw_arc(m, 37.0, 0, TAU, 40, Color(UIKit.ACCENT, 0.55), 2.0, true)
		if not (a.sub as Array).is_empty(): var tip := c + _dir(s.ang) * (R1 - 9.0); var d := _dir(s.ang); var q := Vector2(-d.y, d.x); draw_polyline(PackedVector2Array([tip - q * 7.0 - d * 5.0, tip, tip + q * 7.0 - d * 5.0]), Color(tint, 0.8), 2.4, true)
	if hot >= 0:
		var sub: Array = slots[hot].a.sub
		for j in sub.size():
			var b: Dictionary = sub[j]; var ang := _sub_ang(hot, j); var on := j == sub_hot; var hw := _sub_step(hot) * 0.5; var col := Color(0.12, 0.145, 0.10, 0.88) if slots[hot].top else Color(0.085, 0.115, 0.135, 0.88); if on: col = Color(0.62, 0.40, 0.08, 0.96) if slots[hot].top else Color(0.13, 0.37, 0.48, 0.96)
			if not b.ok: col = Color(col.lerp(Color(0.12, 0.12, 0.11), 0.75), 0.72)
			_sector(c, R1 + 7.0, R2, ang - hw, ang + hw, col, Color(UIKit.PAPER, 0.75 if on else 0.14), 2.0 if on else 1.2); var m := c + _dir(ang) * (R1 + R2 + 7.0) * 0.5; UIKit.draw_icon(self, b.icon, m, 44.0, UIKit.PAPER if b.ok else Color(UIKit.PAPER, 0.35))
			if absf(ang) < 200.0 and sub_hot != j: _tag(c + _dir(ang) * (R2 + 12.0), b.label, ang, 17, Color(UIKit.PAPER, 0.92 if b.ok else 0.4))
	# hub
	draw_circle(c, R0, Color(0.055, 0.07, 0.045, 0.94 * e)); draw_arc(c, R0, 0, TAU, 48, Color(UIKit.PAPER, 0.22), 1.6, true); var ch := choice()
	if ch.is_empty(): UIKit.draw_icon(self, "back" if moved else "hold", c, 34.0, Color(UIKit.PAPER, 0.55))
	else: UIKit.draw_icon(self, ch.icon, c, 48.0, UIKit.PAPER if ch.ok else UIKit.MUTED)
	draw_circle(c + cursor.limit_length(R2 + 12.0), 5.5, Color(0, 0, 0, 0.5)); draw_circle(c + cursor.limit_length(R2 + 12.0), 4.0, UIKit.PAPER)
	# caption above, name of the target
	var y := c.y - (R2 + 34.0 if hot >= 0 and not (slots[hot].a.sub as Array).is_empty() and slots[hot].top else R1 + 40.0) - 40.0; var cap: String = ch.label if not ch.is_empty() else (tname if tname != "" else "Nothing in reach")
	var capw := UIKit.width(cap, 32, UIKit.head()); draw_style_box(UIKit.box(Color(0.055, 0.07, 0.045, 0.80), 12), Rect2(c.x - capw * 0.5 - 20.0, y - 34.0, capw + 40.0, 46.0)); UIKit.text(self, Vector2(c.x, y), cap, 32, UIKit.PAPER if ch.is_empty() or ch.ok else UIKit.MUTED, UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER)
	var under := ""; if not ch.is_empty() and not ch.ok: under = ch.why
	elif not ch.is_empty() and tname != "" and slots[hot].top: under = tname
	if under != "": UIKit.text(self, Vector2(c.x, y + 36.0), under, 19, UIKit.BAD if not ch.ok else UIKit.MUTED, UIKit.bold(), HORIZONTAL_ALIGNMENT_CENTER)
	draw_set_transform(Vector2.ZERO)

func _tag(p: Vector2, s: String, ang: float, fs: int, col: Color) -> void:
	var w := UIKit.width(s, fs); var d := _dir(ang); var x := p.x - w * 0.5 + d.x * (w * 0.5 + 6.0); var y := p.y + 6.0 + d.y * 8.0; draw_style_box(UIKit.box(Color(0.055, 0.07, 0.045, 0.72), 6), Rect2(x - 6.0, y - fs * 0.92, w + 12.0, fs * 1.3)); draw_string(UIKit.bold(), Vector2(x, y), s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
