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
of a complete three-seed before run. Final acceptance covers all three.
First after run: 4.704 tps (failed speed gate). Profile showed per-agent sensor
dispatch overhead. Independent harvest observations now batch through the same
scalar kernel; a regression verifies all agent arrays and RNG state exactly.
The first complete after viability run passed: seeds 1/2/3 ended at
1958/2000/1862 alive (minimum alive 964/998/793), preserved under
reports/gaps_first_after. Those runs preceded the final performance-only edits.

Frozen-source after speed: **5.164 tps**, 64 ticks from 20,000 initial agents,
cap 40,000, seed 1, ending with 11,466 alive. Same configuration as the 5.057
before measurement; neither number is constant-population throughput.
Final full suite: **456 passed, 1 expected xfail**, 204.10 seconds. This includes
31 new gap/performance cases and 86 cases added by concurrent standalone work.
Final three-seed rerun passed on the frozen source:

| Seed | Alive at 3000 | Minimum alive | Invest actions | Folded primitives | Relative mass drift | Relative energy error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1958 | 964 | 313 | 714 | -1.0341e-6 | 1.0357e-9 |
| 2 | 2000 | 998 | 994 | 0 | -1.0158e-6 | 1.9920e-9 |
| 3 | 1862 | 793 | 135 | 0 | -8.9462e-7 | 9.3740e-10 |

All survival gates (alive >=300) pass, including minimum populations. Folding
is conditional on demonstrated stability/use: seeds 2-3 produced no promotions.
After the performance edits, actions, endpoint metrics and ledgers exactly match
the first complete after runs for all three seeds. The performance work changed
execution cost, not those measured simulation outcomes. Compilation is excluded;
initialization is excluded; normal metrics and full resolution are included.
No timing regulation or reduced decision frequency was enabled.

Runner: the requested venv launcher points to a missing Python312 installation.
Used the authorized fallback
C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
with PYTHONPATH=C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages.
NUMBA_CACHE_DIR is project-local .numba_cache; serial kernels use no fastmath.
Reproduce with scripts/gaps_check.py after; it checks the speed gate before
spending time on viability and then checks all three survival/conservation gates.
reports/gaps_after/source_sha256.json records the measured core source hashes.
Additional standalone modules/tests appeared from concurrent local work after
that manifest; they do not alter the imported simulation core. The final full
suite includes them. All 13 measured core hashes still match at closure.
All regression tests, especially conservation and privacy, remain unchanged.

Acceptance artifacts: reports/gaps_acceptance.json, reports/gaps_after/*.json,
reports/gaps_final.log and reports/gaps_tests_final.log. scripts/gaps_finalize.py
verifies source hashes, unchanged post-performance outcomes and acceptance gates.
The finalizer completed successfully; early UTF-16 logs were losslessly decoded
and non-ASCII diagnostics escaped so all gap logs are ASCII.

To retain the speed gate, bounded performance changes batch independent harvest
and meal observations, reuse the yield-memory mask, avoid duplicate unique-id
work, and batch social group filtering. Publication-slot selection uses the same
first-max rule, including NaN behavior. Repositories scan expiry once per
(tick,horizon), which preserves publication/expiry boundaries. Exact validated
stoichiometry is cached with fresh copies; type/id/count checks still run before
cache lookup. Scalar thermodynamic comparison retains NumPy's original
1e-12 + 1e-12*abs(claimed_dG) tolerance. Impossible barter skips unused belief
work while consuming exactly the original quote RNG draws. Empty matching
preserves the original zero-draw behavior. Regression tests cover these paths.

## Investment and vigilance boundaries

Investment costs 2*base_metab free energy (all heat), leaves matter untouched,
and performs two noisy study trials on a held good. Its return is durable L2
weights and property memory, not guaranteed profit or privileged property truth.
No institutions, extra genes, upgrades or SoA fields were introduced.
Existing agent regulation limits future births and rotates the serviced decision
cohort; it does not delete living agents or resize any cell arrays.
Vigilance=(percept_byte+255-risk_byte)/510. It weights remembered danger and a
sampled co-located agent's public attack stance. Victim threat-detection chance
is 0.25+0.75*vigilance; detection changes guard by +/-10%. Attacker observation
noise shrinks with vigilance. Completed attacks still identify the attacker and
record danger for every victim, preserving the existing post-attack contract.

## Physical and search semantics

Toxic exposure is the quantity-weighted mean waste toxicity times
(1-toxres_gene); the biological growth penalty uses total quantity*toxicity load.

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
