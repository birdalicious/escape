class_name Sandbox
extends GameMode
## Free play: a park full of vehicles, a firing range, an armoury, and a menu (F6) that makes anything appear.

const ROWS := [["quad", "car_hatch", "car_pickup", "car_pickup_hmg", "jeep", "jeep_hmg", "mrap", "mrap_hmg", "mrap_gmg"], ["truck_transport", "truck_open", "truck_ammo", "truck_fuel", "truck_repair", "truck_mlrs", "apc_wheeled", "apc_wheeled_west"], ["ifv_east", "ifv_west", "tank_east", "tank_west", "spg", "spaag"]]
const HELIS := ["heli_light", "heli_light_armed", "heli_transport_west", "heli_transport_east", "heli_attack_west", "heli_attack_east"]
const PLANES := ["plane_light", "jet_cas_west", "jet_cas_east", "jet_fighter"]
const STATICS := ["static_hmg", "static_hmg_east", "static_gmg", "static_at", "static_aa", "static_mortar", "static_howitzer", "static_searchlight"]
const FITS := {"car": ["jeep", "jeep_hmg", "car_pickup_hmg", "quad", "car_pickup"], "truck": ["truck_transport", "truck_ammo", "truck_fuel", "truck_repair", "truck_open", "truck_mlrs"], "mrap": ["mrap_hmg", "mrap_gmg", "mrap"], "apc": ["apc_wheeled_west", "ifv_west", "apc_wheeled", "ifv_east"], "tank": ["tank_west", "tank_east"], "spg": ["spg", "truck_mlrs"], "aa": ["spaag"], "heli": ["heli_transport_west", "heli_attack_west", "heli_light_armed", "heli_light", "heli_attack_east", "heli_transport_east"], "plane": ["plane_light"], "jet": ["jet_cas_west", "jet_fighter", "jet_cas_east"]}
## Crates of the armoury: title, box, what goes in.
const ARMOURY := [["Rifles", "weapons"], ["Machine guns and sniper rifles", "weapons"], ["Pistols and close work", "weapons"], ["Launchers", "launchers"], ["Magazines", "ammo"], ["Rockets and missiles", "launchers"], ["Sights and parts", "supply"], ["Grenades and explosives", "ammo"], ["Medical", "medical"], ["Helmets and hats", "supply"], ["Vests", "supply"], ["Backpacks", "supply"], ["Tools", "supply"]]
const BATTLES := Maker.BATTLES

var start := Vector3.ZERO; var start_yaw := 0.0; var pads: Array[Vector3] = []
var waves: Dictionary: get = _waves
var made: Array[Node3D]: get = _made
var showers: Array: get = _showers
func _waves() -> Dictionary: return maker.waves
func _made() -> Array[Node3D]: return maker.made
func _showers() -> Array: return maker.showers

func begin(w: World, o: Dictionary) -> void:
	super(w, o); faction = o.get("faction", "west"); var big := w.location("base_major_0")
	if big.is_empty() and w.data.size > 3000.0: for k: String in ["base_major", "base_minor", "airfield", "depot_vehicle", "town"]: if big.is_empty() and not w.locations_of(k).is_empty(): big = w.locations_of(k)[0]      # an imported map need not have a big base
	if big.is_empty(): _proving_ground()
	else: _big_map(big)
	var s := enter(faction, role, start, start_yaw); s.inv.add("item_gps", 1); s.inv.nvg = true; pc.hud.banner("The Sandbox", "%s: menu     %s: Zeus" % [Game.key_name("sandbox_menu"), Game.key_name("zeus")], "crate", UIKit.ACCENT, 7.0)

# ================================================================ building the playground
func _put(id: String, p: Vector3, yaw: float, pal := "") -> Vehicle:
	var v := world.spawn_vehicle(id, world.ground(p), yaw, pal); v.parked = true; _sign(v.def.name, v.global_position + Vector3(0, v.box.size.y + 1.0, 0)); return v

func _sign(t: String, p: Vector3, size := 42) -> void:
	if Game.headless: return
	var l := Label3D.new(); l.text = t; l.font = UIKit.head2(); l.font_size = size; l.outline_size = 12; l.pixel_size = 0.0055; l.billboard = BaseMaterial3D.BILLBOARD_ENABLED; l.modulate = UIKit.PAPER; l.outline_modulate = Color(0.05, 0.06, 0.04, 0.9); l.visibility_range_end = 55.0; l.visibility_range_end_margin = 8.0; l.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF; world.add_child(l); l.global_position = p

