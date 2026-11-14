# W9 — Блочные действия в симуляторе (DeepSeek-W9)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ НИКАКОГО ХАРДКОДА), `docs/night_1114/W8_report.md` (модуль `thermobox/blocks.py`,
результаты игрушки, ТОЧНЫЙ план интеграции), `docs/ENGINE_HANDOFF.md` §12–13.

## Задача
Встроить блоки в `Sim` за флагом `WorldConfig.blocks` (по умолчанию False — старые хэши/тесты не меняются).
1. Интеграция по плану W8 (contracts.py флаг; sim.py точка выбора действия; теплопотери с учётом построек).
2. **Цена EVAL** — не выдуманная надбавка `_EVAL_COST_FRAC = 0.25`, а физическая: энергия на решение = доля
   базального метаболизма, приходящаяся на нервную ткань (у человека мозг ~20% BMR — Raichle & Gusnard 2002, PNAS 99:10237),
   × время решения (тик). Если в теле агента нет данных о нервной ткани — вывести из массы тела по аллометрии (источник).
   Убери/обоснуй КАЖДУЮ константу blocks.py, помеченную в W8_report как эвристика.
3. Наследование программ при рождении (`_body_births`): программа ребёнка = кроссовер/мутация родительских (см. blocks.py).
4. Журнал программ: `sim.block_stats` — частоты программ/подпоследовательностей по поколениям; RPC в мосте НЕ делай
   (мост правит другой), а положи данные так, чтобы их можно было отдать одной строкой.
5. Прогон: `small`, seed 1, флаги как в `scripts/godot_server.py` + blocks, 600 тиков кусками (каждый запуск ≤ 280 с,
   сохраняй чекпоинт `sim.save`/`Sim.load` между кусками), сравнить с прогоном без блоков: живые, рождения, поколения,
   сделки, ledger. Записать, появились ли новые последовательности (конкретные примеры), RELEASE-скопления, перенос
   горячей массы. Честно, без подгонки.

## Твои файлы
`thermobox/sim.py`, `thermobox/contracts.py`, `thermobox/decide_energy.py`, `thermobox/blocks.py`, `tests/test_blocks.py`,
новый `tests/test_blocks_sim.py`, `scripts/blocks_run.py`. НЕ трогать: `thermobox/godot_bridge.py`, `planet_gen.py`, `chem.py`,
`mechanisms.py`, `materials.py`, `optics.py` (их правит W12), `godot/**`.

## Проверки
bash `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`;
`venv/Scripts/python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py tests/test_observer_bridge.py tests/test_blocks.py tests/test_blocks_sim.py tests/test_godot_bridge.py`
(до правок все зелёные; после — тоже). Каждая команда в основном режиме, таймаут ≤ 280 с.
Отчёт `docs/night_1114/W9_report.md`, дописывай по ходу. Бюджет ~2 ч. НЕ git commit. НЕ delegate_task.
