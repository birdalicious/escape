class_name ArmaNames
extends RefCounted
## What an Arma model becomes in our world. Only the file name and the symbol on Arma's paper map are looked at; the models themselves stay
## where they are and one of ours takes their place. The names are half English, half Czech, and very regular: t_ trees, b_ bushes, wall_, housev_ ...

enum {SKIP, PLANT, PROP, FIT, RUN, ROCK, ROAD, POND, RUNWAY}
const SPECIES: Array[String] = ["tree_spruce_a", "tree_spruce_b", "tree_pine", "tree_oak", "tree_beech", "tree_birch", "tree_poplar", "tree_apple", "tree_dead", "bush_a", "bush_b", "bush_c", "reeds"]
const BUSH := 9                                  # species from here on are bushes

const HOMES := ["cottage", "house_a", "house_b", "house_c", "house_d"]
const ANY_HOUSE := ["shed", "garage", "cottage", "house_a", "house_b", "house_c", "house_d", "shop", "office", "apartment"]
const HALLS := ["garage", "barn", "warehouse", "factory_hall"]

## [words, kind, what]. A word matches anywhere in the name, with ^ only at its start. The first line that fits wins.
const PLANTS := [
	["stub stump parez pahyl", PROP, ["stump"]], ["fallen misc_trunk padly kmen", PROP, ["log"]],
	["fagus buk acer javor carpinus habr fraxinus jasan alnus olse tilia lipa ulmus jilm platan castanea kastan beech", PLANT, [4]], ["picea smrk abies larix modrin jedle", PLANT, [0]], ["pinus borov pinie cedr kosodrev", PLANT, [2]], ["betula briza birch", PLANT, [5]], ["populus topol poplar cupress cypri cypress", PLANT, [6]],
	["malus pyrus prunus sorbus jablon hrusen tresen svestk jerab fikov pomegr amygdal punica apple", PLANT, [7]], ["dead burn torzo such mrtv snag", PLANT, [8]],
	["quercus dub salix vrba acacia akat ficus olea oliv oliva pistac juglans oak", PLANT, [3]],
	["palm phoenix", PLANT, [2]], ["reed rakos phragm typha", PLANT, [12]], ["corylus sambucus liska elder craet rosa canina sipek trn thorn juniper", PLANT, [9]]]
const BUSHES := [["corylus sambucus liska elder ficus neri", PLANT, [9]], ["craet rosa canina sipek trn thorn juniper pmugo", PLANT, [10]], ["salix betulahum prunus amygdal", PLANT, [11]], ["arundo reed rakos phragm typha", PLANT, [12]]]

