# Thermobox metrics

Snapshots: 210

| Metric | Latest value |
| --- | ---: |
| tick | 5000 |
| n_alive | 1539 |
| mass_total | 9654053.260805588 |
| mass_drift | -11.591706296429038 |
| energy_total | 253420.3003436818 |
| energy_balance_err | 0.05725380338844843 |
| n_compounds | 311 |
| assembly_max | 6 |
| new_classes_window | 3 |
| gini_energy | 0.2830408203668344 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.14285714285714285 |
| deaths_total | 28 |
| births | 20 |
| pollution_index | 9.257546248346443 |
| belief_accuracy | 0.6928342121369088 |
| novelty_spread_ticks | 5.0 |
| gene_diversity | 0.050933735770813234 |
| most_traded_share | 0.9458676473662568 |
| mean_age | 417.56205328135155 |
| energy_agent | 62047.16645358503 |
| energy_biomass | 23699.08608969458 |
| energy_inventory_waste | 167674.0478004022 |
| interned_compounds | 1483 |
| trade_volume_share | 0.0 |
| belief_error | 0.30716578786309123 |
| belief_accuracy_confidence | 0.7549029736833786 |
| belief_random_error | 0.3115826260093799 |
| belief_l2_accuracy | 0.6758030235162927 |
| belief_kprop_accuracy | 0.9379864382665332 |
| belief_samples | 47660 |
| belief_kprop_samples | 6127 |
| marketable_good_cid | 2 |
| retraded_volume | 5.225789292043236 |
| retraded_volume_cumulative | 9.285803230213585 |
| marketable_good_recent_cid | 2 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 10 |
| marketable_good_stability | 0.3 |
| marketable_good_retrade_rate | 0.3238201692187837 |
| repeat_seize_pairs | 869 |
| transfer_without_force | 9 |
| repeat_transfer_pairs | 3 |
| seizures | 14710 |
| successful_seizures | 7303 |
| nonlethal_seizures | 14167 |
| deaths_cumulative | 14593 |
| deaths_violence_cumulative_frac | 0.03782635510176112 |

## Run and conservation

```json
{
  "ticks": 5000,
  "ticks_per_second": 27.619186887614,
  "elapsed_seconds": 181.03356989999884,
  "alive": 1539,
  "births": 15132,
  "deaths": 14593,
  "trades": 205,
  "conservation": {
    "mass_total": 9654053.260805588,
    "mass_initial": 5441324.129587889,
    "mass_influx": 4212740.722923996,
    "mass_drift": -1.2007073158839409e-06,
    "mass_drift_absolute": -11.591706296429038,
    "energy_in": 46080000.0,
    "energy_heat": 45922388.900780074,
    "energy_stored": 253420.3003436818,
    "energy_balance_err": 0.05725380338844843
  },
  "violent_deaths": 552,
  "violent_deaths_share": 0.03782635510176112,
  "chemistry_plateau": false,
  "decisions_per_second": 177703.4672847841
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
