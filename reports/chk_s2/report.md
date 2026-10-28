# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 725 |
| mass_total | 7759313.9463859955 |
| mass_drift | -4.123593313153833 |
| energy_total | 438040.2294281107 |
| energy_balance_err | 0.08422155486186966 |
| n_compounds | 310 |
| assembly_max | 5 |
| new_classes_window | 17 |
| gini_energy | 0.16186808474575787 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.15789473684210525 |
| deaths_total | 19 |
| births | 37 |
| pollution_index | 3.7395875921008375 |
| belief_accuracy | 0.7524293480867601 |
| novelty_spread_ticks | 694.9090909090909 |
| gene_diversity | 0.0512969076359088 |
| most_traded_share | 0.0 |
| mean_age | 342.0551724137931 |
| energy_agent | 50451.9808236137 |
| energy_biomass | 109820.96433458081 |
| energy_inventory_waste | 277767.2842699162 |
| interned_compounds | 2434 |
| trade_volume_share | 0.0 |
| belief_error | 0.2475706519132399 |
| belief_accuracy_confidence | 0.7730978932291804 |
| belief_random_error | 0.3285631584265765 |
| belief_l2_accuracy | 0.7387028375675592 |
| belief_kprop_accuracy | 0.9498805899479759 |
| belief_samples | 46460 |
| belief_kprop_samples | 3820 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 340 |
| transfer_without_force | 10 |
| repeat_transfer_pairs | 3 |
| seizures | 2905 |
| successful_seizures | 1468 |
| nonlethal_seizures | 2815 |
| deaths_cumulative | 2691 |
| deaths_violence_cumulative_frac | 0.03418803418803419 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 32.97060937236397,
  "elapsed_seconds": 90.9901289999998,
  "alive": 725,
  "births": 2416,
  "deaths": 2691,
  "trades": 122,
  "conservation": {
    "mass_total": 7759313.9463859955,
    "mass_initial": 4423749.111889601,
    "mass_influx": 3335568.958089708,
    "mass_drift": -5.314375922598529e-07,
    "mass_drift_absolute": -4.123593312688172,
    "energy_in": 27648000.0,
    "energy_heat": 27354942.28693312,
    "energy_stored": 438040.2294281107,
    "energy_balance_err": 0.08422155486186966
  },
  "violent_deaths": 92,
  "violent_deaths_share": 0.03418803418803419,
  "chemistry_plateau": false,
  "decisions_per_second": 116550.66845374084
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
