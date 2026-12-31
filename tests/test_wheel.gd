extends BaseTest
## What the wheel is for: hurt, bleeding and in a hurry next to a vehicle, Ctrl gets you INTO it and never starts a bandage.
## --id=a,b,c for some vehicles only
const HOME := Vector3(-440, 14, -250)
var mode: GameMode; var pc: PlayerController; var s: Soldier; var rng := RandomNumberGenerator.new()

func run() -> void:
	rng.seed = 5; await load_world(); mode = GameMode.new(); Game.mode = mode; add_child(mode); mode.begin(world, {}); pc = mode.pc; await cars(); await sweep(); await mate(); await yourself()

func fresh(at: Vector3) -> void:
	var old := s; s = mode.enter("west", "medic", world.ground(at), 0.0); pc.third_person = false; await ticks(3)
	if is_instance_valid(old): old.queue_free()

## A leg wound that bleeds, and tired from running.
func hurt() -> void: s.hurt(0.34, Soldier.Part.LEG_L, null, Vector3.FORWARD, "bullet"); s.bleeding[Soldier.Part.LEG_L] = maxf(s.bleeding[Soldier.Part.LEG_L], 0.004); s.stamina = 0.2; s.pain = maxf(s.pain, 0.4)

func aim(p: Vector3, off := Vector2.ZERO) -> void:
	var d := p - s.eye_pos(); s.look_yaw = C.yaw_of(d) + off.x; s.look_pitch = asin(clampf(d.normalized().y, -1.0, 1.0)) + off.y

func tap() -> void: pc._ctrl(true); await ticks(3); pc._ctrl(false)
func flick(deg: float, far := 130.0) -> void:
	pc._ctrl(true); await ticks(2); for i in 4: pc.look(Vector2(sin(deg_to_rad(deg)), -cos(deg_to_rad(deg))) * far / 4.0 / 0.85); await ticks(1)
	pc._ctrl(false)

func cars() -> void:
	var l: Array = (args.id as String).split(",") if args.has("id") else VDB.ids().filter(func(i: String) -> bool: return VDB.get_def(i).kind != "static")
	for how: String in ["tap", "flick", "sloppy flick"]:
		var into := 0; var nursed := []; var out := []
		for id: String in l:
			var v := world.spawn_vehicle(id, world.ground(HOME) + Vector3(0, 0.05, 0), 0.6); await fresh(HOME + Vector3(-20, 0, 0)); await secs(0.6)
			var ex := v.exit_point(0); s.global_position = world.ground(ex + C.flat(ex - v.global_position).normalized() * 0.8); s.reset_physics_interpolation(); hurt(); var seat := v.seat_nodes[0].global_position; var c := v.global_transform * v.box.get_center()
			aim(Vector3(seat.x, minf(seat.y, c.y + 0.5), seat.z), Vector2(rng.randf_range(-0.3, 0.3), rng.randf_range(-0.15, 0.1))); await secs(0.15); pc.firing = true; await ticks(2); pc.firing = false; var bleed := s.bleed_rate(); if bleed < 0.0005: check(false, "he bleeds", id)
			match how:
				"tap": await tap()
				"flick": await flick(0.0)
				_: await flick(rng.randf_range(-60.0, 60.0), rng.randf_range(90.0, 180.0))
			await secs(0.5); var tending: bool = not s.task.is_empty() or s.bleed_rate() < bleed * 0.5
			if s.vehicle == v: into += 1
			else: out.append(id)
			if tending: nursed.append(id)
			if pc.screen: pc.close_screen()
			if s.vehicle: s.leave_vehicle(true)
			v.queue_free(); await ticks(2)
		check(nursed.is_empty(), "%s: wounded beside %d vehicles, never a bandage" % [how, l.size()], str(nursed) if nursed.size() else "")
		if how != "sloppy flick": check(into == l.size(), "%s: and in he gets" % how, "%d of %d%s" % [into, l.size(), " not: %s" % [out] if out.size() else ""])

