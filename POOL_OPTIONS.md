# MatterPool: four design packages

Design only, 2026-10-28. No implementation or simulation run accompanies this document. The only project file added is this file. Estimates below include the work needed to satisfy conservation, rather than counting only the attractive part of each feature.

## Evidence and constraints

Read: `POOL_NOTES.md`, all of `thermobox/world_pool.py`, `Chem.intern`, `_energy`, `_reaction`, `candidate_reactions`, `react`, and `exergy_value` in `thermobox/chem.py`. Supporting reads: the energy, consumption, reaction, persistence, and spoilage paths in `sim.py`; ecology growth, waste reactions, weathering and storage in `ecology.py`; layer hooks; pool tests; and the relevant learning pattern in `world_soil.py`.

The Round 2 results are the baseline, not results for any proposal:

| Metric, seeds 1 / 2 / 3, K=8 | Round 2 |
|---|---|
| Distinct cells ever ignited / paid heats | 14/272, 0/187, 39/129 |
| Paid heats in cells without a cached fuel reaction | 195/272 = 71.7%, 187/187 = 100%, 82/129 = 63.6% |
| Witnessed learning / expired heats | 13/130, 0/101, 16/47 |
| Cached fuel compounds | 33, 0, 256 |
| Lumps/cell; fraction full | 3.17–3.50; 0–0.01 |
| Relative mass drift; survivors | at most 3.4e-7; 572–698 |

`pool_ignitions` counts cells that have *ever* burned, not independent ignition episodes. `pool_heats_no_fuel` measures the engine's cached reaction coverage, not an agent's knowledge and not an exhaustive thermodynamic classification. Neither metric alone measures sensing quality.

### Short checks performed here

Project `venv\Scripts\python.exe` failed with `No Python at ...`. I used `C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`, with `PYTHONPATH=C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages`, `-B`, and bytecode writing disabled. Checks were CPU-only, initialization plus arithmetic and individual `Chem.react` calls; **zero `Sim.step()` calls**, no seed sweep simulation. Imports may use existing runtime caches; no source or test file was edited.

1. **The seed-2 impossibility has a narrower cause than the notes claim.** With the default **10 elements**, seed 2's atmosphere is element 5's single-bond homodimer; element 5 has valence **1**. Both ports are occupied. Existing `candidate_reactions` can join at free ports, open a multiple bond, split a bond, or rewrite its order. It cannot exchange partners between two saturated single bonds. More join trials or larger fuel molecules cannot fix that missing move.
2. I enumerated the generic balanced exchange of a present dimer with that atmospheric dimer: cut the two bonds and reconnect their endpoints across molecules. With the *unchanged* formation-energy formula, default seed 2, 32x32, no agents, `enable_pool`: old search found **0** fuel cids; this exchange found **35** present fuel cids and applicable matter in **822/1024 = 80.3%** of cells. Their unchanged `_reaction` barriers ranged **0.418679–1.352085**, below 1.6. This is initial availability, not a prediction of sustained fires or agent success.
3. One witness, using element indices solely to identify the check (never to be special-cased):

   ```text
   (2--2) + (5--5) -> 2 (2--5)
   H(2--2) = -1.5295329850015804
   H(5--5) = +0.1504670149984196
   H(2--5) = -1.3451628851532331
   delta H = -1.3112598003033054
   barrier = 0.7278149500758264
   ```

   `Chem.react` accepts this balanced reaction at the ordinary paid barrier. In a 4x3 initialization, seed 2 already has 12 downhill dimer-exchange candidates across seeded and food cids. This is evidence for a missing reaction operator, **not** permission to insert this particular reaction or spawn its products.
4. **An energy inconsistency must be included in scope.** `react` uses signed formation energy H, whereas the world treats `X=max(0,-H)` as stored/edible exergy. For the witness above, legacy X **increases by 1.1607927853**, while `react` also releases **1.3112598003** after subtracting its barrier input. These are incompatible storage conventions. The pool is absent from `Sim._chemical_energy`, and atmospheric chemical energy is absent too. Passing the existing mass ledger does not prove energy conservation.
5. `heat_cost / heat_cap = 3/6 = 0.5`, so one cold-cell payment reaches **1.5**, not 1.6. One isolated cooling/diffusion update leaves approximately 1.4275; an immediate second payment reaches **1.9275**. This calculation ignores reactions and assumes cold neighbours. Arrhenius sampling still means reaching the floor does not guarantee ignition.
6. Whole-parcel capacity is unlikely to help one-spark ignition. Applying the existing physical element model's proxy `cp_e=8/sqrt(m_e)` to legacy element masses, just for comparison, gives seed-2 **pool-only** capacities p10/median/p90 = **1555.32 / 2718.04 / 4096.48**. Median `3/C` is **0.001104**. This proxy is a proposed cross-mode approximation, not a measured material constant; it already excludes stock, waste and biomass, which would add capacity.
7. Existing neighbour-*mean* temperature diffusion is not conservative at reflecting boundaries even with C=6. On a 3x3 grid with T=1 except one corner at 2, one diffusion update with rate 0.10 and cooling disabled changes `sum(6*T)` by **-0.2**. Use equal-and-opposite edge heat flows in any accepted package.

Minimal reproduction of the exchange check (run from the project root with the interpreter/environment above):

```python
from collections import Counter
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool
s = Sim(WorldConfig(seed=2, width=32, height=32, n_agents=0, max_agents=1))
p = enable_pool(s)
c = s.chem
z = c.graph(p.ox_cid)[0][0]
found = {}
for f in sorted(set(map(int, p.pool_cid.ravel()))):
    if f < c.n_elements or f == p.ox_cid:
        continue
    atoms, bonds = c.graph(f)
    if len(atoms) != 2:
        continue
    products = [c.intern((a, z), ((0, 1, 1),)) for a in atoms]
    r = c._reaction(dict(Counter((f, p.ox_cid))), products, ())
    if r.dG < -0.05:
        assert c.react(r.consumes, r, r.barrier).ok
        found[f] = r
cells = sum(any(int(f) in found and q > 0 for f, q in zip(fs, qs))
            for fs, qs in zip(p.pool_cid, p.pool_qty))
print(z, int(c.elem_valence[z]), len(p.fire_rxns), len(found), cells)
# Current checkout: 5 1 0 35 822. No simulation ticks.
```

