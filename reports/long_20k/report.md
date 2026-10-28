# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1649 |
| mass_total | 9405317.666915141 |
| mass_drift | -2.378838174510747 |
| energy_total | 206353.34993281675 |
| energy_balance_err | 0.002060256025288254 |
| n_compounds | 418 |
| assembly_max | 5 |
| new_classes_window | 13 |
| gini_energy | 0.2681810711007362 |
| price_cv_cells | 0.3395667133902918 |
| deaths_violence_frac | 0.0 |
| deaths_total | 33 |
| births | 32 |
| pollution_index | 9.81408632199116 |
| belief_accuracy | 0.7229740190677406 |
| novelty_spread_ticks | 239.5 |
| gene_diversity | 0.044904028638223334 |
| most_traded_share | 0.12521088642087672 |
| mean_age | 420.8920557913887 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 198 |
| price_observed_pair_cells | 2740 |
| energy_agent | 68915.71502170712 |
| energy_biomass | 33459.04035759394 |
| energy_inventory_waste | 103978.5945535157 |
| interned_compounds | 1939 |
| trade_volume_share | 0.0 |
| belief_error | 0.2770259809322594 |
| belief_accuracy_confidence | 0.7699927144221542 |
| belief_random_error | 0.3051693491076025 |
| belief_l2_accuracy | 0.7074542551072797 |
| belief_kprop_accuracy | 0.9268972134564658 |
| belief_samples | 45950 |
| belief_kprop_samples | 5082 |
| marketable_good_cid | 4 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 760.737622140503 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 3 |
| marketable_good_stability | 0.3333333333333333 |
| marketable_good_retrade_rate | 0.16056672772706 |
| repeat_seize_pairs | 352 |
| transfer_without_force | 45 |
| repeat_transfer_pairs | 4 |
| seizures | 12927 |
| successful_seizures | 5904 |
| nonlethal_seizures | 12512 |
| most_traded_good | element cid=4 atoms=(4,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 22581 |
| deaths_violence_cumulative_frac | 0.018643992737256986 |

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
  "ticks_per_second": 25.609771738260786,
  "elapsed_seconds": 78.09519039999941,
  "alive": 1649,
  "births": 4230,
  "deaths": 22581,
  "trades": 2964,
  "conservation": {
    "mass_total": 9405317.666915141,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3069427.662797526,
    "mass_drift": -2.5292474498187627e-07,
    "mass_drift_absolute": -2.378838174045086,
    "energy_in": 18432000.0,
    "energy_heat": 19687392.084990915,
    "energy_stored": 206353.34993281675,
    "energy_balance_err": 0.002060256025288254
  },
  "violent_deaths": 421,
  "violent_deaths_share": 0.018643992737256986,
  "chemistry_plateau": false,
  "decisions_per_second": 170552.3084726379
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
