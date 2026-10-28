# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1636 |
| mass_total | 6791534.073944589 |
| mass_drift | -2.797802858520299 |
| energy_total | 171780.44678845606 |
| energy_balance_err | 0.029641162836924195 |
| n_compounds | 1339 |
| assembly_max | 10 |
| new_classes_window | 82 |
| gini_energy | 0.277813108139801 |
| price_cv_cells | 0.419906121231642 |
| deaths_violence_frac | 0.0 |
| deaths_total | 44 |
| births | 39 |
| pollution_index | 0.5901574179871053 |
| belief_accuracy | 0.7321264889521814 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05595161669782994 |
| most_traded_share | 1.0 |
| mean_age | 243.44865525672373 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 14 |
| price_observed_pair_cells | 69 |
| energy_agent | 77074.52848336473 |
| energy_biomass | 41634.06835616457 |
| energy_inventory_waste | 53071.849948926756 |
| interned_compounds | 3550 |
| trade_volume_share | 0.0 |
| belief_error | 0.26787351104781865 |
| belief_accuracy_confidence | 0.771325574793725 |
| belief_random_error | 0.3254468242229473 |
| belief_l2_accuracy | 0.7139562525345728 |
| belief_kprop_accuracy | 0.9489608618244755 |
| belief_samples | 47280 |
| belief_kprop_samples | 7046 |
| marketable_good_cid | 8 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 3.2124641359003797e-07 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 1 |
| marketable_good_stability | 1.0 |
| marketable_good_retrade_rate | 2.1316249373300995e-07 |
| repeat_seize_pairs | 229 |
| transfer_without_force | 9 |
| repeat_transfer_pairs | 2 |
| seizures | 4330 |
| successful_seizures | 2230 |
| nonlethal_seizures | 4178 |
| most_traded_good | element cid=8 atoms=(8,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 6195 |
| deaths_violence_cumulative_frac | 0.024697336561743343 |
| mod_mean_wear | 184.14031982421875 |
| mod_mean_lifespan_mult | 0.40027615427970886 |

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
  "ticks_per_second": 13.93454948516738,
  "elapsed_seconds": 143.5281421999971,
  "alive": 1636,
  "births": 6831,
  "deaths": 6195,
  "trades": 69,
  "conservation": {
    "mass_total": 6791534.073944589,
    "mass_initial": 4423749.111889601,
    "mass_influx": 2367787.759857847,
    "mass_drift": -4.119543059087846e-07,
    "mass_drift_absolute": -2.797802858054638,
    "energy_in": 18432000.0,
    "energy_heat": 18405202.124153167,
    "energy_stored": 171780.44678845606,
    "energy_balance_err": 0.029641162836924195
  },
  "violent_deaths": 153,
  "violent_deaths_share": 0.024697336561743343,
  "chemistry_plateau": false,
  "decisions_per_second": 30566.703322866004
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
