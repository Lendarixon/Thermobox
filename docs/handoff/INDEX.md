# Handoff reports — index and reliability (updated 2026-10-29 ~02:00)

For the next agent: start with `docs/START_HERE.md`, then `docs/STATE_FREEZE.md` (facts written by the lead from runs and file reads). The twelve section reports here are secondary summaries.

## Who wrote and checked each section
Local Qwen3.6 produced the first drafts from curated excerpts; OpenCode muse-spark and Gemini fact-checked them against the same excerpts; the excerpts turned out to be partly stale (interim notes later superseded), so the checks kept finding different errors and the drafts did not converge. On 2026-10-29 the lead (Claude) therefore rewrote or corrected the sections by hand from the repository's ground-truth files. Final status:

| Section | File | Final author | Verification after the final text |
|---|---|---|---|
| Overview and how to run | 01_overview.md | lead (v5) | none (lead read MORNING_REPORT/README_PLAY) |
| Baseline world | 02_baseline.md | lead (v5; the Qwen draft was cut off mid-sentence) | none |
| Layers | 03_layers.md | Qwen draft + lead patch (list of all layers) | Qwen-era check: no issues (weak) |
| Physics-first | 04_physics.md | lead (v5) | muse-spark check vs repo files (`04_physics.verify5.txt`), findings fixed by lead; not re-checked after the fixes |
| GPU port | 05_gpu.md | lead (v5) | same (`05_gpu.verify5.txt`) |
| Planet and groups | 06_planet.md | lead (v5; Qwen draft mixed planet and physics runs) | none |
| Programs experiment | 07_programs.md | lead (v5; verdict "NOT PROVEN", differs from the worker's own verdict) | none |
| Tooling and budget | 08_tooling.md | lead (v5) | `08_tooling.verify5.txt`, findings fixed |
| Open problems and plan | 09_open_and_plan.md | lead (v5; Qwen draft was from the 13:10 snapshot) | none |
| MatterPool layer | 10_pool.md | lead (v5) | `10_pool.verify5.txt`, findings fixed |
| Freeze state | 11_freeze_state.md | lead (short pointer to STATE_FREEZE.md) | n/a |
| External references | 12_external_refs.md | Qwen draft | muse-spark: no issues; lead spot-checked 4 claims in the clones (HashGrid in warp, DataCollector in mesa, heat code in Powder Toy, AGENTS.md files exist) |

Older files kept for provenance: `<name>.v1.md` (first Qwen draft), `<name>.verify1.txt`, `<name>.verify.txt`, `<name>.gemini.txt`, `<name>.check.txt` (mechanical number/path check, many false alarms from table labels), `<name>.sources.txt` (what the Qwen writer saw; partly stale).

## RELIABILITY WARNING
No section is independently audited to the end. "NO ISSUES" from a reviewer model only means no contradiction was found against the material it was given. The lead's rewrites are based on files the lead read, but numbers marked WORKER-CLAIMED/ЗАЯВЛЕНИЕ РАБОТНИКА were not re-run. Where a section and `docs/STATE_FREEZE.md` disagree, trust STATE_FREEZE and the source files. `MORNING_REPORT.md` sections 1-9 are a 13:10 snapshot (a note at the top says so); sections 10-12 are newer.

## Known gaps
- Sections 01, 02, 06, 07, 09 were rewritten without a second reviewer pass; 04, 05, 08, 10 were corrected after a review but not re-reviewed.
- Reviewer findings that concern files outside the repository (emode wrappers in `C:\Users\ninja\.claude\skills\emode\`) cannot be checked by repo-only reviewers.
- The learning-consistency caveat of the pool layer (private rules parallel to the main decider) is documented in `docs/STATE_FREEZE.md`, `10_pool.md` and `POOL_NOTES.md`; the fix is not done.

## Cost and process
Qwen3.6 local (about 60-90 s per section, free); muse-spark checks about 0.002 USD per section; five Gemini checks on 2026-10-29; Codex was used once for the pool design options (120,751 tokens), not for these reports.
