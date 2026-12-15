"""Mark tiles on a full-res video frame (to read their labels by eye).
usage: python3 -I mark.py <zone> <frame> <idx,idx,...> [out.png]
Red ring + index = target tile centres as projected by the mosaic; white crosses = all
city centres (shows whether the projection lines up with the lattice)."""
import os, sys, json, subprocess
import numpy as np, cv2

Z, FR = sys.argv[1], int(sys.argv[2])
targets = [int(v) for v in sys.argv[3].split(',')] if len(sys.argv) > 3 and sys.argv[3] else []
out = sys.argv[4] if len(sys.argv) > 4 else f'mark{Z}_{FR}.png'
o = json.load(open(f'o{Z}.json')); s = json.load(open(f's{Z}.json'))
A = s['areas']; PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M'])
origin = np.array(s['origin']); TL = np.array([TW / 2, TH / 2])
it = next(i for i in o['items'] if i['frame'] == FR)
off = np.array(it['mosaic']) - TL - origin

def scr(a):
    uv = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) * PPU - off
    p = M @ np.array([uv[0], uv[1], 1.0])
    return p[:2] / p[2] * 2

os.makedirs(f'full{Z}', exist_ok=True)
fp = f'full{Z}/{FR:05d}.png'
if not os.path.exists(fp):
    video = os.path.join(os.environ.get('VIDEOS', '../drive'), f'{Z}.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{FR / 30 + 1 / 60:.4f}', '-i', video, '-frames:v', '1', fp], check=True)
im = cv2.imread(fp)
for a in A:
    if a['city']:
        x, y = scr(a).astype(int)
        cv2.drawMarker(im, (x, y), (255, 255, 255), cv2.MARKER_CROSS, 18, 2)
pts = []
for i in targets:
    x, y = scr(A[i]).astype(int); pts.append((x, y))
    cv2.circle(im, (x, y), 26, (0, 0, 255), 4)
    cv2.putText(im, str(i), (x + 24, y + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 5)
    cv2.putText(im, str(i), (x + 24, y + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
cv2.imwrite(out, im)
print(out, [(i, p) for i, p in zip(targets, pts)])
