# HANDOFF
**Начинать отсюда: [docs/NEXT_AGENT_PLAN.md](docs/NEXT_AGENT_PLAN.md) (план по порядку), затем [docs/ENGINE_HANDOFF.md](docs/ENGINE_HANDOFF.md) (цель проекта от владельца, что есть и чего нет, состояние кода на 30.10 ~15:10).**
**New agent: read docs/START_HERE.md first** (entry point: how to run, reading order, state, prioritized tasks, rules). Older dated sections below.

## 2026-10-30 night run p8h (lead Claude Opus 5.5; plan and journal: docs/PLAN_PLAYABLE_8H.md; morning report: docs/MORNING_REPORT_2026-10-30.md)
- DEFAULT GAME WORLD (play.py, no flags) is now the consistent world: worldgen.generate_world -> planet generator
  (planet_gen.py: star flux/albedo/greenhouse/tilt -> temperature; solvent H2O and life basis C chosen from data;
  continuous zones, Earth names only as labels), SI units (data/world_scale.json: 1 km cells, 1 tick = 1 h,
  parcel = moles of C in ICRP reference man), surface reservoirs (rock end-members + water + air, data/surface_reservoirs.json),
  formation thermodynamics (per-event activation, finite oxidant from cell stock), producers (producers.py: photon-limited,
  food derived by chemistry search: C2H6O in SI worlds), CHNOPS bodies (body.py, body_fast.py; docs/BODY_DESIGN.md),
  established population with one real intake memory, founders = declared initial condition (FOUNDERS in worldgen),
  physical capacity reported in cfg.capacity_info. `play.py --legacy` = old world (hashes unchanged).
- Gates: scripts/accept.py (fast 124/0, hash match), scripts/energy_hash.py (434939632baa13b3/20730d4f33874240/dc20c557f783bbc0),
  formation hash (281851e38babde78/1872164f5df9e237/35c5c17ba6d6605e), scripts/world_hash.py (default world, 60 ticks:
  38f65c5700cee7d2 / d76c74712654af7e), scripts/play_accept.py (default world through ui.game.Game).
- Trade: present without trade rules (~180-235 per 1000 ticks, 300 founders); ablations: uniform resources no change,
  single-element body ~35% fewer per agent-tick (not zero) -> reports/p8h_trade/SUMMARY.md.
- Final state (09:05): default size small (32x32 km, 100 founders), 14-18 ticks/s through the game; play_accept
  5 seeds x 2000 ticks: 101/101 alive throughout (population floor added), trades 523-683 per seed; body free energy
  capped by fat capacity; first-order body turnover; capability value of the limiting element in choose_body.
  Default-world gate (small, 60 ticks): 3c387bfa7b567c15 / 33a0b3ecafb367c3.
- Open: body H/O plateau below birth level (~0.7/0.83, phi < 1); medium ~8 ticks/s; action scales still in parcels
  (carry ~10-14 parcels = hundreds of kg in SI); CHNOPS organisms practically never reproduce in a session;
  fitted factors in planet_gen and the Weibull ageing shape; reservoir atoms at H=0 reference; founders' memory
  chosen from the true best route (declared initial condition); OpenCode workers ignore isolated copies (write into
  the main repo) - use Codex for isolated work or run one OpenCode worker at a time.

