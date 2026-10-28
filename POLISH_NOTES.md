# Polish and verification - 2026-10-28

Status: COMPLETE. ASCII only; no installs, network, or git.
Read HANDOFF.md, EMERGENCE_NOTES.md, PERF_NOTES.md, README_PLAY.md, SIM.md.

Required checks:
- Repair price_cv_cells and add a regression test.
- Identify resale leader and direct consumption role in report.md.
- Diagnose assembly limits without speculative chemistry changes.
- Confirm absolute mass drift in the report ledger.
- Verify current player actions, rules, death, succession, and view privacy.
- Run SDL dummy 300-frame and TUI smoke checks.
- Run 20000 initial agents for 2000 ticks in reports/long_20k.
- Measure UI speed and document recommended --agents and adaptive ticks/frame.
- Run all tests and update this file with measured results.

Environment: requested cached Python fallback if venv is broken;
NUMBA_CACHE_DIR=.numba_cache, NUMBA_NUM_THREADS=6, OMP_NUM_THREADS=6,
OPENBLAS_NUM_THREADS=1. Process inventory through CIM is denied by sandbox;
no GPU work is involved. Memory lookup found no Thermobox entry.

## Completed checkpoint

- Price recording was present. The spatial metric discarded all trades every
  24 ticks, leaving sparse pairs without cross-cell comparisons. EmergenceMetrics
  now retains cumulative volume-weighted prices separately for each pair/cell.
  price_cv_pairs reports comparable pairs; price_observed_pair_cells reports
  coverage; price_cv_cells_recent preserves the original interval measurement.
  Reports explicitly warn that historical observations include time effects.
  A regression spans multiple sparse windows, reverses pair orientation,
  verifies volume weighting and excludes unrelated single-cell pairs.
- Reports now name most_traded_good, classify element/compound/staple food,
  show exergy and actual cumulative units consumed directly. Consumption
  accounting is passive and uses no RNG draws or physical changes.
- Absolute mass drift was already exposed by Sim.ledger() and headless.py.
  Report documentation now distinguishes absolute table drift from relative
  conservation.mass_drift and conservation.mass_drift_absolute.
- tests/test_player_story.py passes with current Sim and real Game.queue:
  move, harvest, consume, react, explore, accepted barter, seizure attempt,
  rule dispatch, manual override, energy=0 death, real-child succession,
  retained rules, and cell/place-memory privacy at every step.
- Full suite: 192 passed in 21.92 s (reports/polish_tests.log).
- Requested default SDL dummy run: 300 frames / tick 300.
- TUI dummy smoke: 12 frames / tick 12, ASCII output, no exception.
- Background long run completed: 20000 initial, 2000 ticks, seed 1,
  NUMBA_NUM_THREADS=6; 25.609772 ticks/s in 78.095190 s; alive 1649;
  births 4230; deaths 22581; violent 421 (1.864399%); plateau=false.
  Absolute mass residual -2.378838174; relative -2.52924745e-7;
  energy residual +0.002060256. Evidence: reports/long_20k/report.md,
  metrics.csv, reports/long_20k_stdout.log, stderr empty. Dense early
  population falls sharply; average throughput is not sustained 20k throughput.

## Earlier in-progress checkpoint (completed below)

- Seeds 7/8 rerun: scripts/polish_check.py, reports/polish_seeds_stdout.log;
  1000 initial, 2000 slots, 5000 ticks each, same physical/RNG behavior.
- UI speed sweep: scripts/polish_ui_bench.py, reports/polish_ui_speed.json;
  SDL dummy draws plus real adaptive update at speed 5, 8 warmup frames,
  120 measured frames, no pacing. First 1500-agent result: 27.25 FPS,
  p95 45.44 ms, maximum 63.48 ms under concurrent seed-run CPU load.

## Additional checkpoint

- Final suite after strengthening volume weighting and adding the atomic-tick
  budget/pause regression: 193 passed in 21.53 s (polish_tests_final.log).
- Six UI sizes completed. 300/1000/1500/3000/5000/20000 initial:
  37.65/29.64/27.25/22.96/18.65/7.87 unpaced FPS. README_PLAY.md now
  documents --agents N, keeps measured default 1500, explains adaptive
  ticks/frame and atomic-tick limits, and includes all timings.
- Seed 7 corrected report completed: 1854 alive, minimum 998, births 20013,
  deaths 19159, violence 1246 (6.503471%), trades 438, assembly 6,
  observed classes 477. Price CV 0.627811948 over 68 comparable pairs.
  Resale leader is staple food cid 27, atoms=(7,7), triple bond;
  exergy=3.369532985; directly consumed units=2513554.8552.
  Share 26.442265%, active-bin leadership 4/13 (30.769231%).
- Seed-7 physical endpoints and ledger exactly reproduce reports/chk_s7.
  Its optional chemistry diagnostic export failed on a NumPy int64 after
  report/CSV/summary were complete. Serializer fixed; endpoint saving added
  before diagnostics. Retry order is seed 8 then seed 7; no simulation
  behavior or metric logic was changed for the retry. Retry PID is recorded
  in reports/polish_seeds_retry.pid; logs use polish_seeds_retry_*.

## Assembly investigation (source findings; completed diagnostics below)

- MAX_ATOMS=12 remains the standalone Chem default, but Sim explicitly passes
  max_atoms=None. It does not impose an assembly-6 or 12-atom ceiling.
  Existing green tests perform a paid, conserving 24-atom join and intern a
  valid 65-atom graph. Assembly is an approximate reusable-fragment count,
  not atom count; repeated fragments can grow while this index stays flat.
