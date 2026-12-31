class_name InventoryScreen
extends Control
## Two columns: whatever is open on the left, you on the right. Click moves things across, right click offers more.

class Row extends Control:
	signal act(alt: bool, all: bool)
	var icon: Texture2D; var title := ""; var sub := ""; var right := ""; var big := false; var on := true; var tag := ""; var _hot := false; var is_slot := false
	func _init(ic: Texture2D, t: String, s := "", r := "", big_ := false) -> void:
		icon = ic; title = t; sub = s; right = r; big = big_; custom_minimum_size = Vector2(0, 62 if big_ else 44); mouse_filter = Control.MOUSE_FILTER_PASS; mouse_entered.connect(func() -> void: _hot = true; Sfx.ui("hover", -18.0); queue_redraw()); mouse_exited.connect(func() -> void: _hot = false; queue_redraw()); size_flags_horizontal = SIZE_EXPAND_FILL
	func _gui_input(e: InputEvent) -> void:
		if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]: accept_event(); act.emit(e.button_index == MOUSE_BUTTON_RIGHT, e.shift_pressed)
	func _draw() -> void:
		var h := size.y; draw_style_box(UIKit.box(Color(0.24, 0.27, 0.17, 0.95) if _hot and on else (Color(0.13, 0.155, 0.10, 0.85) if not is_slot or title != "" else Color(0.08, 0.095, 0.06, 0.6)), 8, 1, Color(UIKit.ACCENT, 0.7) if _hot and on else UIKit.LINE), Rect2(0, 0, size.x, h - 4.0)); var iw := h * 1.9 if big else h - 8.0; var x := 8.0
		if icon: var ts := icon.get_size(); var k := minf(iw / ts.x, (h - 10.0) / ts.y); draw_texture_rect(icon, Rect2(Vector2(x + iw * 0.5, h * 0.5 - 2.0) - ts * k * 0.5, ts * k), false, Color(1, 1, 1, 1.0 if on else 0.4))
		x += iw + 12.0; var y := h * 0.5 + (4.0 if sub == "" else -4.0); draw_string(UIKit.bold(), Vector2(x, y), title, HORIZONTAL_ALIGNMENT_LEFT, size.x - x - 70.0, 19 if not big else 21, UIKit.PAPER if on else UIKit.MUTED); if sub != "": draw_string(UIKit.body(), Vector2(x, y + 18.0), sub, HORIZONTAL_ALIGNMENT_LEFT, size.x - x - 60.0, 15, UIKit.MUTED)
		if right != "": var w := UIKit.width(right, 20); draw_string(UIKit.bold(), Vector2(size.x - w - 14.0, h * 0.5 + 4.0), right, HORIZONTAL_ALIGNMENT_LEFT, -1, 20, UIKit.ACCENT)

var pc: PlayerController; var s: Soldier; var other: Object; var left := VBoxContainer.new(); var right := VBoxContainer.new(); var ltitle: Label; var rtitle: Label; var weight: Label; var cap := ProgressBar.new(); var menu := PopupMenu.new(); var _cbs: Array[Callable] = []; var _dirty := true; var _listen: Array = []

func _init(c: PlayerController, o: Object) -> void:
	pc = c; s = c.s; other = o; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme()
	if other == null: for k in Game.world.crates: if is_instance_valid(k) and k is Crate and k.global_position.distance_to(s.global_position) < 2.4: other = k; break
	if other is Crate: other.open_lid(true)

