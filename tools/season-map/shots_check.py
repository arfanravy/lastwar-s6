"""Draw the tile grid (type+level, owner from a result json) projected onto a screenshot.
usage: python3 -I shots_check.py <img> <result.json> <work> <out.png> [H0.npy]"""
import os, sys, json, re
import numpy as np, cv2
img, res, work, out = sys.argv[1:5]
name = os.path.basename(img).rsplit('.', 1)[0]; Z = name.split('-')[0]
r = json.load(open(res)); H0 = np.array(r['H0'])
o = next(s[2] for s in r[Z]['shots'] if s[0] == name)
A = json.load(open(os.path.join(work, f's{Z}.json')))['areas']
im = cv2.imread(img)
for i, a in enumerate(A):
    w = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) / 100 - np.array(o) / 100
    p = H0 @ np.array([w[0], w[1], 1.0]); x, y = (p[:2] / p[2]).astype(int)
    if not (0 < x < im.shape[1] and 0 < y < im.shape[0]): continue
    v = r[Z]['owners'].get(str(i)); t = f"{a['t']}{a['lv'] or ''} {v['owner'].split(':')[-1] if v else ''}"
    cv2.putText(im, t, (x - 60, y + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 6)
    cv2.putText(im, t, (x - 60, y + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
cv2.imwrite(out, cv2.resize(im, (1280, 720)))
