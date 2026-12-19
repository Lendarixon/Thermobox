# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 50 |
| n_alive | 82 |
| mass_total | 1364185.6164930617 |
| mass_drift | -0.04139030259102583 |
| energy_total | 366707.44249555597 |
| energy_balance_err | -5.789205897599459e-05 |
| n_compounds | 16 |
| assembly_max | 1 |
| new_classes_window | 16 |
| gini_energy | 0.23593955964716695 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 0 |
| births | 0 |
| pollution_index | 0.030928393088597468 |
| belief_accuracy | 0.6962371967648014 |
| novelty_spread_ticks | 3.0 |
| gene_diversity | 0.03106960946128577 |
| most_traded_share | 0.0 |
| mean_age | 50.0 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 0 |
| energy_agent | 132619.3785829544 |
| energy_biomass | 208548.14978033619 |
| energy_inventory_waste | 25539.914132265374 |
| interned_compounds | 31 |
| trade_volume_share | 0.0 |
| belief_error | 0.30376280323519855 |
| belief_accuracy_confidence | 0.8122377974233939 |
| belief_random_error | 0.2999892651103437 |
| belief_l2_accuracy | 0.6095596594722061 |
| belief_kprop_accuracy | 0.9303253191089729 |
| belief_samples | 810 |
| belief_kprop_samples | 262 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 14 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 51 |
| successful_seizures | 21 |
| nonlethal_seizures | 51 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 0 |
| deaths_violence_cumulative_frac | 0.0 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| geo_land_fraction | 0.4560546875 |
| geo_mean_roughness | 3.347588539123535 |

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
  "ticks": 50,
  "ticks_per_second": 116.57503480437568,
  "elapsed_seconds": 0.4289082999966922,
  "alive": 82,
  "births": 0,
  "deaths": 0,
  "trades": 0,
  "conservation": {
    "mass_total": 1364185.6164930617,
    "mass_initial": 3140292.2018375187,
    "mass_influx": -1776106.5439541542,
    "mass_drift": -3.0340667038001706e-08,
    "mass_drift_absolute": -0.04139030282385647,
    "energy_in": 204800.0,
    "energy_heat": 1350640.1144365463,
    "energy_stored": 366707.44249555597,
    "energy_balance_err": -5.789205897599459e-05
  },
  "violent_deaths": 0,
  "violent_deaths_share": 0.0,
  "chemistry_plateau": true,
  "decisions_per_second": 23541.73316695295
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
