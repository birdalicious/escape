class_name BaseTest
extends Node
## Tiny test harness: `godot --headless --path . res://tests/run.tscn -- --test=name [--map=proving_ground]`

var world: World; var fails := 0; var passes := 0; var args := {}

func check(ok: bool, what: String, detail := "") -> bool:
	if ok: passes += 1
	else: fails += 1
	print(("  PASS  " if ok else "  FAIL  ") + what + ("   [" + detail + "]" if detail != "" else "")); return ok

func near(a: float, b: float, tol: float, what: String) -> bool:
	return check(absf(a - b) <= tol, what, "%.3f vs %.3f +-%.3f" % [a, b, tol])

func load_world(map := "proving_ground") -> void:
	world = World.new(); add_child(world); await world.load_map(args.get("map", map)); await ticks(2)

func ticks(n: int) -> void:
	for i in n: await get_tree().physics_frame

func secs(s: float) -> void:
	await ticks(int(s * 60.0)); if args.has("nan"): _nan(self)

## --nan=1: names the first things whose position is not a number.
var _nans := 0
func _nan(n: Node) -> void:
	if _nans > 12: return
	if n is Node3D and (not (n as Node3D).global_transform.is_finite() or not (n as Node3D).get_global_transform_interpolated().is_finite() or absf((n as Node3D).transform.basis.determinant()) < 1e-9 and (n as Node3D).is_visible_in_tree()): _nans += 1; print("     NOT A NUMBER: ", n.get_path(), " ", n.get_script().resource_path if n.get_script() else n.get_class(), " ", n.name, " ", (n as Node3D).transform); return
	for c in n.get_children(): _nan(c)

func soldier(faction: String, role: String, p: Vector3, yaw := 0.0) -> Soldier:
	var s := world.spawn_soldier(faction, role, world.ground(p), yaw); return s

## Wait until cond() or timeout; returns seconds waited, or -1.
func until(cond: Callable, timeout: float) -> float:
	var t := 0.0
	while t < timeout:
		if cond.call(): return t
		await get_tree().physics_frame; t += 1.0 / 60.0
	return -1.0

func run() -> void: pass
