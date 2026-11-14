# HANDOFF 04:10, 14.11.2026 — состояние и точные следующие шаги

Причина этого файла: у лида (Claude в Hermes) в 04:10 отказали все исполняющие инструменты.
`bash` → `[WinError 5] Отказано в доступе` на любой команде (даже `echo ok`); `delegate_task`, `patch`,
`search_files`, `terminal`, `execute_code`, `vision_analyze`, `skill_view`, `tool_search`, `browser_exec` →
`unsupported top-level tool`. Работают только `read_file` и `write_file`.
Поэтому ночь остановлена на 04:10, а не на 11:00. Ниже — всё, что нужно, чтобы продолжить за минуты.

Полная хронология: `JOURNAL.md`. Правила команды: `TEAM_BRIEF.md`. План волн: `PLAN_WAVES.md`.

---

## 0. Что лид успел сделать ПОСЛЕ отказа инструментов (не проверено запуском!)

`godot/scripts/BridgeClient.gd` — применён патч §4.1: `_spawn_server()` теперь берёт пути из
`GameConfig.python_exe_path()` / `GameConfig.server_script_path()` и добавляет
`GameConfig.server_extra_args()`. Все символы сверены чтением `godot/scripts/menu/GameConfig.gd`
(методы есть, autoload зарегистрирован в `godot/project.godot`: `GameConfig="*res://scripts/menu/GameConfig.gd"`).
**Запуском не проверено** — первым делом прогнать smoke и сборку (§5). Если что-то не так:
`git checkout -- godot/scripts/BridgeClient.gd` (файл был в коммите до этой правки).

Остальные патчи (§4.2–4.5) НЕ применены: они затрагивают несколько точек в `Observer.gd` (528 строк),
а перезапись такого файла без возможности запустить Godot — риск сломать клиент целиком.

---

## 1. Что ПРОВЕРЕНО и работает

| Что | Доказательство |
|---|---|
| Симуляция не падает на рождениях (был `TypeError` в `_body_births` при слоях matter/modifiers) | 300 тиков, seed 1, без игрока: живых 191, рождений 120, deaths 29, trades 278, maxgen 3, ledger `mass_drift -7.4e-16`, `elem_rel_err 3.6e-11`, `energy_err -0.0031` |
| Тесты | 153 passed (последний полный прогон лида, 03:20) |
| Наблюдатель (без чанков, вся планета LOD) | `OBSERVER_SMOKE_OK agents=96 lod_nodes=187 max_frame_ms=10.4 on_water=1 bad_y=0` |
| Мост | `agents_all` 0.23 мс, `events_since` 0.00 мс, `mechanisms_patch(250 м)` 0.78 мс, `chunk` 2.0 мс, `player` 3.2 мс |
| Сборка Windows | `dist/Thermobox/` 325 МБ, zip 115.5 МБ, `build_release.py --verify` → `VERIFY OK`, сервер из dist отвечает `tick=0 alive=101` |
| Механизмы (растения/минералы/тела из физики) | `tests/test_mechanisms.py` 6/6, `W4_demo.png` |
| Материалы и оптика из связей | `tests/test_materials.py`, `tests/test_optics.py`; вода: ρ +8.4 %, T_кип −26.9 %, C_p −0.7 % |
| Блоки действий в Sim за флагом | `tests/test_blocks_sim.py` 10/10; 219 программ, новые последовательности `EVAL→RECALL→HALT` и др. |

## 2. Что НЕ проверено (работа на диске есть, отчётов нет)

- **W5e — визуал наблюдателя.** Правки в `godot/scripts/observer/*`, `godot/shaders/observer_*.gdshader`.
  Скриншотов не оставил. Смотреть `L2_orbit.png`, `L2_close.png`, `L2_follow.png` (03:26) как базу.
- **W13 — человечные агенты.** Правки в `thermobox/sexgen.py`, `genetics.py`, `world_social.py`, `sim.py`
  (пути рождения), `godot_bridge.py` (RPC `agent`). Заявлено: рождение от двух родителей с сохранением,
  родство по Гамильтону, объяснение решения в RPC, подписи рода. **Ни одного числа не измерено.**

