class_name WorldFinder
extends RefCounted
## Looks for Arma worlds on this computer: Steam libraries, workshop downloads, mod folders in the home folder, or one folder the player picks.
## Runs in a thread of its own while the screen watches `now()` and `list()`. It only reads: nothing in those folders is changed.

const SKIP := ["windows", "$recycle.bin", "system volume information", "programdata", "node_modules", "compatdata", "shadercache", "proc", "sys", "dev", "appdata", "recovery", "winsxs", "__pycache__", "lost+found"]
const ARMA := "107410"; const MOST := 60000       # Arma 3's number in the workshop; folders to look at before giving up
var note := ""; var stop := false; var busy := false; var folders := 0; var archives: Array[Dictionary] = []; var worlds: Array[Dictionary] = []
var _dirs := {}; var _files := {}; var _mx := Mutex.new()

func list() -> Array[Dictionary]:
	_mx.lock(); var o := worlds.duplicate(); _mx.unlock(); return o

func now() -> String:                              # the folder that is being looked at
	_mx.lock(); var s := note; _mx.unlock(); return s

# ================================================================ where to look
static func _home() -> String: return OS.get_environment("USERPROFILE" if OS.get_name() == "Windows" else "HOME").replace("\\", "/")

static func steam() -> PackedStringArray:
	var o := PackedStringArray(); var home := _home()
	match OS.get_name():
		"Windows":
			for v: String in ["ProgramFiles(x86)", "ProgramFiles"]: var p := OS.get_environment(v); if p != "": o.append(p.replace("\\", "/").path_join("Steam"))
			var said := []; if OS.execute("reg", ["query", "HKCU\\Software\\Valve\\Steam", "/v", "SteamPath"], said) == 0 and not said.is_empty(): for l in str(said[0]).split("\n"): if l.contains("REG_SZ"): o.append(l.get_slice("REG_SZ", 1).strip_edges().replace("\\", "/"))
		"macOS": o.append(home.path_join("Library/Application Support/Steam"))
		_: for p: String in [".steam/steam", ".steam/root", ".steam/debian-installation", ".local/share/Steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam", ".var/app/com.valvesoftware.Steam/data/Steam", "snap/steam/common/.local/share/Steam"]: o.append(home.path_join(p))
	return o

## The other places where this Steam keeps games.
static func libraries(root: String) -> PackedStringArray:
	var o := PackedStringArray(); var re := RegEx.create_from_string("\"(?:path|\\d+)\"\\s+\"([^\"]*[/\\\\][^\"]*)\"")
	for p: String in ["steamapps", "SteamApps", "config"]: for m in re.search_all(FileAccess.get_file_as_string(root.path_join(p).path_join("libraryfolders.vdf")) if FileAccess.file_exists(root.path_join(p).path_join("libraryfolders.vdf")) else ""): o.append(m.get_string(1).replace("\\\\", "/").replace("\\", "/"))
	return o

## Everything that can be found without asking. The likely places come first.
func automatic() -> void:
	busy = true; var libs := {}
	for s in steam():
		if DirAccess.dir_exists_absolute(s): libs[s] = true; for l in libraries(s): libs[l] = true
	for l: String in libs:
		for a: String in ["steamapps", "SteamApps"]:
			var common := l.path_join(a).path_join("common"); if not DirAccess.dir_exists_absolute(common): continue
			for g in DirAccess.get_directories_at(common): if g.to_lower().begins_with("arma") or g.to_lower().begins_with("take on"): look(common.path_join(g), 5)
			look(l.path_join(a).path_join("workshop/content").path_join(ARMA), 5)
	_titles(); look(_home(), 5)
	if OS.get_name() == "Windows": for i in DirAccess.get_drive_count(): look(DirAccess.get_drive_name(i) + "/", 4)
	else: for p: String in ["/mnt", "/media", "/run/media", "/opt/games"]: look(p, 6)
	_titles(); busy = false

func folder(dir: String) -> void:
	busy = true; look(dir, 8); _titles(); busy = false

func look(dir: String, depth: int) -> void:
	if stop or folders > MOST: return
	var d := DirAccess.open(dir); if d == null: return
	d.include_hidden = true; var real := d.get_current_dir(); if _dirs.get(real, -1) >= depth: return      # been here, and at least as deep
	_dirs[real] = depth; folders += 1; _mx.lock(); note = dir; _mx.unlock()
	for f in d.get_files():
		if stop: return
		var l := f.to_lower()
		if l.ends_with(".pbo"): _archive(dir.path_join(f))
		elif l.ends_with(".wrp"): _loose(dir.path_join(f))
	if depth > 0: for s in d.get_directories(): if not s.begins_with(".") and s.to_lower() not in SKIP: look(dir.path_join(s), depth - 1)

