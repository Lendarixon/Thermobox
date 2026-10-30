# B1 design: agent bodies made of real elements (Thermobox) — DESIGN ONLY, write one file

You are the designer. Repository: current directory (Thermobox, Python). Read code, do NOT edit any code.
Write exactly one file: `docs/BODY_DESIGN.md` (English). Finish with a 10-line summary.

## Owner's rule that decides every choice
Everything follows from ONE consistent physical/chemical system; no hard-coded conventions or special cases.
Trade must be a CONSEQUENCE of physics (bodies made of real elements, uneven resources, each agent valuing goods by its
own marginal need), never a market rule, bonus or trade-specific coefficient. Long-term vision: thermoeconomics +
praxeology; settlements, language, infrastructure must later emerge from the same properties.

## Current state (measured by the lead)
- Chemistry: `thermobox/chem.py`. `WorldConfig(chem_elements="real", n_elements=9, chem_canonical="fast")` uses
  `thermobox/data/real_elements.json` (H C N O F Si P S Cl, tabulated bond enthalpies, energy unit RT at 298 K).
  Works in the full Sim without the pool layer (1500 agents 48x48 runs at ~43 ticks/s with `decider="energy"`).
- Decider: `thermobox/decide_energy.py` (`choose`), every action valued in believed exergy (energy units); trade is
  already ONE action (`plan_trade`, partner accepts with its own beliefs at resolution in `sim._clear_market_energy`).
  Result: 0 trades, because every agent wants the same single good: energy (food homodimer).
- Metabolism: agent has scalar `a["energy"]`; `sim._consume` turns a compound's exergy into energy and EMITS all its
  atoms back to the cell; `a["sat"][i, elem]` is a decaying per-element "saturation" (a convention to remove).
- Ecology `thermobox/ecology.py`: per-cell element stock `eco.stock[cell, elem]` with capacity `eco.cap`, plants are a
  food homodimer of the most abundant element with Lotka-Volterra fluxes (conventions; leave them unless your design
  needs a minimal change), sunlight budget per cell.
- Births/deaths: see `sim.step` (around lines 1665-1960) and `_die`.
- Agent fields: `thermobox/contracts.py` (`AGENT_FIELDS`, `alloc_agents`; `MAX_ELEMENTS`).
- Known conventions list: `docs/CONVENTIONS.md`.

## What to design (concrete, implementable by another model in ~2 hours, opt-in flag)
1. Body state: per-agent element stock `body[e]` (in atoms/mass units of the chemistry) and a target composition
   derived from the genome within physiological ranges that come from real biochemistry (CHNOPS-like, explain the
   source of the numbers as world data, not tuning). Initial bodies, inheritance at birth (child takes atoms from parent
   — mass conserved).
2. Intake: consuming a compound adds its atoms to the body up to need; surplus atoms and products leave as real
   compounds/elements into the cell (mass conserved per element); energy gained = real reaction exergy, not a constant.
3. Upkeep and growth: body turnover loses atoms (to the cell) at a rate tied to metabolism; health/ability to reproduce
   limited by the most-deficient element relative to target (Liebig for the organism). Death by deficiency labelled as
   such. No new thresholds that only exist to make numbers look good; every coefficient must be either world data or
   derived (say which).
4. Valuation (THE key part): the decider's value of holding/consuming/receiving q units of compound c for agent i =
   believed exergy + marginal value of its atoms for i's own body deficit, both in the same energy units. Derive the
   element shadow price from the agent's own situation (e.g. the energy the agent would otherwise have to spend to
   obtain that element: harvesting/travel cost it believes, or the value of the growth/upkeep it unblocks), using ONLY
   the agent's beliefs/memory (no truth reads — see the "no truth access" rule in decide_energy docstrings). This must
   make complementary needs appear naturally between agents in element-poor and element-rich regions, so that
   `plan_trade` finds positive-surplus deals for both sides without any trade-specific term.
5. What the world generator must provide for this to matter (uneven element distribution by geology), stated as
   requirements (another task builds the generator).
6. Ablation definition: two runs that must differ (uniform resources OR single-element body) and the expected effect.
7. Interfaces: exact new WorldConfig field(s) (opt-in, default off so legacy hashes stay identical), new agent fields,
   and a list of PURE functions with signatures, docstrings, edge cases and 3-5 test cases each (they will be written
   by small local models, one function per task, max ~60 lines each, numpy/stdlib only), plus the integration points
   in sim.py/decide_energy.py (function names and what changes there).
8. Risks: population collapse, speed, determinism. Suggest the measurement that tells whether trade emerged
   (trades per 1000 ticks, partner surplus distribution).

Keep the document under ~350 lines. Be concrete: formulas, units, signatures. No code edits.
