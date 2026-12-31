class_name Soldier
extends CharacterBody3D
## One blob person. The player and the AI drive the same intent variables; movement, weapons, stamina, wounds and
## seats all live here so both play by identical rules.

enum Stance { STAND, CROUCH, PRONE }
enum Part { HEAD, BODY, ARM_L, ARM_R, LEG_L, LEG_R }
const PART_NAMES: Array[String] = ["head", "belly", "left arm", "right arm", "left leg", "right leg"]
const RADIUS := 0.30
const STEP := 0.42
const EYES: Array[Vector3] = [Vector3(0, 1.49, -0.27), Vector3(0, 1.10, -0.50), Vector3(0, 0.42, -0.42)]
# hit shape per stance: pelvis point, crown point (model space, facing -Z)
const HIT_A: Array[Vector3] = [Vector3(0, 0.62, 0.0), Vector3(0, 0.42, 0.10), Vector3(0, 0.27, 0.70)]
const HIT_B: Array[Vector3] = [Vector3(0, 1.54, -0.06), Vector3(0, 1.13, -0.30), Vector3(0, 0.36, -0.32)]
const HIT_R := 0.265

signal died(victim: Soldier, killer: Soldier)
signal weapon_changed
signal fired(w: Firearm)
signal damaged(amount: float, part: int, from: Soldier, dir: Vector3)
signal left_seat

# ---------------------------------------------------------------- identity
var display_name := ""; var side := C.Side.EAST; var faction := "east"; var role := "rifleman"; var palette := "east"; var skill := 0.5
var inv := Inventory.new(); var rig: SoldierRig
var group: RefCounted; var brain: RefCounted
var is_human := false
# ---------------------------------------------------------------- intents (set by PlayerController or AIBrain)
var move := Vector2.ZERO               # x right, y forward, relative to look_yaw
var want_sprint := false; var want_walk := false; var stance := Stance.STAND; var lean_in := 0.0
var look_yaw := 0.0; var look_pitch := 0.0; var aiming := false; var trigger := false; var hold_breath := false
# ---------------------------------------------------------------- state
var weapon: Firearm; var weapon_slot := ""; var next_slot := ""; var swap_t := 0.0; var latched := false
var hands_state := "none"; var hide_weapon := false; var lowered := false; var wall_block := 0.0
var reload_t := -1.0; var reload_dur := 1.0; var reload_mag := {}; var ugl_reload_t := 0.0; var cycle_t := 1.0
var lean := 0.0; var sprinting := false; var on_ground := true; var swimming := false; var _wet := -100.0; var vaulting := false
var stamina := 1.0; var breath := 1.0; var load_mass := 5.0; var load_t := 0.0
var sway := Vector2.ZERO; var inertia := Vector2.ZERO; var recoil := Vector2.ZERO; var recoil_back := Vector2.ZERO; var braced := false
var suppression := 0.0; var alert := 0.0; var last_shot := -100.0; var last_hurt := -100.0; var last_hurt_by: Soldier
var parts := PackedFloat32Array([0, 0, 0, 0, 0, 0]); var bleeding := PackedFloat32Array([0, 0, 0, 0, 0, 0]); var tourniquet := PackedByteArray([0, 0, 0, 0, 0, 0])
var blood := 1.0; var pain := 0.0; var morphine := 0.0; var adrenaline := 0.0; var unconscious := false; var dead := false; var wake_t := 0.0; var stun := 0.0
var vehicle: Node3D; var seat_idx := -1; var seat_pose := ""
var task := {}                         # running timed action {label, t, dur, cb, anim, target}
var nade_id := ""; var throw_t := 0.0; var gesture_t := 0.0; var nvg_on := false; var light_on := false; var surrendered := false
var lock_target: Node3D; var lock_t := 0.0
var anim_velocity := Vector3.ZERO; var rand_off := randf() * 100.0; var derp := randf_range(-0.05, 0.16)
var sim_lod := 0                       # 0 full physics, 1 kinematic on the height map
var ragdoll_body: RigidBody3D; var ragdoll_floor := 0.0
var asleep := false; var captive := false      # asleep: far away, only on paper. captive: nobody shoots at him until he picks a fight
var kills := 0; var air_t := 0.0; var step_acc := 0.0; var fall_v := 0.0
var seat_rise := 1.32; var _shape: CollisionShape3D; var _cap: CapsuleShape3D; var _vault := []; var _vault_t := 0.0; var _ext := Vector3.ZERO; var _ground_n := Vector3.UP; var _light: SpotLight3D
var _stance_t := 1.0; var _shape_st := -1; var _voice_t := 0.0; var _flash_sup := 0.0; var chute: Node3D

func _init() -> void:
	collision_layer = C.L_CHAR; collision_mask = C.MASK_MOVE
	floor_max_angle = deg_to_rad(52); floor_snap_length = 0.35; floor_constant_speed = false; safe_margin = 0.02
	_cap = CapsuleShape3D.new(); _cap.radius = RADIUS; _cap.height = 1.76
	_shape = CollisionShape3D.new(); _shape.shape = _cap; _shape.position.y = 0.88; add_child(_shape)

func _ready() -> void:
	add_to_group("soldiers")
	rig = SoldierRig.new(); add_child(rig); rig.setup(self)
	rig.yaw = look_yaw; rig.set_weapon(weapon)
	inv.changed.connect(func() -> void: load_t = 0.0)
	if Game.world: Game.world.register_soldier(self)

func _notification(what: int) -> void:
	if what != NOTIFICATION_PREDELETE: return
	if group is AIGroup: (group as AIGroup).remove(self)
	if is_instance_valid(Game.world): Game.world.unregister_soldier(self)

# ================================================================ geometry helpers
func look_basis() -> Basis:
	return Basis(Vector3.UP, look_yaw) * Basis(Vector3.RIGHT, look_pitch)

## World direction the soldier looks along (without sway).
func look_dir() -> Vector3:
	var d := C.dir_from(look_yaw, look_pitch)
	return d if vehicle == null else (global_basis * d).normalized()

func eye_pos() -> Vector3:
	if vehicle: return global_transform * (rig.eye_local if rig else Vector3(0, 0.78, -0.2))
	if Game.is_player(self) and rig: return global_position + rig.eye_local
	return global_position + Basis(Vector3.UP, look_yaw) * (EYES[stance] + Vector3(lean * 0.42, -absf(lean) * 0.05, 0))

func center() -> Vector3:
	if vehicle: return global_transform * Vector3(0, 0.45, 0)
	return global_position + Basis(Vector3.UP, look_yaw) * ((HIT_A[stance] + HIT_B[stance]) * 0.5)

func body_basis() -> Basis:
	return Basis(Vector3.UP, look_yaw) if vehicle == null else global_basis * Basis(Vector3.UP, 0.0)

## Bullet capsule: [pelvis, crown] in world space.
func hit_segment() -> Array[Vector3]:
	if vehicle:
		var up := 0.62 if seat_pose != "stand" else 1.45
		return [global_transform * Vector3(0, 0.22, 0), global_transform * Vector3(0, up, -0.02)]
	if ragdoll_body: var g := ragdoll_body.global_transform; return [g * Vector3(0, -0.40, 0), g * Vector3(0, 0.42, 0)]
	var b := Basis(Vector3.UP, look_yaw)
	if unconscious: return [global_position + b * HIT_A[2], global_position + b * HIT_B[2]]
	return [global_position + b * (HIT_A[stance] + Vector3(lean * 0.08, 0, 0)), global_position + b * (HIT_B[stance] + Vector3(lean * 0.46, -absf(lean) * 0.08, 0))]

