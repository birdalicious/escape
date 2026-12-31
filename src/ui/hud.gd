class_name HUD
extends Control
## Everything drawn on top of the world while playing: reticles, health, weapon, vehicle, squad, messages.

var pc: PlayerController
var notes: Array[Dictionary] = []; var subs: Array[Dictionary] = []; var hits: Array[Dictionary] = []; var show_tasks := 0.0; var _dead := {}; var _big := {}; var _marks := {}
var _stam_a := 0.0; var _hp_a := 0.0; var _hint_n := 0; var _hint_last := ""; var _ammo_t := 0.0; var _cross := 0.0; var _sq_t := 0.0

func _init() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT); mouse_filter = Control.MOUSE_FILTER_IGNORE; theme = UIKit.theme()

# ================================================================ messages
## A short line about what just happened.
func note(text: String, icon := "info", col := UIKit.PAPER, dur := 3.2) -> void:
	for n in notes: if n.text == text and n.t < n.dur - 0.4: n.t = minf(n.t, 0.3); return
	notes.append({"text": text, "icon": icon, "t": 0.0, "dur": dur, "col": col}); if notes.size() > 5: notes.pop_front()

## Radio and shouted lines.
func say(who: String, text: String, col := UIKit.INFO, dur := 4.5) -> void:
	for n in subs: if n.who == who: subs.erase(n); break
	subs.append({"who": who, "text": text, "t": 0.0, "dur": dur, "col": col}); if subs.size() > 4: subs.pop_front()

## A headline in the middle of the screen: new task, place name, heat level.
func banner(title: String, sub := "", icon := "", col := UIKit.ACCENT, dur := 4.5) -> void:
	_big = {"title": title, "sub": sub, "icon": icon, "col": col, "t": 0.0, "dur": dur}

func hurt_from(p: Vector3, amount: float) -> void:
	hits.append({"p": p, "t": 0.0, "a": clampf(amount * 2.5, 0.35, 1.0)}); if hits.size() > 6: hits.pop_front()

func died(killer: Soldier) -> void:
	_dead = {"t": 0.0, "who": killer.display_name if killer and killer != pc.s else "", "w": killer.weapon.name() if killer and killer != pc.s and killer.weapon and killer.vehicle == null else ("a " + (killer.vehicle as Vehicle).def.name if killer and killer != pc.s and killer.vehicle else ""), "d": killer.global_position.distance_to(pc.s.global_position) if killer else 0.0}

func open_pause() -> void:
	pc.open_screen(PauseMenu.new(pc))

func _process(dt: float) -> void:
	for l: Array in [notes, subs]:
		for n: Dictionary in l.duplicate(): n.t += dt; if n.t > n.dur: l.erase(n)
	for h: Dictionary in hits.duplicate(): h.t += dt; if h.t > 1.6: hits.erase(h)
	if not _dead.is_empty(): _dead.t += dt; if pc.s and not pc.s.dead: _dead = {}
	if not _big.is_empty(): _big.t += dt; if _big.t > _big.dur: _big = {}
	show_tasks = maxf(0.0, show_tasks - dt)

# ================================================================ helpers
func proj(p: Vector3) -> Vector2:
	if pc.cam.is_position_behind(p): return Vector2.INF
	return pc.cam.unproject_position(p)

func _px(rad: float) -> float:
	return tan(rad) / tan(deg_to_rad(pc.cam.fov * 0.5)) * size.y * 0.5

func _ln(a: Vector2, b: Vector2, col: Color, w := 1.6) -> void: draw_line(a, b, col, w, true)

func _panel(r: Rect2, col := UIKit.PANEL, rad := 12) -> void: draw_style_box(UIKit.box(col, rad), r)

func _draw() -> void:
	if pc == null or pc.s == null or not is_instance_valid(pc.s) or Game.world == null: return
	var s := pc.s
	if pc.gone(): _draw_notes(330.0 if pc.screen is Zeus else 0.0); _draw_subs(); return
	if s.dead: _draw_dead(); _draw_notes(); return
	if pc.black > 0.6: UIKit.text(self, Vector2(size.x * 0.5, size.y * 0.5), "Out cold", 44, UIKit.PAPER, UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER); UIKit.text(self, Vector2(size.x * 0.5, size.y * 0.5 + 36), "waking up…" if s.blood > 0.55 else "someone has to help you", 21, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER); _draw_notes(); return
	if pc.screen == null or pc.screen is PauseMenu: _draw_view(s)
	if pc.screen is MapScreen or pc.screen is InventoryScreen: _draw_notes(); _draw_subs(); return
	var v := s.vehicle as Vehicle
	_draw_compass(); _draw_squad(s); _draw_hits(); _draw_body(s)
	if v and s.hands_state != "weapon": _draw_vehicle(s, v)
	else: _draw_weapon(s)
	if v and s.hands_state == "weapon": _draw_ride(v, size.x - 34.0, size.y - 168.0)
	_draw_prompt(s); _draw_task(s); _draw_nade(s); _draw_big(); _draw_notes(); _draw_subs()
	if Game.mode and Game.mode.has_method("draw_hud"): Game.mode.draw_hud(self)
	if Game.settings.show_fps: UIKit.text(self, Vector2(12, 22), "%d fps" % Engine.get_frames_per_second(), 17, UIKit.MUTED)

# ================================================================ what is in the middle of the view
func _draw_view(s: Soldier) -> void:
	var c := size * 0.5; var v := s.vehicle as Vehicle
	match pc.view:
		"scope": _draw_scope(s, c)
		"binoc": _draw_binoc(s, c)
		"optic":
			var t := v.turret_of(s.seat_idx); _draw_optic(v, t, c); if PlayerController.indirect(v, t): _draw_arty(v, t)
		"periscope": UIKit.text(self, Vector2(c.x, size.y * 0.11), "Periscope   %s look around freely in third person" % Game.key_name("third_person"), 16, Color(UIKit.PAPER, 0.35), null, HORIZONTAL_ALIGNMENT_CENTER)
		"fp", "tp":
			if v and s.hands_state != "weapon":
				var t := v.turret_of(s.seat_idx)
				if v.kind in ["heli", "plane"] and v.driver() == s: _draw_air(s, v)
				elif t and not PlayerController.indirect(v, t): _draw_gun_mark(v, t)
				if t and PlayerController.indirect(v, t): _draw_arty(v, t)
			else: _draw_cross(s)

