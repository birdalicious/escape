class_name UIKit
## Shared look of every screen: colours, fonts, icons, theme and small drawing helpers.

const PANEL := Color(0.070, 0.088, 0.058, 0.84)
const PANEL_2 := Color(0.115, 0.140, 0.095, 0.92)
const LINE := Color(0.95, 0.93, 0.85, 0.14)
const PAPER := Color("f4efe2")
const MUTED := Color("bcb8a2")
const ACCENT := Color("f6a92c")
const GOOD := Color("93cf5c")
const BAD := Color("ee5b42")
const INFO := Color("7fc4e4")
const SHADOW := Color(0, 0, 0, 0.55)

static var _icons := {}; static var _items := {}; static var _theme: Theme
static var _fonts := {}

static func icon(n: String) -> Texture2D:
	if not _icons.has(n): var p := "res://assets/ui/icons/%s.svg" % n; _icons[n] = load(p) if ResourceLoader.exists(p) else null
	return _icons[n]

## Rendered picture of an inventory item (falls back to a category icon).
static func item_icon(id: String) -> Texture2D:
	if not _items.has(id): var p := "res://assets/ui/items/%s.png" % id; _items[id] = load(p) if ResourceLoader.exists(p) else null
	return _items[id] if _items[id] else icon(category_icon(id))

static func category_icon(id: String) -> String:
	if DB.WEAPONS.has(id): return "gun"
	if DB.MAGS.has(id): return "ammo"
	if DB.ATTACH.has(id): return "optic"
	if DB.GEAR.has(id): return {"helmet": "helmet", "vest": "vest", "backpack": "backpack", "face": "person"}.get(DB.GEAR[id].slot, "person")
	return {"item_bandage": "bandage", "item_spoon": "spoon", "item_tourniquet": "tourniquet", "item_morphine": "syringe", "item_epinephrine": "syringe", "item_bloodbag": "bloodbag", "item_medkit": "medkit", "item_toolkit": "wrench", "item_wirecutter": "cutter", "item_map": "map", "item_compass": "compass", "item_gps": "gps", "item_radio": "radio", "item_binocular": "binocular", "item_rangefinder": "binocular", "item_keys": "key", "item_documents": "papers", "item_laptop": "laptop", "nvg": "nvg", "satchel": "explosive", "mine_at": "explosive", "mine_ap": "explosive", "claymore": "explosive", "grenade_smoke": "smoke"}.get(id, "grenade" if id.begins_with("grenade") else "loot")

static func _font(f: String) -> Font:
	if not _fonts.has(f): _fonts[f] = load("res://assets/ui/fonts/%s.ttf" % f)
	return _fonts[f]
static func head() -> Font: return _font("Fredoka-SemiBold")
static func head2() -> Font: return _font("Fredoka-Medium")
static func body() -> Font: return _font("BarlowSemiCondensed-Medium")
static func bold() -> Font: return _font("BarlowSemiCondensed-SemiBold")

static func box(col := PANEL, radius := 10, border := 0, bcol := LINE, pad := 0) -> StyleBoxFlat:
	var s := StyleBoxFlat.new(); s.bg_color = col; s.set_corner_radius_all(radius); s.set_border_width_all(border); s.border_color = bcol; s.set_content_margin_all(pad); s.anti_aliasing = true; return s

