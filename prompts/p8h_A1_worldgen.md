# A1: world generator with agent count from carrying capacity (Thermobox)

emode run_id: thermobox-playable-8h-20261030. You work in this git worktree (cwd). Python: `..\..\venv\Scripts\python.exe`
(if missing use `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe`), always with `PYTHONPATH=<cwd>` and
`PYTHONIOENCODING=utf-8`. Do NOT run git. Do NOT touch files other than the ones listed under "Files".

## Goal
`play.py` with no flags (and `headless.py` with a new `--world` option or by default — see below) must build the game
world through a new world generator. The generator decides the world from a seed and a size and computes the number
of agents from the world's own carrying capacity, instead of the fixed 1500.

## Owner's rule
One consistent physical system, no conventions. The agent count is not a tuned number: it must follow from the energy
flux the world's ecology can actually deliver as food and the metabolic cost of an average agent, both read from the
same code paths the simulation uses (ecology sunlight / plant growth caps, food exergy, `base_metab`, gene-neutral
trait values). Document every factor and where it comes from.

## Current facts (measured by the lead)
- Default physics for the game: `WorldConfig(decider="energy", chem_elements="real", chem_canonical="fast",
  n_elements=9, geography=True)`. Runs without crashes on seeds 1-5 (600 ticks).
- Measured equilibrium populations (alive at t=500, start 1500 agents, 48x48): without geography 330-343 (seeds 1-5);
  with geography 175-202. Your capacity formula must predict the equilibrium of the configuration it builds within
  0.5x-1.5x of what you measure (start a run at the predicted N and check alive at t=1000 on 3 seeds).
- Geography layer (`thermobox/world_geo.py`, terrain from `thermobox/terrain.py: generate_planet`) scales `eco.cap`
  by habitability and adds mineral richness, sets ocean caps to 0, moves agents onto land.
- Plant growth: `thermobox/ecology.py: Ecology._biology` (growth capped by `0.32 * sunlight / exergy / (1 + load)`,
  logistic with capacity `0.8 * cap[:, food_element]`), sunlight per cell `eco.sunlight`.
- `play.build_game(args, parser)` in `play.py` builds the Game; `scripts/play_accept.py` uses it, so whatever
  play.py builds is what is accepted.

## Files (only these)
- NEW `thermobox/worldgen.py`: `generate_world(seed: int, size: str = "medium", **overrides) -> WorldConfig` and
  `carrying_capacity(cfg) -> dict` (returns predicted agents and the factors). Sizes: "small" 32x32, "medium" 48x48,
  "large" 64x64. `max_agents` must be large enough that the population never hits it (>= 4x predicted).
  The capacity function may build a throw-away `Sim`/`Ecology` to read the real arrays (habitable cells after
  geography, food exergy); it must be deterministic.
- `play.py`: default path uses `worldgen.generate_world(seed, size)`; new `--size small|medium|large`; `--agents N`
  overrides the computed count; `--legacy` restores the old fixed configuration (old defaults: 1500 agents 48x48,
  legacy decider, random chemistry) and `--flags` keeps working for the legacy path. Keep `build_parser()` /
  `build_game()` structure.
- `headless.py`: add `--world SIZE` that uses the generator (keep all existing behaviour when not given).
- NEW `tests/test_worldgen.py`: determinism (same seed+size -> identical cfg), sizes, overrides, capacity > 0,
  play.build_game default uses the generator (n_agents == predicted), `--legacy` gives the old config.
- NEW `reports/p8h_A1_worldgen.md`: formula, every factor with its source line, measured equilibrium vs predicted
  (3 seeds x 3 sizes or at least 3 seeds x medium + 1 seed small/large), ticks/s.

## Acceptance (the lead re-runs all of this)
1. `python -m pytest tests/test_worldgen.py -q` passes.
2. `python scripts/accept.py --level fast` passes and `--level hash` says match (legacy behaviour unchanged).
3. `python scripts/play_accept.py --seeds 1,2,3 --ticks 1000 --jobs 3 --tag A1` prints PLAY_ACCEPT OK
   (population never dies out, never hits max_agents, save/load OK, SDL/TUI OK).
4. Measured alive at t=1000 within 0.5x-1.5x of predicted on 3 seeds (medium).
Forbidden: weakening tests, changing simulation physics (sim.py, ecology.py, decide_energy.py, chem.py) — if the
capacity cannot be predicted without a physics change, stop and explain in the report.
Finish with at most 10 lines: what changed, measured numbers, test results.
