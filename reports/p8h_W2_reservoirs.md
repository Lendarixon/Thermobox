# W2: surface element reservoirs (rock + solvent + air)

## What changed
- NEW `thermobox/data/surface_reservoirs.json`: crustal composition (CRC/Rudnick-Gao UCC),
  mafic/felsic end-members (USGS BHVO-2/G-2, Govindaraju), seawater + world-average river
  dissolved loads (Pilson/Livingstone/Meybeck), Earth-like air column (Trenberth/NOAA, scale
  height 8.5 km), documented process parameters, calibration baseline 18.0 (= measured pre-W2
  land-mean cap/element: 20.4/13.9/19.0 for seeds 1-3 medium).
- `thermobox/world_geo.py`: real-elements mode sets `eco.cap` from
  `surface_reservoir_moles()` = rock (end-member mixing from elevation/slope x exposure from
  slope/rivers x liquid x weathering kinetics) + solvent (own atoms + dissolved, land =
  dilute river water, ocean = seawater, both x liquid availability) + atmosphere (N2/O2/CO2/H2O
  column x surface pressure, pCO2 scales with greenhouse_K). Each element is divided by its own
  land mean (absolute moles span ~6 decades; biology sees availability relative to demand),
  land cells set to baseline 18.0/element, ocean cells to the same per-element mean
  (own-domain calibration). `stock = 0.7*cap`, influx bookkeeping unchanged. Oceans get the
  solvent reservoir (no forced 0); agents still moved to/stay on land. Non-real mode keeps the
  exact legacy path (random-mode tests untouched).
- `thermobox/worldgen.py`: `n_hab` counts land cells with food cap > 0 (oceans now stocked).
- `tests/test_planet_gen.py`: +5 tests (tables cited, equal-means calibration, CV/correlation/
  limiting diversity, liquid-ocean caps + agents on land, determinism).

## Spatial scarcity, land cells, medium worlds (canonical order H C N O F Si P S Cl)
| seed | CV per element | P-N | P-C | N-C | limiting shares (land) |
|---|---|---|---|---|---|
| 1 | 0.76 0.76 0.19 0.76 1.40 1.34 1.27 0.82 0.79 | 0.34 | 0.71 | 0.24 | N 0.30, F 0.55, Si 0.04, P 0.12 |
| 2 | 0.90 0.91 0.17 0.90 1.56 1.52 1.48 0.98 0.94 | 0.35 | 0.73 | 0.42 | N 0.29, F 0.57, Si 0.03, P 0.12 |
| 3 | 0.55 0.56 0.16 0.55 1.32 1.23 1.14 0.62 0.59 | 0.24 | 0.65 | 0.41 | H 0.02, N 0.25, F 0.45, Si 0.07, P 0.19, S 0.03 |
Ocean cells: P-scarce, Cl/S-rich seawater pattern; limiting N ~0.6 / F ~0.4 (pressure+dissolved).
H/C/O lock to water (corr 1.00, one molecule); S-Cl 0.94-0.97 (shared sea-salt source, split by
mafic rock S vs river dilution); N nearly uniform (CV ~0.17, atmosphere); rock elements
F/Si/P carry geology (CV 1.1-1.6, P-Si 0.96-0.97, F-P 0.90-0.93 from opposed end-members).

## Scale / conservation
Land mean 18.0/element/cell by construction (pre-W2: 20.4/13.9/19.0). Land totals
174k/188k/183k; oceans add a comparable seawater pool (~185-199k). Ledger drift 0 (init) and
<1e-6 after 500 medium ticks; raw-Sim viability seeds 1-3: start 189/204/199, min
122/132/159, end 128/135/183, never extinct/capped.

## Acceptance
- `pytest tests/test_planet_gen.py tests/test_worldgen.py tests/test_goals.py tests/test_ui_text.py`: 33 passed.
- `accept.py --level hash`: match (legacy c7173d98e10e4005a314547fbb340111fb0cbd9f, pool 22b3f0d6...).
- `energy_hash.py`: 434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0 (unchanged).
- `play_accept --seeds 1,2,3 --ticks 800 --jobs 3 --tag W2`: PLAY_ACCEPT OK
  (seed1 alive 190->132, seed2 205->86, seed3 200->165; save/load same-state; sdl+tui smoke ok).
- Known pre-existing failures outside the gate (worker W terrain `planet`-dict comparisons):
  `test_terrain.py` (4), `test_world_geo.py::test_determinism_same_seed`, `::test_state_roundtrip_and_metrics`.
  `test_world_geo.py::test_cap_zero_on_ocean...` still passes (random mode keeps legacy zero-ocean path).

# W3: global-scale reservoirs + restored terrain contract (2026-10-30)

