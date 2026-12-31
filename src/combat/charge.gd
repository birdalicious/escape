class_name Charge
extends StaticBody3D
## Placed explosives: satchels (remote), anti-tank mines, anti-personnel mines and claymores.

var kind := "satchel"; var by: Soldier; var side := C.Side.WEST; var armed_t := 1.5; var gone := false; var _scan := 0.0
static var all: Array[Charge] = []

static func place(k: String, who: Soldier) -> Charge:
	return lay(k, Game.world.drop(who.global_position + Basis(Vector3.UP, who.look_yaw) * Vector3.FORWARD * 0.8), who.look_yaw, who.side, who, who.palette)

static func lay(k: String, p: Vector3, yaw: float, for_side: int, who: Soldier = null, pal := "west") -> Charge:
	var c := Charge.new(); c.kind = k; c.by = who; c.side = for_side as C.Side; c.collision_layer = C.L_ITEM; c.collision_mask = 0; var m := DB.model(DB.item_model(k), pal); c.add_child(m); var cs := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(0.30, 0.16, 0.30); cs.shape = b; cs.position.y = 0.08; c.add_child(cs)
	Game.world.add_child(c); var gm := C.find(m, "ground"); c.global_transform = Transform3D(Basis(Vector3.UP, yaw), p - Vector3(0, (C.rel_xform(gm, m).origin.y if gm else 0.0) + (0.03 if k.begins_with("mine") else 0.0), 0))
	all.append(c); Sfx.at("drop_item", p); return c

func _exit_tree() -> void: all.erase(self)

func _physics_process(dt: float) -> void:
	armed_t -= dt; _scan -= dt
	if armed_t > 0.0 or _scan > 0.0 or gone or kind == "satchel": return
	_scan = 0.08; var p := global_position
	match kind:
		"mine_at": for v: Vehicle in Game.world.vehicles_near(p, 7.0): if v.mass > 800.0 and v.kind in ["wheeled", "tracked"] and v.linear_velocity.length() > 0.4 and _under(v, p): blow(v); return
		"mine_ap": for o in Game.world.soldiers_near(p, 0.75): if not o.vehicle and (o != by or armed_t < -4.0) and o.anim_velocity.length() > 0.3: blow(); return
		"claymore":
			for o in Game.world.soldiers_near(p, 9.0):
				if o.vehicle or not C.hostile(side, o.side): continue
				var d := o.global_position - p; if d.normalized().dot(-global_basis.z) > 0.75 and o.anim_velocity.length() > 0.6: blow(); return

func _under(v: Vehicle, p: Vector3) -> bool:
	var l := v.global_transform.affine_inverse() * p; return absf(l.x) < v.half.x + 0.1 and absf(l.z - v.box.get_center().z) < v.half.z and l.y < 1.0

func blow(v: Vehicle = null) -> void:
	if gone: return
	gone = true; all.erase(self); Ballistics.explode(global_position + Vector3(0, 0.12, 0), kind, by if is_instance_valid(by) else null, {"dir": -global_basis.z, "struck": v} if v else {"dir": -global_basis.z}); queue_free()

static func remote(who: Soldier) -> Array[Charge]:
	var o: Array[Charge] = []; for c in all: if c.by == who and c.kind in ["satchel", "claymore"] and c.global_position.distance_to(who.global_position) < 350.0: o.append(c)
	return o

static func detonate(who: Soldier) -> void:
	var t := 0.0
	for c in remote(who): who.get_tree().create_timer(0.05 + t).timeout.connect(c.blow); t += 0.12

func wheel_actions(s: Soldier) -> Array:
	return [{"id": "defuse", "label": "Pick up " + DB.item_name(kind).to_lower(), "icon": "unlock", "cb": func() -> void: s.start_task("Defusing", 4.0 if by != s else 1.4, func() -> void: if not gone: gone = true; s.inv.add(kind); Sfx.at("pickup", global_position); queue_free(), {"still": true})}]
func wheel_name() -> String: return DB.item_name(kind)
