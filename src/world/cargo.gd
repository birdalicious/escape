class_name Cargo
extends RefCounted
## An unsorted pile of things: crate contents, vehicle holds, dropped gear.

signal changed
var stuff: Array[Dictionary] = []          # {kind: weapon|gear|item, id, n, ammo, ref}
var title := "Crate"

func add_item(id: String, n := 1, ammo := -1) -> void:
	if n <= 0 or id == "": return
	if DB.WEAPONS.has(id): for i in n: add_weapon(Firearm.new(id)); return
	var kind := "gear" if DB.GEAR.has(id) else "item"
	for s in stuff: if s.id == id and s.kind == kind and s.ammo == ammo and ammo < 0: s.n += n; changed.emit(); return
	stuff.append({"kind": kind, "id": id, "n": n, "ammo": ammo}); changed.emit()

func add_weapon(w: Firearm) -> void:
	stuff.append({"kind": "weapon", "id": w.id, "n": 1, "ammo": -1, "ref": w}); changed.emit()

func take(i: int, n := 1) -> Dictionary:
	if i < 0 or i >= stuff.size(): return {}
	var s := stuff[i]; var o := s.duplicate(); o.n = mini(n, s.n); s.n -= o.n; if s.n <= 0: stuff.remove_at(i)
	changed.emit(); return o

func find(id: String) -> int:
	for i in stuff.size(): if stuff[i].id == id: return i
	return -1

func contents() -> Array[Dictionary]:
	return stuff

func is_empty() -> bool:
	return stuff.is_empty()
