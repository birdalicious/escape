class_name PlayerController
extends Node3D
## The human behind a soldier: input, cameras, view effects and the screens on top.

signal switched(s: Soldier)

var s: Soldier; var cam := Camera3D.new(); var ui := CanvasLayer.new(); var post := ColorRect.new(); var tube := ColorRect.new(); var hud: HUD; var wheel: ActionWheel
var screen: Control                                              # open full-screen interface: inventory, map, menu
var third_person := false; var view := "fp"; var fov := 57.0; var base_fov := 57.0
var free := Vector2.ZERO; var freelook := false; var focus := false; var tap := 0; var firing := false; var _rmb := -1.0; var optic_on := false; var binoc := false; var scope_z := 0.0
var stick := Vector2.ZERO; var kstick := Vector2.ZERO; var orb := Vector2(0.0, -0.22); var tp_zoom := 1.0; var aim_yp := Vector2.ZERO; var _aim_v: Object; var _aim_seat := -1
var trauma := 0.0; var _kick := Vector3.ZERO; var red := 0.0; var white := 0.0; var black := 0.0
var nade_t := -1.0; var nade_power := 1.0; var drag: Soldier; var _brace_at := Vector3.ZERO; var walk_mode := false
var target: Object; var _target_t := 0.0; var prompt := ""; var prompt_ok := true; var ctrl_t := -1.0; var aim_point := Vector3.ZERO; var aim_dist := 0.0
var _hov := false; var _alt := NAN                                # autopilot while the player is out of the body
var _snd := {}; var _held := false; var _dead_t := 0.0; var _tp_len := 3.0; var _fall_msg := 0.0; var locked_input := false

func _init() -> void:
	process_priority = 20; process_physics_priority = -10; name = "PlayerController"

func _ready() -> void:
	Game.controller = self; add_child(cam); cam.near = 0.03; cam.far = 16000.0; cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.top_level = true; cam.current = true; cam.cull_mask = 0xFFFFF
	add_child(ui); ui.layer = 5; Game.ui = ui
	for r: ColorRect in [post, tube]: r.set_anchors_preset(Control.PRESET_FULL_RECT); r.mouse_filter = Control.MOUSE_FILTER_IGNORE; var m := ShaderMaterial.new(); m.shader = load("res://src/shaders/%s.gdshader" % ("post" if r == post else "scope")); r.material = m; ui.add_child(r)
	tube.visible = false; hud = HUD.new(); hud.pc = self; ui.add_child(hud); wheel = ActionWheel.new(); wheel.pc = self; ui.add_child(wheel)
	for n: String in ["breath_loop", "heartbeat_loop", "locking_loop", "lock_on_loop"]: if Sfx.has(n): var p := AudioStreamPlayer.new(); p.stream = Sfx.stream(n); p.bus = "UI"; p.volume_db = -60.0; add_child(p); _snd[n] = p
	capture(true)

func _exit_tree() -> void:
	if Game.controller == self: Game.controller = null
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

func capture(on: bool) -> void:
	if not Game.headless: Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if on else Input.MOUSE_MODE_VISIBLE

func live() -> bool:
	return screen == null and not locked_input and not get_tree().paused

# ================================================================ taking over a soldier
func attach(o: Soldier) -> void:
	if s and is_instance_valid(s): _release(s)
	s = o; Game.player = o; o.is_human = true; o.sim_lod = 0; if o.brain and o.brain.has_method("retire"): o.brain.retire()
	o.brain = null; o.trigger = false; o.move = Vector2.ZERO; o.rig.set_first_person(true); black = 0.0; red = 0.0; drag = null; binoc = false; nade_t = -1.0; _dead_t = 0.0; free = Vector2.ZERO; _aim_v = null
	for c: Array in [[o.damaged, _on_damaged], [o.died, _on_died], [o.left_seat, _on_left], [o.fired, _on_fired]]: if not (c[0] as Signal).is_connected(c[1]): (c[0] as Signal).connect(c[1])
	switched.emit(o)

func _release(o: Soldier) -> void:
	o.is_human = false; o.trigger = false; o.move = Vector2.ZERO; if o.rig: o.rig.set_first_person(false); o.rig.visible = true
	for c: Array in [[o.damaged, _on_damaged], [o.died, _on_died], [o.left_seat, _on_left], [o.fired, _on_fired]]: if (c[0] as Signal).is_connected(c[1]): (c[0] as Signal).disconnect(c[1])

func _on_damaged(amount: float, _part: int, from: Soldier, dir: Vector3) -> void:
	red = minf(1.0, red + 0.25 + amount * 0.8); shake(clampf(amount * 1.5, 0.15, 0.9)); hud.hurt_from(from.global_position if from and is_instance_valid(from) else cam.global_position - dir * 20.0, amount)

func _on_died(_v: Soldier, killer: Soldier) -> void:
	_dead_t = 0.001; wheel.close(); drag = null; close_screen(); orb = Vector2(s.look_yaw, -0.35); hud.died(killer)
	if Game.mode and Game.mode.has_method("on_player_died"): Game.mode.on_player_died(killer)

func _on_left() -> void: optic_on = false; free = Vector2.ZERO; stick = Vector2.ZERO
func _on_fired(w: Firearm) -> void: shake(clampf(float(w.def.recoil[0]) * 0.035, 0.0, 0.12) if w.def.slot != "launcher" else 0.5)

func shake(v: float) -> void:
	trauma = minf(1.2, trauma + v * Game.settings.screen_shake)

func on_vehicle_hit(v: Vehicle, pen: bool) -> void:
	if s and s.vehicle == v: shake(0.75 if pen else 0.28); if pen: red = minf(1.0, red + 0.25)

