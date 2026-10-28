# HANDOFF (updated 03:30)
State: all modules + sim + UI exist and are committed locally (git, no push). Tests: `venv\Scripts\python.exe -m pytest -q tests` (158 pass at 03:00).
Run game: `venv\Scripts\python.exe play.py` (see README_PLAY.md). Headless: `venv\Scripts\python.exe headless.py --ticks 3000 --agents 1000 --seed 2 --out reports/run_X`.
Running now: codex perf worker (logs/codex_perf.log). Known issues (seed2 run, reports/run_seed2): belief_accuracy 0.999 (metric likely trivial), violence ~0 deaths, assembly_max stuck at 6, population pinned at cap 2000, energy hoarded (gini .23), pollution grows. Next: emergence/metric-sanity worker, then HANDOFF/MORNING_REPORT.
Workers: Codex works well (~10 min/module); emode free xkiro/kiro backends timed out (all 5 tasks failed) -> do not rely on them.
