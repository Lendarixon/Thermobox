# PERF: vectorise formation-mode ecology without changing results (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Work ONLY in the current directory (isolated copy with its own git).
Python: `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe`, env `PYTHONPATH=<cwd>`, `PYTHONIOENCODING=utf-8`.
Edit ONLY `thermobox/ecology.py`; you may add `tests/test_ecology_formation_perf.py` and `reports/p8h_perf_ecology.md`.

## Problem (measured by the lead)
The game world runs under formation thermodynamics: `WorldConfig(decider="energy", chem_elements="real",
chem_canonical="fast", n_elements=9)`, `Sim(cfg, thermodynamics="formation")`. On 48x48 with 200 agents it does
~4 ticks/s; 97% of the time is `Ecology._step_formation` (cumulative 9.97 s of 10.25 s for 40 ticks):
`_diffuse_formation` 2.9 s (per-cell per-slot Python loop building dicts), `_react_waste_formation` 2.4 s,
the weathering loop inside `_step_formation` (per cid x per cell), `_retry_overflow`, `_biology_formation`,
`_pay_solar` called 343k times. Profile with cProfile yourself (script below).

## Goal
Make the formation ecology step fast (target: the full Sim >= 15 ticks/s on 48x48 with 200 agents, ideally more),
with numpy vectorisation and/or numba (`numba` is installed and already used in this file via `@njit`).

## Hard requirements
1. Results must be bit-identical. Gate (run before and after; must print exactly the same):
   `python -B scripts/energy_hash.py --ticks 100 --thermo formation --cfg chem_elements=real,chem_canonical=fast,n_elements=9`
   expected: seed1 281851e38babde78, seed2 1872164f5df9e237, seed3 35c5c17ba6d6605e.
   Also legacy: `python -B scripts/energy_hash.py` -> 434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0, and
   `python -B scripts/accept.py --level hash` -> match.
   Sequential semantics that affect results (slot placement order, sorted cid order, float32 accumulation order,
   per-cell solar budget consumption order) must be preserved. If one loop cannot be made exactly equal, leave it
   as is and say why — never accept a different hash.
2. Do not change any test or tolerance. `python -m pytest -q tests/test_ecology.py tests/test_pool_thermodynamics.py
   tests/test_world_pool.py tests/test_ledger.py tests/test_sim.py` must pass.
3. No physics changes, no new parameters.

Profile script (adapt): build the Sim above with seed=1, n_agents=200, width=48, height=48, max_agents=5000, step 20
ticks, then cProfile 40 ticks.
Write `reports/p8h_perf_ecology.md` (before/after ticks/s on 24x24/300 and 48x48/200, hashes). Finish with <=10 lines.
