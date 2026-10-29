# Formation drain attribution (B3b, diagnosis only)
## Closure: e_start + sum(paths) vs e_end per agent (require |residual|<=1e-4)
- seed1_formation e_start=[80.4713, 73.1705, 79.1811, 73.9095] e_end=[0.0, 0.0, 0.0, 0.0] residual=[0.0, 0.0, 0.0, 0.0] closure=OK
- seed1_legacy e_start=[80.4713, 73.1705, 79.1811, 73.9095] e_end=[76.0921, 53.5161, 59.7451, 67.4637] residual=[0.0, 0.0, 0.0, 0.0] closure=OK
- seed3_formation e_start=[78.0715, 75.5845, 71.8294, 74.9123] e_end=[0.0, 0.0, 0.0, 0.0] residual=[0.0, 0.0, 0.0, 0.0] closure=OK
- seed3_legacy e_start=[78.0715, 75.5845, 71.8294, 74.9123] e_end=[83.8901, 64.621, 74.882, 78.4489] residual=[0.0, 0.0, 0.0, 0.0] closure=OK
## Drain path -> total per agent (signed; negative=drain)
| path | seed1 formation | seed1 legacy | seed3 formation | seed3 legacy |
| sim.step(metabolism) | [-30.9295, -20.3569, -27.9465, -21.3425] | [-47.7058, -51.2744, -43.1938, -40.8771] | [-29.6334, -29.9598, -19.619, -23.5329] | [-42.4035, -44.5425, -35.8335, -42.978] |
| sim._die | [-61.6194, -57.1049, -58.1868, -67.7773] | [0, 0, 0, 0] | [-62.979, -50.8364, -68.6913, -58.0016] | [0, 0, 0, 0] |
| sim._consume | [12.103, 4.2914, 6.9678, 15.2112] | [43.4831, 33.3696, 23.8904, 34.4593] | [14.5459, 5.3116, 16.4809, 6.6223] | [51.4397, 33.8174, 39.0861, 46.8146] |
| world_pool.heat | [0, 0, 0, 0] | [0, 0, 0, 0] | [0, 0, 0, 0] | [-3.0, 0.0, 0.0, 0.0] |
| sim._reaction | [0, 0, 0, 0] | [0.0, -1.6495, 0.0, 0.0] | [0, 0, 0, 0] | [0, 0, 0, 0] |
| sim._pay | [0, 0, 0, 0] | [-0.1, -0.1, -0.1, 0.0] | [0.0, -0.1, 0.0, 0.0] | [-0.2, -0.2, -0.2, -0.3] |
| sim._knowledge | [-0.0255, 0.0, -0.0155, -0.001] | [-0.0565, 0.0, -0.0325, -0.028] | [-0.005, 0.0, 0.0, 0.0] | [-0.0175, -0.0385, 0.0, 0.0] |
## Top 3 formation drain paths (shown by tracked deltas)
- sim._die (thermobox/sim.py:1397 (via sim._pay)): |d|sum=485.20 formation={1: [-61.6194, -57.1049, -58.1868, -67.7773], 3: [-62.979, -50.8364, -68.6913, -58.0016]} legacy={1: [0.0, 0.0, 0.0, 0.0], 3: [0.0, 0.0, 0.0, 0.0]} calls={1: 4, 3: 4}
- sim.step(metabolism) (thermobox/sim.py:1744 (branches 1744/1751/1756)): |d|sum=203.32 formation={1: [-30.9295, -20.3569, -27.9465, -21.3425], 3: [-29.6334, -29.9598, -19.619, -23.5329]} legacy={1: [-47.7058, -51.2744, -43.1938, -40.8771], 3: [-42.4035, -44.5425, -35.8335, -42.978]} calls=n/a (inline vectorized write each tick while alive)
- sim._consume (thermobox/sim.py:1260 legacy credit; formation debit 1315 / credit 1339 (dispatcher 1241)): |d|sum=81.53 formation={1: [12.103, 4.2914, 6.9678, 15.2112], 3: [14.5459, 5.3116, 16.4809, 6.6223]} legacy={1: [43.4831, 33.3696, 23.8904, 34.4593], 3: [51.4397, 33.8174, 39.0861, 46.8146]} calls={1: 15, 3: 15}
## Notes
- Wrappers snapshot agent energy around each call; metabolism is the inline vectorized write keyed sim.step(metabolism) via the array hook. Anything beyond the tracked sums is HYPOTHESIS.
- Shown: pool heat is 0 in formation (agents never paid for heat); reaction/invest/seize/reproduce never fired (absent from table = zero calls, closure 0.0 proves nothing missing); sim._pay in formation is ~0 (no successful moves).
- HYPOTHESIS: _die debits (-51..-69/agent, formation only) are terminal zeroing of large remaining stores, so deaths were NOT starvation (energy 50+ at death); death cause (health/toxicity/age-hazard) was not tracked and remains HYPOTHESIS. The formation income gap is shown: consume credits +4..+16 vs +24..+51 legacy.
- Hook selftest: {"scalar_idx2": 0.0, "fancy_idx01": [1.0, 2.0], "keys": ["formation_diag_b.selftest"], "calls": {"formation_diag_b.selftest": 1}} (diagnoses scalar vs fancy-index capture).

## Lead measurement (2026-10-29, Sim._die wrapped, same 4-agent 40-tick runs)
MEASURED: every death in formation mode is cause `toxin` with health 0 and energy still 50.8-68.7 (seed 1: ticks 16/21/26/26; seed 3: ticks 22/22/27/28). Health falls 1.0 -> 0.3-0.75 by tick 15 and to 0 by tick 25. Legacy mode: no deaths, health 0.99-1.0. So formation mode does not starve agents; it poisons them. The `_die` row above is the death debit of the remaining store, not a drain. Next diagnosis: which consumed compounds carry toxicity in formation mode (P_TOXICITY from formation energies?) or which pool path damages health.
