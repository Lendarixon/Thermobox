# Playing Thermobox

Run from PowerShell:
```powershell
venv\Scripts\python.exe play.py
```
Default: generated planet, small size (32x32 cells = 32x32 km, 100 founders), seed 1 — ~21 ticks/s; `--size medium` (48x48, 300 founders) runs ~8 ticks/s.

### CLI Flags (`play.py`)
- `--size small|medium|large`: world size (small 32x32 / 100 founders, medium 48x48 / 300, large 64x64 / 600).
- `--seed N`: integer seed for deterministic planet generation (default: 1).
- `--agents N`: override founding agent count (default: founders per size).
- `--legacy`: restore the old fixed world (1500 agents on 48x48, legacy decider, random chemistry).
- `--width W --height H`: custom grid dimensions (overrides size preset).
- `--flags LIST`: enable experimental layers (`geography,modifiers,matter_effects,info_channels,sexes,discovery_metrics,pool,soil,planet,tribes`, or `all`). Default: stable baseline.
- `--tui`: run in terminal without pygame.
- `--headless-test N`: run N frames headlessly (for automated testing).

### The Default World
- **Planet**: A generated planet based on stellar flux, axial tilt, albedo, greenhouse warming, and elevation. Continuous zone coordinates govern climate; zone names (e.g. tundra, savanna) merely label reference climates.
- **Chemistry & Producers**: Solvent (liquid water) and life basis (carbon) are selected from chemical data. Producers run oxygenic synthesis, building plant food from CO2, water, and sunlight while releasing O2.
- **Bodies & Units**: Human-scale CHNOPS organisms (~68.7 kg) on 1 km square cells; 1 tick = 1 hour. Agents burn food aerobically with O2 for metabolic work or dismantle molecules for body elements.
- **Trade & Economy**: Local barter in the same cell. Agents value goods by private marginal utility: trade occurs when one holds what another lacks.

### Screen Panels
- **Status Bar** (top): Paused/running, tick, speed, queued manual actions, autopilot status, and batch progress.
- **MAP** (left): Local view (21x15) or full map (`M`). White ring = you, dot size = agent strength. Black fog is unknown; dim tiles are remembered; green shows plants, blue mineral stocks.
- **Agent & BODY** (middle top): Health, energy, age, position, and CHNOPS element bars in birth units (2.0 = ready to divide). Inventory listed below.
- **GOALS** (middle bottom): 5 lineage objectives and cumulative lineage score.
- **KNOWLEDGE** (right): Observed facts and rumors sorted by lazy-decay confidence (`PgUp`/`PgDn` or mouse wheel).
- **Hint & EVENT LOG** (bottom): Live contextual advice line and the 3 most recent event notices.

### Key Controls
Exact key bindings from the bottom status bar and input handler:

| Key | Action |
| --- | --- |
| Arrows / WASD | Move one cell |
| H / B | Harvest plants directly (`H`) / open harvest menu for biomass or element (`B`) |
| C | Consume carried compound (select compound and quantity) |
| R | React (choose a known chemical reaction) |
| T | Trade (offer carried compound, quantity, and requested good) |
| F | Seize cargo from the nearest agent in your cell |
| E / Z | Experiment to discover reactions (`E`) / Rest to recover health (`Z`) |
| Shift+S | Store carried goods into current cell (lowercase `s` moves south) |
| X | Open delegation rules menu (first matching rule executes) |
| P | Toggle NPC autopilot for player turns |
| Space | Start / pause simulation time (works during menus) |
| F1 | Open / close help overlay |
| M | Toggle local zoom (21x15) vs fitted whole-world map |
| 1 - 5 / + / - | Simulation speed (1, 2, 4, 8, 16 ticks per batch) |
| PgUp / PgDn / Wheel | Scroll knowledge slots |
| F5 / F9 | Quicksave / quickload simulation (`saves/quicksave.npz`) |
| Esc / Q | Close open menu / quit game |

In menus: `Up`/`Down`/`W`/`S` navigate, `Enter` confirms, `Esc`/`X` closes, `A` adds rule, `Backspace` edits numbers.

### Rules, Autopilot, and Goals
- **Autopilot (`P`)**: Delegates decisions to standard NPC utility logic. Manual queued actions take priority.
- **Rules (`X`)**: Custom if-then rules evaluated top-to-bottom. Starter rules eat when hungry, seek plants, and rest when hurt. Editable conditions: `energy_lt`, `health_lt`, `inv_has`, `inv_missing`, `hungry`.
- **Goals**: 5 life milestones: *Survive 500 ticks*, *Raise a child*, *Discover a reaction*, *Complete a trade*, *Store 200 energy*.
- **Lineage Score**: `ticks_alive + 100*children + 50*recipes + 50*trades`, accumulated across all generations. On death, control transfers to an eligible nearby child or a newborn.

### Legacy World (`--legacy`)
Runs the former fixed setup: 1,500 agents on a 48x48 grid, random chemistry graphs, legacy thermodynamics and the legacy decider (no bodies, no producers).

### Honest Limitations
- **Founding Population**: Founders (100 small, 300 medium, 600 large) are a declared initial condition far below the physical carrying capacity of the generated map (tens of millions of human-scale organisms on a 48x48 km medium map; reported in the world config as `capacity_info`).
- **Reproduction Pace**: Human-scale organisms must double their full CHNOPS body mass (reach 2.0 birth units) through intake; binary fission is rare within a typical single play session.
- **Model Approximations**: Certain numbers remain modeling conventions documented in `docs/CONSISTENCY_AUDIT_p8h.md` (e.g., bulk soil depth, open protein turnover applied across all elements, lumped regolith stock).
- **Unbounded energy store**: an organism's free energy has no physical storage limit yet (it should be bounded by body tissue such as fat); well-fed organisms hoard far more than a body could hold, so the 'Store 200 energy' goal is easy in the default world.
- **Population collapse**: the private value of a body element is its procurement cost, without the value of staying alive; abundant essentials (H, O) are neglected and the founders die of element deficiency around tick 1800-2000 (~75-80 game days). Next fix: survival value in element prices.
- **Simulation Speed**: Physical chemistry and agent updates run at ~8 ticks/second on medium maps through the game (measured 7.7-7.9 over 300 ticks).
