# Trade with ablations on the consistent world (p8h, MEASURED by the lead's background runs)

Code: commit 95ecace + worldgen guard (before PERF2, which is required to be bit-identical). Script:
`scripts/body_trade_check.py --seeds S --ticks 1500 --size medium --ablation A` (48x48, 300 founders, max 2000).

| ablation | seed | trades | per 1000 ticks | per surviving agent-tick | agent-ticks | births | deaths |
|---|---|---|---|---|---|---|---|
| none | 1 | 295 | 196.7 | 0.00083 | 356069 | 0 | age 243, starve 2 |
| none | 2 | 352 | 234.7 | 0.00099 | 355070 | 0 | age 245, starve 2 |
| none | 3 | 265 | 176.7 | 0.00074 | 358842 | 0 | age 232, starve 2 |
| uniform | 1 | 238 | 158.7 | 0.00068 | 348579 | 0 | age 255 |
| uniform | 2 | 407 | 271.3 | 0.00113 | 359272 | 0 | age 247 |
| uniform | 3 | 253 | 168.7 | 0.00070 | 360814 | 0 | age ~233, starve 3 |
| single | 1 | 1428 | 952.0 | 0.00067 | 2129714 | 18756 | starve 16665, age 398 |
| single | 2 | 1046 | 697.3 | 0.00051 | 2038289 | 17309 | starve 15231, age 381 |
| single | 3 | 1028 | 685.3 | 0.00048 | 2136899 | 24357 | starve 22307, age 360 |

Reading (honest):
- Trade exists in the consistent world without any trade rule (~180-235 per 1000 ticks with 300 founders).
- Uniform resources (same totals, no spatial differences): no reduction -> spatial geology is NOT what drives it now.
- Single-element body (carbon only, same birth mass): ~35% fewer trades per surviving agent-tick, NOT zero; and the
  population behaves completely differently (C-only bodies divide constantly, density hits the 2000 cap), which
  confounds the comparison. The earlier U result (single -> 0 trades) does not hold on the final code.
- So: weak evidence that part of the exchange comes from multi-element body needs; the rest has another source
  (likely differences in private beliefs about food/energy from history and memory).
- Population: CHNOPS founders do not reproduce within 1500 ticks (bodies must double) and die of the aging hazard
  scaled to "50 days" — inconsistent for human-scale organisms (fixed after this run: lifespan from cited human data).

## Mechanism counter: trades that reduce BOTH partners' body deficits (`body_deficit_reducing_trades`)

| run | ablation | ticks | trades | deficit-reducing for both | share |
|---|---|---|---|---|---|
| before energy cap, seeds 1-3 | none | 1500 | 295 / 352 / 265 | 144 / 172 / 114 | 49% / 49% / 43% |
| before energy cap, seeds 1-3 | uniform | 1500 | 238 / 407 / 253 | 135 / 194 / 129 | 57% / 48% / 51% |
| before energy cap, seeds 1-3 | single | 1500 | 1428 / 1046 / 1028 | 0 / 0 / 0 | 0% |
| after energy cap (93a3ebf), seeds 1-2 | none | 600 | 606 / 815 | 83 / 121 | 14% / 15% |
| after energy cap, seeds 1-2 | uniform | 600 | 484 / 672 | 60 / 95 | 12% / 14% |
| after energy cap, seeds 1-2 | single | 600 | 911 / 1211 | 0 / 0 | 0% |

Reading: exchanges that serve complementary ELEMENT needs of both sides exist in the multi-element world and are
exactly zero in every single-element-body ablation run (5 of 5) -> that part of trade is a consequence of the
CHNOPS body physics, not of a market rule. Spatial uniformity does not remove it (needs differ by body state, not
only by place). Total trade counts are NOT comparable across ablations (populations differ: single-element bodies
divide and multiply). After the energy cap, total trade rises ~5x (surplus energy is worthless, goods move) and the
element-complementary share falls to ~15%; the remaining trades are not yet explained.

## Final code (9d18fb8: first-order turnover + capability value + energy cap), medium 300-cohort, 600 ticks
| ablation | seed | trades | per agent-tick | deficit-reducing for both | share | alive end | births |
|---|---|---|---|---|---|---|---|
| none | 1 | 633 | 0.00352 | 93 | 15% | 300 | 0 |
| none | 2 | 904 | 0.00502 | 155 | 17% | 300 | 0 |
| uniform | 1 | 508 | 0.00282 | 73 | 14% | 300 | 0 |
| uniform | 2 | 760 | 0.00424 | 131 | 17% | 299 | 0 |
| single | 1 | 3251 | 0.00900 | 0 | 0% | 926 | 3521 |
| single | 2 | 4136 | 0.00894 | 0 | 0% | 1544 | 6359 |
Same reading: element-complementary exchange exists only with multi-element bodies (0 in 7 of 7 single-element runs overall).
