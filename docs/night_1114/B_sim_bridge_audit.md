# Thermobox Sim + Bridge Audit (Godot Player Perspective)

**Date:** 2026-01-14  
**Scope:** Read-only audit of `thermobox/sim.py`, `thermobox/godot_bridge.py`, `thermobox/decide_energy.py`, `thermobox/producers.py`, `thermobox/layers.py`, `scripts/godot_server.py`, and live measurements on `seed=1, size=small`.

---

## 1. Measured Numbers (MEASURED)

### 1.1 400-Tick Headless Chronicle (`scripts/observe.py --seed 1 --size small --ticks 400 --every 100`)
Artifacts: `docs/night_1114/B_chron_s1.json`, `docs/night_1114/B_ow_s1.svg`.

| Tick | Alive | Births | Deaths (window causes) | Violent | Trades | Max Gen | Mean Gen | Mean Energy | Median $\phi$ | Ledger Errors `(mass, elem_rel, energy)` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 100 | 168 | 68 | 1 (`{'starve': 1}`) | 0 | 33 | 2 | — | 117.78 | 0.9929 | `(1.2e-16, 1.1e-12, +2.0e-03)` |
| 200 | 371 | 328 | 58 (`{'starve': 11}`) | 0 | 133 | 4 | — | 88.21 | 0.9902 | `(-1.2e-16, 1.5e-11, -7.6e-03)` |
| 300 | 504 | 665 | 262 (`{}`) | 0 | 296 | 5 | — | 90.96 | 0.9896 | `(-4.9e-16, 4.4e-11, -1.0e-02)` |
| 400 | 702 | 1081 | 480 (`{}`) | 0 | 630 | 5 | 1.79 | 97.03 | 0.9919 | `(-6.1e-16, 7.4e-11, -1.5e-02)` |

- **Mean body ratios at t=400:** `S: 1.8759, H: 1.3089, C: 1.5545, N: 1.5131, P: 1.5099, O: 1.5295`.
- **Compounds & chemistry (seed=1, small):** `43` compounds, `0` reactions (`sim.reactions` empty), `9` elements `['S', 'H', 'C', 'F', 'N', 'Si', 'Cl', 'P', 'O']`, `food_cid = 29` (`food_cids = [29, 28, 26]`), `body_recipes = 1`.

### 1.2 Godot Bridge RPC Timing (`docs/night_1114/B_rpc_timing.py --seed 1 --size small`)
Configuration matching `scripts/godot_server.py`: `32x32`, `decider=energy`, `body=chnops_v1`, `thermo=formation`, `decide_period=4`, `layers=['GeographyLayer', 'ModifiersLayer', 'MatterLayer']`.

| RPC | Median (ms) | Min (ms) | Max (ms) | Payload (bytes) |
|---|---:|---:|---:|---:|
| `world build (WorldSession.create)` | 224.50 | 224.50 | 224.50 | — |
| `ping` | 0.00 | 0.00 | 0.00 | 54 |
| `status` | 0.20 | 0.20 | 0.34 | 6,850 |
| `step 1` | 17.02 | 14.62 | 114.80 | — |
| `step 10` | 357.92 | 236.19 | 494.43 | — |
| `overworld` | 1.62 | 1.50 | 1.97 | 195,542 |
| `chunk grid16 @player` | 2.02 | 1.89 | 2.12 | 76,914 |
| `player` | 3.20 | 3.10 | 3.63 | 101,902 |
| `agent(player_idx)` | 0.43 | 0.43 | 0.47 | 3,224 |
| `action move (no step)` | 3.08 | 2.99 | 3.09 | — |
| `action move (auto_step)` | 67.11 | 64.80 | 68.55 | — |
| `action harvest (auto_step)` | 67.68 | 66.72 | 72.52 | — |
| `action harvest (until_turn)` | **ERROR** | — | — | — |
| `compounds catalog` | 0.08 | 0.08 | 0.08 | 30,462 |
| `step 100 (throughput)` | **ERROR** | — | — | — |

Final state at crash: `alive=101 births=0 deaths=0 trades=10 max_gen=0 tick=67`.

