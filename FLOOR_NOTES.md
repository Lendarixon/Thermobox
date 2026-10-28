# G1/G2 fixed-floor investigation (worker notes)

CPU backend only (`layout.init("cpu")`). No Vulkan execution by this worker.

## G1 ecology (`gpu/k_ecology.py`)

1. Five kernel launches per tick (regrow, weather, biology, snapshot, gather).
   Fused to two: `k_prepare` (regrow + weather + biology + snapshot) and
   `k_gather`. Legacy 5-launch path kept behind `THERMOBOX_FLOOR_LEGACY=1`.
2. Per-cell `ti.atomic_add(scalars[2], ...)` from 4096 threads serialises on
   one address. Fixed with per-cell `influx_f[c]` written in `k_prepare` and
   a single-thread reduction fused into the head of `k_gather` (one launch,
   zero hot-path atomics). Expected gain: removes the contended-atomic floor.
3. `sqrt`/division per waste slot in the gather loop. Hoisted into a
   build-time `diffuse_factor_f[cid]` table. Expected gain: small.
4. `emit` `@ti.func` used a cell spinlock (`while atomic_add != 0`); unsafe
   under SIMT (owner may never progress) and a serialisation floor if ever
   hit in a tick. Replaced with lock-free row update; the hot path
   (regrow/weather/biology/gather) never takes the lock. Sequential results
   identical. Expected gain: removes deadlock hazard, no contended section.
5. Diffusion stays a per-cell gather (no atomics, no scatter races).

Launches per tick: 2 (prepare, gather). `kernel_launches_per_tick = 2`.

## G2 life (`gpu/k_life.py`)

1. `step_device` launched 8 kernels (standalone) / 10 (integrated hook path)
   and rebuilt the free list twice per tick. Now 5 / 7: dropped the
   pre-metabolism rebuild, fused snapshot+heat-clear into `_k_birth_prep`,
   fused toxicity-cache+metabolism into `_k_metab_device`.
   Legacy sequence kept behind `THERMOBOX_FLOOR_LEGACY=1`.
2. `_k_device_free` used `ti.loop_config(serialize=True)`: a single-thread
   scan over up to 200k slots. Now parallel atomic append; serial order kept
   only when `deterministic_births=True`. Expected gain: removes serial-scan
   floor on the default path.
3. `bin_agents` was 5 launches; offsets init fused into the prefix-sum
   kernel tail (4 launches). Serial 4k prefix kept (microseconds on CPU,
   one launch).
4. Public `metabolism()`/`births()` still sync to host (tests rely on it),
   but `step()`/`step_device()` never call `.to_numpy()` in the hot path:
   device-side `_k_device_totals` + one scalar mirror. Expected gain:
   removes per-tick host syncs/downloads (two whole cell arrays + scalars).
5. Metabolism stays one thread per cell with a serial occupant loop so
   same-cell death drops cannot race; toxicity is cached per cell at the top
   of the fused kernel, before any death in that cell mutates waste.

Launches per tick (standalone, excl. bins): 5
(metab_device, birth_prep, device_free, births, device_totals).

## How to run

CPU (default):
`set PYTHONPATH=<repo>` then
`venv\Scripts\python.exe gpu\bench_floor.py` (N from `THERMOBOX_BENCH_N`,
default 5000). Times each stage and the total per tick with `ti.sync`,
prints a table plus launches per tick. `THERMOBOX_FLOOR_LEGACY=1` compares
the old launch sequence.

Vulkan: only via `scripts/gpu_run.py` (lead-owned); the script uses Vulkan
only when started that way (`THERMOBOX_GPU=1` + held lock).

## Acceptance

Public `build()`/method names unchanged; hooks used by `gpu/gpu_sim.py`
(`table_fields`, `kernel_launches_per_tick`, `init_child_func`,
`birth_alive`, `birth_heat`, `free_len`, `next_id`,
`refresh_atom_counts`, `step_device(tick, births_hook)`) kept working.
Correctness: existing G1/G2 tests green on CPU; Vulkan timing goals
(g1 <= 0.5 ms, g2 <= 1.5 ms at N=5000/20000) verified by the lead.

## CPU-side measurements (Taichi CPU, 64x64, N=5000, median of 5)

New path: g1 prepare 0.11 + gather 0.11 = 0.22 ms (2 launches);
g2 bin 0.29 + metab 0.13 + birth_prep 0.07 + free 0.06 + births 0.10 +
totals 0.09 = ~1.0 ms/tick (9 launches: 4 bin + 5 step).
Legacy path (`THERMOBOX_FLOOR_LEGACY=1`): g1 0.70 ms (5 launches);
g2 ~1.4 ms (13 launches: 5 bin + 8 step).
CPU ratios are not Vulkan proof, but launch counts (g1 5->2, g2 13->9)
and the removed serial sections / host syncs are backend-independent.
20-tick device-path conservation check: mass relerr 8e-9.
