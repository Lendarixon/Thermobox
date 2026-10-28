# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11691 |
| mass_total | 8029990.933563806 |
| mass_drift | -0.004688096698373556 |
| energy_total | 132638.153174322 |
| energy_balance_err | 3.6190118407830596e-05 |
| n_compounds | 174 |
| assembly_max | 7 |
| new_classes_window | 174 |
| gini_energy | 0.3910525309197048 |
| price_cv_cells | 0.3764451084253691 |
| deaths_violence_frac | 0.017339544513457556 |
| deaths_total | 7728 |
| births | 0 |
| pollution_index | 0.9800219702431924 |
| belief_accuracy | 0.5684246220839543 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03161244622214772 |
| most_traded_share | 0.11022299069937065 |
| mean_age | 64.0 |
| energy_agent | 117348.20237397595 |
| energy_biomass | 2159.3900108868957 |
| energy_inventory_waste | 13130.56078945917 |
| interned_compounds | 508 |
| trade_volume_share | 0.139937956884211 |
| belief_error | 0.4315753779160457 |
| belief_accuracy_confidence | 0.6730882840029561 |
| belief_random_error | 0.3037286772406797 |
| belief_l2_accuracy | 0.530508474338843 |
| belief_kprop_accuracy | 0.9278286573874887 |
| belief_samples | 170990 |
| belief_kprop_samples | 23721 |
| marketable_good_cid | 4 |
| retraded_volume | 734.8722876353447 |
| retraded_volume_cumulative | 734.8722876353448 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.11022299069937068 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.1371241548274709 |
| repeat_seize_pairs | 193 |
| transfer_without_force | 51 |
| repeat_transfer_pairs | 6 |
| seizures | 9370 |
| successful_seizures | 4284 |
| nonlethal_seizures | 9081 |
| deaths_cumulative | 8309 |
| deaths_violence_cumulative_frac | 0.03490191358767601 |

## Run and conservation

```json
{
  "ticks": 64,
  "ticks_per_second": 4.467993095135696,
  "elapsed_seconds": 14.324104499999521,
  "alive": 11691,
  "births": 0,
  "deaths": 8309,
  "trades": 2854,
  "conservation": {
    "mass_total": 8029990.933563806,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1694098.5552961132,
    "mass_drift": -5.838234688039913e-10,
    "mass_drift_absolute": -0.0046880971640348434,
    "energy_in": 589824.0,
    "energy_heat": 1918931.283773477,
    "energy_stored": 132638.153174322,
    "energy_balance_err": 3.6190118407830596e-05
  },
  "violent_deaths": 290,
  "violent_deaths_share": 0.03490191358767601,
  "chemistry_plateau": false,
  "decisions_per_second": 184618.09339441638
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
