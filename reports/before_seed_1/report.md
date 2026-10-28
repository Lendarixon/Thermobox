# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 81 |
| mass_total | 9507769.275715066 |
| mass_drift | -1.5785794826224446 |
| energy_total | 80788.59090739032 |
| energy_balance_err | 0.001951687881955877 |
| n_compounds | 1365 |
| assembly_max | 9 |
| new_classes_window | 27 |
| gini_energy | 0.22939780271633392 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.6357917186149001 |
| belief_accuracy | 0.7258231806883922 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.02312763530329424 |
| most_traded_share | 0.0 |
| mean_age | 273.2098765432099 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 1 |
| energy_agent | 3546.4230461120605 |
| energy_biomass | 74202.69206932046 |
| energy_inventory_waste | 3039.475791957797 |
| interned_compounds | 2052 |
| trade_volume_share | 0.0 |
| belief_error | 0.27417681931160776 |
| belief_accuracy_confidence | 0.773943944027522 |
| belief_random_error | 0.3047650390655437 |
| belief_l2_accuracy | 0.7046003415860599 |
| belief_kprop_accuracy | 0.9376200232341183 |
| belief_samples | 2230 |
| belief_kprop_samples | 345 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 3 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 72 |
| successful_seizures | 38 |
| nonlethal_seizures | 68 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1094 |
| deaths_violence_cumulative_frac | 0.003656307129798903 |
| mod_mean_wear | 331.4442138671875 |
| mod_mean_lifespan_mult | 0.40000006556510925 |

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
  "ticks_per_second": 26.713496030714545,
  "elapsed_seconds": 74.86852329999965,
  "alive": 81,
  "births": 175,
  "deaths": 1094,
  "trades": 1,
  "conservation": {
    "mass_total": 9507769.275715066,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3171878.471338759,
    "mass_drift": -1.6603045106421987e-07,
    "mass_drift_absolute": -1.5785794835537672,
    "energy_in": 18432000.0,
    "energy_heat": 18482617.676518556,
    "energy_stored": 80788.59090739032,
    "energy_balance_err": 0.001951687881955877
  },
  "violent_deaths": 4,
  "violent_deaths_share": 0.003656307129798903,
  "chemistry_plateau": false,
  "decisions_per_second": 17451.77590378009
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
