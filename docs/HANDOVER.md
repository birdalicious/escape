# Handover

The game was built in a cloud session on a machine without a graphics card, sound or a person at the keys. This file holds what the next session needs to know. `CLAUDE.md` has the rules and commands, `README.md` is the manual for players.

## 1. What is finished

| Part | State | How it was checked |
|---|---|---|
| Blob people, weapons, medical system, inventory, Ctrl wheel | done | `move`, `guns:*`, `wheel` |
| 41 vehicles and guns, every seat usable by the player and by soldiers | done | `tools/vehicles.sh`, report in `VEHICLE_CHECKS.md` |
| Groups that flank, suppress, use smoke, rockets, cover, vehicles, artillery | done | `ai:*` |
| Gloopnarus, 15 × 15 km, streamed | done | `terrain`, `tools/terrain/validate.py` |
| Sandbox with its menu (F6) | done | `sandbox:*` |
| Escape: prison, loot, map, question marks, heat, reinforcements from real bases, mortars, pick-up | done | `escape:*`, `garrison:*` |
| Flight model with aerodynamic forces, failures, autorotation, stall | done | `fly:*`, `airmap:*`, figures below |
| Explosions, vehicle damage, fire, crashes | done | `damage:*`, report in `DAMAGE_CHECKS.md` |
| Zeus (Y) in Sandbox and Escape | done | `zeus`, `zeus@gloopnarus+mode=escape`, pictures with `scn_zeus` |
| Import of Arma maps | works with self-made sample files, **never saw a real Arma file** | `import:little`, `tools/importer/make_sample.py` |

## 2. What is asked for next

### 2.1 Body armour in levels

The owner's words: "There should be different levels of armour protection too."

**Today.** `DB.GEAR` in `src/autoload/db.gd` gives every helmet and vest one number, `armor`, in mm of steel: helmets combat 2.6, light 1.4, heavy 5.0, SSh 1.6, 6B 2.4, tanker 0.4, pilot and jet 0.8; vests light 6.8, heavy 9.5, 6B 7.4, guard and crew 1.9, rigs and belt 0. `Soldier.armor_at(zone, frontal)` picks it, `Ballistics._hit_soldier` compares it with the bullet's penetration (stopped when `pen <= armor * 1.05`, then only blunt damage), face and lower belly are open. In `Ballistics.explode` **blast ignores armour completely**; only fragments are stopped. Plates never wear out. The inventory shows the number in small print (`inventory_screen.gd`).

**Design.**

| Level | Vest | Stops | Blast to the body | Weight, room |
|---|---|---|---|---|
| none | chest rig, belt | nothing | full | light, most room |
| I | guard vest, crew vest | pistols, most fragments | −15 % | light |
| II | a new soft vest with a trauma pad | 9 mm SMG, shotgun, all fragments | −25 % | light |
| III | light plate carrier, 6B vest | 5.45, 5.56 and 7.62 × 39 | −35 % | medium |
| IV | heavy plate carrier | 7.62 × 51 and 7.62 × 54 ball | −45 % | heavy |
| V | a new assault or bomb-disposal suit with collar and belly plate | the same, armour-piercing at a distance, near misses of grenades | −70 % | very heavy: slow, tires quickly |

- Helmets get levels too (soft hat none, tanker and pilot I, light II, combat and 6B III, heavy IV). A .50 or an anti-materiel round goes through everything.
- Two numbers per piece: `armor` for bullets, `blast` for pressure. Keep `armor` in mm so the ballistics stay physical.
- Plates **wear**: every stopped hit takes away protection in that place (front and back separately). Show it.
- A stopped hit still hurts, takes breath, and shakes the aim. Big calibres on a plate knock the man over (see 2.2).
- Different kit per side and role in `src/core/loadouts.gd`: guards I, rebels none to II, line infantry III, machine gunners and leaders IV, special forces IV, one V man now and then (a "heavy" that Zeus can place and that high heat in Escape can send).
- Show it as five small shields, not as text: in the inventory next to vest and helmet, on the vest slot of the sandbox menu's Gear tab, and on Zeus cards of single men.
- The AI should know it: aim for the head or change to a bigger weapon after two or three stopped hits at close range.
- New models come from `tools/blender/gear.py` (Python with `bpy`). Without Blender: reuse `vest_heavy` with another palette and scale.
- **Test:** `tests/test_vest.gd`, every calibre against every level at 10, 100 and 300 m, blast of every explosion at several distances with every level, wear, and that no loadout is broken. Write the table to `docs/ARMOUR_CHECKS.md`.