### Shared conservation requirement and cost

All four packages below require this prerequisite for a claim of **world-wide** energy consistency. A pool-only patch can be reviewed experimentally but cannot pass the owner's full conservation rule while other stores retain the opposite sign convention.

Use existing, immutable `formation_energy` H as the sole chemical state function. Do not change `_energy`, element generation, ignition floor 1.6, the dG cutoff -0.05, or the barrier formula. In the non-physics chemistry currently under discussion, dG = delta H. In physics mode dG and delta H differ; heat must follow delta H. The first implementation specified below supports only non-physics mode and rejects competing temperature owners explicitly.

```text
H(side) = sum_c quantity_c * formation_energy(c)
E = sum_agents free_energy + H(all material stores) + sum_cells U
E(t) + Q_export(t) - Q_external_in(t) = E(0)
N_e(t) + N_e,atmosphere(t) - N_e,imported(t) = N_e(0)
```

The material sum includes biomass, inventory, waste, overflow, pool, and a **signed atmospheric chemical-energy balance**. Atomic stock has H=0 under this law. Atmospheric atom counts alone cannot reconstruct the energy of exchanged molecular species, so add `_atm_H` or an equivalent species ledger. Initial pool H and thermal U must be registered just as seeded mass is registered. Transferring a compound between stores changes neither its identity nor its chemical energy.

`exergy_value` becomes an *operational yield estimate* in the new mode: maximum downhill chemical drop per molecule among the bounded, actually representable decomposition/atmospheric-contact routes for that cid. It is not a stored-energy total. `P_ENERGY_YIELD` can report that physical quantity to experimental measurement; planners continue to use their noisy beliefs. Changing a property estimate must never change H. A negative H molecule can still be combustible if its products have still lower total H.

Every reaction obeys `energy_in - delta_H = released + heat` as `react` already enforces. Pay work before commit. Route both outputs somewhere: an agent, thermal U, or an explicitly counted exterior sink. For a thermal reaction borrowing its activation payment from U and returning both outputs to U, the net is **`-delta_H * extent`**, not only `0.3*(-delta_H)`. The current pool silently drops the released 70%. For the seed-2 witness this means 1.31126 retained heat per full extent instead of 0.39338, a factor of 3.33; it restores an existing output rather than changing bond energies. Cooling exports energy; it is not a second charge for the earlier paid spark. A scalar named `energy_heat` must not simultaneously mean cumulative dissipation and energy still retained as U.

Weathering, spoilage, ecology mortality recycling, and capacity eviction also change H when they turn compounds into atoms. If `delta_H>0`, they need a real local work budget; they cannot silently atomize stable negative-H matter and call its destruction released heat. If they cannot pay, keep the original compound. A sparse same-cid overflow store is preferable to unpaid chemistry; account its mass/H and let it re-enter normal storage later. It must not become a free conversion or an uncounted sink.

Common prerequisite estimate: **800–1200 production LOC + 350–500 test LOC**, including persistence, physical-yield caching, ecology/consumption adapters, overflow and thermal ledgers. This is a design estimate, not a measured diff. A quote of 100–200 total lines for an energy-consistent solution would omit substantial existing paths.

## Package 1 — General bond exchange, contact observations, fixed thermal cells

**Coverage:** A: fixes the demonstrated seed-2 reachability defect using existing matter; B: improves local recognition and learning; C: deliberately retains C=6 as the current coarse thermal-cell approximation. Composition-dependent capacity remains open.

**Mechanism and equations.** Add a species-independent partner-exchange graph move. For two supplied compounds, choose one bond in each, remove both, reconnect the four endpoints in either cross pairing using single bonds, split the resulting graph into connected components, validate valence/connectivity, intern the components and compute the ordinary `_reaction`. Enumerate both directions as structural possibilities, including uphill candidates; execution remains paid. Different bond orders are allowed to be cut; loss of their energy is included in delta H. No atmospheric element index, fuel list, food role, or dG sign appears in candidate generation.

```text
(a--b) + (c--d) -> (a--c) + (b--d), or (a--d) + (b--c)
delta_H = H(products) - H(reactants)
thermal burn: delta_U = -delta_H * extent
paid heating: delta_U = paid; delta_agent_energy = -paid
U_i = 6*T_i
```

An agent senses only exposed local matter fingerprints, noisy abundance, and noisy temperature. A cid is a stable sensory identity for an encountered substance, not an oracle for its reaction properties. Use existing feature predictions and K_PROP for unknown material; maintain a separate learned *thermal response* in K_CLASS. It must not be initialized from `fire_rxns`, dG, or `exergy_value` truth. Revisit/witness local heating outcomes, associate the response with the substance measured before heating, and retain ambiguity when several materials changed.

Correct current attribution: `after_step` presently credits a pending agent even after it leaves the cell, and chooses the first remaining cid *after* a burn, potentially teaching ash or unrelated rock. That is a direct B defect independent of the missing chemistry.

**Files/functions.** Common prerequisite; `chem.py`: a generic exchange enumerator, `candidate_reactions`, route cache. `world_pool.py`: `_find_fire_reactions`, `_probe_fire_cid`, `_refresh_fire_search`, `_burn_cell`, `heat`, observations, `_afford`, `_learn`, `pending`, `after_step`, metrics and checkpoint methods. Pool fire searches can use deterministic pair coverage instead of waiting for a cold unseen cid to become hot. No `world_soil.py` change is needed.

