extends RefCounted
## Pictures of everything that goes bang, burns or breaks off: --do=boom,fire,wreck,rotor,tail,leak,turret,inst [--kind=mortar,bomb]
var h: Node; var w: World; var cam: Camera3D

func look(p: Vector3, at: Vector3, fov := 50.0) -> void: cam.fov = fov; cam.look_at_from_position(p, at); cam.reset_physics_interpolation()

func run(n: Node) -> void:
	h = n; w = h.world; h.enter("west", "rifleman", -430.0, -380.0, 0.0); Game.cheats.god = true; h.pc.hud.visible = false; cam = Camera3D.new(); cam.far = 6000.0; w.add_child(cam); cam.current = true; w.set_time(float(h.a.get("hour", "10")))
	var want: PackedStringArray = (h.a.get("do", "boom,fire,wreck,rotor,tail,leak,turret") as String).split(",")
	for k in want: if has_method(k): await call(k)

func boom() -> void:
	var only: String = h.a.get("kind", ""); var i := 0
	for k: String in DB.EXPLOSIONS:
		if only != "" and k not in only.split(","): continue
		var x: Dictionary = DB.EXPLOSIONS[k]; var far := 9.0 + 7.5 * float(x.fx); var p := w.ground(Vector3(-250.0 + (i % 6) * 70.0, 0, -330.0 + (i / 6) * 70.0)); i += 1
		var car := w.spawn_vehicle("jeep", w.ground(p + Vector3(far * 0.5, 0, -far * 0.25)), 0.6); car.disabled_by_player = true; look(p + Vector3(-far * 0.2, 1.8 + far * 0.08, far), p + Vector3(0, far * 0.12, 0), 60.0); await h.secs(0.4)
		var up := Vector3(0, 3.0, 0) if k == "aa" else Vector3(0, 0.1, 0); Ballistics.explode(p + up, k, null, {}); var t0 := Game.time
		for t: float in [0.03, 0.22, 0.8, 2.4]:
			while Game.time < t0 + t: await h.get_tree().process_frame
			await h.snap("boom_%s_%d" % [k, int(t * 100)], 2)
		if is_instance_valid(car): car.queue_free()

func fire() -> void:
	var i := 0
	for id: String in ["jeep", "truck_transport", "tank_east", "heli_transport_west"]:
		var p := w.ground(Vector3(-200.0 + i * 45.0, 0, -60.0)); i += 1; var v := w.spawn_vehicle(id, p, 0.5); var r := v.half.z * 2.4 + 5.0; look(p + Vector3(-r * 0.6, 3.0, r), p + Vector3(0, 2.0, 0), 55.0); await h.secs(0.6); v.ignite(); v.burning = 12.0
		await h.secs(2.5); await h.snap("fire_%s_a" % id); await h.secs(5.0); await h.snap("fire_%s_b" % id); v.burning = 0.05; await h.secs(0.25); await h.snap("fire_%s_c" % id); await h.secs(1.2); await h.snap("fire_%s_d" % id)

func wreck() -> void:
	var i := 0
	for id: String in ["jeep", "truck_fuel", "mrap_hmg", "apc_wheeled", "tank_west", "heli_light", "heli_attack_east", "jet_cas_west"]:
		var p := w.ground(Vector3(-240.0 + i * 50.0, 0, 20.0)); i += 1; var v := w.spawn_vehicle(id, p, 0.5); var r := v.half.z * 2.2 + 4.0; look(p + Vector3(-r * 0.6, 3.5, r), p + Vector3(0, 1.2, 0), 55.0); await h.secs(0.6); v.explode(null); await h.secs(9.0); await h.snap("wreck_%s" % id)

func turret() -> void:
	for n in 2:
		var p := w.ground(Vector3(40.0 + n * 50.0, 0, -60.0)); var v := w.spawn_vehicle(["tank_east", "ifv_west"][n], p, 0.5); look(p + Vector3(-9, 3.0, 20), p + Vector3(0, 5.0, 0), 60.0); await h.secs(0.6); v.comp.ammo = 0.0; v.explode(null)
		for t: float in [0.15, 0.6, 1.1, 5.0]: await h.secs(t if t < 1.0 else t - 0.6); await h.snap("turret%d_%d" % [n, int(t * 100)])

func _fly(id: String, p: Vector3) -> Vehicle:
	var v := w.spawn_vehicle(id, p, -PI / 2); var s := w.spawn_soldier("west", "pilot", p, 0.0); s.brain = null; v.board(s, 0); Sandbox.launch(v, -PI / 2, 12.0); return v

func rotor() -> void:
	var p := w.ground(Vector3(-200, 0, 90)) + Vector3(0, 32, 0); var v := _fly("heli_transport_west", p); await h.secs(0.4); v.rotor_hit(v.global_transform * (v.rotor_hub + Vector3(7, 0, 0))); v.comp.rotor = 0.0
	for t: float in [0.1, 0.4, 0.9]: await h.secs(0.3); look(v.global_position + Vector3(-6, 3, 24), v.global_position + Vector3(0, 2, 0), 60.0); await h.snap("rotor_%d" % int(t * 10))

func tail() -> void:
	var p := w.ground(Vector3(-200, 0, 90)) + Vector3(0, 40, 0); var v := _fly("heli_attack_east", p); await h.secs(0.4); v.comp.tail = 0.0
	for t in 4: await h.secs(0.22); var q := v.global_transform * (v.points.tail as Vector3); look(q + Vector3(-3, 2.0, 11), q, 60.0); await h.snap("tail_%d" % t)

func leak() -> void:
	var p := w.ground(Vector3(-200, 0, 90)) + Vector3(0, 30, 0); var v := _fly("heli_transport_east", p); await h.secs(0.4); v.comp.fuel = 0.15; v.comp.engine = 0.35
	for t in 2: await h.secs(1.2); look(v.global_position + Vector3(4, 3, 26), v.global_position + Vector3(-6, 0, 0), 60.0); await h.snap("leak_%d" % t)

func inst() -> void:
	h.pc.hud.visible = true; cam.current = false; h.pc.cam.current = true; var v := w.spawn_vehicle("heli_attack_west", w.ground(Vector3(-160, 0, 8)) + Vector3(0, 60, 0), -PI / 2); v.board(h.s, 0); Sandbox.launch(v, -PI / 2, 40.0); await h.secs(0.5)
	for q: float in [1.0, 0.3, 0.0]: v.comp.inst = q; await h.secs(0.4); await h.snap("inst_%d" % int(q * 100))
