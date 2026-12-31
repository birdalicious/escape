extends Node
## All game data in one place: ammunition, weapons, gear, vehicles, factions.
## Units: metres, kg (mass), grams (bullet mass), mm (calibre and armour), seconds, degrees.

# ================================================================= explosions
# kg = TNT equivalent, frag = number of dangerous fragments, fpen = fragment penetration (mm steel), snd = sound family, fx = visual scale
const EXPLOSIONS := {
	"frag": {"kg": 0.18, "frag": 900, "fpen": 1.6, "snd": "frag", "fx": 0.8},
	"he_40": {"kg": 0.10, "frag": 420, "fpen": 2.0, "snd": "frag", "fx": 0.75},
	"he_23": {"kg": 0.03, "frag": 90, "fpen": 1.5, "snd": "frag", "fx": 0.4},
	"he_30": {"kg": 0.06, "frag": 160, "fpen": 2.0, "snd": "frag", "fx": 0.5},
	"heat_s": {"kg": 0.55, "frag": 260, "fpen": 2.0, "parts": 2.0, "snd": "he_med", "fx": 1.0},
	"he_rpg": {"kg": 0.75, "frag": 900, "fpen": 2.2, "parts": 2.0, "snd": "he_med", "fx": 1.1},
	"heat_l": {"kg": 2.2, "frag": 500, "fpen": 3.0, "snd": "he_med", "fx": 1.4},
	"mortar": {"kg": 0.9, "frag": 2200, "fpen": 2.8, "snd": "he_med", "fx": 1.4},
	"he_70": {"kg": 1.1, "frag": 1400, "fpen": 2.6, "snd": "he_med", "fx": 1.3},
	"he_120": {"kg": 3.0, "frag": 2600, "fpen": 5.0, "snd": "he_med", "fx": 1.8},
	"he_122": {"kg": 6.0, "frag": 4200, "fpen": 6.0, "snd": "he_big", "fx": 2.4},
	"he_155": {"kg": 8.0, "frag": 5500, "fpen": 8.0, "snd": "he_big", "fx": 2.8},
	"bomb": {"kg": 95.0, "frag": 9000, "fpen": 12.0, "snd": "he_big", "fx": 5.0},
	"satchel": {"kg": 10.0, "frag": 300, "fpen": 2.0, "snd": "he_big", "fx": 2.7, "belly": 220.0},
	"mine_at": {"kg": 7.5, "frag": 300, "fpen": 2.0, "snd": "he_big", "fx": 2.0, "belly": 220.0},
	"mine_ap": {"kg": 0.12, "frag": 80, "fpen": 1.2, "snd": "frag", "fx": 0.6},
	"claymore": {"kg": 0.68, "frag": 700, "fpen": 1.8, "snd": "he_med", "fx": 1.0, "cone": 60.0, "range": 45.0},
	"veh_small": {"kg": 3.0, "frag": 220, "fpen": 1.5, "snd": "vehicle", "fx": 2.0},
	"veh_fuel": {"kg": 24.0, "frag": 300, "fpen": 1.5, "snd": "vehicle", "fx": 5.0}, "veh_ammo": {"kg": 28.0, "frag": 4500, "fpen": 4.0, "snd": "vehicle", "fx": 4.4},
	"veh_big": {"kg": 6.0, "frag": 500, "fpen": 3.0, "snd": "vehicle", "fx": 3.2},
	"flash": {"kg": 0.004, "frag": 0, "fpen": 0.0, "snd": "flash", "fx": 0.4, "stun": 9.0},
	"aa": {"kg": 1.6, "frag": 1500, "fpen": 5.0, "parts": 3.0, "snd": "he_med", "fx": 1.2},
}

