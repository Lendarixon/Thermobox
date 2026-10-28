# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1866 |
| mass_total | 9619832.776126146 |
| mass_drift | -4.176347259432077 |
| energy_total | 135977.38994804997 |
| energy_balance_err | 0.018396434898022562 |
| n_compounds | 2408 |
| assembly_max | 11 |
| new_classes_window | 195 |
| gini_energy | 0.2721999274059004 |
| price_cv_cells | 0.4342980023770615 |
| deaths_violence_frac | 0.0 |
| deaths_total | 36 |
| births | 31 |
| pollution_index | 0.98310861176576 |
| belief_accuracy | 0.727848730940557 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05458962881637888 |
| most_traded_share | 0.3767407462659709 |
| mean_age | 340.95391211146836 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 21 |
| price_observed_pair_cells | 95 |
| energy_agent | 82293.38456983306 |
| energy_biomass | 32271.896574523234 |
| energy_inventory_waste | 21412.108803693678 |
| interned_compounds | 5431 |
| trade_volume_share | 0.555461449192731 |
| belief_error | 0.272151269059443 |
| belief_accuracy_confidence | 0.7834051935498262 |
| belief_random_error | 0.304111724828743 |
| belief_l2_accuracy | 0.706455517369622 |
| belief_kprop_accuracy | 0.9398685848721806 |
| belief_samples | 58590 |
| belief_kprop_samples | 7980 |
| marketable_good_cid | 7 |
| retraded_volume | 0.9205953622868536 |
| retraded_volume_cumulative | 2.5700774916450597 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.6259342933777031 |
| marketable_good_windows | 4 |
| marketable_good_stability | 0.5 |
| marketable_good_retrade_rate | 0.0619346001058562 |
| repeat_seize_pairs | 225 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 4232 |
| successful_seizures | 2173 |
| nonlethal_seizures | 4097 |
| most_traded_good | element cid=7 atoms=(7,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 5969 |
| deaths_violence_cumulative_frac | 0.022951918244262022 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| mod_mean_wear | 331.0394592285156 |
| mod_mean_lifespan_mult | 0.8522173166275024 |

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
  "ticks_per_second": 11.398075688185516,
  "elapsed_seconds": 175.46821539999655,
  "alive": 1866,
  "births": 6835,
  "deaths": 5969,
  "trades": 95,
  "conservation": {
    "mass_total": 9619832.776126146,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3283944.569517616,
    "mass_drift": -4.3413908988948875e-07,
    "mass_drift_absolute": -4.176347259432077,
    "energy_in": 18432000.0,
    "energy_heat": 18427428.86103315,
    "energy_stored": 135977.38994804997,
    "energy_balance_err": 0.018396434898022562
  },
  "violent_deaths": 137,
  "violent_deaths_share": 0.022951918244262022,
  "chemistry_plateau": false,
  "decisions_per_second": 30477.708010829218
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
