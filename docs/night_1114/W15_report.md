# W15 — Оболочка игры: меню, пауза, настройки, сохранения, сборка для Windows

Исполнитель: DeepSeek-W15. Время: 03:27–03:50 (≈25 мин чистого времени; бюджет 2 ч не понадобился).
Всё проверено реальным запуском Godot 4.7.2 и собранным exe. Коммитов не делал.

## Итог одной строкой

Главное меню, пауза, настройки, сохранения и Windows-сборка с встроенным Python готовы и проверены;
для подключения к симуляции нужны **два патча** в чужих файлах (`BridgeClient.gd` — 12 строк,
`Observer.gd` — 14 строк). Патчи ниже, они не применены (по брифу).

---

## 1. Что сделано (файлы)

| Файл | Что |
|---|---|
| `godot/scenes/MainMenu.tscn` | главная сцена (Control + `MainMenu.gd`) |
| `godot/scenes/PauseMenu.tscn` | CanvasLayer, layer 40 + `PauseMenu.gd` |
| `godot/scenes/SettingsPanel.tscn` | модальная панель настроек (Control + `SettingsPanel.gd`) |
| `godot/scripts/menu/GameConfig.gd` | autoload `GameConfig`: параметры мира, настройки, список сохранений, пути к Python/серверу |
| `godot/scripts/menu/MainMenu.gd` | меню: New world (сид + «случайный», размер), Reference world, Load, Settings, Credits, Quit |
| `godot/scripts/menu/PauseMenu.gd` | Resume, Save, Load, Settings, Main menu (Save/Load через RPC `save`/`load`) |
| `godot/scripts/menu/SettingsPanel.gd` | язык, полный экран, масштаб рендера, vsync, громкость, чувствительность камеры |
| `godot/scripts/menu/MenuUI.gd`, `MenuStrings.gd` | общие билдеры UI и строки меню en/ru (в `ui/Loc.gd` не лез — чужой файл) |
| `godot/scripts/menu/MenuSmoke.gd` | headless-самопроверка меню (`MENU_SMOKE_OK`) |
| `godot/project.godot` | главная сцена → `MainMenu.tscn`, autoload `GameConfig`, `config/version=0.1.0` |
| `godot/export_presets.cfg` | пресет «Windows Desktop», x86_64, PCK встроен в exe |
| `scripts/build_release.py` | полная сборка: экспорт Godot → embeddable Python 3.12 → pip → пакет сервера → zip → `--verify` |
| `requirements-runtime.txt` | numpy 2.5.4, numba 0.68.1, llvmlite 0.50.0 (выведено из реальных импортов сервера) |
| `dist/Thermobox/`, `dist/Thermobox-windows-x64.zip`, `dist/build_info.json` | результат сборки |

Скриншоты: `W15_menu.png`, `W15_menu_settings.png`, `W15_menu_credits.png`,
`W15_menu_ru.png`, `W15_menu_ru_settings.png` (в `docs/night_1114/`).

### Меню
- **New world**: поле сида (Enter), «Random» (сид 0…999999 из OS RNG, чтобы его можно было
  набрать обратно), размер **small / medium** — только те два значения, с которыми сервер
  реально запускался; third не выдумывал.
- **Reference world**: кнопка видна, т.к. `thermobox/presets.py` есть (проверено `FileAccess.file_exists`).
  Пресет = данные (`seed 2, small, flags matter_effects,modifiers`). Меню не может читать Python,
  поэтому передаёт **имя** пресета (`GameConfig.preset = "reference"`), а сид/размер подставляет
  документированные значения из `presets.py`. Честный путь — `--preset` на сервере (см. §4, п.3).
- **Load**: список `user://saves/*.npz` с датой/размером/тиком (тик — из sidecar `.bridge.json`,
  если сервер туда его пишет; сейчас не пишет → тик не показывается, см. §4, п.4).
- **Credits**: `godot/assets/CREDITS_CC0.txt` целиком + Godot MIT.
- Тёмная тема — `ThemeHelper.build_app_theme()`, фон — градиент без ассетов и шейдеров.

### Настройки (`user://settings.cfg`)
язык (en/ru через `Loc.set_lang`, смена языка перестраивает меню), полный экран, масштаб рендера
0.35–1.0 (применяется к `SubViewport` в группе `render_viewport`), vsync, громкость (шина Master,
на будущее), чувствительность камеры 0.25–3.0. Всё сохраняется сразу при изменении.

## 2. Патч для `godot/scripts/BridgeClient.gd` (12 строк, применить лиду)

Сейчас `_spawn_server()` ищет `venv/Scripts/python.exe` и `scripts/godot_server.py` относительно
`res://`, а в экспортированной сборке `res://` — это `.pck` внутри exe, `get_base_dir()` даёт
мусор. Заменить тело `_spawn_server()` (строки 56–74) на:

