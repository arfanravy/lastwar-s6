"""Read the level digit of every badge in the 8153 screenshots and add it to det/<name>.json (7th field).
usage: python3 -I shots_level.py <imgdir> <detdir> <prefix>"""
import os, sys, json, subprocess
import numpy as np, cv2
src, det, pre = sys.argv[1:4]
def digit(c):
    g = c.min(2)
    bw = np.where(g > 200, 0, 255).astype(np.uint8)
    bw = cv2.resize(bw, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    bw = cv2.copyMakeBorder(bw, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    r = subprocess.run(['tesseract', 'stdin', 'stdout', '--psm', '10', '-c', 'tessedit_char_whitelist=1234567'],
                       input=cv2.imencode('.png', bw)[1].tobytes(), capture_output=True)
    t = r.stdout.decode().strip()
    return int(t[0]) if t[:1].isdigit() else None
for fn in sorted(f for f in os.listdir(det) if f.startswith(pre)):
    im = cv2.imread(os.path.join(src, fn[:-5] + '.jpg'))
    d = json.load(open(os.path.join(det, fn)))
    for x in d:
        cx, cy = int(x[0]), int(x[1])
        x[6:] = [digit(im[cy - 11:cy + 11, cx - 9:cx + 9])]
    json.dump(d, open(os.path.join(det, fn), 'w'))
    print(fn, [x[6] for x in d][:12], flush=True)
