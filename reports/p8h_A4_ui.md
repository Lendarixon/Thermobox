# P8H A4 — readable English UI

## What changed

- NEW `ui/text.py`: verbatim `formula_name` and `knowledge_line` (accepted crowd
  helpers) plus `compound_label(chem, cid)`. Element names come from
  `chem.element_symbols` (real chemistry) or letters `A..Z` by index; shared
  formulas get a deterministic `#k` isomer suffix (rank of cid). Elements show
  their bare symbol.
- `thermobox/sim.py` (`player_view` only): each knowledge slot now also carries
  the raw integer `subject_id`; the view dict now carries `symbols` (element
  symbols or `None`). No behaviour/RNG change.
- `ui/game.py`: `memory_lines` renders every slot through `knowledge_line`
  (raw `subject_id`, `width` from `sim.cfg.width`, names via `compound_label`);
  inventory, harvest/consume/trade/react menus, hint line, rule labels and
  condition prompts all use `compound_label`. Every tick after `sim.step` the
  game appends short English lines for the player's own events (consume with
  label + energy change, harvest, waste recovery, react/explore recipe with
  consumed/produced labels, study, own seize / being attacked, own child's
  birth, own death; player trades from `trades_window`) plus readable
  `messages` lines (`Heard N facts from agent #X.`). Only the player's own
  events/trades and `player_view`/`events`/`messages` are read.
- `ui/window.py`: inventory lines use labels; non-geo map footer names element
  symbols (`blue: minerals (A, B, C, ...)`); `text()` truncates with `...` so
  long knowledge lines fit 1280x720.
- `ui/tui.py`: inventory uses labels; added an `Elements:` legend line; long
  knowledge lines truncated with `...`.
- NEW `tests/test_ui_text.py`: real-symbol labels, random-letter labels,
  isomer `#k` suffix, `memory_lines` contains no `[`/`]` tuples, forced-consume
  test asserts an `Ate <label>` event-log line (pattern from
  `tests/test_player_story.py`).

## Before / after text samples

Before (old format strings):

- `01 place   cell 39,9 = [-1,1.7,0]` + `conf 0.930 | age 5 | source -1 | hops 0`
- `Compound 21 (3.40 carried)`, `INVENTORY Compound 21: 3.40`
- Footer: `green: plants | blue: minerals`; event log nearly empty.

After (`scripts/shot.py 200`, `reports/ui_shot.png`):

- `01 Plants at (39,9): 1.7 - seen, 5 ticks ago, 93% sure`
- `05 E2#2 energy yield: 3.53 - heard from #1501, ...`
- `INVENTORY E2#2: 7.81`
- Hint: `You are hungry: press C to eat carried food (E2#2). Starter rules also eat for you.`
- Footer: `blue: minerals (A, B, C, D, E, ...)` (truncated with `...`)
- Event log: `[195] Ate 7.62 E2#2 (energy 22 -> 40).`, `[199] Harvested 7.90 E2#2.`

The screenshot shows all of the above on one 1280x720 frame: readable
knowledge list, labelled inventory, hint with food name, and a live event log.

## Test results

- `pytest tests/test_ui_text.py tests/test_player_story.py -q`: 6 passed.
- `scripts/accept.py --level fast`: 124 passed 0 failed; `--level hash`: match.
- `scripts/energy_hash.py`: seed1 `434939632baa13b3`, seed2 `20730d4f33874240`,
  seed3 `dc20c557f783bbc0` (unchanged).
- `scripts/play_accept.py --seeds 1,2 --ticks 300 --jobs 2 --tag A4`: PLAY_ACCEPT OK
  (SDL 300 frames, TUI 12 frames).
- `scripts/shot.py 200` writes `reports/ui_shot.png` (tick 200, readable text as above).
