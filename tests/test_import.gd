extends BaseTest
## The importer for Arma maps, on files that tools/importer/make_sample.py writes from our own map.
## --dir=folder with samplemap.pbo and samplemap.json   --part=read,unpack,find,convert   --out=folder for the converted map
## --home=folder from make_sample.py --steam, for the search

func run() -> void:
	var parts: PackedStringArray = (args.part if args.get("part", "") != "" else "unpack,read").split(",")
	if "unpack" in parts: _unpack()
	if "read" in parts: _read()
	if "find" in parts: _find()
	if "convert" in parts: _convert()
	if "little" in parts: _little()
	if "job" in parts: await _job()

func _pack_lzss(src: PackedByteArray, spaces: int) -> PackedByteArray:      # only literals, after `spaces` blanks taken from the empty window
	var o := PackedByteArray(); var items: Array[PackedByteArray] = []; var sum := 32 * spaces; var n := spaces
	while n > 0:
		var l := mini(n, 18); if n - l in [1, 2]: l -= 3 - (n - l)
		items.append(PackedByteArray([200, l - 3])); n -= l
	for c in src: items.append(PackedByteArray([c])); sum += c
	for i in range(0, items.size(), 8):
		var f := 0; var body := PackedByteArray()
		for j in range(i, mini(i + 8, items.size())): if items[j].size() == 1: f |= 1 << (j - i)
		for j in range(i, mini(i + 8, items.size())): body.append_array(items[j])
		o.append(f); o.append_array(body)
	o.resize(o.size() + 4); o.encode_u32(o.size() - 4, sum); return o

func _unpack() -> void:
	var src := "Blobs like warm soup and dry socks. ".repeat(60).to_ascii_buffer(); var want := " ".repeat(40).to_ascii_buffer(); want.append_array(src); var pk := _pack_lzss(src, 40)
	var r := BisReader.new(pk); check(r.packed(want.size()) == want and r.ok() and r.left() == 0, "text that starts with blanks from the empty window", r.fail)
	check(BisReader.unpack_blind(pk) == want, "the same without knowing the size"); r = BisReader.new(pk); r.skip_packed(want.size()); check(r.left() == 0, "stepping over it ends at the same place")
	r = BisReader.new(pk.slice(0, 900)); r.packed(want.size()); check(not r.ok(), "a cut-off file is reported", r.fail)
	r = BisReader.new(PackedByteArray([0x80, 0x01, 5])); check(r.varint() == 128 and r.u8() == 5, "7-bit numbers")
	check(BisReader._str(PackedByteArray([0x50, 0xc3, 0xa9])) == "P" + char(0xe9), "UTF-8 names", BisReader._str(PackedByteArray([0x50, 0xc3, 0xa9])))
	var t := "class CfgWorlds { class CAWorld; class Chern : CAWorld { worldName = \"\\ca\\chern\\chern.wrp\"; pos[] = {1, 2.5, {\"a\", -3}}; // note\n class Names { class City_X { name=\"Say \"\"hi\"\"\"; type=\"NameCity\"; }; }; }; };"
	var c := Rap.parse(t.to_ascii_buffer()); var w: Dictionary = c.get("cfgworlds", {}).get("chern", {}); check(w.get("", "") == "caworld" and w.get("worldname") == "\\ca\\chern\\chern.wrp" and str(w.get("pos")) == "[1.0, 2.5, [\"a\", -3.0]]" and w.names.city_x.name == "Say \"hi\"" and w.names.city_x.type == "NameCity", "a config as plain text", str(w))