# ================================================================= ammunition
# cal mm, m grams, v m/s, cd drag coefficient, pen mm RHA at muzzle, he/heat explosion, tr tracer colour
const T_RED := Color(1.0, 0.35, 0.18)
const T_GREEN := Color(0.45, 1.0, 0.4)
const AMMO := {
	"9x19": {"cal": 9.0, "m": 7.5, "v": 375.0, "cd": 0.32, "pen": 1.7},
	"9x18": {"cal": 9.2, "m": 6.1, "v": 315.0, "cd": 0.33, "pen": 1.3},
	"545": {"cal": 5.6, "m": 3.4, "v": 900.0, "cd": 0.29, "pen": 5.2, "tr": T_GREEN},
	"556": {"cal": 5.7, "m": 4.0, "v": 905.0, "cd": 0.31, "pen": 5.4, "tr": T_RED},
	"762s": {"cal": 7.9, "m": 7.9, "v": 715.0, "cd": 0.34, "pen": 5.8, "tr": T_GREEN},
	"762n": {"cal": 7.8, "m": 9.5, "v": 840.0, "cd": 0.30, "pen": 7.6, "tr": T_RED},
	"762r": {"cal": 7.9, "m": 9.6, "v": 830.0, "cd": 0.31, "pen": 7.6, "tr": T_GREEN},
	"338": {"cal": 8.6, "m": 16.2, "v": 900.0, "cd": 0.27, "pen": 14.0},
	"127n": {"cal": 12.95, "m": 42.0, "v": 890.0, "cd": 0.29, "pen": 23.0, "tr": T_RED},
	"127r": {"cal": 13.0, "m": 48.0, "v": 830.0, "cd": 0.30, "pen": 22.0, "tr": T_GREEN},
	"145": {"cal": 14.9, "m": 64.0, "v": 1000.0, "cd": 0.30, "pen": 36.0, "tr": T_GREEN},
	"12g": {"cal": 8.4, "m": 3.5, "v": 400.0, "cd": 0.6, "pen": 0.9, "pellets": 9, "spread": 1.6},
	"23hei": {"cal": 23.0, "m": 190.0, "v": 970.0, "cd": 0.35, "pen": 25.0, "he": "he_23", "tr": T_GREEN, "life": 8.0, "selfd": 5.5},
	"25ap": {"cal": 25.0, "m": 134.0, "v": 1340.0, "cd": 0.28, "pen": 70.0, "tr": T_RED},
	"25he": {"cal": 25.0, "m": 185.0, "v": 1100.0, "cd": 0.34, "pen": 12.0, "he": "he_30", "tr": T_RED},
	"30ap": {"cal": 30.0, "m": 400.0, "v": 970.0, "cd": 0.32, "pen": 62.0, "tr": T_GREEN},
	"30he": {"cal": 30.0, "m": 390.0, "v": 960.0, "cd": 0.34, "pen": 12.0, "he": "he_30", "tr": T_GREEN},
	"30hedp": {"cal": 30.0, "m": 236.0, "v": 805.0, "cd": 0.34, "pen": 45.0, "he": "he_30", "tr": T_RED},
	"30gau": {"cal": 30.0, "m": 395.0, "v": 1010.0, "cd": 0.30, "pen": 76.0, "he": "he_23", "tr": T_RED},
	"40g": {"cal": 40.0, "m": 230.0, "v": 78.0, "cd": 0.35, "pen": 0.0, "he": "he_40", "heat": 50.0, "arm": 14.0},
	"40hv": {"cal": 40.0, "m": 245.0, "v": 240.0, "cd": 0.35, "pen": 0.0, "he": "he_40", "heat": 60.0, "arm": 18.0},
	"30g": {"cal": 30.0, "m": 275.0, "v": 185.0, "cd": 0.35, "pen": 0.0, "he": "he_40", "arm": 14.0},
	"120sabot": {"cal": 28.0, "m": 4600.0, "v": 1650.0, "cd": 0.18, "pen": 690.0, "tr": T_RED, "big": true},
	"120heat": {"cal": 120.0, "m": 11400.0, "v": 1140.0, "cd": 0.28, "pen": 0.0, "heat": 420.0, "he": "he_120", "tr": T_RED, "big": true},
	"125sabot": {"cal": 28.0, "m": 4850.0, "v": 1700.0, "cd": 0.19, "pen": 620.0, "tr": T_GREEN, "big": true},
	"125heat": {"cal": 125.0, "m": 19000.0, "v": 905.0, "cd": 0.30, "pen": 0.0, "heat": 450.0, "he": "he_120", "tr": T_GREEN, "big": true},
	"125he": {"cal": 125.0, "m": 23000.0, "v": 850.0, "cd": 0.28, "pen": 30.0, "he": "he_122", "tr": T_GREEN, "big": true},
	"122he": {"cal": 122.0, "m": 21700.0, "v": 690.0, "cd": 0.24, "pen": 30.0, "he": "he_122", "big": true, "arty": true},
	"155he": {"cal": 155.0, "m": 43500.0, "v": 660.0, "cd": 0.24, "pen": 40.0, "he": "he_155", "big": true, "arty": true},
	"82he": {"cal": 82.0, "m": 3100.0, "v": 210.0, "cd": 0.12, "pen": 0.0, "he": "mortar", "arty": true, "model": "mortar_shell_82"},
	"82smoke": {"cal": 82.0, "m": 3100.0, "v": 210.0, "cd": 0.12, "pen": 0.0, "smoke": 60.0, "arty": true, "model": "mortar_shell_82"},
	# rockets and missiles: thrust m/s2 for burn seconds
	"pg7": {"cal": 85.0, "m": 2200.0, "v": 118.0, "cd": 0.30, "pen": 0.0, "heat": 330.0, "he": "heat_s", "thrust": 330.0, "burn": 0.55, "model": "rocket_pg7", "life": 4.8, "arm": 5.0, "motor": true},
	"og7": {"cal": 85.0, "m": 2000.0, "v": 125.0, "cd": 0.30, "pen": 5.0, "heat": 30.0, "he": "he_rpg", "thrust": 180.0, "burn": 0.4, "model": "rocket_pg7_he", "life": 7.0, "arm": 5.0, "motor": true},
	"law": {"cal": 84.0, "m": 1800.0, "v": 270.0, "cd": 0.32, "pen": 0.0, "heat": 400.0, "he": "heat_s", "model": "rocket_pg7_he", "life": 6.0, "arm": 9.0},
	"spear": {"cal": 127.0, "m": 11800.0, "v": 18.0, "cd": 0.25, "pen": 0.0, "heat": 780.0, "tandem": true, "he": "heat_l", "thrust": 60.0, "burn": 4.0, "vmax": 190.0, "guide": "top", "turn": 55.0, "model": "missile_atgm", "life": 22.0, "arm": 30.0, "motor": true},
	"stinga": {"cal": 70.0, "m": 10100.0, "v": 45.0, "cd": 0.25, "pen": 0.0, "heat": 20.0, "he": "aa", "thrust": 380.0, "burn": 2.0, "vmax": 720.0, "guide": "heat", "turn": 38.0, "prox": 6.0, "model": "missile_aa", "life": 12.0, "arm": 50.0, "motor": true},
	"towm": {"cal": 152.0, "m": 21500.0, "v": 80.0, "cd": 0.25, "pen": 0.0, "heat": 850.0, "tandem": true, "he": "heat_l", "thrust": 150.0, "burn": 1.6, "vmax": 300.0, "guide": "wire", "turn": 40.0, "model": "missile_atgm", "life": 16.0, "arm": 40.0, "motor": true},
	"konkurs": {"cal": 135.0, "m": 14600.0, "v": 80.0, "cd": 0.25, "pen": 0.0, "heat": 700.0, "he": "heat_l", "thrust": 110.0, "burn": 1.6, "vmax": 235.0, "guide": "wire", "turn": 36.0, "model": "missile_atgm", "life": 19.0, "arm": 40.0, "motor": true},
	"hellfire": {"cal": 178.0, "m": 47000.0, "v": 40.0, "cd": 0.25, "pen": 0.0, "heat": 950.0, "tandem": true, "he": "heat_l", "thrust": 160.0, "burn": 2.8, "vmax": 440.0, "guide": "lock", "turn": 50.0, "model": "missile_agm", "life": 25.0, "arm": 60.0, "motor": true},
	"aim9": {"cal": 127.0, "m": 85000.0, "v": 30.0, "cd": 0.22, "pen": 0.0, "heat": 20.0, "he": "aa", "thrust": 300.0, "burn": 3.0, "vmax": 850.0, "guide": "heat", "turn": 45.0, "prox": 9.0, "model": "missile_aa", "life": 14.0, "arm": 80.0, "motor": true},
	"r70": {"cal": 70.0, "m": 10400.0, "v": 45.0, "cd": 0.28, "pen": 20.0, "heat": 60.0, "he": "he_70", "thrust": 560.0, "burn": 1.1, "model": "rocket_70", "life": 9.0, "arm": 20.0, "motor": true},
	"r122": {"cal": 122.0, "m": 66000.0, "v": 50.0, "cd": 0.25, "pen": 20.0, "he": "he_122", "thrust": 390.0, "burn": 1.65, "model": "rocket_122", "life": 90.0, "arty": true, "motor": true, "big": true},
	"r122m": {"cal": 122.0, "m": 66000.0, "v": 50.0, "cd": 0.90, "pen": 20.0, "he": "he_122", "thrust": 390.0, "burn": 1.65, "model": "rocket_122", "life": 90.0, "arty": true, "motor": true, "big": true},
	"r122s": {"cal": 122.0, "m": 66000.0, "v": 50.0, "cd": 2.00, "pen": 20.0, "he": "he_122", "thrust": 390.0, "burn": 1.65, "model": "rocket_122", "life": 90.0, "arty": true, "motor": true, "big": true},               # with brake rings: steeper and shorter
	"bomb250": {"cal": 273.0, "m": 227000.0, "v": 0.0, "cd": 0.20, "pen": 60.0, "he": "bomb", "model": "bomb_250", "life": 60.0, "arm": 60.0, "big": true},
}

