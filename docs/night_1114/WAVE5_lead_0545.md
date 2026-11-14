# WAVE 5 — поправки лида (05:45, шелл вернулся)

Общие правила — `WAVE5.md` раздел «Общие правила» (дословно обязательны). Важно про python в bash:
`PYTHONPATH=C:/Users/ninja/Desktop/Thermobox` (НЕ `$(pwd)` — это MSYS-путь, нативный python его не видит).

Состояние: коммит `adcdaf1`. Патчи оболочки (W15) применены лидом. `GameConfig` теперь ищется в рантайме
(`/root/GameConfig`), т.к. в headless `--script` автозагрузки нет. ObserverSmoke OK, MenuSmoke OK, pytest 178 + 2 xfail.

## W19 переопределён: ПОЧИНИТЬ половое размножение (Hydrogen)
Лид измерил: флаги `matter_effects,modifiers,diurnal,sexes`, seed 1, small, no player — **0 рождений за 600 тиков,
население застыло на 88** (без sexes: 36 рождений за 200 тиков). godot_server больше не включает `sexes` по умолчанию.
Скрипт замера: `C:/Users/ninja/AppData/Local/Temp/sex600.py <flags>`.
Задача: найти, почему пары не рождают (условие совместимости? поиск партнёра в клетке? энергетическая оценка mate
всегда проигрывает? порог массы?) — через трассу решений (`agent` RPC `decision`, её добавил W13). Починить физично
(без подкрутки коэффициентов «любви»), чтобы в sexes-мире были рождения от пар и поколения; ledger чистый.
Затем пункты 1–5 старого W19 (таблица sexes vs без, 5 дословных объяснений решений, имена по роду).
Файлы: `thermobox/sim.py`, `genetics.py`, `sexgen.py`, `world_social.py`, `decide_energy.py`, `godot_bridge.py`,
`tests/test_humane.py`. Если починилось и sexes-мир не хуже по живым/поколениям — в отчёте строка-рекомендация
вернуть `sexes` в дефолт `scripts/godot_server.py` (лид решит). Отчёт `docs/night_1114/W19_report.md`.

## W17 переопределён: пересобрать релиз и проверить exe (DeepSeek)
`scripts/build_release.py` (есть, W15) → `dist/Thermobox/`; запустить собранный exe с
`-- --screenshot=<abs png> --step-before-shot=20` (как в Observer.gd `_screenshot_path`), убедиться: сервер стартует
ИЗ dist (`runtime/python.exe`), мир строится, скриншот не пустой. Если нужен `--preset` в меню — сервер уже принимает
`--preset` (патч применён), `GameConfig.server_extra_args()` его не передаёт: добавь в `godot/scripts/menu/GameConfig.gd`.
Файлы: `scripts/build_release.py`, `godot/export_presets.cfg`, `godot/scripts/menu/**`, `dist/**`.
Отчёт `docs/night_1114/W17_report.md` (размер, время запуска, скриншот).

## W21 — без изменений, но учесть: W5e уже правил визуал (без отчёта). Лид исправил `outline_color`→`outline_modulate`
в `ObserverAgents.gd` — тела агентов до этого вообще не создавались. Сначала сними скриншоты как есть, потом правь.
Не трогай `BridgeClient.gd`, `menu/**`.
