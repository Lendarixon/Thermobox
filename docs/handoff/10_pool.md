<!-- v2: rewritten by local qwen36 after muse-spark fact-check (see 10_pool.verify1.txt); mechanical check: 3 unverified numbers, 1 unverified paths; re-verify: 10_pool.verify.txt -->
# Слой MatterPool: куски вещества, мусор, огонь, формационная термодинамика

## Что это
Слой MatterPool (`thermobox/world_pool.py`), opt-in, default OFF. Владелец: замена soil, soil effect ~zero, soil остаётся opt-in/off (sources:8). Устройство: на клетку фиксированная таблица K=8 слотов `(cid, qty)` + `T_cell`. Планета из димеров/тримеров, не свободные атомы. `take`/`put` split/merge. Мусор/тление в кусках. Огонь при `T >= max(barrier, 1.6)`. Окислитель — бесконечный резервуар димера элемента. `eco.stock` обновляется weathering/scavenging. CPU-only, `Sim`/`WorldConfig` unchanged.
**Оговорка о согласованности обучения (ЗАЯВЛЕНИЕ ЛИДА):** `_afford` prob 0.2*sigmoid(b-1.5)+0.005, exploration 0.03, 3-sigma, target 6*resid/loss с C=6, positive-only updates — layer-private conventions parallel main decider. Memory (K_CLASS/K_PROP, noisy beliefs) shared. Principled fix (heat/take/put как обычные действия main decider с общим energy reward) не сделано.

## Что работает (с доказательствами)
**Этап 1 (обмен партнёрами / Round 2):** WORKER замеры (`POOL_NOTES.md`), ЛИД перепроверил (не 3x800-tick runs). Кусков/cell 8.00 → 3.17–3.50; evictions 0.5–1.3M → 0–106. Ignitions: seed1 14/272, seed2 0/187, seed3 39/129. Mass drift <= 3.4e-7. `tests/test_world_pool.py` 11 passed, `test_sim`+`test_world_soil`+`test_world_matter`+`test_ledger`+`test_layers` 57 passed.
**Этап 2 (формационная термодинамика / `thermodynamics="formation"`):** WORKER замер: 4 agents, 40 ticks. Energy residual <= 8.4e-7, mass drift <= 5.1e-8. Legacy runs (3 seeds, 800 ticks, 1000 agents, layer-ON): seed1 alive=676 drift=4.23e-07 ign=12, seed2 alive=619 drift=4.37e-07 ign=0, seed3 alive=584 drift=4.82e-07 ign=10. Gates (alive>=300, drift<=1e-4): PASS.
**Этап 3 (честное восприятие / `honest_sensing`):** WORKER fixture. Attribution 18/18, exploitation 40/40, false positives 0 (sensor seeds 0..19).
**GPU-порт (`gpu/k_pool.py`):** CPU-only, no Vulkan/Taichi. `tests/test_gpu_pool.py` 10 passed (Taichi CPU). Ticks order unchanged. 5 kernel launches/step.

## Что не работает или не проверено и почему
**Инициации (HYPOTHESIS):** Seed 2: 270 paid heats, T=2.33, 0 ignitions. Причина не доказана: Codex check + quick CPU checks (no `Sim.step`) показывают окислитель как saturated homodimer (valence 1), `candidate_reactions` не менял партнёров. Подтверждено только CPU.
**Смерть агентов в formation (WORKER CLAIM / НЕ ПРОВЕРЕНО):** 4 agents, 40 ticks, seeds 1&3 died. Economics not tuned. No population claim.
**Сатурация:** K=8 заполняется, evictions dissolve to `eco.stock`. A larger K или slower scavenging изменит это (sources:91).
**Обучение:** C=6 временно как reduced thermal-cell approximation (0.001104 vs 0.5T), Package 3 позже (sources:102). 63.6-100% misses, 0-25% witnessed share (sources:100). Private fuel table не давать.

## План против факта
Внедрить generic exchange в `thermobox/chem_contact.py`: перечислять все пары связей, первые 32 для крупных. Проверять через `intern`, drop no-ops. Dedup by stoichiometric maps. 35 routes, 822/1024 cells (sources:98,4). Does NOT guarantee ignition (sources:102). Не трогать `ignition_T=1.6`, `barrier=0.727815`. Не.ship exchange-only как "energy conserved" (formation/exergy sign conflict + dropped output остаются) (sources:104).

## Что делать дальше
`chem_contact.py` как хелпер для Chem. `thermodynamics="formation"` как legacy comparison mode, держать legacy (sources:112). Не менять графы. Без Package 2/3, smell transport, specimens, threshold tuning, sim experiments.

## Как проверить (команды/файлы из источников)
`tests/test_gpu_pool.py` (10 passed), `tests/test_world_pool.py` (11 passed), `test_sim`+`test_world_soil`+`test_world_matter`+`test_ledger`+`test_layers` (57 passed). `gpu/k_pool.py` check races (atomics only global). `intern` check no-ops. 35 routes/822/1024 cells.
