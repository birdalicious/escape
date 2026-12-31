class_name ZeusCreate
extends PanelContainer
## The right side of the Zeus screen: everything that can be put down, with pictures. A click takes it in hand.

const TABS := [["Groups", "formation"], ["Men", "person"], ["Vehicles", "tank"], ["Things", "crate"], ["Fire", "explosive"], ["Events", "flag"]]
const KINDS := ["Crates", "Mines", "Targets", "Cover", "Buildings", "Odds and ends"]
var z: Zeus; var tabs := {}; var opts := VBoxContainer.new(); var body := VBoxContainer.new(); var cards := {}      # key -> [button, callable that makes the thing in hand]
static var _slim := {}; static var _near := {}

func _init(zeus: Zeus) -> void:
	z = zeus; set_anchors_preset(PRESET_RIGHT_WIDE); offset_left = -412; offset_right = -12; offset_top = 66; offset_bottom = -12; add_theme_stylebox_override("panel", UIKit.box(UIKit.PANEL, 12, 1, UIKit.LINE, 10))

func _ready() -> void:
	var v := VBoxContainer.new(); add_child(v); var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 4); v.add_child(h)
	for t: Array in TABS:
		var b := slim(UIKit.button(t[0], func() -> void: show_tab(t[0]), t[1]), 2.0, 5.0); b.toggle_mode = true; b.icon_alignment = HORIZONTAL_ALIGNMENT_CENTER; b.vertical_icon_alignment = VERTICAL_ALIGNMENT_TOP; b.add_theme_font_size_override("font_size", 14); b.custom_minimum_size = Vector2(59, 58); b.size_flags_horizontal = SIZE_EXPAND_FILL; tabs[t[0]] = b; h.add_child(b)
	opts.add_theme_constant_override("separation", 6); v.add_child(opts); var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; v.add_child(sc); body.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_theme_constant_override("separation", 8); sc.add_child(body); show_tab(Zeus.st.tab)

## Less air around the words than in the big menus, and no keyboard focus: the keys belong to the camera.
static func slim(b: Button, px := 9.0, py := 5.0) -> Button:
	for n: String in ["normal", "hover", "pressed", "disabled", "hover_pressed"]:
		var k := "%s/%d/%d" % [n, int(px), int(py)]
		if not _slim.has(k): var s := UIKit.theme().get_stylebox("pressed" if n == "hover_pressed" else n, "Button").duplicate() as StyleBoxFlat; s.content_margin_left = px; s.content_margin_right = px; s.content_margin_top = py; s.content_margin_bottom = py; _slim[k] = s
		b.add_theme_stylebox_override(n, _slim[k])
	b.focus_mode = FOCUS_NONE; b.expand_icon = false; b.add_theme_font_size_override("font_size", 17); b.add_theme_constant_override("h_separation", 6); b.add_theme_constant_override("icon_max_width", 20); return b

func show_tab(n: String) -> void:
	Zeus.st.tab = n; for k: String in tabs: (tabs[k] as Button).set_pressed_no_signal(k == n)
	for c in opts.get_children(): opts.remove_child(c); c.queue_free()
	match n:
		"Groups": _sides(); _first()
		"Men": _sides(["west", "east", "guer", "guard", "civ"]); _first()
		"Vehicles": _sides(["west", "east", "guer", "civ"]); _chips("cat", Palette.VEHICLES.keys().slice(1)); _ticks([["crew", "With crew"], ["air", "Aircraft in the air"]]); _first(); _find()
		"Things": _chips("thing", KINDS); _find()
		"Fire": _sides(["west", "east", "guer"])
	fill()

func fill() -> void:
	cards.clear(); for c in body.get_children(): body.remove_child(c); c.queue_free()
	match Zeus.st.tab:
		"Groups": _groups()
		"Men": _men()
		"Vehicles": _vehicles()
		"Things": _things()
		"Fire": _fire()
		"Events": _events()
	lit(z.arm.get("key", ""))

