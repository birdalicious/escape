#!/bin/bash
# tools/shot.sh outdir --shots="..." [...]  : render stills of the running game (software Vulkan works, just slowly)
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh; O="$1"; shift; mkdir -p "$O"
timeout "${TIMEOUT:-280}" "${SCREEN[@]}" "$GD" --path . --rendering-method forward_plus --audio-driver Dummy res://tests/shot.tscn -- --out="$O" "$@" 2>&1 | awk '/^WARNING/{w=1;next} /^(SCRIPT ERROR|ERROR)/{w=0; if(!s[$0]++){print; e=5} else e=0; next} /^ +(at:|GDScript backtrace|\[[0-9]+\])/{if(!w&&e>0){print; e--} next} /^$/{next} /Godot Engine|^Vulkan|ALSA|XDG_RUNTIME|dbus/{next} {w=0;e=0;print}' | head -${LIMIT:-60}
