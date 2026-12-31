class_name PlaceMaker
extends RefCounted
## Names and fills the places of an imported map: towns with their streets, farms, and the spots inside every military site.

const TYPES := {"namecitycapital": "city", "citycenter": "center", "namecity": "town", "namevillage": "village", "namelocal": "local", "hill": "hill", "mount": "hill", "airport": "airport"}
const RANK := {"city": 4, "town": 3, "village": 2, "airport": 1, "local": 1, "center": 0, "hill": 0}
const REACH := {"city": 1000.0, "town": 620.0, "village": 400.0, "local": 230.0}; const PULL := {"city": 1.7, "town": 1.3, "village": 1.0, "local": 0.75}
const N := {"city": {"park": 40, "guard": 10, "loop": 4, "spawn": 12, "loot": 4}, "town": {"park": 16, "guard": 6, "loop": 3, "spawn": 8, "loot": 2}, "village": {"park": 6, "guard": 3, "loop": 2, "spawn": 5, "loot": 1}, "hamlet": {"park": 2, "guard": 1, "loop": 1, "spawn": 3, "loot": 0}}
const SPARE := ["Bobrovka", "Grumblino", "Plopsk", "Wobblev", "Squishino", "Pudlovo", "Blinovka", "Kashovo", "Droopnik", "Slurpino", "Jellyov", "Tubbino", "Mumblev", "Borschevo", "Snorkino", "Fluffovka", "Gurglev", "Dozovo", "Lumpino", "Pickleva", "Turnipovka", "Honkovo", "Bumblev", "Muddlino"]
var m: ArmaMap; var tally := {}; var out: Array = []; var rng := RandomNumberGenerator.new()

static func read_names(map: ArmaMap) -> Array[Dictionary]:
	var o: Array[Dictionary] = []; var list: Variant = map.cfg.get("names"); if not list is Dictionary: return o
	for k: String in list:
		if not list[k] is Dictionary: continue
		var d: Dictionary = list[k]; var t := str(d.get("type", "")).to_lower(); if not d.get("position") is Array or (d.position as Array).size() < 2: continue
		var kind: String = TYPES.get(t, ""); if kind == "" and t == "": kind = "city" if k.begins_with("acityc") else ("town" if k.begins_with("city") else ("village" if k.begins_with("vill") else ("hill" if k.begins_with("hill") else "")))
		if kind == "": continue
		var nm := str(d.get("name", "")).strip_edges(); if nm == "" or nm.begins_with("$"): nm = k.get_slice("_", 1).capitalize() if k.contains("_") else k.capitalize()
		var at := Vector2(float(d.position[0]) + map.ox, map.oz - float(d.position[1])); if not map.inside(at.x, at.y): continue
		var twin := false
		for e in o: if e.name == nm and (e.at as Vector2).distance_to(at) < 900.0:
			twin = true; if RANK[kind] > RANK[e.type]: e.type = kind; e.at = at
		if not twin: o.append({"name": nm, "type": kind, "at": at})
	for e in o: if e.type == "center": e.type = "town"
	return o

func run(map: ArmaMap) -> Array:
	m = map; rng.seed = 90210; var towns := _towns(); _farms(towns)
	for s in m.sites: _site(s)
	for n in m.names: if n.type == "hill": m.hills.append({"name": n.name, "x": snappedf(n.at.x, 0.1), "y": snappedf(m.y(n.at.x, n.at.y), 0.1), "z": snappedf(n.at.y, 0.1)})
	return out

func _p(p: Vector2) -> Array: return [snappedf(p.x, 0.01), snappedf(p.y, 0.01)]

func _spot(p: Vector2, yaw: float, tag: String, what: String, dy := 0.0) -> Dictionary:
	return {"x": snappedf(p.x, 0.01), "y": snappedf(m.y(p.x, p.y) + dy, 0.001), "z": snappedf(p.y, 0.01), "yaw": snappedf(wrapf(yaw, -180.0, 180.0), 0.1), tag: what}

