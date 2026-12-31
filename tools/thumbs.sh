#!/bin/bash
# tools/thumbs.sh [--what=...] : pictures of items and vehicles for the menus
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh
timeout "${TIMEOUT:-170}" "${SCREEN[@]}" "$GD" --path . --rendering-method forward_plus --resolution 320x180 --audio-driver Dummy res://tools/viewer/thumbs.tscn -- "$@" 2>&1 | grep -v -E "ALSA|dbus|Godot Engine|Vulkan 1|^$|XDG_RUNTIME|godot-cpu" | head -${LIMIT:-20}