func _draw_cross(s: Soldier) -> void:
	var on: bool = Game.settings.crosshair and s.weapon != null and s.hands_state == "weapon" and not s.sprinting and not s.vaulting and s.reload_t < 0.0 and s.swap_t <= 0.0 and s.wall_block < 0.6 and (s.rig.ads < 0.35 or pc.view == "tp") and not pc.freelook and pc.screen == null
	_cross = move_toward(_cross, 1.0 if on else 0.0, get_process_delta_time() * 6.0); if _cross < 0.02: return
	var from := pc.cam.global_position; var d := s.aim_basis() * Vector3.FORWARD; var p := proj(from + d * 60.0) if pc.view == "fp" else proj(pc.aim_point); if p == Vector2.INF: return
	var g := 9.0 + rad_to_deg(s.sway.length()) * 9.0 + rad_to_deg(s.inertia.length()) * 1.6 + s.anim_velocity.length() * 2.2; var col := Color(UIKit.PAPER, 0.72 * _cross); var sh := Color(0, 0, 0, 0.35 * _cross)
	for q: Vector2 in [Vector2.LEFT, Vector2.RIGHT, Vector2.DOWN]: _ln(p + q * g + Vector2.ONE, p + q * (g + 9.0) + Vector2.ONE, sh, 3.0); _ln(p + q * g, p + q * (g + 9.0), col, 2.0)
	draw_circle(p, 1.7, col)

func _draw_scope(s: Soldier, c: Vector2) -> void:
	var w := s.weapon; var o := pc._scope_def(); var k := Color(0.02, 0.02, 0.02, 0.92); var r := size.y * 0.455; var red := Color(0.95, 0.16, 0.10, 0.95); var z := w.zero(); var dark := Game.world.darkness() > 0.5; if dark: k = Color(0.75, 0.10, 0.06, 0.9)
	var hold := func(rng: float) -> float: return _px(Ballistics.zero_angle(w.ammo_id(), w.velocity(), rng, 0.0) - Ballistics.zero_angle(w.ammo_id(), w.velocity(), z, 0.0))
	match o.get("reticle", "bdc"):
		"pso":
			var ch := func(p: Vector2, q: float) -> void: _ln(p, p + Vector2(-q, q * 1.35), k, 2.2); _ln(p, p + Vector2(q, q * 1.35), k, 2.2)
			ch.call(c, 9.0); for i in range(1, 4): var y: float = hold.call(z + i * 100.0); if y < r * 0.8: ch.call(c + Vector2(0, y), 7.0); UIKit.text(self, c + Vector2(16, y + 12), str(int((z + i * 100.0) / 100.0)), 15, k)
			for i in range(-10, 11): if absi(i) > 1: var x := i * _px(0.001); if absf(x) < r * 0.8: _ln(c + Vector2(x, 6), c + Vector2(x, 6 - (12.0 if i % 5 == 0 else 7.0)), k, 1.6)
			var bx := -r * 0.62; var by := r * 0.52; var last := Vector2.INF; _ln(c + Vector2(bx, by), c + Vector2(bx + 150, by), k, 1.6)                      # stadia: put a standing blob under the curve
			for i in range(4, 11):
				var q := c + Vector2(bx + (10 - i) * 22.0 + 8.0, by - _px(1.62 / (i * 100.0))); if last != Vector2.INF: _ln(last, q, k, 1.6)
				if i % 2 == 0: UIKit.text(self, q + Vector2(-4, -8), str(i), 14, k)
				last = q
		"mil":
			_ln(c + Vector2(-r, 0), c + Vector2(-_px(0.012), 0), k, 5.0); _ln(c + Vector2(_px(0.012), 0), c + Vector2(r, 0), k, 5.0); _ln(c + Vector2(0, _px(0.014)), c + Vector2(0, r), k, 5.0); _ln(c + Vector2(-r, 0), c + Vector2(-3, 0), k, 1.2); _ln(c + Vector2(3, 0), c + Vector2(r, 0), k, 1.2); _ln(c + Vector2(0, 3), c + Vector2(0, r), k, 1.2); _ln(c + Vector2(0, -r), c + Vector2(0, -3), k, 1.2); draw_circle(c, 1.4, red)
			for i in range(1, 14): var x := _px(i * 0.001); var l := 9.0 if i % 5 == 0 else 5.0; if x < r * 0.9: _ln(c + Vector2(x, -l), c + Vector2(x, l), k, 1.4); _ln(c + Vector2(-x, -l), c + Vector2(-x, l), k, 1.4); _ln(c + Vector2(-l, x), c + Vector2(l, x), k, 1.4); if i % 2 == 0 and x > 14.0: UIKit.text(self, c + Vector2(l + 5, x + 5), str(i), 13, k)
		"clu":
			var a := UIKit.GOOD; for q: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]: _ln(c + q * 60.0, c + q * Vector2(36, 60), a, 2.0); _ln(c + q * 60.0, c + q * Vector2(60, 36), a, 2.0)
			_draw_lock(s.lock_target, s.lock_t, 1.4, c)
		_:
			_ln(c + Vector2(-r, 0), c + Vector2(-34, 0), k, 2.4); _ln(c + Vector2(34, 0), c + Vector2(r, 0), k, 2.4); _ln(c + Vector2(0, 34), c + Vector2(0, r), k, 1.6); draw_arc(c, 24.0, PI * 0.12, PI * 0.88, 20, red, 2.4, true); draw_arc(c, 24.0, PI * 1.12, PI * 1.88, 20, red, 2.4, true); draw_circle(c, 2.6, red)
			for i in range(1, 6): var rg := z + i * 100.0; var y: float = hold.call(rg); if y > 14.0 and y < r * 0.86: var hw := maxf(5.0, _px(0.24 / rg)); _ln(c + Vector2(-hw, y), c + Vector2(hw, y), k, 2.0); UIKit.text(self, c + Vector2(hw + 8, y + 5), str(int(rg / 100.0)), 15, k)
	if s.hold_breath or s.breath < 0.98: var bw := 150.0; UIKit.bar(self, Rect2(c.x - bw * 0.5, c.y + r * 0.80, bw, 6.0), s.breath, UIKit.INFO if s.breath > 0.25 else UIKit.BAD)
	UIKit.text(self, Vector2(c.x + r * 0.62, c.y + r * 0.72), "%d m" % int(z), 17, Color(UIKit.PAPER, 0.7)); if o.has("zoom_min"): UIKit.text(self, Vector2(c.x + r * 0.62, c.y + r * 0.72 + 22.0), "%.0fx" % (pc.scope_z if pc.scope_z > 0.0 else o.zoom), 17, Color(UIKit.PAPER, 0.7))

func _draw_binoc(s: Soldier, c: Vector2) -> void:
	var k := Color(0.02, 0.02, 0.02, 0.85); for i in range(-6, 7): var x := i * _px(0.005); _ln(c + Vector2(x, 0), c + Vector2(x, -(14.0 if i % 2 == 0 else 8.0)), k, 1.8); if i % 2 == 0 and i != 0: UIKit.text(self, c + Vector2(x, 20), str(absi(i) * 5), 14, k, null, HORIZONTAL_ALIGNMENT_CENTER)
	_ln(c + Vector2(-_px(0.03), 0), c + Vector2(_px(0.03), 0), k, 1.4); var b := C.bearing(Vector3.ZERO, -pc.cam.global_basis.z); UIKit.text(self, c + Vector2(0, size.y * 0.33), "%03d°" % int(b), 24, UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER)
	if s.inv.has("item_rangefinder"): UIKit.text(self, c + Vector2(0, size.y * 0.33 + 30), "%d m" % int(pc.aim_dist) if pc.aim_dist > 0.0 else "- - - -", 24, UIKit.ACCENT, null, HORIZONTAL_ALIGNMENT_CENTER)

