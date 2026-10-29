Task B3b: attribute the unexplained energy drain in formation mode. Diagnosis only, no fixes.

Context: reports/formation_diag.md and scripts/formation_diag.py (your earlier work). In formation mode (with PoolLayer) each agent loses 26-53 energy over 40 ticks through a residual `other` that is ~0.2 in legacy mode. Find every code path that changes a["energy"] in formation mode.

Read: thermobox/sim.py (grep every write to `a['energy']`, `a["energy"]`, `self.a["energy"]`, `energy[...] -=` / `+=`), thermobox/world_pool.py (same grep), thermobox/energy.py.
Create/edit ONLY: scripts/formation_diag_b.py, reports/formation_diag_b.md, reports/formation_diag_b.json.

Method: in the same 4-agent 40-tick runs (seeds 1 and 3, formation mode, plus legacy for comparison), wrap or monkeypatch (inside your script only, never editing core files) each function that can change agent energy, and record per call the energy delta per agent, keyed by `module.function`. The keyed deltas plus the starting energy must reproduce the final energy to 1e-4 per agent; report the residual. Then give a table: drain path -> total per agent, formation vs legacy.
Report the top 3 paths by size with file:line. Label anything not shown by the numbers as HYPOTHESIS. Runtime under 2 minutes; venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_B3.
Answer in at most 8 lines.