### 2.2 Ragdolls for the living too

The owner's words: "add ragdolling when someone takes a big hit or explosions or they die."

**Today.** Only the dead fall. `Soldier.die()` calls `_start_ragdoll(push)`: one `RigidBody3D` capsule (`ragdoll_body`, layer debris, meta `soldier`), and `soldier_rig.gd` (`start_ragdoll`, `_pose_ragdoll`) lets the limbs dangle. The unconscious only lie down. Places that look at it: `ai_brain.gd` (dragging), `player_controller.gd` (drag, view when dead or out), `interact.gd`, `ballistics.gd` (hits on bodies, blast push), `vehicle.gd` (bodies thrown out).

**Design.**

- `Soldier.knock_down(push: Vector3, time: float)`: same body and rig as for the dead, but the man lives. `down` state: no control, no shooting, weapon stays on its sling or in his hands, still takes damage, can be shot at and dragged.
- Causes: a round with more than about 2.5 kJ stopped by a plate, .50 and up anywhere, shotgun within 8 m, blast above a pressure that hurts (distance by `DB.EXPLOSIONS[kind].kg`), being hit by a vehicle above 15 km/h, a fall from more than 3.5 m, jumping from a moving car.
- Lasts 0.8 to 3 s, longer with more damage. Then, once the body is slow, he gets up: blend from the ragdoll's pose to prone, then crouch, then stand (about 1.2 s). Out cold: stays limp until he wakes up, then the same.
- Player: camera follows the head in first person with strong damping, short blur and ringing after blasts, no fade to black. Steering keys shorten the time a little. Setting for people who get motion sick: outside view while down.
- AI: `ai_brain` does nothing while `down`; groups count him as in trouble; friends may pull him into cover.
- Never through walls or into the ground: start the body where the capsule is free, stand up only where there is room (`Maker.spot` does that kind of search).
- Vehicles: men on open seats (technical, quad bike) can be blown off.
- Zeus: "Knock over" next to "Wound" and "Knock out" (`Maker.harm`, `ZeusInfo._harm`).
- **Test:** `tests/test_fall.gd`: every cause, everyone stands up again on flat ground, on a slope, next to a wall and in a doorway; dead stay down; no body below the ground; 40 bodies at once keep the frame time.

### 2.3 Real Arma maps

The owner has Arma with CUP Terrains. The cloud never could reach those files. Start the game, *Import an Arma map*, choose the folder, and read `report.txt` in the map's folder (`app_userdata/Armoured Assault/maps/…`). Fix what a real file does differently in `src/importer/` (`docs/ARMA_IMPORT.md` explains the steps). Those maps are licensed for use inside Arma only: for private tries, never into this repository or a build.

### 2.4 Things only a real computer can tell

- **Frame rate** on a real graphics card, in a town, in a forest and in a big battle. Then set sensible defaults in `game.gd`.
- **Listen.** Nobody has heard the sounds yet.
- **Feel.** Aiming, recoil, driving, flying and difficulty were tuned with scripted players.
- The Windows build ran only under Wine so far.

### 2.5 Small things left

- Fuel leak smoke is faint (`fx.gd`, emitter `leak`, alpha 0.20; 0.35 may be better).
- `README.md` should get a short part on armour levels and ragdolls once they exist.

## 3. How the main parts work

**World** (`src/world/world.gd`): `spawn_soldier(faction, role, p, yaw)`, `spawn_vehicle(id, p, yaw, palette)`, `ground(p)`, `drop(p)`, `ray(a, b, mask, except)`, `sees(a, b)`, `nearest_place(p)`, `locations`, `runways`, `soldiers_near(p, r)`, `vehicles_near(p, r)`, `set_time(hour)`, `overcast`, `structs` (buildings: `place`, `remove`, `demolish`, `building_at`).

**Groups** (`src/ai/ai_group.gd`): `give(order, clear)` with `{"k": …}`. On the ground: `move{p,pace,land,now,unload}`, `attack{p,r}`, `hunt{p,o}`, `patrol{pts}`, `guard`/`defend`/`stay{p,r,posts}`, `garrison{p,r}`, `follow{g}`, `leave`. In the air: `insert{p,then}`, `move`/`attack`/`hunt{p,land}`, `pickup`, `cas{p,t}`, `patrol{pts}`, `rtb{p}`, `hold`.

