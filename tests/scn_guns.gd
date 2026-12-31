extends RefCounted
## Aiming with irons, red dot, scopes.
func run(h: Node) -> void:
	var w: World = h.world; var pc: PlayerController = h.pc; var s: Soldier = h.enter("west", "rifleman", 2.0, 0.0, 0.0); for i in 3: w.spawn_soldier("east", "rifleman", w.ground(Vector3(-3 + i * 3, 0, -60 - i * 45)), PI)
	var list: PackedStringArray = (h.a.get("guns", "carbine_556,optic_rds;ak_545;carbine_556,optic_4x") as String).split(";")
	for i in list.size():
		var p := list[i].split(","); var g := Firearm.new(p[0]); g.load_mag(g.def.mags[0]); for k in range(1, p.size()): g.attach(p[k])
		s.inv.set(g.def.slot, g); s.refresh_weapon(); s.select(g.def.slot, true); await h.secs(0.6); if h.a.has("hip"): await h.snap("g_%s_hip" % list[i].replace(",", "_"))
		s.aiming = true; await h.secs(0.8); await h.snap("g_%s" % list[i].replace(",", "_")); s.aiming = false; await h.secs(0.3)
