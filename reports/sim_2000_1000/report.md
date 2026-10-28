# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 0 |
| mass_total | 9001993.091952594 |
| mass_drift | -0.4170810794457793 |
| energy_total | 31160.6138160155 |
| energy_balance_err | -2.6971865736413747e-06 |
| n_compounds | 36 |
| assembly_max | 3 |
| new_classes_window | 0 |
| gini_energy | 0.0 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.6214328723413615 |
| belief_accuracy | 0.0 |
| novelty_spread_ticks | 106.5 |
| gene_diversity | 0.0 |
| most_traded_share | 0.0 |
| mean_age | 0.0 |

## Run and conservation

```json
{
  "ticks": 2000,
  "ticks_per_second": 13.305563964930686,
  "elapsed_seconds": 150.31305740000016,
  "alive": 0,
  "births": 100,
  "deaths": 1100,
  "trades": 15,
  "conservation": {
    "mass_total": 9001993.091952594,
    "mass_initial": 6265644.697306052,
    "mass_influx": 2736348.8117276216,
    "mass_drift": -4.633207945505714e-08,
    "mass_drift_absolute": -0.41708107851445675,
    "energy_in": 18432000.0,
    "energy_heat": 18477285.043224096,
    "energy_stored": 31160.6138160155,
    "energy_balance_err": -2.6971865736413747e-06
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": true,
  "decisions_per_second": 83593.1207148313
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
