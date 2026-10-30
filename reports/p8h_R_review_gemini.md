# Independent Final Review: Tonight's Changes (Thermobox)
**Run ID:** `thermobox-playable-8h-20261030` | **Scope:** `git diff 9004acc HEAD` (~5.7k lines)
**Evaluation Criterion:** ONE consistent physical system (physics -> chemistry -> biology -> economy). No conventions, fitted constants, oracle knowledge, or hardcoded trade rules.

---

## 1. Correctness Bugs (Ranked)

### 1.1 Double Insolation Attenuation in Autotroph Photon Budget
- **Location:** `thermobox/producers.py:364`
- **Mechanism:** `photons = np.asarray(budget, dtype=np.float32) * insol / photon_RT`
  The `budget` passed to `step()` is generated in `thermobox/sim.py:586` as `eco.carrying_capacity(solar_factor=...)`, which already scales by latitude insolation `insol`. Multiplying by `insol` again squares the insolation factor ($I^2$).
- **Failing Scenario:** High-latitude or winter-hemisphere tiles with moderate insolation ($I = 0.5$) receive only $0.25$ of available photon flux. Autotrophs starve and collapse prematurely at temperate/polar latitudes despite adequate physical light.

### 1.2 Energy Conservation Leak in Weathering Overflow Kernel
- **Location:** `thermobox/ecology.py:248-275` & `thermobox/ecology.py:982`
- **Mechanism:** In `_weather_overflow_kernel`, decomposed compounds are stripped back into base elemental reservoirs. When an endothermic compound decomposes, chemical enthalpy is released ($\Delta H < 0$). However, `_weather_overflow_kernel` accepts no `exported` array and never credits `self._formation_export`.
- **Failing Scenario:** When organic or high-energy minerals weather and wash into overflow reservoirs, their formation enthalpy disappears from `overflow_H()` without being converted into thermal energy. `sim.energy_balance_err` continuously drifts positive, violating first-law conservation.

### 1.3 Unit Mismatch & Fallback Metabolic Demand in Newborn Body Snapshot
- **Location:** `thermobox/decide_energy.py:746-748`
- **Mechanism:** When `step_work == 0` (newly born agents before first turnover cycle), `demand` is estimated as:
  `step_demand = float(np.sum(abs(comp))) + float(genetics.gene_cost(a["genome"][i])) + float(a["genome"][i, 10])`
  `gene_cost` is a dimensionless gene weight (~0.1-0.5), not energy/work units. In `sim.py:615`, metabolic work is calculated as `overhead_unit * gene_cost` where `overhead_unit = cfg.base_metab` (~0.04). Furthermore, index `10` is hardcoded instead of named constant `G_METAB`.
- **Failing Scenario:** Newborn agents overestimate immediate baseline maintenance work by 3-4x. On step 0, they make erratic foraging or hoarding choices, rejecting viable patches or trading away essential compounds out of false starvation urgency.

### 1.4 Stale Memory Overwrite in Spatial Memory Buffer
- **Location:** `thermobox/decide_energy.py:863`
- **Mechanism:** `for k in range(32): vec[resource - 2] = amount`
  The circular/linear memory buffer iterates through all 32 memory slots and unconditionally writes into `vec[resource - 2]`. Slot 31 (an old, decayed perception from 30 ticks ago) overwrites slot 0 (the freshest, highest-confidence current observation of the same resource).
- **Failing Scenario:** An agent leaves an exhausted sulfur patch. Its old record of a rich sulfur patch at slot 31 overwrites its fresh observation of patch depletion, causing the agent to turn back to an empty tile in an infinite loop.

### 1.5 Zero-Price Deadlock on Exothermic Ingestion Routes
- **Location:** `thermobox/decide_energy.py:891` & `979`
- **Mechanism:** `expense.append(max(0., cost))`
  When evaluating element replacement costs, net exothermic pathways (where intake/digestion yields surplus energy) have `cost < 0`. Clipping with `max(0., cost)` forces the perceived marginal cost of that element to `0.0`. In `plan_trade_body:979`, trade evaluation filters for `prices > 0`.
- **Failing Scenario:** If an agent is critically deficient in an element whose available metabolic route is net-exothermic, `prices[e]` evaluates to `0.0`. The agent considers the missing element worthless in trade, refuses to purchase it, and dies of elemental deficiency.

