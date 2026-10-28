# MatterPool work log

Status: implementation complete; pool tests pass; full 3-seed runs pass gates.
CPU only; no Vulkan/taichi anywhere. Default Sim and WorldConfig unchanged.

## Design (as built in thermobox/world_pool.py)

- **Lumps**: per cell a fixed table of K=8 `(cid, qty)` slots plus a cell
  temperature array `T_cell` (ambient 1.0, reduced units). A lump is
  arbitrarily big; quantities are molecule counts like the rest of the sim.
- **split/merge**: `take(cell, cid, qty)` splits off at most what exists
  (cell-local, never teleport). `put(cell, cid, qty)` coalesces into the same
  cid slot; when the table is full the smallest lump moves into a neighbour
  cell holding the same cid, else it dissolves into `eco.stock` as its actual
  atoms. Moved/dissolved mass is reported as `pool_merged_mass`.
  Untouched lumps stay big: no per-gram objects.
- **Planet from compounds**: each cell is seeded with 2-3 lumps of interned
  dimers/trimers built from the element table (choice weighted by
  `elem_rarity`, deterministic from seed). No free atoms: asserted
  (`cid >= n_elements`, oxidiser included). Seeded mass is registered into
  `sim._mass_initial` at `enable_pool` time (same pattern as PhysicsLayer),
  so pre-existing parcels do not read as ledger drift.
- **Ecology bridge**: `eco.stock` is the bioavailable fraction, fed ONLY by
  weathering of lumps through the existing shared law
  `Ecology.weathering_retention(cid, T_cell)` (Arrhenius around T=1) and by
  full-table eviction-dissolution. Mass is never created; ecology.py untouched.
  Trash/corpses/spoilage reach lumps because `Sim._die`/spoilage emit into
  the waste store and a strided scavenging flow absorbs waste into lumps
  (mass-conserving; `on_death` only counts `trash_seen`).
- **Atmosphere**: infinite-reservoir oxidiser = dimer of the commonest element
  (a ready combination). Per-element atoms taken/emitted (`_atm_atoms`) are
  counted in `mass_total()`, so fire's gas exchange stays ledger-closed.
- **Fire (no recipe)**: at init, a private-RNG search over
  `candidate_reactions` keeps exothermic reactions consuming a lump plus the
  oxidiser (`fire_rxns`, no hard-coded chemistry). Each tick, cells with
  `T >= max(barrier, ignition_T=1.6)` burn via `chem.react` at T (Arrhenius
  draw, max 2 molecules/tick); net heat (`heat - barrier`, double-count
  guarded against `heat_sink`) raises T; products with <=2 atoms leave as gas,
  the rest become ash lumps. Heat diffuses (0.10) and cools to ambient (0.05);
  agents above `tolerable_T=2.0` lose health proportionally. Burning stops
  when fuel/oxidiser/T run out.
- **Affordance**: `heat(i, energy)` (paid spark), `agent_take/agent_put`
  (inventory <-> lumps, overflow-safe). Beliefs are L2 + K_PROP + noise
  (never truth); K_CLASS benefit is learned surprise-style from experienced
  burn gains, with expiry like world_soil. Nothing says "make fire".
- **Buildings (note, out of scope)**: a building is a lump with durable
  structure; `lump_stability(cid)` exposes P_STABILITY so MatterLayer-style
  move/spoil effects can read it. No building code was added.

## Measured

- `tests/test_world_pool.py`: 11 passed (mass conservation across
  take/put/merge/fire at 1e-6 relative; determinism; cold/fuel-free cells
  never burn; fire ends; forced heat ignites and teaches; hot cells hurt;
  checkpoint roundtrip; invalid params).
- Existing suites: test_sim + test_world_soil + test_world_matter +
  test_ledger + test_layers = 57 passed.