# ================================================================ input
func _input(e: InputEvent) -> void:
	if s == null or not is_instance_valid(s) or get_tree().paused: return
	if e.is_action_pressed("pause", false):
		if screen == null: hud.open_pause()
		elif not screen.has_meta("sticky"): close_screen()
		get_viewport().set_input_as_handled(); return
	if screen:
		if e.is_action_pressed("map", false) and screen is MapScreen or e.is_action_pressed("inventory", false) and screen is InventoryScreen: close_screen(); get_viewport().set_input_as_handled()
		return
	if locked_input: return
	if e.is_action_pressed("zeus", false): press("zeus"); get_viewport().set_input_as_handled(); return
	if e is InputEventMouseMotion: if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED or Game.headless: look(e.relative); return
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: _scroll(1 if e.button_index == MOUSE_BUTTON_WHEEL_UP else -1); return
	if s.dead:
		if e.is_action_pressed("jump", false) and _dead_t > 1.5 and Game.mode and Game.mode.has_method("on_respawn_key"): Game.mode.on_respawn_key()
		return
	if e.is_action_pressed("wheel", false): _ctrl(true)
	elif e.is_action_released("wheel"): _ctrl(false)
	for a: String in ["ads", "map", "inventory", "third_person", "reload", "fire_mode", "nvg", "squad_follow", "squad_hold", "squad_attack", "squad_cease", "zero_up", "zero_down", "zoom_in", "zoom_out", "tasks", "sandbox_menu"]: if e.is_action_pressed(a, false): press(a)
	if e.is_action_released("ads"): _rmb_up()
	if e.is_action_pressed("fire"): tap = 2      # a quick click may begin and end between two looks at the button; it still fires
	var riding := s.vehicle != null and s.hands_state != "weapon"
	for a: String in (["v_hover", "v_lock", "v_flares", "v_gear", "v_flaps", "v_lights", "v_engine"] if riding else ["walk", "jump", "crouch", "prone", "grenade", "grenade_next", "bipod", "flashlight", "weapon_1", "weapon_2", "weapon_3", "weapon_4", "holster", "gesture"]): if e.is_action_pressed(a, false): press(a)
	if e.is_action_released("grenade"): _nade_up()

func _ctrl(down: bool) -> void:
	if down and ctrl_t < 0.0:
		if s.unconscious: return
		if drag: drag = null; hud.note("Let go", "drag"); return
		ctrl_t = 0.0; var o := s.vehicle if s.vehicle else target; if not is_instance_valid(o): o = null
		wheel.begin(o, Interact.actions(s, o) if o else [], Interact.self_actions(s), Interact.name_of(o, s) if o else "")
	elif not down and ctrl_t >= 0.0:
		ctrl_t = -1.0
		if wheel.visible: wheel.finish()
		elif wheel.is_open:                      # quick tap: do the obvious thing to what you are looking at, never to yourself
			var a: Dictionary = wheel.slots[0].a if not wheel.slots.is_empty() and wheel.slots[0].top else {}; wheel.close()
			if a.is_empty(): return
			if a.ok and (a.cb as Callable).is_valid() and not (a.id == "out" and s.vehicle.linear_velocity.length() > 6.0): a.cb.call()
			elif a.id == "out": hud.note("Moving! Hold %s to jump" % Game.key_name("wheel"), "exit")
			elif a.why != "": hud.note((a.why as String)[0].to_upper() + (a.why as String).substr(1), "cease"); Sfx.ui("error", -10.0)

## One key press (also called by tests).
func press(a: String) -> void:
	if a == "zeus":
		if Game.mode and Game.mode.has_method("open_zeus"): Game.mode.open_zeus()
		return
	var v := s.vehicle as Vehicle; var t := v.turret_of(s.seat_idx) if v and s.hands_state != "weapon" else null; var gun := s.weapon if s.hands_state == "weapon" else null; if s.unconscious and a not in ["map", "third_person"]: return
	match a:
		"ads":
			if wheel.is_open: wheel.close(); ctrl_t = -1.0; return
			if nade_t >= 0.0: nade_t = -1.0; return
			_rmb = 0.0
			if not Game.settings.ads_toggle: _toggle_ads(true)
		"map": open_map()
		"inventory": open_inventory(null)
		"third_person": if Game.settings.third_person_ok: third_person = not third_person; free = Vector2.ZERO
		"nvg": toggle_nvg()
		"reload":
			if gun: s.start_reload()
			elif t and t.mount(): t.mount().next_feed(); Sfx.ui("click", -8.0)
		"fire_mode":
			if gun: gun.next_mode(); Sfx.at("firemode", s.global_position, -8.0)
			elif t: t.next_weapon(); Sfx.ui("click", -8.0)
		"zero_up", "zero_down":
			var d := 1 if a == "zero_up" else -1
			if gun: gun.change_zero(d); Sfx.at("firemode", s.global_position, -14.0)
			elif t: t.auto_range = false; t.range_m = clampf(t.range_m + d * (50.0 if t.range_m < 600.0 else 100.0), 50.0, 3000.0)
		"zoom_in": _scroll(1)
		"zoom_out": _scroll(-1)
		"tasks": hud.show_tasks = 8.0
		"sandbox_menu": if Game.mode and Game.mode.has_method("open_menu"): Game.mode.open_menu()
		"squad_follow": order("follow")
		"squad_hold": order("hold")
		"squad_attack": order("attack")
		"squad_cease": order("cease")
		"walk": walk_mode = not walk_mode; hud.note("Walking" if walk_mode else "Jogging", "stand")
		"jump":
			if s.vehicle: return
			if s.chute == null and not s.on_ground and s.fall_v < -5.0 and Game.world.height_at(s.global_position.x, s.global_position.z) < s.global_position.y - 9.0: s.open_chute()
			else: s.try_vault()
		"crouch": if not s.vehicle: s.stance = Soldier.Stance.CROUCH if s.stance != Soldier.Stance.CROUCH else Soldier.Stance.STAND
		"prone": if not s.vehicle: s.stance = Soldier.Stance.PRONE if s.stance != Soldier.Stance.PRONE else Soldier.Stance.CROUCH; if s.stance == Soldier.Stance.PRONE: s.velocity *= 0.4
		"grenade":
			if s.vehicle or not s.able() or not s.task.is_empty(): return
			if s.nade_id == "" or not s.inv.has(s.nade_id): s.next_grenade()
			if s.nade_id == "": hud.note("No grenades", "grenade")
			else: nade_t = 0.0; nade_power = 1.0
		"grenade_next": s.next_grenade(); hud.note(DB.item_name(s.nade_id) if s.nade_id != "" else "No grenades", "grenade")
		"bipod": toggle_brace()
		"flashlight":
			if gun and gun.attachments.get("side", "") == "flashlight" or s.light_on: s.toggle_light()
			else: hud.note("No weapon light fitted", "bulb")
		"weapon_1": binoc = false; s.select("primary")
		"weapon_2": binoc = false; s.select("handgun")
		"weapon_3": binoc = false; s.select("launcher")
		"weapon_4": toggle_binoc()
		"holster":
			if s.weapon: s.select("")
			else: s.select_best_weapon()
		"gesture": s.gesture_t = 1.4
		"v_hover": if v and v.kind == "heli" and v.driver() == s: v.drive.hover = not v.drive.hover; v.drive.hover_to = Vector3.INF; hud.note("Auto-hover on" if v.drive.hover else "Auto-hover off", "hover")
		"v_flares":
			if v == null or v.driver() != s and v.def.seats[s.seat_idx].role != "commander": return
			if v.kind in ["heli", "plane"]: v.drop_flares()
			else: v.pop_smoke()
		"v_gear": if v and v.kind == "plane" and v.driver() == s: v.drive.gear_down = not v.drive.gear_down or v.drive.landed; hud.note("Gear down" if v.drive.gear_down else "Gear up", "plane")
		"v_flaps": if v and v.kind == "plane" and v.driver() == s: v.drive.flaps = [0.5, 1.0, 0.0][int(v.drive.flaps * 2.0)]; hud.note(["Flaps up", "Take-off flaps", "Landing flaps"][int(v.drive.flaps * 2.0)], "plane")
		"v_lights": if v and (v.driver() == s or v.lamp_node): v.lights = not v.lights; Sfx.ui("click", -10.0)
		"v_engine": if v and v.driver() == s and v.kind != "static": v.set_engine(not v.engine_on)
		"v_lock": if t: t.auto_range = true; if t.def.get("optic", {}).get("rf", false) or t.fixed: t.range_m = t.lase()

