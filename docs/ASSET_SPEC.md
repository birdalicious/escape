# Armoured Assault - asset spec

Everything visible is a GLB built by a Python script in `tools/blender/` with `kit.py`. No image textures: the
game swaps material *names* for shared shaders (camo, grime, edge wear, baked AO in vertex colour).

## Workflow
```
bpython tools/blender/weapons.py carbine_556        # build one model (no args = build all)
tools/preview.sh /path/out.png assets/models/weapons/carbine_556.glb           # 4 views
tools/preview.sh out.png --views=0,1 --palette=east a.glb                      # 0 front-left 1 rear-right 2 left side 3 front 4 top 5 rear 6 from below
tools/preview.sh out.png a.glb b.glb c.glb ...                                 # contact sheet
tools/preview.sh out.png --blob assets/models/gear/helmet_combat.glb assets/models/gear/vest_heavy.glb   # worn by a blob
tools/preview.sh out.png --spin=turret:40:y,gun:-15:x tank_east.glb            # check pivots (Godot axes)
```
Each script: one function per model, a `MODELS = {"name": func}` table and a `main()` that builds the names given
on the command line or all of them. `kit.reset()` first in every model function. End with `kit.check(...)` then `kit.export(path, ...)`.
Read `kit.py` fully before starting - it has box/cyl/tube/lathe/prism/loft/hexa/pipe/plate/ribbon/wheel/road_wheel/sprocket/track/cut/mirror/join etc.

## Style
"Dear Passengers" meets Arma: **light-hearted blob people, believable chunky-realistic hardware.**
Silhouettes must read instantly as the real-world class of thing named below. Real proportions, but ~10 % chunkier details
(barrels, handles, bolts), soft bevels on every hard edge, clean surfaces, rich secondary detail (hatches, grilles, handles, bolts,
tools, straps, vents, hinges, lights) rather than bare boxes. NO brand names, logos, flags, real insignia or text.
Use material variety: at least 3-5 materials per model. `paint`/`uniform`/`gear` get faction camo; `metal_dark` for guns; `polymer_*`, `wood`, `rubber`, `glass`...

## Axes, units, pivots (Blender space)
+Y forward, +X right, +Z up, metres, real scale. One root empty (named like the file); everything is parented to it.
A *pivot* node's origin is its rotation centre and it must have **identity rotation** (bake rotation into the mesh).
*Markers* are empties (`kit.empty`); their +Y is their forward direction. Names are exact, lower case, no `.001` suffixes.
Merge static parts with `kit.join` so a model has few nodes (draw calls!). Never end a node name in `_col`, `_wheel`, `_rigid`, `_loop`, `_occ`.
AO is baked at export; pass `ao_dist` about 10-15 % of the model size (weapon 0.06, car 0.5, tank 0.6, house 1.2).

## 1. Weapons  -> assets/models/weapons/   (budget 4-9k tris each)
Origin = centre of the pistol grip where the palm closes. Bore along +Y at x = 0.
Nodes: `body` mesh; `mag` mesh (pivot at the top of the magazine, where it enters the gun); `bolt` mesh (charging handle / slide / bolt -
the game slides it along -Y); markers `muzzle` (bore end), `eject` (ejection port), `grip_l` (support hand centre, under the handguard),
`sight` (centre of the rear aperture/notch of the iron sights), `rail` (optic mount point on top of the receiver), `under` (underbarrel mount),
`side` (laser/light mount), `stock` (centre of butt plate).
**Iron sights must work**: rear aperture/notch and front post tip are both at x = 0 and at the height of `sight`, and nothing else
crosses that line of sight. First person looks along it from 0.12-0.30 m behind `sight`; make apertures/notches generous (5-8 mm clear).
Folded or absent rear sight is not allowed. Bore to sight height 5-7 cm. These are right in the player's face: spend detail here.

