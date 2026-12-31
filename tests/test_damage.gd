extends BaseTest
## Every explosion against every kind of vehicle, every part of every vehicle broken one by one, fire, crashes and what aircraft do when they are shot to pieces.
## --part=blast,parts,shot,fire,crash,chain,air   --out=FILE writes the tables as Markdown.

const CLASSES := [["car", "car_hatch"], ["truck", "truck_transport"], ["armoured car", "mrap_hmg"], ["wheeled APC", "apc_wheeled"], ["IFV", "ifv_west"], ["self-propelled gun", "spg"], ["tank", "tank_west"], ["helicopter", "heli_transport_west"], ["jet", "jet_cas_west"], ["static gun", "static_hmg"]]
const NAMES := {"frag": "hand grenade", "he_40": "40 mm grenade", "he_23": "23 mm shell", "he_30": "30 mm shell", "heat_s": "RPG-7 / LAW", "he_rpg": "RPG HE rocket", "heat_l": "heavy AT missile", "mortar": "82 mm mortar", "he_70": "70 mm rocket", "he_120": "tank HE", "he_122": "122 mm howitzer", "he_155": "155 mm howitzer", "bomb": "bomb", "satchel": "satchel charge", "mine_at": "anti-tank mine", "mine_ap": "anti-person mine", "claymore": "claymore", "veh_small": "car blowing up", "veh_big": "tank blowing up", "veh_fuel": "fuel truck blowing up", "veh_ammo": "ammo truck blowing up", "flash": "flash grenade", "aa": "anti-air missile"}
const DISTS := [0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 13.0, 16.0, 20.0, 25.0, 30.0, 40.0, 50.0]
var md: Array[String] = []

func say(t: String) -> void: print("  " + t)

func run() -> void:
	var part: String = args.get("part", ""); await load_world(); await secs(0.3)
	if part in ["", "blast"]: await blast()
	if part in ["", "parts"]: await parts()
	if part in ["", "shot"]: await shot()
	if part in ["", "fire"]: await fire()
	if part in ["", "crash"]: await crash()
	if part in ["", "chain"]: await chain()
	if part in ["", "air"]: await air()
	if args.has("out"): var f := FileAccess.open(args.out, FileAccess.WRITE); f.store_string("\n".join(md) + "\n"); f.close()

## Mean damage of `n` blasts at distance d from the hull, on the vehicle's side. The hull is made endless meanwhile, so nothing blows up.
func hurt(v: Vehicle, kind: String, d: float, n: int, under := false) -> Dictionary:
	var x: Dictionary = DB.EXPLOSIONS[kind]; var sum := 0.0; var parts := {"track": 0, "wheels": 0, "engine": 0.0, "rotor": 0.0, "tail": 0.0}; var top := 0.0; var low := 1e9
	for i in n:
		v.repair(); v.hull = 1000.0; var a := (i + 0.5) / n * TAU; var c := v.box.get_center(); var p := Vector3.ZERO
		if under: p = v.global_transform * Vector3(v.half.x * 0.7, 0.1, randf_range(-0.5, 0.5) * v.half.z)
		else: var l := Vector3(clampf(cos(a) * 99.0, -v.half.x, v.half.x), 0.4 - c.y, clampf(sin(a) * 99.0, -v.half.z, v.half.z)); var o := Vector3(cos(a), 0, sin(a)); p = v.global_transform * (c + l + o * d); p.y = maxf(p.y, 14.15)
		v.take_blast(p, x, null, {"struck": v} if d <= 0.0 and not under else {}); var h := 1000.0 - v.hull; sum += h; top = maxf(top, h); low = minf(low, h)
		if v.comp.track_l <= 0.0 or v.comp.track_r <= 0.0: parts.track += 1
		if v.drive is DriveGround and not v.drive.tracked: for w: DriveGround.Wheel in v.drive.wheels: if w.hp <= 0.0: parts.wheels += 1
		parts.engine += 1.0 - v.comp.engine; parts.rotor += 1.0 - v.comp.rotor; parts.tail += 1.0 - v.comp.tail
	v.repair(); v.hull = 1.0; for k: String in ["engine", "rotor", "tail"]: parts[k] /= n
	return {"mean": sum / n, "max": top, "min": low, "track": float(parts.track) / n, "wheels": float(parts.wheels) / n, "engine": parts.engine, "rotor": parts.rotor, "tail": parts.tail}

