extends Node
## Sound engine: distance layers, speed-of-sound delay, air absorption, terrain and building echoes, interior reverb, muffling.

const VOICES := 72
const ROOT := "res://assets/audio/"
var bank := {}                                   # name -> Array[AudioStream] (variants)
var _pool: Array[AudioStreamPlayer3D] = []; var _ui: Array[AudioStreamPlayer] = []; var _uii := 0; var _music: AudioStreamPlayer; var _music_name := ""
var _queue: Array[Dictionary] = []               # sounds still travelling to the listener
var listener := Vector3.ZERO; var has_listener := false
var reflectors: Array[Dictionary] = []           # {p, s} echo sources around the listener
var _ref_from := Vector3.INF; var _ref_i := 0; var _ref_new: Array[Dictionary] = []; var _echo_t := {}
var deaf := 0.0; var muffle := 0.0; var indoor := 0.0; var _lp: AudioEffectLowPassFilter; var _rv: AudioEffectReverb; var _tin: AudioStreamPlayer
var stats := {"played": 0, "echo": 0, "dropped": 0, "delayed": 0, "missing": {}}
var quiet := false                               # tests
var recording := false                           # tests that write down what the game sounds like, without a window
var room := 0.35; var fright := 0.0; var _alp: AudioEffectLowPassFilter      # size of the room around the listener; seconds until the birds dare to sing again

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_buses(); _scan()
	for i in VOICES:
		var p := AudioStreamPlayer3D.new(); p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED; p.bus = "SFX"; p.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_DISABLED; p.panning_strength = 1.0; p.max_db = 6.0; add_child(p); p.top_level = true; _pool.append(p)
	for i in 8: var u := AudioStreamPlayer.new(); u.bus = "UI"; add_child(u); _ui.append(u)
	_music = AudioStreamPlayer.new(); _music.bus = "Music"; add_child(_music); _tin = AudioStreamPlayer.new(); _tin.bus = "UI"; add_child(_tin)

func _buses() -> void:
	for b: Array in [["SFX", "Master"], ["Voice", "SFX"], ["Ambient", "SFX"], ["Music", "Master"], ["UI", "Master"]]:
		if AudioServer.get_bus_index(b[0]) < 0: AudioServer.add_bus(); var i := AudioServer.bus_count - 1; AudioServer.set_bus_name(i, b[0]); AudioServer.set_bus_send(i, b[1])
	var s := AudioServer.get_bus_index("SFX")
	if AudioServer.get_bus_effect_count(s) == 0:
		_lp = AudioEffectLowPassFilter.new(); _lp.cutoff_hz = 20500.0; _rv = AudioEffectReverb.new(); _rv.room_size = 0.35; _rv.damping = 0.6; _rv.wet = 0.0; _rv.dry = 1.0; AudioServer.add_bus_effect(s, _rv); AudioServer.add_bus_effect(s, _lp)
		var lim := AudioEffectHardLimiter.new(); lim.ceiling_db = -0.5; AudioServer.add_bus_effect(0, lim)
		_alp = AudioEffectLowPassFilter.new(); _alp.cutoff_hz = 20500.0; AudioServer.add_bus_effect(AudioServer.get_bus_index("Ambient"), _alp)      # wind and birds outside the window

func _scan() -> void:
	for g in ResourceLoader.list_directory(ROOT):
		if not g.ends_with("/"): continue
		for f in ResourceLoader.list_directory(ROOT + g):
			if f.get_extension() not in ["wav", "ogg"]: continue
			var n := f.get_basename(); var base := n; var cut := n.rfind("_")
			if cut > 0 and n.substr(cut + 1).is_valid_int(): base = n.substr(0, cut)
			if not bank.has(base): bank[base] = []
			bank[base].append(ROOT + g + f)

## Loops and beds only make sense where somebody can hear them.
func live() -> bool: return not quiet and (recording or not Game.headless)

func has(n: String) -> bool:
	return bank.has(n)

