# Thermobox -> Godot 4 Port Guide (`thermobox.rpc.v1`)

Этот документ описывает готовый детерминированный Python-мост ([`thermobox/godot_bridge.py`](../thermobox/godot_bridge.py)), headless IPC-сервер ([`scripts/godot_server.py`](../scripts/godot_server.py)) и наблюдатель поколений ([`scripts/observe.py`](../scripts/observe.py)) для первого осмысленного играбельного прототипа на Godot 4.

## 1. Архитектурный принцип (ENGINE_HANDOFF §8 & §13)

1. **Авторитетный мир живёт только в Python `Sim`**.
   Godot 4 выступает как тонкий клиент отображения и ввода игрока. Все законы сохранения (`ledger()`: масса, элементы CHNOPS, энергия + диссипативное тепло `energy_heat`) и эволюционная логика остаются в `Thermobox`.
2. **UI-метрики strictly read-only (§13)**.
   `derive_agent_stats` вычисляет физические величины СИ (`si`) и реверсивные TRPG-статы формата `x/128 # y` (`trpg`) поверх состояния `Sim`, **без обратного влияния** на физику, уроны или метаболизм.
3. **JRPG Overworld + локальные сцены чанков (§8)**.
   Глобальная сетка `overworld` используется для карты, климата, плотности биомассы и движения по миру; при входе в клетку `(cx, cy)` сцена локального чанка (`grid_size` от `4` до `64`, по умолчанию `16`) восстанавливается детерминированной чистой функцией `reconstruct_chunk(...) + delta_journal`. Порядок обхода чанков не влияет на генерацию рельефа и пропсов (`SplitMix64` вместо `hash()`).

---

## 2. Запуск IPC-сервера из Godot 4

Сервер поддерживает newline-delimited JSON (по одному JSON-объекту на строку) в режимах `stdio` и `tcp`:

```powershell
# Вариант A: Godot OS.execute_with_pipe / Subprocess (stdio)
venv\Scripts\python.exe -B scripts/godot_server.py --seed 1 --size small --mode stdio

# Вариант B: Локальный TCP-сокет (удобно для отладки и отдельного инспектора)
venv\Scripts\python.exe -B scripts/godot_server.py --seed 1 --size small --mode tcp --host 127.0.0.1 --port 8765

# Загрузка с чекпоинта (.npz + автоматический sidecar .bridge.json с delta_journal)
venv\Scripts\python.exe -B scripts/godot_server.py --load path/to/world.npz --mode stdio
```

Аргументы CLI (`scripts/godot_server.py`):
- `--seed <int>` (default `1`)
- `--size <str>` (default `small`)
- `--agents <int>` (optional)
- `--load <Path>` (загрузка сохранённого `.npz`)
- `--no-player` (наблюдательный режим без игрока)
- `--mode {stdio,tcp}` (default `stdio`)
- `--host <str>` (default `127.0.0.1`), `--port <int>` (default `8765`)

Необязательное поле `"id"` в запросе возвращается в ответе как есть для сопоставления асинхронных вызовов. При ошибке сервер возвращает `{"ok": false, "error": "<ExcType>: <msg>"}`.

---

## 3. Спецификация JSON-RPC команд (`WorldSession.rpc`)

