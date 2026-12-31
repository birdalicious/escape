class_name Firearm
extends RefCounted
## One physical weapon: magazine state, fire mode, zeroing and attachments. Used by soldiers and vehicle mounts.

var id := ""
var def := {}
var mag_id := ""
var rounds := 0
var mode_i := 0
var zero_i := 0
var attachments := {}          # slot -> attachment id
var ugl_loaded := false
var next_fire := 0.0           # Game.time of the next allowed shot
var needs_cycle := false       # bolt / pump actions
var shots := 0

func _init(weapon_id: String) -> void:
	id = weapon_id
	def = DB.WEAPONS[weapon_id]
	if def.get("bipod", false): attachments["under"] = "bipod_integral"
	var z: Array = def.get("zero", [100]); zero_i = mini(1 if z.size() > 3 else 0, z.size() - 1)

func ammo() -> Dictionary:
	return DB.AMMO.get(ammo_id(), {})

func ammo_id() -> String:
	return DB.MAGS[mag_id][0] if mag_id != "" else DB.MAGS[def.mags[0]][0]

func mag_size() -> int:
	return DB.MAGS[mag_id][1] if mag_id != "" else 0

func load_mag(m: String, count := -1) -> void:
	mag_id = m
	rounds = DB.MAGS[m][1] if count < 0 else count

func attach(a: String) -> void:
	if not DB.ATTACH.has(a): return
	var s: String = DB.ATTACH[a].slot
	if s == "optic" and not def.get("rail", false): return
	attachments[s] = a
	if a == "ugl_40": ugl_loaded = true

func optic() -> Dictionary:
	return DB.ATTACH.get(attachments.get("optic", ""), {})

func has_ugl() -> bool:
	return attachments.get("under", "") == "ugl_40"

func has_bipod() -> bool:
	return attachments.get("under", "") in ["bipod", "bipod_integral"]

func suppressed() -> bool:
	return attachments.has("muzzle")

func modes() -> Array:
	var m: Array = def.modes.duplicate()
	if has_ugl(): m.append("ugl")
	return m

func mode() -> String:
	var m := modes()
	return m[mode_i % m.size()]

func next_mode() -> String:
	mode_i = (mode_i + 1) % modes().size()
	return mode()

func zero() -> float:
	if mode() == "ugl": return 100.0
	return float(def.get("zero", [100])[zero_i])

func change_zero(d: int) -> void:
	zero_i = clampi(zero_i + d, 0, def.get("zero", [100]).size() - 1)

func velocity() -> float:
	return def.get("v", ammo().get("v", 300.0))

func interval() -> float:
	return 60.0 / float(def.rpm)

func reload_time() -> float:
	return float(def.get("reload", 2.4))

func mass() -> float:
	var m: float = def.mass
	for s: String in attachments: m += DB.ATTACH.get(attachments[s], {}).get("mass", 0.0)
	if mag_id != "": m += DB.MAGS[mag_id][3] * (0.35 + 0.65 * rounds / maxf(1.0, mag_size()))
	return m

func is_empty() -> bool:
	return rounds <= 0

func name() -> String:
	return def.name
