# Body array kernels (thermobox-gpu-body-20261030)

CPU implementation: `thermobox/body_batch.py`, `thermobox/body_observe.py`.
Reference retained verbatim: `decide_energy.choose_body`, `BodySnapshot`,
`plan_trade_body`, `Sim._observe_body`, `Sim._body_census`.
The runtime switch is `sim.body_batch`; setting it to `False` selects the
reference decision, observation and market valuation paths.
It defaults ON after preserving the baseline hashes, all previously passing
test cases and the playable gate. The full pytest command still encounters
the same pre-existing Taichi CPU native exception: the passing prefix increases
from 498 to 516 because of the 18 new tests. This is baseline parity, not a
claim that the full suite is green. For the reference in all subprocesses,
set `THERMOBOX_BODY_BATCH=0` before starting Python; a per-instance override
takes precedence. No configuration serialization or existing config hashes change.

## Layout and bounds

`N` is the actual batch size, `L=MAX_ELEMENTS=16`, `E=cfg.n_elements<=16`,
`M=MEM_SLOTS=32`, `R=2*M=64`, `P=M=32`, `I=INV_SLOTS=8`,
`W=CELL_WASTE_SLOTS=4`, `C=1+R+I+P+W+1+1=111`.
Routes, places and candidate outputs have these fixed padded maxima. Counts
select valid prefixes. Route padding has cid -1. Candidate padding is never
sampled. Recipes have a categorical table of `T` rows; each organism can
remember at most 64 routes regardless of T. Route sort is stable by
`(nutrient/atomization/recipe, cid-or-recipe-id)`.

All decision quantities, beliefs, prices, physiology, intermediate products,
and scores are **float64**. Gather promotes original float32 memory/cargo
values without changing their values. Indices and categorical decision arrays
are int64. Observation copies retain the native contract dtypes.

Common snapshot output arguments, in exact order:

| Name | Shape | dtype | Columns / meaning |
|---|---|---|---|
| ri | N,R,3 | i64 | cid, route kind (0/1/2), recipe id (-1 primitive) |
| rf | N,R,6 | f64 | stoichiometric n, signed net, upfront work, confidence, deficit cap (-1 absent), meal cap |
| atoms | N,R,L | f64 | delivered atoms per route extent |
| co | N,R,E | f64 | environmental co-inputs per extent |
| pi | N,P,3 | i64 | remembered cell, resource, cid |
| pf | N,P,3 | f64 | expected amount, confidence, Manhattan distance |
| counts | N,3 | i64 | valid route count, place count, limiting element |
| deficit | N,L | f64 | max(2*birth-body, 0) |
| prices | N,L | f64 | minimum remembered procurement expense per expected atom |
| env | N,E | f64 | remembered current-cell elements; last memory slot wins |
| params | N,7 | f64 | gamma, phi, energy, demand, room, move work, decision period |

## Kernels and signatures

Every compiled function takes only arrays and scalars. Inputs are not mutated;
results are returned as arrays/scalars. `parallel=True` only distributes
independent agent rows. There are no random-generator, simulation, chemistry,
dictionary or Python-object arguments in compiled code. `fastmath` is off.

### snapshot_kernel

```
snapshot_kernel(body, birth, x, y, mk, ms, mv, mc,
                bc, br, ba, bn, bw, bf,
                recipe_cid, recipe_n, recipe_atoms, recipe_co,
                mass, params, width, height, E, syn)
    -> (ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params_copy)
```

| Arguments | Shapes and dtypes |
|---|---|
| body, birth | N,L f64 |
| x, y | N i64 |
| mk, ms | N,M i64 |
| mv | N,M,3 f64 |
| mc | N,M f64, already decayed memory confidence |
| bc, br | N,M i64, body-memory cid/recipe |
| ba | N,M,L f64, remembered atom census |
| bn, bw, bf | N,M f64, remembered net/work/decayed confidence |
| recipe_cid | T i64 |
| recipe_n | T f64 |
| recipe_atoms, recipe_co | T,L and T,E f64 |
| mass | L f64 |
| params | N,7 f64 (phi is computed into a copy) |
| width, height, E | integer scalars |
| syn | f64 scalar |

Replaces `BodySnapshot.__init__`: physiology, memory decoding, witnessed-route
suppression, stable route ordering, deficit/meal/co-input caps, replacement
prices and current environment. It reads no ecology or chemical properties.
Procurement is bounded by P*R*(P+L); sorting by R*R. `witnessed[T]` is a
temporary categorical mask, not an organism memory expansion.

### candidate_kernel

```
candidate_kernel(<eleven common snapshot arrays>, birth, mass, syn, energy_cap,
                 inv_ids, inv_qty, waste_ids, waste_qty,
                 mate_offsets, mate_ids, mate_cid, mate_qty,
                 base, width, x, y)
    -> means, sigmas, ai, aq, nc, has_trade
```

