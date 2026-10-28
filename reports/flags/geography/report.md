# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 801 |
| mass_total | 3665125.6073881537 |
| mass_drift | -2.006851663812995 |
| energy_total | 58250.308733563514 |
| energy_balance_err | 0.007766124217596371 |
| n_compounds | 1587 |
| assembly_max | 9 |
| new_classes_window | 133 |
| gini_energy | 0.28247380532230326 |
| price_cv_cells | 0.23914939333787072 |
| deaths_violence_frac | 0.06666666666666667 |
| deaths_total | 15 |
| births | 16 |
| pollution_index | 0.42002030270564145 |
| belief_accuracy | 0.7332929367629764 |
| novelty_spread_ticks | 6.0 |
| gene_diversity | 0.05109162267443256 |
| most_traded_share | 0.5374462937698882 |
| mean_age | 380.3083645443196 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 2 |
| price_observed_pair_cells | 39 |
| energy_agent | 34178.83699083328 |
| energy_biomass | 14486.565101932605 |
| energy_inventory_waste | 9584.906640797626 |
| interned_compounds | 3555 |
| trade_volume_share | 0.0 |
| belief_error | 0.26670706323702364 |
| belief_accuracy_confidence | 0.787054272316027 |
| belief_random_error | 0.30390909605439337 |
| belief_l2_accuracy | 0.7131814075482744 |
| belief_kprop_accuracy | 0.9401914306308999 |
| belief_samples | 26560 |
| belief_kprop_samples | 3447 |
| marketable_good_cid | 31 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 1.605104542337358 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 1 |
| marketable_good_stability | 1.0 |
| marketable_good_retrade_rate | 0.47459756205314513 |
| repeat_seize_pairs | 179 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 2526 |
| successful_seizures | 1289 |
| nonlethal_seizures | 2448 |
| most_traded_good | compound cid=31 atoms=(9, 9) bonds=((0, 1, 1),) |
| most_traded_good_role | compound |
| most_traded_good_exergy | 1.0495329850015804 |
| most_traded_good_consumed_units | 7.9082314869369235 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 3094 |
| deaths_violence_cumulative_frac | 0.02553329023917259 |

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
  "ticks_per_second": 22.396011388622316,
  "elapsed_seconds": 89.30161560000124,
  "alive": 801,
  "births": 2895,
  "deaths": 3094,
  "trades": 40,
  "conservation": {
    "mass_total": 3665125.6073881537,
    "mass_initial": 6335892.38295579,
    "mass_influx": -2670764.768715972,
    "mass_drift": -5.475530118012644e-07,
    "mass_drift_absolute": -2.006851663812995,
    "energy_in": 18432000.0,
    "energy_heat": 18505155.952877946,
    "energy_stored": 58250.308733563514,
    "energy_balance_err": 0.007766124217596371
  },
  "violent_deaths": 79,
  "violent_deaths_share": 0.02553329023917259,
  "chemistry_plateau": false,
  "decisions_per_second": 90570.50494071729
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
