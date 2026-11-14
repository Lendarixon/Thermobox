# B4 Report — Переключатель режима агентов (`blocks`) в меню нового мира

## Что сделано

Прослежена цепочка передачи параметров от меню к серверу:
`MainMenu.gd` → `GameConfig.new_world(...)` → `BridgeClient._spawn_server()` → `GameConfig.server_extra_args()` → `scripts/godot_server.py`.

По умолчанию `scripts/godot_server.py` запускается с `--flags matter_effects,modifiers` (к которым `main()` добавляет `diurnal,climate`). При выборе режима эволюции программ `GameConfig.server_extra_args()` передаёт `--flags matter_effects,modifiers,blocks` (если не выбраны `--load` или `--preset`). Когда выбран режим по умолчанию (фиксированные действия), лишний аргумент `--flags` не добавляется.

### Изменённые файлы
- `godot/scripts/menu/GameConfig.gd` (стр. 27, 91–141): добавлено поле `blocks_mode: bool = false`, параметр `p_blocks: bool = false` в `new_world()`, сброс `blocks_mode = false` в `load_save()`, передача `--flags matter_effects,modifiers,blocks` в `server_extra_args()`, отображение `blocks` в `describe_world()`.
- `godot/scripts/menu/MenuStrings.gd` (стр. 18–21, 76–79): добавлены `en`/`ru` строки `agents_mode`, `agents_fixed`, `agents_blocks`, `agents_mode_tip`.
- `godot/scripts/menu/MenuUI.gd` (стр. 61–69): добавлен хелпер `make_option_button(items, min_w, tooltip) -> OptionButton`.
- `godot/scripts/menu/MainMenu.gd` (стр. 22, 68–96, 156–166, 277): добавлен выпадающий список `_agents_opt` («Агенты: Фиксированные действия / Эволюция программ из физических действий (строительство, огонь)») перед кнопкой «Новый мир», передача выбора в `GameConfig.new_world(...)`, а также поддержка CLI-флага `--blocks`.

## Проверки

1. `--check-only` для изменённых скриптов (`GameConfig.gd`, `MenuStrings.gd`, `MenuUI.gd`, `MainMenu.gd`):
   - `GameConfig.gd`, `MenuStrings.gd`, `MenuUI.gd`: без ошибок (exit code 0).
   - `MainMenu.gd`: `SCRIPT ERROR: Compile Error: Identifier not found: GameConfig` при изолированном `--check-only --script` (ожидаемо для `--script` без сцены/автолоадов, т.к. `GameConfig` — autoload).
2. `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe --headless --path C:/Users/ninja/Desktop/Thermobox/godot --script res://scripts/menu/MenuSmoke.gd`:
   - `exit_code = 0`, `MENU_SMOKE_OK` (все 13 проверок, включая инстанцирование `MainMenu.tscn` с autoload `GameConfig`, прошли).

## Что осталось
- Визуальная проверка раскладки в GUI и сквозной запуск мира с выбранной опцией `blocks` (после интеграции B2 в `scripts/godot_server.py`).
