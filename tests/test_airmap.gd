extends BaseTest
## Aircraft of the AI over the whole map: from every helipad and hangar to far places and home again, without meeting a hill.
func run() -> void:
	await load_world(args.get("map", "gloopnarus")); world.ai = AIDirector.new(); world.add_child(world.ai); var rng := RandomNumberGenerator.new(); rng.seed = int(args.get("seed", "1")); var kinds: String = args.get("part", "heli"); var rows := []
	var ids := {"heli": ["heli_transport_east", "heli_attack_east", "heli_light", "heli_transport_west", "heli_attack_west", "heli_light_armed"], "jet": ["jet_cas_east", "jet_fighter", "jet_cas_west"], "plane": ["plane_light"]}[kinds] as Array; var i := 0; var goals: Array = world.locations.filter(func(l: Dictionary) -> bool: return l.kind in ["town", "comms", "camp", "extraction", "mortar"])
	for l: Dictionary in world.locations:
		for q: Dictionary in l.slots.get("park", []):
			if q.cls != kinds: continue
			var p := Vector3(q.x, q.y, q.z); var g: Dictionary = goals[rng.randi() % goals.size()]; for k in 20: if C.flat(Vector3(g.x, 0, g.z) - p).length() > 7000.0: g = goals[rng.randi() % goals.size()]
			var gp := world.ground(Vector3(g.x, 0, g.z)); var gr: AIGroup = world.ai.spawn_crewed(ids[i % ids.size()], "east", world.ground(p), deg_to_rad(q.yaw), {"k": "move" if kinds != "heli" or i % 2 == 0 else "insert", "p": gp, "then": {"k": "stay", "p": gp}}, ["leader", "rifleman"] if kinds == "heli" and i % 2 == 1 and ids[i % ids.size()] in ["heli_transport_east", "heli_transport_west", "heli_light"] else [])
			gr.pinned = true; if args.has("dbg") and g.id == args.dbg: pass
			gr.give({"k": "rtb", "p": p}, false); rows.append({"g": gr, "v": gr.vehicles[0], "id": ids[i % ids.size()], "from": l.id, "to": g.id, "d": C.flat(gp - p).length(), "gp": gp, "home": p, "near": INF, "low": INF, "last": p}); i += 1
	print("  %d aircraft" % rows.size()); var lim := float(args.get("t", "420" if kinds == "heli" else "560")); var t := 0.0
	while t < lim and rows.any(func(r: Dictionary) -> bool: return not r.has("end")):
		await secs(1.0); t += 1.0
		for r: Dictionary in rows:
			if r.has("end"): continue
			var v: Vehicle = r.v if is_instance_valid(r.v) else null
			if v == null or v.wrecked: r["end"] = "CRASH after %.0f s near %s" % [t, r.last]; continue
			var pl: AIPilot = world.ai.crew_of(v).pilot; if args.has("v") and int(t) % 10 == 0 and (args.get("to", r.to) == r.to) and r.near < 500.0: print("   %3.0f s %s -> %s at %s alt %.1f v %.1f %s dest %s lz %s seek %d tilt %.0f landed %s orders %s crew %d" % [t, r.id, r.to, v.global_position.round(), v.altitude(), v.linear_velocity.length(), pl.mode, pl.dest.round(), pl.lz.round(), pl.seek, rad_to_deg(acos(clampf(v.global_basis.y.y, -1.0, 1.0))), pl.dr.landed, (r.g as AIGroup).orders.map(func(o: Dictionary) -> String: return o.k), v.crew_count()])
			r.last = v.global_position.round(); r.near = minf(r.near, C.flat(v.global_position - (r.gp as Vector3)).length()); if v.linear_velocity.length() > 15.0: r.low = minf(r.low, v.altitude())
			if r.near < (150.0 if kinds == "heli" else 1500.0) and C.flat(v.global_position - (r.home as Vector3)).length() < (60.0 if kinds == "heli" else 900.0) and v.altitude() < 3.0 and v.linear_velocity.length() < 3.0: r["end"] = "home after %.0f s" % t; r["ok"] = true
	for r: Dictionary in rows: check(r.has("ok"), "%-19s %s -> %s %.1f km" % [r.id, r.from, r.to, r.d / 1000.0], "%s, closest %.0f m, lowest %.0f m%s" % [r.get("end", "still out"), r.near, r.low, "" if r.has("end") else " at %s, %s, orders %s" % [r.last, world.ai.crew_of(r.v).pilot.mode, (r.g as AIGroup).orders.map(func(o: Dictionary) -> String: return o.k)]])
