# P1 (main repository version)
Repository root: C:/Users/ninja/Desktop/Thermobox (current directory). Python venv\Scripts\python.exe, env PYTHONPATH=<root>, PYTHONIOENCODING=utf-8. No git commands.
Another worker (task U) owns: thermobox/world_geo.py, worldgen.py, planet_gen.py, thermobox/data/*.json, thermobox/body.py, and the body/genesis/intake parts of sim.py. Do NOT edit those. You may edit: thermobox/ecology.py, thermobox/sim.py (food selection in Sim.__init__ and ecology wiring only), thermobox/chem.py (only a helper for the food search if needed), NEW thermobox/producers.py, NEW tests/test_producers.py, NEW reports/p8h_P1_producers.md.

## Owner's rule (binding)
ONE consistent system: physics -> chemistry -> biology -> economy. No conventions, lookup tables, fitted constants or
special cases. Every number is world data with a source, or derived. Trade and settlements must later be
consequences, never rules.

## Problem (measured by the lead)
Food is "the homodimer of the most abundant element with the best exergy x cap" (`sim.py` Sim.__init__ food
selection; `ecology.py` `food_element`, `bio_cids`, Lotka-Volterra `_biology` / `_biology_formation` with coefficients
0.16/0.002/0.02/0.6/0.025 and a 0.32 sunlight factor). In the real-element game world this makes agents eat N2
(triple bond, the most inert molecule) or F2/O2 "as food" — physically absurd. See `docs/CONSISTENCY_AUDIT_p8h.md`
items 1-2 and `docs/BODY_DESIGN.md` (elemental bodies, already implemented in this copy: `thermobox/body.py`,
`body_model="chnops_v1"`, formation thermodynamics intake). The planet generator (`thermobox/planet_gen.py`) picks
the solvent (H2O) and basis of life (C) from data.

## Build (opt-in where needed so legacy/energy hashes stay identical)
1. Producers: primary production converts the cell's accessible inorganic matter (CO2-equivalent C, solvent H2O,
   plus the producer's own CHNOPS needs: N, P, S from the cell stock) into producer biomass and releases O2, paying
   the uphill formation enthalpy from the cell's solar budget. Rate limited by photon supply (cell sunlight, mean
   photon energy of the star's spectrum and photons per C fixed: world data, cite), by Liebig nutrient limits
   (producer stoichiometry, e.g. Redfield C106:N16:P1 or the body profile, cite) and by temperature kinetics
   (planet temperature field, same Arrhenius form as planet_gen). Replace the Lotka-Volterra coefficients in the
   formation path; if a grazer pool remains it must also follow the same mass/energy laws or be removed.
2. Food: the producer biomass compound(s) are DERIVED, not named: search small graphs of the life element with H and
   O (and N where the producer stoichiometry needs it) that (a) are formable from the cell's inorganic matter with a
   positive solar-paid route and (b) release the most energy per mass when oxidised by the available oxidant with
   the formation engine. Report which compound wins for seeds 1-5 (expected: a carbohydrate-like CH2O unit).
3. Respiration: agents consuming food use the existing formation intake (activation per elementary event, oxidant
   assembled from cell stock — commit 4cbcc74) so O2 produced by producers is what consumers burn; CO2/H2O return to
   the cell. Element N/P/S for bodies come from food stoichiometry and minerals — so different regions lack
   different elements (the body model then values them).
4. Keep mass conservation per element and the energy ledger (check `sim.ledger()`), determinism, and speed (the
   formation ecology is numba-accelerated in `ecology.py`; keep it fast: >= 30 ticks/s on 48x48 with ~200 agents).
5. NEW `tests/test_producers.py`; NEW `reports/p8h_P1_producers.md` (formulas, data sources, which food compound wins,
   O2/CO2 cycle balance over 1000 ticks, population, trades with/without ablation via `scripts/body_trade_check.py`).

## Acceptance (lead re-runs)
`python -B scripts/accept.py --level hash` -> match; `python -B scripts/energy_hash.py` -> 434939632baa13b3 /
20730d4f33874240 / dc20c557f783bbc0; all tests in tests/test_body.py tests/test_producers.py
tests/test_ecology.py tests/test_ecology_formation_perf.py tests/test_ledger.py pass;
`python -B scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium` population survives, ledger mass
error < 1e-3 relative. Finish with at most 10 lines.
