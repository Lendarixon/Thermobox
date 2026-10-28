# Thermobox metrics

Snapshots: 43

| Metric | Latest value |
| --- | ---: |
| tick | 1000 |
| n_alive | 576 |
| mass_total | 2362352.8445644733 |
| mass_drift | -0.48122371011413634 |
| energy_total | 70060.66065058002 |
| energy_balance_err | -0.04774803371401504 |
| n_compounds | 745 |
| assembly_max | 8 |
| new_classes_window | 98 |
| gini_energy | 0.2857112560470072 |
| price_cv_cells | 0.0 |
| deaths_violence_frac | 0.03571428571428571 |
| deaths_total | 28 |
| births | 28 |
| pollution_index | 0.7585670715430568 |
| belief_accuracy | 0.778023459291329 |
| novelty_spread_ticks | 5.0 |
| gene_diversity | 0.04042973732041959 |
| most_traded_share | 0.0 |
| mean_age | 366.25868055555554 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 0 |
| price_observed_pair_cells | 3 |
| energy_agent | 26558.946306467056 |
| energy_biomass | 26352.06312422917 |
| energy_inventory_waste | 17149.651219883788 |
| interned_compounds | 1929 |
| trade_volume_share | 0.0 |
| belief_error | 0.221976540708671 |
| belief_accuracy_confidence | 0.7967435703954954 |
| belief_random_error | 0.3276685377563905 |
| belief_l2_accuracy | 0.766879515404201 |
| belief_kprop_accuracy | 0.9481163077778666 |
| belief_samples | 18440 |
| belief_kprop_samples | 2387 |
| marketable_good_cid | -1 |
| retraded_volume | 0 |
| retraded_volume_cumulative | 0 |
| marketable_good_recent_cid | -1 |
| most_traded_recent_share | 0.0 |
| marketable_good_windows | 0 |
| marketable_good_stability | 0.0 |
| marketable_good_retrade_rate | 0.0 |
| repeat_seize_pairs | 77 |
| transfer_without_force | 1 |
| repeat_transfer_pairs | 0 |
| seizures | 1171 |
| successful_seizures | 584 |
| nonlethal_seizures | 1120 |
| most_traded_good | none cid=-1 atoms=() bonds=() |
| most_traded_good_role | none |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1244 |
| deaths_violence_cumulative_frac | 0.0409967845659164 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| geo_land_fraction | 0.5034722222222222 |
| geo_mean_roughness | 2.8056981563568115 |
| info_success_rate | 0.275267289937835 |
| info_energy_spent | 2466.9839999932574 |
| info_assoc_agreement_within_cells | 0.5416666666666666 |
| info_distinct_patterns_per_meaning | 0.96 |
| info_mutual_information_bits | 0.3105967524664842 |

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
  "ticks_per_second": 18.774220727764227,
  "elapsed_seconds": 53.26452770000469,
  "alive": 576,
  "births": 1120,
  "deaths": 1244,
  "trades": 3,
  "conservation": {
    "mass_total": 2362352.8445644733,
    "mass_initial": 4320334.7447859645,
    "mass_influx": -1957981.4189977811,
    "mass_drift": -2.0370522251185634e-07,
    "mass_drift_absolute": -0.4812237098813057,
    "energy_in": 9216000.0,
    "energy_heat": 9274291.662961893,
    "energy_stored": 70060.66065058002,
    "energy_balance_err": -0.04774803371401504
  },
  "violent_deaths": 51,
  "violent_deaths_share": 0.0409967845659164,
  "chemistry_plateau": false,
  "decisions_per_second": 80755.06100453505
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
