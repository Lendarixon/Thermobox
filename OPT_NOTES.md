# G4/G5 optimization work

Scope: k_social.py, k_know.py, a standalone benchmark and focused tests.
The public layout and method names are unchanged. Development uses ti.cpu
only. Vulkan measurements are reserved for the lead through gpu_run.py.

Initial hypotheses (not measured speedups):
- G5 step rebuilds the same cell bins three times. Reuse bins inside a step;
  dead entries remain safe because every consumer checks alive. Expected gain:
  two bin-count/prefix/scatter passes and two host seed reads per tick.
- G5 barter recalculates four subjective values for each inventory-slot pair.
  Cache immutable per-pair values and invariant terms without changing search
  order, RNG streams, trade acceptance or rounding of transfers.
- G4 exchange scans the cell to rediscover each agent's bin position and scans
  all 32 memories three times. Use bin positions directly and rank candidates
  once, preserving fresh/confidence/slot ordering and minimum-ID arbitration.
- Preserve cell ownership for compound waste writes. Parallelizing these
  transactions without a separate ordered reduction would change behavior.

Validation and measured results will be added below. CPU timings do not prove
the requested Vulkan targets (G5 <=25 ms, G4 <=8 ms at 200000 live agents).

Environment: the project venv launcher returns exit 103 (No Python at its
configured base interpreter). Use the supplied codex-primary-runtime Python
with PYTHONPATH containing this repo and venv/Lib/site-packages. No installs.

## Round 2 (2026-10-28): deeper cuts, all behavior-preserving

G5 (gpu/k_social.py):
- Spoil decay LUT: new field spoil_decay[max_c] + k_spoil_table(dt) computes
  one exp per compound; k_spoil_all_fast / k_spoil_mask_fast multiply by the
  LUT. 200k*8 exps -> 256 exps + 200k*8 mults. Bit-identical: same f32 inputs
  to ti.exp. Used by spoil() (any dt) and step()/step_device() (dt=1.0).
  Hypothesis: spoil was the cheapest G5 phase already; gain is small but the
  exp is the most expensive op in that kernel on Vulkan.
- try_barter_pair: cache both 8-slot rows in locals (bit-identical: no writes
  before first trade); hoist genome TIME/RISK reads per pair; reuse the
  cached row totals for the gain check. Cuts per-pair global traffic from
  ~64 row scans to 16 local reads plus the L2-dot cache from round 1.
- Fused reset: k_reset_flags zeroes victim_claimed + agent_traded in one
  pass (was two full passes over n_cap per tick).
- ti.loop_config(block_dim=THERMOBOX_G5_BLOCK, default 128) on barter, seize,
  spoil, bin_count, bin_collect. Launch config only; no numeric change.
  Tune on Vulkan via env without code edits.

G4 (gpu/k_know.py):
- k_exchange_candidates_fast caches per-slot rec/conf/b_slot/b_prior in
  locals during the single ranking pass; the claim pass reuses them instead
  of recomputing eff/exp + best_slot per winner. Exact: no writes to m_*
  between the two passes. Removes up to 3 exps + 3 four-way scans per sender.
- ti.loop_config(block_dim=THERMOBOX_G4_BLOCK, default 128) on observe,
  compress, candidates (both paths), init, commit, fast path. No numeric
  change. Tune on Vulkan via env.
- Old-vs-new switch stays single: optimized flag (THERMOBOX_G4_OPT /
  THERMOBOX_G5_OPT, or build(..., optimized=...)); benchmark --mode
  reference|optimized|both compares them per phase.

Validation (Taichi CPU backend only; no Vulkan runs by this worker):
- tests/test_gpu_know.py: 16 passed (incl. 3 new opt-vs-ref equivalence
  tests: exchange default, exchange fixed trust/lie, observe+compress).
- tests/test_gpu_social.py: 8 passed (incl. 2 new: spoil LUT vs exp at
  dt=5.0/0.37 full+masked, full step opt-vs-ref over 2 ticks).
- tests/test_gpu_verify_g4.py + test_gpu_verify_g5.py: all passed.
- gpu/bench_g4_g5.py smoke at THERMOBOX_BENCH_N=2000, CPU: G5 total
  1.10 ms -> 0.66 ms; G4 total 0.72 ms -> 0.63 ms (exchange 0.38 -> 0.31).
  CPU ratios do NOT prove the Vulkan targets (G5 <= 25 ms, G4 <= 8 ms at
  200k); the lead measures those via scripts/gpu_run.py.

Run:
  PYTHONPATH=<repo>;<repo>/venv/Lib/site-packages python312 -m pytest -q \
    tests/test_gpu_know.py tests/test_gpu_social.py
  THERMOBOX_BENCH_N=200000 python312 gpu/bench_g4_g5.py --breakdown \
    (CPU only; Vulkan only when started by scripts/gpu_run.py with
    THERMOBOX_GPU=1, which the script itself enforces)