func alive() -> bool:
	return not dead

func able() -> bool:
	return not dead and not unconscious and not surrendered

# ================================================================ main tick
func _physics_process(dt: float) -> void:
	if dead: _tick_dead(dt); return
	_medical(dt)
	load_t -= dt
	if load_t <= 0.0: load_t = 1.0; load_mass = inv.mass()
	suppression = maxf(0.0, suppression - dt * 0.22); stun = maxf(0.0, stun - dt); throw_t = maxf(0.0, throw_t - dt * 1.6); gesture_t = maxf(0.0, gesture_t - dt)
	alert = maxf(0.0, alert - dt * 0.05)
	if unconscious: move = Vector2.ZERO; trigger = false; aiming = false; want_sprint = false
	if vehicle:
		anim_velocity = Vector3.ZERO; sprinting = false; lean = 0.0; stamina = minf(1.0, stamina + dt * 0.04)
	else: _locomotion(dt)
	_handling(dt)
	_run_task(dt)
	if chute: _fly_chute(dt)

func _speed_goal() -> float:
	var v := 3.9
	match stance:
		Stance.CROUCH: v = 2.7
		Stance.PRONE: v = 0.85
	if want_walk or (aiming and stance != Stance.PRONE) or task.get("slow", false): v = minf(v, 1.7)
	if sprinting: v = 6.0 if stance == Stance.STAND else 4.2
	v *= 1.0 - clampf((load_mass - 22.0) / 90.0, 0.0, 0.35)
	var leg := maxf(parts[Part.LEG_L], parts[Part.LEG_R]) * (1.0 - morphine * 0.4)
	v *= 1.0 - clampf(leg, 0.0, 1.0) * 0.6
	if stamina < 0.15: v *= 0.72 + stamina * 1.8
	if weapon and weapon.def.slot == "launcher": v *= 0.9
	return v * (1.0 + adrenaline * 0.08)

func _locomotion(dt: float) -> void:
	if _vault: _tick_vault(dt); return
	var m := move.limit_length(1.0); var leg_bad := maxf(parts[Part.LEG_L], parts[Part.LEG_R]) > 0.85
	if surrendered: m = Vector2.ZERO
	if leg_bad and stance == Stance.STAND: stance = Stance.CROUCH
	sprinting = want_sprint and m.y > 0.35 and stance != Stance.PRONE and stamina > 0.03 and not aiming and not leg_bad and not swimming and task.is_empty() and reload_t < 0.0 and suppression < 0.98
	var goal := _speed_goal(); var b := Basis(Vector3.UP, look_yaw); var wish := b * Vector3(m.x, 0, -m.y)
	if m.y < 0.0: goal *= 0.72
	elif absf(m.x) > 0.7 and not sprinting: goal *= 0.88
	# slopes: slower uphill, faster downhill
	if on_ground and wish.length() > 0.1: goal *= clampf(1.0 + _ground_n.dot(wish.normalized()) * 0.75, 0.45, 1.12)
	wish *= goal
	_exert(dt, wish.length())
	lean = C.damp(lean, lean_in * (1.0 if stance != Stance.PRONE else 0.5) if not sprinting else 0.0, 11.0, dt)
	_update_shape(dt)
	var depth := -100.0
	if Game.world: depth = Game.world.water_depth(global_position)
	if depth > 0.45 and _wet <= 0.45 and _wet > -90.0 and velocity.y < -2.0 and sim_lod == 0: Sfx.at("splash", global_position, clampf(-velocity.y * 1.2 - 8.0, -8.0, 4.0), 1.15, "", 160.0)
	_wet = depth; swimming = depth > 1.25
	if sim_lod > 0 and Game.world and not swimming:
		velocity = velocity.move_toward(wish, 22.0 * dt); var np := global_position + Vector3(velocity.x, 0, velocity.z) * dt
		np.y = Game.world.floor_at(np, global_position.y); global_position = np; velocity.y = 0.0; on_ground = true; anim_velocity = C.flat(velocity); _ground_n = Vector3.UP
		return
	if swimming:
		stance = Stance.STAND; velocity = velocity.lerp(wish.limit_length(1.5) + Vector3(0, (depth - 1.05) * 3.0, 0), 1.0 - exp(-4.0 * dt)); move_and_slide(); on_ground = false; anim_velocity = velocity
		return
	if on_ground:
		var acc := 24.0 if wish.length() > 0.1 else 30.0
		var h := Vector3(velocity.x, 0, velocity.z).move_toward(wish, acc * dt); velocity.x = h.x; velocity.z = h.z
		velocity.y = -0.5
	else:
		velocity.x = move_toward(velocity.x, wish.x, 3.0 * dt); velocity.z = move_toward(velocity.z, wish.z, 3.0 * dt)
		velocity.y -= C.GRAVITY * dt; air_t += dt; fall_v = velocity.y
		if chute == null and velocity.y < -55.0: velocity.y = -55.0
		if chute == null and not is_human and velocity.y < -11.0 and air_t > 0.9 and not unconscious and Game.world and global_position.y - Game.world.height_at(global_position.x, global_position.z) > 24.0: open_chute()
	if on_ground and stance != Stance.PRONE: _squeeze(dt)
	var before := velocity
	if on_ground and wish.length() > 0.2 and is_on_wall() and stance != Stance.PRONE: _try_step(wish, dt)
	move_and_slide()
	var was := on_ground; on_ground = is_on_floor()
	if on_ground: _ground_n = get_floor_normal()
	if on_ground and not was: _land(-fall_v)
	if not on_ground and was: air_t = 0.0; fall_v = 0.0; if velocity.y < 0.0 and velocity.y > -1.0: velocity.y = 0.0
	anim_velocity = Vector3(velocity.x, 0, velocity.z)
	if before.length() > 1.0 and get_slide_collision_count() > 0: _push_bodies(before)
	_footsteps(dt)

## Blobs are soft: they squeeze past each other in doorways instead of blocking them, and nobody stands inside anybody.
var _sq_t := 0; var _sq := Vector3.ZERO
func _squeeze(dt: float) -> void:
	_sq_t -= 1
	if _sq_t <= 0:
		_sq_t = 4 if is_human else 7; _sq = Vector3.ZERO; if Game.world == null: return
		for o in Game.world.soldiers_near(global_position, 0.82):
			if o == self or o.dead or o.unconscious or o.vehicle or o.stance == Stance.PRONE: continue
			var d := C.flat(global_position - o.global_position); var l := d.length(); if l < 0.03: d = Vector3.RIGHT.rotated(Vector3.UP, float(get_instance_id() % 63) * 0.1); l = 0.03
			_sq += d / l * (0.85 - l) * (13.0 if not is_human else (3.5 if o.side == side else 16.0))
		_sq = _sq.limit_length(3.2)
	if _sq != Vector3.ZERO: velocity += _sq * minf(1.0, dt * 14.0)

func _push_bodies(v: Vector3) -> void:
	for i in get_slide_collision_count():
		var c := get_slide_collision(i); var o := c.get_collider()
		if o is RigidBody3D and o.mass < 60.0: o.apply_central_impulse(-c.get_normal() * minf(v.length(), 4.0) * minf(o.mass, 20.0) * 0.25)

