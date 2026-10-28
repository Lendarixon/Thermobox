# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 31 |
| mass_total | 9522885.808728399 |
| mass_drift | -2.902340682223439 |
| energy_total | 182391.75582919 |
| energy_balance_err | 0.011323149228701368 |
| n_compounds | 349 |
| assembly_max | 4 |
| new_classes_window | 8 |
| gini_energy | 0.12285118390992467 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 2 |
| births | 1 |
| pollution_index | 5.289586127159861 |
| belief_accuracy | 0.7407998813546638 |
| novelty_spread_ticks | 1212.4166666666667 |
| gene_diversity | 0.0178391365523786 |
| most_traded_share | 0.0 |
| mean_age | 436.0967741935484 |
| energy_agent | 2251.949375152588 |
| energy_biomass | 128205.33455970738 |
| energy_inventory_waste | 51934.471894330025 |
| interned_compounds | 1925 |
| trade_volume_share | 0.0 |
| belief_error | 0.2592001186453362 |
| belief_accuracy_confidence | 0.7831422398422084 |
| belief_random_error | 0.3042681518368119 |
| belief_l2_accuracy | 0.7213180908467394 |
| belief_kprop_accuracy | 0.9469879967324605 |
| belief_samples | 2450 |
| belief_kprop_samples | 223 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 37 |
| transfer_without_force | 1 |
| repeat_transfer_pairs | 0 |
| seizures | 562 |
| successful_seizures | 282 |
| nonlethal_seizures | 544 |
| deaths_cumulative | 1698 |
| deaths_violence_cumulative_frac | 0.01060070671378092 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 47.64192784394995,
  "elapsed_seconds": 62.96974399999999,
  "alive": 31,
  "births": 729,
  "deaths": 1698,
  "trades": 30,
  "conservation": {
    "mass_total": 9522885.808728399,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3186996.3281132914,
    "mass_drift": -3.047752389303739e-07,
    "mass_drift_absolute": -2.902340682223439,
    "energy_in": 27648000.0,
    "energy_heat": 27597014.502225295,
    "energy_stored": 182391.75582919,
    "energy_balance_err": 0.011323149228701368
  },
  "violent_deaths": 18,
  "violent_deaths_share": 0.01060070671378092,
  "chemistry_plateau": false,
  "decisions_per_second": 86371.3996387947
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
