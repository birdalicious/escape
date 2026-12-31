class_name SoldierRig
extends Node3D
## Procedural blob body: bean torso bent by a spine shader, rubber-hose limbs, googly eyes, held weapon and worn gear.
## Lives under a Soldier and is posed every rendered frame. Model space: feet at y 0, facing -Z.

const BASE := 0.36
const LEN := 1.44
const EYE := Vector3(0.114, 1.495, -0.222)
const EYE_R := 0.114
const SHOULDER := Vector3(0.285, 1.05, 0.0)
const HIP := Vector3(0.14, 0.44, 0.0)
const CH := "res://assets/models/characters/"

var s: Soldier
var palette := "west"
var pivot: Node3D                       # leans the body around the pelvis
var body: MeshInstance3D
var bent: Array[MeshInstance3D] = []    # body + vest + pack: need the spine uniform
var head: Node3D                        # rigid head attachments (helmet, face kit)
var eyes: Array[Node3D] = []; var lids: Array[Node3D] = []
var mouth: Node3D; var mouth_open: Node3D
var arms: Array[MeshInstance3D] = []; var legs: Array[MeshInstance3D] = []
var hands: Array[Node3D] = []; var hands_open: Array[Node3D] = []; var boots: Array[Node3D] = []
var weapon: Node3D; var weapon_id := ""
var w_marks := {}                       # marker name -> Transform3D relative to the weapon root
var mag_node: Node3D; var bolt_node: Node3D; var mag_rest: Transform3D; var bolt_rest: Transform3D
var slung: Node3D; var gear_nodes := {}
var held_item: Node3D

# pose state (smoothed)
var spine := Vector4(0.02, 0.05, 1.0, 1.0)
var drop := 0.0; var back := 0.0; var lean := 0.0
var yaw := 0.0                          # body yaw (world)
var phase := 0.0; var foot := [Vector3(-0.14, 0, 0), Vector3(0.14, 0, 0)]; var foot_pitch := [0.0, 0.0]
var w_pos := Vector3(0.2, -0.3, -0.35); var w_rot := Vector3.ZERO
var kick := 0.0; var bolt_t := 1.0; var ads := 0.0
var blink_t := 2.0; var lid := 0.35; var lid_tilt := 0.0; var gaze := Vector2.ZERO; var gaze_goal := Vector2.ZERO; var gaze_t := 0.0
var talk_until := 0.0; var squash := 0.0; var squash_v := 0.0
var first_person := false
var eye_local := Vector3(0, 1.495, -0.22)   # centre between the eyes, soldier space
var ragdoll := false; var flop: Array[Vector3] = []; var flop_v: Array[Vector3] = []
var shadow_only := false

func setup(soldier: Soldier) -> void:
	s = soldier; palette = s.palette
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	pivot = Node3D.new(); add_child(pivot)
	body = _part("blob_body", pivot, "bend"); bent = [body]
	head = Node3D.new(); pivot.add_child(head)
	for i in 2:
		var e := Node3D.new(); pivot.add_child(e); _part("blob_eye", e); e.scale = Vector3.ONE * EYE_R; eyes.append(e)
		var l := Node3D.new(); pivot.add_child(l); _part("blob_lid", l); l.scale = Vector3.ONE * EYE_R; lids.append(l)
	mouth = _part("blob_mouth", pivot); mouth_open = _part("blob_mouth_open", pivot); mouth_open.visible = false
	for i in 2:
		arms.append(_part("blob_limb", self, "hose")); legs.append(_part("blob_limb", self, "hose"))
		var h := Node3D.new(); add_child(h); var hm := _part("blob_hand_grip", h); hands.append(h)
		var ho := _part("blob_hand_open", h); ho.visible = false; hands_open.append(ho)
		if i == 0: hm.scale.x = -1.0; ho.scale.x = -1.0     # left hand mirrors the right-hand model
		boots.append(_part("blob_boot", self))
	for a in arms + legs: a.custom_aabb = AABB(Vector3(-1.2, -0.5, -1.4), Vector3(2.4, 2.8, 2.8))
	refresh_gear()

func _part(file: String, parent: Node, variant := "") -> MeshInstance3D:
	var src := DB.scene(CH + file + ".glb").instantiate()
	var mi := MatLib.find_meshes(src)[0]
	mi.owner = null; mi.get_parent().remove_child(mi); src.free()
	parent.add_child(mi); mi.transform = Transform3D.IDENTITY
	_skin(mi, variant)
	return mi

func _skin(mi: MeshInstance3D, variant: String) -> void:
	for i in mi.mesh.get_surface_count():
		var n := mi.mesh.surface_get_material(i).resource_name
		mi.set_surface_override_material(i, MatLib.get_mat(n, palette, variant))
	mi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED

