"""Find in-game building labels in a full-res frame and OCR them.
detect(img) → [{x, y (badge centre, screen px), kind: 'city'|'cell', text, server, tag, name, type}]
usage (test): python3 -I ocr.py <frame.png> [out.png]"""
import re, subprocess, sys
import numpy as np, cv2

TYPES = [('Fishing', 'FG'), ('Village', 'WV'), ('Barrack', 'WB'), ('Assembl', 'WA'), ('Trade', 'TP'),
         ('Console', 'CON'), ('Sanctuary', 'WS'), ('Outpost', 'WO'), ('Altar', 'ALT')]
BAND_W = 330      # label band width in px (screenshots at 2560 px use a wider band)
KNOWN_TAGS = None  # set of known tags; when set, unknown readings are retried with other settings
WL = '#0123456789[]abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ '


def badges(im):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    out = []
    for kind, m in (('city', (h >= 6) & (h <= 26) & (s > 170) & (v > 190)),
                    ('cell', (h >= 135) & (h <= 162) & (s > 140) & (v > 160))):
        m = m.astype(np.uint8) * 255
        found = []
        # closed mask joins a badge's own pixels; the raw mask keeps a badge apart from same-coloured fills
        for mm in (cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), m):
            n, lab, st, cen = cv2.connectedComponentsWithStats(mm, 8)
            for i in range(1, n):
                x, y, w, hh, a = st[i]
                if 18 <= w <= 46 and 20 <= hh <= 50 and 0.8 <= hh / w <= 1.6 and a >= 0.45 * w * hh:
                    if not any(abs(x - fx) < 12 and abs(y - fy) < 12 for fx, fy in found):
                        found.append((x, y)); out.append((kind, x, y, w, hh))
    return out


def ocr_line(img):
    r = subprocess.run(['tesseract', 'stdin', 'stdout', '--psm', '7', '-c', f'tessedit_char_whitelist={WL}'],
                       input=cv2.imencode('.png', img)[1].tobytes(), capture_output=True)
    return r.stdout.decode('utf8', 'ignore').strip()


def detect(im):
    res = []
    H, W = im.shape[:2]
    allb = badges(im)
    for kind, x, y, w, h in allb:
        cy = y + h // 2
        x0, x1 = x + w + 1, min(W, x + w + BAND_W)
        # stop at the next badge on the same row (labels sit close together in #8153)
        nxt = [bx for _, bx, by, bw, bh in allb if bx > x + w and abs(by + bh // 2 - cy) < 15]
        if nxt: x1 = min(x1, min(nxt) - 3)
        y0, y1 = max(0, cy - 13), min(H, cy + 13)
        band = im[y0:y1, x0:x1]
        if band.size == 0:
            continue
        # ribbon present? (white text pixels in the band)
        white = (band.min(2) > 200)
        if white.sum() < 40:
            continue
        # cut where the ribbon ends: last column with text
        cols = np.flatnonzero(white.sum(0) > 0)
        band = band[:, :min(band.shape[1], cols.max() + 6)]
        # ribbon colour (non-text pixels): red = claimed, grey = unclaimed, cyan = own alliance
        bg = band[band.min(2) < 150]
        rib = 'red'
        if len(bg):
            b_, g_, r_ = np.median(bg, 0)
            if max(b_, g_, r_) - min(b_, g_, r_) < 35: rib = 'grey'
            elif b_ > r_ + 20 and g_ > r_: rib = 'cyan'
        # several binarisations; keep the first whose [TAG] is a known alliance tag
        txt = None
        for f, thr in ((5, 165), (6, 175), (4, 195), (6, 195), (4, 150)):
            up = cv2.resize(band, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
            bw = np.where(up.min(2) > thr, 0, 255).astype(np.uint8)  # black text on white
            bw = cv2.copyMakeBorder(bw, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
            t = ocr_line(bw)
            if txt is None: txt = t
            if KNOWN_TAGS is None or rib == 'grey': break
            mt = re.search(r'\[([^\]]{2,6})\]', t)
            if mt and mt.group(1) in KNOWN_TAGS:
                txt = t; break
        m = re.search(r'#?\s*(\d{4})\s*[\[(|]?\s*([^\]\)|]{1,8}?)\s*[\])|]\s*(.*)', txt)
        server = tag = None
        name = txt
        if m:
            server, tag, name = int(m.group(1)), m.group(2).strip(), m.group(3)
        typ = next((t for k, t in TYPES if k.lower() in name.lower().replace(' ', '')), None)
        res.append({'x': x + w / 2, 'y': cy, 'kind': kind, 'text': txt, 'rib': rib, 'server': server, 'tag': tag, 'name': name, 'type': typ,
                    'w': int(cols.max())})
    return res


if __name__ == '__main__':
    im = cv2.imread(sys.argv[1])
    r = detect(im)
    for d in r:
        print(d['kind'], int(d['x']), d['y'], '|', d['text'], '|', d['server'], d['tag'], d['type'])
    if len(sys.argv) > 2:
        for d in r:
            cv2.circle(im, (int(d['x']), int(d['y'])), 18, (0, 255, 0), 3)
        cv2.imwrite(sys.argv[2], im)
