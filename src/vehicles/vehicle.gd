class_name Vehicle
extends RigidBody3D
## Anything with seats: cars, armour, aircraft and static weapons. Physics, crew, armour, damage and stores.

signal destroyed(by: Soldier)
signal crew_changed

## Toughness in kJ of kinetic energy, HEAT base damage, kg of TNT that wrecks it on contact.
const TOUGH := {"soft": [170.0, 2.0, 1.1], "light": [420.0, 1.35, 4.0], "apc": [720.0, 1.0, 8.0], "ifv": [950.0, 0.9, 10.0], "aa": [800.0, 1.0, 8.0], "arty": [850.0, 1.0, 8.0], "mbt": [6200.0, 0.55, 30.0], "air": [620.0, 0.52, 2.2], "static": [110.0, 2.0, 0.6], "at": [90.0, 2.0, 0.5]}

var id := ""; var def := {}; var kind := "wheeled"; var side := C.Side.EAST; var palette := "east"
var model: Node3D; var box := AABB(); var half := Vector3.ONE; var seat_nodes: Array[Node3D] = []; var occupants: Array[Soldier] = []
var turrets: Array[Turret] = []; var pilot_gun: Turret; var drive: RefCounted; var vis: VehicleVis
var engine_on := false; var fuel := 1.0; var lights := false; var lamp_node: Node3D; var horn := false; var horn_until := 0.0; var _splash := 0.0; var last_driver: Soldier; var last_hit_by: Soldier; var fired_at := -100.0
var hull := 1.0; var comp := {"engine": 1.0, "fuel": 1.0, "ammo": 1.0, "track_l": 1.0, "track_r": 1.0, "rotor": 1.0, "tail": 1.0, "inst": 1.0}      # rotor = wings of a plane, inst = instruments
var wrecked := false; var burning := -1.0; var parked := false; var still_t := 0.0; var sim_lod := 0; var remote_fire := false; var locked := false; var disabled_by_player := false; var asleep := false
var cargo := Cargo.new(); var flares := 0; var flare_t := -100.0; var _spoof := {}; var smokes := 0; var smoke_t := -100.0
var rotor_hub := Vector3(0, 3, 0); var exits := {}; var points := {}; var stores: Array[Node3D] = []; var store_rest: Array[Vector3] = []; var _pv := Vector3.ZERO; var _hit_cd := 0.0; var _crush_t := 0.0; var debug_log := Callable()
var brain: RefCounted; var group: RefCounted; var radar_lock_t := -100.0; var rotor_cd := 0.0

static func create(vid: String, pal := "", x := Transform3D.IDENTITY) -> Vehicle:
	var v := Vehicle.new(); v.setup(vid, pal); if Game.world: Game.world.add_child(v)
	v.global_transform = x; v.reset_physics_interpolation(); return v

func setup(vid: String, pal := "") -> void:
	id = vid; def = VDB.get_def(vid); kind = def.kind; side = def.side; palette = pal if pal != "" else (def.palette if def.palette != "" else ["west", "east", "guer", "civ#%d" % (randi() % 6)][side]); name = vid; cargo.title = def.name
	mass = def.mass; can_sleep = true; collision_layer = C.L_VEHICLE; collision_mask = C.L_WORLD | C.L_VEHICLE | C.L_TREE | C.L_ITEM | C.L_FENCE; continuous_cd = kind == "plane"; linear_damp_mode = DAMP_MODE_REPLACE; angular_damp_mode = DAMP_MODE_REPLACE; linear_damp = 0.0; angular_damp = 0.05
	var pm := PhysicsMaterial.new(); pm.friction = 0.35; pm.bounce = 0.05; physics_material_override = pm
	model = DB.model(def.path, palette); add_child(model); model.name = "model"; var first := true
	for m in MatLib.find_meshes(model):
		var nm := String(m.name)
		if nm.begins_with("col_"):
			var cs := CollisionShape3D.new(); cs.shape = m.mesh.create_convex_shape(true, false); add_child(cs); cs.transform = C.rel_xform(m, model); var ab := cs.transform * m.get_aabb(); cs.set_meta("bottom", ab.position.y); box = ab if first else box.merge(ab); first = false; m.queue_free(); m.visible = false
	if first: var cs := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(1, 1, 1); cs.shape = b; cs.position.y = 0.6; add_child(cs); box = AABB(Vector3(-0.5, 0.1, -0.5), Vector3.ONE)
	half = box.size * 0.5
	if kind == "heli": var hb := C.find(model, "rotor_main"); if hb: var cs := CollisionShape3D.new(); var cy := CylinderShape3D.new(); cy.radius = 0.42; cy.height = 0.55; cs.shape = cy; add_child(cs); cs.position = C.rel_xform(hb, model).origin - Vector3(0, 0.22, 0)      # the hub can be hit
	for h: String in def.get("hide", []): var n := C.find(model, h); if n: n.visible = false
	for i in def.seats.size(): seat_nodes.append(_marker(def.seats[i].node, i)); occupants.append(null)
	for e: String in ["exit_l", "exit_r", "exit_back"]: var n := C.find(model, e); if n: exits[e] = C.rel_xform(n, model).origin
	for e: String in ["engine", "fuel", "ammo"]: var n := C.find(model, e); points[e] = C.rel_xform(n, model).origin if n else box.get_center()
	if def.get("light", false): lamp_node = C.find(model, "beam")
	var rh := C.find(model, "rotor_main"); if rh: rotor_hub = C.rel_xform(rh, model).origin
	var rt := C.find(model, "rotor_tail"); points.tail = C.rel_xform(rt, model).origin if rt else Vector3(0, box.position.y + box.size.y * 0.6, box.end.z - 0.8)
	for n: Node in model.find_children("missile_*", "Node3D", true, false) + model.find_children("bomb_*", "Node3D", true, false): stores.append(n); store_rest.append(C.rel_xform(n, model).origin)
	# mass distribution
	center_of_mass_mode = CENTER_OF_MASS_MODE_CUSTOM; var bc := box.get_center(); center_of_mass = Vector3(0, clampf(box.position.y + box.size.y * (0.26 if kind != "heli" else 0.45), 0.35, 2.0), 0.0 if kind in ["heli", "plane"] else bc.z * 0.6)
	var s := box.size; inertia = Vector3(s.y * s.y + s.z * s.z, s.x * s.x + s.z * s.z, s.x * s.x + s.y * s.y) * mass / 12.0 * (1.15 if kind != "plane" else 0.8)
	match kind:
		"wheeled", "tracked": drive = DriveGround.new(); drive.setup(self, model)
		"heli", "plane": drive = DriveAir.new(); drive.setup(self, model); flares = 60 if def.threat == "air" and side != C.Side.CIV else 0
		"static": freeze = true; freeze_mode = FREEZE_MODE_STATIC; parked = true
	if def.threat in ["mbt", "ifv", "apc"]: smokes = 2
	for i in def.turrets.size(): var t := Turret.new(); turrets.append(t); t.setup(self, i, def.turrets[i], model); t.apply()
	if not turrets.is_empty() and kind != "heli" and turrets[0].base != model:
		var ty: float = C.rel_xform(turrets[0].base, model).origin.y
		for cs: Node in get_children(): if cs is CollisionShape3D and cs.has_meta("bottom") and (cs.get_meta("bottom") as float) > ty - 0.12: turrets[0].shapes.append([cs, cs.transform])
	if kind == "wheeled" and def.threat == "light" and not turrets.is_empty() and turrets[0].gun and turrets[0].muzzle != turrets[0].gun:                      # so can a gun in the open
		var gx := C.rel_xform(turrets[0].gun, model); var ml := gx.affine_inverse() * C.rel_xform(turrets[0].muzzle, model).origin; var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(0.20, 0.22, clampf(ml.length() * 0.75, 0.4, 1.4)); cs.shape = bx; add_child(cs); cs.transform = gx * Transform3D(Basis(), ml * 0.4); turrets[0].shapes.append([cs, cs.transform])
	if def.has("pilot_weapons"): pilot_gun = Turret.new(); pilot_gun.setup_fixed(self, def.pilot_weapons, model)
	vis = VehicleVis.new(); vis.setup(self, model)

