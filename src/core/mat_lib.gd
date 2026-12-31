class_name MatLib
## Turns the material names used in the GLB models into shared game materials.
## Faction-coloured names (paint, uniform, gear, skin...) depend on the palette.

const BASE := {
	"metal": [Color(0.46, 0.47, 0.48), 0.85, 0.38], "metal_dark": [Color(0.115, 0.118, 0.125), 0.5, 0.42],
	"metal_worn": [Color(0.27, 0.27, 0.27), 0.8, 0.45], "chrome": [Color(0.85, 0.85, 0.86), 1.0, 0.12],
	"brass": [Color(0.78, 0.55, 0.2), 0.9, 0.32], "copper": [Color(0.7, 0.36, 0.2), 0.9, 0.35],
	"polymer_black": [Color(0.085, 0.087, 0.092), 0.0, 0.55], "polymer_tan": [Color(0.52, 0.42, 0.28), 0.0, 0.6],
	"polymer_green": [Color(0.2, 0.24, 0.15), 0.0, 0.6], "rubber": [Color(0.045, 0.045, 0.047), 0.0, 0.9],
	"wood": [Color(0.42, 0.23, 0.11), 0.0, 0.5], "wood_light": [Color(0.66, 0.48, 0.29), 0.0, 0.75],
	"wood_dark": [Color(0.22, 0.13, 0.07), 0.0, 0.7], "leather": [Color(0.24, 0.13, 0.07), 0.0, 0.65],
	"canvas": [Color(0.42, 0.40, 0.29), 0.0, 0.95], "sandbag": [Color(0.56, 0.48, 0.33), 0.0, 0.97],
	"white": [Color(0.88, 0.88, 0.86), 0.0, 0.55], "black": [Color(0.02, 0.02, 0.02), 0.0, 0.6],
	"red": [Color(0.7, 0.07, 0.05), 0.0, 0.5], "orange": [Color(0.92, 0.36, 0.05), 0.0, 0.55],
	"yellow": [Color(0.93, 0.7, 0.08), 0.0, 0.5], "blue": [Color(0.08, 0.2, 0.55), 0.0, 0.5],
	"green": [Color(0.12, 0.45, 0.14), 0.0, 0.55], "eye_white": [Color(0.96, 0.96, 0.95), 0.0, 0.18],
	"eye_black": [Color(0.01, 0.01, 0.01), 0.0, 0.12], "mouth": [Color(0.1, 0.02, 0.03), 0.0, 0.5],
	"plaster": [Color(0.80, 0.76, 0.66), 0.0, 0.92], "plaster_b": [Color(0.72, 0.60, 0.44), 0.0, 0.92],
	"plaster_c": [Color(0.58, 0.66, 0.66), 0.0, 0.92], "brick": [Color(0.5, 0.22, 0.15), 0.0, 0.9],
	"concrete": [Color(0.55, 0.54, 0.51), 0.0, 0.93], "concrete_dark": [Color(0.36, 0.36, 0.35), 0.0, 0.93],
	"stone": [Color(0.47, 0.45, 0.42), 0.0, 0.95], "roof_tile": [Color(0.55, 0.2, 0.12), 0.0, 0.82],
	"roof_slate": [Color(0.24, 0.26, 0.29), 0.0, 0.8], "roof_metal": [Color(0.42, 0.46, 0.47), 0.5, 0.55],
	"rust": [Color(0.38, 0.19, 0.10), 0.3, 0.85], "bark": [Color(0.24, 0.17, 0.11), 0.0, 0.95], "bark_dark": [Color(0.10, 0.085, 0.075), 0.0, 0.95],
	"bark_birch": [Color(0.8, 0.78, 0.72), 0.0, 0.85], "leaf": [Color(0.2, 0.36, 0.1), 0.0, 0.85],
	"leaf_dark": [Color(0.10, 0.22, 0.09), 0.0, 0.85], "leaf_yellow": [Color(0.42, 0.44, 0.12), 0.0, 0.85],
	"rock": [Color(0.40, 0.39, 0.37), 0.0, 0.95], "dirt": [Color(0.33, 0.25, 0.17), 0.0, 1.0],
	"hay": [Color(0.76, 0.62, 0.28), 0.0, 1.0],
}
## Extra shader settings by material name: [grunge, wear, dust, weave]
const LOOK := {
	"metal_dark": [0.25, 0.75, 0.0, 0.0], "metal": [0.35, 0.2, 0.05, 0.0], "metal_worn": [0.5, 0.6, 0.1, 0.0],
	"polymer_black": [0.2, 0.25, 0.0, 0.0], "polymer_tan": [0.25, 0.2, 0.0, 0.0], "polymer_green": [0.25, 0.2, 0.0, 0.0],
	"rubber": [0.4, 0.0, 0.35, 0.0], "wood": [0.5, 0.2, 0.0, 0.1], "wood_light": [0.6, 0.0, 0.1, 0.2], "wood_dark": [0.6, 0.0, 0.1, 0.2],
	"canvas": [0.35, 0.0, 0.15, 0.35], "sandbag": [0.45, 0.0, 0.1, 0.4], "leather": [0.4, 0.3, 0.0, 0.1],
	"eye_white": [0.0, 0.0, 0.0, 0.0], "eye_black": [0.0, 0.0, 0.0, 0.0],
	"plaster": [0.32, 0.0, 0.35, 0.05], "plaster_b": [0.32, 0.0, 0.35, 0.05], "plaster_c": [0.32, 0.0, 0.35, 0.05],
	"concrete": [0.45, 0.0, 0.25, 0.05], "concrete_dark": [0.45, 0.0, 0.2, 0.05], "brick": [0.6, 0.0, 0.2, 0.1],
	"stone": [0.6, 0.0, 0.15, 0.05], "rock": [0.7, 0.0, 0.1, 0.05], "rust": [0.9, 0.0, 0.1, 0.0],
}
## Faction palettes. paint/uniform/gear: [base, camo_a, camo_b, camo_c, camo_mode, camo_scale]
const PALETTES := {
	"west": {
		"paint": [Color(0.40, 0.39, 0.27), Color(0.25, 0.29, 0.17), Color(0.22, 0.17, 0.12), Color(0.08, 0.08, 0.07), 1, 0.16],
		"paint_dark": Color(0.17, 0.18, 0.13), "paint_light": Color(0.60, 0.55, 0.42),
		"uniform": [Color(0.47, 0.42, 0.30), Color(0.34, 0.36, 0.22), Color(0.26, 0.19, 0.13), Color(0.60, 0.54, 0.40), 2, 0.55],
		"gear": [Color(0.42, 0.37, 0.25), Color(0.33, 0.33, 0.21), Color(0.25, 0.20, 0.13), Color(0.5, 0.45, 0.32), 2, 0.6],
		"gear_dark": Color(0.20, 0.18, 0.13), "skin": Color(0.16, 0.48, 0.78)},
	"east": {
		"paint": [Color(0.23, 0.28, 0.17), Color(0.36, 0.34, 0.22), Color(0.09, 0.11, 0.08), Color(0.3, 0.3, 0.2), 1, 0.13],
		"paint_dark": Color(0.12, 0.14, 0.10), "paint_light": Color(0.42, 0.44, 0.33),
		"uniform": [Color(0.24, 0.30, 0.16), Color(0.36, 0.36, 0.20), Color(0.11, 0.13, 0.08), Color(0.42, 0.36, 0.23), 2, 0.5],
		"gear": [Color(0.20, 0.23, 0.14), Color(0.15, 0.17, 0.11), Color(0.27, 0.28, 0.18), Color(0.12, 0.12, 0.09), 1, 0.7],
		"gear_dark": Color(0.10, 0.11, 0.08), "skin": Color(0.82, 0.13, 0.10)},
	"guer": {
		"paint": [Color(0.42, 0.40, 0.33), Color(0.34, 0.24, 0.17), Color(0.28, 0.33, 0.25), Color(0.5, 0.47, 0.4), 1, 0.2],
		"paint_dark": Color(0.17, 0.16, 0.14), "paint_light": Color(0.62, 0.58, 0.48),
		"uniform": [Color(0.30, 0.30, 0.26), Color(0.22, 0.22, 0.20), Color(0.38, 0.32, 0.22), Color(0.3, 0.3, 0.3), 1, 0.8],
		"gear": [Color(0.34, 0.27, 0.17), Color(0.28, 0.22, 0.14), Color(0.22, 0.2, 0.15), Color(0.4, 0.33, 0.22), 0, 0.6],
		"gear_dark": Color(0.15, 0.12, 0.08), "skin": Color(0.30, 0.66, 0.20)},
	"guard": {
		"paint": [Color(0.15, 0.20, 0.30), Color(0.15, 0.20, 0.30), Color(0.15, 0.20, 0.30), Color(0.15, 0.20, 0.30), 0, 0.2],
		"paint_dark": Color(0.08, 0.10, 0.14), "paint_light": Color(0.80, 0.80, 0.78),
		"uniform": [Color(0.13, 0.17, 0.26), Color(0.13, 0.17, 0.26), Color(0.13, 0.17, 0.26), Color(0.13, 0.17, 0.26), 0, 0.5],
		"gear": [Color(0.06, 0.07, 0.09), Color(0.06, 0.07, 0.09), Color(0.06, 0.07, 0.09), Color(0.06, 0.07, 0.09), 0, 0.6],
		"gear_dark": Color(0.04, 0.04, 0.05), "skin": Color(0.86, 0.17, 0.11)},
	"prisoner": {
		"paint": [Color(0.7, 0.3, 0.1), Color(0.7, 0.3, 0.1), Color(0.7, 0.3, 0.1), Color(0.7, 0.3, 0.1), 0, 0.2],
		"paint_dark": Color(0.2, 0.2, 0.2), "paint_light": Color(0.8, 0.8, 0.8),
		"uniform": [Color(0.90, 0.36, 0.06), Color(0.90, 0.36, 0.06), Color(0.90, 0.36, 0.06), Color(0.90, 0.36, 0.06), 0, 0.5],
		"gear": [Color(0.42, 0.37, 0.25), Color(0.33, 0.33, 0.21), Color(0.25, 0.20, 0.13), Color(0.5, 0.45, 0.32), 2, 0.6],
		"gear_dark": Color(0.20, 0.18, 0.13), "skin": Color(0.16, 0.50, 0.80)},
	"civ": {
		"paint": [Color(0.55, 0.13, 0.10), Color(0.55, 0.13, 0.10), Color(0.55, 0.13, 0.10), Color(0.55, 0.13, 0.10), 0, 0.2],
		"paint_dark": Color(0.16, 0.16, 0.17), "paint_light": Color(0.75, 0.74, 0.70),
		"uniform": [Color(0.45, 0.50, 0.58), Color(0.45, 0.50, 0.58), Color(0.45, 0.50, 0.58), Color(0.45, 0.50, 0.58), 0, 0.5],
		"gear": [Color(0.35, 0.25, 0.16), Color(0.35, 0.25, 0.16), Color(0.35, 0.25, 0.16), Color(0.35, 0.25, 0.16), 0, 0.6],
		"gear_dark": Color(0.15, 0.12, 0.08), "skin": Color(0.93, 0.56, 0.16)},
}
const FACTION_NAMES: Array[String] = ["paint", "paint_dark", "paint_light", "uniform", "gear", "gear_dark", "skin"]
const CIV_PAINTS: Array[Color] = [Color(0.55, 0.13, 0.10), Color(0.75, 0.74, 0.70), Color(0.12, 0.22, 0.38), Color(0.30, 0.42, 0.28), Color(0.70, 0.55, 0.20), Color(0.24, 0.24, 0.26)]

