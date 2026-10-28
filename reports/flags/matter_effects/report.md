# Thermobox metrics

Snapshots: 85

| Metric | Latest value |
| --- | ---: |
| tick | 2000 |
| n_alive | 1934 |
| mass_total | 9607815.03749416 |
| mass_drift | -4.961508419830352 |
| energy_total | 133308.38164878814 |
| energy_balance_err | 0.01781621025293134 |
| n_compounds | 2297 |
| assembly_max | 10 |
| new_classes_window | 183 |
| gini_energy | 0.2842621402523644 |
| price_cv_cells | 0.3184748104158045 |
| deaths_violence_frac | 0.022727272727272728 |
| deaths_total | 44 |
| births | 28 |
| pollution_index | 0.9542589749328942 |
| belief_accuracy | 0.7320899506632264 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05511223556600034 |
| most_traded_share | 0.4911692181642266 |
| mean_age | 395.89038262668043 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 12 |
| price_observed_pair_cells | 68 |
| energy_agent | 82390.39565524459 |
| energy_biomass | 29660.7087406202 |
| energy_inventory_waste | 21257.27725292335 |
| interned_compounds | 5241 |
| trade_volume_share | 0.0 |
| belief_error | 0.26791004933677365 |
| belief_accuracy_confidence | 0.7832974281461074 |
| belief_random_error | 0.304320678029791 |
| belief_l2_accuracy | 0.7136855099290015 |
| belief_kprop_accuracy | 0.938322388421838 |
| belief_samples | 64670 |
| belief_kprop_samples | 8077 |
| marketable_good_cid | 21 |
| retraded_volume | 0.5723200995937359 |
| retraded_volume_cumulative | 1.2938542084313873 |
| marketable_good_recent_cid | 21 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 4 |
| marketable_good_stability | 0.5 |
| marketable_good_retrade_rate | 0.07615191561388117 |
| repeat_seize_pairs | 340 |
| transfer_without_force | 13 |
| repeat_transfer_pairs | 4 |
| seizures | 5392 |
| successful_seizures | 2652 |
| nonlethal_seizures | 5206 |
| most_traded_good | staple food cid=21 atoms=(4, 4) bonds=((0, 1, 2),) |
| most_traded_good_role | staple food |
| most_traded_good_exergy | 3.1295329850015805 |
| most_traded_good_consumed_units | 1075801.6093321755 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 6002 |
| deaths_violence_cumulative_frac | 0.031322892369210265 |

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
  "ticks_per_second": 9.543398571842102,
  "elapsed_seconds": 209.56894810000085,
  "alive": 1934,
  "births": 6936,
  "deaths": 6002,
  "trades": 69,
  "conservation": {
    "mass_total": 9607815.03749416,
    "mass_initial": 6335892.38295579,
    "mass_influx": 3271927.6160467905,
    "mass_drift": -5.164031403460683e-07,
    "mass_drift_absolute": -4.961508419364691,
    "energy_in": 18432000.0,
    "energy_heat": 18430097.869912636,
    "energy_stored": 133308.38164878814,
    "energy_balance_err": 0.01781621025293134
  },
  "violent_deaths": 188,
  "violent_deaths_share": 0.031322892369210265,
  "chemistry_plateau": false,
  "decisions_per_second": 117505.9265106011
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