func blast() -> void:
	seed(11); var vs := {}; var i := 0
	for c: Array in CLASSES: var v := world.spawn_vehicle(c[1], world.ground(Vector3(-300 + i * 40, 0, 0)), 0.0); vs[c[0]] = v; i += 1
	await secs(1.0); for c: String in vs: var v: Vehicle = vs[c]; v.freeze_mode = RigidBody3D.FREEZE_MODE_STATIC; v.freeze = true
	md.append("## Explosions\n\nDestroyed when closer than … m to the hull / damaged by a third or more when closer than … m (– = never).\n"); var head := "| Explosion |"; var line := "|---|"; for c: Array in CLASSES: head += " %s |" % c[0]; line += "---|"
	md.append(head); md.append(line); var kill := {}; var harm := {}; var r0 := {}
	for k: String in DB.EXPLOSIONS:
		var row := "| %s |" % NAMES.get(k, k); var txt := "%-18s" % NAMES.get(k, k); kill[k] = {}; harm[k] = {}; r0[k] = {}
		for c: String in vs:
			var v: Vehicle = vs[c]; var a := -1.0; var b := -1.0; var last := 1e9; var up := false
			for d: float in DISTS:
				var r := hurt(v, k, d, 16); if d == 0.0: r0[k][c] = r
				if r.mean >= 1.0: a = d
				if r.mean >= 0.33: b = d
				if r.mean > last * 1.15 + 0.02: up = true
				last = r.mean
			if up: check(false, "%s on %s gets weaker with distance" % [k, c])
			kill[k][c] = a; harm[k][c] = b; row += " %s / %s |" % ["–" if a < 0.0 else str(a).trim_suffix(".0"), "–" if b < 0.0 else str(b).trim_suffix(".0")]; txt += " %5s/%-5s" % ["-" if a < 0.0 else str(a), "-" if b < 0.0 else str(b)]
		md.append(row); say(txt)
	say("contact damage:")
	for k: String in DB.EXPLOSIONS:
		var t := "%-18s" % NAMES.get(k, k)
		for c: String in vs: t += "  %6.2f" % r0[k][c].mean
		say(t)
	# what must hold whatever the numbers
	for k: String in DB.EXPLOSIONS:
		var a: Dictionary = r0[k]; if a["car"].mean > 0.05: check(a["car"].mean >= a["armoured car"].mean and a["armoured car"].mean >= a["wheeled APC"].mean * 0.95 and a["wheeled APC"].mean >= a["tank"].mean, NAMES.get(k, k) + ": the heavier the vehicle, the less it hurts", "%.2f %.2f %.2f %.2f" % [a["car"].mean, a["armoured car"].mean, a["wheeled APC"].mean, a["tank"].mean])
	for k: String in ["frag", "he_40", "he_23", "he_30", "heat_s", "mine_ap", "claymore", "flash"]: check(kill[k].values().filter(func(d: float) -> bool: return d >= 0.0).size() <= 1, NAMES[k] + " alone destroys no vehicle", str(kill[k]))
	check(harm["frag"]["tank"] < 0.0 and harm["mortar"]["IFV"] < 0.0 and harm["he_70"]["tank"] < 0.0, "small explosions are lost on armour")
	check(kill["mortar"]["car"] >= 0.0 and kill["mortar"]["car"] <= 2.0, "a mortar shell must land on a car or right next to it", str(kill["mortar"]["car"]))
	check(kill["he_155"]["car"] >= 3.0 and kill["he_155"]["car"] <= 8.0 and harm["he_155"]["car"] >= 6.0 and r0["he_155"]["tank"].mean < 0.6, "155 mm: cars die several metres away, a tank takes a direct hit", "%s m, tank %.2f" % [kill["he_155"]["car"], r0["he_155"]["tank"].mean])
	check(kill["bomb"]["car"] >= 13.0 and kill["bomb"]["car"] <= 30.0 and kill["bomb"]["tank"] >= 2.0 and kill["bomb"]["tank"] <= 8.0, "a bomb: cars %s m, tanks %s m" % [kill["bomb"]["car"], kill["bomb"]["tank"]])
	var sat: Dictionary = r0["satchel"]["tank"]; check(sat.mean > 0.45 and sat.mean < 1.0, "one satchel cripples a tank, two destroy it", "%.2f each, track off %d%%" % [sat.mean, int(sat.track * 100)])
	for c: String in ["tank", "IFV", "armoured car"]: var m := hurt(vs[c], "mine_at", 0.0, 16, true); check(m.mean > 0.4 and (c != "tank" or m.mean < 1.0 and m.track > 0.99), "driving a %s over a mine" % c, "damage %.2f, track off %d%%" % [m.mean, int(m.track * 100)])
	var tyres := hurt(vs["truck"], "he_155", 8.0, 24); check(tyres.wheels > 0.8, "a big shell at 8 m bursts tyres", "%.1f per shell" % tyres.wheels)
	var hel := hurt(vs["helicopter"], "aa", 1.0, 24); check(hel.rotor + hel.tail + hel.engine > 0.4, "an anti-air missile bursting at 1 m wrecks parts", "engine -%.2f rotor -%.2f tail -%.2f hull -%.2f" % [hel.engine, hel.rotor, hel.tail, hel.mean])
	for c: String in vs: (vs[c] as Vehicle).queue_free()
	# and the whole way, with a real explosion in the world
	await ticks(3); var real := [["frag", "car_hatch", 1.0, false], ["mortar", "car_hatch", 0.1, true], ["he_155", "truck_transport", 2.5, true], ["he_155", "tank_west", 3.0, false], ["bomb", "tank_east", 1.5, true], ["bomb", "mrap", 45.0, false], ["satchel", "ifv_east", 0.5, true], ["veh_small", "car_hatch", 6.0, false], ["he_122", "static_hmg", 3.0, true], ["aa", "heli_light", 0.2, true]]; var z := 0
	for r: Array in real:
		var n := 0; for q in 3:
			var v := world.spawn_vehicle(r[1], world.ground(Vector3(-300 + z * 60, 0, 120 + q * 60)), 0.0); await ticks(4); Ballistics.explode(v.global_transform * Vector3(v.half.x + float(r[2]), 0.4, v.box.get_center().z), r[0], null, {"struck": v} if r[2] <= 0.1 else {}); await ticks(3)
			if v.wrecked or v.burning >= 0.0: n += 1
			v.queue_free()
		check(n >= 2 if r[3] else n == 0, "%s %.1f m from %s: %s" % [NAMES[r[0]], r[2], VDB.get_def(r[1]).name, "destroyed" if r[3] else "survives"], "%d of 3" % n); z += 1

