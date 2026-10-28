"""Summarize completed before/after artifacts without relaxing acceptance."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_log(path):
    raw = path.read_bytes()
    return raw.decode('utf-16' if raw.startswith(bytes((255, 254))) else 'ascii')


def read_run(phase, name):
    folder = ROOT / 'reports' / ('perf_' + phase) / name
    summary = json.loads((folder / 'summary.json').read_text(encoding='ascii'))
    with (folder / 'metrics.csv').open(encoding='ascii', newline='') as stream:
        rows = list(csv.DictReader(stream))
    summary['gini'] = float(rows[-1]['gini_energy'])
    summary['classes'] = int(rows[-1]['n_compounds'])
    summary['minimum_snapshot_alive'] = min(int(row['n_alive']) for row in rows)
    summary['observed_classes'] = sum(int(row['new_classes_window']) for row in rows)
    return summary


def main():
    results = {}
    for name in ['scale_2000', 'scale_20000', 'scale_50000', 'seed1_3000', 'seed2_3000']:
        before, after = read_run('before', name), read_run('after', name)
        comparison = dict(before=before, after=after,
                          speedup=after['ticks_per_second'] / before['ticks_per_second'])
        if name.startswith('seed'):
            fields = ('alive', 'births', 'trades', 'classes', 'gini', 'observed_classes')
            comparison['exact_outcomes'] = all(before[key] == after[key] for key in fields)
            # Compare every recorded transient as well as the endpoint.
            for phase in ('before', 'after'):
                with (ROOT / 'reports' / ('perf_' + phase) / name / 'metrics.csv').open(encoding='ascii') as stream:
                    rows = list(csv.DictReader(stream))
                comparison[phase + '_trajectory'] = [
                    [row[key] for key in ('tick', 'n_alive', 'births', 'deaths_total',
                                         'n_compounds', 'gini_energy', 'new_classes_window')]
                    for row in rows]
            comparison['exact_trajectory'] = comparison['before_trajectory'] == comparison['after_trajectory']
            for key in ('alive', 'births', 'trades', 'classes', 'observed_classes', 'gini'):
                if before[key] == 0:
                    assert after[key] == 0, (name, key)
                    continue
                ratio = after[key] / before[key]
                assert 0.1 <= ratio <= 10, (name, key, ratio)
            assert after['minimum_snapshot_alive'] > 0, name
        results[name] = comparison
    assert results['scale_20000']['after']['ticks_per_second'] >= 5
    cold = json.loads((ROOT / 'reports/perf_cold.json').read_text(encoding='ascii'))
    assert cold['jit_compile_seconds'] < 30
    results['cold'] = cold
    for name in ('perf_20k_live32', 'perf_100k_probe'):
        log = read_log(ROOT / 'reports' / (name + '.txt')).strip().splitlines()
        results[name] = json.loads(log[-1])
    sources = {}
    for source in sorted((ROOT / 'thermobox').glob('*.py')):
        sources[str(source.relative_to(ROOT))] = hashlib.sha256(source.read_bytes()).hexdigest()
    results['source_sha256'] = sources
    results['test_log'] = read_log(ROOT / 'reports/perf_tests_final.txt').strip()
    (ROOT / 'reports/perf_comparison.json').write_text(json.dumps(results, indent=2) + '\n', encoding='ascii')
    for name, result in results.items():
        if 'speedup' in result:
            print(name, 'speedup=%.3f' % result['speedup'],
                  'exact=' + str(result.get('exact_outcomes', True)),
                  'trajectory=' + str(result.get('exact_trajectory', True)))


if __name__ == '__main__':
    main()
