extends Node
## Global state: settings, input map, references to the running world and player.

signal settings_changed

var world: World = null
var player: Soldier = null            # the soldier the human controls
var controller: PlayerController = null
var mode: Node = null
var ui: CanvasLayer = null
var headless := DisplayServer.get_name() == "headless"
var time := 0.0                        # simulation clock (pauses with the tree)
var cheats := {"god": false, "ammo": false, "stamina": false, "fuel": false}      # sandbox switches for the player only
var launch := {}                       # options handed from the menu to the world loader
var away := false                      # the player has left the body for the Zeus screen: nobody minds it and nothing hurts it

const SETTINGS_PATH := "user://settings.cfg"
var settings := {
	"sensitivity": 1.0, "ads_sensitivity": 0.8, "invert_y": false, "fov": 78.0, "ads_toggle": true, "crouch_toggle": true, "lean_toggle": false,
	"view_distance": 3500.0, "object_distance": 1800.0, "grass_density": 0.8, "shadow_quality": 2, "render_scale": 1.0, "msaa": 1, "ssao": true, "volumetric_fog": true, "ssil": false, "glow": true, "taa": false, "vsync": true, "fullscreen": false, "head_bob": 0.6, "tree_density": 1.0,
	"menu": {}, "vol_master": 0.9, "vol_sfx": 1.0, "vol_music": 0.5, "vol_voice": 0.9, "vol_ui": 0.8, "echo": true,
	"crosshair": true, "hud_scale": 1.0, "difficulty": 1, "show_fps": false, "third_person_ok": true, "screen_shake": 1.0,
}

# action: [description, default events...]  (k:key, m:mouse button)
const ACTIONS := {
	"move_forward": ["Move forward", "k:W"], "move_back": ["Move back", "k:S"], "move_left": ["Move left", "k:A"], "move_right": ["Move right", "k:D"],
	"sprint": ["Sprint / hold breath", "k:Shift"], "walk": ["Walk (toggle)", "k:C"], "jump": ["Step over / vault", "k:Space", "k:V"],
	"crouch": ["Crouch", "k:X"], "prone": ["Go prone", "k:Z"], "lean_left": ["Lean left", "k:Q"], "lean_right": ["Lean right", "k:E"],
	"fire": ["Fire", "m:1"], "ads": ["Aim down sights", "m:2"], "freelook": ["Free look", "k:Alt"],
	"reload": ["Reload", "k:R"], "fire_mode": ["Fire mode / next vehicle weapon", "k:F"], "grenade": ["Throw grenade (hold to aim)", "k:G"], "grenade_next": ["Next grenade type", "k:H"],
	"bipod": ["Rest weapon / bipod", "k:B"], "flashlight": ["Weapon light", "k:L"], "nvg": ["Night vision", "k:N"],
	"wheel": ["Interaction wheel (hold)", "k:Ctrl"], "inventory": ["Inventory", "k:I", "k:Tab"], "map": ["Map", "k:M"],
	"weapon_1": ["Primary weapon", "k:1"], "weapon_2": ["Handgun", "k:2"], "weapon_3": ["Launcher", "k:3"], "weapon_4": ["Binoculars", "k:4"], "holster": ["Lower weapon", "k:5"],
	"zero_up": ["Zeroing up", "k:PageUp"], "zero_down": ["Zeroing down", "k:PageDown"], "zoom_in": ["Zoom in", "k:KP Add", "k:Equal"], "zoom_out": ["Zoom out", "k:KP Subtract", "k:Minus"],
	"third_person": ["Third-person view", "k:F5", "k:KP Enter"], "gesture": ["Wave", "k:J"],
	"v_up": ["Heli: collective up / Plane: throttle up", "k:Shift"], "v_down": ["Heli: collective down / Plane: throttle down", "k:Z"], "v_yaw_left": ["Pedal left", "k:Q"], "v_yaw_right": ["Pedal right", "k:E"],
	"v_hover": ["Auto-hover (heli)", "k:X"], "v_handbrake": ["Handbrake", "k:Space"], "v_lock": ["Lock target", "k:T"], "v_flares": ["Countermeasures / smoke", "k:C"], "v_gear": ["Landing gear", "k:G"], "v_flaps": ["Flaps", "k:B"], "v_horn": ["Horn", "k:H"], "v_lights": ["Lights", "k:L"], "v_engine": ["Engine on/off", "k:O"],
	"squad_follow": ["Squad: follow me", "k:F1"], "squad_hold": ["Squad: hold", "k:F2"], "squad_attack": ["Squad: attack / go there", "k:F3"], "squad_cease": ["Squad: hold / open fire", "k:F4"],
	"zeus": ["Zeus: add and move anything", "k:Y"], "sandbox_menu": ["Sandbox spawn menu", "k:F6", "k:QuoteLeft"], "pause": ["Menu", "k:Escape"], "tasks": ["Tasks", "k:K"],
}

func _enter_tree() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	load_settings()
	setup_input()

func _ready() -> void:
	apply_settings()

