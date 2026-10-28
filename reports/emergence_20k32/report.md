# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 32 |
| n_alive | 19980 |
| mass_total | 7284157.382548969 |
| mass_drift | -0.020624990458600223 |
| energy_total | 765211.6096313808 |
| energy_balance_err | -2.417829819023609e-06 |
| n_compounds | 146 |
| assembly_max | 4 |
| new_classes_window | 146 |
| gini_energy | 0.1423130740095191 |
| price_cv_cells | 0.3281676824654204 |
| deaths_violence_frac | 1.0 |
| deaths_total | 5 |
| births | 0 |
| pollution_index | 0.612074542364707 |
| belief_accuracy | 0.5745331601115777 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03215185817757865 |
| most_traded_share | 0.12125992532309497 |
| mean_age | 32.0 |
| energy_agent | 748403.0686149597 |
| energy_biomass | 4498.108042306263 |
| energy_inventory_waste | 12310.432974114785 |
| interned_compounds | 365 |
| trade_volume_share | 0.10060190935156385 |
| belief_error | 0.42546683988842227 |
| belief_accuracy_confidence | 0.689959423447815 |
| belief_random_error | 0.3026503126676023 |
| belief_l2_accuracy | 0.5186867676564049 |
| belief_kprop_accuracy | 0.9256771364926061 |
| belief_samples | 225050 |
| belief_kprop_samples | 42765 |
| marketable_good_cid | 2 |
| retraded_volume | 404.96214996084706 |
| marketable_good_retrade_rate | 0.14253993210970886 |
| repeat_seize_pairs | 29 |
| transfer_without_force | 27 |
| repeat_transfer_pairs | 4 |
| seizures | 2511 |
| successful_seizures | 1099 |
| nonlethal_seizures | 2491 |
| deaths_cumulative | 20 |
| deaths_violence_cumulative_frac | 1.0 |

## Run and conservation

```json
{
  "ticks": 32,
  "ticks_per_second": 4.30056197593563,
  "elapsed_seconds": 7.440888000000996,
  "alive": 19980,
  "births": 0,
  "deaths": 20,
  "trades": 1597,
  "conservation": {
    "mass_total": 7284157.382548969,
    "mass_initial": 6335892.38295579,
    "mass_influx": 948265.0202181701,
    "mass_drift": -2.8314861189062888e-09,
    "mass_drift_absolute": -0.020624990575015545,
    "energy_in": 294912.0,
    "energy_heat": 991445.8273550262,
    "energy_stored": 765211.6096313808,
    "energy_balance_err": -2.417829819023609e-06
  },
  "violent_deaths": 20,
  "violent_deaths_share": 1.0,
  "chemistry_plateau": false,
  "decisions_per_second": 198067.61131330937
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
