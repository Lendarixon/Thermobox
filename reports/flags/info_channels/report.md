# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1814 |
| mass_total | 9597599.276526203 |
| mass_drift | -4.921652060933411 |
| energy_total | 139096.93761085602 |
| energy_balance_err | 0.3303142983932048 |
| n_compounds | 2314 |
| assembly_max | 10 |
| new_classes_window | 190 |
| gini_energy | 0.27321677940824807 |
| price_cv_cells | 0.27681385742147757 |
| deaths_violence_frac | 0.07894736842105263 |
| deaths_total | 38 |
| births | 48 |
| pollution_index | 1.0295861890542495 |
| belief_accuracy | 0.7360631326581075 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05492078128263024 |
| most_traded_share | 0.9971009480586182 |
| mean_age | 391.7646085997795 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 4 |
| price_observed_pair_cells | 36 |
| energy_agent | 82155.32857884467 |
| energy_biomass | 34493.181135588595 |
| energy_inventory_waste | 22448.427896422763 |
| interned_compounds | 5144 |
| trade_volume_share | 0.0 |
| belief_error | 0.2639368673418925 |
| belief_accuracy_confidence | 0.7861735953772369 |
| belief_random_error | 0.30409867051803563 |
| belief_l2_accuracy | 0.7179285212903996 |
| belief_kprop_accuracy | 0.9369561703280672 |
| belief_samples | 58610 |
| belief_kprop_samples | 7510 |
| marketable_good_cid | 33 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0.13864770329161002 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 1 |
| marketable_good_stability | 1.0 |
| marketable_good_retrade_rate | 0.5494571962657582 |
| repeat_seize_pairs | 225 |
| transfer_without_force | 5 |
| repeat_transfer_pairs | 2 |
| seizures | 4393 |
| successful_seizures | 2229 |
| nonlethal_seizures | 4215 |
| most_traded_good | compound cid=33 atoms=(4, 4, 4, 4) bonds=((0, 1, 1), (1, 2, 1), (2, 3, 1)) |
| most_traded_good_role | compound |
| most_traded_good_exergy | 5.318131940006322 |
| most_traded_good_consumed_units | 21.221695335534445 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 5779 |
| deaths_violence_cumulative_frac | 0.030974216992559266 |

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
  "ticks_per_second": 12.154436088100441,
  "elapsed_seconds": 164.54897500000516,
  "alive": 1814,
  "births": 6593,
  "deaths": 5779,
  "trades": 37,
  "conservation": {
    "mass_total": 9597599.276526203,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3261711.8152224747,
    "mass_drift": -5.128000655412441e-07,
    "mass_drift_absolute": -4.921652061864734,
    "energy_in": 18432000.0,
    "energy_heat": 18424309.00145248,
    "energy_stored": 139096.93761085602,
    "energy_balance_err": 0.3303142983932048
  },
  "violent_deaths": 179,
  "violent_deaths_share": 0.030974216992559266,
  "chemistry_plateau": false,
  "decisions_per_second": 119540.44080711309
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