const THINGS := [
	# ground markings, sounds, rails: nothing to stand on
	["decal ^cl_ ^c_ shadow ^snd zvuk _pole _stlp stlpek sloupek _corner_ konec_plot helper marker ^track_ ^koleje vyhybka railway rail_platform rail_najazd rail_conc rail_break ^dkol ^kolej crack puddle kaluz", SKIP, []],
	["pond_ ^pond rybnik jezirk ^lake", POND, []],
	# fences and walls: runs of our own segments
	["gate vrata brana vratka", SKIP, []],
	["razorwire ostnat barbed", RUN, ["razorwire"]], ["bagfencelong bagfence_long bagfence bagfencebig sandbag pytl", RUN, ["sandbag_wall"]], ["hbarrier bigbag barrier10x barrier5x hesco", RUN, ["hbarrier_5"]],
	["indfnc wiredfence pletivo chainlink mesh_fence netfence plot_pletiv newfence nfence", RUN, ["fence_chainlink"]], ["indcnc cncwall cncbarrier concretewall concrete_wall wall_concr mil_wall wallbig cityconcrete betonovy panel_plot canal_wall wall_indvar plot_beton", RUN, ["wall_concrete"]],
	["vilvar brick cihl cbrk city_4m city_8m city_wall zed_civil zed_podplaz", RUN, ["wall_brick"]], ["wall_l1 wall_l2 wall_l3 wall_l_ stone_wall wall_stone zidka kamen_zed ohradka mur_ stone_4m stone_8m helfenburk_zed ancient_wall wall_cgry castle_wall", RUN, ["wall_stone"]],
	["wall_fenw3 ohrada plot_ohrada wall_gbg railing zabradl pipefence pipe_fence sportground farmfence rail_fence", RUN, ["fence_rail"]], ["wall_fen woodf plot_ plutek plot fence wall_wood wall_tin wall_barn tin_wall slumwall", RUN, ["fence_wood"]], ["^wall_ ^zed ^zid ^walls_", RUN, ["wall_stone"]],
	# things of war
	["traffic_cone traffcone roadcone dopravni_kuzel", PROP, ["cone"]], ["jersey cncblock concrete_block concreteblock roadbarrier road_barrier betonovyblok zaton cone_barrier barrier_f cncbar", PROP, ["jersey"]], ["hedgehog jezek dragons", PROP, ["hedgehog"]],
	["watchtower strazni_vez hlaska guardtower guard_tower cargo_patrol cargo_tower deerstand posed", PROP, ["guard_tower"]], ["nest_big bunker_big artillery_nest pillbox bunker_f", FIT, ["bunker_large", "bunker_small"]], ["fortified_nest fortifiednest bunker bunkr strelecky hlaskar bagbunker", FIT, ["bunker_small", "bunker_large"]],
	["camonet camo_net maskovac masksit", PROP, ["camo_net"]], ["guardshed hlidac budka guardhouse checkpoint guardbox kiosk booth", PROP, ["checkpoint_booth"]], ["ss_hangar hangar", FIT, ["aircraft_shelter", "hangar"]], ["tent astan ^stan_ army_tent camp_ ^camp", FIT, ["tent_small", "tent_large"]],
	["barrack kasarn army_hut mil_house cargo_house mil_bar", FIT, ["barracks", "hq_building", "comm_building", "garage", "shed"]], ["cargo_hq mil_hq headquart", FIT, ["hq_building", "comm_building"]], ["controltower control_tower airport_tower ridici_vez", PROP, ["control_tower"]],
	["antenna radar dish ", PROP, ["radio_mast"]],
	# houses
	["panelak houseblock_d tenement hotel offices apartment paneldum bytovk", FIT, ["apartment", "office"]], ["a_office a_municipal hospital nemocnice skola school urad police station_house stationhouse posta town_hall letistni airport_ terminal", FIT, ["office", "shop"]],
	["workshop", FIT, HALLS], ["generalstore supermarket obchod shop market hospoda a_pub pub_ pub restaurace store", FIT, ["shop", "house_a"]], ["church kostel chapel kaple mosque minaret bozi temple", FIT, ["church", "cottage"]], ["castle hrad helfenburk zricenin", FIT, ["castle_ruin", "ruin_house"]],
	["ruin rumbl zborenist zboreny zborena trosky rubble destroyed dam_ sutina", FIT, ["ruin_house", "rubble_small", "rubble_large"]], ["garaz garage", FIT, ["garage", "warehouse"]], ["barn stodola statek_kulna farm_hall cowshed kravin", FIT, ["barn", "warehouse"]],
	["greenhouse bouda kulna shed hut chatrc wc_ latrin zachod kadibud toilet addon outhouse shack kurnik doghouse", FIT, ["shed", "garage", "barn", "warehouse"]], ["fuelstation benzin fuel_station fuel_pump fuelpump feed_pump", FIT, ["fuel_station", "shed"]],
	["silo expedice vysypka malykomin", PROP, ["silo"]], ["komin chimney stack_big smokestack mlyn_03", PROP, ["chimney"]], ["watertower water_tower vodojem vodni_vez", PROP, ["water_tower"]], ["tankbig tanksmall fuel_tank fueltank cistern nadrz bigtank smalltank tank_rust", PROP, ["fuel_tank"]],
	["tvtower vysilac transmitter radiotower radio_mast ttowerbig ttowersmall ttower stozar_radio", PROP, ["radio_mast"]], ["transformer trafostan trafo powerstation illuminant", FIT, ["comm_building", "shed"]], ["crane jerab_ jerabek portal_crane wpp_turbine windmill", PROP, ["radio_mast"]], ["lighthouse majak", PROP, ["water_tower"]],
	["ind_ factory tovarna sawmill workshop warehouse sklad hala repair_center opravna kombinat cementar quarry lom_ mlyn mill", FIT, ["warehouse", "factory_hall", "garage"]],
	["houseblock dum_mesto dum_m2 dum_ist cihlovej hruzdum housek housec budova deutsch deutshe", FIT, ["house_d", "house_c", "house_b", "house_a", "apartment"]], ["^slum housev house_ housel dum domek sara_ bouda1 chata chalup vila villa stone_house i_house u_house home rail_house farma statek ryb_", FIT, HOMES],
	["rail_station nadrazi", FIT, ["office", "shop", "house_d"]], ["zastavka bus_stop busstop", PROP, ["bus_stop"]], ["studna well kasna fountain wellpump pumpa", PROP, ["well"]], ["pier molo nabrezi quay podesta_mol", PROP, ["pier"]], ["boathouse", FIT, ["shed", "barn"]],
	# street furniture and yard junk
	["stozarvn vysokenap highvoltage pylon powlines_concl powerline_big", PROP, ["pylon"]], ["powline powlines sloupel sloup_vn powerpole sloup_el telegraph telefon powerlinepole power_pole", PROP, ["power_pole"]], ["lampa lamp streetlight light_pole osvetlen", PROP, ["lamp_post"]],
	["haybale hay_bale seno_balik balik", PROP, ["hay_bale"]], ["stoh haystack slama", PROP, ["hay_square"]], ["hrob grave tombstone nahrob cemetery hrbitov", PROP, ["grave"]], ["lavicka bench", PROP, ["bench"]], ["popelnic trashbin garbagebin garbage_can waste_bin trash_can", PROP, ["trash_bin"]], ["kontejner gcontainer garbagecontainer garbage_container dumpster", PROP, ["dumpster"]],
	["cargo1 cargo2 cargocont cargo_cont misc_cargo container shipcont", PROP, ["container"]], ["wreck vrak skodovka_wreck autovrak", PROP, ["wreck_car"]], ["flagpole flag_ vlajk stozar", PROP, ["flagpole"]], ["heli_h helipad heliport helih", PROP, ["helipad"]],
	["barel barrel sud_ sudy", PROP, ["barrel"]], ["paleta pallet", PROP, ["pallet_stack"]], ["bedna crate box_wood", PROP, ["crate_supply"]], ["pneu tyre tire", PROP, ["tyre_stack"]], ["woodpile drevo timbers hromada_dreva wood_heap logs", PROP, ["wood_pile"]], ["spool civka cable_reel", PROP, ["cable_reel"]], ["kolecko wheelcart wheelbarrow", PROP, ["wheelbarrow"]],
	["campfire ohniste fireplace", PROP, ["campfire"]], ["boat lodka clun lod_ rowing", PROP, ["boat_row"]], ["generator agregat", PROP, ["generator"]], ["concpipe concrete_pipe roura betonroura", PROP, ["concrete_pipe"]], ["stul table", PROP, ["table"]], ["sign_ znacka cedule tabule", PROP, ["road_sign"]]]

