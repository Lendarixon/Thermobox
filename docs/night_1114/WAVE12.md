# WAVE 12 (09:50, дедлайн 11:00). Правила — `docs/night_1114/WAVE9.md` «Правила для всех» (обязательны).
Климат теперь включён по умолчанию. Мост отдаёт события `lightning`, `fire_start`, `fire_out` (поля: `tick`, `cell`/`cx`,`cy`
— проверь в `thermobox/godot_bridge.py` `events_since`, какие именно) и RPC `climate_overlay` (`T_air_K`, `precip_mm`, `q_cloud`,
`fire`, `fire_heat_J`, `flash_energy_J`, …; массивы по клеткам — проверь форму).

## H16 — события климата читаемо (`godot/scripts/ui/ObserverFormat.gd`, `godot/scripts/ui/ObserverEventFeed.gd`, `godot/scripts/ui/ObserverChronicle.gd`, `godot/scripts/ui/Loc.gd` — только новые ключи)
В ленте сейчас просто «lightning». Сделай: «Lightning strike at (12, 7) — 1.0 GJ», «Fire started at (12, 7) — fuel 48 mol»,
«Fire out at (12, 7)» — значения из полей события (что есть), en/ru. Цвет полосы события — из уже существующей логики
`COLORS` по категории (не новый цвет «огня» по названию; если категория не найдена — нейтральная). Клик по событию
переносит камеру к клетке (как у других событий — проверь, что `cx/cy` есть). Фильтр хроники: добавь категорию «Weather»
(молнии/пожары), если хроника фильтрует по категориям. Проверка: `--check-only` каждого файла. Отчёт `H16_report.md`.

## H17 — погода видна в мире (`godot/scripts/observer/Observer.gd` — точечно: вызов; новый `godot/scripts/observer/ObserverWeather.gd`)
Раз в N секунд (как `mechanisms_patch`/`agents_all` — найди существующий таймер обновлений) запрашивай `climate_overlay`.
Рисуй: (1) облачность — полупрозрачный слой над клетками, непрозрачность из `q_cloud` (доля: оптическая толщина облака
τ = 3·LWP/(2·ρ_w·r_e) — Stephens 1978; LWP = q_cloud кг/м², r_e = 10 мкм — типичный эффективный радиус капли, источник;
непрозрачность = 1 − exp(−τ)); если `q_cloud` нет — облака не рисовать; (2) пожар — свечение клетки, яркость ∝ `fire_heat_J`
за тик / площадь (Вт/м²) относительно солнечного потока клетки, цвет — чернотельный при `fire_T_K` (если есть в overlay; если
нет — не рисовать цвет, только тёмное пятно гари); (3) молния — короткая вспышка (0.15 с) света в клетке по событию
`lightning` (OmniLight3D с энергией ∝ энергии вспышки, относительной к максимальной за сессию). Не трогай `ObserverAgents.gd`,
`ObserverMechanisms.gd`, `ui/**`. Кадр < 16 мс. Проверка: `--check-only` нового файла и Observer.gd; в конце ОДИН
`timeout 150 <godot> --headless --path godot --script res://scripts/observer/ObserverSmoke.gd`. Скриншоты — лид.
В `docs/night_1114/rejected/ObserverWeather.gd` лежит отклонённая попытка W23 (делала рельеф чёрным днём) — НЕ копируй её
освещение, можно посмотреть идеи слоя облаков. Отчёт `H17_report.md`.
