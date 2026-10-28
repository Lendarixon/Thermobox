# Thermobox metrics

Snapshots: 43

| Metric | Latest value |
| --- | ---: |
| tick | 1000 |
| n_alive | 0 |
| mass_total | 7579637.211951525 |
| mass_drift | 188562.44485663576 |
| energy_total | 140159.15745439247 |
| energy_balance_err | -110555.60770678386 |
| n_compounds | 838 |
| assembly_max | 8 |
| new_classes_window | 44 |
| gini_energy | 0.0 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.0 |
| belief_accuracy | 0.0 |
| novelty_spread_ticks | 1.0 |
| gene_diversity | 0.0 |
| most_traded_share | 0.0 |
| mean_age | 0.0 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 0 |
| energy_agent | 0.0 |
| energy_biomass | 137918.29701613428 |
| energy_inventory_waste | 2240.8604382581834 |
| interned_compounds | 1265 |
| trade_volume_share | 0.0 |
| belief_error | 0.0 |
| belief_accuracy_confidence | 0.0 |
| belief_random_error | 0.0 |
| belief_l2_accuracy | 0.0 |
| belief_kprop_accuracy | 0.0 |
| belief_samples | 0 |
| belief_kprop_samples | 0 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 6 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 60 |
| successful_seizures | 3 |
| nonlethal_seizures | 60 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1000 |
| deaths_violence_cumulative_frac | 0.0 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| phys_T_mean | 0.7545634361825015 |
| phys_T_min | 0.6319663387835687 |
| phys_T_max | 0.8937989080614669 |
| phys_body_mass_mean | 0.0 |
| phys_integrity_mean | 0.0 |
| phys_damage_mean | 0.0 |
| phys_heat_budget_residual | 0.0006402656435966492 |
| thermal_stress_deaths_share | 0.583 |
| phys_thermal_stress_deaths_share | 0.583 |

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
  "ticks": 1000,
  "ticks_per_second": 25.802002215761892,
  "elapsed_seconds": 38.756682200000796,
  "alive": 0,
  "births": 0,
  "deaths": 1000,
  "trades": 0,
  "conservation": {
    "mass_total": 7579637.211951525,
    "mass_initial": 5459928.797468969,
    "mass_influx": 2119709.755178899,
    "mass_drift": -1.768813029682546e-07,
    "mass_drift_absolute": -1.3406963432207704,
    "energy_in": 9216000.0,
    "energy_heat": 9460105.308324466,
    "energy_stored": 140159.15745439247,
    "energy_balance_err": -110555.60770678386
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": false,
  "decisions_per_second": 65022.571145383576
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