## Every direction of the mouse: the upper half never touches you, the lower half never the world.
func sweep() -> void:
	var v := world.spawn_vehicle("jeep", world.ground(HOME), 0.0); await fresh(HOME + Vector3(-3, 0, 0)); hurt(); await secs(0.3); var top := Interact.actions(s, v); var low := Interact.self_actions(s); var up := {}; var mine := {}; var bad := []
	for a in top: up[a.id] = true; for q: Dictionary in a.sub: up[q.id] = true
	for a in low: mine[a.id] = true; for q: Dictionary in a.sub: mine[q.id] = true
	for deg in range(-180, 180, 3):
		for far: float in [80.0, 130.0, 260.0]:
			pc.wheel.begin(v, top, low, "Jeep"); var d := Vector2(sin(deg_to_rad(deg)), -cos(deg_to_rad(deg))); for i in 8: pc.wheel.push(d * far / 8.0)
			var c := pc.wheel.choice(); pc.wheel.close(); if c.is_empty(): continue
			if absi(deg) < 90 and not up.has(c.id) or absi(deg) > 90 and not mine.has(c.id): bad.append("%d deg: %s" % [deg, c.id])
	check(bad.is_empty(), "up is always the world, down is always you", str(bad)); v.queue_free(); await ticks(2)

## A wounded friend lies by the door: looking at the car means the car, looking at him means him.
func mate() -> void:
	var v := world.spawn_vehicle("mrap_hmg", world.ground(HOME), 0.0, "west"); await fresh(HOME + Vector3(-20, 0, 0)); await secs(0.5); var ex := v.exit_point(0); var out := C.flat(ex - v.global_position).normalized(); s.global_position = world.ground(ex + out * 1.0); s.reset_physics_interpolation()
	var side := out.cross(Vector3.UP); var o := world.spawn_soldier("west", "rifleman", world.ground(ex + side * 1.5)); o.hurt(0.5, Soldier.Part.LEG_R, null, Vector3.FORWARD, "bullet"); o.knock_out(60.0); hurt(); await secs(1.2)
	aim(v.global_transform * v.box.get_center()); await secs(0.2); check(pc.target == v, "a friend lies beside the door: looking at the car is the car", Interact.name_of(pc.target, s) if pc.target else "nothing"); await tap(); await secs(0.4); check(s.vehicle == v, "and gets you in"); if s.vehicle: s.leave_vehicle(true); await secs(0.4)
	s.global_position = world.ground(ex + out * 1.0); s.reset_physics_interpolation(); await secs(0.2); aim(Interact.body_pos(o)); await secs(0.2); check(pc.target == o, "looking at him is him", Interact.name_of(pc.target, s) if pc.target else "nothing"); await tap(); await secs(0.3); check(s.vehicle == null and not s.task.is_empty(), "and helps him", s.task.get("label", ""))
	o.queue_free(); await secs(0.2); check(s.task.is_empty(), "nobody left to treat: he stops")
	# work on a vehicle ends when it is blown up under your hands
	s.inv.add("item_toolkit"); v.hull = 0.5; s.global_position = world.ground(ex + out * 1.0); s.reset_physics_interpolation(); await secs(0.2); var fix := Interact.actions(s, v).filter(func(a: Dictionary) -> bool: return a.id == "repair"); if check(fix.size() == 1 and fix[0].ok, "a damaged vehicle can be repaired"): fix[0].cb.call(); await secs(1.0); var on := not s.task.is_empty(); Game.cheats.god = true; v.explode(null); await secs(0.5); check(on and s.task.is_empty() and v.wrecked, "but not once it is a wreck")
	v.queue_free(); await ticks(2)

func yourself() -> void:
	await fresh(HOME + Vector3(0, 0, 40)); hurt(); s.look_pitch = 0.2; await secs(0.3); var b0 := s.bleed_rate(); check(b0 > 0.0005, "alone and bleeding", "%.4f" % b0); await tap(); await secs(0.2); check(s.task.is_empty() and s.vehicle == null, "a tap at nothing does nothing"); await flick(180.0); await secs(0.2); check(not s.task.is_empty(), "a flick down stops your own bleeding", s.task.get("label", "")); await secs(9.0); check(s.bleed_rate() < 0.0005, "and it works", "%.5f" % s.bleed_rate())