## The pictures have a lot of air around the thing itself: this shows the middle only.
static func near(t: Texture2D, k := 0.7) -> Texture2D:
	if t == null or String(t.resource_path).contains("/icons/"): return t
	if not _near.has(t): var a := AtlasTexture.new(); a.atlas = t; var z_ := t.get_size() * k; a.region = Rect2((t.get_size() - z_) * 0.5, z_); _near[t] = a
	return _near[t]

## Lights up the card of the thing in hand.
func lit(key: String) -> void:
	for k: String in cards: (cards[k][0] as Button).set_pressed_no_signal(k == key)

## A setting has changed: the thing in hand changes with it.
func _again() -> void:
	var k: String = z.arm.get("key", ""); if k == "": return
	z.arm = {}; if cards.has(k): z.hand((cards[k][1] as Callable).call())
	else: z.hand({})

# ---------------------------------------------------------------- settings above the cards
func _flow(gap := 4) -> HFlowContainer:
	var h := HFlowContainer.new(); h.add_theme_constant_override("h_separation", gap); h.add_theme_constant_override("v_separation", gap); return h

func _sides(which := ["west", "east", "guer", "guard"]) -> void:
	if Zeus.st.fac not in which: Zeus.st.fac = "east" if Zeus.st.fac == "guard" else "west"
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 4); opts.add_child(h); var bs := []
	for q: Array in Palette.SIDES:
		if q[0] not in which: continue
		var b := slim(UIKit.button(q[1], func() -> void: Zeus.st.fac = q[0]; for r: Array in bs: (r[0] as Button).set_pressed_no_signal(r[1] == q[0]); fill(); _again()), 5.0); b.toggle_mode = true; b.set_pressed_no_signal(q[0] == Zeus.st.fac); b.size_flags_horizontal = SIZE_EXPAND_FILL; b.add_theme_font_size_override("font_size", 16); h.add_child(b); bs.append([b, q[0]])
		var col: Color = Zeus.hue(Loadouts.FACTIONS[q[0]].side); b.add_theme_color_override("font_color", col.lightened(0.25)); b.add_theme_color_override("font_pressed_color", col.lightened(0.45)); b.add_theme_color_override("font_hover_color", col.lightened(0.5))

func _chips(key: String, names: Array) -> void:
	var h := _flow(); opts.add_child(h); var bs := []
	for n: String in names: var b := slim(UIKit.button(n, func() -> void: Zeus.st[key] = n; Zeus.st.find = ""; show_tab(Zeus.st.tab)), 8.0, 3.0); b.toggle_mode = true; b.set_pressed_no_signal(Zeus.st[key] == n and Zeus.st.find == ""); b.add_theme_font_size_override("font_size", 16); h.add_child(b); bs.append(b)

func _ticks(rows: Array) -> void:
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 4); opts.add_child(h)
	for r: Array in rows: var b := slim(UIKit.button(r[1], func() -> void: Zeus.st[r[0]] = not Zeus.st[r[0]]; _again()), 8.0, 3.0); b.toggle_mode = true; b.set_pressed_no_signal(Zeus.st[r[0]]); b.size_flags_horizontal = SIZE_EXPAND_FILL; b.add_theme_font_size_override("font_size", 16); h.add_child(b)

func _first() -> void:
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 8); opts.add_child(h); h.add_child(UIKit.label("First they", 17, UIKit.MUTED)); var o := OptionButton.new(); o.focus_mode = FOCUS_NONE; o.add_theme_font_size_override("font_size", 17); o.size_flags_horizontal = SIZE_EXPAND_FILL; h.add_child(o)
	for i in Palette.FIRST.size(): o.add_item((Palette.FIRST[i][1] as String)[0].to_lower() + (Palette.FIRST[i][1] as String).substr(1)); if Palette.FIRST[i][0] == Zeus.st.first: o.select(i)
	o.item_selected.connect(func(i: int) -> void: Zeus.st.first = Palette.FIRST[i][0]; Sfx.ui("click", -8.0))

