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


# offsets found by recheck.py (minimap → screen centre) per video
C0S = {'1196': (-80, 20), '1200': (-90, 0), '1212': (-20, 0), '1271': (-90, -20), '1276': (-70, -30),
       '1281': (0, -20), '1297': (-10, 20), '1314': (-20, 10), '8153': (-60, 0)}
C0 = np.array(C0S[Z], float)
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
# suspects: unclaimed in the data, not confirmed unclaimed by a manual or OCR reading
d_own = d['owners'][Z]
conf_free = {j for j, t in TRUTH.items() if t == '-'}
if os.path.exists(f'rc{Z}.json'):
    for j, v in json.load(open(f'rc{Z}.json'))['result'].items():
        if v['all'].get('-', 0) >= 1: conf_free.add(int(j))
sus = [j for j, o in enumerate(d_own) if o == -1 and j not in conf_free]
susc = centres[sus]
def match(q, kind):
    dist = np.abs(centres - q).max(1)
    j = int(np.argmin(np.where((shieldok if kind == 'city' else ~iscity), dist, 1e9)))
    return j, dist[j]
def score(pts, off, tol=24):
    sc = 0
    for (w, kind, bt, own, x) in pts:
        j, dd = match(w + off, kind)
        if dd <= tol:
            sc += 1 + 2 * (bt is not None and bt == types[j])
            if j in TRUTH and own is not None: sc += 4 if own == TRUTH[j] else -2
    return sc
tmp = f'gapf{Z}'
os.makedirs(tmp, exist_ok=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', video, '-vf', 'fps=6', '-q:v', '2', f'{tmp}/%05d.jpg'], check=True)
votes = defaultdict(Counter)
used = 0
for fn in sorted(os.listdir(tmp)):
    k = int(fn[:5]) - 1
    fr = round(k * 5)  # 6 fps → index into the 30 fps minimap track
    c = cam(min(fr, len(TRK) - 1))
    if c is None: continue
    rel = np.abs(susc - (c + C0)).max(1) if len(sus) else np.array([9e9])
    if not (rel < 230).any(): continue
    im = cv2.imread(f'{tmp}/{fn}')
    dets = [x for x in detect(im) if 40 < x['y'] < 1040]
    pts = [(to_world(c, x['x'] + (x['w'] + 18) / 2, x['y'] + 38), x['kind'], btype(x), parse(x), x) for x in dets]
    if len(pts) < 3: continue
    b2 = max(((score(pts, C0 + np.array([dx, dy]), 20), dx, dy) for dx in range(-REF, REF + 1, 5) for dy in range(-REF, REF + 1, 5)))
    if b2[0] < len(pts): continue
    off = C0 + np.array([b2[1], b2[2]])
    used += 1
    for (w, kind, bt, own, x) in pts:
        q = w + off
        if not (-5 <= q[0] <= 1005 and -5 <= q[1] <= 1005): continue
        j, dd = match(q, kind)
        if dd > 22 or own is None or j not in sus: continue
        if bt is not None and bt != types[j]: continue
        votes[j][own] += 1
for fn in os.listdir(tmp): os.remove(f'{tmp}/{fn}')
os.rmdir(tmp)
res = {j: dict(v) for j, v in votes.items()}
json.dump({'zone': Z, 'suspects': sus, 'votes': {str(j): v for j, v in res.items()}}, open(f'gap{Z}.json', 'w'))
found = {j: Counter({k: n for k, n in v.items() if not k.split(':')[-1].startswith('?')}).most_common(1) for j, v in res.items()}
own_found = sum(1 for j, m in found.items() if m and m[0][0] != '-')
print(Z, 'suspects', len(sus), 'frames used', used, 'seen', len(res), 'owned found', own_found)