static func theme() -> Theme:
	if _theme: return _theme
	var t := Theme.new(); _theme = t; t.default_font = body(); t.default_font_size = 19
	t.set_color("font_color", "Label", PAPER); t.set_color("font_color", "Button", PAPER); t.set_color("font_hover_color", "Button", Color.WHITE); t.set_color("font_pressed_color", "Button", ACCENT); t.set_color("font_focus_color", "Button", PAPER); t.set_color("font_disabled_color", "Button", Color(PAPER, 0.35)); t.set_font("font", "Button", bold())
	var n := box(PANEL_2, 9, 1, LINE); n.content_margin_left = 16; n.content_margin_right = 16; n.content_margin_top = 8; n.content_margin_bottom = 8
	var h := n.duplicate() as StyleBoxFlat; h.bg_color = Color(0.22, 0.26, 0.17, 0.96); h.border_color = Color(ACCENT, 0.75); var pr := n.duplicate() as StyleBoxFlat; pr.bg_color = Color(0.28, 0.22, 0.09, 0.96); pr.border_color = ACCENT; var di := n.duplicate() as StyleBoxFlat; di.bg_color = Color(0.09, 0.11, 0.08, 0.6); var fo := box(Color(0, 0, 0, 0), 9, 2, ACCENT)
	for a: Array in [["normal", n], ["hover", h], ["pressed", pr], ["disabled", di], ["focus", fo]]: for c: String in ["Button", "OptionButton"]: t.set_stylebox(a[0], c, a[1])
	t.set_color("font_color", "OptionButton", PAPER); t.set_font("font", "OptionButton", bold())
	t.set_stylebox("panel", "PanelContainer", box(Color(PANEL, 0.94), 14, 1, LINE, 18)); t.set_stylebox("panel", "PopupMenu", box(Color(0.09, 0.11, 0.075, 0.98), 9, 1, LINE, 6)); t.set_color("font_color", "PopupMenu", PAPER); t.set_stylebox("hover", "PopupMenu", box(Color(0.28, 0.22, 0.09), 6)); t.set_constant("v_separation", "PopupMenu", 8)
	t.set_constant("separation", "VBoxContainer", 8); t.set_constant("separation", "HBoxContainer", 10); t.set_color("font_color", "CheckButton", PAPER); t.set_color("font_hover_color", "CheckButton", Color.WHITE)
	var gr := box(Color(0.95, 0.93, 0.85, 0.16), 4); gr.content_margin_top = 4; gr.content_margin_bottom = 4; t.set_stylebox("slider", "HSlider", gr); var gf := box(ACCENT, 4); gf.content_margin_top = 4; gf.content_margin_bottom = 4; t.set_stylebox("grabber_area", "HSlider", gf); t.set_stylebox("grabber_area_highlight", "HSlider", gf)
	var sc := box(Color(1, 1, 1, 0.05), 4); sc.content_margin_left = 5; sc.content_margin_right = 5; t.set_stylebox("scroll", "VScrollBar", sc); for g: String in ["grabber", "grabber_highlight", "grabber_pressed"]: t.set_stylebox(g, "VScrollBar", box(Color(PAPER, 0.35 if g == "grabber" else 0.6), 4))
	t.set_stylebox("normal", "LineEdit", box(Color(0.05, 0.06, 0.04, 0.9), 8, 1, LINE, 8)); t.set_color("font_color", "LineEdit", PAPER); t.set_stylebox("panel", "TooltipPanel", box(Color(0.06, 0.075, 0.05, 0.97), 8, 1, LINE, 10)); t.set_color("font_color", "TooltipLabel", PAPER)
	return t

static func label(text: String, size := 19, col := PAPER, font: Font = null) -> Label:
	var l := Label.new(); l.text = text; l.add_theme_font_size_override("font_size", size); l.add_theme_color_override("font_color", col); if font: l.add_theme_font_override("font", font)
	return l

static func button(text: String, cb: Callable, ic := "", w := 0.0) -> Button:
	var b := Button.new(); b.text = text; b.pressed.connect(func() -> void: Sfx.ui("click", -6.0); cb.call()); b.mouse_entered.connect(func() -> void: Sfx.ui("hover", -16.0))
	if ic != "": b.icon = icon(ic); b.expand_icon = true; b.add_theme_constant_override("icon_max_width", 24)
	if w > 0.0: b.custom_minimum_size.x = w
	return b

## Text with a soft drop shadow, for drawing on top of the world.
static func text(c: CanvasItem, p: Vector2, s: String, size := 20, col := PAPER, font: Font = null, align := HORIZONTAL_ALIGNMENT_LEFT, w := -1.0) -> void:
	var f := font if font else bold(); var q := p
	if w < 0.0 and align != HORIZONTAL_ALIGNMENT_LEFT: var tw := f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x; q.x -= tw * (0.5 if align == HORIZONTAL_ALIGNMENT_CENTER else 1.0)
	c.draw_string(f, q + Vector2(1.2, 1.6), s, HORIZONTAL_ALIGNMENT_LEFT if w < 0.0 else align, w, size, Color(0, 0, 0, 0.6 * col.a)); c.draw_string(f, q, s, HORIZONTAL_ALIGNMENT_LEFT if w < 0.0 else align, w, size, col)

static func width(s: String, size := 20, font: Font = null) -> float:
	return (font if font else bold()).get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x

static func draw_icon(c: CanvasItem, n: String, center: Vector2, size: float, col := PAPER) -> void:
	var t := icon(n); if t: c.draw_texture_rect(t, Rect2(center - Vector2.ONE * size * 0.5, Vector2.ONE * size), false, col)

static func bar(c: CanvasItem, r: Rect2, v: float, col: Color, bg := Color(0, 0, 0, 0.45)) -> void:
	c.draw_style_box(box(bg, int(r.size.y * 0.5)), r)
	if v > 0.005: c.draw_style_box(box(col, int(r.size.y * 0.5)), Rect2(r.position, Vector2(maxf(r.size.y, r.size.x * clampf(v, 0, 1)), r.size.y)))
