"""Top-down (orthorectified) mosaic of one warzone video.
usage: python3 -I ortho.py <zone>   (run inside work/)
Uses f<zone>/ (half-res frames, 30fps) and mm<zone>/ (full-res minimap crops).
Writes o<zone>.png (2 px per map unit, origin = zone top-left) and o<zone>.json.
"""
import os, sys, glob, json
import numpy as np, cv2

Z = sys.argv[1]
PPU = 2.0  # mosaic pixels per map unit
files = sorted(glob.glob(f'f{Z}/*.jpg'))
mmfiles = sorted(glob.glob(f'mm{Z}/*.png'))
assert len(files) == len(mmfiles), (len(files), len(mmfiles))

# ── camera model: homography from map units (relative) to full-res screen px ──
scr = np.array([(316, 161), (767, 161), (1225, 161), (1680, 161),
                (281, 508), (760, 509), (1231, 509), (1709, 509),
                (247, 891), (741, 890), (1233, 889), (1733, 889)], np.float32)
wld = np.array([(100 * c, 100 * r) for r in range(3) for c in range(4)], np.float32)
H, _ = cv2.findHomography(wld, scr)
Hi = np.linalg.inv(H)
c = Hi @ np.array([960, 540, 1.0]); W0 = c[:2] / c[2]   # map point under the screen centre
S = np.diag([0.5, 0.5, 1.0])                             # full → half res
# per-video zoom: lattice period on screen vs. the calibration video (239 half-res px)
def _period(f):
    g = cv2.cvtColor(cv2.imread(f), cv2.COLOR_BGR2GRAY).astype(np.float32)[240:300, 60:900]
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)).sum(0); gx -= gx.mean()
    ac = np.correlate(gx, gx, 'full')[len(gx) - 1:]
    return 160 + ac[160:320].argmax()
ZOOM = float(np.median([_period(f) for f in files[::15]])) / 239.0
Zm = np.array([[ZOOM, 0, 960 * (1 - ZOOM)], [0, ZOOM, 540 * (1 - ZOOM)], [0, 0, 1]])
H = Zm @ H
TW, TH = int(2 * 210 * PPU), int(2 * 150 * PPU)
A = np.array([[1 / PPU, 0, W0[0] - TW / 2 / PPU], [0, 1 / PPU, W0[1] - TH / 2 / PPU], [0, 0, 1]])
M = S @ H @ A                                            # tile px → half-res screen px
valid = np.zeros((540, 960), np.uint8)
valid[68:472, 30:930] = 255
valid[:80, 870:] = 0     # minimap
valid[460:, :110] = 0    # faction view button
valid[455:, 860:] = 0    # base button
valid[:40, 280:690] = 0  # notification banner
tmask = cv2.warpPerspective(valid, M, (TW, TH), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_NEAREST)

def tile(im):
    return cv2.warpPerspective(im, M, (TW, TH), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)

# ── minimap viewport rectangle → map position (season map units, 0..3000) ──
GX0, GX1, GY0, GY1 = 7.5, 151.0, 5.0, 150.0
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mmdet import detect
def minimap(f):
    d = detect(f)
    if d is None or d[0] < 25:
        return None
    _, cx, cy, _ = d
    return np.array([(cx - GX0) / (GX1 - GX0) * 3000, (cy - GY0) / (GY1 - GY0) * 3000])

# ── still segments ──
grays = []
for f in files:
    g = cv2.cvtColor(cv2.imread(f)[70:470, 90:870], cv2.COLOR_BGR2GRAY).astype(np.float32)
    grays.append(cv2.GaussianBlur(g, (3, 3), 0))
win = cv2.createHanningWindow(grays[0].shape[::-1], cv2.CV_32F)
mot = [99.0]
cpos = [np.zeros(2)]
for a, b in zip(grays, grays[1:]):
    (dx, dy), _ = cv2.phaseCorrelate(a, b, win)
    mot.append(abs(dx) + abs(dy))
    cpos.append(cpos[-1] - np.array([dx, dy]))
