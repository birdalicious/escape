class_name Interact
## What can be done to what. One list feeds both the quick tap and the hold-Ctrl wheel:
## things in the world always go in the upper half of the wheel, things you do to yourself always in the lower half.

static func act(id: String, label: String, icon: String, cb := Callable(), ok := true, why := "", sub := []) -> Dictionary:
	return {"id": id, "label": label, "icon": icon, "cb": cb, "ok": ok, "why": why, "sub": sub}

# ================================================================ choosing the target
static func find(s: Soldier, eye: Vector3, dir: Vector3) -> Object:
	var w := Game.world; if w == null: return null
	var best: Object = null; var bs := 1e9; var h := w.ray(eye, eye + dir * 4.2, C.L_WORLD | C.L_VEHICLE | C.L_ITEM | C.L_FENCE | C.L_LEAF, [s.get_rid()]); var hit: Object = h.collider if h else null; var wall := eye.distance_to(h.position) if h else 99.0
	for v: Vehicle in w.vehicles_near(eye, 9.0):
		if v == s.vehicle: continue
		var hd := v.hull_dist(s.global_position + Vector3(0, 0.9, 0)); if hd > 2.6: continue
		var a := 0.0 if hit == v else _angle(eye, dir, v.global_transform * v.box.get_center().lerp(v.global_transform.affine_inverse() * eye, 0.45).clamp(v.box.position, v.box.end)); if a > 1.0: continue
		var sc := a * 1.1 + hd * 0.10 - (0.45 if hit == v else 0.0) + (0.6 if v.wrecked else 0.0); if sc < bs: bs = sc; best = v
	for o in w.soldiers_near(eye, 4.6):
		if o == s or o.vehicle: continue
		var p := body_pos(o); var d := eye.distance_to(p); if d > 3.4: continue
		var a := _angle(eye, dir, p); if a > 0.62 or (wall < d - 0.7 and not hit is Vehicle): continue
		var sc := a * 1.4 + d * 0.10 + (0.0 if not o.dead else 0.12) - (0.25 if o.unconscious and not C.hostile(o.side, s.side) else 0.0); if sc < bs: bs = sc; best = o
	for c: Node3D in w.crates + (Charge.all as Array):
		if not is_instance_valid(c): continue
		var cd := c.global_position.distance_to(eye); if cd > 3.6 or wall < cd - 0.9 and hit != c: continue
		var a := _angle(eye, dir, c.global_position + Vector3(0, 0.15, 0)); if a > 0.6: continue
		var sc := a * 1.4 + eye.distance_to(c.global_position) * 0.08 + 0.05; if sc < bs: bs = sc; best = c
	for n: Node in s.get_tree().get_nodes_in_group("usable"):
		var c := n as Node3D; if c == null: continue
		var cd := c.global_position.distance_to(eye); if cd > 3.2 or wall < cd - 0.9: continue
		var a := _angle(eye, dir, c.global_position); if a < 0.6 and a * 1.2 < bs: bs = a * 1.2; best = c
	var d := w.structs.door_near(eye, dir)
	if d and eye.distance_to(d.middle()) < 2.7: var a := _angle(eye, dir, d.middle()); var sc := a * 0.9 + (0.05 if hit != d else -0.35); if a < 0.9 and sc < bs: bs = sc; best = d
	if best == null and h and PhysicsServer3D.body_get_collision_layer(h.rid) & C.L_FENCE and s.inv.has("item_wirecutter"): return FenceSpot.new(h)
	return best

class FenceSpot:
	var at: Vector3; var n: Vector3
	func _init(h: Dictionary) -> void: at = h.position; n = h.normal

static func _angle(eye: Vector3, dir: Vector3, p: Vector3) -> float:
	var v := p - eye; return dir.angle_to(v) if v.length() > 0.05 else 0.0

static func body_pos(o: Soldier) -> Vector3:
	return o.ragdoll_body.global_position if o.ragdoll_body else (o.global_position + Vector3(0, 0.25, 0) if o.unconscious or o.dead else o.center())

static func name_of(o: Object, s: Soldier) -> String:
	if o is Vehicle: return o.def.name + (" (wreck)" if o.wrecked else "")
	if o is Soldier: return o.display_name + (" — dead" if o.dead else (" — out cold" if o.unconscious else (" — surrendered" if o.surrendered else "")))
	if o is Crate: return o.cargo.title
	if o is Door: return "Locked door" if o.locked else "Door"
	if o is FenceSpot: return "Fence"
	if o and o.has_method("wheel_name"): return o.wheel_name()
	return ""

