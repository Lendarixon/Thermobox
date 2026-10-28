# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11709 |
| mass_total | 8028171.9268911285 |
| mass_drift | -0.09044003882445395 |
| energy_total | 132175.9492623391 |
| energy_balance_err | 0.0006855794345028698 |
| n_compounds | 227 |
| assembly_max | 5 |
| new_classes_window | 227 |
| gini_energy | 0.3885343796133742 |
| price_cv_cells | 0.30194598489528907 |
| deaths_violence_frac | 0.018243419338024498 |
| deaths_total | 7674 |
| births | 0 |
| pollution_index | 0.7035983271783399 |
| belief_accuracy | 0.5686540242480541 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03156755263695027 |
| most_traded_share | 0.10713681754054796 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.3066629197432345 |
| price_cv_pairs | 195 |
| price_observed_pair_cells | 2035 |
| energy_agent | 119214.47596136748 |
| energy_biomass | 2172.1393279155945 |
| energy_inventory_waste | 10789.33397305602 |
| interned_compounds | 610 |
| trade_volume_share | 0.13195958135950872 |
| belief_error | 0.4313459757519459 |
| belief_accuracy_confidence | 0.6746848061056375 |
| belief_random_error | 0.30285523129189573 |
| belief_l2_accuracy | 0.529779454740646 |
| belief_kprop_accuracy | 0.9259759248188169 |
| belief_samples | 172530 |
| belief_kprop_samples | 24772 |
| marketable_good_cid | 1 |
| retraded_volume | 541.7496590443262 |
| retraded_volume_cumulative | 541.7496590443262 |
| marketable_good_recent_cid | 1 |
| most_traded_recent_share | 0.10713681754054796 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.16910236530996606 |
| repeat_seize_pairs | 248 |
| transfer_without_force | 49 |
| repeat_transfer_pairs | 7 |
| seizures | 10599 |
| successful_seizures | 4945 |
| nonlethal_seizures | 10266 |
| most_traded_good | element cid=1 atoms=(1,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 8.580312610205326 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8291 |
| deaths_violence_cumulative_frac | 0.04028464600168858 |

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
  "ticks": 64,
  "ticks_per_second": 4.6511922662765155,
  "elapsed_seconds": 13.759912800000166,
  "alive": 11709,
  "births": 0,
  "deaths": 8291,
  "trades": 2189,
  "conservation": {
    "mass_total": 8028171.9268911285,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1692279.6343753778,
    "mass_drift": -1.1265333926126884e-08,
    "mass_drift_absolute": -0.0904400385916233,
    "energy_in": 589824.0,
    "energy_heat": 1919393.4870360706,
    "energy_stored": 132175.9492623391,
    "energy_balance_err": 0.0006855794345028698
  },
  "violent_deaths": 334,
  "violent_deaths_share": 0.04028464600168858,
  "chemistry_plateau": false,
  "decisions_per_second": 133859.03044366546
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
