# A4: readable English UI (Thermobox)

emode run_id: thermobox-playable-8h-20261030. You work in this git worktree (cwd). Python:
`C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe` with `PYTHONPATH=<cwd>` and `PYTHONIOENCODING=utf-8`.
Do NOT run git. Edit ONLY the files listed under "Files".

## Goal
The player must understand what they see. Today (screenshot `reports/ui_shot.png` style): compounds are shown as
"Compound 21", knowledge as raw tuples `place cell 39,9 = [-1,1.7,0]`, the event log is nearly empty, there are no
names for elements. Make every text in the window and TUI readable English, from the player's own view only (the
UI must never show information the player's agent does not know — `Sim.player_view` is the only source).

## Ready-made, tested pure functions (written by local models, accepted by tests) — reuse them
- `prompts/p8h_crowd_g1/out/formula_name.py`: `formula_name(atoms, symbols)` (Hill order).
- `prompts/p8h_crowd_g1/out/knowledge_line.py`: `knowledge_line(slot, width, compound_name)`.
Copy them verbatim into the new module `ui/text.py` (keep their behaviour; you may add type hints/docstrings).

## What to build
1. `ui/text.py`: `formula_name`, `knowledge_line`, plus `compound_label(chem, cid)`:
   element symbols = `chem.element_symbols` when not None (real chemistry), otherwise letters "A".."Z" by index;
   label = formula; if several interned compounds share the same formula, append "#k" with k = rank of cid among them
   (deterministic). Elements (cid < n_elements) show their symbol.
2. `thermobox/sim.py` — ONLY `player_view`: add to each knowledge slot the raw integer `subject_id` (keep the existing
   fields), and add `symbols` (list of element symbols or None) to the returned dict. No other change in sim.py
   (behaviour and RNG must stay identical; the lead checks legacy and energy hashes).
3. `ui/game.py`: `memory_lines` uses `knowledge_line` (raw `subject_id`, width from `sim.cfg.width`, names from
   `compound_label`); inventory, trade/consume/harvest menus and the hint line use `compound_label` everywhere a
   compound id was printed. Event log: every tick, after `sim.step`, append short lines for events that concern the
   player's agent and that the player can know: own consume (compound label and energy gained), harvest, trade
   accepted/received, seized/attacked, own child born, own death and succession, discovered recipe. Read them from
   `sim.events` entries whose `agent` equals the player's id and from `sim.messages` (look at how events are created
   in `sim.py`: `_event(kind, i, detail)` and messages); do not read other agents' private data.
4. `ui/window.py` and `ui/tui.py`: render the new lines; keep the layout fitting 1280x720 (wrap or truncate long lines
   with "..."); map legend names element symbols where it shows minerals.
5. NEW `tests/test_ui_text.py`: unit tests for `compound_label` (real symbols, random letters, isomer suffix),
   `memory_lines` output contains no raw "[" tuple, event log shows a consume line after a forced consume; reuse the
   existing `tests/test_player_story.py` patterns.

## Files (only these)
`ui/text.py` (new), `ui/game.py`, `ui/window.py`, `ui/tui.py`, `thermobox/sim.py` (player_view only),
`tests/test_ui_text.py` (new), `reports/p8h_A4_ui.md` (new: what changed, before/after text samples, test results).

## Acceptance (the lead re-runs)
1. `python -m pytest tests/test_ui_text.py tests/test_player_story.py -q` passes.
2. `python scripts/accept.py --level fast` passes and `--level hash` matches.
3. `python scripts/energy_hash.py` prints exactly these hashes: seed1 434939632baa13b3, seed2 20730d4f33874240,
   seed3 dc20c557f783bbc0 (player_view must not change the simulation).
4. `python scripts/play_accept.py --seeds 1,2 --ticks 300 --jobs 2 --tag A4` prints PLAY_ACCEPT OK.
5. A screenshot via `python scripts/shot.py 200` (writes reports/ui_shot.png) shows readable text — say what it shows.
Finish with at most 10 lines.
