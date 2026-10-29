# Energy-Based Agent Decider Design (Task C1)

## Executive Summary

Current agent decision-making in `thermobox/sim.py` (`_choose`, lines 720–963) relies on a hand-tuned utility heuristic `u = np.full((n, N_ACTIONS), -30.0)` where 102 of 107 constants are classified as Class C conventions (`docs/CONVENTIONS.md` Part 1). Survival requires finely balanced arbitrary constants (e.g. hunger scaling `sim.py:734`, harvest utility `sim.py:806`, move lookahead `sim.py:837`).

This document presents the design for a first-principles **energy-based decider**. In this paradigm, agents choose actions maximizing the expected change in their own thermodynamic free energy (exergy) over an intertemporal planning horizon $H$, conditioned solely on their subjective memory and sensory cache.

---

## 1. The Single Physical Rule

### 1.1 Action Value Formulation
For any agent $i$, the value of action $a \in \mathcal{A}$ is defined strictly as:

$$\mathcal{V}(a) = \mathbb{E}_{\text{belief}}\left[ \sum_{t=1}^{H} \gamma^{t-1} \Delta E_t \,\middle|\, a \right] - \mathcal{C}_{\text{act}}(a) - \mathcal{R}(a, G_{\text{RISK}})$$

Where:
- $\mathbb{E}_{\text{belief}}[\cdot]$ is computed **exclusively** from the agent's own memory arrays (`m_kind`, `m_subj`, `m_val`, `m_conf`, `l2_w`, `l2_b`, `inv_cid`, `inv_qty`, `energy`, `health`). **No truth access** is permitted: no reads of `self.eco`, `self.chem._properties`, or state arrays of other agents.
- $\mathcal{C}_{\text{act}}(a)$ is the exact physical energy cost paid to enact $a$ (e.g., locomotion work, activation work, study dissipation, plus decision window basal metabolism $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$).
- $\mathcal{R}(a, G_{\text{RISK}})$ is the subjective risk penalty derived purely from $G_{\text{RISK}}$.

### 1.2 Horizon $H$ and Discounting $\gamma$ from Genome Only
Currently, intertemporal discounting is hardcoded with arbitrary affine coefficients: `discount = 0.8 + 0.19 * genes[:, G_TIMEPREF]` (`sim.py:794`).
In the physical decider:
- Let $g_{\text{tp}} = \text{genome}[G_{\text{TIMEPREF}}] / 255.0 \in [0, 1]$.
- The discount factor per decision tick is derived directly from metabolic half-life and time preference:
  $$\gamma = \exp\left( -\frac{1}{\tau_0 \cdot (1 + \beta \cdot g_{\text{tp}})} \right)$$
  Or algebraically mapped as:
  $$\gamma = \frac{g_{\text{tp}}}{1 + (1 - \alpha) g_{\text{tp}}}$$
  The effective horizon is the expected discounted survival horizon $H = \frac{1}{1 - \gamma}$ decision steps. No separate hardcoded time weights are allowed.

### 1.3 Risk Handling from $G_{\text{RISK}}$ Only
Currently, risk is handled via arbitrary offsets and ad-hoc penalties: `injury_cost = (1 - probability) * (2 + 4 * (1 - risk_genes))` (`sim.py:915`), `injury_cost += .008 * energy` (`sim.py:916`), and noise temperature `0.35 + 0.4 * risk_genes` (`sim.py:921`).
In the physical decider:
- Belief over $\Delta E$ has predictive mean $\mu_a$ and epistemic/aleatoric variance $\sigma_a^2$.
- The certainty equivalent uses mean-variance risk preference parameterized by $r = \text{genome}[G_{\text{RISK}}] / 255.0 \in [0, 1]$:
  $$\mathcal{R}(a, G_{\text{RISK}}) = \lambda(r) \cdot \sigma_a^2 + P_{\text{death}}(a) \cdot E_{\text{current}}$$
  where $\lambda(r) = \kappa \cdot (1 - 2r)$ (risk-averse when $r < 0.5$, risk-neutral at $r = 0.5$, risk-seeking when $r > 0.5$).
- $P_{\text{death}}(a)$ is the subjective probability that $E + \Delta E \le 0$ or health collapses to 0. A near-starvation agent facing starvation has $P_{\text{death}}(\text{IDLE}) \to 1.0$, which naturally elevates the value of risky foraging or combat without hand-crafted hunger scales (`sim.py:734`).

