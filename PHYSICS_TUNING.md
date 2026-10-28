# PhysicsLayer viability and conservation (2026-10-28)

Scope: `cfg.physics=True`; 1,000 initial agents, max_agents=2,000, 48x48 cells,
seeds 1 and 2. No changes to `sim.py`, `layers.py`, `chem.py`, ecology, or the
baseline policy. No survival floor, thermostat, synthetic food, free newborn
matter, residual-as-work correction, or seed-specific rule is used.

## Reproduction of the failure and tuning history

The user's earlier result was extinction, zero births, about 58% thermal deaths,
T_mean about 0.74, an unregistered 188,563 units of initial body matter and an
energy error of -110,555. Those numbers describe an earlier version. At the start
of this work the checkout already had narrower physiology ranges and an initial
mass reset. The new before-run therefore has different results. It still fails
viability, predominantly through toxic exposure.

| Run | Ticks | Alive | Births | Deaths | Thermal / all deaths | T_mean | Relative mass drift | Sim energy error | Physical heat residual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Current checkout before, seed 1 | 1000 | 0 | 1970 | 2970 | 387/2970 = 13.03% | 1.099219 | -4.31e-7 | +0.001869 | +0.003884 |
| Baseline without physics, seed 1 | 1000 | 1530 | 2612 | 2082 | n/a | n/a | -2.16e-7 | +0.007558 | n/a |
| First candidate, seed 1 | 1500 | 2000 | 9860 | 8860 | 1120/8860 = 12.64% | 0.998729 | -1.16e-6 | +0.026562 | -5694.146 |
| First candidate, seed 2 | 1500 | 2000 | 9832 | 8832 | 914/8832 = 10.35% | 0.998018 | -8.70e-7 | +0.026429 | -5458.187 |
| **Final, seed 1** | **1500** | **2000** | **9864** | **8864** | **977/8864 = 11.02%** | **0.998665** | **-1.28e-6** | **+0.023727** | **-0.017419** |
| **Final, seed 2** | **1500** | **2000** | **9612** | **8612** | **981/8612 = 11.39%** | **0.998391** | **-9.08e-7** | **+0.023815** | **-0.025766** |

Both final runs pass all acceptance thresholds. Births in ticks 1251..1500
are **1,685** (seed 1) and **1,662** (seed 2), so births continue after reaching
the 2,000-agent capacity. Populations reach capacity by t250 and remain there
at every subsequent 250-tick observation. Absolute final mass residuals are
-11.186 and -7.670 against approximately 8.72 and 8.44 million total mass;
these float32 residuals are reported, not repaired. Each run imports 13,824,000
solar energy units. Sim energy error / solar input is below 1.73e-9; absolute
physical heat residual / max(solar input, radiation output) is below 1.86e-9.

At t1500, field min..max is 0.881..1.085 (seed 1) and 0.874..1.092 (seed 2).
Mean body temperatures are 1.00633 and 1.00498, compared with mean T_opt
1.02867 and 1.02865 and mean T_width 0.36365 and 0.35903. Mean fuel is 47.82
and 50.53, and mean body mass is 144.07 and 145.82. This is a viable thermal
environment with a heritable distribution of niches, not guaranteed comfort
or immortality for every genome.

Completed-step observations and unchanged headless final summaries agree on
population, births and deaths. Machine-checked acceptance, including positive
last-window births and both energy ratios <1e-6, is saved in
`reports/physics_tuning/acceptance.json`. Final normal headless artifacts:
`reports/physics_tuning/final_s1/{metrics.csv,report.md}` and
`reports/physics_tuning/final_s2/{metrics.csv,report.md}`. Full per-250-tick
diagnostics and final summaries: `logs/phys_final_s1.log`,
`logs/phys_final_s2.log`. Both processes completed with exit code 0.

Observed runtime for simultaneous final runs was 492.1 and 488.9 seconds
(3.05 and 3.07 ticks/s), longer than the suggested 1-2 minutes. These runs
keep 2,000 agents alive for most of their duration; the old extinction case
has little agent work after its early collapse. No performance claim is made.

The first candidates intentionally retain their failed heat-closure numbers:
they exposed omitted inventory-mineralization heat on deaths in the layer.
They also precede the explicit mineral-assembly cost and body metabolic heating.

