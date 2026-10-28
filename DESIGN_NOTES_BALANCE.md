# Thermobox balance investigation

Scope: sim.py, ecology.py, genetics.py, diagnostics and balance regression
tests. contracts.py, play.py and ui/ are outside this worker's edits. The
public Sim API and agent array layout are unchanged. No installs or network.

## Evidence and causes

The supplied 2000-tick seed-1 report has zero survivors, 100 births, 1100
deaths, 15 trades and 36 interned compounds. The instrumented baseline
reproduced those cumulative counts at tick 1000: every death was starvation,
not toxicity, age or violence. Only 20 classes had actually been observed in
material; candidate construction can intern graphs that never get made.
At tick 100 there were 288 alive, at 200 only 71, and at 600 zero.

Baseline biology supported K=.2*mineral capacity with rate .08. For seed 1
the selected edible dimer has 3.129533 exergy per molecule and local mineral
capacity averages 38.60. Maximum plant growth was therefore only about
.154 molecules/cell/tick, or .34 assimilated energy at midpoint assimilation,
before grazing. An agent needs about 1.06 energy/tick including genes.
Stripping 90 percent of an already small patch makes its next harvest even
less productive. Initial biomass was also inherited from a different
abundance-selected element, rather than initialized against the chosen food.

Consumed atoms entered waste, but roots could only use mineral stock. There
was no routine return of that nutrient waste to stock. Reproduction then
split off newborns with only ten ticks of energy, little knowledge and no
food. Meanwhile consumption and harvest had positive utilities proportional
to supply even with no hunger, crowding out other activities. Simply making
more food without correcting that decision logic would preserve a population
of almost exclusively eat/harvest agents.

Ambient chemistry needed a whole molecule at each site. Diffusion and small
spoilage emissions typically left less than one, disabling reactions. It
also checked formation-energy activation without covering positive product
exergy, and independently reused the entire sunlight budget after biology.
The total-energy adapter could close its ledger by recording negative
environmental heat in that case; a closed sum alone was insufficient.

## Changes and their physical accounting

- Established biomass starts at .2*capacity plants and .02*capacity grazers
  for the selected edible element. These are initial matter and chemical
  energy included in both initial ledgers, not continuing free grants.
- Plant K is .8*capacity, growth rate .16, and dormant recolonization flux
  .002*K. Every new food dimer consumes two actual nutrient atoms. Growth
  is limited by nutrients and local sunlight divided by food exergy.
- Two percent of elemental waste weathers back into stock per tick. This
  transfers existing atoms; it creates neither matter nor energy. Existing
  external mineral regrowth still appears in mass_influx.
- Hunger targets an 80-unit reserve and declines to zero with sufficient
  energy. Consumption utility then falls instead of staying dominant.
  Comfortable agents value minerals, barter and experiments. Mineral
  collection is limited to 35 percent of carry capacity to retain food room.
- Child endowment changes from 10 to 24, still paid entirely by the parent;
  the simulation fertility gate changes from 60 to 75. The separate two-unit
  birth heat cost, convex gene costs, mutation and lifespan remain unchanged.
- Ambient reactions accept material concentrations of .05 and use a
  fractional stoichiometric extent. Both consumed and produced quantities
  are scaled by the same extent. Available sunlight pays activation,
  formation requirements and any positive chemical-exergy increase.
  Biology has first claim on the same local sunlight supply. Unused energy
  is dissipated; it is never banked for a later tick.
- In Sim, ambient cells are staggered over 64 ticks to bound reaction work.
  This is a slower physical contact rate, not a change to discovery or
  plateau bookkeeping. Agent experiments still execute on decision turns.
  Only actual material observations call note_new_class. The unchanged
  plateau definition checks the last quarter of elapsed time.
- A private Metrics subclass in sim.py batches the unchanged adoption test
  across agent arrays. Four-slot waste storage uses scalar scans instead of
  allocating numpy search arrays for every fragment. Reference-equivalence
  tests cover adoption records, spread times, storage, eviction and mineral
  quantities; these optimizations do not alter physical rules or RNG draws.

No population floor, resurrection, forced trade, forced discovery, money,
extra inventory, reduced gene cost or weakened conservation check was added.

## Reproduction and diagnostics

Use the project venv interpreter if it works. In this workspace its launcher
references a missing Python312 installation; the requested fallback works:

```powershell
$env:PYTHONPATH='C:\Users\ninja\Desktop\Thermobox\venv\Lib\site-packages'
& C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts/diag.py --ticks 3200 --out reports/balance_seed1.json
& C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m pytest -q -p no:cacheprovider --basetemp=reports/balance_pytest_final
```

diag.py uses a subclass to count deaths, generations, food assimilation,
reaction debits, environmental capture, heat and food availability. It adds
no RNG draws or decisions. Per-1000-tick JSON windows contain cumulative
population/birth/trade counts, interval death causes and interval energy
flows. Environment_capture_net is net chemical storage, which can be
negative when environmental bonds dissipate. Metabolism/combat/overflow
heat is the remainder after the separately measured heat flows. Death-store
heat is a subset of explicit payments, not an additional sink. Reaction
store debit and food assimilation are transfers, not new boundary energy.
Per-100-tick progress includes actual discovered classes; the final JSON
retains plateau samples. The sibling CSV and Markdown export normal metrics.
The native Metrics mass_drift column is an absolute mass difference; the
diagnostic ledger explicitly supplies both relative mass_drift (the <1e-3
acceptance quantity) and mass_drift_absolute. Do not compare those units.