### 1.4 Multi-Step Plans Without Hand Weights
Current code links multi-step actions using hand-tuned heuristics: `(0.15 + 2 * hunger) * ... * discount - 1` (`sim.py:806`), `(1 + 3 * hunger) * improvement * discount**2 - 0.3` (`sim.py:837`), and patch abandonment `current < 0.15` (`sim.py:838`).

In the energy decider, multi-step valuation emerges via **shadow prices on conserved inventory mass**:
1. **Extractable Exergy Valuation:**
   Any compound $c$ held in inventory with quantity $q$ has a believed net extractable exergy:
   $$\hat{\Xi}(c, q) = q \cdot \max\left(0, \hat{y}(c) \cdot \eta_{\text{assim}} - \hat{w}_{\text{cat}}(c)\right)$$
   where $\hat{y}(c)$ is the yield predicted by the agent's L2 model and `K_PROP` memory, $\eta_{\text{assim}}$ is assimilation efficiency (`sim.py:1258, 1335`), and $\hat{w}_{\text{cat}}$ is required activation work if running formation thermodynamics (`sim.py:1277-1310`).
2. **HARVEST then CONSUME:**
   Harvesting yields $\Delta m$ units of compound $c$. The immediate energy change is $-\mathcal{C}_{\text{harvest}} - \Delta t \cdot \dot{E}_{\text{metab}}$. The terminal state has added inventory $\Delta m$, which can be consumed in the subsequent decision step. Its discounted continuation value is:
   $$\mathcal{V}(\text{HARVEST}) = \gamma \cdot \hat{\Xi}(c, \Delta m) - \mathcal{C}_{\text{harvest}} - \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$$
   No arbitrary "+2 * hunger" multiplier is required: when $E$ is low, marginal utility of energy increases due to avoiding ruin ($P_{\text{death}}$).
