# W17 — пересборка Windows-релиза и проверка exe (сервер из dist, мир рендерится)

Исполнитель: DeepSeek-W17. Коммитов не делал. Всё ниже — реальный вывод команд.

## Итог одной строкой

`dist/Thermobox/` пересобран из текущего дерева; собранный `Thermobox.exe` **сам запускает
`runtime/python.exe` из dist**, поднимает `runtime/server/scripts/godot_server.py` из dist,
строит мир и **рисует его** (скриншот не пустой: 1360×800, 208 LOD-узлов, 96 агентов).
`--preset` теперь доходит до сервера из меню (`GameConfig.server_extra_args()`), проверено
и в argv живого процесса, и по `world_seed` в ответе сервера. `--verify` в
`scripts/build_release.py` расширен до 5 проверок и печатает `VERIFY OK`.

## 1. Что изменено (все файлы — мои по брифу)

| Файл | Изменение |
|---|---|
| `godot/scripts/menu/GameConfig.gd` | `server_extra_args()`: если `preset != ""` — добавляет `["--preset", preset]` (приоритет у `--load`). Раньше пресет жил только в `GameConfig.preset` и в argv не уходил. |
| `godot/scripts/menu/MainMenu.gd` | (а) кнопка Reference world видна и в релизе (`GameConfig.is_release or FileAccess.file_exists(...)`) — в `.pck` нет `res://../thermobox/presets.py`, и кнопка в dist была скрыта; (б) новый CLI-путь `--world [--seed=N --size=S] [--preset=NAME]`: меню не фотографирует себя, а сразу стартует мир и отдаёт `--screenshot/--step-before-shot/--cam` Обсерверу; (в) комментарий у `_on_reference_world()` приведён в соответствие с фактом (`--preset`). |
| `godot/scripts/menu/MenuSmoke.gd` | +2 проверки: `preset -> --preset arg`, `plain world -> no extra args`. Теперь 13 проверок, `MENU_SMOKE_OK`. |
| `godot/export_presets.cfg` | `include_filter="assets/*.txt, ../thermobox/presets.py"` — таблица пресетов едет внутрь `.pck` (данные, не физика). |
| `scripts/build_release.py` | `--verify` расширен: (3) status встроенного сервера, (4) `--preset` end-to-end (сервер запускается с заведомо чужими `--seed 999999 --size medium --preset reference`, `world_seed` из `overworld` обязан быть 1), (5) **скриншот мира из exe** через `--world`, с разбором PNG (stdlib: размер, средняя яркость, число различных цветов) — «нарисован мир» вместо «файл существует». Плюс `_first_json`/`_dump`/`_png_stats`. |

Ничего в `godot/scripts/observer/**` и `BridgeClient.gd` не трогал.

## 2. Сборка

```
$ ./venv/Scripts/python.exe scripts/build_release.py --skip-python
[build] exported .../dist/Thermobox/Thermobox.exe (108.4 MB)
[build] server package: 1.8 MB
[build] sizes: Thermobox.exe=108.4 MB, runtime=216.9 MB, total=325.3 MB
[build] zip: .../dist/Thermobox-windows-x64.zip (115.5 MB)
[build] done in 19s
```

`--skip-python` — переиспользован существующий `runtime/` (Python 3.12.10 + numpy/numba/llvmlite):
`requirements-runtime.txt` не менялся, перекачивать 217 МБ незачем. Экспорт Godot и упаковка
сервера — полные, из текущего дерева.

`dist/build_info.json`: `Thermobox.exe` 113 644 736 Б (108.4 MB), `runtime` 227 451 013 Б (216.9 MB),
всего 341 096 368 Б (325.3 MB), zip 121 145 769 Б (115.5 MB). `built_at 2026-11-14T05:55:16`.

## 3. Проверка exe (`--verify`, rc=0)

```
[build]   DIST_PROBE exe_dir=C:/Users/ninja/Desktop/Thermobox/dist/Thermobox
[build]   DIST_PROBE release=true
[build]   DIST_PROBE python=.../dist/Thermobox/runtime/python.exe exists=true
[build]   DIST_PROBE server=.../dist/Thermobox/runtime/server/scripts/godot_server.py exists=true
[build] path probe: ok
[build] menu shot: ok
[build] bundled server status: ok (2s) tick=0 alive=101
[build] preset world: ok (1s) --preset reference -> seed=1 (expected 1), agents=101
[build] world shot: ok (28s) 1360x800 mean=59.3 distinct=330
[build]   OBSERVER_SHOT=.../dist/verify/world.png err=0 size=1360x800 lod_nodes=208 agents=96
[build] VERIFY OK
```

