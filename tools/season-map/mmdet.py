import cv2, numpy as np
def _tpl(drop):
    T = np.zeros((15, 20), np.float32)
    if 't' not in drop: T[:2, :] = 1
    if 'b' not in drop: T[-2:, :] = 1
    if 'l' not in drop: T[:, :2] = 1
    if 'r' not in drop: T[:, -2:] = 1
    return T
TPLS = {d: _tpl(d) for d in ['', 'r', 'l', 't', 'b', 'tr', 'tl', 'br', 'bl']}
def detect(f):
    a = cv2.imread(f).astype(np.float32)
    b, g, r = a[..., 0], a[..., 1], a[..., 2]
    s = np.clip(r - np.maximum(g, b) * 0.6 - b * 0.4, 0, None)
    s[:, :9] = 0; s[:, 151:] = 0; s[:4, :] = 0; s[151:, :] = 0
    s = np.pad(s, 15)
    best = None
    for d, T in TPLS.items():
        res = cv2.matchTemplate(s, T, cv2.TM_CCORR)
        _, mv, _, (mx, my) = cv2.minMaxLoc(res)
        sc = mv / T.sum()
        cx, cy = mx - 15 + 9.5, my - 15 + 7
        # a dropped side must really be outside the minimap
        inside = 9 <= cx <= 151 and 4 <= cy <= 151
        okd = inside and all({'r': cx + 9.5 > 150, 'l': cx - 9.5 < 11, 't': cy - 7 < 5, 'b': cy + 7 > 150}[c] for c in d)
        if okd and (best is None or sc > best[0] + 2):
            best = (sc, cx, cy, d)
    return best

def detect_sub(f):
    """subpixel rectangle centre via edge-line centroids. returns (score, cx, cy, dropped)"""
    d = detect(f)
    if d is None:
        return None
    sc, cx, cy, drop = d
    a = cv2.imread(f).astype(np.float32)
    b, g, r = a[..., 0], a[..., 1], a[..., 2]
    s = np.clip(r - np.maximum(g, b) * 0.6 - b * 0.4, 0, None)
    s[:, :9] = 0; s[:, 151:] = 0; s[:4, :] = 0; s[151:, :] = 0
    x0, y0 = int(round(cx - 9.5)), int(round(cy - 7))
    def edge(prof, lo, hi):
        lo, hi = max(lo, 0), min(hi, len(prof))
        p = prof[lo:hi]
        if p.sum() <= 0: return None
        return lo + (p * np.arange(len(p))).sum() / p.sum()
    # vertical lines: column profile over the rows between top and bottom lines
    ys0, ys1 = max(y0 + 3, 0), min(y0 + 12, s.shape[0])
    cprof = s[ys0:ys1].sum(0)
    xs0, xs1 = max(x0 + 4, 0), min(x0 + 16, s.shape[1])
    rprof = s[:, xs0:xs1].sum(1)
    L = edge(cprof, x0 - 2, x0 + 4) if 'l' not in drop else None
    Rr = edge(cprof, x0 + 16, x0 + 22) if 'r' not in drop else None
    T = edge(rprof, y0 - 2, y0 + 4) if 't' not in drop else None
    B = edge(rprof, y0 + 11, y0 + 17) if 'b' not in drop else None
    return sc, L, Rr, T, B, drop