```gdscript
func _spawn_server() -> int:
	var python_exe := GameConfig.python_exe_path()      # dist: <exe>/runtime/python.exe; dev: venv, иначе "python"
	var server_py := GameConfig.server_script_path()    # dist: <exe>/runtime/server/scripts/godot_server.py
	if not FileAccess.file_exists(server_py):
		push_error("Missing server script: " + server_py)
		return -1
	var args := PackedStringArray([
		"-B", server_py,
		"--seed", str(world_seed),
		"--size", world_size,
		"--mode", "tcp",
		"--host", host,
		"--port", str(port),
	])
	args.append_array(GameConfig.server_extra_args())   # [] или ["--load", <abs .npz>]
	return OS.create_process(python_exe, args, false)
```
`GameConfig.python_exe_path()` / `server_script_path()` уже реализованы и проверены в собранном exe
(`--probe-paths` печатает `exists=true` для обоих). Ничего больше в BridgeClient менять не нужно.

## 3. Патч для `godot/scripts/observer/Observer.gd` (14 строк, применить лиду)

**3a. Параметры мира из меню** — в `_ready()`, прямо перед `bridge.start_bridge()` (строка 74):

```gdscript
	if GameConfig.pending_world:
		if not GameConfig.load_path.is_empty():
			bridge.auto_launch_server = true
		else:
			bridge.world_seed = GameConfig.seed
			bridge.world_size = GameConfig.world_size
		GameConfig.pending_world = false
	bridge.start_bridge()
```
(`--load` уходит в argv через `server_extra_args()`, поэтому сид/размер при загрузке не важны.)

**3b. Пауза** — поля и два метода:

```gdscript
var _pause_menu: CanvasLayer = null

func _open_pause() -> void:
	if _pause_menu != null:
		return
	_speed_idx = 0                     # пауза = остановить шаг симуляции
	_pause_menu = load("res://scenes/PauseMenu.tscn").instantiate()
	_pause_menu.bridge = bridge
	_pause_menu.resumed.connect(func() -> void:
		_pause_menu = null
		_speed_idx = 1)
	add_child(_pause_menu)

func reload_world_from_bridge() -> void:
	# После RPC `load`: сервер заменил сессию — перечитываем мир (как при коннекте).
	_world_ready = false
	_events_cursor = 0
	_on_bridge_connected()
```

**3c. Esc** — в `_unhandled_input`, ветка `KEY_ESCAPE` (строки 481–487) становится:

```gdscript
			if ke.keycode == KEY_ESCAPE:
				if _pause_menu != null:
					_pause_menu.queue_free()
					_pause_menu = null
					_speed_idx = 1
				elif _camera.is_following():
					_camera.stop_follow()
				elif _hud.is_modal_open():
					_hud.hide_agent_card()
					_selected_agent_id = -1
					_agents.set_selected_agent(-1)
				else:
					_open_pause()
```
(`_hud.is_modal_open()` в HUD уже есть; поведение «Esc закрывает карточку» сохранено.)

**3d. Группа для `call_group`** — в `_ready()`: `add_to_group("observer")` (одна строка), чтобы
`PauseMenu` после `load` мог позвать `reload_world_from_bridge()`.

**3e. Масштаб рендера** — в `_ready()`, после `@onready`-инициализации:
`_subviewport.add_to_group("render_viewport")` и `GameConfig.apply_render_scale()`.

**3f. Чувствительность камеры** — в `ObserverCamera._process` умножить `speed` (строка 185) и
повороты Q/E (строки 191–194) на `GameConfig.camera_sensitivity`. Без этого настройка сохраняется,
но ни на что не влияет. (Файл `ObserverCamera.gd` формально в `godot/scripts/observer/`, но не в
списке «только читать»; если он чужой — это ещё 2 строки в патч лида.)

После этих патчей `dist/Thermobox/Thermobox.exe` уже работает целиком: меню → мир → Esc → Save/Load.

## 4. Что осталось честно недоделанным (и почему)

1. **Полный in-game прогон из dist не проверен** — упирается в патч §2 (BridgeClient без него
   всегда ищет сервер в репо). Проверено по частям: (а) exe из dist находит `runtime/python.exe`
   и `runtime/server/scripts/godot_server.py` (probe внутри собранного exe, `exists=true` оба);
   (б) этот Python из dist поднимает сервер и отвечает на RPC `status` — `tick=0, alive=101`;
   (в) меню рендерится в собранном exe (скриншот `dist/verify/menu.png`).
2. **`--preset` на сервере нет.** `scripts/godot_server.py` знает только `--seed/--size/--load/--flags`.
   Меню шлёт имя пресета в `GameConfig.preset`, но в argv оно не уходит. Минимальный патч (не мой файл):
   в `build_parser()` добавить `p.add_argument("--preset", default=None)`, а в `main()` —
   `if args.preset: from thermobox.presets import preset_args; pa = preset_args(args.preset); args.seed, args.size = pa["seed"], pa["size"]`.
   Это убирает дублирование «seed 2, small» в `MainMenu.gd`.
3. **Тик в списке сохранений не показывается**: sidecar `.bridge.json` пишется `WorldSession.save()`
   и не содержит `tick` (только seed/flags/хронику). Добавить `"tick": int(self.sim.tick)` в `meta` —
   одна строка в `thermobox/godot_bridge.py`; меню уже читает поле.
