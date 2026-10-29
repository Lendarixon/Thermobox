# K3a: lump heat — measurement report

## What changed (`thermobox/world_pool.py` only)
- New `PoolLayer` option `kinetics="threshold"` (default: exact historical
  behaviour) / `"unified"` (requires formation thermodynamics and
  `heat_capacity="composition"`, else `ValueError`). Only the heat part of
  unified is implemented; fire still uses the existing burn path.
- Unified mode: per-slot heat `U_lump` (C, K), `C_lump = 3*K_B*atoms*qty`,
  `T_lump = U_lump/C_lump`. Cell `C` counts only non-lump matter.
- Split keeps parent T; agent `put` endows at cell T from the cell;
  `take` books the lump's heat to the exterior like H1; merge adds;
  eviction carries heat to the neighbour slot or returns it to the cell;
  decay returns heat to the cell.
- Tick: `Q = diffusion_rate*C_l*C_c/(C_l+C_c)*(T_l-T_c)` lump↔cell before
  edge diffusion/cooling. `heat(i, energy, cid=None)` deposits into the cid
  lump, else the largest-C lump. Burn uses the hottest fuel-lump T and routes
  reactant + released heat into product lumps / fuel lump (gas share to cell).
- `state_dict`/`load_state_dict` include `U_lump` + `kinetics`;
  `Sim._formation_U_total` is patched from `world_pool.py` to add
  `U_lump` (threshold totals bit-identical).

## Measurement (formation, 4 agents, 40 ticks)
| case | max T_lump/cell | ignitions | deaths | mass_drift | energy rel err |
|---|---|---|---|---|---|
| threshold seed 1 | 1.0336 | 0 | 0 | -3.4e-08 | 7.7e-08 |
| threshold seed 2 | 1.0280 | 0 | 0 | -1.8e-08 | 2.1e-07 |
| threshold seed 3 | 1.0460 | 0 | 0 | -3.7e-08 | 6.4e-09 |
| unified seed 1 | 1.0547 | 0 | 0 | -2.1e-08 | 8.3e-08 |
| unified seed 2 | 1.0452 | 0 | 0 | -2.6e-08 | 2.1e-07 |
| unified seed 3 | 1.0789 | 0 | 0 | -1.5e-08 | 3.1e-09 |

Honest reading: nothing ignites in either mode on ambient 40-tick runs
(agents heat rarely and weakly; fire still uses the old burn path, K3b
replaces it). Unified max temperatures track threshold within ~0.03; energy
closes to ~1e-7 or better in both modes. No deaths in any run.

## Tests
- New `tests/test_pool_lumpheat.py` (8 tests): threshold default/validation,
  ambient seeding, 60-tick ledger closure (seeds 1–2, ≤1e-5), C-weighted
  relaxation with exact cell warming, `heat()` into a small lump
  (ΔT = E/C_lump), split/merge/take conservation, eviction/decay routing,
  checkpoint round-trip of `U_lump`.
- `pytest tests/test_pool_lumpheat.py tests/test_pool_heatcap.py
  tests/test_pool_thermodynamics.py tests/test_world_pool.py
  tests/test_pool_sensing.py -q`: all pass.
- `scripts/accept.py --level fast --tag K3a` and `--level hash --tag K3a`:
  pass (threshold paths bit-identical).
