# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11742 |
| mass_total | 8027964.250308142 |
| mass_drift | -0.06828434416092932 |
| energy_total | 132385.66224946757 |
| energy_balance_err | 0.0006582071073353291 |
| n_compounds | 252 |
| assembly_max | 5 |
| new_classes_window | 252 |
| gini_energy | 0.38926832127539135 |
| price_cv_cells | 0.3251831149993075 |
| deaths_violence_frac | 0.015451093361267513 |
| deaths_total | 7637 |
| births | 0 |
| pollution_index | 0.6975384772583886 |
| belief_accuracy | 0.5690859595170308 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.031589375671374785 |
| most_traded_share | 0.10882124277313868 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.3373399924412475 |
| price_cv_pairs | 196 |
| price_observed_pair_cells | 1979 |
| energy_agent | 119415.88230159145 |
| energy_biomass | 2215.6859622948614 |
| energy_inventory_waste | 10754.093985581254 |
| interned_compounds | 666 |
| trade_volume_share | 0.10050468609506444 |
| belief_error | 0.4309140404829692 |
| belief_accuracy_confidence | 0.6747339706031739 |
| belief_random_error | 0.3027850710345841 |
| belief_l2_accuracy | 0.5299661425561036 |
| belief_kprop_accuracy | 0.9275313892526176 |
| belief_samples | 173040 |
| belief_kprop_samples | 25007 |
| marketable_good_cid | 5 |
| retraded_volume | 528.7424835933224 |
| retraded_volume_cumulative | 528.7424835933224 |
| marketable_good_recent_cid | 5 |
| most_traded_recent_share | 0.10882124277313868 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.17188688111137473 |
| repeat_seize_pairs | 240 |
| transfer_without_force | 56 |
| repeat_transfer_pairs | 10 |
| seizures | 10514 |
| successful_seizures | 4743 |
| nonlethal_seizures | 10208 |
| most_traded_good | element cid=5 atoms=(5,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 23.656531221793635 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8258 |
| deaths_violence_cumulative_frac | 0.037176071688060065 |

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
  "ticks_per_second": 4.762071788738219,
  "elapsed_seconds": 13.439528599999903,
  "alive": 11742,
  "births": 0,
  "deaths": 8258,
  "trades": 2144,
  "conservation": {
    "mass_total": 8027964.250308142,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1692071.9356366966,
    "mass_drift": -8.505810591354337e-09,
    "mass_drift_absolute": -0.06828434392809868,
    "energy_in": 589824.0,
    "energy_heat": 1919183.7740763144,
    "energy_stored": 132385.66224946757,
    "energy_balance_err": 0.0006582071073353291
  },
  "violent_deaths": 307,
  "violent_deaths_share": 0.037176071688060065,
  "chemistry_plateau": false,
  "decisions_per_second": 140620.10423063493
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