### 1.3 Reproduced Crash Traceback (Verbatim)
Triggered at `tick=67` (first tick where a fertile agent attempts `_body_births`) when `ModifiersLayer`/`MatterLayer` are attached (`flags="matter_effects,modifiers"`):
```text
Traceback (most recent call last):
  File "<string>", line 10, in <module>
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\godot_bridge.py", line 2050, in rpc
    return {"ok": True, "data": self.step(int(req.get("ticks", 1)))}
                                ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\godot_bridge.py", line 1149, in step
    self.sim.step()
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\sim.py", line 2816, in step
    self._body_births(occupants)
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\sim.py", line 2380, in _body_births
    if genetics.reproduce_body(a, int(i), mate, child, self.rng, self.tick, self.cfg,
       ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\genetics.py", line 209, in reproduce_body
    work = (work_for(a['genome'][i], px, py, half_energy), work_for(genome, x, y, half_energy))
            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\sim.py", line 2364, in work_for
    if hasattr(layer, 'passable') and not bool(layer.passable(x, y)[0]):
                                               ^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\ninja\Desktop\Thermobox\thermobox\layers.py", line 34, in passable
    return np.ones(len(x), dtype=bool)
                   ^^^^^^
TypeError: object of type 'int' has no len()
```
Root cause: `sim.py:2364` passes scalar `int` `(x, y)` to `layer.passable(x, y)`, while `Layer.passable` (`layers.py:34`, inherited by `ModifiersLayer` and `MatterLayer`) calls `len(x)`.

---

## 2. Real Player Loop

1. **World creation (`scripts/godot_server.py:93-99` -> `godot_bridge.py:913-961`):** Builds a `play.build_game` world with `decider="energy"`, `body_model="chnops_v1"`, `thermodynamics="formation"`, `decide_period=4`, `layers=['GeographyLayer', 'ModifiersLayer', 'MatterLayer']`.
2. **Autopilot ON by default (`sim.py:3030`):** In body worlds, `sim.player_autopilot` starts `True`. If Godot steps without queuing a player action, the AI (`_choose`) drives the player.
3. **4-tick decision gate (`sim.py:2616, 2623-2625`):** Agents (including player) only act when `(tick + id) % decide_period == 0` (every 4 ticks = 4 hours).
4. **Action queuing (`godot_bridge.py:2014-2040`, `sim.py:3130-3136`):**
   - `submit_action` writes a single slot `sim._player_action`.
   - With `auto_step=True`, `step(1)` runs 1 tick; if that tick is not `(tick + id) % 4 == 0`, the action is **not executed yet** (stays pending, or gets overwritten by a newer `action` RPC).
   - With `until_turn=True`, it steps up to `decide_period` ticks until `_player_action` is consumed.
   - If `player_autopilot=False` and no action is queued on a decision tick, `sim.player_rules` (`sim.py:3031-3036`) auto-consumes `food_cid`, auto-seeks/harvests `('bio', 0)`, or rests.
5. **Local chunk vs macro sim (`godot_bridge.py:812-845, 1501-1630`):**
   - `matter_deposit`, `matter_pickup`, and `voxel_react` interact with `MatterLayer`, `inv`, `delta_journal`, and `cell_temp_offsets` with atom/energy accounting.
   - `delta` (`record_chunk_delta` with `op="harvest_flora"`) **only mutates `delta_journal` (visual chunk props)** and does **not** debit `sim.eco.bio` or credit player inventory.
6. **Death & succession (`godot_bridge.py:2021-2023`):** If the player dies, the next `submit_action` automatically calls `sim.succeed_player()`.

---

## 3. Actions Table (15 Action IDs in Body Mode)

