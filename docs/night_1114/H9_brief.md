# H9 — в релиз только то, что реально используется (Hydrogen). Правила — `docs/night_1114/WAVE9.md` «Правила для всех».
Главная сцена — `res://scenes/MainMenu.tscn` → `res://scenes/Observer.tscn` (+ `PauseMenu.tscn`, `SettingsPanel.tscn`).
Старый клиент (`scenes/Main.tscn`, `scripts/Main.gd`, `VoxelChunk.gd`, `VoxelCatalog.gd`, `VoxelOrganism.gd`, `PlayerBody3D.gd`,
`OverworldView.gd`, …) в продукте не используется, но попадает в `.pck` вместе со своими условностями
(`docs/night_1114/E_hardcode_audit.md`: земные таблицы, «скафандр», выдуманные цели).
1. Построй граф зависимостей от `MainMenu.tscn` и `Observer.tscn`: `ext_resource`/`preload`/`load("res://…")`/`class_name`-ссылки
   (через `grep` по `godot/`; учти глобальные `class_name`, на которые ссылаются по имени, например `TerrainField`, `BridgeClient`,
   `Loc`, `ThemeHelper`, `MechanismRenderer`). Скрипты smoke/test (`*Smoke.gd`, `*Test.gd`, `W24Shot.gd`) в релиз не нужны.
2. В `godot/export_presets.cfg` (пресет Windows) поставь `exclude_filter` на неиспользуемые файлы/папки (или
   `export_filter="resources"` со списком — что надёжнее для Godot 4.7). Ничего не удаляй из репозитория.
3. Проверка (≤ 40 с): `--check-only` не нужен; выпиши в отчёт список исключённого и обоснование по графу. Сборку и запуск exe
   сделает лид (`scripts/build_release.py --skip-python --verify`).
Файлы: только `godot/export_presets.cfg`. Отчёт `docs/night_1114/H9_report.md`. Не коммитить.
