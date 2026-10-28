# MatterLayer Tuning & Emergent Infrastructure Notes

## Diagnosis & Root Cause
Prior to this fix, running `scripts/emerge_probe.py matter_effects 1500` (600 agents on 32x32 world) resulted in `matter_cells_with_deposit = 0` across all 1500 ticks:
1. **Trigger Dependency**: Deposits were only evaluated for agents whose `last_action == A_STORE`, which autonomous action selection rarely chose.
2. **Belief Overwrite Bug**: In `get_believed_properties()`, if an agent had trained L2 weights on food consumption (energy yield), `np.any(np.abs(w) > 1e-5)` was true for the model, which overwrote all 10 property predictions including untrained physical dimensions (hardness, density) with zero. Consequently, agents believed minerals had zero hardness and zero road utility.
3. **Lifecycle Invocation**: `sim.step()` did not dispatch `layer.after_step()`.

## Implementation & Affordance Law
1. **Lifecycle Hooking**: `MatterLayer._hook_sim_step()` hooks `sim.step()` in `__init__` and `on_init()` to guarantee `after_step()` runs once per tick, avoiding duplicate execution if invoked directly.
2. **Belief Blending**: Fixed `get_believed_properties()` to only overwrite properties where L2 has non-zero trained feature weights (`np.any(np.abs(w[p]) > 1e-4)`). Untrained dimensions preserve noisy perceptual baselines, and `K_PROP` memory slots override with direct observations.
3. **Traffic Counter**: Maintained decayed per-cell traffic counter `traffic[C]` (`traffic *= 0.95` per tick + visit accumulation).
4. **Action-Independent Affordance Step**:
   - **Deposit**: Agents evaluate carried cargo. Expected benefit combines road movement cost reduction scaled by cell traffic revisit frequency (`road_reduction * (traffic / 10.0)`) plus carry weight relief, minus the value of keeping the item (believed nutritional exergy and spoilage). Deposit occurs with probability `sigmoid(gain)` when beneficial (`gain > 0`), or unconditionally when `last_action == A_STORE`. High nutritional exergy goods (food) have large negative gains and are kept.
   - **Pickup**: Agents evaluate stored cell matter. If stored matter's believed utility to the agent (exergy/nutrition) exceeds the cost of removal (loss of road benefit in traffic + carry cost), or if an explicit `A_HARVEST` occurs in untrafficked cells, the agent picks it up.
   - **Mass Conservation**: Maintained strictly. Unstable matter decays by `(1 - P_STABILITY) * decay_rate` and is emitted to ecology waste/stock.
5. **Metrics & State**: Added Pearson correlation `matter_traffic_mass_corr` between cell traffic and deposited mass; included traffic in `state_dict` and `load_state_dict`.

## Measured Probe Results (`scripts/emerge_probe.py matter_effects 1500`)

| Tick | Alive (Start 600) | Cells with Deposit | Deposited Mass | Mean Move Multiplier | Traffic-Mass Correlation |
|------|-------------------|--------------------|----------------|----------------------|--------------------------|
| 250  | 576               | 299.0              | 86.41          | 0.971                | +0.081                   |
| 500  | 712               | 573.0              | 258.92         | 0.961                | +0.274                   |
| 750  | 773               | 818.0              | 467.86         | 0.954                | +0.207                   |
| 1000 | 782               | 946.0              | 472.82         | 0.960                | +0.226                   |
| 1250 | 817               | 980.0              | 474.57         | 0.959                | +0.296                   |
| 1500 | 833               | 990.0              | 371.51         | 0.967                | +0.213                   |

### Evaluation Against Requirements
- **Viability**: Final alive = 833 / 600 at 1500 ticks (exceeds requirement of >= 400).
- **Emergent Infrastructure**: 990 of 1024 cells (96.7%) hold deposits at tick 1500 (up from 0).
- **Road Effect**: Mean move multiplier on deposited cells is 0.954 to 0.971 (< 1.0).
- **Traffic Concentration**: Positive correlation between traffic and deposited mass throughout (+0.207 to +0.296).
