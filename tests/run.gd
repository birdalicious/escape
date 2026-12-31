extends Node
func _ready() -> void:
	var a := {}; for s in OS.get_cmdline_user_args(): var kv := s.trim_prefix("--").split("=", true, 1); a[kv[0]] = kv[1] if kv.size() > 1 else "1"
	Engine.time_scale = 1.0; if a.has("sound"): Sfx.quiet = false; Sfx.recording = true
	seed(int(a.get("seed", "1"))); var t0 := Time.get_ticks_msec(); var bad := 0
	for n: String in (a.get("test", "") as String).split(",", false):
		var p := "res://tests/test_%s.gd" % n; if not ResourceLoader.exists(p): print("no test ", n); bad += 1; continue
		print("== ", n); var gs: GDScript = load(p); if gs == null or not gs.can_instantiate(): print("== %s: does not compile" % n); bad += 1; continue
		var t: BaseTest = gs.new(); t.args = a; add_child(t); await t.run(); bad += t.fails; print("== %s: %d passed, %d failed (%.1f s)" % [n, t.passes, t.fails, (Time.get_ticks_msec() - t0) / 1000.0]); t.queue_free(); await get_tree().process_frame
	if not Sfx.stats.missing.is_empty(): print("  FAIL  sounds that do not exist: ", Sfx.stats.missing); bad += 1
	get_tree().quit(1 if bad else 0)
