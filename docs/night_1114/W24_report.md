# W24 — понятность для нового игрока

**Итог: сделано и проверено запуском.** Подсказки первого запуска (по одной, в контексте, запоминаются),
карточка агента с объяснением решения из RPC `agent.decision`, легенда цветов, экран «сервер не отвечает».
`ObserverW24Test.gd` → `W24_UI_OK hints=4 legend_rows=22`, `ObserverUITest.gd` → `W11_UI_OK`,
`ObserverSmoke.gd` → `OBSERVER_SMOKE_OK agents=96 lod_nodes=223 max_frame_ms=5.72 on_water=1 bad_y=0`,
`MenuSmoke.gd` → `MENU_SMOKE_OK`. Скриншоты сняты и просмотрены своим зрением (см. §6).

## 1. Чего НЕ сделано (сначала честно)

| что | состояние |
|---|---|
| **Лог сервера** | `BridgeClient` запускает `godot_server.py` через `OS.create_process` — stdout/stderr наследуются, в файл **никто не пишет**. Экран отказа поэтому показывает путь к логу **только если файл непустой**; иначе он честно пишет «файл лога не создан, ошибка — в выводе клиента». Файл `user://godot_server.log` создаётся пустым (место зарезервировано). Чтобы лог реально появился, нужна правка `BridgeClient.gd` (§7). |
| **Клавиши `[L]`/`[M]`** | В `Observer.gd` их не было вообще, хотя вся подсказка/приветствие обещали. Добавил `KEY_L` → хроника, `KEY_M` → карта, `KEY_H` → легенда. Это правка вне списка файлов брифа — строки в §7. |
| **`ObserverSmoke` max_frame_ms** | В брифе W24 порога нет. В этом прогоне 5.72 мс, но в первом прогоне того же дня было **25.58 мс** — разброс от состояния машины (параллельно шли другие агенты), не от моих правок: HUD в smoke не участвует. Не выдаю 5.72 за гарантию. |
| **`--check-only`** | Нельзя (autoload), как и сказано в брифе. Проверка — headless-харнессы + скриншоты. |
| **Скриншот карточки с блоком решения** | Снят (`W24_card.png`), но **блок решения на нём не виден** — карточка открывается до того, как сервер записал трейс (см. §5.2). Блок проверен headless-тестом по реальному payload и по `get_parsed_text()`. |
| **Первый запуск по-настоящему** | `user://settings.cfg` этой машины уже содержал `[hints] shown="speed"` (от прогона W24-теста). Тест сохраняет и восстанавливает секцию, но «чистый первый запуск» на живом клиенте я не воспроизводил — только в харнессе. |

## 2. Что сделано

### 2.1 Подсказки первого запуска — `godot/scripts/ui/ObserverHints.gd` (новый)

По одной, снизу слева, не модальные, не перехватывают ввод. Ключи и момент показа:

| ключ | когда поднимается | о чём |
|---|---|---|
| `click_agent` | первый `status` сессии | ромбики — это тела; клик открывает карточку |
| `speed` | первое нажатие `64x` | тик = час; ряд скоростей; Space — пауза |
| `feed` | первое непустое `events_since` | лента — запись мира; клик переносит камеру |
| `legend` | там же (встаёт в очередь) | цвета = физическое состояние; `[H]` |
| `follow` | первое `set_following` с живым агентом | `[F]`/Esc, зачем следить |
| `death` | первый `status` с `deaths > 0` | смерть — физическое событие, причина в хронике |

Правила: подсказка показывается **один раз за мир**; следующая встаёт в очередь и появляется только после
закрытия текущей (проверено: `second hint waits for the first`). Пока `load_hint_state()` не вызван, HUD
молчит — иначе возвращающийся игрок получил бы подсказки до чтения сохранённого состояния.

**Отключение и запоминание.** Кнопка «Hints: on/off» в верхней панели и «Don't show hints» в самой подсказке
выключают всё; состояние пишется в `user://settings.cfg`:

```ini
[hints]
enabled=true
shown="click_agent,speed,feed,legend"
```