**Conservation.** Each exchange reuses exactly the original atoms, with graph energies assigned by `intern`; interned products are possibilities, not material. Only execution subtracts reactants/adds products. Use the shared signed H and atmospheric ledgers. For C=6, pairwise edge transfers conserve U; measured cooling goes to Q_export. This is a deliberately coarse fixed heat-bearing lattice, not a claim that all the mass in a cell has capacity 6. In this approximation mobile compounds carry chemical H only; U belongs to stationary thermal degrees of freedom, so moving a lump does not move U. Resolving compounds' sensible heat requires Package 2 or 3, including its transport costs.

**Expected measurable effect.** The quick check supports at least one seed-2 reaction and broad *initial* availability (35 cids, 80.3% of cells), rather than proving future ignition rates. Removing post-burn/remote misattribution should raise correct learning in controlled experiments. Learned local material preference should reduce futile heats in a mixed-cell fixture; full-run improvement is unmeasured.

**Does not fix / risks.** No guarantee that every random world has useful energy gradients, sustainable oxidiser replenishment, spontaneous discovery, agent spatial navigation, or a single-spark fire. It adds a generic elementary-move approximation, not a complete transition-state theory. Joining/cutting may expose many new graphs; bound searches and measure cache growth. Existing atmosphere remains an externally balanced reservoir. The global energy repair can change ecology/population substantially.

**Test plan.** Exhaustive small graph exchange/stoichiometry tests, seed-2 witness without special-casing its elements, inverse-cycle energy closure, closed thermal diffusion at boundaries, noisy-observation noninterference tests, correct-credit versus remote/ambiguous controls, checkpoint continuation. Detailed thresholds are in the implementation brief.

**Cost.** Beyond shared prerequisite: **300–450 production + 200–300 test LOC**. Total **1650–2450 changed/added LOC**, including the prerequisite. This is the smallest package that attacks the newly confirmed A cause directly.

## Package 2 — Solar-driven reverse reactions with a whole-matter thermal budget

**Coverage:** A: creates/replenishes disequilibrium where a reachable reverse cycle exists; B: noisy chemical emissions and learned associations; C: bulk composition-dependent capacity. It still needs general bond exchange to overcome seed 2's saturated oxidiser; sunlight alone cannot repair that operator gap.

**Mechanism and equations.** Start from generic downhill contact reactions discovered under the same graph grammar as Package 1. Their reverse directions are ordinary endergonic candidates, available to an illuminated cell only when their *actual product-side molecules* are present. Sunlight supplies work to reverse oxidation, releases oxidiser back to the atmosphere, and leaves higher-H material locally. Selection samples eligible contacts rather than testing compound names or optimizing for fire statistics. The same operator also permits nonbiological photochemistry.

```text
oxidized matter + W_solar -> reduced matter + ambient partner
W_paid >= max(delta_H, barrier, 0) * extent
sum_this_cell_solar_payments <= incoming_solar_this_tick
delta_U + W_stored + H_after - H_before + Q_export = Q_solar
C_cell = sum_local_stores sum_c q_c * sum_e n_e(c)*m_e*cp_e
```

Keep reverse barriers calculated from `_reaction`, rather than copying the forward kinetic barrier blindly. The initial environment can contain oxidized compounds if generated from the same abundance/formation laws and their initial energy is registered; do not inject a reverse substrate for free mid-run. No reverse substrate means no synthesis along that route.

For B, use a small equilibrium headspace of **real** evaporated molecules, with volatility derived from existing stability/size proxies. Remove emitted quantities from condensed matter and account their atmosphere/headspace atoms and H. A noisy local/radius-one mixture spectrum is sensed; association with witnessed heat is learned. Smell is evidence of material presence, not direct combustion potential. A nonmaterial optical fingerprint is a cheaper approximation but should not be labelled a conserved volatile flux.

For C, use `elements.cp` in physics chemistry; in legacy-element mode an explicitly chosen approximation is `cp_e=8/sqrt(m_e)` from the existing physical model. Keep U primary when C changes. Transport sensible heat with matter (`q*m*cp*T_source`), including inventory movement, weathering, waste diffusion and atmosphere exchanges; cell-local relabelling is not an excuse to lose heat. Empty-cell gas capacity must come from an explicitly modelled background or be treated as no local thermal target.

**Files/functions.** Common prerequisite and exchange operator; `ecology.py`: `_biology`, `_react_waste`, `step`, per-cell solar budget, headspace transfers; `chem.py`: reverse/contact generation and volatility/capacity helpers; `world_pool.py`: synthesis contact, observation, C/U arrays and transfer operations; `sim.py`: movement and inventory heat transport, consume/reaction routing and solar dispatch; persistence. Thermal edge routines in `physics/thermo.py` are a reusable reference, not a second active owner.

**Conservation.** Reverse and forward reactions close an atom-balanced cycle. Over a completed cycle the chemical H change is zero, so useful outputs cannot exceed paid sunlight/work minus losses. No matter arrives with sunlight. All headspace and sensible-energy transfers have matching source debits. The shared solar budget replaces, rather than supplements, ecology's current budget.

**Expected measurable effect.** A lit-vs-dark matched fixture should store a strictly positive, paid chemical H increment in the lit arm and recover at most that increment later. Matter can be replenished after initial combustibles are exhausted. Bulk capacity makes small heat pulses much weaker: the measured proxy gives a median pool-only increase of about 0.0011 T, not 0.5. Reliable ignition would require much more work or a separately modelled small heated region.

**Does not fix / risks.** No guarantee of an accessible oxidized substrate, efficient solar route, useful biomass or positive population outcome. Smell can favour volatile inert matter and miss nonvolatile combustibles. This package makes one-spark ignition *less* likely for big parcels. Full sensible-energy transport is expensive and easy to double-count. It is not justified to divide C by a fitted factor until fire appears.

**Test plan.** Lit/dark/reverse-cycle tests with identical atoms; shared-budget overspend rejection; no synthesis from unavailable product-side molecules; headspace source/sink closure; C scaling with quantity and element masses; unequal-C mixing/edge diffusion; moving-hot-cargo conservation; sensing confusion/false positives without reaction truth.

