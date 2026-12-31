class_name GameMode
extends Node
## Rules on top of the world. World, HUD, map and wheel call these hooks when a mode defines them.

var world: World; var pc: PlayerController; var opts := {}; var maker: Maker
var faction := "west"; var role := "leader"            # whose side the player is on, for everything that is made to appear
var marks: Array = []                                  # extra signs on the map

func begin(w: World, o: Dictionary) -> void:
	world = w; opts = o; pc = PlayerController.new(); add_child(pc)
	maker = Maker.new(); maker.name = "Maker"; maker.mode = self; maker.world = w; maker.pc = pc; add_child(maker)

## Puts a fresh soldier under the player's control.
func enter(fac: String, what: String, p: Vector3, yaw := 0.0) -> Soldier:
	var s := world.spawn_soldier(fac, what, p, yaw); s.display_name = Game.settings.get("player_name", "You"); pc.attach(s); return s

## Another uniform for the same person. They stay on the side they are on.
func respawn_as(f: String, r: String) -> void:
	var s := pc.s; if s == null or s.dead: return
	var side := s.side; Loadouts.equip(s, f, r); s.side = side; if s.rig: s.rig.repaint(s.palette)
	s.refresh_weapon(); s.inv.changed.emit()

## F6: the menu with pictures. Y: the view from above.
func open_menu() -> void:
	if pc.screen is SandboxMenu: pc.close_screen()
	elif pc.s: pc.open_screen(SandboxMenu.new(pc, self))

func open_zeus() -> void:
	if pc.screen is Zeus: pc.close_screen()
	elif pc.s: pc.open_screen(Zeus.new(pc, self))

## Whose body the player may take over from the Zeus screen.
func may_be(s: Soldier) -> bool: return not s.dead

func objective_text() -> String: return ""
func pause_actions() -> Array: return [["Zeus", open_zeus, "crown"], ["Sandbox menu", open_menu, "crate"]]
func map_markers() -> Array: return marks
## What only this mode can do for Zeus: [title, entries]. An entry is {"text", "icon", "do": callable} (a button), {"text", "icon",
## "at": callable(p)} (the next click on the ground) or {"text", "max", "get", "set", "show"} (a slider). Callables return a few words.
func zeus_tools() -> Array: return []