## 3. Что сломано и требует починки

1. **Климат: 2 падающих теста** (`tests/test_climate.py`, 21/23):
   - `test_lightning_energy_and_determinism` — `e1.sum() == 0`; ожидание Ромпса `0.004·CAPE·rate·dt`
     на этой сетке ниже 1 на клетку за тик.
   - `test_fire_consumes_fuel_and_oxygen_and_releases_heat` — `burn.sum() == 0` даже при `T = Ea/R`.
     Кэш `_FIRE_CACHE` уже починен (ключ по `id(chem)`), нулевое горение осталось.
2. **Разнос химии в экологии** (пре-существующий баг, блокирует любой длинный прогон):
   `WorldSession.create(seed=1, size='small', agents=0)` → `chem.n_compounds` 43 → 16 478 за 720 тиков,
   `eco.overflow` 14 669 записей, затем `Ecology.pollution_index` → `IndexError: index 99 is out of bounds
   for axis 0 with size 43`. Это ошибка учёта (id соединений выделяются, массивы свойств не растут),
   не настройка коэффициентов.
3. **Собранный exe не играет** — `BridgeClient._spawn_server()` искал сервер относительно `res://`,
   а в экспорте это `.pck` внутри exe. Патч §4.1 применён (не проверен); остальные — §4.2–4.5.
4. **Скорость** ~5–13 тиков/с. Горячее место найдено: `chem.contact_routes` / `chem.operational_yield`
   вызываются ~25 923 раза за 20 тиков из пути `consume` в `sim.py`, без кэша.
5. **Визуальные дефекты** (по скриншотам 03:26): пересвет и большой блик солнца слева; агенты мелкие,
   на крупном плане почти не видны; в подписях двойной `##` вместо `#`; береговая «лесенка»;
   весь минеральный запас нарисован валунами.

## 4. Патчи, которые надо применить (из `W15_report.md` §2/§3, самодостаточно)

### 4.1 `godot/scripts/BridgeClient.gd` — ПРИМЕНЕНО лидом, не проверено

```gdscript
func _spawn_server() -> int:
	var python_exe: String = GameConfig.python_exe_path()
	var server_py: String = GameConfig.server_script_path()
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
	args.append_array(GameConfig.server_extra_args())
	return OS.create_process(python_exe, args, false)
```

### 4.2 `godot/scripts/observer/Observer.gd` — НЕ применено

- **3a** в `_ready()` перед `bridge.start_bridge()`:
```gdscript
	if GameConfig.pending_world:
		if not GameConfig.load_path.is_empty():
			bridge.auto_launch_server = true
		else:
			bridge.world_seed = GameConfig.seed
			bridge.world_size = GameConfig.world_size
		GameConfig.pending_world = false
```
- **3b** поля и методы:
```gdscript
var _pause_menu: CanvasLayer = null

func _open_pause() -> void:
	if _pause_menu != null:
		return
	_speed_idx = 0
	_pause_menu = load("res://scenes/PauseMenu.tscn").instantiate()
	_pause_menu.bridge = bridge
	_pause_menu.resumed.connect(func() -> void:
		_pause_menu = null
		_speed_idx = 1)
	add_child(_pause_menu)

func reload_world_from_bridge() -> void:
	_world_ready = false
	_events_cursor = 0
	_on_bridge_connected()
```
- **3c** ветка `KEY_ESCAPE` в `_unhandled_input`:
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
- **3d** в `_ready()`: `add_to_group("observer")`
- **3e** в `_ready()` после `@onready`: `_subviewport.add_to_group("render_viewport")` и `GameConfig.apply_render_scale()`

### 4.3 `godot/scripts/observer/ObserverCamera.gd` — НЕ применено
Умножить `speed` (строка ~185) и повороты Q/E (~191–194) на `GameConfig.camera_sensitivity`.

### 4.4 `scripts/godot_server.py` — `--preset` — НЕ применено
В `build_parser()`: `p.add_argument("--preset", default=None)`.
В `main()`: `if args.preset: from thermobox.presets import preset_args; pa = preset_args(args.preset); args.seed, args.size = pa["seed"], pa["size"]`.

