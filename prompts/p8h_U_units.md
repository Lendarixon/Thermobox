# U: one physical unit system for world reservoirs and bodies; make the body world live (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Work ONLY inside the current directory (isolated copy with its own git).
Python: `venv\Scripts\python.exe` (link inside your root; if it fails use the codex runtime fallback as before),
env `PYTHONPATH=<cwd>`, `PYTHONIOENCODING=utf-8`.

## Owner's rule (binding)
ONE consistent physical system (physics -> chemistry -> biology -> economy). No conventions, fitted constants or
arbitrary normalisations; every number is cited world data or derived. Trade must be a consequence.

## Problem (measured by the lead, commit f77f1d6)
- Bodies (`docs/BODY_DESIGN.md`, `thermobox/body.py`, `body_model="chnops_v1"`, formation thermodynamics) work in
  tests, but in the real game world no cell holds even one body of S:
  `python -B scripts/body_trade_check.py --seeds 1 --ticks 100 --size medium` ->
  `body genesis shortage ... element=S (no passable cell holds a body of it)`;
  `tests/test_body.py::test_geography_body_ledger` fails for the same reason.
- Cause: there is no common unit system. W2/W3 (`thermobox/world_geo.py`, `thermobox/data/surface_reservoirs.json`,
  report `reports/p8h_W2_reservoirs.md`) compute real relative abundances from rock + solvent + air, then apply ONE
  arbitrary global scale chosen so the land total equals `9*18*n_land` (a leftover of the old ecology's numbers).
  The body profile normalises C to "one parcel" per birth unit. These two scales are unrelated.
  Land means after W3: H 108, O 54, Si 0.03, N 0.0016, C 0.00095, S 0.00015, P 9e-5 per cell.

## Build
1. Define the world scale ONCE, as cited world data in a new section of `thermobox/data/surface_reservoirs.json`
   (or a new `thermobox/data/world_scale.json`): cell area (the map is a planet surface patch: choose km scale and
   say why), accessible depths/columns per reservoir (regolith/soil mixing depth, solvent body depth from
   planet_gen liquid availability, atmospheric column), and the amount of substance of ONE parcel derived from the
   organism the agents are (state what the agents are physically: e.g. human-sized omnivores — use a cited
   whole-body elemental composition, e.g. ICRP reference man, for the birth unit; or keep the microbial profile
   if you argue the agents are microbes — but then everything else, including movement and perception scales, must
   be consistent with that). Reservoir amounts per cell in parcels = real moles / parcel moles. No other scale.
2. Include the missing physically real C/N pools if the chosen reservoirs need them (carbonate rock, dissolved
   inorganic carbon, atmospheric CO2/N2 columns) — cited.
3. Make the formation-thermodynamics ecology run with these absolute amounts. Where the ecology's existing
   coefficients assumed the old numeric range (caps ~18), do NOT re-normalise: identify which process limits
   flux physically (solar budget, weathering rate, diffusion) and report what happens. Keep the numba-accelerated
   ecology fast and keep the solar budget accounting.
4. Bodies: genesis, intake, turnover and fission with the new units; spawn rule (nearest passable cell with the
   atoms, lead commit f77f1d6) stays.
5. Run `python -B scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium` and with
   `--ablation uniform` and `--ablation single`; report population, deaths by physical process, trades per 1000
   ticks, partner surplus stats, limiting elements, ticks/s, ledger errors. If trades are 0, use the logged
   reasons to say where need -> partner -> valuation -> deal breaks (do not add trade rules).
6. Keep `body_model="off"` worlds unchanged: `python -B scripts/accept.py --level hash` -> match;
   `python -B scripts/energy_hash.py` -> 434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0;
   formation hash `python -B scripts/energy_hash.py --ticks 100 --thermo formation --cfg
   chem_elements=real,chem_canonical=fast,n_elements=9` -> 281851e38babde78 / 1872164f5df9e237 / 35c5c17ba6d6605e
   unless geography is involved (that gate does not use geography). If the real-mode geography default world
   (`play.build_game` default, legacy thermodynamics) changes, say how and keep it viable
   (`python -B scripts/play_accept.py --seeds 1,2,3 --ticks 800 --jobs 3 --tag U` OK).
7. All tests in tests/test_body.py (including test_geography_body_ledger), tests/test_planet_gen.py,
   tests/test_world_geo.py, tests/test_terrain.py, tests/test_worldgen.py, tests/test_ecology_formation_perf.py pass.

Files you may edit: thermobox/world_geo.py, thermobox/worldgen.py, thermobox/planet_gen.py, thermobox/data/*.json,
thermobox/body.py, thermobox/sim.py (body/genesis/intake parts only), thermobox/ecology.py (only if the unit change
requires it; keep results bit-identical for non-geography worlds), scripts/body_trade_check.py, tests/test_body.py
(new tests only), NEW reports/p8h_U_units.md. Finish with at most 10 lines.
