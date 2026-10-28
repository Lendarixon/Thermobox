# Thermobox metrics

Snapshots: 210

| Metric | Latest value |
| --- | ---: |
| tick | 5000 |
| n_alive | 1854 |
| mass_total | 8327494.641592817 |
| mass_drift | -10.1327990363352 |
| energy_total | 282014.26880050846 |
| energy_balance_err | -0.05557765462435782 |
| n_compounds | 477 |
| assembly_max | 6 |
| new_classes_window | 14 |
| gini_energy | 0.2825335437593004 |
| price_cv_cells | 0.6278119476820367 |
| deaths_violence_frac | 0.03225806451612903 |
| deaths_total | 31 |
| births | 31 |
| pollution_index | 9.94762205550099 |
| belief_accuracy | 0.6702864998912471 |
| novelty_spread_ticks | 4.0 |
| gene_diversity | 0.051876406024301214 |
| most_traded_share | 0.26442265042282137 |
| mean_age | 402.03829557713055 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 68 |
| price_observed_pair_cells | 430 |
| energy_agent | 76653.65154775977 |
| energy_biomass | 22613.864039695916 |
| energy_inventory_waste | 182746.75321305278 |
| interned_compounds | 2309 |
| trade_volume_share | 0.0 |
| belief_error | 0.3297135001087529 |
| belief_accuracy_confidence | 0.7231434112264815 |
| belief_random_error | 0.31109779486141415 |
| belief_l2_accuracy | 0.6533891548172299 |
| belief_kprop_accuracy | 0.936539825021344 |
| belief_samples | 66490 |
| belief_kprop_samples | 8377 |
| marketable_good_cid | 27 |
| retraded_volume | 5.161954739847927 |
| retraded_volume_cumulative | 24.13086343420856 |
| marketable_good_recent_cid | 4 |
| most_traded_recent_share | 0.6778730104576643 |
| marketable_good_windows | 13 |
| marketable_good_stability | 0.3076923076923077 |
| marketable_good_retrade_rate | 0.20415459570168581 |
| repeat_seize_pairs | 2040 |
| transfer_without_force | 30 |
| repeat_transfer_pairs | 9 |
| seizures | 26961 |
| successful_seizures | 13222 |
| nonlethal_seizures | 25723 |
| most_traded_good | staple food cid=27 atoms=(7, 7) bonds=((0, 1, 3),) |
| most_traded_good_role | staple food |
| most_traded_good_exergy | 3.3695329850015803 |
| most_traded_good_consumed_units | 2513554.8552155327 |
| most_traded_good_consumed_directly | True |
| deaths_cumulative | 19159 |
| deaths_violence_cumulative_frac | 0.0650347095359883 |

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
  "seed": 7,
  "ticks": 5000,
  "initial": 1000,
  "minimum": 998,
  "alive": 1854,
  "ticks_per_second": 23.143733352435028,
  "elapsed_seconds": 216.04120319999856,
  "births": 20013,
  "deaths": 19159,
  "trades": 438,
  "violent_deaths": 1246,
  "violent_deaths_share": 0.0650347095359883,
  "chemistry_plateau": false,
  "conservation": {
    "mass_total": 8327494.641592817,
    "mass_initial": 4616672.70790571,
    "mass_influx": 3710832.066486144,
    "mass_drift": -1.2167869381426857e-06,
    "mass_drift_absolute": -10.132799036800861,
    "energy_in": 46080000.0,
    "energy_heat": 45930640.98977172,
    "energy_stored": 282014.26880050846,
    "energy_balance_err": -0.05557765462435782
  },
  "latest": {
    "tick": 5000,
    "n_alive": 1854,
    "mass_total": 8327494.641592817,
    "mass_drift": -10.1327990363352,
    "energy_total": 282014.26880050846,
    "energy_balance_err": -0.05557765462435782,
    "n_compounds": 477,
    "assembly_max": 6,
    "new_classes_window": 14,
    "gini_energy": 0.2825335437593004,
    "price_cv_cells": 0.6278119476820367,
    "deaths_violence_frac": 0.03225806451612903,
    "deaths_total": 31,
    "births": 31,
    "pollution_index": 9.94762205550099,
    "belief_accuracy": 0.6702864998912471,
    "novelty_spread_ticks": 4.0,
    "gene_diversity": 0.051876406024301214,
    "most_traded_share": 0.26442265042282137,
    "mean_age": 402.03829557713055,
    "price_cv_cells_recent": 0.0,
    "price_cv_pairs": 68,
    "price_observed_pair_cells": 430,
    "energy_agent": 76653.65154775977,
    "energy_biomass": 22613.864039695916,
    "energy_inventory_waste": 182746.75321305278,
    "interned_compounds": 2309,
    "trade_volume_share": 0.0,
    "belief_error": 0.3297135001087529,
    "belief_accuracy_confidence": 0.7231434112264815,
    "belief_random_error": 0.31109779486141415,
    "belief_l2_accuracy": 0.6533891548172299,
    "belief_kprop_accuracy": 0.936539825021344,
    "belief_samples": 66490,
    "belief_kprop_samples": 8377,
    "marketable_good_cid": 27,
    "retraded_volume": 5.161954739847927,
    "retraded_volume_cumulative": 24.13086343420856,
    "marketable_good_recent_cid": 4,
    "most_traded_recent_share": 0.6778730104576643,
    "marketable_good_windows": 13,
    "marketable_good_stability": 0.3076923076923077,
    "marketable_good_retrade_rate": 0.20415459570168581,
    "repeat_seize_pairs": 2040,
    "transfer_without_force": 30,
    "repeat_transfer_pairs": 9,
    "seizures": 26961,
    "successful_seizures": 13222,
    "nonlethal_seizures": 25723,
    "most_traded_good": "staple food cid=27 atoms=(7, 7) bonds=((0, 1, 3),)",
    "most_traded_good_role": "staple food",
    "most_traded_good_exergy": 3.3695329850015803,
    "most_traded_good_consumed_units": 2513554.8552155327,
    "most_traded_good_consumed_directly": true,
    "deaths_cumulative": 19159,
    "deaths_violence_cumulative_frac": 0.0650347095359883
  }
}
```

## Interpretation

Leader: staple food cid=27 atoms=(7, 7) bonds=((0, 1, 3),). Actual direct consumption: True (2513554.855216 units).
This leader is the staple food. Receipt-then-resale concentration does not establish stable Menger-style money.
Resold units (all goods): 24.130863; historical share: 0.264423; active-bin leadership: 0.307692 over 13 bins.
Assembly is a reusable-fragment approximation, not atom count. No size ceiling is configured in Sim.
Synthetic endpoint contacts admit 122 larger-product candidates, 114 within 4 energy and 122 within 55 energy per full unit.
These probes establish physical feasibility, not endogenous availability, utility or profit. No flows or rules changed.
At endpoint, 0/1854 living agents hold >=7-atom material above the 0.05-unit encounter threshold; it occurs in 1/2304 waste cells.
All 210 original sampled rows reproduce the independent check for every original field except the repaired price_cv_cells.
See chemistry_diagnostics.json and endpoint.npz for the exact endpoint evidence.
