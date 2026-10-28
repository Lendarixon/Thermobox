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

Start by harvesting plants with H, then use C to choose a carried compound and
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
| Space | Pause/resume, including while a menu is open |
| 1-5 / +/- | Speed: 1, 2, 4, 8, 16 ticks per simulation batch |
| PgUp/PgDn / wheel | Scroll every exposed knowledge slot |
| F5 / F9 | Save/load `saves/quicksave.npz` |
| Esc / Q | Close menu / quit |

Menus use Up/Down and Enter. Numeric fields start with an editable default;
Backspace removes digits, Enter confirms, Esc cancels. Menus keep the world
running; press Space to plan safely. Manual actions queue until decision turns,
then rules apply in order. Rules support energy_lt, health_lt, inv_has (compound
id with positive quantity), and hungry (energy below 30 times base metabolism),
with every action above. Remove rules in X. The UI evaluates conditions from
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

The map uses only `player_view()`: black cells are unknown, green shows perceived
biomass, blue shows mineral richness, dim cells are last observations, dots are
currently seen agents, and a white ring marks you. Terrain types are displayed
only if exposed by the Sim API; the current API exposes stocks and biomass.
No global ecology/agent arrays or global event log are consulted. On succession,
old cached map observations and queued actions are cleared. Generation counts
player successions. Knowledge is sorted by the API's lazy-decayed confidence;
each exposed slot shows kind, subject, value, confidence, age, source and hops.
Unused/private slots have placeholders; the UI cannot recover memories withheld
by `player_view()`. The event log contains local commands, view messages and deaths.

F5 saves Sim state (including rules) plus `quicksave.ui.json` for generation,
speed and remembered map. F9 replaces the current world. Load only your own local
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
