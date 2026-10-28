# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 30 |
| n_alive | 60 |
| mass_total | 4505196.383075238 |
| mass_drift | -0.03189306647982448 |
| energy_total | 88189.63164575113 |
| energy_balance_err | -4.8603396862745285e-08 |
| n_compounds | 96 |
| assembly_max | 5 |
| new_classes_window | 96 |
| gini_energy | 0.08333745902749556 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.17411172430127397 |
| belief_accuracy | 0.625818629002698 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.03175047738049468 |
| most_traded_share | 0.0 |
| mean_age | 30.0 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 0 |
| energy_agent | 4051.189510345459 |
| energy_biomass | 82991.55923753849 |
| energy_inventory_waste | 1146.8828978671809 |
| interned_compounds | 140 |
| trade_volume_share | 0.0 |
| belief_error | 0.374181370997302 |
| belief_accuracy_confidence | 0.7605861058136915 |
| belief_random_error | 0.33903080392964724 |
| belief_l2_accuracy | 0.5341344352879096 |
| belief_kprop_accuracy | 0.9374794668890852 |
| belief_samples | 1040 |
| belief_kprop_samples | 271 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 0 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 0 |
| successful_seizures | 0 |
| nonlethal_seizures | 0 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 0 |
| deaths_violence_cumulative_frac | 0.0 |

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
  "ticks": 30,
  "ticks_per_second": 44.203974821770984,
  "elapsed_seconds": 0.678671999994549,
  "alive": 60,
  "births": 0,
  "deaths": 0,
  "trades": 0,
  "conservation": {
    "mass_total": 4505196.383075238,
    "mass_initial": 3940967.4244598746,
    "mass_influx": 564228.99050843,
    "mass_drift": -7.079173290783793e-09,
    "mass_drift_absolute": -0.03189306613057852,
    "energy_in": 276480.0,
    "energy_heat": 251352.8668004722,
    "energy_stored": 88189.63164575113,
    "energy_balance_err": -4.8603396862745285e-08
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": false,
  "decisions_per_second": 19920.847860545153
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
