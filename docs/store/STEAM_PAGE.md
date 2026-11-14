# Thermobox — Steam store text (draft, W25)

Every claim below is backed by a file path or a measured number; the evidence table at the
bottom maps each claim to its source. Numbers marked **[M]** were measured for this document
by the scripts in `docs/night_1114/w25_*.py` (commands and raw output in `W25_report.md` §2).
Anything the game does not do yet is listed under "Not in Early Access yet" and is not
promised elsewhere.

---

## Short description (≤300 characters)

> A planet generated from physics: star, orbit, atmosphere, oceans, real elements. Organisms
> are bodies of matter that eat, barter and reproduce; every death has a cause the simulation
> recorded. Watch one world evolve at 1×–64×, or read what happened.

Character count: 249 (counted with `len()` — see `W25_report.md` §3).

---

## Long description

### What this is

Thermobox generates a planet and lets it run. The planet is not authored: a seed draws the
star (mass, temperature, luminosity), the orbit, the planet's gravity, the atmosphere
(pressure, greenhouse optical depth, gas species), the day and year length, and the terrain.
The solvent and the element life is built from are then chosen by scoring real chemical
properties against that planet's temperature — not assigned from a biome table. In the
reference world the result is a 6073 K star, a 285 K planet, water as solvent and carbon as
the basis of life, because those scored highest for that world's conditions
(`thermobox/planet_gen.py:118-320`; measured values in `W25_report.md` §4).

