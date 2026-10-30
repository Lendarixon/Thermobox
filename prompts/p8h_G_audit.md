# Consistency audit of the game path (Thermobox) — read-only except ONE output file

Do NOT run shell commands (you cannot). Do NOT edit any file except `docs/CONSISTENCY_AUDIT_p8h.md` (it exists; overwrite it).
Only read files that exist (listed below).

Owner's rule: ONE consistent physical system (physics -> chemistry -> biology -> human action/economy). No hard-coded
conventions, special cases, lookup tables, fitted constants, or words standing in for physics (e.g. "toxin", "wound",
"biome" used as rules instead of descriptions of physical processes).

The game world is what `play.py` builds by default via `thermobox/worldgen.py: generate_world` (energy decider
`thermobox/decide_energy.py`, real chemistry `thermobox/chem.py` + `thermobox/data/real_elements.json`, geography
`thermobox/world_geo.py` + `thermobox/terrain.py`, ecology `thermobox/ecology.py`, simulation `thermobox/sim.py`,
genetics `thermobox/genetics.py`, market `thermobox/market.py`, violence `thermobox/violence.py`, knowledge
`thermobox/knowledge.py`). An older registry exists: `docs/CONVENTIONS.md` (read its summary only).
Soon the game moves to formation thermodynamics (`Sim(cfg, thermodynamics="formation")`, `sim._consume_formation`)
plus an elemental body model (`docs/BODY_DESIGN.md`).

Write `docs/CONSISTENCY_AUDIT_p8h.md` (English, <= 250 lines):
1. Table of conventions ON THE GAME PATH ONLY: file:line (or function), what it is, why it is a convention, which
   physical quantity should replace it, and an estimate (S/M/L) of the work. Order by impact on gameplay.
   Include at least: food = homodimer of the most abundant element; element abundances (`elem_rarity`) in real mode;
   plant growth (Lotka-Volterra coefficients, 0.32 sunlight factor); 0.3 heat fraction in Chem.react; metabolism
   scale `base_metab` vs RT units; assimilation efficiency 0.8/0.95; toxicity health loss; violence damage; decide
   period; harvest quantities; spoilage; birth thresholds; biome lookup tables.
2. For the top 5: a concrete physically consistent replacement (formulas, data sources), and how it connects to the
   rest of the matrix (what else must change so nothing becomes inconsistent).
3. Which of them block "trade emerges from physics" and "settlements/language/infrastructure emerge later".
Final answer: at most 8 lines.
