# Thermobox metrics

Snapshots: 4

| Metric | Latest value |
| --- | ---: |
| tick | 64 |
| n_alive | 11729 |
| mass_total | 8028400.478019607 |
| mass_drift | -0.06889264984056354 |
| energy_total | 130695.0860068841 |
| energy_balance_err | 0.0006651881994912401 |
| n_compounds | 327 |
| assembly_max | 8 |
| new_classes_window | 327 |
| gini_energy | 0.38705978367157123 |
| price_cv_cells | 0.300505791865367 |
| deaths_violence_frac | 0.018803865238965788 |
| deaths_total | 7658 |
| births | 0 |
| pollution_index | 0.5314177560926898 |
| belief_accuracy | 0.5683751979049557 |
| novelty_spread_ticks | 24.0 |
| gene_diversity | 0.03161078577797343 |
| most_traded_share | 0.10817608017394999 |
| mean_age | 64.0 |
| price_cv_cells_recent | 0.32947820088223234 |
| price_cv_pairs | 206 |
| price_observed_pair_cells | 2055 |
| energy_agent | 119309.56315115513 |
| energy_biomass | 2184.3229846517647 |
| energy_inventory_waste | 9201.199871077202 |
| interned_compounds | 902 |
| trade_volume_share | 0.12208352651059014 |
| belief_error | 0.4316248020950443 |
| belief_accuracy_confidence | 0.6743186487559373 |
| belief_random_error | 0.30273874897795167 |
| belief_l2_accuracy | 0.5300115640584465 |
| belief_kprop_accuracy | 0.9268002394455725 |
| belief_samples | 176390 |
| belief_kprop_samples | 25162 |
| marketable_good_cid | 2 |
| retraded_volume | 470.0014628765131 |
| retraded_volume_cumulative | 470.001462876513 |
| marketable_good_recent_cid | 2 |
| most_traded_recent_share | 0.10817608017394997 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.15418521230742147 |
| repeat_seize_pairs | 213 |
| transfer_without_force | 42 |
| repeat_transfer_pairs | 5 |
| seizures | 10726 |
| successful_seizures | 4883 |
| nonlethal_seizures | 10399 |
| most_traded_good | element cid=2 atoms=(2,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 30.880330950708167 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 8271 |
| deaths_violence_cumulative_frac | 0.03977753596904848 |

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
  "ticks_per_second": 3.6576773587602207,
  "elapsed_seconds": 17.497442700001557,
  "alive": 11729,
  "births": 0,
  "deaths": 8271,
  "trades": 2196,
  "conservation": {
    "mass_total": 8028400.478019607,
    "mass_initial": 6335892.38295579,
    "mass_influx": 1692508.1639564675,
    "mass_drift": -8.581117617680217e-09,
    "mass_drift_absolute": -0.06889264937490225,
    "energy_in": 589824.0,
    "energy_heat": 1920874.3503119168,
    "energy_stored": 130695.0860068841,
    "energy_balance_err": 0.0006651881994912401
  },
  "violent_deaths": 329,
  "violent_deaths_share": 0.03977753596904848,
  "chemistry_plateau": false,
  "decisions_per_second": 118704.15217463771
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
