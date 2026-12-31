class_name Maker
extends Node
## Makes anything appear, moves it, tells it what to do and takes it away again: the hands behind the Zeus screen, the
## sandbox menu and the ready-made battles. Every mode has one.

## Stands for a building or a prop that was put up while playing, so that it can be picked, moved and taken away.
class Built extends Node3D:
	var sid := -1; var type := ""; var yaw := 0.0
	func gone() -> bool: return sid < 0 or not is_instance_valid(Game.world) or Game.world.structs.gone.has(sid)

const BATTLES := [
	["skirmish", "Skirmish", "Two teams a side, 350 m apart. You pick when to join in.", "formation"],
	["battle", "Proper battle", "Two squads and an armoured carrier on each side.", "attack"],
	["tanks", "Tank clash", "Three tanks a side at long range. Keep your head down.", "tank"],
	["waves", "Hold the line", "They keep coming at you, a little stronger every time.", "flag"],
	["village", "Take the village", "The nearest village fills with enemies. You get a squad to clear it.", "house"],
	["airdrop", "Helicopter landing", "Two helicopters land a squad behind the enemy.", "heli"],
	["airstrike", "Air strike", "An attack jet comes in and works over the spot you look at.", "plane"],
	["mortars", "Mortar shower", "Twelve mortar bombs on the spot you look at.", "mortar"],
	["convoy", "Convoy", "Enemy trucks and carriers drive past on the road. Ambush them.", "wheel"]]
## What falls from the sky: shell, how many, spread in metres, seconds between two.
const SALVO := {"mortar": ["82he", 12, 14.0, 0.7], "howitzer": ["155he", 8, 24.0, 1.0], "rockets": ["r122", 20, 46.0, 0.3], "bomb": ["bomb250", 1, 1.0, 0.0]}
const PARTS := [["engine", "Engine", "engine"], ["rotor", "Main rotor", "heli"], ["tail", "Tail rotor", "swap"], ["wings", "Wings", "plane"], ["tailfin", "Tail", "swap"], ["fuel", "Fuel tank", "fuel"], ["inst", "Instruments", "info"], ["tyre", "A tyre", "wheel"], ["track", "A track", "gear"], ["turret", "Turret", "hmg"], ["fire", "Set on fire", "fire"], ["explode", "Blow up", "explosive"]]

var mode: GameMode; var world: World; var pc: PlayerController
var made: Array[Node3D] = []; var waves := {}; var showers: Array = []; var done: Array[Dictionary] = []; var used := 0

# ================================================================ where things can go
func me() -> Vector3: return pc.s.global_position if is_instance_valid(pc.s) else world.cam_pos
func foe() -> String: return "east" if mode.faction != "east" else "west"
func side_of(fac: String) -> int: return world.side_of.get(fac, Loadouts.FACTIONS[fac].side)
func above(p: Vector3) -> float: return p.y - world.height_at(p.x, p.z)

func eye_dir() -> Vector3:
	var c := get_viewport().get_camera_3d(); var d := C.flat(-c.global_basis.z) if c else Vector3.ZERO
	return d.normalized() if d.length() > 0.1 else (C.dir_from(pc.s.look_yaw, 0.0) if is_instance_valid(pc.s) else Vector3.FORWARD)

## Nothing in the way for something of this size, apart from the things in `but`?
func clear_at(q: Vector3, size: float, but: Array = []) -> bool:
	if world.water_depth(q) > 0.4 or world.structs.building_at(q) >= 0: return false
	for v: Vehicle in world.vehicles_near(q, size + 12.0): if v not in but and v.hull_dist(q) < size + 0.6: return false
	for s in world.soldiers_near(q, size): if not s.dead and s.vehicle == null and s not in but: return false
	return size < 2.0 or world.data.normal(q.x, q.z).y > 0.86

## The nearest place with room for something of this size, trees and walls included. INF when there is none within reach.
func spot(p: Vector3, size: float, but: Array = [], reach := 24.0) -> Vector3:
	if above(p) > 0.6: return p                                                                # on a roof, a bridge, a floor: exactly there
	var sp := world.space(); var q := PhysicsShapeQueryParameters3D.new(); var b := BoxShape3D.new(); b.size = Vector3(size * 1.7, 0.7, size * 1.7) if size > 1.0 else Vector3(0.7, 1.2, 0.7); q.shape = b; q.collision_mask = C.L_WORLD | C.L_TREE | C.L_FENCE; var r := 0.0; var a := 0.0
	while r <= reach:
		var g := world.ground(p + Vector3(cos(a), 0, sin(a)) * r)
		if clear_at(g, size, but) and world.veg.trunks_near(g, size * 0.9).is_empty():
			var n := world.data.normal(g.x, g.z, 2.0); q.transform = Transform3D(Basis(Quaternion(Vector3.UP, n)), g + n * (1.0 if size > 1.0 else 1.1)); if sp.intersect_shape(q, 1).is_empty(): return g
		r += maxf(0.4, size * 0.2); a += 2.4
	return Vector3.INF

## A free spot of the given radius in front of the player (or where they look).
func ahead(size: float, dist := 0.0) -> Vector3:
	var o := me(); var d := eye_dir(); var r := maxf(6.0 + size, dist); var cam := get_viewport().get_camera_3d()
	if dist <= 0.0 and cam: var h := world.ray(cam.global_position, cam.global_position - cam.global_basis.z * 150.0, C.MASK_MOVE); if not h.is_empty(): r = clampf(C.flat(h.position - o).length(), r, 150.0)
	for i in 24:
		var q := world.ground(o + d.rotated(Vector3.UP, (1 - 2 * (i % 2)) * ((i + 1) / 2) * 0.2) * (r + i * 1.2)); if clear_at(q, size): return q
	return world.ground(o + d * r)

func open(p: Vector3) -> Vector3:
	for i in 14: var q := world.ground(p + Vector3(randf_range(-1, 1), 0, randf_range(-1, 1)) * i * 6.0); if world.water_depth(q) < 0.2 and world.structs.building_at(q) < 0 and world.data.normal(q.x, q.z).y > 0.75: return q
	return world.ground(p)

func flat(p: Vector3) -> Vector3:
	for i in 30: var q := p + Vector3(cos(i * 2.4), 0, sin(i * 2.4)) * i * 5.0; if world.data.normal(q.x, q.z, 3.0).y > 0.95 and world.data.forest(q.x, q.z) < 0.2 and world.water_depth(q) < 0.2 and world.structs.building_at(q) < 0 and clear_at(q, 4.0): return world.ground(q)
	return world.ground(p)

## Where the player looks, up to r metres away.
func aim(r: float) -> Vector3:
	var cam := get_viewport().get_camera_3d(); if cam == null: return world.ground(me() + eye_dir() * 200.0)
	var h := world.ray(cam.global_position, cam.global_position - cam.global_basis.z * r, C.L_WORLD | C.L_VEHICLE | C.L_TREE); return h.position if not h.is_empty() else world.ground(me() + eye_dir() * 300.0)

func ring(p: Vector3, r: float, n := 5) -> Array:
	var out := []; for i in n: out.append(open(p + Vector3(cos(i * TAU / n), 0, sin(i * TAU / n)) * r))
	return out