static func pos_of(o: Object) -> Vector3:
	if o is Soldier: return body_pos(o) + Vector3(0, 0.25, 0)
	if o is Vehicle: return o.global_transform * (o.box.get_center() + Vector3(0, 0.2, 0))
	if o is Door: return o.middle()
	if o is FenceSpot: return o.at
	return (o as Node3D).global_position + Vector3(0, 0.35, 0)

# ================================================================ actions on things
static func actions(s: Soldier, o: Object) -> Array:
	if s.vehicle: return riding(s, s.vehicle as Vehicle)
	if o is Vehicle: return on_vehicle(s, o)
	if o is Soldier: return on_soldier(s, o)
	if o is Crate: return [act("loot", "Open" if o.kind != "pile" else "Pick up", "loot", func() -> void: loot(o)), act("ammo", "Grab ammo for my guns", "ammo", func() -> void: grab_ammo(s, o.cargo), _has_ammo(s, o.cargo), "nothing that fits")]
	if o is Door: return on_door(s, o)
	if o is FenceSpot: return [act("cut", "Cut through", "cutter", func() -> void: s.start_task("Snipping the fence", 5.0, func() -> void: cut_fence(o), {"still": true, "sound": "fence_cut"}))]
	if o and o.has_method("wheel_actions"): return o.wheel_actions(s)
	return []

static func seat_icon(v: Vehicle, i: int) -> String:
	match v.def.seats[i].role:
		"driver": return "stick" if v.kind in ["heli", "plane"] else "wheel"
		"gunner": return "hmg" if v.def.threat not in ["arty"] else "mortar"
		"commander": return "eye"
	return "seat"

static func get_in(s: Soldier, v: Vehicle, i: int) -> void:
	s.start_task("Getting in", 0.30, func() -> void: if v.why_not(s, i) == "" and s.vehicle != v: v.board(s, i), {"on": v, "check": func() -> bool: return v.hull_dist(s.global_position + Vector3(0, 0.9, 0)) < 4.0})

static func on_vehicle(s: Soldier, v: Vehicle) -> Array:
	var a := []; var why := v.why_not(s); var hurt_ := false
	if v.wrecked: return a
	var stat := v.kind == "static"; var b := v.best_seat(s, s.eye_pos())
	if stat: a.append(act("board", "Man the " + v.def.name, seat_icon(v, 0), func() -> void: get_in(s, v, 0), why == "" and v.seat_free(0), why if why != "" else "taken"))
	else:
		a.append(act("board", ("Get in: " + v.seat_label(b).to_lower()) if b >= 0 else "Get in", seat_icon(v, b) if b >= 0 else "enter", func() -> void: get_in(s, v, b), why == "" and b >= 0, why if why != "" else "full"))
		var sub := []
		for r: String in ["driver", "gunner", "commander", "copilot"]:
			for i in v.def.seats.size(): if v.def.seats[i].role == r: var k: int = i; sub.append(act("seat%d" % i, v.seat_label(i), seat_icon(v, i), func() -> void: get_in(s, v, k), why == "" and v.seat_free(i), why if why != "" else "taken"))
		var free := []; for i in v.def.seats.size(): if v.def.seats[i].role == "cargo" and v.seat_free(i): free.append(i)
		free.sort_custom(func(x: int, y: int) -> bool: return v.seat_nodes[x].global_position.distance_squared_to(s.eye_pos()) < v.seat_nodes[y].global_position.distance_squared_to(s.eye_pos()))
		if not free.is_empty(): sub.append(act("seat_c", "Passenger (%d free)" % free.size(), "seat", func() -> void: get_in(s, v, free[0]), why == "", why))
		if sub.size() > 1: a.append(act("seats", "Choose a seat", "seats", Callable(), why == "", why, sub))
	var down: Array[Soldier] = []; for o in v.occupants: if o and (o.dead or o.unconscious): down.append(o)
	if not down.is_empty(): a.append(act("pull", "Pull out " + down[0].display_name, "drag", func() -> void: s.start_task("Pulling them out", 1.6, func() -> void: if is_instance_valid(down[0]) and down[0].vehicle == v: down[0].leave_vehicle(true, s.global_position + Basis(Vector3.UP, s.look_yaw) * Vector3(0.8, 0.1, 0.3)), {"on": v})))
	if not stat: a.append(act("cargo", "Open the boot", "cargo", func() -> void: loot(v), why != "occupied by the enemy", why))
	if v.needs_repair(): var kit := s.inv.has("item_toolkit") or service(v.global_position, "repair", v) != null; a.append(act("repair", "Repair", "wrench", func() -> void: s.start_task("Repairing " + v.def.name, 14.0 if s.role == "engineer" else 22.0, func() -> void: v.repair(s.inv.has("item_toolkit")), _at(s, v)), kit, "needs a toolkit"))
	for k: Array in [["ammo", "Rearm", "ammo"], ["fuel", "Refuel", "fuel"]]:
		if service(v.global_position, k[0], v) and (k[0] == "fuel" and v.fuel < 0.97 or k[0] == "ammo" and low_ammo(v)): a.append(act(k[0], k[1], k[2], func() -> void: s.start_task(k[1] + "ing", 8.0, func() -> void: serve(v, k[0]), _at(s, v))))
	if v.global_basis.y.y < 0.45 and v.linear_velocity.length() < 1.0 and not stat: a.append(act("flip", "Push it upright", "swap", func() -> void: s.start_task("Heave!", 4.0, func() -> void: flip(v), _at(s, v))))
	var g: AIGroup = s.group if s.group is AIGroup else null
	if g and g.leader == s and g.members.size() > 1 and not stat: a.append(act("sq_board", "Squad: get in", "follow", func() -> void: g.order_board(v), why == "", why))
	return a

