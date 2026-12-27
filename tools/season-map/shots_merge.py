"""r<zone>.json (shots_place.py) → shots/<zone>.txt. Needs a clear majority; unknown tags ('?') are listed.
usage: python3 -I shots_merge.py <workdir> <rdir> <zone>..."""
import os, sys, json
from collections import Counter
here = os.path.dirname(os.path.abspath(__file__))
work, rdir = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(here, 'shots'), exist_ok=True)
# OCR misreadings seen on the Dec 2026 screenshots → real tag
ALIAS = {'Lbm': 'Lbrn', 'Lom': 'Lbrn', 'Wexa': 'Nex8', 'Nerd': 'Nex8', 'HKQU': 'HKCW', 'ROC': 'ROON', 'VNV': 'YNV', 'efff': 'offj', 'ya': 'yank'}
for Z in sys.argv[3:]:
    A = json.load(open(os.path.join(work, f's{Z}.json')))['areas']
    r = json.load(open(os.path.join(rdir, f'r{Z}.json')))[Z]['owners']
    lines, weak, unk = [], [], []
    for j, v in r.items():
        a = A[int(j)]
        allv = Counter()
        for k_, n_ in v['all'].items():
            sv_, t_ = k_.split(':') if ':' in k_ else (None, k_)
            if t_.startswith('?'):
                for pre, real in ALIAS.items():
                    if t_[1:].startswith(pre): k_ = f'{sv_}:{real}'; break
            allv[k_] += n_
        v = {'all': dict(allv)}
        dec = Counter({k: n for k, n in v['all'].items() if not k.split(':')[-1].startswith('?')})
        pos = f"C {a['x'] + a['w'] / 2:g} {a['y'] + a['h'] / 2:g}" if a['city'] else f"F {a['x']:g} {a['y']:g}"
        if not dec: unk.append((pos, v['all'])); continue
        w, n = dec.most_common(1)[0]
        if n / sum(v['all'].values()) < 0.6: weak.append((pos, v['all'])); continue
        lines.append(f'{pos} {w}')
    open(os.path.join(here, 'shots', f'{Z}.txt'), 'w').write('\n'.join(sorted(lines)) + '\n')
    print(Z, 'decided', len(lines), '/', len(A), 'weak', len(weak), 'unknown', len(unk))
    for x in weak + unk: print('   ', x)
