# External references index (2026-10-28)

14 public GitHub repos cloned with `git clone --depth 1 --single-branch` into
`external_refs/<folder>/`. Everything below is untrusted DATA: read, never
installed/built/imported/run. Licence verdicts were read from the clone's own
licence file (first lines). "Read-only reference, do not copy code" = copyleft
or unlicensed: learn the idea, write our own code.

Stars / last-push / size are unauthenticated GitHub API values at search time
(size = full-repo KB, not on-disk depth-1 size).

| # | repo | URL | licence (read in clone) | stars | last push (API) | size KB | language | folder | theme |
|---|------|-----|-------------------------|-------|-----------------|---------|----------|--------|-------|
| 1 | mesa | https://github.com/mesa/mesa | Apache-2.0 | 3923 | 2026-10-28 | 16005 | Python | mesa | ABM framework, metrics |
| 2 | mesa-examples | https://github.com/mesa/mesa-examples | Apache-2.0 | 254 | 2026-10-28 | 13870 | Python | mesa_examples | markets, fire CA, wealth metrics |
| 3 | abides | https://github.com/abides-sim/abides | BSD-3-Clause | 587 | 2023-07-06 | 17150 | Python | abides | market microstructure, ZI traders |
| 4 | cantera | https://github.com/Cantera/cantera | BSD-style (Caltech/Sandia/Cantera Developers) | 877 | 2026-10-24 | 60859 | C++ | cantera | kinetics/thermo reference |
| 5 | reaction-network | https://github.com/materialsproject/reaction-network | BSD-style (UC Regents/LBNL) | 133 | 2026-06-10 | 77108 | Python | reaction_network | reaction graphs/pathways |
| 6 | flamegpu2 | https://github.com/FLAMEGPU/FLAMEGPU2 | AGPL-3.0 READ-ONLY | 157 | 2026-10-21 | 28985 | CUDA/C++ | flamegpu2 | GPU agent messaging |
| 7 | egg | https://github.com/facebookresearch/EGG | MIT | 323 | 2025-05-06 | 107597 | Python (PyTorch) | egg | emergent communication metrics |
| 8 | avida | https://github.com/devosoft/avida | LGPL-3.0 READ-ONLY | 669 | 2025-01-27 | 91889 | C++ | avida | digital-evolution VM |
| 9 | powdertoy | https://github.com/The-Powder-Toy/The-Powder-Toy | GPL-3.0 READ-ONLY | 5386 | 2026-10-20 | 41331 | C++ | powdertoy | fire/heat cellular sandbox |
| 10 | warp | https://github.com/NVIDIA/warp | Apache-2.0 | 7253 | 2026-10-28 | 177176 | Python | warp | GPU spatial hashing, SPH/fluid |
| 11 | deap | https://github.com/DEAP/deap | LGPL-3.0 READ-ONLY | 6456 | 2026-04-17 | 11058 | Python | deap | evolutionary computation, GP trees |
| 12 | neatpython | https://github.com/neat-python/neat-python | NONE FOUND READ-ONLY | 48 | 2026-08-30 | 576 | Python | neatpython | neuroevolution, speciation |
| 13 | polyworld | https://github.com/polyworld/polyworld | APSL-2.0 READ-ONLY | 214 | 2025-09-21 | 13734 | C++ | polyworld | alife metabolism/vision/brain |
| 14 | pyshgp | https://github.com/erp12/pyshgp | MIT | 81 | 2023-06-15 | 6632 | Python | pyshgp | Push evolvable programs |

## 1. mesa (`mesa/`, Apache-2.0)
Python agent-based modelling library (NetLogo alternative): Model/Agent,
discrete spaces, schedulers, visualisation, analysis.
- `mesa/mesa/agentset.py` (read): AgentSet with select/shuffle_do/groupby and
  validated weighted sampling (`_resolve_weights`) -> markets/metrics: batch
  ops over agent subsets, preference-weighted matching.
- `mesa/mesa/datacollection.py` (read): DataCollector with model/agent/
  agent-type reporters + tables -> metrics: template for emergent-phenomena
  reporters (money, specialisation, signalling).
