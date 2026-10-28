# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 2000 |
| mass_total | 6923641.505949012 |
| mass_drift | -7.032900371123105 |
| energy_total | 202780.65683610967 |
| energy_balance_err | 0.05507382520590909 |
| n_compounds | 1605 |
| assembly_max | 11 |
| new_classes_window | 60 |
| gini_energy | 0.2027386277147738 |
| price_cv_cells | 0.5008265836563401 |
| deaths_violence_frac | 0.2553191489361702 |
| deaths_total | 47 |
| births | 47 |
| pollution_index | 0.4440893546621868 |
| belief_accuracy | 0.7465080171926309 |
| novelty_spread_ticks | 1345.5 |
| gene_diversity | 0.05355706452830644 |
| most_traded_share | 0.2871996162013185 |
| mean_age | 496.763 |
| price_cv_cells_recent | 0.3350750908771987 |
| price_cv_pairs | 62 |
| price_observed_pair_cells | 389 |
| energy_agent | 120005.80624854565 |
| energy_biomass | 36770.54719834632 |
| energy_inventory_waste | 46004.303389217705 |
| interned_compounds | 4407 |
| trade_volume_share | 0.4915925753285626 |
| belief_error | 0.25349198280736907 |
| belief_accuracy_confidence | 0.7682422554052755 |
| belief_random_error | 0.32652939985756324 |
| belief_l2_accuracy | 0.7328809737913381 |
| belief_kprop_accuracy | 0.9504932715330298 |
| belief_samples | 91220 |
| belief_kprop_samples | 11528 |
| marketable_good_cid | 7 |
| retraded_volume | 0.8582656390514436 |
| retraded_volume_cumulative | 1.8412145396075545 |
| marketable_good_recent_cid | 7 |
| most_traded_recent_share | 0.6158532282307047 |
| marketable_good_windows | 6 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.036123394178343836 |
| repeat_seize_pairs | 1274 |
| transfer_without_force | 46 |
| repeat_transfer_pairs | 14 |
| seizures | 18211 |
| successful_seizures | 8819 |
| nonlethal_seizures | 17361 |
| most_traded_good | element cid=7 atoms=(7,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 11272 |
| deaths_violence_cumulative_frac | 0.07594038325053229 |

price_cv_cells: cumulative volume-weighted realized prices per pair/cell;
mean CV over pairs observed in >=2 cells. price_cv_pairs is the denominator.
Zero with no comparable pairs means insufficient spatial observations.
price_cv_cells_recent uses only the latest snapshot interval.
Historical cell prices include time effects; this is not a simultaneous quote spread.
most_traded_share measures received-then-resold units, not all barter volume.
A high share alone does not demonstrate stable Menger-style money.
mass_drift in the table is absolute; conservation.mass_drift in the run ledger is relative.
conservation.mass_drift_absolute exposes the absolute ledger residual.

## Run and conservation

```json
{
  "ticks": 3000,
  "ticks_per_second": 16.977486826462357,
  "elapsed_seconds": 176.7045988999962,
  "alive": 2000,
  "births": 12272,
  "deaths": 11272,
  "trades": 392,
  "conservation": {
    "mass_total": 6923641.505949012,
    "mass_initial": 4423749.111889601,
    "mass_influx": 2499899.4269597824,
    "mass_drift": -1.0157795174215384e-06,
    "mass_drift_absolute": -7.032900371588767,
    "energy_in": 27648000.0,
    "energy_heat": 27590201.88867285,
    "energy_stored": 202780.65683610967,
    "energy_balance_err": 0.05507382520590909
  },
  "violent_deaths": 856,
  "violent_deaths_share": 0.07594038325053229,
  "chemistry_plateau": false,
  "decisions_per_second": 117971.09873226391
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
