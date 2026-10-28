<!-- v4: corrected by muse-spark after second fact-check; verify again -->
# Порт на GPU

## Что это
Порт механик Thermobox на GPU через Taichi (Vulkan fast path). Текущая архитектура: одноуровневая FULL-популяция. `gpu/layout.py`, `thermobox/contracts.py:AGENT_FIELDS` хранят все поля как i32/f32 (размер агента 1792 байта). LITE-агенты (160 байт) — только дизайн-предложение, promotion/demotion out of scope (`05_gpu.sources.txt:139`). Цель: 100k–1M агентов при интерактивных тактах на AMD Radeon RX 9070 XT (16 GB VRAM), с дизайном до 10M LITE + 500k–1M FULL (`05_gpu.sources.txt:94-96`).

## Что работает (с доказательствами)
- **[ИЗМЕРЕНО, lead-run; НЕ ПРИНЯТО в проверке file 2] Vulkan замеры (N=5000/20k/200k):** `05_gpu.sources.txt:70-85`. N=5000: g1 2.62, g2 8.14, g3 0.84, g4 1.15, g5 3.49 ms/tick. N=20,000: g1 2.80, g2 8.16, g3 1.07, g4 1.61, g5 5.61 ms/tick. N=200,000: g1 2.65, g2 9.08, g3 5.31, g4 18.92, g5 65.80, g6 30.81 ms/tick. Оговорка: проверка `05_gpu.sources.txt:20-22,58-59,63-65` — Result: NOT ACCEPTED, nothing ran on Vulkan в той проверке, 0 collected / 0 executed / 0 passed, no runtime timings в её scope.
- **[ИЗМЕРЕНО] CPU-пары (Taichi CPU backend):** `05_gpu.sources.txt:70-85`. N=200k: g1 1.02, g2 13.90, g3 13.73, g4 80.87, g5 177.02, g6 2.44 ms/tick.
- **[ИЗМЕРЕНО] Интегрированный симулятор (20 ticks, lead-run):** `gpu/gpu_sim.py`, `gpu/bridge.py`, `05_gpu.sources.txt:126`. N=20,000: 3.40 ms/tick, амортизация 20.4 ms/tick, alive 19,981, mass drift -1.08e-8, chemistry_dropped 1,085, 31 kernel calls/tick. N=200,000: 19.25 ms/tick, амортизация 37.28 ms/tick, alive 199,945, mass drift -1.07e-8.
- **[ИЗМЕРЕНО, lead-run] Pool GPU (`gpu/k_pool.py`, 5 kernel launches/tick):** 3.08 ms/tick при 16,384 cells, 11.45 ms/tick при 65,536 cells. 262,144 cells timed out after 240 s (cause not investigated). Порт NOT wired to formation/energy-consistent CPU mode (U, edge flows, _atm_H) nor to sensing; eviction always mineralises into own cell; atmosphere is one scalar.
- **[ЗАЯВЛЕНИЕ] Правила безопасности:** `05_gpu.sources.txt:5-11`. Test только на CPU (`layout.init("cpu")`), never Vulkan. Ядра используют `@ti.kernel`, atomics, struct-of-arrays. Python-обёртки не копируют массивы. Химия только на host. Не измерено.
- **[ЗАЯВЛЕНИЕ] Scope P6:** P6 explicitly defers GPU physics layer until v2 stabilises (план/деферрал, не измерение); карты реализуют conventional baseline, они не реализуют temperature, matter-based bodies/reproduction, physics-only knowledge transmission.