# ================================================================ one broken part at a time
func put(id: String, p: Vector3, yaw: float, engine := true) -> Vehicle:
	var v := world.spawn_vehicle(id, world.ground(p) + Vector3(0, 0.05, 0), yaw); var s := soldier("east", "rifleman", p + Vector3(0, 0, 5), 0.0); s.brain = null; s.is_human = true; v.board(s, 0); if engine and v.kind != "static": v.set_engine(true)
	return v

func ids(kinds: Array) -> Array:
	return (args.id as String).split(",") if args.has("id") else VDB.ids(kinds)

func parts() -> void:
	seed(5); var rows := {}; var jobs := []
	for id: String in ids(["wheeled", "tracked"]): rows[id] = {}; for k: String in ["ok", "engine half", "engine gone", "one", "all", "leak"]: jobs.append([id, k])
	while not jobs.is_empty():
		var vs := []; for i in 40:
			if jobs.is_empty(): break
			var j: Array = jobs.pop_front(); var v := put(j[0], Vector3(-480.0 + (i / 5) * 100.0, 0, -265.0 + (i % 5) * 7.6), -PI / 2); vs.append([v, j[0], j[1]])
		await secs(1.2)
		for e: Array in vs:
			var v: Vehicle = e[0]; var tr: bool = v.drive.tracked; e.append(v.global_position); e.append(C.yaw_of(-v.global_basis.z)); e.append(0.0); e.append(v.fuel)
			match e[2]:
				"engine half": v.comp.engine = 0.3
				"engine gone": v.damage(0.0, null); v.comp.engine = 0.0; v.damage(0.001, null)
				"one": if tr: v._break_track("track_l", 1.0) 
				"all": if tr: v._break_track("track_l", 1.0); v._break_track("track_r", 1.0)
				"leak": v.comp.fuel = 0.0; v.fuel = 0.5
			if e[2] == "one" and not tr: v.drive.wheels[0].hp = 0.0
			if e[2] == "all" and not tr: for w: DriveGround.Wheel in v.drive.wheels: w.hp = 0.0
			e[6] = v.fuel; v.drive.throttle = 1.0
		for i in 360: await get_tree().physics_frame; for e: Array in vs: e[5] = maxf(e[5], (e[0] as Vehicle).linear_velocity.length())
		for e: Array in vs: var v: Vehicle = e[0]; rows[e[1]][e[2]] = {"d": C.flat(v.global_position - e[3]).length(), "v": e[5], "turn": rad_to_deg(absf(angle_difference(e[4], C.yaw_of(-v.global_basis.z)))), "tr": v.drive.tracked, "leak": (e[6] - v.fuel) / 6.0, "move": v.can_move(), "on": v.engine_on, "txt": v.status_line()}
		for e: Array in vs: var o: Soldier = (e[0] as Vehicle).driver(); (e[0] as Vehicle).queue_free(); if o: o.queue_free()
		await ticks(3)
	md.append("\n## Broken parts: ground vehicles\n\nMetres driven in the first six seconds at full throttle.\n\n| Vehicle | whole | engine shot up | engine dead | one tyre flat / one track off | all tyres flat / both tracks off | holed tank empties in |\n|---|---|---|---|---|---|---|")
	for id: String in rows:
		var r: Dictionary = rows[id]; var a: Dictionary = r["ok"]; var tr: bool = a.tr; var nm: String = VDB.get_def(id).name; var secs_ := 1.0 / maxf(r["leak"].leak, 1e-6)
		md.append("| %s | %.0f m | %.0f m | %.0f m | %.0f m%s | %.0f m | %.0f min |" % [nm, a.d, r["engine half"].d, r["engine gone"].d, r["one"].d, ", turns %.0f°" % r["one"].turn if tr else "", r["all"].d, secs_ / 60.0])
		var ok: bool = r["engine half"].d < a.d * 0.93 and r["engine half"].d > a.d * 0.12 and r["engine gone"].d < 1.5 and not r["engine gone"].on and not r["engine gone"].move
		ok = ok and (r["one"].d < 6.0 and r["one"].turn > 12.0 and r["all"].d < 1.0 and not r["one"].move if tr else r["one"].d < a.d * 1.02 and r["one"].d > a.d * 0.3 and r["one"].move and r["all"].d < a.d * 0.8 and r["all"].d > 1.0) and secs_ > 60.0 and secs_ < 900.0
		check(ok, "%-18s parts matter" % id, "whole %.0f m, engine 30%% %.0f m, dead %.1f m, %s %.0f m turn %.0f, %s %.1f m, tank empty after %.0f s" % [a.d, r["engine half"].d, r["engine gone"].d, "one track" if tr else "one tyre", r["one"].d, r["one"].turn, "both tracks" if tr else "all tyres", r["all"].d, secs_])
	# turrets and guns
	var i := 0
	for id: String in ids(["wheeled", "tracked", "static"]):
		if VDB.get_def(id).turrets.is_empty() or VDB.get_def(id).turrets[0].weapons.is_empty(): continue
		var out := []; for k in 3:
			var v := world.spawn_vehicle(id, world.ground(Vector3(-400 + (i % 12) * 60, 0, 60 + (i / 12) * 60)), 0.0); i += 1; await ticks(3); var t := v.turrets[0]; var seat := 0; for q in v.def.seats.size(): if v.def.seats[q].turret == t.idx: seat = q; break
			var s := soldier("east", "rifleman", v.global_position + Vector3(0, 0, 6), 0.0); s.brain = null; s.is_human = true; v.board(s, seat); await secs(0.2)
			if k == 1: t.health = 0.0
			if k == 2: t.gun_health = 0.0
			var y0 := t.yaw; var lim: Array = t.def.yaw; var goal := y0 + deg_to_rad(minf(40.0, (float(lim[1]) - float(lim[0])) * 0.45)); if rad_to_deg(goal) > float(lim[1]): goal = y0 - deg_to_rad(minf(40.0, (float(lim[1]) - float(lim[0])) * 0.45))
			var n0 := 0; for m in t.mounts: n0 += m.total()
			t.aim = v.global_basis * C.dir_from(goal, deg_to_rad(clampf(3.0, t.def.pitch[0], t.def.pitch[1]))); t.raw = true; t.range_m = 400.0; await secs(3.0); var turned := rad_to_deg(absf(angle_difference(y0, t.yaw)))
			t.lay = {}; t.trigger = true; await secs(0.7); t.trigger = false; await ticks(3); var n1 := 0; for m in t.mounts: n1 += m.total()
			out.append([turned, n0 - n1, v.can_fight(), v.status_line()]); v.queue_free(); s.queue_free(); await ticks(2)
		check(out[0][0] > 2.0 and out[0][1] > 0 and out[1][0] < 0.5 and out[1][1] >= 0 and out[2][1] == 0 and out[2][0] > 2.0, "%-18s turret and gun" % id, "whole turns %.0f° fires %d | jammed %.1f° | gun out: fires %d, %s" % [out[0][0], out[0][1], out[1][0], out[2][1], out[2][3]])

