"""Add gap<zone>.json votes (unclaimed suspects re-read on many frames) to ocr/<zone>.txt and
list the suspects still unresolved. usage: python3 -I merge_gap.py <zone>..."""
import os, sys, json
from collections import Counter
here = os.path.dirname(os.path.abspath(__file__))
for Z in sys.argv[1:]:
    if not os.path.exists(f'gap{Z}.json'): continue
    g = json.load(open(f'gap{Z}.json')); A = json.load(open(f's{Z}.json'))['areas']
    lines, left, owned = [], [], 0
    for j in g['suspects']:
        v = g['votes'].get(str(j), {})
        dec = Counter({k: n for k, n in v.items() if not k.split(':')[-1].startswith('?')})
        a = A[j]
        pos = f"C {a['x'] + a['w'] / 2:g} {a['y'] + a['h'] / 2:g}" if a['city'] else f"F {a['x']:g} {a['y']:g}"
        if dec:
            w, c = dec.most_common(1)[0]
            if c / sum(dec.values()) >= 0.6 and (c >= 2 or Z != '8153'):
                lines.append(f'{pos} {w}'); owned += w != '-'; continue
        left.append(f"{pos} {a['t']}{a['lv']} votes={dict(v)}")
    with open(os.path.join(here, 'ocr', f'{Z}.txt'), 'a') as f:
        f.write('\n'.join(lines) + ('\n' if lines else ''))
    print(Z, 'suspects', len(g['suspects']), 'resolved', len(lines), 'owned', owned, 'left', len(left))
    for l in left: print('   ', l)
