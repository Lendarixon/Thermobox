# H22 Report — Kessler autoconversion per cloud layer

## Что изменено
1. [`thermobox/climate.py`](file:///C:/Users/ninja/Desktop/Thermobox/thermobox/climate.py):
   - `moist_lapse_K_per_m` (~178–181): исправлена газовая постоянная в формуле Болтона (1980, ур. 21): вместо молярной `R_GAS` (8.314 Дж/моль/К) используется удельная газовая постоянная сухого воздуха `r_d = R_GAS / M_DRY_AIR` (287.05 Дж/кг/К), согласованная по размерности с `L_v` (Дж/кг) и `c_p` (Дж/кг/К).
   - `_cloud_layer_air_kg_m2` (~630–687): вычисляет массу воздуха в слое конденсации `rho_air * H_cloud` (кг/м²) из термодинамики подъёма частицы (`n = 24` шагов по `dz = depth / n`):
     - `z_lcl` — уровень конденсации по точке росы (`dew_point_K`, γ_dew = 1.7e-3 К/м, Bolton 1980 eq. 15);
     - `z_top` — уровень выравнивания температур, где влажная адиабата частицы (`moist_lapse_K_per_m`) встречает профиль среды (`lapse_K_per_km / 1000.0`), ограниченный высотой шкалы атмосферы `column_height_m(g)`;
     - `H_cloud = max(z_top - z_lcl, dz)`;
     - `rho_air` оценивается на середине слоя `z_mid = min(z_lcl + 0.5 * H_cloud, depth)` по гидростатическому профилю `p_mid = p0 * exp(-z_mid / depth)` и `T_mid = max(T_surf - gamma_env * z_mid, 1.0)`.
   - `condense` (~690–725): порог и скорость автоконверсии Кесслера (1969) применяются к удельной водности облачного слоя `q_c = cloud_kg / layer_air_kg = LWP / (rho_air * H_cloud)`, сохраняя полную массу воды.
2. [`tests/test_climate.py`](file:///C:/Users/ninja/Desktop/Thermobox/tests/test_climate.py):
   - `test_condense_supersaturation_forms_cloud_and_kessler_precip` (~365–391): пересыщение для до-/надпорогового теста Кесслера задано относительно массы воздуха облачного слоя `layer_air_kg`.
   - `test_kessler_layer_depth_keeps_lwp_realistic` (~394–410): тест 40 шагов на мире `seed=1` — `layer_air < dry_per_m2`, после 40 шагов `0 < max(q_cloud) < 2.0` кг/м² (наблюдаемое значение `0.2174` кг/м²) и идут осадки (`total_precip > 0`).

## Проверки
- `cd C:\Users\ninja\Desktop\Thermobox; $env:PYTHONPATH="C:\Users\ninja\Desktop\Thermobox"; venv\Scripts\python.exe -m pytest -q tests/test_climate.py tests/test_fire.py`
  - Результат: `39 passed in 2.98s` (exit code 0).
- Прогон 40 шагов `step_climate` на `seed=1` (16x16):
  - `H_cloud` (min/med/max): 260 / 314 / 6612 м; `rho_air * H_cloud`: 188 / 435 / 6149 кг/м²; порог `LWP_thresh`: 0.094 / 0.217 / 3.074 кг/м².
  - После 40 шагов: `max(q_cloud) = 0.2174 кг/м²` (< 2.0 кг/м²), `max(precip_kg) = 0.0017 кг/м²`.

## Что осталось
- Без замечаний; затронуты только `thermobox/climate.py`, `tests/test_climate.py` и `docs/night_1114/H22_report.md`.