4. **Громкость** пишется в шину Master; отдельных аудио-шин в проекте пока нет — значение
   персистится «на будущее», как и просил бриф.
5. **Горячие клавиши паузы**: в меню паузы нет F5/F9 — сохранение/загрузка только кнопками
   (в `Loc.gd` есть строки `set_save`/`set_load` «[F5]/[F9]», но в Observer их обработчиков нет;
   вешать их на паузу — решение лида, чтобы не спорить с будущими хоткеями).
6. **`--check-only` не работает для скриптов с autoload**: `GameConfig` — autoload, и в режиме
   `--check-only` движок его не регистрирует, поэтому `MainMenu.gd`/`PauseMenu.gd`/`SettingsPanel.gd`
   дают ложный `Compile Error: Identifier not found: GameConfig`. Проверка заменена на реальную:
   `MenuSmoke.gd` (11 проверок, `MENU_SMOKE_OK`) + запуск сцены со скриншотом. `GameConfig.gd`,
   `MenuUI.gd`, `MenuStrings.gd`, `MenuSmoke.gd` проходят `--check-only` чисто.
7. **`res://../thermobox/presets.py`** (проверка «есть ли пресет») в экспортированной сборке
   даёт false — кнопка Reference world в dist скрыта. Это честно: в сборке пресетов нет.
   Если нужно — вшить `presets.py` в пакет (`export_filter`) и проверять `res://presets.py`.

## 5. Сборка Windows

`venv\Scripts\python.exe scripts\build_release.py [--skip-python] [--skip-export] [--no-zip] [--verify]`

Шаги: `godot --headless --import` → `--export-release "Windows Desktop" dist/Thermobox/Thermobox.exe`
(PCK встроен) → скачать `python-3.12.10-embed-amd64.zip` + `get-pip.py` (кэш в `dist/.cache/`) →
`pip install --target runtime/Lib/site-packages -r requirements-runtime.txt` → удалить pip/тесты
llvmlite → скопировать `thermobox/`, `ui/`, `play.py`, `scripts/godot_server.py` в `runtime/server/`
(без `tests/`, `reports/`, `__pycache__`, `.numba_cache`, dot-файлов) → README → zip → `build_info.json`.

Шаблоны экспорта 4.7.2 скачаны с GitHub (1.28 ГБ tpz) и распакованы в
`%APPDATA%\Godot\export_templates\4.7.2.stable\` (только windows_*, 12 файлов).

**Размер** (`dist/build_info.json`):

| часть | размер |
|---|---|
| `Thermobox.exe` (Godot release + PCK) | 108.4 MB |
| `runtime/` — Python 3.12.10 embeddable + пакеты | 216.9 MB |
| — из них `llvmlite/binding/llvmlite.dll` (LLVM для numba) | 115 MB |
| — `numpy` + `numpy.libs` | 55 MB |
| — `numba` | 30 MB |
| — сам Python (dll, stdlib.zip, pyd) | ~17 MB |
| — `runtime/server` (thermobox + ui + play.py + godot_server.py) | 1.7 MB |
| **`dist/Thermobox/` всего** | **325 MB** |
| `dist/Thermobox-windows-x64.zip` | 115.5 MB |

Что вошло в `runtime/server`: `thermobox/` (весь пакет, включая `data/`), `ui/` (импортируется из
`thermobox/godot_bridge.py`: `from ui.goals import ...`), `play.py` (`WorldSession.create()` делает
`import play`), `scripts/godot_server.py`. Не вошло: `tests/`, `reports/`, `docs/`, `venv/`,
`__pycache__`, `.numba_cache`, `.test-*`, `external_refs/`, `godot/`.
`requirements-runtime.txt` выведен из фактических импортов: numpy, numba, llvmlite; pytest/pygame/
taichi/rich/dill — только для разработки.

Проверка сборки (`--verify`, `rc=0`):
```
DIST_PROBE python=.../dist/Thermobox/runtime/python.exe exists=true
DIST_PROBE server=.../dist/Thermobox/runtime/server/scripts/godot_server.py exists=true
DIST_PROBE release=true
path probe: ok
menu shot: ok
bundled server status: ok (1s) tick=0 alive=101
VERIFY OK
```

## 6. Подозрительные места (по правилу «никакого хардкодинга»)

- `SIZES = ["small", "medium"]` в `MainMenu.gd` — список размеров, которые сервер реально
  принимает; не физика, но всё же список в клиенте. Лучше приехать от сервера (`status`/`ping`).
- `GameConfig.new_world(2, "small", "reference")` в `_on_reference_world()` — дублирует данные
  `presets.py`; убирается патчем `--preset` (§4.2).
- Дефолты настроек (1360×800, scale 1.0, vsync on, volume 0.8, sensitivity 1.0) — значения, с
  которыми клиент работал до W15; не физика.
- `_on_random_seed()` использует `randi()` (OS RNG) — это выбор сида пользователем, не генератор мира.
- `MenuStrings.gd` — только UI-строки; ни одного игрового термина/порога.
