# H3 Report — Surface Color from World Data

## Что изменил

- `godot/scripts/TerrainField.gd`:
  - Строки 13–116 (`set_from_overworld`): извлекаются из данных мира `solvent_melt_k` и `solvent_boil_k` (`planet.solvent.solvent.mp_K` / `bp_K` или `melt_K` / `boil_K`, без подстановки `273.15`), опциональный цвет льда растворителя `_solvent_ice_col` (`ice_rgb` / `solid_rgb` / `color_rgb`), температурный диапазон планеты `planet_t_span_k` (`T_range` / `T_max_K - T_min_K`), цвет продуцентов `producer_rgb`, биомасса `bio_kg` и минеральный цвет клеток `terrain.mineral_rgb` (по умолчанию нейтральный серый `Color(0.5, 0.5, 0.5, 1.0)`).
  - Строки 148–232 (`_fill_color_grid`, `set_cell_mineral_color`, `sample_mineral_color`, `sample_bio_kg`, `canopy_cover_from_bio_kg`, `frost_scale_k`): билинейная выборка минерального цвета и `bio_kg`, общая физическая формула доли кроны по Беру–Ламберту из W26 (`1 - exp(-sigma_bio / 0.55)`), масштаб замерзания из `planet_t_span_k` (или `bp_K - mp_K`).
  - Строки 491–513 (`surface_color`): удалена земная палитра (`arid_col`, `moist_soil`, `rock_col`, `sand_col`, `bio_col (0.24, 0.52, 0.28)`, `frost_col`, `hot_col`) и ручные рампы (`bio/18.0`, `(slope-0.18)*2.2`, `273.15`, `325.0`). Цвет строится из `mineral_rgb` с затемнением от влажности/погружения, смешением с `producer_rgb` по `canopy_cover_from_bio_kg` и затуханием на крутых склонах, и инеем при `temp_k < solvent_melt_k` (цвет льда из оптики растворителя при наличии, иначе цвет минерала — без выдуманного белого).

- `godot/scripts/observer/ObserverRelief.gd`:
  - Строки 23–24, 70–130 (`_producer_col`, `update_bio_from_overworld`, `_cell_canopy_cover`, `_update_composite_pixel`, `set_cell_mineral_color`): убран дефолтный земной зелёный `Color(0.28, 0.48, 0.28)` (заменён на нейтральный серый + флаг `_has_producer_col`), `_cell_canopy_cover` делегирует в `TerrainField.canopy_cover_from_bio_kg`, `set_cell_mineral_color` синхронизирует цвет минерала и в `field`.
  - Строки 212–237 (`surface_color`): удалена земная палитра (`arid_col`, `moist_soil`, `rock_col`, `dark_cliff`, `sand_col`, `seabed_col`, `frost_col`, `hot_col`), убраны пороги `271.5 K` / `318.0 K` и эвристика `bio * 600.0`. Используются только данные мира: `field.sample_mineral_color`, затемнение от влажности/погружения, `_producer_col` по доле кроны (без выдуманного зелёного), и иней при `temp_k < field.solvent_melt_k` (цвет льда растворителя если есть, иначе `mineral_col`).

## Что проверил

1. `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe --headless --path godot --check-only --script res://scripts/TerrainField.gd`
   - Вывод: `Godot Engine v4.7.2.stable.official.ed1daf0bf - https://godotengine.org`, exit code `0`.
2. `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe --headless --path godot --check-only --script res://scripts/observer/ObserverRelief.gd`
   - Вывод: `Godot Engine v4.7.2.stable.official.ed1daf0bf - https://godotengine.org`, exit code `0`.

## Что осталось

- `godot_bridge.py` (`overworld_snapshot`) пока не передаёт отдельный `ice_rgb`/`solid_rgb` для твёрдой фазы растворителя и `terrain.mineral_rgb` на старте до загрузки `mineral_pieces` (в этом случае используется нейтральный серый и цвет минерала без выдуманного белого, как задано).
- Визуальная проверка в запущенном Observer-клиенте (на усмотрение лида).