func _ready() -> void:
	var bg := ColorRect.new(); bg.color = Color(0.03, 0.04, 0.02, 0.55); bg.set_anchors_preset(PRESET_FULL_RECT); bg.mouse_filter = MOUSE_FILTER_IGNORE; add_child(bg)
	var h := HBoxContainer.new(); h.set_anchors_preset(PRESET_FULL_RECT); h.offset_left = 210; h.offset_right = -210; h.offset_top = 80; h.offset_bottom = -70; h.add_theme_constant_override("separation", 24); add_child(h)
	for i in 2:
		var p := PanelContainer.new(); p.size_flags_horizontal = SIZE_EXPAND_FILL; p.size_flags_vertical = SIZE_EXPAND_FILL; h.add_child(p); var v := VBoxContainer.new(); p.add_child(v); var hd := HBoxContainer.new(); v.add_child(hd); var t := UIKit.label("", 30, UIKit.PAPER, UIKit.head()); t.size_flags_horizontal = SIZE_EXPAND_FILL; t.clip_text = true; hd.add_child(t)
		if i == 0: ltitle = t; hd.add_child(UIKit.button("Take what fits my guns", func() -> void: _grab(), "ammo"))
		else: rtitle = t; weight = UIKit.label("", 18, UIKit.MUTED); hd.add_child(weight); cap.show_percentage = false; cap.custom_minimum_size.y = 8; cap.add_theme_stylebox_override("background", UIKit.box(Color(0, 0, 0, 0.4), 4)); cap.add_theme_stylebox_override("fill", UIKit.box(UIKit.ACCENT, 4)); v.add_child(cap)
		var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; v.add_child(sc); var l := left if i == 0 else right; l.size_flags_horizontal = SIZE_EXPAND_FILL; l.add_theme_constant_override("separation", 3); sc.add_child(l)
	var hint := UIKit.label("Click: move across    Shift+click: the whole stack    Right click: more    %s: close" % Game.key_name("inventory"), 17, UIKit.MUTED); hint.set_anchors_preset(PRESET_BOTTOM_WIDE); hint.offset_top = -52; hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; add_child(hint); add_child(menu); menu.id_pressed.connect(func(i: int) -> void: if i < _cbs.size(): _cbs[i].call())
	_watch(s.inv.changed); _watch_other(); rebuild()

func _watch(g: Signal) -> void:
	var cb := func() -> void: _dirty = true
	g.connect(cb); _listen.append([g, cb])

func _watch_other() -> void:
	if other is Soldier: _watch(other.inv.changed)
	elif other: _watch(other.cargo.changed)

func _exit_tree() -> void:
	for l: Array in _listen: if (l[0] as Signal).get_object() != null and (l[0] as Signal).is_connected(l[1]): (l[0] as Signal).disconnect(l[1])
	if is_instance_valid(other) and other is Crate: other.open_lid(false)
	if is_instance_valid(s): s.refresh_weapon()

func _process(_dt: float) -> void:
	if s.dead or s.unconscious: pc.close_screen(); return
	if other and (not is_instance_valid(other) or Interact.pos_of(other).distance_to(s.global_position) > (6.5 + (other.half.length() if other is Vehicle else 0.0)) and s.vehicle != other): other = null; _dirty = true
	if _dirty: _dirty = false; rebuild()

func _src() -> Object: return null if other == null else (other.inv if other is Soldier else other.cargo)

# ================================================================ lists
static func sort_key(e: Dictionary) -> int:
	return 0 if e.kind == "weapon" else (1 if e.kind == "gear" else (2 if DB.MAGS.has(e.id) else (3 if DB.ITEMS.get(e.id, {}).has("throw") else (4 if String(e.id).begins_with("item_") else 5))))

