class_name Loadouts
## Who carries what. Values may be arrays (random pick).

const COMMON := {"item_bandage": 3, "item_tourniquet": 1}
const FACTIONS := {
	"west": {
		"side": C.Side.WEST, "palette": "west", "rifle": "carbine_556", "nade": "grenade_frag", "helmet": ["helmet_combat"], "vest": ["vest_light"], "face": ["", "", "goggles", "scarf"],
		"roles": {
			"leader": {"optic": "optic_4x", "under": "foregrip", "items": {"item_map": 1, "item_radio": 1, "item_binocular": 1, "grenade_smoke": 2}, "vest": ["vest_heavy"]},
			"rifleman": {"optic": ["optic_rds", "optic_holo"]}, "grenadier": {"optic": "optic_holo", "under": "ugl_40", "mags2": {"m_40": 8}},
			"autorifle": {"primary": "lmg_556", "optic": "optic_holo", "mags": 3, "vest": ["vest_heavy"], "pack": "pack_assault"}, "mg": {"primary": "gpmg_762", "optic": "optic_4x", "mags": 5, "vest": ["vest_heavy"], "pack": "pack_large"},
			"marksman": {"primary": "dmr_762", "optic": "optic_4x", "mags": 7}, "sniper": {"primary": "sniper_338", "optic": "optic_sniper", "mags": 8, "helmet": ["hat_boonie"], "vest": ["vest_chestrig"], "items": {"item_rangefinder": 1}},
			"at": {"launcher": "law_66", "optic": "optic_rds", "pack": "pack_rockets", "mags2": {"m_law": 2}}, "atgm": {"launcher": "atgm_launcher", "optic": "optic_rds", "pack": "pack_large", "mags2": {"m_spear": 1}}, "aa": {"launcher": "manpads", "optic": "optic_rds", "pack": "pack_large", "mags2": {"m_stinga": 1}},
			"medic": {"optic": "optic_rds", "pack": "pack_medic", "items": {"item_medkit": 1, "item_bandage": 10, "item_morphine": 4, "item_epinephrine": 4, "item_bloodbag": 3, "grenade_smoke": 3}}, "engineer": {"optic": "optic_rds", "pack": "pack_assault", "items": {"item_toolkit": 1, "satchel": 1, "item_wirecutter": 1}},
			"radio": {"optic": "optic_rds", "pack": "pack_radio", "items": {"item_radio": 1}}, "crew": {"primary": "smg_9", "helmet": ["helmet_light"], "vest": ["vest_crew"], "mags": 4}, "pilot": {"primary": "smg_9", "helmet": ["helmet_pilot"], "vest": ["vest_crew"], "mags": 3}, "jetpilot": {"primary": "", "handgun": "pistol_9", "helmet": ["helmet_jet"], "vest": ["vest_crew"], "pack": "parachute"},
		}},
	"east": {
		"side": C.Side.EAST, "palette": "east", "rifle": "ak_545", "nade": "grenade_frag_east", "helmet": ["helmet_6b", "helmet_6b", "helmet_ssh"], "vest": ["vest_east", "vest_east", "vest_rig_east"], "face": ["", "", "", "goggles", "moustache"],
		"roles": {
			"leader": {"optic": "optic_rds", "items": {"item_map": 1, "item_radio": 1, "item_binocular": 1, "grenade_smoke": 2}, "face": ["aviators", "moustache", ""]},
			"rifleman": {"optic": ["", "", "optic_rds"]}, "grenadier": {"under": "ugl_40", "mags2": {"m_40": 8}}, "autorifle": {"primary": "pkm_762", "mags": 4, "vest": ["vest_east"], "pack": "pack_large"}, "mg": {"primary": "pkm_762", "mags": 5, "vest": ["vest_east"], "pack": "pack_large"},
			"marksman": {"primary": "svd_762", "optic": "optic_pso", "mags": 9}, "sniper": {"primary": "svd_762", "optic": "optic_pso", "mags": 10, "helmet": ["hat_boonie"], "vest": ["vest_rig_east"], "items": {"item_rangefinder": 1}},
			"at": {"launcher": "rpg7", "mags2": {"m_pg7": 2, "m_og7": 1}, "pack": "pack_rockets"}, "atgm": {"launcher": "rpg7", "mags2": {"m_pg7": 3}, "pack": "pack_rockets"}, "aa": {"launcher": "manpads", "pack": "pack_large", "mags2": {"m_stinga": 1}},
			"medic": {"pack": "pack_medic", "items": {"item_medkit": 1, "item_bandage": 10, "item_morphine": 4, "item_epinephrine": 4, "item_bloodbag": 3, "grenade_smoke": 3}}, "engineer": {"pack": "pack_assault", "items": {"item_toolkit": 1, "satchel": 1, "mine_at": 1}},
			"radio": {"pack": "pack_radio", "items": {"item_radio": 1}}, "crew": {"primary": "aks_short", "helmet": ["helmet_tanker"], "vest": ["vest_crew"], "mags": 4}, "pilot": {"primary": "aks_short", "helmet": ["helmet_pilot"], "vest": ["vest_crew"], "mags": 3}, "jetpilot": {"primary": "", "handgun": "pistol_pm", "helmet": ["helmet_jet"], "vest": ["vest_crew"], "pack": "parachute"},
			"officer": {"primary": "aks_short", "helmet": ["hat_beret"], "face": ["aviators", "cigar"], "vest": ["vest_crew"], "handgun": "pistol_pm", "items": {"item_map": 1, "item_documents": 1, "item_radio": 1}},
			"specops": {"primary": "aks_short", "optic": "optic_holo", "muzzle": "suppressor_rifle", "helmet": ["helmet_heavy"], "vest": ["vest_heavy"], "face": ["scarf"], "nvg": true},
		}},
	"guer": {
		"side": C.Side.GUER, "palette": "guer", "rifle": "akm_762", "nade": "grenade_frag_east", "helmet": ["hat_beanie", "hat_flatcap", "hat_boonie", "helmet_ssh", "hat_ushanka", ""], "vest": ["vest_chestrig", "vest_rig_east", ""], "face": ["", "scarf", "moustache", "cigar"],
		"roles": {
			"leader": {"optic": "", "items": {"item_map": 1, "item_radio": 1, "item_binocular": 1}, "helmet": ["hat_beret"]}, "rifleman": {}, "grenadier": {"under": "ugl_40", "mags2": {"m_40": 5}}, "autorifle": {"primary": "pkm_762", "mags": 3, "pack": "pack_large"}, "mg": {"primary": "pkm_762", "mags": 3, "pack": "pack_large"},
			"marksman": {"primary": "svd_762", "optic": "optic_pso", "mags": 7}, "at": {"launcher": "rpg7", "mags2": {"m_pg7": 2}, "pack": "pack_rockets"}, "medic": {"pack": "pack_medic", "items": {"item_medkit": 1, "item_bandage": 8, "item_morphine": 2, "item_epinephrine": 2}}, "engineer": {"pack": "pack_small", "items": {"item_toolkit": 1, "mine_at": 1, "satchel": 1}}, "crew": {"primary": "aks_short", "mags": 3}, "pilot": {"primary": "aks_short", "mags": 2},
		}},
	"guard": {
		"side": C.Side.EAST, "palette": "guard", "rifle": "smg_9", "nade": "", "helmet": ["hat_guard", "hat_guard", "helmet_light"], "vest": ["vest_guard", "belt_guard"], "face": ["", "moustache", "aviators"],
		"roles": {"rifleman": {"mags": 2}, "shotgun": {"primary": "shotgun_12", "mags": 3}, "pistol": {"primary": "", "handgun": "pistol_pm", "hmags": 3}, "leader": {"primary": "aks_short", "mags": 3, "handgun": "pistol_pm", "items": {"item_keys": 1, "item_radio": 1}, "face": ["aviators"]}}},
	"prisoner": {
		"side": C.Side.WEST, "palette": "prisoner", "rifle": "", "nade": "", "helmet": [""], "vest": [""], "face": [""], "roles": {"prisoner": {"items": {}}}},
	"civ": {
		"side": C.Side.CIV, "palette": "civ", "rifle": "", "nade": "", "helmet": ["hat_flatcap", "hat_straw", "hat_beanie", "", ""], "vest": [""], "face": ["", "", "moustache"], "roles": {"civilian": {"items": {}}}},
}

