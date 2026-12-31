class_name TerrainData
extends RefCounted
## CPU side of a map folder (docs/TERRAIN_SPEC.md): heights, surface masks and the textures the shaders use.

var dir := ""; var meta := {}; var size := 1024.0; var half := 512.0; var res := 256; var cell := 4.0; var hmin := 0.0; var hrange := 100.0
var h: PackedFloat32Array                    # normalised 0..1, row major, row 0 = north
var ground: PackedByteArray; var gres := 0; var roads: PackedByteArray; var rres := 0
var height_tex: ImageTexture; var ground_tex: ImageTexture; var roads_tex: ImageTexture
var lakes: Array = []

func load_dir(path: String) -> bool:
	dir = path if path.ends_with("/") else path + "/"
	var js := FileAccess.get_file_as_string(dir + "meta.json"); if js == "": push_error("no map at " + dir); return false
	meta = JSON.parse_string(js); size = meta.size; half = size * 0.5; res = int(meta.height_res); cell = size / res; hmin = meta.height_min; hrange = float(meta.height_max) - hmin; lakes = meta.get("lakes", [])
	var raw := FileAccess.get_file_as_bytes(dir + "height.bin"); var im := Image.create_from_data(res, res, false, Image.FORMAT_R16, raw)
	if not Game.headless: height_tex = ImageTexture.create_from_image(im)
	im.convert(Image.FORMAT_RF); h = im.get_data().to_float32_array(); im = null
	gres = int(meta.ground_res); ground = FileAccess.get_file_as_bytes(dir + "ground.bin"); rres = int(meta.roads_res); roads = FileAccess.get_file_as_bytes(dir + "roads.bin")
	if not Game.headless:
		var g := Image.create_from_data(gres, gres, false, Image.FORMAT_RGBA8, ground); g.generate_mipmaps(); ground_tex = ImageTexture.create_from_image(g)
		roads_tex = ImageTexture.create_from_image(Image.create_from_data(rres, rres, false, Image.FORMAT_RGBA8, roads))
	return true

## Exact height of the collision surface (same triangle split as the physics height field).
func height(x: float, z: float) -> float:
	var fx := (x + half) / cell - 0.5; var fz := (z + half) / cell - 0.5; var i := clampi(int(floorf(fx)), 0, res - 2); var j := clampi(int(floorf(fz)), 0, res - 2); var u := clampf(fx - i, 0.0, 1.0); var v := clampf(fz - j, 0.0, 1.0); var k := j * res + i
	var b := h[k + 1]; var c := h[k + res]
	if u + v <= 1.0: var a := h[k]; return hmin + hrange * (a + (b - a) * u + (c - a) * v)
	var d := h[k + res + 1]; return hmin + hrange * (d + (c - d) * (1.0 - u) + (b - d) * (1.0 - v))

func normal(x: float, z: float, e := 3.75) -> Vector3:
	return Vector3(height(x - e, z) - height(x + e, z), 2.0 * e, height(x, z - e) - height(x, z + e)).normalized()

func slope_deg(x: float, z: float) -> float:
	return rad_to_deg(acos(clampf(normal(x, z).y, 0.0, 1.0)))

func inside(x: float, z: float, margin := 0.0) -> bool:
	return absf(x) < half - margin and absf(z) < half - margin

func _gi(x: float, z: float) -> int:
	return (clampi(int((z + half) / size * gres), 0, gres - 1) * gres + clampi(int((x + half) / size * gres), 0, gres - 1)) * 4

func _ri(x: float, z: float) -> int:
	return (clampi(int((z + half) / size * rres), 0, rres - 1) * rres + clampi(int((x + half) / size * rres), 0, rres - 1)) * 4

## 0..1 forest density
func forest(x: float, z: float) -> float:
	return ground[_gi(x, z)] / 255.0

func field_id(x: float, z: float) -> int:
	return roads[_ri(x, z) + 3] if ground[_gi(x, z) + 2] > 127 else 0

## Metres to the nearest road edge (negative on the road), up to 16 m.
func road_dist(x: float, z: float) -> float:
	var i := _ri(x, z); return (128 - maxi(roads[i], roads[i + 1])) / 8.0

func surface(x: float, z: float) -> String:
	var r := _ri(x, z)
	if roads[r] >= 128: return "road"
	if roads[r + 1] >= 128: return "dirt"
	if roads[r + 2] > 127: return "gravel"
	var g := _gi(x, z)
	if ground[g + 1] > 127: return "rock"
	if ground[g + 3] > 127: return "sand"
	if ground[g + 2] > 127: return "field"
	return "forest" if ground[g] > 110 else "grass"

## Water surface height at a place, or -1e6 when dry.
func water_y(x: float, z: float) -> float:
	for l: Dictionary in lakes:
		var dx: float = x - l.x; var dz: float = z - l.z
		if dx * dx + dz * dz < l.r * l.r and height(x, z) < l.y: return l.y
	return 0.0 if height(x, z) < 0.0 or not inside(x, z) else -1e6

const CROPS: Array[String] = ["soil", "wheat", "green", "stubble", "corn", "meadow"]
static func crop_of(id: int) -> String:
	return "" if id == 0 else CROPS[(id * 7 + 3) % 6]
