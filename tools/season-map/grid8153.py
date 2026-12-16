"""Overlay predicted 8153 cell indices (row,col) on a frame. usage: python3 -I grid8153.py <frame> [dx dy] [out.png]
dx,dy = manual correction in map units. Labels are drawn at the expected badge position of each cell."""
import os, sys, json, subprocess
import numpy as np, cv2
FR = int(sys.argv[1]); DX = float(sys.argv[2]) if len(sys.argv) > 3 else 0; DY = float(sys.argv[3]) if len(sys.argv) > 3 else 0
out = sys.argv[4] if len(sys.argv) > 4 else 'g.png'
o = json.load(open('o8153.json')); PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M']); TL = np.array([TW / 2, TH / 2])
TRK = json.load(open('mmtrack8153.json')); ZX, ZY = o['zone']
ps = [TRK[i] for i in range(max(0, FR - 6), min(len(TRK), FR + 7)) if TRK[i][2] >= 25]
c = np.array([(np.median([p[0] for p in ps]) - 7.5) / 143.5 * 3000 - ZX, (np.median([p[1] for p in ps]) - 5) / 145 * 3000 - ZY])
C0 = np.array([-60.0, 0.0]) + np.array([DX, DY])
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{FR / 30 + 1 / 60:.4f}', '-i', '../drive/8153.mp4', '-frames:v', '1', 'g_tmp.png'], check=True)
im = cv2.imread('g_tmp.png')
for r in range(20):
    for cc in range(20):
        w = np.array([cc * 50 + 25, r * 50 + 25])
        uv = (w - c - C0) * PPU + TL
        p = M @ np.array([uv[0], uv[1], 1.0]); x, y = (p[:2] / p[2] * 2).astype(int)
        if 0 < x < 1920 and 60 < y < 1040:
            t = f'{r},{cc}'
            cv2.putText(im, t, (x - 20, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5)
            cv2.putText(im, t, (x - 20, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
cv2.imwrite(out, cv2.resize(im[60:1000], (1408, 689)))
print('frame', FR, 'cam', c.round())
