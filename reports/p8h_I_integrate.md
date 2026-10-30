# I — consistent-world integration

Run: `thermobox-playable-8h-20261030`, isolated checkout `.wt/I`.

**Status: incomplete acceptance. The default is wired to the consistent system,
but its physical population cannot be allocated on this machine. No fitted
capture coefficient, population clamp, survival subsidy or trade rule was added.**
The resource calculation below is an upper bound, not an established equilibrium.

## Implementation

- `worldgen.base_config/generate_world` selects formation thermodynamics,
  `chnops_v1`, producers, geography, real elements, the energy decider and fast
  canonicalisation. The config persists `thermodynamics`; `Sim(cfg)` and
  `play.build_game` use it. `headless --world` therefore uses the same engine.
  `play --legacy` keeps the historical construction and hashes.
- `established_population=True` is a declared initial condition in generated
  worlds. Cold laboratory fixtures retain `False`. Each established organism
  records one historical local-food intake through `_record_body_intake`, the
  same adapter called by actual resolution. It records the uncensored census
  and the actually executable route's signed chemical net and upfront work.
  Genesis uses the real resolver's route ordering and molecular activation
  affordability under that organism's genesis energy. Nutrient assembly is
  excluded from chemical feedback exactly as in real intake.
- Historical evidence receives the existing reproduction attenuation, 0.6,
  after ordinary observation attention/noise. Children still use
  `genetics.reproduce_body` (including its existing stochastic selection of
  inherited facts); no newborn-wide reseeding was added. Historical intake
  transfers no current atoms/energy, consumes no RNG draws and emits no intake
  event. No truth access was added to the chooser.
- Player genesis now finds the nearest passable cell with sufficient finite
  stock, with Manhattan distance and stable cell-index ties, before committing
  the body reservation. Previously a random ocean/poor cell could reject Game
  construction. Save/load preserves bodies, observations and recipes.
- **SI correction:** producer edibility now tests activation for one molecular
  event, just as SI intake already did. The previous producer selector compared
  an entire macroscopic parcel's activation with initial free energy. Correcting
  this changes the SI winner from CH2O to **C2H6O**: all selected small fuels can
  ignite molecularly, and ethanol wins the existing energy-per-mass ranking.
  Its real route net is 227.132687 RT/parcel after activation and engine heat.
  Non-SI `search_food` retains its previous default event size and CH2O result.
  This is a dimensional correction, not a survival fit.

## Population: physical budget and the blocking scale mismatch

`ETA_CAPTURE=0.18` and its calibration were removed. `producers.fixation_rate`
is now shared by actual production and its nonmutating capacity preview.
For each land cell the preview includes photons, formation energy,
finite inorganic stock, the same Arrhenius kinetics and N/P/S catalytic factors.

For a neutral genome, let `D` be actual basal plus gene work, `b` its body,
and `M` the mass vector. Replacement and its assembly demand are

```
L = b * k_turn * D / (k_maint * dot(b, M))
W = D + k_syn * dot(L, M)
F[cell] = producers.fixation_rate(cell's actual solar budget)
Y = best actual intake net / input food molecules
N_energy[cell] = F[cell] * Y / W
reserve = b + 2 * decide_period * L
N_elements = min_required_elements(sum_land(stock[cell]) / reserve)
N_bound = floor(min(sum_land(N_energy[cell]), N_elements))
```

The reserve covers birth plus replacement over the two decision intervals of
local harvest/intake. This is a startup reserve, **not** a claimed sustained
mineral influx or a foraging efficiency. The finite SI world has zero external
mineral influx; turnover emissions can recycle. Access/processing/circulation
and the realized endogenous population still have to be measured. Element
stocks are summed before their minimum: no artificial per-cell trade wall
is imposed. Sunlight
does not create atoms.

Medium = 48x48, 1 km cells, existing SI body and stellar data:

| Seed | Food parcels/tick, land | Energy-only bound | Joint resource bound | Arrays, including 4x headroom |
|---|---:|---:|---:|---:|
| 1 | 232,848.37 | 565,386,873 | 69,416,273 | 1,283,368,055,224 bytes |
| 2 | 237,509.57 | 576,704,890 | 77,837,639 | 1,439,062,269,832 bytes |
| 3 | 423,577.33 | 1,028,502,203 | 74,628,459 | 1,379,730,949,992 bytes |
| 4 | 281,231.31 | 682,867,112 | 72,588,195 | 1,342,010,549,160 bytes |
| 5 | 314,210.50 | 762,944,969 | 70,572,196 | 1,304,738,759,648 bytes |

