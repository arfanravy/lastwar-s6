import sys, json, numpy as np, cv2
outs = []
for Z in sys.argv[1:]:
    d = json.load(open(f's{Z}.json'))
    img = np.zeros((1000, 1000, 3), np.uint8)
    order = [a for a in d['areas'] if not a['city']] + [a for a in d['areas'] if a['city']]
    for a in order:
        s = np.array(a['samples'])
        col = (60, 60, 60) if len(s) == 0 else tuple(int(v) for v in cv2.cvtColor(np.median(s, 0).reshape(1, 1, 3).astype(np.uint8), cv2.COLOR_LAB2BGR)[0, 0])
        x, y, w, h = [int(a[k]) for k in ('x', 'y', 'w', 'h')]
        cv2.rectangle(img, (x + 1, y + 1), (x + w - 2, y + h - 2), col, -1)
        if a['city']:
            cv2.rectangle(img, (x, y), (x + w, y + h), (40, 70, 110), 3)
    m = cv2.imread(f'o{Z}.png')
    ox, oy = [int(round(v)) for v in d['origin']]
    crop = cv2.resize(m[oy:oy + 2000, ox:ox + 2000], (1000, 1000))
    both = np.hstack([cv2.resize(crop, (500, 500)), cv2.resize(img, (500, 500))])
    cv2.putText(both, Z, (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    outs.append(both)
cv2.imwrite('recon.jpg', np.vstack(outs), [cv2.IMWRITE_JPEG_QUALITY, 80])