# ================================================================ does a hit on a part break that part?
var _busy := 0
func shot() -> void:
	seed(9); var all := ids(["wheeled", "tracked", "heli", "plane"]); var res := {}; var i := 0
	for id: String in all: _shot_one(id, Vector3(-440.0 + (i % 8) * 110.0, 0, -380.0 + (i / 8) * 105.0), res); i += 1
	while _busy > 0: await ticks(1)
	md.append("\n## A hit on a part breaks that part\n\nRounds until it is gone, best of eight directions (.50 for thin skins, 30 mm for light armour, tank rounds for tanks); in brackets the directions out of eight from which it goes before the vehicle does.\n\n| Vehicle | engine | fuel tank | ammunition | wheel or track | gun | main rotor / wing | tail | instruments |\n|---|---|---|---|---|---|---|---|---|")
	for id: String in all:
		var r: Dictionary = res[id]; var line := "| %s |" % VDB.get_def(id).name; var txt := ""; var bad := []
		for k: String in ["engine", "fuel", "ammo", "run", "gun", "rotor", "tail", "inst"]:
			if not r.has(k): line += " |"; continue
			line += " %s (%d) |" % [str(r[k][0]) if r[k][0] < 99 else "–", r[k][1]]; txt += "%s %s (%d/8, hit %d%%)  " % [k, str(r[k][0]) if r[k][0] < 99 else "-", r[k][1], int(r[k][2] * 100)]
			if k != "inst" and r[k][1] < (1 if k in ["ammo", "gun", "fuel"] else 2): bad.append(k)
		md.append(line); check(bad.is_empty(), "%-20s parts can be shot out" % id, txt + (" NEVER: " + str(bad) if bad else ""))

