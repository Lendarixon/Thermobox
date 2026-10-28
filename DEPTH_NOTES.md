# Chemistry depth work - 2026-10-28

## Latest measured result

All matched endpoints are complete: 1000 initial agents, 48x48 cells, 2000
slots, seeds 1/2/3, 5000 ticks, default decisions/metrics, no budget regulation.
No recipes, currency, extra feedstock or energy credits are prescribed.
Assembly metric and chemical conservation rules are unchanged.

| Seed | Assembly before -> after | Observed compounds before -> after | Alive before -> after | Minimum alive after | Violence before -> after |
| --- | --- | --- | --- | --- | --- |
| 1 | 9 -> 14 | 491 -> 3010 | 1664 -> 2000 | 994 | 4.517% -> 6.073% |
| 2 | 6 -> 10 | 338 -> 2232 | 1892 -> 2000 | 994 | 8.746% -> 12.760% |
| 3 | 5 -> 9 | 314 -> 1040 | 1570 -> 2000 | 806 | 3.458% -> 5.719% |

Depth and survival gates pass 3/3. Violence passes 2/3: seed 2 regresses
above 10 percent. It was not suppressed with a special violence rule.
All endpoints contact the safety cap; no uncapped equilibrium is established.
New observed classes in the final 250 ticks: 181/56/97. Seed 1 reaches
assembly 14 at tick 4750; seed 2 reaches 10 early and then plateaus there.
These are finite-horizon improvements, not proof of indefinite open-endedness.

| Seed | Relative mass error after | Mass error in mass units | Energy residual after |
| --- | --- | --- | --- |
| 1 | -2.28968e-6 | -24.244882 | +0.088375 |
| 2 | -2.44893e-6 | -19.200874 | -0.076788 |
| 3 | -1.77318e-6 | -11.544414 | +0.047609 |

The mass gate is the existing relative Sim ledger, <1e-3. Absolute errors
are exposed, not hidden with a balancing flux. Energy input is 46080000
units per endpoint. No conservation/privacy tolerance was relaxed.

| Seed | Successful reactions/tick before -> after | Attempts after | >=3-atom holders before -> after | >=7-atom holders after | Max agent-made assembly after | Catalyzed successes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2.495 -> 8.731 | 46364 | 6 -> 247 | 15 | 14 | 5901 |
| 2 | 2.300 -> 7.324 | 37997 | 1 -> 105 | 0 | 5 | 5210 |
| 3 | 1.651 -> 2.898 | 15034 | 3 -> 162 | 3 | 6 | 2370 |

Holders require >=.05 molecule units and are endpoint counts, not all agents
ever holding a good. Agent-made maxima use successful reaction events only.
Seed 1 has actual agent-made depth 14; seeds 2/3 obtain their deepest
compounds environmentally. Scarcity of deep carried material remains.

Seed-3 independent optimized-code trace matches ALL 20 checkpoint rows,
including compound ids/held quantities, and the exact final ledger of the
frozen-source campaign. >=3-atom goods: 349.035 input units in reactions,
67.697 eaten, 269.198 emitted, 1534.822 live spoilage units, 691.922 recovered.
These are turnover flows, not mutually exclusive fates of a single cohort.
There are 22 traded intermediate legs totaling only 1.015493 units; no
>=7-atom trades. Examples: cid 42, atoms (1,1,7), assembly 2, 0.51520 units;
cid 34, atoms (1,1,4), assembly 2, 0.32448 units. Trading is real but sparse;
generalized intermediate markets or monetary emergence are not established.
Full graphs and per-good quantities: reports/depth/trade_trace/seed3.json.
Its saved checkpoint loads and advances from tick 5000 to 5010 successfully.

Direct chemical fuel work occurs, but is small: .477084/0/.052153 units
burned on seeds 1/2/3. A conserving regression also exercises fuel paying
synthesis while protecting free energy. This is a separate exergy use from
feeding, not evidence that non-food energy demand dominates the economy.

Player default-rule lifetimes: 600+/600+/600+/600+/600+ (seeds 1..5), compared
with baseline seed-2 lifetime 167. Detailed baseline trace confirms one visible
competitor at tick 155, 9.804 visible plant units but only 1.953 units carried
after that harvest, no seizure event; by consume tick 159 only 1.751 remain.
At tick 167 energy is .436 before a harvest and the player dies before the
next consume turn. Crowd-aware meals and use of either edible biomass pool
fix this run using player_view only. Literal manual harvests stay literal.

Final full suite on the exact final sources: 339 passed, 1 xfailed in 186.10s
(reports/depth/acceptance_last.log). Public Sim method
signatures and contracts.py match baseline; UI files were not edited.
All 13 edited/new text files passed an ASCII check.

Performance: matched baseline 5.027 tps at 20k initial / 64 ticks. Three
isolated pre-micro-optimization repeats: 4.989647/4.994358/4.995090 tps,
median 4.994358: a strict MISS of 5, despite 5.13..5.16 tps at tick 32
with 19912 still alive. Final post-optimization repeats: 5.013263/5.020295/
5.028911 tps, median 5.020295. All three narrowly pass 5; there is little
performance margin. Final logs are perf_acceptance1..3.log. Relative to the
matched 5.026861 baseline, median throughput changes by -0.13 percent.
All throughput timings include normal metrics and cache loading, exclude
initialization, and use fresh processes. A 64-tick run is not sustained 20k
ecological viability: about 11760 remain at its end.

Implementation: remembered recipe replay and noisy measured cost; one-batch
input/catalyst reserves; recipe-dependent subjective barter utility; concave
local waste recovery; demonstrated catalyst records shared via K_RECIPE;
paid chemical fuel work; slower size-dependent diffusion; 16-tick ambient
cell visits with four joins per proposal. Catalysts must be physically present
and survive use. Exploratory synthesis uses public graph features, not hidden
property heads. Net replay scoring subtracts input value and does not treat
negative formation dG as free fuel. Several rules changed together: this is
not a factorial causal ablation attributing all gains to learned valuation.

