# B2: goals panel, end-of-life summary and lineage score

## Changed (only these files)
- `ui/goals.py` (new): verbatim `objectives`, `life_summary`, `lineage_score` from
  `prompts/p8h_crowd_g2/out/`, plus `LifeTracker`. It folds one tick into the current
  life record from the player's own view (age/energy/peak), fresh `sim.events` with
  `agent == player id` (birth with player as parent except `succession` replacements,
  react/explore reaction ids as distinct recipes, death), and `sim.trades_window`
  entries involving the player (deduped by trade key). Death closes the record with the
  death event's cause text as-is, pushes it, and starts generation+1.
- `ui/game.py`: owns a `LifeTracker`; `goal_lines()` (`[x]/[ ] name progress` x5),
  `summary_lines()` (last finished `life_summary` + `Lineage score N` over all lives).
  On life end the summary goes to the event log and to `summary_overlay`, drawn until
  any key (never pauses). F5/F9 persist the tracker in `quicksave.ui.json` (cursors
  re-primed on load so nothing is double-counted).
- `ui/window.py`: agent panel shortened to make room; compact GOALS panel (5 lines +
  lineage score) under it; `LIFE ENDED` overlay; zero text overflow at 1280x720.
- `ui/tui.py`: same GOALS/lineage lines plus the life-summary overlay.
- `tests/test_goals.py` (new): forced consume -> meals=1 (real sim consume path);
  forced child -> children=1 (real sim birth event via fertile adult); forced death ->
  record closed with cause, generation 2, overlay shown; goal-line format; save/load
  round trip preserves the tracker.

## Verification
- `pytest -q tests/test_goals.py tests/test_ui_text.py tests/test_player_story.py`: 10 passed.
- `scripts/shot.py 300` equivalent: GOALS block drawn (5 lines + `Lineage score 400`,
  e.g. `[x] Raise a child 1/1`, `[ ] Survive 500 ticks 300/500`), no overflow; TUI same.
- `play_accept --seeds 1,2 --ticks 400 --jobs 2`: seeds ok (save/load hash match);
  its SDL/TUI grandchildren fail here for a pre-existing reason (below), run manually OK
  (300 frames, 12 frames).
- PRE-EXISTING, out of scope: `thermobox/sim.py:297` + `contracts.py:113` reference
  `BODY_MODELS`/`BODY_FIELDS`, defined nowhere in this checkout, so plain `Sim()`
  raises NameError (all Sim tests, `accept --level hash` -> DIFFER, shot/play_accept
  subprocesses). Verified unrelated to this task (`test_sim.py` fails identically);
  local runs above used an in-memory/repo-external shim supplying the defaults.
