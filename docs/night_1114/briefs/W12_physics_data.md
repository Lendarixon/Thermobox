# W12 — Слой физических данных: вещества, звезда, планета, цвет (Hydrogen-W12)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ НИКАКОГО ХАРДКОДА), `docs/night_1114/E_hardcode_audit.md`
(раздел «Missing physical quantities» M1–M15 и строки B52–B63 про mechanisms.py), `docs/night_1114/W4_report.md`.
Правило: командам надо перестать выдумывать числа в клиенте и в `mechanisms.py`. Всё выводится в Python из
существующих данных (`thermobox/data/real_elements.json`: массы, ковалентные радиусы, энтальпии связей;
`planet_gen.py`: параметры звезды/планеты) по законам с источником в docstring.

## Твои файлы
`thermobox/chem.py` (только добавлять функции/поля, не менять существующие результаты — тесты/хэши!),
новые `thermobox/materials.py`, `thermobox/optics.py`, `thermobox/planet_gen.py` (добавлять параметры), `thermobox/mechanisms.py`,
`thermobox/godot_bridge.py` (только отдача новых полей), новые тесты `tests/test_materials.py`, `tests/test_optics.py`.
НЕ трогать: `godot/**`, `thermobox/sim.py`, `thermobox/decide_energy.py`, `thermobox/contracts.py`, `thermobox/blocks.py`.

## Задачи
1. `materials.py`: на вещество (cid) — `molar_mass` (Σ атомов × масс), `density_kg_m3` (M / V_m, V_m из ковалентных
   радиусов и упаковки — источник), `youngs_modulus_Pa` (жёсткость связи из энтальпии и длины связи, гармоническое
   приближение Морзе), `melt_K`/`boil_K` (Тёрнбалл/Трутон из энтальпий), `thermal_conductivity`, `heat_capacity`
   (Дюлонг–Пти на атом). Кэш по cid. (M5, M7, M8)
2. `planet_gen.py`: звезда `T_eff_K` (из потока и орбиты/светимости — согласовать с `stellar_flux_W_m2`; источник),
   планета `radius_m`, `mass_kg` → `gravity_m_s2 = G M / R²` (M3), диапазон температур планеты `T_min/T_mean/T_max` (M13),
   состав атмосферы (виды → парциальные давления, согласовано с `greenhouse_K` и химией набора) (M10). Добавляй
   НОВЫЕ ключи без изменения прежних значений (тесты пинят хэши: вызывай отдельный rng-поток для новых параметров).
3. `optics.py` — цвет из физики: спектр звезды (Планк при `T_eff`); отражение вещества по модели запрещённой зоны
   (ширина зоны из энергии связи/электроотрицательности — источник; поглощаются фотоны с энергией выше зоны →
   отражённый спектр); пигмент продуцентов поглощает около пика фотонного потока звезды (Kiang et al. 2007,
   Astrobiology 7:222 — «цвет растений у других звёзд»), отражает остальное; свёртка с CIE 1931 → sRGB под светом
   этой звезды. Цвет неба — рэлеевское рассеяние спектра звезды с оптической толщиной атмосферы (M10).
   Функции: `compound_rgb(cid)`, `producer_rgb(tissue)`, `sky_rgb(sun_elev)`, `sun_rgb()`.
4. `mechanisms.py`: убрать все выдуманные переводы и таблицы (B52–B63): плотность/модуль/цвет — из materials/optics;
   `_STRUCTURAL_SYMBOLS` → структурная доля из энтальпий связей; кламп 24 особей → число особей из закона
   самоизреживания (Yoda −3/2) и массы, без потолка (рендер сам сделает LOD); `f_stem`/ветвление — из баланса
   (M11: стебель до предела Гринхилла, затем крона). Тесты `tests/test_mechanisms.py` должны проходить (можно
   обновить ожидания, если они проверяли выдуманные числа — опиши).
5. Мост: `overworld`/`status` отдают `planet.params.gravity_m_s2`, `star.T_eff_K`, `sun_rgb`, `sky_rgb`, `T_range`;
   `compound_summary` — поля материалов + `rgb`; `mechanisms_patch` записи — новые цвета/размеры.

## Проверки (ВСЕ команды — в основном режиме, с таймаутом ≤ 280 с; если инструмент увёл команду в фон — НЕ
завершай ход, опрашивай её вывод, пока не закончится)
bash `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`;
`venv/Scripts/python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py tests/test_mechanisms.py tests/test_observer_bridge.py tests/test_terrain.py tests/test_planet_gen.py tests/test_godot_bridge.py tests/test_world_geo.py tests/test_materials.py tests/test_optics.py`
— до правок 135 passed; после — всё зелёное. Санити: вода (если есть в наборе) — плотность ~1000, кипение ~373 K
по твоим формулам ±30%? запиши фактическую ошибку для 5 известных веществ (честно, без подгонки).

Отчёт `docs/night_1114/W12_report.md` (формулы, источники, таблица ошибок на известных веществах). Дописывай по ходу.
Бюджет ~1.5 ч. НЕ git commit. НЕ delegate_task.