func _marker(n: String, i: int) -> Node3D:
	var m := C.find(model, n)
	if m == null: m = Node3D.new(); m.name = n; model.add_child(m); m.position = Vector3(-0.4 + 0.8 * (i % 2), 0.9, 0.2 * i)
	return m

func _ready() -> void:
	add_to_group("vehicles"); if Game.world and self not in Game.world.vehicles: Game.world.vehicles.append(self)

func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE and is_instance_valid(Game.world): Game.world.vehicles.erase(self)

# ================================================================ crew
func seat_node(i: int) -> Node3D: return seat_nodes[i]
func driver() -> Soldier: return occupants[0] if not def.seats.is_empty() and def.seats[0].role == "driver" else null
func altitude() -> float: return global_position.y - maxf(Game.world.height_at(global_position.x, global_position.z), 0.0) if Game.world else global_position.y
## Is there somebody at the controls who can use them?
func steered() -> bool: var o := driver(); return o != null and not o.dead and not o.unconscious
## What its lamps light up, see World.beams.
func beam() -> Array:
	if lamp_node: return [lamp_node.global_position, -lamp_node.global_basis.z.normalized(), 0.9945, 260.0, get_rid()]
	return [global_transform * Vector3(0, minf(1.0, half.y * 1.2), -half.z), -global_basis.z.normalized(), 0.89, 70.0, get_rid()]

func engine_point() -> Vector3: return global_transform * (points.engine as Vector3)

func crew_count() -> int:
	var n := 0
	for o in occupants: if o and not o.dead: n += 1
	return n

func side_now() -> int:
	for o in occupants: if o and not o.dead: return o.side
	return -1

func turret_of(i: int) -> Turret:
	if i < 0 or i >= def.seats.size(): return null
	if def.seats[i].turret >= 0: return turrets[def.seats[i].turret]
	return pilot_gun if def.seats[i].role == "driver" else null

func hull_dist(p: Vector3) -> float:
	var l := global_transform.affine_inverse() * p; var c := l.clamp(box.position, box.end); return l.distance_to(c)

func seat_free(i: int) -> bool:
	return occupants[i] == null

## Can this soldier climb in now? Returns "" or the reason why not.
func why_not(s: Soldier, i := -1) -> String:
	if wrecked: return "wrecked"
	if burning >= 0.0: return "on fire"
	if locked: return "locked"
	if linear_velocity.length() > 4.0: return "moving"
	var sd := side_now(); if sd >= 0 and C.hostile(sd, s.side): return "occupied by the enemy"
	if i >= 0 and not seat_free(i): return "taken"
	return ""

func free_seats() -> Array[int]:
	var o: Array[int] = []
	for i in occupants.size(): if occupants[i] == null: o.append(i)
	return o

## Nobody at the controls: the foot slips off the pedal, the stick goes where it likes.
func _limp(dt: float) -> void:
	if limp_t <= 0.0:
		limp = Vector2(randf_range(-1.0, 1.0), randf_range(-0.3, 1.0)).normalized(); var o := driver()
		if o and Game.player and Game.player != o and Game.player.vehicle == self and Game.controller: Game.controller.hud.note("The pilot is hit" if drive is DriveAir else "The driver is hit", "stick" if drive is DriveAir else "wheel", UIKit.BAD)
	limp_t += dt
	if drive is DriveGround:
		drive.throttle = move_toward(drive.throttle, 0.0, dt * 1.2); drive.steer = move_toward(drive.steer, limp.x * 0.3, dt * 0.5); drive.brake = 0.0; if absf(drive.speed) < 3.0: drive.handbrake = true
	else:
		var a: DriveAir = drive; a.hover = false; a.climb_goal = NAN; a.pedal = move_toward(a.pedal, 0.0, dt * 2.0); a.stick = a.stick.lerp(Vector2.ZERO if a.landed else limp * 0.10, 1.0 - exp(-4.0 * dt)); a.lift = move_toward(a.lift, -1.0 if a.landed else -0.12, dt * 0.5)

## Seat order for someone in a hurry: drive if nobody does, then guns, then anywhere.
func best_seat(_s: Soldier = null, nearest := Vector3.INF) -> int:
	var order := ["driver", "gunner", "commander", "copilot", "cargo"]; var best := -1; var bs := 1e9
	for i in free_seats():
		var sc := float(order.find(def.seats[i].role)) * 10.0; if nearest != Vector3.INF: sc += minf(9.0, seat_nodes[i].global_position.distance_to(nearest))
		if sc < bs: bs = sc; best = i
	return best

func seat_label(i: int) -> String:
	var s: Dictionary = def.seats[i]; var r: String = s.role
	match r:
		"driver": return "Pilot" if kind in ["heli", "plane"] else "Driver"
		"gunner": return "Gunner" if s.node != "seat_gunner_l" and s.node != "seat_gunner_r" else ("Left door gun" if s.node.ends_with("l") else "Right door gun")
		"cargo": return "Passenger"
	return r.capitalize()

func board(s: Soldier, i: int) -> bool:
	if i < 0 or i >= occupants.size() or occupants[i] or s.dead or wrecked: return false
	var old: Node3D = s.vehicle
	if old == self: occupants[s.seat_idx] = null
	elif old: s.leave_vehicle(true)
	unpark(); occupants[i] = s
	if old == self: s.vehicle = null
	s.enter_vehicle(self, i); Sfx.at("door" if not def.get("amphib", false) and kind != "tracked" else "hatch", global_position, -6.0)
	var t := turret_of(i)
	if t and not t.fixed: t.aim = t.sight_dir(); t.raw = false; t.trigger = false
	if lamp_node: lights = lights or Game.world.darkness() > 0.3
	if def.seats[i].role == "driver": last_driver = s; if kind != "static" and not engine_on and s.is_human: set_engine(true)
	crew_changed.emit(); return true

