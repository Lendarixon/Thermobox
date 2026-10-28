# Spec gap verification

Scope: six Gemini audit claims, checked against local source before edits.
Public Sim API and SoA layout retained; no UI edits, installs, network or git.

| Item | Status | Evidence / next step |
| --- | --- | --- |
| Vigilance | partial | Confirmed absent. Derived from perception/caution; decision cues, visibility noise, and combat detection implemented; tests pending. |
| A_INVEST | partial | Constant existed but no utility/resolver. Paid repeated study now updates durable L2 on personally held goods; tests pending. |
| Need-directed attention | partial | Writes depended on memcap only. Hunger now prioritizes food/place precision; injury prioritizes safety facts; tests pending. |
| Toxicity | done | Audit is a wording issue: sim.step already adds 0.1*exposure metabolism and 0.0005*exposure health damage. Ecology._biology reduces sunlight-limited growth by 1/(1+0.025*toxic_load). Regression tests pending. |
| Folding / object interface | partial | Confirmed absent. Obj views, demonstrated-use promotion and opaque search blocks implemented; tests pending. |
| Cell budget | partial | Agent regulator exists. Dynamic cell count refused: cell ids index fixed stock/bio/waste, neighbor topology, memories, settlements and locations. Safe adaptive remeshing is outside this bounded change. Regression test pending. |

## Measurements

Before: 339 passed, 1 xfailed (190.72 s). Warm 64-tick run starting at
20,000 agents: 5.057 tps, 11,760 alive at endpoint (not constant-population throughput).
Seed 1 reached 3000 ticks / 2000 alive; baseline measurement script then tried
a duplicate snapshot and stopped before seeds 2-3. Script corrected; no claim
of a complete three-seed before run. Final acceptance will cover all three.
After: pending. Performance excludes compilation and uses the same setup before/after.
All regression tests, especially conservation and privacy, remain unchanged.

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
