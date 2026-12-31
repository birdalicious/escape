extends BaseTest
## Records what the game sounds like in typical places. Runs in real time: `godot --headless --path . res://tests/run.tscn -- --test=audio --part=woods --out=DIR`
## tools/audio/listen.py measures and draws the recordings.

var cam: Camera3D; var rec: AudioEffectRecord; var out := ""

func run() -> void:
	Sfx.quiet = false; Sfx.recording = true; out = args.get("out", "user://"); DirAccess.make_dir_recursive_absolute(out)
	rec = AudioEffectRecord.new(); rec.format = AudioStreamWAV.FORMAT_16_BITS; AudioServer.add_bus_effect(0, rec)
	cam = Camera3D.new(); add_child(cam); cam.current = true; Game.settings.echo = true
	for p: String in (args.get("part", "woods") as String).split(","): await call(p)
	print("     missing sounds: ", Sfx.stats.missing, "  played ", Sfx.stats.played, " echoes ", Sfx.stats.echo, " dropped ", Sfx.stats.dropped); check(Sfx.stats.missing.is_empty(), "no sound is missing")

func at(p: Vector3, look := Vector3.INF, up := 1.7) -> Vector3:
	var g := world.ground(p); cam.position = g + Vector3(0, up, 0); if look != Vector3.INF: cam.look_at(Vector3(look.x, cam.position.y, look.z), Vector3.UP)
	world.cam_pos = cam.position; Sfx.set_listener(cam.position); return g

func big(hour := 10.0) -> void:
	if world == null: await load_world("gloopnarus"); world.set_physics_process(true); world.ai = AIDirector.new(); world.add_child(world.ai)
	world.hour = hour; world.set_time(hour); Sfx.fright = 0.0

## Lets things settle, then records `t` seconds while `what` runs.
func take(n: String, t: float, what := Callable(), settle := 3.0) -> void:
	await get_tree().create_timer(settle).timeout; rec.set_recording_active(true); var t0 := Time.get_ticks_msec(); var g0 := Game.time
	if what.is_valid(): what.call()
	await get_tree().create_timer(t).timeout; rec.set_recording_active(false); var w := rec.get_recording(); w.save_to_wav(out.path_join(n + ".wav"))
	var a := world.ambience; print("     %-10s %.1f s (game clock %.1f)  indoor %.2f woods %.2f ridge %.2f shore %s fright %.0f  beds %s  spots %s" % [n, (Time.get_ticks_msec() - t0) / 1000.0, Game.time - g0, Sfx.indoor, a.woods, a.ridge, "-" if a.shore == Vector3.INF else "%.0f m" % a.shore.distance_to(cam.position), Sfx.fright, a.level.keys().filter(func(k: String) -> bool: return a.level[k] > 0.02).map(func(k: String) -> String: return "%s %.2f" % [k.trim_suffix("_loop"), a.level[k]]), a.spots.filter(func(s: Dictionary) -> bool: return s.key != "").map(func(s: Dictionary) -> String: return "%s %.0f dB" % [s.key, s.db])])

# ---------------------------------------------------------------- quiet places
func woods() -> void:
	await big(7.0); var q := Vector3(-1500, 0, -1500); for i in 4000: var c := Vector2.from_angle(i * 2.4) * i * 0.9; if world.data.forest(q.x + c.x, q.z + c.y) > 0.8 and world.data.forest(q.x + c.x + 30.0, q.z + c.y) > 0.8 and world.data.forest(q.x + c.x - 30.0, q.z + c.y) > 0.8: q += Vector3(c.x, 0, c.y); break
	at(q); await take("woods_day", 9.0); await big(23.0); await take("woods_night", 9.0, Callable(), 6.0)
func hill() -> void:
	await big(13.0); at(Vector3(1462, 0, -6100)); await take("hill_top", 8.0)