`birth[N,L]`, `mass[L]`, `inv_qty[N,I]`, `waste_qty[N,W]`,
`mate_qty[H,I]` are f64. `inv_ids[N,I]`, `waste_ids[N,W]`,
`mate_offsets[N+1]`, `mate_ids[H]`, `mate_cid[H,I]`, `x[N]`, `y[N]`
are i64. `syn`, `energy_cap`, `base` are f64; `width` is an integer.
`H` is the number of sensed nonempty partner inventories across the batch.
Partner rows are CSR ordered by agent index; each cargo is sorted by cid.
This avoids allocating an N-by-maximum-cell-occupancy tensor. H is bounded by
the population's same-cell pairs; no partner is truncated.

Outputs: `means[N,C]`, `sigmas[N,C]` f64; `ai[N,C,5]` i64;
`aq[N,C,2]` f64; `nc[N]` i64; `has_trade[N]` bool.
`ai` holds act, cid/resource, kind/want-cid, recipe/dy, dx/target-id;
`aq` holds quantity and wanted quantity. Python decodes only the winning row.
Replaces consume, unknown-consume, place, waste, barter and capability scoring
in `choose_body`, and the numerical search in `plan_trade_body`.
Barter fractions remain exactly (.25,.5,1.), with original strict-greater
tie handling and original candidate order. Temporary portfolios use valid
prefixes, bounded by R routes and R+E stock columns.

### market_kernel

```
market_kernel(<eleven common snapshot arrays>, inv_ids, inv_qty, mass, syn,
              cap, offsets, give, q, get, r) -> surplus
```

`inv_ids[N,I]` i64, `inv_qty[N,I]` f64, `mass[L]` f64,
`syn/cap` f64 scalars. `offsets[N+1]`, `give[J]`, `get[J]` i64;
`q[J]`, `r[J]`, `surplus[J]` f64. Jobs are grouped by the organism whose
private valuation is requested. Each before-value is evaluated once per row;
each feasible exchange job uses the same finite planner as `BodySnapshot.exchange`.
Unlike offer construction, resolution checks feasibility against the dict's
last duplicate holding and clamps the outgoing cargo at zero, exactly as the
reference does. J is bounded by offered same-cell pairs plus proposers.

`prepare_market` gathers current post-move/harvest/reaction snapshots once,
evaluates all potential surpluses, and keeps the existing order of random
proposer permutations, partner preference, used-agent exclusion, inventory
transactions, audit and logs in `Sim._clear_market_energy`. Successful trades
remove both participants from further use, so the unused participants' cargo
and private valuation remain frozen. Prepared surpluses are cleared immediately
after the market phase. `BatchSnapshots` lazily materializes views only for
market logging / fallback; there are no per-agent Python route dictionaries
on the batched decision path.

### sense_partners_kernel

```
sense_partners_kernel(idx, cells, has_cargo, alive, ids, member_order,
                      cell_offsets, cargo_ids, cargo_qty)
    -> mate_offsets, mate_ids, mate_cid, mate_qty
```

`idx[N]`, `cells[N]`, `alive[A]`, `ids[A]`, `member_order[A]`,
`cell_offsets[width*height+1]` are i64; `has_cargo[N]` bool;
`cargo_ids[A,I]` i32 and `cargo_qty[A,I]` f32 are raw sensed inventory rows.
Outputs have the candidate kernel's CSR mate layout, with i64 ids and f64
quantities. It replaces `_sense_trade_partners`' per-agent Python inventory
aggregation: positive slots only, duplicate sums in slot order, sorted cids,
partner ordering by original agent index, exclusion of self and empty cargo.
Only the original sensory adapter reads cross-agent inventories (its optional
`packed=True` branch gathers raw arrays); evaluation receives the filtered
result. Loops are bounded by I*I for each cargo and cell membership for each
decider. There is no truncation of crowded cells and no atomic reduction.

### observe_kernel

```
observe_kernel(mk, ms, mv, mc, mt, src, hops,
               bc, br, ba, bn, bw, bf, bt,
               subj, cid, qty, noise, count, inv_cid, waste_cid, waste_qty,
               atom_ids, atom_table, genome, energy, health, move, base, tick, E)
    -> copies of the first fourteen arguments
```

| Arguments | Shapes and native dtypes |
|---|---|
| mk; ms; mv | N,M i8; N,M i32; N,M,3 f32 |
| mc; mt; src; hops | N,M f32; N,M i32; N,M i64; N,M i8 |
| bc, br; ba | N,M i32; N,M,L f32 |
| bn, bw, bf; bt | N,M f32; N,M i32 |
| subj, cid | N,2*(E+2) i64 |
| qty, noise | N,2*(E+2) f64 |
| count | N i64 (E+2 or 2*(E+2)) |
| inv_cid; waste_cid; waste_qty | N,I i32; N,W i32; N,W f32 |
| atom_ids; atom_table | U i64; U,L f64, sorted sensed categorical census table |
| genome; energy; health; move | N,16 u8; N f32; N f32; N f64 |
| base; tick; E | f64 scalar; integer scalars |

