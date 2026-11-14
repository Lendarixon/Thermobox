# WAVE 10 — маленькие задачи для Hydrogen (09:30, дедлайн 11:00)
Правила — блок «Правила для всех» в `docs/night_1114/WAVE9.md` (обязательны дословно: ⛔ никакого хардкода, только
короткие команды ≤ 40 с, только свои файлы, отчёт `docs/night_1114/<ID>_report.md`, не коммитить).

## H6 — молния поджигает (`thermobox/climate.py`, только функция `ignite_and_burn` и импорт; `tests/test_climate.py` — новый тест)
Модуль `thermobox/fire.py` готов (H2): `parcel_ignition(E_flash_J, fuel_mol_cell, T_air_K, Ea_J_mol, dH_J_mol, cp_fuel_J_molK, dt_s)`
→ `T_p_K, n_p_mol, burned_mol, heat_J, self_sustaining`; `cp_from_atoms(n)`. Встрой в `climate.ignite_and_burn`: для клеток,
где `state.flash_energy_J > 0` и есть топливо и окислитель, — `parcel_ignition` с `Ea`, `dH` из `route` (`fire_route`),
cp — `cp_from_atoms(число атомов молекулы топлива)` (`chem.graph(fuel_cid)` → атомы). Сгоревшее в этих клетках =
`burned_mol` (≤ наличного O2 по стехиометрии), тепло = `heat_J`; продукты и O2 — тем же кодом, что сейчас. Если
`self_sustaining` — клетка продолжает гореть на следующих тиках (используй существующее `state.fire > 0` как признак
горения, но скорость тогда — при `T_p`: добавь поле `state.fire_T_K` (нули) в `ClimateState`, проверь `from_planet` и
сериализацию, если она есть). Если нет — гаснет. Остальная логика не меняется.
Тест: синтетическое состояние (как в существующих тестах огня), вспышка 1e9 J в клетке с топливом и O2 при 285 K → `burn > 0`
в этой клетке и 0 в остальных; без O2 → 0. Проверка: `timeout 40 venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_fire.py`.

## H8 — выдуманные цвета/числа в рендере наблюдателя (`godot/scripts/MechanismRenderer.gd`, `godot/scripts/observer/ObserverAgents.gd`, `godot/scripts/observer/ObserverMechanisms.gd`)
Найди литеральные цвета и «магические» числа, которые выдают себя за данные: например `trunk_col = Color(0.80,0.76,0.70)`,
`_record_color` фолбэк `Color(0.5,0.6,0.5)` / `[0.5,0.6,0.5]` (зеленоватый — земная подстановка), `Color(0.55,0.6,0.55)`, цвет
тела агента по умолчанию, пропорции кроны/ствола, не взятые из записи механизма. Для каждого: если в записи моста есть поле
(`color_rgb`, `stem_radius_m`, `crown_radius_m`, `branching`, `height_m`, `mass_kg`, `shape`) — бери оттуда; если данных нет —
нейтральный серый `Color(0.5,0.5,0.5)` и комментарий «нет данных», без зелёного. Чисто геометрические параметры
сетки (число граней, LOD-дистанции, размер маркера на экране) — это не физика, их не трогай. Таблица «было → стало» в отчёте.
Проверка: `--check-only` всех трёх файлов. Отчёт `H8_report.md`.
