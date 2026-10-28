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
- Deviation from spec: `pool_ignitions` counts distinct cells ever ignited
  (not a separate ignition detector); `merged_mass` covers both neighbour
  moves and stock dissolution (both conserve mass; split not instrumented).