## New colours for the whole blob (changing sides, putting on a uniform).
func repaint(pal: String) -> void:
	palette = pal; _skin(body, "bend"); for a in arms + legs: _skin(a, "hose")
	for b: Node3D in boots: _skin(b as MeshInstance3D, "")
	for n: Node3D in hands + hands_open + eyes + lids + [mouth, mouth_open]: for m in MatLib.find_meshes(n): _skin(m, "")
	set_weapon(s.weapon); refresh_gear()

## Rebuild worn models after an inventory change.
func refresh_gear() -> void:
	for k: String in gear_nodes: gear_nodes[k].queue_free()
	gear_nodes.clear(); bent = [body]
	var inv := s.inv
	for slot: String in ["helmet", "face", "vest", "backpack"]:
		var id: String = inv.get(slot)
		if id == "": continue
		var soft := slot in ["vest", "backpack"] or id == "scarf"
		var n := DB.model("res://assets/models/gear/%s.glb" % id, palette, "bend" if soft else "")
		(pivot if soft else head).add_child(n); gear_nodes[slot] = n
		for m in MatLib.find_meshes(n):
			m.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
			if soft: bent.append(m); m.custom_aabb = AABB(Vector3(-1, -0.6, -1.6), Vector3(2, 3, 3))
	if inv.nvg and s.nvg_on:
		var g := DB.model("res://assets/models/gear/nvg.glb", palette); head.add_child(g); gear_nodes["nvg"] = g
	body.custom_aabb = AABB(Vector3(-1, -0.6, -1.6), Vector3(2, 3, 3))
	_set_layers()

## Swap the model in the hands. `w` null = empty hands.
func set_weapon(w: Firearm) -> void:
	if weapon: weapon.queue_free(); weapon = null
	if slung: slung.queue_free(); slung = null
	w_marks = {}; mag_node = null; bolt_node = null; weapon_id = ""
	if w:
		weapon = build_weapon(w, palette); add_child(weapon); weapon_id = w.id
		for m: String in ["muzzle", "sight", "rail", "grip_l", "eject", "under", "stock", "rocket", "rear", "eye", "mag"]:
			var n := weapon.get_child(0).find_child(m, true, false) as Node3D
			if n: w_marks[m] = C.rel_xform(n, weapon)
		if weapon.has_meta("optic_eye"): w_marks["optic_eye"] = weapon.get_meta("optic_eye")
		mag_node = C.find(weapon.get_child(0), "mag"); bolt_node = C.find(weapon.get_child(0), "bolt")
		if mag_node: mag_rest = mag_node.transform
		if bolt_node: bolt_rest = bolt_node.transform
	# the long gun you are not holding rides on the back
	var other: Firearm = s.inv.launcher if w != s.inv.launcher and s.inv.launcher else (s.inv.primary if w != s.inv.primary else null)
	if other:
		slung = build_weapon(other, palette); pivot.add_child(slung)
	_set_layers()

static func build_weapon(w: Firearm, pal: String) -> Node3D:
	var r := Node3D.new(); var n := DB.model("res://assets/models/weapons/%s.glb" % w.id, pal); r.add_child(n)
	for slot: String in w.attachments:
		var a: String = w.attachments[slot]
		if not DB.ATTACH.has(a): continue
		var mark: String = {"optic": "rail", "muzzle": "muzzle", "under": "under", "side": "side"}[slot]
		var mk := n.find_child(mark, true, false) as Node3D
		if mk == null: continue
		var m := DB.model("res://assets/models/weapons/%s.glb" % a, pal); r.add_child(m); var mx := C.rel_xform(mk, r); m.transform = Transform3D(mx.basis.orthonormalized() if slot == "side" else Basis(), mx.origin); m.name = "att_" + slot
		if slot == "muzzle" and w.def.slot != "handgun": m.position.z += 0.045                      # slides over the flash hider
		if slot == "optic":
			var e := m.find_child("eye", true, false) as Node3D; var rt := m.find_child("reticle", true, false) as Node3D
			if e: r.set_meta("optic_eye", C.rel_xform(e, r))
			var ir := n.find_child("irons", true, false) as Node3D; if ir: ir.visible = false
			var ln := m.find_child("lens", true, false) as Node3D; if ln: r.set_meta("lens", ln)
			if rt and DB.ATTACH[a].kind in ["dot", "holo"]: _add_reticle(r, C.rel_xform(rt, r).origin, DB.ATTACH[a].kind)
	if w.def.slot == "launcher" and w.rounds > 0:
		var rk := n.find_child("rocket", true, false) as Node3D
		if rk:
			var rm := DB.model(DB.item_model(w.mag_id), pal); rm.name = "loaded_rocket"; r.add_child(rm); rm.transform = C.rel_xform(rk, r)
	return r