| `cmd` | Аргументы запроса | Ответ (`data` / поля) | Назначение |
|---|---|---|---|
| `ping` | — | `{"ok": true, "schema": "thermobox.rpc.v1", "tick": int}` | Проверка живости канала |
| `status` | — | `thermobox.status.v1`: `tick`, `alive`, `births`, `deaths`, `violent_deaths`, `trades_total`, `max_generation`, `mean_generation`, `mean_energy`, `ledger` (`mass_drift`, `max_elem_rel_err`, `energy_balance_err`) | HUD-телеметрия и контроль законов сохранения |
| `step` | `ticks` (`int=1`) | `thermobox.status.v1` | Прогон мира на `N` тиков |
| `overworld` | — | `thermobox.overworld.v1`: `width`, `height`, `zone_names`, `biome_names`, `food_cid`, `element_symbols`, `terrain` (`elevation`, `river`, `roughness`, `temperature`, `moisture`, `temperature_K`, `insol`, `liquid`, `water`, `coast`, `biome`, `zone_label`), `planet`, `bio_total`, `agent_density`, `agents` | Глобальная карта JRPG и распределение популяций |
| `chunk` | `cx`, `cy`, `grid_size=16` (`4..64`), `apply_deltas=true` | `thermobox.chunk.v1`: `chunk_seed`, `world_seed`, `chem_hash`, `coords`, `grid_size`, `zone_id`, `zone_name`, `tiles`, `props`, `actors`, `deltas_applied`, `conservation` (`bio_initial`, `bio_remaining`, `bio_taken`, `bio_error`, `cid_balance_error`) | Детерминированная реконструкция локальной сцены |
| `delta` | `cx`, `cy`, `delta` (`dict`) | `thermobox.chunk.v1` | Запись локальной дельты в `delta_journal` и получение обновлённого чанка |
| `player` | — | `thermobox.player.v1`: `tick`, `player_idx`, `food_cid`, `food_formula`, `milestones`, `view`, `derived`, `chunk` | Полный кадр игрока: локальный обзор `Sim`, SI/TRPG статы, формулы и текущий чанк |
| `agent` | `agent_idx` | `derive_agent_stats(...)` | Инспекция любого видимого агента (в т.ч. поколение и SI/TRPG) |
| `action` | `action` (`dict`), `auto_step=false` | `thermobox.action_ack.v1`: `accepted`, `step`, `player` | Отправка действия игрока (+ опциональный тик `Sim`) |
| `save` | `path` (`str`) | `{"ok": true, "path": "<path>"}` | Сохранение `<path>` (`.npz`) + `<path>.bridge.json` (включая поколения и `delta_journal`) |
| `load` | `path` (`str`) | `thermobox.status.v1` | Загрузка `<path>` (`.npz` + `.bridge.json`) в активную сессию (F9) |
| `quit` | — | `{"ok": true, "quit": true}` | Корректное завершение IPC-сервера |

---

## 4. Контракт локальных чанков: `f(seed, coords) + delta_journal`

`reconstruct_chunk(world_seed, chem_hash, cx, cy, cell_snapshot, deltas=(), grid_size=16)` строит сцену из:
- `seed = mix_seed("thermobox_chunk_v1", world_seed, chem_hash, cx, cy)` (64-битный `SplitMix64`);
- актуального снимка клетки `Sim` (`bio`, `stock`, `waste`, геология, локальные агенты);
- локального журнала дельт `delta_journal[(cx, cy)]`.

Поддерживаемые операции `delta["op"]`:
1. `{"op": "harvest_flora", "prop_id": "flora:cx:cy:k", "qty": float}` — уменьшает ресурс пропса флоры и учитывает `bio_taken`.
2. `{"op": "take_drop", "prop_id": "drop:..." | "pdrop:...", "qty": float}` — уменьшает наземный дроп и учитывает `taken_by_cid`.
3. `{"op": "drop_item", "cid": int, "qty": float, "lx": int, "ly": int}` — создаёт детерминированный `player_drop` и учитывает `added_by_cid`.

Поле `conservation` в каждом ответе `chunk` позволяет клиентским тестам Godot убедиться, что `bio_error == 0` и `cid_balance_error == 0` для всех `cid`. На диске сохраняются только непустые дельты в `<checkpoint>.bridge.json`, поэтому размер сохранения пропорционален изменениям игрока, а не числу посещённых чанков.

---

## 5. Единый словарь действий игрока (`ACTION_NAME_BY_ID`)

`normalize_action` принимает либо числовой ID (`0..14`), либо строковое имя:

