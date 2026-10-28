# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11760 |
| mass_total | 8029397.014994134 |
| mass_drift | -0.08528915466740727 |
| energy_total | 131235.18868299387 |
| energy_balance_err | 0.0006542815826833248 |
| n_compounds | 291 |
| assembly_max | 7 |
| new_classes_window | 291 |
| gini_energy | 0.3888236939014471 |
| price_cv_cells | 0.30277585845567295 |
| deaths_violence_frac | 0.0189498618239242 |
| deaths_total | 7599 |
| births | 0 |
| pollution_index | 0.5589427191732619 |
| belief_accuracy | 0.5669234517793992 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03161868351972218 |
| most_traded_share | 0.13137396490123 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.34073887108396633 |
| price_cv_pairs | 203 |
| price_observed_pair_cells | 2228 |
| energy_agent | 119545.97100995167 |
| energy_biomass | 2118.4605134473895 |
| energy_inventory_waste | 9570.757159594817 |
| interned_compounds | 662 |
| trade_volume_share | 0.1064136649826459 |
| belief_error | 0.4330765482206008 |
| belief_accuracy_confidence | 0.67233451084981 |
| belief_random_error | 0.3029735301658724 |
| belief_l2_accuracy | 0.529348841755801 |
| belief_kprop_accuracy | 0.9267429177390651 |
| belief_samples | 179040 |
| belief_kprop_samples | 25000 |
| marketable_good_cid | 5 |
| retraded_volume | 537.390905010202 |
| retraded_volume_cumulative | 537.390905010202 |
| marketable_good_recent_cid | 5 |
| most_traded_recent_share | 0.13137396490123 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.17950479654200627 |
| repeat_seize_pairs | 267 |
| transfer_without_force | 37 |
| repeat_transfer_pairs | 8 |
| seizures | 10676 |
| successful_seizures | 4872 |
| nonlethal_seizures | 10328 |
| most_traded_good | element cid=5 atoms=(5,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 32.421427056029636 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8240 |
| deaths_violence_cumulative_frac | 0.04247572815533981 |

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
  "ticks_per_second": 4.9896469114564175,
  "elapsed_seconds": 12.826558900000236,
  "alive": 11760,
  "births": 0,
  "deaths": 8240,
  "trades": 2374,
  "conservation": {
    "mass_total": 8029397.014994134,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1693504.7173274993,
    "mass_drift": -1.0622111980245618e-08,
    "mass_drift_absolute": -0.08528915513306856,
    "energy_in": 589824.0,
    "energy_heat": 1920334.2476467136,
    "energy_stored": 131235.18868299387,
    "energy_balance_err": 0.0006542815826833248
  },
  "violent_deaths": 350,
  "violent_deaths_share": 0.04247572815533981,
  "chemistry_plateau": false,
  "decisions_per_second": 141746.55546668882
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
