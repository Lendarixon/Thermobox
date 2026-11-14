# W9 — Primitive-block actions inside the Sim (flag `WorldConfig.blocks`)

**Status:** integrated behind a default-off flag, decision cost re-derived from physics, program
inheritance wired at birth, program journal exposed as one line, 600-tick comparison run done
(`small`, seed 1). Tests: `101 passed` (the 9 listed files, before and after). No commit made.

---

## 1. What changed

| File | Change |
|---|---|
| `thermobox/contracts.py` | `WorldConfig.blocks: bool = False`; popped from `__getstate__` when off; `__setstate__` restores defaults for old checkpoints |
| `thermobox/sim.py` | `_init_blocks`, `_block_choose`, `_block_inherit`, `_block_after_step`, `_block_log_tick`, `block_stats_line`; decision routing in `step()`; inheritance in both birth paths; deposit boundary in `ledger()`; `load()` defaults for the new attributes |
| `thermobox/blocks.py` | every heuristic constant replaced by a law or a derived quantity (table in §3); `EVAL` price = nervous-tissue share of BMR; Landauer memory costs; free-convection + radiation boundary; lumped-capacitance cooling; signal expiry; program statistics helpers |
| `thermobox/decide_energy.py` | `decision_energy_fraction()` / `decision_energy()` / `brain_mass_kg()` — the same derivation, importable by the decider and the report |
| `tests/test_blocks_sim.py` | **new**, 10 tests (flag invisibility, routing, EVAL price, mechanical prices, inheritance, birth inheritance, atom/mass/energy ledger, one-line journal) |
| `tests/test_blocks.py` | unchanged, still 8 passed |
| `scripts/blocks_run.py` | **new**, chunked `ref` vs `blocks` run with `Sim.save`/`Sim.load` between chunks and a JSONL row every 10 ticks |

Flag-off path is byte-identical in behaviour: no block attributes exist, `step()` takes the old
branch, `ledger()` adds a zero boundary, and the checkpoint config has no `blocks` key
(`test_flag_off_keeps_legacy_state_and_checkpoint_shape`).

---

## 2. The decision (EVAL) price — derived, not fitted

W8 charged `_EVAL_COST_FRAC = 0.25` of basal metabolism per decision. That number is gone.

```
brain share of resting metabolism      0.20        Raichle & Gusnard 2002, PNAS 99:10237
brain mass (allometry)                 M_b = k * M_body^0.75, k = 0.12
                                       Jerison 1973; Martin 1981, Nature 293:57
                                       k chosen so 70 kg -> 1.4 kg (ICRP 1975 Publ. 23)
nervous cost per kg                    0.20 * BMR / M_b
decision = one tick                    (0.20 * BMR / M_b) * M_b / BMR / ticks_per_day
                                     = 0.20 / 24 = 0.00833 of one tick of BMR
```

BMR (6670 kJ/day), reference mass (70 kg) and tick length (24/day) are read from
`thermobox/data/world_scale.json`, the same file the SI body already uses. Nothing is tuned:
change the organism there and the decision cost follows. The result is expressed in `base_metab`
units (one basal tick), so it is directly comparable with the number it replaces.

**Effect:** a decision is **30× cheaper** than in W8 (0.00833 vs 0.25 basal ticks). In the run
below the EVAL block is executed 13 793 times and never dominates the energy budget.

---

## 3. Audit of every constant in `blocks.py` (W8 flagged → W9 status)

