# Consistency Audit of the Game Path (Thermobox)

**Audit Scope:** Active runtime path built by `play.py` via `thermobox/worldgen.py:generate_world` (`decider="energy"`, `chem_elements="real"`, `chem_canonical="fast"`, `n_elements=9`, `geography=True`). Evaluated against the single-physical-system axiom: physics -> chemistry -> biology -> economy, without fitted constants, magic lookup tables, or verbal stand-ins.

---

## 1. Table of Conventions on the Game Path

Ordered by overall impact on gameplay (primary driver of dynamics to local parameter):

| File:Line (or Function) | Convention Description | Why It Is a Convention | Physical Quantity to Replace It | Work |
|---|---|---|---|---|
| `sim.py:306-343` | Food = homodimer of abundant element | Hardcodes biomass/food as diatomic `(e,e)` single-element molecule | Multi-element stoichiometric organic biomass (CHNOPS vectors) | L |
| `ecology.py:521-550`, `worldgen.py:11` | Plant growth: Lotka-Volterra & 0.32 factor | Phenomenological rates (0.16, 0.002, 0.025, 0.6) & arbitrary 0.32 solar factor | Photon flux $J_{phot}$, quantum yield $\Phi$, Carnot limit $\eta$, Liebig kinetics | M |
| `sim.py:1891`, `contracts.py:27` | Metabolism scale `base_metab` vs RT units | Unitless rate (`base_metab=1.0`) detached from real RT (2.479 kJ/mol) | Physical tick duration $\Delta t$ and specific BMR $k_{maint}$ in RT/gDW/h | M |
| `sim.py:1935-1941` | Birth thresholds & magic endowments | Energy > 55*base, age >= 4d, random fecundity, magic `CHILD_ENDOWMENT` | Stoichiometric mass doubling ($\text{body} \ge 2b$) and mass-conserving fission | M |
| `sim.py:1888`, `violence.py:154-158` | Abstract health, toxicity & combat damage | 0..1 health pool, magic 0.0005 toxic drain, RPG damage ranges & fatality dice | Enzyme inhibition $\theta$, impact work $\frac{1}{2}mv^2$, fracture energy $G_c$ | M |
| `decide_energy.py:230-276` | 1D scalar caloric trade valuation | Trade planned strictly on scalar caloric yield; zero-sum under identical priors | Multi-attribute private marginal values $\partial u / \partial x_e$ from body deficits | M |
| `world_geo.py:76-84`, `terrain.py:255-280` | Biome lookup tables & threshold masks | Hardcoded habitability table (`desert: 0.35`, `forest: 1.25`) & classification | Continuous biophysical response functions of insolation, $a_w$, and minerals | M |
| `chem.py:82` | Element abundances (`elem_rarity`) in real mode | Flat uniform `U(0.05, 1.0)`, ignoring nucleosynthetic/geochemical reality | Empirical geochemical crustal/hydrospheric molar abundances | S |
| `chem.py:1024` | 0.3 heat fraction in `Chem.react` | Hardcoded 30% $-\Delta H$ dissipation regardless of $T$ or mechanism | Second Law entropy generation $\Delta S_{univ} \ge 0$, Carnot dissipation $T\Delta S + W_{diss}$ | S |
| `sim.py:1272, 1331` | Assimilation efficiency 0.8 / 0.95 | Arbitrary `min(0.95, 0.8 * trait)` clamp and slope | Chemiosmotic transport work $\Delta \mu = RT \ln(c_{in}/c_{out}) + zF\Delta\psi$ | S |
| `sim.py:1789, 1801`, `decide_energy.py:80` | Harvest quantities & batch limits | Hardcoded 8-unit batch harvest (`_MEAL_Q=8.0`), mineral cap 0.35*carry | Volumetric mass intake rate $\dot{m} = \rho v / \Delta t$ limited by foraging power | S |
| `sim.py:619`, `violence.py:192` | Spoilage rate formula | $\exp(-0.01 / (0.1 + \text{stability}))$ using random MLP property | Arrhenius thermal dissociation $k = A e^{-E_a/RT}$ and oxidation kinetics | M |
| `sim.py:293, 1718` | Fixed decide period | Artificial clock: agents decide every 4th tick (`(tick+id)%4 == 0`), idling else | Continuous sensory-neural latency relaxation $\tau$ / Poisson activation | S |
| `chem.py:83-88` | Molecular properties from random MLP | Properties (power, defense, toxicity, stability) fit by random Gaussian weights | Physical molecular descriptors (frontier orbitals, bond polarity, topology) | L |
| `sim.py:1779` | Locomotion cost scaling | Fixed $0.1 \times \text{base\_metab} \times \text{mult}$ without terrain physics | Mechanical work against gravity, drag, and terrain shear $W = F_{drag} \cdot d$ | S |
| `sim.py:1921` | Aging mortality Weibull hazard | Arbitrary 6th-power hazard curve on fixed 50-day genetic lifespan | Cumulative somatic damage and entropic cellular breakdown | S |

