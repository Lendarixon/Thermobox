# Emergence continuation - 2026-10-28

Status: 5000-tick viability and violence gates pass on all five seeds;
metric regressions fixed; 189 tests pass; 20k throughput passes at 5.139 tps.
Assembly crossed 6 only on seed 1 (9); the other seeds reached 5..6.
Scope: population viability, receipt-based marketability, violence, assembly.
Public Sim API, play.py, ui/, and conservation tolerances must remain unchanged.
No installs, network, commits, or external workers.

## Matched 5000-tick evidence (1000 initial, 48x48, safety limit 2000)

| Seed | Alive before | Min before | Alive after | Min after | Generation after | Violence after | Assembly after |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 320 | 29 | 1664 | 988 | 18 | 4.517% | 9 |
| 2 | 1447 | 265 | 1892 | 998 | 18 | 8.746% | 6 |
| 3 | 36 | 13 | 1570 | 749 | 18 | 3.458% | 5 |
| 4 | not rerun | not rerun | 1979 | 995 | 20 | 9.786% | 6 |
| 5 | not rerun | not rerun | 1851 | 993 | 20 | 9.319% | 6 |

The supplied 3000-tick endpoints (31/725/14 alive) were reproduced on the way
to the matched 5000-tick baselines. They are not the same measurement horizon.
Before: 179 tests passing; recent most_traded_share often 0; assembly_max=3..5
at 3000 ticks (seed 1 eventually reached 11 while population nearly collapsed).
Required final campaign: seeds 1..5, 5000 ticks, 1000 initial, >=300 alive.
Violence target: 2..10 percent of cumulative deaths on most seeds.
Performance gate: >=5 ticks/s at 20000 initial, with normal metrics.

## Reproduction

The venv launcher references a missing Python312 installation. All validation
used the requested cached-runtime fallback, without installs. Reproduce in cwd:

```powershell
$env:PYTHONPATH='C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages'
$env:NUMBA_CACHE_DIR='C:\Users\ninja\Desktop\Thermobox\.numba_cache'
$env:OPENBLAS_NUM_THREADS='1'
$env:NUMBA_NUM_THREADS='6'
$env:OMP_NUM_THREADS='6'
& C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m pytest -q -p no:cacheprovider --basetemp=reports/emergence_repeat_tests
& C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts/emergence_check.py --ticks 5000 --agents 1000 --seeds 1 2 3 4 5 --out reports/emergence_repeat
& C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe headless.py --ticks 64 --agents 20000 --seed 1 --out reports/emergence_repeat_20k
```
Artifacts will be written under reports/emergence_continuation/.
Read DECISIONS.md, DESIGN_NOTES_BALANCE.md, PERF_NOTES.md, original mission,
and the diff from the performance commit before editing implementation.

## Findings and checkpoints

- Initial review: fertility was reduced fourfold and delayed to age 96;
  ecology and food decisions need measurement before attributing collapse.
- Memory search found no Thermobox-specific entry.
- Baseline suite rerun: 179 passed in 13.65 s; tests_before.log.
- Baseline seed 1 at tick 1750: 84 alive, mean energy 61.30, mean occupied
  biomass 12.87. Local food exists; the 75-unit fertility gate rarely opens
  below the 80-unit feeding target. Fertility gate now 55, attempt rate .006
  (from .003), maturity unchanged (96 ticks), all birth payments unchanged.
- First fertility-only pilot: seed 1 at tick 2000 has 1702 alive and
  generation 10. No food flux, metabolism, slot limit, or death rule changed.
- Menger audit: recent zero was often real inactivity (only 30 total seed-1
  trades in the old 3000-tick run), not necessarily missing provenance.
  Found an actual undercount: same-tick top-up reset the timestamp of older
  receipts. FIFO receipt lots now preserve eligibility and exclude churn.
  most_traded_share/cid now use cumulative actual resales; recent share/cid
  and volume remain explicit. Stability uses completed active 256-tick bins;
  inactive bins do not become evidence of stability. No money is prescribed.
- Completed baseline 5000-tick reruns, seeds 1/2/3: alive 320/1447/36;
  minima 29/265/13. Sources frozen in baseline/; JSON and logs in before/.
- Fertility-only seed 1 at 5000: alive 1687, minimum 972, generation 17,
  violence 3.94 percent, cap ticks 0, assembly 6. Raising survival alone
  did not open assembly growth. Artifacts: candidate/seed1.json.
- Added a physical mineral/organic contact route in Sim's ambient chemistry:
  probability .25 per staggered cell visit, at most two actual stock atoms
  offered, debit only atoms used. Remaining sunlight pays synthesis after
  biology. This exposes seed elements beyond the single selected food.
  No target assembly value or discovery-counter change was added.
