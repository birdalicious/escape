class_name Wrp
extends RefCounted
## An Arma world (.wrp): land, objects, roads. Reads the binary worlds the games load (OPRW 10 and later) and the editor's 8WVR.
## Arma axes: x east, y up, z north, origin in the south-west corner.

const REC := 15                                  # a stored object: id, model, 4 vectors (right, up, forward, place), flags
var kind := ""; var version := 0; var land := 0; var res := 0; var cell := 0.0; var size := 0.0; var fail := ""
var heights: PackedFloat32Array                 # res * res metres, row 0 = SOUTH edge, sample i sits at i * size / res
var models: PackedStringArray; var materials: PackedStringArray; var peaks := PackedVector3Array(); var count := 0
var ints: PackedInt32Array; var floats: PackedFloat32Array      # the same object records seen as whole numbers and as numbers with fractions
var marks := {}                                  # object id -> [type on the map, outline as 4 corners or empty]
var roads: Array[Dictionary] = []                # {pts: ends in world space, model, id}
var mark_count := {}

func read(data: PackedByteArray, tell := Callable()) -> bool:
	var say := func(f: float) -> void: if tell.is_valid(): tell.call(f)
	var r := BisReader.new(data); kind = r.text(4)
	if kind not in ["OPRW", "8WVR"]: data = BisReader.unpack_blind(data); r = BisReader.new(data); kind = r.text(4)      # some archives pack the whole file
	if kind not in ["OPRW", "8WVR"]:
		fail = "this kind of world file (%s) is not supported" % kind; return false
	if kind == "8WVR": _editable(r)
	else: _binary(r, say)
	if r.fail != "": fail = r.fail
	if fail == "" and (land <= 0 or res <= 0 or heights.size() != res * res): fail = "the land has an odd size"
	return fail == ""

## What the first 64 bytes say: {kind, version, size in metres, fail}.
static func peek(data: PackedByteArray) -> Dictionary:
	var r := BisReader.new(data); var o := {"kind": r.text(4), "version": r.s32(), "size": 0.0, "fail": ""}
	if o.kind == "OPRW":
		if o.version < 10 or o.version > 60: o.fail = "World version %d is not supported" % o.version; return o
		if o.version >= 25: r.u32()
		if o.version >= 12: var n := r.s32(); r.p += 12; o.size = n * r.f32()
		else: o.size = 12800.0
	elif o.kind == "8WVR": var n: int = o.version; r.p += 12; o.version = 8; o.size = n * r.f32()
	else: o.fail = "This kind of world file is not supported"
	if o.fail == "" and (not r.ok() or o.size < 900.0 or o.size > 42000.0): o.fail = "Only worlds between 1 and 40 km across can be imported"
	return o

func _tree(r: BisReader) -> void:                 # a quad tree that is not needed
	if r.u8() == 0: r.p += 4
	else: _branch(r, 0)

func _branch(r: BisReader, depth: int) -> void:
	var m := r.u16(); if not r.ok() or depth > 12: return
	for i in 16:
		if m & (1 << i): _branch(r, depth + 1)
		else: r.p += 4

func _binary(r: BisReader, say: Callable) -> void:
	version = r.s32(); if version < 10 or version > 60: r.fail = "world version %d is not supported" % version; return
	r.lzo = version >= 23; if version >= 25: r.u32()
	land = 256; res = 256; cell = 50.0
	if version >= 12: land = r.s32(); r.s32(); res = r.s32(); r.s32(); cell = r.f32()
	if land <= 0 or land > 8192 or res <= 0 or res > 16384 or cell <= 0.0 or cell > 1000.0: r.fail = "the land has an odd size"; return
	size = land * cell; _tree(r); _tree(r)
	var n := r.s32(); if not r.need(n * 12): return
	for i in n: peaks.append(Vector3(r.f32(), r.f32(), r.f32()))
	_tree(r); say.call(0.03)
	if version < 21: r.skip_packed(land * land * 2)
	if version >= 18: r.skip_packed(res * res)
	say.call(0.10)
	if version >= 22: r.skip_packed(res * res)
	say.call(0.17); heights = r.packed(res * res * 4).to_float32_array(); say.call(0.55); if not r.ok(): return
	n = r.s32(); if not r.need(n): return
	for i in n: materials.append(r.zstr()); r.p += 1
	n = r.s32(); if not r.need(n): return
	for i in n: models.append(r.zstr().to_lower())
	if version >= 15:
		n = r.s32(); if not r.need(n): return
		for i in n: r.zstr(); r.zstr(); r.p += 16
	_tree(r); var osize := r.s32(); _tree(r); r.s32(); r.skip_packed(land * land); r.skip_packed(res * res); say.call(0.66); r.s32(); var rsize := r.s32(); var at := r.p
	if not r.ok(): return
	for i in land * land:
		if r.p + 4 > r.b.size(): r.fail = "the road list ends too early"; break
		n = r.b.decode_s32(r.p); r.p += 4
		for j in n: _road(r)
		if not r.ok(): break
	if rsize > 0 and at + rsize != r.p and at + rsize + osize <= r.b.size(): r.p = at + rsize; r.fail = ""      # trust the length that is written down
	if not r.ok() or not r.need(osize): return
	var rec := 60 if version >= 14 else 56; count = osize / rec; var raw := r.bytes(count * rec); r.p += osize - count * rec
	if rec == 60: ints = raw.to_int32_array(); floats = raw.to_float32_array()
	else:
		for i in count: ints.append_array(raw.slice(i * 56, i * 56 + 56).to_int32_array()); ints.append(0); floats.append_array(raw.slice(i * 56, i * 56 + 56).to_float32_array()); floats.append(0.0)
	say.call(0.75); _marks(r); say.call(1.0)

