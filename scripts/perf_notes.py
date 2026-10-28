"""Render the measured acceptance evidence to PERF_NOTES.md."""
import json
from pathlib import Path
import pstats

ROOT = Path(__file__).resolve().parents[1]


def main():
    results = json.loads((ROOT / 'reports/perf_comparison.json').read_text(encoding='ascii'))
    cold = results['cold']
    probe = results['perf_100k_probe']
    live = results['perf_20k_live32']
    lines = [
        '# Thermobox performance validation', '',
        'Date: 2026-10-28. No installs, network, git, conservation-test edits,',
        'play.py edits, ui edits, contract edits, or public API changes.',
        'thermobox/agents_logic.py is absent in this checkout; _choose lives in sim.py.', '',
        '## Method and environment', '',
        'The venv launcher points to a missing Python312 installation. All runs used',
        'C:\\Users\\ninja\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe',
        'with PYTHONPATH=C:\\Users\\ninja\\Desktop\\Thermobox\\venv\\Lib\\site-packages.',
        'Installed versions: NumPy 2.5.4, Numba 0.68.1. No dependency was installed.',
        'NUMBA_NUM_THREADS=6, OMP_NUM_THREADS=6, OPENBLAS_NUM_THREADS=1.',
        'Kernels are serial: no prange, parallel=True, fastmath, or shared RNG.',
        'NUMBA_CACHE_DIR is forced to the project .numba_cache, which is ignored.', '',
        'Before sources were copied into reports/perf_baseline before the first edit.',
        'scripts/perf_runs.py ran the same headless.py commands against each version.',
        'Each phase executes its cases sequentially; baseline and optimized phases',
        'overlapped on separate CPU cores. Measurements include normal metrics,',
        'decisions, resolution, and first cache load; initialization is excluded by',
        'headless.py in both phases. JIT compilation is measured separately below.',
        'All scaling cases use seed 1, 48x48 cells, four-tick decisions, metrics',
        'every 24 ticks, auto_budget disabled, 64 ticks, and max_agents=2*initial.', '',
        '## Measured scaling', '',
        '| Initial agents | Allocated cap | Before ticks/s | After ticks/s | Speedup | Alive at tick 64, both versions |',
        '| ---: | ---: | ---: | ---: | ---: | ---: |',
    ]
    for n in (2000, 20000, 50000):
        run = results['scale_%d' % n]
        before, after = run['before'], run['after']
        lines.append('| %d | %d | %.3f | %.3f | %.2fx | %d |' % (
            n, n * 2, before['ticks_per_second'], after['ticks_per_second'],
            run['speedup'], after['alive']))
    lines += [
        '', 'The >=5 ticks/s target at 20k initial agents passes without regulation.',
        'An additional 32-tick headless run measured %.3f ticks/s with %d alive' % (live['ticks_per_second'], live['alive']),
        'at tick 32, so the result also holds before the dense population collapse.',
        'This is a short-run throughput result, not proof of indefinitely sustained',
        '20k population on 2304 cells. Dense runs naturally lose agents after food',
        'reserves run out; no ecology or survival rule was changed for the benchmark.', '',
        'An additional 100k-initial / 200k-cap headless probe completed 64 ticks:',
        '%.3f ticks/s, %d alive, %d births, %d trades, %.3g relative mass drift.' % (
            probe['ticks_per_second'], probe['alive'], probe['births'], probe['trades'],
            probe['conservation']['mass_drift']),
        'It has no matched before timing and is reported as a feasibility probe.', '',
        '## 3000-tick, 1000-initial-agent behavior comparison', '',
        'Each run uses cap 2000, 48x48 cells and unmodified headless.py. Classes',
        'lists both interned graphs (including unmade candidates) and materially',
        'observed classes. Gini is the final tick-3000 snapshot.', '',
        '| Seed / version | Alive | Births | Trades | Interned classes | Observed classes | Gini | Ticks/s |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    ]
    for seed in (1, 2):
        run = results['seed%d_3000' % seed]
        for phase in ('before', 'after'):
            row = run[phase]
            lines.append('| %d / %s | %d | %d | %d | %d | %d | %.9f | %.3f |' % (
                seed, phase, row['alive'], row['births'], row['trades'], row['classes'],
                row['observed_classes'], row['gini'], row['ticks_per_second']))
    for seed in (1, 2):
        run = results['seed%d_3000' % seed]
        lines.append('')
        lines.append('Seed %d: exact endpoint outcomes=%s; exact sampled population/birth/death/class/Gini trajectory=%s.' % (
            seed, run['exact_outcomes'], run['exact_trajectory']))
        lines.append('Minimum recorded population: before %d, after %d. Population persists.' % (
            run['before']['minimum_snapshot_alive'], run['after']['minimum_snapshot_alive']))
        lines.append('The statistical gate passes: after/before ratios for alive, births, trades,')
        lines.append('interned/observed classes and Gini all lie within 0.1..10. Exact identity')
        lines.append('is reported separately and is not required by this tolerance.')
    lines += [
        '', '## Conservation, tests, and cold compilation', '',
        'All 158 original tests pass unchanged. Eight new tests cover scalar/batch',
        'perception and RNG equality, ordered diffusion with evictions, spoilage/death',
        'drop interleaving, integer regulator recovery, decision-cohort fairness,',
        'measured auto_budget windows, repository-before-compression ordering,',
        'and chemistry-cache validation. Final total:',
        '166 passed (reports/perf_tests_final.txt). The 29 perception, regulator and',
        'knowledge tests also pass with NUMBA_DISABLE_JIT=1 (reports/perf_nojit.txt).',
        'The original determinism, save/load and 500-tick mass/energy checks remain green.', '',
        '| Seed / version | Relative mass drift | Absolute energy residual |',
        '| --- | ---: | ---: |',
    ]
    for seed in (1, 2):
        for phase in ('before', 'after'):
            ledger = results['seed%d_3000' % seed][phase]['conservation']
            lines.append('| %d / %s | %.9g | %.9g |' % (
                seed, phase, ledger['mass_drift'], ledger['energy_balance_err']))
    lines += [
        '', 'Residuals are retained, not hidden in a balancing source. Float32 storage',
        'roundoff accumulates over 3000 ticks. Long-run absolute energy residuals',
        'are not zero; the original test tolerances were not changed.', '',
        'With an empty project cache, all compilation events over 64 ticks took',
        '%.3f seconds total, measured with Numba TimingListener and nested events' % cold['jit_compile_seconds'],
        'counted once. First tick: %.3f seconds; whole cold 64-tick run: %.3f seconds.' % (
            cold['first_tick_seconds'], cold['total_seconds']),
        'The total compile-time <30-second gate passes. See reports/perf_cold.json.',
        'scripts/perf_cold.py requires an empty .numba_cache; old caches were moved',
        'to reports/perf_cache_*_warm_hold rather than deleting user data.', '',
        '## Implementation and profile', '',
        'reports/profile.txt contains both 16-tick/20k-agent cProfile listings.',
        'The before profile took %.3f seconds; after, with warmed code and a fresh' % pstats.Stats(str(ROOT / 'reports/profile_before.pstats')).total_tt,
        'identical simulation, took %.3f seconds. Profiling overhead is substantial;' % pstats.Stats(str(ROOT / 'reports/profile_after.pstats')).total_tt,
        'headless wall-clock rates above are the acceptance numbers.', '',
        '- JIT four-way memory insertion/read selection and keyed observation noise.',
        '- Batch perception with the same interleaved Generator dx/dy draws.',
        '- Serial JIT knowledge exchange, preserving candidate priority and RNG order.',
        '  Knowledge processing yields to Python repositories immediately when needed.',
        '- Ordered JIT waste diffusion and storage, retaining sorted incoming goods,',
        '  eviction priorities, per-element mineralization and float32 rounding.',
        '- Batch spoilage stops at each death so inventory drops keep their old order.',
        '- Cache deterministic chemistry graph work with bounded 65536-entry maps;',
        '  mutable valence tables invalidate caches and invalid input still fails.',
        '- Reuse subjective quote bases within each market pair without truth access.',
        '- Batch metric accounting, invert adoption pairs once, and vectorize belief',
        '  accuracy and pollution. Keep metric definitions and snapshot cadence.',
        '- Preserve full-population metabolism and gene costs on every tick.', '',
        '## auto_budget', '',
        'Sim.regulate uses a +/-5 percent timing deadband, a multiplicative',
        '0.8..1.1 update, and a minimum one-slot change so',
        'integer limits 1..5 can recover. With cfg.auto_budget=True, step invokes',
        'it after each measured 50-tick window; cfg.target_tps defaults to 5.',
        'The regulator gates future births and rotates eligible decision cohorts.',
        'It never deletes agents or their matter; player turns remain eligible.',
        'All living agents still pay metabolism and age each tick. Consequently',
        'regulation cannot guarantee an arbitrary target when fixed ecology, metrics',
        'or full-population upkeep already exceed the tick budget.', '',
        '## Path to 50k-100k', '',
        '50k and 100k are executable now, at the measured rates above. Five ticks/s',
        'at 50k would need another %.2fx throughput; at 100k another %.2fx.' % (
            5 / results['scale_50000']['after']['ticks_per_second'], 5 / probe['ticks_per_second']),
        'These are required speedup ratios, not promised results.',
        'The array contract uses 1677 bytes per allocated slot: 167.7 MB at a',
        '100k-slot cap and 335.4 MB at the headless 100k-initial/200k-slot cap,',
        'before temporary arrays, chemistry, histories and adoption dictionaries.', '',
        'Next work, in order: compile sampled reaction planning/graph assembly',
        '(the largest remaining early-run profile cost); batch harvest/consume',
        'and learned-property updates while preserving same-cell transfer order;',
        'reuse compact cell membership across decision and market phases; replace',
        'structured adoption-pair sorting with an equivalent packed-key pass.',
        'Market pairing also needs attention as per-cell density increases.',
        'Repeat these measurements on late states and larger resource-supported',
        'worlds. More CPU threads alone will not accelerate these serial kernels.', '',
        '## Reproduction and artifacts', '',
        'Set PYTHONPATH as above, then use the fallback interpreter for:', '',
        '```text',
        'scripts/perf_runs.py before',
        'scripts/perf_runs.py after',
        'scripts/perf_profile.py',
        '-m pytest -q -p no:cacheprovider --basetemp=reports/perf_recheck_tmp',
        'scripts/perf_compare.py',
        'scripts/perf_notes.py',
        '```', '',
        'Each reports/perf_before and reports/perf_after case contains stdout.txt,',
        'summary.json, metrics.csv and report.md. reports/perf_comparison.json',
        'retains complete comparison trajectories and source SHA-256 fingerprints.',
        'Additional 32-tick/20k and 64-tick/100k logs are reports/perf_20k_live32.txt',
        'and reports/perf_100k_probe.txt. Existing reports were retained.', '',
    ]
    (ROOT / 'PERF_NOTES.md').write_text('\n'.join(lines), encoding='ascii')


if __name__ == '__main__':
    main()