func _shot_one(id: String, at: Vector3, res: Dictionary) -> void:
	_busy += 1; var d: Dictionary = VDB.get_def(id); var air: bool = d.kind in ["heli", "plane"]; var v: Vehicle; var out := {}; var ammo: String = {"mbt": "125sabot" if d.side == C.Side.WEST else "120sabot", "apc": "30ap", "ifv": "30ap", "aa": "30ap", "arty": "30ap"}.get(d.threat, "127n")
	var parts_ := ["engine", "fuel", "ammo", "run", "gun", "rotor", "tail", "inst"]
	for k: String in parts_:
		if air and k in ["run", "ammo"] or not air and k in ["rotor", "tail", "inst"] or k == "gun" and (d.turrets.is_empty() or d.turrets[0].weapons.is_empty() or air): continue
		var best := 99; var ways := 0; var hits := 0; var fired := 0
		for a in 8:
			if v == null or v.wrecked: if v: v.queue_free()
			if v == null or v.wrecked: v = world.spawn_vehicle(id, world.ground(at) + Vector3(0, 40.0 if air else 0.0, 0), 0.0); v.freeze_mode = RigidBody3D.FREEZE_MODE_STATIC; v.freeze = true; await ticks(2)
			v.repair(); v.fuel = 1.0; v.hull = 1000.0; var ang := a * PI / 4.0; var n := 0; var gone := false; var c := v.box.get_center()
			while n < 30 and not gone and not v.wrecked and v.hull > 999.0:
				var lp := c; match k:
					"engine", "fuel", "ammo", "tail": lp = v.points[k]
					"rotor": lp = v.rotor_hub - Vector3(0, 0.35, 0) if d.kind == "heli" else Vector3(v.half.x * 0.6, 0, 0)
					"inst": lp = Vector3(c.x, c.y, v.box.position.z + v.box.size.z * 0.12)
					"gun": lp = C.rel_xform(v.turrets[0].gun, v.model).origin.lerp(C.rel_xform(v.turrets[0].muzzle, v.model).origin, 0.45)
					"run": lp = Vector3(v.half.x, 0.45, c.z) if v.drive.tracked else (v.drive.wheels[0] as DriveGround.Wheel).rest
				if k == "rotor" and d.kind == "plane": var h: Dictionary = world.ray(v.global_transform * (lp + Vector3(0, 9, 0)), v.global_transform * (lp - Vector3(0, 3, 0)), C.L_VEHICLE, []); if h: lp = v.global_transform.affine_inverse() * (h.position as Vector3)
				lp += Vector3(C.gauss(), C.gauss(), C.gauss()) * 0.10; var tgt := v.global_transform * lp; var el := [0.12, -0.45, 0.35][n % 3] as float if air else 0.10; var from := tgt + Vector3(sin(ang) * cos(el), sin(el), cos(ang) * cos(el)) * 45.0; var h0 := v.hull; var c0 := str(v.comp) + str(v.turrets.map(func(t: Turret) -> float: return t.gun_health))
				var s := Ballistics.fire({"ammo": ammo, "pos": from, "dir": (tgt - from).normalized(), "v": DB.AMMO[ammo].v, "side": 0, "weapon": "test"}); s.dist = 100.0; n += 1; fired += 1; await until(func() -> bool: return s.dead or s.pos.distance_to(from) > 60.0, 0.5); if v.hull < h0 or str(v.comp) + str(v.turrets.map(func(t: Turret) -> float: return t.gun_health)) != c0: hits += 1
				match k:
					"gun": gone = v.turrets.is_empty() or v.turrets[0].gun_health <= 0.05
					"run": gone = v.comp.track_r <= 0.0 if v.drive.tracked else (v.drive.wheels[0] as DriveGround.Wheel).hp <= 0.0
					_: gone = v.comp[k] <= 0.05
				if v.burning >= 0.0 and not gone and k != "fuel": v.burning = -1.0; v.vis.fire(false)
			if gone: ways += 1; best = mini(best, n)
		out[k] = [best, ways, float(hits) / maxf(1, fired)]
	v.queue_free(); res[id] = out; _busy -= 1
# ================================================================ on fire
func director() -> AIDirector:
	if world.ai == null: var ai: AIDirector = load("res://src/ai/ai_director.gd").new(); world.ai = ai; world.add_child(ai)
	return world.ai as AIDirector

func fire() -> void:
	seed(21); var ai := director(); world.cam_pos = Vector3(0, 40, 0); var list := ["car_hatch", "truck_transport", "truck_fuel", "mrap_hmg", "apc_wheeled", "ifv_west", "tank_east", "tank_west", "heli_light", "heli_transport_west", "heli_attack_east", "jet_cas_west"]; var rows := []; var i := 0
	for id: String in list:
		for q in 2:
			var g := ai.spawn_crewed(id, "east", Vector3(-420.0 + (i % 12) * 75.0, 14, -60.0 + q * 130.0), 0.0, {"k": "stay"}); var v := g.vehicles[0]; if v.drive is DriveAir: v.set_engine(false); v.drive.throttle = 0.0
			rows.append({"id": id, "v": v, "crew": v.occupants.filter(func(o: Soldier) -> bool: return o != null), "out": -1.0, "boom": -1.0, "far": 0.0})
		i += 1
	await secs(1.5); for r: Dictionary in rows: r.pos = (r.v as Vehicle).global_position; (r.v as Vehicle).ignite()
	var t := 0.0
	while t < 26.0:
		await get_tree().physics_frame; t += 1.0 / 60.0
		for r: Dictionary in rows:
			var v: Vehicle = r.v; if r.out < 0.0 and v.crew_count() == 0: r.out = t
			if r.boom < 0.0 and v.wrecked: r.boom = t
			if r.boom >= 0.0 and r.far == 0.0: var far := 1e9; for o: Soldier in r.crew: if is_instance_valid(o) and not o.dead: far = minf(far, o.global_position.distance_to(v.global_position)); r.far = far
	md.append("\n## Fire\n\n| Vehicle | crew out after | blows up after | nearest crewman then | crew alive |\n|---|---|---|---|---|"); var alive := 0; var men := 0
	for r: Dictionary in rows:
		var n := 0; for o: Soldier in r.crew: if is_instance_valid(o) and not o.dead: n += 1
		alive += n; men += r.crew.size(); md.append("| %s | %.1f s | %.1f s | %s | %d of %d |" % [VDB.get_def(r.id).name, r.out, r.boom, "%.0f m" % r.far if r.far < 1e6 else "–", n, r.crew.size()])
		check(r.boom > 6.5 and r.boom < 16.5 and r.out >= 0.0 and r.out < r.boom and (r.v as Vehicle).wrecked, "%-20s burns, crew gets out, blows up" % r.id, "out %.1f s, boom %.1f s, nearest %.0f m, %d of %d alive" % [r.out, r.boom, r.far, n, r.crew.size()])
	check(alive >= men * 0.8, "most crews survive a fire", "%d of %d" % [alive, men]); for r: Dictionary in rows: (r.v as Vehicle).queue_free()
	var st := world.spawn_vehicle("static_hmg", world.ground(Vector3(0, 0, 300)), 0.0); await ticks(3); st.ignite(); await ticks(3); check(st.wrecked, "a static gun does not burn, it is gone at once"); st.queue_free()
	# put out with a repair in time
	var w := world.spawn_vehicle("truck_transport", world.ground(Vector3(60, 0, 300)), 0.0); await ticks(3); w.ignite(); await secs(3.0); w.repair(); await secs(16.0); check(not w.wrecked and w.burning < 0.0, "repairing it puts the fire out"); w.queue_free(); await ticks(2)