func _find() -> void:
	var e := LineEdit.new(); e.placeholder_text = "Find"; e.text = Zeus.st.find; e.clear_button_enabled = true; e.focus_mode = FOCUS_CLICK; e.add_theme_font_size_override("font_size", 17); opts.add_child(e); e.text_changed.connect(func(t: String) -> void: Zeus.st.find = t; fill())

# ---------------------------------------------------------------- cards
func _head(text: String) -> void: body.add_child(UIKit.label(text, 17, UIKit.MUTED, UIKit.head2()))

func _grid() -> HFlowContainer: var g := _flow(6); g.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_child(g); return g

func _btn(to: Control, key: String, make: Callable, sz: Vector2) -> Button:
	var b := slim(UIKit.button("", func() -> void: z.hand(make.call()))); b.toggle_mode = true; b.custom_minimum_size = sz; b.button_mask = MOUSE_BUTTON_MASK_LEFT; to.add_child(b); cards[key] = [b, make]; return b

func _card(to: Control, key: String, tex: Texture2D, text: String, make: Callable, sz: Vector2, fs := 15) -> void:
	var b := _btn(to, key, make, sz); var v := VBoxContainer.new(); v.set_anchors_preset(PRESET_FULL_RECT); v.offset_left = 4; v.offset_right = -4; v.offset_top = 4; v.offset_bottom = -5; v.mouse_filter = MOUSE_FILTER_IGNORE; v.add_theme_constant_override("separation", 0); b.add_child(v)
	var r := TextureRect.new(); r.texture = tex; r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; r.size_flags_vertical = SIZE_EXPAND_FILL; r.mouse_filter = MOUSE_FILTER_IGNORE; v.add_child(r)
	var l := UIKit.label(text, fs, UIKit.PAPER, UIKit.bold()); l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; l.clip_text = true; v.add_child(l)

## A wide one: pictures on the left, name and a few words.
func _row(key: String, pics: Array, text: String, sub: String, make: Callable, ph := 46.0) -> void:
	var b := _btn(body, key, make, Vector2(0, 64)); b.size_flags_horizontal = SIZE_EXPAND_FILL; var h := HBoxContainer.new(); h.set_anchors_preset(PRESET_FULL_RECT); h.offset_left = 10; h.offset_right = -8; h.mouse_filter = MOUSE_FILTER_IGNORE; h.add_theme_constant_override("separation", 12); b.add_child(h); var v := VBoxContainer.new(); v.alignment = BoxContainer.ALIGNMENT_CENTER; v.size_flags_horizontal = SIZE_EXPAND_FILL; v.mouse_filter = MOUSE_FILTER_IGNORE; v.add_theme_constant_override("separation", -3)
	var p := HBoxContainer.new(); p.mouse_filter = MOUSE_FILTER_IGNORE; p.add_theme_constant_override("separation", -14); h.add_child(p)
	for t: Variant in pics:
		var r := TextureRect.new(); r.texture = t if t is Texture2D else UIKit.icon(t); if t is String: r.modulate = UIKit.ACCENT
		r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; r.custom_minimum_size = Vector2(ph if t is Texture2D else 34.0, ph); r.mouse_filter = MOUSE_FILTER_IGNORE; p.add_child(r)
	h.add_child(v); var l := UIKit.label(text, 18, UIKit.PAPER, UIKit.bold()); l.clip_text = true; l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; v.add_child(l)
	if sub != "": var m := UIKit.label(sub, 15, UIKit.MUTED); m.clip_text = true; m.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; v.add_child(m)

static func _side() -> int: return Loadouts.FACTIONS[Zeus.st.fac].side
static func _veh_pic(id: String) -> Texture2D: var t := Palette.pic("vehicles", id); return near(t) if t else UIKit.icon("wheel")
func _hit(name_: String) -> bool: return Zeus.st.find == "" or name_.to_lower().contains((Zeus.st.find as String).to_lower())

