# Thermobox performance validation

Date: 2026-10-28. No installs, network, git, conservation-test edits,
play.py edits, ui edits, contract edits, or public API changes.
thermobox/agents_logic.py is absent in this checkout; _choose lives in sim.py.

## Method and environment

The venv launcher points to a missing Python312 installation. All runs used
C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
with PYTHONPATH=C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages.
Installed versions: NumPy 2.5.4, Numba 0.68.1. No dependency was installed.
NUMBA_NUM_THREADS=6, OMP_NUM_THREADS=6, OPENBLAS_NUM_THREADS=1.
Kernels are serial: no prange, parallel=True, fastmath, or shared RNG.
NUMBA_CACHE_DIR is forced to the project .numba_cache, which is ignored.

Before sources were copied into reports/perf_baseline before the first edit.
scripts/perf_runs.py ran the same headless.py commands against each version.
Each phase executes its cases sequentially; baseline and optimized phases
overlapped on separate CPU cores. Measurements include normal metrics,
decisions, resolution, and first cache load; initialization is excluded by
headless.py in both phases. JIT compilation is measured separately below.
All scaling cases use seed 1, 48x48 cells, four-tick decisions, metrics
every 24 ticks, auto_budget disabled, 64 ticks, and max_agents=2*initial.

## Measured scaling

| Initial agents | Allocated cap | Before ticks/s | After ticks/s | Speedup | Alive at tick 64, both versions |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2000 | 4000 | 4.878 | 30.624 | 6.28x | 2346 |
| 20000 | 40000 | 0.806 | 5.922 | 7.35x | 12325 |
| 50000 | 100000 | 0.321 | 2.267 | 7.06x | 25795 |

The >=5 ticks/s target at 20k initial agents passes without regulation.
An additional 32-tick headless run measured 5.419 ticks/s with 20138 alive
at tick 32, so the result also holds before the dense population collapse.
This is a short-run throughput result, not proof of indefinitely sustained
20k population on 2304 cells. Dense runs naturally lose agents after food
reserves run out; no ecology or survival rule was changed for the benchmark.

An additional 100k-initial / 200k-cap headless probe completed 64 ticks:
1.054 ticks/s, 48874 alive, 1020 births, 26359 trades, 1.82e-10 relative mass drift.
It has no matched before timing and is reported as a feasibility probe.

## 3000-tick, 1000-initial-agent behavior comparison

Each run uses cap 2000, 48x48 cells and unmodified headless.py. Classes
lists both interned graphs (including unmade candidates) and materially
observed classes. Gini is the final tick-3000 snapshot.

| Seed / version | Alive | Births | Trades | Interned classes | Observed classes | Gini | Ticks/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 / before | 2000 | 7872 | 10209 | 1265 | 145 | 0.167768780 | 3.075 |
| 1 / after | 2000 | 7872 | 10209 | 1265 | 145 | 0.167768780 | 27.834 |
| 2 / before | 1997 | 8334 | 6898 | 1154 | 169 | 0.227738950 | 2.975 |
| 2 / after | 2000 | 8253 | 6542 | 1137 | 174 | 0.227903795 | 25.899 |

Seed 1: exact endpoint outcomes=True; exact sampled population/birth/death/class/Gini trajectory=True.
Minimum recorded population: before 1000, after 1000. Population persists.
The statistical gate passes: after/before ratios for alive, births, trades,
interned/observed classes and Gini all lie within 0.1..10. Exact identity
is reported separately and is not required by this tolerance.

Seed 2: exact endpoint outcomes=False; exact sampled population/birth/death/class/Gini trajectory=False.
Minimum recorded population: before 1000, after 1000. Population persists.
The statistical gate passes: after/before ratios for alive, births, trades,
interned/observed classes and Gini all lie within 0.1..10. Exact identity
is reported separately and is not required by this tolerance.

## Conservation, tests, and cold compilation

