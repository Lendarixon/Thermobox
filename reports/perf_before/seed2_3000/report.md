# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 1997 |
| mass_total | 9349533.078634718 |
| mass_drift | -6.737404775805771 |
| energy_total | 1564547.2835680663 |
| energy_balance_err | -1.446427036775276 |
| n_compounds | 1154 |
| assembly_max | 6 |
| new_classes_window | 0 |
| gini_energy | 0.2277389497553446 |
| price_cv_cells | 0.4268051117918622 |
| deaths_violence_frac | 0.0 |
| deaths_total | 88 |
| births | 86 |
| pollution_index | 19.921016340736763 |
| belief_accuracy | 0.9987610898354031 |
| novelty_spread_ticks | 606.1818181818181 |
| gene_diversity | 0.06265172013260883 |
| most_traded_share | 0.4100397272504192 |
| mean_age | 537.5618427641463 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 2.9746730166912414,
  "elapsed_seconds": 1008.5142074999994,
  "alive": 1997,
  "births": 8334,
  "deaths": 7337,
  "trades": 6898,
  "conservation": {
    "mass_total": 9349533.07863473,
    "mass_initial": 4423749.111889601,
    "mass_influx": 4925790.7041498935,
    "mass_drift": -7.206135166142558e-07,
    "mass_drift_absolute": -6.737404765561223,
    "energy_in": 27648000.0,
    "energy_heat": 26228436.763441756,
    "energy_stored": 1564547.2835680663,
    "energy_balance_err": -1.446427036775276
  },
  "violent_deaths": 1,
  "violent_deaths_share": 0.0001362954886193267,
  "chemistry_plateau": false,
  "decisions_per_second": 127126.11764963965
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