func _groups() -> void:
	var fac: String = Zeus.st.fac; var roles: Dictionary = Loadouts.FACTIONS[fac].roles; _head("On foot")
	for g: Array in Palette.GROUPS:
		var list: Array = Loadouts.GROUPS[g[0]]; if (fac == "guard") != (g[0] == "guards") or g[0] == "specops" and not roles.has("specops") or g[0] == "aa_team" and not roles.has("aa") or g[0] == "sniper_team" and not roles.has("sniper"): continue
		var pics := []
		for r: String in list.slice(0, 4): var t := Palette.pic("men", "%s_%s" % [fac, r]); pics.append(t if t else Palette.pic("men", "%s_rifleman" % fac))
		_row("group:" + g[0], pics, g[1], "%d men" % list.size(), func() -> Dictionary: return {"k": "group", "id": g[0], "fac": Zeus.st.fac, "side": _side(), "n": g[1], "key": "group:" + g[0]})
	if fac == "guard": return
	_head("On wheels and wings")
	for c: Array in Palette.COLUMNS:
		var id: String = c[1].get(fac, c[1][""]); var n: int = Loadouts.GROUPS[c[2]].size() if c[2] != "" else 0; var kind: String = VDB.get_def(id).kind
		_row("column:" + c[0], [_veh_pic(id)], c[0], VDB.get_def(id).name + (", %d men on board" % n if n > 0 else ""), func() -> Dictionary: return {"k": "vehicle", "id": id, "fac": Zeus.st.fac, "crew": Zeus.st.fac, "squad": c[2], "air": Zeus.st.air and kind in ["heli", "plane"], "side": _side(), "n": c[0], "key": "column:" + c[0]}, 74.0 if VDB.get_def(id).kind != "static" else 60.0)

func _men() -> void:
	var g := _grid(); var fac: String = Zeus.st.fac
	for r: String in Loadouts.FACTIONS[fac].roles: var key := "man:" + r; _card(g, key, Palette.pic("men", "%s_%s" % [fac, r]), Loadouts.role_name(r), func() -> Dictionary: return {"k": "man", "id": r, "fac": Zeus.st.fac, "side": _side(), "n": Loadouts.role_name(r), "key": key}, Vector2(118, 132))

func _vehicles() -> void:
	var g := _grid()
	for id: String in VDB.ids():
		var d := VDB.get_def(id); if Zeus.st.find == "" and not Palette.in_cat(id, Zeus.st.cat) or not _hit(d.name): continue
		var key := "vehicle:" + id
		_card(g, key, _veh_pic(id), d.name, func() -> Dictionary: return {"k": "vehicle", "id": id, "fac": Zeus.st.fac, "crew": Zeus.st.fac if Zeus.st.crew else "", "pal": "" if Zeus.st.crew else Loadouts.FACTIONS[Zeus.st.fac].palette, "air": Zeus.st.crew and Zeus.st.air and d.kind in ["heli", "plane"], "side": _side() if Zeus.st.crew else -1, "n": d.name, "key": key}, Vector2(180, 118), 16)

func _things() -> void:
	var g := _grid(); var all_: bool = Zeus.st.find != ""; var cat: String = Zeus.st.thing; var fac: String = "west" if Zeus.st.fac in ["civ", "guard"] else Zeus.st.fac
	for q: Array in [["Crates", Palette.CRATES, "crate"], ["Mines", Palette.MINES, "charge"], ["Targets", Palette.TARGETS, "target"], ["Cover", Palette.THINGS.Cover, "thing"], ["Buildings", Palette.THINGS.Buildings, "thing"], ["Odds and ends", Palette.THINGS["Odds and ends"], "thing"]]:
		if not all_ and q[0] != cat: continue
		for t: Array in q[1]:
			if not _hit(t[1]): continue
			var key := "%s:%s" % [q[2], t[0]]; var tex: Texture2D = null; var r := 1.2
			match q[2]:
				"charge": tex = UIKit.item_icon(t[0])
				"crate", "target": tex = Palette.pic("things", ("crate_" if q[2] == "crate" else "target_") + (t[0] if t[0] != "everything" else "supply"))
				_: tex = near(Palette.pic("things", t[0]), 0.82); r = 2.0
			if tex == null: tex = UIKit.icon("crate" if q[2] == "crate" else "target")
			_card(g, key, tex, t[1], func() -> Dictionary: return {"k": q[2], "id": t[0], "fac": fac, "n": t[1], "r": r, "keep": q[2] == "thing" and cat == "Cover", "key": key}, Vector2(118, 112), 14)

