# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11753 |
| mass_total | 8028974.9561621575 |
| mass_drift | -0.08053143625147641 |
| energy_total | 131985.27421318088 |
| energy_balance_err | 0.0006542052142322063 |
| n_compounds | 253 |
| assembly_max | 7 |
| new_classes_window | 253 |
| gini_energy | 0.39029912362249775 |
| price_cv_cells | 0.31083049872984386 |
| deaths_violence_frac | 0.016875981161695447 |
| deaths_total | 7644 |
| births | 0 |
| pollution_index | 0.7027071861736429 |
| belief_accuracy | 0.5672492772239052 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.031584988824109206 |
| most_traded_share | 0.11376477601767784 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.318032572554764 |
| price_cv_pairs | 201 |
| price_observed_pair_cells | 2204 |
| energy_agent | 119001.72830281185 |
| energy_biomass | 2169.744933499511 |
| energy_inventory_waste | 10813.800976869512 |
| interned_compounds | 602 |
| trade_volume_share | 0.1484452739150895 |
| belief_error | 0.43275072277609483 |
| belief_accuracy_confidence | 0.671989486552096 |
| belief_random_error | 0.30307700147454714 |
| belief_l2_accuracy | 0.5294799714413168 |
| belief_kprop_accuracy | 0.925838463232193 |
| belief_samples | 177860 |
| belief_kprop_samples | 24808 |
| marketable_good_cid | 4 |
| retraded_volume | 550.5546777186764 |
| retraded_volume_cumulative | 550.5546777186765 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.11376477601767787 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.145548115514545 |
| repeat_seize_pairs | 265 |
| transfer_without_force | 56 |
| repeat_transfer_pairs | 8 |
| seizures | 10853 |
| successful_seizures | 5065 |
| nonlethal_seizures | 10540 |
| most_traded_good | element cid=4 atoms=(4,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 20.090017926975065 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8247 |
| deaths_violence_cumulative_frac | 0.03807445131562993 |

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
  "ticks_per_second": 4.723469427263345,
  "elapsed_seconds": 13.549362599998858,
  "alive": 11753,
  "births": 0,
  "deaths": 8247,
  "trades": 2372,
  "conservation": {
    "mass_total": 8028974.9561621575,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1693082.6537378042,
    "mass_drift": -1.0030101681796903e-08,
    "mass_drift_absolute": -0.08053143601864576,
    "energy_in": 589824.0,
    "energy_heat": 1919584.162116603,
    "energy_stored": 131985.27421318088,
    "energy_balance_err": 0.0006542052142322063
  },
  "violent_deaths": 314,
  "violent_deaths_share": 0.03807445131562993,
  "chemistry_plateau": false,
  "decisions_per_second": 137568.30072550016
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
