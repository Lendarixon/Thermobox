# STATE_FREEZE — verified facts at the freeze point (2026-10-28 ~22:25), written by the lead

All items below were run or read by the lead unless marked WORKER (a worker's statement, not re-run by the lead).

## Commits (git log, newest first)
- d596141 Pool stage C (provisional): opt-in honest sensing + credit-correct learning.
- 9054429 Pool stage B: opt-in formation thermodynamics.
- 01eedcd Pool stage A (bond-exchange operator, opt-in exchange_fire) + GPU pool port + Codex POOL_OPTIONS.
- edba8be PoolLayer round 2.  7692caa MatterPool layer.  5658024 gpu_sim + bridge, soil layer, g4/g5 optimisation.

## Tests (CPU, Taichi CPU backend where GPU code, venv python, lead-run)
- GPU: tests/test_gpu_sim.py + test_world_soil + test_gpu_know + test_gpu_social: 48 passed (598 s). tests/test_gpu_pool.py + test_gpu_sim.py: 22 passed (460 s).
- Pool + chemistry + sim suites (test_pool_sensing, test_pool_thermodynamics, test_world_pool, test_chem_contact, test_ecology, test_sim, test_world_soil, test_world_matter, test_ledger, test_layers): 124 passed (80 s).
- Legacy default path: lead compared a 250-tick run (seed 3, 24x24, 300 agents) of committed HEAD (git worktree) before stage B vs the stage-B working copy with a sha1 of agent arrays + eco.stock: identical (c7173d98e10e4005a314547fbb340111fb0cbd9f); the lead's throwaway script is now scripts/legacy_cmp_lead.py. WORKER stage C reports a different hash definition in scripts/pool_legacy_hash.py (22b3f0d6...) stored as a regression test; the two definitions differ, both are only self-consistency checks.

## Integrated GPU simulator (gpu/gpu_sim.py + gpu/bridge.py), Vulkan RX 9070 XT, gpu/bench_gpu_sim.py, 20 ticks, lead-run
- N=20,000: 3.40 ms/tick, amortized with host sync every 20 ticks 20.4 ms/tick, alive 19,981, mass drift -1.08e-8, chemistry_dropped 1,085, 31 kernel calls/tick.
- N=200,000: 19.25 ms/tick, amortized 37.28 ms/tick, alive 199,945, mass drift -1.07e-8.
- Not verified: behavioural parity with the CPU simulator over long runs; only 20 ticks measured. Two muse-spark workers (gpusim, gpufloor) crashed printing their final message (cp1251 encoding); their file edits were accepted on green tests only.
- gpu/k_pool.py (pool GPU port, 5 kernel launches/tick): Vulkan 3.08 ms/tick at 16,384 cells and 11.45 ms/tick at 65,536 cells (lead-run); 262,144 cells timed out after 240 s (cause not investigated). The port is NOT wired to the formation/energy-consistent CPU mode (U, edge flows, _atm_H) nor to sensing; eviction always mineralises into the own cell; atmosphere is one scalar.

## MatterPool layer (thermobox/world_pool.py), all opt-in, default OFF
- Lumps: K slots per cell (cid, qty) + cell temperature; planet seeded with compounds, not free atoms; take/put split and merge; trash and decay as lumps; fire emerges from exothermic fuel+ambient oxidiser reactions when T >= max(barrier, 1.6).
- Round 2 (WORKER numbers in POOL_NOTES.md, lead read them and re-ran tests, not the 3x800-tick runs): lumps/cell 8.00 -> 3.17-3.50; evictions 0.5-1.3M -> 0-106; ignitions per paid heat seed1 14/272, seed2 0/187, seed3 39/129; mass drift <= 3.4e-7.
- Seed 2 cause (Codex check, quick CPU checks, no Sim.step): the random chemistry's oxidiser is a saturated single-bond homodimer (valence 1) and candidate_reactions could not exchange bond partners; with a generic partner-exchange operator 35 fuel cids and 822/1024 cells appear (lead reproduced the Codex snippet via the worker: "5 1 0 35 822"). Stage A: flag exchange_fire.
- Stage B (opt-in thermodynamics="formation"): one formation-energy state function, U=6*T primary, conservative edge diffusion, per-cell solar work budget, fire returns all released energy (net -dH*extent), eco.overflow. WORKER measurements: energy residual <= 8.4e-7, mass drift <= 5.1e-8 in a 4-agent 40-tick check. Known bad: in that small check agents on seeds 1 and 3 all died within 40 ticks in formation mode (economics not tuned); no population claim.
- Stage C (flag honest_sensing, default off): noisy sensor observe_local, learning only from witnessed local measurements. WORKER fixture: attribution 18/18, exploitation choice 40/40, false positives 0 (sensor seeds 0..19). 
- CONSISTENCY CAVEAT (lead): the pool's learning/decision rules (_afford probability 0.2*sigmoid(b-1.5)+0.005, exploration 0.03, 3-sigma rule, target 6*resid/loss with C=6 constant, positive-only updates) are layer-private conventions parallel to the main agent decider, like world_soil. Memory storage (K_CLASS/K_PROP slots, noisy beliefs) is shared. Principled fix, not done: heat/take/put as ordinary actions of the main decider (or evolving programs) with the common energy reward.
- Soil layer (world_soil.py): effect on harvest ~zero (LAND_NOTES.md); the owner called "soil" a convention; the pool is the replacement concept. Soil stays opt-in/off.

## Not done / open
- Pool not ported to GPU in formation/sensing form; buildings as lumps only a note; heat capacity from composition (Codex option C) deferred; agent programs not integrated; rivers still not continuous; formation mode does not feed agents (small checks); all-layers-together collapse and 87% starvation deaths in baseline from earlier reports still hold.
- Codex used one design run (120,751 tokens, 953 s) after its quota reset; all pool implementation was done by muse-spark (about 0.67 USD over the 15 oc_run tasks logged in logs/oc_*.out, cost_usd lines; document checks cost about 0.002 USD per section on top).

## Process note
Per owner instruction at the stage-C acceptance step: stop development, freeze at d596141, write documentation with Qwen3.6 from curated sources, then verify (mechanical number/path check + muse-spark fact check).