Before-run evidence: `logs/phys_diag_before_s1.jsonl` and
`logs/phys_diag_baseline_s1.jsonl`. First iterations:
`logs/phys_diag_candidate_s1.jsonl`, `logs/phys_diag_candidate_s2.jsonl`.
The before-run has 2,482 toxin deaths, 387 thermal deaths and 75 wear deaths;
the remaining 26 are core deaths outside the layer's cause list.

## Causes and changes

1. **Thermal boundary and capacity.** The old field counted a second solar
   source separately from the ecology's 4 energy/cell/tick while ignoring most
   core dissipation. It counted only mineral stock in cell capacity. Positive
   stock changes incorrectly classified recycling as warm external influx.
   The field now receives the actual core calorimetric `energy_heat` increments:
   unused sunlight, consumption losses, work, chemical losses and core deaths.
   Explicit reaction heat delivered by `heat_sink` is excluded from this second
   delivery. Default additional solar flux is zero. Radiation remains sigma*T^4;
   the layer uses sigma=4 so that the existing ecological input has equilibrium
   near T=1. The pure `ThermalField` utility retains its sigma=1 default.

   Capacity includes mineral stock, both biomass pools, waste, carried cargo and
   a stationary substrate of capacity 1/cell. Compound capacity is the sum of
   constituent atomic mass*cp. Body capacity is tracked separately. Remapping
   capacity preserves cell heat. The global change of total matter capacity
   identifies imported mineral enthalpy at an explicit boundary temperature
   T_inlet=1; internal reactions, recycling, body growth and death conserve this
   capacity. A regression compares this with independently measured mineral
   regrowth and verifies that recycling supplies no new heat.

2. **Body heat and physiology.** Metabolic dissipation first warms the body;
   finite-capacity Newtonian body/cell exchange then distributes the heat using
   actual mass*cp and surface proportional to mass^(2/3). No temperature clamp or
   attraction to T_opt is applied. The existing surface_k range 0.5..2 is retained.
   T_opt=0.8..1.2 and T_width=0.2..0.6 were already present in the checkout;
   obsolete comments claiming 0.6..1.8 and 0.1..0.6 are corrected. These are
   reduced-unit physiological niches, not calibrated kelvin or Earth species.
   T_width is a Gaussian performance width, not a lethal limit. The final field
   distributions, body temperatures and genome niches are logged together.

3. **Fuel, structure and growth.** Fuel is the same free-exergy scalar as in the
   baseline. Fully fueled maintenance no longer also consumes structural atoms.
   An uncovered maintenance deficit still degrades structure and integrity and
   returns its atoms and sensible heat to the environment. In the world layer,
   mineral structure has zero modeled chemical exergy, consistent with elemental
   stock: deterioration cannot manufacture energy. The standalone body model
   retains an optional structural chemical-energy reservoir for its isolated
   catabolism experiments.

   Eating's existing net fuel credit permits mineral incorporation scaled by
   physiology assim_eff, limited by actual local stock and twice the reference
   adult mass. Irreversible assembly costs 0.1 fuel energy per incorporated mass
   and dissipates that cost as heat. Neither food energy nor its atoms are
   credited twice. Birth still transfers 30% of actual parental matter and fuel,
   pays its existing heat cost, and requires sufficient mass and fuel. Its mass
   and probability gates were not relaxed. No automatic knowledge inheritance.

   A seed-1 initial population comparison in actual energy/tick gives baseline
   basal demand 1.064553 versus physical basal demand 0.733766, plus a maximum
   repair budget of 0.565959. Repair is paid only as performed. This is a real
   extra burden; physical agents are not asserted to have equal baseline
   lifetime or feeding behavior. Baseline chemical generation also differs when
   physics is enabled, so raw food-unit counts are not comparable calorie counts.

4. **Toxic dose.** Susceptibility against the body's composition is unchanged.
   The old layer multiplied it by all waste molecules in the cell, capped at
   ten, creating an extensive rather than concentration-based damage rate.
   Dose now uses toxic waste mass / total environmental matter mass, times
   exposed surface / body mass. Larger and more dilute bodies/cells therefore
   have lower dose, rather than arbitrary immunity. Exact batched susceptibility
   is tested against the scalar function for mixed, native and empty bodies.

5. **Mass registration and death heat.** A layer method adds only initial body
   mass to `sim._mass_initial`. It does not replace that boundary with the current
   world total, which could erase an unrelated error. Later actor bodies are
   assembled from existing stock; growth, reproduction, deterioration and death
   transfer existing elements. Layer-local influx/efflux counters describe body
   transfers and are not added again to global external influx. A regression
   plants an unrelated mass error before attaching the layer and proves it is
   preserved. Thermal death shares now use all simulation deaths as denominator,
   including violence, rather than only classified layer deaths.

   Core deaths have already dissipated current fuel through `Sim._die`; the
   layer returns sensible heat without burning stale previous-tick fuel again.
   Layer-triggered deaths capture the complete `_die` heat increment, including
   cargo overflow mineralization. The missed cargo term caused the first
   candidates' heat deficit and has a targeted regression.