func stream(n: String) -> AudioStream:
	if not bank.has(n): stats.missing[n] = int(stats.missing.get(n, 0)) + 1; return null
	var a: Array = bank[n]; var i := randi() % a.size()
	if a[i] is String:
		a[i] = load(a[i])
		if a[i] is AudioStreamWAV and n.ends_with("_loop") and a[i].loop_mode == AudioStreamWAV.LOOP_DISABLED: var w: AudioStreamWAV = a[i]; w.loop_mode = AudioStreamWAV.LOOP_FORWARD; w.loop_begin = 0; w.loop_end = int(w.get_length() * w.mix_rate)
		elif a[i] is AudioStreamOggVorbis: a[i].loop = n in ["menu", "escape"]
	return a[i]

# ================================================================ core playback
## Loudness after `d` metres: level at `ref` metres minus `roll` dB per doubling of distance.
static func falloff(d: float, ref := 4.0, roll := 5.0) -> float:
	return -roll * maxf(0.0, log(maxf(d, 0.01) / ref) / log(2.0))

func _spawn(st: AudioStream, p: Vector3, db: float, pitch: float, cutoff: float, bus: String) -> void:
	if st == null or quiet: return
	var best: AudioStreamPlayer3D = null; var bv := 1e9
	for v in _pool:
		if not v.playing: best = v; break
		var left: float = v.volume_db - 8.0 * v.get_playback_position()
		if left < bv: bv = left; best = v
	if best.playing and bv > db: stats.dropped += 1; return
	# the built-in shelf filter only acts with distance attenuation: run it at half gain and give the 6 dB back
	var d := maxf(p.distance_to(listener), 0.5); best.stream = st; best.global_position = p; best.pitch_scale = maxf(0.05, pitch); best.bus = bus; best.max_distance = d * 2.0; best.volume_db = minf(db + 6.0, 12.0); best.attenuation_filter_cutoff_hz = cutoff; best.attenuation_filter_db = -44.0 if cutoff < 15000.0 else 0.0; best.play(); stats.played += 1

## One-shot positional sound. vol 0 dB = full scale when close.
func at(n: String, p: Vector3, vol := 0.0, pitch := 1.0, _group := "", max_d := 160.0) -> void:
	if quiet: return
	var d := p.distance_to(listener); if d > max_d and has_listener: return
	var db := vol + falloff(d, 3.0, 5.5); if db < -52.0: return
	_later(n, p, db, pitch * randf_range(0.97, 1.03), d, "SFX")

func _later(n: String, p: Vector3, db: float, pitch: float, path: float, bus: String, extra := 0.0, cut := 20500.0) -> void:
	var dl := path / C.SPEED_OF_SOUND + extra; var co := minf(cut, clampf(20500.0 * exp(-path / 850.0), 550.0, 20500.0))
	if dl < 0.03: _spawn(stream(n), p, db, pitch, co, bus)
	else: _queue.append({"t": Game.time + dl, "n": n, "p": p, "db": db, "pitch": pitch, "co": co, "bus": bus}); stats.delayed += 1

func _process(dt: float) -> void:
	if get_tree().paused: return
	var i := 0
	while i < _queue.size():
		if _queue[i].t <= Game.time: var q := _queue[i]; _spawn(stream(q.n), q.p, q.db, q.pitch, q.co, q.bus); _queue[i] = _queue[-1]; _queue.pop_back()
		else: i += 1
	deaf = maxf(0.0, deaf - dt * 0.18)
	if _lp:
		_lp.cutoff_hz = lerpf(_lp.cutoff_hz, 20500.0 * pow(0.03, maxf(deaf, muffle * 0.62)), 1.0 - exp(-8.0 * dt)); _rv.wet = lerpf(_rv.wet, indoor * 0.30, 1.0 - exp(-3.0 * dt)); _rv.room_size = room; _alp.cutoff_hz = 20500.0 * pow(0.055, indoor); AudioServer.set_bus_volume_db(AudioServer.get_bus_index("Ambient"), -7.0 * indoor)
	if has_listener: _update_reflectors()

func set_listener(p: Vector3) -> void:
	listener = p; has_listener = true