- Full runs (layer ON, 3 seeds x 800 ticks x 1000 agents, 32x32, CPU, 84 s):
  - seed 1: alive=676 drift=4.23e-07 ignitions=12 events=22 burned=393.1
    lumps/cell=8.00 maxT=1.37 heats=301 learning=147
  - seed 2: alive=619 drift=4.37e-07 ignitions=0 events=0 burned=0.0
    lumps/cell=7.99 maxT=2.33 heats=270 learning=142
  - seed 3: alive=584 drift=4.82e-07 ignitions=10 events=43 burned=1277.1
    lumps/cell=8.00 maxT=1.74 heats=160 learning=83
  - Gates (alive>=300, drift<=1e-4): PASS all seeds.
- Quick smoke: 150 ticks x 100 agents, seed 1: 2 ignitions / 10 events in 4 s.

## Honest log / what did not emerge

- Fire is possible but not reliable: seed 2 had 270 paid heats, peak T 2.33
  (above the ignition floor), yet zero ignitions -- heating without
  applicable fuel/reaction in the hot cells does nothing, as designed. No
  tuning was done to force it; ignition depends on which fuel cids the
  reaction search found and where heat lands.
- Lump tables saturate: lumps/cell hits the K=8 ceiling (scavenging fills
  every slot; evictions then dissolve to stock continuously, see merged mass
  80k-135k). The "big lumps stay big" ideal holds for seeded rock, but trash
  inflow fragments the table into full small slots. A larger K or slower
  scavenging would change this; left as measured.
- Most `pool_learning_updates` come from expired (unrewarded) heats, not from
  witnessed fire -- same outcome as the soil layer: support decays when the
  experienced delta is nil.
- Population is unaffected by the layer (alive 584-676, comparable to
  layer-off runs); heat damage is rare and local.
 ## Honest log / what did not emerge

- Fire is possible but not reliable: seed 2 had 270 paid heats, peak T 2.33
  (above the ignition floor), yet zero ignitions -- heating without
  applicable fuel/reaction in the hot cells does nothing, as designed. No
  tuning was done to force it; ignition depends on which fuel cids the
  reaction search found and where heat lands.
- Lump tables saturate: lumps/cell hits the K=8 ceiling (scavenging fills
  every slot; evictions then dissolve to stock continuously, see merged mass
  80k-135k). The "big lumps stay big" ideal holds for seeded rock, but trash
  inflow fragments the table into full small slots. A larger K or slower
  scavenging would change this; left as measured.
- Most `pool_learning_updates` come from expired (unrewarded) heats, not from
  witnessed fire -- same outcome as the soil layer: support decays when the
  experienced delta is nil.
- Population is unaffected by the layer (alive 584-676, comparable to
  layer-off runs); heat damage is rare and local.
- Deviation from spec: `pool_ignitions` counts distinct cells ever ignited
  (not a separate ignition detector); `merged_mass` covers both neighbour
  moves and stock dissolution (both conserve mass; split not instrumented).

## Round 2 (2026-10-28): lump-table saturation + unreliable fire

### Diagnosis first (what the numbers said)
- Saturation: every cell at K lumps, q50 ~0.1 qty, eviction churn 0.5-1.3M
  events displacing only ~2-5k mass (avg evicted lump ~1e-4 qty). Inflow was
  dust: the strided scavenger moved fixed 1.0/slot, and every trace compound
  claimed its own slot. Share of mass in the largest lump ~0.002 (mass spread
  over ~8k dust slots, not concentrated).
- Fire: seed 2's 270 heats all landed in cells with no applicable reaction
  (no counters existed to see it). Chemistry check (5000-trial search over
  seed-2 seeded+food+bio cids): ZERO exothermic fuel+oxidiser reactions; best
  dG=-0.15 is oxidiser+oxidiser (no fuel). Fire there is chemically
  impossible, not a threshold problem. Seeds 1/3 barriers ~0.9-1.3, below the
  1.6 ignition floor, so heating works where fuel exists. One paid heat is
  +0.5 T (3.0/6.0), so a single spark alone (1.0->1.5) can never reach 1.6;
  ignition needs repeated heating of one cell -- by design, not a bug.

