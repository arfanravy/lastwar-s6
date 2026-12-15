"""Cluster area colours of one zone into owners and connected territories.
usage: python3 -I classify.py <zone>  → c<zone>.json, c<zone>.jpg (component ids drawn)"""
import sys, json, numpy as np, cv2

Z = sys.argv[1]
d = json.load(open(f's{Z}.json'))
A = d['areas']
n = len(A)

def lab(s):
    m = np.median(np.array(s), 0)
    return np.array([m[0] * 100 / 255, m[1] - 128, m[2] - 128])
col = [lab(a['samples']) if a['samples'] else None for a in A]

# terrain colour: dense greenish low-chroma colours
terr = np.array([63.5, -34.5, 37.5]) if Z in ('1297', '1314', '1276', '1271') else np.array([52.0, -33.0, 21.0])
if Z == '8153':
    cand = np.array([c for c in col if c is not None and c[1] < -10 and c[2] > 10])
    D = np.linalg.norm(cand[:, None] - cand[None], axis=-1)
    terr = cand[(D < 6).sum(1).argmax()]
def unclaimed(c):
    if c is None: return True
    dE = np.linalg.norm(c - terr)
    if dE < 9: return True
    # darker / shaded terrain (outposts, shadows)
    if c[1] < -12 and c[0] < terr[0] + 2 and np.hypot(c[1], c[2]) < np.hypot(terr[1], terr[2]) + 6 and abs(np.arctan2(c[2], c[1]) - np.arctan2(terr[2], terr[1])) < 0.35:
        return True
    return False
own = [not unclaimed(c) for c in col]

# agglomerative clustering (average linkage) on claimed colours
idx = [i for i in range(n) if own[i]]
clusters = [[i] for i in idx]
cent = [col[i].copy() for i in idx]
TH = 9.0
while True:
    best = None
    for p in range(len(clusters)):
        for q in range(p + 1, len(clusters)):
            dd = np.linalg.norm(cent[p] - cent[q])
            if dd < TH and (best is None or dd < best[0]):
                best = (dd, p, q)
    if not best: break
    _, p, q = best
    clusters[p] += clusters[q]
    cent[p] = np.median(np.array([col[i] for i in clusters[p]]), 0)
    del clusters[q]; del cent[q]
cl = [-1] * n
for k, c in enumerate(clusters):
    for i in c: cl[i] = k

# adjacency (same rules as the site): FG–FG edge, city–FG corner, city–city road
nb = [[] for _ in range(n)]
def link(i, j): nb[i].append(j); nb[j].append(i)
cells = [i for i in range(n) if not A[i]['city']]
cities = [i for i in range(n) if A[i]['city']]
for p in range(len(cells)):
    for q in range(p + 1, len(cells)):
        a, b = A[cells[p]], A[cells[q]]
        ox = min(a['x'] + a['w'], b['x'] + b['w']) - max(a['x'], b['x'])
        oy = min(a['y'] + a['h'], b['y'] + b['h']) - max(a['y'], b['y'])
        if (ox == 0 and oy > 0) or (oy == 0 and ox > 0): link(cells[p], cells[q])
for c in cities:
    a = A[c]; cx, cy = a['x'] + a['w'] / 2, a['y'] + a['h'] / 2
    for f in cells:
        b = A[f]
        if b['x'] <= cx <= b['x'] + b['w'] and b['y'] <= cy <= b['y'] + b['h']: link(c, f)
    for o in cities:
        if o > c:
            b = A[o]
            if abs(b['x'] - a['x']) + abs(b['y'] - a['y']) == 100: link(c, o)

comp = [-1] * n
comps = []
for i in range(n):
    if cl[i] < 0 or comp[i] >= 0: continue
    st = [i]; comp[i] = len(comps); mem = []
    while st:
        u = st.pop(); mem.append(u)
        for v in nb[u]:
            if cl[v] == cl[i] and comp[v] < 0:
                comp[v] = len(comps); st.append(v)
    comps.append(mem)

# draw
img = np.zeros((1000, 1000, 3), np.uint8)
order = cells + cities
for i in order:
    a = A[i]; x, y, w, h = [int(a[k]) for k in ('x', 'y', 'w', 'h')]
    if col[i] is None: bgr = (40, 40, 40)
    else:
        c = col[i]; L = np.uint8([[[c[0] * 255 / 100, c[1] + 128, c[2] + 128]]])
        bgr = tuple(int(v) for v in cv2.cvtColor(L, cv2.COLOR_LAB2BGR)[0, 0])
    if not own[i]: bgr = (70, 110, 70) if col[i] is not None else (40, 40, 40)
    cv2.rectangle(img, (x + 1, y + 1), (x + w - 2, y + h - 2), bgr, -1)
    if a['city']: cv2.rectangle(img, (x, y), (x + w, y + h), (30, 50, 80), 2)
for k, mem in enumerate(comps):
    # label at the member closest to the component centroid
    pts = np.array([(A[i]['x'] + A[i]['w'] / 2, A[i]['y'] + A[i]['h'] / 2) for i in mem])
    c = pts.mean(0); j = mem[int(np.argmin(np.linalg.norm(pts - c, axis=1)))]
    cx, cy = int(A[j]['x'] + A[j]['w'] / 2), int(A[j]['y'] + A[j]['h'] / 2)
    cv2.putText(img, str(k), (cx - 10, cy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
    cv2.putText(img, str(k), (cx - 10, cy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
cv2.imwrite(f'c{Z}.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
json.dump({'zone': Z, 'terrain': terr.tolist(), 'cluster': cl, 'comp': comp,
           'comps': comps, 'col': [None if c is None else c.round(1).tolist() for c in col]}, open(f'c{Z}.json', 'w'))
print(Z, 'terrain', terr.round(1), 'claimed', sum(own), 'clusters', len(clusters), 'components', len(comps),
      'sizes', sorted([len(m) for m in comps], reverse=True)[:30])