| file | looks like | overall length |
|---|---|---|
| carbine_556 | M4A1-style carbine, collapsible stock, quad/M-LOK handguard, flip-up irons | 0.84 |
| dmr_762 | SR-25/M110-style semi-auto marksman rifle, long free-float handguard, A2-ish stock | 1.03 |
| lmg_556 | M249-style light MG, box of 200 under receiver (`mag` = box), carry handle, integral bipod mesh folded | 1.04 |
| gpmg_762 | M240-style GPMG, belt + small box (`mag`), bipod | 1.23 |
| sniper_338 | AWM-style bolt sniper, thumbhole green stock, muzzle brake, bipod | 1.20 |
| amr_50 | M82-style .50 semi-auto, big arrow brake, box mag, bipod | 1.45 |
| smg_9 | MP5-style SMG, curved mag, ring front sight, retractable stock | 0.66 |
| pistol_9 | Glock/M17-style pistol (`bolt` = slide, `mag` in grip) | 0.20 |
| shotgun_12 | Pump shotgun, wood or polymer furniture, `bolt` = pump fore-end, `mag` = small tube cap | 0.98 |
| ak_545 | AK-74M-style, black polymer folding stock, big muzzle brake, curved dark mag | 0.94 |
| akm_762 | AKM-style, wood furniture, slant brake, steep-curved steel mag | 0.88 |
| aks_short | AKS-74U-style shorty, skeleton stock, booster muzzle | 0.73 |
| svd_762 | Dragunov-style, skeleton wood stock, long thin barrel, 10 rd mag | 1.22 |
| pkm_762 | PKM-style GPMG, skeleton stock, side belt box (`mag`), bipod | 1.19 |
| pistol_pm | Makarov-style small pistol | 0.16 |
| rpg7 | RPG-7-style launcher, wood heat guard, flared rear; origin at front pistol grip; marker `rocket` where the loaded rocket's origin sits; `muzzle`, `rear` markers; iron `sight` | 0.95 |
| law_66 | AT4/M72-style disposable tube with pop-up sights, `rear` marker | 0.90 |
| atgm_launcher | Javelin-style tube with chunky CLU sight box; `rear`, `eye` marker at the eyepiece | 1.20 |
| manpads | Stinger/Igla-style AA tube with grip-stock, antenna box; `rear`, `eye` | 1.50 |

Throwables / explosives (same folder, origin at centre, up = +Z): `grenade_frag` (round M67), `grenade_frag_east` (RGD-5/F1 egg), `grenade_smoke` (can, coloured band `white`),
`grenade_flash`, `mine_at` (TM-62-style disc, 0.32 dia, origin at bottom), `mine_ap` (small), `claymore` (curved, on scissor legs, +Y is the kill side), `satchel` (demolition block with timer, straps).
Attachments (origin = mount point; sits on `rail`, or hangs from `under`, +Y forward): `optic_rds` (Aimpoint-style tube red dot), `optic_holo` (EOTech-style window), `optic_4x` (ACOG-style),
`optic_sniper` (long 3-12x with turrets), `optic_pso` (PSO-1-style, side bracket reaching over), `suppressor_rifle`, `suppressor_pistol` (origin at rear face, extends +Y),
`bipod` (deployed legs, hangs from `under`), `foregrip`, `ugl_40` (M203/GP-25-style underbarrel launcher, marker `muzzle`), `flashlight`, `laser_box`.
Optics: markers `eye` (centre of the rear lens; 0.03-0.07 above mount) and `reticle` (centre of the front window). Red dot/holo must be truly hollow - you look through them: tube/window open with separate mesh `lens` (material lens).
Ordnance (origin at centre, nose +Y): `rocket_pg7` (RPG round with conical warhead, origin where it meets the launcher muzzle), `rocket_pg7_he`, `missile_atgm`, `missile_aa`, `missile_agm` (Hellfire-size 1.6 m),
`rocket_70` (1.2 m), `rocket_122` (2.9 m), `bomb_250` (2.2 m), `shell_120`, `shell_155`, `mortar_shell_82`, `grenade_40`, `casing_rifle`, `casing_pistol`, `ammo_box_556`, `ammo_belt_box_762`.