| ID | Name | Effect in Body Mode (Player + AI) | File:Line |
|---:|---|---|---|
| 0 | `idle` | No-op. AI fallback in `choose_body`. | `sim.py:2649`, `decide_energy.py:1047` |
| 1 | `move` | Moves 1 cell N/S/E/W if `passable` & `rng < min(1, phi * speed)`; pays `body_walk_work * mult`. Used by AI. | `sim.py:2656-2691`, `decide_energy.py:1115-1119,1142` |
| 2 | `harvest` | Harvests `('bio', 0/1)`, `('elem', e)`, or `('waste', cid)` into `inv`, scaled by `body_phi * harvest_multiplier`. Used by AI. | `sim.py:2697-2737`, `decide_energy.py:1106-1113,1120-1128` |
| 3 | `react` | If `reaction` index is valid in `body_recipes` (only 1 recipe in seed 1), calls `_consume_body`; **otherwise no-op**. Not used by `choose_body`. | `sim.py:1675-1678,1683` |
| 4 | `offer` | Posts barter proposal `(give_cid, give_qty, want_cid, want_qty, target_id)`; cleared in `_clear_market_energy`. Used by AI. | `sim.py:2439-2587`, `decide_energy.py:1129-1135` |
| 5 | `accept` | Treated identically to `offer` in `_clear_market_energy` (requires `give_cid`, else ignored). Not used by `choose_body`. | `sim.py:2477` |
| 6 | `store` | `health += 0.003` (same as `rest`; does not store items). Not used by `choose_body`. | `sim.py:2807-2808` |
| 7 | `consume` | Calls `_consume_body` (assimilates CHNOPS into body + releases reaction energy/heat). Used by AI. | `sim.py:2001-2002`, `decide_energy.py:1054-1087` |
| 8 | `invest` | Pays `2 * base_metab`, runs 2x `_learn_prop` on held `cid`. Not used by `choose_body`. | `sim.py:1932-1946,2802-2806` |
| 9 | `explore` | In body mode, calls `_consume_body` on lowest `cid` in cargo (`qty <= 8`). **Does not explore terrain or discover reactions.** Not used by `choose_body`. | `sim.py:1679-1683` |
| 10 | `seize` | Combat (`violence.seize`) against same-cell victim. Not used by `choose_body` (`violent_deaths=0` in 400 ticks). | `sim.py:2770-2788` |
| 11 | `imitate` | Knowledge/episode transfer from richer same-cell agent. Not used by `choose_body`. | `sim.py:191-223` |
| 12 | `rest` | `health += 0.003`. Default fallback in `player_rules`; not used by `choose_body`. | `sim.py:2807-2808` |
| 13 | `mate` | **Complete no-op.** Body births are automatic fission at `body >= 2 * body_birth`. | `sim.py:2358,2377-2381` |
| 14 | `tell` | Knowledge transfer to random same-cell agent. Not used by `choose_body`. | `sim.py:191-223` |

**Summary:** Only **4** of 15 actions (`move`, `harvest`, `offer`, `consume`) are actively used by AI in body mode; **6** (`idle`, `mate`, unindexed `react`, `accept` without `give_cid`) are no-ops or redundant; `store` is an alias for `rest`; `explore` is a cargo-consume alias.

---

## 4. Alive vs Inert (First 10 Minutes of Play)

### Alive & Visible
- **Agent ecosystem:** Agents move between cells, harvest biomass/elements/waste, trade via barter (`630` trades in 400 ticks), assimilate CHNOPS, reproduce by fission (`1081` births, `max_gen=5` in 400 ticks), and starve (`480` deaths).
- **Primary production:** `eco.bio[:, 0]` grows dynamically from `0.0 -> 2.60e6` over 24 ticks using `eco.stock` + `sunlight`, emits `O2`, and decays via `weathering_retention`.
- **Player local chemistry:** `matter_deposit`, `matter_pickup`, and `voxel_react` modify `MatterLayer`, `inv`, and `cell_temp_offsets` with exact conservation.