func _draw_optic(v: Vehicle, t: Turret, c: Vector2) -> void:
	var k := UIKit.GOOD if t.def.optic.has("rf") or t.def.optic.has("arty") else Color(0.04, 0.05, 0.03, 0.95); if Game.world.darkness() > 0.5: k = UIKit.GOOD
	var m := t.mount(); _ln(c + Vector2(-90, 0), c + Vector2(-14, 0), k, 2.0); _ln(c + Vector2(14, 0), c + Vector2(90, 0), k, 2.0); _ln(c + Vector2(0, 14), c + Vector2(0, 74), k, 2.0); draw_circle(c, 2.0, k)
	for i: int in [-4, -2, 2, 4]: var x := _px(i * 0.004); if absf(x) < 88.0: _ln(c + Vector2(x, -7), c + Vector2(x, 7), k, 1.6)
	if m and not t.def.optic.get("rf", false) and not m.ammo().has("guide") and t.lay.is_empty():
		for i in range(1, 7): var rg := t.range_m + i * (200.0 if t.range_m < 900.0 else 400.0); var y := _px(Ballistics.zero_angle(m.ammo_id(), m.velocity(), rg, 0.0) - Ballistics.zero_angle(m.ammo_id(), m.velocity(), t.range_m, 0.0)); if y > 16.0 and y < size.y * 0.36: _ln(c + Vector2(-9, y), c + Vector2(9, y), k, 1.8); UIKit.text(self, c + Vector2(15, y + 5), str(int(rg / 100.0)), 14, k)
	_draw_gun_mark(v, t); var by := size.y * 0.80
	if PlayerController.indirect(v, t): return
	UIKit.text(self, Vector2(c.x, by), "%d m%s" % [int(t.range_m), "" if t.def.optic.get("rf", false) else "  zero"], 22, k if k == UIKit.GOOD else UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER)
	var hd := angle_difference(C.yaw_of(-v.global_basis.z), C.yaw_of(t.sight_dir())); var hc := Vector2(c.x - size.y * 0.52, by - 6.0); draw_arc(hc, 26, 0, TAU, 30, Color(UIKit.PAPER, 0.45), 1.5, true); draw_rect(Rect2(hc - Vector2(7, 12), Vector2(14, 24)), Color(UIKit.PAPER, 0.35)); _ln(hc, hc + Vector2(-sin(hd), -cos(hd)) * 25.0, UIKit.ACCENT, 3.0)

## The gun layer's panel: bearing, elevation and where the round would land at this very moment.
var _fall := [Vector3.INF, 0.0]; var _fall_t := 0.0
func _draw_arty(v: Vehicle, t: Turret) -> void:
	var m := t.mount(); if m == null: return
	if Game.time > _fall_t: _fall_t = Game.time + 0.12; _fall = t.fall(0.1, 110.0)
	var d := t.sight_dir(); var c := size.x * 0.5; var y := size.y * 0.80; var w := 620.0; draw_style_box(UIKit.box(Color(UIKit.PANEL, 0.62), 12, 0, UIKit.LINE, 0), Rect2(c - w * 0.5, y - 34.0, w, 84.0)); var land: Vector3 = _fall[0]; var dist := C.flat(land - v.global_position).length() if land != Vector3.INF else 0.0
	var cells := [["Bearing", "%03d°" % int(C.bearing(Vector3.ZERO, d))], ["Elevation", "%.1f°" % rad_to_deg(asin(clampf(d.y, -1, 1)))], ["Lands at", "%d m" % int(dist) if land != Vector3.INF else "- - -"], ["Flight", "%d s" % int(_fall[1])], ["Charge", str((m.charge if m.charge >= 0 else m.def.get("charges", [1.0]).size() - 1) + 1)]]
	for i in cells.size(): var x := c - w * 0.5 + w * (i + 0.5) / cells.size(); UIKit.text(self, Vector2(x, y - 14.0), cells[i][0], 15, Color(UIKit.PAPER, 0.6), null, HORIZONTAL_ALIGNMENT_CENTER); UIKit.text(self, Vector2(x, y + 12.0), cells[i][1], 24, UIKit.ACCENT if t.laid() else UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER)
	var tx := "%s opens the map: click a target. By hand: %s %s %s %s, wheel changes the charge" % [Game.key_name("map"), Game.key_name("move_forward"), Game.key_name("move_left"), Game.key_name("move_back"), Game.key_name("move_right")]
	if not t.lay.is_empty(): tx = "Laid on %s" % C.grid_ref(t.lay.point, Game.world.data.size) if t.laid() else "Turning onto %s…" % C.grid_ref(t.lay.point, Game.world.data.size)
	UIKit.text(self, Vector2(c, y + 38.0), tx, 17, UIKit.ACCENT if t.laid() else Color(UIKit.PAPER, 0.85), null, HORIZONTAL_ALIGNMENT_CENTER)

## Where the gun points right now (it needs time to follow the eye) plus lock boxes and lead.
func _draw_gun_mark(_v: Vehicle, t: Turret) -> void:
	var m := t.mount(); var p := proj(t.sight_pos() + t.sight_dir() * 900.0); var col := Color(UIKit.ACCENT, 0.9) if m and m.reload_t <= 0.0 and m.ready() > 0 else Color(UIKit.BAD, 0.8)
	if p != Vector2.INF: draw_arc(p, 13.0, 0, TAU, 28, Color(0, 0, 0, 0.35), 3.6, true); draw_arc(p, 13.0, 0, TAU, 28, col, 2.0, true); if pc.view != "optic": draw_circle(p, 1.8, col)
	if m == null: return
	if m.reload_t > 0.0 and p != Vector2.INF: draw_arc(p, 20.0, -PI * 0.5, -PI * 0.5 + TAU * (1.0 - clampf(m.reload_t / maxf(0.1, float(m.def.get("reload", 1.0))), 0, 1)), 32, UIKit.PAPER, 3.0, true)
	if m.def.has("lock"): _draw_lock(t.lock_target, t.lock_t, float(m.def.lock_time), size * 0.5)
	if is_instance_valid(t.lased) and t.lased is Vehicle and Game.time - t.lased_t < 0.5: UIKit.text(self, size * 0.5 + Vector2(0, -34), "%s" % (t.lased as Vehicle).def.name if Game.settings.difficulty == 0 else "target", 16, UIKit.GOOD, null, HORIZONTAL_ALIGNMENT_CENTER)

func _draw_lock(tgt: Variant, lt: float, need: float, _c: Vector2) -> void:
	if not is_instance_valid(tgt): return
	var p := proj((tgt as Node3D).global_position + Vector3(0, 1.0, 0)); if p == Vector2.INF: return
	var done := lt >= need; var r := lerpf(64.0, 26.0, clampf(lt / maxf(need, 0.1), 0.0, 1.0)); var col := UIKit.BAD if done else UIKit.ACCENT
	for q: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]: _ln(p + q * r, p + q * Vector2(r * 0.5, r), col, 2.6); _ln(p + q * r, p + q * Vector2(r, r * 0.5), col, 2.6)
	UIKit.text(self, p + Vector2(0, r + 22), "LOCKED" if done else "locking…", 17, col, null, HORIZONTAL_ALIGNMENT_CENTER)

