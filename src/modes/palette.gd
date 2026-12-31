class_name Palette
## What can be made to appear, with the names people see: used by the Zeus screen, the sandbox menu and the picture tool.

const SIDES := [["west", "West"], ["east", "East"], ["guer", "Rebels"], ["guard", "Guards"], ["civ", "Civilians"]]
const SIDE_COL := [Color("5aa7ff"), Color("ff6a4d"), Color("7ddc6a"), Color("d8d8d8")]
const GROUPS := [["patrol", "Patrol"], ["fireteam", "Fire team"], ["squad", "Rifle squad"], ["at_team", "Tank hunters"], ["aa_team", "Air defence team"], ["mg_team", "Machine gun team"], ["sniper_team", "Sniper pair"], ["weapons_squad", "Weapons squad"], ["engineers", "Engineers"], ["specops", "Special forces"], ["guards", "Prison guards"]]
## Vehicles with men on board, ready to go: name, vehicle for west, east and the rest, men in the back.
const COLUMNS := [
	["Trucked squad", {"west": "truck_transport", "east": "truck_transport", "": "truck_open"}, "squad"], ["Armoured squad", {"west": "apc_wheeled_west", "east": "apc_wheeled", "": "apc_wheeled"}, "squad"], ["Infantry fighting vehicle", {"west": "ifv_west", "east": "ifv_east", "": "ifv_east"}, "fireteam"],
	["Gun car", {"west": "mrap_hmg", "east": "jeep_hmg", "": "car_pickup_hmg"}, ""], ["Tank", {"west": "tank_west", "east": "tank_east", "": "tank_east"}, ""], ["Transport helicopter", {"west": "heli_transport_west", "east": "heli_transport_east", "": "heli_light"}, "squad"], ["Gunship", {"west": "heli_attack_west", "east": "heli_attack_east", "": "heli_light_armed"}, ""],
	["Attack jet", {"west": "jet_cas_west", "east": "jet_cas_east", "": "jet_fighter"}, ""], ["Mortar", {"": "static_mortar"}, ""], ["Howitzer", {"": "static_howitzer"}, ""], ["Rocket artillery", {"": "truck_mlrs"}, ""], ["Air defence", {"": "spaag"}, ""]]
const VEHICLES := {"All": [], "Cars": ["wheeled:soft", "wheeled:light"], "Trucks": ["truck"], "Armour": ["wheeled:apc", "tracked:apc", "tracked:ifv", "tracked:mbt", "tracked:aa"], "Artillery": ["tracked:arty", "wheeled:arty"], "Helicopters": ["heli"], "Planes": ["plane"], "Guns": ["static"]}
const CRATES := [["ammo", "Ammunition"], ["weapons", "Weapons"], ["launchers", "Rocket launchers"], ["medical", "Medical chest"], ["supply", "Supplies"], ["everything", "One of everything"]]
const MINES := [["mine_at", "Anti-tank mine"], ["mine_ap", "Anti-person mine"], ["claymore", "Claymore"], ["satchel", "Satchel charge"]]
const TARGETS := [["human", "Pop-up target"], ["bull", "Bullseye"], ["steel", "Steel plate"]]
const THINGS := {
	"Cover": [["sandbag_wall", "Sandbag wall"], ["sandbag_short", "Short sandbag wall"], ["sandbag_corner", "Sandbag corner"], ["sandbag_nest", "Sandbag nest"], ["sandbag_ring", "Mortar pit"], ["hbarrier_1", "Earth barrier"], ["hbarrier_3", "Three earth barriers"], ["hbarrier_5", "Five earth barriers"], ["jersey", "Concrete barrier"], ["wall_concrete", "Concrete wall"], ["hedgehog", "Tank trap"], ["razorwire", "Razor wire"], ["camo_net", "Camouflage net"], ["bunker_small", "Small bunker"], ["bunker_large", "Big bunker"], ["guard_tower", "Guard tower"], ["checkpoint_booth", "Checkpoint booth"], ["boom_gate", "Boom gate"], ["fence_chainlink", "Chain-link fence"], ["gate_chainlink", "Chain-link gate"]],
	"Buildings": [["tent_small", "Small tent"], ["tent_large", "Big tent"], ["barracks", "Barracks"], ["hq_building", "Headquarters"], ["comm_building", "Radio building"], ["ammo_bunker", "Ammunition bunker"], ["aircraft_shelter", "Aircraft shelter"], ["hangar", "Hangar"], ["helipad", "Helicopter pad"], ["control_tower", "Control tower"], ["radar", "Radar"], ["radio_mast", "Radio mast"], ["fuel_station", "Petrol station"], ["fuel_tank", "Fuel tank"], ["house_a", "Small house"], ["house_b", "House"], ["house_c", "Big house"], ["house_d", "Farm house"], ["cottage", "Cottage"], ["barn", "Barn"], ["shed", "Shed"], ["garage", "Garage"], ["shop", "Shop"], ["apartment", "Block of flats"], ["office", "Office block"], ["warehouse", "Warehouse"], ["factory_hall", "Factory hall"], ["church", "Church"], ["water_tower", "Water tower"], ["silo", "Silo"], ["chimney", "Chimney"], ["castle_ruin", "Castle ruin"], ["ruin_house", "Ruined house"], ["prison_block", "Cell block"], ["prison_tower", "Prison tower"], ["prison_wall", "Prison wall"], ["prison_gate", "Prison gate"]],
	"Odds and ends": [["barrel", "Barrel"], ["barrel_red", "Red barrel"], ["container", "Container"], ["container_open", "Open container"], ["pallet_stack", "Pallets"], ["cable_reel", "Cable reel"], ["concrete_pipe", "Concrete pipe"], ["cinder_stack", "Cinder blocks"], ["tyre_stack", "Tyres"], ["wood_pile", "Wood pile"], ["hay_bale", "Round hay bale"], ["hay_square", "Hay bale"], ["campfire", "Campfire"], ["generator", "Generator"], ["dumpster", "Skip"], ["cone", "Traffic cone"], ["lamp_post", "Street lamp"], ["flagpole", "Flag"], ["wreck_car", "Car wreck"], ["wreck_truck", "Truck wreck"], ["rubble_large", "Big heap of rubble"], ["rubble_small", "Rubble"], ["map_board", "Map board"], ["table", "Table"], ["chair", "Chair"], ["bench", "Bench"], ["toilet", "Toilet"], ["bus_stop", "Bus stop"], ["boat_row", "Rowing boat"], ["well", "Well"], ["grave", "Gravestone"], ["wheelbarrow", "Wheelbarrow"]]}
