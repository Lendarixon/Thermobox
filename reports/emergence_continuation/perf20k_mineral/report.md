# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11716 |
| mass_total | 8028714.681335069 |
| mass_drift | -0.05855179810896516 |
| energy_total | 133113.33024691464 |
| energy_balance_err | -4.50965017080307e-05 |
| n_compounds | 167 |
| assembly_max | 6 |
| new_classes_window | 167 |
| gini_energy | 0.39155293176825756 |
| price_cv_cells | 0.39746237077223046 |
| deaths_violence_frac | 0.017127286882055275 |
| deaths_total | 7707 |
| births | 0 |
| pollution_index | 0.985253440219541 |
| belief_accuracy | 0.5686422043607321 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.031594077207144765 |
| most_traded_share | 0.11233420747845436 |
| mean_age | 64.0 |
| energy_agent | 117811.56636750657 |
| energy_biomass | 2234.095416737375 |
| energy_inventory_waste | 13067.668462670696 |
| interned_compounds | 532 |
| trade_volume_share | 0.15519796066623645 |
| belief_error | 0.4313577956392679 |
| belief_accuracy_confidence | 0.673542706465955 |
| belief_random_error | 0.3035848624095835 |
| belief_l2_accuracy | 0.5308272619654165 |
| belief_kprop_accuracy | 0.9276452630709174 |
| belief_samples | 171420 |
| belief_kprop_samples | 23894 |
| marketable_good_cid | 3 |
| retraded_volume | 734.212298576775 |
| retraded_volume_cumulative | 734.2122985767751 |
| marketable_good_recent_cid | 3 |
| most_traded_recent_share | 0.11233420747845438 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.1845621348363389 |
| repeat_seize_pairs | 177 |
| transfer_without_force | 44 |
| repeat_transfer_pairs | 9 |
| seizures | 9172 |
| successful_seizures | 4060 |
| nonlethal_seizures | 8902 |
| deaths_cumulative | 8284 |
| deaths_violence_cumulative_frac | 0.03271366489618542 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 4.864845138410696,
  "elapsed_seconds": 13.155608900000516,
  "alive": 11716,
  "births": 0,
  "deaths": 8284,
  "trades": 2771,
  "conservation": {
    "mass_total": 8028714.681335069,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1692822.3569310778,
    "mass_drift": -7.2927983544386e-09,
    "mass_drift_absolute": -0.05855179764330387,
    "energy_in": 589824.0,
    "energy_heat": 1918456.106782171,
    "energy_stored": 133113.33024691464,
    "energy_balance_err": -4.50965017080307e-05
  },
  "violent_deaths": 271,
  "violent_deaths_share": 0.03271366489618542,
  "chemistry_plateau": false,
  "decisions_per_second": 188004.1031911815
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