Запись — **merge-write**: `ConfigFile.load()` → правка только секции `[hints]` → `save()`, поэтому
`[ui] language`, `[display]`, `[audio]`, `[input]`, которые пишет `GameConfig`, не теряются (проверено:
после прогона теста файл содержит `[ui] language="en"` и все секции GameConfig).

`GameConfig.gd` **не менял**: бриф разрешал «только поле hints», а `GameConfig.save_settings()` перезаписывает
файл целиком и стёр бы `[hints]`. Владелец секции — `ObserverHints`; это записано в его docstring и в
`ObserverHUD._settings_path()`.

### 2.2 Карточка агента: объяснение решения — `godot/scripts/ui/ObserverDecision.gd` (новый) + правка карточки

Источник — `agent` → `decision` (`godot_bridge.py::_read_decision_trace`). Реальный payload (сид 1, тик 39,
`docs/night_1114/W24_decision_sample.json`):

```
tick 39, chosen_idx 0, 16 кандидатов
chosen: {act: harvest, expected_kJ: 17198.04, sigma_kJ: 91.88, target_cell: [11,20], cid: 8}
reason: {limiting_element: S, energy_hours: 395.5}
```

Карточка теперь начинается с блока (проверено `get_parsed_text()`):

```
Last decision (what it weighed)
Chose harvest — expected 17198 kJ from it
Limiting element S; 395.5 hours of energy left at its basal rate.
What each option was worth to it (expected kJ, ± spread):
  ▶ harvest  17198 kJ ± 91.00  → cell (11, 20)
    harvest  6819 kJ ± 91.00  → cell (11, 20)
    move  3629 kJ ± 71.61  → cell (11, 19)
    consume  812 kJ ± 40.00  → compound 29
    idle  0 kJ ± 10.00
Recorded at tick 19. The agent does not always take the top row: it draws from each option's distribution, so a lower row can win.
```

Важное про честность: `choose_body` берёт `argmax(rng.normal(mu, sigma))` — **это выборка, а не максимум**
(`thermobox/decide_energy.py:1365`). Поэтому текст говорит «ожидал столько», а не «лучшее действие», и
последняя строка прямо предупреждает, что нижняя строка может победить. Если `expected_kJ == null`
(мир не в SI-единицах) — показывается только название действия, без выдуманных кДж.

Порядок блоков изменён: решение — **первым**, выше «Age/Generation/родители» и списка `body/birth`, иначе
до него надо скроллить (на скриншоте видно, что карточка прокручивается). Если трейса нет (старый сервер
или агент ещё не выбирал) — прежний однострочный fallback, без падения.

Имя-подпись `label` (поле есть и в `agents_all`, и в `agent`): заголовок карточки `Piamam — #1, Gen 0`;
в hover-подписи вместо `#21` теперь `Zofe · G0 · harvest · S` (fallback на `#id`, если `label` нет).

### 2.3 Легенда — `godot/scripts/ui/ObserverLegend.gd` (новый), `[H]` или кнопка «Legend»

22 строки, 5 секций. **Каждый цвет сверен с кодом, который рисует**, а не придуман:

| строка | откуда цвет/смысл |
|---|---|
| цвет маркера/тела агента | `ObserverAgents._body_color_from_data` ← `shape.color_rgb` ← `mechanisms.body_shape` → `optics.compound_rgb` (ширина запрещённой зоны под звездой мира) |
| янтарный в карточке | `ObserverAgentCard._rebuild` (`#f59e0b` для `si.limiting_element`) |
| бирюзовое кольцо | `ObserverAgents` `_ring_mat` `Color(0.25, 0.92, 1.0)` |
| рельеф: охра/тёмно-коричневый/зелёный/густо-зелёный/серый/песок/белый/ржавый | `ObserverRelief.surface_color` — `arid_col`, `moist_soil`, `bio_col`, `lush_col`, `rock_col`, `sand_col` (24 м от воды), `frost_col` (< 271.5 K), `hot_col` (> 318 K) |
| вода мелко/глубоко | `shaders/observer_water.gdshader` `u_shallow_color` / `u_deep_color` |
| карта: синий/красный/зелёный | `ObserverMapModal._draw_map` (рампы по фактическому min/max поля) |
| точки агентов белые/жёлтые | там же: `gen == 0` белый, иначе `#facc15` |
| полосы ленты синяя/янтарная/красная | `ObserverEventFeed.COLORS` → `#38bdf8` / `#f59e0b` / `#ef4444` |