func _read() -> void:
	var dir: String = args.get("dir", ""); if dir == "": print("  (no --dir, reading is not tested)"); return
	var f: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(dir + "/samplemap.json")); var t := Time.get_ticks_msec()
	var p := Pbo.open(dir + "/samplemap.pbo"); check(p.fail == "" and p.prefix == "ca\\samplemap" and p.files.size() == 4, "the archive's list", "%s %s %s" % [p.fail, p.prefix, p.files.keys()])
	check(p.read("data\\readme.txt").get_string_from_ascii() == "made from our own map ".repeat(60), "a packed file in the archive")
	var c := Rap.parse(p.read("config.bin")); var w: Dictionary = c.cfgworlds.samplemap; check(w[""] == "caworld" and w.worldname == "\\ca\\samplemap\\samplemap.wrp" and w.names.size() == int(f.names) + 1 and (w.ilsposition as Array).size() == 2, "the binary config", "%d names, ils %s" % [w.names.size() - 1, w.get("ilsposition")])
	print("        archive and config: %d ms" % (Time.get_ticks_msec() - t)); t = Time.get_ticks_msec(); var data := p.read("samplemap.wrp"); print("        reading the file: %d ms" % (Time.get_ticks_msec() - t)); t = Time.get_ticks_msec()
	var o := Wrp.new(); var ok := o.read(data); print("        reading the world: %d ms" % (Time.get_ticks_msec() - t)); check(ok, "the world file is read to the end", o.fail)
	check(o.version == int(f.version) and o.land == int(f.land) and o.res == int(f.terr) and is_equal_approx(o.size, f.size), "sizes", "v%d land %d terrain %d, %.0f m" % [o.version, o.land, o.res, o.size])
	var s := 0.0; var a := INF; var b := -INF
	for v in o.heights: s += v; a = minf(a, v); b = maxf(b, v)
	check(absf(s - float(f.hsum)) < 1.0 and is_equal_approx(a, f.hmin) and is_equal_approx(b, f.hmax), "every height", "sum %.2f, %.2f to %.2f m" % [s, a, b])
	check(o.count == int(f.objects) and o.models.size() == int(f.models), "objects and models", "%d objects, %d models" % [o.count, o.models.size()]); check(o.roads.size() == int(f.roads), "road pieces", str(o.roads.size()))
	var m := 0; for k: int in o.mark_count: m += o.mark_count[k]
	check(m == int(f.marks), "map symbols", "%d %s" % [m, o.mark_count]); check(o.peaks.size() == 2 and o.peaks[0].is_equal_approx(Vector3(100, 20, 100)), "peaks")
	# every object stands on the ground: that only works out when positions, heights and axes are understood the same way
	var bad := 0; var n := 0; var st := o.size / o.res
	for i in range(0, o.count, 97):
		var x := o.floats[i * 15 + 11] / st; var z := o.floats[i * 15 + 13] / st; var xi := clampi(int(x), 0, o.res - 2); var zi := clampi(int(z), 0, o.res - 2); var u := x - xi; var v := z - zi; var k := zi * o.res + xi
		var h := lerpf(lerpf(o.heights[k], o.heights[k + 1], u), lerpf(o.heights[k + o.res], o.heights[k + o.res + 1], u), v); n += 1; if absf(h - o.floats[i * 15 + 12]) > 2.5: bad += 1
	check(bad < n * 0.02, "objects stand on the ground", "%d of %d are off by more than 2.5 m" % [bad, n])

# ================================================================ the whole job, as the import screen starts it
## --good=folder with a sound world, --bad=folders with damaged ones
func _run_job(dir: String, stop_at := 2.0) -> ImportJob:
	await get_tree().process_frame; var f := WorldFinder.new(); f.folder(dir); var l := f.list(); if l.is_empty(): return null
	var j := ImportJob.new(f, l[0]); var end := [false]; j.done.connect(func(_e: String) -> void: end[0] = true); get_tree().root.add_child(j); var t := Time.get_ticks_msec()
	while not end[0] and Time.get_ticks_msec() - t < 150000: await get_tree().process_frame; if j.part >= stop_at and not j.stopped: j.stop()
	if not end[0]: j.err = "no end after 150 s"
	return j

func _files(dir: String) -> PackedStringArray: return DirAccess.get_files_at(dir) if DirAccess.dir_exists_absolute(dir) else PackedStringArray()

