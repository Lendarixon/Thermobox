# B1: conserved elemental bodies and private marginal values

Design only; base CPU Sim; opt in; English implementation handoff. No implementation or trade-emergence result is claimed.

## 1. Decision and inspected constraints

One mass ledger, one signed chemical-energy ledger, one private valuation routine for every acquisition path.
An organism is an open, maintained stock of CHNOPS atoms. Goods are valuable because processing them supplies work or replaces its missing matter.
Trade changes ownership, never chemistry or utility coefficients. Unequal needs and acquisition opportunities can create mutual surplus; positive trade is not guaranteed.

Inspected: `contracts.py` (`WorldConfig`, `AGENT_FIELDS`, `alloc_agents`), `chem.py` (`formation_energy`, `react`, `contact_routes`),
`ecology.py` (`harvest`, `emit`, `_biology_formation`), `genetics.py` (`reproduce`), `decide_energy.py` (`choose`, `belief_unit_yield`, `plan_trade`),
`sim.py` initialization, observation, consumption, ledgers, market clearing, deaths and births, and `docs/CONVENTIONS.md`.
Element IDs are seed-permuted: resolve symbols through `chem.element_symbols`, never assume CHNOPS occupy particular indices.
The present decider excludes elemental consumption and only considers biomass places for harvesting; both exclusions must change.
`_consume_formation` can assume co-reactants without a finite no-pool source. Do not copy that behavior.

**Energy prerequisite:** enable B1 only with `Sim(cfg, thermodynamics="formation")`.
Legacy `exergy_value(c)=max(0,-H(c))` followed by emission of all atoms would release energy while breaking stable bonds.
Real-element bond tables supply an enthalpy approximation, not aqueous Gibbs energies or complete biochemistry.
Throughout B1, “reaction exergy” means the existing formation engine's available-work approximation; do not advertise measured Gibbs exergy.
All reactions still use the same `Chem.react` law. Its existing heat fraction, barriers, ecology kinetics and toxicity remain inherited limitations, not new body/trade parameters.

## 2. Units, phenotype and world data

`body[e]` counts element amounts in the same units as `eco.stock[:,e]`; inventory quantities count compound amounts.
For structural atom-count matrix `A[c,e]`, mass is `sum_e body[e]*elem_mass[e]` and one unit of c carries `A[c,:]` atoms.
One energy unit is RT = 2.4790 kJ/mol at 298.15 K, as in `real_elements.json`. Fractional amounts represent coarse parcels, not fractional physical atoms.
No conversion from mass percentages directly into atom percentages is allowed: divide by atomic mass first.

World-data profile `chnops_v1` (future data in `thermobox/data/body_chnops_v1.json`, not created by this task):