# ---------------------------------------------------------------- flying
func _draw_air(s: Soldier, v: Vehicle) -> void:
	var out := 1.0 - smoothstep(0.05, 0.5, v.comp.inst)                # shot-up instruments flicker, then they stay dark
	if out > 0.98 or out > 0.0 and sin(Game.time * 11.0) + sin(Game.time * 27.0) * 0.6 > 1.1 - out * 1.7: return
	var d: DriveAir = v.drive; var cp := pc.cam.global_position; var g := Color(0.62, 0.95, 0.55, 0.85); var c := size * 0.5; var fwd := -v.global_basis.z; var bs := proj(cp + fwd * 1000.0) if pc.view == "fp" else proj(v.global_position + fwd * 600.0)
	if pc.view == "fp":
		var yaw := C.yaw_of(fwd)
		for i in range(-6, 7):
			var a := i * 10.0; if absf(a - rad_to_deg(asin(clampf(fwd.y, -1, 1)))) > 24.0: continue
			var w := 0.085 if i != 0 else 0.20; var gap := 0.035; var p0 := proj(cp + C.dir_from(yaw + w, deg_to_rad(a)) * 1000.0); var p1 := proj(cp + C.dir_from(yaw + gap, deg_to_rad(a)) * 1000.0); var p2 := proj(cp + C.dir_from(yaw - gap, deg_to_rad(a)) * 1000.0); var p3 := proj(cp + C.dir_from(yaw - w, deg_to_rad(a)) * 1000.0); if p0 == Vector2.INF or p3 == Vector2.INF or p1 == Vector2.INF or p2 == Vector2.INF: continue
			_ln(p0, p1, Color(g, 0.55), 1.7); _ln(p2, p3, Color(g, 0.55), 1.7); if i != 0: UIKit.text(self, p3 + Vector2(6, 5), str(int(a)), 14, Color(g, 0.6))
	if bs != Vector2.INF: _ln(bs + Vector2(-12, 0), bs + Vector2(12, 0), g, 2.0); _ln(bs + Vector2(0, -12), bs + Vector2(0, 12), g, 2.0)
	if d.speed > 6.0: var vv := proj(cp + v.linear_velocity.normalized() * 1000.0); if vv != Vector2.INF and pc.view == "fp": draw_arc(vv, 8.0, 0, TAU, 20, Color(g, 0.8), 1.8, true); _ln(vv + Vector2(-18, 0), vv + Vector2(-8, 0), Color(g, 0.8)); _ln(vv + Vector2(8, 0), vv + Vector2(18, 0), Color(g, 0.8)); _ln(vv + Vector2(0, -14), vv + Vector2(0, -8), Color(g, 0.8))
	var t := v.pilot_gun
	if t and t.mount():
		var m := t.mount()
		if m.def.has("lock"): _draw_lock(t.lock_target, t.lock_t, float(m.def.lock_time), c)
		else: var ip := t.impact_point() if not d.landed else Vector3.INF; var q := proj(ip) if ip != Vector3.INF else Vector2.INF; if q != Vector2.INF: draw_arc(q, 20.0, 0, TAU, 32, g, 2.0, true); draw_circle(q, 2.4, g); if bs != Vector2.INF and m.def.get("bomb", false): _ln(bs, q, Color(g, 0.35), 1.4)
	# stick position
	var o := Vector2(c.x, size.y * 0.80); if pc.stick.length() > 0.04 or not d.landed: draw_arc(o, 34, 0, TAU, 36, Color(g, 0.28), 1.4, true); draw_circle(o + Vector2(d.stick.x, -d.stick.y if v.kind == "heli" else d.stick.y) * Vector2(34, 34), 4.5, g)
	UIKit.text(self, Vector2(c.x - 300, c.y - 4), "%d" % int(d.speed * 3.6), 34, g, null, HORIZONTAL_ALIGNMENT_RIGHT); UIKit.text(self, Vector2(c.x - 300, c.y + 18), "km/h", 16, Color(g, 0.7), null, HORIZONTAL_ALIGNMENT_RIGHT); var alt := v.altitude(); UIKit.text(self, Vector2(c.x + 300, c.y - 4), "%d" % int(maxf(alt, 0.0)), 34, g if alt > 12.0 or d.landed or absf(v.linear_velocity.y) < 4.0 else UIKit.BAD); UIKit.text(self, Vector2(c.x + 300, c.y + 18), "m   %+.0f m/s" % v.linear_velocity.y, 16, Color(g, 0.7))
	var bx := c.x - 385.0; var th := d.throttle if v.kind == "plane" else clampf(d.coll / d.c_max, 0.0, 1.0); draw_rect(Rect2(bx, c.y - 70, 8, 110), Color(0, 0, 0, 0.35)); draw_rect(Rect2(bx, c.y + 40 - 110 * th, 8, 110 * th), Color(g, 0.8)); UIKit.text(self, Vector2(bx + 4, c.y + 60), "THR" if v.kind == "plane" else "COL", 14, Color(g, 0.7), null, HORIZONTAL_ALIGNMENT_CENTER)
	if v.kind == "heli":                                              # where the collective carries the machine, and how fast the rotor turns
		var ny := c.y + 40.0 - 110.0 / d.c_max; _ln(Vector2(bx - 5, ny), Vector2(bx + 13, ny), Color(g, 0.9), 1.8); var rc := g if d.spool > 0.92 and d.spool < 1.09 else (UIKit.ACCENT if d.spool > 0.84 else UIKit.BAD); var rh := 110.0 * clampf((d.spool - 0.5) / 0.65, 0.0, 1.0); var rx := bx - 34.0
		draw_rect(Rect2(rx, c.y - 70, 8, 110), Color(0, 0, 0, 0.35)); draw_rect(Rect2(rx, c.y + 40 - rh, 8, rh), Color(rc, 0.8)); var ry := c.y + 40.0 - 110.0 * 0.5 / 0.65; _ln(Vector2(rx - 5, ry), Vector2(rx + 13, ry), Color(g, 0.9), 1.8); UIKit.text(self, Vector2(rx + 4, c.y + 60), "RPM", 14, Color(rc, 0.8), null, HORIZONTAL_ALIGNMENT_CENTER)
	var w: Array[String] = []
	if v.kind == "heli" and d.hover: w.append("AUTO-HOVER")
	if v.kind == "plane": if d.gear_down: w.append("GEAR"); if d.flaps > 0.1: w.append("FLAPS %d" % int(d.flaps * 2)); if d.brake > 0.5: w.append("BRAKE")
	if d.spool < 0.97 and v.engine_on: w.append("SPOOLING %d%%" % int(d.spool * 100)); if not v.engine_on: w.append("ENGINE OFF" + (" (%s)" % Game.key_name("v_engine") if d.landed and v.can_run() else ""))
	for i in w.size(): UIKit.text(self, Vector2(c.x, size.y * 0.80 + 64 + i * 20), w[i], 16, Color(g, 0.85), null, HORIZONTAL_ALIGNMENT_CENTER)

