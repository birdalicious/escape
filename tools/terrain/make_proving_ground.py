#!/usr/bin/env python3
"""Small synthetic test map (2 x 2 km): flat centre, runway, road loop, slope ramps, hill, lake, sea, forest, every crop."""
import json, math, os, sys
import numpy as np
from PIL import Image
OUT = os.path.join(os.path.dirname(__file__), '../../assets/terrain/proving_ground'); os.makedirs(OUT, exist_ok=True)
SIZE = 2048.0; HR = 512; GR = 1024; RR = 2048; rng = np.random.default_rng(7)

def grid(n):
    a = -SIZE / 2 + (np.arange(n) + 0.5) * SIZE / n; return np.meshgrid(a, a)

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def noise(x, z, s, seed):
    r = np.random.default_rng(seed).random((66, 66)); u = x / s; v = z / s; i = np.floor(u).astype(int); j = np.floor(v).astype(int); f = u - i; g = v - j; f = f * f * (3 - 2 * f); g = g * g * (3 - 2 * g); i %= 65; j %= 65
    return (r[j, i] * (1 - f) + r[j, i + 1] * f) * (1 - g) + (r[j + 1, i] * (1 - f) + r[j + 1, i + 1] * f) * g

def height(x, z):
    n = noise(x + 5000, z + 5000, 180, 1) * 14 + noise(x + 5000, z + 5000, 60, 2) * 4
    flat = smooth(0, 1, np.clip(np.maximum((np.abs(x) - 560) / 160, (np.abs(z) - 480) / 160), 0, 1)); h = 14 + (n - 6) * flat
    h += 95 * np.exp(-(((x + 700) / 190) ** 2 + ((z + 760) / 170) ** 2)); h += 60 * np.exp(-(((x - 760) / 160) ** 2 + ((z + 700) / 200) ** 2))
    # slope ramps 10..40 degrees, each 30 m wide, 12 m high with a flat top, along z = 330
    for k, deg in enumerate((10, 15, 20, 25, 30, 35, 40)):
        cx = -480 + k * 60; run = 12 / math.tan(math.radians(deg)); s = np.clip((z - 330) / run, 0, 1); inside = (np.abs(x - cx) < 15) & (z > 320) & (z < 330 + run + 40); h = np.where(inside, 14 + 12 * s, h)
    lake = np.hypot(x - 330, z - 330); h = np.where(lake < 95, np.minimum(h, 14 - 6 * smooth(95, 55, lake)), h)
    sea = smooth(700, 960, z); return h * (1 - sea) + (-18) * sea

def roads():
    def ring(cx, cz, rx, rz, n=64): return [[cx + rx * math.copysign(abs(math.cos(a)) ** 0.5, math.cos(a)), cz + rz * math.copysign(abs(math.sin(a)) ** 0.5, math.sin(a))] for a in np.linspace(0, 2 * math.pi, n + 1)]
    r = ring(0, 0, 520, 440); q = len(r) // 4; nodes = [r[0], r[q], r[2 * q], r[3 * q], [0, 0]]
    edges = [dict(a=i, b=(i + 1) % 4, type='main', width=7.5, pts=r[i * q:(i + 1) * q + 1]) for i in range(4)]
    for i, t in ((0, 'side'), (1, 'side'), (2, 'track'), (3, 'track')):
        a = nodes[i]; edges.append(dict(a=i, b=4, type=t, width=6.0 if t == 'side' else 3.2, pts=[[a[0] * (1 - f), a[1] * (1 - f)] for f in np.linspace(0, 1, 24)]))
    nodes = [e for e in nodes]
    for e in edges[:4]: nodes[e['a']] = e['pts'][0]; 
    edges[3]['pts'][-1] = nodes[0]
    return nodes, edges

def seg_dist(px, pz, pts):
    d = np.full(px.shape, 1e9, np.float32)
    for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
        dx, dz = bx - ax, bz - az; l = dx * dx + dz * dz + 1e-9; x0, x1 = min(ax, bx) - 24, max(ax, bx) + 24; z0, z1 = min(az, bz) - 24, max(az, bz) + 24; n = px.shape[0]
        i0, i1 = [int(np.clip((v + SIZE / 2) / SIZE * n, 0, n)) for v in (x0, x1)]; j0, j1 = [int(np.clip((v + SIZE / 2) / SIZE * n, 0, n)) for v in (z0, z1)]
        X = px[j0:j1, i0:i1]; Z = pz[j0:j1, i0:i1]; t = np.clip(((X - ax) * dx + (Z - az) * dz) / l, 0, 1); d[j0:j1, i0:i1] = np.minimum(d[j0:j1, i0:i1], np.hypot(X - ax - t * dx, Z - az - t * dz))
    return d