static var _ret_mat := {}
static func _add_reticle(r: Node3D, at: Vector3, kind: String) -> void:
	var q := MeshInstance3D.new(); var m := QuadMesh.new(); m.size = Vector2(0.034, 0.034) if kind == "dot" else Vector2(0.042, 0.034); q.mesh = m
	if not _ret_mat.has(kind):
		var sm := ShaderMaterial.new(); sm.shader = load("res://src/shaders/reticle.gdshader"); sm.set_shader_parameter("holo", kind == "holo"); _ret_mat[kind] = sm
	q.material_override = _ret_mat[kind]; q.position = at; q.name = "reticle_quad"; q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	r.add_child(q)

func _set_layers() -> void:
	# render layer 2 = own body in first person (hidden from the player's camera but still casting shadows)
	var vis := not first_person
	for e in eyes + lids: e.visible = vis
	head.visible = vis; mouth.visible = vis
	for m in bent: m.set_instance_shader_parameter("clip_above", 100.0 if vis else 1.08)
	if slung: slung.visible = vis

func set_first_person(on: bool) -> void:
	if first_person == on: return
	first_person = on; _set_layers()

# ------------------------------------------------------------------ spine maths (must match blob_spine.gdshaderinc)
func spine_xform(h: float) -> Transform3D:
	var t := (h - BASE) / LEN; var d := spine.y - spine.x; var ang := spine.x + d * t; var ln := LEN * spine.z; var p: Vector2
	if absf(d) < 0.002: p = Vector2(sin(ang), cos(ang)) * t * ln
	else: p = Vector2(cos(spine.x) - cos(ang), sin(ang) - sin(spine.x)) * (ln / d)
	return Transform3D(Basis(Vector3.RIGHT, -ang), Vector3(0, BASE + p.y, -p.x)) * Transform3D(Basis(), Vector3(0, -h, 0))

func body_point(p: Vector3) -> Vector3:
	return pivot.transform * (spine_xform(p.y) * Vector3(p.x * spine.w, p.y, p.z * spine.w))

# ------------------------------------------------------------------ posing
func bump(v: float) -> void:
	squash_v -= v

func fire_kick(v: float) -> void:
	kick = minf(kick + v, 1.6); bolt_t = 0.0

## Called every rendered frame. `aim` = world aim basis (yaw/pitch/roll), look in soldier space when seated.
func pose(dt: float, detail: int) -> void:
	if ragdoll: _pose_ragdoll(dt); return
	var v := s.anim_velocity; var speed := Vector2(v.x, v.z).length(); var st := s.stance; var seated := s.seat_pose != ""
	# ---- targets
	var pitch := s.look_pitch; var t_spine := Vector4(0.02, 0.05, 1.0, 1.0); var t_drop := 0.0; var t_back := 0.0
	if seated:
		t_spine = Vector4(-0.06, 0.02, 0.70, 1.06); t_drop = -BASE
		if s.seat_pose == "stand": t_spine = Vector4(0.05, 0.10, clampf(s.seat_rise / 1.47, 0.84, 1.08), 1.0); t_drop = -0.06 if s.seat_rise < 1.36 else 0.0
		t_spine.y -= clampf(pitch, -0.6, 0.6) * 0.3
	elif st == Soldier.Stance.PRONE:
		t_spine = Vector4(1.50, 1.18 - clampf(pitch, -0.3, 0.6) * 0.5, 0.97, 0.97); t_drop = -0.09; t_back = 0.95
	elif st == Soldier.Stance.CROUCH:
		t_spine = Vector4(0.34, 0.10 - pitch * 0.35, 0.88, 1.05); t_drop = -0.20; t_back = 0.16
	else:
		t_spine = Vector4(0.03 + speed * 0.012, 0.05 + speed * 0.018 - pitch * 0.32, 1.0, 1.0)
	if s.swimming: t_spine = Vector4(1.1, 0.7, 1.0, 1.0); t_drop = -0.05; t_back = 0.5
	if s.unconscious and not seated: t_spine = Vector4(1.62, 1.55, 0.96, 1.04); t_drop = -0.08; t_back = 0.6
	var k := 1.0 - exp(-9.0 * dt)
	# jelly wobble
	if dt > 0.045: squash = 0.0; squash_v = 0.0                                # far away and only posed now and then: a spring would explode
	else: squash_v += (-squash * 260.0 - squash_v * 14.0) * dt; squash = clampf(squash + squash_v * dt, -0.22, 0.22)
	var breath := sin(Game.time * (1.7 + 3.5 * (1.0 - s.stamina)) + s.rand_off) * (0.006 + 0.014 * (1.0 - s.stamina))
	var bob := absf(sin(phase)) * clampf(speed * 0.008, 0.0, 0.045) if not seated else 0.0
	spine = spine.lerp(t_spine, k); drop = lerpf(drop, t_drop, k); back = lerpf(back, t_back, k); lean = lerpf(lean, s.lean, k)
	var sp := spine; sp.z *= 1.0 + squash + breath; sp.w *= 1.0 - squash * 0.5 - breath * 0.4
	spine = sp
	# ---- body yaw: lags behind the look direction when standing still, faces travel when sprinting
	if not seated:
		var want := s.look_yaw
		if s.sprinting and speed > 1.0 and not first_person: want = lerp_angle(s.look_yaw, C.yaw_of(v), 0.55)
		var dy := angle_difference(yaw, want); var lim := 0.5 if speed < 0.4 and st != Soldier.Stance.PRONE else 0.0
		if first_person or absf(dy) > lim: yaw = lerp_angle(yaw, want, 1.0 - exp(-(30.0 if first_person else 10.0) * dt))
		rotation.y = yaw
	else: yaw = 0.0; rotation = Vector3.ZERO
	pivot.transform = Transform3D(Basis(), Vector3(lean * 0.10, drop + bob, back)) * Transform3D(Basis(), Vector3(0, BASE, 0)) * Transform3D(Basis(Vector3.BACK, -lean * 0.42), Vector3.ZERO) * Transform3D(Basis(), Vector3(0, -BASE, 0))
	for m in bent: m.set_instance_shader_parameter("spine", spine)
	# ---- head
	var prone_k := clampf((spine.x - 0.9) / 0.6, 0.0, 1.0); var eh := lerpf(EYE.y, 1.64, prone_k)
	var ef := spine_xform(eh); var look_local := Basis(Vector3.UP, s.look_yaw - yaw) * Basis(Vector3.RIGHT, pitch)
	var ez := lerpf(EYE.z, -0.16, prone_k)
	eye_local = transform.basis * (pivot.transform * (ef * Vector3(0, eh, ez - 0.03)))
	if not first_person or shadow_only:
		var hx := spine_xform(1.62); head.transform = hx * Transform3D(Basis(), Vector3(0, 1.62, 0)) * Transform3D(Basis(Vector3.RIGHT, prone_k * 0.55), Vector3(0, squash * 0.2, 0)) * Transform3D(Basis(), Vector3(0, -1.62, 0))
		if detail < 2: _face(dt, eh, ez, ef, look_local, speed)
	# ---- limbs
	_legs(dt, speed, v, seated)
	_weapon(dt, detail, seated)