func _job() -> void:
	var j := await _run_job(args.good); if not check(j != null and j.err == "", "a whole import runs through", j.err if j else "no world found"): return
	var dir := j.out; var raw := j.raw; j.queue_free(); print("        ", dir, " ", _files(dir)); check(_files(dir).size() == ImportJob.PARTS.size() - 1 and not DirAccess.dir_exists_absolute(raw), "every file is in its place (a map picture needs a window)"); check(ImportScreen.imported().any(func(m: Dictionary) -> bool: return m.dir == dir and m.prison), "and the menu offers it")
	var was := FileAccess.get_md5(dir + "objects.json"); var at := FileAccess.get_modified_time(dir + "meta.json"); j = await _run_job(args.good, 0.5); check(j.err == "Stopped." and not DirAccess.dir_exists_absolute(raw), "an import can be stopped halfway", j.err); j.queue_free()
	check(FileAccess.get_md5(dir + "objects.json") == was and FileAccess.get_modified_time(dir + "meta.json") == at, "the older import is still whole")
	for b in (args.get("bad", "") as String).split(",", false):
		j = await _run_job(b)
		if j == null: print("        %s: not even found" % b.get_file()); continue
		check(j.err.length() > 12 and not DirAccess.dir_exists_absolute(j.out) and not DirAccess.dir_exists_absolute(j.raw), "%s: a clear message and nothing left behind" % b.get_file(), j.err); j.queue_free()
	var mine := FileAccess.open(dir + "my notes.txt", FileAccess.WRITE); mine.store_string("keep me"); mine.close(); ImportJob.remove(dir); check(_files(dir) == PackedStringArray(["my notes.txt"]), "removing a map leaves other files alone", str(_files(dir)))
	DirAccess.remove_absolute(dir + "my notes.txt"); ImportJob.remove(dir); check(not DirAccess.dir_exists_absolute(dir), "and the folder goes once it is empty")

# ================================================================ little worlds, made up here
func _world(res: int, cell: float, land: Callable) -> Wrp:
	var o := Wrp.new(); o.kind = "OPRW"; o.version = 20; o.land = res; o.res = res; o.cell = cell; o.size = res * cell; o.heights.resize(res * res)
	for z in res: for x in res: o.heights[z * res + x] = land.call(x * cell, z * cell)
	return o

func _thing(o: Wrp, model: String, at: Vector3, dir := Vector2(0, 1), size := 1.0) -> void:
	var m := o.models.find(model); if m < 0: m = o.models.size(); o.models.append(model)
	var f := PackedFloat32Array([0.0, 0.0, dir.y * size, 0.0, -dir.x * size, 0.0, size, 0.0, dir.x * size, 0.0, dir.y * size, at.x, at.y, at.z, 0.0]); var i := f.to_byte_array(); i.encode_s32(0, 1000 + o.count); i.encode_s32(4, m); o.floats.append_array(f); o.ints.append_array(i.to_int32_array()); o.count += 1

func _road_piece(o: Wrp, model: String, a: Vector2, b: Vector2) -> void:
	o.roads.append({"pts": PackedVector3Array([Vector3(a.x, 5, a.y), Vector3(b.x, 5, b.y)]), "model": model, "id": 5000 + o.roads.size()})

const LITTLE := "user://maps/_import_little"

func _little() -> void:
	_worlds(args.get("out", LITTLE)); if args.has("out"): return
	for n: String in ["grass", "strait", "sea", "nan", "riddles"]: ImportJob.remove(LITTLE + "/" + n)
	DirAccess.remove_absolute(LITTLE); check(not DirAccess.dir_exists_absolute(LITTLE), "the made-up worlds are gone again")

