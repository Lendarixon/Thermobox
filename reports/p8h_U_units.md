# U — absolute reservoir/body units

Run: `thermobox-playable-8h-20261030`. Worktree: `C:\Users\ninja\Desktop\Thermobox\.wt\U`.

## Outcome and acceptance boundary

The real geography + `chnops_v1` path now has a single amount-of-substance conversion shared by reservoirs and birth bodies. Genesis reserves actual finite stock, including sulphur, and never borrows capacity. No market or decision rules were added. The old `body_model="off"` geography and non-geography fingerprints are compatibility paths and retain their original behavior. Non-geography B1 body fixtures also retain their previous profile/activation convention; they are not the SI planetary mode.

This is an accounting/unit correction, **not proof of a fully physical biosphere or a sustainable CHNOPS population**. The final measurement tables below distinguish those outcomes. Existing unresolved B1 assumptions are listed explicitly below rather than presented as measured physiology.

## World data, organism and conversion

The authoritative new section is `thermobox/data/world_scale.json`; the existing concentration/composition tables remain in `surface_reservoirs.json`.

* Grid: square 1,000 m cells, area 1,000,000 m². This is an explicitly chosen spatial discretization, not an empirical abundance or a population/trade fit. A 24×24 map covers a 24×24 km patch; one step at the default 24 ticks/day is one hour. One-cell walking is 1 km/hour; perception samples landscape patches over its inherited radius, not individual remote molecules. The inherited planetary latitude field still spans its original range; it is not a new geodetic projection of a 24 km patch.
* Root-zone inventory: 1 m depth × 1,500 kg/m³ bulk density. These are declared representative soil conditions, not universal measured depths/densities. Pore fraction is derived as `1 - 1500/2650`; land solvent depth is this fraction × depth × the unnormalized liquid availability from `planet_gen`. No precipitation rate is mislabeled as standing water stock.
* Ocean: a representative 100 m mixed column × 1,000 kg/m³ × liquid availability. The 100 m choice is an explicit reference mixed layer, not a claim that every ocean cell has that depth. Frozen cells contain no *accessible liquid* inventory; inaccessible ice is outside this compartment.
* Atmosphere: complete reference column, 348,000 mol air/m², corrected for surface elevation by the existing pressure scale height. N₂/O₂/CO₂/vapor are counted stoichiometrically. The old `access_frac=1e-6` is not used. CO₂ is the declared 280 ppm reference, not an arbitrary linear function of greenhouse temperature.
* These reservoirs describe water and aqueous solutes. Physical geography therefore declares H₂O before deriving liquid availability. The compatibility generator's widest-liquid-area choice previously selected HF for seeds 1–2 without a fluorine volatile inventory. Applying river/seawater concentrations and water density to that HF ocean would be inconsistent.
* Rock composition uses the existing terrain-driven mafic/felsic mixture. Its mass is `area × depth × bulk_density`, not an exposure multiplier or a land-normalized Arrhenius factor. The kg-to-mol conversion uses atomic masses in **kg/mol**; the old rock expression divided kg by g/mol and its global scaling obscured that factor of 1,000.

The organism is a **human-sized CHNOPS omnivore accounting proxy**, with the ICRP reference-man wet elemental inventory: C 16 kg, H 7 kg, O 43 kg, N 1.8 kg, P 0.78 kg, S 0.14 kg. These six tracked elements sum to 68.72 kg. The other reference-man elements are omitted, never transmuted into CHNOPS. Fission is a synthetic-organism extrapolation, not human reproduction. Only one measured composition is supplied; the two interpolation endpoints are identical rather than inventing an uncited genetic range.

For every element and every compound, without any element-specific scaling:

```
parcel_moles = 16 kg × 1000 g/kg / (12.011 g/mol)
             = 1332.112230455416 mol
inventory_parcels[e] = inventory_moles[e] / parcel_moles
birth_parcels[e] = birth_kg[e] / atomic_kg_per_mol[e] / parcel_moles
energy_kJ_per_engine_unit = RT_ref × parcel_moles = 3302.3062192989764 kJ
```

