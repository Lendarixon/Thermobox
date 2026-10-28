# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 30 |
| n_alive | 60 |
| mass_total | 1750440.4156555864 |
| mass_drift | -0.019207922741770744 |
| energy_total | 45139.119719731425 |
| energy_balance_err | 6.6839493229053915e-06 |
| n_compounds | 88 |
| assembly_max | 5 |
| new_classes_window | 88 |
| gini_energy | 0.09172041698143962 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.11489458149786828 |
| belief_accuracy | 0.619139785485104 |
| novelty_spread_ticks | 3.0 |
| gene_diversity | 0.03175047738049468 |
| most_traded_share | 0.0 |
| mean_age | 30.0 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 0 |
| energy_agent | 3776.2413368225098 |
| energy_biomass | 40443.736811994335 |
| energy_inventory_waste | 919.1415709145804 |
| interned_compounds | 157 |
| trade_volume_share | 0.0 |
| belief_error | 0.38086021451489604 |
| belief_accuracy_confidence | 0.7626462697091875 |
| belief_random_error | 0.33791623292931994 |
| belief_l2_accuracy | 0.5306037289253015 |
| belief_kprop_accuracy | 0.9374153998848019 |
| belief_samples | 950 |
| belief_kprop_samples | 260 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 0 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 1 |
| successful_seizures | 0 |
| nonlethal_seizures | 1 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 0 |
| deaths_violence_cumulative_frac | 0.0 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| geo_land_fraction | 0.4904513888888889 |
| geo_mean_roughness | 2.9338419437408447 |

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
  "ticks": 30,
  "ticks_per_second": 47.22000856557413,
  "elapsed_seconds": 0.635323900001822,
  "alive": 60,
  "births": 0,
  "deaths": 0,
  "trades": 0,
  "conservation": {
    "mass_total": 1750440.4156555864,
    "mass_initial": 3940967.4244598746,
    "mass_influx": -2190526.9895963655,
    "mass_drift": -1.09731941511443e-08,
    "mass_drift_absolute": -0.019207922741770744,
    "energy_in": 276480.0,
    "energy_heat": 294403.37871975935,
    "energy_stored": 45139.119719731425,
    "energy_balance_err": 6.6839493229053915e-06
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": false,
  "decisions_per_second": 17627.70290557016
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
