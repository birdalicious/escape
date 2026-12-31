#!/usr/bin/env python3
"""tools/vehicle_report.py FOLDER OUT.md : turns the JSON files of tests/test_vehicles.gd into a table."""
import json, sys, os, glob
folder, out = sys.argv[1], sys.argv[2]
V = {}
for f in sorted(glob.glob(os.path.join(folder, '*.json'))):
    d = json.load(open(f)); v = V.setdefault(d['id'], {'name': d['name'], 'kind': d['kind'], 'rows': []}); v['rows'] += d['rows']
KINDS = [('wheeled', 'Wheeled'), ('tracked', 'Tracked'), ('heli', 'Helicopters'), ('plane', 'Planes'), ('static', 'Static weapons')]
COLS = [('body', 'Stands'), ('wheel', 'Ctrl to get in'), ('seats', 'All seats'), ('guns', 'Guns'), ('move', 'Drives / flies'), ('extras', 'Lights, horn, stores'), ('service', 'Repair, fuel, ammo'), ('damage', 'Destruction'), ('crew', 'Soldiers use it')]
n = ok = 0; o = ['# Every vehicle, one by one', '', 'Written by `tests/test_vehicles.gd` (run it again with `tools/vehicles.sh`). Each vehicle is spawned on its own. A scripted',
     'player walks up, looks at it, taps Ctrl, sits in every seat, turns and fires every gun, drives or flies it with the real',
     'keys, repairs, refuels and rearms it and blows it up. Then soldiers of the same army have to use it by themselves.', '']
for k, title in KINDS:
    vs = {i: v for i, v in V.items() if v['kind'] == k}
    if not vs: continue
    o += [f'## {title}', '', '| Vehicle | ' + ' | '.join(c[1] for c in COLS) + ' |', '|---|' + '---|' * len(COLS)]
    for i, v in sorted(vs.items(), key=lambda q: q[1]['name']):
        cells = []
        for c, _ in COLS:
            r = [q for q in v['rows'] if (q[0] if q[0] not in ('drive', 'fly') else 'move') == c]; g = sum(1 for q in r if q[2]); n += len(r); ok += g
            cells.append('–' if not r else (f'{g} ok' if g == len(r) else f'**{g} of {len(r)}**'))
        o.append(f"| {v['name']} (`{i}`) | " + ' | '.join(cells) + ' |')
    o.append('')
bad = [(v['name'], q) for v in V.values() for q in v['rows'] if not q[2]]
o += [f'{ok} of {n} checks passed on {len(V)} vehicles.', '']
if bad: o += ['## Not passed', ''] + [f'- {a}: {q[1]} ({q[3]})' for a, q in bad] + ['']
o += ['## Measured', '', '| Vehicle | Check | Result |', '|---|---|---|']
want = ('W drives forward', 'D steers right', 'Space stops it', 'Shift lifts off', 'W flies forward', 'Z lands it', 'gathers speed on the runway', 'S lifts the nose', 'drives to an ordered place', 'flies somewhere and lands there', 'takes passengers aboard')
for i, v in sorted(V.items(), key=lambda q: q[1]['name']):
    for q in v['rows']:
        if q[3] and (q[1] in want or q[1].startswith('fights') or q[1].startswith('and fires')): o.append(f"| {v['name']} | {q[1]} | {q[3]} |")
open(out, 'w').write('\n'.join(o) + '\n'); print(f'{ok} of {n} checks passed on {len(V)} vehicles,', len(bad), 'open')