func _worlds(out: String) -> void:
	var m := ArmaMap.new()
	var err := m.convert_world(_world(256, 8.0, func(x: float, z: float) -> float: return 20.0 + sin(x * 0.012) * 2.0 + cos(z * 0.009) * 2.0), {}, "Nothing But Grass", out + "/grass"); check(err == "", "a world of nothing but grass", err)
	if err == "": args["least"] = "tiny"; _sites(m, _json(out + "/grass/locations.json"))
	# a strait with a road that ends on both sides, and a bridge
	m = ArmaMap.new(); var w := _world(512, 4.0, func(_x: float, z: float) -> float: return clampf((absf(z - 1000.0) - 45.0) * 0.35, -6.0, 12.0)); var z := 100.0
	while z < 1900.0:
		if z < 930.0 or z > 1045.0: _road_piece(w, "ca\\roads2\\asf2_25.p3d", Vector2(900, z), Vector2(900, z + 25.0))
		else: _thing(w, "ca\\roads2\\bridge\\bridge_asf2_25.p3d", Vector3(900, 4, z + 12.5))
		z += 25.0
	err = m.convert_world(w, {}, "The Strait", out + "/strait"); check(err == "", "a world with a strait", err); if err != "": return
	check(m.stats.roads.parts == 1 and m.bridges.size() == 4, "the bridge ties both shores together", "%s, %d bridge parts" % [m.stats.roads, m.bridges.size()]); var low := INF; for e in m.net.edges: for i in range(1, e.pts.size()): for k in 5: var q: Vector2 = (e.pts[i - 1] as Vector2).lerp(e.pts[i], k / 5.0); low = minf(low, m.y(q.x, q.y))
	check(low > 0.8, "on a dam that stays dry", "lowest road %.2f m" % low); check(m.y(-300.0, m.oz - 1000.0) < -3.0, "with the sea beside it", "%.1f m" % m.y(-300.0, m.oz - 1000.0))
	# all under water, no land at all; heights that are no numbers
	m = ArmaMap.new(); err = m.convert_world(_world(256, 8.0, func(_x: float, _z: float) -> float: return -20.0), {}, "Sea", out + "/sea"); check(err != "", "a world of nothing but sea is turned away", err)
	m = ArmaMap.new(); err = m.convert_world(_world(256, 8.0, func(_x: float, _z: float) -> float: return NAN), {}, "Nonsense", out + "/nan"); check(err != "", "nonsense is turned away", err)
	# a world whose names mean nothing to us
	m = ArmaMap.new(); w = _world(256, 8.0, func(_x: float, _z: float) -> float: return 15.0); for i in 400: _thing(w, "mod\\stuff\\qx%d.p3d" % (i % 40), Vector3(300 + (i % 20) * 60, 15, 300 + (i / 20) * 60))
	err = m.convert_world(w, {}, "Riddles", out + "/riddles"); check(err == "" and (m.stats.unknown as Array).size() == 40, "unknown things are left out and listed", "%d names" % (m.stats.unknown as Array).size()); check(FileAccess.get_file_as_string(out + "/riddles/report.txt").contains("qx39.p3d"), "in the report too")

const OURS := "res://assets/terrain/gloopnarus/"

## Converts the sample and compares it with the map it was made from. --roads=net|outline|none and --nonames=1 say what the sample leaves out.
## --other=1: the sample is a part of our map or stretched, so only what must hold for every map is checked.
func _convert() -> void:
	var dir: String = args.get("dir", ""); if dir == "": return
	var out: String = args.get("out", "user://maps/_import_test"); var f := WorldFinder.new(); f.folder(dir); var l := f.list().filter(func(w: Dictionary) -> bool: return (w.a.path as String).ends_with("samplemap.pbo")); if not check(l.size() == 1, "the world is found"): return
	var o := Wrp.new(); check(o.read(f.data_of(l[0])), "the world is read", o.fail); var t := Time.get_ticks_msec()
	var m := ArmaMap.new(); var err := m.convert_world(o, f.config_of(l[0]), l[0].title, out, func(s: String, f: float) -> void: if args.has("v"): print("        %3d%% %s" % [int(f * 100.0), s])); if not check(err == "", "the world is converted in %.1f s" % ((Time.get_ticks_msec() - t) / 1000.0), err): return
	for k: String in m.stats: if args.has("v") or k in ["roads", "houses", "sites", "places", "runways", "unknown"]: print("        %s: %s" % [k, str(m.stats[k]).left(600)])
	_compare(m, out)

func _json(path: String) -> Variant: return JSON.parse_string(FileAccess.get_file_as_string(path))