func _exert(dt: float, sp: float) -> void:
	var up := clampf(-_ground_n.dot(C.flat(velocity).normalized()) if on_ground and sp > 0.5 else 0.0, -0.3, 0.6); var w := load_mass
	if sprinting: stamina -= dt * 0.021 * (0.55 + w / 26.0) * (1.0 + maxf(up, 0.0) * 2.0)
	elif sp > 2.4: stamina -= dt * 0.0065 * clampf((w - 20.0) / 14.0 + up * 3.0, -1.6, 2.5)
	elif sp > 0.3: stamina += dt * 0.022
	else: stamina += dt * (0.040 if stance == Stance.STAND else 0.055)
	stamina = clampf(stamina + adrenaline * dt * 0.05, 0.0, 1.0 - clampf((load_mass - 45.0) / 80.0, 0.0, 0.5))
	if is_human and Game.cheats.stamina: stamina = 1.0
	if hold_breath and aiming and breath > 0.0:
		breath = maxf(0.0, breath - dt / 7.0)
		if breath <= 0.0: hold_breath = false
	else: breath = minf(1.0, breath + dt / 5.0 * (0.3 + stamina * 0.7))

func _update_shape(dt: float) -> void:
	var st := stance
	if st == _shape_st: _stance_t = minf(1.0, _stance_t + dt * 3.0); return
	# do not stand up into a ceiling
	if _shape_st > st and Game.world and sim_lod == 0:
		var h: float = [1.76, 1.30, 0.58][st]; var q := PhysicsRayQueryParameters3D.create(global_position + Vector3(0, 0.3, 0), global_position + Vector3(0, h + 0.02, 0), C.MASK_MOVE, [get_rid()])
		if not get_world_3d().direct_space_state.intersect_ray(q).is_empty(): stance = _shape_st as Stance; return
	_shape_st = st; _stance_t = 0.0
	_cap.radius = 0.30 if st != Stance.PRONE else 0.27; _cap.height = [1.76, 1.30, 0.56][st]; _shape.position.y = _cap.height * 0.5
	if rig: rig.bump(0.8 if st == Stance.STAND else -0.6)
	if randf() < 0.7: Sfx.at("rustle", global_position, -14.0)

func _try_step(wish: Vector3, dt: float) -> bool:
	var dir := wish.normalized(); var fwd := dir * maxf(wish.length() * dt, 0.09); var t := global_transform; var c := KinematicCollision3D.new()
	var up := Vector3.UP * STEP
	if test_move(t, up, c): up = c.get_travel()
	if up.y < 0.05: return false
	t.origin += up
	if test_move(t, fwd): return false
	t.origin += fwd
	if not test_move(t, Vector3.DOWN * (STEP + 0.05), c): return false
	if c.get_normal().y < 0.72: return false
	var np := t.origin + c.get_travel()
	if np.y - global_position.y < 0.02: return false
	global_position = np; return true

func _land(v: float) -> void:
	if rig: rig.bump(clampf(v * 0.35, 0.3, 4.0))
	if v > 2.0: Sfx.at("land", global_position, -8.0 if v < 6.0 else 0.0)
	if v > 9.0 and chute == null:
		var d := pow((v - 9.0) / 9.0, 1.4)
		hurt(d, Part.LEG_L if randf() < 0.5 else Part.LEG_R, null, Vector3.UP, "fall")
		if v > 14.0: hurt((v - 14.0) / 8.0, Part.BODY, null, Vector3.UP, "fall")
	if chute: drop_chute()

func _footsteps(dt: float) -> void:
	var sp := anim_velocity.length()
	if not on_ground or sp < 0.4: return
	step_acc += sp * dt; var stride := 0.75 + sp * 0.12 if stance != Stance.PRONE else 0.7
	if step_acc < stride: return
	step_acc = 0.0
	if Game.world == null or Game.world.listener_dist(global_position) > 70.0: return
	var vol := -20.0 + sp * 2.0 - (5.0 if stance == Stance.CROUCH else 0.0); var surf: String = Game.world.surface_at(global_position)
	if stance == Stance.PRONE: Sfx.at("crawl", global_position, -20.0)
	else: Sfx.at({"road": "concrete", "sand": "dirt", "field": "dirt", "forest": "grass", "rock": "gravel"}.get(surf, surf), global_position, vol, randf_range(0.94, 1.06), "footsteps")

## Rough noise radius in metres, used by AI hearing.
func noise_radius() -> float:
	if vehicle: return 0.0
	var sp := anim_velocity.length()
	return sp * (5.0 if stance == Stance.STAND else 2.4) if on_ground else 6.0

# ---------------------------------------------------------------- vaulting
func try_vault() -> void:
	if vehicle or _vault or stance == Stance.PRONE or not on_ground or not able(): 
		if stance == Stance.PRONE and able() and vehicle == null: stance = Stance.CROUCH
		return
	var sp := get_world_3d().direct_space_state; var f := Basis(Vector3.UP, look_yaw) * Vector3.FORWARD; var best := Vector3.INF
	for d: float in [0.55, 0.75, 1.0]:
		var p := global_position + f * d; var q := PhysicsRayQueryParameters3D.create(p + Vector3(0, 2.15, 0), p + Vector3(0, 0.30, 0), C.MASK_MOVE, [get_rid()]); var h := sp.intersect_ray(q)
		if h.is_empty() or h.normal.y < 0.6: continue
		best = h.position; break
	if best == Vector3.INF:
		if stamina > 0.05: velocity.y = 3.3; on_ground = false; stamina -= 0.03; fall_v = 0.0; global_position.y += 0.03; if rig: rig.bump(-2.0)
		return
	var rise := best.y - global_position.y
	if rise > 1.72: return
	# landing: far side of a thin obstacle or on top of it
	var land := best + f * 0.12; var far := global_position + f * 1.55; var q2 := PhysicsRayQueryParameters3D.create(far + Vector3(0, rise + 0.5, 0), far + Vector3(0, -1.6, 0), C.MASK_MOVE, [get_rid()]); var h2 := sp.intersect_ray(q2)
	if not h2.is_empty() and h2.position.y < best.y - 0.3: land = h2.position
	var chk := PhysicsShapeQueryParameters3D.new(); var cs := CapsuleShape3D.new(); cs.radius = 0.26; cs.height = 1.1; chk.shape = cs; chk.transform.origin = land + Vector3(0, 0.62, 0); chk.collision_mask = C.MASK_MOVE; chk.exclude = [get_rid()]
	if not sp.intersect_shape(chk, 1).is_empty(): return
	_vault = [global_position, Vector3(best.x, best.y + 0.06, best.z), land, 0.42 + rise * 0.32]; _vault_t = 0.0; vaulting = true; stamina = maxf(0.0, stamina - 0.03 - rise * 0.03); Sfx.at("vault", global_position, -8.0)

func _tick_vault(dt: float) -> void:
	_vault_t += dt / _vault[3]; var t := clampf(_vault_t, 0.0, 1.0); var a: Vector3 = _vault[0]; var b: Vector3 = _vault[1]; var c: Vector3 = _vault[2]
	var p: Vector3
	if t < 0.5: var k := t * 2.0; p = Vector3(lerpf(a.x, b.x, k * k), lerpf(a.y, b.y, sin(k * PI * 0.5)), lerpf(a.z, b.z, k * k))
	else: var k := (t - 0.5) * 2.0; p = Vector3(lerpf(b.x, c.x, k), lerpf(b.y, c.y, k * k), lerpf(b.z, c.z, k))
	global_position = p; anim_velocity = C.flat(c - a) * 1.4; velocity = C.flat(c - a).normalized() * 2.0; on_ground = true
	if t >= 1.0: _vault = []; vaulting = false; velocity.y = 0.0; if rig: rig.bump(1.2)

