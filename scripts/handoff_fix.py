"""Second pass: Qwen3.6 rewrites each handoff section using the muse-spark fact-check findings (docs/handoff/<name>.verify.txt).
Keeps the first draft as <name>.v1.md and the first verification as <name>.verify1.txt; the new draft is re-checked mechanically
and must be re-verified with scripts/handoff_verify.py.
  python scripts/handoff_fix.py [section ...]
"""
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handoff_pipeline as hp  # noqa: E402

FIX = ("\n\nНиже ПРОВЕРКА первого черновика: список ошибок (ERROR) и пропусков (OMISSION), найденных независимым проверяющим по тем же "
       "источникам. Перепиши раздел заново: исправь каждую ERROR, добавь существенные OMISSION (кратко), ничего не добавляй сверх источников, "
       "сохрани структуру и лимит 700 слов. Если проверка противоречит источникам, доверяй источникам.\n")


def main():
    names = sys.argv[1:] or sorted(p.name[:-len(".verify.txt")] for p in hp.OUT.glob("*.verify.txt"))
    names = [n for n in names if (hp.OUT / (n + ".verify.txt")).exists() and "ERROR" in (hp.OUT / (n + ".verify.txt")).read_text(encoding="utf-8", errors="replace")
             or n in sys.argv[1:]]
    if (hp.ROOT / "logs" / "gpu.lock").exists():
        print("REFUSED: gpu.lock present")
        return 3
    py = hp.sys.executable if False else r"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe"
    if subprocess.run([py, str(hp.POOL / "launch.py"), "start", "qwen36"], cwd=str(hp.POOL)).returncode != 0:
        print("server failed")
        return 4
    try:
        for name in names:
            rep = (hp.OUT / (name + ".md"))
            src = (hp.OUT / (name + ".sources.txt")).read_text(encoding="utf-8", errors="replace")
            ver_path = hp.OUT / (name + ".verify.txt")
            lines = ver_path.read_text(encoding="utf-8", errors="replace").splitlines()
            findings = "\n".join(l for l in lines if l.startswith(("ERROR", "OMISSION")))[:3500]
            old = re.sub(r"^<!--.*?-->\n", "", rep.read_text(encoding="utf-8", errors="replace"), flags=re.S)[:5500]
            spec = hp.SECTIONS[name]
            prompt = ("ЗАДАНИЕ: %s\n\nРаздел: %s%s\nПЕРВЫЙ ЧЕРНОВИК:\n%s\n\nПРОВЕРКА:\n%s\n\nИСТОЧНИКИ:\n%s"
                      % (spec["ask"], spec["title"], FIX, old, findings, src[:9500]))
            t0 = time.time()
            text, usage = hp.post(prompt)
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
            if len(text) < 800:
                print(name, "too short, keeping v1", len(text))
                continue
            bad_n, bad_p = hp.check(text, src)
            (hp.OUT / (name + ".v1.md")).write_text(rep.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
            (hp.OUT / (name + ".verify1.txt")).write_text("\n".join(lines), encoding="utf-8")
            header = "<!-- v2: rewritten by local qwen36 after muse-spark fact-check (see %s.verify1.txt); mechanical check: %d unverified numbers, %d unverified paths; re-verify: %s.verify.txt -->\n# %s\n\n" % (
                name, len(bad_n), len(bad_p), name, spec["title"])
            rep.write_text(header + text + "\n", encoding="utf-8")
            (hp.OUT / (name + ".check.txt")).write_text("unverified numbers: %s\nunverified paths: %s\n" % (bad_n, bad_p), encoding="utf-8")
            print((name, len(text), len(bad_n), len(bad_p), round(time.time() - t0)), flush=True)
    finally:
        subprocess.run([py, str(hp.POOL / "launch.py"), "stop"], cwd=str(hp.POOL))
    return 0


if __name__ == "__main__":
    sys.exit(main())