func _face(dt: float, eh: float, ez: float, ef: Transform3D, look_local: Basis, speed: float) -> void:
	blink_t -= dt; gaze_t -= dt
	if gaze_t < 0.0:
		gaze_t = randf_range(0.4, 2.5); gaze_goal = Vector2(randf_range(-0.35, 0.35), randf_range(-0.2, 0.2)) if s.alert < 0.5 else Vector2(randf_range(-0.08, 0.08), randf_range(-0.05, 0.05))
	gaze = gaze.lerp(gaze_goal, 1.0 - exp(-14.0 * dt))
	var t_lid := 0.62; var t_tilt := 0.0                                 # lid: 0 closed .. 1 wide open
	if s.dead or s.unconscious: t_lid = 0.03
	elif s.suppression > 0.35 or s.pain > 0.5: t_lid = 1.0
	elif s.alert > 0.5: t_lid = 0.50; t_tilt = 0.30
	if s.aiming: t_lid = minf(t_lid, 0.42)
	if blink_t < 0.0: t_lid = 0.0
	if blink_t < -0.09: blink_t = randf_range(1.5, 5.0)
	lid = lerpf(lid, t_lid, 1.0 - exp(-28.0 * dt)); lid_tilt = lerpf(lid_tilt, t_tilt, 1.0 - exp(-8.0 * dt))
	for i in 2:
		var sx := -1.0 if i == 0 else 1.0; var p := ef * Vector3(EYE.x * sx, eh, ez); var wob := s.derp * sx
		var gz := Basis(Vector3.UP, gaze.x + wob) * Basis(Vector3.RIGHT, gaze.y - wob * 0.4)
		eyes[i].transform = Transform3D(((pivot.transform.basis.inverse() * look_local) * gz).orthonormalized().scaled_local(Vector3.ONE * EYE_R), p)
		# the lid is a half shell: open side rotated back over the crown
		var lb := (ef.basis * Basis(Vector3.BACK, lid_tilt * sx) * Basis(Vector3.RIGHT, lerpf(-PI * 0.5, 0.62, lid))).orthonormalized()
		lids[i].transform = Transform3D(lb.scaled_local(Vector3.ONE * EYE_R), p)
	var mf := spine_xform(1.29); var talking := Game.time < talk_until; var open: float = (absf(sin(Game.time * 17.0 + s.rand_off)) * 0.9 + 0.2) if talking else (0.75 if s.suppression > 0.5 or (s.stamina < 0.25 and fmod(Game.time, 1.0) < 0.5) else 0.0)
	mouth.visible = open < 0.15 and not first_person; mouth_open.visible = open >= 0.15 and not first_person
	var mx := mf * Transform3D(Basis(), Vector3(0, 1.29, -0.270 * spine.w)); mouth.transform = mx
	mouth_open.transform = mx * Transform3D(Basis().scaled(Vector3(1.0, open, 1.0)), Vector3.ZERO)

