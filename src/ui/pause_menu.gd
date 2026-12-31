class_name PauseMenu
extends Control
## Escape: stops the world, offers the way back, settings, help and the way out.

var pc: PlayerController; var box := VBoxContainer.new(); var panel := PanelContainer.new(); var sett: SettingsPanel; var help: Control

func _init(c: PlayerController) -> void:
	pc = c; set_anchors_preset(PRESET_FULL_RECT); theme = UIKit.theme(); process_mode = PROCESS_MODE_ALWAYS

func _ready() -> void:
	get_tree().paused = true; var bg := ColorRect.new(); bg.color = Color(0.03, 0.04, 0.02, 0.62); bg.set_anchors_preset(PRESET_FULL_RECT); add_child(bg); var c := CenterContainer.new(); c.set_anchors_preset(PRESET_FULL_RECT); add_child(c); c.add_child(panel); panel.custom_minimum_size.x = 420; panel.add_child(box); box.add_theme_constant_override("separation", 10); var t := UIKit.label("Paused", 44, UIKit.PAPER, UIKit.head()); t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; box.add_child(t)
	add("Back to the action", close, "enter"); if Game.mode and Game.mode.has_method("pause_actions"): for a: Array in Game.mode.pause_actions(): add(a[0], func() -> void: close(); a[1].call(), a[2])
	add("Settings", func() -> void: _open_settings(c), "gear"); add("How to play", func() -> void: _open_help(c), "question"); add("Main menu", func() -> void: get_tree().paused = false; Game.to_menu(), "exit"); (box.get_child(1) as Button).grab_focus()

func add(text: String, cb: Callable, ic: String) -> void:
	var b := UIKit.button(text, cb, ic); b.custom_minimum_size.y = 50; b.add_theme_font_size_override("font_size", 23); b.alignment = HORIZONTAL_ALIGNMENT_LEFT; box.add_child(b)

func _open_settings(c: Control) -> void:
	panel.visible = false; sett = SettingsPanel.new(); c.add_child(sett); sett.closed.connect(func() -> void: sett.queue_free(); sett = null; panel.visible = true)

func _open_help(c: Control) -> void:
	panel.visible = false; help = HelpPanel.new(); c.add_child(help); (help as HelpPanel).closed.connect(func() -> void: help.queue_free(); help = null; panel.visible = true)

func _input(e: InputEvent) -> void:
	if e.is_action_pressed("pause", false):
		get_viewport().set_input_as_handled()
		if sett: sett.closed.emit()
		elif help: (help as HelpPanel).closed.emit()
		else: close()

func close() -> void:
	get_tree().paused = false; Game.save_settings(); pc.close_screen()

func _exit_tree() -> void:
	if get_tree(): get_tree().paused = false
