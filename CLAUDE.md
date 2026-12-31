# Armoured Assault

A single-player military sandbox with blob people, made in **Godot 4.7.2** (GDScript, Jolt physics, Forward+), plus an escape mode in the spirit of Arma 3's "co10 Escape". Everything in it (models, textures, sounds, map, code) was made for this game by scripts in `tools/`.

**Read `docs/HANDOVER.md` before you start work.** It says what is finished, what is asked for next (with a design for each), and how the parts fit together. `README.md` is the player's manual.

## What the owner wants, always

- It should **feel like Arma 3**: weight, lean, sway, suppression, real ballistics, groups that fight as groups, a flight model as close to Arma's as possible "because I think it is fun".
- **Light-hearted blob people**, in the style of "Dear Passengers". Jokes in names and small texts are welcome.
- **No coaching on the screen.** No "pull up now", no "press X to land". Lamps, gauges, sounds and short facts are fine. Flying tips live on the help page and in the README only.
- **The Ctrl wheel never does the wrong thing.** The world is in the upper half, your own body in the lower half. In a fire fight you must get into the car, not bandage yourself.
- **Nothing comes out of thin air in Escape.** Every patrol, truck, helicopter and mortar shell starts at a real place on the map, and destroying that place stops it.
- **Everything can be tried out from inside the game**: whatever is added must also be reachable from Zeus (Y) and the sandbox menu (F6), in Sandbox and in Escape.
- **Each vehicle, weapon and new feature gets its own automatic check**, and reports say honestly what was measured, what was not, and what failed.

## Commands

The scripts are bash (on Windows: Git Bash). They find Godot on the PATH or through `GODOT=/path/to/godot`; on Windows point it at the `..._console.exe`.

| | |
|---|---|
| `tools/parse.sh` | compiles every script and shader, must end with "0 bad". `IMPORT=0 tools/parse.sh` is faster when no file was added |
| `python3 tools/lint.py` | finds one-line `if … else` traps that Godot accepts but reads differently |
| `tools/suite.sh LOGS -j 3 zeus guns ai:fight` | runs tests side by side. Without names: all of them (about 10 minutes). Read with `grep -h "FAIL\|passed\|SCRIPT ERROR" LOGS/*.log` |
| `tools/test.sh NAME[:part] -- --opt=v` | one test with its full output |
| `tools/vehicles.sh` | puts every vehicle through its checks and writes `docs/VEHICLE_CHECKS.md` |
| `tools/play.sh OUT --scene=zeus --noworld=1` | plays a scripted scene (`tests/scn_*.gd`) and saves pictures: look at them after every visible change |
| `python3 tools/build.py` | exports Windows and Linux and packs the zips (needs the export templates) |

After a change: parse, lint, the tests of the part you touched, a picture if it can be seen. Before handing over a build: the whole suite. A test with a `SCRIPT ERROR` still ends with exit code 0, so always look for that word.

## Where things are

| | |
|---|---|
| `src/autoload/` | `game.gd` settings, keys, difficulty, `db.gd` weapons, ammunition, gear, explosions, `ballistics.gd` bullets and blast, `sfx.gd` sound, `fx.gd` particles |
| `src/core/` | `vdb.gd` all vehicle data, `loadouts.gd` factions, roles, group templates, `c.gd` constants and helpers |
| `src/character/`, `src/weapons/`, `src/combat/` | `soldier.gd` body, wounds, movement, `soldier_rig.gd` the visible blob, `inventory.gd`, `firearm.gd`, grenades, mines |
| `src/vehicles/` | `vehicle.gd` damage and seats, `drive_ground.gd`, `drive_air.gd` (the flight model), `turret.gd`, `vehicle_vis.gd` |
| `src/ai/` | `ai_group.gd` orders and tactics, `ai_brain.gd` one man, `ai_crew.gd` drivers and gunners, `ai_pilot.gd`, `ai_director.gd` all of them |
| `src/world/` | streaming terrain, vegetation, buildings, doors, lamps, navigation, `garrisons.gd` fills places and sends reinforcements |
| `src/modes/` | `game_mode.gd` base, `sandbox.gd`, `escape.gd`, `heat.gd`, `maker.gd` puts anything into the world, `palette.gd` what there is to put |
| `src/ui/` | `player_controller.gd` input and camera, `interact.gd` + `wheel.gd` the Ctrl wheel, `hud.gd`, `zeus*.gd` the Zeus screen, menus, map |
| `src/importer/` | reads Arma 2/3 maps from the player's own folder |
| `tests/` | `test_*.gd` checks, `scn_*.gd` picture scenes, `base_test.gd` helpers |
| `tools/` | Blender model scripts, sound synthesis, map baker, build and test scripts |

A new game mode is one script that extends `GameMode`, listed in `MODES` in `src/world/session.gd`.

## Code style

Dense GDScript: short names, one-line functions, `;` between statements, tabs, a `##` line above whatever is not obvious. Keep to it in existing files.

Traps that have cost time:

- `else` on a new line belongs to the **innermost** one-line `if` or `for … if` of the line above. `if a: x; b` puts `b` inside the `if`. When in doubt write normal blocks.
- A one-line `func`, lambda, `match` branch or loop cannot also have an indented block below it.
- `:=` cannot infer a type from Array or Dictionary elements. `filter()` and `slice()` return untyped arrays: use `.assign()`.
- Freed objects crash typed parameters, typed loop variables and lambda captures: pass them as `Variant` and ask `is_instance_valid`.
- Do not name a method `free`, `wrap` or `_set`. An overridden `_process` does not call the parent's.
- `vector * basis` means "into local space". Bit operators bind tighter than `==`.
- Physics runs at 60 ticks with interpolation: after moving something by hand call `reset_physics_interpolation()`.
- `world.ai` is null on the proving ground until somebody creates the `AIDirector`; the real session (`src/world/session.tscn`) always has one.
- The proving ground is flat (y = 14) only for x −600…600, z −400…500.

## Git

Commit only when asked. `.godot/` is not in the repository: Godot rebuilds it on the first start, which takes a few minutes. `.import` and `.uid` files belong in it.
