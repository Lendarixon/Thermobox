# Thermobox baseline GPU verification — 2026-10-28

**Result: NOT ACCEPTED. Static audit and candidate fixes completed; runtime verification is blocked.**
No Taichi test reached collection, no CPU smoke tick executed, and no Vulkan process was launched.
All fixes below are **unverified candidates**, not evidence of passing tests or GPU safety.

## Scope and rules

Read `gpu/TASKS.md`, `PHYSICS_PLAN.md`, the G1–G6 implementations, their tests,
and the relevant CPU ecology, Sim decision/resolution/lifecycle, genetics,
knowledge, inventory, market and violence implementations.
P6 explicitly defers the GPU physics layer until v2 stabilises. These cards
implement the conventional baseline; they do not implement temperature,
matter-based bodies/reproduction or physics-only knowledge transmission.
Changes were confined to `gpu/`, `tests/test_gpu_*.py`, and this requested report.
No installation, network access, git operation, game/server termination, or
direct Vulkan launch was performed.

## Execution evidence

- `venv/pyvenv.cfg` points to
  `C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe`.
  Access to that executable is denied in this execution environment. Every
  `venv\Scripts\python.exe` attempt returned **103** with
  `No Python at '"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe'`.
  This does **not** establish that Python is missing from the user's machine.
- Per-card pytest commands used the venv interpreter, `PYTHONPATH` set to the
  repository root, UTF-8 output, and `-p no:cacheprovider`.
  See `gpu/verify_cpu_attempts.json` and `gpu/verify_g1_cpu.log` through
  `gpu/verify_g6_cpu.log`. G6 included both metrics and table tests.
- CPU smoke attempts: `gpu/verify_smoke_attempts.json` and
  `gpu/verify_g1_cpu_smoke.log` through `gpu/verify_g6_cpu_smoke.log`.
  All failed before script execution with the same exit code 103.
- Required `launch.py status` failed before Python startup; it did **not** say
  `Stopped`. Evidence: `gpu/verify_preflight.log`.
- `Get-CimInstance Win32_Process` and `tasklist` returned access denied.
  `Get-Process` listed Python PIDs 3124, 11716, 15100, 16816 and python3.13
  PID 11148, but their command lines/workloads could not be established.
  GameInput service processes alone are not evidence of a running game.
  Neither the absence of games nor the absence of GPU/LLM work was established.
- Therefore the user's prerequisites for GPU execution were not met. The GPU
  error/driver-hiccup stop rule was not triggered: **nothing ran on Vulkan**.

## Per-card verdict

The counts below distinguish source functions from executed pytest cases.
New parameterized case counts were counted from source, not pytest collection.
Every card has **0 collected / 0 executed / 0 passed**, with no runtime timings.

| Card | Verdict | Existing test functions | New functions / planned cases | CPU tests | CPU ms/tick, 200k | Vulkan ms/tick, 200k |
|---|---|---:|---:|---|---|---|
| G1 ecology | **open defects** | 10 | 3 / 8 | startup blocked, exit 103 | N/A | N/A |
| G2 life | **open defects** | 8 | 2 / 6 | startup blocked, exit 103 | N/A | N/A |
| G3 decide/move | **open defects** | 8 | 4 / 4 | startup blocked, exit 103 | N/A | N/A |
| G4 knowledge | **open defects** | 13 | 3 / 5 | startup blocked, exit 103 | N/A | N/A |
| G5 interactions | **open defects** | 6 | 3 / 7 | startup blocked, exit 103 | N/A | N/A |
| G6 metrics/tables | **open defects** | 9 | 3 / 5 | startup blocked, exit 103 | N/A | N/A |

### G1 — ecology

Candidate fixes: reject negative/out-of-table compound IDs in the host emitter;
guard the device emitter's lower cell bound and compound upper bound; validate
state/config dimensions and the MAX_ELEMENTS limit; reject invalid host queue
limits/thresholds and handle `max_rows=0` explicitly.

Evidence locations: `gpu/k_ecology.py:107`, `gpu/k_ecology.py:294`,
`tests/test_gpu_verify_g1.py`. New tests compare 20 rounds of overcrowded waste
diffusion against actual `Ecology._diffuse`, check individual element budgets,
exercise 4 seeds, and compete 4097 biomass harvesters for 0/.125/100 units.
The original 200-tick clean-world test does not exercise waste weathering or
capacity eviction.

