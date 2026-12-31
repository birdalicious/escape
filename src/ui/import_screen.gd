class_name ImportScreen
extends PanelContainer
## Finds Arma worlds on this computer and turns them into maps for our own modes. Reached from the main menu.

signal closed
signal play(mode: String, dir: String)
const ABOUT := "Do you have Arma 2 or Arma 3 with a map such as Chernarus? This reads the map from your own folder and rebuilds it here: hills, roads, woods, houses and place names, with our models in place of theirs. Your Arma files are only read, never changed. Those maps may only be used inside Arma, so an imported one is for private tries: please do not share it."
var finder := WorldFinder.new(); var job: ImportJob; var th: Thread; var page := VBoxContainer.new(); var list_box: VBoxContainer; var status: Label; var bar: ProgressBar; var step: Label; var seen := -1; var was_busy := false; var pick: FileDialog; var sure := ""; var t0 := 0

func _init() -> void:
	theme = UIKit.theme(); custom_minimum_size = Vector2(1120, 760)

func _ready() -> void:
	page.add_theme_constant_override("separation", 12); add_child(page); _lists()

func _head(title: String, text: String) -> void:
	for c in page.get_children(): page.remove_child(c); c.queue_free()
	status = null; bar = null; step = null; list_box = null; page.add_child(UIKit.label(title, 40, UIKit.PAPER, UIKit.head())); var l := UIKit.label(text, 20, UIKit.MUTED); l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; l.custom_minimum_size.x = 1060; page.add_child(l)

# ================================================================ what there is
func _lists() -> void:
	_head("Import an Arma map", ABOUT); var h := HBoxContainer.new(); page.add_child(h)
	h.add_child(UIKit.button("Search my computer", _search, "binocular", 270.0)); h.add_child(UIKit.button("Choose a folder…", _choose, "loot", 240.0)); status = UIKit.label("", 18, UIKit.MUTED); status.size_flags_horizontal = SIZE_EXPAND_FILL; status.clip_text = true; status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; status.vertical_alignment = VERTICAL_ALIGNMENT_CENTER; h.add_child(status)
	var sc := ScrollContainer.new(); sc.size_flags_vertical = SIZE_EXPAND_FILL; sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED; page.add_child(sc); list_box = VBoxContainer.new(); list_box.size_flags_horizontal = SIZE_EXPAND_FILL; list_box.add_theme_constant_override("separation", 6); sc.add_child(list_box)
	var foot := HBoxContainer.new(); foot.alignment = BoxContainer.ALIGNMENT_END; page.add_child(foot); foot.add_child(UIKit.button("Back", _leave, "back", 150.0)); _fill()

func _title(text: String) -> void:
	var l := UIKit.label(text, 24, UIKit.ACCENT, UIKit.head2()); list_box.add_child(l)

func _line(title: String, info: String, buttons: Array[Button], muted := false) -> void:
	var p := PanelContainer.new(); p.add_theme_stylebox_override("panel", UIKit.box(Color(1, 1, 1, 0.04), 8, 0, UIKit.LINE, 8)); var h := HBoxContainer.new(); p.add_child(h); var v := VBoxContainer.new(); v.size_flags_horizontal = SIZE_EXPAND_FILL; v.add_theme_constant_override("separation", 0); h.add_child(v)
	for q: Array in [[title, 22, UIKit.MUTED if muted else UIKit.PAPER, UIKit.bold()], [info, 17, UIKit.MUTED, UIKit.body()]]: var l := UIKit.label(q[0], q[1], q[2], q[3]); l.clip_text = true; l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS; v.add_child(l)
	for b in buttons: b.size_flags_vertical = SIZE_SHRINK_CENTER; h.add_child(b)
	list_box.add_child(p)