# ================================================================ echoes
## Finds what would throw sound back at the listener: house fronts, slopes, forest edges and far hillsides. A few directions
## per frame. Near, middle and far surfaces are kept apart, because a valley answers more than once.
func _update_reflectors() -> void:
	var w := Game.world; if w == null or w.data == null or not Game.settings.echo: return
	if _ref_i == 0:
		if _ref_from != Vector3.INF and _ref_from.distance_to(listener) < 25.0: return
		_ref_from = listener; _ref_new = []
	for j in 2:
		if _ref_i >= 24: break
		var a := TAU * (_ref_i + 0.5) / 24.0; var dir := Vector3(cos(a), 0, sin(a)); var hz := -0.03; var h0 := listener.y; var d := 32.0; var best := [0.0, 0.0, 0.0]; var bp := [Vector3.ZERO, Vector3.ZERO, Vector3.ZERO]
		while d < 2400.0:                                    # every face that rises above what stands in front of it
			var q := listener + dir * d; var h: float = w.height_at(q.x, q.z); var trees: bool = w.data.forest(q.x, q.z) > 0.45; var el := (maxf(h, 0.0) + (9.0 if trees else 0.0) - h0) / d
			if el > hz + 0.006:
				var s := pow(clampf((el - hz) * 5.0, 0.0, 1.0), 0.7) * (0.6 if trees else 1.0); var b := 0 if d < 120.0 else (1 if d < 480.0 else 2)
				if s > best[b]: best[b] = s; bp[b] = Vector3(q.x, h + 5.0, q.z)
			hz = maxf(hz, el); d *= 1.21
		var hit: Dictionary = w.ray(listener + Vector3(0, 0.6, 0), listener + Vector3(0, 0.6, 0) + dir * 140.0, C.L_WORLD)
		if hit and absf(hit.normal.y) < 0.4: var hd: float = listener.distance_to(hit.position); if hd > 9.0: var s := clampf(1.1 - hd / 190.0, 0.2, 1.0) * absf(hit.normal.dot(dir)); if s > best[0]: best[0] = s; bp[0] = hit.position + hit.normal * 0.5
		for b in 3: if best[b] > 0.12: _ref_new.append({"p": bp[b], "s": best[b], "b": b})
		_ref_i += 1
	if _ref_i >= 24:
		_ref_i = 0; var by := [[], [], []]; _ref_new.sort_custom(func(x: Dictionary, y: Dictionary) -> bool: return x.s > y.s); for r in _ref_new: by[r.b].append(r)
		reflectors = []; for k in 5: for b in 3: if by[b].size() > k: reflectors.append(by[b][k])      # one of each kind first

## The answers of the landscape to a bang. The first few reflectors already cover near, middle and far.
func _echo(n: String, src: Vector3, level: float, pitch: float, count: int, tail := "") -> void:
	if not Game.settings.echo: return
	var direct := src.distance_to(listener); var c := 0
	for r in reflectors:
		if c >= count: break
		var path: float = src.distance_to(r.p) + (r.p as Vector3).distance_to(listener)
		if path - direct < 24.0: continue                                   # too early to be heard as an echo
		var db: float = level - 14.0 + falloff(path, 25.0, 3.1) + linear_to_db(clampf(r.s, 0.05, 1.2))
		if db < -44.0: continue
		_later(n, r.p, db, pitch * randf_range(0.93, 0.99), path, "SFX", randf_range(0.0, 0.03), 5200.0 * exp(-path / 1400.0) + 400.0); c += 1; stats.echo += 1
	if tail != "" and c > 0: var r: Dictionary = reflectors[randi() % mini(reflectors.size(), 6)]; _later(tail, r.p, level - 21.0 + falloff(direct, 60.0, 3.0), pitch * 0.94, direct, "SFX", randf_range(0.22, 0.34), 1700.0)      # and the long roll underneath

# ================================================================ guns and explosions
const GUN_LEVEL := {"pistol": 0.0, "smg": 0.0, "suppressed": -15.0, "hmg_50": 4.0, "sniper_338": 4.0, "autocannon_30": 5.0, "autocannon_23": 4.0, "cannon_120": 9.0, "howitzer_155": 10.0, "mortar_82": 1.0, "ugl_40": -8.0, "rocket_launch": 5.0, "missile_launch": 5.0, "shotgun": 2.0}