# ================================================================ edges of the screen
func _draw_compass() -> void:
	var c := Vector2(size.x * 0.5, 30.0); var f := -pc.cam.global_basis.z; var b := C.bearing(Vector3.ZERO, f); var hw := 270.0; var pd := hw / 58.0
	for i in range(int(b / 5.0) - 12, int(b / 5.0) + 13):
		var deg := i * 5.0; var x := (deg - b) * pd; var a := clampf(1.25 - absf(x) / hw * 1.2, 0.0, 1.0); if a <= 0.0: continue
		var n := posmod(i * 5, 360); var major := n % 45 == 0
		if major: UIKit.text(self, c + Vector2(x, 9), ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][n / 45], 24 if n % 90 == 0 else 18, Color(UIKit.ACCENT if n == 0 else UIKit.PAPER, a), UIKit.head2(), HORIZONTAL_ALIGNMENT_CENTER)
		elif n % 15 == 0: UIKit.text(self, c + Vector2(x, 6), str(n), 14, Color(UIKit.PAPER, a * 0.6), null, HORIZONTAL_ALIGNMENT_CENTER)
		else: _ln(c + Vector2(x, -5), c + Vector2(x, 3), Color(UIKit.PAPER, a * 0.35), 1.4)
	draw_colored_polygon(PackedVector2Array([c + Vector2(-6, 17), c + Vector2(6, 17), c + Vector2(0, 11)]), UIKit.ACCENT)
	var marks: Array = []; if Game.mode and Game.mode.has_method("hud_markers"): marks = Game.mode.hud_markers()
	for m: Dictionary in marks: m.d = wrapf(C.bearing(pc.cam.global_position, m.pos) - b, -180.0, 180.0)
	marks.sort_custom(func(p: Dictionary, q: Dictionary) -> bool: return absf(p.d) < absf(q.d)); var line := 0 # the one you look at keeps the first line, others in front of you go below it
	for m: Dictionary in marks:
		var d: float = m.d; var x := clampf(d * pd, -hw, hw); var a := 1.0 if absf(d) < 58.0 else 0.4; UIKit.draw_icon(self, m.get("icon", "target"), c + Vector2(x, 36), 24, Color(m.get("col", UIKit.ACCENT), a)); if absf(d) >= 9.0: continue
		var dist := pc.s.global_position.distance_to(m.pos); UIKit.text(self, c + Vector2(x, 64 + line * 21), "%s  %s" % [m.get("label", ""), "%d m" % int(dist) if dist < 1000.0 else "%.1f km" % (dist / 1000.0)], 17, UIKit.PAPER if line == 0 else UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER); line += 1

## A little blob whose parts redden with damage; drops where it leaks. At night it turns dark while you stand in the shadow.
var _seen_t := 0.0; var _dark := 0.0; var _lit := 0.0; var _shade := 0.0
func _draw_body(s: Soldier) -> void:
	var o := Vector2(70.0, size.y - 92.0); var bad := s.blood < 0.97 or s.pain > 0.05; for p in s.parts: if p > 0.02: bad = true
	_seen_t -= get_process_delta_time(); if _seen_t <= 0.0: _seen_t = 0.2; _dark = Game.world.darkness(); _lit = Game.world.lit(s.center()) if _dark > 0.3 and s.vehicle == null else 0.0
	_shade = move_toward(_shade, _dark * (1.0 - clampf(_lit / 0.5, 0.0, 1.0)) if s.vehicle == null else 0.0, get_process_delta_time() * 3.0); if _dark > 0.3 and _lit > 0.12: UIKit.draw_icon(self, "bulb", Vector2(o.x + 42.0, o.y - 44.0), 22, Color(UIKit.ACCENT, clampf(_lit * 2.0, 0.35, 1.0)))
	_hp_a = move_toward(_hp_a, 1.0 if bad else 0.55, get_process_delta_time() * 2.0); var out := Color(0, 0, 0, 0.55 * _hp_a); var col := func(i: int) -> Color:
		var d: float = s.parts[i]; var k := Color(0.86, 0.84, 0.74).lerp(UIKit.ACCENT, clampf(d * 2.0, 0, 1)).lerp(UIKit.BAD, clampf(d * 2.0 - 0.9, 0, 1)); k = k.lerp(Color(0.16, 0.22, 0.36), _shade * 0.72); return Color(k, _hp_a)
	var pr := s.stance == Soldier.Stance.PRONE; var cr := s.stance == Soldier.Stance.CROUCH; var k := 1.0; var sq := 0.82 if cr else 1.0
	if pr: draw_set_transform(o + Vector2(8, 22), PI * 0.5, Vector2.ONE * k)
	else: draw_set_transform(o + Vector2(0, 14.0 if cr else 0.0), 0.0, Vector2(k * (1.06 if cr else 1.0), k * sq))
	var limb := func(a: Vector2, b: Vector2, i: int) -> void: draw_line(a, b, out, 17.0, true); draw_circle(b, 8.5, out); draw_line(a, b, col.call(i), 12.0, true); draw_circle(b, 6.0, col.call(i))
	limb.call(Vector2(-13, 30), Vector2(-14, 52), 4); limb.call(Vector2(13, 30), Vector2(14, 52), 5); limb.call(Vector2(-24, 0), Vector2(-38, 18), 2); limb.call(Vector2(24, 0), Vector2(38, 18), 3)
	draw_style_box(UIKit.box(out, 30), Rect2(-31, -57, 62, 100)); var bt := UIKit.box(col.call(1), 27); bt.corner_radius_top_left = 0; bt.corner_radius_top_right = 0; draw_style_box(bt, Rect2(-28, -8, 56, 48)); var hd := UIKit.box(col.call(0), 27); hd.corner_radius_bottom_left = 0; hd.corner_radius_bottom_right = 0; draw_style_box(hd, Rect2(-28, -54, 56, 46))
	var blink := 0.15 if fmod(Game.time, 4.3) < 0.12 or s.pain > 0.7 else 1.0
	for x: float in [-11.0, 11.0]: draw_set_transform_matrix(get_draw_xform(o, pr, cr, sq) * Transform2D(0.0, Vector2(1, blink), 0.0, Vector2(x, -31))); draw_circle(Vector2.ZERO, 9.5, Color(1, 1, 1, _hp_a)); draw_circle(Vector2(1.5, 1), 4.2, Color(0.08, 0.08, 0.08, _hp_a))
	draw_set_transform_matrix(get_draw_xform(o, pr, cr, sq)); var at: Array[Vector2] = [Vector2(20, -44), Vector2(0, 14), Vector2(-38, 8), Vector2(38, 8), Vector2(-14, 44), Vector2(14, 44)]
	for i in 6:
		if s.tourniquet[i] == 1: draw_line(at[i] + Vector2(-9, -6), at[i] + Vector2(9, -6), UIKit.INFO, 4.0)
		if s.bleeding[i] > 0.0: var y := fmod(Game.time * 1.3 + i * 0.37, 1.0); draw_circle(at[i] + Vector2(0, y * 16.0), 4.5 * (1.0 - y * 0.6), Color(UIKit.BAD, 1.0 - y))
	draw_set_transform(Vector2.ZERO); var x := o.x + 58.0; var y := size.y - 48.0
	if s.blood < 0.97: UIKit.draw_icon(self, "bloodbag", Vector2(x + 9, y - 25), 20, UIKit.BAD if s.blood < 0.6 else UIKit.PAPER); UIKit.bar(self, Rect2(x + 24, y - 29, 130, 8), s.blood, UIKit.BAD)
	_stam_a = move_toward(_stam_a, 1.0 if s.stamina < 0.97 or s.load_mass > 32.0 else 0.0, get_process_delta_time() * 2.0)
	if _stam_a > 0.01: UIKit.draw_icon(self, "breath", Vector2(x + 9, y + 1), 20, Color(UIKit.PAPER, _stam_a)); UIKit.bar(self, Rect2(x + 24, y - 3, 130, 8), s.stamina, Color(UIKit.GOOD if s.stamina > 0.3 else UIKit.ACCENT, _stam_a), Color(0, 0, 0, 0.45 * _stam_a)); if s.load_mass > 32.0: UIKit.draw_icon(self, "weight", Vector2(x + 172, y + 1), 20, Color(UIKit.ACCENT if s.load_mass < 45.0 else UIKit.BAD, _stam_a))
	var w := s.health_word(); if bad: UIKit.text(self, Vector2(x + 2, y + 26), w, 17, UIKit.BAD if s.bleed_rate() > 0.0 else UIKit.MUTED)