func _toggle_ads(on: bool) -> void:
	if s.vehicle and s.hands_state != "weapon": optic_on = on; return
	if binoc: binoc = on; return
	if on and (s.weapon == null or s.hands_state != "weapon" or not s.able()): return
	if s.aiming != on: s.aiming = on; Sfx.at("ads_in" if on else "ads_out", s.global_position, -16.0)

func _rmb_up() -> void:
	if _rmb < 0.0: return
	if not Game.settings.ads_toggle: _toggle_ads(false)
	elif _rmb < 0.22: _toggle_ads(not (optic_on if s.vehicle and s.hands_state != "weapon" else (binoc or s.aiming)))
	_rmb = -1.0; focus = false

func _nade_up() -> void:
	if nade_t < 0.0: return
	var quick := nade_t < 0.22; nade_t = -1.0; if live() and not wheel.visible: s.throw_grenade(1.0 if quick else nade_power); s.say("grenade", 0.8)

func _scroll(d: int) -> void:
	if wheel.visible: return
	if nade_t >= 0.0: nade_power = clampf(nade_power + d * 0.12, 0.0, 1.0); return
	var v := s.vehicle as Vehicle; var t := v.turret_of(s.seat_idx) if v and s.hands_state != "weapon" else null
	if indirect(v, t) and t.mount(): var nc: int = t.mount().def.get("charges", [1.0]).size(); var c0 := t.mount().charge if t.mount().charge >= 0 else nc - 1; t.mount().charge = clampi(c0 + d, 0, nc - 1); t.lay = {}; _aim_v = null; return
	if view == "optic" and t: var n: int = t.def.optic.get("zooms", [1.0]).size(); t.zoom_i = clampi(t.zoom_i + d, 0, n - 1); return
	if view == "scope": var o := _scope_def(); if o.has("zoom_min"): scope_z = clampf((scope_z if scope_z > 0.0 else o.zoom) * (1.25 if d > 0 else 0.8), o.zoom_min, o.zoom); return
	if view in ["tp", "dead"]: tp_zoom = clampf(tp_zoom * (0.88 if d > 0 else 1.14), 0.5, 3.0)

## Mouse movement in pixels.
func look(rel: Vector2) -> void:
	if wheel.is_open:
		wheel.push(rel * 0.85); if wheel.moved: wheel.reveal()
		return
	var k: float = 0.0020 * Game.settings.sensitivity * tan(deg_to_rad(fov * 0.5)) / tan(deg_to_rad(base_fov * 0.5)); if fov < base_fov * 0.93: k *= Game.settings.ads_sensitivity
	var d := Vector2(-rel.x, -rel.y * (-1.0 if Game.settings.invert_y else 1.0)) * k
	if s.dead or s.unconscious: orb += d; orb.y = clampf(orb.y, -1.3, 0.6); return
	var v := s.vehicle as Vehicle; freelook = Input.is_action_pressed("freelook")
	if v:
		var st: Dictionary = v.def.seats[s.seat_idx]; var t := v.turret_of(s.seat_idx)
		if v.kind in ["heli", "plane"] and st.role == "driver" and not freelook: stick = (stick + Vector2(-d.x, d.y if v.kind == "heli" else -d.y) * (1.9 if v.kind == "heli" else 2.4) * Vector2(1.0, 1.0 if v.kind == "heli" else -1.0 if false else 1.0)).limit_length(1.0); return
		if st.turret >= 0 and t and not freelook and not t.lay.is_empty() and indirect(v, t): free.x = clampf(free.x + d.x, -2.5, 2.5); free.y = clampf(free.y + d.y, -1.2, 1.1); return      # laid from the map: just look around
		if st.turret >= 0 and t and not freelook: _ensure_aim(v, t); aim_yp += d; _clamp_aim(v, t); return
		if view == "tp": orb += d; orb.y = clampf(orb.y, -1.2, 0.75); return
		if freelook and s.hands_state == "weapon" or st.role == "driver" and v.kind in ["heli", "plane"] or st.turret >= 0: free.x = clampf(free.x + d.x, -2.5, 2.5); free.y = clampf(free.y + d.y, -1.2, 1.1); return
		s.look_yaw = clampf(s.look_yaw + d.x, -2.6, 2.6); s.look_pitch = clampf(s.look_pitch + d.y, -1.1, 1.2); return
	if freelook: free.x = clampf(free.x + d.x, -2.4, 2.4); free.y = clampf(free.y + d.y, -1.3, 1.2); return
	if s.braced: d *= 0.55
	if s.vaulting: d *= 0.4
	s.look_yaw = wrapf(s.look_yaw + d.x, -PI, PI); s.look_pitch = clampf(s.look_pitch + d.y, -1.45, 1.45 if s.stance != Soldier.Stance.PRONE else 0.75); var m := s.weapon.mass() if s.weapon else 1.0; s.inertia += Vector2(-d.x, -d.y) * clampf(0.22 + m * 0.05, 0.2, 0.8)
	if d.y < 0.0 and s.recoil_back.y > 0.0: s.recoil_back.y = maxf(0.0, s.recoil_back.y + d.y)          # pulling down by hand replaces the automatic settle

