# W2 — Исправления симулятора и моста (владелец файлов: Argon-W2)

Сначала прочитай `docs/night_1114/TEAM_BRIEF.md` (принципы!) и `docs/night_1114/B_sim_bridge_audit.md` (аудит).

## Твои файлы (трогай ТОЛЬКО их)
`thermobox/sim.py`, `thermobox/layers.py`, `thermobox/godot_bridge.py`, `scripts/godot_server.py`,
`thermobox/genetics.py`, `thermobox/terrain.py`, `thermobox/world_geo.py`, `thermobox/ecology.py`, `thermobox/producers.py`,
`tests/test_godot_bridge*.py` (новые тесты). НЕ трогай `godot/**` (это W1/W3) и `thermobox/mechanisms.py` (W4).

## Задачи по приоритету (делай по порядку, каждая — отдельный пункт отчёта)
1. **Падение на первом рождении** (`sim.py:2364` → `layers.py:34`, `TypeError: object of type 'int' has no len()` при
   `flags="matter_effects,modifiers"`): `Layer.passable` и вызовы должны принимать скаляры и массивы. Регрессионный тест:
   WorldSession как в `scripts/godot_server.py`, 200 тиков с действиями игрока move/harvest — без исключений.
2. **Игрок управляет собой**: когда мир создаётся для живого клиента (`godot_server.py`/`WorldSession.create`),
   `player_autopilot=False`; RPC `autopilot` {on: bool} для явного переключения. Действие из клиента выполняется на
   ближайшем ходе игрока: по умолчанию `until_turn=True` (метаболизм за пропущенные тики платится как у всех).
3. **Сбор флоры = реальная масса**: `delta` op `harvest_flora` (`godot_bridge.py:814-822`) должен списывать массу
   из `sim.eco.bio` клетки (и состава продуцентов) и класть её в `inv` игрока через тот же путь, что `harvest`;
   сумма до/после по ledger сходится. `rock`-пропсы: масса и состав из минеральной части запаса клетки
   (`eco.stock`/MatterLayer); их добыча списывает запас. Если запас пуст — пропсов нет. Количество пропсов клетки
   выводится из реальных масс (а не эвристика `_chunk_prop_counts`): например число и размер растений = биомасса
   продуцентов клетки / масса одного растения, которая сама выводится из свойств (см. W4, но не жди его — сделай
   простую физическую формулу и оставь крючок).
4. **Суточный и сезонный ход освещённости**: инсоляция клетки = функция широты, времени суток (тик % ticks_per_day)
   и сезона (из параметров планеты: наклон оси, длина года — если их нет, вывести/добавить в генерацию планеты как
   физические параметры с записью в planet). Температура клетки отвечает через существующий баланс (без новых
   ручек). **За флагом конфигурации** (по умолчанию off для старых тестов/хэшей; godot_server включает).
   Продуценты используют мгновенную инсоляцию → ночью фотосинтез 0. Проверка: за 24 тика `insol` меняется, баланс
   массы/энергии в норме.
5. **Лёгкий `player`-ответ**: параметры `include_chunk` (default True) и `include_compounds` (default True), чтобы
   клиент мог брать облегчённый кадр; новый RPC `compounds` уже есть? — проверь; если нет, добавь.
6. **Новый RPC `cell_agents`** {cx, cy}: агенты клетки с id, позицией внутри клетки (детерминированная от id+тика
   точка, привязанная к их текущему действию: собирают → у ресурсов, торгуют → рядом друг с другом), действием,
   телом (масса кг), поколением, родителями. Нужен клиенту для показа живых агентов.
7. **`store`** = оставить массу в клетке через MatterLayer (`matter_deposit`), `explore` = замер свойств соседних клеток
   с ценой энергии (что ощущает агент — только измеримое). Если не успеваешь — пропусти с записью.

## Проверки (обязательны, приложи вывод в отчёт)
- До правок и после: быстрый набор тестов (bash: `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`):
  `venv/Scripts/python.exe -m pytest -q tests/test_pool_sensing.py tests/test_pool_thermodynamics.py tests/test_world_pool.py tests/test_chem_contact.py tests/test_ecology.py tests/test_sim.py tests/test_world_soil.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py`
  плюс все `tests/*godot*` и `tests/*bridge*`. Число падений после ≤ до. Хэши старых режимов не меняются (новое — за флагами).
- `venv/Scripts/python.exe -B docs/night_1114/B_rpc_timing.py --seed 1 --size small` проходит без падения.
- Прогон `scripts/observe.py --seed 1 --size small --ticks 400` — числа до/после (рождения, смерти, сделки, ledger).

## Отчёт
`docs/night_1114/W2_report.md`: по каждому пункту — что изменено (файл:строки), проверки, числа было/стало.
Дописывай прогресс после каждого пункта. Бюджет ~2 ч. НЕ делай git commit. НЕ вызывай delegate_task.
