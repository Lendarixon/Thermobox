# H24 Report — Per-agent deterministic perception noise in `world_matter.py`

## Что изменено
- `thermobox/world_matter.py`:
  - Строки 27–69: добавлены `_splitmix64` (константы Steele et al. 2014) и `_perception_noise_batch(seed, agent_id, tick, cids)` — детерминированный поток нормального шума `N(0, 0.05)` через SplitMix64 + Box–Muller без обращения к общему `self.sim.rng`.
  - Строки 163–240: добавлены `_agent_id(i)` (читает постоянный `self.sim.a["id"][i]`, а не индекс слота), `get_believed_properties_batch(i, cids)` (векторизованный расчёт шума, L2-предсказаний и `K_PROP`-переопределений), а `get_believed_properties(i, cid)` делегирует в `get_believed_properties_batch(i, [int(cid)])[0]`.
  - Строки 486–556: в `after_step()` оба цикла оценки (pickup по активным слотам клетки и deposit по допустимым соединениям в инвентаре) переведены на пакетный вызов `get_believed_properties_batch`.
- `tests/test_believed_noise.py` (новый файл):
  - Детерминированность при двух независимых прогонах с одним сидом.
  - Независимость результата агента A от предшествующих вызовов агента B и неизменность `sim.rng`.
  - Привязка к постоянному `sim.a["id"][i]`, а не к индексу слота.
  - Эквивалентность `get_believed_properties_batch` и одиночных вызовов `get_believed_properties`.
  - Проверка распределения шума (`mean ≈ 0`, `std ≈ 0.05`).

## Что проверено
- `.\venv\Scripts\python.exe -m pytest -q tests/test_believed_noise.py tests/test_world_matter.py`:
  - Вывод: `16 passed in 0.63s` (код возврата 0).

## Что осталось
- Полный прогон симуляции / обновление эталонного хэша мира (по решению владельца изменение динамики мира ожидаемо).
