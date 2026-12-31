# Armoured Assault

A light-hearted military sandbox with blob people, and a prison escape on top of it. Made with Godot 4.7.

## Playing

**Finished build:** unzip it and start `ArmouredAssault.exe` (Windows) or `ArmouredAssault.x86_64` (Linux). Keep the `.pck` file next to it. Windows may warn about an unknown publisher, because the program is not signed: *More info*, then *Run anyway*.
**From this folder:** open `project.godot` with Godot 4.7.2 and press F5. The first start takes a moment while Godot imports everything. Should Godot close itself while doing that (it happened once in about forty tries), open the project again and it carries on.

It needs a graphics card with Vulkan. If it runs slowly, turn down shadows, view distance and grass in *Settings*.

### The modes

* **Escape** – You sit in a cell in one of four prisons with a bent spoon. Get out, bonk a guard, take what he carries, and find a soldier with a map somewhere outside. The map shows question marks: some hide weapons or vehicles, some just more trouble. Call a pick-up and reach it alive.
  * Every shot, body and alarm raises the **heat**. The more heat, the more they send: a patrol, a truck of soldiers, armoured cars, helicopters, tanks. All of it starts at a real base, depot or airfield on the map and has to get to you. Destroy the depot and it stops coming.
  * Stay in one place too long after they have reported you, with none of their own men still alive near you, and the **mortar pits** open up. The pits are on the map as well; take them out or use them yourself.
  * At night lamps matter. The little blob in the corner goes dark when you stand in the shadows. You can shoot lamps out. Searchlights swing back when something moves at the edge of the beam.
* **Sandbox** – Every weapon, vehicle, aircraft and gun emplacement to try out. **F6** opens the menu: make anything appear, start battles, change time and weather, put artillery down somewhere, fly around freely.
* **Zeus** – Press **Y** in Sandbox or in Escape and leave your body. You look down on the map from wherever you like and put things there: groups, single soldiers, every vehicle with or without a crew (aircraft on the ground or already flying), crates, mines, cover, whole buildings, mortar salvos, air strikes and every kind of explosion.
  * Click or drag a box to select, drag to carry, right click to send them somewhere, attack or get in. The panel at the bottom has all orders, and also mends, copies, breaks single parts ("Tail rotor", "A track", "Fuel tank"), puts you into the driver's seat or into that soldier's boots. Ctrl+Z takes back.
  * Space stops time while you set things up. Your body is safe meanwhile unless you switch that off, and what you were flying hovers or circles until you are back.
  * In Escape, the *Events* tab also changes the heat, gives you the map, brings the helicopter home to where you click, and sends any kind of search party after you, from the nearest base that has one. The end screen will mention that you had help.
  * The *Keys* button in the top bar lists everything.

* **Import an Arma map** – If you own Arma 2 or Arma 3 with a map such as Chernarus (for example from CUP Terrains), the game can read it from your own folder and rebuild it here with our models: hills, roads, woods, houses, fences and place names. Sandbox and Escape then work on it. Those maps are licensed for use inside Arma only, so an imported one is just for private tries: do not share it. More in `docs/ARMA_IMPORT.md`.

### Controls

All keys can be changed in *Settings*.

| On foot | |
|---|---|
| **Ctrl (tap)** | do the obvious thing with what you look at: get in, open, loot, revive |
| **Ctrl (hold)** | the wheel. The world is in the upper half, you and your body are in the lower half, so you never bandage yourself when you meant to jump into a car. Flick the mouse and let go |
| Q / E | lean |
| Right mouse | tap: aim down the sights, hold: zoom in for a closer look (*Settings* has a switch for "hold to aim") |
| Shift while aiming | hold your breath |
| Shift, X, Z, Space | sprint, crouch, lie down, climb over things |
| B | rest the weapon on a wall or the ground |
| R, F, Page up / down | reload, fire mode, sight range |
| G, H | grenade (tap: throw, hold: aim), next kind of grenade |
| 1 2 3 4 5 | rifle, pistol, launcher, binoculars, lower weapon |
| I, M, K, N, L | inventory, map, tasks, night vision, weapon light |
| Y, F6 | Zeus, sandbox menu |
| F1 – F4 | your squad: follow, hold, attack there, hold or open fire |

| In vehicles | |
|---|---|
| Right mouse, F, R, T | gun sight, next weapon, next ammunition, measure range / lock on |
| C, L, H, O | smoke or flares, lights, horn, engine |
| Helicopter | mouse and WASD tilt, Shift / Z more or less lift, Q / E pedals, X auto-hover |
| Plane | mouse and WASD roll and pull, Shift / Z throttle, Q / E rudder, G wheels, B flaps |
| Artillery | M: click the target on the map, close the map, fire when it says LAID |

### Flying

Helicopters and planes feel the air, much as in Arma 3.

* **Helicopters** go where they lean: nose down to go, nose up to stop, bank to turn. The pedals bite in the hover and do next to nothing at speed, because the tail fin holds her straight. The faster you go, the more the nose wants to rise, so keep pushing it down. Backwards works only slowly: above 80 km/h the tail comes round and she swaps ends.
* **Planes** turn by rolling and then pulling. Take off with full throttle and pull at about 200 km/h. Too slow, and the nose drops: let it, give full throttle, then pull gently.
* **Engine out in a helicopter:** Z at once, nose level, about 100 km/h. The falling air keeps the rotor turning. At 20 m raise the nose to slow down, and just above the ground pull Shift.
* **Tail rotor gone:** fly fast and she goes nearly straight; slow down and she spins. If she already spins: Z, engine off with O, and down.
* **Main rotor or a wing gone:** jump. Space opens the parachute.
* The lamps on the panel go pale, orange and red as parts get worse: ATRQ is the tail rotor, MROT the main rotor. When MISSILE lights up: C and turn hard.