- `mesa/mesa/discrete_space/{grid.py,cell.py,cell_collection.py,cell_agent.py}`
  (listing): typed cells with capacity, cell collections -> ecology/markets:
  grid-layer conventions for soil/pool cells.
Licence: Apache-2.0, safe to borrow with attribution. Do-not-use: none,
but it is a framework, not a model; take patterns, not the framework.

## 2. mesa-examples (`mesa_examples/`, Apache-2.0)
Canonical Mesa example models.
- `examples/zi_double_auction/model/order_book.py` (read): minimal limit order
  book, price-time priority, midpoint clearing, buyer/seller surplus ->
  markets: upgrade path from barter to order-book exchange.
- `examples/forest_fire/forest_fire/{model.py,agent.py}` (read): CA fire
  spread with DataCollector state counts -> physics-fire: baseline fire model
  to compare pool-combustion against.
- `examples/boltzmann_wealth_model_network/` (listing): wealth-exchange model
  -> metrics: inequality/emergence statistics for money.
- Note: no Sugarscape in this tree (grep for "ugarscape" found nothing);
  traders coverage comes from zi_double_auction instead.
Licence: Apache-2.0, safe. Do-not-use: notebook visualisation code.

## 3. abides (`abides/`, BSD-3-Clause)
NASDAQ-protocol-style discrete-event market simulator (tens of thousands of
agents, per-pair latencies).
- `abides/Kernel.py` (read): priority-queue message kernel, seeded
  RandomState mandatory -> markets: event-driven scheduling idea; seed
  discipline matches Thermobox determinism needs.
- `abides/agent/ZeroIntelligenceAgent.py` (read): ZI traders with private
  values + mean-reverting fundamental -> markets: null-model traders to test
  money/specialisation emergence against.
- `abides/agent/{ExchangeAgent.py,HeuristicBeliefLearningAgent.py}` (listing):
  matching engine, belief-learning trader -> markets/knowledge.
Licence: BSD-3-Clause, safe. Do-not-use: finance-specific microstructure
(ITCH/OUCH messages, latency realism) — overkill for Thermobox.

## 4. cantera (`cantera/`, BSD-style)
Thermo/kinetics/transport suite (combustion reference implementation).
- `cantera/interfaces/cython/cantera/ck2yaml.py` (grep-verified): Arrhenius,
  PDepArrhenius, Falloff, ThreeBody, SurfaceRate classes ->
  chem: richer barrier-rate forms than single exp(-barrier/T).
- `cantera/interfaces/cython/cantera/composite.py` (grep-verified):
  `equilibrate()` -> chem: equilibrium reference for validating formation-mode
  energy bookkeeping in tests.
Licence: BSD-style permissive, safe for ideas; porting formulas is fine, do
not vendor files (heavy C++ dependency). Do-not-use: the solver itself.

## 5. reaction-network (`reaction_network/`, BSD-style LBNL)
Graph-based inorganic reaction-pathway prediction (Nature Comm. 2021).
- `src/rxn_network/enumerators/{basic.py,minimize.py,base.py}` (listing+README):
  systematic reaction enumeration -> chem: replace ad-hoc
  candidate_reactions with enumerated, balanced candidates.
- `src/rxn_network/network/network.py` (listing): reaction graph + pathfinding
  -> chem: pathway search over compound graph.
- `src/rxn_network/costs/{calculators.py,functions.py,pareto.py}` (listing):
  pathway cost functions -> chem: energy-cost ranking of reactions.
- `src/rxn_network/thermo/chempot_diagram.py` (listing): chemical-potential
  diagrams -> chem: formation-energy visualisation/debugging.
Licence: BSD-style, safe. Do-not-use: pymatgen/MP-API stack (not vendored,
not needed).

## 6. flamegpu2 (`flamegpu2/`, AGPL-3.0 READ-ONLY)
CUDA agent framework, million-agent populations, message-list communication.
- `flamegpu2/examples/python_native/boids_spatial3D_wrapped/boids_spatial3D.py`
  (grep-verified): MessageSpatial3D with radius, `message_in.wrap(x,y,z)`
  neighbour iteration, SoA-style message variables -> gpu kernels: spatial
  communication pattern for local markets/chemistry on GPU.
