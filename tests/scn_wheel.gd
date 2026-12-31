extends RefCounted
## Wheel and HUD next to a car, a casualty and in the vehicle.
func run(h: Node) -> void:
	var w: World = h.world; var v := w.spawn_vehicle("car_pickup_hmg", w.ground(Vector3(4, 0, -6)), 0.6, "guer"); var s: Soldier = h.enter("west", "medic", 2.4, -3.0, -20.0); var pc: PlayerController = h.pc
	await h.secs(1.0); s.look_yaw = C.yaw_of(v.global_position - s.global_position); s.look_pitch = -0.1; await h.secs(0.4); print("target ", pc.target, " prompt '", pc.prompt, "'"); await h.snap("w1_prompt")
	h.hold("wheel"); pc._ctrl(true); await h.secs(0.05); pc.look(Vector2(0, -150)); await h.secs(0.3); await h.snap("w2_open"); pc.look(Vector2(-150, -40)); pc.look(Vector2(-90, -100)); await h.secs(0.1); await h.snap("w3_seats"); pc.wheel.close(); pc.ctrl_t = -1.0; h.hold("wheel", false); await h.secs(0.2)
	s.hurt(0.5, 4, null, Vector3.FORWARD); s.stamina = 0.3; h.hold("wheel"); pc._ctrl(true); pc.look(Vector2(0, 170)); await h.secs(0.1); pc.look(Vector2(0, 90)); await h.secs(0.2); await h.snap("w4_self")
