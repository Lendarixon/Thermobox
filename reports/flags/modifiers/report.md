# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 293 |
| mass_total | 9540879.114228843 |
| mass_drift | -1.5374675025232136 |
| energy_total | 86710.49040415681 |
| energy_balance_err | 0.0037487728259293362 |
| n_compounds | 1485 |
| assembly_max | 9 |
| new_classes_window | 53 |
| gini_energy | 0.2511785631718755 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.0 |
| deaths_total | 1 |
| births | 7 |
| pollution_index | 0.5429452878715882 |
| belief_accuracy | 0.7804887949213407 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.028702549668216806 |
| most_traded_share | 0.0 |
| mean_age | 403.6689419795222 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 1 |
| energy_agent | 11740.067283630371 |
| energy_biomass | 69937.45973046099 |
| energy_inventory_waste | 5032.963390065444 |
| interned_compounds | 2269 |
| trade_volume_share | 0.0 |
| belief_error | 0.2195112050786593 |
| belief_accuracy_confidence | 0.8239308354181994 |
| belief_random_error | 0.3044128096774305 |
| belief_l2_accuracy | 0.763479992271463 |
| belief_kprop_accuracy | 0.9327612620694865 |
| belief_samples | 6620 |
| belief_kprop_samples | 1040 |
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
| seizures | 90 |
| successful_seizures | 48 |
| nonlethal_seizures | 87 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1209 |
| deaths_violence_cumulative_frac | 0.0024813895781637717 |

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
  "ticks_per_second": 22.575263932038638,
  "elapsed_seconds": 88.59254119999969,
  "alive": 293,
  "births": 502,
  "deaths": 1209,
  "trades": 1,
  "conservation": {
    "mass_total": 9540879.114228843,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3204988.2687405557,
    "mass_drift": -1.6114523996107156e-07,
    "mass_drift_absolute": -1.5374675020575523,
    "energy_in": 18432000.0,
    "energy_heat": 18476695.775224704,
    "energy_stored": 86710.49040415681,
    "energy_balance_err": 0.0037487728259293362
  },
  "violent_deaths": 3,
  "violent_deaths_share": 0.0024813895781637717,
  "chemistry_plateau": false,
  "decisions_per_second": 21356.648033717673
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
