Task C1: design document for an energy-based agent decider. Write ONLY docs/DECIDER_ENERGY_DESIGN.md (it exists; replace its placeholder). Do not edit code. TOOLS: file read/search/edit only; do NOT run shell commands (they are denied and end your run).

Project rule: everything follows from one consistent physical/chemical system (energy, mass, chemistry as graphs). Today the agent decider in thermobox/sim.py (the function building `u = np.full((n, N_ACTIONS), -30.0)`, about lines 715-960) is a hand-built utility: docs/CONVENTIONS.md Part 1 classifies 102 of its 107 numbers as conventions (class C).

Inputs (read these, with line ranges for sim.py; do not read all of sim.py):
- docs/CONVENTIONS.md (Parts 1 and 2; Part 3 only for world_pool.py rows).
- reports/action_returns/seed1.md: MEASURED realized energy change per action window (seed 1, 500 ticks): CONSUME +9..+10, every other action about -4.3 (= metabolism over one decision period); HARVEST pays only later through CONSUME.
- thermobox/sim.py decider (lines ~715-960) and the agent memory kinds in thermobox/contracts.py (K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_PRICE ...).
- thermobox/world_pool.py: the private rules `_afford` / `_afford_honest` (about lines 820-900 and 1555) for heat/take/put.

Design (concise, about 2-4 pages):
1. The single rule: value(action) = E_belief[delta own energy over horizon H] - energy cost of the action, computed only from the agent's own memory (no truth access). Define H and discounting from the genome only (G_TIMEPREF), risk handling from G_RISK only. Say how multi-step plans (harvest then consume, move then harvest) get value without hand weights (e.g. value of held matter = believed extractable exergy).
2. For each of the 15 actions in contracts.py and for pool heat/take/put: the energy-delta estimate, which memory it reads, its true physical cost. Mark actions whose value cannot yet be expressed in energy (e.g. TELL, IMITATE, MATE) and propose the least-convention option (e.g. value via expected information gain converted to energy through the agent's own past returns), labelled as open.
3. Table: which C-rows of CONVENTIONS Part 1 disappear, which become derived, which remain (and why).
4. Implementation plan behind a flag `decider="energy"` with the legacy decider untouched by default; tests (no truth access; legacy hash unchanged; the CONSUME/HARVEST chain chosen when hungry with food nearby; agents survive on seeds 1-3 at 300 agents, reported honestly, never tuned to pass).
5. Risks: what may break (exploration, starvation spirals, cost of computing beliefs) and cheap mitigations that are not new conventions.
Cite file:line for every claim about current code. Answer in at most 8 lines.