## In the seat: everything about the ride.
static func riding(s: Soldier, v: Vehicle) -> Array:
	var a := []; var air := v.altitude() > 6.0 and v.kind in ["heli", "plane"]; var sp := v.linear_velocity.length()
	a.append(act("out", "Bail out!" if air else ("Jump out" if sp > 5.0 else ("Let go" if v.kind == "static" else "Get out")), "parachute" if air else "exit", func() -> void: get_out(s)))
	var sub := []
	for i in v.def.seats.size():                                       # somebody is out of action: push him aside
		var o := v.occupants[i]; if o == null or o == s or not (o.dead or o.unconscious) or v.def.seats[i].role == "cargo": continue
		var k: int = i; var ctl: bool = v.def.seats[i].role == "driver"; var x := act("relieve%d" % i, ("Take the controls!" if v.drive is DriveAir else "Take the wheel!") if ctl else v.seat_label(i) + ": push them aside", seat_icon(v, i), func() -> void: s.start_task("Shoving them aside", 0.8, func() -> void: v.relieve(s, k), {"on": v, "check": func() -> bool: return s.vehicle == v and not v.wrecked}))
		if ctl: a.push_front(x)
		else: sub.append(x)
	for i in v.def.seats.size():
		if i == s.seat_idx or not v.seat_free(i): continue
		if v.def.seats[i].role == "cargo" and sub.any(func(x: Dictionary) -> bool: return x.id == "sw_c"): continue
		var k: int = i; sub.append(act("sw_c" if v.def.seats[i].role == "cargo" else "sw%d" % i, v.seat_label(i), seat_icon(v, i), func() -> void: v.board(s, k)))
	if not sub.is_empty(): a.append(act("switch", "Change seat", "seats", Callable(), true, "", sub))
	var drv: bool = v.def.seats[s.seat_idx].role == "driver"
	if drv: a.append(act("engine", "Engine off" if v.engine_on else "Start engine", "engine", func() -> void: v.set_engine(not v.engine_on))); a.append(act("lights", "Lights off" if v.lights else "Lights on", "headlight", func() -> void: v.lights = not v.lights))
	elif v.lamp_node: a.append(act("lights", "Lamp off" if v.lights else "Lamp on", "headlight", func() -> void: v.lights = not v.lights))
	if v.def.threat == "arty" and v.turret_of(s.seat_idx) and v.def.seats[s.seat_idx].turret == 0: a.append(act("fire_mission", "Fire mission on the map", "target", func() -> void: Game.controller.open_map()))
	if v.kind != "static": a.append(act("cargo", "Vehicle stores", "cargo", func() -> void: loot(v)))
	var svc := []
	for k: Array in [["repair", "Repair", "wrench", v.needs_repair()], ["ammo", "Rearm", "ammo", low_ammo(v)], ["fuel", "Refuel", "fuel", v.fuel < 0.97 and v.kind != "static"]]: if k[3] and service(v.global_position, k[0], v) and sp < 1.0: svc.append(act(k[0], k[1], k[2], func() -> void: s.start_task(k[1] + "ing", 10.0, func() -> void: serve(v, k[0]), {"on": v, "check": func() -> bool: return s.vehicle == v and not v.wrecked and v.linear_velocity.length() < 2.0})))
	if not svc.is_empty(): a.append(act("service", "Service here", "wrench", Callable(), true, "", svc))
	if Game.mode and Game.mode.has_method("ride_actions"): a.append_array(Game.mode.ride_actions(v))
	if v.def.has("cargo_size") and drv and v.occupants.size() > 1 and v.crew_count() > 1: a.append(act("unload", "Everyone out", "follow", func() -> void: for o in v.occupants.duplicate(): if o and o != s and not o.is_human: (o as Soldier).leave_vehicle(), sp < 3.0 and not air, "stop first"))
	return a