func _physics_process(delta: float) -> void:
	if not get_tree().paused: time += delta

# ---------------------------------------------------------------- input
func setup_input() -> void:
	var cfg := ConfigFile.new(); var has := cfg.load(SETTINGS_PATH) == OK
	for a: String in ACTIONS:
		if InputMap.has_action(a): InputMap.erase_action(a)
		InputMap.add_action(a, 0.3)
		var binds: Array = ACTIONS[a].slice(1)
		if has and cfg.has_section_key("binds", a): binds = cfg.get_value("binds", a)
		for b: String in binds: InputMap.action_add_event(a, event_from(b))

static func event_from(b: String) -> InputEvent:
	if b.begins_with("m:"):
		var m := InputEventMouseButton.new(); m.button_index = int(b.substr(2)) as MouseButton; return m
	var k := InputEventKey.new(); k.physical_keycode = OS.find_keycode_from_string(b.substr(2)); return k

func rebind(action: String, ev: InputEvent) -> void:
	var b := ""
	if ev is InputEventMouseButton: b = "m:%d" % ev.button_index
	elif ev is InputEventKey: b = "k:" + OS.get_keycode_string(ev.physical_keycode if ev.physical_keycode != 0 else ev.keycode)
	if b == "": return
	InputMap.action_erase_events(action); InputMap.action_add_event(action, event_from(b))
	var cfg := ConfigFile.new(); cfg.load(SETTINGS_PATH); cfg.set_value("binds", action, [b]); cfg.save(SETTINGS_PATH)

func key_name(action: String) -> String:
	for e in InputMap.action_get_events(action):
		if e is InputEventKey: return OS.get_keycode_string(e.physical_keycode)
		if e is InputEventMouseButton: return ["", "LMB", "RMB", "MMB", "Wheel up", "Wheel down"][clampi(e.button_index, 0, 5)]
	return "?"

# ---------------------------------------------------------------- settings
func load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SETTINGS_PATH) != OK: return
	for k: String in settings:
		if cfg.has_section_key("settings", k): settings[k] = cfg.get_value("settings", k)

func save_settings() -> void:
	var cfg := ConfigFile.new(); cfg.load(SETTINGS_PATH)
	for k: String in settings: cfg.set_value("settings", k, settings[k])
	cfg.save(SETTINGS_PATH)

func apply_settings() -> void:
	if not headless:
		var w := get_window()
		if OS.get_cmdline_user_args().is_empty():
			DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED if settings.vsync else DisplayServer.VSYNC_DISABLED)
			w.mode = Window.MODE_EXCLUSIVE_FULLSCREEN if settings.fullscreen else (Window.MODE_WINDOWED if w.mode == Window.MODE_EXCLUSIVE_FULLSCREEN else w.mode)
		w.msaa_3d = [Viewport.MSAA_DISABLED, Viewport.MSAA_2X, Viewport.MSAA_4X][clampi(settings.msaa, 0, 2)]
		w.use_taa = settings.taa
		w.scaling_3d_scale = settings.render_scale
		w.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR2 if settings.render_scale < 0.99 else Viewport.SCALING_3D_MODE_BILINEAR
		RenderingServer.directional_shadow_atlas_set_size([1024, 2048, 4096, 8192][clampi(settings.shadow_quality, 0, 3)], true)
		RenderingServer.directional_soft_shadow_filter_set_quality([RenderingServer.SHADOW_QUALITY_HARD, RenderingServer.SHADOW_QUALITY_SOFT_LOW, RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM, RenderingServer.SHADOW_QUALITY_SOFT_HIGH][clampi(settings.shadow_quality, 0, 3)])
	for b: Array in [["Master", "vol_master"], ["SFX", "vol_sfx"], ["Music", "vol_music"], ["Voice", "vol_voice"], ["UI", "vol_ui"]]:
		var i := AudioServer.get_bus_index(b[0])
		if i >= 0: AudioServer.set_bus_volume_db(i, linear_to_db(maxf(settings[b[1]], 0.0001)))
	settings_changed.emit()

func set_setting(k: String, v: Variant) -> void:
	settings[k] = v; apply_settings(); save_settings()

# ---------------------------------------------------------------- flow
func start(mode_name: String, opts := {}) -> void:
	launch = opts.duplicate(); launch["mode"] = mode_name; Engine.time_scale = 1.0; for k: String in cheats: cheats[k] = false
	get_tree().paused = false; away = false
	get_tree().change_scene_to_file("res://src/world/session.tscn")

func to_menu() -> void:
	get_tree().paused = false; Engine.time_scale = 1.0; away = false; world = null; player = null; controller = null; mode = null
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().change_scene_to_file("res://src/ui/boot.tscn")

## The body the player has left behind, or the vehicle it sits in all alone.
func hidden(o: Object) -> bool:
	return away and player != null and (o == player or o is Vehicle and player in (o as Vehicle).occupants and (o as Vehicle).crew_count() < 2)

func is_player(s: Object) -> bool:
	return s != null and s == player