**Cost.** Beyond shared prerequisite: **900–1400 production + 350–550 test LOC**. Total **2400–3650 LOC**. More complete for replenishment and thermal mass, but substantially more design surface than the demonstrated seed-2 fix needs.

## Package 3 — Energy-storing biological structures and a finite heated specimen

**Coverage:** A: biomass storage follows paid synthesis and accessible oxidative returns; B: inventory experiments and learned material features; C: matter-derived capacity at the scale actually heated, with exchange to the surrounding bulk.

**Mechanism and equations.** Biology stores real graph compounds produced by ordinary reactions funded by solar work. Growth can retain higher-H structural variants when their experimentally realized oxidative return supports maintenance; it cannot declare an existing negative-H molecule a fuel by assigning a “biomass bonus”. Include generic partner exchange, joining and splitting for all matter, including agents. The graph H of a living molecule is exactly its H after death. Food, corpses and waste gain no new energy when their owner/status changes.

An economical first biological representation uses two actual compound species for living material and a separate real storage-compound inventory, with construction reactions and product allocation recorded explicitly. Different stoichiometry requires a real storage column or mixture; changing `eco.bio_cids` beneath existing quantities would transmute atoms. Solar synthesis may release atmospheric partner molecules; digestion consumes them by the same balanced contact law as environmental reactions.

For heating, the agent isolates an actual small quantity in a thermal specimen, using the existing take/inventory affordance. Heating is a general material experiment, available for every cid. It does not select true fuel. Keep both specimen and bulk nodes:

```text
C_sample = q_sample * sum_e n_e(cid)*m_e*cp_e
U_sample = C_sample*T_sample
delta_T_sample = paid / C_sample
Q_sample_to_bulk = g*(T_sample - T_bulk)*dt, pairwise limited
delta_U_sample = paid - Q_sample_to_bulk - delta_H_sample_reaction
delta_U_bulk = Q_sample_to_bulk - cooling_export
```

A spark reaches the unchanged 1.6 floor from T=1 iff `C_sample <= paid/0.6`; for paid=3 that is **C_sample <= 5**. This condition selects no fuel: it states how much any material can be heated. With the witness dimer (2,2), the comparison cp law gives capacity **32 per molecule**, hence q=0.1 gives C=3.2 and a nominal +0.9375 T before losses. This is a conditional model calculation, not a simulation result. Couple finite heat into the *bulk capacity*, not back into a bulk cell still assumed to have capacity 6.

Inventory calorimetry provides B: the learner knows which noisy material fingerprint it sampled, pays to heat it, measures temperature response/mass loss with noise, and generalizes through features and K_CLASS. A reduced compound can be poorly volatile and still be learned by touch; no global fuel map is provided.

**Files/functions.** Common prerequisite plus exchange; `ecology.py`: `_biology`, storage-mixture growth/harvest/mortality; `sim.py`: food selection, consumption, agent reactions, death/spoilage and sample ownership; `world_pool.py`: take/put, specimen creation/heating/reaction/transfer, observations; chemistry capacity/yield helpers; checkpoint representation and metrics. Existing two-column biomass arithmetic cannot simply be reused for arbitrary storage graphs.

**Conservation.** Storage synthesis consumes actual substrates plus solar work; reproduction/predation transfer material and energy. A specimen is subtracted from its source before it acquires its own thermal node. Returning/destroying it returns/exports its atoms, H and U exactly once. Same H for the same graph everywhere prevents a free living→dead→living energy cycle.

**Expected measurable effect.** Isolated learned specimens should give cleaner causal labels and conditional single-payment ignition at C_sample<=5. Biomass could become a replenished combustible reservoir. Neither its success frequency nor an ecological advantage has been measured. Small specimens may burn visibly but release too little heat to ignite or warm the full surrounding parcel.

**Does not fix / risks.** It cannot guarantee combustible life in every element table. Evolution/selection may prefer stable noncombustible structures; solar access and substrates remain limiting. Sample isolation adds a representation and scheduling problem and may create many small objects unless bounded per agent/cell. Giving life preferential energetic constants would violate the premise. Sustained bulk fire requires heat feedback to beat loss, not merely a successful tiny experiment.

**Test plan.** Same-graph invariance across living/dead stores; dark growth cannot raise total H without other work; exact storage stoichiometry; bounded specimen counts and no double ownership; hot sample return/drop/death closure; two-node equilibrium with unequal capacities; identical heat experiments on combustible/inert controls; no deterministic success requirement when Arrhenius draws miss.

**Cost.** Beyond shared prerequisite: **1100–1700 production + 450–650 test LOC**. Total **2700–4050 LOC**. Most plausible package if localized sparks and combustible living stores are the actual long-term goal; too large as a first correction to the proven operator defect.

## Package 4 — Existing reaction grammar, agent-driven growth and experimental beliefs

**Coverage:** A: allows paid compound growth where existing grammar has a route, but **leaves seed 2's saturated-atmosphere obstruction open**; B: local/inventory sensing and corrected experimental learning; C: fixed C=6 with learned repeated work, not a smaller threshold.

**Mechanism and equations.** Keep candidate generation unchanged. Agents may join/split/order-rewrite matter already collected, spending personal work and dropping their products as ordinary lumps. Generate compounds with `intern`; never mint their material there. Follow the shared H convention so higher-H products cost work. Learned K_PROP and measured thermal-response K_CLASS guide which *observed* local material gets another paid action. A repeated-heating option maintains a short intention for the same observed substance while energy and perceived danger permit; it uses expected response and elapsed cooling, without reading true reaction barriers or the fuel cache.

```text
agent synthesis: W_paid - delta_H = heat + released
T_next - 1 approximately (1-diffusion)*(1-cooling)*(T-1) + W_next/6
expected_utility = remembered_thermal_return * perceived_quantity
                   - expected_work - perceived_damage
```