func _proving_ground() -> void:
	start = world.ground(Vector3(0, 0, 64)); start_yaw = -PI / 2; var z := -24.0
	for row: Array in ROWS:
		for i in row.size(): _put(row[i], Vector3(18 + i * 10.5, 0, z), PI)
		z -= 22.0
	for i in HELIS.size(): _put(HELIS[i], Vector3(-28 - i * 27, 0, -62), PI)
	for i in PLANES.size(): _put(PLANES[i], Vector3(-150 + i * 44, 0, -190), 0.0)
	for i in STATICS.size(): _put(STATICS[i], Vector3(-62, 0, 50 + i * 8.5), PI / 2)
	for q: Array in [[-250, 70, "wreck_car"], [-320, 88, "wreck_truck"], [-400, 72, "wreck_car"], [-520, 96, "wreck_truck"]]: _prop(q[2], Vector3(q[0], 0, q[1]), randf() * TAU)
	_range(Vector3(12, 0, 60)); _armoury(Vector3(-10, 0, 46), Vector3(0, 0, 2.6), -PI / 2); pads = [Vector3(0, 14, 0), Vector3(-100, 14, -190)]

func _prop(n: String, p: Vector3, yaw: float) -> void:
	var b := StaticBody3D.new(); var m := DB.model("res://assets/models/props/%s.glb" % n, "civ"); b.add_child(m); b.set_meta("mat", "metal"); b.collision_layer = C.L_WORLD; b.collision_mask = 0
	for q in MatLib.find_meshes(m): if String(q.name).begins_with("col_"): var cs := CollisionShape3D.new(); cs.shape = q.mesh.create_trimesh_shape(); cs.transform = C.rel_xform(q, m); b.add_child(cs); q.visible = false
	world.add_child(b); b.global_transform = Transform3D(Basis(Vector3.UP, yaw), world.ground(p))

## Targets on a line to the east of `o`, from pistol distance to far away.
func _range(o: Vector3) -> void:
	var i := 0
	for d: float in [10.0, 25.0, 50.0, 75.0, 100.0, 150.0, 200.0, 300.0, 400.0, 600.0]:
		for k in 3: RangeTarget.create(["human", "bull", "steel"][k] if d <= 100.0 else ["human", "steel", "human"][k], world.ground(o + Vector3(d, 0, -8.0 + k * 9.0 + (i % 3) * 2.6)), PI / 2)
		_sign("%d m" % int(d), world.ground(o + Vector3(d, 0, -13.0)) + Vector3(0, 2.6, 0), 64); i += 1

func _armoury(p: Vector3, step: Vector3, yaw: float) -> void:
	for i in ARMOURY.size():
		var c := Crate.create(ARMOURY[i][1], world.ground(p + step * i), yaw, "west"); c.cargo.title = ARMOURY[i][0]; _sign(ARMOURY[i][0], c.global_position + Vector3(0, 1.25, 0), 30)
		for id: String in _stock(i): c.cargo.add_item(id, 40 if DB.MAGS.has(id) and DB.MAGS[id][1] < 100 else (12 if DB.ITEMS.has(id) else 3))

static func _stock(i: int) -> Array:
	var o := []
	match i:
		0, 1, 2, 3:
			for id: String in DB.WEAPONS:
				var d: Dictionary = DB.WEAPONS[id]; if not d.has("slot"): continue
				var g := 3 if d.slot == "launcher" else (2 if d.slot == "handgun" or id in ["smg_9", "shotgun_12", "aks_short"] else (1 if d.get("belt", false) or d.get("bipod", false) or id in ["svd_762", "dmr_762", "sniper_338", "amr_50"] else 0))
				if g == i: o.append(id)
		4, 5: for id: String in DB.MAGS: if (id in ["m_pg7", "m_og7", "m_spear", "m_stinga", "m_law"]) == (i == 5): o.append(id)
		6: o = DB.ATTACH.keys()
		7: for id: String in DB.ITEMS: if DB.ITEMS[id].has("throw") or id in ["satchel", "mine_at", "mine_ap", "claymore"]: o.append(id)
		8: o = ["item_bandage", "item_tourniquet", "item_morphine", "item_epinephrine", "item_bloodbag", "item_medkit"]
		9: for id: String in DB.GEAR: if DB.GEAR[id].slot in ["helmet", "face"]: o.append(id)
		10: for id: String in DB.GEAR: if DB.GEAR[id].slot == "vest": o.append(id)
		11: for id: String in DB.GEAR: if DB.GEAR[id].slot == "backpack": o.append(id)
		12: o = ["item_toolkit", "item_wirecutter", "item_binocular", "item_rangefinder", "item_map", "item_gps", "item_compass", "item_radio", "nvg"]
	return o