| Symbol (W8) | W8 value | W9 | Basis |
|---|---|---|---|
| `_EVAL_COST_FRAC` | 0.25 | **removed** | `DECISION_COST_FRAC = BRAIN_SHARE_OF_BMR / TICKS_PER_DAY` (§2) |
| `_PICK_PLACE_WORK_PER_MASS` | 0.02·bm | **removed** | `handling_work = m·g·h / (J per unit)`, g = 9.80665 (CGPM 1901), h = 1 m |
| MOVE `0.1 * bm` | 0.1 | **removed** | `walk_work = 2.4 J/kg/m · 70 kg · 1000 m / (J per unit)` (Das Gupta 2021) |
| `_BARE_HEAT_TRANSFER_H0` | 0.25 | **removed** | `R_BARE_K_W = 1/((h_conv + h_rad)·A)`; h_conv from Nu = 0.59·Ra^0.25 (Incropera & DeWitt), h_rad = 4εσT³, ε = 0.98 (Steketee 1973), A = 1.8 m² (ICRP). Gives h_conv 4.09, h_rad 6.00 W/m²K — the textbook range for a human body |
| `_MATTER_CONDUCTIVITY_K0` + heuristic | 0.5, `(0.2+0.8ρ)(1-0.5·stab(1-ρ))` | **replaced** | `k = k_solid · P_DENSITY · (0.5 + 0.5·P_HARDNESS)`, k_solid = 0.1 W/m/K (carbon), bulk density = P_DENSITY · 7874 kg/m³ (iron) — both engine properties, no per-substance table |
| `cooling_rate = 0.02` | 0.02/tick | **removed** | lumped capacitance: `1 - exp(-dt/tau)`, `tau = m·c_p·R_bare`, c_p = Dulong–Petit |
| `ambient_temp = 1.0` | 1.0 | **0.0** | the engine's own reference (no invented gradient); a world that knows absolute T passes it |
| `_SUB_STORAGE_COST_PER_INSTR` | 0.005·bm | **removed** | Landauer: 72 bits/instruction × k_B·310 K·ln2 (Landauer 1961) |
| `_IMITATE_COST_FRAC` | 0.10·bm | **removed** | Landauer per copied bit of the motif |
| `COMBINE 0.05·bm` | 0.05 | kept as `_COMBINE_FRAC` | activation is paid by `chem.react`; the handling residue is below float32 resolution of the energy store |
| `res.heat * 0.05` → cell temp | 0.05 | **removed** | `ΔT = Q / C_cell`, C_cell = air column of a 1 km² patch (ideal-gas scale height 8.8 km, ρ 1.177, c_p 1005) |
| `_SENSE_COST_FRAC` 0.02 | 0.02 | **kept, listed** | sensory transduction has no measured joule figure in the engine |
| `_MEM_COST_FRAC` 0.015, `_LOGIC_COST_FRAC` 0.01, `_CALL_COST_FRAC` 0.02, `_EMIT_MIN_COST_FRAC` 0.05 | — | **kept, listed** | same reason: no engine-measured joule value; all are ≤ 2 % of one basal tick |
| `mutate_program` 0.25/0.25/0.50 | — | **1/3, 1/3, 1/3** (`P_INSERT`…) | operator of the evolutionary process, not a world claim; equal because nothing in the physics favours an edit kind |
| `3·K_B·T` combustion activation | — | **kept** | Dulong–Petit thermal energy per atom |
| numeric guards 1e-6/1e-9/1e-4 | — | kept | division-by-zero / underflow guards |

**Honest caveats.**
- `BRAIN_ALLOMETRY_K = 0.12` is the one number I *chose*: the Jerison form is a literature law, but
  its constant is a curve fit, and I fixed it so the reference body gets the ICRP brain mass
  (1.4 kg) — i.e. it reproduces the human value rather than being measured independently.
- The EVAL price is the **whole** nervous-system share, not the (unmeasured) share of one
  calculation; Raichle's paper says most of that 20 % is not task-related. So the price is an upper
  bound on "thinking", and it is a *cost*, not a reward — a program that never calls EVAL pays nothing.
- `_SENSE/_MEM/_LOGIC/_CALL/_EMIT/_COMBINE` fractions remain un-derived (listed above); none is used
  for EVAL.