Replaces repeated `_observe_body` memory writes and `_body_census(net=None)`.
Each row writes its copy sequentially, preserving set-associative replacement,
float32 observation rounding, keyed sensor noise, first-match/empty/oldest
census selection and census de-duplication order. It calls the existing compiled
`knowledge.need_attention`, `_write_slot`, `_census_slot` (unchanged).
Loops are bounded by 2*(E+2)+I+W observations/censuses and M slots.
The adapter draws the two visible-cell coordinates per agent in original order,
gathers only those cells and observed/cargo/waste atom censuses, then scatters
the returned private memory rows. It never accesses the GPU.

### Shared scalar/row helpers

| Signature | Meaning / reference |
|---|---|
| dot(a[L]:f64, b[L]:f64) -> f64 | bounded scalar product for procurement and immediate meal outcomes |
| environment_at(cell:int, pi[P,3]:i64, pf[P,3]:f64, np_:int, E:int) -> f64[E] | `BodySnapshot.environment_at`, last slot wins |
| portfolio_arrays(ri[R,3]:i64, rf[R,6]:f64, atoms[R,L]:f64, co[R,E]:f64, nr:int, ids[I]:i64, qty[I]:f64) -> cids[G]:i64, consumes[nr,G+E]:f64, head[G]:f64 | bounded unique sorted route columns and inventory's last duplicate wins |
| stock_with(head[G]:f64, env[E]:f64, col:int=-1, delta:f64=0) -> f64[G+E] | candidate stock concatenation/delta |
| column(cids[G]:i64, cid:int) -> int | bounded column lookup, -1 if absent |
| body_fast.planner(s[G+E], inputs[nr,G+E], atoms[nr,L], net[nr], work[nr], need[L], prices[L], mass[L], energy, syn, gamma, energy_cap) -> f64 | unchanged finite greedy `processing_value_trusted`; all arrays/scalars f64; up to nr greedy steps |

The serial variants compile the same source with `prange` treated as `range`.
They have distinct cache names: Numba's disk cache key does not include the
parallel flag. Cohorts below 256 use these variants to avoid OpenMP overhead.
Both variants have explicit randomized reference coverage.

## Numerical and RNG contract

No kernel draws RNG. For each index in the supplied order, scatter draws one
`integers(4)` followed by one `normal(means, sigma)` with exactly the valid
candidate count. Observation's two coordinate draws are also sequential.
There is no parallel floating reduction over agents and no atomic accumulation.

The bounded `dot` helper sums in element order; NumPy/BLAS may sum products in
a different order. The only permitted relative 1e-12 comparisons in new unit
tests cover these procurement prices and derived candidate/exchange values.
Action dictionaries, chosen quantities, complete RNG state and trajectory
arrays are compared **exactly**. All existing tolerances and hashes are intact.
Array `exp` for confidence decay and keyed-noise `log/cos/sqrt` remain NumPy
array preprocessing in gather, retaining the reference's ufunc bit patterns.

## Taichi / Vulkan translation

Use f64 throughout decision and surplus kernels, including pow/gamma, prices,
affordability and dot accumulators. Disabling f64 or using f32 intermediates is
not compatible with the decision contract. Disable reassociation / fast-math
and preserve within-agent loop order and strict comparisons. Preserve the
float32 sensor casts before and after perturbation. The existing GPU f32 agent
mirror is not a drop-in replacement for these body arrays.

Replace variable-size temporary portfolios, `unique` and witness masks with
fixed R / R+E scratch arrays and explicit counts; recipe membership can use a
bounded scan over witnessed route ids instead of T mask entries. CSR partner
and exchange jobs can remain external arrays. Parallelize only independent
agent rows. No atomics are required for decision, sensing or surplus values.
Atomic market settlement and intake into shared cell stocks must retain their
existing serialized order (or prove an equivalent ordering), rather than use
unordered float atomics. Random draws can be supplied by the unchanged host
stream. Replacing NumPy exp/noise ufuncs needs a new bit-parity check.

## Verification and scope

`scripts/body_batch_gates.py before --batch off` and
`scripts/body_batch_gates.py after --batch on` store full gate logs and exit codes
under `reports/body_batch/`; `scripts/body_batch_bench.py` times sim.step for
ticks 1..50 via the actual play parser and game builder, including the first
step's cache load/JIT work. It also records every individual tick duration.
The new tests compare every alive agent at every tick for seeds 1/2 over 150
ticks, full reference/batch trajectories, randomized snapshots/candidates,
sensor writes and market valuations, including both dispatch sizes.

Intake's shared-stock transaction, chemistry discovery, output rollback and
audit still use `_consume_body`. Its physical event loop has not been ported.
Performance evidence and any unmet target are recorded in
`reports/body_batch/RESULTS.md`; this document does not claim GPU readiness.
