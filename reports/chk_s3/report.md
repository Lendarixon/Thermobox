# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 14 |
| mass_total | 6150761.9353905795 |
| mass_drift | -3.2619229024276137 |
| energy_total | 135571.8175450025 |
| energy_balance_err | 0.00528011639835313 |
| n_compounds | 199 |
| assembly_max | 3 |
| new_classes_window | 2 |
| gini_energy | 0.15926580613317287 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 1 |
| births | 2 |
| pollution_index | 2.192939382448676 |
| belief_accuracy | 0.7741463177660198 |
| novelty_spread_ticks | 1219.25 |
| gene_diversity | 0.04077044052915284 |
| most_traded_share | 0.0 |
| mean_age | 492.2857142857143 |
| energy_agent | 877.947603225708 |
| energy_biomass | 115029.39891463787 |
| energy_inventory_waste | 19664.47102713892 |
| interned_compounds | 1081 |
| trade_volume_share | 0.0 |
| belief_error | 0.22585368223398017 |
| belief_accuracy_confidence | 0.8040341867591347 |
| belief_random_error | 0.3426538462372011 |
| belief_l2_accuracy | 0.7515323240302618 |
| belief_kprop_accuracy | 0.9428130334452468 |
| belief_samples | 1150 |
| belief_kprop_samples | 155 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 21 |
| transfer_without_force | 1 |
| repeat_transfer_pairs | 0 |
| seizures | 392 |
| successful_seizures | 197 |
| nonlethal_seizures | 373 |
| deaths_cumulative | 1535 |
| deaths_violence_cumulative_frac | 0.012377850162866449 |

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 55.020209124551975,
  "elapsed_seconds": 54.525419800000236,
  "alive": 14,
  "births": 549,
  "deaths": 1535,
  "trades": 30,
  "conservation": {
    "mass_total": 6150761.9353905795,
    "mass_initial": 3940967.4244598746,
    "mass_influx": 2209797.7728536073,
    "mass_drift": -5.30327983232452e-07,
    "mass_drift_absolute": -3.2619229024276137,
    "energy_in": 27648000.0,
    "energy_heat": 27641081.729991935,
    "energy_stored": 135571.8175450025,
    "energy_balance_err": 0.00528011639835313
  },
  "violent_deaths": 19,
  "violent_deaths_share": 0.012377850162866449,
  "chemistry_plateau": false,
  "decisions_per_second": 82352.41502731577
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
