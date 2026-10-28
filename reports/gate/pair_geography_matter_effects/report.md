# Thermobox metrics

Snapshots: 43

| Metric | Latest value |
| --- | ---: |
| tick | 1000 |
| n_alive | 121 |
| mass_total | 2359115.6897143153 |
| mass_drift | -0.4101235931739211 |
| energy_total | 84040.05051501581 |
| energy_balance_err | 67.88907522222144 |
| n_compounds | 848 |
| assembly_max | 8 |
| new_classes_window | 127 |
| gini_energy | 0.2373374395954888 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 1 |
| births | 4 |
| pollution_index | 1.7097503009886388 |
| belief_accuracy | 0.807873270813696 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.027164488546998773 |
| most_traded_share | 0.0 |
| mean_age | 477.0 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 0 |
| energy_agent | 5407.98609495163 |
| energy_biomass | 47170.40235953832 |
| energy_inventory_waste | 31461.662060525865 |
| interned_compounds | 2079 |
| trade_volume_share | 0.0 |
| belief_error | 0.19212672918630402 |
| belief_accuracy_confidence | 0.8214055316315774 |
| belief_random_error | 0.32546439803647614 |
| belief_l2_accuracy | 0.7992611993305676 |
| belief_kprop_accuracy | 0.9418523190876357 |
| belief_samples | 2380 |
| belief_kprop_samples | 407 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 18 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 261 |
| successful_seizures | 131 |
| nonlethal_seizures | 252 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 703 |
| deaths_violence_cumulative_frac | 0.012802275960170697 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| geo_land_fraction | 0.5034722222222222 |
| geo_mean_roughness | 2.8056981563568115 |
| matter_cells_with_deposit | 35 |
| matter_deposited_mass | 0.036677253015702904 |
| matter_mean_move_multiplier_on_deposits | 0.9999550226477611 |
| matter_traffic_mass_corr | 0.01814716659257291 |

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
  "ticks": 1000,
  "ticks_per_second": 17.57681920711545,
  "elapsed_seconds": 56.893115200000466,
  "alive": 121,
  "births": 124,
  "deaths": 703,
  "trades": 0,
  "conservation": {
    "mass_total": 2359115.7263915683,
    "mass_initial": 4320334.7447859645,
    "mass_influx": -1961218.644948056,
    "mass_drift": -1.5829926311497322e-07,
    "mass_drift_absolute": -0.3734463402070105,
    "energy_in": 9216000.0,
    "energy_heat": 9260244.336274201,
    "energy_stored": 84040.05051501581,
    "energy_balance_err": 67.88907522222144
  },
  "violent_deaths": 9,
  "violent_deaths_share": 0.012802275960170697,
  "chemistry_plateau": false,
  "decisions_per_second": 45080.70693841504
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
