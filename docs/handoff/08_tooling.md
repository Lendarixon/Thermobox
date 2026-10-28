<!-- v2: rewritten by local qwen36 after muse-spark fact-check (see 08_tooling.verify1.txt); mechanical check: 2 unverified numbers, 0 unverified paths; re-verify: 08_tooling.verify.txt -->
# Инструменты делегирования и бюджет

## Что это
Инструменты: `emode` (оркестратор, `router2.cooldown`), `agy_run.py` (единственный разрешённый прямой вызов Gemini, учёт, лимит параллельных = 3), `codex_run.py` (вызов `gpt-6.1-sol`, effort `high`, учёт в `usage.jsonl`), `crowd.py` (локальная толпа `crowd_qwen3_4b`, N копий, отбор по тесту, бесплатно), `agy` (прямой вызов, `agy -p` запрещён). Бюджет: `budget.py`/`budget.json` задаёт лимиты ~0,35% квоты в час в среднем, ≤8% в день, стоп при 20% остатка. Остаток: 30% на ~79 часов (`scripts/audit_gemini.py`). Накладные расходы на вызов: Gemini ~9,3k токенов, Codex `gpt-6.1-sol` effort `high` ~12,2k (`scripts/audit_gemini.py`).

## Что работает (с доказательствами)
[ИЗМЕРЕНО] `codex_run.py`: 44 теста прошли chem (01:13), 135 — wave1b (01:47), 147 — balance (02:25), 158 — perf (03:03), 166 — perf accepted (03:55), 189 — emerge2 (06:55) в `usage_log.md`.
[ИЗМЕРЕНО] `crowd.py`: 7/9 ok first pass для test_game_logic.py (08:45) в `usage_log.md`.
[ИЗМЕРЕНО] `agy_run.py`/`agy`: 41 вызов Gemini через emode, 14 помечены неуспешными (34%) в `scripts/audit_gemini.py`. Пик: 17 вызовов за час (08:00-09:00), 11 в 11:00, до ~19 одновременных процессов в 14:10-14:40 в `scripts/audit_gemini.py`.
[ИЗМЕРЕНО] `router2.cooldown` больше не реагирует на ошибки задач как сбой провайдера (`scripts/audit_gemini.py`). `EMODE_BUDGET_OVERRIDE=1` требует явного разрешения (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] `mimo-v2.6-flash`: terrain_preview ok (213s, ~0.004 USD) в `usage_log.md`.
[ГИПОТЕЗА] Неэффективность Gemini объясняется широким параллелизмом без пилота, дублированием, завышенным effort high и пустыми ожиданиями 102 хода (7679 с в неуспешных против 10701 с в успешных) — причина не доказана, зафиксирована корреляция в `scripts/audit_gemini.py`.
[ЗАЯВЛЕНИЕ] Агенты сами генерировали 102 хода «жду/ожидаю завершения» без пользы — утверждение автора, не перепроверено (`scripts/audit_gemini.py`).

## Что не работает или не проверено и почему
[ИЗМЕРЕНО] Прямой `agy` (37 задач) не учитывается в `emode/usage.jsonl`, токены не измерены (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] 14 из 41 вызова через `emode` провалились (34%): «нет следов инструмента» (5, часть файлов всё же была сделана и применена), «файл не существует» (4), таймауты/400/убийство задачи (5) в `scripts/audit_gemini.py`.
[ИЗМЕРЕНО] `mimo-v2.6-flash` создал `contracts/__init__` (нарушение scope, отклонено), channels fix таймаут 600с (`usage_log.md`/`scripts/audit_gemini.py`).
[ГИПОТЕЗА] 102 пустых хода модели объясняются тем, что агенты не запрошены запускать проверку синхронно один раз — гипотеза причины, не доказана (`scripts/audit_gemini.py`).
[ЗАЯВЛЕНИЕ] Часть ошибок (physics вымирание, G2 масса, channels тесты) вскрылась поздно при проверке после сдачи — утверждение автора, не перепроверено (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] `sim.py` (1500 строк) отправлялся целиком, создавая 250-390 тыс. входных токенов на задачу (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] Ввод 6,0 млн / выход 1,1 млн токенов на задачу через Gemini (не-кэш), кэш-чтения по отдельным задачам по 1-6 млн, суммарно не считаются (`scripts/audit_gemini.py`).

## План против факта
[ИЗМЕРЕНО] Бюджет: ≤0,35%/час, ≤8%/день, лог каждого вызова, стоп на 20% остатка (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Пилот перед пачкой: одна карточка, проверка, затем остальные. Не более 3 параллельных агентов, не более 1 повтора (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Контекст точечный (`symbol_read`/outline), максимум 3 файла, не слать `sim.py` целиком (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] GPU-lock `logs/gpu.lock` блокирует локальную толпу, пока держится лок; Codex python-103 workaround через PYTHONPATH на site-packages venv (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Задачи без циклов ожидания: «запусти проверку один раз синхронно и заверши ответом» (`scripts/audit_gemini.py`).

## Что делать дальше
[ИЗМЕРЕНО] Очередь по ценности: (1) вымирание физики, (2) G2 масса и сборка `gpu_sim.py` с химией на хосте, (3) прогон планеты на 100k агентов, (4) результат V5 (поиск пищи из программ) и только потом программы в `sim.py` (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] Маршрут по умолчанию: чистая функция с тестом -> `crowd.py`; код с тестами -> `local:coder` -> `local:mellum`; математика/алгоритмы/нетривиальный код -> `codex_run.py`; Gemini только для длинного чтения, документации, сводок (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Группировать работу в меньшее число крупных вызовов (`scripts/audit_gemini.py`).
[ИЗМЕРЕНО] Gemini закрыт до завтра из-за превышения суточного лимита (`scripts/audit_gemini.py`).

## Как проверить (команды/файлы из источников)
[ИЗМЕРЕНО] Расход и маршруты: `scripts/audit_gemini.py`, `budget.py`, `budget.json`, `usage_log.md`.
[ИЗМЕРЕНО] Прямой вызов Gemini: `agy_run.py`, шаблон «не опрашивай, проверь один раз» (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Локальная толпа: `crowd.py`, `logs/gpu.lock` (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Codex python-103: `codex_run.py`, PYTHONPATH на site-packages venv (`budget.py`/`budget.json`).
[ИЗМЕРЕНО] Журнал выполнений: `usage_log.md` (backends: codex, gemini-3.8-flash-medium, local:coder, mimo-v2.6-flash) (`usage_log.md`).
