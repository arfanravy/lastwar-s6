"""Find the frame (any, 30 fps) where target tiles sit best on screen, using the minimap camera
+ fitted offset, mark them and save a crop. usage: python3 -I markc.py <zone> <idx,..> [out.png]"""
import os, sys, json, subprocess
import numpy as np, cv2
Z = sys.argv[1]; T = [int(v) for v in sys.argv[2].split(',')]
out = sys.argv[3] if len(sys.argv) > 3 else 'mc.png'
o = json.load(open(f'o{Z}.json')); s = json.load(open(f's{Z}.json')); A = s['areas']
PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M']); TL = np.array([TW / 2, TH / 2])
TRK = json.load(open(f'mmtrack{Z}.json')); ZX, ZY = o['zone']
C0S = {'1196': (-80, 20), '1200': (-90, 0), '1212': (-20, 0), '1271': (-90, -20), '1276': (-70, -30),
       '1281': (0, -20), '1297': (-10, 20), '1314': (-20, 10), '8153': (-60, 0)}
C0 = np.array(C0S[Z], float)
def cam(fr):
    ps = [TRK[i] for i in range(max(0, fr - 3), min(len(TRK), fr + 4)) if TRK[i][2] >= 25]
    if len(ps) < 3: return None
    cx, cy = np.median([p[0] for p in ps]), np.median([p[1] for p in ps])
    return np.array([(cx - 7.5) / 143.5 * 3000 - ZX, (cy - 5) / 145 * 3000 - ZY])
def scr(c, w):
    uv = (w - c - C0) * PPU + TL
    p = M @ np.array([uv[0], uv[1], 1.0]); return p[:2] / p[2] * 2
cen = [np.array([A[i]['x'] + A[i]['w'] / 2, A[i]['y'] + A[i]['h'] / 2]) for i in T]
best = None
for fr in range(0, len(TRK), 3):
    c = cam(fr)
    if c is None: continue
    ps = [scr(c, w) for w in cen]
    if not all(120 < p[0] < 1800 and 170 < p[1] < 960 for p in ps): continue
    sc = -sum(abs(p[0] - 960) / 1.5 + abs(p[1] - 560) for p in ps)
    if best is None or sc > best[0]: best = (sc, fr, ps)
if best is None:
    # relax: maximise how many are on screen
    for fr in range(0, len(TRK), 3):
        c = cam(fr)
        if c is None: continue
        ps = [scr(c, w) for w in cen]
        n = sum(60 < p[0] < 1860 and 100 < p[1] < 1000 for p in ps)
        if best is None or n > best[0]: best = (n, fr, ps)
_, fr, ps = best
video = os.path.join(os.environ.get('VIDEOS', '../drive'), f'{Z}.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{fr / 30 + 1 / 60:.4f}', '-i', video, '-frames:v', '1', 'mc_tmp.png'], check=True)
im = cv2.imread('mc_tmp.png')
for i, p in zip(T, ps):
    x, y = int(p[0]), int(p[1])
    cv2.circle(im, (x, y), 22, (0, 0, 255), 3)
    cv2.putText(im, str(i), (x + 20, y + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5)
    cv2.putText(im, str(i), (x + 20, y + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
xs = [p[0] for p in ps]; ys = [p[1] for p in ps]
x0, x1 = int(max(0, min(xs) - 330)), int(min(1920, max(xs) + 330))
y0, y1 = int(max(0, min(ys) - 200)), int(min(1080, max(ys) + 200))
crop = im[y0:y1, x0:x1]
f = min(1.0, 1300 / crop.shape[1])
cv2.imwrite(out, cv2.resize(crop, None, fx=f, fy=f))
print(Z, 'frame', fr, 'crop', crop.shape[1], crop.shape[0])