func shore() -> void:
	await big(14.0); var p := Vector3(5045, 0, -436); for i in 40: var q := p + Vector3(i * 12.0, 0, 0); if world.height_at(q.x, q.z) < 0.8 and world.height_at(q.x, q.z) > 0.0: p = q; break
	at(p); await take("shore", 8.0)
func house() -> void:
	await big(10.0); var id := -1; for i in world.structs.items.size(): if world.structs.items[i].type == "house_a": id = i; break
	var x: Transform3D = world.structs.items[id].x; at(x.origin); world.structs.flush(x.origin); cam.position = x.origin + Vector3(0, 1.7, 0); for m in world.structs.marks(id, "cover"): cam.position = m.origin + Vector3(0, 1.6, 0); break
	await take("house", 8.0, func() -> void: get_tree().create_timer(3.0).timeout.connect(func() -> void: Sfx.gunshot("rifle_762s", cam.position + Vector3(1, 0, 0), false, self)), 8.0)
func camp() -> void:
	await big(23.0); var l := world.locations_of("camp"); var c: Dictionary = l[0]; var best := 1e9; var p := Vector3(c.x, 0, c.z)
	for i in world.lamps.pos.size(): if world.lamps.kind[i] == Lamps.FIRE and world.lamps.pos[i].distance_to(Vector3(c.x, world.lamps.pos[i].y, c.z)) < best: best = world.lamps.pos[i].distance_to(Vector3(c.x, world.lamps.pos[i].y, c.z)); p = world.lamps.pos[i]
	at(p + Vector3(2.5, 0, 0), p); await take("camp_fire", 8.0, Callable(), 6.0)

# ---------------------------------------------------------------- loud things
func rifle() -> void:
	await big(10.0); at(Vector3(-1500, 0, 1500)); await take("own_rifle", 14.0, func() -> void:
		var o := soldier("west", "rifleman", cam.position + Vector3(0, 0, 0.5)); o.brain = null; Game.player = o; for i in 3: get_tree().create_timer(0.5 + i * 2.0).timeout.connect(func() -> void: Sfx.gunshot("rifle_556", cam.position, false, o))
		for i in 9: get_tree().create_timer(7.0 + i * 0.08).timeout.connect(func() -> void: Sfx.gunshot("rifle_556", cam.position, false, o))
		get_tree().create_timer(10.5).timeout.connect(func() -> void: o.weapon.rounds = 0; o.start_reload()))
	Game.player = null
## One shot of one's own in the open, in a valley, in a street and among trees: the echo is what differs.
func echo() -> void:
	await big(10.0); var v := Vector3.ZERO; var bs := 0.0
	for i in 900:                                              # the spot with the most hillside around it
		var c := Vector2.from_angle(i * 2.4) * i * 7.0; var p := Vector3(c.x, 0, c.y); var h := world.height_at(p.x, p.z); if h < 2.0 or world.data.forest(p.x, p.z) > 0.2: continue
		var s := 0.0; for k in 12: var e := -9.0; for d: float in [150.0, 300.0, 500.0]: e = maxf(e, (world.height_at(p.x + cos(TAU * k / 12.0) * d, p.z + sin(TAU * k / 12.0) * d) - h) / d); s += maxf(e, 0.0)
		if s > bs: bs = s; v = p
	var t: Dictionary = world.locations_of("town").filter(func(l: Dictionary) -> bool: return l.size == "city" if l.get("size") is String else l.radius > 250.0)[0]
	for q: Array in [["open", Vector3(-1500, 0, 1500)], ["valley", v], ["street", Vector3(t.x + 6.0, 0, t.z + 6.0)], ["forest", Vector3.INF]]:
		var p: Vector3 = q[1]
		if p == Vector3.INF: p = Vector3(-1500, 0, -1500); for i in 4000: var c := Vector2.from_angle(i * 2.4) * i * 0.9; if world.data.forest(p.x + c.x, p.z + c.y) > 0.8 and world.data.forest(p.x + c.x + 30.0, p.z + c.y) > 0.8 and world.data.forest(p.x + c.x - 30.0, p.z + c.y) > 0.8: p += Vector3(c.x, 0, c.y); break
		at(p); world.structs.flush(p); await get_tree().create_timer(1.5).timeout; await take("echo_" + q[0], 5.5, func() -> void: get_tree().create_timer(0.5).timeout.connect(func() -> void: Game.player = null; Sfx.gunshot("rifle_762", cam.position + Vector3(0, 0, -0.5), false, self)), 1.5)
		print("       reflectors ", Sfx.reflectors.map(func(r: Dictionary) -> String: return "%.0f m %.2f" % [cam.position.distance_to(r.p), r.s]))
