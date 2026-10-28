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

## 2026-10-28 polish verification completed

Read POLISH_NOTES.md for current evidence. 193 tests pass. Seeds 7/8 reproduce
1854/1539 alive, violence 6.5035%/3.7826%, assembly 6/6. Spatial price CV
now retains cumulative volume-weighted pair/cell prices with coverage and
separate recent CV: 0.627812/0.448034, 68/49 comparable pairs. Both complete
210-row trajectories preserve all original fields except repaired price CV.
Reports identify leader and actual consumption: seed 7 staple food cid 27;
seed 8 raw element cid 2, zero exergy, not directly consumed. Stable money
remains unproven. Larger products are physically/energetically feasible,
but >=7-atom material is scarce and absent from agent cargo at endpoints.
No flows, chemistry rules, conservation tolerances or public APIs changed.

Current game layer passes 300-frame SDL dummy and 12-frame TUI smokes plus
end-to-end player-story tests. Recommended --agents default remains 1500:
27.25 unpaced FPS in stress, mature 1539-agent world 24.34 FPS. 20k UI is
only 7.87 FPS. 20000-initial/2000-tick background headless run completed:
25.6098 ticks/s, alive 1649, violence 1.8644%, plateau=false. Population
collapsed early, so this average is not sustained 20k-agent performance.
Outputs: reports/long_20k, polish_seed7, polish_seed8, polish_validation.json,
polish_ui_speed.json, polish_ui_mature_speed.json. All own jobs finished.
No installs/network/git. See README_PLAY.md for fallback runner/environment.
