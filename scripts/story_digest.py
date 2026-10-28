"""Compact digest of an events JSONL for story mining (facts only)."""
import json, sys, collections
ev = [json.loads(l) for l in open(sys.argv[1])]
snap = [e for e in ev if e['type'] == 'SNAPSHOT']
ev = [e for e in ev if e['type'] != 'SNAPSHOT']
print('SNAPSHOTS (tick alive compounds max_assembly):')
for s in snap: print(' ', s['tick'], s['alive'], s['compounds'], s['max_assembly'])
born, died, parent = {}, {}, {}
for e in ev:
    if e['type'] == 'birth': born[e['agent']] = e['tick']; parent[e['agent']] = e['detail']['parent']
    if e['type'] == 'death': died[e['agent']] = (e['tick'], e['detail'].get('cause'))
kids = collections.Counter(parent.values())
print('\nMOST PROLIFIC PARENTS (agent id: children):', kids.most_common(8))
def descendants(root):
    ch = collections.defaultdict(list)
    for c, p in parent.items(): ch[p].append(c)
    n, st = 0, [root]
    while st:
        x = st.pop(); n += len(ch[x]); st += ch[x]
    return n
print('DYNASTY SIZES (root: total descendants):', [(r, descendants(r)) for r, _ in kids.most_common(5)])
life = [(died[a][0] - born[a], a, died[a][1]) for a in died if a in born]
life.sort(reverse=True)
print('\nLONGEST LIVES (ticks, agent, cause):', life[:8])
print('SHORTEST LIVES:', life[-5:])
causes = collections.Counter(d[1] for d in died.values())
print('DEATH CAUSES:', causes.most_common())
seize = [e['detail'] for e in ev if e['type'] == 'seize']
oc = collections.Counter(s['outcome'] for s in seize)
print('\nSEIZE OUTCOMES:', oc.most_common())
pairs = collections.Counter((s['attacker'], s['victim']) for s in seize)
print('REPEAT SEIZE PAIRS (attacker,victim: n):', pairs.most_common(8))
att = collections.Counter(s['attacker'] for s in seize)
print('TOP ATTACKERS (id: n):', att.most_common(8))
vic = collections.Counter(s['victim'] for s in seize)
print('MOST ROBBED (id: n):', vic.most_common(8))
loot = sorted(((sum(s['loot'].values()), s) for s in seize if s['loot']), key=lambda x: -x[0])[:5]
print('BIGGEST LOOTS:', [(round(v, 1), s['attacker'], s['victim'], s['cell']) for v, s in loot])
cells = collections.Counter(s['cell'] for s in seize)
print('SEIZURE HOTSPOT CELLS (cell index: n):', cells.most_common(5))
reactors = collections.Counter(e['agent'] for e in ev if e['type'] in ('react', 'explore'))
print('\nTOP EXPERIMENTERS (agent: reactions+explores):', reactors.most_common(8))
cat = collections.Counter(e['detail'].get('catalyst') for e in ev if e['type'] in ('react', 'explore') and e['detail'].get('catalyst') is not None)
print('CATALYSTS USED (cid: n):', cat.most_common(6))
rx = collections.Counter(e['detail'].get('reaction') for e in ev if e['type'] == 'react')
print('MOST REPEATED REACTION IDS:', rx.most_common(5))
# per-1000-tick timeline of violence vs births vs deaths
tl = collections.defaultdict(lambda: collections.Counter())
for e in ev: tl[e['tick'] // 500][e['type']] += 1
print('\nTIMELINE per 500 ticks:')
for k in sorted(tl): print(' ', k * 500, dict(tl[k]))
# first-seize-then-death streaks: agents robbed >=5 times who died by violence
robbed_dead = [(a, n) for a, n in vic.most_common(30) if a in died and died[a][1] == 'violence'][:5]
print('\nROBBED REPEATEDLY AND KILLED:', robbed_dead)
killers = [e for e in ev if e['type'] == 'death' and e['detail'].get('cause') == 'violence']
print('VIOLENT DEATHS TOTAL:', len(killers), 'first at tick', killers[0]['tick'] if killers else None)
