"""Audit how raw OCR tags were matched: per matched alliance, the raw spellings and how often they occur.
A raw spelling that repeats but never equals the matched tag may be a NEW alliance snapped to a similar one.
usage: python3 -I shots_tags.py <detdir> [min_count]"""
import os, re, sys, json
from collections import Counter, defaultdict
here = os.path.dirname(os.path.abspath(__file__))
det = sys.argv[1]; MIN = int(sys.argv[2]) if len(sys.argv) > 2 else 2
sys.argv = ['shots_place.py', det, '.', '/dev/null']
__file__ = os.path.join(here, 'shots_place.py')
src = open(__file__).read()
exec(src[:src.index('def load(Z):')])
raw = defaultdict(Counter); where = {}
for fn in sorted(os.listdir(det)):
    for x, y, w, kind, rib, text, *_ in json.load(open(os.path.join(det, fn))):
        if rib == 'grey' or '[' not in text or ']' not in text: continue
        t = text[text.find('[') + 1:text.find(']')].strip()
        o = owner(text, rib, fn[:4])
        if o is None or not t: continue
        raw[o][t] += 1; where.setdefault((o, t), (fn[:-5], int(x), y))
for o in sorted(raw):
    tag = o.split(':')[1]; exact = raw[o].get(tag, 0)
    odd = [(t, n) for t, n in raw[o].most_common() if t != tag and n >= MIN]
    if o.split(':')[1].startswith('?') or exact == 0 or any(n > exact for _, n in odd):
        print(o, 'exact', exact, 'other', [(t, n, where[(o, t)]) for t, n in raw[o].most_common(4) if t != tag])
