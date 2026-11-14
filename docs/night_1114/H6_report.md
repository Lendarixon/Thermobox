# H6 Report — Lightning Ignition in `climate.ignite_and_burn`

## Что изменено
- `thermobox/climate.py:69` — импорт `cp_from_atoms`, `parcel_ignition` из `.fire`.
- `thermobox/climate.py:251, 277, 333` — добавлено поле `ClimateState.fire_T_K` (инициализация нулями в `__init__`, копирование в `snapshot()`; `from_planet` создаёт `ClimateState` напрямую).
- `thermobox/climate.py:864-935` — в `ignite_and_burn`:
  - для клеток с `state.flash_energy_J > 0`, `fuel > 0` и наличием окислителя вызывается `parcel_ignition(..., cp_from_atoms(len(fuel_atoms)), dt_s)` с `Ea_J_mol`, `dH_J_mol` из `fire_route`;
  - сгоревшее количество ограничено доступным `O2` по стехиометрии (`ox_avail / ox_need`), тепло `-dH_J_mol * burned`;
  - при `self_sustaining` сохраняются `state.fire > 0` и `state.fire_T_K = T_p_K`, чтобы на следующих тиках скорость Аррениуса считалась при `T_p_K`; если нет — клетка гаснет (`state.fire = 0`, `state.fire_T_K = 0`);
  - для уже горящих клеток без новой вспышки используется `max(T_air_K, fire_T_K)` при `state.fire > 0` и `state.fire_T_K > 0`.
- `tests/test_climate.py:270-307` — добавлен тест `test_lightning_ignites_fuel_at_ambient_temperature` (вспышка `1e9 J` при `285 K` поджигает только целевую клетку и продолжает гореть при `self_sustaining`; без `O2` горение равно `0`).

## Что проверено
Команда:
```powershell
cd C:\Users\ninja\Desktop\Thermobox; $env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="C:\Users\ninja\Desktop\Thermobox"; venv\Scripts\python.exe -m pytest -q tests/test_climate.py tests/test_fire.py
```
Вывод:
```
..................................                                       [100%]
34 passed in 3.66s
```

## Что осталось
- В `step_climate` (`thermobox/climate.py:1091`) `state.fire` обнуляется в начале каждого шага; если потребуется многошаговое поддержание огня через `step_climate` (а не прямой вызов `ignite_and_burn`), это нужно согласовать отдельно в задаче по `step_climate`.
