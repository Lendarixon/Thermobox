# I: make the consistent world the default game world (Thermobox)

emode run_id: thermobox-playable-8h-20261030. Work ONLY inside the current directory (isolated copy with its own git).
Python `venv\Scripts\python.exe` (link inside your root; codex runtime fallback if needed), env `PYTHONPATH=<cwd>`,
`PYTHONIOENCODING=utf-8`.

## Owner's rule (binding)
ONE consistent physical system (physics -> chemistry -> biology -> economy). No conventions, fitted constants,
lookup tables, oracle knowledge, or trade rules. Trade must emerge; it counts only with an ablation.

## State (all committed in this copy)
- Planet generator (`planet_gen.py`), surface reservoirs (W2/W3), one unit system (task U, report
  `reports/p8h_U_units.md`), formation thermodynamics with per-event activation and finite co-reactants, CHNOPS
  bodies (`body.py`, `body_model="chnops_v1"`), producers with derived food CH2O and O2 oxidant (`producers.py`,
  report `reports/p8h_P1_producers.md`).
- The default game (`play.build_game` default -> `worldgen.generate_world`) still uses LEGACY thermodynamics, no
  bodies, homodimer food, and an agent count from a fitted `ETA_CAPTURE=0.18`.
- Known blocker (P1 report section 8, evidence there): FIRST-BITE DEADLOCK — body agents value unknown food routes at
  0, so they never eat compound food and die.

## Build
1. First bite, consistently: the initial population is an established population mid-history (like its initial
   bodies and energy, an initial condition): each initial organism carries the memory of having eaten the local
   producer food once — record it through the SAME observation path a real intake uses (atom census + the net
   energy/work the intake route actually yields under the agent's own physiology at genesis), with the confidence the
   existing knowledge-inheritance rules give to inherited facts. Children inherit memory through the existing path.
   No oracle reads in the chooser; the no-truth tests must still pass.
2. Default world: `worldgen.generate_world(seed, size)` builds formation thermodynamics + bodies + producers +
   geography (+ real chemistry, energy decider, fast canonicalisation). `play.build_game` must construct
   `Sim(cfg, thermodynamics=...)` accordingly (store the thermodynamics choice in the config or the worldgen
   result so `scripts/play_accept.py` builds exactly what the player gets). `--legacy` keeps the old world.
3. Agent count: replace `ETA_CAPTURE` by a value derived from this physics (photon-limited food fixation per cell,
   energy per food molecule after activation and assimilation, per-agent maintenance demand from the body model,
   and element supply for turnover). Measure the equilibrium and report predicted vs measured (3 seeds).
4. Save/load (F5/F9) must work in the new world (`scripts/play_accept.py` checks it).
5. Trade: `scripts/body_trade_check.py --seeds 1,2,3 --ticks 1500 --size medium` with `--ablation none|uniform|single`.
   Report trades per 1000 ticks, partner surplus, the mechanism evidence required by docs/BODY_DESIGN.md section 8.
   If trades are 0, report where the chain breaks (logged reasons), no trade rules.
6. Keep: `python -B scripts/accept.py --level hash` match; `python -B scripts/energy_hash.py` ->
   434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0; tests in tests/test_body.py tests/test_producers.py
   tests/test_worldgen.py tests/test_planet_gen.py tests/test_world_geo.py tests/test_terrain.py tests/test_goals.py
   tests/test_ui_text.py tests/test_player_story.py pass (update tests ONLY where they encode the old default world
   — e.g. worldgen defaults — and say which).
7. Acceptance the lead re-runs: `python -B scripts/play_accept.py --seeds 1,2,3,4,5 --ticks 2000 --jobs 5 --tag I`
   -> PLAY_ACCEPT OK with >= 12 ticks/s per seed; population never extinct, never at max_agents.
Files: anything under thermobox/, play.py, headless.py, scripts/body_trade_check.py, tests/ (new tests + default
updates), NEW reports/p8h_I_integrate.md. Do not edit ui/ (the lead does the UI). Finish with at most 10 lines.
