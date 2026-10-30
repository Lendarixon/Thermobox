# R: independent final review of tonight's changes (Thermobox) — READ-ONLY review, write one report file

emode run_id: thermobox-playable-8h-20261030. Repository: current directory (a copy of the main repo at the final
commit, with its own git history). Do NOT change code. Write only `reports/p8h_R_review_gemini.md` (it exists; overwrite it). You cannot run shell commands: read the focus files directly.
Python `venv\Scripts\python.exe` (link inside root; codex runtime fallback if needed), env PYTHONPATH=<cwd>.

## Scope
`git diff 9004acc HEAD -- thermobox play.py ui scripts` (~5.7k lines; the night's work). Focus files:
thermobox/sim.py (formation intake `_consume_formation`, body genesis/upkeep/turnover `_body_turn_fractions`,
ageing), thermobox/decide_energy.py (BodySnapshot, choose_body, plan_trade_body), thermobox/body.py + body_fast.py,
thermobox/producers.py, thermobox/ecology.py (numba kernels, weathering cache), thermobox/world_geo.py,
thermobox/planet_gen.py, thermobox/worldgen.py, play.py, scripts/play_accept.py.

## Owner's rule
ONE consistent physical system (physics -> chemistry -> biology -> economy); no conventions, fitted constants,
oracle knowledge (an agent's choice reading world truth), or trade rules. Trade must be a consequence.

## Find (ranked, with file:line and a concrete failing scenario or evidence)
1. Correctness bugs: mass/energy conservation leaks, sign errors, unit errors (SI parcels vs RT units), state not
   saved/loaded, nondeterminism (unordered iteration, caches that change results), divide-by-zero/NaN paths.
2. Truth leaks: any place where an agent's decision reads ecology/chem/other agents' private state outside
   observation code.
3. Hidden conventions introduced tonight (magic numbers not cited or derived) — list them.
4. Caches/perf changes that could change results in situations the hash gates do not cover.
No code edits. Keep the report <= 200 lines.
Finish with at most 10 lines.
