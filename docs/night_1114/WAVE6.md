# WAVE 6 (06:15, дедлайн 11:00) — общие правила: `WAVE5.md` раздел «Общие правила» обязательны дословно.
Python в bash: `unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox; venv/Scripts/python.exe ...`
Godot: `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe`.
**КАЖДАЯ команда — в foreground с `timeout ≤ 270`. НИКОГДА не запускай процесс в фоне и не «жди» его: твоя сессия
закончится, работа пропадёт (сегодня так погибли W5e, W13, W19, W21). Скриншоты Godot — по одному на команду.**
Коммит `bb36451`: 182 теста, ObserverSmoke OK. Не коммитить, не delegate_task.

## W22 — климат в симуляции и в наблюдателе (Hydrogen)
`thermobox/climate.py` готов (23/23 тестов, демо `scripts/climate_demo.py`, отчёт `W18_report.md`), но в `Sim.step` не вызывается.
1. Флаг `climate` в `WorldConfig`/флагах; `ClimateState.from_planet` при создании мира, `step_climate` каждый тик в `Sim.step`
   (после экологии). Газы атмосферы, молнии, возгорания — события в журнал (`events_since`: kind `lightning`, `fire_start`,
   `fire_out`, с клеткой). Температура воздуха клетки из климата — туда, где сим читает температуру клетки (найди, где; если
   источников два — один физический, без дублей). Сохранение/загрузка состояния климата в чекпойнте.
2. RPC `climate_overlay` (осадки, ветер u/v, T воздуха, облачность если есть, активные пожары) — в `godot_bridge.py`.
3. `godot_server.py`: `climate` включён по умолчанию (как `diurnal`), если тики/с падают < 70% от без климата — оставь выключенным
   и напиши цифры.
4. Ledger: масса и элементы сходятся с климатом (газ — часть баланса). Тест `tests/test_climate_sim.py`: 300 тиков seed 1 —
   ledger, детерминизм, события молний есть.
Файлы: `thermobox/sim.py`, `thermobox/climate.py`, `thermobox/godot_bridge.py`, `scripts/godot_server.py`, `thermobox/world_config.py`
(или где WorldConfig), тесты. НЕ трогать `godot/**`. Отчёт `docs/night_1114/W22_report.md`.

## W23 — наблюдатель: экспозиция, агенты, облака/дождь (Hydrogen)
Скриншоты `docs/night_1114/W21_before_*.png`, `W21_after_orbit.png` — блик убран, но кадр тёмный и тусклый.
1. **Экспозиция = глаз/камера, не физика мира**: автоэкспозиция по средней яркости кадра (как адаптация глаза; Godot
   `CameraAttributesPractical.auto_exposure_*` или своя по luma) — освещённость остаётся физической из потока звезды, камера
   адаптируется. Ночь — темнее дня, но читаема.
2. Агенты: сейчас белые ромбики. Маркер — цвет из состояния тела (запас энергии / лимитирующий элемент, из моста, без
   палитры по названию), при наведении — подпись; вблизи — тело из `MechanismRenderer`. Проверь, что тела реально создаются
   (вчера `outline_color` ронял создание).
3. Если в мосте есть `climate_overlay` (W22 параллельно добавляет; проверь `godot_bridge.py`) — облака/осадки над клетками
   как полупрозрачный слой по данным, молния — вспышка по событию `lightning`. Если RPC ещё нет — сделай чтение терпимым к
   отсутствию.
4. `apply_render_scale()` не работает: SubViewportContainer со `stretch=true` перезаписывает размер — используй
   `stretch_shrink` или выключи stretch и масштабируй сам.
5. Скриншоты: orbit, close, follow, night (`-- --screenshot=<abs> --step-before-shot=N --cam=...`, ночь — подбери N по
   `status.hour`). Смотри каждый своим зрением, итерируй. ObserverSmoke OK, max_frame_ms < 16.
