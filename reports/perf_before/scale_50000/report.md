# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 25795 |
| mass_total | 7996504.736262684 |
| mass_drift | -0.001958419568836689 |
| energy_total | 253817.0405461205 |
| energy_balance_err | -3.746559377759695e-05 |
| n_compounds | 362 |
| assembly_max | 3 |
| new_classes_window | 1 |
| gini_energy | 0.3960863212374979 |
| price_cv_cells | 0.3835897576434377 |
| deaths_violence_frac | 4.4472115983278487e-05 |
| deaths_total | 22486 |
| births | 0 |
| pollution_index | 0.9976924750762836 |
| belief_accuracy | 0.9943650168344197 |
| novelty_spread_ticks | 28.0 |
| gene_diversity | 0.031543690069109065 |
| most_traded_share | 0.08822740143950193 |
| mean_age | 64.0 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 0.32091225325091216,
  "elapsed_seconds": 199.43146250000063,
  "alive": 25795,
  "births": 556,
  "deaths": 24761,
  "trades": 12077,
  "conservation": {
    "mass_total": 7996504.736262678,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1660612.3552653138,
    "mass_drift": -2.4491014773134574e-10,
    "mass_drift_absolute": -0.0019584251567721367,
    "energy_in": 589824.0,
    "energy_heat": 3898805.0582528305,
    "energy_stored": 253817.0405461205,
    "energy_balance_err": -3.746559377759695e-05
  },
  "violent_deaths": 13,
  "violent_deaths_share": 0.0005250191833932393,
  "chemistry_plateau": false,
  "decisions_per_second": 143290.08265591582
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
