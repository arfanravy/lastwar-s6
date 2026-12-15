import cv2, numpy as np, json, sys
grid = [[1297,1314,1196],[1212,8153,1200],[1281,1276,1271]]
orig = {int(k): v for k, v in json.load(open('origins.json')).items()}
override = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
S = 420
out = np.zeros((3*S, 3*S, 3), np.uint8)
for r, row in enumerate(grid):
    for c, z in enumerate(row):
        m = cv2.imread(f'o{z}.png')
        o = np.array(orig[z]) + np.array(override.get(str(z), [0, 0])) * 200
        cx, cy = int(o[0] + 1000), int(o[1] + 1000)
        crop = m[cy-500:cy+500, cx-500:cx+500].copy()
        # expected WO city squares (lattice nodes around centre) + WS cell
        for dx in (-100, 100):
            for dy in (-100, 100):
                cv2.rectangle(crop, (500+dx-47, 500+dy-47), (500+dx+47, 500+dy+47), (255,255,255), 3)
        cv2.rectangle(crop, (400, 400), (600, 600), (0,0,0), 3)
        crop = cv2.resize(crop, (S, S))
        cv2.putText(crop, str(z), (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255,255,255), 2)
        out[r*S:(r+1)*S, c*S:(c+1)*S] = crop
cv2.imwrite('centers.jpg', out, [cv2.IMWRITE_JPEG_QUALITY, 82])
