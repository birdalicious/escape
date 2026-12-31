class_name Rap
extends RefCounted
## Arma config files, binary (config.bin) or as text, as nested dictionaries. Names are lower case, "" holds the parent class.

static func parse(data: PackedByteArray) -> Dictionary:
	if data.size() > 16 and data[1] == 0 and data[2] == 0x72 and data[3] == 0x61 and data[4] == 0x50: data = BisReader.unpack_blind(data)      # packed, and the archive does not say so
	if data.size() > 16 and data[0] == 0 and data[1] == 0x72 and data[2] == 0x61 and data[3] == 0x50: return _body(BisReader.new(data), 16, 0)
	return _text(BisReader._str(data)) if data.size() > 0 else {}

## Only one class of the outermost level: quick for the many configs that hold nothing we need.
static func only(data: PackedByteArray, name_: String) -> Dictionary:
	if data.size() > 16 and data[1] == 0 and data[2] == 0x72 and data[3] == 0x61 and data[4] == 0x50: data = BisReader.unpack_blind(data)
	if data.size() < 16 or data[0] != 0 or data[1] != 0x72: return parse(data).get(name_, {}) if _mentions(data, name_) else {}
	var r := BisReader.new(data); r.p = 16; r.zstr(); var n := r.varint()
	for i in n:
		if not r.ok(): break
		match r.u8():
			0: var k := r.zstr().to_lower(); var at := r.u32(); if k == name_: return _body(r, at, 1)
			1: var t := r.u8(); r.zstr(); _value(r, t)
			2: r.zstr(); _array(r, 0)
			5: r.u32(); r.zstr(); _array(r, 0)
			3, 4: r.zstr()
			_: break
	return {}

static func _mentions(data: PackedByteArray, name_: String) -> bool: return data.size() > 0 and BisReader._str(data).findn(name_) >= 0

static func _body(r: BisReader, at: int, depth: int) -> Dictionary:
	var o := {}; if depth > 24 or at <= 0 or at >= r.b.size(): return o
	r.p = at; o[""] = r.zstr().to_lower(); var n := r.varint(); var subs := []
	for i in n:
		if not r.ok(): break
		match r.u8():
			0: var k := r.zstr().to_lower(); subs.append([k, r.u32()])
			1: var t := r.u8(); var k := r.zstr().to_lower(); o[k] = _value(r, t)
			2: var k := r.zstr().to_lower(); o[k] = _array(r, 0)
			5: r.u32(); var k := r.zstr().to_lower(); o[k] = _array(r, 0)
			3, 4: r.zstr()
			_: r.fail = "unknown entry in a config"
	for s: Array in subs: var back := r.p; o[s[0]] = _body(r, s[1], depth + 1); r.p = back
	return o

static func _value(r: BisReader, t: int) -> Variant:
	match t:
		0, 4: return r.zstr()
		1: return r.f32()
		2: return r.s32()
		3: return _array(r, 1)
		6: r.p += 8; return r.b.decode_s64(r.p - 8) if r.p <= r.b.size() else 0
	r.fail = "unknown value in a config"; return 0

static func _array(r: BisReader, depth: int) -> Array:
	var o := []; var n := r.varint(); if depth > 16: return o
	for i in n:
		if not r.ok(): break
		o.append(_value(r, r.u8()))
	return o

# ---------------------------------------------------------------- the same as text (only plain classes, no macros)
static func _text(t: String) -> Dictionary:
	var root := {"": ""}; var stack: Array[Dictionary] = [root]; var i := 0; var n := t.length()
	while i < n:
		var c := t[i]
		if c in [" ", "\t", "\r", "\n", ";"]: i += 1; continue
		if c == "#" or t.substr(i, 2) == "//": i = _line(t, i); continue
		if t.substr(i, 2) == "/*": var e := t.find("*/", i); i = n if e < 0 else e + 2; continue
		if c == "}":
			i += 1
			if stack.size() > 1: stack.pop_back()
		elif t.substr(i, 6) == "class ":
			var a := t.find("{", i); var b := t.find(";", i); if a < 0 and b < 0: break
			if a < 0 or b >= 0 and b < a: i = b + 1; continue
			var h := t.substr(i + 6, a - i - 6).split(":"); var d := {"": h[1].strip_edges().to_lower() if h.size() > 1 else ""}; stack[-1][h[0].strip_edges().to_lower()] = d; stack.append(d); i = a + 1
		else:
			var e := t.find("=", i); if e < 0: break
			var k := t.substr(i, e - i).strip_edges().to_lower().trim_suffix("+").strip_edges(); var v := _tv(t, e + 1); stack[-1][k.trim_suffix("[]")] = v[0]; i = v[1]
	return root

static func _line(t: String, i: int) -> int:
	var e := t.find("\n", i); return t.length() if e < 0 else e + 1

static func _tv(t: String, i: int) -> Array:
	var n := t.length()
	while i < n and t[i] in [" ", "\t", "\r", "\n"]: i += 1
	if i >= n: return ["", n]
	if t[i] == "\"":
		var s := ""; i += 1
		while i < n:
			if t[i] == "\"":
				if i + 1 < n and t[i + 1] == "\"": s += "\""; i += 2; continue
				i += 1; break
			s += t[i]; i += 1
		return [s, i]
	if t[i] == "{":
		var a := []; i += 1
		while i < n:
			while i < n and t[i] in [" ", "\t", "\r", "\n", ","]: i += 1
			if i >= n: break
			if t[i] == "}": i += 1; break
			var v := _tv(t, i); if int(v[1]) <= i: i += 1; continue
			a.append(v[0]); i = v[1]
		return [a, i]
	var j := i
	while j < n and t[j] not in [";", ",", "}", "\n"]: j += 1
	var w := t.substr(i, j - i).strip_edges(); return [w.to_float() if w.is_valid_float() else w, j]
