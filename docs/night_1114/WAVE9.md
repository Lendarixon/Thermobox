# WAVE 9 — маленькие задачи для Hydrogen (09:00, дедлайн 11:00)
Правила для всех (обязательны):
- ⛔ **НИКАКОГО ХАРДКОДА И УСЛОВНОСТЕЙ.** Ни таблиц «тип → свойство», ни палитр по названию, ни земных подстановок вроде
  `if formula == "H2O"`, ни подобранных коэффициентов. Каждая константа — физическая (CODATA/справочник), источник в комментарии.
  Всё выводится из данных симулятора.
- **Только короткие команды (≤ 40 с), только в foreground.** Antigravity обрывает ход на долгих: запустил долгое — работа
  потеряна. Длинные прогоны, демо и скриншоты делает лид.
- Трогай **только** файлы своей задачи: параллельно работают ещё три Hydrogen.
- Не коммитить, не delegate_task. В конце — отчёт `docs/night_1114/<ID>_report.md`: что изменил (файл:строки), что
  проверил (команда + вывод), что осталось.
- Python: `cd /c/Users/ninja/Desktop/Thermobox && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox; venv/Scripts/python.exe ...`
- Godot: `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe`;
  проверка .gd: `timeout 30 <godot> --headless --path godot --check-only --script res://<путь>`.

## H1 — ветер упирается в предел CFL (`thermobox/climate.py`, функция `update_wind` и её константы)
`scripts/climate_demo.py` показывает: медиана ветра = предел 0.2778 м/с, на пределе 100 % клеток. Значит, равновесная
скорость `speed_eq = sqrt(|a|·Z_REF/C_H)` огромна, то есть огромно ускорение от градиента давления `a`. Найди причину.
Подозрения: `p_weight` (вес столба) отличается между клетками из-за разной массы газа (суша/вода? рельеф?), и разница в
десятки Па на 1 км даёт м/с²; или `rho` занижена (`column_height_m`). Напиши короткий скрипт-диагностику (≤ 20 с: `from_planet` +
пара `step_climate` на эталонном мире, как в `scripts/climate_demo.py`), напечатай перцентили `|dp/dx|`, `rho`, `|a|`,
`speed_eq`. Исправь физику: например, градиент давления должен быть от **приземного давления на одном уровне** (гидростатика:
давление столба над рельефом — правильный вклад, разница по весу из-за переноса — тоже, но проверь единицы и порядок).
Подшаги, снимающие предел, **не делать** (W32 так сделал — климат замедлился в сотни раз и был отклонён).
Критерий: `venv/Scripts/python.exe -m pytest -q tests/test_climate.py` зелёный (≈4 с); твой скрипт: доля клеток на пределе
< 20 %, медиана ветра — порядок м/с в пределе (не больше предела). Числа в отчёте `H1_report.md`.

## H2 — поджог молнией: новый модуль `thermobox/fire.py` + `tests/test_fire.py` (НЕ трогай `climate.py`)
Чистые функции, лид встроит в `climate.ignite_and_burn`:
- `parcel_ignition(E_flash_J, fuel_mol_cell, T_air_K, Ea_J_mol, dH_J_mol, cp_fuel_J_molK, dt_s) -> dict(T_p_K, n_p_mol, burned_mol, heat_J, self_sustaining: bool)`.
  Энергия вспышки нагревает порцию n_p топлива от T_air до T_p. T_p — температура, при которой скорость
  `k(T) = (k_B T/h)·exp(−Ea/RT)` (Эйринг, константы CODATA) сжигает за dt хотя бы 1 моль порции: n_p·k(T_p)·dt ≥ 1.
  n_p = E_flash / (cp·(T_p − T_air)). Реши совместно (монотонно → бисекция по T). n_p ≤ fuel_mol_cell; если топлива не хватает —
  нагреть всё. burned = min(n_p, n_p·k(T_p)·dt). heat = −dH·burned. self_sustaining = heat ≥ cp·(T_p − T_air)·n_p (тепла
  горения хватает поджечь следующую такую же порцию).
- `cp_from_atoms(n_atoms_per_molecule) = 3·R·n` (закон Дюлонга–Пти, источник).
- Тесты: энергия сохраняется (нагрев порции ≤ E_flash); при Ea огромном — ничего не горит; без топлива — ничего;
  монотонность (больше энергии → не меньше сгоревшего); детерминизм. Число для эталона в отчёте `H2_report.md`:
  E_flash = 1e9 J, Ea/R = 43 057 K, dH ≈ −1e6 J/mol, cp = 3R·9, T_air = 285 K, fuel = 1e6 моль → T_p, n_p, burned, self_sustaining.

## H3 — цвет поверхности из данных (`godot/scripts/observer/ObserverRelief.gd` `surface_color`; `godot/scripts/TerrainField.gd` `surface_color`)
Аудит E, пункт A35: в `TerrainField.surface_color` земная палитра (`arid_col`, `moist_soil`, `rock_col`, `sand_col`,
`bio_col (0.24,0.52,0.28)`, `frost_col`) и ручные рампы (`bio/18.0`, `(slope-0.18)*2.2`, `(273.15-temp)/35`, `(temp-325)/90`).
Проверь `ObserverRelief.surface_color` на то же. Замени, опираясь на данные, которые наблюдатель **уже** получает (прочитай,
что лежит в overworld/cell данных: `Observer.gd`, `ObserverRelief.gd` — минеральный цвет клетки `set_cell_mineral_color` (из
`mineral_pieces` `color_rgb`), цвет продуцентов (`color_rgb` из оптики), биомасса `bio` (W26), температура, точка
замерзания растворителя `solvent` (если в overworld есть `planet`/`solvent` с `melt_K` — найди)). Смешение — по долям покрытия
(биомасса → доля кроны, как сделал W26), иней — по T < T_melt растворителя, цвет льда — из оптики растворителя, если есть; если
нет — цвет минерала, без выдуманного белого. 273.15 нельзя: точка плавления растворителя этого мира.
Не трогай `Observer.gd`, `ObserverAgents.gd`, `ui/**`. Проверка: `--check-only` для обоих файлов. Отчёт `H3_report.md`.

## H4 — условности в мосте (`thermobox/godot_bridge.py`, только перечисленные места) + `tests/test_godot_bridge.py`
Аудит `docs/night_1114/E_hardcode_audit.md`: A59 (`e_goal = int(0.9*cap)` — цель «90 % ёмкости» → удалить вместе с
выдуманными objectives, если наблюдатель их не читает: проверь `grep -rn objectives godot/scripts/observer godot/scripts/ui`),
B20 (`_compound_melt_K`: `if formula == "H2O": return 273.15` + выдуманная формула → `materials.material_properties(...)['melt_K']`
из `thermobox/materials.py`, W12), B21 (`_compound_color`: `if formula == "H2O"` → удалить особый случай, цвет из
`optics` если там есть функция цвета соединения — найди `compound_rgb`), B22 (`_ELEM_NATURAL_RGB` таблица по символу → цвет из
`optics.compound_rgb`/оптических свойств; если вывести нельзя — удалить и использовать нейтральный серый с пометкой «нет
оптических данных»), B27 (`liquid` default 0.3 → без подстановки), B30 (`base_T = 288.15` → `planet` T из overworld или None).
Номера строк в аудите могли сдвинуться — ищи по тексту. Проверка: `venv/Scripts/python.exe -m pytest -q tests/test_godot_bridge.py tests/test_observer_bridge.py -x` (≈40 с — запусти с `timeout 60`;
если оборвётся — ничего страшного, лид перепроверит). Отчёт `H4_report.md`.
