"""Montage of every tile NOT decided in shots/<zone>.txt, cut from the screenshot where it sits best,
with its label position circled, so each one can be read by eye (nothing falls back to old data unseen).
usage: python3 -I shots_unread.py <imgdir> <rdir> <work> <zone> [out.png]  → out.png + out.json (crop # → tile)"""
import os, sys, json
import numpy as np, cv2
here = os.path.dirname(os.path.abspath(__file__))
img, rdir, work, Z = sys.argv[1:5]
out = sys.argv[5] if len(sys.argv) > 5 else f'unread{Z}.png'
r = json.load(open(os.path.join(rdir, f'r{Z}.json'))); H0 = np.array(r['H0'])
A = json.load(open(os.path.join(work, f's{Z}.json')))['areas']
done = set()
for sub in ('shots', 'shotsfix'):
    p = os.path.join(here, sub, f'{Z}.txt')
    if os.path.exists(p):
        for line in open(p):
            q = line.split()
            if len(q) == 4: done.add((q[0], float(q[1]), float(q[2])))
todo = []
for i, a in enumerate(A):
    key = ('C', a['x'] + a['w'] / 2, a['y'] + a['h'] / 2) if a['city'] else ('F', float(a['x']), float(a['y']))
    if key not in done: todo.append((i, key))
tiles, meta = [], []
for n, (i, key) in enumerate(todo):
    a = A[i]; c = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) / 100
    best = None
    for s in r[Z]['shots']:
        w = c - np.array(s[2]) / 100; p = H0 @ np.array([w[0], w[1], 1.0]); px, py = p[:2] / p[2]
        sc = abs(px - 1280) + abs(py - 720) * 1.3
        if 200 < px < 2360 and 150 < py < 1330 and (best is None or sc < best[0]): best = (sc, s[0], int(px), int(py))
    t = np.zeros((300, 620, 3), np.uint8)
    if best:
        _, name, px, py = best
        im = cv2.imread(os.path.join(img, name + '.jpg'))
        x0, y0 = px - 330, py - 230
        crop = im[max(0, y0):y0 + 380, max(0, x0):x0 + 660].copy()
        cx, cy = px - max(0, x0), py - max(0, y0)
        cv2.circle(crop, (cx, cy), 16, (0, 0, 255), 4)
        crop = cv2.resize(crop, None, fx=0.9, fy=0.9)
        t[:min(300, crop.shape[0]), :min(620, crop.shape[1])] = crop[:300, :620]
    lab = f"{n}: {key[0]}({key[1]:g},{key[2]:g}) {a['t']}{a['lv'] or ''}"
    cv2.putText(t, lab, (6, 292), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5)
    cv2.putText(t, lab, (6, 292), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    tiles.append(t); meta.append({'n': n, 'pos': f'{key[0]} {key[1]:g} {key[2]:g}', 'type': f"{a['t']}{a['lv']}", 'shot': best[1] if best else None})
if tiles:
    COLS = 2
    rows = []
    for k in range(0, len(tiles), COLS):
        row = tiles[k:k + COLS]
        while len(row) < COLS: row.append(np.zeros_like(tiles[0]))
        rows.append(np.hstack(row))
    cv2.imwrite(out, np.vstack(rows))
json.dump(meta, open(out.rsplit('.', 1)[0] + '.json', 'w'))
print(Z, 'unread tiles', len(todo), 'not in any screenshot', sum(1 for m in meta if not m['shot']))
