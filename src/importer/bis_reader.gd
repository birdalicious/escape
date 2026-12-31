class_name BisReader
extends RefCounted
## Reads the bytes of a Real Virtuality file (Arma) front to back, including the two ways its big arrays are packed.

var b: PackedByteArray; var p := 0; var lzo := false; var fail := ""

func _init(data := PackedByteArray()) -> void:
	b = data

func left() -> int: return b.size() - p
func ok() -> bool: return fail == ""

func need(n: int) -> bool:
	if fail == "" and n >= 0 and p + n <= b.size(): return true
	if fail == "": fail = "the file ends too early (at byte %d)" % p
	return false

func u8() -> int:
	if not need(1): return 0
	p += 1; return b[p - 1]

func u16() -> int:
	if not need(2): return 0
	p += 2; return b.decode_u16(p - 2)

func u32() -> int:
	if not need(4): return 0
	p += 4; return b.decode_u32(p - 4)

func s32() -> int:
	if not need(4): return 0
	p += 4; return b.decode_s32(p - 4)

func f32() -> float:
	if not need(4): return 0.0
	p += 4; return b.decode_float(p - 4)

func bytes(n: int) -> PackedByteArray:
	if not need(n): return PackedByteArray()
	p += n; return b.slice(p - n, p)

func text(n: int) -> String:
	return _str(bytes(n))

## Text up to the next zero byte.
func zstr() -> String:
	if not need(1): return ""
	var e := b.find(0, p); if e < 0: e = b.size()
	var s := _str(b.slice(p, e)); p = e + 1; return s

static func _str(a: PackedByteArray) -> String:
	for c in a: if c > 127: return a.get_string_from_utf8() if _utf8(a) else a.get_string_from_multibyte_char("windows-1250")
	return a.get_string_from_ascii()

static func _utf8(a: PackedByteArray) -> bool:
	var i := 0
	while i < a.size():
		var c := a[i]; var n := 0 if c < 0x80 else (1 if c & 0xe0 == 0xc0 else (2 if c & 0xf0 == 0xe0 else (3 if c & 0xf8 == 0xf0 else -1)))
		if n < 0 or i + n >= a.size(): return false
		for j in n: if a[i + 1 + j] & 0xc0 != 0x80: return false
		i += n + 1
	return true

## 7 bits per byte, the top bit says that more follows.
func varint() -> int:
	var r := 0; var s := 0
	while ok():
		var c := u8(); r |= (c & 127) << s; s += 7
		if c < 128: break
	return r

## An array of n bytes: stored plainly when it is small, packed otherwise.
func packed(n: int) -> PackedByteArray:
	if n <= 0: return PackedByteArray()
	if n < 1024: return bytes(n)
	return _lzo(n) if lzo else _lzss(n)

func _lzss(n: int) -> PackedByteArray:
	var out := PackedByteArray(); out.resize(n); var o := 0; var flags := 0; var src := b; var ip := p; var end := src.size() - 2
	while o < n:
		flags >>= 1
		if ip > end: fail = "packed data ends too early"; return out
		if flags & 256 == 0: flags = src[ip] | 0xff00; ip += 1
		if flags & 1: out[o] = src[ip]; ip += 1; o += 1
		else:
			var j := src[ip + 1]; var back := src[ip] | (j & 0xf0) << 4; ip += 2; var len := mini((j & 15) + 3, n - o)
			if back == 0: back = 4096
			var from := o - back
			for i in len: out[o] = out[from + i] if from + i >= 0 else 32; o += 1
	p = ip + 4; return out                      # a check sum follows

func _lzo(n: int) -> PackedByteArray:
	var out := PackedByteArray(); out.resize(n); var o := 0; var src := b; var ip := p; var end := src.size() - 3; var st := 0; var t := src[ip]; var len := 0; var dist := 0; var tail := 0
	if t > 17:
		ip += 1; t -= 17; if o + t > n or ip + t > end: fail = "packed data is damaged"; return out
		for i in t: out[o] = src[ip]; o += 1; ip += 1
		st = mini(t, 4)
	while true:
		if ip > end: fail = "packed data ends too early"; return out
		t = src[ip]; ip += 1
		if t < 16:
			if st == 0:
				len = t
				if len == 0:
					while src[ip] == 0: len += 255; ip += 1
					len += 15 + src[ip]; ip += 1
				len += 3; if o + len > n or ip + len > end: fail = "packed data is damaged"; return out
				for i in len: out[o] = src[ip]; o += 1; ip += 1
				st = 4; continue
			tail = t & 3; dist = (2049 if st == 4 else 1) + (t >> 2) + (src[ip] << 2); len = 3 if st == 4 else 2; ip += 1
		elif t >= 64: len = (t >> 5) + 1; dist = 1 + ((t >> 2) & 7) + (src[ip] << 3); tail = t & 3; ip += 1
		else:
			var small := t < 32; len = t & (7 if small else 31)
			if len == 0:
				while src[ip] == 0: len += 255; ip += 1
				len += (7 if small else 31) + src[ip]; ip += 1
			len += 2; var w := src[ip] | src[ip + 1] << 8; ip += 2; tail = w & 3
			if small:
				dist = ((t & 8) << 11) + (w >> 2)
				if dist == 0: break                 # the end mark
				dist += 0x4000
			else: dist = 1 + (w >> 2)
		if dist > o or o + len + tail > n: fail = "packed data is damaged"; return out
		var from := o - dist
		for i in len: out[o] = out[from + i]; o += 1
		for i in tail: out[o] = src[ip]; o += 1; ip += 1
		st = tail
	if o != n: fail = "packed data has the wrong length"
	p = ip; return out

## A whole file that was packed when it was put into the archive (the size is only known from the archive's list).
static func unpack_file(data: PackedByteArray, size: int) -> PackedByteArray:
	var r := BisReader.new(data); var o := r._lzss(size); return o if r.ok() else PackedByteArray()

## The same when nobody wrote down the size: everything up to the check sum in the last four bytes.
static func unpack_blind(data: PackedByteArray) -> PackedByteArray:
	var end := data.size() - 4; var ip := 0; var n := 0; var flags := 0
	while ip < end:                                  # first only measure
		flags >>= 1; if flags & 256 == 0: flags = data[ip] | 0xff00; ip += 1; if ip >= end: break
		if flags & 1: ip += 1; n += 1
		else: n += (data[ip + 1] & 15) + 3; ip += 2
	return unpack_file(data, n) if n > 0 and n < 1 << 30 else PackedByteArray()

## Steps over an array that nobody needs, without writing it anywhere.
func skip_packed(n: int) -> void:
	if n <= 0: return
	if n < 1024: bytes(n); return
	if lzo: _lzo(n); return
	var o := 0; var flags := 0; var src := b; var ip := p; var end := src.size() - 2
	while o < n:
		flags >>= 1
		if ip > end: fail = "packed data ends too early"; return
		if flags & 256 == 0: flags = src[ip] | 0xff00; ip += 1
		if flags & 1: ip += 1; o += 1
		else: o += (src[ip + 1] & 15) + 3; ip += 2
	p = ip + 4
