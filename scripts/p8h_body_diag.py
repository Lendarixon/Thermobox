"""Why do organisms in the consistent default world starve? (p8h) Actions, intakes, energy, food stock."""
import sys, json
from collections import Counter
import numpy as np
import play
from thermobox.contracts import A_IDLE
ticks = int(sys.argv[2]) if len(sys.argv) > 2 else 200
args = play.build_parser().parse_args(['--seed', sys.argv[1] if len(sys.argv) > 1 else '1'])
g = play.build_game(args)
s = g.sim
names = ['idle','move','harvest','react','offer','accept','store','consume','seize','tell','explore','rest','imitate','mate','invest']
print('agents', int(s.a['alive'].sum()), 'food', s.food_cid, 'base_metab', s.cfg.base_metab, 'thermo', s.thermodynamics)
E0 = s.a['energy'][s.a['alive']].mean()
prev = s.action_counts.copy()
for t in range(1, ticks + 1):
    s.step()
    if t % 25 == 0:
        al = s.a['alive']
        ev = Counter(e['type'] for e in s.events if e['tick'] > t - 25)
        acts = s.action_counts - prev; prev = s.action_counts.copy()
        bio = float(s.eco.bio[:, 0].sum())
        print(t, 'alive', int(al.sum()), 'E', round(float(s.a['energy'][al].mean()), 3) if al.any() else 0,
              'bio', round(bio, 1), 'acts', {names[k]: int(v) for k, v in enumerate(acts) if v},
              'events', dict(ev))
