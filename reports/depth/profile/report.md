# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 32 |
| n_alive | 19933 |
| mass_total | 7283856.293319861 |
| mass_drift | -0.02928870322648436 |
| energy_total | 760557.4465208304 |
| energy_balance_err | 0.00046585104428231716 |
| n_compounds | 250 |
| assembly_max | 5 |
| new_classes_window | 250 |
| gini_energy | 0.1437944058958709 |
| price_cv_cells | 0.2819570241753385 |
| deaths_violence_frac | 1.0 |
| deaths_total | 26 |
| births | 0 |
| pollution_index | 0.3248256294046017 |
| belief_accuracy | 0.5784259553289097 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.032148562596720914 |
| most_traded_share | 0.10962093473851503 |
| mean_age | 32.0 |
| price_cv_cells_recent | 0.29250372486746357 |
| price_cv_pairs | 154 |
| price_observed_pair_cells | 1172 |
| energy_agent | 747182.866104126 |
| energy_biomass | 2838.1735261095346 |
| energy_inventory_waste | 10536.406890594877 |
| interned_compounds | 615 |
| trade_volume_share | 0.1017236052011441 |
| belief_error | 0.4215740446710903 |
| belief_accuracy_confidence | 0.6960540431521204 |
| belief_random_error | 0.3020998212300652 |
| belief_l2_accuracy | 0.5211785982855021 |
| belief_kprop_accuracy | 0.9253992210015887 |
| belief_samples | 219260 |
| belief_kprop_samples | 43650 |
| marketable_good_cid | 21 |
| retraded_volume | 268.539301673047 |
| retraded_volume_cumulative | 268.5393016730471 |
| marketable_good_recent_cid | 21 |
| most_traded_recent_share | 0.10962093473851504 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.1570504312487263 |
| repeat_seize_pairs | 23 |
| transfer_without_force | 13 |
| repeat_transfer_pairs | 0 |
| seizures | 2445 |
| successful_seizures | 1131 |
| nonlethal_seizures | 2379 |
| most_traded_good | staple food cid=21 atoms=(4, 4) bonds=((0, 1, 2),) |
| most_traded_good_role | staple food |
| most_traded_good_exergy | 3.1295329850015805 |
| most_traded_good_consumed_units | 24550.608215817872 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 67 |
| deaths_violence_cumulative_frac | 1.0 |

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
  "ticks": 32,
  "ticks_per_second": 1.670456262002349,
  "elapsed_seconds": 19.15644290000273,
  "alive": 19933,
  "births": 0,
  "deaths": 67,
  "trades": 1256,
  "conservation": {
    "mass_total": 7283856.293319861,
    "mass_initial": 6335892.38295579,
    "mass_influx": 947963.9396527751,
    "mass_drift": -4.021043562435506e-09,
    "mass_drift_absolute": -0.029288703575730324,
    "energy_in": 294912.0,
    "energy_heat": 996099.9899973077,
    "energy_stored": 760557.4465208304,
    "energy_balance_err": 0.00046585104428231716
  },
  "violent_deaths": 67,
  "violent_deaths_share": 1.0,
  "chemistry_plateau": false,
  "decisions_per_second": 101904.16701331217
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
