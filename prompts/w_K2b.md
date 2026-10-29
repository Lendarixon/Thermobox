Task K2b: fix the bond barrier so it uses the bonds a reaction actually breaks and forms (K2 used the symmetric difference of bond-TYPE multisets, which gives w = 0 whenever an exchange keeps the same bond types; reports show 30-70% of zero barriers come from that).

Read: thermobox/chem.py (`barrier` mode "bonds", `_bond_types`/multiset code from K2, `_reaction`, `exchange_reactions`, `contact_routes`, `candidate_reactions`), thermobox/chem_contact.py (`iter_exchange_products`), tests/test_barrier_bonds.py, scripts/ambient_from_stability.py (how barriers are used).
Edit/create ONLY: thermobox/chem.py, thermobox/chem_contact.py, tests/test_barrier_bonds.py.

Rule (barrier="bonds" only; legacy mode bit-identical):
- Per-bond dissociation energy e(type) as in K2 (minus the per-bond term of the energy law; physics mode: physics bond energy).
- Exchange reactions (from `iter_exchange_products`): the operator cuts bond A (order oa) and bond B (order ob) and forms two single bonds. Make the iterator also yield the four involved bond types (add a new generator or an optional flag; keep the old call signature working). w = max(0, min(e over those 4 bonds)). E_TS = max(H_R, H_P) + w; barrier = E_TS - H_R. Detailed balance holds because the reverse exchange involves the same 4 bonds.
- When the same stoichiometry arises from several bond pairs, keep the reaction with the LOWEST barrier (fastest path); today the first one wins.
- Pure association / dissociation (a reaction that only forms or only breaks bonds; e.g. joins in contact_routes / candidate_reactions, atom decomposition): w = 0 (the transition state is the separated fragments), so barrier = max(0, dH).
- Any other reaction where the involved bonds are not known: keep the K2 type-difference rule, but if the multisets are equal use w = max(0, min e over the reactants' bonds) instead of 0 (some bond must break). Document which operators fall here.
- Store the 4 involved bond types on the Reaction only if cheap; otherwise compute inside exchange_reactions. Caches must include the barrier mode.
Tests (update tests/test_barrier_bonds.py; keep the legacy-equality test): detailed balance for exchange reactions computed in both directions via exchange_reactions(products...) where the reverse is enumerable, else via the documented formula; w == min of the 4 involved bonds on a hand-built exchange; duplicate stoichiometry keeps the minimum barrier; association has barrier max(0, dH); legacy mode unchanged; `scripts/accept.py --level hash` matches.
Then run `scripts/ambient_from_stability.py --seeds 1,2,3 --out reports/ambient_T_k2b.json` and include its printed lines in your answer (do not edit that script).
Python: venv python, PYTHONPATH=repo root, PYTHONIOENCODING=utf-8, NUMBA_CACHE_DIR=.numba_cache_K2b. No git commands. Answer in at most 10 lines.