func _fire() -> void:
	_head("From far away")
	for f: Array in Palette.FIRE: _row("fire:" + f[0], [f[3]], f[1], f[2], func() -> Dictionary: return {"k": "fire", "id": f[0], "fac": Zeus.st.fac, "n": f[1], "r": {"mortar": 30.0, "howitzer": 50.0, "rockets": 95.0, "bomb": 14.0, "smoke": 18.0, "bolt": 5.0}.get(f[0], 12.0), "key": "fire:" + f[0]})
	_head("Right here, right now"); var g := _grid()
	for b: Array in Palette.BANGS: var key: String = "bang:" + b[0]; var r: float = DB.EXPLOSIONS[b[0]].get("r", 5.0); var c := _btn(g, key, func() -> Dictionary: return {"k": "fire", "id": b[0], "fac": Zeus.st.fac, "n": b[1], "r": clampf(r, 2.0, 60.0), "keep": true, "key": key}, Vector2(180, 34)); c.text = b[1]; c.add_theme_font_size_override("font_size", 16); c.clip_text = true

func _events() -> void:
	for t: Array in z.mode.zeus_tools():
		_head(t[0])
		for e: Dictionary in t[1]:
			if e.has("set"): _slide(e); continue
			var key := "tool:" + (e.text as String); var b := slim(UIKit.button(e.text, func() -> void: _use(e, key), e.icon), 12.0, 7.0); b.alignment = HORIZONTAL_ALIGNMENT_LEFT; b.toggle_mode = e.has("at"); b.size_flags_horizontal = SIZE_EXPAND_FILL; body.add_child(b); if e.has("at"): cards[key] = [b, func() -> Dictionary: return _call(e, key)]
	_head("Battles, where you click")
	for b: Array in Maker.BATTLES: if b[0] not in ["airstrike", "mortars"]: _row("fight:" + b[0], [b[3]], b[1], (b[2] as String).get_slice(". ", 0).trim_suffix("."), func() -> Dictionary: return {"k": "fight", "id": b[0], "n": b[1], "r": 12.0, "key": "fight:" + b[0]})

func _call(e: Dictionary, key: String) -> Dictionary: return {"k": "call", "cb": e.at, "n": e.text, "icon": e.icon, "r": 14.0, "key": key}

func _use(e: Dictionary, key: String) -> void:
	if e.has("at"): z.hand(_call(e, key)); return
	z.mk.used += 1; var w: Variant = e.do.call(); if w is String and w != "": z.pc.hud.note(w, e.icon, UIKit.ACCENT)

func _slide(e: Dictionary) -> void:
	var h := HBoxContainer.new(); body.add_child(h); var l := UIKit.label(e.text, 17); l.custom_minimum_size.x = 52; h.add_child(l); var s := HSlider.new(); s.focus_mode = FOCUS_NONE; s.max_value = e.max; s.value = e.get.call(); s.size_flags_horizontal = SIZE_EXPAND_FILL; s.size_flags_vertical = SIZE_SHRINK_CENTER; h.add_child(s)
	var o := UIKit.label(e.show.call(s.value), 17, UIKit.ACCENT); o.custom_minimum_size.x = 96; h.add_child(o); s.value_changed.connect(func(x: float) -> void: o.text = e.show.call(x); e.set.call(x); z.mk.used += 1)
