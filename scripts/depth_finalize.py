"""Summarize depth evidence without mistaking a checkpoint for an endpoint."""
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports' / 'depth'


def read_log(path):
    data = path.read_bytes()
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):
        return data.decode('utf-16')
    if b'\0' in data[:256]:
        return data.decode('utf-16-le')
    return data.decode('utf-8-sig')


def summarize(d):
    row = d['samples'][-1]
    graphs = d['graphs']
    def total(flow):
        return sum(q for c,q in d['flows'][flow].items() if graphs.get(c,{}).get('atoms',0)>=3)
    agent_products = [graphs[c] for c in d['flows']['produced'] if c in graphs]
    return dict(ticks=d['ticks'], complete=d['ticks']==5000, alive=d['alive'], minimum=d['minimum'],
        assembly_max=row['assembly_max'], n_compounds=row['n_compounds'], interned=row['interned'],
        violence_percent=100*d['violence'], deaths=d['deaths'], causes=d['causes'],
        ledger=d['ledger'], diagnostic_tps=d['tps'],
        reaction_success=row['reactions'], reaction_attempts=row['attempts'],
        reactions_per_tick=row['reactions']/d['ticks'], attempts_per_tick=row['attempts']/d['ticks'],
        intermediate_food_units=total('consumed'), intermediate_emitted_units=total('emitted'),
        intermediate_live_spoil_units=total('spoil_live'),
        intermediate_reaction_input_events=total('reaction_inputs'), intermediate_production_events=total('produced'),
        max_agent_product_assembly=max((g['assembly'] for g in agent_products),default=0),
        holders_ge3=row['holdings']['agents_ge3'], holders_ge7=row['holdings']['agents_ge7'],
        recipe_holders=row['holdings']['recipe_holders'],
        recovered_units=sum(d['flows'].get('recovered',{}).values()),
        catalyzed_reactions=sum(d['flows'].get('catalyzed',{}).values()),
        chemical_fuel_units=sum(d.get('work_by_good',{}).values()))


result = dict(protocol=dict(ticks=5000,initial_agents=1000,width=48,height=48,max_agents=2000,
    mass_gate='absolute relative drift < 1e-3', violence_gate='2..10 percent of deaths',
    caveats=['Observed compounds only; interned proposals are separate.',
        'Reaction input/output counts are events, food/emission/spoilage are molecule units.',
        'Live spoilage excludes deaths; emissions exclude compiled spoilage.',
        'Safety limit can restrict births; this does not establish an uncapped equilibrium.',
        'Diagnostic tps includes passive tracing and is not a performance acceptance result.']),seeds={})
for seed in (1,2,3):
    result['seeds'][str(seed)] = {}
    for label,folder in (('before','before'),('after','final_after')):
        path = OUT/folder/('seed%d.json'%seed)
        if path.exists():
            result['seeds'][str(seed)][label] = summarize(json.loads(path.read_text()))
result['source_hashes'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'thermobox').glob('*.py')}
player = OUT/'player_final.json'
if player.exists():
    result['player'] = [dict(seed=d['seed'],lifetime=d['lifetime'],censored=d['censored']) for d in json.loads(player.read_text())]
timings = []
for path in sorted(OUT.glob('perf_acceptance*.log')):
    rows = [json.loads(line) for line in read_log(path).splitlines() if line.startswith('{')]
    if rows:
        timings.append(dict(log=path.name,**rows[-1]))
result['performance'] = dict(runs=timings,complete=len(timings)==3,
    median_tps=statistics.median(d['ticks_per_second'] for d in timings) if timings else None,
    gate_tps=5.,protocol='20000 initial, 40000 slots, seed 1, 64 ticks; normal metrics; initialization excluded')
golden,new = OUT/'final_after'/'seed3.json', OUT/'trade_trace'/'seed3.json'
if golden.exists() and new.exists():
    a,b = json.loads(golden.read_text()),json.loads(new.read_text())
    result['optimized_equivalence'] = dict(seed=3,ticks=b['ticks'],samples_equal=a['samples']==b['samples'],
        ledger_equal=a['ledger']==b['ledger'])
tests = OUT/'acceptance_last.log'
if tests.exists():
    result['tests'] = [line for line in read_log(tests).splitlines() if line.strip()][-1]
endpoints = [v['after'] for v in result['seeds'].values() if 'after' in v and v['after']['complete']]
result['gates'] = dict(completed=len(endpoints),depth=sum(d['assembly_max']>=8 for d in endpoints),
    survival=sum(d['alive']>=300 for d in endpoints),
    violence=sum(2<=d['violence_percent']<=10 for d in endpoints),
    mass=sum(abs(d['ledger']['mass_drift'])<1e-3 for d in endpoints),
    speed=(result['performance']['complete'] and result['performance']['median_tps']>=5.))
(OUT/'summary.json').write_text(json.dumps(result,indent=2),encoding='ascii')
for seed,rows in result['seeds'].items():
    for label,d in rows.items():
        print('%s seed=%s ticks=%d asm=%d classes=%d alive=%d violence=%.3f%% relative_drift=%.3g reactions/tick=%.3f holders=%d/%d agent_asm=%d cat=%d fuel=%.6g' % (
            label,seed,d['ticks'],d['assembly_max'],d['n_compounds'],d['alive'],d['violence_percent'],
            d['ledger']['mass_drift'],d['reactions_per_tick'],d['holders_ge3'],d['holders_ge7'],
            d['max_agent_product_assembly'],d['catalyzed_reactions'],d['chemical_fuel_units']))
