class_name ImportJob
extends Node
## One world on its way into the game: read and converted in a thread, then its paper map is drawn here in the window. Until it is finished it lies in
## a folder that starts with _ and is cleaned up when something goes wrong.

signal done(err: String)
const PARTS := ["height.bin", "ground.bin", "roads.bin", "trees.bin", "trees_index.bin", "objects.json", "roads.json", "locations.json", "map.png", "report.txt", "meta.json"]
var finder: WorldFinder; var w: Dictionary; var out := ""; var raw := ""; var text := "Reading the world"; var part := 0.0; var map := ArmaMap.new(); var stopped := false; var err := ""; var t0 := 0; var _th: Thread

func _init(f: WorldFinder, world: Dictionary) -> void:
	finder = f; w = world; out = folder_for(w); raw = out.replace("user://maps/", "user://maps/_"); process_mode = PROCESS_MODE_ALWAYS

## user://maps/chernarus-cup_terrains_maps/
static func folder_for(world: Dictionary) -> String:
	var s := ""; for c in ((world.name as String) + "-" + (world.mod as String)).to_lower(): s += c if c >= "a" and c <= "z" or c >= "0" and c <= "9" or c == "-" else "_"
	while s.contains("__"): s = s.replace("__", "_")
	return "user://maps/" + s.replace("-_", "-").trim_suffix("_").left(80) + "/"

func _ready() -> void:
	t0 = Time.get_ticks_msec(); _th = Thread.new(); _th.start(_work)

func stop() -> void: stopped = true; map.stop = true; finder.stop = true; text = "Stopping"

func _say(s: String, f: float) -> void: _note.call_deferred(s, f)                   # the thread never touches what the screen reads
func _note(s: String, f: float) -> void: if not stopped: text = s; part = maxf(part, f)

func _work() -> String:
	finder.stop = false; var data := finder.data_of(w); if data.is_empty(): return "The file cannot be read. It may be locked by its author."
	var o := Wrp.new(); var ok := o.read(data, func(f: float) -> void: _say("Reading the world", 0.02 + f * 0.13)); data.clear(); if stopped: return "Stopped."
	if not ok: return "This world cannot be read: %s." % o.fail
	_say("Looking for names and roads", 0.16); var c := finder.config_of(w); map.shapes = finder.roads_of(c); map.source = w.mod; if stopped: return "Stopped."
	remove(raw); return map.convert_world(o, c, w.title, raw.trim_suffix("/"), func(s: String, f: float) -> void: _say(s, 0.18 + f * 0.74))

func _process(_dt: float) -> void:
	if _th == null or _th.is_alive(): return
	err = _th.wait_to_finish(); _th = null
	if err == "" and not stopped: text = "Drawing the paper map"; part = 0.95; var mp := MapPainter.new(); add_child(mp); await mp.paint(map, raw)
	if stopped: err = "Stopped."
	if err == "": _move()
	remove(raw); part = 1.0; done.emit(err)

## Only a finished map takes its place, so an older import survives when this one is stopped or fails.
func _move() -> void:
	DirAccess.make_dir_recursive_absolute(out)
	for f: String in PARTS:
		if not FileAccess.file_exists(raw + f):
			if FileAccess.file_exists(out + f): DirAccess.remove_absolute(out + f)
			continue
		if DirAccess.rename_absolute(raw + f, out + f) != OK: err = "The map could not be put in its place: %s is in use." % (out + f); return

func _exit_tree() -> void:
	if _th: stop(); _th.wait_to_finish(); _th = null; remove(raw)

## Deletes a converted map: only the files the importer writes, and the folder once it is empty.
static func remove(dir: String) -> void:
	if not dir.begins_with("user://maps/") or not DirAccess.dir_exists_absolute(dir): return
	for f: String in ["meta.json"] + PARTS: if FileAccess.file_exists(dir.path_join(f)): DirAccess.remove_absolute(dir.path_join(f))
	DirAccess.remove_absolute(dir.trim_suffix("/"))