### Inert / Static
- **Weather, seasons, day/night:** `terrain["temperature_K"]` and `terrain["insol"]` have **`0.0` change** after 24 ticks (1 full day). There is no rain, wind, cloud cover, or diurnal/seasonal cycle.
- **Chemical reaction discovery:** `sim.reactions` is empty (`0` reactions in seed 1); `body_recipes` has `1` entry.
- **Combat & social actions:** `violent_deaths = 0` over 400 ticks; `seize`, `tell`, `imitate`, `invest`, `mate` never fire autonomously.
- **Chunk `rock` props & local actor motion:** `rock` props in `reconstruct_chunk` (`godot_bridge.py:763-774`) are purely visual (no mass, no `cid`, no mining delta). NPC `actors` in a chunk (`godot_bridge.py:797-802`) get static `(lx, ly)` from `mix_seed(seed, "actor", aid)` and do not move within the 16x16 chunk.

---

## 5. Constructivism Check

### Mechanistic (Component-Based)
- **Organism bodies (`body.py`, `sim.py`):** Elemental CHNOPS vectors, limiting-element functionality $\phi = \min(\text{body}/\text{birth})$, metabolic cost from work, fission at `2 * body_birth`.
- **Chemistry (`chem.py`, `matter_effects.py`):** Molecular graphs, immutable formation energies, property-to-effect weights (`move`, `carry`, `store`, `harvest`, `defend`, `react`), Arrhenius weathering retention.
- **Producers (`producers.py`):** Stoichiometric fixation (`CO2 + H2O + N2` + catalytic `N/P/S`) bounded by solar work budget, emitting `O2`.
- **Reverse TRPG (`godot_bridge.py:578-674`):** `x/128 # y` stats strictly read-only from physical SI state and genome.

### Hardcoded Types / Labels / Non-Mechanistic Shortcuts
1. **`sim.food_cid` / `eco.bio[C, 2]` (`sim.py:369-404`, `contracts.py:231`, `producers.py:416-425`):** Pre-selects a single winning "staple food" compound at worldgen and binds all primary production (`bio[:, 0]`) to it; slot 1 ("grazer") is explicitly zeroed out and recycled.
2. **Chunk prop kinds (`godot_bridge.py:745-792`):** Hardcoded `kind` strings (`"flora"`, `"rock"`, `"waste_drop"`, `"player_drop"`). `rock` has no compound `cid` or mass link to `eco.stock`/`MatterLayer`.
3. **Visual-only `harvest_flora` delta (`godot_bridge.py:814-822`):** Decrements local `prop["qty"]` in `delta_journal` without debiting `sim.eco.bio` or adding to player `inv`.
4. **Static `ZONE_NAMES` (11) & `BIOME_NAMES` (7) (`terrain.py:25-34`, `planet.py:37`):** Display-only labels, but `reconstruct_chunk` uses `flora`/`rock` counts heuristically (`_chunk_prop_counts`) rather than from actual cell compound pools.
5. **Single `body_recipes` (`1`) & empty `sim.reactions` (`0`):** No emergent multi-step crafting, combustion/cooking, or structural assembly in `Sim` steps.

---

## 6. Top 10 Sim-Side Blockers for a Playable/Sellable Game (Ranked)

1. **Crash in `_body_births` with `ModifiersLayer`/`MatterLayer` (`sim.py:2364`, `layers.py:34`)**
   - *Blocker:* `TypeError: object of type 'int' has no len()` kills the server at `tick=67` (first birth) in standard `WorldSession.create(..., flags="matter_effects,modifiers")`.
   - *Physics-consistent fix:* Pass `np.array([x]), np.array([y])` in `work_for` (`sim.py:2364`) and support scalar/array inputs in `Layer.passable`.
2. **Dead/no-op player actions (`mate`, `explore`, `react`, `store`, `accept` in body mode)**
   - *Blocker:* 9–11 of 15 action IDs do nothing or alias `rest`/`consume`, leaving the player with only `move`, `harvest`, `consume`, `offer`.
   - *Physics-consistent fix:* Wire `react` to `chem.candidate_reactions` / `voxel_react` thermodynamics; wire `explore` to active local sensing/survey with energy cost; wire `store` to `MatterLayer.deposit` (leaving physical mass in cell); remove or unify `accept`/`mate` with `offer`/fission rules.