| Data | Value and provenance |
|---|---|
| CHON reference endpoints, ordered C,H,O,N | (1,1.77,0.49,0.24) and (1,1.75,0.43,0.22), empirical microbial formulas in [Roels' composition table reproduced by CNAM](https://cnam.scenari-community.org/Guiga/Bioproc%C3%A9d%C3%A9s/Module_Bioproc%C3%A9d%C3%A9s_Unit/co/Elements_de_methodologie/co/Formule_chimique_biomasse.html). |
| P/C and S/C, both endpoints | `(3/30.974)/(50/12.011)` and `(1/32.06)/(50/12.011)`, from that page's reference dry-mass composition C=50%, P=3%, S=1%. |
| Replacement work | `k_syn=0.03471*30.5/2.4790` energy/mass; ATP amount per dry gram from [Stouthamer 1973](https://garcialab.berkeley.edu/courses/papers/Stouthamer1973.pdf); [TU Delft's biochemical reference](https://interactivetextbooks.tudelft.nl/biochemistry/content/Chapter_5_Bioenergetics.html) gives 30.5 kJ/mol for standard ATP hydrolysis, not cellular ATP yield. |
| Gross turnover reference | `k_turn=0.025 / hour`, glucose-grown E. coli protein breakdown at 36 C in [Pine 1970](https://pmc.ncbi.nlm.nih.gov/articles/PMC248058/). |
| Reference maintenance | `k_maint=0.0076*30.5/2.4790` energy/(mass*hour), the 7.6 mmol ATP/(gDW*h) maintenance reference discussed in [the 2019 yield-cost study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6494807/). |

These references define a deliberately restricted physiological envelope, not universal minima/maxima or a measured six-element formula for either strain.
P/S are fixed reference requirements; interpolate whole CHON profiles, not independently clipped percentages. Nonrequired F, Si and Cl have target zero.
The extra genome locus `body_gene` encodes `z=byte/255`; birth-unit composition `b=(1-z)*profile0+z*profile1`, with C normalized to one parcel.
This normalization sets organism size relative to the world's atom parcel; it is world scale, not a knob selected to obtain trades.
The adult accumulation target is `T=2*b`: enough matter for two birth units under binary fission. Deficit is `d=max(T-body,0)`.

**Constitutive approximation, stated explicitly:** body is an elemental accounting compartment with chemical reference H=0, as are the engine's free elements.
It is not a claim that living tissue consists of free radicals. Internal bond networks and salvage are unresolved in B1.
Retaining matter costs `k_syn * retained_mass`, dissipated as assembly work; it creates no fictitious chemical-energy credit.
B1 models an open-turnover organism: gross replacement exits to the cell without intracellular salvage. Applying the protein turnover reference to all body elements is a modeling closure, not a measured whole-cell leakage rate.
The temperatures and organisms behind these references differ; keep their provenance and test sensitivity. Replacing this closure later requires measured net elemental loss and tissue states, never tuning a trade reward.

## 3. State, genesis, upkeep, growth and fission

Only new `WorldConfig` field: `body_model: str = "off"`; accepted values `"off"`, `"chnops_v1"`.
`chnops_v1` requires `chem_elements="real"`, `n_elements=9`, `decider="energy"`, and explicit formation thermodynamics.
For this approximately two-hour implementation, reject enabled layers (`physics`, `pool`, `soil`, `planet`, `tribes`, `geography`, `modifiers`,
`matter_effects`, `info_channels`, `sexes`, `discovery_metrics`); layer adapters and molecular tissues are later tasks. Do not silently switch flags.
No body coefficients, price multipliers, trade bonuses, starvation percentages or reproduction probabilities are added to config.

Conditional body fields (dtype, trailing shape):

| Field | Contract |
|---|---|
| `body` | float64, `(MAX_ELEMENTS,)`; owned elemental amount; inactive tail zero. |
| `body_gene` | uint8, `()`; additional inherited genomic locus. |
| `body_birth` | float64, `(MAX_ELEMENTS,)`; cached b, always recomputable from body_gene and profile. |

Extend `alloc_agents(n, *, body_model="off")`; keep `AGENT_FIELDS` untouched and add a conditional `BODY_FIELDS` registry.
Off mode allocates no extra arrays, loads no body data, takes no extra RNG draws and changes no legacy serialization/hash inputs.
Exclude default-off body metadata from legacy hash/checkpoint projections explicitly; adding a dataclass field alone does not guarantee identical serialized bytes.
Old checkpoints mean off; body checkpoints store profile identity/version. Never hot-enable bodies on an old world by inventing matter.
Keep `sat` allocated for compatibility, but neither read, increment, inherit nor decay it in B1.

Genesis: derive b, withdraw exactly b from that spawn cell's free stock, set body=b, and only then record initial ledgers.
Validate all initial reservations together, in stable row order; insufficient stock rejects initialization with cell/element shortage, never borrows from cap or mints atoms.
Use a separate seed-derived body-genome RNG only inside the on branch; initial free-energy endowments remain explicit initial conditions.

Let M be the already charged per-agent metabolic demand before clamping to available free energy, in energy/tick.
Define `dt_phys=M/(k_maint*mass(b))` hours/tick, and mandatory loss `ell=b*k_turn*dt_phys`.
This maps the simulation's existing metabolic scale to the reference maintenance clock; it introduces no independent wear multiplier.
Subtract `min(body,ell)` and emit precisely that vector as single-element cids; its H=0, so turnover itself neither produces nor destroys chemical energy.
Use demanded M, not energy actually paid: zero energy must not stop turnover and confer immortality.
This is a first-order finite-step approximation; if `k_turn*dt_phys>=1`, reject that time scale at initialization rather than clamp the rate for survival.

Functional fraction `phi=min(1,min_required(body/b))`; equivalently `min(1,2*min_required(body/T))`.
Use `phi` to bound harvest throughput, locomotion capability and effective health `min(toxin_health,phi)`; keep stored toxin health separate so replenishment restores body function.
Do not scale mandatory maintenance down with phi. Nutrient growth occurs through retained intake, capped at T, not passive creation of biomass.
Death occurs when a required stock reaches zero after loss, or when existing energy/toxin/age rules kill the organism.
No 20% or 50% fatal threshold: zero means an indispensable component is exhausted. Record `deficiency:<symbol>`, stable lowest-index tie break, before generic starvation attribution.
When several nondeficiency causes coincide, preserve current ordering. Log phi and limiting element independently of death cause.

B1 replaces the energy>55, minimum-age and random-fecundity birth gates with material feasibility.
Preview inherited/mutated child body_gene and its b_child; require `body_parent >= 2*b_parent` componentwise and room for a child.
Use existing bit crossover/mutation probabilities for the new locus; inheritance is not a new source of matter.
Divide the actual body vector equally between parent and child, and split existing free energy equally because their resulting masses are equal.
The newborn inherits parental material composition and subsequently replaces/grows toward its own genomic target; do not demand that mutation instantly transmute its atoms.
Otherwise a cap of 2*b_parent would permanently prevent any mutant child needing more of one element, an artificial one-way evolutionary constraint.
Require each resulting free-energy share to cover that organism's next mandatory M; this is a one-step feasibility check, not a reserve multiple.
Assembly was paid during growth, so do not also charge legacy `BIRTH_COST` or create `CHILD_ENDOWMENT` in B1. Fission is ideal redistribution, with no chemical change.
Refused births preserve state and RNG: preview using a cloned generator and commit its state only with a successful birth.
Retain original genome/memory inheritance behavior through a small B1 adapter; do not call legacy reproduce and undo its energy/reset side effects afterward.

Death, including violence/player death, emits every remaining body atom exactly once, clears all body fields, drops cargo normally and dissipates remaining free energy.
Add living bodies to `_mass_total`; H_body=0 adds nothing to `_formation_H_total`. Audit each element, not just weighted mass.
Include ecology biomass, waste, overflow, inventories, bodies and recorded elemental boundary fluxes in that audit; `influx_total` alone is insufficient to identify missing P versus excess C.

## 4. Intake and chemical accounting

One ordinary A_CONSUME action, with two physically available processing routes, both usable for any suitable cid:

1. **Nutrient route:** dismantle q molecules into their atoms using the existing balanced decomposition reaction, then retain `r=min(d,q*A[c])`.
2. **Energy route:** execute a balanced contact reaction learned by the organism; retain only any free-element products, and emit molecular products intact.

No “food-only” test: an elemental cid has a zero-change chemical route and can be assimilated at its assembly cost.
The route distinction reflects different products; it is not a nutrient bonus or permission attached to CHNOPS food classes.
A compound's atoms cannot both remain in emitted molecular products and enter body. For nutrient-rich molecular products, later recovery/dismantling is another real operation.
Co-reactants come from actual carried inventory in B1, including oxidant; all are debited atomically. No infinite atmosphere, stock truth query by decider, or free oxygen.
Use `contact_routes` in resolution/observation to discover physically permitted routes; unknown recipes are not inserted directly into the chooser's beliefs.

For each extent x: obtain `dH=H_products-H_reactants`, `W=required_work(dH,barrier)*x`, and scaled `Chem.react` result `(released,heat)`.
Additional assembly work is `W_syn=k_syn*dot(r,elem_mass)`. Require pre-action free energy >= W+W_syn; conservatively do not borrow against a future reaction return.
Then `delta_energy=released-W-W_syn`, exported heat `heat+W_syn`.
Invariant: `delta_energy + delta_H + heat_export = 0`; atomically debit all reactants, increase body by r, emit all other products.
Do not multiply by the legacy assimilation ceiling again. Beliefs must learn signed NET energy change, including activation and assembly, rather than gross yield.
If a meal cannot be fully afforded/supplied, reduce extent to the largest feasible amount (piecewise at deficit breakpoints); if zero, change nothing.
Surplus nutrient-route atoms become real singleton elements; energy-route surplus products remain real compounds. `eco.emit`/formation overflow must preserve them without cap clipping.
Inventory removal, body changes, output storage and work payment form one transaction; failures leave state, learning and audit counters unchanged.

Minimal ecology change: preserve existing homodimer species and Lotka-Volterra proposals, but every on-mode biomass creation/destruction must retain signed-H/solar accounting.
Verify a fully supplied homodimer/contact reaction cycle actually yields positive net work after activation; reject unsupported initial chemistry, never install a “nutritious” yield constant.
Nutrient production need not supply all CHNOPS through the food dimer: elemental harvesting and photon-funded weathering provide complementary inputs.

## 5. Private prices and a single finite-quantity valuation

Allowed information: own body/energy/genome/cargo; own remembered/sensed resource quantities, atom censuses, recipe outcomes, travel/work and timestamps.
Only observation/resolution reads chemistry energies or ecology arrays. Existing permitted structural features are not permission to read reaction yields.
Extend the local sensor to report free-element quantities and identifiable cargo atom counts; observations are the boundary for these facts.
Reuse K_PLACE with on-mode subject `cell*(E+2)+resource`, where resource 0/1 is biomass and 2+e is free element e.
Decode consistently in observation, movement, UI and knowledge transfer; this preserves multiple resource memories for one cell instead of overwriting them.
Use the existing attention/confidence/decay model; observe the current cell and sampled visible cell only, with no remote stock/cap lookup.

Add conditional belief fields: `body_m_cid: int32[MEM_SLOTS]` (empty -1), `body_m_atoms: float32[MEM_SLOTS,MAX_ELEMENTS]`,
`body_m_net: float32[MEM_SLOTS]`, `body_m_work: float32[MEM_SLOTS]`, `body_m_conf: float32[MEM_SLOTS]`, `body_m_stamp: int32[MEM_SLOTS]`.
Each record is a nutrient-route observation per input molecule: uncensored atom census, net chemical return excluding assembly, upfront chemical work, confidence/time.
Census is observed before deficit capping, so a full body does not teach that a compound contains no atoms.
Pure-element transfer/assembly is the organism's known intake primitive; its sensed atom identity plus own physiology supplies a route without an invented positive energy prior.
Reuse K_RECIPE for energy-route stoichiometry/outcomes; no extra truth table in the planner. Copy/decay/inherit these aligned records through B1 adapters, with existing memory limits/rates.
Use first empty slot, otherwise oldest stamp then slot index; this is storage order, not an economic preference. Unknown compound routes stay unknown.

For each remembered feasible self-procurement route k, form expected retained supply `s_hat[k,e]` and energy expense C_hat[k].
C_hat includes remembered travel work, required processing/assembly work, and basal work over travel, harvesting and consuming delays; subtract ONLY jointly available chemical returns, floor total at zero.
Do not claim a travel cost from true terrain; use witnessed step costs (the known basal action cost is allowed). Supply uses sensed quantities and existing decayed confidence.
Element replacement shadow price is `p[e]=min_{k:s_hat[k,e]>0} C_hat[k]/s_hat[k,e]`, in energy/atom.
Unknown/unreachable supply gives `(price=0, known=False)`, not infinity or an arbitrary scarcity floor; existing exploration/uncertainty must acquire information.
This separable replacement-cost estimate is bounded rationality, not the dual optimum of a full production network. It does not charge all co-produced elements separately as actual work.

The quantity-dependent body credit of a physical processing outcome is `B(r)=sum_e p[e]*min(d[e],r[e])`.
Its element shadow value is p below the residual deficit and zero above it; after other carried inputs fill need it falls naturally.
For a route at extent x, value is its believed signed net energy plus B of its retained atoms. Assembly cost is charged once, as work.
Use a **portfolio potential** F_i(I): total discounted value of a feasible private processing plan for the entire inventory I, including residual body need.
Build it with the bounded greedy planner specified below, always including the empty plan of value zero. This is an approximate belief planner, not physical energy minted into the agent.
At each step choose the highest positive incremental route value, process to the next input-exhaustion/deficit breakpoint, debit co-reactants and reduce residual need.
Emit products outside the planning inventory, as resolution does; do not recursively reprocess them for free. Break ties by remembered recipe key/cid.
Discount future outcomes by the existing gamma at their actual action delay; each consume occupies one decision interval. No extra discount applies merely because goods were traded.

Holding q of c has withdrawal value `F(I)-F(I-q*c)`; receiving it has value `F(I+q*c)-F(I)`.
Consuming compares the believed immediate net-energy/body outcome plus continuation F after inputs are removed, against the same no-action continuation.
Harvest/move/recovery compare continuation with obtained goods against continuation without them, subtracting their witnessed/charged action work.
For barter g,q -> h,r: `S_i=F_i(I_i-q*g+r*h)-F_i(I_i)-charged_exchange_work`.
This replaces `q*belief_unit_yield` everywhere relevant, including the partner's acceptance. Rebuild each party's own snapshot and recheck BOTH S>0 immediately before committing.
Freeze prices, beliefs and route catalog within each comparison; recompute after any earlier committed action/trade. Never inspect a partner's deficit or prices to choose an offer.
Keep `_sense_trade_partners` as the sole partner-cargo sensor; retain the existing quantity-search grid and atomic rollback. Remove its symmetric proxy ranking in B1; rank by own surplus alone.

Illustrative unit test, not world data: zero-energy atoms P/S, A needs one P and B needs one S, private replacement prices 4 and 3.
Each holds two units of the other's unneeded element. Exchanging one gives respective surpluses 4 and 3; a second unit has zero nutrient value.
In P-poor and S-poor regions, remembered procurement costs and resulting deficits can produce this ordering without different energy beliefs.
Identical needs/opportunities need not yield any positive surplus. Knowledge, routes, encounters and suitable goods remain necessary conditions.

## 6. Pure implementation contracts and unit tasks

Future module `thermobox/body.py`; numpy/stdlib only; each function <=60 executable lines, no Sim/Chem/agent mutation, RNG, globals or I/O.
`Vec=np.ndarray` means float64[E], `Mat` a stated 2-D array. Validate dimensions/finiteness/nonnegative physical inputs; reject NaN/Inf and shape mismatch with ValueError.
Prices/work may be zero; signed net energies may be negative. Return fresh arrays; negative quantities raise rather than silently clip. Numerical tolerances cover rounding only.
For every function below, implement its quoted docstring and the four listed tests, with all units/fixtures deterministic.

### A. `birth_composition(gene: int, profiles: Mat) -> Vec`
"""Interpolate two atom-per-birth reference rows using one byte; preserve zero nonrequired elements."""
Edges: byte outside 0..255 or no positive required stock raises. Tests: byte0=row0; byte255=row1; byte128 exact interpolation; bad byte/shape rejected.

### B. `body_status(body: Vec, birth: Vec) -> tuple[Vec, float, int]`
"""Return adult deficit max(2*birth-body,0), functional fraction min(1,min(body/birth)), and limiting required index."""
Ignore birth==0 entries; ties lowest index; reject all-zero birth. Tests: body=b gives phi1/deficit b; body=.5b gives phi.5; excess/nonrequired amounts; absent required stock gives phi0.

### C. `turnover(body: Vec, birth: Vec, mass: Vec, demand: float, k_turn: float, k_maint: float) -> tuple[Vec, Vec]`
"""Return remaining and emitted atoms from demand-derived physiological time, without mutation or energy credit."""
Reject nonpositive reference mass/maintenance or step fraction>=1. Tests: demand0 unchanged; hand-computed loss; exhaustion emits only available stock; invalid time scale rejected.

### D. `split_body(body: Vec, parent_birth: Vec, child_birth: Vec, energy: float, next_work: tuple[float,float], mass: Vec) -> tuple | None`
"""Return equal parent/child body and energy halves iff parent has two own birth units and next-step work budgets fit; otherwise None."""
Check child_birth requires no element absent from the inherited half; no rounding donation or hidden endowment. Tests: 2b -> b,b and halves; missing P rejects; changed child target preserves parental atoms; inadequate energy leaves inputs unchanged.

### E. `retain_atoms(body: Vec, target: Vec, available: Vec, mass: Vec, k_syn: float) -> tuple[Vec, Vec, float]`
"""Return retained atoms, surplus singleton atoms and assembly work for an available free-atom product vector."""
Does not mutate body or dismantle compounds. Tests: full need retained; surplus emitted; nonrequired element entirely emitted; sum(retained+surplus)==available and exact work.

### F. `reaction_account(work: float, released: float, heat: float, delta_h: float, assembly: float) -> tuple[float,float]`
"""Return signed agent-energy change and heat export, rejecting a chemically inconsistent supplied reaction result."""
Check work+(-delta_h)==released+heat to float64 summation tolerance. Tests: downhill reaction; paid uphill atomization; assembly adds heat exactly; inconsistent/negative heat rejected.

### G. `extent_limit(stock: Vec, consumes: Vec, requested: float, energy: float, work_unit: float) -> float`
"""Return affordable reaction extent from carried amounts, positive stoichiometric inputs and upfront work per extent."""
Zero consumes entries ignored; no positive input rejected; assembly is included piecewise by caller. Tests: reagent limits; work limits; free elemental route; missing input ->0.

### H. `replacement_prices(expense: Vec, supply: Mat) -> tuple[Vec, np.ndarray]`
"""Return minimum remembered energy/expected atom and a known mask; zero-supply columns have price zero and known False."""
Supply is [routes,E], already confidence-adjusted; expense [routes]. Tests: cheap route selected; zero-cost known supply; missing element unknown; empty route set returns zero/False.

### I. `outcome_value(net_energy: float, delivered: Vec, deficit: Vec, prices: Vec, gamma: float, delay: int) -> float`
"""Value one believed joint work-and-atom outcome at its actual delay, capping atoms at residual need."""
Formula `gamma**delay*(net_energy+dot(prices,min(delivered,deficit)))`; require 0<gamma<=1 and delay>=0. Tests: negative extraction outweighed by need; surplus capped; delay discount; no need -> energy only.

### J. `processing_value(stock: Vec, consumes: Mat, delivered: Mat, net: Vec, upfront: Vec, deficit: Vec, prices: Vec, energy: float, assembly_mass: Vec, k_syn: float, gamma: float) -> float`
"""Return a deterministic feasible greedy portfolio value; rows are private intake routes, columns carried compounds/elements as applicable."""
Shapes: stock[G], consumes[K,G], delivered[K,E], net/upfront[K], deficit/prices/assembly_mass[E]. Rows already sorted by stable recipe key.
Use G/H/I helpers: candidate extent ends at an input exhaustion, next positive deficit breakpoint or available-energy bound, whichever first.
For each candidate retain capped delivered atoms, charge their assembly, require upfront affordability, score at next action delay; commit highest positive score and update copied stock/need/free energy.
`net` excludes assembly; free energy changes by x*net-assembly. No products reenter stock; mark each chosen route spent for this approximate plan, at most K commits.
This explicit one-use search bound also handles upfront-energy-limited extents; it is a planning budget, not a physical limit on later repeated meals.
Tests: empty catalog ->0; P surplus stops earning credit; shared oxidant cannot fund two recipes; best route tie stable and inputs unchanged.

### K. `exchange_surplus(before: float, after: float, charged_work: float=0.0) -> float`
"""Return after-before-charged_work for the same agent's frozen portfolio evaluator, independent of acquisition method."""
No positive clipping: rejection uses the signed result. Tests: P/S example yields4/3; identical portfolios zero; paid work can reverse a gain; opposite portfolio transitions sum to minus their costs.

Integration wrappers, not additional pure tasks: construct private route snapshots; transact intake; record observations; initialize/reset fields; preview/commit inheritance; write audit events.
Suggested order: A-F and conservation fixtures (30 min); sensing/G-I and signed observations (30 min); J/K plus choose/clearing (40 min); birth/death/compatibility checks (20 min).
This is a bounded implementation estimate for the base CPU branch; generator, performance tuning and empirical biological calibration are separate work.

## 7. Exact integration checklist

| Existing function/location | Required on-mode change |
|---|---|
| `contracts.alloc_agents`, `WorldConfig`; `Sim.__init__` | Validate scope; conditional fields/profile; conservative genesis; conditional checkpoint schema; initial element ledger. |
| `Sim._observe`, `_observe_batch`; `knowledge._observe_places` adapter | On-mode mineral/biomass observations with resource-coded subjects; atom census/recipe outcome observations only at sensing boundary. |
| `Sim._consume`, `_consume_formation` | Dispatch B1 intake first; pure helpers E-G, explicit route, all carried co-reactants, work/body/product transaction; signed feedback. |
| `Sim._learn_prop`, `_learn_props` adapter | Do not overwrite signed intake feedback with truth-derived positive gross yield; existing generic property learning remains separate. |
| `decide_energy.choose`, `belief_unit_yield`, `plan_trade` | Shared private portfolio evaluator; allow elemental meals/harvest; value mineral destinations and holding opportunity cost; no partner-body reader. |
| `opportunities.recipe_options` adapter | Score known recipe input/output changes with same continuation; never add standalone atom credits on top of an already valued portfolio. |
| `Sim._clear_market_energy` | Recompute both current private surpluses, require both strictly positive; retain inventory transaction/conservation checks and log both values. |
| `Sim.step` harvest/metabolic/birth blocks | Remove B1 mineral cargo 0.35 cap; ordinary inventory capacity remains; phi bounds throughput; C turnover; no sat decay; D material fission adapter. |
| `Sim._spoil_and_deaths_formation`, `_die` | Deficiency check/cause before generic starvation; emit and clear body once; include overflow and all death paths. |
| `Sim._mass_total`, `_formation_H_total`, `ledger`, `_snapshot`, `save/load`, `add_player` | Body mass/element audit, H=0 reference, metrics/schema and conservative player genesis; legacy off paths unchanged. |
| `genetics.reproduce` B1 adapter | Preserve old routine for off; on previews genome, conditional memory fields and material split; resets recycled slots completely. |

## 8. Generator requirements, ablations and acceptance

Geology task must supply per-cell `cap/stock` by element symbol, spatially correlated mineral provinces and recorded weathering/influx fluxes.
Need relative scarcity gradients: changing only total richness with identical element ratios can leave all comparative costs aligned.
Require accessible P-rich/S-poor and S-rich/P-poor areas, shared energy opportunities and traversable meeting routes; do not assign agents a trade role or region-specific utility.
Provide enough initial local CHNOPS for reserved bodies and enough global accessible flux to replace turnover plus population growth; report that budget before running.
Resource cids, chemical states and finite co-reactants must permit positive net work with the shared chemistry; compare supply to total demanded metabolism after barriers.
Keep recycling and emitted atoms in the ledger; sustained geology must have an explicit boundary source/depletion reserve. Sunlight cannot create atoms.

Paired ablation 1: heterogeneous CHNOPS baseline versus spatially uniform per-element resources, with identical global stocks/influx, sunlight, seed/genomes and initialization reservations.
Expected: lower cross-region replacement-price dispersion and fewer complementary trades in uniform worlds; genetic/stochastic needs may leave some trade, so zero is not required.
Paired ablation 2: same geography with one required body element only, preserving birth-unit mass and replacement-work scale; experimental fixture, not another production flag.
Expected: disappearance of exchanges explained by complementary P-versus-S body deficits; energy-information speculation may remain. Log that mechanism separately from total trades.
Use multiple paired seeds and identical observation/run lengths; also report surviving agent-ticks and same-cell partner opportunities to detect collapse/encounter confounds.

Acceptance checks: off-mode existing hash fixtures identical; every new pure function's cases above; per-element genesis/intake/turnover/fission/death conservation;
signed energy balance including assembly and endothermic intake; no co-reactant creation; full-body intake cannot earn repeated nutrient credit; recycled slots empty.
No-truth test: feed fixed observation snapshots and poison ecology stock/cap, chemistry energy/property/route methods and other agents' body arrays during valuation; choices/surpluses must remain unchanged.
Deterministic same-seed replay must include body fields, price snapshots and event sequence; failed transactions/births must leave RNG/state untouched.

Record `1000*committed_trades/observed_ticks`, plus trades per surviving agent-tick and per eligible encounter; include the tick/agent/encounter denominators.
At commit log both partners' frozen predicted surplus, q/r, cids, limiting elements, prices and rejected reasons; report min/median/p95 and positive fraction for each side.
Separate execution-time believed surplus from later realized intake/body gains. A positive trade count alone does not prove complementary-needs exchange.
Mechanism evidence: both predicted surpluses positive, conserved transfers, body-deficit-reducing goods for each side, and weaker complementary exchange in paired ablations.

Risks: collapse from inaccessible nutrients, six-action acquisition delays or energy-negative extraction; diagnose supply/work budgets and survival before interpreting zero trade.
The open-turnover/tissue approximation may dominate survival: report replacement flux and sensitivity to reference physiology, never adjust it to hit a trade quota.
Speed: batch E-vector physiology; cache structural stoichiometry; evaluate one private snapshot per decider and reuse before-value across proposals; recompute changed portfolios only.
J costs O(K*K*(G+E)) per evaluation; barter candidate enumeration can dominate. Measure median/p95 decision time and ticks/s against the lead's stated ~43 ticks/s baseline, under identical settings.
Do not promise that baseline for formation+B1. If J is too costly, reduce/reuse existing candidate search deterministically and report the resulting proposal coverage.
Determinism: stable route/element order, float64 body/accounting, recorded profile identity, no unordered-set tie breaks or unseeded RNG; tolerances are dtype-derived, not survival thresholds.
Settlements, language and infrastructure are later consequences to investigate through work, material durability, transport and observation costs; B1 adds no rewards for them.

## Ten-line summary
1. Add one default-off body_model flag and conditional conserved body/genome fields.
2. Use documented microbial composition references and symbol-resolved CHNOPS targets.
3. Withdraw initial bodies from world stocks and transfer offspring atoms from parents.
4. Pay actual reaction and assembly work; emit all surplus matter with its chemical identity.
5. Tie replacement loss to metabolic demand and record exhaustion as elemental deficiency.
6. Derive private element prices from remembered procurement work and expected supply.
7. Value finite inventory changes consistently for consumption, movement, harvest and barter.
8. Require both partners' own positive surplus and conserve every transferred element.
9. Supply geological scarcity gradients and compare uniform and single-element ablations.
10. Verify conservation, legacy hashes, truth isolation, determinism, survival and trade evidence.
