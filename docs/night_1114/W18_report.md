# W18 Report — Climate Tests, Runaway Chemistry & Climate Demo

## 1. Исправленные баги и тесты

### 1.1 `test_lightning_energy_and_determinism` (`thermobox/climate.py`, `tests/test_climate.py`)
- **Причина 1 (размерность в `lightning`):** в `thermobox/climate.py` формула Romps et al. (2014) считала `f_rate = ROMPS_COEFF * CAPE * rate_kg_s` без деления на `FLASH_ENERGY_J = 1.0e9` Дж/вспышку. Произведение `CAPE [Дж/кг] * rate_kg_s [кг/с]` имеет размерность Вт (`Дж/с`), а не вспышек/с. Из-за завышения на `10^9` при `CAPE=5000`, `precip=1.0 кг/м²` на клетке `1 км²` ожидание составляло `2.0e7` вспышек/клетку/тик, `min(expect, 1.0) == 1.0` во всех 256 клетках, и разные тики давали одинаковый массив (`e1 == e3`). Исправлено на `(ROMPS_COEFF / FLASH_ENERGY_J) * np.maximum(cape, MIN_CAPE_J_KG) * rate_kg_s` (`expect = 0.02` вспышек/клетку/тик, ~5.12 вспышек на сетке 16×16).
- **Причина 2 (противоречивый `assert` в тесте):** строка 162 в `tests/test_climate.py` содержала `(e1 == 0.0).all() or (e1 == C.FLASH_ENERGY_J).all()`, что исключало частичные вспышки и противоречило `e1.sum() > 0.0` и `not np.array_equal(e1, e3)`. Исправлено на `((e1 == 0.0) | (e1 == C.FLASH_ENERGY_J)).all()`.
- **Сопутствующие исправления водного цикла и энергобаланса (`thermobox/climate.py`):**
  - `evaporate`: добавлено пополнение `state.q_vap += kg / dry_kg` (ранее испарённая вода списывалась из `water_available`, но не попадала в пар, из-за чего `precip_kg` оставался `0.0`).
  - `surface_energy_step`: `cond_latent_J` переведён на поклеточный расчёт `cond_kg * latent_heat_J_kg(state.T_air_K)` вместо `np.sum(cond_kg)` (ранее суммарная скрытая теплота конденсации всей сетки прибавлялась к каждой клетке).
- Убран `@pytest.mark.xfail`.

### 1.2 `test_fire_consumes_fuel_and_oxygen_and_releases_heat` (`thermobox/climate.py`, `tests/test_climate.py`)
- **Причина:** в `ignite_and_burn` вызывалось `fire_route(chem, fuel_cid, ox_name and state.index(ox_name))`. `state.index("O2")` возвращал индекс газового столбца (`2` в `['N2', 'CO2', 'O2', 'HF']`), а не `cid` диоксида кислорода в `chem` (`10`), поэтому `fire_route` возвращал `None` и горение не запускалось (`burn.sum() == 0`).
- **Исправление:** добавлен `_gas_name_to_cid(chem, ox_name)` для сопоставления имени газа с `cid` в `chem`; убран `@pytest.mark.xfail`.

### 1.3 Разнос химии и `Ecology.pollution_index` (`thermobox/chem.py`, `thermobox/ecology.py`)
- **Причина разноса:** `WorldSession.create(seed=1, size='small', agents=0)` создаёт `Chem(..., max_atoms=None)` и каждый тик запускает `Ecology._react_waste_formation`, вызывая `chem.candidate_reactions(..., join_trials=4)` на клетках с отходами и `overflow`. Каждый вызов `candidate_reactions`, `exchange_reactions` и `contact_routes` безусловно интернировал новые соединения, из-за чего за 720 тиков при `agents=0` `chem.n_compounds` вырос с `43` до `14 296` (и `eco.overflow` до `15 284` записей).
- **Причина `IndexError` в `pollution_index`:** `toxicity = np.zeros(self.chem.n_compounds)` индексировался `toxicity[cid]` без проверки границ `0 <= cid < n_c` и при росте `n_compounds` внутри цикла `properties()` или рассинхроне `waste_cid` падал с `IndexError`.
- **Исправление:**
  - В `Chem` добавлен `MAX_COMPOUNDS = 256` (по умолчанию `max_compounds=None` для автономного `Chem`, чтобы не ограничивать чистые химические тесты) и метод `_intern_candidate`, используемый в `candidate_reactions`, `exchange_reactions` и `contact_routes` (при достижении лимита новые графы не интернируются, используются только уже известные соединения).
  - В `Ecology.__init__` при `chem.max_compounds is None` выставляется `chem.max_compounds = chem.MAX_COMPOUNDS` (`256`).
  - В `Ecology.pollution_index` зафиксирован `n_c = int(self.chem.n_compounds)` и добавлена фильтрация `0 <= icid < n_c` и `self.waste_cid < n_c`.
