# Formation toxin deaths (B3c, diagnosis only)

Same runs as `scripts/formation_death_cause.py`: seeds 1,3 x formation/legacy,
4 agents, 40 ticks, PoolLayer on. Every health-lowering path wrapped in-script;
summed deltas reproduce final health with max err 0.0 (<=1e-6 OK) on all 4 runs.

## Health-loss table by path (per-agent totals; negative = damage)

| run | sim._die:1398 | violence.seize:156 | sim.step:exposure:1737 | sim.step:rest-heal:1717 | pool.heat |
|---|---|---|---|---|---|
| seed1 formation | [0,0,0,0] | [0,0,0,0] | [-0.0031,-0.0022,-0.0045,-0.0052] | [0,0,0,0] | [-0.9969,-0.9978,-0.9955,-0.9948] |
| seed1 legacy | [0,0,0,0] | [0,0,0,0] | [-0.0053,-0.0078,-0.0082,-0.0113] | [0,0,0,0] | [0,0,0,0] |
| seed3 formation | [0,0,0,0] | [0,0,0,0] | [-0.0037,-0.0055,-0.0041,-0.0027] | [0,0,0,0] | [-0.9963,-0.9945,-0.9959,-0.9973] |
| seed3 legacy | [0,0,0,0] | [0,0,0,0] | [-0.0052,-0.0092,-0.0073,-0.0061] | [0,0,+0.003,0] | [0,0,0,0] |

Calls: pool.heat 10-19/agent (formation) vs 0 (legacy); exposure applied every
tick alive; violence 0 calls everywhere; _die fired 1x/agent in formation with
delta 0.0 (health already exactly 0.0 before zeroing, cause `toxin`, energy 50-69).

## Top path

**pool.heat at `thermobox/world_pool.py:1533`** (formation `_after_step_formation`
heat damage `-0.02*excess`, legacy counterpart `:1411` never fires). It delivers
~99.5% of the ~1.0 health loss in formation mode; exposure (`sim.py:1737`)
contributes only ~0.3-0.5%.

## Temperature at the agent (pool-tracked)

- Formation: max cell-T at a live agent 9.58 (seed1) / 8.45 (seed3);
  T at the 8 death cells 5.05-9.17, all far above `tolerable_T=2.0`.
- Legacy: max 1.07 (seed1) / 1.50 (seed3); excess never positive, 0 heat calls.
- So the killer is burn/heat damage, not chemistry: cells run 3-8 degrees over
  the tolerable threshold for the whole run.

## Toxicity formation vs legacy for the same kind of compound

P_TOXICITY is computed by `Chem.properties` (`thermobox/chem.py:301`, NN
forward; only `physics=True` branches, never `thermodynamics`). Measured equal:
element [7]: 0.5430 both modes; dimer [0,3]x1: 0.5871 both modes (bit-identical).
Consumed foods differ by structure between modes (formation picks food by
operational_yield), but per-tick waste exposure at agent cells is the same order
in both modes (0.23-0.63), and totals are SMALLER in formation (agents die
early). Toxicity values do NOT differ between the modes.

## HYPOTHESIS (not shown by the numbers)

Why formation cells get/stay hot (consume rest-heat into `pool.U`, reaction heat
dumps, agent `heat()` payments vs cooling) was not attributed; heat-source
split needs a follow-up energy-flow diag.

## Lead note (2026-10-29)
- Accepted. The cause label `toxin` in `_die` is misleading: the pool heat damage (`world_pool.py:1533`, `-0.02*excess` above `tolerable_T=2.0`) sets health to 0 and `_die` then records `toxin` because health <= 0. Death-cause bookkeeping should distinguish burn from toxin.
- Heat input found by the lead in code (not yet measured per path): in formation mode every meal puts `rest = (released - gain) + heat` into the eater's cell (`sim.py:1340`, `:1359`); failed reactions also dump paid work (`sim.py:1152`, `:1186`). Sinks: edge diffusion and `cooling_rate=0.05` toward T_AMBIENT with `heat_cap=6.0` per cell (`world_pool.py:67`). On a 4x3 map with 4 agents the eaters' cells settle at T 5-9. HYPOTHESIS: per-cell heat capacity 6 is far too small relative to meal heat; `heat_cap`, `cooling_rate`, `tolerable_T` and `0.02` are all class C in docs/CONVENTIONS.md Part 3.
- Fix direction (not done): heat capacity from cell composition (matter in the cell, `thermobox/heat_diffuse.py` gives the conservative C-weighted transport), body heat tolerance from the body's matter, not a threshold. Do not lower barriers or raise `tolerable_T` to make agents survive.
