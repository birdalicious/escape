class_name RoadShapes
extends RefCounted
## Roads of newer Arma worlds: lines in a shape file (roads.shp), their kind in a table beside it (roads.dbf) and what the kinds mean in roadslib.cfg.

## [{pts: PackedVector2Array (x east, y north), type, w, line: true}]
static func read(shp: PackedByteArray, dbf: PackedByteArray, lib: Dictionary) -> Array[Dictionary]:
	var out: Array[Dictionary] = []; if shp.size() < 100: return out
	if shp[0] != 0 or shp[2] != 0x27: shp = BisReader.unpack_blind(shp)
	if dbf.size() > 0 and dbf[0] != 3: dbf = BisReader.unpack_blind(dbf)
	if shp.size() < 100: return out
	var ids := _ids(dbf); var kinds := {}; var types: Dictionary = {}; for k: String in lib: if k.to_lower() == "roadtypeslibrary": types = lib[k]
	for k: String in types:
		if not types[k] is Dictionary: continue
		var d: Dictionary = types[k]; var num := k.trim_prefix("road").to_int(); var map := str(d.get("map", "")).to_lower(); if map == "" or map.contains("hide"): continue
		kinds[num] = ["main" if map.contains("main") else ("track" if map.contains("track") or map.contains("trail") else "side"), float(d.get("width", 6.0))]
	var p := 100; var row := 0
	while p + 12 <= shp.size():
		var n := (shp[p + 4] << 24 | shp[p + 5] << 16 | shp[p + 6] << 8 | shp[p + 7]) * 2; var b := p + 8; p = b + n; row += 1
		if n < 48 or b + n > shp.size() or shp.decode_s32(b) not in [3, 13, 23]: continue
		var kind: Array = kinds.get(ids[row - 1] if row <= ids.size() else -1, []); if kind.is_empty() and not kinds.is_empty() and not ids.is_empty(): continue
		if kind.is_empty(): kind = ["side", 6.0]
		var parts := shp.decode_s32(b + 36); var pts := shp.decode_s32(b + 40); if parts < 1 or parts > 4096 or pts < 2 or 44 + parts * 4 + pts * 16 > n: continue
		for k in parts:
			var i0 := shp.decode_s32(b + 44 + k * 4); var i1 := shp.decode_s32(b + 48 + k * 4) if k < parts - 1 else pts; var line := PackedVector2Array(); if i0 < 0 or i1 > pts: continue
			for i in range(i0, i1): var q := b + 44 + parts * 4 + i * 16; line.append(Vector2(shp.decode_double(q) - 200000.0, shp.decode_double(q + 8)))
			if line.size() > 1: out.append({"pts": line, "type": kind[0], "w": kind[1], "line": true})
	var shift := 0; for o in out: if o.pts[0].x < -100000.0: shift += 1
	if shift > out.size() / 2:                              # a file without the usual offset
		for o in out:
			var l: PackedVector2Array = o.pts
			for i in l.size(): l[i].x += 200000.0
			o.pts = l
	return out

static func _ids(d: PackedByteArray) -> PackedInt32Array:
	var o := PackedInt32Array(); if d.size() < 33: return o
	var n := d.decode_u32(4); var head := d.decode_u16(8); var rec := d.decode_u16(10); var at := 1; var p := 32; var from := -1; var w := 0
	while p + 32 <= mini(head, d.size()) and d[p] != 13:
		var nm := d.slice(p, p + 11).get_string_from_ascii().to_upper(); if nm == "ID" or from < 0 and nm.contains("ID"): from = at; w = d[p + 16]
		at += d[p + 16]; p += 32
	if from < 0 or rec < 1: return o
	for i in n:
		var q := head + i * rec + from; if q + w > d.size(): break
		o.append(int(d.slice(q, q + w).get_string_from_ascii().strip_edges().to_float()))
	return o