const MIL := ["mil_", "barrack", "army_hut", "ss_hangar", "hangar", "watchtower", "fort_", "hbarrier", "bagfence", "camonet", "camo_net", "cargo_house", "cargo_hq", "cargo_tower", "cargo_patrol", "bunker", "nest", "guardshed", "antenna", "astan", "army", "controltower", "strelecky"]
const DEFAULTS := {0: [PLANT, [4]], 1: [PLANT, [7]], 2: [PLANT, [9]], 3: [FIT, ANY_HOUSE], 4: [FIT, HOMES], 8: [FIT, ["church", "cottage"]], 9: [FIT, ["church", "cottage"]], 10: [SKIP, []], 11: [ROCK, []], 12: [FIT, ["bunker_small", "bunker_large"]], 13: [FIT, ["bunker_large", "bunker_small"]], 14: [PROP, ["well"]], 15: [PROP, ["guard_tower"]], 16: [PROP, ["water_tower"]], 17: [PROP, ["pier"]], 18: [FIT, ["fuel_station", "shed"]], 19: [FIT, ["office", "shop"]],
	20: [RUN, ["fence_wood"]], 21: [RUN, ["wall_stone"]], 23: [PROP, ["bus_stop"]], 24: [ROAD, ["side"]], 26: [PROP, ["radio_mast"]], 27: [PROP, ["chimney"]], 28: [FIT, ["ruin_house", "castle_ruin", "rubble_small"]], 29: [SKIP, []], 30: [PROP, ["water_tower"]], 31: [ROAD, ["track"]], 32: [ROAD, ["main"]], 34: [PROP, ["power_pole"]]}

static func base_of(path: String) -> String:
	return path.to_lower().replace("/", "\\").get_slice("\\", path.count("\\") + path.count("/")).trim_suffix(".p3d").replace(" ", "_").replace("-", "_")

static func _hit(b: String, words: String) -> bool:
	for w in words.split(" ", false):
		if w[0] == "^": if b.begins_with(w.substr(1)): return true
		if w[0] != "^" and b.contains(w): return true
	return false