# ================================================================ towns
func _towns() -> Array:
	var c: Array[Dictionary] = []; for n in m.names: if REACH.has(n.type): c.append({"name": n.name, "type": n.type, "at": n.at, "homes": PackedVector2Array()})
	if c.size() < 2: c = _clusters()
	var lost := PackedVector2Array()
	for h in m.homes:
		var best := -1; var bd := INF
		for i in c.size(): var d := (c[i].at as Vector2).distance_to(h); if d < REACH[c[i].type] and d / PULL[c[i].type] < bd: bd = d / PULL[c[i].type]; best = i
		if best < 0: lost.append(h)
		else: var l: PackedVector2Array = c[best].homes; l.append(h); c[best].homes = l
	left = lost; var done: Array = []
	for t in c:
		var l: PackedVector2Array = t.homes; if l.size() < 3: left.append_array(l); continue
		var mid := Vector2.ZERO; for h in l: mid += h
		mid /= l.size(); var ds := PackedFloat32Array(); for h in l: ds.append(mid.distance_to(h))
		ds.sort(); var r := clampf(ds[int(ds.size() * 0.88)] * 1.1 + 25.0, 90.0, 620.0); var size := "city" if l.size() >= 90 else ("town" if l.size() >= 34 else ("village" if l.size() >= 9 else "hamlet")); if t.type == "city" and size == "town": size = "city"
		var o := {"id": "town_%d" % done.size(), "kind": "town", "name": t.name, "x": snappedf(mid.x, 0.1), "y": snappedf(m.y(mid.x, mid.y), 0.01), "z": snappedf(mid.y, 0.1), "yaw": 0.0, "radius": snappedf(r, 1.0), "size": size, "slots": _streets(mid, r, N[size])}; done.append(o); out.append(o); tally[size] = tally.get(size, 0) + 1
	return done
var left := PackedVector2Array()

func _clusters() -> Array[Dictionary]:                      # a map without names: the densest groups of houses
	var o: Array[Dictionary] = []; var g := {}; for h in m.homes: var k := Vector2i(floori(h.x / 250.0), floori(h.y / 250.0)); g[k] = g.get(k, 0) + 1
	var ks := g.keys(); ks.sort_custom(func(a: Vector2i, b: Vector2i) -> bool: return g[a] > g[b])
	for k: Vector2i in ks:
		if g[k] < 4 or o.size() >= 40: break
		var at := (Vector2(k) + Vector2(0.5, 0.5)) * 250.0; if o.any(func(e: Dictionary) -> bool: return (e.at as Vector2).distance_to(at) < 700.0): continue
		o.append({"name": SPARE[o.size() % SPARE.size()] + ("" if o.size() < SPARE.size() else " II"), "type": "town" if g[k] > 14 else "village", "at": at, "homes": PackedVector2Array()})
	return o

func _free(p: Vector2, r: float) -> bool: return m.inside(p.x, p.y, 20.0) and m.y(p.x, p.y) > 0.4 and not m.in_box(p.x, p.y, r) and m.slope(p.x, p.y, 3.0) < 0.3 and not m.in_site(p.x, p.y) and not m.by_rail(p, minf(r, 1.2))

static func _apart(taken: Array[Vector2], p: Vector2, d: float) -> bool:
	for q in taken: if q.distance_to(p) < d: return false
	return true