Literature recommendations were evaluated against evidence: decay already
dominates intermediate loss, so no depth-specific destruction was added;
no primitive relabeling inflates assembly; existing mineral/sunlight flux is
used and booked; no prescribed medium of exchange or credit tokens added.

Artifacts: reports/depth/before, final_after, trade_trace, summary.json;
frozen baseline/final sources; acceptance*.log; player_before_detailed.json
and player_final.json. Re-run scripts/depth_finalize.py for the summary.
No owned simulation/test jobs remain. No installs, network or git were used.

Reproduction (use the cached Python runner and environment described below):

```powershell
python scripts/depth_check.py --source reports/depth/baseline --out reports/depth/reproduce_before --seeds 1 2 3
python scripts/depth_check.py --out reports/depth/reproduce_after --seeds 1 2 3
python scripts/depth_player_check.py --out reports/depth/reproduce_player.json --seeds 1 2 3 4 5
python -m pytest -q -p no:cacheprovider --basetemp=reports/depth/reproduce_tests
python headless.py --ticks 64 --agents 20000 --seed 1 --progress-every 32 --out reports/depth/reproduce_perf
```

Here `python` means
C:/Users/ninja/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe,
with PYTHONPATH=C:/Users/ninja/Desktop/Thermobox/venv/Lib/site-packages,
NUMBA_CACHE_DIR inside the project, OPENBLAS_NUM_THREADS=1,
NUMBA_NUM_THREADS=6 and OMP_NUM_THREADS=6. Run performance separately from
simulation campaigns/tests. PowerShell redirects were initially UTF-16;
owned logs were normalized losslessly to ASCII, and finalizer also accepts
UTF-16 logs when reproducing the commands.

## Earlier work log (superseded checkpoints and failed candidates)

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
| 1 | 9 / 491 / 1664 | 11 / 2166 / 2000 (candidate source) |
| 2 | 6 / 338 / 1892 | pending |
| 3 | 5 / 314 / 1570 | pending |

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
seeds 1..5 all reached the 600-tick censoring horizon in the pilot sweep.

## Candidate campaign and failures

First complete candidate uses 32-tick cell revisits and four sampled joins
per ambient contact. The 16-tick/eight-join pilot was too expensive. Its
1/sqrt(atom_count) mobility is a new model rule, not an empirical chemistry
claim. All elemental diffusion remains unchanged. The independent scalar
diffusion reference in test_performance.py now computes that same law;
exact-array equality and every conservation/privacy tolerance are unchanged.

Matched baseline (5000 ticks each): reactions/attempts 12477/13525,
11502/12892, 8254/9019 (2.495/2.300/1.651 successful reactions/tick).
Endpoint >=3-atom holders 6/1/3; >=7 holders 0/0/0. Intermediate units eaten
5.7217/5.4563/1.1040, emitted 13.8207/4.7440/4.9295, live spoilage
137.9925/36.9698/87.8479. Seed-2/3 input events 30/97 and output events
136/321. These support retention/uptake scarcity; not all losses are food.

Candidate sources frozen at reports/depth/candidate/thermobox. Seed 1
completed 5000: assembly 11, 2166 classes, alive 2000, 54397 reactions /
56938 attempts, 281 intermediate holders. It reaches the safety limit;
viability is measured, an uncapped population equilibrium is not established.
Seeds 2/3 and final optimized-source equivalence remain pending.

Performance failures retained: 16-stride 3.658 tps, warm 3.741; 32-stride
cold 3.263, warm 4.463; vectorized sensors 4.602 tps at 20k/64 ticks.
Matched frozen baseline on this session: 5.027 tps. Profiling is not used
as acceptance timing. More optimization/isolation is needed to reach 5.
Sensor vectorization matches complete state, RNG and metrics at 120 ticks.
A proposed compiled float32 dot changed a trajectory; it was rejected.
The predictor keeps the original NumPy dot and compiles only the memory scan.

The complete first candidate ended at assembly 11/7/7 and observed classes
2166/647/630, all 2000 alive. This failed the depth target on two seeds.
Those full results remain in reports/depth/after; they are NOT final success.

The final campaign (reports/depth/final_after, source reports/depth/final)
uses 16-tick revisits/four joins, concave recovery value for already-held
goods, and net believed recipe opportunity (subtract input value). The former
gross replay reward and negative-dG action boost could reward repetitive
throughput even though the Sim pays exergy increases; those are removed.
At the current checkpoint seed 2 has assembly 10 at 2750, 1575 classes,
2000 alive. Endpoint, other seeds, player and final speed remain pending.

Later performance-only changes: sparse sensor scoring; reuse immutable graph
features internally; cache property predictions with invalidation on fit and
public parameter edits; fast validated graph-id access; direct uniform site
sampling. Candidate reactions and RNG match the frozen final source for 150
rounds. Compiled memory reads match a NumPy/Python reference exactly across
240 randomized stale/mixed memory cases. A model-fit invalidation regression
passes. Latest 20k/64 timing is 4.790 tps with validation jobs running; this
still misses 5 and an isolated acceptance run is pending.

Intermediate full-suite run: 334 passed, 1 xfailed, 2 failed. One was an
incorrect new fixture (uninitialized recipient priors); one was the scalar
diffusion reference above. Both corrected; 57 focused tests and then 15
optimization/depth tests pass. Complete final suite is running. No original
conservation or privacy test was weakened. All intermediate failures remain
in reports/depth/tests_candidate.log and new_tests*.log.
