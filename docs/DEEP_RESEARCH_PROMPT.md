# Prompt for Gemini Deep Research (paste everything below the line)

---

You are a research analyst doing a systematic prior-art and landscape review. Work only from sources you can cite with a working URL, DOI or arXiv ID. Never invent a citation. If you cannot find or open a source, say so explicitly. Mark every claim as VERIFIED (you opened the source and it says this), REPORTED (secondary source), or INFERRED (your conclusion). Write the final report in Russian; keep paper titles, venues and URLs in their original language.

## The project being assessed (call it "Thermobox")
Thermobox is an agent-based artificial-economy / artificial-life simulator, built as one consistent physical system rather than a collection of game rules:
- Matter is made of chemical elements; compounds are graphs of atoms with bond energies; reactions obey conservation of mass and energy, with ΔG = ΔH − T·ΔS, Arrhenius kinetics, formation energy as the single energy state function; an optional "physics-first" mode derives material properties from element tables instead of random functions.
- A planet/grid holds matter as "lumps" of compounds per cell (a big lump that agents can split a piece from; unused lumps merge back); trash and corpses are lumps too; fire emerges as an exothermic fuel+oxidiser reaction when temperature, fuel and oxidiser coincide (no named fuels or recipes).
- Ecology uses Liebig's law of the minimum and nutrient cycling; temperature fields; solar energy as a per-cell work budget.
- Agents have metabolism, noisy beliefs and a 32-slot memory with a cache hierarchy, genes (16 genes × 8 bits), local pairwise barter markets with NO money (money is supposed to emerge), violence, deception (a ledger of lies), information exchange as a generic channel (language is not a built-in feature), sex via biological base × social multiplier, mate choice, tribes/groups.
- Optional evolving programs for agents (Scratch-like instruction blocks with a cost and physiology-limited cognition).
- A conservation ledger is enforced by tests (mass and energy residual checks), and an independent test forbids agents from reading ground truth (only noisy sensing).
- Implemented on CPU (numpy/numba) and as a GPU port (Taichi/Vulkan) running about 200,000 agents at ~19 ms per tick.
- Honest status: it is a prototype. Money, language and tribes have NOT been shown to emerge; baseline world has 87% starvation deaths; the physics mode was validated on two seeds only.

## What I need
A. **Prior art for the combination.** Has anyone built an agent-based economy / market simulator that is grounded in artificial chemistry or real thermodynamics (conserved mass and energy, reaction networks, temperature), where agents trade or produce by actually transforming matter? Search broadly and in these families, and for each find the 3–8 most relevant works:
  1. Artificial chemistry (Fontana & Buss AlChemy, Dittrich et al., Hutton, Padgett et al. "Economic production as chemistry", combinatory/graph-rewriting chemistries, reaction-network and autocatalytic-set models, Kauffman's adjacent possible applied to economies).
  2. Agent-based computational economics with resource/energy conservation (Epstein & Axtell Sugarscape, Tesfatsion/ACE, ModEco, ABCE, Echo/Holland, Swarm, JAS-mas, ABIDES, stock-flow-consistent ABMs, ecological and thermoeconomics: Georgescu-Roegen, Ayres & Warr exergy, Odum emergy, Kümmel).
  3. Artificial life with metabolism and energy (Tierra, Avida, Polyworld, Lenia/Flow-Lenia, ALIEN, Evolve, Primordial Soup/particle-life, Framsticks, Division/DwarfFortress-like sandboxes), and chemistry-driven alife (e.g. ChemLife, Chemical Garden models, metabolic networks / flux balance models inside agent models).
  4. Emergence of money, markets and specialisation from barter in ABMs (Menger-type models, Kiyotaki–Wright, Marimon et al., Ghosh, evolutionary money models, emergent trade in multi-agent RL).
  5. Emergence of communication/language/cultural evolution among agents with costly signalling (Steels, Kirby, EGG, emergent-communication literature).
  6. Large-scale GPU agent-based simulation (FLAME GPU 2, Taichi ABM, NVIDIA Warp, Mesa, Agents.jl, million-agent systems) and what scale they demonstrate.
  7. Combustion / thermal / material-reaction sandboxes (falling-sand and cellular-automaton fire, Noita, The Powder Toy, Dwarf Fortress temperature and materials) — for the fire/heat part only.
 Then give a verdict, with evidence, on these three claims, each as "supported / partly supported / not supported / cannot tell": (i) "no prior system integrates graph-based chemistry with conservation, thermodynamics and an agent economy"; (ii) "no prior ABM of barter uses conserved matter and energy as its only substrate"; (iii) "GPU-scale ABM with conservation-checked chemistry is novel". Explicitly list the closest prior works that weaken each claim, and say what the project could legitimately claim as novel.

B. **AI-agent benchmarks.** I may turn this simulator into a benchmark for AI decision-making agents (LLM agents and RL) using procedurally generated physics (randomised element tables, so memorisation cannot help). List the existing benchmarks/environments that are closest (e.g. Melting Pot, AI Economist, Concordia, Sugarscape-like LLM studies, Crafter/Craftax, MineDojo/Voyager, TextArena, SmartPlay, GameBench, ARC-AGI-style in-context discovery tasks, scientific-discovery agent environments such as ScienceWorld/DiscoveryWorld, open-ended environments like XLand/OMNI/MiniHack/NetHack Learning Environment/Genesis), what each measures, size and licence, evidence of adoption (citations, GitHub stars, leaderboards), and known pitfalls (contamination, reward hacking, variance across seeds, cost per run). Conclude: what gap would a chemistry-grounded economy benchmark fill, and what would make reviewers distrust it.

C. **Use of such simulators for training decision models.** What evidence exists (papers) that training agents in resource/energy-conserving multi-agent economies transfers to anything outside the simulator? Include negative results.

D. **Venues and monetisation signals.** Where would this be published (ALIFE, GECCO, JASSS, Artificial Life journal, CEF, NeurIPS Datasets & Benchmarks, AAMAS, etc.), what do their reviewers expect (ablations, baselines, reproducibility), and what commercial niches exist around similar tools (game sandboxes, simulation licences, evaluation environments, consulting) with concrete examples and prices only if documented.

## Output format
1. A one-page executive summary (verdicts on claims i–iii, top 5 closest prior works, top 3 benchmark neighbours, biggest risk to novelty).
2. A table of all sources: citation | year | what it does | overlap with Thermobox (chemistry / thermodynamics / agents / market / GPU) | licence if code | URL | VERIFIED/REPORTED.
3. Sections A–D with reasoning.
4. A list of searches that returned nothing useful and what you could not access.
5. A short "what to read first" list (≤ 10 items).

Be sceptical: prefer disconfirming evidence, and do not flatter the project. If something I describe as a unique combination already exists in a known work, say so plainly.
