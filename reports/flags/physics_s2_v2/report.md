# Thermobox metrics

Snapshots: 64

| Metric | Latest value |
| --- | ---: |
| tick | 1500 |
| n_alive | 2000 |
| mass_total | 8443436.851463854 |
| mass_drift | -9.084330844811007e-07 |
| energy_total | 226077.83187481985 |
| energy_balance_err | 0.023815212392946705 |
| n_compounds | 2443 |
| assembly_max | 11 |
| new_classes_window | 226 |
| gini_energy | 0.3895679028335397 |
| price_cv_cells | 0.6476352375965295 |
| deaths_violence_frac | 0.22018348623853212 |
| deaths_total | 109 |
| births | 111 |
| pollution_index | 0.0 |
| belief_accuracy | 0.5767634399658216 |
| novelty_spread_ticks | 13.0 |
| gene_diversity | 0.061374865444540544 |
| most_traded_share | 0.2342027967522845 |
| mean_age | 178.1455 |
| price_cv_cells_recent | 0.5523072865523156 |
| price_cv_pairs | 101 |
| price_observed_pair_cells | 882 |
| energy_agent | 101053.86583319306 |
| energy_biomass | 62479.148089078684 |
| energy_inventory_waste | 62544.8179525481 |
| interned_compounds | 7901 |
| trade_volume_share | 0.47414177390661866 |
| belief_error | 0.4232365600341784 |
| belief_accuracy_confidence | 0.6233518225127881 |
| belief_random_error | 0.4917760022903358 |
| belief_l2_accuracy | 0.5545982098582414 |
| belief_kprop_accuracy | 0.9337042742752781 |
| belief_samples | 92200 |
| belief_kprop_samples | 7616 |
| marketable_good_cid | 3 |
| retraded_volume | 17.86839133012722 |
| retraded_volume_cumulative | 53.84363194090879 |
| marketable_good_recent_cid | 3 |
| most_traded_recent_share | 0.33019306439967455 |
| marketable_good_windows | 5 |
| marketable_good_stability | 0.4 |
| marketable_good_retrade_rate | 0.0941145866609985 |
| repeat_seize_pairs | 15261 |
| transfer_without_force | 339 |
| repeat_transfer_pairs | 90 |
| seizures | 79851 |
| successful_seizures | 31468 |
| nonlethal_seizures | 77827 |
| most_traded_good | element cid=3 atoms=(3,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 19.71794008459495 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8612 |
| deaths_violence_cumulative_frac | 0.23629818857408266 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| phys_T_mean | 0.9983910748011164 |
| phys_T_min | 0.8736299224197741 |
| phys_T_max | 1.0915857846820336 |
| phys_body_mass_mean | 145.82247924804688 |
| phys_integrity_mean | 0.9132934808731079 |
| phys_damage_mean | 0.477394163608551 |
| phys_heat_budget_residual | -0.02576615661382675 |
| phys_heat_budget_relative | -1.8556296615170884e-09 |
| thermal_stress_deaths_share | 0.11391082210868556 |
| phys_thermal_stress_deaths_share | 0.11391082210868556 |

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
  "ticks": 1500,
  "ticks_per_second": 4.04378079942441,
  "elapsed_seconds": 370.93998770000326,
  "alive": 2000,
  "births": 9612,
  "deaths": 8612,
  "trades": 906,
  "conservation": {
    "mass_total": 8443436.851463854,
    "mass_initial": 5225208.565584244,
    "mass_influx": 3218235.9561839616,
    "mass_drift": -9.084330844811007e-07,
    "mass_drift_absolute": -7.670304350554943,
    "energy_in": 13824000.0,
    "energy_heat": 13859324.04418409,
    "energy_stored": 226077.83187481985,
    "energy_balance_err": 0.023815212392946705
  },
  "violent_deaths": 2035,
  "violent_deaths_share": 0.23629818857408266,
  "chemistry_plateau": false,
  "decisions_per_second": 91759.13842272654
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