---

## 2. Top 5 Consistency Replacements

### 1. Biomass Stoichiometry vs. Homodimer (`sim.py:306-343`)
* **Physical Replacement:** Replace single-element homodimers `(e,e)` with empirical multi-element macromolecular compositions. Organisms and autotrophic biomass are represented as elemental stock vectors $b \in \mathbb{R}^{E}$ across CHNOPS (e.g., Roels empirical microbial formula $C_1 H_{1.77} O_{0.49} N_{0.24} P_{0.02} S_{0.01}$). Primary production synthesizes biomass via stoichiometric photochemical reduction:
  $$\sum_{e} \nu_e X_e + n_{phot} h\nu \longrightarrow \text{Biomass} + \nu_{ox} O_2, \quad \Delta_r H = \sum H_f(\text{prod}) - \sum H_f(\text{react})$$
* **Matrix Coupling:** Eliminates `eco.food_element` and `eco.bio_cids`. `ecology._biology` consumes available local elemental stocks proportionally to $b$. Agent consumption (`sim._consume_formation`) assimilates required elemental quotas into an internal `body` array (`BODY_DESIGN.md`). Private valuation in `decide_energy.py` shifts from scalar caloric exergy to shadow prices of limiting elemental deficits $d_e = \max(0, 2b_e - \text{body}_e)$.

### 2. Plant Growth Kinetics vs. Lotka-Volterra Coefficients (`ecology.py:521-550`)
* **Physical Replacement:** Replace arbitrary differential terms ($0.16, 0.002, 0.32, 0.025$) with photon flux limits, Carnot efficiency, and Liebig-Droop cell quota kinetics:
  $$J_{phot} = \frac{I_{solar}}{\langle h\nu \rangle}, \quad \eta_{max} = 1 - \frac{T_{cell}}{T_{sun}}, \quad r_{syn} = \Phi_{CO2} \cdot J_{phot} \cdot \eta_{max} \cdot \min_{e \in \text{CHNOPS}} \left( \frac{[X_e]}{K_{m,e} + [X_e]} \right)$$
  where $\Phi_{CO2} \approx 0.05-0.10 \text{ mol C / mol photon}$, $\langle h\nu \rangle \approx 218 \text{ kJ/mol} \approx 87.9 \text{ RT}$.
* **Matrix Coupling:** Removes `ETA_CAPTURE = 0.18` calibration constant in `worldgen.py`. Population carrying capacity becomes an emergent balance between solar insolation, local geochemical recharge, and organism metabolic drain.

### 3. Metabolism Scale & Time vs. `base_metab` (`sim.py:1891`, `contracts.py:27`)
* **Physical Replacement:** Anchor simulation ticks to physical time $\Delta t_{phys}$ and maintenance work to real biochemical standards (TU Delft / Stouthamer maintenance reference $k_{maint} = 7.6 \text{ mmol ATP}/(\text{gDW}\cdot\text{h})$ at $\Delta G_{ATP} = 30.5 \text{ kJ/mol} = 12.3 \text{ RT}$):
  $$\Delta t_{phys} = \frac{M_{demand}}{k_{maint} \cdot \text{mass}(b)} \text{ hours/tick}, \quad W_{maint} = k_{maint} \cdot \text{mass}(\text{body}) \cdot \Delta t_{phys} \text{ (RT/tick)}$$
  Gross protein/structural turnover expels elemental mass at Pine reference rate: $\ell_e = \text{body}_e \cdot k_{turn} \cdot \Delta t_{phys}$ ($k_{turn} = 0.025 \text{ h}^{-1}$).
* **Matrix Coupling:** Binds agent energy debits directly to reaction enthalpies calculated in `Chem.react` (in RT units). Unifies the physical clock across ecology diffusion rates, compound thermal spoilage, and agent locomotion speed.

### 4. Binary Fission Mass Conservation vs. Birth Thresholds (`sim.py:1935-1941`)
* **Physical Replacement:** Abolish magic energy thresholds ($55 \times \text{base}$), age minimums ($4 \text{ days}$), and synthetic `BIRTH_COST` / `CHILD_ENDOWMENT`. Reproduction is strictly mass-conserving binary fission triggered by stoichiometric mass accumulation:
  $$\text{Condition:} \quad \text{body}_e \ge 2 b_e \quad \forall e \in \text{CHNOPS}; \quad \text{Fission:} \quad \text{body}_{parent} \leftarrow \frac{1}{2}\text{body}, \quad \text{body}_{child} \leftarrow \frac{1}{2}\text{body}$$
  Free energy is partitioned equally: $E_{child} = E_{parent} = \frac{1}{2} E_{total}$. Viability requires $E_{child} \ge W_{maint}(\Delta t)$ to survive tick 1.