All 158 original tests pass unchanged. Eight new tests cover scalar/batch
perception and RNG equality, ordered diffusion with evictions, spoilage/death
drop interleaving, integer regulator recovery, decision-cohort fairness,
measured auto_budget windows, repository-before-compression ordering,
and chemistry-cache validation. Final total:
166 passed (reports/perf_tests_final.txt). The 29 perception, regulator and
knowledge tests also pass with NUMBA_DISABLE_JIT=1 (reports/perf_nojit.txt).
The original determinism, save/load and 500-tick mass/energy checks remain green.

| Seed / version | Relative mass drift | Absolute energy residual |
| --- | ---: | ---: |
| 1 / before | -7.69520506e-07 | 1.38153236 |
| 1 / after | -7.69520506e-07 | 1.381514 |
| 2 / before | -7.20613517e-07 | -1.44642704 |
| 2 / after | -7.05343346e-07 | -1.47125683 |

Residuals are retained, not hidden in a balancing source. Float32 storage
roundoff accumulates over 3000 ticks. Long-run absolute energy residuals
are not zero; the original test tolerances were not changed.

With an empty project cache, all compilation events over 64 ticks took
9.156 seconds total, measured with Numba TimingListener and nested events
counted once. First tick: 9.342 seconds; whole cold 64-tick run: 20.049 seconds.
The total compile-time <30-second gate passes. See reports/perf_cold.json.
scripts/perf_cold.py requires an empty .numba_cache; old caches were moved
to reports/perf_cache_*_warm_hold rather than deleting user data.

## Implementation and profile

reports/profile.txt contains both 16-tick/20k-agent cProfile listings.
The before profile took 28.205 seconds; after, with warmed code and a fresh
identical simulation, took 4.382 seconds. Profiling overhead is substantial;
headless wall-clock rates above are the acceptance numbers.

- JIT four-way memory insertion/read selection and keyed observation noise.
- Batch perception with the same interleaved Generator dx/dy draws.
- Serial JIT knowledge exchange, preserving candidate priority and RNG order.
  Knowledge processing yields to Python repositories immediately when needed.
- Ordered JIT waste diffusion and storage, retaining sorted incoming goods,
  eviction priorities, per-element mineralization and float32 rounding.
- Batch spoilage stops at each death so inventory drops keep their old order.
- Cache deterministic chemistry graph work with bounded 65536-entry maps;
  mutable valence tables invalidate caches and invalid input still fails.
- Reuse subjective quote bases within each market pair without truth access.
- Batch metric accounting, invert adoption pairs once, and vectorize belief
  accuracy and pollution. Keep metric definitions and snapshot cadence.
- Preserve full-population metabolism and gene costs on every tick.

## auto_budget

Sim.regulate uses a +/-5 percent timing deadband, a multiplicative
0.8..1.1 update, and a minimum one-slot change so
integer limits 1..5 can recover. With cfg.auto_budget=True, step invokes
it after each measured 50-tick window; cfg.target_tps defaults to 5.
The regulator gates future births and rotates eligible decision cohorts.
It never deletes agents or their matter; player turns remain eligible.
All living agents still pay metabolism and age each tick. Consequently
regulation cannot guarantee an arbitrary target when fixed ecology, metrics
or full-population upkeep already exceed the tick budget.

## Path to 50k-100k

50k and 100k are executable now, at the measured rates above. Five ticks/s
at 50k would need another 2.21x throughput; at 100k another 4.75x.
These are required speedup ratios, not promised results.
The array contract uses 1677 bytes per allocated slot: 167.7 MB at a
100k-slot cap and 335.4 MB at the headless 100k-initial/200k-slot cap,
before temporary arrays, chemistry, histories and adoption dictionaries.

Next work, in order: compile sampled reaction planning/graph assembly
(the largest remaining early-run profile cost); batch harvest/consume
and learned-property updates while preserving same-cell transfer order;
reuse compact cell membership across decision and market phases; replace
structured adoption-pair sorting with an equivalent packed-key pass.
Market pairing also needs attention as per-cell density increases.
Repeat these measurements on late states and larger resource-supported
worlds. More CPU threads alone will not accelerate these serial kernels.