func _streets(c: Vector2, r: float, want: Dictionary) -> Dictionary:
	var s := {"park": [], "static": [], "guard": [], "patrol": [], "loot": [], "spawn": [], "gate": _p(c)}; var pts: Array[Array] = []; var seen := {}; var n := ceili(r / 60.0) + 1; var k0 := Vector2i(floori(c.x / 60.0), floori(c.y / 60.0))
	for j in range(-n, n + 1): for i in range(-n, n + 1): for q: Vector2i in m.net._find.get(k0 + Vector2i(i, j), []):
		if seen.has(q): continue
		seen[q] = true; var e := m.net.edges[q.x]; var p: PackedVector2Array = e.pts; if q.y >= p.size() or p[q.y].distance_to(c) > r: continue
		var a := p[maxi(0, q.y - 1)]; var b := p[mini(p.size() - 1, q.y + 1)]; if a.distance_to(b) > 0.5: pts.append([p[q.y], (b - a).normalized(), float(e.w), q.y == 0 or q.y == p.size() - 1])
	if pts.is_empty():
		var e := m.net.nearest(c, 3000.0); if e.size(): s.gate = _p(m.net.edges[e[0]].pts[e[1]])
	else:
		for i in range(pts.size() - 1, 0, -1): var j := rng.randi() % (i + 1); var t := pts[i]; pts[i] = pts[j]; pts[j] = t
		var far := pts[0]; for q in pts: if (q[0] as Vector2).distance_to(c) > (far[0] as Vector2).distance_to(c): far = q
		s.gate = _p(far[0])
	var taken: Array[Vector2] = []
	for q in pts:
		if s.park.size() >= want.park: break
		if q[3]: continue
		var sd := 1.0 if rng.randf() < 0.5 else -1.0; var side := Vector2(-q[1].y, q[1].x) * sd; var truck := rng.randf() < 0.18; var p: Vector2 = q[0] + side * (q[2] * 0.5 + (2.0 if truck else 1.5)); var yaw := ArmaMap.yaw_of(q[1] * -sd); if not _free(p, 1.6) or m.slope(p.x, p.y, 3.0) > 0.22 or m.road_dist(p.x, p.y) < 0.5 or not _apart(taken, p, 11.0) or not m.room(p, yaw, 9.4 if truck else 5.2, 2.9 if truck else 2.3): continue
		taken.append(p); s.park.append(_spot(p, yaw, "cls", "truck" if truck else "car")); m.clear(p.x, p.y, yaw, 4.0 if truck else 3.6, 11.0 if truck else 7.0)
	for q in pts:
		if s.guard.size() >= want.guard: break
		var side := Vector2(-q[1].y, q[1].x) * (1.0 if rng.randf() < 0.5 else -1.0); var p: Vector2 = q[0] + side * (q[2] * 0.5 + 2.2); if _free(p, 1.0) and _apart(taken, p, 25.0 if want.guard > 3 else 14.0): taken.append(p); s.guard.append(_spot(p, ArmaMap.yaw_of((p - c).normalized()), "post", "ground"))
	for k in int(want.loop):
		var ring: Array = []; for q in pts: var d: float = (q[0] as Vector2).distance_to(c) / r; if d > 0.25 and d < 0.95 and ring.size() < 5 + k % 3 and ring.all(func(o: Vector2) -> bool: return o.distance_to(q[0]) > r * 0.25): ring.append(q[0])
		if ring.size() < 3: continue
		ring.sort_custom(func(a: Vector2, b: Vector2) -> bool: return (a - c).angle() < (b - c).angle()); s.patrol.append(ring.map(_p)); pts.append_array(pts.slice(0, pts.size() / 3)); pts = pts.slice(pts.size() / 4)
	for i in 400:
		if s.spawn.size() >= want.spawn: break
		var p := c + Vector2(rng.randf_range(10.0, r * 0.85), 0).rotated(rng.randf() * TAU); if _free(p, 1.6) and m.road_dist(p.x, p.y) > 1.0 and _apart(taken, p, 14.0): taken.append(p); s.spawn.append(_p(p)); m.clear(p.x, p.y, 0.0, 5.0, 5.0)
	for i in 300:
		if s.loot.size() >= want.loot: break
		var p := c + Vector2(rng.randf_range(5.0, r * 0.7), 0).rotated(rng.randf() * TAU); if m.in_box(p.x, p.y, 1.9) and _free(p, 0.9) and m.road_dist(p.x, p.y) > 1.0: s.loot.append(_spot(p, rng.randf_range(-180.0, 180.0), "type", ["crate_medical", "crate_ammo", "crate_weapons"][s.loot.size() % 3]))
	return s

func _farms(towns: Array) -> void:                          # lonely houses: somewhere to look for a car
	var used := PackedVector2Array(); var k := 0
	for h in left:
		if k >= 30: break
		var near := false; for u in used: if u.distance_to(h) < 260.0: near = true; break
		if near or towns.any(func(t: Dictionary) -> bool: return Vector2(t.x, t.z).distance_to(h) < t.radius + 80.0) or m.in_site(h.x, h.y): continue
		used.append(h); var e := m.net.nearest(h, 160.0); if e.is_empty(): continue
		var s := {"park": [], "static": [], "guard": [], "patrol": [], "loot": [], "spawn": [], "gate": _p(m.net.edges[e[0]].pts[e[1]])}
		for i in 60:
			var p := h + Vector2(rng.randf_range(8.0, 24.0), 0).rotated(rng.randf() * TAU); if not _free(p, 2.8) or m.road_dist(p.x, p.y) < 1.5 or m.by_rail(p, 3.0): continue
			if s.park.is_empty(): s.park.append(_spot(p, rng.randf_range(-180.0, 180.0), "cls", "car")); m.clear(p.x, p.y, 0.0, 7.0, 7.0)
			elif s.spawn.size() < 2: s.spawn.append(_p(p))
		if s.park.is_empty() or s.spawn.is_empty(): continue
		out.append({"id": "farm_%d" % k, "kind": "farm", "name": "Khutor " + SPARE[k % SPARE.size()], "x": snappedf(h.x, 0.1), "y": snappedf(m.y(h.x, h.y), 0.01), "z": snappedf(h.y, 0.1), "yaw": 0.0, "radius": 35.0, "size": "", "slots": s}); k += 1
	tally["farm"] = k