# ================================================================= magazines (inventory items)
# [ammo, rounds, name, mass kg, size, tracer every n (0 = none)]
const MAGS := {
	"m_556": ["556", 30, "30Rnd 5.56 magazine", 0.48, 8, 0], "m_556t": ["556", 30, "30Rnd 5.56 tracer", 0.48, 8, 1], "m_556b": ["556", 200, "200Rnd 5.56 box", 3.0, 40, 5],
	"m_545": ["545", 30, "30Rnd 5.45 magazine", 0.55, 8, 0], "m_545t": ["545", 30, "30Rnd 5.45 tracer", 0.55, 8, 1],
	"m_762s": ["762s", 30, "30Rnd 7.62x39 magazine", 0.82, 10, 0],
	"m_762n": ["762n", 20, "20Rnd 7.62 magazine", 0.72, 10, 0], "m_762nb": ["762n", 100, "100Rnd 7.62 belt box", 3.1, 40, 4],
	"m_762r": ["762r", 10, "10Rnd 7.62x54R magazine", 0.42, 7, 0], "m_762rb": ["762r", 100, "100Rnd 7.62x54R belt box", 3.4, 40, 4],
	"m_338": ["338", 5, "5Rnd .338 magazine", 0.45, 8, 0], "m_127": ["127n", 10, "10Rnd .50 magazine", 1.9, 20, 0],
	"m_9": ["9x19", 17, "17Rnd 9 mm magazine", 0.25, 4, 0], "m_9s": ["9x19", 30, "30Rnd 9 mm SMG magazine", 0.5, 7, 0], "m_9p": ["9x18", 8, "8Rnd 9x18 magazine", 0.16, 3, 0],
	"m_12g": ["12g", 7, "7 buckshot shells", 0.32, 5, 0],
	"m_40": ["40g", 1, "40 mm HE grenade", 0.23, 4, 0],
	"m_pg7": ["pg7", 1, "PG-7 HEAT rocket", 2.6, 40, 0], "m_og7": ["og7", 1, "OG-7 HE rocket", 2.0, 34, 0],
	"m_law": ["law", 1, "Spare LAW tube", 5.0, 80, 0], "m_spear": ["spear", 1, "Spear missile", 11.8, 100, 0], "m_stinga": ["stinga", 1, "Stinga missile", 9.0, 90, 0],
}