func _compare(m: ArmaMap, out: String) -> void:
	var roads: String = args.get("roads", "net"); var ma: Dictionary = _json(OURS + "meta.json"); var mb: Dictionary = _json(out + "/meta.json"); var n := int(mb.height_res)
	for f: Array in [["height.bin", n * n * 2], ["ground.bin", int(mb.ground_res) * int(mb.ground_res) * 4], ["roads.bin", int(mb.roads_res) * int(mb.roads_res) * 4]]: var fa := FileAccess.open(out + "/" + f[0], FileAccess.READ); check(fa != null and fa.get_length() == f[1], f[0] + " has the right size", str(fa.get_length() if fa else -1))
	if args.has("other"):
		_sites(m, _json(out + "/locations.json")); _roadside(m, out); var all := 0.0; for e in m.net.edges: all += RoadNet.length(e.pts)
		check(m.stats.roads.loose_m < all * 0.05, "the roads hang together", "%s, %.1f km in all" % [m.stats.roads, all / 1000.0]); check(m.stats.houses.built > m.stats.houses.asked * 0.97, "all the houses", "%d of %d" % [m.stats.houses.built, m.stats.houses.asked]); return
	# the land, half a texel to the side: samples of an Arma world sit on the corners of its squares
	var a := FileAccess.get_file_as_bytes(OURS + "height.bin"); var b := FileAccess.get_file_as_bytes(out + "/height.bin"); var ka: float = (ma.height_max - ma.height_min) / 65535.0; var kb: float = (mb.height_max - mb.height_min) / 65535.0; var sum := 0.0; var k := 0; var off := 0
	if check(int(ma.height_res) == n, "the same number of heights", str(n)):
		for z in range(8, n - 8, 29): for x in range(8, n - 8, 29): var d: float = (a.decode_u16(((z + 1) * n + x - 1) * 2) * ka + ma.height_min) - (b.decode_u16((z * n + x) * 2) * kb + mb.height_min); sum += d * d; k += 1; off += 1 if absf(d) > 1.0 else 0
		check(sqrt(sum / k) < 0.45 and off < k * 0.012, "the land is where it was", "rms %.3f m, %d of %d spots are more than 1 m off" % [sqrt(sum / k), off, k])
	var ia := FileAccess.get_file_as_bytes(OURS + "trees_index.bin").to_int32_array(); var ib := FileAccess.get_file_as_bytes(out + "/trees_index.bin").to_int32_array(); var pa := 0; var pb := 0
	for i in range(4, ia.size(), 5): pa += ia[i]
	for i in range(4, ib.size(), 5): pb += ib[i]
	check(absf(pb - pa) < pa * 0.02, "all the trees", "%d of %d" % [pb, pa]); check(m.stats.houses.built > m.stats.houses.asked * 0.97, "all the houses", "%d of %d" % [m.stats.houses.built, m.stats.houses.asked]); check((m.stats.unknown as Array).is_empty(), "no name is a riddle", str(m.stats.unknown))
	var la: Array = _json(OURS + "locations.json"); var lb: Array = _json(out + "/locations.json"); var lost := []; var far := 0.0; var towns := lb.filter(func(l: Dictionary) -> bool: return l.kind == "town")
	if args.has("nonames"): check(towns.size() >= 12 and towns.all(func(l: Dictionary) -> bool: return l.name != ""), "towns are found by their houses and get names", "%d: %s" % [towns.size(), towns.map(func(l: Dictionary) -> String: return l.name)])
	else:
		for l: Dictionary in la:
			if l.kind != "town" or l.size == "hamlet": continue
			var hit := towns.filter(func(q: Dictionary) -> bool: return q.name == l.name); if hit.is_empty(): lost.append(l.name); continue
			far = maxf(far, Vector2(hit[0].x - l.x, hit[0].z - l.z).length())
		check(lost.is_empty() and far < 120.0, "every town keeps its name and place", "lost %s, at most %.0f m off" % [lost, far])
	_net(m, la, out, roads); _sites(m, lb)
	_roadside(m, out)

