class_name Mount
extends RefCounted
## One vehicle weapon: feeds, belts or single loads, reload and firing.

var id := ""; var def := {}
var feed := 0                       # selected ammunition
var belt: Array[int] = []           # rounds ready to fire per feed (belt weapons)
var stock: Array[int] = []          # rounds in reserve per feed
var chamber := -1                   # loaded feed of single-shot guns
var reload_t := 0.0; var next := 0.0; var count := 0; var barrel := 0
var snd_loop: AudioStreamPlayer3D; var charge := -1        # artillery propellant charge
var holding := false; var last_fire := -100.0

func _init(weapon_id: String) -> void:
	id = weapon_id; def = DB.WEAPONS[weapon_id]; refill()

func refill() -> void:
	belt.clear(); stock.clear()
	for f: Array in def.feed:
		if def.get("single", false): belt.append(0); stock.append(f[1])
		else: belt.append(f[1]); stock.append(f[1] * (int(def.get("belts", 1)) - 1))
	if def.get("single", false): chamber = feed; stock[feed] -= 1
	reload_t = 0.0

func ammo_id() -> String:
	if charge >= 0 and def.has("rings"): return def.rings[clampi(charge, 0, def.rings.size() - 1)]
	return def.feed[chamber if chamber >= 0 else feed][0]

func ammo() -> Dictionary:
	return DB.AMMO[ammo_id()]

func velocity() -> float:
	var v: float = ammo().v
	if charge >= 0 and def.has("charges"): v *= float(def.charges[clampi(charge, 0, def.charges.size() - 1)])
	return v

func ready() -> int:
	return (1 if chamber >= 0 else 0) if def.get("single", false) else belt[feed]

func total() -> int:
	var n := 0
	for i in stock.size(): n += stock[i] + belt[i]
	return n + (1 if chamber >= 0 else 0)

func total_feed(f: int) -> int:
	return stock[f] + belt[f] + (1 if chamber == f else 0)

## Fraction of the full load that is left.
func fill() -> float:
	var full := 0
	for f: Array in def.feed: full += int(f[1]) * (int(def.get("belts", 1)) if not def.get("single", false) else 1)
	return float(total()) / maxf(1.0, full)

func feed_name() -> String:
	return def.feed[feed][2]

func next_feed() -> void:
	if def.feed.size() < 2: return
	for i in def.feed.size():
		feed = (feed + 1) % def.feed.size()
		if total_feed(feed) > 0: break
	if def.get("single", false) and chamber >= 0 and chamber != feed and reload_t <= 0.0: stock[chamber] += 1; chamber = -1; reload_t = float(def.reload)

func select_feed(f: int) -> void:
	if f == feed or f >= def.feed.size() or total_feed(f) <= 0: return
	feed = f
	if def.get("single", false) and chamber >= 0 and reload_t <= 0.0: stock[chamber] += 1; chamber = -1; reload_t = float(def.reload)

func can_fire() -> bool:
	return reload_t <= 0.0 and ready() > 0 and Game.time >= next

func tick(dt: float, speed := 1.0) -> void:
	if reload_t > 0.0:
		reload_t -= dt * speed
		if reload_t <= 0.0: reload_t = 0.0; _loaded()
	elif def.get("single", false):
		if chamber < 0:
			if stock[feed] <= 0: for i in stock.size(): if stock[i] > 0: feed = i; break
			if stock[feed] > 0: reload_t = float(def.reload)
	elif belt[feed] <= 0 and stock[feed] > 0: reload_t = float(def.get("reload", 6.0))

func _loaded() -> void:
	if def.get("single", false):
		if stock[feed] > 0: chamber = feed; stock[feed] -= 1
	else: var n := mini(stock[feed], int(def.feed[feed][1])); belt[feed] = n; stock[feed] -= n

func consume() -> void:
	var iv := 60.0 / float(def.rpm); next = maxf(next, Game.time - iv) + iv; count += 1; last_fire = Game.time
	if def.get("single", false): chamber = -1
	else: belt[feed] -= 1

func refund() -> void:
	if def.get("single", false): stock[feed] += 1
	else: belt[feed] += 1
