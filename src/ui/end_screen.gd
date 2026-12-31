class_name EndScreen
extends Control
## How it ended: a happy or a flat blob, the numbers, and a few medals nobody asked for.

var m: EscapeMode; var t := 0.0; var medals: Array = []; var rows: Array = []; var box := VBoxContainer.new()

func _init(mode: EscapeMode) -> void:
	m = mode; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme(); process_mode = PROCESS_MODE_ALWAYS; mouse_filter = MOUSE_FILTER_STOP; medals = _medals(); rows = _rows()

func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE; add_child(box); box.grow_horizontal = GROW_DIRECTION_BOTH; box.grow_vertical = GROW_DIRECTION_BEGIN; box.set_anchors_and_offsets_preset(PRESET_CENTER_BOTTOM); box.offset_top = -56; box.offset_bottom = -56; var h := HBoxContainer.new(); h.alignment = BoxContainer.ALIGNMENT_CENTER; h.add_theme_constant_override("separation", 18); box.add_child(h)
	for a: Array in [["Again", func() -> void: get_tree().paused = false; Game.start("escape", m.opts), "swap"], ["Main menu", func() -> void: get_tree().paused = false; Game.to_menu(), "exit"]]:
		var b := UIKit.button(a[0], a[1], a[2], 250.0); b.custom_minimum_size.y = 60; b.add_theme_font_size_override("font_size", 27); h.add_child(b)
	(h.get_child(0) as Button).grab_focus(); modulate.a = 0.0; create_tween().tween_property(self, "modulate:a", 1.0, 0.7)

func _exit_tree() -> void: if get_tree(): get_tree().paused = false
func _process(dt: float) -> void: t += dt; queue_redraw()

static func clock(s: float) -> String:
	return "%d:%02d:%02d" % [int(s) / 3600, int(s) / 60 % 60, int(s) % 60] if s >= 3600.0 else "%d:%02d" % [int(s) / 60, int(s) % 60]

func _rows() -> Array:
	var s := m.st; var sent := 0; for k: String in s.get("counts", {}): sent += int(s.counts[k])
	return [["clock", "Time on the run", clock(s.get("time", 0.0))], ["goto", "Wobbled on foot", "%.1f km" % (float(s.foot) / 1000.0)], ["wheel", "Driven and flown", "%.1f km" % ((float(s.ride) + float(s.air)) / 1000.0)], ["target", "Popped by you", str(s.kills)], ["person", "Popped by your squad", str(s.mate_kills)], ["bonk", "Bonked", str(s.bonks)],
		["flag", "Places taken", str(s.sites)], ["explosive", "Vehicles wrecked", str(s.wrecks)], ["fire", "Worst heat", Heat.STAGE[clampi(ceili(float(s.get("heat", 0.0)) / 20.0), 0, 5)]], ["truck" if UIKit.icon("truck") else "enter", "Parties sent after you", str(sent)], ["mortar", "Mortar barrages", str(s.get("shells", 0))], ["seats", "Blobs in your squad", str(s.get("squad", 1))]]

func _medals() -> Array:
	var s := m.st; var o := []; var r: Dictionary = s.rides
	if int(s.get("zeus", 0)) > 0: o.append(["crown", "Friends in High Places", "Somebody up there helped"])
	if s.silent and m.won: o.append(["spoon", "Silent Spoon", "No alarm was ever raised"])
	if m.won and int(s.kills) + int(s.mate_kills) == 0: o.append(["heart", "Pacifist", "Nobody popped"])
	if int(s.bonks) >= 4: o.append(["bonk", "Bonk Doctor", "%d patients asleep" % s.bonks])
	for k: String in r: if k.begins_with("tank"): o.append(["tank", "Grand Theft Tank", "It was not even locked"]); break
	for k: String in r: if k.begins_with("jet") or k.begins_with("heli_attack"): o.append(["plane", "Borrowed Wings", "You will bring it back. Surely."]); break
	if m.won and s.has("flew"): o.append(["flag", "Own Way Home", "Left in a " + String(s.flew)])
	if int(s.freed) >= 3: o.append(["unlock", "Key Worker", "%d blobs set free" % s.freed])
	if m.won and float(s.get("time", 1e9)) < 1800.0: o.append(["clock", "In a Hurry", "Out in under half an hour"])
	if int(s.get("shells", 0)) >= 3: o.append(["mortar", "Dance in the Rain", "%d mortar barrages" % s.shells])
	if float(s.foot) > 6000.0: o.append(["goto", "Long Wobble", "%.1f km on foot" % (float(s.foot) / 1000.0)])
	if int(s.sites) >= 4: o.append(["crown", "Landlord", "%d places taken" % s.sites])
	if not m.won and o.is_empty(): o.append(["trash", "Good Effort", "There is always next time"])
	return o.slice(0, 3)

