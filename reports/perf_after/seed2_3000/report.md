# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 2000 |
| mass_total | 9347421.24531473 |
| mass_drift | -6.593146031722426 |
| energy_total | 1563082.661196541 |
| energy_balance_err | -1.4712568335235119 |
| n_compounds | 1137 |
| assembly_max | 7 |
| new_classes_window | 1 |
| gini_energy | 0.22790379463044919 |
| price_cv_cells | 0.3207203431473111 |
| deaths_violence_frac | 0.0 |
| deaths_total | 75 |
| births | 75 |
| pollution_index | 19.9234956244793 |
| belief_accuracy | 0.9987007804347188 |
| novelty_spread_ticks | 395.7 |
| gene_diversity | 0.06217306600970779 |
| most_traded_share | 0.26482222120847154 |
| mean_age | 555.2605 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 25.898779167721873,
  "elapsed_seconds": 115.83557590000055,
  "alive": 2000,
  "births": 8253,
  "deaths": 7253,
  "trades": 6542,
  "conservation": {
    "mass_total": 9347421.24531473,
    "mass_initial": 4423749.111889601,
    "mass_influx": 4923678.726571161,
    "mass_drift": -7.053433463903711e-07,
    "mass_drift_absolute": -6.593146031722426,
    "energy_in": 27648000.0,
    "energy_heat": 26229901.41064308,
    "energy_stored": 1563082.661196541,
    "energy_balance_err": -1.4712568335235119
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": false,
  "decisions_per_second": 141714.37824677624
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