func _fill() -> void:
	for c in list_box.get_children(): list_box.remove_child(c); c.queue_free()
	var have := {}; var ready_ := imported()
	if not ready_.is_empty(): _title("Ready to play")
	for m: Dictionary in ready_:
		have[m.dir] = true; var b: Array[Button] = [UIKit.button("Sandbox", _go.bind("sandbox", m.dir), "crate", 140.0)]; if m.prison: b.append(UIKit.button("Escape", _go.bind("escape", m.dir), "exit", 140.0))
		b.append(UIKit.button("Really?" if sure == m.dir else "Remove", _remove.bind(m.dir), "trash", 140.0)); _line(m.title, "%d km across%s" % [roundi(m.size / 1000.0), "  ·  from " + m.source if m.source != "" else ""], b)
	var l := finder.list(); l.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return (a.title as String).naturalnocasecmp_to(b.title) < 0 if (a.fail == "") == (b.fail == "") else a.fail == "")
	if not l.is_empty(): _title("Found on this computer")
	for w in l:
		var b: Array[Button] = []; if w.fail == "": b.append(UIKit.button("Import again" if have.has(ImportJob.folder_for(w)) else "Import", _import.bind(w), "map", 170.0))
		_line(w.title, ("%d km across  ·  " % roundi(w.size / 1000.0) if w.fail == "" else w.fail + "  ·  ") + w.mod, b, w.fail != "")
	seen = l.size()

## Converted maps in the player's folder.
static func imported() -> Array[Dictionary]:
	var o: Array[Dictionary] = []; if not DirAccess.dir_exists_absolute("user://maps"): return o
	for n in DirAccess.get_directories_at("user://maps"):
		var dir := "user://maps/%s/" % n; if n.begins_with("_") or not FileAccess.file_exists(dir + "meta.json"): continue
		var j: Variant = JSON.parse_string(FileAccess.get_file_as_string(dir + "meta.json")); if not j is Dictionary: continue
		o.append({"dir": dir, "title": str(j.get("title", n)), "size": float(j.get("size", 0.0)), "source": str(j.get("source", "")), "prison": FileAccess.get_file_as_string(dir + "locations.json").contains("\"prison\"")})
	return o

func _remove(dir: String) -> void:
	if sure != dir: sure = dir
	else: sure = ""; ImportJob.remove(dir)
	_fill()

func _go(mode: String, dir: String) -> void: _halt(); play.emit(mode, dir)

func _leave() -> void: _halt(); closed.emit()

# ================================================================ searching
func _halt() -> void:
	finder.stop = true; if th: th.wait_to_finish(); th = null

func _start(f: Callable) -> void:
	_halt(); finder.stop = false; th = Thread.new(); th.start(f); was_busy = true; if list_box == null: _lists()

func _search() -> void:
	if th and th.is_alive(): _halt(); _stopped("Stopped.")
	else: _start(finder.automatic)

func _choose() -> void:
	if pick == null:
		pick = FileDialog.new(); pick.file_mode = FileDialog.FILE_MODE_OPEN_DIR; pick.access = FileDialog.ACCESS_FILESYSTEM; pick.show_hidden_files = true; pick.use_native_dialog = false; pick.title = "Where is Arma, or the mod with the map?"; pick.current_dir = WorldFinder._home(); pick.dir_selected.connect(func(d: String) -> void: _start(finder.folder.bind(d))); add_child(pick)
		for b: OptionButton in pick.find_children("*", "OptionButton", true, false): b.fit_to_longest_item = false; b.clip_text = true; b.custom_minimum_size.x = 150       # the list of drives must not squeeze the path beside it
	pick.popup_centered(Vector2i(1000, 680))

func _stopped(text: String) -> void:
	was_busy = false; _fill(); if status: status.text = text

func _process(_dt: float) -> void:
	if job and bar: bar.value = move_toward(bar.value, job.part * 100.0, _dt * 60.0); step.text = "%s…" % job.text; status.text = "%d s" % ((Time.get_ticks_msec() - t0) / 1000)
	if th == null or list_box == null: return
	if th.is_alive():
		var n := finder.now(); status.text = "Looking in %s" % (n if n.length() < 70 else n.left(24) + " … " + n.right(42)); if finder.list().size() != seen: _fill()
	elif was_busy:
		th.wait_to_finish(); th = null; var l := finder.list(); _stopped("%d folders looked at, %s." % [finder.folders, "no worlds found. Try choosing the folder yourself" if l.is_empty() else ("1 world found" if l.size() == 1 else "%d worlds found" % l.size())])

