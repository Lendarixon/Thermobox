# Thermobox metrics

Snapshots: 12

| Metric | Latest value |
| --- | ---: |
| tick | 250 |
| n_alive | 0 |
| mass_total | 8941723.635593297 |
| mass_drift | -0.054317343048751354 |
| energy_total | 3680.192094751215 |
| energy_balance_err | -5.317433078744216e-06 |
| n_compounds | 40 |
| assembly_max | 3 |
| new_classes_window | 0 |
| gini_energy | 0.0 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.4217236434151729 |
| belief_accuracy | 0.0 |
| novelty_spread_ticks | 14.0 |
| gene_diversity | 0.0 |
| most_traded_share | 0.0 |
| mean_age | 0.0 |

## Run and conservation

```json
{
  "ticks": 250,
  "ticks_per_second": 9.467547262677579,
  "elapsed_seconds": 26.405994400000054,
  "alive": 0,
  "births": 108,
  "deaths": 1108,
  "trades": 2,
  "conservation": {
    "mass_total": 8941723.635593297,
    "mass_initial": 6265644.697306052,
    "mass_influx": 2676078.992604588,
    "mass_drift": -6.074594116424952e-09,
    "mass_drift_absolute": -0.05431734211742878,
    "energy_in": 2304000.0,
    "energy_heat": 2376765.4649479827,
    "energy_stored": 3680.192094751215,
    "energy_balance_err": -5.317433078744216e-06
  },
  "chemistry_plateau": true,
  "decisions_per_second": 118004.17227140196
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