# ================================================================= weapons
# hand: primary / handgun / launcher. rpm, modes, moa accuracy, recoil [up, side] degrees per shot, kick = visual, sway multiplier, mass kg
const WEAPONS := {
	"carbine_556": {"name": "C4A1 Carbine", "slot": "primary", "mags": ["m_556", "m_556t"], "rpm": 800, "modes": ["semi", "auto"], "moa": 1.6, "recoil": [0.55, 0.22], "mass": 3.1, "snd": "rifle_556", "v": 890.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600], "eject": "rifle"},
	"dmr_762": {"name": "SR-110 Marksman", "slot": "primary", "mags": ["m_762n"], "rpm": 550, "modes": ["semi"], "moa": 0.8, "recoil": [1.15, 0.35], "mass": 5.3, "snd": "rifle_762", "v": 830.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000], "eject": "rifle", "bipod": true},
	"lmg_556": {"name": "SAW-249", "slot": "primary", "mags": ["m_556b", "m_556", "m_556t"], "rpm": 850, "modes": ["auto"], "moa": 3.2, "recoil": [0.42, 0.26], "mass": 7.5, "snd": "rifle_556", "v": 915.0, "rail": true, "zero": [200, 300, 400, 500, 600, 700, 800], "bipod": true, "belt": true, "eject": "rifle", "reload": 5.5, "mg": true},
	"gpmg_762": {"name": "MG-240", "slot": "primary", "mags": ["m_762nb"], "rpm": 750, "modes": ["auto"], "moa": 2.8, "recoil": [0.62, 0.32], "mass": 12.2, "snd": "rifle_762", "v": 840.0, "rail": true, "zero": [200, 300, 400, 500, 600, 700, 800, 900, 1000], "bipod": true, "belt": true, "eject": "rifle", "reload": 6.5, "mg": true},
	"sniper_338": {"name": "AW-338 Longwobble", "slot": "primary", "mags": ["m_338"], "rpm": 45, "modes": ["bolt"], "moa": 0.45, "recoil": [2.6, 0.5], "mass": 6.9, "snd": "sniper_338", "v": 900.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1100, 1200, 1300, 1400, 1500], "bipod": true, "eject": "rifle"},
	"amr_50": {"name": "M107 Big Squish", "slot": "primary", "mags": ["m_127"], "rpm": 180, "modes": ["semi"], "moa": 1.4, "recoil": [3.6, 0.8], "mass": 14.0, "snd": "hmg_50", "v": 850.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1200, 1400, 1600, 1800], "bipod": true, "eject": "rifle"},
	"smg_9": {"name": "SMG-5", "slot": "primary", "mags": ["m_9s"], "rpm": 800, "modes": ["semi", "auto"], "moa": 3.5, "recoil": [0.32, 0.16], "mass": 2.6, "snd": "smg", "v": 400.0, "rail": true, "zero": [50, 100, 150, 200], "eject": "pistol"},
	"shotgun_12": {"name": "Pump-12", "slot": "primary", "mags": ["m_12g"], "rpm": 75, "modes": ["pump"], "moa": 4.0, "recoil": [2.4, 0.6], "mass": 3.3, "snd": "shotgun", "v": 400.0, "zero": [50], "reload": 4.6},
	"ak_545": {"name": "K-74M", "slot": "primary", "mags": ["m_545", "m_545t"], "rpm": 650, "modes": ["semi", "auto"], "moa": 2.2, "recoil": [0.48, 0.24], "mass": 3.4, "snd": "rifle_545", "v": 900.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600], "eject": "rifle"},
	"akm_762": {"name": "KM-47", "slot": "primary", "mags": ["m_762s"], "rpm": 600, "modes": ["semi", "auto"], "moa": 3.2, "recoil": [0.85, 0.36], "mass": 3.6, "snd": "rifle_762s", "v": 715.0, "rail": true, "zero": [100, 200, 300, 400, 500], "eject": "rifle"},
	"aks_short": {"name": "KS-74U", "slot": "primary", "mags": ["m_545", "m_545t"], "rpm": 700, "modes": ["semi", "auto"], "moa": 3.6, "recoil": [0.6, 0.32], "mass": 2.7, "snd": "rifle_545", "v": 735.0, "rail": true, "zero": [100, 200, 300], "eject": "rifle"},
	"svd_762": {"name": "SV-63 Dragun", "slot": "primary", "mags": ["m_762r"], "rpm": 300, "modes": ["semi"], "moa": 1.2, "recoil": [1.25, 0.4], "mass": 4.3, "snd": "rifle_762", "v": 830.0, "rail": true, "zero": [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000], "eject": "rifle"},
	"pkm_762": {"name": "PK-61M", "slot": "primary", "mags": ["m_762rb"], "rpm": 700, "modes": ["auto"], "moa": 3.0, "recoil": [0.6, 0.32], "mass": 9.0, "snd": "rifle_762", "v": 825.0, "zero": [200, 300, 400, 500, 600, 700, 800, 900, 1000], "bipod": true, "belt": true, "eject": "rifle", "reload": 6.2, "mg": true},
	"pistol_9": {"name": "P17 Pistol", "slot": "handgun", "mags": ["m_9"], "rpm": 450, "modes": ["semi"], "moa": 7.0, "recoil": [1.5, 0.5], "mass": 0.8, "snd": "pistol", "v": 375.0, "zero": [50], "eject": "pistol", "reload": 1.7},
	"pistol_pm": {"name": "PM-9 Pistol", "slot": "handgun", "mags": ["m_9p"], "rpm": 400, "modes": ["semi"], "moa": 9.0, "recoil": [1.4, 0.5], "mass": 0.73, "snd": "pistol", "v": 315.0, "zero": [50], "eject": "pistol", "reload": 1.7},
	"rpg7": {"name": "RPG-7", "slot": "launcher", "mags": ["m_pg7", "m_og7"], "rpm": 30, "modes": ["single"], "moa": 9.0, "recoil": [1.6, 0.8], "mass": 6.3, "snd": "rocket_launch", "zero": [100, 200, 300, 400, 500], "reload": 5.0, "backblast": 12.0},
	"law_66": {"name": "LAW-84", "slot": "launcher", "mags": ["m_law"], "rpm": 30, "modes": ["single"], "moa": 7.0, "recoil": [1.8, 0.8], "mass": 6.7, "snd": "rocket_launch", "zero": [100, 200, 300, 400], "disposable": true, "reload": 4.2, "backblast": 12.0},
	"atgm_launcher": {"name": "FGM Spear", "slot": "launcher", "mags": ["m_spear"], "rpm": 20, "modes": ["lock"], "moa": 2.0, "recoil": [0.6, 0.2], "mass": 6.4, "snd": "missile_launch", "zero": [0], "lock": "ground", "lock_time": 2.2, "optic": "clu", "reload": 7.0, "backblast": 6.0},
	"manpads": {"name": "Stinga AA", "slot": "launcher", "mags": ["m_stinga"], "rpm": 20, "modes": ["lock"], "moa": 2.0, "recoil": [0.6, 0.2], "mass": 6.0, "snd": "missile_launch", "zero": [0], "lock": "air", "lock_time": 1.8, "optic": "aa", "reload": 6.0, "backblast": 6.0},
	# ---- vehicle mounted. feed = list of [ammo, rounds, label]
	"v_m2": {"name": ".50 HMG", "veh": true, "feed": [["127n", 200, "Ball"]], "rpm": 520, "moa": 3.0, "snd": "hmg_50", "tracer": 4, "belts": 5, "reload": 7.0},
	"v_nsv": {"name": "12.7 mm HMG", "veh": true, "feed": [["127r", 150, "Ball"]], "rpm": 700, "moa": 3.4, "snd": "hmg_50", "tracer": 4, "belts": 5, "reload": 7.0},
	"v_kpv": {"name": "14.5 mm KPVT", "veh": true, "feed": [["145", 100, "AP-I"]], "rpm": 550, "moa": 2.6, "snd": "hmg_50", "tracer": 3, "belts": 5, "reload": 8.0},
	"v_coax_n": {"name": "7.62 mm coax", "veh": true, "feed": [["762n", 400, "Ball"]], "rpm": 750, "moa": 2.5, "snd": "rifle_762", "tracer": 5, "belts": 6, "reload": 6.0},
	"v_coax_r": {"name": "7.62 mm coax", "veh": true, "feed": [["762r", 400, "Ball"]], "rpm": 700, "moa": 2.5, "snd": "rifle_762", "tracer": 5, "belts": 6, "reload": 6.0},
	"v_mk19": {"name": "40 mm GMG", "veh": true, "feed": [["40hv", 48, "HEDP"]], "rpm": 330, "moa": 7.0, "snd": "ugl_40", "tracer": 0, "belts": 5, "reload": 8.0},
	"v_25": {"name": "25 mm Bushmaster", "veh": true, "feed": [["25ap", 70, "APFSDS"], ["25he", 230, "HEI"]], "rpm": 200, "moa": 2.0, "snd": "autocannon_30", "tracer": 1, "belts": 3, "reload": 9.0},
	"v_30": {"name": "30 mm 2A42", "veh": true, "feed": [["30ap", 160, "AP-T"], ["30he", 340, "HEI"]], "rpm": 330, "moa": 3.0, "snd": "autocannon_30", "tracer": 1, "belts": 2, "reload": 9.0},
	"v_30hind": {"name": "30 mm twin cannon", "veh": true, "feed": [["30he", 250, "HEI"]], "rpm": 900, "moa": 5.0, "snd": "autocannon_30", "tracer": 2, "belts": 1, "reload": 10.0},
	"v_m230": {"name": "30 mm chain gun", "veh": true, "feed": [["30hedp", 600, "HEDP"]], "rpm": 620, "moa": 6.5, "snd": "autocannon_30", "tracer": 0, "belts": 1, "reload": 10.0},
	"v_120": {"name": "120 mm smoothbore", "veh": true, "feed": [["120sabot", 22, "APFSDS"], ["120heat", 18, "MPAT-HE"]], "single": true, "rpm": 60, "reload": 5.5, "moa": 0.9, "snd": "cannon_120", "tracer": 1},
	"v_125": {"name": "125 mm smoothbore", "veh": true, "feed": [["125sabot", 16, "APFSDS"], ["125heat", 10, "HEAT"], ["125he", 14, "HE-FRAG"]], "single": true, "rpm": 60, "reload": 6.5, "moa": 1.2, "snd": "cannon_120", "tracer": 1},
	"v_155": {"name": "155 mm howitzer", "veh": true, "feed": [["155he", 32, "HE"]], "single": true, "rpm": 60, "reload": 11.0, "moa": 1.6, "snd": "howitzer_155", "tracer": 0, "arty": true, "charges": [0.18, 0.26, 0.36, 0.5, 0.7, 1.0]},
	"v_122h": {"name": "122 mm howitzer", "veh": true, "feed": [["122he", 40, "HE"]], "single": true, "rpm": 60, "reload": 9.0, "moa": 1.6, "snd": "howitzer_155", "tracer": 0, "arty": true, "charges": [0.18, 0.26, 0.36, 0.5, 0.7, 1.0]},
	"v_mortar": {"name": "82 mm mortar", "veh": true, "feed": [["82he", 32, "HE"], ["82smoke", 12, "Smoke"]], "single": true, "rpm": 60, "reload": 2.6, "moa": 2.0, "snd": "mortar_82", "tracer": 0, "arty": true, "charges": [0.45, 0.75, 1.0], "high": true},
	"v_mlrs": {"name": "122 mm rockets", "veh": true, "feed": [["r122", 40, "HE"]], "rpm": 110, "moa": 14.0, "snd": "rocket_launch", "tracer": 0, "arty": true, "charges": [1.0, 1.0, 1.0], "rings": ["r122s", "r122m", "r122"], "belts": 1, "reload": 60.0},
	"v_quad23": {"name": "Quad 23 mm", "veh": true, "feed": [["23hei", 2000, "HEI-T"]], "rpm": 1600, "moa": 6.0, "snd": "autocannon_23", "tracer": 3, "belts": 1, "reload": 12.0},
	"v_twin23": {"name": "Twin 23 mm", "veh": true, "feed": [["23hei", 100, "HEI-T"]], "rpm": 900, "moa": 6.5, "snd": "autocannon_23", "tracer": 2, "belts": 8, "reload": 7.0},
	"v_tow": {"name": "TOW-ish missile", "veh": true, "feed": [["towm", 7, "Tandem HEAT"]], "single": true, "rpm": 30, "reload": 9.0, "moa": 0.5, "snd": "missile_launch", "tracer": 0},
	"v_konkurs": {"name": "Konkurs-ish missile", "veh": true, "feed": [["konkurs", 5, "HEAT"]], "single": true, "rpm": 30, "reload": 9.0, "moa": 0.5, "snd": "missile_launch", "tracer": 0},
	"v_minigun": {"name": "7.62 mm miniguns", "veh": true, "feed": [["762n", 4000, "Ball"]], "rpm": 2400, "moa": 6.0, "snd": "minigun", "tracer": 6, "belts": 1, "loop": "minigun_loop"},
	"v_door_n": {"name": "Door gun", "veh": true, "feed": [["762n", 1000, "Ball"]], "rpm": 900, "moa": 4.0, "snd": "rifle_762", "tracer": 4, "belts": 2, "reload": 6.0},
	"v_door_r": {"name": "Door gun", "veh": true, "feed": [["762r", 1000, "Ball"]], "rpm": 700, "moa": 4.0, "snd": "rifle_762", "tracer": 4, "belts": 2, "reload": 6.0},
	"v_hydra": {"name": "70 mm rockets", "veh": true, "feed": [["r70", 38, "HE"]], "rpm": 400, "moa": 16.0, "snd": "rocket_launch", "tracer": 0, "belts": 1, "ripple": true},
	"v_hydra14": {"name": "70 mm rockets", "veh": true, "feed": [["r70", 14, "HE"]], "rpm": 300, "moa": 16.0, "snd": "rocket_launch", "tracer": 0, "belts": 1, "ripple": true},
	"v_s8": {"name": "80 mm rockets", "veh": true, "feed": [["r70", 40, "HE"]], "rpm": 400, "moa": 18.0, "snd": "rocket_launch", "tracer": 0, "belts": 1, "ripple": true},
	"v_hellfire": {"name": "Hellfire-ish missiles", "veh": true, "feed": [["hellfire", 8, "Tandem HEAT"]], "rpm": 40, "moa": 0.5, "snd": "missile_launch", "tracer": 0, "lock": "ground", "lock_time": 1.4, "belts": 1},
	"v_gau": {"name": "GAU-ish 30 mm BRRRT", "veh": true, "feed": [["30gau", 1174, "Combat mix"]], "rpm": 2400, "moa": 5.0, "snd": "gau", "tracer": 4, "belts": 1, "loop": "gau_loop"},
	"v_gsh": {"name": "30 mm cannon", "veh": true, "feed": [["30gau", 250, "HEI"]], "rpm": 1500, "moa": 5.0, "snd": "autocannon_30", "tracer": 3, "belts": 1},
	"v_aim9": {"name": "Heat-seeking missiles", "veh": true, "feed": [["aim9", 2, "HE"]], "rpm": 40, "moa": 0.5, "snd": "missile_launch", "tracer": 0, "lock": "air", "lock_time": 1.2, "belts": 1},
	"v_agm": {"name": "Air-ground missiles", "veh": true, "feed": [["hellfire", 4, "Tandem HEAT"]], "rpm": 40, "moa": 0.5, "snd": "missile_launch", "tracer": 0, "lock": "ground", "lock_time": 1.6, "belts": 1},
	"v_bombs": {"name": "250 kg bombs", "veh": true, "feed": [["bomb250", 4, "HE"]], "rpm": 120, "moa": 2.0, "snd": "", "tracer": 0, "belts": 1, "bomb": true},
}

