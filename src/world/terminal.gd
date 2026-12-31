class_name Terminal
extends Node3D
## A radio desk in a relay or radar station. What it is good for is up to the game mode.

var site: Garrisons.Site; var read := false

static func create(s: Garrisons.Site, x: Transform3D) -> Terminal:
	var t := Terminal.new(); t.site = s; t.transform = x; t.add_to_group("usable"); Game.world.add_child(t)
	if Sfx.live(): Sfx.loop("radio_static_loop", t, -16.0, 22.0, "Ambient")
	return t

func wheel_name() -> String: return "Radio desk"
func wheel_actions(s: Soldier) -> Array: return Game.mode.terminal_actions(s, self) if Game.mode and Game.mode.has_method("terminal_actions") else []
