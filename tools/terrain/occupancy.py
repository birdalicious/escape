"""Global occupancy: every placed box and every road segment in a hashed grid, for fast overlap and distance tests."""
from common import *

CS = 32.0; NC = int(SIZE / CS)

@njit(cache=True)
def _cellof(x, z):
    return min(NC - 1, max(0, int((z + HALF) / CS))), min(NC - 1, max(0, int((x + HALF) / CS)))

@njit(cache=True)
def _add(B, n, head, nxt, cx, cz, hw, hd, yaw, cls):
    B[n, 0] = cx; B[n, 1] = cz; B[n, 2] = hw; B[n, 3] = hd; B[n, 4] = yaw; B[n, 5] = cls; j, i = _cellof(cx, cz); nxt[n] = head[j, i]; head[j, i] = n

@njit(cache=True)
def _hit(B, head, nxt, cx, cz, hw, hd, yaw, margin, mask):
    """Index of a stored box closer than margin (classes selected by bit mask), or -1. Finds boxes up to 23 m from centre to corner (see Occ.add)."""
    j, i = _cellof(cx, cz); r = int((math.hypot(hw, hd) + margin + 23) / CS) + 1
    for b in range(max(0, j - r), min(NC, j + r + 1)):
        for a in range(max(0, i - r), min(NC, i + r + 1)):
            k = head[b, a]
            while k >= 0:
                if (mask >> int(B[k, 5])) & 1 and box_sep(cx, cz, hw, hd, yaw, B[k, 0], B[k, 1], B[k, 2], B[k, 3], B[k, 4]) < margin: return k
                k = nxt[k]
    return -1

@njit(cache=True)
def _roadgap(S, head, nxt, cx, cz, hw, hd, yaw, reach):
    """Distance from a box to the nearest road edge (road half width already subtracted), capped at reach."""
    j, i = _cellof(cx, cz); r = int((math.hypot(hw, hd) + reach + 14) / CS) + 1; best = reach
    for b in range(max(0, j - r), min(NC, j + r + 1)):
        for a in range(max(0, i - r), min(NC, i + r + 1)):
            k = head[b, a]
            while k >= 0:
                d = seg_box(S[k, 0], S[k, 1], S[k, 2], S[k, 3], cx, cz, hw, hd, yaw) - S[k, 4]
                if d < best: best = d
                k = nxt[k]
    return best

# classes (bit numbers)
BUILD, FENCE, PROP, PARK, SITE, POINT, KEEP = range(7)
SOLID = 1 << BUILD | 1 << FENCE | 1 << PROP | 1 << PARK | 1 << SITE

class Occ:
    def __init__(self, cap=90000):
        self.B = np.zeros((cap, 6)); self.n = 0; self.head = np.full((NC, NC), -1, np.int32); self.nxt = np.full(cap, -1, np.int32); self.S = np.zeros((1, 5)); self.sh = np.full((NC, NC), -1, np.int32); self.sn = np.full(1, -1, np.int32)

    def add(self, x, z, w, d, yaw, cls, most=29.0):
        """Store a box. Areas larger than the search radius allows for are cut into tiles."""
        a, b = (math.ceil(w / most), math.ceil(d / most)) if math.hypot(w, d) > 44 else (1, 1)
        for i in range(a):
            for j in range(b): p, q = to_world(x, z, yaw, ((i + .5) / a - .5) * w, ((j + .5) / b - .5) * d) if a * b > 1 else (x, z); _add(self.B, self.n, self.head, self.nxt, p, q, w / a / 2, d / b / 2, yaw, cls); self.n += 1

    def hit(self, x, z, w, d, yaw, margin=.1, mask=SOLID):
        return _hit(self.B, self.head, self.nxt, x, z, w / 2, d / 2, yaw, margin, mask) >= 0

    def roads(self, edges):
        """(Re)load all road segments."""
        s = [np.column_stack([e["pts"][:-1], e["pts"][1:], np.full(len(e["pts"]) - 1, e["width"] / 2)]) for e in edges]; self.S = np.concatenate(s) if s else np.zeros((1, 5)); m = len(self.S); self.sn = np.full(m, -1, np.int32); self.sh[:] = -1
        for k in range(m): j, i = _cellof((self.S[k, 0] + self.S[k, 2]) / 2, (self.S[k, 1] + self.S[k, 3]) / 2); self.sn[k] = self.sh[j, i]; self.sh[j, i] = k

    def road_gap(self, x, z, w=0.0, d=0.0, yaw=0.0, reach=30.0):
        return _roadgap(self.S, self.sh, self.sn, x, z, w / 2, d / 2, yaw, reach)