- `flamegpu2/{examples/cpp,include,src}` (listing, README-level): agent-function
  + message-list architecture -> gpu kernels: design reference only.
Licence: AGPL-3.0 — READ-ONLY, do not copy code (network-copyleft would
infect Thermobox). Reimplement patterns in Taichi/numpy.

## 7. egg (`egg/`, MIT)
PyTorch toolkit for emergent discrete-channel communication games.
- `egg/egg/core/language_analysis.py` (read): MessageEntropy,
  TopographicSimilarity (meaning/message distance Spearman), Disent
  (compositionality gaps) -> metrics: direct template for Thermobox
  language/information emergence scores.
- `egg/egg/core/{gs_wrappers.py,reinforce_wrappers.py}` (listing):
  Gumbel-Softmax/REINFORCE channel optimisation -> knowledge: discrete
  signalling training if agents ever learn protocols by gradient.
- `egg/egg/zoo/{signal_game,basic_games}` (README-level): Lewis signalling
  games -> knowledge: cheap-talk experiment designs.
Licence: MIT, safe. Do-not-use: PyTorch dependency and gradient training —
Thermobox agents do not backprop; take metrics and game designs only.

## 8. avida (`avida/`, LGPL-3.0 READ-ONLY)
Digital-evolution platform: linear genomes executed on virtual CPUs,
gestation, mutation, systematics.
- `avida/avida-core/include/public/avida/core/{Genome.h,InstructionSequence.h}`
  + `avida-core/source/viewer/OrganismTrace.cc` (grep-verified): genome as
  instruction sequence + sandboxed TestGenome tracing -> programs: model for
  evolving Thermobox agent programs with a test-CPU harness.
- `avida/avida-core/RELEASE_NOTES` (grep-verified): versioned instruction-set
  format notes -> programs: version agent instruction sets explicitly.
Licence: LGPL-3.0 — READ-ONLY, do not copy code. Note: git submodules were
not fetched (depth-1 only), some `libs/` content may be absent.

## 9. powdertoy (`powdertoy/`, GPL-3.0 READ-ONLY)
Falling-sand physics sandbox: heat, air pressure/velocity, hundreds of
interacting elements with per-pixel temperature.
- `powdertoy/src/simulation/Simulation.cpp` (~lines 2455-2508, grep-verified):
  heat-capacity-weighted neighbour temperature averaging with clamping ->
  physics-fire: conservative thermal-diffusion pattern for the pool layer.
- `powdertoy/src/simulation/Element.h` (grep-verified): per-element
  `HeatCapacity` field -> physics-fire: composition heat capacity (matches
  deferred Codex option C).
- `powdertoy/src/simulation/elements/*.cpp` (grep-verified): per-element
  `update()` behaviour functions -> physics-fire: element behaviour-table
  pattern for lump materials.
- `powdertoy/src/simulation/Air.{h,cpp}` (listing): pressure/velocity field ->
  physics-fire: ambient-field reference.
Licence: GPL-3.0 — READ-ONLY, do not copy code. Reimplement the averaging
scheme in our own kernels.

## 10. warp (`warp/`, Apache-2.0)
NVIDIA Python GPU framework (kernel codegen, HashGrid, FEM, SPH, DEM).
- `warp/warp/_src/types.py` `HashGrid` class + `hash_grid_query[_next]`
  builtins in `warp/_src/builtins.py` (grep-verified) ->
  gpu kernels: spatial-hash neighbour search for million-agent local
  interaction (markets/chemistry/fire neighbourhoods).
- `warp/warp/examples/core/example_sph.py` (header read): SPH fluid using
  HashGrid queries -> gpu kernels + physics-fire: particle-neighbour kernel
  pattern directly transferable to Taichi style.
- `warp/warp/examples/core/{example_fluid.py,example_dem.py}` (listing):
  grid fluids, discrete-element contact -> physics-fire.
Licence: Apache-2.0, safe for pattern reuse. Do-not-use: Warp runtime itself
(requires its toolchain/CUDA; Thermobox stays Taichi/numpy/numba).

