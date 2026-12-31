class_name Cover
## Finds places that stop bullets from one direction and still let you shoot back.

## Returns {p, kind, hide, fire, lean, score} or {}. hide/fire are stances. `toward`: prefer places nearer to this point.
static func find(s: Soldier, threat: Vector3, radius := 26.0, toward := Vector3.INF, taken: Array = []) -> Dictionary:
	var w := Game.world; var me := s.global_position; var eye := threat + Vector3(0, 1.4, 0); var cand: Array[Dictionary] = []; var flat := C.flat(me - threat); var dist := flat.length(); if dist < 0.5: return {}
	# ---- structures: the far side of anything solid
	for id in w.structs.near(me, radius):
		var it: Dictionary = w.structs.items[id]; var pr: Structures.Proto = w.structs.protos[it.type]; var x: Transform3D = it.x; if pr.aabb.size.y < 0.6 or String(it.type).begins_with("fence") or String(it.type) in ["power_pole", "lamp_post", "camo_net", "helipad", "sign"]: continue
		var away := C.flat(x.origin - threat).normalized(); var r := pr.foot; var lc := x.affine_inverse().basis * away; var c := Vector3(r.get_center().x, 0, r.get_center().y); var tall := pr.aabb.end.y > 1.75
		if pr.enclosed or maxf(r.size.x, r.size.y) > 4.0:
			for q: Vector2 in [r.position, r.end, Vector2(r.position.x, r.end.y), Vector2(r.end.x, r.position.y)]:
				var out := (Vector3(q.x, 0, q.y) - c); var p := x * (Vector3(q.x, 0, q.y) + Vector3(signf(out.x) * 0.55, 0, -signf(out.z) * 0.9)); var p2 := x * (Vector3(q.x, 0, q.y) + Vector3(-signf(out.x) * 0.9, 0, signf(out.z) * 0.55))
				for a: Vector3 in [p, p2]: if (a - (x * c)).dot(away) > -0.5: cand.append({"p": a, "kind": "corner", "tall": tall})
			if not tall: var hx := r.size.x * 0.5 + 0.55; var hz := r.size.y * 0.5 + 0.55; var side := Vector3(signf(lc.x) * hx, 0, 0) if absf(lc.x) * hz > absf(lc.z) * hx else Vector3(0, 0, signf(lc.z) * hz); var along := Vector3(0, 0, 1) if side.x != 0.0 else Vector3(1, 0, 0); var ln := (r.size.y if side.x != 0.0 else r.size.x); var n := clampi(int(ln / 3.0), 1, 5); for i in n: cand.append({"p": x * (c + side + along * ((i + 0.5) / n - 0.5) * ln), "kind": "wall", "tall": false})
			if pr.enclosed and pr.marks.has("win"):
				for m: Transform3D in w.structs.marks(id, "win"): if (-m.basis.z).dot(-away) > 0.72: cand.append({"p": m.origin + m.basis.z * 0.1, "kind": "window", "tall": false, "inside": true})
		else: var k := maxf(0.05, minf(absf((r.size.x * 0.5) / lc.x) if absf(lc.x) > 0.01 else 99.0, absf((r.size.y * 0.5) / lc.z) if absf(lc.z) > 0.01 else 99.0)); cand.append({"p": x * (c + lc * (k + 0.55)), "kind": "thing", "tall": tall})
	# ---- tree trunks
	for t: Array in w.veg.trunks_near(me, minf(radius, 18.0)): if float(t[1]) > 0.13: var tp: Vector3 = t[0]; cand.append({"p": tp + C.flat(tp - threat).normalized() * (float(t[1]) + 0.45), "kind": "tree", "tall": true})
	# ---- vehicles
	for v: Vehicle in w.vehicles_near(me, radius): if v.linear_velocity.length() < 0.5 and v.kind != "static" and (v.wrecked or v.crew_count() == 0 or v.def.threat in ["mbt", "ifv", "apc"]): var a := C.flat(v.global_position - threat).normalized(); var lv := v.global_basis.inverse() * a; var hx := v.half.x + 0.6; var hz := v.half.z + 0.6; var k := minf(hx / maxf(absf(lv.x), 0.01), hz / maxf(absf(lv.z), 0.01)); cand.append({"p": v.global_position + a * k, "kind": "vehicle", "tall": v.half.y > 0.8})
	# ---- folds in the ground
	for i in 10: var a := TAU * i / 10.0 + randf() * 0.4; for rr: float in [7.0, 15.0]: var q := me + Vector3(cos(a), 0, sin(a)) * rr; q.y = w.height_at(q.x, q.z); if _dip(w, eye, q): cand.append({"p": q, "kind": "fold", "tall": false})
	if cand.is_empty(): return {}
	var good: Array[Dictionary] = []
	for c in cand:
		var p: Vector3 = c.p; if not c.has("inside"): p.y = w.height_at(p.x, p.z) if absf(p.y - w.height_at(p.x, p.z)) < 1.4 else p.y; c.p = p
		var d := me.distance_to(p); if d > radius * 1.2 or w.water_depth(p) > 0.6: continue
		var sc := -d * 0.055; if toward != Vector3.INF: sc -= p.distance_to(toward) * 0.05
		var td := C.flat(p - threat).length(); if td < 7.0: sc -= 3.0
		sc += {"window": 1.3, "wall": 1.0, "corner": 0.8, "thing": 0.8, "vehicle": 0.6, "tree": 0.35, "fold": 0.45}[c.kind]
		var bad := false; for q: Vector3 in taken: if q.distance_to(p) < 1.5: bad = true; break
		if bad: continue
		c.score = sc + randf() * 0.25; good.append(c)
	good.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return a.score > b.score)
	for i in mini(good.size(), 7):
		var c := good[i]; var r := check(w, eye, c.p, c.tall); if r.is_empty(): continue
		c.merge(r); return c
	return {}

