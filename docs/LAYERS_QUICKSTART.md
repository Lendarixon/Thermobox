# Быстрый старт: Слои мира Thermobox

Команды запуска симуляции в headless-режиме с флагами слоев мира, полного набора и тестов.

### 1. Запуск с отдельными слоями (headless)

```bash
# 1. География (GeographyLayer)
python -m thermobox.headless --geo --ticks 1000

# 2. Модификаторы (ModifiersLayer)
python -m thermobox.headless --modifiers --ticks 1000

# 3. Вещество и инфраструктура (MatterLayer)
python -m thermobox.headless --matter --ticks 1000

# 4. Социум и спаривание (SocialLayer)
python -m thermobox.headless --social --ticks 1000

# 5. Информация и коммуникация (InfoLayer)
python -m thermobox.headless --info --ticks 1000

# 6. Открытия и леджер (DiscoveryLayer)
python -m thermobox.headless --discovery --ticks 1000
```

### 2. Запуск со всеми слоями одновременно

```bash
python -m thermobox.headless --all-layers --ticks 1000
```

Или явное перечисление всех флагов:
```bash
python -m thermobox.headless --geo --modifiers --matter --social --info --discovery --ticks 1000
```

### 3. Запуск тестов

```bash
pytest tests/
```

### 4. Интерактивный запуск (play.py) с флагами слоев

Флаги слоев в `play.py`: **not yet** (на данный момент `play.py` не поддерживает CLI-аргументы `--geo`, `--matter`, `--info` и др., поддерживаются только `--seed`, `--agents`, `--width`, `--height`, `--tui`, `--headless-test`).
Запуск интерактивного режима:
```bash
python play.py --agents 1500 --width 48 --height 48
```