### 4.5 `thermobox/godot_bridge.py` — тик в sidecar сохранения — НЕ применено
В `meta` словарь `WorldSession.save()` добавить `"tick": int(self.sim.tick)`.

## 5. Команды (git-bash, из `C:\Users\ninja\Desktop\Thermobox`)

```bash
unset PYTHONPATH PYTHONHOME          # Hermes экспортирует свой venv в детей — иначе чужой numpy
export PYTHONIOENCODING=utf-8        # консоль cp1251, иначе падения на не-ASCII

# тесты
./venv/Scripts/python.exe -m pytest -q tests/test_climate.py tests/test_blocks_sim.py \
    tests/test_mechanisms.py tests/test_materials.py tests/test_optics.py

# наблюдатель headless
"C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe" \
    --headless --path godot --script res://scripts/observer/ObserverSmoke.gd

# скриншоты наблюдателя
"C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe" \
    --path godot -- --screenshot=C:/Users/ninja/Desktop/Thermobox/docs/night_1114/X_orbit.png --cam=orbit --step-before-shot=20

# сборка и проверка
./venv/Scripts/python.exe scripts/build_release.py --verify
```

## 6. Порядок работ (волна 5)

1. **W17 — интеграция оболочки** (§4.2–4.5). Единственное, что отделяет «сборка есть» от «игру можно запустить».
   Проверка: `dist/Thermobox/Thermobox.exe` → меню → New world (seed 1, small) → тики идут → Esc → пауза →
   Save → Load. Скриншоты меню/игры/паузы.
2. **W18 — климат** (§3.1) + разнос химии (§3.2) + `scripts/climate_demo.py` + `W14_report.md`.
3. **W19 — проверка W13** (§2): 600 тиков seed 1 с флагом `sexes` и без; измерить рождения с двумя
   родителями, сохранение массы/энергии, родство, наличие объяснения решения в RPC `agent`, подписи рода.
4. **W20 — скорость** (§3.4): кэш в новом `thermobox/fastchem.py`, вызов из `sim.py`, бит-в-бит через
   `scripts/perf_equal.py`. Нет выигрыша или расхождение хэшей → откат.
5. **Визуал** (§3.5): одна волна правок по списку дефектов, проверить своими глазами по скриншотам.

## 7. Правила, которые нельзя нарушать (слова владельца)

- **НИКАКОГО ХАРДКОДИНГА, НИКАКИХ УСЛОВНОСТЕЙ.** Ни одной таблицы «тип → свойство», ни одного списка
  земных формул, ни одной палитры по названию зоны, ни одной выдуманной цели («выживи N тиков»),
  ни одного порога «чтобы выглядело нормально». Всё — следствие данных симулятора: звезда, планета,
  непрерывные координаты зон, свойства веществ, тела из элементов. Нет величины — выведи её в Python
  из существующих законов (источник в docstring) и передай через мост, либо покажи «нет данных».
- **Конструктивизм.** Объект — рабочий механизм из компонентов; имя — подпись, выведенная из свойств.
  Дерево = ткань продуцента, выросшая фотосинтезом, высота ограничена жёсткостью ткани против тяжести.
  Никаких шаблонов деревьев, домов, скафандров.
- Мир консистентен: задаются только сид и физические константы, законы общие для всех миров.
  Эталонный мир выбирается прогоном сидов и сравнением измеренных показателей, коэффициенты не подкручиваются.
- Строительство агентов — материя, сложенная в клетке или соединённая реакцией; эффект из свойств веществ.
  Действия — сборки примитивов, которые мутируют, наследуются и копируются.
- Отчёты владельцу по-русски, метки ИЗМЕРЕНО / РАБОТНИК / ГИПОТЕЗА. Без push и публикаций.
- Долгие команды — в foreground с опросом вывода. Фоновые процессы умирают вместе с сессией ребёнка,
  и он отчитывается об успехе работы, которая не закончилась.
- Никогда не управлять окном игры через SendKeys — виснет на модальном окне или захвате мыши (потерян час в 00:31).
