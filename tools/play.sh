#!/bin/bash
# tools/play.sh outdir --scene=name [...]  : scripted play-through with the real controller and HUD, saves stills
# --fixed-fps: every undrawn frame is 1/60 s of game time, so waiting costs as little as in the headless tests. Drawing is off (render_loop_enabled) except for the last frames before a picture.
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh; O="$1"; shift; mkdir -p "$O"
timeout "${TIMEOUT:-280}" "${SCREEN[@]}" "$GD" --path . --fixed-fps 60 --rendering-method forward_plus --audio-driver Dummy res://tests/play.tscn -- --out="$O" "$@" 2>&1 | awk '/^WARNING/{w=1;next} /^(SCRIPT ERROR|ERROR)/{w=0; if(!s[$0]++){print; e=5} else e=0; next} /^ +(at:|GDScript backtrace|\[[0-9]+\])/{if(!w&&e>0){print; e--} next} /^$/{next} /Godot Engine|^Vulkan|ALSA|XDG_RUNTIME|dbus/{next} {w=0;e=0;print}' | head -${LIMIT:-60}