## Push somebody who is out of action over to our own seat and take his.
func relieve(s: Soldier, i: int) -> bool:
	if i < 0 or i >= occupants.size() or s.vehicle != self or s.dead or wrecked or i == s.seat_idx: return false
	var o := occupants[i]; if o == null: return board(s, i)
	if not o.dead and not o.unconscious: return false
	var j := s.seat_idx; unseat(s); unseat(o); s.vehicle = null; o.vehicle = null; occupants[j] = o; o.enter_vehicle(self, j); return board(s, i)

func unseat(s: Soldier) -> void:
	var i := occupants.find(s); if i < 0: return
	occupants[i] = null; var t := turret_of(i)
	if t: t.trigger = false; t.raw = false; t.lay = {}
	if i == 0 and drive: _release()
	crew_changed.emit()

func _release() -> void:
	if drive is DriveGround: drive.throttle = 0.0; drive.steer = 0.0; drive.brake = 0.0; drive.handbrake = false
	elif drive: drive.stick = Vector2.ZERO; drive.pedal = 0.0; drive.lift = 0.0

func exit_point(i: int) -> Vector3:
	var n := seat_nodes[i] if i >= 0 else null; var lp: Vector3 = global_transform.affine_inverse() * n.global_position if n else Vector3.ZERO; var order: Array[String] = ["exit_l", "exit_r", "exit_back"]; if lp.x > 0.0: order = ["exit_r", "exit_l", "exit_back"]
	if n and def.seats[i].role == "cargo" and exits.has("exit_back") and not def.seats[i].open: order.push_front("exit_back")
	if kind == "static": return _ground(global_transform * (lp + Vector3(0, 0, 0.7)) if lp.length() < 6.0 else global_position)
	var w := get_world_3d().direct_space_state; var sh := CapsuleShape3D.new(); sh.radius = 0.28; sh.height = 1.3; var q := PhysicsShapeQueryParameters3D.new(); q.shape = sh; q.collision_mask = C.MASK_MOVE; q.exclude = [get_rid()]; var fallback := Vector3.INF; var cand: Array[Vector3] = []
	for e in order:
		if not exits.has(e): continue
		cand.append(exits[e] if e == "exit_back" else Vector3(exits[e].x, 0, lerpf(exits[e].z, lp.z, 0.7)))
	for sx: float in [-1.0, 1.0]: cand.append(Vector3(sx * (half.x + 0.75), 0, lp.z)); 
	cand.append(Vector3(0, 0, box.end.z + 1.0)); cand.append(Vector3(0, 0, box.position.z - 1.0))
	for c in cand:
		var g := _ground(global_transform * (c + Vector3(0, 0.6, 0))); if fallback == Vector3.INF: fallback = g
		q.transform.origin = g + Vector3(0, 0.95, 0); if w.intersect_shape(q, 1).is_empty(): return g
	return Vector3(global_position.x, global_position.y + box.end.y + 0.2, global_position.z) if fallback == Vector3.INF else fallback

func _ground(p: Vector3) -> Vector3:
	if altitude() > 6.0: return p
	var h := get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3(0, 1.6, 0), p + Vector3(0, -8, 0), C.L_WORLD, [get_rid()])); return h.position if h else p

## How much of the outside a seat keeps out of the ears: 0 in the wind, 0.55 behind armour.
const CABIN := {"car_hatch": 0.35, "car_pickup": 0.35, "car_pickup_hmg": 0.35, "mrap": 0.45, "mrap_hmg": 0.45, "mrap_gmg": 0.45, "truck_transport": 0.32, "truck_open": 0.32, "truck_ammo": 0.32, "truck_fuel": 0.32, "truck_repair": 0.32, "truck_mlrs": 0.32,
	"heli_transport_west": 0.28, "heli_transport_east": 0.34, "heli_attack_west": 0.50, "heli_attack_east": 0.50, "jet_cas_west": 0.55, "jet_cas_east": 0.55, "jet_fighter": 0.55, "plane_light": 0.42}
func hush(i: int) -> float:
	var s: Dictionary = def.seats[i]; if not s.open: return 0.55
	if s.role == "gunner" and kind != "plane" and id != "heli_attack_west" and id != "heli_attack_east": return 0.0      # stands in the open
	if s.role == "cargo" and id in ["truck_transport", "truck_open", "car_pickup"] and String(s.node) != "seat_passenger": return 0.0
	return CABIN.get(id, 0.0)

## A blob at the wheel leans on the horn.
func honk(secs := 0.5) -> void: horn_until = maxf(horn_until, Game.time + secs)

func set_engine(on: bool) -> void:
	if on == engine_on or kind == "static": return
	if on and not can_run(): Sfx.at("starter", global_position, -2.0); return
	engine_on = on; unpark(); if on: Sfx.at("heli_start" if kind == "heli" else "starter", global_position, 0.0, 1.0, "", 300.0)
	else: Sfx.at("engine_stop", global_position, -4.0)

# ================================================================ main tick
func unpark() -> void:
	still_t = 0.0
	if parked and kind != "static": parked = false; freeze = false; sleeping = false
	set_physics_process(true)

func _physics_process(dt: float) -> void:
	_hit_cd = maxf(0.0, _hit_cd - dt)
	if burning >= 0.0:
		burning -= dt; if burning <= 0.0 and not wrecked: explode(culprit()); return
	if wrecked:
		if linear_velocity.length() < 0.15: still_t += dt; if still_t > 4.0 and not freeze: freeze_mode = FREEZE_MODE_STATIC; freeze = true; set_physics_process(false)
		if drive is DriveGround: _wreck_springs()
		return
	for t in turrets: t.tick(dt)
	if pilot_gun: pilot_gun.tick(dt)
	if kind == "static": if crew_count() == 0: _static_idle(dt)
	if kind == "static": return
	if not parked:
		if steered() or driver() == null and (drive is DriveGround or altitude() < 3.0): limp_t = 0.0
		else: _limp(dt)
		if sim_lod == 0 or drive is DriveAir: drive.tick(dt)
		var dv := (linear_velocity - _pv).length()
		if dv > 3.2 and dv < 300.0 and not freeze and sim_lod == 0 and (_hit_cd <= 0.0 or dv > _hit_dv + 3.0): crash(dv, global_position)
		_pv = linear_velocity
		if engine_on and fuel > 0.0:
			fuel = maxf(0.0, fuel - dt / (3600.0 * float(def.fuel_h)) * (0.25 + (absf(drive.throttle) if drive is DriveGround else 0.8)) * (1.0 + 30.0 * maxf(0.0, 0.35 - comp.fuel)))
			if Game.cheats.fuel and Game.player in occupants: fuel = 1.0
			if fuel <= 0.0: set_engine(false)
		_crush(dt)
		var idle := linear_velocity.length() < 0.08 and angular_velocity.length() < 0.05 and driver() == null and not engine_on
		still_t = still_t + dt if idle else 0.0
		if still_t > 2.0 and kind != "static": _park()
	rotor_cd = maxf(0.0, rotor_cd - dt)
	if global_position.y < -40.0 and altitude() < -20.0: explode(null)

