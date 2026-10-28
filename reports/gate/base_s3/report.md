# Thermobox metrics

Snapshots: 126

| Metric | Latest value |
| --- | ---: |
| tick | 3000 |
| n_alive | 1862 |
| mass_total | 6141493.552823559 |
| mass_drift | -5.494300114456564 |
| energy_total | 145026.37196328098 |
| energy_balance_err | 0.025917332823155448 |
| n_compounds | 784 |
| assembly_max | 8 |
| new_classes_window | 34 |
| gini_energy | 0.285804707546337 |
| price_cv_cells | 0.3197794787373227 |
| deaths_violence_frac | 0.044444444444444446 |
| deaths_total | 135 |
| births | 98 |
| pollution_index | 3.4040751636803837 |
| belief_accuracy | 0.7633390558913343 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.05307565464684819 |
| most_traded_share | 0.8638855444317954 |
| mean_age | 429.2223415682062 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 17 |
| price_observed_pair_cells | 79 |
| energy_agent | 76585.80567923188 |
| energy_biomass | 27365.623147570695 |
| energy_inventory_waste | 41074.9431364784 |
| interned_compounds | 2058 |
| trade_volume_share | 0.0 |
| belief_error | 0.23666094410866567 |
| belief_accuracy_confidence | 0.8068462852641963 |
| belief_random_error | 0.33849782110488574 |
| belief_l2_accuracy | 0.7454983390316842 |
| belief_kprop_accuracy | 0.9332466120030602 |
| belief_samples | 57130 |
| belief_kprop_samples | 7886 |
| marketable_good_cid | 13 |
| retraded_volume | 2.819952295811958e-08 |
| retraded_volume_cumulative | 1.4561411110279612 |
| marketable_good_recent_cid | 0 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 3 |
| marketable_good_stability | 1.0 |
| marketable_good_retrade_rate | 0.1263836747654162 |
| repeat_seize_pairs | 400 |
| transfer_without_force | 1 |
| repeat_transfer_pairs | 0 |
| seizures | 8330 |
| successful_seizures | 4208 |
| nonlethal_seizures | 8001 |
| most_traded_good | staple food cid=13 atoms=(1, 1) bonds=((0, 1, 2),) |
| most_traded_good_role | staple food |
| most_traded_good_exergy | 2.9695329850015804 |
| most_traded_good_consumed_units | 1597054.1029117897 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 9200 |
| deaths_violence_cumulative_frac | 0.035760869565217394 |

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
  "ticks_per_second": 22.205625540310194,
  "elapsed_seconds": 135.10090019999916,
  "alive": 1862,
  "births": 10062,
  "deaths": 9200,
  "trades": 80,
  "conservation": {
    "mass_total": 6141493.552823559,
    "mass_initial": 3940967.4244598746,
    "mass_influx": 2200531.622663799,
    "mass_drift": -8.946187360389546e-07,
    "mass_drift_absolute": -5.4943001149222255,
    "energy_in": 27648000.0,
    "energy_heat": 27631627.15493644,
    "energy_stored": 145026.37196328098,
    "energy_balance_err": 0.025917332823155448
  },
  "violent_deaths": 329,
  "violent_deaths_share": 0.035760869565217394,
  "chemistry_plateau": false,
  "decisions_per_second": 122075.27242920251
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