# ================================================================ driving the soldier
func _physics_process(dt: float) -> void:
	if s == null or not is_instance_valid(s) or s.dead: return
	var on := live() and not s.unconscious; firing = on and (Input.is_action_pressed("fire") or tap > 0); tap = maxi(0, tap - 1)
	if s.vehicle: _ride(dt, s.vehicle as Vehicle, on)
	else: _walk(dt, on)

func _walk(dt: float, on: bool) -> void:
	var m := Input.get_vector("move_left", "move_right", "move_back", "move_forward") if on or screen is MapScreen else Vector2.ZERO; s.move = m; var sh := on and Input.is_action_pressed("sprint")
	if sh and m.y > 0.4 and s.aiming and s.stance == Soldier.Stance.STAND and view != "scope": s.aiming = false
	s.want_sprint = sh and m.y > 0.35 and not s.aiming and drag == null; s.hold_breath = sh and s.aiming and m.length() < 0.2; s.want_walk = walk_mode or drag != null
	var l := (Input.get_action_strength("lean_right") - Input.get_action_strength("lean_left")) if on else 0.0
	if Game.settings.lean_toggle: if Input.is_action_just_pressed("lean_right"): s.set_meta("lt", 0.0 if s.get_meta("lt", 0.0) > 0.0 else 1.0)
	if Game.settings.lean_toggle: if Input.is_action_just_pressed("lean_left"): s.set_meta("lt", 0.0 if s.get_meta("lt", 0.0) < 0.0 else -1.0)
	s.lean_in = l if not Game.settings.lean_toggle else float(s.get_meta("lt", 0.0))
	s.trigger = firing and not wheel.visible and nade_t < 0.0 and not binoc and drag == null and s.weapon != null
	if on and Input.is_action_just_pressed("fire") and drag: drag = null
	if on and not s.task.is_empty() and Input.is_action_just_pressed("fire"): s.cancel_task()
	if s.braced and (m.length() > 0.3 or s.global_position.distance_to(_brace_at) > 0.3 or not s.can_brace()): s.braced = false
	if s.sprinting or s.reload_t >= 0.0 and s.weapon and s.weapon.def.get("belt", false): binoc = false
	if drag: _drag_tick(dt)

func _drag_tick(dt: float) -> void:
	if not is_instance_valid(drag) or drag.vehicle or not s.able() or (not drag.dead and not drag.unconscious): drag = null; return
	var p := s.global_position + Basis(Vector3.UP, s.look_yaw) * Vector3(0, 0.25, -0.95)
	if drag.ragdoll_body:
		var b := drag.ragdoll_body; b.sleeping = false; b.linear_velocity = ((p - b.global_position) * 7.0).limit_length(4.0); if b.global_position.distance_to(p) > 2.5: drag = null
	elif drag.unconscious: var q := drag.global_position.lerp(p - Vector3(0, 0.25, 0), 1.0 - exp(-8.0 * dt)); q.y = maxf(q.y, Game.world.height_at(q.x, q.z)); drag.global_position = q

func start_drag(o: Soldier) -> void:
	drag = o; s.aiming = false; s.want_sprint = false; hud.note("Dragging. %s lets go" % Game.key_name("wheel"), "drag")

func _ride(dt: float, v: Vehicle, on: bool) -> void:
	var st: Dictionary = v.def.seats[s.seat_idx]; var t := v.turret_of(s.seat_idx); s.move = Vector2.ZERO; s.want_sprint = false; s.lean_in = 0.0
	var fire := firing and not wheel.visible
	if st.role == "driver" and v.drive:
		if v.drive is DriveGround:
			var d: DriveGround = v.drive; var th := (Input.get_action_strength("move_forward") - Input.get_action_strength("move_back")) if on else 0.0; d.throttle = th; d.steer = (Input.get_action_strength("move_right") - Input.get_action_strength("move_left")) if on else 0.0; d.handbrake = on and Input.is_action_pressed("v_handbrake") or gone() and absf(d.speed) < 2.0; d.brake = 0.6 if gone() else 0.35 if absf(th) < 0.05 and absf(d.speed) < 3.0 else 0.0
			if on and th != 0.0 and not v.engine_on and Input.is_action_just_pressed("move_forward"): v.set_engine(true)
		else: _fly(dt, v, v.drive, on)
		v.horn = on and Input.is_action_pressed("v_horn")
	if s.hands_state == "weapon": s.trigger = fire and nade_t < 0.0; s.hold_breath = on and s.aiming and Input.is_action_pressed("sprint"); return
	s.trigger = false; s.aiming = false
	if t == null: return
	t.raw = false; t.trigger = fire
	if t.fixed: return
	if indirect(v, t) and on:                                         # by hand: A/D turns, W/S raises and lowers
		var ky := Input.get_axis("move_back", "move_forward"); var kx := Input.get_axis("move_left", "move_right")
		if kx != 0.0 or ky != 0.0: if not t.lay.is_empty(): t.lay = {}; _aim_v = null; free = Vector2.ZERO
		_ensure_aim(v, t); if kx != 0.0 or ky != 0.0: aim_yp += Vector2(-kx * 0.22, ky * 0.13) * dt * (0.25 if Input.is_action_pressed("sprint") else 1.0); _clamp_aim(v, t)
	_ensure_aim(v, t); t.aim = _aim_dir(v, t)

## Mortars, howitzers and rocket artillery are laid by numbers: the eye stays level while the barrel climbs.
static func indirect(v: Vehicle, t: Turret) -> bool: return v != null and t != null and not t.fixed and (t.def.get("optic", {}).get("arty", false) or v.def.threat == "arty" and t.idx == 0)

func _view_dir(v: Vehicle, t: Turret) -> Vector3:
	var d := _aim_dir(v, t) if _aim_v == t and t.lay.is_empty() else t.sight_dir(); return C.dir_from(C.yaw_of(d), -0.05) if indirect(v, t) else d