# ================================================================ weapons
func select_best_weapon() -> void:
	select("primary" if inv.primary else ("handgun" if inv.handgun else ("launcher" if inv.launcher else "")), true)

func select(slot: String, instant := false) -> void:
	if slot != "" and inv.get(slot) == null: return
	if reload_t >= 0.0: _cancel_reload()
	if instant or rig == null:
		weapon_slot = slot; weapon = inv.get(slot) if slot != "" else null; next_slot = ""; swap_t = 0.0; hands_state = "weapon" if weapon else "none"
		if rig: rig.set_weapon(weapon)
		weapon_changed.emit(); return
	if slot == weapon_slot and next_slot == "": return
	next_slot = slot if slot != "" else "-"; swap_t = 0.75 if slot != "launcher" and weapon_slot != "launcher" else 1.25; lowered = true
	Sfx.at("rustle", global_position, -12.0)

## Re-equip after the inventory changed under us (looting, dropping).
func refresh_weapon() -> void:
	if weapon_slot != "" and inv.get(weapon_slot) == null: select_best_weapon()
	elif weapon_slot == "" or inv.get(weapon_slot) != weapon: select_best_weapon()
	elif rig: rig.set_weapon(weapon)
	if rig: rig.refresh_gear()

func aim_basis() -> Basis:
	var b := look_basis() * Basis.from_euler(Vector3(sway.y, sway.x, 0))
	return b if vehicle == null else global_basis * b

func muzzle_point() -> Vector3:
	var off := Vector3(0.11, -0.10, -0.95)
	if rig and rig.weapon and rig.w_marks.has("muzzle"): off = rig.weapon_aim_xform() * (rig.w_marks["muzzle"] as Transform3D).origin
	return eye_pos() + aim_basis() * off

func can_fire() -> bool:
	return weapon != null and hands_state == "weapon" and able() and swap_t <= 0.0 and reload_t < 0.0 and not sprinting and not vaulting and task.is_empty() and wall_block < 0.7 and not lowered

func _handling(dt: float) -> void:
	# swapping
	if swap_t > 0.0:
		swap_t -= dt
		if next_slot != "" and swap_t < 0.4:
			weapon_slot = "" if next_slot == "-" else next_slot; weapon = inv.get(weapon_slot) if weapon_slot != "" else null; next_slot = ""; hands_state = "weapon" if weapon else "none"
			if rig: rig.set_weapon(weapon)
			weapon_changed.emit()
		if swap_t <= 0.0: lowered = false
	# recoil: kick now, part of it comes back
	if recoil.length_squared() > 1e-9:
		var k := 1.0 - exp(-32.0 * dt); var d := recoil * k; look_pitch += d.y; look_yaw += d.x; recoil -= d; recoil_back += d * 0.42
	if recoil_back.length_squared() > 1e-9 and Game.time - last_shot > 0.06:
		var d := recoil_back * (1.0 - exp(-7.0 * dt)); look_pitch -= d.y; look_yaw -= d.x; recoil_back -= d
	look_pitch = clampf(look_pitch, -1.45, 1.45)
	inertia = inertia * exp(-9.0 * dt); inertia = inertia.limit_length(0.16)
	_update_sway()
	cycle_t = minf(1.0, cycle_t + dt * (1.0 / maxf(0.3, weapon.interval()) if weapon else 1.0))
	if weapon and hands_state == "weapon" and vehicle == null and is_human: _check_wall(dt)
	else: wall_block = 0.0
	if ugl_reload_t > 0.0:
		ugl_reload_t -= dt
		if ugl_reload_t <= 0.0 and weapon and inv.remove("m_40") > 0: weapon.ugl_loaded = true; Sfx.at("mag_in", global_position, -10.0)
	if reload_t >= 0.0:
		var prev := reload_t; reload_t += dt * (0.8 if stamina < 0.2 else 1.0) * (1.0 - 0.45 * maxf(parts[Part.ARM_L], parts[Part.ARM_R])); var dur := reload_dur
		for m: Array in _reload_steps(): if prev / dur < m[0] and reload_t / dur >= m[0]: Sfx.at(m[1], global_position, -8.0)
		if reload_t >= dur: _finish_reload()
	_lock_on(dt)
	if weapon == null or hands_state != "weapon": latched = trigger; return
	if not trigger: latched = false
	elif can_fire() and Game.time >= weapon.next_fire:
		var md := weapon.mode()
		if md == "auto" or not latched: latched = true; _fire(md)

func _update_sway() -> void:
	var t := Game.time + rand_off; var a: float = 0.42 * [1.0, 0.62, 0.30][stance]; var m := weapon.mass() if weapon else 2.0
	if vehicle: a *= 0.8
	a *= 0.72 + m / 13.0
	var tired := 1.0 - stamina; a *= 1.0 + 2.6 * tired * sqrt(tired)
	a *= 1.0 + clampf(load_mass / 55.0, 0.0, 1.2) * 0.5
	a *= 1.0 + 2.2 * maxf(parts[Part.ARM_L], parts[Part.ARM_R]) + pain * (1.0 - morphine) * 1.2 + suppression * 1.5 + stun * 0.5
	if weapon and weapon.attachments.get("under", "") == "foregrip": a *= 0.92
	if braced: a *= 0.13
	if hold_breath and aiming and breath > 0.0: a *= 0.16
	elif aiming: a *= 0.85
	if anim_velocity.length() > 0.5: a *= 1.5 + anim_velocity.length() * 0.35
	var br: float = sin(t * (1.5 + 3.2 * tired)) * (0.10 + 0.85 * tired) * (0.12 if hold_breath or braced else 1.0) * [1.0, 0.8, 0.45][stance]
	var x := a * (0.55 * sin(t * 0.83) + 0.30 * sin(t * 1.71 + 1.3) + 0.15 * sin(t * 3.9 + 4.0)); var y := a * (0.5 * sin(t * 0.97 + 2.1) + 0.3 * sin(t * 2.03 + 0.4) + 0.12 * sin(t * 4.3)) + br * 0.35
	sway = Vector2(deg_to_rad(x), deg_to_rad(y))

func _check_wall(dt: float) -> void:
	var len := 0.95
	if rig and rig.w_marks.has("muzzle"): len = -(rig.weapon_aim_xform() * (rig.w_marks["muzzle"] as Transform3D).origin).z + 0.02
	var e := eye_pos(); var q := PhysicsRayQueryParameters3D.create(e, e + look_dir() * len, C.L_WORLD | C.L_VEHICLE | C.L_ITEM, [get_rid()]); var h := get_world_3d().direct_space_state.intersect_ray(q)
	var goal := 0.0 if h.is_empty() or braced else clampf((len - e.distance_to(h.position)) / 0.30, 0.0, 1.0)
	wall_block = C.damp(wall_block, goal, 14.0, dt)

## Can the weapon rest on something (or bipod on the ground)?
func can_brace() -> bool:
	if weapon == null or vehicle: return false
	if stance == Stance.PRONE: return true
	var e := eye_pos(); var f := look_dir(); f.y = 0; f = f.normalized(); var a := e + f * 0.75
	return not get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(a, a + Vector3(0, -0.42, 0), C.MASK_MOVE, [get_rid()])).is_empty()