The intention is a generic motor policy to continue a useful material intervention, not “heat to the engine's secret ignition floor”. Failed well-observed exposures can weakly lower expected benefit; unobserved expiry only removes the pending record. Ambiguous failure must not become proof that a cid is chemically inert.

**Files/functions.** Common prerequisite; `sim.py`: `_reaction` work/products; `world_pool.py`: `agent_take/put`, `_afford`, observations, pending credit and expiry, metrics and persistence; possibly existing generic action-duration state. No new chemistry operators or biological storage array.

**Conservation.** Growth uses exact graph reactions and work; inventory↔pool transport preserves identities/H. The shared energy repair is still mandatory even without a new graph move. Fixed-C heating and pairwise edge exchange close the thermal budget. A learned intention cannot execute a payment the agent cannot afford.

**Expected measurable effect.** Cleaner labels and repeated work should improve heating of known combustible matter in seeds 1/3 and controlled fixtures. A two-pulse trial can reach 1.6 without changing heat-per-energy. **No reason to expect any seed-2 atmospheric fire**: arbitrarily large compounds still cannot join its saturated single-bond oxidiser through the current operator set.

**Does not fix / risks.** A remains structurally unresolved in the important failing world; composition-based C remains open. Strong intentions can waste more energy on a wrong belief or overheat agents. Agent graph growth can enlarge the cid/search space without improving combustion. This is an honest partial package, not a proposed general solution to A.

**Test plan.** Paid uphill growth, rejected unfunded growth, drop/reaction roundtrip, witness-only attribution, no expiry learning, intention cancellation on movement/substance loss/danger, multi-payment energy closure, and a negative seed-2 test that forbids reporting unavailable oxidation as success.

**Cost.** Beyond shared prerequisite: **220–350 production + 150–250 test LOC**. Total **1520–2300 LOC**. Slightly cheaper than Package 1, with a materially weaker A outcome.

## Recommendation

Choose **Package 1**, including the shared energy prerequisite. Its first benefit follows from a demonstrated missing generic operation, rather than an assumed biomass property or a forced ignition target. **35 existing compound routes and 822/1024 initially supplied cells** are stronger evidence for this direction than adding more search trials to a grammar that cannot open seed 2's oxidiser. The seed-2 witness has delta H=-1.31126 and barrier=0.727815 with the present formula. Neither 1.6 nor -0.05 needs to move.

Round 2 has already solved the storage-capacity problem sufficiently for this stage: only 0–1% full cells and 0–106 evictions versus up to 1.3M before. Raising K again would not address A/B. The observed **63.6–100%** paid-heat misses and **0–25%** witnessed share among witnessed+expired records justify fixing sensing and causal attribution together. They do not justify giving agents the private fuel table.

Keep **C=6 temporarily**, explicitly described as a reduced thermal-cell approximation. A physically resolved heat capacity should ultimately come from matter and the extent actually heated. Whole-cell composition by itself would make a paid spark hundreds of times weaker (0.001104 rather than 0.5 T in the comparison), while a small specimen can legitimately heat much more. Package 3 is the appropriate later replacement when that spatial/thermal representation is in scope. Package 1 does **not** claim to solve composition-dependent C or guarantee single-spark ignition.

Do not ship a short exchange-only patch as “energy conserved”. The verified formation/exergy sign conflict and dropped reaction output would remain. If the budget cannot cover the common repair, the honest deliverable is a structural exchange experiment, not an owner-compliant completed physics feature.

### Precise implementation brief for the coding model

Implement the following sequence only. Do not add Package 2/3 synthesis, smell transport, specimens, new biological species, threshold tuning, seed-conditioned behavior, or a simulation-duration experiment to compensate for failed invariants. Production estimates allow ordinary factoring into the explicitly listed helper modules.

**1. Freeze compatibility and select the coherent mode before initialization.**

- Add keyword-only `thermodynamics="legacy"` to `Sim.__init__`, accepting `"legacy"` or `"formation"`. Pass the choice into Chem/Ecology. Keep WorldConfig and all current defaults unchanged. Save/load the mode; missing fields in old checkpoints mean legacy. Enable the new exchange/corrected energy paths only in formation mode. A formation-mode world uses one law throughout; legacy remains a comparison mode whose global physical consistency is not claimed.
- In formation mode, reject `cfg.physics=True` and enabled optional WorldConfig layer flags for the first implementation. Support the base CPU sim plus its one PoolLayer; reject a second temperature owner when enabling the pool. This is an explicit support limit, not silently maintaining two thermal fields.
- Old pool checkpoints remain legacy. Do not silently reinterpret their stored energy or pending beliefs. Never change material graphs/quantities merely to migrate a checkpoint.

**2. Add deterministic general graph exchange and operational yields.**

- New `thermobox/chem_contact.py`: pure graph helpers used by Chem. Public Chem helper `exchange_reactions(a, b)` enumerates every bond pair and both cross reconnections for dimers; for larger compounds take the first 32 bond pairs in canonical tuple order, both pairings. Use disjoint vertex indices even when a==b; consumes then has coefficient 2. Validate each connected component with `intern`. Reject no-ops; deduplicate by sorted stoichiometric maps. No cids or element identities are singled out. Preserve existing join/split/order rewrite behavior.
- Build candidates with `_reaction(consumes, products, ())`. Do not filter by energy while generating them. For `candidate_reactions` in formation mode, add exchanges for up to 4 unordered pairs sampled from the supplied *known compounds*, with replacement allowed for self-pairs; use caller-owned RNG. Keep deterministic direct enumeration available for contact discovery and tests.
- Cache graph results by canonical input cids and valence signature. Cap each new cache at 4096 entries with deterministic clear-on-limit behavior; include cache/version fields in checkpoint handling or rebuild pure caches on load. These helpers must not call `properties` or `exergy_value`, avoiding recursive property evaluation.
- Define `contact_routes(cid, ox)` as the union of direct exchanges above, the existing deterministic valid single-join contacts (first 32 canonical port pairs), and full atom decomposition of cid. Disallow routes needing any other material cid. Include only reactions whose *net* stoichiometry changes cid and, for atmospheric routes, consumes ox; decomposition may omit ox. Validate all reaction sides. Operational `exergy_value(cid)` in formation mode is `max(0, max(-delta_H / count_cid_consumed))` over these routes. It reports total chemical drop, not an additional energy store or guaranteed assimilated output.
- Select ox exactly as `_seed_planet` currently does, before formation-mode food selection; expose it to Chem for contextual yield. Compute food candidates from the same homodimer/order set as current Sim initialization, rank by this operational yield times existing nutrient capacity, and use deterministic cid tie breaks. Keep actual selected dimer composition and initial biomass atom counting consistent. If no positive route exists, raise a clear unsupported-initial-ecosystem error rather than force a fuel or retry the seed. Do not reassign bio_cids after material initialization.

