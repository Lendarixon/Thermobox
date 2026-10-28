# Thermobox metrics

Snapshots: 43

| Metric | Latest value |
| --- | ---: |
| tick | 1000 |
| n_alive | 1355 |
| mass_total | 6303452.883460121 |
| mass_drift | -1.3854590491391718 |
| energy_total | 164560.68474167038 |
| energy_balance_err | -0.14345845032949 |
| n_compounds | 1023 |
| assembly_max | 10 |
| new_classes_window | 127 |
| gini_energy | 0.2706021541415875 |
| price_cv_cells | 0.36343419896829077 |
| deaths_violence_frac | 0.0 |
| deaths_total | 47 |
| births | 53 |
| pollution_index | 2.543812286241198 |
| belief_accuracy | 0.7848754887871116 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.0386398342234677 |
| most_traded_share | 0.9598427762714057 |
| mean_age | 371.31217712177124 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 1 |
| price_observed_pair_cells | 23 |
| energy_agent | 62196.72101151571 |
| energy_biomass | 48298.159481647665 |
| energy_inventory_waste | 54065.80424850701 |
| interned_compounds | 2763 |
| trade_volume_share | 0.0 |
| belief_error | 0.21512451121288845 |
| belief_accuracy_confidence | 0.8010775779112012 |
| belief_random_error | 0.3277993754391313 |
| belief_l2_accuracy | 0.773615002228516 |
| belief_kprop_accuracy | 0.9485632838626278 |
| belief_samples | 41430 |
| belief_kprop_samples | 5653 |
| marketable_good_cid | 3 |
| retraded_volume | 0.005485758110026678 |
| retraded_volume_cumulative | 0.0057182933559777535 |
| marketable_good_recent_cid | 3 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 1 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.020111092373499468 |
| repeat_seize_pairs | 119 |
| transfer_without_force | 8 |
| repeat_transfer_pairs | 3 |
| seizures | 1979 |
| successful_seizures | 952 |
| nonlethal_seizures | 1904 |
| most_traded_good | element cid=3 atoms=(3,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1897 |
| deaths_violence_cumulative_frac | 0.03953610964681075 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| soc_sex_ratio | 0.8767313019390581 |
| soc_mate_assortment | 0.9670963723957539 |
| soc_expression_divergence | 0.005260006990283728 |
| soc_deviator_share | 0.0007380073800738007 |
| soc_competence_mean | 0.4487946629524231 |
| info_success_rate | 0.2623019163335356 |
| info_energy_spent | 5181.144000001064 |
| info_assoc_agreement_within_cells | 0.5 |
| info_distinct_patterns_per_meaning | 0.94 |
| info_mutual_information_bits | 0.16469535221830017 |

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
  "ticks_per_second": 12.299065054715195,
  "elapsed_seconds": 81.30699330000061,
  "alive": 1355,
  "births": 2552,
  "deaths": 1897,
  "trades": 23,
  "conservation": {
    "mass_total": 6303452.883460121,
    "mass_initial": 4320334.7447859645,
    "mass_influx": 1983119.5241332059,
    "mass_drift": -2.197936226022736e-07,
    "mass_drift_absolute": -1.3854590486735106,
    "energy_in": 9216000.0,
    "energy_heat": 9179791.734581219,
    "energy_stored": 164560.68474167038,
    "energy_balance_err": -0.14345845032949
  },
  "violent_deaths": 75,
  "violent_deaths_share": 0.03953610964681075,
  "chemistry_plateau": false,
  "decisions_per_second": 95215.6269572054
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
