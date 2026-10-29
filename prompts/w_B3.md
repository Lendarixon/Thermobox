Task B3: diagnose why agents starve in formation-thermodynamics mode. Diagnosis only, no fixes.

Read: thermobox/sim.py (constructor `thermodynamics=` argument, `_chemical_energy`, `_formation_H_total`, consumption/eat code), thermobox/energy.py, thermobox/chem.py (formation energy), thermobox/world_pool.py (formation parts), tests/test_pool_thermodynamics.py (how the 4-agent 40-tick check is built), POOL_NOTES.md (stage B section).

Create ONLY: scripts/formation_diag.py, reports/formation_diag.md, reports/formation_diag.json.

Reproduce the small check (4 agents, 40 ticks, seeds 1 and 3, formation mode with PoolLayer, and the same in legacy mode for comparison). Per agent per tick record: energy, action taken, energy gained from eating (and which compound), harvest amounts, metabolism drain, any other drain. Also list, per seed at tick 0: which compounds an agent could eat with positive energy gain under the formation energy convention vs the legacy exergy convention, and how much of each is reachable within the agents' perception radius.
Report: where the energy goes, the first tick each agent's balance turns negative, and the 1-3 mechanisms that best explain the deaths, each backed by numbers from the JSON. Label explanations as HYPOTHESIS unless directly shown by the numbers. Do not change thresholds, barriers or any core file.
Run: venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_B3. Total runtime under 2 minutes.
Answer in at most 10 lines.