# ================================================================ military sites
func _site(s: Dictionary) -> void:
	var sl := {"park": [], "static": [], "guard": [], "patrol": [], "loot": [], "spawn": [], "gate": _p(s.gate)}; var t: Dictionary = s.t; var tag := {"park": "cls", "static": "type", "guard": "post", "loot": "type"}
	if not t.is_empty():
		for k: String in tag: for q: Array in t[k]: sl[k].append(_local(s, q, tag[k]))
		for q: Array in t.spawn: sl.spawn.append(_p(SitePlanner.world(s, q[0], q[1])))
		if t.has("cells"):
			sl["cells"] = []; for q: Array in t.cells: var o := _local(s, q + [""], "post"); o.erase("post"); sl.cells.append(o)
			sl["yard"] = _p(SitePlanner.world(s, t.yard_uv[0], t.yard_uv[1]))
	var c := Vector2(s.x, s.z)
	if s.has("runway"): var r: Dictionary = s.runway; var a: Vector2 = r.c - r.d * (r.hl - 6.0); var b: Vector2 = r.c + r.d * (r.hl - 6.0); sl["runway"] = [[snappedf(a.x, 0.01), snappedf(m.y(a.x, a.y), 0.01), snappedf(a.y, 0.01)], [snappedf(b.x, 0.01), snappedf(m.y(b.x, b.y), 0.01), snappedf(b.y, 0.01)]]
	for loop in ({"base_major": 4, "airfield": 3, "base_minor": 2, "extraction": 1, "camp": 1}.get(s.kind, 2) as int):
		var l := []; var k := 5 + loop % 3
		for i in k:
			for back: float in [18.0, 34.0, 8.0, 60.0]:
				var p := c + Vector2(s.r + back + loop * 28.0 + rng.randf_range(-5.0, 9.0), 0).rotated((i + rng.randf_range(-0.2, 0.2)) / k * TAU); if m.inside(p.x, p.y, 30.0) and m.y(p.x, p.y) > 0.6 and m.slope(p.x, p.y) < 0.55 and not m.in_box(p.x, p.y, 1.2): l.append(_p(p)); break
		if l.size() >= 3: sl.patrol.append(l)
	if t.is_empty() and s.kind == "airfield":              # no room for our own apron: guards around the hangars that are there
		for h in m.hangars: if (h[0] as Vector2).distance_to(c) < 1100.0:
			var f: Vector2 = h[1]; var p: Vector2 = h[0] + f * 17.0 + Vector2(-f.y, f.x) * 9.0; if _free(p, 0.8): sl.guard.append(_spot(p, ArmaMap.yaw_of(f), "post", "ground"))
			if sl.park.size() < 8: sl.park.append(_spot(h[0], ArmaMap.yaw_of(f), "cls", "plane" if h[2] == "hangar" else "jet", 0.05))
		for i in 200: if sl.spawn.size() < 5: var p := c + Vector2(rng.randf_range(20.0, 160.0), 0).rotated(rng.randf() * TAU); if _free(p, 2.0) and m.road_dist(p.x, p.y) > 4.0: sl.spawn.append(_p(p))
	var rad: float = s.r; if s.has("runway"): rad = minf(maxf(rad, (s.runway.hl as float) * 0.6), 420.0)
	out.append({"id": s.id, "kind": s.kind, "name": s.name, "x": snappedf(s.x, 0.01), "y": snappedf(m.y(s.x, s.z), 0.001), "z": snappedf(s.z, 0.01), "yaw": snappedf(s.yaw, 0.1), "radius": snappedf(rad, 0.1), "size": s.size, "slots": sl}); tally[s.kind] = tally.get(s.kind, 0) + 1

## A spot of a layout: [u, v, height or [u, v, height] above the floor of the building there, angle, what].
func _local(s: Dictionary, q: Array, tag: String) -> Dictionary:
	var p := SitePlanner.world(s, q[0], q[1]); var o := _spot(p, s.yaw + q[3], tag, q[4])
	if q[2] is Array: var b := SitePlanner.world(s, q[2][0], q[2][1]); o.y = snappedf(m.y(b.x, b.y) + q[2][2], 0.001)
	else: o.y = snappedf(o.y + float(q[2]), 0.001)
	return o
