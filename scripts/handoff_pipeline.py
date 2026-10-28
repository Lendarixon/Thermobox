"""Handoff report pipeline: local Qwen3.6 writes agent-readable report sections from curated source excerpts only;
a mechanical checker verifies every number and file path against the sources.
  python scripts/handoff_pipeline.py [section ...]      (default: all)  -> docs/handoff/<section>.md and .check.txt
Pool role qwen36 (ctx 20480): prompts are kept small. GPU rule: starts/stops the pool server itself; refuses if gpu.lock exists.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\Users\ninja\Desktop\Thermobox")
EMODE = Path(r"C:\Users\ninja\.claude\skills\emode")
POOL = Path(r"C:\Users\ninja\Desktop\проект ббб\local_llm_pool")
OUT = ROOT / "docs" / "handoff"
URL = "http://127.0.0.1:1234/v1/chat/completions"
MAX_SRC_CHARS = 17000


def read(path, start=None, end=None, limit=None):
    p = Path(path) if os.path.isabs(str(path)) else ROOT / path
    try:
        t = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if start:
        m = re.search(start, t, re.M)
        if m:
            t = t[m.start():]
    if end:
        m = re.search(end, t[10:], re.M)
        if m:
            t = t[:m.start() + 10]
    return t[:limit] if limit else t


def gpu_facts():
    rows = []
    for n, suf in ((5000, "_n5000"), (20000, "_n20000"), (200000, "")):
        for g in ("g1", "g2", "g3", "g4", "g5", "g6"):
            try:
                v = json.load(open(ROOT / "gpu" / "verify_results" / ("%s_vulkan%s.json" % (g, suf))))["ms_tick_median"]
                c = json.load(open(ROOT / "gpu" / "verify_results" / ("%s_cpu%s.json" % (g, suf))))["ms_tick_median"]
                rows.append("N=%d %s: Vulkan %.2f ms/tick, Taichi CPU backend %.2f ms/tick" % (n, g, v, c))
            except Exception:
                pass
    return "\n".join(rows)


MR = "MORNING_REPORT.md"
SECTIONS = {
    "01_overview": dict(
        title="Обзор проекта и как запускать",
        src=lambda: [read(MR, r"^# MORNING_REPORT", r"^## 3\."), read("HANDOFF.md", limit=2500), read("README_PLAY.md", limit=2500)],
        ask="Опиши проект Thermobox для агента, который видит его впервые: цель, что реально сделано, как запускать (точные команды из источников), где что лежит."),
    "02_baseline": dict(
        title="Базовый мир: результаты, проблемы",
        src=lambda: [read(MR, r"^## 2\.", r"^## 4\."), read(MR, r"^## 5\.", r"^## 6\."), read("DESIGN_NOTES_BALANCE.md", limit=3500), read("EMERGENCE_NOTES.md", limit=4000)],
        ask="Опиши базовый мир (без слоёв): что работает и чем доказано, что слабо (голод, потолок индекса сборки, деньги, насилие), что планировалось против факта."),
    "03_layers": dict(
        title="Слои мира",
        src=lambda: [read(MR, r"^## 4\.", r"^## 5\."), read("INFO_TUNING.md", limit=2500), read("MATTER_NOTES.md", limit=2500), read("MODIFIERS_TUNING.md", limit=2500), read("ARCHITECTURE.md", r"Слои мира", None, 3000)],
        ask="Опиши механизм слоёв (layers.py, флаги) и каждый из шести слоёв: что делает, что измерено, что не возникло; почему всё выключено по умолчанию."),
    "04_physics": dict(
        title="Физика-первой (физический режим)",
        src=lambda: [read("PHYSICS_PLAN.md", limit=6500), read("PHYSICS_TUNING.md", limit=5000), read("VERIFY_PHYSICS.md", limit=3500), read(MR, r"^### Обновление 16:20", None, 3000)],
        ask="Опиши физический режим: аудит условностей, целевая модель, что реализовано, что измерено после правок, что остаётся условностью."),
    "05_gpu": dict(
        title="Порт на GPU",
        src=lambda: [read("gpu/TASKS.md", limit=6500), read("VERIFY_GPU.md", limit=3500), gpu_facts(), read("gpu/LITE_DESIGN.md", limit=2500), read("docs/STATE_FREEZE.md", r"^## Integrated GPU simulator", r"^## MatterPool", 3500), read("GPU_SIM_NOTES.md", limit=3500)],
        ask="Опиши порт на GPU: архитектура, правила безопасности, замеры (таблица), что не готово (нет интегрированного симулятора, если не сказано обратное), почему 10 млн агентов не влезают."),
    "06_planet": dict(
        title="Планета и социальные группы",
        src=lambda: [read(MR, r"^### Обновление 16:20", None, 4500), read("reports/planet_band2_fixed", limit=2500), read("reports/planet_band2", limit=1800), read("DECISIONS.md", limit=2500)],
        ask="Опиши планетный сценарий: карта, слой ёмкости и найденная ошибка нормировки, результаты до и после, что про 'племена' доказано и что нет."),
    "07_programs": dict(
        title="Агенты-программы (эксперимент)",
        src=lambda: [read("prompts/t_prog.md", limit=7500), read("reports/program_toy_20261028.md", limit=5000)],
        ask="Опиши эксперимент 'агенты как эволюционирующие программы': идея, модули, результат игрушечного мира и его честную оценку (чем слабый), что нужно дальше."),
    "08_tooling": dict(
        title="Инструменты делегирования и бюджет",
        src=lambda: [read("docs/GEMINI_AUDIT.md", limit=5500), read(str(EMODE / "MODE_POLICY.md"), r"^## Бюджет и маршруты", None, 4500), read("usage_log.md", limit=5500)],
        ask="Опиши инструменты делегирования (emode, agy_run, codex_run, crowd), бюджет, итоги аудита расхода Gemini и правила маршрутизации; что какой исполнитель умеет и не умеет по журналу."),
    "09_open_and_plan": dict(
        title="Открытые проблемы и план",
        src=lambda: [read(MR, r"^## 5\.", r"^## 6\."), read(MR, r"^## 9\.", r"^---"), read("DECISIONS.md", limit=4000), read("HANDOFF.md", limit=2000), read("gpu/LITE_DESIGN.md", limit=1500)],
        ask="Составь список открытых проблем (по приоритету, с причиной и доказательством) и план следующих шагов; отдели то, что измерено, от гипотез."),
    "10_pool": dict(
        title="Слой MatterPool: куски вещества, мусор, огонь, формационная термодинамика",
        src=lambda: [read("docs/STATE_FREEZE.md", r"^## MatterPool", r"^## Not done", 6000), read("POOL_NOTES.md", limit=6500), read("POOL_OPTIONS.md", r"^## Recommendation", None, 4000), read("POOL_GPU_NOTES.md", limit=3000)],
        ask="Опиши слой MatterPool: идея владельца, устройство, три этапа (обмен партнёрами, формационная термодинамика, честное восприятие), порт на GPU, что измерено и кем (лид или работник), что не получилось, и отдельным пунктом оговорку о согласованности обучения."),
    "12_external_refs": dict(
        title="Внешние открытые проекты (external_refs): что взять",
        src=lambda: [read("docs/EXTERNAL_REFS.md", limit=6500), read("external_refs/INDEX.md", limit=9000), read("external_refs/download_log.txt", limit=2500)],
        ask="Опиши папку external_refs: зачем она, как искали и скачивали (по логу), какие 14 репозиториев, их лицензии (какие можно только читать), топ идей для заимствования с указанием модуля Thermobox, честные ограничения (ничего не запускалось, часть выводов только по README)."),
    "11_freeze_state": dict(
        title="Состояние на точке заморозки",
        src=lambda: [read("docs/STATE_FREEZE.md", limit=9000)],
        ask="Составь сводку точки заморозки: коммиты, тесты и кем запущены, замеры GPU, открытые вопросы. Различай запущено лидом и заявлено работником."),
}

SYSTEM = ("Ты техписатель, готовишь отчёт для ДРУГОГО ИИ-агента, который ничего не знает о проекте. Пиши по-русски, плотно и конкретно. "
          "ПРАВИЛА: 1) Используй ТОЛЬКО факты из блока ИСТОЧНИКИ. Ничего не выдумывай, не округляй числа, не добавляй чисел, которых нет в источниках. "
          "2) Если чего-то нет в источниках, пиши 'не указано в источниках'. 3) Каждое утверждение о результате сопровождай числом или файлом из источников. "
          "4) Отличай ИЗМЕРЕНО (есть число/файл) от ГИПОТЕЗА (причина не доказана) и от ЗАЯВЛЕНИЕ РАБОТНИКА (не перепроверено). "
          "5) Структура строго: ## Что это; ## Что работает (с доказательствами); ## Что не работает или не проверено и почему; "
          "## План против факта; ## Что делать дальше; ## Как проверить (команды/файлы из источников). 6) Без вступлений и без выводов вне структуры. "
          "7) Не больше 700 слов.")


def post(prompt):
    body = {"model": "qwen36", "max_tokens": 7000, "temperature": 0.6, "top_p": 0.95, "top_k": 20, "repeat_penalty": 1.0,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read().decode("utf-8"))
    m = d["choices"][0]["message"]
    return (m.get("content") or "").strip(), d.get("usage", {})


def norm_num(s):
    return re.sub(r"[\s,_]", "", s).replace(",", ".")


def check(text, sources_text):
    src = sources_text
    src_flat = re.sub(r"[\s,_]", "", src)
    bad_nums, bad_paths = [], []
    for m in set(re.findall(r"\d[\d\s,.]*\d|\d", text)):
        raw = m.strip()
        digits = re.sub(r"[\s,_]", "", raw)
        if len(re.sub(r"\D", "", digits)) < 2:
            continue
        if raw in src or digits in src_flat or digits.replace(".", ",") in src_flat:
            continue
        bad_nums.append(raw)
    for p in set(re.findall(r"[\w./\\-]+\.(?:py|md|json|csv|png|txt|sh)", text)):
        base = p.replace("\\", "/")
        if base in src or (ROOT / base).exists() or (EMODE / base).exists() or os.path.basename(base) in src:
            continue
        bad_paths.append(p)
    return sorted(bad_nums), sorted(bad_paths)


def main():
    want = sys.argv[1:] or list(SECTIONS)
    if (ROOT / "logs" / "gpu.lock").exists():
        print("REFUSED: gpu.lock present")
        return 3
    OUT.mkdir(parents=True, exist_ok=True)
    py = r"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe"
    if subprocess.run([py, str(POOL / "launch.py"), "start", "qwen36"], cwd=str(POOL)).returncode != 0:
        print("server failed")
        return 4
    summary = []
    try:
        for name in want:
            spec = SECTIONS[name]
            parts = [p for p in spec["src"]() if p]
            budget, chunks = MAX_SRC_CHARS, []
            for p in parts:
                take = p[:max(1500, budget // max(1, len(parts) - len(chunks)))]
                chunks.append(take)
                budget -= len(take)
            sources = "\n\n--- ИСТОЧНИК ---\n".join(chunks)
            prompt = "ЗАДАНИЕ: %s\n\nРаздел: %s\n\nИСТОЧНИКИ:\n%s" % (spec["ask"], spec["title"], sources)
            t0 = time.time()
            text, usage = post(prompt)
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
            bad_n, bad_p = check(text, sources)
            header = "<!-- generated by local qwen36 from curated sources; mechanical check: %d unverified numbers, %d unverified paths; see %s.check.txt -->\n# %s\n\n" % (
                len(bad_n), len(bad_p), name, spec["title"])
            (OUT / (name + ".md")).write_text(header + text + "\n", encoding="utf-8")
            (OUT / (name + ".check.txt")).write_text("unverified numbers: %s\nunverified paths: %s\n" % (bad_n, bad_p), encoding="utf-8")
            (OUT / (name + ".sources.txt")).write_text(sources, encoding="utf-8")
            summary.append((name, len(text), len(bad_n), len(bad_p), round(time.time() - t0)))
            print(summary[-1], flush=True)
    finally:
        subprocess.run([py, str(POOL / "launch.py"), "stop"], cwd=str(POOL))
    print("SUMMARY", summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
