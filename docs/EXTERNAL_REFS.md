# External references (2026-10-28)

Purpose: `external_refs/` holds 14 read-only GitHub clones of projects similar
to Thermobox, for borrowing IDEAS (algorithms, metrics, kernel patterns).
Downloaded code is untrusted data: never install/build/import/run it. Full
per-repo file lists and licence verdicts: `external_refs/INDEX.md`. Clone log:
`external_refs/download_log.txt`.

Search method: web search for candidates across 7 themes (artificial
chemistry, alife/metabolism, agent economies, GPU agent sims, emergent
communication, evolvable programs, fire/physics sandboxes); verified
existence/size/stars/licence via unauthenticated GitHub API (`size` KB,
~14 metadata calls + 4 search calls, inside rate limits); skipped anything
>300 MB, total ~660 MB of ~1.5 GB budget; `git clone --depth 1
--single-branch` into `external_refs/<short>`.

## Ranked top 10 ideas to adopt

1. Heat-capacity-weighted neighbour temperature averaging
   (`powdertoy/src/simulation/Simulation.cpp` ~L2455-2508, GPL read-only) ->
   conservative thermal diffusion for the pool fire layer (physics-fire).
2. Spatial-hash neighbour queries (`warp/warp/_src/types.py` HashGrid,
   Apache-2.0) -> million-agent local interaction on GPU (gpu kernels).
3. Spatial message lists with radius (`flamegpu2/.../boids_spatial3D.py`,
   AGPL read-only) -> GPU comm design for local markets/chemistry.
4. Minimal limit order book (`mesa_examples/.../zi_double_auction/model/
   order_book.py`, Apache-2.0) -> upgrade path from barter (markets).
5. Zero-intelligence traders + seeded event kernel (`abides/Kernel.py`,
   `agent/ZeroIntelligenceAgent.py`, BSD) -> null-model market tests (markets).
6. Topographic similarity / disentanglement / message entropy
   (`egg/egg/core/language_analysis.py`, MIT) -> signalling emergence scores
   (metrics/knowledge).
7. Push interpreter with step/runtime/growth caps
   (`pyshgp/pyshgp/push/interpreter.py`, MIT) -> safe evolvable agent programs
   (programs).
8. Modified-Arrhenius / falloff rate classes
   (`cantera/interfaces/cython/cantera/ck2yaml.py`, BSD) -> richer barrier
   kinetics than single exp(-barrier/T) (chem).
9. Systematic reaction enumeration + pathway costs
   (`reaction_network/src/rxn_network/enumerators/`, `/costs/`, BSD) ->
   replace ad-hoc candidate_reactions (chem).
10. DataCollector reporters (`mesa/mesa/datacollection.py`, Apache-2.0) ->
    emergent-phenomena metrics harness (metrics).

Runners-up: Avida sandboxed TestGenome (programs harness, LGPL read-only);
DEAP typed GP trees (programs alternative, LGPL read-only); Polyworld
energy-budget metabolism (ecology reference, APSL read-only); Mesa CA
forest-fire as pool-fire baseline (physics-fire, Apache-2.0).

## Honest limits
- Nothing executed: no installs, builds, tests, or imports of cloned code.
  Findings come from reading ~25 files fully, grep-verified symbols in ~10
  more, and directory/README-level inspection for the rest — INDEX.md marks
  which is which per item; README-only claims are labelled.
- Stars/push-dates/sizes are API snapshots, not verified histories.
- Avida git submodules not fetched; some `libs/` may be absent.
- EGG/Cantera/FLAMEGPU2 inner workings need their toolchains (PyTorch,
  C++ build, CUDA) — not available, not attempted.
- Copyleft/unlicensed repos (FLAMEGPU2 AGPL, Powder Toy GPL, Avida/DEAP LGPL,
  Polyworld APSL, neatpython unlicensed): ideas only, reimplement, do not copy.
- Two clones contain AI-contributor instruction files (mesa, warp AGENTS.md):
  ignored as untrusted data; no builds/tests run.
