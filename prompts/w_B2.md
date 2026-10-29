Task B2: measure the real energy return of each action, read-only, as a layer.

Read: thermobox/layers.py (protocol), thermobox/sim.py around the tick order and `decide_period`, the `last_action` agent field in thermobox/contracts.py, sim.py lines ~595-630 (spoilage: with any layer present the sim switches from `_spoil_until_death` to `_spoil_until_death_layered`).

Edit/create ONLY: thermobox/world_actlog.py, tests/test_actlog.py, scripts/action_returns.py, reports/action_returns/.

1. `ActionLogLayer(Layer)` with name "actlog": in before_step/after_step record per agent energy and `last_action`; accumulate per action id: count, mean and quantiles (10/50/90) of the agent's energy change from one decision to the next decision (respect decide_period), split by hunger tercile. It must not change any agent array, RNG state or eco state. Attach it in tests and the script by appending to sim.layers after construction (do not edit sim.py).
2. tests/test_actlog.py: (a) a 150-tick run (seed 3, 24x24, 300 agents) with ActionLogLayer gives the same sha1 of agent arrays + eco.stock as the same run with no layers — use the hash definition in scripts/legacy_cmp_lead.py. If this FAILS because the `_layered` spoilage path differs from the no-layer path, mark the test xfail with the reason, report it clearly as a finding, and DO NOT fix sim.py. (b) counts sum to the number of decisions taken.
3. scripts/action_returns.py --seed S --ticks T: writes reports/action_returns/seed<S>.json and a short markdown table.
Run: venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_B2; pytest tests/test_actlog.py -q; action_returns.py for seed 1 with 500 ticks only (owner is gaming, keep CPU short).
Answer in at most 10 lines: the hash test outcome first.
