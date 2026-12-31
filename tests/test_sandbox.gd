extends BaseTest
## The real session with the sandbox: park, every menu entry, every battle, cheats, teleport, coming back after death.
var m: Sandbox; var pc: PlayerController
func start(map := "proving_ground") -> void:
	Game.launch = {"mode": "sandbox", "map": args.get("map", map), "hour": 10.0}; var ses: Node = load("res://src/world/session.tscn").instantiate(); add_child(ses); var t := await until(func() -> bool: return Game.controller != null and Game.controller.s != null, 60.0); world = Game.world; pc = Game.controller; m = Game.mode as Sandbox; await secs(0.5); check(t >= 0.0 and m != null and pc.s.is_human, "the session starts with a player", "%s at %s" % [pc.s.display_name, pc.s.global_position])

func run() -> void:
	await start(); var part: String = args.get("part", "park")
	match part:
		"park": await park()
		"spawn": await spawn()
		"battles": await battles()
		"misc": await misc()
		"click": await click()

func park() -> void:
	var ids := {}; for v: Vehicle in world.vehicles: ids[v.id] = true
	var missing := []; for id: String in VDB.ids(): if not ids.has(id): missing.append(id)
	check(missing.is_empty(), "one of every vehicle stands in the park", "%d kinds, missing %s" % [ids.size(), missing]); await secs(4.0); var fell := []
	for v: Vehicle in world.vehicles: if v.wrecked or v.global_basis.y.y < 0.95 or v.hull < 1.0: fell.append(v.id)
	check(fell.is_empty(), "all of them stand straight and whole", str(fell)); check(world.crates.size() >= Sandbox.ARMOURY.size(), "armoury", "%d crates" % world.crates.size())
	for c: Crate in world.crates: if c.cargo.is_empty(): check(false, "crate has contents", c.cargo.title)
	var all := {}; for i in Sandbox.ARMOURY.size(): for id: String in Sandbox._stock(i): all[id] = true
	var lack := []; for id: String in DB.WEAPONS.keys() + DB.MAGS.keys() + DB.ATTACH.keys() + DB.GEAR.keys(): if not all.has(id) and not id.begins_with("v_"): lack.append(id)
	check(lack.is_empty(), "every weapon, magazine, part and piece of clothing is in the armoury", str(lack))
	# shoot at the 50 m target
	var s := pc.s; s.global_position = world.ground(Vector3(12, 0, 52)); await secs(0.3); var hits := 0; RangeTarget.last = {}
	for t: Node in world.get_children(): if t is RangeTarget and t.kind == "human" and absf(t.global_position.x - 62.0) < 1.0: var a: Vector3 = t.global_position + Vector3(0, 1.0, 0); var d := (a - s.eye_pos()).normalized(); Ballistics.fire({"ammo": s.weapon.ammo_id(), "pos": s.eye_pos(), "dir": d, "v": s.weapon.velocity(), "by": s}); await secs(0.6); hits = t.hits; check(t.down > 0.0, "the board falls over"); break
	check(hits == 1 and RangeTarget.last.get("dist", 0.0) > 45.0, "a hit on the range is measured", str(RangeTarget.last))