# ================================================================ converting
func _import(w: Dictionary) -> void:
	_halt(); _head("Importing " + w.title, "Reading the hills, planting the woods, building the houses and stationing the army. A big world takes a minute or two."); var pad := Control.new(); pad.custom_minimum_size.y = 90; page.add_child(pad); step = UIKit.label("", 26, UIKit.PAPER, UIKit.head2()); page.add_child(step)
	bar = ProgressBar.new(); bar.custom_minimum_size.y = 26; bar.show_percentage = false; bar.add_theme_stylebox_override("background", UIKit.box(Color(0, 0, 0, 0.45), 13)); bar.add_theme_stylebox_override("fill", UIKit.box(UIKit.ACCENT, 13)); page.add_child(bar); status = UIKit.label("", 18, UIKit.MUTED); page.add_child(status)
	var fill := Control.new(); fill.size_flags_vertical = SIZE_EXPAND_FILL; page.add_child(fill); var foot := HBoxContainer.new(); foot.alignment = BoxContainer.ALIGNMENT_END; page.add_child(foot); foot.add_child(UIKit.button("Stop", func() -> void: job.stop(), "back", 150.0))
	t0 = Time.get_ticks_msec(); job = ImportJob.new(finder, w); job.done.connect(_done); add_child(job)

func _done(err: String) -> void:
	var j := job; var j_out := j.out; job = null; j.queue_free(); if err == "Stopped.": _lists(); status.text = err; return
	if err != "": _head("That did not work", err)
	else: Sfx.ui("open", -6.0); _head(j.w.title + " is ready", _facts(j.map))
	var fill := Control.new(); fill.size_flags_vertical = SIZE_EXPAND_FILL; page.add_child(fill)
	if err == "": var pic := TextureRect.new(); pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; pic.custom_minimum_size = Vector2(490, 490); pic.texture = _small(j.out); page.add_child(pic)
	var foot := HBoxContainer.new(); foot.alignment = BoxContainer.ALIGNMENT_END; page.add_child(foot); foot.add_child(UIKit.button("Back to the list", _lists, "back", 200.0))
	if err == "": foot.add_child(UIKit.button("Show the files", func() -> void: OS.shell_open(ProjectSettings.globalize_path(j_out)), "loot", 210.0)); foot.add_child(UIKit.button("Sandbox", _go.bind("sandbox", j.out), "crate", 180.0)); if j.map.places.any(func(l: Dictionary) -> bool: return l.kind == "prison"): foot.add_child(UIKit.button("Escape", _go.bind("escape", j.out), "exit", 180.0))

static func _small(dir: String) -> Texture2D:
	var im := Image.load_from_file(dir.path_join("map.png")) if FileAccess.file_exists(dir.path_join("map.png")) else null; if im == null: return null
	im.resize(880, 880, Image.INTERPOLATE_TRILINEAR if im.has_mipmaps() else Image.INTERPOLATE_BILINEAR); return ImageTexture.create_from_image(im)

static func _facts(m: ArmaMap) -> String:
	var n := {}; for l: Dictionary in m.places: n[l.kind] = n.get(l.kind, 0) + 1
	var forts := 0; for k: String in n: if k not in ["town", "farm", "extraction", "ruin"]: forts += n[k]
	return "%d km across, %s, %s houses and other buildings, %s trees and bushes, %d km of roads and tracks, %d places held by soldiers." % [roundi(m.size / 1000.0), "1 town or village" if n.get("town", 0) == 1 else "%d towns and villages" % n.get("town", 0), _dots(int(m.stats.houses.built)), _dots(int(m.stats.plants)), roundi(m.net.edges.reduce(func(s: float, e: Dictionary) -> float: return s + RoadNet.length(e.pts), 0.0) / 1000.0), forts] + (" %d kinds of objects have names I do not know, so they are missing: report.txt lists them." % (m.stats.unknown as Array).size() if (m.stats.unknown as Array).size() else "")

static func _dots(n: int) -> String:
	var s := str(n); for i in range(s.length() - 3, 0, -3): s = s.insert(i, ",")
	return s

func _exit_tree() -> void: _halt()
