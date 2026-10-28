# Thermobox metrics

Snapshots: 64

| Metric | Latest value |
| --- | ---: |
| tick | 1500 |
| n_alive | 2000 |
| mass_total | 8720244.462142635 |
| mass_drift | -1.282747776794039e-06 |
| energy_total | 212847.49292180475 |
| energy_balance_err | 0.023727009334834293 |
| n_compounds | 2504 |
| assembly_max | 13 |
| new_classes_window | 237 |
| gini_energy | 0.4053990398766638 |
| price_cv_cells | 0.6672410342120452 |
| deaths_violence_frac | 0.12087912087912088 |
| deaths_total | 91 |
| births | 93 |
| pollution_index | 0.0 |
| belief_accuracy | 0.5757170053306956 |
| novelty_spread_ticks | 14.0 |
| gene_diversity | 0.05962109015643023 |
| most_traded_share | 0.2608176225106904 |
| mean_age | 172.944 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 94 |
| price_observed_pair_cells | 755 |
| energy_agent | 95644.2463618666 |
| energy_biomass | 61195.84933140978 |
| energy_inventory_waste | 56007.397228528374 |
| interned_compounds | 8201 |
| trade_volume_share | 0.3126522364131987 |
| belief_error | 0.4242829946693044 |
| belief_accuracy_confidence | 0.6232424150899863 |
| belief_random_error | 0.4916362066193796 |
| belief_l2_accuracy | 0.5526819971424485 |
| belief_kprop_accuracy | 0.9292401941117246 |
| belief_samples | 86730 |
| belief_kprop_samples | 7517 |
| marketable_good_cid | 3 |
| retraded_volume | 7.018393180549159 |
| retraded_volume_cumulative | 33.12706025274028 |
| marketable_good_recent_cid | 1 |
| most_traded_recent_share | 0.3562672566972281 |
| marketable_good_windows | 5 |
| marketable_good_stability | 0.6 |
| marketable_good_retrade_rate | 0.07420033105782269 |
| repeat_seize_pairs | 14855 |
| transfer_without_force | 308 |
| repeat_transfer_pairs | 84 |
| seizures | 80253 |
| successful_seizures | 30864 |
| nonlethal_seizures | 78153 |
| most_traded_good | element cid=3 atoms=(3,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 45.4459924856254 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8864 |
| deaths_violence_cumulative_frac | 0.2381543321299639 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| phys_T_mean | 0.9986651100598422 |
| phys_T_min | 0.8811641631786176 |
| phys_T_max | 1.0847024098158342 |
| phys_body_mass_mean | 144.06671142578125 |
| phys_integrity_mean | 0.9082638621330261 |
| phys_damage_mean | 0.4498257339000702 |
| phys_heat_budget_residual | -0.01741906628012657 |
| phys_heat_budget_relative | -1.2527996723331246e-09 |
| thermal_stress_deaths_share | 0.110221119133574 |
| phys_thermal_stress_deaths_share | 0.110221119133574 |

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
  "ticks_per_second": 3.0480850256977643,
  "elapsed_seconds": 492.11225650000415,
  "alive": 2000,
  "births": 9864,
  "deaths": 8864,
  "trades": 778,
  "conservation": {
    "mass_total": 8720244.462142635,
    "mass_initial": 5459928.797468969,
    "mass_influx": 3260326.8505622125,
    "mass_drift": -1.282747776794039e-06,
    "mass_drift_absolute": -11.185888545587659,
    "energy_in": 13824000.0,
    "energy_heat": 13884861.34142326,
    "energy_stored": 212847.49292180475,
    "energy_balance_err": 0.023727009334834293
  },
  "violent_deaths": 2111,
  "violent_deaths_share": 0.2381543321299639,
  "chemistry_plateau": false,
  "decisions_per_second": 68287.34006665203
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