**Open:** `gpu/k_ecology.py:296` spins on a cell lock inside `@ti.func emit`.
Contending invocations in a GPU subgroup can prevent the lock owner from
progressing. Atomics do not make a spinlock safe under SIMT execution.
The new cell-owned emitter used by G2/G5 avoids that mechanism, but the public
G1 concurrent emitter still needs a queued/two-phase design and dedicated
bounded-process tests. No concurrent Vulkan emission is approved by this audit.
Host reaction callbacks and refreshed compound rows remain integration work.

### G2 — life

Candidate fixes:

- Death processing uses one thread per cell and serial occupants, so waste-row
  insertion cannot race. Full waste rows mineralize the evicted compound's
  actual elements via new `gpu/waste_serial.py`, instead of overwriting matter.
- Cache cell toxicity before processing deaths; otherwise one dying agent's
  inventory changes subsequent occupants' exposure within the same tick.
- Snapshot the original live population before births. Newly reused dead slots
  cannot become parents or gene donors while their fields are being written.
- Rebuild free slots before births, including deaths performed by G5; compute
  the ID floor over inactive as well as active slots; reserve i32 ID headroom.
- Sample actual valid neighboring cells, avoiding corner clamping bias.
- Match CPU stochastic rounding of the number of inherited memories, then
  sample without replacement. Original Bernoulli-per-slot inheritance matched
  only the mean, not the CPU distribution.
- Saturate age before i32 overflow and evaluate the sixth-power hazard
  difference through its binomial expansion. Accept NumPy/device toxicity
  tables and derive toxicity from `chem` when supplied.

Evidence: `gpu/k_life.py:138`, `gpu/k_life.py:279`, `gpu/k_life.py:321`,
`gpu/k_life.py:334`, `gpu/k_life.py:419`, `tests/test_gpu_verify_g2.py`.
New tests drop 257 colliding inventories and check every element; force slot
reuse across 80 birth opportunities on 3 seeds; check the actual free-list
partition and its uniqueness, monotonic IDs, energy plus heat, and inheritance
counts. The original uniqueness assertion on `flatnonzero(alive)` was tautological.

**Open:** no compile/runtime validation; one-cell crowding now serializes death
work and needs timing. Compound atom tables must cover the complete chemistry
registry and must be refreshed when it grows. Inactive slots carrying stale
energy/inventory are still a dangerous input to free-list rebuilding; unlike
CPU `genetics.reproduce`, the GPU does not yet refuse every such dirty slot.
`scalars[1]` in G2 still counts emitted quantity rather than mass, unlike G5.

### G3 — decide and resolve

Candidate fixes: reuse G4's hash helper, including CPython's negative-integer
hash convention; compute cadence without overflowing `tick + id`; account
consumption heat using the actual f32 energy change, matching `Sim._consume`.

Evidence: `gpu/k_decide.py:558`, `gpu/k_decide.py:694`,
`gpu/k_decide.py:754`, `tests/test_gpu_verify_g3.py`.
New tests cover signed subject extrema, IDs near INT32_MAX with period 3,
small consumption at energy 1e8, and frequency comparison against the actual
`Sim._choose`. The original utility test reconstructs reference math inside
the test; its action-distribution test only asserts that some action occurred.

**Open:** CPU choices include waste recovery and recipe opportunities that
the GPU utilities/intents omit. Seizure victim intents are not carried through
to G5's independently sampled target. Geography has roughness but no complete
passability-hook contract. Reaction/exploration/study/telling require the host
bridge/orchestration; they must not be reported as complete actions merely
because the decision kernel selects them. Extreme f32 magnitudes can make
rounded assimilation gain exceed available exergy, yielding negative heat;
this also needs an explicit representability policy for CPU parity.

### G4 — knowledge

Candidate fix: clamp exchange-commit hops to 127, matching write_slot and CPU
knowledge rather than allowing a retransmission to become 128.

Evidence: `gpu/k_know.py:804`, `tests/test_gpu_verify_g4.py`.
New tests exercise retransmission from hops=127, signed subjects, repeatable
exchange on fixed bins, and an independent counter-RNG reconstruction proving
the minimum sender ID wins an actual contested receiver slot. The original
conflict test accepted any of three sender IDs, not necessarily the minimum.

**Open:** exact/noise parity and 64-bit hash operations on Vulkan remain
uncompiled here. Atomic cell scatter has nondeterministic occupant order,
so partner selection can differ by backend even with the counter RNG. Host
wrappers do not yet match all CPU argument-validation behavior. Unique i32
agent IDs are an essential precondition of sender arbitration.

