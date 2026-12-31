class_name LoadingScreen
extends CanvasLayer
## Eyes that watch the progress bar.

const TIPS: Array[String] = ["Tap Ctrl to do the obvious thing. Hold it for everything else.", "Heavy backpacks make wobbly aim. Drop what you do not need.", "Bullets crack before you hear the bang. Count the seconds between: 340 metres each.", "At night the little blob in the corner goes dark when you stand in the shadows. Shoot out a lamp to make more of them.", "Rest your weapon on a wall with B. It helps a lot.", "Rockets hardly scratch the front of a tank. Go round.", "Leaning shows less of you than walking out.", "A dead radio operator reports nothing.", "Smoke first, bandage second.", "Suppressed enemies shoot badly. So do you.", "Mortars need somebody who can see you. Move.", "A patrol that does not come home gets missed.", "Engines are loud. Walk the last three hundred metres."]
var c := Control.new(); var v := 0.0; var goal := 0.0; var text := ""; var tip := ""; var title := ""; var t := 0.0; var fade := 1.0; var done := false

func _init(title_ := "Armoured Assault") -> void:
	layer = 50; title = title_; tip = TIPS[randi() % TIPS.size()]; process_mode = PROCESS_MODE_ALWAYS

func _ready() -> void:
	c.set_anchors_preset(Control.PRESET_FULL_RECT); c.draw.connect(_paint); add_child(c)

func progress(s: String, f: float) -> void:
	text = s; goal = f; v = maxf(v, f - 0.12)

func finish() -> void:
	done = true; goal = 1.0

func _process(dt: float) -> void:
	t += dt; v = move_toward(v, goal, dt * 0.7); if done: fade -= dt * 1.8; if fade <= 0.0: queue_free()
	c.queue_redraw()

func _paint() -> void:
	var sz := c.size; var a := clampf(fade, 0.0, 1.0); c.draw_rect(Rect2(Vector2.ZERO, sz), Color(0.135, 0.165, 0.105, a)); for i in 7: c.draw_circle(Vector2(sz.x * (0.08 + i * 0.15), sz.y * 1.02 + sin(i * 2.1) * 60.0), 190.0 + 40.0 * sin(i * 1.7), Color(0.105, 0.13, 0.082, a))
	var m := Vector2(sz.x * 0.5, sz.y * 0.40); var w := 620.0; var bx := sz.x * 0.5 - w * 0.5; var by := sz.y * 0.70; var look := Vector2(bx + w * v, by) - m; look = look.normalized() * 24.0
	c.draw_style_box(UIKit.box(Color(0.93, 0.76, 0.55, a), 120), Rect2(m.x - 125, m.y - 150, 250, 330)); c.draw_style_box(UIKit.box(Color(0.33, 0.38, 0.23, a), 90), Rect2(m.x - 140, m.y - 175, 280, 108)); c.draw_rect(Rect2(m.x - 150, m.y - 92, 300, 20), Color(0.28, 0.325, 0.195, a)); var bl := 0.12 if fmod(t, 3.7) < 0.13 else 1.0
	for x: float in [-58.0, 58.0]: c.draw_set_transform(m + Vector2(x, 0), 0.0, Vector2(1, bl)); c.draw_circle(Vector2.ZERO, 56, Color(1, 1, 1, a)); c.draw_circle(look, 24, Color(0.08, 0.08, 0.08, a)); c.draw_circle(look + Vector2(-8, -8), 7, Color(1, 1, 1, a))
	c.draw_set_transform(Vector2.ZERO); c.draw_arc(m + Vector2(0, 82), 20, 0.3, PI - 0.3, 16, Color(0.35, 0.2, 0.15, a), 6.0, true)
	UIKit.text(c, Vector2(sz.x * 0.5, sz.y * 0.13), title, 56, Color(UIKit.PAPER, a), UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER); UIKit.bar(c, Rect2(bx, by, w, 16), v, Color(UIKit.ACCENT, a), Color(0, 0, 0, 0.4 * a)); UIKit.text(c, Vector2(sz.x * 0.5, by + 46), text, 22, Color(UIKit.PAPER, a), null, HORIZONTAL_ALIGNMENT_CENTER); UIKit.text(c, Vector2(sz.x * 0.5, sz.y * 0.88), tip, 24, Color(UIKit.MUTED, a), UIKit.body(), HORIZONTAL_ALIGNMENT_CENTER)
