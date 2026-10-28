# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1927 |
| mass_total | 9615002.628426105 |
| mass_drift | -5.382968805264682 |
| energy_total | 137123.1843238169 |
| energy_balance_err | 0.018063244060613215 |
| n_compounds | 2324 |
| assembly_max | 10 |
| new_classes_window | 208 |
| gini_energy | 0.2746525199016703 |
| price_cv_cells | 0.43035475199637824 |
| deaths_violence_frac | 0.0 |
| deaths_total | 30 |
| births | 25 |
| pollution_index | 1.0252706282959418 |
| belief_accuracy | 0.7358016619772153 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05515186657769608 |
| most_traded_share | 0.2219830295148876 |
| mean_age | 406.43591074208615 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 20 |
| price_observed_pair_cells | 99 |
| energy_agent | 83216.2324283123 |
| energy_biomass | 31068.65831866712 |
| energy_inventory_waste | 22838.29357683749 |
| interned_compounds | 5283 |
| trade_volume_share | 0.0 |
| belief_error | 0.2641983380227847 |
| belief_accuracy_confidence | 0.7867570182016419 |
| belief_random_error | 0.30415989853813036 |
| belief_l2_accuracy | 0.7175560882710909 |
| belief_kprop_accuracy | 0.9362240225587073 |
| belief_samples | 62490 |
| belief_kprop_samples | 7768 |
| marketable_good_cid | 6 |
| retraded_volume | 0.2529440615326166 |
| retraded_volume_cumulative | 4.063241454799568 |
| marketable_good_recent_cid | 21 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 5 |
| marketable_good_stability | 0.4 |
| marketable_good_retrade_rate | 0.04991079623473982 |
| repeat_seize_pairs | 250 |
| transfer_without_force | 11 |
| repeat_transfer_pairs | 4 |
| seizures | 4946 |
| successful_seizures | 2423 |
| nonlethal_seizures | 4779 |
| most_traded_good | element cid=6 atoms=(6,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 3.227596450855812 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 5824 |
| deaths_violence_cumulative_frac | 0.028846153846153848 |

price_cv_cells: cumulative volume-weighted realized prices per pair/cell;
mean CV over pairs observed in >=2 cells. price_cv_pairs is the denominator.
Zero with no comparable pairs means insufficient spatial observations.
price_cv_cells_recent uses only the latest snapshot interval.
Historical cell prices include time effects; this is not a simultaneous quote spread.
most_traded_share measures received-then-resold units, not all barter volume.
A high share alone does not demonstrate stable Menger-style money.
mass_drift in the table is absolute; conservation.mass_drift in the run ledger is relative.
conservation.mass_drift_absolute exposes the absolute ledger residual.

## Run and conservation

```json
{
  "ticks": 2000,
  "ticks_per_second": 15.362076370687332,
  "elapsed_seconds": 130.19073409999692,
  "alive": 1927,
  "births": 6751,
  "deaths": 5824,
  "trades": 99,
  "conservation": {
    "mass_total": 9615002.628426105,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3279115.6284391205,
    "mass_drift": -5.598506833640591e-07,
    "mass_drift_absolute": -5.382968805730343,
    "energy_in": 18432000.0,
    "energy_heat": 18426283.066990573,
    "energy_stored": 137123.1843238169,
    "energy_balance_err": 0.018063244060613215
  },
  "violent_deaths": 168,
  "violent_deaths_share": 0.028846153846153848,
  "chemistry_plateau": false,
  "decisions_per_second": 121038.97279643451
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