## Reproduction and artifacts

Set PYTHONPATH as above, then use the fallback interpreter for:

```text
scripts/perf_runs.py before
scripts/perf_runs.py after
scripts/perf_profile.py
-m pytest -q -p no:cacheprovider --basetemp=reports/perf_recheck_tmp
scripts/perf_compare.py
scripts/perf_notes.py
```

Each reports/perf_before and reports/perf_after case contains stdout.txt,
summary.json, metrics.csv and report.md. reports/perf_comparison.json
retains complete comparison trajectories and source SHA-256 fingerprints.
Additional 32-tick/20k and 64-tick/100k logs are reports/perf_20k_live32.txt
and reports/perf_100k_probe.txt. Existing reports were retained.

## Emergence continuation remeasurement (2026-10-28)

After the viability/provenance/chemical-rule changes, the final independent
headless.py --ticks 64 --agents 20000 --seed 1 measured 5.139422 ticks/s in
12.452762 s. Same 48x48 / cap 40000 / normal metrics / auto-budget off method.
Tick 32: 19935 alive, cumulative 5.158 ticks/s; tick 64: 11712 alive.
This is throughput, not evidence that 2304 cells support 20000 indefinitely.
Environment: requested cached-runtime fallback, project site-packages,
NUMBA_CACHE_DIR inside project, NUMBA_NUM_THREADS=6, OMP_NUM_THREADS=6,
OPENBLAS_NUM_THREADS=1. All own validation jobs had finished before this run.

A 4.468-tps initial pilot motivated cached scalar reaction thermodynamics,
compiled market-value aggregation, indexed receipt cleanup on death and
batched repository payments. No RNG draws or physical payments were removed.
Focused equivalence/provenance tests pass, and the complete suite is now
189 passed (22.47 s); nine focused tests also pass with JIT disabled.
Evidence: reports/emergence_continuation/perf20k_final/metrics.csv and
report.md, perf20k_final.log, tests_final.log and tests_nojit.log.

## Polish verification (2026-10-28)

Background headless.py --ticks 2000 --agents 20000 --seed 1 completed in
78.095190 s: 25.609772 ticks/s, alive 1649, births 4230, deaths 22581,
violent 421 (1.864399%), chemistry_plateau=false. NUMBA_NUM_THREADS=6,
normal metrics, 48x48, 40000 slots, auto-budget off, cached Python fallback.
This long-run average benefits from severe early population decline: tick
100 had only 200 alive (5.590 cumulative ticks/s), tick 200 had 70 alive.
It does not supersede the isolated 20k/64 dense-population throughput probe
as a measure of performance with 20000 living agents. Absolute mass residual
is -2.378838174 (relative -2.52924745e-7); energy residual +0.002060256.
Evidence: reports/long_20k/report.md and metrics.csv; long_20k_stdout.log.

SDL dummy UI stress (real Sim update + drawing, speed 5, 8 warmup + 120
measured unpaced frames) at 300/1000/1500/3000/5000/20000 initial measured
37.65/29.64/27.25/22.96/18.65/7.87 FPS. At 1500, p95=45.44 ms,
max=63.48 ms; all measured frames below 100 ms. Mature tick-5000 seed-8
world (1539 living, 311 observed classes) measured 24.34 FPS, p95=41.56 ms,
max=77.59 ms. Keep default --agents 1500 for this PC; 1000/300 offer more
headroom. Atomic ticks can exceed the controller's 12 ms budget; the budget
limits additional ticks per frame. 20k UI fails the >=10 FPS stress target.
Tests verify deferral after a slow atomic tick and immediate pause handling.
Evidence: reports/polish_ui_speed.json, polish_ui_mature_speed.json.
These are CPU/render-capacity checks with dummy SDL, not display benchmarks.

Current full suite: 193 passed in 21.53 s (polish_tests_final.log).
Default SDL smoke: 300 frames/300 ticks. TUI smoke: 12 frames/12 ticks.
No simulation flow/rule or conservation tolerance changes in this phase.
