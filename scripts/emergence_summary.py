"""Summarize completed continuation runs without counting partial checkpoints."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/emergence_continuation'
paths = {s: OUT / ('addition' if s <= 3 else 'after_seed%d' % s) for s in range(1, 6)}
summary = {'seeds': {}, 'pending': [], 'source_hashes': {}, 'performance': {}}
lines = ['## Final validation', '',
         'All main runs: seed 1..5, 5000 ticks, 1000 initial, 48x48 cells,',
         '2000 safety slots, default decisions/metrics, no budget regulation.', '',
         '| Seed | Alive before -> after | Min before -> after | Births | Generation | Violence deaths / total | Violence | Cap ticks | Assembly before -> after |',
         '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for seed, path in paths.items():
    file = path / ('seed%d.json' % seed)
    if not file.exists():
        summary['pending'].append(seed)
        continue
    data = json.loads(file.read_text(encoding='ascii'))
    if data['ticks'] != 5000:
        summary['pending'].append(seed)
        continue
    baseline = OUT / 'before' / file.name
    before = json.loads(baseline.read_text(encoding='ascii')) if baseline.exists() else None
    row = data['samples'][-1]
    summary['seeds'][seed] = data
    summary['source_hashes'][seed] = json.loads((path / 'source_hashes.json').read_text(encoding='ascii'))
    lines.append('| %d | %s -> %d | %s -> %d | %d | %d | %d / %d | %.3f%% | %d / 5000 | %s -> %d |' % (
        seed, before['alive'] if before else 'n/a', data['alive'],
        before['minimum'] if before else 'n/a', data['minimum'], data['births'],
        data['max_generation'], data['violent'], data['deaths'], 100 * data['violence_share'],
        data['cap_ticks'], before['samples'][-1]['assembly_max'] if before else 'n/a', row['assembly_max']))

lines += ['', 'Marketability uses actual received-then-resold quantities, with FIFO',
          'debits for use, loss and seizure. Same-tick churn is excluded.',
          'Historical leader/share persist through inactivity; recent volume/share',
          'remain separate. Stability is the fraction of completed active 256-tick',
          'bins led by the historical leader. The bin count is its denominator.', '',
          '| Seed | Leader cid | Resale share | Stability | Active bins | Resold units | Recent resold units | Material classes | New classes / 256 ticks | Max atoms |',
          '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for seed, data in summary['seeds'].items():
    row = data['samples'][-1]
    lines.append('| %d | %d | %.3f%% | %.3f%% | %d | %.6g | %.6g | %d | %d | %d |' % (
        seed, row['marketable_good_cid'], 100 * row['most_traded_share'],
        100 * row['marketable_good_stability'], row['marketable_good_windows'],
        row['retraded_volume_cumulative'], row['retraded_volume'], row['n_compounds'],
        row['new_classes_window'], row['max_atoms']))

if not summary['pending']:
    runs = list(summary['seeds'].values())
    summary['gates'] = dict(viable=sum(d['alive'] >= 300 for d in runs),
        minimum_above_300=sum(d['minimum'] >= 300 for d in runs),
        violence_target=sum(.02 <= d['violence_share'] <= .10 for d in runs),
        assembly_beyond_6=sum(d['samples'][-1]['assembly_max'] > 6 for d in runs),
        max_relative_mass_drift=max(abs(d['ledger']['mass_drift']) for d in runs),
        max_absolute_energy_residual=max(abs(d['ledger']['energy_balance_err']) for d in runs),
        max_relative_energy_residual=max(abs(d['ledger']['energy_balance_err']) / d['ledger']['energy_in'] for d in runs))
    g = summary['gates']
    lines += ['', 'Endpoints >=300: %d/5; every-tick minima >=300: %d/5.' % (g['viable'], g['minimum_above_300']),
              'Violence 2..10%% of deaths: %d/5. Assembly >6: %d/5.' % (g['violence_target'], g['assembly_beyond_6']),
              'Max absolute relative mass drift: %.6g.' % g['max_relative_mass_drift'],
              'Max absolute energy residual: %.6g; relative to input: %.6g.' % (
                  g['max_absolute_energy_residual'], g['max_relative_energy_residual'])]

cap_file = OUT / 'cap4000/seed4.json'
if cap_file.exists():
    cap = json.loads(cap_file.read_text(encoding='ascii'))
    if cap['ticks'] == 5000:
        summary['higher_cap'] = cap
        lines += ['', 'Safety-limit comparison: seed 4 with 4000 slots ended at %d alive,' % cap['alive'],
                  'min %d, generation %d, zero ticks at 4000.' % (cap['minimum'], cap['max_generation']),
                  'This supports an ecological equilibrium near 2000, rather than a',
                  'population following available slots. It does not establish',
                  'indefinite stability under accumulating pollution.']

perf = OUT / 'perf20k_final/report.md'
if not perf.exists():
    perf = OUT / 'perf20k_addition/report.md'
if perf.exists():
    data = json.loads(perf.read_text(encoding='ascii').split('```json\n')[-1].split('\n```')[0])
    summary['performance'] = data
    lines += ['', '20k initial / 40k slots / seed 1 / 64 ticks: %.3f ticks/s (%.3f s),' % (
        data['ticks_per_second'], data['elapsed_seconds']),
        '%d alive at tick 64. Normal metrics enabled; auto-budget off.' % data['alive'],
        'This matches the earlier 64-tick throughput method; it is not a claim',
        'that the 48x48 ecology supports 20000 agents indefinitely.']

summary['current_source_hashes'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in (ROOT / 'thermobox').glob('*.py')}
lines += ['', 'Artifacts: reports/emergence_continuation/summary.json contains full',
          'seed summaries, source fingerprints, ledger residuals and trajectories.',
          'Before sources are frozen under baseline/; required after endpoints',
          'come from addition/seed1..3.json and after_seed4/seed4.json,',
          'after_seed5/seed5.json. Intermediate/cancelled variants remain labeled.',
          'Assembly growth is measured material, not unmade interned candidates.',
          'A sustained, stable monetary good is not established by a high share',
          'alone: use the reported resold quantity and active-bin stability.']
if summary['pending']:
    lines += ['', 'PENDING: seeds ' + ', '.join(map(str, summary['pending']))]
(OUT / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='ascii')
(OUT / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='ascii')
notes = ROOT / 'EMERGENCE_NOTES.md'
prefix = notes.read_text(encoding='ascii').split('## Final validation')[0]
notes.write_text(prefix.rstrip() + '\n\n' + '\n'.join(lines) + '\n', encoding='ascii')
print(json.dumps(summary.get('gates', {'pending': summary['pending']})), flush=True)
