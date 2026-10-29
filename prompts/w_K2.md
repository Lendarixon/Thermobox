Task K2: reaction barrier from bonds (detailed balance), as an opt-in Chem option. Read docs/KINETICS_DESIGN.md section K2 first and follow it exactly.

Read: thermobox/chem.py (`__init__`, `_energy` 236-248, `formation_energy`, `_reaction` 378-408, `react` 787+, `exchange_reactions` 454-510, `_counts`), thermobox/physics/props.py (`bond_energy`), tests/test_chem_contact.py.
Edit/create ONLY: thermobox/chem.py, tests/test_barrier_bonds.py (new).

1. `Chem(..., barrier="legacy")` new keyword (default legacy, today's formula unchanged). With `barrier="bonds"`: per-bond energy e(type) = minus the per-bond term of `_energy` (legacy energy law) or the per-bond physics bond energy in physics mode; changed bonds = symmetric difference of reactant and product bond-type multisets (type = (min elem, max elem, order)); w = min e over changed bonds, 0 if none; E_TS = max(H_R, H_P) + w with H = sum of formation energies times coefficients; barrier = E_TS - H_R. In physics mode keep dG for the free energy as today; the barrier uses enthalpies. Include `barrier` in the `_thermo_cache` key.
2. Precompute per-compound bond-type multisets once at intern time (store next to `_graphs`) so barrier computation is cheap.
3. tests/test_barrier_bonds.py: (a) default Chem gives exactly today's barriers (compare against a copy of the old formula on 200 random reactions from candidate_reactions/exchange_reactions); (b) bonds mode: for each reaction and its reverse (swap consumes/produces), Ea_f - Ea_r == dH to 1e-12; (c) Ea >= 0; (d) for exothermic reactions Ea == w, does not grow with |dH|; (e) a reaction with identical bond multisets has Ea == max(0, dH).
4. Do not change any other file or caller. `scripts/accept.py --level hash` must match.
Checks: pytest tests/test_barrier_bonds.py tests/test_chem_contact.py -q; scripts/accept.py --level fast --tag K2 and --level hash --tag K2. venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_K2. No git commands.
Answer in at most 8 lines, including the distribution (min/median/max) of bonds-mode barriers vs legacy barriers over the 200 test reactions.