## Start inside the big base, with every kind of parking place filled.
func _big_map(b: Dictionary) -> void:
	var sp: Array = b.slots.spawn; var g: Array = sp[0] if not sp.is_empty() else [b.x, b.z]; start = world.ground(Vector3(g[0], 0, g[1])); start_yaw = deg_to_rad(b.yaw); var n := {}; pads.append(Vector3(b.x, b.y, b.z))
	for l: Dictionary in world.locations:
		if l.kind not in ["base_major", "airfield"] and l.id != b.id: continue
		for s: Dictionary in l.slots.get("park", []):
			var list: Array = FITS.get(s.cls, []); if list.is_empty(): continue
			var k: int = n.get(s.cls, 0); n[s.cls] = k + 1; _put(list[k % list.size()], Vector3(s.x, s.y, s.z), deg_to_rad(s.yaw), "west")
		if l.kind == "base_major" or l.id == b.id and l.kind != "town": for s: Dictionary in l.slots.get("static", []): _put(s.type, Vector3(s.x, s.y, s.z), deg_to_rad(s.yaw), "west")
		if l.kind == "airfield" and l.slots.has("runway"): pads.append(Vector3(l.x, l.y, l.z)); marks.append({"pos": Vector3(l.x, l.y, l.z), "icon": "plane", "label": "Aircraft", "col": Color(0.15, 0.30, 0.6), "min_zoom": 0.05})
	marks.append({"pos": start, "icon": "flag", "label": "Start", "col": Color(0.15, 0.45, 0.2)}); var side := C.dir_from(start_yaw + PI / 2, 0.0); _armoury(start + side * 9.0 - C.dir_from(start_yaw, 0.0) * 4.0, C.dir_from(start_yaw, 0.0) * 2.6, start_yaw - PI / 2)

# ================================================================ making things appear (maker.gd does the work)
func add_vehicle(id: String, pal := "", crew := "", inside := false, flying := false) -> Vehicle: return maker.add_vehicle(id, pal, crew, inside, flying)
func add_group(fac: String, template: Variant, order: String, dist: float) -> AIGroup: return maker.add_group(fac, template, order, dist)
func fight(kind: String, c := Vector3.INF) -> void: maker.fight(kind, c)
func teleport(p: Vector3) -> void: maker.teleport(p)
func clean_up(everything := false) -> void: maker.clean_up(everything)
static func launch(v: Vehicle, yaw: float, sp := 0.0) -> void: Maker.launch(v, yaw, sp)

# ================================================================ hooks and housekeeping
func pause_actions() -> Array: return super() + [["Back to the start", go_home, "flag"]]
func shows_site(_l: Dictionary) -> bool: return true
func service_at(p: Vector3, _what: String) -> bool:
	for q in pads: if C.flat(p - q).length() < 45.0: return true
	return false

func map_actions(p: Vector3) -> Array:
	return [["Teleport here", func() -> void: pc.close_screen(); teleport(p)], ["Air strike here", func() -> void: fight("airstrike", p)], ["Mortars here", func() -> void: fight("mortars", p)], ["Battle here", func() -> void: fight("battle", p)], ["Enemy squad here", func() -> void: maker.put_group(maker.foe(), "squad", maker.open(p), randf() * TAU)]]

func go_home() -> void:
	if pc.s and pc.s.vehicle: pc.s.leave_vehicle(true)
	teleport(start)

func respawn_hint() -> String: return "%s: get back up" % Game.key_name("jump")
func on_respawn_key() -> void:
	var p := pc.s.global_position if pc.s else start; var near := world.ai.nearest_foe(pc.s.side, p, 120.0) != null; enter(faction, role, maker.open(p) if not near else start, start_yaw)

## In here a uniform also decides whose side you are on.
func respawn_as(f: String, r: String) -> void:
	faction = f; role = r; var s := pc.s
	if s == null or s.dead: enter(f, r, start, start_yaw); return
	super(f, r); s.side = Loadouts.FACTIONS[f].side