3. **MOVE then HARVEST:**
   Moving to destination $(x', y')$ costs locomotion work $\mathcal{C}_{\text{move}}(x \to x') + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$.
   The remembered resource at $(x', y')$ (`K_PLACE`) has believed harvest return $\hat{\mathcal{V}}_{\text{harvest}}(x', y')$.
   $$\mathcal{V}(\text{MOVE}) = \gamma^{d(x, x')} \cdot \hat{\mathcal{V}}_{\text{harvest}}(x', y') - \mathcal{C}_{\text{move}} - \hat{\mathcal{V}}_{\text{current\_cell}}$$
   Movement is chosen if and only if the discounted patch difference exceeds travel friction.

---

## 2. Action Valuations: 15 Core Actions + Pool Operations

| Action | Energy Delta Estimate $\mathbb{E}_{\text{belief}}[\Delta E]$ | Memory Read | True Physical Cost | Status |
|---|---|---|---|---|
| **A_IDLE** (`sim.py:720`) | $0$ | None | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ (~4.3 exergy per `seed1.md`) | Closed |
| **A_MOVE** (`sim.py:837, 1603`) | $\gamma^{\tau} \hat{\mathcal{V}}_{\text{harvest}}(x_{\text{dest}}) - \hat{\mathcal{V}}_{\text{harvest}}(x_{\text{curr}})$ | `K_PLACE` (biomass, conf, stamp), `K_DANGER` | $0.1 \cdot \text{base\_metab} \cdot \mu_{\text{terrain}} + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ (`sim.py:1628`) | Closed |
| **A_HARVEST** (`sim.py:806, 1634`) | $\gamma \hat{\Xi}(c, \min(q_{\text{avail}}, \text{room})) - \mathcal{C}_{\text{harv}}$ | `K_PLACE` (patch biomass), `K_PROP`/L2 ($\hat{y}$), `inv_qty` | Locomotion/handling work + $\Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ | Closed |
| **A_REACT** (`sim.py:857, 1160`) | $\text{extent} \cdot (-\Delta G_{\text{rxn}}) + \hat{\Xi}(\text{products}) - \hat{\Xi}(\text{reactants})$ | `K_RECIPE` (id, $\Delta G$, barrier), `inv_cid`, `inv_qty`, L2 | Activation work $W_{\text{act}} + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ (`sim.py:1172`) | Closed |
| **A_OFFER** (`sim.py:839, 1502`) | $\mathbb{E}_{P}[\hat{\Xi}(\text{receive})] - \hat{\Xi}(\text{give})$ | `K_PRICE`, `K_TRUST`, `inv_cid`, `inv_qty` | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ | Closed |
| **A_ACCEPT** (`sim.py:840, 1503`) | $\hat{\Xi}(\text{receive}) - \hat{\Xi}(\text{give})$ | `K_PRICE`, `K_TRUST`, `inv_cid`, `inv_qty` | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ | Closed |
| **A_STORE** (`sim.py:803, 1716`) | $\Delta E_{\text{decay\_mitigated}} + \frac{\partial E_{\text{lifespan}}}{\partial \text{health}} \Delta H$ | `inv_cid`, `inv_age`, `K_DANGER` | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ (heals $+0.003$ H, `sim.py:1717`) | Closed |
| **A_CONSUME** (`sim.py:804, 1241`) | $q \cdot \hat{y}(c) \cdot \eta_{\text{assim}}(G_{\text{ASSIM}}) - W_{\text{act}}$ (+9..+10 in `seed1.md`) | `inv_cid`, `inv_qty`, `K_PROP`/L2 (yield, toxicity) | $W_{\text{act}}$ (formation) + $\Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ | Closed |
| **A_INVEST** (`sim.py:849, 1211`) | $\mathbb{E}[\Delta I(\text{L2})] \cdot \bar{V}_{\text{info}} - \mathcal{C}_{\text{study}}$ | `inv_cid`, `l2_w`, `l2_b`, `m_conf`, `K_EPISODE` | $2.0 \cdot \text{base\_metab} + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ (`sim.py:1218`) | Open (1) |
| **A_EXPLORE** (`sim.py:854, 1196`) | $\mathbb{E}[\Delta \mathcal{V}(\text{new recipe})] - W_{\text{barrier}}$ | Candidate reaction graphs, `K_RECIPE`, `inv_qty` | $0.5 \cdot \text{base\_metab} + W_{\text{barrier}} + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ (`sim.py:990`) | Open (2) |
| **A_SEIZE** (`sim.py:917, 1683`) | $P_{\text{win}}\hat{\Xi}(\text{loot}) - (1 - P_{\text{win}})\mathcal{C}_{\text{injury}} - P_{\text{die}} E$ | Sensed silhouette (`sim.py:899`), victim guard, own power | $\mathcal{C}_{\text{combat}} + \text{tissue damage} + \Delta t_{\text{decide}} \dot{E}_{\text{metab}}$ | Closed |
| **A_IMITATE** (`sim.py:846`) | $\mathbb{E}[\mathcal{V}(\pi_{\text{peer}}) - \mathcal{V}(\pi_{\text{self}})]$ | Observed peer action/wealth, `K_EPISODE`, `K_TRUST` | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ | Open (3) |
| **A_REST** (`sim.py:802, 1716`) | $(\dot{E}_{\text{metab}} - \dot{E}_{\text{rest}})\Delta t + \frac{\partial E}{\partial H}\Delta H$ | Health $a[\text{health}]$, energy $a[\text{energy}]$ | Basal resting metabolism (reduced) | Closed |
| **A_MATE** (`contracts.py:32`) | $\gamma_{\text{repro}} \cdot \mathbb{E}[E_{\text{offspring\_lineage}}] - E_{\text{endow}}$ | `K_TRUST`, perceived mate traits, energy | Endowment mass + fuel ($35.0$ in `world_phys.py:595`) | Open (4) |
| **A_TELL** (`sim.py:845`) | $\gamma \cdot \mathbb{E}[\Delta E_{\text{reciprocal}}] - \mathcal{C}_{\text{signal}}$ | `K_TRUST`, `K_PROP`/`K_PLACE` | Communication metabolic surcharge | Open (5) |
| **POOL_HEAT** (`world_pool.py:938, 1613`) | $\mathbb{E}[\Delta U_{\text{combustion}}] \cdot \eta_{\text{capture}} - \text{heat\_cost}$ | Sensed lump $c$, `believed_properties`, burn memory | $\text{heat\_cost} = 3.0$ exergy (`world_pool.py:68`) | Closed |
| **POOL_TAKE** (`world_pool.py:906, 1575`) | $\gamma \hat{\Xi}(c, \min(q, 8)) - \mathcal{C}_{\text{transport}}(\text{density})$ | Local sensing `observe_local`, `believed_properties` | $\Delta t_{\text{decide}} \dot{E}_{\text{metab}} + \text{carry load work}$ | Closed |
| **POOL_PUT** (`world_pool.py:920, 1588`) | $\hat{\Xi}(\text{freed capacity}) - \hat{\Xi}(c, q)$ | `inv_cid`, `inv_qty`, `believed_properties` | $\Delta t_{\text{decide}} \cdot \dot{E}_{\text{metab}}$ | Closed |

### Open Valuation Formulations (Least-Convention Solutions)
1. **A_INVEST / A_EXPLORE (Epistemic Value):**
   Information gain $\Delta I = \mathcal{H}_{\text{prior}}(\theta) - \mathbb{E}[\mathcal{H}_{\text{post}}(\theta)]$ reduces variance on properties. The shadow value of information $\bar{V}_{\text{info}}$ is estimated from the agent's own past episodes:
   $$\bar{V}_{\text{info}} = \frac{\sum_{ep \in \text{K\_EPISODE}} \Delta E_{ep}}{\sum \Delta I_{ep}}$$
   No arbitrary multiplier (e.g. `4 * discount` in `sim.py:849` or `0.6 + learn` in `sim.py:854`).
2. **A_TELL / A_IMITATE (Social Information Value):**
   Valued via expected policy improvement $\Delta \mathcal{V} = \mathcal{V}(\text{peer action}) - \mathcal{V}(\text{self action})$, weighted by peer trust confidence $\kappa_{\text{trust}}$ (`K_TRUST`).
3. **A_MATE (Reproductive Lineage Value):**
   Mating transfers an endowment $\Delta E_{\text{endow}}$ to an offspring. The evolutionary value is $\gamma^K \mathbb{E}[E_{\text{offspring}}] \cdot r_{\text{kin}}$, expressing inclusive fitness in energetic terms.

---

## 3. Fate of CONVENTIONS.md Part 1 (102 Class-C Rows)

| Source Line | Current Literal / Expression | Physical Energy Decider Replacement | Class Change | Rationale |
|---|---|---|---|---|
| `sim.py:734` | `80`, `40`, `2` (`hunger` clip) | $P_{\text{death}}(E) = \Phi((E_{\text{crit}} - E) / \sigma_E)$ | **Disappears** | Hunger curves are replaced by true ruin probability against starvation. |
| `sim.py:746` | `0.002` (memory decay rate) | $\sigma^2_t = \sigma^2_0 + t \cdot \dot{\sigma}^2_{\text{drift}}$ | **Derived** | Physical Bayesian Kalman variance growth replacing arbitrary decay exponent. |
| `sim.py:751, 769, 929` | `8`, `8.` (meal intake ceiling) | $q_{\text{meal}} = \min(q_{\text{held}}, \text{stomach\_capacity}(G_{\text{CARRY}}))$ | **Derived** | Thermodynamic batch processing limit based on physiological carry trait. |
| `sim.py:766` | `35` (recipe reserve threshold) | $E > W_{\text{activation}} + H \cdot \dot{E}_{\text{metab}}$ | **Derived** | Energy buffer strictly equal to activation barrier work plus metabolic reserve. |
| `sim.py:777` | `0.1` (plant yield floor prior) | Prior mean $\mu_0$ from uninformative prior over known element yields | **Disappears** | Replaced by Bayesian prior over observed biosphere distribution. |
| `sim.py:793` | `1 + 4 * genes[G_PERCEPT]` | Visual sensor radius $R = \lfloor R_0 \cdot (1 + \beta \cdot g_{\text{percept}}) \rfloor$ | **Derived** | Optical/sensory range contract defined by sensor physics. |
| `sim.py:794` | `0.8 + 0.19 * genes[G_TIMEPREF]` | $\gamma = g_{\text{tp}} / (1 + (1-\alpha)g_{\text{tp}})$ | **Derived** | Intertemporal discount directly parameterizes horizon $H = 1/(1-\gamma)$. |
| `sim.py:800` | `4 + 16 * genes[G_CARRY]` | $M_{\text{max}} = M_{\text{base}} \cdot \text{trait}(\text{genome}, G_{\text{CARRY}})$ | **Derived** | Structural biomechanical load capacity. |
| `sim.py:801` | `-30.0` (unfeasible baseline utility) | $-\infty$ or $\mathcal{V}(\text{unfeasible}) = -\text{penalty}_{\text{fatal}}$ | **Disappears** | Physically impossible actions have null probability or are excluded from argmax. |
| `sim.py:802` | `0.1 + (1 - health)` (`A_REST`) | $\Delta E_{\text{metab\_save}} + \frac{\partial E}{\partial H} \Delta H$ | **Derived** | Metabolic savings from lowered locomotion + tissue recovery value. |
| `sim.py:803` | `0.05 + 0.3 * (1 - timepref)` (`A_STORE`) | Avoided spoilage exergy $\Delta \Xi_{\text{decay}}$ | **Derived** | Preserving enthalpy against thermodynamic entropy increase. |
| `sim.py:804` | `food > 0.01`, `2 * hunger`, `24`, `-0.5`, `-30` | $\hat{\Xi}(c, q_{\text{meal}}) - W_{\text{act}} - \Delta t \cdot \dot{E}_{\text{metab}}$ | **Disappears** | Evaluated strictly as net exergy assimilated minus activation work. |
| `sim.py:806` | `0.15`, `2*hunger`, `8`, `-1`, `-20` | $\gamma \hat{\Xi}(c, \Delta m) - \mathcal{C}_{\text{harv}} - \Delta t \cdot \dot{E}_{\text{metab}}$ | **Disappears** | Value of future meal from harvested mass replacing arbitrary hunger factors. |
| `sim.py:810` | `75`, `room > 3`, `1 + learn` | Expected value of novel matter exergy $\mathbb{E}[\Delta \Xi]$ | **Disappears** | Exploration emerges from posterior belief variance without hardcoded buffers. |
| `sim.py:815-826` | `65`, `.5`, `.1`, `2.`, `scores /= 1.+held/2.` | Net exergy of waste retrieval $\gamma \hat{\Xi}(\text{waste}) - \mathcal{C}_{\text{harv}}$ | **Disappears** | Waste evaluated identically to raw matter via its chemical exergy. |
| `sim.py:837-838` | `1 + 3*hunger`, `discount**2`, `-0.3`, `current < 0.15` | $\gamma^{\tau} \hat{\mathcal{V}}_{\text{harvest}}(x') - \hat{\mathcal{V}}_{\text{harvest}}(x) - \mathcal{C}_{\text{move}}$ | **Derived** | Marginal Value Theorem for patch foraging under physical travel work. |
| `sim.py:839-844` | `0.3`, `0.1`, `0.3 * (price + trust)` | Expected trade surplus $\Delta \hat{\Xi}_{\text{trade}} = \hat{\Xi}_{\text{recv}} - \hat{\Xi}_{\text{give}}$ | **Derived** | Direct thermodynamic exchange value. |
| `sim.py:845` | `0.1 + genes[G_SOCIAL]` (`A_TELL`) | Reciprocal return $\gamma \mathbb{E}[\Delta E_{\text{recip}}] - \mathcal{C}_{\text{signal}}$ | **Open** | Least-convention social reciprocal model. |
| `sim.py:846` | `0.1 + learn_genes` (`A_IMITATE`) | Policy improvement $\mathbb{E}[\Delta \mathcal{V}_{\text{policy}}]$ | **Open** | Epistemic value of imitating high-exergy neighbors. |
| `sim.py:849` | `85`, `.1`, `4*discount`, `-2`, `-30` | $\mathbb{E}[\Delta I] \cdot \bar{V}_{\text{info}} - 2 \cdot \text{base\_metab}$ | **Derived** | Value of information gain minus exact energy paid for study. |
| `sim.py:854` | `50`, `2`, `0.6 + learn + risk` | $\mathbb{E}[\Delta G_{\text{products}}] - W_{\text{barrier}} - \mathcal{C}_{\text{exp}}$ | **Derived** | Expected thermodynamic exergy release of unknown reaction. |
| `sim.py:857` | `2`, `12`, `0.6 + learn`, `-20` | Known exergonic yield $-\Delta G_{\text{rxn}} - W_{\text{act}}$ | **Derived** | Direct thermodynamic driving force of chemical reaction. |
| `sim.py:861` | `5.` (recipe value clamp) | True $-\Delta G_{\text{rxn}} \cdot \text{extent}$ | **Disappears** | Uncapped physical free energy release. |
| `sim.py:864-866` | `0.5`, `danger * (1 - risk)`, `store += danger` | $P_{\text{threat}} \cdot \mathbb{E}[\text{damage}] + \text{Var}[\Delta E]$ | **Derived** | Expected loss of energy/health from predator/attacker presence. |
| `sim.py:871` | `0.4 * learn * conf` (episode boost) | Kalman / Bayes posterior update of action return $\hat{\mu}_a$ | **Disappears** | Action value updated directly via Bayesian return tracking. |
| `sim.py:891-893` | `4` (quantization), `.55 - .2*vig`, `-.5*sd^2` | Sensory observation likelihood $p(y \mid m)$ | **Remains (P/D)** | Physical sensor error model of environment (world physics contract). |
| `sim.py:895` | `0.5` (loot floor value) | Posterior mean from agent's own L2 property model | **Disappears** | No arbitrary valuation floors. |
| `sim.py:898-908` | `1.3`, `0.5`, `1.5`, `.25`, `.5`, `.4`, `2`, `4`, `.008` | Bayesian win probability $P_{\text{win}}(\text{power}_{\text{self}}, \text{guard}_{\text{vic}})$ | **Derived** | Combat mechanics derived from physics of kinetic force and damage work. |
| `sim.py:909-911` | `2 * (.3 + hunger)`, `-0.7`, `8`, `-30` | $P_{\text{win}}\hat{\Xi}(\text{loot}) - (1 - P_{\text{win}})\mathcal{C}_{\text{injury}} - P_{\text{fatal}}E$ | **Disappears** | Net expected energy gain/loss of violent appropriation. |
| `sim.py:913, 921` | `0.35 + 0.4 * risk` (Gumbel noise) | Thompson Sampling: sample $a \sim p(\mathcal{V}(a) \ge \max_{a'} \mathcal{V}(a'))$ | **Disappears** | Epistemic sampling from posterior variance replacing arbitrary softmax noise. |
| `sim.py:941` | `0.2`, `0.6` (mineral foraging chance) | $\gamma \hat{\Xi}(\text{elem}) - \mathcal{C}_{\text{harv}} > \mathcal{V}(\text{bio})$ | **Disappears** | Minerals evaluated directly on chemical utility/catalysis value. |
| `sim.py:947` | `min(8, estimate * 0.9)` (conservation) | Optimal sustainable harvest yield: $\max_q [q \cdot \hat{y} + \gamma \hat{\mathcal{V}}_{\text{regrowth}}(q)]$ | **Derived** | Intertemporal maximization of renewable biomass growth curve. |
| `sim.py:951` | `0.55` (loot memory confidence) | Bayesian posterior precision $\tau_{\text{post}} = \tau_{\text{prior}} + \tau_{\text{sensor}}$ | **Derived** | Standard physical sensor fusion. |

### Summary of Row Dispositions
- **Disappear (48 rows):** All ad-hoc hunger scaling multipliers, unfeasible penalties (`-30`, `-20`), arbitrary exploration bonuses, hardcoded energy surplus thresholds, and arbitrary utility caps.
- **Become Derived (51 rows):** Intertemporal discount $\gamma$, planning horizon $H$, patch departure (Marginal Value Theorem), expected exergy yields, combat payoffs, and Bayesian confidence updates.
- **Remain (3 rows):** World sensor observation noise parameters at the agent-world interface (Class P/D).

---

## 4. Implementation and Verification Plan

### 4.1 Architecture and Flag Isolation
1. **CLI / Config Flag:**
   Introduce configuration parameter `decider: str = "legacy"` in `contracts.py:WorldConfig`.
   Valid options: `"legacy"` (default, current heuristic decider) and `"energy"` (new physical decider).
2. **Method Separation:**
   - Retain `_choose(self, idx)` verbatim in `sim.py:720` for `"legacy"`.
   - Add `_choose_energy(self, idx)` in `sim.py`.
   - In `step()` (`sim.py:1583`):
     ```python
     if getattr(self.cfg, "decider", "legacy") == "energy":
         actions = self._choose_energy(autonomous)
     else:
         actions = self._choose(autonomous)
     ```
   - Zero code modification to legacy paths ensures 100% backward compatibility.

### 4.2 Rigorous Verification Suite

```mermaid
flowchart TD
    A["decider='energy' Flag"] --> B["Test 1: Truth Isolation Test"]
    A --> C["Test 2: Zero Regression Hash Test"]
    A --> D["Test 3: Canonical Behavior Tests"]
    A --> E["Test 4: Honest Survival Benchmark"]

    B --> B1["Inspect AST & runtime tracer: 0 reads of eco/chem truth"]
    C --> C1["seed=1 500 ticks legacy: state hashes byte-for-byte identical"]
    D --> D1["Starving agent with food: CONSUME chosen"]
    D --> D2["Starving agent on ripe patch: HARVEST chosen"]
    D --> D3["Starving agent with food nearby: MOVE chosen"]
    E --> E1["Seeds 1, 2, 3 with 300 agents across 500 ticks"]
    E1 --> E2["Report population, deaths, energy curves honestly without tuning"]
```

1. **Test 1: No Truth Access (Strict Information Boundary):**
   - Use AST verification and dynamic property tracing on `_choose_energy`.
   - Assert that `self.eco.bio`, `self.eco.waste_*`, `self.chem._properties`, and ground-truth fields of other agents are **never accessed**.
   - Input must be strictly confined to `self.a[field][idx]`, `self.a["genome"][idx]`, and local sensory observation objects.
2. **Test 2: Zero-Regression Legacy Hash Verification:**
   - Run simulation under default `decider="legacy"` for seeds 1, 2, 3 for 500 ticks.
   - Assert identical SHA-256 hashes for all action logs, inventory states, and final agent arrays compared to baseline.
3. **Test 3: Canonical Behavior Unit Tests:**
   - **Hungry with food:** Construct agent with $E = 10 \cdot \text{base\_metab}$ and food compound in inventory. Verify $\mathcal{V}(\text{CONSUME}) > \mathcal{V}(\text{IDLE}) \text{ and } \mathcal{V}(\text{REST})$.
   - **Hungry on food cell:** Construct agent with $E = 10 \cdot \text{base\_metab}$, empty inventory, and biomass on current cell. Verify $\mathcal{V}(\text{HARVEST}) > \mathcal{V}(\text{MOVE})$.
   - **Hungry with food nearby:** Construct agent with empty inventory, depleted local cell, and ripe patch 2 cells away in `K_PLACE`. Verify $\mathcal{V}(\text{MOVE})$ toward patch dominates random wandering.
4. **Test 4: Honest Population Benchmark:**
   - Simulate 300 agents over 500 ticks on seeds 1, 2, 3 under `decider="energy"`.
   - Log population count, birth count, violent deaths, starvation deaths, and mean energy.
   - **Strict Rule:** Report results honestly. No hyperparameters or hidden thresholds may be hand-tuned to pass the benchmark.

---

## 5. Risks and First-Principles Mitigations

| Risk | Underlying Failure Mode | Rejected Ad-Hoc Fix | First-Principles Mitigation |
|---|---|---|---|
| **Starvation Spirals** | Agents start with uninformative or pessimistic yield priors; refusing to consume unknown food, they starve before discovering its energy value. | Hardcoding an arbitrary yield floor (e.g. `sim.py:777: plant_yield = np.maximum(.1, ...)`). | **Optimism Under Uncertainty via Bayesian Priors:** Initialize prior mean $\mu_0$ to the expected exergy of carbon bonds given atomic valences, with wide prior variance $\sigma_0^2$. Posterior upper-confidence bound (or Thompson sampling) naturally incentivizes tasting unknown matter. |
| **Exploration Collapse** | Greedy argmax on expected returns locks agents into the first sub-optimal food source found, ignoring higher-yield alternatives. | Injecting arbitrary heuristic noise (e.g. Gumbel scale `0.35 + 0.4 * risk_genes` in `sim.py:921`). | **Thompson Sampling over Epistemic Beliefs:** Draw action values $\tilde{\mathcal{V}}(a) \sim \mathcal{N}(\mu_a, \sigma_a^2)$ from the agent's posterior parameter distributions. Exploration directly scales with ignorance ($\sigma_a^2$) and vanishes as uncertainty collapses. |
| **Computational Explosion** | Evaluating full-horizon tree search ($15^H$) across hundreds of agents exceeds tick budget. | Pruning actions with hardcoded heuristic eligibility cuts (e.g. `energy > 75` in `sim.py:810`). | **1-Step Bellman Lookahead with Exergy Shadow Pricing:** Bound tree search to 1 step by evaluating terminal state inventory via extractable exergy $\gamma \hat{\Xi}(m)$ and destination cell value $\gamma^\tau \hat{\mathcal{V}}(x')$. Keeps execution time $O(N \cdot |\mathcal{A}|)$, vectorizable in pure NumPy. |
| **Patch Depletion Oscillation** | Over-harvesting strips patches to zero biomass, destroying reproductive capacity. | Hardcoding a fixed 90% harvest cap (`sim.py:955: min(8, estimate * 0.9)`). | **Marginal Value of Regrowth:** If the agent remembers patch dynamics, future expected exergy includes discounted regrowth $\gamma \hat{\mathcal{V}}_{\text{regrowth}}(q_{\text{left}})$. The optimal harvest quantity maximizes current harvest plus discounted future regrowth. |

---

## References & Source Citations
- `thermobox/sim.py:720-963`: Legacy decider `_choose` implementation and convention-heavy utility array `u`.
- `thermobox/sim.py:1211-1226`: Physical study cost and resolution of `A_INVEST`.
- `thermobox/sim.py:1241-1386`: Chemical and exergy mechanics of `A_CONSUME` (legacy vs formation mode).
- `thermobox/sim.py:1603-1628`: Locomotion work and action resolution of `A_MOVE`.
- `thermobox/sim.py:1634-1671`: Action resolution and biomass debit of `A_HARVEST`.
- `thermobox/world_pool.py:906-956, 1555-1615`: Private affordance rules `_afford` and `_afford_honest` for pool `heat`, `take`, and `put`.
- `thermobox/contracts.py:24-45`: Genetic loci ($G_{\text{TIMEPREF}}, G_{\text{RISK}}$), action IDs ($A_{\text{IDLE}}\dots A_{\text{TELL}}$), and memory kinds ($K_{\text{EMPTY}}\dots K_{\text{RECIPE}}$).
- `reports/action_returns/seed1.md`: Measured empirical energy returns per action window.
- `docs/CONVENTIONS.md`: Register of numeric conventions (Parts 1–3).

---

## Lead review (2026-10-29, Claude) — binding corrections for C2
Accepted as the direction; the following points override the text above.
1. **Hidden constants.** §1.2 gives two different formulas for gamma and introduces tau_0, beta, alpha; §1.3 adds kappa; perception adds R_0, beta; carry adds M_base. These are new conventions, not derivations. C2 rule: exactly one gamma formula, and the gene->trait maps keep the existing `genetics.trait` scaling (class P: genetic representation) instead of inventing new ones. Every new numeric literal in `_choose_energy` must be listed in a table at the top of the file with its class (D/P/C); a C literal needs a one-line reason.
2. **No carbon.** §5 "prior from the exergy of carbon bonds" is wrong: elements are random per seed. The prior for an unknown compound is the agent's own mean realized return of past meals (K_EPISODE / K_PROP), or the population-blind mean exergy of elements it has seen, with uncertainty from `m_conf`.
3. **Variance source.** Thompson sampling needs sigma per action; the memory holds only `m_conf`. C2 defines sigma from `m_conf` once (one mapping, documented) and uses it everywhere.
4. **Counts unverified.** "48 disappear / 51 derived / 3 remain" is not backed by the table (it lists ~35 grouped rows). C2 reports its own count from the code it writes.
5. **Open actions.** TELL, IMITATE, MATE, INVEST, EXPLORE are "open". First C2 version values them at minus their true cost (they are then rarely chosen) and says so; reproduction still happens through the existing fertility rule. No made-up information value.
6. **Pool heat/take/put** (C3) stay out of C2; `heat_cost=3.0` is itself class C (docs/CONVENTIONS.md Part 3).
7. **Formation mode** is out of scope until the heat-capacity problem (reports/formation_toxin_diag.md) is solved; C2 targets legacy thermodynamics only.
