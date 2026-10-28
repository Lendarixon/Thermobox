# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 32 |
| n_alive | 20138 |
| mass_total | 7280169.468890612 |
| mass_drift | -0.021033056895248592 |
| energy_total | 765865.0839635222 |
| energy_balance_err | -1.2129312381148338e-06 |
| n_compounds | 195 |
| assembly_max | 3 |
| new_classes_window | 8 |
| gini_energy | 0.14748195528173724 |
| price_cv_cells | 0.25704693970630227 |
| deaths_violence_frac | 0.006535947712418301 |
| deaths_total | 153 |
| births | 1 |
| pollution_index | 0.6129178226310342 |
| belief_accuracy | 0.9947766959658224 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03234841827857253 |
| most_traded_share | 0.09310329753094868 |
| mean_age | 31.925712583176086 |

## Run and conservation

```json
{
  "ticks": 32,
  "ticks_per_second": 5.4189772889479535,
  "elapsed_seconds": 5.90517329999966,
  "alive": 20138,
  "births": 309,
  "deaths": 171,
  "trades": 1650,
  "conservation": {
    "mass_total": 7280169.468890612,
    "mass_initial": 6335892.38295579,
    "mass_influx": 944277.1069678793,
    "mass_drift": -2.8890889203576003e-09,
    "mass_drift_absolute": -0.021033057011663914,
    "energy_in": 294912.0,
    "energy_heat": 990792.3530216798,
    "energy_stored": 765865.0839635222,
    "energy_balance_err": -1.2129312381148338e-06
  },
  "violent_deaths": 2,
  "violent_deaths_share": 0.011695906432748537,
  "chemistry_plateau": false,
  "decisions_per_second": 171389.3162914665
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
