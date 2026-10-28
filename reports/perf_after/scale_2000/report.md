# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 2346 |
| mass_total | 7916573.60655078 |
| mass_drift | -0.02891078870743513 |
| energy_total | 202373.88566567237 |
| energy_balance_err | 1.8264399841427803e-06 |
| n_compounds | 135 |
| assembly_max | 3 |
| new_classes_window | 9 |
| gini_energy | 0.18735784573346215 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 21 |
| births | 66 |
| pollution_index | 1.162492239677286 |
| belief_accuracy | 0.9997102466053182 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.03438840155620035 |
| most_traded_share | 0.41998349667887575 |
| mean_age | 59.36487638533674 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 30.624296867350104,
  "elapsed_seconds": 2.089843899999323,
  "alive": 2346,
  "births": 380,
  "deaths": 34,
  "trades": 8,
  "conservation": {
    "mass_total": 7916573.60655078,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1580681.2525057793,
    "mass_drift": -3.651932014872178e-09,
    "mass_drift_absolute": -0.02891078870743513,
    "energy_in": 589824.0,
    "energy_heat": 588973.0673954394,
    "energy_stored": 202373.88566567237,
    "energy_balance_err": 1.8264399841427803e-06
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": false,
  "decisions_per_second": 163863.77664735288
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