func nearest_enemy(p: Vector3, side: int, def: Vector3) -> Vector3:
	var s: Soldier = world.ai.nearest_foe(side, p, 3000.0) if world.ai else null; return s.global_position if s else def

func runway() -> Array:
	var best: Array = world.runways[0]; for r: Array in world.runways: if (r[0] as Vector3).distance_to(me()) < (best[0] as Vector3).distance_to(me()): best = r
	var d := C.flat(best[1] - best[0]).normalized(); return [world.ground(best[0] + d * 25.0), C.yaw_of(d)]

# ================================================================ making things
static func room_of(d: Dictionary) -> float: return {"plane": 9.0, "heli": 8.0, "static": 1.6}.get(d.kind, 3.6)

## o: pal = paint, crew = faction of the men inside ("" nobody), squad = men in the back, first = what they do first,
## air = metres above the ground (aircraft start flying).
func put_vehicle(id: String, p: Vector3, yaw: float, o := {}) -> Vehicle:
	var d := VDB.get_def(id); var fac: String = o.get("crew", ""); var pal: String = o.get("pal", ""); var up: float = o.get("air", 0.0) if d.kind in ["heli", "plane"] else 0.0; used += 1
	if pal == "": pal = Loadouts.FACTIONS[fac if fac != "" else mode.faction].palette
	var v := world.spawn_vehicle(id, p + Vector3(0, up, 0), yaw, pal); made.append(v)
	if above(p) > 0.6 or up > 0.0: v.global_transform = Transform3D(Basis(Vector3.UP, yaw), v.global_position); v.unpark()
	if up > 0.0: launch(v, yaw)
	if fac != "": crew(v, fac, o.get("first", "guard"), o.get("squad", []))
	return v

## Puts men into the empty seats that matter.
func crew(v: Vehicle, fac: String, first := "guard", squad: Variant = []) -> AIGroup:
	if world.ai == null: return null
	var flying := v.altitude() > 5.0; var men: Array = Loadouts.GROUPS[squad] if squad is String and squad != "" else (squad if squad is Array else []); var o := first_order(first, fac, v.global_position, C.yaw_of(-v.global_basis.z), v, flying)
	if v.drive is DriveAir and not men.is_empty(): o["then"] = {"k": "attack", "p": _goal(side_of(fac), v.global_position)} if first in ["attack", "hunt"] else {"k": "guard", "p": world.ground(v.global_position)}
	var g: AIGroup = world.ai.crew_vehicle(v, fac, o, men); if g.members.is_empty(): return null
	made.append_array(g.members); if g.passengers is AIGroup: made.append_array((g.passengers as AIGroup).members)
	if first == "join": join(g.members, pc.s)
	return g

## Put an aircraft in the air at flying speed.
static func launch(v: Vehicle, yaw: float, sp := 0.0) -> void:
	v.unpark(); v.engine_on = true; v.set_physics_process(true); var a := v.drive as DriveAir; if a == null: return
	a.ready(); a.throttle = 0.85; a.gear_down = v.kind != "plane"; if v.kind == "plane": a.gear_t = 0.0
	if sp <= 0.0: sp = float(v.def.get("cruise", 0.0)); if sp <= 0.0: sp = 40.0 if v.id == "plane_light" else (150.0 if v.kind == "plane" else 0.0)
	v.linear_velocity = C.dir_from(yaw, 0.0) * sp; v._pv = v.linear_velocity; v.reset_physics_interpolation(); if v.kind == "heli": a.hover = true

func put_group(fac: String, what: Variant, p: Vector3, yaw: float, first := "guard") -> AIGroup:
	used += 1; var g: AIGroup = world.ai.spawn_group(fac, what, p, yaw, first_order(first, fac, p, yaw)); made.append_array(g.members); _settle(g, first); return g

## One man, exactly here, also on a roof or in a room.
func put_man(fac: String, role: String, p: Vector3, yaw: float, first := "guard") -> Soldier:
	used += 1; var s := world.spawn_soldier(fac, role, p + Vector3(0, 0.05, 0), yaw); made.append(s); if world.ai: _settle(world.ai.make_group([s], first_order("stay" if above(p) > 0.6 and first == "guard" else first, fac, p, yaw)), first)
	return s

func _settle(g: AIGroup, first: String) -> void:
	if first == "join": join(g.members, pc.s)
	elif first == "stay" or g.order().get("k", "") == "stay": stay(g)

## Everybody stays exactly where they are now.
func stay(g: AIGroup) -> void:
	var posts := []; for b in g.squad(): posts.append({"p": b.s.global_position, "yaw": b.s.look_yaw, "stance": b.s.stance})
	g.give({"k": "stay", "p": g.center if g.center != Vector3.ZERO else (g.leader.global_position if g.leader else Vector3.ZERO), "r": 4.0, "posts": posts})

## These men change sides if they must and go with that man.
func join(men: Array, who: Soldier) -> void:
	if who == null or who.dead or world.ai == null: return
	for m: Soldier in men.duplicate():
		if m == who or m.dead or m.is_human or m.group == who.group and who.group != null: continue
		m.side = who.side; m.surrendered = false
		if who.is_human or not who.group is AIGroup: world.ai.recruit(m, who)
		else:
			if m.group is AIGroup: (m.group as AIGroup).remove(m)
			(who.group as AIGroup).add(m)

func put_crate(kind: String, p: Vector3, yaw: float, fac := "") -> Crate:
	used += 1; var f := fac if fac in ["west", "east", "guer", "guard"] else mode.faction; var c: Crate
	if kind != "everything": c = Crate.create(kind, p, yaw, Loadouts.FACTIONS[f].palette).fill(kind, f)
	else:
		c = Crate.create("supply", p, yaw, Loadouts.FACTIONS[f].palette); c.cargo.title = "One of everything"
		for i in Sandbox.ARMOURY.size(): for id: String in Sandbox._stock(i): c.cargo.add_item(id, 40 if DB.MAGS.has(id) and DB.MAGS[id][1] < 100 else (12 if DB.ITEMS.has(id) else 3))
	made.append(c); return c

## Where a building or a prop stands when it is put here: upright on its foundation, low cover leaning with the ground.
func stand(type: String, p: Vector3, yaw: float) -> Transform3D:
	var pr := world.structs.proto(type); var b := Basis(Vector3.UP, yaw); if above(p) > 0.6: return Transform3D(b, p)
	if not pr.enclosed and pr.aabb.end.y < 3.0 and pr.radius < 9.0:
		var n := world.data.normal(p.x, p.z, clampf(pr.radius * 0.6, 0.6, 3.0)); var f := -b.z; f = (f - n * f.dot(n)).normalized(); return Transform3D(Basis.looking_at(f, n), world.ground(p))
	var lo := INF; var hi := -INF; var box := pr.foot if pr.foot.has_area() else Rect2(-pr.radius * 0.6, -pr.radius * 0.6, pr.radius * 1.2, pr.radius * 1.2)
	for i in 5: for j in 5: var q := p + b * Vector3(box.position.x + box.size.x * i * 0.25, 0, box.position.y + box.size.y * j * 0.25); var h := world.height_at(q.x, q.z); lo = minf(lo, h); hi = maxf(hi, h)
	return Transform3D(b, Vector3(p.x, minf(hi, lo + 1.1), p.z))

