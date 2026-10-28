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
