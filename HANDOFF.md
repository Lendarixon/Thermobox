# HANDOFF (updated 03:30)
State: all modules + sim + UI exist and are committed locally (git, no push). Tests: `venv\Scripts\python.exe -m pytest -q tests` (158 pass at 03:00).
Run game: `venv\Scripts\python.exe play.py` (see README_PLAY.md). Headless: `venv\Scripts\python.exe headless.py --ticks 3000 --agents 1000 --seed 2 --out reports/run_X`.
Running now: codex perf worker (logs/codex_perf.log). Known issues (seed2 run, reports/run_seed2): belief_accuracy 0.999 (metric likely trivial), violence ~0 deaths, assembly_max stuck at 6, population pinned at cap 2000, energy hoarded (gini .23), pollution grows. Next: emergence/metric-sanity worker, then HANDOFF/MORNING_REPORT.
Workers: Codex works well (~10 min/module); emode free xkiro/kiro backends timed out (all 5 tasks failed) -> do not rely on them.

## 2026-10-28 emergence continuation completed

Read EMERGENCE_NOTES.md and DECISIONS.md last entry before using the older
status above. Five seeds x 5000 ticks: alive 1664/1892/1570/1979/1851;
minimum 749 across all runs; generation 18..20; violence 3.458..9.786 percent.
189 tests pass; unregulated 20k/64 throughput 5.139 tps. Public Sim API,
play.py, ui/ and conservation tests are unchanged. No own jobs remain.

Assembly is 9/6/5/6/6, so >6 is demonstrated only on seed 1; do not claim
universal or indefinite growth. FIFO receipt audit now separates historical
and recent resale leaders and reports active-bin stability. Stable money
is not demonstrated. See reports/emergence_continuation/summary.json for
source fingerprints, full trajectories and actual conservation residuals.
Runs 1..3 predate only receipt-index/payment-batching optimizations; 4..5
and final tests/performance use the current source. Original baselines are
frozen under reports/emergence_continuation/baseline. No commits or network.
