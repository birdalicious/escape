"""Debug pictures of the terrain while designing it (writes PNGs, nothing the game needs)."""
from common import *
from PIL import Image, ImageDraw

def hillshade(h, cell, z=1.6):
    gz, gx = np.gradient(h, cell); gx *= z; gz *= z
    n = 1 / np.sqrt(1 + gx * gx + gz * gz); l = np.array([-.5, -.5, .72]); l /= np.linalg.norm(l)
    return np.clip((-gx * l[0] - gz * l[1] + l[2]) * n, 0, 1)

RAMP = np.array([[0, 110, 150, 90], [40, 135, 165, 100], [120, 165, 180, 115], [220, 185, 175, 120], [330, 165, 145, 105], [450, 150, 135, 120], [560, 225, 225, 225]], float)
def tint(h):
    c = np.stack([np.interp(h, RAMP[:, 0], RAMP[:, k]) for k in (1, 2, 3)], -1)
    s = h <= 0; d = np.clip(-h / 45, 0, 1)[..., None]; w = np.array([120, 175, 200]) * (1 - d) + np.array([45, 85, 130]) * d
    c[s] = w[s]; return c

def relief(h, cell, z=1.6):
    s = hillshade(np.maximum(h, 0), cell, z)[..., None]; c = tint(h) * (.35 + .9 * s); return np.clip(c, 0, 255).astype(np.uint8)

def grid(im, step=1000.0, box=(-HALF, -HALF, HALF, HALF)):
    """Kilometre grid with labels."""
    d = ImageDraw.Draw(im); x0, z0, x1, z1 = box; k = im.width / (x1 - x0)
    v = math.ceil(x0 / step) * step
    while v < x1:
        d.line([((v - x0) * k, 0), ((v - x0) * k, im.height)], fill=(0, 0, 0) if v == 0 else (70, 70, 70), width=1); d.text(((v - x0) * k + 2, 1), f"{v/1000:g}", fill=(0, 0, 0)); v += step
    v = math.ceil(z0 / step) * step
    while v < z1:
        d.line([(0, (v - z0) * k), (im.width, (v - z0) * k)], fill=(0, 0, 0) if v == 0 else (70, 70, 70), width=1); d.text((2, (v - z0) * k + 1), f"{v/1000:g}", fill=(0, 0, 0)); v += step
    return im

if __name__ == "__main__":                       # bpython debugview.py picture.png [folder]      the relief of a baked map under a kilometre grid
    import json, os, sys
    D = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "terrain", "gloopnarus")
    M = json.load(open(os.path.join(D, "meta.json"))); r = M["height_res"]; h = M["height_min"] + np.fromfile(os.path.join(D, "height.bin"), "<u2").reshape(r, r).astype(np.float32) / 65535 * (M["height_max"] - M["height_min"])
    grid(Image.fromarray(relief(h, M["size"] / r)).resize((1536, 1536), Image.LANCZOS)).save(sys.argv[1])
