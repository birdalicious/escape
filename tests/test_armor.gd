extends BaseTest
## Weapon against vehicle: how many hits it takes, and a sanity check of who can hurt whom. Many firing points run at once.

var busy := 0; var rows := {}; var free_: Array[Vector3] = []

func job(vid: String, ammo: String, fname: String, from_deg: float, maxn: int, at: Vector3) -> void:
	busy += 1; var v := world.spawn_vehicle(vid, world.ground(at), 0.0); v.freeze_mode = RigidBody3D.FREEZE_MODE_STATIC; v.freeze = true; await ticks(2); var a: Dictionary = DB.AMMO[ammo]; var n := 0; var ang := deg_to_rad(from_deg); var h := 0.75 if v.mass < 2500.0 else 1.25
	for i in v.def.seats.size(): if i < 3: var s := soldier("east", "crew", at + Vector3(5, 0, 8)); s.brain = null; s.is_human = true; v.board(s, i)
	var mob := -1; var cd := -1; var pens := [0]; v.debug_log = func(k: String, _s: Object, d: Dictionary) -> void: if k == "pen" or k == "heat" and d.pen > d.armor:
			pens[0] += 1; if args.get("v", "0") == "1": print("    %s/%s %s: %s by %s through %.1f mm with %.1f, facet %d, at %v   engine %.2f fuel %.2f ammo %.2f" % [vid, ammo, fname, k, _s.id, d.armor, d.pen, d.facet, (v.global_transform.affine_inverse() * _s.pos).snappedf(0.01), v.comp.engine, v.comp.fuel, v.comp.ammo])
	while n < maxn and not v.wrecked and v.burning < 0.0:
		var tgt := v.global_transform * Vector3(0, h, 0) + Vector3(C.gauss() * 0.3, C.gauss() * 0.15, C.gauss() * 0.5); var dist := 45.0; var dir := Vector3(sin(ang), 0, -cos(ang)); var from := tgt + dir * dist; from.y += 0.3; var vel: float = a.v
		if a.has("thrust"): vel = maxf(a.v, minf(a.get("vmax", 290.0), 290.0))
		var d := (tgt - from).normalized(); d = d.rotated(d.cross(Vector3.UP).normalized(), Ballistics.zero_angle(ammo, vel, dist, 0.0)); var s := Ballistics.fire({"ammo": ammo, "pos": from, "dir": d, "v": vel, "side": 0, "weapon": "test"}); s.dist = 100.0; s.guide = ""; n += 1; for o in world.vehicles: if o != v: s.ignore.append(o.get_rid())      # the neighbours have their own shooters
		await until(func() -> bool: return s.dead, 1.0)
		if mob < 0 and (not v.can_move() or v.comp.engine <= 0.05): mob = n
		if cd < 0 and v.crew_count() == 0: cd = n
	var key := vid + "/" + ammo; if not rows.has(key): rows[key] = {}
	rows[key][fname] = [n if v.wrecked or v.burning >= 0.0 else -1, mob, cd, v.hull, pens[0], n]; v.queue_free(); await ticks(2); free_.append(at); busy -= 1

func run() -> void:
	await load_world(); seed(3); var part: String = args.get("part", ""); var jobs := []
	var W := {"small": [["556", 60], ["762n", 60], ["127n", 60], ["145", 45]], "auto": [["25ap", 40], ["30ap", 40], ["30he", 40], ["40hv", 30]], "at": [["pg7", 8], ["law", 8], ["konkurs", 6], ["120sabot", 6], ["125sabot", 6], ["125heat", 6]]}
	for vid: String in (args.id as String).split(",") if args.has("id") else ["car_hatch", "truck_transport", "mrap", "apc_wheeled", "ifv_east", "ifv_west", "tank_east", "tank_west", "heli_transport_west"]:
		for grp: String in W: if part in ["", grp]: for w: Array in W[grp]: for f: Array in [["front", 0.0], ["side", 90.0], ["rear", 180.0]]: jobs.append([vid, w[0], f[0], f[1], w[1]])
	for z in 5: for x in 8: free_.append(Vector3(-490 + x * 140.0, 0, -440 + z * 80.0 + (80.0 if z > 1 else 0.0)))
	var i := 0
	while i < jobs.size() or busy > 0:
		while i < jobs.size() and not free_.is_empty(): var j: Array = jobs[i]; job(j[0], j[1], j[2], j[3], j[4], free_.pop_front()); i += 1
		await ticks(1)
	for k: String in rows:
		var r: Dictionary = rows[k]; var line := "  %-30s" % k
		for f: String in ["front", "side", "rear"]: line += " | %-5s kill %2d stop %2d crew %2d pen %2d/%-2d hull %.2f" % [f, r[f][0], r[f][1], r[f][2], r[f][4], r[f][5], r[f][3]]
		print(line)
	for key: String in rows:
		var res: Dictionary = rows[key]; var best := 999; for k: String in res: if res[k][0] > 0: best = mini(best, res[k][0])
		match key:
			"tank_east/556", "tank_west/556", "tank_west/762n", "tank_east/127n", "tank_west/127n", "tank_east/145", "tank_west/145", "ifv_west/762n", "ifv_east/762n", "apc_wheeled/762n", "apc_wheeled/556": check(best == 999, key + " shrugs it off")
			"car_hatch/556": check(best > 12, key + " takes many hits", str(best))
			"mrap/556", "mrap/762n": check(best == 999, key + " armour holds")
			"apc_wheeled/127n", "apc_wheeled/145": check(best < 60, key + " beats a light APC", str(best))
			"ifv_east/30ap", "ifv_west/30ap", "ifv_east/25ap": check(best <= 16, key + " autocannon kills IFVs", str(best))
			"tank_east/30ap", "tank_west/30ap": check(res.front[0] < 0 and res.side[0] < 0, key + " tank armour stops autocannon from front and side")
			"tank_east/pg7", "tank_west/pg7": check((res.front[0] < 0 or res.front[0] > 3) and res.side[0] > 1, key + " needs side or rear hits", str([res.front[0], res.side[0], res.rear[0]]))
			"ifv_east/pg7", "apc_wheeled/pg7", "ifv_west/pg7": check(best <= 3, key + " RPG kills light armour", str(best))
			"tank_east/120sabot", "tank_west/125sabot": check(res.side[0] > 0 and res.side[0] <= 3 and (res.front[0] < 0 or res.front[0] >= 1), key + " tank duel", str([res.front[0], res.side[0], res.rear[0]]))
			"tank_east/konkurs", "tank_west/konkurs": check(best <= 3, key + " heavy missile", str(best))
			"heli_transport_west/127n": check(best < 60, key + " heavy MG downs a helicopter", str(best))
			"truck_transport/pg7", "car_hatch/pg7", "mrap/pg7": check(best <= 2, key + " rocket destroys soft vehicles", str(best))
