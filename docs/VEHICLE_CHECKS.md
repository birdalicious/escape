# Every vehicle, one by one

Written by `tests/test_vehicles.gd` (run it again with `tools/vehicles.sh`). Each vehicle is spawned on its own. A scripted
player walks up, looks at it, taps Ctrl, sits in every seat, turns and fires every gun, drives or flies it with the real
keys, repairs, refuels and rearms it and blows it up. Then soldiers of the same army have to use it by themselves.

## Wheeled

| Vehicle | Stands | Ctrl to get in | All seats | Guns | Drives / flies | Lights, horn, stores | Repair, fuel, ammo | Destruction | Soldiers use it |
|---|---|---|---|---|---|---|---|---|---|
| BTR-08 Boatface (`apc_wheeled`) | 1 ok | 2 ok | 1 ok | 4 ok | 7 ok | 5 ok | 3 ok | 3 ok | 5 ok |
| Blada 1200 (`car_hatch`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |
| Gaz-Bob Jeep (`jeep`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |
| Gaz-Bob Jeep (HMG) (`jeep_hmg`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Grad-ish MLRS (`truck_mlrs`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 2 ok |
| Humblee (`mrap`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |
| Humblee (.50) (`mrap_hmg`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 5 ok |
| Humblee (40 mm) (`mrap_gmg`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 5 ok |
| Pickup 4x4 (`car_pickup`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |
| Quad Bike (`quad`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 2 ok |
| Strikker ICV (`apc_wheeled_west`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 5 ok | 3 ok | 3 ok | 5 ok |
| Technical (.50) (`car_pickup_hmg`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Ugral Ammo Truck (`truck_ammo`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 2 ok |
| Ugral Fuel Truck (`truck_fuel`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 2 ok |
| Ugral Repair Truck (`truck_repair`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 2 ok |
| Ugral Truck (`truck_transport`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |
| Ugral Truck (open) (`truck_open`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 4 ok | 2 ok | 3 ok | 4 ok |

## Tracked

| Vehicle | Stands | Ctrl to get in | All seats | Guns | Drives / flies | Lights, horn, stores | Repair, fuel, ammo | Destruction | Soldiers use it |
|---|---|---|---|---|---|---|---|---|---|
| BMP-Too (`ifv_east`) | 1 ok | 2 ok | 1 ok | 5 ok | 7 ok | 5 ok | 3 ok | 3 ok | 5 ok |
| M1 Slabrams (`tank_west`) | 1 ok | 2 ok | 1 ok | 6 ok | 7 ok | 5 ok | 3 ok | 3 ok | 3 ok |
| M2 Badley (`ifv_west`) | 1 ok | 2 ok | 1 ok | 5 ok | 7 ok | 5 ok | 3 ok | 3 ok | 5 ok |
| Paladin't 155 (`spg`) | 1 ok | 2 ok | 1 ok | 5 ok | 7 ok | 4 ok | 3 ok | 3 ok | 2 ok |
| T-27 Tubby (`tank_east`) | 1 ok | 2 ok | 1 ok | 6 ok | 7 ok | 5 ok | 3 ok | 3 ok | 3 ok |
| ZSU Spitter (`spaag`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | 3 ok |

## Helicopters

| Vehicle | Stands | Ctrl to get in | All seats | Guns | Drives / flies | Lights, horn, stores | Repair, fuel, ammo | Destruction | Soldiers use it |
|---|---|---|---|---|---|---|---|---|---|
| AH-64 Apatchy (`heli_attack_west`) | 1 ok | 2 ok | 1 ok | 5 ok | 9 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Blobhawk (`heli_transport_west`) | 1 ok | 2 ok | 1 ok | 5 ok | 9 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Littler Bird (`heli_light`) | 1 ok | 2 ok | 1 ok | – | 9 ok | 4 ok | 2 ok | 3 ok | 2 ok |
| Littler Bird (armed) (`heli_light_armed`) | 1 ok | 2 ok | 1 ok | 3 ok | 9 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Mi-24 Hinder (`heli_attack_east`) | 1 ok | 2 ok | 1 ok | 5 ok | 9 ok | 4 ok | 3 ok | 3 ok | 3 ok |
| Mi-8 Hippo (`heli_transport_east`) | 1 ok | 2 ok | 1 ok | 4 ok | 9 ok | 4 ok | 3 ok | 3 ok | 3 ok |

## Planes

| Vehicle | Stands | Ctrl to get in | All seats | Guns | Drives / flies | Lights, horn, stores | Repair, fuel, ammo | Destruction | Soldiers use it |
|---|---|---|---|---|---|---|---|---|---|
| A-10 Warthogger (`jet_cas_west`) | 1 ok | 2 ok | 1 ok | 4 ok | 7 ok | 4 ok | 3 ok | 3 ok | – |
| Cessnah (`plane_light`) | 1 ok | 2 ok | 1 ok | – | 7 ok | 3 ok | 2 ok | 3 ok | – |
| MiGsy-29 (`jet_fighter`) | 1 ok | 2 ok | 1 ok | 3 ok | 7 ok | 4 ok | 3 ok | 3 ok | – |
| Su-25 Frogfeet (`jet_cas_east`) | 1 ok | 2 ok | 1 ok | 4 ok | 7 ok | 4 ok | 3 ok | 3 ok | – |

## Static weapons

| Vehicle | Stands | Ctrl to get in | All seats | Guns | Drives / flies | Lights, horn, stores | Repair, fuel, ammo | Destruction | Soldiers use it |
|---|---|---|---|---|---|---|---|---|---|
| .50 HMG tripod (`static_hmg`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 2 ok |
| 12.7 mm HMG (`static_hmg_east`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 2 ok |
| 122 mm howitzer (`static_howitzer`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 3 ok |
| 40 mm GMG tripod (`static_gmg`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 2 ok |
| 82 mm mortar (`static_mortar`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 3 ok |
| ATGM post (`static_at`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 2 ok |
| Searchlight (`static_searchlight`) | 1 ok | 2 ok | 1 ok | 1 ok | – | – | 1 ok | 3 ok | 5 ok |
| ZU-23 twin AA (`static_aa`) | 1 ok | 2 ok | 1 ok | 3 ok | – | – | 2 ok | 3 ok | 2 ok |

995 of 995 checks passed on 41 vehicles.

## Measured

| Vehicle | Check | Result |
|---|---|---|
| .50 HMG tripod | and fires it at the enemy | 109 rounds |
| 12.7 mm HMG | and fires it at the enemy | 119 rounds |
| 122 mm howitzer | and fires it at the enemy | 5 rounds |
| 40 mm GMG tripod | and fires it at the enemy | 48 rounds |
| 82 mm mortar | and fires it at the enemy | 6 rounds |
| A-10 Warthogger | gathers speed on the runway | 64 m/s after 8 s and 309 m |
| A-10 Warthogger | S lifts the nose | airborne after 423 m |
| AH-64 Apatchy | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| AH-64 Apatchy | fights four men at 620 m | 48 rounds, 1 of 4 left, own hull 1.00, 12 s |
| AH-64 Apatchy | Shift lifts off | 51 m after 6 s |
| AH-64 Apatchy | W flies forward | 150 km/h, 44 m up |
| AH-64 Apatchy | Z lands it | after 5 s, hull 1.00 |
| ATGM post | and fires it at the enemy | 1 rounds |
| BMP-Too | drives to an ordered place | 230 m in 24 s, hull 1.00, 24 m short |
| BMP-Too | takes passengers aboard | 6 of 6 in 6 s |
| BMP-Too | fights four men at 330 m | 30 rounds, 1 of 4 left, own hull 1.00, 13 s |
| BMP-Too | W drives forward | 55 m in 7 s, 42 km/h |
| BMP-Too | D steers right | -83 deg |
| BMP-Too | Space stops it | after 1.6 s |
| BTR-08 Boatface | drives to an ordered place | 230 m in 24 s, hull 1.00, 24 m short |
| BTR-08 Boatface | takes passengers aboard | 6 of 6 in 5 s |
| BTR-08 Boatface | fights four men at 330 m | 439 rounds, 1 of 4 left, own hull 1.00, 82 s |
| BTR-08 Boatface | W drives forward | 51 m in 7 s, 40 km/h |
| BTR-08 Boatface | D steers right | -68 deg |
| BTR-08 Boatface | Space stops it | after 3.3 s |
| Blada 1200 | drives to an ordered place | 230 m in 17 s, hull 1.00, 24 m short |
| Blada 1200 | takes passengers aboard | 3 of 3 in 4 s |
| Blada 1200 | W drives forward | 102 m in 7 s, 82 km/h |
| Blada 1200 | D steers right | -37 deg |
| Blada 1200 | Space stops it | after 6.0 s |
| Blobhawk | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| Blobhawk | fights four men at 620 m | 623 rounds, 1 of 4 left, own hull 0.99, 108 s |
| Blobhawk | Shift lifts off | 46 m after 6 s |
| Blobhawk | W flies forward | 140 km/h, 44 m up |
| Blobhawk | Z lands it | after 5 s, hull 1.00 |
| Cessnah | gathers speed on the runway | 26 m/s after 5 s and 97 m |
| Cessnah | S lifts the nose | airborne after 151 m |
| Gaz-Bob Jeep | drives to an ordered place | 230 m in 17 s, hull 1.00, 24 m short |
| Gaz-Bob Jeep | takes passengers aboard | 3 of 3 in 4 s |
| Gaz-Bob Jeep | W drives forward | 88 m in 7 s, 70 km/h |
| Gaz-Bob Jeep | D steers right | -44 deg |
| Gaz-Bob Jeep | Space stops it | after 5.8 s |
| Gaz-Bob Jeep (HMG) | drives to an ordered place | 230 m in 18 s, hull 1.00, 24 m short |
| Gaz-Bob Jeep (HMG) | fights four men at 330 m | 100 rounds, 1 of 4 left, own hull 1.00, 23 s |
| Gaz-Bob Jeep (HMG) | W drives forward | 84 m in 7 s, 66 km/h |
| Gaz-Bob Jeep (HMG) | D steers right | -46 deg |
| Gaz-Bob Jeep (HMG) | Space stops it | after 5.9 s |
| Grad-ish MLRS | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Grad-ish MLRS | W drives forward | 60 m in 7 s, 46 km/h |
| Grad-ish MLRS | D steers right | -62 deg |
| Grad-ish MLRS | Space stops it | after 3.9 s |
| Humblee | drives to an ordered place | 230 m in 19 s, hull 1.00, 24 m short |
| Humblee | takes passengers aboard | 3 of 3 in 4 s |
| Humblee | W drives forward | 69 m in 7 s, 54 km/h |
| Humblee | D steers right | -57 deg |
| Humblee | Space stops it | after 5.1 s |
| Humblee (.50) | drives to an ordered place | 230 m in 19 s, hull 1.00, 24 m short |
| Humblee (.50) | takes passengers aboard | 3 of 3 in 3 s |
| Humblee (.50) | fights four men at 330 m | 189 rounds, 1 of 4 left, own hull 1.00, 40 s |
| Humblee (.50) | W drives forward | 69 m in 7 s, 54 km/h |
| Humblee (.50) | D steers right | -57 deg |
| Humblee (.50) | Space stops it | after 5.2 s |
| Humblee (40 mm) | drives to an ordered place | 230 m in 19 s, hull 1.00, 24 m short |
| Humblee (40 mm) | takes passengers aboard | 3 of 3 in 3 s |
| Humblee (40 mm) | fights four men at 330 m | 57 rounds, 1 of 4 left, own hull 1.00, 31 s |
| Humblee (40 mm) | W drives forward | 69 m in 7 s, 54 km/h |
| Humblee (40 mm) | D steers right | -57 deg |
| Humblee (40 mm) | Space stops it | after 5.2 s |
| Littler Bird | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| Littler Bird | Shift lifts off | 58 m after 6 s |
| Littler Bird | W flies forward | 143 km/h, 59 m up |
| Littler Bird | Z lands it | after 7 s, hull 1.00 |
| Littler Bird (armed) | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| Littler Bird (armed) | fights four men at 620 m | 446 rounds, 1 of 4 left, own hull 1.00, 25 s |
| Littler Bird (armed) | Shift lifts off | 58 m after 6 s |
| Littler Bird (armed) | W flies forward | 142 km/h, 59 m up |
| Littler Bird (armed) | Z lands it | after 7 s, hull 1.00 |
| M1 Slabrams | drives to an ordered place | 230 m in 23 s, hull 1.00, 24 m short |
| M1 Slabrams | fights an infantry fighting vehicle at 600 m | 1 rounds, wrecked, own hull 1.00, 5 s |
| M1 Slabrams | W drives forward | 60 m in 7 s, 45 km/h |
| M1 Slabrams | D steers right | -63 deg |
| M1 Slabrams | Space stops it | after 1.7 s |
| M2 Badley | drives to an ordered place | 230 m in 24 s, hull 1.00, 24 m short |
| M2 Badley | takes passengers aboard | 6 of 6 in 5 s |
| M2 Badley | fights four men at 330 m | 50 rounds, 1 of 4 left, own hull 1.00, 24 s |
| M2 Badley | W drives forward | 56 m in 7 s, 43 km/h |
| M2 Badley | D steers right | -76 deg |
| M2 Badley | Space stops it | after 1.6 s |
| Mi-24 Hinder | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| Mi-24 Hinder | fights four men at 620 m | 100 rounds, 1 of 4 left, own hull 1.00, 18 s |
| Mi-24 Hinder | Shift lifts off | 41 m after 6 s |
| Mi-24 Hinder | W flies forward | 130 km/h, 43 m up |
| Mi-24 Hinder | Z lands it | after 5 s, hull 1.00 |
| Mi-8 Hippo | flies somewhere and lands there | 630 m in 43 s, hull 1.00 |
| Mi-8 Hippo | fights four men at 620 m | 146 rounds, 1 of 4 left, own hull 1.00, 25 s |
| Mi-8 Hippo | Shift lifts off | 39 m after 6 s |
| Mi-8 Hippo | W flies forward | 121 km/h, 43 m up |
| Mi-8 Hippo | Z lands it | after 5 s, hull 1.00 |
| MiGsy-29 | gathers speed on the runway | 73 m/s after 3 s and 160 m |
| MiGsy-29 | S lifts the nose | airborne after 277 m |
| Paladin't 155 | drives to an ordered place | 230 m in 26 s, hull 1.00, 24 m short |
| Paladin't 155 | W drives forward | 48 m in 7 s, 37 km/h |
| Paladin't 155 | D steers right | -68 deg |
| Paladin't 155 | Space stops it | after 1.4 s |
| Pickup 4x4 | drives to an ordered place | 230 m in 17 s, hull 1.00, 24 m short |
| Pickup 4x4 | takes passengers aboard | 5 of 5 in 5 s |
| Pickup 4x4 | W drives forward | 98 m in 7 s, 78 km/h |
| Pickup 4x4 | D steers right | -40 deg |
| Pickup 4x4 | Space stops it | after 5.7 s |
| Quad Bike | drives to an ordered place | 230 m in 17 s, hull 1.00, 24 m short |
| Quad Bike | W drives forward | 105 m in 7 s, 78 km/h |
| Quad Bike | D steers right | -41 deg |
| Quad Bike | Space stops it | after 4.5 s |
| Strikker ICV | drives to an ordered place | 230 m in 23 s, hull 1.00, 24 m short |
| Strikker ICV | takes passengers aboard | 6 of 6 in 5 s |
| Strikker ICV | fights four men at 330 m | 42 rounds, 1 of 4 left, own hull 1.00, 15 s |
| Strikker ICV | W drives forward | 54 m in 7 s, 42 km/h |
| Strikker ICV | D steers right | -61 deg |
| Strikker ICV | Space stops it | after 3.6 s |
| Su-25 Frogfeet | gathers speed on the runway | 68 m/s after 7 s and 301 m |
| Su-25 Frogfeet | S lifts the nose | airborne after 425 m |
| T-27 Tubby | drives to an ordered place | 230 m in 25 s, hull 1.00, 24 m short |
| T-27 Tubby | fights an infantry fighting vehicle at 600 m | 1 rounds, wrecked, own hull 1.00, 15 s (second attempt; the first: 1 rounds, hull 1.00, own hull 0.00, 35 s) |
| T-27 Tubby | W drives forward | 53 m in 7 s, 40 km/h |
| T-27 Tubby | D steers right | -63 deg |
| T-27 Tubby | Space stops it | after 1.6 s |
| Technical (.50) | drives to an ordered place | 230 m in 17 s, hull 1.00, 24 m short |
| Technical (.50) | fights four men at 330 m | 215 rounds, 1 of 4 left, own hull 0.97, 45 s |
| Technical (.50) | W drives forward | 92 m in 7 s, 73 km/h |
| Technical (.50) | D steers right | -43 deg |
| Technical (.50) | Space stops it | after 5.5 s |
| Ugral Ammo Truck | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Ugral Ammo Truck | W drives forward | 60 m in 7 s, 46 km/h |
| Ugral Ammo Truck | D steers right | -62 deg |
| Ugral Ammo Truck | Space stops it | after 3.9 s |
| Ugral Fuel Truck | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Ugral Fuel Truck | W drives forward | 60 m in 7 s, 46 km/h |
| Ugral Fuel Truck | D steers right | -62 deg |
| Ugral Fuel Truck | Space stops it | after 3.9 s |
| Ugral Repair Truck | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Ugral Repair Truck | W drives forward | 60 m in 7 s, 46 km/h |
| Ugral Repair Truck | D steers right | -61 deg |
| Ugral Repair Truck | Space stops it | after 4.0 s |
| Ugral Truck | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Ugral Truck | takes passengers aboard | 6 of 6 in 6 s |
| Ugral Truck | W drives forward | 60 m in 7 s, 46 km/h |
| Ugral Truck | D steers right | -61 deg |
| Ugral Truck | Space stops it | after 4.0 s |
| Ugral Truck (open) | drives to an ordered place | 230 m in 22 s, hull 1.00, 24 m short |
| Ugral Truck (open) | takes passengers aboard | 6 of 6 in 6 s |
| Ugral Truck (open) | W drives forward | 60 m in 7 s, 46 km/h |
| Ugral Truck (open) | D steers right | -62 deg |
| Ugral Truck (open) | Space stops it | after 3.9 s |
| ZSU Spitter | drives to an ordered place | 230 m in 29 s, hull 1.00, 24 m short |
| ZSU Spitter | fights an attack helicopter | 107 rounds, hull 0.40, own hull 0.85, 22 s |
| ZSU Spitter | W drives forward | 45 m in 7 s, 34 km/h |
| ZSU Spitter | D steers right | -72 deg |
| ZSU Spitter | Space stops it | after 1.3 s |
| ZU-23 twin AA | and fires it at the enemy | 102 rounds |
