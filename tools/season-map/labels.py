"""Crop the in-game label of chosen areas from full-res video frames and build a montage.
usage: python3 -I labels.py <zone> [comp|all|list:1,2,3] → L<zone>.jpg + L<zone>.json (crop index → area idx)"""
import sys, json, glob, subprocess, os
import numpy as np, cv2

Z = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else 'comp'
o = json.load(open(f'o{Z}.json')); s = json.load(open(f's{Z}.json')); c = json.load(open(f'c{Z}.json'))
A = s['areas']; PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M'])
origin = np.array(s['origin']); TL = np.array([TW / 2, TH / 2])
video = os.path.join(os.environ.get('VIDEOS', '../drive'), f'{Z}.mp4')

if mode == 'comp':
    targets = []
    for k, mem in enumerate(c['comps']):
        pts = np.array([(A[i]['x'] + A[i]['w'] / 2, A[i]['y'] + A[i]['h'] / 2) for i in mem])
        cen = pts.mean(0)
        best = max(mem, key=lambda i: (len(A[i]['samples']) >= 2, -np.linalg.norm(pts[mem.index(i)] - cen)))
        targets.append((f'{k}', best))
elif mode.startswith('list:'):
    targets = [(v, int(v)) for v in mode[5:].split(',')]
else:
    targets = [(str(i), i) for i in range(len(A))]

def screen(it, ai):
    a = A[ai]
    cu = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2])
    off = np.array(it['mosaic']) - TL - origin
    uv = cu * PPU - off
    p = M @ np.array([uv[0], uv[1], 1.0])
    return p[:2] / p[2] * 2, uv  # full-res screen px, tile px

need = {}
plan = []
for name, ai in targets:
    best = None
    for it in o['items']:
        (sx, sy), uv = screen(it, ai)
        if not (230 < sx < 1690 and 200 < sy < 900):
            continue
        dist = abs(sx - 960) / 1.6 + abs(sy - 560)
        if best is None or dist < best[0]:
            best = (dist, it['frame'], sx, sy)
    if best is None:
        plan.append((name, ai, None)); continue
    plan.append((name, ai, best[1:]))
    need[best[1]] = True

os.makedirs(f'full{Z}', exist_ok=True)
for fr in need:
    p = f'full{Z}/{fr:05d}.png'
    if not os.path.exists(p):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{fr / 30 + 1 / 60:.4f}', '-i', video, '-frames:v', '1', p], check=True)

CW, CH, IDW, UP = 330, 46, 40, 2
tiles = []
meta = []
for name, ai, b in plan:
    t = np.zeros((CH * UP, CW * UP + IDW, 3), np.uint8)
    if b:
        fr, sx, sy = b
        im = cv2.imread(f'full{Z}/{fr:05d}.png')
        # find the label ribbon (saturated red or grey band) near the expected place
        x0, y0 = int(sx - 150), int(sy - 78)
        win = im[max(0, y0):y0 + 80, max(0, x0):x0 + CW].astype(np.int32)
        red = (win[..., 2] > 170) & (win[..., 1] < 90) & (win[..., 0] < 100)
        rows_ = red.sum(1)
        if rows_.max() > 30:
            cy_ = int(np.average(np.arange(len(rows_)), weights=rows_ + 1e-6))
            y0 = y0 + cy_ - CH // 2
        crop = im[max(0, y0):y0 + CH, max(0, x0):x0 + CW]
        crop = cv2.resize(crop, (crop.shape[1] * UP, crop.shape[0] * UP), interpolation=cv2.INTER_CUBIC)
        t[:crop.shape[0], IDW:IDW + crop.shape[1]] = crop
    cv2.putText(t, name, (3, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    tiles.append(t); meta.append({'name': name, 'area': ai, 'frame': b[0] if b else None})
COLS = 2
rows = []
for r in range(0, len(tiles), COLS):
    row = tiles[r:r + COLS]
    while len(row) < COLS: row.append(np.zeros_like(tiles[0]))
    rows.append(np.hstack(row))
cv2.imwrite(f'L{Z}.png', np.vstack(rows))
json.dump(meta, open(f'L{Z}.json', 'w'))
print(Z, 'crops', len(tiles), 'missing', sum(1 for m in meta if m['frame'] is None))
