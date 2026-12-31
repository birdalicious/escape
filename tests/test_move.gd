extends BaseTest
func run() -> void:
	await load_world(); var s := soldier("west", "rifleman", Vector3(0, 0, -250), 0.0); s.is_human = false; await secs(0.5)
	check(s.on_ground, "stands on the runway", "y %.2f ground %.2f" % [s.global_position.y, world.height_at(0, -250)])
	for t: Array in [["walk", 1.6, 0.25], ["jog", 3.9, 0.5], ["sprint", 5.8, 0.8], ["crouch", 2.7, 0.5], ["prone", 0.85, 0.2]]:
		s.stance = {"crouch": Soldier.Stance.CROUCH, "prone": Soldier.Stance.PRONE}.get(t[0], Soldier.Stance.STAND); s.want_walk = t[0] == "walk"; s.want_sprint = t[0] == "sprint"; s.stamina = 1.0; s.move = Vector2(0, 1); await secs(0.8); var a := s.global_position; await secs(1.0); near(a.distance_to(s.global_position), t[1], t[2], t[0] + " speed m/s")
	s.move = Vector2.ZERO; s.stance = Soldier.Stance.STAND; s.want_sprint = false; s.stamina = 1.0
	s.global_position = world.ground(Vector3(0, 0, -250)); s.look_yaw = PI / 2; s.want_sprint = true; s.move = Vector2(0, 1); var t0 := await until(func() -> bool: return s.stamina < 0.05, 90.0); check(t0 > 15.0 and t0 < 60.0, "sprint stamina lasts", "%.1f s with %.1f kg" % [t0, s.load_mass]); s.want_sprint = false; s.move = Vector2.ZERO
	t0 = await until(func() -> bool: return s.stamina > 0.9, 90.0); check(t0 > 5.0, "stamina comes back", "%.1f s" % t0)
	# slope: climbs 25 and 35 degrees
	for deg: Array in [[-300.0, 25], [-180.0, 35]]:
		s.global_position = world.ground(Vector3(deg[0], 0, 325)); s.velocity = Vector3.ZERO; s.look_yaw = PI; s.move = Vector2(0, 1); await secs(16.0); check(s.global_position.y > 24.0, "walks up a %d degree ramp" % deg[1], "y %.1f" % s.global_position.y)
	s.move = Vector2.ZERO
	s.global_position = Vector3(0, world.height_at(0, -250) + 6.0, -250); s.on_ground = false; s.velocity = Vector3.ZERO; s.full_heal(); await secs(2.0); check(s.on_ground and s.parts[4] + s.parts[5] > 0.05, "a 6 m drop hurts the legs", "%.2f" % (s.parts[4] + s.parts[5])); s.full_heal()
	var fps := Engine.get_physics_frames(); var u0 := Time.get_ticks_usec(); await secs(2.0); print("  idle tick %.2f ms" % ((Time.get_ticks_usec() - u0) / 1000.0 / 120.0))
