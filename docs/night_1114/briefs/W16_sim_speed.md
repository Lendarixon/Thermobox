# W16 — Скорость симуляции без изменения результатов (DeepSeek-W16)

Сначала: `docs/night_1114/TEAM_BRIEF.md`, `docs/night_1114/B_sim_bridge_audit.md` (замеры), `docs/START_HERE.md` §7 (как проверять
воркеров: хэши, тесты), `PERF_NOTES.md`, `OPT_NOTES.md`.

Проблема: наблюдатель хочет скорость 64× (64 тика за ~2 с), а `step 100` = 14 с (~7 тиков/с) на мире `small` при флагах
`scripts/godot_server.py` (+ `diurnal`). Цель: ≥ 30 тиков/с на `small`, результат **бит-в-бит** тот же (тот же сид → тот же
`world_hash`/ledger/население на 300-м тике).

## Что сделать
1. Профиль: `cProfile` на 100 тиках (WorldSession как в godot_server, `with_player=False`) → топ-30 функций по cumtime,
   в `docs/night_1114/W16_profile_before.txt`.
2. Оптимизировать горячие места **только в своих файлах**: numba/векторизация/кэш, без изменения порядка операций и RNG.
   Сравнение: скрипт `scripts/perf_equal.py` — два прогона (старый код из `git stash`/копии vs новый) по 300 тиков,
   сравнить: живые, рождения, смерти, сделки, ledger, хэш массивов `sim.a` (все поля) — должно совпадать точно.
   Если совпадение нельзя сохранить — НЕ применять оптимизацию.
3. Результат: тиков/с до/после на `small`, профиль после (`W16_profile_after.txt`).

## Файлы
Твои: `thermobox/body_batch.py`, `thermobox/ecology.py`, `thermobox/market.py`, `thermobox/producers.py`, `thermobox/knowledge.py`,
`thermobox/body_fast.py` (если есть), `thermobox/body_observe.py` (если есть), новые `scripts/perf_equal.py`, `docs/night_1114/W16_*`.
НЕ трогай `thermobox/sim.py`, `decide_energy.py`, `genetics.py`, `godot_bridge.py` (их сейчас правит W13) — если горячее место
там, опиши в отчёте предложение (файл:строка, что сделать, ожидаемый выигрыш).
bash `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`; numba-кэш в `.numba_cache`.
Тесты до/после: `venv/Scripts/python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_ledger.py tests/test_observer_bridge.py`.
Команды в основном режиме ≤ 280 с. Без GPU.
Отчёт `docs/night_1114/W16_report.md`. Бюджет ~1.5 ч. НЕ git commit. НЕ delegate_task.
