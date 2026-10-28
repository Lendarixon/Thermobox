# Integrated GPU simulator notes

Status: implementation in progress. Development and validation use Taichi CPU only.
Scope: gpu_sim.py, bridge.py, bench_gpu_sim.py, headless_gpu.py, test_gpu_sim.py;
minimal additive kernel entry points where existing wrappers synchronize hosts.

Contracts: retain FULL GpuState layout. LITE promotion/demotion is out of scope.
Tick order: ecology, bins, decisions/resolution, current-position bins, market,
seizure, spoilage, metabolism/deaths/births, current-position bins, observation,
exchange, device counters. Chemistry executes only at explicit synchronization.

Known integration issue discovered before edits: k_life Python wrappers download
cell heat/emitted totals and read scalar fields. Add a device-only entry point
without changing the standalone reference wrappers or their precision tests.
Performance target <=40 ms at 200k remains unverified until lead Vulkan runs.

Implementation update:
- gpu/gpu_sim.py: FULL-state integration, CPU checkpoint upload, explicit exports,
  deferred snapshots, and baseline-layer validation.
- gpu/bridge.py: deterministic tile compaction; per-tick and total queue limits;
  agent row + identity + tick + action + two carried compound selectors.
  Delayed requests validate current identity, inventory, slots and energy.
  Queue overflow is observable. No reservations are made while requests wait.
- Chemistry calls Chem.candidate_reactions and Chem.react on the host only.
  All new property/composition rows are uploaded before publishing new IDs.
  Products stay in inventory; activation work minus actual exergy gain is heat
  (CPU Sim adapter convention). Unrepresentable inventory products are rejected.
- Integrated births use tile ranks, a short prefix and stable parallel child
  allocation rather than a serial scan or contended free-list pops. Partners
  are selected from sorted current-position bins. CPU helper genetics retained.
- Periodic metrics read physical arrays only, not agent memories/L2 models.
  Gini comes from metrics_k. Agent/cell fields stay resident between syncs.

Additive card hooks (standalone entry points retained):
- k_decide.py: step_device(tick); integrated_cadence option skips utilities for
  nondeciders (default standalone behavior unchanged).
- k_life.py: step_device(tick, births_hook), refresh_atom_counts, init_child_func,
  birth_alive, birth_heat; device-only reduction of existing cell totals;
  optional exergy loss on waste eviction; deterministic_births option.
- k_social.py: step_device(tick, seed), optional refreshable emit_func. No
  restructuring of social or knowledge files. Knowledge uses existing methods
  with explicit tick/seed, avoiding their optional scalar reads.
- k_ecology.py: table_fields for append-only host chemistry refresh. Concurrent
  upstream ecology optimizations may change its own launch count; use runtime
  kernel_launches_per_tick where present.

Validation in progress. Venv Python returned 'No Python at'; using supplied
C:/Users/ninja/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe
with PYTHONPATH including this repo and venv/Lib/site-packages. No installs,
network, git commands, or Vulkan execution. TI_OFFLINE_CACHE=0 avoids shared
cache lock warnings in the restricted environment.

Statistical scope: early population smoke bands allow 20 percent of initial
population for alive counts and max(4, 50 percent of CPU births). GPU counter
RNG differs from CPU Generator; reduced knowledge/planning and deferred chemistry
mean these gates do not prove full long-horizon CPU trajectory equivalence.
Environmental graph chemistry and optional CPU layers are not ported by G1-G5.
LITE_DESIGN.md is a future tier design, not this FULL layout implementation.

Optimization revision (awaiting renewed validation):
- Reuse post-birth bins at the next tick's decision stage: ecology changes no
  agent positions/alive flags. Rebuild only after movement and after life.
- Fuse counting, prefix+offset initialization, scatter and stable row sorting
  into one Taichi invocation per rebuild (five ordered device offload tasks).
- Reset inactive-cadence actions in the existing utility pass. This removes a
  separate full agent pass. Utilities themselves are evaluated only by deciders.
- Add successful harvest/consume observation IDs in k_decide. Shared resolve_one
  retains standalone behavior; the integrated entry processes each old cell in
  row order, making scarce-resource allocation deterministic. Movers never
  modify stock, so pre-movement bins are valid for that entry.
- GPU property observation learns two sensor heads/L2 values on actual successful
  actions, using property truth only during observation (not agent planning).
- Queue and birth prefix loops explicitly serialize short tile-count arrays;
  all per-agent planning/scattering/application remain parallel.

Performance hypotheses at 200k (not measurements): ecology 2-3 ms, two bin
rebuilds 2-5 ms, decisions plus property learning 3-5 ms, social 5-12 ms after
concurrent G5 changes, life 4-8 ms, knowledge 5-10 ms after concurrent G4 changes,
queue <1 ms. These overlap a 40 ms budget but do not establish it. Metrics/Gini
are excluded from ordinary ticks and amortized only at sync boundaries. Sorted
cell bins cost O(sum(occupancy^2)) in the worst case; dense single-cell worlds
are a known scaling limit, not a promise of interactive arbitrary crowding.

First CPU integration pass: 11 passed in 353.15 s using fallback Python.
Renewed tests include multiple 256-row tiles and a 120-tick CPU comparison.
Final validation (venv python, Taichi CPU, TI_OFFLINE_CACHE=0): 12/12
tests/test_gpu_sim.py passed in ~417 s; 62/62 other test_gpu_* module tests
passed; bench smoke at N=64 prints ms/tick plus per-phase kernel counts.