func put_thing(type: String, p: Vector3, yaw: float, exact := Transform3D.IDENTITY) -> Built:
	used += 1; var n := Built.new(); n.type = type; n.yaw = yaw; var x := stand(type, p, yaw) if exact == Transform3D.IDENTITY else exact; n.sid = world.structs.place(type, x); world.add_child(n); n.global_transform = x; made.append(n); return n

func put_charge(kind: String, p: Vector3, yaw: float, fac := "") -> Charge:
	used += 1; var mine := fac == "" or not is_instance_valid(pc.s) or side_of(fac) == pc.s.side
	var c := Charge.lay(kind, p, yaw, side_of(fac) if fac != "" else pc.s.side, pc.s if mine and kind in ["satchel", "claymore"] else null, Loadouts.FACTIONS[fac if fac != "" else mode.faction].palette); made.append(c); return c

func put_target(kind: String, p: Vector3, yaw: float) -> RangeTarget:
	used += 1; var t := RangeTarget.create(kind, p, yaw); made.append(t); return t

# ================================================================ out of the blue
## Shells, strikes, smoke, light and every kind of explosion on the spot. Returns what can be taken away again.
func put_fire(kind: String, p: Vector3, fac := "") -> Array[Node3D]:
	used += 1; var out: Array[Node3D] = []; if fac == "" or not Loadouts.FACTIONS[fac].roles.has("jetpilot"): fac = mode.faction
	if SALVO.has(kind): var q: Array = SALVO[kind]; for i: int in q[1]: showers.append([Game.time + (2.0 if kind != "bomb" else 0.0) + i * float(q[3]) * randf_range(0.8, 1.2), p + Vector3(C.gauss(), 0, C.gauss()) * float(q[2]), q[0]])
	match kind:
		"airstrike", "gunship": var v := _strike(p, fac, kind == "gunship"); if v: out.append(v)
		"smoke": var side := eye_dir().rotated(Vector3.UP, PI / 2); for i in 3: world.add_smoke(world.ground(p + side * (i - 1) * 11.0), 9.0, 65.0)
		"flare": var f := HungLight.new(); world.add_child(f); f.global_position = world.ground(p) + Vector3(0, 170, 0); out.append(f)
		"bolt": var b := Bolt.new(); world.add_child(b); b.global_position = p; Ballistics.explode(p + Vector3(0, 0.2, 0), "he_120", null)
		_: if DB.EXPLOSIONS.has(kind) and not SALVO.has(kind): Ballistics.explode(p + Vector3(0, 0.15, 0), kind, null, {"normal": Vector3.UP, "dir": eye_dir()})
	made.append_array(out); return out

func _strike(tp: Vector3, fac: String, heli: bool) -> Vehicle:
	if world.ai == null: return null
	var side := eye_dir().rotated(Vector3.UP, PI / 2); var a := tp - side * (2500.0 if heli else 3600.0); a.y = maxf(world.height_at(a.x, a.z), tp.y) + (70.0 if heli else 340.0); var id := ("heli_attack_" if heli else "jet_cas_") + ("west" if fac == "west" else "east")
	var g: AIGroup = world.ai.spawn_crewed(id, fac, a, C.yaw_of(side), {"k": "cas", "p": tp, "t": 240.0 if heli else 150.0}); launch(g.vehicles[0], C.yaw_of(side), 45.0 if heli else 0.0); g.orders.append({"k": "move", "p": tp + side * 9000.0}); g.set_meta("leave", true); made.append_array(g.members); return g.vehicles[0]

## A light on a small parachute: night becomes day for a minute.
class HungLight extends Node3D:
	const REACH := 330.0
	static var all: Array[HungLight] = []
	var t := 0.0; var l := OmniLight3D.new()
	func _ready() -> void:
		all.append(self); l.omni_range = REACH; l.light_color = Color(1.0, 0.93, 0.78); l.omni_attenuation = 0.8; l.shadow_enabled = false; add_child(l); var m := MeshInstance3D.new(); var s := SphereMesh.new(); s.radius = 0.7; s.height = 1.4; m.mesh = s; var mt := StandardMaterial3D.new(); mt.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; mt.albedo_color = Color(6, 5.6, 4.8); m.material_override = mt; add_child(m); Sfx.at("rocket_launch_far", global_position, -6.0, 1.4, "", 900.0)
	func _exit_tree() -> void: all.erase(self)
	func _process(dt: float) -> void:
		t += dt; global_position += Vector3(0.7, -1.9, 0.3) * dt; l.light_energy = 14.0 * clampf(t * 2.0, 0.0, 1.0) * clampf((75.0 - t) * 0.2, 0.0, 1.0) * (0.92 + 0.08 * sin(t * 31.0) * sin(t * 17.0)); if fmod(t, 0.14) < dt: Fx.puff(global_position + Vector3(0, 0.8, 0), Vector3(0.6, 0.9, 0.2), 0.5, 3.0, 5.0, Color(0.9, 0.9, 0.88, 0.35), 0.6, -0.1)
		if t > 75.0 or global_position.y < Game.world.height_at(global_position.x, global_position.z) + 1.0: queue_free()
	func at(p: Vector3) -> float: return clampf(1.0 - global_position.distance_to(p) / REACH, 0.0, 1.0) * 0.85 * clampf((75.0 - t) * 0.2, 0.0, 1.0)

## Lightning: a crooked line from the clouds that is gone before you have blinked.
class Bolt extends Node3D:
	var t := 0.0; var m := MeshInstance3D.new()
	func _ready() -> void:
		Fx.light(global_position + Vector3(0, 12, 0), 60.0, 260.0, 0.35, Color(0.75, 0.85, 1.0)); if Game.headless: return
		var mt := StandardMaterial3D.new(); mt.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; mt.albedo_color = Color(5, 6, 9); mt.cull_mode = BaseMaterial3D.CULL_DISABLED; var st := SurfaceTool.new(); st.begin(Mesh.PRIMITIVE_TRIANGLES); _arm(st, Vector3.ZERO, Vector3(randf_range(-30, 30), 190, randf_range(-30, 30)), 13, 0.32)
		for i in 4: var h := randf_range(50, 150); _arm(st, Vector3(randf_range(-9, 9), h, randf_range(-9, 9)), Vector3(randf_range(-50, 50), h - randf_range(15, 45), randf_range(-50, 50)), 6, 0.12)
		m.mesh = st.commit(); m.material_override = mt; m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; add_child(m)
	func _arm(st: SurfaceTool, a: Vector3, b: Vector3, n: int, w: float) -> void:
		var p := a
		for i in n:
			var q := a.lerp(b, float(i + 1) / n) + (Vector3(randf_range(-1, 1), randf_range(-0.4, 0.4), randf_range(-1, 1)) * a.distance_to(b) * 0.045 if i < n - 1 else Vector3.ZERO)
			for k in 2: var s := Vector3(w, 0, 0) if k == 0 else Vector3(0, 0, w); for v: Vector3 in [p - s, p + s, q + s, p - s, q + s, q - s]: st.add_vertex(v)
			p = q
	func _process(dt: float) -> void: t += dt; m.visible = t < 0.07 or t > 0.11 and t < 0.2 or t > 0.24 and t < 0.28; if t > 0.4: queue_free()