**3. Establish one energy transaction path before modifying fire.**

- New `thermobox/energy.py`: signed-H totals and payment/output helpers. Keep `react`'s algebra and formation energies unchanged. Compute required nonnegative work per full extent as `max(delta_H, effective_barrier, 0)`; this is conservative for both signs and covers existing `react` requirements. Catalysis uses the existing half-barrier law only with physically present compatible material.
- Track U=6*T in PoolLayer as primary state. Derive T after changes; preserve `T_cell` access as a synchronized compatibility view, never two independently writable authoritative arrays in formation mode. Migrate tests in this mode to an explicit `set_temperature_for_test`/energy injection helper that records boundary work; legacy tests may retain direct T assignment.
- Define formation-mode `energy_heat` as cumulative heat/work exported from the simulated stores. Add separate counters for thermal energy retained, signed bath exchange, and total chemical H. `ledger().energy_stored` includes free agent energy, all signed material H and U. `energy_balance_err` subtracts exports and adds solar/boundary input exactly once. Register initial U and pool H when enabling the layer. Agent/player boundary energy additions retain existing explicit bookkeeping.
- Ordinary `_pay` may continue to export action/metabolic dissipation. A pool heating payment uses a helper that debits actual float32 agent energy and credits that exact amount to U; it does not also increment exported heat. Generic agent reactions debit work once, store product H, return `released` as free agent energy and direct `heat` into U if present, otherwise export it. Remove the legacy exergy-delta adapter in this mode. Do not burn a separate cargo cid by converting it into unpaid free atoms to fund work; use an actual downhill contact reaction or decline the action.
- Formation-mode `_consume` executes the best available downhill `contact_routes` route for the requested carried cid, with atmospheric exchange when required, paid activation, and actual products. Choose greatest total chemical drop per requested molecule, tie-break by canonical stoichiometry. Apply the existing assimilation efficiency to `result.released`; its unassimilated fraction plus `result.heat` goes to U/export. `exergy_value` alone never credits agent energy. Product overflow remains material. If no route or payment exists, consume nothing.
- At the **start of `Sim.step`, before any layer `before_step` hook**, create exactly one per-cell solar work budget of 4.0 (or the configured existing `eco.sunlight`) and register this tick's solar input. Existing pool weathering runs first through that budget, followed by ecology waste weathering, biomass net growth/turnover, then waste reactions. `Ecology.step` must neither reset that budget nor register solar a second time. Consume a payment before a transformation; cap its extent by available energy. After all layer `after_step` hooks, export the remaining sunlight once and clear the budget. Standalone formation-mode Ecology tests explicitly open/finalize the same budget helper. Never count the same sunlight as both synthesis work and exported heat.
- Keep existing biomass kinetic proposed fluxes. Treat net atom→biomass production and biomass→atoms recycling as ordinary balanced transformations with signed delta H and the existing `_reaction` barrier. Predation's transferred 60% retains identity/H; its recycled 40%, plant shrinkage and grazer mortality must pay for actual atomization. Scale each coupled proposed flux by its most restrictive stoichiometric/work limit before committing it. Existing nutrient demands/maintenance rates stay unchanged. Net chemical gains may be negative; do not clamp them into a fictitious energy yield.
- Route inventory spoilage into waste as the same cid (no chemical change). Atomization on weathering, waste-slot replacement, ecology recycling, and pool eviction uses signed delta H and the shared work rule. Endothermic atomization without funds is deferred. Add a coalescing `eco.overflow[(cell,cid)]` for intact material displaced when no ordinary slot can accept it; include it in mass/H, toxicity, weathering, local contact contents, and recovery to regular slots. It is a representation fallback, never a compound conversion. Use float64 overflow quantities. At the start of weathering, retry overflow entries in sorted (cell,cid) order, admitting them to ordinary free/same-cid slots without evicting another compound; otherwise they remain intact. Preserve the Round 2 dust threshold and eviction ranking; count overflow size/mass separately.
- Update both scalar and accelerated spoilage/storage callers in formation mode; do not accidentally enter a Numba kernel hard-coded to `max(0,-_energies)`. A separate correct CPU path is acceptable for the first opt-in version. No GPU work is requested.
- Do not “fix” residuals by assigning them to heat after the fact. All input, output and deferred-transaction counters must arise from a specific committed operation. Compute diagnostics independently from store totals.

**4. Discover and execute physical contact without giving it to agents.**