- Performance pilot with concurrent runs: 4.468 tps at 20k/64 ticks, below
  gate. Profile: reaction proposal and market valuation dominate. Cached
  immutable reaction thermodynamics and compiled numeric market aggregation;
  fresh mutable Reaction maps and RNG order are preserved.
- Full suite after mineral-contact and audit changes: 186 passed in 20.71 s.
  New tests cover each-element conservation and sunlight bounds, FIFO use,
  quiet windows, stability denominators, and optimization equivalence.
- Current campaign: mineral.log / mineral/seedN.json, incremental every 250
  ticks, five seeds x 5000. Intermediate files are checkpoints, not completion.
- Mineral-contact-only seed 1 still had assembly 5 at tick 4500. Found a
  second chemical bottleneck: maximally bonded feed dimers had no free
  attachment site. Candidate rules now permit addition at a double/triple
  bond: lower its order once and form an intermolecular bond. Connectivity,
  valence, atoms and actual formation-energy payments remain enforced.
- Addition campaign: addition.log / addition/seedN.json. This supersedes
  mineral-only results as a candidate, pending complete validation.
- Seed 1 addition run completed 5000: 1664 alive, min 988, generation 18,
  18087 births, 17423 deaths (787 violent), assembly 9, zero cap ticks.
  Relative mass drift -1.533e-6, energy residual +0.10356 (46.08e6 input).
- Updated 20k/64-tick headless measurement: 5.026 tps, 11712 alive at end;
  tick 32 still had 19935 alive, cumulative throughput 5.022 tps. No budget
  regulation. perf20k_addition.log retains the full measurement.
- Smaller survival regression: seed 3, 8x8, 28 initial, 1600 ticks: baseline
  2 alive / 14 births; current 39 alive / 110 births. New regression requires
  replacement generations, >=20 survivors, and no contact with slot limit.
- Audit death cleanup now indexes the dead agent's receipts instead of
  scanning all traders. Repository upkeep batches distinct recipients while
  retaining float32 store rounding and repository order. Both are physical
  no-ops; the running addition campaign predates these two optimizations.
- Higher safety-limit comparison (seed 4, cap 4000) is running separately.
- Seeds 1..3 addition run completed; sequential process stopped before
  duplicate seeds 4/5. Remaining runs: after_seed4.log and after_seed5.log.
- Higher-cap seed 4 finished: 1968 alive, generation 21, cap ticks 0,
  violence 10.22 percent, assembly 6. This is a comparison, not a substitute
  for the required cap-2000 seed-4 endpoint.
- Nine focused audit/chemistry tests also pass with NUMBA_DISABLE_JIT=1.
- Final complete suite: 189 passed in 22.47 s. Original tests and their
  conservation tolerances are unchanged. Public Sim API, contracts.py,
  play.py and ui/ are unchanged. No own simulation/test processes remain.
- Final isolated throughput: 5.139 ticks/s over 64 ticks at 20000 initial,
  including normal metrics and cache load; tick 32 had 19935 alive and
  cumulative 5.158 ticks/s. Initialization excluded as in headless.py.
- Required seed-4 cap-2000 run spent 32/5000 ticks at the limit; other seeds
  spent zero. Its endpoint 1979 compares with 1968 at cap 4000. The limit
  can suppress individual births, but does not pin the population trajectory.
- Limits: seed 1 alone crossed assembly 6 in this campaign. Chemistry can
  construct larger graphs (existing tests exercise 24 and 65 atoms), but
  continuing complexity growth on every seed is not established. Seed 1's
  old 5000-tick assembly was 11 despite near collapse; do not call the new
  value 9 a universal improvement. Most resales are sparse and leadership
  changes: a stable monetary medium is not established. Pollution remains
  positive and longer-than-5000-tick ecological stability is unmeasured.

## Final validation

All main runs: seed 1..5, 5000 ticks, 1000 initial, 48x48 cells,
2000 safety slots, default decisions/metrics, no budget regulation.

| Seed | Alive before -> after | Min before -> after | Births | Generation | Violence deaths / total | Violence | Cap ticks | Assembly before -> after |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 320 -> 1664 | 29 -> 988 | 18087 | 18 | 787 / 17423 | 4.517% | 0 / 5000 | 11 -> 9 |
| 2 | 1447 -> 1892 | 265 -> 998 | 21552 | 18 | 1807 / 20660 | 8.746% | 0 / 5000 | 6 -> 6 |
| 3 | 36 -> 1570 | 13 -> 749 | 15201 | 18 | 506 / 14631 | 3.458% | 0 / 5000 | 3 -> 5 |
| 4 | n/a -> 1979 | n/a -> 995 | 23132 | 20 | 2168 / 22153 | 9.786% | 32 / 5000 | n/a -> 6 |
| 5 | n/a -> 1851 | n/a -> 993 | 21852 | 20 | 1957 / 21001 | 9.319% | 0 / 5000 | n/a -> 6 |