func _fire(md: String) -> void:
	if md == "ugl": _fire_ugl(); return
	if weapon.rounds <= 0:
		Sfx.at("dryfire", global_position, -6.0); latched = true; weapon.next_fire = Game.time + 0.25
		if is_human and Game.settings.difficulty < 2 or not is_human: start_reload()
		return
	if md == "lock" and (lock_target == null or lock_t < float(weapon.def.lock_time)): latched = true; return
	var am := weapon.ammo(); var b := aim_basis(); var from := muzzle_point(); var up := b.y; var dir := -b.z
	if weapon.def.slot != "launcher" or md == "single":
		var z := Ballistics.zero_angle(weapon.ammo_id(), weapon.velocity(), weapon.zero(), 0.06 if weapon.def.slot != "launcher" else 0.10); dir = dir.rotated(b.x, z)
	var d := weapon.def; weapon.next_fire = Game.time + weapon.interval(); weapon.rounds -= 0 if is_human and Game.cheats.ammo else 1; weapon.shots += 1; last_shot = Game.time; cycle_t = 0.0
	var spread := deg_to_rad(float(d.moa) / 60.0) * (1.0 if aiming or not is_human else 2.2)
	var tr_every: int = DB.MAGS[weapon.mag_id][5]; var tracer := tr_every > 0 and weapon.shots % tr_every == 0
	for i in int(am.get("pellets", 1)):
		var sp := spread + deg_to_rad(float(am.get("spread", 0.0))) ; var dd := (dir + b.x * C.gauss() * sp * 0.5 + up * C.gauss() * sp * 0.5).normalized()
		Ballistics.fire({"ammo": weapon.ammo_id(), "pos": from, "dir": dd, "v": weapon.velocity(), "by": self, "tracer": tracer, "inherit": vehicle.linear_velocity if vehicle and vehicle is RigidBody3D else Vector3.ZERO, "target": lock_target if md == "lock" else null, "weapon": d.name})
	var snd: String = d.snd; var quiet := weapon.suppressed()
	Sfx.gunshot(snd, from, quiet, self)
	Fx.muzzle(from, dir, 0.35 if quiet else (1.0 if d.slot != "launcher" else 2.4), self)
	if d.has("backblast"): _backblast(from, dir, d.backblast)
	if rig: rig.fire_kick(1.0 if d.slot != "launcher" else 0.3); if d.get("eject", "") != "" and Game.world and Game.world.listener_dist(from) < 30.0: Fx.casing(rig, d.eject)
	if Game.world: Game.world.noise(from, 90.0 if quiet else 900.0, self)
	# recoil
	var r: Array = d.recoil; var k: float = 1.0 * [1.0, 0.86, 0.62][stance] * (0.30 if braced else 1.0) * DB.ATTACH.get(weapon.attachments.get("under", ""), {}).get("recoil", 1.0) * (1.0 + (1.0 - stamina) * 0.35)
	if is_human: recoil += Vector2(deg_to_rad(randf_range(-1.0, 1.0) * r[1]), deg_to_rad(r[0] * randf_range(0.85, 1.15))) * k
	else: recoil += Vector2(deg_to_rad(randf_range(-1.0, 1.0) * r[1]), deg_to_rad(r[0] * 0.35)) * k
	if md == "lock": lock_target = null; lock_t = 0.0
	fired.emit(weapon)
	if d.get("disposable", false) and not inv.has("m_law"):
		inv.launcher = null; get_tree().create_timer(0.8).timeout.connect(func() -> void: if not dead: select_best_weapon()); return
	if md in ["bolt", "pump"] and weapon.rounds > 0: get_tree().create_timer(0.35).timeout.connect(func() -> void: Sfx.at("bolt_action" if md == "bolt" else "pump", global_position, -8.0))
	if weapon.def.slot == "launcher" and rig: rig.set_weapon(weapon)

func _fire_ugl() -> void:
	latched = true
	if not weapon.ugl_loaded:
		if ugl_reload_t <= 0.0 and inv.has("m_40"): ugl_reload_t = 2.4; Sfx.at("mag_out", global_position, -8.0)
		return
	var b := aim_basis(); weapon.ugl_loaded = false; weapon.next_fire = Game.time + 0.6; last_shot = Game.time
	var from := muzzle_point() - b.y * 0.06; var z := Ballistics.zero_angle("40g", 78.0, 100.0, 0.1)
	Ballistics.fire({"ammo": "40g", "pos": from, "dir": (-b.z).rotated(b.x, z), "v": 78.0, "by": self, "weapon": "40 mm GL"})
	Sfx.gunshot("ugl_40", from, false, self); Fx.muzzle(from, -b.z, 0.6, self); recoil += Vector2(0, deg_to_rad(1.2)); if rig: rig.fire_kick(1.2)
	if Game.world: Game.world.noise(from, 350.0, self)
	if inv.has("m_40"): ugl_reload_t = 2.6
	fired.emit(weapon)

func _backblast(from: Vector3, dir: Vector3, reach: float) -> void:
	Fx.backblast(eye_pos() - dir * 0.6, -dir)
	if Game.world == null: return
	for o: Soldier in Game.world.soldiers_near(eye_pos() - dir * reach * 0.4, reach * 0.6):
		if o == self or o.vehicle: continue
		var d := o.center() - eye_pos(); var dist := d.length()
		if dist < reach and d.normalized().dot(-dir) > 0.86: o.hurt(clampf(1.3 - dist / reach * 1.3, 0.1, 1.2), Part.BODY, self, -dir, "blast")

## What a reload sounds like, step by step: [share of the time, sound].
func _reload_steps() -> Array:
	if weapon.def.get("belt", false): return [[0.14, "mag_out"], [0.50, "belt_reload"], [0.86, "bolt"]]
	if weapon.def.slot == "launcher": return [[0.12, "rustle"], [0.38, "launcher_reload"]]
	if weapon.def.get("snd", "") == "shotgun": return [[0.12, "shell_insert"], [0.26, "shell_insert"], [0.40, "shell_insert"], [0.54, "shell_insert"], [0.68, "shell_insert"], [0.86, "pump"]]
	return [[0.18, "mag_out"], [0.62, "mag_in"], [0.82, "bolt_action" if weapon.mode() == "bolt" else ("slide" if weapon.def.slot == "handgun" else "bolt")]]

## Lock-on seekers of shoulder-fired missiles. The AI sets lock_target itself, the player looks at things.
func _lock_on(dt: float) -> void:
	if not is_instance_valid(lock_target): lock_target = null
	if weapon == null or weapon.mode() != "lock" or not aiming or weapon.rounds <= 0:
		lock_t = maxf(0.0, lock_t - dt * 2.0)
		if lock_t <= 0.0 and is_human: lock_target = null
	else:
		if is_human:
			var t: Node3D = Game.world.find_lock(eye_pos(), look_dir(), weapon.def.lock, 3.5 if lock_target == null else 6.0, 2500.0 if weapon.def.lock == "ground" else 4000.0, side) if Game.world else null
			if t != lock_target: lock_target = t; lock_t = 0.0
		if lock_target: lock_t = minf(lock_t + dt, 9.0)