# ================================================================= attachments
const ATTACH := {
	"optic_rds": {"name": "Red-dot sight", "slot": "optic", "mass": 0.2, "zoom": 1.0, "kind": "dot"}, "optic_holo": {"name": "Holo sight", "slot": "optic", "mass": 0.3, "zoom": 1.0, "kind": "holo"},
	"optic_4x": {"name": "4x combat scope", "slot": "optic", "mass": 0.45, "zoom": 4.0, "kind": "scope", "reticle": "bdc"}, "optic_pso": {"name": "PSO 4x scope", "slot": "optic", "mass": 0.6, "zoom": 4.0, "kind": "scope", "reticle": "pso"},
	"optic_sniper": {"name": "3-12x sniper scope", "slot": "optic", "mass": 0.8, "zoom": 12.0, "zoom_min": 3.0, "kind": "scope", "reticle": "mil"},
	"suppressor_rifle": {"name": "Rifle suppressor", "slot": "muzzle", "mass": 0.5}, "suppressor_pistol": {"name": "9 mm suppressor", "slot": "muzzle", "mass": 0.2},
	"bipod": {"name": "Bipod", "slot": "under", "mass": 0.35}, "foregrip": {"name": "Foregrip", "slot": "under", "mass": 0.12, "recoil": 0.88}, "ugl_40": {"name": "Underbarrel grenade launcher", "slot": "under", "mass": 1.4},
	"flashlight": {"name": "Weapon light", "slot": "side", "mass": 0.12}, "laser_box": {"name": "IR laser", "slot": "side", "mass": 0.18},
}

