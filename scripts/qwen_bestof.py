"""Best-of-N with local small models. For each task: N candidates (one per model in MODELS, repeated), each is
run through emode (local slot, one at a time), the python code block is extracted, written as cand.py next to the
task's test file in a temp dir, pytest decides. Winner (first passing, fewest lines) is installed to target path.
Usage: python scripts/qwen_bestof.py scripts/qwen_tasks.py [task_name ...]
GPU rule: local LLMs use the GPU; do not run while any GPU simulation is running."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMODE_DIR = r"C:\Users\ninja\.claude\skills\emode"
SYS_PY = r"C:\Users\ninja\AppData\Local\Programs\Python\Python312\python.exe"
VENV_PY = os.path.join(ROOT, "venv", "Scripts", "python.exe")
MODELS = ["local:coder", "local:mellum", "local:qwen36"]
LOG = os.path.join(ROOT, "logs", "qwen_bestof.jsonl")


def ask(model, goal, files, timeout=300):
    req = {"kind": "code", "dir": ROOT, "backend": model, "goal": goal, "done": "one complete python module in one ```python block, nothing else",
           "files": files, "needs_files": False, "objective_id": "thermobox-qwen-bestof", "sample_kind": "production",
           "timeout": timeout, "total_timeout": timeout}
    fd, path = tempfile.mkstemp(suffix=".json", prefix="qreq_")
    os.close(fd)
    json.dump(req, open(path, "w"))
    p = subprocess.run([SYS_PY, "emode.py", "run", path], cwd=EMODE_DIR, capture_output=True, text=True, timeout=timeout + 60,
                       encoding="utf-8", errors="replace")
    os.remove(path)
    out = p.stdout
    try:
        d = json.loads(out[out.index("{"):])
        return d.get("answer", "")
    except Exception:
        return out


def extract(answer):
    m = re.findall(r"```(?:python)?\n(.*?)```", answer, re.S)
    return m[0] if m else ""


def judge(code, test_code):
    d = tempfile.mkdtemp(prefix="qcand_")
    open(os.path.join(d, "cand.py"), "w", encoding="utf-8").write(code)
    open(os.path.join(d, "test_cand.py"), "w", encoding="utf-8").write(test_code)
    env = dict(os.environ, PYTHONPATH=d + os.pathsep + ROOT, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run([VENV_PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "test_cand.py"], cwd=d, env=env,
                           capture_output=True, text=True, timeout=120)
        ok = p.returncode == 0
        tail = (p.stdout + p.stderr).strip().splitlines()[-3:]
    except subprocess.TimeoutExpired:
        ok, tail = False, ["timeout"]
    shutil.rmtree(d, ignore_errors=True)
    return ok, tail


def main():
    spec = importlib.util.spec_from_file_location("tasks", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    only = set(sys.argv[2:])
    n = getattr(mod, "N", 3)
    summary = []
    for t in mod.TASKS:
        if only and t["name"] not in only:
            continue
        cands = []
        for k in range(n):
            model = MODELS[k % len(MODELS)]
            t0 = time.time()
            try:
                ans = ask(model, t["prompt"], t.get("files", []))
            except Exception as e:
                ans = "ERR %r" % (e,)
            code = extract(ans)
            ok, tail = judge(code, t["test"]) if code else (False, ["no code block"])
            rec = {"task": t["name"], "model": model, "ok": ok, "lines": code.count("\n") + 1 if code else 0,
                   "sec": round(time.time() - t0, 1), "tail": tail}
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            open(LOG, "a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")
            cands.append((ok, rec["lines"], model, code))
        good = sorted([c for c in cands if c[0]], key=lambda c: c[1])
        if good:
            target = os.path.join(ROOT, t["target"])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            open(target, "w", encoding="utf-8").write(good[0][3])
            summary.append((t["name"], "OK", good[0][2], sum(1 for c in cands if c[0]), len(cands)))
        else:
            summary.append((t["name"], "NONE PASSED", "-", 0, len(cands)))
    print("SUMMARY")
    for s in summary:
        print(s)


if __name__ == "__main__":
    main()