Marketability uses actual received-then-resold quantities, with FIFO
debits for use, loss and seizure. Same-tick churn is excluded.
Historical leader/share persist through inactivity; recent volume/share
remain separate. Stability is the fraction of completed active 256-tick
bins led by the historical leader. The bin count is its denominator.

| Seed | Leader cid | Resale share | Stability | Active bins | Resold units | Recent resold units | Material classes | New classes / 256 ticks | Max atoms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 4 | 25.601% | 15.385% | 13 | 26.9859 | 0.758557 | 491 | 21 | 12 |
| 2 | 2 | 66.708% | 53.333% | 15 | 8.53858 | 0 | 338 | 11 | 8 |
| 3 | 1 | 29.835% | 12.500% | 8 | 12.6709 | 3.46013 | 314 | 10 | 8 |
| 4 | 0 | 21.262% | 5.263% | 19 | 43.8592 | 3.55966 | 453 | 13 | 8 |
| 5 | 2 | 29.926% | 26.667% | 15 | 32.1399 | 2.41571 | 329 | 4 | 8 |

Endpoints >=300: 5/5; every-tick minima >=300: 5/5.
Violence 2..10% of deaths: 5/5. Assembly >6: 1/5.
Max absolute relative mass drift: 1.9665e-06.
Max absolute energy residual: 0.249307; relative to input: 5.4103e-09.

Safety-limit comparison: seed 4 with 4000 slots ended at 1968 alive,
min 995, generation 21, zero ticks at 4000.
This supports an ecological equilibrium near 2000, rather than a
population following available slots. It does not establish
indefinite stability under accumulating pollution.

20k initial / 40k slots / seed 1 / 64 ticks: 5.139 ticks/s (12.453 s),
11712 alive at tick 64. Normal metrics enabled; auto-budget off.
This matches the earlier 64-tick throughput method; it is not a claim
that the 48x48 ecology supports 20000 agents indefinitely.

Artifacts: reports/emergence_continuation/summary.json contains full
seed summaries, source fingerprints, ledger residuals and trajectories.
Before sources are frozen under baseline/; required after endpoints
come from addition/seed1..3.json and after_seed4/seed4.json,
after_seed5/seed5.json. Intermediate/cancelled variants remain labeled.
Assembly growth is measured material, not unmade interned candidates.
A sustained, stable monetary good is not established by a high share
alone: use the reported resold quantity and active-bin stability.

## Polish verification and metric interpretation (2026-10-28)

Independent seeds 7/8, 1000 initial / 5000 ticks reproduce alive 1854/1539,
violence 6.503471%/3.782636%, and assembly 6/6. Corrected historical spatial
price CV is 0.627811948/0.448033831 over 68/49 comparable pairs. The old
24-tick trade list was too sparse to compare pairs across cells. The extended
metric now accumulates volume-weighted realized prices per pair/cell, preserves
price_cv_cells_recent and reports coverage. It is historical dispersion with
time effects, not a claim about simultaneous arbitrage opportunities.

Seed 7's resale leader is staple food cid 27, directly consumed. Seed 8's
leader is raw element cid 2, zero exergy, never consumed directly. Its 94.59%
historical share (100% recent) covers only 9.285803 total resold units and
3/10 active leadership bins. This is a candidate resale intermediary, not
demonstrated stable Menger-style money; seed 7 instead shows staple-food
circulation. report.md now names the good, role, exergy and actual consumed
units. Absolute ledger residuals remain exposed, with relative drift separate.

Sim has no MAX_ATOMS ceiling. Seed 8's largest observed 8-atom graph has
assembly 3, while some 7-atom graphs have assembly 6. A synthetic endpoint
contact probe finds 134 larger-product candidates, 124 within 4 energy/unit,
all within 55. All 12 largest sampled observed compounds have free sites.
A global size/valence/energy cutoff is not the explanation for this sample.
Local availability, sparse encounters, fragmentation, learned utility and
survival tradeoffs remain plausible bottlenecks; profitability and causality
were not measured. No clean isolated chemistry fix was found; flows/rules
were preserved. See POLISH_NOTES.md and reports/polish_seed7, polish_seed8.