func rebuild() -> void:
	for l: VBoxContainer in [left, right]: for c in l.get_children(): l.remove_child(c); c.queue_free()
	ltitle.text = "On the ground" if other == null else Interact.name_of(other, s); rtitle.text = s.display_name; var src := _src(); var es: Array = src.contents().duplicate() if src else []; es.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return sort_key(a) < sort_key(b) or sort_key(a) == sort_key(b) and DB.item_name(a.id) < DB.item_name(b.id))
	if es.is_empty(): var t := UIKit.label("Nothing here. Things you drop will land here.", 18, UIKit.MUTED); left.add_child(t)
	for e: Dictionary in es: _row(left, e, func(alt: bool, all: bool) -> void: _click_other(e, alt, all))
	# me: worn slots first
	var inv := s.inv; for k: String in ["primary", "launcher", "handgun"]:
		var w: Firearm = inv.get(k)
		if w: _row(right, {"kind": "weapon", "id": w.id, "n": 1, "ammo": -1, "ref": w, "slot": k}, func(alt: bool, all: bool) -> void: _click_mine({"kind": "weapon", "id": w.id, "ref": w, "slot": k, "n": 1, "ammo": -1}, alt, all))
	var g := GridContainer.new(); g.columns = 2; g.add_theme_constant_override("h_separation", 4); g.add_theme_constant_override("v_separation", 3); right.add_child(g)
	for k: String in ["helmet", "face", "vest", "backpack"]: var id: String = inv.get(k); if id != "": var r := Row.new(UIKit.item_icon(id), DB.item_name(id), _gear_sub(id)); r.tooltip_text = "Click to take off"; r.act.connect(func(alt: bool, all: bool) -> void: _click_mine({"kind": "gear", "id": id, "slot": k, "n": 1, "ammo": -1}, alt, all)); g.add_child(r)
	if inv.nvg: var r := Row.new(UIKit.item_icon("nvg"), "Night vision"); r.act.connect(func(alt: bool, all: bool) -> void: _click_mine({"kind": "gear", "id": "nvg", "slot": "nvg", "n": 1, "ammo": -1}, alt, all)); g.add_child(r)
	var it := inv.items.duplicate(); it.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: a = a.merged({"kind": "item"}); b = b.merged({"kind": "item"}); return sort_key(a) < sort_key(b) or sort_key(a) == sort_key(b) and DB.item_name(a.id) < DB.item_name(b.id))
	for e: Dictionary in it: _row(right, {"kind": "item", "id": e.id, "n": e.n, "ammo": e.ammo}, func(alt: bool, all: bool) -> void: _click_mine({"kind": "item", "id": e.id, "n": e.n, "ammo": e.ammo, "it": e}, alt, all))
	cap.max_value = inv.capacity(); cap.value = inv.used(); var m := inv.mass(); weight.text = "%.0f kg" % m; weight.add_theme_color_override("font_color", UIKit.MUTED if m < 32.0 else (UIKit.ACCENT if m < 45.0 else UIKit.BAD)); weight.tooltip_text = "Over 32 kg you tire faster and your aim wobbles more."

func _gear_sub(id: String) -> String:
	var g: Dictionary = DB.GEAR.get(id, {}); var o: Array[String] = []
	if g.get("armor", 0.0) > 0.0: o.append("armour %.1f" % g.armor)
	if g.get("cap", 0) > 0: o.append("+%d space" % g.cap)
	return "   ".join(o)

func _row(to: Control, e: Dictionary, cb: Callable) -> void:
	var sub := ""; var r := ""; var big := false
	if e.kind == "weapon":
		var w: Firearm = e.ref; big = true; var at: Array[String] = []; for k: String in w.attachments: if DB.ATTACH.has(w.attachments[k]): at.append(DB.ATTACH[w.attachments[k]].name)
		sub = ("%d/%d  %s" % [w.rounds, w.mag_size(), DB.item_name(w.mag_id)] if w.mag_id != "" else "no magazine") + ("   +" + ", ".join(at) if at else "")
	elif DB.MAGS.has(e.id): sub = "%d of %d rounds" % [e.ammo, DB.MAGS[e.id][1]] if e.ammo >= 0 else "%d rounds" % DB.MAGS[e.id][1]
	elif e.kind == "gear": sub = _gear_sub(e.id)
	if e.n > 1: r = "x%d" % e.n
	var row := Row.new(UIKit.item_icon(e.id), DB.item_name(e.id), sub, r, big); row.act.connect(cb); to.add_child(row)

# ================================================================ moving things
func _pile() -> Object:
	if other == null: other = Crate.pile_at(s.global_position); _watch_other()
	return other

func _put_other(e: Dictionary) -> void:
	var o := _pile()
	if o is Soldier:
		var i: Inventory = o.inv
		if e.kind == "weapon":
			if i.get(e.ref.def.slot) != null: Crate.pile_at(s.global_position).cargo.add_weapon(e.ref); return
			i.set(e.ref.def.slot, e.ref); i.changed.emit(); o.refresh_weapon()
		elif e.id == "nvg" and not i.nvg: i.nvg = true; i.changed.emit()
		elif DB.GEAR.has(e.id):
			var k: String = DB.GEAR[e.id].slot; if i.get(k) != "": Crate.pile_at(s.global_position).cargo.add_item(e.id); return
			i.set(k, e.id); i.changed.emit(); o.rig.refresh_gear()
		else: i.add(e.id, e.n, e.ammo)
	elif e.kind == "weapon": o.cargo.add_weapon(e.ref)
	else: o.cargo.add_item(e.id, e.n, e.ammo)