static var _cache := {}
static var _noise: Texture2D
static var _surface: Shader
static var _bend: Shader

static func noise() -> Texture2D:
	if _noise == null:
		if ResourceLoader.exists("res://assets/textures/noise.png"): _noise = load("res://assets/textures/noise.png")
		else: _noise = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://assets/textures/noise.png")))
	return _noise

## `variant`: "" normal, "bend" for parts wrapped around the blob body, "burn" for wrecks.
static func get_mat(mname: String, palette := "west", variant := "") -> Material:
	var n := mname.get_slice(".", 0)
	var faction := n in FACTION_NAMES
	var key := n + "|" + (palette if faction else "") + "|" + variant
	if _cache.has(key): return _cache[key]
	var m := _build(n, palette, variant)
	_cache[key] = m
	return m

static func _build(n: String, palette: String, variant: String) -> Material:
	if n == "track":
		var t := ShaderMaterial.new(); t.shader = load("res://src/shaders/track.gdshader"); t.set_shader_parameter("noise_tex", noise()); return t
	if n == "glass" or n == "lens":
		var g := ShaderMaterial.new(); g.shader = load("res://src/shaders/glass.gdshader")
		if n == "lens": g.set_shader_parameter("tint", Color(0.10, 0.26, 0.40)); g.set_shader_parameter("alpha_v", 0.8)
		if variant == "burn": g.set_shader_parameter("tint", Color(0.01, 0.01, 0.01)); g.set_shader_parameter("alpha_v", 0.95)
		return g
	if n.begins_with("light_"):
		var l := StandardMaterial3D.new(); var lc: Color = {"light_white": Color(1, 0.95, 0.82), "light_red": Color(0.9, 0.08, 0.05), "light_amber": Color(1, 0.5, 0.06)}.get(n, Color.WHITE)
		l.albedo_color = lc if variant != "burn" else Color(0.02, 0.02, 0.02); l.roughness = 0.25; return l
	var s := ShaderMaterial.new()
	s.shader = load("res://src/shaders/surface%s.gdshader" % {"bend": "_bend", "hose": "_hose"}.get(variant, ""))
	s.set_shader_parameter("noise_tex", noise())
	var look: Array = LOOK.get(n, [0.3, 0.0, 0.0, 0.0])
	if n in FACTION_NAMES:
		var pal: Dictionary = PALETTES.get(palette.get_slice("#", 0), PALETTES["west"])
		var v: Variant = pal[n]
		if palette.contains("#") and n == "paint": # civilian paint variant, e.g. "civ#3"
			v = CIV_PAINTS[int(palette.get_slice("#", 1)) % CIV_PAINTS.size()]
		if v is Array:
			s.set_shader_parameter("base_color", v[0]); s.set_shader_parameter("camo_a", v[1]); s.set_shader_parameter("camo_b", v[2]); s.set_shader_parameter("camo_c", v[3])
			s.set_shader_parameter("camo_mode", v[4]); s.set_shader_parameter("camo_scale", v[5])
		else: s.set_shader_parameter("base_color", v)
		match n:
			"paint", "paint_dark", "paint_light":
				look = [0.22, 0.4, 0.45, 0.0]; s.set_shader_parameter("roughness_v", 0.32 if palette.begins_with("civ") else 0.62)
				s.set_shader_parameter("wear_color", Color(0.33, 0.32, 0.30))
			"skin": look = [0.05, 0.0, 0.0, 0.0]; s.set_shader_parameter("roughness_v", 0.38)
			_: look = [0.25, 0.0, 0.12, 0.35]; s.set_shader_parameter("roughness_v", 0.92)
	else:
		var b: Array = BASE.get(n, [Color(1, 0, 1), 0.0, 0.5])
		if not BASE.has(n): push_warning("MatLib: unknown material '%s'" % n)
		s.set_shader_parameter("base_color", b[0]); s.set_shader_parameter("metallic_v", b[1]); s.set_shader_parameter("roughness_v", b[2])
	s.set_shader_parameter("grunge", look[0]); s.set_shader_parameter("wear", look[1]); s.set_shader_parameter("dust", look[2]); s.set_shader_parameter("weave", look[3])
	if variant == "burn": s.set_shader_parameter("burn", 1.0)
	return s

## Re-skin every mesh below `n`.
static func apply(n: Node, palette := "west", variant := "") -> void:
	for mi: MeshInstance3D in find_meshes(n):
		if mi.mesh == null or String(mi.name).begins_with("col_"): continue
		for i in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(i)
			if src == null: continue
			mi.set_surface_override_material(i, get_mat(src.resource_name, palette, variant))

static func find_meshes(n: Node, out: Array[MeshInstance3D] = []) -> Array[MeshInstance3D]:
	if n is MeshInstance3D: out.append(n)
	for c in n.get_children(): find_meshes(c, out)
	return out