static func get_out(s: Soldier) -> void:
	var v := s.vehicle as Vehicle; if v == null: return
	var air := v.altitude() > 25.0; s.leave_vehicle(); if air: s.air_t = 0.0

static func on_soldier(s: Soldier, o: Soldier) -> Array:
	var a := []; var foe := C.hostile(s.side, o.side)
	if o.dead:
		a.append(act("loot", "Search the body", "loot", func() -> void: loot(o)))
		a.append(act("ammo", "Grab ammo for my guns", "ammo", func() -> void: grab_ammo(s, o.inv), _has_ammo(s, o.inv), "nothing that fits"))
		if o.inv.primary: a.append(act("take_gun", "Take " + o.inv.primary.name(), "gun", func() -> void: swap_gun(s, o)))
		a.append(act("drag", "Drag away", "drag", func() -> void: Game.controller.start_drag(o)))
		return a
	if o.unconscious:
		if not foe: a.append(act("revive", "Wake them up", "wake", func() -> void: s.treat(o, "revive"))); a.append(act("treat", "Treat", "medkit", Callable(), true, "", care(s, o)))
		a.append(act("drag", "Drag to safety" if not foe else "Drag away", "drag", func() -> void: Game.controller.start_drag(o)))
		if foe: a.push_front(act("loot", "Search them", "loot", func() -> void: loot(o)))
		return a
	if o.surrendered: return [act("loot", "Search them", "loot", func() -> void: loot(o)), act("shoo", "Shoo!", "wave", func() -> void: if o.brain and o.brain.has_method("flee"): o.brain.flee())]
	if foe:
		if can_bonk(s, o): a.append(act("bonk", "Bonk on the head", "bonk", func() -> void: bonk(s, o)))
		return a
	var g: AIGroup = s.group if s.group is AIGroup else null
	if o.group is AIGroup and o.group == g:
		a.append(act("hold1", "Wait here", "hold", func() -> void: g.order_one(o, "hold"))); a.append(act("follow1", "Follow me", "follow", func() -> void: g.order_one(o, "follow")))
	elif not o.is_human and s.is_human and o.role != "civilian": a.append(act("join", "Join my squad", "follow", func() -> void: Game.controller.recruit(o)))
	a.append(act("treat", "Treat", "medkit", Callable(), true, "", care(s, o))); a.append(act("gear", "Swap gear", "backpack", func() -> void: loot(o), not o.is_human)); return a

## From behind, or while he looks elsewhere, a good bonk puts anybody to sleep.
static func can_bonk(s: Soldier, o: Soldier) -> bool:
	if o.dead or o.unconscious or o.vehicle or s.vehicle: return false
	var to := C.flat(s.global_position - o.global_position); return to.length() < 2.6 and absf(s.global_position.y - o.global_position.y) < 1.4 and C.dir_from(o.look_yaw, 0.0).dot(to.normalized()) < 0.35

static func bonk(s: Soldier, o: Soldier) -> void:
	s.gesture_t = 0.5; s.start_task("Bonk!", 0.35, func() -> void:
		if not is_instance_valid(o) or not can_bonk(s, o): return
		o.last_hurt_by = s; o.knock_out(randf_range(240.0, 420.0)); Sfx.at("bodyfall", o.global_position, 0.0, 1.15); Sfx.at("hit_blob", o.global_position, 2.0, 0.7); if o.rig: o.rig.bump(4.0)
		if Game.mode and Game.mode.has_method("on_bonk"): Game.mode.on_bonk(s, o)
		if s.is_human and Game.controller: Game.controller.hud.note(o.display_name + " is having a nap", "bonk"), {"check": func() -> bool: return is_instance_valid(o) and s.global_position.distance_to(o.global_position) < 3.2})

