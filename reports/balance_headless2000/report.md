# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 2000 |
| mass_total | 10182095.002478052 |
| mass_drift | -3.8036413048394024 |
| energy_total | 728651.977657753 |
| energy_balance_err | 0.31813779193907976 |
| n_compounds | 1115 |
| assembly_max | 4 |
| new_classes_window | 0 |
| gini_energy | 0.16946706514763799 |
| price_cv_cells | 0.1169580414770357 |
| deaths_violence_frac | 0.0 |
| deaths_total | 18 |
| births | 18 |
| pollution_index | 55.51267792823404 |
| belief_accuracy | 0.9990559963848024 |
| novelty_spread_ticks | 548.1111111111111 |
| gene_diversity | 0.06071367179257982 |
| most_traded_share | 0.32027792017619044 |
| mean_age | 518.0225 |

## Run and conservation

```json
{
  "ticks": 2000,
  "ticks_per_second": 3.1905779415467683,
  "elapsed_seconds": 626.8456802000001,
  "alive": 2000,
  "births": 5281,
  "deaths": 4281,
  "trades": 5568,
  "conservation": {
    "mass_total": 10182095.002478074,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3846206.423163567,
    "mass_drift": -3.735616157776865e-07,
    "mass_drift_absolute": -3.8036412820219994,
    "energy_in": 18432000.0,
    "energy_heat": 17834753.97358209,
    "energy_stored": 728651.977657753,
    "energy_balance_err": 0.31813779193907976
  },
  "violent_deaths": 3,
  "violent_deaths_share": 0.000700770847932726,
  "chemistry_plateau": false,
  "decisions_per_second": 126446.52218056384
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
