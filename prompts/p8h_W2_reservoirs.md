# W2: surface element reservoirs from the planet (rock + solvent + air) instead of random abundances (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Repository root: C:/Users/ninja/Desktop/Thermobox (current directory).
Python `venv\Scripts\python.exe`, env `PYTHONPATH=<root>`, `PYTHONIOENCODING=utf-8`. No git commands.
Do NOT touch `thermobox/sim.py`, `contracts.py`, `decide_energy.py`, `genetics.py`, `knowledge.py`, `chem.py`,
`ecology.py` (another worker owns them). Files you may edit: `thermobox/planet_gen.py`, `thermobox/world_geo.py`,
`thermobox/worldgen.py`, `thermobox/terrain.py`, NEW `thermobox/data/surface_reservoirs.json`,
`tests/test_planet_gen.py`, NEW `reports/p8h_W2_reservoirs.md`.

## Owner's rule
One consistent physical system: physics -> chemistry -> biology -> economy. No random abundances, no lookup tables
standing in for physics. Element availability in a cell must follow from what the planet's surface is made of.

## Now
`ecology.py: Ecology.__init__` sets `eco.cap[cell, e] = 40 * elem_rarity[e] * (0.2 + 1.6 * smooth_noise)` where
`elem_rarity` in real-element mode is a uniform random draw (a convention) and the noise is independent per
element. `world_geo.py` then scales cap by productivity and adds `mineral` richness (noise patches) — also
convention-like. `planet_gen.py` (new, commit c... "W planet generator") already gives temperature, solvent (H2O),
life basis (C), liquid availability, elevation, rivers per cell.

## Build (in `world_geo.on_init`, using planet_gen)
Per cell, the accessible element reservoir = sum of three physically identified sources, each a composition vector
over the real elements (H C N O F Si P S Cl) from cited world data in `surface_reservoirs.json`:
1. Rock / regolith: crustal composition (e.g. CRC/Rudnick-Gao upper continental crust mass fractions converted to
   mole fractions by atomic mass) with spatial variation from geology that planet_gen/terrain already produce
   (mountains/ore bands expose different rock: e.g. mafic vs felsic end-members with different P, S, F, Cl, Si
   — cite end-member compositions), weathering exposure from slope/rivers.
2. Solvent: where liquid solvent is available (planet_gen liquid availability), the solvent's own atoms (H2O -> H,O;
   if the solvent were NH3 -> N,H) plus dissolved ions/gases from cited seawater/freshwater composition (C as
   bicarbonate, S as sulfate, Cl, F, P traces, N).
3. Atmosphere: column composition (cite a reference, e.g. N2/O2/CO2/H2O vapour for an Earth-like planet; the
   generator may vary partial pressures within plausible ranges as planet parameters) — nearly uniform, giving C and
   N everywhere but at low accessible amounts per cell.
Scale: keep the planet-wide total of `eco.cap` and `eco.stock` the same order as now (so ecology and agents keep
working), set `eco.cap` from the reservoir and `eco.stock = 0.7 * cap` like before, and keep the existing
`influx_total` mass bookkeeping exactly (ledger drift must stay ~0). Ocean cells: decide physically (solvent
reservoir) instead of forcing cap 0, but keep agents on land as now.
Report the resulting spatial scarcity: per element, coefficient of variation across land cells and the correlation
between elements (CHNOPS especially P vs N vs C) — the body model needs regions with DIFFERENT limiting elements.

## Acceptance (lead re-runs)
`python -m pytest -q tests/test_planet_gen.py tests/test_worldgen.py tests/test_goals.py tests/test_ui_text.py`;
`python -B scripts/accept.py --level hash` -> match; `python -B scripts/energy_hash.py` unchanged
(434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0); `python -B scripts/play_accept.py --seeds 1,2,3 --ticks 800
--jobs 3 --tag W2` -> PLAY_ACCEPT OK. Report with numbers. Finish with at most 10 lines.
