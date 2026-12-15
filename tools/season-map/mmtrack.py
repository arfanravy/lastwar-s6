"""Track the minimap viewport rectangle over all frames (Viterbi over top-K candidates).
usage: python3 -I mmtrack.py <zone>  → mmtrack<zone>.json  [cx, cy, score] per frame (minimap px)"""
import os, sys, glob, json, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mmdet import TPLS
Z = sys.argv[1]
fs = sorted(glob.glob(f'mm{Z}/*.png'))
K = 6
cands = []
for f in fs:
    a = cv2.imread(f).astype(np.float32)
    b, g, r = a[..., 0], a[..., 1], a[..., 2]
    s = np.clip(r - np.maximum(g, b) * 0.6 - b * 0.4, 0, None)
    s[:, :9] = 0; s[:, 151:] = 0; s[:4, :] = 0; s[151:, :] = 0
    s = np.pad(s, 15)
    best = np.full((s.shape[0] - 14, s.shape[1] - 19), -1.0, np.float32)
    for d, T in TPLS.items():
        res = cv2.matchTemplate(s, T, cv2.TM_CCORR) / T.sum()
        # dropped sides only valid beyond the minimap border
        yy, xx = np.mgrid[0:res.shape[0], 0:res.shape[1]]
        cx, cy = xx - 15 + 9.5, yy - 15 + 7
        ok = (cx >= 9) & (cx <= 151) & (cy >= 4) & (cy <= 151)
        for c in d:
            ok &= {'r': cx + 9.5 > 150, 'l': cx - 9.5 < 11, 't': cy - 7 < 5, 'b': cy + 7 > 150}[c]
        res = np.where(ok, res - (2 if d else 0), -1)
        best = np.maximum(best, res)
    # top-K with non-max suppression
    cs = []
    bb = best.copy()
    for _ in range(K):
        _, mv, _, (mx, my) = cv2.minMaxLoc(bb)
        if mv <= 0: break
        cs.append((mx - 15 + 9.5, my - 15 + 7, mv))
        bb[max(0, my - 4):my + 5, max(0, mx - 4):mx + 5] = -1
    cands.append(cs or [(80.0, 80.0, 0.0)])
# Viterbi: maximise sum(score) - LAM * jump
LAM, JUMP = 3.0, 40.0
n = len(cands)
cost = [np.array([-c[2] for c in cands[0]])]
back = []
for t in range(1, n):
    prev = np.array([(c[0], c[1]) for c in cands[t - 1]])
    cur = np.array([(c[0], c[1]) for c in cands[t]])
    dist = np.abs(cur[:, None, :] - prev[None, :, :]).sum(-1)
    trans = np.minimum(LAM * np.maximum(dist - 2, 0), JUMP)
    tot = cost[-1][None, :] + trans
    bi = tot.argmin(1)
    cost.append(tot[np.arange(len(cur)), bi] - np.array([c[2] for c in cands[t]]))
    back.append(bi)
path = [int(cost[-1].argmin())]
for t in range(n - 2, -1, -1):
    path.append(int(back[t][path[-1]]))
path = path[::-1]
out = [list(cands[t][path[t]]) for t in range(n)]
json.dump(out, open(f'mmtrack{Z}.json', 'w'))
sc = np.array([o[2] for o in out])
print(Z, 'frames', n, 'score median', np.median(sc).round(1), 'low(<25)', int((sc < 25).sum()))