func start_reload(prefer := "") -> bool:
	if weapon == null or reload_t >= 0.0 or not able() or swap_t > 0.0 or hands_state != "weapon": return false
	if weapon.mode() == "ugl":
		if not weapon.ugl_loaded and ugl_reload_t <= 0.0 and inv.has("m_40"): ugl_reload_t = 2.4; return true
		return false
	if weapon.def.get("disposable", false) and (weapon.rounds > 0 or not inv.has("m_law")): return false
	if weapon.rounds >= weapon.mag_size() and prefer == "" and weapon.mag_id != "": return false
	var m := inv.take_mag(weapon, prefer)
	if m.is_empty(): return false
	reload_mag = m; reload_t = 0.0; reload_dur = weapon.reload_time() * (1.0 + 0.35 * maxf(parts[Part.ARM_L], parts[Part.ARM_R])) * (0.92 if weapon.rounds > 0 else 1.0)
	return true

func _finish_reload() -> void:
	reload_t = -1.0
	if weapon == null: return
	if weapon.rounds > 0 and weapon.mag_id != "": inv.add(weapon.mag_id, 1, weapon.rounds)
	weapon.mag_id = reload_mag.id; weapon.rounds = reload_mag.ammo; reload_mag = {}
	if weapon.def.slot == "launcher" and rig: rig.set_weapon(weapon)
	weapon_changed.emit()

func _cancel_reload() -> void:
	if reload_t < 0.0: return
	reload_t = -1.0
	if not reload_mag.is_empty(): inv.add(reload_mag.id, 1, reload_mag.ammo); reload_mag = {}

func reload_phase() -> float:
	return clampf(reload_t / reload_dur, 0.0, 1.0) if reload_t >= 0.0 else -1.0

func cycle_phase() -> float:
	return clampf((cycle_t - 0.25) / 0.6, 0.0, 1.0)

# ---------------------------------------------------------------- grenades and placeables
func next_grenade() -> void:
	var t := inv.throwables()
	if t.is_empty(): nade_id = ""; return
	nade_id = t[(t.find(nade_id) + 1) % t.size()]

func throw_velocity(power := 1.0) -> Vector3:
	var d := look_dir(); var k := lerpf(6.0, 17.0, clampf(power, 0.0, 1.0)) * (0.8 if stance == Stance.PRONE else 1.0)
	return (d + Vector3.UP * 0.16).normalized() * k + velocity * 0.5

func throw_grenade(power := 1.0, vel := Vector3.INF) -> bool:
	if not able() or vehicle: return false
	if nade_id == "" or not inv.has(nade_id): next_grenade()
	if nade_id == "" or throw_t > 0.0: return false
	inv.remove(nade_id); throw_t = 1.0; var id := nade_id; var v := vel if vel != Vector3.INF else throw_velocity(power)
	if reload_t >= 0.0: _cancel_reload()
	Sfx.at("grenade_pin", global_position, -10.0)
	var rel := func() -> void:
		if dead: return
		var g := Grenade.new(); g.setup(id, self); get_parent().add_child(g) if not vehicle else Game.world.add_child(g)
		g.global_position = eye_pos() + Basis(Vector3.UP, look_yaw) * Vector3(0.22, 0.12, -0.28); g.linear_velocity = v; g.angular_velocity = Vector3(randf(), randf(), randf()) * 9.0; Sfx.at("throw", global_position, -10.0)
	hide_weapon = true; get_tree().create_timer(0.28).timeout.connect(rel); get_tree().create_timer(0.62).timeout.connect(func() -> void: hide_weapon = false)
	return true

# ================================================================ timed actions
func start_task(label: String, dur: float, cb: Callable, opts := {}) -> void:
	cancel_task(); if reload_t >= 0.0: _cancel_reload()
	task = {"label": label, "t": 0.0, "dur": dur, "cb": cb, "slow": true, "still": opts.get("still", false), "pos": global_position, "check": opts.get("check", Callable()), "on": opts.get("on"), "tied": opts.has("on")}
	if opts.has("sound"): Sfx.at(opts.sound, global_position, -6.0)
	if hands_state == "weapon" and vehicle == null: hands_state = "work"

func cancel_task() -> void:
	if task.is_empty(): return
	task = {}; _hands_back()

func _hands_back() -> void:
	if hands_state == "work": hands_state = "weapon" if weapon else "none"

func _run_task(dt: float) -> void:
	if task.is_empty(): return
	if task.tied and not is_instance_valid(task.on): cancel_task(); return            # what he worked on is gone
	if not able() or (task.still and vehicle == null and C.flat(global_position - task.pos).length() > 1.4) or (task.check.is_valid() and not task.check.call()): cancel_task(); return
	task.t += dt
	if task.t >= task.dur:
		var cb: Callable = task.cb; task = {}; _hands_back()
		if cb.is_valid(): cb.call()

# ================================================================ damage and medicine
func bleed_rate() -> float:
	var r := 0.0
	for i in 6: if tourniquet[i] == 0: r += bleeding[i]
	return r

func _medical(dt: float) -> void:
	var r := bleed_rate()
	if r > 0.0:
		blood -= r * dt * (0.55 if unconscious else 1.0)
		for i in 6: if bleeding[i] > 0.0: bleeding[i] = maxf(0.0, bleeding[i] - dt * 0.00003)
	elif blood < 1.0: blood = minf(1.0, blood + dt * 0.0008)
	pain = maxf(0.0, pain - dt * (0.006 + morphine * 0.05)); morphine = maxf(0.0, morphine - dt * 0.004); adrenaline = maxf(0.0, adrenaline - dt * 0.015)
	for i in 6: if tourniquet[i] == 1: pain = minf(0.6, pain + dt * 0.004)
	if blood <= 0.42: die(last_hurt_by, "bled out"); return
	if not unconscious and (blood < 0.58 or pain > 1.35): knock_out(14.0)
	elif unconscious:
		wake_t -= dt * (2.5 if adrenaline > 0.3 else 1.0)
		if wake_t <= 0.0 and blood > 0.6: unconscious = false; pain = minf(pain, 0.7); stance = Stance.PRONE; hands_state = "weapon" if weapon and vehicle == null else hands_state

func knock_out(t: float) -> void:
	if dead: return
	if not unconscious: Sfx.voice(self, "hurt"); _cancel_reload(); cancel_task()
	unconscious = true; wake_t = maxf(wake_t, t); trigger = false; aiming = false
	if vehicle == null: stance = Stance.PRONE

func armor_at(zone: int, frontal: bool) -> float:
	if zone == Part.HEAD: return DB.GEAR.get(inv.helmet, {}).get("armor", 0.0)
	if zone == Part.BODY: return float(DB.GEAR.get(inv.vest, {}).get("armor", 0.0)) * (1.0 if frontal else 0.85)
	return 0.0

func hurt(amount: float, part: int, by: Soldier, dir := Vector3.ZERO, kind := "bullet") -> void:
	if dead or amount <= 0.0: return
	if is_human and Game.away: return
	if is_human and Game.cheats.god: damaged.emit(minf(amount, 0.1), part, by, dir); return
	if is_human: amount *= [0.45, 0.65, 0.85, 1.0][clampi(Game.settings.difficulty, 0, 3)]
	parts[part] = minf(parts[part] + amount, 2.0); last_hurt = Game.time
	if by: last_hurt_by = by
	var flow: float = amount * [0.016, 0.018, 0.010, 0.010, 0.013, 0.013][part]
	if kind in ["fall", "crash", "blast"]: flow *= 0.35
	bleeding[part] = minf(bleeding[part] + flow, 0.05); pain = minf(pain + amount * [0.8, 0.7, 0.5, 0.5, 0.55, 0.55][part], 1.6); suppression = minf(1.0, suppression + 0.25 + amount * 0.5)
	if rig: rig.bump(clampf(amount * 4.0, 0.5, 4.0))
	if swap_t <= 0.0 and amount > 0.3: _cancel_reload()
	damaged.emit(amount, part, by, dir)
	if Game.world: Game.world.on_hurt(self, by, amount)
	var lethal := parts[Part.HEAD] >= 1.0 or parts[Part.BODY] >= 1.0
	if lethal:
		# a solid but not catastrophic belly hit usually leaves a blob on the floor rather than dead
		if part == Part.BODY and parts[part] < 1.35 and randf() < 0.45 and not unconscious: knock_out(randf_range(20, 45)); return
		die(by, kind, dir * minf(amount, 2.0)); return
	if amount > 0.55 and part == Part.BODY and randf() < 0.35: knock_out(randf_range(8, 20))
	elif Game.time > _voice_t: _voice_t = Game.time + 1.2; Sfx.voice(self, "hurt")

