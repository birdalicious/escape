Continue my Godot game "Armoured Assault" in this folder. It was built in a cloud session. Read `CLAUDE.md` first, then `docs/HANDOVER.md`: they hold my rules, the commands, the code map and the design for what comes next.

Then, in this order:

1. Check that this computer has Godot 4.7.2 with its export templates and Python 3. Tell me what is missing and how to install it. Open the project once so Godot imports everything, then run `tools/parse.sh` and a few tests, to be sure that it works here as it did in the cloud.
2. Start the game for me. Nobody has played it on a real computer yet, so ask me about frame rate, sound, and how aiming, driving and flying feel, and fix what I report.
3. Build the body armour levels (HANDOVER 2.1), then ragdolls for big hits, explosions and death (HANDOVER 2.2). Test both the way it is described there.
4. Find my Arma and CUP Terrains folder (ask me if you can't find it), import Chernarus with the game's own importer and fix whatever real files do differently. Private tries only: never put those maps into the repository.

Work in small steps, show me pictures of what changed, run the tests for the parts you touched, and tell me plainly what does not work yet. No coaching texts on the screen.