func _fly(dt: float, v: Vehicle, d: DriveAir, on: bool) -> void:
	if gone(): _autopilot(v, d); return
	var kx := 0.0; var ky := 0.0; var up := 0.0; var ped := 0.0
	if on: kx = Input.get_action_strength("move_right") - Input.get_action_strength("move_left"); ky = Input.get_action_strength("move_forward") - Input.get_action_strength("move_back"); up = Input.get_action_strength("v_up") - Input.get_action_strength("v_down"); ped = Input.get_action_strength("v_yaw_right") - Input.get_action_strength("v_yaw_left")
	for i in 2: var want := (kx if i == 0 else ky) * 0.85; kstick[i] = move_toward(kstick[i], want, dt * (3.2 if absf(want) > absf(kstick[i]) and want * kstick[i] >= 0.0 else 7.0))      # a key leans on the stick and it springs back
	d.pedal = C.damp(d.pedal, ped, 8.0, dt)
	if v.kind == "heli":
		stick *= exp(-(1.35 if not d.hover else 1.8) * dt); d.stick = (stick + kstick).limit_length(1.0); d.lift = C.damp(d.lift, up, 7.0, dt)
	else:
		stick *= exp(-2.2 * dt); d.stick = Vector2(clampf(stick.x + kstick.x, -1, 1), clampf(stick.y - kstick.y, -1, 1)); d.throttle = clampf(d.throttle + up * dt * 0.55, 0.0, 1.0); d.brake = 1.0 if d.throttle <= 0.01 and (up < 0.0 or d.grounded > 0 and ky < 0.0) else 0.0

## Nobody at the stick: a helicopter hovers, a plane flies wide circles at the height it had.
func _autopilot(v: Vehicle, d: DriveAir) -> void:
	kstick = Vector2.ZERO; stick = Vector2.ZERO; d.pedal = 0.0; d.stick = Vector2.ZERO; d.brake = 0.0; var p := v.global_position
	if v.kind == "heli": d.hover = d.hover or not d.landed; d.lift = 0.0 if not d.landed else -0.6; return
	if d.landed or d.grounded > 0: d.throttle = 0.0; d.brake = 1.0; return
	var q := p + v.linear_velocity * 6.0; if is_nan(_alt): _alt = p.y
	_alt = maxf(_alt, maxf(Game.world.height_at(q.x, q.z), 0.0) + 160.0); var sp := v.linear_velocity.length(); d.throttle = 1.0 if sp < float(v.def.stall) * 1.9 or p.y < _alt - 40.0 else 0.72
	d.stick = d.stick_to(clampf((_alt - p.y) * 0.004 - v.linear_velocity.y * 0.012 + 0.05, -0.22, 0.30) if v.can_run() else -0.07, 0.42 if p.y > _alt - 80.0 else 0.0)

# ---------------------------------------------------------------- turret aiming in the frame that holds still for the gunner
func _frame(v: Vehicle, t: Turret) -> Basis:
	return Basis() if t.def.get("stab", false) else v.global_basis.orthonormalized()

func _ensure_aim(v: Vehicle, t: Turret) -> void:
	if _aim_v == t: return
	_aim_v = t; var d := (_frame(v, t).inverse() * t.sight_dir()).normalized(); aim_yp = Vector2(C.yaw_of(d), asin(clampf(d.y, -1, 1)))

func _aim_dir(v: Vehicle, t: Turret) -> Vector3:
	return (_frame(v, t) * C.dir_from(aim_yp.x, aim_yp.y)).normalized()

func _clamp_aim(v: Vehicle, t: Turret) -> void:
	var f := _frame(v, t); var d := v.global_basis.inverse() * (f * C.dir_from(aim_yp.x, clampf(aim_yp.y, -1.5, 1.5))); d = d.normalized(); var y := C.yaw_of(d); var p := asin(clampf(d.y, -1, 1)); var y0 := deg_to_rad(t.def.yaw[0]); var y1 := deg_to_rad(t.def.yaw[1])
	if y1 - y0 < TAU - 0.01: y = clampf(wrapf(y, (y0 + y1) * 0.5 - PI, (y0 + y1) * 0.5 + PI), y0 - 0.02, y1 + 0.02)
	p = clampf(p, deg_to_rad(t.def.pitch[0]) - 0.02, deg_to_rad(t.def.pitch[1]) + 0.02); d = (f.inverse() * (v.global_basis * C.dir_from(y, p))).normalized(); aim_yp = Vector2(C.yaw_of(d), asin(clampf(d.y, -1, 1)))
	t.lay = {}

# ================================================================ per frame
func _process(dt: float) -> void:
	if s == null or not is_instance_valid(s) or Game.world == null: return
	if gone(): _away(); return
	if _rmb >= 0.0: _rmb += dt; focus = _rmb > 0.22 and Game.settings.ads_toggle
	if nade_t >= 0.0: nade_t += dt; if not s.able() or s.vehicle: nade_t = -1.0
	if ctrl_t >= 0.0:
		ctrl_t += dt; if ctrl_t > 0.19: wheel.reveal()
		if not Input.is_action_pressed("wheel") and not Game.headless: _ctrl(false)
	if _dead_t > 0.0: _dead_t += dt
	if not freelook or not Input.is_action_pressed("freelook"): free = free * exp(-9.0 * dt) if not (s.vehicle and (s.vehicle as Vehicle).def.seats[s.seat_idx].turret < 0 and s.hands_state != "steer" or _laid()) else free
	_camera(dt); _effects(dt); _look_at(dt); hud.queue_redraw()

## Zeus and the free camera look at the world with a camera of their own. The body stays behind where everybody can see it.
func gone() -> bool: return screen != null and screen.has_meta("away")

func _away() -> void:
	var v := s.vehicle as Vehicle; if s.rig: s.rig.set_first_person(false); s.rig.visible = v == null or v.def.seats[s.seat_idx].open
	tube.visible = false; var night: bool = screen.get_meta("night", false); post.visible = night; if night: var m := post.material as ShaderMaterial; for k: String in ["suppress", "pain", "pale", "black", "white", "dizzy", "red"]: m.set_shader_parameter(k, 0.0)
	if night: (post.material as ShaderMaterial).set_shader_parameter("nvg", 1.0); (post.material as ShaderMaterial).set_shader_parameter("t", Game.time)
	Sfx.muffle = 0.0; trauma = 0.0; red = 0.0; for n: String in _snd: _loop(n, 0.0)
	hud.queue_redraw()

