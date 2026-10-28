# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 2000 |
| mass_total | 10714849.896321604 |
| mass_drift | -8.245303057134151 |
| energy_total | 1000426.9422736682 |
| energy_balance_err | 1.3815139986108989 |
| n_compounds | 1265 |
| assembly_max | 4 |
| new_classes_window | 1 |
| gini_energy | 0.16776877993466432 |
| price_cv_cells | 0.33720267595915987 |
| deaths_violence_frac | 0.0 |
| deaths_total | 42 |
| births | 42 |
| pollution_index | 82.95556654574428 |
| belief_accuracy | 0.9992764685127324 |
| novelty_spread_ticks | 548.1111111111111 |
| gene_diversity | 0.0637271616943003 |
| most_traded_share | 0.18409979597634732 |
| mean_age | 546.3665 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 27.833590647301758,
  "elapsed_seconds": 107.78343470000073,
  "alive": 2000,
  "births": 7872,
  "deaths": 6872,
  "trades": 10209,
  "conservation": {
    "mass_total": 10714849.896321604,
    "mass_initial": 6335892.38295579,
    "mass_influx": 4378965.758668872,
    "mass_drift": -7.695205058388147e-07,
    "mass_drift_absolute": -8.245303057134151,
    "energy_in": 27648000.0,
    "energy_heat": 26778977.945589967,
    "energy_stored": 1000426.9422736682,
    "energy_balance_err": 1.3815139986108989
  },
  "violent_deaths": 4,
  "violent_deaths_share": 0.0005820721769499418,
  "chemistry_plateau": false,
  "decisions_per_second": 142752.65364451343
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
