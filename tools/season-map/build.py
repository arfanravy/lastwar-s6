"""Merge tags + components into the site data file and render check images.
usage: python3 -I build.py <out.json>   (run in work/)"""
import os, sys, json, numpy as np, cv2
ZONES = ['1297', '1314', '1196', '1212', '8153', '1200', '1281', '1276', '1271']
GRID = {z: (i % 3, i // 3) for i, z in enumerate(ZONES)}
ROT = {'1297': 270, '1314': 180, '1196': 0, '1212': 90, '1200': 270, '1281': 180, '1276': 0, '1271': 90, '8153': 0}

def lab2hex(c):
    L = np.uint8([[[np.clip(c[0] * 255 / 100, 0, 255), np.clip(c[1] + 128, 0, 255), np.clip(c[2] + 128, 0, 255)]]])
    b, g, r = cv2.cvtColor(L, cv2.COLOR_LAB2BGR)[0, 0]
    return '#%02x%02x%02x' % (r, g, b)

alli = {}          # key -> list of Lab colours
TAGFIX = {k: k.split(':')[0] + ':' + v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tagfix.json'))).items()}
alli_manual = {}   # same, from manually corrected tiles
owners = {}
stats = {}
for Z in ZONES:
    s = json.load(open(f's{Z}.json')); c = json.load(open(f'c{Z}.json'))
    A = s['areas']; comps = c['comps']; cl = c['cluster']; col = c['col']
    tags = {}
    for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tags', f'{Z}.txt')):
        p = line.split()
        if len(p) == 3:
            tags[int(p[0])] = None if p[1] == '-' else f'{p[1]}:{p[2]}'
    # propagate to untagged components: same colour cluster, else nearest tagged colour
    compcol = [np.median(np.array([col[i] for i in m if col[i] is not None]), 0) for m in comps]
    ccl = [cl[m[0]] for m in comps]
    for k in range(len(comps)):
        if k in tags: continue
        same = [tags[j] for j in tags if ccl[j] == ccl[k] and tags[j]]
        if same:
            vals, cnts = np.unique(same, return_counts=True)
            if cnts.max() >= 0.7 * len(same):
                tags[k] = vals[cnts.argmax()]; continue
        best = min(((np.linalg.norm(compcol[k] - compcol[j]), tags[j]) for j in tags if tags[j]), default=(99, None))
        tags[k] = best[1] if best[0] < 8 else '?'
    own = [None] * len(A)
    for k, m in enumerate(comps):
        for i in m:
            own[i] = tags[k]
    # regions where the colour mosaic sits one lattice step off (shift.json): owner(x, y) = colour owner at (x+dx, y+dy)
    sp_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shift.json')
    for r in (json.load(open(sp_)).get(Z, []) if os.path.exists(sp_) else []):
        look = {(a['x'] + a['w'] / 2, a['y'] + a['h'] / 2, a['city']): i for i, a in enumerate(A)}
        src = list(own)
        for i, a in enumerate(A):
            cy = a['y'] + a['h'] / 2
            if not (r['y0'] <= cy < r['y1']): continue
            j = look.get((a['x'] + a['w'] / 2 + r['dx'], cy + r['dy'], a['city']))
            if j is None:   # edge cells have another width: match by overlap
                tx, ty = a['x'] + a['w'] / 2 + r['dx'], cy + r['dy']
                j = next((k for k, b in enumerate(A) if b['city'] == a['city'] and b['x'] <= tx < b['x'] + b['w'] and b['y'] <= ty < b['y'] + b['h']), None)
            own[i] = src[j] if j is not None else '?'
    # manual readings straight from the video frames override everything (truth/<zone>.txt:
    # 'C|F x y server:TAG|-', C = city centre, F = cell top-left, zone units)
    manual = set()
    # shots/<zone>.txt = reading of the newest screenshots: applied last, so it wins; older readings fill the rest
    for sub in ('ocr', 'truth', 'shots', 'shotsfix'):
      tp = os.path.join(os.path.dirname(os.path.abspath(__file__)), sub, f'{Z}.txt')
      if os.path.exists(tp):
        for line in open(tp):
            p = line.split()
            if len(p) != 4: continue
            kind, x, y, t = p[0], float(p[1]), float(p[2]), p[3]
            for i, a in enumerate(A):
                hit = (kind == 'C' and a['city'] and a['x'] + a['w'] / 2 == x and a['y'] + a['h'] / 2 == y) or \
                      (kind == 'F' and not a['city'] and a['x'] == x and a['y'] == y)
                if hit:
                    own[i] = None if t == '-' else t; manual.add(i)
    if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shots', f'{Z}.txt')):
        for i, a in enumerate(A):   # Dec 15 videos: altars in #8153 were never owned (grey labels)
            if a['t'] == 'ALT': own[i] = None
    own = [TAGFIX.get(o, o) if o else o for o in own]
    for i, o in enumerate(own):
        if o and o != '?' and col[i] is not None:
            # colours from manually corrected tiles are only a fallback (their samples may be misplaced)
            (alli_manual if i in manual else alli).setdefault(o, []).append(col[i])
    owners[Z] = own
    stats[Z] = (sum(1 for o in own if o and o != '?'), sum(1 for o in own if o == '?'), len(A))

for k, v in alli_manual.items():
    alli.setdefault(k, v)
# owners seen without any colour sample (e.g. only on tiles with no sample): neutral placeholder colour
for Z in ZONES:
    for o in owners[Z]:
        if o and o != '?' and o not in alli: alli[o] = [np.array([62.0, 0.0, 0.0])]
keys = sorted(alli, key=lambda k: (int(k.split(':')[0]), k.split(':')[1].lower()))
index = {k: i for i, k in enumerate(keys)}
# manual colour fixes (colors.json: {"server:TAG": "#rrggbb"}) for alliances whose sampled colour is off
cp_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'colors.json')
COLOR_FIX = json.load(open(cp_)) if os.path.exists(cp_) else {}
# fill pattern + two colours per alliance, picked from video swatches (patterns.json: {"server:TAG": {"p": "h", "c1": "#..", "c2": "#.."}})
pp_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'patterns.json')
PATTERNS = json.load(open(pp_)) if os.path.exists(pp_) else {}
out = {
    'updatedAt': '2026-12-24',
    'source': 'Faction View screenshots of every warzone (Google Drive, 24 Dec 2026), labels read by OCR; every tile OCR could not read was checked by eye on the screenshots (shotsfix/).',
    'grid': [ZONES[0:3], ZONES[3:6], ZONES[6:9]],
    'rot': {z: ROT[z] for z in ZONES},
    'alliances': [dict({'server': int(k.split(':')[0]), 'tag': k.split(':')[1],
                        'color': PATTERNS.get(k, {}).get('c1') or COLOR_FIX.get(k) or lab2hex(np.median(np.array(alli[k]), 0))},
                       **({'color2': PATTERNS[k]['c2'], 'pattern': PATTERNS[k]['p']} if k in PATTERNS else {})) for k in keys],
    'owners': {z: [-1 if o is None else (-2 if o == '?' else index[o]) for o in owners[z]] for z in ZONES},
}
json.dump(out, open(sys.argv[1], 'w'), separators=(',', ':'))
print('alliances', len(keys))
for z in ZONES: print(z, 'owned', stats[z][0], 'unknown', stats[z][1], 'of', stats[z][2])

# check render: 3x3 zones, 1 px/unit /3
S = 600
img = np.full((3 * S, 3 * S, 3), 40, np.uint8)
for z in ZONES:
    s = json.load(open(f's{z}.json')); A = s['areas']
    gx, gy = GRID[z]
    k = S / 1000
    order = [i for i in range(len(A)) if not A[i]['city']] + [i for i in range(len(A)) if A[i]['city']]
    for i in order:
        a = A[i]; o = out['owners'][z][i]
        if o >= 0:
            h = out['alliances'][o]['color']; bgr = (int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16))
        else:
            bgr = (60, 95, 60) if o == -1 else (110, 110, 110)
        x0 = int(gx * S + a['x'] * k); y0 = int(gy * S + a['y'] * k)
        x1 = int(gx * S + (a['x'] + a['w']) * k); y1 = int(gy * S + (a['y'] + a['h']) * k)
        cv2.rectangle(img, (x0 + 1, y0 + 1), (x1 - 1, y1 - 1), bgr, -1)
        if a['city']: cv2.rectangle(img, (x0, y0), (x1, y1), (20, 40, 70), 1)
    cv2.putText(img, z, (gx * S + 6, gy * S + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
cv2.imwrite('final.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
