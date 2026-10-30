"""Long-run causes in the default world (p8h): deaths by cause, mean body/birth per element, element intakes."""
import sys, json
from collections import Counter
import numpy as np, play
seed, ticks = int(sys.argv[1]), int(sys.argv[2])
g = play.build_game(play.build_parser().parse_args(['--seed', str(seed)])); s = g.sim
sym = s.chem.element_symbols; n = len(sym)
for t in range(1, ticks + 1):
    s.step()
    if t % 250 == 0:
        al = np.flatnonzero(s.a['alive'])
        r = (s.a['body'][al][:, :n] / np.maximum(s.a['body_birth'][al][:, :n], 1e-30)).mean(axis=0) if len(al) else np.zeros(n)
        causes = Counter(e.get('cause') for e in s.events if e['type'] == 'death')
        intakes = Counter(sym[e['detail']['cid']] if isinstance(e.get('detail'), dict) and isinstance(e['detail'].get('cid'), int) and e['detail']['cid'] < n else 'compound'
                          for e in s.events if e['type'] == 'body_intake')
        print(json.dumps(dict(t=t, alive=len(al), causes=dict(causes), body_ratio={sym[k]: round(float(r[k]), 3) for k in range(n) if s.a['body_birth'][al[0] if len(al) else 0][k] > 0},
                              intakes_window=dict(intakes))), flush=True)
