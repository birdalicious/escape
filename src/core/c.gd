class_name C
## Shared constants and tiny helpers.

enum Side { WEST, EAST, GUER, CIV }
const SIDE_NAMES: Array[String] = ["BLUFOR", "OPFOR", "Independent", "Civilian"]
const SIDE_COLORS: Array[Color] = [Color(0.25, 0.55, 0.95), Color(0.9, 0.25, 0.2), Color(0.35, 0.75, 0.3), Color(0.75, 0.55, 0.85)]

# physics layers (bit values)
const L_WORLD := 1      # terrain, buildings, rocks, walls
const L_TREE := 2       # tree trunks
const L_VEHICLE := 4
const L_CHAR := 8       # movement capsules (bullets use analytic hit shapes instead)
const L_ITEM := 16      # crates, loot, interactables
const L_GLASS := 32
const L_DEBRIS := 64    # grenades, ragdolls, casings
const L_LEAF := 256     # open door leaves: they stop bullets and eyes, but nobody gets stuck on them
const L_FENCE := 128    # see-through but solid: chainlink, bars, nets

const MASK_BULLET := L_WORLD | L_TREE | L_VEHICLE | L_ITEM | L_GLASS | L_FENCE | L_LEAF
const MASK_SIGHT := L_WORLD | L_VEHICLE | L_LEAF
const MASK_MOVE := L_WORLD | L_TREE | L_VEHICLE | L_ITEM | L_GLASS | L_FENCE
const MASK_GROUND := L_WORLD | L_VEHICLE | L_ITEM | L_FENCE

const GRAVITY := 9.81
const SPEED_OF_SOUND := 343.0

## True when two sides shoot each other. Independents fight everyone armed; civilians fight nobody.
static func hostile(a: int, b: int) -> bool:
	if a == b or a == Side.CIV or b == Side.CIV: return false
	return true

static func flat(v: Vector3) -> Vector3:
	return Vector3(v.x, 0.0, v.z)

static func yaw_of(dir: Vector3) -> float:
	return atan2(-dir.x, -dir.z)

static func dir_from(yaw: float, pitch: float) -> Vector3:
	var c := cos(pitch)
	return Vector3(-sin(yaw) * c, sin(pitch), -cos(yaw) * c)

## Compass bearing in degrees (0 = north = -Z, clockwise).
static func bearing(from: Vector3, to: Vector3) -> float:
	return fposmod(rad_to_deg(atan2(to.x - from.x, -(to.z - from.z))), 360.0)

static func grid_ref(p: Vector3, size: float) -> String:
	return "%03d %03d" % [int((p.x + size * 0.5) / 100.0), int((size * 0.5 - p.z) / 100.0)]

const COMPASS: Array[String] = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]
static func compass_word(deg: float) -> String:
	return COMPASS[int(round(deg / 45.0)) % 8]

## Frame-rate independent smoothing.
static func damp(a: float, b: float, rate: float, dt: float) -> float:
	return lerpf(a, b, 1.0 - exp(-rate * dt))
static func damp3(a: Vector3, b: Vector3, rate: float, dt: float) -> Vector3:
	return a.lerp(b, 1.0 - exp(-rate * dt))

static func find(n: Node, child: String) -> Node3D:
	return n.find_child(child, true, false) as Node3D

## Transform of `n` relative to its ancestor `root` (works outside the tree).
static func rel_xform(n: Node3D, root: Node3D) -> Transform3D:
	var t := n.transform
	var p := n.get_parent() as Node3D
	while p != null and p != root:
		t = p.transform * t
		p = p.get_parent() as Node3D
	return t

static func gauss() -> float:
	return randfn(0.0, 1.0)