Файлы: `godot/scripts/observer/**` кроме `ObserverHUD.gd`, `godot/shaders/observer_*`, `godot/scenes/Observer.tscn`,
`godot/scripts/MechanismRenderer.gd`. Отчёт `docs/night_1114/W23_report.md`.

## W24 — понятность для нового игрока (DeepSeek)
Игра — наблюдение за эволюцией агентов в физически согласованном мире. Новый игрок должен за 2 минуты понять: что он видит,
что такое агент, почему он умер, как ускорить время, как следить за агентом.
1. Прочитай `godot/scripts/observer/ObserverHUD.gd`, `godot/scripts/ui/*`, `docs/night_1114/C_design_research.md` раздел про
   онбординг, `D_pillars.md`.
2. Ненавязчивые подсказки первого запуска (по одной, в контексте: «нажми на агента», «64× ускоряет время», «лента — клик
   переносит камеру»), отключаемые (кнопка Hints уже есть), запоминаются в `user://settings.cfg` через `GameConfig`.
3. Карточка агента: показать объяснение решения из RPC `agent` → поле `decision` (кандидаты действий с энергией в кДж,
   выбранное, причина, лимитирующий элемент) — человеческим языком, en/ru в `Loc.gd`. Имя-подпись `label`, если есть.
4. Легенда: что означают цвета маркеров/рельефа (берётся из того, что реально рисует наблюдатель — прочитай шейдер, не выдумывай).
5. Пустые/ошибочные состояния: сервер не поднялся → понятное сообщение с путём к логу, не чёрный экран.
Файлы: `godot/scripts/observer/ObserverHUD.gd`, `godot/scripts/ui/**`, `godot/scripts/menu/GameConfig.gd` (только поле hints).
`--check-only` нельзя (autoload) — проверка `ObserverSmoke.gd` + `ObserverUITest.gd` (если есть) + скриншот с HUD.
Отчёт `docs/night_1114/W24_report.md`.

## W20 — скорость: кэш чистых функций химии (DeepSeek)
Бриф — `WAVE5.md` раздел W20, с поправками: каталог соединений теперь ограничен (`chem.MAX_COMPOUNDS=256`, W18), что делает кэш
безопаснее. Мерить на 600 тиках (не 1500 — не уложишься в слот), флаги `matter_effects,modifiers,diurnal`. Бит-в-бит через
`scripts/perf_equal.py` или `C:/Users/ninja/AppData/Local/Temp/eqrun.py` (печатает хэш `sim.a`). Не трогать `sim.py`/`climate.py`
(W22). Отчёт `docs/night_1114/W20_report.md`.

## W25 — страница магазина и пресс-кит (DeepSeek)
Прочитай `docs/START_HERE.md`, `docs/ENGINE_HANDOFF.md` (обзор), `docs/night_1114/D_pillars.md`, `docs/vision/*.png` (описание),
`W6_report.md` (числа эталонного мира), `W18_report.md`. Напиши `docs/store/STEAM_PAGE.md`: короткое описание (≤300 симв.),
длинное (о чём игра, что делает её другой — всё выводится из физики и химии, никаких скриптов; что можно делать сейчас;
честный список того, что в Early Access ещё нет), 6 пунктов фич — каждый подтверждён файлом/числом, теги, системные требования
(измерь: размер `dist/`, RAM процесса сервера на small за 300 тиков). `docs/store/EARLY_ACCESS_FAQ.md` (стандартные вопросы
Steam EA: почему EA, сколько продлится, чем будет отличаться полная версия, цена, вовлечение сообщества). `README.md` в
`dist/Thermobox/` (как запустить, где логи, известные проблемы). Стиль: конкретно, без маркетинговой воды и фраз «не X, а Y»;
каждое утверждение проверяемо. Только файлы в `docs/store/**` и `dist/Thermobox/README.md`. Отчёт `docs/night_1114/W25_report.md`.
