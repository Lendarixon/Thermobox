# H2 Report — Поджог молнией (`thermobox/fire.py`)

## Что изменено
- `thermobox/fire.py:1-130` — создан новый модуль с чистыми функциями:
  - `R_GAS`, `K_BOLTZMANN`, `H_PLANCK` (CODATA 2018 exact, строки 16–18).
  - `cp_from_atoms(n_atoms_per_molecule)` (строки 21–29) — молярная теплоёмкость по закону Дюлонга–Пти (`3 * R * n`, Petit & Dulong 1819, Ann. Chim. Phys. 10:395).
  - `eyring_rate(T_K, Ea_J_mol)` (строки 32–44) — константа скорости Эйринга `(k_B * T / h) * exp(-Ea / (R * T))` (Eyring 1935, J. Chem. Phys. 3:107).
  - `parcel_ignition(E_flash_J, fuel_mol_cell, T_air_K, Ea_J_mol, dH_J_mol, cp_fuel_J_molK, dt_s)` (строки 56–130) — совместное решение баланса энергии вспышки `n_p = min(fuel_mol_cell, E_flash / (cp * (T_p - T_air)))` и условия поджога `n_p * k(T_p) * dt >= 1` бисекцией по температуре на `[T_all, T_1mol]` (где `T_all` соответствует нагреву всего топлива клетки, а `T_1mol` — нагреву порции 1 моль). Возвращает `dict(T_p_K, n_p_mol, burned_mol, heat_J, self_sustaining)`.
- `tests/test_fire.py:1-177` — модульные тесты: закон Дюлонга–Пти, формула Эйринга, сохранение энергии (`cp * (T_p - T_air) * n_p <= E_flash`), отсутствие горения при огромном `Ea`, без топлива и без энергии вспышки, нагрев всего топлива при его нехватке, монотонность по `E_flash_J`, флаг `self_sustaining`, детерминизм.
- `thermobox/climate.py` не трогался.

## Что проверено
### 1. Модульные тесты `tests/test_fire.py`
Команда:
```powershell
cd C:\Users\ninja\Desktop\Thermobox; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH='C:/Users/ninja/Desktop/Thermobox'; .\venv\Scripts\python.exe -m pytest -v tests/test_fire.py
```
Вывод:
```
10 passed in 0.06s
```

### 2. Эталонный расчёт (`E_flash = 1e9 J, Ea/R = 43 057 K, dH = -1e6 J/mol, cp = 3R*9 = 224.49049 J/(mol*K), T_air = 285 K, fuel = 1e6 mol`)
Команда:
```powershell
cd C:\Users\ninja\Desktop\Thermobox; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH='C:/Users/ninja/Desktop/Thermobox'; .\venv\Scripts\python.exe -c "
from thermobox.fire import parcel_ignition, cp_from_atoms, R_GAS
cp = cp_from_atoms(9)
for dt in (1.0, 3600.0):
    res = parcel_ignition(1e9, 1e6, 285.0, 43057.0 * R_GAS, -1e6, cp, dt)
    print(f'dt={dt}:', res)
"
```
Вывод:
- При `dt_s = 3600.0` (стандартный шаг климата):
  - `T_p_K = 903.8582 K`
  - `n_p_mol = 7197.9841 mol`
  - `burned_mol = 1.0000 mol`
  - `heat_J = 1.0000e6 J`
  - `self_sustaining = False` (1e6 J < 1e9 J)
- При `dt_s = 1.0`:
  - `T_p_K = 1093.6130 K`
  - `n_p_mol = 5508.8550 mol`
  - `burned_mol = 1.0000 mol`
  - `heat_J = 1.0000e6 J`
  - `self_sustaining = False`

## Что осталось
- Интеграция `parcel_ignition` и `cp_from_atoms` в `thermobox/climate.py:ignite_and_burn` выполняется лидом.
