# W13 — Человечные агенты: пары, родство, объяснимые решения (Hydrogen-W13)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ НИКАКОГО ХАРДКОДА), `docs/night_1114/B_sim_bridge_audit.md` (раздел 3 — `mate` сейчас
пустышка, рождения = деление тела ≥ 2× стартового), `docs/ENGINE_HANDOFF.md` §2 и §12–13, код `thermobox/sexgen.py`,
`thermobox/world_social.py`, `thermobox/genetics.py` (`reproduce_body`), `thermobox/sim.py` (`_body_births`), `thermobox/decide_energy.py`.

## Владелец: «сделать агентов человечнее». Консистентно — без скриптов поведения.
1. **Половое размножение в режиме тел** (за флагом `sexes` в body mode; godot_server включает): рождение требует двух
   совместимых партнёров в клетке; масса и энергия ребёнка вносятся родителями (сохранение!) пропорционально
   вкладу, выведенному из анизогамии в существующем `sexgen.py` (если там есть модель вкладов — используй её;
   если нет — равный вклад, без выдуманных коэффициентов); геном — кроссовер + мутация (genetics.py). `mate` становится
   реальным действием: агент оценивает его той же энергетической оценкой, что остальные (ожидаемая ценность потомка
   для приспособленности — через родство, Hamilton 1964: r·B > C; r = 0.5 для своего ребёнка, НЕ коэффициент «любви»).
   Деление (fission) остаётся только для режима без `sexes`.
2. **Родство**: `parents` уже есть; добавь `kin_r(i, j)` — коэффициент родства по родословной (до 3 поколений). Обмен и
   отдача ресурсов родственнику оцениваются по Гамильтону через тот же `choose_body` (выигрыш родственника × r).
   Ничего не навязывать: если делёж не возникает — так и записать.
3. **Объяснимость**: `agent` RPC отдаёт `decision`: список кандидатов действия с ожидаемым энергетическим итогом
   (кДж), выбранное, причина в терминах тела (лимитирующий элемент, запас энергии в часах), цель (клетка/партнёр).
   Это чтение уже вычисленных величин `choose_body` — сохраняй последнюю трассу на агента (numpy-массив фикс. размера).
4. **Имена-подписи**: детерминированное имя из id и рода (слоги из хэша; фамилия = имя основателя рода) — только
   подпись в мосте (`label`), физика не читает. Отдай в `agents_all`, `agent`, `events_since`.
5. Прогон 600 тиков seed 1 (кусками ≤ 280 с с сохранением): рождения от пар, поколения, родство в обменах — числа
   до/после. ledger в норме.

## Файлы
`thermobox/sim.py`, `thermobox/genetics.py`, `thermobox/sexgen.py`, `thermobox/world_social.py`, `thermobox/decide_energy.py`,
`thermobox/godot_bridge.py`, `scripts/godot_server.py`, новые `tests/test_humane.py`. НЕ трогать: `thermobox/climate.py` (W14),
`thermobox/body_batch.py`, `ecology.py`, `market.py`, `producers.py`, `knowledge.py` (W16 оптимизирует их), `godot/**`.

## Проверки
bash `unset PYTHONPATH PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd)`; до и после:
`venv/Scripts/python.exe -m pytest -q tests/test_ecology.py tests/test_sim.py tests/test_world_matter.py tests/test_ledger.py tests/test_layers.py tests/test_mechanisms.py tests/test_observer_bridge.py tests/test_blocks.py tests/test_blocks_sim.py tests/test_terrain.py tests/test_planet_gen.py tests/test_godot_bridge.py tests/test_world_geo.py tests/test_materials.py tests/test_optics.py tests/test_humane.py`
(до правок 153 passed). Все команды в основном режиме ≤ 280 с; если увело в фон — опрашивай, не завершай ход.
Отчёт `docs/night_1114/W13_report.md` по ходу. Бюджет ~1.5 ч. НЕ git commit. НЕ delegate_task.
