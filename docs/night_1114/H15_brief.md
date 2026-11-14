# H15 — климат быстрее (Hydrogen). Правила — `docs/night_1114/WAVE9.md` «Правила для всех» (обязательны).
С климатом симуляция идёт в ~3 раза медленнее (17,1 → 5,3 тика/с на small), поэтому климат выключен по умолчанию.
Файл: только `thermobox/climate.py`. Отчёт `docs/night_1114/H15_report.md`.
1. Короткий профиль (≤ 20 с): `from_planet` для эталонного мира (как в `scripts/climate_demo.py`), 30 вызовов `step_climate`
   под `cProfile`, топ-15 по tottime → в отчёт.
2. Ускорь горячие места **без изменения результата**: сохрани состояние после 30 шагов до правки (`np.savez` всех массивов
   `ClimateState` в `C:/Users/ninja/AppData/Local/Temp/clim_before.npz`), после правки сравни (`np.array_equal` или
   `np.allclose(rtol=0, atol=0)` — точное совпадение). Типичные места: Python-циклы по клеткам/видам газа → numpy; повторные
   вычисления одного и того же за шаг (`_neighbor_sum`, `total_mol`, `surface_pressure_Pa`, `fire_route`/`_gas_name_to_cid`
   кэш по (id(chem), cid)); `chem.graph` в цикле. Если точное совпадение невозможно для правки — не применяй её.
3. Цель — `step_climate` ≥ 2× быстрее. Время до/после — в отчёт.
Проверка: `timeout 40 venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_fire.py`.