### 1.6 Precision Truncation in Physical Units Mode
- **Location:** `thermobox/producers.py:413, 430, 445`
- **Mechanism:** In physical units mode (`cfg.physical_units = True`), `eco.stock` and `eco.bio` are simulated in `float64` to prevent molar rounding drift across billions of moles. `producers.py` explicitly casts stock and biomass to `np.float32`, writing single-precision deltas back to double-precision buffers.
- **Failing Scenario:** Over 10,000 ticks, small molar differences are truncated, creating artificial element drift that trips `element_error > 1e-4` in long runs.

---

## 2. Truth Leaks (Oracle Knowledge Violations)

### 2.1 Direct Reading of Peer Agent Private Inventories During Trade
- **Location:** `thermobox/decide_energy.py:200-221` (`_sense_trade_partners`)
- **Mechanism:**
  ```python
  other_inv_c = a["inv_cid"][j]
  other_inv_q = a["inv_qty"][j]
  ```
  In `_sense_trade_partners`, an agent inspects the exact private inventory arrays (`inv_cid`, `inv_qty`) of neighboring agent `j` to construct optimal barter proposals.
- **Violation:** In a strict decentralized physical economy, agents cannot know what is inside another agent's body/pouch without a communicative signal (ask/bid, display, or transaction history). Reading private arrays directly is an oracle leak.

### 2.2 Oracle Trait Inspection for Seize (Combat/Predation) Decisions
- **Location:** `thermobox/decide_energy.py:597`
- **Mechanism:**
  ```python
  victim_str = genetics.trait(a["genome"][j], G_STRENGTH)
  ```
  The decision logic to execute `A_SEIZE` directly reads target agent `j`'s genome to evaluate combat differential, bypassing visual silhouettes or physical mass observations.
- **Violation:** An organism cannot observe the exact genetic strength locus of a competitor before deciding to attack.

---

## 3. Hidden Conventions & Uncited Magic Numbers

1. **Backbone Fitness Heuristic:**
   - `thermobox/planet_gen.py:188`: `score = catenation / 25.0 + n_pairs / 4.0`
   - Arbitrary weighting between catenation propensity and valence pairs without thermodynamic derivation.
2. **Hardcoded Carbon Chauvinism:**
   - `thermobox/planet_gen.py:223-228`: Explicit override `if "C" in scores and scores["C"] >= max_s * 0.85: return "C"`.
   - Hardcoded bias forcing Carbon if within 15% of Silicon/Boron, violating first-principles abiogenesis selection.
3. **Arbitrary Kinetic Activation Energy:**
   - `thermobox/planet_gen.py:242`: `kinetics_ea_kJ_per_mol = e_self / 8.0`
   - Dividing bond energy by 8.0 is an uncited rule of thumb.
4. **Uncited Planetary Crust & Atmosphere Partitioning:**
   - `thermobox/planet_gen.py:125, 305-307`: Atmospheric loss factors (`0.62`, `0.10`) and surface crust fractions (`0.30`, `0.55 mafic`) are hardcoded without citation.
5. **Arbitrary Terrain-Mafic Coupling:**
   - `thermobox/world_geo.py:68, 137`: Mafic abundance formula `0.9 * land_h + 0.6 * slope - 0.25`. Purely aesthetic terrain convention.
6. **Zero Thompson Sampling Exploration in Barter:**
   - `thermobox/decide_energy.py:1115`: Barter offer evaluation sets `sigma = 0.0`, disabling exploration and freezing trade prices to initial priors.
7. **Decoupled Turnover Clock:**
   - `thermobox/sim.py:620-621`: `k_turn * 24 / ticks_per_day` introduces a fixed diurnal clock scaling turnover independently of physical metabolic work.

---

## 4. Caches & Test Blindspots

### 4.1 Incomplete State Hash in Acceptance Testing (`play_accept.py`)
- **Location:** `scripts/play_accept.py:34-41`
- **Flaw:** `state_hash()` computes hashes strictly over `AGENT_FIELDS` and `sim.eco.stock`. It completely omits all `BODY_FIELDS` (`body_phi`, `body_step_work`, `body_accum_waste`, `body_intake`), as well as `eco.waste`, `eco.bio`, and `eco.overflow`.
- **Consequence:** If tonight's body-genesis, body-upkeep, or fast turnover routines corrupt body state or fail to restore state on checkpoint load, `scripts/play_accept.py` reports identical green hashes. Regressions in body biology cannot be caught by the test harness.

### 4.2 Missing Property Signature Invalidation in Weathering Cache
- **Location:** `thermobox/ecology.py:520-523`
- **Flaw:** `weathering_retention` checks `getattr(self.chem, "_property_signature", None)`. `Chem` never sets or updates `_property_signature`.
- **Consequence:** If chemistry models or reaction rate matrices update dynamically during simulation, the weathering cache fails to invalidate, silently serving stale geological retention factors.