func _new(path: String) -> int:                   # its size, or -1 when the same file came up before (the workshop folder is linked into the game's)
	var f := FileAccess.open(path, FileAccess.READ); if f == null: return -1
	var n := f.get_length(); var k := "%s:%d" % [path.get_file().to_lower(), n]; if _files.has(k): return -1
	_files[k] = true; return n

func _archive(path: String) -> void:
	if _new(path) < 0: return
	var p := Pbo.open(path); if p.fail != "": return
	var a := {"path": path, "dir": path.get_base_dir(), "prefix": p.prefix, "cfg": "", "str": []}
	for n: String in ["config.bin", "config.cpp"]: if a.cfg == "" and p.has(n): a.cfg = n
	for n: String in p.names("stringtable.xml") + p.names("stringtable.csv"): a.str.append(n)
	archives.append(a); for n in p.names(".wrp"): _world(a, n, p.peek(n, 64), (p.prefix + "\\" + n).trim_prefix("\\"))

func _loose(path: String) -> void:
	if _new(path) < 0: return
	var dir := path.get_base_dir(); var a := {"path": "", "dir": dir, "prefix": "", "cfg": "", "str": []}
	for n in DirAccess.get_files_at(dir):
		if n.to_lower() in ["config.bin", "config.cpp"]: a.cfg = n
		elif n.to_lower() in ["stringtable.xml", "stringtable.csv"]: a.str.append(n)
	archives.append(a); var f := FileAccess.open(path, FileAccess.READ); _world(a, path.get_file(), f.get_buffer(64), path.get_file().to_lower())

func _world(a: Dictionary, file_: String, head: PackedByteArray, full: String) -> void:
	var i := Wrp.peek(head); var n := file_.replace("\\", "/").get_file().get_basename(); var w := {"a": a, "file": file_, "full": full.to_lower(), "name": n, "title": n.capitalize(), "mod": _mod(a.dir), "size": i.size, "version": i.version, "fail": i.fail, "named": false}
	_mx.lock(); worlds.append(w); _mx.unlock()

## Which game or mod a folder belongs to: ".../@CUP Terrains - Maps/addons" is "@CUP Terrains - Maps". A workshop number is looked up in the mod's own description.
static func _mod(dir: String) -> String:
	var d := dir
	while d.get_file().to_lower() in ["addons", "maps", "expansion", "data"]: d = d.get_base_dir()
	if d.get_file().is_valid_int() and FileAccess.file_exists(d.path_join("meta.cpp")):
		var m := RegEx.create_from_string("name\\s*=\\s*\"([^\"]+)\"").search(FileAccess.get_file_as_string(d.path_join("meta.cpp"))); if m: return m.get_string(1)
	return d.get_file()

# ================================================================ what the configs say about a world
func _read(a: Dictionary, n: String) -> PackedByteArray:
	return FileAccess.get_file_as_bytes((a.dir as String).path_join(n)) if a.path == "" else Pbo.open(a.path).read(n)

func data_of(w: Dictionary) -> PackedByteArray: return _read(w.a, w.file)

func _classes(a: Dictionary) -> Dictionary:
	if not a.has("w"): a["w"] = Rap.only(_read(a, a.cfg), "cfgworlds") if a.cfg != "" else {}
	return a.w

## Archives in the order in which they are likely to know something: the world's own, its neighbours, the rest.
func _near(w: Dictionary, all := true) -> Array[Dictionary]:
	var o: Array[Dictionary] = [w.a]; for a in archives: if a != w.a and a.dir == w.a.dir: o.append(a)
	if all: for a in archives: if a.dir != w.a.dir: o.append(a)
	return o

func _find(w: Dictionary, all := true) -> Array:          # [class name, class]
	var near := _near(w, all)
	for exact: bool in [true, false]:
		for a in near:
			if stop: return []
			var c := _classes(a)
			for k: String in c:
				if not c[k] is Dictionary or not (c[k] as Dictionary).has("worldname"): continue
				var n := str(c[k].worldname).replace("/", "\\").to_lower().trim_prefix("\\"); if n == w.full or not exact and n.get_slice("\\", n.get_slice_count("\\") - 1) == (w.name as String).to_lower() + ".wrp": return [k, c[k]]
	return []

func _titles() -> void:
	for w in list():
		if stop: return
		if w.named: continue
		w.named = true; var f := _find(w, false); if f.is_empty(): continue
		var t := str(f[1].get("description", "")); if t.begins_with("$"): t = _strings({t.trim_prefix("$").to_lower(): ""}, _near(w, false)).values()[0]
		if t != "": _mx.lock(); w.title = t; _mx.unlock()