On that planet, organisms are **bodies**: a store of elements (C, H, N, O, P, S) that wears
away every tick and must be replenished by eating and by trading. A body's condition is
`min(1, body/birth)` per element — the limiting element (Liebig's law) is whatever is
shortest. There is no health bar and no hunger meter: an organism chooses among actions by
estimating the energy each one would yield for *its own* body, and that estimate is recorded.

### What makes it different

**The behaviour is a consequence, not a script.** Births are not a "reproduce" rule with a
cooldown: a body splits when its mass reaches twice its birth composition, and the child's
composition comes from the same element set (`thermobox/genetics.py:173-237`,
`thermobox/sim.py:2812-2834`). Trades are not a UI action: an organism offers what it has
surplus of and wants what its own deficit says it lacks, and the partner accepts only if the
exchange is positive by *its* own valuation (`thermobox/sim.py:2886-2900`). Deaths carry a
recorded cause — the simulation knows which one happened (`thermobox/sim.py:2363`; the
in-game feed shows e.g. `Death #59 — starve`).

**Mass and energy are conserved and checked.** The engine keeps a ledger of total mass,
per-element mass and energy. In the reference world after 300 ticks the mass drift is
−8.6e-16 relative, the worst per-element error 2.9e-11, and the energy balance error 2.8e-3
in engine units **[M]**. Conservation is a test, not a design intention.

**One explanation per decision, readable.** Click any organism and its card shows what it
weighed: the candidate actions, the energy each was expected to yield in kJ, the one chosen,
its limiting element and how many hours of energy it has left. That trace comes from the
planner that actually decided (`thermobox/godot_bridge.py:634-698`,
`godot/scripts/ui/ObserverDecision.gd`).

**A seed is a world.** Terrain is a pure function of the seed, and a checkpoint saves the
simulation state so you can reload it (`save`/`load` RPC, `godot/scripts/menu/PauseMenu.gd`).

### What you can do now

- Start a world from a typed seed or a random one; two sizes (small, medium).
- Start the **Reference world** — the preset chosen by measuring 24 seeds and taking the one
  that neither died out nor hit the population ceiling (`thermobox/presets.py`,
  `docs/night_1114/W6_report.md`).
- Watch at pause / 1× / 4× / 16× / 64×; one tick is one hour of world time.
- Click an organism: body composition, limiting element, energy, generation, name, last
  decision and its candidate list.
- Follow one organism with the camera; click a line in the event feed to fly to where it
  happened.
- Read the world chronicle and the map overlay.
- Save and load worlds; change language (English/Russian), window mode, render scale, vsync,
  volume, camera sensitivity; hide the first-run hints permanently.
- Turn on the climate layer (`--flags ...climate`) and read the precipitation, wind,
  temperature and lightning data the server exposes. It is off by default: see below.

### Not in Early Access yet

This is a list of what is missing, not a roadmap promise.

- **You do not play as an organism in the 3D client.** The observer is a viewer: there is no
  in-world player character, no inventory UI and no build mode in the 3D client. A
  player-agent exists in the simulation engine (`--no-player` disables it) but the observer
  does not expose its controls.
- **Climate is off by default.** It runs (lightning, precipitation, wind, fire) but costs
  about 2.2× the wall time per tick: 4.86 ticks/s with it against 10.52 without, on the
  reference world over 100 ticks **[M]**. Until that is fixed it is a flag, not the default experience.
- **Wind is capped by the grid, not by physics.** With 1 km cells and 1 h ticks the explicit
  advection scheme is stable only up to 0.28 m/s, so wind is a weak drift, not weather. This
  is documented, not hidden (`docs/night_1114/W18_report.md` §3).
- **No fire has been observed in the reference world.** The fire model runs, but the
  reference world's background temperature never reaches the kinetic threshold; the climate
  demo measured 0 burned cells over 100 ticks (`docs/night_1114/W18_report.md` §2).
- **No technology, no money, no language.** Trade is direct barter of substances; there is no
  currency and no emergent language. There is no tech tree and no crafting beyond the
  chemistry's own reaction routes.
- **No violence observed.** The code path exists but no world measured so far produced a
  violent death (`docs/night_1114/W6_report.md` §6).
- **Performance is CPU-bound and modest.** The reference world runs at 7.5–8.1 ticks/s on the
  development machine (small, 32×32 cells, ~100–230 organisms); the medium world (48×48) runs
  at 5.03 ticks/s over its first 100 ticks **[M]**. There is no GPU simulation of bodies.
- **Two sizes only** (small, medium). `large` exists in the config but the menu does not offer
  it (`godot/scripts/menu/MainMenu.gd:18`).
- **The event feed lags under fast simulation.** The client pulls the event list once per
  rendered frame, while the simulation keeps only its last 5000 events. At 64× the server
  produces more events per frame than the feed can ingest, so the feed skips stretches of the
  record (in a 300-tick run the feed held 384 entries against 285 trades, 87 births and 8
  deaths it had seen, while the simulation's own counters read 165 births and 33 deaths).
  The counters in the top bar are always current; the feed is a tail, not a complete log.
  Measured, see `W25_report.md` §5.
- **Windows x64 only.**

---

## Feature list (6 bullets, each with its evidence)

1. **A planet derived from physics, not from a biome table.** Star, orbit, gravity,
   atmosphere and temperature come from a seed; solvent and life element are scored from real
   element data. Evidence: `thermobox/planet_gen.py:118-409`; reference world = 6073 K star,
   285 K mean, H2O solvent, C basis, 101 552 Pa atmosphere (**[M]**, `W25_report.md` §4).
2. **Organisms are element bodies with a limiting element.** No health bar; condition is
   `min(1, body/birth)` per element. Evidence: `thermobox/body.py:42-50`,
   `thermobox/sim.py:791-795`; measured at tick 300: 233 alive, 165 births, 33 deaths, deepest
   generation 4 **[M]**.
3. **Reproduction by splitting mass, not by a cooldown.** A body splits when it holds twice
   its birth composition; the child inherits a recombined body gene. Evidence:
   `thermobox/genetics.py:173-237`, `thermobox/sim.py:2812-2834`.
4. **Barter without money, accepted only when positive for both sides.** Evidence:
   `thermobox/sim.py:2886-2900`; the reference sweep measured 22 501 trades in 1500 ticks, of
   which 67.7% reduced a predicted element deficit for both partners
   (`docs/night_1114/W6_report.md` §3 — W6's measurement, not re-measured here).
5. **Every decision is explainable from the trace that produced it.** Candidate actions with
   expected energy in kJ, the chosen one, the limiting element, remaining energy hours.
   Evidence: `thermobox/godot_bridge.py:634-698`, `godot/scripts/ui/ObserverDecision.gd`; a
   live `agent` RPC at tick 19 returned `chosen: consume, expected 23 381 kJ` against a `move`
   candidate at 10 968 kJ (**[M]**).
6. **Mass and energy conservation enforced and measured.** Evidence: the ledger in
   `thermobox/ledger.py`; reference world at tick 300: mass drift −8.6e-16, element error
   2.9e-11, energy balance error 2.8e-3 **[M]**; the 24-seed sweep rejected no world on
   conservation, worst mass drift 1.27e-14 (`docs/night_1114/W6_report.md` §2).

---

## Tags

Recommended set (10): `Simulation`, `Sandbox`, `Artificial Life`, `Procedural Generation`,
`Physics`, `Economy`, `Colony Sim`, `God Game`, `Singleplayer`, `Early Access`.

Do not use `Base Building`, `Crafting` or `Strategy` until those systems exist in the client.

---

## System requirements (measured on the build in `dist/`)

| | Minimum | Recommended |
|---|---|---|
| OS | Windows 10 64-bit | Windows 11 64-bit |
| Processor | x64, 4 cores | x64, 6+ cores |
| Memory | 4 GB RAM | 8 GB RAM |
| Graphics | Direct3D 12 / Vulkan 1.2 capable GPU | discrete GPU, 2 GB VRAM |
| Storage | 600 MB available | 600 MB available |
| Additional | — | SSD for save/load |

Basis for the numbers (all **[M]** unless noted):

- Install size: `dist/Thermobox` is 335 MB on disk (exe 113.6 MB + bundled Python runtime
  227.5 MB, of which numpy 34 MB + numba 30 MB + llvmlite 116 MB); the zip is 121.1 MB
  (`dist/build_info.json`). 600 MB leaves room for saves and shader cache.
- Memory: the simulation server's working set is 101.3 MB after world creation and 181.4 MB
  after 300 ticks on the reference world (small). The 3D client's own RAM and GPU memory were
  **not measured** — the 4 GB / 2 GB figures are conservative allowances, not measurements.
- CPU: the server is single-threaded Python with numpy/numba kernels; tick rate 7.51–8.08
  ticks/s on the 8-core development CPU. Core count is a recommendation, not a requirement.
- Graphics: the client is Godot 4.7.2 (Forward+). The build was verified rendering on one
  machine only; no GPU model has been tested as a minimum.

---

## Evidence table

| Claim | Source |
|---|---|
| Star/planet/atmosphere derived from seed | `thermobox/planet_gen.py:118-409` |
| Reference world numbers (6073 K, 285 K, H2O, C, 101 552 Pa) | `W25_report.md` §4; `docs/night_1114/w25_planet.py`, `w25_ow.py` |
| Body condition = min(1, body/birth) | `thermobox/body.py:42-50` |
| Births by mass doubling | `thermobox/genetics.py:173-237`, `thermobox/sim.py:2812-2834` |
| Barter acceptance rule | `thermobox/sim.py:2886-2900` |
| Trade statistics (22 501, 67.7%) | `docs/night_1114/W6_report.md` §3 (W6's measurement) |
| Death cause recorded | `thermobox/sim.py:2363` |
| Decision trace fields | `thermobox/godot_bridge.py:634-698` |
| Live decision example | `W25_report.md` §5 (`w25_agent.py` output) |
| Ledger at tick 300 | `W25_report.md` §2 (`w25_measure.py` output) |
| Tick rate with/without climate | `W25_report.md` §2 (`w25_climate_cost.py` output) |
| 24-seed sweep, conservation gate | `docs/night_1114/W6_report.md` §2 |
| Wind CFL cap 0.28 m/s | `docs/night_1114/W18_report.md` §3 |
| Fire: 0 cells burned in demo | `docs/night_1114/W18_report.md` §2 |
| Sizes offered by the menu | `godot/scripts/menu/MainMenu.gd:18` |
| Build sizes | `dist/build_info.json`, `du -sh dist/Thermobox` |
| Feed lags at 64× (384 entries vs 165 births / 33 deaths) | `W25_report.md` §5 (`w25_deaths.py` output) |
