# W5 — Клиент-наблюдатель: цельная планета без чанков (Hydrogen-W5)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ никакого хардкода!), `docs/night_1114/PLAN_WAVES.md`,
`docs/night_1114/W1_report.md` (там готовые `TerrainField.gd` — детерминированная высота/поля от overworld,
`FarFieldTerrain.gd` — кольца LOD; переиспользуй), `docs/night_1114/W4_report.md` (`MechanismRenderer.gd`).

## Что делаем
Новая главная сцена `godot/scenes/Observer.tscn` + `godot/scripts/observer/*.gd`. Игрок НЕ участвует — смотрит сверху.
1. **Мир «как Astroneer», без кубиков-чанков**: вся планета (overworld W×H клеток по 1000 м) — один бесшовный
   рельеф с LOD по расстоянию до камеры (CDLOD/квадродерево узлов с морфингом вершин между уровнями, без щелей и
   «ступенек»), строится в `WorkerThreadPool`, главный поток только загружает меши (≤2 за кадр). Высота/нормали/цвет —
   из `TerrainField` (детерминизм, без randf). Вода: плоскость уровня жидкости из полей `liquid`/`water`.
   Цвет поверхности — только из физических полей (температура, жидкость, биомасса продуцентов, состав) — никаких палитр
   по названию зоны. Если для цвета нужна физическая величина, которой нет, — сделай нейтральную шкалу и опиши в отчёте.
2. **Камера-«бог»**: пан (WASD/края/перетаскивание ПКМ), зум колесом от ~5 м над землёй до вида всей планеты,
   вращение (Q/E или СКМ), клик по агенту → слежение (F), Esc → отпустить. Плавная, с упором в рельеф.
3. **Сим**: `BridgeClient.gd` (есть) запускает `scripts/godot_server.py --no-player`; цикл: `step` N тиков по
   скорости (пауза/1×/4×/16×/64×; 1 тик = 1 час, базово 1 тик за 2 с реального времени), после шага — `agents_all`
   (W2 добавляет; пока нет — собери из `overworld.agents`/`cell_agents`, деградируй молча).
4. **Агенты**: тела из `MechanismRenderer.build_body_node` по `shape` (W2 отдаёт `body_shape`), позиция на рельефе,
   плавная интерполяция между тиками (ходьба по поверхности, поворот по направлению). LOD: ближе ~300 м — меш тела,
   дальше — точка/иконка-бейдж с цветом по лимитирующему элементу. Над головой при наведении — подпись-действие.
5. **Растения/минералы**: у камеры (радиус ~250 м) — RPC `mechanisms_patch` (W2 добавляет) по квадратам 62.5 м,
   `MechanismRenderer` с MultiMesh; дальше — только цвет рельефа по биомассе. Кэш патчей по ключу, выгрузка далёких.
6. **Минимальный UI** (детальный UI сделает следующий работник, оставь крючки): верхняя полоса — день/час мира,
   скорость, живых агентов, рождений/смертей; клик по агенту → сигнал `agent_selected(id)` и простая карточка
   (RPC `agent`). Строки через `godot/scripts/ui/Loc.gd` (есть от W3), English по умолчанию.
7. `project.godot` → главная сцена Observer.tscn. Старый `Main.tscn` (воксели) не удаляй, просто не главный.
8. Аргументы `-- --screenshot=<abs.png> --step-before-shot=N --cam=orbit|close|follow` для проверок без клавиатуры.

## Файлы
Твои: `godot/scenes/Observer.tscn`, `godot/scripts/observer/**`, `godot/project.godot`, `godot/shaders/observer_*`.
Можно читать и вызывать (НЕ менять): TerrainField.gd, FarFieldTerrain.gd, MechanismRenderer.gd, BridgeClient.gd, ui/Loc.gd.
Python не трогай (W2).

## Проверки
- `<console> --headless --path godot --script res://scripts/observer/ObserverSmoke.gd` (напиши): поднимает сервер, 20 тиков,
  строит LOD, печатает `OBSERVER_SMOKE_OK agents=N lod_nodes=M max_frame_ms=X`.
- Скриншоты (таймаут 120 с): `--cam=orbit` → `docs/night_1114/W5_orbit.png`, `--cam=close --step-before-shot=30` → `W5_close.png`,
  `--cam=follow` → `W5_follow.png`. Посмотри их сам: рельеф с горами/водой, нет щелей, агенты видны.
- Godot: `C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64(_console).exe`. Никакого SendKeys.

Отчёт `docs/night_1114/W5_report.md` (дописывай каждые ~40 мин). Бюджет ~2 ч. НЕ git commit. НЕ delegate_task.
