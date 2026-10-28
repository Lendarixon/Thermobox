<!-- v3: corrected by muse-spark after fact-check; verify again -->
# Агенты-программы (эксперимент)

## Что это
Эксперимент по эволюции программ-агентов в игрушечном физическом мире. Идея: агенты исполняют наследуемые программы (`np.int16` массивы `[L, 4]`, L<=32) из примитивов, мутации/кроссовер применяются к инструкциям, отбор происходит только по энергии/выживанию. Модули: `thermobox/programs/vm.py` (интерпретатор), `thermobox/programs/evolve.py` (генетические операторы), `thermobox/programs/seeds.py` (зачаточные стратегии), `thermobox/programs/metrics.py` (метрики популяции), `scripts/program_toy_world.py` (симуляция), `thermobox/programs/cognition.py` (когнитивные ограничения). Мир: 32x32 toroidal grid, 4 regenerating Gaussian food patches. Условия симуляции: (a) случайные программы без `MOVE_GRAD`, (b) seeded repertoire, (c) случайные с `MOVE_GRAD`.

## Что работает (с доказательствами)
ИЗМЕРЕНО:
- Выживаемость >20 поколений: подтверждено для всех 9 комбинаций (A1..A3, B1..B3, C1..C3) в таблице отчета (стр. 2, столбец Persisted > 20 Gens).
- Финальная популяция: 150 агентов для всех сценариев (стр. 2, столбец Final Pop).
- Доля агентов с инструкцией EAT в финальных программах: 100.0% или 99.3% (стр. 2, столбец Final EAT Share).
- Средняя энергия агентов на 20-м поколении: измерена для каждого сценария (от 106.0 до 145.4, стр. 2, столбец Mean Energy (Gen 20)).
- Декомпиляция топ-программ: хэши предоставлены для 9 доминантных программ (стр. 2, столбец Top Program Hash). Декомпиляции приведены только для 6 программ (A1-A3, B1-B3, стр. 3 :61-:178), C1-C3 отсутствуют.
- Кривые выживания: зафиксированы первые 10 поколений для A1: `[66, 150, 150, 150, 150, 150, 150, 150, 150, 150...]` (стр. 3 :58). B1 полна: `[29, 150, 150, 150, 150, 150, 150, 150, 150, 150...]` (`07_programs.sources.txt:129`). Только C1 (Seed 1) в источниках обрывается на 10 поколении (`[60, 150,` на стр. 3 :200).

## Что не работает или не проверено и почему
ГИПОТЕЗА/НЕ ПРОВЕРЕНО:
- Интеграция: чистые модули без интеграции в `Sim` (по карточкам NO sim integration yet), но V5 toy world интегрирует VM+evolve (move, take/eat/rest, death/repro) плюс полный отчёт; интеграция программ в основной `Sim` не сделана.
- Кривая выживания Condition C Seed 1: данные обрываются на 10 поколении (`[60, 150,`), полный набор за 20 поколений не указан в источниках.
- Когнитивные ограничения: модуль `thermobox/programs/cognition.py` описан в V6, но измерения `budget`, `sensor_noise`, `corruption_p` в эксперименте не приведены; результаты тестов `tests/test_programs_cognition.py` не указаны в отчете.
- Причина эволюции `foraging`: в отчете упоминается пример вердикта 'foraging emerged only with gradient sensor', но конкретные данные, доказывающие это для всех условий, не приведены; выживание зафиксировано, механизм не измерен.
- Взаимодействие `SEIZE`/`COMBINE`: инструкции доступны в контракте (`vm.py`), но не доминируют в финальных программах; совместное поведение не квантифицировано.

## План против факта
Факт: все 9 условий выжили >20 поколений, популяция 150, доля агентов с EAT ~100%.
Пробел: не указано в источниках. Требуется проверка стабильности при изменении скорости регенерации пищи и добавлении метрик конкуренции за ресурсы. Требуется завершить данные Condition C Seed 1.

## Что делать дальше
- Завершить и записать кривые выживания для Condition C (данные обрываются на 10 поколении).
- Запустить тесты `tests/test_programs_cognition.py` и применить `cognitive_limits` в `program_toy_world.py`.
- Добавить в `metrics.py` подсчет доли инструкций `SEIZE`, `COMBINE`, `EMIT` в финальных хэшах.
- Проверить воспроизводимость хэшей `90f45fe7219f9421`, `5ac5ab740d61082a`, `6534363e06c32a02` при смене seed 2/3.

## Как проверить (команды/файлы из источников)
- Запуск: `python scripts/program_toy_world.py` (venv: `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe`, env: `PYTHONPATH=repo root`, `NUMBA_CACHE_DIR=repo .numba_cache`).
- Источники данных: `reports/program_toy_<date>.md`, таблица в разделе 2, декомпиляции в разделах 3(A..C).
- Код: `thermobox/programs/vm.py`, `thermobox/programs/evolve.py`, `thermobox/programs/seeds.py`, `thermobox/programs/metrics.py`, `thermobox/programs/cognition.py`, `scripts/program_toy_world.py`.
- Тесты: `tests/test_programs_vm.py`, `tests/test_programs_evolve.py`, `tests/test_programs_seeds.py`, `tests/test_programs_metrics.py`, `tests/test_programs_toy.py`, `tests/test_programs_cognition.py`.
- Верификация: `python -m pytest tests/`, проверка хэшей через `program_hash` в `evolve.py`, сверка декомпиляций через `decompile(program)`.