var limp := Vector2.ZERO; var limp_t := 0.0

func _static_idle(_dt: float) -> void:
	if turrets.is_empty() or turrets[0].mounts.is_empty() or turrets[0].mount().reload_t <= 0.0: set_physics_process(false)

func _park() -> void:
	parked = true; freeze_mode = FREEZE_MODE_STATIC; freeze = true
	if burning < 0.0 and crew_count() == 0: set_physics_process(false)

func _wreck_springs() -> void:
	if not freeze: drive.tick(1.0 / 60.0)

func _process(dt: float) -> void:
	vis.tick(dt)

# ---------------------------------------------------------------- running things over
func _crush(dt: float) -> void:
	_crush_t -= dt; if _crush_t > 0.0 or Game.world == null or not drive is DriveGround: return
	_crush_t = 0.06; var sp: float = drive.speed; if absf(sp) < 1.2: return
	var w := Game.world; var dir := signf(sp); var nose := global_transform * Vector3(0, 0.8, -dir * (half.z + absf(sp) * 0.10) + box.get_center().z); var heavy := mass > 9000.0; var rid := get_rid()
	# trees: heavy vehicles walk through them, light ones only through saplings
	for t: Array in w.veg.trunks_near(nose, half.x + 0.8 + absf(sp) * 0.06):
		var l: Vector3 = global_transform.affine_inverse() * (t[0] as Vector3); if absf(l.x) > half.x + t[1] + 0.05: continue
		var need: float = pow(t[1] / 0.24, 2.0) * 14000.0
		if mass * absf(sp) * 0.5 > need: w.veg.knock_id(t[2], t[0], C.flat(-global_basis.z * dir)); linear_velocity *= clampf(1.0 - need / (mass * absf(sp)) * 0.5, 0.6, 1.0); _pv = linear_velocity; if t[1] > 0.15 and mass < 4000.0: damage(0.05, null, "crash")
	if mass > 3000.0: w.structs.crush(self, nose, half.x, dir * sp, heavy)
	for s in w.soldiers_near(nose, half.x + 1.0):
		if s.vehicle or s.dead: continue
		var l: Vector3 = global_transform.affine_inverse() * s.global_position; if absf(l.x) > half.x + 0.15 or l.z * dir < -half.z - 1.2 or l.y > 1.2 or l.y < -1.0: continue
		var v := absf(sp); s.hurt((v - 1.5) * 0.17 * (1.6 if heavy else 1.0), Soldier.Part.BODY, driver(), -global_basis.z * dir, "crash"); s.velocity = linear_velocity * 0.9 + Vector3(0, 2, 0); Sfx.at("bodyfall", s.global_position, 0.0)
		if s.dead: s.push_ragdoll(linear_velocity * 40.0 + Vector3(0, 90, 0))

## A skid or a wheel touches first and the rest of her a moment later: within one crash only the hardest blow counts, not the first.
var _hit_dv := 0.0
func crash(dv: float, _at: Vector3) -> void:
	var soft := 13.0 if kind in ["heli", "plane"] else 20.0; var k := clampf((dv - 3.0) / soft, 0.0, 1.5) - (clampf((_hit_dv - 3.0) / soft, 0.0, 1.5) if _hit_cd > 0.0 else 0.0)
	_hit_dv = dv; _hit_cd = 0.4; if def.threat in ["mbt", "ifv", "apc"]: k *= 0.35
	Sfx.at("crash", global_position, clampf(dv - 8.0, -8.0, 6.0), 1.0, "", 400.0); damage(k, culprit() if Game.time - _hit_time < 20.0 else null, "crash")
	if k > 0.08: for o in occupants: if o: o.hurt(k * randf_range(0.5, 1.1) * (0.5 if def.threat in ["mbt", "ifv", "apc"] else 1.0), randi() % 6, null, Vector3.DOWN, "crash")

func rotor_hit(p: Vector3) -> void:
	if rotor_cd > 0.0 or drive.spool < 0.35: return
	rotor_cd = 0.12; comp.rotor = maxf(0.0, comp.rotor - 0.22) if comp.rotor > 0.24 else 0.0; for i in 5: Fx.impact(p, Vector3.UP, "metal", 0.03)
	Sfx.at("crash", p, 2.0, 1.4, "", 400.0); angular_velocity += Vector3(randf_range(-1, 1), randf_range(-0.6, 0.6), randf_range(-1, 1)) * 0.8; apply_central_impulse(-global_basis.y * mass * 0.8); damage(0.07, null, "crash")

## The small rotor touched a tree, a wall or the ground.
func tail_hit(p: Vector3) -> void:
	if rotor_cd > 0.0 or drive.spool < 0.35: return
	rotor_cd = 0.12; comp.tail = maxf(0.0, comp.tail - 0.30); for i in 4: Fx.impact(p, Vector3.UP, "metal", 0.02)
	Sfx.at("crash", p, 0.0, 1.7, "", 300.0); damage(0.03, null, "crash")

# ================================================================ armour and damage
var _hit_time := -100.0

## Which plate was struck: [thickness mm, facet 0 front 1 side 2 rear 3 top 4 belly, on turret, obliquity cosine].
## Front, side and rear values already include the slope of the plate, so only the angle seen from above counts there.
func _facet(lp: Vector3, ln: Vector3, ld: Vector3) -> Array:
	var on_turret := false
	if not turrets.is_empty() and def.has("tarmor"): var tb: Vector3 = C.rel_xform(turrets[0].base, model).origin; on_turret = lp.y > tb.y + 0.03 and Vector2(lp.x - tb.x, lp.z - tb.z).length() < half.x * 1.35
	var arm: Array = def.tarmor if on_turret else def.armor; var n := ln; var d := ld
	if on_turret: var r := Basis(Vector3.UP, -turrets[0].yaw); n = r * n; d = r * d
	if n.y < -0.6 and d.y > 0.35 or d.y > 0.7: return [float(arm[3]) * 0.9, 4, on_turret, clampf(absf(d.dot(n)), 0.2, 1.0)]
	var f := 3
	if d.y > -0.55 or n.y < 0.5:                                      # struck more or less level: sort by the way the plate leans
		var h := Vector2(n.x, n.z)
		if h.length() < 0.10: h = Vector2(-d.x, -d.z)                   # flat roof grazed by a level shot
		h = h.normalized(); f = 0 if h.y < -0.55 else (2 if h.y > 0.62 else 1)
		var ax := [Vector3(0, 0, -1), Vector3(signf(h.x), 0, 0), Vector3(0, 0, 1)][f] as Vector3; return [float(arm[f]), f, on_turret, clampf(absf(Vector3(d.x, 0, d.z).normalized().dot(ax)), 0.17, 1.0)]
	return [float(arm[3]), 3, on_turret, clampf(absf(d.dot(n)), 0.2, 1.0)]

