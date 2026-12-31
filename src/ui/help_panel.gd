class_name HelpPanel
extends PanelContainer
## One page that explains the controls that matter.

signal closed

func _init() -> void:
	theme = UIKit.theme(); custom_minimum_size = Vector2(1640, 700)

func _ready() -> void:
	var v := VBoxContainer.new(); add_child(v); var top := HBoxContainer.new(); v.add_child(top); var t := UIKit.label("How to play", 34, UIKit.PAPER, UIKit.head()); t.size_flags_horizontal = SIZE_EXPAND_FILL; top.add_child(t); top.add_child(UIKit.button("Back", func() -> void: closed.emit(), "back")); var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 34); v.add_child(h); var k := func(a: String) -> String: return Game.key_name(a)
	_col(h, [["The wheel", ""], ["Tap " + k.call("wheel"), "do the obvious thing to what you look at: get in, open, loot, revive"], ["Hold " + k.call("wheel"), "every option. The world is in the upper half, you are in the lower half, so you never bandage yourself by accident. Flick and let go."], ["On foot", ""], [k.call("lean_left") + " / " + k.call("lean_right"), "lean"], [k.call("ads"), "aim (hold: focus)"], [k.call("sprint"), "sprint; hold your breath while aiming"], [k.call("crouch") + " / " + k.call("prone"), "crouch / lie down"], [k.call("jump"), "climb over; open the parachute"], [k.call("bipod"), "rest the weapon on something"], [k.call("grenade"), "tap: throw, hold: aim the throw (mouse wheel: strength)"], [k.call("zero_up"), "sight range up, " + k.call("zero_down") + ": down"], [k.call("fire_mode"), "fire mode"],
		["Zeus", ""], [k.call("zeus"), "leave your body and put down soldiers, vehicles, buildings and explosions anywhere, or tell groups what to do. All keys are behind its \"Keys\" button."]])
	_col(h, [["Vehicles", ""], [k.call("ads"), "gun sight"], [k.call("fire_mode") + " / " + k.call("reload"), "next weapon / next ammunition"], [k.call("v_lock"), "measure the range, lock on"], [k.call("v_flares"), "smoke or flares"], [k.call("v_engine"), "engine"], [k.call("third_person"), "outside view"], ["Artillery", ""], [k.call("map"), "click the target, close the map, fire when it says LAID"], ["Planes", ""], [k.call("v_up") + " / " + k.call("v_down"), "throttle"], ["Mouse, WASD", "roll, then pull: that is how she turns"], [k.call("v_yaw_left") + " / " + k.call("v_yaw_right"), "rudder, for small corrections"], ["Take-off", "full throttle, pull up at 200 km/h"], [k.call("v_gear") + " / " + k.call("v_flaps"), "wheels / flaps"], ["Too slow", "the nose drops: let it, give full throttle, then pull gently"]])
	_col(h, [["Helicopters", ""], ["Mouse, WASD", "tilt: nose down to go, nose up to stop, bank to turn"], [k.call("v_up") + " / " + k.call("v_down"), "more / less lift"], [k.call("v_yaw_left") + " / " + k.call("v_yaw_right"), "pedals: strong in the hover, nearly nothing at speed"], [k.call("v_hover"), "auto-hover, the easy way to land"], ["At speed", "the nose wants to rise, keep pushing it down"], ["Backwards", "only slowly: above 80 km/h she swaps ends"], ["When things break", ""], ["Engine out", k.call("v_down") + " at once, nose level, about 100 km/h. At 20 m raise the nose, just above the ground pull " + k.call("v_up")], ["Tail rotor gone", "fly fast and she goes straight. In a spin: " + k.call("v_down") + ", engine off"], ["Main rotor, wing", "jump, then " + k.call("jump") + " opens the parachute"], ["Lamps", "pale: damaged, orange: badly, red: gone. ATRQ is the tail rotor, MROT the main rotor"], ["MISSILE", k.call("v_flares") + " and turn hard"]])

func _col(to: Control, rows: Array) -> void:
	var g := VBoxContainer.new(); g.size_flags_horizontal = SIZE_EXPAND_FILL; g.add_theme_constant_override("separation", 5); to.add_child(g)
	for r: Array in rows:
		if r[1] == "": var l := UIKit.label(r[0], 24, UIKit.ACCENT, UIKit.head2()); g.add_child(l); continue
		var h := HBoxContainer.new(); var a := UIKit.label(r[0], 19, UIKit.PAPER, UIKit.bold()); a.custom_minimum_size.x = 150; a.size_flags_vertical = SIZE_SHRINK_BEGIN; h.add_child(a); var b := UIKit.label(r[1], 18, UIKit.MUTED); b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; b.size_flags_horizontal = SIZE_EXPAND_FILL; h.add_child(b); g.add_child(h)