## Defect 1: old contract restored
- `thermobox/terrain.py generate_planet` returns ONLY arrays again (documented
  contract: elevation/water/river/coast/temperature[0,1]/moisture[0,1]/biome 0..6/
  roughness/mineral, all legacy draws in legacy order). The nested `planet` dict
  is gone from the return value; the W physics lives under NEW array keys
  (`temperature_K` + `temp_K` alias, `insol`, `liquid`, `zone`, `zone_label`)
  and the separate function `planet_for(seed, w, h, elevation, water, river, coast)`.
  Legacy climate/biome/roughness blocks (`biome_cost_map`) match the pre-W
  generator; physics extras consume no legacy RNG draws (planet seed drawn at
  the end for Generator inputs).
- `thermobox/world_geo.py`: planet kept as layer attribute `self.planet`
  (recomputed via `planet_for`, same seed convention cfg.seed+1000); kinetics and
  the weathering gate read `temperature_K`/298.15; metrics/state round-trip the
  planet attribute (old nested saves load via back-compat pop). Non-real mode keeps
  the legacy zero-ocean path with continuous productivity habitability.
- `thermobox/worldgen.py planet_info_from_cfg` uses `planet_for` + `zone_label`.

## Defect 2: ONE global scale factor (owner consistency rule)
- `world_geo.on_init` real mode: `cap = reservoir_moles * scale` with a single
  scalar per world, `scale = 9*baseline*n_land/sum(land reservoir moles)`
  (baseline 18.0 kept in `surface_reservoirs.json`; comment/calibration note
  rewritten: the per-element =18.0 convention is removed). Ocean cells use the SAME
  scalar (no per-element, no per-domain calibration). `stock = 0.7*cap`.
- Scales: seed1 0.00381, seed2 0.00429, seed3 0.00324. Land totals 173988/188406/
  183060 (= 9*18*n_land exactly; W2: 174k/188k/183k). Planet-wide totals
  1635183/1949114/1489447 (ocean concentrated seawater pool, ~8-10x land;
  W2 planet-wide ~360-390k: same order of magnitude, honestly larger).
- CV and cross-element correlations are EXACTLY the W2 values (global scalar
  cancels): seed1 CV 0.76 0.76 0.19 0.76 1.40 1.34 1.27 0.82 0.79, P-N 0.34,
  P-C 0.71, N-C 0.24; seed2/3 likewise (= W2 table). Per-element normalized
  limiting diversity unchanged (n_sig>=3 kept).

## True abundances, medium worlds (canonical H C N O F Si P S Cl), land means
| seed | H | C | N | O | F | Si | P | S | Cl |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 107.9 | 0.000952 | 0.001585 | 54.05 | 0.000165 | 0.0342 | 9.21e-05 | 0.000153 | 0.000242 |
| 2 | 107.9 | 0.000955 | 0.001858 | 54.06 | 0.000199 | 0.0395 | 9.84e-05 | 0.000152 | 0.000247 |
| 3 | 107.9 | 0.000948 | 0.001387 | 54.05 | 0.000137 | 0.0295 | 8.43e-05 | 0.000152 | 0.000237 |
H/O dominate by ~6 orders over P (solvent water); Si next (rock); N/C trace.
Solvent H2O, life C, mean T 285.4/284.9/292.7 K (unchanged from W).

## Body-relative limiting (docs/BODY_DESIGN.md birth profile C1 H1.76 O0.46 N0.23 P0.0233 S0.00749)
Limiting element per land cell = argmin(cap/need) over CHNOPS (F/Si/Cl need 0):
seed1 C 0.67 / P 0.33; seed2 C 0.58 / P 0.42; seed3 C 0.81 / P 0.19.
Carbon (need 1.0 vs cap ~0.001) limits most land; phosphorus (need 0.023 vs cap
~9e-05) limits the remainder. H/O/N/S never limit.

## Food rule (pre-P1, selected BEFORE geography from default caps: unchanged by W3)
seed1 food H-H (cid 9, exergy 175.88, geo mean cap 471.6); seed2 food O-O 2-bond
(cid 17, exergy 199.68, cap 281.1); seed3 food N-N 3-bond (cid 13, exergy 381.20,
cap 0.00168). No re-normalisation applied per task: viability decided by runs.

## Acceptance
- `pytest -q tests/test_terrain.py tests/test_world_geo.py tests/test_planet_gen.py tests/test_worldgen.py tests/test_goals.py tests/test_ui_text.py`: 57 passed.
- `accept.py --level hash --tag W3`: match (legacy c7173d98e10e4005a314547fbb340111fb0cbd9f, pool 22b3f0d6...).
- `energy_hash.py`: 434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0 (unchanged).
- `play_accept --seeds 1,2,3 --ticks 800 --jobs 3 --tag W3`: PLAY_ACCEPT OK
  (seed1 alive 190->199 min 156, seed2 205->169 min 160, seed3 200->183 min 83;
  save/load same-state; sdl 300 + tui 12 frames ok). Default game world sustains
  a population under true abundances; no food-rule failure to report.