## Bullet or shell strike. 0 = stopped, 1 = carries on (shot updated), 2 = bounced.
## Sandbox switch: the player sits in here and must not be hurt.
func spared() -> bool: return (Game.cheats.god or Game.away) and Game.player != null and Game.player in occupants

func take_shot(s: Ballistics.Shot, h: Dictionary) -> int:
	if spared(): Fx.impact(h.position, h.normal, "metal", s.mass); Sfx.impact(h.position, "metal", s.mass); return 0
	var pt: Vector3 = h.position; var dir := s.vel.normalized(); var n: Vector3 = h.normal; if n.dot(dir) > 0.0: n = -n
	var inv := global_transform.affine_inverse(); var lp := inv * pt; var ln := inv.basis * n; var fc := _facet(lp, ln, inv.basis * dir); var arm: float = fc[0]; var cosi: float = fc[3]; var eff := arm / cosi; var tough := toughness(); last_hit_by = s.by if s.by else last_hit_by; _hit_time = Game.time
	if not wrecked and brain and s.by and C.hostile(s.side, side_now()): brain.on_hit(s)
	if wrecked:
		if s.ammo.has("he") or s.ammo.has("heat"): Ballistics.detonate(s, pt, n, self)
		else: Fx.impact(pt, n, "metal", s.mass); Sfx.impact(pt, "metal", s.mass)
		return 0
	var heat: float = float(s.ammo.get("heat", 0.0)) if s.dist > float(s.ammo.get("arm", 0.0)) else 0.0
	if heat > 0.0:
		if def.threat == "mbt" and not s.ammo.get("tandem", false) and fc[1] <= 1 and randf() < 0.35: eff *= 1.6                 # reactive bricks
		eff = arm / clampf(cosi, 0.35, 1.0) * (eff / (arm / cosi)); var pen := heat * randf_range(0.92, 1.08); var over := pen - eff; _log("heat", s, {"pen": pen, "armor": eff, "facet": fc[1]})
		_hit_guns(lp, inv.basis * dir, heat)
		if over > 0.0:
			var d: float = tough[1] * sqrt(over / 300.0) * randf_range(0.85, 1.15) * clampf(heat / 300.0, 0.25, 1.6)
			if kind == "heli" and lp.z > box.get_center().z + half.z * 0.30:                 # through the tail boom: she stays in one piece, but the little rotor stops
				d *= 0.45; if randf() < clampf(heat / 400.0, 0.1, 0.75): comp.tail = 0.0
			_inside(lp, inv.basis * dir, s, clampf(over / 150.0, 0.3, 1.3)); damage(d, s.by, "heat")
		else: _outside(lp, 0.4)
		Ballistics.detonate(s, pt, n, self); return 0
	if s.ammo.has("smoke"): Ballistics.detonate(s, pt, n, self); return 0
	var p := Ballistics.pen_now(s) * randf_range(0.93, 1.07); var e := Ballistics.energy(s) / 1000.0; var part := _outside_part(lp)
	if part != "" and p > 4.0: _hit_part(part, e, s)
	_hit_guns(lp, inv.basis * dir, e)
	if p <= eff:
		if s.ammo.has("he"): Ballistics.detonate(s, pt, n, self); return 0
		_log("bounce", s, {"pen": p, "armor": eff, "facet": fc[1]}); Fx.impact(pt, n, "metal", s.mass); Sfx.impact(pt, "armor", s.mass); if s.by and s.by.is_human and Game.controller: Game.controller.on_vehicle_hit(self, false)
		if e > 8.0 and eff < 25.0: _outside(lp, 0.05)
		if cosi < 0.55 and s.bounces < 2: s.bounces += 1; s.vel = (s.vel.bounce(n)).rotated(Vector3.UP, C.gauss() * 0.12) * randf_range(0.3, 0.6); s.pos = pt + n * 0.05; Sfx.ricochet(pt); return 2
		return 0
	var rest := pow(clampf((p - eff) / p, 0.0, 1.0), 1.0 / 0.75); _log("pen", s, {"pen": p, "armor": eff, "facet": fc[1], "rest": rest}); Fx.impact(pt, n, "metal", s.mass); Sfx.impact(pt, "metal", s.mass); damage(e * maxf(rest, 0.15) / float(tough[0]) * randf_range(0.8, 1.2) * (0.5 if def.threat == "air" and not s.ammo.has("he") else 1.0), s.by, "bullet"); _components(lp, inv.basis * dir, e * rest)      # bullets only make clean holes in the thin skin of an aircraft
	if s.by and s.by.is_human and Game.controller: Game.controller.on_vehicle_hit(self, true)
	if s.ammo.has("he"): _inside(lp, inv.basis * dir, s, 0.8); Ballistics.detonate(s, pt, n, self); return 0
	if arm <= 2.6 or def.threat in ["soft", "light", "air", "static", "at"]:           # thin skin: goes through and may hit whoever sits there
		s.vel *= sqrt(maxf(rest, 0.02)) * 0.92; s.pos = pt + dir * 0.03; s.ignore = s.ignore.duplicate(); s.ignore.append(get_rid()); s.near_t = 0.0; return 1 if s.vel.length() > 60.0 else 0
	_inside(lp, inv.basis * dir, s, clampf(rest * (0.5 + s.ammo.cal / 30.0), 0.1, 1.3)); return 0

func _log(kind_: String, s: Ballistics.Shot, d: Dictionary) -> void:
	if debug_log.is_valid(): debug_log.call(kind_, s, d)

func _line_dist(p: Vector3, o: Vector3, dir: Vector3) -> float:
	var t := maxf(0.0, (p - o).dot(dir)); return (p - o - dir * t).length()

## What it takes to finish it: [kJ, share of a shaped charge, kg of explosive]. Big aircraft take more than small ones.
func toughness() -> Array:
	var t: Array = TOUGH.get(def.threat, TOUGH.soft); if def.threat != "air": return t
	var k := clampf(pow(float(def.mass) / 7500.0, 0.40), 0.5, 1.3); return [t[0] * k, t[1] / k, t[2] * k]

