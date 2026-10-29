Task B3c: find what poisons agents in formation mode. Diagnosis only, no fixes.

MEASURED by the lead (reports/formation_diag_b.md, scripts/formation_death_cause.py): in the 4-agent 40-tick runs (seeds 1 and 3, formation mode with PoolLayer) all agents die of cause `toxin` (health 0) with energy 50-69 left; in legacy mode health stays 0.99-1.0.

Read: thermobox/sim.py (every write to a["health"]; the toxin/exposure terms near metabolism ~1740-1760; consumption ~1240-1340), thermobox/world_pool.py (any health damage, burn/heat damage, `tolerable_T`), the P_TOXICITY property computation (thermobox/chem.py or properties module; grep P_TOXICITY).
Create/edit ONLY: scripts/formation_toxin_diag.py, reports/formation_toxin_diag.md, reports/formation_toxin_diag.json.

Method: same runs as scripts/formation_death_cause.py. Wrap (in your script only) each code path that lowers health and record per agent per call the health delta keyed by path; deltas must reproduce the final health to 1e-6. Also record for each consumed or held compound: cid, P_TOXICITY in formation vs legacy mode, quantity. Also record cell temperature at the agent if the pool tracks it.
Report: health-loss table by path (formation vs legacy), the top path with file:line, and whether toxicity values differ between the two thermodynamics modes for the same kind of compound. Label anything not shown by the numbers HYPOTHESIS. Runtime under 2 minutes; venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_B3.
Answer in at most 8 lines.
