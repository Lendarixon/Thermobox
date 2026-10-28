# Playing Thermobox

Run `venv\Scripts\python.exe play.py` from this folder. It opens a 1280x720
pygame window. Default: 1,500 agents, 48x48 cells, seed 1. No network or installs
are required. Options: `--seed 7 --agents 300 --width 32 --height 24`.

If this machine's venv launcher reports a missing Python installation, use:

```powershell
$env:PYTHONPATH = 'C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages'
$env:NUMBA_CACHE_DIR = 'C:\Users\ninja\Desktop\Thermobox\.numba_cache'
$env:NUMBA_NUM_THREADS = '6'
$env:OMP_NUM_THREADS = '6'
$env:OPENBLAS_NUM_THREADS = '1'
& 'C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' play.py
```

Play opens paused with a first-run help overlay. Press Space to start, or F1 to
close/reopen help while staying paused. The line below the map suggests the next
useful action. Default speed is one tick every half-second, with the tick counter
and a progress strip showing time passage. Space pauses even inside a menu.

Three starter rules are already active: below 80 energy (scaled by metabolism),
eat carried biomass food; otherwise seek and harvest plants when hungry without
food; rest below 90% health. Seeking walks toward a useful visible plant patch
if this cell is depleted, and explores using personal visit history if no useful
patch is visible. It does not read hidden resources. These rules also work in
the headless Sim without the UI. X lets you edit, remove, or add rules. Manual
commands override delegation for one decision turn.

P toggles AUTOPILOT, which uses the exact same decision function as NPCs instead
of your rules. It can explore, trade and take risks too; it is not a survival
guarantee. Its ON/OFF state is shown above the map and in your agent panel.
Manual commands still go first. Turn it off with P to return to your rules.

To act manually, harvest plants with H, then use C to choose a carried compound and
quantity to consume. Energy falls over time. Experimenting can discover recipes;
R lists only recipes exposed in your memories. Trade and seizure resolve locally:
another agent must be in your cell. Offers are barter, with no guaranteed buyer.

| Key | Action |
| --- | --- |
| Arrows / WASD | Queue one move |
| H / B | Harvest plants / choose biomass or element |
| C | Choose inventory compound and quantity to consume |
| R | Choose a known reaction |
| T | Choose give compound, quantity, then a known wanted compound |
| F | Target the nearest currently seen agent for seizure |
| E / Z | Experiment / rest |
| Shift+S | Store (lowercase s moves south) |
| X | Open/close rules; Add or A starts a new rule |
| P | Toggle NPC decision logic for your turns (AUTOPILOT) |
| F1 | Open/close help; opening help pauses time |
| M | Toggle readable local map / fitted whole-world map (window) |
| Space | Pause/resume, including while a menu is open |
| 1-5 / +/- | Speed: 1, 2, 4, 8, 16 ticks per simulation batch |
| PgUp/PgDn / wheel | Scroll every exposed knowledge slot |
| F5 / F9 | Save/load `saves/quicksave.npz` |
| Esc / Q | Close menu / quit |

Menus use Up/Down and Enter. Numeric fields start with an editable default;
Backspace removes digits, Enter confirms, Esc cancels. Menus keep the world
running; press Space to plan safely. Manual actions queue until decision turns,
then rules apply in order. Rules support energy_lt, health_lt, inv_has (compound
id with more than 0.01 units), inv_missing, and hungry (energy below 30 times base metabolism),
with every action above. In X, select a rule, then Edit or Remove. Editing replaces
that rule's condition and action; the remaining ordered rules stay in place.
The UI evaluates conditions from
the player's view so inv_has/hungry work with older Sim implementations too.

Rendering targets 30 FPS. Simulation batches start every half-second; a frame
starts no further ticks after its 12 ms simulation budget. Sim.step is atomic
and cannot be interrupted, so a slow individual tick can exceed that budget.
There is no unbounded catch-up. Speed 1 leaves time to choose actions.

Use `python play.py --agents N` to choose the initial population, for example
`python play.py --agents 1000` or `python play.py --agents 1500 --seed 7`.
The recommended default for this PC remains **1500 agents**. The update loop
adapts ticks per frame to its 12 ms budget; speeds 1-5 request 1/2/4/8/16
ticks per batch, not a guaranteed number per frame. Slow ticks reduce the
number that fit. An individual tick cannot be split across rendered frames.

Measured here with SDL dummy video/audio, seed 1, 48x48, normal metrics,
20000 allocated slots, speed 5, 8 warmup frames and 120 measured frames:

| Initial agents | Unpaced FPS | Frame p95 (ms) | Worst frame (ms) |
| ---: | ---: | ---: | ---: |
| 300 | 37.65 | 30.88 | 52.97 |
| 1000 | 29.64 | 37.64 | 59.15 |
| 1500 | 27.25 | 45.44 | 63.48 |
| 3000 | 22.96 | 48.50 | 80.88 |
| 5000 | 18.65 | 66.58 | 125.01 |
| 20000 | 7.87 | 221.71 | 451.61 |

