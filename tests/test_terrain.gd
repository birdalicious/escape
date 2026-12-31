extends BaseTest
func run() -> void:
	await load_world(); var d := world.data; var rng := RandomNumberGenerator.new(); rng.seed = 3; var worst := 0.0; var n := 0
	for i in 400:
		var x := rng.randf_range(-1000, 1000); var z := rng.randf_range(-1000, 1000); var h := world.ray(Vector3(x, 400, z), Vector3(x, -100, z), C.L_WORLD, [])
		if h and world.material_of(h) == "terrain": n += 1; worst = maxf(worst, absf(h.position.y - d.height(x, z)))
	check(n > 350, "terrain rays hit", str(n)); check(worst < 0.02, "height() matches physics", "worst %.4f m" % worst)
	# places named by the map itself, so this works on any map
	var ways: Array = []; for l: Dictionary in world.locations: if l.kind == "airfield" and l.slots.has("runway"): ways.append(l.slots.runway)
	if ways.is_empty(): ways = world.runways
	for q: Variant in ways: var a := _v(q[0]); var b := _v(q[1]); var kinds := {}; for i in 21: var p := a.lerp(b, i / 20.0); kinds[d.surface(p.x, p.z)] = true
	check(ways.size() > 0, "runways", "%d" % ways.size())
	for l: Dictionary in world.data.meta.lakes: check(world.water_depth(Vector3(l.x, l.y - 1.5, l.z)) > 1.0, "lake has water: %s" % l.get("name", "lake"), "%.2f m" % world.water_depth(Vector3(l.x, l.y - 1.5, l.z)))
	var g := world.ground(Vector3(d.meta.spawn[0], 0, d.meta.spawn[1])); var far := Vector3.INF
	var fd := 0.0; for e: Dictionary in world.roads.edges: var p2: Vector2 = e.pts[0]; var q3 := Vector3(p2.x, 0, p2.y); var l := q3.distance_to(g); if l > fd and l < 3000.0: far = q3; fd = l
	var r := world.roads.route(g, far); check(r.size() > 10, "road route", "%d pts, %.0f m" % [r.size(), RoadGraph.length(r)])
	var t0 := Time.get_ticks_usec(); var p3 := world.nav.local_path(g, world.ground(g + Vector3(90, 0, 60))); check(p3.size() > 0, "local path", "%d pts, %.1f ms" % [p3.size(), (Time.get_ticks_usec() - t0) / 1000.0])
	t0 = Time.get_ticks_usec(); p3 = world.nav.local_path(world.ground(g + Vector3(4, 0, 3)), world.ground(g + Vector3(85, 0, 66))); check(p3.size() > 0, "second path (cached region)", "%.1f ms" % ((Time.get_ticks_usec() - t0) / 1000.0))
	var spot := Vector3.INF; var tr := []
	for i in 300: var x := rng.randf_range(-0.42, 0.42) * d.size; var z := rng.randf_range(-0.42, 0.42) * d.size; if d.forest(x, z) > 0.6: spot = world.ground(Vector3(x, 0, z)); tr = world.veg.trunks_near(spot, 60.0); if tr.size() > 5: break
	if check(tr.size() > 5, "trees in the forest", "%d at %s" % [tr.size(), spot]):
		world.veg.need_colliders([spot] as Array[Vector3]); await ticks(2); var c: Vector3 = tr[0][0]; var h2 := world.ray(c + Vector3(-3, 1.5, 0), c + Vector3(3, 1.5, 0), C.L_TREE); check(not h2.is_empty() and world.material_of(h2) == "tree", "trunk collides", str(h2.get("position", "-")))
	t0 = Time.get_ticks_usec(); for i in 10000: d.height(i * 0.1, 3.0)
	print("  height(): %.2f us" % ((Time.get_ticks_usec() - t0) / 10000.0))

func _v(a: Variant) -> Vector3: return a if a is Vector3 else Vector3(a[0], a[1], a[2])
