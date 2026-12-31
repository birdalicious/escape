"""Section 1 of docs/ASSET_SPEC.md: every weapon, launcher, throwable, attachment and round -> assets/models/weapons/.

  bpython tools/blender/weapons.py                       # build all (about 2 minutes)
  bpython tools/blender/weapons.py carbine_556 optic_rds # build some
  bpython tools/blender/weapons.py guns|launchers|items|attachments|ordnance
  WTRI=1 bpython tools/blender/weapons.py rpg7           # also print where the triangles go (skips the budget check)

The models live in weapons_west.py, weapons_east.py, weapons_launchers.py, weapons_items.py, weapons_attach.py and
weapons_ordnance.py; weapons_lib.py holds the shared helpers and the iron-sight ray test."""
import sys
import weapons_west, weapons_east, weapons_launchers, weapons_items, weapons_attach, weapons_ordnance
from weapons_lib import run

GROUPS = {"guns": {**weapons_west.MODELS, **weapons_east.MODELS}, "launchers": weapons_launchers.MODELS, "items": weapons_items.MODELS,
          "attachments": weapons_attach.MODELS, "ordnance": weapons_ordnance.MODELS}
MODELS = {name: fn for group in GROUPS.values() for name, fn in group.items()}

def main():
    names = []
    for a in sys.argv[1:]: names += list(GROUPS[a]) if a in GROUPS else [a]
    run(MODELS, names or list(MODELS))

if __name__ == "__main__": main()
