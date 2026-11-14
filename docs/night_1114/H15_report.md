# H15 Report — Ускорение `thermobox/climate.py` (`step_climate`)

## Что изменил
- `thermobox/climate.py:680-725` — добавлен векторизованный расчёт `_cape_J_kg_vec(...)` и переведена функция `cape_field` на него вместо поклеточного Python-цикла `for i in range(state.n_cells): cape_J_kg(...)` (1024 клетки × 24 шага по высоте = 24 576 скалярных вызовов за тик, 513 035 вызовов `moist_lapse_K_per_m` за 30 тиков). Скалярная `cape_J_kg` сохранена без изменений.
- `thermobox/climate.py:1117-1126` — в `step_climate` загрузка `load_world_scale()` выполняется лениво, только если `cell_edge_m is None or dt_s is None` (убрано повторное чтение `world_scale.json` на каждом тике при заданных параметрах).

## Профиль `cProfile` (30 вызовов `step_climate` на `reference` 32×32)

### До (`4.2918 s`, 4 401 192 вызова функций)
Топ-15 по `tottime`:
```text
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
   513035    2.114    0.000    3.726    0.000 thermobox/climate.py:164(moist_lapse_K_per_m)
   513125    0.822    0.000    0.878    0.000 thermobox/climate.py:147(saturation_vapour_pressure_Pa)
   513095    0.440    0.000    0.497    0.000 thermobox/climate.py:159(latent_heat_J_kg)
    30720    0.394    0.000    4.205    0.000 thermobox/climate.py:187(cape_J_kg)
  2053040    0.352    0.000    0.352    0.000 {built-in method numpy.asarray}
   638935    0.081    0.000    0.081    0.000 {built-in method builtins.max}
       30    0.017    0.001    4.229    0.141 thermobox/climate.py:680(cape_field)
    36337    0.005    0.000    0.006    0.000 {built-in method builtins.min}
      120    0.005    0.000    0.007    0.000 thermobox/climate.py:512(_flux_divergence)
     4939    0.005    0.000    0.007    0.000 thermobox/climate.py:654(_cell_hash)
       60    0.004    0.000    0.004    0.000 {built-in method nt._getfinalpathname}
    30720    0.004    0.000    0.004    0.000 thermobox/climate.py:182(dry_lapse_K_per_m)
       30    0.003    0.000    0.011    0.000 thermobox/climate.py:696(lightning)
       30    0.003    0.000    0.005    0.000 thermobox/climate.py:428(update_wind)
       30    0.002    0.000    0.004    0.000 thermobox/climate.py:989(surface_energy_step)
```

### После (`0.1018 s`, 87 636 вызовов функций — **42.2× быстрее**)
Топ-15 по `tottime`:
```text
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
       30    0.024    0.001    0.047    0.002 thermobox/climate.py:680(_cape_J_kg_vec)
      720    0.012    0.000    0.020    0.000 thermobox/climate.py:164(moist_lapse_K_per_m)
      810    0.006    0.000    0.007    0.000 thermobox/climate.py:147(saturation_vapour_pressure_Pa)
      120    0.006    0.000    0.007    0.000 thermobox/climate.py:512(_flux_divergence)
     4939    0.005    0.000    0.008    0.000 thermobox/climate.py:654(_cell_hash)
     2682    0.003    0.000    0.003    0.000 {method 'reduce' of 'numpy.ufunc' objects}
       30    0.003    0.000    0.011    0.000 thermobox/climate.py:729(lightning)
       30    0.003    0.000    0.005    0.000 thermobox/climate.py:428(update_wind)
       30    0.003    0.000    0.004    0.000 thermobox/climate.py:1022(surface_energy_step)
      780    0.002    0.000    0.002    0.000 thermobox/climate.py:159(latent_heat_J_kg)
       30    0.002    0.000    0.013    0.000 thermobox/climate.py:881(ignite_and_burn)
      180    0.001    0.000    0.002    0.000 thermobox/climate.py:293(gas_mass_kg)
       30    0.001    0.000    0.003    0.000 thermobox/climate.py:585(evaporate)
     4939    0.001    0.000    0.001    0.000 {method 'digest' of '_blake2.blake2b' objects}
      389    0.001    0.000    0.003    0.000 thermobox/climate.py:993(_compound_gas_name)
```

## Проверки
1. **Побитовое совпадение состояния после 30 шагов** (`np.array_equal` по всем 16 массивам `ClimateState`: `T_air_K`, `T_ground_K`, `_burning_prev`, `burned_total`, `fire`, `fire_T_K`, `fire_heat_J`, `flash_energy_J`, `gas_mol`, `precip_kg`, `q_cloud`, `q_vap`, `u_wind`, `v_wind`, `water_available`, `water_frac` относительно `C:/Users/ninja/AppData/Local/Temp/clim_before.npz`):
   `ALL_EXACT: True`
2. **Тесты**:
   `venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_fire.py`
   Вывод: `34 passed in 2.38s` (было `34 passed in 3.59s`).

## Что осталось
- Ничего (цель `>= 2x` перевыполнена: `42.2x` на 30 шагах `step_climate` под `cProfile` при побитово идентичном `ClimateState`).
