# Thermobox metrics

Snapshots: 210

| Metric | Latest value |
| --- | ---: |
| tick | 5000 |
| n_alive | 1539 |
| mass_total | 9654053.260805588 |
| mass_drift | -11.591706296429038 |
| energy_total | 253420.3003436818 |
| energy_balance_err | 0.05725380338844843 |
| n_compounds | 311 |
| assembly_max | 6 |
| new_classes_window | 3 |
| gini_energy | 0.2830408203668344 |
| price_cv_cells | 0.44803383086075704 |
| deaths_violence_frac | 0.14285714285714285 |
| deaths_total | 28 |
| births | 20 |
| pollution_index | 9.257546248346443 |
| belief_accuracy | 0.6928342121369088 |
| novelty_spread_ticks | 5.0 |
| gene_diversity | 0.050933735770813234 |
| most_traded_share | 0.9458676473662568 |
| mean_age | 417.56205328135155 |
| price_cv_cells_recent | 0.0 |
| price_cv_pairs | 49 |
| price_observed_pair_cells | 203 |
| energy_agent | 62047.16645358503 |
| energy_biomass | 23699.08608969458 |
| energy_inventory_waste | 167674.0478004022 |
| interned_compounds | 1483 |
| trade_volume_share | 0.0 |
| belief_error | 0.30716578786309123 |
| belief_accuracy_confidence | 0.7549029736833786 |
| belief_random_error | 0.3115826260093799 |
| belief_l2_accuracy | 0.6758030235162927 |
| belief_kprop_accuracy | 0.9379864382665332 |
| belief_samples | 47660 |
| belief_kprop_samples | 6127 |
| marketable_good_cid | 2 |
| retraded_volume | 5.225789292043236 |
| retraded_volume_cumulative | 9.285803230213585 |
| marketable_good_recent_cid | 2 |
| most_traded_recent_share | 1.0 |
| marketable_good_windows | 10 |
| marketable_good_stability | 0.3 |
| marketable_good_retrade_rate | 0.3238201692187837 |
| repeat_seize_pairs | 869 |
| transfer_without_force | 9 |
| repeat_transfer_pairs | 3 |
| seizures | 14710 |
| successful_seizures | 7303 |
| nonlethal_seizures | 14167 |
| most_traded_good | element cid=2 atoms=(2,) bonds=() |
| most_traded_good_role | element |
| most_traded_good_exergy | 0.0 |
| most_traded_good_consumed_units | 0.0 |
| most_traded_good_consumed_directly | False |
| deaths_cumulative | 14593 |
| deaths_violence_cumulative_frac | 0.03782635510176112 |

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
  "seed": 8,
  "ticks": 5000,
  "initial": 1000,
  "minimum": 631,
  "alive": 1539,
  "ticks_per_second": 28.29714580855808,
  "elapsed_seconds": 176.69626589999825,
  "births": 15132,
  "deaths": 14593,
  "trades": 205,
  "violent_deaths": 552,
  "violent_deaths_share": 0.03782635510176112,
  "chemistry_plateau": false,
  "conservation": {
    "mass_total": 9654053.260805588,
    "mass_initial": 5441324.129587889,
    "mass_influx": 4212740.722923996,
    "mass_drift": -1.2007073158839409e-06,
    "mass_drift_absolute": -11.591706296429038,
    "energy_in": 46080000.0,
    "energy_heat": 45922388.900780074,
    "energy_stored": 253420.3003436818,
    "energy_balance_err": 0.05725380338844843
  },
  "latest": {
    "tick": 5000,
    "n_alive": 1539,
    "mass_total": 9654053.260805588,
    "mass_drift": -11.591706296429038,
    "energy_total": 253420.3003436818,
    "energy_balance_err": 0.05725380338844843,
    "n_compounds": 311,
    "assembly_max": 6,
    "new_classes_window": 3,
    "gini_energy": 0.2830408203668344,
    "price_cv_cells": 0.44803383086075704,
    "deaths_violence_frac": 0.14285714285714285,
    "deaths_total": 28,
    "births": 20,
    "pollution_index": 9.257546248346443,
    "belief_accuracy": 0.6928342121369088,
    "novelty_spread_ticks": 5.0,
    "gene_diversity": 0.050933735770813234,
    "most_traded_share": 0.9458676473662568,
    "mean_age": 417.56205328135155,
    "price_cv_cells_recent": 0.0,
    "price_cv_pairs": 49,
    "price_observed_pair_cells": 203,
    "energy_agent": 62047.16645358503,
    "energy_biomass": 23699.08608969458,
    "energy_inventory_waste": 167674.0478004022,
    "interned_compounds": 1483,
    "trade_volume_share": 0.0,
    "belief_error": 0.30716578786309123,
    "belief_accuracy_confidence": 0.7549029736833786,
    "belief_random_error": 0.3115826260093799,
    "belief_l2_accuracy": 0.6758030235162927,
    "belief_kprop_accuracy": 0.9379864382665332,
    "belief_samples": 47660,
    "belief_kprop_samples": 6127,
    "marketable_good_cid": 2,
    "retraded_volume": 5.225789292043236,
    "retraded_volume_cumulative": 9.285803230213585,
    "marketable_good_recent_cid": 2,
    "most_traded_recent_share": 1.0,
    "marketable_good_windows": 10,
    "marketable_good_stability": 0.3,
    "marketable_good_retrade_rate": 0.3238201692187837,
    "repeat_seize_pairs": 869,
    "transfer_without_force": 9,
    "repeat_transfer_pairs": 3,
    "seizures": 14710,
    "successful_seizures": 7303,
    "nonlethal_seizures": 14167,
    "most_traded_good": "element cid=2 atoms=(2,) bonds=()",
    "most_traded_good_role": "element",
    "most_traded_good_exergy": 0.0,
    "most_traded_good_consumed_units": 0.0,
    "most_traded_good_consumed_directly": false,
    "deaths_cumulative": 14593,
    "deaths_violence_cumulative_frac": 0.03782635510176112
  }
}
```

## Interpretation

Leader: element cid=2 atoms=(2,) bonds=(). Actual direct consumption: False (0.000000 units).
This leader is a raw ingredient with zero consumption exergy. Receipt-then-resale concentration does not establish stable Menger-style money.
Resold units (all goods): 9.285803; historical share: 0.945868; active-bin leadership: 0.300000 over 10 bins.
Assembly is a reusable-fragment approximation, not atom count. No size ceiling is configured in Sim.
Synthetic endpoint contacts admit 134 larger-product candidates, 124 within 4 energy and 134 within 55 energy per full unit.
These probes establish physical feasibility, not endogenous availability, utility or profit. No flows or rules changed.
At endpoint, 0/1539 living agents hold >=7-atom material above the 0.05-unit encounter threshold; it occurs in 0/2304 waste cells.
All 210 original sampled rows reproduce the independent check for every original field except the repaired price_cv_cells.
See chemistry_diagnostics.json and endpoint.npz for the exact endpoint evidence.