# ================================================================ one goes up, what about its neighbours?
func chain() -> void:
	seed(4); var z := 0; var got := {}
	for c: Array in [["car_hatch", 0.25], ["car_hatch", 3.0], ["truck_fuel", 1.5], ["truck_ammo", 3.0], ["truck_transport", 6.0], ["tank_east", 1.5], ["heli_light", 2.0]]:
		var vs: Array[Vehicle] = []; var w: float = VDB.get_def(c[0]).get("w", 0.0); var x := -300.0
		for i in 5: var v := world.spawn_vehicle(c[0], world.ground(Vector3(x, 0, -100.0 + z * 60)), 0.0); vs.append(v); w = v.half.x * 2.0; x += w + float(c[1])
		await secs(0.5); vs[2].explode(null); await secs(20.0); var n := 0; for v in vs: if v.wrecked: n += 1
		got["%s %.1f m" % [c[0], c[1]]] = n; say("five %s, %.1f m apart, the middle one blows up: %d wrecks, the others %s" % [c[0], c[1], n, str(vs.map(func(v: Vehicle) -> float: return snappedf(v.hull, 0.01)))]); for v in vs: v.queue_free()
		z += 1
	check(got["car_hatch 0.2 m"] >= 2 and got["car_hatch 3.0 m"] == 1, "cars set each other off only when they nearly touch", str(got)); check(got["truck_fuel 1.5 m"] >= 3 and got["truck_ammo 3.0 m"] >= 3, "fuel and ammunition trucks take the neighbours along"); check(got["truck_transport 6.0 m"] == 1 and got["tank_east 1.5 m"] == 1, "a parked column with gaps is safe")
	md.append("\n## Chain reactions\n\n| Five in a row | gap | wrecks after the middle one blows up |\n|---|---|---|"); for k: String in got: md.append("| %s | %s | %d |" % [VDB.get_def(k.split(" ")[0]).name, k.substr(k.find(" ") + 1), got[k]])

# ================================================================ crashes
func crash() -> void:
	seed(8); var sp := [3.0, 5.0, 7.0, 9.0, 12.0, 16.0, 22.0]; md.append("\n## Hard landings\n\nHull left after hitting the ground level at so many m/s (✕ = burns or explodes; ☠ = pilot dead).\n\n| Helicopter |" + "".join(sp.map(func(s: float) -> String: return " %d |" % int(s))) + "\n|---|" + "---|".repeat(sp.size())); var i := 0
	for id: String in ids(["heli"]):
		var line := "| %s |" % VDB.get_def(id).name; var txt := ""; var hulls := []; var dead := []; var vs: Array[Vehicle] = []
		for k in sp.size(): var v := put(id, Vector3(-420.0 + k * 60, 0, -395.0 + i * 36), 0.0, false); v.drive.lift = -1.0; vs.append(v)
		await secs(1.0); for k in sp.size(): var v := vs[k]; v.global_position.y += 1.2; v.linear_velocity = Vector3(0, -sp[k], 0); v._pv = v.linear_velocity; v.reset_physics_interpolation()
		var who := vs.map(func(v: Vehicle) -> Soldier: return v.driver()); await secs(2.0)
		for k in sp.size(): var out := vs[k].wrecked or vs[k].burning >= 0.0; var o: Soldier = who[k]; hulls.append(0.0 if out else vs[k].hull); dead.append(o.dead); line += " %s%s |" % ["✕" if out else "%d %%" % int(vs[k].hull * 100), " ☠" if o.dead else ""]; txt += "%d: %s%s  " % [int(sp[k]), "X" if out else "%.2f" % vs[k].hull, " dead" if o.dead else ""]; vs[k].queue_free()
		md.append(line); i += 1; var ok: bool = hulls[0] > 0.97 and hulls[1] > 0.75 and hulls[2] > 0.5 and hulls[4] < 0.75 and hulls[6] <= 0.0 and not dead[1] and not dead[2]; for k in sp.size() - 1: ok = ok and hulls[k + 1] <= hulls[k] + 0.03
		check(ok, "%-20s hard landings" % id, txt)
	# into a concrete wall
	md.append("\n## Into a wall\n\nHull left / driver after hitting concrete at so many km/h.\n\n| Vehicle | 25 | 50 | 80 | 110 |\n|---|---|---|---|---|"); var wall := StaticBody3D.new(); wall.collision_layer = C.L_WORLD; var cs := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(3.0, 8.0, 900.0); cs.shape = b; wall.add_child(cs); world.add_child(wall); wall.global_position = Vector3(60, 16, 0); i = 0
	for id: String in ["car_hatch", "jeep", "truck_transport", "mrap", "apc_wheeled", "ifv_east", "tank_west", "quad"]:
		var vs: Array[Vehicle] = []; var ks := [25.0, 50.0, 80.0, 110.0]; for k in 4: var v := put(id, Vector3(30.0, 0, -300.0 + i * 60 + k * 14), -PI / 2); vs.append(v)
		await secs(0.8); for k in 4: vs[k].linear_velocity = Vector3(ks[k] / 3.6, 0, 0); vs[k]._pv = vs[k].linear_velocity
		var who := vs.map(func(v: Vehicle) -> Soldier: return v.driver()); await secs(4.0); var txt := ""; var line := "| %s |" % VDB.get_def(id).name; var hs := []; var ds := []
		for k in 4: var out := vs[k].wrecked or vs[k].burning >= 0.0; var o: Soldier = who[k]; hs.append(0.0 if out else vs[k].hull); ds.append(o.dead); line += " %s%s |" % ["✕" if out else "%d %%" % int(vs[k].hull * 100), " ☠" if o.dead else (" out cold" if o.unconscious else "")]; txt += "%d km/h: %s%s  " % [int(ks[k]), "X" if out else "%.2f" % vs[k].hull, " dead" if o.dead else (" out cold" if o.unconscious else "")]; vs[k].queue_free()
		md.append(line); i += 1; check(hs[0] > 0.7 and hs[3] < hs[1] and hs[1] <= hs[0] + 0.02 and not ds[0] and not ds[1], "%-20s into a wall" % id, txt)
	wall.queue_free(); await ticks(2)
	# planes: wheels up on the belly, then nose first
	i = 0
	for id: String in ids(["plane"]):
		var d := VDB.get_def(id); var v := put(id, Vector3(-450, 0, -272.0 + i * 15), -PI / 2, false); await ticks(3); var o := v.driver(); v.drive.gear_down = false; v.drive.gear_t = 0.0; v.drive.landed = false; v.global_position = Vector3(-450, 15.6 - v.box.position.y, -272.0 + i * 15); v.linear_velocity = Vector3(float(d.stall) * 1.05, -1.5, 0); v._pv = v.linear_velocity; v.angular_velocity = Vector3.ZERO; v.reset_physics_interpolation(); await secs(26.0)
		var belly := [v.hull, v.wrecked or v.burning >= 0.0, o.dead, v.linear_velocity.length(), v.global_position.x + 450.0]; v.queue_free()
		var u := put(id, Vector3(-300 + i * 90, 0, 200), 0.0, false); await ticks(3); u.global_transform = Transform3D(Basis(Vector3.RIGHT, -1.0), Vector3(-300 + i * 90, 60, 200)); u.linear_velocity = -u.global_basis.z * 90.0; u._pv = u.linear_velocity; await secs(4.0)
		check(not belly[1] and not belly[2] and belly[0] > 0.10 and belly[0] < 0.95 and belly[3] < 3.0, "%-20s belly landing" % id, "hull %.2f, slid %.0f m, %.1f m/s left%s" % [belly[0], belly[4], belly[3], ", pilot dead" if belly[2] else ""]); check(u.wrecked, "%-20s nose first into the ground explodes" % id); u.queue_free(); i += 1