## 2. Gear and items  -> assets/models/gear/ and assets/models/items/
Gear is modelled **on the blob body** (see `blob.py`: `PROFILE`, `radius(z)`, `point(ang,z,off)`, `shell(...)`, `pouch(...)`, `reference()`/`drop_reference()`).
Model it in place: root at the ground between the feet, blob faces +Y, crown at z = 1.80, eyeballs centred (+-0.114, 0.222, 1.495) radius 0.114, mouth z 1.29.
Never cover the eyes (except goggles/visors/NVG meant to). Budget: helmets 1.5-4k, vests 3-7k, packs 2-6k tris.
* Headgear is **rigid**: it hangs from the head. Front rim at z >= 1.60 (rests on the eyes), sides/back may drop to z 1.40. Give shells 1.5-3 cm thickness, 1 cm clearance over the body.
* Vests, belts, packs are **bent by the spine shader**: keep vertical edges subdivided (an edge loop at least every ~7 cm of height) so they deform smoothly. Vests live between z 0.55 and 1.16. Leave the arms free: shoulders are at (+-0.285, 0, 1.05), arm radius 0.06 - cut the vest back or go under them.
* Packs sit on the back (-Y side), between z 0.55 and 1.30, with straps around the front.

gear/: `helmet_combat` (ACH/FAST-style with cover, NVG shroud, rails, chin strap), `helmet_light` (bump helmet + headset), `helmet_heavy` (Altyn-style steel with flip visor, node `visor` pivot), `helmet_ssh` (SSh-68 steel pot), `helmet_6b` (modern eastern helmet with cloth cover),
`helmet_tanker` (padded ribbed), `helmet_pilot` (heli pilot, dark visor above the eyes + mic), `helmet_jet` (jet pilot, visor, oxygen mask over the mouth), `hat_boonie`, `hat_cap` (patrol cap), `hat_beret`, `hat_guard` (peaked prison-officer cap), `hat_ushanka`, `hat_beanie`, `hat_flatcap`, `hat_straw`, `headset`;
`vest_chestrig`, `vest_light` (slick plate carrier), `vest_heavy` (full armour, collar, groin flap, side plates, many pouches), `vest_east` (6B-style bulky armour), `vest_rig_east` (Lifchik-style chest rig), `vest_guard` (stab vest + radio), `vest_crew` (thin vehicle-crew vest), `belt_guard` (belt, holster, baton, keys);
`pack_small`, `pack_assault`, `pack_large` (long-range with bedroll), `pack_radio` (whip antenna), `pack_rockets` (3 RPG rounds sticking out), `pack_medic` (red cross-free: use a white band), `pack_mortar_tube`, `pack_mortar_base`, `parachute`;
`goggles` (ballistic, over the eyes, strap; lens material `lens`), `aviators`, `nvg` (4-tube, lowered in front of the eyes), `gasmask`, `scarf` (shemagh round the neck/mouth), `moustache` (comedy), `cigar`.
items/ (origin at bottom centre, lying/standing as on the ground): `item_map` (folded map), `item_map_open` (held map, 0.5 x 0.36, faces -Y towards the holder, tilted), `item_compass`, `item_gps`, `item_radio`, `item_binocular` (markers `eye`), `item_rangefinder`, `item_bandage`, `item_tourniquet`, `item_morphine`, `item_epinephrine`, `item_bloodbag`, `item_medkit`, `item_toolkit`, `item_wirecutter`, `item_canteen`, `item_keys`, `item_documents`, `item_laptop` (open), `item_mre`, `dogtags`.

