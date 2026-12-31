class_name Grenade
extends RigidBody3D
## A thrown grenade: bounces, then does its thing when the fuse runs out.

var id := ""; var def := {}; var by: Soldier; var fuse := 4.0; var bounced := 0.0; var popped := false

func setup(item: String, owner_: Soldier) -> void:
	id = item; def = DB.ITEMS[item]; by = owner_; fuse = def.fuse; mass = def.mass; collision_layer = C.L_DEBRIS; collision_mask = C.MASK_MOVE; continuous_cd = true; contact_monitor = true; max_contacts_reported = 2; angular_damp = 1.4; linear_damp = 0.05
	var pm := PhysicsMaterial.new(); pm.bounce = 0.32; pm.friction = 0.9; physics_material_override = pm
	var cs := CollisionShape3D.new(); var sp := SphereShape3D.new(); sp.radius = 0.045; cs.shape = sp; add_child(cs); add_child(DB.model(DB.item_model(item), "west")); body_entered.connect(_bounce)

func _ready() -> void:
	add_to_group("grenades")
	if Game.world and def.throw == "frag": Game.world.warn_grenade(self)

func _bounce(_b: Node) -> void:
	if linear_velocity.length() > 1.2 and Game.time - bounced > 0.12: bounced = Game.time; Sfx.at("grenade_bounce", global_position, -10.0)

func _physics_process(dt: float) -> void:
	fuse -= dt
	if fuse > 0.0 or popped: return
	popped = true
	match def.throw:
		"frag": Ballistics.explode(global_position + Vector3(0, 0.08, 0), "frag", by); queue_free()
		"flash": Ballistics.explode(global_position + Vector3(0, 0.1, 0), "flash", by); queue_free()
		"smoke":
			if Game.world: Game.world.add_smoke(global_position, 7.0, 45.0)
			Sfx.loop("smoke_loop", self, -6.0, 60.0); get_tree().create_timer(40.0).timeout.connect(queue_free)
