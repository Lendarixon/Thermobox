# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11712 |
| mass_total | 8029558.676089211 |
| mass_drift | -0.0272124488838017 |
| energy_total | 132684.90774672796 |
| energy_balance_err | -7.3853007052093744e-06 |
| n_compounds | 215 |
| assembly_max | 5 |
| new_classes_window | 215 |
| gini_energy | 0.3911581640152344 |
| price_cv_cells | 0.3171292284525325 |
| deaths_violence_frac | 0.01547061882475299 |
| deaths_total | 7692 |
| births | 0 |
| pollution_index | 0.9160667591658327 |
| belief_accuracy | 0.5677179670253486 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03159984546670432 |
| most_traded_share | 0.12422873026866321 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.36576810450915115 |
| price_cv_pairs | 197 |
| price_observed_pair_cells | 2626 |
| energy_agent | 117986.97788274649 |
| energy_biomass | 2157.7909072553143 |
| energy_inventory_waste | 12540.138956726152 |
| interned_compounds | 627 |
| trade_volume_share | 0.1354391274942534 |
| belief_error | 0.4322820329746514 |
| belief_accuracy_confidence | 0.6720451181511564 |
| belief_random_error | 0.303674113952109 |
| belief_l2_accuracy | 0.530153261940201 |
| belief_kprop_accuracy | 0.9279295571681611 |
| belief_samples | 172670 |
| belief_kprop_samples | 23808 |
| marketable_good_cid | 4 |
| retraded_volume | 745.830152940851 |
| retraded_volume_cumulative | 745.830152940851 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.12422873026866321 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.15843213679105736 |
| repeat_seize_pairs | 174 |
| transfer_without_force | 45 |
| repeat_transfer_pairs | 4 |
| seizures | 9194 |
| successful_seizures | 4183 |
| nonlethal_seizures | 8914 |
| most_traded_good | element cid=4 atoms=(4,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 8288 |
| deaths_violence_cumulative_frac | 0.03426640926640927 |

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
  "ticks": 64,
  "ticks_per_second": 5.026861347791051,
  "elapsed_seconds": 12.731602399999247,
  "alive": 11712,
  "births": 0,
  "deaths": 8288,
  "trades": 2846,
  "conservation": {
    "mass_total": 8029558.676089211,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1693666.3203458707,
    "mass_drift": -3.389034236498395e-09,
    "mass_drift_absolute": -0.027212449349462986,
    "energy_in": 589824.0,
    "energy_heat": 1918884.5292446464,
    "energy_stored": 132684.90774672796,
    "energy_balance_err": -7.3853007052093744e-06
  },
  "violent_deaths": 284,
  "violent_deaths_share": 0.03426640926640927,
  "chemistry_plateau": false,
  "decisions_per_second": 187893.61667625298
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