func suppress(v: float, _from := Vector3.ZERO) -> void:
	suppression = minf(1.0, suppression + v * (1.0 - 0.45 * skill if not is_human else 1.0)); alert = 1.0

func die(by: Soldier, _how := "", push := Vector3.ZERO) -> void:
	if dead: return
	dead = true; unconscious = true; trigger = false; aiming = false; cancel_task(); _cancel_reload(); Sfx.voice(self, "death")
	collision_layer = 0; collision_mask = 0; _shape.set_deferred("disabled", true); if _light: _light.queue_free(); _light = null
	drop_chute()
	if by and by != self: by.kills += 1
	if Game.world: Game.world.on_death(self, by)
	died.emit(self, by)
	if vehicle == null: _start_ragdoll(push)

func _start_ragdoll(push := Vector3.ZERO) -> void:
	if ragdoll_body or not is_inside_tree(): return
	var g := RigidBody3D.new(); g.mass = 60.0; g.collision_layer = C.L_DEBRIS; g.collision_mask = C.MASK_MOVE; g.angular_damp = 2.6; g.linear_damp = 0.25; g.can_sleep = true
	var pm := PhysicsMaterial.new(); pm.friction = 0.9; pm.bounce = 0.32; g.physics_material_override = pm
	var cs := CollisionShape3D.new(); var cp := CapsuleShape3D.new(); cp.radius = 0.25; cp.height = 1.42; cs.shape = cp; g.add_child(cs)
	get_parent().add_child(g); var seg := [HIT_A[stance], HIT_B[stance]]; var b := Basis(Vector3.UP, look_yaw); var a := global_position + b * (seg[0] as Vector3); var c := global_position + b * (seg[1] as Vector3)
	var up := (c - a).normalized(); var bz := (b * Vector3.BACK); var bx := up.cross(bz).normalized(); if bx.length() < 0.1: bx = b.x
	g.global_transform = Transform3D(Basis(bx, up, bx.cross(up)).orthonormalized(), (a + c) * 0.5 + Vector3(0, 0.12, 0)); g.linear_velocity = velocity * 0.8 + push * 2.2 + Vector3(0, 0.8, 0); g.angular_velocity = (push.cross(Vector3.UP) * -1.6 + bx * randf_range(-2.5, 2.5)).limit_length(7.0)
	g.set_meta("soldier", self); ragdoll_body = g; ragdoll_floor = global_position.y; rig.start_ragdoll()

func _tick_dead(_dt: float) -> void:
	if ragdoll_body == null: return
	var g := ragdoll_body.global_transform
	# model origin sits 1.08 below the capsule centre (pelvis .36 .. crown 1.80)
	global_position = g * Vector3(0, -1.06, 0); rig.top_level = true; rig.global_transform = Transform3D(g.basis, global_position); ragdoll_floor = g.origin.y - 0.30
	if ragdoll_body.sleeping and not has_meta("rest"):
		set_meta("rest", true); if Game.world: ragdoll_floor = minf(ragdoll_floor, g.origin.y - 0.22)

func push_ragdoll(impulse: Vector3, at := Vector3.ZERO) -> void:
	if ragdoll_body: ragdoll_body.sleeping = false; ragdoll_body.apply_impulse(impulse.limit_length(420.0), at)

# ---------------------------------------------------------------- treatment. `who` may be self.
func needs_care() -> bool:
	return bleed_rate() > 0.0004 or blood < 0.8 or pain > 0.5 or unconscious

func worst_wound() -> int:
	var b := -1; var v := 0.0002
	for i in 6: if tourniquet[i] == 0 and bleeding[i] > v: v = bleeding[i]; b = i
	return b

func treat(who: Soldier, how: String, done := Callable()) -> bool:
	if not able() or who.dead: return false
	var med := 0.65 if role == "medic" else 1.0; var me := who == self; var near := func() -> bool: return is_instance_valid(who) and not who.dead and (me or who.global_position.distance_to(global_position) < 3.2)
	var fin := func(f: Callable) -> Callable: return func() -> void: f.call(); if done.is_valid(): done.call()
	match how:
		"bandage":
			if not inv.has("item_bandage"): return false
			start_task("Bandaging" + ("" if me else " " + who.display_name), (3.4 if me else 2.6) * med, fin.call(func() -> void:
				if inv.remove("item_bandage") > 0: who.apply_bandage()), {"on": who, "check": near, "sound": "bandage", "still": true})
		"tourniquet":
			if not inv.has("item_tourniquet"): return false
			start_task("Applying tourniquet", 2.2 * med, fin.call(func() -> void: if inv.remove("item_tourniquet") > 0: who.apply_tourniquet()), {"on": who, "check": near, "sound": "tourniquet"})
		"morphine":
			if not inv.has("item_morphine"): return false
			start_task("Injecting morphine", 1.8 * med, fin.call(func() -> void: if inv.remove("item_morphine") > 0: who.morphine = 1.0; who.pain *= 0.4), {"on": who, "check": near, "sound": "injection"})
		"epinephrine":
			if not inv.has("item_epinephrine"): return false
			start_task("Injecting epinephrine", 1.8 * med, fin.call(func() -> void: if inv.remove("item_epinephrine") > 0: who.adrenaline = 1.0; who.wake_t = minf(who.wake_t, 1.5); who.stamina = 1.0; who.blood = maxf(who.blood, 0.62)), {"on": who, "check": near, "sound": "injection"})
		"bloodbag":
			if not inv.has("item_bloodbag"): return false
			start_task("Topping up goo", 7.0 * med, fin.call(func() -> void: if inv.remove("item_bloodbag") > 0: who.blood = minf(1.0, who.blood + 0.4)), {"on": who, "check": near, "still": true})
		"medkit":
			if not inv.has("item_medkit"): return false
			start_task("Full treatment", 9.0 * med, fin.call(func() -> void: who.full_heal(false)), {"on": who, "check": near, "still": true, "sound": "bandage"})
		"revive":
			start_task("Slapping " + who.display_name + " awake", 5.0 * med, fin.call(func() -> void:
				if who.worst_wound() >= 0 and inv.remove("item_bandage") > 0: who.apply_bandage()
				who.wake_t = 0.0; who.blood = maxf(who.blood, 0.63); who.pain = minf(who.pain, 0.9)), {"on": who, "check": near, "still": true})
		_: return false
	return true

