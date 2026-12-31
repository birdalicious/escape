class_name Pbo
extends RefCounted
## An Arma add-on archive (.pbo): the list of its files and their contents.

const PACKED := 0x43707273; const HEAD := 0x56657273; const LOCKED := 0x456e6372
var path := ""; var prefix := ""; var files := {}          # lower case name -> [offset, stored size, real size, method]
var start := 0; var fail := ""

static func open(at: String) -> Pbo:
	var o := Pbo.new(); o.path = at; var f := FileAccess.open(at, FileAccess.READ); if f == null: o.fail = "cannot open the file"; return o
	var n := mini(f.get_length(), 1 << 18); var total := f.get_length()
	while true:
		var r := BisReader.new(f.get_buffer(n)); if o._list(r): break
		if n >= total: o.fail = "not a readable archive"; o.files.clear(); return o
		n = mini(n * 4, total); f.seek(0); o.files.clear()
	return o

func _list(r: BisReader) -> bool:
	var at := 0; var first := true
	while true:
		var name_ := r.zstr(); if not r.need(20): return false
		var method := r.u32(); var real := r.u32(); r.u32(); r.u32(); var size := r.u32()
		if name_ == "":
			if first and method == HEAD:
				while true:                                      # pairs of key and value, closed by an empty key
					var k := r.zstr(); if not r.ok(): return false
					if k == "": break
					var v := r.zstr(); if k.to_lower() == "prefix": prefix = v.replace("/", "\\").to_lower().trim_prefix("\\").trim_suffix("\\")
				first = false; continue
			break
		first = false; files[name_.replace("/", "\\").to_lower()] = [at, size, real, method]; at += size
		if files.size() > 400000: return true
	start = r.p; return r.ok()

func has(name_: String) -> bool: return files.has(name_.to_lower())

func read(name_: String) -> PackedByteArray:
	var e: Array = files.get(name_.to_lower(), []); if e.is_empty(): return PackedByteArray()
	if e[3] == LOCKED: fail = "locked by its author"; return PackedByteArray()
	var f := FileAccess.open(path, FileAccess.READ); if f == null: return PackedByteArray()
	f.seek(start + int(e[0])); var d := f.get_buffer(e[1])
	return BisReader.unpack_file(d, e[2]) if e[3] == PACKED and e[2] > 0 and e[2] != e[1] else d

## The first bytes of a file, unpacked if it is packed.
func peek(name_: String, n: int) -> PackedByteArray:
	var e: Array = files.get(name_.to_lower(), []); if e.is_empty() or e[3] == LOCKED: return PackedByteArray()
	if e[3] == PACKED and e[2] > 0 and e[2] != e[1]: return read(name_).slice(0, n)
	var f := FileAccess.open(path, FileAccess.READ); if f == null: return PackedByteArray()
	f.seek(start + int(e[0])); return f.get_buffer(mini(n, e[1]))

func names(ending: String) -> Array[String]:
	var o: Array[String] = []; for k: String in files: if k.ends_with(ending): o.append(k)
	return o