func _draw() -> void:
	var sz := size; var c := sz.x * 0.5; draw_rect(Rect2(Vector2.ZERO, sz), Color(0.075, 0.095, 0.055, 0.93) if m.won else Color(0.10, 0.055, 0.045, 0.94)); _blob(Vector2(c, sz.y * 0.185), minf(1.0, sz.y / 1080.0) * 0.74)
	UIKit.text(self, Vector2(c, sz.y * 0.375), "You are free!" if m.won else "Popped", 76, UIKit.GOOD if m.won else UIKit.BAD, UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER)
	UIKit.text(self, Vector2(c, sz.y * 0.375 + 40.0), _line(), 24, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER)
	var y0 := sz.y * 0.47; var w := 460.0
	for i in rows.size():
		var a := clampf(t * 2.5 - 0.6 - i * 0.10, 0.0, 1.0); var x := c - w - 22.0 + (i / 6) * (w + 44.0); var y := y0 + (i % 6) * 38.0; if i % 6 % 2 == 0: draw_style_box(UIKit.box(Color(1, 1, 1, 0.035 * a), 8), Rect2(x - 12, y - 25, w + 24, 36))
		UIKit.draw_icon(self, rows[i][0], Vector2(x + 12, y - 7), 24, Color(UIKit.ACCENT, a)); UIKit.text(self, Vector2(x + 38, y), rows[i][1], 21, Color(UIKit.MUTED, a)); UIKit.text(self, Vector2(x + w, y), rows[i][2], 22, Color(UIKit.PAPER, a), UIKit.head2(), HORIZONTAL_ALIGNMENT_RIGHT)
	var n := medals.size()
	for i in n:
		var a := clampf(t * 2.0 - 2.4 - i * 0.5, 0.0, 1.0); var p := Vector2(c + (i - (n - 1) * 0.5) * 330.0, sz.y * 0.765); var k := 1.0 + 0.35 * (1.0 - a); if a <= 0.0: continue
		draw_circle(p, 37.0 * k, Color(UIKit.ACCENT, 0.95 * a), true, -1.0, true); draw_circle(p, 31.0 * k, Color(0.30, 0.20, 0.05, 0.9 * a), true, -1.0, true); UIKit.draw_icon(self, medals[i][0], p, 36.0 * k, Color(1.0, 0.86, 0.5, a)); UIKit.text(self, p + Vector2(0, 66), medals[i][1], 22, Color(UIKit.PAPER, a), UIKit.head2(), HORIZONTAL_ALIGNMENT_CENTER); UIKit.text(self, p + Vector2(0, 90), medals[i][2], 17, Color(UIKit.MUTED, a), null, HORIZONTAL_ALIGNMENT_CENTER)

func _line() -> String:
	if m.won: return "%s gets smaller and smaller behind you." % Game.world.data.meta.get("title", "Gloopnarus") if not m.st.has("flew") else "The border guards wave. You are quite sure they are waving."
	return "The prison keeps your spoon as a souvenir."

func _blob(p: Vector2, k: float) -> void:
	var hop := absf(sin(t * 4.2)) * 26.0 * k if m.won else 0.0; var sq := 1.0 + 0.06 * sin(t * 8.4) if m.won else 1.0; var skin := Color(0.93, 0.76, 0.55); var o := p - Vector2(0, hop)
	if not m.won: _flat(p + Vector2(0, 90.0 * k), k, skin); return
	draw_style_box(UIKit.box(skin, int(92 * k)), Rect2(o.x - 100 * k, o.y - 125 * k * sq, 200 * k, 255 * k * sq)); draw_style_box(UIKit.box(Color(0.92, 0.45, 0.13), int(40 * k)), Rect2(o.x - 101 * k, o.y + 62 * k, 202 * k, 72 * k))
	for x: float in [-46.0, 46.0]: draw_circle(o + Vector2(x, -38) * k, 44 * k, Color.WHITE, true, -1.0, true); draw_circle(o + Vector2(x + sin(t * 2.0) * 9.0, -36.0 + cos(t * 2.6) * 7.0) * k, 18 * k, Color(0.08, 0.08, 0.08), true, -1.0, true)
	draw_arc(o + Vector2(0, 22) * k, 26 * k, 0.15, PI - 0.15, 24, Color(0.35, 0.18, 0.12), 8 * k, true)
	for x: float in [-1.0, 1.0]: draw_line(o + Vector2(x * 98, 20) * k, o + Vector2(x * 150, -46.0 - 14.0 * sin(t * 8.4)) * k, skin, 30 * k, true); draw_circle(o + Vector2(x * 150, -46.0 - 14.0 * sin(t * 8.4)) * k, 17 * k, skin, true, -1.0, true)

func _flat(p: Vector2, k: float, skin: Color) -> void:
	draw_style_box(UIKit.box(skin, int(40 * k)), Rect2(p.x - 190 * k, p.y - 34 * k, 380 * k, 72 * k)); draw_style_box(UIKit.box(Color(0.92, 0.45, 0.13), int(20 * k)), Rect2(p.x - 150 * k, p.y + 10 * k, 300 * k, 30 * k))
	for x: float in [-60.0, 60.0]:
		var e := p + Vector2(x, -44) * k; draw_circle(e, 42 * k, Color.WHITE, true, -1.0, true)
		for q: float in [-1.0, 1.0]: draw_line(e + Vector2(-17, -17 * q) * k, e + Vector2(17, 17 * q) * k, Color(0.08, 0.08, 0.08), 8 * k, true)
