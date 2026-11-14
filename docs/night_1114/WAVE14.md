# WAVE 14 (10:03, дедлайн 11:00 — сдать до 10:35). Правила — `docs/night_1114/WAVE9.md` «Правила для всех».

## H20 — береговая линия рендера из данных сима (`godot/scripts/observer/ObserverRelief.gd`, `godot/scripts/TerrainField.gd`)
`ObserverRelief.height_m` (~строка 168): `const SEA_LEVEL_ELEV: float = 0.35` — уровень моря зашит, а сим решает «вода/суша»
флагом `terrain.water` (overworld). Итог: прибрежные клетки суши, где живут агенты, рисуются под водой
(`docs/night_1114/L12_close.png` до правки лида). Выведи уровень моря из данных: порог elevation, который разделяет клетки
`water=true` и `water=false` (например середина между max elevation воды и min elevation суши; если классы перекрываются —
порог, минимизирующий число неверно классифицированных клеток; объясни в комментарии). Посчитай в `TerrainField.set_from_overworld`
(там есть массивы elevation и water), сохрани как `sea_level_elev`, используй в `height_m` вместо 0.35. Проверь все места,
где ещё встречается 0.35 как уровень моря (`grep -rn "0.35" godot/scripts/observer godot/scripts/TerrainField.gd godot/shaders`).
Проверка: `--check-only` обоих файлов; ОДИН `timeout 150 <godot> --headless --path godot --script res://scripts/observer/ObserverSmoke.gd`
(в выводе `on_water=` — число агентов, стоящих на воде; до правки было 1–2; после должно быть 0 или меньше). Отчёт `H20_report.md`.

## H21 — облачная вода в климате (`thermobox/climate.py`, функция `condense` и состояние; `tests/test_climate.py`)
Сейчас конденсат сразу выпадает осадками, `q_cloud` всегда 0 → облаков нет. Сделай: конденсат идёт в облачную воду
`state.q_cloud` (кг на клетку или кг/м² — как в overlay), осадки — автоконверсия Кесслера (Kessler 1969):
rate = k·max(0, q_c − q_c0), k = 1e-3 с⁻¹, q_c0 = 0.5 г/кг воздуха (константы из Kessler 1969, указать в комментарии).
Масса воды сохраняется: пар ↔ облако ↔ осадки. Облачная вода переносится ветром как газ (если адвекция газов — общая функция,
добавь q_cloud в перенос). Тест: сохранение массы воды за шаг; при пересыщении q_cloud > 0; без пересыщения облака
испаряются обратно в пар (испарение облака при недонасыщении — тот же Клаузиус–Клапейрон). Проверка:
`timeout 40 venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_fire.py tests/test_climate_sim.py`
(climate_sim ≈ 15 с). Демо запустит лид. Отчёт `H21_report.md`.