One birth therefore has C=1, H=5.2131076389, O=2.0175987562, N=0.09646872992, P=0.01890412120, S=0.003278111354 parcels. No `9*18*n_land` target, element equalization, abundance floor or 70% stock factor is applied to this mode. Stocks start from the finite column inventory; bodies subtract their atoms. Old-cap biomass is cleared so food must form from those same atoms in the first ecology steps. Initial chemical-energy accounting is reset to this actual initial condition, not to the removed biomass.

The C/N pools are existing measured rock carbon/nitrogen, aqueous DIC/nitrate, and the complete atmospheric CO₂/N₂ column. No extra carbonate abundance was invented to obtain genesis or trades. Carbonate minerals and carbonate speciation are not resolved as separate chemical phases.

## Fluxes and physiology

* **Mineral boundary:** zero external grant. Logistic mineral regrowth/seed injection is disabled for finite SI inventories; waste and turnover recycle atoms. This deliberately avoids claiming a weathering *rate* from a mixing-depth *stock*. The accessible regolith is a lumped inventory, not a thermodynamically resolved weathering/extraction model.
* **Food formation:** the inherited kinetic proposal is still used, but its old `0.32*sunlight` quantity cap is not. The numba formation kernel pays the actual reaction work/barrier and enthalpy from one local absorbed-solar budget; finite nutrient atoms also limit formation. Grazing and mortality remain bounded by their available prey/grazer stocks. Legacy kinetics are discussed under limitations below.
* **Solar:** `S*(1-albedo)/4 * latitude_factor * area * tick_seconds / 1000 / (RT_ref*parcel_moles)`. One budget is registered per tick; all environmental reactions share it; unspent light is exported once. Default seed 1 input is about 137,224,893 engine units per tick over the entire medium map, not four units per cell.
* **Diffusion:** reference water mobility `D=2.299e-9 m²/s`; total four-face fraction `4*D*dt/dx² = 3.31056e-11` at the default tick/cell size. Missing reflecting-boundary faces do not increase flux through remaining faces. The existing molecular-size factor remains an explicitly approximate mixture closure, not a measured D for every solute.
* **Basal work:** the FAO reference 6,670 kJ/day divided by ticks/day and the common energy unit gives `base_metab=0.08415835728` at 24 ticks/day. The same value is visible to observations and action valuation, not only to the final maintenance debit. Existing scenario initial energy is converted with it; it is not an inventory normalization. Level walking uses the cited approximate net 2.4 J/kg/m, giving 0.04994327874 engine units per cell for the tracked 68.72 kg body, before inherited terrain/load multipliers.
* **Turnover:** reference protein breakdown 2.12 g/kg/day × 70 kg divided by reference protein mass `1800/0.16 g`, then by 24 h/day, gives `0.00054962963/h`. The inherited demand-derived physiological clock and open turnover remain. Assembly retains the B1 ATP/g dry-biomass chemical-work reference with a declared reference dry fraction `(70-42)/70`; this is an approximation, not measured human fission energetics.
* **Intake activation:** the amount in one molecular event is `1/(N_A*parcel_moles)` parcels, with exact SI `N_A=6.02214076e23/mol`. Requiring energy for a full 1,332-mol parcel before starting an exothermic meal was a unit error. Physical intake can now start with molecular-event activation work, while all batched work, assembly, products, co-reactants and heat remain explicitly debited/credited. It never receives a free oxidant or extra energy endowment.
* **Precision/performance:** the physical path uses float64 inventories, biomass and waste, including storage/retry/weathering/diffusion inside the numba kernels. The default false branch preserves the original float32 stores and operation order. The large inventories are not rescaled to fit float32.
* **Fission:** parent atoms/energy are divided; a previewed impassable child location is refused without committing inheritance or RNG. This also prevents an infinite movement quote from a child born in deep water entering private replacement prices.

## Sources and the status of the numbers

The JSON also records provenance beside the inputs. Sources establish reference conditions; choosing a mesh/mixed column and extrapolating those conditions over generated terrain remain model assumptions.

