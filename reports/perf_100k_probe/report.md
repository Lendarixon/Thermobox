# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 48874 |
| mass_total | 7935268.664380589 |
| mass_drift | 0.0014407862909138203 |
| energy_total | 453725.9434592486 |
| energy_balance_err | -7.047172402963042e-05 |
| n_compounds | 512 |
| assembly_max | 3 |
| new_classes_window | 1 |
| gini_energy | 0.39701409197268034 |
| price_cv_cells | 0.3427192271892261 |
| deaths_violence_frac | 2.1299708193997742e-05 |
| deaths_total | 46949 |
| births | 0 |
| pollution_index | 1.0985788300725348 |
| belief_accuracy | 0.9941358894048957 |
| novelty_spread_ticks | 48.0 |
| gene_diversity | 0.031549361873329504 |
| most_traded_share | 0.10322944590916658 |
| mean_age | 64.0 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 1.0536282402120205,
  "elapsed_seconds": 60.74248729999999,
  "alive": 48874,
  "births": 1020,
  "deaths": 52146,
  "trades": 26359,
  "conservation": {
    "mass_total": 7935268.664380589,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1599376.2799840127,
    "mass_drift": 1.815674828130312e-10,
    "mass_drift_absolute": 0.0014407867565751076,
    "energy_in": 589824.0,
    "energy_heat": 7198154.473358244,
    "energy_stored": 453725.9434592486,
    "energy_balance_err": -7.047172402963042e-05
  },
  "violent_deaths": 20,
  "violent_deaths_share": 0.0003835385264449814,
  "chemistry_plateau": false,
  "decisions_per_second": 165684.56699526226
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
