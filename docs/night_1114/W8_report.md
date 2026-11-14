# W8 Report — Physical Block Action VM & Chemistry-Consistent Building

**Status:** Complete (standalone module, tests, toy run, audit, and `Sim` integration plan). `sim.py`, `decide_energy.py`, and `contracts.py` were not modified.

---

## 1. Deliverables & Verification

| File | Purpose | Status |
|---|---|---|
| `thermobox/blocks.py` | Batch numpy `BlockVM`, 16 opcodes with physical energy costs, `MatterDepositState`, Fourier's Law insulation, `matter_effects("defend")` shelter multiplier, combustion/cooling, founder programs, mutation/crossover/imitation/compression | Implemented |
| `tests/test_blocks.py` | Unit tests for mass/energy conservation, determinism, `EVAL` cost > 0, Fourier insulation, shelter defense, imitation, compression, and `eval_body` vs `choose_body` TVD | `8 passed in 0.56s` |
| `scripts/blocks_toy.py` | Standalone `BlockSim(Sim)` toy run (100-tick founder divergence + 600-tick evolutionary run) | Executed & collected |

Test command:
```bash
unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)
venv/Scripts/python.exe -m pytest -q tests/test_blocks.py
# -> 8 passed in 0.56s
```

### Toy Run Fixes Applied in `scripts/blocks_toy.py`
1. **Routing fix:** `Sim.step()` (`thermobox/sim.py:2632`) dispatches `cfg.decider == "energy"` directly to `thermobox.decide_energy.choose`, bypassing `Sim._choose()`. `scripts/blocks_toy.py` now temporarily monkeypatches `decide_energy.choose` to `BlockSim._choose` inside `step_with_blocks()` (restored in `finally:`).
2. **Survival config:** Bare `16x16` worlds with `established_population=False, geography=False` went extinct before tick 100 (`ref_alive=0`). Enabling `established_population=True, geography=True, chem_canonical="fast"` keeps the population alive and reproducing.

---

## 2. Toy Run Journal (`scripts/blocks_toy.py --ticks 600`)

### 2.1 Founder vs `choose_body` (100 ticks, `seed=7`)
- **TVD:** `0.2357`
- **Alive @ 100:** `ref_alive=53`, `blk_alive=30`
- **`ref_counts[0..7]`:** `[0, 67, 305, 0, 107, 0, 0, 395]`
- **`blk_counts[0..7]`:** `[0, 90, 406, 0, 3, 0, 0, 251]`

### 2.2 Evolutionary Run (600 ticks, `seed=42`, `n_agents=48`)
- **Alive @ 600:** `5` | **Total births:** `2`
- **Block calls:** `EVAL=830`, `RELEASE=0`, `APPLY_HEAT=0`, `COMBINE=2`, `EMIT=0`, `IMITATE=0`, `Compressions=0`
- **Matter / Thermal:** `Deposited cells (proto-buildings)=14`, `Total deposited mass=1036.87`, `Sample heat_loss ratio=0.778`, `Hot takes=0`, `Hot cells peak=1`, `Combustions fired=0`
- **Surviving programs (all 5 novel variants built around `EVAL`):**
  - `[NOVEL] 27aa90da0be130a3 (n=1): EVAL(0,0,0) -> HALT`
  - `[NOVEL] 5eb8a8c2c23ee465 (n=1): EVAL(0,0,0) -> HALT`
  - `[NOVEL] a8bc12c3a9e64eef (n=1): EVAL(0,0,0)`
  - `[NOVEL] c09e6899a6479716 (n=1): SENSE(1,0,31) -> EVAL(0,0,0) -> HALT`
  - `[NOVEL] f20ddc9e4ecfb863 (n=1): EVAL(0,0,0) -> EVAL(7,4,21)`

### 2.3 Honest Diagnosis: Why No Emergent `RELEASE` / Fire / Imitation / Compression Appeared
1. **`EVAL` surcharge suppresses survival and births:** `_EVAL_COST_FRAC = 0.25` charges `0.25 * base_metab` on every decision tick on top of the chosen action's cost, dropping 100-tick survival from `53` (`ref`) to `30` (`blk`) and yielding only `2` births in 600 ticks. With only 2 births, newborn mutation barely explored the opcode space.
2. **Naive non-`EVAL` founders starve:** `harvest`, `move`, `consume`, `offer`, `idle` are fixed short scripts (e.g. `consume` does not harvest when empty; `harvest` does not consume when hungry), so agents initialized without `EVAL` died out, leaving only `EVAL`-centric programs.
3. **Proto-building mass came from `MatterLayer` mortality, not `RELEASE`:** The `14` deposited cells (`1036.87` mass, `0.778` Fourier heat-loss ratio) came from `MatterLayer` corpse/waste deposition rather than agent `RELEASE` instructions (`RELEASE=0`).
4. **Compression requires repeated motifs:** Surviving programs were 1–3 instructions long around `EVAL`, so `compress_repeated_motifs(..., motif_len=2)` had no repeated 2-op motifs to compress.

---

## 3. Audit of `thermobox/blocks.py` Against NO-HARDCODING Rule

Per `docs/night_1114/TEAM_BRIEF.md`, every constant, default, clamp, and fallback in `thermobox/blocks.py` is listed below:

