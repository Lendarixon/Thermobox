Task A0: one acceptance script for all later work.

Create `scripts/accept.py` (and the folder `reports/accept/`). Edit no other file.

Levels (`--level fast|hash|viability|all`, `--tag NAME`, `--ticks N` default 500):
- fast: run pytest on exactly these files: tests/test_pool_sensing.py tests/test_pool_thermodynamics.py tests/test_world_pool.py tests/test_chem_contact.py tests/test_ecology.py tests/test_sim.py tests/test_world_soil.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py. Record passed/failed counts and seconds.
- hash: run scripts/legacy_cmp_lead.py and scripts/pool_legacy_hash.py (read both first; call their functions or run them as subprocesses). Compare against reference values stored in `reports/accept/hash_reference.json`; if that file does not exist, create it from the current run and say so in the output (it becomes the reference only after the lead commits it).
- viability: for seeds 1, 2, 3 run the base Sim (no layers), width=height=24, n_agents=300, `--ticks` ticks. Record alive at end, minimum alive, births, deaths by cause, relative mass drift from sim.ledger(). No thresholds: just record.
Write one JSON `reports/accept/<tag>.json` with all results and print a 5-line summary. Exit code 1 if any fast test fails or a hash differs.

Run with the venv python, PYTHONPATH = repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_A0. Run `--level fast --tag A0_head` and `--level hash --tag A0_head`. Do NOT run viability above 300 ticks (the owner is gaming; keep CPU use short).
Answer in at most 10 lines: files created, the commands run, their results.
