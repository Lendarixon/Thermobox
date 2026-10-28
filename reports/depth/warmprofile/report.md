# Thermobox metrics

Snapshots: 3

| Metric | Latest value |
| --- | ---: |
| tick | 32 |
| n_alive | 19925 |
| mass_total | 7284455.499067612 |
| mass_drift | -0.05060123396106064 |
| energy_total | 760985.2218836725 |
| energy_balance_err | 0.0004818844608962536 |
| n_compounds | 194 |
| assembly_max | 5 |
| new_classes_window | 194 |
| gini_energy | 0.14384366180953245 |
| price_cv_cells | 0.28570860468074705 |
| deaths_violence_frac | 1.0 |
| deaths_total | 31 |
| births | 0 |
| pollution_index | 0.40420816343315724 |
| belief_accuracy | 0.5783932958202865 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03215215751965718 |
| most_traded_share | 0.12310962190013655 |
| mean_age | 32.0 |
| price_cv_cells_recent | 0.2899035230046909 |
| price_cv_pairs | 160 |
| price_observed_pair_cells | 1243 |
| energy_agent | 746936.5539731979 |
| energy_biomass | 2727.6556115831045 |
| energy_inventory_waste | 11321.01229889148 |
| interned_compounds | 518 |
| trade_volume_share | 0.10727112156186179 |
| belief_error | 0.42160670417971347 |
| belief_accuracy_confidence | 0.6963128415743964 |
| belief_random_error | 0.3021613234183018 |
| belief_l2_accuracy | 0.5208545135283189 |
| belief_kprop_accuracy | 0.9254001549190333 |
| belief_samples | 216440 |
| belief_kprop_samples | 43189 |
| marketable_good_cid | 5 |
| retraded_volume | 359.15824107125326 |
| retraded_volume_cumulative | 359.1582410712534 |
| marketable_good_recent_cid | 5 |
| most_traded_recent_share | 0.1231096219001366 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.16345460888967062 |
| repeat_seize_pairs | 30 |
| transfer_without_force | 24 |
| repeat_transfer_pairs | 3 |
| seizures | 2472 |
| successful_seizures | 1178 |
| nonlethal_seizures | 2397 |
| most_traded_good | element cid=5 atoms=(5,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 18.02167414174385 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 75 |
| deaths_violence_cumulative_frac | 1.0 |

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
  "ticks": 32,
  "ticks_per_second": 2.9331857769786653,
  "elapsed_seconds": 10.909639699999389,
  "alive": 19925,
  "births": 0,
  "deaths": 75,
  "trades": 1356,
  "conservation": {
    "mass_total": 7284455.499067612,
    "mass_initial": 6335892.38295579,
    "mass_influx": 948563.1667130564,
    "mass_drift": -6.946467499623956e-09,
    "mass_drift_absolute": -0.05060123372823,
    "energy_in": 294912.0,
    "energy_heat": 995672.2146184321,
    "energy_stored": 760985.2218836725,
    "energy_balance_err": 0.0004818844608962536
  },
  "violent_deaths": 75,
  "violent_deaths_share": 1.0,
  "chemistry_plateau": false,
  "decisions_per_second": 124952.52614203206
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
