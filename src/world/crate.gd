class_name Crate
extends StaticBody3D
## Something to loot: ammunition boxes, weapon crates, medical chests or a pile of dropped gear.

const LOOK := {"ammo": "crate_ammo", "weapons": "crate_weapons", "launchers": "crate_launchers", "medical": "crate_medical", "supply": "crate_supply"}
var kind := "pile"; var cargo := Cargo.new(); var lid: Node3D; var opened := false; var _models: Node3D; var _t := 0.0; var palette := "east"

static func create(k: String, p: Vector3, yaw := 0.0, pal := "east") -> Crate:
	var c := Crate.new(); c.kind = k; c.palette = pal; c.collision_layer = C.L_ITEM; c.collision_mask = 0; c.cargo.title = {"ammo": "Ammunition box", "weapons": "Weapon crate", "launchers": "Launcher crate", "medical": "Medical chest", "supply": "Supply crate"}.get(k, "On the ground"); var size := Vector3(0.9, 0.4, 0.5)
	if LOOK.has(k):
		var m := DB.model("res://assets/models/props/%s.glb" % LOOK[k], pal); c.add_child(m); c.lid = C.find(m, "lid"); var ab := AABB(); var first := true
		for mi in MatLib.find_meshes(m): var b := C.rel_xform(mi, m) * mi.get_aabb(); ab = b if first else ab.merge(b); first = false
		if not first: size = ab.size
		var cs := CollisionShape3D.new(); var bs := BoxShape3D.new(); bs.size = size; cs.shape = bs; cs.position.y = size.y * 0.5; c.add_child(cs)
	else: c.collision_layer = 0; c._models = Node3D.new(); c.add_child(c._models); c.cargo.changed.connect(c._rebuild)
	c.set_meta("mat", "wood"); Game.world.add_child(c); c.global_transform = Transform3D(Basis(Vector3.UP, yaw), p); Game.world.crates.append(c); c.set_process(false); return c

func _exit_tree() -> void:
	if is_instance_valid(Game.world): Game.world.crates.erase(self)

## The loose pile next to `p` (a new one when there is none within reach).
static func pile_at(p: Vector3) -> Crate:
	for c in Game.world.crates: if is_instance_valid(c) and c is Crate and c.kind == "pile" and c.global_position.distance_to(p) < 1.6: return c
	return create("pile", Game.world.drop(p), randf() * TAU)

func _rebuild() -> void:
	for n in _models.get_children(): n.queue_free()
	if cargo.is_empty(): get_tree().create_timer(0.1).timeout.connect(func() -> void: if cargo.is_empty(): queue_free()); return
	if Game.headless: return
	for i in mini(cargo.stuff.size(), 6):
		var s := cargo.stuff[i]; var n: Node3D = SoldierRig.build_weapon(s.ref, palette) if s.kind == "weapon" else DB.model(DB.item_model(s.id), palette); _models.add_child(n); var a := i * 2.4; var r := 0.0 if i == 0 else 0.28 + i * 0.05
		n.transform = Transform3D(Basis(Vector3.UP, a) * (Basis(Vector3.BACK, PI * 0.5) if s.kind == "weapon" else Basis()), Vector3(cos(a) * r, 0.05 if s.kind == "weapon" else 0.0, sin(a) * r))

func open_lid(on: bool) -> void:
	if lid == null or opened == on: return
	opened = on; Sfx.at("crate_open", global_position, -4.0); set_process(true)

func _process(dt: float) -> void:
	_t = move_toward(_t, 1.0 if opened else 0.0, dt * 2.5); lid.rotation.x = smoothstep(0.0, 1.0, _t) * 1.75
	if _t == (1.0 if opened else 0.0): set_process(false)

func fill(preset: String, faction := "east") -> Crate:
	var f: Dictionary = Loadouts.FACTIONS[faction]; var rifle: String = f.rifle if f.rifle != "" else "ak_545"; var mag: String = DB.WEAPONS[rifle].mags[0]; var west := faction == "west"
	match preset:
		"ammo": cargo.add_item(mag, 24); cargo.add_item("m_556b" if west else "m_762rb", 4); cargo.add_item("m_9s", 6); cargo.add_item("m_762n" if west else "m_762r", 8); cargo.add_item("m_40", 10); cargo.add_item(f.nade if f.nade != "" else "grenade_frag", 6); cargo.add_item("grenade_smoke", 6)
		"weapons":
			for w: String in ([rifle, rifle, "lmg_556", "dmr_762", "gpmg_762"] if west else [rifle, rifle, "akm_762", "pkm_762", "svd_762"]): var g := Firearm.new(w); g.load_mag(g.def.mags[0]); cargo.add_weapon(g); cargo.add_item(g.def.mags[0], 5 if g.def.get("belt", false) else 6)
			for a: String in ["optic_rds", "optic_holo", "optic_4x", "suppressor_rifle", "foregrip", "bipod", "flashlight"]: cargo.add_item(a, 1)
		"launchers":
			if west: cargo.add_item("law_66", 3); cargo.add_item("atgm_launcher", 1); cargo.add_item("m_spear", 2)
			else: cargo.add_item("rpg7", 2); cargo.add_item("m_pg7", 6); cargo.add_item("m_og7", 3)
			cargo.add_item("manpads", 1); cargo.add_item("m_stinga", 2); cargo.add_item("satchel", 2); cargo.add_item("mine_at", 2); cargo.add_item("pack_rockets", 1)
		"medical": cargo.add_item("item_bandage", 20); cargo.add_item("item_tourniquet", 6); cargo.add_item("item_morphine", 8); cargo.add_item("item_epinephrine", 8); cargo.add_item("item_bloodbag", 6); cargo.add_item("item_medkit", 2); cargo.add_item("pack_medic", 1)
		"supply": cargo.add_item("item_toolkit", 1); cargo.add_item("item_wirecutter", 1); cargo.add_item("item_binocular", 1); cargo.add_item("item_map", 1); cargo.add_item("item_gps", 1); cargo.add_item("nvg", 1); cargo.add_item("vest_heavy" if west else "vest_east", 2); cargo.add_item("helmet_combat" if west else "helmet_6b", 2); cargo.add_item("pack_assault", 1); cargo.add_item("item_mre", 4)
	return self