func _legs(dt: float, speed: float, v: Vector3, seated: bool) -> void:
	var stride := clampf(0.32 + speed * 0.16, 0.3, 1.25); var st := s.stance
	if speed > 0.15 and s.on_ground: phase += dt * speed / stride * PI * 0.62
	var lv := Basis(Vector3.UP, -rotation.y) * v; var dir := Vector3(lv.x, 0, lv.z).normalized() if speed > 0.15 else Vector3.ZERO; var amp := clampf(speed * 0.115, 0.0, 0.52)
	for i in 2:
		var sx := -1.0 if i == 0 else 1.0; var goal := Vector3(0.15 * sx, 0, 0); var fp := 0.0; var knee := 0.13
		if seated:
			goal = Vector3(0.17 * sx, -0.40, -0.52) if s.seat_pose != "stand" else Vector3(0.16 * sx, 0, 0.02 * sx); fp = 0.15 if s.seat_pose != "stand" else 0.0; knee = 0.34 if s.seat_pose != "stand" else 0.05
		elif s.swimming: goal = Vector3(0.13 * sx, 0.15 + sin(Game.time * 5.0 + sx) * 0.12, 1.05); fp = -1.0
		elif st == Soldier.Stance.PRONE or s.unconscious: goal = Vector3(0.24 * sx, 0.03, back + 0.62 + sin(phase + (0.0 if i == 0 else PI)) * minf(amp, 0.16)); fp = -1.15; knee = 0.02
		else:
			var a := phase + (0.0 if i == 0 else PI); var sw := sin(a); var lift := maxf(0.0, cos(a)) * clampf(speed * 0.075, 0.0, 0.30)
			goal += dir * sw * amp + Vector3(0, lift, 0); fp = -lift * 1.6 if speed > 1.0 else 0.0
			if st == Soldier.Stance.CROUCH: goal.z += 0.10 * sx * (1.0 if speed < 0.3 else 0.0); goal.x = 0.18 * sx + dir.x * sw * amp; knee = 0.30
			if not s.on_ground: goal = Vector3(0.16 * sx, 0.12 + 0.06 * sx, 0.08 * sx); fp = 0.4
		if not seated and s.stance != Soldier.Stance.PRONE and not s.swimming and not s.unconscious: goal.y += s.foot_ground(self, goal)
		foot[i] = foot[i].lerp(goal, 1.0 - exp(-(26.0 if speed > 0.3 else 12.0) * dt)); foot_pitch[i] = lerpf(foot_pitch[i], fp, 1.0 - exp(-16.0 * dt))
		var hip := body_point(Vector3(HIP.x * sx, HIP.y, 0.0)); var ank: Vector3 = foot[i] + Vector3(0, 0.16, 0.035)
		boots[i].transform = Transform3D(Basis(Vector3.UP, -0.12 * sx) * Basis(Vector3.RIGHT, foot_pitch[i]), foot[i])
		var mid := (hip + ank) * 0.5 + Vector3(0.03 * sx, 0.02, -knee)
		legs[i].set_instance_shader_parameter("hose_a", Vector4(hip.x, hip.y, hip.z, 0.092)); legs[i].set_instance_shader_parameter("hose_b", Vector4(mid.x, mid.y, mid.z, 0)); legs[i].set_instance_shader_parameter("hose_c", Vector4(ank.x, ank.y, ank.z, 0.080))

func _arm(i: int, target: Transform3D, open: bool) -> void:
	var sx := -1.0 if i == 0 else 1.0; var sh := body_point(Vector3(SHOULDER.x * sx, SHOULDER.y, SHOULDER.z)); var wr := target * Vector3(0.036 * sx, -0.004, 0.045); var th := 1.0
	if first_person: sh += Vector3(0.07 * sx, -0.17, 0.05); th = 0.70                    # keep the sleeves out of the picture
	hands[i].transform = target; hands[i].get_child(0).visible = not open; hands_open[i].visible = open
	var d := sh.distance_to(wr); var sag := clampf(0.62 - d, 0.04, 0.45)
	var mid := (sh + wr) * 0.5 + (transform.basis.inverse() * Vector3(0, -1, 0) if seated_tilt() else Vector3(0, -1, 0)) * sag * 0.62 + Vector3(sx * sag * 0.42, 0, 0.03)
	arms[i].set_instance_shader_parameter("hose_a", Vector4(sh.x, sh.y, sh.z, 0.068 * th)); arms[i].set_instance_shader_parameter("hose_b", Vector4(mid.x, mid.y, mid.z, 0)); arms[i].set_instance_shader_parameter("hose_c", Vector4(wr.x, wr.y, wr.z, 0.050 * lerpf(1.0, th, 0.6)))

func seated_tilt() -> bool:
	return false