## Nothing grows or stands on a road.
func _roadside(m: ArmaMap, out: String) -> void:
	var ib := FileAccess.get_file_as_bytes(out + "/trees_index.bin").to_int32_array()
	var bad := 0; var tr := FileAccess.get_file_as_bytes(out + "/trees.bin").to_float32_array(); var looked := 0
	for i in range(0, ib.size(), 5):
		for q in range(ib[i + 3], ib[i + 3] + ib[i + 4], 17): looked += 1; bad += 1 if m.road_dist((ib[i] + 0.5) * 128.0 - m.half + tr[q * 12 + 3], (ib[i + 1] + 0.5) * 128.0 - m.half + tr[q * 12 + 11]) < 0.0 else 0
	check(bad == 0, "no tree on a road", "%d of %d" % [bad, looked]); bad = 0; var which := {}
	for i in m.items: if i[0] in MapPainter.HOUSES and i[0] != "pier" and m.road_dist(i[1], i[2]) < 0.5: bad += 1; which[i[0]] = which.get(i[0], 0) + 1
	check(bad == 0, "no house on a road", str(which))

func _net(m: ArmaMap, _la: Array, out: String, roads: String) -> void:
	var ra: Dictionary = _json(OURS + "roads.json"); var g: Dictionary = _json(out + "/roads.json"); var want := 0.0; var got := 0.0; var miss := 0; var asked := 0; var wrong := 0; check(m.stats.roads.parts == 1 and not (g.edges as Array).is_empty(), "one net of roads that hangs together", str(m.stats.roads))
	for e: Dictionary in ra.edges: for i in range(1, e.pts.size()): want += Vector2(e.pts[i][0], e.pts[i][1]).distance_to(Vector2(e.pts[i - 1][0], e.pts[i - 1][1]))
	for e in m.net.edges: if not e.new: got += RoadNet.length(e.pts)
	if roads == "none": check(got < 200.0, "a world without roads gets only our tracks", "%.0f m" % got); return
	for e: Dictionary in ra.edges:
		var q := Vector2(e.pts[e.pts.size() / 2][0], e.pts[e.pts.size() / 2][1]) + Vector2(0.5, -0.5) * m.size / m.w.res; asked += 1; if m.road_dist(q.x, q.y) > 0.3: miss += 1; continue      # everything sits half a square of the source to the side
		var r := m.net.nearest(q, 40.0); if r.is_empty(): continue
		if m.net.edges[r[0]].type != e.type: wrong += 1
	check(absf(got - want) < want * 0.06, "their length", "%.1f of %.1f km" % [got / 1000.0, want / 1000.0]); check(miss < asked * 0.05, "they run where they ran", "%d of %d are missing" % [miss, asked]); check(wrong < asked * 0.08, "and are of the same kind", "%d of %d differ" % [wrong, asked])

const FEW := {"prison": 1, "base_minor": 1, "extraction": 1, "mortar": 1}      # a world of 2 km cannot hold more
const SOME := {"prison": 1, "base_major": 1, "base_minor": 1, "depot_vehicle": 2, "depot_ammo": 2, "comms": 1, "mortar": 3, "camp": 2, "extraction": 2}      # one of 5 km
const LEAST := {"prison": 1, "base_major": 1, "base_minor": 2, "depot_vehicle": 2, "depot_ammo": 2, "comms": 2, "mortar": 4, "camp": 4, "extraction": 3}
func _sites(m: ArmaMap, l: Array) -> void:
	var n := {}; var ids := {}; for q: Dictionary in l: n[q.kind] = n.get(q.kind, 0) + 1; ids[q.id] = true
	var least: Dictionary = {"tiny": FEW, "small": SOME}.get(args.get("least", ""), LEAST); var few := []; for k: String in least: if n.get(k, 0) < least[k]: few.append("%s %d" % [k, n.get(k, 0)])
	check(few.is_empty(), "enough of every kind of place", str(n) if few.is_empty() else "too few: %s" % [few]); check(ids.size() == l.size(), "every place has its own id"); var bad := []; var wet := []; var steep := []
	for q: Dictionary in l:
		if q.kind == "prison" and (q.slots.get("cells", []).size() != 6 or not m.items.any(func(i: Array) -> bool: return i[0] == "prison_block" and Vector2(i[1] - q.x, i[2] - q.z).length() < q.radius)): bad.append(q.id)
		if q.kind in ["town", "extraction", "farm"]: continue
		if absf(m.y(q.x, q.z) - q.y) > 1.5: bad.append(q.id)
		for k: String in ["park", "static", "guard"]:
			for s: Dictionary in q.slots.get(k, []):
				if s.y < 0.2: wet.append("%s %s" % [q.id, k])
				if k == "park" and m.slope(s.x, s.z, 3.0) > 0.25: steep.append("%s %.2f" % [q.id, m.slope(s.x, s.z, 3.0)])
	check(bad.is_empty(), "prisons have their cells and places stand on the ground", str(bad)); check(wet.is_empty(), "nobody stands in the water", str(wet)); check(steep.is_empty(), "vehicles park on level ground", str(steep))