# ================================================================= throwables, medical, tools
const ITEMS := {
	"grenade_frag": {"name": "Frag grenade", "mass": 0.4, "size": 4, "throw": "frag", "fuse": 4.5, "model": "weapons/grenade_frag"},
	"grenade_frag_east": {"name": "RGD-ish frag grenade", "mass": 0.35, "size": 4, "throw": "frag", "fuse": 3.8, "model": "weapons/grenade_frag_east"},
	"grenade_smoke": {"name": "Smoke grenade", "mass": 0.5, "size": 4, "throw": "smoke", "fuse": 2.0, "model": "weapons/grenade_smoke"},
	"grenade_flash": {"name": "Flashbang", "mass": 0.3, "size": 4, "throw": "flash", "fuse": 1.8, "model": "weapons/grenade_flash"},
	"satchel": {"name": "Satchel charge", "mass": 5.0, "size": 60, "place": "satchel", "model": "weapons/satchel"}, "mine_at": {"name": "Anti-tank mine", "mass": 9.5, "size": 80, "place": "mine_at", "model": "weapons/mine_at"},
	"mine_ap": {"name": "Anti-personnel mine", "mass": 0.6, "size": 12, "place": "mine_ap", "model": "weapons/mine_ap"}, "claymore": {"name": "Claymore", "mass": 1.6, "size": 20, "place": "claymore", "model": "weapons/claymore"},
	"item_bandage": {"name": "Bandage", "mass": 0.08, "size": 2, "model": "items/item_bandage"}, "item_tourniquet": {"name": "Tourniquet", "mass": 0.1, "size": 2, "model": "items/item_tourniquet"},
	"item_morphine": {"name": "Morphine", "mass": 0.05, "size": 1, "model": "items/item_morphine"}, "item_epinephrine": {"name": "Epinephrine", "mass": 0.05, "size": 1, "model": "items/item_epinephrine"},
	"item_bloodbag": {"name": "Goo bag (blood)", "mass": 0.55, "size": 8, "model": "items/item_bloodbag"}, "item_medkit": {"name": "Medkit", "mass": 1.4, "size": 24, "model": "items/item_medkit"},
	"item_toolkit": {"name": "Toolkit", "mass": 3.0, "size": 40, "model": "items/item_toolkit"}, "item_wirecutter": {"name": "Wire cutter", "mass": 0.5, "size": 6, "model": "items/item_wirecutter"},
	"item_map": {"name": "Map", "mass": 0.1, "size": 1, "model": "items/item_map"}, "item_compass": {"name": "Compass", "mass": 0.1, "size": 1, "model": "items/item_compass"}, "item_gps": {"name": "GPS", "mass": 0.25, "size": 2, "model": "items/item_gps"},
	"item_radio": {"name": "Radio", "mass": 0.4, "size": 3, "model": "items/item_radio"}, "item_binocular": {"name": "Binoculars", "mass": 0.9, "size": 8, "model": "items/item_binocular"}, "item_rangefinder": {"name": "Rangefinder", "mass": 1.0, "size": 8, "model": "items/item_rangefinder"},
	"item_spoon": {"name": "Bent spoon", "mass": 0.05, "size": 1, "model": "items/item_spoon"}, "item_keys": {"name": "Prison keys", "mass": 0.1, "size": 1, "model": "items/item_keys"}, "item_documents": {"name": "Enemy documents", "mass": 0.1, "size": 1, "model": "items/item_documents"}, "item_laptop": {"name": "Hacking laptop", "mass": 2.4, "size": 20, "model": "items/item_laptop"},
	"item_mre": {"name": "Ration", "mass": 0.5, "size": 4, "model": "items/item_mre"}, "item_canteen": {"name": "Canteen", "mass": 0.8, "size": 4, "model": "items/item_canteen"}, "nvg": {"name": "Night-vision goggles", "mass": 0.6, "size": 6, "model": "gear/nvg"},
}