func gunshot(cls: String, p: Vector3, silenced: bool, by: Object) -> void:
	if cls == "" or quiet: return
	var n := "suppressed" if silenced else cls; var lv: float = GUN_LEVEL.get(n, 2.0); var d := p.distance_to(listener); var own := Game.is_player(by); var db := lv - 2.0 + falloff(d, 8.0, 4.0); if silenced: db = lv + falloff(d, 5.0, 6.0)
	if d < 400.0 and not silenced: fright = maxf(fright, lerpf(70.0, 15.0, d / 400.0))
	if db < -46.0: return
	var pt := randf_range(0.97, 1.03)
	if silenced: _later("suppressed_close", p, db, pt, d, "SFX"); return
	var wc := 1.0 - smoothstep(90.0, 260.0, d); var wf := smoothstep(420.0, 1000.0, d); var wm := minf(smoothstep(15.0, 170.0, d), 1.0 - wf)
	if wc > 0.03: _later(cls + "_close", p, db + linear_to_db(wc) + (1.0 if own else 0.0), pt, d if not own else 0.0, "SFX")
	if wm > 0.05: _later(cls + "_mid", p, db + 2.0 + linear_to_db(wm), pt, d, "SFX")
	if wf > 0.05: _later(cls + "_far", p, db + 5.0 + linear_to_db(wf), pt, d, "SFX")
	# echoes: every shot when single, thinned out during bursts
	var key: int = by.get_instance_id() if by else 0; var last: float = _echo_t.get(key, -9.0)
	if Game.time - last > 0.16: _echo_t[key] = Game.time; var single := Game.time - last > 0.55; _echo(cls + ("_far" if d > 300.0 else "_mid"), p, lv + 1.0, pt, (9 if single else 5) if own or d < 150.0 else (5 if single else 3), cls + "_far" if single and d < 700.0 else "")
	if _echo_t.size() > 200: _echo_t.clear()

func explosion(snd: String, p: Vector3, kg: float) -> void:
	if quiet: return
	var d := p.distance_to(listener); if d < 900.0: fright = maxf(fright, lerpf(80.0, 15.0, d / 900.0))
	var lv := clampf(4.0 + 3.0 * log(maxf(kg, 0.03)) / log(4.0), 0.0, 12.0); var db := lv + falloff(d, 18.0, 3.6); if db < -46.0: return
	var c: String = {"frag": "frag_close", "he_med": "he_med_close", "he_big": "he_big_close", "vehicle": "vehicle_explode", "flash": "flashbang"}.get(snd, "he_med_close"); var f: String = {"frag": "frag_far", "he_big": "he_big_far"}.get(snd, "he_med_far"); var m: String = {"frag": "frag_far", "he_big": "he_big_mid"}.get(snd, "he_med_mid")
	var wc := 1.0 - smoothstep(120.0, 420.0, d); var wf := smoothstep(600.0, 1500.0, d); var wm := minf(smoothstep(60.0, 300.0, d), 1.0 - wf); var pt := randf_range(0.93, 1.05)
	if wc > 0.03: _later(c, p, db + linear_to_db(wc), pt, d, "SFX")
	if wm > 0.05: _later(m, p, db + 1.0 + linear_to_db(wm), pt, d, "SFX")
	if wf > 0.05: _later(f, p, db + 4.0 + linear_to_db(wf), pt, d, "SFX")
	if snd != "flash": _echo(f, p, lv + 1.0, pt, 8, f if d < 700.0 else ""); if d < 130.0 and kg > 0.15: _later("debris", p, db - 9.0, 1.0, d, "SFX", 0.7)

## Bullet passing the listener: supersonic crack from the point of closest approach, or a whizz.
func crack(p: Vector3, supersonic: bool, gap: float, mass: float, _from: Vector3) -> void:
	if supersonic: _later("crack", p, 1.0 - gap * 2.2 + (5.0 if mass > 0.03 else 0.0), randf_range(0.92, 1.08), p.distance_to(listener), "SFX")
	if gap < 3.0 or not supersonic: _later("flyby_big" if mass > 0.1 else "whiz", p, -9.0 - gap * 2.0, randf_range(0.9, 1.1), p.distance_to(listener), "SFX")