These are unpaced rendering plus simulation costs under concurrent seed-run
CPU load, not monitor/display measurements. All measured 1500-agent frames
were below 100 ms (>=10 FPS capacity), with one simulation tick per stressed
frame. Normal play is paced to 30 FPS and starts batches every 0.5 seconds.
JIT/cache startup is excluded; allow the initial warmup to finish. Later world
complexity can change costs. Use 1000 or 300 for more headroom. Use headless.py
for 20000-agent experiments. Evidence: reports/polish_ui_speed.json; reproduce
with `python scripts/polish_ui_bench.py` using the fallback environment above.
An additional tick-5000 checkpoint with 1539 living agents and 311 observed
chemical classes measured 24.34 unpaced FPS, p95 41.56 ms and maximum 77.59 ms;
all 120 measured frames remained below 100 ms. This checks a mature world too.

The default map fits a player-centered viewport (up to 21x15 cells) to the panel,
so tiles and agents are readable. M switches to the fitted whole world. Zooming
does not reveal anything outside your knowledge. The map uses only
`player_view()`: black cells are unknown, green shows perceived
biomass, blue shows mineral richness, dim cells are last observations, dots are
currently seen agents (larger means stronger), and a white ring marks you. Terrain types are displayed
only if exposed by the Sim API; the current API exposes stocks and biomass.
No global ecology/agent arrays or global event log are consulted. On succession,
old cached map observations and queued actions are cleared. Generation counts
player successions. Initial players receive the same 55-85 energy range and
weak property priors as initial NPCs. A nearby child retains its own energy,
cargo and knowledge on succession. Without a nearby child, a new successor gets
the same 24-energy endowment as an NPC newborn, accounted as boundary energy.
It receives no free inventory or metabolic exemption. Edited or empty rulesets
and the autopilot setting persist across succession.
Knowledge is sorted by the API's lazy-decayed confidence;
each exposed slot shows kind, subject, value, confidence, age, source and hops.
Unused/private slots have placeholders; the UI cannot recover memories withheld
by `player_view()`. The event log contains local commands, view messages and deaths.

F5 saves Sim state (including rules and autopilot) plus `quicksave.ui.json` for generation,
speed, pause state and remembered map. F9 replaces the current world. Load only your own local
checkpoints: Sim uses pickle. Saves are relative to this project, not shell cwd.

Use `python play.py --tui` for the curses-free ASCII fallback, with the same
menus and controls. Uppercase S stores; `[` / `]` also scroll knowledge. Its map
is a player-centered viewport. Terminal input is polled without blocking.

For CI: `python play.py --headless-test 200 --agents 30 --width 12 --height 12`.
It uses SDL dummy video/audio, draws N frames, advances without wall-clock waits,
prints ASCII results and exits. `--tui --headless-test 2` checks ASCII rendering.
Run `python -m pytest tests/test_ui.py -q` for a 200-frame synthetic keyboard
scenario and focused checks for fog, pause, menus, rule evaluation and save/load.
In a restricted workspace, add `-p no:cacheprovider --basetemp=ui/.test-tmp`
to keep pytest's temporary save files inside the project.

Player acceptance is in `tests/test_player_experience.py`: five fixed seeds,
1,500 NPCs on the default 48x48 map, no human actions, 600-tick observation horizon. It checks
an idle-human median of at least 150 ticks, at least four players reaching 400
ticks, and a median no lower than the same worlds' initial NPC cohort medians.
Survivors at 600 are censored, not claimed to have died there. Removing all rules
means manual play: idle rest still spends normal metabolic energy. The tests
also check successor endowments/ledgers, NPC autopilot/manual priority,
save/load, help, editable rules, map fog and dummy-driver layout.

## World layers

Optional simulation layers can be enabled via `WorldConfig` flags:
- `geography=True`: Known map cells are coloured by procedural planetary terrain biomes (ocean, desert, grassland, forest, tundra, mountain, wetland), elevation shading on land, and river network overlays, alongside an on-screen terrain legend. Unknown cells remain black in fog of war; no unvisited cells leak.
- `sexes=True`: The agent status panel displays the player's own biological sex (`F` or `M`), social expression style vector (4 values), and competence profile bars across the 6 action contexts (harvest, react, trade, seize, inform, move) evaluated strictly from the player's own agent row.
- `info_channels=True`: The status panel displays the channel communication success rate (`channel success x%`).
- `matter_effects=True`: The status panel displays the count of known cells containing deposited matter.

When layer flags are disabled, all new layer drawing is skipped and the default plain fog palette and status layout remain unchanged.
