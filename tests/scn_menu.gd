extends RefCounted
## The main menu and its panels.
func run(h: Node) -> void:
	RenderingServer.render_loop_enabled = false; var b: Control = load("res://src/ui/boot.tscn").instantiate(); h.add_child(b); b.set_anchors_preset(Control.PRESET_FULL_RECT)
	for i in 30: await h.get_tree().process_frame
	await shot(h, "menu"); b._sandbox(); await h.get_tree().process_frame; await shot(h, "menu_sandbox"); b._escape(); await h.get_tree().process_frame; await shot(h, "menu_escape")
	b._show_panel(SettingsPanel.new()); await h.get_tree().process_frame; await shot(h, "menu_settings"); b._show_panel(HelpPanel.new()); await h.get_tree().process_frame; await shot(h, "menu_help")
	if h.a.has("home"): await imports(h, b)

## The import screen from the search to a finished map, in a make-believe home folder (make_sample.py --steam).
func imports(h: Node, b: Control) -> void:
	var was := OS.get_environment("HOME"); OS.set_environment("HOME", h.a.home); b._import(); await h.get_tree().process_frame; await shot(h, "import_empty"); var s: ImportScreen = b.open; s._choose(); for i in 3: await h.get_tree().process_frame
	await shot(h, "import_folder"); s.pick.hide(); s._search(); var t := Time.get_ticks_msec(); while s.was_busy and Time.get_ticks_msec() - t < 20000: await h.get_tree().process_frame
	OS.set_environment("HOME", was); await shot(h, "import_found"); var l := s.finder.list().filter(func(w: Dictionary) -> bool: return w.fail == ""); s._import(l[0]); t = Time.get_ticks_msec()
	while s.job and s.job.part < 0.5 and Time.get_ticks_msec() - t < 60000: await h.get_tree().process_frame
	for i in 40: await h.get_tree().process_frame
	await shot(h, "import_busy"); RenderingServer.render_loop_enabled = true; while s.job and Time.get_ticks_msec() - t < 120000: await h.get_tree().process_frame
	print("import took ", Time.get_ticks_msec() - t, " ms"); await shot(h, "import_done"); s._lists(); await h.get_tree().process_frame; await shot(h, "import_list"); s.play.emit("escape", ImportJob.folder_for(l[0])); await h.get_tree().process_frame; await shot(h, "import_escape"); b._play_on("sandbox", ImportJob.folder_for(l[0])); await h.get_tree().process_frame; await shot(h, "import_sandbox")
	b._import(); await h.get_tree().process_frame; s = b.open; if h.a.has("remove"): s._remove(ImportJob.folder_for(l[0])); await shot(h, "import_sure"); s._remove(ImportJob.folder_for(l[0])); print("removed: ", not DirAccess.dir_exists_absolute(ImportJob.folder_for(l[0]))); await shot(h, "import_removed")

func shot(h: Node, n: String) -> void:
	RenderingServer.render_loop_enabled = true; for i in 4: await h.get_tree().process_frame
	await RenderingServer.frame_post_draw; h.get_viewport().get_texture().get_image().save_png((h.a.out as String).path_join(n + ".png")); print("snap ", n); RenderingServer.render_loop_enabled = false