func _scope_def() -> Dictionary:
	if s.weapon == null: return {}
	var o := s.weapon.optic(); if o.get("kind", "") == "scope": return o
	if s.weapon.def.get("optic", "") == "clu": return {"zoom": 6.0, "zoom_min": 3.0, "kind": "scope", "reticle": "clu"}
	return {}

func pick_view(v: Vehicle) -> String:
	if s.dead: return "dead"
	if s.unconscious and v == null: return "out"
	if binoc and (v == null or s.hands_state == "weapon"): return "binoc"
	if v == null or s.hands_state == "weapon":
		if s.aiming and not _scope_def().is_empty() and s.rig.ads > 0.86 and s.reload_t < 0.0: return "scope"
		return "tp" if third_person and not s.aiming else "fp"
	var st: Dictionary = v.def.seats[s.seat_idx]
	if st.turret >= 0 and (optic_on or not st.open) and not (third_person and not optic_on): return "optic"
	if third_person: return "tp"
	if st.open: return "fp"
	return "periscope" if st.role in ["driver", "commander"] else "tp"

func _laid() -> bool:
	var v := s.vehicle as Vehicle; if v == null: return false
	var t := v.turret_of(s.seat_idx); return t != null and not t.lay.is_empty()

func vfov(h: float) -> float: return rad_to_deg(2.0 * atan(tan(deg_to_rad(h) * 0.5) * 9.0 / 16.0))

func _camera(dt: float) -> void:
	var v := s.vehicle as Vehicle; var was := view; view = pick_view(v); if view != was: _tp_len = 99.0
	var rig := s.rig; var x := s.get_global_transform_interpolated(); var b := Basis(); var p := Vector3.ZERO; var z := 1.0; base_fov = vfov(Game.settings.fov); var own_seat: bool = v == null or v.def.seats[s.seat_idx].open
	rig.set_first_person(view in ["fp", "scope", "binoc"]); rig.visible = own_seat and view not in ["scope", "binoc", "optic"] and not (view == "periscope")
	match view:
		"fp", "scope", "binoc":
			var lk := s.look_basis(); var sw := s.sway * (1.0 if view != "fp" else 0.8 * rig.ads); p = x.origin + (rig.eye_local if v == null else x.basis * rig.eye_local); var vb := Basis() if v == null else x.basis.orthonormalized()
			if v and v.def.seats[s.seat_idx].turret >= 0:
				var t := v.turret_of(s.seat_idx); vb = Basis(); lk = _dir_basis(_view_dir(v, t), v.global_basis.y); var ep := t.eye(false)
				if ep != Vector3.INF: p = ep
				elif v.id == "static_howitzer": p += v.global_basis.y * 0.28
			elif v and v.def.get("cabin", false) and v.def.seats[s.seat_idx].role == "cargo" and s.hands_state == "none": var side := v.global_transform.affine_inverse() * p; p += v.global_basis * Vector3(-signf(side.x) * 0.30, 0.09, 0.0) if absf(side.x) > 0.1 else Vector3.ZERO           # peek between the front seats
			if v and s.hands_state in ["steer", "none"]: vb = vb.slerp(Basis(Vector3.UP, C.yaw_of(-vb.z)), 0.3) if v.kind not in ["heli", "plane"] else vb
			if free.length_squared() > 1e-6 and view == "fp":
				if v == null: lk = Basis(Vector3.UP, s.look_yaw + free.x) * Basis(Vector3.RIGHT, clampf(s.look_pitch + free.y, -1.45, 1.45))
				else: lk = lk * Basis(Vector3.UP, free.x) * Basis(Vector3.RIGHT, free.y)
			b = vb * lk * Basis.from_euler(Vector3(sw.y, sw.x, 0.0))
			if v == null:
				b = b * Basis(Vector3.BACK, -s.lean * 0.12); var sp := Vector2(s.anim_velocity.x, s.anim_velocity.z).length(); var hb: float = Game.settings.head_bob * (1.0 - 0.75 * rig.ads) * clampf(sp * 0.006, 0.0, 0.034)
				if s.on_ground: p += Vector3(0, -absf(sin(rig.phase)) * hb, 0) + b.x * cos(rig.phase) * hb * 0.45; b = b * Basis(Vector3.BACK, cos(rig.phase) * hb * 0.22)
			z = lerpf(1.0, 1.28, rig.ads) if view == "fp" else 1.0
			if view == "scope": var o := _scope_def(); z = clampf(scope_z, o.get("zoom_min", o.zoom), o.zoom) if scope_z > 0.0 and o.has("zoom_min") else float(o.zoom)
			elif view == "binoc": z = 9.0 if s.inv.has("item_rangefinder") else 7.0
			if focus: z *= 1.55 if view == "fp" else 1.3
		"optic":
			var t := v.turret_of(s.seat_idx); var n: Node3D = t.optic if t.optic else t.gun; p = n.get_global_transform_interpolated().origin + (Vector3.ZERO if t.optic else v.global_basis.y * 0.35); if v.def.seats[s.seat_idx].open and not t.def.optic.has("rf") and t.eye(true) != Vector3.INF: p = t.eye(true)
			b = _dir_basis(_view_dir(v, t), v.global_basis.y if not t.def.get("stab", false) else Vector3.UP); var zs: Array = t.def.optic.get("zooms", [1.0]); z = maxf(float(zs[clampi(t.zoom_i, 0, zs.size() - 1)]), 1.25); if focus: z *= 1.4
			if free.length_squared() > 1e-6: b = b * Basis(Vector3.UP, free.x) * Basis(Vector3.RIGHT, free.y)
		"periscope":
			var n := C.find(v.model, "optic_driver" if v.def.seats[s.seat_idx].role == "driver" else "optic_commander"); p = n.get_global_transform_interpolated().origin if n else x.origin + Vector3(0, 1.2, 0); b = v.get_global_transform_interpolated().basis.orthonormalized() * s.look_basis(); z = 2.0 if focus else 1.0; if v.def.has("scope_up"): p += v.global_basis * (v.def.scope_up.get(v.def.seats[s.seat_idx].role, Vector3.ZERO) as Vector3)
		"tp": var r := _third(dt, v); p = r.origin; b = r.basis; z = 1.45 if focus else 1.0
		"dead", "out":
			var c := s.ragdoll_body.global_position if s.ragdoll_body else (x.origin + Vector3(0, 0.5, 0)); if v: c = v.global_position + Vector3(0, 1.5, 0)
			b = Basis(Vector3.UP, orb.x) * Basis(Vector3.RIGHT, orb.y); p = _pull_back(c + Vector3(0, 0.4, 0), b, 3.0 * tp_zoom + (v.half.length() * 1.4 if v else 0.0), v)
	# shake, fov
	trauma = maxf(0.0, trauma - dt * 1.5); var q := trauma * trauma; var tm := Game.time * 34.0
	if v and v.drive is DriveAir and not v.wrecked: q = maxf(q, float(v.drive.rattle) * (0.36 if view == "fp" else 0.20) * float(Game.settings.screen_shake))      # the airframe shudders
	if q > 0.0005: b = b * Basis.from_euler(Vector3(sin(tm) * 0.030 + sin(tm * 2.3) * 0.012, sin(tm * 1.27 + 1.0) * 0.030, sin(tm * 0.83 + 2.0) * 0.035) * q / maxf(1.0, z * 0.6)); p += b * Vector3(sin(tm * 1.1), cos(tm * 1.4), 0) * 0.018 * q
	var goal := rad_to_deg(2.0 * atan(tan(deg_to_rad(base_fov) * 0.5) / z)); fov = goal if was != view or view in ["scope", "binoc"] else C.damp(fov, goal, 14.0, dt); cam.fov = clampf(fov, 1.0, 120.0); cam.global_transform = Transform3D(b.orthonormalized(), p); cam.near = 0.03 if view == "fp" else 0.08
	tube.visible = view in ["scope", "binoc", "optic", "periscope"] and not (view == "optic" and v.def.seats[s.seat_idx].open and not v.turret_of(s.seat_idx).def.optic.has("rf")); if tube.visible: var sz: Vector2 = hud.size; var m := tube.material as ShaderMaterial; m.set_shader_parameter("shape", {"scope": 0, "binoc": 1, "optic": 2, "periscope": 3}[view]); m.set_shader_parameter("aspect", sz.x / maxf(1.0, sz.y)); m.set_shader_parameter("off", s.sway * 1.2 if view == "scope" else Vector2.ZERO)

