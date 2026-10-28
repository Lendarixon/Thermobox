# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 2000 |
| mass_total | 9932618.087731712 |
| mass_drift | -8.909515378531069 |
| energy_total | 273202.67912784405 |
| energy_balance_err | 0.03779943473637104 |
| n_compounds | 1627 |
| assembly_max | 9 |
| new_classes_window | 295 |
| gini_energy | 0.14947590520061005 |
| price_cv_cells | 0.5121962029814956 |
| deaths_violence_frac | 0.07792207792207792 |
| deaths_total | 77 |
| births | 77 |
| pollution_index | 5.727103055350212 |
| belief_accuracy | 0.7514615761572001 |
| novelty_spread_ticks | 2537.3333333333335 |
| gene_diversity | 0.05872591238177621 |
| most_traded_share | 0.15067213170264512 |
| mean_age | 515.7495 |
| price_cv_cells_recent | 0.3732608172631136 |
| price_cv_pairs | 90 |
| price_observed_pair_cells | 1043 |
| energy_agent | 136353.22646448016 |
| energy_biomass | 63567.69142721942 |
| energy_inventory_waste | 73281.76123614446 |
| interned_compounds | 6987 |
| trade_volume_share | 0.18359122188546553 |
| belief_error | 0.2485384238427999 |
| belief_accuracy_confidence | 0.7804898126067322 |
| belief_random_error | 0.30443550819330684 |
| belief_l2_accuracy | 0.7337744475625184 |
| belief_kprop_accuracy | 0.940418244102805 |
| belief_samples | 143440 |
| belief_kprop_samples | 14212 |
| marketable_good_cid | 6 |
| retraded_volume | 16.255763006753465 |
| retraded_volume_cumulative | 45.679690208389246 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.2095580363964713 |
| marketable_good_windows | 7 |
| marketable_good_stability | 0.2857142857142857 |
| marketable_good_retrade_rate | 0.09691529679130464 |
| repeat_seize_pairs | 500 |
| transfer_without_force | 63 |
| repeat_transfer_pairs | 18 |
| seizures | 9411 |
| successful_seizures | 4881 |
| nonlethal_seizures | 9044 |
| most_traded_good | element cid=6 atoms=(6,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 8849 |
| deaths_violence_cumulative_frac | 0.04158661995705729 |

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
  "ticks": 3000,
  "ticks_per_second": 17.23867393824508,
  "elapsed_seconds": 174.02730689999953,
  "alive": 2000,
  "births": 9849,
  "deaths": 8849,
  "trades": 1063,
  "conservation": {
    "mass_total": 9932618.087731712,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3596734.6142913005,
    "mass_drift": -8.969948616278528e-07,
    "mass_drift_absolute": -8.90951537899673,
    "energy_in": 27648000.0,
    "energy_heat": 27506203.552450355,
    "energy_stored": 273202.67912784405,
    "energy_balance_err": 0.03779943473637104
  },
  "violent_deaths": 368,
  "violent_deaths_share": 0.04158661995705729,
  "chemistry_plateau": false,
  "decisions_per_second": 93700.15485680429
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