Легенда открывается как модальное окно: `Esc` её закрывает (`is_modal_open()`), открытие карты/хроники
её закрывает, и наоборот. `en` и `ru` проверены — нераскрытых ключей 0.

### 2.4 Пустые/ошибочные состояния — `godot/scripts/ui/ObserverErrorOverlay.gd` (новый)

Раньше сервер, который не поднялся, оставлял чёрный вьюпорт и `push_warning` в консоль. Теперь на
`Failed to launch` / `Timed out connecting` / `Bridge not connected` (`Observer._on_bridge_error`) поверх
всего встаёт непрозрачный экран:

```
The simulator is not answering
What failed:
  Timed out connecting to godot_server on 127.0.0.1:18842
Server script: C:/Users/ninja/Desktop/Thermobox/scripts/godot_server.py
Python interpreter: C:/Users/ninja/Desktop/Thermobox/venv/Scripts/python.exe
Port: 18842 on 127.0.0.1
Where to look for the reason:
  C:/Users/ninja/AppData/Roaming/Godot/app_userdata/Thermobox 3D Voxel Sandbox/godot_server.log
What usually helps: make sure the world can be created at all by running the server script
by hand in a terminal (the command above), then press Retry.
[Retry] [Quit]
```

Пути берутся у `GameConfig.server_script_path()` / `python_exe_path()` — те же, которыми спавнит
`BridgeClient`, поэтому сообщение называет ровно те файлы, которые клиент пытался использовать.
`[` в тексте экранируется (`[lb]`), иначе RichTextLabel съел бы путь как тег. `Retry` перезапускает мост,
`Quit` выходит; при успешном коннекте экран снимается сам.

## 3. Файлы

**Созданы:** `godot/scripts/ui/ObserverHints.gd`, `ObserverLegend.gd`, `ObserverDecision.gd`,
`ObserverErrorOverlay.gd`, `godot/scripts/observer/ObserverW24Test.gd` (харнесс),
`godot/scripts/observer/W24Shot.gd` (снятие легенды/экрана отказа без сервера).

**Изменены:** `godot/scripts/observer/ObserverHUD.gd` (панели, кнопка Legend, `load_hint_state`,
`trigger_hint`, `show_server_failure`, сигналы `legend_toggled`/`retry_requested`/`quit_requested`),
`godot/scripts/observer/Observer.gd` (подключение сигналов, `[H]`/`[L]`/`[M]`, экран отказа, `--shot-agent=`),
`godot/scripts/ui/ObserverAgentCard.gd` (блок решения первым, имя в заголовке),
`godot/scripts/ui/Loc.gd` (en+ru: 6 подсказок, 22 строки легенды, 12 строк решения, 11 строк экрана отказа,
подсказки кнопок).

`GameConfig.gd` — **не тронут** (см. §2.1).

## 4. Проверка (реальный вывод)

```
$ godot --headless --path godot --script res://scripts/observer/ObserverW24Test.gd
W24_UI_OK hints=4 legend_rows=22

$ godot --headless --path godot --script res://scripts/observer/ObserverUITest.gd
W11_UI_OK feed=5 chron=5

$ godot --headless --path godot --script res://scripts/observer/ObserverSmoke.gd
OBSERVER_SMOKE_OK agents=96 lod_nodes=223 max_frame_ms=5.72 on_water=1 bad_y=0

$ godot --headless --path godot --script res://scripts/menu/MenuSmoke.gd
MENU_SMOKE_OK
```

`ObserverW24Test.gd` проверяет 33 условия, среди них: подсказка не появляется до `load_hint_state`;
первый `status` поднимает `click_agent`; вторая подсказка ждёт в очереди; ключи попадают в
`user://settings.cfg`; новый HUD с тем же файлом **не переучивает** (0 подсказок) и восстанавливает 4
показанных; кнопка Hints выключает и это пишется в файл; карточка содержит действие, кДж, лимитирующий
элемент, оговорку про распределение и тик, и **не содержит** старого текста «мост пока не передаёт поля
решения»; карточка без трейса не падает и не показывает сырых ключей; легенда ≥ 20 строк, в `en` и `ru`
0 нераскрытых ключей; экран отказа показывает путь к серверу, порт, лог и текст ошибки, кнопка Retry
испускает сигнал, коннект снимает экран.