## Что не работает или не проверено и почему
- **[НЕ ПРОВЕРЕНО] Сборка и запуск тестов:** `gpu/verify_cpu_attempts.json`, `gpu/verify_smoke_attempts.json`, `05_gpu.sources.txt:38-43`. Все pytest/smoke вернули exit code 103 (`No Python at '"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe'`). 0 collected / 0 executed / 0 passed по всем картам (G1–G6). Причина: доступ к `Python312\python.exe` запрещён; это НЕ означает отсутствие Python.
- **[НЕ ПРОВЕРЕНО] Vulkan-процесс:** `05_gpu.sources.txt:58-59`. Prerequisites not met, nothing ran on Vulkan. `launch.py status` did NOT say `Stopped` (`gpu/verify_preflight.log`). Workers crashed cp1251 (`05_gpu.sources.txt:127`). GPU-запуски делает lead/Codex через `scripts/gpu_run.py` (global lock, one GPU process at a time).
- **[НЕ ПРОВЕРЕНО] Пул клеток:** `gpu/k_pool.py`. 262,144 cells timed out after 240 s (cause not investigated). Порт NOT wired to formation (U, edge flows, _atm_H) nor to sensing; eviction always mineralises into own cell; atmosphere is one scalar (`05_gpu.sources.txt:128`).
- **[ГИПОТЕЗА] Интегрированный симулятор:** `05_gpu.sources.txt:127`. Поведенческий паритет не проверен за >20 ticks. LITE promotion/demotion out of scope.
- **[НЕ ПРОВЕРЕНО] Химия:** Работает только на host; chemistry executes only at explicit synchronization. Интегрированный симулятор сохраняет FULL GpuState layout; LITE promotion/demotion out of scope; tick order: ecology, bins, decisions/resolution, current-position bins, market, seizure, spoilage, metabolism/deaths/births, current-position bins, observation, exchange, device counters. В пуле параметры хост-поиска не указаны в источниках (числа max 8 new cids / 64 trials — из вне текущего excerpt-сета, удалены).
- **[ЗАЯВЛЕНИЕ] Вердикт:** Result: NOT ACCEPTED. All fixes are unverified candidates (`05_gpu.sources.txt:20-22`).

## План против факта
- **[ГИПОТЕЗА] Цель:** 10M агентов на 16 GB GPU. **[Факт/ИЗМЕРЕНО]:** FULL-агент занимает 1792 байта. 10,000,000 × 1792 = 17,920,000,000 байт (17.92 GB). Превышает 16 GB VRAM. **[План]:** внедрить двухуровневую архитектуру (LITE 160 байт, FULL 1792 байт) по дизайну. LITE promotion/demotion не реализовано.
- **[ГИПОТЕЗА] Цель:** <=40 ms при 200k. **[Факт/ИЗМЕРЕНО, lead-run 20 ticks]:** N=200,000 амортизация 37.28 ms/tick, но "Performance target <=40 ms remains unverified until lead Vulkan runs" (`05_gpu.sources.txt:147`). Валидация уже идёт через codex-runtime python с TI_OFFLINE_CACHE=0.

## Что делать дальше
- Разрешить доступ к `C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe` или использовать альтернативный интерпретатор для снятия exit code 103.
- Запустить `scripts/gpu_run.py` под global lock для валидации Vulkan-путей.
- Расширить замер интегрированного симулятора до >20 ticks для проверки mass conservation и паритета.
- Исследовать таймаут пула при 262,144 cells.
- Реализовать LITE promotion/demotion mechanics.

## Как проверить (команды/файлы из источников)
- Запуск pytest: `C:\Users\ninja\Desktop\Thermobox\venv\Scripts\python.exe -m pytest -q tests/test_gpu_<name>.py` (PYTHONPATH=repo root). Логи: `gpu/verify_g1_cpu.log` … `gpu/verify_g6_cpu.log`.
- Smoke-запуски: `gpu/verify_smoke_attempts.json`, `gpu/verify_g1_cpu_smoke.log` … `gpu/verify_g6_cpu_smoke.log`.
- Preflight: `gpu/verify_preflight.log` (команда `launch.py status`).
- Вулкан-запуск: `scripts/gpu_run.py` (global lock).
- Замеры: `05_gpu.sources.txt:70-85` (N=5000/20k/200k Vulkan/CPU), `gpu/bench_gpu_sim.py` (интегрированный симулятор, `05_gpu.sources.txt:124-126`), `gpu/k_pool.py` (16k/65k cells).
- Структура агентов: `gpu/layout.py`, `thermobox/contracts.py:AGENT_FIELDS`.