func far() -> void:
	await big(10.0); at(Vector3(-1500, 0, 1500)); var i := 0
	for d: float in [60.0, 300.0, 900.0, 2000.0]: var p := world.ground(cam.position + Vector3(d, 0, 0)) + Vector3(0, 1.5, 0); await take("shot_%dm" % int(d), 4.0 + d / 343.0, func() -> void: Sfx.gunshot("rifle_762", p, false, self), 1.0 if i else 3.0); i += 1
func boom() -> void:
	await big(10.0); at(Vector3(-1500, 0, 1500)); var i := 0
	for e: Array in [["frag", 25.0], ["82mm_he", 150.0], ["155mm_he", 500.0], ["155mm_he", 1800.0]]: var p := world.ground(cam.position + Vector3(e[1], 0, 0)); await take("boom_%s_%dm" % [e[0], int(e[1])], 6.0 + float(e[1]) / 343.0, func() -> void: Sfx.explosion({"frag": "frag", "82mm_he": "he_med", "155mm_he": "he_big"}[e[0]], p, {"frag": 0.18, "82mm_he": 0.8, "155mm_he": 7.0}[e[0]]), 1.0 if i else 3.0); i += 1

# ---------------------------------------------------------------- machines
func car() -> void:
	await big(10.0); var g := at(Vector3(-1347, 0, 774)); var v := world.spawn_vehicle("jeep", world.ground(g + Vector3(4, 0, -4)), 0.0); var o := soldier("west", "rifleman", g + Vector3(8, 0, 0)); o.brain = null; v.board(o, 0); await take("jeep", 15.0, func() -> void:
		v.set_engine(true); get_tree().create_timer(4.0).timeout.connect(func() -> void: v.drive.throttle = 1.0); get_tree().create_timer(10.0).timeout.connect(func() -> void: v.honk(1.2)), 1.0)
func tank() -> void:
	await big(10.0); var g := at(Vector3(-1347, 0, 774)); var gr: AIGroup = world.ai.spawn_crewed("tank_west", "west", world.ground(g + Vector3(6, 0, -10)), 0.0, {}); await take("tank", 15.0, func() -> void:
		gr.give({"k": "move", "p": world.ground(g + Vector3(10, 0, -160))}); get_tree().create_timer(9.0).timeout.connect(func() -> void: Sfx.gunshot("cannon_120", gr.vehicles[0].global_position + Vector3(0, 2, -4), false, self)), 1.0)
## In the air, engines running, at speed.
func flying(id: String, p: Vector3, yaw: float, speed: float) -> AIGroup:
	var gr: AIGroup = world.ai.spawn_crewed(id, "west", p, yaw, {}); gr.pinned = true; var v := gr.vehicles[0]; var a := v.drive as DriveAir; v.global_position = p; v.engine_on = true; a.ready(); a.throttle = 0.85; a.gear_down = v.kind != "plane"
	if v.kind == "plane": a.gear_t = 0.0
	v.linear_velocity = -v.global_basis.z * speed; v._pv = v.linear_velocity; v.reset_physics_interpolation(); return gr
