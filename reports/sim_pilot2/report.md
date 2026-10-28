# Thermobox metrics

Snapshots: 10

| Metric | Latest value |
| --- | ---: |
| tick | 200 |
| n_alive | 0 |
| mass_total | 8910729.074612657 |
| mass_drift | -0.04844086850062013 |
| energy_total | 3394.945630399009 |
| energy_balance_err | -2.9119773898855783e-06 |
| n_compounds | 41 |
| assembly_max | 3 |
| new_classes_window | 0 |
| gini_energy | 0.0 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.3889068274298605 |
| belief_accuracy | 0.0 |
| novelty_spread_ticks | 13.0 |
| gene_diversity | 0.0 |
| most_traded_share | 0.0 |
| mean_age | 0.0 |

## Run and conservation

```json
{
  "ticks": 200,
  "ticks_per_second": 8.790760597660801,
  "elapsed_seconds": 22.751159899999948,
  "alive": 0,
  "births": 100,
  "deaths": 1100,
  "trades": 3,
  "conservation": {
    "mass_total": 8910729.074612657,
    "mass_initial": 6265644.697306052,
    "mass_influx": 2645084.4257474733,
    "mass_drift": -5.436240667403336e-09,
    "mass_drift_absolute": -0.04844086803495884,
    "energy_in": 1843200.0,
    "energy_heat": 1916250.7114099292,
    "energy_stored": 3394.945630399009,
    "energy_balance_err": -2.9119773898855783e-06
  },
  "chemistry_plateau": true,
  "decisions_per_second": 123715.86465275321
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
