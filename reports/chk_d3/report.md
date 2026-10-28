# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 1927 |
| mass_total | 6159109.718605316 |
| mass_drift | -5.822971994522959 |
| energy_total | 151205.42026747263 |
| energy_balance_err | 0.030133110820315778 |
| n_compounds | 768 |
| assembly_max | 8 |
| new_classes_window | 26 |
| gini_energy | 0.2794139000219269 |
| price_cv_cells | 0.1334522890258127 |
| deaths_violence_frac | 0.11363636363636363 |
| deaths_total | 88 |
| births | 122 |
| pollution_index | 3.3385524380779876 |
| belief_accuracy | 0.7569700852354451 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05403056858433174 |
| most_traded_share | 0.5479447421749608 |
| mean_age | 429.05189413596264 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 5 |
| price_observed_pair_cells | 40 |
| energy_agent | 82247.22830877826 |
| energy_biomass | 28327.186551346847 |
| energy_inventory_waste | 40631.00540734752 |
| interned_compounds | 1961 |
| trade_volume_share | 0.0 |
| belief_error | 0.24302991476455493 |
| belief_accuracy_confidence | 0.7948221352172817 |
| belief_random_error | 0.33891701679182584 |
| belief_l2_accuracy | 0.7419539087904085 |
| belief_kprop_accuracy | 0.9259328604966276 |
| belief_samples | 58280 |
| belief_kprop_samples | 7626 |
| marketable_good_cid | 13 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0.6867482704139976 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 3 |
| marketable_good_stability | 0.6666666666666666 |
| marketable_good_retrade_rate | 0.07749019376002074 |
| repeat_seize_pairs | 509 |
| transfer_without_force | 3 |
| repeat_transfer_pairs | 1 |
| seizures | 9766 |
| successful_seizures | 4861 |
| nonlethal_seizures | 9379 |
| most_traded_good | staple food cid=13 atoms=(1, 1) bonds=((0, 1, 2),) |
| most_traded_good_role | staple food |
| most_traded_good_exergy | 2.9695329850015804 |
| most_traded_good_consumed_units | 1715311.27930048 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 10213 |
| deaths_violence_cumulative_frac | 0.038186624889846275 |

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
  "ticks_per_second": 19.932075115643517,
  "elapsed_seconds": 150.51117270000032,
  "alive": 1927,
  "births": 11140,
  "deaths": 10213,
  "trades": 40,
  "conservation": {
    "mass_total": 6159109.718605316,
    "mass_initial": 3940967.4244598746,
    "mass_influx": 2218148.117117436,
    "mass_drift": -9.454234062797583e-07,
    "mass_drift_absolute": -5.82297199498862,
    "energy_in": 27648000.0,
    "energy_heat": 27625448.10241647,
    "energy_stored": 151205.42026747263,
    "energy_balance_err": 0.030133110820315778
  },
  "violent_deaths": 390,
  "violent_deaths_share": 0.038186624889846275,
  "chemistry_plateau": false,
  "decisions_per_second": 116649.89589870707
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