## Aim-space transform of the weapon root (origin = eye centre, -Z = aim).
func weapon_aim_xform() -> Transform3D:
	return Transform3D(Basis.from_euler(w_rot), w_pos)

func sight_point() -> Vector3:
	if w_marks.has("optic_eye"): return w_marks["optic_eye"].origin
	if w_marks.has("eye"): return w_marks["eye"].origin
	if w_marks.has("sight"): return w_marks["sight"].origin
	return Vector3(0, 0.07, 0.05)

func _weapon(dt: float, detail: int, seated: bool) -> void:
	kick = C.damp(kick, 0.0, 13.0, dt); bolt_t = minf(bolt_t + dt * 14.0, 1.0)
	var look_local := Basis(Vector3.UP, s.look_yaw - (yaw if not seated else 0.0)) * Basis(Vector3.RIGHT, s.look_pitch) * Basis(Vector3.BACK, -s.lean * 0.12)
	var origin := transform.basis.inverse() * eye_local; var use := weapon != null and s.hands_state == "weapon"
	if weapon: weapon.visible = use and not s.hide_weapon
	if use:
		var short: bool = s.weapon.def.slot == "handgun"; var launcher: bool = s.weapon.def.slot == "launcher"; var sp := sight_point(); var ok: String = s.weapon.optic().get("kind", ""); var relief := 0.15 if ok == "" else (0.21 if ok != "scope" else 0.08)
		if short: relief = 0.34
		var p := Vector3(0.155, -0.215, -0.33); var r := Vector3(0.0, 0.0, 0.0)       # shouldered, not aiming
		if short: p = Vector3(0.10, -0.20, -0.46)
		if launcher: p = Vector3(0.20, -0.10, -0.16)
		if not first_person:
			p = Vector3(0.20, -0.20, -0.44) if not short else Vector3(0.10, -0.16, -0.60)
			if launcher: p = Vector3(0.27, -0.06, -0.24)
		var ap := Vector3(0, 0, -relief) - sp
		if not first_person: ap = Vector3(0.115, 0.0, -0.30) - sp if not launcher else p
		if weapon.has_meta("lens"): (weapon.get_meta("lens") as Node3D).visible = not (first_person and ads > 0.25)
		ads = C.damp(ads, 1.0 if s.aiming else 0.0, 13.0 if short else lerpf(12.0, 7.0, clampf(s.weapon.mass() / 13.0, 0.0, 1.0)), dt)
		var e := smoothstep(0.0, 1.0, ads); p = p.lerp(ap, e)
		if s.sprinting or s.lowered or s.vaulting:                                       # weapon across the body
			p = Vector3(0.10, -0.32, -0.30) if first_person else Vector3(0.14, -0.42, -0.42); r = Vector3(-0.55, 0.95, 0.15)
			if short: p = Vector3(0.18, -0.36, -0.34); r = Vector3(-0.9, 0.2, 0)
			if launcher: r = Vector3(0.5, 0.3, 0.0)
		elif s.wall_block > 0.0 and not launcher: p += Vector3(0, -0.05, 0.14) * s.wall_block; r += Vector3(-0.7, 0.5, 0) * s.wall_block
		if s.stance == Soldier.Stance.PRONE and not s.aiming: p += Vector3(0, 0.03, 0)
		var rl := s.reload_phase()                                                     # 0..1 while reloading, -1 otherwise
		if rl >= 0.0:
			var w := smoothstep(0.0, 0.12, rl) * (1.0 - smoothstep(0.88, 1.0, rl)); p = p.lerp(Vector3(0.10, -0.17, -0.30) if first_person else p + Vector3(-0.05, 0.02, 0.0), w); r += Vector3(0.28, 0.32, 0.42) * w + Vector3(0, 0, sin(rl * 30.0) * 0.02 * w)
		var bobk: float = (1.0 - 0.8 * e) * clampf(Vector2(s.anim_velocity.x, s.anim_velocity.z).length() * 0.006, 0.0, 0.026) * (Game.settings.head_bob + 0.3)
		p += Vector3(sin(phase) * bobk, -absf(cos(phase)) * bobk * 0.9, 0); var kk := 16.0 if first_person else 11.0
		w_pos = C.damp3(w_pos, p, kk, dt); w_rot = C.damp3(w_rot, r, kk, dt)
		var soft := lerpf(1.0, 0.45, e); var kx := Transform3D(Basis(Vector3.RIGHT, kick * 0.035 * soft) * Basis(Vector3.BACK, sin(Game.time * 60.0) * kick * 0.01), Vector3(0, kick * 0.006 * soft, kick * (0.030 if not short else 0.018)))
		var inert := Basis.from_euler(Vector3(s.inertia.y, s.inertia.x, 0) * lerpf(1.0, 0.25, e)); var sway := Basis.from_euler(Vector3(s.sway.y, s.sway.x, 0))
		var lb := Transform3D(look_local, origin) * Transform3D(sway * inert, Vector3.ZERO) * Transform3D(Basis.from_euler(w_rot), w_pos) * kx
		weapon.transform = lb
		var gl: Vector3 = w_marks["grip_l"].origin if w_marks.has("grip_l") else Vector3(0, -0.02, -0.03)
		_arm(1, lb * Transform3D(Basis(Vector3.RIGHT, -0.30), Vector3(0.0, -0.035, 0.012)), false)
		_reload_hand(lb, gl, rl, short)
		if bolt_node:
			var mo: String = s.weapon.def.modes[0]; var tr := sin(clampf(bolt_t, 0.0, 1.0) * PI) if mo not in ["bolt", "pump"] else (sin(clampf(s.cycle_phase(), 0.0, 1.0) * PI))
			if s.weapon.rounds == 0 and mo != "pump" and rl < 0.0 and short: tr = 1.0
			bolt_node.transform = bolt_rest * Transform3D(Basis(), Vector3(0, 0, tr * (0.055 if mo != "pump" else 0.085)))
		var ret := weapon.get_node_or_null("reticle_quad"); if ret: ret.visible = first_person or detail == 0
	elif s.hands_state == "steer" and s.vehicle:
		for i in 2: _arm(i, s.vehicle.hand_xform(self, i), false)
	elif s.hands_state == "gun" and s.vehicle:
		for i in 2: _arm(i, s.vehicle.gun_hand_xform(self, i, s.seat_idx), false)
	elif s.hands_state == "map":
		for i in 2: var sx := -1.0 if i == 0 else 1.0; _arm(i, Transform3D(look_local, origin) * Transform3D(Basis(Vector3.RIGHT, 0.6), Vector3(0.21 * sx, -0.30, -0.46)), false)
	else:                                                                               # empty hands swing
		for i in 2:
			var sx := -1.0 if i == 0 else 1.0; var sw := sin(phase + (PI if i == 0 else 0.0)) * clampf(Vector2(s.anim_velocity.x, s.anim_velocity.z).length() * 0.075, 0.0, 0.30)
			var p := body_point(Vector3(0.40 * sx, 0.66, -0.06 - sw))
			if s.hands_state == "surrender": p = body_point(Vector3(0.36 * sx, 1.72, -0.10)) + Vector3(0, 0.12, 0)
			if s.gesture_t > 0.0 and i == 1: p = body_point(Vector3(0.44, 1.72, -0.12)) + Vector3(sin(Game.time * 12.0) * 0.09, 0.16, 0)
			if s.hands_state == "work": p = Transform3D(look_local, origin) * Vector3(0.13 * sx + sin(Game.time * 9.0 + sx) * 0.03, -0.34 + cos(Game.time * 11.0 + sx) * 0.03, -0.36)
			if s.throw_t > 0.0 and i == 1: p = body_point(Vector3(0.36, 1.35, 0.0)) + Vector3(0, 0.1 + sin(s.throw_t * 5.0) * 0.25, 0.30 - (1.0 - s.throw_t) * 0.9)
			_arm(i, Transform3D(Basis(Vector3.RIGHT, -0.2), p), true)
	if slung: slung.transform = spine_xform(1.0) * Transform3D(Basis(Vector3.BACK, 0.75) * Basis(Vector3.RIGHT, PI * 0.5), Vector3(0.05, 1.0, 0.36 if s.inv.backpack == "" else 0.62))

