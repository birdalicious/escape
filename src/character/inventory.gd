class_name Inventory
extends RefCounted
## Arma-style carried equipment: worn slots plus items spread over uniform / vest / backpack by size.

signal changed
const UNIFORM_CAP := 45
var primary: Firearm; var handgun: Firearm; var launcher: Firearm
var helmet := ""; var vest := ""; var backpack := ""; var face := ""; var nvg := false
var items: Array[Dictionary] = []      # {id, n, ammo}  ammo = rounds left for magazines (n is 1 for partial mags)

func clear() -> void:
	primary = null; handgun = null; launcher = null; helmet = ""; vest = ""; backpack = ""; face = ""; nvg = false; items.clear(); changed.emit()

func capacity() -> int:
	return UNIFORM_CAP + int(DB.GEAR.get(vest, {}).get("cap", 0)) + int(DB.GEAR.get(backpack, {}).get("cap", 0))

func used() -> int:
	var u := 0
	for it in items: u += DB.item_size(it.id) * it.n
	return u

func mass() -> float:
	var m := 0.0
	for w: Firearm in [primary, handgun, launcher]:
		if w: m += w.mass()
	for g: String in [helmet, vest, backpack, face]:
		if g != "": m += DB.item_mass(g)
	for it in items: m += DB.item_mass(it.id) * it.n
	return m + (0.6 if nvg else 0.0)

func count(id: String) -> int:
	var c := 0
	for it in items:
		if it.id == id: c += it.n
	return c

func has(id: String) -> bool:
	for it in items:
		if it.id == id: return true
	return false

func fits(id: String, n := 1) -> bool:
	return used() + DB.item_size(id) * n <= capacity()

func add(id: String, n := 1, ammo := -1) -> void:
	if n <= 0: return
	var full: bool = not DB.MAGS.has(id) or ammo < 0 or ammo >= DB.MAGS[id][1]
	if full:
		for it in items:
			if it.id == id and it.ammo < 0: it.n += n; changed.emit(); return
		items.append({"id": id, "n": n, "ammo": -1})
	else: items.append({"id": id, "n": 1, "ammo": ammo})
	changed.emit()

func remove(id: String, n := 1) -> int:
	var left := n
	for i in range(items.size() - 1, -1, -1):
		if left <= 0: break
		if items[i].id != id: continue
		var t := mini(left, items[i].n); items[i].n -= t; left -= t
		if items[i].n <= 0: items.remove_at(i)
	changed.emit()
	return n - left

## Best magazine for a weapon: {id, ammo} (fullest first) - removed from the inventory. Empty dict when none.
func take_mag(w: Firearm, prefer := "") -> Dictionary:
	var best := -1; var best_r := 0
	for i in items.size():
		var it := items[i]
		if it.id not in w.def.mags or (prefer != "" and it.id != prefer): continue
		var r: int = DB.MAGS[it.id][1] if it.ammo < 0 else it.ammo
		if r > best_r: best_r = r; best = i
	if best < 0: return take_mag(w) if prefer != "" else {}
	var out := {"id": items[best].id, "ammo": best_r}
	items[best].n -= 1
	if items[best].n <= 0: items.remove_at(best)
	changed.emit()
	return out

func mag_count(w: Firearm) -> int:
	var c := 0
	for it in items:
		if it.id in w.def.mags: c += it.n
	return c

func throwables() -> Array[String]:
	var o: Array[String] = []
	for it in items:
		if DB.ITEMS.get(it.id, {}).has("throw") and it.id not in o: o.append(it.id)
	return o

## Everything lootable as flat entries [{kind, id, n, ammo, ref}]
func contents() -> Array[Dictionary]:
	var o: Array[Dictionary] = []
	for s: String in ["primary", "handgun", "launcher"]:
		var w: Firearm = get(s)
		if w: o.append({"kind": "weapon", "id": w.id, "n": 1, "ammo": -1, "ref": w, "slot": s})
	for s: String in ["helmet", "vest", "backpack", "face"]:
		if get(s) != "": o.append({"kind": "gear", "id": get(s), "n": 1, "ammo": -1, "slot": s})
	if nvg: o.append({"kind": "gear", "id": "nvg", "n": 1, "ammo": -1, "slot": "nvg"})
	for it in items: o.append({"kind": "item", "id": it.id, "n": it.n, "ammo": it.ammo})
	return o
