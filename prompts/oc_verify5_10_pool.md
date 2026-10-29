REPORT: docs/handoff/10_pool.md ; NAME = 10_pool
GROUND-TRUTH FILES: docs/STATE_FREEZE.md, POOL_NOTES.md, POOL_GPU_NOTES.md, POOL_OPTIONS.md, thermobox/world_pool.py, thermobox/chem_contact.py, thermobox/energy.py, tests/test_world_pool.py, tests/test_pool_thermodynamics.py, tests/test_pool_sensing.py, tests/test_chem_contact.py, scripts/pool_experiment.py, scripts/pool_legacy_hash.py

# Task: read-only fact-check of one handoff report against the REAL project files (not excerpts)

You will be told one report file docs/handoff/<NAME>.md and a list of ground-truth files. The report was rewritten by the lead from those files. Check every number, file name, command, status label (ИЗМЕРЕНО / ЗАЯВЛЕНИЕ / НЕ ПРИНЯТО etc.), cause statement and the "what is not done" claims against the ground-truth files you can read in this repository (open the files; do not rely on memory). Also report important facts present in the ground truth that the report gets wrong by omission. Do NOT edit any existing file. Write your findings ONLY to docs/handoff/<NAME>.verify5.txt (create it): at most 15 lines, each starting with ERROR or OMISSION, quoting the report and stating what the ground truth says with file and line; if everything is supported write exactly NO ISSUES. If a claim cannot be checked from the repository, write UNCHECKED: <claim> (at most 5 such lines). Finish with one sentence.

