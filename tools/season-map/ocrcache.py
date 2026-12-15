"""OCR every label in every frame (6 fps) of a warzone video and cache the raw detections.
usage: python3 -I ocrcache.py <zone>  (in work/) → det<zone>.json {frame30: [[x, y, w, kind, rib, text], ...]}"""
import os, sys, json, subprocess
import cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr
from ocr import detect
d_ = json.load(open('/home/user/lastwar-s6/src/data/season-map.json'))
ocr.KNOWN_TAGS = {a['tag'] for a in d_['alliances']}
Z = sys.argv[1]
video = os.path.join(os.environ.get('VIDEOS', '../drive'), f'{Z}.mp4')
tmp = f'oc{Z}'
os.makedirs(tmp, exist_ok=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', video, '-vf', 'fps=6', '-q:v', '2', f'{tmp}/%05d.jpg'], check=True)
out = {}
for fn in sorted(os.listdir(tmp)):
    k = int(fn[:5]) - 1
    im = cv2.imread(f'{tmp}/{fn}')
    out[str(k * 5)] = [[round(d['x'], 1), int(d['y']), int(d['w']), d['kind'], d['rib'], d['text']] for d in detect(im) if 40 < d['y'] < 1040]
    os.remove(f'{tmp}/{fn}')
os.rmdir(tmp)
json.dump(out, open(f'det{Z}.json', 'w'))
print(Z, 'frames', len(out), 'labels', sum(len(v) for v in out.values()))
