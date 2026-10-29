# T2 one-action energy trade (400 ticks, n=300, 24x24; seeds 1-3)

## What changed
- `thermobox/decide_energy.py`: OFFER/ACCEPT valued by the offerer's own believed
  exergy surplus `gamma*Xi(h,r) - Xi(g,q)` (same `Xi = q*yield*eff` as HARVEST/CONSUME,
  L2 + strongest-K_PROP blend, Thompson-sampled, true acting cost 0 beyond common
  basal). Best deal ranges over co-located sensed partners, held-vs-sensed goods,
  and quantities on the search grid `_TRADE_FRACS = (0.25, 0.5, 1.0)` of
  `min(held, _MEAL_Q)` (a search grid, not a behavioural constant). Partner-accept
  prediction uses the offerer's own valuation as proxy and ranks first; note a linear
  symmetric proxy with `gamma < 1` can never pass when beliefs coincide
  (`gamma^2 > 1` required), so the best-surplus deal is still proposed and the
  partner decides with its own differing beliefs. All cross-agent inventory reads
  for valuation flow through `_sense_trade_partners`.
- `thermobox/sim.py`: `_clear_market` routes to `_clear_market_energy` only when
  `cfg.decider == "energy"` (legacy branch byte-identical). The partner evaluates
  immediately with ITS beliefs and accepts iff `gamma_j*Xi_j(give) - Xi_j(want) > 0`;
  no ACCEPT choice required. Atomic inv remove/add with mass verification;
  `Trade` tuples flow to the existing audit/count path.
- `tests/test_trade_energy.py` (new): complementary-belief pairs trade, conserve mass
  exactly, audit records; losing partner blocks with inventories untouched; offerer
  valuation survives partner-inventory reads raising elsewhere; legacy path untouched.
- `scripts/trade_funnel.py`: `--outdir`, energy proposal/accept counters, alive end,
  deaths by cause, and `--with-null` (null_model_compare logic) for energy-after.

## Funnel results (raw JSON: `reports/t2/funnel_*_seed*.json`)

| decider | seed | OFFER | ACCEPT | energy proposals | energy accepted | completed | alive end | deaths (cause) |
|---|---|---|---|---|---|---|---|---|
| legacy (T2 rerun = T1 exactly) | 1 | 147 | 101 | - | - | 3 | 285 | starve 203, violence 2, age 1 |
| legacy | 2 | 172 | 140 | - | - | 0 | 270 | starve 220, violence 6 |
| legacy | 3 | 99 | 75 | - | - | 3 | 229 | starve 204, violence 2, age 2 |
| energy-before (T1) | 1/2/3 | 1/4/3 | 5/4/2 | - | - | 0/0/0 | - | - |
| energy-after | 1 | 0 | 0 | 0 | 0 | 0 | 356 | starve 227, violence 26, age 1 |
| energy-after | 2 | 0 | 0 | 0 | 0 | 0 | 350 | starve 233, violence 39 |
| energy-after | 3 | 0 | 0 | 0 | 0 | 0 | 326 | starve 186, violence 24 |

Legacy rerun reproduces `reports/t1_trade_funnel.md` cell-for-cell (bit-identical path).
Energy proposals fired 0 times in ~90k decisions.

## Why energy-after is still zero (measured, not hypothesised)
- Inventory diversity: energy 0.48-0.50 vs legacy 1.6-2.0 distinct goods.
- Shared cells holding >=2 distinct goods: energy **0.0** (all three seeds) vs legacy 0.70-0.78.
- Spot check (seed 1, 82 cargo rows): every holder and every sensed partner held the
  same single good (the food homodimer, cid 21) — `h == g` everywhere, so no barter
  candidate exists; beliefs are symmetric, so no surplus either.
- The mechanism itself works: hand-built complementary-belief pairs trade, conserve
  mass, and record audit (unit tests). The binding constraint moved from two-sided
  intent (T1) to stock diversity: energy agents never co-hold distinct goods.
  Why they hold only food is outside T2 scope.

## Resale share vs zero-intelligence null (energy-after)
0 trades on all seeds: real resale 0.0000, null mean/p5/p95 0.0000
(`reports/t2/null_energy.json`). Vacuous — no barter to compare.

## Checks
- `pytest tests/test_trade_energy.py tests/test_decide_energy.py -q`: 9 passed.
- `scripts/accept.py --level fast --tag T2`: 124 passed, 0 failed.
- `scripts/accept.py --level hash --tag T2`: match (legacy bit-identical).
