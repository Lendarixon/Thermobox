# Unified reaction kinetics (design, lead Claude, 2026-10-29)

Owner question: why is ignition a rule instead of following from material properties? Answer: it should; fire is oxidation. This document replaces the fire-specific path with one kinetics law for all matter in the pool.

## Conventions removed (all in `thermobox/world_pool.py` unless noted)
| Today | File:line | Replaced by |
|---|---|---|
| `ignition_T=1.6` on top of the barrier: `T >= max(barrier, ignition_T)` | 67, 1278, 1399 | nothing: Arrhenius rate plus local heat balance; ignition = thermal runaway |
| fire-only path: `fire_rxns`, `_probe_fire_cid`, `_refresh_fire_search`, `_hot_cells`, `_burn_cell` | 421-470, 1248-1400 | one `kinetics.step` for every pair of species present |
| oxidiser chosen as "dimer of the commonest element" and paired explicitly | 311, 405-455 | the atmosphere is matter present in each cell; who reacts with whom follows from what is present |
| barrier `0.1 + 0.15*sqrt(n) + 0.25*abs(dG)` (rises with exothermicity: backwards) | chem.py:399/402 | transition-state barrier from bonds (below) |
| whole cell heated as one body (after H1 its C ~1000, so nothing ignites) | H1 | each lump has its own heat; lumps exchange heat with the cell by the same conductance law as cell edges |

Not in this step (named so they are not forgotten): burn damage `0.02*(T-tolerable_T)` (needs the body as matter, K4); digestion efficiency 0.8/0.95 in `sim.py`; 30% of -dG dissipated in `chem.react` (chem.py:792); the 32-bond enumeration limit in `exchange_reactions`; the bond energy law itself (chem.py:236-248) is the world's physics law (class P), kept.

## K2: barrier from bonds (chem.py, option `barrier="bonds"`, default `"legacy"`)
- Bond type = (sorted element pair, order); bond energy e(type) = minus the per-bond term of `_energy` (positive for a stable bond; physics mode: `physics.props.bond_energy` per bond).
- Changed bonds = symmetric difference of the reactant and product bond-type multisets. w = min e over changed bonds (the weakest bond that must break or form at the transition state); w = 0 if the multisets are equal.
- Transition state energy E_TS = max(H_R, H_P) + w. Forward barrier Ea_f = E_TS - H_R, reverse Ea_r = E_TS - H_P. Hence Ea_f - Ea_r = H_P - H_R = dH exactly (detailed balance), Ea >= 0, exothermic Ea = w, endothermic Ea = dH + w. No tuned constants.

## K3: unified kinetics in the pool (option `kinetics="unified"`, requires `thermodynamics="formation"` and `heat_capacity="composition"`; default `"threshold"` = today)
K3a, lump heat: every lump slot (cell, k) carries heat U_lump with C_lump = 3*K_B*atoms(cid)*qty (same Dulong-Petit law as H1); the cell's own C counts only non-lump matter. Heat exchange lump <-> cell: Q = diffusion_rate * C_l*C_c/(C_l+C_c) * (T_l - T_c) per tick (the existing edge law). Moving a lump moves its heat with it. Agent `heat()` deposits into a chosen lump.
K3b, reactions: each tick, for each cell, for each unordered pair of present species (lumps and the cell's atmosphere share, including a species with itself), take `chem.exchange_reactions(a, b)` (deterministic, cached per pair). Rate per tick k = exp(-Ea / T_local), T_local = C-weighted mean temperature of the reacting lumps; extent = k * min(q_a/nu_a, q_b/nu_b), limited so no quantity or heat goes negative. Products appear as lumps; reactants' heat plus released heat (-dH*extent; negative for endothermic) goes to the product lumps. Mass and energy close exactly (U_lumps + U_cells + formation energies + exported heat).
Expected emergent behaviour (to be measured, not assumed): a small exothermic lump next to oxidiser heats itself if heat generation beats exchange with the cell; above a critical temperature this runs away (Semenov ignition). Whether anything burns at ambient T is decided by the world's bond-energy scale vs T_AMBIENT (one physical parameter), not by a threshold.

## Acceptance
- Default paths bit-identical: `scripts/accept.py --level hash`.
- K2: detailed balance to 1e-12 on random reactions; Ea >= 0; exothermic barrier independent of |dH|.
- K3: conservation of every element and of total energy to 1e-9 relative over 200 ticks; runaway test (one fuel lump + oxidiser: a small heat pulse decays, a larger one runs away) with the threshold found, not set; seed-2 fire witness reproduced or honestly reported absent; tick time at 24x24/300 agents reported.
- Never add caps, floors or thresholds to make fire happen or to make it fast.