| ID | Имя | Доп. поля | Описание |
|---:|---|---|---|
| `0` | `idle` | — | Бездействие |
| `1` | `move` | `dir: [dx, dy]` (или `dx`, `dy`) | Перемещение в соседнюю клетку |
| `2` | `harvest` | `qty?` | Сбор биомассы в клетке |
| `3` | `react` | `recipe?`, `qty?` | Запуск внутренней химической реакции |
| `4` | `offer` | `give_cid`, `give_qty`, `want_cid`, `want_qty` | Выставить торговое предложение |
| `5` | `accept` | `target_id?` | Принять торговое предложение |
| `6` | `store` | `cid`, `qty` | Отложить соединение в запас клетки/тела |
| `7` | `consume` | `cid`, `qty` | Потребить соединение (топливо / нутриент) |
| `8` | `invest` | — | Вложение в статус / потомство |
| `9` | `explore` | `dir?` | Разведка / обучение среде |
| `10` | `seize` | `target_id` | Силовое изъятие / атака |
| `11` | `imitate` | `target_id` | Имитация поведения/рецептов соседа |
| `12` | `rest` | — | Восстановление / базовый покой |
| `13` | `mate` | `target_id?` | Кооперация / размножение |
| `14` | `tell` | `target_id?`, ... | Передача информации |

При смерти игрока `submit_action` автоматически вызывает `sim.succeed_player()` для преемственности поколения.

---

## 6. UI-контракт: SI + Reverse-TRPG `x/128 # y`

В `derived`:
- **`si`**:
  - `physical_units`, `parcel_moles`, `cell_edge_m`, `age_ticks`, `ticks_per_day`
  - `energy_engine`, `energy_cap_engine`, `energy_kJ`, `energy_cap_kJ`
  - `bmr_kJ_per_day`, `walk_cost_kJ_per_km`
  - `elemental_mass_kg`, `dry_mass_kg`, `water_mass_kg`, `phi`, `limiting_element`, `body_ratios` (`C/H/N/O/P/S`)
- **`trpg`**: словарь объектов вида `{"score": x, "scale": 128, "raw": y, "unit": str, "label": str, "text": "x/128 # y"}`:
  - 16 генетических осей (`STR`, `END`, `DEX`, `INT`, `PER`, `WIS`, `CHA`, `TRU`, `AGG`, `RSK`, `MET`, `ASM`, `MEM`, `FEC`, `CAR`, `LON`)
  - `VIT` (интегральная витальность `phi * health` с сырой элементной массой `kg`)
  - `STA` (энергетический запас по `energy_cap` с сырой энергией `kJ` или `u`)

---

## 7. Бюджет GPU / VRAM (1 GB / 4 GB) и потоковая подгрузка сцен

Для плавной работы прототипа Godot 4 на машинах от 1 GB VRAM (и целевом профиле 4 GB VRAM):
1. **Загружайте `overworld` один раз на старте** (плюс дельты или редкое обновление карты мира) — геометрия оверворлда фиксированного размера сетки `width x height`.
2. **Держите LRU-кэш активных чанков** (например, 9 чанков `3x3` вокруг игрока в 2D/2.5D или активный чанк + 4 соседа при `grid_size=16`). Удаляйте узлы и меши вышедших из окна чанков: состояние всегда можно мгновенно пересоздать через `chunk(cx, cy)`.
3. **Инстансинг пропсов (`MultiMeshInstance2D` / `MultiMeshInstance3D`)**: группируйте `flora` (`variant 0..3`) и `rock` по тайлам без уникальных текстур на каждый инстанс.
4. **Защита от Vulkan/GPU-конфликтов при Python-тестах**: при запуске Taichi GPU-проверок всегда используйте обёртку [`scripts/gpu_run.py`](../scripts/gpu_run.py) — если на машине запущены 3D-приложения/игры (`steam.exe` и т.п.), `gpu_run.py` безопасно пропускает Vulkan-выполнение во избежание сбоя видеодрайвера.

---

## 8. Готовый 3D-клиент Godot 4.7 (`godot/`) и быстрая проверка