## Fire from far away and other wonders: id, name, what it does, icon.
const FIRE := [
	["mortar", "Mortar salvo", "Twelve 82 mm bombs", "mortar"], ["howitzer", "Howitzer salvo", "Eight 155 mm shells", "artillery"], ["rockets", "Rocket barrage", "Twenty 122 mm rockets", "explosive"], ["bomb", "One bomb", "250 kg from high up", "explosive"],
	["airstrike", "Air strike", "An attack jet for two minutes", "plane"], ["gunship", "Gunship", "A helicopter for four minutes", "heli"], ["smoke", "Smoke screen", "White and thick, one minute", "smoke"], ["flare", "Light flare", "Hangs in the sky for a while", "bulb"], ["bolt", "Thunderbolt", "Out of the blue", "flares"]]
const BANGS := [["frag", "Hand grenade"], ["he_40", "40 mm grenade"], ["he_23", "23 mm shell"], ["he_30", "30 mm shell"], ["heat_s", "RPG-7 / LAW"], ["he_rpg", "RPG HE rocket"], ["heat_l", "Heavy AT missile"], ["mortar", "82 mm mortar bomb"], ["he_70", "70 mm rocket"], ["he_120", "Tank HE shell"], ["he_122", "122 mm shell"], ["he_155", "155 mm shell"], ["bomb", "250 kg bomb"], ["satchel", "Satchel charge"], ["mine_at", "Anti-tank mine"], ["mine_ap", "Anti-person mine"], ["claymore", "Claymore"], ["veh_small", "Car blowing up"], ["veh_fuel", "Fuel truck blowing up"], ["veh_ammo", "Ammunition truck blowing up"], ["veh_big", "Tank blowing up"], ["flash", "Flash grenade"], ["aa", "Anti-air missile"]]
## What a new group does first, and what groups can be told: id, name, icon.
const FIRST := [["guard", "Guard the spot"], ["patrol", "Patrol"], ["attack", "Attack"], ["garrison", "Hold the houses"], ["hunt", "Hunt me"], ["join", "Join me"], ["stay", "Stand still"]]
const ORDERS := [["move", "Go", "goto"], ["attack", "Attack", "attack"], ["patrol", "Patrol", "follow"], ["guard", "Guard", "hold"], ["garrison", "Houses", "house"], ["board", "Get in", "enter"], ["leave", "Get out", "exit"], ["land", "Land", "heli"], ["shell", "Shell", "artillery"], ["follow", "Follow me", "formation"], ["stop", "Stop", "cease"]]

static func thing_name(t: String) -> String:
	for k: String in THINGS: for q: Array in THINGS[k]: if q[0] == t: return q[1]
	return t.replace("_", " ").capitalize()

static func pic(kind: String, id: String) -> Texture2D:
	var p := "res://assets/ui/%s/%s.png" % [kind, id]; return load(p) if ResourceLoader.exists(p) else null

static func model_path(t: String) -> String:
	for sub: String in ["structures", "props"]: var p := "res://assets/models/%s/%s.glb" % [sub, t]; if ResourceLoader.exists(p): return p
	return ""

## Does a vehicle belong in this category of the menus?
static func in_cat(id: String, cat: String) -> bool:
	if cat == "All": return true
	var d := VDB.get_def(id); var truck := id.begins_with("truck_") and id != "truck_mlrs"
	for q: String in VEHICLES[cat]: if q == "truck" and truck or q == d.kind or not truck and q == "%s:%s" % [d.kind, d.threat] or q == "wheeled:arty" and id == "truck_mlrs": return true
	return false