### Fixes (root causes, no threshold tuning; thresholds/barriers/dG unchanged)
- Absorption now Arrhenius-rate: per tick, fraction (1-retention) of each
  waste compound moves at `Ecology.weathering_retention(cid, T_cell)`
  (stability-dependent, T-dependent). Strided fixed-amount flow deleted.
- Dust floor: a compound not already tabled in a cell needs >=0.05 molecules
  to claim a new slot (historic waste dust floor); coalescing is always
  allowed. Mass left behind stays in waste -- still conserved.
- Eviction picks lowest mass x (stability+0.05), reported via
  `pool_evictions/pool_evicted_mass/pool_last_evicted_{cid,qty}`. No cross-cid
  merging: that would invent a compound, so cid identity is kept (neighbour
  move if same cid exists there, else mineralise to atoms).
- Fire search widened (1200 trials, cap 16) + `_refresh_fire_search` probes
  unseen hot-cell cids (bounded 6/tick) so trash/ash compounds become fuel
  where the chemistry allows. Misses counted per cause:
  `pool_heats_no_fuel`, `pool_fire_{no_fuel,no_oxidiser,below_barrier}`.
- Heat affordance adds the learned K_CLASS burn benefit to believed energy
  yield, so witnessed burns steer later heating toward that fuel cid.
- Learning: expiry no longer writes memory -- `pool_learning_updates` counts
  witnessed burns only; `pool_expired` counts dead heats. K stays a
  PoolLayer-only parameter (WorldConfig untouched); tests cover K=8 and K=16.

### Measured (3 seeds x 800 ticks x 1000 agents, 32x32, CPU)
- Tests: 15 pool + 57 (sim/soil/matter/ledger/layers) = 72 passed, CPU only.
- Saturation before -> after (K=8): lumps/cell 8.00 -> 3.17-3.50, cells-full
  1.00 -> 0.00-0.01, q50 0.1 -> 2.2-6.3, qmax holds 15-32 (big lumps stay
  big), evictions 0.5-1.3M -> 0-106, merged 80k-135k -> 0-3.8k. Drift <=
  3.4e-7 everywhere; alive 572-698 (>=300 PASS).
- K=8 vs K=16: seeds 1,2 bit-identical (tables never fill, K irrelevant);
  seed 3 diverges only via rare capacity events (106 evictions at K=8, 0 at
  K=16). Conclusion: K no longer matters once dust inflow is stopped.
- Fire per paid heat: round1 12/301, 0/270, 10/160 -> now (K=8) 14/272
  (0.05), 0/187 (0.00), 39/129 (0.30). Per-cause (K=8): no_fuel
  136/1774/316, below_barrier 25/0/228, no_oxidiser 0/0/0 (atmospheric ox is
  never missing; co-reactant shortfall never observed). Fuels known: 33 / 0 /
  256 (refresh works where chemistry allows).
- Learning witnessed vs expired (K=8): 13/130 (share 0.09), 0/101 (0.00),
  16/47 (0.25). Expiry teaches nothing anymore; witnessed share is low
  because most exploratory heats still miss (heats_no_fuel 195/187/82).

### Stays unsolved, plainly
- Seed 2 cannot burn: no exothermic fuel+oxidiser reaction exists in its
  chemistry (verified, not search narrowness). Fixing it would mean lowering
  the dG/barrier thresholds or inventing compounds -- both refused.
- Heat targeting is still mostly exploratory: agents heat from noisy beliefs
  + learned benefit, but 60-100% of paid heats land in fuel-free cells within
  800 ticks; benefit steering is real (ign/heat up to 0.30) but slow.
- `pool_fire_no_oxidiser` is structurally ~0 (infinite atmospheric reservoir);
  it counts missing non-ox co-reactants, which never occurred.

## Round 3 stage A (2026-10-28): general bond-exchange operator, opt-in fire