## 5. Что нашёл по дороге (не мои файлы, не правил)

1. **Клавиш `[L]` и `[M]` не существовало**, хотя приветствие и все подсказки на них ссылались. Добавил в
   `Observer.gd` (мои правки там уже были) — см. §7, если лид захочет откатить.
2. **Трейс решения появляется не сразу**: `agent_state()` после `WorldSession.create` без единого тика
   возвращает `decision.tick = null` — `choose_body` ещё не вызывался. Поэтому скриншот карточки
   (`W24_card.png`) снят с `--step-before-shot=20` и всё равно **без блока решения**: скриншот-машина
   `Observer._init_world_from_overworld` отдаёт кадр по таймауту LOD раньше, чем приходит ответ `agent`
   (видно по индикатору прокрутки — контент карточки длиннее окна). Блок решения проверен headless-тестом на
   реальном payload (`W24_agent_payload.json`) через `get_parsed_text()`.
3. **`[i]` в RichTextLabel карточки выводится буквально** — в блоке решения я оставил только `[color]`,
   иначе в кадре было бы видно `[i]…[/i]`. Тот же баг есть в старом fallback-тексте карточки
   (`obs_agent_why_act` оборачивается в `[i]`) — не мой код, не трогал.
4. **`apply_render_scale()` по-прежнему ругается** при каждом старте: «Can't change the size of a
   SubViewport with a SubViewportContainer parent that has stretch enabled» (`GameConfig.gd:249` → это пункт 4
   брифа W23, не мой).
5. **Параллельно работал W23**: в `godot/scripts/observer/` появились `ObserverExposure.gd`,
   `ObserverWeather.gd`, а в `Observer.gd` — их подключение; в момент моих прогонов `PlanetQuadtreeTerrain.gd`
   был на середине правки («There is already a variable named cam_y declared in this scope»), из-за чего один
   скриншот сцены не снялся. Мои файлы от этого не зависят: харнессы W24 работают без сцены.

## 6. Скриншоты (сняты и просмотрены)

| файл | что видно |
|---|---|
| `W24_hud_close.png` | верхняя панель с новой кнопкой `Legend [H]` в одну строку; подсказка снизу слева с кнопками «Got it» / «Don't show hints» |
| `W24_card.png` | карточка `Piamam — #1, Gen 0` с именем в заголовке, прокручиваемая, кнопка Follow внутри панели (блок решения в кадр не попал — §5.2) |
| `W24_legend.png` | легенда: 5 секций, цветные плашки, прокрутка |
| `W24_server_failure.png` | экран отказа: заголовок, ошибка, оба пути, порт, путь к логу, Retry/Quit |
| `W24_decision_sample.json`, `W24_agent_payload.json` | реальные payload `agent` (сид 1) для проверки и воспроизведения |

## 7. Патчи вне моих файлов (применять лиду)

1. **Лог сервера** — `godot/scripts/BridgeClient.gd:80`, заменить
   `return OS.create_process(python_exe, args, false)` на запуск с перенаправлением:
   `OS.execute(python_exe, args, [], true)` (блокирует — не годится) либо `OS.create_process` с
   `FileAccess`-дескриптором не поддерживается в 4.7. Рабочий вариант: запускать сервер через обёртку
   `cmd /c "<python>" -B "<server>" ... > "<log>" 2>&1` (`OS.create_process("cmd", ["/c", cmdline])`), путь
   лога передавать из `Observer._open_server_log()`. Тогда экран отказа начнёт показывать живой лог.
2. Если клавиши `[L]`/`[M]` из §5.1 не нужны — удалить три ветки в `Observer._unhandled_input`
   (`KEY_H`, `KEY_L`, `KEY_M`); легенда останется доступна кнопкой.
