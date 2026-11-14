# H13 Report — Оставшиеся условности аудита E в достижимых релизных файлах

Пересечение графа достижимости из `docs/night_1114/H9_report.md` (37 файлов Godot, достижимых из `MainMenu.tscn` / `Observer.tscn`, плюс `thermobox/godot_bridge.py`) со списком условностей из `docs/night_1114/E_hardcode_audit.md`.
Не трогались: `thermobox/climate.py`, `godot/scripts/ui/Loc.gd` (H14), `godot/scripts/menu/**`, `godot/export_presets.cfg`.

## Таблица пересечения аудита E и достижимых файлов

| Пункт аудита | Где в достижимом коде | Статус | Что сделано / почему осталось |
|---|---|---|---|
| A15 | `godot/scripts/observer/ObserverAgents.gd:12,159-163` | **Исправлен сейчас** | Убрана земная эталонная масса `REF_MASS_KG = 60.0`; `_ref_mass_kg` вычисляется как медиана `mass_kg` живых агентов текущего мира в `sync_agents()`. |
| A16 / B68 | `godot/scripts/observer/ObserverAgents.gd:344-358`, `godot/scripts/MechanismRenderer.gd:328-350` | **Исправлен сейчас** | Убраны выдуманные гуманоидные пропорции при отсутствии `body_shape` (`0.24/0.72/0.08/0.65, n_supports=2`); без данных рендерится нейтральная сфера `SphereMesh` (r=0.35 м). |
| A35 | `godot/scripts/TerrainField.gd:491-513`, `godot/scripts/observer/ObserverRelief.gd:212-237` | Исправлен ранее (H3) | Используются `mineral_rgb`, `producer_rgb`, `bio_kg` и `solvent_melt_k` из данных мира. |
| A35 / A39 (аналог в Observer) | `godot/scripts/ui/ObserverLegend.gd:82-90,137-190`, `godot/scripts/observer/ObserverHUD.gd:382` | **Исправлен сейчас** | Убраны хардкодные земные зелёные/белые/песочные цвета в легенде рельефа; добавлен `set_world_colors(ov)` из `ObserverHUD.set_overworld(ov)` (цвет минералов, продуцентов и льда растворителя мира, нейтральный серый до загрузки). |
| A39, A80 | `godot/scripts/ui/Loc.gd` | Осталось (H14) | Файл `Loc.gd` закреплён за задачей H14. |
| A48 / B30 | `thermobox/godot_bridge.py:726,1509-1511`, `godot/scripts/TerrainField.gd:12,41,508` | **Исправлен сейчас** | Убран дефолт `288.15` K: в `godot_bridge.py` (`reconstruct_chunk` и `overworld_snapshot`) используется `T_range` планеты или `None`; в `TerrainField.gd` `planet_mean_t_k = NAN` и проверка `is_finite(temp_k)` перед наложением инея. |
| A50 / A78 | `godot/scripts/ui/ObserverFormat.gd:69-77`, `godot/scripts/ui/ObserverAgentCard.gd:185-190,230`, `godot/scripts/observer/ObserverHUD.gd:354` | **Исправлен сейчас** | `ObserverFormat.reserve_hours` больше не делит `bmr_kJ_per_day` на `24.0` (мост умножает BMR на `ticks_per_day`); используется `ticks_per_day` из `si` / `ObserverHUD` (или `null` / тики без выдуманных 24 ч/сут). |
| A59 / B31 | `thermobox/godot_bridge.py` | Исправлен ранее (H4) | `objectives` и `e_goal` уже удалены из `player_state()`. |
| A62 / A81 / B32 | `thermobox/godot_bridge.py:687`, `godot/scripts/ui/ObserverFormat.gd:101-112,163`, `godot/scripts/ui/ObserverAgentCard.gd:269,351` | **Исправлен сейчас** | Мост передаёт `trpg_order` в `derive_agent_stats`; `ObserverFormat.trpg_order()` и `ObserverAgentCard` читают порядок осей из моста вместо обрезанной константы `TRPG_ORDER` (теперь видны все 18 осей, а не 12). |
| A74 / A75 | `godot/scripts/ui/ObserverFormat.gd:236-243` | **Исправлен сейчас** | `ObserverFormat.format_event()` больше не возвращает `""` для неизвестных типов событий (из-за чего `ObserverEventFeed` молча их отбрасывал), а форматирует их по `type` и `agent_ref`/`text`. |
| B20, B21, B22, B27 | `thermobox/godot_bridge.py` | Исправлен ранее (H4) | `_compound_melt_K`, `_compound_color`, `_ELEM_NATURAL_RGB` и `liquid=0.3` уже удалены. |
| B23–B26, B28, B29, B33 | `thermobox/godot_bridge.py` | Осталось (тяжесть B) | Внутренние/устаревшие поля для старого воксельного клиента (`reconstruct_chunk`, `biome_names`). |
| B66, B67 | `godot/scripts/MechanismRenderer.gd:148-235` | Осталось (тяжесть B) | Визуальные зажимы пропорций и дефолтный цвет ствола у процедурных продуцентов. |

## Что проверено

1. `tests/test_godot_bridge.py`:
   ```powershell
   Set-Location C:\Users\ninja\Desktop\Thermobox; $env:PYTHONPATH='C:\Users\ninja\Desktop\Thermobox'; .\venv\Scripts\python.exe -m pytest -q tests\test_godot_bridge.py -x
   ```
   Вывод: `10 passed in 1.90s` (exit code `0`).

2. Godot `--check-only` для всех 7 изменённых `.gd` файлов (`C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe --headless --path godot --check-only --script ...`):
   - `OK: res://scripts/TerrainField.gd`
   - `OK: res://scripts/MechanismRenderer.gd`
   - `OK: res://scripts/observer/ObserverAgents.gd`
   - `OK: res://scripts/observer/ObserverHUD.gd`
   - `OK: res://scripts/ui/ObserverFormat.gd`
   - `OK: res://scripts/ui/ObserverAgentCard.gd`
   - `OK: res://scripts/ui/ObserverLegend.gd`
   (exit code `0`, `SCRIPT ERROR` отсутствуют).
