# Handoff reports — index and reliability (2026-10-28 ~23:15, freeze d596141)

For the next agent: read `docs/STATE_FREEZE.md` first (facts written by the lead from runs/reads). The section reports below were written by local Qwen3.6 from curated source excerpts and fact-checked by OpenCode muse-spark-1.3 against the same excerpts. Two passes were done: draft 1 -> check -> Qwen rewrite using the findings (draft 1 kept as `<name>.v1.md`, first check kept as `<name>.verify1.txt`) -> check 2 (`<name>.verify.txt`). `<name>.check.txt` is the mechanical number/path check; `<name>.sources.txt` is exactly what the writer saw.

## RELIABILITY WARNING
These are machine-written drafts, not authoritative. Check 2 still reports errors in several sections (below). The checker itself is a small model: it sometimes stays in plan mode and returns no verdict (05_gpu needed a retry; the inconclusive output is kept as `05_gpu.verify2_inconclusive.txt`), its own claims were not independently verified, and "NO ISSUES" only means "no unsupported claim found against the excerpts", not "true". Where a section and `docs/STATE_FREEZE.md` disagree, trust STATE_FREEZE and the source files. The mechanical check flags many table-label digits (e.g. "1 2.62" in 05_gpu) as unverified; those are formatting artifacts of "g1 2.62", not invented numbers.

| Section | File | Check 1 (ERROR / OMISSION) | Check 2 after rewrite | Note |
|---|---|---|---|---|
| Overview and how to run | 01_overview.md | 0 / 0 | 0 / 0 (NO ISSUES) | not rewritten |
| Baseline world | 02_baseline.md | 3 / 7 | 0 / 0 (NO ISSUES) | rewritten shorter (2,479 chars): may omit content |
| Layers | 03_layers.md | 1 / 2 | 1 / 3 | energy direction wording was inverted in v1 |
| Physics-first | 04_physics.md | 5 / 4 | 2 / 3 | v1 called unaccepted modules MEASURED |
| GPU port | 05_gpu.md | 6 / 3 | 4 / 3 (2nd attempt) | pool GPU port limits and "not accepted" status partly missing |
| Planet and groups | 06_planet.md | 5 / 2 | 6 / 0 | still mixes planet run (300 ticks, 180x90, 2000 agents) with the physics run (1500 ticks); check source before use |
| Programs experiment | 07_programs.md | 4 / 1 | 2 / 1 | hash 5ac5ab740d61082a is the right one; toy world inconclusive |
| Tooling and budget | 08_tooling.md | 2 / 6 | 3 / 4 | |
| Open problems and plan | 09_open_and_plan.md | 2 / 7 | 0 / 0 (NO ISSUES) | first rewrite came back empty; second try produced it |
| MatterPool layer | 10_pool.md | 4 / 4 | 2 / 3 | v1 attributed legacy-mode survivor counts to formation mode |
| Freeze state | 11_freeze_state.md | 1 / 3 | 0 / 6 | omits the learning-consistency caveat and GPU pool limits in places |

Totals ERROR: before 33, after 20 (sections that were re-verified). Counts are lines starting with ERROR/OMISSION in the verifier output (capped at 15 lines by its prompt).

## Cost and process
Qwen3.6 local (pool role qwen36, ctx 20480): about 60-90 s per section, free. Verification: about 0.002 USD per section (muse-spark). Codex was used once for the pool design options (120,751 tokens), not for these reports.

## Known gaps in the documentation (lead)
- No section of its own for the gpu_sim integration beyond 05_gpu; see `GPU_SIM_NOTES.md`, `FLOOR_NOTES.md`, `OPT_NOTES.md`.
- Section 06 should be re-read against `reports/planet_band2_fixed*` and MORNING_REPORT "Обновление 16:20".
- Learning-consistency caveat (pool learning rules are layer-private conventions) is in `docs/STATE_FREEZE.md` and POOL_NOTES.md; the principled fix (heat/take/put as ordinary decider actions with the common energy reward) is not done.