func _take_other(e: Dictionary, n: int) -> int:
	if other is Soldier:
		var i: Inventory = other.inv
		if e.has("slot"): i.set(e.slot, null if e.kind == "weapon" else (false if e.slot == "nvg" else "")); i.changed.emit(); other.refresh_weapon(); return 1
		for it in i.items:
			if it.id != e.id or it.ammo != e.ammo: continue
			var t := mini(n, int(it.n)); it.n -= t; if it.n <= 0: i.items.erase(it)
			i.changed.emit(); return t
		return 0
	var c: Cargo = other.cargo; for k in c.stuff.size(): if c.stuff[k].id == e.id and c.stuff[k].ammo == e.ammo and c.stuff[k].get("ref") == e.get("ref"): return c.take(k, n).n
	return 0

func _click_other(e: Dictionary, alt: bool, all: bool) -> void:
	if alt:
		var o := []
		if e.kind == "weapon":
			o = [["Take it", func() -> void: _take(e, 1)], ["Take its magazine", func() -> void: _strip_mag(e.ref)]]
			for k: String in e.ref.attachments: if DB.ATTACH.has(e.ref.attachments[k]): o.append(["Unscrew: " + DB.item_name(e.ref.attachments[k]), func() -> void: _strip(e.ref, k)])
		else: o = [["Take one", func() -> void: _take(e, 1)], ["Take all that fits", func() -> void: _take(e, 999)]]
		_popup(o); return
	_take(e, 999 if all else 1)

func _take(e: Dictionary, n: int) -> void:
	var i := s.inv
	if e.kind == "weapon":
		var w: Firearm = e.ref; var k: String = w.def.slot; var old: Firearm = i.get(k); if _take_other(e, 1) == 0: return
		i.set(k, w); i.changed.emit(); if old: _put_other({"kind": "weapon", "id": old.id, "ref": old, "n": 1, "ammo": -1})
		s.refresh_weapon(); if s.vehicle == null: s.select(k, true)
	elif e.id == "nvg" and not i.nvg:
		if _take_other(e, 1) > 0: i.nvg = true; i.changed.emit(); s.rig.refresh_gear()
	elif DB.GEAR.has(e.id):
		var k: String = DB.GEAR[e.id].slot; var old: String = i.get(k); if _take_other(e, 1) == 0: return
		i.set(k, e.id); i.changed.emit(); if old != "": _put_other({"kind": "gear", "id": old, "n": 1, "ammo": -1})
		_overflow(); s.rig.refresh_gear()
	else:
		var free := (i.capacity() - i.used()) / maxi(1, DB.item_size(e.id)); var c := mini(mini(n, e.n), free)
		if c <= 0: pc.hud.note("No room for that", "backpack"); Sfx.ui("error", -8.0); return
		c = _take_other(e, c); if c > 0: i.add(e.id, c, e.ammo)
	Sfx.ui("pickup" if Sfx.has("pickup") else "click", -8.0); _dirty = true

func _overflow() -> void:
	var i := s.inv; var n := 0
	while i.used() > i.capacity() and not i.items.is_empty() and n < 400: n += 1; var it := i.items[-1]; i.remove(it.id, 1); _put_other({"kind": "item", "id": it.id, "n": 1, "ammo": it.ammo})
	if n > 0: pc.hud.note("Did not all fit: the rest is on the left", "backpack")

func _click_mine(e: Dictionary, alt: bool, all: bool) -> void:
	if alt:
		var o := []
		if e.kind == "weapon":
			var w: Firearm = e.ref; o.append(["Use", func() -> void: s.select(e.slot, true); _dirty = true]); if w.rounds > 0 and not w.def.get("disposable", false): o.append(["Unload", func() -> void: _strip_mag(w)])
			for k: String in w.attachments: if DB.ATTACH.has(w.attachments[k]): o.append(["Unscrew: " + DB.item_name(w.attachments[k]), func() -> void: _strip(w, k)])
			for it in s.inv.items: if DB.ATTACH.has(it.id) and attachable(w, it.id): o.append(["Attach: " + DB.item_name(it.id), func() -> void: _attach(w, it.id)])
			o.append(["Drop", func() -> void: _give(e, 1)])
		else:
			if DB.ATTACH.has(e.id): for w: Firearm in [s.inv.primary, s.inv.handgun]: if w and attachable(w, e.id): o.append(["Attach to " + w.name(), func() -> void: _attach(w, e.id)])
			if String(e.id).begins_with("item_") and String(e.id).substr(5) in ["bandage", "tourniquet", "morphine", "epinephrine", "bloodbag", "medkit"]: o.append(["Use on yourself", func() -> void: pc.close_screen(); s.treat(s, String(e.id).substr(5))])
			if DB.ITEMS.get(e.id, {}).has("throw"): o.append(["Keep in hand", func() -> void: s.nade_id = e.id])
			if DB.MAGS.has(e.id) and s.weapon and e.id in s.weapon.def.mags: o.append(["Load", func() -> void: pc.close_screen(); s.start_reload(e.id)])
			o.append(["Drop one", func() -> void: _give(e, 1)]); if e.n > 1: o.append(["Drop all", func() -> void: _give(e, 999)])
		_popup(o); return
	if DB.ATTACH.has(e.id) and not all: for w: Firearm in [s.inv.primary, s.inv.handgun]: if w and attachable(w, e.id) and not w.attachments.has(DB.ATTACH[e.id].slot): _attach(w, e.id); return
	_give(e, 999 if all else 1)