cpos = np.array(cpos) * np.array([2 / 4.76, 2 / 3.65])  # → approx. map units
del grays
segs, cur = [], []
for i, m in enumerate(mot):
    if m < 0.8:
        cur.append(i)
    else:
        if len(cur) >= 3: segs.append(cur)
        cur = []
if len(cur) >= 3: segs.append(cur)

TRK = json.load(open(f'mmtrack{Z}.json'))
def tpos(i):
    cx, cy, sc = TRK[i]
    return np.array([(cx - GX0) / (GX1 - GX0) * 3000, (cy - GY0) / (GY1 - GY0) * 3000]), sc
items = []
for sg in segs:
    k = sg[len(sg) // 2]
    it = {'frame': k, 'chain': cpos[k].tolist(), 'map': None}
    ps = [tpos(i) for i in sg]
    good = [p for p, sc in ps if sc >= 25]
    if len(good) >= max(2, len(sg) // 2):
        it['map'] = np.median(np.array(good), 0).tolist()
    items.append(it)

# zone of this video = the most common zone among the stills
zc = np.median(np.array([it['map'] for it in items if it['map']]), 0) // 1000
ZX, ZY = zc * 1000
MAR = 250
SZ = int((1000 + 2 * MAR) * PPU)
acc = np.zeros((SZ, SZ, 3), np.float32)
cnt = np.zeros((SZ, SZ), np.float32)
wt = cv2.GaussianBlur(tmask.astype(np.float32) / 255, (61, 61), 0)  # feather edges
wt[tmask == 0] = 0

def place(t, x, y, w=1.0):
    """t: tile, (x,y): mosaic px of tile centre"""
    x0, y0 = int(round(x - TW / 2)), int(round(y - TH / 2))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(TW, SZ - x0), min(TH, SZ - y0)
    if ex <= sx0 or ey <= sy0:
        return
    ww = wt[sy0:ey, sx0:ex] * w
    acc[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex] += t[sy0:ey, sx0:ex] * ww[..., None]
    cnt[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex] += ww

def refine(t, x, y, R=int(28 * PPU)):
    """NCC of tile against current mosaic around (x,y); returns refined (x,y) or None."""
    cur = (acc / np.maximum(cnt, 1e-6)[..., None]).astype(np.uint8)
    have = cnt > 0.3
    x0, y0 = int(round(x - TW / 2)), int(round(y - TH / 2))
    # template = central part of the tile that is valid
    cy0, cy1, cx0, cx1 = int(TH * 0.2), int(TH * 0.8), int(TW * 0.2), int(TW * 0.8)
    T = t[cy0:cy1, cx0:cx1]
    sy0, sx0 = y0 + cy0 - R, x0 + cx0 - R
    if sy0 < 0 or sx0 < 0 or sy0 + T.shape[0] + 2 * R > SZ or sx0 + T.shape[1] + 2 * R > SZ:
        return None
    Sm = cur[sy0:sy0 + T.shape[0] + 2 * R, sx0:sx0 + T.shape[1] + 2 * R]
    hv = have[sy0:sy0 + T.shape[0] + 2 * R, sx0:sx0 + T.shape[1] + 2 * R]
    if hv[R:-R, R:-R].mean() < 0.5:
        return None
    r = cv2.matchTemplate(Sm, T, cv2.TM_CCOEFF_NORMED)
    _, mv, _, ml = cv2.minMaxLoc(r)
    if mv < 0.55:
        return None
    return x + ml[0] - R, y + ml[1] - R, mv

# inner fully-valid rectangle of a tile
def _inner(mask):
    v = mask > 0
    best = (0, 0, 0, 0, 0)
    for y0 in range(0, v.shape[0], 8):
        for y1 in range(y0 + 40, v.shape[0] + 1, 8):
            band = v[y0:y1].all(0)
            if not band.any():
                break
            # longest run of fully-valid columns
            idx = np.flatnonzero(np.diff(np.r_[0, band.astype(int), 0]))
            runs = idx.reshape(-1, 2)
            l = (runs[:, 1] - runs[:, 0]).argmax()
            x0, x1 = runs[l]
            if (x1 - x0) * (y1 - y0) > best[0]:
                best = ((x1 - x0) * (y1 - y0), y0, y1, x0, x1)
    return best[1:]
IY0, IY1, IX0, IX1 = _inner(tmask)
IY0 += 4; IY1 -= 4; IX0 += 4; IX1 -= 4
tiles = [tile(cv2.imread(files[it['frame']])) for it in items]
n = len(items)
prior = np.full((n, 2), np.nan)
for k, it in enumerate(items):
    if it['map']:
        prior[k] = [(it['map'][0] - ZX + MAR) * PPU, (it['map'][1] - ZY + MAR) * PPU]
chain = np.array([it['chain'] for it in items]) * PPU
# reject minimap outliers: outside the zone, or inconsistent with nearby stills + chain motion
for k in range(n):
    if np.isnan(prior[k, 0]): continue
    if not (-150 * PPU < prior[k, 0] - MAR * PPU < 1150 * PPU and -150 * PPU < prior[k, 1] - MAR * PPU < 1150 * PPU):
        prior[k] = np.nan; continue
dropped0 = 0
for _ in range(2):
    bad = []
    for k in range(n):
        if np.isnan(prior[k, 0]): continue
        ds = [np.abs(prior[k] - (prior[j] + chain[k] - chain[j])).max() / PPU
              for j in range(max(0, k - 3), min(n, k + 4)) if j != k and not np.isnan(prior[j, 0])]
        if len(ds) >= 2 and np.median(ds) > 60:
            bad.append(k)
    for k in bad: prior[k] = np.nan
    dropped0 += len(bad)
print('pre-dropped priors', dropped0)
# initial guess: prior, else nearest prior + chain
G = prior.copy()
for _ in range(n):
    for k in range(n):
        if np.isnan(G[k, 0]):
            for j in (k - 1, k + 1):
                if 0 <= j < n and not np.isnan(G[j, 0]):
                    G[k] = G[j] + chain[k] - chain[j]; break
# ── snap every tile to the city lattice (period 100 units) ──
PER = int((50 if Z == "8153" else 100) * PPU)
sq = np.zeros((PER, PER), np.float32)
h = int(23.5 * PPU)
c0 = PER // 2
cv2.rectangle(sq, (c0 - h, c0 - h), (c0 + h, c0 + h), 1.0, 3)
SQF = np.conj(np.fft.fft2(sq))
def phase(t):
    lab = cv2.medianBlur(cv2.cvtColor(t, cv2.COLOR_BGR2LAB), 9)
    e = 0
    for i in range(3):
        ch = lab[..., i].astype(np.float32)
        e = e + np.abs(cv2.Sobel(ch, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(ch, cv2.CV_32F, 0, 1))
    e[tmask == 0] = 0
    e = np.minimum(e, np.percentile(e[tmask > 0], 98))
    fold = np.zeros((PER, PER), np.float32)
    H_, W_ = e.shape
    for y in range(0, H_, PER):
        for x in range(0, W_, PER):
            blk = e[y:y + PER, x:x + PER]
            fold[:blk.shape[0], :blk.shape[1]] += blk
    corr = np.real(np.fft.ifft2(np.fft.fft2(fold) * SQF))
    iy, ix = np.unravel_index(corr.argmax(), corr.shape)
    srt = np.sort(corr.ravel())
    # city centre (tile coords, mod PER) = template centre shifted by the peak
    return np.array([(ix + c0) % PER, (iy + c0) % PER], float), float((corr.max() - corr.mean()) / (corr.std() + 1e-6))
phs = [phase(t) for t in tiles]
tb = [cv2.GaussianBlur(cv2.medianBlur(t, 9), (0, 0), 3).astype(np.float32) for t in tiles]
def ncc_at(a, b, off, fine=6):
    best = None
    for dx in range(-fine, fine + 1, 3):
        for dy in range(-fine, fine + 1, 3):
            v = _ncc(a, b, (off[0] + dx, off[1] + dy))
            if v is not None and (best is None or v > best):
                best = v
    return best
def _ncc(a, b, off):
    gx, gy = int(round(off[0])), int(round(off[1]))
    x0, x1 = max(IX0, IX0 + gx), min(IX1, IX1 + gx)
    y0, y1 = max(IY0, IY0 + gy), min(IY1, IY1 + gy)
    if x1 - x0 < 100 or y1 - y0 < 70:
        return None
    A_ = tb[a][y0:y1:2, x0:x1:2].ravel()
    B_ = tb[b][y0 - gy:y1 - gy:2, x0 - gx:x1 - gx:2].ravel()
    A_ -= A_.mean(); B_ -= B_.mean()
    den = np.sqrt((A_ * A_).sum() * (B_ * B_).sum())
    return float((A_ * B_).sum() / den) if den > 0 else None
def pair(a, b, g):
    """P_b - P_a = phi_a - phi_b + PER*m ; pick integer m by NCC among candidates near the guess."""
    base = phs[a][0] - phs[b][0]
    cands = []
    for mx in range(-4, 5):
        for my in range(-4, 5):
            off = base + PER * np.array([mx, my])
            if np.abs(off - g).max() <= 1.4 * PER / 2 + 30:
                s = ncc_at(a, b, off)
                if s is not None:
                    cands.append((s, off))
    if not cands:
        return None
    cands.sort(key=lambda c: -c[0])
    best = cands[0]
    second = cands[1][0] if len(cands) > 1 else -1
    if best[0] < 0.5 or best[0] - second < 0.1:
        return None
    return best[1], best[0]
import os
cons = []
for a in (range(0) if os.environ.get('NOPAIR') else range(n)):
    for b in range(a + 1, n):
        g = G[b] - G[a]
        if abs(g[0]) > (IX1 - IX0) - 100 or abs(g[1]) > (IY1 - IY0) - 70:
            continue
        m = pair(a, b, g)
        if m: cons.append((a, b, m[0], m[1] ** 2))
        elif os.environ.get('DEBUG') and b == a + 1:
            base = phs[a][0] - phs[b][0]
            cs = []
            for mx in range(-4, 5):
                for my in range(-4, 5):
                    off = base + PER * np.array([mx, my])
                    if np.abs(off - g).max() <= 1.4 * PER / 2 + 30:
                        s_ = ncc_at(a, b, off)
                        if s_ is not None: cs.append((round(s_, 2), (off / PPU).round().tolist()))
            cs.sort(key=lambda c: -c[0])
            print('  nopair', a, b, 'guess', (g / PPU).round().tolist(), 'chain', ((chain[b] - chain[a]) / PPU).round().tolist(), cs[:3])
def solve(cons):
    rowsA, rhs, w = [], [], []
    for a, b, off, wt in cons:
        r = np.zeros(n); r[a] = -1; r[b] = 1; rowsA.append(r); rhs.append(off); w.append(wt)
    for k in range(n):
        r = np.zeros(n); r[k] = 1
        if not np.isnan(prior[k, 0]):
            rowsA.append(r); rhs.append(prior[k]); w.append(0.02)
    for k in range(1, n):  # weak chain links keep isolated stills near their neighbours
        r = np.zeros(n); r[k] = 1; r[k - 1] = -1; rowsA.append(r); rhs.append(chain[k] - chain[k - 1]); w.append(0.002)
    A_ = np.array(rowsA); Y = np.array(rhs); W = np.sqrt(np.array(w))[:, None]
    sol, *_ = np.linalg.lstsq(A_ * W, Y * W, rcond=None)
    return sol
P = solve(cons)
for _ in range(6):
    res = [np.abs(P[b] - P[a] - off).max() for a, b, off, _ in cons]
    keep = [c for c, r in zip(cons, res) if r < 10]
    pres = np.array([np.abs(P[k] - prior[k]).max() / PPU if not np.isnan(prior[k, 0]) else 0 for k in range(n)])
    bad = pres > max(25, np.percentile(pres[pres > 0], 75) * 2) if (pres > 0).any() else pres > 1e9
    if len(keep) == len(cons) and not bad.any(): break
    for k in np.flatnonzero(bad):
        prior[k] = np.nan
    cons = keep; P = solve(cons)
print('dropped priors', int(np.isnan(prior[:, 0]).sum() - sum(1 for it in items if not it['map'])))
res = np.array([np.abs(P[b] - P[a] - off).max() for a, b, off, _ in cons]) if cons else np.zeros(1)
for k, it in enumerate(items):
    it['mosaic'] = P[k].tolist()
    it['corr'] = ((P[k] - prior[k]) / PPU).tolist() if not np.isnan(prior[k, 0]) else None
    it['score'] = 1
    place(tiles[k].astype(np.float32), P[k][0], P[k][1])
TL = np.array([TW / 2, TH / 2])
imp = np.array([(P[k] - TL + phs[k][0]) % PER for k in range(n)])
# circular mean of implied global phase
ang = imp / PER * 2 * np.pi
Phi = (np.arctan2(np.sin(ang).mean(0), np.cos(ang).mean(0)) / (2 * np.pi) * PER) % PER
snap = []
for k in range(n):
    d = (Phi - imp[k] + PER / 2) % PER - PER / 2
    snap.append(d)
    if phs[k][1] > 3.0:   # confident lattice → snap
        P[k] = P[k] + d
snap = np.array(snap) / PPU
if os.environ.get('DEBUG'):
    for k in range(n):
        print('  item', k, 'frame', items[k]['frame'], 'map', None if not items[k]['map'] else [round(v) for v in items[k]['map']], 'snap', snap[k].round(1), 'score', round(phs[k][1], 1))
print('lattice phase', Phi.round(1), 'snap |d| units: median', np.median(np.abs(snap), 0).round(1), 'max', np.abs(snap).max(0).round(1),
      'weak', sum(1 for p in phs if p[1] <= 3.0))
# rebuild the mosaic with snapped positions
acc[:] = 0; cnt[:] = 0
for k in range(n):
    items[k]['mosaic'] = P[k].tolist()
    place(tiles[k].astype(np.float32), P[k][0], P[k][1])
deg = np.zeros(n, int)
for a, b, _, _ in cons: deg[a] += 1; deg[b] += 1
print('pairs', len(cons), 'maxres', round(float(res.max()), 1), 'isolated', [k for k in range(n) if deg[k] == 0])
mos = (acc / np.maximum(cnt, 1e-6)[..., None]).astype(np.uint8)
mos[cnt < 1e-3] = 0
cv2.imwrite(f'o{Z}.png', mos)
cv2.imwrite(f'o{Z}_s.jpg', cv2.resize(mos, (1000, 1000)), [cv2.IMWRITE_JPEG_QUALITY, 85])
json.dump({'zone': [ZX, ZY], 'margin': MAR, 'ppu': PPU, 'items': items, 'W0': W0.tolist(), 'phi': Phi.tolist(), 'M': M.tolist(), 'TW': TW, 'TH': TH, 'zoom': ZOOM}, open(f'o{Z}.json', 'w'))
corr = np.array([it['corr'] for it in items if it['corr'] is not None])
print(Z, 'zoom', round(ZOOM, 3), 'zone', ZX, ZY, 'stills', len(items), 'anchored', sum(1 for it in items if it['map']),

      'corr mean', corr.mean(0).round(1) if len(corr) else None, 'corr sd', corr.std(0).round(1) if len(corr) else None)
