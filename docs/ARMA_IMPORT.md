# Importing an Arma map

The main menu has *Import an Arma map*. It reads a map such as Chernarus from your own Arma folder and rebuilds it for this game, so that Sandbox and Escape can be played on it.

**Please note:** maps from Arma and from CUP Terrains are licensed for use inside Arma only. An imported map is therefore just for private tries on your own computer: do not share it, and do not ship it with a game. Nothing from those games comes with this one.

**How far this is tested:** only with map files that `tools/importer/make_sample.py` writes from our own map, in the formats of Arma 2 and Arma 3. **No real Arma or CUP file has been read yet**, because none was at hand. The formats come from public descriptions, so a real map may well show something these samples do not have.

## How to do it

1. Start the game, choose *Import an Arma map*, then *Search my computer*. It looks through your Steam libraries, Arma folders and Workshop mods. If it finds nothing, *Choose a folder…* and pick the mod's folder, for example `@CUP Terrains - Maps`.
2. Press *Import* next to the map. A map of 15 km took about 25 seconds on the test machine, one of 30 km about a minute.
3. Press *Sandbox* or *Escape*. The map stays in the list under *Ready to play*, and *Escape* gets a line where you choose the map.

Your Arma files are only read, never changed. Imported maps lie in `%APPDATA%\Godot\app_userdata\Armoured Assault\maps` on Windows and in `~/.local/share/godot/app_userdata/Armoured Assault/maps` on Linux. *Remove* in the list deletes them.

## What comes across

| From the Arma map | Here |
|---|---|
| Shape of the land, sea level, ponds | the same, to within about 15 cm on average |
| Roads and tracks | the same course, joined into one net that vehicles can follow. Bridges become dams |
| Trees and bushes | the same places, with our 13 kinds in place of theirs. Above 1.3 million plants some are left out |
| Houses, barns, halls, churches, towers | the model of ours that fits the name and the outline best, turned the same way. You can walk into ours |
| Walls, fences, hay bales, benches, power poles, wrecks and so on | our own, in the same places |
| Names of towns, hills and airfields | the same |
| Runways | found and levelled, with parking for aircraft beside them |

Fields, sand, rock and forest floor are painted anew from the lie of the land and the trees. Arma's own ground pictures, models, sounds and missions are not touched at all.

An Arma map has no prisons, manned bases or mortar pits, so the importer adds them: it looks for level, dry, empty ground near a road, clears it and builds. How many depends on the size of the land. A map of 15 km gets about 4 prisons, 6 bases, 13 depots, 10 mortar pits and 8 camps.

## What does not work

* Maps in `.ebo` files, which are locked. Arma 3 keeps some of its own maps that way, Tanoa and Livonia for example. They do not show up in the list.
* Maps smaller than 1 km or larger than 40 km across.
* Objects with names the importer cannot make sense of are left out. `report.txt` in the map's folder lists them, and says for every other Arma model what it became and how often. The table behind it is `src/importer/arma_names.gd`: one line per kind of thing, easy to add to. If an imported map looks wrong somewhere, that report is the place to start.

## For the curious

| File in `src/importer` | |
|---|---|
| `world_finder.gd` | looks for maps on the computer |
| `pbo.gd`, `bis_reader.gd`, `rap.gd`, `wrp.gd`, `road_shapes.gd` | read Arma's archives, packed data, settings, worlds and road files |
| `arma_names.gd` | what each Arma object becomes |
| `arma_map.gd` | builds our map: land, roads, houses, plants, ground |
| `site_planner.gd`, `place_maker.gd` | bases, prisons and depots; towns, streets and farms |
| `map_painter.gd` | draws the paper map |
| `import_job.gd`, `src/ui/import_screen.gd` | runs it all, and the screen you see |

Tests: `bpython` below stands for any Python with numpy, scipy and pillow.

```
bpython tools/importer/make_sample.py /tmp/a2              # an Arma 2 style map from ours; --lzo writes the Arma 3 style
tools/test.sh import:read,convert -- --dir=/tmp/a2 --out=/tmp/a2_map
tools/test.sh import:little                                # small worlds made up on the spot: a strait, bare grass, only sea
tools/test.sh escape:cell -- --map=/tmp/a2_map             # play tests on the result
```