**Vehicles** (`src/vehicles/vehicle.gd`): `board(soldier, seat)`, `driver()`, `crew_count()`, `side_now()`, `comp{engine, fuel, …}` from 1 to 0, `hull`, `ignite()`, `explode(by)`, `repair(all)`, `rearm()`, `status_line()`, `altitude()`.

**Zeus.** `zeus.gd` is the screen: free camera (`free_cam.gd` is the simpler one), picking, selection, the thing in hand (`arm`, a dictionary with `k` for the kind), previews (`zeus_ghost.gd`), orders. `zeus_create.gd` is the right side, `zeus_who.gd` the left, `zeus_bar.gd` the top, `zeus_info.gd` the bottom. Everything that changes the world goes through `maker.gd`, which also keeps the undo list. The player's body stays behind: `player_controller.gd` `gone()` and `_away()`, helicopters hover and planes circle by themselves meanwhile (`_autopilot`). Escape adds its own entries with `zeus_tools()`.

**Garrisons** (`src/world/garrisons.gd`) fill places when the player or the Zeus eye comes near and put them to sleep again; losses are remembered.

**Tests** (`tests/base_test.gd`): `check(ok, what, detail)`, `near(a, b, tolerance)`, `load_world(map)`, `soldier(faction, role, p, yaw)`, `ticks(n)`, `secs(t)`, `until(callable, timeout)`. AI tests must create an `AIDirector` and set `world.ai`. `tests/test_zeus.gd` shows how to start the real session.

## 4. Measured figures

**Helicopters.** Climb 9 to 14 m/s. Pedals 62 to 95°/s in the hover, at most 1.6°/s at top speed. With hands off, the nose rises from −20° to level in about 3 s at speed. Flying backwards the tail comes round at 81 to 90 km/h. Autorotation sinks at 17 to 20 m/s, with a flare touchdown at 2 to 7 m/s, about 500 m of glide from 120 m. Tail rotor gone: 172°/s spin in the hover, only 10 to 13° crooked at 170 to 200 km/h.

**Planes.** Take-off run 210 to 515 m, jets pull 5.0 to 6.4 g, stall with nose drop and recovery, glide 8 to 11 to 1.

**Explosions,** destroyed within / a third damaged within, in metres:

| | Car | Armoured car | Tank |
|---|---|---|---|
| RPG high explosive | 0 / 0.5 | – | – |
| Mortar 82 mm | 0.5 / 1 | – | – |
| 122 mm | 4 / 6 | 1 / 2 | – |
| 155 mm | 4 / 8 | 2 / 4 | – |
| 250 kg bomb | 20 / 30 | 13 / 20 | 4 / 8 |
| Satchel | 4 / 6 | 1 / 3 | – / 1 |
| Anti-tank mine | 3 / 4 | 1 / 2 | – / 1 |
| Fuel or ammunition truck | 8 / 13 | 4 / 8 | – / 2 |

**Fire.** The first man is out within 0.3 s, the vehicle blows up after 8 to 16 s, 46 of 48 crew survived. **Hard landings.** Up to 5 m/s nothing, 7 m/s leaves 77 to 90 % of the hull, 12 m/s about 40 %, 22 m/s destroys. **Into a wall.** 25 km/h nothing, 50 half, 80 nearly dead, 110 destroyed.

## 5. Sources for the flight model

Arma's own numbers and pilot handbooks were used as the yardstick: the [Bohemia wiki on plane configuration](https://community.bistudio.com/wiki/Arma_3:_CfgVehicles_Plane_class_config_reference) and on the [advanced flight model](https://community.bistudio.com/wiki/Arma_3_Advanced_Helicopter_Flight_Model), the [fixed-wing dev report](https://dev.arma3.com/oprep-fixed-wing-configuration), the [RKSL flight model tool](https://www.kb.rkslstudios.info/doku.php/tools:a3flightmodeltool), [Dslyecxi's art of crashing](https://ttp3.dslyecxi.com/aof/art_of_crashing/), the [7th Ranger handbook](https://7th-ranger.com/handbook/flight-models), [helicopter-pilot notes](https://github.com/jotafeldmann/helicopter-pilot/blob/main/arma-3.md) and [AFM and SFM compared](https://detachment207hawkeye.gitlab.io/docs/afm-and-sfm/). Several of these pages could not be opened from the cloud and are known from search results and quotations only.
