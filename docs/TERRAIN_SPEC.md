# Terrain data contract

A map is a folder `assets/terrain/<map>/`. The game only reads these files, so a map can come from our own baker
(`tools/terrain/bake.py`, map **gloopnarus**) or from an importer. World: Godot axes, metres, +X east, **-Z north**, y up, sea level y = 0,
centred on the origin: x and z run -size/2 .. +size/2.

| file | content |
|---|---|
| `meta.json` | `{"name","title","size":15360.0,"height_res":4096,"height_min":..,"height_max":..,"ground_res":2048,"roads_res":4096,"tree_cell":128.0,"species":["tree_spruce_a",...],"spawn":[x,z]}` |
| `height.bin` | `height_res`^2 little-endian uint16, row 0 = north edge, column 0 = west edge. y = height_min + v/65535*(height_max-height_min). Sample (i,j) sits at x = -size/2 + (i+0.5)*size/res, z likewise (texel centres). |
| `ground.bin` | `ground_res`^2 RGBA8, same orientation. R forest-floor/forest density, G bare rock/scree, B cultivated field, A sand/mud/beach. Rest is grass. Smooth (antialiased) masks. |
| `roads.bin` | `roads_res`^2 RGBA8. R signed distance to the nearest **paved** edge, G to the nearest **dirt track** edge, both encoded `clamp(128 - d*8, 0, 255)` with d in metres (negative inside the road), computed analytically from the polylines (sub-pixel exact, not from a rasterised mask). Runways, aprons and concrete yards count as paved. B = trodden/gravel yard mask in towns, bases and farmyards (soft). A = field id 1-255 inside cultivated fields (0 = none; neighbouring fields differ; the game derives crop and row direction from it). |
| `trees_index.bin` | int32 rows `[cell_x, cell_z, species, first_instance, count]`; cell_x/z count `tree_cell` squares from the north-west corner. At most 5 species per cell. |
| `trees.bin` | float32, 12 per instance, Godot MultiMesh TRANSFORM_3D order `[bx.x, by.x, bz.x, ox, bx.y, by.y, bz.y, oy, bx.z, by.z, bz.z, oz]` (rows of the 3x4 matrix). ox/oz relative to the **cell centre**, oy absolute terrain height. Yaw quantised to 32 steps, uniform scale to 12 steps in 0.75-1.3 (compresses well). Instances of a cell/species are in **random order** (the game thins forests by drawing a prefix). |
| `objects.json` | `{"types":["house_a",...],"items":[[type_index,x,y,z,yaw_deg],...]}` structures and props (names from ASSET_SPEC sections 6-7). yaw = rotation about +Y in degrees (Godot sign: positive = counter-clockwise seen from above); yaw 0 leaves the model's front facing north (-Z). y = ground height under the origin. |
| `roads.json` | `{"nodes":[[x,z],...],"edges":[{"a":i,"b":j,"type":"main"/"side"/"track","width":w,"pts":[[x,z],...]}]}`; pts include both end nodes, 8-25 m spacing, smooth curves. One connected graph that reaches every town and every site gate. |
| `locations.json` | list, see below |
| `map.png` | 4096x4096 topographic map (north up) for the in-game map screen: paper tint, 10 m contours (50 m bold), forest green, fields, sea with depth tint, roads (main = thick orange/white casing, side = yellow, track = dashed brown), building footprints, **no military sites and no text** (the game draws names and markers). |