## Spall and jet inside a closed vehicle: crew and components near the path suffer.
func _inside(lp: Vector3, dir: Vector3, s: Ballistics.Shot, k: float) -> void:
	for i in occupants.size():
		var o := occupants[i]; if o == null: continue
		var q := C.rel_xform(seat_nodes[i], model).origin + Vector3(0, 0.45, 0); var d := _line_dist(q, lp, dir); if randf() < clampf((1.0 - d / 2.6) * k * 1.1, 0.0, 0.95): o.hurt(randf_range(0.35, 1.7) * k, [1, 1, 0, 2, 3, 4][randi() % 6], s.by, global_basis * dir, "blast")
	_components(lp, dir, 120.0 * k)

func _components(lp: Vector3, dir: Vector3, e: float) -> void:
	var b := sqrt(maxf(e, 0.0)); var o := lp - dir * 0.8              # some parts sit just outside the hull that stops the shot
	var fly: bool = drive is DriveAir and def.threat == "air"; var big := clampf(half.z * 0.17, 0.6, 1.25) if fly else 0.0      # aircraft are full of engine, tanks, pipes and cables: something vital is always near
	for c: String in ["engine", "fuel", "ammo"]:
		var d := _line_dist(points[c], o, dir); var r := maxf(big, 0.55 if c != "engine" else 0.75)
		if d < r: comp[c] = maxf(0.0, comp[c] - clampf(b / (42.0 if c == "ammo" else (15.0 if fly else 22.0)), 0.03, 1.0) * (1.3 - d / r) * (0.8 if def.threat != "mbt" else 0.45) * (randf_range(0.4, 1.6) if fly else 1.0))
	if drive is DriveAir:
		var d := _line_dist(points.tail, o, dir)
		if kind == "plane" and absf(lp.x) > half.x * 0.28 and randf() < 0.6: comp.rotor = maxf(0.0, comp.rotor - b / 28.0)                # holes in the wing
		if kind == "heli" and _line_dist(rotor_hub, o, dir) < 0.7: comp.rotor = maxf(0.0, comp.rotor - b / 35.0)
		if d < 1.1: comp.tail = maxf(0.0, comp.tail - b / 14.0 * (1.2 - d / 1.1))
		elif lp.z > box.get_center().z + half.z * 0.25 and randf() < 0.45: comp.tail = maxf(0.0, comp.tail - b / 20.0)      # shaft and cables in the boom
		if lp.z < box.position.z + box.size.z * 0.25 and randf() < 0.35: comp.inst = maxf(0.0, comp.inst - b / 18.0)
	for t in turrets: if randf() < 0.06 * b / 10.0: t.health = maxf(0.0, t.health - 0.5)
	if comp.ammo <= 0.0 and burning < 0.0 and def.cook not in ["", "veh_small"] and randf() < 0.6: explode(culprit())
	if comp.fuel <= 0.0 and burning < 0.0 and randf() < 0.5: ignite()

## Barrels stick out of the armour: whatever strikes one hard enough bends it.
func _hit_guns(lp: Vector3, dir: Vector3, e: float) -> void:
	if e < 2.5 or kind == "static": return
	for t in turrets:
		if t.gun == null or t.muzzle == null or t.muzzle == t.gun or not is_instance_valid(t.gun): continue
		var c := Geometry3D.get_closest_points_between_segments(lp - dir * 0.6, lp + dir * 2.5, C.rel_xform(t.gun, model).origin, C.rel_xform(t.muzzle, model).origin); var d := c[0].distance_to(c[1])
		if d < 0.28: t.gun_health = maxf(0.0, t.gun_health - sqrt(e) / 30.0 * (1.3 - d / 0.28)); if t.gun_health <= 0.05: Sfx.at("hit_metal", global_transform * c[1], 0.0, 0.5)

func _outside_part(lp: Vector3) -> String:
	if not drive is DriveGround: return ""
	if drive.tracked: return ("track_l" if lp.x < 0.0 else "track_r") if absf(lp.x) > half.x * 0.62 and lp.y < 0.75 else ""
	for i in drive.wheels.size(): var w: DriveGround.Wheel = drive.wheels[i]; if Vector2(lp.z - w.rest.z, lp.y - w.rest.y).length() < w.r + 0.08 and absf(lp.x - w.rest.x) < 0.5: return "w%d" % i
	return ""

func _hit_part(part: String, e: float, s: Ballistics.Shot) -> void:
	if not part.begins_with("w"):
		if e > 60.0: _break_track(part, e / 420.0)
		return
	var w: DriveGround.Wheel = drive.wheels[int(part.substr(1))]; var was := w.hp; w.hp = maxf(0.0, w.hp - (0.36 if def.threat == "soft" else 0.22) * clampf(e / 2.0, 0.5, 5.0))
	if was > 0.0 and w.hp <= 0.0: Sfx.at("hit_metal", s.pos, 0.0, 0.6)

func _break_track(part: String, v: float) -> void:
	var was: float = comp[part]; comp[part] = maxf(0.0, was - v); if was > 0.0 and comp[part] <= 0.0: Sfx.at("crash", global_position, 0.0); vis.track_broken(part)

func _outside(lp: Vector3, k: float) -> void:
	var p := _outside_part(lp)
	if p.begins_with("w"): drive.wheels[int(p.substr(1))].hp = maxf(0.0, drive.wheels[int(p.substr(1))].hp - k)
	elif p != "" and randf() < k: _break_track(p, k * 1.6)