# HANDOFF (updated 13:10)
State: everything committed locally (no push). 521 tests pass (1 xfail by design). Read MORNING_REPORT.md first.
Run: `venv\Scripts\python.exe play.py` (baseline, layers OFF). Layers opt-in: `--flags geography,sexes,...` (play.py and headless.py).
Do NOT enable all layers together (collapse 700->73 at t250); geography+matter also collapses. Layers individually viable.
Next steps: (1) diagnose combo collapse via headless pair runs (reports/gate/*) (2) food/metabolism balance (early extinction fixed; starvation still ~87% of deaths at the population cap — see DESIGN_NOTES_BALANCE.md) (3) trust filter for incoming info + jit lie logging (4) Menger on more seeds (5) LOD for millions of agents, then GPU.
Workers: Codex good but costly (hit quota twice); Gemini direct: `agy --mode accept-edits --dangerously-skip-permissions --effort high --model gemini-3.8-flash-high -p "..."` (owner-approved, only inside Thermobox); emode Gemini circuit breaker blocks 20-45 min after failures; xkiro/kiro unusable; OpenCode has no shell.
Layer protocol: thermobox/layers.py; layer files thermobox/world_*.py; prompts in prompts/.


## Freeze 2026-10-28 ~23:15 (commit d596141)
Start with docs/STATE_FREEZE.md and docs/handoff/INDEX.md. Next tasks, in order: (1) move pool heat/take/put and learning into the common decider with the common energy reward (see STATE_FREEZE consistency caveat); (2) make formation mode feed agents (small checks: agents die), then align gpu/k_pool.py with it; (3) re-verify sections 03/04/06/08/10 of docs/handoff; (4) re-run Vulkan benches (gpu/bench_pool.py was reverted to the CPU backend; gpu_sim bench uses gpu_run.py); (5) buildings as durable lumps, heat capacity from composition (Package 3 in POOL_OPTIONS.md).

## 2026-10-29 plan waves 0-2 (docs/PLAN_WORKERS.md), lead Claude Opus 5.5
Done and committed (lead re-ran every check): A0 `scripts/accept.py` (fast/hash/viability; hash reference = STATE_FREEZE values); A1 pool/soil/planet/tribes as WorldConfig flags in the layer registry, broken flag raises; B1 `docs/CONVENTIONS.md` (475 numeric literals, 389 class C; decider 102/107 C); B2 ActionLogLayer + `reports/action_returns/seed1.md` (MEASURED: CONSUME +9..+10 per decision window, all other actions ~-4.3 = metabolism; no-op layer hash == no-layer hash); B4a/b/c pure modules heat_diffuse, null_market, signal_metrics; C1 `docs/DECIDER_ENERGY_DESIGN.md` with binding lead review.
Key finding (MEASURED, B3/B3b/B3c + lead): formation-mode agents do NOT starve. They die from pool heat damage: cells at T 5-9 vs tolerable_T 2.0 (meal rest-heat into one cell with heat_cap 6, cooling 0.05); `_die` mislabels these deaths as `toxin`. Reports: reports/formation_diag*.md, reports/formation_toxin_diag.md. Fix direction: heat capacity from cell composition, not threshold changes.
C2 merged (2536fe4): `cfg.decider='energy'` (thermobox/decide_energy.py), default legacy unchanged (hash match). MEASURED by lead, 300 ticks, 24x24, 300 agents: alive 332/309/290 (energy) vs 254/253/233 (legacy), births 192/207/147 vs 122/142/94; SEIZE share 2.4-3.5% vs 0.3-0.7%. Next: C3 (pool heat/take/put in the energy decider), heat capacity from composition for formation mode, longer runs.
Costs: muse ~0.2 USD total; Gemini 5 calls (~0.83M input tokens; owner allowed EMODE_BUDGET_OVERRIDE for the hourly cap); Kiro failed 2/2 pure-function tasks.

## 2026-10-29 evening: H1 + C3 (lead Claude Opus 5.5)
- H1 (f1004d3): PoolLayer `heat_capacity="composition"` (C = 3*K_B*N_atoms per cell, formation mode, opt-in). MEASURED: 4-agent formation runs no longer burn (deaths 4/4 -> 0/0, T 9.6 -> 1.0) BUT fire disappears (seed 2, 10 ticks: 3 ignitions -> 0) because a cell now holds ~350 atoms (C ~1000). Next: give lumps their own temperature (local ignition of a fuel lump, heat exchange with the cell by the same C-weighted law) instead of heating the whole cell.
- C3 (5a11033): pool heat/take/put are energy-decider candidates (`Layer.action_candidates` / `execute_candidate`); private `_afford` off in energy mode. MEASURED seed 1, 50 ticks: ignitions 68 vs 1, heats 520 vs 26, compounds 6298 vs 1308; tick time explodes (~11 s by tick 57) in `_probe_fire_cid -> candidate_reactions -> _canonical`. Next: performance fix (cache canonical forms / probe only changed cells), no behavioural caps. See reports/c3/README.md.
- muse spend today ~0.33 USD total.

## 2026-10-29 night: kinetics, fast chemistry, local agents (lead Claude Opus 5.5)
- Fast exact canonicalisation (7b09b9d): `WorldConfig(chem_canonical="fast")`, 6.4x faster; energy decider + pool run that stalled at tick 57 now does 200 ticks in 67 s. Opt-in (atom order differs -> legacy hash would change).
- K2 bonds barrier (`chem_barrier="bonds"`, detailed balance), K3a lump heat, K3b unified kinetics (`thermobox/kinetics.py`, PoolLayer kinetics="unified", merged 61815e9; best of 3 muse versions, 30 tests). FINDING: at T_AMBIENT=1 bond-derived barriers are small vs T, k~1 on many routes, matter churns at ambient, no thermal runaway in the pulse scan. The old ignition_T=1.6 masked this. Decision needed: world temperature scale (T_AMBIENT relative to bond energies), see docs/KINETICS_DESIGN.md.
- W1 (8a86b8c, WORKER numbers): barter 0-6 trades per 1000 ticks (300 agents), resale inside the zero-intelligence null band -> no money; info channel: topsim ~0.05, causal influence TV 0.005 -> cheap talk, no language.
- Local agents via OpenCode + local llama-server (scripts/local_agents_server.py, per-folder opencode.json provider): Qwen3-4B agents write stubs (useless); Mellum hit the output-token limit at 4096 (retry with 16000 pending). Kiro 0/2 earlier. muse remains the code executor.

## 2026-10-29 evening 2 (lead Claude Opus 5.5)
- R1 real chemistry (`chem_elements="real"`, thermobox/data/real_elements.json): matter stable at 298 K (min barrier ~59 RT, no zero barriers). K5 (ambient T from invented chemistry) dropped as unnecessary.
- GPU parity on Vulkan (reports/gpu_parity/vulkan_2000x300.md): distributions agree (KS ~0.055), GPU 5-10% fewer alive at t=300, mass gap up to 1.1% -> open defect.
- T1/T2 trade: legacy needs both parties to press OFFER/ACCEPT in one cell (99.8% lone calls). T2 makes trade one action decided by both sides' beliefs (energy decider): still 0 trades because energy agents all hold only food. Next: needs beyond energy (body made of several elements -> complementary needs -> trade), not more market code.
- Known failing opt-in test: tests/test_kinetics_unified.py::test_conservation_200_ticks after K2b.
- CPU speed (20k agents, 64 ticks, seed 1, idle machine, SMT on): new code 4.37-4.60 tps, old code 4.24-4.29, earlier logs 5.06-5.16 (SMT off). Same alive count (11466) -> behaviour identical. Background load cost ~25% before cleanup; boost reaches ~5.0 GHz; remaining ~12-15% not explained (SMT or BIOS state; not code, interpreter or thread counts). The sim is single-threaded (no numba parallel kernels).

## 2026-10-31 ~00:06 INCIDENT: runaway benchmark (read before any bench run)

Three AI agents (Claude Code CLI ?3, OpenCode, Codex) ran `body_trade_check.py` concurrently as
orphaned background processes � 30�36 % sustained CPU, owner had to intervene and kill the
apps manually. Full post-mortem and rules for agents: **INCIDENT_2026_10_31_RUNAWAY_BENCH.md**.

TL;DR rules:
- Check `Get-Process python*` before launching any simulation. If one is running � wait or ask.
- One benchmark at a time. Never fire-and-forget a subprocess.
- Use `--size small` for smoke tests, `medium` only for reports.
- To stop a stuck bench: kill the parent app (OpenCode/ChatGPT), not just the python PID � they respawn.
- UPDATE 00:22 (ROOT CAUSE RESOLVED): Killing OpenCode app did NOT stop the respawn because opencode-cli service reloaded unclosed sessions from SQLite (opencode.db) with 'The server restarted, continue'. Fix applied: all 6 zombie sessions deleted via 'opencode session delete <id>'. Full details in INCIDENT_2026_10_31_RUNAWAY_BENCH.md.
- Reports produced during 2026-10-30 ~23:57 � 00:06 (B1_s1.jsonl, body_trade_check_medium_none.jsonl etc.) may be from interrupted runs � verify before use.
