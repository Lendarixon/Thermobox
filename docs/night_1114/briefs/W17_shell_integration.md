# W17 — интеграция оболочки W15 в игру (первый приоритет)

## Зачем

W15 сделал меню, паузу, настройки, сохранения и сборку `dist/Thermobox/` (325 МБ, zip 115.5 МБ),
но по брифу не имел права править чужие файлы. Поэтому собранный exe не находит свой сервер,
а в игре нет паузы и меню не влияет на мир. Патчи написаны в `docs/night_1114/W15_report.md` §2–§4.

## Что уже сделано лидом

- `godot/scripts/BridgeClient.gd` — `_spawn_server()` переписан на
  `GameConfig.python_exe_path()` / `server_script_path()` / `server_extra_args()`.
  Сверено чтением, **запуском не проверено**.
- `scripts/apply_w17.py` — механический применитель остальных патчей с проверкой якорей
  (`--check`, `--revert`, бэкапы `*.w17.bak`). **Не запускался** (у лида отвалился шелл).

## Задача

1. `python scripts/apply_w17.py --check` → посмотреть, что применится.
2. `python scripts/apply_w17.py` → применить. Ожидаемо `W17_PATCHES_OK`.
3. Проверить, что GDScript компилируется:
   `godot --headless --path godot --script res://scripts/SmokeTest.gd`
   `godot --headless --path godot --script res://scripts/menu/MenuSmoke.gd`
   `godot --headless --path godot --script res://scripts/observer/ObserverSmoke.gd`
4. Запустить игру из репозитория, снять скриншоты: меню → New world (сид 1) → мир → Esc → пауза.
5. Пересобрать: `venv/Scripts/python.exe scripts/build_release.py --verify`.
6. Запустить `dist/Thermobox/Thermobox.exe`, проверить: меню → мир → Esc → Save → Load.
   Это главный критерий: **собранный exe должен играть**.
7. Отчёт `docs/night_1114/W17_report.md`: что применилось, что упало, скриншоты, размер сборки.

## Если `apply_w17.py` падает на якоре

Скрипт печатает `FAIL <файл>: anchor for '<патч>' occurs N times (expected 1)` и **ничего не пишет**
в этот файл. Значит файл изменился после 04:50 — применить этот патч руками по
`W15_report.md` §3, сверив символы чтением. Не «подгонять» якорь вслепую.

## Чего НЕ делать

- Не менять `_speed_idx`-семантику: пауза = `_speed_idx = 0` (`SPEED_INTERVALS[0] = 0.0`).
- Не добавлять хоткеи F5/F9 — решение лида, отдельная задача.
- Не трогать `thermobox/` — это серверная часть, у неё свои задачи.
- Никакого хардкода: `--preset` берёт данные из `thermobox/presets.py`, а не из GDScript.

## Проверка, что патч не сломал мир

После патчей клиент передаёт в сервер `--seed`/`--size` из меню. Значит прогон
`New world (сид 1, small)` должен дать тот же мир, что `godot_server.py --seed 1 --size small`:
`status` → `alive=101` на тике 0. Если число другое — сид не доехал.