- Real local encounters are sparse: waste >=0.05 units, one illuminated
  cell visit per 64 ticks, at most one successful batch per visit, and
  mineral contact probability .25 samples just one element (up to 2 units).
  Candidate generation samples 8 joins, not every possible larger graph.
- Valence is physical (1..4). Fully single-bond-saturated molecules cannot
  attach; the existing double/triple-bond addition route can free one site
  without breaking connectivity. No generic valence bypass is justified.
- Both ambient and agent adapters charge max(barrier, dG, exergy increase,0).
  Ambient budget is the remainder of 4 sunlight units after biology and can
  fund fractional extents; agent energy is also needed for survival/births.
  Larger does not automatically mean profitable, nor universally unaffordable.
- Agents select reactions using learned energy yield plus a weak structural
  bonus (.05*product atoms for react, .4 for explore). With flat unit priors,
  fragmentation can initially outrank joining; hunger also outranks curiosity.
  These are plausible selection/encounter bottlenecks, not measured causal
  attribution. No clean isolated chemistry defect was found, so flows and
  rules remain unchanged. Sustained assembly growth is still unproven.

## Seed 8 completed

- 5000 ticks, 1000 initial / 2000 slots: alive 1539, births 15132,
  deaths 14593, violent 552 (3.782636%), trades 205, assembly 6,
  311 observed classes, plateau=false, 28.297 ticks/s on the retry.
  All 210 sampled rows match reports/chk_s8 for every original field except
  price_cv_cells. This confirms the audit changes preserve measured behavior.
- Price CV is now 0.448033831 over 49 comparable pairs; 136/210 samples
  have positive CV. Missing comparisons remain explicitly counted, not faked.
- Resale leader: raw element cid 2, graph atoms=(2,), bonds=(), zero exergy,
  zero directly consumed units. It is NOT staple food. Historical resale
  share 94.586765%, recent share 100%, but total resold quantity is only
  9.285803 units and leadership is 3/10 active completed bins (30%).
  This is a candidate resale intermediary, not demonstrated stable Menger-style
  money. On seed 7 the leader really is staple food. Neither concentration
  alone nor receipt-then-resale alone establishes generalized monetary use.
- Endpoint growth-feasibility probe, independent RNG after reports:
  134 larger-product candidates from 12 largest observed compounds plus
  hypothetical raw contacts; 124 need <=4 energy per full unit, all 134
  need <=55. Every sampled large compound has 1..3 free sites. Thus neither
  a hard size cap, universally saturated valence, nor universally unaffordable
  exergy explains assembly 6 here. Actual local quantities, encounters and
  agent utility remain bottlenecks; this probe does not measure real profit.
- Largest observed graph has 8 atoms but assembly 3; several 7-atom graphs
  have assembly 6. More classes/atoms do not necessarily raise this index.
  Full evidence: reports/polish_seed8/chemistry_diagnostics.json and endpoint.npz.
- Mature-world UI check from the tick-5000 seed-8 checkpoint: 1539 alive,
  120 measured frames, 24.34 unpaced FPS, p95 41.56 ms, max 77.59 ms;
  every measured frame below 100 ms. Evidence: polish_ui_mature_speed.json.

## Final acceptance

- Both seeds complete with saved endpoints, full CSVs, reports, summaries and
  chemistry diagnostics. Final retry throughput: seed 7 23.144 ticks/s;
  seed 8 28.297 ticks/s. All 210 original sampled rows per seed reproduce
  reports/chk_s7 and chk_s8 for every original field except repaired price CV.
  Positive historical CV: 188/210 rows (7), 136/210 (8).
- Seed 7 growth feasibility: 122 larger candidates, 114 <=4 energy/unit,
  all 122 <=55. Seed 8: 134, 124, 134 respectively. No hard size or
  universal energy cutoff; this synthetic probe is not profit measurement.
- Material availability is an observed bottleneck: at tick 5000, neither
  seed has any living agent holding >=7-atom goods at >=0.05 units. Such
  material appears in only 1/2304 waste cells on seed 7 (0.07909 units),
  and 0/2304 on seed 8. Only 3/1854 and 1/1539 agents respectively hold
  any >=3-atom good above that threshold. New classes mostly diversify
  small environmental compounds rather than feed deeper agent synthesis.
  These endpoint observations support encounter/retention scarcity, not
  a complete causal explanation of all earlier ticks.
- Seed 7/8 absolute mass residuals: -10.132799037 / -11.591706296;
  relative: -1.21678694e-6 / -1.20070732e-6. Both absolute and relative
  residuals are present in report.md; no balancing flux was introduced.
- Full acceptance: 193 tests passed; SDL 300 frames/ticks; TUI 12 frames/ticks;
  player-story and adaptive-frame regressions green. Existing game layer
  works with current Sim; no play.py or ui implementation repair was needed.
- Reports now include seed-specific leader/consumption and assembly
  interpretation, not just generic metric labels. EMERGENCE_NOTES.md,
  PERF_NOTES.md and README_PLAY.md updated with measured limits.
- reports/polish_validation.json contains trajectory comparisons, endpoint
  availability, growth feasibility and SHA-256 fingerprints of changed code,
  tests and README. Reproduce final interpretation with
  python scripts/polish_finalize.py after scripts/polish_check.py.
- All owned simulation jobs finished. Retry and 20k stderr logs are empty.
  The earlier NumPy diagnostic export failure is retained in the original
  log for provenance; complete retry artifacts supersede it.