# ================================================================= wearables. armor = mm steel equivalent
const GEAR := {
	"helmet_combat": {"name": "Combat helmet", "slot": "helmet", "mass": 1.5, "armor": 2.6}, "helmet_light": {"name": "Light helmet", "slot": "helmet", "mass": 1.0, "armor": 1.4}, "helmet_heavy": {"name": "Heavy steel helmet", "slot": "helmet", "mass": 3.6, "armor": 5.0},
	"helmet_ssh": {"name": "SSh steel helmet", "slot": "helmet", "mass": 1.5, "armor": 1.6}, "helmet_6b": {"name": "6B helmet", "slot": "helmet", "mass": 1.4, "armor": 2.4}, "helmet_tanker": {"name": "Tanker helmet", "slot": "helmet", "mass": 0.7, "armor": 0.4},
	"helmet_pilot": {"name": "Pilot helmet", "slot": "helmet", "mass": 1.3, "armor": 0.8}, "helmet_jet": {"name": "Jet helmet", "slot": "helmet", "mass": 1.4, "armor": 0.8}, "hat_boonie": {"name": "Boonie hat", "slot": "helmet", "mass": 0.1, "armor": 0.0}, "hat_cap": {"name": "Patrol cap", "slot": "helmet", "mass": 0.1, "armor": 0.0},
	"hat_beret": {"name": "Beret", "slot": "helmet", "mass": 0.1, "armor": 0.0}, "hat_guard": {"name": "Officer cap", "slot": "helmet", "mass": 0.15, "armor": 0.0}, "hat_ushanka": {"name": "Ushanka", "slot": "helmet", "mass": 0.3, "armor": 0.0}, "hat_beanie": {"name": "Beanie", "slot": "helmet", "mass": 0.1, "armor": 0.0},
	"hat_flatcap": {"name": "Flat cap", "slot": "helmet", "mass": 0.1, "armor": 0.0}, "hat_straw": {"name": "Straw hat", "slot": "helmet", "mass": 0.1, "armor": 0.0}, "headset": {"name": "Headset", "slot": "helmet", "mass": 0.3, "armor": 0.0},
	"vest_chestrig": {"name": "Chest rig", "slot": "vest", "mass": 1.2, "armor": 0.0, "cap": 120}, "vest_light": {"name": "Plate carrier (light)", "slot": "vest", "mass": 5.5, "armor": 6.8, "cap": 100}, "vest_heavy": {"name": "Plate carrier (heavy)", "slot": "vest", "mass": 11.5, "armor": 9.5, "cap": 150},
	"vest_east": {"name": "6B armour vest", "slot": "vest", "mass": 9.0, "armor": 7.4, "cap": 120}, "vest_rig_east": {"name": "Lifchik rig", "slot": "vest", "mass": 1.0, "armor": 0.0, "cap": 120}, "vest_guard": {"name": "Guard vest", "slot": "vest", "mass": 3.2, "armor": 1.9, "cap": 60},
	"vest_crew": {"name": "Crew vest", "slot": "vest", "mass": 2.8, "armor": 1.9, "cap": 70}, "belt_guard": {"name": "Duty belt", "slot": "vest", "mass": 0.8, "armor": 0.0, "cap": 40},
	"pack_small": {"name": "Small backpack", "slot": "backpack", "mass": 1.0, "cap": 160}, "pack_assault": {"name": "Assault pack", "slot": "backpack", "mass": 1.4, "cap": 220}, "pack_large": {"name": "Large rucksack", "slot": "backpack", "mass": 2.4, "cap": 340}, "pack_radio": {"name": "Radio pack", "slot": "backpack", "mass": 6.0, "cap": 140, "radio": true},
	"pack_rockets": {"name": "Rocket pack", "slot": "backpack", "mass": 1.6, "cap": 260}, "pack_medic": {"name": "Medic pack", "slot": "backpack", "mass": 1.4, "cap": 260}, "pack_mortar_tube": {"name": "Mortar tube", "slot": "backpack", "mass": 16.0, "cap": 0}, "pack_mortar_base": {"name": "Mortar baseplate", "slot": "backpack", "mass": 14.0, "cap": 0}, "parachute": {"name": "Parachute", "slot": "backpack", "mass": 8.0, "cap": 0},
	"goggles": {"name": "Ballistic goggles", "slot": "face", "mass": 0.1}, "aviators": {"name": "Aviators", "slot": "face", "mass": 0.05}, "gasmask": {"name": "Gas mask", "slot": "face", "mass": 0.6}, "scarf": {"name": "Shemagh", "slot": "face", "mass": 0.2}, "moustache": {"name": "Moustache", "slot": "face", "mass": 0.01}, "cigar": {"name": "Cigar", "slot": "face", "mass": 0.01},
}

