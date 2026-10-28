# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1925 |
| mass_total | 6743480.996645101 |
| mass_drift | -3.95414448203519 |
| energy_total | 170070.1317183589 |
| energy_balance_err | 0.033144828921649605 |
| n_compounds | 1322 |
| assembly_max | 10 |
| new_classes_window | 67 |
| gini_energy | 0.28672947459482967 |
| price_cv_cells | 0.3902843087253159 |
| deaths_violence_frac | 0.06521739130434782 |
| deaths_total | 46 |
| births | 42 |
| pollution_index | 0.5711343306371408 |
| belief_accuracy | 0.7507654713966154 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05560426431055325 |
| most_traded_share | 0.9922247686563397 |
| mean_age | 322.42545454545456 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 14 |
| price_observed_pair_cells | 78 |
| energy_agent | 86827.09630599618 |
| energy_biomass | 31831.279898076646 |
| energy_inventory_waste | 51411.75551428607 |
| interned_compounds | 3642 |
| trade_volume_share | 0.5275432937211376 |
| belief_error | 0.24923452860338458 |
| belief_accuracy_confidence | 0.7889562584334802 |
| belief_random_error | 0.3245207542095941 |
| belief_l2_accuracy | 0.7358998094861918 |
| belief_kprop_accuracy | 0.9465415637618189 |
| belief_samples | 54900 |
| belief_kprop_samples | 7840 |
| marketable_good_cid | 2 |
| retraded_volume | 5.845955911354395e-06 |
| retraded_volume_cumulative | 1.3867411912401777 |
| marketable_good_recent_cid | 19 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 4 |
| marketable_good_stability | 0.25 |
| marketable_good_retrade_rate | 0.08421209855361458 |
| repeat_seize_pairs | 403 |
| transfer_without_force | 8 |
| repeat_transfer_pairs | 3 |
| seizures | 7569 |
| successful_seizures | 3761 |
| nonlethal_seizures | 7281 |
| most_traded_good | element cid=2 atoms=(2,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 2.997747663364655 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 6908 |
| deaths_violence_cumulative_frac | 0.04198031268094962 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| mod_mean_wear | 268.9478454589844 |
| mod_mean_lifespan_mult | 0.875813364982605 |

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
  "ticks": 2000,
  "ticks_per_second": 12.577436533282155,
  "elapsed_seconds": 159.01491489999898,
  "alive": 1925,
  "births": 7833,
  "deaths": 6908,
  "trades": 79,
  "conservation": {
    "mass_total": 6743480.996645101,
    "mass_initial": 4423749.111889601,
    "mass_influx": 2319735.8388999826,
    "mass_drift": -5.863651378116988e-07,
    "mass_drift_absolute": -3.954144482500851,
    "energy_in": 18432000.0,
    "energy_heat": 18406912.435719598,
    "energy_stored": 170070.1317183589,
    "energy_balance_err": 0.033144828921649605
  },
  "violent_deaths": 290,
  "violent_deaths_share": 0.04198031268094962,
  "chemistry_plateau": false,
  "decisions_per_second": 31309.175992002587
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