- **Регрессионный тест:** `tests/test_chemistry_cap_regression.py` (`720` тиков с `agents=0`: `n_compounds` стабилизируется на `256` и не растёт между 200 и 720 тиками, `pollution_index()` конечен и не падает; выход `waste_cid` за границы не вызывает `IndexError`).

---

## 2. Демо климата (`scripts/climate_demo.py`, `preset='reference'`, `seed=1`, 100 тиков)

Команда и реальный вывод:
```text
PYTHONPATH=C:/Users/ninja/Desktop/Thermobox ./venv/Scripts/python.exe scripts/climate_demo.py
=== Climate Demo: preset='reference' seed=1 (32x32=1024 cells, 100 ticks) ===
Temperature (K): init=287.97, end=285.00, day1_min=286.93, day1_max=287.97, drift_100=-2.966 K, drift_last24=-0.427 K
Wind (m/s): CFL_cap=0.2778, median=0.2778, max=0.2778, at_CFL_cap=100.00%
Precipitation (mm/tick): mean_grid_sum=31.8050, max_cell=29.9956
Lightning: flashes=57, total_energy=5.700e+10 J, max_CAPE=4189.0 J/kg
Fire: burned_cells=0/516 land cells, burned_mass=0.000e+00 mol, heat=0.000e+00 J
```

Показатели за 100 тиков:
- **Молнии:** `57` вспышек, суммарная энергия `5.700e+10 J`, максимум CAPE `4189.0 J/kg`.
- **Пожары:** `0` сгоревших клеток и `0.0 mol` сгоревшей массы (при фоновой температуре `~285–288 K` и энергии активации `Ea/R = 43 057 K` фактор Аррениуса `exp(-Ea/(RT)) ~ 1e-66`, поэтому порог кинетического самоподдержания `>= 1.0 mol/тик` не достигается).
- **Дрейф температуры:** `-2.966 K` за 100 тиков (`287.97 K -> 285.00 K`), за последние 24 тика `-0.427 K`.

---

## 3. Почему реалистичная адвекция на этой сетке невозможна

- **Параметры сетки:** шаг по пространству `dx = 1000 м` (`1 км`), шаг по времени `dt = 3600 с` (`1 ч`).
- **Предел устойчивости Куранта–Фридрихса–Леви (CFL):** для явной противопотоковой схемы (`_flux_divergence`, `|u| * dt / dx <= 1`) максимально допустимая скорость ветра равна `dx / dt = 1000 / 3600 = 0.2778 м/с`.
- **Физическая реальность:** характерный синоптический и бризовый ветер в тропосфере составляет `5–15 м/с`, что соответствует числу Куранта `C = u * dt / dx = 18..54 >> 1`. Из-за этого при суточном градиенте температур практически все клетки упираются в потолок `0.2778 м/с` (`100.00%` в суточном демо; `~0.6%` на стационарной инсоляции при медиане `~0.08 м/с`).
- **Варианты:**
  1. **Субшаги (substepping)** по адвекции: `N = 20..50` подшагов на тик (`dt_sub = 72..180 с`) поднимают потолок до `5.5..13.9 м/с` пропорционально увеличению стоимости шага адвекции в `N` раз (либо полулагранжева схема).
  2. **Принять и задокументировать** (текущий выбор): 1 шаг/тик сохраняет точный баланс массы и низкую вычислительную стоимость, ограничивая горизонтальный перенос масштабом `<= 1 км/ч`.

---

## 4. Проверки (реальные запуски после финальных правок)

1. `tests/test_climate.py`: `23 passed in 3.74s` (0 failed, 0 xfailed).
2. `tests/test_chemistry_cap_regression.py`: `2 passed in 24.07s` (`720` тиков с `agents=0`, `n_compounds = 256` без роста после 200-го тика, `pollution_index` без падения).
3. `tests/test_climate.py tests/test_chem.py tests/test_ecology.py tests/test_ecology_formation_perf.py tests/test_barrier_bonds.py tests/test_canon_fast.py tests/test_producers.py tests/test_emergence.py`: `119 passed in 12.47s`.
