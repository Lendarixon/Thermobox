# Thermobox metrics

Snapshots: 10

| Metric | Latest value |
| --- | ---: |
| tick | 200 |
| n_alive | 3 |
| mass_total | 8955361.68802832 |
| mass_drift | -0.059085081331431866 |
| energy_total | 41298.51035585993 |
| energy_balance_err | 6.509078957606107e-06 |
| n_compounds | 37 |
| assembly_max | 3 |
| new_classes_window | 0 |
| gini_energy | 0.13474112831695462 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 4 |
| births | 0 |
| pollution_index | 0.5373244789175141 |
| belief_accuracy | 1.0 |
| novelty_spread_ticks | 13.0 |
| gene_diversity | 0.021541287538980734 |
| most_traded_share | 0.0 |
| mean_age | 200.0 |

## Run and conservation

```json
{
  "ticks": 200,
  "ticks_per_second": 7.713561312806092,
  "elapsed_seconds": 25.928360699999757,
  "alive": 3,
  "births": 102,
  "deaths": 1099,
  "trades": 10,
  "conservation": {
    "mass_total": 8955361.68802832,
    "mass_initial": 6265644.697306052,
    "mass_influx": 2689717.04980735,
    "mass_drift": -6.597732613291633e-09,
    "mass_drift_absolute": -0.05908508226275444,
    "energy_in": 1843200.0,
    "energy_heat": 1878347.1466750472,
    "energy_stored": 41298.51035585993,
    "energy_balance_err": 6.509078957606107e-06
  },
  "chemistry_plateau": true,
  "decisions_per_second": 117519.01912846908
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