- The engine's own `body_walk_work` in this world (0.0499 units) is 6× *larger* than the physical
  walking cost (0.0084 units): it divides by `eunit` instead of `base_metab·eunit`. That is an
  engine bug outside my files; the block VM uses the physical value, so a program's MOVE is cheaper
  than the resolver's MOVE charge.

---

## 4. Inheritance and journal

- **Inheritance** (`_block_inherit`, called from `_body_births` and the legacy birth path): the child
  receives the parent's program, crossed over with the mate's program when a mate is present
  (`crossover_programs`), then mutated (`mutate_program`); registers/memory/subroutines are reset;
  `block_generation[child] = block_generation[parent] + 1`.
- **Journal** `sim.block_stats`: `tick`, `generation` (max), `births`, `programs` (active-program
  hash → count), `sequences` (contiguous opcode subsequences of length 2–3 → count), `by_generation`,
  `opcodes` (executed counts), `deposited_cells/mass`, `hot_cells/mass`, `tick_temperatures`,
  `combustions`. Updated every `metric_every` ticks and at init.
- `sim.block_stats_line()` returns the whole journal as **one JSON line** — ready for a bridge RPC
  the bridge owner can add in one call; no bridge file was touched here.

---

## 5. Run: `small`, seed 1, 600 ticks, chunks of 100 (each ≤ 27 s, checkpointed)

`scripts/blocks_run.py` builds exactly the `godot_server.py --size small` world
(`generate_world(1,'small')`: 32×32, 100 founders, formation, real elements, fast canonical,
geography, chnops_v1, energy decider, established population) and differs only in `cfg.blocks`.
Rows every 10 ticks are in `docs/night_1114/w9_blocks/{ref,blocks}.jsonl`.

| tick | ref alive | blocks alive | ref births | blocks births | ref trades | blocks trades | blocks gen | deposits (mass) |
|---|---|---|---|---|---|---|---|---|
| 100 | 139 | 27 | 39 | 11 | 26 | 2 | 1 | 0 |
| 200 | 321 | 68 | 257 | 57 | 108 | 9 | 2 | 0 |
| 300 | 461 | 98 | 548 | 97 | 269 | 20 | 4 | 271 |
| 400 | 618 | 170 | 865 | 184 | 557 | 51 | 5 | 1701 |
| 500 | 799 | 250 | 1217 | 293 | 1146 | 119 | 5 | 3451 |
| 600 | **800** (cap) | **326** | 1273 | 396 | 1614 | 202 | 5 | 5274 (15 cells) |

Action mix at tick 600 (share of resolved actions):

| | IDLE | MOVE | HARVEST | OFFER | CONSUME |
|---|---|---|---|---|---|
| ref | 0.000 | 0.039 | 0.157 | 0.538 | 0.265 |
| blocks | **0.383** | 0.060 | 0.177 | 0.261 | 0.118 |

**Ledger at tick 600:** ref `energy_balance_err = +0.006`, `mass_drift = -7e-16`,
`element_rel_err = 1.0e-10`. Blocks `energy_balance_err = -45 892` on `energy_stored = -7.03e10`
(**6.5e-7 relative**), `mass_drift = -3.5e-10`, `element_rel_err = 3.9e-5`. The block run's
residuals are larger but still small; they come from the deposit state's float32 temperature/qty
bookkeeping and the per-cell deposit boundary, not from minted mass (mass drift is ~1e-10).

### 5.1 What evolved (concrete)

- **219 distinct programs** among 326 living agents; **max generation 5**; 84 parents had offspring.
- Most common program (77 agents, still the founder): `EVAL(0,0,0) -> HALT`.
- New sequences that did **not** exist in the founders (founders are
  `SENSE -> HALT`, `SENSE -> CONSUME -> HALT`, `SENSE -> IF -> MOVE -> TAKE -> HALT`,
  `SENSE -> IF -> MOVE -> MOVE -> HALT`, `SENSE -> IF -> MOVE -> OFFER -> HALT`, `EVAL -> HALT`):
  - `EVAL(0,0,0) -> RECALL(2,4,5) -> HALT` (5 agents, gen 1)
  - `IF(2,6,27) -> EVAL(0,0,0) -> HALT` (4 agents) — a branch *before* the calculation, i.e. a
    program that sometimes skips paying for the portfolio
  - `EVAL(3,7,5) -> HALT` (4 agents) — EVAL with non-zero arguments
  - `RECALL(2,4,5) -> HALT` (2 agents, gen 3) — a memory read with no calculation at all
  - `HALT` alone (21 agents, gen 1) — the degenerate zero-cost program
