class_name Loc
extends RefCounted

static var lang: String = "en"

const STRINGS: Dictionary = {
	"en": {
		# General / Common
		"close": "Close",
		"cancel": "Cancel",
		"dismiss": "Dismiss",
		"disable_hints": "Disable Hints",
		"unknown": "Unknown",
		"empty": "empty",
		"none": "—",
		"day_hour": "Day %d • %02d:00 (t=%d)",
		"tick_hour_note": "1 tick = 1 hour",
		"alive_short": "Alive:%d",

		# Top-left Zone & Time Bar
		"zone_default": "Plain",
		"mode_surv": "Surv [F2]",
		"mode_crea": "Crea [F2]",
		"play": "Play [Enter]",
		"pause": "Pause [Enter]",
		"tod_day": "Day [T]",
		"tod_dusk": "Dusk [T]",
		"tod_night": "Night [T]",
		"tod_dawn": "Dawn [T]",

		# Top-center Aim Banner
		"aim_default": "[LMB] Harvest  [RMB] Place  [R] React",
		"tool_dig": "Dig",
		"tool_flatten": "Flatten",
		"aim_voxel": "%s • %.1fK • %s ×%.2f | [LMB] %s [RMB] +%s [X] [R]",
		"aim_actor": "Organism #%d (Gen %d) | [LMB] Inspect [E] Lab",
		"aim_prop": "%s | [LMB] %s | [RMB] +%s [E]",
		"aim_free": "%s: %s (%s) • %.1fK | [LMB] [RMB] [X] [R] [E]",
		"flora_lbl": "Flora",
		"mineral_lbl": "Mineral",

		# Top-right Reverse-TRPG HUD
		"hud_lim": "Lim:%s",
		"hud_phi": "φ=%.2f",
		"hud_bmr_h": "%.1fh BMR",
		"btn_map": "Map [M]",
		"btn_chronicle": "Chronicle [L]",
		"btn_catalog": "Compounds [B]",
		"btn_science": "Science [Tab]",
		"btn_lab": "Lab [E]",
		"btn_menu": "Menu [Esc]",
		"goals_fmt": "Goals %d/%d: %s",
		"goals_all_done": "All natural goals met!",

		# Causal Tooltips for Reverse-TRPG Stats
		"tt_vit": "VIT (Structural Vitality): %d/128 (# %.2f kg)\nBody mass = dry %.2f kg + water %.2f kg\nLimiting element: %s (Liebig φ = %.3f)\nElement ratios (body/birth): %s",
		"tt_sta": "STA (Energy Store): %d/128 (# %.1f kJ)\nStored: %.1f / %s kJ\nBasal metabolism (BMR): %.1f kJ/day (%.2f kJ/h)\nReserve at BMR: %.1f hours\nWalk cost: %.1f kJ/km",
		"tt_axis": "%s: %d/128 (# %.3f)\nRead-only readout of physical state & genome.\nMass: %.2f kg | BMR: %.1f kJ/day | Walk: %.1f kJ/km",

		# Body Needs Panel (Left)
		"needs_title": "Body Needs (Liebig)",
		"needs_limiting": "Limiting: %s  (φ = %.2f)",
		"needs_to_phi1": "To φ=1.00: +%.0f%% %s",
		"needs_to_fission": "To fission (2×): +%.0f%% %s",
		"needs_fission_ready": "Fission threshold reached (≥2×)",
		"needs_energy_hrs": "Energy: %.1f h at BMR (%.0f kJ)",
		"needs_energy_low": "LOW ENERGY: %.1f h left!",
		"needs_compass": "Nearest %s / bio: %s (%d km)",
		"needs_compass_here": "Best local bio/stock: here (0 km)",
		"needs_btn_harvest": "Harvest %s",
		"needs_btn_consume": "Consume [C]",
		"needs_btn_map": "Show on Map",

		# Overworld Map Modal
		"map_title": "World Map (Overworld) [M]",
		"map_legend": "Legend",
		"map_lens_biomes": "Biomes",
		"map_lens_temp": "Temp (K)",
		"map_lens_bio": "Biomass",
		"map_lens_agents": "Agents",
		"map_lens_elem": "Prospect",
		"map_lens_elev": "Elevation",
		"map_leg_biomes": "Terrain zones, rivers (blue), ocean",
		"map_leg_temp": "240 K (cold, blue) — 300 K (green) — 360+ K (hot, red)",
		"map_leg_bio": "Producer biomass: 0 — %s (bright green)",
		"map_leg_agents": "Agent density: 0 — %d agents/cell (cyan/gold)",
		"map_leg_elem": "Liebig prospect for %s: biomass + water + T",
		"map_leg_elev": "Elevation (dark low — bright high) & water",
		"map_cell_hdr": "Cell (%d, %d) — %s",
		"map_cell_stats": "Temp: %.1f K (%.1f °C)\nElev: %.2f | Water: %s | River: %.2f\nBiomass: %s\nAgents here: %d",
		"map_cell_agents": "Agents in cell:",
		"map_cell_no_agents": "No agents in this cell.",
		"map_btn_go": "Go There (Walk)",
		"map_btn_stop_walk": "Stop Walking (%d,%d)",
		"map_walking_status": "Walking to (%d,%d) — %d km left",
		"map_arrived": "Arrived at (%d, %d)",
		"map_meta": "Cell (%d, %d) • %s • Alive: %d",
		"yes": "Yes",
		"no": "No",

		# Event Feed (Right Column)
		"feed_title": "World Events",
		"feed_empty": "No recent events.",
		"ev_birth": "Birth: #%d (Gen %d)",
		"ev_death": "Death: #%d (%s)",
		"ev_trade": "Trade: #%d ↔ #%d",
		"ev_gen": "New generation: Gen %d",
		"ev_shortage": "Liebig shortage: %s (φ=%.2f)",
		"ev_low_energy": "Low energy: %.1f h left!",
		"ev_player_death": "Organism died (%s)",
		"ev_note": "Event",

		# Chronicle Modal
		"chron_title": "World Chronicle [L / N]",
		"chron_filter_all": "All",
		"chron_filter_births": "Births",
		"chron_filter_deaths": "Deaths",
		"chron_filter_trades": "Trades",
		"chron_filter_notes": "Notes",
		"chron_empty": "No recorded events yet.",

		# Agent Card Modal
		"agent_title": "Organism #%d (Gen %d)",
		"agent_loading": "Querying simulator for agent #%d...",
		"agent_meta": "Age: %dd %dh (%d ticks) | Parent: #%s | Pos: (%d, %d)\nAction: %s | Limiting: %s (φ=%.3f)",
		"agent_body_hdr": "Body Composition (CHNOPS):",
		"agent_body_mass": "Total: %.2f kg (dry %.2f kg, water %.2f kg)",
		"agent_stats_hdr": "Reverse-TRPG Readout (x/128 # y):",
		"agent_btn_offer": "Offer Barter",
		"agent_btn_imitate": "Imitate",
		"agent_btn_seize": "Seize",
		"agent_btn_map": "Locate on Map",

		# Death & Succession Modal
		"death_title": "End of Life Cycle",
		"death_cause": "Cause of death: %s",
		"death_summary": "Lived: %dd %dh (%d ticks)\nGeneration: %d | Children: %d | Lineage Score: %d\nMeals: %d | Trades: %d | Harvests: %d",
		"death_btn_succeed": "Continue as Descendant",
		"death_btn_chronicle": "View Chronicle",
		"death_succeeded": "Succeeded by descendant organism!",

		# Contextual Hints (First 10 Minutes)
		"hint_welcome_title": "You are a Physical Organism",
		"hint_welcome_body": "Your body is built from real elements (C, H, N, O, P, S). Stats on the top-right (x/128 # y) are read-only SI sensors—hover them to see why each number is what it is.\nWatch your Limiting Element (Liebig's Law) on the left.",
		"hint_hunger_title": "Metabolic Deficit Detected",
		"hint_hunger_body": "Your energy reserve or limiting element φ is dropping. Harvest local flora/voxels with [LMB] or press [C] to consume fuel from your hold. Use [M] to find biomass-rich cells.",
		"hint_trade_title": "Barter Without Money",
		"hint_trade_body": "Organisms trade compounds based on their own Liebig deficits. Click any nearby organism to inspect their limiting element and offer a mutually beneficial trade.",
		"hint_death_title": "The World Lives & Dies",
		"hint_death_body": "An organism just died nearby—leaving its elemental mass behind. Press [L] anytime to read the World Chronicle.",

		# Catalog, Science, Lab, Settings, Help, New World
		"cat_title": "Sim.chem Compound Catalog (assign slot [%d])",
		"sci_title": "Science: Thermodynamics (SI), TRPG & Life State",
		"lab_title": "Matter, Reactions & Organism Lab [E]",
		"set_title": "Menu & Simulation Settings",
		"set_resume": "Resume [Esc]",
		"set_autopilot": "AI Autopilot: %s [P]",
		"set_on": "ON",
		"set_off": "OFF",
		"set_view": "View 1st / 3rd Person [V]",
		"set_capture": "Mouse Capture [Ctrl+L]",
		"set_save": "Save [F5]",
		"set_load": "Load [F9]",
		"set_new_world": "Generate New World...",
		"set_help": "Controls & Help [F1]",
		"set_lang": "Language: English",
		"set_hints": "Contextual Hints: %s",
		"nw_title": "Generate New Procedural World",
		"nw_seed": "Seed:",
		"nw_size": "Size:",
		"nw_create": "Create World",
		"help_title": "Thermobox 3D — Controls & Physics",
		"help_body": "[b]Thermobox 3D — Sub-voxel Chemical Sandbox (0.5 m)[/b]\n\n• [b]W A S D[/b] — Move (+Shift sprint) | [b]Space[/b] — Jump / Swim / 2xSpace Fly (Creative)\n• [b]Arrows[/b], [b]Q / Z[/b], [b]RMB-drag[/b] or [b]Ctrl+L[/b] — Rotate camera\n• [b]Mouse Wheel / V[/b] — 3rd / 1st person | [b]1..9[/b] — Hotbar slot\n• [b]LMB / G[/b] — Harvest voxel (or inspect organism / flora)\n• [b]RMB[/b] — Place compound from slot | [b]R[/b] — Trigger Sim.chem reaction\n• [b]C[/b] — Consume fuel | [b]M[/b] — World Map & Lenses | [b]L / N[/b] — World Chronicle\n• [b]E[/b] — Matter Lab | [b]B[/b] — Compound Catalog | [b]Tab[/b] — Science & SI\n• [b]F2[/b] — Survival / Creative | [b]Enter[/b] — Play/Pause | [b]F5 / F9[/b] — Save / Load",
		"help_ok": "Got it [F1 / Esc]",

		# Toasts / Messages
		"msg_bridge_start": "Starting Thermobox Sim Bridge on port %d...",
		"msg_bridge_ok": "Python Sim Bridge connected!",
		"msg_bridge_err": "RPC Error: %s",
		"msg_bridge_disc": "Simulation bridge disconnected",
		"msg_no_slot_cid": "No chemical compound in active slot",
		"msg_low_moles": "Not enough %s in hold (need >= 1.0, have %.2f). Harvest [LMB] or Creative [F2].",
		"msg_placed": "Placed: %s (%.1f K)",
		"msg_harvested": "Harvested: +%.2f mol %s",
		"msg_harvested_crea": "Removed voxel: %s (Creative)",
		"msg_flora_harvested": "Harvested flora biomass",
		"msg_item_picked": "Picked up: %s",
		"msg_no_fuel": "No fuel in hold! Harvest voxels [LMB].",
		"msg_consumed": "Consumed: %s (+kJ)",
		"msg_no_trade_res": "No resources in hold to trade!",
		"msg_saved": "Saved: %s",
		"msg_loaded": "Loaded world checkpoint!",
		"msg_no_save": "No save found (press F5)",
		"msg_generating": "Generating '%s' world (seed=%d)...",
		"msg_chunk_jump": "Viewing chunk (%d, %d)",
	},
	"ru": {
		# General / Common
		"close": "Закрыть",
		"cancel": "Отмена",
		"dismiss": "Скрыть",
		"disable_hints": "Отключить подсказки",
		"unknown": "Неизвестно",
		"empty": "пусто",
		"none": "—",
		"day_hour": "День %d • %02d:00 (t=%d)",
		"tick_hour_note": "1 тик = 1 час",
		"alive_short": "Живых:%d",

		# Top-left Zone & Time Bar
		"zone_default": "Равнина",
		"mode_surv": "Выжив [F2]",
		"mode_crea": "Креатив [F2]",
		"play": "Пуск [Enter]",
		"pause": "Пауза [Enter]",
		"tod_day": "День [T]",
		"tod_dusk": "Закат [T]",
		"tod_night": "Ночь [T]",
		"tod_dawn": "Рассвет [T]",

		# Top-center Aim Banner
		"aim_default": "[ЛКМ] Добыть  [ПКМ] Ставить  [R] Реакция",
		"tool_dig": "Бур",
		"tool_flatten": "Ровнять",
		"aim_voxel": "%s • %.1fK • %s ×%.2f | [ЛКМ] %s [ПКМ] +%s [X] [R]",
		"aim_actor": "Организм #%d (Пок.%d) | [ЛКМ] Карточка [E] Лаб",
		"aim_prop": "%s | [ЛКМ] %s | [ПКМ] +%s [E]",
		"aim_free": "%s: %s (%s) • %.1fK | [ЛКМ] [ПКМ] [X] [R] [E]",
		"flora_lbl": "Флора",
		"mineral_lbl": "Минерал",

		# Top-right Reverse-TRPG HUD
		"hud_lim": "Лимит:%s",
		"hud_phi": "φ=%.2f",
		"hud_bmr_h": "%.1fч BMR",
		"btn_map": "Карта [M]",
		"btn_chronicle": "Хроника [L]",
		"btn_catalog": "Соед [B]",
		"btn_science": "Наука [Tab]",
		"btn_lab": "Лаб [E]",
		"btn_menu": "Меню [Esc]",
		"goals_fmt": "Цели %d/%d: %s",
		"goals_all_done": "Все природные цели достигнуты!",

		# Causal Tooltips for Reverse-TRPG Stats
		"tt_vit": "VIT (Живучесть структуры): %d/128 (# %.2f кг)\nМасса тела = сухая %.2f кг + вода %.2f кг\nЛимитирующий элемент: %s (Либих φ = %.3f)\nДоли элементов (тело/старт): %s",
		"tt_sta": "STA (Запас энергии): %d/128 (# %.1f кДж)\nЗапас: %.1f / %s кДж\nОсновной обмен (BMR): %.1f кДж/сут (%.2f кДж/ч)\nЗапас при BMR: %.1f ч\nЦена шага: %.1f кДж/км",
		"tt_axis": "%s: %d/128 (# %.3f)\nПоказание датчика СИ и генома (только чтение).\nМасса: %.2f кг | BMR: %.1f кДж/сут | Шаг: %.1f кДж/км",

		# Body Needs Panel (Left)
		"needs_title": "Нужды тела (Либих)",
		"needs_limiting": "Лимит: %s  (φ = %.2f)",
		"needs_to_phi1": "До φ=1.00: +%.0f%% %s",
		"needs_to_fission": "До деления (2×): +%.0f%% %s",
		"needs_fission_ready": "Порог деления достигнут (≥2×)",
		"needs_energy_hrs": "Энергия: %.1f ч при BMR (%.0f кДж)",
		"needs_energy_low": "МАЛО ЭНЕРГИИ: %.1f ч!",
		"needs_compass": "Ближ. %s / био: %s (%d км)",
		"needs_compass_here": "Лучший запас био: здесь (0 км)",
		"needs_btn_harvest": "Добыть %s",
		"needs_btn_consume": "Съесть [C]",
		"needs_btn_map": "На карте",

		# Overworld Map Modal
		"map_title": "Карта мира (Overworld) [M]",
		"map_legend": "Легенда",
		"map_lens_biomes": "Биомы",
		"map_lens_temp": "Темп (K)",
		"map_lens_bio": "Биомасса",
		"map_lens_agents": "Агенты",
		"map_lens_elem": "Поиск",
		"map_lens_elev": "Высота",
		"map_leg_biomes": "Зоны рельефа, реки (синий), океан",
		"map_leg_temp": "240 K (холод, синий) — 300 K (зел.) — 360+ K (жар, красн.)",
		"map_leg_bio": "Биомасса продуцентов: 0 — %s (ярко-зел.)",
		"map_leg_agents": "Плотность агентов: 0 — %d агентов/кл. (голубой/золото)",
		"map_leg_elem": "Перспектива для %s: биомасса + вода + T",
		"map_leg_elev": "Высота (тёмн. низ — светл. верх) и вода",
		"map_cell_hdr": "Клетка (%d, %d) — %s",
		"map_cell_stats": "Темп.: %.1f K (%.1f °C)\nВысота: %.2f | Вода: %s | Река: %.2f\nБиомасса: %s\nАгентов здесь: %d",
		"map_cell_agents": "Агенты в клетке:",
		"map_cell_no_agents": "В этой клетке нет агентов.",
		"map_btn_go": "Идти туда",
		"map_btn_stop_walk": "Остановить шаг (%d,%d)",
		"map_walking_status": "Идём к (%d,%d) — осталось %d км",
		"map_arrived": "Прибыли в (%d, %d)",
		"map_meta": "Клетка (%d, %d) • %s • Живых: %d",
		"yes": "Да",
		"no": "Нет",

		# Event Feed (Right Column)
		"feed_title": "События мира",
		"feed_empty": "Пока тихо.",
		"ev_birth": "Рождение: #%d (Пок.%d)",
		"ev_death": "Смерть: #%d (%s)",
		"ev_trade": "Обмен: #%d ↔ #%d",
		"ev_gen": "Смена поколения: Пок.%d",
		"ev_shortage": "Дефицит по Либиху: %s (φ=%.2f)",
		"ev_low_energy": "Мало энергии: %.1f ч!",
		"ev_player_death": "Организм погиб (%s)",
		"ev_note": "Событие",

		# Chronicle Modal
		"chron_title": "Хроника мира [L / N]",
		"chron_filter_all": "Все",
		"chron_filter_births": "Рождения",
		"chron_filter_deaths": "Смерти",
		"chron_filter_trades": "Обмены",
		"chron_filter_notes": "Заметки",
		"chron_empty": "Записей пока нет.",

		# Agent Card Modal
		"agent_title": "Организм #%d (Пок.%d)",
		"agent_loading": "Запрос данных организма #%d...",
		"agent_meta": "Возраст: %dд %dч (%d тик.) | Родитель: #%s | Поз.: (%d, %d)\nДействие: %s | Лимит: %s (φ=%.3f)",
		"agent_body_hdr": "Состав тела (CHNOPS):",
		"agent_body_mass": "Всего: %.2f кг (сухая %.2f кг, вода %.2f кг)",
		"agent_stats_hdr": "Статы Reverse-TRPG (x/128 # y):",
		"agent_btn_offer": "Предложить обмен",
		"agent_btn_imitate": "Учиться",
		"agent_btn_seize": "Атаковать",
		"agent_btn_map": "На карте",

		# Death & Succession Modal
		"death_title": "Конец жизненного цикла",
		"death_cause": "Причина смерти: %s",
		"death_summary": "Прожито: %dд %dч (%d тиков)\nПоколение: %d | Потомков: %d | Очки рода: %d\nПриёмов пищи: %d | Обменов: %d | Сборов: %d",
		"death_btn_succeed": "Продолжить потомком",
		"death_btn_chronicle": "Открыть хронику",
		"death_succeeded": "Вы продолжили путь потомком!",

		# Contextual Hints (First 10 Minutes)
		"hint_welcome_title": "Ты — организм из C, H, N, O, P, S",
		"hint_welcome_body": "Твоё тело состоит из реальных элементов. Числа справа сверху (x/128 # y) — показания датчиков СИ: наведи на них мышь, чтобы увидеть физическую причину.\nСлева показан твой лимитирующий элемент по Либиху.",
		"hint_hunger_title": "Нехватка ресурса / энергии",
		"hint_hunger_body": "Запас энергии или доля лимитирующего элемента φ снижается. Добывай биомассу/воксели [ЛКМ] или нажми [C], чтобы потребить топливо. Открой [M] и выбери линзу «Биомасса».",
		"hint_trade_title": "Бартер без денег",
		"hint_trade_body": "Организмы меняются веществами ради своих дефицитов по Либиху. Кликни по соседу, чтобы увидеть его нужды и предложить выгодный обмен.",
		"hint_death_title": "Мир живёт и умирает",
		"hint_death_body": "Рядом погиб организм — его минеральная масса осталась в клетке. Нажми [L], чтобы открыть Хронику мира.",

		# Catalog, Science, Lab, Settings, Help, New World
		"cat_title": "Каталог соединений Sim.chem (слот [%d])",
		"sci_title": "Наука: Термодинамика (СИ), Статы TRPG и Жизнь",
		"lab_title": "Лаборатория материи, реакций и организма [E]",
		"set_title": "Меню и Настройки симуляции",
		"set_resume": "Продолжить [Esc]",
		"set_autopilot": "ИИ-Автопилот: %s [P]",
		"set_on": "ВКЛ",
		"set_off": "ВЫКЛ",
		"set_view": "Вид 1-е / 3-е лицо [V]",
		"set_capture": "Захват мыши [Ctrl+L]",
		"set_save": "Сохранить [F5]",
		"set_load": "Загрузить [F9]",
		"set_new_world": "Создать новый мир...",
		"set_help": "Справка по управлению [F1]",
		"set_lang": "Язык: Русский",
		"set_hints": "Подсказки: %s",
		"nw_title": "Создать новый процедурный мир",
		"nw_seed": "Сид (Seed):",
		"nw_size": "Размер:",
		"nw_create": "Создать мир",
		"help_title": "Thermobox 3D — Управление и Физика",
		"help_body": "[b]Thermobox 3D — Субвоксельная Химическая Песочница (0.5 м)[/b]\n\n• [b]W A S D[/b] — шаг/бег (+Shift) | [b]Space[/b] — прыжок / плавание / 2xSpace полёт\n• [b]Стрелки[/b], [b]Q / Z[/b], [b]ПКМ-перетаскивание[/b] или [b]Ctrl+L[/b] — вращение камеры\n• [b]Колесо мыши / V[/b] — зум 3-е/1-е лицо | [b]1..9[/b] — слот хотбара\n• [b]ЛКМ / G[/b] — добыть воксель (или осмотреть организм / флору)\n• [b]ПКМ[/b] — поставить соединение | [b]R[/b] — реакция Sim.chem\n• [b]C[/b] — потребить топливо | [b]M[/b] — Карта мира и линзы | [b]L / N[/b] — Хроника\n• [b]E[/b] — Лаборатория | [b]B[/b] — Каталог | [b]Tab[/b] — Наука (СИ / TRPG)\n• [b]F2[/b] — Выживание / Креатив | [b]Enter[/b] — Пуск/Пауза | [b]F5 / F9[/b] — Сейв / Лоад",
		"help_ok": "Понятно [F1 / Esc]",

		# Toasts / Messages
		"msg_bridge_start": "Запуск Thermobox Sim Bridge на порту %d...",
		"msg_bridge_ok": "Мост Python Sim подключён!",
		"msg_bridge_err": "Ошибка RPC: %s",
		"msg_bridge_disc": "Мост симуляции отключён",
		"msg_no_slot_cid": "В активном слоте нет химического соединения",
		"msg_low_moles": "Недостаточно %s в трюме (нужно >= 1.0, есть %.2f). Добывайте [ЛКМ] или Креатив [F2].",
		"msg_placed": "Размещено: %s (%.1f K)",
		"msg_harvested": "Добыто: +%.2f моль %s",
		"msg_harvested_crea": "Снят воксель: %s (Креатив)",
		"msg_flora_harvested": "Собрана биомасса флоры",
		"msg_item_picked": "Подобран предмет: %s",
		"msg_no_fuel": "В трюме нет топлива! Добывайте воксели [ЛКМ].",
		"msg_consumed": "Потреблено: %s (+кДж)",
		"msg_no_trade_res": "Нет ресурсов в трюме для обмена!",
		"msg_saved": "Сохранено: %s",
		"msg_loaded": "Загружено сохранение мира!",
		"msg_no_save": "Нет сохранения (нажмите F5)",
		"msg_generating": "Генерация мира '%s' (seed=%d)...",
		"msg_chunk_jump": "Просмотр чанка (%d, %d)",
	},
}


static func set_lang(code: String) -> void:
	if code == "ru" or code == "en":
		lang = code


static func toggle_lang() -> String:
	lang = "ru" if lang == "en" else "en"
	return lang


static func t(key: String, args: Array = []) -> String:
	var tbl: Dictionary = STRINGS.get(lang, STRINGS["en"])
	var raw: String = String(tbl.get(key, STRINGS["en"].get(key, key)))
	if args.is_empty():
		return raw
	return raw % args


static func role_tag(role_key: String) -> String:
	if lang == "ru":
		match role_key:
			"store":
				return "склад"
			"defend":
				return "щит"
			"move":
				return "путь"
			"react":
				return "катал"
			"harvest":
				return "добыча"
			"carry":
				return "груз"
	return role_key