# ================================================================ helicopters shot at in flight
const GUNS := {"762r": ["7.62 mm machine gun", 11.0, 0.9], "127n": [".50 machine gun", 9.0, 1.1], "145": ["14.5 mm machine gun", 9.0, 1.1], "23hei": ["23 mm twin gun", 12.0, 1.4], "30ap": ["30 mm autocannon", 4.0, 1.2], "pg7": ["RPG-7", 1.0, 0.9], "stinga": ["AA missile", 0.4, 0.0]}
## A gunner on the ground keeps hitting a passing helicopter until something important breaks. What is it, and does the crew get down alive?
func air() -> void:
	seed(int(args.get("seed", "33"))); var ai := director(); world.cam_pos = Vector3(0, 60, 0); var list := ids(["heli"]); var only: String = args.get("gun", ""); var copies := int(args.get("n", "4"))
	md.append("\n## Helicopters shot at in flight\n\nAI pilots, 40–60 m up at 90 km/h or more; the gunner stops as soon as something important is broken.\n\n| Shot at with | hits needed | engine | tail rotor | main rotor | fuel | fire | pilot | shot to pieces | crew alive afterwards | helicopter saved |\n|---|---|---|---|---|---|---|---|---|---|---|"); var sums := {}
	for g: String in GUNS:
		if only != "" and g not in only.split(","): continue
		var rows := []; var lane := 0
		for k in copies: for id: String in list: _air_one(id, g, lane, rows); lane += 1
		await ticks(5); while _busy > 0: await ticks(1)
		var first := {}; var men := 0; var alive := 0; var saved := 0; var hits := 0.0; var bad := []
		for r: Dictionary in rows:
			first[r.first] = int(first.get(r.first, 0)) + 1; men += r.men; alive += r.alive; hits += r.hits; if r.hull > 0.0 and not r.wreck: saved += 1
			if args.get("v", "0") == "1": say("%-20s %-7s %2d hits  first %-7s hull %.2f at %.0f m %.0f m/s  -> down after %.0f s at %.1f m/s, hull %.2f%s, %d of %d alive  comp %s" % [r.id, g, r.hits, r.first, r.h0, r.alt, r.sp, r.t, r.touch, r.hull, " WRECK" if r.wreck else "", r.alive, r.men, r.comp])
		var n := rows.size(); var line := "| %s | %.1f |" % [GUNS[g][0], hits / n]; for k: String in ["engine", "tail", "rotor", "fuel", "fire", "pilot", "hull"]: line += " %s |" % ("%d %%" % roundi(100.0 * first.get(k, 0) / n) if first.get(k, 0) > 0 else "–")
		md.append(line + " %d of %d | %d of %d |" % [alive, men, saved, n]); say("%-22s %.1f hits, first %s, alive %d of %d, saved %d of %d" % [GUNS[g][0], hits / n, str(first), alive, men, saved, n]); sums[g] = {"first": first, "alive": float(alive) / men, "saved": float(saved) / n, "hits": hits / n, "n": n}; await _sweep()
		var gone := float(first.get("hull", 0)) / n; var big: bool = float(GUNS[g][1]) <= 1.0
		var luck := 0.35 / sqrt(float(n))      # a small sample may be off by that much: --n=8 gives a firm answer
		check(gone <= (0.75 if big else (0.5 if g == "30ap" else 0.34)) + luck * 0.5 and float(alive) / men >= (0.25 if big else 0.55) - luck, "%s: %s" % [GUNS[g][0], "not every hit is the end" if big else "parts fail before the airframe, most of the crew gets home"], "%d of %d shot to pieces at once, %d of %d alive, %d of %d landed" % [first.get("hull", 0), n, alive, men, saved, n])