func _dir_basis(d: Vector3, up: Vector3) -> Basis:
	return Basis.looking_at(d, up if absf(d.dot(up)) < 0.985 else -cam.global_basis.z if absf(d.dot(cam.global_basis.z)) < 0.985 else Vector3.RIGHT)

func _pull_back(from: Vector3, b: Basis, dist: float, v: Vehicle, side := Vector3.ZERO) -> Vector3:
	var goal := from + b * (Vector3(0, 0, dist) + side); var ex: Array[RID] = [s.get_rid()]; if v: ex.append(v.get_rid())
	var h := Game.world.ray(from, goal, C.L_WORLD | C.L_VEHICLE, ex); var ln := from.distance_to(goal); var ok := ln if h.is_empty() else maxf(0.25, from.distance_to(h.position) - 0.25); _tp_len = minf(ok, _tp_len + 24.0 * get_process_delta_time()) if ok > _tp_len else ok
	var r := from + (goal - from).normalized() * minf(_tp_len, ln); var g := Game.world.height_at(r.x, r.z) + 0.25; if r.y < g: r.y = g
	return r

func _third(dt: float, v: Vehicle) -> Transform3D:
	if v == null: var b := Basis(Vector3.UP, s.look_yaw + free.x) * Basis(Vector3.RIGHT, clampf(s.look_pitch + free.y, -1.4, 1.2)); return Transform3D(b, _pull_back(s.get_global_transform_interpolated().origin + Vector3(0, [1.62, 1.25, 0.70][s.stance], 0), b, 2.7 * tp_zoom, null, Vector3(0.45, 0.12, 0)))
	var x := v.get_global_transform_interpolated(); var up := x.origin + Vector3.UP * (v.box.end.y * 0.92 + 0.35); var dist := maxf(4.5, v.half.length() * 2.35) * tp_zoom; var b: Basis; var st: Dictionary = v.def.seats[s.seat_idx]
	if v.kind in ["heli", "plane"] and st.role == "driver": orb = orb.lerp(Vector2(0.0, -0.16), 1.0 - exp(-2.5 * dt)); b = Basis(Vector3.UP, C.yaw_of(-x.basis.z) + orb.x + free.x) * Basis(Vector3.RIGHT, asin(clampf(-x.basis.z.normalized().y, -1, 1)) * (0.75 if v.kind == "plane" else 0.25) + orb.y + free.y)
	elif st.turret >= 0 and v.turret_of(s.seat_idx): b = _dir_basis(_view_dir(v, v.turret_of(s.seat_idx)), Vector3.UP); b = b * Basis(Vector3.UP, free.x) * Basis(Vector3.RIGHT, free.y - 0.06)
	else: b = Basis(Vector3.UP, C.yaw_of(-x.basis.z) + orb.x) * Basis(Vector3.RIGHT, orb.y)
	return Transform3D(b, _pull_back(up, b, dist, v))

# ================================================================ what the eye is on
func _look_at(dt: float) -> void:
	_target_t -= dt; var w := Game.world
	if s.dead or s.unconscious: target = null; prompt = ""; return
	var a := s.eye_pos() if view != "optic" else cam.global_position; var d := s.aim_basis() * Vector3.FORWARD if s.vehicle == null else -cam.global_basis.z; var ex: Array[RID] = [s.get_rid()]; if s.vehicle: ex.append((s.vehicle as Vehicle).get_rid())
	var h := w.ray(a, a + d * 3000.0, C.L_WORLD | C.L_VEHICLE | C.L_TREE, ex); aim_point = h.position if h else a + d * 3000.0; aim_dist = a.distance_to(aim_point) if h else -1.0
	if _target_t > 0.0: return
	_target_t = 0.08; prompt = ""; prompt_ok = true
	if s.vehicle: target = null; return
	target = Interact.find(s, s.eye_pos(), s.look_dir()) if s.task.is_empty() and not wheel.is_open else target
	if target and s.task.is_empty(): var l := Interact.actions(s, target); if not l.is_empty(): var f: Dictionary = l[0]; prompt = f.label if f.ok else "%s (%s)" % [f.label, f.why]; prompt_ok = f.ok