func _give(e: Dictionary, n: int) -> void:
	var i := s.inv
	if e.has("slot"):
		if e.kind == "weapon": i.set(e.slot, null); _put_other(e); i.changed.emit(); s.refresh_weapon()
		elif e.slot == "nvg": i.nvg = false; s.nvg_on = false; _put_other(e); i.changed.emit(); s.rig.refresh_gear()
		else: i.set(e.slot, ""); _put_other(e); i.changed.emit(); _overflow(); s.rig.refresh_gear()
	else:
		var it: Dictionary = e.get("it", {}); var c := mini(n, int(it.get("n", 0))); if c <= 0: return
		it.n -= c; if it.n <= 0: i.items.erase(it)
		i.changed.emit(); _put_other({"kind": "item", "id": e.id, "n": c, "ammo": e.ammo})
	Sfx.ui("drop_item" if Sfx.has("drop_item") else "click", -8.0); _dirty = true

static func attachable(w: Firearm, a: String) -> bool:
	var d: Dictionary = DB.ATTACH[a]
	if a == "suppressor_pistol": return w.def.slot == "handgun"
	if w.def.slot != "primary": return false
	if a == "suppressor_rifle": return not w.def.get("belt", false) and w.id not in ["shotgun_12", "amr_50"]
	if d.slot == "under": return not w.def.get("bipod", false) and (a != "ugl_40" or w.id in ["carbine_556", "ak_545", "akm_762"])
	return w.def.get("rail", false)

func _attach(w: Firearm, a: String) -> void:
	if s.inv.remove(a) == 0: return
	var k: String = DB.ATTACH[a].slot; var old: String = w.attachments.get(k, ""); w.attach(a); if old != "" and DB.ATTACH.has(old): s.inv.add(old)
	if s.rig: s.rig.set_weapon(s.weapon)
	Sfx.ui("click", -4.0); s.inv.changed.emit()

func _strip(w: Firearm, k: String) -> void:
	var a: String = w.attachments.get(k, ""); w.attachments.erase(k)
	if DB.ATTACH.has(a) and s.inv.fits(a): s.inv.add(a)
	elif DB.ATTACH.has(a): _put_other({"kind": "item", "id": a, "n": 1, "ammo": -1})
	if s.rig: s.rig.set_weapon(s.weapon)
	Sfx.ui("click", -4.0); s.inv.changed.emit(); _dirty = true

func _strip_mag(w: Firearm) -> void:
	if w.rounds <= 0 or w.def.get("disposable", false): return
	if s.inv.fits(w.mag_id): s.inv.add(w.mag_id, 1, w.rounds); w.rounds = 0; Sfx.ui("click", -4.0); _dirty = true

func _grab() -> void:
	var src := _src(); if src: Interact.grab_ammo(s, src); src.changed.emit(); _dirty = true

func _popup(o: Array) -> void:
	menu.clear(); _cbs.clear(); for a: Array in o: menu.add_item(a[0], _cbs.size()); _cbs.append(func() -> void: (a[1] as Callable).call(); _dirty = true)
	menu.reset_size(); menu.position = Vector2i(get_viewport().get_screen_transform() * get_global_mouse_position()) + (get_window().position if not get_window().gui_embed_subwindows else Vector2i.ZERO); menu.popup()