## Group templates: role lists.
const GROUPS := {
	"patrol": ["leader", "rifleman", "rifleman", "autorifle"],
	"fireteam": ["leader", "autorifle", "grenadier", "rifleman"],
	"squad": ["leader", "autorifle", "grenadier", "rifleman", "medic", "at", "marksman", "rifleman"],
	"at_team": ["leader", "at", "at", "rifleman"],
	"aa_team": ["leader", "aa", "aa", "rifleman"],
	"mg_team": ["leader", "mg", "mg", "rifleman"],
	"sniper_team": ["sniper", "marksman"],
	"weapons_squad": ["leader", "mg", "at", "atgm", "medic", "rifleman", "mg", "rifleman"],
	"engineers": ["leader", "engineer", "engineer", "rifleman"],
	"guards": ["leader", "rifleman", "shotgun", "pistol"],
	"crew3": ["crew", "crew", "crew"], "crew2": ["crew", "crew"], "pilots": ["pilot", "pilot"],
	"specops": ["specops", "specops", "specops", "specops"],
}
const FIRST: Array[String] = ["Gloop", "Wobble", "Pip", "Dollop", "Squish", "Boris", "Blobby", "Jiggles", "Plop", "Gunther", "Splat", "Mungo", "Bubba", "Yuri", "Dribble", "Igor", "Chunk", "Smudge", "Bogdan", "Fudge", "Gus", "Pavel", "Globert", "Squelch", "Tibor", "Noodle", "Dimitri", "Pudge", "Oozwald", "Vlad"]
const LAST: Array[String] = ["Wobblov", "Gloopski", "Squishin", "Blobanov", "Jellyvich", "Plopov", "McGoo", "Dripson", "Bouncer", "Splatnik", "Gelatine", "Puddleby", "Oozarov", "Blancmange", "Custardin", "Slimov", "Gummson", "Mushkin", "Globstein", "Trifle"]