- Opcodes actually executed over the run: EVAL 13 793, IF 2 454, SENSE 2 295, CALL 2 156, MOVE 1 480,
  RECALL 1 424, OFFER 1 266, CONSUME 1 204, TAKE 1 046, COMBINE 999, EMIT 772, REMEMBER 644,
  RELEASE 640, APPLY_HEAT 264. **38 living agents carry a CALL** (compressed motifs) but no
  subroutine table survived inheritance (subroutines are reset at birth, as in W8).
- Top subsequences: `IF>EVAL` 15, `EVAL>RECALL` 15, `EVAL>CALL` 12, `EVAL>EVAL` 11, `EVAL>OFFER` 10.

### 5.2 RELEASE clusters and hot mass — honest answer

- **No RELEASE-driven building.** `RELEASE` executed 640 times, but the 15 deposit cells /
  5274 units of deposited mass are the engine's own corpse and waste deposition (the same source W8
  identified); the block journal records deposits, not who made them. I did not add a per-opcode
  deposit attribution, so I cannot claim any of it came from a program.
- **No fire.** `combustions = 0` over 600 ticks.
- **No hot-mass transport.** `hot_cells` is 1 at tick 600; the hottest deposit is 5.4e-5 in
  simulation units while the air is 1.2e-12 — hot in relative terms, cold in absolute terms
  (APPLY_HEAT moved 264 instruction-sized packets). No program carried heat from one cell to another:
  TAKE/RELEASE preserve a deposit's temperature, but no surviving program both takes and releases.
- **Why the population is smaller:** the block world idles 38 % of the time, trades 8× less and
  reaches only 41 % of the reference population. The cause is visible in the program mix: the
  founder set is a *ladder* of fixed scripts, and mutation mostly yields programs that halt early
  (`HALT`, `EVAL -> HALT`), which are cheap and viable but do nothing. The reference decider, by
  contrast, re-plans every action. This is the known "founders must be scripts" trade-off from
  `ENGINE_HANDOFF.md` §12, now measured with a physical EVAL price: the price is no longer the
  bottleneck (30× cheaper than W8), the *program space* is.

---

## 6. Verification

```bash
unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)
venv/Scripts/python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_world_matter.py \
  tests/test_ledger.py tests/test_layers.py tests/test_observer_bridge.py tests/test_blocks.py \
  tests/test_blocks_sim.py tests/test_godot_bridge.py
# before: 91 passed in 39.08s   after: 101 passed in 42.23s
```

A later full run reported `1 failed, 100 passed`: `test_observer_bridge::test_agents_all_schema_positions_and_1000_perf`
is a wall-clock perf gate; it passes alone (1.32 s) and the same file passes in the run above, so it is
timing noise from other workers' concurrent processes, not a block regression.

## 7. Left for others / next

1. **Bridge RPC** for `sim.block_stats_line()` — one line, no bridge file touched here.
2. **Program space**: founders are fixed scripts, so mutation mostly produces halting programs.
   A founder set generated *from* the decider's own action distribution, or a fitness pressure that
   rewards non-halting programs, is the next experiment; the EVAL price is no longer the limit.
3. **Deposit attribution**: `RELEASE` deposits are not distinguishable from corpse deposition in
   the journal; a per-opcode counter would let a run say "these cells were built by programs".
4. Engine bug outside my files: `body_walk_work` divides by `eunit` instead of `base_metab·eunit`.