- For initial pool cids, use direct deterministic `contact_routes(cid, ox)` coverage. Refresh newly encountered cids even while cold, with a queue of at most 6 cids/tick. Keep the existing stochastic search as supplemental coverage; a search miss is “unknown”, not proof of inertness. Store a list of valid thermal atmospheric routes per cid rather than overwriting all but the most negative reaction, since co-reactants/quantity can differ.
- Thermal atmospheric routes must consume ox and a non-ox compound, have delta H<0 and dG<-0.05, and possess all non-atmospheric reactants. Preserve `T>=max(barrier,1.6)` and Arrhenius sampling. Compute finite extent from local quantities, ox_per_tick and burn_cap; never consume more than represented. No free-atom route qualifies as atmospheric fire by itself.
- Borrow `barrier*extent` from local U if sufficient. Execute `react` with the same per-extent work and **T explicitly supplied**. Return both released and heat to local U; net chemical heat is `-delta_H*extent`. If a product gas leaves (existing <=2-atom convention), debit its H from the cell chemical inventory and credit atmospheric H; imported ox does the reverse. Update signed `_atm_atoms` and `_atm_H` together. Unused oxidiser isn't imported. No second `heat_sink` delivery of retained energy.
- Replace neighbour-mean diffusion with simultaneous edge flows on unique right/down grid edges: `Q_ij=0.10*(C_i*C_j/(C_i+C_j))*(T_i-T_j)`, subtract from i and add to j. Here both capacities are 6. Each donor has at most four edges, so this update is bounded without clipping away energy. Cooling then transfers `0.05*C_i*(T_i-1)` to the bath, with a signed exterior balance if T<1. Keep the existing rates; do not calibrate them against ignition counts.

**5. Add a measurement boundary and fix credit.**

- `PoolLayer.observe_local(i)` is the sole input from pool material/T into heat decisions. For each occupied local cid, detection probability is `1-exp(-qty/0.5)`; measured quantity is `qty*exp(N(-0.5*0.15^2,0.15))`. Measured temperature is `T+N(0,0.02)`. These are declared sensor approximations, not fitted combustion constants. Sample at most K exposed local cids in canonical cid order on each eligible decision turn; combine pool and overflow quantity for an identical cid and, if more than K cids are present, take the K largest quantities with cid tie breaks. This is a visibility/attention limit, not a fuel ranking. No global/radius search or true-fuel boolean is returned. Structure features for a detected cid remain the same existing perceivable features.
- Use an independent sensor RNG seeded `cfg.seed+100003`; checkpoint its state. `observe_local` must not consult dG, `fire_rxns`, `_is_fuel_cell`, internal burn marks or operational physical yield. A nonvolatile visible lump may still be detected; this is contact/visual sensing, not smell.
- Store pending records keyed by unique agent id and cell: sensed target cid chosen by highest belief utility, measured starting quantity/T, actual paid work, tick, and subsequent local measurements. Do not select a cid from the post-burn slot order. Cap at one record per agent/cell as now; movement cancels the record as censored, without a zero label. Agent death removes it. Mere expiry increments expired and teaches nothing.
- Learn thermal response from local measurements while the agent remains in the same cell. Predict T from measured starting T, known paid work and elapsed tick count. For the first implementation **do not sense neighbours**: run the same edge/cooling equations with neighbours fixed at ambient, using the current cell's known geometric degree and an explicit uncertainty of 0.10 T. Heat paid after a tick's cooling enters the prediction before the next tick's transport. Include all later payments by this agent recorded in the pending trial; heat from other agents is an unobserved confounder. Require a positive residual exceeding **3*sqrt(0.02^2+0.10^2)** before calling warmth detected. For a compound-specific positive update require the originally detected cid to remain detectable and its measured loss exceed **3*0.15 times starting measured quantity**, while no other originally detected cid has a loss passing the same test. Otherwise record an ambiguous observation without writing compound benefit. If the original cid vanishes, record censored/ambiguous rather than infer its perfect consumed identity. Sensor noise can cause mistakes; do not resolve them with the hidden reaction record.
- Use the existing surprise/rate/confidence machinery with `positive_T_residual=max(0,T_observed-T_predicted)` and target `6*positive_T_residual / measured_quantity_loss`, clipped [0,32]. Do not interpret consumed *mass* times 2 as heat. Other local causes can bias this simple estimator; report its controlled-fixture accuracy, not causal certainty. Keep negative/zero learning out of the first version to avoid conflating inadequate activation with inert material. This leaves some repeated mistakes unresolved and is included in the risks.
- In `_afford` use only detected substances, L2/K_PROP predictions and learned thermal benefit. Remove the unconditional positive heat score from believed *food energy yield*; consumption yield is not a heat-response belief. Set unlearned thermal benefit to zero; choose a random detected cid on an exploration draw (existing exploration=0.03), otherwise choose the highest positive learned benefit. A learned attempt probability is `0.2*sigmoid(benefit-1.5)+0.005`; an exploratory selected attempt uses 0.2. Apply the existing free-energy reserve and heat_cost=3 limits. Never use true `_is_fuel_cell` as a decision filter. Allow another generic heating action while noisy measured T is below tolerable_T=2.0; do not stop at the hidden ignition floor. Quantity-taking/dropping keeps its existing noisy-belief score, but heat observations are taken **after** those transfers so the planner sees its actual current local exposure.
- This stage improves local selection only. Do not add autonomous fuel-seeking movement or intention macros. It can still fail to revisit a substance and repeatedly heat it before cooling.

**6. File list and instrumentation.**

Production changes are limited to `thermobox/chem.py`, new `thermobox/chem_contact.py`, new `thermobox/energy.py`, `thermobox/ecology.py`, `thermobox/sim.py`, `thermobox/world_pool.py`. `contracts.py`, `world_soil.py`, GPU modules and UI stay unchanged. Reuse existing layer metrics/persistence hooks; do not require a new Layer API.

Add `tests/test_pool_thermodynamics.py`, `tests/test_chem_contact.py`, and formation-mode cases in `tests/test_world_pool.py` and `tests/test_ecology.py`. Do not rewrite legacy assertions to disguise a changed default. Include state for mode, U, atmospheric H, overflow, sensor RNG, discovery queues, counters and pending observations in checkpoints.

Report: structural route count, present cells with a cached feasible route, paid heats with/without a physical route (diagnostic only), total paid heat energy, reaction chemical drop, thermal U, signed bath exchange, signed atmospheric H, positive/ambiguous/censored observations, correct versus incorrect learned-cid attribution in fixtures, overflow counts/mass, and energy residual. Keep distinct-cell ignitions and add a separate cold→burning episode counter if episodes are reported. Never expose diagnostic route coverage in the planner's observation object.