func _road(r: BisReader) -> void:
	var n := r.u16(); if n > 16 or not r.need(n * 12 + 4): r.fail = "the road list is damaged" if r.ok() else r.fail; return
	var pts := PackedVector3Array(); for i in n: pts.append(Vector3(r.f32(), r.f32(), r.f32()))
	if version >= 24: r.p += n
	var o := {"pts": pts, "id": r.s32(), "model": ""}
	if version >= 16:
		o.model = r.zstr().to_lower(); if not r.need(48): return
		var m: Array[Vector3] = []; for i in 4: m.append(Vector3(r.f32(), r.f32(), r.f32()))
		o["at"] = m[3]; o["dir"] = m[2]
		if n > 0 and m[3].length() > 400.0 and pts[0].length() < 200.0:          # ends given relative to the piece
			for i in n: pts[i] = m[0] * pts[i].x + m[1] * pts[i].y + m[2] * pts[i].z + m[3]
			o.pts = pts
	roads.append(o)

## What the paper map shows for each object, with outlines for houses, walls and roads.
const DOT := [0, 1, 2, 10, 11, 12, 13, 14, 15, 16, 17, 22, 23, 26, 27, 30]
const OUTLINE := [24, 31, 32]; const AREA := [25, 33, 41, 42, 43]; const BLOCK := [3, 4, 8, 9, 18, 19, 20, 21, 28, 29, 36, 37, 38, 39]
func _marks(r: BisReader) -> void:
	var b := r.b; var p := r.p; var end := b.size(); var len := PackedInt32Array(); len.resize(64); len.fill(-1)
	for t: int in DOT: len[t] = 16
	for t: int in OUTLINE: len[t] = 40
	for t: int in AREA: len[t] = 28
	for t: int in BLOCK: len[t] = 44
	len[34] = 24; len[35] = 33
	while p + 8 <= end:
		var t := b.decode_u32(p); var l := len[t] if t < 64 else -1
		if t == 44 and p + 12 <= end: l = 12 + b.decode_u32(p + 8) * 8
		if l < 0 or p + l > end: break
		mark_count[t] = mark_count.get(t, 0) + 1
		if l == 40 or l == 44: marks[b.decode_s32(p + 4)] = [t, b.slice(p + 8, p + 40).to_float32_array()]
		elif l == 16 and t > 2: marks[b.decode_s32(p + 4)] = [t, PackedFloat32Array()]
		elif l == 16: marks[b.decode_s32(p + 4)] = t
		p += l

func _editable(r: BisReader) -> void:
	version = 8; land = r.s32(); r.s32(); res = r.s32(); r.s32(); cell = r.f32(); if land <= 0 or land > 8192 or res <= 0 or res > 16384: r.fail = "the land has an odd size"; return
	size = land * cell; heights = r.bytes(res * res * 4).to_float32_array(); r.p += land * land * 2; var n := r.s32()
	for i in n:
		while r.ok():
			var l := r.u32(); if l == 0: break
			materials.append(r.text(l))
	var seen := {}; var fl := PackedFloat32Array(); fl.resize(REC)
	while r.left() >= 56 and r.ok():
		for i in 12: fl[2 + i] = r.f32()
		var id := r.s32(); var m := r.text(r.u32()).to_lower(); if m == "" or is_nan(fl[11]): break
		if not seen.has(m): seen[m] = models.size(); models.append(m)
		floats.append_array(fl); var k := floats.size() - REC; var il := floats.slice(k, k + REC).to_byte_array(); il.encode_s32(0, id); il.encode_s32(4, seen[m]); ints.append_array(il.to_int32_array()); count += 1