One slot needs 4,622 bytes before other simulation state. Even without 4x
headroom, seed 1's body/agent arrays alone need 320.8 GB. `alloc_agents` checks
available physical RAM before allocating and rejects explicitly; it never
substitutes a smaller population. This protection is operational, not physics.

`play_accept --seeds 1,2,3,4,5 --ticks 2000 --jobs 5 --tag I` was run unmodified:
**PLAY_ACCEPT FAIL**, all five seeds rejected before ticking for memory demand.
Consequently there is no evidence for default-world equilibrium, survival,
uncapped dynamics or >=12 ticks/s. A smaller declared founding population,
a reviewed physical scale change, or a conservative aggregate-population
representation is required before that gate can be met. None was silently
substituted for the requested physical count.

## Tests and checkpoint/controller evidence

- Requested nine test modules plus `test_world_integration.py`: **144 passed**.
- `scripts/accept.py --level hash`: **hash match**, reference was not replaced.
- `scripts/energy_hash.py`: `434939632baa13b3`, `20730d4f33874240`,
  `dc20c557f783bbc0`, exactly as required.
- The new checkpoint test uses actual `Game.save/load` and compares **all**
  agent fields, including conditional body/observation fields, plus recipe
  structures. It also poisons ecology/chemistry and other bodies during
  valuation after historical evidence has been installed; choices are equal.
- Bounded controller smoke: `play_accept --seeds 1 --ticks 32 --jobs 1
  --tag I_bounded -- --agents 8`: **PLAY_ACCEPT OK**, 9 live including player,
  F5/F9 at tick 16 matches, 13.52 ticks/s, SDL 300 frames and TUI 12 frames.
  This short explicit-cohort smoke is not the requested default acceptance.

Only `tests/test_worldgen.py`'s old-default tests were updated: default-physics
assertions now include bodies/formation/history; generator-to-Game wiring uses
an explicitly bounded eight-organism fixture and checks the selected engine;
the small-size construction test specifies eight agents. Resource-bound tests
remain unbounded config calculations. This avoids a terabyte allocation in a
unit test and does not turn the failing unmocked default acceptance into a pass.
No existing body, producer, geography, terrain, goals, UI-text or story test was
changed to weaken its assertions. `ui/` was not edited.

## Trade and biological measurements

Full paired runs are in progress: seeds 1,2,3; 1500 ticks; medium 48x48;
ablations `none`, `uniform`, `single`. Each starts with an explicitly reported
300-organism experimental cohort and 2000 allocated slots. It uses the same
consistent physical engine and established-food observations, but is not the
69–78 million-organism default. Size names in `body_trade_check` now match the
game; its previous medium was 24x24. Global stock/cap totals, cohort/genomes,
body reservations and zero external influx remain paired across ablations.
The single-element fixture conserves atoms and birth mass.

Land stock P/S ratios (min / median / max): seed 1 1.526 / 2.040 / 6.314;
seed 2 1.526 / 2.142 / 6.314; seed 3 1.526 / 1.931 / 6.314. This confirms
relative mineral gradients, not merely total-richness variation. It does not
establish private replacement-price dispersion or complementary trade.

Final per-seed trade, surplus, exposure, rejection and survival results will be
inserted after all paired runs finish. Execution-time predicted surplus is
distinct from later aggregate intake/retention; no realized traded-good profit
or complementary-needs mechanism is claimed from a positive trade count.

## Reproduction environment

`venv/Scripts/python.exe` failed with `No Python at ...Python312/python.exe`.
All checks used the explicitly permitted fallback:
`C:/Users/ninja/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe`,
with `PYTHONPATH=<checkout>;<checkout>/venv/Lib/site-packages`, UTF-8 output and
single-threaded OpenBLAS. `TEMP/TMP` point inside `reports/tmp` because the
sandbox cannot create pytest/controller temp files outside this checkout.
The acceptance script resets PYTHONPATH for UI children; bounded SDL checking
therefore also used a temporary local PYTHONUSERBASE with a `.pth` referencing
the existing venv packages. No packages or UI source were changed.
