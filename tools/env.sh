# Read by the other scripts here: finds Godot and a screen.
# GODOT=/path/to/godot when it is not on the PATH. On Windows use Git Bash and the "..._console.exe", else nothing is printed.
GD="${GODOT:-$(command -v godot || command -v godot4 || ls /Applications/Godot.app/Contents/MacOS/Godot 2>/dev/null)}"
[ -n "$GD" ] || { echo "Godot 4.7 not found. Set GODOT=/path/to/godot"; exit 1; }
SCREEN=(); [ -z "$DISPLAY$WAYLAND_DISPLAY" ] && command -v xvfb-run >/dev/null 2>&1 && SCREEN=(xvfb-run -a -s "-screen 0 1920x1080x24")      # a machine without a screen
command -v timeout >/dev/null 2>&1 || { timeout() { shift; "$@"; }; export -f timeout; }                                                    # macOS has none
export GD
