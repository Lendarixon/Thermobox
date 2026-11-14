# W5e — Наблюдатель: финальный визуал (Hydrogen-W5e)

Сначала: `docs/night_1114/TEAM_BRIEF.md` (⛔ НИКАКОГО ХАРДКОДА), `docs/night_1114/W5d_report.md` (если есть), `W12_report.md`
(мост теперь отдаёт `sun_rgb`, `sky_rgb`, `star.T_eff_K`, `gravity_m_s2`, `T_range`, `compound rgb`, цвета растений по Kiang 2007).
Посмотри своим зрением `docs/night_1114/L2_orbit.png`, `L2_close.png`, `L2_follow.png` (сделаны лидом сейчас).

## Замечания лида
1. **Пересвет.** Суша у камеры почти белая, слева огромный белый блик-«солнце» на полэкрана (L2_orbit). Нужна
   физическая экспозиция: тонмаппинг ACES/AgX, автоэкспозиция или фиксированная экспозиция по освещённости от звезды;
   цвет и яркость солнца из `sun_rgb`, неба из `sky_rgb`. Блик/glow убрать или сделать умеренным. Снег/лёд белые — ок,
   но песок/почва не должны выгорать.
2. **Агенты мелкие и нечитаемые** на крупном плане: рост из `shape` — реальный (оставь), но добавь читаемость:
   силуэт голова/торс/руки/ноги, анимация ходьбы (фаза от пройденного пути), поворот по движению, мягкое кольцо-тень,
   подпись над головой (крупнее, с подложкой; формат `#14 · gathering`, без двойного `##`), цвет тела из моста
   (если тела нет в оптике — нейтральный; не выдумывать палитру). На средней дистанции — значок-маркер постоянного
   экранного размера, чтобы агентов было видно с высоты.
3. **Растения**: проверь, что цвета берутся из `mechanisms_patch.color_rgb` (W12), кроны не «шарики на палках» —
   кластер низкополи-лепестков/листвы по `crown_radius_m`, ствол толщиной `stem_radius_m`. Плотность — из массы (не накручивать).
4. **Ночь**: сутки из сима (`status.hour`, `sun_dir`); ночью темно, но читаемо (лунный/звёздный свет — только если есть
   в данных; иначе минимальная экспозиция). Сними `W5e_night.png`.
5. **Берег/вода**: глубинный тинт по глубине, лёгкая пена на линии берега (из пересечения высоты с уровнем), без «лесенки».
6. Производительность: держи кадр < 16 мс на орбите и у земли (`ObserverSmoke` выводит max_frame_ms).

## Файлы
Твои: `godot/scripts/observer/**` КРОМЕ `ObserverHUD.gd`; `godot/scenes/Observer.tscn`; `godot/shaders/observer_*`;
`godot/scripts/MechanismRenderer.gd`; `godot/scripts/TerrainField.gd`. НЕ трогай `godot/scripts/ui/**`, `ObserverHUD.gd`,
`godot/project.godot`, `godot/scripts/menu/**` (W15), Python.

## Проверки
Godot-запуски в основном режиме: `& <console.exe> ... *> C:/Users/ninja/Desktop/Thermobox/docs/night_1114/run_w5e.log; Get-Content ...run_w5e.log -Tail 20`.
Если инструмент увёл команду в фон — НЕ завершай ход, опрашивай лог. Обязательно `--check-only` на каждый изменённый .gd
(`--headless --path godot --check-only --script res://...`) — сегодня один работник оставил файл с ошибкой парсинга.
`ObserverSmoke.gd` → OK; скриншоты `-- --screenshot=<abs> --step-before-shot=40 --cam=orbit|close|follow` → `W5e_orbit.png`,
`W5e_close.png`, `W5e_follow.png`, `W5e_night.png`. Смотри каждый и итерируй.
Godot: `C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe`.
Отчёт `docs/night_1114/W5e_report.md`. Бюджет ~1.5 ч. НЕ git commit, НЕ delegate_task, без SendKeys.
