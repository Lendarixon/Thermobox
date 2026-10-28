# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 2000 |
| mass_total | 7108802.790381287 |
| mass_drift | -8.540573296602815 |
| energy_total | 286940.89748251444 |
| energy_balance_err | 0.05815102899214253 |
| n_compounds | 1660 |
| assembly_max | 10 |
| new_classes_window | 87 |
| gini_energy | 0.18735057231679675 |
| price_cv_cells | 0.6093427959248128 |
| deaths_violence_frac | 0.18309859154929578 |
| deaths_total | 71 |
| births | 71 |
| pollution_index | 1.2745742686081782 |
| belief_accuracy | 0.755453163725849 |
| novelty_spread_ticks | 2475.3333333333335 |
| gene_diversity | 0.057108060387110735 |
| most_traded_share | 0.6057504735763899 |
| mean_age | 538.1935 |
| price_cv_cells_recent | 0.387526264752501 |
| price_cv_pairs | 71 |
| price_observed_pair_cells | 772 |
| energy_agent | 130047.0816181302 |
| energy_biomass | 48106.74235427497 |
| energy_inventory_waste | 108787.07351010927 |
| interned_compounds | 4955 |
| trade_volume_share | 0.2791508858784656 |
| belief_error | 0.24454683627415097 |
| belief_accuracy_confidence | 0.7686442229797951 |
| belief_random_error | 0.3277168532002692 |
| belief_l2_accuracy | 0.7425232798171718 |
| belief_kprop_accuracy | 0.9482287285056985 |
| belief_samples | 129500 |
| belief_kprop_samples | 12466 |
| marketable_good_cid | 2 |
| retraded_volume | 7.313161429577068 |
| retraded_volume_cumulative | 11.44623120728592 |
| marketable_good_recent_cid | 2 |
| most_traded_recent_share | 0.6061880259855363 |
| marketable_good_windows | 5 |
| marketable_good_stability | 0.2 |
| marketable_good_retrade_rate | 0.05767280176136078 |
| repeat_seize_pairs | 1490 |
| transfer_without_force | 54 |
| repeat_transfer_pairs | 17 |
| seizures | 18950 |
| successful_seizures | 9540 |
| nonlethal_seizures | 18014 |
| most_traded_good | element cid=2 atoms=(2,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 24.110793223035998 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 10317 |
| deaths_violence_cumulative_frac | 0.09140253949791606 |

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
  "ticks": 3000,
  "ticks_per_second": 15.394839579161916,
  "elapsed_seconds": 194.87049440000192,
  "alive": 2000,
  "births": 11317,
  "deaths": 10317,
  "trades": 782,
  "conservation": {
    "mass_total": 7108802.790381287,
    "mass_initial": 4423749.111889601,
    "mass_influx": 2685062.219064983,
    "mass_drift": -1.2014066625946466e-06,
    "mass_drift_absolute": -8.540573296137154,
    "energy_in": 27648000.0,
    "energy_heat": 27506041.644949242,
    "energy_stored": 286940.89748251444,
    "energy_balance_err": 0.05815102899214253
  },
  "violent_deaths": 943,
  "violent_deaths_share": 0.09140253949791606,
  "chemistry_plateau": false,
  "decisions_per_second": 102578.881555557
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
