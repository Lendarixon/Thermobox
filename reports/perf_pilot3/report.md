# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 12325 |
| mass_total | 8028088.621580459 |
| mass_drift | -0.017085140570998192 |
| energy_total | 138871.45468826764 |
| energy_balance_err | 1.5952304238453507e-05 |
| n_compounds | 234 |
| assembly_max | 3 |
| new_classes_window | 3 |
| gini_energy | 0.3871599226548077 |
| price_cv_cells | 0.38636730501402344 |
| deaths_violence_frac | 0.0 |
| deaths_total | 7336 |
| births | 0 |
| pollution_index | 0.8641252276592578 |
| belief_accuracy | 0.9955538113175103 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.031615965505644855 |
| most_traded_share | 0.08624406245070845 |
| mean_age | 64.0 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 3.4594568227923594,
  "elapsed_seconds": 18.500014100000044,
  "alive": 12325,
  "births": 309,
  "deaths": 7984,
  "trades": 3310,
  "conservation": {
    "mass_total": 8028088.621580459,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1692196.2557098102,
    "mass_drift": -2.128170395218509e-09,
    "mass_drift_absolute": -0.017085140570998192,
    "energy_in": 589824.0,
    "energy_heat": 1912697.9822797691,
    "energy_stored": 138871.45468826764,
    "energy_balance_err": 1.5952304238453507e-05
  },
  "violent_deaths": 3,
  "violent_deaths_share": 0.000375751503006012,
  "chemistry_plateau": false,
  "decisions_per_second": 141578.5678864271
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
