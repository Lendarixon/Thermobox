# B2: goals panel, end-of-life summary and lineage score (Thermobox UI)

emode run_id: thermobox-playable-8h-20261030. Work ONLY in the current directory (isolated copy with its own git).
Python: `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe`, env `PYTHONPATH=<cwd>`, `PYTHONIOENCODING=utf-8`.

## Goal
Give the player something to strive for, computed only from what happened to the player's own agents.
Ready-made pure functions, written by local models and accepted by tests — copy them verbatim into `ui/goals.py`:
`prompts/p8h_crowd_g2/out/objectives.py` (`objectives(record)`), `prompts/p8h_crowd_g2/out/life_summary.py`
(`life_summary(record)`), `prompts/p8h_crowd_g2/out/lineage_score.py` (`lineage_score(records)`).
Their docstrings/specs are in `prompts/p8h_crowd_g2/make_tasks.py` (life record keys: ticks_alive, children,
recipes, trades, meals, peak_energy, energy, generation, cause).

## Build
1. `ui/goals.py`: the three functions + `LifeTracker` that maintains the current life record and the list of past
   records, updated from `Game` each tick using ONLY: the player's own `player_view` (energy, age), `sim.events`
   entries whose `agent` is the player's id (birth with the player as parent, death, recipe discovery / react,
   consume), the player's trades (`sim.trades_window` entries involving the player — see how `ui/game.py` already
   builds the event log lines for these). On player death/succession: close the record (cause from the death event
   detail text as it is, no reinterpretation), push it, start a new record with generation+1.
2. `ui/game.py`: own a `LifeTracker`; expose `goal_lines()` (5 objective lines like `[x] Raise a child 1/1` /
   `[ ] Survive 500 ticks 120/500`), `summary_lines()` (last finished life's `life_summary` + `Lineage score N`).
   When the player's life ends show the summary in the event log and as an overlay for the next frames until any
   key (do not pause the world unless the game is already paused). Save/load (F5/F9) must keep the tracker
   (store it in the existing `quicksave.ui.json`).
3. `ui/window.py`: a compact GOALS block (5 lines + lineage score) — put it where it fits in 1280x720 without
   hiding the knowledge list (e.g. under the agent panel); summary overlay on life end. `ui/tui.py`: the same lines.
4. NEW `tests/test_goals.py`: tracker counts a forced consume as a meal, a forced child as children=1, closes a record
   on forced player death and starts generation 2; goal_lines format; save/load round trip keeps the tracker.

## Files (only these)
`ui/goals.py` (new), `ui/game.py`, `ui/window.py`, `ui/tui.py`, `tests/test_goals.py` (new), `reports/p8h_B2_goals.md`.

## Acceptance (the lead re-runs)
`python -m pytest -q tests/test_goals.py tests/test_ui_text.py tests/test_player_story.py` passes;
`python -B scripts/accept.py --level hash` -> match; `python -B scripts/play_accept.py --seeds 1,2 --ticks 400 --jobs 2
--tag B2` -> PLAY_ACCEPT OK; `python -B scripts/shot.py 300` screenshot shows the GOALS block (describe it).
Finish with at most 10 lines.