func item_name(id: String) -> String:
	for t: Dictionary in [ITEMS, GEAR, ATTACH, WEAPONS]:
		if t.has(id): return t[id]["name"]
	if MAGS.has(id): return MAGS[id][2]
	return id

func item_mass(id: String) -> float:
	for t: Dictionary in [ITEMS, GEAR, ATTACH, WEAPONS]:
		if t.has(id): return t[id].get("mass", 0.1)
	if MAGS.has(id): return MAGS[id][3]
	return 0.1

func item_size(id: String) -> int:
	if ITEMS.has(id): return ITEMS[id]["size"]
	if MAGS.has(id): return MAGS[id][4]
	if ATTACH.has(id): return 6
	if GEAR.has(id): return 20 if GEAR[id].slot in ["helmet", "face"] else 60
	if WEAPONS.has(id): return 20 if WEAPONS[id].get("slot") == "handgun" else 90
	return 5

func item_model(id: String) -> String:
	if ITEMS.has(id): return "res://assets/models/%s.glb" % ITEMS[id]["model"]
	if WEAPONS.has(id) or ATTACH.has(id): return "res://assets/models/weapons/%s.glb" % id
	if GEAR.has(id): return "res://assets/models/gear/%s.glb" % id
	if MAGS.has(id):
		match MAGS[id][0]:
			"pg7": return "res://assets/models/weapons/rocket_pg7.glb"
			"og7": return "res://assets/models/weapons/rocket_pg7_he.glb"
			"spear": return "res://assets/models/weapons/missile_atgm.glb"
			"stinga": return "res://assets/models/weapons/missile_aa.glb"
			"40g": return "res://assets/models/weapons/grenade_40.glb"
		return "res://assets/models/weapons/ammo_belt_box_762.glb" if MAGS[id][1] >= 100 else "res://assets/models/weapons/ammo_box_556.glb"
	return ""

## Cached model scene (GLB) or null when the file does not exist yet.
var _scenes := {}
func scene(path: String) -> PackedScene:
	if not _scenes.has(path):
		_scenes[path] = load(path) if ResourceLoader.exists(path) else null
		if _scenes[path] == null: push_warning("missing model " + path)
	return _scenes[path]

func model(path: String, palette := "west", variant := "") -> Node3D:
	var s := scene(path)
	var n: Node3D
	if s == null:
		n = Node3D.new(); var m := MeshInstance3D.new(); var b := BoxMesh.new(); b.size = Vector3.ONE * 0.3; m.mesh = b; n.add_child(m)
	else:
		n = s.instantiate() as Node3D
		if not n is MeshInstance3D and n.get_child_count() == 1 and not n.get_child(0) is MeshInstance3D and n.get_child(0).get_child_count() > 0:      # importer wrapped the root node
			var c := n.get_child(0) as Node3D; n.remove_child(c); n.free(); n = c
	MatLib.apply(n, palette, variant)
	for m in MatLib.find_meshes(n): if String(m.name).begins_with("col_"): m.visible = false        # collision hulls are never drawn
	return n