static func on_door(s: Soldier, d: Door) -> Array:
	if not d.locked: return [act("door", "Close door" if d.is_open else "Open door", "door", func() -> void: d.toggle(s.global_position))]
	var a := [act("unlock", "Unlock", "key", func() -> void: s.start_task("Unlocking", 1.2, func() -> void: d.set_locked(false); d.toggle(s.global_position), {"sound": "keys"}), s.inv.has("item_keys"), "you need the keys")]
	if s.inv.has("item_spoon"): a.insert(1 if a[0].ok else 0, act("pick", "Pick the lock with a spoon", "spoon", func() -> void: s.start_task("Spooning the lock", 8.0, func() -> void: d.set_locked(false); d.toggle(s.global_position), {"still": true, "sound": "keys"})))
	a.append(act("kick", "Kick it in", "door", func() -> void: s.start_task("Kicking the door", 2.2, func() -> void: d.set_locked(false); d.toggle(s.global_position); Sfx.at("crash", d.middle(), -4.0); Game.world.noise(d.middle(), 60.0, s)), not d.info.metal, "solid steel")); return a

# ================================================================ things you do to yourself: five fixed places
## Work on a vehicle goes on only while you stay with it and it is still in one piece.
static func _at(s: Soldier, v: Vehicle) -> Dictionary: return {"still": true, "on": v, "check": func() -> bool: return not v.wrecked and v.hull_dist(s.global_position + Vector3(0, 0.9, 0)) < 4.0}

static func self_actions(s: Soldier) -> Array:
	var c := Game.controller; var kit := []; var boom := []; var squad := []; var g: AIGroup = s.group if s.group is AIGroup else null; var lead := g != null and g.leader == s and g.members.size() > 1
	kit.append(act("inv", "Inventory", "backpack", func() -> void: c.open_inventory(null))); kit.append(act("map", "Map", "map", func() -> void: c.open_map(), c.has_map(), "you have no map"))
	if s.inv.has("item_binocular") or s.inv.has("item_rangefinder"): kit.append(act("binoc", "Binoculars", "binocular", func() -> void: c.toggle_binoc(), s.vehicle == null or s.hands_state == "weapon", "hands full"))
	if s.inv.nvg: kit.append(act("nvg", "Night vision off" if s.nvg_on else "Night vision on", "nvg", func() -> void: c.toggle_nvg()))
	if s.weapon: kit.append(act("light", "Weapon light", "bulb", func() -> void: s.toggle_light(), s.weapon.attachments.get("side", "") == "flashlight", "none fitted"))
	if s.weapon and s.vehicle == null: kit.append(act("rest", "Rest weapon", "gun", func() -> void: c.toggle_brace(), s.can_brace(), "nothing to rest it on"))
	for k: String in ["satchel", "claymore", "mine_at", "mine_ap"]: if s.inv.has(k): boom.append(act("place_" + k, "Place %s (%d)" % [DB.item_name(k).to_lower(), s.inv.count(k)], "explosive", func() -> void: s.start_task("Placing " + DB.item_name(k).to_lower(), 2.6, func() -> void: if s.inv.remove(k) > 0: Charge.place(k, s), {"still": true}), s.vehicle == null, "get out first"))
	var rem := Charge.remote(s); if not rem.is_empty(): boom.push_front(act("detonate", "Set off charges (%d)" % rem.size(), "fire", func() -> void: Charge.detonate(s)))
	for t in s.inv.throwables(): boom.append(act("nade_" + t, "%s (%d)" % [DB.item_name(t), s.inv.count(t)], "smoke" if t == "grenade_smoke" else "grenade", func() -> void: s.nade_id = t; c.hud.note(DB.item_name(t) + " ready", "grenade")))
	for k: Array in [["follow", "Follow me", "follow"], ["hold", "Hold here", "hold"], ["attack", "Attack / go there", "attack"], ["cease", "Hold fire" if g == null or not g.hold_fire else "Open fire", "cease"], ["spread", "Formation", "formation"], ["heal", "Patch each other up", "medkit"], ["mount", "Get in / man guns", "enter"], ["dismount", "Get out", "exit"]]: squad.append(act("sq_" + k[0], k[1], k[2], func() -> void: c.order(k[0])))
	var move := [act("surrender", "Surrender", "surrender", func() -> void: s.surrender()), act("wave", "Wave", "wave", func() -> void: s.gesture_t = 1.4), act("holster", "Put weapon away" if s.weapon else "Take weapon out", "gun", func() -> void: s.select("") if s.weapon else s.select_best_weapon())]
	return [act("social", "Gestures", "wave", Callable(), s.vehicle == null, "not in here", move), act("squad", "Squad orders", "formation", Callable(), lead, "you lead nobody", squad), act("care", _care_label(s), "medkit", func() -> void: auto_care(s, s), true, "", care(s, s)), act("kit", "Equipment", "backpack", func() -> void: c.open_inventory(null), true, "", kit), act("boom", "Explosives", "grenade", Callable(), not boom.is_empty(), "you have none", boom)]