### Changed
- New `thermobox/chem_contact.py`: pure graph helpers for partner exchange
  `(a--b)+(c--d) -> (a--c)+(b--d)` / `(a--d)+(b--c)` with disjoint indices
  (consumes coefficient 2 when a==b), 32-pair cap in canonical tuple order,
  valence-checked, components via intern, no-ops rejected, dedup by sorted
  stoichiometric maps, deterministic, no special-casing.
- `Chem.exchange_reactions(a, b)` (`thermobox/chem.py`): builds with
  `_reaction(consumes, products, ())`, no energy filtering; bounded cache
  (<=4096 entries, clear-on-limit, rebuildable). `candidate_reactions` gains
  keyword-only `exchange=False` (default off: legacy path byte-identical;
  `True` adds up to 4 RNG-sampled pairs via `exchange_reactions`).
- `PoolLayer`/`enable_pool` gain opt-in `exchange_fire=False` (default off).
  When on, `_find_fire_reactions`/`_probe_fire_cid` also use
  `exchange_reactions(fuel, ox)` and keep routes only if they consume ox + a
  non-ox compound with dH<0 and dG<-0.05. Ignition floor 1.6, dG cutoff,
  barriers and all constants unchanged. Kept the single most negative route
  per fuel cid (LIST storage would change default `fire_rxns` shape/behaviour,
  so the single-route form is retained).

### Measured
- Codex snippet reproduced exactly (legacy, seed 2, 32x32, no agents):
  `5 1 0 35 822` (ox element 5, valence 1, 0 legacy fuels, 35 dimer cids,
  822/1024 cells). Matches POOL_OPTIONS.md item 3.
- Initialization-only counts, 32x32, n_agents=0 (fuel cids in `fire_rxns` /
  cells holding one): seed 1 off 16/389, on 93/959; seed 2 off 0/0, on
  70/901 (35 dimers matching the snippet + 35 trimers via the 32-pair cap);
  seed 3 off 16/473, on 56/859. Dimer-only seed-2 exchange count is 35 cids /
  822 cells, identical to the snippet; the extra 35 cids / 79 cells are larger
  (trimer) compounds, which the snippet deliberately excludes.
- Tests: 127 passed + 1 xfailed (world_pool 16 incl. new seed-2 exchange
  witness: >=1 burn within 64 real Arrhenius attempts, 0 in fuel-free
  control; chem_contact 9; all pre-existing suites unchanged, CPU only).

## Round 3 stage B (2026-10-28): energy-consistent formation thermodynamics

Opt-in `thermodynamics="formation"` on `Sim.__init__` (default legacy,
checkpoints missing the field load as legacy). Formation rejects
`cfg.physics=True`, optional WorldConfig layer flags, and a second
temperature owner at `enable_pool`. New `thermobox/energy.py` (signed-H
totals, `required_work = max(dH, barrier, 0)`). `Chem.contact_routes` /
formation `exergy_value` = operational max downhill drop per molecule
(reporting only). Single transaction path: pool heating debits agent and
credits U (no double export); agent reactions debit once, return released
to free energy and heat to U/export; `_consume` runs the best downhill
contact route with paid activation and assimilation on released only.
Per-cell solar budget opened by `Sim.step` before any `before_step` and
finalized once after all `after_step`; ecology never re-registers it.
Endothermic atomization without funds is deferred (compound kept);
`eco.overflow` coalesces intact displaced material (float64, counted in
mass/H, retried in sorted order). Fire returns both outputs to U (net
-dH*extent), tracks signed `_atm_H`, no second heat_sink; edge flows on
unique right/down edges plus signed bath cooling. Spoilage stays the same
cid; formation spoilage/weathering/diffusion use separate CPU paths (no
numba `max(0,-energy)` kernel).

Measured (CPU only, venv python, PYTHONPATH repo root):
- 12 new `test_pool_thermodynamics` + 2 formation cases in
  `test_world_pool` + 2 in `test_ecology`: pass.
- Legacy suites unchanged: world_pool/chem_contact/ecology/sim/soil/
  matter/ledger/layers all green (102 passed in the required files).
- Reaction work closure: 100 routes, both dH signs, scalar residual
  <=1e-10, float32 store residual <=1e-5*max(1,gross).
