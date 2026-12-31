class_name FreeCam
extends Control
## Leaves the body behind and flies around. Click on a blob to take over, any menu key to go back.

var pc: PlayerController; var cam := Camera3D.new(); var yaw := 0.0; var pitch := -0.3; var sp := 16.0; var pick: Soldier; var smooth := Vector3.ZERO; var slow := false

func _init(c: PlayerController) -> void:
	pc = c; set_anchors_preset(PRESET_FULL_RECT); mouse_filter = MOUSE_FILTER_IGNORE; process_priority = 30; set_meta("away", true); Game.away = true

func _ready() -> void:
	Game.world.add_child(cam); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.far = 16000.0; cam.near = 0.05; cam.fov = pc.vfov(Game.settings.fov); var b := pc.cam.global_basis; yaw = C.yaw_of(-b.z); pitch = -0.25
	cam.global_position = pc.cam.global_position + b.z * 3.0 + Vector3(0, 2.0, 0); cam.make_current(); if pc.s and pc.s.rig: pc.s.rig.set_first_person(false)
	(func() -> void: pc.capture(true)).call_deferred()

func _exit_tree() -> void:
	Game.away = false; if is_instance_valid(cam): cam.queue_free()
	if is_instance_valid(pc) and pc.is_inside_tree(): pc.cam.make_current(); if pc.s and is_instance_valid(pc.s) and pc.s.rig: pc.s.rig.set_first_person(true)

func _input(e: InputEvent) -> void:
	if e is InputEventMouseMotion: var k: float = 0.0022 * Game.settings.sensitivity; yaw -= e.relative.x * k; pitch = clampf(pitch - e.relative.y * k, -1.55, 1.55)
	elif e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: sp = minf(sp * 1.25, 400.0)
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN: sp = maxf(sp / 1.25, 1.5)
		elif e.button_index == MOUSE_BUTTON_LEFT and pick: _become(pick)
	elif e.is_action_pressed("pause", false) or e.is_action_pressed("sandbox_menu", false): get_viewport().set_input_as_handled(); pc.close_screen()
	else: return
	get_viewport().set_input_as_handled()

func _become(o: Soldier) -> void: pc.close_screen(); Game.mode.maker.become(o)

func _process(dt: float) -> void:
	dt = dt / maxf(Engine.time_scale, 0.05); var m := Vector3(Input.get_axis("move_left", "move_right"), float(Input.is_action_pressed("jump")) - float(Input.is_action_pressed("crouch")), Input.get_axis("move_forward", "move_back")); cam.global_basis = Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, pitch)
	var v := cam.global_basis * Vector3(m.x, 0, m.z) + Vector3.UP * m.y; smooth = smooth.lerp(v * sp * (4.0 if Input.is_action_pressed("sprint") else 1.0), 1.0 - exp(-dt * 9.0)); cam.global_position += smooth * dt; var fl := Game.world.height_at(cam.global_position.x, cam.global_position.z) + 0.4; if cam.global_position.y < fl: cam.global_position.y = fl
	pick = null; var bd := 60.0; var c := size * 0.5
	for s in Game.world.soldiers:
		if s.dead or s.asleep: continue
		var p := s.global_position + Vector3(0, 1.0, 0); if cam.is_position_behind(p) or p.distance_to(cam.global_position) > 400.0: continue
		var d := cam.unproject_position(p).distance_to(c); if d < bd: bd = d; pick = s
	queue_redraw()

func _draw() -> void:
	var c := size * 0.5; draw_arc(c, 5.0, 0, TAU, 20, Color(1, 1, 1, 0.7), 1.6, true)
	for s in Game.world.soldiers:
		if s.dead or s.asleep: continue
		var p := s.global_position + Vector3(0, 2.15, 0); if cam.is_position_behind(p) or p.distance_to(cam.global_position) > 900.0: continue
		var q := cam.unproject_position(p); var col: Color = [Color("5aa7ff"), Color("ff6a4d"), Color("7ddc6a"), Color("d8d8d8")][clampi(s.side, 0, 3)]; draw_circle(q, 3.5 if s != pick else 7.0, col)
	if pick: var q := cam.unproject_position(pick.global_position + Vector3(0, 2.3, 0)); UIKit.text(self, q + Vector2(0, -16), "%s  (%s)" % [pick.display_name, Loadouts.role_name(pick.role).to_lower()], 18, UIKit.PAPER, null, HORIZONTAL_ALIGNMENT_CENTER); UIKit.text(self, q + Vector2(0, 4), _state(pick), 15, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER)
	draw_style_box(UIKit.box(UIKit.PANEL, 12), Rect2(c.x - 360, size.y - 58, 720, 40)); UIKit.text(self, Vector2(c.x, size.y - 32), "Move: WASD, up/down: %s/%s, wheel: speed %d m/s, click: become the marked blob, %s: back" % [Game.key_name("jump"), Game.key_name("crouch"), int(sp), Game.key_name("pause")], 17, UIKit.MUTED, null, HORIZONTAL_ALIGNMENT_CENTER)

static func _state(s: Soldier) -> String:
	if s.is_human: return "you"
	if s.unconscious: return "out cold"
	var b := s.brain as AIBrain; if b == null: return ""
	var g := b.g; return "%s, %s" % [g.state if g else "alone", {"slot": "keeping formation", "lead": "leading", "cover": "in cover", "go": "moving", "post": "on guard", "care": "helping a friend", "mount": "getting in", "loot": "looking for ammunition"}.get(String(b.job.get("k", "")), String(b.job.get("k", "")))]