func spawn() -> void:
	var bad := []; for id: String in VDB.ids(): var v := m.add_vehicle(id, "", "", false); await ticks(3); if v == null or v.wrecked: bad.append(id)
	check(bad.is_empty(), "every vehicle can be ordered", str(bad)); m.clean_up(true); await secs(0.5)
	for id: String in ["car_hatch", "tank_west", "heli_light", "jet_cas_west", "static_hmg"]: var v := m.add_vehicle(id, "", "", true, VDB.get_def(id).kind in ["heli", "plane"]); await secs(1.5); check(pc.s.vehicle == v and not v.wrecked, "sits in the new " + v.def.name, "seat %d, %d m high, %d m/s" % [pc.s.seat_idx, int(v.altitude()), int(v.linear_velocity.length())]); if v.kind == "plane": check(v.altitude() > 100.0 and v.linear_velocity.length() > 80.0, "it flies")
	pc.s.leave_vehicle(true); m.teleport(m.start); await secs(0.3); m.clean_up(true); await secs(0.3)
	for c: String in ["mine", "enemy"]: var v := m.add_vehicle("ifv_east", "", c, false); await secs(0.3); check(v.crew_count() >= 2 and (v.side_now() == pc.s.side) == (c == "mine"), "crew: " + c, "%d men side %d" % [v.crew_count(), v.side_now()])
	m.clean_up(true); await secs(0.3); var n := 0
	for t: Array in SandboxMenu.TROOPS: for f: String in ["west", "east", "guer"]:
		if t[0] == "specops" and f != "east" or t[0] == "aa_team" and f == "guer": continue
		var g := m.add_group("guard" if t[0] == "guards" else f, t[0], ["guard", "patrol", "attack", "hunt", "garrison"][n % 5], [0.0, 100.0, 300.0][n % 3]); n += 1; await ticks(2); if g.members.size() != (Loadouts.GROUPS[t[0]] as Array).size(): check(false, "group %s of %s complete" % [t[0], f])
	check(n > 25, "all troop cards deliver", "%d groups" % n); m.clean_up(true); await secs(0.3); m.add_group("west", "squad", "join", 0.0); await secs(0.5); var g: AIGroup = pc.s.group; check(g != null and g.leader == pc.s and g.members.size() == 9, "a squad joins the player", "%d" % (g.members.size() if g else 0))

func battles() -> void:
	Game.cheats.god = true
	for b: Array in Sandbox.BATTLES:
		if args.has("only") and args.only != b[0]: continue
		m.teleport(m.start); pc.s.look_yaw = PI * 0.75; pc.cam.global_basis = Basis(Vector3.UP, PI * 0.75); await secs(0.3); var n0 := world.soldiers.size(); m.fight(b[0]); await secs(25.0 if b[0] in ["waves", "airstrike"] else 12.0); var n1 := world.soldiers.size()
		var moving := 0; for g: AIGroup in world.ai.groups: if g.alive() and g.leader and g.leader.velocity.length() + (g.vehicles[0].linear_velocity.length() if not g.vehicles.is_empty() and is_instance_valid(g.vehicles[0]) else 0.0) > 0.5: moving += 1
		var state := {}; for g: AIGroup in world.ai.groups: if g.alive(): state[g.state] = state.get(g.state, 0) + 1
		check(n1 > n0 or b[0] == "mortars", "battle '%s' sets itself up" % b[1], "%d men, %d groups moving, %s" % [n1 - n0, moving, state]); if b[0] == "mortars": check(m.showers.is_empty(), "all bombs are down")
		m.clean_up(true); await secs(1.0)