## 3. Vehicles  -> assets/models/vehicles/
Origin on the ground (z = 0 = tyre/track contact), centred in x and y. Left-hand drive.
Nodes: `hull` mesh; `wheel_l1..`, `wheel_r1..` front to back (`kit.wheel`/`road_wheel`; pivot at hub); `track_l`, `track_r` (`kit.track`); drive sprocket/idler also `wheel_*` numbered after the road wheels;
`turret` (mesh, pivot = ring centre, z at the ring) -> child `gun` (mesh, pivot = trunnion) -> markers `muzzle`, `muzzle_coax`, `optic_gunner`; second station `turret2` -> `gun2` -> `muzzle2`;
`steer` steering wheel (disc normal along its local +Y; this node MAY be tilted); `hatch_*`, `door_*` pivots if they can open (optional; model them closed).
Markers: `seat_driver`, `seat_passenger`, `seat_commander`, `seat_gunner`, `seat_cargo_1..n` = centre of the seat surface (where the blob's bottom rests), +Y = facing. `exit_l`, `exit_r`, `exit_back` = ground points beside doors/ramp.
`exhaust_1..`, `light_head_l/r`, `light_tail_l/r`, `engine` (centre of engine bay), `fuel`, `ammo` (component centres for damage), `optic_driver`, `optic_commander` (camera points on top for closed vehicles).
A seated blob is 1.00 m tall above the seat and 0.66 m wide: open/visible cabins need **>= 1.08 m** from seat to roof and seats >= 0.70 m apart. The eye is 0.78 m above the seat, 0.2 m forward: the driver must see over the dash.
Visible cabins (cars, trucks, helis, jets) need an interior: seats, dash with a few gauges, wheel/cyclic, door cards, and glass panes (material `glass`) in openings.
Collision: 2-7 convex boxes/hulls named `col_1`, `col_2`... (<= 24 verts each, children of the root, no bevel) that approximate the body incl. turret; keep them >= 0.25 m above the ground (wheels are simulated with rays).
Armour faces should be real slopes (use `hexa`/`prism`). Budget: cars 8-15k, trucks 12-20k, AFVs 18-32k tris.

| file | looks like | L x W x H |
|---|---|---|
| car_hatch | boxy old eastern-bloc saloon/hatch, 4 seats (driver, passenger, cargo 1-2) | 4.1 x 1.68 x 1.55 |
| car_pickup | 90s 4x4 pickup, 2 cab seats + 4 in the bed (cargo) | 5.2 x 1.9 x 1.85 |
| car_pickup_hmg | same with a .50/DShK-style MG on a post in the bed: `turret`,`gun`,`muzzle`, `seat_gunner` = **standing** spot on the bed floor behind the gun (gun trunnion 1.25 m above it) | |
| jeep | open-top UAZ/Willys-style 4x4, spare wheel, roll bar, 4 seats | 4.0 x 1.85 x 1.95 |
| jeep_hmg | same with pintle MG at the back, standing gunner | |
| mrap | up-armoured Humvee/JLTV-style 4x4, slab armour, brush guard, roof hatch closed, driver, passenger, cargo 1-2 | 5.0 x 2.4 x 2.3 |
| mrap_hmg | same with open armoured roof turret and .50 (`turret` incl. gun shield, standing `seat_gunner` child of turret) | |
| mrap_gmg | same with 40 mm grenade MG | |
| truck_transport | Ural-style 6x6, canvas tilt, benches: driver, passenger, cargo 1-10 | 7.6 x 2.5 x 3.2 |
| truck_open | same without the tilt | |
| truck_ammo / truck_fuel / truck_repair | same chassis with ammo crates+tarp / tank with hoses / workshop box | |
| truck_mlrs | same chassis with 40-tube 122 mm launcher (`turret`,`gun` box of tubes,`muzzle`, markers `tube_1..8` at a few tube mouths) | |
| quad | ATV, driver + passenger, racks | 2.1 x 1.2 x 1.15 |
| apc_wheeled | BTR-80-style 8x8, boat bow, small conical turret with 14.5 mm + coax, `seat_cargo_1..8` inside, markers `seat_top_1..4` on the roof deck for riders | 7.7 x 2.95 x 2.45 |
| apc_wheeled_west | Stryker-style 8x8 with remote .50 station (`turret`/`gun`) | 7.0 x 2.75 x 2.75 |
| ifv_east | BMP-2-style: low wedge hull, 2-man turret, 30 mm, coax, ATGM tube on roof (marker `muzzle_atgm`), 6 road wheels | 6.7 x 3.15 x 2.45 |
| ifv_west | Bradley-style: tall hull, side skirts, 25 mm, coax, twin ATGM box left of turret (`muzzle_atgm`), rear ramp, 6 road wheels | 6.5 x 3.3 x 2.95 |
| tank_east | T-72/T-80-style: round low turret with ERA bricks, 125 mm with fume extractor, side skirts, snorkel/fuel drums, 6 road wheels, commander MG `turret2/gun2/muzzle2` | hull 6.9 x 3.6 x 2.25, gun ~6 m |
| tank_west | Abrams-style: long slab-sided turret, 120 mm, bustle rack, 7 road wheels, commander .50 `turret2/gun2/muzzle2` | hull 7.9 x 3.66 x 2.45 |
| spg | 2S3/M109-style tracked howitzer, boxy rear turret, 155 mm with muzzle brake, gun must clear the hull from 0 to +65 deg | 6.8 x 3.2 x 2.95 |
| spaag | ZSU-23-4-style, wide flat turret, four 23 mm barrels, `radar` dish pivot spinning about Z | 6.5 x 3.1 x 2.6 |

## 4. Statics  -> assets/models/statics/
Nodes: `base` mesh, `turret` (yaw pivot) -> `gun` (pitch pivot, zero = level, forward +Y) -> `muzzle`, `sight` (eye line), `hand_l`, `hand_r` markers; `seat_gunner` marker (ground spot or seat, child of `turret` if it rotates with it), `col_1..`.
`static_hmg` (M2/NSV on high tripod: trunnion z 1.28, sights z ~1.42, gunner stands), `static_hmg_east` (DShK-style, shield), `static_gmg` (Mk19/AGS-style on tripod), `static_at` (TOW/Kornet-style, launch tube, optics; `missile` mesh node), `static_mortar` (82 mm: `base` plate, `gun` = tube pivoting at the ball joint z 0.10, **level at rest**, separate mesh node `bipod` with origin at the collar and legs hanging 0.70 m down, sight unit on the tube, marker `collar` child of gun 0.80 m along the tube),
`static_howitzer` (D-30/M119-style split-trail 105-122 mm, shield, `wheel_l1`,`wheel_r1`, marker `pos_loader`), `static_aa` (ZU-23-2-style twin 23 mm with seats, `seat_gunner` child of turret), `static_searchlight` (`gun` = lamp, marker `beam`).
Also `static_radio` (field radio on a crate with antenna).

## 5. Aircraft  -> assets/models/vehicles/
Like vehicles, plus: `rotor_main` (mesh, pivot at hub, spins about Z), `rotor_tail` (spins about X), `prop_1` (spins about Y), `gear_front`, `gear_l`, `gear_r` (struts with wheels, pivot at the hinge; modelled extended; fixed skids are part of `hull`),
hinged surfaces with pivots on the hinge line: `aileron_l/r`, `elevator_l/r`, `rudder` (or `rudder_l/r`), `flap_l/r`; markers `engine_1/2` (nozzle/exhaust centre, +Y forward), `contact_f`, `contact_l`, `contact_r` (tyre/skid ground points), `pylon_1..n`, `muzzle_cannon`, `muzzle_pod_l/r`, `missile_mesh nodes missile_1..n`,
seats `seat_pilot` (left seat in side-by-side), `seat_copilot`, `seat_gunner_l`, `seat_gunner_r` (door guns), `seat_cargo_n`; door guns `turret_l`->`gun_l`->`muzzle_l`, same for `_r`. Attack-heli chin gun: `turret`->`gun`->`muzzle`, gunner = `seat_gunner`.
Cockpits are looked out of in first person: model canopy frames, instrument panel, seat, stick; keep forward view open. Glass = material `glass`. Origin on the ground under the centre of mass (for helis: under the rotor mast). Budget 15-35k tris.

| file | looks like | size |
|---|---|---|
| heli_light | MH-6/MD-500 egg, skids, side benches (`seat_cargo_1..4` outside facing outwards), rocket pods + miniguns as separate meshes `armament` (with `muzzle_pod_l/r`,`muzzle_cannon`) so the game can hide them | 7.6 m, rotor 8.4 m, h 2.8 |
| heli_transport_west | UH-60-style, open side doors, 2 door MGs, pilot, copilot, cargo 1-8 | 15.5 m, rotor 16.4 |
| heli_transport_east | Mi-8-style, glazed nose, big fuselage, pods on outriggers (`armament`), cargo 1-12, `seat_gunner_l` door gun | 18 m, rotor 21 |
| heli_attack_west | AH-64-style tandem, chin 30 mm, stub wings with pods + `missile_1..8` | 15 m, rotor 14.6 |
| heli_attack_east | Mi-24-style, double-bubble canopies, chin gun, wings, cargo 1-6 inside | 17.5 m, rotor 17.3 |
| jet_cas_west | A-10-style straight wing, twin rear nacelles, nose cannon, 8 pylons with bombs/missiles as nodes `missile_1..4`,`bomb_1..4` | 16.3 x 17.5 |
| jet_cas_east | Su-25-style | 15.3 x 14.4 |
| jet_fighter | F-16/MiG-29-ish single-seat fighter, `missile_1..4` | 15 x 10 |
| plane_light | Cessna-style high-wing prop, 4 seats (pilot, copilot, cargo 1-2) | 8.3 x 11 |

## 6. Structures  -> assets/models/structures/     Footprint = X (width) x Y (depth). Main entrance faces **+Y**.
Origin at ground level (z = 0), centre of the footprint. Extend foundations 1.2 m below ground (terrain is never flat).
Use `kit.solid(ob, cls)` on every wall/floor/roof/stair/railing piece the player or a bullet should hit (cls: concrete brick wood metal glass earth stone sheet), then `kit.export_structure(path)`. It generates `col_<cls>` meshes and merges visuals.
Build walls from box segments around openings (no booleans needed). Exterior walls 0.25-0.35 m thick, interior 0.12-0.15 m. Storey height 2.9-3.1 m. **Doorways >= 1.15 m wide x 2.2 m**, corridors >= 1.4 m, stairs >= 1.1 m wide, step <= 0.20 m rise x >= 0.26 m going (add a `solid` ramp/steps that a 0.35 m radius capsule can climb), window sills 0.85-0.95 m high, windows >= 0.9 m wide.
Nodes: `door_1..` door leaves (pivot at the hinge bottom, modelled closed; the game opens them by +95 deg about +Z), `door_slide_1..` (slides along its local +X by its width); `glass_1..` window panes (thin box, material glass; do not mark solid);
markers `pos_1..` (standing spots: rooms, roof, balcony - +Y = natural facing), `win_1..` (firing spot 0.6 m inside a window, +Y = outwards), `loot_1..` (on tables/shelves/floor);
walk graph for the AI: `nav_<id>__<id>_<id>` markers at floor height linked to the listed ids (links must be walkable straight lines; doorway centres and every stair bottom/top/landing need a node); outdoor nodes are `navo_<id>__...` 1.5 m outside each exterior door. Example: `navo_0__1`, `nav_1__0_2_5`.
Put simple built-in furniture in houses (tables, beds, shelves, stove) as low-poly pieces, marked solid wood. Budget: houses 4-9k tris, big buildings <= 16k.

Civil: `house_a` 9x8 one storey, `house_b` 10x7 one storey with porch, `house_c` 9x9 two storeys, `house_d` 12x9 two storeys, `cottage` 7x6 log/wood, `barn` 10x16 h 8 (open big doors both ends, hay loft), `shed` 3.5x3, `garage` 5x7 (open front), `shop` 12x10 flat roof big windows, `apartment` 26x12 five storeys (panel block; walkable stairwell to a flat roof, at least 1-2 open flats per floor), `office` 16x12 three storeys (police/town hall), `church` 12x24 with bell tower h 24, `factory_hall` 22x36 h 10, `warehouse` 14x24 h 7, `silo` r 3 h 14, `water_tower` r 4 h 20, `chimney` h 34, `fuel_station` 14x10, `bus_stop` 3x1.6, `well`, `ruin_house` 9x8 (broken walls, good cover), `castle_ruin` 24x24 (broken curtain wall + climbable tower), `power_pole` h 8.5 (marker `wire_1..3`), `pylon` h 28 (markers `wire_1..6`), `pier` 4x40, `rubble_small` 9x8 h 1.6, `rubble_large` 20x14 h 2.5.
Military: `barracks` 10x20 (bunks), `hq_building` 14x12 two storeys, `comm_building` 8x8 (radio desk, marker `terminal`), `radio_mast` h 45, `control_tower` 8x8 h 16, `hangar` 26x24 h 9 (arched, open front), `aircraft_shelter` 20x22 h 7.5, `guard_tower` 3.2x3.2 (platform floor z 5.0, stairs or ladder as steep ramp, `pos_1` on top), `bunker_small` 5x5 (embrasures), `bunker_large` 9x7, `prison_block` 10x18 (6 barred cells `door_1..6`, corridor, guard room, exterior door `door_7`; `pos_1..6` inside the cells with a bunk + toilet), `prison_wall` 6 m x 0.4 h 5 (wire on top), `prison_corner` 0.6x0.6 h 5.3, `prison_gate` 6 m opening segment (double doors `door_1`,`door_2`, plus a small side door), `prison_tower` 3.5x3.5 floor z 6.5,
`tent_large` 6x10, `tent_small` 4x4, `camo_net` 8x8 h 3.2 (poles + sagging net), `helipad` 14x14, `ammo_bunker` 8x10 (earth-covered), `fuel_tank` 3x7, `radar` (pivot `dish` spins about Z), `checkpoint_booth` 2x2.
Fortifications (length along X): `sandbag_wall` 2.6 h 1.1, `sandbag_short` 1.3 h 1.1, `sandbag_corner` 1.8x1.8, `sandbag_ring` (mortar pit: inner radius 2.3, h 1.1, gap at -Y), `sandbag_nest` (half ring r 1.7 opening at -Y, h 1.1, embrasure front), `hbarrier_1` 1.4, `hbarrier_3` 4.2, `hbarrier_5` 7.0 x 1.4 h 2.1, `wall_concrete` 4.0 h 2.6, `wall_brick` 4.0 h 2.0, `wall_stone` 4.0 h 1.1, `fence_chainlink` 4.0 h 2.4, `fence_wood` 3.0 h 1.25, `fence_rail` 4.0 h 1.1, `gate_chainlink` 6.0 (`door_1`,`door_2`), `gate_farm` 4.0 (`door_1`), `razorwire` 4.0 h 0.9, `jersey` 3.0 h 0.85, `hedgehog` 1.4, `boom_gate` 6.0 (pivot `bar` lifts about Y), `lamp_post` h 7 (marker `lamp`), `flagpole` h 9, `road_sign`.

## 7. Props  -> assets/models/props/   (origin bottom centre; mark solids; 200-2500 tris)
`crate_ammo` 0.9x0.5x0.4, `crate_weapons` 1.4x0.5x0.45, `crate_launchers` 1.8x0.6x0.5, `crate_medical` 0.8x0.5x0.45 (all with pivot `lid` hinged at the back, hollow inside), `crate_supply` 1.2 wooden cube, `barrel`, `barrel_red`, `pallet`, `pallet_stack`, `tyre_stack`, `cable_reel`, `container` 2.44x6.06x2.6, `container_open`, `dumpster`, `generator`, `table`, `table_folding`, `chair`, `bed`, `bunk`, `cabinet`, `locker`, `shelf`, `stove`, `sofa`, `desk`, `radio_set`, `map_board`, `campfire`, `log_seat`, `wood_pile`, `hay_bale`, `hay_square`, `bench`, `trash_bin`, `wreck_car`, `wreck_truck`, `concrete_pipe`, `cinder_stack`, `boat_row`, `grave`, `target_human` (pivot `plate` hinged at the bottom, falls backwards), `target_steel`, `target_bull`, `jerrycan`, `toolbox`, `cone`, `wheelbarrow`, `cardboard_box`, `toilet`, `sink`.

## 8. Nature  -> assets/models/nature/
Stylised but believable solid geometry (no alpha cards): chunky faceted-smooth foliage clumps. Nodes `lod0`, `lod1`, `lod2` (child meshes of the root, same origin at the trunk base; extend the trunk 0.5 m below ground). Materials `bark*`, `leaf*` only.
| file | height | lod0 / lod1 / lod2 tris |
|---|---|---|
| tree_spruce_a, tree_spruce_b | 17, 12 | 1400 / 350 / 60 |
| tree_pine | 16 | 1400 / 350 / 60 |
| tree_oak | 13 | 1800 / 420 / 70 |
| tree_beech | 15 | 1700 / 400 / 70 |
| tree_birch | 12 | 1300 / 320 / 60 |
| tree_poplar | 18 | 1200 / 300 / 50 |
| tree_apple | 5 | 900 / 250 / 50 |
| tree_dead | 9 | 500 / 160 / 40 |
| bush_a, bush_b, bush_c | 1.6, 1.1, 2.4 | 400 / 120 / 24 |
| fern, reeds, corn (1 plant cluster 0.8 m wide, 2.1 m tall), wheat_tuft, grass_tuft, flowers | 0.3-2.1 | 60-160 / - / - (lod0 only) |
| rock_small, rock_medium, rock_large, rock_cliff | 0.5, 1.4, 3.2, 8 | 150-600 / 80 / 30 ; mark `solid(..., "stone")` |
| stump, log | 0.6, 0.6x5 | 200 ; solid wood |