static func _care_label(s: Soldier) -> String:
	if s.bleed_rate() > 0.0002: return "Stop the bleeding"
	return "Treat yourself" if s.needs_care() else "Treat yourself (fine)"

## The best treatment available for the most pressing problem.
static func auto_care(s: Soldier, who: Soldier) -> void:
	var order := []
	if who.unconscious and who != s: order.append("revive")
	if who.worst_wound() >= 0: order += ["bandage", "medkit", "tourniquet"]
	elif who.blood < 0.75: order += ["bloodbag", "medkit"]
	elif who.pain > 0.25 and who.morphine < 0.3: order += ["morphine", "medkit"]
	else:
		var m := 0.0; for p in who.parts: m = maxf(m, p)
		if m > 0.1: order += ["medkit", "bandage"]
	for h: String in order: if s.treat(who, h): return
	if s.is_human and Game.controller: Game.controller.hud.note("You are fine" if order.is_empty() else "Nothing left to treat that with", "medkit"); Sfx.ui("error", -8.0)

static func care(s: Soldier, who: Soldier) -> Array:
	var a := []; var open := who.worst_wound() >= 0; var tied := false; for t in who.tourniquet: if t == 1: tied = true
	for k: Array in [["bandage", "Bandage", "bandage", open or tied, "no open wound"], ["tourniquet", "Tourniquet", "tourniquet", who.bleeding[2] + who.bleeding[3] + who.bleeding[4] + who.bleeding[5] > 0.0, "no bleeding limb"], ["morphine", "Morphine", "syringe", who.pain > 0.05, "no pain"], ["epinephrine", "Epinephrine", "syringe", true, ""], ["bloodbag", "Goo bag", "bloodbag", who.blood < 0.97, "full of goo"], ["medkit", "Medkit", "medkit", true, ""]]:
		var n := s.inv.count("item_" + k[0]); a.append(act("care_" + k[0], "%s (%d)" % [k[1], n], k[2], func() -> void: s.treat(who, k[0]), n > 0 and k[3], "you have none" if n == 0 else k[4]))
	return a

# ================================================================ helpers
static func loot(o: Object) -> void:
	if Game.controller: Game.controller.open_inventory(o)

static func _mag_ids(s: Soldier) -> Array:
	var m := []
	for w: Firearm in [s.inv.primary, s.inv.handgun, s.inv.launcher]: if w: m += w.def.mags; if w.has_ugl(): m.append("m_40")
	return m

static func _has_ammo(s: Soldier, from: Object) -> bool:
	var m := _mag_ids(s)
	for e: Dictionary in from.contents(): if e.id in m: return true
	if from is Inventory: for w: Firearm in [from.primary, from.handgun, from.launcher]: if w and w.rounds > 0 and w.mag_id in m: return true
	return false