func misc() -> void:
	var s := pc.s; Game.cheats.ammo = true; var r0 := s.weapon.rounds; Input.action_press("fire"); await until(func() -> bool: return s.weapon.shots > 0, 3.0); Input.action_release("fire"); await secs(0.3); check(s.weapon.rounds == r0 and s.weapon.shots > 0, "endless ammunition", "%d shots" % s.weapon.shots); Game.cheats.ammo = false
	Game.cheats.god = true; s.hurt(5.0, 1, null); check(not s.dead and s.parts[1] == 0.0, "cannot be hurt"); Game.cheats.god = false; var p := Vector3(300, 0, -100); m.teleport(p); await secs(0.5); check(C.flat(s.global_position - p).length() < 3.0 and s.on_ground, "teleport on foot", str(s.global_position))
	var v := m.add_vehicle("jeep", "", "", true); await secs(0.5); m.teleport(Vector3(-200, 0, 60)); await secs(1.5); check(C.flat(v.global_position - Vector3(-200, 0, 60)).length() < 25.0 and v.global_basis.y.y > 0.9 and s.vehicle == v, "teleport with the car", str(v.global_position)); m.go_home(); await secs(0.4); check(s.vehicle == null and C.flat(s.global_position - m.start).length() < 4.0, "back to the start")
	for f: Array in [["east", "medic"], ["guard", "leader"], ["prisoner", "prisoner"], ["civ", "civilian"], ["west", "mg"]]: m.respawn_as(f[0], f[1]); await secs(0.2); check(s.faction == f[0] and s.role == f[1] and s.rig.palette == Loadouts.FACTIONS[f[0]].palette, "new uniform " + f[0], s.weapon.id if s.weapon else "unarmed")
	var menu := SandboxMenu.new(pc, m); pc.open_screen(menu); await ticks(2); for t: String in ["Vehicles", "Troops", "Battles", "Gear", "World"]: menu.show_tab(t); await ticks(2)
	var gave := 0; for i in Sandbox.ARMOURY.size(): for id: String in Sandbox._stock(i): menu.give(id); gave += 1; if gave % 10 == 0: await ticks(1)
	check(s.inv.primary != null and s.inv.launcher != null and s.inv.handgun != null, "everything from the gear tab arrives", "%d things, %.0f kg" % [gave, s.inv.mass()]); pc.close_screen(); await ticks(2)
	pc.open_screen(FreeCam.new(pc)); await secs(0.5); var g := m.add_group("west", "fireteam", "guard", 0.0); await secs(0.5); (pc.screen as FreeCam)._become(g.members[1]); await secs(0.5); check(pc.s == g.members[1] and pc.s.is_human and s.brain != null and not s.is_human, "free camera: take over another blob", pc.s.display_name)
	pc.s.die(null); await secs(2.0); check(pc.s.dead, "dies"); m.on_respawn_key(); await secs(0.5); check(not pc.s.dead and pc.s.is_human, "comes back to life"); m.clean_up(); await secs(0.3); var dead := 0; for o in world.soldiers: if o.dead: dead += 1
	check(dead == 0, "the fallen are cleared away")

## A real mouse button event, pressed and let go again before the game looks at the button even once.
func _tap(b: int) -> void:
	for down: bool in [true, false]: var e := InputEventMouseButton.new(); e.button_index = b as MouseButton; e.pressed = down; e.position = Vector2(400, 300); Input.parse_input_event(e)
	Input.flush_buffered_events()

func click() -> void:
	var s := pc.s; s.look_pitch = 0.1; await secs(1.0)
	for mode: String in ["semi", "auto"]:
		var w := s.weapon; var i := w.modes().find(mode)
		if i < 0: continue
		w.mode_i = i; await secs(0.5); var n0 := w.shots; var r0 := w.rounds; _tap(MOUSE_BUTTON_LEFT); await secs(0.6); check(w.shots - n0 >= 1 and w.shots - n0 <= 2 and r0 - w.rounds == w.shots - n0, "the quickest possible click fires (%s)" % mode, "%d shots" % (w.shots - n0))
	var n1 := s.weapon.shots; for i in 5: _tap(MOUSE_BUTTON_LEFT); await secs(0.2)
	check(s.weapon.shots - n1 >= 5, "five quick clicks, five shots", "%d" % (s.weapon.shots - n1))
	pc._ctrl(true); await secs(0.5); var n2 := s.weapon.shots; _tap(MOUSE_BUTTON_LEFT); await secs(0.4); check(s.weapon.shots == n2, "no shot while the wheel is open"); pc._ctrl(false); await secs(0.3)
	var v := m.add_vehicle("jeep_hmg", "", "", false); await secs(0.5); v.board(s, v.def.seats.find_custom(func(d: Dictionary) -> bool: return d.turret >= 0)); await secs(1.5)
	var t := v.turret_of(s.seat_idx); var c0: int = t.mounts[0].total() if t else 0; _tap(MOUSE_BUTTON_LEFT); await secs(0.5); check(t != null and c0 - t.mounts[0].total() >= 1, "a quick click fires the gun on a jeep", "%d rounds" % (c0 - t.mounts[0].total() if t else 0))
