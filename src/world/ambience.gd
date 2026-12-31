class_name Ambience
extends Node3D
## What the world sounds like when nobody shoots: wind, leaves, birds by day, crickets and an owl by night, the sea,
## camp fires, generators, burning wrecks, flies over the fallen, and somewhere far away a war that nobody asked for.

const BEDS := {"wind_loop": -8.0, "wind_trees_loop": -9.0, "birds_loop": -11.0, "crickets_loop": -15.0}      # dB when fully there
const THINGS := {"generator": ["generator_loop", -7.0, 75.0]}                                                  # map object -> sound, level, reach
const PLAYERS := 8

var world: World; var war := false                                                                              # far-off shelling
var woods := 0.0; var ridge := 0.0; var high := 0.0; var shore := Vector3.INF; var roof := false; var walls := 0.0; var size := 8.0
var beds := {}; var level := {}; var spots: Array[Dictionary] = []; var pool: Array[AudioStreamPlayer3D] = []
var _things: Array = []; var _hit := PackedFloat32Array([INF, INF, INF, INF, INF, INF, INF]); var _ray := 0; var _t := 0.0; var _owl := 25.0; var _war := 30.0; var _from := Vector3.INF; var _air := 0.0; var _noise := FastNoiseLite.new()

func setup(w: World) -> void:
	world = w; _noise.frequency = 1.0
	if not Sfx.live(): set_process(false); return
	for n: String in BEDS: var p := AudioStreamPlayer.new(); p.stream = Sfx.stream(n); p.bus = "Ambient"; p.volume_db = -80.0; add_child(p); beds[n] = p; level[n] = 0.0
	for i in PLAYERS: var q := AudioStreamPlayer3D.new(); q.bus = "Ambient"; q.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED; q.attenuation_filter_db = 0.0; q.panning_strength = 0.8; add_child(q); pool.append(q); spots.append({"key": "", "db": -80.0})
	for i in w.structs.items.size():
		var it: Dictionary = w.structs.items[i]
		if THINGS.has(it.type): _things.append([(it.x as Transform3D).origin + Vector3(0, 0.8, 0), it.type, i])

func _process(dt: float) -> void:
	if not Sfx.has_listener or world.data == null or dt <= 0.0: return
	var p := Sfx.listener; var v := 0.0 if _from == Vector3.INF else p.distance_to(_from) / dt; _from = p
	_air = lerpf(_air, v if v < 260.0 else _air, 1.0 - exp(-2.5 * dt)); Sfx.fright = maxf(0.0, Sfx.fright - dt)
	_feel_walls(p, dt); _t -= dt
	if _t <= 0.0: _t = 0.5; _feel_land(p); _find_spots(p)
	_mix(dt); _calls(p, dt)

# ================================================================ where am I
## One short ray per frame: is there a roof, and how close are the walls?
func _feel_walls(p: Vector3, dt: float) -> void:
	var dir := Vector3.UP if _ray == 0 else Vector3(cos(TAU * _ray / 6.0), 0.12, sin(TAU * _ray / 6.0)); var h := world.ray(p, p + dir * 16.0, C.L_WORLD); _hit[_ray] = p.distance_to(h.position) if h else INF; _ray = (_ray + 1) % 7
	var n := 0; var sum := 0.0
	for i in range(1, 7): if _hit[i] < 15.0: n += 1; sum += _hit[i]
	roof = _hit[0] < 12.0; walls = n / 6.0; size = sum / maxf(1.0, n)
	Sfx.indoor = move_toward(Sfx.indoor, smoothstep(0.45, 0.9, walls) if roof else 0.0, dt * 1.6); Sfx.room = clampf(size / 13.0, 0.12, 0.9)

func _feel_land(p: Vector3) -> void:
	var d := world.data; var f := d.forest(p.x, p.z); var g := world.height_at(p.x, p.z); var around := 0.0
	for k in 8: var c := Vector2.from_angle(TAU * k / 8.0); var r := 14.0 if k % 2 else 38.0; f += d.forest(p.x + c.x * r, p.z + c.y * r); around += world.height_at(p.x + c.x * 260.0, p.z + c.y * 260.0) / 8.0
	woods = f / 9.0; high = maxf(0.0, p.y - maxf(g, 0.0)); ridge = clampf((g - around) / 40.0, 0.0, 1.0); shore = Vector3.INF
	for r: float in [10.0, 25.0, 45.0, 75.0, 115.0, 165.0, 230.0, 310.0, 400.0]:
		for k in 12: var c := Vector2.from_angle(TAU * k / 12.0) * r; if world.height_at(p.x + c.x, p.z + c.y) < -0.3: shore = Vector3(p.x + c.x, 0.3, p.z + c.y); break
		if shore != Vector3.INF: return

