# Task: refine PoolLayer (thermobox/world_pool.py) — lump-table saturation and unreliable fire

Read POOL_NOTES.md (the previous worker's honest log), thermobox/world_pool.py, tests/test_world_pool.py, scripts/pool_experiment.py. Edit ONLY: thermobox/world_pool.py, tests/test_world_pool.py, scripts/pool_experiment.py, POOL_NOTES.md (append a "Round 2" section). Default Sim must stay unchanged; layer stays opt-in.

## Problems measured in round 1 (3 seeds x 800 ticks, 1000 agents, 32x32)
1. Table saturation: lumps/cell hits K=8 everywhere; trash inflow fragments the table into many small lumps, overflow dissolves into eco.stock (merged mass 80k-135k). The "big lumps stay big" idea only holds for seeded rock.
2. Fire unreliable: seed 2 had 270 paid heats, peak T 2.33, zero ignitions; seeds 1 and 3 had 10-12 ignited cells.
3. Learning updates come mostly from expired unrewarded heats.

## What to do (root causes, no tuning toward a pretty number)
- Saturation: diagnose first (print distribution of lump sizes, share of mass in the largest lump, where eviction picks). Then fix structurally, e.g. coalesce by compound similarity/stability (merge a small lump into a chemically compatible bigger lump only through a real conservation-preserving rule, e.g. mixture lump keyed by composition class is NOT allowed to invent a compound; keep cid identity), absorb trash at a rate set by physical decay (Arrhenius) instead of the strided scavenger, make the eviction rule pick by lowest mass x stability and report what was evicted, and make K a WorldConfig-independent parameter of PoolLayer with a test at K=8 and K=16. Compare K=8 vs K=16 and report.
- Fire: diagnose why heat does nothing in seed 2 (which fuel cids exist in hot cells, whether the oxidiser reaction is applicable, barrier vs T reached). Fix the cause (e.g. fire_rxns search too narrow, heat deposited in cells without fuel because agents cannot perceive fuel, ignition energy accounting). Do not lower thresholds just to make fire common; report ignition rate per paid heat before/after and per-cause counts (no fuel / no oxidiser / below barrier).
- Learning: reward only witnessed burn outcomes; report share of learning updates from witnessed fire vs expiry.
- Keep mass conservation to 1e-6 relative and existing tests green; add tests for the new eviction/coalescing rule and for the fire diagnosis counters.

## Acceptance (run yourself; paste numbers in POOL_NOTES.md "Round 2")
- pytest tests/test_world_pool.py plus tests/test_sim.py tests/test_world_soil.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py all pass (CPU only, never Vulkan).
- 3 seeds x 800 ticks x 1000 agents: alive >= 300, drift <= 1e-4, before/after table for lumps/cell, share of mass in largest lump, merged/dissolved mass, ignitions per paid heat, per-cause counts.
- If something stays unsolved, say so plainly.
