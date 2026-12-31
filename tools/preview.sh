#!/bin/bash
# Render GLB models with the game's materials. See tools/viewer/viewer.gd for options.
# Needs GODOT=/path/to/godot (defaults to `godot` on PATH). Uses Xvfb when there is no display.
cd "$(dirname "$0")/.." || exit 1
G="${GODOT:-godot}"; RUN=""; [ -z "$DISPLAY" ] && RUN="xvfb-run -a -s '-screen 0 320x200x24'"
eval $RUN '"$G"' --path . --rendering-method forward_plus --resolution 320x200 --audio-driver Dummy -s tools/viewer/viewer.gd -- '"$@"' 2>&1 | grep -v -E "ALSA|dbus|status < 0|at: init_|Godot Engine|Vulkan 1|^$|WARNING: .*leak|at: (finalize|cleanup)|XDG_RUNTIME" | head -40