func get_draw_xform(o: Vector2, pr: bool, cr: bool, sq: float) -> Transform2D:
	return Transform2D(PI * 0.5, Vector2.ONE, 0.0, o + Vector2(8, 22)) if pr else Transform2D(0.0, Vector2(1.06 if cr else 1.0, sq), 0.0, o + Vector2(0, 14.0 if cr else 0.0))

func _draw_weapon(s: Soldier) -> void:
	var r := size.x - 34.0; var b := size.y - 36.0; var w := s.weapon
	if w:
		var low := w.mag_size() > 4 and w.rounds <= w.mag_size() * 0.25; var n := s.inv.mag_count(w); var t := str(w.rounds); var disp: bool = w.def.get("disposable", false)
		if not disp or n > 0: UIKit.text(self, Vector2(r - 64, b - 4), t, 58, UIKit.BAD if w.rounds == 0 else (UIKit.ACCENT if low else UIKit.PAPER), UIKit.head(), HORIZONTAL_ALIGNMENT_RIGHT); UIKit.draw_icon(self, "ammo", Vector2(r - 42, b - 30), 22, Color(UIKit.PAPER, 0.75)); UIKit.text(self, Vector2(r, b - 4), str(n), 30, UIKit.PAPER if n > 1 else UIKit.BAD, UIKit.head2(), HORIZONTAL_ALIGNMENT_RIGHT)
		var md := w.mode(); UIKit.text(self, Vector2(r, b - 92), w.name(), 23, UIKit.PAPER, UIKit.bold(), HORIZONTAL_ALIGNMENT_RIGHT)
		var ln := {"auto": "Auto", "semi": "Single", "burst": "Burst", "ugl": "40 mm", "bolt": "Bolt", "pump": "Pump", "single": "Single"}.get(md, String(md).capitalize()) as String; if md == "ugl": ln += " loaded" if w.ugl_loaded else " empty"
		UIKit.text(self, Vector2(r, b - 68), "%s   %s   %d m" % [DB.item_name(w.mag_id).split(" (")[0] if w.mag_id != "" and not disp else "", ln, int(w.zero())], 17, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_RIGHT)
		if s.reload_t >= 0.0: UIKit.bar(self, Rect2(r - 180, b + 6, 180, 6), s.reload_t / maxf(0.1, s.reload_dur), UIKit.ACCENT)
		if w.def.has("lock") and pc.view != "scope": _draw_lock(s.lock_target, s.lock_t, 1.4, size * 0.5)
		var x := r - 210.0; for e: Array in [["gun", s.braced], ["bulb", s.light_on], ["nvg", s.nvg_on]]: if e[1]: UIKit.draw_icon(self, e[0], Vector2(x, b - 22), 24, UIKit.ACCENT); x -= 32.0
	if s.nade_id != "" and s.inv.count(s.nade_id) > 0: var gy := b - 128.0; UIKit.draw_icon(self, "smoke" if s.nade_id == "grenade_smoke" else "grenade", Vector2(r - 12, gy - 7), 24, Color(UIKit.PAPER, 0.85)); UIKit.text(self, Vector2(r - 30, gy), "%s  %d" % [DB.item_name(s.nade_id), s.inv.count(s.nade_id)], 17, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_RIGHT)

func _draw_vehicle(s: Soldier, v: Vehicle) -> void:
	var r := size.x - 34.0; var b := size.y - 36.0; var t := v.turret_of(s.seat_idx); if t == null and v.driver() == s: t = v.pilot_gun
	if t and t.mount():
		var m := t.mount(); var single: bool = m.def.get("single", false); var rl := m.reload_t > 0.0; UIKit.text(self, Vector2(r, b - 4), str(m.total_feed(m.feed)) if not single else ("%d" % m.total_feed(m.feed)), 52, UIKit.BAD if m.total_feed(m.feed) == 0 else (UIKit.MUTED if rl else UIKit.PAPER), UIKit.head(), HORIZONTAL_ALIGNMENT_RIGHT)
		UIKit.text(self, Vector2(r, b - 86), m.def.name, 23, UIKit.PAPER, UIKit.bold(), HORIZONTAL_ALIGNMENT_RIGHT); UIKit.text(self, Vector2(r, b - 62), m.feed_name() + ("   reloading" if rl else ""), 17, UIKit.ACCENT if rl else UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_RIGHT); if rl: UIKit.bar(self, Rect2(r - 180, b + 6, 180, 6), 1.0 - m.reload_t / maxf(0.1, float(m.def.get("reload", 1.0))), UIKit.ACCENT)
		if t.mounts.size() > 1: var y := b - 118.0; for i in t.mounts.size(): var q := t.mounts[t.mounts.size() - 1 - i]; if q != m: UIKit.text(self, Vector2(r, y), "%s  %d" % [q.def.name, q.total()], 16, Color(UIKit.PAPER, 0.42), null, HORIZONTAL_ALIGNMENT_RIGHT); y -= 21.0
		if t.gun_health <= 0.05 or t.health <= 0.05: UIKit.text(self, Vector2(r, b - 160), "GUN KNOCKED OUT" if t.gun_health <= 0.05 else "TURRET JAMMED", 19, UIKit.BAD, UIKit.bold(), HORIZONTAL_ALIGNMENT_RIGHT)
	_draw_ride(v, 300.0, b - 4.0, true)