## Validation results

Like-for-like seed-1 checkpoint (48x48 cells, 1000 initial, cap 2000):

| At tick 1000 | Before | After |
| --- | ---: | ---: |
| Alive | 0 | 2000 |
| Minimum alive, ticks 0..1000 | 0 | 1000 |
| Births | 100 | 2606 |
| Deaths | 1100 | 1606 |
| Starvation deaths | 1100 | 1371 |
| Age deaths | 0 | 233 |
| Combat deaths | 0 | 2 |
| Trades | 15 | 2236 |
| Highest generation | 1 | 5 |
| Interned compounds (includes unmade candidates) | 36 | 879 |
| Materially observed classes | 20 | 114 |
| Chemistry plateau | true | false |
| Pollution | 0.62158 | 24.73626 |
| Food assimilated, energy | 42471.21 | 2045736.34 |
| Net environmental chemical capture, energy | 76491.06 | 2727910.92 |
| Relative mass drift | -2.55e-8 | -1.06e-7 |
| Energy closure residual, energy | -2.74e-6 | 0.05336 |

Artifacts: reports/balance_before.json and reports/balance_seed1.json.
The latter is the first 1000-tick window before the equivalent batching
optimization. Its exploratory continuation was stopped; it is not labeled
a completed 3200-tick run. The optimized independent validation uses
reports/balance_validated.json, with its own CSV, Markdown and progress log.

An additional dense seed-2 check (8x8, initial 60, cap 120) completed 3200
ticks: alive 72, minimum 53, births 601, deaths 589, maximum generation 12,
trades 447, observed classes 83, pollution 27.39, relative mass drift
-7.26e-7 and energy residual -0.09084. Every 1000-tick plateau check was
false. It had ten seizure decisions and zero combat deaths; this small check
does not establish behavior at the requested 1000-agent scale for seed 2.

All 158 current workspace tests passed, including the original conservation
checks and five new regression/equivalence tests. No existing test was
weakened or edited. The first suite attempt had temporary-directory access
errors; using --basetemp under reports/ and disabling pytest's cache provider
resolved them. The sibling UI worker added tests during this work.

Completed requested-scale seed-1 validation:

| Measure | Supplied baseline, tick 2000 | Tuned, tick 3200 |
| --- | ---: | ---: |
| Alive | 0 | 2000 |
| Alive range over every tick | Extinct before 600 | 1000..2000 |
| Births | 100 | 8396 |
| Deaths | 1100 | 7396 |
| Maximum parent-child generation | 1 | 12 |
| Trades | 15 | 11791 |
| Combat deaths | 0 | 4 |
| Interned compounds | 36 | 1306 |
| Materially observed classes | 20 | 147 |
| Chemistry plateau | true | false |
| Pollution | 0.62143 | 89.32459 |
| Relative mass drift | -4.63e-8 | -8.37e-7 |
| Energy residual, absolute | -2.70e-6 | 1.52743 |
| Energy input | 18432000 | 29491200 |

The 3200-tick run completed in 1043.72 seconds (3.066 ticks/s), including
diagnostic instrumentation. All 32 per-100-tick plateau samples were false,
as were all three 1000-tick windows and the final 200-tick window. Observed
classes grew from 138 at tick 2400 to 147 at tick 3200. This is continuing
material synthesis, rather than counting only interned candidates. No plateau
definition or discovery counter was relaxed.

The independent uninstrumented command headless.py --ticks 2000 --agents 1000
--seed 1 completed with exit 0 in 626.85 seconds (3.191 ticks/s). It had
2000 alive, 5281 births, 5568 trades, three combat deaths and plateau=false.
Those counts and every ledger field exactly match the diagnostic tick-2000
window. See reports/balance_headless2000/report.md and metrics.csv.

Energy bookkeeping closes to 5.18e-8 relative to input at tick 3200; it does
not close to exact zero in absolute units. The 1.527-unit residual and
9.060-unit absolute mass residual are retained, rather than assigned to a
balancing source or sink. Storage and transfers use contract-owned float32
arrays. Original 500-tick conservation tolerances still pass unchanged.
The local exergy-budget regression also verifies that photosynthesis plus
ambient synthesis cannot capture more than the incident sunlight.

Remaining limits:

- Starvation remains the main mortality cause: 5272 starvation deaths,
  2120 age deaths, four combat deaths and zero toxin deaths over 3200 ticks.
  Food is not uniformly accessible: 21.7 percent of occupied-agent locations
  have less than one biomass unit at the final checkpoint. The population
  persists through natural replacement; this is not a zero-mortality world.
- Pollution is accumulating. Indefinite stability beyond 3200 ticks, and
  toxicity behavior under much longer accumulation, are not established.
- Full-scale validation covers seed 1. The dense seed-2 check is additional
  evidence, not a substitute for a multi-seed 1000-agent campaign.
- The design's 20000-agent, five-ticks/s target is not established. At the
  tested 2000-agent cap, measured throughput is about three ticks/s; cheap
  candidate generation alone is faster (126447 decisions/s in headless).
  Diffusion, observation, spoilage and full snapshots remain substantial.