func impact(p: Vector3, mat: String, mass: float) -> void:
	var n: String = {"terrain": "hit_dirt", "earth": "hit_dirt", "sandbag": "hit_sand", "concrete": "hit_concrete", "brick": "hit_concrete", "stone": "hit_concrete", "wood": "hit_wood", "tree": "hit_wood", "metal": "hit_metal", "sheet": "hit_metal", "fence": "hit_metal", "glass": "hit_glass", "water": "hit_water", "item": "hit_wood", "armor": "hit_armor"}.get(mat, "hit_dirt")
	at(n, p, -8.0 + clampf(mass * 60.0, 0.0, 9.0), 1.0, "", 220.0)

func ricochet(p: Vector3) -> void:
	at("ricochet", p, -7.0, randf_range(0.9, 1.12), "", 220.0)

func deafen(v: float) -> void:
	deaf = maxf(deaf, v)
	if v > 0.25 and not _tin.playing: _tin.stream = stream("tinnitus"); _tin.volume_db = linear_to_db(v * 0.4); if not quiet and _tin.stream: _tin.play()

# ================================================================ voices, loops, ui, music
func voice(s: Object, kind: String) -> void:
	var fam: String = ["a", "b", "b", "c"][absi(hash(s.display_name)) % 4]; var p: Vector3 = s.eye_pos(); var d := p.distance_to(listener); var loud := kind in ["contact", "grenade", "death", "hurt"]
	var db := (0.0 if loud else -6.0) + falloff(d, 5.0, 5.0); if db < -44.0 or quiet: return
	_later("%s_%s" % [fam, kind], p, db, randf_range(0.94, 1.08), d, "Voice")

## Looping positional sound attached to a node. Full level within unit_size metres. To change it use set_level.
func loop(n: String, parent: Node3D, vol := 0.0, max_d := 400.0, bus := "SFX") -> AudioStreamPlayer3D:
	var p := AudioStreamPlayer3D.new(); p.stream = stream(n); p.bus = bus; p.volume_db = vol; p.max_db = vol; p.unit_size = clampf(max_d / 28.0, 1.5, 60.0); p.max_distance = max_d; p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE; p.attenuation_filter_cutoff_hz = 2600.0; p.attenuation_filter_db = -20.0; p.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_PHYSICS_STEP; parent.add_child(p)
	if p.stream and not quiet: p.play(randf() * maxf(0.0, p.stream.get_length() - 0.1))
	return p

static func set_level(p: AudioStreamPlayer3D, vol: float, pitch := 1.0) -> void:
	p.volume_db = linear_to_db(maxf(vol, 0.0005)); p.max_db = p.volume_db; p.pitch_scale = clampf(pitch, 0.2, 3.0)      # without the limit nearness would push every loop to full scale

## Something beyond the horizon: a direction, no distance.
func far(n: String, a: float, db: float) -> void:
	if live(): _spawn(stream(n), listener + Vector3(cos(a), 0.05, sin(a)) * 150.0, db, randf_range(0.9, 1.05), 20500.0, "Ambient")

## A recorded fly-by whose peak is timed by the caller. off = where the closest point lies, seen from the listener.
func pass_by(n: String, off: Vector3, db: float) -> void:
	if live(): _spawn(stream(n), listener + off.limit_length(80.0), db, randf_range(0.94, 1.04), 20500.0, "SFX")

func ui(n: String, vol := 0.0, pitch := 1.0) -> void:
	if quiet: return
	var s := stream(n); if s == null: return
	var u := _ui[_uii]; _uii = (_uii + 1) % _ui.size(); u.stream = s; u.volume_db = vol; u.pitch_scale = pitch; u.play()

func music(n: String, vol := -6.0) -> void:
	if n == _music_name: return
	_music_name = n
	if n == "": var tw := create_tween(); tw.tween_property(_music, "volume_db", -50.0, 2.0); tw.tween_callback(_music.stop); return
	_music.stream = stream(n); _music.volume_db = vol; if _music.stream and not quiet: _music.play()
