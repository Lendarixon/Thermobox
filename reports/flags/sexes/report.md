# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1923 |
| mass_total | 9609762.512019707 |
| mass_drift | -5.371043628547341 |
| energy_total | 136967.41375144667 |
| energy_balance_err | 0.019067524903221056 |
| n_compounds | 2375 |
| assembly_max | 11 |
| new_classes_window | 215 |
| gini_energy | 0.27260094486779507 |
| price_cv_cells | 0.40829617365012133 |
| deaths_violence_frac | 0.02564102564102564 |
| deaths_total | 39 |
| births | 34 |
| pollution_index | 1.0285422533378954 |
| belief_accuracy | 0.7351424807316468 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.055041198516459756 |
| most_traded_share | 0.7067026808492609 |
| mean_age | 393.2615704628185 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 14 |
| price_observed_pair_cells | 84 |
| energy_agent | 84177.94765840471 |
| energy_biomass | 30044.107900046605 |
| energy_inventory_waste | 22745.358192995358 |
| interned_compounds | 5546 |
| trade_volume_share | 0.5374861307795926 |
| belief_error | 0.2648575192683532 |
| belief_accuracy_confidence | 0.7869886674315207 |
| belief_random_error | 0.3042336884798656 |
| belief_l2_accuracy | 0.7164427602824189 |
| belief_kprop_accuracy | 0.9383919941910505 |
| belief_samples | 63930 |
| belief_kprop_samples | 8158 |
| marketable_good_cid | 14 |
| retraded_volume | 0.2983757187953391 |
| retraded_volume_cumulative | 0.37405486332636184 |
| marketable_good_recent_cid | 14 |
| most_traded_recent_share | 0.8859486816310373 |
| marketable_good_windows | 3 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.272592827304623 |
| repeat_seize_pairs | 297 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 5156 |
| successful_seizures | 2587 |
| nonlethal_seizures | 4963 |
| most_traded_good | compound cid=14 atoms=(1, 1) bonds=((0, 1, 1),) |
| most_traded_good_role | compound |
| most_traded_good_exergy | 0.5695329850015803 |
| most_traded_good_consumed_units | 1.6654995213626016 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 6054 |
| deaths_violence_cumulative_frac | 0.032044928972580114 |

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
  "ticks_per_second": 15.029072771901877,
  "elapsed_seconds": 133.07540860000154,
  "alive": 1923,
  "births": 6977,
  "deaths": 6054,
  "trades": 84,
  "conservation": {
    "mass_total": 9609762.512019707,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3273875.500107546,
    "mass_drift": -5.589150220316804e-07,
    "mass_drift_absolute": -5.371043628081679,
    "energy_in": 18432000.0,
    "energy_heat": 18426438.836558662,
    "energy_stored": 136967.41375144667,
    "energy_balance_err": 0.019067524903221056
  },
  "violent_deaths": 194,
  "violent_deaths_share": 0.032044928972580114,
  "chemistry_plateau": false,
  "decisions_per_second": 116116.05076492712
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