func _draw_ride(v: Vehicle, x: float, y: float, left := false) -> void:
	if v.kind == "static": return
	var al := HORIZONTAL_ALIGNMENT_LEFT if left else HORIZONTAL_ALIGNMENT_RIGHT; var sp := v.linear_velocity.length() * 3.6
	if v.drive is DriveGround: UIKit.text(self, Vector2(x, y), "%d" % int(absf(sp)), 46, UIKit.PAPER, UIKit.head(), al); var tw := UIKit.width("%d" % int(absf(sp)), 46, UIKit.head()); UIKit.text(self, Vector2(x + (tw + 8 if left else 0.0), y + (0.0 if left else 20.0)), "km/h", 17, UIKit.MUTED, null, al)
	UIKit.text(self, Vector2(x, y - 56), v.def.name + ("" if v.engine_on else "   engine off"), 20, UIKit.PAPER, UIKit.bold(), al)
	var ic := x + 12.0 if left else x - 12.0; var st := 30.0 if left else -30.0; var yy := y - 92.0; var hc := UIKit.GOOD if v.hull > 0.7 else (UIKit.ACCENT if v.hull > 0.35 else UIKit.BAD); UIKit.draw_icon(self, "tank" if v.def.threat in ["mbt", "ifv"] else ("heli" if v.kind == "heli" else ("plane" if v.kind == "plane" else "car")), Vector2(ic, yy), 26, hc); ic += st
	ic += -10.0 if left else 10.0
	for c: Array in lamps(v):
		var h: float = c[1]; var lw := UIKit.width(c[0], 14, UIKit.bold()) + 12.0; var q := Rect2(ic if left else ic - lw, yy - 10.0, lw, 20.0); var col := UIKit.ACCENT if h > 0.3 else UIKit.BAD; var ok := h > 0.85; var full := not ok and h <= 0.3 and fmod(Game.time, 0.8) < 0.55
		draw_style_box(UIKit.box(Color(0, 0, 0, 0.32) if ok else Color(col, 0.95 if full else 0.22), 4), q); UIKit.text(self, Vector2(q.position.x + 6.0, q.position.y + 15.0), c[0], 14, Color(UIKit.PAPER, 0.5) if ok else (Color(0.12, 0.08, 0.05) if full else col), UIKit.bold()); ic += lw + 4.0 if left else -lw - 4.0
	ic += 14.0 if left else -14.0
	if v.flares > 0 or v.smokes > 0: UIKit.draw_icon(self, "flares" if v.flares > 0 else "smoke", Vector2(ic, yy), 23, Color(UIKit.PAPER, 0.7)); UIKit.text(self, Vector2(ic + 14, yy + 6), str(v.flares / 4 if v.flares > 0 else v.smokes), 16, UIKit.MUTED)

## Warning lights in the words Arma uses: pale is fine, orange is damaged, red is gone.
static func lamps(v: Vehicle) -> Array:
	var o := [["HULL", v.hull], ["ENG", v.comp.engine if v.comp.engine > 0.05 else 0.0], ["FUEL", minf(v.comp.fuel, 1.0 if v.fuel > 0.2 else (0.5 if v.fuel > 0.02 else 0.0))]]
	if v.kind == "heli": o.append_array([["MROT", v.comp.rotor], ["ATRQ", v.comp.tail], ["INST", v.comp.inst]])
	elif v.kind == "plane": o.append_array([["WING", v.comp.rotor], ["TAIL", v.comp.tail], ["INST", v.comp.inst]])
	elif v.drive.tracked: o.append_array([["LTRK", v.comp.track_l], ["RTRK", v.comp.track_r]])
	else: o.append(["WHEELS", v.drive.wheel_hp()])
	if not v.turrets.is_empty() and v.drive is DriveGround: o.append_array([["TRRT", v.turrets[0].health], ["GUN", v.turrets[0].gun_health]])
	if v.burning > 0.0: o.push_front(["FIRE", 0.0])
	if v.drive is DriveAir and Game.time - v.radar_lock_t < 0.6: o.push_front(["MISSILE", 0.0])
	return o

func _draw_prompt(s: Soldier) -> void:
	if s.vehicle == null and s.chute == null and not s.on_ground and s.fall_v < -9.0 and s.global_position.y - Game.world.height_at(s.global_position.x, s.global_position.z) > 14.0: _key_hint(Game.key_name("jump"), "Parachute", true); return
	if pc.wheel.is_open and pc.wheel.visible or not s.task.is_empty(): return
	var hint := ""
	if pc.drag: hint = "Let go"
	elif pc.prompt != "": hint = pc.prompt
	if hint == "": return
	_key_hint(Game.key_name("wheel"), hint, pc.prompt_ok)
	if pc.target and _hint_n < 14: UIKit.text(self, Vector2(size.x * 0.5, size.y * 0.615 + 36), "%s    hold for more" % Interact.name_of(pc.target, s), 16, Color(UIKit.PAPER, 0.6), null, HORIZONTAL_ALIGNMENT_CENTER)
	elif pc.target: UIKit.text(self, Vector2(size.x * 0.5, size.y * 0.615 + 36), Interact.name_of(pc.target, s), 16, Color(UIKit.PAPER, 0.6), null, HORIZONTAL_ALIGNMENT_CENTER)

func _key_hint(kn: String, hint: String, ok: bool) -> void:
	var c := Vector2(size.x * 0.5, size.y * 0.615); var kw := UIKit.width(kn, 18) + 18.0; var tw := UIKit.width(hint, 22); var x := c.x - (kw + 10 + tw) * 0.5; if hint != _hint_last: _hint_last = hint; _hint_n += 1
	_panel(Rect2(x - 12, c.y - 25, kw + tw + 34, 38), Color(0.05, 0.06, 0.04, 0.55), 10); draw_style_box(UIKit.box(UIKit.PAPER if ok else UIKit.MUTED, 6), Rect2(x, c.y - 18, kw, 25)); draw_string(UIKit.bold(), Vector2(x + 9, c.y + 1), kn, HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color(0.1, 0.11, 0.07)); UIKit.text(self, Vector2(x + kw + 10, c.y + 2), hint, 22, UIKit.PAPER if ok else UIKit.MUTED)

func _draw_task(s: Soldier) -> void:
	if s.task.is_empty() or s.task.dur < 0.35: return
	var c := Vector2(size.x * 0.5, size.y * 0.70); var k := clampf(float(s.task.t) / float(s.task.dur), 0.0, 1.0); _panel(Rect2(c.x - 160, c.y - 32, 320, 52), Color(0.05, 0.06, 0.04, 0.6)); UIKit.text(self, c + Vector2(0, -8), s.task.label, 20, UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER); UIKit.bar(self, Rect2(c.x - 140, c.y + 2, 280, 8), k, UIKit.ACCENT)