# ================================================================ what they do
func _goal(side: int, p: Vector3) -> Vector3: return me() if is_instance_valid(pc.s) and not pc.s.dead and C.hostile(side, pc.s.side) else nearest_enemy(p, side, p)

## The order that goes with a word from the menus, for men, wheels and wings alike.
func first_order(kind: String, fac: String, p: Vector3, _yaw := 0.0, v: Vehicle = null, flying := false) -> Dictionary:
	var side := side_of(fac); var goal := _goal(side, p); var gp := world.ground(p)
	if v and v.drive is DriveAir:
		if kind in ["attack", "hunt"] and _has_guns(v): return {"k": "cas", "p": goal, "t": 900.0}
		if kind == "attack" and goal != p: return {"k": "insert", "p": flat(goal + C.flat(p - goal).normalized() * 220.0)}
		if kind == "patrol": return {"k": "patrol", "pts": ring(gp, 650.0 if v.kind == "heli" else 1900.0, 6)}
		return {"k": "hold"} if flying else {"k": "wait"}
	match kind:
		"attack": return {"k": "attack", "p": goal} if goal != p else {"k": "guard", "p": gp}
		"hunt": return {"k": "hunt", "p": goal, "o": pc.s} if C.hostile(side, pc.s.side if is_instance_valid(pc.s) else side) else ({"k": "attack", "p": goal} if goal != p else {"k": "guard", "p": gp})
		"patrol": return {"k": "patrol", "pts": ring(gp, 70.0 if v == null else 230.0), "near": 8.0 if v == null else 24.0}
		"garrison": return {"k": "garrison", "p": gp, "r": 45.0} if v == null else {"k": "guard", "p": gp}
		"stay": return {"k": "stay", "p": gp, "r": 4.0}
	return {"k": "guard", "p": gp}

func _has_guns(v: Vehicle) -> bool:
	if v.pilot_gun and not v.pilot_gun.mounts.is_empty(): return true
	for t in v.turrets: if not t.mounts.is_empty(): return true
	return false

## The group that decides what this one does.
static func group_of(n: Node3D) -> AIGroup:
	if not is_instance_valid(n): return null
	if n is Soldier: return (n as Soldier).group as AIGroup
	if n is Vehicle:
		var v := n as Vehicle; if v.driver() and v.driver().group is AIGroup: return v.driver().group
		for o in v.occupants: if o and not o.dead and o.group is AIGroup: return o.group
	return null

func pilot_of(g: AIGroup) -> AIPilot: var c := g._wings(); return c.pilot if c else null

## Tells a group what to do at p. `what` is the thing pointed at, `add` puts it after what they are doing now.
## Returns a few words about what happens, or "" when they cannot.
func order(g: AIGroup, kind: String, p: Vector3, what: Node3D = null, add := false) -> String:
	if g == null or not g.alive() or world.ai == null: return ""
	if g.asleep: g.wake()
	used += 1; if kind == "follow": join(g.members + (g.passengers.members if g.passengers is AIGroup else []), pc.s); return "With you"
	if kind == "shell": var n := shell(g, p); return "" if n == 0 else ("One gun is firing" if n == 1 else "%d guns are firing" % n)
	if g.led_by_human: return _ask(g, kind, p, what)
	if g.leader and g.leader.vehicle is Vehicle and pilot_of(g) == null: var h := group_of(g.leader.vehicle); if h and h != g and pilot_of(h): return order(h, kind, p, what, add)      # passengers go where the pilot goes
	var pl := pilot_of(g); var list: Array[Dictionary] = []; var word := ""; if what is Soldier or what is Vehicle: if kind == "attack": g.informed(what, what.global_position, null)
	if pl:
		match kind:
			"move", "guard", "garrison": list = [{"k": "move", "p": p, "now": true}, {"k": "hold"}]; word = "Flying there"
			"attack": list = [{"k": "cas", "p": p, "t": 900.0}, {"k": "rtb", "p": pl.home}] if pl.armed() else [{"k": "insert", "p": flat(p), "then": {"k": "attack", "p": p}}, {"k": "hold"}]; word = "Attacking" if pl.armed() else "Landing the men there"; if not pl.armed() and g.passengers is AIGroup: (g.passengers as AIGroup).give({"k": "attack", "p": p})
			"patrol": list = [first_order("patrol", g.faction, p, 0.0, g.vehicles[0], true)]; word = "Circling"
			"land": list = [{"k": "rtb", "p": flat(p)}]; word = "Landing"
			"leave": list = [{"k": "insert", "p": flat(p if p != Vector3.INF else pl.v.global_position)}, {"k": "wait"}]; word = "Landing to let them out"
			"stop": list = [{"k": "hold"} if pl.up() else {"k": "wait"}]; word = "Holding here" if pl.up() else "Waiting"
		if list.is_empty(): return ""
		if not add: pl.been = false; pl.asked = Vector3.INF
	else:
		var wheels := false; for v in g.vehicles: if is_instance_valid(v) and v.kind != "static" and v.crew_count() > 0: wheels = true
		match kind:
			"move": list = [{"k": "move", "p": p, "pace": "run", "now": true}]; word = "On the way"
			"attack": list = [{"k": "attack", "p": p}]; word = "Attacking"
			"patrol": list = [{"k": "patrol", "pts": ring(p, 230.0 if wheels else 70.0), "near": 24.0 if wheels else 8.0}]; word = "Patrolling"
			"guard": list = [{"k": "move", "p": p, "pace": "run", "now": true}, {"k": "guard", "p": p}]; word = "Guarding"
			"garrison": list = [{"k": "move", "p": p, "pace": "run", "r": 30.0, "unload": true}, {"k": "garrison", "p": p, "r": 40.0}]; word = "Going into the houses"
			"stop": list = [{"k": "wait"}]; word = "Waiting"
			"board": var v := what as Vehicle; if v == null or v.wrecked or v.free_seats().is_empty() or g.squad().is_empty(): return ""
			"leave": word = "Getting out"
			"land": return ""
		if kind == "board": g.give({"k": "wait"}); g.order_board(what); return "Getting in"
		if kind == "leave": g.give({"k": "leave", "now": true}); g.give({"k": "wait"}, false); g.next = Game.time; return word
		if kind == "stop": for v in g.vehicles: if is_instance_valid(v): world.ai.crew_of(v).stop()
	if not add or g.order().is_empty(): g.give(list[0]); list.remove_at(0)
	elif g.oi == g.orders.size() - 1 and g.order().get("k", "") in ["guard", "hold", "wait", "stay", "garrison", "patrol"]: g.give(list[0]); list.remove_at(0)      # that would go on for ever
	for o in list: g.give(o, false)
	g.next = Game.time; return word

## The player's own men listen to the same words as on the F keys.
func _ask(g: AIGroup, kind: String, p: Vector3, what: Node3D) -> String:
	match kind:
		"board": if what is Vehicle: g.order_board(what); return "Getting in"
		"leave": g.player_order("dismount"); return "Getting out"
		"stop": g.player_order("hold"); return "Waiting"
		"attack": g.player_order("attack", p); return "Attacking"
		"move", "guard", "patrol", "garrison": g.player_order("move", p); return "On the way"
	return ""