# ================================================================ sources that stand somewhere
func _find_spots(p: Vector3) -> void:
	var l := []
	for t: Array in _things:
		var s: Array = THINGS[t[1]]; var d := p.distance_to(t[0]); if d < s[2] and not world.structs.gone.has(t[2]): l.append([s[1] + Sfx.falloff(d, 3.0, 5.0), "%s%d" % [t[1], t[2]], s[0], t[0]])
	for e: Dictionary in Fx.emitters:
		if e.kind != "fire" or not e.on or e.had and not is_instance_valid(e.node): continue
		var q: Vector3 = e.at if not e.had else (e.node as Node3D).global_transform * (e.at as Vector3); var d := p.distance_to(q); if d < 130.0: l.append([-9.0 + linear_to_db(clampf(e.size, 0.3, 2.0)) + Sfx.falloff(d, 3.0, 5.5), "fire%d" % roundi(e.t0 * 1000.0 + q.x * 7.0 + q.z) if not e.had else "fire_%d" % (e.node as Node3D).get_instance_id(), "fire_loop", q])
	if shore != Vector3.INF: var d := p.distance_to(shore); l.append([-7.0 + Sfx.falloff(d, 18.0, 4.2), "sea", "sea_loop", shore])
	var best := 8.0; var b: Soldier = null
	for s in world.soldiers_near(p, 8.0): if s.dead and Game.time - s.last_hurt > 75.0 and s.global_position.distance_to(p) < best: best = s.global_position.distance_to(p); b = s
	if b: l.append([-15.0 + Sfx.falloff(best, 1.5, 7.0), "flies", "flies_loop", b.global_position + Vector3(0, 0.5, 0)])
	l.sort_custom(func(x: Array, y: Array) -> bool: return x[0] > y[0]); var want := {}
	for x: Array in l.slice(0, PLAYERS): if x[0] > -50.0: want[x[1]] = x
	for i in PLAYERS:
		var s := spots[i]
		if want.has(s.key): var x: Array = want[s.key]; s.db = x[0]; pool[i].position = x[3]; pool[i].max_distance = p.distance_to(x[3]) * 2.0 + 10.0; want.erase(s.key)
		else: s.db = -80.0
	for k: String in want:
		for i in PLAYERS:
			if pool[i].playing: continue
			var x: Array = want[k]; var q := pool[i]; q.stream = Sfx.stream(x[2]); q.position = x[3]; q.max_distance = p.distance_to(x[3]) * 2.0 + 10.0; q.volume_db = -60.0; if q.stream: q.play(randf() * q.stream.get_length() * 0.9)
			spots[i] = {"key": k, "db": x[0]}; break

# ================================================================ levels
func _mix(dt: float) -> void:
	var h := world.hour; var day := smoothstep(4.4, 6.0, h) * (1.0 - smoothstep(19.4, 21.2, h)); var dawn := 1.0 + 0.5 * exp(-pow((h - 6.1) / 1.2, 2.0)); var calm := clampf(1.0 - Sfx.fright / 14.0, 0.0, 1.0)
	var gust := 0.80 + 0.45 * _noise.get_noise_1d(Game.time * 0.11) + 0.20 * _noise.get_noise_1d(Game.time * 0.43 + 90.0); var rush := clampf((_air - 9.0) / 42.0, 0.0, 1.5) * clampf(1.0 - Sfx.muffle * 1.9, 0.0, 1.0); var low := clampf(1.0 - high / 80.0, 0.0, 1.0)
	var wind := clampf(0.24 + 0.40 * ridge + 0.5 * smoothstep(20.0, 180.0, high), 0.0, 1.0) * gust * (1.0 - 0.45 * woods * low)
	var want := {"wind_loop": wind + rush, "wind_trees_loop": sqrt(woods) * (0.35 + 0.65 * ridge) * gust * low, "birds_loop": day * dawn * calm * (0.22 + 0.78 * sqrt(woods)) * low * (1.0 - 0.45 * world.overcast), "crickets_loop": (1.0 - day) * (0.30 + 0.70 * (1.0 - woods)) * low * (0.35 + 0.65 * calm)}
	for n: String in want:
		var l := lerpf(level[n], want[n], 1.0 - exp(-dt * (0.9 if n == "birds_loop" and want[n] > level[n] else 2.6))); level[n] = l; var p: AudioStreamPlayer = beds[n]
		if l <= 0.012: p.stop(); continue
		p.volume_db = BEDS[n] + linear_to_db(l); if not p.playing and p.stream: p.play(randf() * p.stream.get_length() * 0.95)
	for i in PLAYERS:
		if not pool[i].playing: spots[i].key = ""; continue
		pool[i].volume_db = move_toward(pool[i].volume_db, spots[i].db, dt * 45.0); if spots[i].db < -70.0 and pool[i].volume_db < -58.0: pool[i].stop(); spots[i].key = ""

func _calls(p: Vector3, dt: float) -> void:
	var night := world.hour > 21.0 or world.hour < 4.6; _owl -= dt; _war -= dt; var a := randf() * TAU
	if _owl < 0.0: _owl = randf_range(35.0, 120.0); if night and high < 40.0 and Sfx.fright < 5.0 and woods > 0.03: Sfx.at("owl", p + Vector3(cos(a), 0.12, sin(a)) * randf_range(45.0, 110.0), 6.0, randf_range(0.92, 1.05), "", 200.0)
	if _war < 0.0: _war = randf_range(30.0, 130.0); if war: Sfx.far("distant_war", a, -17.0 + randf_range(-5.0, 3.0))
