# PoolLayer GPU port (Taichi) — design, numbers, honest gaps

Status: implemented; `tests/test_gpu_pool.py` 10 passed (Taichi CPU backend).
Default tick order and `tests/test_gpu_sim.py` unchanged (pool is opt-in,
default OFF). No Vulkan executed anywhere.

## Design (gpu/k_pool.py)

- **State**: per cell a fixed table of K slots `(cid i32, qty f32)` plus
  `T_cell f32`, held in device fields owned by the pool engine (not in
  `gpu/layout.py`, which is frozen). K shapes the tables at build time and is
  mirrored in the params table.
- **One parameter table**: every pool constant (K, ignition_T, tolerable_T,
  heat_cap, diffusion_rate, cooling_rate, dust floor 0.05, heat-per-energy
  via heat_cap, burn_cap, ox_per_tick, T_ambient) lives in `params_f32` /
  `params_i32` uploaded once from the host; kernels read them, never inline
  literals for pool physics (Arrhenius `A=1`, `0.05` stability floor, `0.02`
  damage slope and `1e-9` empty-slot epsilon are arithmetic details shared
  with `ref_pool.py`, not pool constants).
- **Fire table**: host-precomputed rows (fuel cid, barrier, heat_per,
  consume, ash cid, ash_qty, gas_mass) linearised from one unit `chem.react`
  per fuel by `discover_fire_rows` / `sync_new_compounds`. Rows upload first,
  the row count (`I_N_FUEL`) publishes last — same rule as `gpu/bridge.py`.
  The device applies one burning fuel per hot cell per tick with the
  counter-RNG Arrhenius draw (`gpu/rng.py`, stream 900+fuel-row).
- **Ownership, no cross-cell races**: one thread per cell owns its lump row,
  T, and its eco stock/waste contributions — `stock`/`waste` rows are only
  touched by their own cell's thread, so no atomics there. Atomics touch only
  global scalar counters (events, masses) and the shared `atm_mass`.
- **step_device(tick) = 5 launches**: weather_absorb, fire, diffuse, commit,
  damage. No host download in the hot path. `take`/`put`/`metrics`/
  `sync_new_compounds` are explicit-sync host wrappers (same pattern as
  `k_life` harvest/emit wrappers).
- **Reference**: `gpu/ref_pool.py` is the float32 numpy mirror (same
  formulas, same counter RNG via `ref_uniform`).

## Deliberate deviations from world_pool.py (stubs / not ported)

- **Eviction neighbour move not ported**: the CPU moves the victim lump into
  a neighbour holding the same cid, else mineralises. A neighbour move is a
  cross-cell write (race); the GPU always mineralises the victim into the
  OWN cell's eco stock (mass-conserving, counted). Parity tests use worlds
  where the CPU would also mineralise.
- **Atmosphere is a scalar mass, not per-element atoms**: gas exchange adds
  `gas_mass` to `atm_mass f32` (mass-conserving by construction: fuel mass
  minus ash mass). The CPU `_atm_atoms` element vector is not ported.
- **Host chemistry search is bounded and linearised**: fire discovery runs
  host-side (`sync_new_compounds`, max 8 new cids, 64 trials each) and the
  device applies a linear per-unit row — no `chem.react` on device, no
  multi-reactant extents, no barrier-vs-dG re-evaluation per tick.
- **Agent affordances not ported**: `heat/agent_take/agent_put`, beliefs,
  K_CLASS learning, pending/expired heats, trash scavenging beyond the waste
  store, buildings — all stay host-side or are documented as out of scope.
  The damage hook IS ported (health `-0.02*excess` above tolerable_T).
- **Heat capacity is a single `heat_cap` scalar**, not derived from cell
  composition (a Codex pass may change this; the field is host-uploaded so a
  per-cell capacity field can replace it without touching kernels).

## Measured (Taichi CPU backend, this machine)

- `tests/test_gpu_pool.py`: 10 passed — mass conservation (take/put/merge/
  evict/fire, rel 1e-5), determinism (same seed twice, exact), parity vs
  `ref_pool` on a small world (exact cids/counters, rtol 1e-4 tables/T
  without fire; exact cids/counters, rtol 1e-3 with fire), fire gates
  (cold/no-fuel never burns; burns stop when fuel runs out), no negative
  qty, K-full eviction picks the lowest mass x (stability+0.05) victim,
  atomics-audit (no atomic targets the owned lump/T fields) + snapshot
  repeat determinism, GpuSim default-OFF unchanged, opt-in run exposes
  `pool_*` row keys.
- `gpu/bench_pool.py` (CPU): cells=1024 ~0.4 ms/tick, 16384 ~0.7 ms/tick,
  65536 ~1.6–5.0 ms/tick; 5 kernel launches/tick (budget <=6 OK); no
  per-tick host download in `step_device`.
- Full required suites: see test run below.
  (`pytest tests/test_gpu_pool.py tests/test_gpu_sim.py tests/test_gpu_life.py
  tests/test_gpu_ecology.py -q`: 43 passed — pool 10, sim 12, life+ecology 21.)

## Memory per cell (device)

Lump table: K slots x (i32 cid + f32 qty) = 8K bytes; T_cell + T_next:
8 bytes; ignited flag amortised ~4 bytes. At K=8: 64 + 8 + ~4 ≈ 76 bytes
per cell (plus shared property/atom/fire tables, negligible per cell).

## Honest failures / open risks

- Fire-row linearisation assumes the unit reaction scales; strongly
  nonlinear `chem.react` outcomes (catalysts, T-dependence inside react)
  will diverge from the CPU burn — parity holds only against `ref_pool`,
  not against `PoolLayer._burn_cell` with real chemistry.
- The Vulkan backend was never run (per task rules); `ti.atomic_add` on f32
  counters and the `ti.exp` paths need the lead's Vulkan smoke.
- `sync_new_compounds` inside `GpuSim.snapshot` runs host chemistry search
  at every sync (bounded but nonzero host cost); cadence may need a tick
  gate if it dominates.
