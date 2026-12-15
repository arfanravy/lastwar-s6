"""Turn rc<zone>.json (OCR votes) into ocr/<zone>.txt overrides. usage: python3 -I merge_rc.py <zone>..."""
import os, sys, json
from collections import Counter
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(here, 'ocr'), exist_ok=True)
for Z in sys.argv[1:]:
    r = json.load(open(f'rc{Z}.json'))['result']; A = json.load(open(f's{Z}.json'))['areas']
    lines, changed = [], 0
    for j, v in r.items():
        dec = Counter({k: n for k, n in v['all'].items() if not k.split(':')[-1].startswith('?')})
        if not dec: continue
        w, c = dec.most_common(1)[0]
        T = sum(dec.values())
        if c / T < 0.6: continue
        if Z == '8153' and c < 2: continue   # 8153 placement is weaker: need two readings
        a = A[int(j)]
        if a['city']: lines.append(f"C {a['x'] + a['w'] / 2:g} {a['y'] + a['h'] / 2:g} {w}")
        else: lines.append(f"F {a['x']:g} {a['y']:g} {w}")
        changed += w != v['cur']
    open(os.path.join(here, 'ocr', f'{Z}.txt'), 'w').write('\n'.join(lines) + '\n')
    print(Z, 'ocr tiles', len(lines), 'changed vs current', changed)