Скриншоты: `dist/verify/menu.png` (меню), `dist/verify/world.png` (мир, seed 1, small, тик 12),
`dist/verify/world_preset.png` (мир из `--world=reference`).

**Сервер действительно из dist** — не из репо и не из venv. Живой процесс, снятый во время
работы exe (PowerShell `Get-CimInstance Win32_Process`):

```
4208 | C:\Users\ninja\Desktop\Thermobox\dist\Thermobox\runtime\python.exe
     | ...\dist\Thermobox\runtime\python.exe -B C:/Users/ninja/Desktop/Thermobox/dist/Thermobox/runtime/server/scripts/godot_server.py
       --seed 1 --size small --mode tcp --host 127.0.0.1 --port 19009
```

С пресетом (`--world=reference`) тот же процесс:

```
276 | ...\dist\Thermobox\runtime\python.exe -B .../runtime/server/scripts/godot_server.py
      --seed 1 --size small --mode tcp --host 127.0.0.1 --port 18990 --preset reference
```

Скриншот мира — не пустой кадр: небо, море, берег с рельефом, валуны, маркеры агентов,
HUD «Day 0 · 12:00 (t=12) · alive 96 · births 1 · deaths 6 · gen record 1» и лента событий
(обмены, смерти от голода). Время запуска exe до скриншота: **28 с** (включая старт Python,
построение мира и 12 тиков), меню — 2 с.

## 4. Что нашлось по дороге (важно для лида)

1. **`--screenshot` без `--world` попадает в меню, а не в мир.** Главная сцена — `MainMenu.tscn`,
   и она перехватывает `--screenshot` (печатает `MENU_SHOT`). Прежняя проверка W15 «мир
   поднялся» этого не ловила: она проверяла только `status` сервера отдельным процессом.
   Теперь есть `--world`, и проверка идёт через меню → Обсервер.
2. **Кадр на тике 0 чёрный — это не баг рендера, а ночь.** `sun_dir` на тике 0 = `(0, -1, 0)`
   (`planet_gen.sun_direction`: `hour_frac=0` → `sy = cos(-π) = -1`), солнце под горизонтом,
   `light_energy = lerpf(0, 1.15, day_f) = 0`. Поэтому проверка снимает **тик 12 (полдень)**.
   На тике 12 мир рисуется полностью. Если лиду нужен «ночной» скриншот — это отдельный
   сценарий (луна/ambient), не этот бриф.
3. **Кнопка Reference world в dist была скрыта** (`res://../thermobox/presets.py` в `.pck` нет).
   Теперь пресет едет в `.pck` и кнопка видна; сам мир пресета всё равно строит Python-сервер
   из `runtime/server/thermobox/presets.py` — дублирования данных нет, меню передаёт только имя.
4. **Предупреждение при старте Обсервера** (не моё, `godot/scripts/observer/Observer.gd:74` →
   `GameConfig.apply_render_scale()`): `Can't change the size of a SubViewport with a
   SubViewportContainer parent that has stretch enabled`. На скриншот не влияет, но настройка
   «масштаб рендера» из меню в этой сцене фактически не применяется. Чинится в
   `Observer.tscn`/`Observer.gd` (W21) — `stretch = false` либо менять размер контейнера.
5. **`pytest` целиком на этой машине не прогоняется за один вызов**: `pytest -q` без пути
   собирает `reports/**` и падает на `PermissionError` (318 ошибок коллекции), а `pytest -q tests`
   не укладывается в 280 с. Прогнал относящееся к моим правкам:
   `pytest -q tests/test_godot_bridge.py tests/test_observer_bridge.py` → **16 passed in 24.70s**.
   Полный прогон — за лидом (нужен более длинный слот).

## 5. Что осталось

- `--skip-python` в этой сборке: если менялся `requirements-runtime.txt` — пересобирать без
  флага (полная сборка качает Python + pip ~217 МБ).
- Пункт 4 выше (render scale) — вне моих файлов.
- В `godot/scripts/menu/` лежат чужие `.bak`-файлы (`PauseMenu.gd.w17.bak`,
  `Observer.gd.w17.bak`, `ObserverCamera.gd.w17.bak`) — не мои, не трогал.