3. **4-tick `decide_period` vs `auto_step=True` desync (`sim.py:2616`, `godot_bridge.py:2033`)**
   - *Blocker:* Sending `action(..., auto_step=True)` on 3 out of 4 ticks does not execute the action, confusing player input.
   - *Physics-consistent fix:* Default Godot player actions to `until_turn=True` (or decouple player action execution cooldown from NPC `decide_period` while charging exact `1..4` ticks of basal metabolism).
4. **`player_autopilot=True` by default (`sim.py:3030`)**
   - *Blocker:* A new player who presses "Step" watches the AI play their character instead of controlling it.
   - *Physics-consistent fix:* Default `player_autopilot = False` when `godot_server.py` / `WorldSession` attaches a live client; expose explicit toggle.
5. **Static climate & zero weather/diurnal cycle (`terrain["temperature_K"]`, `terrain["insol"]`)**
   - *Blocker:* Temperature and sunlight never change over 24h; no day/night, weather, or thermal survival pressure.
   - *Physics-consistent fix:* Drive `insol` and `solar_factor` with planetary rotation (`tick % ticks_per_day`) and axial/orbital phase, updating `T_cell` via radiative balance (`sigma * T^4`).
6. **`harvest_flora` delta disconnected from `sim.eco.bio` (`godot_bridge.py:814-822`)**
   - *Blocker:* Harvesting a flora prop in a chunk only edits visual `delta_journal` without taking mass from `eco.bio` or giving items to the player.
   - *Physics-consistent fix:* Route chunk flora/drop interactions through `eco.harvest_bio` / `matter_pickup` so visual props and `Sim` conservation share one ledger.
7. **Hardcoded `rock` props with no matter/mass (`godot_bridge.py:763-774`)**
   - *Blocker:* Rocks in chunks are non-interactive decorative geometry, violating constructivism ("everything is matter").
   - *Physics-consistent fix:* Derive solid mineral props from `eco.stock` / `MatterLayer` compound pools (minerals/silicates) so mining them debits cell stock/matter.
8. **Zero autonomous reactions & 1 `body_recipe` (`sim.reactions = []`)**
   - *Blocker:* World chemistry is stagnant; agents never discover or run novel reactions (`0` reactions in seed 1).
   - *Physics-consistent fix:* Seed/allow exothermic & catalytic `chem.candidate_reactions` when `choose_body` evaluates held + local `MatterLayer` compounds.
9. **Zero violence / zero social dynamics in `choose_body` (`violent_deaths=0`)**
   - *Blocker:* All 100+ agents behave as peaceful solitary harvesters/traders; `seize`, `tell`, `imitate` never trigger.
   - *Physics-consistent fix:* Score `seize`, `tell`, and `imitate` in `choose_body` using the same expected-energy/information-value framework (`decide_energy.py`).
10. **Heavy `player` (102 KB) and `overworld` (196 KB) payloads + `35.8 ms/tick` step cost**
    - *Blocker:* `player` RPC re-serializes the full `chunk` + `compounds` catalog (102 KB) on every action; `step 10` takes `358 ms` (`~28 ticks/s` max), limiting real-time responsiveness.
    - *Physics-consistent fix:* Separate static `compounds` catalog from per-tick `player` delta updates; vectorize `_body_births` / `choose_body` hot paths.

---

## 7. What Is Solid and Must Not Be Touched

- **Mass & element conservation (`ledger()`):** `mass_drift = -6.1e-16`, `max_elem_rel_err = 7.4e-11` over 400 ticks — rock-solid floating-point precision.
- **Deterministic chunk SplitMix64 seeding (`reconstruct_chunk`):** Order-independent, reproducible terrain/props from `(world_seed, chem_hash, cx, cy)`.
- **Reverse-TRPG derivation (`derive_agent_stats`):** Cleanly read-only SI + `x/128 # y` readout with zero write-back into physics.
- **CHNOPS body & producer stoichiometry (`body.py`, `producers.py`):** True elemental accounting, limiting-element $\phi$, and O2-emitting primary production.
- **Local `MatterLayer` + `voxel_react` thermodynamics (`godot_bridge.py:1501-1937`):** Proper atom escrow, formation $\Delta H$, and `cell_temp_offsets`.
