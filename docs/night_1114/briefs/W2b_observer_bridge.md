# W2b — Мост для наблюдателя + физика вместо условностей (Hydrogen-W2b)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ НИКАКОГО ХАРДКОДА), `docs/night_1114/PLAN_WAVES.md`,
`docs/night_1114/B_sim_bridge_audit.md`, `docs/night_1114/W4_report.md` (API `thermobox/mechanisms.py`).
Падение на первом рождении УЖЕ исправлено (коммит, `layers.py`). Игра сейчас — режим наблюдателя (без игрока).
Клиент-наблюдатель параллельно пишет W5 (Godot); ему нужны RPC ниже.

## Твои файлы
`thermobox/godot_bridge.py`, `scripts/godot_server.py`, `thermobox/sim.py`, `thermobox/terrain.py`, `thermobox/world_geo.py`,
`thermobox/ecology.py`, `thermobox/producers.py`, `thermobox/planet_gen.py`, новые `tests/test_observer_bridge.py`.
НЕ трогать: `godot/**`, `thermobox/mechanisms.py`, `thermobox/blocks.py`, `thermobox/presets.py`, `scripts/world_sweep.py`.

## Задачи по порядку
1. RPC `agents_all` → `{tick, agents:[{id, cx, cy, x_m, z_m, act, target_cx, target_cy, mass_kg, gen, parents:[..],
   energy_frac, limiting, shape}]}` — все живые агенты. `x_m,z_m` — мировые метры (клетка cx занимает cx*1000..+1000),
   детерминированная точка внутри клетки от (id, tick), смещённая к цели действия (собирает → к ресурсу; обмен → к партнёру;
   идёт → к краю в сторону цели). `shape` = `mechanisms.body_shape(...)` (кэшировать по id и обновлять, когда масса
   меняется > 5%). Быстро: < 10 мс на 1000 агентов (numpy).
2. RPC `events_since` {tick} → события хроники с тика: рождения (родители), смерти (причина из сима), обмены (кто, что,
   сколько), новые рекорды поколений; каждому — cx, cy, x_m, z_m.
3. RPC `mechanisms_patch` {x0_m, z0_m, size_m} → `{producers:[...], minerals:[...]}` для квадрата в мировых метрах через
   `mechanisms.producer_individuals` / `mineral_pieces` (не меняя mechanisms.py): масса в патче = биомасса продуцентов
   клетки (кг, из `sim.eco.bio`) × доля площади; минералы — из минеральной части запаса клетки; состав и свойства — из
   химии сима; освещённость — из инсоляции клетки; гравитация — из параметров планеты (если её нет — вывести из массы/
   радиуса планеты, если есть; иначе честно g=9.81 с пометкой «данных нет» в отчёте). Сид патча от
   (world_seed, cx, cy, floor(x0), floor(z0)); у записей стабильный `id`, `x_m,z_m`, `label_en/label_ru/why`.
   Тест: плитки 62.5 м по клетке суммарно = биомасса клетки (отн. 1e-9).
4. `godot_server.py --no-player` работает целиком: step, overworld, agents_all, events_since, mechanisms_patch, agent,
   save/load. Тест `tests/test_observer_bridge.py` (200 тиков, все RPC, без исключений, ledger в норме).
5. Сутки и сезоны: инсоляция клетки = f(широта, час суток = тик % ticks_per_day, сезон из наклона оси `tilt_deg` и
   длины года), за флагом конфигурации (off по умолчанию для старых хэшей; `godot_server` включает). Продуценты
   читают мгновенную инсоляцию (ночью фотосинтез 0). Если длины суток/года нет в planet_gen — добавь как физические
   параметры планеты (сэмплирование с источником, как остальные PARAM_DOCS). В `overworld`/`status` отдать
   `hour`, `day`, `season_phase`, `sun_dir` (вектор на звезду для освещения клиента).
6. Шероховатость/цена движения (`terrain.py:341-365` `biome_cost_map` — таблица по биому = условность): вывести из
   непрерывных величин (уклон, доля жидкости, плотность биомассы), с выводом в docstring; старое поведение — за флагом,
   если тесты пинят хэши.
7. Каждую новую константу перечисли в отчёте с физическим источником.

## Проверки
bash: `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`;
быстрый набор до/после: `venv/Scripts/python.exe -m pytest -q tests/test_pool_sensing.py tests/test_pool_thermodynamics.py tests/test_world_pool.py tests/test_chem_contact.py tests/test_ecology.py tests/test_sim.py tests/test_world_soil.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py tests/test_mechanisms.py tests/test_observer_bridge.py` (падений после ≤ до);
замер RPC (`docs/night_1114/B_rpc_timing.py` дополни новыми RPC).

Отчёт `docs/night_1114/W2b_report.md`, дописывай после КАЖДОГО пункта. Бюджет ~2 ч. НЕ git commit. НЕ delegate_task.
