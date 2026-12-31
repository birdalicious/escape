extends Node
## Loads every script with the autoloads present so that real compile errors show up.
func _ready() -> void:
	var bad := 0; var n := 0
	for root: String in ["res://src", "res://tests", "res://tools"]:
		var todo := [root]
		while not todo.is_empty():
			var d: String = todo.pop_back(); var da := DirAccess.open(d); if da == null: continue
			for s in da.get_directories(): todo.append(d + "/" + s)
			for f in da.get_files():
				if not f.ends_with(".gd"): continue
				n += 1; var sc := load(d + "/" + f) as GDScript
				if sc == null or not sc.can_instantiate(): bad += 1; print("BAD ", d, "/", f)
	print("parsed %d scripts, %d bad" % [n, bad]); get_tree().quit(1 if bad else 0)