**7. Acceptance tests and stopping rules.**

Run tests in the following order; stop on conservation, truth-access, compatibility, or determinism failure. Do not proceed to population/rate tuning.

| Gate | Exact criterion |
|---|---|
| Legacy compatibility | Existing 15 pool tests and the previously reported sim/soil/matter/ledger/layers suites pass unchanged in default mode. Compare a saved 20-step small legacy fixture before/after: agent arrays and pool state unchanged, except nondeterministic timing fields. |
| General exchange | Enumerate all valid single-bond homodimer pairs for seeds 1,2,3, E=10; every returned route is element-balanced exactly, valence-valid, non-noop, independent of input atom indexing. Include identical-reactant and ring-component tests. No element/cid special cases in implementation. |
| Seed-2 structural reproduction | A legacy-chemistry 32x32 *initialization-only* check with the generic direct exchange helper reproduces 35 present fuel cids and 822 feasible cells. This validates the operator against this document. Formation-mode food selection may change those counts; its required gate is >=1 present seed-2 exothermic atmospheric route. Do not tune to preserve 35/822 after changing initialization. |
| Seed-2 physical witness | Discover a balanced downhill route dynamically. Heat a represented fuel-containing cell to `max(1.6,barrier)+0.2` using recorded external work. Within 64 isolated burn attempts, >=1 event; fuel decreases, products/atmosphere account for atoms. Its floor/cutoff/barrier formula is unchanged. A fuel-free control has zero events over the same attempts. Test actual Arrhenius probability with fixed RNG, never force the success branch. |
| Reaction work closure | For at least 100 generated balanced routes across both signs of delta H, relative scalar `work-delta_H-released-heat` <=1e-10 using float64; failed/unfunded reactions mutate no stores. For actual float32 store transactions use residual <=1e-5*max(1, gross energy transferred). |
| Full store closure | Transfer a compound through pool→inventory→waste→overflow→pool; separately test death, spoilage, eviction and paid atomization. Per-element relative error <=1e-6, absolute <=1e-6 when an element's expected total is zero; energy relative residual <=1e-5, computed from independent H/store totals, never operational exergy. Negative-H atomization without work leaves its atoms in the original compound. |
| Forward/reverse cycle | Supply both ends of a dynamically generated route in a fixture. Pay each direction's real work; over one and 100 cycles, chemical H returns to its initial value and total free+U+export gain <=external work plus numerical tolerance above. Reproducing legacy X increase must not create a second credit. |
| Solar budget | In a cell with sunlight=4, force competing weathering, biological and waste demands >4. Sum paid work <=4+1e-10; every rejected/deferred transaction retains matter; unspent solar exported exactly once. In a dark fixture no positive delta H occurs without a separate recorded work source. |
| Thermal conservation | Cooling/source/reactions off: on 1x1, 1x5, 3x3 and 4x3 reflecting grids with nonuniform T, 100 edge updates preserve sum U to 1e-10 relative. The hot-corner example no longer loses 0.2 energy. Cooling alone exports exactly U_before-U_after (signed if bath supplies heat). |
| Paid heat | Isolated cell C=6, T=1: actual paid=3 gives T=1.5, no atmospheric burn below 1.6. Two immediate paid heats give T=2 before transport; free energy decrease equals U increase within float32 tolerance. No exported-heat double count. |
| No truth access | Replace `fire_rxns`, `_is_fuel_cell`, burn marks and reaction/yield accessors by sentinels that raise during **observation and heat-policy scoring**; those phases still work. Holding sensed material/T, personal beliefs and sensor RNG fixed, changing hidden reaction tables cannot change the chosen action/payment. Physical execution still consults chemistry. |
| Credit locality | Departed/dead agents receive 0 positive updates; expiry gives 0 updates; reordering pool slots gives identical observation distributions and learned target. Ambiguous multi-cid loss gives 0 compound-specific updates in a noise-free control. Sampling must use canonical cid order so slot order cannot change RNG assignment. |
| Sensing/learning fixture | Fixed two-material thermal-trial fixture, identical initial beliefs, one reacting material and one inert control. Supply ordinary recorded heat work sufficient for trials; at least 20 witnessed unambiguous trials per material. Across sensor seeds 0..19, >=90% of positive-update targets identify the material actually responsible (truth used only by the test). After training, >=70% of *exploitation* heat choices on paired exposures choose the reacting material. Include false positives and disclose counts; do not read the fixture labels in policy. Insufficient observations are a fixture failure, not a passed learning test. |
| Small integrated check | Seeds 1,2,3; 4x3; 4 agents, max_agents=12; 40 ticks. Deterministic repeated runs; finite nonnegative quantities/U; abs(relative mass drift)<=1e-5 and normalized full energy residual<=1e-5 using max(1, initial absolute store energies + cumulative input) as denominator. No survivor or spontaneous-ignition quota for this short check. |
| Checkpoint | Save after pending observations, overflow and a discovered exchange exist; resume 20 small ticks. Compare material/agent/U arrays and every non-timing counter exactly with uninterrupted execution; rebuild pure caches deterministically. Old checkpoint loads retain legacy mode. |

The controlled learning thresholds are engineering acceptance targets, **not measured performance claims**. If they fail, report the measured confusion/coverage; do not quietly replace the sensor with true fuel identity. If population collapses after the sign repair, report it and inspect physical food/work availability; do not lower metabolism, barriers, ignition floors, or energy costs to restore the old count.

No long run is needed for the implementation acceptance above. A later separately authorized 3x800-tick benchmark would compare no-fuel payment fractions against 71.7/100/63.6%, heat energy per genuine episode, population, overflow growth, runtime and both ledgers. The old >=300-survivor gate is a useful compatibility observation, not proof that the newly consistent ecology must preserve those numbers. Do not claim the old 14/0/39 ignition counts have improved until that benchmark actually exists.
