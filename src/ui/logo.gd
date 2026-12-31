class_name Logo
extends Control
## The title, with eyes for O's that follow the mouse.

const ROWS := ["ARMOURED", "ASSAULT"]
var t := 0.0; var fs := 108

func _init() -> void: custom_minimum_size = Vector2(700, 222); mouse_filter = MOUSE_FILTER_IGNORE
func _process(dt: float) -> void: t += dt; queue_redraw()

func _draw() -> void:
	var f := UIKit.head(); var y := 88.0; var m := get_local_mouse_position(); var blink := 0.1 if fmod(t, 4.3) < 0.12 else 1.0
	for r: String in ROWS:
		var x := 0.0
		for i in r.length():
			var ch := r[i]; var w := f.get_string_size(ch, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x; var hop := maxf(0.0, sin(t * 1.4 - i * 0.35 - (1.0 if r == ROWS[1] else 0.0))) * 5.0; var p := Vector2(x, y - hop)
			if ch == "O":
				var c := p + Vector2(w * 0.5, -fs * 0.36); var rad := w * 0.50; draw_circle(c + Vector2(4, 6), rad, Color(0, 0, 0, 0.5)); draw_set_transform(c, 0.0, Vector2(1, blink)); draw_circle(Vector2.ZERO, rad, Color(0.99, 0.98, 0.95)); var d := (m - c).limit_length(rad * 0.46) if (m - c).length() > 1.0 else Vector2.ZERO; draw_circle(d, rad * 0.46, Color(0.09, 0.08, 0.07)); draw_circle(d + Vector2(-rad, -rad) * 0.16, rad * 0.13, Color.WHITE); draw_set_transform(Vector2.ZERO)
			else: draw_string(f, p + Vector2(4, 6), ch, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(0, 0, 0, 0.5)); draw_string(f, p, ch, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, UIKit.PAPER if r == ROWS[0] else UIKit.ACCENT)
			x += w + 3.0
		y += 104.0
