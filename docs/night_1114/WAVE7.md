# WAVE 7 (07:40, дедлайн 11:00). Общие правила — `WAVE6.md` шапка + `WAVE5.md` «Общие правила» (дословно обязательны:
⛔ никакого хардкода/условностей, конструктивизм, только свои файлы, проверять запуском). Коммит `a2c4819`.

## W26 — растительность видна (Hydrogen). ТОЛЬКО ПРАВКИ КОДА + короткие проверки
Факт (лид измерил): `mechanisms_patch` в квадрате 1 км у агента отдаёт **161 продуцент** (`kind=producer`, `height_m` 7–10,
`crown_radius_m` 2.3–3.9, `stem_radius_m`, `branching`, `color_rgb` [0.68,0.62,0.87] из оптики, `pos_local`) и 412 минералов.
На скриншоте `docs/night_1114/L3_follow_head.png` (камера следования) видно ОДНО дерево; на `L3_close_head.png` — одно.
Камни (минералы) видны. `eco.bio` (1024×2) — биомасса продуцентов по клеткам, 867 из 1024 клеток > 0.
1. Найди в `godot/scripts/observer/ObserverMechanisms.gd` + `godot/scripts/MechanismRenderer.gd`, почему продуценты не
   рисуются (радиус запроса? фильтр по kind? масштаб? позиция по `pos_local` за пределами? MultiMesh-бакеты?). Почини так,
   чтобы все продуценты в радиусе камеры рисовались как механизм: ствол `stem_radius_m`×`height_m`, крона из `branching`
   ветвей/лепестков в `crown_radius_m`, цвет `color_rgb` (освещение сцены делает остальное).
2. С высоты (орбита) деревья не видны по отдельности — тинт рельефа по биомассе клетки: доля покрытия из `eco.bio`
   (масса/площадь клетки ÷ масса одного зрелого дерева × площадь кроны — вывод в комментарии), цвет — `color_rgb` продуцентов.
   Если моста для `bio` по клеткам нет — добавь поле в `overworld` RPC (`thermobox/godot_bridge.py`, только добавление поля).
3. Производительность: MultiMesh по бакетам, max_frame_ms < 16.
**Antigravity у тебя уводит долгие команды в фон и обрывает ход.** Поэтому: делай правки, проверяй только
`--headless --check-only --script res://<файл>` для каждого изменённого .gd (≈5 с) и, в конце, ОДИН запуск
`timeout 150 <godot console> --headless --path godot --script res://scripts/observer/ObserverSmoke.gd` (≈60 с).
Скриншоты снимет лид. Файлы: `godot/scripts/observer/ObserverMechanisms.gd`, `godot/scripts/MechanismRenderer.gd`,
`godot/scripts/observer/ObserverRelief.gd`, `godot/shaders/observer_terrain.gdshader`, `thermobox/godot_bridge.py` (только поле).
НЕ трогай `Observer.gd`, `ObserverHUD.gd`, `ui/**`, `menu/**`, `PlanetQuadtreeTerrain.gd`. Отчёт `docs/night_1114/W26_report.md`.

## W27 — скорость симуляции: реальные горячие места (DeepSeek)
W20 измерил (40 тиков после 120, seed 1, small, `matter_effects,modifiers,diurnal`): `world_matter.get_believed_properties`
24 %, `decide_energy` `__init__` 15 %, `choose_body` 27 % кум., `chem.properties` 55 000 вызовов (0.28 с). Кэш `chem` бесполезен
(chem.py уже кэширует). W16 пытался ускорить `get_believed_properties` — сломал бит-в-бит, откачено (см. `W16_report`/журнал).
Задача: ускорить эти места **бит-в-бит**. Проверка: `C:/Users/ninja/AppData/Local/Temp/eqrun.py` (150 тиков, печатает
`HASH <sha> alive births trades время`) — до правок записать хэш, после — должен совпасть; плюс ledger. Замер тиков/с на 300
тиках до/после. Если не совпало — откатить правку. Файлы: `thermobox/world_matter.py`, `thermobox/decide_energy.py`,
`thermobox/chem.py` (только кэш свойств без изменения значений). НЕ трогать `sim.py`, `godot_bridge.py` (W26), `godot/**`.
Тесты до/после: `venv/Scripts/python.exe -m pytest -q tests/test_sim.py tests/test_ledger.py tests/test_world_matter.py tests/test_humane.py tests/test_climate_sim.py`.
Python: `unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox`. Foreground, timeout ≤ 270.
Не смотри много картинок (лимит 20 изображений на сессию). Отчёт `docs/night_1114/W27_report.md`.
