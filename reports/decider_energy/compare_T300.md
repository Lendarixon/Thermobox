# decider comparison: legacy vs energy (300 ticks, 24x24, 300 agents)

| decider | seed | alive_end | alive_min | births | deaths | causes |
|---|---|---|---|---|---|---|
| legacy | 1 | 254 | 254 | 122 | 168 | starve=166, violence=2 |
| legacy | 2 | 253 | 253 | 142 | 189 | starve=183, violence=6 |
| legacy | 3 | 233 | 214 | 94 | 161 | age=1, starve=159, violence=1 |
| energy | 1 | 332 | 289 | 192 | 160 | starve=144, violence=16 |
| energy | 2 | 309 | 286 | 207 | 198 | starve=169, violence=29 |
| energy | 3 | 290 | 272 | 147 | 157 | starve=146, violence=11 |

## action shares (fraction of all decisions)

| action | legacy/s1 | legacy/s2 | legacy/s3 | energy/s1 | energy/s2 | energy/s3 |
|---|---|---|---|---|---|---|
| IDLE | 0.000 | 0.000 | 0.000 | 0.001 | 0.001 | 0.001 |
| MOVE | 0.297 | 0.277 | 0.296 | 0.330 | 0.359 | 0.327 |
| HARVEST | 0.372 | 0.399 | 0.383 | 0.350 | 0.340 | 0.354 |
| REACT | 0.002 | 0.002 | 0.001 | 0.000 | 0.000 | 0.000 |
| OFFER | 0.006 | 0.006 | 0.004 | 0.000 | 0.000 | 0.000 |
| ACCEPT | 0.004 | 0.005 | 0.003 | 0.000 | 0.000 | 0.000 |
| STORE | 0.002 | 0.003 | 0.002 | 0.001 | 0.002 | 0.001 |
| CONSUME | 0.296 | 0.286 | 0.296 | 0.288 | 0.260 | 0.289 |
| INVEST | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| EXPLORE | 0.006 | 0.004 | 0.005 | 0.000 | 0.000 | 0.000 |
| SEIZE | 0.006 | 0.007 | 0.003 | 0.026 | 0.035 | 0.024 |
| IMITATE | 0.004 | 0.005 | 0.003 | 0.001 | 0.001 | 0.001 |
| REST | 0.002 | 0.001 | 0.001 | 0.001 | 0.001 | 0.001 |
| MATE | 0.000 | 0.000 | 0.000 | 0.001 | 0.001 | 0.001 |
| TELL | 0.003 | 0.004 | 0.003 | 0.001 | 0.001 | 0.001 |

_Honest benchmark: no tuning was applied to the energy decider. Open actions (TELL/IMITATE/MATE/INVEST/EXPLORE) are valued at minus their true cost, so they are rarely chosen by construction._

## Lead check (2026-10-29)
MEASURED by the lead: rerun of `scripts/decider_compare.py --ticks 300` reproduces this table exactly; tests/test_decide_energy.py 5 passed; accept fast 124 passed and legacy hash match (worker run). Caveats: 300 ticks on 24x24 with 300 agents only; starvation is still the main death cause in both deciders; SEIZE share rises 4-8x under the energy decider (violence deaths 11-29 vs 1-6). Not shown yet: longer runs, other layers, emergence metrics.
