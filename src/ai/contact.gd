class_name Contact
extends RefCounted
## What a group believes about one enemy: where, how sure, how long ago.

var o: Node3D; var id := 0; var kind := "man"            # man, soft, light, armor, air, static
var pos := Vector3.ZERO; var vel := Vector3.ZERO; var t := -100.0; var first := -1.0; var aware := 0.0; var err := 0.0; var heard := false; var told := -100.0; var checked := 0.0; var by: Soldier; var aimed := 0; var hot := false

func _init(n: Node3D) -> void:
	o = n; id = n.get_instance_id(); pos = n.global_position; checked = Game.time; kind = kind_of(n)

static func kind_of(n: Node3D) -> String:
	if n is Vehicle: var v := n as Vehicle; if v.kind == "static": return "static"
	if n is Vehicle: var v := n as Vehicle; return "air" if v.kind in ["heli", "plane"] and v.altitude() > 4.0 else ("armor" if v.def.threat in ["mbt", "ifv", "apc", "aa", "arty"] else ("light" if v.def.threat == "light" else "soft"))
	return "man"

func age() -> float: return Game.time - t
func known() -> bool: return aware >= 1.0
func gone() -> bool:
	if not is_instance_valid(o) or Game.hidden(o): return true
	return (o as Soldier).dead or (o as Soldier).surrendered or (o as Soldier).unconscious if o is Soldier else (o as Vehicle).wrecked or (o as Vehicle).crew_count() == 0

func seen(who: Soldier, p: Vector3, v: Vector3) -> void:
	pos = p; vel = v; t = Game.time; err = 0.0; by = who; heard = false; aware = maxf(aware, 1.0); if first < 0.0: first = Game.time
	if o is Vehicle: kind = kind_of(o)

## Best guess of the present position: keeps going for a moment, then stays put.
func guess() -> Vector3: return pos + vel * minf(age(), 1.6)
func threat() -> float: return {"man": 2.0 if is_instance_valid(o) and o is Soldier and (o as Soldier).inv.launcher else 1.0, "static": 2.2, "soft": 1.2, "light": 3.0, "armor": 8.0, "air": 7.0}.get(kind, 1.0)
func point() -> Vector3:
	if is_instance_valid(o) and age() < 0.6: return (o as Soldier).center() if o is Soldier else (o as Vehicle).global_transform * (o as Vehicle).box.get_center()
	return guess() + Vector3(0, 0.8 if kind == "man" else 1.3, 0)