func take_blast(p: Vector3, x: Dictionary, by: Soldier, o: Dictionary) -> void:
	if wrecked or o.get("self") == self or spared(): return
	var kg: float = x.kg; var direct: bool = o.get("struck") == self; var d := 0.0 if direct else hull_dist(p); var z := d / pow(kg, 0.3333); var res: float = toughness()[2]; var at := 1.0 / (1.0 + pow(z / 0.8, 2.0 + 0.3 * clampf((z - 2.0) / 3.0, 0.0, 1.0))); var dm := kg / res * at * (1.0 if direct or d < 0.3 else 0.8)
	var belly: bool = x.has("belly") and d < 1.6
	if belly: dm += clampf((float(x.belly) - float(def.armor[3]) * 2.0) / 260.0, 0.0, 0.8) * (0.45 if def.threat == "mbt" else 1.4); _break_track("track_l" if (global_transform.affine_inverse() * p).x < 0.0 else "track_r", 2.0)
	if by: last_hit_by = by; _hit_time = Game.time
	# fragments: tyres, optics, thin skins
	var fr := float(x.frag) * 0.35 / (4.0 * PI * maxf(d + 0.6, 0.8) * (d + 0.8)); var thru := clampf(1.0 - float(def.armor[1]) / maxf(float(x.fpen) * 1.6, 0.01), 0.0, 1.0) * exp(-d / 40.0)
	if thru > 0.0:                                                   # a shell of 155 mm throws heavy ones: they riddle cars and trucks ten metres away
		var fd := clampf(fr * thru * 0.55 * pow(float(x.fpen), 2.0) / float(toughness()[0]), 0.0, 0.9); dm += fd * (0.35 if def.threat == "air" and kg < 2.5 else 1.0)
		comp.engine = maxf(0.0, comp.engine - fd * randf_range(0.0, 0.9)); comp.fuel = maxf(0.0, comp.fuel - fd * randf_range(0.0, 0.8))
		for o2 in occupants: if o2 and not def.seats[o2.seat_idx].open: var n := minf(fr * thru * 0.6, 5.0); while randf() < n: n -= 1.0; o2.hurt(randf_range(0.10, 0.30), [1, 1, 0, 2, 3][randi() % 5], by, Vector3.UP, "frag")
	if drive is DriveGround and not drive.tracked:
		for w: DriveGround.Wheel in drive.wheels:
			var wd := (global_transform * w.rest).distance_to(p); if wd > 26.0: continue
			var pf := 1.0 - exp(-float(x.frag) * 0.15 / (4.0 * PI * (wd + 0.6) * (wd + 0.8)) * clampf(float(x.fpen) / 3.0, 0.3, 1.0)) + (kg / (wd * wd + 0.5) if wd < 9.0 else 0.0)
			if randf() < clampf(pf, 0.0, 0.9) * (1.0 if def.threat == "soft" else 0.5): w.hp = maxf(0.0, w.hp - randf_range(0.5, 1.6))
	elif drive is DriveGround and d < 1.2 and kg > 1.0:
		var l := global_transform.affine_inverse() * p; if l.y < 1.0 and randf() < clampf(kg / 7.0, 0.1, 0.8): _break_track("track_l" if l.x < 0.0 else "track_r", 1.0)
	if drive is DriveAir and d < 14.0:                                # the closer the burst to a part, the more it takes
		var pm := dm * float(x.get("parts", 1.0))
		var l := global_transform.affine_inverse() * p; var near := func(q: Vector3) -> float: return clampf(2.2 / (1.0 + l.distance_to(q) * 0.45), 0.3, 1.6)
		comp.rotor = maxf(0.0, comp.rotor - pm * randf_range(0.05, 0.32) * near.call(rotor_hub if kind == "heli" else Vector3(clampf(l.x, -half.x, half.x), 1.0, 0.0))); comp.tail = maxf(0.0, comp.tail - pm * randf_range(0.1, 0.6) * near.call(points.tail)); comp.engine = maxf(0.0, comp.engine - pm * randf_range(0.0, 0.6) * near.call(points.engine)); comp.inst = maxf(0.0, comp.inst - pm * randf_range(0.0, 0.5))
	if kg > 0.4 and d < 2.5:
		for t in turrets:
			if randf() > clampf(kg / (2.0 + float(def.armor[0]) * 0.08) * at, 0.0, 0.8): continue
			if randf() < 0.5: t.health = maxf(0.0, t.health - randf_range(0.3, 1.0))
			else: t.gun_health = maxf(0.0, t.gun_health - randf_range(0.3, 1.0))
	var imp := (global_transform * center_of_mass - p); imp.y = maxf(imp.y, 0.3); if kind != "static": unpark(); apply_impulse(imp.normalized() * minf(kg * 900.0 * at, mass * 5.0), (p - global_position).limit_length(half.z) * 0.5); var push := minf(kg * 900.0 * at / mass, 5.0); if push > 1.0: _pv = linear_velocity + imp.normalized() * push; _hit_cd = 0.3; _hit_dv = push + 2.0
	if dm > 0.015: damage(dm, by, "blast")
	if dm > 0.12: for o2 in occupants: if o2 and not def.seats[o2.seat_idx].open and randf() < dm: o2.hurt(dm * randf_range(0.3, 1.1), 1, by, Vector3.UP, "blast")

func damage(a: float, by: Soldier, _how := "") -> void:
	if wrecked or a <= 0.0 or disabled_by_player or spared(): return
	var was := hull; hull -= a; if by: last_hit_by = by; _hit_time = Game.time
	comp.engine = maxf(0.0, comp.engine - maxf(0.0, a - 0.2) * randf_range(0.2, 0.8))
	if hull <= 0.0:
		var gone: bool = hull < -0.30 or kind == "static" or def.threat == "soft" and randf() < 0.35; hull = 0.0
		if gone: explode(by)
		else: ignite()
	elif hull < 0.22 and was >= 0.22 and burning < 0.0 and randf() < 0.35: ignite()
	if comp.engine <= 0.0 and engine_on: set_engine(false)

func ignite() -> void:
	if burning >= 0.0 or wrecked: return
	if kind == "static": explode(culprit()); return
	burning = randf_range(7.0, 16.0); vis.fire(true); set_physics_process(true)                        # the crew mind (AICrew) sees the fire and bails out

## Whoever hit it last, unless he has left the world since.
func culprit() -> Soldier:
	if not is_instance_valid(last_hit_by): last_hit_by = null
	return last_hit_by

func explode(by: Soldier) -> void:
	if wrecked: return
	wrecked = true; burning = -1.0; hull = 0.0; engine_on = false; unpark(); var p := global_transform * Vector3(0, box.get_center().y, 0)
	for i in occupants.size():
		var o := occupants[i]; if o == null: continue
		var open: bool = def.seats[i].open; occupants[i] = null; var throw := linear_velocity + Vector3(randf_range(-4, 4), randf_range(3, 7), randf_range(-4, 4))
		if not o.dead: o.hurt(3.0 if not open or kind != "static" else 1.2, 1, by if by else culprit(), Vector3.UP, "blast")
		o.leave_vehicle(true, o.global_position + Vector3(0, 0.3, 0) if open else _ground(global_position) + Vector3(randf_range(-1, 1), box.end.y + 0.1, randf_range(-1, 1)))
		if o.dead: if open: o.push_ragdoll(throw * 60.0) 
		if o.dead and not open and o.ragdoll_body: o.rig.visible = randf() < 0.4
	if def.cook != "": Ballistics.explode(p, def.cook, by if by else culprit(), {"self": self}); apply_impulse(Vector3(0, mass * randf_range(1.2, 2.6), 0) if mass < 20000.0 else Vector3(0, mass * 0.3, 0), Vector3(randf_range(-0.6, 0.6), 0, randf_range(-1, 1)))
	else: Fx.impact(p, Vector3.UP, "metal", 0.3); Sfx.at("crash", p, 0.0)
	if comp.ammo <= 0.4 or def.threat in ["mbt", "ifv", "apc"] and randf() < 0.45: vis.toss_turret()
	vis.wreck(); _release(); cargo.stuff.clear(); destroyed.emit(by if by else culprit()); if Game.world: Game.world.on_vehicle_lost(self, by if by else culprit())