func apply_bandage() -> void:
	var w := worst_wound()
	if w >= 0:
		bleeding[w] = maxf(0.0, bleeding[w] - 0.0095); parts[w] = maxf(0.0, parts[w] - 0.25)
		if bleeding[w] < 0.0012: bleeding[w] = 0.0
		return
	for i in 6:                                         # everything open is tied off: patch those next
		if tourniquet[i] == 1:
			bleeding[i] = maxf(0.0, bleeding[i] - 0.0095)
			if bleeding[i] <= 0.0012: bleeding[i] = 0.0; tourniquet[i] = 0
			return

func apply_tourniquet() -> void:
	var b := -1; var v := 0.0
	for i in [2, 3, 4, 5]: if tourniquet[i] == 0 and bleeding[i] > v: v = bleeding[i]; b = i
	if b >= 0: tourniquet[b] = 1

func full_heal(total := true) -> void:
	for i in 6: parts[i] = 0.0 if total else minf(parts[i], 0.15); bleeding[i] = 0.0; tourniquet[i] = 0
	pain = 0.0; if total: blood = 1.0; stamina = 1.0; unconscious = false; wake_t = 0.0; suppression = 0.0
	else: blood = maxf(blood, 0.7); wake_t = minf(wake_t, 1.0)

func health_word() -> String:
	if dead: return "dead"
	if unconscious: return "unconscious"
	if blood < 0.72: return "critical"
	if bleed_rate() > 0.004: return "bleeding badly"
	if bleed_rate() > 0.0: return "bleeding"
	var m := 0.0; for p in parts: m = maxf(m, p)
	return "wounded" if m > 0.3 else "healthy"

# ================================================================ seats
func enter_vehicle(v: Node3D, idx: int) -> void:
	cancel_task(); _cancel_reload(); _vault = []; vaulting = false; stance = Stance.STAND; vehicle = v; seat_idx = idx; velocity = Vector3.ZERO; collision_layer = 0; collision_mask = 0; _shape.disabled = true; braced = false
	var seat: Dictionary = v.def.seats[idx]; seat_pose = "stand" if seat.get("stand", false) else "sit"
	var node: Node3D = v.seat_node(idx); reparent(node, false); transform = Transform3D.IDENTITY; reset_physics_interpolation()
	look_yaw = 0.0; look_pitch = 0.0; aiming = false; trigger = false; latched = true; _seat_hands(); seat_rise = 1.32
	if seat_pose == "stand" and v.turret_of(idx) and v.turret_of(idx).iron: seat_rise = clampf((node.global_transform.affine_inverse() * v.turret_of(idx).iron.global_position).y + 0.07, 1.2, 1.62)          # tall enough to look over the gun
	if rig: rig.visible = seat.open or not v.def.get("closed_body", true); rig.set_weapon(weapon); rig.yaw = 0.0

func _seat_hands() -> void:
	if vehicle == null: hands_state = "weapon" if weapon else "none"; return
	match vehicle.def.seats[seat_idx].role:
		"driver", "copilot": hands_state = "steer"
		"gunner", "commander": hands_state = "gun" if vehicle.def.seats[seat_idx].turret >= 0 else "none"
		_: hands_state = "weapon" if weapon and vehicle.def.seats[seat_idx].get("ffv", false) else "none"

func leave_vehicle(silent := false, at := Vector3.INF) -> void:
	if vehicle == null: return
	var v := vehicle; var vel: Vector3 = v.linear_velocity if v is RigidBody3D else Vector3.ZERO; var yaw := C.yaw_of(global_basis * C.dir_from(look_yaw, 0.0))
	var p: Vector3 = at if at != Vector3.INF else v.exit_point(seat_idx)
	if v.has_method("unseat"): v.unseat(self)
	vehicle = null; seat_idx = -1; seat_pose = ""
	reparent(Game.world.units if Game.world else get_tree().current_scene, false)
	global_transform = Transform3D(Basis(), p); reset_physics_interpolation(); look_yaw = yaw; look_pitch = 0.0; velocity = vel
	on_ground = false; fall_v = 0.0
	if rig: rig.visible = true; rig.yaw = yaw; rig.set_weapon(weapon)
	if dead: _start_ragdoll(vel * 0.3)
	else:
		collision_layer = C.L_CHAR; collision_mask = C.MASK_MOVE; _shape.disabled = false; hands_state = "weapon" if weapon else "none"
		if vel.length() > 8.0 and v.get("kind") != "heli" and v.get("kind") != "plane": hurt((vel.length() - 7.0) / 22.0, Part.LEG_L, null, Vector3.UP, "fall")
	if not silent: left_seat.emit()

# ================================================================ parachute
func open_chute() -> void:
	if chute or on_ground or vehicle or dead: return
	chute = DB.model("res://assets/models/gear/parachute.glb", palette); var c := MeshInstance3D.new(); var m := SphereMesh.new(); m.radius = 3.1; m.height = 3.4; m.is_hemisphere = true; c.mesh = m; c.position.y = 6.2; c.material_override = MatLib.get_mat("canvas", palette)
	chute.queue_free(); chute = Node3D.new(); chute.add_child(c); add_child(chute); Sfx.at("parachute_open", global_position)
	for i in 6:
		var l := MeshInstance3D.new(); var cy := CylinderMesh.new(); cy.top_radius = 0.008; cy.bottom_radius = 0.008; cy.height = 5.4; l.mesh = cy; var a := TAU * i / 6.0; var top := Vector3(cos(a) * 3.0, 6.2, sin(a) * 3.0); var bot := Vector3(0, 1.3, 0)
		l.transform = Transform3D(Basis(Quaternion(Vector3.UP, (top - bot).normalized())), (top + bot) * 0.5); l.material_override = MatLib.get_mat("canvas", palette); chute.add_child(l)

func _fly_chute(dt: float) -> void:
	velocity.y = move_toward(velocity.y, -5.0, 40.0 * dt); fall_v = velocity.y; var w := Basis(Vector3.UP, look_yaw) * Vector3(move.x * 3.0, 0, -4.0 - move.y * 4.0)
	velocity.x = lerpf(velocity.x, w.x, dt); velocity.z = lerpf(velocity.z, w.z, dt)

func drop_chute() -> void:
	if chute: chute.queue_free(); chute = null

# ================================================================ misc
func say(kind: String, chance := 1.0) -> void:
	if dead or unconscious or Game.time < _voice_t or randf() > chance: return
	_voice_t = Game.time + randf_range(1.5, 3.5); Sfx.voice(self, kind)
	if rig: rig.talk_until = Game.time + 0.9

func surrender() -> void:
	surrendered = true; select("", true); hands_state = "surrender"; trigger = false; aiming = false

func toggle_light() -> void:
	light_on = not light_on
	if light_on and _light == null:
		_light = SpotLight3D.new(); _light.spot_range = 45.0; _light.spot_angle = 22.0; _light.light_energy = 6.0; _light.shadow_enabled = is_human; _light.light_color = Color(1, 0.96, 0.86); add_child(_light)
	if _light: _light.visible = light_on
	Sfx.at("firemode", global_position, -12.0)

func update_light() -> void:
	if _light and light_on: _light.global_transform = Transform3D(aim_basis(), muzzle_point())

## Ground height under a foot relative to the soldier's origin (small terrain adaptation).
func foot_ground(r: Node3D, goal: Vector3) -> float:
	if sim_lod > 0 or not on_ground or _ground_n.y > 0.999: return 0.0
	var w := r.basis * goal; return clampf(-(w.x * _ground_n.x + w.z * _ground_n.z) / maxf(_ground_n.y, 0.4), -0.22, 0.28)