func _reload_hand(lb: Transform3D, gl: Vector3, rl: float, short: bool) -> void:
	var grip := lb * Transform3D(Basis(Vector3.BACK, -PI * 0.5) * Basis(Vector3.RIGHT, 0.0), gl + Vector3(0, -0.012, 0)) if not short else lb * Transform3D(Basis(Vector3.RIGHT, -0.3), Vector3(-0.012, -0.055, -0.004))
	if rl < 0.0:
		if mag_node: mag_node.visible = true; mag_node.transform = mag_rest
		_arm(0, grip, false); return
	var mp: Vector3 = w_marks["mag"].origin if w_marks.has("mag") else Vector3(0, -0.02, -0.08); var at_mag := lb * Transform3D(Basis(), mp + Vector3(-0.02, -0.09, 0)); var pouch := Transform3D(Basis(), body_point(Vector3(-0.16, 0.92, -0.36)))
	var bolt_p := lb * Transform3D(Basis(), (w_marks["eject"].origin if w_marks.has("eject") else Vector3(0, 0.05, -0.02)) + Vector3(-0.02, 0.02, 0.02)); var x: Transform3D; var out := 0.0
	if rl < 0.16: x = grip.interpolate_with(at_mag, rl / 0.16)
	elif rl < 0.34: out = (rl - 0.16) / 0.18; x = at_mag.interpolate_with(pouch, out)
	elif rl < 0.48: out = 2.0; x = pouch
	elif rl < 0.64: out = 1.0 - (rl - 0.48) / 0.16; x = pouch.interpolate_with(at_mag, 1.0 - out)
	elif rl < 0.72: x = at_mag
	elif rl < 0.80: x = at_mag.interpolate_with(bolt_p, (rl - 0.72) / 0.08)
	elif rl < 0.88: x = bolt_p * Transform3D(Basis(), Vector3(0, 0, sin((rl - 0.80) / 0.08 * PI) * 0.06)); bolt_t = 0.5 + absf(rl - 0.84) * 6.0
	else: x = bolt_p.interpolate_with(grip, (rl - 0.88) / 0.12)
	if mag_node:
		mag_node.visible = out < 1.5
		mag_node.transform = mag_rest if out <= 0.0 else mag_rest * Transform3D(Basis(), Vector3(0, -0.22 * out, 0.06 * out))
	_arm(0, x, false)