## The search in a make-believe home folder: Steam's second library, a workshop mod in several archives, a link that leads to the same files.
func _find() -> void:
	var home: String = args.get("home", ""); if home == "": print("  (no --home, the search is not tested)"); return
	var j: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(home + "/steam.json")); var was := OS.get_environment("HOME"); OS.set_environment("HOME", home); var t := Time.get_ticks_msec(); var f := WorldFinder.new(); f.automatic(); OS.set_environment("HOME", was)
	var l := f.list(); print("        %d folders, %d archives, %d worlds in %d ms" % [f.folders, f.archives.size(), l.size(), Time.get_ticks_msec() - t]); for w in l: print("        ", w.title, " | ", w.mod, " | ", w.size, " m | v", w.version, " | ", w.fail)
	check(l.size() == 2, "each world is listed once, although a link leads to it as well", str(l.size())); if l.is_empty(): return
	var a: Dictionary = l[0]; check(a.title == "Sample Land, the wide one" and a.mod in ["Sample Terrains - Maps", "@Sample Terrains"] and is_equal_approx(a.size, j.size) and a.fail == "", "title from another archive's text table, the mod's name, the size", str([a.title, a.mod, a.size]))
	check(l[1].title == "Old Isle" and l[1].fail != "" and l[1].mod == "@Old Mod", "a world of an unknown version is named and refused", str([l[1].title, l[1].fail, l[1].mod]))
	t = Time.get_ticks_msec(); var c := f.config_of(a); var n: Dictionary = c.get("names", {}); check(n.size() == int(j.names) + 1, "place names come from the parent class in another archive", str(n.size() - 1))
	var raw := 0; for k: String in n: if n[k] is Dictionary and str(n[k].get("name", "")).begins_with("$"): raw += 1
	check(raw == 0, "every text key has its English word", "%d left" % raw); check((c.get("ilsposition", []) as Array).size() == 2, "the runway is handed down as well", str(c.get("ilsposition"))); t = Time.get_ticks_msec(); var r := f.roads_of(c); print("        roads: %d ms" % (Time.get_ticks_msec() - t)); var by := {}; for e in r: by[e.type] = by.get(e.type, 0) + 1
	check(r.size() == int(j.edges) and by.get("main", 0) > 5 and by.get("side", 0) > 20 and by.get("track", 0) > 20 and r[0].pts[0].x > 0.0 and r[0].pts[0].x < j.size, "roads from the shape file", "%d %s %s" % [r.size(), by, r[0].pts[0] if not r.is_empty() else ""])
	var g := WorldFinder.new(); g.folder(home + "/Documents"); check(g.list().size() == 1, "one chosen folder", str(g.list().size())); g = WorldFinder.new(); g.folder(home + "/Pictures"); check(g.list().is_empty() and not g.busy, "a folder without worlds, and a broken archive")
	if args.get("full", "") == "": return
	var o := Wrp.new(); check(o.read(f.data_of(a)), "the found world is read", o.fail); var m := ArmaMap.new(); m.shapes = r; var out: String = args.get("out", "user://maps/_import_test"); var err := m.convert_world(o, c, a.title, out, func(s: String, v: float) -> void: print("        %3d%% %s" % [int(v * 100.0), s])); check(err == "", "and converted", err)
	for k: String in ["roads", "sites", "places", "runways", "unknown"]: print("        %s: %s" % [k, str(m.stats.get(k)).left(500)])
	check(m.stats.roads.parts == 1 and m.stats.roads.loose_m == 0, "all roads are one net", str(m.stats.roads))
