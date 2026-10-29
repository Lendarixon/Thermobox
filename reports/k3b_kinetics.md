# K3b: unified kinetics — measurement report

## What changed
- New `thermobox/kinetics.py`: `step(pool, cell)` — one Arrhenius kinetics
  for all matter in a cell (unified mode only).
  - Species = lumps + atmosphere share. Atmosphere = infinite `ox_cid`
    reservoir (fuel-limited extent, booked to `_atm_atoms`/`_atm_H`) plus
    per-element free-atom shares (`max(0,_atm)/C`, no bonds so no reactions).
    Pure-atmosphere reactions skipped.
  - Pairs in sorted-cid order (incl. self), `chem.exchange_reactions(a,b)`
    (cached). `Ea = max(0, rxn.barrier)` (clamped; seeded chemistry can yield
    a negative bond-derived barrier, which would give `k>1` and create mass;
    clamp keeps `k<=1`). Unified is meant for `barrier="bonds"` (warns otherwise).
  - `T_local` = C-weighted mean of reacting lumps (atmosphere: cell T fallback).
    `k = exp(-Ea/T_local)`, `extent = min(k*min(q/nu), min(q/nu))`.
    Endothermic draws from reacting lumps (skipped if `a_heat-dH<0`).
    Reactants' heat + released heat (`-dH*extent`) routed to products by C
    (gas share to cell U). Products merge/empty/evict (eviction = move/mineralize/
    overflow, with solar refund on defer). No thresholds, no molecule/reaction caps.
  - Ignitions = distinct cells where a lump's T rose vs tick start through net
    exothermic release. Metric names kept (`pool_ignitions`, `pool_burned_mass`,
    `pool_fire_events`, `_burned_mark`).
- `thermobox/world_pool.py` (unified-gated only; threshold bit-identical):
  unified `pool_qty` float64 + `_qty()` helper; `_after_step_unified()` replaces
  `_refresh_fire_search`/`_hot_cells`/`_burn_cell*`; `ignition_T`/`fire_rxns`/
  `_probe_fire_cid` unused; `ox_cid` only as present matter; heat/afford gates
  use `tolerable_T`; solar-refund on eviction defer (fixes 93→0 energy leak).
- `scripts/kinetics_runaway.py`: 1x1, fuel 52 (seed 3, Ea 1.24), pulse scan +
  bisection on peak-T crossing 1.2. `tests/test_kinetics_unified.py`:
  hash, 200-tick conservation (seeds 1-3), bisection runaway, ignition_T silence.

## Measurement (formation + composition + unified + bonds)
60 ticks, 4 agents, small map:
| seed | ignitions | burned mass | compounds | deaths | s/tick | max lump T |
| 1 | 10 | 420781.3 | 1147 | starve 1 | 0.586 | 1.182 |
| 2 | 3 | 104396.9 | 695 | — | 0.219 | 1.087 |
| 3 | 8 | 88887.7 | 1851 | — | 0.644 | 1.091 |

24x24, 300 agents, 50 ticks (seed 1):
ignitions 249, burned 12010947.9, compounds 9734, deaths violence 1 starve 33,
11.124 s/tick, max lump T 1.416.

Honest reading: ambient kinetics burns (negative/zero-clamped barriers give
k≈1 on several ox routes), so burned mass is large and compound count grows
into the thousands; ignitions count cells where lump T rose via self-heating.
No tuning, no caps. Mass drift ~1e-6 relative (same order as threshold
~6e-7; float32 eco stores dominate); energy closes to ~1e-9–1e-6 relative
after the solar-refund fix. Tick cost is dominated by exchange enumeration
(11 s/tick at 24x24).

## Runaway scan (seed 3, fuel 52 x8, 120 ticks)
| pulse | final T | burned | peak T |
|---|---|---|---|
| 0 | 0.9849 | 8.0000 | 0.9849 |
| 2 | 0.9850 | 8.0000 | 0.9850 |
| 5 | 0.9851 | 8.0000 | 0.9851 |
| 10 | 0.9853 | 8.0000 | 0.9853 |
| 20 | 0.9857 | 8.0000 | 0.9857 |
| 40 | 0.9868 | 8.0000 | 1.0654 |
| 80 | 0.9886 | 8.0000 | 1.2614 |
| 160 | 0.9926 | 8.0000 | 1.6535 |

Bisection (peak crossing 1.2): critical ≈ 67.46. Below (0.5x) peak <1.2
decays; above (2x) peak >1.2 runs away. Burned mass is full in all cases
(k large); the bifurcation is in peak T, not in final mass.

## Tests
- `pytest tests/test_kinetics_unified.py tests/test_pool_lumpheat.py
  tests/test_pool_thermodynamics.py tests/test_world_pool.py
  tests/test_pool_sensing.py tests/test_barrier_bonds.py -q`: pass.
- `scripts/accept.py --level fast --tag K3b` and `--level hash --tag K3b`: pass.