func _draw_nade(s: Soldier) -> void:
	if pc.nade_t < 0.22: return
	var p := s.eye_pos() + Basis(Vector3.UP, s.look_yaw) * Vector3(0.22, 0.12, -0.28); var vel := s.throw_velocity(pc.nade_power); var last := proj(p); var hit := Vector3.INF
	for i in 70:
		var q := p + vel * 0.05; vel.y -= 9.81 * 0.05; var h := Game.world.ray(p, q, C.MASK_MOVE, [s.get_rid()]); if h: q = h.position; hit = q
		var sp := proj(q); if last != Vector2.INF and sp != Vector2.INF and i % 2 == 0 and i > 1: draw_line(last, sp, Color(UIKit.ACCENT, 0.85), 3.0, true)
		last = sp; p = q; if h: break
	if hit != Vector3.INF:
		var pts := PackedVector2Array(); for i in 25: var a := TAU * i / 24.0; var e := proj(hit + Vector3(cos(a), 0.05, sin(a)) * 0.45); if e != Vector2.INF: pts.append(e)
		if pts.size() > 2: draw_polyline(pts, UIKit.ACCENT, 2.6, true)
		UIKit.text(self, last + Vector2(18, 0), "%d m" % int(hit.distance_to(s.global_position)), 18, UIKit.ACCENT)
	UIKit.text(self, Vector2(size.x * 0.5, size.y * 0.74), "%s   wheel: strength   %s: put away" % [DB.item_name(s.nade_id), Game.key_name("ads")], 17, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER)

func _draw_hits() -> void:
	var c := size * 0.5; var f := C.yaw_of(-pc.cam.global_basis.z)
	for h in hits: var d: Vector3 = (h.p as Vector3) - pc.cam.global_position; var a := -angle_difference(f, C.yaw_of(d)) - PI * 0.5; var k := 1.0 - float(h.t) / 1.6; draw_arc(c, 215.0, a - 0.22, a + 0.22, 14, Color(UIKit.BAD, 0.85 * k * float(h.a)), 13.0 * k + 3.0, true)

# ---------------------------------------------------------------- squad
func _draw_squad(s: Soldier) -> void:
	var g := s.group as AIGroup; if g == null or g.members.size() < 2: return
	var y := 150.0; var i := 0
	for o in g.members:
		if o == s or not is_instance_valid(o): continue
		i += 1; var col := UIKit.PAPER if not o.dead else Color(UIKit.PAPER, 0.25); var ic := "skull" if o.dead else ("heart" if o.unconscious else ("bandage" if o.bleed_rate() > 0.0 else ("enter" if o.vehicle else "person"))); var icol := UIKit.BAD if o.unconscious or o.bleed_rate() > 0.0 and not o.dead else Color(col, 0.7)
		UIKit.draw_icon(self, ic, Vector2(38, y - 6), 20, icol); UIKit.text(self, Vector2(56, y), o.display_name, 17, Color(col, 0.85)); y += 25.0; if o.dead: continue
		var p := proj(Interact.body_pos(o) + Vector3(0, 1.0 if not o.unconscious else 0.6, 0)); if p == Vector2.INF or not Rect2(Vector2.ZERO, size).grow(60.0).has_point(p) or o.vehicle and o.vehicle == s.vehicle: continue
		var dist := o.global_position.distance_to(s.global_position); var a := clampf(1.1 - dist / 260.0, 0.25, 0.8); draw_colored_polygon(PackedVector2Array([p + Vector2(-6, -7), p + Vector2(6, -7), p + Vector2(0, 1)]), Color(UIKit.BAD if o.unconscious else UIKit.INFO, a)); if p.distance_to(size * 0.5) < 130.0 or o.unconscious: UIKit.text(self, p + Vector2(0, -14), o.display_name + ("  %d m" % int(dist) if dist > 12.0 else ""), 16, Color(UIKit.PAPER, a + 0.15), null, HORIZONTAL_ALIGNMENT_CENTER)

# ---------------------------------------------------------------- text blocks
func _draw_notes(dx := 0.0) -> void:
	var y := size.y - 200.0
	for i in range(notes.size() - 1, -1, -1):
		var n := notes[i]; var a := clampf(minf(n.t * 6.0, (n.dur - n.t) * 2.0), 0.0, 1.0); var w := UIKit.width(n.text, 20) + 52.0; _panel(Rect2(30 + dx, y - 23, w, 33), Color(0.05, 0.06, 0.04, 0.6 * a), 9); UIKit.draw_icon(self, n.icon, Vector2(48 + dx, y - 6), 21, Color(UIKit.ACCENT, a)); UIKit.text(self, Vector2(68 + dx, y), n.text, 20, Color(n.col, a)); y -= 39.0

func _draw_subs() -> void:
	var y := size.y * 0.875
	for i in range(subs.size() - 1, -1, -1):
		var n := subs[i]; var a := clampf(minf(n.t * 6.0, (n.dur - n.t) * 2.0), 0.0, 1.0); var who := "%s: " % n.who; var w0 := UIKit.width(who, 21); var w := w0 + UIKit.width(n.text, 21, UIKit.body()); var x := size.x * 0.5 - w * 0.5; _panel(Rect2(x - 12, y - 23, w + 24, 32), Color(0, 0, 0, 0.42 * a), 8); UIKit.text(self, Vector2(x, y), who, 21, Color(n.col, a)); UIKit.text(self, Vector2(x + w0, y), n.text, 21, Color(UIKit.PAPER, a), UIKit.body()); y -= 35.0

func _draw_big() -> void:
	if _big.is_empty() or pc.wheel.visible: return
	var a := clampf(minf(float(_big.t) * 3.0, (float(_big.dur) - float(_big.t)) * 1.5), 0.0, 1.0); var c := Vector2(size.x * 0.5, size.y * 0.225); var x := c.x
	if _big.icon != "": UIKit.draw_icon(self, _big.icon, Vector2(x, c.y - 66), 54, Color(_big.col, a))
	UIKit.text(self, c, _big.title, 46, Color(UIKit.PAPER, a), UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER); if _big.sub != "": UIKit.text(self, c + Vector2(0, 34), _big.sub, 22, Color(UIKit.MUTED, a), null, HORIZONTAL_ALIGNMENT_CENTER)

func _draw_dead() -> void:
	var t: float = _dead.get("t", 0.0); var a := clampf(t - 0.6, 0.0, 1.0); var c := Vector2(size.x * 0.5, size.y * 0.30); UIKit.text(self, c, "You popped", 64, Color(UIKit.PAPER, a), UIKit.head(), HORIZONTAL_ALIGNMENT_CENTER); var l := ""
	if _dead.get("who", "") != "": l = "%s got you%s from %d m" % [_dead.who, " with " + _dead.w if _dead.w != "" else "", int(_dead.d)]
	else: l = "Nobody to blame but physics"
	UIKit.text(self, c + Vector2(0, 42), l, 24, Color(UIKit.MUTED, a), null, HORIZONTAL_ALIGNMENT_CENTER)
	if t > 1.6 and Game.mode and Game.mode.has_method("respawn_hint"): UIKit.text(self, Vector2(c.x, size.y * 0.86), Game.mode.respawn_hint(), 24, UIKit.ACCENT, UIKit.bold(), HORIZONTAL_ALIGNMENT_CENTER)