const ROLE_NAMES := {"leader": "Leader", "rifleman": "Rifleman", "grenadier": "Grenadier", "autorifle": "Light machine gunner", "mg": "Machine gunner", "marksman": "Marksman", "sniper": "Sniper", "at": "Rocket man", "atgm": "Missile man", "aa": "Air defence", "medic": "Medic", "engineer": "Engineer", "radio": "Radio operator", "crew": "Vehicle crew", "pilot": "Helicopter pilot", "jetpilot": "Jet pilot", "officer": "Officer", "specops": "Special forces", "shotgun": "Guard with shotgun", "pistol": "Guard with pistol", "prisoner": "Prisoner", "civilian": "Civilian"}
static func role_name(r: String) -> String: return ROLE_NAMES.get(r, r.capitalize())

static func random_name() -> String:
	return FIRST.pick_random() + " " + LAST.pick_random()

static func _pick(v: Variant) -> String:
	if v is Array: return v.pick_random() if not v.is_empty() else ""
	return v if v != null else ""

## Fill a soldier's inventory for faction/role.
static func equip(s: Soldier, faction: String, role: String) -> void:
	var f: Dictionary = FACTIONS[faction]; var r: Dictionary = f.roles.get(role, f.roles.values()[0]); var inv := s.inv
	inv.clear()
	inv.helmet = _pick(r.get("helmet", f.helmet)); inv.vest = _pick(r.get("vest", f.vest)); inv.face = _pick(r.get("face", f.face)); inv.backpack = r.get("pack", "")
	if inv.face == "goggles" and inv.helmet in ["helmet_pilot", "helmet_jet", "helmet_heavy", "helmet_6b"]: inv.face = ""
	var prim: String = r.get("primary", f.rifle)
	if prim != "":
		var w := Firearm.new(prim); inv.primary = w; var opt := _pick(r.get("optic", ""))
		for a: String in [opt, r.get("under", ""), r.get("muzzle", "")]:
			if a != "": w.attach(a)
		var m: String = w.def.mags[0]; w.load_mag(m); inv.add(m, int(r.get("mags", 8)))
	if r.get("launcher", "") != "":
		var l := Firearm.new(r.launcher); inv.launcher = l; l.load_mag(l.def.mags[0])
	var hg: String = r.get("handgun", "pistol_9" if (faction == "west" and role in ["leader", "sniper", "marksman", "medic", "mg"]) else ("pistol_pm" if faction == "east" and role in ["leader", "sniper", "mg"] else ""))
	if hg != "":
		var h := Firearm.new(hg); inv.handgun = h; h.load_mag(h.def.mags[0]); inv.add(h.def.mags[0], int(r.get("hmags", 2)))
	if faction not in ["prisoner", "civ"]:
		for k: String in COMMON: inv.add(k, COMMON[k])
		if f.nade != "" and role not in ["crew", "pilot", "jetpilot"]: inv.add(f.nade, 2)
	var mg2: Dictionary = r.get("mags2", {}); for k: String in mg2: inv.add(k, mg2[k])
	var it: Dictionary = r.get("items", {}); for k: String in it: inv.add(k, it[k])
	if r.get("nvg", false): inv.nvg = true
	s.role = role; s.faction = faction; s.palette = f.palette; s.side = f.side
	s.select_best_weapon()