func _effects(dt: float) -> void:
	red = maxf(0.0, red - dt * 1.6); black = move_toward(black, 1.0 if s.unconscious else (0.0 if not s.dead else clampf(_dead_t * 0.12, 0.0, 0.35)), dt * 1.4); white = clampf(s.stun - 5.0, 0.0, 1.0) if s.stun > 5.0 else maxf(0.0, white - dt)
	var m := post.material as ShaderMaterial; var sz: Vector2 = hud.size
	for k: Array in [["suppress", clampf(s.suppression, 0, 1) if not s.dead else 0.0], ["pain", s.pain * (1.0 - s.morphine * 0.8) if not s.dead else 0.0], ["pale", clampf((0.92 - s.blood) * 2.2, 0.0, 1.0) if not s.dead else 0.6], ["black", black], ["white", white], ["dizzy", clampf(s.stun * 0.25, 0.0, 1.0)], ["nvg", 1.0 if s.nvg_on and not s.dead else 0.0], ["red", red], ["t", Game.time], ["aspect", sz.x / maxf(1.0, sz.y)]]: m.set_shader_parameter(k[0], k[1])
	post.visible = s.suppression > 0.02 or s.pain > 0.02 or s.blood < 0.93 or black > 0.01 or white > 0.01 or s.stun > 0.05 or s.nvg_on or red > 0.01 or s.dead
	Sfx.muffle = (s.vehicle as Vehicle).hush(s.seat_idx) if s.vehicle is Vehicle and not s.dead and view != "tp" else (0.8 if s.unconscious else 0.0)
	_loop("breath_loop", clampf((0.45 - s.stamina) * 2.2, 0.0, 1.0) if s.vehicle == null and not s.dead else 0.0); _loop("heartbeat_loop", clampf(maxf((0.75 - s.blood) * 2.5, s.pain - 0.6), 0.0, 0.9) if not s.dead else 0.0)
	var lk := 0.0; var need := 1.0; var tg: Variant = null; var tu: Turret = (s.vehicle as Vehicle).turret_of(s.seat_idx) if s.vehicle is Vehicle else null
	if tu and tu.mount() and tu.mount().def.has("lock"): lk = tu.lock_t; need = float(tu.mount().def.lock_time); tg = tu.lock_target
	elif s.vehicle == null and s.weapon and s.weapon.mode() == "lock": lk = s.lock_t; need = float(s.weapon.def.get("lock_time", 1.5)); tg = s.lock_target
	var seek := lk > 0.0 and is_instance_valid(tg) and not s.dead; _loop("locking_loop", 0.30 if seek and lk < need else 0.0); _loop("lock_on_loop", 0.30 if seek and lk >= need else 0.0)
	var hb := s.hold_breath and s.aiming and s.breath > 0.0 and s.weapon != null; if hb != _held: _held = hb; Sfx.ui("breath_hold" if hb else "breath_release", -17.0)
	if Game.world.nvg != s.nvg_on: Game.world.nvg = s.nvg_on; Game.world.set_time(Game.world.hour)

func _loop(n: String, vol: float) -> void:
	var p: AudioStreamPlayer = _snd.get(n); if p == null or Sfx.quiet: return
	if vol > 0.02:
		p.volume_db = linear_to_db(vol) - 8.0; if not p.playing: p.play()
	elif p.playing: p.stop()

# ================================================================ helpers used by the wheel and the screens
func toggle_binoc() -> void:
	if not (s.inv.has("item_binocular") or s.inv.has("item_rangefinder")): hud.note("No binoculars", "binocular"); return
	binoc = not binoc; s.aiming = false

func toggle_nvg() -> void:
	if not s.inv.nvg: hud.note("No night vision", "nvg"); return
	s.nvg_on = not s.nvg_on; s.rig.refresh_gear(); Sfx.ui("click", -8.0)

func toggle_brace() -> void:
	if s.braced: s.braced = false
	elif s.can_brace(): s.braced = true; _brace_at = s.global_position; Sfx.at("rustle", s.global_position, -8.0)
	hud.note("Weapon rested" if s.braced else "Weapon free", "gun")

func has_map() -> bool:
	if Game.mode and Game.mode.has_method("map_allowed"): return Game.mode.map_allowed()
	return true

func open_map() -> void:
	if not has_map(): hud.note("You have no map. Someone out there does.", "map"); Sfx.ui("error", -10.0); return
	Sfx.ui("map_open", -6.0); open_screen(MapScreen.new(self))

func open_inventory(o: Object) -> void:
	if s.vehicle and o == null: o = s.vehicle
	Sfx.at("zip" if o is Soldier and o != s else "rustle", s.global_position, -10.0)
	open_screen(InventoryScreen.new(self, o))

func open_screen(c: Control) -> void:
	close_screen(); wheel.close(); ctrl_t = -1.0; nade_t = -1.0; screen = c; ui.add_child(c); capture(false); if gone(): _alt = NAN; var v := s.vehicle as Vehicle; _hov = v != null and v.drive is DriveAir and (v.drive as DriveAir).hover

func close_screen() -> void:
	if screen == null: return
	if screen is MapScreen: Sfx.ui("map_close", -6.0)
	if gone() and is_instance_valid(s) and s.vehicle is Vehicle and (s.vehicle as Vehicle).drive is DriveAir and (s.vehicle as Vehicle).driver() == s: ((s.vehicle as Vehicle).drive as DriveAir).hover = _hov
	screen.queue_free(); screen = null; capture(true)

func recruit(o: Soldier) -> void:
	if Game.world.ai and Game.world.ai.has_method("recruit"): Game.world.ai.recruit(o, s); o.gesture_t = 1.2; hud.note(o.display_name + " joined you", "follow")

func order(kind: String) -> void:
	var g := s.group as AIGroup
	if g == null or g.leader != s or g.members.size() < 2: hud.note("You lead nobody", "formation"); return
	g.player_order(kind, aim_point if aim_dist > 0.0 else s.global_position + C.flat(s.look_dir()) * 150.0); s.gesture_t = 0.9; Sfx.ui("radio_beep", -10.0)
