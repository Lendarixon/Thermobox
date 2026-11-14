# H1 Report — Climate Wind Saturating CFL Cap

## 1. Initial Diagnosis (`docs/night_1114/h1_diag.py`)

Ran `h1_diag.py` (`from_planet` + 2 `step_climate` calls on `reference` preset, 32x32, `dt_s=3600.0`, `dx_m=1000.0`, `cfl_cap=0.2778 m/s`, `g=10.9388 m/s^2`):

- `T_air_K`: min=235.79, mean=287.89, max=323.25
- `p_weight (Pa)`: min=116178.78, max=116178.78
- `p_therm (Pa)`: min=-25670.89, max=12707.94
- `|dp/dx| (Pa/m)`: p0=5.3256e-02, p5=2.3500e-01, p25=1.1617e+00, p50=1.9843e+00, p75=3.1106e+00, p95=5.5296e+00, p100=9.6774e+00
- `rho (kg/m^3)`: p0=0.0000e+00, p5=2.4185e-01, p25=8.4730e-01, p50=1.2823e+00, p75=1.9328e+00, p95=3.5264e+00, p100=5.8620e+00
- `|a| (m/s^2)`: p0=2.3259e-02, p5=2.0300e-01, p25=1.0996e+00, p50=1.6797e+00, p75=2.7406e+00, p95=5.6413e+00, p100=1.4992e+05
- `speed_eq (m/s)`: p0=1.3376e+01, p5=3.9509e+01, p25=9.1971e+01, p50=1.1367e+02, p75=1.4520e+02, p95=2.0831e+02, p100=3.3959e+04
- `speed_cur (m/s)`: p0=2.7778e-01 ... p100=2.7778e-01 (`at_CFL_cap=100.00%`)

### Root Causes
1. **Full-column `p_weight` used for boundary-layer thermal pressure**: `p_therm = p_weight * (T - t_ref) / T` applied the entire atmospheric column pressure (~116 kPa, scale height ~7 km) instead of the surface boundary layer (`rho * g * Z_REF` ~ 150 Pa), and had the wrong sign (`+` instead of `-`: warmer air is less dense and exerts lower pressure).
2. **Planetary temperature gradient divided by 1 km patch size**: `T_air_K` is the global pole-to-equator temperature field (235–323 K across 32 cells on a planet of `radius_m = 6.566e6 m`), but `dp/dx` divided by `edge = 1000 m` instead of the planetary grid spacing (`2*pi*R/w`, `pi*R/h`), inflating `|dp/dx|` by ~645x.
3. **`rho` singularity**: `rho = total_mol * M_DRY_AIR / (A * H)` collapsed toward `0.0` when advection depleted a cell, causing `a = -dp/dx / rho` to blow up to `1.5e5 m/s^2`. Replaced with the ideal-gas hydrostatic surface density `rho = p_weight * M_DRY_AIR / (R_GAS * T_air_K)`.

## 2. Changes (`thermobox/climate.py`)
- `thermobox/climate.py:428-482` (`update_wind`):
  - Compute planetary grid spacing `dx_grad = 2*pi*radius_m/width`, `dy_grad = pi*radius_m/height` from `state.planet["params"]["radius_m"]` (falling back to `edge` if absent).
  - Compute `rho = p_weight * M_DRY_AIR / (R_GAS * np.maximum(state.T_air_K, 1.0))`.
  - Compute boundary-layer thermal pressure `p_therm = -(rho * gravity_m_s2 * Z_REF) * (state.T_air_K - t_ref) / np.maximum(state.T_air_K, 1.0)`.

## 3. Verification
- `pytest -q tests/test_climate.py`: `24 passed in 3.57s`
- `h1_diag.py` (after 2 ticks):
  - `p_therm (Pa)`: min=-15.00, max=41.55
  - `|dp/dx| (Pa/m)`: p50=3.5512e-06, p95=1.2465e-05, p100=2.3669e-05
  - `rho (kg/m^3)`: p0=1.2520, p50=1.3730, p100=1.7170
  - `|a| (m/s^2)`: p50=2.5482e-06, p100=1.5455e-05
  - `speed_eq (m/s)`: p50=0.1400, p95=0.2492, p100=0.3448
  - `speed_cur (m/s)`: p50=0.0179, p100=0.0935, `at_CFL_cap=0.00%`
- `scripts/climate_demo.py` (100 ticks, `reference` preset, seed=1):
  ```
  === Climate Demo: preset='reference' seed=1 (32x32=1024 cells, 100 ticks) ===
  Temperature (K): init=287.94, end=285.91, day1_min=287.45, day1_max=287.94, drift_100=-2.027 K, drift_last24=-0.440 K
  Wind (m/s): CFL_cap=0.2778, median=0.1195, max=0.2778, at_CFL_cap=1.42%
  Precipitation (mm/tick): mean_grid_sum=29.3426, max_cell=19.7836
  Lightning: flashes=50, total_energy=5.000e+10 J, max_CAPE=4044.0 J/kg
  Fire: burned_cells=33/516 land cells, burned_mass=0.000e+00 mol, heat=4.274e+07 J
  ```
  - `at_CFL_cap = 1.42%` (< 20% criterion met)
  - `median = 0.1195 m/s` (within `CFL_cap = 0.2778 m/s`)

## 4. Remaining
None. No substeps added, no hardcoded constants introduced.
