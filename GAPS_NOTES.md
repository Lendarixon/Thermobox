# Spec gap verification

Scope: six Gemini audit claims, checked against local source before edits.
Public Sim API and SoA layout retained; no UI edits, installs, network or git.

| Item | Status | Evidence / next step |
| --- | --- | --- |
| Vigilance | done | Confirmed absent. genetics.vigilance derives watchfulness from perception/caution. Local attack cues and visibility affect decisions; seizure detection changes guard and attacker noise. Decision and 500-contest regression tests pass. |
| A_INVEST | done | Constant existed but no utility/resolver. Paid repeated study updates durable L2 on personally held goods. Belief uncertainty/yield/time preference set utility. Dispatch, privacy, persistence, invalid-input and physical-ledger tests pass. |
| Need-directed attention | done | Writes depended on memcap only. Hunger prioritizes food/place precision; injury prioritizes safety facts. Unrelated facts become coarser when hungry. Actual memory-error and scalar/batch parity tests pass. |
| Toxicity | done | Audit is a wording issue: sim.step already adds 0.1*exposure metabolism and 0.0005*exposure health damage. Ecology._biology reduces sunlight-limited growth by 1/(1+0.025*toxic_load). Direct agent-cost and conservative growth tests pass; no toxicity code change. |
| Folding / object interface | done | Confirmed absent. Obj views, demonstrated-use promotion and opaque search blocks implemented. Promotion, failed-use exclusion, search work, physics, assembly-scale and pickle tests pass. |
| Cell budget | partial | Agent regulator exists and its static-cell regression passes. Dynamic cell count refused: cell ids index fixed stock/bio/waste, neighbor topology, memories, settlements and locations. Safe adaptive remeshing is outside this bounded change. |

## Measurements

Before: 339 passed, 1 xfailed (190.72 s). Warm 64-tick run starting at
20,000 agents: 5.057 tps, 11,760 alive at endpoint (not constant-population throughput).
Seed 1 reached 3000 ticks / 2000 alive; baseline measurement script then tried
a duplicate snapshot and stopped before seeds 2-3. Script corrected; no claim
of a complete three-seed before run. Final acceptance will cover all three.
First after run: 4.704 tps (failed speed gate). Profile showed per-agent sensor
dispatch overhead. Independent harvest observations now batch through the same
scalar kernel; a regression verifies all agent arrays and RNG state exactly.
20 new gap tests and 41 chemistry/combat/performance smoke tests passed.
Final after: pending. Performance excludes compilation and uses the same setup before/after.
All regression tests, especially conservation and privacy, remain unchanged.

## Investment and vigilance boundaries

Investment costs 2*base_metab free energy (all heat), leaves matter untouched,
and performs two noisy study trials on a held good. Its return is durable L2
weights and property memory, not guaranteed profit or privileged property truth.
No institutions, extra genes, upgrades or SoA fields were introduced.
Vigilance=(percept_byte+255-risk_byte)/510. It weights remembered danger and a
sampled co-located agent's public attack stance. Victim threat-detection chance
is 0.25+0.75*vigilance; detection changes guard by +/-10%. Attacker observation
noise shrinks with vigilance. Completed attacks still identify the attacker and
record danger for every victim, preserving the existing post-attack contract.

## Physical and search semantics

Chem.FOLD_USES=8 successful react calls involving a compound and stability >=0.6
promote it to a primitive token. Candidate generation alone never counts as use.
Obj is an immutable common view from Chem.object(compound_id_or_reaction).
Compound views describe atom inputs and compound output; reaction views describe
stoichiometry and weighted output properties; folded views describe reuse of an
already-existing cid, with zero additional assembly energy cost. Reliability is
stability for compounds/primitives and 1 for a validated deterministic reaction.
These views do not execute reactions or supply inventory.

Default candidate search treats promoted compounds as opaque units: it omits
constituent-atom pool expansion and internal split/order searches while retaining
whole-block joins. expand_folded=True explicitly reopens internal searches.
Full graphs, stoichiometry, energy validation and MAX_ATOMS remain physical.
assembly_index(cid, folded=True) measures joins above the current primitive scale;
default assembly_index and assembly_max keep the original atom-scale definition.
Folding therefore reduces structural search work, not the physical atom limit,
and does not claim higher observed assembly_max or faster wall time by itself.
