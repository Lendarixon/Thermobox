# W31 — скорость: bit-identical (Hydrogen). 08:35, дедлайн 11:00.
Общие правила — `WAVE5.md` «Общие правила». **Antigravity обрывает ход на долгих командах** — у тебя только команды < 30 с.

Эталон (лид, коммит `1e2e933`): `C:/Users/ninja/AppData/Local/Temp/eqrun.py` (150 тиков, seed 1, small,
`matter_effects,modifiers`) печатает `HASH fa4bc6d13d4eec64 148 48 77 9.9s`. Хэш — sha256 всех полей `sim.a`.
Профиль (W20): `world_matter.get_believed_properties` (`thermobox/world_matter.py:119`) 24 % времени, `decide_energy` конструктор
15 %, `choose_body` 27 % кумулятивно, `chem.properties` 55 000 вызовов. W16 пытался ускорить `get_believed_properties` (убрал
try/except, вынес строки инвентаря) — хэш разошёлся с 100-го тика, причину не нашёл. Возможная причина: побочный эффект
(RNG, запись в кэш/массив, порядок float-сложения, dtype float32 vs float64) внутри исходного кода, который «упрощение» убрало.
Задача: **прочитать** `get_believed_properties` и его вызывающих, найти безопасную оптимизацию (мемоизация чистого результата
по ключу, который реально определяет результат; вынесение инвариантов из цикла без изменения порядка арифметики; numpy
вместо Python-цикла только если порядок суммирования тот же). Можно также `decide_energy` (конструктор).
Проверка у тебя: `cd /c/Users/ninja/Desktop/Thermobox && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox; timeout 25 venv/Scripts/python.exe -m pytest -q tests/test_world_matter.py -x`
(короткий). Полный хэш-прогон (10 с + сборка мира) запусти ОДИН раз в конце: `timeout 60 venv/Scripts/python.exe -B C:/Users/ninja/AppData/Local/Temp/eqrun.py`;
если хэш ≠ `fa4bc6d13d4eec64` или числа другие — откати свою правку целиком (`git checkout -- <файл>`). Лид перепроверит.
Файлы: `thermobox/world_matter.py`, `thermobox/decide_energy.py`. Отчёт `docs/night_1114/W31_report.md`: что изменено, почему
результат тот же (рассуждение по коду), время до/после из eqrun. Не коммитить, не delegate_task.