## Is this spot shielded when low, and from which posture can one fire? {} when it is no cover.
static func check(w: World, eye: Vector3, p: Vector3, tall := false) -> Dictionary:
	var low := p + Vector3(0, 0.55, 0); var h := w.ray(eye, low, C.L_WORLD | C.L_TREE | C.L_VEHICLE); if h.is_empty() or (h.position as Vector3).distance_to(low) > 9.0 and not _dip(w, eye, p): return {}
	var mid := p + Vector3(0, 1.10, 0); var top := p + Vector3(0, 1.49, 0); var hide_mid := not w.ray(eye, mid, C.L_WORLD | C.L_TREE | C.L_VEHICLE).is_empty(); var hide := 1 if hide_mid else 2
	if w.ray(eye, mid, C.L_WORLD | C.L_TREE).is_empty(): return {"hide": 2, "fire": 1, "lean": 0.0, "face": (eye - p)}
	if w.ray(eye, top, C.L_WORLD | C.L_TREE).is_empty(): return {"hide": hide, "fire": 0, "lean": 0.0, "face": (eye - p)}
	var f := C.flat(eye - p).normalized(); var rt := Vector3(-f.z, 0, f.x)
	for sd: float in [1.0, -1.0]: for st in ([0, 1] if tall else [1]): var q := p + rt * sd * 0.62 + Vector3(0, [1.42, 1.04][st], 0); if w.ray(eye, q, C.L_WORLD | C.L_TREE | C.L_VEHICLE).is_empty(): return {"hide": hide, "fire": st, "lean": sd, "face": (eye - p)}
	return {"hide": 1, "fire": 1, "lean": 0.0, "blind": true, "face": (eye - p)}

## Ground between the threat and a prone body here, but not in front of a standing one.
static func _dip(w: World, eye: Vector3, p: Vector3) -> bool:
	return blocked(w, eye, p + Vector3(0, 0.35, 0)) and not blocked(w, eye, p + Vector3(0, 1.45, 0))

## Terrain-only line of sight, cheap: steps over the height map.
static func blocked(w: World, a: Vector3, b: Vector3) -> bool:
	var d := b - a; var n := clampi(int(C.flat(d).length() / 6.0), 3, 60)
	for i in range(1, n): var q := a + d * (float(i) / n); if q.y < w.height_at(q.x, q.z): return true
	return false
