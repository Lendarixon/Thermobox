# Thermobox metrics

Snapshots: 22

| Metric | Latest value |
| --- | ---: |
| tick | 500 |
| n_alive | 78 |
| mass_total | 9162396.303180471 |
| mass_drift | -0.5309504214674234 |
| energy_total | 77478.19634956648 |
| energy_balance_err | 0.0012879542482551187 |
| n_compounds | 995 |
| assembly_max | 9 |
| new_classes_window | 351 |
| gini_energy | 0.26290180877503255 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 3 |
| births | 3 |
| pollution_index | 0.181645171066768 |
| belief_accuracy | 0.7435719200328513 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.02780944484508942 |
| most_traded_share | 0.0 |
| mean_age | 368.14102564102564 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 1 |
| energy_agent | 3003.224956512451 |
| energy_biomass | 73063.48271088864 |
| energy_inventory_waste | 1411.4886821653927 |
| interned_compounds | 1696 |
| trade_volume_share | 0.0 |
| belief_error | 0.25642807996714867 |
| belief_accuracy_confidence | 0.8039009870443253 |
| belief_random_error | 0.30378762076654264 |
| belief_l2_accuracy | 0.7264369600476269 |
| belief_kprop_accuracy | 0.9339747681379597 |
| belief_samples | 1640 |
| belief_kprop_samples | 290 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 2 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 60 |
| successful_seizures | 33 |
| nonlethal_seizures | 57 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 963 |
| deaths_violence_cumulative_frac | 0.003115264797507788 |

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
  "ticks": 500,
  "ticks_per_second": 18.627340892808718,
  "elapsed_seconds": 26.842263899998215,
  "alive": 78,
  "births": 41,
  "deaths": 963,
  "trades": 1,
  "conservation": {
    "mass_total": 9162396.303180471,
    "mass_initial": 6335892.38295579,
    "mass_influx": 2826504.451175103,
    "mass_drift": -5.7948856732506634e-08,
    "mass_drift_absolute": -0.5309504214674234,
    "energy_in": 4608000.0,
    "energy_heat": 4661928.071740115,
    "energy_stored": 77478.19634956648,
    "energy_balance_err": 0.0012879542482551187
  },
  "violent_deaths": 3,
  "violent_deaths_share": 0.003115264797507788,
  "chemistry_plateau": false,
  "decisions_per_second": 26556.93922393519
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
