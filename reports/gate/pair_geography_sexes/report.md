# Thermobox metrics

Snapshots: 43

| Metric | Latest value |
| --- | ---: |
| tick | 1000 |
| n_alive | 577 |
| mass_total | 2362512.1479538716 |
| mass_drift | -0.5427739780861884 |
| energy_total | 69891.28436196578 |
| energy_balance_err | 0.004821563314180821 |
| n_compounds | 743 |
| assembly_max | 8 |
| new_classes_window | 118 |
| gini_energy | 0.2813038000591572 |
| price_cv_cells | 0.3235503572763722 |
| deaths_violence_frac | 0.038461538461538464 |
| deaths_total | 26 |
| births | 25 |
| pollution_index | 0.7145797215523763 |
| belief_accuracy | 0.7785462464088079 |
| novelty_spread_ticks | 5.0 |
| gene_diversity | 0.03655141582356468 |
| most_traded_share | 0.9999998234782407 |
| mean_age | 376.42287694974004 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 1 |
| price_observed_pair_cells | 12 |
| energy_agent | 26941.01988066733 |
| energy_biomass | 26483.38709778338 |
| energy_inventory_waste | 16466.87738351507 |
| interned_compounds | 1926 |
| trade_volume_share | 0.0 |
| belief_error | 0.22145375359119213 |
| belief_accuracy_confidence | 0.7882816297469892 |
| belief_random_error | 0.32789990963577875 |
| belief_l2_accuracy | 0.7674022452309981 |
| belief_kprop_accuracy | 0.9504446172612011 |
| belief_samples | 20000 |
| belief_kprop_samples | 2609 |
| marketable_good_cid | 10 |
| retraded_volume | 8.667289819186408e-08 |
| retraded_volume_cumulative | 0.49100404704391565 |
| marketable_good_recent_cid | 28 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 1 |
| marketable_good_stability | 1.0 |
| marketable_good_retrade_rate | 0.48843811389737285 |
| repeat_seize_pairs | 101 |
| transfer_without_force | 0 |
| repeat_transfer_pairs | 0 |
| seizures | 1210 |
| successful_seizures | 598 |
| nonlethal_seizures | 1173 |
| most_traded_good | compound cid=10 atoms=(0, 0) bonds=((0, 1, 1),) |
| most_traded_good_role | compound |
| most_traded_good_exergy | 1.4495329850015806 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 1184 |
| deaths_violence_cumulative_frac | 0.03125 |

## Layer metrics

| Metric | Latest value |
| --- | ---: |
| geo_land_fraction | 0.5034722222222222 |
| geo_mean_roughness | 2.8056981563568115 |
| soc_sex_ratio | 0.9427609427609428 |
| soc_mate_assortment | 0.9630474605225027 |
| soc_expression_divergence | 0.006647224072366953 |
| soc_deviator_share | 0.0017331022530329288 |
| soc_competence_mean | 0.44922685623168945 |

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
  "ticks_per_second": 22.04169462058322,
  "elapsed_seconds": 45.3685625000071,
  "alive": 577,
  "births": 1061,
  "deaths": 1184,
  "trades": 12,
  "conservation": {
    "mass_total": 2362512.1479538716,
    "mass_initial": 4320334.7447859645,
    "mass_influx": -1957822.0540581148,
    "mass_drift": -2.2974436496514163e-07,
    "mass_drift_absolute": -0.5427739778533578,
    "energy_in": 9216000.0,
    "energy_heat": 9274460.98668091,
    "energy_stored": 69891.28436196578,
    "energy_balance_err": 0.004821563314180821
  },
  "violent_deaths": 37,
  "violent_deaths_share": 0.03125,
  "chemistry_plateau": false,
  "decisions_per_second": 70532.3008289832
}
```

metrics.csv contains the time series, including new_classes_window and assembly_max.
Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.
Budget regulation limits future births; it does not remove living agents.
