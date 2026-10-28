# Chemistry depth work - 2026-10-28

Status: baseline running (seeds 1/2 complete); candidate pilots ongoing. ASCII; no network,
installs, git, or UI edits. Public Sim API and existing conservation/privacy
assertions must remain unchanged. Literature recommendations are hypotheses,
not evidence: no primitive relabeling, prescribed currency, or injected recipes.

Protocol: matched seeds 1/2/3, 1000 initial agents, default 48x48 world,
2000 slots, 5000 ticks. Save passive reaction/consumption/waste traces and
inventory histograms, source snapshots, relative and absolute mass residuals.
Targets: assembly >=8 on most seeds, alive >=300, violence 2..10 percent,
absolute relative mass drift <1e-3, >=5 tps at 20000 initial agents.
The probe supplies effectively unlimited intermediates; its profitability
claims do not establish actual simulation causality or agent beliefs.

| Seed | Before assembly/classes/alive | After assembly/classes/alive |
| --- | --- | --- |
| 1 | 9 / 491 / 1664 | pending |
| 2 | 6 / 338 / 1892 | pending |
| 3 | pending | pending |

Runner: venv launcher is broken (missing Python312). Use cached runtime with
PYTHONPATH=venv/Lib/site-packages, NUMBA_CACHE_DIR=.numba_cache,
NUMBA_NUM_THREADS=6, OMP_NUM_THREADS=6, OPENBLAS_NUM_THREADS=1.

Player seed 2: recorded lifetime 167 needs reproduction and local-view trace.
Original suite: 329 passed, 1 xfailed in 149.53s. First candidate focused
suite: 94 passed in 42.54s. Full final suite remains pending.

Passive baseline evidence (scripts/depth_check.py, reports/depth/before):
- Seed 1: 12477 successful reactions / 13525 attempts / 5000 ticks (2.495/tick).
  At endpoint only 6/1664 agents hold >=3-atom goods at >=.05 units; none >=7.
  >=3-atom goods: 663 production events, 294 input events, 5.7217 units eaten,
  13.8207 emitted, 137.9925 spoiled from surviving agents. Event counts are
  not stoichiometric quantities; emissions exclude compiled spoilage.
- Seed 2: baseline assembly 6, 338 observed classes, 1892 alive. Detailed
  flow summary will be finalized when seed 3 also completes.
- Thus rapid loss and scarce holdings are measured, but food destruction is
  NOT the largest measured intermediate sink. The supplied diagnosis was too
  broad: decay and sparse uptake also matter. No isolated causal attribution.
- Probe: 2023 synthetic proposals, 17973 reachable compounds, assembly 11;
  9433 deep compounds, 3204 positive net under the probe convention. That is
  34 percent, not universal profitability; Sim additionally pays exergy rise.

Candidate 1 (pilot only, not final): slower diffusion of bonded molecules,
16-tick ambient cell revisits (from 64), physical local catalysis, learned
recipe replay/reserves/market option values, stronger exploratory feature
preference. Seed 2 at 1500: assembly 10, 1604 classes, 1827 alive, 9.54 tps
under concurrent baseline/test load. Before/after horizons differ; no final
acceptance is claimed. Speed is an explicit remaining risk.

Further candidate changes pending validation: recovery of locally sensed
waste, recorded catalysts only after demonstrated success, chemical fuel
paying synthesis directly at .65 efficiency, and player crowd-aware meals.
Fuel work returns actual atoms and books conversion losses; no energy credit
is added to the agent. Recipe knowledge continues through existing social
memory/repository mechanisms. No currency or fixed product list introduced.

Player baseline reproduced lifetime 167. Trace shows a crowded harvest at
tick 155 left only 1.75 food units; at tick 167 the player harvested while
already at .44 energy, dying before its next consume turn. Rules ignored
competition and the second edible biomass pool. Candidate uses only visible
counts/biomass to estimate attainable meals and choose either pool. Candidate
seeds 1/2/3 so far reach the 600-tick censoring horizon; final sweep pending.
