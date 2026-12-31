class_name Session
extends Node
## Loads the map behind a loading screen, wakes the AI and hands over to the chosen mode.

const MODES := {"sandbox": "res://src/modes/sandbox.gd", "escape": "res://src/modes/escape.gd"}
var world: World; var mode: GameMode; var loading: LoadingScreen

func _ready() -> void:
	var o: Dictionary = Game.launch; var kind: String = o.get("mode", "sandbox"); loading = LoadingScreen.new({"sandbox": "The Sandbox", "escape": "The Great Wobble Out"}.get(kind, "Armoured Assault")); add_child(loading)
	for i in 2: await get_tree().process_frame
	world = World.new(); world.name = "World"; world.hour = float(o.get("hour", 10.0)); world.overcast = float(o.get("overcast", 0.35)); world.time_speed = float(o.get("time_speed", 1.0)); add_child(world)
	if not await world.load_map(o.get("map", "gloopnarus"), loading.progress): push_error("cannot load the map " + str(o.get("map", ""))); Game.to_menu(); return
	if not Game.headless: MapScreen.warm(world.data.dir)
	var ai := AIDirector.new(); ai.name = "AI"; world.ai = ai; world.add_child(ai); mode = (load(MODES[kind]) as GDScript).new(); mode.name = "Mode"; Game.mode = mode; add_child(mode)
	await mode.begin(world, o); if world.veg and mode.pc.s: world.veg.flush(mode.pc.s.global_position); world.structs.flush(mode.pc.s.global_position)
	for i in 3: await get_tree().process_frame
	loading.finish()
