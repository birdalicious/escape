class_name VDB
## Vehicle, aircraft and static-weapon data.
## armor = [front, side, rear, top] in mm RHA. power kW, vmax m/s. seat: role, node, turret index, open (visible/exposed), stand.

static func _s(role: String, node: String, turret := -1, open := false, extra := {}) -> Dictionary:
	var d := {"role": role, "node": node, "turret": turret, "open": open}
	d.merge(extra); return d

static func _cargo(n: int, open: bool, prefix := "seat_cargo_", ffv := false) -> Array:
	var a := []
	for i in n: a.append(_s("cargo", prefix + str(i + 1), -1, open, {"ffv": ffv}))
	return a

static func _t(weapons: Array, yaw: Array, pitch: Array, speed: Array, optic := {}, nodes := ["turret", "gun", "muzzle"], extra := {}) -> Dictionary:
	var d := {"weapons": weapons, "yaw": yaw, "pitch": pitch, "speed": speed, "optic": optic, "nodes": nodes}
	d.merge(extra); return d

const FULL := [-180.0, 180.0]
const O_DAY := {"zooms": [1.0, 3.0]}
const O_TANK := {"zooms": [3.0, 10.0], "nv": true, "rf": true}
const O_IFV := {"zooms": [2.5, 8.0], "nv": true, "rf": true}
const O_AIR := {"zooms": [1.0, 4.0, 12.0], "nv": true, "rf": true}

static var _db := {}

static func all() -> Dictionary:
	if _db.is_empty(): _build()
	return _db

static func get_def(id: String) -> Dictionary:
	return all().get(id, {})

static func ids(kinds: Array = []) -> Array:
	var o := []
	for k: String in all():
		if kinds.is_empty() or _db[k].kind in kinds: o.append(k)
	return o

static func _add(id: String, d: Dictionary) -> void:
	d["id"] = id
	if not d.has("path"): d["path"] = "res://assets/models/%s/%s.glb" % ["statics" if d.kind == "static" else "vehicles", id]
	for k: String in {"threat": "soft", "cargo_size": 400, "fuel_h": 1.2, "side": C.Side.EAST, "palette": "", "turrets": [], "seats": [], "armor": [1.0, 1.0, 1.0, 1.0], "snd": "car", "hp": 1.0, "cook": "veh_small", "crew": 1}: 
		if not d.has(k): d[k] = {"threat": "soft", "cargo_size": 400, "fuel_h": 1.2, "side": C.Side.EAST, "palette": "", "turrets": [], "seats": [], "armor": [1.0, 1.0, 1.0, 1.0], "snd": "car", "hp": 1.0, "cook": "veh_small", "crew": 1}[k]
	_db[id] = d

