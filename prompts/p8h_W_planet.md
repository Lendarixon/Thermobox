# W: physically consistent planet generator; biomes only as labels of continuous zones (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Repository root: C:/Users/ninja/Desktop/Thermobox (the current
directory). Python: `venv\Scripts\python.exe`, env `PYTHONPATH=<root>`, `PYTHONIOENCODING=utf-8`. No git commands.
Another worker is editing `thermobox/sim.py`, `contracts.py`, `decide_energy.py`, `genetics.py`, `knowledge.py`
in a separate copy: do NOT touch those files.

## Owner's rule (decides everything)
One consistent physical system; no hard-coded conventions. Biomes are a convention: in reality they are spectra of
complex systems with different compositions. If biomes are described at all, the generator must build a PLANET
(star flux, orbit, axial tilt, atmosphere/greenhouse, elevation, temperature field), pick a SOLVENT and a chemical
BASIS OF LIFE from their properties (like carbon on Earth), and derive continuous ZONE coordinates (e.g.
temperature, liquid-solvent availability, insolation, elevation). Earth biome names are only labels for the ends and
midpoints of that zone compass (nearest reference point), with similar properties. Physics reads the continuous
values, never the label.

## Current state
- `thermobox/terrain.py: generate_planet` makes noise elevation, water, rivers, temperature/moisture in [0,1] and
  assigns biomes by thresholds; `thermobox/world_geo.py` multiplies `eco.cap` by a `biome_hab_map` lookup table
  (conventions) and sets movement roughness from a biome cost map (convention).
- `thermobox/worldgen.py: generate_world(seed, size)` builds the game config (geography on) and computes agent count
  from carrying capacity (`ETA_CAPTURE=0.18` is a fitted convention — keep it working, re-measure, and say how it
  could be derived).
- Chemistry in the game: `chem_elements="real"`, `thermobox/data/real_elements.json` (H C N O F Si P S Cl, bond
  enthalpies kJ/mol, energy unit RT at 298.15 K; simulation temperature T=1.0 is 298.15 K).

## Build
1. NEW `thermobox/planet_gen.py` (pure numpy, deterministic from seed):
   - planet parameters drawn from physically plausible ranges (stellar flux at the orbit, Bond albedo, greenhouse
     forcing, axial tilt, lapse rate): document each as world data with its source/meaning;
   - temperature field in kelvin from radiative balance by latitude (insolation with tilt, annual mean) minus lapse
     rate x elevation; output also in simulation units T/298.15;
   - solvent: choose among real candidates with tabulated melting/boiling points at ~1 atm (NEW data file
     `thermobox/data/solvents.json`: H2O, NH3, HF, CH4, H2S with real values and source) the one that is liquid over
     the largest area of this planet AND can be formed from the real element set; liquid-solvent availability per
     cell from elevation/drainage (reuse terrain rivers/basins) and whether T is inside the liquid range;
   - basis of life: score the real elements by properties derived ONLY from `real_elements.json` (valence >= 3,
     self-bond (catenation) enthalpy relative to RT at the planet's mean T, bonds with H/O/N, number of bond orders):
     report the chosen element (expected: C with the real table) and why;
   - zone coordinates per cell (continuous): temperature, liquid availability, insolation, elevation;
   - labels: Earth reference points in zone space (ocean = liquid surface, ice, tundra, taiga, temperate forest,
     grassland, desert, savanna, rainforest, wetland, alpine) — label = nearest reference point; keep the continuous
     coordinates as the data the simulation uses.
2. `thermobox/terrain.py` / `thermobox/world_geo.py`: geography uses planet_gen. Replace `biome_hab_map` and the
   biome movement cost map with continuous physics: primary productivity potential from insolation x liquid
   availability x temperature kinetics (Arrhenius factor exp(-Ea/(R T)) with Ea derived from the life-basis chemistry
   bond data, normalised at T=1); movement cost from slope and surface (liquid depth / vegetation potential), no
   lookup tables. Keep mass bookkeeping exactly as it is now (`influx_total` adjustment) and keep
   `GeographyLayer.state_dict/load_state_dict` working (save/load).
3. `thermobox/worldgen.py`: expose `planet` info (solvent, life element, mean T in K, zone label shares) in the cfg or a
   companion dict; capacity re-measured.
4. `ui/window.py` (map legend part only) and `ui/game.py` (only where biome names are shown): show zone labels from
   the new labels; add a one-line planet summary (e.g. `Planet: 287 K mean, solvent H2O, life on C`).
5. NEW `tests/test_planet_gen.py`: determinism, temperature decreases with latitude/elevation, solvent liquid range
   respected, life element = C for the real table, label = nearest reference, no biome lookup table in world_geo.
6. NEW `reports/p8h_W_planet.md`: formulas, every parameter's source, sample planet summaries for seeds 1-5,
   measured carrying capacity vs predicted, ticks/s.

## Acceptance (the lead re-runs)
`python -m pytest -q tests/test_planet_gen.py tests/test_worldgen.py tests/test_ui_text.py tests/test_goals.py`;
`python -B scripts/accept.py --level hash` -> match; `python -B scripts/energy_hash.py` -> 434939632baa13b3 /
20730d4f33874240 / dc20c557f783bbc0; `python -B scripts/play_accept.py --seeds 1,2,3 --ticks 800 --jobs 3 --tag W`
-> PLAY_ACCEPT OK. Finish with at most 10 lines.