def rect_dist(x, z, cx, cz, w, h): return np.hypot(np.maximum(np.abs(x - cx) - w / 2, 0), np.maximum(np.abs(z - cz) - h / 2, 0)) + np.minimum(np.maximum(np.abs(x - cx) - w / 2, np.abs(z - cz) - h / 2), 0)
enc = lambda d: np.clip(128 - d * 8, 0, 255).astype(np.uint8)

X, Z = grid(HR); H = height(X, Z); lo, hi = float(H.min()) - 1, float(H.max()) + 1
((H - lo) / (hi - lo) * 65535).round().astype('<u2').tofile(f'{OUT}/height.bin')
nodes, edges = roads(); x, z = grid(RR); paved = np.full(x.shape, 99.0, np.float32); dirt = paved.copy()
for e in edges:
    d = seg_dist(x, z, e['pts']) - e['width'] / 2
    if e['type'] == 'track': dirt = np.minimum(dirt, d)
    else: paved = np.minimum(paved, d)
paved = np.minimum(paved, rect_dist(x, z, 0, -250, 1000, 40)); paved = np.minimum(paved, rect_dist(x, z, 0, -190, 420, 60))
yard = smooth(6, -2, rect_dist(x, z, 0, 90, 330, 90)); FID = np.zeros((RR, RR), np.uint8); fields = []
for k in range(6):
    cx = 250 + (k % 3) * 100 - 60; cz = 40 + (k // 3) * 90; ids = [i for i in range(1, 60) if (i * 7 + 3) % 6 == k]; fields.append((cx, cz, ids[0])); FID[(np.abs(x - cx) < 45) & (np.abs(z - cz) < 40)] = ids[0]
np.dstack([enc(paved), enc(dirt), (yard * 255).astype(np.uint8), FID]).tofile(f'{OUT}/roads.bin')
gx, gz = grid(GR); gh = height(gx, gz); fo = smooth(0.42, 0.55, noise(gx + 5000, gz + 5000, 120, 5)) * smooth(620, 720, np.maximum(np.abs(gx), np.abs(gz) * 1.25)) * smooth(3, 6, gh); fo = np.maximum(fo, smooth(1, 0.8, np.hypot(gx + 420, gz + 60) / 130) * smooth(12, 16, seg_dist(gx, gz, edges[6]['pts'])))
e_ = 4.0; sl = np.hypot(height(gx + e_, gz) - height(gx - e_, gz), height(gx, gz + e_) - height(gx, gz - e_)) / (2 * e_); rock = smooth(0.75, 1.0, sl); fd = np.zeros_like(gx)
for cx, cz, _ in fields: fd = np.maximum(fd, ((np.abs(gx - cx) < 45) & (np.abs(gz - cz) < 40)).astype(float))
sand = np.maximum(smooth(3.0, 1.0, gh), smooth(1.05, 0.98, np.hypot(gx - 330, gz - 330) / 98)); fo = fo * (1 - sand) * (1 - fd)
np.dstack([(v * 255).astype(np.uint8) for v in (fo, rock, fd, sand)]).tofile(f'{OUT}/ground.bin')
SP = ['tree_spruce_a', 'tree_spruce_b', 'tree_pine', 'tree_oak', 'tree_beech', 'tree_birch', 'tree_poplar', 'tree_apple', 'tree_dead', 'bush_a', 'bush_b', 'bush_c']
n = 60000; px = rng.uniform(-1010, 1010, n); pz = rng.uniform(-1010, 1010, n); f = fo[((pz + 1024) / SIZE * GR).astype(int), ((px + 1024) / SIZE * GR).astype(int)]; ok = rng.random(n) < f * 0.55
px, pz = px[ok], pz[ok]; rd = np.minimum(paved, dirt)[((pz + 1024) / SIZE * RR).astype(int), ((px + 1024) / SIZE * RR).astype(int)]; ok = rd > 4; px, pz = px[ok], pz[ok]
sp = np.where(rng.random(len(px)) < 0.25, rng.integers(9, 12, len(px)), rng.integers(0, 9, len(px)))
lx = np.arange(-540, 541, 24.0); px = np.concatenate([px, lx, np.linspace(-300, 300, 12)]); pz = np.concatenate([pz, np.full(len(lx), -470.0), np.full(12, 200.0)]); sp = np.concatenate([sp, np.full(len(lx), 6), np.arange(12)])
cx = ((px + 1024) // 128).astype(int); cz = ((pz + 1024) // 128).astype(int); idx = []; buf = []; cnt = 0
for key in sorted(set(zip(cx.tolist(), cz.tolist(), sp.tolist()))):
    m = (cx == key[0]) & (cz == key[1]) & (sp == key[2]); a = px[m]; b = pz[m]; k = len(a); yaw = rng.integers(0, 32, k) * 2 * np.pi / 32; s = 0.75 + rng.integers(0, 12, k) * 0.05; o = np.zeros((k, 12), np.float32); c, q = np.cos(yaw) * s, np.sin(yaw) * s
    o[:, 0] = c; o[:, 2] = q; o[:, 3] = a - (-1024 + (key[0] + .5) * 128); o[:, 5] = s; o[:, 7] = height(a, b); o[:, 8] = -q; o[:, 10] = c; o[:, 11] = b - (-1024 + (key[1] + .5) * 128)
    idx.append([key[0], key[1], key[2], cnt, k]); buf.append(o); cnt += k
np.array(idx, '<i4').tofile(f'{OUT}/trees_index.bin'); np.concatenate(buf).astype('<f4').tofile(f'{OUT}/trees.bin')
types = []; items = []
def put(t, X_, Z_, yaw=0.0):
    if t not in types: types.append(t)
    items.append([types.index(t), round(X_, 2), round(float(height(np.array(X_), np.array(Z_))), 3), round(Z_, 2), yaw])
civ = ['house_a', 'house_b', 'house_c', 'house_d', 'cottage', 'barn', 'shed', 'garage', 'shop', 'office', 'church', 'warehouse']; mil = ['barracks', 'hq_building', 'comm_building', 'control_tower', 'hangar', 'guard_tower', 'bunker_small', 'bunker_large', 'prison_block', 'prison_tower', 'tent_large', 'radar']
for i, t in enumerate(civ): put(t, -330 + (i % 6) * 34, 150 + (i // 6) * 36, 0)
for i, t in enumerate(mil): put(t, -110 + (i % 6) * 38, 150 + (i // 6) * 40, 0)
for i, t in enumerate(['sandbag_wall', 'sandbag_ring', 'sandbag_nest', 'hbarrier_3', 'wall_concrete', 'wall_brick', 'wall_stone', 'fence_chainlink', 'fence_wood', 'jersey', 'hedgehog', 'razorwire', 'crate_supply', 'container', 'wreck_car', 'hay_bale']): put(t, -150 + i * 12, 30, 0)
json.dump({'types': types, 'items': items}, open(f'{OUT}/objects.json', 'w')); json.dump({'nodes': nodes, 'edges': edges}, open(f'{OUT}/roads.json', 'w')); json.dump([{'id': 'town_0', 'kind': 'town', 'name': 'Provingham', 'x': -240, 'y': 14, 'z': 170, 'yaw': 0, 'radius': 120, 'size': 'hamlet', 'slots': {}}, {'id': 'airfield_0', 'kind': 'airfield', 'name': 'Provingham Strip', 'x': 0, 'y': 14, 'z': -250, 'yaw': 0, 'radius': 520, 'size': 'large', 'slots': {'runway': [[-480, 14, -250], [480, 14, -250]]}}], open(f'{OUT}/locations.json', 'w'))
json.dump({'name': 'proving_ground', 'title': 'Proving Ground', 'size': SIZE, 'height_res': HR, 'height_min': lo, 'height_max': hi, 'ground_res': GR, 'roads_res': RR, 'tree_cell': 128.0, 'species': SP, 'spawn': [0, 60], 'lakes': [{'x': 330, 'z': 330, 'y': 12.6, 'r': 96}]}, open(f'{OUT}/meta.json', 'w'))
g = np.dstack([np.clip(120 + (gh - 14) * 1.2, 0, 255)] * 3); g[fo > .4] = [90, 140, 80]; g[gh < 0] = [90, 140, 190]; g[np.minimum(paved, dirt)[::2, ::2] < 0] = [230, 180, 90]; Image.fromarray(g.astype(np.uint8)).save(f'{OUT}/map.png')
print('proving ground:', cnt, 'trees,', len(items), 'objects, height', round(lo, 1), round(hi, 1))
