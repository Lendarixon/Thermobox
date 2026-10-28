# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 1958 |
| mass_total | 9836942.460752107 |
| mass_drift | -10.172217776067555 |
| energy_total | 136498.70699325754 |
| energy_balance_err | 0.028634125454118475 |
| n_compounds | 2962 |
| assembly_max | 12 |
| new_classes_window | 160 |
| gini_energy | 0.28449392642607085 |
| price_cv_cells | 0.38323959043194444 |
| deaths_violence_frac | 0.09090909090909091 |
| deaths_total | 121 |
| births | 118 |
| pollution_index | 1.1159882422396332 |
| belief_accuracy | 0.7277065573668823 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05747187858588795 |
| most_traded_share | 0.4424702490730506 |
| mean_age | 410.3605720122574 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 41 |
| price_observed_pair_cells | 187 |
| energy_agent | 84411.9376463443 |
| energy_biomass | 27963.964244362145 |
| energy_inventory_waste | 24122.80510255109 |
| interned_compounds | 7109 |
| trade_volume_share | 0.48651684776442505 |
| belief_error | 0.2722934426331177 |
| belief_accuracy_confidence | 0.7805346480991555 |
| belief_random_error | 0.3040927150250499 |
| belief_l2_accuracy | 0.709839090923321 |
| belief_kprop_accuracy | 0.9383189152989534 |
| belief_samples | 67790 |
| belief_kprop_samples | 8555 |
| marketable_good_cid | 4 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 8.070048896194983 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 8 |
| marketable_good_stability | 0.125 |
| marketable_good_retrade_rate | 0.10632493718184045 |
| repeat_seize_pairs | 673 |
| transfer_without_force | 16 |
| repeat_transfer_pairs | 6 |
| seizures | 10876 |
| successful_seizures | 5484 |
| nonlethal_seizures | 10430 |
| most_traded_good | element cid=4 atoms=(4,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 10446 |
| deaths_violence_cumulative_frac | 0.042982959984683135 |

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
  "ticks": 3000,
  "ticks_per_second": 14.767713989595194,
  "elapsed_seconds": 203.14586280000367,
  "alive": 1958,
  "births": 11404,
  "deaths": 10446,
  "trades": 189,
  "conservation": {
    "mass_total": 9836942.460752107,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3501060.2500140937,
    "mass_drift": -1.034082215771037e-06,
    "mass_drift_absolute": -10.172217775136232,
    "energy_in": 27648000.0,
    "energy_heat": 27642907.53375025,
    "energy_stored": 136498.70699325754,
    "energy_balance_err": 0.028634125454118475
  },
  "violent_deaths": 449,
  "violent_deaths_share": 0.042982959984683135,
  "chemistry_plateau": false,
  "decisions_per_second": 123854.78933646854
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
