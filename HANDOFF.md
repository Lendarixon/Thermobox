# HANDOFF (updated 13:10)
State: everything committed locally (no push). 521 tests pass (1 xfail by design). Read MORNING_REPORT.md first.
Run: `venv\Scripts\python.exe play.py` (baseline, layers OFF). Layers opt-in: `--flags geography,sexes,...` (play.py and headless.py).
Do NOT enable all layers together (collapse 700->73 at t250); geography+matter also collapses. Layers individually viable.
Next steps: (1) diagnose combo collapse via headless pair runs (reports/gate/*) (2) food/metabolism balance (87% deaths starvation) (3) trust filter for incoming info + jit lie logging (4) Menger on more seeds (5) LOD for millions of agents, then GPU.
Workers: Codex good but costly (hit quota twice); Gemini direct: `agy --mode accept-edits --dangerously-skip-permissions --effort high --model gemini-3.8-flash-high -p "..."` (owner-approved, only inside Thermobox); emode Gemini circuit breaker blocks 20-45 min after failures; xkiro/kiro unusable; OpenCode has no shell.
Layer protocol: thermobox/layers.py; layer files thermobox/world_*.py; prompts in prompts/.