### G5 — interactions

Candidate fixes: use one thread per cell for seizure and spoilage; conserve
evicted compound elements with the shared cell-owned emitter; dissipate free
energy on combat death and increment both death counters; value barter using
the full L2 prediction plus remembered properties, without falling back to
true world properties when a belief happens to be zero; share G4's hash;
reject invalid spoilage dt; compute spoilage loss from stored f32 quantities;
perform bin prefix sums on device instead of host copies in the hot path.

Evidence: `gpu/k_social.py:291`, `gpu/k_social.py:596`,
`gpu/k_social.py:620`, `gpu/k_social.py:724`,
`tests/test_gpu_verify_g5.py`, `gpu/waste_serial.py:30`.
New tests force 257 compounds to compete for one cell's four waste slots,
exercise mutually attacking low-health populations on 3 seeds, and check
per-element conservation, free energy plus heat, death counters and invalid dt.

**Open:** no compile/runtime validation. The file changed during this audit,
including targeted-attack worker edits; final ownership-sensitive spoilage
loops were reapplied and source hashes saved. Do not accept results from a
different file revision. Barter still lacks the CPU rollback check using
actual rounded inventories/gains; quote noise, candidate ordering and loot
slot order differ from CPU. Explicit multi-agent offerer/acceptor lists are
not fully honored by the wrapper. Single-cell density can make serial social
work expensive. Death/free-list integration must be tested jointly with G2.

### G6 — metrics and tables

Candidate fixes: validate positive integral table capacity; validate every
destination field's presence, shape and f32 dtype before uploading any row,
preventing a malformed destination from causing partial table updates.
No change was made to the specified midpoint-based Gini formula.

Evidence: `gpu/tables.py:92`, `gpu/metrics_k.py:11`,
`tests/test_gpu_verify_g6.py`.
New tests cover 0/1/full live populations, 2e9-tick ages, failure before partial
upload, and an independent pairwise calculation of the histogram Gini.

**Open:** the card's midpoint estimator and its "~1 for one-owner" expectation
are incompatible at large population sizes. With 199999 zero-energy agents
and one owner of 100 units, 64 linear bins produce Gini below .001, whereas
the true Gini is .999995. The original test uses a zero-width first bin and
does not expose this bias. A separate zero bucket, sum-aware histogram, or
different estimator requires an explicit contract decision. f32 energy/age
and ecology/heat reductions can accumulate order-dependent error at 200k+.

## Smoke artifacts and continuation

`gpu/smoke_g1.py` through `gpu/smoke_g6.py` share `gpu/smoke_verify.py`.
Each starts with 200000 live agents and 512 spare slots, warms compilation,
restores state, measures exactly 20 ticks with synchronization, checks
per-element budgets and appropriate free/chemical energy budgets, and records
population, energy, inventory, confidence, births, deaths, trades and violence.
G6 also validates property-table uploads. Artifacts go to
`gpu/verify_results/gN_cpu.json` and `gN_vulkan.json`.
Vulkan requires a matching CPU artifact and checks the runner parent's lock,
exact `Stopped` LLM status, and process visibility before initializing Taichi.
Other unverified Python processes deliberately fail this preflight.

The smoke scripts themselves are **unexecuted Python code** in this environment;
their existence is not compilation, correctness, performance or stability proof.
CPU-backend versus Vulkan smoke comparison is also not end-to-end CPU Sim
parity. The actual Sim frequency regression is separate.

After restoring interpreter/process-inspection access and obtaining a stable
G5 revision, run all original/new GPU tests on CPU first. Then run each CPU
smoke directly with the same venv and repo-root PYTHONPATH. Only after those
pass and game/LLM prerequisites are established, run **serially**:

```powershell
venv\Scripts\python.exe scripts\gpu_run.py 120 gpu/smoke_g1.py
# Inspect exit status/output and driver health before continuing.
Start-Sleep -Seconds 10
# Repeat for g2 through g6; stop immediately on the FIRST GPU error,
# timeout, driver reset, display hiccup or failed invariant. Do not retry.
```

Do not interpret the runner's own 3-second pause as the requested 10-second
inter-run pause. All module timing cells remain N/A until actual runs finish.
`gpu/verify_source_hashes.json` records the reviewed implementation revisions;
revalidate after any worker writes. No native driver-stability claim is made.
