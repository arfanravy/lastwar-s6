"""Re-read every still of a zone: OCR all labels, place them on the tile lattice
(per-frame shift search using building types), vote per tile.
usage: python3 -I recheck.py <zone>  (in work/) → rc<zone>.json"""
import os, re, sys, json, subprocess, difflib
from collections import Counter, defaultdict
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ocr import detect

Z = sys.argv[1]
o = json.load(open(f'o{Z}.json')); s = json.load(open(f's{Z}.json'))
d = json.load(open('/home/user/lastwar-s6/src/data/season-map.json'))
A = s['areas']; PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M']); Mi = np.linalg.inv(M)
origin = np.array(s['origin']); TL = np.array([TW / 2, TH / 2])
video = os.path.join(os.environ.get('VIDEOS', '../drive'), f'{Z}.mp4')
SERVERS = [1196, 1200, 1212, 1271, 1276, 1281, 1297, 1314]
KNOWN = defaultdict(set)
for a in d['alliances']:
    KNOWN[a['server']].add(a['tag'])
for f in os.listdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'truth')):
    for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'truth', f)):
        p = line.split()
        if len(p) == 4 and ':' in p[3]:
            sv, tg = p[3].split(':'); KNOWN[int(sv)].add(tg)

CONF = str.maketrans({'0': 'O', 'D': 'O', 'Q': 'O', '1': 'I', 'L': 'I', '|': 'I', 'J': 'I', '5': 'S', '8': 'B', '6': 'G', '2': 'Z', '4': 'A'})
def nkey(t): return re.sub(r'[^A-Z0-9]', '', t.upper()).translate(CONF)

def fix_server(txt):
    m = re.findall(r'\d{3,4}', txt)
    if not m: return None
    raw = m[0][-4:].rjust(4, '1')
    best = min(SERVERS, key=lambda sv: (sum(a != b for a, b in zip(str(sv), raw)), sv != int(Z) if Z != '8153' else 0))
    return best if sum(a != b for a, b in zip(str(best), raw)) <= 2 else None

BUILD = r'(Fish|Fis|Wet|Deep|Dee|Trade|Tra|Cons|Con|Sanct|Altar|Cobra|Echo|Out)'
def parse(det):
    txt = det['text']
    if det.get('rib') == 'grey':
        return '-'                      # grey label: unclaimed
    i = txt.find('[')
    head, tail = (txt[:i], txt[i + 1:]) if i >= 0 else (txt, '')
    sv = fix_server(head) or fix_server(txt)
    if i < 0 or sv is None:
        return None
    raw = re.split(r'[\]\)\}]', tail)[0]
    raw = raw.strip()[:9]
    if not raw: return None
    rk = nkey(raw)
    cands = list(KNOWN.get(sv, []))
    best = (0, None)
    for c in cands:
        ck = nkey(c)
        for L in (len(ck) - 1, len(ck), len(ck) + 1):
            if L < 2: continue
            r = difflib.SequenceMatcher(None, rk[:L], ck).ratio() + (0.25 if rk[:len(ck)] == ck else 0)
            if r > best[0]: best = (r, c)
    if best[0] >= 0.72:
        return f'{sv}:{best[1]}'
    tag = raw
    return f'{sv}:?{tag}'

def btype(det):
    n = det['name'].lower().replace(' ', '') if det['name'] else det['text'].lower()
    for k, t in (('fish', 'FG'), ('groun', 'FG'), ('vill', 'WV'), ('vila', 'WV'), ('barr', 'WB'), ('baran', 'WB'), ('assem', 'WA'),
                 ('trade', 'TP'), ('post', 'TP'), ('consol', 'CON'), ('sanct', 'WS'), ('altar', 'ALT'), ('cobra', 'ALT'), ('echo', 'ALT')):
        if k in n: return t
    return None

CELLT = {'FG', 'WS', 'ALT', 'CAP'}
REF = int(os.environ.get('REFINE', '30'))
centres = np.array([(a['x'] + a['w'] / 2, a['y'] + a['h'] / 2) for a in A])
iscity = np.array([a['city'] for a in A])
shieldok = np.array([a['city'] or a['t'] in ('WS', 'CAP') for a in A])   # orange shield badge: cities, Sanctuary, capital
types = [a['t'] for a in A]

TRK = json.load(open(f'mmtrack{Z}.json'))
ZX, ZY = o['zone']
GX0, GX1, GY0, GY1 = 7.5, 151.0, 5.0, 150.0
def cam(fr):
    # camera look-at point (zone units) from the minimap box, median over the still
    ps = [TRK[i] for i in range(max(0, fr - 8), min(len(TRK), fr + 9)) if TRK[i][2] >= 25]
    if len(ps) < 3: return None
    cx, cy = np.median([p[0] for p in ps]), np.median([p[1] for p in ps])
    return np.array([(cx - GX0) / (GX1 - GX0) * 3000 - ZX, (cy - GY0) / (GY1 - GY0) * 3000 - ZY])