# ---------------------------------------------------------------- services
func repair(all := true) -> void:
	hull = 1.0 if all else maxf(hull, 0.55); for k: String in comp: comp[k] = 1.0 if all else maxf(comp[k], 0.6)
	if drive is DriveGround: for w: DriveGround.Wheel in drive.wheels: w.hp = 1.0
	for t in turrets: t.health = 1.0; t.gun_health = 1.0
	burning = -1.0; vis.fire(false); vis.fix_tracks(); unpark()

func rearm() -> void:
	for t in turrets: for m in t.mounts: m.refill()
	if pilot_gun: for m in pilot_gun.mounts: m.refill()
	for s in stores: s.visible = true
	flares = 60 if def.threat == "air" and side != C.Side.CIV else 0; smokes = 2 if def.threat in ["mbt", "ifv", "apc"] else 0

func needs_repair() -> bool:
	if hull < 0.98: return true
	for k: String in comp: if comp[k] < 0.95: return true
	return drive is DriveGround and drive.wheel_hp() < 0.97

## Would the engine start?
func can_run() -> bool: return not wrecked and comp.engine > 0.05 and fuel > 0.0

func can_move() -> bool:
	if kind == "static" or not can_run(): return false
	if drive is DriveGround: return drive.broken_tracks() == 0 and drive.wheel_hp() > 0.3
	return comp.rotor > 0.25 and comp.tail > 0.05

func can_fight() -> bool:
	if wrecked: return false
	for t in turrets: if t.health > 0.05 and t.gun_health > 0.05: for m in t.mounts: if m.total() > 0: return true
	return pilot_gun != null

func status_line() -> String:
	var o := []; if hull < 0.98: o.append("hull %d%%" % int(hull * 100))
	for k: String in comp: if comp[k] < 0.5: o.append(String({"track_l": "left track", "track_r": "right track", "rotor": "main rotor" if kind == "heli" else "wings", "tail": "tail rotor" if kind == "heli" else "tail", "inst": "instruments", "fuel": "fuel tank"}.get(k, k)) + (" destroyed" if comp[k] <= 0.05 else " damaged"))
	for t in turrets:
		if t.gun_health <= 0.05: o.append("%s knocked out" % (t.mount().def.get("name", "gun") if t.mount() else "gun"))
		elif t.health <= 0.05: o.append("turret jammed")
	return ", ".join(o) if o else "in good shape"

# ================================================================ defences, stores, guidance
func drop_flares() -> void:
	if flares <= 0 or Game.time - flare_t < 0.6: return
	flares -= 4; flare_t = Game.time; Sfx.at("flares", global_position, 2.0, 1.0, "", 500.0)
	for i in 4: Fx.flare(global_transform * Vector3((i % 2 - 0.5) * 2.0, 0.4, 1.0), linear_velocity * 0.7 + global_basis * Vector3((i % 2 - 0.5) * 16.0, -3.0 - i, 4.0))

func flare_spoof(s: Object) -> bool:
	if Game.time - flare_t > 2.2: return false
	var key := "%d:%d" % [s.get_instance_id(), int(flare_t * 10.0)]; if _spoof.has(key): return false
	_spoof[key] = true; return randf() < 0.5

func pop_smoke() -> void:
	if smokes <= 0 or Game.time - smoke_t < 3.0 or Game.world == null: return
	smokes -= 1; smoke_t = Game.time; var yaw := C.yaw_of(turrets[0].sight_dir() if not turrets.is_empty() else -global_basis.z); Sfx.at("ugl_40_close", global_position, 0.0)
	for i in 4: var d := C.dir_from(yaw + (i - 1.5) * 0.42, 0.0) * 24.0; Game.world.add_smoke(Game.world.ground(global_position + d), 9.0, 34.0)

func store_for(m: Mount) -> int:
	var pre := "bomb_" if m.def.get("bomb", false) else "missile_"
	for i in stores.size(): if stores[i].visible and String(stores[i].name).begins_with(pre): return i
	return -1

func pylon_point(m: Mount) -> Vector3:
	var i := store_for(m); if i >= 0: return stores[i].global_position - global_basis.y * 0.15 - global_basis.z * 0.3
	return global_transform * Vector3((half.x * 0.9 + 0.6) * (1 if m.barrel % 2 == 0 else -1), box.get_center().y * 0.9, -1.0)

func hide_store(m: Mount) -> void:
	var i := store_for(m); if i >= 0 and m.id != "v_mlrs": stores[i].visible = false

## Where a wire-guided missile should steer: a point on the gunner's line of sight just ahead of it.
func guide_point(s: Ballistics.Shot) -> Vector3:
	for t in turrets:
		if not t.manned or t.gunner() != s.by: continue
		var o := t.sight_pos(); var d := t.sight_dir(); var along := (s.pos - o).dot(d); return o + d * (along + clampf(s.vel.length() * 0.55, 25.0, 120.0))
	return Vector3.INF

func gun_recoil(dir: Vector3, a: Dictionary) -> void:
	if kind == "static": Fx.puff(global_position, Vector3(0, 0.6, 0), 0.5, 3.0, 1.6, Color(0.55, 0.48, 0.36, 0.35), 2.0); return
	unpark(); apply_impulse(-dir * minf(a.m * 0.001 * a.v * 1.7, mass * 0.6), Vector3(0, half.y * 1.2, 0))

# ================================================================ hands for the rig (rig space)
func hand_xform(r: SoldierRig, i: int) -> Transform3D:
	var inv := r.global_transform.affine_inverse(); var sx := -1.0 if i == 0 else 1.0
	if vis.steer_node and def.seats[r.s.seat_idx].role == "driver": var w := vis.steer_node.global_transform; var rad := 0.17 if vis.steer_r <= 0.0 else vis.steer_r; return inv * w * Transform3D(Basis(Vector3.RIGHT, -0.5), Vector3(sx * rad * 0.94, rad * 0.34, 0.02))
	if kind in ["heli", "plane"]:
		var st: Vector2 = drive.stick; return Transform3D(Basis(Vector3.RIGHT, -0.3), Vector3(0.02 + st.x * 0.05, 0.34, -0.44 - st.y * 0.05)) if i == 1 else Transform3D(Basis(Vector3.RIGHT, -0.4), Vector3(-0.30, 0.22 + drive.lift * 0.05, -0.16))
	return Transform3D(Basis(Vector3.RIGHT, -0.3), Vector3(0.16 * sx, 0.34, -0.44))

func gun_hand_xform(r: SoldierRig, i: int, seat: int) -> Transform3D:
	var t := turret_of(seat); var inv := r.global_transform.affine_inverse()
	if t and t.hand[i]: return inv * (t.hand[i] as Node3D).global_transform
	return Transform3D(Basis(Vector3.RIGHT, -0.3), Vector3((-1.0 if i == 0 else 1.0) * 0.13, 0.42, -0.42))
