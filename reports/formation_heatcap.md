# Formation heat capacity from composition (H1)

Runs: `scripts/formation_toxin_diag.py [--heatcap constant|composition]`,
seeds 1 and 3, formation mode, 4 agents, 40 ticks, PoolLayer on.
Source data: `reports/formation_heatcap.json`.
Constant = legacy `heat_cap=6` per cell. Composition = per-cell
`C_c = 3*K_B*N_c` (Dulong-Petit; pool lumps + cell eco matter +
atmosphere share), `T = U/C`, matter carries `3*K_B*n*T` on take
(booked to the bath balance), diffusion `rate*Ci*Cj/(Ci+Cj)`,
cooling `cooling_rate*C_c*(T_c-T_AMBIENT)`. No thresholds retuned.

## Max T at a live agent (tolerable_T = 2.0)

| run | constant | composition |
|---|---|---|
| seed1 formation | 9.58 | 1.03 |
| seed3 formation | 8.45 | 1.05 |

## Deaths and causes (40 ticks)

| run | constant | composition |
|---|---|---|
| seed1 formation | 4 deaths, all cause `toxin` (ticks 16/21/26/26; death-cell T 5.05-9.17; pool heat damage ~-0.995/agent, 10-15 calls) | 0 deaths |
| seed3 formation | 4 deaths, all cause `toxin` (ticks 22/22/27/28; death-cell T 6.68-7.85; pool heat damage ~-0.995/agent, 14-19 calls) | 0 deaths |

In composition mode the pool-heat path records 0.0 damage on 0 calls;
remaining loss is waste exposure only (~-0.005 to -0.011/agent).

## Health at ticks 5/15/25/40 (agents 0-3)

| run | t5 | t15 | t25 | t40 |
|---|---|---|---|---|
| seed1 constant | [1.00,1.00,1.00,1.00] | [0.69,0.00,0.80,0.41] | [0,0,0,0] | [0,0,0,0] |
| seed1 composition | [1.00,1.00,1.00,1.00] | [1.00,1.00,1.00,1.00] | [1.00,1.00,1.00,0.99] | [0.99,0.99,0.99,0.99] |
| seed3 constant | [1.00,1.00,0.97,1.00] | [0.78,0.62,0.47,0.62] | [0.13,0.03,0,0] | [0,0,0,0] |
| seed3 composition | [1.00,1.00,1.00,1.00] | [1.00,1.00,1.00,1.00] | [1.00,0.99,1.00,1.00] | [0.99,0.99,0.99,0.99] |

(values rounded to 2dp; exact in JSON)

## Honest reading

On these two 40-tick runs composition heat capacity removes the burn
deaths entirely: cell T at agents stays ~1.0 (never above tolerable 2.0),
so `-0.02*excess` never fires. Agents still lose ~1% health to waste
exposure; nothing was tuned to make them survive (thresholds, barriers,
burn damage and cooling_rate untouched). Longer runs / other seeds may
still kill agents; the ledger closes within the standard tolerances
(mass drift and energy residual <= 1e-5, cf. test_pool_heatcap).