1. [ICRP Publication 23 (1975), Reference Man](https://www.icrp.org/publication.asp?id=ICRP+Publication+23&lang=en): whole-body elemental composition and reference water/body mass.
2. [FAO/WHO/UNU, Energy and protein requirements, Table 2](https://www.fao.org/4/AA040E/AA040E04.htm): normal 70 kg men, basal 6.67 MJ/day.
3. [Jeevanandam et al., 1986](https://pubmed.ncbi.nlm.nih.gov/16831747/): measured mean breakdown 2.12 g protein/kg/day, under that study's diets/subjects.
4. [Das Gupta et al., 2021](https://doi.org/10.1007/s00421-021-04740-2): approximate net walking cost of young adults.
5. [Holz, Heil & Sacco, 2000](https://doi.org/10.1039/B005319H): reference water diffusion; numerical calibration table supplied by the primary authors in Bruker diffusion manual Table B.10.
6. [de Boyer Montégut et al., 2004](https://doi.org/10.1029/2004JC002378): measured mixed-layer variability; not a universal 100 m layer.
7. [Trenberth & Smith, 2005](https://doi.org/10.1175/JCLI-3299.1): atmospheric mass; composition/column reference and rock/river/seawater sources are retained in `surface_reservoirs.json`.
8. Brady & Weil, *Nature and Properties of Soils*: representative root-zone and mineral particle density; [soil bulk-density measurements and ranges](https://www.soilquality.org.au/factsheets/bulk-density-measurement).
9. [NASA absorbed/global solar budget](https://science.nasa.gov/earth/earth-observatory/climate-and-earths-energy-budget/) and the existing `planet_gen` stellar-flux/albedo data.
10. [BIPM definition of the mole](https://www.bipm.org/en/si-base-units/mole): exact Avogadro constant.
11. Original B1 assembly ATP reference remains [Stouthamer, 1973](https://garcialab.berkeley.edu/courses/papers/Stouthamer1973.pdf), as recorded in `body_chnops_v1.json`; it is not relabeled as measured human whole-body synthesis work.

## Execution and verification

`venv\Scripts\python.exe` failed with `No Python at ...Python312\python.exe` (exit 103). All runs used the authorized fallback:

```
C:\Users\ninja\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
PYTHONPATH=<cwd>;<cwd>\venv\Lib\site-packages
PYTHONIOENCODING=utf-8
NUMBA_CACHE_DIR=<cwd>\.numba_cache
OPENBLAS_NUM_THREADS=1
OMP_NUM_THREADS=1
```

The three matrix commands were run as separate concurrent CPU processes, each doing seeds 1,2,3 sequentially. Reported wall-clock ticks/s therefore describe these contended runs, not a claim about standalone throughput. An ablation with a finite closed inventory needs no second population to replay external influx: that influx is identically zero. The uniform fixture equalizes post-reservation stock/cap while preserving each element total, cohort, sunlight and duration. The single fixture returns the former bodies to finite stocks before reserving equal-mass C-only bodies. Neither creates matter or energy.

Final commands:

```
python -B scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium
python -B scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium --ablation uniform
python -B scripts/body_trade_check.py --seeds 1,2,3 --ticks 1000 --size medium --ablation single
python -B scripts/accept.py --level hash
python -B scripts/energy_hash.py
python -B scripts/energy_hash.py --ticks 100 --thermo formation --cfg chem_elements=real,chem_canonical=fast,n_elements=9
python -B scripts/play_accept.py --seeds 1,2,3 --ticks 800 --jobs 3 --tag U
python -B -m pytest -q tests/test_body.py tests/test_planet_gen.py tests/test_world_geo.py tests/test_terrain.py tests/test_worldgen.py tests/test_ecology_formation_perf.py
```

`play_accept.py` replaces its UI subprocess `PYTHONPATH` with the project root, losing fallback venv packages. The first direct invocation passed all three simulations and TUI but reported pygame missing in the SDL child. A process-local launcher restored the already-authorized package path in `subprocess.run(env=...)`; no acceptance or application source was edited. It then passed SDL 300 frames, TUI 12 frames and all seed/save-load checks. Output: `U_play_accept_runtime.log`; artifact: `play_accept/U.json`. The exact launcher, run with the fallback interpreter and environment above, was:

```python
import sys, os, subprocess
import scripts.play_accept as m
original = subprocess.run
subprocess.run = lambda *args, **kw: original(*args, **dict(
    kw, env=dict(kw.get('env', os.environ), PYTHONPATH=os.environ['PYTHONPATH'])))
sys.argv = ['scripts/play_accept.py', '--seeds', '1,2,3', '--ticks', '800', '--jobs', '3', '--tag', 'U']
m.main()
```

The requested test bundle has one incompatible old assertion: `test_insufficient_genesis_rejected_without_cap_borrowing` expects seed 1, 12×12, 24 agents to fail genesis. In the new cited kilometre-scale inventory that world has ample sulphur. Keeping that failure would require a made-up depletion/population rule. The existing test was left unchanged because the edit scope permits only **new** tests in this file. A new explicit zero-S-stock fixture independently verifies shortage rejection without capacity borrowing. New tests also cover SI body/reservoir conversion, complete atmospheric column, no mineral creation, one solar budget, molecular activation, fission/checkpoint preservation, small waste transfers and reflecting face flux.

## Final measurements (all nine runs completed, exit 0)

Raw UTF-8 JSONL: `U_body_none.jsonl`, `U_body_uniform.jsonl`, `U_body_single.jsonl`. Compact machine-readable results: `U_summary.json`. Every run starts with 300 bodies and executes all 1,000 ticks, including ticks after extinction. Earlier `U_pre_*`/smoke artifacts are diagnostic runs and are not these final results.

| World | Seed | End population | Births | Deaths by process | First empty tick | Trades / 1000 ticks | Agent-ticks | Ticks/s |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| none | 1 | 0 | 0 | starve: 300 | 90 | 135 | 16092 | 7.04 |
| none | 2 | 0 | 0 | starve: 300 | 86 | 94 | 15832 | 10.53 |
| none | 3 | 0 | 0 | starve: 300 | 80 | 147 | 15064 | 6.59 |
| uniform | 1 | 0 | 0 | starve: 300 | 91 | 111 | 16214 | 7.18 |
| uniform | 2 | 0 | 0 | starve: 300 | 80 | 82 | 15777 | 11.96 |
| uniform | 3 | 0 | 0 | starve: 300 | 89 | 131 | 15245 | 5.77 |
| single | 1 | 0 | 1 | starve: 301 | 82 | 0 | 4345 | 22.74 |
| single | 2 | 0 | 0 | starve: 300 | 79 | 0 | 3094 | 137.74 |
| single | 3 | 0 | 8 | starve: 307, deficiency:C: 1 | 233 | 0 | 5067 | 47.74 |

All final populations are extinct. The CHNOPS none/uniform worlds have zero committed energy-route intakes in every seed; their nutrient intakes consume stored work. Environmental atoms and sunlight exist, but the observed acquisition/learning/valuation policy does not establish energy-positive feeding. This is an energy-acquisition/behavior failure, not another sulphur genesis shortage. No new feeding prior, trade incentive or survival grant was inserted to obtain a desired outcome.

| World | Seed | Energy intakes | Nutrient intakes | Net intake work (engine units) | Eligible cargo encounters |
|---|---:|---:|---:|---:|---:|
| none | 1 | 0 | 1579 | -242.42 | 6429 |
| none | 2 | 0 | 1872 | -261.584 | 4572 |
| none | 3 | 0 | 1491 | -318.497 | 8547 |
| uniform | 1 | 0 | 1691 | -233.865 | 5499 |
| uniform | 2 | 0 | 1903 | -258.803 | 3854 |
| uniform | 3 | 0 | 1536 | -287.112 | 8723 |
| single | 1 | 6 | 283 | -1386.34 | 805 |
| single | 2 | 0 | 290 | -1483.07 | 363 |
| single | 3 | 8 | 291 | -781.855 | 1392 |

### Both partners: private surplus distributions

Each entry is `n; minimum / median / p95` in the private energy-equivalent portfolio valuation. All committed none/uniform trades have positive logged surplus for both parties. Positive values near machine epsilon are arithmetic positives, not demonstrated economically significant gains. The complete per-trade records, both price vectors and proposed deficit deliveries are in the raw JSONL.

| World | Seed | Proposer surplus | Partner surplus | Both incoming elements had a predicted deficit |
|---|---:|---|---|---:|
| none | 1 | 135; 0.213806 / 0.579062 / 1.47837 | 135; 1.11022e-16 / 0.464128 / 1.11632 | 135 |
| none | 2 | 94; 0.247873 / 0.543726 / 1.63919 | 94; 2.22045e-16 / 0.396061 / 1.43233 | 94 |
| none | 3 | 147; 0.16482 / 0.561778 / 1.31166 | 147; 1.11022e-16 / 0.376962 / 1.04927 | 147 |
| uniform | 1 | 111; 0.263419 / 0.568573 / 1.33282 | 111; 1.11022e-16 / 0.314225 / 1.12926 | 111 |
| uniform | 2 | 82; 0.259547 / 0.545183 / 1.51944 | 82; 1.55431e-15 / 0.469999 / 1.81986 | 82 |
| uniform | 3 | 131; 0.0107621 / 0.569544 / 1.43794 | 131; 1.11022e-16 / 0.363056 / 1.07183 | 131 |
| single | 1 | 0; - | 0; - | 0 |
| single | 2 | 0; - | 0; - | 0 |
| single | 3 | 0; - | 0; - | 0 |

### Need -> sensed partner -> private valuation -> clearing

The single-element worlds start with a positive C accumulation deficit, so the need stage exists. The logs below locate the zero-deal result. `no_sensed_partner_cargo` is the partner stage; `no_positive_own_offer` is proposal valuation; `partner_nonpositive`/`proposer_nonpositive` are clearing rejections. Repeated candidates can generate multiple rejections, so these are event counters, not mutually exclusive percentages of encounters.

| Single seed | Cargo encounters | No sensed partner cargo | No positive own offer | Partner nonpositive | Proposer nonpositive | Trades |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 805 | 502 | 368 | 4 | 0 | 0 |
| 2 | 363 | 375 | 206 | 0 | 0 | 0 |
| 3 | 1392 | 592 | 457 | 4 | 0 | 0 |

There is no complementary P/S need in this fixture. Seed 2 produces no positive proposal reaching clearing; seeds 1/3 also record four nonpositive partner valuations. The chain therefore breaks at partner availability and private valuation, with no bilateral deal accepted. This is a measured rejection path, not evidence that a new trade rule is needed.

### Limiting-element tallies

Counts are surviving-agent observations of the smallest body/birth ratio, with the existing lowest-index tie rule. They are not counts of environmental shortage, and nonrequired elements correctly have zero counts. Complete dictionaries are retained in JSON.

| World | Seed | Nonzero limiting-element agent observations |
|---|---:|---|
| none | 1 | S: 1982, H: 3847, C: 2315, N: 2191, P: 2606, O: 2851 |
| none | 2 | N: 2443, S: 2295, P: 2988, O: 3654, H: 2745, C: 1407 |
| none | 3 | S: 2416, H: 3541, N: 1615, C: 1834, P: 2400, O: 2958 |
| uniform | 1 | S: 1496, H: 4146, C: 2384, N: 2302, P: 2728, O: 2858 |
| uniform | 2 | N: 2333, S: 2171, P: 2730, O: 4337, H: 2587, C: 1319 |
| uniform | 3 | S: 2226, H: 3336, N: 2297, C: 1573, P: 2282, O: 3231 |
| single | 1 | C: 4045 |
| single | 2 | C: 2794 |
| single | 3 | C: 4767 |

### Ledger maxima over sampled ticks

Mass and element errors are relative; energy error is the absolute signed-balance residual in engine units, before conversion to kJ. The last column divides the maximum absolute energy error by the largest final absolute energy-in/heat/stored quantity. This diagnostic ratio changes no physical amount. Zero external mineral influx is independently tracked; it is not inferred by closing the total census.

| World | Seed | Max relative mass error | Max relative element error | Max absolute energy error | Error / final energy scale |
|---|---:|---:|---:|---:|---:|
| none | 1 | 4.55611e-16 | 4.18279e-13 | 0.00246191025 | 1.78897e-14 |
| none | 2 | 4.07362e-15 | 9.70705e-14 | 1.72021484 | 2.39218e-12 |
| none | 3 | 4.38097e-16 | 1.33246e-13 | 0.0376796722 | 2.19311e-13 |
| uniform | 1 | 5.12562e-15 | 1.99065e-13 | 0.00295603275 | 2.14803e-14 |
| uniform | 2 | 4.07362e-15 | 3.8452e-13 | 1.72021484 | 2.39218e-12 |
| uniform | 3 | 3.72383e-15 | 1.15916e-13 | 0.0415878296 | 2.42058e-13 |
| single | 1 | 2.27805e-16 | 5.00475e-14 | 0.0017568469 | 1.27663e-14 |
| single | 2 | 3.85922e-15 | 1.4997e-14 | 1.72021484 | 2.39218e-12 |
| single | 3 | 6.57146e-16 | 7.77258e-14 | 0.0548210144 | 3.1908e-13 |

Seed 2 retains an approximately 1.72-unit absolute energy residual despite float64 transfers; this is reported, not rounded to zero. Large-term float64 cancellation/accumulation is a plausible explanation, not an independently isolated cause. The small-map 24-tick geography body ledger test passes its absolute 0.1 energy tolerance. The 1,000-tick results are not a claim of exact arithmetic.

### Compatibility and test gates

* `accept --level hash`: **match**.
* Legacy energy hashes: `434939632baa13b3 / 20730d4f33874240 / dc20c557f783bbc0` — exact.
* Formation non-geography hashes: `281851e38babde78 / 1872164f5df9e237 / 35c5c17ba6d6605e` — exact.
* `play_accept` with the documented fallback subprocess-path repair: **OK**; seed 1 190→199, seed 2 205→169, seed 3 200→183; player and save/load checks pass, SDL 300/TUI 12 frames pass. The default real-mode legacy geography is unchanged.
* Requested pytest bundle: **141 passed, 1 failed**. The only failure is the unchanged old test requiring this newly viable genesis to raise. `test_geography_body_ledger`, the other original body tests, all new SI tests, and every requested planet/geography/terrain/worldgen/formation-performance test pass.
* `git diff --check`: clean (only working-copy LF/CRLF notices).

**Full acceptance is not claimed:** the requested all-green pytest gate conflicts with the new inventory while existing tests may not be edited, and sustainable CHNOPS feeding has not emerged. No arbitrary scale or economic rule was added to mask either result.


## Remaining physical/model limitations

The strict owner rule is **not fully satisfied by the inherited B1 simulation**, even after removing the world/body amount-scale mismatch. In particular:

* Regolith and air enter an elemental compartment with chemical reference H=0. Mineral/N₂/carbonate speciation and the physical work/kinetics of extraction/fixation are not resolved. Correct molar inventories do not make those atoms instantly bioavailable in nature. This implementation must not be advertised as a weathering or nitrogen-fixation model.
* Ecological food remains the engine's selected homodimer, not chemically complete human food or a CHNOPS plant community. Legacy growth/grazing/mortality/contact proposals, perception/memory, carrying quantities and genotype overheads remain modeling rules. Their numerical constants were not measured for this human-sized synthetic organism. No claims of a parameter-free biology/economy are justified.
* Whole-body ATP assembly from a dry-biomass reference, proportional wet-element turnover without salvage, omitted essential elements, and binary fission remain stated extrapolations. Net human nutrient loss and synthesis energetics would require different tissue/chemical states and primary data.
* The default geographic latitude/relief and habitability generator has inherited dimensionless terrain parameters. Changing the amount scale does not turn a small displayed patch into a calibrated geodetic planet model.
* A successful ledger establishes conservation within the model. It does not establish biological plausibility, sustainable populations, useful trade or positive real economic welfare. Those conclusions must follow the measured population/intake/valuation results above.

Addressing those remaining items requires additional physical/chemical model work, including presently out-of-scope chemistry/decision contracts. No trade bonus, survival subsidy, resource floor or fitted abundance normalization was added to conceal them.
