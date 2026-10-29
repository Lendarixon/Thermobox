# HANDOFF
**New agent: read docs/START_HERE.md first** (entry point: how to run, reading order, state, prioritized tasks, rules). Older dated sections below.

# HANDOFF (updated 13:10)
State: everything committed locally (no push). 521 tests pass (1 xfail by design). Read MORNING_REPORT.md first.
Run: `venv\Scripts\python.exe play.py` (baseline, layers OFF). Layers opt-in: `--flags geography,sexes,...` (play.py and headless.py).
Do NOT enable all layers together (collapse 700->73 at t250); geography+matter also collapses. Layers individually viable.
Next steps: (1) diagnose combo collapse via headless pair runs (reports/gate/*) (2) food/metabolism balance (early extinction fixed; starvation still ~87% of deaths at the population cap — see DESIGN_NOTES_BALANCE.md) (3) trust filter for incoming info + jit lie logging (4) Menger on more seeds (5) LOD for millions of agents, then GPU.
Workers: Codex good but costly (hit quota twice); Gemini direct: `agy --mode accept-edits --dangerously-skip-permissions --effort high --model gemini-3.8-flash-high -p "..."` (owner-approved, only inside Thermobox); emode Gemini circuit breaker blocks 20-45 min after failures; xkiro/kiro unusable; OpenCode has no shell.
Layer protocol: thermobox/layers.py; layer files thermobox/world_*.py; prompts in prompts/.


## Freeze 2026-10-28 ~23:15 (commit d596141)
Start with docs/STATE_FREEZE.md and docs/handoff/INDEX.md. Next tasks, in order: (1) move pool heat/take/put and learning into the common decider with the common energy reward (see STATE_FREEZE consistency caveat); (2) make formation mode feed agents (small checks: agents die), then align gpu/k_pool.py with it; (3) re-verify sections 03/04/06/08/10 of docs/handoff; (4) re-run Vulkan benches (gpu/bench_pool.py was reverted to the CPU backend; gpu_sim bench uses gpu_run.py); (5) buildings as durable lumps, heat capacity from composition (Package 3 in POOL_OPTIONS.md).
