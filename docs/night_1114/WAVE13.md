# WAVE 13 (09:52, дедлайн 11:00). Правила — `docs/night_1114/WAVE9.md` «Правила для всех» (обязательны).

## H18 — стартовый кадр «close» смотрит на сушу с агентами (`godot/scripts/observer/Observer.gd`, только `_pick_interesting_close_pos` и вспомогательные функции рядом)
Сейчас `--cam=close` (и кнопка/режим крупного плана, если она им пользуется) часто ставит камеру над мелководьем:
`docs/night_1114/L11_close.png` — вода, агент в воде. Выбор должен быть из данных: клетка суши (`terrain.water == false` из
overworld) с наибольшим числом живых агентов (`agent_density` из overworld или подсчёт по `agents`), при равенстве — с большей
биомассой `bio_kg`; точка — центр масс агентов этой клетки. Камера смотрит на неё. Если суши нет — как сейчас.
Проверка: `--check-only` Observer.gd (если check-only ложно падает на autoload GameConfig — это известно, тогда пропусти) и ОДИН
`timeout 150 <godot> --headless --path godot --script res://scripts/observer/ObserverSmoke.gd`. Отчёт `H18_report.md`.

## H19 — тест слоя погоды (`godot/scripts/observer/ObserverWeather.gd` — только если найдёшь баг; новый `godot/scripts/observer/ObserverWeatherTest.gd`)
`ObserverWeather.gd` (H17) рисует облака/пожары/вспышки по `climate_overlay`, но отчёта и проверки нет. Напиши headless-тест
(SceneTree-скрипт по образцу `godot/scripts/observer/ObserverW24Test.gd`): создать `ObserverWeather`, скормить ему
синтетический overlay 4×4 (одна клетка `q_cloud` > 0, одна с `fire_heat_J` > 0, `fire_T_K`, если поддерживается) и событие
`lightning`; проверить, что создались узлы/инстансы облака и свечения, что при `q_cloud = 0` облако прозрачно/скрыто, что вспышка
гаснет за ~0.15 с. Печатать `WEATHER_TEST_OK ...` или `WEATHER_TEST_FAIL [...]`. Запуск: `timeout 60 <godot> --headless --path godot --script res://scripts/observer/ObserverWeatherTest.gd`.
Исправь найденные баги в `ObserverWeather.gd`. Добавь тест в исключения экспорта не нужно (лид). Отчёт `H19_report.md`.