func heli() -> void:
	await big(10.0); var g := at(Vector3(-1347, 0, 774)); var gr := flying("heli_transport_west", world.ground(g + Vector3(-700, 0, -40)) + Vector3(0, 60, 0), -PI * 0.5, 50.0); gr.give({"k": "move", "p": world.ground(g + Vector3(1500, 0, -20))}); await take("heli_over", 26.0, Callable(), 0.5); print("     heli ended at ", gr.vehicles[0].global_position.round(), " wreck ", gr.vehicles[0].wrecked)
func jet() -> void:
	await big(10.0); var g := at(Vector3(-1347, 0, 774)); var gr := flying("jet_cas_west", world.ground(g + Vector3(-1900, 0, -80)) + Vector3(0, 170, 0), -PI * 0.5, 150.0); gr.give({"k": "move", "p": world.ground(g + Vector3(5000, 0, -60))}); var near := [1e9]; get_tree().physics_frame.connect(func() -> void: near[0] = minf(near[0], gr.vehicles[0].global_position.distance_to(cam.position)))
	await take("jet_over", 24.0, Callable(), 0.5); print("     jet passed at %.0f m, ended at %s wreck %s" % [near[0], gr.vehicles[0].global_position.round(), gr.vehicles[0].wrecked])
func fight() -> void:
	await big(10.0); var g := at(Vector3(-1500, 0, 1500)); var a: AIGroup = world.ai.spawn_group("west", ["leader", "rifleman", "autorifle", "grenadier", "rifleman", "medic", "at", "rifleman"], world.ground(g + Vector3(-12, 0, 25)), 0.0, {"k": "stay", "p": g}); var b: AIGroup = world.ai.spawn_group("east", ["leader", "rifleman", "autorifle", "grenadier", "rifleman", "medic", "at", "mg"], world.ground(g + Vector3(10, 0, -190)), PI, {"k": "attack", "p": g, "r": 20.0})
	var t := await until(func() -> bool: return a.state == "combat" or b.state == "combat", 70.0); print("     contact after %.0f s, %.0f m apart" % [t, a.center.distance_to(b.center)]); await take("firefight", 30.0, Callable(), 0.1); print("     men left %d and %d" % [a.members.filter(func(s: Soldier) -> bool: return not s.dead and not s.unconscious).size(), b.members.filter(func(s: Soldier) -> bool: return not s.dead and not s.unconscious).size()])

## What the crew hears: in a tank, a helicopter and a jet, with the warnings going off.
func cockpit() -> void:
	await big(10.0); var g := at(Vector3(-1347, 0, 774)); var i := 0
	for id: String in ["tank_west", "heli_attack_west", "jet_cas_west", "car_hatch"]:
		var low := id in ["tank_west", "car_hatch"]; var v := world.spawn_vehicle(id, world.ground(g + Vector3(6 + i * 9, 0, -10)) if low else world.ground(g) + Vector3(0, 300, 0), 0.0)
		if not low: Sandbox.launch(v, 0.0)
		var o := soldier("west", "rifleman", g + Vector3(12, 0, 0)); o.brain = null; o.is_human = true; Game.player = o; v.board(o, 0); v.set_engine(true); var c := Camera3D.new(); v.add_child(c); c.position = Vector3(0, 1.8, 0); c.current = true; Sfx.muffle = v.hush(0)
		var act := func() -> void:
			if v.drive is DriveGround: v.drive.throttle = 0.7
			get_tree().create_timer(4.0).timeout.connect(func() -> void: v.honk(1.0) if v.drive is DriveGround else v.set("radar_lock_t", Game.time + 1.2)); get_tree().create_timer(8.0).timeout.connect(func() -> void: v.comp.engine = 0.2)
		await take("in_" + id, 11.0, act, 2.0); cam.current = true; c.queue_free(); v.queue_free(); o.queue_free(); Game.player = null; i += 1; await secs(0.2)
	Sfx.muffle = 0.0
