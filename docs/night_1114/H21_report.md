# H21 Report — Cloud Water (`q_cloud`) & Kessler Autoconversion

## Что изменено
- `thermobox/climate.py:119-120`, `143-144`: добавлены физические константы автоконверсии Кесслера (Kessler 1969, Meteorol. Monogr. 10(32)) и записи в `CONSTANTS_DOC`:
  - `KESSLER_AUTOCONV_RATE_S = 1.0e-3` s⁻¹ (`k_1`)
  - `KESSLER_AUTOCONV_THRESH = 0.5e-3` kg/kg (`q_c0 = 0.5 g/kg`)
- `thermobox/climate.py:248`: уточнён docstring `ClimateState.q_cloud` (`kg / m^2`, в единицах `climate_overlay` и `ObserverWeather.gd`).
- `thermobox/climate.py:556-573`: `advect_gases` переносит `state.q_cloud` ветром тем же консервативным upwind-оператором `_flux_divergence` с сохранением суммарной массы облачной воды и неотрицательностью.
- `thermobox/climate.py:630-662`: обновлена `condense`:
  - пересыщение (`q_vap > q_sat`, Клаузиус–Клапейрон) конденсируется в `state.q_cloud` (`kg/m^2`);
  - при недонасыщении (`q_vap < q_sat`) существующая облачная вода испаряется обратно в пар до насыщения (`net_cond_kg < 0`, что также даёт охлаждение воздуха в `surface_energy_step`);
  - осадки формируются автоконверсией Кесслера: `dq_c/dt = -k * max(0, q_c - q_c0)` (аналитический шаг за `dt_s`, без перелёта ниже `q_c0`);
  - масса воды (`пар + облако + осадки`) сохраняется.
- `tests/test_climate.py:348-455`: добавлены 4 теста (`test_condense_supersaturation_forms_cloud_and_kessler_precip`, `test_cloud_evaporates_in_subsaturated_air_and_conserves_mass`, `test_cloud_water_advection_is_conservative_and_non_negative`, `test_water_cycle_step_conserves_total_water`), а также проверки `q_cloud` в `test_step_is_deterministic` и `test_climate_overlay_shape`.

## Что проверено
Команда:
```bash
cd /c/Users/ninja/Desktop/Thermobox && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox; venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_fire.py tests/test_climate_sim.py
```
Вывод:
```
.......................................                                  [100%]
39 passed in 6.01s
```

## Что осталось
- Демо-прогон и визуальная проверка облаков в оверлее оставлены лиду (по правилам WAVE14).
