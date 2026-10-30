# YOUR REPOSITORY ROOT IS: C:/Users/ninja/Desktop/Thermobox/.wt/B1c
Every file you read or write must be under C:/Users/ninja/Desktop/Thermobox/.wt/B1c (use relative paths from the current directory).
NEVER read or write anything under C:/Users/ninja/Desktop/Thermobox/ outside C:/Users/ninja/Desktop/Thermobox/.wt/B1c: that is another person's checkout.
Python for this copy: venv\Scripts\python.exe (relative; a link inside your root), env PYTHONPATH=C:/Users/ninja/Desktop/Thermobox/.wt/B1c, PYTHONIOENCODING=utf-8.

# B1: implement conserved CHNOPS bodies and private marginal values (Thermobox)

emode run_id: thermobox-playable-8h-20261030. You work ONLY inside the current directory (an isolated copy of the
repository with its own git). Python: `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe` with
`PYTHONPATH=<current directory>` and `PYTHONIOENCODING=utf-8`. Never write outside the current directory.
No network, no installs, no git push. You may run git status/diff locally.

## What to implement
Implement the design in `docs/BODY_DESIGN.md` (read it fully first; it is binding) with these lead decisions that
override it where they differ:
1. Formation thermodynamics now feeds agents without the pool (commit 4cbcc74 in `sim._consume_formation`:
   activation per elementary event; co-reactants assembled from the cell's element stock, mass conserved). Build the
   B1 intake on top of that path; do not reintroduce whole-meal prepayment or co-reactants from nowhere.
2. `body_model="chnops_v1"` must work together with `geography=True` (the game world uses it; geography only
   shapes element caps/stocks and movement). Allow geography in `Sim.__init__` for formation thermodynamics
   (keep rejecting the other layers as the design says). Check the ledger with geography on.
3. Keep `WorldConfig.body_model="off"` default: legacy hash (`scripts/accept.py --level hash`) and
   `scripts/energy_hash.py` (seed1 434939632baa13b3, seed2 20730d4f33874240, seed3 dc20c557f783bbc0) must not change.
4. Speed matters (it is a game): avoid per-agent Python loops over all agents; batch E-vector physiology; cache
   stoichiometry. Report ticks/s.
5. Owner's rule: no conventions, no trade bonuses, no thresholds tuned for results. Death labels describe the
   physical process (e.g. `deficiency:P` = a required element stock reached zero); do not invent damage categories.

## Files you may create/edit
`thermobox/body.py` (new, the pure functions A-K of design section 6), `thermobox/contracts.py`, `thermobox/sim.py`,
`thermobox/decide_energy.py`, `thermobox/genetics.py`, `thermobox/knowledge.py` (adapter only if needed),
`thermobox/data/body_chnops_v1.json` (new, world data with provenance from the design),
`tests/test_body.py` (new: the pure-function cases from design section 6 + conservation + no-truth + determinism),
`scripts/body_trade_check.py` (new), `reports/p8h_B1_body.md` (new).

## Measurement script `scripts/body_trade_check.py`
Runs `WorldConfig(decider="energy", chem_elements="real", chem_canonical="fast", n_elements=9, geography=True,
body_model="chnops_v1")` with `Sim(cfg, thermodynamics="formation")`, args `--seeds --ticks --size --ablation`
(`none` | `uniform` = spatially uniform per-element resources with identical global totals | `single` = body needs one
element only, preserving birth-unit mass). Prints JSON per seed: alive over time, births, deaths by cause,
committed trades, `1000*trades/ticks`, trades per surviving agent-tick, partner-surplus stats for both sides,
limiting elements, ticks/s, ledger mass/energy errors.

## Acceptance (the lead re-runs everything)
1. `python -m pytest tests/test_body.py -q` passes; `python scripts/accept.py --level hash` prints match;
   `python scripts/energy_hash.py` prints the three hashes above.
2. `python scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium` : population survives (alive > 0
   at t=1000 on all seeds), ledger mass error < 1e-3 relative.
3. Report trades with and without ablations honestly (zero is an acceptable honest result; say where the chain
   need -> partner -> valuation -> deal breaks, using the logged reasons).
Write `reports/p8h_B1_body.md` with all measured numbers. Finish with at most 10 lines.
