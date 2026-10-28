# Thermobox metrics

Snapshots: 210

| Metric | Latest value |
| --- | ---: |
| tick | 5000 |
| n_alive | 1854 |
| mass_total | 8327494.641592817 |
| mass_drift | -10.1327990363352 |
| energy_total | 282014.26880050846 |
| energy_balance_err | -0.05557765462435782 |
| n_compounds | 477 |
| assembly_max | 6 |
| new_classes_window | 14 |
| gini_energy | 0.2825335437593004 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.03225806451612903 |
| deaths_total | 31 |
| births | 31 |
| pollution_index | 9.94762205550099 |
| belief_accuracy | 0.6702864998912471 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.051876406024301214 |
| most_traded_share | 0.26442265042282137 |
| mean_age | 402.03829557713055 |
| energy_agent | 76653.65154775977 |
| energy_biomass | 22613.864039695916 |
| energy_inventory_waste | 182746.75321305278 |
| interned_compounds | 2309 |
| trade_volume_share | 0.0 |
| belief_error | 0.3297135001087529 |
| belief_accuracy_confidence | 0.7231434112264815 |
| belief_random_error | 0.31109779486141415 |
| belief_l2_accuracy | 0.6533891548172299 |
| belief_kprop_accuracy | 0.936539825021344 |
| belief_samples | 66490 |
| belief_kprop_samples | 8377 |
| marketable_good_cid | 27 |
| retraded_volume | 5.161954739847927 |
| retraded_volume_cumulative | 24.13086343420856 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.6778730104576643 |
| marketable_good_windows | 13 |
| marketable_good_stability | 0.3076923076923077 |
| marketable_good_retrade_rate | 0.20415459570168581 |
| repeat_seize_pairs | 2040 |
| transfer_without_force | 30 |
| repeat_transfer_pairs | 9 |
| seizures | 26961 |
| successful_seizures | 13222 |
| nonlethal_seizures | 25723 |
| deaths_cumulative | 19159 |
| deaths_violence_cumulative_frac | 0.0650347095359883 |

## Run and conservation

```json
{
  "ticks": 5000,
  "ticks_per_second": 22.744072533067047,
  "elapsed_seconds": 219.83749800000078,
  "alive": 1854,
  "births": 20013,
  "deaths": 19159,
  "trades": 438,
  "conservation": {
    "mass_total": 8327494.641592817,
    "mass_initial": 4616672.70790571,
    "mass_influx": 3710832.066486144,
    "mass_drift": -1.2167869381426857e-06,
    "mass_drift_absolute": -10.132799036800861,
    "energy_in": 46080000.0,
    "energy_heat": 45930640.98977172,
    "energy_stored": 282014.26880050846,
    "energy_balance_err": -0.05557765462435782
  },
  "violent_deaths": 1246,
  "violent_deaths_share": 0.0650347095359883,
  "chemistry_plateau": false,
  "decisions_per_second": 190436.95161842235
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