## Accounting boundary and remaining conventions

The physical energy check independently sums field heat, body sensible heat,
all actor fuel and all chemical exergy still held in biomass/cargo/waste.
Inputs are ecological sunlight, any explicitly requested additional solar
flux and incoming mineral enthalpy. Radiation is the output. Fuel burning,
reaction heat, growth, repair and death are internal transfers. No residual
is assigned to an energy source, exported work or ledger boundary.
`Sim.ledger()` keeps its original chemical/free-energy accounting boundary;
its `energy_heat` is dissipated chemical energy, not cumulative radiation.
Both checks are reported rather than conflated.

This remains a reduced-unit artificial ecology. Sigma, substrate capacity,
mineral inlet temperature, kinetic/repair constants, structural wear conversion,
growth cost/cap, genome mappings and birth investment are explicit modeling
conventions rather than measured material/organism parameters. The ecology's
sunlight is spatially uniform. Core heat without a cell-resolved hook is mixed
uniformly over the field; reaction hooks and body processes are local. Cargo
and environmental transport share cell temperature; unresolved advection uses
energy-preserving capacity remapping, not a full fluid or radiative-transfer
solver. These choices conserve totals but do not establish realistic climate
or individual species thermobiology. Two seeds are acceptance evidence, not
long-term ecological stability or proof across seeds.

`heat_budget.fuel_in` / `work_out` in diagnostics are legacy **net actor-store
credit/debit counters**, not gross meal energy or exported work. They are not
used to close the new full-reservoir budget. `dissipated_heat` exposes separately
core, metabolic, repair, growth, death and birth transfers. The inherited
`deaths_causes_total` list contains layer-classified deaths; `other_deaths`
reports the difference from the full simulation count.

## Reproduce and verify

The project venv launcher exits with `No Python at ... Python312/python.exe`.
All runs here use the user-specified fallback:

```powershell
$env:PYTHONPATH="$pwd\venv\Lib\site-packages"
$env:PYTHONIOENCODING='utf-8'
$physPython='C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $physPython scripts/phys_diag.py --ticks 1500 --agents 1000 --seed 1 --out reports/physics_tuning/final_s1
& $physPython scripts/phys_diag.py --ticks 1500 --agents 1000 --seed 2 --out reports/physics_tuning/final_s2
```

`--out` delegates to the unchanged `headless.main` with `--flags physics`,
using a Sim subclass that only prints observations after initialization and
after every 250th completed step. It generates the normal headless CSV/report
and final JSON summary. Without `--out`, diagnostics print JSON lines directly;
`--baseline` compares the ordinary simulation, and `--interval` remains an alias
of `--every`. At most two 1,000-agent runs were active simultaneously. These
CPU runs used no GPU.

The existing periodic Sim CSV snapshot occurs **before** layer.after_step,
so intermediate rows can differ from completed-step diagnostics. The default
cadence is 24 ticks; 1500 is not a multiple, so headless takes a final snapshot
after its loop. These final CSV rows match the completed-step diagnostics and
summary, including the small heat residuals above. Acceptance uses those
completed-step observations. This timing behavior was not changed in sim.py.

Tests cover independent closed-reservoir energy/mass sums, paid growth, repeated
births and deaths, death cargo overflow, finite-cell heat exchange, extreme
temperature mortality, no duplicated fueled structural loss, no energy from
inert structural wear, toxin dilution/batch equivalence, checkpoint continuation
and physics-off execution isolation. Existing numeric test bounds were not
relaxed. Validation on the final implementation: **159 passed in 220.22
seconds**. Full output: `logs/phys_tests_final.log`.

```powershell
$physTests = @(Get-ChildItem tests/test_physics_*.py | ForEach-Object FullName)
& $physPython -m pytest @physTests tests/test_world_phys.py tests/test_chem_physics.py -q -p no:cacheprovider --basetemp=reports/physics_tuning_pytest_final
```

No existing numeric test bound was changed. `git diff --check` passes for all
modified source/test files. Unrelated concurrent GPU/test/log edits in the
workspace were left alone.