* **Matrix Coupling:** Strictly enforces first-principles mass and enthalpy conservation across generational boundaries ($\Delta M = 0$, $\Delta H = 0$). Eliminates artificial demographic population caps and tuned fecundity probabilities.

### 5. Tissue Structural Integrity vs. RPG Health Pools & Violence (`sim.py:1888`, `violence.py:154-158`)
* **Physical Replacement:** Replace scalar 0..1 `health` and random damage rolls with physical tissue disruption:
  * *Toxicity:* Competitive enzyme/membrane site inhibition: functional capacity $\phi = (1 - \theta) \min_e (\text{body}_e / b_e)$ where $\theta = \frac{[Tox]}{K_d + [Tox]}$.
  * *Violence:* Mechanical work transferred on impact $W = \frac{1}{2} m v^2$. Structural tissue loss is governed by material fracture energy $G_c$ (J/m$^2$): $\Delta \text{body} = W / (G_c \cdot A_{shear})$.
  Death is strictly physical: when an indispensable elemental stock reaches zero ($\text{body}_e \le 0$) or free energy is exhausted ($E \le 0$), halting turnover repair and resulting in structural lysis.
* **Matrix Coupling:** Removes separate `health` array. Toxicity repair and wound healing become ordinary anabolic synthesis reactions requiring elemental substrates and free energy, unifying combat, environment, and metabolism.

---

## 3. Blockers of Emergent Trade and Infrastructure

### A. Blockers of Emergent Trade
1. **Homodimer Biomass & 1D Scalar Caloric Valuation (`sim.py:306`, `decide_energy.py:230-276`):**
   * *The Blocker:* With food hardcoded to a single homodimer, every agent requires the exact same physical good for the exact same purpose (calories). In `decide_energy.py:plan_trade`, trade surplus is evaluated as $\Delta U = \gamma \cdot r \cdot y_h \cdot \text{eff} - q \cdot y_g \cdot \text{eff}$. Because goods are valued solely for scalar exergy, two rational agents with identical sensory priors cannot both perceive a positive surplus from exchanging good $g$ for $h$. Trade is mathematically zero-sum.
   * *Resolution:* Multi-element CHNOPS stoichiometry creates private, non-linear marginal values $\lambda_e = \partial U / \partial \text{body}_e \propto 1 / \text{body}_e$ (Liebig's law). Agent A (nitrogen-rich, phosphorus-poor) and Agent B (phosphorus-rich, nitrogen-poor) achieve massive, mutually positive surplus from exchange.
2. **Batch Intake Ceilings & Free Harvesting (`sim.py:1789`, `decide_energy.py:80`):**
   * *The Blocker:* Arbitrary harvest limits (`_MEAL_Q = 8.0`) and fixed foraging without mass-dependent mechanical work allow agents to self-supply near resource nodes without capital or division of labor.
3. **Flat Spoilage vs. Preservation Thermodynamics (`sim.py:619`):**
   * *The Blocker:* Abstract spoilage $\exp(-0.01 / (0.1 + \text{stab}))$ destroys cargo independently of sealed storage, desiccation, or temperature, eliminating arbitrage across time and space.

### B. Blockers of Settlements, Language, and Infrastructure
1. **Static Biome Tables & Read-Only Geography (`world_geo.py:76-84`, `terrain.py:255-280`):**
   * *The Blocker:* Terrain is a frozen lookup table of habitability multipliers. Agents cannot modify elevation, dig channels, clear vegetation, or build structures. Infrastructure cannot emerge when physical cells cannot store human work as altered state (e.g., cleared roads reducing friction, irrigation redirecting water).
2. **RPG Violence Dice vs. Continuum Mechanics for Structures (`violence.py:36, 154`):**
   * *The Blocker:* Defense is an arbitrary constant (+0.25 for `A_STORE`, 1.3 factor). Fortifications and permanent settlements cannot emerge because physical walls (materials with shear strength and fracture toughness requiring work to breach) do not exist. Clustered settlement is selected only when static physical structures provide lower protection costs than mobility.
3. **Discrete Action Ticks & Memory Telepathy vs. Environmental Media (`sim.py:293, 1967`):**
   * *The Blocker:* Decider runs on a discrete 4-tick clock; knowledge transfer is an instantaneous point-to-point data copy (`A_TELL`). Language and symbolic culture require physical transmission through environmental media (sound pressure waves, durable chemical markings, inscribed physical tokens).