## Every gun of theirs that reaches the spot sends six rounds.
func shell(g: AIGroup, p: Vector3) -> int:
	var guns: Array = []; for v in g.vehicles: if is_instance_valid(v): for t: Turret in v.turrets: if t.gunner() and t.gunner().able() and t.mount() and t.mount().def.get("arty", false) and not t.solve(p).is_empty(): guns.append(t)
	if not guns.is_empty(): world.ai.missions.append({"side": g.side, "p": p, "n": 6 * guns.size(), "spread": 30.0, "guns": guns, "t": Game.time, "aim": {}, "label": "", "shot": 0})
	return guns.size()

static func is_arty(g: AIGroup) -> bool:
	for v in g.vehicles: if is_instance_valid(v): for t in v.turrets: if t.mount() and t.mount().def.get("arty", false): return true
	return false

# ================================================================ changing what is there
## Puts something somewhere else. Men let go of high up get a parachute, vehicles fall.
func move(n: Node3D, p: Vector3, yaw: float) -> void:
	if not is_instance_valid(n): return
	used += 1; var high := p.y - world.drop(p, 0.4).y; var from := n.global_position
	if n is Soldier:
		var s := n as Soldier; if s.vehicle: s.leave_vehicle(true, p)
		s.sim_lod = 0; s.global_position = p + Vector3(0, 0.05, 0); s.velocity = Vector3.ZERO; s.fall_v = 0.0; s.look_yaw = yaw; s.drop_chute(); if s.rig: s.rig.yaw = yaw
		s.reset_physics_interpolation(); if high > 25.0: s.on_ground = false; s.open_chute()
	elif n is Vehicle:
		var v := n as Vehicle; var fly: bool = v.drive is DriveAir and high > 8.0 and v.driver() != null and v.can_run(); var b := Basis(Vector3.UP, yaw); var nn := world.data.normal(p.x, p.z, 2.0); if high < 0.6 and above(p) < 0.6 and nn.y < 0.999: var f := -b.z; f = (f - nn * f.dot(nn)).normalized(); b = Basis.looking_at(f, nn)
		v.unpark(); v.global_transform = Transform3D(b, p + Vector3(0, 0.05, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation(); if fly: launch(v, yaw)
		var cr: AICrew = world.ai._crew.get(v.get_instance_id()) if world.ai else null
		if cr: cr.mode = "idle"; cr.path = PackedVector2Array(); cr.seg = 0; cr.dest = Vector3.INF; cr.stuck_t = 0.0; cr.back_until = 0.0
		if cr and cr.pilot: cr.pilot.asked = Vector3.INF; cr.pilot.dest = v.global_position; cr.pilot.want_land = false; cr.pilot.been = false; cr.pilot.set_mode("hold" if fly else "rest")
	elif n is Built: var b := n as Built; world.structs.remove(b.sid); var x := stand(b.type, p, yaw); b.sid = world.structs.place(b.type, x); b.yaw = yaw; b.global_transform = x
	else: n.global_transform = Transform3D(Basis(Vector3.UP, yaw), p)
	n.set_meta("shifted", (n.get_meta("shifted", Vector3.ZERO) as Vector3) + p - from)

## Groups that were carried somewhere else do the same thing there: their posts and rounds move along.
func carry(nodes: Array) -> void:
	var by := {}
	for n: Variant in nodes:
		if not is_instance_valid(n) or not n.has_meta("shifted"): continue
		var d: Vector3 = n.get_meta("shifted"); n.remove_meta("shifted"); var g := group_of(n); if g == null: continue
		var q: Array = by.get(g, [Vector3.ZERO, 0]); q[0] += d; q[1] += n.crew_count() if n is Vehicle else 1; by[g] = q
	for g: AIGroup in by:
		var q: Array = by[g]; if q[1] * 2 < g.members.size(): continue                          # one man alone goes back to his friends
		var d: Vector3 = q[0] / maxf(1.0, nodes.filter(func(n: Variant) -> bool: return is_instance_valid(n) and group_of(n) == g).size()); d.y = 0.0
		for o in g.orders: shift(o, d)
		g.center += d; g.home += d; g.route_to = Vector3.INF; g.order_t = 0.0; for b in g.squad(): b.set_job({"k": "slot"}); b.halt()
		if is_instance_valid(g.leader): g.head = g.leader.look_yaw
		if g.order().get("k", "") == "stay": stay(g)
		g.next = Game.time

func shift(o: Dictionary, d: Vector3) -> void:
	if o.get("now", false) or o.get("k", "") in ["attack", "hunt", "cas", "insert", "rtb"]: return                 # those point at a place that has not moved
	if o.has("p"): o["p"] = world.ground(o.p + d)
	if o.has("pts"): var a := []; for p: Vector3 in o.pts: a.append(world.ground(p + d)); o["pts"] = a
	if o.has("posts"): for q: Dictionary in o.posts: q["p"] = world.ground(q.p + d)
	o.erase("spots")

func remove(n: Variant) -> void:
	if not is_instance_valid(n) or n == pc.s: return
	made.erase(n)
	if n is Soldier:
		var s := n as Soldier; if s.vehicle: s.leave_vehicle(true)
		if world.ai: world.ai.forget(s)
		s.queue_free()
	elif n is Vehicle:
		var v := n as Vehicle
		for i in v.occupants.size():
			var o := v.occupants[i]; if o == null: continue
			o.leave_vehicle(true); if o != pc.s and not o.is_human: remove(o)
		if world.ai: for g in world.ai.groups: g.vehicles.erase(v)
		v.queue_free()
	elif n is Built: world.structs.remove(n.sid); n.queue_free()
	elif n is Charge: n.gone = true; n.queue_free()
	else: n.queue_free()

## As good as new.
func mend(n: Node3D) -> void:
	used += 1
	if n is Soldier: (n as Soldier).full_heal()
	elif n is Vehicle: var v := n as Vehicle; v.repair(true); v.rearm(); v.fuel = 1.0; for o in v.occupants: if o and not o.dead: o.full_heal()

func parts_of(v: Vehicle) -> Array:
	var o := []
	for p: Array in PARTS:
		var ok := true
		match p[0]:
			"rotor", "tail": ok = v.kind == "heli"
			"wings", "tailfin": ok = v.kind == "plane"
			"inst": ok = v.drive is DriveAir
			"tyre": ok = v.kind == "wheeled"
			"track": ok = v.kind == "tracked"
			"turret": ok = not v.turrets.is_empty() and v.kind != "static"
			"engine", "fuel": ok = v.kind != "static"
		if ok: o.append(p)
	return o

## Breaks one part of a vehicle, to see what happens then.
func break_part(v: Vehicle, part: String) -> void:
	if v.wrecked: return
	used += 1; v.unpark()
	match part:
		"engine": v.comp.engine = 0.0; if v.engine_on: v.set_engine(false)
		"rotor", "wings": v.comp.rotor = 0.0
		"tail", "tailfin": v.comp.tail = 0.0
		"fuel": v.comp.fuel = 0.0
		"inst": v.comp.inst = 0.0
		"tyre": var g := v.drive as DriveGround; var ok := g.wheels.filter(func(w: Variant) -> bool: return w.hp > 0.0) if g else []; if not ok.is_empty(): ok[randi() % ok.size()].hp = 0.0; Sfx.at("tyre_pop" if Sfx.has("tyre_pop") else "hit_metal", v.global_position)
		"track": v._break_track("track_l" if v.comp.track_l > 0.0 and (randf() < 0.5 or v.comp.track_r <= 0.0) else "track_r", 2.0)
		"turret": for t in v.turrets: t.health = 0.0
		"fire": v.ignite()
		"explode": v.explode(null)

func harm(men: Array, how: String) -> void:
	used += 1
	for s: Soldier in men:
		if s.dead: continue
		match how:
			"wound": s.hurt(0.32, [Soldier.Part.BODY, Soldier.Part.LEG_L, Soldier.Part.ARM_R].pick_random(), null, Vector3.ZERO, "bullet")
			"out": s.knock_out(30.0)
			"kill": s.die(null, "zeus", Vector3(randf_range(-1, 1), 1.0, randf_range(-1, 1)) * 40.0)

## The player becomes this one; the old body gets a mind of its own.
func become(o: Soldier) -> void:
	var old := pc.s; if o == null or o == old or o.dead: return
	if o.group is AIGroup and (o.group as AIGroup).asleep: (o.group as AIGroup).wake()
	pc.attach(o); used += 1
	if is_instance_valid(old) and not old.dead and world.ai:
		var g := old.group as AIGroup
		if g: g.remove(old); g.add(old)
		else: world.ai.make_group([old])
	pc.hud.note("You are now %s" % o.display_name, "person", UIKit.ACCENT)

## The player at the wheel, whatever it is doing right now. Whoever sat there moves over or is sent home.
func put_me_in(v: Vehicle) -> bool:
	var s := pc.s; if s == null or s.dead or v == null or v.wrecked or v.occupants.is_empty(): return false
	var o := v.occupants[0]; if o == s: return true
	if o:
		var free := v.free_seats(); v.unseat(o); o.vehicle = null; o.seat_idx = -1
		if free.is_empty() or not v.board(o, free[0]): remove(o)
	if not v.board(s, 0): return false
	var a := v.drive as DriveAir; if v.kind != "static" and not v.engine_on: v.set_engine(true)
	if a and v.altitude() > 4.0: a.hover = v.kind == "heli"; a.stick = Vector2.ZERO; a.throttle = maxf(a.throttle, 0.6) if v.kind == "plane" else a.throttle
	s.look_yaw = C.yaw_of(-v.global_basis.z); used += 1; return true

## Men from anywhere become one group.
func team(men: Array) -> AIGroup:
	if world.ai == null or men.is_empty(): return null
	for m: Soldier in men: if m.group is AIGroup: (m.group as AIGroup).remove(m)
	var c := (men[0] as Soldier).global_position; var g: AIGroup = world.ai.make_group(men, {"k": "guard", "p": world.ground(c)}); used += 1
	for m: Soldier in men: m.side = (men[0] as Soldier).side; if m.vehicle is Vehicle: g.adopt(m.vehicle)
	return g

func teleport(p: Vector3) -> void:
	var s := pc.s; if s == null or s.dead: return
	world.structs.flush(p); world.veg.flush(p); var v := s.vehicle as Vehicle
	if v == null: s.global_position = (world.ground(p) if above(p) < 0.6 else p) + Vector3(0, 0.15, 0); s.velocity = Vector3.ZERO; s.reset_physics_interpolation(); return
	var fly: bool = v.drive is DriveAir and v.altitude() > 4.0; var q := world.ground(p) if fly else flat(p); var yaw := C.yaw_of(-v.global_basis.z); v.unpark(); v.global_transform = Transform3D(Basis(Vector3.UP, yaw), q + Vector3(0, (120.0 if v.kind == "heli" else 300.0) if fly else 0.8, 0)); v.linear_velocity = C.dir_from(yaw, 0.0) * (C.flat(v.linear_velocity).length() if fly else 0.0); v.angular_velocity = Vector3.ZERO; v._pv = v.linear_velocity; v.reset_physics_interpolation()

# ================================================================ copies and second thoughts
func _man(s: Soldier) -> Dictionary: return {"fac": s.faction, "role": s.role, "side": s.side, "yaw": s.look_yaw, "stance": s.stance, "g": s.group.get_instance_id() if s.group else 0, "mine": s.group is AIGroup and (s.group as AIGroup).led_by_human}
func _plan(g: AIGroup) -> Dictionary: return {"orders": g.orders.duplicate(true), "oi": g.oi} if g else {}

## Everything needed to make this again.
func describe(n: Node3D) -> Dictionary:
	if not is_instance_valid(n) or n.is_queued_for_deletion(): return {}
	var x := n.global_transform
	if n is Vehicle:
		var v := n as Vehicle; var men := []; if v.wrecked: return {}
		for i in v.occupants.size(): var o := v.occupants[i]; if o and not o.dead and not o.is_human: men.append([i, _man(o)])
		return {"t": "vehicle", "id": v.id, "pal": v.palette, "x": x, "yaw": C.yaw_of(-x.basis.z), "fly": v.drive is DriveAir and v.engine_on and v.altitude() > 4.0, "sp": v.linear_velocity.length(), "hull": v.hull, "fuel": v.fuel, "comp": v.comp.duplicate(), "men": men, "plan": _plan(group_of(v))}
	if n is Soldier: var s := n as Soldier; return {} if s.dead or s.is_human else {"t": "man", "x": Transform3D(Basis(), x.origin), "yaw": s.look_yaw, "man": _man(s), "plan": _plan(s.group as AIGroup)}
	if n is Built: return {"t": "thing", "id": n.type, "x": x, "yaw": n.yaw}
	if n is Crate: return {"t": "crate", "id": n.kind, "pal": n.palette, "x": x, "yaw": n.rotation.y, "cargo": n.cargo}
	if n is Charge: return {"t": "charge", "id": n.kind, "x": x, "yaw": n.rotation.y, "side": n.side, "by": n.by}
	if n is RangeTarget: return {"t": "target", "id": n.kind, "x": x, "yaw": n.rotation.y}
	return {}

## Makes them again, `by` metres away from where they were.
func restore(list: Array, by := Vector3.ZERO) -> Array[Node3D]:
	var out: Array[Node3D] = []; var clubs := {}; var plans := {}; var again := by == Vector3.ZERO; used += 1
	for e: Dictionary in list:
		if e.is_empty(): continue
		var x: Transform3D = e.x; if not again: var h := above(x.origin); x.origin += by; x.origin.y = world.height_at(x.origin.x, x.origin.z) + maxf(h, 0.0)
		match e.t:
			"vehicle":
				var v := put_vehicle(e.id, x.origin, e.yaw, {"pal": e.pal}); if again: v.global_transform = x
				v.hull = e.hull; v.fuel = e.fuel; v.comp = (e.comp as Dictionary).duplicate(); if e.fly: launch(v, e.yaw, e.sp if v.kind == "plane" else 0.0)
				var ms := []; for m: Array in e.men: var s := _again(m[1], x.origin); v.board(s, m[0]); ms.append(s); _club(clubs, plans, m[1], s, e.plan, v)
				out.append(v)
			"man": var s := _again(e.man, x.origin); s.stance = e.man.stance; _club(clubs, plans, e.man, s, e.plan, null); out.append(s)
			"thing": out.append(put_thing(e.id, x.origin, e.yaw, x if again else Transform3D.IDENTITY))
			"crate":
				var c := Crate.create(e.id, x.origin, e.yaw, e.pal); c.cargo.title = e.cargo.title; made.append(c); out.append(c)
				for q: Dictionary in e.cargo.stuff:
					if q.kind != "weapon": c.cargo.add_item(q.id, q.n, q.ammo); continue
					var w := Firearm.new(q.id); if not w.def.get("mags", []).is_empty(): w.load_mag(w.def.mags[0])
					c.cargo.add_weapon(q.ref if again else w)
			"charge":
				var c := Charge.lay(e.id, x.origin, e.yaw, e.side, e.by if is_instance_valid(e.by) else null); if again: c.global_transform = x
				made.append(c); out.append(c)
			"target": out.append(put_target(e.id, x.origin, e.yaw))
	for k: int in clubs:
		var ms: Array = clubs[k][0]; if ms[0].get_meta("mine", false) and is_instance_valid(pc.s) and not pc.s.dead: join(ms, pc.s); continue
		var g: AIGroup = world.ai.make_group(ms); for v: Vehicle in clubs[k][1]: g.adopt(v)
		var pl: Dictionary = plans[k]
		for o: Dictionary in pl.get("orders", []):
			var q := o.duplicate(true); if not again: shift(q, by)
			g.orders.append(q)
		g.oi = mini(pl.get("oi", 0), g.orders.size())
	return out

func _again(m: Dictionary, p: Vector3) -> Soldier:
	var s := world.spawn_soldier(m.fac, m.role, p, m.yaw); s.side = m.side; s.set_meta("mine", m.mine); made.append(s); return s

func _club(clubs: Dictionary, plans: Dictionary, m: Dictionary, s: Soldier, plan: Dictionary, v: Vehicle) -> void:
	if world.ai == null: return
	if not clubs.has(m.g): clubs[m.g] = [[], []]; plans[m.g] = plan
	clubs[m.g][0].append(s); if v and v not in clubs[m.g][1]: clubs[m.g][1].append(v)

## What was done last, so that it can be taken back: {"new": nodes}, {"old": descriptions} or {"was": [[node, place, yaw]]}.
func remember(what: Dictionary) -> void:
	done.append(what); if done.size() > 80: done.pop_front()

func undo() -> String:
	while not done.is_empty():
		var u: Dictionary = done.pop_back()
		if u.has("new"):
			var n := 0; for q: Variant in u.new: if is_instance_valid(q): remove(q); n += 1
			if n > 0: return "Taken away again"
		elif u.has("old"):
			if not restore(u.old).is_empty(): return "Back again"
		elif u.has("was"):
			var ns := []; for q: Array in u.was: if is_instance_valid(q[0]): move(q[0], q[1], q[2]); ns.append(q[0])
			carry(ns); if not ns.is_empty(): return "Put back"
	return ""

# ================================================================ the sandbox menu: in front of the player
## crew: "" nobody, "mine", "enemy". inside: the player takes the driver's or gunner's seat at once.
func add_vehicle(id: String, pal := "", who := "", inside := false, flying := false) -> Vehicle:
	var d := VDB.get_def(id); var p := ahead(room_of(d)); var yaw := C.yaw_of(eye_dir()); var fac := mode.faction if who != "enemy" else foe(); var up := 0.0
	if d.kind == "plane" and inside and not flying and not world.runways.is_empty(): var r := runway(); p = r[0]; yaw = r[1]
	if flying: up = 260.0 if d.kind == "plane" else 70.0; p = world.ground(me() + eye_dir() * 60.0)
	if pal == "": pal = Loadouts.FACTIONS[fac].palette
	var v := put_vehicle(id, p, yaw, {"pal": pal, "air": up}); Sfx.at("task_done", p, -4.0)
	if inside: if pc.s.vehicle: pc.s.leave_vehicle(true)
	if inside: v.board(pc.s, 0); pc.s.look_yaw = yaw; v.set_engine(d.kind not in ["static"]); if flying: launch(v, yaw)
	if who != "": crew(v, fac, "join" if inside else ("attack" if who == "enemy" else "guard"))
	return v

func add_group(fac: String, template: Variant, first: String, dist: float) -> AIGroup:
	var p := ahead(3.0, dist if dist > 0.0 else 9.0); if dist > 0.0: p = open(p)
	return put_group(fac, template, p, C.yaw_of(me() - p), first)

# ================================================================ ready-made battles
func fight(kind: String, c := Vector3.INF) -> void:
	var at := me(); var d := eye_dir(); var side := d.rotated(Vector3.UP, PI / 2); var far := c != Vector3.INF; if not far: c = open(at + d * 260.0)
	var mine := mode.faction; var f := foe(); var ai: AIDirector = world.ai; var msg := ""; used += 1
	match kind:
		"skirmish", "battle":
			var gap := 175.0 if kind == "skirmish" else 280.0
			for i in 2:
				var off := d * (i * 60.0 - 30.0); var t := "fireteam" if kind == "skirmish" else "squad"; _side(ai.spawn_group(mine, t, open(c - side * gap + off), C.yaw_of(side), {"k": "attack", "p": c})); _side(ai.spawn_group(f, t, open(c + side * gap + off), C.yaw_of(-side), {"k": "attack", "p": c}))
			if kind == "battle": for q: Array in [[mine, -1.0], [f, 1.0]]: _side(ai.spawn_crewed("apc_wheeled_west" if q[0] == "west" else "apc_wheeled", q[0], flat(c + side * (gap + 40.0) * q[1]), C.yaw_of(side * -q[1]), {"k": "attack", "p": c}))
			msg = "Friends come from the left, enemies from the right"
		"tanks":
			for i in 3:
				var off := d * (i * 45.0 - 45.0); for q: Array in [[mine, -1.0], [f, 1.0]]: _side(ai.spawn_crewed("tank_west" if q[0] == "west" else "tank_east", q[0], flat(c + side * 520.0 * q[1] + off), C.yaw_of(side * -q[1]), {"k": "attack", "p": c}))
			msg = "Six tanks are looking for each other"
		"waves": waves = {"n": 0, "t": Game.time + 12.0, "p": at, "groups": []}; msg = "The first wave is on its way"
		"village":
			var t := world.nearest_place(at if not far else c); if t.is_empty(): pc.hud.note("There is no village near", "house", UIKit.BAD); return
			var tp := world.ground(Vector3(t.x, 0, t.z)); for i in 3: _side(ai.spawn_group(f, ["fireteam", "patrol", "mg_team"][i], open(tp + Vector3(i * 12.0 - 12.0, 0, 6.0)), randf() * TAU, {"k": "garrison", "p": tp, "r": clampf(float(t.radius) * 0.6, 25.0, 90.0)}))
			var pts := ring(tp, float(t.radius) * 0.8); _side(ai.spawn_group(f, "patrol", pts[0], 0.0, {"k": "patrol", "pts": pts})); put_group(mine, "squad", open(at + C.dir_from(randf() * TAU, 0.0) * 8.0), 0.0, "join")
			mode.marks = mode.marks.filter(func(m: Dictionary) -> bool: return m.get("tag", "") != "village"); mode.marks.append({"pos": tp, "icon": "attack", "label": "Clear " + t.name, "col": Color(0.75, 0.15, 0.08), "r": t.radius, "tag": "village"}); pc.set_meta("waypoint", tp); msg = "%s is full of them. Your squad is ready." % t.name
		"airdrop":
			var lz := flat(c); for i in 2: var a := lz - side * (1500.0 + i * 160.0) + d * 40.0 * i; a.y = world.height_at(a.x, a.z) + 60.0; var id := "heli_transport_west" if mine == "west" else "heli_transport_east"; var g: AIGroup = ai.spawn_crewed(id, mine, a, C.yaw_of(side), {"k": "insert", "p": flat(lz + d * i * 45.0), "then": {"k": "attack", "p": nearest_enemy(lz, side_of(mine), lz)}}, ["leader", "autorifle", "grenadier", "rifleman", "medic", "at", "rifleman"]); launch(g.vehicles[0], C.yaw_of(side), 30.0); _side(g)
			_side(ai.spawn_group(f, "fireteam", open(lz + side * 230.0), 0.0, {"k": "guard", "p": lz + side * 230.0})); msg = "Two helicopters are inbound"
		"airstrike": put_fire("airstrike", aim(1500.0) if not far else c, mine); msg = "A jet is inbound"
		"mortars": put_fire("mortar", aim(1500.0) if not far else c); msg = "Splash in a few seconds"
		"convoy": msg = _convoy(f, at if not far else c)
	Sfx.ui("radio_beep", -6.0); if msg != "": pc.hud.note(msg, "radio", UIKit.ACCENT, 6.0)

func _side(g: AIGroup) -> AIGroup:
	made.append_array(g.members); made.append_array(g.vehicles); if g.passengers is AIGroup: made.append_array((g.passengers as AIGroup).members)
	return g

func _convoy(f: String, at: Vector3) -> String:
	var m2 := Vector2(at.x, at.z); var n := world.roads.nearest(at); if n.is_empty() or (n.p as Vector2).distance_to(m2) > 900.0: return "There is no road near"
	var a := Vector2.INF; var b := Vector2.INF
	for i in 60:
		var q := at + Vector3(cos(i * 2.4), 0, sin(i * 2.4)) * (420.0 + i * 16.0); if absf(q.x) > world.data.half - 200.0 or absf(q.z) > world.data.half - 200.0: continue
		var m := world.roads.nearest(q, 150.0); if m.is_empty(): continue
		if a == Vector2.INF: a = m.p
		elif (m.p as Vector2).distance_to(a) > 800.0: b = m.p; break
	if b == Vector2.INF: return "No long enough road near"
	var ids := ["jeep_hmg", "truck_transport", "truck_ammo", "apc_wheeled" if f == "east" else "apc_wheeled_west"]; var goal := world.ground(Vector3(b.x, 0, b.y)); var rt := world.roads.route(world.ground(Vector3(a.x, 0, a.y)), goal); var lead: AIGroup = null; if rt.size() < 2: return "No way through"
	for i in ids.size():
		var q: Array = RoadGraph.at(rt, 66.0 - i * 20.0); var p := world.ground(Vector3(q[0].x, 0, q[0].y)); var yaw := C.yaw_of(Vector3(q[1].x, 0, q[1].y)); var men: Array = ["leader", "rifleman", "at", "rifleman"] if ids[i] == "truck_transport" else []
		var g := _side(world.ai.spawn_crewed(ids[i], f, p, yaw, {"k": "move", "p": goal} if lead == null else {"k": "follow", "g": lead}, men)); if lead == null: lead = g
	var mid: Array = RoadGraph.at(rt, RoadGraph.length(rt) * 0.5); pc.set_meta("waypoint", world.ground(Vector3(mid[0].x, 0, mid[0].y))); return "Convoy coming from the %s. Waypoint set on the road." % C.compass_word(C.bearing(at, world.ground(Vector3(a.x, 0, a.y))))

func _process(_dt: float) -> void:
	if world == null: return
	for s: Array in showers.duplicate():
		if Game.time < s[0]: continue
		showers.erase(s); var dir := Vector3(0.05, -1, 0.02).normalized() if s[2] != "r122" else (eye_dir() * 0.35 + Vector3(0, -1, 0)).normalized(); var p: Vector3 = s[1]; p.y = world.height_at(p.x, p.z); p -= dir * (420.0 / -dir.y)
		Ballistics.fire({"ammo": s[2], "pos": p, "dir": dir, "v": 110.0, "by": null, "side": pc.s.side if is_instance_valid(pc.s) else 0})
	if waves.is_empty() or not is_instance_valid(pc.s): return
	var left := 0; for g: AIGroup in waves.groups: left += g.members.size()
	if Game.time > waves.t or left <= 2 and waves.n > 0 and Game.time > waves.t - 70.0: _next_wave()

func _next_wave() -> void:
	waves.n += 1; waves.t = Game.time + 100.0; var n: int = waves.n; var at := me(); var a := randf() * TAU; var o := {"k": "attack", "p": at}; var gs: Array = waves.groups
	for i in mini(1 + n / 2, 4): var p := open(at + Vector3(cos(a + i * 0.5), 0, sin(a + i * 0.5)) * randf_range(320.0, 460.0)); gs.append(_side(world.ai.spawn_group(foe(), ["fireteam", "patrol", "squad", "mg_team", "at_team"][(n + i) % 5], p, C.yaw_of(at - p), o.duplicate())))
	if n >= 3: var ids := ["jeep_hmg", "apc_wheeled", "ifv_east", "tank_east"]; var p := flat(at + Vector3(cos(a), 0, sin(a)) * 650.0); gs.append(_side(world.ai.spawn_crewed(ids[mini((n - 3) / 2, 3)], foe(), p, C.yaw_of(at - p), o.duplicate())))
	pc.hud.banner("Wave %d" % n, "from the " + C.compass_word(C.bearing(at, at + Vector3(cos(a), 0, sin(a)))), "attack", UIKit.BAD); Sfx.ui("radio_beep", -4.0)

# ================================================================ tidying up
## The fallen and the wrecks; with `everything` also whoever is still standing: in the sandbox all of them, elsewhere only what was made here.
func clean_up(everything := false) -> void:
	var all_ := mode is Sandbox; var mine := made.duplicate(); var veh: Variant = pc.s.vehicle if is_instance_valid(pc.s) else null
	for v: Vehicle in world.vehicles.duplicate(): if v != veh and (v.wrecked or everything and v in mine): remove(v)
	for s: Soldier in world.soldiers.duplicate(): if s != pc.s and s.vehicle == null or s != pc.s and s.vehicle != veh: if s.dead or everything and (all_ or s in mine): remove(s)
	if everything:
		for n: Variant in mine: if is_instance_valid(n) and n != veh and not n is Soldier and not n is Vehicle: remove(n)
		waves = {}; showers.clear(); if world.ai: world.ai.missions.clear()
	tidy()

func tidy() -> void: made.assign(made.filter(func(n: Variant) -> bool: return is_instance_valid(n)))