## locations.json
`{"id":"town_3","kind":..,"name":..,"x":..,"y":..,"z":..,"yaw":..,"radius":..,"size":..,"slots":{...}}`
Kinds and minimum counts for gloopnarus:
`town` (size city 2 / town 7 / village 16 / hamlet 14), `airfield` 2 (one large: 1500x45 m paved runway + taxiway, apron, hangars, tower; one small grass/short strip), `base_major` 1, `base_minor` 5, `prison` 4 (remote, forest nearby, road access, >= 2.5 km apart, >= 1.2 km from bases),
`mortar` 12 (clearings on high/hidden ground covering the map; each within 3.5 km of the next), `comms` 6 (hill tops with radio mast + comm_building), `depot_ammo` 8, `depot_vehicle` 7, `roadblock` 12 (on main roads away from towns), `camp` 10 (tents, campfire), `radar` 1, `ruin` 4, `harbour` 1, `extraction` 8 (flat open 60 m circles far from bases, no objects).
Slots (all world coordinates, y on the ground or floor):
* `park`: `{"x","y","z","yaw","cls"}` flat, clear parking spots; cls one of car truck mrap apc tank spg aa heli jet plane. Give each spot room (tank 5x10, truck 4x10, heli 24x24 on a helipad, jet 18x20 on the apron) and a clear way out to the road.
* `static`: `{"x","y","z","yaw","type"}` type = model name from ASSET_SPEC section 4, inside matching fortifications (static_mortar inside sandbag_ring, static_hmg behind sandbag_nest or in bunkers, static_howitzer/static_aa in hbarrier pits).
* `guard`: `{"x","y","z","yaw","post"}` post = ground / tower / inside; yaw = watch direction.
* `patrol`: list of loops, each `[[x,z],...]` 4-10 points, 80-400 m around the site, walkable.
* `loot`: `{"x","y","z","yaw","type"}` type = a crate name; `spawn`: `[[x,z],...]` open infantry spawn points; `gate`: `[x,z]` where the site meets the road.
* prison also: `cells`: world positions+yaw inside `prison_block` cells, `yard`: `[x,z]`.
Site layouts: `prison` = ~46x40 m walled yard (prison_wall segments, corners, prison_gate), one prison_block, 2 prison_tower at opposite corners, barracks or checkpoint_booth, 2-3 parked cars/trucks, lamp posts, 6-9 guards, 1 crate_weapons. `base_major` = 350x300 m fenced: hq_building, 4+ barracks, motor pool (>= 6 truck/mrap, 4 apc, 3 tank, 2 spg), 4 helipads, howitzer battery (3), aa (2), towers, bunkers. `base_minor` = ~140x120: 2 barracks, hq or comm, 2 truck, 2 mrap/apc, 1 tank or aa, 1 helipad, 1-2 statics. `mortar` = 2 static_mortar in sandbag_rings, camo_net, tent_small, crate_ammo, 1 car, 4-6 guards. `depot_*`, `comms`, `roadblock` (jersey, sandbag nests with static_hmg, boom_gate, checkpoint_booth, 1 mrap/apc/car) etc. in the same spirit: believable, cover-rich, no overlapping objects, entrances face the road.

## Look of gloopnarus (15.36 x 15.36 km, the size of Chernarus)
Post-soviet countryside: sea along the south and east (irregular coast, bays, a few islets, cliffs and beaches), rolling hills inland rising to forested ridges (highest ~560 m) in the north, broad valleys with patchwork fields, a couple of lakes.
Real erosion-like drainage, not noise bumps. Main coast road through the cities, 2-3 main roads inland, side roads to every village, tracks to farms and sites. Roads follow the terrain with max slope ~10 % (tracks 16 %) and the terrain is cut/filled smoothly to them (flat across the road, 6-10 m blend shoulder).
Towns: streets with houses set back 4-9 m facing the road, yards with fences/walls/sheds/wood piles, apartments and shops, office and church in cities, factories/warehouses on the edge, power_pole lines along roads (every ~45 m), lamp posts in towns, bus stops, wrecks, hay bales in fields, barns at farms.
Buildings sit on locally flattened ground (foundation reaches 1.2 m down, so < 1 m of height change across a footprint). No trees within 6 m of buildings, 4 m of roads or inside sites; trees line some roads and field edges; forests have species stands (spruce high/north, beech/oak lower, birch edges, poplar rows on roads, apple in villages) and bushes along their edges. 550-750k instances in total. Density in forests ~1 tree / 90 m2 with natural clearings.
Names are silly blob names in a Slavic flavour (Gloopograd, Squishinsk, Wobblovka, Plopovo, Blobensk...), hills and sites too. No real place names.
