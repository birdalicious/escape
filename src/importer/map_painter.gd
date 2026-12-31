class_name MapPainter
extends Node
## Draws the paper map (map.png) of an imported world in the style of our own. Needs a graphics card, so it runs in the game's window, not in the worker thread.

const SIZE := 4096; const TILES := 2
const HOUSES := ["house_a", "house_b", "house_c", "house_d", "cottage", "barn", "garage", "shop", "apartment", "office", "church", "factory_hall", "warehouse", "silo", "water_tower", "chimney", "fuel_station", "ruin_house", "castle_ruin", "barracks", "hq_building", "comm_building", "control_tower", "hangar", "aircraft_shelter", "pier"]
var m: ArmaMap

## Draws and saves. Returns false when there is no picture to be had (no window).
func paint(map: ArmaMap, dir: String) -> bool:
	m = map; if DisplayServer.get_name() == "headless": return false
	var vp := SubViewport.new(); vp.size = Vector2i(SIZE, SIZE) / TILES; vp.msaa_2d = Viewport.MSAA_4X; vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS; vp.disable_3d = true; add_child(vp)
	var hb := FileAccess.get_file_as_bytes(dir.path_join("height.bin")); var meta: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(dir.path_join("meta.json"))); if hb.size() != m.res * m.res * 2: return false
	var mat := ShaderMaterial.new(); mat.shader = load("res://src/shaders/paper_map.gdshader"); var g := Image.create_from_data(m.gres, m.gres, false, Image.FORMAT_RGBA8, m.ground); var lk := PackedVector4Array(); for l in m.lakes.slice(0, 32): lk.append(Vector4(l.x, l.z, l.y, l.r))
	for kv: Array in [["height_tex", ImageTexture.create_from_image(Image.create_from_data(m.res, m.res, false, Image.FORMAT_R16, hb))], ["ground_tex", ImageTexture.create_from_image(g)], ["ids_tex", ImageTexture.create_from_image(Image.create_from_data(m.res, m.res, false, Image.FORMAT_RGBA8, m.road))], ["tiles", float(TILES)], ["map_size", m.size], ["h_min", float(meta.height_min)], ["h_range", float(meta.height_max) - float(meta.height_min)], ["px", m.size / SIZE], ["lakes", lk], ["lake_n", lk.size()]]: mat.set_shader_parameter(kv[0], kv[1])
	hb.clear(); var land := ColorRect.new(); land.size = vp.size; land.material = mat; vp.add_child(land); var ink := Ink.new(); ink.m = m; vp.add_child(ink); var out := Image.create_empty(SIZE, SIZE, false, Image.FORMAT_RGB8); var k := SIZE / m.size
	for ty in TILES: for tx in TILES:
		mat.set_shader_parameter("tile", Vector2(tx, ty)); ink.transform = Transform2D(Vector2(k, 0), Vector2(0, k), Vector2(m.half, m.half) * k - Vector2(tx, ty) * float(SIZE / TILES)); ink.queue_redraw()
		for i in 2: await RenderingServer.frame_post_draw
		var im := vp.get_texture().get_image(); if im == null: return false
		im.convert(Image.FORMAT_RGB8); out.blit_rect(im, Rect2i(Vector2i.ZERO, vp.size), Vector2i(tx, ty) * (SIZE / TILES))
	vp.queue_free(); var th := Thread.new(); th.start(func() -> bool: return out.save_png(dir.path_join("map.png")) == OK)
	while th.is_alive(): await get_tree().process_frame
	return th.wait_to_finish()

class Ink extends Node2D:
	var m: ArmaMap

	func _draw() -> void:
		for r in m.runways: var s: Vector2 = Vector2(-r.d.y, r.d.x) * r.hw; var a: Vector2 = r.d * r.hl; draw_colored_polygon(PackedVector2Array([r.c + a + s, r.c + a - s, r.c - a - s, r.c - a + s]), Color8(186, 182, 172) if r.paved else Color8(222, 214, 184))
		var by := {"main": [], "side": [], "track": []}; for e: Dictionary in m.net.edges + m.net.loose: by[e.type].append_array(_shown(e))
		for p: PackedVector2Array in by.track: _dash(p)
		var k := m.size / 15360.0 if m.size > 15360.0 else 1.0           # on larger worlds a pixel covers more ground: keep the lines readable
		for w: Array in [["side", 18.4, Color8(120, 104, 84)], ["main", 35.2, Color8(120, 96, 74)], ["side", 12.4, Color8(253, 230, 122)], ["main", 29.2, Color8(255, 255, 252)], ["main", 20.0, Color8(240, 146, 58)]]: for p: PackedVector2Array in by[w[0]]: draw_polyline(p, w[2], w[1] * k)
		for i in m.items:
			if i[0] not in HOUSES or i.size() > 5: continue
			var s: Array = m.sizes[i[0]]; var r := deg_to_rad(i[3]); var u := Vector2(cos(r), -sin(r)) * (maxf(s[0], 10.0) + 1.5) * 0.5; var v := Vector2(sin(r), cos(r)) * (maxf(s[1], 10.0) + 1.5) * 0.5; if i[0] == "pier": u = u.normalized() * 3.0; v = v.normalized() * 20.0
			var c := Vector2(i[1], i[2]); draw_colored_polygon(PackedVector2Array([c + u + v, c + u - v, c - u - v, c - u + v]), Color8(82, 66, 58))

	func _dash(p: PackedVector2Array) -> void:
		var on := 30.0; var left := on; var ink := true
		for i in p.size() - 1:
			var a := p[i]; var d := p[i].distance_to(p[i + 1]); var t := 0.0
			while t < d - 0.01:
				var s := minf(left, d - t); if ink: draw_line(a.lerp(p[i + 1], t / d), a.lerp(p[i + 1], (t + s) / d), Color8(146, 98, 58), 4.8)
				t += s; left -= s; if left <= 0.01: ink = not ink; left = on if ink else 17.0

	## Tracks we added stop well short of the military sites: the map must not give those away.
	func _shown(e: Dictionary) -> Array:
		if not e.get("new", false): return [e.pts]
		var out := []; var cur := PackedVector2Array()
		for p: Vector2 in e.pts:
			var near := false; for s in m.sites: if s.kind not in ["roadblock", "extraction", "ruin"] and Vector2(s.x, s.z).distance_to(p) < s.r + 150.0: near = true; break
			if not near: cur.append(p); continue
			if cur.size() > 1: out.append(cur)
			cur = PackedVector2Array()
		if cur.size() > 1: out.append(cur)
		return out