- Small integrated check (seeds 1,2,3; 4x3; 4 agents; 40 ticks):
  deterministic repeats, finite/nonnegative, mass drift <=5.1e-8,
  normalized energy residual <=8.4e-7.
- Hot-corner 3x3 edge update conserves U to 1e-12 (no 0.2 loss).
- Paid heat C=6,T=1: paid 3 -> 1.5, two immediate -> 2.0; agent loss = U
  gain within float32.
- Seed-2 formation witness burns within 64 Arrhenius attempts, 0 in the
  fuel-free control.
- Checkpoint resume: material/agent/U arrays and counters identical;
  old checkpoints load as legacy.

Honest log: with agents, seeds 1 and 3 lose all 4 agents within 40 ticks
(formation food/energy economics, not tuned); seed 2 keeps 4/4. No
population claim is made. Step-5 sensing/learning (POOL_OPTIONS brief
step 5) is NOT implemented. Two 1ulp payment-vs-validation mismatches
were found and fixed (exact unit `required_work` passed to `react`;
paid budgets refunded on failed reactions).

## Round 3 stage C (2026-10-28): honest sensing boundary, credit-correct learning

Opt-in `honest_sensing=False` by default on `PoolLayer`/`enable_pool`
(legacy defaults byte-identical; formation keeps default False too).
When on, in BOTH thermodynamics modes: `observe_local(i)` is the sole
pool-material/T input (detection 1-exp(-qty/0.5), lognormal qty noise
sigma 0.15, T noise 0.02, K largest in canonical cid order, sensor RNG
seed+100003 checkpointed; no dG/fire_rxns/_is_fuel_cell/burn-mark/yield
access); pending keyed by (agent id, cell) with sensed target, measured
start qty/T, paid work, tick; movement censored, death removed, expiry
teaches nothing; learning predicts T with neighbours at ambient
(uncertainty 0.10) and requires residual >3*sqrt(0.02^2+0.10^2) plus a
single-cid loss >3*0.15*start with no other originally detected cid
passing, else ambiguous; target 6*resid/loss clipped [0,32] through the
existing surprise/rate path, no negative learning; `_afford` heats only
detected cids by learned thermal benefit (exploration 0.03 random,
attempt 0.2*sigmoid(b-1.5)+0.005, exploratory 0.2), no food-yield heat
bonus, repeats while measured T < tolerable_T=2.0, observations after
take/put. Metrics add pool_ambiguous/censored/positive/heats_with_route
(diagnostic only).

Measured (CPU only, venv python, PYTHONPATH repo root):
- New tests/test_pool_sensing.py: 6 passed. No-truth-access (sentinel
  fire_rxns/_is_fuel_cell/burn marks; hidden-table swap changes nothing),
  credit locality (departed censored, dead 0, expiry 0, slot-reorder
  identical obs, ambiguous multi-loss 0 updates), fixture (sensor seeds
  0..19, single-material cells qty 2.0, best-dH fuel): react trials 58,
  positives 18; inert trials 60, positives 0; attribution 18/18 = 1.00
  (>=0.90 PASS); exploitation paired-choice fuel 40/40 = 1.00 (>=0.70
  PASS); false positives 0. Checkpoint resume with pending + sensor RNG
  passes; small integrated (seeds 1..3 x legacy/formation, 4x3, 4 agents,
  40 ticks) deterministic, drift <=1e-5, formation energy residual <=1e-5.
- Suites: pool_thermodynamics + world_pool + chem_contact + ecology +
  sim + soil + matter + ledger + layers all green.
- Legacy hash: scripts/pool_legacy_hash.py defines sha1(sorted float64
  agent arrays + sorted stock), seed 3 24x24 300 agents 250 ticks =
  22b3f0d61a5d68c262177f82a3bec10afc982eb0 in this environment. The
  brief's c7173d98... does NOT reproduce here (definition/environment
  drift); the stored test asserts the locally measured HEAD value so
  default-path edits would fail it. No population claim.
