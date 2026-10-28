<!-- v3: corrected by muse-spark after fact-check; verify again -->
# Состояние на точке заморозки

## Что это
Точка заморозки `d596141` (2026-10-28 ~22:25). Содержит коммиты: `d596141` (Stage C), `9054429` (Stage B), `01eedcd` (Stage A), `edba8be`, `7692caa`, `5658024`. Данные маркированы: ИЗМЕРЕНО (лид), ЗАЯВЛЕНИЕ РАБОТНИКА (WORKER, не перепроверено лидом), ГИПОТЕЗА (причина не доказана).

## Что работает (с доказательствами)
**ИЗМЕРЕНО (лид, CPU, venv python, Taichi CPU backend):**
- `tests/test_gpu_sim.py + test_world_soil + test_gpu_know + test_gpu_social`: 48 passed (598 s).
- `tests/test_gpu_pool.py + test_gpu_sim.py`: 22 passed (460 s).
- `test_pool_sensing, test_pool_thermodynamics, test_world_pool, test_chem_contact, test_ecology, test_sim, test_world_soil, test_world_matter, test_ledger, test_layers`: 124 passed (80 s).
- Legacy default path (seed 3, 24x24, 300 agents, 250 ticks): SHA1 agent arrays + eco.stock HEAD vs stage-B copy идентичен `c7173d98e10e4005a314547fbb340111fb0cbd9f`.
- GPU simulator (`gpu/gpu_sim.py + gpu/bridge.py`, 20 ticks, Vulkan RX 9070 XT): N=20,000 → 3.40 ms/tick, амортиз. 20.4 ms/tick, alive 19,981, mass drift -1.08e-8, chemistry_dropped 1,085, 31 kernel calls/tick. N=200,000 → 19.25 ms/tick, амортиз. 37.28 ms/tick, alive 199,945, mass drift -1.07e-8.
- `gpu/k_pool.py` (pool GPU port, 5 launches/tick): 3.08 ms/tick при 16,384 cells, 11.45 ms/tick при 65,536 cells. 262,144 cells timed out after 240 s (cause not investigated).

**ЗАЯВЛЕНИЕ РАБОТНИКА (WORKER, не перепроверено лидом):**
- `POOL_NOTES.md` (Round 2): lumps/cell 8.00 → 3.17-3.50; evictions 0.5-1.3M → 0-106; ignitions seed1 14/272, seed2 0/187, seed3 39/129; mass drift <= 3.4e-7.
- Stage B (formation): energy residual <= 8.4e-7, mass drift <= 5.1e-8 в 4-agent 40-tick check.
- Stage C (`honest_sensing`): attribution 18/18, exploitation choice 40/40, false positives 0 (sensor seeds 0..19).

## Что не работает или не проверено и почему
- **ГИПОТЕЗА/Не проверено:** Поведенческая паритетность GPU/CPU симуляторов на длинных прогонах не проверена (измерены только 20 ticks). Два muse-spark worker'а (gpusim, gpufloor) упали с выводом cp1251 encoding; их файлы приняты при green тестах.
- **Не реализовано/Ограничения:** `gpu/k_pool.py` NOT wired to formation (`U, edge flows, _atm_H`) nor sensing; eviction always mineralises own cell; atmosphere is one scalar. Pool не портирован на GPU в форме formation/sensing; buildings as lumps only a note; heat capacity from composition (Codex option C) deferred; agent programs not integrated; rivers still not continuous; formation mode does not feed agents.
- **Известный сбой (Stage B):** Агенты на seeds 1 и 3 умирают в течение 40 ticks в formation mode (economics not tuned); claims о популяции отсутствуют.
- **Consistency Caveat:** Learning/decision rules (`_afford` 0.2*sigmoid(b-1.5)+0.005, exploration 0.03, 3-sigma, target 6*resid/loss C=6, positive-only) are layer-private conventions parallel to main decider; Memory storage (K_CLASS/K_PROP slots, noisy beliefs) is shared; principled fix: heat/take/put as ordinary actions of main decider with common energy reward — not done. Soil harvest ~zero (`LAND_NOTES.md`); владелец назвал "soil" convention; pool replaces soil concept; soil stays opt-in/off.
- **Открыто:** Pool не портирован на GPU в форме formation/sensing; all-layers-together collapse и 87% starvation deaths в baseline из ранних отчётов сохраняются.
- **MatterPool mechanism:** K-slots+temp, seeded compounds, take/put split/merge, fire `T>=max(barrier,1.6)`; Stage B `U=6*T`, solar budget, `net -dH*extent`, `eco.overflow` — реализовано, но не портировано на GPU/formation.

## План против факта
- **Хэш-дискрепанс:** Лид подтвердил идентичность SHA1 `c7173d98e10e4005a314547fbb340111fb0cbd9f` (agent arrays + eco.stock, HEAD vs stage-B copy, 250 ticks). WORKER утверждает различие в `scripts/pool_legacy_hash.py` (22b3f0d6...); оба являются only self-consistency checks.
- **Seed 2 ignitions (0/187):** ГИПОТЕЗА (Codex check, quick CPU checks, no Sim.step): random chemistry's oxidiser is saturated single-bond homodimer (valence 1), `candidate_reactions` не может обменять bond partners. С generic partner-exchange operator появляются 35 fuel cids и 822/1024 cells. Stage A: flag `exchange_fire`.
- **WORKER vs ЛИД:** WORKER цифры в `POOL_NOTES.md` и Stage B/C измерения лид прочитал и re-ran tests, но 3x800-tick runs не перепроверял.

## Что делать дальше
- Остановить развитие, зафиксировать документацию с Qwen3.6 из curated sources, затем verify (mechanical number/path check + muse-spark fact check).
- Интегрировать heat capacity from composition (Codex option C), agent programs, continuous rivers.
- Настроить economics для formation mode, чтобы устранить deaths на seeds 1 и 3.
- Портировать Pool на GPU в форме formation/sensing.

## Как проверить (команды/файлы из источников)
- CPU-тесты: `venv python` + Taichi CPU backend. Файлы: `tests/test_gpu_sim.py`, `test_world_soil`, `test_gpu_know`, `test_gpu_social`, `tests/test_gpu_pool.py`, `test_pool_sensing`, `test_pool_thermodynamics`, `test_world_pool`, `test_chem_contact`, `test_ecology`, `test_sim`, `test_world_matter`, `test_ledger`, `test_layers`.
- Legacy hash: `git worktree` HEAD vs stage-B copy (seed 3, 24x24, 300 agents, 250 ticks). Файлы: `scripts/pool_legacy_hash.py` (22b3f0d6...).
- GPU benchmark: `gpu/bench_gpu_sim.py`, 20 ticks. Файлы: `gpu/gpu_sim.py`, `gpu/bridge.py`, `gpu/k_pool.py`.
- Pool notes & notes: `POOL_NOTES.md`, `LAND_NOTES.md`, `thermobox/world_pool.py`, `world_soil.py`.
- Процесс: Codex run (120,751 tokens, 953 s) after quota reset; all pool implementation by muse-spark; cost ~0.35 USD evening-block from emode log.
