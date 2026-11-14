# WAVE B (13:55, сдать до 14:20). Правила — `docs/night_1114/WAVE9.md`: НИКАКОГО ХАРДКОДА И УСЛОВНОСТЕЙ, константы физические
с источником; трогать ТОЛЬКО свои файлы; команды ≤40 с (прогоны мира в режиме blocks быстрые: 300 тиков ≈ 9 с); отчёт по ходу.
Python: `venv/Scripts/python.exe`, в bash сначала `unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=C:/Users/ninja/Desktop/Thermobox`.
Godot: `C:/Users/ninja/Desktop/Godot_v4.7.2-stable_win64.exe/Godot_v4.7.2-stable_win64_console.exe`.

Контекст: режим `cfg.blocks` (thermobox/blocks.py + `Sim._init_blocks/_block_choose/_block_after_step` в sim.py) — агенты исполняют
эволюционирующие программы из физических примитивов (SENSE, MOVE, TAKE, RELEASE=отложить вещество в клетку, APPLY_HEAT, COMBINE…).
Строительство = отложенное вещество (`sim.matter_state`: `cm_cid/cm_qty/cm_temp/cm_cohesion` формы (n_cells, 4)), утепление по Фурье;
огонь = окисление нагретого топлива. Включение вручную (лид замерил):
```python
s = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers,diurnal,climate")
s.sim.cfg.blocks = True; s.sim._init_blocks()
```
Замер 300 тиков: alive 97→17 (тик 100)→40; дефолтный режим за то же время 100→510. Отложено ~5 т в 37 клетках; APPLY_HEAT 10 раз, hot_cells 0.

## B1 — почему вымирает популяция в blocks (`thermobox/blocks.py`, функции `_block_*` в `thermobox/sim.py`; тест `tests/test_blocks_sim.py`)
Найди механизм гибели 80 % агентов за первые 100 тиков (причины смерти — события `death` с полем причины/элемента; энергия на EVAL/
SENSE/IF; не едят ли основатели; не тратят ли энергию на перенос массы). Исправь ПРИЧИНУ (ошибка учёта, неверная цена блока по
единицам, программа-основатель, которая не доходит до CONSUME), а не подкруткой. Цены блоков — законы из docstring (Landauer, mgh…):
если цена посчитана в неверных единицах — исправь единицы. Критерий: на сиде 1 к тику 100 живых не меньше половины стартовых, масса и
энергия сходятся (ledger). Добавь тест на это. Отчёт `B1_report.md`.

## B2 — флаг мира `blocks` и RPC отложенного вещества (`thermobox/godot_bridge.py`, `scripts/godot_server.py`; `tests/test_godot_bridge.py`)
(1) `blocks` как post-флаг в `WorldSession.create` (`post_flags`) и в `_attach_world_flags` (после matter-слоя: `sim.cfg.blocks=True;
sim._init_blocks()` если ещё нет). Сервер принимает `--flags ...,blocks` (не в дефолтах). (2) Новый RPC `deposits`: по всем клеткам с
`cm_qty>0` → список `{cx, cy, cid, formula, qty_mol, mass_kg, T_K, cohesion, density_kg_m3, color_rgb}`; масса — через `chem.mass`
и единицы моста (найди, как `mechanisms_patch` переводит количества в кг); плотность и цвет — из `materials.material_properties` и
`optics.compound_rgb` (как для минералов в `mechanisms_patch`); T в K — тем же переводом, что использует мост для температур.
(3) В `overworld`/`status` — сводка `block_stats` (deposited_mass, deposited_cells, hot_cells, opcodes). Тест: мир с blocks,
40 тиков, RPC `deposits` возвращает записи, сумма масс = масса отложенного по `matter_state` (1e-9). Отчёт `B2_report.md`.

## B3 — рендер отложенного вещества (новый `godot/scripts/observer/ObserverDeposits.gd`; в `Observer.gd` только создание узла,
вызов обновления раз в N тиков и `configure` — по образцу `_weather`)
Опрашивает RPC `deposits` (если RPC нет — молча ничего). Каждая запись — насыпь (конус естественного откоса) объёмом V = mass/ρ:
угол откоса из `cohesion` (сыпучее ≈ 30–35°, ссылка: угол естественного откоса сухого песка, напр. Al-Hashemi & Al-Amoudi 2018,
Powder Technol. 330:397; связное — круче), высота/радиус из V и угла; позиция — детерминированно внутри клетки по хэшу (cx,cy,cid);
цвет `color_rgb` (sRGB; Godot сам линеаризует цвет материала — НЕ делай pow 2.2); если `T_K` выше температуры воздуха клетки —
эмиссия по Планку как в `ObserverWeather._blackbody_srgb` (переиспользуй). Проверка: `--check-only`, один `ObserverSmoke` (≤150 с).
Отчёт `B3_report.md`.

## B4 — переключатель режима в меню нового мира (`godot/scripts/menu/MainMenu.gd`, `MenuUI.gd`, `MenuStrings.gd`, `GameConfig.gd`)
Найди, как меню передаёт флаги/параметры серверу (GameConfig → BridgeClient/godot_server). Добавь опцию «Агенты: фиксированные
действия / эволюция программ из физических действий (строительство, огонь)» → добавляет `blocks` к флагам сервера. Строки en/ru.
Проверка: `--check-only` изменённых файлов; `timeout 150 <godot> --headless --path godot --script res://scripts/menu/MenuSmoke.gd`.
Отчёт `B4_report.md`.

## B5 — кроны деревьев (`godot/scripts/MechanismRenderer.gd` только)
Сейчас крона — гладкие сферы, «ватные шарики». Сделай кроны из листовых пластин: кластеры перекрёстных квадов с альфа-срезом
(процедурная маска в шейдере/текстура, сгенерированная кодом), расположенные на концах ветвей; ветви — тонкие сужающиеся цилиндры
от ствола (число = `min(branching, N)`, `# observer:` бюджет). Размеры кроны — `crown_radius_m`, цвет — `color_rgb` (без pow 2.2).
Свет: двусторонние пластины, нормали наружу от центра кроны (мягкое освещение). Проверка: `--check-only`; один `ObserverSmoke`.
Отчёт `B5_report.md`.