static func _build() -> void:
	var W := C.Side.WEST; var E := C.Side.EAST; var G := C.Side.GUER; var V := C.Side.CIV
	var hmg_n := _t(["v_m2"], FULL, [-15.0, 45.0], [70.0, 60.0], O_DAY, ["turret", "gun", "muzzle"], {"manual": true})
	var hmg_r := _t(["v_nsv"], FULL, [-15.0, 50.0], [70.0, 60.0], O_DAY, ["turret", "gun", "muzzle"], {"manual": true})
	# ---------------------------------------------------------------- wheeled
	_add("car_hatch", {"cabin": true, "name": "Blada 1200", "kind": "wheeled", "side": V, "mass": 950.0, "power": 58.0, "vmax": 36.0, "steer": 34.0, "drive": "rwd", "grip": 0.95, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true})] + _cargo(2, true), "snd": "car", "cargo_size": 300})
	_add("car_pickup", {"name": "Pickup 4x4", "kind": "wheeled", "side": G, "mass": 1700.0, "power": 90.0, "vmax": 38.0, "steer": 33.0, "grip": 1.0, "offroad": 0.85, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true})] + _cargo(4, true, "seat_cargo_", true), "snd": "car", "cargo_size": 600})
	_add("car_pickup_hmg", {"name": "Technical (.50)", "kind": "wheeled", "side": G, "threat": "light", "mass": 1950.0, "power": 90.0, "vmax": 36.0, "steer": 33.0, "grip": 1.0, "offroad": 0.85, "crew": 2, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true}), _s("gunner", "seat_gunner", 0, true, {"stand": true})], "turrets": [hmg_r], "snd": "car"})
	_add("jeep", {"name": "Gaz-Bob Jeep", "kind": "wheeled", "side": E, "mass": 1650.0, "power": 70.0, "vmax": 33.0, "steer": 34.0, "grip": 1.0, "offroad": 0.9, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true})] + _cargo(2, true, "seat_cargo_", true), "snd": "car"})
	_add("jeep_hmg", {"name": "Gaz-Bob Jeep (HMG)", "kind": "wheeled", "side": E, "threat": "light", "mass": 1850.0, "power": 70.0, "vmax": 32.0, "steer": 34.0, "grip": 1.0, "offroad": 0.9, "crew": 2, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true}), _s("gunner", "seat_gunner", 0, true, {"stand": true})], "turrets": [hmg_r], "snd": "car"})
	for v: Array in [["mrap", "Humblee", []], ["mrap_hmg", "Humblee (.50)", ["v_m2"]], ["mrap_gmg", "Humblee (40 mm)", ["v_mk19"]]]:
		var d := {"cabin": true, "name": v[1], "kind": "wheeled", "side": W, "threat": "light", "mass": 5900.0, "power": 145.0, "vmax": 32.0, "steer": 32.0, "grip": 1.0, "offroad": 0.9, "armor": [8.6, 8.3, 8.2, 6.5], "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true)] + _cargo(2, true), "snd": "truck", "cargo_size": 800}
		if v[2]: d["turrets"] = [_t(v[2], FULL, [-12.0, 45.0], [60.0, 50.0], O_DAY, ["turret", "gun", "muzzle"], {"manual": true})]; d["seats"].append(_s("gunner", "seat_gunner", 0, true, {"stand": true})); d["crew"] = 2
		_add(v[0], d)
	for v: Array in [["truck_transport", "Ugral Truck", 10, true], ["truck_open", "Ugral Truck (open)", 10, true], ["truck_ammo", "Ugral Ammo Truck", 0, false], ["truck_fuel", "Ugral Fuel Truck", 0, false], ["truck_repair", "Ugral Repair Truck", 0, false], ["truck_mlrs", "Grad-ish MLRS", 0, false]]:
		var d := {"name": v[1], "kind": "wheeled", "side": E, "mass": 9500.0, "power": 176.0, "vmax": 24.0, "steer": 30.0, "grip": 0.95, "offroad": 0.75, "drive": "6x6", "armor": [1.5, 1.2, 1.0, 1.0], "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true})] + _cargo(v[2], v[3]), "snd": "truck", "cargo_size": 2500}
		match v[0]:
			"truck_ammo": d["service"] = "ammo"; d["cook"] = "veh_ammo"
			"truck_fuel": d["service"] = "fuel"; d["cook"] = "veh_fuel"
			"truck_repair": d["service"] = "repair"
			"truck_mlrs":
				d["threat"] = "arty"; d["crew"] = 2; d["cook"] = "veh_big"; d["turrets"] = [_t(["v_mlrs"], [-100.0, 100.0], [0.0, 55.0], [10.0, 8.0], {"zooms": [1.0, 3.0], "arty": true, "shift": Vector3(0, 0.95, 0)})]
				d["seats"].append(_s("gunner", "seat_passenger", 0, false)); d["seats"].remove_at(1)
		_add(v[0], d)
	_add("quad", {"name": "Quad Bike", "kind": "wheeled", "side": V, "mass": 330.0, "power": 30.0, "vmax": 23.0, "steer": 34.0, "grip": 1.0, "offroad": 0.95, "seats": [_s("driver", "seat_driver", -1, true), _s("cargo", "seat_passenger", -1, true, {"ffv": true})], "snd": "quad", "cargo_size": 100})
	_add("apc_wheeled", {"scope_up": {"driver": Vector3(0, 0.42, -0.25)}, "name": "BTR-08 Boatface", "kind": "wheeled", "side": E, "threat": "apc", "mass": 13600.0, "power": 191.0, "vmax": 23.0, "steer": 24.0, "grip": 1.0, "offroad": 0.9, "amphib": true, "armor": [12.0, 9.0, 8.0, 7.0], "crew": 3, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander")] + _cargo(8, false) + _cargo(4, true, "seat_top_", true),
		"turrets": [_t(["v_kpv", "v_coax_r"], FULL, [-5.0, 60.0], [45.0, 40.0], {"zooms": [2.0, 6.0]})], "snd": "apc", "cargo_size": 1500})
	_add("apc_wheeled_west", {"name": "Strikker ICV", "kind": "wheeled", "side": W, "threat": "apc", "mass": 16500.0, "power": 260.0, "vmax": 26.0, "steer": 24.0, "grip": 1.0, "offroad": 0.9, "armor": [18.0, 14.5, 12.0, 9.0], "crew": 2, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0)] + _cargo(8, false), "turrets": [_t(["v_m2"], FULL, [-12.0, 50.0], [60.0, 50.0], {"zooms": [2.0, 8.0], "nv": true, "rf": true}, ["turret", "gun", "muzzle"], {"stab": true})], "snd": "apc", "cargo_size": 1500})
	# ---------------------------------------------------------------- tracked
	_add("ifv_east", {"name": "BMP-Too", "kind": "tracked", "side": E, "threat": "ifv", "mass": 14300.0, "power": 220.0, "vmax": 18.0, "turn": 48.0, "amphib": true, "armor": [38.0, 20.0, 16.0, 8.0], "tarmor": [36.0, 24.0, 16.0, 8.0], "crew": 3, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander")] + _cargo(7, false), "turrets": [_t(["v_30", "v_coax_r", "v_konkurs"], FULL, [-5.0, 74.0], [35.0, 30.0], O_IFV, ["turret", "gun", "muzzle"], {"stab": true})], "snd": "apc", "cargo_size": 1500})
	_add("ifv_west", {"name": "M2 Badley", "kind": "tracked", "side": W, "threat": "ifv", "mass": 27600.0, "power": 447.0, "vmax": 17.0, "turn": 45.0, "armor": [60.0, 42.0, 28.0, 14.0], "tarmor": [65.0, 45.0, 30.0, 14.0], "crew": 3, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander")] + _cargo(6, false), "turrets": [_t(["v_25", "v_coax_n", "v_tow"], FULL, [-8.0, 59.0], [40.0, 35.0], O_IFV, ["turret", "gun", "muzzle"], {"stab": true, "deck": [52.0, -5.5]})], "snd": "apc", "cargo_size": 1500})
	var cmd := func(w: String) -> Dictionary: return _t([w], FULL, [-10.0, 55.0], [60.0, 50.0], {"zooms": [1.0, 4.0]}, ["turret2", "gun2", "muzzle2"], {"on": 0})
	_add("tank_east", {"name": "T-27 Tubby", "kind": "tracked", "side": E, "threat": "mbt", "mass": 44500.0, "power": 618.0, "vmax": 17.0, "turn": 36.0, "armor": [520.0, 80.0, 45.0, 30.0], "tarmor": [590.0, 240.0, 60.0, 40.0], "crew": 3, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander", 1)], "turrets": [_t(["v_125", "v_coax_r"], FULL, [-6.0, 14.0], [24.0, 16.0], O_TANK, ["turret", "gun", "muzzle"], {"stab": true}), cmd.call("v_nsv")], "snd": "tank", "cargo_size": 900})
	_add("tank_west", {"name": "M1 Slabrams", "kind": "tracked", "side": W, "threat": "mbt", "mass": 62000.0, "power": 1119.0, "vmax": 18.5, "turn": 38.0, "armor": [600.0, 90.0, 45.0, 35.0], "tarmor": [760.0, 300.0, 60.0, 40.0], "crew": 3, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander", 1)], "turrets": [_t(["v_120", "v_coax_n"], FULL, [-8.5, 20.0], [40.0, 25.0], O_TANK, ["turret", "gun", "muzzle"], {"stab": true, "deck": [42.0, -5.0]}), cmd.call("v_m2")], "snd": "tankt", "cargo_size": 900})
	_add("spg", {"name": "Paladin't 155", "kind": "tracked", "side": E, "threat": "arty", "mass": 28000.0, "power": 330.0, "vmax": 15.5, "turn": 40.0, "armor": [22.0, 16.0, 14.0, 12.0], "crew": 2, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander", 1)], "turrets": [_t(["v_155"], FULL, [-3.0, 65.0], [14.0, 10.0], {"zooms": [2.0, 6.0], "arty": true, "shift": Vector3(-0.55, 0.62, 0.1)}), cmd.call("v_nsv")], "snd": "tank", "cargo_size": 1500})
	_add("spaag", {"scope_up": {"commander": Vector3(0, 0.38, 0)}, "name": "ZSU Spitter", "kind": "tracked", "side": E, "threat": "aa", "mass": 20500.0, "power": 210.0, "vmax": 14.0, "turn": 42.0, "armor": [15.0, 12.0, 9.0, 9.0], "crew": 2, "cook": "veh_big",
		"seats": [_s("driver", "seat_driver"), _s("gunner", "seat_gunner", 0), _s("commander", "seat_commander")], "turrets": [_t(["v_quad23"], FULL, [-4.0, 85.0], [75.0, 60.0], {"zooms": [1.0, 5.0], "aa": true, "rf": true}, ["turret", "gun", "muzzle"], {"stab": true, "barrels": 4})], "snd": "apc"})
	# ---------------------------------------------------------------- helicopters. rotor lift etc. derived from mass; agility 0..1
	_add("heli_light", {"shell": 0.35, "name": "Littler Bird", "kind": "heli", "side": W, "threat": "air", "mass": 1400.0, "vmax": 68.0, "agility": 1.0, "armor": [1.5, 1.0, 1.0, 1.0], "seats": [_s("driver", "seat_pilot", -1, true), _s("cargo", "seat_copilot", -1, true)] + _cargo(4, true, "seat_cargo_", true), "hide": ["armament"], "snd": "heli_light", "rotor": 8.4, "cargo_size": 200})
	_add("heli_light_armed", {"shell": 0.35, "name": "Littler Bird (armed)", "kind": "heli", "side": W, "threat": "air", "path": "res://assets/models/vehicles/heli_light.glb", "mass": 1500.0, "vmax": 66.0, "agility": 1.0, "armor": [1.5, 1.0, 1.0, 1.0], "seats": [_s("driver", "seat_pilot", -1, true), _s("cargo", "seat_copilot", -1, true)], "pilot_weapons": ["v_minigun", "v_hydra14"], "snd": "heli_light", "rotor": 8.4})
	var dgl := _t(["v_door_n"], [0.0, 180.0], [-60.0, 20.0], [90.0, 80.0], O_DAY, ["turret_l", "gun_l", "muzzle_l"], {"manual": true, "side": 1})
	var dgr := _t(["v_door_n"], [-180.0, 0.0], [-60.0, 20.0], [90.0, 80.0], O_DAY, ["turret_r", "gun_r", "muzzle_r"], {"manual": true, "side": -1})
	_add("heli_transport_west", {"tub": 9.0, "shell": 0.22, "name": "Blobhawk", "kind": "heli", "side": W, "threat": "air", "mass": 7500.0, "vmax": 76.0, "agility": 0.7, "armor": [3.0, 2.0, 2.0, 2.0], "crew": 1, "seats": [_s("driver", "seat_pilot", -1, true), _s("copilot", "seat_copilot", -1, true), _s("gunner", "seat_gunner_l", 0, true), _s("gunner", "seat_gunner_r", 1, true)] + _cargo(8, true), "turrets": [dgl, dgr], "snd": "heli_heavy", "rotor": 16.4, "cook": "veh_big", "cargo_size": 1000})
	var dgle := dgl.duplicate(true); dgle["weapons"] = ["v_door_r"]
	_add("heli_transport_east", {"tub": 9.0, "shell": 0.22, "name": "Mi-8 Hippo", "kind": "heli", "side": E, "threat": "air", "mass": 9500.0, "vmax": 66.0, "agility": 0.55, "armor": [3.0, 2.0, 2.0, 2.0], "seats": [_s("driver", "seat_pilot", -1, true), _s("copilot", "seat_copilot", -1, true), _s("gunner", "seat_gunner_l", 0, true)] + _cargo(12, true), "turrets": [dgle], "pilot_weapons": ["v_s8"], "snd": "heli_heavy", "rotor": 21.3, "cook": "veh_big", "cargo_size": 1500})
	_add("heli_attack_west", {"tub": 24.0, "shell": 0.12, "name": "AH-64 Apatchy", "kind": "heli", "side": W, "threat": "air", "mass": 7300.0, "vmax": 78.0, "agility": 0.8, "armor": [10.0, 9.0, 6.0, 5.0], "crew": 2, "seats": [_s("driver", "seat_pilot", -1, true), _s("gunner", "seat_gunner", 0, true)], "turrets": [_t(["v_m230", "v_hellfire"], [-90.0, 90.0], [-60.0, 11.0], [100.0, 80.0], O_AIR, ["turret", "gun", "muzzle"], {"stab": true, "laser": true})], "pilot_weapons": ["v_hydra"], "snd": "heli_heavy", "rotor": 14.6, "cook": "veh_big"})
	_add("heli_attack_east", {"tub": 24.0, "shell": 0.12, "name": "Mi-24 Hinder", "kind": "heli", "side": E, "threat": "air", "mass": 10500.0, "vmax": 85.0, "agility": 0.6, "armor": [12.0, 9.0, 6.0, 5.0], "crew": 2, "seats": [_s("driver", "seat_pilot", -1, true), _s("gunner", "seat_gunner", 0, true)] + _cargo(6, false), "turrets": [_t(["v_30hind", "v_agm"], [-60.0, 60.0], [-60.0, 20.0], [70.0, 60.0], O_AIR, ["turret", "gun", "muzzle"], {"stab": true, "laser": true})], "pilot_weapons": ["v_s8"], "snd": "heli_heavy", "rotor": 17.3, "cook": "veh_big"})
	# ---------------------------------------------------------------- planes: stall m/s, vmax, thrust m/s2, turn deg/s
	_add("jet_cas_west", {"tub": 38.0, "shell": 0.12, "name": "A-10 Warthogger", "kind": "plane", "side": W, "threat": "air", "mass": 14000.0, "vmax": 195.0, "stall": 58.0, "thrust": 7.5, "pitch_rate": 62.0, "roll_rate": 110.0, "armor": [10.0, 5.0, 4.0, 3.0], "seats": [_s("driver", "seat_pilot", -1, true)], "pilot_weapons": ["v_gau", "v_agm", "v_bombs"], "snd": "jet", "cook": "veh_big"})
	_add("jet_cas_east", {"tub": 34.0, "shell": 0.12, "name": "Su-25 Frogfeet", "kind": "plane", "side": E, "threat": "air", "mass": 14600.0, "vmax": 235.0, "stall": 62.0, "thrust": 8.5, "pitch_rate": 60.0, "roll_rate": 120.0, "armor": [10.0, 5.0, 4.0, 3.0], "seats": [_s("driver", "seat_pilot", -1, true)], "pilot_weapons": ["v_gsh", "v_s8", "v_bombs"], "snd": "jet", "cook": "veh_big"})
	_add("jet_fighter", {"shell": 0.2, "name": "MiGsy-29", "kind": "plane", "side": E, "threat": "air", "mass": 13500.0, "vmax": 390.0, "stall": 66.0, "thrust": 15.0, "pitch_rate": 85.0, "roll_rate": 190.0, "armor": [2.0, 1.5, 1.5, 1.5], "seats": [_s("driver", "seat_pilot", -1, true)], "pilot_weapons": ["v_gsh", "v_aim9"], "snd": "jet", "cook": "veh_big"})
	_add("plane_light", {"cabin": true, "name": "Cessnah", "kind": "plane", "side": V, "threat": "soft", "mass": 1100.0, "vmax": 62.0, "stall": 24.0, "thrust": 3.6, "pitch_rate": 55.0, "roll_rate": 75.0, "prop": true, "armor": [0.6, 0.5, 0.5, 0.5], "seats": [_s("driver", "seat_pilot", -1, true), _s("cargo", "seat_copilot", -1, true)] + _cargo(2, true), "snd": "prop"})
	# ---------------------------------------------------------------- statics
	var st := func(id: String, nm: String, side: int, wpn: Array, yaw: Array, pitch: Array, speed: Array, optic: Dictionary, extra := {}) -> void:
		var d := {"name": nm, "kind": "static", "side": side, "threat": "static", "mass": 120.0, "seats": [_s("gunner", "seat_gunner", 0, true, {"stand": true})], "turrets": [_t(wpn, yaw, pitch, speed, optic, ["turret", "gun", "muzzle"], {"manual": true})], "armor": [3.0, 1.0, 1.0, 1.0], "hp": 0.5, "cook": "", "cargo_size": 100}
		d.merge(extra, true); if d.has("eye"): d.turrets[0]["eye"] = d.eye
		_add(id, d)
	st.call("static_hmg", ".50 HMG tripod", W, ["v_m2"], FULL, [-20.0, 45.0], [80.0, 70.0], O_DAY)
	st.call("static_hmg_east", "12.7 mm HMG", E, ["v_nsv"], FULL, [-20.0, 60.0], [80.0, 70.0], O_DAY, {"armor": [8.0, 1.0, 1.0, 1.0]})
	st.call("static_gmg", "40 mm GMG tripod", W, ["v_mk19"], FULL, [-15.0, 45.0], [70.0, 60.0], O_DAY)
	st.call("static_at", "ATGM post", E, ["v_konkurs"], FULL, [-12.0, 25.0], [35.0, 25.0], {"zooms": [3.0, 9.0], "nv": true, "rf": true}, {"threat": "at", "eye": Vector3(-0.16, 0.20, 0.42)})
	st.call("static_mortar", "82 mm mortar", E, ["v_mortar"], FULL, [45.0, 85.0], [30.0, 20.0], {"zooms": [1.0, 3.0], "arty": true}, {"threat": "arty"})
	st.call("static_howitzer", "122 mm howitzer", E, ["v_122h"], FULL, [-5.0, 70.0], [14.0, 12.0], {"zooms": [2.0, 5.0], "arty": true}, {"threat": "arty", "armor": [6.0, 3.0, 2.0, 1.0], "hp": 0.8, "mass": 3200.0})
	st.call("static_aa", "ZU-23 twin AA", E, ["v_twin23"], FULL, [-5.0, 85.0], [90.0, 70.0], {"zooms": [1.0, 3.0], "aa": true}, {"threat": "aa", "hp": 0.7, "mass": 950.0, "seats": [_s("gunner", "seat_gunner", 0, true)], "turrets": [_t(["v_twin23"], FULL, [-5.0, 85.0], [90.0, 70.0], {"zooms": [1.0, 3.0], "aa": true}, ["turret", "gun", "muzzle"], {"manual": true, "barrels": 2})]})
	st.call("static_searchlight", "Searchlight", E, [], FULL, [-30.0, 60.0], [60.0, 50.0], {}, {"threat": "soft", "light": true})
