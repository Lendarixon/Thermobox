# H9 — Исключение старого клиента из релизного экспорта

## Что изменено
- `godot/export_presets.cfg:11` (`[preset.0]` — Windows Desktop): обновлён `exclude_filter` при сохранении `export_filter="all_resources"` и `include_filter="assets/*.txt, ../thermobox/presets.py"`.
- Никакие файлы из репозитория не удалялись.

Новый `exclude_filter`:
```ini
exclude_filter="reports/*, .godot/*, *.tmp, *.bak, assets/models/*, scenes/Main.tscn, shaders/terrain_triplanar.gdshader, shaders/water_liquid.gdshader, scripts/Main.gd, scripts/AssetLibrary.gd, scripts/FarFieldTerrain.gd, scripts/MechanismDemo.gd, scripts/MeshJob.gd, scripts/OverworldView.gd, scripts/PlayerBody3D.gd, scripts/VoxelCatalog.gd, scripts/VoxelChunk.gd, scripts/VoxelOrganism.gd, scripts/VoxelWorldManager.gd, scripts/ui/AgentCardModal.gd, scripts/ui/BodyNeedsPanel.gd, scripts/ui/ChronicleModal.gd, scripts/ui/ContextualHints.gd, scripts/ui/DeathRecapModal.gd, scripts/ui/EventFeedPanel.gd, scripts/ui/OverworldMapModal.gd, *Smoke.gd, *Test.gd, scripts/observer/W24Shot.gd"
```

## Граф зависимостей от `MainMenu.tscn` / `Observer.tscn`
Построен обходом `ext_resource`, `preload(...)`, `load("res://...")` и `class_name`-ссылок (с удалением `#`-комментариев в `.gd`) от корней `project.godot`, `scenes/MainMenu.tscn`, `scenes/Observer.tscn`, `scenes/PauseMenu.tscn`, `scenes/SettingsPanel.tscn`.

- **Достижимо (39 записей, 0 битых ссылок):**
  - Конфиг и сцены: `project.godot`, `scenes/MainMenu.tscn`, `scenes/Observer.tscn`, `scenes/PauseMenu.tscn`, `scenes/SettingsPanel.tscn`
  - Меню и автозагрузка: `scripts/menu/GameConfig.gd`, `MainMenu.gd`, `MenuStrings.gd`, `MenuUI.gd`, `PauseMenu.gd`, `SettingsPanel.gd`
  - Общие ядро/мост/рендер: `scripts/BridgeClient.gd`, `MechanismRenderer.gd`, `TerrainField.gd`, `ThemeHelper.gd`
  - Наблюдатель: `scripts/observer/Observer.gd`, `ObserverAgents.gd`, `ObserverCamera.gd`, `ObserverExposure.gd`, `ObserverHUD.gd`, `ObserverMechanisms.gd`, `ObserverRelief.gd`, `PlanetQuadtreeTerrain.gd`
  - UI наблюдателя: `scripts/ui/Loc.gd`, `ObserverAgentCard.gd`, `ObserverChronicle.gd`, `ObserverDawnOverlay.gd`, `ObserverDecision.gd`, `ObserverErrorOverlay.gd`, `ObserverEventFeed.gd`, `ObserverFormat.gd`, `ObserverHints.gd`, `ObserverLegend.gd`, `ObserverMapModal.gd`, `ObserverWelcome.gd`
  - Шейдеры: `shaders/observer_terrain.gdshader`, `shaders/observer_water.gdshader`
  - Текстовые ресурсы (`include_filter`): `assets/CREDITS_CC0.txt`, `../thermobox/presets.py`
  - Примечание: в `TerrainField.gd:5` есть только комментарий `# VoxelChunk.WATER_SURFACE_VOXEL_Y ...`, реальной зависимости от `VoxelChunk` нет.

## Список исключённого и обоснование
Всего недостижимых файлов (без `.godot/` и `.uid`/`.import`): 71 (из них `.gitignore` и `export_presets.cfg` не экспортируются движком). Остальные 69 файлов покрыты `exclude_filter`:

1. **Старый клиент (сцена, воксель/оверворлд/демо, старые модалки UI, 2 шейдера):**
   - `scenes/Main.tscn`, `scripts/Main.gd`
   - `scripts/AssetLibrary.gd`, `scripts/FarFieldTerrain.gd`, `scripts/MechanismDemo.gd`, `scripts/MeshJob.gd`, `scripts/OverworldView.gd`, `scripts/PlayerBody3D.gd`, `scripts/VoxelCatalog.gd`, `scripts/VoxelChunk.gd`, `scripts/VoxelOrganism.gd`, `scripts/VoxelWorldManager.gd`
   - `scripts/ui/AgentCardModal.gd`, `BodyNeedsPanel.gd`, `ChronicleModal.gd`, `ContextualHints.gd`, `DeathRecapModal.gd`, `EventFeedPanel.gd`, `OverworldMapModal.gd`
   - `shaders/terrain_triplanar.gdshader`, `shaders/water_liquid.gdshader`
2. **3D-модели (`assets/models/*`, 36 `.glb` файлов):** использовались только через `AssetLibrary.gd` → `VoxelChunk.gd` в старом клиенте. `assets/CREDITS_CC0.txt` сохранён (`include_filter`).
3. **Smoke/test/screenshot-скрипты (`*Smoke.gd`, `*Test.gd`, `scripts/observer/W24Shot.gd`):**
   - `scripts/SmokeTest.gd`, `scripts/TerrainDeterminismTest.gd`, `scripts/menu/MenuSmoke.gd`, `scripts/observer/ObserverSmoke.gd`, `ObserverUITest.gd`, `ObserverW24Test.gd`, `W24Shot.gd`.
4. **Бэкапы и временные отчёты:** `*.bak` (`PauseMenu.gd.w17.bak`, `Observer.gd.w17.bak`, `ObserverCamera.gd.w17.bak`), `reports/*` (`reports/godot_tmp/ckpt.npz*`), `.godot/*`, `*.tmp`.

## Проверка
Команда:
```powershell
& "C:/Users/ninja/Desktop/Thermobox/venv/Scripts/python.exe" "C:\Users\ninja\.gemini\antigravity-cli\brain\1a0be394-5985-4cbc-8051-488684052858\scratch\verify_export_filter.py"
```
Вывод:
```text
Loaded 29 exclude_filter patterns.
False positives (reachable files matched by exclude_filter): 0
Missed unreachable files: 0
ALL CHECKS PASSED.
```

## Что осталось
- Сборка и запуск релизного exe выполняются лидом: `scripts/build_release.py --skip-python --verify`.
