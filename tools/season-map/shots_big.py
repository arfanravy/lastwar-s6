"""Large crop around one tile with its label position circled and the warzone border drawn.
usage: python3 -I shots_big.py <imgdir> <rdir> <work> <zone> "<C|F> x y" <out.png> [shot]"""
import os, sys, json
import numpy as np, cv2
img, rdir, work, Z, pos, out = sys.argv[1:7]
want = sys.argv[7] if len(sys.argv) > 7 else None
k, x, y = pos.split(); x, y = float(x), float(y)
r = json.load(open(os.path.join(rdir, f'r{Z}.json'))); H0 = np.array(r['H0'])
A = json.load(open(os.path.join(work, f's{Z}.json')))['areas']
a = next(a for a in A if (k == 'C' and a['city'] and a['x'] + a['w'] / 2 == x and a['y'] + a['h'] / 2 == y) or (k == 'F' and not a['city'] and a['x'] == x and a['y'] == y))
c = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) / 100
P = lambda o, w: (lambda p: (p[:2] / p[2]).astype(int))(H0 @ np.array([w[0] - o[0], w[1] - o[1], 1.0]))
best = None
for s in r[Z]['shots']:
    o = np.array(s[2]) / 100; px, py = P(o, c)
    sc = abs(px - 1280) + abs(py - 720) * 1.3
    if (want is None or s[0] == want) and 0 < px < 2560 and 0 < py < 1440 and (best is None or sc < best[0]): best = (sc, s[0], o)
_, name, o = best
im = cv2.imread(os.path.join(img, name + '.jpg'))
corners = [P(o, np.array(v)) for v in ((0, 0), (10, 0), (10, 10), (0, 10))]
cv2.polylines(im, [np.array(corners, np.int32)], True, (255, 255, 255), 4)
px, py = P(o, c); cv2.circle(im, (int(px), int(py)), 20, (0, 0, 255), 5)
x0, y0 = max(0, px - 700), max(0, py - 450)
cv2.imwrite(out, cv2.resize(im[y0:y0 + 900, x0:x0 + 1400], (1050, 675)))
print(name, px, py)