func _air_one(id: String, ammo: String, lane: int, rows: Array) -> void:
	_busy += 1; var ai := director(); var z := -370.0 + (lane % 12) * 38.0 + (lane / 12) * 19.0; var x := -330.0 - (lane / 12) * 140.0
	for i in 12: if not world.veg.trunks_near(Vector3(x, 14, z), 20.0).is_empty(): x += 12.0
	var g := ai.spawn_crewed(id, "east", Vector3(x, 14, z), -PI / 2, {"k": "move", "p": Vector3(640, 14, z)}); var v := g.vehicles[0]; var crew: Array = v.occupants.filter(func(o: Soldier) -> bool: return o != null); var r := {"id": id, "men": crew.size(), "hits": 0, "first": "none"}
	await until(func() -> bool: return v.wrecked or v.altitude() > 38.0 and v.linear_velocity.length() > 25.0, 40.0); var t := 0.0; var gap := 0.0; var a: Dictionary = DB.AMMO[ammo]; var h0 := [v.hull]; var sum := 0.0
	r.alt = v.altitude(); r.sp = v.linear_velocity.length(); if v.altitude() < 20.0: say("DID NOT TAKE OFF: %s at %s, hull %.2f, last hit %s, near: %s, trees %d" % [id, str(v.global_position), v.hull, str(v.last_hit_by), str(Array(world.structs.near(v.global_position, 20.0)).map(func(q: int) -> String: return world.structs.items[q].type)), world.veg.trunks_near(v.global_position, 14.0).size()])
	var pilot := v.driver(); var from := Vector3(v.global_position.x + 60.0, 15.5, z + (170.0 if lane % 2 == 0 else -170.0))
	while t < 25.0 and r.first == "none" and not (r.hits > 0 and float(GUNS[ammo][1]) <= 1.0 and t > 3.0):
		await get_tree().physics_frame; t += 1.0 / 60.0; gap -= 1.0 / 60.0
		if v.hull != h0[0]: r.hits += 1; h0[0] = v.hull
		if v.wrecked or v.hull <= 0.0: r.first = "hull"
		elif pilot == null or pilot.dead or pilot.unconscious: r.first = "pilot"
		elif v.burning >= 0.0: r.first = "fire"
		else:
			for k: String in ["engine", "tail", "rotor", "fuel"]: if v.comp[k] <= (0.05 if k != "rotor" else 0.25): r.first = k
		if gap > 0.0 or r.first != "none" or r.hits > 0 and float(GUNS[ammo][1]) <= 1.0: continue            # one rocket, one hit
		gap = 1.0 / float(GUNS[ammo][1]); from.x = v.global_position.x + 40.0; var c := v.global_transform * v.box.get_center(); var fly := Ballistics.flat_path(a, a.v, 0.0, from.distance_to(c)).y if a.get("guide", "") == "" else 0.0
		var aim := c + v.linear_velocity * fly + Vector3(0, -Ballistics.flat_path(a, a.v, 0.0, from.distance_to(c)).x if a.get("guide", "") == "" else 0.0, 0) + v.global_basis * Vector3(0, C.gauss() * 0.5, C.gauss() * v.half.z * 0.5) * float(GUNS[ammo][2])
		var s := Ballistics.fire({"ammo": ammo, "pos": from, "dir": (aim - from).normalized(), "v": a.v, "side": C.Side.WEST, "weapon": "test", "target": v if a.get("guide", "") != "" else null, "tracer": true}); if a.has("thrust") and a.get("guide", "") == "": s.dist = 100.0
	r.h0 = v.hull; r.comp = str(v.comp); var t2 := 0.0; var hit := 0.0
	while t2 < 60.0 and not v.wrecked and v.crew_count() > 0 and not (v.drive as DriveAir).landed: await get_tree().physics_frame; t2 += 1.0 / 60.0; hit = v.linear_velocity.y
	r.touch = hit; await secs(6.0); r.t = t2; r.hull = v.hull; r.wreck = v.wrecked; await secs(12.0); r.wreck = v.wrecked; var n := 0
	for o: Soldier in crew: if is_instance_valid(o) and not o.dead: n += 1
	r.alive = n; rows.append(r); _busy -= 1

func _sweep() -> void:
	for g in world.ai.groups.duplicate(): for m: Soldier in g.members.duplicate(): if is_instance_valid(m): m.queue_free()
	for v: Vehicle in world.vehicles.duplicate(): if is_instance_valid(v): v.queue_free()
	world.ai.groups.clear(); world.ai.brains.clear(); world.ai.crews.clear(); await ticks(5)