def to_world(c, sx, sy):
    p = Mi @ np.array([sx / 2, sy / 2, 1.0]); uv = p[:2] / p[2]
    return c + (uv - TL) / PPU

votes = defaultdict(Counter)
unknown = Counter()
os.makedirs('rcf', exist_ok=True)
frames = []
for it in o['items']:
    fr = it['frame']
    c = cam(fr)
    if c is None: continue
    fp = f'rcf/{Z}_{fr:05d}.png'
    if not os.path.exists(fp):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{fr / 30 + 1 / 60:.4f}', '-i', video, '-frames:v', '1', fp], check=True)
    im = cv2.imread(fp)
    dets = [x for x in detect(im) if 70 < x['y'] < 1010]
    os.remove(fp)
    pts = []
    for x in dets:
        lx = x['x'] + (x['w'] + 18) / 2
        pts.append((to_world(c, lx, x['y'] + 38), x['kind'], btype(x), parse(x), x))
    if pts: frames.append((fr, pts))

def match(q, kind):
    dist = np.abs(centres - q).max(1)
    j = int(np.argmin(np.where((shieldok if kind == 'city' else ~iscity), dist, 1e9)))
    return j, dist[j]
# manual readings (truth/<zone>.txt) anchor the placement where they exist
TRUTH = {}
tp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'truth', f'{Z}.txt')
if os.path.exists(tp):
    for line in open(tp):
        k_, x_, y_, t_ = line.split()
        for i_, a_ in enumerate(A):
            if (k_ == 'C' and a_['city'] and a_['x'] + a_['w'] / 2 == float(x_) and a_['y'] + a_['h'] / 2 == float(y_)) or \
               (k_ == 'F' and not a_['city'] and a_['x'] == float(x_) and a_['y'] == float(y_)):
                TRUTH[i_] = t_
def score(pts, off, tol=24):
    sc = 0
    for (w, kind, bt, own, x) in pts:
        j, dd = match(w + off, kind)
        if dd <= tol:
            sc += 1 + 2 * (bt is not None and bt == types[j])
            if j in TRUTH and own is not None: sc += 4 if own == TRUTH[j] else -2
    return sc
# one constant offset for the whole video (minimap → screen centre), then a small per-frame refinement
best = max(((score([p for _, ps in frames for p in ps], np.array([dx, dy])), dx, dy)
            for dx in range(-160, 161, 10) for dy in range(-160, 161, 10)))
C0 = np.array([best[1], best[2]], float)
placed = 0
for fr, pts in frames:
    b2 = max(((score(pts, C0 + np.array([dx, dy]), 20), dx, dy) for dx in range(-REF, REF + 1, 5) for dy in range(-REF, REF + 1, 5)))
    off = C0 + np.array([b2[1], b2[2]])
    placed += 1
    for (w, kind, bt, own, x) in pts:
        q = w + off
        if not (-5 <= q[0] <= 1005 and -5 <= q[1] <= 1005): continue   # label of a neighbouring warzone
        j, dd = match(q, kind)
        if dd > 22 or own is None: continue
        if bt is not None and bt != types[j]: continue
        votes[j][own] += 1
        if own.split(':')[-1].startswith('?'): unknown[own] += 1
frames_done = placed
own = d['owners'][Z]; al = d['alliances']
cur = lambda i: '-' if own[i] == -1 else '?' if own[i] == -2 else f"{al[own[i]]['server']}:{al[own[i]]['tag']}"
result = {}
for j, c in votes.items():
    top, n = c.most_common(1)[0]
    if top.split(':')[-1].startswith('?') and len(c) > 1:
        top, n = [x for x in c.most_common() if not x[0].split(':')[-1].startswith('?')][0] if any(not k.split(':')[-1].startswith('?') for k in c) else (top, n)
    result[j] = {'owner': top, 'n': n, 'all': dict(c), 'cur': cur(j)}
diff = {j: r for j, r in result.items() if r['owner'] != r['cur']}
json.dump({'zone': Z, 'frames': frames_done, 'result': result, 'unknown': dict(unknown)}, open(f'rc{Z}.json', 'w'))
print(Z, 'offset', C0.tolist(), 'frames placed', frames_done, '/', len(o['items']), 'tiles read', len(result), '/', len(A), 'differ', len(diff),
      'unknown tags', unknown.most_common(8))
