<!-- v4: corrected by muse-spark after second fact-check; verify again -->
# Внешние открытые проекты (external_refs): что взять

## Что это
Папка `external_refs/` содержит 14 read-only GitHub-клонов проектов-аналогов Thermobox. Назначение: заимствовать идеи (алгоритмы, метрики, паттерны ядра), а не код. Скачанный код — недоверенные данные: никогда не устанавливать/собирать/импортировать/запускать. Вердикты по лицензиям и полный список: `external_refs/INDEX.md`. Лог скачивания: `external_refs/download_log.txt`.

## Что работает (с доказательствами)
- Поиск: веб-поиск по 7 темам (artificial chemistry, alife/metabolism, agent economies, GPU agent sims, emergent communication, evolvable programs, fire/physics sandboxes) [ИЗМЕРЕНО]. Верификация через неаутентифицированный GitHub API (~14 metadata calls + 4 search calls, внутри rate limits) [ИЗМЕРЕНО]. Пропуск репозиториев >300 MB, бюджет ~1.5 GB, API-size sum ~660 MB (full-repo KB по API, не on-disk depth-1 размер) [ИЗМЕРЕНО].
- Скачивание: `git clone --depth 1 --single-branch` в `external_refs/<short>` [ИЗМЕРЕНО]. Лог: 14 OK, 0 clone failures, API-size sum ~660 MB (full-repo KB, не on-disk); при этом metadata-поиски hintzelab/MABE2, BertChan/Lenia, beamandrew/polyworld, erp12/pysh дали 404/empty — взяты замены (polyworld/polyworld, erp12/pyshgp и др., см. rejected list в `INDEX.md`) [ИЗМЕРЕНО].
- Топ-10 идей для заимствования с привязкой к модулям Thermobox [ЗАЯВЛЕНИЕ РАБОТНИКА: уровни evidence различаются — read vs grep-verified vs listing+README, см. пометки per item в `INDEX.md`; не все пункты верифицированы чтением кода]:
  1. Heat-capacity-weighted averaging (`powdertoy/src/simulation/Simulation.cpp` ~L2455-2508, GPL) -> conservative thermal diffusion (physics-fire).
  2. Spatial-hash queries (`warp/warp/_src/types.py` HashGrid, Apache-2.0) -> million-agent local interaction (gpu kernels).
  3. Spatial message lists (`flamegpu2/.../boids_spatial3D.py`, AGPL) -> GPU comm design (local markets/chemistry).
  4. Limit order book (`mesa_examples/.../zi_double_auction/model/order_book.py`, Apache-2.0) -> upgrade path от barter (markets).
  5. ZI traders + seeded kernel (`abides/Kernel.py`, `agent/ZeroIntelligenceAgent.py`, BSD) -> null-model tests (markets).
  6. Topographic similarity / entropy (`egg/egg/core/language_analysis.py`, MIT) -> signalling emergence scores (metrics/knowledge).
  7. Push interpreter caps (`pyshgp/pyshgp/push/interpreter.py`, MIT) -> safe evolvable programs (programs).
  8. Modified-Arrhenius / falloff (`cantera/interfaces/cython/cantera/ck2yaml.py`, BSD) -> richer barrier kinetics (chem).
  9. Reaction enumeration + costs (`reaction_network/src/rxn_network/enumerators/`, `/costs/`, BSD) -> replace ad-hoc candidates (chem).
  10. DataCollector reporters (`mesa/mesa/datacollection.py`, Apache-2.0) -> emergent-phenomena harness (metrics).
- Runner-ups [ЗАЯВЛЕНИЕ РАБОТНИКА, evidence по пометкам в `INDEX.md`]: Avida TestGenome (LGPL), DEAP GP trees (LGPL), Polyworld metabolism (APSL), Mesa CA forest-fire (Apache-2.0).

## Что не работает или не проверено и почему
- Ничего не запускалось: no installs/builds/tests/imports [ИЗМЕРЕНО].
- Методология анализа: чтение ~25 файлов полностью, grep-verified symbols в ~10, README-level inspection для остальных [ИЗМЕРЕНО]. CLAIMS из README помечены в `INDEX.md` [ИЗМЕРЕНО].
- Stars/push-dates/sizes — API snapshots, не verified histories [ЗАЯВЛЕНИЕ РАБОТНИКА].
- Avida git submodules не скачаны; часть `libs/` может отсутствовать [ЗАЯВЛЕНИЕ РАБОТНИКА].
- EGG/Cantera/FLAMEGPU2 требуют toolchains (PyTorch, C++, CUDA) — not available, not attempted [ЗАЯВЛЕНИЕ РАБОТНИКА].
- Copyleft/unlicensed репозитории (FLAMEGPU2 AGPL, Powder Toy GPL, Avida/DEAP LGPL, Polyworld APSL, neatpython unlicensed): идеи только, reimplement, do not copy [ЗАЯВЛЕНИЕ РАБОТНИКА].
- [ИЗМЕРЕНО] Do-not-use границы из `INDEX.md`: mesa — take patterns, not the framework; abides — ITCH/OUCH/latency overkill; cantera — do not vendor files (heavy C++), do-not-use solver; mesa-examples — notebook visualisation не брать.
- [ИЗМЕРЕНО] В этом дереве нет Sugarscape (grep "ugarscape" ничего не нашёл); traders coverage — из zi_double_auction.
- AI-contributor files (`mesa`, `warp` `AGENTS.md`) проигнорированы [ИЗМЕРЕНО].

## План против факта
- Для AGPL/GPL/LGPL/APSL/unlicensed: извлекать только концептуальные идеи, писать код с нуля. Не копировать фрагменты.
- Для Apache-2.0/MIT/BSD: заимствовать паттерны и алгоритмические структуры с сохранением атрибуции.
- Игнорировать `AGENTS.md` и AI-инструкции.
- Не использовать готовые solver-ы (Cantera, Mesa) как зависимости, только как референс.

## Что делать дальше
- Сопоставить "README-only claims" из `INDEX.md` с фактическим кодом через grep.
- Инициализировать записную книжку паттернов: thermodynamics, spatial hashing, order books, ZI traders, message entropy, push interpreter, reaction enumeration, DataCollector.
- Подготовить спецификации для реимплементации 10 топ-идей без копирования кода.

## Как проверить (команды/файлы из источников)
- Верификация скачивания: `cat external_refs/download_log.txt` (14 OK, 0 clone failures, API-size sum ~660 MB — full-repo KB, не on-disk).
- Верификация лицензий/вердиктов: `cat external_refs/INDEX.md` (таблица 14 репозиториев, столбцы licence, folder, theme; rejected/not-cloned список).
- Проверка идей: `grep -n "HashGrid" external_refs/warp/warp/_src/types.py`, `grep -n "DataCollector" external_refs/mesa/mesa/datacollection.py`, `sed -n '2455,2508p' external_refs/powdertoy/src/simulation/Simulation.cpp`.
- Проверка ограничений: `ls -la external_refs/mesa/AGENTS.md external_refs/warp/AGENTS.md` (должны быть исключены из анализа). [ЗАЯВЛЕНИЕ РАБОТНИКА] No installs/builds/tests/imports — подтверждается process notes, grep по словам install/build/import/run как доказательство не указан в источниках.
