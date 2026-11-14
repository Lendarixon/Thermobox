# W15 — Оболочка игры: меню, сохранения, настройки, сборка для Windows (DeepSeek-W15)

Сначала: `docs/night_1114/TEAM_BRIEF.md`, `docs/night_1114/C_design_research.md` раздел 4 («продаваемый минимум»),
`Launch_Thermobox.bat` (как сейчас запускается игра: ищет Godot и venv), `scripts/godot_server.py` (аргументы: --seed, --size,
--load, --no-player, --flags), `godot/scripts/BridgeClient.gd` (как клиент запускает сервер), `godot/scripts/observer/Observer.gd`
(только читать: какие аргументы/параметры он принимает), `thermobox/presets.py` (если есть — эталонный мир от W6).

## Что сделать
1. **Главное меню** `godot/scenes/MainMenu.tscn` + `godot/scripts/menu/*.gd` (становится главной сценой в `project.godot`):
   «New world» (поле сида + кнопка «случайный»; размер small/medium), «Reference world» (пресет из `thermobox/presets.py`;
   если файла нет — кнопка скрыта), «Load» (список сохранений `user://saves/*.npz` с датой/тиком), «Settings», «Credits»
   (CC0-ассеты из `godot/assets/CREDITS_CC0.txt`, Godot MIT), «Quit». Фон — медленный пролёт камеры над миром не нужен,
   простая тёмная тема из `ThemeHelper.gd`.
2. **Параметры запуска** — автозагрузка `godot/scripts/menu/GameConfig.gd` (autoload `GameConfig`: seed, size, preset,
   load_path, language, graphics). Observer.gd чужой: НЕ правь его; опиши в отчёте точный патч (5–15 строк), как
   Observer/BridgeClient читают `GameConfig` и передают аргументы серверу. Лид применит.
3. **Пауза** (Esc в наблюдателе → меню паузы: Resume, Save, Load, Settings, Main menu) — отдельная сцена
   `godot/scenes/PauseMenu.tscn`, которую Observer добавляет (тоже патч в отчёт). Save/Load — через RPC `save`/`load` моста.
4. **Настройки**: язык (en/ru через `ui/Loc.gd`), окно/полноэкранный, разрешение рендера (scale), vsync, громкость
   (на будущее), чувствительность камеры; сохраняются в `user://settings.cfg`.
5. **Сборка Windows**: `godot/export_presets.cfg` (Windows Desktop), скрипт `scripts/build_release.py`: экспорт Godot
   (`--headless --export-release`), шаблоны экспорта 4.7.2 — скачать официальные (`https://github.com/godotengine/godot/releases`
   → `Godot_v4.7.2-stable_export_templates.tpz`, распаковать в `%APPDATA%\Godot\export_templates\4.7.2.stable\`), копия
   Python-рантайма: `venv` проекта целиком или embeddable Python 3.12 + `pip install -r` (составь `requirements-runtime.txt`
   из реально импортируемых пакетов `scripts/godot_server.py`), пакет `thermobox/` без тестов/отчётов, лаунчер
   `Thermobox.exe` (Godot) находит python относительно себя (`BridgeClient.gd` — опиши патч, если нужен). Результат
   `dist/Thermobox/` и zip. Проверка: запустить собранный exe из `dist` с `-- --screenshot=<abs> --step-before-shot=20`
   и убедиться, что мир поднялся (сервер из dist, а не из репо).
6. Размер сборки и что в неё вошло — в отчёт.

## Файлы
Твои: `godot/scenes/MainMenu.tscn`, `godot/scenes/PauseMenu.tscn`, `godot/scripts/menu/**`, `godot/project.godot`,
`godot/export_presets.cfg`, `scripts/build_release.py`, `requirements-runtime.txt`, `dist/**`. НЕ трогай остальное.
Godot: `C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe`. `--check-only` на каждый .gd.
Команды в основном режиме ≤ 280 с (скачивание шаблонов — с прогрессом, кусками). Без SendKeys.
Отчёт `docs/night_1114/W15_report.md` с патчами для Observer.gd/BridgeClient.gd. Бюджет ~2 ч. НЕ git commit. НЕ delegate_task.