| Symbol / Expression | Lines | Value | Source / Audit Status |
|---|---|---|---|
| `K_B` | 57 | `1.0` | Imported from `thermobox.physics.thermo` (reduced Boltzmann constant). **OK.** |
| `_DULONG_PETIT_PER_ATOM` | 63 | `3.0 * K_B` | Dulong-Petit law ($3 k_B$ per atom). **OK (physical law).** |
| `block_energy_cost` `MOVE` | 169 | `0.1 * bm * move_mult` | Mirrors `sim.py` / `decide_energy.py` `_MOVE_WORK = 0.1`. **OK (engine parity).** |
| `_BARE_HEAT_TRANSFER_H0` | 65 | `0.25` | **Suspect:** Chosen reduced-unit boundary heat transfer coefficient $h_0$. Should be derived from cell atmosphere/radiation/wind in `Sim`. |
| `_MATTER_CONDUCTIVITY_K0` & `k_th` formula | 67, 236, 239 | `0.5`, `(0.2+0.8*rho)*(1-0.5*stab*(1-rho))`, `1-0.25*coh` | **Suspect:** Heuristic conductivity scaling from `P_DENSITY`/`P_STABILITY`/cohesion. Fourier's Law `Q_dot = dT / (R_0 + sum L_k/(k_th*A))` is physical; `k_th` coefficients are heuristic. |
| `_SENSE_COST_FRAC`, `_PICK_PLACE_WORK_PER_MASS`, `_MEM_COST_FRAC`, `_LOGIC_COST_FRAC`, `_CALL_COST_FRAC`, `_SUB_STORAGE_COST_PER_INSTR`, `_EVAL_COST_FRAC`, `_EMIT_MIN_COST_FRAC`, `_IMITATE_COST_FRAC` | 69–82 | `0.02`, `0.02`, `0.015`, `0.01`, `0.02`, `0.005`, `0.25`, `0.05`, `0.10` | **Suspect:** Chosen fractions of `base_metab` (not yet derived from Landauer limit / ATP hydrolysis / mechanical work). Note `_EVAL_COST_FRAC = 0.25` is high enough to depress survival in 600-tick runs. |
| `APPLY_HEAT` step/cap/floor | 173, 878, 886, 900 | `0.1` per arg `b`, `0.05` min, `0.5 * energy` cap | **Suspect:** Arbitrary quantization/cap on energy transferred per instruction. |
| `COMBINE` cost & cell heat | 176, 934 | `0.05 * bm`, `res.heat * 0.05` | **Suspect:** `0.05 * bm` handling fee and `0.05` heat-to-cell-temp proxy (should divide by cell heat capacity). |
| `MatterDepositState` defaults & combustion | 267, 400, 423 | `ambient_temp=1.0`, `cooling_rate=0.02`, `t_mean * K_B * 3.0 < rxn.barrier` | **Suspect:** `ambient_temp` and `cooling_rate` should come from cell environment/Fourier flux; `3.0 * K_B * T` is Dulong-Petit thermal energy proxy. |
| `mutate_program` rates | 1018–1020 | `p_insert=0.25`, `p_delete=0.25`, `p_replace=0.50` | **Heuristic** operator weights (evolutionary hyperparameter). |
| Numerical guards | 163, 216, 232, 240, 340, 436 | `1e-6`, `1e-4`, `0.05` density floor, `1e-9` rem floor | Division-by-zero / float32 underflow guards. |

---

## 4. Exact Integration Plan into `Sim` (Next Wave)

No existing engine files were edited in W8. To integrate `blocks.py` behind a default-off feature flag:

1. **`thermobox/contracts.py`**:
   - Around line 72 (`WorldConfig`): add `blocks: bool = False`.
   - In `WorldConfig.__getstate__` (lines 78–87): pop `"blocks"` when `False` to preserve legacy checkpoint compatibility.

2. **`thermobox/sim.py`**:
   - **`Sim.__init__`:** When `getattr(self.cfg, "blocks", False)` is `True`:
     - Ensure `MatterLayer` is attached (or create `MatterDepositState(self.eco.n_cells, self.cfg.max_agents, matter_layer=getattr(self, "matter_layer", None))`).
     - Initialize `self.block_vm = BlockVM()` and `self.block_state = BlockAgentState.create(self.cfg.max_agents, default_program=build_founder_programs()["eval_body"])`.
   - **`Sim._choose(self, idx)` (line 1420) & `Sim.step()` (lines 2632–2636):**
     - In `Sim.step()` at line 2632, check `if getattr(self.cfg, "blocks", False):` before `decider == "energy"` and call `actions = self.block_vm.run_batch(self, self.block_state, self.matter_state, autonomous, eval_fn=choose_body)` (or `choose` when `body` not in `self.a`).
   - **`Sim.step()` post-step / lifecycle:**
     - Call `self.block_state.ensure_capacity(len(self.a["alive"]))` and `self.matter_state.ensure_agent_capacity(len(self.a["alive"]))`.
     - For newborns (`self.a["born"][alive] == self.tick`), inherit parent/mate program via `crossover_programs` + `mutate_program`.
     - Call `self.matter_state.step_combustion_and_cooling(self.chem, self.rng)`.
     - Wire `self.matter_state.cell_heat_loss(cell, body_temp, surface_area, self.chem)` into `Sim._body_boundary_step()` (called at `sim.py:2602`).