В директории [`godot/`](../godot/) расположен 3D тонкий клиент Godot 4.7 (`GL Compatibility` / OpenGL3) — воксельная песочница + симуляция химии Thermobox:
- [`godot/scenes/Main.tscn`](../godot/scenes/Main.tscn) + [`godot/scripts/Main.gd`](../godot/scripts/Main.gd): полноэкранный 3D-вьюпорт мира с минималистичным игровым HUD (панель режима Выживание/Креатив, миникарта, капсула HP/кДж/CHNOPS, 9-слотовый хотбар, лента уведомлений и модальные окна `[B]` Каталог, `[Tab]` Наука/TRPG/Цели, `[E]` Взаимодействие с объектами и `[F1]` Справка).
- [`godot/scripts/VoxelWorldManager.gd`](../godot/scripts/VoxelWorldManager.gd): потоковый стриммер чанков `3×3` (`STREAM_RADIUS = 1`), стартовый лагерь с функциональными постройками и хим-кластером (`C2H6O`, сера `S`, катализатор), цикл дня/заката/ночи, осыпающийся песок, `RigidBody3D` осколки, экзотермические цепные реакции и таяние снега в `H2O`, сохранение/загрузка `.voxel.json`.
- [`godot/scripts/VoxelChunk.gd`](../godot/scripts/VoxelChunk.gd): генератор чанков `16×24×16` с билинейной сшивкой краёв, отсечением скрытых граней, `StaticBody3D` trimesh-коллайдерами и спавном CC0 `.glb` ассетов.
- [`godot/scripts/PlayerBody3D.gd`](../godot/scripts/PlayerBody3D.gd): контроллер персонажа (`CharacterBody3D`) с гравитацией, прыжками, плаванием в воде, полётом в Креативе (`F` / двойной `Space`), камерой со spring-arm коллизией (3-е/1-е лицо) и 3D-рейкастом (`PhysicsRayQueryParameters3D`).
- [`godot/scripts/AssetLibrary.gd`](../godot/scripts/AssetLibrary.gd) + [`godot/assets/models/`](../godot/assets/models/): 36 проверенных CC0-моделей Quaternius (люди, животные, деревья, постройки, предметы) и процедурная анимация скелета гуманоидов.
- [`godot/scripts/VoxelCatalog.gd`](../godot/scripts/VoxelCatalog.gd): реестр блоков, структур и спавнеров, карты наград CHNOPS/`C2H6O` и горячие слоты.
- [`godot/scripts/BridgeClient.gd`](../godot/scripts/BridgeClient.gd) и [`godot/scripts/SmokeTest.gd`](../godot/scripts/SmokeTest.gd): JSON-lines RPC мост с Python Sim и headless E2E-проверка.

Управление: `WASD` (ходьба + `Shift` бег), `Space` (прыжок / плавание / 2x `Space` полёт в Креативе), `Стрелки` / средняя кнопка / `L` (захват мыши — камера), `Колесо` / `V` (3-е/1-е лицо), `ЛКМ` (сломать воксель / добыть / NPC), `ПКМ` (поставить блок / постройку / моба), `1..9` (хотбар), `B` (каталог), `E` (взаимодействие с объектом), `G` (поджечь), `C` (съесть `C2H6O`), `R` (реакция ΔG / explore), `F2` (Выживание/Креатив), `F` (полёт в Креативе), `T` (время суток), `Tab` (наука/TRPG/цели), `P` (ИИ-автопилот), `Enter` (старт/пауза симуляции), `F5`/`F9` (сохранить/загрузить), `F1` (справка).

```powershell
# Интерактивный запуск прототипа Godot 4 (автоматически поднимает Python Sim):
godot.exe --path godot --rendering-driver opengl3

# Headless E2E-тест протокола Godot <-> Python Sim:
godot_console.exe --headless --path godot --script res://scripts/SmokeTest.gd

# Чистая headless-хроника поколений без Godot:
venv\Scripts\python.exe -B scripts/observe.py --seed 1 --size small --ticks 400 --every 100 --out-json reports/chronicle_s1.json --out-svg reports/overworld_s1.svg
```
