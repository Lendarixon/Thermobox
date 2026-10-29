# C3: pool heat/take/put in the energy decider (lead report, 2026-10-29)

Worker: muse-spark (0.041 USD, 45 min). It skipped the comparison step; the lead ran it.
Lead reruns: tests/test_c3_pool_energy.py + tests/test_decide_energy.py 9 passed; accept fast 124 passed, legacy hash match (worker run).

## MEASURED (lead), seed 1, 24x24, 300 agents, pool on, legacy thermodynamics, 50 ticks (`scripts/c3_pool_activity.py`)
| | legacy decider | energy decider |
|---|---|---|
| pool heats | 26 | 520 |
| pool takes | 159 | 1228 |
| pool puts | 8 | 0 |
| ignitions | 1 | 68 |
| heats without fuel | 17 | 297 |
| compounds in chem | 1308 | 6298 |
| max atoms per compound | 32 | 64 |

300 ticks: legacy decider seed 1 ends with 254 alive (14.9 s). The energy-decider run did not finish 300 ticks within the 15-minute limit: tick time grows from 0.1 s (tick 20) to 10.9 s (tick 57). Profile (`scripts/c3_slow_profile.py`): 96% of a slow tick is `PoolLayer._refresh_fire_search -> _probe_fire_cid -> Chem.candidate_reactions -> Chem.intern -> _canonical` (graph canonicalisation of large new compounds).

## Reading
- Agents deciding by believed energy return use the pool much more and fire becomes common (68 ignitions vs 1). 57% of heats find no fuel: beliefs are honest but poor early; whether learning reduces this over time is not measured.
- `put` is never chosen: its value (minus believed exergy given up) is never positive with current beliefs.
- The slowdown is a chemistry performance problem triggered by many burns creating big compounds, not a decider bug. Fix candidates (performance only, no behavioural caps): cache canonical forms / fire probes per cid, probe only cells whose lumps changed. Do not cap molecule size or ignitions to make it fast.
- Still private in the pool: the learning updates (target 6*resid/loss, positive-only), heat_cost=3.0 (class C, docs/CONVENTIONS.md Part 3).