## Takes magazines, grenades and bandages until the pockets are full.
static func grab_ammo(s: Soldier, from: Object) -> void:
	var m := _mag_ids(s); var got := 0
	if from is Inventory:
		for w: Firearm in [from.primary, from.handgun, from.launcher]: if w and w.rounds > 0 and w.mag_id in m and not w.def.get("disposable", false) and s.inv.fits(w.mag_id): s.inv.add(w.mag_id, 1, w.rounds); w.rounds = 0; got += 1
		for it: Dictionary in from.items.duplicate():
			if it.id in m or it.id in ["item_bandage"] or DB.ITEMS.get(it.id, {}).has("throw"):
				var n: int = it.n
				while n > 0 and s.inv.fits(it.id):
					s.inv.add(it.id, 1, it.ammo); n -= 1; got += 1
					if n <= 0: from.items.erase(it)
					else: it["n"] = n
	else:
		var i := 0
		while i < from.stuff.size():
			var e: Dictionary = from.stuff[i]; var lim := 10
			if e.id in m or DB.ITEMS.get(e.id, {}).has("throw"):
				while lim > 0 and i < from.stuff.size() and from.stuff[i] == e and s.inv.fits(e.id): from.take(i, 1); s.inv.add(e.id, 1, e.ammo); got += 1; lim -= 1
			i += 1
	Sfx.at("pickup", s.global_position, -4.0)
	if s.is_human and Game.controller: Game.controller.hud.note("Took %d magazines and grenades" % got if got else "Your pockets are full", "ammo")

## Somebody without a gun helps himself: gun, vest to carry magazines in, and a hat if there is one.
static func arm(s: Soldier, from: Object, body: Soldier = null) -> void:
	if from is Inventory:
		var o := from as Inventory
		if o.primary: s.inv.primary = o.primary; o.primary = null
		elif o.handgun and s.inv.handgun == null: s.inv.handgun = o.handgun; o.handgun = null
		if s.inv.vest == "" and o.vest != "": s.inv.vest = o.vest; o.vest = ""
		if s.inv.helmet == "" and o.helmet != "": s.inv.helmet = o.helmet; o.helmet = ""
		if body: body.refresh_weapon()
	else:
		for slot: String in ["primary", "handgun"]:
			if s.inv.primary or slot == "handgun" and s.inv.handgun: break
			for i in from.stuff.size(): if from.stuff[i].kind == "weapon" and (from.stuff[i].ref as Firearm).def.slot == slot: s.inv.set(slot, from.take(i).ref); break
		var v: int = -1; for i in from.stuff.size(): if from.stuff[i].kind == "gear" and String(from.stuff[i].id).begins_with("vest"): v = i
		if v >= 0 and s.inv.vest == "": s.inv.vest = from.take(v).id
	s.refresh_weapon(); s.select_best_weapon()

static func swap_gun(s: Soldier, o: Soldier) -> void:
	var w := o.inv.primary; if w == null: return
	var old := s.inv.primary; s.inv.primary = w; o.inv.primary = null
	if old: o.inv.primary = old
	s.refresh_weapon(); s.select("primary", true); grab_ammo(s, o.inv); o.refresh_weapon()

static func service(p: Vector3, what: String, me: Vehicle) -> Object:
	for v: Vehicle in Game.world.vehicles_near(p, maxf(22.0, 17.0 + me.box.size.length() * 0.5) if me else 22.0): if v != me and v.def.get("service", "") == what and not v.wrecked: return v
	if Game.mode and Game.mode.has_method("service_at") and Game.mode.service_at(p, what): return Game.mode
	return null

static func low_ammo(v: Vehicle) -> bool:
	for t in v.turrets: for m in t.mounts: if m.fill() < 0.98: return true
	if v.pilot_gun: for m in v.pilot_gun.mounts: if m.fill() < 0.98: return true
	return false

static func serve(v: Vehicle, what: String) -> void:
	match what:
		"repair": v.repair(true)
		"ammo": v.rearm()
		"fuel": v.fuel = 1.0
	Sfx.at("task_done", v.global_position, -6.0)

static func flip(v: Vehicle) -> void:
	v.unpark(); var y := C.yaw_of(-v.global_basis.z); v.global_transform = Transform3D(Basis(Vector3.UP, y), Game.world.drop(v.global_position, 4.0) + Vector3(0, 0.7, 0)); v.linear_velocity = Vector3.ZERO; v.angular_velocity = Vector3.ZERO; v._pv = Vector3.ZERO; v.reset_physics_interpolation()

static func cut_fence(f: FenceSpot) -> void:
	for id: int in Game.world.structs.near(f.at, 4.0):
		if not String(Game.world.structs.items[id].type).begins_with("fence_chain"): continue
		if (Game.world.structs.items[id].x.origin as Vector3).distance_to(f.at) < 2.7: Game.world.structs.demolish(id); return