## Everything the world's own class says. Parts of it may stand in another file or be handed down from another world, and the texts for the names in yet another.
func config_of(w: Dictionary) -> Dictionary:
	var f := _find(w); if f.is_empty(): return {}
	var c: Dictionary = (f[1] as Dictionary).duplicate(); var k: String = f[0]; var near := _near(w)
	for hop in 6:
		var up: String = c.get("", ""); if hop == 0: up = ""
		for a in near:
			var o: Variant = _classes(a).get(k); if not o is Dictionary: continue
			if up == "": up = str(o.get("", ""))
			for q: String in o: if q not in ["", "worldname", "description"] and (not c.has(q) or q == "names" and not _has_names(c)): c[q] = o[q]
		if up in ["", "caworld", "defaultworld", k]: break
		k = up; c[""] = ""
	if _has_names(c):
		var want := {}; var l: Dictionary = (c.names as Dictionary).duplicate(true); c["names"] = l
		for n: String in l: if l[n] is Dictionary and str(l[n].get("name", "")).begins_with("$"): want[str(l[n].name).trim_prefix("$").to_lower()] = ""
		if not want.is_empty():
			want = _strings(want, near)
			for n: String in l: if l[n] is Dictionary and str(l[n].get("name", "")).begins_with("$"): var s: String = want.get(str(l[n].name).trim_prefix("$").to_lower(), ""); if s != "": l[n]["name"] = s
	return c

static func _has_names(c: Dictionary) -> bool: return c.get("names") is Dictionary and (c.names as Dictionary).size() > 1

## English texts for keys like str_loc_x.
func _strings(want: Dictionary, near: Array[Dictionary]) -> Dictionary:
	var left := want.size(); var tables := []; for a in near: for f: String in a.str: tables.append([a, f])
	tables.sort_custom(func(p: Array, q: Array) -> bool: return _rank(p, near[0]) < _rank(q, near[0]))
	for t: Array in tables:
		if left <= 0 or stop: break
		var text := BisReader._str(_read(t[0], t[1])); var got := _csv(text, want) if (t[1] as String).to_lower().ends_with("csv") else _xml(text, want)
		for k: String in got: if want[k] == "" and got[k] != "": want[k] = got[k]; left -= 1
	return want

static func _rank(t: Array, own: Dictionary) -> int: return 0 if t[0] == own else (1 if t[0].dir == own.dir and (t[0].path as String).to_lower().contains("lang") else (2 if t[0].dir == own.dir else (3 if (t[0].path as String).to_lower().contains("lang") else 4)))

static func _xml(t: String, want: Dictionary) -> Dictionary:
	var o := {}; var re := RegEx.create_from_string("(?s)<(English|Original)>(.*?)</\\1>"); var any := RegEx.create_from_string("(?s)<([A-Za-z]+)>([^<]+)</\\1>")
	for m in RegEx.create_from_string("(?i)<Key\\s+ID\\s*=\\s*\"([^\"]+)\"").search_all(t):
		var k := m.get_string(1).to_lower(); if not want.has(k): continue
		var e := t.find("</Key>", m.get_end()); var b := t.substr(m.get_end(), (e if e > 0 else t.length()) - m.get_end()); var best := ""
		for r in re.search_all(b): if best == "" or r.get_string(1) == "English": best = r.get_string(2)
		if best == "": var r := any.search(b); if r: best = r.get_string(2)
		o[k] = best.xml_unescape().strip_edges()
	return o

static func _csv(t: String, want: Dictionary) -> Dictionary:
	var o := {}; var col := 1
	for l in t.split("\n"):
		var f := _fields(l); if f.size() < 2: continue
		if f[0].to_upper() == "LANGUAGE": col = maxi(1, f.find("English")); continue
		var k := f[0].to_lower(); if want.has(k) and f.size() > col: o[k] = f[col]
	return o

static func _fields(l: String) -> PackedStringArray:
	var o := PackedStringArray(); var s := ""; var q := false; var i := 0
	while i < l.length():
		var c := l[i]
		if c == "\"":
			if q and i + 1 < l.length() and l[i + 1] == "\"": s += c; i += 1
			else: q = not q
		elif c == "," and not q: o.append(s.strip_edges()); s = ""
		else: s += c
		i += 1
	o.append(s.strip_edges()); return o

# ================================================================ files by the name the game knows them under
func file(path: String) -> PackedByteArray:
	var p := path.replace("/", "\\").to_lower().trim_prefix("\\"); var c := archives.filter(func(a: Dictionary) -> bool: return a.prefix != "" and p.begins_with(a.prefix + "\\")); c.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return a.prefix.length() > b.prefix.length())
	for a: Dictionary in c: var o := Pbo.open(a.path); var rest := p.substr(a.prefix.length() + 1); if o.has(rest): return o.read(rest)
	return PackedByteArray()

## Newer worlds keep their roads as lines in a shape file.
func roads_of(c: Dictionary) -> Array[Dictionary]:
	var p := str(c.get("newroadsshape", "")); var none: Array[Dictionary] = []; if p == "": return none
	var shp := file(p); if shp.is_empty(): return none
	p = p.replace("\\", "/"); return RoadShapes.read(shp, file(p.get_basename() + ".dbf"), Rap.parse(file(p.get_base_dir().path_join("roadslib.cfg"))))