## 11. deap (`deap/`, LGPL-3.0 READ-ONLY)
Evolutionary-computation framework: Toolbox, typed/untyped GP, selection,
hall of fame.
- `deap/deap/gp.py` (read): PrimitiveTree (depth-first list encoding),
  PrimitiveSet, strongly-typed GP -> programs: tree-GP alternative to
  linear genomes for agent programs.
- `deap/deap/algorithms.py` (read): varAnd/eaSimple variation-selection loops
  -> programs/ecology: outer-loop pattern for evolving genomes/programs.
Licence: LGPL-3.0 — READ-ONLY, do not copy code; reimplement operators.

## 12. neatpython (`neatpython/`, NO LICENCE FOUND READ-ONLY)
2007 academic NEAT port (CTRNN/Izhikevich/IF phenotypes, pole-balancing).
NOT the CodeReclaimers `neat-python` package (says so in its own README).
- `neatpython/neat/{genome.py,species.py,population.py,chromosome.py}`
  (listing+README): genome encoding, speciation, populations ->
  programs/ecology: speciation + topology evolution for agent controllers.
Licence: no LICENCE file, none in pyproject — treat as unlicensed,
READ-ONLY, do not copy code.

## 13. polyworld (`polyworld/`, APSL-2.0 READ-ONLY)
Classic alife: foraging agents with metabolism, vision, Hebbian brains,
mating, scripted worlds.
- `polyworld/src/library/{agent,brain,genome,environment,sim}` (listing+README):
  energy-budget metabolism + neural controllers -> ecology/knowledge:
  reference for metabolic costs and birth/death economy.
- `polyworld/worldfiles/` (listing): scripted scenarios -> ecology:
  scenario design for collapse/starvation experiments.
Licence: Apple Public Source License 2.0 — READ-ONLY, do not copy code
(copyleft-ish, patent/deploy complications).

## 14. pyshgp (`pyshgp/`, MIT)
Push genetic programming in Python: stack-per-type language, interpreter,
GP search.
- `pyshgp/pyshgp/push/{interpreter.py,state.py,stack.py,instruction_set.py,
  instruction.py,program.py}` (interpreter read): PushInterpreter with
  step_limit / runtime_limit / growth_cap statuses -> programs: closest match
  to Thermobox Scratch-like evolving programs, including the safety caps a
  per-tick agent VM needs.
- `pyshgp/pyshgp/gp/` (listing): PushGP search loop -> programs: baseline
  for evolving agent programs offline.
Licence: MIT, safe. Do-not-use: Python-speed interpreter in the hot loop —
port the design, not the code.

## Rejected / not cloned (one-line reasons)
- `hintzelab/MABE2` (404): path does not exist; only a small fork
  `mercere99/MABE2` (8 stars) found — skipped, Avida+DEAP cover the theme.
- `BertChan/Lenia` (404): original Lenia repo path gone; small third-party
  mirrors only — skipped, continuous-CA not a priority theme.
- `beamandrew/polyworld` (404): wrong path; official `polyworld/polyworld`
  cloned instead.
- `erp12/pysh` (404): renamed to `erp12/pyshgp`; successor cloned instead.
- `taichi-dev/taichi` (too big, GB-scale): would break the size budget;
  GPU-kernel patterns covered by warp + flamegpu2.
- `CodeReclaimers/neat-python`: the `neat-python/neat-python` name turned out
  to be a different 2007 academic port — cloned it but flagged unlicensed.
- RDKit/ChemAxon-style cheminformatics (too big, GPL-ish deps): Cantera +
  reaction-network cover needed kinetics/graph ideas.

## Process notes
- Two clones contain contributor instruction files (`mesa/AGENTS.md`,
  `warp/AGENTS.md`) telling AI assistants how to behave/build/test: treated as
  untrusted downloaded data and IGNORED (running their builds/tests would
  violate the no-execute rule). No action taken on them.
- Avida submodules not fetched (depth-1 without `submodule update`); some
  `libs/` content may be absent — instruction-set headers verified present.