# ------------------------------------------------------------------ ragdoll: the body is a tumbling capsule, limbs flop behind it
func start_ragdoll() -> void:
	ragdoll = true; flop.clear(); flop_v.clear()
	if weapon: weapon.visible = false
	for i in 2: flop.append(global_transform * (hands[i].transform.origin)); flop_v.append(Vector3.ZERO)
	for i in 2: flop.append(global_transform * (foot[i] as Vector3)); flop_v.append(Vector3.ZERO)
	for m in bent: m.set_instance_shader_parameter("clip_above", 100.0)
	lid = 0.0; first_person = false; _set_layers()

func _pose_ragdoll(dt: float) -> void:
	spine = spine.lerp(Vector4(0.05, 0.12, 0.94, 1.05), 1.0 - exp(-6.0 * dt))
	pivot.transform = Transform3D.IDENTITY; transform.origin.y = 0.0
	for m in bent: m.set_instance_shader_parameter("spine", spine)
	var inv := global_transform.affine_inverse(); var ln := [0.60, 0.60, 0.42, 0.42]; var roots := [body_point(Vector3(-SHOULDER.x, SHOULDER.y, 0)), body_point(Vector3(SHOULDER.x, SHOULDER.y, 0)), body_point(Vector3(-HIP.x, HIP.y, 0)), body_point(Vector3(HIP.x, HIP.y, 0))]
	for i in 4:
		flop_v[i] = (flop_v[i] + Vector3(0, -9.8, 0) * dt) * exp(-2.5 * dt); var p := flop[i] + flop_v[i] * dt; var r: Vector3 = global_transform * roots[i]
		if p.distance_to(r) > ln[i]: p = r + (p - r).normalized() * ln[i]
		var gy := s.ragdoll_floor + 0.05
		if p.y < gy: p.y = gy; flop_v[i] *= 0.6
		flop_v[i] = (p - flop[i]) / maxf(dt, 0.001) * 0.98; flop_v[i] = flop_v[i].limit_length(12.0); flop[i] = p
		var l := inv * p; var h: Vector3 = roots[i]; var mid := (h + l) * 0.5 + Vector3(0.05 if i % 2 == 1 else -0.05, 0, 0.04)
		if i < 2: hands[i].transform = Transform3D(Basis(), l); hands[i].get_child(0).visible = false; hands_open[i].visible = true; _hose(arms[i], h, mid, l, 0.068, 0.05)
		else: boots[i - 2].transform = Transform3D(Basis(Vector3.RIGHT, 0.3), l + Vector3(0, -0.12, 0)); _hose(legs[i - 2], h, mid, l, 0.092, 0.08)
	var ef := spine_xform(EYE.y)
	for i in 2:
		var sx := -1.0 if i == 0 else 1.0; var p := ef * Vector3(EYE.x * sx, EYE.y, EYE.z); eyes[i].transform = Transform3D((ef.basis * Basis(Vector3.UP, 0.5 * sx) * Basis(Vector3.RIGHT, 0.4 * sx)).scaled_local(Vector3.ONE * EYE_R), p)
		lids[i].transform = Transform3D((ef.basis * Basis(Vector3.RIGHT, lerpf(-PI * 0.5, 0.62, 0.35))).orthonormalized().scaled_local(Vector3.ONE * EYE_R), p)
	head.transform = spine_xform(1.62); mouth.visible = false; mouth_open.visible = true
	mouth_open.transform = spine_xform(1.29) * Transform3D(Basis().scaled(Vector3(1, 0.7, 1)), Vector3(0, 1.29, -0.27))

func _hose(m: MeshInstance3D, a: Vector3, b: Vector3, c: Vector3, ra: float, rc: float) -> void:
	m.set_instance_shader_parameter("hose_a", Vector4(a.x, a.y, a.z, ra)); m.set_instance_shader_parameter("hose_b", Vector4(b.x, b.y, b.z, 0)); m.set_instance_shader_parameter("hose_c", Vector4(c.x, c.y, c.z, rc))