## What is in it

* **People**: blobs with uniforms, 8 helmets, 8 kinds of vests and belts, backpacks, night vision, and faces that follow what they look at. Each body part has its own wounds; bandages, tourniquets, morphine and blood bags.
* **Weapons**: 13 rifles, machine guns and shotguns, 2 pistols, 4 launchers, grenades, sights, suppressors, bipods and a grenade launcher. Bullets fly for real: gravity, drag, penetration by energy and material, ricochets, tracers, and the crack arrives before the bang.
* **41 vehicles and guns**: cars, jeeps, trucks, armoured cars, troop carriers, two tanks, self-propelled artillery, rocket truck, anti-air tank, 6 helicopters, 4 planes, and 8 emplacements from machine gun to howitzer. Every seat and gun works for you and for the soldiers. Armour has thickness and angles; engines, tracks, turrets, rotors, fuel and ammunition can be hit on their own. A burning vehicle gives its crew some seconds to get out, and a fuel truck takes its neighbours with it. What each explosion does to what, and at which distance, is in `docs/DAMAGE_CHECKS.md`.
* **Soldiers that work as a group**: they keep formation, spread into cover, pin you down while others go around, throw grenades and smoke, use rockets on vehicles, drag their wounded away, crew empty guns and vehicles, call artillery and bring reinforcements by truck and helicopter.
* **Sound with distance**: a shot 900 m away is seen first and heard two and a half seconds later, and bangs roll back from hills, forest edges and house fronts. Wind, birds, crickets and generators depend on where you are and what time it is. Birds go quiet after a shot, tank crews hear the world through steel, and a jet is heard well behind the place where you see it.
* **Gloopnarus**: a 15 × 15 km island with 2 cities, 7 towns, 30 villages and hamlets, 4 prisons, 6 bases, 2 airfields, a harbour, depots, mortar pits, camps and about 720,000 trees and bushes. You can walk into the houses.

## Working on it

`CLAUDE.md` has the rules, commands and code map, `docs/HANDOVER.md` what is finished and what comes next, `docs/PROMPT.md` a text to start a new Claude Code session with. `python3 tools/build.py` makes the finished games and the zips.

## For the next game mode

A mode is one script in `src/modes/` that extends `GameMode`. `src/modes/sandbox.gd` is the simplest example. It gets a loaded `World` with:

* `world.spawn_soldier`, `world.spawn_vehicle`, `world.ai.spawn_group`, `world.ai.spawn_crewed`, `world.ai.fire_mission`
* `world.locations`: every place on the map with its parking spots, guard posts, gun pits and loot spots
* `Garrisons` (`src/world/garrisons.gd`): fills places with men and vehicles when somebody comes near, remembers losses, and sends real reinforcements

| Folder | |
|---|---|
| `src/character`, `src/weapons`, `src/combat` | blobs, guns, bullets, wounds |
| `src/vehicles`, `src/core/vdb.gd` | driving, flying, turrets, armour; all vehicle data in one table |
| `src/ai` | groups, single soldiers, vehicle crews, pilots, the director |
| `src/world` | map streaming, buildings, doors, lamps, roads, path finding |
| `src/modes`, `src/ui` | game modes, menus, HUD, wheel, map, inventory |
| `src/importer` | reads Arma maps and rebuilds them for this game |
| `tools/blender` | scripts that build every model; `tools/terrain` bakes the map; `tools/audio` makes the sounds |
| `tests` | the automatic checks, `docs/VEHICLE_CHECKS.md` is the report about every single vehicle |

`tools/suite.sh LOGDIR ai:fight guns escape:cell …` runs checks, `tools/vehicles.sh` puts all vehicles through theirs, `tools/parse.sh` compiles every script. `ai:marks` is a shooting range for the soldiers, `--test=audio` records what the player would hear, and `tools/audio/listen.py` turns that into numbers and pictures.

## Good to know

* It was built and tested on a machine without a graphics card. All pictures and checks come from there, so **the frame rate on a real computer has not been measured** and the graphics settings may need another look.
* The Windows version was started under Wine, a stand-in for Windows on Linux: menu, sandbox, spawn menu, shooting, the start of Escape and the map import worked. It has not run on a real Windows PC yet.
* **Nobody has listened to the sounds yet.** They are made by scripts. The mix was recorded in the game and measured (loudness, delay, echoes, distortion), but no person has heard it, so some of it may simply sound wrong.
* Flying was compared with figures from Arma's own configuration and pilot handbooks, not side by side with the game.
* Handling, aiming and difficulty were tuned with scripted players, not by hand. The numbers that matter are in `src/core/vdb.gd` (vehicles), `src/autoload/db.gd` (weapons) and at the top of `src/modes/escape.gd` and `src/modes/heat.gd`.
* **The Arma import has never seen a real Arma file.** It was tested with map files made from our own map in the formats of Arma 2 and Arma 3. If a real map fails or looks wrong, `report.txt` in the map's folder says what became what.
* It is single player.

## Credits

All models, textures, sounds, code and the map were made for this game. Fonts: Fredoka and Barlow Semi Condensed, both under the SIL Open Font License (texts in `assets/ui/fonts`). Engine: [Godot](https://godotengine.org), MIT license.
