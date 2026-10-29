Task A1: make every layer reachable through the one layer registry.

Read: thermobox/sim.py (functions `_build_layers` near line 402 and `_pool_layer` near line 467, and the formation check near line 284), thermobox/contracts.py (WorldConfig), thermobox/world_pool.py, world_soil.py, world_planet.py, world_tribes.py (class names and constructor signatures only), headless.py, play.py (the --flags handling only), scripts/pool_experiment.py and scripts/planet_run.py (how they attach these layers today).

Edit ONLY: thermobox/contracts.py, thermobox/sim.py (only `_build_layers`, `_pool_layer` and nothing else), headless.py, play.py, new file tests/test_layer_registry.py.

Do:
1. Add WorldConfig flags `pool`, `soil`, `planet`, `tribes` (default False) and register them in `_build_layers` like the existing specs. If a layer needs constructor arguments that scripts pass today, read them from `getattr(cfg, ...)` with the same defaults the scripts use.
2. In `_build_layers`, when a flag is True and no module/class can be loaded, raise ImportError naming the flag (today the exception is swallowed and the flag silently does nothing).
3. Replace `type(layer).__name__ == "PoolLayer"` in `_pool_layer` with `getattr(layer, "name", "") == "pool"` (PoolLayer.name is "pool"; the tribes class is TribeLayer, name "tribes").
4. headless.py/play.py: the --flags help lists the new flags; `all` keeps its old meaning (do not add the new flags to `all`).
5. tests/test_layer_registry.py: each new flag builds exactly one layer of the right class; an unknown/broken layer flag raises; default config builds no layers.
Do not change any behaviour of the default (no-flag) path.

Check: venv python, PYTHONPATH = repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_A1: `python scripts/accept.py --level fast --tag A1` and `--level hash --tag A1` (hash must equal the reference), plus `pytest tests/test_layer_registry.py -q`.
Answer in at most 10 lines.