## {k: kind, l: what (species numbers, models, road type), s: scale for plants, mil: a sign of the military, known: by name}
static func classify(path: String, mark := -1) -> Dictionary:
	var b := base_of(path); var p := path.to_lower().replace("/", "\\"); var o := {"k": SKIP, "l": [], "s": 1.0, "mil": false, "known": true}
	if b == "": return o
	if p.contains("\\roads") or _hit(b, "^asf ^sil_ ^silnice ^ces_ ^cesta ^kr_ ^grav_ ^mud_ ^path_ ^road_ ^runway ^bridge ^most_ ^taxi"):
		if _hit(b, "runway taxi apron letist"): o.k = RUNWAY; return o
		if _hit(b, "sign znacka barrier lamp"): pass
		elif _hit(b, "decal line crosswalk sidewalk chodnik panel crack edge kanal patnik"): return o
		else: o.k = ROAD; o.l = [road_type(b, mark)]; return o
	var plant := b.begins_with("t_") or b.begins_with("b_") or b.begins_with("str_") or b.begins_with("ker_") or b.begins_with("les_") or p.contains("\\tree\\") or p.contains("\\bush\\") or p.contains("\\plants") or p.contains("\\trees") or mark in [0, 1, 2]
	if plant:
		var low := b.begins_with("b_") or p.contains("\\bush\\") or mark == 2
		for r: Array in (BUSHES if low else PLANTS): if _hit(b, r[0]): return _plant(o, b, r)
		if b.begins_with("b_") or b.begins_with("ker_") or b == "ker" or p.contains("\\bush\\") or mark == 2: o.k = PLANT; o.l = [9 + absi(b.hash()) % 3]; o.known = b.begins_with("b_") or b.begins_with("ker"); return o
		if b.begins_with("les_"): return o
		if b.begins_with("t_") or b.begins_with("str_") or p.contains("\\tree\\") or mark in [0, 1]: o.k = PLANT; o.l = [4 if mark != 1 else 7]; o.known = b.begins_with("t_") or b.begins_with("str_"); return o
		if p.contains("\\clutter"): return o
	for m: String in MIL: if b.contains(m): o.mil = true
	if p.contains("\\rocks") or mark == 11 or (_hit(b, "^r2_ ^skala ^kamen ^boulder ^rock ^stone_ ^sharprock ^sharpstone ^bluntrock ^bluntstone") and not _hit(b, "wall _4m _8m ^stone_house") and mark not in [4, 20, 21]): o.k = ROCK; o.l = [rock(b)]; return o
	if mark == 28 and not _hit(b, "wall ^zed"): o.k = FIT; o.l = DEFAULTS[28][1]; return o
	for r: Array in THINGS:
		if not _hit(b, r[0]) or (r[1] == FIT and mark in [20, 21]): continue          # what the map calls a fence or a wall is no house
		o.k = r[1]; o.l = r[2]
		if o.k != SKIP or not DEFAULTS.has(mark) or mark in [20, 21] or b.contains("gate"): return o
		break                                    # a name we would skip, but Arma's map draws it as something solid
	o.known = false; if DEFAULTS.has(mark): o.k = DEFAULTS[mark][0]; o.l = DEFAULTS[mark][1]; return o
	o.k = SKIP; return o

static func _plant(o: Dictionary, b: String, r: Array) -> Dictionary:
	o.k = r[1]; o.l = r[2]; if o.k != PLANT: return o
	# the digit after the species: 1 young, 2 grown, 3 tall
	var n := 2; for i in range(b.length() - 1, 1, -1): if b[i].is_valid_int(): n = int(b[i]); break
	o.s = [1.0, 0.72, 1.0, 1.18][clampi(n, 0, 3)]; if r[2] == [0] and n == 1: o.l = [1]; o.s = 0.85
	return o

static func rock(b: String) -> String:
	if _hit(b, "wall tower skala_velk cliff monolith apart big peak"): return "rock_cliff"
	if _hit(b, "boulder2 rock1 rock2 rock_ large velk stred"): return "rock_large"
	return "rock_medium"

static func road_type(b: String, mark := -1) -> String:
	if mark == 32: return "main"
	if mark == 31: return "track"
	if _hit(b, "ces_ ces1 cesta grav mud path dirt trail track kamenka sterk"): return "track"
	if _hit(b, "asf1 sil_ silnice main asphaltm highway"): return "main"
	return "side"
