<!-- v4: corrected by muse-spark after second fact-check; verify again -->
# Физика-первой (физический режим)

## Что это
Физический режим (PhysicsLayer) — модуль, заменяющий именованные константы на свойства материи, энергии и температуры. Целевая модель v2 за `cfg.physics=True` требует элементы с физическими трендами, термодинамику (dG=dH-T*dS, Arrhenius), производные свойства соединений, агентов из материи, размножение через перенос материи, смерть через распад тела. [ЗАЯВЛЕНИЕ РАБОТНИКА] По умолчанию выключен до прохождения gates. [ИЗМЕРЕНО] Прогоны: 1500 тиков, 1000 начальных агентов, 48x48 клеток, сиды 1 и 2.

## Что работает (с доказательствами)
[ИЗМЕРЕНО] Прогоны "Final" (1500 тиков, сиды 1 и 2): живых 2000/2000, рождений 9864/9612, дрейф массы -1.28e-6 / -9.08e-7, энергетическая ошибка/солнце <1.73e-9, тепловая невязка/макс(солнце, излучение) <1.86e-9, T_mean 0.998665 / 0.998391, термические смерти 11.02% / 11.39%. Оба final-прогона прошли все acceptance thresholds. Поле T: 0.881..1.085 (с1), 0.874..1.092 (с2). Топливо: 47.82 / 50.53. Масса тела: 144.07 / 145.82. Файлы: `reports/physics_tuning/acceptance.json`, `reports/physics_tuning/final_s1/{metrics.csv,report.md}`, `reports/physics_tuning/final_s2/{metrics.csv,report.md}`, `logs/phys_final_s1.log`, `logs/phys_final_s2.log`. Exit code 0.
[ИЗМЕРЕНО] Время выполнения: 492.1 с (с1) и 488.9 с (с2). Скорость: 3.05 и 3.07 тик/с. [ГИПОТЕЗА] Длительнее 1-2 мин, но claim производительности не заявлен.
[ИЗМЕРЕНО] Рождения в окне 1251..1500: 1685 (с1) и 1662 (с2). Вместимость достигнута к t250. Абсолютные остатки массы: -11.186 / -7.670 против ~8.72M / ~8.44M общего. Солнечный импорт: 13,824,000. [ИЗМЕРЕНО] Float32 остатки отчитаны, не исправлены. [ИЗМЕРЕНО] Невязка тепла в середине прогона была ~1700, финальная -0.017/-0.026.
[НЕ ПРИНЯТО] Вердикт: NOT ACCEPTED for physics-first release. Runtime acceptance blocked. Не заявлены: No passing tests, 60-tick hash, long-run closure measurement, or viable physics simulation.

## Что не работает или не проверено и почему
[ИЗМЕРЕНО] Pytest: интерпретатор `venv\Scripts\python.exe` с `PYTHONPATH`, UTF-8, `NUMBA_CACHE_DIR`. Остановка до коллекции: `exit 103` (`No Python at ...Python312\python.exe`), собрано 0, выполнено 0, passed unknown, failed unknown, 20 файлов в манифесте. Syntax/import validation likewise unexecuted. [ИЗМЕРЕНО] Базовый путь тоже дал access denied в этой среде; это не evidence отсутствия Python у пользователя. [ИЗМЕРЕНО] Все исправленные модули не выполнены, pending test gate.
[ИЗМЕРЕНО] Before-run: 2482 toxin deaths, 387 thermal, 75 wear. Ранняя версия дала extinction, 0 рождений, ~58% thermal deaths, T_mean ~0.74, нерегистрируемые 188,563 единицы материи, энергетическая ошибка -110,555. Текущий before-run всё равно fails viability преимущественно через toxic exposure; baseline без физики для сравнения: 1530 alive, 2612 births.
[ИЗМЕРЕНО] Элементы: 10 на сид (8..16), свойства соединений через MLP, только `energy_yield` из formation energy; toxicity, hardness, density — имена на случайных выходах. Arrhenius корректен по знакам (растёт с T, падает с Ea). Ограничены только: reduced kB=1 и sigma=1, энтропия-прокси по числу частиц, radiation capped (не точный интегратор). Температура поле есть, но conduction ограничен, теплоёмкость ручная. Лимит элементов 16 вместо 32.
- [ИЗМЕРЕНО] Тело/комфорт: mean body T 1.00633/1.00498 против T_opt 1.02867/1.02865, T_width 0.36365/0.35903 — viable thermal environment, но комфорт не гарантирован.
- [ИЗМЕРЕНО] Scope: без survival floor, thermostat, synthetic food, free newborn matter, residual-as-work correction, seed-specific rule; без изменений `sim.py`, `layers.py`, `chem.py`.
[ГИПОТЕЗА] First candidates сохранили failed heat-closure (-5694/-5458) для выявления omitted inventory-mineralization heat и отсутствия mineral-assembly cost/body metabolic heating.

## План против факта
[ИЗМЕРЕНО] План v2: точный интегратор T^4, энтропия от концентрации/давления, физическое kB, автоматическая теплоёмкость, тесты >1500 тиков, лимит 32. Факт: энтропия — прокси, kB=1, sigma=1, излучение ограничено, теплоёмкость ручная, тесты 0, лимит 16, acceptance blocked.

## Что делать дальше
1. Восстановить путь интерпретатора и env переменные (`PYTHONPATH`, `NUMBA_CACHE_DIR`, UTF-8) для `pytest`.
2. Внедрить `mineral-assembly cost` и `body metabolic heating` для закрытия теплового баланса.
3. Заменить прокси-энтропию на концентрацию/давление (не указано в источниках значение скрытой теплоты).
4. Внедрить точный радиационный интегратор, скорректировать kB/sigma.
5. Автоматизировать `step(..., matter_heat_capacity=...)` при эволюции.
6. Расширить contracts до 32 элементов.
7. Проверить на сидах 3+, >1500 тиках, смешанных слоях.

## Как проверить (команды/файлы из источников)
1. Запуск `venv\Scripts\python.exe` с настроенными `PYTHONPATH`, `NUMBA_CACHE_DIR`, UTF-8 (команда `-m pytest` не указана в источниках; источники дают только запуск интерпретатора и `No Python at...`, exit code 103).
2. Review `sim.py`, `layers.py`, `contracts.py`, и `thermobox/physics/` модулей.
3. Открыть `reports/physics_tuning/acceptance.json`, `reports/physics_tuning/final_s1/{metrics.csv,report.md}`, `reports/physics_tuning/final_s2/{metrics.csv,report.md}`, `logs/phys_final_s1.log`, `logs/phys_final_s2.log`.
4. Проверить теплозамыкание в `logs/phys_diag_candidate_s1.jsonl`, `logs/phys_diag_candidate_s2.jsonl`, before-run `logs/phys_diag_before_s1.jsonl`, `logs/phys_diag_baseline_s1.jsonl`.
5. Убедиться, что `No passing tests, 60-tick hash, long-run closure measurement` не заявлены.
