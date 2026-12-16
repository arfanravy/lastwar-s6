"""OCR every label of the warzone screenshots (<zone>-b<row>-k<col>.jpg).
usage: python3 -I shots_ocr.py <imgdir> <outdir> <zone>...  → <outdir>/<name>.json [[x, y, w, kind, rib, text], ...]"""
import os, sys, json
import cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr
ocr.BAND_W = 460
d_ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../src/data/season-map.json')))
ocr.KNOWN_TAGS = {a['tag'] for a in d_['alliances']}
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
for Z in sys.argv[3:]:
    for fn in sorted(f for f in os.listdir(src) if f.startswith(Z + '-')):
        out = os.path.join(dst, fn.rsplit('.', 1)[0] + '.json')
        if os.path.exists(out): continue
        im = cv2.imread(os.path.join(src, fn))
        H, W = im.shape[:2]
        dets = [d for d in ocr.detect(im) if 0.06 * H < d['y'] < 0.95 * H and not (d['x'] > 0.88 * W and d['y'] < 0.2 * H)]
        json.dump([[round(d['x'], 1), int(d['y']), int(d['w']), d['kind'], d['rib'], d['text']] for d in dets], open(out, 'w'))
        print(fn, len(dets), flush=True)
